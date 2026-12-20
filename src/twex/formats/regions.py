"""descr_regions.txt, for both games.

M2EX records end with a religions line; REX records don't. Records are found
by their colour line, so either layout reads with the same code. A record
may carry a "legion: <name>" line after the region's name (Rome's files
have it, and M2EX mods use it too); it is skipped.

M2EX and REX also read a short record for a wasteland: a region with no
settlement, owner or economy, cityless on purpose. It is the region's name,
the word ``wasteland`` and the colour line (a full record with ``wasteland``
as its settlement is one too). Region.wasteland says which they are.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import List, Optional, Tuple

from .text import clean_lines

_RGB = re.compile(r"^(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})$")


@dataclass
class Region:
    name: str
    settlement: str
    creator: str
    rebels: str
    rgb: Tuple[int, int, int]
    resources: List[str] = field(default_factory=list)
    triumph: int = 0
    farm_level: int = 0
    religions: Optional[str] = None
    line: int = 0

    @property
    def wasteland(self) -> bool:
        """Cityless on purpose: ``wasteland`` where the settlement goes."""
        return self.settlement.lower() == "wasteland"


def parse_regions(text: str) -> List[Region]:
    lines = [(n, s) for n, s in clean_lines(text) if not s.lower().startswith("legion:")]
    out: List[Region] = []
    for i, (_, s) in enumerate(lines):
        m = _RGB.match(s)
        if not m:
            continue
        if i >= 2 and lines[i - 1][1].lower() == "wasteland" and not _RGB.match(lines[i - 2][1]) \
                and " " not in lines[i - 2][1]:
            # the short wasteland record: name, wasteland, colour
            out.append(Region(name=lines[i - 2][1], settlement="wasteland", creator="", rebels="",
                              rgb=tuple(int(g) for g in m.groups()), line=lines[i - 2][0]))
            continue
        if i < 4 or i + 3 >= len(lines):
            continue

        def num(j: int) -> int:
            try:
                return int(lines[j][1].split()[0])
            except (ValueError, IndexError):
                return 0

        r = Region(name=lines[i - 4][1], settlement=lines[i - 3][1], creator=lines[i - 2][1],
                   rebels=lines[i - 1][1], rgb=tuple(int(g) for g in m.groups()),
                   resources=[t.strip() for t in lines[i + 1][1].split(",") if t.strip() and t.strip() != "none"],
                   triumph=num(i + 2), farm_level=num(i + 3), line=lines[i - 4][0])
        if i + 4 < len(lines) and lines[i + 4][1].lower().startswith("religions"):
            r.religions = lines[i + 4][1]
        out.append(r)
    return out
