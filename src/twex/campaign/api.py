"""The campaign editors' functions for the command line (twex family, rules, forms, settlements), the MCP tools
(twex_family_*, twex_rules_*, twex_forms_*, twex_settlements_*) and the window's Campaign editors page.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.
"""
from __future__ import annotations

from typing import List, Optional

from .. import save
from ..edit import strat as es
from ..formats.text import TextDoc
from ..mod import ModError
from . import family as fam

ADOPTED = "The game's copy goes into the mod first; the game's own file is never changed."


def _open(mod, base_data=None, game=None, campaign=None):
    from ..actions import game_of, open_mod
    m = open_mod(mod, base_data)
    return m, game_of(m, game, campaign).id


def _strat(m, campaign: Optional[str]):
    """(campaign name, path, its place in the mod, whether it is the mod's own)"""
    c = campaign or m.default_campaign()
    p = m.campaign_file(c, "descr_strat.txt")
    if p is None:
        raise ModError(f"campaign {c!r} has no descr_strat.txt")
    own = m.is_own(p)
    return c, p, (m.rel(p) if own else m.data_rel(p)), own


def _commit(m, files: dict, label: str, said: List[str], own: bool, do_save: bool, extra: dict) -> dict:
    from ..actions import commit
    p = save.plan_files(m.root, files, label[:140], {r: "; ".join(said[:8]) + ("; ..." if len(said) > 8 else "")
                                                    for r in files})
    if not own:
        p.notes.append(ADOPTED)
    return commit(p, do_save, {"changes": said, **extra})


# -- family trees ---------------------------------------------------------------------------
def _portraits(m):
    def missing(name: str) -> List[str]:
        return [f for f in ("portrait_young.tga", "portrait_old.tga", "portrait_dead.tga")
                if m.find(f"ui/custom_portraits/{name}/{f}") is None]
    return missing


def family_show(mod, faction: Optional[str] = None, base_data=None, game=None, campaign=None) -> dict:
    """The families of a campaign: every person with age, role, father, wife and children, a readable tree, and
    what the game would reject or drop. Without a faction, a line per faction and every finding."""
    m, g = _open(mod, base_data, game, campaign)
    c, p, _rel, _own = _strat(m, campaign)
    sf = es.StratFile(TextDoc.read(p), g)
    lim, names, look = fam.limits(m, g), fam.name_lists(m), _portraits(m)
    out = {"campaign": c, "file": m.rel(p), "game": g, "limits": lim}
    if faction:
        f = fam.Family(sf, faction, lim)
        found = f.findings(names, look)
        return {**out, "faction": faction, "people": [q.as_dict() for q in f.people
                                                      if not q.on_map or q.kind in fam.FAMILY_KINDS],
                "tree": f.tree(), "findings": found}
    rows, found = [], []
    for fac in list(sf.factions):
        f = fam.Family(sf, fac.name, lim)
        got = f.findings(names, look)
        found += [x for x in got if x["severity"] != "info"]
        who = {r: next((q.name for q in f.people if q.role == r), "") for r in ("leader", "heir")}
        rows.append({"faction": fac.name, **who, "people": sum(not q.on_map or q.kind in fam.FAMILY_KINDS
                                                               for q in f.people),
                     "marriages": sum(1 for q in f.people if q.spouse) // 2, "findings": len(got)})
    return {**out, "factions": rows, "findings": found}


def family_edit(mod, faction: str, ops: List[dict], base_data=None, game=None, campaign=None,
                do_save: bool = False) -> dict:
    """Change one faction's family: a list of {op: set_age, person, age} | {op: set_role, person, role: leader,
    heir or null} | {op: set_portrait, person, portrait or null} | {op: set_life, person, alive, dead_for?,
    past_leader?} | {op: rename, person, name} | {op: add_person, name, sex, age, alive?, dead_for?, past_leader?,
    father?, husband?} | {op: remove_person, person} | {op: marry, husband, wife} | {op: unmarry, person} | {op:
    add_child, father, child} | {op: remove_child, child} | {op: sort_children, father}. Refused whole if the
    result has a problem the family didn't have before."""
    m, g = _open(mod, base_data, game, campaign)
    c, p, rel, own = _strat(m, campaign)
    sf = es.StratFile(TextDoc.read(p), g)
    names, look = fam.name_lists(m), _portraits(m)
    f = fam.Family(sf, faction, fam.limits(m, g))

    def bad():
        return [(x["code"], x["message"]) for x in f.findings(names, look) if x["severity"] == "error"]
    before = bad()
    said = []
    for n, op in enumerate(ops, 1):
        try:
            said.append(fam.apply_op(f, op))
        except ValueError as e:
            raise ValueError(f"change {n}: {e}. Nothing was changed")
    new = [msg for code, msg in bad() if (code, msg) not in before]
    if new:
        raise ValueError("The result would have new problems, so nothing is planned: " + " ".join(new[:6]))
    return _commit(m, {rel: sf.doc.encode()}, f"family of {faction}: " + "; ".join(said), said, own, do_save,
                   {"campaign": c, "faction": faction, "tree": f.tree(),
                    "findings": [x for x in f.findings(names, look) if x["severity"] != "info"]})


# -- campaign rules -------------------------------------------------------------------------
def _own_or_base(m, name: str):
    """(path, its place in the mod, whether it is the mod's own) of a file in data/."""
    p = m.find(name, own=True)
    if p is not None:
        return p, m.rel(p), True
    p = m.find(name)
    if p is None:
        raise ModError(f"{name} isn't in the mod or its base data")
    return p, f"data/{name}", False


def _rules(m, g):
    from . import rules as ru
    if g != "m2ex":
        raise ValueError("REX has no descr_campaign_db.xml; its rules are in descr_ex.txt (twex ex switches)")
    p, rel, own = _own_or_base(m, ru.FILE)
    return ru.Rules(p.read_bytes().decode("latin-1")), p, rel, own       # latin-1 gives every byte back as it was


def rules_show(mod, section: Optional[str] = None, find: Optional[str] = None, base_data=None, game=None) -> dict:
    """Every setting of descr_campaign_db.xml by section: the value the engine uses, where it comes from, its
    default, type, range and what it does, plus lines the engine passes over."""
    m, g = _open(mod, base_data, game)
    r, p, _rel, own = _rules(m, g)
    from . import rules as ru
    sections = list(dict.fromkeys(s["section"] for s in ru.catalogue()))
    if section and section not in sections:
        raise ValueError(f"section is one of {', '.join(sections)}")
    rows = r.rows(section)
    if find:
        q = find.lower()
        rows = [x for x in rows if q in x["name"].lower() or q in x["help"].lower()]
    return {"file": m.rel(p), "own": own, "sections": sections, "settings": rows, "findings": r.findings()}


def rules_set(mod, values: List[dict], base_data=None, game=None, do_save: bool = False) -> dict:
    """Set campaign rules: a list of {section, name, value}; value null puts the engine's default. A setting that
    is missing is added to its section."""
    m, g = _open(mod, base_data, game)
    r, _p, rel, own = _rules(m, g)
    said = [r.set(v["section"], v["name"], v.get("value")) for v in values]
    return _commit(m, {rel: r.src.encode("latin-1", "xmlcharrefreplace")}, "campaign rules: " + "; ".join(said), said, own, do_save,
                   {"findings": r.findings()})
