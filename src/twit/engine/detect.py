"""Which engine build is in a game folder.

REX.exe and M2EX.exe carry the build stamp their crash reporter prints
("development x64 <commit>"); system.log.txt repeats it. Reading it tells
which commit a test result, a log or a bug report belongs to.

The stamp patterns and the matrix lookup are from rex_check.py in the
REX/M2EX testing hub by Warrior_Queen
(https://github.com/unlimited-fun-ship-it/rex-m2ex-testing-hub); the build
matrix shipped in src/twit/vendor/data/build_matrix.json is that project's
matrix.json, unchanged.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import List, Optional, Tuple

from ..games import GAMES

MATRIX_FILE = Path(__file__).resolve().parents[1] / "vendor" / "data" / "build_matrix.json"
_BUILD = re.compile(rb"development\s+x(?:64|86)\s+([0-9a-fA-F]{7,40})")
_GIT = re.compile(rb"git:\s*([0-9a-fA-F]{7,40})")
_DATE = re.compile(rb"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{4})")


def read_stamp(exe: Path) -> Tuple[Optional[str], Optional[str]]:
    """(commit, build date) from an engine exe, read in pieces so a large file costs little memory."""
    build = date = None
    tail = b""
    with Path(exe).open("rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            data = tail + chunk
            if build is None:
                m = _BUILD.search(data) or _GIT.search(data)
                if m:
                    build = m.group(1).decode("ascii").lower()
            if date is None:
                m = _DATE.search(data)
                if m:
                    date = m.group(1).decode("ascii")
            if build and date:
                break
            tail = data[-256:]
    return build, date


def read_log_stamp(game_dir: Path) -> Tuple[Optional[str], Optional[str]]:
    log = Path(game_dir) / "system.log.txt"
    if not log.is_file():
        return None, None
    data = log.read_bytes()[:2_000_000]
    m, d = _BUILD.search(data), _DATE.search(data)
    return (m.group(1).decode("ascii").lower() if m else None, d.group(1).decode("ascii") if d else None)


def load_matrix(path: Optional[str] = None) -> dict:
    p = Path(path) if path else MATRIX_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"builds": []}


def match_build(matrix: dict, game: str, commit: Optional[str]) -> Optional[dict]:
    if not commit:
        return None
    for b in matrix.get("builds", []):
        known = str(b.get("commit", "")).lower()
        if known and (known.startswith(commit) or commit.startswith(known)) and game in b.get("engines", []):
            return b
    return None


def _find(folder: Path, name: str) -> Optional[Path]:
    low = name.lower()
    for q in folder.iterdir():
        if q.name.lower() == low and q.is_file():
            return q
    return None


def status(game_dir, matrix_file: Optional[str] = None) -> dict:
    """The EX engines in a game folder, with their build stamps and what the matrix knows of each build."""
    folder = Path(game_dir).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(f"{folder} isn't a folder")
    matrix = load_matrix(matrix_file)
    installs: List[dict] = []
    for g in GAMES.values():
        exe = _find(folder, g.exe)
        if exe is None:
            continue
        commit, date = read_stamp(exe)
        origin = "exe"
        if not commit:
            commit, log_date = read_log_stamp(folder)
            date, origin = date or log_date, "system.log.txt" if commit else None
        known = match_build(matrix, g.id, commit)
        mods_home = folder / g.mod_home if g.mod_home else folder
        mods = sorted(p.name for p in mods_home.iterdir()
                      if p.is_dir() and p.name.lower() != "data" and (p / "data").is_dir()) if mods_home.is_dir() else []
        installs.append({"game": g.id, "exe": str(exe), "bytes": exe.stat().st_size, "commit": commit,
                         "build_date": date, "stamp_from": origin,
                         "matrix": {"label": known.get("label"), "date": known.get("date"),
                                    "features": known.get("features", [])} if known else None,
                         "has_data": (folder / "data").is_dir(), "mods": mods})
    return {"folder": str(folder), "installs": installs,
            "note": "" if installs else "No REX.exe or M2EX.exe here: this isn't a game folder with an EX engine in it.",
            "matrix_updated": matrix.get("updated")}
