"""The command line for the campaign editors: twex family, rules, forms, settlements, faction, regions,
radar, effects, campaigns, portraits, earth, models, places and mapsize.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from .. import actions
from ..cli_more import _json
from . import formschema

GROUPS = ("family", "rules", "forms", "settlements", "faction", "regions", "radar", "effects", "campaigns",
          "portraits", "earth", "models", "places", "mapsize")


SHIP = "a ship's look: a name in descr_model_strat.txt or a .cas (default: the faction's ship on the campaign map)"


def add_parsers(sub, mod_args, save_arg2) -> None:
    fa = sub.add_parser("family", help="family trees: wives, children, heirs, ages, portraits").add_subparsers(
        dest="family_cmd", required=True)
    q = fa.add_parser("show", help="the families of a campaign, or one faction's, and what the game would drop")
    mod_args(q)
    q.add_argument("--faction")
    q = save_arg2(fa.add_parser("edit", help="change one faction's family with operations (see docs/CAMPAIGN_EDITORS.md)"))
    mod_args(q)
    q.add_argument("faction")
    q.add_argument("ops", help="JSON or @file: a list of operations")

    ru = sub.add_parser("rules", help="M2EX's campaign rules (descr_campaign_db.xml), each explained").add_subparsers(
        dest="rules_cmd", required=True)
    q = ru.add_parser("show", help="every setting: value, default, type, range, what it does; and lines that do nothing")
    mod_args(q, campaign=False)
    q.add_argument("--section")
    q.add_argument("--find", help="only settings with this in the name or explanation")
    q = save_arg2(ru.add_parser("set", help="set rules: section.name=value ... (value 'default' puts the engine's own)"))
    mod_args(q, campaign=False)
    q.add_argument("values", nargs="+", metavar="section.name=value")

    fo = sub.add_parser("forms", help="data forms: mercenaries, rebels, events, religions, cultures, mounts, resources, "
                        "names, guilds, disasters").add_subparsers(dest="forms_cmd", required=True)
    q = fo.add_parser("show", help="the forms; or one form's entries and faults; or one entry, line by line")
    mod_args(q)
    q.add_argument("form", nargs="?", choices=list(formschema.FORMS))
    q.add_argument("entry", nargs="?")
    q.add_argument("--find", help="only entries with this in the name or lines")
    q = save_arg2(fo.add_parser("edit", help="change a file with operations (see docs/CAMPAIGN_EDITORS.md)"))
    mod_args(q)
    q.add_argument("form", choices=list(formschema.FORMS))
    q.add_argument("ops", help="JSON or @file: a list of operations")

    se = sub.add_parser("settlements", help="buildings and garrisons of many settlements at once").add_subparsers(
        dest="settlements_cmd", required=True)
    for name, text in (("show", "settlements with their buildings and garrisons"),
                       ("edit", "change every settlement that fits (see docs/CAMPAIGN_EDITORS.md)")):
        q = se.add_parser(name, help=text)
        if name == "edit":
            save_arg2(q)
        mod_args(q)
        for k, h in (("faction", "its owner"), ("region", "its region"), ("level", "village, town, large_town ..."),
                     ("kind", "city or castle"), ("has", "with this building"), ("without", "without this building")):
            q.add_argument(f"--{k}", action="append", help=f"{h}; may be given more than once")
        if name == "edit":
            q.add_argument("--all", action="store_true", help="every settlement")
            q.add_argument("--army-size", type=int, default=20, help="most units in a settlement (20, or up to 40)")
            q.add_argument("ops", help="JSON or @file: a list of operations")

    fc = sub.add_parser("faction", help="rename a faction everywhere; one emblem for all its pictures").add_subparsers(
        dest="faction_cmd", required=True)
    q = save_arg2(fc.add_parser("rename", help="change a faction's internal name in every file that means it"))
    mod_args(q, campaign=False)
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument("--script-keys", action="store_true",
                   help="also bare table keys in .nut and .lua scripts, such as england = { ... }")
    q = save_arg2(fc.add_parser("emblem", help="one picture for all of a faction's emblems (needs Pillow and NumPy)"))
    mod_args(q, campaign=False)
    q.add_argument("faction")
    q.add_argument("picture", help="a PNG or TGA, best square and see-through around the emblem")
    q.add_argument("--whole", action="store_true", help="fill each menu picture, not only where the old emblem is")

    rg = sub.add_parser("regions", help="join two neighbouring regions").add_subparsers(dest="regions_cmd", required=True)
    q = save_arg2(rg.add_parser("merge", help="give a region's land to a neighbour and take the region out"))
    mod_args(q)
    q.add_argument("region", help="the region that goes")
    q.add_argument("into", help="the neighbour that gets its land")
    q.add_argument("--drop-port", action="store_true", help="don't keep its port for a neighbour without one")

    q = save_arg2(sub.add_parser("mapsize", help="make the whole campaign map larger or finer, with every coordinate in step"))
    mod_args(q)
    for side in ("north", "south", "west", "east"):
        q.add_argument(f"--{side}", type=int, default=0, help="tiles of open sea to add there; below 0 takes tiles away")
    q.add_argument("--times", type=float, help="the same land on this many times as many tiles each way, such as 2 or 1.5")

    rd = sub.add_parser("radar", help="the campaign's small map").add_subparsers(dest="radar_cmd", required=True)
    q = save_arg2(rd.add_parser("draw", help="radar_map1.tga and radar_map2.tga from the regions map, in owners' colours"))
    mod_args(q)
    q.add_argument("--width", type=int, help="radar_map2's width in pixels (default: as it is now)")
    q.add_argument("--no-borders", action="store_true")

    ef = sub.add_parser("effects", help="effects text of traits and ancillaries").add_subparsers(
        dest="effects_cmd", required=True)
    q = save_arg2(ef.add_parser("write", help="write the effects text from the Effect lines, where there is none"))
    mod_args(q, campaign=False)
    q.add_argument("kind", choices=["traits", "ancillaries"])
    q.add_argument("--name", help="only this trait, level or ancillary")
    q.add_argument("--overwrite", action="store_true", help="also texts that are there already")

    ca = sub.add_parser("campaigns", help="several campaigns in one mod: list, copy, rename, menu texts").add_subparsers(
        dest="campaigns_cmd", required=True)
    mod_args(ca.add_parser("list", help="every campaign: title, menu, map, faction texts"), campaign=False)
    q = save_arg2(ca.add_parser("new", help="a new campaign, copied from another, in the menu's custom campaigns"))
    mod_args(q, campaign=False)
    q.add_argument("name", help="its folder's name: letters, digits and _")
    q.add_argument("--from", dest="source", help="the campaign to copy (default: the main one)")
    q.add_argument("--title", default="", help="what the menu calls it")
    q.add_argument("--description")
    q.add_argument("--no-script", action="store_true", help="start with an empty campaign_script.txt")
    q = save_arg2(ca.add_parser("rename", help="give a campaign another folder name, with its texts"))
    mod_args(q, campaign=False)
    q.add_argument("old")
    q.add_argument("name")
    q.add_argument("--title", default="")
    q = save_arg2(ca.add_parser("text", help="show or set the menu's title and description, also for one faction"))
    mod_args(q)
    q.add_argument("--faction")
    q.add_argument("--title")
    q.add_argument("--description")

    po = sub.add_parser("portraits", help="unit list for Feral's unit card scene for Blender").add_subparsers(
        dest="portraits_cmd", required=True)
    q = po.add_parser("list", help="write inputfile.txt: a line per unit and faction with its model and textures")
    mod_args(q, campaign=False)
    q.add_argument("--unit", action="append", help="only this unit (type or dictionary name); as often as needed")
    q.add_argument("--faction")
    q.add_argument("--folder", help="the scene's game folder (default: the mod's name)")
    q.add_argument("--out", help="a file, or a folder for inputfile.txt")

    ea = sub.add_parser("earth", help="line the map up with the real world, without the internet").add_subparsers(
        dest="earth_cmd", required=True)
    q = save_arg2(ea.add_parser("fit", help="work out where the map lies on Earth from two or more towns"))
    mod_args(q)
    q.add_argument("towns", nargs="+", help="town=latitude,longitude, for example London=51.51,-0.13")
    q = ea.add_parser("picture", help="redraw a map picture with known corners to lie over the campaign map")
    mod_args(q)
    q.add_argument("picture")
    for side in ("north", "south", "west", "east"):
        q.add_argument(f"--{side}", type=float, required=True, help="the picture's edge in degrees")
    q.add_argument("--plain", action="store_true", help="evenly spaced latitudes, not Mercator")
    q.add_argument("--town", action="append", help="bend the picture to pass through this town=latitude,longitude")
    q.add_argument("--no-lines", action="store_true", help="without the map's borders and towns")
    q.add_argument("--out", required=True, help="the PNG to write")

    mo = sub.add_parser("models", help="unit models in 3D: pictures of them, unit cards from them, new ones from parts").add_subparsers(
        dest="models_cmd", required=True)
    q = mo.add_parser("show", help="a unit or battle model in a faction's textures: its parts, poses and a picture")
    mod_args(q, campaign=False)
    q.add_argument("what", help="a unit's type or dictionary name, a battle model, or a campaign map model (.cas)")
    q.add_argument("--faction", default="")
    q.add_argument("--out", help="the PNG to write")
    q.add_argument("--part", action="append", default=[], help="part=variation (name or number, or none); as often as needed")
    q.add_argument("--weapons", choices=("primary", "secondary", "none"), default="primary", help="which are in hand")
    q.add_argument("--pose", default="", help="a slot of its skeleton, such as stand_a_idle")
    q.add_argument("--at", type=float, default=0.0, help="how far into the pose's clip, 0 to 1")
    q.add_argument("--level", type=int, default=0, help="armour level, from 0")
    q.add_argument("--lod", type=int, default=0, help="which of its files, from 0 (the nearest)")
    q.add_argument("--mount", help="a mount of descr_mount.txt, or none (default: the unit's)")
    for n, d in (("yaw", -25), ("pitch", 8), ("zoom", 1)):
        q.add_argument(f"--{n}", type=float, default=d)
    q.add_argument("--size", default="700x800", help="the picture's size, such as 700x800")
    q.add_argument("--background", help="a colour (#76685A) or a picture; see-through without")
    q.add_argument("--ship", default="", help=SHIP)
    q = save_arg2(mo.add_parser("cards", help="draw unit cards and info pictures from the models, those that are missing"))
    mod_args(q, campaign=False)
    q.add_argument("--unit", action="append", help="only this unit (type or dictionary name); as often as needed")
    q.add_argument("--faction")
    q.add_argument("--only", choices=("card", "info"), help="only the cards, or only the info pictures")
    q.add_argument("--overwrite", action="store_true", help="also draw the pictures that are there")
    q.add_argument("--background", help="a colour (#76685A) or a picture for the info pictures")
    q.add_argument("--weapons", choices=("primary", "secondary", "none"), default="primary")
    q.add_argument("--yaw", type=float, default=-25)
    q.add_argument("--pitch", type=float, default=4)
    q.add_argument("--most", type=int, default=300, help="stop after this many pictures (default 300)")
    q.add_argument("--ship", default="", help=SHIP)
    q = save_arg2(mo.add_parser("mix", help="a new battle model from parts of several (Medieval II)"))
    mod_args(q, campaign=False)
    q.add_argument("name", help="the new model's name")
    q.add_argument("model", help="the model or unit it starts from")
    q.add_argument("--take", action="append", default=[], help="model:part,part - parts from another model or a Milkshape .ms3d file; as often as needed")
    q.add_argument("--skin", default="", help="the picture of the .ms3d parts (default: the one it names, beside it)")
    q.add_argument("--drop", action="append", default=[], help="leave out this part of the first model")
    q.add_argument("--faction", action="append", help="only for this faction (default: all the first model has)")
    q.add_argument("--weapons-from", default="", help="the model whose skeletons and way of fighting it gets")
    q.add_argument("--folder", default="", help="where its files go (default unit_models/_Units/<name>)")
    q.add_argument("--out", help="a PNG of the result, also in a dry run")
    q.add_argument("--no-sprites", action="store_true", help="keep the first model's sprites for far away")
    q = save_arg2(mo.add_parser("sprites", help="what a battle shows far away: look at a .spr, or draw them from the models (Medieval II)"))
    mod_args(q, campaign=False)
    q.add_argument("what", nargs="*", help="units or battle models to draw, or one .spr file to look at; without: which are missing")
    q.add_argument("--missing", action="store_true", help="every model whose sprite isn't there")
    q.add_argument("--faction", action="append", help="only for this faction; as often as needed")
    q.add_argument("--most", type=int, default=40, help="stop after this many models (default 40)")
    q.add_argument("--out", help="a PNG of the first one's movements")

    pl = sub.add_parser("places", help="the campaign map in 3D, and models of their own for single places and bridges").add_subparsers(
        dest="places_cmd", required=True)
    q = pl.add_parser("show", help="settlements, ports, forts, watchtowers and resources with their models")
    mod_args(q)
    q.add_argument("--kind", choices=("settlement", "port", "fort", "watchtower", "resource", "scenery"))
    q.add_argument("--find", help="only places with this in their name, owner or model")
    q.add_argument("--own", action="store_true", help="only those with a model of their own")
    q.add_argument("--limit", type=int, default=200)
    q = pl.add_parser("map", help="a picture of the campaign map in 3D, with the models that stand on it")
    mod_args(q)
    q.add_argument("at", nargs="?", default="", help="the middle: a settlement or region, port:NAME, or a tile x,y")
    q.add_argument("--out", help="the PNG to write")
    q.add_argument("--across", type=float, default=40, help="how many tiles across (default 40)")
    q.add_argument("--yaw", type=float, default=0, help="degrees; 0 has north at the top")
    q.add_argument("--pitch", type=float, default=48, help="degrees; 90 is straight down")
    q.add_argument("--colours", choices=("land", "regions", "owners"), default="land")
    q.add_argument("--relief", type=float, default=1, help="how many times the game's height")
    q.add_argument("--no-borders", action="store_true")
    q.add_argument("--no-rivers", action="store_true")
    q.add_argument("--winter", action="store_true", help="the winter ground and trees, where the climate has a winter")
    q.add_argument("--without", action="append", choices=("mountains", "trees", "roads", "characters"),
                   help="leave these out; as often as needed")
    q.add_argument("--only", action="append", choices=("settlement", "port", "fort", "watchtower", "resource"),
                   help="only places of this kind; as often as needed")
    q.add_argument("--size", default="1200x800", help="the picture's size, such as 1200x800")
    q = save_arg2(pl.add_parser("set", help="give one place its own model"))
    mod_args(q)
    q.add_argument("place", help="a settlement or region, port:NAME, a tile x,y, or scenery:x,y for empty ground")
    q.add_argument("model", help="a .cas on the disk, or data/models_strat/... in the mod or the game")
    q.add_argument("--second", help="a fort's walls or a port's dock (default: the game's)")
    q.add_argument("--also", action="store_true", help="draw it over the game's model, not in its place")
    q.add_argument("--name", default="", help="the copy's name")
    _shaped(q)
    q = save_arg2(pl.add_parser("clear", help="give a place, or all of them, the game's model back"))
    mod_args(q)
    q.add_argument("place", nargs="?")
    q.add_argument("--all", action="store_true")
    q = save_arg2(pl.add_parser("bridge", help="another model for every bridge of a kind"))
    mod_args(q, campaign=False)
    q.add_argument("kind", choices=("dirt", "stone", "highway"))
    q.add_argument("model", help="a .cas on the disk, or one in the mod or the game")
    _shaped(q)


def _shaped(q):
    q.add_argument("--size", type=float, default=1.0, help="how many times its size")
    q.add_argument("--turn", type=float, default=0.0, help="degrees, clockwise from above")
    q.add_argument("--lift", type=float, default=0.0, help="tiles up, or down below 0")
    q.add_argument("--picture", help="a picture for it instead of its own textures")


def _wide(text):
    w, x, h = text.lower().partition("x")
    if not x or not w.isdigit() or not h.isdigit():
        raise ValueError("--size is width x height, for example 700x800")
    return int(w), int(h)


def _taken(texts):
    out = {}
    for t in texts:
        model, colon, parts = t.rpartition(":")                       # C:/head.ms3d:head has two
        if not colon or not parts.strip() or "/" in parts or "\\" in parts:
            raise ValueError(f"{t!r}: write model:part,part, for example varangian_guard:shield0,primaryactive0")
        out.setdefault(model.strip(), []).extend(p.strip() for p in parts.split(",") if p.strip())
    return out


def _pair(text):
    key, eq, value = text.partition("=")
    section, dot, name = key.strip().partition(".")
    if not eq or not dot:
        raise ValueError(f"{text!r}: write section.name=value, for example family_tree.max_age=90")
    return {"section": section, "name": name, "value": None if value.strip() == "default" else value.strip()}


def _ops(text):
    ops = _json(text, "the operations")
    return ops if isinstance(ops, list) else [ops]


def run(a):
    at = {"base_data": a.base_data, "game": a.game}
    if a.cmd == "rules":
        if a.rules_cmd == "show":
            return actions.rules_show(a.mod, a.section, a.find, **at)
        return actions.rules_set(a.mod, [_pair(v) for v in a.values], do_save=a.save, **at)
    if a.cmd == "family":
        at["campaign"] = a.campaign
        if a.family_cmd == "show":
            return actions.family_show(a.mod, a.faction, **at)
        return actions.family_edit(a.mod, a.faction, _ops(a.ops), do_save=a.save, **at)
    if a.cmd == "forms":
        at["campaign"] = a.campaign
        if a.forms_cmd == "show":
            return actions.forms_show(a.mod, a.form, a.entry, a.find, **at)
        return actions.forms_edit(a.mod, a.form, _ops(a.ops), do_save=a.save, **at)
    if a.cmd == "settlements":
        at["campaign"] = a.campaign
        where = {k: getattr(a, k) for k in ("faction", "region", "level", "kind", "has", "without") if getattr(a, k)}
        if a.settlements_cmd == "show":
            return actions.settlements_show(a.mod, where, **at)
        return actions.settlements_edit(a.mod, {**where, "all": a.all}, _ops(a.ops), a.army_size, do_save=a.save, **at)
    if a.cmd == "faction":
        if a.faction_cmd == "rename":
            return actions.faction_rename(a.mod, a.old, a.new, a.script_keys, do_save=a.save, **at)
        return actions.faction_emblem(a.mod, a.faction, a.picture, a.whole, do_save=a.save, **at)
    if a.cmd == "campaigns":
        if a.campaigns_cmd == "list":
            return actions.campaigns_list(a.mod, **at)
        if a.campaigns_cmd == "new":
            return actions.campaigns_new(a.mod, a.name, a.source, a.title, a.description, not a.no_script,
                                         do_save=a.save, **at)
        if a.campaigns_cmd == "rename":
            return actions.campaigns_rename(a.mod, a.old, a.name, a.title, do_save=a.save, **at)
        return actions.campaigns_text(a.mod, a.campaign, a.title, a.description, a.faction, do_save=a.save, **at)
    if a.cmd == "portraits":
        return actions.portraits_list(a.mod, a.out, a.unit, a.faction, a.folder, **at)
    if a.cmd == "earth":
        if a.earth_cmd == "fit":
            return actions.earth_fit(a.mod, a.towns, a.campaign, do_save=a.save)
        return actions.earth_picture(a.mod, a.picture, a.north, a.south, a.west, a.east, a.out, a.plain,
                                     not a.no_lines, a.town, a.campaign)
    if a.cmd == "models":
        if a.models_cmd == "show":
            w, h = _wide(a.size)
            picks = dict((k.strip(), v.strip()) for k, _e, v in (p.partition("=") for p in a.part))
            return actions.models_show(a.mod, a.what, a.faction, a.out, picks, a.weapons, a.pose, a.at, a.level, a.lod,
                                       a.mount, a.yaw, a.pitch, a.zoom, w, h, a.background, ship=a.ship, **at)
        if a.models_cmd == "cards":
            return actions.models_cards(a.mod, a.unit, a.faction, (a.only,) if a.only else ("card", "info"), a.overwrite,
                                        a.background, a.yaw, a.pitch, a.weapons, a.most, do_save=a.save, ship=a.ship, **at)
        if a.models_cmd == "sprites":
            looks = len(a.what) == 1 and a.what[0].lower().endswith(".spr")
            return actions.models_sprites(a.mod, a.what, a.missing, a.faction, a.out, a.most, do_save=a.save or looks, **at)
        return actions.models_mix(a.mod, a.name, a.model, _taken(a.take), a.drop, a.faction, a.weapons_from, a.folder,
                                  a.out, do_save=a.save, sprites=not a.no_sprites, skin=a.skin, **at)
    if a.cmd == "places":
        if a.places_cmd == "map":
            w, h = _wide(a.size)
            return actions.map3d_picture(a.mod, a.out, a.at, a.across, a.yaw, a.pitch, a.colours, a.relief, not a.no_borders,
                                         not a.no_rivers, a.only, w, h, campaign=a.campaign, season="winter" if a.winter else "summer",
                                         extras=[x for x in ("mountains", "trees", "roads", "characters") if x not in (a.without or ())],
                                         **at)
        if a.places_cmd == "show":
            return actions.places_show(a.mod, a.kind, a.find, a.own, a.limit, campaign=a.campaign, **at)
        if a.places_cmd == "clear":
            return actions.places_clear(a.mod, a.place, a.all, campaign=a.campaign, do_save=a.save, **at)
        shape = dict(size=a.size, turn=a.turn, lift=a.lift, picture=a.picture)
        if a.places_cmd == "bridge":
            return actions.places_bridge(a.mod, a.kind, a.model, do_save=a.save, **shape, **at)
        return actions.places_set(a.mod, a.place, a.model, a.second, a.also, a.name, campaign=a.campaign, do_save=a.save,
                                  **shape, **at)
    if a.cmd == "effects":
        return actions.effects_text(a.mod, a.kind, a.name, a.overwrite, do_save=a.save, **at)
    if a.cmd == "regions":
        return actions.regions_merge(a.mod, a.region, a.into, not a.drop_port, a.campaign, do_save=a.save)
    if a.cmd == "mapsize":
        return actions.map_resize(a.mod, a.north, a.south, a.west, a.east, a.times, a.campaign, do_save=a.save)
    if a.cmd == "radar":
        return actions.radar_draw(a.mod, a.width, not a.no_borders, campaign=a.campaign, do_save=a.save, **at)
    raise ValueError(f"no command {a.cmd}")
