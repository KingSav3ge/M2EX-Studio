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
N, I = {"type": "number"}, {"type": "integer"}
HAND = {"type": "string", "enum": ["primary", "secondary", "none"]}
PLACE = {"type": "string", "enum": ["settlement", "port", "fort", "watchtower", "resource"]}
SHAPE = {"size": N, "turn": N, "lift": N, "picture": S}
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
    "twex_mapsize": ("Change the size of the whole campaign map. north, south, west, east: tiles of open sea to add there (below "
                     "0 takes tiles away; refused if something would fall off). Or times: the same land on that many times "
                     "as many tiles each way (2, 1.5). All layers, heights, descr_strat, events, disasters, script lines and "
                     "battles of the campaigns on this map move with it; Squirrel and Lua lines are listed in left. Not "
                     "proven in the game: say so. Dry run unless save.",
                     sch({**CAMP, "north": I, "south": I, "west": I, "east": I, "times": N, **SAVE}, ("mod",)),
                     lambda a: actions.map_resize(a["mod"], *(a.get(k) or 0 for k in ("north", "south", "west", "east")),
                                                  a.get("times"), a.get("campaign"), do_save=bool(a.get("save")))),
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
    "twex_campaigns_list": ("The campaigns of a mod: folder, title, which menu shows each, its map, faction texts.",
                            sch(MOD, ("mod",)), lambda a: actions.campaigns_list(a["mod"], **_m(a))),
    "twex_campaigns_new": ("A new campaign copied from another (source, default the main one), put in the menu's list of "
                           "custom campaigns. script false: with an empty campaign_script.txt. Dry run unless save.",
                           sch({**MOD, "name": S, "source": S, "title": S, "description": S, "script": {"type": "boolean"},
                                **SAVE}, ("mod", "name")),
                           lambda a: actions.campaigns_new(a["mod"], a["name"], a.get("source"), a.get("title") or "",
                                                           a.get("description"), a.get("script") is not False,
                                                           do_save=bool(a.get("save")), **_m(a))),
    "twex_campaigns_rename": ("Move a mod's own campaign to custom/<name>, with its menu texts. Lines in scripts and .cfg "
                              "files that name it are in left. Dry run unless save.",
                              sch({**MOD, "old": S, "name": S, "title": S, **SAVE}, ("mod", "old", "name")),
                              lambda a: actions.campaigns_rename(a["mod"], a["old"], a["name"], a.get("title") or "",
                                                                 do_save=bool(a.get("save")), **_m(a))),
    "twex_campaigns_text": ("Show or set the title and description the menu has for a campaign, or for one faction in it. "
                            "Dry run unless save.",
                            sch({**CAMP, "faction": S, "title": S, "description": S, **SAVE}, ("mod",)),
                            lambda a: actions.campaigns_text(a["mod"], a.get("campaign"), a.get("title"),
                                                             a.get("description"), a.get("faction"),
                                                             do_save=bool(a.get("save")), **_m(a))),
    "twex_portraits_list": ("The unit list (inputfile.txt) for Feral Interactive's Medieval II unit card scene for Blender: "
                            "a line per unit and faction with model and textures. out: file or folder, "
                            "written with save. units, faction: narrow it.",
                            sch({**MOD, "out": S, "units": {"type": "array", "items": S}, "faction": S, "folder": S, **SAVE},
                                ("mod",)),
                            lambda a: actions.portraits_list(a["mod"], a.get("out"), a.get("units"), a.get("faction"),
                                                             a.get("folder"), do_save=bool(a.get("save")), **_m(a))),
    "twex_earth_fit": ("Work out where on Earth the campaign map lies from two or more towns (London=51.51,-0.13) and how "
                       "far each is off. save keeps it for the map editor in .twex/realworld.json.",
                       sch({**CAMP, "towns": {"type": "array", "items": S}, **SAVE}, ("mod", "towns")),
                       lambda a: actions.earth_fit(a["mod"], a["towns"], a.get("campaign"), do_save=bool(a.get("save")))),
    "twex_earth_picture": ("Redraw a map picture with known corners (degrees) to lie over the campaign map, with borders, "
                           "coasts and towns on it, as a new PNG. plain: evenly spaced latitudes, not Mercator. Needs the "
                           "map's place on Earth (twex_earth_fit) or towns. towns: bend it to pass through them, for maps "
                           "in no regular projection.",
                           sch({**CAMP, "picture": S, "north": N, "south": N, "west": N, "east": N, "out": S,
                                "plain": {"type": "boolean"}, "lines": {"type": "boolean"},
                                "towns": {"type": "array", "items": S}, **SAVE},
                               ("mod", "picture", "north", "south", "west", "east", "out")),
                           lambda a: actions.earth_picture(a["mod"], a["picture"], a["north"], a["south"], a["west"],
                                                           a["east"], a["out"], bool(a.get("plain")),
                                                           a.get("lines") is not False, a.get("towns"), a.get("campaign"),
                                                           bool(a.get("save")))),
    "twex_models_show": ("A unit (type or dictionary name), battle model or campaign map model (.cas path) in 3D in a faction's textures, posed, on its mount, "
                         "weapons in hand: its parts and their variations, poses and files. With out and save, a PNG "
                         "to look at. parts: {part: variation's name or number, or none}. pose: a slot of its "
                         "skeleton. yaw, pitch in degrees (0, 0 is the front), zoom 1 fits it. Siege units come with their "
                         "engine, ships as on the campaign map (ship: another, a descr_model_strat.txt name or .cas).",
                         sch({**MOD, "what": S, "faction": S, "out": S, "parts": {"type": "object"}, "weapons": HAND, "pose": S,
                              "at": N, "level": I, "lod": I, "mount": S, "yaw": N, "pitch": N, "zoom": N, "width": I,
                              "height": I, "background": S, "ship": S, **SAVE}, ("mod", "what")),
                         lambda a: actions.models_show(a["mod"], a["what"], picks=a.get("parts"), do_save=bool(a.get("save")),
                                                       **{k: a[k] for k in ("faction", "out", "weapons", "pose", "at", "level",
                                                                            "lod", "mount", "yaw", "pitch", "zoom", "width",
                                                                            "height", "background", "ship") if k in a}, **_m(a))),
    "twex_models_cards": ("Draw unit cards (48x64) and info pictures (160x210) from the units' own models in each owner's "
                          "textures. Only missing ones unless overwrite. kinds: card, info. background: a colour "
                          "(#76685A) or picture for info pictures. most: stop after this many (300). Siege units with their engine; "
                          "ships as on the campaign map, or as ship says. Dry run unless save.",
                          sch({**MOD, "units": {"type": "array", "items": S}, "faction": S,
                               "kinds": {"type": "array", "items": {"type": "string", "enum": ["card", "info"]}},
                               "overwrite": {"type": "boolean"}, "background": S, "yaw": N, "pitch": N, "weapons": HAND,
                               "most": I, "ship": S, **SAVE}, ("mod",)),
                          lambda a: actions.models_cards(a["mod"], a.get("units"), do_save=bool(a.get("save")),
                                                         **{k: a[k] for k in ("faction", "kinds", "overwrite", "background",
                                                                              "yaw", "pitch", "weapons", "most", "ship") if k in a},
                                                         **_m(a))),
    "twex_models_mix": ("A new Medieval II battle model from parts of several: base (a unit or battle model) with the parts in "
                        "take ({model: [parts]}, see twex_models_show; a model can be the path of a Milkshape .ms3d, its "
                        "picture beside it or in skin) put in and those in drop left out. Writes .mesh "
                        "files, joined textures, sprites for far away and an entry in battle_models.modeldb. weapons_from: the model whose "
                        "skeletons and way of fighting it gets. out: a PNG of it, with save. Not proven in the game: say "
                        "so to the user. Dry run unless save.",
                        sch({**MOD, "name": S, "base": S, "take": {"type": "object"}, "drop": {"type": "array", "items": S},
                             "factions": {"type": "array", "items": S}, "weapons_from": S, "folder": S, "skin": S, "out": S, **SAVE},
                            ("mod", "name", "base")),
                        lambda a: actions.models_mix(a["mod"], a["name"], a["base"], a.get("take") or {}, a.get("drop") or (),
                                                     a.get("factions"), a.get("weapons_from", ""), a.get("folder", ""),
                                                     a.get("out") if a.get("save") else None,
                                                     do_save=bool(a.get("save")), skin=a.get("skin", ""), **_m(a))),
    "twex_models_sprites": ("Unit sprites, the flat pictures a battle shows far away (Medieval II). what: units or battle models "
                            "to draw them for, from the models themselves; battle_models.modeldb is pointed at them. missing: "
                            "every model whose .spr isn't there. what with one .spr: its movements, sheets and faults. Nothing: "
                            "which models lack theirs. out: a PNG of the first, with save. Not seen in a battle yet: say so. "
                            "Dry run unless save.",
                            sch({**MOD, "what": {"type": "array", "items": S}, "missing": {"type": "boolean"},
                                 "factions": {"type": "array", "items": S}, "out": S, "most": I, **SAVE}, ("mod",)),
                            lambda a: actions.models_sprites(a["mod"], a.get("what"), bool(a.get("missing")), a.get("factions"),
                                                             a.get("out") if a.get("save") else None, int(a.get("most", 40)),
                                                             do_save=bool(a.get("save")), **_m(a))),
    "twex_places_map": ("The campaign map in 3D around a place: ground from heights, ground types and climates, rivers, "
                           "borders, the models of settlements, ports, forts, watchtowers and resources, and over it mountain "
                           "rock, trees, roads with bridges, and characters (extras: only these; [] for none), in summer or "
                           "winter. The game works out where trees, rock and roads go, so they are alike, not the same. at: a "
                           "settlement or region, port:NAME or x,y. span: tiles across (over 130, pins). yaw 0 has north up, "
                           "pitch 90 looks straight down. With out and save, a PNG to look at.",
                           sch({**CAMP, "at": S, "out": S, "span": N, "yaw": N, "pitch": N, "relief": N,
                                "colours": {"type": "string", "enum": ["land", "regions", "owners"]},
                                "borders": {"type": "boolean"}, "rivers": {"type": "boolean"},
                                "kinds": {"type": "array", "items": PLACE}, "width": I, "height": I,
                                "season": {"type": "string", "enum": ["summer", "winter"]},
                                "extras": {"type": "array", "items": {"type": "string", "enum": ["mountains", "trees", "roads",
                                                                                                 "characters"]}},
                                **SAVE}, ("mod",)),
                           lambda a: actions.map3d_picture(a["mod"], do_save=bool(a.get("save")),
                                                           **{k: a[k] for k in ("out", "at", "span", "yaw", "pitch", "relief",
                                                                                "colours", "borders", "rivers", "kinds",
                                                                                "width", "height", "season", "extras") if k in a}, **_c(a))),
    "twex_places_show": ("The places on the campaign map with the model each has: settlements, ports, forts, watchtowers, "
                         "resources, and scenery put there with twex_places_set; the bridge files; what is wrong with the "
                         "models that were set. own: only those with their own model. Reads only.",
                         sch({**CAMP, "kind": {"type": "string", "enum": ["settlement", "port", "fort", "watchtower",
                                                                         "resource", "scenery"]}, "find": S,
                              "own": {"type": "boolean"}, "limit": I}, ("mod",)),
                         lambda a: actions.places_show(a["mod"], **{k: a[k] for k in ("kind", "find", "own", "limit") if k in a},
                                                       **_c(a))),
    "twex_places_set": ("Give one place its own campaign map model with a Squirrel script the game runs. place: settlement or "
                        "region, port:NAME, tile x,y, or scenery:x,y for empty ground. model: a .cas on the disk or in the "
                        "mod or game. second: a fort's walls or a port's dock. also: over the game's model, not in its place. "
                        "size, turn, lift, picture change a copy. Not proven in the game: say so. Dry run unless save.",
                        sch({**CAMP, "place": S, "model": S, "second": S, "also": {"type": "boolean"}, "name": S, **SHAPE, **SAVE},
                            ("mod", "place", "model")),
                        lambda a: actions.places_set(a["mod"], a["place"], a["model"], do_save=bool(a.get("save")),
                                                     **{k: a[k] for k in ("second", "also", "name", *SHAPE) if k in a}, **_c(a))),
    "twex_places_clear": ("Give a place, or with all every place, the game's own model back and take away the copied models "
                          "nothing uses. Dry run unless save.",
                          sch({**CAMP, "place": S, "all": {"type": "boolean"}, **SAVE}, ("mod",)),
                          lambda a: actions.places_clear(a["mod"], a.get("place"), bool(a.get("all")),
                                                         do_save=bool(a.get("save")), **_c(a))),
    "twex_places_bridge": ("Another campaign map model for every bridge of a kind (dirt, stone, highway: the road that crosses "
                           "it). The game has no way to change one bridge; for one, set scenery on its tile. Dry run unless save.",
                           sch({**MOD, "kind": {"type": "string", "enum": ["dirt", "stone", "highway"]}, "model": S, **SHAPE,
                                **SAVE}, ("mod", "kind", "model")),
                           lambda a: actions.places_bridge(a["mod"], a["kind"], a["model"], do_save=bool(a.get("save")),
                                                           **{k: a[k] for k in SHAPE if k in a}, **_m(a))),
}
WRITES = {"twex_family_edit", "twex_rules_set", "twex_forms_edit", "twex_settlements_edit", "twex_faction_rename",
          "twex_faction_emblem", "twex_regions_merge", "twex_radar_draw", "twex_effects_text",
          "twex_campaigns_new", "twex_campaigns_rename", "twex_campaigns_text", "twex_earth_fit",
          "twex_earth_picture", "twex_portraits_list", "twex_models_show", "twex_models_cards",
          "twex_models_mix", "twex_models_sprites", "twex_places_map", "twex_places_set", "twex_places_clear", "twex_places_bridge", "twex_mapsize"}
