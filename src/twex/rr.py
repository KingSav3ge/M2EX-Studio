"""Rome Remastered (Feral's 2021 release) data: how to tell it from plain Rome / REX data, and the
files it reads that REX doesn't.

TWEX reads RR data as REX data (the game is "rex") with a Rome Remastered flag: the formats are the
same except where Feral changed them, and those readers check the flag (or the file's own form, as
with the JSON descr_sm_factions.txt).

What Feral changed comes from their published guides and example mods
(github.com/FeralInteractive/romeremastered) and from a read of the RR install's data files for this
project. Nothing here was checked in the game.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

# files only Rome Remastered reads: name (as under data/) -> what it is
FILES: Dict[str, str] = {
    "data_controlled_features.json": "feature switches (opaque_black_fow, public_order_bonuses, night_control...); TWEX checks them",
    "data_controlled_variables.json": "the tunables behind those switches (order bonus thresholds, torch angles); TWEX checks them",
    "descr_campaigns.txt": "the campaign list, with loyalty, religion and rebel merchants per campaign; TWEX checks it",
    "descr_mission_modifiers.txt": "agent mission and merchant constants that were in the exe",
    "descr_faction_groups.txt": "faction groups (group fgroup_X / faction ...) for EDB, EDU and scripts; TWEX accepts the groups as names",
    "descr_battle_ai_personalities.txt": "battle AI tactic knobs (JSON default_personality)",
    "feral_descr_ai_personality.txt": "campaign AI personality profiles; TWEX checks it",
    "feral_descr_reputations_and_relations.txt": "reputation and relationship changes for actions; TWEX checks it",
    "feral_descr_movement_multipliers.txt": "campaign movement by unit category and class; TWEX checks it",
    "feral_descr_tonemap_lut.txt": "tone map definitions; TWEX checks it",
    "feral_descr_grass_textures.txt": "grass textures; TWEX checks it",
    "feral_descr_grass_usage.txt": "where each grass is used; TWEX checks it",
    "feral_descr_portraits_variation.txt": "portraits matched to the character's look",
    "descr_sm_factions_difficulty.json": "per-faction difficulty settings",
    "descr_prebattle_script.txt": "pre-battle speeches picked by army size and traits",
    "descr_diplomacy_comments.txt": "diplomat lines per culture and situation",
    "descr_agent_ancillary.txt": "agent and retinue entries per culture",
    "descr_unit_variation.txt": "skin textures per ethnicity and sex",
    "descr_skeleton_feral_overrides.txt": "extra animation sets on top of descr_skeleton.txt",
    "export_descr_prologue_feral.txt": "advisor threads with side-objective task lists",
    "original_overrides/override files.txt": "the classic file loaded when a remastered toggle is off",
    "toggles/toggle button states.txt": "which classic/remastered toggles the player may change, and defaults; TWEX checks it",
}

# files both read whose RR form differs: name -> how
CHANGED: Dict[str, str] = {
    "descr_sm_factions.txt": "JSON (\"factions\": [ \"name\": { ... } ]); TWEX reads it",
    "descr_sm_resources.txt": "JSON, one \"name\": { ... } per resource, with tags; hidden resources moved here; TWEX reads it",
    "export_descr_unit.txt": "voice_indexes, rebalance_statblock (a second stat block), general_unit_upgrade "
                             "\"event\", infinite_ammo / inexhaustible, up to 9 officers; TWEX reads them",
    "export_descr_buildings.txt": "classification, tags { } with no_building_tagged, alias { }, is_toggled, "
                                  "is_player, extra_recruitment_points / extra_construction_points; TWEX checks the tags, aliases and "
                                  "classifications (Pontus REX reads all but is_toggled and extra_*_points)",
    "descr_model_battle.txt": "pbr_texture, no_variation model lines, models per faction and ethnicity",
    "descr_model_strat.txt": "pbr_texture, no_variation lines, ignore_registry; TWEX reads them",
}

# what marks a data tree as Rome Remastered's, most telling first: (file under data/, reason)
MARKERS: List[Tuple[str, str]] = [
    ("descr_campaigns.txt", "has descr_campaigns.txt (RR's campaign list)"),
    ("data_controlled_features.json", "has data_controlled_features.json"),
    ("toggles/toggle button states.txt", "has toggles/ (RR's classic and remastered toggles)"),
    ("descr_skeleton_feral_overrides.txt", "has descr_skeleton_feral_overrides.txt"),
    ("feral_descr_ai_personality.txt", "has feral_descr_ai_personality.txt"),
]


def signals(mod) -> List[str]:
    """Why this mod (with its base data) reads as Rome Remastered data; empty when nothing says so."""
    from .formats import feraljson
    from .formats.text import read_text
    out: List[str] = []
    for rel, why in MARKERS:
        try:
            if mod.find(rel) is not None:
                out.append(why)
        except Exception:
            continue
    try:
        p = mod.find("descr_sm_factions.txt")
    except Exception:
        p = None
    if p is not None:
        try:
            if feraljson.looks_like(read_text(p)):
                out.append("descr_sm_factions.txt is JSON")
        except OSError:
            pass
    return out


def is_rr(mod) -> bool:
    return bool(signals(mod))


def script_in_rr(path) -> bool:
    """Whether a script file sits in a Rome Remastered data tree: the nearest folder above it called data
    holds one of RR's marker files. Used to read it with the converter's rr-text profile."""
    from pathlib import Path
    p = Path(path).resolve()
    for d in p.parents:
        if d.name.lower() == "data":
            return any((d / rel).is_file() for rel, _why in MARKERS)
    return False


def file_note(name: str) -> Optional[str]:
    """What a data file is to Rome Remastered, if it's one of RR's own or one it changed."""
    low = name.replace("\\", "/").lower()
    for table in (FILES, CHANGED):
        for k, v in table.items():
            if k.lower() == low:
                return v
    return None
