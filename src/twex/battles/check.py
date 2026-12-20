"""twex check, rule group "battles": historical and custom battles, and the
custom and multiplayer battle categories.

Written for this project.
"""
from __future__ import annotations

from ..formats.text import read_text
from . import categories as cat
from . import historic

CAP = 30


def run(c) -> None:
    mod = c.mod
    units = {u.type for u in (c.units or [])}
    factions = c.faction_names or set()
    for b in historic.find(mod):
        if not mod.is_own(b.path):
            continue
        for f, ln in b.factions:
            if factions and f not in factions and f not in ("slave",):
                c.add("battles.faction_unknown", "error", f"Battle '{b.folder}' names faction '{f}', which "
                      "descr_sm_factions.txt doesn't have: the battle doesn't load.", b.path, ln)
        bad = 0
        for u, f, ln in b.units:
            if units and u not in units:
                bad += 1
                if bad <= CAP:
                    c.add("battles.unit_unknown", "error", f"Battle '{b.folder}' gives {f or 'a faction'} the unit "
                          f"'{u}', which export_descr_unit.txt doesn't have: the battle doesn't load.", b.path, ln)
    p = mod.find(historic_cats(), own=True)
    if p is None:
        return
    cf = cat.parse(read_text(p))
    for n, msg in cf.errors:
        lost = [x.name for x in cf.categories]
        c.add("battles.category_error", "error", f"descr_custom_battle_categories.txt: {msg}. The engine stops "
              f"reading the file here, so this category and every one after it are missing "
              f"({len(lost)} read before it).", p, n)
    for k in cf.categories:
        for u, ln in k.units:
            if units and u not in units:
                c.add("battles.category_unit", "warning", f"Category '{k.name}' names the unit '{u}', which "
                      "export_descr_unit.txt doesn't have.", p, ln)
        for f, ln in k.factions:
            if factions and f not in factions:
                c.add("battles.category_faction", "error", f"Category '{k.name}' names faction '{f}', which "
                      "descr_sm_factions.txt doesn't have: the engine stops reading the file there.", p, ln)
        for kind, val, ln in k.unit_types:
            if kind.endswith("category") and val not in cat.UNIT_CATEGORIES:
                c.add("battles.category_word", "warning", f"Category '{k.name}': '{val}' isn't a unit category "
                      f"({', '.join(cat.UNIT_CATEGORIES)}).", p, ln)
            if kind.endswith(" class") and kind.startswith("unit_type") and val not in cat.UNIT_CLASSES:
                c.add("battles.category_word", "warning", f"Category '{k.name}': '{val}' isn't a unit class "
                      f"({', '.join(cat.UNIT_CLASSES)}).", p, ln)
    c.add("battles.multiplayer_same", "note", "Players of a multiplayer battle must all have this same "
          "descr_custom_battle_categories.txt (and export_descr_unit.txt and data folder): the engine compares a "
          "checksum of them before they can join.", p)


def historic_cats() -> str:
    return "descr_custom_battle_categories.txt"
