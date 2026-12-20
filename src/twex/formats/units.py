"""export_descr_unit.txt: the values the simulator needs from each unit."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .text import clean_lines


@dataclass
class UnitType:
    type: str
    category: str = "infantry"
    unit_class: str = ""
    soldiers: int = 60
    attack: int = 5
    charge: int = 2
    armour: int = 2
    defence: int = 2
    shield: int = 0
    hit_points: int = 1
    morale: int = 5
    turns: int = 1
    cost: int = 400
    upkeep: int = 120
    owners: List[str] = field(default_factory=list)
    attributes: List[str] = field(default_factory=list)
    line: int = 0

    def __deepcopy__(self, memo):          # read-only in the simulator: copies of a world share them
        return self

    @property
    def is_ship(self) -> bool:
        return self.category == "ship"


def _ints(value: str) -> List[int]:
    out = []
    for part in value.split(","):
        try:
            out.append(int(part.strip()))
        except ValueError:
            out.append(0)
    return out


def parse_units(text: str) -> Dict[str, UnitType]:
    units: Dict[str, UnitType] = {}
    cur = None
    overlay = False
    for n, s in clean_lines(text):
        parts = s.split(None, 1)
        key = parts[0].lower()
        val = parts[1].strip() if len(parts) > 1 else ""
        if key == "type":
            cur = UnitType(type=val, line=n)
            units[val] = cur
            overlay = False
        elif cur is None:
            continue
        elif key == "rebalance_statblock":
            # Rome Remastered: a second set of stats follows; the first set (classic) is the one read here
            overlay = True
        elif overlay:
            continue
        elif key == "category":
            cur.category = val.lower()
        elif key == "class":
            cur.unit_class = val.lower()
        elif key == "soldier":
            f = [p.strip() for p in val.split(",")]
            if len(f) > 1 and f[1].isdigit():
                cur.soldiers = int(f[1])
        elif key == "stat_pri":
            v = _ints(val)
            if len(v) >= 2:
                cur.attack, cur.charge = v[0], v[1]
        elif key == "stat_pri_armour":
            v = _ints(val)
            if len(v) >= 3:
                cur.armour, cur.defence, cur.shield = v[0], v[1], v[2]
        elif key == "stat_health":
            v = _ints(val)
            if v:
                cur.hit_points = max(1, v[0])
        elif key == "stat_mental":
            v = _ints(val)
            if v:
                cur.morale = v[0]
        elif key == "stat_cost":
            v = _ints(val)
            if len(v) >= 3:
                cur.turns, cur.cost, cur.upkeep = v[0], v[1], v[2]
        elif key == "ownership":
            cur.owners = [p.strip().lower() for p in val.split(",") if p.strip()]
        elif key == "attributes":
            cur.attributes = [p.strip() for p in val.split(",") if p.strip()]
    return units
