"""A new mod folder from nothing, for either game.

What is made:

  M2EX   <game>/mods/<name>/            started with  M2EX.exe @mods/<name>/<name>.cfg
           <name>.bat  <name>.cfg  data/  README.txt
  REX    <game>/<name>/                 started with  REX.exe -mod:<name>
           <name>.bat  data/  README.txt

A mod holds only the files it changes; the engine reads everything else from
the base game. So the new mod starts nearly empty and loads as the base game
does. With a base folder that has the campaign loose (not only in the
game's archives), from_campaign copies that campaign's descr_strat.txt in,
ready to edit; script adds a first Squirrel module.

An empty data file is not a missing one: the engine reads a mod's file
instead of its own, so an empty descr_sm_factions.txt means no factions.
That is why nothing is created empty here.

The M2EX launcher and .cfg follow M2EX Studio's New mod (m2studio/edit/
newmod.py, KingSav3ge / Ian Cameron); the Studio's version also lays out
the standard folders and a starter map, and is the tool for a mod with its
own map. Everything is returned as a save plan; nothing is written here.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Optional

from .games import GameProfile
from .mod import Mod, ModError
from .save import SavePlan, plan_files
from .script import plugin

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")
CAMPAIGN_FILES = ("descr_strat.txt", "descr_win_conditions.txt", "descr_events.txt", "descr_mercenaries.txt",
                  "campaign_script.txt")


def _crlf(text: str) -> bytes:
    return text.replace("\r\n", "\n").replace("\n", "\r\n").encode("latin-1")


def launcher(name: str, game: GameProfile) -> Dict[str, bytes]:
    if game.id == "m2ex":
        bat = (f"@echo off\nrem Starts {name} with M2EX. The mod folder sits in the game's mods folder.\n"
               f"cd /d \"%~dp0..\\..\"\nstart \"\" \"M2EX.exe\" \"@mods\\{name}\\{name}.cfg\"\n")
        cfg = (f"# {name} - M2EX settings\n[features]\nmod = mods/{name}\neditor = false\n\n"
               f"[io]\nfile_first = true\n\n[log]\nto = mods/{name}/system.log.txt\nlevel = * error\n")
        return {f"{name}.bat": _crlf(bat), f"{name}.cfg": _crlf(cfg)}
    bat = (f"@echo off\nrem Starts {name} with REX. The mod folder sits in the Rome folder, beside REX.exe.\n"
           f"cd /d \"%~dp0..\"\nstart \"\" \"REX.exe\" -mod:{name}\n")
    return {f"{name}.bat": _crlf(bat)}


def _readme(name: str, game: GameProfile, notes: List[str]) -> bytes:
    where = f"{game.base_game}\\mods\\{name}" if game.id == "m2ex" else f"{game.base_game}\\{name}"
    lines = [f"{name} - a mod for {game.title} ({game.base_game})", "=" * 60, "",
             f"Put this folder at:  {where}", f"Start it with:       {name}.bat   ({' '.join(game.mod_command(name, cfg=True))})", "",
             "A mod holds only the files it changes; the game supplies the rest.",
             "Add a file under data\\ at the same path as the game's own to replace it.", "",
             "Useful commands (Total War Extended: Engine & Mod Building Tool):",
             "  twex check .          what would stop the mod loading, or load wrong",
             "  twex campaign .       the campaign's starting position",
             "  twex strat edit .     change the campaign, with a backup and undo",
             "  twex sim batch .      play the campaign out many times, for balance", ""]
    lines += notes
    return _crlf("\n".join(lines) + "\n")


def plan_new(parent, name: str, game: GameProfile, base: Optional[Path] = None,
             from_campaign: Optional[str] = None, script: Optional[str] = None,
             script_kind: str = "module") -> SavePlan:
    """The plan for a new mod called name inside parent (the game's mods folder
    for M2EX, the game folder for REX; any folder works for a mod built elsewhere)."""
    if not NAME.match(name or ""):
        raise ValueError("a mod's name becomes its folder name: letters, digits, _ and -, starting with a "
                         "letter or digit, and no spaces")
    parent = Path(parent).expanduser().resolve()
    if not parent.is_dir():
        raise ValueError(f"{parent} isn't a folder")
    root = parent / name
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"{root} already exists and isn't empty")
    files: Dict[str, bytes] = dict(launcher(name, game))
    why = {rel: f"starts the mod with {game.title}" for rel in files}
    notes: List[str] = []
    if from_campaign:
        if base is None:
            raise ValueError("from_campaign needs a base folder to copy the campaign from")
        src = Mod(Path(base))
        if from_campaign not in src.campaigns():
            raise ModError(f"{base} has no loose campaign {from_campaign!r} (it has: "
                           f"{', '.join(src.campaigns()) or 'none; the game keeps its own in archives'})")
        copied = []
        for fname in CAMPAIGN_FILES:
            p = src.campaign_file(from_campaign, fname)
            if p is not None and "campaign" in p.parts:
                rel = f"data/world/maps/campaign/{from_campaign}/{p.name}"
                files[rel] = p.read_bytes()
                why[rel] = f"copied from {Path(base).name}"
                copied.append(p.name)
        notes.append(f"Campaign {from_campaign} copied from {Path(base).name}: {', '.join(copied)}.")
    if script:
        for rel, data in plugin.files(script, game, script_kind).items():
            files[rel] = data
            why[rel] = "a first Squirrel script"
        notes.append(f"Script {script} added as a {script_kind} (see script\\).")
    if not any(rel.startswith("data/") for rel in files):
        # a data folder must exist for the engine to treat the folder as a mod
        files["data/readme_data.txt"] = _crlf(
            "Files placed in this folder replace the game's files at the same path.\n"
            "This note is not read by the game and can be deleted once the mod has data files.\n")
        why["data/readme_data.txt"] = "keeps the data folder in place"
    files["README.txt"] = _readme(name, game, notes)
    why["README.txt"] = "where the mod goes and how to start it"
    root.parent.mkdir(parents=True, exist_ok=True)
    p = plan_files(root, files, f"new {game.title} mod {name}", why)
    p.notes += notes
    home = game.mod_home or "the game folder"
    if game.mod_home and parent.name.lower() != game.mod_home:
        p.notes.append(f"{parent} isn't a game's {home} folder: move {name} there before starting it.")
    return p
