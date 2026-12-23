"""The last good start: a snapshot of a mod as it was when the game last reached
its campaign map.

When TWIT starts the game (play with start, game-watch) it watches the game's
log; once the log shows the campaign starting ('phase DataBuild ->
CampaignStart', the marker the load tests use), it keeps a snapshot here:

    <mod>/.twex/last-good/
        snapshot.json      when, which game, why, and every file under data/ (size, time)
        data/<path>        copies of the files TWIT reads: text, scripts and the map's images

Textures, models, sounds and packs are listed in snapshot.json but not copied,
so a snapshot of a large mod stays small. Taking a new one replaces the old,
and copies only the files that changed since. The old one is moved aside to
last-good.old and goes only when the new one is in its place, so a stop at any
moment leaves a good one. One that misses a file, or has one cut short, doesn't
count. Triage and mod-diff compare
against it when no other baseline is given.

This writes only inside <mod>/.twex, as the save history does; never into the
mod's data or the game.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import time
from typing import Optional

from .studio.edit import backup             # standard library only

SNAP_DIR = ".twex/last-good"
MANIFEST = "snapshot.json"
FORMAT = "twit.last-good/1"
FORMATS = (FORMAT, "twex.last-good/1")         # the second: snapshots taken up to 1.3.3
#: what is copied: everything TWIT's checks and mod-diff read
COPY_SUFFIXES = {".txt", ".xml", ".nut", ".lua", ".cfg", ".ini", ".json", ".db", ".hgt"}
MAP_PREFIXES = ("map_", "water_")
CAMPAIGN_MARKER = "phase DataBuild -> CampaignStart"
SKIP_DIRS = {".twex", ".twex-agent-backups", ".m2ex-studio", ".git"}


def _aside(dest: Path) -> Path:
    """Where the old snapshot waits while the new one is moved into its place."""
    return dest.with_name(dest.name + ".old")


def _read(at: Path) -> Optional[dict]:
    """The record of the snapshot in this folder; None when there is none, or when a file it copied is missing or cut short."""
    try:
        d = json.loads((at / MANIFEST).read_text(encoding="utf-8"))
        if d.get("format") not in FORMATS:
            return None
        whole = all((at / rel).stat().st_size == rec["size"] for rel, rec in d.get("files", {}).items() if rec.get("copied"))
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None
    return d if whole else None


def folder(mod_root) -> Path:
    """The snapshot's folder: the usual one, or the one moved aside when taking a new one was cut off."""
    dest = Path(mod_root) / SNAP_DIR
    old = _aside(dest)
    return old if old.is_dir() and _read(dest) is None and _read(old) is not None else dest


def _copied(rel: str) -> bool:
    p = Path(rel)
    suffix = p.suffix.lower()
    if suffix in COPY_SUFFIXES:
        return True
    # the campaign map's own images (map_regions.tga and the rest), which the map checks read
    return suffix == ".tga" and p.name.lower().startswith(MAP_PREFIXES) and "maps" in (x.lower() for x in p.parts)


def info(mod_root) -> Optional[dict]:
    """The snapshot's record, or None when the mod has no whole one."""
    return _read(folder(mod_root))


def is_snapshot(root) -> bool:
    return _read(Path(root)) is not None


def _settle(dest: Path) -> None:
    """Clears up after a take that was cut off. A whole snapshot goes only when another one is whole."""
    old = _aside(dest)
    if not old.exists():
        return
    if _read(dest) is None and _read(old) is not None:
        if dest.exists():
            shutil.rmtree(dest)
        os.replace(old, dest)
    else:
        shutil.rmtree(old)


def _swap(work: Path, dest: Path) -> None:
    """Puts the new snapshot in the old one's place. The old one is there until the new one is."""
    old = _aside(dest)
    had = dest.exists()
    if had:
        os.replace(dest, old)
    try:
        os.replace(work, dest)
    except OSError:
        if had:
            os.replace(old, dest)
        raise
    shutil.rmtree(old, ignore_errors=True)               # what can't be deleted now goes at the next take


def _not_kept(why, work: Path) -> ValueError:
    shutil.rmtree(work, ignore_errors=True)
    return ValueError(f"The last good start wasn't taken: {why} The one before, if any, is as it was.")


def _keep(src: Path, dest: Path, rel: str, work: Path) -> None:
    try:
        backup.copy(src, dest, rel)
    except backup.BackupError as e:
        raise _not_kept(e, work) from e


def take(mod_root, why: str = "taken by hand", game: str = "") -> dict:
    """Keep the mod's data as it is now as its last good start. Returns the record."""
    root = Path(mod_root)
    data = root / "data"
    if not data.is_dir():
        raise ValueError(f"{root}: no data folder, so nothing to keep.")
    dest = root / SNAP_DIR
    work = dest.with_name(dest.name + ".new")
    try:
        _settle(dest)
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
    except OSError as e:
        raise ValueError(f"The last good start wasn't taken: {e} The one before, if any, is as it was.") from e
    old_files = (_read(dest) or {}).get("files", {})
    files, copied, reused = {}, 0, 0
    for p in sorted(data.rglob("*")):
        rel_parts = p.relative_to(root).parts
        if not p.is_file() or SKIP_DIRS & set(rel_parts) or p.name.endswith(".twex-tmp"):
            continue
        rel = "/".join(rel_parts)
        st = p.stat()
        rec = {"size": st.st_size, "mtime": int(st.st_mtime)}
        if _copied(rel):
            rec["copied"] = True
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            prev = dest / rel
            if old_files.get(rel, {}).get("copied") and old_files[rel].get("size") == rec["size"] \
                    and old_files[rel].get("mtime") == rec["mtime"] and prev.is_file():
                try:
                    os.link(prev, target)           # unchanged since the last snapshot: the same file once more
                except OSError:
                    _keep(prev, target, rel, work)
                reused += 1
            else:
                _keep(p, target, rel, work)
                copied += 1
            rec["size"] = target.stat().st_size         # of the copy: the file may have changed since it was looked at
        files[rel] = rec
    record = {"format": FORMAT, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "why": why, "game": game,
              "mod": str(root), "files": files,
              "counts": {"files": len(files), "copied": copied + reused, "copied_now": copied}}
    try:
        backup.record(work / MANIFEST, record)
    except backup.BackupError as e:
        raise _not_kept(e, work) from e
    try:
        _swap(work, dest)
    except OSError as e:
        raise _not_kept(e, work) from e
    return record


def summary(mod_root) -> dict:
    d = info(mod_root)
    if d is None:
        broken = (Path(mod_root) / SNAP_DIR / MANIFEST).is_file()
        return {"mod": str(mod_root), "last_good": None,
                "note": ("The last good start isn't whole, so it isn't used. " if broken else "No last good start yet. ")
                + "Start the game from TWIT (play with start) and reach the campaign map, or take one by hand with --take."}
    return {"mod": str(mod_root), "last_good": str(folder(mod_root)), "time": d["time"], "why": d["why"],
            "game": d.get("game", ""), "counts": d["counts"]}


def reached_campaign(log: Optional[Path], since: float) -> bool:
    """Whether the game's log, written after since, shows the campaign starting."""
    if log is None or not log.is_file():
        return False
    try:
        if log.stat().st_mtime < since:
            return False
        return CAMPAIGN_MARKER in log.read_bytes().decode("utf-8", "replace")
    except OSError:
        return False
