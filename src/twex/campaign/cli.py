"""The command line for the campaign editors: twex family, twex rules, twex forms.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from .. import actions
from ..cli_more import _json
from . import formschema

GROUPS = ("family", "rules", "forms")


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
    raise ValueError(f"no command {a.cmd}")
