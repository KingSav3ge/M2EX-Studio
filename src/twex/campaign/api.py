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


def _commit(m, files: dict, label: str, said: List[str], own: bool, do_save: bool, extra: dict, notes=()) -> dict:
    from ..actions import commit
    def why(rel):
        mine = [x[len(rel) + 2:] for x in said if x.startswith(rel + ": ")] or (said if len(files) == 1 else [])
        return "; ".join(mine[:8]) + ("; ..." if len(mine) > 8 else "")
    p = save.plan_files(m.root, files, label[:140], {r: why(r) for r in files})
    if not own:
        p.notes.append(ADOPTED)
    p.notes += list(notes)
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


# -- a faction's name ---------------------------------------------------------------------------
def _factions(m):
    from ..formats.moddata import parse_sm_factions
    from ..formats.text import read_text
    p = m.find("descr_sm_factions.txt")
    if p is None:
        raise ModError("descr_sm_factions.txt isn't in the mod or its base data. Pass the game folder")
    text = read_text(p)
    return p, text, parse_sm_factions(text)


def _own_file(m, rel: str):
    """A file under data/ as the game would read it, and its place in the mod; (None, rel) without one."""
    p = m.find(rel)
    if p is None:
        return None, f"data/{rel}"
    return p, m.rel(p) if m.is_own(p) else m.data_rel(p)


def faction_rename(mod, old: str, new: str, script_keys: bool = False, base_data=None, game=None,
                   do_save: bool = False) -> dict:
    """Give a faction another internal name in every file of the mod that means the faction, and move the pictures the
    game finds by that name (pictures of the game's own are copied). Places that only have the same word are left and
    listed in left. script_keys also changes bare table keys (england = ...) in Squirrel and Lua scripts. The name
    players read doesn't change."""
    from . import renames as rn
    m, _g = _open(mod, base_data, game)
    p, text, facs = _factions(m)
    old, new = old.strip().lower(), new.strip().lower()
    names = [f.name.lower() for f in facs]
    if text.lstrip("\ufeff \r\n\t")[:1] in ('"', "{", "["):
        raise ValueError("This descr_sm_factions.txt is Rome Remastered's JSON form, which TWEX can't rename in yet")
    if old not in names:
        raise ValueError(f"no faction {old} in {m.rel(p)}")
    if old == "slave":
        raise ValueError("the rebels' name, slave, is fixed in the engine")
    if not rn.NAME.fullmatch(new):
        raise ValueError("a name is small letters, digits and _, starting with a letter")
    if new in names:
        raise ValueError(f"there is already a faction {new}")
    if new in ("all", "slave", "none") or new in {str(f.fields.get("culture", "")).lower() for f in facs}:
        raise ValueError(f"{new} already means something else in these files (a culture, or a word the game keeps)")
    notes = ["Saved campaigns from before this won't load: they keep the old name."]
    if old in rn.FIXED:
        notes.append(f"Rome's engine has {old} built in for some things, which will no longer apply to this faction.")
    if old in {str(f.fields.get("culture", "")).lower() for f in facs}:
        notes.append(f"{old} is also a culture's name. Lists that hold both, such as ownership lines, now say {new}; "
                     "check those.")
    r = rn.Rename(old, new, names, m.campaigns(), script_keys)
    todo = {m.rel(q): q for q in rn.text_files(m.root)}
    own = {k.lower() for k in todo}
    wanted = [(x, m.find(x)) for x in rn.GAME_FILES]
    camp = m.data / "world" / "maps" / "campaign"
    mine = [c for c in m.campaigns() if (camp / c).is_dir()] or [m.default_campaign()]
    for c in mine:                                   # the game's own campaigns stay as they are
        wanted += [(x, m.campaign_file(c, x)) for x in rn.MAP_FILES]
    adopted = []
    for _x, q in wanted:
        if q is not None and not m.is_own(q) and m.data_rel(q).lower() not in own:
            todo[m.data_rel(q)] = q
            adopted.append(m.data_rel(q))
    files, said = {}, []
    for rel, q in sorted(todo.items()):
        raw = q.read_bytes()
        if not rn.has_word(raw, old):
            continue
        d = TextDoc.decode(raw, q)
        n = r.text(rel, d)
        if n:
            files[rel] = d.encode()
            said.append(f"{rel}: {n} line(s)")
    db, rel = _own_file(m, rn.MODELS)
    if db is not None:
        data, n = r.modeldb(db.read_bytes())
        if n:
            files[rel] = data
            said.append(f"{rel}: {n} place(s)")
    took = sorted(x for x in adopted if x in files)
    if took:
        notes.append(f"{ADOPTED} ({', '.join(took[:12])}{' ...' if len(took) > 12 else ''})")
    moved, copied = _rename_pictures(m, r, files)
    if moved or copied:
        said.append(f"pictures: {moved} moved, {copied} copied from the game")
    if m.text_file("expanded.txt") is None:
        notes.append("There is no expanded.txt, only the game's compiled text, so the faction's texts keep their old "
                     f"keys. Turn it into text first (twex strings-bin), then the names under {{{old.upper()}}} can follow.")
    left = [x for x in r.left if x["file"] in files or x["file"].lower() in own]
    out = _commit(m, files, f"faction {old} is now {new}", said, True, do_save,
                  {"faction": new, "was": old, "left": left[:400], "left_count": len(left)})
    out["plan"]["notes"] += notes
    return out


def _rename_pictures(m, r, files: dict) -> tuple:
    """Add the faction's pictures to files under the new name; returns how many are moved and how many copied."""
    seen, moved, copied = set(), 0, 0
    tops = ("menu/symbols", "ui", "world/maps")
    for k, base in enumerate(m.data_dirs):
        for top in tops:
            for q in sorted((base / top).rglob("*")) if (base / top).is_dir() else ():
                low = q.relative_to(base).as_posix().lower()
                if r.old not in low or low in seen or not q.is_file():
                    continue
                to = r.file_name(q.relative_to(base).as_posix())
                if to is None:
                    continue
                seen.add(low)
                if k == 0:
                    here = m.data.relative_to(m.root).as_posix()
                    pre = "" if here == "." else here + "/"
                    files[pre + q.relative_to(base).as_posix()] = None
                    files[pre + to] = q.read_bytes()
                    moved += 1
                else:
                    files["data/" + to] = q.read_bytes()
                    copied += 1
    for name in m.pack_names():
        low = name[5:] if name.startswith("data/") else name
        to = r.file_name(low) if r.old in low and low not in seen else None
        if to:
            q = m.find(low)
            if q is not None:
                files["data/" + to] = q.read_bytes()
                copied += 1
    return moved, copied


# -- a faction's emblem ---------------------------------------------------------------------------
def faction_emblem(mod, faction: str, picture, whole: bool = False, base_data=None, game=None, do_save: bool = False) -> dict:
    """One picture for all of a faction's emblems: the menu's buttons and symbols, the battle and loading symbols, the
    banner on the campaign map and the logos on the interface sheets. Each keeps its own size, and the emblem goes where
    the old one was; whole fills each menu picture instead. What isn't written is listed in left."""
    from pathlib import Path
    from ..studio.game.moddata import ModData
    from . import emblem as em
    m, _g = _open(mod, base_data, game)
    p, text, _facs = _factions(m)
    look = em.look_of(text, faction.strip().lower())
    if look is None:
        raise ValueError(f"no faction {faction} in {m.rel(p)}")
    src = Path(picture)
    if not src.is_file():
        raise ValueError(f"no picture {picture}")
    got, said, left = em.pictures(ModData(m.data), faction.strip().lower(), look, src.read_bytes(), whole)
    here = m.data.relative_to(m.root).as_posix()
    files = {("" if here == "." else here + "/") + k: v for k, v in got.items()}
    return _commit(m, files, f"emblem of {faction}: {src.name}", said, True, do_save, {"faction": faction, "left": left})


# -- effects text -----------------------------------------------------------------------------------
def _shown_names(m) -> dict:
    """Factions' and religions' names as players read them, by internal name."""
    from .effects import spans
    out = {}
    for name in ("expanded.txt", "religions.txt"):
        p = m.text_file(name)
        if p is None:
            continue
        d = TextDoc.read(p)
        for k, (a, _b) in spans(d).items():
            v = d.lines[a].split("}", 1)[1].strip()
            if v and "%" not in v:
                out.setdefault(k, v)
    return out


def effects_text(mod, kind: str, name: Optional[str] = None, overwrite: bool = False, base_data=None, game=None,
                 do_save: bool = False) -> dict:
    """Write the effects text of traits or ancillaries from their Effect lines. Without a name, all of them. Only
    texts that are missing or empty, unless overwrite."""
    from . import effects as ef
    if kind not in ef.FILES:
        raise ValueError("kind is traits or ancillaries")
    m, _g = _open(mod, base_data, game)
    data, strings = ef.FILES[kind]
    src, _rel, _own = _own_or_base(m, data)
    todo = ef.levels(TextDoc.read(src).text)
    if name:
        todo = [x for x in todo if name.lower() in (x.owner.lower(), x.name.lower())]
        if not todo:
            raise ValueError(f"no {kind[:-1] if kind == 'traits' else 'ancillary'} {name} with an EffectsDescription in {data}")
    places = [q for q in (m.find(f"text/{strings}", own=True), m.find(f"text/english/{strings}", own=True)) if q]
    own = bool(places)
    if not places:
        q = m.text_file(strings)
        if q is None:
            raise ModError(f"{strings} isn't in the mod or its base data as text")
        places = [q]
    names, files, said, rows = _shown_names(m), {}, [], []
    for q in places:
        d = TextDoc.read(q)
        got = ef.write(d, todo, overwrite, names)
        rel = m.rel(q) if own else m.data_rel(q)
        if got:
            files[rel] = d.encode()
            said += [f"{rel}: {x['key']}: {x['text']}" for x in got]
            rows += got
    return _commit(m, files, f"effects text of {name or kind}", said, own, do_save,
                   {"kind": kind, "texts": rows[:300], "count": len(rows)})


# -- the map ----------------------------------------------------------------------------------------
def regions_merge(mod, region: str, into: str, keep_port: bool = True, campaign=None, do_save: bool = False) -> dict:
    """Join two neighbouring regions: region's land goes to into, and its settlement, port (kept when into has none),
    names, armies' lines and list entries go. Lines in scripts and events that still name it are listed."""
    from ..studio.edit import mapops, save as ssave
    from ..studio.edit.mapdoc import MapDoc, StudioError
    from . import merge
    try:
        doc = MapDoc(mod, campaign)
        said, left = merge.merge(doc, region, into, keep_port, mapops)
        p = ssave.plan(doc, f"merge {region} into {into}")
        merge.other_files(doc, region, into, p, said)
    except StudioError as e:
        raise ValueError(str(e))
    plan = save.SavePlan(doc.mod.root, p.label, [save.FileChange(c.rel, c.action, c.data, c.why) for c in p.changes],
                         list(p.notes))
    from ..actions import commit
    return commit(plan, do_save, {"changes": said, "left": left, "regions": len(doc.regions_file.regions)})


def map_resize(mod, north: int = 0, south: int = 0, west: int = 0, east: int = 0, times: Optional[float] = None, campaign=None,
               do_save: bool = False) -> dict:
    """Change the size of the whole campaign map: tiles added (or taken away, below 0) at the sides, or with times the same
    land on that many times as many tiles each way. Every coordinate in the campaigns' files moves with it."""
    from ..actions import commit
    from ..studio.edit import mapops
    from ..studio.edit.mapdoc import MapDoc, StudioError
    try:
        doc = MapDoc(mod, campaign)
        rp = mapops.resize_plan(doc, north, south, west, east, times)
    except StudioError as e:
        raise ValueError(str(e))
    if rp.refused:
        raise ValueError(f"that would cut {len(rp.refused)} thing(s) off the map: " + "; ".join(rp.refused[:12])
                         + (" ..." if len(rp.refused) > 12 else ""))
    p = save.SavePlan(doc.mod.root, rp.plan.label, [save.FileChange(c.rel, c.action, c.data, c.why) for c in rp.plan.changes],
                      list(rp.notes))
    return commit(p, do_save, {"was": [doc.width, doc.height], "size": list(rp.size), "campaigns": doc.mod.sharing(doc.campaign),
                               "moved": rp.lines, "left": rp.left, "game_ready": False,
                               "about_that": "Not proven in the game: start a new campaign and look at the coasts, rivers and ports."})


def radar_draw(mod, width: Optional[int] = None, borders: bool = True, base_data=None, game=None, campaign=None,
               do_save: bool = False) -> dict:
    """Draw the campaign's radar_map1.tga and radar_map2.tga from map_regions.tga, each region in its owner's first
    colour at the campaign's start."""
    from . import radar
    m, _g = _open(mod, base_data, game, campaign)
    c, p, _rel, _own = _strat(m, campaign)
    q = m.campaign_file(c, "map_regions.tga")
    if q is None:
        raise ModError("no map_regions.tga in the mod or its base data")
    files, said, notes = radar.files(m, c, q, width, borders)
    out = _commit(m, files, f"radar maps of {c}", said, True, do_save, {"campaign": c})
    out["plan"]["notes"] += notes
    return out


# -- several campaigns -------------------------------------------------------------------------------
def campaigns_list(mod, base_data=None, game=None) -> dict:
    """The campaigns of a mod: folder, title, which menu shows it, its map and how many faction texts it has."""
    from . import campaigns as cs
    m, _g = _open(mod, base_data, game)
    names = [f.name for f in _factions(m)[2]]
    return {"campaigns": [cs.show(m, c, names) for c in m.campaigns()],
            "menus": "main is the menu's own campaign button; custom campaigns is the list of the folders in "
                     "data/world/maps/campaign/custom; none means no menu offers it, only a .cfg's default campaign."}


def campaigns_new(mod, name: str, source: Optional[str] = None, title: str = "", description: Optional[str] = None,
                  script: bool = True, base_data=None, game=None, do_save: bool = False) -> dict:
    """A new campaign, copied from another, in the menu's list of custom campaigns. script False: with an empty
    campaign_script.txt. It uses the same map until it is given one of its own."""
    from . import campaigns as cs
    m, _g = _open(mod, base_data, game)
    new, files, said, own = cs.copy(m, source or m.default_campaign(), name, title.strip(), description, script,
                                    [f.name for f in _factions(m)[2]])
    return _commit(m, files, f"new campaign {new}", said, own, do_save, {"campaign": new})


def campaigns_rename(mod, campaign: str, name: str, title: str = "", base_data=None, game=None,
                     do_save: bool = False) -> dict:
    """Move a campaign of the mod to custom/<name>, with its texts. Script and .cfg lines that name it are in left."""
    from . import campaigns as cs
    m, _g = _open(mod, base_data, game)
    if campaign.lower() == "imperial_campaign":
        raise ValueError("the menu's main campaign has to stay imperial_campaign; change its title instead, or copy it")
    if campaign not in m.campaigns() or not (m.data_dirs[0] / cs.ROOT / campaign).is_dir():
        raise ValueError(f"{campaign}: not a campaign of this mod's own; it has {', '.join(m.campaigns())}")
    new, files, said, own = cs.copy(m, campaign, name, title.strip(), None, True, [f.name for f in _factions(m)[2]], True)
    return _commit(m, files, f"campaign {campaign} is now {new}", said, own, do_save,
                   {"campaign": new, "left": cs.users(m, campaign)})


def campaigns_text(mod, campaign: Optional[str] = None, title: Optional[str] = None, description: Optional[str] = None,
                   faction: Optional[str] = None, base_data=None, game=None, do_save: bool = False) -> dict:
    """What the menu says of a campaign, or of one faction in it. Without a title or description, only show it."""
    from . import campaigns as cs
    m, _g = _open(mod, base_data, game)
    c, strat, _rel, _own = _strat(m, campaign)
    names = {f.name.lower() for f in _factions(m)[2]}
    if faction and faction.lower() not in names:
        raise ValueError(f"no faction {faction} in descr_sm_factions.txt")
    docs, own = cs.strings(m)
    token = cs.token_line(TextDoc.read(strat))[1].upper()
    files, said, texts = {}, [], {}
    keys = {"title": f"{token}_{faction}_TITLE".upper() if faction else f"{cs.leaf(c)}_TITLE".upper()}
    if faction:
        keys["description"] = f"{token}_{faction}_DESCR".upper()
    now = {k: cs.value(docs[0][1], cs.spans(docs[0][1]), key) for k, key in keys.items()}
    if not faction:
        q = m.find(f"{cs.ROOT}/{c}/description.txt")
        now["description"] = TextDoc.read(q).text.strip() if q else None
    if title is not None:
        texts[keys["title"]] = title.strip()
    if description is not None and faction:
        texts[keys["description"]] = description.strip()
    if texts:
        for rel, d in docs:
            done = cs.put(d, texts)
            if done:
                files[rel] = d.encode()
                said.append(f"{rel}: {', '.join(done)}")
    if description is not None and not faction:
        files[f"data/{cs.ROOT}/{c}/description.txt"] = (description.strip() + "\r\n").encode("utf-8")
        said.append("description.txt")
    return _commit(m, files, f"texts of {c}" + (f", {faction}" if faction else ""), said, own, do_save,
                   {"campaign": c, "faction": faction, "now": now})


# -- unit cards and the real world -------------------------------------------------------------------
def _write_out(out, data: bytes, replace: bool = False) -> str:
    from pathlib import Path
    p = Path(out)
    if p.exists() and not replace:
        raise ValueError(f"{p} is there already; give another name")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return str(p)


def portraits_list(mod, out=None, units: Optional[List[str]] = None, faction: Optional[str] = None,
                   folder: Optional[str] = None, base_data=None, game=None, do_save: bool = True) -> dict:
    """The unit list (inputfile.txt) for Feral Interactive's unit card scene for Blender: a line per unit and faction
    with its model and textures. out: where to write it. folder: the scene's game folder (default: the mod's name)."""
    from pathlib import Path
    from ..studio.game.moddata import ModData
    from . import portraits as po
    m, g = _open(mod, base_data, game)
    if g not in ("m2ex", "m2tw"):
        raise ValueError("the unit card scene is Medieval II's")
    rows, left = po.rows(ModData(m.data), (folder or m.root.name).replace(" ", "_"), units, faction)
    text = po.text(rows)
    res = {"cards": len(rows), "models": len({r["model"] for r in rows}), "left": left[:300], "left_count": len(left),
           "first": rows[:20],
           "next": "Put the models as <model>_lod0.dae in source_assets/models/human/<game folder> and the textures as "
                   ".dds in source_assets/textures/human/<game folder>. Poses are the first of each kind; mounts and "
                   "engines are left as / for you to name."}
    if out and do_save:
        p = Path(out)
        res["wrote"] = _write_out(p / "inputfile.txt" if p.is_dir() else p, text.encode("utf-8"))
    return res


def _earth(mod, campaign):
    from ..studio.edit.mapdoc import MapDoc
    from . import earth
    return MapDoc(mod, campaign), earth


def earth_fit(mod, towns: List[str], campaign=None, do_save: bool = False) -> dict:
    """Work out where on Earth the campaign map lies from two or more towns (London=51.51,-0.13), and how far each
    town is from its place. Saving keeps the box in .twex/realworld.json, which the map editor uses."""
    from ..studio.edit import realworld as rw
    from ..studio.edit.mapdoc import StudioError
    try:
        doc, earth = _earth(mod, campaign)
        given = [earth.town(t) for t in towns]
        pts = [(*earth.tile_of(doc, n)[1:], lat, lon) for n, lat, lon in given]
        box = earth.fit(pts, doc.width, doc.height)
        off = earth.off_by(box, pts, [n for n, _a, _o in given], doc.width, doc.height)
        if do_save:
            rw.save_box(doc, box)
    except StudioError as e:
        raise ValueError(str(e))
    far = max(t["tiles_off"] for t in off)
    note = ("" if far <= 6 else f"A town is {far:g} tiles off, so this map is in no regular projection. Give the same towns "
            "with the picture, and it is bent to pass through them.")
    return {"note": note, "box": {k: round(getattr(box, k), 4) for k in ("north", "south", "west", "east")}, "towns": off,
            "saved": do_save, "file": rw.box_file(doc).relative_to(doc.mod.root).as_posix()}


def earth_picture(mod, picture, north: float, south: float, west: float, east: float, out, plain: bool = False,
                  lines: bool = True, towns: Optional[List[str]] = None, campaign=None,
                  do_save: bool = True) -> dict:
    """Redraw a map picture with known corners (degrees) so that it lies over the campaign map, with the map's
    borders, coasts and towns on it. plain: the picture has evenly spaced latitudes, not Mercator. towns
    (London=51.51,-0.13): bend it to pass through these, for a map that is in no regular projection."""
    import io
    from PIL import Image
    from ..studio.edit import realworld as rw
    from ..studio.edit.mapdoc import StudioError
    try:
        doc, earth = _earth(mod, campaign)
        box, _where = rw.load_box(doc)
        given = [earth.town(t) for t in towns or ()]
        pts = [(*earth.tile_of(doc, n)[1:], lat, lon) for n, lat, lon in given]
        if box is None and len(pts) > 1:
            box = earth.fit(pts, doc.width, doc.height)
        if box is None:
            raise ValueError("where the campaign map lies on Earth isn't known yet; give some towns first (twex earth fit)")
        scale = max(1, min(8, 3000 // max(doc.width, doc.height)))
        with Image.open(picture) as im:
            got = earth.warp(im, rw.Box(north, south, west, east), box, doc.width, doc.height, scale, plain, pts)
        if lines:
            got = earth.draw_map(got, doc, scale)
    except StudioError as e:
        raise ValueError(str(e))
    b = io.BytesIO()
    got.save(b, format="PNG")
    return {"wrote": _write_out(out, b.getvalue()) if do_save else None, "size": list(got.size), "pixels_per_tile": scale}
