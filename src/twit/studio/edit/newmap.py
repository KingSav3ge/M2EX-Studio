"""A new campaign on a new map.

Everything a map needs to load, made in one plan: every layer at the size
asked for, a ``descr_terrain.txt`` with that size, a ``descr_regions.txt``
declaring every province colour, a ``descr_strat.txt`` giving every province
an owner, and the names the game shows for all of them.

**Where it goes.** The new map is a campaign's own map: its layers and its
``descr_terrain.txt`` / ``descr_regions.txt`` go in the new campaign's folder,
which the engine reads before the base map's. The base map and every other
campaign are not touched; the Studio opens the new campaign on its own map
(the campaign list marks it "own map"). A separate mod folder is not offered:
it would need a copy of the whole mod's models and textures to load.

**The land** comes from one of three places:

* ``island`` - a coastline grown from layered noise over the share of the map
  asked for (the same seed gives the same map), rising away from the coast;
* ``picture`` - a picture's sea colour decides land and sea and its
  brightness the heights (as Generate > Heights from a picture);
* ``real`` - the real ground under a real-world box (as Generate > Heights from
  the real world, the whole map), optionally with rivers, cliffs, volcanoes,
  forests and wetlands from OpenStreetMap and climates from a Koppen-Geiger map.

**Provinces** are cut from the land around evenly spread seeds (k-means over
the land tiles, every sizeable island getting its share) and grown out from
them a ring at a time, so each one is in one piece. Islets too small for a
province join the nearest one. Each province gets a settlement on a tile whose
four neighbours are its own, and, where it has coast on open sea, a port on
one of its own coast tiles beside the sea (as working mods place them).

**Who holds what.** Each faction picked gets one province, spread across the
map, with its leader standing in the settlement and the bodyguard unit the EDU
gives it; every other province is the rebels'. The new campaign's other files
(the menu pictures and whatever else the engine reads from the folder) are
copied from a campaign that works, and the files that name provinces are
written fresh: the strat, the script, the events, the mercenaries, the win
conditions and the name lookup. The menu's title and blurb are copied under
the new campaign's key, with the title and blurb given here.
"""
from __future__ import annotations

import colorsys
import dataclasses
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..formats import tga
from ..formats.text import TextDoc
from ..game import vocab
from ..game.moddata import ModData
from ..game.names import LOOKUP_NAME, NAMES_REL, LookupFile, NamesFile
from ..game.regions import Region, RegionsFile
from ..game.strat import CampaignSettings, CharacterSpec, StratFile
from ..game.terrain import LAYERS, LAYER, Terrain, layer_size
from . import connect, generate as G
from .mapdoc import CAMPAIGN_REL, RWM_NAME, MapDoc, StudioError
from .save import FileChange, SavePlan

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
MIN_SIDE, MAX_SIDE = 24, 4095        # 4095: the 2x+1 layers stay within 8,191 pixels
MAX_PROVINCES = 4096
PROVEN_PROVINCES = 1874        # the most known to run in game (DLVA, on M2EX)
PROVEN_SIDE = 4080             # the largest side known to run in game (DLVA, 4080 x 2040)
STOCK_MAX = 510                 # the unmodified engine's largest side
MIN_TILES = 16                  # a province smaller than this isn't worth a settlement
SEA_BLUE = (0, 0, 253)
REWRITTEN = ("descr_strat.txt", "campaign_script.txt", "descr_events.txt",
             "descr_mercenaries.txt", "descr_win_conditions.txt", LOOKUP_NAME)
NOT_COPIED = ("custom_tiles_db.txt", RWM_NAME, "descr_terrain.txt", "descr_regions.txt") + \
    tuple(s.file for s in LAYERS)
DESCRIPTIONS_REL = "text/campaign_descriptions.txt"
SCRIPT = ["script", "", "end_script", ""]

Progress = Optional[Callable[[str], None]]


@dataclass
class NewMapSpec:
    campaign: str
    width: int = 160
    height: int = 120
    land: str = "island"                 # island, picture, real
    share: float = 0.45                  # island: share of the map that is land
    seed: int = 1
    picture: Optional[Path] = None
    tolerance: int = 40
    land_method: str = "colour"          # picture: colour, auto, border, brightness, mask
    threshold: int = 128
    mask: Optional[Path] = None
    invert_land: bool = False
    cleanup: int = 0
    min_island: int = 0
    rivers: bool = False                 # rivers from the heights
    box: object = None                   # realworld.Box
    fetch: object = None                 # realworld fetcher
    osm: Optional[Sequence[str]] = None  # what to draw from OpenStreetMap
    ask: object = None                   # Overpass asker
    koppen: Optional[Path] = None
    provinces: int = 24
    factions: List[str] = field(default_factory=list)
    template: str = ""                   # campaign to copy the rest from
    climate: str = ""                    # "" = by ground type
    title: str = ""
    blurb: str = ""


@dataclass
class Province:
    name: str                            # region key, e.g. Valdren_Province
    town: str                            # settlement key, e.g. Valdren
    shown: str                           # the name the game shows
    rgb: Tuple[int, int, int]
    seat: Tuple[int, int]                # image tile
    tiles: int
    faction: str = "slave"
    port: Optional[Tuple[int, int]] = None


@dataclass
class NewMap:
    spec: NewMapSpec
    layers: Dict[str, np.ndarray]
    terrain: Terrain
    provinces: List[Province]
    notes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# checking the form

def check_spec(doc: MapDoc, spec: NewMapSpec) -> List[str]:
    out = []
    if not NAME_RE.match(spec.campaign or ""):
        out.append("The campaign name must be one word of letters, digits and underscores, starting "
                   "with a letter (it becomes the folder name and the menu key).")
    elif (doc.mod.data / CAMPAIGN_REL / spec.campaign).exists():
        out.append(f"There is already a campaign folder called {spec.campaign}.")
    if not (MIN_SIDE <= spec.width <= MAX_SIDE and MIN_SIDE <= spec.height <= MAX_SIDE):
        out.append(f"The map must be {MIN_SIDE} to {MAX_SIDE} tiles on each side.")
    if spec.land not in ("island", "picture", "real"):
        out.append("Choose where the land comes from.")
    if spec.land == "picture" and not (spec.picture and Path(spec.picture).is_file()):
        out.append("Choose the picture to take the land from.")
    if spec.land == "real" and (spec.box is None or spec.fetch is None):
        out.append("Set the real-world box first.")
    if spec.land == "island" and not (0.05 <= spec.share <= 0.9):
        out.append("The island should cover 5% to 90% of the map.")
    room = spec.width * spec.height * (spec.share if spec.land == "island" else 0.5)
    if spec.provinces < 1:
        out.append("Ask for at least one province.")
    elif spec.provinces > MAX_PROVINCES:
        out.append(f"The Studio makes at most {MAX_PROVINCES:,} provinces.")
    elif spec.land == "island" and spec.provinces * MIN_TILES > room:
        out.append(f"{spec.provinces} provinces need about {spec.provinces * MIN_TILES:,} land tiles; "
                   f"make the map or the island bigger, or ask for fewer.")
    if not spec.factions:
        out.append("Pick at least one faction to play.")
    if len(spec.factions) > spec.provinces:
        out.append("Each faction needs a province of its own: pick fewer factions or ask for more provinces.")
    if "slave" in spec.factions:
        out.append("The rebels (slave) hold every province nobody else does; don't pick them.")
    if spec.template and spec.template not in doc.mod.campaigns():
        out.append(f"There is no campaign {spec.template} to copy from.")
    if not spec.template and not doc.mod.campaigns():
        out.append("The mod has no campaign to copy the menu files from.")
    return out


# ---------------------------------------------------------------------------
# a staging map to run the generators on

def _blank(rule: str, w: int, h: int, rgb) -> np.ndarray:
    size = layer_size(rule, w, h)
    a = np.empty((size[1], size[0], 3), np.uint8)
    a[:] = rgb
    return a


def _stage(doc: MapDoc, spec: NewMapSpec, folder: Path) -> MapDoc:
    base = folder / "data/world/maps/base"
    base.mkdir(parents=True)
    w, h = spec.width, spec.height
    terrain = Terrain.parse(doc.terrain.text().copy())
    terrain.set("width", w)
    terrain.set("height", h)
    terrain.doc.write(base / "descr_terrain.txt")
    sea = doc.water_colours().get("regions", (41, 140, 233))
    climate0 = next((c.rgb for c in doc.climates if c.rgb), (0, 0, 0))
    first = {"regions": sea, "heights": SEA_BLUE, "ground_types": vocab.GROUND["sea_deep"].rgb,
             "climates": climate0, "features": (0, 0, 0)}
    for code, rgb in first.items():
        spec_ = LAYER[code]
        tga.write(base / spec_.file, _blank(spec_.rule, w, h, rgb), tga.TgaLayout())
    TextDoc.new([]).write(base / "descr_regions.txt")
    stage = MapDoc(folder, "")
    stage.climates = doc.climates
    return stage


# ---------------------------------------------------------------------------
# an island from noise

def _noise(h: int, w: int, rng: np.random.Generator, octaves: int = 7) -> np.ndarray:
    out = np.zeros((h, w))
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = 2 ** (o + 2)
        grid = rng.random((cells + 1, cells + 1))
        ys = np.linspace(0, cells, h, endpoint=False) + rng.random() * 0.999
        xs = np.linspace(0, cells, w, endpoint=False) + rng.random() * 0.999
        ys = np.minimum(ys, cells - 1e-6)
        xs = np.minimum(xs, cells - 1e-6)
        y0, x0 = ys.astype(int), xs.astype(int)
        ty, tx = (ys - y0)[:, None], (xs - x0)[None, :]
        ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
        a = grid[y0][:, x0]
        b = grid[y0][:, x0 + 1]
        c = grid[y0 + 1][:, x0]
        d = grid[y0 + 1][:, x0 + 1]
        out += amp * ((a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty)
        total += amp
        amp *= 0.5
    return out / total


def island_heights(stage: MapDoc, share: float, seed: int) -> G.GenResult:
    """Heights for a noisy island over ``share`` of the map."""
    hh, ww = stage.layers["heights"].pixels.shape[:2]
    rng = np.random.default_rng(seed)
    n = _noise(hh, ww, rng)
    yy, xx = np.mgrid[0:hh, 0:ww]
    r = np.hypot((xx - ww / 2) / (ww / 2), (yy - hh / 2) / (hh / 2))
    warp = _noise(hh, ww, rng, octaves=4)
    r = np.hypot((xx - ww / 2) / (ww / 2) + (warp - 0.5) * 0.6, (yy - hh / 2) / (hh / 2) + (n - 0.5) * 0.6)
    score = n * 1.5 + (1 - np.minimum(r, 1.4)) * 0.9
    margin = 4                                        # corners of sea kept along the edge
    score[:margin] = score[-margin:] = -9
    score[:, :margin] = score[:, -margin:] = -9
    land = score > np.quantile(score, 1 - share)
    lab, k = connect.label(land)
    if k > 1:                                         # drop specks of land
        sizes = np.bincount(lab.ravel())
        sizes[0] = 0
        land &= sizes[lab] >= max(9, int(sizes.max() * 0.01))
    dist = G._distance_from(~land, limit=200).astype(float)
    top = max(1.0, float(dist[land].max())) if land.any() else 1.0
    rise = (dist / top) ** 0.8 * 0.75 + n * 0.35
    rise = np.clip(rise, 0, 1)
    out = np.empty((hh, ww, 3), np.uint8)
    grey = np.clip(np.rint(6 + rise * 215), 1, 255).astype(np.uint8)
    out[...] = grey[..., None]
    sea_d = G._distance_from(land, limit=60).astype(float)
    blue = np.clip(np.rint(250 - sea_d * 2.2), 80, 253).astype(np.uint8)
    out[~land] = 0
    out[~land, 2] = blue[~land]
    res = G.GenResult("island", {"heights": out})
    res.notes.append(f"An island from noise (seed {seed}) over {land.mean():.0%} of the map.")
    return res


# ---------------------------------------------------------------------------
# provinces

def _farthest_brute(points: np.ndarray, k: int, rng) -> np.ndarray:
    first = int(rng.integers(len(points)))
    chosen = [first]
    d = ((points - points[first]) ** 2).sum(1)
    for _ in range(1, k):
        i = int(np.argmax(d))
        chosen.append(i)
        d = np.minimum(d, ((points - points[i]) ** 2).sum(1))
    return points[chosen].astype(np.float64)


def _farthest(points: np.ndarray, k: int, rng) -> np.ndarray:
    """k points spread apart: each the one farthest from those already
    chosen (ties to the lowest index), the same choice as comparing every
    point each time. Kept on a grid, so a new point only updates the cells
    near it and the farthest is found from each cell's own farthest."""
    n = len(points)
    if k <= 64 or n * k <= 20_000_000:
        return _farthest_brute(points, k, rng)
    first = int(rng.integers(n))
    pts = points.astype(np.int64)
    lo = pts.min(0)
    span = pts.max(0) - lo + 1
    cell = max(4, int(np.sqrt(span[0] * span[1] / 4096)))       # about 4,096 cells
    gw, gh = int(span[0] // cell) + 1, int(span[1] // cell) + 1
    key = ((pts[:, 1] - lo[1]) // cell) * gw + (pts[:, 0] - lo[0]) // cell
    order = np.argsort(key, kind="stable")                      # index order within a cell
    sp = pts[order]
    start = np.searchsorted(key[order], np.arange(gw * gh + 1))
    d = ((sp - pts[first]) ** 2).sum(1)
    big = np.iinfo(np.int64).max
    cmax = np.full(gw * gh, -1, np.int64)
    carg = np.full(gw * gh, big, np.int64)                      # lowest original index at the max

    def refresh(c0: int, c1: int) -> None:                      # cells c0..c1-1
        for c in range(c0, c1):
            a, b = start[c], start[c + 1]
            if a == b:
                continue
            seg = d[a:b]
            m = seg.max()
            cmax[c] = m
            carg[c] = order[a + int(np.argmax(seg == m))]
    refresh(0, gw * gh)
    chosen = [first]
    for _ in range(1, k):
        m = cmax.max()
        cand = np.flatnonzero(cmax == m)
        i = int(carg[cand].min())
        chosen.append(i)
        x, y = pts[i]
        r = int(np.ceil(np.sqrt(m)))                            # nothing farther can get nearer
        x0 = max(0, (x - r - lo[0]) // cell); x1 = min(gw - 1, (x + r - lo[0]) // cell)
        y0 = max(0, (y - r - lo[1]) // cell); y1 = min(gh - 1, (y + r - lo[1]) // cell)
        for gy in range(int(y0), int(y1) + 1):
            c0, c1 = gy * gw + int(x0), gy * gw + int(x1) + 1
            a, b = start[c0], start[c1]
            if a == b:
                continue
            seg = sp[a:b]
            nd = (seg[:, 0] - x) ** 2 + (seg[:, 1] - y) ** 2
            np.minimum(d[a:b], nd, out=d[a:b])
            refresh(c0, c1)
    return points[chosen].astype(np.float64)


def _nearest_brute(points: np.ndarray, centres: np.ndarray) -> np.ndarray:
    out = np.empty(len(points), np.int64)
    c = centres.astype(np.float64)
    for s in range(0, len(points), 16384):
        p = points[s:s + 16384].astype(np.float64)
        d = (p[:, None, 0] - c[None, :, 0]) ** 2 + (p[:, None, 1] - c[None, :, 1]) ** 2
        out[s:s + 16384] = np.argmin(d, axis=1)
    return out


def _nearest(points: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """Index of the nearest centre for each point ((n, 2) x, y), exactly as
    a full comparison gives it (ties to the lowest index), but bucketed on
    a grid so a big map with thousands of provinces takes seconds: each
    cell's points look at the centres in a block around it, widened for
    any point whose best so far could still be beaten from outside."""
    n, k = len(points), len(centres)
    if n == 0:
        return np.empty(0, np.int64)
    if k <= 64 or n * k <= 4_000_000:
        return _nearest_brute(points, centres)
    p = points.astype(np.float64)
    c = centres.astype(np.float64)
    lo = np.minimum(p.min(0), c.min(0))
    hi = np.maximum(p.max(0), c.max(0))
    span = np.maximum(hi - lo, 1.0)
    cell = max(1.0, float(np.sqrt(span[0] * span[1] / k)) * 1.5)   # about two centres a cell
    gw, gh = int(span[0] // cell) + 1, int(span[1] // cell) + 1
    pcx = ((p[:, 0] - lo[0]) // cell).astype(np.int64)
    pcy = ((p[:, 1] - lo[1]) // cell).astype(np.int64)
    ccx = ((c[:, 0] - lo[0]) // cell).astype(np.int64)
    ccy = ((c[:, 1] - lo[1]) // cell).astype(np.int64)
    # centres of each grid cell, as slices of one sorted list
    corder = np.argsort(ccy * gw + ccx, kind="stable")
    ckey = (ccy * gw + ccx)[corder]
    cstart = np.searchsorted(ckey, np.arange(gw * gh), "left")
    cstop = np.searchsorted(ckey, np.arange(gw * gh), "right")
    out = np.empty(n, np.int64)
    pkey = pcy * gw + pcx
    porder = np.argsort(pkey, kind="stable")
    bounds = np.flatnonzero(np.diff(pkey[porder])) + 1
    for grp in np.split(porder, bounds):
        gx, gy = int(pcx[grp[0]]), int(pcy[grp[0]])
        todo = grp
        r = 1
        while len(todo):
            x0, x1 = max(gx - r, 0), min(gx + r, gw - 1)
            y0, y1 = max(gy - r, 0), min(gy + r, gh - 1)
            cand = np.concatenate([corder[cstart[yy * gw + x0]:cstop[yy * gw + x1]] for yy in range(y0, y1 + 1)])
            if len(cand) == 0 and (x0, y0, x1, y1) != (0, 0, gw - 1, gh - 1):
                r += 1
                continue
            cand = np.sort(cand)                       # ties to the lowest index, as argmin
            pp = p[todo]
            d = (pp[:, None, 0] - c[None, cand, 0]) ** 2 + (pp[:, None, 1] - c[None, cand, 1]) ** 2
            j = np.argmin(d, axis=1)
            best = d[np.arange(len(todo)), j]
            # how far the searched block reaches from each point (a side at the grid's edge reaches all)
            reach = np.full(len(todo), np.inf)
            if x0 > 0:
                reach = np.minimum(reach, pp[:, 0] - (lo[0] + x0 * cell))
            if x1 < gw - 1:
                reach = np.minimum(reach, lo[0] + (x1 + 1) * cell - pp[:, 0])
            if y0 > 0:
                reach = np.minimum(reach, pp[:, 1] - (lo[1] + y0 * cell))
            if y1 < gh - 1:
                reach = np.minimum(reach, lo[1] + (y1 + 1) * cell - pp[:, 1])
            sure = best < reach ** 2
            out[todo[sure]] = cand[j[sure]]
            todo = todo[~sure]
            r += 1
    return out


def _kmeans(points: np.ndarray, k: int, rng, rounds: int = 8) -> np.ndarray:
    """k seed tiles spread evenly over ``points`` ((n, 2) x, y)."""
    if k >= len(points):
        return points[:k].copy()
    centres = _farthest(points, k, rng)
    px, py = points[:, 0].astype(np.float64), points[:, 1].astype(np.float64)
    for _ in range(rounds):
        who = _nearest(points, centres)
        cnt = np.bincount(who, minlength=k)
        sx = np.bincount(who, weights=px, minlength=k)
        sy = np.bincount(who, weights=py, minlength=k)
        has = cnt > 0
        centres[has, 0] = sx[has] / cnt[has]
        centres[has, 1] = sy[has] / cnt[has]
    # each seed on a land tile of its own cluster, nearest its centre
    who = _nearest(points, centres)
    d = (px - centres[who, 0]) ** 2 + (py - centres[who, 1]) ** 2
    order = np.lexsort((np.arange(len(points)), d, who))
    first = order[np.r_[True, who[order][1:] != who[order][:-1]]]
    return points[first]


def _grow(owner: np.ndarray, passable: np.ndarray, speed: Optional[np.ndarray] = None,
          rng=None) -> np.ndarray:
    """Every passable cell to the owner it is nearest (four-connected),
    grown a ring at a time; ties go to the first neighbour looked at. With
    ``speed`` (0..1 per cell) a cell next to a province is taken only with
    that chance each round, so borders wander instead of running straight;
    each province stays in one piece either way."""
    owner = owner.copy()
    while True:
        free = passable & (owner < 0)
        if not free.any():
            break
        new = owner.copy()
        gate = None if speed is None else (rng.random(owner.shape) < speed)
        reached = np.zeros(owner.shape, bool)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            src = np.full_like(owner, -1)
            ys = slice(max(dy, 0), owner.shape[0] + min(dy, 0))
            yd = slice(max(-dy, 0), owner.shape[0] + min(-dy, 0))
            xs = slice(max(dx, 0), owner.shape[1] + min(dx, 0))
            xd = slice(max(-dx, 0), owner.shape[1] + min(-dx, 0))
            src[yd, xd] = owner[ys, xs]
            take = free & (new < 0) & (src >= 0)
            reached |= take
            if gate is not None:
                take &= gate
            new[take] = src[take]
        if not reached.any():
            break
        owner = new
    return owner


def _tiles_of(lab: np.ndarray, labels) -> Dict[int, Tuple[np.ndarray, np.ndarray]]:
    """(ys, xs) of the tiles of each label wanted, from one sort of the map
    rather than one pass over it per label."""
    flat = lab.ravel()
    want = np.asarray(sorted({int(v) for v in labels}), dtype=flat.dtype)
    idx = np.flatnonzero(np.isin(flat, want))
    idx = idx[np.argsort(flat[idx], kind="stable")]
    cuts = np.searchsorted(flat[idx], want, "left"), np.searchsorted(flat[idx], want, "right")
    w = lab.shape[1]
    return {int(v): np.divmod(idx[a:b], w) for v, a, b in zip(want, *cuts)}


def voronoi(land: np.ndarray, lab: np.ndarray, seeds: Sequence[Tuple[int, int, int]], rng) -> np.ndarray:
    """Each land tile to the nearest seed on its own piece of land, measured
    over a gently warped grid so borders wander; then any part of a
    province cut off from its seed is handed to the neighbours, grown a
    ring at a time, so every province is in one piece."""
    h, w = land.shape
    owner = np.full(land.shape, -1, np.int64)
    if not seeds:
        return owner
    radius = max(2.0, float(np.sqrt(land.sum() / len(seeds) / np.pi)))
    wx = (_noise(h, w, rng, octaves=5) - 0.5) * radius * 1.1
    wy = (_noise(h, w, rng, octaves=5) - 0.5) * radius * 1.1
    sx = np.array([s[0] for s in seeds], float)
    sy = np.array([s[1] for s in seeds], float)
    piece = np.array([s[2] for s in seeds])
    sxw = sx + wx[sy.astype(int), sx.astype(int)]
    syw = sy + wy[sy.astype(int), sx.astype(int)]
    where = _tiles_of(lab, np.unique(piece))
    for i in np.unique(piece):
        mine = np.flatnonzero(piece == i)
        ys, xs = where[int(i)]
        pts = np.stack([xs + wx[ys, xs], ys + wy[ys, xs]], 1)
        who = _nearest(pts, np.stack([sxw[mine], syw[mine]], 1))
        owner[ys, xs] = mine[who]
    # cut-off parts back to the pool (one sort finds every province's tiles)
    flat = owner.ravel()
    idx = np.flatnonzero(flat >= 0)
    idx = idx[np.argsort(flat[idx], kind="stable")]
    cuts = np.searchsorted(flat[idx], np.arange(len(seeds) + 1))
    for j, (x, y, _) in enumerate(seeds):
        at = idx[cuts[j]:cuts[j + 1]]
        if not len(at):
            continue
        ys, xs = np.divmod(at, w)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        sub = owner[y0:y1, x0:x1] == j
        l2, k2 = connect.label(sub)
        if k2 > 1:
            keep = l2[y - y0, x - x0]
            drop = sub & (l2 != keep)
            owner[y0:y1, x0:x1][drop] = -1
    owner = _grow(owner, land)
    return owner


def partition(land: np.ndarray, k: int, seed: int = 1) -> Tuple[np.ndarray, List[str]]:
    """(owner per tile, -1 for sea; notes). Islands of MIN_TILES or more get
    seeds in proportion to their size (at least one each while seeds last)."""
    rng = np.random.default_rng(seed + 7)
    notes: List[str] = []
    lab, n = connect.label(land)
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    sizes[0] = 0
    order = [i for i in np.argsort(-sizes) if sizes[i] >= MIN_TILES]
    if not order:
        raise StudioError("There is no piece of land big enough for a province.")
    order = order[:k]
    total = float(sum(sizes[i] for i in order))
    share = {i: max(1, int(k * sizes[i] / total)) for i in order}
    while sum(share.values()) > k:
        big = max(share, key=lambda i: share[i])
        share[big] -= 1
    left = k - sum(share.values())
    rema = sorted(order, key=lambda i: -(k * sizes[i] / total - share[i]))
    for i in rema[:left]:
        share[i] += 1
    seeds: List[Tuple[int, int, int]] = []           # x, y, land piece
    where = _tiles_of(lab, order)
    for i in order:
        ys, xs = where[int(i)]
        pts = np.stack([xs, ys], 1)
        want = min(share[i], max(1, len(pts) // MIN_TILES))
        seeds += [(int(x), int(y), int(i)) for x, y in _kmeans(pts, want, rng)]
    nxt = len(seeds)
    owner = voronoi(land, lab, seeds, rng)
    rest = land & (owner < 0)
    if rest.any():
        notes.append(f"{int(rest.sum()):,} tile(s) of islets too small for a province of their own "
                     f"joined the nearest province.")
        reach = _grow(owner, np.ones_like(land))
        owner[rest] = reach[rest]
    sz = np.bincount(owner[owner >= 0].ravel(), minlength=nxt)
    small = int((sz < MIN_TILES).sum())
    if small:
        notes.append(f"{small} province(s) came out under {MIN_TILES} tiles.")
    if nxt < k:
        notes.append(f"Only {nxt} provinces fit on the land (of {k} asked for).")
    return owner, notes


def _interior(owner: np.ndarray, depth: int = 3) -> np.ndarray:
    """How many rings of its own province surround each tile (0 at a border
    or the coast), up to ``depth``."""
    h, w = owner.shape
    d = np.zeros(owner.shape, np.int32)
    inside = owner >= 0
    for k in range(1, depth + 1):
        ok = inside.copy()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = np.full(owner.shape, -2, np.int64)
            sok = np.zeros(owner.shape, bool)
            ys = slice(max(dy, 0), h + min(dy, 0))
            yd = slice(max(-dy, 0), h + min(-dy, 0))
            xs = slice(max(dx, 0), w + min(dx, 0))
            xd = slice(max(-dx, 0), w + min(-dx, 0))
            sh[yd, xd] = owner[ys, xs]
            sok[yd, xd] = inside[ys, xs]
            ok &= (sh == owner) & sok
        d[ok] = k
        inside = ok
    return d


def seats(owner: np.ndarray, n: int) -> List[Tuple[int, int]]:
    """A settlement tile per province: as deep inside as it goes (to three
    rings), nearest the province's middle."""
    depth = _interior(owner)
    where = _tiles_of(owner, range(n))
    out = []
    for j in range(n):
        ys, xs = where.get(j, (np.empty(0, np.int64), np.empty(0, np.int64)))
        if not len(xs):
            out.append((-1, -1))
            continue
        cx, cy = xs.mean(), ys.mean()
        dj = depth[ys, xs]
        best = dj >= dj.max()
        if dj.max() >= 2:
            best = dj >= 2
        i = np.flatnonzero(best)[np.argmin(((xs[best] - cx) ** 2 + (ys[best] - cy) ** 2))]
        out.append((int(xs[i]), int(ys[i])))
    return out


def ports(owner: np.ndarray, water: np.ndarray, seat_list, avoid=()) -> Dict[int, Tuple[int, int]]:
    """A port for each province with a coast on open sea, where working
    mods keep theirs: on one of the province's own land tiles, with open
    sea beside it, nearest the settlement. Every neighbour of the tile is
    the province's own land or water, so the game can only give the port
    to that province; it is never the settlement's tile or beside it (the
    settlement keeps its province on all four sides), never next to
    another port, and never a tile whose loss would cut the province in two."""
    h, w = owner.shape
    open_sea = connect.touching_edge(water)
    pad = np.full((h + 2, w + 2), -1, np.int64)
    pad[1:-1, 1:-1] = np.where(water, -1, owner)
    wpad = np.zeros((h + 2, w + 2), bool)
    wpad[1:-1, 1:-1] = water
    spad = np.zeros((h + 2, w + 2), bool)
    spad[1:-1, 1:-1] = open_sea

    def at(dy, dx, a):
        return a[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]
    me = owner
    land = (me >= 0) & ~water
    side = ((0, 1), (0, -1), (1, 0), (-1, 0))
    ok = land.copy()
    for dy, dx in side:                    # each side neighbour: own land or water
        ok &= (at(dy, dx, pad) == me) | at(dy, dx, wpad)
    ok &= np.any([at(dy, dx, spad) for dy, dx in side], axis=0)
    # the own-land side neighbours must stay joined without this tile: two
    # side neighbours next to each other around a corner are joined through it
    # when that corner is own land too; opposite ones never are, locally
    own = {d: at(*d, pad) == me for d in side}
    corner = {(a, b): at(a[0] + b[0], a[1] + b[1], pad) == me
              for a, b in (((-1, 0), (0, 1)), ((0, 1), (1, 0)), ((1, 0), (0, -1)), ((0, -1), (-1, 0)))}
    count = sum(own[d].astype(np.int8) for d in side)
    links = sum((own[a] & own[b] & c).astype(np.int8) for (a, b), c in corner.items())
    # n own neighbours in a ring of four join up when n - 1 corner links hold (n = 4 has 4 links at most)
    ok &= (count <= 1) | (links >= count - 1)
    near_seat = np.zeros(owner.shape, bool)
    for sx, sy in seat_list:
        if sx >= 0:
            for dx, dy in ((0, 0),) + side:
                if 0 <= sx + dx < w and 0 <= sy + dy < h:
                    near_seat[sy + dy, sx + dx] = True
    ok &= ~near_seat
    taken = set(avoid)
    out: Dict[int, Tuple[int, int]] = {}
    flat = np.flatnonzero(ok)
    who = owner.ravel()[flat]
    order = np.argsort(who, kind="stable")
    groups = np.split(flat[order], np.flatnonzero(np.diff(who[order])) + 1) if len(flat) else []
    for g in groups:
        j = int(owner.ravel()[g[0]])
        sx, sy = seat_list[j]
        xs, ys = g % w, g // w
        for i in np.lexsort((g, (xs - sx) ** 2 + (ys - sy) ** 2)).tolist():
            t = (int(xs[i]), int(ys[i]))
            if t in taken or any((t[0] + a, t[1] + b) in taken for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                continue
            out[j] = t
            taken.add(t)
            break
    return out


def region_colours(n: int, avoid=()) -> List[Tuple[int, int, int]]:
    bad = {tuple(a) for a in avoid} | {(0, 0, 0), (255, 255, 255)}
    out, seen = [], set(bad)
    i = 0
    while len(out) < n:
        hue = (i * 0.618033988749895) % 1.0
        sat = (0.55, 0.85, 0.7, 0.95)[(i // 7) % 4]
        val = (0.85, 0.65, 0.95, 0.5)[(i // 3) % 4]
        rgb = tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(hue, sat, val))
        i += 1
        if rgb in seen:
            continue
        seen.add(rgb)
        out.append(rgb)
    return out


_ON = ("b", "c", "d", "f", "g", "k", "l", "m", "n", "p", "r", "s", "t", "v", "th", "br", "dr", "gr",
       "st", "kh", "vel", "mor", "tal", "ar")
_NU = ("a", "e", "i", "o", "u", "ae", "ia", "y", "ou", "ei")
_CO = ("n", "r", "l", "s", "th", "nd", "rn", "st", "m", "rd", "x", "ck", "lm", "ndor", "gar", "ven", "mar")


def place_names(n: int, seed: int, taken=()) -> List[str]:
    rng = np.random.default_rng(seed + 101)
    used = {t.lower() for t in taken}
    out = []
    tries = 0
    while len(out) < n:
        tries += 1
        parts = int(rng.integers(2, 4)) if tries < 20 * n else 4
        w = ""
        for p in range(parts):
            w += _ON[int(rng.integers(len(_ON)))] + _NU[int(rng.integers(len(_NU)))]
            if p == parts - 1 or rng.random() < 0.3:
                w += _CO[int(rng.integers(len(_CO)))]
        w = w[:1].upper() + w[1:]
        if len(w) < 4 or len(w) > 12 or w.lower() in used:
            continue
        used.add(w.lower())
        out.append(w)
    return out


def spread(points: Sequence[Tuple[int, int]], k: int) -> List[int]:
    """Indices of ``k`` points spread far apart (the first is the one
    nearest the middle of them all)."""
    if k <= 0:
        return []
    p = np.array(points, float)
    mid = p.mean(0)
    chosen = [int(np.argmin(((p - mid) ** 2).sum(1)))] if k == 1 else [int(np.argmax(((p - mid) ** 2).sum(1)))]
    d = ((p - p[chosen[0]]) ** 2).sum(1)
    while len(chosen) < k:
        i = int(np.argmax(d))
        chosen.append(i)
        d = np.minimum(d, ((p - p[i]) ** 2).sum(1))
    return chosen


# ---------------------------------------------------------------------------
# the build: layers and provinces (slow; runs off the window's thread)

def build(doc: MapDoc, spec: NewMapSpec, progress: Progress = None) -> NewMap:
    problems = check_spec(doc, spec)
    if problems:
        raise StudioError(" ".join(problems))
    say = progress or (lambda m: None)
    notes: List[str] = []
    warnings: List[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="m2ex-newmap-"))
    try:
        stage = _stage(doc, spec, tmp)
        say("Making the land...")
        if spec.land == "island":
            res = island_heights(stage, spec.share, spec.seed)
        elif spec.land == "picture":
            res = G.heights_from_picture(stage, Path(spec.picture), keep_coast=False,
                                         tolerance=spec.tolerance, land_method=spec.land_method,
                                         threshold=spec.threshold, mask_path=spec.mask,
                                         invert_land=spec.invert_land, cleanup=spec.cleanup,
                                         min_island=spec.min_island)
            res.layers.pop("ground_types", None)
        else:
            from . import realworld as RW
            res = RW.heights_from_real(stage, spec.box, spec.fetch, whole=True)
            res.warnings = [w for w in res.warnings if "Regions and ground types" not in w]
        G.apply(stage, res)
        notes += res.notes
        warnings += res.warnings
        land = ~stage.water
        if land.sum() < MIN_TILES:
            raise StudioError("That leaves almost no land on the map.")

        say("Cutting provinces...")
        owner, pnotes = partition(land, spec.provinces, spec.seed)
        notes += pnotes
        n = int(owner.max()) + 1
        seat_list = seats(owner, n)
        ring = _interior(owner, 1)
        thin = [j for j in range(n) if seat_list[j][0] >= 0 and ring[seat_list[j][1], seat_list[j][0]] < 1]
        if thin:
            warnings.append(f"{len(thin)} province(s) are too thin for a settlement with its own "
                            f"province on all four sides; Check map will point at them.")
        port_at = ports(owner, stage.water, seat_list)
        sea_rgb = doc.water_colours().get("regions", (41, 140, 233))
        colours = region_colours(n, avoid=[sea_rgb])
        taken = set(doc.names.entries()) | {r.name for r in doc.regions_file.regions} | \
            {r.settlement for r in doc.regions_file.regions}
        names = place_names(n, spec.seed, taken={t.replace("_Province", "") for t in taken})
        sizes = np.bincount(owner[owner >= 0].ravel(), minlength=n)
        provinces = [Province(f"{nm}_Province", nm, nm, colours[j], seat_list[j], int(sizes[j]),
                              port=port_at.get(j)) for j, nm in enumerate(names)]
        # factions, spread out
        for f, j in zip(spec.factions, spread([p.seat for p in provinces], len(spec.factions))):
            provinces[j].faction = f

        reg = np.empty((spec.height, spec.width, 3), np.uint8)
        reg[:] = sea_rgb
        lut = np.array([p.rgb for p in provinces], np.uint8).reshape(-1, 3)
        mine = owner >= 0
        reg[mine] = lut[owner[mine]]
        for p in provinces:
            reg[p.seat[1], p.seat[0]] = vocab.SETTLEMENT_RGB
            if p.port:
                reg[p.port[1], p.port[0]] = vocab.PORT_RGB
        with stage.step("provinces"):
            stage.put("regions", np.arange(reg.shape[0] * reg.shape[1]), reg.reshape(-1, 3))
        stage._rebuild()

        say("Ground and climates...")
        gres = G.ground_from_heights(stage, sea_by_distance=True)
        G.apply(stage, gres)
        if spec.rivers:
            say("Rivers...")
            try:
                rres = G.rivers_from_heights(stage, replace=False)
                G.apply(stage, rres)
                notes += rres.notes
                warnings += rres.warnings
            except StudioError as exc:
                warnings.append(f"No rivers: {exc}")
        if spec.climate:
            cres = G.climates_from_ground(stage, {}, fill=spec.climate)
        elif spec.land == "real" and spec.koppen:
            from . import realworld as RW
            cres = RW.koppen_climates(stage, spec.box, Path(spec.koppen), RW.suggest_koppen(stage))
        else:
            mapping = G.suggest_climates(stage)
            if mapping:
                cres = G.climates_from_ground(stage, mapping)
            else:
                cres = None
                warnings.append("None of the mod's climate names suggested a climate for a ground type, "
                                "so the whole map has the first one; paint or generate climates after.")
        if cres is not None:
            # the sea takes the climate of the land nearest it
            G.apply(stage, cres)
            notes += cres.notes
        if spec.land == "real" and spec.osm and spec.ask is not None:
            say("Asking OpenStreetMap...")
            from . import osm
            try:
                ores = osm.features_from_osm(stage, spec.box, spec.ask, list(spec.osm))
                G.apply(stage, ores)
                notes += ores.notes
                warnings += ores.warnings
            except StudioError as exc:
                warnings.append(f"OpenStreetMap features were left out: {exc}")

        layers = {code: stage.layers[code].pixels.copy() for code in
                  ("regions", "heights", "ground_types", "climates", "features")}
        w, h = spec.width, spec.height
        layers["fog"] = _blank("centre", w, h, (255, 255, 255))
        layers["trade_routes"] = _blank("tile", w, h, (0, 0, 0))
        layers["roughness"] = _blank("double", w, h, (0, 0, 0))
        fe = doc.layers.get("fe")
        if fe is not None and fe.present:
            layers["fe"] = front_end(reg, owner >= 0, fe.width, fe.height, sea_rgb)
        terrain = Terrain.parse(doc.terrain.text().copy())
        terrain.set("width", w)
        terrain.set("height", h)
        if max(w, h) > STOCK_MAX:
            warnings.append(f"The map is over {STOCK_MAX} tiles on a side, the unmodified engine's largest; "
                            f"M2EX's own limit applies.")
        if max(w, h) > PROVEN_SIDE:
            warnings.append(f"The map is over {PROVEN_SIDE:,} tiles on a side, the largest known to run in "
                            f"game (DLVA); try it in game before building on it.")
        if n > PROVEN_PROVINCES:
            warnings.append(f"{n:,} provinces is more than the {PROVEN_PROVINCES:,} known to run in game "
                            f"(DLVA); try it in game before building on it.")
        notes.append(f"{n} provinces on {int(land.sum()):,} land tiles; {len(port_at)} with a port.")
        return NewMap(spec, layers, terrain, provinces, notes, warnings)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def front_end(reg: np.ndarray, land: np.ndarray, fw: int, fh: int, sea) -> np.ndarray:
    """The faction-select screen's map: the provinces on a dark sea."""
    h, w = land.shape
    ys = np.minimum((np.arange(fh) * h / fh).astype(int), h - 1)
    xs = np.minimum((np.arange(fw) * w / fw).astype(int), w - 1)
    out = reg[ys][:, xs].copy()
    lm = land[ys][:, xs]
    out[~lm] = (18, 40, 70)
    k = (out[..., 0] == 0) & (out[..., 1] == 0) & (out[..., 2] == 0)
    out[k] = (220, 220, 220)
    return out


# ---------------------------------------------------------------------------
# the plan: the files (quick)

def _layout(doc: MapDoc, code: str) -> tga.TgaLayout:
    lay = doc.layers.get(code)
    if lay is None or lay.layout is None:
        return tga.TgaLayout()
    alpha = lay.layout.alpha if isinstance(lay.layout.alpha, int) else 255
    return dataclasses.replace(lay.layout, alpha=alpha)


def faction_leader_name(md: ModData, faction: str) -> str:
    bf = md.file("names")
    blk = bf.get(faction) if bf else None
    if blk is None:
        return ""
    section = ""
    for line in blk.lines()[1:]:
        t = line.split(";")[0].strip()
        if not t:
            continue
        if t in ("characters", "surnames", "women"):
            section = t
            continue
        if section == "characters":
            return t.split()[0]
    return ""


def bodyguard(md: ModData, faction: str) -> str:
    """The first unit the EDU marks general_unit for ``faction``."""
    bf = md.file("units")
    if bf is None:
        return ""
    fallback = ""
    for name in bf.names():
        blk = bf.get(name)
        attrs = " ".join(v for _, v in blk.values("attributes"))
        if "general_unit" not in attrs:
            continue
        owners = [x.strip() for _, v in blk.values("ownership") for x in v.split(",")]
        if faction in owners:
            return name
        fallback = fallback or name
    return ""


def _template_region(doc: MapDoc) -> Region:
    for r in doc.regions_file.regions:
        if r.religions:
            return r
    return doc.regions_file.regions[0] if doc.regions_file.regions else \
        Region("x", "x", "slave", "Bandit_Rebels", (0, 0, 0), [], 5, 4, [("catholic", 100)])


def _strat(doc: MapDoc, nm: NewMap, src: Optional[StratFile], md: ModData, warnings: List[str]) -> TextDoc:
    spec = nm.spec
    h = spec.height
    lines: List[str] = []
    if src is not None and src.factions:
        top = src.doc.lines[:src.factions[0].start]
        drop = {o.line for o in src.objects}
        top = [l for i, l in enumerate(top) if i not in drop]
    else:
        top = ["campaign\t\tx", "playable", "end", "unlockable", "end", "nonplayable", "end",
               "start_date\t1080 summer", "end_date\t1530 winter", "timescale\t2.00", ""]
    head = StratFile(TextDoc.new(top))
    cs = CampaignSettings(head)
    cs.set_roster("playable", list(spec.factions))
    cs.set_roster("unlockable", [])
    cs.set_roster("nonplayable", ["slave"])
    out = list(head.doc.lines)
    for i, l in enumerate(out):
        if re.match(r"\s*campaign\b", l):
            out[i] = f"campaign\t\t{spec.campaign}"
            break
    else:
        out.insert(0, f"campaign\t\t{spec.campaign}")
    lines += out
    if lines and lines[-1].strip():
        lines.append("")
    for f in list(spec.factions) + ["slave"]:
        mine = [p for p in nm.provinces if p.faction == f]
        fac = src.faction(f) if src else None
        if fac is not None:
            hdr = [l for l in src.doc.lines[fac.start:fac.header_end]]
        else:
            hdr = [f"faction\t{f}, balanced smith", "ai_label\t\tdefault", f"denari\t{10000 if f != 'slave' else 5000}"]
        lines += hdr
        for p in mine:
            lines += ["settlement", "{", "\tlevel town", f"\tregion {p.name}", "",
                      "\tyear_founded 0", "\tpopulation 1500", "\tplan_set default_set",
                      f"\tfaction_creator {f}", "}"]
        if f != "slave" and mine:
            name = faction_leader_name(md, f)
            if not name:
                name = "Leader"
                warnings.append(f"descr_names.txt gives {f} no names; its leader is called Leader.")
            bg = bodyguard(md, f)
            if not bg:
                warnings.append(f"The EDU gives {f} no general_unit; its leader starts without a bodyguard.")
            x, y = mine[0].seat
            ch = CharacterSpec(name, "named character", "male", "leader", 30, x, h - 1 - y,
                               units=[(bg, 1, 0, 0)] if bg else [])
            lines += ch.lines()
        lines.append("")
    lines += ["script", "campaign_script.txt", ""]
    return TextDoc.new(lines)


def _win_conditions(nm: NewMap) -> TextDoc:
    n = len(nm.provinces)
    lines = []
    for f in nm.spec.factions:
        mine = [p.name for p in nm.provinces if p.faction == f]
        lines += [f, f"hold_regions {' '.join(mine)}", f"take_regions {max(1, int(n * 0.6))}",
                  f"short_campaign hold_regions {' '.join(mine)}", f"take_regions {max(1, int(n * 0.3))}", ""]
    return TextDoc.new(lines)


def _mercenaries(nm: NewMap, src_path: Path) -> TextDoc:
    units: List[str] = []
    if src_path.is_file():
        inside = False
        for l in TextDoc.read(src_path).lines:
            t = l.split(";")[0].strip()
            if t.startswith("pool"):
                if inside and units:
                    break
                inside = True
                continue
            if inside and t.startswith("unit"):
                units.append(l)
    lines = [";  Mercenary pools for the new map", "", "pool New_Lands",
             "\tregions " + " ".join(p.name for p in nm.provinces)] + units + [""]
    return TextDoc.new(lines)


def plan(doc: MapDoc, nm: NewMap) -> Tuple[SavePlan, List[str], List[str]]:
    """The files for the new campaign, written into the mod without touching
    anything that is there (but the two name files, which gain keys)."""
    spec = nm.spec
    notes = list(nm.notes)
    warnings = list(nm.warnings)
    mod = doc.mod
    md = ModData(mod.data)
    template = spec.template or (mod.campaigns() or [""])[0]
    tdir = mod.campaign_dir(template)
    cdir = mod.campaign_dir(spec.campaign)
    p = SavePlan(mod.root, f"new campaign {spec.campaign}")

    def add(path: Path, data: bytes, why: str) -> None:
        if path.exists():
            raise StudioError(f"{mod.rel(path)} is already there.")
        p.changes.append(FileChange(mod.rel(path), "create", data, why))

    for code, pix in nm.layers.items():
        add(cdir / LAYER[code].file, tga.encode(pix, _layout(doc, code)), f"{LAYER[code].label}, new map")
    ws = doc.layers.get("water_surface")
    if ws is not None and ws.present and Path(mod.map_file(doc.map_dir, ws.spec.file)).is_file():
        add(cdir / ws.spec.file, Path(mod.map_file(doc.map_dir, ws.spec.file)).read_bytes(),
            "water surface, copied")
    add(cdir / "descr_terrain.txt", nm.terrain.text().encode(), "map size")
    tr = _template_region(doc)
    regions = RegionsFile(TextDoc.new([], newline=doc.regions_file.doc.newline))
    for pr in nm.provinces:
        regions.add(Region(pr.name, pr.town, pr.faction, tr.rebels, pr.rgb, [], tr.triumph,
                           tr.farming or 4, list(tr.religions) or [("catholic", 100)]))
    add(cdir / "descr_regions.txt", regions.doc.encode(), "the provinces")

    src = StratFile.read(tdir / "descr_strat.txt") if (tdir / "descr_strat.txt").is_file() else None
    add(cdir / "descr_strat.txt", _strat(doc, nm, src, md, warnings).encode(), "who holds what")
    add(cdir / "campaign_script.txt", TextDoc.new(SCRIPT).encode(), "an empty campaign script")
    add(cdir / "descr_events.txt", TextDoc.new([";  No events yet", ""]).encode(), "no events yet")
    add(cdir / "descr_mercenaries.txt", _mercenaries(nm, tdir / "descr_mercenaries.txt").encode(),
        "one pool over the whole map")
    add(cdir / "descr_win_conditions.txt", _win_conditions(nm).encode(), "victory terms")
    lookup = []
    for pr in nm.provinces:
        lookup += [pr.name, pr.town]
    add(cdir / LOOKUP_NAME, TextDoc.new(lookup + [""]).encode(), "name lookup")

    skipped = []
    if tdir.is_dir():
        for f in sorted(tdir.iterdir()):
            if f.is_dir():
                skipped.append(f.name + "/")
                continue
            if f.name in REWRITTEN or f.name in NOT_COPIED:
                continue
            add(cdir / f.name, f.read_bytes(), f"copied from {template}")
    if skipped:
        notes.append(f"Not copied from {template}: the folder(s) {', '.join(skipped)} (they usually hold "
                     f"scripts that name its provinces).")

    names = NamesFile.read(mod.data / NAMES_REL) if (mod.data / NAMES_REL).is_file() else None
    if names is None:
        names = NamesFile(TextDoc.new(["¬ Written by M2EX Studio"], utf16=True))
    names.doc.path = mod.data / NAMES_REL
    for pr in nm.provinces:
        names.set(pr.name, pr.shown)
        names.set(pr.town, pr.shown)
    _write(p, mod, names.doc, "province and settlement names")

    dpath = mod.data / DESCRIPTIONS_REL
    if dpath.is_file():
        desc = NamesFile.read(dpath)
        desc.doc.path = dpath
        src_head, new_head = template.upper() + "_", spec.campaign.upper() + "_"
        for key, value in list(desc.entries().items()):
            if key.startswith(src_head) and desc.get(new_head + key[len(src_head):]) is None:
                desc.set(new_head + key[len(src_head):], value)
        if spec.title:
            desc.set(new_head + "TITLE", spec.title)
        if spec.blurb:
            desc.set(new_head + "DESCR", spec.blurb)
        _write(p, mod, desc.doc, "the menu's title and blurb")
    else:
        warnings.append(f"{DESCRIPTIONS_REL} isn't there (the mod may ship only the compiled .bin), so the "
                        f"menu shows the key {spec.campaign.upper()}_TITLE until it is written.")
    if spec.land == "real" and spec.box is not None:
        import json
        from .realworld import BOX_FILE
        add(mod.root / BOX_FILE.parent / f"realworld-{spec.campaign}.json",
            json.dumps(dataclasses.asdict(spec.box), indent=1).encode(), "where the new map lies on Earth")
    notes.append(f"The map goes in {mod.rel(cdir)}, read by the game before the base map; the base map and "
                 f"the other campaigns are not touched.")
    return p, notes, warnings


def _write(p: SavePlan, mod, doc: TextDoc, why: str) -> None:
    data = doc.encode()
    old = doc.path.read_bytes() if doc.path.is_file() else None
    if data != old:
        p.changes.append(FileChange(mod.rel(doc.path), "write" if old is not None else "create", data, why))
