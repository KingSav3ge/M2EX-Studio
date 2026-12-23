"""Event counters, recruitment pools and building capabilities across a mod,
for both games.

REX brought Medieval II's event counters and recruitment pools to Rome:
`set_event_counter` / `inc_event_counter` / `historic_event` in the
campaign script, `event_counter <name> <n>` in building and unit
requirements, `requires_event` in descr_senate_ex.txt, and
setEventCounter / eventCounter in Squirrel. A counter that is waited on and
never set makes whatever waits on it never happen, and nothing in the game
says so. counters() lists where each counter is set and where it is read.

pools() reads the recruit_pool lines of export_descr_buildings.txt (Rome
mods may still say `recruit`), and capabilities() the capability words,
flagging those only the other game's engine knows.

Written for this project.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import scan

SET_TXT = re.compile(r"^\s*(set_event_counter|inc_event_counter|historic_event|generate_random_counter)\s+(\w+)",
                     re.I)
READ_TXT = re.compile(r"\b(?:I_EventCounter|EventCounter|event_counter)\s+(\w+)", re.I)
SET_SQ = re.compile(r"""\b(?:setEventCounter|incEventCounter|historicEvent)\s*\(\s*["'](\w+)["']""")
READ_SQ = re.compile(r"""\b(?:eventCounter|getEventCounter)\s*\(\s*["'](\w+)["']""")
SET_LUA = re.compile(r"""\b(?:setEventCounter|scriptCommand\s*\(\s*["'](?:set|inc)_event_counter["']\s*,\s*["'])\s*\(?\s*["']?(\w+)""")
BUILTIN = {"marian_reforms"}
HIST_EVENT = re.compile(r"^\s*event\s+historic\s+(\w+)", re.I)


_LIT = re.compile(r"""["']([A-Za-z_][\w]*)["']\s*(\+)?""")


def _scan_text(path: Path, rel: str, sets, reads, sq: bool = False, dynamic=None):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split(";")[0] if not sq else line.split("//")[0]
        if sq:
            low = code.lower()
            if dynamic is not None:
                for m in _LIT.finditer(code):
                    if m.group(2) and len(m.group(1)) >= 3:     # "prefix_" + something
                        dynamic.setdefault(m.group(1).lower(), f"{rel}:{n}")
                    elif "counter" in low and ("set" in low or "inc" in low):
                        dynamic.setdefault("=" + m.group(1).lower(), f"{rel}:{n}")
                    else:     # any whole name in a string: scripts pass counter names to their own helpers (0.8.1)
                        dynamic.setdefault("~" + m.group(1).lower(), f"{rel}:{n}")
            for m in SET_SQ.finditer(code):
                sets.setdefault(m.group(1).lower(), []).append(f"{rel}:{n}")
            for m in READ_SQ.finditer(code):
                reads.setdefault(m.group(1).lower(), []).append(f"{rel}:{n}")
            continue
        m = SET_TXT.match(code)
        if m:
            sets.setdefault(m.group(2).lower(), []).append(f"{rel}:{n}")
        m = HIST_EVENT.match(code)
        if m:      # descr_events.txt: a historic event sets the event counter of its name when it fires (0.8.1)
            sets.setdefault(m.group(1).lower(), []).append(f"{rel}:{n}")
        for m in READ_TXT.finditer(code):
            reads.setdefault(m.group(1).lower(), []).append(f"{rel}:{n}")


def counters(mod, campaign: Optional[str] = None) -> dict:
    """Every event counter: where it is set, where it is read."""
    sets: Dict[str, List[str]] = {}
    reads: Dict[str, List[str]] = {}
    dynamic: Dict[str, str] = {}
    seen = set()

    def take(p: Optional[Path], sq=False):
        if p and p.is_file() and p.resolve() not in seen:
            seen.add(p.resolve())
            _scan_text(p, mod.rel(p), sets, reads, sq, dynamic)
    camp = campaign
    if camp is None:
        try:
            camp = mod.default_campaign()
        except Exception:
            camp = None
    if camp:
        for name in ("campaign_script.txt", "descr_strat.txt", "descr_events.txt"):
            take(mod.campaign_file(camp, name))
    for name in ("export_descr_buildings.txt", "export_descr_unit.txt", "export_descr_character_traits.txt",
                 "export_descr_ancillaries.txt", "descr_events.txt"):
        take(mod.find(name))
    for d in mod.data_dirs:
        for folder in (d.parent / "script", d / "script", d / "scripts"):
            if folder.is_dir():
                for p in sorted(folder.rglob("*.nut")):
                    take(p, sq=True)
                for p in sorted(folder.rglob("*.lua")):
                    take(p, sq=True)
    sen = mod.find("descr_senate_ex.txt")
    if sen:
        from . import senate
        from ..formats.text import TextDoc
        root, _p = senate.parse(TextDoc.read(sen))
        for ev, line in senate.events_used(root):
            if ev:
                reads.setdefault(ev.lower(), []).append(f"{mod.rel(sen)}:{line}")
    prefixes = sorted((k for k in dynamic if not k.startswith(("=", "~"))), key=len, reverse=True)

    def maybe(n):
        if "=" + n in dynamic:
            return dynamic["=" + n]
        if "~" + n in dynamic:
            return dynamic["~" + n] + " (the name is written in this script)"
        for pfx in prefixes:
            if n.startswith(pfx) and len(pfx) >= 3:
                return f"{dynamic[pfx]} (a name built from \"{pfx}\" + ...)"
        return None
    names = sorted(set(sets) | set(reads))
    rows = []
    for n in names:
        d = {"name": n, "set_at": sets.get(n, [])[:12], "read_at": reads.get(n, [])[:12],
             "sets": len(sets.get(n, [])), "reads": len(reads.get(n, []))}
        if n not in sets:
            mb = maybe(n)
            if mb:
                d["probably_set_by_script"] = mb
        rows.append(d)
    return {"counters": rows,
            "never_set": sorted(n for n in reads if n not in sets and n not in BUILTIN and not maybe(n)),
            "probably_set_by_script": sorted(n for n in reads if n not in sets and maybe(n)),
            "never_read": sorted(n for n in sets if n not in reads),
            "files_read": len(seen)}


# ---------------------------------------------------------------------------
# recruitment pools and capabilities

_POOL = re.compile(r'^\s*(recruit_pool|recruit|retrain_pool)\s+"([^"]+)"\s*(.*)$', re.I)


def pools(text: str) -> List[dict]:
    out = []
    building = level = None
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.split(";")[0]
        m = re.match(r"\s*building\s+(\w+)", s)
        if m:
            building, level = m.group(1), None
            continue
        m = re.match(r"\s*(\w+)\s+(?:city|castle|requires)\b", s)
        if m and building and not _POOL.match(s):
            level = m.group(1)
        m = _POOL.match(s)
        if m:
            rest = m.group(3).strip()
            nums = []
            req = ""
            for w in rest.split():
                if w.lower() == "requires":
                    req = rest[rest.lower().index("requires"):]
                    break
                nums.append(w)
            out.append({"line": n, "kind": m.group(1).lower(), "unit": m.group(2), "numbers": nums,
                        "requires": req, "building": building, "level": level})
    return out


def check_pools(entries: List[dict], game: str, units: Optional[set] = None) -> List[dict]:
    out = []
    for e in entries:
        nums = e["numbers"]
        where = f"{e['building']}/{e['level'] or '?'}"
        if e["kind"] == "recruit" and game == "m2ex":
            out.append({"code": "ex.pool_rome_line", "severity": "error", "line": e["line"],
                        "message": f"{where}: 'recruit \"{e['unit']}\"' is Rome's line; Medieval II takes "
                        "recruit_pool with four numbers."})
            continue
        if e["kind"] == "recruit_pool":
            if len(nums) != 4 or not all(_num(x) for x in nums):
                out.append({"code": "ex.pool_numbers", "severity": "error", "line": e["line"],
                            "message": f"{where}: recruit_pool \"{e['unit']}\" takes four numbers (starting units, "
                            f"units added per turn, most units, experience), has {' '.join(nums) or 'none'}."})
            else:
                start, rate, top, xp = (float(x) for x in nums)
                if top < start:
                    out.append({"code": "ex.pool_cap", "severity": "warning", "line": e["line"],
                                "message": f"{where}: recruit_pool \"{e['unit']}\" starts with {start:g} but holds "
                                f"at most {top:g}."})
                if rate <= 0 and start <= 0:
                    out.append({"code": "ex.pool_empty", "severity": "warning", "line": e["line"],
                                "message": f"{where}: recruit_pool \"{e['unit']}\" starts empty and never fills."})
                if not 0 <= xp <= 9:
                    out.append({"code": "ex.pool_xp", "severity": "warning", "line": e["line"],
                                "message": f"{where}: experience {xp:g} is outside 0-9."})
        if units is not None and e["unit"].lower() not in units:
            pass                    # the buildings rule group reports unknown units already
    return out


def _num(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def capability_words(text: str) -> List[Tuple[str, int]]:
    """The first word of each line inside capability { } blocks."""
    out = []
    depth_cap = None
    depth = 0
    pending = False
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.split(";")[0].strip()
        if not s:
            continue
        if re.fullmatch(r"capability", s, re.I):
            pending = True
            continue
        if s.startswith("{"):
            depth += 1
            if pending:
                depth_cap, pending = depth, False
            continue
        if s.startswith("}"):
            if depth_cap == depth:
                depth_cap = None
            depth -= 1
            continue
        pending = False
        if depth_cap is not None and depth == depth_cap:
            out.append((s.split()[0], n))
    return out


ALWAYS = {"recruit_pool", "recruit", "retrain_pool", "agent", "agent_limit", "unit_limit", "religion", "bonus",
          "requires"}


def check_capabilities(text: str, game: str, engine_source: Optional[str] = None) -> List[dict]:
    cat = scan.load(engine_source)
    mine = set(cat["capabilities"].get(game, []))
    other = set(cat["capabilities"].get("rex" if game == "m2ex" else "m2ex", []))
    if not mine:
        return []
    out = []
    reported = set()
    for word, n in capability_words(text):
        w = word.lower()
        if w in ALWAYS or w in mine or w in reported:
            continue
        if w in other:
            reported.add(w)
            out.append({"code": "ex.capability_other_game", "severity": "warning", "line": n,
                        "message": f"capability {word} is read only by {'REX' if game == 'm2ex' else 'M2EX'}; "
                        "this game's buildings reader doesn't know it."})
    return out
