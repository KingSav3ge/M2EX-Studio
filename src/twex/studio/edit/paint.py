"""Painting the campaign map.

Every operation here takes tiles (two int64 arrays from :mod:`shapes`) and
writes through :meth:`MapDoc.put` inside one undo step, so whatever it does
is undone in one go. The rules every stroke keeps:

* Settlement and port pixels are never painted over by anything except the
  marker tool. A stroke that crosses one leaves that tile alone on every
  layer, so a bucket of sea can't drown a port and a brush can't erase a
  city.
* Layers the game reads by colour (regions, ground types, features, and
  climates when the mod declares them) only take colours that mean
  something. A province is painted by name, so the colour written is the
  one in descr_regions.txt, exactly.
* Heights are a magnitude: land is grey 1-255, anything else is water. The
  height tools change land and leave water alone.
* Signed heights (a map with map_heights.hgt): the height tools write the
  HGT's float samples instead, and only samples that are safe to move - see
  :func:`signed_safe`. Nothing here writes map_heights.tga on such a map.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import random
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from ..game import vocab
from ..game.regions import Region
from ..game.terrain import LAYER, tile_blocks
from . import connect
from .mapdoc import MapDoc, StudioError

Tiles = Tuple[np.ndarray, np.ndarray]
MARKER_KEYS = (vocab.SETTLEMENT_KEY, vocab.PORT_KEY)


@dataclass
class Warning:
    message: str
    tile: Optional[Tuple[int, int]] = None
    rule: str = ""
    region: str = ""


@dataclass
class Result:
    changed: int = 0                                   # tiles changed
    protected: int = 0                                 # marker tiles left alone
    notes: List[str] = field(default_factory=list)
    warnings: List[Warning] = field(default_factory=list)
    tiles: Optional[Tiles] = None                      # tiles the stroke was given

    def add(self, other: "Result") -> "Result":
        self.changed += other.changed
        self.protected += other.protected
        self.notes += other.notes
        self.warnings += other.warnings
        return self

    def summary(self) -> str:
        parts = []
        if self.changed:
            parts.append(f"{self.changed:,} tile{'s' if self.changed != 1 else ''} changed")
        if self.protected:
            parts.append(f"{self.protected:,} settlement or port tile"
                         f"{'s' if self.protected != 1 else ''} left alone")
        parts += self.notes
        if not parts:
            parts.append("Nothing changed: those tiles already were that.")
        return "; ".join(parts)


def _tiles(doc: MapDoc, tiles: Tiles) -> Tiles:
    xs = np.asarray(tiles[0], dtype=np.int64).ravel()
    ys = np.asarray(tiles[1], dtype=np.int64).ravel()
    ok = (xs >= 0) & (xs < doc.width) & (ys >= 0) & (ys < doc.height)
    xs, ys = xs[ok], ys[ok]
    if len(xs):
        flat = np.unique(ys * doc.width + xs)
        xs, ys = flat % doc.width, flat // doc.width
    return xs, ys


def _guard(doc: MapDoc, xs: np.ndarray, ys: np.ndarray) -> Tuple[np.ndarray, np.ndarray, int]:
    """Drop marker tiles; return how many were dropped."""
    k = doc.keys[ys, xs]
    keep = ~np.isin(k, MARKER_KEYS)
    return xs[keep], ys[keep], int((~keep).sum())


def _write(doc: MapDoc, code: str, xs: np.ndarray, ys: np.ndarray, values) -> int:
    """Write one colour, or one colour per tile, over the tiles' blocks.
    Returns how many tiles had any pixel changed."""
    if not len(xs):
        return 0
    layer = doc.layers[code]
    pix, owner = tile_blocks(layer.spec.rule, xs, ys, layer.width)
    vals = np.asarray(values, dtype=np.uint8)
    if vals.ndim == 2:
        vals = vals[owner]
    before = layer.flat[pix]
    target = np.broadcast_to(vals, before.shape)
    changed_pix = (before != target).any(axis=1)
    if not changed_pix.any():
        return 0
    doc.put(code, pix[changed_pix], target[changed_pix])
    return int(len(np.unique(owner[changed_pix])))


# ---------------------------------------------------------------------------
# palettes

def closed_colours(doc: MapDoc, code: str) -> Optional[np.ndarray]:
    """The packed colours a layer may hold, or None when any will do."""
    if code == "ground_types":
        return np.array([s.key for s in vocab.GROUND_TYPES], dtype=np.int64)
    if code == "features":
        return np.array([s.key for s in vocab.FEATURES], dtype=np.int64)
    if code == "climates":
        keys = [c.key for c in doc.climates if c.key is not None]
        return np.array(keys, dtype=np.int64) if keys else None
    if code == "regions":
        keys = list(doc.region_of_key)
        if doc.sea_key() is not None:
            keys.append(doc.sea_key())
        return np.array(keys, dtype=np.int64)
    return None


def palette(doc: MapDoc, code: str) -> List[Tuple[str, str, Tuple[int, int, int]]]:
    """(value code, label, rgb) for the colour list of a layer."""
    if code == "regions":
        out = [(r.name, doc.label(r.name), r.rgb) for r in doc.provinces()]
        if doc.sea_key() is not None:
            out.insert(0, ("@sea", "Sea", vocab.unpack(doc.sea_key())))
        return out
    if code == "ground_types":
        return [(s.code, s.label, s.rgb) for s in vocab.GROUND_TYPES]
    if code == "features":
        return [(s.code, s.label, s.rgb) for s in vocab.FEATURES]
    if code == "climates" and doc.climates:
        return [(c.code, c.label, c.rgb) for c in doc.climates if c.rgb]
    # open layers: what the map already uses, commonest first
    keys = doc.tile_keys(code).ravel()
    sample = keys[:: max(1, len(keys) // 2_000_000)]
    vals, counts = np.unique(sample, return_counts=True)
    order = np.argsort(-counts)[:48]
    return [(f"#{int(vals[i]):06x}", "%d %d %d" % vocab.unpack(int(vals[i])),
             vocab.unpack(int(vals[i]))) for i in order]


def colour_for(doc: MapDoc, code: str, value: str) -> Tuple[int, int, int]:
    """The rgb a palette value means on ``code``; refuses colours the
    layer has no meaning for."""
    if code == "regions":
        if value == "@sea":
            if doc.sea_key() is None:
                raise StudioError("This map has no sea colour to paint with.")
            return vocab.unpack(doc.sea_key())
        r = doc.region_named.get(value)
        if r is None:
            raise StudioError(f"There's no province called {value} in descr_regions.txt.")
        if r.key in MARKER_KEYS:
            raise StudioError(f"{value} is declared in a marker colour (black or white); "
                              f"give it a colour of its own first.")
        return r.rgb
    if value.startswith("#"):
        rgb = vocab.unpack(int(value[1:], 16))
    elif re.fullmatch(r"\d+\s+\d+\s+\d+", value.strip()):
        rgb = tuple(int(v) for v in value.split())
    else:
        table = {s.code: s.rgb for s in (vocab.GROUND_TYPES if code == "ground_types"
                                          else vocab.FEATURES if code == "features" else ())}
        table.update({c.code: c.rgb for c in doc.climates if c.rgb} if code == "climates" else {})
        if value not in table:
            raise StudioError(f"{value} isn't a {LAYER[code].label.lower()} colour.")
        rgb = table[value]
    allowed = closed_colours(doc, code)
    if allowed is not None and vocab.pack(rgb) not in set(allowed.tolist()):
        raise StudioError("%d %d %d means nothing on %s, so it isn't painted."
                          % (rgb[0], rgb[1], rgb[2], LAYER[code].file))
    return tuple(int(v) for v in rgb)


# ---------------------------------------------------------------------------
# filling

def fill(doc: MapDoc, code: str, tiles: Tiles, rgb, label: str = "",
         over: str = "all", seed: Optional[Tuple[int, int]] = None,
         check: bool = True) -> Result:
    """One colour over ``tiles`` on one layer.

    ``over`` narrows the tiles first: ``all``; ``empty`` (on regions, only
    tiles that belong to no province); ``same`` (only tiles the colour the
    tile at ``seed`` was)."""
    xs, ys = _tiles(doc, tiles)
    res = Result()
    xs, ys, res.protected = _guard(doc, xs, ys)
    if over != "all" and len(xs):
        cur = doc.tile_keys(code)[ys, xs]
        if over == "empty" and code == "regions":
            keep = ~np.isin(cur, list(doc.region_of_key))
        elif over == "same" and seed is not None and doc.on_map(*seed):
            keep = cur == doc.tile_keys(code)[seed[1], seed[0]]
        else:
            keep = np.ones(len(xs), dtype=bool)
        xs, ys = xs[keep], ys[keep]
    if code == "regions" and check:
        before_markers = markers_near(doc, xs, ys)
        touched = set(np.unique(doc.keys[ys, xs]).tolist()) if len(xs) else set()
    res.tiles = (xs, ys)
    with doc.step(label or f"paint {LAYER[code].label.lower()}"):
        res.changed = _write(doc, code, xs, ys, rgb)
    if not check:
        return res
    if code == "regions" and res.changed:
        touched.add(vocab.pack(rgb))
        res.warnings += province_warnings(doc, touched, before_markers)
    if code == "features" and res.changed:
        res.warnings += river_warnings(doc, (xs, ys))
    return res


def water(doc: MapDoc, tiles: Tiles, label: str = "make sea", check: bool = True) -> Result:
    """Make tiles sea on the three layers that must agree about it: regions
    (the map's sea colour), heights and ground types (the colours the map
    already uses for its sea)."""
    xs, ys = _tiles(doc, tiles)
    res = Result()
    xs, ys, res.protected = _guard(doc, xs, ys)
    cols = doc.water_colours()
    before_markers = markers_near(doc, xs, ys)
    touched = set(np.unique(doc.keys[ys, xs]).tolist()) if len(xs) else set()
    with doc.step(label):
        n = 0
        for code in ("regions", "heights", "ground_types"):
            if code in cols and doc.usable(code):
                n = max(n, _write(doc, code, xs, ys, cols[code]))
        res.changed = n
    if res.changed and check:
        res.warnings += province_warnings(doc, touched, before_markers)
    return res


def make_land(doc: MapDoc, tiles: Tiles, height: int = 24,
              ground: str = "fertility_medium", label: str = "make land") -> Result:
    """Where tiles are water on heights or ground types, make them land: a
    low grey height and a ground armies can cross. Land stays as it is."""
    xs, ys = _tiles(doc, tiles)
    res = Result()
    xs, ys, res.protected = _guard(doc, xs, ys)
    if not len(xs):
        return res
    with doc.step(label):
        wet = doc.water[ys, xs]
        n = _write(doc, "heights", xs[wet], ys[wet], (height, height, height))
        if doc.usable("ground_types"):
            g = doc.tile_keys("ground_types")[ys, xs]
            sea_g = [vocab.GROUND[c].key for c in vocab.WATER_GROUND]
            wg = np.isin(g, sea_g)
            n = max(n, _write(doc, "ground_types", xs[wg], ys[wg], vocab.GROUND[ground].rgb))
        res.changed = n
    return res


# ---------------------------------------------------------------------------
# heights

HEIGHT_OPS = ("raise", "lower", "smooth", "flatten", "set", "noise")


def heights(doc: MapDoc, tiles: Tiles, op: str, amount: int = 4,
            level: Optional[int] = None, label: str = "", seed: int = 0) -> Result:
    """Change land heights under ``tiles``. Water tiles are left alone and
    land never goes below 1 (0 would make it water) or above 255.

      raise / lower   by ``amount``
      smooth          toward the average of the 3 x 3 tiles around, by
                      ``amount`` percent
      flatten / set   to ``level`` (flatten: the height where the stroke
                      started, passed in as ``level``)
      noise           up or down at random by up to ``amount``
    """
    if op not in HEIGHT_OPS:
        raise StudioError(f"{op} isn't a height tool.")
    xs, ys = _tiles(doc, tiles)
    res = Result()
    xs, ys, res.protected = _guard(doc, xs, ys)
    land = ~doc.water[ys, xs]
    xs, ys = xs[land], ys[land]
    if not len(xs):
        res.notes.append("Height tools change land only; that was all water.")
        return res
    grey = doc.tiles("heights")[..., 0]
    cur = grey[ys, xs].astype(np.int32)
    if op == "raise":
        new = cur + int(amount)
    elif op == "lower":
        new = cur - int(amount)
    elif op in ("flatten", "set"):
        if level is None:
            raise StudioError("Pick the height to set first.")
        new = np.full_like(cur, int(level))
    elif op == "noise":
        rnd = np.random.default_rng(seed or None)
        new = cur + rnd.integers(-int(amount), int(amount) + 1, len(cur))
    else:
        # mean of the land tiles in the 3 x 3 around each tile
        h, w = grey.shape
        x0, x1 = max(0, int(xs.min()) - 1), min(w - 1, int(xs.max()) + 1)
        y0, y1 = max(0, int(ys.min()) - 1), min(h - 1, int(ys.max()) + 1)
        g = grey[y0:y1 + 1, x0:x1 + 1].astype(np.float64)
        dry = (~doc.water[y0:y1 + 1, x0:x1 + 1]).astype(np.float64)
        gp = np.pad(g * dry, 1)
        dp = np.pad(dry, 1)
        tot = sum(gp[1 + dy:1 + dy + g.shape[0], 1 + dx:1 + dx + g.shape[1]]
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        cnt = sum(dp[1 + dy:1 + dy + g.shape[0], 1 + dx:1 + dx + g.shape[1]]
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        mean = tot[ys - y0, xs - x0] / np.maximum(cnt[ys - y0, xs - x0], 1)
        k = max(0.0, min(100.0, float(amount))) / 100.0
        new = np.rint(cur + (mean - cur) * k).astype(np.int32)
    new = np.clip(new, 1, 255).astype(np.uint8)
    vals = np.repeat(new[:, None], 3, axis=1)
    with doc.step(label or f"{op} heights"):
        res.changed = _write(doc, "heights", xs, ys, vals)
    return res


def height_at(doc: MapDoc, x: int, y: int) -> Optional[int]:
    """The land height of a tile, or None when it is water."""
    if not doc.on_map(x, y) or doc.water[y, x]:
        return None
    return int(doc.tiles("heights")[y, x, 0])


# ---------------------------------------------------------------------------
# signed heights (map_heights.hgt)
#
# Sample coordinates here are IMAGE order (px, py): py = 0 is the north edge,
# like the TGA. MapDoc.signed_index turns them into the file's south-west
# order. A corner-grid sample (px, py) is shared by the tiles
# ((px-1)//2 .. px//2, (py-1)//2 .. py//2) that are on the map.

#: land samples are kept at or above this (0 or below is water to the game)
SIGNED_LAND_FLOOR = 1.0


def _sample_tiles(doc: MapDoc, px: np.ndarray, py: np.ndarray):
    """The (up to) four tiles each sample touches: four (tx, ty) arrays."""
    w, h = doc.width, doc.height
    out = []
    for tx in (np.clip((px - 1) // 2, 0, w - 1), np.clip(px // 2, 0, w - 1)):
        for ty in (np.clip((py - 1) // 2, 0, h - 1), np.clip(py // 2, 0, h - 1)):
            out.append((tx, ty))
    return out


def signed_safe(doc: MapDoc, px: np.ndarray, py: np.ndarray) -> np.ndarray:
    """Which samples the land-only signed brushes may move: the sample is
    above 0, and every tile it touches is land on the water table, carries
    no settlement or port, and has nothing on the features layer (rivers,
    river crossings, cliffs...). So coastlines, waterways, crossings and map
    markers are never moved."""
    px = np.asarray(px, dtype=np.int64)
    py = np.asarray(py, dtype=np.int64)
    view = doc.signed_view()
    ok = view[py, px] > 0
    feats = None
    if doc.usable("features"):
        f = doc.tiles("features")
        feats = (f != 0).any(axis=2)
    for tx, ty in _sample_tiles(doc, px, py):
        ok &= ~doc.water[ty, tx]
        ok &= ~np.isin(doc.keys[ty, tx], MARKER_KEYS)
        if feats is not None:
            ok &= ~feats[ty, tx]
    return ok


def signed_height_at(doc: MapDoc, x: int, y: int) -> Optional[float]:
    """The signed height at tile (x, y)'s centre sample, or None off the map
    or when the HGT can't be read."""
    if not doc.on_map(x, y) or not doc.signed_usable():
        return None
    return doc.signed_at(x, y)


def _land_ceiling(doc: MapDoc) -> float:
    top = float(doc.terrain.max_land_height or 0.0)
    return top if top > SIGNED_LAND_FLOOR else float(np.finfo(np.float32).max)


def signed_heights(doc: MapDoc, tiles: Tiles, op: str, amount: float = 4.0,
                   level: Optional[float] = None, label: str = "", seed: int = 0) -> Result:
    """The height tools on map_heights.hgt: the same ops as :func:`heights`
    with signed, fractional values (game height units), applied to every
    sample of each tile's block that :func:`signed_safe` allows. Land stays
    land: nothing goes below SIGNED_LAND_FLOOR (a sample already lower than
    that is not lowered further) or above descr_terrain's max_land_height."""
    if op not in HEIGHT_OPS:
        raise StudioError(f"{op} isn't a height tool.")
    if not doc.signed_usable():
        raise StudioError(doc.signed.problem if doc.signed else "This map has no map_heights.hgt.")
    xs, ys = _tiles(doc, tiles)
    res = Result()
    xs, ys, res.protected = _guard(doc, xs, ys)
    res.tiles = (xs, ys)
    if not len(xs):
        return res
    view = doc.signed_view()
    hh, ww = view.shape
    pix, owner = tile_blocks("centre", xs, ys, ww)
    pix = np.unique(pix)
    px, py = pix % ww, pix // ww
    safe = signed_safe(doc, px, py)
    held = int((~safe).sum())
    px, py = px[safe], py[safe]
    if not len(px):
        res.notes.append("Signed height tools change inland land only; nothing there could move "
                         "(water, coast, rivers, crossings or markers).")
        return res
    cur = view[py, px].astype(np.float64)
    amount = float(amount)
    if op == "raise":
        new = cur + amount
    elif op == "lower":
        new = cur - amount
    elif op in ("flatten", "set"):
        if level is None:
            raise StudioError("Pick the height to set first.")
        if not np.isfinite(level) or float(level) <= 0:
            raise StudioError("Signed height tools keep land above 0; pick a height above 0.")
        new = np.full_like(cur, float(level))
    elif op == "noise":
        rnd = np.random.default_rng(seed or None)
        new = cur + rnd.uniform(-amount, amount, len(cur))
    else:
        # toward the mean of the land samples in the 3 x 3 around each
        y0, y1 = max(0, int(py.min()) - 1), min(hh - 1, int(py.max()) + 1)
        x0, x1 = max(0, int(px.min()) - 1), min(ww - 1, int(px.max()) + 1)
        g = view[y0:y1 + 1, x0:x1 + 1].astype(np.float64)
        dry = (g > 0).astype(np.float64)
        gp, dp = np.pad(g * dry, 1), np.pad(dry, 1)
        tot = sum(gp[1 + dy:1 + dy + g.shape[0], 1 + dx:1 + dx + g.shape[1]]
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        cnt = sum(dp[1 + dy:1 + dy + g.shape[0], 1 + dx:1 + dx + g.shape[1]]
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        mean = tot[py - y0, px - x0] / np.maximum(cnt[py - y0, px - x0], 1)
        k = max(0.0, min(100.0, amount)) / 100.0
        new = cur + (mean - cur) * k
    floor = np.minimum(cur, SIGNED_LAND_FLOOR)
    new = np.clip(new, floor, _land_ceiling(doc)).astype(np.float32)
    with doc.step(label or f"{op} signed heights"):
        n = doc.put_signed(doc.signed_index(px, py), new)
    res.changed = n
    res.notes.insert(0, f"{n:,} signed sample{'s' if n != 1 else ''} moved")
    if held:
        res.notes.append(f"{held:,} sample{'s' if held != 1 else ''} on the coast, a river, "
                         f"a crossing or a marker left alone")
    return res


def set_signed_samples(doc: MapDoc, xs, ys, values, label: str = "set signed heights",
                       south_west: bool = True) -> Result:
    """Set individual HGT samples to exact float32 values. ``xs``/``ys`` are
    sample coordinates, ``y`` counted from the south edge (the file's own
    order) unless ``south_west`` is False. Every sample must pass
    :func:`signed_safe` and stay above 0, or nothing is written."""
    if not doc.signed_usable():
        raise StudioError(doc.signed.problem if doc.signed else "This map has no map_heights.hgt.")
    hh, ww = doc.signed.samples.shape
    xs = np.asarray(xs, dtype=np.int64).ravel()
    ys = np.asarray(ys, dtype=np.int64).ravel()
    vals = np.asarray(values, dtype=np.float32).ravel()
    if not (len(xs) == len(ys) == len(vals)):
        raise StudioError("Each sample needs an x, a y and a value.")
    if len(xs) and (xs.min() < 0 or xs.max() >= ww or ys.min() < 0 or ys.max() >= hh):
        raise StudioError(f"A sample is off the {ww} x {hh} height grid.")
    py = hh - 1 - ys if south_west else ys
    res = Result()
    if not len(xs):
        return res
    safe = signed_safe(doc, xs, py)
    if not safe.all():
        i = int(np.flatnonzero(~safe)[0])
        raise StudioError(f"{int((~safe).sum())} of those samples are water, coast, a river, a crossing "
                          f"or a marker (the first at x {int(xs[i])}, y {int(ys[i])}); nothing was changed.")
    if not np.isfinite(vals).all() or (vals <= 0).any():
        raise StudioError("Signed land samples must stay finite and above 0; nothing was changed.")
    with doc.step(label):
        res.changed = doc.put_signed(doc.signed_index(xs, py), vals)
    res.notes.append(f"{res.changed:,} signed sample{'s' if res.changed != 1 else ''} set")
    return res


# ---------------------------------------------------------------------------
# settlement and port pixels

def marker_problems(doc: MapDoc, kind: str, x: int, y: int) -> List[Tuple[bool, str]]:
    """(stops it, sentence) for a marker standing on tile (x, y)."""
    out: List[Tuple[bool, str]] = []
    if doc.usable("ground_types"):
        g = vocab.pack(doc.colour_at("ground_types", x, y))
        bad = {vocab.GROUND[c].key: vocab.GROUND[c].label for c in vocab.NO_STANDING_GROUND}
        if g in bad:
            out.append((True, f"the ground there is {bad[g].lower()}, which nothing can stand on"))
    if doc.usable("features"):
        f = vocab.pack(doc.colour_at("features", x, y))
        bad = {vocab.FEATURE[c].key: vocab.FEATURE[c].label for c in vocab.NOT_UNDER_MARKERS}
        if f in bad:
            out.append((True, f"there is a {bad[f].lower()} there, and a {kind} on one "
                              f"sends the game back to the menu"))
    if kind == "settlement" and doc.water[y, x]:
        out.append((True, "the tile is water on the heights map"))
    if kind == "port":
        near = [(x + dx, y + dy) for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1))]
        if not any(doc.on_map(a, b) and doc.water[b, a] for a, b in near):
            out.append((True, "no side of it is sea; a port goes on a coast tile with the "
                              "sea on one side"))
    return out


def place_marker(doc: MapDoc, region: str, kind: str, x: int, y: int) -> Result:
    """Put ``region``'s settlement or port pixel on tile (x, y), moving it
    if it already has one. The tile must be one of the province's own."""
    if kind not in ("settlement", "port"):
        raise StudioError(f"{kind} isn't a marker; there are settlements and ports.")
    r = doc.region_named.get(region)
    if r is None:
        raise StudioError(f"There's no province called {region}.")
    if not doc.on_map(x, y):
        raise StudioError("That's off the map.")
    old = doc.marker_of(region, kind)
    if old == (x, y):
        return Result(notes=[f"{doc.label(region)}'s {kind} is already there."])
    here = int(doc.keys[y, x])
    if here != r.key:
        raise StudioError(f"Tile {x},{y} isn't part of {doc.label(region)}. A {kind} stands on "
                          f"one of its own province's tiles; paint the tile first.")
    problems = marker_problems(doc, kind, x, y)
    stop = [m for fatal, m in problems if fatal]
    if stop:
        raise StudioError(f"The {kind} can't go at {x},{y}: " + "; ".join(stop) + ".")
    res = Result()
    res.notes += [f"Note: {m}." for fatal, m in problems if not fatal]
    key = vocab.SETTLEMENT_RGB if kind == "settlement" else vocab.PORT_RGB
    with doc.step(f"move {doc.label(region)}'s {kind}" if old else f"place {doc.label(region)}'s {kind}"):
        if old:
            _write(doc, "regions", np.array([old[0]]), np.array([old[1]]), r.rgb)
        _write(doc, "regions", np.array([x]), np.array([y]), key)
        owner = doc.marker_owner(kind, x, y)
        if owner != region:
            raise StudioError(
                f"At {x},{y} the game would give the {kind} to "
                f"{doc.label(owner) if owner else 'no province'}: "
                + ("it reads the neighbour to the north first, then west, east and south."
                   if kind == "settlement" else
                   "a port belongs to the land on the side opposite the sea it faces."))
    res.changed = 1
    return res


# ---------------------------------------------------------------------------
# enclosure fill

ENCLOSE_LIMIT = 4_000_000


def enclosed(doc: MapDoc, code: str, key: int, stroke: Tiles,
             pad: Optional[int] = None, painted: Optional[Tiles] = None) -> Tuple[Tiles, str]:
    """The tiles a stroke of colour ``key`` has just closed in.

    A tile counts only if it could reach the edge of the working area
    without crossing that colour before the stroke and can't now. Areas
    that were already shut in (lakes, enclaves) are left as they are.
    The working area is the stroke's box grown by its own size (at least 32
    tiles) each way; too small an area can only miss an enclosure, never
    invent one.

    Call it with the stroke's tiles before painting them, then paint the
    stroke and the answer together; or, when the stroke has already been
    painted (a drag paints as it goes), pass the tiles it changed as
    ``painted`` - they are what was not wall before."""
    xs, ys = _tiles(doc, stroke)
    if len(xs) < 3:
        return (xs[:0], ys[:0]), ""
    sx0, sx1, sy0, sy1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    if pad is None:
        pad = max(32, max(sx1 - sx0, sy1 - sy0))
    while True:
        x0, y0 = max(0, sx0 - pad), max(0, sy0 - pad)
        x1, y1 = min(doc.width - 1, sx1 + pad), min(doc.height - 1, sy1 + pad)
        if (x1 - x0 + 1) * (y1 - y0 + 1) <= ENCLOSE_LIMIT or pad <= 2:
            break
        pad //= 2
    if (x1 - x0 + 1) * (y1 - y0 + 1) > ENCLOSE_LIMIT:
        return (xs[:0], ys[:0]), "That stroke is too big to look for closed-in areas."
    if painted is not None:
        wall_after = doc.tile_keys(code, (x0, y0, x1, y1)) == key
        px, py = _tiles(doc, painted)
        inside = (px >= x0) & (px <= x1) & (py >= y0) & (py <= y1)
        wall_before = wall_after.copy()
        wall_before[py[inside] - y0, px[inside] - x0] = False
        open_before = connect.touching_edge(~wall_before)
        open_after = connect.touching_edge(~wall_after)
        new = (~wall_after) & ~open_after & open_before
        new &= ~np.isin(doc.keys[y0:y1 + 1, x0:x1 + 1], MARKER_KEYS)
        yy, xx = np.nonzero(new)
        return ((xx + x0).astype(np.int64), (yy + y0).astype(np.int64)), ""
    wall_before = doc.tile_keys(code, (x0, y0, x1, y1)) == key
    drawn = np.zeros_like(wall_before)
    # a marker tile in the stroke won't be painted, so it isn't wall
    keep = ~np.isin(doc.keys[ys, xs], MARKER_KEYS)
    drawn[ys[keep] - y0, xs[keep] - x0] = True
    wall_after = wall_before | drawn
    open_before = connect.touching_edge(~wall_before)
    open_after = connect.touching_edge(~wall_after)
    new = (~wall_after) & ~open_after & open_before
    new &= ~np.isin(doc.keys[y0:y1 + 1, x0:x1 + 1], MARKER_KEYS)
    yy, xx = np.nonzero(new)
    return ((xx + x0).astype(np.int64), (yy + y0).astype(np.int64)), ""


# ---------------------------------------------------------------------------
# provinces

def free_colour(doc: MapDoc, seed: Optional[int] = None) -> Tuple[int, int, int]:
    """A colour no province, marker or painted tile uses."""
    used = set(np.unique(doc.keys).tolist()) | set(doc.region_of_key) | set(MARKER_KEYS)
    rnd = random.Random(seed if seed is not None else len(used))
    for _ in range(20000):
        rgb = (rnd.randrange(24, 232), rnd.randrange(24, 232), rnd.randrange(24, 232))
        if vocab.pack(rgb) not in used:
            return rgb
    raise StudioError("No free colour could be found.")


@dataclass
class NewProvince:
    name: str                       # Name_Province
    settlement: str                 # internal settlement name
    shown: str = ""                 # province name players see
    settlement_shown: str = ""
    creator: str = ""
    rebels: str = "slave"
    owner: str = ""                 # faction holding it at the start
    rgb: Optional[Tuple[int, int, int]] = None
    resources: List[str] = field(default_factory=list)
    triumph: int = 5
    farming: int = 3
    religions: List[Tuple[str, int]] = field(default_factory=list)
    level: str = "village"
    legion: Optional[str] = None    # None: follow the file's habit


def new_province(doc: MapDoc, p: NewProvince) -> Region:
    """Declare a province everywhere the game needs it, as one undo step:
    its record in descr_regions.txt, its two names in the names file and
    the lookup file, and a settlement for its starting owner in
    descr_strat.txt. Paint its tiles and place its settlement afterwards."""
    word = re.compile(r"^[A-Za-z0-9_\-']+$")
    if not word.match(p.name or ""):
        raise StudioError("A province's name is one word (letters, digits, _) - the game "
                          "and its scripts refer to it by that key.")
    if not word.match(p.settlement or ""):
        raise StudioError("A settlement's name is one word too.")
    rf = doc.regions_file
    if rf.get(p.name):
        raise StudioError(f"There is already a province called {p.name}.")
    if any(r.settlement.lower() == p.settlement.lower() for r in rf.regions):
        raise StudioError(f"There is already a settlement called {p.settlement}.")
    rgb = tuple(p.rgb) if p.rgb else free_colour(doc)
    k = vocab.pack(rgb)
    if k in MARKER_KEYS:
        raise StudioError("Black and white are the settlement and port markers; pick another colour.")
    if k in doc.region_of_key:
        raise StudioError("%d %d %d is already %s's colour." % (*rgb, doc.region_of_key[k].name))
    if (doc.keys == k).any():
        raise StudioError("%d %d %d is already painted on the map without a province; "
                          "pick another colour." % rgb)
    strat = doc.strat
    owner = p.owner or (("slave" if strat.faction("slave") else strat.faction_names()[-1])
                        if strat and strat.factions else "")
    creator = p.creator or owner or "slave"
    legion = p.legion
    if legion is None:
        with_legion = sum(1 for r in rf.regions if r.legion)
        legion = p.name if rf.regions and with_legion * 2 > len(rf.regions) else None
    religions = p.religions
    if not religions and rf.regions:
        # the commonest religion list shape: copy the first record's names, all on one
        names = [n for n, _ in rf.regions[0].religions]
        religions = [(n, 100 if i == 0 else 0) for i, n in enumerate(names)]
    rec = Region(name=p.name, settlement=p.settlement, creator=creator, rebels=p.rebels or "slave",
                 rgb=rgb, resources=list(p.resources), triumph=p.triumph, farming=p.farming,
                 religions=list(religions), legion=legion or None)
    names = ["regions", "names"] + [n for n in ("lookup", "strat") if n in doc.texts]
    with doc.step(f"new province {p.name}"):
        with doc.edit_text(*names):
            rf.add(rec)
            doc.names.set(p.name, p.shown or p.name.replace("_Province", "").replace("_", " "))
            doc.names.set(p.settlement, p.settlement_shown or p.settlement.replace("_", " "))
            if doc.lookup is not None:
                doc.lookup.add([p.name, p.settlement])
            if strat is not None and owner:
                if strat.faction(owner) is None:
                    raise StudioError(f"There is no faction {owner} in descr_strat.txt.")
                strat.add_settlement(owner, p.name, p.level, creator)
    return doc.region_named[p.name]


def recolour(doc: MapDoc, region: str, rgb) -> Result:
    """Give a province a new colour: its record and every one of its tiles,
    in one undo step."""
    r = doc.region_named.get(region)
    if r is None:
        raise StudioError(f"There's no province called {region}.")
    rgb = tuple(int(v) for v in rgb)
    k = vocab.pack(rgb)
    if k == r.key:
        return Result(notes=["That is already its colour."])
    if k in MARKER_KEYS:
        raise StudioError("Black and white are the settlement and port markers.")
    if k in doc.region_of_key:
        raise StudioError("%d %d %d is already %s's colour." % (*rgb, doc.region_of_key[k].name))
    if (doc.keys == k).any():
        raise StudioError("%d %d %d is already painted on the map; pick a colour nothing uses." % rgb)
    ys, xs = np.nonzero(doc.keys == r.key)
    res = Result()
    with doc.step(f"recolour {doc.label(region)}"):
        res.changed = _write(doc, "regions", xs.astype(np.int64), ys.astype(np.int64), rgb)
        with doc.edit_text("regions"):
            doc.regions_file.set_field(region, "rgb", rgb)
    return res


# ---------------------------------------------------------------------------
# copy and paste

COPY_LAYERS = ("regions", "heights", "ground_types", "climates", "features",
               "trade_routes", "roughness", "fog")


@dataclass
class Clip:
    size: Tuple[int, int]
    values: Dict[str, np.ndarray]           # code -> (h, w, 3) uint8, one value per tile
    water: np.ndarray                       # (h, w) bool
    wanted: List[str]
    source: str = ""

    def flipped(self, horizontal: bool) -> "Clip":
        f = (lambda a: a[:, ::-1]) if horizontal else (lambda a: a[::-1])
        return Clip(self.size, {c: f(v).copy() for c, v in self.values.items()},
                    f(self.water).copy(), list(self.wanted), self.source)


def copy_area(doc: MapDoc, box: Tuple[int, int, int, int], layers: Sequence[str]) -> Clip:
    x0, y0, x1, y1 = box
    x0, y0 = max(0, min(x0, x1)), max(0, min(y0, y1))
    x1, y1 = min(doc.width - 1, max(box[0], box[2])), min(doc.height - 1, max(box[1], box[3]))
    if x1 < x0 or y1 < y0:
        raise StudioError("Select an area on the map first.")
    vals = {}
    for code in layers:
        if doc.usable(code):
            vals[code] = doc.tiles(code)[y0:y1 + 1, x0:x1 + 1].copy()
    return Clip((x1 - x0 + 1, y1 - y0 + 1), vals, doc.water[y0:y1 + 1, x0:x1 + 1].copy(),
                [c for c in layers if c in vals], str(doc.mod.root))


def paste_area(doc: MapDoc, clip: Clip, x: int, y: int,
               layers: Optional[Sequence[str]] = None, keep_sea: bool = True) -> Result:
    """Write a copy with its top-left tile at (x, y), all chosen layers in
    one undo step.

    * ``keep_sea``: where the copy is water the map is left alone, so an
      island drops into the sea without a rectangle of sea around it.
    * Regions take only colours this map declares; a province from another
      mod is skipped and said so. Markers are never copied or overwritten.
    * Ground types and features take only colours their tables have."""
    cw, ch = clip.size
    layers = [c for c in (layers or clip.wanted) if c in clip.values and doc.usable(c)]
    held_heights = doc.signed_mode and "heights" in layers
    if held_heights:
        # the copy holds legacy TGA heights; this map's heights are signed
        layers.remove("heights")
    tx0, ty0 = max(0, x), max(0, y)
    tx1, ty1 = min(doc.width - 1, x + cw - 1), min(doc.height - 1, y + ch - 1)
    if tx1 < tx0 or ty1 < ty0:
        raise StudioError("The paste would land off the map.")
    sy, sx = np.mgrid[ty0 - y:ty1 - y + 1, tx0 - x:tx1 - x + 1]
    sx, sy = sx.ravel(), sy.ravel()
    use = np.ones(len(sx), dtype=bool)
    if keep_sea:
        use &= ~clip.water[sy, sx]
    sx, sy = sx[use], sy[use]
    mx, my = (sx + x).astype(np.int64), (sy + y).astype(np.int64)
    res = Result()
    keep = ~np.isin(doc.keys[my, mx], MARKER_KEYS)
    res.protected = int((~keep).sum())
    sx, sy, mx, my = sx[keep], sy[keep], mx[keep], my[keep]
    if not len(mx):
        raise StudioError("Nothing to paste there: the copy is all sea, or every tile is a marker.")
    before_markers = markers_near(doc, mx, my)
    touched = set(np.unique(doc.keys[my, mx]).tolist())
    with doc.step("paste"):
        for code in layers:
            v = clip.values[code][sy, sx]
            packed = (v[:, 0].astype(np.int64) << 16) | (v[:, 1].astype(np.int64) << 8) | v[:, 2]
            marker = np.isin(packed, MARKER_KEYS) if code == "regions" else np.zeros(len(v), bool)
            allowed = closed_colours(doc, code)
            ok = ~marker & (np.isin(packed, allowed) if allowed is not None else True)
            skipped = int((~ok & ~marker).sum())
            if skipped:
                what = ("colour isn't a province of this map" if code == "regions"
                        else "colour isn't in this map's table")
                res.notes.append(f"{skipped:,} {LAYER[code].label.lower()} tile(s) left as they were: "
                                 f"their {what}.")
            if code == "regions":
                touched |= set(np.unique(packed[ok]).tolist())
            res.changed = max(res.changed, _write(doc, code, mx[ok], my[ok], v[ok]))
    if not res.changed:
        res.notes.append("Nothing changed: the copy matches what's already there.")
    if held_heights:
        res.notes.append("Heights were not pasted: this map uses signed heights (map_heights.hgt).")
    if "regions" in layers and res.changed:
        res.warnings += province_warnings(doc, touched, before_markers)
    if "features" in layers and res.changed:
        res.warnings += river_warnings(doc, (mx, my))
    return res


# ---------------------------------------------------------------------------
# checks after a stroke

def markers_near(doc: MapDoc, xs: np.ndarray, ys: np.ndarray) -> Dict[Tuple[str, int, int], Optional[str]]:
    """Owners of the marker pixels within one tile of a stroke's box, so
    a check afterwards can tell whether the stroke changed who owns them."""
    if not len(xs):
        return {}
    x0, x1 = max(0, int(xs.min()) - 2), min(doc.width - 1, int(xs.max()) + 2)
    y0, y1 = max(0, int(ys.min()) - 2), min(doc.height - 1, int(ys.max()) + 2)
    box = doc.keys[y0:y1 + 1, x0:x1 + 1]
    out = {}
    for kind, key in (("settlement", vocab.SETTLEMENT_KEY), ("port", vocab.PORT_KEY)):
        my, mx = np.nonzero(box == key)
        for a, b in zip((mx + x0).tolist(), (my + y0).tolist()):
            out[(kind, a, b)] = doc.marker_owner(kind, a, b)
    return out


def province_warnings(doc: MapDoc, keys: Iterable[int],
                      markers_before: Optional[Dict] = None) -> List[Warning]:
    """What a regions stroke may have done to the provinces in ``keys``:
    left one with no tiles, split one into pieces, or handed a settlement
    or port to a different province. Warnings only."""
    out: List[Warning] = []
    for k in sorted(int(v) for v in keys):
        r = doc.region_of_key.get(k)
        if r is None:
            continue
        mask = doc.keys == k
        ys, xs = np.nonzero(mask)
        if not len(xs):
            out.append(Warning(f"{doc.label(r.name)} has no tiles left on the map.",
                               None, "province.empty", r.name))
            continue
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        lab, n = connect.label(mask[y0:y1 + 1, x0:x1 + 1])
        if n > 1:
            sizes = np.bincount(lab.ravel())[1:]
            main = int(np.argmax(sizes)) + 1
            py, px = np.nonzero((lab != main) & (lab > 0))
            out.append(Warning(
                f"{doc.label(r.name)} is now in {n} pieces ({int(sizes.sum() - sizes.max()):,} "
                f"tile(s) apart from the rest).",
                (int(px[0] + x0), int(py[0] + y0)), "province.pieces", r.name))
    for (kind, x, y), was in (markers_before or {}).items():
        if int(doc.keys[y, x]) not in MARKER_KEYS:
            continue
        now = doc.marker_owner(kind, x, y)
        if now != was:
            if was and not now:
                msg = (f"{doc.label(was)}'s {kind} at {x},{y} now has no province beside it "
                       f"the game would give it to.")
            elif was:
                msg = (f"{doc.label(was)}'s {kind} at {x},{y} would now go to "
                       f"{doc.label(now)}.")
            else:
                msg = f"The {kind} at {x},{y} now belongs to {doc.label(now)}."
            out.append(Warning(msg, (x, y), f"{kind}.owner", was or now or ""))
    return out


RIVER_KEYS = tuple(vocab.FEATURE[c].key for c in vocab.RIVER_PARTS)
SOURCE_KEY = vocab.FEATURE["river_source"].key


def river_warnings(doc: MapDoc, tiles: Optional[Tiles] = None, limit: int = 0) -> List[Warning]:
    """The engine's river rules, for the rivers a features stroke touched
    (or every river when ``tiles`` is None): a river is a tree of
    four-connected tiles with a source on it; a tile joined only at a
    corner, a tile with river on all four sides, a lone tile, a loop, or a
    river with no source are each reported. ``limit`` caps how many of each
    rule are listed (0: no cap); the rest are counted in one line."""
    if not doc.usable("features"):
        return []
    fk = doc.tile_keys("features")
    river = np.isin(fk, RIVER_KEYS)
    lab, n = connect.label(river)
    if not n:
        return []
    keep = np.zeros(n + 1, dtype=bool)
    if tiles is None:
        keep[1:] = True
    else:
        xs, ys = _tiles(doc, tiles)
        if not len(xs):
            return []
        x0, x1 = max(0, int(xs.min()) - 2), min(doc.width - 1, int(xs.max()) + 2)
        y0, y1 = max(0, int(ys.min()) - 2), min(doc.height - 1, int(ys.max()) + 2)
        keep[np.unique(lab[y0:y1 + 1, x0:x1 + 1])] = True
        keep[0] = False
    # per river: tiles, joins between neighbours, sources, first tile
    size = np.bincount(lab.ravel(), minlength=n + 1)
    h_join = lab[:, 1:][river[:, 1:] & river[:, :-1]]
    v_join = lab[1:][river[1:] & river[:-1]]
    joins = np.bincount(np.concatenate([h_join, v_join]), minlength=n + 1)
    sources = np.bincount(lab[fk == SOURCE_KEY], minlength=n + 1)
    flat = lab.ravel()
    order = np.argsort(flat, kind="stable")
    firsts = np.searchsorted(flat[order], np.arange(n + 1))
    first_idx = order[np.minimum(firsts, len(order) - 1)]

    rows: Dict[str, List[Warning]] = {}

    def add(rule: str, w: Warning) -> None:
        rows.setdefault(rule, []).append(w)

    def at(i: int) -> Tuple[int, int]:
        return int(i % doc.width), int(i // doc.width)

    for c in np.nonzero(keep & (joins > size - 1))[0].tolist():
        p = at(first_idx[c])
        add("river.rejoin", Warning(f"The river through {p[0]},{p[1]} closes a loop; the engine "
                                    f"builds rivers as branches with one mouth.", p, "river.rejoin"))
    for c in np.nonzero(keep & (sources == 0) & (size > 0))[0].tolist():
        if c == 0:
            continue
        p = at(first_idx[c])
        add("river.no_source", Warning(f"The river through {p[0]},{p[1]} has no source (a white "
                                       f"pixel) anywhere on it.", p, "river.no_source"))
    rp = np.pad(river, 1)
    card = (rp[:-2, 1:-1].astype(np.int8) + rp[2:, 1:-1] + rp[1:-1, :-2] + rp[1:-1, 2:])
    diag = (rp[:-2, :-2].astype(np.int8) + rp[:-2, 2:] + rp[2:, :-2] + rp[2:, 2:])
    mine = river & keep[lab]
    for y, x in zip(*np.nonzero(mine & (card == 4))):
        add("river.fourway", Warning(f"The river tile at {x},{y} has river on all four sides; the "
                                     f"engine runs one course through a tile.", (int(x), int(y)),
                                     "river.fourway"))
    lone = mine & (card == 0)
    for y, x in zip(*np.nonzero(lone & (diag > 0))):
        add("river.diagonal", Warning(f"The river tile at {x},{y} meets the rest of the river only "
                                      f"at a corner, so the water stops there.", (int(x), int(y)),
                                      "river.diagonal"))
    for y, x in zip(*np.nonzero(lone & (diag == 0))):
        add("river.isolated", Warning(f"The river tile at {x},{y} touches no other river tile.",
                                      (int(x), int(y)), "river.isolated"))
    out: List[Warning] = []
    for rule in ("river.rejoin", "river.no_source", "river.fourway", "river.diagonal", "river.isolated"):
        got = rows.get(rule, [])
        if limit and len(got) > limit:
            out += got[:limit]
            out.append(Warning(f"... and {len(got) - limit:,} more like that.", got[limit].tile, rule))
        else:
            out += got
    return out
