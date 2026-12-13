"""Layers made from other layers, or from a picture.

Each generator is split in two. ``compute`` works out the new pixels
without touching the document, so it can run off the window's thread.
:func:`apply` writes them as one undo step. The map shows the result straight
away; Undo takes it back, Review and save keeps it.

Heights, ground types and climates are all corner-point layers of the same
size, and the generators work on every corner, not only tile centres.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from ..game import vocab
from . import connect
from .mapdoc import MapDoc, StudioError

#: (ground type, highest grey it covers), lowest first
GROUND_BANDS: Tuple[Tuple[str, int], ...] = (
    ("beach", 4), ("fertility_high", 30), ("fertility_medium", 70), ("fertility_low", 110),
    ("hills", 150), ("mountains_low", 200), ("mountains_high", 255))

#: ground types a "keep" option leaves alone when retyping land
KEEPABLE = ("forest_sparse", "forest_dense", "swamp", "impassable_land", "wilderness")

#: suggested climate for each ground type, by words that commonly appear in a
#: mod's climate names; the first declared climate containing a word wins
CLIMATE_HINTS: Dict[str, Tuple[str, ...]] = {
    "beach": ("mediterranean", "coast", "temperate"),
    "fertility_high": ("temperate_deciduous", "temperate", "mediterranean"),
    "fertility_medium": ("temperate", "mediterranean"),
    "fertility_low": ("steppe", "semi_arid", "temperate"),
    "wilderness": ("steppe", "tundra", "semi_arid"),
    "hills": ("highland", "temperate"),
    "mountains_low": ("alpine", "highland"),
    "mountains_high": ("alpine", "highland"),
    "forest_sparse": ("temperate_deciduous", "temperate"),
    "forest_dense": ("temperate_coniferous", "coniferous", "temperate"),
    "swamp": ("swamp", "temperate"),
    "impassable_land": ("alpine",),
}


@dataclass
class GenResult:
    label: str
    layers: Dict[str, np.ndarray] = field(default_factory=dict)     # code -> new (h, w, 3) pixels
    notes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def _px(doc: MapDoc, code: str) -> np.ndarray:
    if not doc.usable(code):
        raise StudioError(f"{doc.layers[code].spec.file} isn't usable: "
                          f"{doc.layers[code].problem or 'missing'}.")
    return doc.layers[code].pixels


def land_corners(heights: np.ndarray) -> np.ndarray:
    """True where a heights pixel is land: grey and not black."""
    r, g, b = heights[..., 0], heights[..., 1], heights[..., 2]
    return (r == g) & (g == b) & (r > 0)


def apply(doc: MapDoc, res: GenResult) -> int:
    """Write a generator's layers as one undo step. Returns pixels changed."""
    total = 0
    with doc.step(res.label):
        for code, new in res.layers.items():
            if new.shape != doc.layers[code].pixels.shape:
                raise StudioError(f"{code}: the generated layer is the wrong size.")
            total += doc.put_layer(code, new)
    return total


# ---------------------------------------------------------------------------
# ground types from heights

def ground_from_heights(doc: MapDoc, bands: Sequence[Tuple[str, int]] = GROUND_BANDS,
                        keep: Sequence[str] = (), sea_by_distance: bool = False,
                        shallow: int = 3, deep: int = 12) -> GenResult:
    """Type every land corner by its height band. Corners whose ground is
    one of ``keep`` are left. With ``sea_by_distance`` the sea is typed too:
    shallow within ``shallow`` tiles of land, deep to ``deep``, ocean beyond."""
    bands = sorted(((c, int(t)) for c, t in bands), key=lambda b: b[1])
    if not bands or bands[-1][1] < 255:
        raise StudioError("The last band has to reach 255, or some land has no type.")
    for c, _ in bands:
        if c not in vocab.GROUND:
            raise StudioError(f"{c} isn't a ground type.")
    h = _px(doc, "heights")
    g = _px(doc, "ground_types")
    if h.shape != g.shape:
        raise StudioError("map_heights.tga and map_ground_types.tga aren't the same size.")
    lut = np.zeros((256, 3), np.uint8)
    lo = 0
    for code, top in bands:
        lut[lo:top + 1] = vocab.GROUND[code].rgb
        lo = top + 1
    land = land_corners(h)
    out = g.copy()
    target = land.copy()
    if keep:
        gk = (g[..., 0].astype(np.int32) << 16) | (g[..., 1].astype(np.int32) << 8) | g[..., 2]
        target &= ~np.isin(gk, [vocab.GROUND[c].key for c in keep])
    out[target] = lut[h[..., 0][target]]
    res = GenResult("ground types from heights", {"ground_types": out})
    counts = np.bincount(h[..., 0][target], minlength=256)
    lo, parts = 0, []
    for code, top in bands:
        n = int(counts[lo:top + 1].sum())
        if n:
            parts.append(f"{vocab.GROUND[code].label.lower()} {n:,}")
        lo = top + 1
    res.notes.append(f"{int(target.sum()):,} land corners typed: " + ", ".join(parts) + ".")
    if keep:
        res.notes.append(f"{int((land & ~target).sum()):,} corners of "
                         f"{', '.join(vocab.GROUND[c].label.lower() for c in keep)} kept.")
    if sea_by_distance:
        dist = _distance_from(land, limit=2 * deep + 1)
        sea = ~land
        out[sea & (dist <= 2 * shallow)] = vocab.GROUND["sea_shallow"].rgb
        out[sea & (dist > 2 * shallow) & (dist <= 2 * deep)] = vocab.GROUND["sea_deep"].rgb
        out[sea & (dist > 2 * deep)] = vocab.GROUND["ocean"].rgb
        res.notes.append(f"Sea typed by distance from land: shallow to {shallow} tiles, "
                         f"deep to {deep}, ocean beyond.")
    else:
        res.notes.append("The sea is left as it is.")
    return res


def _distance_from(mask: np.ndarray, limit: int = 64) -> np.ndarray:
    """Chessboard distance (in pixels) from every pixel to the nearest True
    pixel of ``mask``, grown one ring at a time up to ``limit``; pixels
    further away get ``limit``."""
    dist = np.full(mask.shape, limit, dtype=np.int32)
    reached = mask.copy()
    dist[reached] = 0
    for d in range(1, limit):
        g = reached.copy()
        g[1:] |= reached[:-1]
        g[:-1] |= reached[1:]
        g2 = g.copy()
        g2[:, 1:] |= g[:, :-1]
        g2[:, :-1] |= g[:, 1:]
        new = g2 & ~reached
        if not new.any():
            break
        dist[new] = d
        reached = g2
    return dist


# ---------------------------------------------------------------------------
# climates from ground types

def suggest_climates(doc: MapDoc) -> Dict[str, str]:
    """Ground type -> a climate this mod declares, by name hints."""
    codes = [c.code for c in doc.climates if c.rgb]
    out: Dict[str, str] = {}
    for g, words in CLIMATE_HINTS.items():
        for w in words:
            hit = next((c for c in codes if w in c.lower()), None)
            if hit:
                out[g] = hit
                break
    return out


def climates_from_ground(doc: MapDoc, mapping: Dict[str, str], fill: str = "") -> GenResult:
    """Paint climates: every corner of a ground type gets the climate the
    mapping gives it ("" or missing: left as it is). With ``fill`` every
    corner gets that one climate, sea included."""
    have = {c.code: c for c in doc.climates if c.rgb}
    if not have:
        raise StudioError("This mod's descr_climates.txt declares no climate colours.")
    cl = _px(doc, "climates")
    if fill:
        if fill not in have:
            raise StudioError(f"This mod declares no climate called {fill}.")
        out = np.empty_like(cl)
        out[:] = have[fill].rgb
        return GenResult(f"every corner {fill}", {"climates": out},
                         [f"Every corner, sea included, set to {have[fill].label}."])
    g = _px(doc, "ground_types")
    if g.shape != cl.shape:
        raise StudioError("map_climates.tga and map_ground_types.tga aren't the same size.")
    gk = (g[..., 0].astype(np.int32) << 16) | (g[..., 1].astype(np.int32) << 8) | g[..., 2]
    out = cl.copy()
    parts = []
    for gcode, ccode in mapping.items():
        if not ccode or gcode not in vocab.GROUND:
            continue
        if ccode not in have:
            raise StudioError(f"This mod declares no climate called {ccode}.")
        m = gk == vocab.GROUND[gcode].key
        n = int(m.sum())
        if n:
            out[m] = have[ccode].rgb
            parts.append(f"{vocab.GROUND[gcode].label.lower()} -> {have[ccode].label} ({n:,})")
    if not parts:
        raise StudioError("Choose a climate for at least one ground type that is on the map.")
    return GenResult("climates from ground types", {"climates": out},
                     ["Corners set: " + "; ".join(parts) + "."])


# ---------------------------------------------------------------------------
# adjusting heights

def tone_lut(brightness: float = 0, contrast: float = 0, gamma: float = 1.0,
             low: int = 1, high: int = 255) -> np.ndarray:
    """A 256-entry table for land greys: brightness and contrast (-100..100),
    gamma (0.1..3), then stretched into ``low``..``high``; never below 1."""
    v = np.arange(256, dtype=np.float64)
    v = v + brightness * 2.55
    c = contrast * 2.55
    f = (259.0 * (c + 255.0)) / (255.0 * (259.0 - c))
    v = f * (v - 128.0) + 128.0
    v = np.clip(v, 0, 255)
    v = 255.0 * (v / 255.0) ** (1.0 / max(0.1, gamma))
    v = low + (high - low) * v / 255.0
    return np.clip(np.rint(v), 1, 255).astype(np.uint8)


def adjust_heights(doc: MapDoc, brightness: float = 0, contrast: float = 0, gamma: float = 1.0,
                   equalize: bool = False, low: int = 1, high: int = 255) -> GenResult:
    """Change land heights only (water is never touched, so the coastline
    stays where it is). Equalize spreads the land's greys evenly first."""
    if not equalize and brightness == 0 and contrast == 0 and gamma == 1.0 and (low, high) == (1, 255):
        raise StudioError("Nothing to do: every setting is at its neutral value.")
    h = _px(doc, "heights")
    land = land_corners(h)
    grey = h[..., 0]
    lut = np.arange(256, dtype=np.int32)
    if equalize and land.any():
        hist = np.bincount(grey[land], minlength=256)
        cdf = np.cumsum(hist)
        first = cdf[np.nonzero(cdf)[0][0]]
        span = max(1, cdf[-1] - first)
        lut = np.where(hist > 0, np.rint(1 + (cdf - first) * 254.0 / span), lut).astype(np.int32)
        lut = np.clip(lut, 1, 255)
    tone = tone_lut(brightness, contrast, gamma, low, high)
    lut = tone[np.clip(lut, 0, 255)]
    out = h.copy()
    new = lut[grey[land]]
    out[land] = np.repeat(new[:, None], 3, axis=1)
    bits = [x for x in ("equalized" if equalize else "",
                        f"brightness {brightness:+g}" if brightness else "",
                        f"contrast {contrast:+g}" if contrast else "",
                        f"gamma {gamma:g}" if gamma != 1 else "",
                        f"range {low}-{high}" if (low, high) != (1, 255) else "") if x]
    moved = int((new != grey[land]).sum())
    return GenResult("adjust heights (" + ", ".join(bits) + ")", {"heights": out},
                     [f"{moved:,} land corners change height; the sea doesn't move."])


# ---------------------------------------------------------------------------
# heights from a picture

def read_picture(path: Path, width: int, height: int) -> np.ndarray:
    """A picture stretched to (height, width), RGB uint8."""
    try:
        with Image.open(path) as im:
            im = im.convert("RGB").resize((width, height), Image.Resampling.BILINEAR)
            return np.asarray(im, dtype=np.uint8).copy()
    except OSError as exc:
        raise StudioError(f"{Path(path).name} can't be read as a picture: {exc}")


def picture_sea_colour(pic: np.ndarray) -> Tuple[int, int, int]:
    """The picture's commonest colour, coarsened to 8 levels a channel so
    noise doesn't split it; usually the sea."""
    q = (pic // 32).astype(np.int32)
    keys = (q[..., 0] << 6) | (q[..., 1] << 3) | q[..., 2]
    vals, counts = np.unique(keys, return_counts=True)
    k = int(vals[np.argmax(counts)])
    sel = keys == k
    return tuple(int(v) for v in pic[sel].mean(axis=0).round())


def heights_from_picture(doc: MapDoc, path: Path, keep_coast: bool = True,
                         low: int = 1, high: int = 255, invert: bool = False,
                         sea_rgb: Optional[Tuple[int, int, int]] = None,
                         tolerance: int = 40, land_method: str = "colour", threshold: int = 128,
                         mask_path: Optional[Path] = None, invert_land: bool = False, cleanup: int = 0,
                         min_island: int = 0) -> GenResult:
    """Land heights from a picture's brightness, stretched over the map.

    keep_coast: only corners that are land now change; regions and ground
    types are untouched.

    Otherwise the picture decides land and sea: pixels within ``tolerance``
    of ``sea_rgb`` (the picture's commonest colour if not given) are sea,
    or another of ``land_mask``'s ways of telling them apart.
    Heights and ground types are written - new land becomes medium
    fertility, new sea becomes shallow sea - and the regions layer is left
    for you to repaint (the notes count what needs it). A settlement or
    port that would end up in the sea refuses the whole result."""
    h = _px(doc, "heights")
    vh, vw = h.shape[:2]
    pic = read_picture(path, vw, vh)
    lum = (0.299 * pic[..., 0] + 0.587 * pic[..., 1] + 0.114 * pic[..., 2])
    land_now = land_corners(h)
    if keep_coast:
        land = land_now
    else:
        mask = read_picture(Path(mask_path), vw, vh) if land_method == "mask" and mask_path else None
        # cleanup and islands are counted on the map's tiles, so scale them to the corners grid
        land = land_mask(pic, land_method, sea_rgb, tolerance, threshold, mask, invert_land, cleanup,
                         min_island * 4)
    vals = lum[land]
    if not len(vals):
        raise StudioError("No land to give heights to.")
    lo_v, hi_v = float(vals.min()), float(vals.max())
    t = (lum - lo_v) / max(1e-9, hi_v - lo_v)
    if invert:
        t = 1.0 - t
    grey = np.clip(np.rint(low + t * (high - low)), 1, 255).astype(np.uint8)
    out = h.copy()
    out[land] = np.repeat(grey[land][:, None], 3, axis=1)
    res = GenResult(f"heights from {Path(path).name}", {"heights": out})
    if keep_coast:
        res.notes.append(f"{int(land.sum()):,} land corners given heights; the coastline is kept.")
        return res
    sea_new = ~land
    water_h = doc.water_colours().get("heights", (0, 0, 200))
    out[sea_new & land_now] = water_h
    # tile centres decide where markers stand
    centre = land[1::2, 1::2][:doc.height, :doc.width]
    drowned = [m for m in doc.markers() if not centre[m.y, m.x]]
    if drowned:
        names = ", ".join(f"{doc.label(m.region) if m.region else '?'}'s {m.kind} at {m.x},{m.y}"
                          for m in drowned[:6])
        raise StudioError(f"The picture puts {len(drowned)} settlement or port pixel(s) in the sea "
                          f"({names}{'...' if len(drowned) > 6 else ''}). Lower the tolerance, "
                          f"pick the sea colour by hand, or keep the coastline.")
    g = _px(doc, "ground_types").copy()
    gk = (g[..., 0].astype(np.int32) << 16) | (g[..., 1].astype(np.int32) << 8) | g[..., 2]
    wet_g = np.isin(gk, [vocab.GROUND[c].key for c in vocab.WATER_GROUND])
    g[land & wet_g] = vocab.GROUND["fertility_medium"].rgb
    g[sea_new & ~wet_g] = vocab.GROUND["sea_shallow"].rgb
    res.layers["ground_types"] = g
    raised = int((land & ~land_now).sum())
    sunk = int((sea_new & land_now).sum())
    how = {"colour": "sea colour %d %d %d, tolerance %d" % (tuple(sea_rgb or picture_sea_colour(pic)) + (tolerance,)),
           "auto": "automatic separation", "border": f"the edge colour, tolerance {tolerance}",
           "brightness": f"brightness from {threshold}", "mask": f"the land mask, from {threshold}"}[land_method]
    res.notes.append(f"Land and sea from the picture ({how}): "
                     f"{raised:,} corners become land, {sunk:,} become sea.")
    owned = np.isin(doc.keys, list(doc.region_of_key))
    under = int((owned & ~centre).sum())
    bare = int((~owned & centre & ~np.isin(doc.keys, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))).sum())
    if under:
        res.warnings.append(f"{under:,} province tiles are now under water; repaint them as sea.")
    if bare:
        res.warnings.append(f"{bare:,} land tiles belong to no province; paint them into one.")
    return res


# ---------------------------------------------------------------------------
# land and sea from a picture (the MapBuilder's land detection)

LAND_METHODS = ("colour", "auto", "border", "brightness", "mask")


def _otsu(values: np.ndarray) -> float:
    hist = np.bincount(np.clip(values, 0, 255).astype(np.int64).ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if not total:
        return 128.0
    w = np.cumsum(hist)
    mu = np.cumsum(hist * np.arange(256))
    mt = mu[-1]
    w1 = total - w
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w - mu * total) ** 2 / (w * w1)
    between[~np.isfinite(between)] = 0
    return float(np.argmax(between))


def _majority(land: np.ndarray) -> np.ndarray:
    """Each cell as most of the 3 x 3 cells round it are (the edge repeated
    outwards)."""
    p = np.pad(land.astype(np.uint8), 1, mode="edge")
    rows = p[:-2] + p[1:-1] + p[2:]
    return rows[:, :-2] + rows[:, 1:-1] + rows[:, 2:] >= 5


def land_mask(pic: np.ndarray, method: str = "colour", sea_rgb=None, tolerance: int = 40, threshold: int = 128,
              mask: Optional[np.ndarray] = None, invert: bool = False, cleanup: int = 0,
              min_island: int = 0) -> np.ndarray:
    """True where the picture is land.

    colour: within ``tolerance`` of the sea colour (the commonest) is sea;
    auto: distance from the commonest colour family, cut where the two sides
    separate best (Otsu), without assuming the picture's edge is sea;
    border: the colour round the picture's edge is sea, more than
    ``tolerance`` from it is land; brightness: at or above ``threshold`` is
    land; mask: a black-and-white picture, at or above ``threshold`` is land.
    Then ``invert`` swaps them, ``cleanup`` majority passes smooth the
    coast, and land pieces under ``min_island`` pixels go."""
    p = pic.astype(np.int32)
    lum = 0.299 * p[..., 0] + 0.587 * p[..., 1] + 0.114 * p[..., 2]
    if method == "colour":
        sea = np.array(sea_rgb if sea_rgb is not None else picture_sea_colour(pic), np.int32)
        land = np.abs(p - sea).max(axis=2) > tolerance
    elif method == "auto":
        sea = np.array(picture_sea_colour(pic), np.int32)
        d = np.sqrt(((p - sea) ** 2).sum(axis=2))
        d = d * (255.0 / max(1.0, float(d.max())))
        land = d > _otsu(d.astype(np.int64))
    elif method == "border":
        edge = np.concatenate([p[0], p[-1], p[:, 0], p[:, -1]])
        sea = edge.mean(axis=0)
        land = np.sqrt(((p - sea) ** 2).sum(axis=2)) > tolerance
    elif method == "brightness":
        land = lum >= threshold
    elif method == "mask":
        if mask is None:
            raise StudioError("Choose the land mask picture (white land, black sea).")
        m = mask.astype(np.int32)
        land = (0.299 * m[..., 0] + 0.587 * m[..., 1] + 0.114 * m[..., 2]) >= threshold
    else:
        raise StudioError(f"No land detection called {method}.")
    if invert:
        land = ~land
    for _ in range(max(0, cleanup)):
        land = _majority(land)
    if min_island > 0 and land.any():
        lab, _ = connect.label(land, corners=True)
        sizes = np.bincount(lab.ravel())
        small = sizes < min_island
        small[0] = False
        land[small[lab]] = False
    return land


def scale_land_heights(doc: MapDoc, percent: float) -> GenResult:
    """Every land height times ``percent``/100 (relief kept, sea untouched);
    land never goes below 1, so the coastline stays."""
    if percent <= 0:
        raise StudioError("The scale has to be above 0%.")
    if percent == 100:
        raise StudioError("Nothing to do at 100%.")
    h = _px(doc, "heights")
    land = land_corners(h)
    g = h[..., 0].astype(np.float64)
    new = np.clip(np.rint(g * percent / 100.0), 1, 255).astype(np.uint8)
    out = h.copy()
    out[land] = np.repeat(new[land][:, None], 3, axis=1)
    res = GenResult(f"land heights to {percent:g}%", {"heights": out})
    top = int(new[land].max()) if land.any() else 0
    res.notes.append(f"{int(land.sum()):,} land corners scaled to {percent:g}%; the highest is now {top}.")
    if percent > 100 and land.any() and (g[land] * percent / 100 > 255).any():
        res.warnings.append("Some heights hit the top (255) and flattened there.")
    return res


# ---------------------------------------------------------------------------
# rivers from the heights (the MapBuilder's generated rivers)

def rivers_from_heights(doc: MapDoc, min_drain: int = 0, min_length: int = 6, replace: bool = False,
                        max_rivers: int = 0) -> GenResult:
    """Rivers on the features layer where water would gather running
    downhill to the sea.

    Each land tile drains to its lowest neighbour (side neighbours only;
    hollows are filled so every tile reaches the coast). Tiles that drain at
    least ``min_drain`` tiles (default: about one in 1000 of the land, at
    least 12) become river, built out from each mouth so every river is a
    one-pixel-wide tree of side-by-side tiles with no loops, no tile with
    river on four sides and no river touching another; each branch's top
    is a source. Rivers keep off settlements and ports and the tiles round
    them, and off tiles with a feature. Rivers shorter than ``min_length``
    tiles are dropped. ``replace`` takes the old rivers away first;
    otherwise new rivers keep clear of them."""
    import heapq
    if not doc.usable("heights") or not doc.usable("features"):
        raise StudioError("Rivers need usable heights and features layers.")
    W, H = doc.width, doc.height
    hv = doc.tiles("heights")[..., 0].astype(np.float64)
    land = ~doc.water
    nland = int(land.sum())
    if not nland:
        raise StudioError("There's no land.")
    if min_drain <= 0:
        min_drain = max(12, nland // 1000)
    fk = doc.tile_keys("features")
    river_keys = [vocab.FEATURE[c].key for c in vocab.RIVER_PARTS]
    none_key = vocab.FEATURE["none"].key
    old_river = np.isin(fk, river_keys)
    blocked = np.zeros((H, W), dtype=bool)
    blocked |= (fk != none_key) & ~(old_river if replace else np.zeros_like(old_river))
    if not replace:
        b = old_river.copy()
        b[1:] |= old_river[:-1]
        b[:-1] |= old_river[1:]
        b[:, 1:] |= old_river[:, :-1]
        b[:, :-1] |= old_river[:, 1:]
        blocked |= b
    for m in doc.markers():
        blocked[max(0, m.y - 1):m.y + 2, max(0, m.x - 1):m.x + 2] = True
    # priority flood from the coast
    recv = np.full(H * W, -2, dtype=np.int64)          # -2 unseen, -1 drains into the sea
    order: List[int] = []
    heap: List[Tuple[float, int]] = []
    sea = doc.water
    coast = land & (np.pad(sea, 1, constant_values=False)[:-2, 1:-1] | np.pad(sea, 1, constant_values=False)[2:, 1:-1]
                    | np.pad(sea, 1, constant_values=False)[1:-1, :-2] | np.pad(sea, 1, constant_values=False)[1:-1, 2:])
    for y, x in zip(*np.nonzero(coast)):
        i = int(y) * W + int(x)
        recv[i] = -1
        heapq.heappush(heap, (hv[y, x], i))
    flat_h = hv.ravel()
    landf = land.ravel()
    filled = flat_h.copy()
    while heap:
        hh, i = heapq.heappop(heap)
        order.append(i)
        y, x = divmod(i, W)
        for nx, ny in ((x, y - 1), (x - 1, y), (x + 1, y), (x, y + 1)):
            if 0 <= nx < W and 0 <= ny < H:
                j = ny * W + nx
                if landf[j] and recv[j] == -2:
                    recv[j] = i
                    filled[j] = max(flat_h[j], hh + 1e-3)
                    heapq.heappush(heap, (filled[j], j))
    acc = np.ones(H * W, dtype=np.int64)
    for i in reversed(order):
        r = recv[i]
        if r >= 0:
            acc[r] += acc[i]
    children: Dict[int, List[int]] = {}
    for i in order:
        r = recv[i]
        if r >= 0 and acc[i] >= min_drain:
            children.setdefault(int(r), []).append(i)
    blk = blocked.ravel()
    river = np.zeros(H * W, dtype=bool)

    def neighbours(i):
        y, x = divmod(i, W)
        for nx, ny in ((x, y - 1), (x - 1, y), (x + 1, y), (x, y + 1)):
            if 0 <= nx < W and 0 <= ny < H:
                yield ny * W + nx

    mouths = [i for i in order if recv[i] == -1 and acc[i] >= min_drain]
    mouths.sort(key=lambda i: -acc[i])
    rivers: List[List[int]] = []
    for m in mouths:
        if max_rivers and len(rivers) >= max_rivers:
            break
        if blk[m] or river[m] or any(river[j] for j in neighbours(m)):
            continue
        tree = [m]
        river[m] = True
        k = 0
        while k < len(tree):
            t = tree[k]
            k += 1
            kids = sorted(children.get(t, []), key=lambda c: -acc[c])[:2]
            for c in kids:
                if blk[c] or river[c] or any(river[j] for j in neighbours(c) if j != t):
                    continue
                river[c] = True
                tree.append(c)
        if len(tree) < min_length:
            for t in tree:
                river[t] = False
            continue
        rivers.append(tree)
    feats = doc.layers["features"].pixels.copy()
    if replace:
        ys, xs = np.nonzero(old_river)
        feats[ys, xs] = vocab.FEATURE["none"].rgb
    n_src = 0
    for tree in rivers:
        tset = set(tree)
        for t in tree:
            y, x = divmod(t, W)
            up = [j for j in neighbours(t) if j in tset and recv[j] == t]
            if up:
                feats[y, x] = vocab.FEATURE["river"].rgb
            else:
                feats[y, x] = vocab.FEATURE["river_source"].rgb
                n_src += 1
    res = GenResult(f"{len(rivers)} river(s) from the heights", {"features": feats})
    res.notes.append(f"{len(rivers)} river(s), {sum(len(t) for t in rivers):,} tiles, {n_src} source(s); "
                     f"a tile is river where at least {min_drain} tiles drain through it.")
    if not rivers:
        res.warnings.append("No river came out: lower the drainage needed or the shortest river.")
    return res


# ---------------------------------------------------------------------------
# climates by latitude (the MapBuilder's latitude climates)

#: bands up to a latitude (degrees from the equator), each with the climate
#: names to try in order; the first the mod declares is used
LATITUDE_BANDS: Tuple[Tuple[float, Tuple[str, ...]], ...] = (
    (15, ("tropical", "sunny")),
    (28, ("sandy_desert", "rocky_desert", "semi_arid")),
    (36, ("semi_arid", "rocky_desert", "mediterranean")),
    (45, ("mediterranean", "temperate_deciduous_forest")),
    (56, ("temperate_deciduous_forest", "temperate_grassland_fertile", "temperate_forest_open")),
    (66, ("temperate_coniferous_forest", "temperate_forest_deep", "steppe")),
    (90, ("steppe", "alpine", "highland")),
)


def suggest_latitude_bands(doc: MapDoc) -> List[Tuple[float, str]]:
    have = {c.code for c in doc.climates if c.rgb}
    out = []
    for top, names in LATITUDE_BANDS:
        pick = next((n for n in names if n in have), "")
        if pick:
            out.append((float(top), pick))
    return out


def climates_by_latitude(doc: MapDoc, bands: Sequence[Tuple[float, str]], lat_min: Optional[float] = None,
                         lat_max: Optional[float] = None, mountains: str = "") -> GenResult:
    """Land corners get the climate of their latitude band: the bottom row of
    the map is ``lat_min``, the top ``lat_max`` (descr_terrain.txt's lattitude
    by default), a band reaching up to its latitude (north or south of the
    equator alike). Mountain ground can get its own climate (``mountains``).
    Sea corners are left as they are."""
    have = {c.code: c for c in doc.climates if c.rgb}
    if not have:
        raise StudioError("This mod's descr_climates.txt declares no climate colours.")
    bands = sorted((float(t), c) for t, c in bands if c)
    if not bands:
        raise StudioError("Give at least one latitude band a climate.")
    for _, c in bands:
        if c not in have:
            raise StudioError(f"This mod declares no climate called {c}.")
    lo = doc.terrain.latitude_min if lat_min is None else lat_min
    hi = doc.terrain.latitude_max if lat_max is None else lat_max
    if lo == hi:
        raise StudioError("The map's latitudes aren't set: give the bottom and top latitude "
                          "(descr_terrain.txt's lattitude block).")
    cl = _px(doc, "climates")
    h = _px(doc, "heights")
    if h.shape != cl.shape:
        raise StudioError("map_climates.tga and map_heights.tga aren't the same size.")
    rows = cl.shape[0]
    lat = hi + (lo - hi) * (np.arange(rows) / max(1, rows - 1))       # top row hi, bottom row lo
    absl = np.abs(lat)
    tops = np.array([t for t, _ in bands])
    band_of_row = np.minimum(np.searchsorted(tops, absl, side="left"), len(bands) - 1)
    land = land_corners(h)
    out = cl.copy()
    counts: Dict[str, int] = {}
    for b, (_, c) in enumerate(bands):
        rows_b = band_of_row == b
        m = land & rows_b[:, None]
        n = int(m.sum())
        if n:
            out[m] = have[c].rgb
            counts[c] = counts.get(c, 0) + n
    if mountains:
        if mountains not in have:
            raise StudioError(f"This mod declares no climate called {mountains}.")
        g = _px(doc, "ground_types")
        gk = (g[..., 0].astype(np.int32) << 16) | (g[..., 1].astype(np.int32) << 8) | g[..., 2]
        mt = np.isin(gk, [vocab.GROUND[c].key for c in ("mountains_high", "mountains_low") if c in vocab.GROUND])
        m = land & mt
        if m.any():
            out[m] = have[mountains].rgb
            counts[mountains + " (mountains)"] = int(m.sum())
    res = GenResult("climates by latitude", {"climates": out})
    res.notes.append(f"Latitudes {hi:g} (top) to {lo:g} (bottom). Land corners set: " +
                     "; ".join(f"{have[c.split(' ')[0]].label}{' ' + c.split(' ', 1)[1] if ' ' in c else ''} "
                               f"({n:,})" for c, n in counts.items()) + ".")
    return res
