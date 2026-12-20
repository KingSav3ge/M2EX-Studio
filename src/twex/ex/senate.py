"""REX's descr_senate_ex.txt: several senates, their offices, missions,
unit rewards and reward pools - read, checked and edited.

The file is 'name { ... }' blocks with one setting per line and ';'
comments (descr_senate_ex.txt itself documents the layout; the REX docs
page descr_senate_ex describes the same). The words the reader knows come
from REX's parser (src/game_rtw/ai/senate_config.cpp at the catalogue's
commit) and are listed here as data.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc

FILE = "descr_senate_ex.txt"

SETTINGS = {
    "appreciation_duration": "int", "displeasure_duration": "int", "imperium_threshold": ("int", 0, 100),
    "land_percentage": ("int", 0, 100), "eagle_min_standing": ("int", 0, 100), "eagle_interval": "int",
    "eagle_chance": ("int", 0, 100), "standing_settlement_gained": "int", "standing_settlement_lost": "int",
    "standing_settlement_revolt": "int", "standing_eagle_lost": "int", "standing_assassination": "int",
    "election_candidates": "int", "demand_suicide": "yesno", "demand_suicide_interval": "int",
    "leave_region": "yesno", "help_player_interval": "int", "help_player_from_turn": "int",
    "rebel_city_chance": ("int", 0, 100), "classic_first_missions": "yesno", "outlaw_war_by_friends": "yesno",
    # accepted and ignored (from descr_senate.txt)
    "probability_of_random_mission": "ignored", "turn_coefficient": "ignored", "strength_coefficient": "ignored",
    "relative_strength_coefficient": "ignored", "combined_strength_coefficient": "ignored",
}
MISSION_VALUES = {"major_fine": "int", "moderate_fine": "int", "minor_fine": "int", "major_reward": "int",
                  "moderate_reward": "int", "minor_reward": "int", "rebel_city_boundaries": "float2",
                  "take_city_boundaries": "float2"}
MISSIONS = ["Help_Player", "Demand_Suicide", "Attack_Outlaw_Faction", "Assassinate", "Break_Alliance",
            "Cease_Hostilities", "Declare_War", "Give_Back_City", "Exact_Tribute", "Subjugate", "Broker_Peace",
            "Make_Trade_Agreement", "Get_Map_Info", "Appease", "Make_Alliance", "Give_Cash", "Annex_City",
            "Blockade_Port", "Capture_Rebel_City", "Destroy_Rebel_City", "Take_City", "Take_City_Hard",
            "Enslave_City", "Exterminate_City", "Leave_Region"]
MISSION_KEYS = {"duration", "outcome", "difficulty_boundaries", "reissue_delay", "reissue_delay_in_turns",
                "max_region_traversal"}
SENATE_KEYS = {"superfactions": "factions", "default_hostile": "factions", "capital_settlement": "word",
               "superfaction_mode": ("passive", "active"), "attack_protection_regions": "int_or_default",
               "protection_from_rival_senates": "yesno", "superfaction_in_senate": "yesno",
               "senate_outlives_superfaction": "yesno", "superfaction_can_attack_members": "yesno",
               "video": "word"}
SENATE_BLOCKS = {"settings", "missions", "strings", "offices", "unit_rewards", "reward_pools", "slots"}
OFFICE_KEYS = {"slot", "title", "description", "rank", "quantity", "duration", "sittings", "not_consecutively",
               "requires_tenure", "benefits", "requires_event", "removed_by_event"}
CLASSIC_SLOTS = ["quaestor", "aedile", "praetor", "consul", "censor", "pontifex_maximus"]
BENEFITS = ["no_censor_suicide", "censor_immunity", "quaestor_immunity"]
UNIT_LISTS = ["minor_exotic_unit", "major_exotic_unit", "eagle_units", "triarii"]
REWARDS = ["major_exotic_unit", "two_minor_exotic_units", "two_best_buildable_units", "one_best_buildable_unit",
           "one_minor_exotic_unit", "one_buildable_unit", "one_triarii", "two_triarii", "major_reward",
           "moderate_reward", "minor_reward", "promise_of_appointment", "senate_gratitude", "throw_games"]
PENALTIES = ["censor_investigates_family", "censor_investigates_faction", "quaestor_investigates_for_corruption",
             "quaestor_investigates_for_financial_irregularities",
             "quaestor_investigates_for_accounting_irregularities", "senate_displeasure",
             "secret_information_exposure", "offices_witheld", "outlaw"]
TIERS = ["r1", "r2", "r3", "p1", "p2", "p3"]
RESULTS = TIERS + ["outlaw"]


@dataclass
class Node:
    """A block ('name { }') or a setting line ('key value...')."""
    head: str                       # the first words: 'senate roman_senate', 'office Pontifex Maximus', 'rank'
    value: str = ""
    line: int = 0                   # 0-based index of the head line
    close: int = -1                 # 0-based index of the closing brace (blocks)
    children: List["Node"] = field(default_factory=list)
    block: bool = False

    @property
    def key(self) -> str:
        return self.head.split()[0] if self.head else ""

    @property
    def name(self) -> str:
        parts = self.head.split(None, 1)
        return parts[1] if len(parts) > 1 else ""

    def find(self, key: str) -> List["Node"]:
        return [c for c in self.children if c.key.lower() == key.lower()]

    def first(self, key: str) -> Optional["Node"]:
        f = self.find(key)
        return f[0] if f else None

    def as_dict(self) -> dict:
        d = {"head": self.head, "line": self.line + 1}
        if self.block:
            d["children"] = [c.as_dict() for c in self.children]
        else:
            d["value"] = self.value
        return d


def parse(doc: TextDoc) -> Tuple[Node, List[dict]]:
    """The tree, and problems with the braces."""
    root = Node("(file)", block=True, line=0, close=len(doc.lines))
    stack = [root]
    problems: List[dict] = []
    pending: Optional[Tuple[str, int]] = None
    for i, raw in enumerate(doc.lines):
        s = raw.split(";")[0].strip()
        if not s:
            continue
        # a line may hold 'name {', '{', '}', '{ a b }' or 'key value'
        while s:
            if s.startswith("{"):
                head, at = pending if pending else ("", i)
                pending = None
                node = Node(head, line=at, block=True)
                stack[-1].children.append(node)
                stack.append(node)
                s = s[1:].strip()
                continue
            if s.startswith("}"):
                if pending:
                    _leaf(stack[-1], pending)
                    pending = None
                if len(stack) == 1:
                    problems.append({"line": i + 1, "message": "a closing brace with no block open"})
                else:
                    stack[-1].close = i
                    stack.pop()
                s = s[1:].strip()
                continue
            j = min([k for k in (s.find("{"), s.find("}")) if k >= 0], default=-1)
            text = s if j < 0 else s[:j].strip()
            rest = "" if j < 0 else s[j:]
            if pending:
                _leaf(stack[-1], pending)
            pending = (text, i) if text else None
            if rest.startswith("{") or (j < 0 and _next_opens(doc, i)):
                s = rest
                if j < 0:
                    break
                continue
            if pending:
                _leaf(stack[-1], pending)
                pending = None
            s = rest
    if pending:
        _leaf(stack[-1], pending)
    for n in stack[1:]:
        problems.append({"line": n.line + 1, "message": f"'{n.head or '{'}' opens a block that never closes"})
    return root, problems


def _next_opens(doc: TextDoc, i: int) -> bool:
    for raw in doc.lines[i + 1:]:
        s = raw.split(";")[0].strip()
        if s:
            return s.startswith("{")
    return False


def _leaf(parent: Node, pending: Tuple[str, int]) -> None:
    text, at = pending
    parts = text.split(None, 1)
    parent.children.append(Node(parts[0], parts[1] if len(parts) > 1 else "", at))


# ---------------------------------------------------------------------------

def senates(root: Node) -> List[Node]:
    return [c for c in root.children if c.block and c.key.lower() == "senate"]


def overview(root: Node) -> dict:
    out = []
    for s in senates(root):
        d = {"senate": s.name, "line": s.line + 1}
        for k in SENATE_KEYS:
            n = s.first(k)
            if n is not None:
                d[k] = n.value
        offs = s.first("offices")
        if offs:
            d["offices"] = [{"name": o.name, "slot": _val(o, "slot") or o.name.lower().replace(" ", "_"),
                             "rank": _val(o, "rank"), "quantity": _val(o, "quantity"),
                             "duration": _val(o, "duration"), "requires_tenure": _val(o, "requires_tenure"),
                             "requires_event": _val(o, "requires_event"),
                             "removed_by_event": _val(o, "removed_by_event")} for o in offs.find("office")]
        ur = s.first("unit_rewards")
        if ur:
            d["unit_rewards"] = {c.head: [x.head + (" " + x.value if x.value else "") for x in c.children]
                                 for c in ur.children if c.block}
        rp = s.first("reward_pools")
        if rp:
            d["reward_pools"] = {c.key: c.value.split() for c in rp.children if not c.block}
        d["own_blocks"] = [c.key for c in s.children if c.block and c.key in ("settings", "missions", "strings")]
        out.append(d)
    shared = {}
    for k in ("settings", "missions", "slots"):
        n = root.first(k)
        if n is not None:
            shared[k] = {"line": n.line + 1, "entries": len(n.children)}
    return {"senates": out, "shared": shared}


def _val(n: Node, key: str) -> Optional[str]:
    c = n.first(key)
    return (c.value or "yes") if c is not None else None


def events_used(root: Node) -> List[Tuple[str, int]]:
    """Event names the file waits on (requires_event, removed_by_event)."""
    out = []

    def walk(n: Node):
        for c in n.children:
            if c.block:
                walk(c)
            elif c.key in ("requires_event", "removed_by_event"):
                out.append((c.value.split()[0] if c.value else "", c.line + 1))
            elif "requires_event" in c.value:
                m = re.search(r"requires_event\s+(\w+)", c.value)
                if m:
                    out.append((m.group(1), c.line + 1))
    walk(root)
    return out


def check(root: Node, problems: List[dict], factions: Optional[set] = None, superfactions: Optional[set] = None,
          units: Optional[set] = None, settlements: Optional[set] = None,
          event_counters: Optional[set] = None, strings: Optional[set] = None) -> List[dict]:
    """Findings (code, severity, message, line). Sets are lower case."""
    out: List[dict] = []

    def add(code, sev, msg, line):
        out.append({"code": "senate." + code, "severity": sev, "message": msg, "line": line})
    for p in problems:
        add("braces", "error", p["message"] + "; the reader stops making sense of the rest of the file.", p["line"])
    top_known = {"settings", "missions", "senate", "slots"}
    for c in root.children:
        if c.key.lower() not in top_known:
            near = difflib.get_close_matches(c.key, list(top_known), n=1, cutoff=0.7)
            add("unknown_top", "warning", f"'{c.head}' is not a top-level block the reader knows"
                + (f"; did you mean {near[0]}?" if near else "") + ".", c.line + 1)
    for blk in [root.first("settings")] + [s.first("settings") for s in senates(root)]:
        if blk is not None:
            _check_settings(blk, add)
    for blk in [root.first("missions")] + [s.first("missions") for s in senates(root)]:
        if blk is not None:
            _check_missions(blk, add)
    served: Dict[str, str] = {}
    for s in senates(root):
        sn = s.name or "?"
        for c in s.children:
            if c.block:
                if c.key not in SENATE_BLOCKS:
                    add("unknown_block", "warning", f"senate {sn}: block '{c.head}' is not one the reader knows.",
                        c.line + 1)
                continue
            if c.key not in SENATE_KEYS:
                near = difflib.get_close_matches(c.key, list(SENATE_KEYS), n=1, cutoff=0.7)
                add("unknown_key", "warning", f"senate {sn}: '{c.key}' is not a senate setting"
                    + (f"; did you mean {near[0]}?" if near else "") + "; the reader skips it.", c.line + 1)
                continue
            kind = SENATE_KEYS[c.key]
            v = c.value.split()
            if isinstance(kind, tuple) and (not v or v[0] not in kind):
                add("value", "error", f"senate {sn}: {c.key} takes {' or '.join(kind)}.", c.line + 1)
            elif kind == "yesno" and (not v or v[0].lower() not in ("yes", "no", "true", "false")):
                add("value", "error", f"senate {sn}: {c.key} takes yes or no.", c.line + 1)
            elif kind == "int_or_default" and (not v or not (v[0] == "default" or v[0].isdigit())):
                add("value", "error", f"senate {sn}: {c.key} takes a number or default.", c.line + 1)
            elif kind == "factions" and factions is not None:
                for f in v:
                    if f.lower() not in factions:
                        add("faction_unknown", "error", f"senate {sn}: {c.key} names {f}, which "
                            "descr_sm_factions.txt doesn't define.", c.line + 1)
            elif c.key == "capital_settlement" and settlements is not None and v and v[0].lower() not in settlements:
                add("settlement_unknown", "warning", f"senate {sn}: capital_settlement {v[0]} is not a "
                    "settlement in the campaign's descr_regions.txt.", c.line + 1)
            if c.key == "superfactions":
                for f in v:
                    if f.lower() in served:
                        add("superfaction_twice", "error", f"superfaction {f} is served by senate {served[f.lower()]} "
                            f"and senate {sn}; the first one wins.", c.line + 1)
                    served.setdefault(f.lower(), sn)
                    if superfactions is not None and f.lower() not in superfactions:
                        add("not_a_superfaction", "warning", f"senate {sn} serves {f}, but no descr_strat faction "
                            f"names {f} as its superfaction, so this senate has no members.", c.line + 1)
        if s.first("superfactions") is None:
            served.setdefault(sn.lower(), sn)
            if superfactions is not None and sn.lower() not in superfactions:
                add("serves_nothing", "warning", f"senate {sn} has no superfactions line, so it serves the "
                    f"superfaction named {sn}; there is none in descr_strat.", s.line + 1)
        slots = set(CLASSIC_SLOTS)
        for blk in (root.first("slots"), s.first("slots")):
            if blk is not None:
                for c in blk.children:
                    slots.add(c.key.lower())
                    w = c.value.split()
                    for i, x in enumerate(w):
                        if x == "investigator" and (i + 1 >= len(w) or w[i + 1] not in ("censor", "quaestor", "none")):
                            add("slot_value", "error", f"slot {c.key}: investigator takes censor, quaestor or none.",
                                c.line + 1)
                        if x == "counts_as" and (i + 1 >= len(w) or w[i + 1] not in CLASSIC_SLOTS):
                            add("slot_value", "error", f"slot {c.key}: counts_as takes a classic office "
                                f"({', '.join(CLASSIC_SLOTS)}).", c.line + 1)
        offs = s.first("offices")
        names = set()
        if offs is not None:
            offices = offs.find("office")
            names = {o.name.lower() for o in offices}
            ranks: Dict[str, str] = {}
            used_slots = set()
            for o in offices:
                at = o.line + 1
                for c in o.children:
                    if c.key not in OFFICE_KEYS:
                        add("office_key", "warning", f"senate {sn}, office {o.name}: '{c.key}' is not an office "
                            "setting; the reader skips it.", c.line + 1)
                slot = (_val(o, "slot") or o.name).lower().replace(" ", "_")
                used_slots.add(slot)
                if slot not in slots:
                    add("office_slot", "error", f"senate {sn}, office {o.name}: slot {slot} is neither a classic "
                        "office nor in a slots block.", at)
                for k in ("rank", "quantity", "duration"):
                    v = _val(o, k)
                    if v is None and k != "rank":
                        continue
                    if v is None or not v.isdigit():
                        add("office_number", "error", f"senate {sn}, office {o.name}: {k} takes a whole number.",
                            at)
                    elif k in ("quantity", "duration") and int(v) < 1:
                        add("office_number", "warning", f"senate {sn}, office {o.name}: {k} {v} means the office is "
                            "never filled.", at)
                r = _val(o, "rank")
                if r and r in ranks:
                    add("office_rank_shared", "warning", f"senate {sn}: offices {ranks[r]} and {o.name} share rank "
                        f"{r}; which one counts as more senior is undefined.", at)
                if r:
                    ranks.setdefault(r, o.name)
                t = _val(o, "requires_tenure")
                if t:
                    for w in t.split():
                        if w.lower() not in names and w.lower() not in slots:
                            add("office_tenure", "error", f"senate {sn}, office {o.name}: requires_tenure {w} is "
                                "not an office or slot of this senate, so nobody can ever hold it.", at)
                b = _val(o, "benefits")
                if b and b != "yes":
                    for w in b.split():
                        if w not in BENEFITS:
                            add("office_benefit", "warning", f"senate {sn}, office {o.name}: benefit {w} is unknown "
                                f"(known: {', '.join(BENEFITS)}).", at)
                for k in ("title", "description"):
                    v = _val(o, k)
                    if v and strings is not None and v.lower() not in strings:
                        add("office_text", "warning", f"senate {sn}, office {o.name}: {k} key {v} is in neither "
                            "expanded_bi.txt nor strat.txt; the screen shows the key itself.", at)
            for sl in slots - set(CLASSIC_SLOTS):
                if sl not in used_slots:
                    add("slot_without_office", "warning", f"senate {sn}: slot {sl} has no office (the log says the "
                        "same).", offs.line + 1)
        ur = s.first("unit_rewards")
        if ur is not None:
            for lst in ur.children:
                if not lst.block:
                    if lst.key != "none":
                        add("unit_list", "warning", f"senate {sn}: '{lst.head}' in unit_rewards is not a list.",
                            lst.line + 1)
                    continue
                if lst.head not in UNIT_LISTS and lst.head.rstrip("s") not in [u.rstrip("s") for u in UNIT_LISTS]:
                    add("unit_list", "warning", f"senate {sn}: unit list {lst.head} is unknown (known: "
                        f"{', '.join(UNIT_LISTS)}).", lst.line + 1)
                for u in lst.children:
                    full = (u.head + (" " + u.value if u.value else "")).strip()
                    name = re.split(r"\s+requires_event\s+", full)[0].strip()
                    if units is not None and name.lower() not in units:
                        add("unit_unknown", "error", f"senate {sn}: reward unit '{name}' is not in "
                            "export_descr_unit.txt.", u.line + 1)
        rp = s.first("reward_pools")
        if rp is not None:
            for c in rp.children:
                if c.key not in TIERS:
                    add("pool_tier", "warning", f"senate {sn}: reward pool {c.key} is unknown (r1-r3, p1-p3).",
                        c.line + 1)
                    continue
                allowed = REWARDS if c.key.startswith("r") else PENALTIES
                for w in c.value.split():
                    if w not in allowed:
                        near = difflib.get_close_matches(w, allowed, n=1, cutoff=0.7)
                        add("pool_entry", "error", f"senate {sn}: {c.key} {w} is not a "
                            f"{'reward' if c.key.startswith('r') else 'penalty'}"
                            + (f"; did you mean {near[0]}?" if near else "") + ".", c.line + 1)
            if ur is not None and any(not b.block or not b.children for b in ur.children):
                pass
    if event_counters is not None:
        for ev, line in events_used(root):
            if ev and ev != "marian_reforms" and ev.lower() not in event_counters:
                add("event_never_set", "warning", f"event {ev} is never set by the campaign script, descr_strat or "
                    "a building (set_event_counter / inc_event_counter / historic_event); what waits on it never "
                    "happens.", line)
    return out


def _check_settings(blk: Node, add) -> None:
    for c in blk.children:
        kind = SETTINGS.get(c.key)
        if kind is None:
            near = difflib.get_close_matches(c.key, list(SETTINGS), n=1, cutoff=0.7)
            add("setting_unknown", "warning", f"settings: '{c.key}' is not a senate setting"
                + (f"; did you mean {near[0]}?" if near else "") + ".", c.line + 1)
            continue
        if kind == "ignored":
            add("setting_ignored", "note", f"settings: {c.key} is accepted and ignored (the game never used it).",
                c.line + 1)
            continue
        v = c.value.split()
        if kind == "yesno":
            if not v or v[0].lower() not in ("yes", "no", "true", "false"):
                add("setting_value", "error", f"settings: {c.key} takes yes or no.", c.line + 1)
            continue
        lo = hi = None
        if isinstance(kind, tuple):
            kind, lo, hi = kind
        if not v or not re.fullmatch(r"-?\d+", v[0]):
            add("setting_value", "error", f"settings: {c.key} takes a whole number.", c.line + 1)
        elif lo is not None and not lo <= int(v[0]) <= hi:
            add("setting_value", "warning", f"settings: {c.key} {v[0]} is outside {lo}-{hi}.", c.line + 1)


def _check_missions(blk: Node, add) -> None:
    for c in blk.children:
        if c.block and c.key == "mission":
            if c.name not in MISSIONS:
                near = difflib.get_close_matches(c.name, MISSIONS, n=1, cutoff=0.7)
                add("mission_unknown", "warning", f"mission {c.name} is not one the senate gives"
                    + (f"; did you mean {near[0]}?" if near else "") + ".", c.line + 1)
            for o in c.children:
                if o.key not in MISSION_KEYS:
                    add("mission_key", "warning", f"mission {c.name}: '{o.key}' is not a mission setting.", o.line + 1)
                elif o.key == "outcome":
                    w = o.value.split()
                    if len(w) != 3 or not re.fullmatch(r"-?[0-3]", w[0]) or w[1] not in ("easy", "medium", "hard") \
                            or w[2] not in RESULTS:
                        add("mission_outcome", "error", f"mission {c.name}: outcome takes <standing -3..3> "
                            "<easy|medium|hard> <r1-r3|p1-p3|outlaw>.", o.line + 1)
            continue
        if c.block:
            add("mission_block", "warning", f"missions: block '{c.head}' is not a mission.", c.line + 1)
            continue
        kind = MISSION_VALUES.get(c.key)
        if kind is None:
            add("mission_value_unknown", "warning", f"missions: '{c.key}' is unknown.", c.line + 1)
        elif kind == "float2":
            w = c.value.split()
            try:
                a, b = float(w[0]), float(w[1])
                if a > b:
                    add("mission_value", "warning", f"missions: {c.key} {a} {b}: the lower bound is above the upper.",
                        c.line + 1)
            except (IndexError, ValueError):
                add("mission_value", "error", f"missions: {c.key} takes two numbers.", c.line + 1)
        elif not re.fullmatch(r"\d+", c.value.split()[0] if c.value else ""):
            add("mission_value", "error", f"missions: {c.key} takes a whole number.", c.line + 1)


# ---------------------------------------------------------------------------
# editing

def _path(root: Node, path: List[str]) -> Node:
    """A block by its heads: ['senate roman_senate', 'offices', 'office Consul']."""
    n = root
    for head in path:
        want = " ".join(head.split()).lower()
        hit = [c for c in n.children if c.block and " ".join(c.head.split()).lower() == want]
        if not hit:
            hit = [c for c in n.children if c.block and c.key.lower() == want]
        if not hit:
            have = [c.head for c in n.children if c.block]
            raise ValueError(f"no block '{head}' in '{n.head}'; there are: {', '.join(have) or 'none'}")
        n = hit[0]
    return n


def _indent(doc: TextDoc, blk: Node) -> str:
    for c in blk.children:
        raw = doc.lines[c.line]
        return re.match(r"^\s*", raw).group(0)
    base = re.match(r"^\s*", doc.lines[blk.line]).group(0) if blk.line < len(doc.lines) else ""
    return base + "    "


def apply_ops(doc: TextDoc, ops: List[dict]) -> List[str]:
    """Operations, each on a block named by path (list of heads; [] is the file):
        {"op": "set", "path": [...], "key": K, "value": V}      a setting (added before the block's '}')
        {"op": "remove", "path": [...], "key": K}
        {"op": "add_block", "path": [...], "head": "office Tribune", "lines": {"rank": 15, ...}}
        {"op": "remove_block", "path": [...]}                   the block itself
        {"op": "add_senate", "name": N, "superfactions": [...], "copy_of": EXISTING (optional)}
    """
    said = []
    for op in ops:
        root, problems = parse(doc)
        if problems:
            raise ValueError("the file's braces don't match (" + problems[0]["message"] + f", line "
                             f"{problems[0]['line']}); fix that first")
        kind = op.get("op")
        if kind == "set":
            blk = _path(root, op.get("path", []))
            key, value = op["key"], str(op["value"])
            hit = blk.find(key)
            if hit and not hit[0].block:
                raw = doc.lines[hit[0].line]
                m = re.match(r"^(\s*)(\S+)(\s+)([^;]*?)(\s*;.*)?$", raw)
                doc.set(hit[0].line, f"{m.group(1)}{m.group(2)}{m.group(3)}{value}{m.group(5) or ''}" if m
                        else f"{key} {value}")
                said.append(f"{' / '.join(op.get('path', [])) or 'file'}: {key} {hit[0].value} -> {value}")
            else:
                at = blk.close if blk.close >= 0 else len(doc.lines)
                doc.insert(at, [f"{_indent(doc, blk)}{key:<20s}{value}"])
                said.append(f"{' / '.join(op.get('path', [])) or 'file'}: {key} {value} added")
        elif kind == "remove":
            blk = _path(root, op.get("path", []))
            hit = [c for c in blk.find(op["key"]) if not c.block]
            for c in reversed(hit):
                doc.delete(c.line, c.line + 1)
            said.append(f"{op['key']} removed" if hit else f"no {op['key']}")
        elif kind == "add_block":
            blk = _path(root, op.get("path", []))
            if any(" ".join(c.head.split()).lower() == " ".join(op["head"].split()).lower() for c in blk.children):
                raise ValueError(f"'{op['head']}' already exists there")
            ind = _indent(doc, blk)
            new = [f"{ind}{op['head']}", f"{ind}{{"]
            for k, v in (op.get("lines") or {}).items():
                new.append(f"{ind}    {k:<20s}{'' if v is True else v}".rstrip())
            new.append(f"{ind}}}")
            at = blk.close if blk.close >= 0 else len(doc.lines)
            doc.insert(at, [""] + new if blk is not root else [""] + new)
            said.append(f"added {op['head']}")
        elif kind == "remove_block":
            blk = _path(root, op["path"])
            end = blk.close + 1
            doc.delete(blk.line, end)
            said.append(f"removed {' / '.join(op['path'])}")
        elif kind == "add_senate":
            name = op["name"]
            if any(s.name == name for s in senates(root)):
                raise ValueError(f"there is already a senate {name}")
            src = op.get("copy_of")
            if src:
                s = _path(root, [f"senate {src}"])
                body = list(doc.lines[s.line:s.close + 1])
                body[0] = re.sub(r"senate\s+\S+", f"senate {name}", body[0], count=1)
            else:
                body = [f"senate {name}", "{"]
                body.append("}")
            doc.append([""] + body)
            if op.get("superfactions"):
                said += apply_ops(doc, [{"op": "set", "path": [f"senate {name}"], "key": "superfactions",
                                         "value": " ".join(op["superfactions"])}])
            said.insert(len(said) - (1 if op.get("superfactions") else 0),
                        f"added senate {name}" + (f" (copy of {src})" if src else ""))
        else:
            raise ValueError(f"unknown senate operation {kind!r}")
    return said
