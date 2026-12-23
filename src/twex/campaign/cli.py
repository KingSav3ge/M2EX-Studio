"""The command line for the campaign editors: twex family, rules, forms, settlements, faction, regions,
radar and effects.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from .. import actions
from ..cli_more import _json
from . import formschema

GROUPS = ("family", "rules", "forms", "settlements", "faction", "regions", "radar", "effects")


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
    if a.cmd == "effects":
        return actions.effects_text(a.mod, a.kind, a.name, a.overwrite, do_save=a.save, **at)
    if a.cmd == "regions":
        return actions.regions_merge(a.mod, a.region, a.into, not a.drop_port, a.campaign, do_save=a.save)
    if a.cmd == "radar":
        return actions.radar_draw(a.mod, a.width, not a.no_borders, campaign=a.campaign, do_save=a.save, **at)
    raise ValueError(f"no command {a.cmd}")
