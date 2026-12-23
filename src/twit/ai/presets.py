"""Campaign and battle AI presets: whole behaviours built from a few settings.

A campaign AI preset writes a complete faction_ai_label - its defend and
invasion ladders - from knobs a modder can reason about: how aggressive,
how cautious, how loyal to allies, how hard on a human player at each
difficulty, how eager for peace when losing. Each built-in preset is a set
of those knobs plus the descr_strat personas that suit it. Any knob can be
changed when building, so a preset is a starting point, not a cage.

A battle AI preset is a set of config_ai_battle.xml values (and how they
change per difficulty).

The ladders and numbers here are TWIT's own, written from how the engine
reads the file (schema.py). They have been checked offline only (the
decision tester, cai_eval.py); how they play is for the game to show.
"""
from __future__ import annotations

import copy
from typing import Dict, List, Optional

from .schema import DIFFICULTIES

KNOBS = {
    "aggression": (0.5, "0 to 1: how readily the faction starts and presses wars"),
    "caution": (0.5, "0 to 1: how much stronger it wants to be on the frontier before attacking"),
    "opportunism": (0.5, "0 to 1: how much it goes after neighbours already busy in other wars"),
    "loyalty": (0.7, "0 to 1: the chance each turn that it leaves an ally alone"),
    "peace_seeking": (0.5, "0 to 1: how soon it asks for peace when a war goes badly"),
    "human_pressure": (0.5, "0 to 1: how hard it plans attacks on a human player as difficulty rises"),
    "rebels": (0.6, "0 to 1: how eager it is to take rebel settlements"),
    "max_wars": (1, "how many wars it may already be in when it picks a new one"),
    "early_peace_turns": (5, "turns at the start with no new wars except on rebels"),
    "naval": (True, "naval and forced invasions may override a decision"),
    "seek_protection": (False, "asks to become a protectorate when a war is hopeless"),
    "hostile_religions": ([], "religions it is more eager to attack (names from descr_religions.txt)"),
    "zeal": (0.0, "0 to 1: how much more eager it is to attack those religions"),
    "stalemate_peace": (0.0, "0 to 1 (0.8.1): the chance each turn that it asks for peace in a war where neither side "
                             "has the edge on the frontier"),
}

PRESETS: Dict[str, dict] = {
    "balanced": {"about": "A sound all-rounder: expands when clearly stronger, keeps its alliances most of the "
                          "time, defends sensibly.",
                 "knobs": {}, "personas": ("balanced", "smith", "neutral")},
    "expansionist": {"about": "Wants land: starts wars on a smaller edge, keeps more wars going, presses humans.",
                     "knobs": {"aggression": 0.85, "caution": 0.3, "opportunism": 0.7, "loyalty": 0.5,
                               "max_wars": 2, "human_pressure": 0.7, "rebels": 0.9, "peace_seeking": 0.3},
                     "personas": ("balanced", "genghis", "opportunist")},
    "defensive": {"about": "Holds what it has: fortifies against stronger neighbours, rarely starts wars, "
                           "makes peace early.",
                  "knobs": {"aggression": 0.2, "caution": 0.85, "opportunism": 0.2, "loyalty": 0.9,
                            "max_wars": 0, "peace_seeking": 0.85, "human_pressure": 0.3, "rebels": 0.5},
                  "personas": ("fortified", "henry", "loyal")},
    "opportunist": {"about": "Strikes neighbours already at war elsewhere; alliances last while they pay.",
                    "knobs": {"aggression": 0.6, "caution": 0.45, "opportunism": 1.0, "loyalty": 0.35,
                              "max_wars": 1, "peace_seeking": 0.6},
                    "personas": ("trader", "napoleon", "opportunist")},
    "loyal_ally": {"about": "Keeps its word: almost never turns on allies, joins wars against allies' enemies.",
                   "knobs": {"aggression": 0.45, "caution": 0.6, "loyalty": 0.98, "opportunism": 0.3,
                             "peace_seeking": 0.5},
                   "personas": ("comfortable", "henry", "loyal")},
    "zealot": {"about": "Holy war: much keener on the religions you name, stubborn in its wars.",
               "knobs": {"aggression": 0.7, "caution": 0.45, "zeal": 0.8, "peace_seeking": 0.2, "loyalty": 0.8},
               "personas": ("religious", "caesar", "steadfast")},
    "merchant": {"about": "Prefers trade to war: wars only on a large edge, seeks peace fast.",
                 "knobs": {"aggression": 0.25, "caution": 0.8, "opportunism": 0.3, "loyalty": 0.85,
                           "peace_seeking": 0.9, "max_wars": 0, "human_pressure": 0.25},
                 "personas": ("trader", "mao", "steadfast")},
    "horde": {"about": "All attack: little caution, few friends, many wars at once.",
              "knobs": {"aggression": 1.0, "caution": 0.15, "opportunism": 0.8, "loyalty": 0.2, "max_wars": 3,
                        "peace_seeking": 0.1, "human_pressure": 0.9, "naval": False},
              "personas": ("balanced", "genghis", "treacherous")},
    "minor_power": {"about": "Small and careful: fortifies, avoids wars, asks stronger neighbours for protection.",
                    "knobs": {"aggression": 0.15, "caution": 0.9, "opportunism": 0.25, "loyalty": 0.9,
                              "max_wars": 0, "peace_seeking": 0.95, "seek_protection": True, "rebels": 0.4},
                    "personas": ("fortified", "smith", "loyal")},
}


def knobs_for(preset: str = "balanced", **changes) -> dict:
    if preset not in PRESETS:
        raise ValueError(f"no preset called {preset}; there are {', '.join(PRESETS)}")
    k = {name: copy.deepcopy(default) for name, (default, _d) in KNOBS.items()}
    k.update(PRESETS[preset]["knobs"])
    for name, v in changes.items():
        if name not in KNOBS:
            raise ValueError(f"no setting called {name}; the settings are {', '.join(KNOBS)}")
        k[name] = v
    for name in ("aggression", "caution", "opportunism", "loyalty", "peace_seeking", "human_pressure", "rebels",
                 "zeal", "stalemate_peace"):
        k[name] = max(0.0, min(1.0, float(k[name])))
    k["max_wars"] = max(0, int(k["max_wars"]))
    k["early_peace_turns"] = max(0, int(k["early_peace_turns"]))
    return k


def _r(x: float, n: int = 2) -> str:
    s = f"{x:.{n}f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def _e(note, mn=None, mx=None, att=None) -> dict:
    return {"min": {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in (mn or {}).items()},
            "max": {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in (mx or {}).items()},
            "attitude": {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in (att or {}).items()},
            "note": note}


def build_label(name: str, preset: str = "balanced", knobs: Optional[dict] = None,
                game: str = "m2ex") -> dict:
    """A whole label from a preset and any knob changes."""
    k = knobs_for(preset, **(knobs or {}))
    ag, ca, op, lo, ps, hp, rb, zl = (k[x] for x in ("aggression", "caution", "opportunism", "loyalty",
                                                     "peace_seeking", "human_pressure", "rebels", "zeal"))
    need = 1.0 + 1.4 * ca - 0.5 * ag          # frontier edge wanted before a new war (about 0.75 to 2.4)
    base_pri = int(150 + 450 * ag)
    force = "true" if k["naval"] else "false"
    defend: List[dict] = [
        _e("TWIT: rebels - always at war, little defence needed", {"target_faction": "slave"},
           {"target_faction": "slave"}, {"at_war": True, "defense": "defend_minimal"}),
        _e("TWIT: early game, a faction that isn't a neighbour - minimal defence", {"num_settlements": 1},
           {"stance": "Neutral", "is_neighbour": False, "turn_number": max(10, k["early_peace_turns"] * 2)},
           {"defense": "defend_minimal"}),
    ]
    if k["seek_protection"]:
        defend.append(_e("TWIT: hopeless war (they border all our lands and are far stronger) - ask for "
                         "protection", {"stance": "AtWar", "borders_all_our_regions": True},
                         {"frontline_balance": 0.3, "free_strength_balance": 0.3, "target_is_shadow": False},
                         {"defense": "defend_deep", "want_peace": True, "want_be_protect": True,
                          "alliance_against": 8}))
    losing = _r(0.35 + 0.4 * ps)
    defend += [
        _e("TWIT: losing a war - defend in depth" + (", ask for peace" if ps >= 0.3 else ""),
           {"stance": "AtWar"}, {"frontline_balance": losing},
           {"defense": "defend_deep", "want_peace": ps >= 0.3, "alliance_against": int(4 + 6 * ps)}),
    ]
    if k["stalemate_peace"] > 0:
        defend.append(_e(f"TWIT: an even war - ask for peace {int(k['stalemate_peace'] * 100)}% of turns",
                         {"stance": "AtWar", "frontline_balance": "0.8"},
                         {"frontline_balance": "1.25", "rand": _r(k["stalemate_peace"])},
                         {"defense": "defend_frontline", "want_peace": True, "alliance_against": 3}))
    defend += [
        _e("TWIT: winning a war on the frontier - raid into their lands" if ag >= 0.6 else
           "TWIT: holding a war - frontline defence",
           {"stance": "AtWar", "frontline_balance": 1.2}, None,
           {"defense": "defend_raid" if ag >= 0.6 else "defend_frontline", "alliance_against": 3}),
        _e("TWIT: at war otherwise - frontline defence", {"stance": "AtWar"}, None,
           {"defense": "defend_frontline", "alliance_against": 4}),
        _e("TWIT: at peace with a far stronger neighbour - fortify", {"is_neighbour": True},
           {"frontline_balance": _r(0.4 + 0.3 * ca), "stance": "Hostile"},
           {"defense": "defend_fortified", "alliance_against": 2}),
        _e("TWIT: a friend we trust - light defence, keep the alliance", {"stance": "Allied", "trusted_ally": True},
           None, {"defense": "defend_minimal", "want_ally": True, "pts_alliance": int(5 + 15 * lo)}),
        _e("TWIT: everyone else - normal defence", None, None, {"defense": "defend_normal"}),
    ]
    invasion: List[dict] = []
    for rel in k["hostile_religions"] if zl > 0 else []:
        invasion.append(_e(f"TWIT: zeal against {rel} - more eager to attack",
                           {"target_religion": rel}, {"target_religion": rel},
                           {"invade_priority": int(300 * zl), "pts_desire": int(10 * zl), "continue": True}))
    invasion += [
        _e("TWIT: rebel settlements" if rb > 0.2 else "TWIT: rebels - leave them",
           {"target_faction": "slave"}, {"target_faction": "slave"},
           {"invade": "invade_opportunistic" if rb > 0.2 else "invade_none", "invade_priority": int(100 + 500 * rb),
            "can_force_invade": force}),
    ]
    if k["early_peace_turns"]:
        invasion.append(_e(f"TWIT: the first {k['early_peace_turns']} turns - no new wars",
                           None, {"stance": "Neutral", "turn_number": k["early_peace_turns"]},
                           {"invade": "invade_none", "can_force_invade": "false"}))
    invasion += [
        _e(f"TWIT: a trusted ally - left alone {int(lo * 100)}% of turns", {"trusted_ally": True},
           {"rand": _r(lo)}, {"invade": "invade_none", "can_force_invade": "false"}),
        _e(f"TWIT: any ally - left alone {int(min(1.0, lo + 0.1) * 100)}% of turns", {"stance": "Allied"},
           {"stance": "Allied", "rand": _r(min(1.0, lo + 0.1))}, {"invade": "invade_none"}),
    ]
    if hp > 0:
        # one row per difficulty: an attack on a human neighbour is planned on a smaller edge as difficulty rises
        for i, d in enumerate(DIFFICULTIES[2:], start=2):          # medium and up
            step = (i - 2) / (len(DIFFICULTIES) - 3)
            edge = max(0.3, need * (1.15 - 0.6 * step) - 0.4 * hp)
            busy = int(round(step * 2 * hp))
            invasion.append(_e(f"TWIT: human neighbour on {d}", {"target_human": True, "stance": "Neutral",
                                                                    "frontline_balance": _r(edge), "difficulty": d},
                               {"num_busy_enemies": busy, "difficulty": d} if game == "m2ex"
                               else {"num_enemies": busy, "difficulty": d},
                               {"invade": "invade_buildup" if step >= 0.5 else "invade_start",
                                "invade_priority": int(base_pri * (0.8 + 0.6 * step * hp)), "can_force_invade": force}))
    invasion += [
        _e("TWIT: at war and far stronger on the frontier - press the attack", {"stance": "AtWar",
                                                                               "frontline_balance": _r(need + 0.6)},
           None, {"invade": "invade_immediate", "invade_priority": base_pri + 250, "can_force_invade": force}),
        _e("TWIT: at war and stronger - build up and attack", {"stance": "AtWar", "frontline_balance": "1.0"},
           None, {"invade": "invade_buildup", "invade_priority": base_pri + 100, "can_force_invade": force}),
        _e("TWIT: at war and weaker - " + ("raid" if ag >= 0.6 else "hold"), {"stance": "AtWar"}, None,
           {"invade": "invade_raids" if ag >= 0.6 else "invade_none", "invade_priority": int(base_pri * 0.5)}),
        _e("TWIT: a neighbour we clearly outmatch - plan a war",
           {"is_neighbour": True, "frontline_balance": _r(need), "military_balance": _r(0.6 + 0.6 * ca)},
           {"num_enemies": k["max_wars"], "stance": "Hostile"},
           {"invade": "invade_buildup", "invade_priority": base_pri, "can_force_invade": force}),
    ]
    if op > 0.2:
        invasion.append(_e("TWIT: a neighbour busy in other wars - strike while it is distracted",
                           {"is_neighbour": True, "target_num_enemies": 1, "frontline_balance": _r(need * (1 - 0.4 * op))},
                           {"num_enemies": k["max_wars"], "stance": "Hostile"},
                           {"invade": "invade_opportunistic", "invade_priority": int(base_pri * (0.6 + 0.5 * op)),
                            "can_force_invade": force}))
    if ag > 0.3:
        invasion.append(_e("TWIT: a neighbour we dislike, on an even frontier - start planning",
                           {"is_neighbour": True, "frontline_balance": _r(max(0.8, need - 0.4))},
                           {"faction_standing": "-0.4", "num_enemies": k["max_wars"], "stance": "Hostile"},
                           {"invade": "invade_start", "invade_priority": int(base_pri * 0.7),
                            "can_force_invade": force}))
    invasion.append(_e("TWIT: anyone else - no invasion", None, None,
                       {"invade": "invade_none", "can_force_invade": force}))
    return {"name": name, "defend": defend, "invasion": invasion}


def personas_for(preset: str, game: str = "m2ex") -> dict:
    b, t, betray = PRESETS[preset]["personas"]
    return {"building": b, "troops": t, "betrayal": betray}


# -- battle AI ---------------------------------------------------------------------------
BAI_KNOBS = {
    "aggression": (0.5, "0 to 1: how far units go to engage and how readily the AI closes in"),
    "missile_patience": (0.5, "0 to 1: how long the AI trades missiles before closing"),
    "siege_defence": (0.5, "0 to 1: how many defenders it puts on walls and how stubbornly it holds streets"),
    "cohesion": (0.5, "0 to 1: how formed its lines must be before moving on"),
}

BAI_PRESETS = {
    "engine_defaults": {"about": "Take every setting out of the file so the engine's own defaults apply.",
                        "knobs": None},
    "balanced": {"about": "Middle values across the board.", "knobs": {}},
    "aggressive": {"about": "Closes fast, engages from further, sallies more readily.",
                   "knobs": {"aggression": 0.85, "missile_patience": 0.3, "cohesion": 0.4}},
    "cautious": {"about": "Holds formation, shoots longer, engages late.",
                 "knobs": {"aggression": 0.25, "missile_patience": 0.8, "cohesion": 0.75}},
    "siege_defender": {"about": "Mans the walls and holds the streets.",
                       "knobs": {"siege_defence": 0.9, "cohesion": 0.6}},
}


def bai_values(preset: str = "balanced", table: Optional[dict] = None, **changes) -> Dict[str, object]:
    """path -> value for config_ai_battle.xml (None takes a setting out, so the default applies)."""
    if preset not in BAI_PRESETS:
        raise ValueError(f"no battle AI preset called {preset}; there are {', '.join(BAI_PRESETS)}")
    if BAI_PRESETS[preset]["knobs"] is None:
        return {p: None for p in (table or {})}
    k = {n: d for n, (d, _x) in BAI_KNOBS.items()}
    k.update(BAI_PRESETS[preset]["knobs"])
    for n, v in changes.items():
        if n not in BAI_KNOBS:
            raise ValueError(f"no battle AI setting called {n}; the settings are {', '.join(BAI_KNOBS)}")
        k[n] = max(0.0, min(1.0, float(v)))
    ag, mp, sd, co = k["aggression"], k["missile_patience"], k["siege_defence"], k["cohesion"]
    out: Dict[str, object] = {}
    for i, d in enumerate(DIFFICULTIES):
        lift = 0.85 + 0.3 * i / (len(DIFFICULTIES) - 1)          # a little further at higher difficulty
        for loc in ("open", "settlement"):
            for cat, base in (("infantry", 180.0), ("cavalry", 250.0), ("missile", 60.0)):
                scale = (0.7 + 0.6 * ag) * lift * (0.7 if loc == "settlement" else 1.0)
                out[f"melee-manager/{loc}/{cat}/max-engage-dist/{d}"] = round(base * scale, 1)
        out[f"melee-manager/retreat-analyser/retreat-counter/{d}"] = int(round(100 * (1.3 - 0.6 * ag)))
    out["melee-manager/attack-dist-multiplier"] = round(1.5 + 1.5 * ag, 2)
    out["gta/battle-analyser/friendly-to-enemy-strength-ratio"] = round(1.1 - 0.5 * ag, 2)
    out["gta/battle-analyser/friendly-ranged-strength-multiplier"] = round(1.5 + 3.0 * mp, 2)
    out["gta/battle-analyser/friendly-ranged-strength-divisor"] = round(1.5 + 5.0 * mp, 2)
    out["gta/attack-battlegroup/formed-percentage"] = round(60 + 35 * co, 1)
    out["gta/defend-line/formed-percentage"] = int(round(60 + 35 * co))
    out["gta/defend-settlement/threat-assessment/sally-out-ratio"] = round(4.0 - 2.5 * ag, 2)
    out["deployment/settlements/expected-attack/percent-on-walls"] = round(0.25 + 0.5 * sd, 2)
    out["deployment/settlements/surprise-attack/percent-on-walls"] = round(0.1 + 0.3 * sd, 2)
    out["gta/defend-settlement/stage-configuration/defend-streets/progression-criteria/loss-ratio"] = \
        round(0.4 + 0.4 * sd, 2)
    if table:
        out = {p: v for p, v in out.items() if p in table}
    return out
