"""MCP tools for the campaign editors (twex_family_*). server.py adds them to its list.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from typing import Callable, Dict, Tuple

from .. import actions
from .more import MOD, S, SAVE, sch

CAMP = {**MOD, "campaign": {"type": "string", "description": "Campaign folder name (default imperial_campaign)."}}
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
}
WRITES = {"twex_family_edit"}
