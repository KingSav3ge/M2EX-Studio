"""descr_strat.txt: a campaign's starting position, for both games.

This is a read-only model for inspection and simulation. It does not write
the file back.

Where the games differ:

* REX: "faction name, economic military [persona]", "superfaction", numeric
  "core_attitudes" and "faction_relationships" (600 is war), character lines
  without a sex, REX-only header lines such as "land_bridge_toggle".
* M2EX: "ai_label", "denari_kings_purse", "timescale", "settlement castle",
  "faction_standings", and "faction_relationships a, at_war_with b" or
  "allied_to".
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from .text import clean_lines

_UNIT = re.compile(r"^unit\s+(.+?)\s+exp\s+(\d+)\s+armour\s+(\d+)\s+weapon_lvl\s+(\d+)(.*)$", re.I)
_SOLDIERS = re.compile(r"\bsoldiers\s+(\d+)", re.I)
_X = re.compile(r"\bx\s+(-?\d+)")
_Y = re.compile(r"\by\s+(-?\d+)")
_AGE = re.compile(r"\bage\s+(\d+)")

#: REX relationship numbers at or above this are war
REX_WAR = 600
#: REX relationship numbers at or below this are treated as allied
REX_ALLIED = 100


@dataclass
class UnitStart:
    type: str
    exp: int = 0
    armour: int = 0
    weapon: int = 0
    soldiers: Optional[int] = None
    line: int = 0


@dataclass
class CharacterStart:
    name: str
    kind: str
    role: str = ""                # leader, heir or ""
    sex: str = ""                 # male, female, or "" where the line doesn't say (REX)
    age: Optional[int] = None
    x: int = 0
    y: int = 0
    traits: str = ""
    units: List[UnitStart] = field(default_factory=list)
    line: int = 0


@dataclass
class SettlementStart:
    region: str = ""
    level: str = ""
    castle: bool = False
    population: int = 0
    creator: str = ""
    buildings: List[Tuple[str, str]] = field(default_factory=list)
    garrison: List["UnitStart"] = field(default_factory=list)          # its garrisoned_army lines
    line: int = 0


@dataclass
class FactionStart:
    name: str
    ai_economic: str = ""
    ai_military: str = ""
    ai_extra: str = ""
    ai_label: str = ""
    superfaction: str = ""
    denari: int = 0
    kings_purse: int = 0
    flags: List[str] = field(default_factory=list)
    settlements: List[SettlementStart] = field(default_factory=list)
    characters: List[CharacterStart] = field(default_factory=list)
    records: List["CharacterRecord"] = field(default_factory=list)
    relatives: List[List[str]] = field(default_factory=list)     # [father, wife, child, ...]
    line: int = 0


@dataclass
class CharacterRecord:
    """A family member off the map: "character_record Name, female, age 25, alive, never_a_leader"."""
    name: str
    sex: str = ""
    age: Optional[int] = None
    alive: bool = True
    line: int = 0


@dataclass
class FortStart:
    x: int
    y: int
    kind: str = ""
    faction: str = ""
    line: int = 0


@dataclass
class Campaign:
    name: str = ""
    game_guess: str = ""          # "m2ex", "rex" or "" when the file doesn't say
    lists: Dict[str, List[str]] = field(default_factory=dict)
    start_year: Optional[float] = None
    start_season: str = "summer"
    end_year: Optional[float] = None
    end_season: str = ""
    timescale: Optional[float] = None
    turns_per_year: Optional[float] = None
    multipliers: Dict[str, float] = field(default_factory=dict)
    header: Dict[str, str] = field(default_factory=dict)      # other header lines
    resources: List[Tuple[str, int, int]] = field(default_factory=list)
    factions: List[FactionStart] = field(default_factory=list)
    relations: Dict[Tuple[str, str], str] = field(default_factory=dict)   # war, allied
    attitudes: List[Tuple[str, str, float, str]] = field(default_factory=list)
    vassals: Dict[str, str] = field(default_factory=dict)      # subject -> overlord (protectorate_of, client_of)
    forts: List[FortStart] = field(default_factory=list)
    script: str = ""
    problems: List[str] = field(default_factory=list)

    def faction(self, name: str) -> Optional[FactionStart]:
        for f in self.factions:
            if f.name == name:
                return f
        return None


_MULT = ("unit_cost_multiplier", "unit_upkeep_multiplier", "building_cost_multiplier")
_FACTION_FLAGS = ("dead_until_resurrected", "dead_until_emerged", "re_emergent", "undiscovered")


def pair(a: str, b: str) -> Tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def _date(val: str) -> Tuple[Optional[float], str]:
    p = val.split()
    try:
        return float(p[0]), (p[1].lower() if len(p) > 1 else "")
    except (ValueError, IndexError):
        return None, ""


def _unit(s: str, ln: int) -> Optional[UnitStart]:
    m = _UNIT.match(s.strip())
    if not m:
        return None
    sm = _SOLDIERS.search(m.group(5))
    return UnitStart(type=m.group(1).strip(), exp=int(m.group(2)), armour=int(m.group(3)), weapon=int(m.group(4)),
                     soldiers=int(sm.group(1)) if sm else None, line=ln)


def parse_strat(text: str) -> Campaign:
    c = Campaign()
    lines = clean_lines(text)
    score = {"m2ex": 0, "rex": 0}
    fac: Optional[FactionStart] = None
    char: Optional[CharacterStart] = None
    open_list: Optional[str] = None
    i, n = 0, len(lines)
    while i < n:
        ln, s = lines[i]
        i += 1
        parts = s.split(None, 1)
        key = parts[0].lower()
        val = parts[1].strip() if len(parts) > 1 else ""

        if open_list is not None:
            if key == "end":
                open_list = None
            else:
                c.lists[open_list].append(s.strip())
            continue
        if key in ("playable", "unlockable", "nonplayable"):
            open_list = key
            c.lists.setdefault(key, [])
            continue

        if key == "campaign":
            c.name = val
        elif key == "start_date":
            c.start_year, season = _date(val)
            c.start_season = season or "summer"
        elif key == "end_date":
            c.end_year, c.end_season = _date(val)
        elif key == "timescale":
            score["m2ex"] += 2
            try:
                c.timescale = float(val)
            except ValueError:
                c.problems.append(f"line {ln}: timescale is not a number")
        elif key == "turns_per_year":
            try:
                c.turns_per_year = float(val)
            except ValueError:
                c.problems.append(f"line {ln}: turns_per_year is not a number")
        elif key in _MULT:
            try:
                c.multipliers[key] = max(0.0, float(val))
            except ValueError:
                c.problems.append(f"line {ln}: {key} is not a number")
        elif key == "resource":
            f = [p.strip() for p in val.split(",")]
            try:
                c.resources.append((f[0], int(f[1]), int(f[2])))
            except (ValueError, IndexError):
                c.problems.append(f"line {ln}: resource line not understood")
        elif key == "faction":
            name, _, rest = val.partition(",")
            ai = rest.split()
            fac = FactionStart(name=name.strip(), line=ln,
                               ai_economic=ai[0] if ai else "", ai_military=ai[1] if len(ai) > 1 else "",
                               ai_extra=" ".join(ai[2:]))
            char = None
            c.factions.append(fac)
        elif key == "superfaction" and fac is not None:
            fac.superfaction = val
            score["rex"] += 2
        elif key == "ai_label" and fac is not None:
            fac.ai_label = val
            score["m2ex"] += 2
        elif key in ("denari", "denari_kings_purse") and fac is not None:
            try:
                amount = int(float(val))
            except ValueError:
                c.problems.append(f"line {ln}: {key} is not a number")
                continue
            if key == "denari":
                fac.denari = amount
            else:
                fac.kings_purse = amount
                score["m2ex"] += 2
        elif key in _FACTION_FLAGS and fac is not None:
            fac.flags.append(s)
        elif key == "settlement":
            st = SettlementStart(line=ln, castle="castle" in val.lower().split())
            if st.castle:
                score["m2ex"] += 2
            depth, garrison = 0, False
            while i < n:
                _, t = lines[i]
                i += 1
                depth += t.count("{")
                tp = t.replace("{", " ").replace("}", " ").split()
                if tp:
                    k = tp[0].lower()
                    if k == "unit" and garrison:
                        u = _unit(t, lines[i - 1][0])
                        if u:
                            st.garrison.append(u)
                        else:
                            c.problems.append(f"line {lines[i - 1][0]}: unit line not understood")
                        continue
                    garrison = k == "garrisoned_army"
                    if k == "level" and len(tp) > 1:
                        st.level = tp[1]
                    elif k == "region" and len(tp) > 1:
                        st.region = tp[1]
                    elif k == "population" and len(tp) > 1:
                        try:
                            st.population = int(tp[1])
                        except ValueError:
                            c.problems.append(f"line {lines[i - 1][0]}: population is not a number")
                    elif k == "faction_creator" and len(tp) > 1:
                        st.creator = tp[1]
                    elif k == "type" and len(tp) > 2:
                        st.buildings.append((tp[1], tp[2]))
                depth -= t.count("}")
                if depth <= 0 and "}" in t:
                    break
            if fac is None:
                c.problems.append(f"line {ln}: settlement before any faction")
            else:
                fac.settlements.append(st)
        elif key == "character":
            f = [p.strip() for p in val.split(",")]
            if f and f[0].lower().startswith("sub_faction") and len(f) > 1:
                f = f[1:]
            if len(f) < 2:
                c.problems.append(f"line {ln}: character line not understood")
                continue
            fields = [p.lower() for p in f[2:]]
            if "male" in fields or "female" in fields:
                score["m2ex"] += 1
            mx, my, ma = _X.search(val), _Y.search(val), _AGE.search(val)
            char = CharacterStart(
                name=f[0], kind=f[1].lower(), line=ln,
                sex="male" if "male" in fields else "female" if "female" in fields else "",
                role="leader" if "leader" in fields else "heir" if "heir" in fields else "",
                age=int(ma.group(1)) if ma else None,
                x=int(mx.group(1)) if mx else 0, y=int(my.group(1)) if my else 0)
            if not (mx and my):
                c.problems.append(f"line {ln}: character {f[0]} has no position")
            if fac is None:
                c.problems.append(f"line {ln}: character before any faction")
            else:
                fac.characters.append(char)
        elif key == "character_record":
            f = [p.strip() for p in val.split(",")]
            fields = [p.lower() for p in f[1:]]
            ma = _AGE.search(val)
            rec = CharacterRecord(name=f[0], line=ln, age=int(ma.group(1)) if ma else None,
                                  sex="female" if "female" in fields else "male" if "male" in fields else "",
                                  alive=not any(x.startswith("dead") for x in fields))
            if fac is None:
                c.problems.append(f"line {ln}: character_record before any faction")
            else:
                fac.records.append(rec)
            char = None
        elif key == "relative":
            names = [p.strip() for p in val.split(",")]
            names = [x for x in names if x and x.lower() != "end"]
            if fac is not None and names:
                fac.relatives.append(names)
        elif key == "fort":
            nums = re.findall(r"-?\d+", val)
            rest = re.sub(r"^\s*-?\d+\s*,?\s*-?\d+\s*,?", "", val).strip()
            if len(nums) >= 2:
                c.forts.append(FortStart(x=int(nums[0]), y=int(nums[1]), kind=rest.replace(",", " ").split()[0] if rest.strip(", ") else "",
                                         faction=fac.name if fac else "", line=ln))
            else:
                c.problems.append(f"line {ln}: fort line not understood")
        elif key == "traits" and char is not None:
            char.traits = val
        elif key == "unit":
            u = _unit(s, ln)
            if u is None or char is None:
                c.problems.append(f"line {ln}: unit line not understood or outside an army")
                continue
            char.units.append(u)
        elif key in ("faction_relationships", "core_attitudes", "faction_standings"):
            a, _, rest = val.partition(",")
            a = a.strip()
            rp = rest.split(None, 1)
            if len(rp) < 2:
                c.problems.append(f"line {ln}: {key} line not understood")
                continue
            state, others = rp[0].rstrip(",").lower(), [o for o in re.split(r"[,\s]+", rp[1]) if o]
            try:
                number: Optional[float] = float(state)
            except ValueError:
                number = None
            if key == "faction_relationships":
                if number is not None:
                    score["rex"] += 1
                    rel = "war" if number >= REX_WAR else "allied" if number <= REX_ALLIED else ""
                else:
                    score["m2ex"] += 1
                    # a subject and its overlord are read as allied: they do not fight each other
                    rel = {"at_war_with": "war", "allied_to": "allied", "protectorate_of": "allied",
                           "client_of": "allied"}.get(state, "")
                    if not rel:
                        c.problems.append(f"line {ln}: unknown relationship {state!r}")
                if rel:
                    for b in others:
                        c.relations[pair(a, b)] = rel
                        if state in ("protectorate_of", "client_of"):
                            c.vassals[a] = b
            elif number is not None:
                if key == "core_attitudes":
                    score["rex"] += 1
                else:
                    score["m2ex"] += 1
                for b in others:
                    c.attitudes.append((a, b, number, key))
        elif key == "script":
            if not val and i < n:             # M2EX puts the file name on the next line
                val = lines[i][1]
                i += 1
            c.script = val
        elif fac is None and key not in ("landmark", "watchtower", "region"):
            c.header[key] = val
            if key == "land_bridge_toggle":
                score["rex"] += 2
        # anything else (character_record, relative, army, ancillaries, region lines) is not needed here

    if score["m2ex"] != score["rex"]:
        c.game_guess = "m2ex" if score["m2ex"] > score["rex"] else "rex"
    if not c.factions:
        c.problems.append("no factions found")
    return c
