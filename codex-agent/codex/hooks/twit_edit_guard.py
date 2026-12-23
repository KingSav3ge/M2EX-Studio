"""Back up eligible mod files before Codex patch edits.

Each session's backups go in <mod>/.twex-agent-backups/<date>_<session>/, with an
edits.json listing every file the session edited or created, so `twit history`
lists the session and `twit undo` puts the files back."""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

EXTENSIONS = {".txt", ".tga", ".hgt", ".modeldb", ".db", ".xml", ".nut", ".lua", ".cfg", ".csv", ".dat"}
CRITICAL = {"descr_strat.txt", "battle_models.modeldb", "descr_font_db.txt", "descr_font_db_ex.txt"}
# Why each critical file needs approval (the same reasons as the Claude plugin's guard).
WHY = {
    "descr_strat.txt": "descr_strat.txt is the campaign start. TWIT's strat edit (twit_strat_ops / "
                       "twit_strat_edit) makes most changes with a plan, a backup and undo; hand-edit it "
                       "only if no strat operation can make the change. ",
    "battle_models.modeldb": "battle_models.modeldb breaks on a single wrong count or string length. Change it "
                             "with a script proven to write an untouched file back byte for byte, not a hand edit. ",
}
FONT = ("{name} lists the interface fonts, and a font type the engine doesn't know stops the game at "
        "start-up with 'Unrecognised font type'. Use only types the base game's own {name} already has. ")
for _name in ("descr_font_db.txt", "descr_font_db_ex.txt"):
    WHY[_name] = FONT.format(name=_name)
MANIFEST = "edits.json"
PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", re.MULTILINE)
BACKUPS = ".twex-agent-backups"
APPROVAL = ".twex-codex-hand-edit.json"


def emit_denial(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}))


def mod_relative(path):
    for parent in path.parents:
        if parent.name.lower() not in {"data", "script"}:
            continue
        root = parent.parent
        data = root / "data"
        if not data.is_dir():
            continue
        if not ((data / "world" / "maps").is_dir()
                or (data / "export_descr_unit.txt").is_file()
                or (data / "descr_sm_factions.txt").is_file()
                or any(data.glob("descr_*.txt"))):
            continue
        rel = path.relative_to(root)
        if BACKUPS in rel.parts:
            return None
        return root, rel
    return None


def approved(root, session, rel):
    try:
        data = json.loads((root / APPROVAL).read_text(encoding="utf-8"))
        paths = {str(p).replace("\\", "/").casefold() for p in data.get("paths", [])}
        return data.get("session_id") == session and rel.as_posix().casefold() in paths
    except (OSError, ValueError, TypeError):
        return False


def record(folder, rel, existed, session):
    """Add a file to the session's edits.json the first time the session touches it."""
    try:
        manifest = folder / MANIFEST
        data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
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
    except (OSError, ValueError, TypeError):
        pass  # the backup copy still happens and the edit is never blocked by this


def main():
    try:
        event = json.load(sys.stdin)
    except (ValueError, TypeError):
        return
    if event.get("tool_name") != "apply_patch":
        return
    args = event.get("tool_input") or {}
    patch = args.get("command", "")
    if not isinstance(patch, str):
        return
    cwd = Path(event.get("cwd") or ".")
    session = str(event.get("session_id") or "")
    targets = []
    for raw in PATCH_PATH.findall(patch):
        path = Path(raw.strip())
        path = (path if path.is_absolute() else cwd / path).resolve()
        found = mod_relative(path)
        if not found or path.suffix.lower() not in EXTENSIONS:
            continue
        root, rel = found
        if path.name.lower() in CRITICAL and not approved(root, session, rel):
            emit_denial(
                WHY.get(path.name.lower(), "") + f"TWIT hand edit requires explicit user approval for {rel.as_posix()}. "
                "Use a TWIT plan first. If a hand edit is necessary, obtain the user's approval "
                f"and record session_id {session} and this exact relative path in "
                f"{root / APPROVAL}. See twit-modding/references/local-install.md."
            )
            return
        targets.append((path, root, rel))
    session_label = re.sub(r"[^a-zA-Z0-9_-]", "_", session)[:48] or "session"
    notes = []
    for path, root, rel in targets:
        folder = root / BACKUPS / f"{time.strftime('%Y%m%d')}_{session_label}"
        record(folder, rel, path.is_file(), session_label)
        if not path.is_file():
            continue
        dest = folder / rel
        try:
            dest.resolve().relative_to(root.resolve() / BACKUPS)
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("rb") as src, dest.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                shutil.copystat(path, dest)
            except FileExistsError:
                pass
        except (OSError, ValueError) as exc:
            emit_denial(f"Could not back up {path}: {exc}")
            return
        notes.append(str(dest))
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
              "additionalContext": "TWIT hand-edit backups: " + "; ".join(notes)
              + ". `twit_history` lists this session as agent-" + notes_id(notes) + " and `twit_undo` with that id puts the files back."}}))


def notes_id(notes):
    parts = Path(notes[0]).parts
    return parts[parts.index(BACKUPS) + 1]


if __name__ == "__main__":
    main()
