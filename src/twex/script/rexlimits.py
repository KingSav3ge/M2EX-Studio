"""What REX's campaign_script reader can't do yet, for Rome Remastered style scripts run on REX.

Found on the Pontus REX build (4fb3cf725) while porting a 64k-line Rome Remastered campaign script,
by reading the build's parser. Rome Remastered itself reads all of these, so they are only findings
on plain REX data, not on Rome Remastered's own (see twex.rr).

REX already reads, as RR does: for_each settlement|character in world, for_each ... in faction
"local", holding_while, add/remove_hidden_resource local, counter_operation, MajorEventActive,
DiplomaticStanceFromFaction, and and/or/not/&&/|| as line joiners.
"""
import datetime as _dt
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..formats.text import strip_comment

# code: (severity, what happens on REX)
LIMITS: Dict[str, Tuple[str, str]] = {
    "for_each_unit": ("fatal", "REX's for_each takes faction, settlement and character only: `for_each unit` is a "
                               "parse error and the whole script refuses to load"),
    "for_each_character_in_settlement": ("error", "REX reads the word after `in` as a faction name, logs "
                                                  "\"faction 'settlement' not found\" and skips the loop"),
    "local_target": ("error", "REX has no local_settlement or local_character: it looks for a settlement or "
                              "character literally named that, so the command does nothing. Use `local` (but see "
                              "create_unit local in a settlement loop)"),
    "destroy_unit": ("error", "destroy_unit is a Rome Remastered console command REX doesn't have; it does nothing"),
    "message_prompt": ("error", "message_prompt and the ScriptPromptCallback event are Rome Remastered's yes/no "
                                "prompt, which REX doesn't have"),
    "condition_group": ("warning", "REX's condition reader has no bracketed groups that could be found "
                                   "(`and ( A or B )`); the group is likely not read as RR reads it. Split it into "
                                   "separate if blocks"),
    "create_unit_local_in_settlement_loop": ("warning", "in a settlement loop, REX's create_unit local (and "
                                                        "add_soldiers, replen_soldiers) resolves a character "
                                                        "first, falling back to the character selected on the "
                                                        "map, so the units go to that character, not to the "
                                                        "settlement (a REX bug)"),
}

# The engine source fixed these after the Pontus builds (the engine's docs/scripting/RR-REX-scripting-gap.md):
# Dec 10 2026 added message_prompt with ScriptPromptCallback, RR's destroy_unit and create_unit's local targets;
# Dec 12 2026 added bracketed and/or/not condition sets and for_each unit. A build from that date on doesn't
# have the limit. No build TWEX has seen installed is that new (the Dec 4 stable build, Pontus Dec 7).
FIXED_IN: Dict[str, _dt.date] = {
    "message_prompt": _dt.date(2026, 12, 10), "destroy_unit": _dt.date(2026, 12, 10),
    "local_target": _dt.date(2026, 12, 10), "create_unit_local_in_settlement_loop": _dt.date(2026, 12, 10),
    "condition_group": _dt.date(2026, 12, 12), "for_each_unit": _dt.date(2026, 12, 12),
}


def parse_build_date(text: Optional[str]) -> Optional[_dt.date]:
    """'Dec 4 2026' (the exe's stamp) or '2026-12-11' (the build matrix)."""
    if not text:
        return None
    for fmt in ("%b %d %Y", "%Y-%m-%d"):
        try:
            return _dt.datetime.strptime(" ".join(str(text).split()), fmt).date()
        except ValueError:
            pass
    return None


def installed_build(mod) -> Optional[dict]:
    """The REX build that would run this mod: the game folder is the base data folder, or a folder above the
    mod with REX.exe in it. {commit, date} or None when no REX.exe is found."""
    from ..engine import detect
    places = []
    if getattr(mod, "base_data", None):
        places.append(Path(mod.base_data))
    root = Path(mod.root)
    places += [root.parent, root.parent.parent, root.parent.parent.parent]
    for d in places:
        try:
            exe = detect._find(d, "REX.exe") if d.is_dir() else None
        except OSError:
            exe = None
        if exe is not None:
            commit, date = detect.read_stamp(exe)
            known = detect.match_build(detect.load_matrix(), "rex", commit)
            day = parse_build_date(date) or parse_build_date(known.get("date") if known else None)
            return {"commit": commit, "date": day, "exe": str(exe)}
    return None


_FOR_EACH = re.compile(r"^\s*for_each\s+(\w+)(?:\s+in\s+(\w+))?", re.I)
_COND_HEAD = re.compile(r"^\s*(if|else_if|while|and|or|&&|\|\|)\b", re.I)
_LOCAL_TARGET = re.compile(r"\blocal_(settlement|character)\b", re.I)
_SETTLEMENT_LOCAL_CMD = re.compile(r"\b(create_unit|add_soldiers|replen_soldiers)\s+local\b(?!_)", re.I)


def scan(text: str, build: Optional[dict] = None) -> List[dict]:
    """One finding per kind of limit: code, severity, message, line (the first), lines (how many).
    build: {commit, date} of the REX build that will run it (installed_build). A limit that build's date has
    fixed is left out; with no build known, the message says from when it's fixed."""
    hits: Dict[str, List[int]] = {}

    def hit(code, n):
        hits.setdefault(code, []).append(n)

    loops: List[str] = []           # what each open for_each loops over
    for n, raw in enumerate(text.splitlines(), 1):
        s = strip_comment(raw).strip()
        if not s:
            continue
        low = s.lower()
        m = _FOR_EACH.match(s)
        if m:
            kind, scope = m.group(1).lower(), (m.group(2) or "").lower()
            if kind == "unit":
                hit("for_each_unit", n)
            elif kind == "character" and scope == "settlement":
                hit("for_each_character_in_settlement", n)
            loops.append(kind)
            continue
        if low.startswith("end_for"):
            if loops:
                loops.pop()
            continue
        if _LOCAL_TARGET.search(s):
            hit("local_target", n)
        if re.search(r"\bdestroy_unit\b", low):
            hit("destroy_unit", n)
        if re.search(r"\bmessage_prompt\b|\bscriptpromptcallback\b", low):
            hit("message_prompt", n)
        if _COND_HEAD.match(s) and "(" in s and not s.lstrip().startswith(("console_command", "historic_event")):
            body = s.split(None, 1)[1] if " " in s else ""
            if re.search(r"(^|[\s&|])\(", body):
                hit("condition_group", n)
        if loops and loops[-1] == "settlement" and "character" not in loops and _SETTLEMENT_LOCAL_CMD.search(s):
            hit("create_unit_local_in_settlement_loop", n)
    out = []
    day = (build or {}).get("date")
    for code, lines in hits.items():
        sev, why = LIMITS[code]
        fixed = FIXED_IN.get(code)
        if fixed and day and day >= fixed:
            continue
        msg = f"{why}. On {len(lines)} line(s), first at line {lines[0]}."
        if fixed:
            when = f"{fixed:%b} {fixed.day} {fixed.year}"
            msg += (f" The REX build here ({day:%b} {day.day} {day.year}) is older than the fix ({when})." if day
                    else f" REX's engine source fixes this from {when}; builds before that (the Dec 4 stable and "
                         "Pontus Dec 7 builds) have the limit.")
        out.append({"code": code, "severity": sev, "line": lines[0], "lines": len(lines), "message": msg})
    order = list(LIMITS)
    return sorted(out, key=lambda d: order.index(d["code"]))
