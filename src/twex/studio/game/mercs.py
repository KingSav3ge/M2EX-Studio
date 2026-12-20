"""descr_mercenaries.txt and descr_events.txt, the campaign's other two
files with map references.

Mercenaries::

    pool Western_Europe
        regions Normandy_Province Flanders_Province
        unit Peasants, exp 1 cost 300 replenish 0.04 - 0.11 max 2 initial 1 religions { catholic } start_year 1100 end_year 1300 events { gunpowder_discovered }

Events::

    event   historic   black_death
    date    130 140
    position 158, 220
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import List, Optional, Tuple

from ..formats.text import TextDoc, strip_comment


@dataclass
class MercUnit:
    name: str
    line: int
    religions: List[str] = field(default_factory=list)
    events: List[str] = field(default_factory=list)
    start_year: Optional[int] = None
    end_year: Optional[int] = None


@dataclass
class Pool:
    name: str
    line: int
    regions: List[Tuple[int, str]] = field(default_factory=list)
    units: List[MercUnit] = field(default_factory=list)


def _braced(text: str, key: str) -> List[str]:
    m = re.search(key + r"\s*\{([^}]*)\}", text)
    return m.group(1).split() if m else []


def read_mercs(path: Path) -> Optional[List[Pool]]:
    if not Path(path).is_file():
        return None
    pools: List[Pool] = []
    cur: Optional[Pool] = None
    for i, raw in enumerate(TextDoc.read(path).lines):
        t = strip_comment(raw)
        if not t:
            continue
        w = t.split()
        if w[0] == "pool" and len(w) > 1:
            cur = Pool(w[1], i)
            pools.append(cur)
        elif cur is None:
            continue
        elif w[0] == "regions":
            cur.regions += [(i, r) for r in w[1:]]
        elif w[0] == "unit":
            rest = t.split(None, 1)[1] if len(w) > 1 else ""
            name = rest.split(",")[0].strip()
            u = MercUnit(name, i, _braced(rest, "religions"), _braced(rest, "events"))
            for key in ("start_year", "end_year"):
                m = re.search(key + r"\s+(-?\d+)", rest)
                if m:
                    setattr(u, key, int(m.group(1)))
            cur.units.append(u)
    return pools


@dataclass
class Event:
    kind: str
    name: str
    line: int
    positions: List[Tuple[int, int, int]] = field(default_factory=list)   # line, x, y


def read_events(path: Path) -> Optional[List[Event]]:
    if not Path(path).is_file():
        return None
    out: List[Event] = []
    cur: Optional[Event] = None
    for i, raw in enumerate(TextDoc.read(path).lines):
        t = strip_comment(raw)
        if not t:
            continue
        w = t.replace(",", " ").split()
        if w[0] == "event" and len(w) > 1:
            cur = Event(w[1], w[2] if len(w) > 2 else w[1], i)
            out.append(cur)
        elif w[0] == "position" and cur is not None and len(w) >= 3:
            try:
                cur.positions.append((i, int(w[1]), int(w[2])))
            except ValueError:
                pass
    return out


def read_aerial(path: Path):
    """{climate: {ground type: (summer tga, winter tga)}} from
    descr_aerial_map_ground_types.txt."""
    if not Path(path).is_file():
        return None
    out = {}
    block = None
    for raw in TextDoc.read(path).lines:
        t = strip_comment(raw)
        if not t:
            continue
        m = re.match(r"^climate\s+(\S+)", t, re.I)
        if m:
            block = out.setdefault(m.group(1), {})
            continue
        if t.startswith("}"):
            block = None
            continue
        if block is None:
            continue
        p = t.split()
        if len(p) >= 2 and p[1].lower().endswith(".tga"):
            winter = p[2] if len(p) > 2 and p[2].lower().endswith(".tga") else p[1]
            block[p[0]] = (p[1], winter)
    return out
