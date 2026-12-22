"""twex check, rule group "ex": what the EX engines added and read quietly.

Switch files (descr_caps_ex.txt, descr_ex.txt) checked against the
engine's own parser; the M2EX/REX unit lines (order, dismounting, crowd
spacing, soldiers blocks, limits, attributes); switches that need other
files to mean anything; REX's descr_senate_ex.txt; event counters waited
on and never set; recruitment pool lines; capabilities only the other game
reads; and the mod's scripts against the current script API, when TWEX has
it (twex ex api-sync).

Written for this project.
"""
from __future__ import annotations

from ..formats.text import TextDoc, read_text
from . import counters, scriptapi, senate, switches, units


def run(c) -> None:
    mod, game = c.mod, c.game.id
    caps_vals = {}
    for fname in switches.FILES:
        p = mod.find(fname, own=True)
        if not p:
            continue
        text = TextDoc.read(p).text
        if fname == "descr_caps_ex.txt":
            caps_vals = switches.values(text)
        for f in switches.check_text(fname, text, game):
            c.add(f["code"], f["severity"], f["message"], p, f["line"])
    if not caps_vals:
        p = mod.find("descr_caps_ex.txt")
        if p:
            caps_vals = switches.values(read_text(p))
    _caps_needs(c, caps_vals)
    _units(c)
    if game == "rex":
        _senate(c)
    _counters(c)
    _pools(c)
    _scripts(c)


def _v(vals, key):
    e = vals.get(key)
    return e.value.split()[0] if e and e.value else None


def _caps_needs(c, vals) -> None:
    mod = c.mod
    caps = mod.find("descr_caps_ex.txt")
    src = _v(vals, "model_battle_source")
    if src == "text" and not mod.find("descr_model_battle.txt"):
        c.add("ex.needs_model_battle", "fatal", "descr_caps_ex.txt sets model_battle_source text, but there is no "
              "descr_model_battle.txt for the engine to read.", caps, vals["model_battle_source"].line)
    if src == "modeldb" and c.game.id == "m2ex" and not mod.find("unit_models/battle_models.modeldb"):
        c.add("ex.needs_modeldb", "fatal", "model_battle_source modeldb, but unit_models/battle_models.modeldb is "
              "missing.", caps, vals["model_battle_source"].line)
    for key, fname in (("vegetation_source", "descr_vegetation.txt"), ("items_source", "descr_items.txt"),
                       ("geography_source", "descr_geography.txt" if c.game.id == "rex"
                        else "descr_geography_new.txt")):
        if _v(vals, key) == "text" and not mod.find(fname):
            c.add("ex.needs_text_source", "error", f"{key} text, but {fname} isn't there to read.", caps,
                  vals[key].line)
    if _v(vals, "geography_source") == "text":
        c.add("ex.geography_text_slow", "note", "geography_source text re-reads every battlefield texture at each "
              "start (much slower) and a missing texture spoils the whole climate data; the engine's file "
              "suggests it only for regenerating the cache.", caps, vals["geography_source"].line)
    if _v(vals, "enable_file_toggles") == "true" and not mod.find("descr_toggles_ex.txt") and len(mod.data_dirs) > 1:
        c.add("ex.needs_toggles", "warning", "enable_file_toggles true, but there is no descr_toggles_ex.txt.",
              caps, vals["enable_file_toggles"].line)
    edb = mod.find("export_descr_buildings.txt")
    edb_text = read_text(edb) if edb else None
    if edb_text is not None:
        low = edb_text.lower()
        if _v(vals, "trade_fleet_source") == "capability" and "trade_fleet" not in low:
            c.add("ex.no_trade_fleet_capability", "warning", "trade_fleet_source capability, but no building has "
                  "a trade_fleet capability, so no port ever gets sea trade fleets.", caps,
                  vals["trade_fleet_source"].line)
        if _v(vals, "default_recruitment_slots") == "0" and "recruitment_slots" not in low:
            c.add("ex.no_recruitment_slots", "fatal", "default_recruitment_slots 0 and no building grants "
                  "recruitment_slots: no settlement can recruit anything.", caps,
                  vals["default_recruitment_slots"].line)
        dn = _v(vals, "default_naval_recruitment_slots")
        if dn and dn != "shared" and dn.isdigit() and int(dn) == 0 and "naval_recruitment_slots" not in low:
            c.add("ex.no_naval_slots", "error", "default_naval_recruitment_slots 0 and no building grants "
                  "naval_recruitment_slots: no port can train ships.", caps,
                  vals["default_naval_recruitment_slots"].line)
    if _v(vals, "resource_role_source") == "data_only":
        rp = mod.find("descr_sm_resources.txt")
        if rp and "has_mine" not in read_text(rp):
            c.add("ex.no_mine_flags", "warning", "resource_role_source data_only, but descr_sm_resources.txt has "
                  "no has_mine flag: no resource can be mined.", caps, vals["resource_role_source"].line)


def _units(c) -> None:
    p = c.mod.find("export_descr_unit.txt", own=True)
    if not p:
        return
    from .api import _unit_context
    doc = TextDoc.read(p)
    us = units.read(doc)
    models, mounts, eth, horse, _s = _unit_context(c.mod, c.game)
    found = units.check_units(us, c.game.id, models, {u.name for u in us}, horse, mounts, None, eth,
                              rr=c.rr)
    notes = [f for f in found if f["code"] == "ex.attribute_unknown"]
    for f in found:
        if f["code"] == "ex.attribute_unknown":
            continue
        c.add(f["code"], f["severity"], f["message"], p, f["line"])
    if notes:
        names = sorted({f["message"].split("attribute ")[1].split(" ")[0] for f in notes})
        c.add("ex.attribute_unknown", "note", f"{len(notes)} unit attribute uses are the mod's own words the engine "
              f"acts on nothing for ({', '.join(names[:10])}{' ...' if len(names) > 10 else ''}); scripts and "
              "conditions can still test them.", p)


def _senate(c) -> None:
    p = c.mod.find(senate.FILE)
    if not p:
        return
    from .api import _senate_sets
    root, problems = senate.parse(TextDoc.read(p))
    factions, sup, unit_names, settlements, strings = _senate_sets(c.mod, c.game, c.campaign)
    ctr = counters.counters(c.mod, c.campaign)
    known = {x["name"] for x in ctr["counters"] if x["sets"] or x.get("probably_set_by_script")}
    for f in senate.check(root, problems, factions, sup, unit_names, settlements, known, strings):
        if f["code"] == "senate.not_a_superfaction" or f["code"] == "senate.serves_nothing":
            pass
        c.add(f["code"], f["severity"], f["message"], p, f["line"])


def _counters(c) -> None:
    r = counters.counters(c.mod, c.campaign)
    gating = []
    for row in r["counters"]:
        if row["name"] in r["never_set"]:
            where = row["read_at"]
            if any(("export_descr_buildings" in w or "export_descr_unit" in w or "descr_senate_ex" in w)
                   for w in where):
                gating.append(row)
    for row in gating[:40]:
        first = next(w for w in row["read_at"] if "export_descr_buildings" in w or "export_descr_unit" in w
                     or "descr_senate_ex" in w)
        rel, _, line = first.rpartition(":")
        path = c.mod.root / rel if not rel.startswith("(base)") else None
        c.add("ex.counter_never_set", "warning", f"event counter {row['name']} gates buildings, units or senate "
              f"offices ({len(row['read_at'])} place(s) read it), but nothing sets it: no set_event_counter, "
              "inc_event_counter or historic_event, and no script call that could.",
              path, int(line) if line.isdigit() else None)
    if len(gating) > 40:
        c.add("ex.counter_never_set", "warning", f"... and {len(gating) - 40} more counters like these "
              "(twex ex counters lists them).")


def _pools(c) -> None:
    p = c.mod.find("export_descr_buildings.txt", own=True)
    if not p:
        return
    text = read_text(p)
    for f in counters.check_pools(counters.pools(text), c.game.id) + counters.check_capabilities(text, c.game.id):
        c.add(f["code"], f["severity"], f["message"], p, f["line"])


def _scripts(c) -> None:
    if scriptapi.api_file(c.game.id, fallback=False)[0] is None and scriptapi.lua_file(c.game.id) is None:
        return
    mod = c.mod
    n = 0
    for folder in (mod.root / "script", mod.data / "script", mod.data / "scripts"):
        if not folder.is_dir():
            continue
        for p in sorted(folder.rglob("*")):
            if p.suffix.lower() not in (".nut", ".lua") or not p.is_file():
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            res = scriptapi.check_squirrel(text, c.game.id) if p.suffix.lower() == ".nut" \
                else scriptapi.check_lua(text, c.game.id)
            for x in res:
                if n >= 200:
                    return
                c.add(x["code"], x["severity"], x["message"], p, x["line"])
                n += 1
