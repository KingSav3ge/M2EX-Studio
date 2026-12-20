"""Putting a built engine into a game folder, with the old files kept.

The source is a package folder as build.py makes it (release/ or
release_rtw/, or an unpacked REX.7z / M2EX.7z): the exe, its .xdb, the
runtime DLLs, tools/ and the data tree. The plan lists every file that
would be created or replaced; applying it copies each replaced file into
the game folder's .twex/history first, so twex undo puts the old build
back. By default only the program files are installed; with data the
package's data tree goes in too.

Rules kept from the M2TW Build Tool's installer by Warrior_Queen: a dry run
first, never into a folder that isn't a game folder, never the wrong game's
exe into a game folder, and nothing deleted.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from ..games import GAMES, GameProfile
from ..save import SavePlan, plan_files

PROGRAM_SUFFIXES = (".exe", ".dll", ".xdb", ".pdb")
#: above this the plan is refused unless the caller raises the limit: a save plan holds files in memory
DEFAULT_LIMIT = 1_500_000_000


def package_game(package: Path) -> Optional[GameProfile]:
    found = [g for g in GAMES.values() if any(q.name.lower() == g.exe.lower() for q in package.iterdir() if q.is_file())]
    return found[0] if len(found) == 1 else None


def plan_install(package, game_dir, data: bool = False, limit: int = DEFAULT_LIMIT) -> SavePlan:
    package, game_dir = Path(package).expanduser().resolve(), Path(game_dir).expanduser().resolve()
    if not package.is_dir():
        raise ValueError(f"{package} isn't a folder: unpack the .7z first, or name build.py's release folder")
    game = package_game(package)
    if game is None:
        raise ValueError(f"{package} holds neither REX.exe nor M2EX.exe (or both): it isn't one game's package")
    if not game_dir.is_dir() or not (game_dir / "data").is_dir():
        raise ValueError(f"{game_dir} has no data folder: it isn't a game folder")
    other = [g for g in GAMES.values() if g.id != game.id][0]
    wrong = [q.name for q in game_dir.iterdir() if q.is_file() and q.name.lower() == other.exe.lower()]
    appid = game_dir / "steam_appid.txt"
    if wrong or (appid.is_file() and appid.read_text(errors="replace").strip() not in ("", str(game.steam_appid))):
        raise ValueError(f"{game_dir} looks like a {other.base_game} folder; this package is {game.title} "
                         f"for {game.base_game}")
    files: Dict[str, Optional[bytes]] = {}
    why: Dict[str, str] = {}
    total = 0
    for q in sorted(package.rglob("*")):
        if not q.is_file():
            continue
        rel = q.relative_to(package).as_posix()
        top = rel.split("/")[0]
        program = ("/" not in rel and (q.suffix.lower() in PROGRAM_SUFFIXES or q.name == "steam_appid.txt")) \
            or top == "tools"
        if not program and not data:
            continue
        total += q.stat().st_size
        if total > limit:
            raise ValueError(f"the package is over {limit:,} bytes: install the program files alone "
                             f"(without data), or raise the limit")
        files[rel] = q.read_bytes()
        why[rel] = "engine program file" if program else "engine data"
    p = plan_files(game_dir, files, f"install {game.title} from {package.name}", why)
    p.notes.append(f"{game.title} for {game.base_game}; {len(files)} file(s) in the package"
                   + ("" if data else ", program files only (pass data to install the data tree too)"))
    return p
