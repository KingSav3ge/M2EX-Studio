"""Back up eligible mod files before Codex patch edits.

Each session's backups go in <mod>/.twex-agent-backups/<date>_<session>/, with an
edits.json listing every file the session edited or created, so `twit history`
lists the session and `twit undo` puts the files back."""
import hashlib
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


def back_up(path, dest):
    """Copy the file to dest and read the copy back. The hash both have; OSError when they differ."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        with path.open("rb") as src, tmp.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha:
            raise OSError("the copy isn't the same as the file")
        shutil.copystat(path, tmp)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return sha


def record(folder, rel, existed, session, sha=None):
    """Add a file to the session's edits.json the first time the session touches it."""
    try:
        manifest = folder / MANIFEST
        data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
        data.setdefault("session", session)
        data.setdefault("time", time.strftime("%Y-%m-%d %H:%M:%S"))
        files = data.setdefault("files", [])
        key = rel.as_posix()
        there = next((f for f in files if f.get("rel") == key), None)
        if there and (there.get("sha") or not sha):
            return
        if there:  # made in this session, and now backed up before its next edit
            files.remove(there)
        files.append({"rel": key, "existed": existed, "sha": sha, "time": time.strftime("%Y-%m-%d %H:%M:%S")})
        folder.mkdir(parents=True, exist_ok=True)
        tmp = manifest.with_name(MANIFEST + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, manifest)
    except (OSError, ValueError, TypeError):
        pass  # the backup copy still happens and the edit is never blocked by this


def noted(folder, rel):
    """What edits.json says of a file, or None."""
    manifest = folder / MANIFEST
    if not manifest.is_file():
        return None
    files = json.loads(manifest.read_text(encoding="utf-8")).get("files", [])
    return next((f for f in files if f.get("rel") == rel.as_posix()), None)


def backed_up(path, folder, rel, session):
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
        if not path.is_file():
            record(folder, rel, False, session_label)
            continue
        dest = folder / rel
        try:
            dest.resolve().relative_to(root.resolve() / BACKUPS)
            backed_up(path, folder, rel, session_label)
        except (OSError, ValueError) as exc:
            emit_denial(f"The edit of {path} was stopped, because there is no right backup: {exc}. The file wasn't touched. Tell the user.")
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
