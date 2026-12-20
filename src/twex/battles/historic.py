"""descr_battle.txt: a historical or custom battle's sides, read for what a
mod needs to check: the factions and the units it names, and the battle's
own header.

The file opens with ``battle <name> <type>`` lines (playable or not), then
lists factions much as descr_strat.txt does: ``faction NAME``, characters,
``army`` and ``unit <EDU type> exp N armour N weapon_lvl N`` lines, and later
the battle's deployment and win conditions. A unit the EDU doesn't have
stops the battle from loading.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import List, Tuple

UNIT_RE = re.compile(r"^\s*unit\s+(.+?)\s+(?:exp|soldiers)\s", re.I)


@dataclass
class Battle:
    folder: str
    path: Path
    name: str = ""
    factions: List[Tuple[str, int]] = field(default_factory=list)
    units: List[Tuple[str, str, int]] = field(default_factory=list)      # (unit, faction, line)
    playable: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"folder": self.folder, "name": self.name, "factions": [f for f, _l in self.factions],
                "units": len(self.units), "playable": self.playable}


def read(path: Path, folder: str) -> Battle:
    from ..formats.text import read_text
    b = Battle(folder, path)
    cur = ""
    for n, raw in enumerate(read_text(path).splitlines(), 1):
        line = raw.split(";", 1)[0].rstrip()
        if not line.strip():
            continue
        w = line.split()
        if w[0] == "battle" and len(w) > 1 and not b.name:
            b.name = w[1]
        elif w[0] == "playable":
            b.playable += [x for x in re.split(r"[,\s]+", " ".join(w[1:])) if x]
        elif w[0] == "faction" and len(w) > 1:
            cur = w[1].rstrip(",")
            b.factions.append((cur, n))
        else:
            m = UNIT_RE.match(line)
            if m:
                b.units.append((m.group(1).strip(), cur, n))
    return b


def find(mod) -> List[Battle]:
    """Every descr_battle.txt the mod and its base data have under world/maps/battle."""
    out, seen = [], set()
    for d in mod.data_dirs:
        root = d / "world" / "maps" / "battle"
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.name.lower() == "descr_battle.txt":
                rel = p.parent.relative_to(root).as_posix()
                if rel.lower() in seen:
                    continue
                seen.add(rel.lower())
                out.append(read(p, rel))
    return out
