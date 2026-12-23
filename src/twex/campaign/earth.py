"""A real map picture laid over the campaign map, to line up towns and coasts. Works without the internet.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

The campaign map's place on Earth is TWEX's real-world box (studio/edit/realworld.py). A picture has its own corners, in
degrees, and is either in Mercator (web maps) or plain degrees (latitude evenly spaced), so it is redrawn tile by tile
to fit. Where a box isn't known, it can be worked out from towns whose place on Earth is given.
"""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np

from ..studio.edit import realworld as rw


def town(text: str) -> Tuple[str, float, float]:
    """London=51.5,-0.12"""
    name, eq, place = text.rpartition("=")
    try:
        lat, lon = (float(x) for x in place.split(","))
        if not (eq and name.strip() and abs(lat) <= rw.MAX_LAT and abs(lon) <= 180):
            raise ValueError
    except ValueError:
        raise ValueError(f"{text!r}: write town=latitude,longitude, for example London=51.51,-0.13")
    return name.strip(), lat, lon


def tile_of(doc, name: str) -> Tuple[str, int, int]:
    """(region, column, row) of a settlement, by its key, its shown name or its region's."""
    low = name.lower()
    for r in doc.provinces():
        if low in (r.name.lower(), (r.settlement or "").lower(), doc.label(r.settlement or r.name).lower(), doc.label(r.name).lower()):
            at = doc.marker_of(r.name, "settlement")
            if at is None:
                raise ValueError(f"{name} has no settlement on the map")
            return r.name, at[0], at[1]
    raise ValueError(f"no town or region {name} on this map")


def fit(points: List[Tuple[float, float, float, float]], width: int, height: int) -> rw.Box:
    """The box that best puts (column, row, lat, lon) in place: straight lines through longitude and Mercator."""
    if len(points) < 2:
        raise ValueError("two towns or more are needed, best far apart")
    x, y, lat, lon = (np.array(v, dtype=float) for v in zip(*points))
    if np.ptp(x) < 1 or np.ptp(y) < 1:
        raise ValueError("the towns have to be apart both east to west and north to south")
    a, b = np.polyfit(x, lon, 1)
    c, d = np.polyfit(y, rw.merc(lat), 1)
    if a <= 0 or c >= 0:
        raise ValueError("the towns lie the wrong way round for a map with north at the top; check their numbers")
    north, south = (float(rw.inv_merc(v)) for v in (d, d + c * (height - 1)))
    return rw.Box(north, south, float(b), float(b + a * (width - 1))).check()


def off_by(box: rw.Box, points, names: List[str], width: int, height: int) -> List[Dict]:
    """How far each town is from where the box puts it, in tiles and km."""
    pr = rw.Projection(box, width, height)
    out = []
    for name, (x, y, lat, lon) in zip(names, points):
        fx, fy = (float(v) for v in pr.to_tile(lat, lon))
        la, lo = (float(v) for v in pr.to_geo(x, y))
        h = (math.sin(math.radians(la - lat) / 2) ** 2
             + math.cos(math.radians(la)) * math.cos(math.radians(lat)) * math.sin(math.radians(lo - lon) / 2) ** 2)
        out.append({"town": name, "tiles_off": round(math.hypot(fx - x, fy - y), 1),
                    "km_off": round(2 * 6371 * math.asin(min(1.0, math.sqrt(h)))), "should_be_at": [round(fx), round(fy)],
                    "is_at": [int(x), int(y)]})
    return out


def warp(picture, corners: rw.Box, box: rw.Box, width: int, height: int, scale: int = 1, plain: bool = False,
         points=()):
    """The picture redrawn to lie over the map, scale pixels a tile; see-through where it doesn't reach.
    points, (column, row, lat, lon): places the picture is bent to pass through, for maps in no regular projection."""
    from PIL import Image
    corners.check()
    src = np.asarray(picture.convert("RGBA"), dtype=np.uint8)
    sh, sw = src.shape[:2]
    pr = rw.Projection(box, width, height)
    mn, ms = float(rw.merc(corners.north)), float(rw.merc(corners.south))
    pts = np.array(points, dtype=float).reshape(-1, 4)
    pla, plo = pr.to_geo(pts[:, 0], pts[:, 1])
    dm, dl = rw.merc(pts[:, 2]) - rw.merc(pla), pts[:, 3] - plo      # what the box has wrong at each of them
    fx = (np.arange(width * scale) + 0.5) / scale - 0.5
    out = np.zeros((height * scale, width * scale, 4), dtype=np.uint8)
    for at in range(0, height * scale, 256):
        fy = (np.arange(at, min(at + 256, height * scale)) + 0.5) / scale - 0.5
        gx, gy = np.meshgrid(fx, fy)
        lat, lon = pr.to_geo(gx, gy)
        if len(pts):                                 # nearer places count for more
            total, m, l = np.zeros(gx.shape), np.zeros(gx.shape), np.zeros(gx.shape)
            for (x, y, _a, _b), a, b in zip(pts, dm, dl):
                w = 1.0 / ((gx - x) ** 2 + (gy - y) ** 2 + 0.25)
                total += w
                m += w * a
                l += w * b
            lat, lon = rw.inv_merc(rw.merc(lat) + m / total), lon + l / total
        u = (lon - corners.west) / (corners.east - corners.west) * sw
        v = ((corners.north - lat) / (corners.north - corners.south) if plain
             else (mn - rw.merc(lat)) / (mn - ms)) * sh
        ok = (u >= 0) & (u < sw) & (v >= 0) & (v < sh)
        part = out[at:at + len(fy)]
        part[ok] = src[v[ok].astype(int), u[ok].astype(int)]
    return Image.fromarray(out)


def draw_map(im, doc, scale: int):
    """The map's borders, coasts, settlements and ports over a warped picture."""
    from PIL import ImageDraw
    a = np.asarray(im).copy()
    keys = np.where(doc.water, -1, doc.keys.astype(np.int64))
    for kind in ("settlement", "port"):
        for mk in (m for m in doc.markers() if m.kind == kind and m.region):
            r = doc.region_named.get(mk.region)
            if r is not None:
                keys[mk.y, mk.x] = r.key
    big = keys.repeat(scale, 0).repeat(scale, 1)
    for axis in (0, 1):
        near = np.zeros(big.shape, dtype=bool)
        d = np.diff(big, axis=axis) != 0
        near[tuple(slice(0, -1) if i == axis else slice(None) for i in range(2))] = d
        coast = near & ((big == -1) | (np.roll(big, -1, axis) == -1))
        a[near & ~coast] = (30, 30, 30, 255)
        a[coast] = (0, 60, 200, 255)
    from PIL import Image
    im = Image.fromarray(a)
    p = ImageDraw.Draw(im)
    for mk in doc.markers():
        x, y, s = (mk.x + 0.5) * scale, (mk.y + 0.5) * scale, max(2, scale)
        p.ellipse((x - s, y - s, x + s, y + s), fill=(230, 40, 40, 255) if mk.kind == "settlement" else (255, 255, 255, 255),
                  outline=(0, 0, 0, 255))
    return im
