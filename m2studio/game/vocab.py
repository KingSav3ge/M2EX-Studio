"""The fixed colours the campaign map is painted in, and the mod's climates.

Ground types and features are the same in every mod: the engine reads them
by colour. Climates are not - each mod declares its own in
descr_climates.txt - so they are read out of the mod.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc, strip_comment

Rgb = Tuple[int, int, int]


def pack(rgb) -> int:
    """A colour as one int, 0xRRGGBB."""
    return (int(rgb[0]) << 16) | (int(rgb[1]) << 8) | int(rgb[2])


def unpack(key: int) -> Rgb:
    return (key >> 16) & 255, (key >> 8) & 255, key & 255


@dataclass(frozen=True)
class Swatch:
    code: str
    label: str
    rgb: Rgb

    @property
    def key(self) -> int:
        return pack(self.rgb)


GROUND_TYPES: Tuple[Swatch, ...] = (
    Swatch("fertility_low", "Fertile low", (0, 128, 128)),
    Swatch("fertility_medium", "Fertile medium", (96, 160, 64)),
    Swatch("fertility_high", "Fertile high", (101, 124, 0)),
    Swatch("wilderness", "Wilderness", (0, 0, 0)),
    Swatch("hills", "Hills", (128, 128, 64)),
    Swatch("mountains_low", "Mountains low", (98, 65, 65)),
    Swatch("mountains_high", "Mountains high", (196, 128, 128)),
    Swatch("forest_sparse", "Forest sparse", (0, 128, 0)),
    Swatch("forest_dense", "Forest dense", (0, 64, 0)),
    Swatch("swamp", "Swamp", (0, 255, 128)),
    Swatch("beach", "Beach", (255, 255, 255)),
    Swatch("sea_shallow", "Sea shallow", (196, 0, 0)),
    Swatch("sea_deep", "Sea deep", (128, 0, 0)),
    Swatch("ocean", "Ocean", (64, 0, 0)),
    Swatch("impassable_land", "Impassable land", (64, 64, 64)),
    Swatch("impassable_sea", "Impassable sea", (0, 0, 64)),
)
GROUND = {s.code: s for s in GROUND_TYPES}
WATER_GROUND = ("sea_shallow", "sea_deep", "ocean", "impassable_sea")
#: ground a settlement or port cannot stand on
NO_STANDING_GROUND = ("impassable_land",) + WATER_GROUND

FEATURES: Tuple[Swatch, ...] = (
    Swatch("none", "None", (0, 0, 0)),
    Swatch("river", "River", (0, 0, 255)),
    Swatch("river_crossing", "River crossing", (0, 255, 255)),
    Swatch("river_source", "River source", (255, 255, 255)),
    Swatch("cliff", "Cliff", (255, 255, 0)),
    Swatch("volcano", "Volcano", (255, 0, 0)),
    Swatch("land_bridge", "Land bridge", (0, 255, 0)),
)
FEATURE = {s.code: s for s in FEATURES}
RIVER_PARTS = ("river", "river_crossing", "river_source")
#: features a settlement or port marker must never sit on
NOT_UNDER_MARKERS = ("river", "river_crossing", "river_source", "volcano")

#: marker pixels in map_regions.tga
SETTLEMENT_RGB: Rgb = (0, 0, 0)
PORT_RGB: Rgb = (255, 255, 255)
SETTLEMENT_KEY = pack(SETTLEMENT_RGB)
PORT_KEY = pack(PORT_RGB)

#: colours a vanilla engine accepts in map_regions.tga, sea and markers
#: included; M2EX lifts it
VANILLA_REGION_LIMIT = 200


@dataclass
class Climate:
    code: str
    label: str
    rgb: Optional[Rgb]
    heat: int = 0
    winter: bool = False
    index: int = 0

    @property
    def key(self) -> Optional[int]:
        return pack(self.rgb) if self.rgb else None


def read_climates(data_dir: Path) -> List[Climate]:
    """descr_climates.txt: a ``climates`` list giving the order, then one
    ``climate <code>`` block each with ``colour R G B``; display names from
    text/climates.txt (``{code}Name``)."""
    path = data_dir / "descr_climates.txt"
    if not path.is_file():
        return []
    doc = TextDoc.read(path)
    labels: Dict[str, str] = {}
    names = data_dir / "text" / "climates.txt"
    if names.is_file():
        for line in TextDoc.read(names).lines:
            m = re.match(r"\s*\{([^}]*)\}(.*)", line)
            if m:
                labels[m.group(1)] = m.group(2).strip()

    order: List[str] = []
    blocks: Dict[str, Climate] = {}
    depth = 0
    section: Optional[str] = None             # "list" or a climate code
    pending: Optional[str] = None
    for raw in doc.lines:
        line = strip_comment(raw)
        if not line:
            continue
        if line == "{":
            depth += 1
            if depth == 1 and pending:
                section = pending
                pending = None
            continue
        if line.startswith("}"):
            depth -= 1
            if depth == 0:
                section = None
            continue
        words = line.split()
        if depth == 0:
            if words[0] == "climates":
                pending = "list"
            elif words[0] == "climate" and len(words) > 1:
                pending = words[1]
                blocks[pending] = Climate(pending, labels.get(pending) or pending, None)
            continue
        if depth == 1 and section == "list":
            order.append(words[0])
        elif depth == 1 and section in blocks:
            c = blocks[section]
            if words[0] == "colour" and len(words) >= 4:
                try:
                    c.rgb = (int(words[1]), int(words[2]), int(words[3]))
                except ValueError:
                    pass
            elif words[0] == "heat" and len(words) >= 2 and words[1].isdigit():
                c.heat = int(words[1])
            elif words[0] == "winter":
                c.winter = True
    out = [blocks[c] for c in order if c in blocks]
    out += [c for code, c in blocks.items() if code not in order]
    for i, c in enumerate(out):
        c.index = i
    return out
