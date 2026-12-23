"""An open mod: its map layers in memory, its text files, and the undo stack.

Everything that changes the map goes through :meth:`MapDoc.put` (pixels),
:meth:`MapDoc.put_signed` (map_heights.hgt samples) or :meth:`MapDoc.edit_text`
(a text file). Both record what they did on the
current undo step, keep the derived tables (region colours per tile, which
tiles are water) up to date for the pixels they touched, and tell listeners
which tiles changed so the window can redraw just those.

Signed heights: when the map folder (or, for a campaign map, the base) has a
map_heights.hgt, that file is the height layer the game uses and the Studio
edits it instead of map_heights.tga - "signed mode". The TGA is still read,
for the water table and older tools, but nothing may write it: ``put`` on
"heights" is refused. A HGT that can't be read is reported as a problem and
keeps signed mode on, so nothing falls back to editing the TGA.
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

import numpy as np

from ..formats import hgt, tga
from ..formats.text import TextDoc
from ..game import vocab
from ..game.names import LOOKUP_NAME, NAMES_REL, LookupFile, NamesFile
from ..game.regions import Region, RegionsFile
from ..game.strat import StratFile
from ..game.terrain import LAYER, LAYERS, Terrain, layer_size, tile_view

BASE_REL = Path("world/maps/base")
CAMPAIGN_REL = Path("world/maps/campaign")
RWM_NAME = "map.rwm"
HGT_NAME = "map_heights.hgt"
SIGNED_REFUSAL = ("This map's heights are map_heights.hgt (signed heights). "
                  "map_heights.tga is left alone so the game keeps using the signed file; "
                  "use the signed height brushes instead.")


class StudioError(Exception):
    """Something the person asked for that can't be done, said plainly."""


# ---------------------------------------------------------------------------
# finding a mod's files

class ModFolder:
    """Where a mod's map files are. Accepts the mod folder (the one holding
    ``data``) or the ``data`` folder itself."""

    def __init__(self, path):
        p = Path(path).expanduser().resolve()
        if p.name.lower() == "data" and (p / "world").is_dir():
            p = p.parent
        self.root = p
        self.data = p / "data"
        self.base = self.data / BASE_REL
        if not (self.base / "map_regions.tga").is_file():
            raise StudioError(f"{p} has no data/world/maps/base/map_regions.tga - "
                              f"open a mod folder (the one with data inside it).")

    def campaigns(self) -> List[str]:
        d = self.data / CAMPAIGN_REL
        if not d.is_dir():
            return []
        found = sorted(c.name for c in d.iterdir() if (c / "descr_strat.txt").is_file())
        if "imperial_campaign" in found:
            found.remove("imperial_campaign")
            found.insert(0, "imperial_campaign")
        own = d / "custom"                           # the campaigns the menu lists as custom ones
        if own.is_dir():
            found += sorted(f"custom/{c.name}" for c in own.iterdir() if (c / "descr_strat.txt").is_file())
        return found

    def campaign_dir(self, campaign: str) -> Path:
        return self.data / CAMPAIGN_REL / campaign

    def map_dir(self, campaign: str) -> Path:
        """Where ``campaign``'s map is: its own folder when that holds
        map_regions.tga and descr_terrain.txt (the engine reads a campaign's
        own map files before the base's), else the base map."""
        if campaign:
            c = self.campaign_dir(campaign)
            if (c / "map_regions.tga").is_file() and (c / "descr_terrain.txt").is_file():
                return c
        return self.base

    def map_file(self, map_dir: Path, name: str) -> Path:
        """Which file the game reads for ``name``: the map folder's own, else
        (for a campaign map) the base's."""
        own = map_dir / name
        if own.is_file() or map_dir == self.base:
            return own
        return self.base / name

    def sharing(self, campaign: str) -> List[str]:
        """The campaigns drawn on the same map as ``campaign``."""
        d = self.map_dir(campaign)
        return [c for c in self.campaigns() if self.map_dir(c) == d]

    def rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return str(path)


# ---------------------------------------------------------------------------
# one layer image

@dataclass
class Layer:
    code: str
    path: Path
    pixels: Optional[np.ndarray] = None        # (h, w, 3) uint8, top row first
    layout: Optional[tga.TgaLayout] = None
    problem: str = ""
    dirty: bool = False

    @property
    def spec(self):
        return LAYER[self.code]

    @property
    def present(self) -> bool:
        return self.pixels is not None

    @property
    def flat(self) -> np.ndarray:
        return self.pixels.reshape(-1, 3)

    @property
    def width(self) -> int:
        return self.pixels.shape[1]

    @property
    def height(self) -> int:
        return self.pixels.shape[0]


# ---------------------------------------------------------------------------
# signed heights

@dataclass
class SignedHeights:
    path: Path                      # where a save writes it (the map folder's own)
    source: Path                    # the file that was read
    samples: Optional[np.ndarray] = None   # (2H+1, 2W+1) float32, row 0 = SOUTH edge
    digest: str = ""                # sha256 of the bytes read
    problem: str = ""
    dirty: bool = False

    @property
    def present(self) -> bool:
        return self.samples is not None

    @property
    def usable(self) -> bool:
        return self.present and not self.problem

    @property
    def flat(self) -> np.ndarray:
        return self.samples.reshape(-1)

    def encode(self) -> bytes:
        return hgt.encode(self.samples)


# ---------------------------------------------------------------------------
# undo

@dataclass
class PixelEdit:
    code: str
    idx: np.ndarray                 # flat pixel indices, int64
    before: np.ndarray              # (n, 3) uint8
    after: np.ndarray


@dataclass
class SignedEdit:
    idx: np.ndarray                 # flat sample indices, south-west order, int64
    before: np.ndarray              # (n,) float32
    after: np.ndarray
    code: str = "heights"


@dataclass
class TextEdit:
    name: str                       # key in MapDoc.texts
    before: Tuple[List[str], List[str]]
    after: Tuple[List[str], List[str]]


@dataclass
class Step:
    label: str
    edits: List[object] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def empty(self) -> bool:
        return not self.edits


@dataclass
class Change:
    """What one put / undo / redo changed, for whoever is drawing the map."""
    layers: Set[str] = field(default_factory=set)
    box: Optional[Tuple[int, int, int, int]] = None      # inclusive tile box
    texts: Set[str] = field(default_factory=set)
    markers: bool = False

    def grow(self, x0, y0, x1, y1) -> None:
        if self.box is None:
            self.box = (x0, y0, x1, y1)
        else:
            a, b, c, d = self.box
            self.box = (min(a, x0), min(b, y0), max(c, x1), max(d, y1))

    def merge(self, other: "Change") -> None:
        self.layers |= other.layers
        self.texts |= other.texts
        self.markers |= other.markers
        if other.box:
            self.grow(*other.box)


@dataclass
class Marker:
    kind: str                       # settlement or port
    x: int
    y: int
    region: Optional[str]           # whose it is by the game's neighbour rules


# ---------------------------------------------------------------------------
# the document

class MapDoc:
    UNDO_LIMIT = 200

    def __init__(self, path, campaign: Optional[str] = None):
        self.mod = ModFolder(path)
        self.campaign = campaign if campaign is not None else (self.mod.campaigns() or [""])[0]
        self.listeners: List[Callable[[Change], None]] = []
        self.undo_steps: List[Step] = []
        self.redo_steps: List[Step] = []
        self._open: Optional[Step] = None
        self._open_depth = 0
        self._pending_change: Optional[Change] = None
        self.load()

    # -- loading ---------------------------------------------------------
    def load(self) -> None:
        m = self.mod
        self.map_dir = m.map_dir(self.campaign)
        self.own_map = self.map_dir != m.base
        terrain_path = m.map_file(self.map_dir, "descr_terrain.txt")
        if not terrain_path.is_file():
            raise StudioError("descr_terrain.txt is missing from data/world/maps/base.")
        self.terrain = Terrain.read(terrain_path)
        self.terrain.doc.path = self.map_dir / "descr_terrain.txt"
        if self.terrain.width <= 0 or self.terrain.height <= 0:
            raise StudioError("descr_terrain.txt does not give the map's width and height.")
        self.layers: Dict[str, Layer] = {}
        self.problems: List[str] = []
        for spec in LAYERS:
            path = m.map_file(self.map_dir, spec.file)
            layer = Layer(spec.code, self.map_dir / spec.file)
            if path.is_file():
                try:
                    layer.pixels, layer.layout = tga.read(path)
                except (tga.TgaError, OSError) as exc:
                    layer.problem = f"{spec.file} can't be read: {exc}"
            elif spec.required:
                layer.problem = f"{spec.file} is missing."
            want = layer_size(spec.rule, self.width, self.height)
            if layer.present and want and (layer.width, layer.height) != want:
                layer.problem = (f"{spec.file} is {layer.width} x {layer.height}; "
                                 f"a {self.width} x {self.height} map needs {want[0]} x {want[1]}.")
            if layer.problem:
                self.problems.append(layer.problem)
            self.layers[spec.code] = layer
        if not self.layers["regions"].present or self.layers["regions"].problem:
            raise StudioError(self.layers["regions"].problem or "map_regions.tga can't be read.")
        self.signed: Optional[SignedHeights] = None
        hpath = m.map_file(self.map_dir, HGT_NAME)
        if hpath.is_file():
            sh = SignedHeights(self.map_dir / HGT_NAME, hpath)
            try:
                sh.samples, data = hgt.read(hpath, expect=(2 * self.width + 1, 2 * self.height + 1))
                sh.digest = hashlib.sha256(data).hexdigest()
                del data
            except (hgt.HgtError, OSError) as exc:
                sh.problem = f"{HGT_NAME} can't be used: {exc}"
                self.problems.append(sh.problem)
            self.signed = sh

        self.texts: Dict[str, object] = {}
        rpath = m.map_file(self.map_dir, "descr_regions.txt")
        self.regions_file = RegionsFile.read(rpath) if rpath.is_file() else RegionsFile(TextDoc.new())
        self.regions_file.doc.path = self.map_dir / "descr_regions.txt"
        self.texts["regions"] = self.regions_file
        self.texts["terrain"] = self.terrain
        names_path = m.data / NAMES_REL
        self.names = NamesFile.read(names_path) if names_path.is_file() else NamesFile.empty()
        self.names.doc.path = names_path
        self.texts["names"] = self.names
        self.strat: Optional[StratFile] = None
        self.lookup: Optional[LookupFile] = None
        if self.campaign:
            cdir = m.campaign_dir(self.campaign)
            if (cdir / "descr_strat.txt").is_file():
                self.strat = StratFile.read(cdir / "descr_strat.txt")
                self.texts["strat"] = self.strat
            if (cdir / LOOKUP_NAME).is_file():
                self.lookup = LookupFile.read(cdir / LOOKUP_NAME)
                self.texts["lookup"] = self.lookup
        self.climates = vocab.read_climates(m.data)
        self._disk = {name: self._doc_of(name).encode() for name in self.texts}
        self.undo_steps.clear()
        self.redo_steps.clear()
        self._saved_top = None
        self._saved_lost = False
        self._rebuild()

    def other_strats(self) -> Dict[str, StratFile]:
        """descr_strat.txt of every other campaign that shares this map,
        loaded the first time they're asked for and kept in ``texts`` (as
        ``strat@<campaign>``) so their edits undo and save like the rest."""
        out: Dict[str, StratFile] = {}
        for c in self.mod.sharing(self.campaign):
            if c == self.campaign:
                continue
            key = f"strat@{c}"
            if key not in self.texts:
                path = self.mod.campaign_dir(c) / "descr_strat.txt"
                sf = StratFile.read(path)
                self.texts[key] = sf
                self._disk[key] = sf.doc.encode()
            out[c] = self.texts[key]
        return out

    def other_lookups(self) -> Dict[str, LookupFile]:
        out: Dict[str, LookupFile] = {}
        for c in self.mod.sharing(self.campaign):
            if c == self.campaign:
                continue
            key = f"lookup@{c}"
            path = self.mod.campaign_dir(c) / LOOKUP_NAME
            if key not in self.texts and path.is_file():
                lf = LookupFile.read(path)
                self.texts[key] = lf
                self._disk[key] = lf.doc.encode()
            if key in self.texts:
                out[c] = self.texts[key]
        return out

    def _doc_of(self, name: str) -> TextDoc:
        obj = self.texts[name]
        return obj.text() if isinstance(obj, Terrain) else obj.doc

    def _rebuild(self) -> None:
        """Derived tables, from scratch."""
        reg = self.layers["regions"].pixels.astype(np.int32)
        self.keys = (reg[..., 0] << 16) | (reg[..., 1] << 8) | reg[..., 2]
        self.water = np.zeros((self.height, self.width), dtype=bool)
        self._update_water(None)
        self._index_regions()
        self._sea_key: Optional[int] = None

    def _index_regions(self) -> None:
        self.region_of_key: Dict[int, Region] = self.regions_file.by_key()
        self.region_named: Dict[str, Region] = {r.name: r for r in self.regions_file.regions}

    def _update_water(self, box: Optional[Tuple[int, int, int, int]]) -> None:
        """A tile is water when its heights point is not grey (or is black),
        unless it carries a river crossing."""
        hl, fl = self.layers["heights"], self.layers["features"]
        if not hl.present or hl.problem:
            return
        x0, y0, x1, y1 = box or (0, 0, self.width - 1, self.height - 1)
        hv = tile_view(hl.pixels, "centre", self.width, self.height)[y0:y1 + 1, x0:x1 + 1]
        r, g, b = hv[..., 0], hv[..., 1], hv[..., 2]
        wet = ((r == 0) & (g == 0) & (b == 0)) | (r != g) | (g != b)
        if fl.present and not fl.problem:
            fv = fl.pixels[y0:y1 + 1, x0:x1 + 1]
            crossing = (fv[..., 0] == 0) & (fv[..., 1] == 255) & (fv[..., 2] == 255)
            wet &= ~crossing
        self.water[y0:y1 + 1, x0:x1 + 1] = wet

    # -- size and coordinates ----------------------------------------------
    @property
    def width(self) -> int:
        return self.terrain.width

    @property
    def height(self) -> int:
        return self.terrain.height

    def game_xy(self, x: int, y: int) -> Tuple[int, int]:
        return x, self.height - 1 - y

    def image_xy(self, gx: int, gy: int) -> Tuple[int, int]:
        return gx, self.height - 1 - gy

    def on_map(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def usable(self, code: str) -> bool:
        layer = self.layers.get(code)
        return bool(layer and layer.present and not layer.problem)

    # -- signed heights ----------------------------------------------------
    @property
    def signed_mode(self) -> bool:
        """True when map_heights.hgt is this map's height layer (even if it
        couldn't be read: then heights can't be edited at all)."""
        return self.signed is not None

    def signed_usable(self) -> bool:
        return self.signed is not None and self.signed.usable

    def signed_view(self) -> np.ndarray:
        """The samples with row 0 at the NORTH edge, like an image (a view)."""
        return self.signed.samples[::-1]

    def signed_tiles(self) -> np.ndarray:
        """The sample at each tile's centre, (h, w) float32, image order -
        the point the game reads a tile's height from (as for the TGA)."""
        return tile_view(self.signed_view(), "centre", self.width, self.height)

    def signed_at(self, x: int, y: int) -> float:
        """The signed height at tile (x, y) (image coordinates)."""
        return float(self.signed_view()[2 * y + 1, 2 * x + 1])

    def signed_index(self, px, py) -> np.ndarray:
        """Flat sample index (south-west order) of image-order sample (px, py)."""
        hh, ww = self.signed.samples.shape
        return (hh - 1 - np.asarray(py, dtype=np.int64)) * ww + np.asarray(px, dtype=np.int64)

    def _need_signed(self) -> SignedHeights:
        sh = self.signed
        if sh is None:
            raise StudioError("This map has no map_heights.hgt.")
        if not sh.usable:
            raise StudioError(sh.problem)
        return sh

    def put_signed(self, idx: np.ndarray, values) -> int:
        """Write float32 ``values`` at flat sample indices ``idx`` (south-west
        order: ``width * y + x``, y from the south) of map_heights.hgt. Only
        samples whose bits change are written and recorded."""
        sh = self._need_signed()
        idx = np.asarray(idx, dtype=np.int64).ravel()
        if not len(idx):
            return 0
        vals = np.asarray(values)
        if vals.dtype != np.float32:
            raise StudioError("Signed heights must be given as float32.")
        vals = np.broadcast_to(vals.ravel() if vals.ndim else vals, (len(idx),))
        if not np.isfinite(vals).all():
            raise StudioError("A signed height must be a finite number.")
        if idx.min() < 0 or idx.max() >= sh.samples.size:
            raise StudioError("A signed height edit is off the map.")
        # last write wins for repeated indices, as a plain assignment would
        idx, keep = np.unique(idx[::-1], return_index=True)
        vals = vals[::-1][keep]
        flat = sh.flat
        before = flat[idx].copy()
        diff = before.view(np.uint32) != vals.view(np.uint32)
        if not diff.any():
            return 0
        idx, before, vals = idx[diff], before[diff], np.array(vals[diff], dtype=np.float32)
        flat[idx] = vals
        sh.dirty = True
        self._record(SignedEdit(idx, before, vals))
        self._absorb_signed(idx)
        return int(len(idx))

    def _absorb_signed(self, idx: np.ndarray) -> None:
        hh, ww = self.signed.samples.shape
        px = idx % ww
        py = hh - 1 - idx // ww                 # image row
        # a corner sample is shared by up to four tiles
        tx0 = np.clip((px - 1) // 2, 0, self.width - 1)
        tx1 = np.clip(px // 2, 0, self.width - 1)
        ty0 = np.clip((py - 1) // 2, 0, self.height - 1)
        ty1 = np.clip(py // 2, 0, self.height - 1)
        change = Change({"heights"})
        change.grow(int(tx0.min()), int(ty0.min()), int(tx1.max()), int(ty1.max()))
        self._notify(change)

    # -- reading -----------------------------------------------------------
    def tiles(self, code: str) -> np.ndarray:
        """A layer read one value per tile, (h, w, 3)."""
        layer = self.layers[code]
        return tile_view(layer.pixels, layer.spec.rule, self.width, self.height)

    def tile_keys(self, code: str, box: Optional[Tuple[int, int, int, int]] = None) -> np.ndarray:
        """Packed colours per tile over an inclusive box (whole map if None)."""
        if code == "regions":
            k = self.keys
            return k if box is None else k[box[1]:box[3] + 1, box[0]:box[2] + 1]
        v = self.tiles(code)
        if box is not None:
            v = v[box[1]:box[3] + 1, box[0]:box[2] + 1]
        v = v.astype(np.int32)
        return (v[..., 0] << 16) | (v[..., 1] << 8) | v[..., 2]

    def colour_at(self, code: str, x: int, y: int) -> Tuple[int, int, int]:
        v = self.tiles(code)[y, x]
        return int(v[0]), int(v[1]), int(v[2])

    def region_at(self, x: int, y: int) -> Optional[Region]:
        return self.region_of_key.get(int(self.keys[y, x]))

    def sea_key(self) -> Optional[int]:
        """The regions layer's sea colour: what most water tiles are painted
        that isn't a marker or a province."""
        if self._sea_key is None:
            keys = self.keys[self.water] if self.water.any() else self.keys.ravel()
            vals, counts = np.unique(keys, return_counts=True)
            owned = set(self.region_of_key) | {vocab.SETTLEMENT_KEY, vocab.PORT_KEY}
            best = [(int(c), int(k)) for k, c in zip(vals, counts) if int(k) not in owned]
            if not best and self.water.any():
                vals, counts = np.unique(self.keys, return_counts=True)
                best = [(int(c), int(k)) for k, c in zip(vals, counts) if int(k) not in owned]
            self._sea_key = max(best)[1] if best else -1
        return None if self._sea_key < 0 else self._sea_key

    def water_colours(self) -> Dict[str, Tuple[int, int, int]]:
        """The colour this map paints its sea in on each layer the water tool
        writes: the commonest one among its water tiles."""
        out: Dict[str, Tuple[int, int, int]] = {}
        sk = self.sea_key()
        out["regions"] = vocab.unpack(sk) if sk is not None else (41, 140, 233)
        mask = self.water
        for code, fallback in (("heights", (0, 0, 200)),
                               ("ground_types", vocab.GROUND["sea_shallow"].rgb)):
            if not self.usable(code):
                continue
            if mask.any():
                k = self.tile_keys(code)[mask]
                if code == "ground_types":
                    wet = {vocab.GROUND[c].key for c in vocab.WATER_GROUND}
                    k = k[np.isin(k, list(wet))]
                vals, counts = np.unique(k, return_counts=True)
                out[code] = vocab.unpack(int(vals[np.argmax(counts)])) if len(vals) else fallback
            else:
                out[code] = fallback
        return out

    def markers(self) -> List[Marker]:
        """Every settlement and port pixel, with the province the game gives
        it: a settlement to its first province neighbour north, west, east
        or south; a port by which side faces the sea."""
        out: List[Marker] = []
        h, w = self.height, self.width
        for kind, key in (("settlement", vocab.SETTLEMENT_KEY), ("port", vocab.PORT_KEY)):
            ys, xs = np.nonzero(self.keys == key)
            for x, y in zip(xs.tolist(), ys.tolist()):
                out.append(Marker(kind, x, y, self.marker_owner(kind, x, y)))
        return out

    def marker_owner(self, kind: str, x: int, y: int) -> Optional[str]:
        h, w = self.height, self.width
        if kind == "settlement":
            for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    r = self.region_of_key.get(int(self.keys[ny, nx]))
                    if r:
                        return r.name
            return None
        found = self.dock(x, y)
        if found is None:
            return None
        _side, ox, oy = found
        k = int(self.keys[oy, ox])
        if k == vocab.SETTLEMENT_KEY:
            # the land side is a settlement pixel: the port goes with it
            return self.marker_owner("settlement", ox, oy)
        r = self.region_of_key.get(k)
        return r.name if r else None

    def dock(self, x: int, y: int) -> Optional[Tuple[str, int, int]]:
        """Which side (N, E, S or W) of the port at (x, y) is its dock, and
        the tile on the land side."""
        h, w = self.height, self.width
        # a side is a dock when it is water and the side opposite it is
        # on the map and land; three docks pick the middle one, two pick
        # the more northerly (N, then E, then W), one picks itself
        docks = {}
        for name, dx, dy in (("N", 0, -1), ("W", -1, 0), ("E", 1, 0), ("S", 0, 1)):
            nx, ny, ox, oy = x + dx, y + dy, x - dx, y - dy
            if not (0 <= nx < w and 0 <= ny < h and 0 <= ox < w and 0 <= oy < h):
                continue
            if self.water[ny, nx] and not self.water[oy, ox]:
                docks[name] = (ox, oy)
        if len(docks) in (0, 4):
            return None
        if len(docks) == 3:
            missing = ({"N", "W", "E", "S"} - set(docks)).pop()
            pick = {"W": "E", "N": "S", "E": "W", "S": "N"}[missing]
        elif len(docks) == 2:
            pick = "N" if "N" in docks else ("E" if "E" in docks else "W")
        else:
            pick = next(iter(docks))
        return (pick, *docks[pick])

    def marker_of(self, region: str, kind: str) -> Optional[Tuple[int, int]]:
        """Where ``region``'s settlement (or port) pixel is: the marker
        pixel next to its tiles that the game gives it."""
        r = self.region_named.get(region)
        if r is None:
            return None
        key = vocab.SETTLEMENT_KEY if kind == "settlement" else vocab.PORT_KEY
        mask = self.keys == r.key
        ys, xs = np.nonzero(mask)
        if not len(xs):
            return None
        x0, x1 = max(0, xs.min() - 1), min(self.width - 1, xs.max() + 1)
        y0, y1 = max(0, ys.min() - 1), min(self.height - 1, ys.max() + 1)
        my, mx = np.nonzero(self.keys[y0:y1 + 1, x0:x1 + 1] == key)
        for x, y in zip((mx + x0).tolist(), (my + y0).tolist()):
            if self.marker_owner(kind, x, y) == region:
                return x, y
        return None

    def provinces(self) -> List[Region]:
        return list(self.regions_file.regions)

    def owner(self, region: str) -> Optional[str]:
        return self.strat.owner(region) if self.strat else None

    def label(self, key: str) -> str:
        """A province or settlement's display name, or its key."""
        return self.names.get(key) or key

    # -- writing pixels ----------------------------------------------------
    def put(self, code: str, idx: np.ndarray, values) -> int:
        """Write ``values`` ((n, 3) or one (3,) colour) at flat pixel
        indices ``idx`` of a layer. Only pixels that actually change are
        written and recorded. Returns how many changed."""
        layer = self.layers[code]
        if code == "heights" and self.signed is not None:
            raise StudioError(SIGNED_REFUSAL)
        if not layer.present or layer.problem:
            raise StudioError(layer.problem or f"{layer.spec.file} isn't part of this map.")
        idx = np.asarray(idx, dtype=np.int64).ravel()
        if not len(idx):
            return 0
        vals = np.asarray(values, dtype=np.uint8)
        if vals.ndim == 1:
            vals = np.broadcast_to(vals, (len(idx), 3))
        flat = layer.flat
        before = flat[idx]
        diff = (before != vals).any(axis=1)
        if not diff.any():
            return 0
        idx, before, vals = idx[diff], before[diff], np.array(vals[diff])
        flat[idx] = vals
        layer.dirty = True
        self._record(PixelEdit(code, idx, before, vals))
        self._absorb(code, idx)
        return int(len(idx))

    def put_layer(self, code: str, new: np.ndarray) -> int:
        """Replace a whole layer's pixels with ``new`` (same shape), recording
        only the pixels that change. The fast road for generators: one pass
        to find the changes, no per-pixel bookkeeping beyond the undo."""
        layer = self.layers[code]
        if code == "heights" and self.signed is not None:
            raise StudioError(SIGNED_REFUSAL)
        if not layer.present or layer.problem:
            raise StudioError(layer.problem or f"{layer.spec.file} isn't part of this map.")
        old = layer.pixels
        if new.shape != old.shape:
            raise StudioError(f"{code}: the new layer is the wrong size.")
        d = old != new
        mask = d[..., 0] | d[..., 1] | d[..., 2]
        del d
        idx = np.flatnonzero(mask)
        if not len(idx):
            return 0
        rows = np.flatnonzero(mask.any(axis=1))
        cols = np.flatnonzero(mask.any(axis=0))
        if idx[-1] < 2 ** 31:
            idx = idx.astype(np.int32)
        before = layer.flat[idx]
        after = np.ascontiguousarray(new).reshape(-1, 3)[idx]
        np.copyto(old, new, where=mask[..., None])
        layer.dirty = True
        self._record(PixelEdit(code, idx, before, after))
        self._absorb(code, idx, box=(int(cols[0]), int(rows[0]), int(cols[-1]), int(rows[-1])))
        return int(len(idx))

    def _absorb(self, code: str, idx: np.ndarray, box=None) -> None:
        """Bring derived tables up to date for pixels just written, and note
        the change for listeners. ``box``: the written pixels' bounds
        (x0, y0, x1, y1) when the caller knows them."""
        layer = self.layers[code]
        iw = layer.width
        if box is not None:
            px = np.array([box[0], box[2]])
            py = np.array([box[1], box[3]])
        elif len(idx) > 200_000:
            # a big write: rows from the ends, the full width unless one row
            r0, r1 = int(idx.min()) // iw, int(idx.max()) // iw
            py = np.array([r0, r1])
            px = np.array([0, iw - 1]) if r1 > r0 else np.array([int(idx.min()) % iw, int(idx.max()) % iw])
        else:
            px, py = idx % iw, idx // iw
        rule = layer.spec.rule
        if rule == "tile":
            tx, ty = px, py
        elif rule == "double":
            tx, ty = px // 2, py // 2
        else:
            tx = np.clip((px - 1) // 2, 0, self.width - 1)
            ty = np.clip((py - 1) // 2, 0, self.height - 1)
        x0, x1, y0, y1 = int(tx.min()), int(tx.max()), int(ty.min()), int(ty.max())
        change = Change({code})
        change.grow(x0, y0, x1, y1)
        if code == "regions":
            v = layer.flat[idx].astype(np.int32)
            new_keys = (v[:, 0] << 16) | (v[:, 1] << 8) | v[:, 2]
            old_keys = self.keys.ravel()[idx]
            self.keys.ravel()[idx] = new_keys
            marks = (vocab.SETTLEMENT_KEY, vocab.PORT_KEY)
            if np.isin(new_keys, marks).any() or np.isin(old_keys, marks).any():
                change.markers = True
            self._sea_key = None
        if code in ("heights", "features"):
            self._update_water((x0, y0, x1, y1))
            if code == "heights":
                change.layers.add("water")
            self._sea_key = None
        self._notify(change)

    # -- writing text --------------------------------------------------------
    @contextmanager
    def edit_text(self, *names: str) -> Iterator[None]:
        """Edits to the named text files inside the block are one undoable
        change each, recorded on the current step."""
        before = {n: self._snap(n) for n in names}
        try:
            yield
        finally:
            for n in names:
                after = self._snap(n)
                if after != before[n]:
                    self._record(TextEdit(n, before[n], after))
            self._after_text(set(names))

    def _snap(self, name: str) -> Tuple[List[str], List[str]]:
        doc = self._doc_of(name)
        return list(doc.lines), list(doc.endings)

    def _restore_text(self, name: str, snap) -> None:
        doc = self._doc_of(name)
        doc.lines, doc.endings = list(snap[0]), list(snap[1])
        doc.version += 1
        obj = self.texts[name]
        if isinstance(obj, RegionsFile):
            obj._parse()
        elif isinstance(obj, StratFile):
            obj.parse()
        elif isinstance(obj, Terrain):
            fresh = Terrain.parse(doc)
            for attr in Terrain.FIELDS.values():
                setattr(obj, attr, getattr(fresh, attr))

    def _after_text(self, names: Set[str]) -> None:
        if "regions" in names:
            self._index_regions()
            self._sea_key = None
        self._notify(Change(texts=set(names), markers="regions" in names))

    def text_dirty(self, name: str) -> bool:
        return self._doc_of(name).encode() != self._disk.get(name)

    # -- undo ----------------------------------------------------------------
    @contextmanager
    def step(self, label: str) -> Iterator[Step]:
        """Everything done inside the block is one undo step. Nested steps
        fold into the outermost one. Listeners hear about the whole step's
        changes once, at the end."""
        outer = self._open is None
        if outer:
            self._open = Step(label)
            self._pending_change = Change()
        self._open_depth += 1
        try:
            yield self._open
        except Exception:
            if outer:
                # undo what the failed step did, so a refusal leaves no trace
                st = self._open
                self._open = None
                self._open_depth = 0
                self._replay(st, forward=False, notify=False)
                self._pending_change = None
            raise
        finally:
            if self._open is not None:
                self._open_depth -= 1
        if outer:
            st, ch = self._open, self._pending_change
            self._open = None
            self._open_depth = 0
            self._pending_change = None
            if not st.empty():
                self.undo_steps.append(st)
                self._trim()
                self.redo_steps.clear()
            if ch and (ch.layers or ch.texts or ch.markers):
                self._emit(ch)

    def begin(self, label: str) -> None:
        """Open a step that spans several calls (a mouse drag). Pair with
        :meth:`end`; strokes between them are one undo step."""
        if self._open is not None:
            raise StudioError("A step is already open.")
        self._gesture = self.step(label)
        self._gesture.__enter__()

    def end(self, label: Optional[str] = None) -> Optional[Step]:
        g = getattr(self, "_gesture", None)
        if g is None:
            return None
        st = self._open
        if label and st is not None:
            st.label = label
        self._gesture = None
        g.__exit__(None, None, None)
        return st if st is not None and not st.empty() else None

    def abort(self) -> None:
        """Close a gesture step and take back what it did."""
        g = getattr(self, "_gesture", None)
        if g is None:
            return
        self._gesture = None
        try:
            g.__exit__(StudioError, StudioError("cancelled"), None)
        except StudioError:
            pass

    @property
    def in_gesture(self) -> bool:
        return getattr(self, "_gesture", None) is not None

    def _record(self, edit) -> None:
        if self._open is not None:
            self._open.edits.append(edit)
        else:
            label = f"edit {edit.code}" if isinstance(edit, (PixelEdit, SignedEdit)) else f"edit {edit.name}"
            self.undo_steps.append(Step(label, [edit]))
            self._trim()
            self.redo_steps.clear()

    def _trim(self) -> None:
        drop = self.undo_steps[:-self.UNDO_LIMIT]
        if drop and getattr(self, "_saved_top", None) in [id(s) for s in drop]:
            self._saved_top = None
            self._saved_lost = True
        del self.undo_steps[:-self.UNDO_LIMIT]

    def _notify(self, change: Change) -> None:
        if self._pending_change is not None:
            self._pending_change.merge(change)
        else:
            self._emit(change)

    def _emit(self, change: Change) -> None:
        for fn in list(self.listeners):
            fn(change)

    def can_undo(self) -> bool:
        return bool(self.undo_steps)

    def can_redo(self) -> bool:
        return bool(self.redo_steps)

    def undo(self) -> Optional[Step]:
        if not self.undo_steps:
            return None
        st = self.undo_steps.pop()
        self._replay(st, forward=False)
        self.redo_steps.append(st)
        return st

    def redo(self) -> Optional[Step]:
        if not self.redo_steps:
            return None
        st = self.redo_steps.pop()
        self._replay(st, forward=True)
        self.undo_steps.append(st)
        return st

    def _replay(self, st: Step, forward: bool, notify: bool = True) -> None:
        self._pending_change = Change()
        edits = st.edits if forward else list(reversed(st.edits))
        texts: Set[str] = set()
        for e in edits:
            if isinstance(e, PixelEdit):
                layer = self.layers[e.code]
                layer.flat[e.idx] = e.after if forward else e.before
                layer.dirty = True
                self._absorb(e.code, e.idx)
            elif isinstance(e, SignedEdit):
                sh = self.signed
                sh.flat[e.idx] = e.after if forward else e.before
                sh.dirty = True
                self._absorb_signed(e.idx)
            else:
                self._restore_text(e.name, e.after if forward else e.before)
                texts.add(e.name)
        if texts:
            self._after_text(texts)
        ch, self._pending_change = self._pending_change, None
        if notify and ch:
            self._emit(ch)

    def history_labels(self) -> Tuple[List[str], List[str]]:
        return [s.label for s in self.undo_steps], [s.label for s in self.redo_steps]

    def _top(self) -> Optional[int]:
        return id(self.undo_steps[-1]) if self.undo_steps else None

    def unsaved(self) -> bool:
        """True when the document differs from what was last loaded or
        saved: judged by where the undo history stands (undoing back to the
        saved point counts as saved), and by comparing the text files."""
        dirty = any(l.dirty for l in self.layers.values()) or bool(self.signed and self.signed.dirty)
        if self._top() != getattr(self, "_saved_top", None) and dirty:
            if self._pixels_moved():
                return True
        return any(self.text_dirty(n) for n in self.texts)

    def _pixels_moved(self) -> bool:
        """Whether any pixel differs from the saved state, from the undo
        history alone: the steps since the saved point (or undone past it)."""
        saved = getattr(self, "_saved_top", None)
        ids = [id(s) for s in self.undo_steps]
        if saved is None:
            since = self.undo_steps
            if getattr(self, "_saved_lost", False):
                return True
        elif saved in ids:
            since = self.undo_steps[ids.index(saved) + 1:]
        else:
            # the saved point was undone (it is on the redo stack) or dropped
            return True
        return any(isinstance(e, (PixelEdit, SignedEdit)) for s in since for e in s.edits)

    def mark_saved(self) -> None:
        for layer in self.layers.values():
            layer.dirty = False
        if self.signed is not None:
            self.signed.dirty = False
        self._saved_top = self._top()
        self._saved_lost = False
        self._disk = {name: self._doc_of(name).encode() for name in self.texts}
