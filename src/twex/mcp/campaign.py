"""MCP tools for the campaign editors (twex_family_*, twex_rules_*, twex_forms_*,
twex_settlements_*, twex_faction_* ...). server.py adds them to its list.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from typing import Callable, Dict, Tuple

from .. import actions
from ..campaign import formschema
from .more import MOD, S, SAVE, _m, sch

CAMP = {**MOD, "campaign": {"type": "string", "description": "Campaign folder name (default imperial_campaign)."}}
FORM = {"type": "string", "enum": list(formschema.FORMS)}
WHERE_TEXT = ("where: {faction, region, level, kind: city or castle, has: building, without: building}, each a word or "
              "a list.")
OPS = {"ops": {"type": "array", "items": {"type": "object"}}}


def _c(a):
    return dict(base_data=a.get("base_data"), game=a.get("game"), campaign=a.get("campaign"))


TOOLS: Dict[str, Tuple[str, dict, Callable[[dict], object]]] = {
    "twex_family_show": ("Family trees in descr_strat.txt (character, character_record and relative lines): with a "
                         "faction, every person with age, role, father, wife, children and portrait, and the tree; "
                         "without, a line per faction. Lists what the game would reject or drop. Reads only.",
                         sch({**CAMP, "faction": S}, ("mod",)),
                         lambda a: actions.family_show(a["mod"], a.get("faction"), **_c(a))),
    "twex_family_edit": ("Change one faction's family: {op: set_age, person, age} | {op: set_role, person, role: "
                         "leader, heir or null} | {op: set_portrait, person, portrait or null} | {op: set_life, "
                         "person, alive, dead_for?, past_leader?} | {op: rename, person, name} | {op: add_person, "
                         "name, sex, age, alive?, dead_for?, past_leader?, father?, husband?} | {op: remove_person, "
                         "person} | {op: marry, husband, wife} | {op: unmarry, person} | {op: add_child, father, "
                         "child} | {op: remove_child, child} | {op: sort_children, father}. Refused whole if the "
                         "family would get a new problem. Dry run unless save.",
                         sch({**CAMP, "faction": S, **OPS, **SAVE}, ("mod", "faction", "ops")),
                         lambda a: actions.family_edit(a["mod"], a["faction"], list(a["ops"]),
                                                       do_save=bool(a.get("save")), **_c(a))),
    "twex_rules_show": ("M2EX's campaign rules (descr_campaign_db.xml): every setting with the value the engine uses, "
                        "its default, type, range and what it does ('unknown' where nobody knows), and the lines the "
                        "engine passes over. Narrow it with section or find. Reads only.",
                        sch({**MOD, "section": S, "find": S}, ("mod",)),
                        lambda a: actions.rules_show(a["mod"], a.get("section"), a.get("find"), **_m(a))),
    "twex_rules_set": ("Set campaign rules in descr_campaign_db.xml: values is a list of {section, name, value}; "
                       "value null puts the engine's default. Adds a setting that is missing. Refuses values outside "
                       "the engine's range. Dry run unless save.",
                       sch({**MOD, "values": {"type": "array", "items": {"type": "object"}}, **SAVE},
                           ("mod", "values")),
                       lambda a: actions.rules_set(a["mod"], list(a["values"]), do_save=bool(a.get("save")),
                                                   **_m(a))),
    "twex_forms_show": ("Data forms: mercenaries, rebels, events, religions, cultures, mounts, resources, names, "
                        "guilds, disasters. Without form: the forms this game has. With form: its entries and the "
                        "faults in the file. With an entry too: every line with its parts and meaning, the lines it can "
                        "still get, what uses it. Lines TWEX doesn't know are marked known: false and always kept. "
                        "Reads only.",
                        sch({**CAMP, "form": FORM, "entry": S, "find": S}, ("mod",)),
                        lambda a: actions.forms_show(a["mod"], a.get("form"), a.get("entry"), a.get("find"), **_c(a))),
    "twex_forms_edit": ("Change a data file through its form: {op: set, entry, key, value, index?, part?} (part: one "
                        "value on the line, such as cost of a mercenary; value null takes that part out) | {op: "
                        "add_line, entry, key, value} | {op: remove_line, entry, key, index?} | {op: new, name, values "
                        "or copy_of} | {op: rename, entry, name} | {op: delete, entry} | {op: text, entry, text}. "
                        "Refused whole if the file would get a new error or an entry in use would go. Dry run unless "
                        "save.",
                        sch({**CAMP, "form": FORM, **OPS, **SAVE}, ("mod", "form", "ops")),
                        lambda a: actions.forms_edit(a["mod"], a["form"], list(a["ops"]), do_save=bool(a.get("save")),
                                                     **_c(a))),
    "twex_settlements_show": ("Settlements in descr_strat.txt with owner, level, population, buildings, garrison and the "
                              "characters standing there. " + WHERE_TEXT + " Reads only.",
                              sch({**CAMP, "where": {"type": "object"}}, ("mod",)),
                              lambda a: actions.settlements_show(a["mod"], a.get("where"), **_c(a))),
    "twex_settlements_edit": ("Change buildings and garrisons of every settlement that fits where, in one go: {op: "
                              "building, building, level, lower?, ignore_requires?} (adds or raises it; lower lets it go down) | {op: "
                              "remove_building, building} | {op: add_units, unit, count?, exp?, armour?, weapon_lvl?} "
                              "| {op: remove_units, unit?, count?}. " + WHERE_TEXT + " {all: true} takes every one. "
                              "Those that can't take a change (too small, a castle, not the faction's unit, a full "
                              "army, a requires line it fails) are left alone and listed in skipped; undecided lists those whose "
                              "requires line depends on play. army_size: most units, 20 or up to 40. Dry "
                              "run unless save.",
                              sch({**CAMP, "where": {"type": "object"}, **OPS, "army_size": {"type": "integer"},
                                   **SAVE}, ("mod", "where", "ops")),
                              lambda a: actions.settlements_edit(a["mod"], dict(a["where"]), list(a["ops"]),
                                                                 int(a.get("army_size") or 20),
                                                                 do_save=bool(a.get("save")), **_c(a))),
    "twex_faction_rename": ("Change a faction's internal name in every file of the mod that means the faction (data files, "
                            "texts, battle models, campaign and Squirrel scripts), and move the pictures the game finds by "
                            "it. Other places with the same word are listed in left, not changed. script_keys: also bare "
                            "table keys in .nut and .lua. Old saves won't load. Dry run unless save.",
                            sch({**MOD, "old": S, "new": S, "script_keys": {"type": "boolean"}, **SAVE},
                                ("mod", "old", "new")),
                            lambda a: actions.faction_rename(a["mod"], a["old"], a["new"], bool(a.get("script_keys")),
                                                             do_save=bool(a.get("save")), **_m(a))),
    "twex_faction_emblem": ("Put one picture (PNG or TGA path) in all of a faction's emblems: menu buttons and symbols, "
                            "battle and loading symbols, map banner, interface logos, each at its own size. What isn't "
                            "written is in left with the reason. whole: fill each menu picture. Dry run unless save.",
                            sch({**MOD, "faction": S, "picture": S, "whole": {"type": "boolean"}, **SAVE},
                                ("mod", "faction", "picture")),
                            lambda a: actions.faction_emblem(a["mod"], a["faction"], a["picture"], bool(a.get("whole")),
                                                             do_save=bool(a.get("save")), **_m(a))),
    "twex_regions_merge": ("Join two neighbouring regions: region's land goes to into, and its settlement, names and list "
                           "entries go (map, descr_regions, descr_strat, mercenary pools, victory conditions, music). "
                           "Script lines that still name it are in left. Dry run unless save.",
                           sch({**CAMP, "region": S, "into": S, "keep_port": {"type": "boolean"}, **SAVE},
                               ("mod", "region", "into")),
                           lambda a: actions.regions_merge(a["mod"], a["region"], a["into"], a.get("keep_port") is not False,
                                                           a.get("campaign"), do_save=bool(a.get("save")))),
    "twex_radar_draw": ("Draw a campaign's radar_map1.tga and radar_map2.tga from map_regions.tga, each region in its "
                        "owner's first colour. width: radar_map2's width (default: as now). Dry run unless save.",
                        sch({**CAMP, "width": {"type": "integer"}, "borders": {"type": "boolean"}, **SAVE}, ("mod",)),
                        lambda a: actions.radar_draw(a["mod"], a.get("width"), a.get("borders") is not False,
                                                     do_save=bool(a.get("save")), **_c(a))),
    "twex_effects_text": ("Write the effects text players read for traits or ancillaries from their Effect lines, where it "
                          "is missing or empty; overwrite: everywhere. name: one trait, level or ancillary. Dry run "
                          "unless save.",
                          sch({**MOD, "kind": {"type": "string", "enum": ["traits", "ancillaries"]}, "name": S,
                               "overwrite": {"type": "boolean"}, **SAVE}, ("mod", "kind")),
                          lambda a: actions.effects_text(a["mod"], a["kind"], a.get("name"), bool(a.get("overwrite")),
                                                         do_save=bool(a.get("save")), **_m(a))),
}
WRITES = {"twex_family_edit", "twex_rules_set", "twex_forms_edit", "twex_settlements_edit", "twex_faction_rename",
          "twex_faction_emblem", "twex_regions_merge", "twex_radar_draw", "twex_effects_text"}
