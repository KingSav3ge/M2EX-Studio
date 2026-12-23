"""What the game puts over the ground of the 3D campaign map: mountain rock, trees, roads with their bridges, and people.

Facts it rests on: descr_climates.txt names each climate's trees for summer and, where the climate has a winter, for winter;
a sparse forest tile gets about three of them, a dense one more, with a canopy. High mountains wear tiles of
tile_models/mountains/mountain_tile_set.cas, whose pieces fit together in shapes of up to four tiles; their names say the
piece's place in the shape. A region with a road_level in its buildings has a road from its settlement to each
neighbour's and to its port, dirt, stone or highway; roads go over rivers at fords, on a bridge.
Where each tree stands, how the rock is turned and the line of a road are worked out by the game as it runs, so here they are
like the game's, not the same.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from dataclasses import dataclass
import heapq
import re
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from ..anim import casgeo, view3d as v3
from ..formats.text import TextDoc
from ..studio.game import vocab

AERIAL = "data/terrain/aerial_map"
ROADS = ("dirt", "stone", "highway")
ROAD_COLOUR = {"dirt": (132, 104, 68), "stone": (150, 146, 134), "highway": (176, 172, 160)}
BLOCK = 8                       # tiles; rock is fitted together inside squares of this size, so it stays when the view moves
ROCK = "tile_models/mountains/mountain_tile_set.cas"
ROCK_PICTURE = "mountain4.tga"
FOOT = 0.16                     # tiles up a piece at which its rock is solid
#: the shapes of the rock pieces and the most tiles each covers
SHAPE = re.compile(r"mount_(2x2|1x4|T|L|L_reverse|S|S_reverse)_(\d)(\d)_(overlay|underlay)$", re.I)
SLOW = {"hills": 2.0, "mountains_low": 3.0, "swamp": 2.5, "forest_sparse": 1.6}         # a road goes round these if it can
SHUT = ("mountains_high", "forest_dense", "impassable_land")


def climate_trees(m) -> Tuple[Dict[str, Dict[Tuple[str, str], List[str]]], Set[str]]:
    """({climate: {(season, sparse_tree/dense_tree/canopy): [models]}}, the climates with a winter)"""
    out: Dict[str, Dict[Tuple[str, str], List[str]]] = {}
    cold: Set[str] = set()
    p, cur = m.find("descr_climates.txt"), ""
    for raw in TextDoc.read(p).lines if p else ():
        w = raw.split(";")[0].split()
        if len(w) > 1 and w[0].lower() == "climate":
            cur = w[1].lower()
            out[cur] = {}
        elif cur and w and w[0].lower() == "winter" and len(w) == 1:
            cold.add(cur)
        elif cur and len(w) > 3 and w[0].lower() == "strategy":
            out[cur].setdefault((w[1].lower(), w[2].lower()), []).append(w[3])
    return out, cold


def road_levels(m) -> Dict[str, int]:
    """building level -> the best road_level its lines give, whoever owns it"""
    out: Dict[str, int] = {}
    p = m.find("export_descr_buildings.txt")
    levels: List[str] = []
    cur = ""
    for raw in TextDoc.read(p).lines if p else ():
        w = raw.split(";")[0].split()
        if not w:
            continue
        k = w[0].lower()
        if k == "building":
            levels, cur = [], ""
        elif k == "levels":
            levels = [x.lower() for x in w[1:]]
        elif k in levels:
            cur = k
        elif k == "road_level" and cur and len(w) > 1:
            n = next((int(x) for x in w[1:3] if x.isdigit()), None)
            if n is not None:
                out[cur] = max(out.get(cur, 0), n)
    return out


@dataclass
class Person:
    kind: str
    name: str
    faction: str
    x: int
    y: int
    model: str                  # descr_model_strat.txt's name for it


def dice(x, y, n: int) -> np.ndarray:
    """A number from 0 to 1 for a tile and a purpose, the same every time."""
    q = np.sin(np.asarray(x, float) * 12.9898 + np.asarray(y, float) * 78.233 + n * 37.719) * 43758.5453
    return q - np.floor(q)


def many(part: v3.Part, at: np.ndarray, turn: np.ndarray, size=1.0) -> v3.Part:
    """The same model at many places, as one."""
    n, k = len(at), len(part.verts)
    c, s = np.cos(turn)[:, None], np.sin(turn)[:, None]
    sized = np.broadcast_to(np.asarray(size, float).reshape(-1, 1), (n, 1))

    def turned(a):
        return np.stack([a[:, 0] * c + a[:, 2] * s, np.broadcast_to(a[:, 1], (n, len(a))), a[:, 2] * c - a[:, 0] * s], -1)
    v = turned(part.verts) * sized[..., None] + at[:, None]
    lit = turned(v3.normals(part.verts, part.tris))
    tris = (part.tris[None] + k * np.arange(n)[:, None, None]).reshape(-1, 3)
    return v3.Part(v.reshape(-1, 3), np.tile(part.uv, (n, 1)), tris, np.tile(part.sheet, n), part.pictures, None, lit.reshape(-1, 3))


class Scenery:
    """One world's trees, rock, roads and people, each worked out when it is first looked at."""

    def __init__(self, world):
        self.w, self.m, self.lib = world, world.m, world.lib
        self.trees_of, self.cold = climate_trees(world.m)
        self._rock: Optional[Dict[Tuple[str, int, int, str], tuple]] = None
        self._shapes: Dict[str, List[Tuple[int, int]]] = {}
        self._blocks: Dict[Tuple[int, int], List[Tuple[int, int, tuple, int]]] = {}
        self._level: Optional[Dict[int, int]] = None
        self._near: Dict[int, Set[int]] = {}
        self._towns: Dict[int, Tuple[int, int]] = {}
        self._ports: Dict[int, List[Tuple[int, int]]] = {}
        self._box: Dict[int, Tuple[int, int, int, int]] = {}
        self._ways: Dict[tuple, List[Tuple[int, int]]] = {}
        self._cost: Optional[np.ndarray] = None
        self._people: Optional[List[Person]] = None
        self._bodies: Dict[Tuple[str, str], Optional[v3.Part]] = {}

    def note(self, text: str) -> None:
        if text not in self.w.notes:
            self.w.notes.append(text)

    # -- the tiles of a box (the game's x0..x1, y0..y1), south first
    def tiles(self, code: str, box) -> np.ndarray:
        x0, y0, x1, y1 = box
        d = self.w.doc
        if not d.usable(code):
            return np.zeros((y1 - y0, x1 - x0), int)
        return np.asarray(d.tile_keys(code, (x0, self.w.h - y1, x1 - 1, self.w.h - 1 - y0)))[::-1]

    def climates(self, box) -> Tuple[np.ndarray, List[str]]:
        k, names = self.tiles("climates", box), {q.key: q.code.lower() for q in self.w.doc.climates if q.key is not None}
        vals, inv = np.unique(k, return_inverse=True)
        return inv.reshape(k.shape), [names.get(int(v), "") for v in vals]

    # -- trees ------------------------------------------------------------------------------------
    def trees(self, box, season: str, relief: float, most: int) -> List[v3.Part]:
        g = self.tiles("ground_types", box)
        thin, thick = g == vocab.GROUND["forest_sparse"].key, g == vocab.GROUND["forest_dense"].key
        if not (thin | thick).any():
            return []
        clear = np.zeros(g.shape, bool)
        for p in self.w.places():
            if box[0] <= p.x < box[2] and box[1] <= p.y < box[3] and p.kind != "resource":
                clear[p.y - box[1], p.x - box[0]] = True
        f = self.tiles("features", box)
        clear |= np.isin(f, [vocab.FEATURE[n].key for n in vocab.RIVER_PARTS])
        for x, y in self.road_tiles(box):
            clear[y - box[1], x - box[0]] = True
        which, names = self.climates(box)
        rows = []                                               # (model, x, z, turn, size)
        for n, cl in enumerate(names):
            have = self.trees_of.get(cl, {})

            def models(kind):
                return (season == "winter" and cl in self.cold and have.get(("winter", kind))) or have.get(("summer", kind)) or []
            for on, kinds in ((thin, (("sparse_tree", 3),)), (thick, (("dense_tree", 5), ("canopy", 1)))):
                ys, xs = np.nonzero(on & (which == n) & ~clear)
                xs, ys = xs + box[0], ys + box[1]
                if not len(xs):
                    continue
                for kind, count in kinds:
                    ms = models(kind) or (models("sparse_tree") if kind == "dense_tree" else [])
                    for i in range(count if ms else 0):
                        j = i + (10 if kind == "canopy" else 0)
                        pick = (dice(xs, ys, j) * len(ms)).astype(int)
                        edge = 0.42 if kind != "canopy" else 0.12
                        x = xs + 0.5 + (dice(xs, ys, j + 20) * 2 - 1) * edge
                        z = ys + 0.5 + (dice(xs, ys, j + 40) * 2 - 1) * edge
                        for k, name in enumerate(ms):
                            o = pick == k
                            if o.any():
                                rows.append((name, x[o], z[o], dice(xs, ys, j + 60)[o] * 2 * np.pi))
        by: Dict[str, list] = {}
        for name, *r in rows:
            by.setdefault(name, []).append(r)
        ready = []
        for name, rs in by.items():
            part = self.w.model(f"{AERIAL}/tree_models/{name}")
            if part is not None and len(part.tris):
                ready.append((part, *(np.concatenate(c) for c in zip(*rs))))
        full = sum(len(p.tris) * len(x) for p, x, _z, _t in ready)
        keep, out = min(1.0, most / full) if full else 1.0, []
        for part, x, z, turn in ready:
            if keep < 1:
                o = dice(x, z, 90) < keep
                x, z, turn = x[o], z[o], turn[o]
            up = self.w._smooth_height(x, z) if len(x) else x
            o = up > 0
            if o.any():
                out.append(many(part, np.stack([x, up * relief, z], 1)[o], turn[o]))
        return out

    # -- mountain rock -----------------------------------------------------------------------------
    def rock(self) -> Dict[Tuple[str, int, int, str], tuple]:
        """(shape, place east, place north, layer) -> (points, uvs, triangles) of the mountain tile set"""
        if self._rock is None:
            self._rock = {}
            try:
                a = self.lib.mesh(f"{AERIAL}/{ROCK}")
                v, start = np.array(casgeo.posed(a)[0], float).reshape(-1, 3), 0
            except (ValueError, OSError, casgeo.GeoError) as e:
                self.note(f"no mountain rock: {e}")
                return self._rock
            for o in casgeo.objects(a):
                n = len(o.positions)
                got, one = SHAPE.match(o.name.strip()), re.match(r"mount_1x1_(overlay|underlay)$", o.name.strip(), re.I)
                if got or one:
                    key = (got[1].lower(), int(got[2]), int(got[3]), got[4].lower()) if got else ("1x1", 0, 0, one[1].lower())
                    self._rock[key] = (v[start:start + n], np.array(o.uvs or [(0.0, 0.0)] * n, float).reshape(-1, 2),
                                       np.array(o.faces, int).reshape(-1, 3))
                start += n
            for s, e, n, layer in self._rock:
                if layer == "overlay":
                    self._shapes.setdefault(s, []).append((e, n))
        return self._rock

    def block(self, bx: int, by: int) -> List[Tuple[int, int, tuple, int]]:
        """The rock pieces of a square of tiles: x, y, piece, quarter turns to the left."""
        if (bx, by) not in self._blocks:
            self.rock()
            box = (bx * BLOCK, by * BLOCK, min((bx + 1) * BLOCK, self.w.w), min((by + 1) * BLOCK, self.w.h))
            ys, xs = np.nonzero(self.tiles("ground_types", box) == vocab.GROUND["mountains_high"].key)
            free = {(int(x) + box[0], int(y) + box[1]) for x, y in zip(xs, ys)}
            free -= {(p.x, p.y) for p in self.w.places()}
            out = []
            big = [s for s in self._shapes if s != "1x1" and len(self._shapes[s]) == 4]
            for at in sorted(free, key=lambda t: float(dice(*t, 3))):
                if at not in free:
                    continue
                n = int(dice(*at, 5) * 997)
                tries = [(big[(n + i) % len(big)], (n + i // len(big)) % 4) for i in range(4 * len(big))] if big else []
                for s, turn in tries:
                    cells = self._shapes[s]
                    first = cells[0]
                    put = [(at[0] + q[0], at[1] + q[1], c) for c in cells for q in [_turned(c[0] - first[0], c[1] - first[1], turn)]]
                    if all((x, y) in free for x, y, _c in put):
                        out += [(x, y, (s, *c), turn) for x, y, c in put]
                        free -= {(x, y) for x, y, _c in put}
                        break
                else:
                    if "1x1" in self._shapes:
                        out.append((*at, ("1x1", 0, 0), n % 4))
                    free.discard(at)
            self._blocks[(bx, by)] = out
        return self._blocks[(bx, by)]

    def mountains(self, box, season: str, relief: float, ground: np.ndarray) -> List[v3.Part]:
        """The rock of a box, and the raised ground under it in the ground's own picture."""
        have = self.rock()
        if not have:
            return []
        which, names = self.climates(box)
        here = [q for by in range(box[1] // BLOCK, (box[3] - 1) // BLOCK + 1) for bx in range(box[0] // BLOCK, (box[2] - 1) // BLOCK + 1)
                for q in self.block(bx, by) if box[0] <= q[0] < box[2] and box[1] <= q[1] < box[3]]
        layers: Dict[object, list] = {}
        for x, y, piece, turn in here:
            cl = names[which[y - box[1], x - box[0]]]
            for layer in ("overlay", "underlay"):
                got = have.get((*piece, layer))
                if got is not None:
                    layers.setdefault(cl or "default" if layer == "overlay" else None, []).append((got, x, y, turn))
        out = []
        for cl, rows in sorted(layers.items(), key=lambda q: q[0] or ""):
            vs, uvs, ts, n = [], [], [], 0
            for (v, uv, t), x, y, turn in rows:
                e, s = _turned(v[:, 0], v[:, 2], turn)
                vs.append(np.stack([e + x + 0.5, v[:, 1], s + y + 0.5], 1))
                uvs.append(uv)
                ts.append(t + n)
                n += len(v)
            v, uv, t = np.concatenate(vs), np.concatenate(uvs), np.concatenate(ts)
            foot = np.clip(v[:, 1] / FOOT, 0, 1)                # rock thins out into the ground
            v[:, 1] = (np.maximum(self.w._smooth_height(v[:, 0], v[:, 2]), 0) + v[:, 1]) * relief
            if cl is None:                                      # the ground goes up under the rock
                uv = np.stack([(v[:, 0] - box[0]) / (box[2] - box[0]), (box[3] - v[:, 2]) / (box[3] - box[1])], 1).clip(0, 0.99999)
                pic = ground
            else:
                v[:, 1] += 0.004
                pic = self.rock_picture(cl, season)
                if pic is None:
                    continue
            out.append(v3.Part(v, uv, t, np.zeros(len(t), int), [pic], cover=None if cl is None else foot))
        return out

    def rock_picture(self, climate: str, season: str) -> Optional[np.ndarray]:
        base = f"{AERIAL}/tile_textures"
        cold = season == "winter" and climate in self.cold
        for rel in (f"{climate}/{'winter' if cold else 'summer'}/", "winter/" if cold else "", ""):
            short = f"terrain/aerial_map/tile_textures/{rel}{ROCK_PICTURE}"
            if self.m.find(short) or self.m.find(short + ".dds"):
                pic = self.lib.picture(f"{base}/{rel}{ROCK_PICTURE}")
                if pic is not None:
                    return pic
        self.note("the picture of the mountain rock isn't there")
        return None

    # -- roads --------------------------------------------------------------------------------------
    def _lands(self) -> Dict[int, int]:
        """region key -> its road level, for the regions that have roads; with neighbours, towns and ports."""
        if self._level is None:
            self._level = {}
            d, k = self.w.doc, self.w._land_keys()
            levels = road_levels(self.m)
            for p in self.w.places():
                r = d.region_named.get(p.name) if p.kind in ("settlement", "port") else None
                if r is not None and p.kind == "settlement":
                    self._towns[r.key] = (p.x, p.y)
                elif r is not None:
                    self._ports.setdefault(r.key, []).append((p.x, p.y))
            for s in d.strat.settlements() if d.strat else ():
                n = max([levels[b.split()[-1].lower()] for b in s.buildings if b.split() and b.split()[-1].lower() in levels] or [-1])
                r = d.region_named.get(s.region)
                if n >= 0 and r is not None:
                    self._level[r.key] = min(n, 2)
            pairs = [np.stack([a.reshape(-1), b.reshape(-1)], 1)[(a != b).reshape(-1)]
                     for a, b in ((k[:, 1:], k[:, :-1]), (k[1:], k[:-1]))]
            for a, b in np.unique(np.concatenate(pairs), axis=0).tolist() if self._level else ():
                self._near.setdefault(a, set()).add(b)
                self._near.setdefault(b, set()).add(a)
        return self._level

    def _going(self) -> np.ndarray:
        """What a step onto each tile costs a road, south first: below 0 is shut, 0 a ford."""
        if self._cost is None:
            box = (0, 0, self.w.w, self.w.h)
            g, f = self.tiles("ground_types", box), self.tiles("features", box)
            c = np.ones(g.shape, np.float32)
            for name, x in SLOW.items():
                c[g == vocab.GROUND[name].key] = x
            c[np.isin(g, [vocab.GROUND[n].key for n in SHUT])] = -1
            c[np.isin(f, [vocab.FEATURE[n].key for n in vocab.RIVER_PARTS])] = -1
            c[self.w.doc.water[::-1]] = -1
            c[f == vocab.FEATURE["river_crossing"].key] = 0
            for x, y in list(self._towns.values()) + [p for ps in self._ports.values() for p in ps]:
                c[y, x] = 1
            self._cost = c
        return self._cost

    def _span(self, key: int) -> Tuple[int, int, int, int]:
        if not self._box:
            k = self.w._land_keys()[::-1]
            vals, inv = np.unique(k, return_inverse=True)
            inv = inv.reshape(k.shape)
            ys, xs = np.indices(k.shape)
            lo = [np.full(len(vals), 1 << 30) for _ in range(2)]
            hi = [np.zeros(len(vals), int) for _ in range(2)]
            for i, a in enumerate((xs, ys)):
                np.minimum.at(lo[i], inv.reshape(-1), a.reshape(-1))
                np.maximum.at(hi[i], inv.reshape(-1), a.reshape(-1))
            self._box = {int(v): (int(lo[0][n]), int(lo[1][n]), int(hi[0][n]) + 1, int(hi[1][n]) + 1) for n, v in enumerate(vals)}
        return self._box.get(key, (0, 0, 0, 0))

    def way(self, a: int, b: int, to: Optional[Tuple[int, int]] = None) -> List[Tuple[int, int]]:
        """The tiles from a region's settlement to its neighbour's, or to a tile of its own, through those two regions."""
        if a > b:
            return self.way(b, a, to)[::-1]
        key = (a, b, to)
        if key in self._ways:
            return self._ways[key]
        self._ways[key] = []
        s, t = self._towns.get(a), to or self._towns.get(b)
        if s is None or t is None:
            return []
        boxes = [self._span(a), self._span(b)]
        x0, y0, x1, y1 = (f(q[i] for q in boxes) for i, f in enumerate((min, min, max, max)))
        keys = self.w._land_keys()[::-1][y0:y1, x0:x1]
        cost = np.where(np.isin(keys, (a, b)), self._going()[y0:y1, x0:x1], -1)
        wide, cost = x1 - x0, cost.reshape(-1).tolist()
        start, goal = (s[1] - y0) * wide + s[0] - x0, (t[1] - y0) * wide + t[0] - x0
        gx, gy = t[0] - x0, t[1] - y0
        best, back, heap = {start: 0.0}, {}, [(0.0, start, 0)]
        while heap:
            _f, at, came = heapq.heappop(heap)
            if at == goal:
                out = []
                while at != start:
                    out.append((at % wide + x0, at // wide + y0))
                    at = back[at]
                self._ways[key] = [s] + out[::-1]
                break
            for step in ((came,) if cost[at] == 0 and came else (1, -1, wide, -wide)):       # straight over a ford
                q = at + step
                if not 0 <= q < len(cost) or (abs(step) == 1 and q // wide != at // wide) or cost[q] < 0:
                    continue
                n = best[at] + (cost[q] or 1.5) + (0.05 if came and step != came else 0)
                if n < best.get(q, 1e18):
                    best[q], back[q] = n, at
                    heapq.heappush(heap, (n + abs(q % wide - gx) + abs(q // wide - gy), q, step))
        return self._ways[key]

    def roads(self, box) -> List[Tuple[int, List[Tuple[int, int]]]]:
        """(level, tiles) of every stretch of road in the regions of a box."""
        level = self._lands()
        if not level:
            return []
        keys = self.w._land_keys()[::-1]
        out = []
        for r in np.unique(keys[box[1]:box[3], box[0]:box[2]]).tolist():
            if r not in level:
                continue
            ways = [self.way(r, n) for n in sorted(self._near.get(r, ()))] + [self.way(r, r, p) for p in self._ports.get(r, ())]
            for w in ways:
                w = w if w and w[0] == self._towns.get(r) else w[::-1]
                n = next((i for i, (x, y) in enumerate(w) if int(keys[y, x]) != r), len(w))      # each region pays for its own
                if n > 1:
                    out.append((level[r], w[:n + 1]))
        return out

    def road_tiles(self, box) -> List[Tuple[int, int]]:
        return [(x, y) for _l, w in self.roads(box) for x, y in w if box[0] <= x < box[2] and box[1] <= y < box[3]]

    def draw_roads(self, pen, box, px: int) -> None:
        """Roads on the ground's picture; the best on top."""
        for level, w in sorted(self.roads(box), key=lambda r: r[0]):
            pts = np.array(w, float) + 0.5
            for _ in range(2):                                  # corners cut, so a staircase is a slope
                if len(pts) > 2:
                    a, b = pts[:-1], pts[1:]
                    cut = np.stack([a * 0.75 + b * 0.25, a * 0.25 + b * 0.75], 1).reshape(-1, 2)
                    pts = np.concatenate([pts[:1], cut[1:-1], pts[-1:]])
            line = [((x - box[0]) * px, (box[3] - y) * px) for x, y in pts]
            wide = max(1, round(px * (0.1, 0.13, 0.17)[level]))
            colour = self.road_colour(ROADS[level])
            if wide > 2:
                pen.line(line, fill=tuple(int(c * 0.6) for c in colour), width=wide + max(2, wide // 3), joint="curve")
            pen.line(line, fill=colour, width=wide, joint="curve")

    def road_colour(self, kind: str) -> Tuple[int, int, int]:
        rel = f"terrain/aerial_map/roads/road_{kind}.tga"
        pic = self.lib.picture(f"data/{rel}") if self.m.find(rel) or self.m.find(rel + ".dds") else None
        solid = pic[pic[..., 3] >= 128] if pic is not None else ()
        return tuple(int(c) for c in solid[:, :3].mean(0)) if len(solid) else ROAD_COLOUR[kind]

    def bridges(self, box, relief: float) -> List[v3.Part]:
        """A bridge where a road goes over a ford, as long as the road there."""
        ford, put, out = self._going() if self._lands() else None, {}, []
        for level, w in self.roads(box):
            for i in range(1, len(w) - 1):
                x, y = w[i]
                if ford[y, x] == 0 and box[0] <= x < box[2] and box[1] <= y < box[3]:
                    put[(x, y)] = max(put.get((x, y), (0, 0)), (level, int(w[i - 1][1] == w[i + 1][1])))
        for (x, y), (level, along) in put.items():
            part = self.w.model(f"{AERIAL}/bridges/bridge_{ROADS[level]}.cas")
            if part is not None:
                at = np.array([[x + 0.5, self.w.height(x + 0.5, y + 0.5) * relief, y + 0.5]])
                out.append(many(part, at, np.array([np.pi / 2 * along])))
        return out

    # -- people --------------------------------------------------------------------------------------
    def people(self) -> List[Person]:
        """Everybody descr_strat.txt puts on the map, but those inside a settlement or fort."""
        if self._people is None:
            st = self.w.doc.strat
            looks = strat_looks(self.lib)
            inside = {(q.x, q.y) for q in self.w.places() if q.kind in ("settlement", "fort")}
            self._people = []
            for c in st.characters() if st else ():
                kind = c.kind.strip().lower()
                ms = looks.get((kind, c.faction.lower())) or looks.get((kind, "all")) or []
                if (c.x, c.y) in inside or not ms:
                    continue
                said = {w.strip().lower() for w in st.doc.lines[c.line].split(";")[0].split(",")}
                n = len(ms) - 1 if "leader" in said else 1 if "heir" in said else 0
                self._people.append(Person(kind, c.name, c.faction, c.x, c.y, ms[min(n, len(ms) - 1)]))
        return self._people

    def body(self, model: str, faction: str) -> Optional[v3.Part]:
        key = (model.lower(), faction.lower())
        if key not in self._bodies:
            self._bodies[key] = None
            try:
                self._bodies[key] = strat_part(self.lib, model, faction)
            except (ValueError, OSError, casgeo.GeoError) as e:
                self.note(str(e))
        return self._bodies[key]

    def characters(self, box, relief: float) -> List[v3.Part]:
        out = []
        for c in self.people():
            if box[0] <= c.x < box[2] and box[1] <= c.y < box[3]:
                part = self.body(c.model, c.faction)
                if part is not None:
                    at = np.array([[c.x + 0.5, self.w.height(c.x + 0.5, c.y + 0.5) * relief, c.y + 0.5]])
                    out.append(many(part, at, np.array([np.pi])))
        return out


def _turned(e, n, quarters: int):
    """East and north after quarter turns to the left."""
    for _ in range(quarters % 4):
        e, n = -n, e
    return e, n


def strat_looks(lib) -> Dict[Tuple[str, str], List[str]]:
    """descr_character.txt: (kind of character, faction) -> its models on the campaign map"""
    if not hasattr(lib, "strat_looks"):
        looks: Dict[Tuple[str, str], List[str]] = {}
        p, kind, fac = lib.m.find("descr_character.txt"), "", ""
        for raw in TextDoc.read(p).lines if p else ():
            w = raw.split(";")[0].split()
            if len(w) < 2:
                continue
            k = w[0].lower()
            if k == "type":
                kind, fac = " ".join(w[1:]).lower(), ""
            elif k == "faction":
                fac = w[1].lower()
            elif k == "strat_model":
                looks.setdefault((kind, fac), []).append(w[1])
        lib.strat_looks = looks
    return lib.strat_looks


def strat_models(lib) -> dict:
    """descr_model_strat.txt by name, read once."""
    if not hasattr(lib, "strat_models"):
        from ..anim import strat
        p = lib.m.find(strat.FILE)
        lib.strat_models = {x.name.lower(): x for x in strat.read(p).models} if p else {}
    return lib.strat_models


def strat_part(lib, model: str, faction: str = "") -> v3.Part:
    """A campaign map character or ship by its name in descr_model_strat.txt, standing, in a faction's picture."""
    sm = strat_models(lib).get(model.lower())
    if sm is None:
        raise ValueError(f"descr_model_strat.txt has no {model}")
    files = [f for f in sm.models if not f.kind.startswith("shadow") and f.path.lower().endswith(".cas")]
    if not files:
        raise ValueError(f"{model} names no .cas model")
    f = next((x for x in files if x.faction.lower() == faction.lower()), files[0])
    pics = {}
    for text, _line in sm.textures:
        w = text.replace(",", " ").split()
        if w:
            pics.setdefault(w[0].lower() if len(w) > 1 else "", w[-1])
    a = lib.mesh(f.path)
    objs = casgeo.objects(a)
    v, t = (np.array(x) for x in casgeo.posed(a))
    v, t = v.astype(float).reshape(-1, 3), t.astype(int).reshape(-1, 3)
    clip = lib.skeletons.standing(sm.skeletons[0]) if sm.skeletons and any(o.kind == "flexi" for o in objs) else None
    if clip is not None:
        bones, worlds = clip
        node = [bones.get(n.name.lower(), -1) for n in a.nodes]
        start = 0
        for o in objs:
            k = len(o.positions)
            if o.kind == "flexi":
                b = np.array([node[i] for i in o.vert_node], int)
                on = b >= 0
                q = np.concatenate([np.array(o.positions, float) * sm.scale, np.ones((k, 1))], 1)
                v[start:start + k][on] = np.einsum("nij,nj->ni", worlds[b[on]], q[on])[:, :3]
            start += k
    uv = np.array([q for o in objs for q in (o.uvs or [(0.0, 0.0)] * len(o.positions))], float).reshape(-1, 2)
    pic = lib.picture(pics.get(faction.lower()) or next(iter(pics.values()), None))
    return v3.Part(v, uv, t, np.zeros(len(t), int), [pic], np.unique(t))
