"""twex-agent edit guard (PreToolUse hook for Edit, Write and MultiEdit).

Before Claude hand-edits a file in a Medieval II / Rome mod:
- descr_strat.txt and battle_models.modeldb: ask the user first, because TWEX's
  strat edit (plan, save with backup, undo) or a byte-exact script should make
  those changes;
- descr_font_db.txt and descr_font_db_ex.txt: ask the user first, because a
  font type the engine doesn't know stops the game at start-up, and nothing
  lists the types it knows;
- any existing data or script file: copy it, once per session, to
  <mod>/.twex-agent-backups/<date>_<session>/<path in mod>, and say where;
- every data or script file it edits or creates: list it in edits.json in that
  folder, so `twex history` shows the session and `twex undo` puts the files
  back (and removes the ones the session created).

It never blocks anything else, and if anything goes wrong it lets the edit go
ahead unchanged (exit 0, no output). Standard library only.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

DATA_EXT = {".txt", ".tga", ".hgt", ".modeldb", ".db", ".xml", ".nut", ".lua", ".cfg", ".csv", ".dat"}
ASK = {
    "descr_strat.txt": "descr_strat.txt is the campaign start. TWEX's strat edit (twex_strat_ops / twex_strat_edit) "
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


def record(folder: Path, rel: Path, existed: bool, session: str) -> None:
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
        if any(f.get("rel") == key for f in files):
            return
        files.append({"rel": key, "existed": existed, "time": time.strftime("%Y-%m-%d %H:%M:%S")})
        folder.mkdir(parents=True, exist_ok=True)
        tmp = manifest.with_name(MANIFEST + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, manifest)
    except Exception:
        pass        # the backup copy still happens; the edit is never blocked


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
    record(folder, rel, path.is_file(), session)
    if path.is_file():
        dest = folder / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            note = f"twex-agent backed up {rel} before this edit, to {dest}. `twex history` lists the session and `twex undo` puts it back."
        else:
            note = f"The session's backup of {rel} (from before its first edit) is at {dest}."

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
