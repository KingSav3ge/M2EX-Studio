"""What REX's campaign_script reader can't do yet, for Rome Remastered style scripts run on REX.

Found on the Pontus REX build (4fb3cf725) while porting a 64k-line Rome Remastered campaign script,
by reading the build's parser. Rome Remastered itself reads all of these, so they are only findings
on plain REX data, not on Rome Remastered's own (see twex.rr).

REX already reads, as RR does: for_each settlement|character in world, for_each ... in faction
"local", holding_while, add/remove_hidden_resource local, counter_operation, MajorEventActive,
DiplomaticStanceFromFaction, and and/or/not/&&/|| as line joiners.
"""
import re
from typing import Dict, List, Tuple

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

_FOR_EACH = re.compile(r"^\s*for_each\s+(\w+)(?:\s+in\s+(\w+))?", re.I)
_COND_HEAD = re.compile(r"^\s*(if|else_if|while|and|or|&&|\|\|)\b", re.I)
_LOCAL_TARGET = re.compile(r"\blocal_(settlement|character)\b", re.I)
_SETTLEMENT_LOCAL_CMD = re.compile(r"\b(create_unit|add_soldiers|replen_soldiers)\s+local\b(?!_)", re.I)


def scan(text: str) -> List[dict]:
    """One finding per kind of limit: code, severity, message, line (the first), lines (how many)."""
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
    for code, lines in hits.items():
        sev, why = LIMITS[code]
        out.append({"code": code, "severity": sev, "line": lines[0], "lines": len(lines),
                    "message": f"{why}. On {len(lines)} line(s), first at line {lines[0]}."})
    order = list(LIMITS)
    return sorted(out, key=lambda d: order.index(d["code"]))
