"""Rivers, cliffs, volcanoes, forests and wetlands from OpenStreetMap.

The features under the map's real-world box are asked from the Overpass
API (internet needed; answers are cached) and drawn onto the map:

* **Rivers** onto map_features.tga the way the engine can build them: each
  course is walked in cardinal steps only, gets one source (white) at its
  upstream end (OpenStreetMap draws waterways downstream), ends where it
  reaches the sea or meets another river (so a tributary joins its trunk
  side-on), is cut where it would cross a settlement or port, never loops
  back on itself, and is dropped if shorter than ``MIN_RIVER`` tiles.
* **Cliffs** along cliff lines and **volcanoes** at volcano peaks, on land.
* **Forests** and **wetlands** onto map_ground_types.tga, inside their
  outlines, on land.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..game import vocab
from ..game.terrain import tile_blocks
from . import shapes
from .generate import GenResult
from .mapdoc import MapDoc, StudioError
from .realworld import Box, Projection

OVERPASS = "https://overpass-api.de/api/interpreter"
#: tried in turn when one doesn't answer (each is a public Overpass server)
MIRRORS = (OVERPASS, "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter")
MIN_RIVER = 4
RIVER_DETAIL = {"major": "river", "medium": "river|canal", "all": "river|canal|stream"}
Ask = Callable[[str], dict]


def overpass_asker(cache: Optional[Path] = None, url: Optional[str] = None, timeout: float = 180) -> Ask:
    """Asks ``url``, or each of :data:`MIRRORS` in turn until one answers."""
    urls = [url] if url else list(MIRRORS)

    def ask(query: str) -> dict:
        key = hashlib.sha256(query.encode()).hexdigest()[:24] + ".json"
        if cache is not None and (cache / key).is_file():
            return json.loads((cache / key).read_text(encoding="utf-8"))
        data = urllib.parse.urlencode({"data": query}).encode()
        body, errors = None, []
        for u in urls:
            req = urllib.request.Request(u, data=data, headers={"User-Agent": "M2EX-Studio (map editor)"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    body = r.read()
                break
            except Exception as exc:
                errors.append(f"{u.split('/')[2]}: {exc}")
        if body is None:
            raise StudioError("No OpenStreetMap (Overpass) server answered (" + "; ".join(errors) + "). Check "
                              "the internet connection and try again later; the servers are shared and "
                              "sometimes busy.")
        try:
            got = json.loads(body.decode("utf-8"))
        except ValueError:
            raise StudioError("OpenStreetMap sent back something that isn't the expected answer; try a "
                              "smaller box or again later.")
        if cache is not None:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / key).write_text(json.dumps(got), encoding="utf-8")
        return got
    return ask


def query(box: Box, proj: Projection, what: Sequence[str], detail: str = "medium") -> str:
    s, w, n, e = proj.geo_bounds()
    bb = f"({s:.5f},{w:.5f},{n:.5f},{e:.5f})"
    parts = []
    if "rivers" in what:
        parts.append(f'way["waterway"~"^({RIVER_DETAIL.get(detail, "river")})$"]{bb};')
    if "cliffs" in what:
        parts.append(f'way["natural"="cliff"]{bb};')
    if "volcanoes" in what:
        parts.append(f'node["natural"="volcano"]{bb};')
    if "forests" in what:
        parts.append(f'way["landuse"="forest"]{bb};way["natural"="wood"]{bb};'
                     f'relation["landuse"="forest"]{bb};relation["natural"="wood"]{bb};')
    if "wetlands" in what:
        parts.append(f'way["natural"="wetland"]{bb};relation["natural"="wetland"]{bb};')
    return f"[out:json][timeout:180][maxsize:1073741824];({''.join(parts)});out geom;"


@dataclass
class Features:
    rivers: List[List[Tuple[float, float]]] = field(default_factory=list)      # (lat, lon) lines
    cliffs: List[List[Tuple[float, float]]] = field(default_factory=list)
    volcanoes: List[Tuple[float, float]] = field(default_factory=list)
    forests: List[List[Tuple[float, float]]] = field(default_factory=list)     # outlines
    wetlands: List[List[Tuple[float, float]]] = field(default_factory=list)


def parse(answer: dict) -> Features:
    f = Features()
    for el in answer.get("elements", []):
        tags = el.get("tags") or {}
        if el.get("type") == "node":
            if tags.get("natural") == "volcano" and "lat" in el:
                f.volcanoes.append((el["lat"], el["lon"]))
            continue
        geoms = []
        if el.get("type") == "way":
            geoms = [el.get("geometry") or []]
        elif el.get("type") == "relation":
            geoms = [m.get("geometry") or [] for m in el.get("members") or []
                     if m.get("role") in ("outer", "") and m.get("type") == "way"]
        for g in geoms:
            line = [(p["lat"], p["lon"]) for p in g if p]
            if len(line) < 2:
                continue
            if "waterway" in tags:
                f.rivers.append(line)
            elif tags.get("natural") == "cliff":
                f.cliffs.append(line)
            elif tags.get("landuse") == "forest" or tags.get("natural") == "wood":
                f.forests.append(line)
            elif tags.get("natural") == "wetland":
                f.wetlands.append(line)
    f.rivers = chain(f.rivers)
    return f


def chain(ways: List[List[Tuple[float, float]]]) -> List[List[Tuple[float, float]]]:
    """Join waterways end to start, keeping their downstream direction. A
    way is joined onto the one it starts where that one ends, but only when
    exactly one way starts and one ends there: a fork stays two rivers."""
    starts: Dict[Tuple, List[int]] = {}
    ends: Dict[Tuple, List[int]] = {}
    for i, w in enumerate(ways):
        starts.setdefault(tuple(w[0]), []).append(i)
        ends.setdefault(tuple(w[-1]), []).append(i)
    nxt, has_prev = {}, set()
    for i, w in enumerate(ways):
        after = starts.get(tuple(w[-1]), [])
        if len(after) == 1 and len(ends.get(tuple(w[-1]), [])) == 1 and after[0] != i:
            nxt[i] = after[0]
            has_prev.add(after[0])
    out, used = [], set()
    for i in range(len(ways)):
        if i in has_prev or i in used:
            continue
        line, j = list(ways[i]), i
        used.add(i)
        while j in nxt and nxt[j] not in used:
            j = nxt[j]
            used.add(j)
            line += ways[j][1:]
        out.append(line)
    out += [list(ways[i]) for i in range(len(ways)) if i not in used]
    return out


def _tiles_of(proj: Projection, line) -> List[Tuple[int, int]]:
    lat = np.array([p[0] for p in line])
    lon = np.array([p[1] for p in line])
    fx, fy = proj.to_tile(lat, lon)
    pts = []
    for x, y in zip(np.rint(fx).astype(int).tolist(), np.rint(fy).astype(int).tolist()):
        if not pts or pts[-1] != (x, y):
            pts.append((x, y))
    return pts


def cardinal(points: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """A path through ``points`` as four-connected tiles."""
    out: List[Tuple[int, int]] = []
    for k, (x, y) in enumerate(points):
        if not out:
            out.append((x, y))
            continue
        cx, cy = out[-1]
        while (cx, cy) != (x, y):
            dx, dy = x - cx, y - cy
            if abs(dx) >= abs(dy):
                cx += 1 if dx > 0 else -1
            else:
                cy += 1 if dy > 0 else -1
            out.append((cx, cy))
    return out


def draw_rivers(doc: MapDoc, proj: Projection, rivers, river: np.ndarray, blocked: np.ndarray):
    """Courses for ``rivers`` on a copy of the boolean ``river`` grid.
    Returns (courses, how many were dropped or cut)."""
    h, w = river.shape
    courses: List[List[Tuple[int, int]]] = []
    dropped = 0
    for line in rivers:
        path = cardinal(_tiles_of(proj, line))
        cur: List[Tuple[int, int]] = []
        seen = set()

        def finish():
            nonlocal dropped
            if len(cur) >= MIN_RIVER:
                courses.append(list(cur))
                for x, y in cur:
                    river[y, x] = True
            elif cur:
                dropped += 1
            cur.clear()
            seen.clear()

        for x, y in path:
            if not (0 <= x < w and 0 <= y < h) or doc.water[y, x]:
                finish()                                  # off the map, or the mouth
                continue
            if blocked[y, x]:
                finish()                                  # a settlement or port cuts it
                continue
            if (x, y) in seen:
                finish()                                  # it would loop back
                continue
            if river[y, x]:
                finish()                                  # it meets another river: joins it
                continue
            # a step that would touch an existing river or this course's
            # earlier tiles side-on would make a loop or a four-way: stop
            near = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
            prev = cur[-1] if cur else None
            if any(0 <= a < w and 0 <= b < h and ((river[b, a]) or ((a, b) in seen and (a, b) != prev))
                   for a, b in near):
                cur.append((x, y))
                seen.add((x, y))
                finish()
                continue
            cur.append((x, y))
            seen.add((x, y))
        finish()
    return courses, dropped


def features_from_osm(doc: MapDoc, box: Box, ask: Ask, what: Sequence[str] = ("rivers",),
                      detail: str = "medium", clear_rivers: bool = False) -> GenResult:
    box.check()
    if not doc.usable("features"):
        raise StudioError("map_features.tga isn't usable.")
    proj = Projection(box, doc.width, doc.height)
    feats = parse(ask(query(box, proj, what, detail)))
    res = GenResult("features from OpenStreetMap")
    blocked = np.isin(doc.keys, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
    fpix = doc.layers["features"].pixels.copy()
    fk = (fpix[..., 0].astype(np.int32) << 16) | (fpix[..., 1].astype(np.int32) << 8) | fpix[..., 2]
    river_keys = [vocab.FEATURE[c].key for c in vocab.RIVER_PARTS]
    if clear_rivers:
        fpix[np.isin(fk, river_keys)] = vocab.FEATURE["none"].rgb
        fk = (fpix[..., 0].astype(np.int32) << 16) | (fpix[..., 1].astype(np.int32) << 8) | fpix[..., 2]
    changed_features = False
    if "rivers" in what:
        river = np.isin(fk, river_keys)
        courses, dropped = draw_rivers(doc, proj, feats.rivers, river.copy(), blocked)
        for c in courses:
            for x, y in c:
                fpix[y, x] = vocab.FEATURE["river"].rgb
            fpix[c[0][1], c[0][0]] = vocab.FEATURE["river_source"].rgb
        res.notes.append(f"{len(courses)} river course(s) from {len(feats.rivers)} OpenStreetMap waterway(s); "
                         f"{dropped} too short or cut to nothing were left out.")
        changed_features = changed_features or bool(courses) or clear_rivers
    if "cliffs" in what:
        n = 0
        for line in feats.cliffs:
            pts = _tiles_of(proj, line)
            xs, ys = shapes.path(pts)
            for x, y in zip(xs.tolist(), ys.tolist()):
                if 0 <= x < doc.width and 0 <= y < doc.height and not doc.water[y, x] and not blocked[y, x] \
                        and int(fk[y, x]) == 0 and tuple(fpix[y, x]) == (0, 0, 0):
                    fpix[y, x] = vocab.FEATURE["cliff"].rgb
                    n += 1
        res.notes.append(f"{n:,} cliff tile(s) from {len(feats.cliffs)} cliff line(s).")
        changed_features = changed_features or n > 0
    if "volcanoes" in what:
        n = 0
        for lat, lon in feats.volcanoes:
            fx, fy = proj.to_tile(lat, lon)
            x, y = int(round(float(fx))), int(round(float(fy)))
            if doc.on_map(x, y) and not doc.water[y, x] and not blocked[y, x]:
                fpix[y, x] = vocab.FEATURE["volcano"].rgb
                n += 1
        res.notes.append(f"{n} volcano(es) placed.")
        changed_features = changed_features or n > 0
    if changed_features:
        res.layers["features"] = fpix
    for kind, ground in (("forests", "forest_sparse"), ("wetlands", "swamp")):
        if kind not in what or not doc.usable("ground_types"):
            continue
        outlines = getattr(feats, kind)
        inside = np.zeros((doc.height, doc.width), bool)
        for line in outlines:
            pts = _tiles_of(proj, line)
            if len(pts) < 3:
                continue
            xs, ys = shapes.polygon(pts, doc.width, doc.height)
            inside[ys, xs] = True
        inside &= ~doc.water & ~blocked
        n = int(inside.sum())
        if n:
            g = res.layers.get("ground_types", doc.layers["ground_types"].pixels.copy())
            ys, xs = np.nonzero(inside)
            pix, _ = tile_blocks("centre", xs.astype(np.int64), ys.astype(np.int64), g.shape[1])
            g.reshape(-1, 3)[pix] = vocab.GROUND[ground].rgb
            res.layers["ground_types"] = g
        res.notes.append(f"{n:,} land tile(s) of {vocab.GROUND[ground].label.lower()} from "
                         f"{len(outlines)} {kind[:-1]} outline(s).")
    if not res.layers:
        res.warnings.append("Nothing to draw: OpenStreetMap had none of those features in the box, or "
                            "they all fall on sea or settlements.")
    return res
