"""Which tiles a tool covers. Everything returns two int64 arrays (xs, ys)
of distinct tiles inside the map."""
from __future__ import annotations

from typing import Iterable, Sequence, Tuple

import numpy as np

from . import connect

Tiles = Tuple[np.ndarray, np.ndarray]
BRUSH_MAX = 65


def _clip(xs, ys, w, h) -> Tiles:
    xs = np.asarray(xs, dtype=np.int64).ravel()
    ys = np.asarray(ys, dtype=np.int64).ravel()
    ok = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
    xs, ys = xs[ok], ys[ok]
    if not len(xs):
        return xs, ys
    flat = np.unique(ys * w + xs)
    return flat % w, flat // w


def empty() -> Tiles:
    return np.zeros(0, np.int64), np.zeros(0, np.int64)


def path(points: Sequence[Sequence[int]]) -> Tiles:
    """Every tile on straight lines joining consecutive points (a drag's
    samples are far apart when the pointer moves fast)."""
    pts = [(int(p[0]), int(p[1])) for p in points]
    if not pts:
        return empty()
    xs, ys = [pts[0][0]], [pts[0][1]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(abs(x1 - x0), abs(y1 - y0))
        if n == 0:
            continue
        t = np.arange(1, n + 1) / n
        xs.extend(np.rint(x0 + (x1 - x0) * t).astype(np.int64).tolist())
        ys.extend(np.rint(y0 + (y1 - y0) * t).astype(np.int64).tolist())
    return np.asarray(xs, np.int64), np.asarray(ys, np.int64)


def stamp_offsets(size: int, round_: bool) -> Tiles:
    """Offsets of a brush tip ``size`` tiles across (odd sizes; even sizes
    are rounded up so the tip has a centre)."""
    size = max(1, min(BRUSH_MAX, int(size)))
    r = size // 2
    oy, ox = np.mgrid[-r:r + 1, -r:r + 1]
    if round_ and r > 0:
        keep = ox * ox + oy * oy <= r * r + r * 0.6
        ox, oy = ox[keep], oy[keep]
    return ox.ravel().astype(np.int64), oy.ravel().astype(np.int64)


def brush(points, size: int, round_: bool, w: int, h: int) -> Tiles:
    """A drag with a brush tip: the path, widened by the tip."""
    px, py = path(points)
    if not len(px):
        return empty()
    ox, oy = stamp_offsets(size, round_)
    if len(ox) == 1:
        return _clip(px, py, w, h)
    # de-duplicate the path first: a slow drag repeats tiles many times
    pts = np.unique(np.stack([px, py], axis=1), axis=0)
    px, py = pts[:, 0], pts[:, 1]
    return _clip((px[:, None] + ox[None, :]), (py[:, None] + oy[None, :]), w, h)


def rect(a, b, w: int, h: int, outline: int = 0) -> Tiles:
    x0, x1 = sorted((int(a[0]), int(b[0])))
    y0, y1 = sorted((int(a[1]), int(b[1])))
    ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    if outline:
        t = int(outline)
        keep = (xs < x0 + t) | (xs > x1 - t) | (ys < y0 + t) | (ys > y1 - t)
        xs, ys = xs[keep], ys[keep]
    return _clip(xs, ys, w, h)


def ellipse(a, b, w: int, h: int, outline: int = 0) -> Tiles:
    x0, x1 = sorted((int(a[0]), int(b[0])))
    y0, y1 = sorted((int(a[1]), int(b[1])))
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    rx, ry = (x1 - x0) / 2.0 + 0.5, (y1 - y0) / 2.0 + 0.5
    ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    d = ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2
    inside = d <= 1.0
    if outline:
        t = float(outline)
        irx, iry = max(rx - t, 0.01), max(ry - t, 0.01)
        inner = ((xs - cx) / irx) ** 2 + ((ys - cy) / iry) ** 2 <= 1.0
        inside &= ~inner
    return _clip(xs[inside], ys[inside], w, h)


def polygon(points, w: int, h: int, outline: int = 0) -> Tiles:
    """Tiles whose centres are inside the closed outline through
    ``points``, plus the outline itself so thin shapes aren't lost. With
    ``outline`` only the outline, that many tiles thick."""
    pts = np.asarray([(int(p[0]), int(p[1])) for p in points], dtype=np.float64)
    if len(pts) == 0:
        return empty()
    ring = np.vstack([pts, pts[:1]])
    edge = path(ring.astype(np.int64).tolist())
    if outline:
        return brush(ring.astype(np.int64).tolist(), max(1, int(outline)), True, w, h)
    if len(pts) < 3:
        return _clip(*edge, w, h)
    x0, y0 = np.floor(pts.min(axis=0)).astype(int)
    x1, y1 = np.ceil(pts.max(axis=0)).astype(int)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w - 1, x1), min(h - 1, y1)
    if x1 < x0 or y1 < y0:
        return _clip(*edge, w, h)
    ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    px, py = xs.ravel() + 0.0, ys.ravel() + 0.0
    inside = np.zeros(px.shape, dtype=bool)
    # even-odd rule, one edge at a time over every cell of the box
    for (ax, ay), (bx, by) in zip(ring[:-1], ring[1:]):
        if ay == by:
            continue
        crosses = (ay > py) != (by > py)
        xcross = ax + (py - ay) * (bx - ax) / (by - ay)
        inside ^= crosses & (px < xcross)
    xs_in, ys_in = xs.ravel()[inside], ys.ravel()[inside]
    return _clip(np.concatenate([xs_in, edge[0]]), np.concatenate([ys_in, edge[1]]), w, h)


def bucket(keys: np.ndarray, x: int, y: int) -> Tiles:
    """Every tile four-connected to (x, y) with the same value in ``keys``."""
    h, w = keys.shape
    if not (0 <= x < w and 0 <= y < h):
        return empty()
    same = keys == keys[y, x]
    seed = np.zeros_like(same)
    seed[y, x] = True
    got = connect.reached_from(same, seed)
    ys, xs = np.nonzero(got)
    return xs.astype(np.int64), ys.astype(np.int64)
