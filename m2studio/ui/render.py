"""What the map looks like on screen, computed with numpy (no Qt here).

Two 32-bit images the size of the tile grid are kept: the base view (one
colour per tile) and an overlay with transparency (borders, coast, rivers,
the selected province). After a stroke only the changed box is recomputed,
plus one tile around it, since borders and coast depend on neighbours.
"""
from __future__ import annotations

import hashlib
from typing import Dict, Optional, Tuple

import numpy as np

from ..edit.mapdoc import MapDoc
from ..game import vocab
from ..game.factions import faction_colours

Box = Tuple[int, int, int, int]

SEA_SHOWN = (38, 58, 84)
UNOWNED_SHOWN = (96, 96, 96)
VIEWS = ("political", "regions", "heights", "ground_types", "climates", "features",
         "fog", "trade_routes", "roughness")
VIEW_LABELS = {"political": "Political", "regions": "Regions", "heights": "Heights",
               "ground_types": "Ground types", "climates": "Climates", "features": "Features",
               "fog": "Fog", "trade_routes": "Trade routes", "roughness": "Roughness"}

BORDER = (0, 0, 0, 120)
COAST = (255, 240, 160, 230)
SELECTED = (255, 255, 255, 255)


def _argb(r, g, b, a=255) -> int:
    return (int(a) << 24) | (int(r) << 16) | (int(g) << 8) | int(b)


def hashed_colour(name: str) -> Tuple[int, int, int]:
    h = hashlib.md5(name.encode("utf-8")).digest()
    return 60 + h[0] % 160, 60 + h[1] % 160, 60 + h[2] % 160


#: signed heights: sea from deep to shallow, land from low to high
SIGNED_SEA = ((10, 22, 60), (70, 130, 190))
SIGNED_LAND = ((52, 110, 52), (150, 140, 80), (120, 90, 60), (245, 245, 245))


def signed_colours(values: np.ndarray, min_sea: float, max_land: float) -> np.ndarray:
    """ARGB for signed heights (game units): 0 or below is sea, shaded by
    depth down to ``min_sea``; above 0 is land, green to brown to white up
    to ``max_land``. Pure arithmetic on the values, so the colours on screen
    follow the HGT exactly (no grey-level rounding)."""
    v = np.asarray(values, dtype=np.float64)
    out = np.empty(v.shape, dtype=np.uint32)
    sea = v <= 0
    lo = min(float(min_sea), -1.0)
    hi = max(float(max_land), 1.0)
    rgb = np.empty(v.shape + (3,), dtype=np.float64)
    t = np.clip(v / lo, 0.0, 1.0)                     # 0 at the shore, 1 at min_sea
    deep, shallow = np.array(SIGNED_SEA[0], float), np.array(SIGNED_SEA[1], float)
    rgb[sea] = shallow + (deep - shallow) * t[sea][:, None]
    u = np.clip(v / hi, 0.0, 1.0) * (len(SIGNED_LAND) - 1)
    i = np.minimum(u.astype(np.int64), len(SIGNED_LAND) - 2)
    f = (u - i)[..., None]
    stops = np.array(SIGNED_LAND, dtype=np.float64)
    land_rgb = stops[i] + (stops[i + 1] - stops[i]) * f
    rgb[~sea] = land_rgb[~sea]
    c = np.clip(np.rint(rgb), 0, 255).astype(np.uint32)
    out[...] = np.uint32(0xFF000000) | (c[..., 0] << 16) | (c[..., 1] << 8) | c[..., 2]
    return out


def _touches(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1, constant_values=False)
    return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


class Renderer:
    def __init__(self, doc: MapDoc):
        self.doc = doc
        self.view = "political"
        self.show_borders = True
        self.show_coast = False
        self.show_rivers = False
        self.selected: Optional[str] = None
        h, w = doc.height, doc.width
        self.base = np.zeros((h, w), dtype=np.uint32)
        self.over = np.zeros((h, w), dtype=np.uint32)
        self.faction_rgb = faction_colours(doc.mod.data)
        self._political: Dict[int, int] = {}
        self.refresh_political()

    # -- colour tables ---------------------------------------------------
    def refresh_political(self) -> None:
        """Province colour -> colour of the faction holding it."""
        table: Dict[int, int] = {}
        for r in self.doc.provinces():
            owner = self.doc.owner(r.name)
            if owner:
                rgb = self.faction_rgb.get(owner) or hashed_colour(owner)
            else:
                rgb = UNOWNED_SHOWN
            table[r.key] = _argb(*rgb)
        sk = self.doc.sea_key()
        if sk is not None:
            table[sk] = _argb(*SEA_SHOWN)
        self._political = table

    # -- computing -------------------------------------------------------
    def full(self) -> None:
        self.patch((0, 0, self.doc.width - 1, self.doc.height - 1))

    def patch(self, box: Box) -> Box:
        """Recompute ``box`` (grown by a tile for neighbour-dependent
        overlays); returns the box actually redrawn."""
        d = self.doc
        x0, y0, x1, y1 = box
        x0, y0 = max(0, x0 - 1), max(0, y0 - 1)
        x1, y1 = min(d.width - 1, x1 + 1), min(d.height - 1, y1 + 1)
        self.base[y0:y1 + 1, x0:x1 + 1] = self._base_box((x0, y0, x1, y1))
        self.over[y0:y1 + 1, x0:x1 + 1] = self._over_box((x0, y0, x1, y1))
        return x0, y0, x1, y1

    def _base_box(self, box: Box) -> np.ndarray:
        d = self.doc
        x0, y0, x1, y1 = box
        if self.view == "political":
            keys = d.keys[y0:y1 + 1, x0:x1 + 1]
            vals, inv = np.unique(keys, return_inverse=True)
            unk = _argb(*UNOWNED_SHOWN)
            lut = np.array([self._political.get(int(k), unk) for k in vals], dtype=np.uint32)
            out = lut[inv].reshape(keys.shape)
            # marker tiles take the colour of the province the game gives them
            mk = np.isin(keys, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
            if mk.any():
                for yy, xx in zip(*np.nonzero(mk)):
                    kind = "settlement" if keys[yy, xx] == vocab.SETTLEMENT_KEY else "port"
                    owner = d.marker_owner(kind, int(xx) + x0, int(yy) + y0)
                    r = d.region_named.get(owner) if owner else None
                    out[yy, xx] = self._political.get(r.key, unk) if r else unk
            return out
        code = self.view
        if code == "heights" and d.signed_mode:
            if not d.signed_usable():
                # an unreadable HGT is shown as such, never as the TGA
                return np.full((y1 - y0 + 1, x1 - x0 + 1), _argb(90, 20, 20), dtype=np.uint32)
            v = d.signed_tiles()[y0:y1 + 1, x0:x1 + 1]
            return signed_colours(v, d.terrain.min_sea_height, d.terrain.max_land_height)
        if not d.usable(code):
            return np.full((y1 - y0 + 1, x1 - x0 + 1), _argb(40, 40, 40), dtype=np.uint32)
        v = d.tiles(code)[y0:y1 + 1, x0:x1 + 1].astype(np.uint32)
        return (np.uint32(0xFF000000) | (v[..., 0] << 16) | (v[..., 1] << 8) | v[..., 2])

    def _over_box(self, box: Box) -> np.ndarray:
        d = self.doc
        x0, y0, x1, y1 = box
        hh, ww = y1 - y0 + 1, x1 - x0 + 1
        out = np.zeros((hh, ww), dtype=np.uint32)
        # a one-tile margin so each tile can see its neighbours
        gx0, gy0 = max(0, x0 - 1), max(0, y0 - 1)
        gx1, gy1 = min(d.width - 1, x1 + 1), min(d.height - 1, y1 + 1)
        sl = (slice(y0 - gy0, y0 - gy0 + hh), slice(x0 - gx0, x0 - gx0 + ww))
        keys = d.keys[gy0:gy1 + 1, gx0:gx1 + 1]
        if self.show_borders:
            k = keys
            marks0 = np.isin(k, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
            if marks0.any():
                # a marker pixel is drawn as part of the province it belongs to
                k = k.copy()
                for yy, xx in zip(*np.nonzero(marks0)):
                    kind = "settlement" if k[yy, xx] == vocab.SETTLEMENT_KEY else "port"
                    owner = d.marker_owner(kind, int(xx) + gx0, int(yy) + gy0)
                    r = d.region_named.get(owner) if owner else None
                    if r is not None:
                        k[yy, xx] = r.key
            diff = np.zeros(k.shape, dtype=bool)
            diff[:, 1:] |= k[:, 1:] != k[:, :-1]
            diff[1:, :] |= k[1:, :] != k[:-1, :]
            diff &= ~np.isin(k, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
            out[diff[sl]] = _argb(*BORDER)
        if self.show_coast:
            wet = d.water[gy0:gy1 + 1, gx0:gx1 + 1]
            p = np.pad(wet, 1, constant_values=False)
            touch = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
            coast = (~wet) & touch
            out[coast[sl]] = _argb(*COAST)
        if self.show_rivers and d.usable("features"):
            f = d.tiles("features")[y0:y1 + 1, x0:x1 + 1].astype(np.uint32)
            nonzero = (f != 0).any(axis=2)
            col = (np.uint32(0xFF000000) | (f[..., 0] << 16) | (f[..., 1] << 8) | f[..., 2])
            out[nonzero] = col[nonzero]
        if self.selected and self.selected in d.region_named:
            sk = d.region_named[self.selected].key
            # its own marker pixels count as inside, so they don't get a ring
            inside = (keys == sk) | np.isin(keys, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
            inside &= (keys == sk) | _touches(keys == sk)
            p = np.pad(inside, 1, constant_values=False)
            edge = inside & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])
            out[edge[sl]] = _argb(*SELECTED)
        return out

    def selected_box(self) -> Optional[Box]:
        r = self.doc.region_named.get(self.selected or "")
        if r is None:
            return None
        ys, xs = np.nonzero(self.doc.keys == r.key)
        if not len(xs):
            return None
        return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
