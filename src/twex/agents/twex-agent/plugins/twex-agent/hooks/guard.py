"""twex-agent edit guard (PreToolUse hook for Edit, Write and MultiEdit).

Before Claude hand-edits a file in a Medieval II / Rome mod:
- descr_strat.txt and battle_models.modeldb: ask the user first, because TWEX's
  strat edit (plan, save with backup, undo) or a byte-exact script should make
  those changes;
- any existing data or script file: copy it, once per session, to
  <mod>/.twex-agent-backups/<date>_<session>/<path in mod>, and say where.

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
BACKUP_DIR = ".twex-agent-backups"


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
    if path.is_file():
        session = (event.get("session_id") or "session")[:8]
        stamp = time.strftime("%Y%m%d")
        dest = root / BACKUP_DIR / f"{stamp}_{session}" / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            note = f"twex-agent backed up {rel} before this edit, to {dest}. Copy it back to undo the hand edit."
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
