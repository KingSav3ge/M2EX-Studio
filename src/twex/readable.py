"""Readable text for twex results: what --text prints and what the window shows.

Every function takes the plain data an action returns and gives back text a
person can read. render() picks the right one from the data's shape, so a
caller that doesn't know which command produced a result can still show it.
"""
from __future__ import annotations

import textwrap

from .studio.edit import linediff

def _text_diff(d: dict) -> str:
    lines = [f"{d['runs']} campaigns of {d['turns']} turns each way; {d['factions_moved']} of "
             f"{d['factions_compared']} factions moved", "",
             f"  {'faction':<24}{'regions':>18}{'survives':>18}{'leads':>16}"]
    for f in d["factions"][:40]:
        if "only_in" in f:
            lines.append(f"  {f['faction']:<24}only in the {f['only_in']} campaign")
            continue
        def cell(k, pct=False):
            v = f[k]
            if pct:
                return f"{v['before']:.0%} -> {v['after']:.0%}"
            return f"{v['before']:.1f} -> {v['after']:.1f}"
        lines.append(f"  {f['faction']:<24}{cell('regions_mean'):>18}{cell('survival_rate', True):>18}"
                     f"{cell('lead_rate', True):>16}")
    return "\n".join(lines + ["", d["reading"], d["fidelity"]])


def _text_about(d: dict) -> str:
    lines = [f"{d['project']} {d['version']}"] + ([""] + textwrap.wrap(d["summary"], 92) if d.get("summary") else []) + ["", "Built from:"]
    lines += [f"  {c['work']} by {c['by']}\n    {c['url']}" for c in d["credits"]]
    lines += ["", "With thanks also to:"] + [f"  {c['work']} by {c['by']}" for c in d["also_builds_on"]]
    return "\n".join(lines + ["", d["note"]])


def _text_campaign(d: dict) -> str:
    lines = [f"{d['name'] or d['campaign']} ({d['game'] or 'game unknown'}), from {d['start'][0]} {d['start'][1]}",
             f"{d['counts']['factions']} factions, {d['counts']['settlements']} settlements", ""]
    for f in d["factions"]:
        lines.append(f"  {f['faction']:<22} {len(f['settlements']):>3} settlements {f['units']:>4} units "
                     f"{f['denari']:>7} denari")
    if d["problems"]:
        lines += ["", "Problems:"] + ["  " + p for p in d["problems"]]
    return "\n".join(lines)


def _parts_line(d: dict) -> list:
    parts = d.get("parts") or {}
    on = [k for k, v in parts.items() if v.startswith("on")]
    off = [f"{k} ({v[5:] if v.startswith('off: ') else 'switched off'})" for k, v in parts.items()
           if not v.startswith("on")]
    out = []
    if on:
        out.append("Modelled: " + ", ".join(on))
    if off:
        out.append("Not modelled in this run: " + "; ".join(off))
    return out


def _text_run(d: dict) -> str:
    e = d["end_date"]
    lines = [f"{d['campaign']} ({d['game']}), seed {d['seed']}: {d['turns_run']} turns to {e['season']} {e['year']}, "
             f"stopped at {d['stopped']}", "",
             f"  {'faction':<22} {'regions':>8} {'start':>6} {'soldiers':>9} {'money':>9} {'family':>7} "
             f"{'agents':>7} {'ships':>6}  out on turn"]
    for r in d["ranking"]:
        out = r["eliminated_turn"] or ""
        if out and r.get("gone"):
            out = f"{out} ({r['gone']})"
        lines.append(f"  {r['faction']:<22} {r['regions']:>8} {r['start_regions']:>6} {r['soldiers']:>9} "
                     f"{r['money']:>9} {r.get('family', 0):>7} {r.get('agents', 0):>7} {r.get('ships', 0):>6}  {out}")
    lines += ["", "Events: " + ", ".join(f"{v} {k}" for k, v in sorted(d["event_counts"].items()))]
    lines += [""] + _parts_line(d) if d.get("parts") else []
    lines += ["", "This is a model, not the game:"] + ["  - " + s for s in d["assumptions"]]
    return "\n".join(lines)


def _text_batch(d: dict) -> str:
    lines = [f"{d['campaign']} ({d['game']}): {d['runs']} campaigns of up to {d['turns_asked']} turns", "",
             f"  {'faction':<22} {'start':>6} {'regions':>8} {'min':>4} {'max':>4} {'survives':>9} {'leads':>6}"
             f" {'family':>7} {'excomm.':>8} {'emerged':>8}"]
    for r in d["factions"]:
        fam = r.get("family_mean")
        lines.append(f"  {r['faction']:<22} {r['start_regions']:>6} {r['regions_mean']:>8} {r['regions_min']:>4} "
                     f"{r['regions_max']:>4} {r['survival_rate']:>9.0%} {r['lead_rate']:>6.0%}"
                     f" {fam if fam is not None else '':>7} {r.get('excommunicated_rate', 0):>8.0%}"
                     f" {r.get('emerged_rate', 0):>8.0%}")
    if d.get("events_per_run"):
        lines += ["", "Events per campaign: " + ", ".join(f"{v} {k}" for k, v in d["events_per_run"].items())]
    lines += [""] + _parts_line(d) if d.get("parts") else []
    lines += ["", "This is a model, not the game:"] + ["  - " + s for s in d["assumptions"]]
    return "\n".join(lines)


def _finding_line(f: dict) -> str:
    where = f"  [{f['file']}{':' + str(f['line']) if f.get('line') else ''}]" if f.get("file") else ""
    old = "  (baseline has it too)" if f.get("in_baseline") else ""
    return f"  {f['severity']:<7} {f['code']}: {f['message']}{where}" + (f"  (fix: {f['fix']})" if f.get("fix") else "") + old


def _text_check(d: dict) -> str:
    c = d["counts"]
    lines = [f"{d['mod']} ({d['game']}, campaign {d['campaign'] or 'none'})",
             f"{c['fatal']} fatal, {c['error']} errors, {c['warning']} warnings, {c['note']} notes; "
             f"read: {', '.join(d['files_read']) or 'nothing'}", ""]
    bl = d.get("baseline")
    if bl:
        n = bl["new"]
        lines[-1:] = [f"Against the baseline {bl['folder']}: {n['fatal']} fatal, {n['error']} errors, "
                      f"{n['warning']} warnings, {n['note']} notes are new; {bl['gone_count']} of its findings are gone.",
                      ""]
    lines += [_finding_line(f) for f in d["findings"]]
    if d.get("shown", 0) < sum(c.values()):
        lines.append(f"  ... {sum(c.values()) - d['shown']} more (raise --limit)")
    for code, info in d["fixes"].items():
        lines.append(f"\nFix available: twex fix MOD {code}   ({info['does']}; {info['findings']} finding(s))")
    lines += ["", *("Note: " + n for n in d["notes"])] if d["notes"] else []
    lines += ["Rules that failed to run: " + "; ".join(d["rules_failed"])] if d["rules_failed"] else []
    return "\n".join(lines)


def _text_plan(d: dict) -> str:
    p = d.get("plan")
    lines = []
    if "done" in d:
        lines += ["Would do:" if not d.get("saved") else "Done:"] + ["  " + x for x in d["done"]] + [""]
    if "fixes" in d:
        lines += [f"  {code}: {what}" for code, what in d["fixes"].items()] + [""]
    if p:
        lines.append(f"{p['folder']}: {p['summary']}")
        for c in p["changes"]:
            lines.append(f"  {c['action']:<7} {c['file']}  ({c['bytes']:,} bytes){'  - ' + c['why'] if c['why'] else ''}")
            lines += linediff.text(c.get("lines") or {})
        lines += ["  note: " + n for n in p["notes"]]
    if d.get("changed"):                                                    # an edited save: every value that differs
        lines += ["", f"What differs from the old save ({d['changed']}):"]
        lines += [f"  {x['of'] or x['record']}: {x['field']}  {x['before'] if x['before'] is not None else '(not there)'} -> "
                  f"{x['after'] if x['after'] is not None else '(gone)'}" for x in d["changes"][:60]]
        lines += [f"  and {d['changed'] - 60} more"] if d["changed"] > 60 else []
    if d.get("saved") and "undo" not in d:
        lines += ["", "Saved. " + d.get("note", "")]
    elif d.get("saved"):
        lines += ["", f"Saved as history entry {d['history_entry']}. To take it back: {d['undo']}"]
    elif d.get("note"):
        lines += ["", d["note"]]
    for k in ("launch", "written"):
        if d.get(k):
            lines.append(f"{k}: {d[k]}")
    return "\n".join(lines)


def _text_triage(d: dict) -> str:
    lines = [f"{d['mod']} ({d['game']})", f"Start it with: {d['launch']}", "", "Do first:"]
    lines += ["  " + t for t in d["do_first"]] + ["", "Checks:", _text_check(d["check"])]
    if d.get("log"):
        lines += ["", "The game's log:", _text_log(d["log"])]
    diag = d.get("diagnosis") or {}
    if diag.get("last_error"):
        e = diag["last_error"]
        lines += ["", f"Last error before the end of the log (line {e['log_line']}): {e['message'][:200]}"]
    if diag.get("suspects"):
        lines += ["", "Likeliest causes:"]
        for i, s in enumerate(diag["suspects"], 1):
            lines.append(f"  {i}. {s['title']} ({', '.join(s['files'][:3])})")
            lines += [f"       because {w}" for w in s["evidence"]]
            lines.append(f"       test: {s['test']}")
    return "\n".join(lines)


def _text_log(d: dict) -> str:
    lines = [f"{d.get('log')}: " + (", ".join(f"{n} {k}" for k, n in d.get("counts", {}).items()) or
                                    d.get("note", "no problems at this level"))]
    for p in d.get("problems", []):
        where = f"  [{p['file']}{':' + str(p['line']) if p.get('line') else ''}]" if p.get("file") else ""
        lines.append(f"  {p['level']:<7} x{p['count']:<4} {p['message'][:150]}{where}")
        if p.get("hint"):
            lines.append(f"            -> {p['hint']}")
    if d.get("crash"):
        lines += ["", "Crash: " + d["crash"]["file"]] + ["  " + s for s in d["crash"]["summary"]]
    return "\n".join(lines)


def _text_history(d: dict) -> str:
    return "\n".join([d["folder"]] + [f"  {e['id']}  {e['time']}  {e['label']}  ({len(e['files'])} file(s))"
                                      for e in d["entries"]] or ["  no saves yet"])


def _text_items(d: dict) -> str:
    lines = [f"{d.get('matched', len(d.get('items', [])))} match(es)" + (f" of {d['total']}" if "total" in d else "")]
    for i in d.get("items", []):
        name = i.get("signature") or (f"{i['owner']}.{i['name']}" if "owner" in i else i["name"])
        extra = " ".join(x for x in (i.get("type", ""), f"({i['access']})" if i.get("access") else "",
                                     "[M2EX only]" if i.get("m2ex_only") else "",
                                     f"[{i['category']}]" if i.get("category") else "") if x)
        lines.append(f"  {name}  {extra}\n      {(i.get('doc') or i.get('description') or '')[:200]}")
    return "\n".join(lines)


def _text_generic(d, indent: int = 0) -> str:
    pad = "  " * indent
    if isinstance(d, dict):
        out = []
        for k, v in d.items():
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{k}:")
                out.append(_text_generic(v, indent + 1))
            else:
                out.append(f"{pad}{k}: {v if v not in (None, [], {}) else '-'}")
        return "\n".join(out)
    if isinstance(d, list):
        if d and all(isinstance(x, dict) for x in d):        # a list of records: one block each, a gap between
            return "\n\n".join(_text_generic(x, indent) for x in d)
        return "\n".join(_text_generic(x, indent) if isinstance(x, (dict, list)) else f"{pad}- {x}" for x in d)
    return f"{pad}{d}"




def _text_stats(d: dict) -> str:
    o = d["outcomes"]
    span = f"in the last {d['days']} days" if d["days"] else "in all that is kept"
    lines = [f"TWEX's runs {span}" + (f" on {d['mod']}" if d["mod"] else ""),
             f"{d['runs']} runs: {o['ok']} ok, {o['problems']} found problems, {o['refused']} refused, "
             f"{o['crashed']} crashed"]
    if d["tools"]:
        lines += ["", f"  {'tool':<28}{'runs':>6}{'ok':>6}{'problems':>10}{'refused':>9}{'crashed':>9}{'seconds':>9}"]
        lines += [f"  {t['tool']:<28}{t['runs']:>6}{t['ok']:>6}{t['problems']:>10}{t['refused']:>9}"
                  f"{t['crashed']:>9}{t['average_seconds']:>9.1f}" for t in d["tools"][:40]]
    if d["failures"]:
        lines += ["", "Last failures:"]
        lines += [f"  {_utc(f['time'])}  {f['outcome']:<8} {f['tool']}: {f.get('error', '')}" for f in d["failures"]]
    for m in d["mods"]:
        ch, op = m["since_the_check_before"], m["open"]
        lines += ["", f"Issues in {m['mod']} (full checks: {m['checks']}, last {_utc(m['checked'])})",
                  f"  open: {op['fatal']} fatal, {op['error']} errors, {op['warning']} warnings, {op['note']} notes",
                  "  this was the first check, so there is nothing to compare with yet" if ch["first_check"] else
                  f"  since the check before: {ch['new']} new, {ch['back']} back, {ch['solved']} solved"
                  + (f", {ch['cleared_by_twex']} gone because TWEX changed" if ch["cleared_by_twex"] else ""),
                  f"  solved in all: {m['solved_in_all']}"]
        for title, items in (("Worst open:", m["worst_open"]), ("Last solved:", m["last_solved"])):
            if items:
                lines += [f"  {title}"] + [f"    {i['severity']:<8}{i['code']}: {i['message']}" for i in items]
    if d["notes"]:
        lines += [""] + d["notes"]
    return "\n".join(lines + ["", f"The log is in {d['log_folder']}. It stays on this computer."])


def _utc(stamp: str) -> str:
    return stamp[:16].replace("T", " ") + " UTC"


def _text_archive(d: dict) -> str:
    lines = [f"{d['archive']} ({d['kind']}): {d['files']} files, {d['bytes']:,} bytes; {d['matched']} match",
             "Stored as: " + ", ".join(f"{n} {k}" for k, n in d.get("stored_as", {}).items()), ""]
    lines += [f"  {i['bytes']:>12,}  {i['name']}" for i in d["items"]]
    if len(d["items"]) < d["matched"]:
        lines.append(f"  ... {d['matched'] - len(d['items'])} more (raise the limit)")
    return "\n".join(lines)


def _text_extract(d: dict) -> str:
    lines = [("Unpacked" if d.get("saved") else "Would unpack") +
             f" {d.get('written', d['files'])} file(s), {d['bytes']:,} bytes, into {d['dest']}",
             f"Already there and kept: {d['skipped_existing']}", ""]
    lines += [f"  {a['archive']} ({a['kind']}): {a['taken']} of {a['matched']} matching" for a in d["archives"]]
    if d.get("failed"):
        lines += ["", "Failed:"] + ["  " + f for f in d["failed"]]
    if d.get("note"):
        lines += ["", d["note"]]
    return "\n".join(lines)


def _short_value(v) -> str:
    if isinstance(v, list):
        v = ", ".join(str(x) for x in v) or "none"
    v = "none" if v in (None, "") else str(v)
    return v if len(v) <= 80 else v[:77] + "..."


def _text_mod_diff(d: dict) -> str:
    lines = [f"{d['old']}  ->  {d['new']}" + (f"  (campaign {d['campaign']})" if d.get("campaign") else ""), ""]
    lines += d["summary"]
    f = d.get("files") or {}
    for key, mark in (("added", "+"), ("removed", "-"), ("changed", "~")):
        if f.get(key):
            lines += ["", f"Files {key}:"] + [f"  {mark} {x}" for x in f[key]]
            more = f["counts"][key] - len(f[key])
            lines += [f"  ... {more} more"] if more > 0 else []
    for kind in ("units", "regions", "settlements", "factions", "characters"):
        part = d.get(kind)
        if not part or not any(part["counts"][k] for k in ("added", "removed", "changed")):
            continue
        lines += ["", kind.capitalize() + ":"]
        lines += [f"  + {x}" for x in part["added"]] + [f"  - {x}" for x in part["removed"]]
        for c in part["changed"]:
            lines.append(f"  ~ {c['name']}: " + "; ".join(
                f"{k}: {_short_value(v['was'])} -> {_short_value(v['now'])}" for k, v in c["fields"].items()))
        shown = len(part["added"]) + len(part["removed"]) + len(part["changed"])
        total = part["counts"]["added"] + part["counts"]["removed"] + part["counts"]["changed"]
        lines += [f"  ... {total - shown} more (raise --limit)"] if total > shown else []
    lines += ["", "Could not compare: " + "; ".join(d["problems"])] if d.get("problems") else []
    return "\n".join(lines)


def render(data) -> str:
    """Readable text for any twex result, picked from the data's shape."""
    if isinstance(data, str):
        return data
    if not isinstance(data, dict):
        return _text_generic(data)
    kind = data.get("kind")
    try:
        if kind == "campaign_simulation":
            return _text_run(data)
        if kind == "campaign_simulation_batch":
            return _text_batch(data)
        if kind == "campaign_simulation_diff":
            return _text_diff(data)
        if kind == "run_stats":
            return _text_stats(data)
        if kind == "mod_diff":
            return _text_mod_diff(data)
        if "do_first" in data and "check" in data:
            return _text_triage(data)
        if "findings" in data and "counts" in data and "fixes" in data:
            return _text_check(data)
        if "plan" in data or ("done" in data and "saved" in data):
            return _text_plan(data)
        if "dest" in data and "archives" in data and "skipped_existing" in data:
            return _text_extract(data)
        if "archive" in data and "items" in data and "stored_as" in data:
            return _text_archive(data)
        if "credits" in data and "project" in data:
            return _text_about(data)
        if "problems" in data and "log" in data and "crash" in data:
            return _text_log(data)
        if "entries" in data and "folder" in data:
            return _text_history(data)
        if "factions" in data and "start" in data and "counts" in data:
            return _text_campaign(data)
        if "items" in data and isinstance(data["items"], list) and all(
                isinstance(i, dict) and "name" in i for i in data["items"]):
            return _text_items(data)
    except (KeyError, TypeError, ValueError, AttributeError):
        pass                                  # an unexpected shape: fall back to the general layout
    return _text_generic(data)
