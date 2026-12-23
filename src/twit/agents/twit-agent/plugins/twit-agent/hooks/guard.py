"""twit-agent edit guard (PreToolUse hook for Edit, Write and MultiEdit).

Before Claude hand-edits a file in a Medieval II / Rome mod:
- descr_strat.txt and battle_models.modeldb: ask the user first, because TWIT's
  strat edit (plan, save with backup, undo) or a byte-exact script should make
  those changes;
- descr_font_db.txt and descr_font_db_ex.txt: ask the user first, because a
  font type the engine doesn't know stops the game at start-up, and nothing
  lists the types it knows;
- any existing data or script file: copy it, once per session, to
  <mod>/.twex-agent-backups/<date>_<session>/<path in mod>, and say where;
- every data or script file it edits or creates: list it in edits.json in that
  folder, so `twit history` shows the session and `twit undo` puts the files
  back (and removes the ones the session created).

The copy is read back, and compared again before each later edit of the session.
If it isn't right, the edit is refused, so the original can't be lost. It never blocks anything else, and if anything else
goes wrong it lets the edit go ahead unchanged (exit 0, no output). Standard library only.
"""
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

DATA_EXT = {".txt", ".tga", ".hgt", ".modeldb", ".db", ".xml", ".nut", ".lua", ".cfg", ".csv", ".dat"}
ASK = {
    "descr_strat.txt": "descr_strat.txt is the campaign start. TWIT's strat edit (twit_strat_ops / twit_strat_edit) "
                       "makes most changes with a plan, a backup and undo. Allow this hand edit only if no strat operation can make it.",
    "battle_models.modeldb": "battle_models.modeldb breaks on a single wrong count or string length. Change it with a script "
                             "proven to write an untouched file back byte for byte (or M2EX Studio's importer), not a hand edit.",
}
_FONT = ("{name} lists the interface fonts, and a font type the engine doesn't know (such as one made up for a "
         "new use) stops the game at start-up with 'Unrecognised font type'. Use only types the base game's own "
         "{name} already has. Allow this hand edit only if the user asked for this font change.")
for _name in ("descr_font_db.txt", "descr_font_db_ex.txt"):
    ASK[_name] = _FONT.format(name=_name)
BACKUP_DIR = ".twex-agent-backups"
MANIFEST = "edits.json"


def mod_root(path: Path):
    """The mod folder (the one holding 'data') and the file's path inside it, or None."""
    parts = path.parts
    for i in range(len(parts) - 2, 0, -1):
        part = parts[i].lower()
        if part not in ("data", "script"):
            continue
        root = Path(*parts[:i])
        if part == "data" or (root / "data").is_dir():
            return root, Path(*parts[i:])
    return None


def back_up(path: Path, dest: Path) -> str:
    """Copies the file to dest and reads the copy back. The hash both have; OSError when they differ."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        shutil.copy2(path, tmp)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha:
            raise OSError("the copy isn't the same as the file")
        os.replace(tmp, dest)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return sha


def record(folder: Path, rel: Path, existed: bool, session: str, sha=None) -> None:
    """Add a file to the session's edits.json, the first time the session touches it.
    'existed' says whether it was there before; undo removes the ones that weren't."""
    try:
        manifest = folder / MANIFEST
        data = {}
        if manifest.is_file():
            data = json.loads(manifest.read_text(encoding="utf-8"))
        data.setdefault("session", session)
        data.setdefault("time", time.strftime("%Y-%m-%d %H:%M:%S"))
        files = data.setdefault("files", [])
        key = rel.as_posix()
        there = next((f for f in files if f.get("rel") == key), None)
        if there and (there.get("sha") or not sha):
            return
        if there:                                   # made in this session, and now backed up before its next edit
            files.remove(there)
        files.append({"rel": key, "existed": existed, "sha": sha, "time": time.strftime("%Y-%m-%d %H:%M:%S")})
        folder.mkdir(parents=True, exist_ok=True)
        tmp = manifest.with_name(MANIFEST + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, manifest)
    except Exception:
        pass        # the backup copy still happens; the edit is never blocked


def noted(folder: Path, rel: Path):
    """What edits.json says of a file, or None."""
    manifest = folder / MANIFEST
    if not manifest.is_file():
        return None
    files = json.loads(manifest.read_text(encoding="utf-8")).get("files", [])
    return next((f for f in files if f.get("rel") == rel.as_posix()), None)


def backed_up(path: Path, folder: Path, rel: Path, session: str) -> bool:
    """Makes sure there is a right backup from before the session's first edit. True when it was made now; ValueError with the reason when
    there is none. An earlier one is compared with the hash noted for it. It is never made again: the file has been edited since."""
    dest = folder / rel
    try:
        was = noted(folder, rel)
    except (OSError, ValueError, AttributeError) as e:
        raise ValueError(f"the session's list {folder / MANIFEST} can't be read ({e})")
    if was and was.get("existed", True) and not dest.is_file():
        raise ValueError(f"the backup made earlier in this session, {dest}, is missing. A new copy would hold the edited file, not the original")
    if dest.is_file():
        try:
            if was and was.get("sha") and hashlib.sha256(dest.read_bytes()).hexdigest() != was["sha"]:
                raise ValueError(f"the backup made earlier in this session, {dest}, was changed or damaged. A new copy would hold the edited file, "
                                 "not the original")
        except OSError as e:
            raise ValueError(f"the backup made earlier in this session, {dest}, can't be read ({e})")
        return False
    try:
        sha = back_up(path, dest)
    except OSError as e:
        raise ValueError(f"the copy couldn't be made or isn't right ({e}). Is the disk full, or does another program use the file?")
    record(folder, rel, True, session, sha)
    try:
        if (noted(folder, rel) or {}).get("sha") == sha:
            return True
    except (OSError, ValueError, AttributeError):
        pass
    dest.unlink()
    raise ValueError(f"it couldn't be noted in {folder / MANIFEST}")


def out(obj):
    sys.stdout.write(json.dumps(obj))
    sys.exit(0)


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool_input = event.get("tool_input") or {}
    raw = tool_input.get("file_path") or tool_input.get("path")
    if not raw:
        sys.exit(0)
    path = Path(raw)
    if not path.is_absolute():
        path = Path(event.get("cwd") or os.getcwd()) / path
    found = mod_root(path)
    if not found:
        sys.exit(0)
    root, rel = found
    if BACKUP_DIR in rel.parts:
        sys.exit(0)
    name = path.name.lower()
    if path.suffix.lower() not in DATA_EXT and name not in ASK:
        sys.exit(0)

    note = ""
    session = (event.get("session_id") or "session")[:8]
    folder = root / BACKUP_DIR / f"{time.strftime('%Y%m%d')}_{session}"
    if not path.is_file():
        record(folder, rel, False, session)
    else:
        dest = folder / rel
        try:
            new = backed_up(path, folder, rel, session)
        except ValueError as e:
            out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason":
                 f"twit-agent stopped this edit of {rel}, because there is no right backup: {e}. The file wasn't touched. Tell the user."}})
        note = (f"twit-agent backed up {rel} before this edit, to {dest}. `twit history` lists the session and `twit undo` puts it back." if new else
                f"The session's backup of {rel} (from before its first edit) is at {dest}.")

    if name in ASK:
        out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                    "permissionDecisionReason": ASK[name] + (" " + note if note else "")}})
    if note:
        out({"systemMessage": note,
             "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": note}})
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
