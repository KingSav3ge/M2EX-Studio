"""descr_terrain.txt and the geometry of the campaign map's layers.

The map is a grid of W x H tiles (descr_terrain's ``dimensions``). Each layer
image relates to that grid by one of a few rules:

  tile     W x H          one pixel per tile
  double   2W x 2H        a 2 x 2 block per tile
  centre   2W+1 x 2H+1    corner points around the tiles; the tile itself is
                          read at the point between its corners, (2x+1, 2y+1)

Image rows run top to bottom; the game's y runs bottom to top, so a tile at
image row r is at game y = H - 1 - r (and back again the same way).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np

from ..formats.text import TextDoc, strip_comment


@dataclass(frozen=True)
class LayerSpec:
    code: str
    file: str
    rule: str          # tile, double, centre, any
    required: bool
    label: str
    paintable: bool = True


LAYERS: Tuple[LayerSpec, ...] = (
    LayerSpec("regions", "map_regions.tga", "tile", True, "Regions"),
    LayerSpec("heights", "map_heights.tga", "centre", True, "Heights"),
    LayerSpec("ground_types", "map_ground_types.tga", "centre", True, "Ground types"),
    LayerSpec("climates", "map_climates.tga", "centre", True, "Climates"),
    LayerSpec("features", "map_features.tga", "tile", True, "Features"),
    LayerSpec("fog", "map_fog.tga", "centre", False, "Fog"),
    LayerSpec("trade_routes", "map_trade_routes.tga", "tile", False, "Trade routes"),
    LayerSpec("roughness", "map_roughness.tga", "double", False, "Roughness"),
    LayerSpec("water_surface", "water_surface.tga", "any", False, "Water surface", False),
    LayerSpec("fe", "map_FE.tga", "any", False, "Front-end map", False),
)
LAYER: Dict[str, LayerSpec] = {s.code: s for s in LAYERS}
PAINTABLE = tuple(s.code for s in LAYERS if s.paintable)


def layer_size(rule: str, w: int, h: int) -> Optional[Tuple[int, int]]:
    """(width, height) in pixels a layer of ``rule`` must have."""
    if rule == "tile":
        return w, h
    if rule == "double":
        return 2 * w, 2 * h
    if rule == "centre":
        return 2 * w + 1, 2 * h + 1
    return None


def block_span(rule: str, x: int, y: int) -> Tuple[int, int, int, int]:
    """The pixels painting tile (x, y) covers on a layer, as inclusive
    (x0, y0, x1, y1). A centre layer's tile owns its centre point and the
    corner points to its right and below; the first row and column also own
    the outer edge so a full repaint leaves no stray border."""
    if rule == "tile":
        return x, y, x, y
    if rule == "double":
        return 2 * x, 2 * y, 2 * x + 1, 2 * y + 1
    return (2 * x if x == 0 else 2 * x + 1, 2 * y if y == 0 else 2 * y + 1,
            2 * x + 2, 2 * y + 2)


def tile_pixels(rule: str, tiles_x: np.ndarray, tiles_y: np.ndarray,
                img_w: int) -> np.ndarray:
    """Flat pixel indices covering the given tiles on a layer, every pixel of
    every tile's block, as one int64 array (duplicates removed)."""
    tx = np.asarray(tiles_x, dtype=np.int64)
    ty = np.asarray(tiles_y, dtype=np.int64)
    if rule == "tile":
        return np.unique(ty * img_w + tx)
    if rule == "double":
        xs = np.concatenate([2 * tx, 2 * tx + 1, 2 * tx, 2 * tx + 1])
        ys = np.concatenate([2 * ty, 2 * ty, 2 * ty + 1, 2 * ty + 1])
        return np.unique(ys * img_w + xs)
    # centre: 2x2 block at (2x+1, 2y+1) .. (2x+2, 2y+2), plus the outer edge
    xs = [2 * tx + 1, 2 * tx + 2, 2 * tx + 1, 2 * tx + 2]
    ys = [2 * ty + 1, 2 * ty + 1, 2 * ty + 2, 2 * ty + 2]
    left = tx == 0
    top = ty == 0
    if left.any():
        xs += [np.zeros(left.sum(), np.int64)] * 2
        ys += [2 * ty[left] + 1, 2 * ty[left] + 2]
    if top.any():
        xs += [2 * tx[top] + 1, 2 * tx[top] + 2]
        ys += [np.zeros(top.sum(), np.int64)] * 2
    corner = left & top
    if corner.any():
        xs.append(np.zeros(1, np.int64))
        ys.append(np.zeros(1, np.int64))
    return np.unique(np.concatenate(ys) * img_w + np.concatenate(xs))


def tile_view(pixels: np.ndarray, rule: str, w: int, h: int) -> np.ndarray:
    """A layer read at its sample points: (h, w, 3), one value per tile.
    A view where the layout allows it, so it is cheap."""
    if rule == "tile":
        return pixels[:h, :w]
    if rule == "double":
        return pixels[0:2 * h:2, 0:2 * w:2]
    return pixels[1:2 * h + 1:2, 1:2 * w + 1:2]


@dataclass
class Terrain:
    width: int = 0
    height: int = 0
    min_sea_height: float = 0.0
    max_land_height: float = 0.0
    roughness_min: float = 0.0
    roughness_max: float = 0.0
    fractal_multiplier: float = 0.0
    latitude_min: float = 0.0
    latitude_max: float = 0.0
    doc: Optional[TextDoc] = field(default=None, repr=False)

    #: (block, key) -> attribute
    FIELDS = {
        ("dimensions", "width"): "width",
        ("dimensions", "height"): "height",
        ("heights", "min_sea_height"): "min_sea_height",
        ("heights", "max_land_height"): "max_land_height",
        ("roughness", "min"): "roughness_min",
        ("roughness", "max"): "roughness_max",
        ("fractal", "multiplier"): "fractal_multiplier",
        ("lattitude", "min"): "latitude_min",       # the game's spelling
        ("lattitude", "max"): "latitude_max",
    }

    @classmethod
    def parse(cls, doc: TextDoc) -> "Terrain":
        t = cls(doc=doc)
        for (block, key), line_no in _fields(doc).items():
            attr = cls.FIELDS.get((block, key))
            if attr is None:
                continue
            words = strip_comment(doc.lines[line_no]).split()
            if len(words) < 2:
                continue
            try:
                v = float(words[1])
            except ValueError:
                continue
            setattr(t, attr, int(v) if attr in ("width", "height") else v)
        return t

    @classmethod
    def read(cls, path: Path) -> "Terrain":
        return cls.parse(TextDoc.read(path))

    def game_y(self, image_y: int) -> int:
        return self.height - 1 - image_y

    image_y = game_y

    def set(self, attr: str, value) -> None:
        """Change one value, in the file's own text too."""
        setattr(self, attr, value)
        if self.doc is None:
            return
        where = _fields(self.doc)
        for (block, key), a in self.FIELDS.items():
            if a != attr:
                continue
            text = (str(int(value)) if attr in ("width", "height")
                    else f"{float(value):.3f}")
            if (block, key) in where:
                i = where[(block, key)]
                line = self.doc.lines[i]
                m = re.match(r"(\s*\S+\s+)(\S+)(.*)", line)
                self.doc.set(i, m.group(1) + text + m.group(3) if m else f"\t{key}  {text}")
            else:
                self.doc.append([block, "{", f"\t{key}  {text}", "}"])
            return

    def text(self) -> TextDoc:
        """The document to save: the original edited, or a fresh one."""
        if self.doc is not None:
            return self.doc
        doc = TextDoc.new()
        for block, keys in (("dimensions", ("width", "height")),
                            ("heights", ("min_sea_height", "max_land_height")),
                            ("roughness", ("min", "max")),
                            ("fractal", ("multiplier",)),
                            ("lattitude", ("min", "max"))):
            doc.append([block, "{"])
            for k in keys:
                v = getattr(self, self.FIELDS[(block, k)])
                doc.append([f"\t{k}  {int(v) if block == 'dimensions' else f'{v:.3f}'}"])
            doc.append(["}"])
        self.doc = doc
        return doc


def _fields(doc: TextDoc) -> Dict[Tuple[str, str], int]:
    """(block, key) -> line number for every ``key value`` line inside a
    top-level ``block { }`` of descr_terrain."""
    out: Dict[Tuple[str, str], int] = {}
    block: Optional[str] = None
    pending: Optional[str] = None
    depth = 0
    for i, raw in enumerate(doc.lines):
        line = strip_comment(raw)
        if not line:
            continue
        # a block name and its brace may share a line: "heights {"
        for token in re.findall(r"\{|\}|[^\s{}]+(?:\s+[^\s{}]+)*", line):
            if token == "{":
                depth += 1
                if depth == 1:
                    block, pending = pending, None
            elif token == "}":
                depth = max(0, depth - 1)
                if depth == 0:
                    block = None
            elif depth == 0:
                pending = token.split()[0]
            elif depth == 1 and block:
                out.setdefault((block, token.split()[0]), i)
    return out


def tile_blocks(rule: str, tiles_x: np.ndarray, tiles_y: np.ndarray,
                img_w: int) -> Tuple[np.ndarray, np.ndarray]:
    """(pixel indices, owner): every pixel of every given tile's block, and
    for each pixel the position in ``tiles_x`` of the tile it belongs to.
    Tiles should be distinct; blocks of distinct tiles never overlap."""
    tx = np.asarray(tiles_x, dtype=np.int64)
    ty = np.asarray(tiles_y, dtype=np.int64)
    n = len(tx)
    own = np.arange(n, dtype=np.int64)
    if rule == "tile":
        return ty * img_w + tx, own
    if rule == "double":
        xs = [2 * tx, 2 * tx + 1, 2 * tx, 2 * tx + 1]
        ys = [2 * ty, 2 * ty, 2 * ty + 1, 2 * ty + 1]
        owners = [own] * 4
    else:
        xs = [2 * tx + 1, 2 * tx + 2, 2 * tx + 1, 2 * tx + 2]
        ys = [2 * ty + 1, 2 * ty + 1, 2 * ty + 2, 2 * ty + 2]
        owners = [own] * 4
        left, top = tx == 0, ty == 0
        if left.any():
            xs += [np.zeros(int(left.sum()), np.int64)] * 2
            ys += [2 * ty[left] + 1, 2 * ty[left] + 2]
            owners += [own[left]] * 2
        if top.any():
            xs += [2 * tx[top] + 1, 2 * tx[top] + 2]
            ys += [np.zeros(int(top.sum()), np.int64)] * 2
            owners += [own[top]] * 2
        corner = left & top
        if corner.any():
            xs.append(np.zeros(int(corner.sum()), np.int64))
            ys.append(np.zeros(int(corner.sum()), np.int64))
            owners.append(own[corner])
    return np.concatenate(ys) * img_w + np.concatenate(xs), np.concatenate(owners)
