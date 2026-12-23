"""Buildings and garrisons of many settlements at once, in descr_strat.txt.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

A filter picks the settlements by faction, region, level, city or castle, or a building they have or lack. Units join
the army of a character who stands on the settlement's tile; with nobody there they go in the settlement's own
garrisoned_army lines, which both engines read. What a settlement can't take is left out and said, one by one.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from ..edit import strat as es
from ..formats.mapscan import CITY, _owner
from ..formats.text import indent_of, strip_comment
from .requires import Facts, meets

LEVELS = ("village", "town", "large_town", "city", "large_city", "huge_city")
FILTERS = ("faction", "region", "level", "kind", "has", "without", "all")
OPS = ("building", "remove_building", "add_units", "remove_units")
ARMY = 20                                       # the army size every player can have; 40 with the larger option


@dataclass
class Place:
    s: es.Settlement
    castle: bool
    population: str = ""
    units: List[Tuple[int, str]] = field(default_factory=list)         # garrisoned_army: line, unit
    garrison: int = -1                                                 # its garrisoned_army line
    here: List[es.Character] = field(default_factory=list)             # characters on its tile, with their armies

    @property
    def army(self) -> List[str]:
        return [u for _i, u in self.units] + [u for c in self.here for _i, u in c.unit_lines]

    def buildings(self) -> Dict[str, str]:
        return dict(b.split() for b in self.s.buildings)

    def as_dict(self) -> dict:
        return {"region": self.s.region, "faction": self.s.faction, "level": self.s.level,
                "kind": "castle" if self.castle else "city", "population": self.population,
                "buildings": self.buildings(), "garrison": self.army,
                "characters": [f"{c.name} ({c.kind})" for c in self.here], "line": self.s.start + 1}


def city_tiles(img, colours: Dict[Tuple[int, int, int], str]) -> Dict[str, Tuple[int, int]]:
    """region -> its settlement's tile, counted from the bottom as descr_strat.txt does."""
    out: Dict[str, Tuple[int, int]] = {}
    want, at = bytes(CITY), img.rgb.find(bytes(CITY))
    while at >= 0:
        if at % 3:
            at = img.rgb.find(want, at + 1)
            continue
        x, y = at // 3 % img.width, at // 3 // img.width
        name = colours.get(_owner(img, x, y))
        if name:
            out.setdefault(name, (x, img.height - 1 - y))
        at = img.rgb.find(want, at + 3)
    return out


class Settlements:
    def __init__(self, sf: es.StratFile, tiles: Dict[str, Tuple[int, int]], chains=None, units=None,
                 cultures: Optional[Dict[str, str]] = None, about: Optional[Dict[str, dict]] = None,
                 aliases: Optional[Dict[str, str]] = None):
        """chains: sim.data.parse_buildings; units: name -> UnitType; cultures: faction -> culture; about: region ->
        what requires.Facts wants of it (region_resources, map_resources, religions); aliases: name -> condition."""
        self.sf, self.tiles = sf, tiles
        self.chains, self.unit_types, self.cultures = chains or {}, units or {}, cultures or {}
        self.about, self.aliases = about or {}, aliases or {}
        self.said: List[str] = []
        self.unsure: List[dict] = []
        self.skipped: List[dict] = []

    def places(self) -> List[Place]:
        lines, on = self.sf.doc.lines, {}
        for c in self.sf.characters():
            if c.kind != "admiral":
                on.setdefault((c.x, c.y), []).append(c)
        out = []
        for s in self.sf.settlements():
            p = Place(s, "castle" in strip_comment(lines[s.start]).split()[1:],
                      here=[c for c in on.get(self.tiles.get(s.region), []) if c.faction == s.faction])
            inside = False
            for j in range(s.start + 1, s.stop):
                w = strip_comment(lines[j]).split()
                if not w:
                    continue
                if w[0] == "population" and len(w) > 1:
                    p.population = w[1]
                if w[0] == "garrisoned_army":
                    p.garrison, inside = j, True
                elif inside and w[0] == "unit":
                    p.units.append((j, es.unit_name(strip_comment(lines[j]).strip())))
                else:
                    inside = False
            out.append(p)
        return out

    def pick(self, where: dict) -> List[Place]:
        bad = [k for k in where if k not in FILTERS]
        if bad:
            raise ValueError(f"a filter takes {', '.join(FILTERS)}, not {', '.join(bad)}")
        w = {k: ([v] if isinstance(v, str) else list(v)) for k, v in where.items() if k != "all" and v}
        everyone = self.places()
        for k, known in (("faction", {p.s.faction for p in everyone} | set(self.sf.faction_names())),
                         ("region", {p.s.region for p in everyone}), ("level", set(LEVELS)),
                         ("kind", {"city", "castle"})):
            for v in w.get(k, []):
                if v not in known:
                    raise ValueError(f"no {k} {v!r}" + (" with a settlement in descr_strat.txt" if k == "region" else ""))

        def fits(p: Place) -> bool:
            have = p.buildings()
            return (p.s.faction in w.get("faction", [p.s.faction]) and p.s.region in w.get("region", [p.s.region])
                    and p.s.level in w.get("level", [p.s.level])
                    and ("castle" if p.castle else "city") in w.get("kind", ["castle", "city"])
                    and all(b in have for b in w.get("has", [])) and not any(b in have for b in w.get("without", [])))
        return [p for p in everyone if fits(p)]

    # -- changes ----------------------------------------------------------------------------
    def apply(self, where: dict, op: dict, army: int = ARMY) -> None:
        """One operation on every settlement the filter picks."""
        kind = op.get("op") if isinstance(op, dict) else None
        if kind not in OPS:
            raise ValueError(f"op is one of {', '.join(OPS)}")
        do = self._ready(kind, op, army)
        places = self.pick(where)
        if not places:
            raise ValueError("no settlement fits the filter")
        self.edits: List[Tuple[int, int, List[str]]] = []       # line, lines taken out there, lines put in
        for p in places:
            try:
                self.said.append(f"{p.s.region}: {do(p)}")
            except _Skip as e:
                self.skipped.append({"region": p.s.region, "faction": p.s.faction, "why": str(e)})
        for at, out, new in sorted(self.edits, key=lambda e: e[0], reverse=True):      # last first: numbers stay true
            self.sf.doc.replace_span(at, at + out, new)
        self.sf.parse()

    def _ready(self, kind: str, op: dict, army: int):
        if kind in ("building", "remove_building"):
            chain = str(op.get("building") or "").strip()
            if not chain:
                raise ValueError(f"{kind}: name the building")
            if kind == "remove_building":
                return lambda p: self._take_building(p, chain)
            known = self.chains.get(chain.lower())
            if self.chains and known is None:
                raise ValueError(f"no building {chain} in export_descr_buildings.txt")
            level = str(op.get("level") or "").strip()
            names = [lv.name for lv in known.levels] if known else []
            if not level or names and level.lower() not in names:
                raise ValueError(f"{chain}'s level is one of {', '.join(names) or '(unknown)'}, not {level!r}")
            info = next((lv for lv in known.levels if lv.name == level.lower()), None) if known else None
            return lambda p: self._put_building(p, chain, level, names, info, bool(op.get("lower")),
                                                bool(op.get("ignore_requires")))
        unit = str(op.get("unit") or "").strip()
        if kind == "remove_units":
            many = None if op.get("count") in (None, "", "all") else _whole(op["count"], "count", 1, 40)
            return lambda p: self._take_units(p, unit, many)
        if not unit:
            raise ValueError("add_units: name the unit")
        if self.unit_types and unit not in self.unit_types:
            raise ValueError(f"no unit {unit!r} in export_descr_unit.txt")
        u = self.unit_types.get(unit)
        if u is not None and u.is_ship:
            raise ValueError(f"{unit} is a ship; it can't stand in a settlement")
        n = _whole(op.get("count", 1), "count", 1, 40)
        line = "unit\t\t{}\t\texp {} armour {} weapon_lvl {}".format(
            unit, *(_whole(op.get(k, 0), k, 0, 9) for k in ("exp", "armour", "weapon_lvl")))
        top = _whole(army, "army size", 1, 40)
        return lambda p: self._add_units(p, unit, line, n, u, top)

    def _put_building(self, p: Place, chain, level, names, info, lower: bool, anyway: bool) -> str:
        have = p.buildings()
        now = next((v for k, v in have.items() if k.lower() == chain.lower()), None)
        if now == level:
            raise _Skip(f"it has {level} already")
        if now and not lower and now.lower() in names and names.index(now.lower()) > names.index(level.lower()):
            raise _Skip(f"it has {now}, which is higher; pass lower to put {level} there")
        if self.sf.game == "rex" and p.s.level == "village":
            raise _Skip("Rome allows no buildings in a village")
        if info is not None:
            kind = "castle" if p.castle else "city"
            if info.kind and info.kind != kind:
                raise _Skip(f"{level} is for a {info.kind}, and it is a {kind}")
            if info.settlement_min in LEVELS and p.s.level in LEVELS and \
                    LEVELS.index(p.s.level) < LEVELS.index(info.settlement_min):
                raise _Skip(f"{level} needs a {info.settlement_min}, and it is a {p.s.level}")
            ok, why = (True, "") if anyway else self.meets(p, info.requires)
            if ok is False:
                raise _Skip(f"{level} requires {why}; pass ignore_requires to put it there all the same")
            if ok is None:
                self.unsure.append({"region": p.s.region, "faction": p.s.faction, "building": f"{chain} {level}",
                                    "depends_on": why})
        doc = self.sf.doc
        if now:
            i = self._type_line(p, chain)
            self.edits.append((i, 1, [re.sub(r"^(\s*type\s+\S+\s+)\S+", lambda m: m.group(1) + level, doc.lines[i])]))
            return f"{chain} is {level} (was {now})"
        at, ind = self._end(p)
        if p.garrison >= 0:
            at = p.garrison
        self.edits.append((at, 0, [f"{ind}building", ind + "{", f"{ind}\ttype {chain} {level}", ind + "}"]))
        return f"{chain} {level} added"

    def meets(self, p: Place, text: str):
        """requires.meets for this settlement."""
        return meets(text, Facts(p.s.faction, self.cultures.get(p.s.faction) or "",
                                 buildings={k.lower(): v.lower() for k, v in p.buildings().items()},
                                 levels={k: [lv.name for lv in c.levels] for k, c in self.chains.items()},
                                 **self.about.get(p.s.region, {})), self.aliases)

    def _end(self, p: Place) -> Tuple[int, str]:
        """(its closing brace's line, how its lines are indented)"""
        lines = self.sf.doc.lines
        at = next(j for j in range(p.s.stop - 1, p.s.start, -1) if "}" in strip_comment(lines[j]))
        ind = next((indent_of(lines[j]) for j in range(p.s.start + 1, p.s.stop)
                    if strip_comment(lines[j]).split()[:1] == ["region"]), "\t")
        return at, ind

    def _type_line(self, p: Place, chain: str) -> int:
        for j in range(p.s.start + 1, p.s.stop):
            w = strip_comment(self.sf.doc.lines[j]).split()
            if w[:1] == ["type"] and len(w) > 2 and w[1].lower() == chain.lower():
                return j
        raise _Skip(f"it has no {chain}")

    def _take_building(self, p: Place, chain: str) -> str:
        lines, i = self.sf.doc.lines, self._type_line(p, chain)
        level = strip_comment(lines[i]).split()[2]
        a = i
        while strip_comment(lines[a]).split()[:1] not in (["building"], ["building{"]):
            a -= 1
            if a <= p.s.start:
                raise ValueError(f"line {i + 1}: the building's block isn't closed as expected")
        self.edits.append((a, es._block_end(lines, a) - a, []))
        return f"{chain} {level} taken out"

    def _add_units(self, p: Place, unit, line, n, u, top) -> str:
        if u is not None and u.owners:
            mine = {p.s.faction, self.cultures.get(p.s.faction), "all"}
            if not {x.lower() for x in mine if x} & set(u.owners):
                raise _Skip(f"{p.s.faction} can't have {unit}")
        if len(p.army) + n > top:
            raise _Skip(f"it has {len(p.army)} units; {n} more would pass {top}")
        doc = self.sf.doc
        lead = next((c for c in p.here if c.unit_lines), None)
        if lead is not None:
            i = lead.unit_lines[-1][0]
            self.edits.append((i + 1, 0, [indent_of(doc.lines[i]) + line] * n))
            return f"{n} {unit} with {lead.name}"
        if p.garrison >= 0:
            i = p.units[-1][0] if p.units else p.garrison
            self.edits.append((i + 1, 0, [indent_of(doc.lines[i]) + line] * n))
        else:
            at, ind = self._end(p)
            self.edits.append((at, 0, [f"{ind}garrisoned_army"] + [ind + line] * n))
        return f"{n} {unit} in the garrison"

    def _take_units(self, p: Place, unit: str, many: Optional[int]) -> str:
        lines = [(i, u, None) for i, u in p.units if not unit or u == unit]
        for c in p.here:
            mine = [(i, u, c) for i, u in c.unit_lines if not unit or u == unit]
            if len(mine) == len(c.unit_lines):          # an army keeps its first unit: the general's own
                mine = mine[1:]
            lines += mine
        if not lines:
            raise _Skip(f"no {unit or 'unit'} there that can go (an army on the map keeps one)")
        gone = lines[::-1][:many] if many else lines
        self.edits += [(i, 1, []) for i, _u, _c in gone]
        if p.garrison >= 0 and sum(c is None for _i, _u, c in gone) == len(p.units):
            self.edits.append((p.garrison, 1, []))
        return f"{len(gone)} {unit or 'units'} taken out"


class _Skip(Exception):
    """This settlement can't take the change; the others may."""


def _whole(v, what: str, low: int, high: int) -> int:
    try:
        n = int(str(v).strip())
    except ValueError:
        n = low - 1
    if not low <= n <= high:
        raise ValueError(f"{what} is a whole number from {low} to {high}, not {v!r}")
    return n
