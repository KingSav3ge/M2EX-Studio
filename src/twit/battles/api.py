"""Battle functions for the command line (twit battles ...), the MCP tools
(twit_battles_*) and the window's Battles tab.

Written for this project.
"""
from __future__ import annotations

from typing import List

from .. import save
from ..formats.text import TextDoc, read_text
from . import categories as cat
from . import historic

CATS = "descr_custom_battle_categories.txt"


def _mod(mod, base_data=None):
    from ..actions import open_mod
    return open_mod(mod, base_data)


def battles_list(mod, base_data=None) -> dict:
    """The historical and custom battles the mod (and its base) has, with their factions and unit counts."""
    m = _mod(mod, base_data)
    bs = historic.find(m)
    return {"battles": [dict(b.as_dict(), file=m.rel(b.path)) for b in bs], "count": len(bs)}


def battles_categories(mod, base_data=None) -> dict:
    """descr_custom_battle_categories.txt as the engine reads it: each category's units, unit types, limits and
    budget, and the first error (which stops the file: categories after it are lost)."""
    m = _mod(mod, base_data)
    p = m.find(CATS)
    if p is None:
        return {"file": None, "note": f"No {CATS}: custom and multiplayer battles have no categories to pick."}
    cf = cat.parse(read_text(p))
    return {"file": m.rel(p), "categories": [c.as_dict() for c in cf.categories],
            "errors": [{"line": n, "message": msg} for n, msg in cf.errors],
            "multiplayer": "Every player in a multiplayer battle needs this same file: the engine compares a "
                           "checksum of it (with export_descr_unit.txt and the data folder) before players join."}


CAT_OPS = ("add_category", "remove_category", "add_unit", "remove_unit", "set_setup")


def battles_categories_edit(mod, ops: List[dict], base_data=None, do_save: bool = False) -> dict:
    """Change descr_custom_battle_categories.txt: {op: add_category, name, label?, tooltip?, units?, unit_types?
    [[category|class, value]], limits? [{kind?, n, units?, unit_types?}], setup? {max_money, max_exp, max_attack,
    max_defense}, hidden?, inverse?} | {op: remove_category, name} | {op: add_unit, category, unit} | {op:
    remove_unit, category, unit} | {op: set_setup, category, key, value (null removes)}. The mod's own copy is
    edited (the game's is copied in first). The result must read cleanly or nothing is saved."""
    m = _mod(mod, base_data)
    own = m.find(CATS, own=True)
    src = own or m.find(CATS)
    doc = TextDoc.read(src) if src else TextDoc.new([])
    said = []
    for op in ops:
        kind = op.get("op")
        if kind not in CAT_OPS:
            raise ValueError(f"op is one of {', '.join(CAT_OPS)}")
        cf = cat.parse("\n".join(doc.lines))
        by = {c.name: c for c in cf.categories}
        if kind == "add_category":
            if op["name"] in by:
                raise ValueError(f"there is already a category {op['name']}")
            lines = cat.block_text(op["name"], op.get("label", ""), op.get("tooltip", ""), op.get("units", []),
                                   [tuple(x) for x in op.get("unit_types", [])], op.get("limits", []),
                                   op.get("setup"), bool(op.get("hidden")), bool(op.get("inverse")))
            doc.insert(len(doc.lines), lines)
            said.append(f"added category {op['name']}")
            continue
        c = by.get(op.get("name") or op.get("category"))
        if c is None:
            raise ValueError(f"no category called {op.get('name') or op.get('category')}")
        if kind == "remove_category":
            doc.delete(c.line - 1, c.end_line)
            said.append(f"removed {c.name}")
        elif kind == "add_unit":
            doc.insert(c.end_line - 1, [f"\tunit \t{op['unit']}"])
            said.append(f"{c.name}: added unit {op['unit']}")
        elif kind == "remove_unit":
            hit = [ln for u, ln in c.units if u == op["unit"]]
            if not hit:
                raise ValueError(f"{c.name} has no unit line for {op['unit']}")
            doc.delete(hit[0] - 1, hit[0])
            said.append(f"{c.name}: removed unit {op['unit']}")
        elif kind == "set_setup":
            key, val = op["key"], op.get("value")
            if key not in cat.SETUP:
                raise ValueError(f"key is one of {', '.join(cat.SETUP)}")
            lines = doc.lines
            at = next((i for i in range(c.line - 1, c.end_line) if lines[i].split(";")[0].split()[:1] == [key]), None)
            if at is not None:
                if val is None:
                    doc.delete(at, at + 1)
                else:
                    doc.set(at, f"\t\t{key} {val}")
            elif val is not None:
                bs = next((i for i in range(c.line - 1, c.end_line) if lines[i].split(";")[0].strip() ==
                           "battle_setup"), None)
                if bs is None:
                    doc.insert(c.end_line - 1, ["\tbattle_setup", "\t{", f"\t\t{key} {val}", "\t}"])
                else:
                    doc.insert(bs + 2, [f"\t\t{key} {val}"])
            said.append(f"{c.name}: {key} {val if val is not None else 'removed'}")
    after = cat.parse("\n".join(doc.lines))
    if after.errors:
        n, msg = after.errors[0]
        raise ValueError(f"the result wouldn't load (line {n}: {msg}); nothing was saved")
    rel = m.rel(own) if own else f"data/{CATS}"
    p = save.plan_files(m.root, {rel: doc.encode()}, "custom battle categories", {rel: "; ".join(said)})
    if not own and src:
        p.notes.append("The game's copy was copied into the mod first.")
    from ..actions import commit
    return commit(p, do_save, {"changes": said})
