"""export_descr_unit.txt with the M2EX/REX additions: dismounting, crowd
spacing, several models per unit (the `soldiers` block), field
replenishment, the new attributes, and the raised limits.

The engine reads a unit as a fixed sequence of lines (unit_db.cpp): each
line is looked for where it is expected, optional ones are skipped when
absent, and a line out of place is not read - when the next expected line
is a required one, the unit fails to load. So the order matters as much as
the words, and this module reads, checks and edits with the engine's order
from the catalogue (scan.py).

Written for this project, from the engine's reader and the REX/M2EX docs
(soldier variation, unit crowd spacing).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc
from . import scan

# lines the engine reads in any order among themselves (one rank in the order)
GROUPS = [
    {"dismount_skeleton", "dismount_model", "dismount_as", "dismount_attack", "dismount_attack_sec",
     "dismount_armour", "dismount_health", "dismount_morale", "dismount_speed", "dismount_stat_pri",
     "dismount_stat_pri_attr", "dismount_stat_sec", "dismount_stat_sec_attr", "mount_health", "mount_armour",
     "mount_speed", "mount_charge"},
    {"ethnicity", "tattoo_colour", "tattoo_color"},
    {"soldier", "soldiers"},
    {"mount", "ship", "engine", "animal", "mounted_engine"},
]
REPEATABLE = {"banner", "officer", "convert", "ethnicity", "mounted_engine", "animal"}
REQUIRED = ["type", "dictionary", "category", "class", "attributes", "formation", "stat_health", "stat_pri",
            "stat_pri_attr", "stat_sec", "stat_sec_attr", "stat_pri_armour", "stat_sec_armour", "stat_heat",
            "stat_ground", "stat_mental", "stat_charge_dist", "stat_fire_delay", "stat_food", "stat_cost",
            "ownership"]
M2EX_NEW = ["dismount_skeleton", "dismount_model", "dismount_as", "dismount_attack", "dismount_attack_sec",
            "dismount_armour", "dismount_health", "dismount_morale", "dismount_speed", "dismount_stat_pri",
            "dismount_stat_sec", "mount_health", "mount_armour", "mount_speed", "mount_charge", "spacing_factor",
            "status_spacing", "fatigue_spacing", "morale_spacing", "replenish_rate", "soldiers", "ethnicity",
            "tattoo_colour", "monster_profile", "monster_effect", "move_speed_mod", "armour_ug_card",
            "armour_ug_info"]
NEW_ATTRIBUTES = ["can_dismount", "stun_immune", "is_knockdown_immune", "resistance_projectiles", "shielded",
                  "immune_arrows", "immune_fire", "life_steal", "enduring_fortitude", "bodyguard_pool",
                  "single_entity", "no_scale", "extremely_hardy"]
# Rome Remastered's unit lines and attributes (Feral's EDU guide, github.com/FeralInteractive/romeremastered):
# voice_indexes picks voice variants of the voice_type; rebalance_statblock starts a second set of the
# lines from soldier to stat_cost, the unit's other balance; general_unit_upgrade takes the event's name
RR_LINES = {"voice_indexes": "voice_type", "rebalance_statblock": None}
RR_ATTRIBUTES = ["infinite_ammo", "inexhaustible", "general_unit_upgrade"]
RR_OFFICERS_MAX = 9
SPACING_LABELS = {
    "status_spacing": ["non-combatant", "winning badly", "winning", "winning slightly", "even", "losing slightly",
                       "losing", "losing badly"],
    "fatigue_spacing": ["fresh", "warmed up", "winded", "tired", "exhausted", "most tired"],
    "morale_spacing": ["berserk", "impetuous", "high", "firm", "shaken", "wavering", "routing"],
}
VANILLA_SPACING = {"spacing_factor": [1.25], "status_spacing": [0.25, 0.5, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75],
                   "fatigue_spacing": [1.0, 1.0, 1.05, 1.1, 1.15, 1.15],
                   "morale_spacing": [0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 1.35]}


@dataclass
class Line:
    key: str
    value: str
    index: int                 # 0-based line in the document
    end: int                   # index after the last line it covers (a soldiers block covers several)


@dataclass
class Unit:
    name: str
    start: int                 # index of the 'type' line
    stop: int                  # index after its last line
    lines: List[Line] = field(default_factory=list)
    soldiers_block: Optional[dict] = None
    #: Rome Remastered: the lines after rebalance_statblock (the unit's second set of stats)
    rebalance: List[Line] = field(default_factory=list)

    def get(self, key: str) -> Optional[Line]:
        for ln in self.lines:
            if ln.key == key:
                return ln
        return None

    def all(self, key: str) -> List[Line]:
        return [ln for ln in self.lines if ln.key == key]

    @property
    def attributes(self) -> List[str]:
        a = self.get("attributes")
        # a quoted word is an argument (Rome Remastered's general_unit_upgrade "marian_reforms"), not an attribute
        return [w.strip() for w in re.split(r"[,\s]+", a.value) if w.strip() and not w.startswith('"')] if a else []

    @property
    def category(self) -> str:
        c = self.get("category")
        return c.value.split()[0] if c and c.value else ""

    def extras(self) -> dict:
        """The M2EX/REX additions this unit uses."""
        d: dict = {}
        for k in M2EX_NEW:
            ln = self.get(k)
            if ln is not None:
                d[k] = ln.value if k != "soldiers" else self.soldiers_block
        new_attrs = [a for a in self.attributes if a in NEW_ATTRIBUTES or a.startswith("hardy_")]
        if new_attrs:
            d["attributes"] = new_attrs
        return d


def _strip(raw: str) -> str:
    return raw.split(";")[0].strip()


def read(doc: TextDoc) -> List[Unit]:
    units: List[Unit] = []
    cur: Optional[Unit] = None
    lines = doc.lines
    overlay = False
    i = 0
    while i < len(lines):
        s = _strip(lines[i])
        if not s:
            i += 1
            continue
        parts = s.split(None, 1)
        key, val = parts[0], (parts[1].strip() if len(parts) > 1 else "")
        if key == "type":
            if cur:
                cur.stop = _last_content(lines, cur.start, i) + 1
            cur = Unit(val, i, i + 1)
            units.append(cur)
            overlay = False
        if cur is None:
            i += 1
            continue
        if overlay:
            cur.rebalance.append(Line(key, val, i, i + 1))
            i += 1
            continue
        if key == "rebalance_statblock":
            overlay = True
        if key == "soldiers":
            j, block = _read_block(lines, i + 1)
            nums = [x.strip() for x in val.replace(",", " ").split()]
            block["numbers"] = nums
            cur.soldiers_block = block
            cur.lines.append(Line(key, val, i, j))
            i = j
            continue
        cur.lines.append(Line(key, val, i, i + 1))
        i += 1
    if cur:
        cur.stop = _last_content(lines, cur.start, len(lines)) + 1
    return units


def _last_content(lines: List[str], start: int, stop: int) -> int:
    k = stop - 1
    while k > start and not _strip(lines[k]):
        k -= 1
    return k


def _read_block(lines: List[str], i: int) -> Tuple[int, dict]:
    """The { } after a soldiers line: skeleton, default { }, armour N { }."""
    block: dict = {"skeleton": None, "default": [], "armour": {}, "ok": True}
    # find the opening brace
    while i < len(lines) and not _strip(lines[i]):
        i += 1
    if i >= len(lines) or not _strip(lines[i]).startswith("{"):
        block["ok"] = False
        return i, block
    text_lines = []
    depth = 0
    j = i
    while j < len(lines):
        s = _strip(lines[j])
        text_lines.append(s)
        depth += s.count("{") - s.count("}")
        j += 1
        if depth <= 0:
            break
    body = " ".join(text_lines)
    body = body[body.find("{") + 1: body.rfind("}")]
    m = re.search(r"\bskeleton\s+([\w\- ]+?)(?=\s+(?:default|armour)\b|\s*$)", body)
    if m:
        block["skeleton"] = m.group(1).strip()
    for name, inner in re.findall(r"\b(default|armour\s+\d+)\s*\{([^}]*)\}", body):
        models = [w for w in inner.replace(",", " ").split() if w]
        if name == "default":
            block["default"] = models
        else:
            block["armour"][int(name.split()[1])] = models
    if depth > 0:
        block["ok"] = False
    return j, block


# ---------------------------------------------------------------------------

def _order(game: str, engine_source: Optional[str] = None) -> Dict[str, int]:
    cat = scan.load(engine_source)
    seq = cat["edu"].get(game, cat["edu"].get("m2ex"))["line_order"]
    rank: Dict[str, int] = {}
    r = 0
    for k in seq:
        grp = next((g for g in GROUPS if k in g), None)
        if grp and any(x in rank for x in grp):
            rank[k] = next(rank[x] for x in grp if x in rank)
            continue
        rank[k] = r
        r += 1
    for k in ("dismount_stat_pri_attr", "dismount_stat_sec_attr"):
        rank.setdefault(k, rank.get("dismount_skeleton", 0))
    return rank


def known_attributes(game: str, engine_source: Optional[str] = None) -> Tuple[List[str], List[str]]:
    cat = scan.load(engine_source)
    e = cat["edu"].get(game, cat["edu"]["m2ex"])
    return list(e["attributes"]), list(e["ignored_attributes"])


def limits(game: str, engine_source: Optional[str] = None) -> dict:
    cat = scan.load(engine_source)
    return dict(cat["edu"].get(game, cat["edu"]["m2ex"])["limits"])


def check_units(units: List[Unit], game: str, models: Optional[set] = None, unit_names: Optional[set] = None,
                horse_rework: bool = True, mounts: Optional[Dict[str, str]] = None,
                engine_source: Optional[str] = None, ethnicities: Optional[set] = None,
                rr: bool = False) -> List[dict]:
    """Findings for the M2EX/REX unit lines. models: battle model names the game will load (lower case);
    unit_names: every unit type; mounts: mount name -> class (horse, camel, elephant...).
    rr: the file is Rome Remastered's, whose own lines and attributes are read as RR reads them."""
    rank = _order(game, engine_source)
    attrs, ignored = known_attributes(game, engine_source)
    lim = limits(game, engine_source)
    if rr:
        for k, after in RR_LINES.items():
            if after and after in rank:
                rank[k] = rank[after]
        attrs = attrs + [a for a in RR_ATTRIBUTES if a not in attrs]
        lim["officers_max"] = RR_OFFICERS_MAX + 1
        ethnicities = None          # RR's ethnicity lines name its own ethnicities, not descr_ethnicities_ex.txt's
    cat = scan.load(engine_source)
    counts = cat["edu"].get(game, cat["edu"]["m2ex"]).get("spacing_counts") or {}
    out: List[dict] = []

    def add(code, sev, msg, u: Unit, ln: Optional[Line] = None):
        out.append({"code": "ex." + code, "severity": sev, "message": f"{u.name}: {msg}",
                    "line": (ln.index if ln else u.start) + 1, "unit": u.name})

    names_lower = {n.lower() for n in (unit_names or ())}
    # A required line is reported missing only where most units of the file have it: an excerpt or a test
    # file that leaves the stat lines out everywhere is not one the engine would read anyway.
    have_count = {k: sum(1 for u in units if u.get(k) is not None) for k in REQUIRED}
    expected = {k for k, n in have_count.items() if len(units) >= 10 and n * 10 >= len(units) * 9}
    for u in units:
        # order and unknown lines
        last = -1
        last_key = ""
        for ln in u.lines:
            if ln.key in RR_LINES and not rr:
                add("unit_line_rr", "error", f"{ln.key} is a Rome Remastered line; {game.upper()} doesn't read it, "
                    "so it stops at it and the lines after it are not read"
                    + (" (the second stat block after it is RR's other balance)." if ln.key == "rebalance_statblock"
                       else "."), u, ln)
                continue
            if ln.key == "rebalance_statblock":
                continue
            if ln.key not in rank:
                near = difflib.get_close_matches(ln.key, list(rank), n=1, cutoff=0.75)
                add("unit_line_unknown", "error", f"{ln.key} is not a unit line the engine reads; it stops at it, "
                    "so the lines after it are not read and the unit fails if a required one follows."
                    + (f" Did you mean {near[0]}?" if near else ""), u, ln)
                continue
            r = rank[ln.key]
            if r < last and not (ln.key in REPEATABLE and ln.key == last_key):
                add("unit_line_order", "error", f"{ln.key} comes after {last_key}, but the engine reads it "
                    f"before; it is not read where it stands (and a required line out of place fails the unit).",
                    u, ln)
            else:
                last, last_key = r, ln.key
        if rr and u.rebalance:
            for ln in u.rebalance:
                if ln.key not in rank:
                    add("unit_line_unknown", "error", f"{ln.key} (in the rebalance_statblock) is not a unit line "
                        "the game reads.", u, ln)
            got = {ln.key for ln in u.rebalance}
            missing = [k for k in ("soldier", "stat_pri", "stat_sec", "stat_cost") if k not in got]
            if missing:
                add("rebalance_incomplete", "warning", f"the rebalance_statblock has no {', '.join(missing)} line; "
                    "it is read as a whole second set from soldier to stat_cost.", u, u.get("rebalance_statblock"))
        have = {ln.key for ln in u.lines}
        for k in REQUIRED:
            if k in expected and k not in have:
                add("unit_line_missing", "error", f"no {k} line; the engine refuses the unit.", u)
        if "soldier" not in have and "soldiers" not in have:
            add("unit_line_missing", "error", "no soldier line or soldiers block; the engine refuses the unit.", u)
        # soldiers block
        if u.soldiers_block is not None:
            sb = u.soldiers_block
            ln = u.get("soldiers")
            if "soldier" in have:
                add("soldiers_and_soldier", "error", "has both a soldiers block and a soldier line; the engine "
                    "reads whichever comes first and fails on the other.", u, ln)
            if "armour_ug_models" in have or "armour_ug_levels" in have:
                add("soldiers_and_armour_ug", "error", "a soldiers block replaces armour_ug_levels and "
                    "armour_ug_models; with both, the engine fails the unit.", u, u.get("armour_ug_models") or ln)
            if not sb.get("ok"):
                add("soldiers_block_broken", "error", "the soldiers block's braces don't close.", u, ln)
            if not sb.get("skeleton"):
                add("soldiers_no_skeleton", "error", "the soldiers block has no skeleton line; it is required "
                    "and the engine fails the unit.", u, ln)
            if not sb.get("default"):
                add("soldiers_no_default", "error", "the soldiers block has no default { } pool.", u, ln)
            if models is not None:
                for m in [sb.get("skeleton")] + sb.get("default", []) + \
                        [x for v in sb.get("armour", {}).values() for x in v]:
                    if m and m.lower() not in models:
                        add("soldiers_model_unknown", "error", f"soldiers block names model {m}, which the "
                            "battle models the game loads don't have.", u, ln)
            count = sb.get("numbers", [None])[0] if sb.get("numbers") else None
            _soldier_count(add, u, ln, count, lim)
        sl = u.get("soldier")
        if sl:
            parts = [p.strip() for p in sl.value.split(",")]
            _soldier_count(add, u, sl, parts[1] if len(parts) > 1 else None, lim)
        offs = u.all("officer")
        omax = lim.get("officers_max")
        if omax and len(offs) > omax - 1:
            add("unit_officers", "warning", f"{len(offs)} officers; the engine keeps {omax - 1} (one slot is the "
                "general's) and ignores the rest (limit from the release notes).", u, offs[-1])
        hl = u.get("stat_health")
        if hl:
            hmax = lim.get("stat_health_max")
            for w in re.split(r"[,\s]+", hl.value)[:2]:
                if w.lstrip("-").isdigit() and hmax and int(w) > hmax:
                    add("unit_health_limit", "warning", f"stat_health {w} is above {hmax}; the engine clamps it.",
                        u, hl)
        # attributes
        al = u.get("attributes")
        for a in u.attributes:
            if a in ignored:
                add("attribute_ignored", "note", f"attribute {a} is accepted and ignored (Realistic Projectiles "
                    "tags were removed on 04/11).", u, al)
            elif a.startswith("hardy_"):
                n = a[6:]
                if not n.isdigit() or int(n) > (lim.get("hardy_max") or 123):
                    add("attribute_hardy", "error", f"{a}: the engine takes hardy_0 to hardy_{lim.get('hardy_max')} "
                        "and refuses the unit otherwise.", u, al)
            elif a not in attrs:
                near = difflib.get_close_matches(a, attrs, n=1, cutoff=0.8)
                # no "did you mean" when the unit already has that word (SS gives Peasants both is_peasant and
                # its own "peasant"), or when the near word means the opposite (start_skirmishing is not a slip
                # for start_not_skirmishing: following that advice would turn skirmishing off)
                if near and (near[0] in u.attributes or _opposite(a, near[0])):
                    near = []
                if near:
                    add("attribute_typo", "warning", f"attribute {a} is not one the engine acts on; did you mean "
                        f"{near[0]}? As written it is kept as a name only.", u, al)
                else:
                    add("attribute_unknown", "note", f"attribute {a} is the mod's own: the engine acts on nothing "
                        "for it, but scripts and conditions can test it.", u, al)
        # crowd spacing
        for k, n in counts.items():
            ln = u.get(k)
            if ln:
                vals = ln.value.replace(",", " ").split()
                if len(vals) != n:
                    add("spacing_count", "error", f"{k} takes {n} values ({', '.join(SPACING_LABELS.get(k, []))}), "
                        f"has {len(vals)}.", u, ln)
                bad = [v for v in vals if not _is_num(v)]
                if bad:
                    add("spacing_value", "error", f"{k}: {', '.join(bad)} not numbers.", u, ln)
        sf = u.get("spacing_factor")
        if sf and (not _is_num(sf.value.split()[0] if sf.value else "") or float(sf.value.split()[0]) < 0):
            add("spacing_value", "error", "spacing_factor takes a number of 0 or more.", u, sf)
        rep = u.get("replenish_rate")
        if rep:
            lo, hi = lim.get("replenish_rate", [0, 100])
            v = rep.value.split()[0] if rep.value else ""
            if not _is_num(v):
                add("replenish_rate", "error", "replenish_rate takes a percentage, 0 to 100.", u, rep)
            elif not lo <= float(v) <= hi:
                add("replenish_rate", "warning", f"replenish_rate {v} is outside {lo:g}-{hi:g}; the engine "
                    "clamps it.", u, rep)
        # dismounting
        dis = [ln for ln in u.lines if ln.key.startswith("dismount_") or ln.key.startswith("mount_")
               and ln.key != "mount_effect"]
        marked = "can_dismount" in u.attributes
        if game == "m2ex":
            if dis and not marked:
                add("dismount_not_marked", "warning", "has dismount lines but no can_dismount attribute; in a mod "
                    "only units marked can_dismount get an on-foot twin, so these lines do nothing.", u, dis[0])
            if marked:
                if u.category != "cavalry":
                    add("dismount_not_cavalry", "warning", f"can_dismount on a {u.category or '?'} unit; only "
                        "cavalry on a horse dismounts.", u, al)
                mt = u.get("mount")
                if not mt:
                    add("dismount_no_mount", "warning", "can_dismount but no mount line; only cavalry on a horse "
                        "dismounts.", u, al)
                elif mounts is not None:
                    cls = mounts.get(mt.value.strip().lower())
                    if cls and cls != "horse":
                        add("dismount_not_horse", "warning", f"can_dismount, but its mount {mt.value} is a {cls}; "
                            "only horses dismount.", u, mt)
                if not horse_rework:
                    add("dismount_switched_off", "note", "can_dismount, but descr_caps_ex.txt sets horse_rework 0, "
                        "so nothing dismounts in this mod.", u, al)
        elif dis:
            add("dismount_other_game", "warning", "dismount lines are read only by M2EX; REX's reader stops at "
                "them.", u, dis[0])
        dm = u.get("dismount_model")
        if dm and models is not None and dm.value.strip().lower() not in models:
            add("dismount_model_unknown", "error", f"dismount_model {dm.value} is not among the battle models the "
                "game loads; the unit gets no on-foot twin.", u, dm)
        da = u.get("dismount_as")
        if da and unit_names is not None and da.value.strip().lower() not in names_lower:
            add("dismount_as_unknown", "error", f"dismount_as {da.value} is not a unit type in this mod.", u, da)
        for which in ("pri", "sec"):
            st = u.get(f"dismount_stat_{which}")
            if st and not u.get(f"dismount_stat_{which}_attr"):
                add("dismount_stat_attr", "error", f"dismount_stat_{which} must be followed by "
                    f"dismount_stat_{which}_attr; the engine fails the unit without it.", u, st)
        # ethnicity
        if ethnicities is not None:
            for ln in u.all("ethnicity"):
                for name in re.split(r"[,\s]+", ln.value):
                    if name and not _is_num(name) and name.lower() not in ethnicities and name.lower() not in \
                            ("default", "primary_only"):
                        add("ethnicity_unknown", "warning", f"ethnicity {name} is not in descr_ethnicities_ex.txt.",
                            u, ln)
    return out


def _soldier_count(add, u, ln, count, lim):
    if count is None:
        return
    try:
        n = int(str(count).strip())
    except ValueError:
        add("unit_soldiers", "error", f"soldier count {count!r} is not a number.", u, ln)
        return
    smax, smin = lim.get("soldiers_max"), lim.get("soldiers_min", 1)
    if smax and n > smax or n < smin:
        add("unit_soldiers", "warning", f"{n} soldiers is outside {smin}-{smax}; the engine clamps the count "
            "(limit from the release notes).", u, ln)


def _is_num(s: str) -> bool:
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# editing

def _unit(units: List[Unit], name: str) -> Unit:
    for u in units:
        if u.name == name:
            return u
    low = name.lower()
    for u in units:
        if u.name.lower() == low:
            return u
    near = difflib.get_close_matches(name, [u.name for u in units], n=3, cutoff=0.6)
    raise ValueError(f"no unit {name!r}" + (f"; did you mean {', '.join(near)}?" if near else ""))


def _indent_of(doc: TextDoc, u: Unit) -> Tuple[str, int]:
    """The gap between key and value the unit's lines use (tabs or spaces), and the key column width."""
    for ln in u.lines:
        raw = doc.lines[ln.index]
        m = re.match(r"^(\s*)(\w+)(\s+)\S", raw)
        if m and ln.key not in ("type",):
            return m.group(3), len(m.group(2)) + len(m.group(3))
    return "\t\t", 0


def _fmt_line(doc: TextDoc, u: Unit, key: str, value: str) -> str:
    gap, width = _indent_of(doc, u)
    if "\t" in gap:
        return f"{key}{gap if len(key) < 16 else chr(9)}{value}"
    return f"{key.ljust(max(width - 1, len(key)))} {value}"


def _insert_at(u: Unit, key: str, rank: Dict[str, int]) -> int:
    """Where a new line goes: after the last line the engine reads before it."""
    r = rank[key]
    pos = u.start + 1
    for ln in u.lines:
        if ln.key in rank and rank[ln.key] <= r:
            pos = ln.end
    return pos


def apply_ops(doc: TextDoc, ops: List[dict], game: str, engine_source: Optional[str] = None,
              force: bool = False) -> List[str]:
    """Edit units in doc. Operations:
        {"op": "set", "unit": U, "key": K, "value": V}          a line (added where the engine expects it)
        {"op": "remove", "unit": U, "key": K}
        {"op": "add_attribute" | "remove_attribute", "unit": U, "attribute": A}
        {"op": "spacing", "unit": U, "spacing_factor": 0.5, "status_spacing": [...8], ...}  (vanilla fills gaps)
        {"op": "dismount", "unit": U, "model": M | "skeleton": S, "as": FOOT_UNIT, "attack": [a, c],
         "armour": [a, d, s], "health": h, "morale": m, "speed": s}   marks can_dismount too
        {"op": "soldiers", "unit": U, "skeleton": S, "default": [models], "armour": {"1": [...]}}
            turns the soldier line (and armour_ug lines) into a soldiers block
        {"op": "replenish", "unit": U, "rate": 0-100}
    """
    rank = _order(game, engine_source)
    said: List[str] = []
    for op in ops:
        units = read(doc)
        kind = op.get("op")
        u = _unit(units, op["unit"])
        if kind == "set":
            key, value = op["key"], str(op["value"])
            if key not in rank and not force:
                near = difflib.get_close_matches(key, list(rank), n=3, cutoff=0.6)
                raise ValueError(f"{key} is not a unit line the engine reads" +
                                 (f"; did you mean {', '.join(near)}?" if near else ""))
            if key == "soldiers":
                raise ValueError("use the soldiers operation for the soldiers block")
            ln = u.get(key)
            if ln:
                doc.set(ln.index, _keep_indent(doc.lines[ln.index], key, value))
                said.append(f"{u.name}: {key} {ln.value} -> {value}")
            else:
                doc.insert(_insert_at(u, key, rank), [_fmt_line(doc, u, key, value)])
                said.append(f"{u.name}: {key} {value} added")
        elif kind == "remove":
            key = op["key"]
            if key in REQUIRED and not force:
                raise ValueError(f"{key} is required; the engine refuses a unit without it")
            lns = u.all(key)
            if not lns:
                said.append(f"{u.name}: no {key} line")
                continue
            for ln in reversed(lns):
                doc.delete(ln.index, ln.end)
            said.append(f"{u.name}: {key} removed")
        elif kind in ("add_attribute", "remove_attribute"):
            a = op["attribute"]
            al = u.get("attributes")
            if al is None:
                raise ValueError(f"{u.name} has no attributes line")
            cur = u.attributes
            if kind == "add_attribute":
                if a in cur:
                    said.append(f"{u.name}: already {a}")
                    continue
                attrs, _ig = known_attributes(game, engine_source)
                if a not in attrs and not a.startswith("hardy_") and not force:
                    raise ValueError(f"{a} is not an attribute the engine acts on (force to add it anyway)")
                cur = cur + [a]
            else:
                if a not in cur:
                    said.append(f"{u.name}: no attribute {a}")
                    continue
                cur = [x for x in cur if x != a]
            doc.set(al.index, _keep_indent(doc.lines[al.index], "attributes", ", ".join(cur)))
            said.append(f"{u.name}: attribute {a} {'added' if kind == 'add_attribute' else 'removed'}")
        elif kind == "spacing":
            sub = []
            for k in ("spacing_factor", "status_spacing", "fatigue_spacing", "morale_spacing"):
                if k in op:
                    v = op[k]
                    vals = v if isinstance(v, list) else [v]
                    need = len(VANILLA_SPACING[k])
                    if len(vals) != need:
                        raise ValueError(f"{k} takes {need} values")
                    sub.append({"op": "set", "unit": u.name, "key": k, "value": " ".join(_g(x) for x in vals)})
            said += apply_ops(doc, sub, game, engine_source, force)
        elif kind == "replenish":
            r = float(op["rate"])
            if not 0 <= r <= 100:
                raise ValueError("replenish rate is a percentage, 0 to 100")
            said += apply_ops(doc, [{"op": "set", "unit": u.name, "key": "replenish_rate", "value": _g(r)}],
                              game, engine_source, force)
        elif kind == "dismount":
            if game != "m2ex" and not force:
                raise ValueError("dismounting is read only by M2EX")
            if u.category != "cavalry" and not force:
                raise ValueError(f"{u.name} is {u.category or 'not cavalry'}; only cavalry on a horse dismounts")
            sub: List[dict] = [{"op": "add_attribute", "unit": u.name, "attribute": "can_dismount"}]
            mapping = [("model", "dismount_model"), ("skeleton", "dismount_skeleton"), ("as", "dismount_as"),
                       ("attack", "dismount_attack"), ("attack_sec", "dismount_attack_sec"),
                       ("armour", "dismount_armour"), ("health", "dismount_health"), ("morale", "dismount_morale"),
                       ("speed", "dismount_speed")]
            for src, key in mapping:
                if src in op:
                    v = op[src]
                    sub.append({"op": "set", "unit": u.name, "key": key,
                                "value": ", ".join(_g(x) for x in v) if isinstance(v, list) else str(v)})
            said += apply_ops(doc, sub, game, engine_source, force)
        elif kind == "soldiers":
            said += _to_soldiers_block(doc, u, op, rank)
        else:
            raise ValueError(f"unknown unit operation {kind!r}")
    return said


def _g(x) -> str:
    return f"{x:g}" if isinstance(x, float) else str(x)


def _keep_indent(raw: str, key: str, value: str) -> str:
    m = re.match(r"^(\s*)(\w+)(\s+)([^;]*?)(\s*;.*)?$", raw)
    if not m:
        return f"{key} {value}"
    return f"{m.group(1)}{key}{m.group(3)}{value}{m.group(5) or ''}"


def _to_soldiers_block(doc: TextDoc, u: Unit, op: dict, rank) -> List[str]:
    sl = u.get("soldier")
    sb = u.get("soldiers")
    if sb is not None:
        numbers = u.soldiers_block.get("numbers", [])
        start, end = sb.index, sb.end
    elif sl is not None:
        parts = [p.strip() for p in sl.value.split(",")]
        numbers = parts[1:]
        start, end = sl.index, sl.end
        default = [parts[0]]
    else:
        raise ValueError(f"{u.name} has no soldier line")
    skeleton = op.get("skeleton") or (sl.value.split(",")[0].strip() if sl else u.soldiers_block.get("skeleton"))
    default = op.get("default") or (u.soldiers_block or {}).get("default") or default
    armour = {int(k): v for k, v in (op.get("armour") or {}).items()}
    # carry armour_ug_models over as pools, one model each
    ugm, ugl = u.get("armour_ug_models"), u.get("armour_ug_levels")
    removed = []
    if ugm and not armour:
        ms = [x.strip() for x in ugm.value.replace(",", " ").split()]
        for i, m in enumerate(ms[1:], 1):
            armour[i] = [m]
    numbers = numbers if "count" not in op else [str(op["count"])] + list(numbers[1:])
    lead = re.match(r"^\s*", doc.lines[start]).group(0)
    inner = lead + "\t"
    block = [f"{lead}soldiers\t\t {', '.join(numbers)}", f"{lead}{{", f"{inner}skeleton  {skeleton}",
             f"{inner}default  {{ {'  '.join(default)} }}"]
    for k in sorted(armour):
        block.append(f"{inner}armour {k} {{ {'  '.join(armour[k])} }}")
    block.append(f"{lead}}}")
    # delete armour_ug_levels/models lines first (they come after), then replace the soldier line
    for ln in sorted([x for x in (ugm, ugl) if x is not None], key=lambda x: -x.index):
        doc.delete(ln.index, ln.end)
        removed.append(ln.key)
    doc.replace_span(start, end, block)
    return [f"{u.name}: soldiers block with skeleton {skeleton}, {len(default)} default model(s)"
            + (f", armour pools {', '.join(str(k) for k in sorted(armour))}" if armour else "")
            + (f"; removed {', '.join(removed)}" if removed else "")]


def summary(units: List[Unit], game: str) -> dict:
    """How much of the M2EX/REX additions the file uses."""
    uses: Dict[str, List[str]] = {}
    for u in units:
        for k in u.extras():
            uses.setdefault(k, []).append(u.name)
    return {"units": len(units), "using_additions": sum(bool(u.extras()) for u in units),
            "by_feature": {k: {"count": len(v), "first": v[:8]} for k, v in sorted(uses.items())}}


def _opposite(word: str, near: str) -> bool:
    """True when near is word with a negation added or taken away (start_skirmishing / start_not_skirmishing)."""
    for neg in ("not_", "no_", "non_", "dont_", "cant_"):
        if near.replace(neg, "", 1) == word or word.replace(neg, "", 1) == near:
            return True
    return False
