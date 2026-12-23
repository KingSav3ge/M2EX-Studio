"""Changing the size of a whole campaign map: tiles added or taken away at the sides, or every tile made into several.

Everything that holds a map coordinate moves with it: every layer, map_heights.hgt, descr_terrain.txt, and in every
campaign on this map descr_strat.txt, descr_events.txt, descr_disasters.txt and the script lines that name a tile; for the
base map also the historic battles, the custom battle locations, TWEX's own models of places.
Squirrel and Lua scripts compute their coordinates, so their lines are listed, never changed.

Sizes and places here are in image order (row 0 is the north edge) unless it says game: there y counts from the south.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from ..formats import hgt, tga
from ..formats.text import TextDoc
from ..game import vocab
from ..game.strat import StratFile
from ..game.terrain import LAYERS, Terrain, layer_size
from .mapdoc import HGT_NAME, RWM_NAME, MapDoc, StudioError
from .save import FileChange, SavePlan

HEIGHT_PNG = "map_heights_ex.png"
MAX_FACTOR = 8
ROWS = 512                                          # rows worked on at a time, so a big map fits in memory


@dataclass
class ResizePlan:
    plan: SavePlan
    size: Tuple[int, int]
    refused: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    lines: Dict[str, int] = field(default_factory=dict)      # file: lines whose coordinates moved
    left: List[str] = field(default_factory=list)            # scripts for people to look at: file:line: text
    move: Optional["Sides | Finer"] = None


# ---------------------------------------------------------------------------
# where a tile goes

class _Move:
    w: int
    h: int
    nw: int
    nh: int

    def image(self, x: int, y: int) -> Tuple[int, int]:
        raise NotImplementedError

    def game(self, x: int, y: int) -> Tuple[int, int]:
        nx, ny = self.image(x, self.h - 1 - y)
        return nx, self.nh - 1 - ny

    def inside(self, x: int, y: int) -> bool:
        """whether a place of the old map (game coordinates) is still on the map"""
        nx, ny = self.game(x, y)
        return 0 <= nx < self.nw and 0 <= ny < self.nh

    def rect(self, x0: int, y0: int, x1: int, y1: int) -> Tuple[int, int, int, int]:
        """the tiles x0..x1, y0..y1 (game coordinates, the last ones included)"""
        raise NotImplementedError

    def far(self, r: int) -> int:
        return r


class Sides(_Move):
    """Tiles added (or taken away, below 0) at each side."""

    def __init__(self, w, h, north=0, south=0, west=0, east=0):
        self.w, self.h, self.north, self.south, self.west, self.east = w, h, north, south, west, east
        self.nw, self.nh = w + west + east, h + north + south

    def image(self, x, y):
        return x + self.west, y + self.north

    def rect(self, x0, y0, x1, y1):
        return x0 + self.west, y0 + self.south, x1 + self.west, y1 + self.south


class Finer(_Move):
    """The same land on more tiles. A tile becomes a block of tiles; what stood on it goes to the block's middle."""

    def __init__(self, w, h, factor: float):
        self.w, self.h, self.factor = w, h, factor
        self.nw, self.nh = int(w * factor + 0.5), int(h * factor + 0.5)

    def image(self, x, y):
        return ((2 * x + 1) * self.nw) // (2 * self.w), ((2 * y + 1) * self.nh) // (2 * self.h)

    def source(self) -> Tuple[np.ndarray, np.ndarray]:
        """the old column of each new column, and the old row of each new row"""
        return (((2 * np.arange(self.nw, dtype=np.int64) + 1) * self.w) // (2 * self.nw),
                ((2 * np.arange(self.nh, dtype=np.int64) + 1) * self.h) // (2 * self.nh))

    def rect(self, x0, y0, x1, y1):
        def span(a, b, src):                        # past the edge a tile is as wide as elsewhere
            n, old = len(src), len(src) / self.factor
            lo = int(np.searchsorted(src, a, "left")) if 0 <= a < old else round(a * self.factor)
            hi = int(np.searchsorted(src, b, "right")) - 1 if 0 <= b < old else round((b + 1) * self.factor) - 1
            return lo, max(lo, hi)
        xs, ys = self.source()
        a, b = span(x0, x1, xs)
        c, d = span(y0, y1, self.h - 1 - ys[::-1])
        return a, c, b, d

    def far(self, r):
        return max(r, round(r * self.factor)) if r > 0 else r


# ---------------------------------------------------------------------------
# the plan

def plan(doc: MapDoc, north: int = 0, south: int = 0, west: int = 0, east: int = 0, factor: Optional[float] = None) -> ResizePlan:
    if doc.unsaved():
        raise StudioError("Save or undo your changes first: resizing writes the map files directly.")
    W, H = doc.width, doc.height
    if factor is not None:
        if any((north, south, west, east)):
            raise StudioError("Give the sides or the number of times, not both: do one, then the other.")
        if not 1 < factor <= MAX_FACTOR:
            raise StudioError(f"The number of times goes from just over 1 to {MAX_FACTOR}.")
        mv: _Move = Finer(W, H, factor)
    else:
        if not any((north, south, west, east)):
            raise StudioError("Every side is 0: nothing to resize.")
        mv = Sides(W, H, north, south, west, east)
    nw, nh = mv.nw, mv.nh
    if (nw, nh) == (W, H):
        raise StudioError("The map would stay as large as it is.")
    if nw < 8 or nh < 8:
        raise StudioError(f"A {nw} x {nh} map is too small.")
    if nw > 32767 or nh > 32767:
        raise StudioError(f"A {nw} x {nh} map is larger than a TGA layer can hold.")
    rp = ResizePlan(SavePlan(doc.mod.root, f"resize map to {nw} x {nh}"), (nw, nh), move=mv)
    strats = {doc.campaign: doc.strat} if doc.strat else {}
    strats.update(doc.other_strats())
    if isinstance(mv, Sides):
        _fallen(doc, mv, strats, rp)
        if rp.refused:
            return rp
    for spec in LAYERS:
        if doc.layers[spec.code].present and spec.rule != "any" and doc.layers[spec.code].problem:
            raise StudioError(f"{spec.file} has a problem ({doc.layers[spec.code].problem}); fix it before resizing.")
    if doc.signed_mode and not doc.signed_usable():
        raise StudioError(f"{doc.signed.problem} Fix it before resizing.")
    png = doc.map_dir / HEIGHT_PNG
    if png.is_file():
        if not doc.signed_mode:
            raise StudioError(f"This map's heights are in {HEIGHT_PNG}, which TWEX can't resize. Save the map once in the engine's "
                              f"map editor, so that there is a {HGT_NAME}, and try again.")
        rp.plan.changes.append(FileChange(doc.mod.rel(png), "delete", None, "heights for the old size"))
        rp.notes.append(f"{HEIGHT_PNG} is taken away: it has the old size, and the heights come from {HGT_NAME}.")

    ports: Dict[Tuple[int, int], Tuple[int, int]] = {}
    out = _padded(doc, mv) if isinstance(mv, Sides) else _finer(doc, mv, ports)
    jobs = []
    for spec in LAYERS:
        if spec.code in out:
            a = out[spec.code]
            assert (a.shape[1], a.shape[0]) == layer_size(spec.rule, nw, nh), (spec.code, a.shape)
            jobs.append((spec, doc.layers[spec.code]))
    for (spec, layer), data in zip(jobs, tga.encode_many((out.pop(s.code), y.layout) for s, y in jobs)):
        rp.plan.changes.append(FileChange(doc.mod.rel(layer.path), "write", data, f"{spec.label} resized"))
    if doc.signed_mode:                              # after map_heights.tga: the engine takes the newer of the two
        a = _padded_heights(doc, mv) if isinstance(mv, Sides) else _finer_heights(doc.signed.samples[::-1], mv)[::-1]
        rp.plan.changes.append(FileChange(doc.mod.rel(doc.signed.path), "write", hgt.encode(np.ascontiguousarray(a)), "Heights resized"))

    terrain = Terrain.parse(doc.terrain.text().copy())
    lat = (terrain.latitude_max - terrain.latitude_min) / H
    terrain.set("width", nw)
    terrain.set("height", nh)
    if isinstance(mv, Sides) and lat > 0 and (mv.north or mv.south):
        # places keep their latitude
        terrain.set("latitude_min", max(-90.0, terrain.latitude_min - lat * mv.south))
        terrain.set("latitude_max", min(90.0, terrain.latitude_max + lat * mv.north))
    rp.plan.changes.append(FileChange(doc.mod.rel(doc.map_dir / "descr_terrain.txt"), "write", terrain.doc.encode(), "new map size"))
    for sf in strats.values():
        copy = StratFile(sf.doc.copy())
        n = copy.remap(mv.game)
        if n:
            _text(doc, rp, sf.doc.path, copy.doc.encode(), n)
    _other_files(doc, mv, rp, ports)
    rwm = doc.map_dir / RWM_NAME
    if rwm.is_file():
        rp.plan.changes.append(FileChange(doc.mod.rel(rwm), "delete", None, "the game's compiled map is out of date"))
    _say(doc, mv, rp)
    return rp


def _text(doc, rp: ResizePlan, path: Path, data: bytes, n: int) -> None:
    rel = doc.mod.rel(path)
    rp.lines[rel] = n
    rp.plan.changes.append(FileChange(rel, "write", data, f"{n} coordinate line(s) moved with the map"))


def _fallen(doc: MapDoc, mv: Sides, strats, rp: ResizePlan) -> None:
    """What would fall off a map that gets smaller."""
    def kept(x: int, y: int) -> bool:
        nx, ny = mv.image(x, y)
        return 0 <= nx < mv.nw and 0 <= ny < mv.nh
    for m in doc.markers():
        if not kept(m.x, m.y):
            rp.refused.append(f"{doc.label(m.region) if m.region else 'A province'}'s {m.kind} at {m.x},{m.y}")
    for c, sf in strats.items():
        for o in sf.objects:
            if not kept(*doc.image_xy(o.x, o.y)):
                rp.refused.append(f"{c}: {o.kind} {o.type} at {o.x},{o.y}".replace("  ", " "))
        for ch in sf.characters():
            if not kept(*doc.image_xy(ch.x, ch.y)):
                rp.refused.append(f"{c}: {ch.name} ({ch.faction}) at {ch.x},{ch.y}")


def _say(doc: MapDoc, mv: _Move, rp: ResizePlan) -> None:
    fe = [s.file for s in LAYERS if s.rule == "any" and doc.layers[s.code].present]
    for f in fe:
        rp.notes.append(f"{f} keeps its own size: it is a picture, not a tile layer.")
    if isinstance(mv, Finer):
        rp.notes.append("Everything is as far apart in tiles as the map is finer, so armies, ships and agents need more turns: raise "
                        "their movement points (starting_action_points in descr_character.txt) if you don't want that.")
        rp.notes.append("The coast keeps the steps of the old tiles. Smooth it by hand where it shows.")
    else:
        rp.notes.append("The radar maps and the menu's faction maps still show the old edges. twex radar draw draws the radar maps again.")
    rp.notes.append("Saved games from before don't fit the new map.")
    if rp.left:
        rp.notes.append(f"{len(rp.left)} script file(s) may hold coordinates and are not changed; see the list.")


# ---------------------------------------------------------------------------
# layers: tiles at the sides

def sea_fill(doc: MapDoc) -> Dict[str, Tuple[int, int, int]]:
    """The colour each layer gets in new open sea: what that layer most often holds on this map's water tiles."""
    out = dict(doc.water_colours())
    mask = doc.water
    for code in ("climates", "fog", "features", "trade_routes", "roughness"):
        if not doc.usable(code):
            continue
        if code in ("features", "trade_routes", "roughness"):
            out[code] = (0, 0, 0)
            continue
        k = doc.tile_keys(code)[mask] if mask.any() else doc.tile_keys(code).ravel()
        vals, counts = np.unique(k, return_counts=True)
        out[code] = vocab.unpack(int(vals[np.argmax(counts)]))
    return out


def _pad(a: np.ndarray, mv: Sides, f: int, fill) -> np.ndarray:
    """crop the sides below 0, then pad those above"""
    a = a[max(0, -mv.north) * f:a.shape[0] - max(0, -mv.south) * f, max(0, -mv.west) * f:a.shape[1] - max(0, -mv.east) * f]
    top, left = max(0, mv.north) * f, max(0, mv.west) * f
    out = np.empty((a.shape[0] + top + max(0, mv.south) * f, a.shape[1] + left + max(0, mv.east) * f, *a.shape[2:]), a.dtype)
    out[:] = fill
    out[top:top + a.shape[0], left:left + a.shape[1]] = a
    return out


def _padded(doc: MapDoc, mv: Sides) -> Dict[str, np.ndarray]:
    fills = sea_fill(doc)
    return {s.code: _pad(doc.layers[s.code].pixels, mv, 1 if s.rule == "tile" else 2, fills.get(s.code, (0, 0, 0)))
            for s in LAYERS if s.rule != "any" and doc.layers[s.code].present}


def _padded_heights(doc: MapDoc, mv: Sides) -> np.ndarray:
    wet = doc.signed_tiles()[doc.water]
    wet = wet[wet < 0]
    deep = float(np.median(wet)) if len(wet) else min(doc.terrain.min_sea_height / 2, -1.0)
    return _pad(doc.signed_view(), mv, 2, np.float32(deep))[::-1]


# ---------------------------------------------------------------------------
# layers: finer tiles

def _corner_index(new: int, src: np.ndarray) -> np.ndarray:
    """For each point of a corner layer (2 x new + 1 of them), the old point whose colour it takes: a new tile's centre
    that of the old tile it comes from, and a point between tiles of two old ones the corner between these."""
    out = np.empty(2 * new + 1, np.int64)
    out[1::2] = 2 * src + 1
    out[0], out[-1] = 0, 2 * src[-1] + 2
    a, b = src[:-1], src[1:]
    out[2:-1:2] = np.where(a == b, 2 * a + 1, 2 * b)
    return out


def _finer(doc: MapDoc, mv: Finer, ports: dict) -> Dict[str, np.ndarray]:
    sx, sy = mv.source()
    cx, cy = _corner_index(mv.nw, sx), _corner_index(mv.nh, sy)
    dx = ((2 * np.arange(2 * mv.nw, dtype=np.int64) + 1) * mv.w) // (2 * mv.nw)
    dy = ((2 * np.arange(2 * mv.nh, dtype=np.int64) + 1) * mv.h) // (2 * mv.nh)
    out = {}
    for s in LAYERS:
        px = doc.layers[s.code].pixels
        if s.rule == "any" or not doc.layers[s.code].present:
            continue
        if s.code == "regions":
            out[s.code] = _finer_regions(doc, mv, sx, sy, ports)
        elif s.code == "features":
            out[s.code] = _finer_features(doc, mv)
        elif s.rule == "tile":
            out[s.code] = px[sy][:, sx]
        elif s.rule == "double":
            out[s.code] = px[dy][:, dx]
        else:
            out[s.code] = px[cy][:, cx]
            if s.code == "heights":
                _smooth_land(px, out[s.code], mv)
    return out


def _between(n_old: int, n_new: int) -> Tuple[np.ndarray, np.ndarray]:
    """for each new point of a corner grid, the old point before it and how far it is to the next"""
    at = np.arange(n_new, dtype=np.float64) * (n_old - 1) / (n_new - 1)
    low = np.minimum(at.astype(np.int64), n_old - 2)
    return low, (at - low).astype(np.float32)


def _blend(old: np.ndarray, cls_old: np.ndarray, pick: Callable[[slice], np.ndarray], shape, store) -> None:
    """Heights between the old points, each new point from the old ones on its own side of the coast."""
    y0, ty = _between(old.shape[0], shape[0])
    x0, tx = _between(old.shape[1], shape[1])
    for a in range(0, shape[0], ROWS):
        part = slice(a, min(a + ROWS, shape[0]))
        mine = pick(part)
        total, weight = np.zeros(mine.shape, np.float32), np.zeros(mine.shape, np.float32)
        for oy, wy in ((0, 1 - ty[part]), (1, ty[part])):
            for ox, wx in ((0, 1 - tx), (1, tx)):
                rows, cols = y0[part] + oy, x0 + ox
                w = (wy[:, None] * wx[None]) * (cls_old[rows][:, cols] == mine)
                total += w * old[rows][:, cols]
                weight += w
        store(part, total, weight)


def _smooth_land(px: np.ndarray, new: np.ndarray, mv: Finer) -> None:
    """map_heights.tga: land is a grey; sea is a blue or black and stays as it is."""
    def land(b):
        return (b[..., 0] == b[..., 1]) & (b[..., 1] == b[..., 2]) & (b[..., 0] > 0)

    def pick(part):
        return land(new[part])

    def store(part, total, weight):
        ok = pick(part) & (weight > 1e-3)
        v = np.maximum(1, np.rint(total[ok] / weight[ok])).astype(np.uint8)
        new[part][ok] = v[:, None]
    _blend(px[..., 0].astype(np.float32), land(px), pick, new.shape[:2], store)


def _finer_heights(old: np.ndarray, mv: Finer) -> np.ndarray:
    """map_heights.hgt, north row first: above 0 is land, and stays so."""
    sx, sy = mv.source()
    cx, cy = _corner_index(mv.nw, sx), _corner_index(mv.nh, sy)
    new = old[cy][:, cx]
    land = old > 0

    def store(part, total, weight):
        ok = weight > 1e-3
        new[part][ok] = total[ok] / weight[ok]
    _blend(old, land, lambda part: new[part] > 0, new.shape, store)
    return new


SIDES = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}


def _run(mv: Finer, x: int, y: int, side: str):
    """The new tiles from the middle of an old tile's block to its edge on a side."""
    dx, dy = SIDES[side]
    sx, sy = mv.source_lists
    nx, ny = mv.image(x, y)
    while True:
        yield nx, ny
        nx, ny = nx + dx, ny + dy
        if not (0 <= nx < mv.nw and 0 <= ny < mv.nh) or sx[nx] != x or sy[ny] != y:
            return


def _finer_regions(doc: MapDoc, mv: Finer, sx, sy, ports: dict) -> np.ndarray:
    mv.source_lists = (sx.tolist(), sy.tolist())
    px = doc.layers["regions"].pixels.copy()
    put = []
    for m in doc.markers():
        r = doc.region_named.get(m.region) if m.region else None
        rgb = r.rgb if r else _beside(doc, m.x, m.y)
        if rgb is None:
            raise StudioError(f"The {m.kind} pixel at {m.x},{m.y} has no province beside it; fix it before resizing.")
        px[m.y, m.x] = rgb
        at = mv.image(m.x, m.y)
        if m.kind == "port":                        # on the coast: the last tile of its block before the sea
            dock = doc.dock(m.x, m.y)
            if dock:
                at = list(_run(mv, m.x, m.y, dock[0]))[-1]
            ports[doc.game_xy(m.x, m.y)] = (at[0], mv.nh - 1 - at[1])
        put.append((at, vocab.SETTLEMENT_RGB if m.kind == "settlement" else vocab.PORT_RGB))
    out = px[sy][:, sx]
    for (x, y), rgb in put:
        out[y, x] = rgb
    return out


def _beside(doc: MapDoc, x: int, y: int):
    for dx, dy in SIDES.values():
        if doc.on_map(x + dx, y + dy):
            r = doc.region_of_key.get(int(doc.keys[y + dy, x + dx]))
            if r:
                return r.rgb
    return None


def _finer_features(doc: MapDoc, mv: Finer) -> np.ndarray:
    """Rivers, cliffs and land bridges stay one tile wide: each old tile is one new tile, joined to those it touched."""
    old = doc.tile_keys("features")
    out = np.zeros((mv.nh, mv.nw, 3), np.uint8)
    sx, sy = mv.source()
    mv.source_lists = (sx.tolist(), sy.tolist())
    river = {vocab.FEATURE[c].key for c in vocab.RIVER_PARTS}
    source, bridge = vocab.FEATURE["river_source"].key, vocab.FEATURE["land_bridge"].key
    ys, xs = np.nonzero(old)
    dots, mouths = {}, []
    for x, y in zip(xs.tolist(), ys.tolist()):
        k = int(old[y, x])
        at = mv.image(x, y)
        dots[at] = vocab.unpack(k)
        line = vocab.FEATURE["river"].rgb if k in river else vocab.unpack(k)
        group = river if k in river else {k}
        joined = []
        for side, (dx, dy) in SIDES.items():
            nx, ny = x + dx, y + dy
            if doc.on_map(nx, ny) and int(old[ny, nx]) in group:
                joined.append(side)
                if side in "ES":                    # each pair once
                    bx, by = mv.image(nx, ny)
                    out[at[1]:by + 1, at[0]:bx + 1] = line
        # a river's mouth reaches the water, and a land bridge the land
        here, ends = bool(doc.water[y, x]), []
        near = {s: bool(doc.water[y + dy, x + dx]) for s, (dx, dy) in SIDES.items() if doc.on_map(x + dx, y + dy)}
        if k in river and k != source and not here and len(joined) < 2 and not any(near[s] for s in joined):
            ends = [s for s, wet in near.items() if wet]
            ahead = OPPOSITE[joined[0]] if joined else ""
            ends = [ahead] if ahead in ends else ends[:1]
        elif k == bridge and here:
            ends = [s for s, wet in near.items() if not wet and s not in joined]
        for s in ends:
            path = list(_run(mv, x, y, s))
            if k == bridge:
                for nx, ny in path:
                    out[ny, nx] = line
            else:
                back = mv.image(x + SIDES[joined[0]][0], y + SIDES[joined[0]][1]) if joined else None
                mouths.append((path, back))
    for (x, y), rgb in dots.items():
        out[y, x] = rgb
    for path, back in mouths:
        _mouth(out, path, back, vocab.FEATURE["river"].rgb)
    return out


def _mouth(out: np.ndarray, path, back, rgb) -> None:
    """Lead a river's last tile on to the water. Where that would run beside the river itself and close a loop, the river
    turns off to the water one step further on instead."""
    h, w = out.shape[:2]

    def wet(x, y):
        return 0 <= x < w and 0 <= y < h and bool(out[y, x, 2])            # every river colour has blue, no other has

    for i, (x, y) in enumerate(path[1:], 1):
        beside = [(x + dx, y + dy) for dx, dy in SIDES.values() if (x + dx, y + dy) != path[i - 1] and wet(x + dx, y + dy)]
        if beside:
            px, py = path[i - 1]
            others = [(px + dx, py + dy) for dx, dy in SIDES.values() if wet(px + dx, py + dy)]
            if i == 1 and others == [back] and len(beside) == 1 and tuple(out[py, px]) == rgb \
                    and abs(beside[0][0] - back[0]) + abs(beside[0][1] - back[1]) == 1:
                out[py, px] = 0
                out[y, x] = rgb
            return
        out[y, x] = rgb


# ---------------------------------------------------------------------------
# text files

NUM = r"(-?\d+)"
GAP = r"(\s*,\s*|\s+)"
#: a command, then a tile
_POINT = re.compile(r"^(\s*(?:console_command\s+)?(?:reveal_tile|snap_strat_camera|move_strat_camera|point_at_strat_position|"
                    r"create_resource|remove_resource|create_fort|rename_fort|destroy_fort|go_to_pos|position)\s+)" + NUM + GAP + NUM, re.I)
#: a command, a name, then a tile
_NAMED = re.compile(r"^(\s*(?:console_command\s+)?(?:reposition_character|move|move_character)\s+[^,;]*?,?\s+)" + NUM + r"(\s*,\s*)" + NUM + r"(?=\s*$)", re.I)
_CREATE = re.compile(r"^(\s*(?:console_command\s+)?(?:create_character|event)\s.*?\s)" + NUM + r"(\s*,\s*)" + NUM, re.I)
_XY = re.compile(r"(\bx\s+)" + NUM + r"(\s*,?\s*y\s+)" + NUM)
_PEOPLE = re.compile(r"^\s*(?:character|spawn_character|console_command\s+spawn_character)\b", re.I)
_RADIUS = re.compile(r"^(\s*(?:console_command\s+)?reveal_radius\s+)" + NUM + GAP + NUM + GAP + NUM, re.I)
_CORNERS = re.compile(r"^(\s*(?:console_command\s+)?(?:reveal_area|restrict_clickable_rect|restrict_strat_camera)\s+)"
                      + NUM + GAP + NUM + GAP + NUM + GAP + NUM, re.I)
_RECT = re.compile(r"(\bIsPositionInRect\s+)" + NUM + GAP + NUM + GAP + NUM + GAP + NUM, re.I)
_NEAR = re.compile(r"(\bI_(?:CharacterNameNearTile|CharacterTypeNearTile|FactionNearTile)\s+[^;]*?)(\b\d+)" + GAP + NUM + GAP + NUM, re.I)
_PLACE = re.compile(r"^(\s*location\s+)" + NUM + GAP + NUM, re.I)


class _Lines:
    def __init__(self, mv: _Move):
        self.mv, self.lost = mv, 0

    def pair(self, x: str, gap: str, y: str) -> str:
        if not self.mv.inside(int(x), int(y)):
            if 0 <= int(x) < self.mv.w and 0 <= int(y) < self.mv.h:
                self.lost += 1                       # on the old map, off the new one
        nx, ny = self.mv.game(int(x), int(y))
        return f"{nx}{gap}{ny}"

    def script(self, line: str) -> str:
        code, semi, rest = line.partition(";")
        p, mv = self.pair, self.mv
        if _RADIUS.match(code):
            code = _RADIUS.sub(lambda g: g[1] + p(g[2], g[3], g[4]) + g[5] + str(mv.far(int(g[6]))), code)
        elif _CORNERS.match(code):
            def corners(g):
                x, y = (int(g[2]), int(g[6])), (int(g[4]), int(g[8]))
                x0, y0, x1, y1 = mv.rect(min(x), min(y), max(x), max(y))
                xs, ys = (x0, x1) if x[0] <= x[1] else (x1, x0), (y0, y1) if y[0] <= y[1] else (y1, y0)
                return f"{g[1]}{xs[0]}{g[3]}{ys[0]}{g[5]}{xs[1]}{g[7]}{ys[1]}"
            code = _CORNERS.sub(corners, code)
        elif _POINT.match(code):
            code = _POINT.sub(lambda g: g[1] + p(g[2], g[3], g[4]), code)
        elif _NAMED.match(code):
            code = _NAMED.sub(lambda g: g[1] + p(g[2], g[3], g[4]), code)
        elif _CREATE.match(code):
            code = _CREATE.sub(lambda g: g[1] + p(g[2], g[3], g[4]), code)
        elif _PEOPLE.match(code):
            code = self.people(code)

        def rect(g):
            x, y, w, h = (int(g[i]) for i in (2, 4, 6, 8))
            if w < 1 or h < 1:
                return g[0]
            x0, y0, x1, y1 = mv.rect(x, y, x + w - 1, y + h - 1)
            return f"{g[1]}{x0}{g[3]}{y0}{g[5]}{x1 - x0 + 1}{g[7]}{y1 - y0 + 1}"
        code = _RECT.sub(rect, code)
        code = _NEAR.sub(lambda g: g[1] + str(mv.far(int(g[2]))) + g[3] + p(g[4], g[5], g[6]), code)
        return code + semi + rest

    def people(self, line: str) -> str:
        return _XY.sub(lambda g: g[1] + self.pair(g[2], g[3], g[4]), line, count=1)

    def battle(self, line: str) -> str:
        code, semi, rest = line.partition(";")
        return (self.people(code) if _PEOPLE.match(code) else code) + semi + rest

    def location(self, line: str) -> str:
        return _PLACE.sub(lambda g: g[1] + self.pair(g[2], g[3], g[4]), line)


def script_files(doc: MapDoc) -> List[Path]:
    """The text files of the campaigns on this map that can name a tile."""
    out = []
    for c in doc.mod.sharing(doc.campaign):
        out += [p for p in sorted(doc.mod.campaign_dir(c).glob("*.txt")) if p.name.lower() not in (
            "descr_strat.txt", "descr_regions_and_settlement_name_lookup.txt", "descr_mercenaries.txt", "descr_win_conditions.txt",
            "descr_terrain.txt", "descr_regions.txt")]
    return out


def _other_files(doc: MapDoc, mv: _Move, rp: ResizePlan, ports: dict) -> None:
    ls = _Lines(mv)
    todo = [(p, ls.script) for p in script_files(doc)]
    q = doc.map_dir / "descr_disasters.txt"
    if q.is_file() and q not in [p for p, _f in todo]:
        todo.append((q, ls.script))
    base = doc.map_dir == doc.mod.base
    if base:
        battles = doc.mod.data / "world/maps/battle"
        todo += [(p, ls.battle) for p in sorted(battles.rglob("descr_battle.txt"))]
        todo.append((doc.mod.data / "custom_locations.txt", ls.location))
    for path, change in todo:
        if not path.is_file():
            continue
        t, n, ls.lost = TextDoc.read(path), 0, 0
        for i, line in enumerate(t.lines):
            new = change(line)
            if new != line:
                t.set(i, new)
                n += 1
        if ls.lost:
            rp.notes.append(f"{doc.mod.rel(path)}: {ls.lost} place(s) are off the new map.")
        if n:
            _text(doc, rp, path, t.encode(), n)
    if base:
        _own_models(doc, mv, rp, ports)
    _earth(doc, mv, rp)
    rp.left = script_lines(doc)


def _own_models(doc: MapDoc, mv: _Move, rp: ResizePlan, ports: dict) -> None:
    """TWEX's own list of places with models of their own (campaign.places)."""
    from ...campaign import places
    for rel in (f"script/modules/{places.NAME}", f"script/m2ex/{places.NAME}", f"script/rex/{places.NAME}"):
        path = doc.mod.root / rel
        if not path.is_file():
            continue
        try:
            rs = places.read(path)
        except ValueError as e:
            rp.notes.append(str(e))
            continue
        n = 0
        for r in rs:
            if r.size == f"{mv.w}x{mv.h}":
                r.x, r.y = ports.get((r.x, r.y), mv.game(r.x, r.y)) if r.kind == "port" else mv.game(r.x, r.y)
                r.size = f"{mv.nw}x{mv.nh}"
                n += 1
        if n:
            _text(doc, rp, path, places.script(rs), n)


def _earth(doc: MapDoc, mv: _Move, rp: ResizePlan) -> None:
    """Where on Earth the map lies. That is kept with TWEX's own files, which a save can't change and undo can't put back,
    so the new edges are only said."""
    from . import realworld as rw
    box, _from = rw.load_box(doc)
    if box is None or not isinstance(mv, Sides):
        return                                       # finer tiles leave the edges where they are
    said = "The map's place on Earth is still that of the old size. "
    if not box.rotation:
        pr = rw.Projection(box, mv.w, mv.h)
        north, west = (float(v) for v in pr.to_geo(-mv.west, -mv.north))
        south, east = (float(v) for v in pr.to_geo(mv.nw - 1 - mv.west, mv.nh - 1 - mv.north))
        if not rw.Box(north, south, west, east).problems():
            rp.notes.append(said + f"After saving, set its edges to north {north:.3f}, south {south:.3f}, west {west:.3f}, east {east:.3f} "
                            "(Map page), or work it out again (twex earth fit).")
            return
    rp.notes.append(said + "Work it out again after saving (twex earth fit).")


_CALL = re.compile(r"""\b\w*(?:[Tt]ile|[Rr]eveal|[Ss]pawn|[Tt]eleport|[Mm]oveTo|setXY|createFort|createResource|raiseEvent)\w*\s*\(""")
_CODE = re.compile(r"""\bx\s*(?:=|<-|:)\s*\d+\s*,?\s*y\s*(?:=|<-|:)\s*\d+\b(?!\s*,\s*w\b)
    | \b\w*(?:[Tt]ile|[Rr]eveal|[Ss]pawn|[Tt]eleport|[Mm]oveTo|setXY|createFort|createResource|raiseEvent)\w*\s*\([^()]*\b\d+\s*,\s*\d+
    | \[\s*(?:"[^"]*"\s*,\s*)?\d{2,}\s*,\s*\d{2,}\s*[],]""", re.X)


_COLOUR = re.compile(r"\[\s*(?:(?:\d\d?|1\d\d|2[0-4]\d|25[0-5])\s*,\s*){2,3}(?:\d\d?|1\d\d|2[0-4]\d|25[0-5])\s*\]")


def script_lines(doc: MapDoc) -> List[str]:
    """The Squirrel and Lua scripts that work with tiles and have lines that look as if they hold one: for each file how
    many there are, and the first."""
    from ...campaign.places import NAME
    out = []
    for folder in ("script", "scripts", "data/script", "data/scripts"):
        d = doc.mod.root / folder
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() not in (".nut", ".lua") or p.name == NAME or not p.is_file():
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if not _CALL.search(text):
                continue
            mark = "--" if p.suffix.lower() == ".lua" else "//"
            found = [(i, line.strip()) for i, line in enumerate(text.splitlines(), 1) if _CODE.search(_COLOUR.sub("", line.split(mark)[0]))]
            if found:
                more = f" (and {len(found) - 1} more like it)" if len(found) > 1 else ""
                out.append(f"{doc.mod.rel(p)}:{found[0][0]}: {found[0][1][:120]}{more}")
    return out
