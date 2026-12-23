"""Does a settlement meet a building's requires line? Yes, no, or the files alone don't say.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

Both engines read a requires line from the right: "a and b or c" means a and (b or c), "a or b and c" means a or
(b and c); not covers only the next condition. What depends on play (event counters, governors, who is the player)
can't be decided from the files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Set, Tuple

Answer = Tuple[Optional[bool], str]                 # yes, no or None for can't say; the condition that decides it


@dataclass
class Facts:
    """What the files say of one settlement at the start; None where they don't."""
    faction: str
    culture: str = ""
    region_resources: Optional[Set[str]] = None      # resources and hidden resources of its descr_regions.txt entry
    map_resources: Optional[Set[str]] = None         # resources that stand in the region on the map
    religions: Dict[str, float] = field(default_factory=dict)              # shares that add up to 1
    buildings: Dict[str, str] = field(default_factory=dict)                # building -> level, lower case
    levels: Dict[str, List[str]] = field(default_factory=dict)             # building -> its levels, lowest first

    def test(self, w: List[str]) -> Optional[bool]:
        """One condition, its words in lower case."""
        k, a = w[0], w[1:]
        wide = a[-1:] == ["factionwide"]
        if k == "factions":
            return bool({"all", self.faction.lower(), self.culture.lower()} & {x for x in a if x})
        got: Optional[bool] = None
        if k == "hidden_resource" and a and self.region_resources is not None:
            got = a[0] in self.region_resources
        elif k == "resource" and a:
            known = [s for s in (self.region_resources, self.map_resources) if s is not None]
            got = True if any(a[0] in s for s in known) else False if len(known) == 2 else None
        elif k == "region_religion" and len(a) > 1 and a[0] != "local" and self.religions and a[1].isdigit():
            got = self.religions.get(a[0], 0.0) >= int(a[1]) / 100 - 1e-6
        elif k == "building_present" and a:
            got = a[0] in self.buildings
        elif k in ("building_present_min_level", "building_present_specific_level") and len(a) > 1:
            names, have = self.levels.get(a[0], []), self.buildings.get(a[0])
            if have is None:
                got = False
            elif a[1] in names and have in names:
                now, want = names.index(have), names.index(a[1])
                got = now >= want if k.endswith("min_level") else now == want
        return got if got or not wide else None      # factionwide: another settlement may have it


class OnlyFaction(Facts):
    """Only who it is about: every condition but factions { } is left open."""

    def test(self, w: List[str]) -> Optional[bool]:
        return super().test(w) if w[0] == "factions" else None


def can_have(text: str, faction: str, culture: str = "", aliases: Optional[Dict[str, str]] = None) -> bool:
    """Whether a requires line leaves something open to this faction, whatever its other conditions say."""
    text = re.sub(r"^\s*requires\b", "", text, flags=re.I)
    return meets(text, OnlyFaction(faction, culture), aliases)[0] is not False


def meets(text: str, facts: Facts, aliases: Optional[Dict[str, str]] = None) -> Answer:
    """(True, False or None, the conditions that make it so)."""
    if not text.strip():
        return True, ""
    try:
        words = re.findall(r"[(){},]|[^\s(){},]+", text.lower())
        got, at = _read(words, 0, facts, aliases or {}, ())
        if at != len(words):
            raise ValueError
        return got
    except (ValueError, IndexError):
        return None, f"it can't be read: {_short(text)}"


def _read(w: List[str], at: int, facts: Facts, aliases: Dict[str, str], inside: tuple) -> Tuple[Answer, int]:
    no = w[at] == "not"
    at += no
    if w[at] == "(":
        (got, why), at = _read(w, at + 1, facts, aliases, inside)
        if w[at] != ")":
            raise ValueError
        at += 1
    else:
        a = at
        if w[at + 1:at + 2] == ["{"]:
            at = w.index("}", at) + 1
        else:
            while at < len(w) and w[at] not in ("and", "or", ")"):
                at += 1
        if at == a:
            raise ValueError
        term = w[a:at]
        why = _short(" ".join(term).replace(" ,", ","))
        if term[0] in aliases and term[0] not in inside:
            got, inner = _read_all(aliases[term[0]], facts, aliases, inside + (term[0],))
            why = f"{term[0]} ({inner})" if inner else term[0]
        else:
            names = [x.strip() for x in " ".join(term[1:]).strip("{} ").split(",")]
            got = facts.test([term[0]] + (names + " ".join(names).split() if term[0] == "factions" else term[1:]))
    if no:
        got, why = (None if got is None else not got), f"not {why}"
    if at >= len(w) or w[at] == ")":
        return (got, why), at
    op = w[at]
    if op not in ("and", "or"):
        raise ValueError
    (other, more), at = _read(w, at + 1, facts, aliases, inside)
    settles = op == "or"                             # one yes settles an or; one no settles an and
    if settles in (got, other):
        return (settles, " and ".join(y for x, y in ((got, why), (other, more)) if x is settles)), at
    if got is None or other is None:
        return (None, f" {op} ".join(y for x, y in ((got, why), (other, more)) if x is None)), at
    return (got, f"{why} {op} {more}"), at


def _read_all(text: str, facts: Facts, aliases: Dict[str, str], inside: tuple) -> Answer:
    words = re.findall(r"[(){},]|[^\s(){},]+", text.lower())
    got, at = _read(words, 0, facts, aliases, inside)
    if at != len(words):
        raise ValueError
    return got


def _short(text: str, most: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " ..."
