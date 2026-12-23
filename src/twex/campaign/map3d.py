"""The campaign map in 3D: the ground from its heights, ground types and climates, with the models that stand on it.

Facts it rests on: a tile is one unit wide; map_heights has a point for every tile corner, side and middle; a height is
drawn at 0.0006 of itself in Medieval II and 0.0003 in Rome; a port's dock stands on the sea tile it faces, and both turn
with it. What the game puts over this ground (rock, trees, roads, people) is in scenery.py.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..anim import view3d as v3
from ..formats.text import TextDoc
from ..studio.game import vocab

HEIGHT = {"m2ex": 0.0006, "rex": 0.0003}
SEA = {"sea_shallow": (74, 122, 142), "sea_deep": (44, 86, 116), "ocean": (28, 60, 94), "impassable_sea": (24, 48, 78)}
RIVER = (70, 116, 138)
COLOURS = ("land", "regions", "owners")
REPEAT = 8                      # tiles one ground picture covers
MODELS_UP_TO = 130              # tiles across; wider than this places are pins
CITY = ("village", "town", "large_town", "city", "large_city", "huge_city")
CASTLE = ("moot_and_bailey", "wooden_castle", "castle", "fortress", "citadel")
PORTS = {"port": 1, "shipwright": 2, "dockyard": 3, "naval_drydock": 4}
PIN = {"settlement": (236, 214, 120), "port": (120, 200, 236), "fort": (214, 120, 90), "watchtower": (220, 220, 220),
       "resource": (150, 210, 120)}
KINDS = tuple(PIN)
EXTRAS = ("mountains", "trees", "roads", "characters")
SEASONS = ("summer", "winter")
TREES_UP_TO = 90                # tiles across; wider than this the ground is only darker where forests are


@dataclass
class Place:
    """Something on the map with a model of its own kind: where it stands, and what the game draws there."""
    kind: str                   # settlement, port, fort, watchtower or resource
    x: int                      # the game's coordinates: 0, 0 is the south west
    y: int
    name: str = ""              # region, or a resource's or fort's type
    town: str = ""              # the settlement's name
    owner: str = ""
    models: Tuple[str, ...] = ()        # its model; with a fort's walls or a port's dock second
    turn: float = 0.0
    dock: Tuple[int, int] = (0, 0)      # which way the dock is


def cultures(m) -> Dict[str, dict]:
    """culture -> {level: model, fort, fort_wall, fishing_village, watchtower: model, port_land, port_sea: [models]}"""
    out: Dict[str, dict] = {}
    p = m.find("descr_cultures.txt")
    cur, level = None, ""
    for raw in TextDoc.read(p).lines if p else ():
        w = raw.split(";")[0].replace(",", " ").split()
        if not w:
            continue
        k = w[0].lower()
        if k == "culture" and len(w) > 1:
            cur = out.setdefault(w[1].lower(), {"port_land": [], "port_sea": []})
        elif cur is None:
            continue
        elif k in CITY + CASTLE and len(w) == 1:
            level = k
        elif k == "normal" and len(w) > 1:
            cur[level] = w[1]
        elif k in ("fort", "fort_wall", "fishing_village", "watchtower") and len(w) > 1:
            cur[k] = w[1]
        elif k in ("port_land", "port_sea") and len(w) > 1:
            cur[k].append(w[1])
    return out


def resources(m) -> Dict[str, str]:
    """resource -> its model"""
    out, cur = {}, ""
    p = m.find("descr_sm_resources.txt")
    for raw in TextDoc.read(p).lines if p else ():
        w = raw.split(";")[0].split()
        if len(w) > 1 and w[0].lower() == "type":
            cur = w[1].lower()
        elif len(w) > 1 and w[0].lower() == "item" and cur:
            out.setdefault(cur, w[1])
    return out


def ground_pictures(m, winter: bool = False) -> Dict[str, Dict[str, str]]:
    """climate -> {ground type: its picture}, the summer one where there is none for winter"""
    out: Dict[str, Dict[str, str]] = {}
    p = m.find("descr_aerial_map_ground_types.txt")
    cur = None
    for raw in TextDoc.read(p).lines if p else ():
        w = raw.split(";")[0].split()
        if len(w) > 1 and w[0].lower() == "climate":
            cur = out.setdefault(w[1].lower(), {})
        elif len(w) > 1 and cur is not None:
            cur[w[0].lower()] = w[2] if winter and len(w) > 2 else w[1]
    return out


class World:
    """One campaign's map, read once, to be looked at from anywhere."""

    def __init__(self, m, lib, game: str, campaign: Optional[str] = None):
        from ..studio.edit.mapdoc import MapDoc, StudioError
        try:
            self.doc = MapDoc(m.root, campaign or m.default_campaign())
        except StudioError as e:
            raise ValueError(str(e))
        d = self.doc
        self.m, self.lib, self.game = m, lib, game
        self.w, self.h = d.width, d.height
        self.up = HEIGHT.get(game, HEIGHT["m2ex"])
        self.notes: List[str] = list(d.problems)
        if not d.signed_usable() and not d.usable("heights"):
            raise ValueError("the map has no usable map_heights")
        self._places: Optional[List[Place]] = None
        self._tints: Dict[str, np.ndarray] = {}
        self._ground = {s: ground_pictures(m, s == "winter") for s in SEASONS}
        from .scenery import Scenery
        self.scenery = Scenery(self)
        self._tiles: Dict[tuple, np.ndarray] = {}
        self._parts: Dict[str, Optional[v3.Part]] = {}
        self.own: Dict[Tuple[str, int, int], Tuple[str, ...]] = {}      # kind and tile -> its own models (places.dress)
        self.over: list = []                                            # models drawn over a place, or alone

    # -- heights ---------------------------------------------------------------------------------
    def heights(self, i0: int, j0: int, i1: int, j1: int, step: int = 1) -> np.ndarray:
        """Heights in tiles at the half-tile points i0..i1 (from the west) and j0..j1 (from the south), below 0 for
        water; points off the map are the nearest on it."""
        i = np.clip(np.arange(i0, i1 + 1, step), 0, 2 * self.w)
        j = np.clip(np.arange(j0, j1 + 1, step), 0, 2 * self.h)
        if self.doc.signed_usable():
            return self.doc.signed.samples[np.ix_(j, i)].astype(float) * self.up
        a = self.doc.layers["heights"].pixels[np.ix_(2 * self.h - j, i)].astype(float)
        dry = (a[..., 0] == a[..., 1]) & (a[..., 1] == a[..., 2]) & (a[..., 0] > 0)
        return np.where(dry, a[..., 0] / 255 * max(self.doc.terrain.max_land_height, 1.0) * self.up, -0.12)

    def height(self, x: float, z: float) -> float:
        """The ground's height at a point, never below the sea."""
        i, j = 2 * x, 2 * z
        i0, j0 = int(np.floor(i)), int(np.floor(j))
        a = self.heights(i0, j0, i0 + 1, j0 + 1)
        u, v = i - i0, j - j0
        return max(float((a[0, 0] * (1 - u) + a[0, 1] * u) * (1 - v) + (a[1, 0] * (1 - u) + a[1, 1] * u) * v), 0.0)

    # -- what stands on it --------------------------------------------------------------------------
    def places(self) -> List[Place]:
        if self._places is not None:
            return self._places
        d, out = self.doc, []
        cul, res = cultures(self.m), resources(self.m)
        from .models import factions
        of = {f.lower(): c.lower() for f, c in factions(self.m)[1].items()}
        towns = {s.region: s for s in d.strat.settlements()} if d.strat else {}
        first = next(iter(cul.values()), {})

        def looks(region: str) -> dict:
            s = towns.get(region)
            return cul.get(of.get((s.creator or s.faction).lower(), ""), first) if s else first
        for mk in d.markers():
            gx, gy = d.game_xy(mk.x, mk.y)
            reg = mk.region or ""
            s, r = towns.get(reg), d.region_named.get(reg)
            p = Place(mk.kind, gx, gy, reg, d.label(r.settlement) if r else "", s.faction if s else "")
            c = looks(reg)
            if mk.kind == "settlement":
                level = s.level if s else "village"
                if s and "castle" in d.strat.doc.lines[s.start].lower() and level in CITY[:5]:
                    level = CASTLE[CITY.index(level)]
                p.models = (c[level],) if level in c else ()
            else:
                p.turn, p.dock = self._facing(mk.x, mk.y)
                k = max([v for b in (s.buildings if s else []) for n, v in PORTS.items()
                         if b.split()[-1].lower() in (n, f"c_{n}", f"castle_{n}")] or [0])
                land, sea = c.get("port_land") or [], c.get("port_sea") or []
                if k and land:
                    k = min(k, len(land)) - 1
                    p.models = (land[k], *sea[k:k + 1])
                elif c.get("fishing_village"):
                    p.models = (c["fishing_village"],)
            out.append(p)
        for o in d.strat.objects if d.strat else ():
            if o.kind not in ("fort", "watchtower", "resource"):
                continue
            ix, iy = d.image_xy(o.x, o.y)
            r = d.region_at(ix, iy) if d.on_map(ix, iy) else None
            c = looks(r.name) if r else first
            said = o.extra.lower().split()
            if o.kind == "fort":
                c = cul.get(said[1], c) if len(said) > 1 and said[0] == "culture" else c
                ms = tuple(c[k] for k in ("fort", "fort_wall") if k in c)
            else:
                ms = (c["watchtower"],) if o.kind == "watchtower" and "watchtower" in c else (
                    res[o.type.lower()],) if o.type.lower() in res else ()
            out.append(Place(o.kind, o.x, o.y, o.type if o.kind != "watchtower" else "", "", "", ms))
        self._places = out
        return out

    def _facing(self, x: int, y: int) -> Tuple[float, Tuple[int, int]]:
        """The way a port looks: the side with sea that has most sea around it, counted as the game does."""
        d, best, most, count = self.doc, (0, 1), 0, 0
        turn = 180.0
        sides = ((0, 1), (1, 0), (0, -1), (-1, 0))
        for k, (dx, dy) in enumerate(sides):
            nx, ny = x + dx, y - dy
            if not d.on_map(nx, ny) or not d.water[ny, nx]:
                continue
            count += sum(1 for ax, ay in sides if d.on_map(nx + ax, ny - ay) and d.water[ny - ay, nx + ax])
            if count > most:
                best, most, count, turn = (dx, dy), count, 0, 180.0 + 90 * k
        return turn % 360, best

    def find(self, text: str) -> Place:
        """A place from what somebody typed: 'london', 'port:London_Province' or '812,900'."""
        t = text.strip()
        got = re.fullmatch(r"(?:(\w+)\s*:\s*)?(\d+)\s*[, ]\s*(\d+)", t)
        ps = self.places()
        if got:
            x, y = int(got[2]), int(got[3])
            here = [p for p in ps if (p.x, p.y) == (x, y) and got[1] in (None, p.kind)]
            if not here:
                raise ValueError(f"nothing of the kind stands on {x}, {y}: a settlement, port, fort, watchtower or resource")
            return here[0]
        kind, _c, name = t.rpartition(":")
        kind, name = kind.strip().lower() or "settlement", name.strip().lower()
        if kind not in ("settlement", "port"):
            raise ValueError(f"give a {kind} as its tile, for example {kind}:812,900" if kind in KINDS else
                             f"no kind of place {kind}; there are {', '.join(KINDS)}")
        r = [p for p in ps if p.kind == kind and p.name and name in (p.name.lower(), p.town.lower())]
        if not r:
            named = [g for g in self.doc.provinces() if g.settlement.lower() == name]
            r = [p for p in ps if p.kind == kind and named and p.name == named[0].name]
        if not r:
            raise ValueError(f"no {kind} {name}; give the region's or settlement's name, or the tile")
        return r[0]

    # -- the ground's picture ------------------------------------------------------------------------
    def _tile_picture(self, climate: str, ground: str, side: int, season: str = "summer") -> np.ndarray:
        season = season if climate in self.scenery.cold else "summer"
        key = (climate, ground, side, season)
        if key not in self._tiles:
            from PIL import Image
            have = {**self._ground[season].get("default", {}), **self._ground[season].get(climate, {})}
            name = have.get(ground) or have.get("fertility_low")
            pic = self.lib.picture(f"data/terrain/aerial_map/ground_types/{name}") if name else None
            if pic is None:
                sw = vocab.GROUND.get(ground)
                a = np.full((side, side, 3), sw.rgb if sw and ground != "wilderness" else (110, 116, 84), np.float32)
            else:
                a = np.asarray(Image.fromarray(pic).convert("RGB").resize((side, side), Image.BOX), np.float32)
            # brighter, as the game lights it; forests darker, for the trees that aren't drawn
            self._tiles[key] = np.minimum(a * {"forest_dense": 0.85, "forest_sparse": 1.1}.get(ground, 1.35), 255)
        return self._tiles[key]

    def _tint(self, how: str) -> np.ndarray:
        """A colour for every tile, image rows, for the regions or owners."""
        if how not in self._tints:
            d = self.doc
            keys = self._land_keys()
            vals, inv = np.unique(keys, return_inverse=True)
            from ..studio.ui.render import hashed_colour
            from .radar import UNOWNED, colour
            table = np.zeros((len(vals), 3), np.float32)
            own: Dict[str, tuple] = {}
            if how == "owners":
                from ..formats.moddata import parse_sm_factions
                from ..formats.text import read_text
                p = self.m.find("descr_sm_factions.txt")
                for f in parse_sm_factions(read_text(p)) if p else ():
                    own[f.name.lower()] = colour(str(f.fields.get("primary_colour", ""))) or UNOWNED
            for k, v in enumerate(vals):
                r = d.region_of_key.get(int(v))
                table[k] = UNOWNED if r is None else hashed_colour(r.name) if how == "regions" else own.get(
                    (d.owner(r.name) or "").lower(), UNOWNED)
            self._tints[how] = table[inv.reshape(keys.shape)]
        return self._tints[how]

    def _land_keys(self) -> np.ndarray:
        """map_regions as one number a tile, with settlements and ports given to their region."""
        if not hasattr(self, "_keys"):
            k = self.doc.keys.copy()
            for mk in self.doc.markers():
                r = self.doc.region_named.get(mk.region or "")
                if r:
                    k[mk.y, mk.x] = r.key
            self._keys = k
        return self._keys

    def ground(self, x0: int, y0: int, x1: int, y1: int, px: int, colours: str = "land", borders: bool = True,
               rivers: bool = True, roads: bool = False, season: str = "summer") -> np.ndarray:
        """The ground of tiles x0..x1, y0..y1 (the game's, x1 and y1 not included) from above, px pixels a tile, north up."""
        from PIL import Image, ImageDraw, ImageFilter
        d = self.doc
        w, h = (x1 - x0) * px, (y1 - y0) * px
        ax, ay = np.arange(w) + x0 * px, np.arange(h)[::-1] + y0 * px         # pixels from the map's south west
        X, Y = np.meshgrid(ax, ay)
        # which point of the ground layers a pixel takes: moved about a little, so that patches have rough edges
        n1 = np.sin(X * 12.9898 / px * 7 + Y * 78.233 / px * 5) * 43758.5453
        n2 = np.sin(X * 39.346 / px * 5 + Y * 11.135 / px * 7) * 24634.6345
        rough = 0.55
        i = np.clip(np.rint(2 * X / px + rough * ((n1 - np.floor(n1)) * 2 - 1)), 0, 2 * self.w).astype(int)
        j = np.clip(np.rint(2 * Y / px + rough * ((n2 - np.floor(n2)) * 2 - 1)), 0, 2 * self.h).astype(int)

        def at(code):
            if not d.usable(code):
                return np.zeros((h, w), int)
            a = d.layers[code].pixels[2 * self.h - j, i].astype(int)
            return (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
        g, c = at("ground_types"), at("climates")
        out = np.zeros((h, w, 3), np.float32)
        ground_of = {s.key: s.code for s in vocab.GROUND_TYPES}
        climate_of = {q.key: q.code.lower() for q in d.climates if q.key is not None}
        side = REPEAT * px
        ty, tx = (-Y - 1) % side, X % side
        pairs, inv = np.unique((g.astype(np.int64) << 24) | c, return_inverse=True)
        inv = inv.reshape(h, w)
        for k, v in enumerate(pairs):
            gr, on = ground_of.get(int(v >> 24), "fertility_low"), inv == k
            if gr in SEA:                                       # land painted as sea: a shore
                gr = "beach"
            out[on] = self._tile_picture(climate_of.get(int(v & 0xFFFFFF), ""), gr, side, season)[ty[on], tx[on]]
        im = Image.fromarray(out.astype(np.uint8)).filter(ImageFilter.GaussianBlur(px / 14))
        out = np.asarray(im, np.float32).copy()
        row, col = np.clip(self.h - 1 - Y // px, 0, self.h - 1), np.clip(X // px, 0, self.w - 1)
        if colours != "land":
            out = out * 0.45 + self._tint(colours)[row, col] * 0.55
        wet = self._smooth_height(X / px, Y / px) <= 0
        sea = np.zeros((h, w, 3), np.float32)
        sea[:] = SEA["sea_shallow"]
        for name, rgb in SEA.items():
            sea[g == vocab.GROUND[name].key] = rgb
        sea = np.asarray(Image.fromarray(sea.astype(np.uint8)).filter(ImageFilter.GaussianBlur(px * 0.8)), np.float32)
        rivers = rivers and d.usable("features")
        if px < 5:                                              # too small for lines: whole pixels
            if rivers:
                on = np.isin(d.tile_keys("features"), [vocab.FEATURE[n].key for n in vocab.RIVER_PARTS])
                out[on[row, col]] = RIVER
            if borders and px > 1:
                k = self._land_keys()[row, col]
                line = np.zeros((h, w), bool)
                line[:, 1:] |= k[:, 1:] != k[:, :-1]
                line[1:] |= k[1:] != k[:-1]
                out[line] = out[line] * 0.4
        im = Image.fromarray(out.astype(np.uint8))
        pen = ImageDraw.Draw(im)
        if rivers and px >= 5:
            self._rivers(pen, x0, y0, x1, y1, px)
        if roads and px >= 3:
            self.scenery.draw_roads(pen, (x0, y0, x1, y1), px)
        if borders and px >= 5:
            self._borders(pen, x0, y0, x1, y1, px)
        out = np.where(wet[..., None], sea, np.asarray(im, np.float32))
        return np.dstack([out, np.full((h, w), 255, np.float32)]).astype(np.uint8)

    def _smooth_height(self, x, y) -> np.ndarray:
        i, j = np.clip(2 * x, 0, 2 * self.w), np.clip(2 * y, 0, 2 * self.h)
        i0, j0 = np.floor(i).astype(int), np.floor(j).astype(int)
        lo_i, lo_j = i0.min(), j0.min()
        a = self.heights(lo_i, lo_j, i0.max() + 1, j0.max() + 1)
        u, v, i0, j0 = i - i0, j - j0, i0 - lo_i, j0 - lo_j
        return (a[j0, i0] * (1 - u) + a[j0, i0 + 1] * u) * (1 - v) + (a[j0 + 1, i0] * (1 - u) + a[j0 + 1, i0 + 1] * u) * v

    def _rivers(self, pen, x0, y0, x1, y1, px) -> None:
        r0, r1, c0, c1 = max(self.h - y1 - 1, 0), min(self.h - y0 + 1, self.h), max(x0 - 1, 0), min(x1 + 1, self.w)
        if r0 >= r1 or c0 >= c1:
            return
        k = self.doc.tile_keys("features", (c0, r0, c1 - 1, r1 - 1))
        on = np.isin(k, [vocab.FEATURE[n].key for n in vocab.RIVER_PARTS])
        wide = max(1, round(px * 0.17))

        def at(r, c):
            return (c + c0 - x0 + 0.5) * px, (y1 - self.h + r + r0 + 0.5) * px
        for r, c in zip(*np.nonzero(on)):
            for dr, dc in ((0, 1), (1, 0)):
                if r + dr < on.shape[0] and c + dc < on.shape[1] and on[r + dr, c + dc]:
                    pen.line([at(r, c), at(r + dr, c + dc)], fill=RIVER, width=wide)
        for r, c in zip(*np.nonzero(k == vocab.FEATURE["river_crossing"].key)):
            x, y = at(r, c)
            q = px * 0.2
            pen.ellipse([x - q, y - q, x + q, y + q], fill=(168, 150, 112))

    def _borders(self, pen, x0, y0, x1, y1, px) -> None:
        r0, r1, c0, c1 = max(self.h - y1, 0), min(self.h - y0, self.h), max(x0, 0), min(x1, self.w)
        if r0 >= r1 or c0 >= c1:
            return
        k = self._land_keys()[r0:r1, c0:c1]
        wide = max(1, round(px * 0.09))
        ox, oy = (c0 - x0) * px, (y1 - self.h + r0) * px
        for r, c in zip(*np.nonzero(k[:, 1:] != k[:, :-1])):
            pen.line([ox + (c + 1) * px, oy + r * px, ox + (c + 1) * px, oy + (r + 1) * px], fill=(38, 30, 24), width=wide)
        for r, c in zip(*np.nonzero(k[1:] != k[:-1])):
            pen.line([ox + c * px, oy + (r + 1) * px, ox + (c + 1) * px, oy + (r + 1) * px], fill=(38, 30, 24), width=wide)

    # -- the scene ----------------------------------------------------------------------------------
    def terrain(self, x0: int, y0: int, x1: int, y1: int, picture: np.ndarray, points: int, relief: float) -> v3.Part:
        step = 1
        while (2 * (x1 - x0) // step + 1) * (2 * (y1 - y0) // step + 1) > points:
            step *= 2
        i1, j1 = 2 * x0 + (2 * (x1 - x0) + step - 1) // step * step, 2 * y0 + (2 * (y1 - y0) + step - 1) // step * step
        a = np.maximum(self.heights(2 * x0, 2 * y0, i1, j1, step), 0) * relief
        nz, nx = a.shape
        zz, xx = np.meshgrid(2 * y0 + step * np.arange(nz), 2 * x0 + step * np.arange(nx), indexing="ij")
        verts = np.stack([xx / 2, a, zz / 2], -1).reshape(-1, 3)
        uv = np.stack([np.clip((xx / 2 - x0) / (x1 - x0), 0, 0.99999), np.clip((y1 - zz / 2) / (y1 - y0), 0, 0.99999)], -1).reshape(-1, 2)
        k = np.arange(nz * nx).reshape(nz, nx)
        q, r, s, t = (b.reshape(-1) for b in (k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]))
        tris = np.concatenate([np.stack([q, t, s], 1), np.stack([q, s, r], 1)])
        return v3.Part(verts, uv, tris, np.zeros(len(tris), int), [picture], np.unique(tris))

    def model(self, rel: str) -> Optional[v3.Part]:
        if rel not in self._parts:
            from .models import cas_model
            try:
                self._parts[rel] = cas_model(self.lib, rel)
            except (ValueError, OSError) as e:
                self._parts[rel] = None
                if str(e) not in self.notes:
                    self.notes.append(str(e))
        return self._parts[rel]

    def standing(self, p: Place, relief: float = 1.0) -> List[v3.Part]:
        """The models of a place, where they stand."""
        out = []
        for n, rel in enumerate(self.own.get((p.kind, p.x, p.y)) or p.models):
            part = self.model(rel)
            if part is None:
                continue
            x, z = p.x + 0.5, p.y + 0.5
            if n and p.kind == "port":
                x, z = x + p.dock[0], z + p.dock[1]
            a = np.radians(p.turn)
            v = part.verts @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
            out.append(v3.Part(v + (x, self.height(x, z) * relief, z), part.uv, part.tris, part.sheet, part.pictures))
        return out

    def pins(self, kind: str, ps: List[Place], size: float, relief: float) -> v3.Part:
        """A pin for each of these places, as one model."""
        s = size / 2
        one = np.array([[0, 0, 0], [-s, 2 * s, -s], [s, 2 * s, -s], [s, 2 * s, s], [-s, 2 * s, s]])
        t = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [1, 4, 3], [1, 3, 2]])
        at = np.array([(p.x + 0.5, self.height(p.x + 0.5, p.y + 0.5) * relief, p.y + 0.5) for p in ps])
        v = (at[:, None] + one[None]).reshape(-1, 3)
        tris = (t[None] + 5 * np.arange(len(ps))[:, None, None]).reshape(-1, 3)
        colour = np.full((1, 1, 4), (*PIN[kind], 255), np.uint8)
        return v3.Part(v, np.zeros((len(v), 2)), tris, np.zeros(len(tris), int), [colour])


@dataclass
class View:
    """From where the map is looked at: the tile in the middle, how many tiles across, and the direction."""
    x: float
    y: float
    span: float = 40.0
    yaw: float = 0.0            # degrees; 0 has north at the top
    pitch: float = 48.0         # degrees; 90 is straight down
    colours: str = "land"
    borders: bool = True
    rivers: bool = True
    relief: float = 1.0         # how many times the game's height
    kinds: Tuple[str, ...] = KINDS
    extras: Tuple[str, ...] = EXTRAS
    season: str = "summer"

    def camera(self) -> v3.Camera:
        return v3.Camera(180.0 + self.yaw, min(max(self.pitch, 18.0), 89.5))


def middle(world: World, v: View) -> np.ndarray:
    return np.array([v.x + 0.5, world.height(v.x + 0.5, v.y + 0.5) * v.relief, v.y + 0.5])


def under(v: View, right: float, up: float) -> Tuple[float, float]:
    """How far east and north of the middle the level ground is, at a distance in the picture (in tiles)."""
    t = v3.turning(v.camera())
    # the point on the ground whose right and up are these: two equations for east and north
    a = np.array([[t[0, 0], t[0, 2]], [t[1, 0], t[1, 2]]])
    e, n = np.linalg.solve(a, [right, up])
    return float(e), float(n)


def seen(world: World, v: View, width: int, height: int) -> Tuple[int, int, int, int]:
    """The tiles the picture covers: x0, y0, x1, y1, never more than the map."""
    half, tall = v.span / 2, v.span / 2 * height / width
    pts = [under(v, a, b) for a in (-half, half) for b in (-tall, tall)]
    # high ground below the picture reaches into it
    more = 6 * v.relief / np.tan(np.radians(v.camera().pitch)) if v.span > 8 else 2
    far = 1.0 + min(more, v.span / 4)
    xs, ys = [v.x + 0.5 + e for e, _n in pts], [v.y + 0.5 + n for _e, n in pts]
    x0, x1 = int(np.floor(min(xs) - far)), int(np.ceil(max(xs) + far))
    y0, y1 = int(np.floor(min(ys) - far)), int(np.ceil(max(ys) + far))
    x0, y0 = min(max(x0, 0), world.w - 1), min(max(y0, 0), world.h - 1)
    return x0, y0, max(min(x1, world.w), x0 + 1), max(min(y1, world.h), y0 + 1)


def scene(world: World, v: View, width: int, height: int, fine: int = 2) -> List[v3.Part]:
    if v.colours not in COLOURS:
        raise ValueError(f"colours are {', '.join(COLOURS)}")
    if v.season not in SEASONS:
        raise ValueError(f"season is {' or '.join(SEASONS)}")
    box = seen(world, v, width, height)
    tiles = (box[2] - box[0]) * (box[3] - box[1])
    want = width / v.span * (0.6, 1.0, 1.4)[fine]
    px = int(min(max(want, 1), 64, max((6e5, 1e6, 5e6)[fine] / tiles, 1) ** 0.5))
    near = v.span <= MODELS_UP_TO
    pic = world.ground(*box, px, v.colours, v.borders, v.rivers, near and "roads" in v.extras, v.season)
    parts = [world.terrain(*box, pic, (5_000, 20_000, 60_000)[fine], v.relief)]
    here = [p for p in world.places() if p.kind in v.kinds and box[0] <= p.x < box[2] and box[1] <= p.y < box[3]]
    if near:
        sc = world.scenery
        if "mountains" in v.extras:
            parts += sc.mountains(box, v.season, v.relief, pic)
        if "trees" in v.extras and v.span <= TREES_UP_TO:
            parts += sc.trees(box, v.season, v.relief, (30_000, 250_000, 1_500_000)[fine])
        if "roads" in v.extras:
            parts += sc.bridges(box, v.relief)
        if "characters" in v.extras:
            parts += sc.characters(box, v.relief)
        for p in here:
            parts += world.standing(p, v.relief)
        for r in world.over:
            if box[0] <= r.x < box[2] and box[1] <= r.y < box[3] and (r.kind == "scenery" or r.kind in v.kinds):
                on = next((p for p in here if (p.kind, p.x, p.y) == (r.kind, r.x, r.y)), None)
                if on is None and r.kind != "scenery":
                    continue
                parts += world.standing(Place("over", r.x, r.y, models=(r.model,), turn=on.turn if on else 0.0), v.relief)
    else:
        for k in v.kinds:
            ps = [p for p in here if p.kind == k]
            if ps:
                parts.append(world.pins(k, ps, v.span / (90 if k == "settlement" else 160), v.relief))
    return parts


def draw(world: World, v: View, width: int, height: int, fine: int = 2) -> np.ndarray:
    """fine: 0 at half its size, for a view that is being moved; 1 for a window; 2 for a file."""
    if fine:
        return v3.draw(scene(world, v, width, height, fine), width, height, v.camera(), fine,
                       fixed=(middle(world, v), width / v.span))
    w, h = (width + 1) // 2, (height + 1) // 2
    pic = v3.draw(scene(world, v, w, h, 0), w, h, v.camera(), 1, fixed=(middle(world, v), w / v.span))
    return pic.repeat(2, 0).repeat(2, 1)[:height, :width]


def at_picture(world: World, v: View, width: int, height: int, px: float, py: float, near: float = 24.0) -> Optional[Place]:
    """The place drawn nearest a point of the picture, or None."""
    t, s, mid = v3.turning(v.camera()), width / v.span, middle(world, v)
    box, best, far = seen(world, v, width, height), None, max(near, s * 0.8)
    for p in world.places():
        if p.kind in v.kinds and box[0] <= p.x < box[2] and box[1] <= p.y < box[3]:
            x, z = p.x + 0.5, p.y + 0.5
            q = t @ (np.array([x, world.height(x, z) * v.relief + 0.2, z]) - mid)
            gap = float(np.hypot(width / 2 + q[0] * s - px, height / 2 - q[1] * s - py))
            if gap < far - (6 if p.kind == "resource" else 0):
                best, far = p, gap
    return best
