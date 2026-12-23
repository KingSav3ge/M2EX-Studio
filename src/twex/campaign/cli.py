"""The command line for the campaign editors: twex family.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from .. import actions
from ..cli_more import _json

GROUPS = ("family",)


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


def _ops(text):
    ops = _json(text, "the operations")
    return ops if isinstance(ops, list) else [ops]


def run(a):
    at = {"base_data": a.base_data, "game": a.game}
    if a.cmd == "family":
        at["campaign"] = a.campaign
        if a.family_cmd == "show":
            return actions.family_show(a.mod, a.faction, **at)
        return actions.family_edit(a.mod, a.faction, _ops(a.ops), do_save=a.save, **at)
    raise ValueError(f"no command {a.cmd}")
