"""Release functions for the command line (twit release ...), the MCP tools
(twit_release_*) and the window's Release tab.

Written for this project.
"""
from __future__ import annotations

import fnmatch
import hashlib
import io
import json
from pathlib import Path
import re
import time
from typing import Dict, List, Optional, Tuple
import zipfile

from .. import save

MANIFESTS = ("twit-manifest.json", "twex-manifest.json")        # the second: written up to 1.3.3
LEAVE_OUT = (".twex/*", ".git/*", ".git", "*/.git/*", "*.bak", "*.tmp", "*.twex-tmp", "*/__pycache__/*", "*.pyc",
             "saves/*", "*/saves/*", "logs/*", "*.log", "system.log.txt", "*/map.rwm", "Thumbs.db", "*.DS_Store",
             "desktop.ini", "_dev/*", "*.psd", "*.blend", "*.blend1", "*.max", "*.xcf")
CAMPAIGN_START = ("data/world/maps/campaign/", "data/world/maps/base/")
RECORDS = {
    "data/export_descr_unit.txt": (re.compile(r"^\s*type\s+(.+?)\s*$", re.M), "unit"),
    "data/export_descr_buildings.txt": (re.compile(r"^\s*building\s+(\S+)", re.M), "building"),
    "data/export_descr_character_traits.txt": (re.compile(r"^\s*Trait\s+(\S+)", re.M), "trait"),
    "data/export_descr_ancillaries.txt": (re.compile(r"^\s*Ancillary\s+(\S+)", re.M), "ancillary"),
    "data/descr_sm_factions.txt": (re.compile(r"^\s*faction\s+(\S+)|^\s*\"(\w+)\"\s*:", re.M), "faction"),
}
LEVELS = re.compile(r"^\s*levels\s+(.+?)\s*$", re.M)


def _left_out(rel: str, extra: Tuple[str, ...] = ()) -> bool:
    low = rel.lower()
    return any(fnmatch.fnmatch(low, p.lower()) for p in LEAVE_OUT + tuple(extra))


def _walk(root: Path, extra=()) -> Dict[str, Path]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            if not _left_out(rel, extra):
                out[rel] = p
    return out


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def release_manifest(mod, exclude: str = "", out=None, do_save: bool = False) -> dict:
    """Every file a release of the mod would hold (development files left out), with its size and SHA-256, written
    to out (default <mod>/twit-manifest.json) on save. Players and launchers can check an install against it."""
    root = Path(mod)
    files = _walk(root, tuple(x.strip() for x in exclude.split(",") if x.strip()))
    man = {"mod": root.name, "made": time.strftime("%Y-%m-%d %H:%M"), "files": {
        rel: {"bytes": p.stat().st_size, "sha256": _sha(p)} for rel, p in files.items()}}
    data = json.dumps(man, indent=1).encode("utf-8")
    dest = Path(out) if out else root / MANIFESTS[0]
    plan = save.plan_files(dest.parent.resolve(), {dest.name: data}, "release manifest", {dest.name: f"{len(files)} files"})
    from ..actions import commit
    return commit(plan, do_save, {"files": len(files), "bytes": sum(v["bytes"] for v in man["files"].values()),
                                  "left_out": list(LEAVE_OUT)})


def _records(text: str, rx) -> List[str]:
    out = []
    for m in rx.finditer(text):
        out.append(next(g for g in m.groups() if g))
    return out


def _verdict(rel: str, old: Optional[Path], new: Optional[Path]) -> Tuple[str, str]:
    """(new_campaign | save_ok, why) for one changed, added or removed file."""
    low = rel.lower()
    if any(low.startswith(p) for p in CAMPAIGN_START):
        if low.endswith("map.rwm"):
            return "save_ok", "map.rwm is rebuilt by the game"
        return "new_campaign", "the campaign takes this in when it starts (its setup, map or regions)"
    if low.startswith("data/world/maps/battle/"):
        return "save_ok", "a battle map or historical battle, read when the battle starts"
    for key, (rx, what) in RECORDS.items():
        if low == key:
            if old is None or new is None:
                return "new_campaign", f"the {what} file was {'added' if old is None else 'removed'}"
            a = _records(old.read_bytes().decode("latin-1"), rx)
            b = _records(new.read_bytes().decode("latin-1"), rx)
            if a == b[:len(a)]:
                if what == "building":
                    la = LEVELS.findall(old.read_bytes().decode("latin-1"))
                    lb = LEVELS.findall(new.read_bytes().decode("latin-1"))
                    if la != lb[:len(la)]:
                        return "new_campaign", "a building chain's levels changed order or were removed"
                added = len(b) - len(a)
                return "save_ok", (f"{added} new {what}s at the end, the rest in the same order" if added else
                                   f"values changed; every {what} is in the same place")
            gone = [x for x in a if x not in b]
            if gone:
                return "new_campaign", f"{len(gone)} {what}(s) removed ({', '.join(gone[:3])}{'…' if len(gone) > 3 else ''}): saves refer to them by position"
            return "new_campaign", f"{what}s were reordered or inserted in the middle: saves refer to them by position"
    return "save_ok", "read when the game loads, so a saved game picks it up"


def release_diff(old, new, exclude: str = "") -> dict:
    """What changed between two versions of a mod (two folders): files added, changed and removed, and whether
    the change needs a new campaign or a saved game picks it up, file by file."""
    ex = tuple(x.strip() for x in exclude.split(",") if x.strip())
    a, b = _walk(Path(old), ex), _walk(Path(new), ex)
    rows = []
    for rel in sorted(set(a) | set(b)):
        pa, pb = a.get(rel), b.get(rel)
        if pa and pb:
            if pa.stat().st_size == pb.stat().st_size and _sha(pa) == _sha(pb):
                continue
            kind = "changed"
        else:
            kind = "added" if pb else "removed"
        v, why = _verdict(rel, pa, pb)
        rows.append({"file": rel, "change": kind, "verdict": v, "why": why})
    need = [r for r in rows if r["verdict"] == "new_campaign"]
    return {"old": str(old), "new": str(new), "added": sum(r["change"] == "added" for r in rows),
            "changed": sum(r["change"] == "changed" for r in rows),
            "removed": sum(r["change"] == "removed" for r in rows), "files": rows,
            "needs_new_campaign": bool(need),
            "verdict": ("Needs a new campaign: " + "; ".join(f"{r['file']} ({r['why']})" for r in need[:5]) +
                        (" …" if len(need) > 5 else "")) if need else
                       "A saved game picks up every change: this can go out as a hotfix for running campaigns.",
            "split": {"save_ok": [r["file"] for r in rows if r["verdict"] == "save_ok"],
                      "new_campaign": [r["file"] for r in need]}}


def _zip(files: Dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(files):
            zi = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, files[rel])
    return buf.getvalue()


def release_hotfix(old, new, out, only: str = "", exclude: str = "", name: str = "", do_save: bool = False) -> dict:
    """A hotfix zip of what changed from old to new: the added and changed files, laid out as in the mod, a
    DELETE.txt of files to remove, and a README.txt that says whether saves carry on. only: save_ok to hold back
    the changes that need a new campaign (they go in the next full version), new_campaign for the rest."""
    d = release_diff(old, new, exclude)
    rows = d["files"]
    if only in ("save_ok", "new_campaign"):
        rows = [r for r in rows if r["verdict"] == only]
    newroot = Path(new)
    files: Dict[str, bytes] = {}
    for r in rows:
        if r["change"] != "removed":
            files[f"{newroot.name}/{r['file']}"] = (newroot / r["file"]).read_bytes()
    removed = [r["file"] for r in rows if r["change"] == "removed"]
    needs = any(r["verdict"] == "new_campaign" for r in rows)
    title = name or f"{newroot.name} hotfix"
    readme = [title, "=" * len(title), "",
              "Unzip into the game's mods folder and let it replace files.",
              f"Files: {len(files)} added or changed" + (f", {len(removed)} to delete (DELETE.txt)" if removed else "") + ".",
              "",
              ("This hotfix needs a NEW CAMPAIGN: " + "; ".join(f"{r['file']}: {r['why']}" for r in rows
                                                               if r["verdict"] == "new_campaign")[:1500])
              if needs else "Saved games carry on: every change is one a saved game picks up.",
              "", "Made with TWIT (Total War Interactive Tool: Engine & Mod Tool)."]
    files[f"{newroot.name}/README-{re.sub(r'[^A-Za-z0-9_.-]+', '_', title)}.txt"] = ("\r\n".join(readme) + "\r\n").encode("utf-8")
    if removed:
        files[f"{newroot.name}/DELETE.txt"] = ("\r\n".join(removed) + "\r\n").encode("utf-8")
    data = _zip(files)
    dest = Path(out).resolve()
    plan = save.plan_files(dest.parent, {dest.name: data}, "hotfix zip", {dest.name: f"{len(files)} files"})
    from ..actions import commit
    return commit(plan, do_save, {"files": len(files), "deletes": removed, "needs_new_campaign": needs,
                                  "held_back": [r["file"] for r in d["files"] if r not in rows]})


def release_package(mod, out, exclude: str = "", do_save: bool = False) -> dict:
    """The whole mod as a release zip (development files left out: TWIT's history, git, backups, saves, logs,
    map.rwm, art sources), with twit-manifest.json inside."""
    root = Path(mod)
    files_p = _walk(root, tuple(x.strip() for x in exclude.split(",") if x.strip()))
    files = {f"{root.name}/{rel}": p.read_bytes() for rel, p in files_p.items()}
    man = {"mod": root.name, "made": time.strftime("%Y-%m-%d %H:%M"),
           "files": {rel: {"bytes": p.stat().st_size, "sha256": _sha(p)} for rel, p in files_p.items()}}
    files[f"{root.name}/twit-manifest.json"] = json.dumps(man, indent=1).encode("utf-8")
    data = _zip(files)
    dest = Path(out).resolve()
    if dest.is_relative_to(root.resolve()):
        raise ValueError("put the release zip outside the mod folder")
    plan = save.plan_files(dest.parent, {dest.name: data}, "release zip", {dest.name: f"{len(files)} files"})
    from ..actions import commit
    return commit(plan, do_save, {"files": len(files), "zip_bytes": len(data), "left_out": list(LEAVE_OUT)})


def release_verify(mod, manifest=None) -> dict:
    """An installed mod against its manifest: files missing, changed, and extra (a player's broken install, or
    files a hotfix forgot)."""
    root = Path(mod)
    mp = Path(manifest) if manifest else next((root / n for n in MANIFESTS if (root / n).is_file()),
                                              root / MANIFESTS[0])
    man = json.loads(mp.read_text(encoding="utf-8"))
    have = _walk(root)
    missing, changed = [], []
    for rel, info in man["files"].items():
        p = have.get(rel)
        if p is None:
            missing.append(rel)
        elif p.stat().st_size != info["bytes"] or _sha(p) != info["sha256"]:
            changed.append(rel)
    extra = [r for r in have if r not in man["files"] and r not in MANIFESTS]
    return {"manifest": str(mp), "files": len(man["files"]), "missing": missing, "changed": changed,
            "extra": extra[:200], "ok": not missing and not changed}
