"""The engines' real limits, per game, as the engine source has them.

Many caps people quote for Medieval II and Rome no longer hold in M2EX and
REX, and many constants in the source look like caps but aren't. The
record tables (export_descr_unit.txt, descr_model_battle.txt, descr_mount.txt,
descr_ship.txt, ...) are sized up front (500 unit types, 255 battle models,
100 mounts) but grow past that when a file has more: the size is a reserve,
not a limit, in every build TWIT compared (Oct 5 2026 onwards). So this
list only holds limits whose enforcement was read in the source, and says
where each comes from so `verify()` can re-read it from a newer checkout.

Written for this project.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Optional

#: id -> facts. "kind": hard (the engine refuses or cuts past it), setting (a mod or player choice),
#: reserve (looks like a cap, isn't). "check" is (file, regex) per game whose group(1) is the value.
LIMITS: Dict[str, dict] = {
    "army_size_campaign": {
        "topic": "Units in one army on the campaign map (descr_strat armies, garrisons, navies, script spawns)",
        "kind": "setting", "m2ex": "20 or 40", "rex": "20 or 40",
        "meaning": "The player's army-size option (20, 20 with 40 in large battles, or 40) sets it. A "
                   "descr_strat.txt army with more units than the cap has the extra units skipped, with a "
                   "'There is a maximum of N units per army' line in the log. Over 20 only works for players "
                   "who picked a 40-unit mode; nothing goes past 40.",
        "check": {"both": ("src/game/army_mode.h", r"CLASSIC_CAP\s*=\s*(\d+)")},
        "values": {"classic": 20, "large": 40},
    },
    "army_size_large": {
        "topic": "Most units in one army, any mode",
        "kind": "hard", "m2ex": 40, "rex": 40,
        "meaning": "The 40-unit modes' cap, equal to MAX_UNITS_PER_ARMY in both games.",
        "check": {"both": ("src/game/army_mode.h", r"LARGE_CAP\s*=\s*(\d+)")},
    },
    "factions": {
        "topic": "Factions in a campaign",
        "kind": "setting", "m2ex": 31, "rex": 31,
        "meaning": "31 unless descr_ex.txt sets max_factions; the engine reads the number as given (no clamp in "
                   "the reader). Faction masks widen past 32 by themselves. Old saves (before world version 9) "
                   "were written with 31 slots.",
        "check": {"both": ("src/game/descr_ex.cpp", r"g_max_factions\s*=\s*(\d+)\s*;")},
    },
    "factions_per_battle": {
        "topic": "Factions in one battle", "kind": "hard", "m2ex": 8, "rex": 8,
        "meaning": "Also the most teams a battle can have (descr_ex's battle teams setting is clamped to 2..8).",
        "check": {"m2ex": ("src/game/common_types.h", r"MAX_FACTIONS_PER_BATTLE\s*=\s*(\d+)"),
                  "rex": ("src/game_rtw/common_types.h", r"MAX_FACTIONS_PER_BATTLE\s*=\s*(\d+)")},
    },
    "climates": {
        "topic": "Climates (descr_climates.txt)", "kind": "hard", "m2ex": 32, "rex": 32,
        "meaning": "Climate masks are 32-bit; the engine is built to exactly 32 climate slots.",
        "check": {"m2ex": ("src/game/battlefield/geography.h", r"CLIMATE_NUM_TYPES\s*==\s*(\d+)"),
                  "rex": ("src/game_rtw/battlefield/geography.h", r"CLIMATE_NUM_TYPES\s*==\s*(\d+)")},
    },
    "turns_per_year": {
        "topic": "Turns per year (timescale)", "kind": "hard", "m2ex": 365, "rex": 365,
        "meaning": "A calendar asking for more turns per year is cut to 365.",
        "check": {"m2ex": ("src/game/calender.cpp", r"MAX_TURNS_PER_YEAR\s*=\s*(\d+)|n > MAX_TURNS_PER_YEAR"),
                  "rex": ("src/game_rtw/calender.cpp", r"MAX_TURNS_PER_YEAR\s*=\s*(\d+)")},
    },
    "record_tables": {
        "topic": "Records in export_descr_unit.txt, descr_model_battle.txt, descr_mount.txt, descr_ship.txt, "
                 "descr_engines.txt, descr_animals.txt ...",
        "kind": "reserve", "m2ex": "no cap", "rex": "no cap",
        "meaning": "The tables start with room for 500 unit types, 255 battle models, 100 mounts, 100 ships, 128 "
                   "engines and grow when a file has more, in every compared build. The old 500-unit limit is "
                   "gone. Scripts that clone units append past it too.",
        "check": {"both": ("src/game/env/database.h", r"m_record_array\.push_default\(\)()")},
    },
}


def report(query: str = "", game: str = "") -> dict:
    q = query.lower()
    rows = []
    for key, d in LIMITS.items():
        if q and q not in key and q not in d["topic"].lower() and q not in d["meaning"].lower():
            continue
        row = {"id": key, "topic": d["topic"], "kind": d["kind"], "meaning": d["meaning"]}
        for g in ([game] if game else ("m2ex", "rex")):
            row[g] = d[g]
        rows.append(row)
    return {"limits": rows,
            "note": "Read from the engine source. Constants that look like caps but aren't enforced are left out."}


def verify(engine_source) -> Dict[str, Dict[str, Optional[str]]]:
    """Re-read each limit's value from a checkout: {id: {game: value or None (not found)}}."""
    root = Path(engine_source)
    out: Dict[str, Dict[str, Optional[str]]] = {}
    for key, d in LIMITS.items():
        out[key] = {}
        for g, (rel, rx) in d["check"].items():
            p = root / rel
            val = None
            if p.is_file():
                m = re.search(rx, p.read_text(encoding="utf-8", errors="replace"))
                if m:
                    val = next((x for x in m.groups() if x is not None), "") if m.groups() else ""
            out[key][g] = val
    return out


def army_cap(large: bool = False) -> int:
    return LIMITS["army_size_large"]["m2ex"] if large else LIMITS["army_size_campaign"]["values"]["classic"]
