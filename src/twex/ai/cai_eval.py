"""What a campaign AI label decides, worked out offline the way the engine does.

evaluate() takes one situation (how one faction sees another this turn)
and walks the label's defend list, then its invasion list, on one attitude,
exactly as AI_LONG_TERM_GOAL_DIRECTOR does: an entry matches when
min <= situation <= max for every field; it sets or adds its attitude
fields; the list stops at the first match unless that entry says continue.
Then the globals adjust the invade priority (standing x modifier, the
assistance offset, the min and max clamp) when the faction would start a
new war. It returns the trace, so a modder sees which entry decided.

It does not measure the situation - frontline balance and the rest come
from the running campaign. Give them, or let survey() try a spread of them.

shadowed() finds entries that can never match because an earlier entry
that stops the list already covers everything they cover.

Written for this project from the engine source (see schema.py).
"""
from __future__ import annotations

from itertools import product
from typing import Dict, Iterable, List, Optional, Tuple

from . import schema

INF = float("inf")

# The engine's INVASION_PARAMETERS before it is measured (campaign_ai_db.cpp's constructor)
SITUATION_DEFAULTS = {name: ("false" if kind == "bool" else "0") for name, (kind, _d, _x) in schema.FIELDS.items()}
SITUATION_DEFAULTS.update({"num_turns_ceasfire": "-1", "stance": "Neutral", "difficulty": "medium",
                           "target_faction": "", "target_religion": ""})


class Orders:
    """How faction and religion names compare: their positions in the mod's files."""

    def __init__(self, factions: Optional[Dict[str, int]] = None, religions: Optional[Dict[str, int]] = None):
        self.factions = factions or {}
        self.religions = religions or {}

    def of(self, kind: str) -> Dict[str, int]:
        return self.factions if kind == "faction" else self.religions


def _value(kind: str, raw: str, orders: Orders, side: str):
    """The comparable value of a threshold or situation field; None when it can't be ranked."""
    if kind in ("faction", "religion"):
        order = orders.of(kind)
        if raw in order:
            return order[raw]
        if kind == "religion" and order and side == "min":
            return INF            # an unknown religion in min switches the entry off (R_INVALID_HANDLE)
        if kind == "religion" and order and side == "max":
            return INF            # ... and in max is no bound at all
        return None
    return schema.rank(kind, raw)


def _field_ok(name: str, d: dict, situation: Dict[str, str], orders: Orders) -> Tuple[bool, str]:
    kind = schema.FIELDS[name][0]
    have = situation.get(name, SITUATION_DEFAULTS.get(name, "0"))
    lo_raw, hi_raw = d.get("min", {}).get(name), d.get("max", {}).get(name)
    if lo_raw is None and hi_raw is None:
        return True, ""
    v = _value(kind, str(have), orders, "value")
    lo = _value(kind, lo_raw, orders, "min") if lo_raw is not None else -INF
    hi = _value(kind, hi_raw, orders, "max") if hi_raw is not None else INF
    if v is None or lo is None or hi is None:      # names that can't be ranked: compare as names
        ok = (lo_raw is None or lo_raw == have) and (hi_raw is None or hi_raw == have)
        return ok, "" if ok else f"{name} is {have}, entry wants {lo_raw or '...'} to {hi_raw or '...'}"
    ok = lo <= v <= hi
    return ok, "" if ok else f"{name} is {have}, entry wants {lo_raw if lo_raw is not None else '...'} to " \
                             f"{hi_raw if hi_raw is not None else '...'}"


def matches(d: dict, situation: Dict[str, str], orders: Orders) -> Tuple[bool, List[str]]:
    misses = []
    for name in set(d.get("min", {})) | set(d.get("max", {})):
        if name not in schema.FIELDS:
            continue                                    # the engine ignores fields it doesn't know
        ok, why = _field_ok(name, d, situation, orders)
        if not ok:
            misses.append(why)
    return not misses, misses


def new_attitude() -> Dict[str, object]:
    return {"defense": "defend_normal", "defend_priority": 0, "invade": "invade_none", "invade_priority": 0,
            "at_war": False, "want_peace": False, "want_ally": False, "want_be_protect": False,
            "want_offer_protect": False, "force_invade": False, "alliance_against": 0, "pts_desire": 0,
            "pts_alliance": 0, "pts_invasion": 0, "pts_defense": 0, "can_force_invade": True}


def apply(att: Dict[str, object], attitude: Dict[str, str]) -> bool:
    """Apply one entry's faction_attitude; True when the list stops here."""
    for k, raw in attitude.items():
        if k not in schema.ATTITUDE or k == "continue":
            continue
        kind, how, _ = schema.ATTITUDE[k]
        if kind == "bool":
            att[k] = raw.strip().lower() == "true"
        elif kind == "int":
            att[k] = att[k] + schema.atoi(raw) if how == "add" else schema.atoi(raw)
        else:
            low = raw.strip().lower()
            allowed = schema.DEFENCE if kind == "defend" else schema.INVASION
            att[k] = low if low in allowed else ("defend_normal" if kind == "defend" else "invade_none")
    return attitude.get("continue", "").strip().lower() != "true"


def _gf(g: dict, name: str, default: float) -> float:
    """A float global as the engine reads it (C atof: "-200.0f" is -200)."""
    v = g.get(name, default)
    return float(v) if isinstance(v, (int, float)) else schema.atof(str(v))


def _gi(g: dict, name: str, default: int) -> int:
    v = g.get(name, default)
    return int(v) if isinstance(v, (int, float)) else schema.atoi(str(v))


def evaluate(label: dict, situation: Dict[str, object], orders: Optional[Orders] = None,
             globals_: Optional[Dict[str, object]] = None, own_standing: Optional[float] = None,
             asked_to_attack: bool = False) -> dict:
    """What a label decides about one target. situation: field -> value (see schema.FIELDS)."""
    orders = orders or Orders()
    sit = {k: (str(v).lower() if isinstance(v, bool) else str(v)) for k, v in situation.items()}
    unknown = [k for k in sit if k not in schema.FIELDS]
    att = new_attitude()
    if sit.get("stance", "Neutral") == "AtWar" and sit.get("target_faction") != "slave":
        att["at_war"] = True
    trace = []
    for which in ("defend", "invasion"):
        decided = None
        for i, d in enumerate(label.get(which, [])):
            ok, misses = matches(d, sit, orders)
            if not ok:
                continue
            stop = apply(att, d.get("attitude", {}))
            trace.append({"list": which, "entry": i + 1, "note": d.get("note", ""),
                          "applied": dict(d.get("attitude", {})), "stopped": stop})
            if stop:
                decided = i + 1
                break
        if decided is None:
            trace.append({"list": which, "entry": None,
                          "note": "no entry stopped the list" + (": the engine keeps the defaults "
                                                                 "(defend_normal / invade_none) for what no entry "
                                                                 "set" if not any(t["list"] == which for t in trace)
                                                                 else "")})
    g = globals_ or {}
    pri = att["invade_priority"]
    adjusted = None
    if not att["at_war"] and att["invade"] != "invade_none" and sit.get("target_faction") != "slave":
        fs = float(sit.get("faction_standing", 0) or 0)
        gs = float(sit.get("target_global_standing", 0) or 0) if own_standing is None else own_standing
        adjusted = pri + round(fs * _gf(g, "invade_priority_fs_modifier", -400.0)) \
            + round(gs * _gf(g, "invade_priority_gs_modifier", 0.0))
        if asked_to_attack:
            adjusted += _gi(g, "invade_priority_assistance_offset", 200)
        adjusted = max(_gi(g, "invade_priority_min", 50), min(_gi(g, "invade_priority_max", 1000), adjusted))
    return {"attitude": att, "invade_priority_after_globals": adjusted, "trace": trace,
            "ignored_fields": unknown}


# -- a spread of situations ----------------------------------------------------------
GRID = {
    "stance": ("Allied", "Neutral", "AtWar"),
    "frontline_balance": (0.3, 0.8, 1.5, 3.0),
    "military_balance": (0.5, 1.0, 2.0),
    "is_neighbour": (True, False),
    "target_human": (False, True),
    "faction_standing": (-0.6, 0.0, 0.6),
    "difficulty": ("medium", "very_hard"),
    "num_enemies": (0, 2),
}


def situations(fixed: Optional[Dict[str, object]] = None, grid: Optional[Dict[str, Iterable]] = None):
    g = dict(grid or GRID)
    for k in (fixed or {}):
        g.pop(k, None)
    keys = list(g)
    for combo in product(*(g[k] for k in keys)):
        s = dict(zip(keys, combo))
        s.setdefault("production_balance", s.get("military_balance", 1.0))
        s.setdefault("free_strength_balance", s.get("frontline_balance", 1.0))
        s.setdefault("alliance_military_balance", s.get("military_balance", 1.0))
        s.setdefault("military_balance_plus_enemies", s.get("military_balance", 1.0))
        s.setdefault("target_faction_standing", s.get("faction_standing", 0.0))
        s.setdefault("turn_number", 40)
        s.setdefault("num_settlements", 8)
        s.setdefault("rand", 0.5)
        s.setdefault("num_turns_ceasfire", -1)
        s.setdefault("trusted_ally", s.get("stance") == "Allied" and float(s.get("faction_standing", 0)) >= 0.5)
        s.update(fixed or {})
        yield s


def _outcome(r: dict) -> Tuple[str, str, bool, bool]:
    a = r["attitude"]
    return a["invade"], a["defense"], a["want_peace"], a["want_ally"]


def survey(label: dict, orders: Optional[Orders] = None, globals_=None, fixed=None) -> dict:
    """How a label behaves across a spread of situations: invasion and defence types per stance."""
    per = {}
    total = 0
    for s in situations(fixed):
        r = evaluate(label, s, orders, globals_)
        inv, dfn, peace, ally = _outcome(r)
        b = per.setdefault(str(s.get("stance")), {"cases": 0, "invade": {}, "defense": {}, "want_peace": 0,
                                                  "want_ally": 0, "mean_invade_priority": 0.0})
        b["cases"] += 1
        b["invade"][inv] = b["invade"].get(inv, 0) + 1
        b["defense"][dfn] = b["defense"].get(dfn, 0) + 1
        b["want_peace"] += peace
        b["want_ally"] += ally
        b["mean_invade_priority"] += r["attitude"]["invade_priority"]
        total += 1
    for b in per.values():
        b["mean_invade_priority"] = round(b["mean_invade_priority"] / max(1, b["cases"]), 1)
    return {"situations": total, "by_stance": per,
            "how": "Every combination of " + ", ".join(f"{k} {list(v)}" for k, v in GRID.items() if k not in
                                                     (fixed or {})) + "; the other fields follow from these."}


def compare(a: dict, b: dict, orders: Optional[Orders] = None, globals_a=None, globals_b=None,
            fixed=None, limit: int = 25) -> dict:
    """Where two labels decide differently over the same spread of situations."""
    differ, total = [], 0
    groups: Dict[str, int] = {}
    for s in situations(fixed):
        ra, rb = evaluate(a, s, orders, globals_a), evaluate(b, s, orders, globals_b)
        total += 1
        oa, ob = _outcome(ra), _outcome(rb)
        pa, pb = ra["attitude"]["invade_priority"], rb["attitude"]["invade_priority"]
        if oa != ob or pa != pb:
            key = f"{s['stance']}: {oa[0]} -> {ob[0]}" + (f", {oa[1]} -> {ob[1]}" if oa[1] != ob[1] else "")
            groups[key] = groups.get(key, 0) + 1
            if len(differ) < limit:
                differ.append({"situation": s, "a": {"invade": oa[0], "defense": oa[1], "want_peace": oa[2],
                                                     "want_ally": oa[3], "invade_priority": pa},
                               "b": {"invade": ob[0], "defense": ob[1], "want_peace": ob[2], "want_ally": ob[3],
                                     "invade_priority": pb}})
    return {"situations": total, "differ": sum(groups.values()),
            "changes": dict(sorted(groups.items(), key=lambda kv: -kv[1])), "examples": differ}


# -- entries that can never match ------------------------------------------------------------
def _bounds(d: dict, name: str, orders: Orders):
    kind = schema.FIELDS[name][0]
    lo_raw, hi_raw = d.get("min", {}).get(name), d.get("max", {}).get(name)
    lo = _value(kind, lo_raw, orders, "min") if lo_raw is not None else -INF
    hi = _value(kind, hi_raw, orders, "max") if hi_raw is not None else INF
    return lo, hi, lo_raw, hi_raw


def covers(earlier: dict, later: dict, orders: Orders) -> bool:
    """True when every situation the later entry matches, the earlier one matches too."""
    names = (set(earlier.get("min", {})) | set(earlier.get("max", {}))) & set(schema.FIELDS)
    for name in names:
        elo, ehi, elo_raw, ehi_raw = _bounds(earlier, name, orders)
        llo, lhi, llo_raw, lhi_raw = _bounds(later, name, orders)
        if None in (elo, ehi, llo, lhi):
            if (elo_raw, ehi_raw) != (llo_raw, lhi_raw):
                return False
            continue
        if not (elo <= llo and lhi <= ehi):
            return False
    return True


def empty(d: dict, orders: Orders) -> Optional[str]:
    """Why an entry can never match (min above max), or None."""
    for name in (set(d.get("min", {})) | set(d.get("max", {}))) & set(schema.FIELDS):
        lo, hi, lo_raw, hi_raw = _bounds(d, name, orders)
        if None not in (lo, hi) and lo > hi:
            return f"{name}: min {lo_raw} is above max {hi_raw}"
    return None


def shadowed(label: dict, orders: Optional[Orders] = None) -> List[Tuple[str, int, int]]:
    """(list, entry, the earlier entry that hides it), counting from 1."""
    orders = orders or Orders()
    out = []
    for which in ("defend", "invasion"):
        lst = label.get(which, [])
        for j, d in enumerate(lst):
            for i in range(j):
                e = lst[i]
                if e.get("attitude", {}).get("continue", "").lower() == "true" or empty(e, orders):
                    continue
                if covers(e, d, orders):
                    out.append((which, j + 1, i + 1))
                    break
    return out
