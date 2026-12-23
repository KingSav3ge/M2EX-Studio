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


# -- data forms -----------------------------------------------------------------------------
def _form(m, g: str, kind: str, campaign: Optional[str]):
    """(form, campaign, path, place in the mod, own)"""
    from . import formschema as fs
    form = fs.FORMS.get(kind)
    if form is None:
        raise ValueError(f"form is one of {', '.join(fs.FORMS)}")
    if g not in form.games:
        raise ValueError(f"{'Rome (REX)' if g == 'rex' else 'Medieval II (M2EX)'} has no {form.file}")
    try:
        c = campaign or m.default_campaign()
    except ModError:
        if form.campaign:
            raise
        c = campaign or "imperial_campaign"
    if not form.campaign:
        return (form, c, *_own_or_base(m, form.file))
    p = m.campaign_file(c, form.file)
    if p is None:
        raise ModError(f"campaign {c!r} has no {form.file}")
    own = m.is_own(p)
    return form, c, p, (m.rel(p) if own else m.data_rel(p)), own


def forms_show(mod, kind: Optional[str] = None, entry: Optional[str] = None, find: Optional[str] = None,
               base_data=None, game=None, campaign=None, lists: bool = False) -> dict:
    """The data forms. Without kind: the forms this game has. With kind: its entries and what is wrong in the file.
    With an entry: every line with its parts and meaning, and the lines it may still get;
    with lists, also the names from the mod's files that its values can be picked from."""
    from . import dataforms as df, formschema as fs
    m, g = _open(mod, base_data, game, campaign)
    if not kind:
        rows = []
        for f in fs.FORMS.values():
            if g not in f.games:
                continue
            try:
                p = _form(m, g, f.key, campaign)[2]
            except ModError:
                p = None
            rows.append({"form": f.key, "label": f.label, "file": m.rel(p) if p else None, "about": f.about})
        return {"game": g, "forms": rows}
    form, c, p, _rel, own = _form(m, g, kind, campaign)
    d = df.DataForm(form, TextDoc.read(p), g)
    refs = df.Refs(m, g, c)
    out = {"game": g, "form": kind, "file": m.rel(p), "own": own, "about": form.about}
    if form.campaign:
        out["campaign"] = c
    if entry:
        e = d.entry(entry)
        rows = d.rows(e.name)
        cls = d._class(e)
        have = {r.key for r in rows}
        more = [{"key": f.key, "help": f.help} for f in form.fields if g in f.games
                and (not f.classes or cls in f.classes) and "/" not in f.key and f.key != "models"
                and (f.repeat or f.key not in have)]
        return {**out, **({"lists": d.lists(refs)} if lists else {}), "entry": e.name, "lines": [r.as_dict() for r in rows], "can_add": more, "text": d.text(e.name),
                "kept": [r.line + 1 for r in rows if r.spec is None],
                "used_by": df.used_by(m, form, e.name, m.campaigns(), p) if e.name != df.HEAD else [],
                "findings": d.findings(refs, e.name) if e.name != df.HEAD else []}
    names = d.names()
    if form.key in ("resources", "cultures"):
        names = [df.HEAD] + names
    if find:
        names = [n for n in names if find.lower() in n.lower() or find.lower() in d.text(n).lower()]
    return {**out, "entries": names, "findings": d.findings(refs)}


def forms_edit(mod, kind: str, ops: List[dict], base_data=None, game=None, campaign=None, do_save: bool = False) -> dict:
    """Change a data file through its form: a list of {op: set, entry, key, value, index?, part?} (value null takes a
    unit line's part out) | {op: add_line, entry, key, value} | {op: remove_line, entry, key, index?} | {op: new, name,
    values? or copy_of?} | {op: rename, entry, name} | {op: delete, entry} | {op: text, entry, text}. Refused whole if
    the file would get a new error, or if an entry still in use would go."""
    from . import dataforms as df
    m, g = _open(mod, base_data, game, campaign)
    form, c, p, rel, own = _form(m, g, kind, campaign)
    d = df.DataForm(form, TextDoc.read(p), g)
    refs = df.Refs(m, g, c)

    def bad():
        return [(x["code"], x["message"]) for x in d.findings(refs) if x["severity"] == "error"]
    before, said, entries = bad(), [], []
    for n, op in enumerate(ops, 1):
        try:
            said.append(df.apply_op(d, op, lambda name: df.used_by(m, form, name, m.campaigns(), p)))
        except ValueError as e:
            raise ValueError(f"change {n}: {e}. Nothing was changed")
        entries.append(op.get("name") if op["op"] in ("new", "rename") else op["entry"])
    new = [msg for code, msg in bad() if (code, msg) not in before]
    if new:
        raise ValueError("The file would have new errors, so nothing is planned: " + " ".join(new[:6]))
    touched = {str(x) for x in entries}
    return _commit(m, {rel: d.doc.encode()}, f"{form.label.lower()}: " + "; ".join(said), said, own, do_save,
                   {"form": kind, "file": rel, "findings": [x for x in d.findings(refs) if x["severity"] != "info"
                                                            and x["entry"] in touched]})


# -- settlements in bulk ----------------------------------------------------------------------
def _settlements(m, g: str, campaign: Optional[str]):
    from ..formats.mapscan import _owner
    from ..formats.moddata import parse_edb_grammar, parse_sm_factions
    from ..formats.text import read_text
    from ..formats.tga import read_tga
    from ..sim.data import parse_buildings, parse_region_religions
    from . import settlements as st
    c, p, rel, own = _strat(m, campaign)
    sf = es.StratFile(TextDoc.read(p), g)
    notes, tiles, regions = [], {}, m.regions(c)
    about = {r.name: {"region_resources": {x.lower() for x in r.resources},
                      "religions": parse_region_religions(r.religions)} for r in regions}
    q = m.campaign_file(c, "map_regions.tga")
    if q is None:
        notes.append("No map_regions.tga was found, so armies standing in settlements aren't counted.")
    else:
        img, colours = read_tga(q), {r.rgb: r.name for r in regions}
        tiles = st.city_tiles(img, colours)
        for r in about.values():
            r["map_resources"] = set()
        for what, x, y in m.strat(c).resources:
            if 0 <= x < img.width and 0 <= y < img.height:
                here = about.get(colours.get(_owner(img, x, img.height - 1 - y)))
                if here:
                    here["map_resources"].add(what.lower())
    edb, sm = m.find("export_descr_buildings.txt"), m.find("descr_sm_factions.txt")
    if edb is None:
        notes.append("No export_descr_buildings.txt was found, so buildings aren't checked. Pass the game folder.")
    cultures = {f.name: f.fields.get("culture") for f in parse_sm_factions(read_text(sm))} if sm else {}
    text = read_text(edb) if edb else ""
    return (st.Settlements(sf, tiles, parse_buildings(text) if edb else {}, m.units(), cultures, about,
                           parse_edb_grammar(text).alias_requires),
            c, p, rel, own, notes)


def settlements_show(mod, where: Optional[dict] = None, base_data=None, game=None, campaign=None) -> dict:
    """Settlements with their buildings and garrisons, narrowed by where: {faction, region, level, kind: city or
    castle, has: building, without: building}, each a word or a list."""
    m, g = _open(mod, base_data, game, campaign)
    s, c, p, _rel, _own, notes = _settlements(m, g, campaign)
    got = [x.as_dict() for x in s.pick(where or {})]
    return {"campaign": c, "file": m.rel(p), "game": g, "count": len(got), "settlements": got, "notes": notes}


def settlements_edit(mod, where: dict, ops: List[dict], army_size: int = 20, base_data=None, game=None, campaign=None,
                     do_save: bool = False) -> dict:
    """Change the buildings and garrisons of every settlement that fits where (see settlements_show; {all: true} for
    every one): {op: building, building, level, lower?, ignore_requires?} | {op: remove_building, building} | {op: add_units, unit,
    count?, exp?, armour?, weapon_lvl?} | {op: remove_units, unit?, count?}. A settlement that can't take a change is
    left as it was and listed in skipped. A building whose requires line depends on play (an event counter, a
    governor) is put there and listed in undecided."""
    from ..edit.strat import lint
    m, g = _open(mod, base_data, game, campaign)
    if not isinstance(where, dict) or not any(where.values()):
        raise ValueError("Say which settlements: a faction, region, level, kind, has or without; or all")
    if not ops:
        raise ValueError("give at least one operation")
    s, c, p, rel, own, notes = _settlements(m, g, campaign)
    before = {why for _i, why in lint(s.sf.doc, g)}
    regions = [x.s.region for x in s.pick(where)]           # chosen once: a change doesn't move the filter
    if not regions:
        raise ValueError("no settlement fits the filter")
    for n, op in enumerate(ops, 1):
        try:
            s.apply({"region": regions}, op, army_size)
        except ValueError as e:
            raise ValueError(f"change {n}: {e}. Nothing was changed")
    new = [f"line {i + 1}: {why}" for i, why in lint(s.sf.doc, g) if why not in before]
    if new:
        raise ValueError("The result would not read cleanly, so nothing is planned: " + "; ".join(new[:6]))
    if not s.said:
        why = "; ".join(f"{x['region']}: {x['why']}" for x in s.skipped[:5])
        raise ValueError(f"None of the {len(regions)} settlements could take the change: {why}")
    return _commit(m, {rel: s.sf.doc.encode()}, f"settlements: {len({x.split(':')[0] for x in s.said})} changed", s.said,
                   own, do_save, {"campaign": c, "file": rel, "skipped": s.skipped, "undecided": s.unsure, "notes": notes})
