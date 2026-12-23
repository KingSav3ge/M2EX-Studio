"""Saving: what will change on disk, writing it with backups, and taking a
save back.

Ported from M2EX Studio (m2studio/edit/save.py) by KingSav3ge / Ian Cameron
of T!DEMarch Studios, https://github.com/KingSav3ge/M2EX-Studio. Modified for
this project: the map-document parts (plan, save, the signed-height check
and the text twins) are left for when the map document is ported; the
history folder is .twex/history; apply refuses paths outside the mod folder;
plan_files was added for callers that hold new file contents directly.

A save is planned before anything is written. The plan lists each file that
will be written, created or deleted, so it can be reviewed. Applying it
copies every file it replaces into a history folder inside the mod, reads
each copy back, and stops before the first change if one isn't right

    <mod>/.twex/history/0007-20261120-153012/
        save.json          what was saved, when, and a hash of each new file
        before/<path>      the files as they were

and writes the new files (each through a temporary file, so a failure
leaves the old one).

Undoing a save is planned and applied the same way - the backed-up files
become the new contents - so an undo is itself in the history and can be
undone. Files changed by something else since the save are reported first.

The TWIT Agent's hand edits (Claude's Edit and Write tools, not a TWIT save)
are backed up by its edit guard instead, one folder per session:

    <mod>/.twex-agent-backups/20261220_ab12cd34/
        edits.json         each file the session edited or created
        <path>             the files as they were before its first edit

history() lists each session as an entry whose id starts "agent-", and
undo puts its files back the same way. Older backups without edits.json
are listed from the copies they hold.

This is the only way anything in this project writes into a mod.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Dict, List, Optional

from .studio.edit import backup             # standard library only

HISTORY_DIR = ".twex/history"
AGENT_DIR = ".twex-agent-backups"
AGENT_PREFIX = "agent-"
AGENT_MANIFEST = "edits.json"
TMP_SUFFIX = ".twex-tmp"
RWM_NAME = "map.rwm"


class SaveError(Exception):
    pass


def _inside(root: Path, rel: str) -> Path:
    """The file a plan names, refused unless it is inside the mod folder and outside the history."""
    parts = Path(rel).parts
    if not rel or Path(rel).is_absolute() or ".." in parts or "\\" in rel or ":" in rel:
        raise SaveError(f"Refusing to write outside the mod folder: {rel!r}. No files were saved.")
    if parts[0] == HISTORY_DIR.split("/")[0]:
        raise SaveError(f"Refusing to write into the save history: {rel!r}. No files were saved.")
    target = Path(root) / rel
    if not target.resolve().is_relative_to(Path(root).resolve()):      # a link that leads out of the mod
        raise SaveError(f"Refusing to write outside the mod folder: {rel!r}. No files were saved.")
    return target


def plan_files(root: Path, files: Dict[str, Optional[bytes]], label: str = "save",
               why: Optional[Dict[str, str]] = None) -> "SavePlan":
    """A plan from new contents by path (relative to the mod folder, with
    forward slashes); None deletes the file. Files whose bytes would not
    change are left out, so the plan shows only what a save would do."""
    root = Path(root)
    p = SavePlan(root, label)
    for rel in sorted(files):
        data = files[rel]
        target = _inside(root, rel)
        old = target.read_bytes() if target.is_file() else None
        reason = (why or {}).get(rel, "")
        if data is None:
            if old is not None:
                p.changes.append(FileChange(rel, "delete", None, reason))
        elif data != old:
            p.changes.append(FileChange(rel, "write" if old is not None else "create", data, reason))
    return p


def change_lines(root: Path, c: "FileChange") -> dict:
    """The exact lines one planned change adds and removes (linediff.changes),
    against the file as it is on disk now. Folders give {}."""
    from .studio.edit import linediff             # standard library only
    return linediff.of_change(root, c)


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
    not_put_back: List[str] = field(default_factory=list)   # an undo's files that have no backup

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
    # M2EX can consume a signed HGT instead of the editable legacy TGA.
    # A legacy-only save can make the TGA newer and switch the engine to it.
    for c in p.changes:
        legacy = p.root / c.rel
        if legacy.name.casefold() != "map_heights.tga":
            continue
        signed = legacy.with_name("map_heights.hgt")
        if signed.exists() or signed.is_symlink():
            raise SaveError(
                f"Cannot save {legacy.name} beside {signed.name}. "
                "Only the legacy height image is being saved. "
                "Use the paired heightmap workflow so the game keeps using signed heights. "
                "No files were saved."
            )


def apply(p: SavePlan) -> dict:
    """Write a plan, backing up what it replaces. Returns the history entry."""
    if p.empty():
        raise SaveError("Nothing to save.")
    _guard_height_provider(p)
    for c in p.changes:
        _inside(p.root, c.rel)
    hist = p.root / HISTORY_DIR
    hist.mkdir(parents=True, exist_ok=True)
    number = 1 + max([_entry_number(e) for e in hist.iterdir() if e.is_dir()] + [0])
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = hist / f"{number:04d}-{stamp}"
    before = folder / "before"
    before.mkdir(parents=True)
    entry = {"id": folder.name, "number": number, "label": p.label,
             "time": time.strftime("%Y-%m-%d %H:%M:%S"), "files": []}
    try:
        for c in p.changes:
            target = p.root / c.rel
            rec = {"rel": c.rel, "action": c.action, "why": c.why,
                   "existed": target.is_dir() if c.action in ("mkdir", "rmdir") else target.is_file()}
            if target.is_file():
                rec["sha_before"] = backup.copy(target, before / c.rel, c.rel)      # read back: nothing is overwritten without it
            rec["sha_after"] = _sha(c.data) if c.data is not None else None
            entry["files"].append(rec)
        # write the record before the files, so an interrupted save can be undone
        backup.record(folder / "save.json", entry)
    except backup.BackupError as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise SaveError(f"{e} Nothing was changed.") from e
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
        tmp = target.with_name(target.name + TMP_SUFFIX)
        tmp.write_bytes(c.data)
        os.replace(tmp, target)
    return entry


def _entry_number(folder: Path) -> int:
    try:
        return int(folder.name.split("-", 1)[0])
    except ValueError:
        return 0


def _saves(root: Path) -> List[dict]:
    """TWIT's own saves in this mod, newest first."""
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


def _agent_entry(folder: Path) -> Optional[dict]:
    """One TWIT Agent session's hand edits, as a history entry (None if it holds nothing)."""
    files: Dict[str, dict] = {}
    meta: dict = {}
    manifest = folder / AGENT_MANIFEST
    if manifest.is_file():
        try:
            meta = json.loads(manifest.read_text(encoding="utf-8"))
        except ValueError:
            meta = {}
        for f in meta.get("files", []):
            rel = str(f.get("rel", "")).replace("\\", "/")
            if rel:
                files[rel] = {"rel": rel, "action": "hand edit", "existed": bool(f.get("existed", True)),
                              "sha": f.get("sha")}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path != manifest and not path.name.endswith(".tmp"):
            rel = path.relative_to(folder).as_posix()
            files.setdefault(rel, {"rel": rel, "action": "hand edit", "existed": True})
            files[rel]["existed"] = True        # a copy means it was there before
    if not files:
        return None
    when = meta.get("time") or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(folder.stat().st_mtime))
    session = meta.get("session") or folder.name.split("_", 1)[-1]
    return {"id": AGENT_PREFIX + folder.name, "number": None, "kind": "agent",
            "label": f"hand edits by the TWIT Agent (session {session})", "time": when,
            "files": list(files.values())}


def _agent_sessions(root: Path) -> List[dict]:
    base = Path(root) / AGENT_DIR
    if not base.is_dir():
        return []
    return [e for e in (_agent_entry(f) for f in sorted(base.iterdir()) if f.is_dir()) if e]


def history(root: Path) -> List[dict]:
    """Saves made in this mod and the TWIT Agent's sessions of hand edits, newest first."""
    out = _saves(root) + _agent_sessions(root)
    out.sort(key=lambda e: e.get("time", ""), reverse=True)       # stable: saves keep their order
    return out


def _entry(root: Path, entry_id: str) -> dict:
    for e in history(root):
        if e["id"] == entry_id:
            return e
    raise SaveError(f"There is no save {entry_id} in this mod's history.")


def _agent_conflicts(root: Path, e: dict) -> List[str]:
    """Files of an agent session that a TWIT save wrote after the session began:
    putting back the session's copy would take that save away too."""
    rels = {f["rel"] for f in e["files"]}
    later = set()
    for s in _saves(root):
        if s.get("time", "") >= e["time"]:
            later.update(f["rel"] for f in s.get("files", []) if f["rel"] in rels)
    return sorted(later)


def undo_conflicts(root: Path, entry_id: str) -> List[str]:
    """Files the save wrote that have changed since (something else edited
    them, or a later save did). Undoing anyway puts back the older copy."""
    root = Path(root)
    e = _entry(root, entry_id)
    if e.get("kind") == "agent":
        return _agent_conflicts(root, e)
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


def no_copy(rels: List[str]) -> str:
    return f"NOT put back, because that session has no backup of {'it' if len(rels) == 1 else 'them'}: {', '.join(rels)}."


def _agent_undo_plan(root: Path, e: dict) -> SavePlan:
    folder = root / AGENT_DIR / e["id"][len(AGENT_PREFIX):]
    p = SavePlan(root, f"undo {e['label']}")
    for f in e["files"]:
        target = _inside(root, f["rel"])
        if f["existed"]:
            copy = folder / f["rel"]
            if not copy.is_file():
                now = _sha(target.read_bytes()) if target.is_file() else None
                if f.get("sha") and f["sha"] == now:
                    continue                    # never changed: nothing to put back
                if f.get("sha"):
                    raise SaveError(f"The backup of {f['rel']} is missing. Nothing was changed.")
                p.not_put_back.append(f["rel"])         # an older guard noted the file, but there is no copy
                continue
            try:
                data = backup.read(copy, f["rel"], f.get("sha"))
            except backup.BackupError as err:
                raise SaveError(f"{err} Nothing was changed.") from err
            if target.is_file() and target.read_bytes() == data:
                continue                        # not changed after all
            p.changes.append(FileChange(f["rel"], "write" if target.is_file() else "create", data,
                                        "put back as it was before the agent's hand edits"))
        elif target.is_file():
            p.changes.append(FileChange(f["rel"], "delete", None, "the agent made it in that session"))
    if p.not_put_back:
        p.notes.append(no_copy(p.not_put_back))
    return p


def undo_plan(root: Path, entry_id: str) -> SavePlan:
    root = Path(root)
    e = _entry(root, entry_id)
    if e.get("kind") == "agent":
        return _agent_undo_plan(root, e)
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
            try:
                data = backup.read(folder / f["rel"], f["rel"], f.get("sha_before"))
            except backup.BackupError as err:
                raise SaveError(f"{err} Nothing was changed.") from err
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
    p = undo_plan(root, entry_id)
    if p.empty():
        raise SaveError(no_copy(p.not_put_back) + " There is nothing else to undo." if p.not_put_back else
                        f"Nothing to undo: the files of {entry_id} are already as they were before it.")
    done = apply(p)
    return {**done, "not_put_back": p.not_put_back} if p.not_put_back else done
