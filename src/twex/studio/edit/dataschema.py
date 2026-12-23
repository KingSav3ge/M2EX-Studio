"""What the data editors know about each kind of entry: the lines a unit,
building, trait or ancillary has, what their values mean, a starting
template, the text keys each shows in game, and the checks on one entry.

The value counts here were taken from real files: every unit in the Kingdoms
Americas campaign and in DLVA has 11 (or 12) values on ``stat_pri``, 8 on
``stat_cost``, and so on.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from ...ex.units import SPACING_LABELS, _read_block
from ..formats.text import strip_comment


@dataclass(frozen=True)
class Field:
    key: str
    help: str
    parts: Tuple[str, ...] = ()          # labels of the comma-separated values
    counts: Tuple[int, ...] = ()         # how many values are allowed (empty: any)
    numeric: Tuple[int, ...] = ()        # which of them must be numbers (0-based)
    choices: Tuple[str, ...] = ()        # allowed words, for a one-word value
    required: bool = False
    repeat: bool = False                 # may appear more than once


# with 12 values, a gunpowder unit's shot set (musket_shot_set ...) comes before the last two
_WEAPON = ("attack", "charge bonus", "missile (or no)", "range", "ammunition", "weapon type",
           "tech type", "damage type", "sound type", "min. delay (ms) / shot set", "skeleton compensation",
           "")

UNIT_FIELDS: Tuple[Field, ...] = (
    Field("type", "The unit's name, used everywhere else (descr_strat, buildings, mercenaries).", required=True),
    Field("dictionary", "The key of its text in export_units.txt ({key}, {key}_descr, {key}_descr_short) "
          "and of its card pictures.", required=True),
    Field("category", "What kind of unit it is.", choices=("infantry", "cavalry", "siege", "handler",
                                                           "ship", "non_combatant"), required=True),
    Field("class", "How the AI uses it.", choices=("light", "heavy", "missile", "spearmen", "skirmish"),
          required=True),
    Field("voice_type", "Which voices it uses.", required=True),
    Field("accent", "Its accent in descr_sounds_accents.txt (optional)."),
    Field("banner", "banner faction <name> / banner holy <name> (optional).", repeat=True),
    Field("soldier", "Its battle model, the men in the unit, extra entities (animals, guns), mass.",
          ("model", "men", "extras", "mass", "radius", "height"), (4, 5, 6), (1, 2, 3, 4, 5), required=True),
    Field("soldiers", "M2EX and REX, in place of the soldier line and the armour_ug lines: men, extras, mass, radius, "
          "height; then a { } block with a skeleton line, default { models } and armour 1 { models } ... The men are "
          "drawn from the models of their armour level.",
          ("men", "extras", "mass", "radius", "height"), (2, 3, 4, 5), (0, 1, 2, 3, 4)),
    Field("officer", "An officer's battle model.", ("model",), (1,), repeat=True),
    Field("ship", "The ship model (ships only)."),
    Field("engine", "Its siege engine, from descr_engines.txt."),
    Field("animal", "Its animals (handlers)."),
    Field("mount", "Its mount, from descr_mount.txt."),
    Field("mount_effect", "Bonuses against mounts: elephant +4, camel -2 ..."),
    Field("attributes", "Its abilities, comma-separated (sea_faring, hide_forest, can_sap, frighten_foot, "
          "general_unit ...).", required=True),
    Field("move_speed_mod", "Speed change (1.0 is normal)."),
    Field("formation", "Spacing side to side and front to back in tight and loose order, ranks, formations.",
          ("side (tight)", "back (tight)", "side (loose)", "back (loose)", "ranks", "formation",
           "formation 2"), (6, 7), (0, 1, 2, 3, 4), required=True),
    Field("spacing_factor", "M2EX: how far apart the men of a crowd in battle stand; higher is looser.",
          ("factor",), (1,), (0,)),
    *(Field(k, f"M2EX: the crowd's spacing by the unit's {what}, times spacing_factor.",
            tuple(SPACING_LABELS[k]), (len(SPACING_LABELS[k]),), tuple(range(len(SPACING_LABELS[k]))))
      for k, what in (("status_spacing", "fortune in the fight"), ("fatigue_spacing", "tiredness"),
                      ("morale_spacing", "morale"))),
    Field("stat_health", "Hit points of a man, and of his mount.", ("man", "mount"), (2,), (0, 1),
          required=True),
    Field("stat_pri", "Its first weapon.", _WEAPON, (11, 12), (0, 1, 3, 4, -2, -1), required=True),
    Field("stat_pri_attr", "Its first weapon's abilities (no, ap, bp, spear, long_pike, ...).", required=True),
    Field("stat_sec", "Its second weapon.", _WEAPON, (11, 12), (0, 1, 3, 4, -2, -1), required=True),
    Field("stat_sec_attr", "Its second weapon's abilities.", required=True),
    Field("stat_ter", "A third weapon (rare).", _WEAPON, (11, 12), (0, 1, 3, 4, -2, -1)),
    Field("stat_ter_attr", "The third weapon's abilities."),
    Field("stat_pri_armour", "Armour, defence skill, shield, and the sound it makes.",
          ("armour", "defence", "shield", "sound"), (4,), (0, 1, 2), required=True),
    Field("stat_sec_armour", "The mount's or engine's armour, defence, and sound.",
          ("armour", "defence", "sound"), (3,), (0, 1), required=True),
    Field("stat_heat", "Extra fatigue in hot weather.", ("heat",), (1,), (0,), required=True),
    Field("stat_ground", "Bonuses on scrub, sand, forest and snow.", ("scrub", "sand", "forest", "snow"),
          (4,), (0, 1, 2, 3), required=True),
    Field("stat_mental", "Morale, discipline, training (and lock_morale).",
          ("morale", "discipline", "training", "lock_morale"), (3, 4), (0,), required=True),
    Field("stat_charge_dist", "How far away it starts its charge.", ("distance",), (1,), (0,), required=True),
    Field("stat_fire_delay", "Extra delay between volleys.", ("delay",), (1,), (0,), required=True),
    Field("stat_food", "Not used by the game; keep the two numbers.", ("a", "b"), (2,), (0, 1), required=True),
    Field("stat_cost", "Turns to train, cost, upkeep, weapon upgrade, armour upgrade, custom battle cost, "
          "custom battle limit, custom battle extra cost.",
          ("turns", "cost", "upkeep", "weapon upgrade", "armour upgrade", "custom cost", "custom limit",
           "custom extra"), (8,), (0, 1, 2, 3, 4, 5, 6, 7), required=True),
    Field("stat_stl", "Stealth (rare)."),
    Field("armour_ug_levels", "Armour levels it can be upgraded through.", numeric=tuple(range(8))),
    Field("armour_ug_models", "The battle model for each armour level."),
    Field("ownership", "The factions and cultures that can have it (or all).", required=True),
    Field("era", "era 0/1/2 and the factions that get it in custom battles in that era.", repeat=True),
    Field("info_pic_dir", "EOP: the faction folder its info picture is taken from."),
    Field("card_pic_dir", "EOP: the faction folder its card is taken from."),
    Field("unit_info", "EOP: hand-made stats for the info screen."),
    Field("recruit_priority_offset", "Makes the AI recruit it more (+) or less (-).", ("offset",), (1,), (0,)),
)

TRAIT_FIELDS: Tuple[Field, ...] = (
    Field("Characters", "Who can have it: family, general, spy, assassin, diplomat, admiral, merchant, "
          "priest, princess, heretic, witch, inquisitor or all (comma-separated).", required=True),
    Field("Hidden", "Not shown in game."),
    Field("ExcludeCultures", "Cultures that never get it."),
    Field("NoGoingBackLevel", "Once it reaches this level it can't drop below it."),
    Field("AntiTraits", "Traits it cancels (comma-separated)."),
    Field("Level", "A level: its name is also its title's text key.", repeat=True),
    Field("Description", "The text key of the level's description.", repeat=True),
    Field("EffectsDescription", "The text key of the level's effects line.", repeat=True),
    Field("GainMessage", "The message shown when it's gained.", repeat=True),
    Field("LoseMessage", "The message shown when it's lost.", repeat=True),
    Field("Epithet", "The text key of the name it gives (\"the Brave\").", repeat=True),
    Field("Threshold", "Points needed for the level.", ("points",), (1,), (0,), repeat=True),
    Field("Effect", "An effect and its size: Command 1, Chivalry -2 ...", ("effect", "size"), repeat=True),
)
ANCILLARY_FIELDS: Tuple[Field, ...] = (
    Field("Type", "Its group (Military, Item, Relic, Court ...).", required=True),
    Field("Transferable", "1 if it can be handed to another character.", ("0 or 1",), (1,), (0,)),
    Field("Image", "Its picture, in data/ui/ancillaries.", required=True),
    Field("Unique", "Only one in the world."),
    Field("ExcludeCultures", "Cultures that never get it."),
    Field("ExcludedAncillaries", "Ancillaries it can't be held with (comma-separated)."),
    Field("Description", "The text key of its description.", required=True),
    Field("EffectsDescription", "The text key of its effects line.", required=True),
    Field("Effect", "An effect and its size.", repeat=True),
)
TRIGGER_FIELDS: Tuple[Field, ...] = (
    Field("WhenToTest", "The event it's tested on (CharacterTurnEnd, PostBattle ...).", required=True),
    Field("Condition", "When it fires; more lines start with 'and' or 'or'."),
    Field("Affects", "A trait it adds points to: <trait> <points> Chance <percent>.", repeat=True),
    Field("AcquireAncillary", "An ancillary it gives: <ancillary> chance <percent>.", repeat=True),
)
BUILDING_FIELDS: Tuple[Field, ...] = (
    Field("levels", "The levels in order, lowest first.", required=True),
    Field("convert_to", "The level it becomes when a city turns into a castle or back.", repeat=True),
    Field("material", "wooden, stone ..."),
    Field("construction", "Turns to build.", ("turns",), (1,), (0,), repeat=True),
    Field("cost", "Cost to build.", ("cost",), (1,), (0,), repeat=True),
    Field("settlement_min", "The smallest settlement it can be built in.",
          choices=("village", "town", "large_town", "city", "large_city", "huge_city"), repeat=True),
    Field("recruit_pool", "\"unit\" starting points, points per turn, most points, experience [requires ...].",
          repeat=True),
)

FIELDS = {"units": UNIT_FIELDS, "Trait": TRAIT_FIELDS, "Ancillary": ANCILLARY_FIELDS, "Trigger": TRIGGER_FIELDS,
          "buildings": BUILDING_FIELDS}

CHARACTERS = {"family", "general", "spy", "assassin", "diplomat", "admiral", "merchant", "priest", "princess",
              "heretic", "witch", "inquisitor", "all", "named character"}


def fields_for(session, name: str) -> Dict[str, Field]:
    if session.kind.key in ("units", "buildings"):
        return {f.key: f for f in FIELDS[session.kind.key]}
    return {f.key: f for f in FIELDS.get(session.label(name)[0], ())}


def parts_of(value: str) -> List[str]:
    return [x.strip() for x in value.split(",")]


def is_number(v: str) -> bool:
    return bool(re.fullmatch(r"[-+]?(\d+(\.\d*)?|\.\d+)f?", v.strip()))


# -- templates -------------------------------------------------------------
def template(session, word: str, short: str) -> List[str]:
    k = session.kind.key
    if k == "units":
        dic = re.sub(r"\W+", "_", short).strip("_")
        return [f"type             {short}",
                f"dictionary       {dic}      ; {short}",
                "category         infantry",
                "class            light",
                "voice_type       Light",
                "soldier          Peasants, 60, 0, 1",
                "attributes       sea_faring, hide_forest, can_sap",
                "formation        1.2, 1.2, 2.4, 2.4, 4, square",
                "stat_health      1, 0",
                "stat_pri         3, 1, no, 0, 0, melee, melee_simple, piercing, knife, 25, 1",
                "stat_pri_attr    no",
                "stat_sec         0, 0, no, 0, 0, no, melee_simple, blunt, none, 25, 1",
                "stat_sec_attr    no",
                "stat_pri_armour  0, 1, 0, flesh",
                "stat_sec_armour  0, 0, flesh",
                "stat_heat        0",
                "stat_ground      0, 0, 0, 0",
                "stat_mental      3, low, untrained",
                "stat_charge_dist 30",
                "stat_fire_delay  0",
                "stat_food        60, 300",
                "stat_cost        1, 100, 50, 30, 30, 100, 4, 100",
                "armour_ug_levels 0",
                "armour_ug_models Peasants",
                "ownership        slave",
                "recruit_priority_offset 0"]
    if k == "buildings":
        lv = f"{short}_1"
        return [f"building {short}", "{", f"    levels {lv} ", "    {",
                f"        {lv} city requires factions {{ all, }} ", "        {",
                "            capability", "            {", "            }",
                "            material wooden", "            construction  2 ", "            cost  600 ",
                "            settlement_min town", "            upgrades", "            {", "            }",
                "        }", "    }", "    plugins", "    {", "    }", "}"]
    if word == "Trait":
        return [f"Trait {short}", "    Characters family", "", f"    Level {short}_1",
                f"        Description {short}_1_desc", f"        EffectsDescription {short}_1_effects_desc",
                "        Threshold  1", "", "        Effect Command  1"]
    if word == "Ancillary":
        return [f"Ancillary {short}", "    Type Court", "    Transferable  1", f"    Image {short}.tga",
                f"    Description {short}_desc", f"    EffectsDescription {short}_effects_desc",
                "    Effect Command  1"]
    # a trigger
    if k == "traits":
        return [f"Trigger {short}", "    WhenToTest CharacterTurnEnd", "", "    Condition IsGeneral", "",
                "    Affects SomeTrait  1  Chance  10"]
    return [f"Trigger {short}", "    WhenToTest CharacterTurnEnd", "", "    Condition IsGeneral", "",
            "    AcquireAncillary some_ancillary chance  10"]


# -- text keys ---------------------------------------------------------------
def string_keys(session, name: str) -> List[str]:
    """The keys in the text table an entry shows in game."""
    k = session.kind.key
    if k == "units":
        dic = (session.value(name, "dictionary") or "").split()
        return [dic[0] + s for s in ("", "_descr", "_descr_short")] if dic else []
    word, short = session.label(name)
    if word == "Trigger":
        return []
    if k == "buildings":
        out = []
        for lv in session.levels(name):
            out += [lv.name, lv.name + "_desc", lv.name + "_desc_short"]
        return out
    if word == "Trait":
        out = []
        for ln in session.lines(name):
            if ln.key == "Level":
                out.append(ln.value.split()[0] if ln.value else "")
            elif ln.key in ("Description", "EffectsDescription", "Epithet", "GainMessage", "LoseMessage"):
                if ln.value:
                    out.append(ln.value.split()[0])
        return [x for x in out if x]
    # an ancillary
    out = [short]
    for key in ("Description", "EffectsDescription"):
        v = session.value(name, key)
        if v:
            out.append(v.split()[0])
    return out


# -- checks ------------------------------------------------------------------
def problems(session, name: str) -> List[str]:
    k = session.kind.key
    word = session.label(name)[0]
    out = _field_problems(session, name)
    if k == "units":
        out += _unit_problems(session, name)
    elif k == "buildings":
        out += _building_problems(session, name)
    elif word == "Trigger":
        out += _trigger_problems(session, name)
    elif word == "Trait":
        out += _trait_problems(session, name)
    elif word == "Ancillary":
        out += _ancillary_problems(session, name)
    keys = string_keys(session, name)
    if keys and not session.has_strings():              # said once, not once for every key
        return out + [f"This mod has no text/{session.kind.strings}, so this entry's texts aren't checked: the game uses "
                      "its own copy, if it has one."]
    for key in keys:
        if session.string(key) is None:
            out.append(f"No text {{{key}}} in {session.kind.strings}: the game shows the key itself.")
    return out


def soldiers_block(session, name: str) -> Tuple[range, dict]:
    """The lines of a unit's soldiers { } block, and what it holds; an empty range without one."""
    if session.kind.key == "units":
        b = session.block(name)
        for ln in session.lines(name):
            if ln.key == "soldiers":
                stop, block = _read_block(session.text.lines[:b.stop], ln.at + 1)
                return range(ln.at + 1, stop), block
    return range(0), {}


def _field_problems(session, name: str) -> List[str]:
    fields = fields_for(session, name)
    if not fields:
        return []
    out: List[str] = []
    seen: Dict[str, int] = {}
    nested = session.kind.key == "buildings"           # buildings are checked level by level below
    inside = soldiers_block(session, name)[0]
    for ln in session.lines(name):
        if nested or ln.at in inside:
            continue
        seen[ln.key] = seen.get(ln.key, 0) + 1
        f = fields.get(ln.key)
        if f is None:
            if session.kind.key == "units":
                out.append(f"Line {ln.at + 1}: '{ln.key}' isn't a unit line the game knows.")
            elif ln.key not in ("and", "or", "not"):
                out.append(f"Line {ln.at + 1}: '{ln.key}' isn't a {session.label(name)[0].lower()} line.")
            continue
        vals = parts_of(ln.value) if (f.parts or f.numeric) else [ln.value]
        if f.counts and len(vals) not in f.counts:
            want = " or ".join(str(c) for c in f.counts)
            out.append(f"Line {ln.at + 1}: {ln.key} has {len(vals)} value(s), not {want}.")
        for i in f.numeric:
            j = i if i >= 0 else len(vals) + i
            if 0 <= j < len(vals) and vals[j] and not is_number(vals[j]):
                if i < 0:
                    label = ("min. delay (ms)", "skeleton compensation")[i + 2] if len(f.parts) > 10 else "value"
                else:
                    label = f.parts[i] if i < len(f.parts) else f"value {i + 1}"
                out.append(f"Line {ln.at + 1}: {ln.key}'s {label} '{vals[j]}' isn't a number.")
        if f.choices and ln.value.split() and ln.value.split()[0] not in f.choices:
            out.append(f"Line {ln.at + 1}: {ln.key} '{ln.value}' isn't one of {', '.join(f.choices)}.")
    if not nested:
        head = session.kind.heads[0] if session.kind.key == "units" else ""
        for f in fields.values():
            if f.required and f.key not in seen and f.key != head and not (f.key == "soldier" and "soldiers" in seen):
                out.append(f"It has no {f.key} line.")
            if not f.repeat and seen.get(f.key, 0) > 1:
                out.append(f"It has {seen[f.key]} {f.key} lines; the game reads one.")
    return out


def _owners_known(md) -> Set[str]:
    return ({x.lower() for x in md.names_of("factions")} | {x.lower() for x in md.names_of("cultures")}
            | {"all"})


def _unit_problems(session, name: str) -> List[str]:
    md = session.md
    out: List[str] = []
    models, where = md.model_names()
    for key in ("soldier", "officer"):
        for v in session.values(name, key):
            m = parts_of(v)[0] if v else ""
            if models and m and m.lower() not in models:
                out.append(f"{key} {m}: no such model in {where}.")
    for v in session.values(name, "armour_ug_models"):
        for m in parts_of(v):
            if models and m and m.lower() not in models:
                out.append(f"armour_ug_models {m}: no such model in {where}.")
    inside, pools = soldiers_block(session, name)
    if session.values(name, "soldiers"):
        if not inside or not pools["ok"] or not pools["default"]:
            out.append("soldiers: a { } block with a default { models } line has to follow it.")
        for key in ("soldier", "armour_ug_levels", "armour_ug_models"):
            if session.values(name, key):
                out.append(f"It has a soldiers block and a {key} line; the block takes its place.")
        for m in [pools.get("skeleton")] + pools.get("default", []) + [x for v in pools.get("armour", {}).values()
                                                                        for x in v]:
            if models and m and m.lower() not in models:
                out.append(f"soldiers {m}: no such model in {where}.")
    mt = session.value(name, "mount")
    mounts = {x.lower() for x in md.names_of("mounts")}
    if mt and mounts and mt.lower() not in mounts:
        out.append(f"mount {mt}: not in descr_mount.txt.")
    eng = session.value(name, "engine")
    engines = {x.lower() for x in md.names_of("engines")}
    if eng and engines and eng.lower() not in engines:
        out.append(f"engine {eng}: not in descr_engines.txt.")
    known = _owners_known(md)
    if len(known) > 1:
        for v in session.values(name, "ownership"):
            for o in parts_of(v):
                if o and o.lower() not in known:
                    out.append(f"ownership {o}: no such faction or culture.")
        for v in session.values(name, "era"):
            for o in parts_of(" ".join(v.split()[1:])):
                if o and o.lower() not in known:
                    out.append(f"era {v.split()[0] if v.split() else ''}: no faction or culture {o}.")
    acc = session.value(name, "accent")
    accents = {x.lower() for x in md.names_of("accents")}
    if acc and accents and acc.lower() not in accents:
        out.append(f"accent {acc}: not in descr_sounds_accents.txt.")
    dic = (session.value(name, "dictionary") or "").split()
    if dic:
        others = [n for n in session.names() if n != name
                  and (session.value(n, "dictionary") or "").split()[:1] == dic[:1]]
        if others:
            out.append(f"dictionary {dic[0]} is also used by {', '.join(others[:3])}: they share text and cards.")
    out += [msg for _, msg in unit_value_problems(lambda k: session.values(name, k),
                                                   (session.value(name, "category") or "").strip())]
    pools = _recruited_by(session, name)
    if pools is not None and not pools:
        out.append("Note: no building recruits it (it may come from mercenaries, a script or descr_strat).")
    return out


# the words the game accepts in unit lines (game facts; the same lists FynnTW's
# ModdingTool checks against)
WEAPON_TYPES = {"melee", "thrown", "missile", "siege_missile", "no"}
TECH_TYPES = {"melee_simple", "missile_mechanical", "melee_blade", "missile_gunpowder", "artillery_mechanical",
              "artillery_gunpowder", "no"}
DAMAGE_TYPES = {"piercing", "slashing", "blunt", "fire", "no"}
SOUND_TYPES = {"none", "knife", "mace", "axe", "sword", "spear", "no"}
VOICE_TYPES = {"general", "heavy", "medium", "light", "female", "general_1", "heavy_1", "medium_1", "light_1",
               "female_1"}
ARMOUR_SOUNDS = {"flesh", "leather", "ground", "building", "metal", "wood"}
FORMATION_STYLES = {"square", "horde", "phalanx"}
SPECIAL_FORMATIONS = {"wedge", "phalanx", "schiltrom", "shield_wall"}
ATTACK_ATTRS = {"no", "spear", "light_spear", "prec", "ap", "bp", "area", "fire", "launching", "thrown",
                "short_pike", "long_pike", "spear_bonus_12", "spear_bonus_10", "spear_bonus_8", "spear_bonus_6",
                "spear_bonus_4"}
DISCIPLINE = {"impetuous", "normal", "disciplined", "berserker", "low"}
TRAINING = {"trained", "highly_trained", "untrained"}


def unit_value_problems(values: Callable[[str], List[str]], category: str = "") -> List[Tuple[str, str]]:
    """Words in a unit's lines the game doesn't accept, and soldier counts out
    of range. ``values(key)`` gives the lines' values. Returns (key, problem)."""
    out: List[Tuple[str, str]] = []

    def bad(key, what, word, allowed):
        if word and word.lower() not in allowed:
            out.append((key, f"{key}: {what} '{word}' isn't one the game knows ({', '.join(sorted(allowed))})."))
    for v in values("voice_type")[:1]:
        bad("voice_type", "voice", v.strip(), VOICE_TYPES)
    for key in ("stat_pri", "stat_sec", "stat_ter"):
        for v in values(key)[:1]:
            p = parts_of(v)
            if len(p) >= 9:
                bad(key, "weapon type", p[5], WEAPON_TYPES)
                bad(key, "tech type", p[6], TECH_TYPES)
                bad(key, "damage type", p[7], DAMAGE_TYPES)
                bad(key, "sound type", p[8], SOUND_TYPES)
    for key in ("stat_pri_attr", "stat_sec_attr", "stat_ter_attr"):
        for v in values(key)[:1]:
            for a in parts_of(v):
                bad(key, "ability", a, ATTACK_ATTRS)
    for key, idx in (("stat_pri_armour", 3), ("stat_sec_armour", 2)):
        for v in values(key)[:1]:
            p = parts_of(v)
            if len(p) > idx:
                bad(key, "sound", p[idx], ARMOUR_SOUNDS)
    for v in values("formation")[:1]:
        p = parts_of(v)
        if len(p) >= 6:
            bad("formation", "formation", p[5], FORMATION_STYLES)
            for x in p[6:]:
                bad("formation", "second formation", x, SPECIAL_FORMATIONS | FORMATION_STYLES)
    for v in values("stat_mental")[:1]:
        p = parts_of(v)
        if len(p) >= 3:
            bad("stat_mental", "discipline", p[1], DISCIPLINE)
            bad("stat_mental", "training", p[2], TRAINING)
    for v in values("soldier")[:1]:
        p = parts_of(v)
        if len(p) >= 3 and p[1].isdigit() and p[2].isdigit():
            men, extras = int(p[1]), int(p[2])
            if category == "non_combatant":
                if not 1 <= men <= 300:
                    out.append(("soldier", f"soldier: {men} men; a non-combatant unit has 1 to 300."))
            elif not 4 <= men <= 100:
                out.append(("soldier", f"soldier: {men} men; the game takes 4 to 100 (doubled on huge unit size)."))
            if not 0 <= extras <= 300:
                out.append(("soldier", f"soldier: {extras} extras; the game takes 0 to 300."))
            if category == "handler" and men and extras / men > 3:
                out.append(("soldier", f"soldier: {extras} animals for {men} handlers; at most 3 each."))
    return out


def _recruited_by(session, name: str) -> Optional[List[str]]:
    p = session.md.data / "export_descr_buildings.txt"
    if not p.is_file():
        return None
    cache = getattr(session, "_recruited", None)
    if cache is None:
        from ..formats.text import TextDoc
        cache = {}
        for ln in TextDoc.read(p).lines:
            m = re.match(r'^\s*recruit_pool\s+"([^"]*)"', ln.split(";", 1)[0])
            if m:
                cache.setdefault(m.group(1).lower(), []).append(ln.strip())
        session._recruited = cache
    return cache.get(name.lower(), [])


def _all_levels(session) -> Dict[str, str]:
    """level name (lower case) -> building, for every building in the file."""
    out: Dict[str, str] = {}
    for n in session.names():
        for lv in session.level_names(n):
            out.setdefault(lv.lower(), session.short(n))
    return out


def _building_problems(session, name: str) -> List[str]:
    md = session.md
    out: List[str] = []
    short = session.short(name)
    listed = session.level_names(name)
    found = session.levels(name)
    found_names = [lv.name for lv in found]
    if not listed:
        out.append("It has no levels line.")
    for lv in listed:
        if lv not in found_names:
            out.append(f"The level {lv} is listed but has no body.")
    every = {}
    for n in session.names():
        if n != name:
            for lv in session.level_names(n):
                every.setdefault(lv.lower(), session.short(n))
    for lv in listed:
        if lv.lower() in every:
            out.append(f"The level {lv} is also a level of {every[lv.lower()]}; level names have to be unique.")
    units = {u.lower() for u in md.names_of("units")}
    known = _owners_known(md)
    hidden = set()
    for ln in session.text.lines[:50]:
        w = strip_comment(ln).split()
        if w[:1] == ["hidden_resources"]:
            hidden = {x.lower() for x in w[1:]}
    all_levels = _all_levels(session)
    for lv in found:
        body = session.text.lines[lv.header:lv.close + 1]
        text = "\n".join(strip_comment(x) for x in body)
        if lv.settlement not in ("city", "castle", ""):
            out.append(f"{lv.name}: '{lv.settlement}' should be city, castle or requires.")
        for p in session.pools(name, lv.name):
            if units and p.unit.lower() not in units:
                out.append(f"{lv.name}: recruits \"{p.unit}\", which isn't in export_descr_unit.txt.")
            for v in (p.initial, p.per_turn, p.maximum, p.experience):
                if not is_number(v):
                    out.append(f"{lv.name}: recruit_pool \"{p.unit}\" has '{v}' where a number goes.")
        for grp in re.findall(r"factions\s*\{([^}]*)\}", text):
            for f in parts_of(grp):
                if f and len(known) > 1 and f.lower() not in known:
                    out.append(f"{lv.name}: requires faction or culture {f}, which doesn't exist.")
        for res in re.findall(r"hidden_resource\s+(\w+)", text):
            if hidden and res.lower() not in hidden:
                out.append(f"{lv.name}: hidden_resource {res} isn't in the hidden_resources line.")
        for tgt in re.findall(r"^\s*convert_to\s+(\S+)", text, re.M):
            if tgt.lower() not in all_levels and not tgt.isdigit():
                out.append(f"{lv.name}: convert_to {tgt}, which is no building's level.")
        up = re.search(r"upgrades\s*\{([^}]*)\}", text)
        if up:
            for u in up.group(1).split():
                if u not in found_names:
                    out.append(f"{lv.name}: upgrades to {u}, which isn't a level of {short}.")
        for key in ("construction", "cost"):
            m = re.search(rf"^\s*{key}\s+(\S+)", text, re.M)
            if m is None:
                out.append(f"{lv.name}: no {key} line.")
            elif not is_number(m.group(1)):
                out.append(f"{lv.name}: {key} '{m.group(1)}' isn't a number.")
    return out


def _trait_problems(session, name: str) -> List[str]:
    out: List[str] = []
    for v in session.values(name, "Characters"):
        for c in parts_of(v):
            if c and c.lower() not in CHARACTERS:
                out.append(f"Characters {c}: not a kind of character.")
    traits = {session.short(n).lower() for n in session.names() if n.startswith("Trait ")}
    for v in session.values(name, "AntiTraits"):
        for t in parts_of(v):
            if t and t.lower() not in traits:
                out.append(f"AntiTraits {t}: no such trait.")
    last = None
    levels = 0
    for ln in session.lines(name):
        if ln.key == "Level":
            levels += 1
        elif ln.key == "Threshold" and is_number(ln.value.split()[0] if ln.value else ""):
            th = float(ln.value.split()[0])
            if last is not None and th <= last:
                out.append(f"Line {ln.at + 1}: Threshold {ln.value} isn't above the level before ({last:g}).")
            last = th
        elif ln.key == "Effect":
            w = ln.value.split()
            if len(w) != 2 or not is_number(w[1]):
                out.append(f"Line {ln.at + 1}: Effect needs an effect and a whole number, not '{ln.value}'.")
    if not levels:
        out.append("It has no Level.")
    cultures = {c.lower() for c in session.md.names_of("cultures")}
    for v in session.values(name, "ExcludeCultures"):
        for c in parts_of(v):
            if c and cultures and c.lower() not in cultures:
                out.append(f"ExcludeCultures {c}: no such culture.")
    return out


def _ancillary_problems(session, name: str) -> List[str]:
    out: List[str] = []
    ancs = {session.short(n).lower() for n in session.names() if n.startswith("Ancillary ")}
    for v in session.values(name, "ExcludedAncillaries"):
        for a in parts_of(v):
            if a and a.lower() not in ancs:
                out.append(f"ExcludedAncillaries {a}: no such ancillary.")
    for ln in session.lines(name):
        if ln.key == "Effect":
            w = ln.value.split()
            if len(w) != 2 or not is_number(w[1]):
                out.append(f"Line {ln.at + 1}: Effect needs an effect and a whole number, not '{ln.value}'.")
    img = session.value(name, "Image")
    if img:
        md = session.md
        cands = [f"ui/ancillaries/{img}"] + [f"ui/{c}/ancillaries/{img}" for c in md.names_of("cultures")]
        if (md.data / "ui").is_dir() and md.packs is not None and not any(md.where(c) for c in cands):
            out.append(f"Image {img}: not found in ui/ancillaries (nor in the game's packs).")
    cultures = {c.lower() for c in session.md.names_of("cultures")}
    for v in session.values(name, "ExcludeCultures"):
        for c in parts_of(v):
            if c and cultures and c.lower() not in cultures:
                out.append(f"ExcludeCultures {c}: no such culture.")
    return out


def _trigger_problems(session, name: str) -> List[str]:
    out: List[str] = []
    if session.kind.key == "traits":
        traits = {session.short(n).lower() for n in session.names() if n.startswith("Trait ")}
        for ln in session.lines(name):
            if ln.key == "Affects":
                w = ln.value.split()
                if not w:
                    continue
                if w[0].lower() not in traits:
                    out.append(f"Line {ln.at + 1}: Affects {w[0]}, which is no trait.")
                if len(w) < 4 or not is_number(w[1]) or w[2].lower() != "chance" or not is_number(w[3]):
                    out.append(f"Line {ln.at + 1}: Affects should read <trait> <points> Chance <percent>.")
    else:
        ancs = {session.short(n).lower() for n in session.names() if n.startswith("Ancillary ")}
        for ln in session.lines(name):
            if ln.key == "AcquireAncillary":
                w = ln.value.split()
                if w and w[0].lower() not in ancs:
                    out.append(f"Line {ln.at + 1}: AcquireAncillary {w[0]}, which is no ancillary.")
                if len(w) < 3 or w[1].lower() != "chance" or not is_number(w[2]):
                    out.append(f"Line {ln.at + 1}: AcquireAncillary should read <ancillary> chance <percent>.")
    return out
