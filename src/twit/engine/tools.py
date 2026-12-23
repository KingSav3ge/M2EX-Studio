"""The engine's own tools: the campaign map and battlefield editors, the UI
sprite-sheet unpacker and packer, the database rebuilds, the sound events
pack, the script docs. Each is the game exe started with a setting (M2EX) or a
switch (REX); most do their job and exit.

TWIT plans the command (which exe, which settings, which folder to start in,
which mod) and, with run, starts it. The names and what each setting takes
are from the engine's settings registry (KingSav3ge/m2tw at 51f3291); the
descriptions are this project's.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
from typing import Dict, List, Optional


@dataclass
class Tool:
    name: str
    about: str
    m2ex: List[str]                 # settings, "{arg}" where the argument goes
    rex: List[str]                  # REX switches
    arg: str = ""                   # what the argument is, when one is needed
    exits: bool = True
    writes: str = ""


TOOLS: Dict[str, Tool] = {t.name: t for t in (
    Tool("campaign_editor", "Open the in-game campaign map editor on a campaign folder (relative to "
         "data/world/maps/campaign/; a new name starts a blank map). Save writes back to that folder.",
         ["--editor.campaign={arg}"], ["-strat_ed"], "campaign folder, e.g. imperial_campaign or custom/mymap", False,
         "the campaign folder"),
    Tool("battle_editor", "Open the battlefield editor on data/world/maps/battle/custom/<name>.",
         ["--editor.battle={arg}"], ["-battle_ed"], "battle map name", False, "data/world/maps/battle/custom/<name>"),
    Tool("ui_unpack", "Explode every UI sprite sheet into PNGs under a folder (<dir>/<sheet>/<skin>/<name>.png).",
         ["--ui.unpack={arg}"], ["-ui-unpack:{arg}"], "folder to write the PNGs into", True, "the folder named"),
    Tool("ui_pack", "Rebuild the UI page TGAs and .sd.xml files from a folder of PNGs, laying out the sheets.",
         ["--ui.pack={arg}"], ["-ui-pack:{arg}"], "folder of PNGs (as ui_unpack wrote it)", True,
         "the UI pages of the mod"),
    Tool("modeldb_decompile", "Write battle_models.modeldb back out as descr_model_battle.txt.",
         ["--util.modeldb_decompile=true"], [], "", True, "data/descr_model_battle.txt"),
    Tool("sound_events_pack", "Rebuild data/sounds/events.idx/.dat from descr_sounds.txt and its files, so the "
         "game reads the mod's sound text again.", ["--debug.snd_save_events=true"], ["-snd_save_events"], "", False,
         "data/sounds/events.idx/.dat"),
    Tool("sound_check", "Load the sound text and report every problem in the log (the strict sound check).",
         ["--debug.snd_check=true"], ["-snd_check"], "", False, "system.log.txt"),
    Tool("sound_verify", "Compare descr_sounds.txt with events.dat and log every difference.",
         ["--debug.snd_verify=true"], ["-snd_verify"], "", False, "system.log.txt"),
    Tool("rwm", "Build map.rwm from the campaign map files.", ["--util.rwm=true"], [], "", True, "map.rwm"),
    Tool("vegetation_db", "Build the vegetation database from descr_vegetation.txt.", ["--util.vegetation=true"], [],
         "", True, "vegetation.db"),
    Tool("vegetation_decompile", "Write vegetation.db back out as text.", ["--util.vegetation_decompile=true"], [], "",
         True, "descr_vegetation_decompiled.txt"),
    Tool("geography_db", "Rebuild the battle-map geography database at start.", ["--misc.rebuild_geography_db=true"],
         [], "", False, "descr_geography_new.db"),
    Tool("animation_db", "Build the animation packs from descr_skeleton.txt and the .cas files.",
         ["--util.animdb=true"], [], "", True, "data/animations/pack.* and skeletons.*"),
    Tool("strings", "Compile the text files into .strings.bin.", ["--util.strings=true"], [], "", True,
         "data/text/*.strings.bin"),
    Tool("validate_models", "Load every battle model and log the ones that fail.", ["--util.validate_models=true"], [],
         "", True, "system.log.txt"),
    Tool("script_docs", "Write the scripting API reference (Squirrel declarations, the Lua stub, pages) into a folder.",
         ["--misc.generate_script_docs={arg}"], ["-generate-script-docs:{arg}"], "folder", True, "the folder named"),
    Tool("script_docs_check", "Compare the scripting API reference in a folder with the engine's; fails on any drift.",
         ["--misc.check_script_docs={arg}"], ["-check-script-docs:{arg}"], "folder", True, ""),
    Tool("dump_db", "Write a plain-text dump of the loaded unit and building databases into a folder.",
         ["--misc.dump_db={arg}"], ["-dump-db:{arg}"], "folder", True, "the folder named"),
    Tool("bypass_to_campaign", "Start straight on the campaign map of a campaign, skipping the menus.",
         ["--misc.bypass_to_strategy={arg}"], ["-strat:{arg}"], "campaign folder", False, ""),
    Tool("windowed", "Start in a window (handy with the editors).", ["--video.windowed=true"], ["-ne"], "", False, ""),
)}


def tools_list(game: str = "m2ex") -> dict:
    g = "rex" if game in ("rex", "rtw") else "m2ex"
    return {"game": g, "tools": [{"name": t.name, "does": t.about, "argument": t.arg or None,
                                  "available": bool(t.rex if g == "rex" else t.m2ex), "exits_when_done": t.exits,
                                  "writes": t.writes} for t in TOOLS.values()]}


def tools_plan(game_folder, tool: str, arg: str = "", mod: str = "", game: str = "m2ex", extra: Optional[List[str]] = None,
               runner: str = "") -> dict:
    """The command that runs an engine tool: the exe, the settings, the folder to start in."""
    g = "rex" if game in ("rex", "rtw") else "m2ex"
    if tool not in TOOLS:
        raise ValueError(f"tool is one of {', '.join(TOOLS)}")
    t = TOOLS[tool]
    words = t.rex if g == "rex" else t.m2ex
    if not words:
        raise ValueError(f"{tool} isn't a tool of {g.upper()}")
    if t.arg and not arg:
        raise ValueError(f"{tool} needs {t.arg}")
    gf = Path(game_folder)
    exe_name = "REX.exe" if g == "rex" else "M2EX.exe"
    exe = next((p for p in gf.iterdir() if p.is_file() and p.name.lower() == exe_name.lower()), None) \
        if gf.is_dir() else None
    cmd = [str(exe or gf / exe_name)]
    if mod:
        m = mod.replace("\\", "/").strip("/")
        m = m if m.lower().startswith("mods/") or g == "rex" else f"mods/{m}"
        cmd.append(f"-mod:{m}" if g == "rex" else f"--features.mod={m}")
    cmd += [w.replace("{arg}", arg) for w in words]
    cmd += list(extra or [])
    if runner:
        cmd = runner.split() + cmd
    out = {"tool": tool, "does": t.about, "command": cmd, "start_in": str(gf), "exits_when_done": t.exits,
           "writes": t.writes, "problems": []}
    if exe is None:
        out["problems"].append(f"There is no {exe_name} in {gf}.")
    return out


def tools_run(game_folder, tool: str, arg: str = "", mod: str = "", game: str = "m2ex", extra=None, runner: str = "",
              run: bool = False, wait: bool = False, timeout: int = 1800) -> dict:
    """Plan an engine tool and, with run, start it (wait: until it exits)."""
    out = tools_plan(game_folder, tool, arg, mod, game, extra, runner)
    out["started"] = False
    if run:
        if out["problems"]:
            raise ValueError(" ".join(out["problems"]))
        proc = subprocess.Popen(out["command"], cwd=out["start_in"])
        out["started"] = True
        if wait:
            try:
                out["exit_code"] = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                out["exit_code"] = None
                out["problems"].append(f"still running after {timeout} s")
    return out


def model_converters(engine_source) -> dict:
    """The engine's REX-to-M2EX converters (util/rex_to_m2ex in an engine checkout): REX unit .cas models to M2EX
    .mesh, and REX .dds textures to .texture. TWIT's own texture conversion does the second; the first needs the
    engine's script."""
    root = Path(engine_source) / "util" / "rex_to_m2ex"
    files = {p.name: str(p) for p in root.glob("*.py")} if root.is_dir() else {}
    return {"folder": str(root), "found": sorted(files), "commands": {
        "cas_to_mesh": (f"python \"{files['cas_to_mesh.py']}\" <file or folder> --help" if "cas_to_mesh.py" in files
                        else None),
        "dds_to_texture": "twit texture to-texture <file or folder> (TWIT does this itself)"},
        "note": "" if files else "No util/rex_to_m2ex in that checkout."}
