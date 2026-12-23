"""The real world under the map: a latitude/longitude box, real ground
heights, and Koppen-Geiger climates.

**The box and the projection.** The map is laid on a Web Mercator box:
longitude runs evenly across tile centres (first column at ``west``, last at
``east``) and Mercator northing runs evenly down the rows (first row at
``north``, last at ``south``). This is the projection the slippy-map tiles
use, and the one earlier tools used, so a box from them lines up the same.
A corner point of a corner layer at pixel (px, py) sits at tile position
((px - 1) / 2, (py - 1) / 2).

**Heights** come from Terrarium elevation tiles (``R*256 + G + B/256 -
32768`` metres; the AWS Open Data set), fetched over the internet on the
computer running the editor and kept in a cache folder. A land pixel's grey
is ``255 * metres / max_land_height`` (descr_terrain.txt), true to scale; or
stretched so the highest ground in the box is white.

**Climates** come from a Koppen-Geiger GeoTIFF (Beck et al., the 0.1 or 0.5
degree file), read from disk - no network.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import io
import json
import math
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from ..game import vocab
from .generate import GenResult, land_corners
from .mapdoc import MapDoc, StudioError

MAX_LAT = 85.05112878
BOX_FILE = Path(".twex/realworld.json")
MYLAE_BOX = "bbox_coords.txt"
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
TILE_BUDGET = 400
MAX_ZOOM = 15

Fetch = Callable[[str], bytes]


@dataclass
class Box:
    north: float
    south: float
    west: float
    east: float
    #: degrees, positive clockwise on screen; the map turns about the box's
    #: centre, in longitude / Mercator-degree space so lines stay straight
    rotation: float = 0.0

    def problems(self) -> List[str]:
        out = []
        for name in ("north", "south"):
            v = getattr(self, name)
            if not -MAX_LAT <= v <= MAX_LAT:
                out.append(f"{name} {v} is beyond the {MAX_LAT:.2f} degrees Mercator maps reach")
        for name in ("west", "east"):
            v = getattr(self, name)
            if not -180 <= v <= 180:
                out.append(f"{name} {v} is not between -180 and 180")
        if self.north <= self.south:
            out.append("north has to be above south")
        if self.east <= self.west:
            out.append("east has to be right of west (a box across the date line isn't supported)")
        if not -180 <= self.rotation <= 180:
            out.append("the rotation has to be between -180 and 180 degrees")
        return out

    def check(self) -> "Box":
        bad = self.problems()
        if bad:
            raise StudioError("That box won't do: " + "; ".join(bad) + ".")
        return self


def merc(lat):
    lat = np.clip(lat, -MAX_LAT, MAX_LAT)
    return np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


def inv_merc(m):
    return np.degrees(2 * np.arctan(np.exp(m)) - np.pi / 2)


class Projection:
    def __init__(self, box: Box, width: int, height: int):
        self.box, self.w, self.h = box, width, height
        self.mn, self.ms = float(merc(box.north)), float(merc(box.south))
        # the turn, in (longitude, Mercator degrees) about the box centre
        self.lon_c = (box.west + box.east) / 2.0
        self.m_c = np.degrees((self.mn + self.ms) / 2.0)
        a = np.radians(box.rotation or 0.0)
        self.cos, self.sin = float(np.cos(a)), float(np.sin(a))

    def _turn(self, lon, mdeg, sign: float):
        if not self.box.rotation:
            return lon, mdeg
        dx, dy = lon - self.lon_c, mdeg - self.m_c
        s = sign * self.sin
        # clockwise on screen: north-up, so a positive angle turns east toward south
        return (self.lon_c + dx * self.cos + dy * s, self.m_c - dx * s + dy * self.cos)

    def to_geo(self, fx, fy):
        """(lat, lon) arrays for tile positions (tile centres at integers)."""
        b = self.box
        lon = b.west + np.asarray(fx, dtype=np.float64) / max(1, self.w - 1) * (b.east - b.west)
        m = self.mn - np.asarray(fy, dtype=np.float64) / max(1, self.h - 1) * (self.mn - self.ms)
        lon, mdeg = self._turn(lon, np.degrees(m), +1.0)
        return inv_merc(np.radians(mdeg)), lon

    def to_tile(self, lat, lon):
        b = self.box
        lon = np.asarray(lon, dtype=np.float64)
        mdeg = np.degrees(merc(np.asarray(lat, dtype=np.float64)))
        lon, mdeg = self._turn(lon, mdeg, -1.0)
        fx = (lon - b.west) / (b.east - b.west) * (self.w - 1)
        fy = (self.mn - np.radians(mdeg)) / (self.mn - self.ms) * (self.h - 1)
        return fx, fy

    def geo_bounds(self) -> Tuple[float, float, float, float]:
        """(south, west, north, east) covering the whole (turned) map."""
        fx = np.array([0, self.w - 1, 0, self.w - 1, (self.w - 1) / 2], dtype=np.float64)
        fy = np.array([0, 0, self.h - 1, self.h - 1, 0], dtype=np.float64)
        lat, lon = self.to_geo(fx, fy)
        return float(lat.min()), float(lon.min()), float(lat.max()), float(lon.max())

    def km_per_tile(self) -> Tuple[float, float]:
        """Size of a tile at the box's middle latitude, east-west and north-south."""
        mid = (self.box.north + self.box.south) / 2
        ew = (self.box.east - self.box.west) / max(1, self.w - 1) * 111.32 * math.cos(math.radians(mid))
        lat_n, _ = self.to_geo(0, (self.h - 1) / 2 - 0.5)
        lat_s, _ = self.to_geo(0, (self.h - 1) / 2 + 0.5)
        ns = abs(float(lat_n) - float(lat_s)) * 110.57
        return ew, ns


def corner_positions(rows: int, cols: int) -> Tuple[np.ndarray, np.ndarray]:
    """Tile positions of every pixel of a corner layer, (rows, cols) each."""
    py, px = np.mgrid[0:rows, 0:cols]
    return (px - 1) / 2.0, (py - 1) / 2.0


# ---------------------------------------------------------------------------
# the box on disk

def load_box(doc: MapDoc) -> Tuple[Optional[Box], str]:
    """(box, where from): the mod's own record, else Mylae's bbox_coords.txt
    in the map folder."""
    p = box_file(doc)
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            return Box(*(float(d[k]) for k in ("north", "south", "west", "east")),
                       float(d.get("rotation") or 0.0)), "saved"
        except (ValueError, KeyError, TypeError):
            pass
    p = doc.map_dir / MYLAE_BOX
    if p.is_file():
        vals: Dict[str, float] = {}
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                try:
                    vals[k.strip().lower()] = float(v.strip())
                except ValueError:
                    pass
        try:
            return Box(*(vals[k] for k in ("north", "south", "west", "east")),
                       vals.get("rotation", 0.0)), MYLAE_BOX
        except KeyError:
            pass
    return None, ""


def box_file(doc: MapDoc) -> Path:
    """The base map's box is BOX_FILE; a campaign's own map keeps its own."""
    if getattr(doc, "own_map", False):
        return doc.mod.root / BOX_FILE.parent / f"realworld-{doc.campaign.replace('/', '-')}.json"
    return doc.mod.root / BOX_FILE


def save_box(doc: MapDoc, box: Box) -> None:
    box.check()
    p = box_file(doc)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(asdict(box), indent=1), encoding="utf-8")


# ---------------------------------------------------------------------------
# elevation tiles

def http_fetch(cache: Optional[Path] = None, timeout: float = 30) -> Fetch:
    """A fetcher that reads from ``cache`` first and keeps what it downloads."""
    def get(url: str) -> bytes:
        if cache is not None:
            key = url.split("://", 1)[-1].replace("/", "_").replace(":", "_")
            hit = cache / key
            if hit.is_file():
                return hit.read_bytes()
        req = urllib.request.Request(url, headers={"User-Agent": "M2EX-Studio (map editor)"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
        except Exception as exc:                  # network failures, said plainly
            raise StudioError(f"Couldn't download {url}: {exc}. Check the internet connection "
                              f"(and any proxy) and try again; tiles already downloaded are kept.")
        if cache is not None:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / key).write_bytes(data)
        return data
    return get


def decode_terrarium(png: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(png)) as im:
        a = np.asarray(im.convert("RGB"), dtype=np.float32)
    return a[..., 0] * 256.0 + a[..., 1] + a[..., 2] / 256.0 - 32768.0


def choose_zoom(proj: Projection, cols: int, rows: int) -> int:
    """The zoom where one tile pixel is about one map point, within the
    tile budget."""
    span_x = (proj.box.east - proj.box.west) / 360.0          # fraction of the world
    best = 0
    for z in range(0, MAX_ZOOM + 1):
        world = 256 * 2 ** z
        px_wide = span_x * world
        span_y = (proj.mn - proj.ms) / (2 * math.pi)
        tiles = (px_wide / 256 + 2) * (span_y * world / 256 + 2)
        if tiles > TILE_BUDGET:
            break
        best = z
        if px_wide >= cols:
            break
    return best


def elevation(proj: Projection, fx: np.ndarray, fy: np.ndarray, fetch: Fetch,
              url: str = TERRARIUM, progress: Optional[Callable[[int, int], None]] = None) -> np.ndarray:
    """Metres above sea level at tile positions (fx, fy), bilinear from
    Terrarium tiles."""
    rows, cols = fx.shape
    z = choose_zoom(proj, cols, rows)
    world = 256 * 2 ** z
    lat, lon = proj.to_geo(fx, fy)
    gx = (lon + 180.0) / 360.0 * world - 0.5
    gy = (math.pi - merc(lat)) / (2 * math.pi) * world - 0.5
    gx = np.clip(gx, 0, world - 1.001)
    gy = np.clip(gy, 0, world - 1.001)
    tx0, tx1 = int(gx.min()) // 256, int(gx.max() + 1) // 256
    ty0, ty1 = int(gy.min()) // 256, int(gy.max() + 1) // 256
    n_tiles = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.float32)
    done = 0
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            data = fetch(url.format(z=z, x=tx % (2 ** z), y=ty))
            m = decode_terrarium(data)
            if m.shape != (256, 256):
                raise StudioError(f"An elevation tile came back {m.shape[1]} x {m.shape[0]}, not 256 x 256.")
            mosaic[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = m
            done += 1
            if progress:
                progress(done, n_tiles)
    lx, ly = gx - tx0 * 256, gy - ty0 * 256
    x0, y0 = np.floor(lx).astype(np.int64), np.floor(ly).astype(np.int64)
    x1 = np.minimum(x0 + 1, mosaic.shape[1] - 1)
    y1 = np.minimum(y0 + 1, mosaic.shape[0] - 1)
    ax, ay = lx - x0, ly - y0
    top = mosaic[y0, x0] * (1 - ax) + mosaic[y0, x1] * ax
    bot = mosaic[y1, x0] * (1 - ax) + mosaic[y1, x1] * ax
    return top * (1 - ay) + bot * ay


def heights_from_real(doc: MapDoc, box: Box, fetch: Fetch, whole: bool = False,
                      stretch: bool = False, progress=None) -> GenResult:
    """Land heights from the real ground under the box. ``whole``: every
    corner, so the real coastline replaces the map's (sea depth into blue);
    otherwise only corners that are land now."""
    box.check()
    h = doc.layers["heights"].pixels
    rows, cols = h.shape[:2]
    proj = Projection(box, doc.width, doc.height)
    fx, fy = corner_positions(rows, cols)
    metres = elevation(proj, fx, fy, fetch, progress=progress)
    land_now = land_corners(h)
    land = (metres > 0) if whole else land_now
    top = float(metres[land].max()) if land.any() else 1.0
    res = GenResult("heights from the real world")
    if stretch:
        scale = 255.0 / max(top, 1.0)
        res.notes.append(f"Stretched so the highest ground, {top:,.0f} m, is white.")
    else:
        mx = max(1.0, float(doc.terrain.max_land_height or 1.0))
        scale = 255.0 / mx
        res.notes.append(f"True to scale against max_land_height {mx:,.0f} m (highest ground here "
                         f"{top:,.0f} m).")
        if top > mx:
            res.warnings.append(f"The highest ground, {top:,.0f} m, is above max_land_height "
                                f"({mx:,.0f} m), so it is cut off at white. Raise max_land_height "
                                f"in descr_terrain.txt or stretch instead.")
    out = h.copy()
    grey = np.clip(np.rint(np.maximum(metres, 0) * scale), 1, 255).astype(np.uint8)
    out[land] = np.repeat(grey[land][:, None], 3, axis=1)
    if whole:
        deep = min(-1.0, float(doc.terrain.min_sea_height or -1.0))
        blue = np.clip(np.rint(255.0 - 255.0 * np.minimum(metres, 0) / deep), 1, 255).astype(np.uint8)
        sea = ~land
        out[sea, 0] = 0
        out[sea, 1] = 0
        out[sea, 2] = blue[sea]
        moved = int((land != land_now).sum())
        res.warnings.append(f"The whole map was written, so {moved:,} corners change between land and "
                            f"sea. Regions and ground types don't follow; Check map will list where "
                            f"they disagree.")
        centre = land[1::2, 1::2][:doc.height, :doc.width]
        drowned = [m for m in doc.markers() if not centre[m.y, m.x]]
        if drowned:
            raise StudioError(f"The real coastline puts {len(drowned)} settlement or port pixel(s) "
                              f"in the sea; write the land only, or adjust the box.")
    else:
        res.notes.append(f"{int(land.sum()):,} land corners from the real ground; the coastline is kept.")
    res.layers["heights"] = out
    return res


# ---------------------------------------------------------------------------
# Koppen-Geiger climates

KOPPEN = (
    (1, "Af", "Tropical, rainforest"), (2, "Am", "Tropical, monsoon"), (3, "Aw", "Tropical, savannah"),
    (4, "BWh", "Arid, desert, hot"), (5, "BWk", "Arid, desert, cold"), (6, "BSh", "Arid, steppe, hot"),
    (7, "BSk", "Arid, steppe, cold"), (8, "Csa", "Temperate, dry summer, hot summer"),
    (9, "Csb", "Temperate, dry summer, warm summer"), (10, "Csc", "Temperate, dry summer, cold summer"),
    (11, "Cwa", "Temperate, dry winter, hot summer"), (12, "Cwb", "Temperate, dry winter, warm summer"),
    (13, "Cwc", "Temperate, dry winter, cold summer"), (14, "Cfa", "Temperate, no dry season, hot summer"),
    (15, "Cfb", "Temperate, no dry season, warm summer"), (16, "Cfc", "Temperate, no dry season, cold summer"),
    (17, "Dsa", "Cold, dry summer, hot summer"), (18, "Dsb", "Cold, dry summer, warm summer"),
    (19, "Dsc", "Cold, dry summer, cold summer"), (20, "Dsd", "Cold, dry summer, very cold winter"),
    (21, "Dwa", "Cold, dry winter, hot summer"), (22, "Dwb", "Cold, dry winter, warm summer"),
    (23, "Dwc", "Cold, dry winter, cold summer"), (24, "Dwd", "Cold, dry winter, very cold winter"),
    (25, "Dfa", "Cold, no dry season, hot summer"), (26, "Dfb", "Cold, no dry season, warm summer"),
    (27, "Dfc", "Cold, no dry season, cold summer"), (28, "Dfd", "Cold, no dry season, very cold winter"),
    (29, "ET", "Polar, tundra"), (30, "EF", "Polar, frost"),
)

#: words in a mod's climate names to look for, per zone group, best first
KOPPEN_HINTS = {
    "A": ("tropical", "jungle", "savannah", "mediterranean"),
    "BW": ("sandy_desert", "desert", "rocky_desert", "semi_arid"),
    "BS": ("steppe", "semi_arid", "rocky_desert"),
    "Cs": ("mediterranean", "temperate"),
    "Cw": ("temperate_deciduous", "temperate", "mediterranean"),
    "Cf": ("temperate_deciduous", "temperate"),
    "D": ("temperate_coniferous", "coniferous", "highland", "temperate"),
    "ET": ("tundra", "alpine", "highland"),
    "EF": ("alpine", "tundra"),
}


def suggest_koppen(doc: MapDoc) -> Dict[str, str]:
    codes = [c.code for c in doc.climates if c.rgb]
    out: Dict[str, str] = {}
    for _, z, _ in KOPPEN:
        group = next((g for g in ("BW", "BS", "Cs", "Cw", "Cf", "ET", "EF") if z.startswith(g)), z[0])
        for word in KOPPEN_HINTS.get(group, ()):
            hit = next((c for c in codes if word in c.lower()), None)
            if hit:
                out[z] = hit
                break
    return out


@dataclass
class GeoRaster:
    values: np.ndarray            # (rows, cols)
    lon0: float                   # west edge of the first column
    lat0: float                   # north edge of the first row
    dlon: float                   # degrees per column
    dlat: float                   # degrees per row (positive, rows run south)


def read_geotiff(path: Path) -> GeoRaster:
    """A single-band GeoTIFF on a plain latitude/longitude grid, located by
    its ModelPixelScale (33550) and ModelTiepoint (33922) tags."""
    Image.MAX_IMAGE_PIXELS = None
    try:
        im = Image.open(path)
        im.load()
    except Exception as exc:
        raise StudioError(f"{Path(path).name} can't be read: {exc}")
    tags = getattr(im, "tag_v2", {})
    scale = tags.get(33550)
    tie = tags.get(33922)
    if not scale or not tie or len(tie) < 6:
        raise StudioError(f"{Path(path).name} has no GeoTIFF position (pixel scale and tie point).")
    sx, sy = float(scale[0]), float(scale[1])
    i, j, _, lon, lat, _ = (float(v) for v in tie[:6])
    vals = np.asarray(im)
    if vals.ndim != 2:
        raise StudioError(f"{Path(path).name} has more than one band; a Koppen map has one.")
    return GeoRaster(vals, lon - i * sx, lat + j * sy, sx, sy)


def koppen_climates(doc: MapDoc, box: Box, path: Path, mapping: Dict[str, str]) -> GenResult:
    """Climates on land corners from the zone under each one. ``mapping``:
    zone code (Af, BWh ...) -> one of this mod's climates; zones without one
    are left as they are, and so is the sea."""
    box.check()
    have = {c.code: c for c in doc.climates if c.rgb}
    if not have:
        raise StudioError("This mod's descr_climates.txt declares no climate colours.")
    ras = read_geotiff(path)
    cl = doc.layers["climates"].pixels
    rows, cols = cl.shape[:2]
    proj = Projection(box, doc.width, doc.height)
    fx, fy = corner_positions(rows, cols)
    lat, lon = proj.to_geo(fx, fy)
    c = np.clip(((lon - ras.lon0) / ras.dlon).astype(np.int64), 0, ras.values.shape[1] - 1)
    r = np.clip(((ras.lat0 - lat) / ras.dlat).astype(np.int64), 0, ras.values.shape[0] - 1)
    zone = ras.values[r, c].astype(np.int64)
    land = land_corners(doc.layers["heights"].pixels)
    if land.shape != cl.shape[:2]:
        raise StudioError("map_climates.tga and map_heights.tga aren't the same size.")
    out = cl.copy()
    parts = []
    for num, code, label in KOPPEN:
        target = mapping.get(code)
        if not target:
            continue
        if target not in have:
            raise StudioError(f"This mod declares no climate called {target}.")
        m = land & (zone == num)
        n = int(m.sum())
        if n:
            out[m] = have[target].rgb
            parts.append(f"{code} -> {have[target].label} ({n:,})")
    unzoned = int((land & ((zone < 1) | (zone > 30))).sum())
    res = GenResult("climates from Koppen-Geiger", {"climates": out})
    res.notes.append("Land corners set: " + ("; ".join(parts) if parts else "none") + ". The sea keeps its climate.")
    if unzoned:
        res.warnings.append(f"{unzoned:,} land corners fall where the Koppen map has no zone (its sea); "
                            f"they keep their climate.")
    return res
