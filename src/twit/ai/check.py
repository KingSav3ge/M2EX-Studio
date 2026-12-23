"""twit check, rule group "ai": the campaign and battle AI files.

Each rule says what the engine does with the problem, read from its source
(schema.py, bai.py, formations.py): refuses the file, logs an error and
falls back, or quietly ignores it. The quiet ones matter most - nothing in
the game says a decision entry was never reached, a battle setting fell
back to its default, or half the formations failed to load.
"""
from __future__ import annotations

import re
from typing import Dict, Optional

from ..formats import xmlspan
from . import bai, cai, cai_eval, formations, manage, schema


def run(c) -> None:
    mod, game = c.mod, c.game
    o = manage.orders(mod)
    factions = set(o.factions) if o.factions else None
    _personas(c, factions)
    if game.id == "m2ex":
        _cai(c, o, factions)
        fnames = _formations(c, factions)
        _bai(c, fnames)
    else:
        for name in (cai.FILE_M2EX, cai.FILE_RETAIL, bai.FILE):
            p = mod.find(name, own=True)
            if p:
                c.add("ai.rex_unread_file", "note", f"{name} is a Medieval II file; REX doesn't read it. Rome's "
                      "campaign AI follows the personas on the descr_strat faction lines.", p)
        _formations(c, factions)


def _personas(c, factions) -> None:
    strat = c.strat
    if strat is None:
        return
    game = c.game.id
    for f in strat.factions:
        where = c.strat_path
        b, t, x = f.ai_economic, f.ai_military, f.ai_extra
        if b and b not in schema.BUILDING_PERSONAS:
            hint = " ('craftsmen' is how the engine writes it in logs; descr_strat must say 'craftsman')" \
                if b == "craftsmen" else ""
            c.add("ai.persona_building", "warning", f"{f.name}: building persona {b!r} is unknown, so the engine "
                  f"quietly uses balanced{hint}. Known: {', '.join(schema.BUILDING_PERSONAS)}.", where, f.line)
        if t and t not in schema.TROOP_PERSONAS[game]:
            c.add("ai.persona_troops", "error", f"{f.name}: troop persona {t!r} is unknown in this game; the engine "
                  f"reports an error and uses smith. Known: {', '.join(schema.TROOP_PERSONAS[game])}.", where, f.line)
        if x and x not in schema.BETRAYAL_PERSONAS:
            c.add("ai.persona_betrayal", "error", f"{f.name}: betrayal persona {x!r} is unknown; the engine reports "
                  f"an error. Known: {', '.join(schema.BETRAYAL_PERSONAS)}.", where, f.line)


def _cai(c, o: cai_eval.Orders, factions) -> None:
    mod = c.mod
    p = mod.find(cai.FILE_M2EX)
    retail = mod.find(cai.FILE_RETAIL, own=True)
    if retail and (p is None or not mod.is_own(p)):
        c.add("ai.cai_retail_name", "warning", f"The mod has {cai.FILE_RETAIL}, which M2EX ignores: it reads only "
              f"{cai.FILE_M2EX}. Rename or rebuild it (twit ai cai-import-retail) so the mod's campaign AI is used.",
              retail)
    if p is None:
        return
    try:
        db = cai.read(p)
    except xmlspan.XmlError as e:
        c.add("ai.cai_parse", "fatal", f"{cai.FILE_M2EX} isn't well-formed XML ({e}); the engine can't load the "
              "campaign AI.", p, e.line or None)
        return
    if db.label("default") is None:
        c.add("ai.cai_no_default", "error", "There is no faction_ai_label called default. The engine reports an "
              "error, and a faction whose label is missing then has no campaign AI at all.", p)
    seen: Dict[str, int] = {}
    for lb in db.labels:
        if lb.name in seen:
            c.add("ai.cai_duplicate_label", "warning", f"Label {lb.name} again (first on line {seen[lb.name]}): the "
                  "engine adds these decisions to the end of the first one's lists.", p, lb.line)
        seen.setdefault(lb.name, lb.line)
    for tag, line in db.stray:
        near = cai._near(tag, list(schema.GLOBALS) + ["faction_ai_label"])
        c.add("ai.cai_unknown_tag", "warning", f"<{tag}> is not read by the engine" +
              (f" (did you mean {near}?)" if near else "") + "; it does nothing.", p, line)
    for name, g in db.globals.items():
        kind = schema.GLOBALS[name][0]
        if g.el.attr(kind) is None:
            c.add("ai.cai_global_attr", "error", f"{name} must give its value as {kind}=\"...\"; the engine "
                  f"keeps its default {schema.GLOBALS[name][1]}.", p, g.line)
    for lb in db.labels:
        _label(c, p, lb, o, factions)
    use = manage.label_usage(mod, c.game, c.campaign)
    names = set(db.names())
    for lab, facs in use["labels"].items():
        if lab not in names:
            c.add("ai.cai_label_missing", "error", f"descr_strat gives {', '.join(facs[:6])} the ai_label {lab}, "
                  f"which {cai.FILE_M2EX} lacks: the engine reports an error and uses default.", c.strat_path)
    for ref in use["script_labels"]:
        if ref["label"] not in names:
            c.add("ai.cai_script_label", "warning", f"{ref['how']} names the label {ref['label']}, which "
                  f"{cai.FILE_M2EX} lacks (the engine falls back to default).", ref["file"], ref["line"])
    used = set(use["labels"]) | {r["label"] for r in use["script_labels"]}
    unused = [n for n in db.names() if n not in used and n not in ("default", "slave_faction", "papal_faction")]
    if unused and c.strat is not None:
        c.add("ai.cai_label_unused", "note", f"{len(unused)} labels aren't given to any faction or named by a script "
              f"found here: {', '.join(unused[:10])}{'...' if len(unused) > 10 else ''}.", p)


def _label(c, p, lb: cai.Label, o: cai_eval.Orders, factions) -> None:
    for which in lb.missing_lists:
        c.add("ai.cai_missing_list", "warning", f"Label {lb.name} has no <{cai.LIST_TAG[which]}>: "
              + ("it never plans an invasion." if which == "invasion" else "its defence stays defend_normal."),
              p, lb.line)
    for tag in lb.stray:
        c.add("ai.cai_unknown_tag", "warning", f"Label {lb.name}: <{tag}> is not read by the engine.", p, lb.line)
    for d in lb.defend + lb.invasion:
        where = f"{lb.name}, {d.list} decision {d.index + 1}"
        for tag in d.stray:
            near = cai._near(tag, cai.PARTS)
            c.add("ai.cai_unknown_tag", "warning", f"{where}: <{tag}> is not read" +
                  (f" (did you mean {near}?)" if near else "") + "; the entry behaves as if it weren't there.",
                  p, d.line)
        for part in d.repeats:
            c.add("ai.cai_repeated_part", "warning", f"{where}: <{part}> twice; the engine reads the first.", p, d.line)
        for part, store, known in (("min_entry", d.min, schema.FIELDS), ("max_entry", d.max, schema.FIELDS),
                                   ("faction_attitude", d.attitude, schema.ATTITUDE)):
            for k, v in store.items():
                if k not in known:
                    near = cai._near(k, known)
                    c.add("ai.cai_unknown_field", "warning", f"{where}: {part} {k}=\"{v}\" is not a field the engine "
                          f"reads" + (f" (did you mean {near}?)" if near else "") + "; it is ignored.", p, d.line)
                    continue
                kind = known[k][0]
                msg = _bad_value(k, kind, v, o, factions)
                if msg:
                    sev, text = msg
                    c.add("ai.cai_bad_value", sev, f"{where}: {part} {k}=\"{v}\": {text}", p, d.line)
        for k in ("target_faction",):
            if (k in d.min) != (k in d.max):
                side = "min" if k in d.min else "max"
                c.add("ai.cai_faction_range", "warning", f"{where}: target_faction only in {side}_entry. The engine "
                      "compares factions by their order in descr_sm_factions.txt, so this matches every faction "
                      + ("from" if side == "min" else "up to") + f" {d.min.get(k) or d.max.get(k)} in that list. "
                      "Give the same name in both to mean one faction.", p, d.line)
        why = cai_eval.empty(d.as_dict(), o)
        if why:
            c.add("ai.cai_min_above_max", "error", f"{where}: {why}. The engine reports an error and the entry can "
                  "never match.", p, d.line)
    hidden = cai_eval.shadowed(lb.as_dict(), o)
    if hidden:
        bits = [f"{which} {j} (hidden by {i})" for which, j, i in hidden]
        which, j, _i = hidden[0]
        c.add("ai.cai_never_reached", "warning", f"{lb.name}: {len(hidden)} decision{'s' if len(hidden) > 1 else ''} "
              f"can never be reached, because an earlier one covers every situation they cover and stops the list: "
              f"{', '.join(bits[:6])}{'...' if len(bits) > 6 else ''}. twit ai label (or twit ai explain) shows the order.", p,
              lb.decisions(which)[j - 1].line)


def _bad_value(name: str, kind: str, v: str, o: cai_eval.Orders, factions):
    s = v.strip()
    if kind == "bool" and s.lower() not in ("true", "false"):
        return "warning", "the engine reads anything but true as false."
    if kind in ("int", "count"):
        if not re.fullmatch(r"[+-]?\d+", s):
            return "warning", f"not a whole number; the engine reads {schema.atoi(s)}."
        if kind == "count" and s.startswith("-"):
            return "error", "a count can't be negative: the engine reads about four billion."
    if kind == "float" and not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)f?", s):
        return "warning", f"not a number; the engine reads {schema.atof(s)}."
    if kind == "stance" and s not in schema.STANCES:
        return "error", f"unknown stance (the engine reports an error). Stances: {', '.join(schema.STANCES)}."
    if kind == "difficulty" and s.lower() not in schema.DIFFICULTIES:
        extra = " ('normal' is written 'medium')" if s.lower() == "normal" else ""
        return "error", f"unknown difficulty{extra}. Difficulties: {', '.join(schema.DIFFICULTIES)}."
    if kind == "defend" and s.lower() not in schema.DEFENCE:
        return "error", "unknown defence; the engine reports an error and uses defend_normal."
    if kind == "invade" and s.lower() not in schema.INVASION:
        return "error", "unknown invasion type; the engine uses invade_none."
    if kind == "faction" and factions is not None and s not in factions:
        return "error", "no such faction in descr_sm_factions.txt; the engine reports an error."
    if kind == "religion" and o.religions and s not in o.religions:
        return "warning", "no such religion in descr_religions.txt: the engine switches this whole entry off."
    return None


def _formations(c, factions) -> Optional[set]:
    mod = c.mod
    p = mod.find(formations.FILE)
    if p is None:
        return None
    ff = formations.read(p, c.game.id, factions)
    for pr in ff.problems:
        c.add("ai.formation", pr["severity"], pr["message"], p, pr["line"])
    if ff.stopped_at:
        lost = [f.name for f in ff.formations if not f.loaded]
        c.add("ai.formations_lost", "error", f"Because of the problem on line {ff.stopped_at}, "
              f"{len(lost)} formations never load" + (f": {', '.join(lost[:8])}" if lost else "") + ".",
              p, ff.stopped_at)
    return set(ff.names())


def _bai(c, formation_names: Optional[set]) -> None:
    mod = c.mod
    p = mod.find(bai.FILE)
    if p is None:
        return
    try:
        f = bai.read(p)
    except xmlspan.XmlError as e:
        c.add("ai.bai_parse", "error", f"{bai.FILE} isn't well-formed XML ({e}). The engine reports it and every "
              "battle AI setting falls back to its default.", p, e.line or None)
        return
    table = bai.settings_table()
    rep = bai.report(f, table)
    for pr in rep["problems"]:
        c.add("ai.bai_bad_value", "warning", f"{pr['path']}: {pr['problem']}.", p, pr["line"])
    for u in rep["unread"]:
        if u.get("did_you_mean"):
            c.add("ai.bai_unread", "warning", f"{u['path']} is not read by M2EX (did you mean {u['did_you_mean']}?); "
                  "it does nothing.", p, u["line"])
        elif u.get("read_as"):
            c.add("ai.bai_unread", "warning", f"{u['path']} is given one value, but the engine reads "
                  f"{u['read_as']}; this value does nothing.", p, u["line"])
    plain = [u for u in rep["unread"] if not u.get("did_you_mean") and not u.get("read_as")]
    if plain:
        c.add("ai.bai_unread", "note", f"{len(plain)} settings in the file are not read by this engine, so they do "
              f"nothing: {', '.join(u['path'] for u in plain[:6])}{'...' if len(plain) > 6 else ''}.", p,
              plain[0]["line"])
    for r in rep["repeated"]:
        c.add("ai.bai_repeated", "warning", f"{r['path']} again: the engine reads only the first.", p, r["line"])
    if rep["missing_difficulties"]:
        bases = list(rep["missing_difficulties"])
        diffs = sorted({d for v in rep["missing_difficulties"].values() for d in v},
                       key=schema.DIFFICULTIES.index)
        c.add("ai.bai_difficulty_gap", "note", f"{len(bases)} per-difficulty settings have no value for "
              f"{', '.join(diffs)} (M2EX's added levels), so on those the engine's default applies: "
              f"{', '.join(bases[:3])}{'...' if len(bases) > 3 else ''}. twit ai bai-set --fill-difficulties very_hard copies "
              "them from very_hard.", p)
    if rep["after_root"]:
        c.add("ai.bai_after_root", "note", f"<{'>, <'.join(rep['after_root'])}> after </{f.doc.root.tag}> is "
              "ignored by the engine.", p)
    purposes = set(formations.PURPOSES["m2ex"])
    for ref in bai.formation_refs(f, table):
        if ref["kind"] == "formation":
            if not ref["value"] and ref["required"]:
                c.add("ai.bai_formation_missing", "error", f"{ref['path']} isn't set; the engine needs a formation "
                      "name there.", p)
            elif ref["value"] and formation_names is not None and ref["value"] not in formation_names:
                c.add("ai.bai_formation_unknown", "error", f"{ref['path']} names the formation {ref['value']!r}"
                      f"{' (the engine default)' if ref['from'] != 'file' else ''}, which "
                      f"{formations.FILE} doesn't load; the AI finds no formation there.", p, ref["line"])
        elif ref["value"] and ref["value"] not in purposes:
            c.add("ai.bai_purpose_unknown", "error", f"{ref['path']}: {ref['value']!r} isn't a formation purpose "
                  f"({', '.join(sorted(purposes))}).", p, ref["line"])
