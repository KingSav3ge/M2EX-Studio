"""One pass over map_regions.tga for the checks: how many tiles each colour
has, and where the settlement (black) and port (white) tiles are and which
region each sits in.

A settlement or port tile has no colour of its own, so its region is taken
from the tiles around it: the commonest region colour among its eight
neighbours. Pure Python; a 4080 x 2040 map takes a few seconds.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .tga import Image

RGB = Tuple[int, int, int]
SEA: RGB = (41, 140, 233)
CITY: RGB = (0, 0, 0)
PORT: RGB = (255, 255, 255)
_SPECIAL = (bytes(CITY), bytes(PORT))


def is_sea(c) -> bool:
    """Both engines take red 41 with green 140 (sea) or 141 (a lake) as water, whatever the blue."""
    return c[0] == 41 and c[1] in (140, 141)


@dataclass
class MapScan:
    width: int
    height: int
    tiles: Dict[RGB, int] = field(default_factory=dict)             # colour -> tiles
    first: Dict[RGB, Tuple[int, int]] = field(default_factory=dict)  # colour -> first tile, from the top
    cities: Dict[Optional[RGB], List[Tuple[int, int]]] = field(default_factory=dict)   # region colour -> tiles
    ports: Dict[Optional[RGB], List[Tuple[int, int]]] = field(default_factory=dict)
    dry_ports: List[Tuple[int, int]] = field(default_factory=list)   # port tiles with no sea tile around them


def _owner(img: Image, x: int, y: int) -> Optional[RGB]:
    around: Counter = Counter()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            nx, ny = x + dx, y + dy
            if (dx or dy) and 0 <= nx < img.width and 0 <= ny < img.height:
                c = img.pixel(nx, ny)
                if c not in _SPECIAL and not is_sea(c):
                    around[c] += 1
    return tuple(around.most_common(1)[0][0]) if around else None


def _by_sea(img: Image, x: int, y: int) -> bool:
    return any(is_sea(img.pixel(x + dx, y + dy)) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
               if (dx or dy) and 0 <= x + dx < img.width and 0 <= y + dy < img.height)


def scan(img: Image) -> MapScan:
    out = MapScan(img.width, img.height)
    w, rgb = img.width, img.rgb
    row_len = w * 3
    tiles: Counter = Counter()
    city, port = bytes(CITY), bytes(PORT)
    for y in range(img.height):
        row = rgb[y * row_len:(y + 1) * row_len]
        cells = [row[i:i + 3] for i in range(0, row_len, 3)]
        seen = Counter(cells)
        for c in seen:
            if c not in tiles:
                out.first[tuple(c)] = (cells.index(c), y)
        tiles.update(seen)
        for special, into in ((city, out.cities), (port, out.ports)):
            if special in seen:
                x = -1
                for _ in range(seen[special]):
                    x = cells.index(special, x + 1)
                    into.setdefault(_owner(img, x, y), []).append((x, y))
                    if special == port and not _by_sea(img, x, y):
                        out.dry_ports.append((x, y))
    out.tiles = {tuple(c): n for c, n in tiles.items()}
    return out
