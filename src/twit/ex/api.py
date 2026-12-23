"""The `ex` functions behind the CLI, the MCP server and the window
(re-exported by twit.actions): the engine switch files, the M2EX/REX unit
lines, REX's senates, event counters, recruitment pools, and the current
script API. Plain arguments in, plain data out; anything that changes
files returns a save plan and writes only with do_save, through
actions.commit (backed up, undoable).

Written for this project.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from .. import save
from ..formats.text import TextDoc
from ..mod import Mod
from . import counters as counters_mod
from . import scan, scriptapi, senate, switches, units


def _ctx(mod, base_data=None, campaign=None, game=None):
    from ..actions import game_of, open_mod
    m = open_mod(mod, base_data)
    return m, game_of(m, game, campaign)


def _commit(p, do_save, extra=None):
    from ..actions import commit
    return commit(p, do_save, extra)


def _target(m: Mod, name: str):
    """The file to edit: the mod's own copy, else a new one in the mod built from the base game's."""
    own = m.find(name, own=True)
    if own:
        return own, m.rel(own), TextDoc.read(own), []
    base = m.find(name)
    rel = "data/" + name
    if base:
        return None, rel, TextDoc.read(base), [f"The mod had no {name}; the plan copies the base game's into the "
                                               "mod with the change."]
    return None, rel, None, []


def _plan(m: Mod, rel: str, doc: TextDoc, label: str, why: str, notes: List[str]):
    p = save.plan_files(m.root, {rel: doc.encode()}, label, {rel: why})
    p.notes.extend(notes)
    return p


# ---------------------------------------------------------------------------
# the catalogue

def ex_catalogue(engine_source=None, do_save: bool = False) -> dict:
    """What the engine reads (switch keys, unit lines, attributes, capabilities): from an engine checkout when
    given (saved for later with do_save), else the saved or shipped one."""
    if engine_source:
        cat = scan.scan(engine_source)
        if do_save:
            scan.saved_path().parent.mkdir(parents=True, exist_ok=True)
            import json
            scan.saved_path().write_text(json.dumps(cat, indent=1) + "\n", encoding="utf-8")
            scan.clear_cache()
        src = f"engine source {engine_source}"
    else:
        cat = scan.load()
        src = cat.get("from", "")
    return {"from": src, "engine_commit": cat.get("engine_commit"), "saved": bool(engine_source and do_save),
            "saved_to": str(scan.saved_path()) if engine_source and do_save else None,
            "switches": {f: len(k) for f, k in cat["switches"].items()},
            "unit_lines": {g: len(e["line_order"]) for g, e in cat["edu"].items()},
            "attributes": {g: len(e["attributes"]) for g, e in cat["edu"].items()},
            "capabilities": {g: len(v) for g, v in cat["capabilities"].items()},
            "unit_limits": {g: e["limits"] for g, e in cat["edu"].items()}}


# ---------------------------------------------------------------------------
# switch files

def ex_switches(mod, file: str = "descr_caps_ex.txt", base_data=None, game=None, group: Optional[str] = None,
                set_only: bool = False, match: str = "", engine_source=None) -> dict:
    """Every setting of descr_caps_ex.txt or descr_ex.txt this game's engine reads: what it takes, the value
    the mod sets, what the engine ends up with, and the mod file's own comment about it."""
    if file not in switches.FILES:
        raise ValueError(f"file is one of {', '.join(switches.FILES)}")
    m, g = _ctx(mod, base_data, None, game)
    p = m.find(file)
    text = TextDoc.read(p).text if p else ""
    sp = switches.specs(file, g.id, engine_source)
    entries = switches.read(text, set(sp)) if text else []
    active = {e.key: e for e in entries if e.active}
    commented = {e.key: e for e in entries if not e.active}
    rows = []
    for k, d in sorted(sp.items(), key=lambda kv: (switches.group_of(kv[0]), kv[0])):
        if g.id not in d.get("games", []) or d.get("type") in (None,):
            continue
        if group and switches.group_of(k) != group:
            continue
        if match and match.lower() not in k.lower():
            continue
        e = active.get(k)
        if set_only and not e:
            continue
        row = {"key": k, "group": switches.group_of(k), "takes": switches.describe(d), "type": d.get("type"),
               "default": switches.default_of(d), "engine_ships": (d.get("shipped") or {}).get(g.id)}
        if d.get("options"):
            row["options"] = d["options"]
        for b in ("min", "max", "count"):
            if b in d:
                row[b] = d[b]
        if d.get("patch"):
            row["needs_patch"] = d["patch"]
        if d.get("type") == "retired":
            row["retired"] = True
        if e:
            ok, eff, why = switches.effective(e.value, d)
            row.update({"mod_sets": e.value, "line": e.line, "engine_uses": eff, "understood": ok})
            if why:
                row["why"] = why
            if e.comment:
                row["about"] = " ".join(e.comment)[:400]
        elif k in commented:
            row["commented_out"] = commented[k].value
            if commented[k].comment:
                row["about"] = " ".join(commented[k].comment)[:400]
        rows.append(row)
    unknown = [e.as_dict() for e in entries if e.active and e.key not in sp]
    return {"file": m.rel(p) if p else None, "game": g.id, "exists": bool(p),
            "own": bool(p and m.is_own(p)), "settings": rows, "lines_the_engine_skips": unknown,
            "findings": switches.check_text(file, text, g.id, engine_source) if text else [],
            "groups": list(switches.GROUPS)}


def ex_switch_set(mod, values: Dict[str, Optional[str]], file: Optional[str] = None, base_data=None, game=None,
                  force: bool = False, remove: bool = False, engine_source=None, do_save: bool = False) -> dict:
    """Set switches (key -> value; null switches a key off by commenting it out, or removes the line with
    remove). The file is worked out from each key when not given. Refuses values the engine wouldn't read."""
    m, g = _ctx(mod, base_data, None, game)
    by_file: Dict[str, Dict[str, Optional[str]]] = {}
    for k, v in values.items():
        f = file
        if not f:
            where = switches.where(k, engine_source)
            if not where:
                raise ValueError(f"{k} is in neither {' nor '.join(switches.FILES)} for this engine")
            f = where[0]
        by_file.setdefault(f, {})[k] = v
    files: Dict[str, bytes] = {}
    why: Dict[str, str] = {}
    said: List[str] = []
    notes: List[str] = []
    for f, vals in by_file.items():
        _own, rel, doc, n = _target(m, f)
        notes += n
        if doc is None:
            doc = TextDoc.decode(switches.new_file_text(f, g.id, engine_source).encode("latin-1"))
            notes.append(f"The mod had no {f}; the plan starts one with every key listed and commented out.")
        s = switches.set_values(doc, f, g.id, vals, engine_source, force, comment_out=not remove)
        files[rel] = doc.encode()
        why[rel] = "; ".join(s)
        said += s
    p = save.plan_files(m.root, files, f"switches: {'; '.join(said)[:90]}", why)
    p.notes.extend(notes)
    after = {}
    for f in by_file:
        rel = next(r for r in files if r.lower().endswith(f.lower()))
        after[f] = switches.check_text(f, files[rel].decode("latin-1"), g.id, engine_source)
    return _commit(p, do_save, {"changes": said, "findings_after": after})


def ex_switch_new(mod, file: str, base_data=None, game=None, engine_source=None, do_save: bool = False) -> dict:
    """Start descr_caps_ex.txt or descr_ex.txt in the mod: every key, commented out, with what it takes."""
    m, g = _ctx(mod, base_data, None, game)
    if file not in switches.FILES:
        raise ValueError(f"file is one of {', '.join(switches.FILES)}")
    if m.find(file, own=True):
        raise ValueError(f"the mod already has {file}")
    rel = "data/" + file
    p = save.plan_files(m.root, {rel: switches.new_file_text(file, g.id, engine_source).encode("latin-1")},
                        f"new {file}", {rel: "every key the engine reads, commented out"})
    return _commit(p, do_save)


# ---------------------------------------------------------------------------
# units

def _unit_context(m: Mod, g, engine_source=None):
    """Battle model names the game loads, mount classes, ethnicities, horse_rework."""
    from ..formats import moddata
    from ..formats.text import read_text
    models = None
    caps = m.find("descr_caps_ex.txt")
    caps_vals = switches.values(read_text(caps)) if caps else {}
    source = caps_vals.get("model_battle_source").value.split()[0] if "model_battle_source" in caps_vals else None
    if g.id == "rex" or source == "text":
        dmb = m.find("descr_model_battle.txt")
        if dmb:
            models = set(moddata.parse_model_types(read_text(dmb)))
    else:
        db = m.find("unit_models/battle_models.modeldb")
        if db:
            names = moddata.parse_modeldb_names(db.read_bytes().decode("latin-1"))
            models = set(names) if names else None
    mounts = None
    mp = m.find("descr_mount.txt")
    if mp:
        mounts = {}
        cur = None
        for line in read_text(mp).splitlines():
            s = line.split(";")[0].strip()
            w = s.split(None, 1)
            if not w:
                continue
            if w[0] == "type" and len(w) > 1:
                cur = w[1].strip().lower()
            elif w[0] == "class" and cur and len(w) > 1:
                mounts[cur] = w[1].strip().lower()
    eth = None
    ep = m.find("descr_ethnicities_ex.txt")
    if ep:
        import re
        eth = {x.lower() for x in re.findall(r"^\s*ethnicity\s+(\w+)", read_text(ep), re.M)}
    hr = caps_vals.get("horse_rework")
    horse = not (hr and hr.value.split()[:1] == ["0"])
    return models, mounts, eth, horse, source


def ex_units(mod, base_data=None, game=None, unit: Optional[str] = None, feature: Optional[str] = None,
             limit: int = 60, engine_source=None) -> dict:
    """The M2EX/REX additions export_descr_unit.txt uses (dismounting, crowd spacing, soldiers blocks,
    replenishment, new attributes), one unit in full, or the units using one feature; and the findings."""
    m, g = _ctx(mod, base_data, None, game)
    p = m.find("export_descr_unit.txt")
    if not p:
        raise ValueError("no export_descr_unit.txt in the mod or its base data")
    doc = TextDoc.read(p)
    us = units.read(doc)
    from .. import rr as rr_mod
    rr = g.id == "rex" and rr_mod.is_rr(m)
    out: dict = {"file": m.rel(p), "game": g.id, "summary": units.summary(us, g.id)}
    if rr:
        vi = sum(1 for u in us if u.get("voice_indexes"))
        rb = sum(1 for u in us if u.get("rebalance_statblock"))
        out["rome_remastered"] = {
            "units_with_voice_indexes": vi, "units_with_rebalance_statblock": rb,
            "note": "Rome Remastered data: its own lines are read as RR reads them. REX doesn't read voice_indexes "
                    "or rebalance_statblock yet and stops reading a unit at either, so a mod for REX leaves them "
                    "out." if vi or rb else "Rome Remastered data: its own lines are read as RR reads them."}
    if unit:
        u = units._unit(us, unit)
        out["unit"] = {"name": u.name, "line": u.start + 1, "extras": u.extras(), "attributes": u.attributes,
                       "lines": [{"key": ln.key, "value": ln.value, "line": ln.index + 1} for ln in u.lines]}
        if u.rebalance:
            out["unit"]["rebalance_statblock"] = [{"key": ln.key, "value": ln.value, "line": ln.index + 1}
                                                  for ln in u.rebalance]
        sel = [u]
    else:
        sel = us
    if feature:
        hits = [u.name for u in us if feature in u.extras() or feature in u.attributes]
        out["using"] = {"feature": feature, "count": len(hits), "units": hits[:limit]}
    models, mounts, eth, horse, source = _unit_context(m, g)
    f = units.check_units(sel, g.id, models, {u.name for u in us}, horse, mounts, engine_source, eth, rr=rr)
    order = {"fatal": 0, "error": 1, "warning": 2, "note": 3}
    f.sort(key=lambda x: (order[x["severity"]], x["line"]))
    out["findings"] = f[:limit] if limit else f
    out["finding_counts"] = {s: sum(x["severity"] == s for x in f) for s in order}
    out["models_from"] = ("descr_model_battle.txt" if (g.id == "rex" or source == "text") else
                          "battle_models.modeldb") if models is not None else "not found (model names not checked)"
    out["limits"] = units.limits(g.id, engine_source)
    out["spacing_defaults"] = units.VANILLA_SPACING
    return out


def ex_units_edit(mod, ops: List[dict], base_data=None, game=None, force: bool = False, engine_source=None,
                  do_save: bool = False) -> dict:
    """Change units: set or remove a line (placed where the engine reads it), attributes, crowd spacing,
    dismounting, field replenishment, or turn a soldier line into a soldiers block. See units.apply_ops."""
    m, g = _ctx(mod, base_data, None, game)
    _own, rel, doc, notes = _target(m, "export_descr_unit.txt")
    if doc is None:
        raise ValueError("no export_descr_unit.txt in the mod or its base data")
    said = units.apply_ops(doc, ops, g.id, engine_source, force)
    names = {op.get("unit") for op in ops}
    us = units.read(doc)
    models, mounts, eth, horse, _s = _unit_context(m, g)
    from .. import rr as rr_mod
    after = units.check_units([u for u in us if u.name in names], g.id, models, {u.name for u in us}, horse,
                              mounts, engine_source, eth, rr=g.id == "rex" and rr_mod.is_rr(m))
    p = _plan(m, rel, doc, f"units: {'; '.join(said)[:90]}", "; ".join(said), notes)
    return _commit(p, do_save, {"changes": said, "findings_after": [x for x in after if x["severity"] != "note"]})


# ---------------------------------------------------------------------------
# senate

def _senate_sets(m: Mod, g, campaign=None):
    from ..check import Context
    c = Context(m, g, campaign)
    try:
        factions = c.faction_names
    except Exception:
        factions = None
    sup = None
    try:
        st = c.strat
        if st is not None:
            sup = {getattr(f, "superfaction", "").lower() for f in st.factions if getattr(f, "superfaction", "")}
    except Exception:
        pass
    unit_names = None
    try:
        unit_names = {u.type.lower() for u in c.units} if c.units is not None else None
    except Exception:
        pass
    settlements = None
    try:
        regs = c.regions
        if regs is not None:
            settlements = {r.settlement.lower() for r in regs if getattr(r, "settlement", "")}
    except Exception:
        pass
    strings = None
    keys = set()
    from ..formats import moddata
    from ..formats.text import read_text
    for name in ("expanded_bi.txt", "strat.txt", "expanded.txt"):
        p = m.text_file(name)
        if p:
            keys |= {k.lower() for k in moddata.parse_string_keys(read_text(p))}
    strings = keys or None
    return factions, sup, unit_names, settlements, strings


def ex_senate(mod, base_data=None, campaign=None, game=None) -> dict:
    """REX's senates: each senate with its superfactions, offices, unit rewards and reward pools, and findings."""
    m, g = _ctx(mod, base_data, campaign, game)
    p = m.find(senate.FILE)
    if not p:
        return {"file": None, "game": g.id, "note": "No descr_senate_ex.txt: the game uses descr_senate.txt and "
                "the one Roman senate. 'twit ex senate-edit' with add_senate starts one."}
    doc = TextDoc.read(p)
    root, problems = senate.parse(doc)
    factions, sup, unit_names, settlements, strings = _senate_sets(m, g, campaign)
    ctr = counters_mod.counters(m, campaign)
    known = {c["name"] for c in ctr["counters"] if c["sets"] or c.get("probably_set_by_script")}
    out = {"file": m.rel(p), "game": g.id, **senate.overview(root),
           "findings": senate.check(root, problems, factions, sup, unit_names, settlements, known, strings)}
    if g.id != "rex":
        out["note"] = "descr_senate_ex.txt is read by REX only."
    return out


def ex_senate_edit(mod, ops: List[dict], base_data=None, campaign=None, game=None, do_save: bool = False) -> dict:
    """Change descr_senate_ex.txt: set or remove a setting in any block, add or remove a block (an office, a
    mission, a unit list), add a senate (empty or copied from another). See senate.apply_ops."""
    m, g = _ctx(mod, base_data, campaign, game)
    _own, rel, doc, notes = _target(m, senate.FILE)
    if doc is None:
        doc = TextDoc.new(["; descr_senate_ex.txt, started by TWIT. See the REX docs page descr_senate_ex."])
        notes.append("The mod had no descr_senate_ex.txt; the plan starts one.")
    said = senate.apply_ops(doc, ops)
    root, problems = senate.parse(doc)
    factions, sup, unit_names, settlements, strings = _senate_sets(m, g, campaign)
    after = senate.check(root, problems, factions, sup, unit_names, settlements, None, strings)
    p = _plan(m, rel, doc, f"senate: {'; '.join(said)[:90]}", "; ".join(said), notes)
    if g.id != "rex":
        p.notes.append("descr_senate_ex.txt is read by REX only.")
    return _commit(p, do_save, {"changes": said, "findings_after": after})


# ---------------------------------------------------------------------------
# counters, pools, capabilities

def ex_counters(mod, base_data=None, campaign=None, game=None, match: str = "", limit: int = 80) -> dict:
    """Every event counter: where scripts, descr_strat, buildings, units and senates set it and read it;
    the ones read and never set (whatever waits on them never happens)."""
    m, g = _ctx(mod, base_data, campaign, game)
    r = counters_mod.counters(m, campaign)
    rows = [c for c in r["counters"] if match.lower() in c["name"]]
    r["counters"] = rows[:limit] if limit else rows
    r["shown"] = len(r["counters"])
    r["matched"] = len(rows)
    r["note"] = ("Counters a script builds from pieces (\"prefix_\" + name) can't be followed exactly; those are "
                 "listed as probably_set_by_script.")
    return r


def ex_pools(mod, base_data=None, game=None, unit: Optional[str] = None, limit: int = 60,
             engine_source=None) -> dict:
    """The recruitment pools in export_descr_buildings.txt (recruit_pool lines, both games), with findings,
    and capability words only the other game reads."""
    m, g = _ctx(mod, base_data, None, game)
    p = m.find("export_descr_buildings.txt")
    if not p:
        raise ValueError("no export_descr_buildings.txt")
    from ..formats.text import read_text
    text = read_text(p)
    es = counters_mod.pools(text)
    sel = [e for e in es if not unit or e["unit"].lower() == unit.lower()]
    f = counters_mod.check_pools(es, g.id) + counters_mod.check_capabilities(text, g.id, engine_source)
    return {"file": m.rel(p), "game": g.id, "pools": len(es), "units_with_pools": len({e["unit"] for e in es}),
            "with_event_counter": sum("event_counter" in e["requires"] for e in es),
            "entries": sel[:limit], "findings": f[:200], "finding_count": len(f)}


# ---------------------------------------------------------------------------
# script API

def ex_api_sync(engine_source: str, do_save: bool = False) -> dict:
    """Copy both games' current script API files (Squirrel api.d.nut, Lua eop.lua) from an engine checkout
    into TWIT's own folder, for look-ups and checks without the checkout."""
    return scriptapi.sync(engine_source, do_save)


def ex_api(query: str = "", game: str = "m2ex", lang: str = "both", limit: int = 40, engine_source=None) -> dict:
    """Search the current API (both languages) of one game; with no query, what the API holds."""
    if not query:
        return scriptapi.summary(game, engine_source)
    return scriptapi.search(query, game, lang, limit, engine_source)


def ex_api_events(game: str = "m2ex", lang: str = "squirrel", match: str = "", engine_source=None) -> dict:
    if lang == "lua":
        evs = scriptapi.lua_events(game, None, engine_source)
    else:
        p, which = scriptapi.api_file(game, None, engine_source, fallback=False)
        if p is None:
            raise ValueError("no current api.d.nut: run 'twit ex api-sync --engine-source DIR --save' once")
        evs = scriptapi.events(p)
    hits = [e for e in evs if match.lower() in e.lower()]
    return {"game": game, "language": lang, "events": len(evs), "matched": len(hits), "names": hits,
            "how": "Squirrel: ::events.on(\"Name\", function(e) {...}); Lua: function onName(eventData) ... end"}


def ex_eop(mod, base_data=None, game=None, engine_source=None, limit: int = 200) -> dict:
    """An EOP (M2TWEOP) mod on M2EX or REX: what EOP files it carries, every call of its Lua plugin against the
    engine's EOP layer (missing, ignored, events newer than the engine), EOP launcher settings that are on, and
    the units it adds from files."""
    from . import eop
    m, g = _ctx(mod, base_data, None, game)
    return eop.report(m.root, g.id, engine_source, limit)


def ex_eop_convert(src, game: str = "m2ex", out=None, mod=None, engine_source=None, do_save: bool = False) -> dict:
    """A draft Squirrel module for one engine from an EOP Lua script (a .lua file, or a mod: its plugin scripts).
    With out the result goes to that file; with mod it is planned into the mod as script/modules/eop_<name>.nut,
    saved when do_save. Review every "TWIT:" note before using it."""
    from . import eop
    from ..actions import open_mod
    if game not in ("m2ex", "rex"):
        raise ValueError("game is m2ex or rex: convert once per engine, the two keep separate scripts")
    srcp = Path(src)
    if out and Path(out).exists():
        raise ValueError(f"{out} is there already; give another name")
    sources = eop.lua_files(srcp) if srcp.is_dir() else [srcp]
    if not sources:
        raise ValueError(f"{src}: no EOP Lua scripts (eopData/eopScripts) found")
    results, files = [], {}
    for sp in sources:
        stem = re.sub(r"\W+", "_", sp.stem.lower()).strip("_") or "script"
        r = eop.to_squirrel(sp.read_text(encoding="utf-8", errors="replace"), game, engine_source, None,
                            f"eop_{stem}")
        rel = f"script/modules/eop_{stem}.nut"
        files[rel] = r["output"].encode("utf-8")
        results.append({"source": str(sp), "target": rel, "summary": r["summary"], "mapped": r["mapped"],
                        "approximate": r["approximate"], "unmapped": r["unmapped"],
                        "unknown_members": r["unknown_members"], "notes": r["notes"],
                        **({} if (mod or out) else {"output": r["output"]})})
    info = {"game": game, "files": results,
            "note": "A draft: every TWIT: comment marks a call to check or rewrite. Not tested in game."}
    if mod:
        m = open_mod(mod)
        p = save.plan_files(m.root, files, f"convert EOP Lua to {game} Squirrel",
                            {rel: "converted EOP script" for rel in files})
        return _commit(p, do_save, info)
    if out:
        if len(files) != 1:
            raise ValueError("out takes one script; give mod to write several")
        target = Path(out).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(next(iter(files.values())))
        info["written"] = str(target)
    return info


def ex_script_check(mod, base_data=None, game=None, engine_source=None, limit: int = 100) -> dict:
    """Every .nut and .lua script of the mod against the current API: events.on() names the engine doesn't
    know (it throws on load), members of the engine's tables that don't exist, Lua handlers no event calls."""
    m, g = _ctx(mod, base_data, None, game)
    found = []
    files = 0
    roots = [m.root / "script", m.data / "script", m.data / "scripts"]
    for folder in roots:
        if not folder.is_dir():
            continue
        for p in sorted(folder.rglob("*")):
            if p.suffix.lower() not in (".nut", ".lua") or not p.is_file():
                continue
            files += 1
            text = p.read_text(encoding="utf-8", errors="replace")
            res = scriptapi.check_squirrel(text, g.id, None, engine_source) if p.suffix.lower() == ".nut" \
                else scriptapi.check_lua(text, g.id, engine_source)
            for x in res:
                found.append({**x, "file": m.rel(p)})
    from . import eop
    for p in eop.lua_files(m.root):           # an EOP mod's Lua plugin
        files += 1
        for x in eop.check_lua(p.read_text(encoding="utf-8", errors="replace"), g.id, engine_source):
            found.append({**x, "file": m.rel(p)})
    have = scriptapi.api_file(g.id, None, engine_source, fallback=False)[0] is not None
    return {"game": g.id, "files": files, "findings": found[:limit] if limit else found, "count": len(found),
            "api": "current" if have else "none",
            "note": None if have else "No current API files, so nothing was checked: run 'twit ex api-sync "
                                      "--engine-source DIR --save' with an engine checkout."}


# ---------------------------------------------------------------------------
# engine facts: script names per game, builds, limits (twit.ex.facts, twit.ex.limits)

def ex_facts(query: str = "", game: str = "", kind: str = "", limit: int = 60, engine_source=None) -> dict:
    from . import facts
    return facts.lookup(query, game, kind, limit, engine_source)


def ex_builds(build: str = "", limit: int = 40) -> dict:
    from . import facts
    return facts.builds_report(build, None, limit)


def ex_facts_scan(engine_source: str, builds: bool = True, do_save: bool = False) -> dict:
    from . import facts
    return facts.rescan(engine_source, builds, do_save)


def ex_build_check(mod, base_data=None, game=None, build: str = "", game_folder: str = "", campaign=None) -> dict:
    from . import facts
    return facts.build_check(mod, game, build, game_folder, base_data, campaign)


def ex_limits(query: str = "", game: str = "") -> dict:
    from . import limits
    return limits.report(query, game)
