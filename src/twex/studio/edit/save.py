"""Saving: what will change on disk, writing it with backups, and taking a
save back.

A save is planned before anything is written. The plan lists each file that
will be written, created or deleted, so it can be reviewed. Applying it
copies every file it replaces into a history folder inside the mod

    <mod>/.twex/history/0007-20261120-153012/
        save.json          what was saved, when, and a hash of each new file
        before/<path>      the files as they were

and writes the new files (each through a temporary file, so a failure
leaves the old one). When any map layer or descr_regions.txt changes, the
game's compiled cache map.rwm is stale; it is moved into the backup so the
game rebuilds it.

Signed heights (map_heights.hgt) are saved by the same plan: the HGT is a
file change like a layer, written only when its bytes differ from the disk,
and map_heights.tga is never written beside it. After such a save,
:func:`check_signed_provider` reads the files back and confirms the game
will still take its heights from the HGT (see that function).

Undoing a save is planned and applied the same way - the backed-up files
become the new contents - so an undo is itself in the history and can be
undone. Files changed by something else since the save are reported first.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
import shutil

import numpy as np
import time
from pathlib import Path
from typing import Dict, List, Optional

from ..formats import hgt, tga
from .mapdoc import HGT_NAME, RWM_NAME, MapDoc, StudioError

HISTORY_DIR = ".twex/history"
#: text files whose change makes the compiled map stale
MAP_TEXTS = ("regions", "terrain")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class FileChange:
    rel: str                                   # path relative to the mod folder
    action: str                                # write, create, delete
    data: Optional[bytes] = None
    why: str = ""

    @property
    def size(self) -> int:
        return len(self.data or b"")


@dataclass
class SavePlan:
    root: Path
    label: str
    changes: List[FileChange] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def empty(self) -> bool:
        return not self.changes

    def summary(self) -> str:
        if not self.changes:
            return "Nothing to save."
        w = sum(c.action == "write" for c in self.changes)
        f = sum(c.action == "mkdir" for c in self.changes)
        c = sum(c.action == "create" for c in self.changes)
        d = sum(c.action == "delete" for c in self.changes)
        bits = []
        if w:
            bits.append(f"{w} file{'s' if w != 1 else ''} changed")
        if c:
            bits.append(f"{c} new")
        if d:
            bits.append(f"{d} removed")
        if f:
            bits.append(f"{f} folder{'s' if f != 1 else ''}")
        return ", ".join(bits)


def _guard_height_provider(p: SavePlan) -> None:
    # M2EX can consume a signed HGT instead of this Studio's editable legacy TGA.
    # A legacy-only save can make the TGA newer and switch the engine to it.
    for c in p.changes:
        legacy = p.root / c.rel
        if legacy.name.casefold() != "map_heights.tga":
            continue
        signed = legacy.with_name("map_heights.hgt")
        at = p.changes.index(c)
        if any(o.action in ("write", "create") and p.root / o.rel == signed for o in p.changes[at + 1:]):
            continue                                # both are saved, the HGT last: it stays the newer one
        if signed.exists() or signed.is_symlink():
            raise StudioError(
                f"Cannot save {legacy.name} beside {signed.name}. "
                "This Studio edits the legacy height image only. "
                "Use the paired heightmap workflow so the game keeps using signed heights. "
                "No files were saved."
            )


def plan(doc: MapDoc, label: str = "save") -> SavePlan:
    """What saving ``doc`` would write."""
    root = doc.mod.root
    p = SavePlan(root, label)
    map_changed = False
    dirty = [layer for layer in doc.layers.values() if layer.dirty and layer.present]
    encoded = tga.encode_many((layer.pixels, layer.layout) for layer in dirty)
    for layer, data in zip(dirty, encoded):
        old = layer.path.read_bytes() if layer.path.is_file() else None
        if data != old:
            p.changes.append(FileChange(doc.mod.rel(layer.path), "write" if old is not None else "create",
                                        data, f"{layer.spec.label} painted"))
            map_changed = True
    sh = doc.signed
    if sh is not None and sh.usable and sh.dirty:
        data = sh.encode()
        old = sh.path.read_bytes() if sh.path.is_file() else None
        if data != old:
            p.changes.append(FileChange(doc.mod.rel(sh.path), "write" if old is not None else "create",
                                        data, "signed heights painted"))
            map_changed = True
        del data, old
    for name, obj in doc.texts.items():
        d = doc._doc_of(name)
        data = d.encode()
        path = d.path
        if path is None:
            continue
        old = path.read_bytes() if path.is_file() else None
        if name == "names" and old is None:
            # a mod's names file replaces the game's whole file, so an empty one would take every name away
            if not doc.names.entries():
                continue
            p.notes.append(f"{doc.mod.rel(path)} is new in this mod. The game then reads it instead of its own, so names "
                           "it doesn't have aren't shown: copy the game's file in first if the mod uses the game's regions.")
        if data != old:
            p.changes.append(FileChange(doc.mod.rel(path), "write" if old is not None else "create",
                                        data, _why(name)))
            if name in MAP_TEXTS:
                map_changed = True
    _guard_height_provider(p)
    add_twins(p, root)
    rwm = doc.map_dir / RWM_NAME
    if map_changed and rwm.is_file():
        p.changes.append(FileChange(doc.mod.rel(rwm), "delete", None,
                                    "the game's compiled map is out of date; it rebuilds it"))
    return p


def add_twins(p: SavePlan, root: Path) -> None:
    """For each text file in the plan that has a twin (data/text and
    data/text/english), the same entry changes to the twin."""
    from ..game.names import mirror_entries, twin_path
    planned = {c.rel for c in p.changes}
    for c in list(p.changes):
        if c.action == "delete" or not c.rel.lower().endswith(".txt") or "/text/" not in c.rel.lower():
            continue
        path = Path(root) / c.rel
        twin = twin_path(path)
        if twin is None:
            continue
        trel = twin.relative_to(root).as_posix()
        if trel in planned:
            continue
        old = path.read_bytes() if path.is_file() else b""
        new = mirror_entries(old, c.data, twin.read_bytes())
        if new is not None:
            p.changes.append(FileChange(trel, "write", new, f"kept in step with {Path(c.rel).name}"))
            planned.add(trel)


def _why(name: str) -> str:
    return {"regions": "province records", "terrain": "map size and terrain values",
            "names": "province and settlement names", "lookup": "name lookup list",
            "strat": "campaign start"}.get(name, name)


def apply(p: SavePlan) -> dict:
    """Write a plan, backing up what it replaces. Returns the history entry."""
    if p.empty():
        raise StudioError("Nothing to save.")
    _guard_height_provider(p)
    hist = p.root / HISTORY_DIR
    hist.mkdir(parents=True, exist_ok=True)
    number = 1 + max([_entry_number(e) for e in hist.iterdir() if e.is_dir()] + [0])
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = hist / f"{number:04d}-{stamp}"
    before = folder / "before"
    before.mkdir(parents=True)
    entry = {"id": folder.name, "number": number, "label": p.label,
             "time": time.strftime("%Y-%m-%d %H:%M:%S"), "files": []}
    for c in p.changes:
        target = p.root / c.rel
        rec = {"rel": c.rel, "action": c.action, "why": c.why,
               "existed": target.is_dir() if c.action in ("mkdir", "rmdir") else target.is_file()}
        if target.is_file():
            dest = before / c.rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, dest)
        rec["sha_after"] = _sha(c.data) if c.data is not None else None
        entry["files"].append(rec)
    # write the record before the files, so an interrupted save can be undone
    (folder / "save.json").write_text(json.dumps(entry, indent=1), encoding="utf-8")
    for c in p.changes:
        target = p.root / c.rel
        if c.action == "delete":
            if target.is_file():
                target.unlink()
            continue
        if c.action == "mkdir":
            target.mkdir(parents=True, exist_ok=True)
            continue
        if c.action == "rmdir":
            try:
                target.rmdir()                  # only when empty
            except OSError:
                pass
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".twex-tmp")
        tmp.write_bytes(c.data)
        os.replace(tmp, target)
    return entry


def save(doc: MapDoc, label: str = "save") -> Optional[dict]:
    p = plan(doc, label)
    if p.empty():
        return None
    entry = apply_checked(doc, p)
    doc.mark_saved()
    failure = signed_failure(entry)
    if failure:
        raise StudioError(failure)
    return entry


def apply_checked(doc: MapDoc, p: SavePlan) -> dict:
    """:func:`apply`, then (on a signed-height map) :func:`check_signed_provider`
    on what landed on disk, recorded in the history entry as
    ``signed_check``. The caller marks the document saved."""
    tga_before = _signed_tga_state(doc)
    entry = apply(p)
    if doc.signed_mode:
        entry["signed_check"] = check_signed_provider(doc, entry, tga_before)
        _rewrite_entry(p.root, entry)
    return entry


def signed_failure(entry: Optional[dict]) -> str:
    """A sentence when a save's signed-height check failed, else ''."""
    chk = (entry or {}).get("signed_check")
    if not chk or chk["ok"]:
        return ""
    return ("Saved, but the signed-height check failed: " + "; ".join(chk["failed"])
            + f". Undo save {entry['number']} from the save history if the game must keep "
              "its previous heights.")


def _rewrite_entry(root: Path, entry: dict) -> None:
    meta = Path(root) / HISTORY_DIR / entry["id"] / "save.json"
    meta.write_text(json.dumps(entry, indent=1), encoding="utf-8")


def _signed_tga_state(doc: MapDoc) -> Optional[str]:
    """sha256 of the map_heights.tga beside the map's HGT (None if absent)."""
    tga_path = doc.map_dir / "map_heights.tga"
    return _sha(tga_path.read_bytes()) if tga_path.is_file() else None


def check_signed_provider(doc: MapDoc, entry: Optional[dict] = None,
                          tga_before: Optional[str] = None) -> dict:
    """Read the map folder back from disk and check what the game will use
    for heights after a save, not what the editor shows:

    * map_heights.hgt is there and decodes as a (2W+1) x (2H+1) grid of
      finite float32 samples, and its bytes are what this save wrote;
    * map_heights.tga is byte-for-byte what it was before the save;
    * the HGT is not older than the TGA (a newer TGA could make the engine
      take the TGA instead);
    * map.rwm, the compiled cache, is gone whenever the map changed, so the
      game rebuilds it from the HGT;
    * the HGT holds exactly the samples in the open document.

    Returns {"ok", "passed", "failed", "notes"}. The only proof of what the
    running game uses is the native check (see the handoff checklist)."""
    out = {"ok": True, "passed": [], "failed": [], "notes": []}

    def check(cond: bool, good: str, bad: str) -> None:
        (out["passed"] if cond else out["failed"]).append(good if cond else bad)
        if not cond:
            out["ok"] = False

    mdir = doc.map_dir
    hpath = doc.signed.path if doc.signed is not None else mdir / HGT_NAME
    tpath = mdir / "map_heights.tga"
    want = (2 * doc.width + 1, 2 * doc.height + 1)
    if not hpath.is_file():
        check(False, "", f"{HGT_NAME} is missing from {doc.mod.rel(mdir)}")
        return out
    data = hpath.read_bytes()
    try:
        samples = hgt.decode(data, expect=want)
        check(True, f"{HGT_NAME} decodes: {want[0]} x {want[1]} finite float32 samples", "")
    except hgt.HgtError as exc:
        check(False, "", f"{HGT_NAME} {exc}")
        return out
    if entry is not None:
        rel = doc.mod.rel(hpath)
        rec = next((f for f in entry.get("files", []) if f["rel"] == rel), None)
        if rec is not None:
            check(_sha(data) == rec["sha_after"], f"{HGT_NAME} on disk is the bytes this save wrote "
                                                  f"(sha256 {rec['sha_after'][:12]}...)",
                  f"{HGT_NAME} on disk is not what this save wrote")
        else:
            out["notes"].append(f"this save did not write {HGT_NAME}")
    if doc.signed is not None and doc.signed.usable:
        same = np.array_equal(samples.view(np.uint32), doc.signed.samples.view(np.uint32))
        check(same, f"{HGT_NAME} holds exactly the document's samples",
              f"{HGT_NAME} differs from the document's samples")
    if tga_before is not None or tpath.is_file():
        now = _sha(tpath.read_bytes()) if tpath.is_file() else None
        if tga_before is not None or entry is not None:
            check(now == tga_before, "map_heights.tga is unchanged",
                  "map_heights.tga changed during the save")
        if tpath.is_file():
            check(hpath.stat().st_mtime >= tpath.stat().st_mtime,
                  f"{HGT_NAME} is not older than map_heights.tga",
                  f"map_heights.tga is newer than {HGT_NAME}; the engine could take the TGA")
    if entry is not None:
        map_saved = any(f["rel"].rsplit("/", 1)[0] == doc.mod.rel(mdir) and f["action"] != "delete"
                        for f in entry.get("files", []))
        if map_saved:
            check(not (mdir / RWM_NAME).is_file(), f"{RWM_NAME} removed, so the game rebuilds its cache",
                  f"{RWM_NAME} is still there: the game would load the stale compiled map")
    ex = mdir / "map_heights_ex.png"
    if ex.is_file():
        out["notes"].append("map_heights_ex.png is also present; check in game which provider wins")
    return out


def _entry_number(folder: Path) -> int:
    try:
        return int(folder.name.split("-", 1)[0])
    except ValueError:
        return 0


def history(root: Path) -> List[dict]:
    """Saves made in this mod, newest first."""
    hist = Path(root) / HISTORY_DIR
    if not hist.is_dir():
        return []
    out = []
    for folder in sorted(hist.iterdir(), key=_entry_number, reverse=True):
        meta = folder / "save.json"
        if meta.is_file():
            try:
                out.append(json.loads(meta.read_text(encoding="utf-8")))
            except ValueError:
                continue
    return out


def _entry(root: Path, entry_id: str) -> dict:
    for e in history(root):
        if e["id"] == entry_id:
            return e
    raise StudioError(f"There is no save {entry_id} in this mod's history.")


def undo_conflicts(root: Path, entry_id: str) -> List[str]:
    """Files the save wrote that have changed since (something else edited
    them, or a later save did). Undoing anyway puts back the older copy."""
    root = Path(root)
    e = _entry(root, entry_id)
    out = []
    for f in e["files"]:
        target = root / f["rel"]
        if f["action"] == "delete":
            if target.is_file():
                out.append(f["rel"])
            continue
        if f["action"] in ("mkdir", "rmdir"):
            continue
        now = _sha(target.read_bytes()) if target.is_file() else None
        if now != f["sha_after"]:
            out.append(f["rel"])
    return out


def undo_plan(root: Path, entry_id: str) -> SavePlan:
    root = Path(root)
    e = _entry(root, entry_id)
    folder = root / HISTORY_DIR / entry_id / "before"
    p = SavePlan(root, f"undo {e['label']} (save {e['number']})")
    folders = []
    for f in e["files"]:
        target = root / f["rel"]
        if f["action"] == "mkdir":
            if not f["existed"] and target.is_dir():
                folders.append(f["rel"])
            continue
        if f["action"] == "rmdir":
            continue
        if f["existed"]:
            data = (folder / f["rel"]).read_bytes()
            p.changes.append(FileChange(f["rel"], "write" if target.is_file() else "create", data,
                                        "put back as it was before that save"))
        elif target.is_file():
            p.changes.append(FileChange(f["rel"], "delete", None, "that save created it"))
    # folders it made go last, deepest first, and only if they are empty then
    for rel in sorted(folders, key=lambda r: -r.count("/")):
        p.changes.append(FileChange(rel, "rmdir", None, "that save made it (removed if empty)"))
    # The save's own map.rwm (if it removed one) is put back by the loop
    # above, and it matches the map being restored. If the save found none
    # but the game has built one since, that one describes the newer map.
    # A map folder is the base map's or a campaign's own.
    folders = set()
    for f in e["files"]:
        rel = f["rel"]
        parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
        is_map_file = (rel.endswith((".tga", ".hgt"))
                       and rel.rsplit("/", 1)[-1].lower().startswith(("map_", "water_"))) \
            or rel.endswith(("descr_regions.txt", "descr_terrain.txt"))
        if is_map_file and (parent == "data/world/maps/base" or parent.startswith("data/world/maps/campaign/")):
            folders.add(parent)
    saved = {f["rel"] for f in e["files"]}
    for parent in sorted(folders):
        rwm_rel = f"{parent}/{RWM_NAME}"
        if rwm_rel not in saved and (root / rwm_rel).is_file():
            p.changes.append(FileChange(rwm_rel, "delete", None,
                                        "the game's compiled map is out of date"))
    return p


def undo_save(root: Path, entry_id: str) -> dict:
    return apply(undo_plan(root, entry_id))
