"""The game files the simulator reads beyond descr_strat.txt, descr_regions.txt,
map_regions.tga and export_descr_unit.txt.

Each reader takes what the model uses and skips the rest. A file that is
missing returns an empty result, and the world records that in its
assumptions. Both games: where M2EX and REX write a file differently, the
difference is noted on the function.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Set, Tuple

from ..formats.text import clean_lines


class Frozen:
    """Read-only data the runs of a batch share: copying a world doesn't copy it."""

    def __deepcopy__(self, memo):
        return self


# -- descr_sm_factions.txt ----------------------------------------------------------
@dataclass
class FactionInfo(Frozen):
    name: str
    culture: str = ""
    religion: str = ""
    special: str = ""                       # papal_faction, slave_faction
    attributes: Dict[str, str] = field(default_factory=dict)   # spawned_on_event, shadowing X, spawned_by X ...
    horde: Dict[str, int] = field(default_factory=dict)        # horde_min_units ... without the horde_ prefix
    horde_units: List[str] = field(default_factory=list)
    prefers_naval: bool = False
    can_have_princess: bool = True
    has_family_tree: bool = True


# Rome Remastered's horde keys, as the horde_ lines' names
_RR_HORDE = {"min horde units": "min_units", "max horde units": "max_units",
             "horde unit reduction per horde": "max_units_reduction_every_horde",
             "population to horde units": "unit_per_settlement_population",
             "min named characters": "min_named_characters", "max horde unit army percent": "max_percent_army_stack"}


def _parse_sm_factions_rr(text: str) -> Dict[str, FactionInfo]:
    from ..formats import feraljson as fj
    try:
        data = fj.loads(text)
    except fj.FeralJsonError:
        return {}
    block = fj.get(data, "factions")
    out: Dict[str, FactionInfo] = {}
    if not isinstance(block, dict):
        return out
    for name, e in block.items():
        if not isinstance(e, dict):
            continue
        f = FactionInfo(name=str(name).lower(), culture=str(e.get("culture", "")).lower(),
                        religion=str(e.get("default religion", "")).lower())
        if e.get("shadow faction"):
            f.attributes["shadowing"] = str(e["shadow faction"]).lower()
        horde = e.get("horde")
        if isinstance(horde, dict):
            for k, v in horde.items():
                if k in _RR_HORDE and isinstance(v, (int, float)):
                    f.horde[_RR_HORDE[k]] = int(v)
            f.horde_units = [str(u) for u in horde.get("horde units", []) if isinstance(u, str)]
            per = horde.get("horde unit disband per settlement")
            if isinstance(per, list) and per and isinstance(per[0], (int, float)):
                # the share disbanded on the first settlement taken; the simulator models one share
                f.horde["disband_percent_on_settlement_capture"] = int(per[0])
        f.prefers_naval = bool(e.get("prefer naval invasions", False))
        f.has_family_tree = bool(e.get("allow reproduction", True))
        if name == "slave":
            f.special = "slave_faction"
        out[f.name] = f
    return out


def parse_sm_factions(text: str) -> Dict[str, FactionInfo]:
    """M2EX: "faction england, spawned_on_event", religion, special_faction_type.
    REX: "faction romans_julii", no religion line. Horde lines are the same.
    Rome Remastered: the JSON file (_parse_sm_factions_rr)."""
    from ..formats import feraljson
    if feraljson.looks_like(text):
        return _parse_sm_factions_rr(text)
    out: Dict[str, FactionInfo] = {}
    cur: Optional[FactionInfo] = None
    for _n, s in clean_lines(text):
        parts = s.split(None, 1)
        key = parts[0].lower()
        val = parts[1].strip() if len(parts) > 1 else ""
        if key == "faction":
            name, _, rest = val.partition(",")
            cur = FactionInfo(name=name.strip().lower())
            for attr in rest.split(","):
                w = attr.split()
                if w:
                    cur.attributes[w[0].lower()] = w[1].lower() if len(w) > 1 else ""
            out[cur.name] = cur
        elif cur is None:
            continue
        elif key == "culture":
            cur.culture = val.lower()
        elif key == "religion":
            cur.religion = val.lower()
        elif key == "special_faction_type":
            cur.special = val.lower()
        elif key == "horde_unit":
            cur.horde_units.append(val)
        elif key.startswith("horde_"):
            try:
                cur.horde[key[6:]] = int(float(val.split()[0]))
            except (ValueError, IndexError):
                pass
        elif key == "prefers_naval_invasions":
            cur.prefers_naval = val.lower().startswith("y")
        elif key == "can_have_princess":
            cur.can_have_princess = val.lower().startswith("y")
        elif key == "has_family_tree":
            cur.has_family_tree = val.lower().startswith("y")
    return out


# -- descr_religions.txt and descr_regions religions lines -----------------------------
def parse_religions(text: str) -> List[str]:
    """M2EX's descr_religions.txt: the names inside "religions { ... }"."""
    m = re.search(r"religions\s*\{([^}]*)\}", "\n".join(s for _n, s in clean_lines(text)), re.I)
    return [w.lower() for w in m.group(1).split()] if m else []


def parse_region_religions(line: Optional[str]) -> Dict[str, float]:
    """"religions { catholic 80 orthodox 10 }" -> shares that add up to 1."""
    if not line:
        return {}
    m = re.search(r"\{([^}]*)\}", line)
    words = (m.group(1) if m else line.split(None, 1)[-1]).split()
    out: Dict[str, float] = {}
    for name, num in zip(words[::2], words[1::2]):
        try:
            out[name.lower()] = max(0.0, float(num))
        except ValueError:
            pass
    total = sum(out.values())
    return {k: v / total for k, v in out.items() if v > 0} if total > 0 else {}


# -- descr_campaign_db.xml -----------------------------------------------------------
def parse_campaign_db(text: str) -> Dict[str, object]:
    """M2EX's descr_campaign_db.xml flattened to "section.key" -> value (int,
    float, bool or str, from the uint/int/float/bool/string attribute)."""
    out: Dict[str, object] = {}
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return out
    for section in root:
        for item in section:
            for kind, raw in item.attrib.items():
                if kind in ("uint", "int"):
                    try:
                        out[f"{section.tag}.{item.tag}"] = int(raw)
                    except ValueError:
                        pass
                elif kind == "float":
                    try:
                        out[f"{section.tag}.{item.tag}"] = float(raw)
                    except ValueError:
                        pass
                elif kind == "bool":
                    out[f"{section.tag}.{item.tag}"] = raw.strip().lower() == "true"
                else:
                    out[f"{section.tag}.{item.tag}"] = raw
                break
    return out


# -- export_descr_character_traits.txt --------------------------------------------------
#: trait effects the model uses, and the attribute each one feeds
EFFECT_ATTRS = {
    "command": "command", "cavalrycommand": "command", "infantrycommand": "command", "navalcommand": "naval",
    "management": "management", "finance": "management", "taxcollection": "management", "trading": "trade",
    "law": "law", "unrest": "unrest", "squalor": "squalor", "localpopularity": "law",
    "loyalty": "loyalty", "influence": "influence", "authority": "influence", "chivalry": "chivalry",
    "dread": "dread", "piety": "piety", "subterfuge": "subterfuge", "charm": "charm",
    "fertility": "fertility", "health": "health", "hitpoints": "health", "troopmorale": "morale",
}


@dataclass
class TraitDef(Frozen):
    name: str
    levels: List[Tuple[int, Dict[str, int]]] = field(default_factory=list)   # (threshold, attribute -> amount)

    def effects(self, points: int) -> Dict[str, int]:
        best: Dict[str, int] = {}
        for threshold, eff in self.levels:
            if points >= threshold:
                best = eff
        return best


def parse_traits(text: str) -> Dict[str, TraitDef]:
    """The Trait blocks (both games write them the same way). Triggers are not read."""
    out: Dict[str, TraitDef] = {}
    cur: Optional[TraitDef] = None
    level: Optional[Dict[str, int]] = None
    for _n, s in clean_lines(text):
        parts = s.split()
        key = parts[0].lower()
        if key == "trait" and len(parts) > 1:
            cur = TraitDef(parts[1])
            out[parts[1].lower()] = cur
            level = None
        elif key == "trigger":
            cur = level = None
        elif cur is None:
            continue
        elif key == "level":
            level = {}
            cur.levels.append((1, level))
        elif key == "threshold" and level is not None and len(parts) > 1:
            try:
                cur.levels[-1] = (int(float(parts[1])), level)
            except ValueError:
                pass
        elif key == "effect" and level is not None and len(parts) > 2:
            attr = EFFECT_ATTRS.get(parts[1].lower())
            if attr:
                try:
                    level[attr] = level.get(attr, 0) + int(float(parts[2]))
                except ValueError:
                    pass
    return out


def parse_character_traits(line: str) -> Dict[str, int]:
    """descr_strat's "traits GoodCommander 2 , BattleDread 1" -> {trait: points}."""
    out: Dict[str, int] = {}
    for chunk in line.split(","):
        w = chunk.split()
        if len(w) >= 2:
            try:
                out[w[0].lower()] = int(float(w[1]))
            except ValueError:
                pass
    return out


# -- export_descr_buildings.txt ---------------------------------------------------------
@dataclass
class Capability(Frozen):
    key: str
    amount: float = 0.0
    target: str = ""                    # unit type for recruit lines, agent kind, religion
    pool: Tuple[float, float, float] = (1.0, 0.0, 1.0)     # recruit_pool: initial, replenish, max
    requires: str = ""


@dataclass
class BuildingLevel(Frozen):
    chain: str
    name: str
    index: int
    kind: str = ""                      # "city", "castle" or "" (both)
    requires: str = ""
    settlement_min: str = ""
    cost: int = 0
    turns: int = 1
    caps: List[Capability] = field(default_factory=list)


@dataclass
class BuildingChain(Frozen):
    name: str
    levels: List[BuildingLevel] = field(default_factory=list)


_REQ = re.compile(r"\brequires\b(.*)$", re.I)


def _cap_line(s: str) -> Optional[Capability]:
    req = ""
    m = _REQ.search(s)
    if m:
        req, s = m.group(1).strip(), s[:m.start()]
    m = re.match(r'(recruit_pool|recruit)\s+"([^"]+)"\s*(.*)$', s.strip(), re.I)
    if m:
        nums = []
        for w in m.group(3).split():
            try:
                nums.append(float(w))
            except ValueError:
                break
        if m.group(1).lower() == "recruit_pool" and len(nums) >= 3:
            pool = (nums[0], nums[1], nums[2])
        else:                                   # REX: recruit "unit" exp; no pools
            pool = (1.0, 1.0, 1.0)
        return Capability("recruit", 1.0, m.group(2), pool, req)
    w = s.split()
    if not w:
        return None
    key = w[0].lower()
    if key in ("agent", "agent_limit") and len(w) > 1:
        amount = 1.0
        for x in w[2:]:
            try:
                amount = float(x)
                break
            except ValueError:
                continue
        return Capability(key, amount, w[1].lower().rstrip(","), requires=req)
    if key == "religion" and len(w) > 2:
        try:
            return Capability(key, float(w[2]), w[1].lower(), requires=req)
        except ValueError:
            return None
    nums = [x for x in w[1:] if re.fullmatch(r"-?\d+(\.\d+)?", x)]
    if nums:
        return Capability(key, float(nums[0]), requires=req)
    return Capability(key, 1.0, requires=req)


def parse_buildings(text: str) -> Dict[str, BuildingChain]:
    """Chains with their levels in order: cost, turns, settlement_min, city or
    castle, requires, and the capabilities. M2EX recruits with recruit_pool and
    pools, REX with recruit and none."""
    chains: Dict[str, BuildingChain] = {}
    lines = clean_lines(text)
    i, n = 0, len(lines)
    chain: Optional[BuildingChain] = None
    names: List[str] = []
    level: Optional[BuildingLevel] = None
    depth = 0
    in_caps = False
    cap_depth = 0
    while i < n:
        _ln, s = lines[i]
        i += 1
        st = s.strip()
        low = st.lower()
        if depth == 0:
            m = re.match(r"building\s+(\w+)", st, re.I)
            if m:
                chain = BuildingChain(m.group(1).lower())
                chains[chain.name] = chain
                names, level = [], None
            if "{" in st:
                depth += st.count("{") - st.count("}")
            continue
        opens, closes = st.count("{"), st.count("}")
        if chain is not None:
            if low.startswith("levels") and not names:
                names = [x.lower() for x in st.split()[1:]]
            elif names and st.split() and st.split()[0].lower() in names and depth == 2 and not in_caps:
                w = st.split()
                kind = w[1].lower() if len(w) > 1 and w[1].lower() in ("city", "castle") else ""
                m = _REQ.search(st)
                level = BuildingLevel(chain.name, w[0].lower(), names.index(w[0].lower()), kind,
                                      m.group(1).strip() if m else "")
                chain.levels.append(level)
            elif level is not None and low.startswith("capability"):
                in_caps, cap_depth = True, depth
            elif level is not None and in_caps and st not in ("{", "}") and not st.startswith(("{", "}")):
                cap = _cap_line(st)
                if cap:
                    level.caps.append(cap)
            elif level is not None and not in_caps:
                w = st.split()
                if w and w[0].lower() == "settlement_min" and len(w) > 1:
                    level.settlement_min = w[1].lower()
                elif w and w[0].lower() == "cost" and len(w) > 1:
                    try:
                        level.cost = int(float(w[1]))
                    except ValueError:
                        pass
                elif w and w[0].lower() == "construction" and len(w) > 1:
                    try:
                        level.turns = max(1, int(float(w[1])))
                    except ValueError:
                        pass
        depth += opens - closes
        if in_caps and depth <= cap_depth and closes:
            in_caps = False
        if depth <= 0:
            depth, chain, level, in_caps = 0, None, None, False
    for c in chains.values():
        c.levels.sort(key=lambda lv: lv.index)
    return chains


_COMPILED: Dict[str, list] = {}


def compile_requirement(req: str) -> list:
    """An EDB "requires" clause as a list of (negated, kind, args) terms, read once per clause."""
    hit = _COMPILED.get(req)
    if hit is not None:
        return hit
    terms = []
    text = re.sub(r"factions\s*\{([^}]*)\}", lambda m: "factions:" + ",".join(
        x for x in re.split(r"[\s,]+", m.group(1)) if x), req, flags=re.I)
    for term in re.split(r"\band\b", text, flags=re.I):
        w = term.split()
        if not w:
            continue
        neg = w[0].lower() == "not"
        if neg:
            w = w[1:]
        if not w:
            continue
        k = w[0].lower()
        if k.startswith("factions:"):
            terms.append((neg, "factions", frozenset(x.lower() for x in k[9:].split(",") if x)))
        elif k in ("hidden_resource", "resource") and len(w) > 1:
            terms.append((neg, "resource", w[1].lower()))
        elif k == "region_religion" and len(w) > 2:
            try:
                terms.append((neg, "religion", (w[1].lower(), float(w[2]) / 100)))
            except ValueError:
                terms.append((neg, "unknown", k))
        elif k in ("building_present", "building_present_min_level") and len(w) > 1:
            terms.append((neg, "building", w[1].lower()))
        elif k == "is_player":
            terms.append((neg, "never", None))
        else:
            terms.append((neg, "unknown", k))
    _COMPILED[req] = terms
    return terms


def requirement_holds(req: str, faction: str, culture: str, region_resources: Set[str],
                      region_religions: Dict[str, float], buildings: Set[str],
                      known: Optional[Dict[str, bool]] = None) -> Tuple[bool, bool]:
    """(holds, understood) for an EDB "requires" clause.

    Understood: factions { ... } (faction or culture names), hidden_resource,
    resource, region_religion R N, building_present(_min_level), is_player
    (never: there is no player), and "not" before any of these. Anything else
    is not understood and reads as not met."""
    if not req.strip():
        return True, True
    ok, understood = True, True
    for neg, kind, arg in compile_requirement(req):
        if kind == "factions":
            res = faction in arg or culture in arg or "all" in arg
        elif kind == "resource":
            res = arg in region_resources
        elif kind == "religion":
            res = region_religions.get(arg[0], 0.0) >= arg[1]
        elif kind == "building":
            res = arg in buildings
        elif kind == "never":
            res = False
        elif known is not None and arg in known:
            res = known[arg]
        else:
            res, understood = False, False
        if neg:
            res = not res
        ok = ok and res
        if not ok:
            break
    return ok, understood


# -- descr_mercenaries.txt ----------------------------------------------------------------
@dataclass
class MercEntry(Frozen):
    unit: str
    exp: int = 0
    cost: int = 0
    replenish: Tuple[float, float] = (0.0, 0.0)
    max: int = 1
    initial: int = 0
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    religions: List[str] = field(default_factory=list)
    events: List[str] = field(default_factory=list)
    crusading: bool = False


@dataclass
class MercPool:
    name: str
    regions: List[str] = field(default_factory=list)
    units: List[MercEntry] = field(default_factory=list)


_MERC = re.compile(r"^unit\s+(.+?)\s*,?\s+exp\s+(\d+)\s+cost\s+(\d+)\s+replenish\s+([\d.]+)\s*-\s*([\d.]+)\s+max\s+(\d+)"
                   r"\s+initial\s+(\d+)(.*)$", re.I)


def parse_mercenaries(text: str) -> List[MercPool]:
    """Both games write pools the same way; M2EX adds religions { }, events { }
    and crusading."""
    pools: List[MercPool] = []
    for _n, s in clean_lines(text):
        st = s.strip()
        low = st.lower()
        if low.startswith("pool "):
            pools.append(MercPool(st.split(None, 1)[1].strip()))
        elif not pools:
            continue
        elif low.startswith("regions"):
            pools[-1].regions += st.split()[1:]
        elif low.startswith("unit"):
            m = _MERC.match(st)
            if not m:
                continue
            tail = m.group(8)
            e = MercEntry(unit=m.group(1).strip(), exp=int(m.group(2)), cost=int(m.group(3)),
                          replenish=(float(m.group(4)), float(m.group(5))), max=int(m.group(6)),
                          initial=int(m.group(7)), crusading="crusading" in tail.lower())
            for key in ("start_year", "end_year"):
                mm = re.search(key + r"\s+(-?\d+)", tail)
                if mm:
                    setattr(e, key, int(mm.group(1)))
            mm = re.search(r"religions\s*\{([^}]*)\}", tail)
            if mm:
                e.religions = [x.lower() for x in mm.group(1).split()]
            mm = re.search(r"events\s*\{([^}]*)\}", tail)
            if mm:
                e.events = [x.lower() for x in mm.group(1).split()]
            pools[-1].units.append(e)
    return pools


# -- descr_missions.txt ------------------------------------------------------------------
def parse_mission_money(text: str) -> List[int]:
    """The money paybacks named in descr_missions.txt (M2EX), for the size of a council reward."""
    out = []
    for _n, s in clean_lines(text):
        w = s.split()
        if len(w) >= 2 and w[0].lower() == "money":
            try:
                out.append(int(float(w[1])))
            except ValueError:
                pass
    return out


# -- campaign_script.txt: the part the model can run ---------------------------------------
@dataclass
class ScriptAction:
    kind: str                               # money, kings_purse, set_kings_purse, stance, spawn_army, personality, event
    faction: str = ""                       # "" = the faction whose turn it is
    amount: int = 0
    other: str = ""
    stance: str = ""
    x: int = 0
    y: int = 0
    units: List[Tuple[str, int]] = field(default_factory=list)   # unit type, experience
    character: str = ""
    line: int = 0


@dataclass
class ScriptMonitor:
    """One monitor_event block whose conditions the model understands, or a top-level line."""
    event: str
    faction: str = ""                       # FactionType X
    religion: str = ""                      # FactionReligion X
    turn_op: str = ""
    turn: int = 0
    chance: float = 100.0                   # RandomPercent < N
    once: bool = False                      # terminate_monitor
    actions: List[ScriptAction] = field(default_factory=list)
    line: int = 0


@dataclass
class ScriptReading(Frozen):
    monitors: List[ScriptMonitor] = field(default_factory=list)
    start: List[ScriptAction] = field(default_factory=list)    # top-level lines, run before the first turn
    player_only: int = 0                    # blocks that need a player (FactionIsLocal and the like)
    not_understood: int = 0                 # blocks with a condition the model can't test
    no_effect: int = 0                      # understood blocks whose actions don't change the model
    commands: Dict[str, int] = field(default_factory=dict)    # every command seen, counted


_TURN_EVENTS = ("factionturnstart", "prefactionturnstart", "factionturnend")
_PLAYER = ("factionislocal", "i_localfaction", "isfactionaicontrolled", "settlementselected", "buttonpressed",
           "settlementpanelopen", "characterselected", "scrollopened", "scrollclosed", "i_advisorvisible")


def _money_action(words: List[str], ln: int) -> Optional[ScriptAction]:
    nums = [w for w in words if re.fullmatch(r"-?\d+", w.strip(","))]
    if not nums:
        return None
    names = [w.strip(",") for w in words if not re.fullmatch(r"-?\d+", w.strip(","))]
    return ScriptAction("money", names[0].lower() if names else "", int(nums[-1].strip(",")), line=ln)


def _parse_action(lines: List[Tuple[int, str]], j: int) -> Tuple[Optional[ScriptAction], int]:
    ln, s = lines[j]
    w = s.replace(",", " , ").split()
    k = w[0].lower()
    words = [x for x in w[1:] if x != ","]
    if k == "console_command" and words:
        sub = words[0].lower()
        if sub == "add_money":
            return _money_action(words[1:], ln), j + 1
        if sub == "diplomatic_stance" and len(words) >= 4:
            return ScriptAction("stance", words[1].lower(), other=words[2].lower(), stance=words[3].lower(),
                                line=ln), j + 1
        return None, j + 1
    if k == "add_money":
        return _money_action(words, ln), j + 1
    if k in ("increment_kings_purse", "set_kings_purse") and len(words) >= 2:
        try:
            return ScriptAction("kings_purse" if k.startswith("inc") else "set_kings_purse", words[0].lower(),
                                int(float(words[1])), line=ln), j + 1
        except ValueError:
            return None, j + 1
    if k == "set_ai_personality" and len(words) >= 2:
        return ScriptAction("personality", words[0].lower(), other=" ".join(words[1:]).lower(), line=ln), j + 1
    if k == "historic_event" and words:
        return ScriptAction("event", other=words[0].lower(), line=ln), j + 1
    if k == "spawn_army":
        act = ScriptAction("spawn_army", line=ln)
        j += 1
        while j < len(lines):
            _l2, t = lines[j]
            tw = t.split()
            k2 = tw[0].lower() if tw else ""
            j += 1
            if k2 == "end":
                break
            if k2 == "faction" and len(tw) > 1:
                act.faction = tw[1].lower().rstrip(",")
            elif k2 == "character":
                act.character = t.split(None, 1)[1].split(",")[0].strip() if len(tw) > 1 else ""
                mx, my = re.search(r"\bx\s+(-?\d+)", t), re.search(r"\by\s+(-?\d+)", t)
                if mx and my:
                    act.x, act.y = int(mx.group(1)), int(my.group(1))
            elif k2 == "unit":
                m = re.match(r"unit\s+(.+?)\s+exp\s+(\d+)", t.strip(), re.I)
                if m:
                    act.units.append((m.group(1).strip(), int(m.group(2))))
        return act, j
    return None, j + 1


def parse_campaign_script(text: str) -> ScriptReading:
    """The safe subset of a text campaign script (both games).

    Read: top-level set_ai_personality, add_money, increment_kings_purse and
    set_kings_purse; monitor_event blocks on FactionTurnStart,
    PreFactionTurnStart or FactionTurnEnd whose conditions are only
    FactionType, FactionReligion, I_TurnNumber (compared with a number),
    RandomPercent < N and "not FactionIsLocal", with these actions: add_money
    (console_command add_money too), increment_kings_purse, set_kings_purse,
    console_command diplomatic_stance, spawn_army, historic_event (logged) and
    terminate_monitor. Everything else is counted and skipped: counters,
    if blocks, other events and conditions, and anything a player triggers."""
    out = ScriptReading()
    lines = clean_lines(text)
    j, n = 0, len(lines)
    while j < n:
        ln, s = lines[j]
        w = s.split()
        k = w[0].lower()
        out.commands[k] = out.commands.get(k, 0) + 1
        if k in ("monitor_event", "monitor_conditions"):
            body: List[Tuple[int, str]] = []
            cond = [s]
            j += 1
            depth = 1
            while j < n:
                l2, t = lines[j]
                tk = t.split()[0].lower()
                if tk in ("monitor_event", "monitor_conditions"):
                    depth += 1
                if tk == "end_monitor":
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                if tk == "and" and not body:
                    cond.append(t)
                else:
                    body.append((l2, t))
                j += 1
            for _l2, t in body:
                tk = t.split()[0].lower()
                out.commands[tk] = out.commands.get(tk, 0) + 1
            mon = _read_monitor(k, cond, body, ln, out)
            if mon is not None:
                out.monitors.append(mon)
            continue
        if k in ("set_ai_personality", "add_money", "increment_kings_purse", "set_kings_purse", "console_command"):
            act, j = _parse_action(lines, j)
            if act is not None and act.kind != "event":
                out.start.append(act)
            continue
        j += 1
    return out


def _read_monitor(kind: str, cond: List[str], body, ln: int, out: ScriptReading) -> Optional[ScriptMonitor]:
    first = cond[0].split()
    if kind != "monitor_event" or len(first) < 2 or first[1].lower() not in _TURN_EVENTS:
        low = " ".join(cond).lower()
        if any(p in low for p in _PLAYER):
            out.player_only += 1
        else:
            out.not_understood += 1
        return None
    mon = ScriptMonitor(event=first[1].lower(), line=ln)
    terms = [" ".join(first[2:])] + [c.split(None, 1)[1] if len(c.split()) > 1 else "" for c in cond[1:]]
    for term in terms:
        tw = term.split()
        if not tw:
            continue
        neg = tw[0].lower() == "not"
        if neg:
            tw = tw[1:]
        if not tw:
            continue
        c = tw[0].lower()
        if c == "factionislocal":
            if not neg:
                out.player_only += 1
                return None
            continue
        if c == "isfactionaicontrolled" and not neg:
            continue
        if c == "factiontype" and len(tw) > 1 and not neg:
            mon.faction = tw[1].lower()
        elif c == "factionreligion" and len(tw) > 1 and not neg:
            mon.religion = tw[1].lower()
        elif c == "i_turnnumber" and len(tw) > 2 and not neg:
            try:
                mon.turn_op, mon.turn = tw[1], int(tw[2])
            except ValueError:
                out.not_understood += 1
                return None
        elif c == "randompercent" and len(tw) > 2 and tw[1] == "<" and not neg:
            try:
                mon.chance = float(tw[2])
            except ValueError:
                out.not_understood += 1
                return None
        else:
            if any(p in c for p in _PLAYER):
                out.player_only += 1
            else:
                out.not_understood += 1
            return None
    j = 0
    while j < len(body):
        tk = body[j][1].split()[0].lower()
        if tk == "terminate_monitor":
            mon.once = True
            j += 1
            continue
        if tk in ("if", "while"):
            out.not_understood += 1
            return None
        act, j = _parse_action(body, j)
        if act is not None:
            mon.actions.append(act)
    if not any(a.kind != "event" for a in mon.actions):
        out.no_effect += 1
        return None
    return mon


# -- descr_caps_ex.txt ---------------------------------------------------------------
def parse_caps(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for _n, s in clean_lines(text):
        w = s.split(None, 1)
        if len(w) == 2:
            out.setdefault(w[0].lower(), w[1].strip().lower())
    return out


def truthy(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")
