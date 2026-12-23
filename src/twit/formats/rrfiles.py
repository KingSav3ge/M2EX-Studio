"""Readers and checks for Rome Remastered's remaining data files.

Each ``check_*`` takes a file's text and returns findings as dicts (code, severity, message, line). The
formats and the valid names come from Feral's data file guides (github.com/FeralInteractive/romeremastered,
documentation/data_file_guides): toggles.md, feral_descr_movement_multipliers.md, feral_descr_grass_textures.md,
feral_descr_grass_usage.md, feral_descr_tonemap_lut.md, feral_descr_reputations_and_relations.md,
feral_descr_ai_personality.md and descr_sm_resources.md. The guides give one example of each file; where a
guide doesn't say (the individual toggle files' lines), the reader accepts both ``name :: 1`` and ``name 1``.
"""
from __future__ import annotations

import difflib
import re
from typing import Dict, List, Optional, Set, Tuple

from .text import clean_lines

Finding = Dict[str, object]


def _f(code: str, sev: str, msg: str, line: Optional[int] = None) -> Finding:
    return {"code": code, "severity": sev, "message": msg, "line": line}


def _num(s: str) -> Optional[float]:
    try:
        return float(s)
    except ValueError:
        return None


def _near(word: str, names) -> str:
    m = difflib.get_close_matches(word, list(names), n=1, cutoff=0.75)
    return f" Did you mean {m[0]}?" if m else ""


def _split_list(rest: str) -> List[str]:
    return [w for w in re.split(r"[\s,]+", rest.strip()) if w]


# -- toggles/ -------------------------------------------------------------------------------------------------

TOGGLES: Dict[str, List[str]] = {
    "ai improvements": ["improved ai", "improved battle ai"],
    "battle": ["autoresolve improvements", "romano-british units", "night battles", "unlimited men",
               "rain affects flames", "improved routing", "misc battle improvements", "friendly spear passthrough",
               "reduce collider climbing walls", "elephant collision", "reorder unit group",
               "enhanced locked group attack"],
    "camera": ["modern camera"],
    "campaign": ["squalor effects", "barb bonuses", "upkeep costs", "construction costs", "slave distribution",
                 "ambushes", "tavern changes", "improved historical disasters", "normalised disaster radius",
                 "base or bi storms", "disaster tail off", "mercenary retraining", "edit automanaged settlement",
                 "blockaded navy", "settlement condition", "remastered education", "gradual trait loss",
                 "dismissable agents"],
    "diplomacy": ["protectorate", "improved diplomacy"],
    "end turn": ["end_turn"],
    "population balancing": ["normalised pop reduction"],
    "trade": ["merchants", "embargo", "resource_quantity", "trade_anywhere"],
    "unit balancing": ["unit_balancing", "hiding general"],
}
TOGGLE_FEATURES: Set[str] = {f for fs in TOGGLES.values() for f in fs}


def _toggle_lines(text: str):
    """(n, name, value) for every 'name :: value' or 'name value' line ('//' comments too)."""
    for n, s in clean_lines(text):
        s = s.split("//")[0].strip()
        if not s:
            continue
        m = re.match(r"(.+?)\s*::\s*(\S+)$", s) or re.match(r"(.+?)\s+(-?\d+)$", s)
        yield (n, m.group(1).strip().lower(), m.group(2)) if m else (n, s.lower(), None)


def check_toggle_states(text: str) -> List[Finding]:
    """toggles/toggle button states.txt: a toggle's name, then enabled :: 0|1 and default :: 0|1."""
    out, current, seen = [], None, {}
    for n, name, value in _toggle_lines(text):
        if value is None:
            current = name
            if name not in TOGGLES:
                out.append(_f("rr.toggle_unknown", "warning", f"{name} isn't one of RR's toggles ("
                              + ", ".join(TOGGLES) + ")." + _near(name, TOGGLES), n))
            seen.setdefault(name, set())
            continue
        if name not in ("enabled", "default"):
            out.append(_f("rr.toggle_line", "warning", f"'{name}' isn't enabled or default.", n))
        elif current is None:
            out.append(_f("rr.toggle_line", "error", f"{name} comes before any toggle's name.", n))
        elif value not in ("0", "1"):
            out.append(_f("rr.toggle_value", "error", f"{current}: {name} should be 0 or 1, not {value}.", n))
        else:
            seen[current].add(name)
    for t, keys in seen.items():
        for k in ("enabled", "default"):
            if t in TOGGLES and k not in keys:
                out.append(_f("rr.toggle_line", "note", f"{t} has no {k} line; the game's own value is used."))
    return out


def check_toggle_file(text: str, toggle: str) -> List[Finding]:
    """toggles/classic/<toggle>.txt or toggles/remastered/<toggle>.txt: each feature 0 or 1."""
    out = []
    known = TOGGLES.get(toggle)
    for n, name, value in _toggle_lines(text):
        if value is None or value not in ("0", "1"):
            out.append(_f("rr.toggle_value", "error", f"{name}: should be a feature name and 0 or 1.", n))
        elif known is not None and name not in known:
            where = next((t for t, fs in TOGGLES.items() if name in fs), None)
            out.append(_f("rr.toggle_feature_unknown", "warning",
                          f"{name} isn't one of the {toggle} toggle's features"
                          + (f" (it is in {where}.txt)" if where else "") + "." + _near(name, known), n))
    return out


# -- feral_descr_movement_multipliers.txt ----------------------------------------------------------------------

MOVE_CATEGORIES = ["infantry", "cavalry", "siege", "ship", "handler"]
MOVE_CLASSES = ["heavy", "light", "skirmish", "spearmen", "missile"]
MOVE_CHARACTERS = ["spy", "assassin", "diplomat", "merchant", "admiral", "army_captain", "general", "named_character"]


def _groups(text: str, headers) -> Tuple[Dict[str, Dict[str, List[str]]], Set[int]]:
    """Shorthand groups: a header line (category_types, climate_types...) then 'name a, b, c' lines until the
    next keyword line. Returns {header: {name: members}} and the lines used."""
    groups: Dict[str, Dict[str, List[str]]] = {h: {} for h in headers}
    used: Set[int] = set()
    current = None
    for n, s in clean_lines(text):
        w = s.split(None, 1)
        if w[0] in headers and len(w) == 1:
            current = w[0]
            used.add(n)
            continue
        if current and len(w) == 2 and "," in w[1] or (current and len(w) == 2 and w[0] not in KEYWORDS):
            groups[current][w[0].lower()] = [x.lower() for x in _split_list(w[1])]
            used.add(n)
            continue
        current = None
    return groups, used


KEYWORDS = {"multiplier", "category", "class", "type", "name", "map", "climate", "season", "weather", "daytime"}


def check_movement(text: str) -> List[Finding]:
    out = []
    g, used = _groups(text, ("category_types", "class_types", "character_types"))
    cats = set(MOVE_CATEGORIES) | set(g["category_types"])
    classes = set(MOVE_CLASSES) | set(g["class_types"])
    chars = set(MOVE_CHARACTERS) | set(g["character_types"])
    seen_character = False
    have_mult = False
    for n, s in clean_lines(text):
        if n in used:
            continue
        w = s.split(None, 1)
        key, rest = w[0].lower(), (w[1].strip() if len(w) > 1 else "")
        if key == "multiplier":
            have_mult = True
            v = _num(rest)
            if v is None or v <= 0:
                out.append(_f("rr.movement_value", "error", f"multiplier {rest} should be a number above 0.", n))
        elif key in ("category", "class", "type"):
            if not have_mult:
                out.append(_f("rr.movement_order", "error", f"{key} comes before any multiplier line.", n))
            names = {"category": cats, "class": classes, "type": chars}[key]
            for w in _split_list(rest):
                if w.lower() not in names:
                    out.append(_f("rr.movement_name", "warning", f"{key} {w} isn't a {key} the game knows or a "
                                  f"group defined in the file." + _near(w.lower(), names), n))
            if key == "type":
                seen_character = True
            elif seen_character:
                out.append(_f("rr.movement_order", "error", "Unit multipliers (category, class) must come before "
                              "character multipliers (type); this one comes after.", n))
        else:
            out.append(_f("rr.movement_line", "warning", f"'{key}' isn't a line this file has.", n))
    return out


# -- feral_descr_grass_textures.txt and feral_descr_grass_usage.txt --------------------------------------------

GRASS_SPRITE_FIELDS = ["height", "width", "top_position", "u0", "v0", "u1", "v1", "u2", "v2",
                       "colour_hue", "colour_sat", "colour_val"]
GRASS_CLIMATES = ["test_climate", "sandy_desert", "rocky_desert", "temperate_grassland_fertile",
                  "temperate_grassland_infertile", "temperate_forest_open", "temperate_forest_deep", "swamp",
                  "highland", "alpine", "sub_arctic", "semi_arid"]
GRASS_SEASONS = ["summer", "winter"]
GRASS_GROUND = ["grass_short", "grass_long", "sand", "rock", "forest_dense", "scrub_dense", "swamp", "mud",
                "mud_road", "stone_road", "water", "ice", "snow", "wood", "dirt"]


def _blocks(text: str):
    """(n, depth, words) for each line, with braces counted; '{' and '}' lines come back with words []."""
    depth = 0
    for n, s in clean_lines(text):
        for part in re.split(r"([{}])", s):
            part = part.strip()
            if not part:
                continue
            if part == "{":
                depth += 1
            elif part == "}":
                depth -= 1
            else:
                yield n, depth, part.split()
    if depth != 0:
        yield 0, depth, ["__unbalanced__"]


def read_grass_textures(text: str) -> Tuple[Dict[str, Set[str]], List[Finding]]:
    """{texture path (lower case): sprite names} and findings."""
    textures: Dict[str, Set[str]] = {}
    out: List[Finding] = []
    tex = sprite = None
    fields: Dict[str, float] = {}
    sprite_line = 0

    def end_sprite():
        if sprite is None:
            return
        missing = [k for k in GRASS_SPRITE_FIELDS if k not in fields]
        if missing:
            out.append(_f("rr.grass_sprite_field", "error", f"sprite {sprite} has no {', '.join(missing)}.",
                          sprite_line))
    for n, depth, w in _blocks(text):
        if w == ["__unbalanced__"]:
            out.append(_f("rr.braces", "error", "feral_descr_grass_textures.txt's { and } don't pair up."))
            break
        if w[0] == "texture" and depth == 0 and len(w) > 1:
            end_sprite()
            tex, sprite = w[1].lower(), None
            textures.setdefault(tex, set())
        elif w[0] == "sprite" and depth == 1 and len(w) > 1 and tex:
            end_sprite()
            sprite, fields, sprite_line = w[1], {}, n
            if w[1].lower() in textures[tex]:
                out.append(_f("rr.grass_sprite_twice", "warning", f"sprite {w[1]} is in {tex} twice.", n))
            textures[tex].add(w[1].lower())
            if len(textures[tex]) == 33:
                out.append(_f("rr.grass_sprites_max", "error", f"{tex} has more than 32 sprites; the game "
                              "takes at most 32 per texture.", n))
        elif depth == 2 and sprite:
            v = _num(w[1]) if len(w) > 1 else None
            if w[0] not in GRASS_SPRITE_FIELDS:
                out.append(_f("rr.grass_sprite_field", "warning", f"sprite {sprite}: '{w[0]}' isn't a sprite "
                              "field." + _near(w[0], GRASS_SPRITE_FIELDS), n))
            elif v is None:
                out.append(_f("rr.grass_value", "error", f"sprite {sprite}: {w[0]} should be a number.", n))
            else:
                fields[w[0]] = v
                if (w[0].startswith(("u", "v", "colour_")) or w[0] == "top_position") and not 0 <= v <= 1:
                    out.append(_f("rr.grass_value", "warning", f"sprite {sprite}: {w[0]} {w[1]} is outside 0 to 1.",
                                  n))
    end_sprite()
    return textures, out


def check_grass_usage(text: str, textures: Optional[Dict[str, Set[str]]] = None) -> List[Finding]:
    out: List[Finding] = []
    stack: List[str] = []           # climate, season, ground_type names at depth 0, 1, 2
    tex = None
    for n, depth, w in _blocks(text):
        if w == ["__unbalanced__"]:
            out.append(_f("rr.braces", "error", "feral_descr_grass_usage.txt's { and } don't pair up."))
            break
        stack = stack[:depth]
        key = w[0].lower()
        if depth == 0:
            if key != "climate" or len(w) < 2:
                out.append(_f("rr.grass_line", "warning", f"'{' '.join(w)}' should be climate <name>.", n))
            elif w[1] not in GRASS_CLIMATES:
                out.append(_f("rr.grass_name", "error", f"climate {w[1]} isn't one the game knows."
                              + _near(w[1], GRASS_CLIMATES), n))
            stack.append(w[1] if len(w) > 1 else "")
        elif depth == 1:
            if key not in GRASS_SEASONS:
                out.append(_f("rr.grass_name", "error", f"season {w[0]} isn't summer or winter.", n))
            stack.append(key)
            tex = None
        elif depth == 2:
            if key == "texture" and len(w) > 1:
                tex = w[1].lower()
                if textures is not None and tex not in textures:
                    out.append(_f("rr.grass_texture_unknown", "error", f"texture {w[1]} isn't in "
                                  "feral_descr_grass_textures.txt.", n))
            elif key == "ground_type" and len(w) > 1:
                if w[1] not in GRASS_GROUND:
                    out.append(_f("rr.grass_name", "error", f"ground_type {w[1]} isn't one the game knows."
                                  + _near(w[1], GRASS_GROUND), n))
                stack.append(w[1])
            else:
                out.append(_f("rr.grass_line", "warning", f"'{w[0]}' isn't texture or ground_type.", n))
        elif depth == 3:
            if key == "scale":
                if len(w) < 2 or _num(w[1]) is None or _num(w[1]) <= 0:
                    out.append(_f("rr.grass_value", "error", "scale should be a number above 0.", n))
            elif key == "sprite":
                if len(w) < 3 or _num(w[2]) is None or _num(w[2]) < 0:
                    out.append(_f("rr.grass_value", "error", "sprite needs a name and a weighting (a number).", n))
                elif textures is not None and tex in textures and w[1].lower() not in textures[tex]:
                    out.append(_f("rr.grass_sprite_unknown", "error", f"sprite {w[1]} isn't in texture {tex}.", n))
                if tex is None:
                    out.append(_f("rr.grass_line", "error", f"sprite {w[1] if len(w) > 1 else ''} comes before "
                                  "this season's texture line.", n))
            else:
                out.append(_f("rr.grass_line", "warning", f"'{w[0]}' isn't scale or sprite.", n))
    return out


# -- feral_descr_tonemap_lut.txt --------------------------------------------------------------------------------

LUT_CLIMATES = GRASS_CLIMATES + ["default"]
LUT_SEASONS = GRASS_SEASONS
LUT_WEATHERS = ["calm", "hazy", "dense_fog", "light_fog", "rain_drizzle", "rain_storm", "sand_storm",
                "snow_falling", "blizzard"]
LUT_DAYTIMES = ["midnight", "sunrise", "mid_morning", "morning", "midday", "sunset", "mid_evening", "night"]


def check_tonemap(text: str) -> List[Finding]:
    out = []
    g, used = _groups(text, ("climate_types", "weather_types", "daytime_types"))
    for h, valid in (("climate_types", LUT_CLIMATES), ("weather_types", LUT_WEATHERS),
                     ("daytime_types", LUT_DAYTIMES)):
        for name, members in g[h].items():
            for m in members:
                if m not in valid:
                    out.append(_f("rr.tonemap_name", "warning", f"{h} {name}: {m} isn't one the game knows."
                                  + _near(m, valid)))
    names = {"climate": set(LUT_CLIMATES) | set(g["climate_types"]), "season": set(LUT_SEASONS),
             "weather": set(LUT_WEATHERS) | set(g["weather_types"]),
             "daytime": set(LUT_DAYTIMES) | set(g["daytime_types"])}
    have_name = False
    for n, s in clean_lines(text):
        if n in used:
            continue
        w = s.split(None, 1)
        key, rest = w[0].lower(), (w[1] if len(w) > 1 else "")
        if key == "name":
            have_name = True
            if not rest:
                out.append(_f("rr.tonemap_line", "error", "name has no texture.", n))
        elif key in names:
            if not have_name:
                out.append(_f("rr.tonemap_line", "error", f"{key} comes before any name line.", n))
            for v in _split_list(rest):
                if v.lower() not in names[key]:
                    out.append(_f("rr.tonemap_name", "warning", f"{key} {v} isn't one the game knows or a group "
                                  "defined in the file." + _near(v.lower(), names[key]), n))
        elif key == "map":
            if not have_name:
                out.append(_f("rr.tonemap_line", "error", "map comes before any name line.", n))
        else:
            out.append(_f("rr.tonemap_line", "warning", f"'{key}' isn't a line this file has.", n))
    return out


# -- feral_descr_reputations_and_relations.txt ------------------------------------------------------------------

REPUTATION_KEYS = ("circumstance", "rebel_type", "type")
BRIBE_TYPES = ["character", "army", "fort", "settlement"]
TRADE_KEYS = ["income_multiplier", "cap", "embargo_penalty"]


def check_reputations(text: str) -> List[Finding]:
    out, pending = [], None
    for n, s in clean_lines(text):
        w = s.split()
        key = w[0].lower()
        if key in REPUTATION_KEYS:
            if pending:
                out.append(_f("rr.reputation_value", "error", f"{pending[0]} {pending[1]} has no value line.",
                              pending[2]))
            if len(w) < 2:
                out.append(_f("rr.reputation_line", "error", f"{key} has no name.", n))
            elif key != "circumstance" and w[1].lower() not in BRIBE_TYPES:
                out.append(_f("rr.reputation_line", "warning", f"{key} {w[1]} isn't one of "
                              + ", ".join(BRIBE_TYPES) + ".", n))
            pending = (key, w[1] if len(w) > 1 else "", n)
        elif key == "value" or key in TRADE_KEYS:
            if len(w) < 2 or _num(w[1]) is None:
                out.append(_f("rr.reputation_value", "error", f"{key} should be a number.", n))
            if key == "value":
                if pending is None:
                    out.append(_f("rr.reputation_line", "error", "value comes without a circumstance or type "
                                  "line before it.", n))
                pending = None
        else:
            out.append(_f("rr.reputation_line", "warning", f"'{key}' isn't a line this file has.", n))
    if pending:
        out.append(_f("rr.reputation_value", "error", f"{pending[0]} {pending[1]} has no value line.", pending[2]))
    return out


# -- feral_descr_ai_personality.txt -----------------------------------------------------------------------------

AI_BUILDING_FIELDS = ["population_growth_bonus", "population_loyalty_bonus", "population_health_bonus",
                      "trade_base_income_bonus", "trade_level_bonus", "trade_fleet", "taxable_income_bonus",
                      "mine_resource_level", "farming_level", "road_level", "gate_strength", "gate_defenses",
                      "wall_level", "tower_level", "stage_games", "stage_races", "weapon_bladed", "weapon_missile",
                      "armour", "population_fire_risk_bonus", "bodyguard", "recruits_morale_bonus",
                      "recruits_experience_bonus", "happiness_bonus", "law_bonus"]
AI_MILITARY_FIELDS = ["mass", "infantry_light", "infantry_heavy", "infantry_missile", "infantry_spearmen",
                      "cavalry_light", "cavalry_heavy", "cavalry_missile", "siege_artillery", "special",
                      "sally_agression", "sally_desperate", "attack_risk_taker", "subterfuge_risk_taker"]
AI_DIPLOMATIC_FIELDS = ["dogmatism", "openness", "flexibility", "aggresiveness", "nationalism", "stability",
                        "independence"]          # in this order; aggresiveness is spelt as the game spells it
_AI_KINDS = {"building_priority": AI_BUILDING_FIELDS, "military_priority": AI_MILITARY_FIELDS,
             "diplomatic_priority": AI_DIPLOMATIC_FIELDS}


def read_ai_personality(text: str) -> Tuple[Dict[str, Set[str]], Dict[str, int], List[Finding]]:
    """({kind: profile names}, {personality: line}, findings)."""
    out: List[Finding] = []
    profiles: Dict[str, Set[str]] = {k: set() for k in _AI_KINDS}
    personalities: Dict[str, int] = {}
    refs: List[Tuple[str, str, str, int]] = []      # personality, kind, profile, line
    kind = prof = person = None
    last_dip = -1
    for n, s in clean_lines(text):
        w = s.split()
        key = w[0].lower()
        arg = w[1] if len(w) > 1 else ""
        if key == "personality":
            person, kind, prof = arg.lower(), None, None
            if person in personalities:
                out.append(_f("rr.ai_personality_twice", "warning", f"personality {arg} is defined twice.", n))
            personalities[person] = n
            continue
        if key in _AI_KINDS:
            if person is not None and kind is None and prof is None:
                refs.append((person, key, arg.lower(), n))
                continue
            person = None
            kind, prof, last_dip = key, arg.lower(), -1
            if prof in profiles[key]:
                out.append(_f("rr.ai_personality_twice", "warning", f"{key} {arg} is defined twice.", n))
            profiles[key].add(prof)
            continue
        if person is not None:
            out.append(_f("rr.ai_personality_line", "warning", f"personality {person}: '{key}' isn't "
                          "building_priority, military_priority or diplomatic_priority.", n))
            continue
        if kind is None:
            out.append(_f("rr.ai_personality_line", "warning", f"'{key}' comes before any priority line.", n))
            continue
        fields = _AI_KINDS[kind]
        if key not in fields:
            out.append(_f("rr.ai_personality_field", "error", f"{kind} {prof}: '{key}' isn't one of its fields."
                          + _near(key, fields), n))
            continue
        v = _num(arg)
        if v is None:
            out.append(_f("rr.ai_personality_value", "error", f"{kind} {prof}: {key} should be a number.", n))
        elif kind == "diplomatic_priority":
            if not 0 <= v <= 100:
                out.append(_f("rr.ai_personality_value", "warning", f"{prof}: {key} {arg} is outside 0 to 100.", n))
            i = fields.index(key)
            if i < last_dip:
                out.append(_f("rr.ai_personality_order", "error", f"diplomatic_priority {prof}: {key} comes after "
                              f"{fields[last_dip]}; the parser reads these fields in the order "
                              + ", ".join(fields) + ".", n))
            last_dip = max(last_dip, i)
    for person, k, p, n in refs:
        if p not in profiles[k]:
            out.append(_f("rr.ai_personality_unknown", "error", f"personality {person}: {k} {p} isn't defined in "
                          "the file.", n))
    for person in personalities:
        got = {k for pp, k, _p, _n in refs if pp == person}
        missing = [k for k in _AI_KINDS if k not in got]
        if missing:
            out.append(_f("rr.ai_personality_line", "error", f"personality {person} has no "
                          + ", ".join(missing) + ".", personalities[person]))
    return profiles, personalities, out


# -- descr_sm_resources.txt in RR's JSON form --------------------------------------------------------------------

RESOURCE_SUBTYPES = ["hidden", "slaves", "mineable", "none"]


def read_resources_json(obj) -> Tuple[Dict[str, int], Dict[str, Set[str]], List[Finding]]:
    """({resource: line}, {tag: resources}, findings) from feraljson.loads of descr_sm_resources.txt."""
    out: List[Finding] = []
    names: Dict[str, int] = {}
    tags: Dict[str, Set[str]] = {}
    if not isinstance(obj, dict):
        return names, tags, [_f("rr.resources_shape", "error", 'descr_sm_resources.txt should be "name": { ... } '
                                "entries.")]
    for name, e in obj.items():
        ln = getattr(obj, "lines", {}).get(name)
        names[name.lower()] = ln or 0
        if not isinstance(e, dict):
            out.append(_f("rr.resources_shape", "error", f"{name} should be a {{ }}.", ln))
            continue
        sub = e.get("subtype")
        if sub is not None and sub not in RESOURCE_SUBTYPES:
            out.append(_f("rr.resource_subtype", "error", f"{name}: subtype {sub!r} isn't one of "
                          + ", ".join(RESOURCE_SUBTYPES) + ".", ln))
        for k in ("tier", "trade value"):
            v = e.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                out.append(_f("rr.resource_value", "error", f"{name}: {k} should be a number.", ln))
        t = e.get("tags")
        if t is not None and not isinstance(t, list):
            out.append(_f("rr.resource_value", "error", f"{name}: tags should be a [ ] list.", ln))
        for tag in t or ():
            if isinstance(tag, str):
                tags.setdefault(tag.lower(), set()).add(name.lower())
        for k in ("mining tooltip", "mine model"):
            if k in e and sub not in (None, "mineable"):
                out.append(_f("rr.resource_value", "note", f"{name}: {k} applies only to mineable resources.", ln))
        for k in ("base turns", "pop impact"):
            if k in e and sub not in (None, "slaves"):
                out.append(_f("rr.resource_value", "note", f"{name}: {k} applies only to slave resources.", ln))
    return names, tags, out


def resource_models(obj) -> List[Tuple[str, str, Optional[int]]]:
    """(resource, model path, line) for the mine, quantity and default models."""
    out = []
    if not isinstance(obj, dict):
        return out
    for name, e in obj.items():
        if not isinstance(e, dict):
            continue
        ln = getattr(obj, "lines", {}).get(name)
        for k in ("mine model", "default model"):
            if isinstance(e.get(k), str):
                out.append((name, e[k], ln))
        q = e.get("quantity models")
        if isinstance(q, dict):
            out += [(name, path, ln) for path in q]
    return out
