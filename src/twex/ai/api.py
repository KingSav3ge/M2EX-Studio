"""The campaign and battle AI functions behind the CLI, the MCP server and the
window (re-exported by twex.actions). Plain arguments in, plain data out;
anything that changes files returns a save plan and writes only with
do_save, through actions.commit.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .. import save
from ..edit import ops as strat_ops
from ..formats.text import TextDoc
from ..mod import Mod, ModError
from . import bai, cai, cai_eval, engine_scan, formations, manage, presets, schema


def _ctx(mod, base_data=None, campaign=None, game=None):
    from ..actions import game_of, open_mod
    m = open_mod(mod, base_data)
    return m, game_of(m, game, campaign)


def _commit(p, do_save, extra=None):
    from ..actions import commit
    return commit(p, do_save, extra)


def _need_m2ex(g, what="This"):
    if g.id != "m2ex":
        raise ValueError(f"{what} is Medieval II only: REX has no campaign AI file (its campaign AI follows the "
                         "descr_strat personas; see twex ai assign) and no battle AI settings file "
                         "(see twex ai formations).")


# -- looking -----------------------------------------------------------------------
def ai_overview(mod, base_data=None, campaign=None, game=None, engine_source=None) -> dict:
    """The AI files the engine reads for this mod, every label with who uses it, the globals, each
    faction's personas, and the labels scripts switch to."""
    m, g = _ctx(mod, base_data, campaign, game)
    out = manage.overview(m, g, campaign, engine_source)
    out["presets"] = {"campaign": list(presets.PRESETS), "battle": list(presets.BAI_PRESETS)}
    return out


def ai_cai_label(mod, label: str, base_data=None, game=None, engine_source=None) -> dict:
    """One label's defend and invasion decisions in plain form, with the ones that can never be reached."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g, "A campaign AI label")
    db, p = manage.load_cai(m, engine_source)
    lb = db.label(label)
    if lb is None:
        raise ValueError(f"no label {label}; there are {', '.join(db.names()[:30])}")
    d = lb.as_dict()
    hidden = cai_eval.shadowed(d, manage.orders(m))
    use = manage.label_usage(m, g)
    return {"file": m.rel(p), "line": lb.line, "label": d, "used_by": use["labels"].get(label, []),
            "never_reached": [{"list": w, "entry": j, "hidden_by": i} for w, j, i in hidden],
            "fields": {k: v[1] for k, v in schema.FIELDS.items()},
            "attitude": {k: v[2] for k, v in schema.ATTITUDE.items()}}


def _label_from(m: Mod, label=None, preset=None, knobs=None, profile=None, engine_source=None) -> dict:
    if profile:
        d = manage.read_profile(profile)
        if d["format"] != manage.CAI_FORMAT:
            raise ValueError(f"{profile} is a battle AI profile")
        return d["label"]
    if preset:
        return presets.build_label(label or f"preset_{preset}", preset, knobs)
    db, _p = manage.load_cai(m, engine_source)
    lb = db.label(label)
    if lb is None:
        raise ValueError(f"no label {label}")
    return lb.as_dict()


def ai_cai_explain(mod, label: Optional[str], situation: dict, base_data=None, game=None, preset=None,
                   knobs=None, profile=None, engine_source=None, asked_to_attack: bool = False) -> dict:
    """What a label decides about one target in one situation, entry by entry, as the engine would."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g, "The campaign AI decision tester")
    lab = _label_from(m, label, preset, knobs, profile, engine_source)
    db, _p = manage.load_cai(m, engine_source, need=False)
    r = cai_eval.evaluate(lab, situation, manage.orders(m), manage.globals_of(db), asked_to_attack=asked_to_attack)
    r["label"] = lab["name"]
    r["situation_fields"] = {k: v[1] for k, v in schema.FIELDS.items()}
    return r


def ai_cai_survey(mod, label: Optional[str] = None, base_data=None, game=None, preset=None, knobs=None,
                  profile=None, fixed=None, engine_source=None) -> dict:
    """How a label behaves across a spread of situations: invasion and defence types per stance."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g, "The campaign AI survey")
    lab = _label_from(m, label, preset, knobs, profile, engine_source)
    db, _p = manage.load_cai(m, engine_source, need=False)
    r = cai_eval.survey(lab, manage.orders(m), manage.globals_of(db), fixed)
    r["label"] = lab["name"]
    return r


def ai_cai_compare(mod, a: dict, b: dict, base_data=None, game=None, fixed=None, engine_source=None,
                   limit: int = 20) -> dict:
    """Where two labels decide differently. a and b are each {label}, {preset, knobs}, {profile} or
    {mod, label} (a label in another mod)."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g, "Comparing campaign AI")

    def get(spec):
        if spec.get("mod"):
            other = Mod(Path(spec["mod"]), Path(spec["base_data"]) if spec.get("base_data") else None)
            return _label_from(other, spec.get("label"), engine_source=engine_source), spec
        return _label_from(m, spec.get("label"), spec.get("preset"), spec.get("knobs"), spec.get("profile"),
                           engine_source), spec
    la, sa = get(a)
    lb, sb = get(b)
    db, _p = manage.load_cai(m, engine_source, need=False)
    gl = manage.globals_of(db)
    r = cai_eval.compare(la, lb, manage.orders(m), gl, gl, fixed, limit)
    r.update({"a": la["name"], "b": lb["name"], "entries": {"a": [len(la["defend"]), len(la["invasion"])],
                                                           "b": [len(lb["defend"]), len(lb["invasion"])]}})
    return r


def ai_cai_presets() -> dict:
    return {"campaign": {n: {"about": p["about"], "settings": p["knobs"],
                             "personas": dict(zip(("building", "troops", "betrayal"), p["personas"]))}
                         for n, p in presets.PRESETS.items()},
            "settings": {n: {"default": d, "about": t} for n, (d, t) in presets.KNOBS.items()},
            "battle": {n: {"about": p["about"], "settings": p["knobs"]} for n, p in presets.BAI_PRESETS.items()},
            "battle_settings": {n: {"default": d, "about": t} for n, (d, t) in presets.BAI_KNOBS.items()},
            "personas": {"building": schema.BUILDING_PERSONAS, "troops": schema.TROOP_PERSONAS,
                         "betrayal": schema.BETRAYAL_PERSONAS, "notes": schema.PERSONA_NOTES},
            "target_rules": {k: v[2] for k, v in cai.TARGET_RULES.items()},
            "note": "Preset numbers are TWEX's own starting points, checked offline with the decision tester only."}


# -- changing the campaign AI file ------------------------------------------------------------
def ai_cai_new(mod, preset: str = "balanced", base_data=None, game=None, do_save: bool = False) -> dict:
    """Start a descr_campaign_ai_db_ex.xml in the mod: the engine's default globals and a default label
    built from a preset. Refuses when the mod already has one."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g)
    if m.find(cai.FILE_M2EX, own=True):
        raise ValueError(f"the mod already has {cai.FILE_M2EX}")
    rel = "data/" + cai.FILE_M2EX
    p = manage.plan_cai_text(m, rel, manage.new_cai_text(preset), f"new campaign AI ({preset})",
                             f"globals at the engine's defaults; label default from the {preset} preset")
    return _commit(p, do_save)


def ai_cai_globals(mod, values: dict, base_data=None, game=None, engine_source=None, do_save=False) -> dict:
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g)
    db, rel, notes = manage._cai_target(m, engine_source)
    text, said = db.src, []
    for k, v in values.items():
        text = cai.set_global(cai.read_text(text), k, v)
        said.append(f"{k} = {v}")
    p = manage.plan_cai_text(m, rel, text, "campaign AI globals: " + "; ".join(said)[:100], "; ".join(said), notes)
    return _commit(p, do_save, {"changes": said})


def ai_cai_edit(mod, label: str, ops: List[dict], base_data=None, game=None, engine_source=None,
                do_save=False) -> dict:
    """Change one label with operations (add, remove, move, set, scale, shift, target, rename); see
    twex ai presets for target rules. Shows how its behaviour moved across the survey."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g)
    db, rel, notes = manage._cai_target(m, engine_source)
    lb = db.label(label)
    if lb is None:
        raise ValueError(f"no label {label}")
    before = lb.as_dict()
    after, said = cai.edit_label(before, ops)
    text = db.src
    if after["name"] != label:
        if db.label(after["name"]):
            raise ValueError(f"there is already a label {after['name']}")
        text = cai.remove_label(db, label) if label != "default" else text
        text = cai.put_label(cai.read_text(text), after)
        notes.append(f"Factions and scripts that use {label} must be switched to {after['name']} "
                     "(twex ai assign); the plan doesn't change descr_strat.")
    else:
        text = cai.put_label(db, after)
    o = manage.orders(m)
    gl = manage.globals_of(db)
    moved = cai_eval.compare(before, after, o, gl, gl, limit=5)
    p = manage.plan_cai_text(m, rel, text, f"campaign AI: {label}: " + "; ".join(said)[:100], "; ".join(said), notes)
    return _commit(p, do_save, {"changes": said, "behaviour_change": {"situations": moved["situations"],
                                                                      "differ": moved["differ"],
                                                                      "changes": moved["changes"]},
                                "never_reached_after": cai_eval.shadowed(after, o)})


def ai_cai_build(mod, name: str, preset: str = "balanced", knobs: Optional[dict] = None,
                 factions: Optional[List[str]] = None, personas: bool = True, replace: bool = False,
                 rules: Optional[List[dict]] = None, base_data=None, campaign=None, game=None,
                 engine_source=None, do_save=False) -> dict:
    """Build a label from a preset (with any setting changed and per-faction rules), put it in the
    mod's file, and optionally give it to factions in descr_strat (with the preset's personas)."""
    m, g = _ctx(mod, base_data, campaign, game)
    _need_m2ex(g)
    lab = presets.build_label(name, preset, knobs, g.id)
    said = [f"label {name} from the {preset} preset" + (f" with {knobs}" if knobs else "")]
    if rules:
        lab, more = cai.edit_label(lab, [{"op": "target", **r} for r in rules])
        said += more
    db, rel, notes = manage._cai_target(m, engine_source)
    if db.label(name) and not replace:
        raise ValueError(f"the mod already has a label {name}; pass replace to rebuild it")
    text = cai.put_label(db, lab)
    plans = [manage.plan_cai_text(m, rel, text, f"campaign AI: {name}", "; ".join(said), notes)]
    if factions:
        pp = presets.personas_for(preset, g.id) if personas else None
        plans.append(_assign_plan(m, g, campaign, factions, name, pp, said))
    p = manage.merge_plans(m, plans, f"campaign AI: {name} ({preset})")
    survey = cai_eval.survey(lab, manage.orders(m), manage.globals_of(db))
    return _commit(p, do_save, {"changes": said, "label": lab, "survey": survey["by_stance"]})


def _assign_plan(m, g, campaign, factions, label, personas, said):
    camp = campaign or m.default_campaign()
    use = manage.label_usage(m, g, camp)
    ops, more = manage.persona_ops(factions, label, personas, g.id, use["personas"])
    said += more
    plan, _done = strat_ops.plan_ops(m, g, camp, ops, adopt=True)
    return plan


def ai_assign(mod, factions: List[str], label: Optional[str] = None, personas: Optional[dict] = None,
              preset: Optional[str] = None, base_data=None, campaign=None, game=None, engine_source=None,
              do_save=False) -> dict:
    """Give factions a campaign AI label (M2EX) and/or personas (both games) in descr_strat.txt.
    personas: {building, troops, betrayal}; or preset: take a preset's personas."""
    m, g = _ctx(mod, base_data, campaign, game)
    if label and g.id == "m2ex":
        db, _p = manage.load_cai(m, engine_source, need=False)
        if db is not None and db.label(label) is None:
            raise ValueError(f"no label {label} in {cai.FILE_M2EX}; build or import it first")
    if preset:
        personas = {**presets.personas_for(preset, g.id), **(personas or {})}
        if g.id == "rex" and personas["troops"] not in schema.TROOP_PERSONAS["rex"]:
            personas["troops"] = "caesar"
    if not label and not personas:
        raise ValueError("give a label, personas or a preset")
    said: List[str] = []
    p = _assign_plan(m, g, campaign, factions, label, personas, said)
    return _commit(p, do_save, {"changes": said})


def ai_cai_copy(mod, label: str, new_name: str, base_data=None, game=None, engine_source=None, do_save=False):
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g)
    db, rel, notes = manage._cai_target(m, engine_source)
    lb = db.label(label)
    if lb is None:
        raise ValueError(f"no label {label}")
    if db.label(new_name):
        raise ValueError(f"there is already a label {new_name}")
    lab = lb.as_dict()
    lab["name"] = new_name
    text = cai.put_label(db, lab, after=label)
    p = manage.plan_cai_text(m, rel, text, f"campaign AI: {new_name} copied from {label}",
                             f"label {new_name}, a copy of {label}", notes)
    return _commit(p, do_save)


def ai_cai_remove(mod, label: str, base_data=None, game=None, engine_source=None, do_save=False):
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g)
    db, rel, notes = manage._cai_target(m, engine_source)
    use = manage.label_usage(m, g)
    users = use["labels"].get(label, []) + [r["file"] for r in use["script_labels"] if r["label"] == label]
    if users:
        notes.append(f"Still named by: {', '.join(users[:8])}. Those fall back to default.")
    p = manage.plan_cai_text(m, rel, cai.remove_label(db, label), f"campaign AI: removed {label}",
                             f"label {label} removed", notes)
    return _commit(p, do_save)


def ai_cai_import_retail(mod, base_data=None, game=None, do_save=False) -> dict:
    """Put the mod's descr_campaign_ai_db.xml (which M2EX ignores) under the name M2EX reads."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g)
    src = m.find(cai.FILE_RETAIL, own=True)
    if src is None:
        raise ValueError(f"the mod has no {cai.FILE_RETAIL} of its own")
    if m.find(cai.FILE_M2EX, own=True):
        raise ValueError(f"the mod already has {cai.FILE_M2EX}; compare them with twex ai cai-compare first")
    text = src.read_bytes().decode("latin-1")
    rel = m.rel(src).rsplit("/", 1)[0] + "/" + cai.FILE_M2EX
    p = manage.plan_cai_text(m, rel, text, "campaign AI under the name M2EX reads",
                             f"the mod's {cai.FILE_RETAIL}, unchanged")
    p.notes.append("The engine's authors note that campaign AI files written for the retail game tend to make "
                   "factions passive under M2EX's reworked campaign AI. Compare it with the engine's own file "
                   "(twex ai cai-compare) and check how it plays.")
    return _commit(p, do_save)


# -- profiles: export, import, share ------------------------------------------------------------
def ai_profile_export(mod, label: str, out, notes: str = "", personas_of: Optional[str] = None,
                      personas: Optional[dict] = None, with_globals: bool = False, base_data=None,
                      campaign=None, game=None, engine_source=None, do_save=False) -> dict:
    """Write one label as a CAI profile file (twex.cai-profile/1), with the personas of a faction that
    uses it (personas_of) or given ones, to keep in a library or bring to another mod."""
    m, g = _ctx(mod, base_data, campaign, game)
    _need_m2ex(g)
    lab = _label_from(m, label, engine_source=engine_source)
    db, _p = manage.load_cai(m, engine_source)
    pers = dict(personas or {})
    if personas_of:
        cur = manage.label_usage(m, g, campaign)["personas"].get(personas_of)
        if cur is None:
            raise ValueError(f"no faction {personas_of} in the campaign")
        pers = {k: cur[k] for k in ("building", "troops", "betrayal") if cur.get(k)}
    prof = manage.cai_profile(lab, pers, notes, {"mod": m.root.name, "label": label}, g.id,
                              {k: db.global_value(k) for k in schema.GLOBALS} if with_globals else None)
    out = Path(out)
    p = save.plan_files(out.parent, {out.name: (json.dumps(prof, indent=1) + "\n").encode("utf-8")},
                        f"CAI profile {label}", {out.name: f"label {label} from {m.root.name}"})
    return _commit(p, do_save, {"profile": str(out), "factions_named": prof["factions_named"]})


def ai_profile_import(mod, profile, as_name: Optional[str] = None, remap: Optional[dict] = None,
                      drop_unknown: bool = False, assign: Optional[List[str]] = None, personas: bool = True,
                      apply_globals: bool = False, replace: bool = False, base_data=None, campaign=None, game=None,
                      engine_source=None, do_save=False) -> dict:
    """Bring a CAI profile into the mod as a label (renamed with as_name), mapping faction names it
    mentions (remap {old: new}); drop_unknown leaves out decisions about factions this mod lacks.
    assign gives it to factions, with the profile's personas unless personas is false."""
    m, g = _ctx(mod, base_data, campaign, game)
    _need_m2ex(g)
    prof = manage.read_profile(profile)
    if prof["format"] != manage.CAI_FORMAT:
        raise ValueError("that is a battle AI profile; use twex ai bai-profile-apply")
    o = manage.orders(m)
    lab, said = manage.remap_factions(prof["label"], remap or {}, set(o.factions) or None, drop_unknown)
    if as_name:
        lab["name"] = as_name
    missing = sorted({v for d in lab["defend"] + lab["invasion"] for part in ("min", "max")
                      for k, v in d.get(part, {}).items() if k == "target_faction"} - set(o.factions)) \
        if o.factions else []
    if missing:
        raise ValueError(f"the profile names factions this mod lacks: {', '.join(missing)}. Map them with remap "
                         "{old: new}, or pass drop_unknown to leave those decisions out.")
    cai._check_label_dict(lab)
    db, rel, notes = manage._cai_target(m, engine_source)
    if db.label(lab["name"]) and not replace:
        raise ValueError(f"the mod already has a label {lab['name']}; pass as_name or replace")
    text = cai.put_label(db, lab)
    if apply_globals and prof.get("globals"):
        for k, v in prof["globals"].items():
            text = cai.set_global(cai.read_text(text), k, v)
        said.append("globals from the profile")
    said.insert(0, f"label {lab['name']} from {Path(profile).name}")
    plans = [manage.plan_cai_text(m, rel, text, f"campaign AI: {lab['name']} imported", "; ".join(said), notes)]
    if assign:
        plans.append(_assign_plan(m, g, campaign, assign, lab["name"],
                                  prof.get("personas") if personas and prof.get("personas") else None, said))
    p = manage.merge_plans(m, plans, f"campaign AI: {lab['name']} imported")
    return _commit(p, do_save, {"changes": said})


# -- battle AI -------------------------------------------------------------------------------
def _bai_file(m: Mod):
    p = m.find(bai.FILE)
    if p is None:
        raise ModError(f"no {bai.FILE} in the mod or its base data; pass base_data")
    rel = m.rel(p) if m.is_own(p) else "data/" + bai.FILE
    notes = [] if m.is_own(p) else [f"The mod had no {bai.FILE} of its own: the plan puts an edited copy in it."]
    return bai.read(p), p, rel, notes


def ai_bai_settings(engine_source=None, match: str = "", limit: int = 300) -> dict:
    """Every config_ai_battle.xml setting the engine reads, its type and default."""
    t = bai.settings_table(engine_source)
    rows = [{"path": k, **v} for k, v in t.items() if match.lower() in k.lower()]
    return {"engine": engine_scan.ENGINE_COMMIT if not engine_source else str(engine_source),
            "settings": rows[:limit], "count": len(rows)}


def ai_bai_show(mod, base_data=None, game=None, changed_only: bool = False, match: str = "",
                engine_source=None) -> dict:
    """The value the engine ends up with for every battle AI setting, and where it comes from."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g, "config_ai_battle.xml")
    f, p, _rel, _n = _bai_file(m)
    t = bai.settings_table(engine_source)
    r = bai.report(f, t)
    rows = r["settings"]
    if changed_only:
        rows = [x for x in rows if x["from"] == "file" and x["value"] != t[x["path"]]["default"]]
    if match:
        rows = [x for x in rows if match.lower() in x["path"].lower()]
    r["settings"] = rows
    r["file"] = m.rel(p)
    r["formations_used"] = bai.formation_refs(f, t)
    return r


def ai_bai_set(mod, values: Optional[dict] = None, preset: Optional[str] = None, knobs: Optional[dict] = None,
               fill_difficulties: Optional[str] = None, allow_unread: bool = False, base_data=None, game=None,
               engine_source=None, do_save=False) -> dict:
    """Set battle AI settings by path (None: back to the engine default), or a preset's values (with
    knob changes), or fill the difficulty levels a file lacks from one it has (e.g. very_hard)."""
    m, g = _ctx(mod, base_data, None, game)
    _need_m2ex(g, "config_ai_battle.xml")
    f, _p, rel, notes = _bai_file(m)
    t = bai.settings_table(engine_source)
    vals: Dict[str, object] = {}
    if preset:
        vals.update(presets.bai_values(preset, t, **(knobs or {})))
        if preset == "engine_defaults":
            vals = {k: None for k in vals if f.element(k) is not None}
    if fill_difficulties:
        vals.update(bai.fill_difficulties(f, t, fill_difficulties))
    vals.update(values or {})
    if not vals:
        raise ValueError("nothing to set: give values, a preset or fill_difficulties")
    text, said = bai.set_values(f, vals, t, allow_unread)
    bai.read_text(text)
    p = save.plan_files(m.root, {rel: text.encode("latin-1", errors="replace")},
                        f"battle AI: {len(said)} settings" + (f" ({preset})" if preset else ""), {rel: "; ".join(said[:8])})
    p.notes.extend(notes)
    return _commit(p, do_save, {"changes": said})


def ai_bai_profile_export(mod, out, notes: str = "", changed_only: bool = True, with_formations: bool = False,
                          base_data=None, game=None, engine_source=None, do_save=False) -> dict:
    """Write the mod's battle AI settings (by default only those that differ from the engine's
    defaults) as a BAI profile, optionally with its formations."""
    m, g = _ctx(mod, base_data, None, game)
    f, _p, _rel, _n = _bai_file(m) if g.id == "m2ex" else (None, None, None, None)
    t = bai.settings_table(engine_source)
    vals = {}
    if f is not None:
        for row in bai.report(f, t)["settings"]:
            if row["from"] == "file" and (not changed_only or row["value"] != t[row["path"]]["default"]):
                vals[row["path"]] = row["value"]
    blocks = []
    if with_formations:
        fp = m.find(formations.FILE)
        if fp:
            doc = TextDoc.read(fp)
            ff = formations.parse(doc, g.id)
            blocks = [{"name": x.name, "factions": x.supported_factions, "text": manage.formation_text(doc, x)}
                      for x in ff.formations if x.loaded]
    prof = manage.bai_profile(vals, notes, {"mod": m.root.name, "game": g.id}, blocks)
    out = Path(out)
    p = save.plan_files(out.parent, {out.name: (json.dumps(prof, indent=1) + "\n").encode("utf-8")},
                        "BAI profile", {out.name: f"{len(vals)} settings, {len(blocks)} formations"})
    return _commit(p, do_save, {"profile": str(out), "settings": len(vals), "formations": len(blocks)})


def ai_bai_profile_apply(mod, profile, formations_too: bool = True, base_data=None, game=None,
                         engine_source=None, do_save=False) -> dict:
    """Apply a BAI profile: its settings, and the formations it carries (added, or put in place of
    formations with the same name)."""
    m, g = _ctx(mod, base_data, None, game)
    prof = manage.read_profile(profile)
    if prof["format"] != manage.BAI_FORMAT:
        raise ValueError("that is a campaign AI profile; use twex ai profile-import")
    plans, said = [], []
    if prof.get("settings") and g.id == "m2ex":
        f, _p, rel, notes = _bai_file(m)
        t = bai.settings_table(engine_source)
        text, s1 = bai.set_values(f, prof["settings"], t, allow_unread=False)
        p = save.plan_files(m.root, {rel: text.encode("latin-1", errors="replace")}, "battle AI profile",
                            {rel: f"{len(s1)} settings"})
        p.notes.extend(notes)
        plans.append(p)
        said += s1
    if formations_too and prof.get("formations"):
        fp = m.find(formations.FILE)
        if fp is None:
            raise ModError(f"no {formations.FILE} to add formations to")
        doc = TextDoc.read(fp)
        for blk in prof["formations"]:
            ff = formations.parse(doc, g.id)
            old = ff.get(blk["name"])
            new_lines = blk["text"].splitlines()
            if old and old.end_line:
                doc.replace_span(old.line - 1, old.end_line, new_lines)
                said.append(f"formation {blk['name']} replaced")
            else:
                doc.append([""] + new_lines)
                said.append(f"formation {blk['name']} added")
        after = formations.parse(doc, g.id)
        if after.stopped_at:
            raise ValueError("with these formations the engine would stop reading the file: "
                             + after.problems[-1]["message"])
        rel = m.rel(fp) if m.is_own(fp) else "data/" + formations.FILE
        plans.append(save.plan_files(m.root, {rel: doc.encode()}, "formations from a profile",
                                     {rel: "; ".join(x for x in said if x.startswith("formation"))[:200]}))
    if not plans:
        raise ValueError("the profile has nothing this game can use")
    return _commit(manage.merge_plans(m, plans, f"battle AI profile {Path(profile).name}"), do_save,
                   {"changes": said})


def ai_formations(mod, base_data=None, game=None, faction: Optional[str] = None) -> dict:
    """The battle AI's formations: purposes, priority, which factions may use them, and what keeps
    any from loading. faction: only those that faction can use."""
    m, g = _ctx(mod, base_data, None, game)
    p = m.find(formations.FILE)
    if p is None:
        raise ModError(f"no {formations.FILE} in the mod or its base data; pass base_data")
    o = manage.orders(m)
    ff = formations.read(p, g.id, set(o.factions) or None)
    rows = [x.summary() for x in ff.formations]
    if faction:
        rows = [r for r in rows if r["factions"] == "all" or faction in r["factions"]]
    return {"file": m.rel(p), "formations": rows, "problems": ff.problems, "stopped_at": ff.stopped_at,
            "purposes": formations.PURPOSES[g.id]}


def ai_formations_edit(mod, ops: List[dict], base_data=None, game=None, do_save=False) -> dict:
    """Change formations: {op: factions, formation, factions: [..] or null}, {op: priority, formation, value},
    {op: purposes, formation, purposes: [..]}, {op: copy, formation, name}, {op: remove, formation}."""
    m, g = _ctx(mod, base_data, None, game)
    p = m.find(formations.FILE)
    if p is None:
        raise ModError(f"no {formations.FILE} in the mod or its base data; pass base_data")
    o = manage.orders(m)
    data, said = formations.edit(p, ops, g.id, set(o.factions) or None)
    rel = m.rel(p) if m.is_own(p) else "data/" + formations.FILE
    plan = save.plan_files(m.root, {rel: data}, "formations: " + "; ".join(said)[:100], {rel: "; ".join(said)})
    if not m.is_own(p):
        plan.notes.append(f"The mod had no {formations.FILE} of its own: the plan puts an edited copy in it.")
    return _commit(plan, do_save, {"changes": said})


def ai_descr_ex(mod, base_data=None, game=None) -> dict:
    """The descr_ex.txt settings that change the AI, with the values the mod sets and the defaults."""
    m, g = _ctx(mod, base_data, None, game)
    p = m.find("descr_ex.txt")
    found = {}
    if p:
        from ..formats.text import read_text
        for line in read_text(p).splitlines():
            w = line.split(";")[0].split()
            if len(w) >= 2 and w[0] in schema.DESCR_EX_AI:
                found[w[0]] = w[1]
    return {"file": m.rel(p) if p else None,
            "settings": [{"key": k, "type": v[0], "default": v[1], "about": v[2], "games": list(v[3]),
                          "mod_sets": found.get(k)} for k, v in schema.DESCR_EX_AI.items() if g.id in v[3]],
            "note": "These live in descr_ex.txt as 'key value' lines; edit them there. Defaults are the engine's."}
