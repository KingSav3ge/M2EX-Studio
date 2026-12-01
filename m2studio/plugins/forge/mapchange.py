"""The Forge's region-map changeset, ``dlva-map-pixel-changeset/1``, both
ways.

**Into the Studio.** A changeset from the hosted Forge's Region map editor
(or its companion) carries the original ``map_regions.tga`` bytes, the two
definition files and up to 1,000 pixel edits from one declared region to
another. The Studio checks it the way the Forge does (hashes, the region
rules, and that the edits re-encode to exactly the changeset's output
bytes) and also that the open mod's files on disk are those originals and
haven't been edited since. The edits then become one undo step on the
regions layer, saved with the Studio's own save.

**Out of the Studio.** Region pixels painted in the Studio (and not saved)
can go the other way, as a changeset the Forge companion accepts: the same
rules, the files from disk, and the output encoded as the Forge encodes it
(uncompressed, the original header and footer kept).

Both ways the protections are the Forge's: city, port, sea and unknown
pixels never change, wasteland (cityless) regions are neither source nor
target, and no region that had pixels can lose its last one.
"""
from __future__ import annotations

import base64
import hashlib
import re
import struct
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from ...formats import tga
from ...game import vocab
from .workspace import ForgeError

SCHEMA = "dlva-map-pixel-changeset/1"
EDITOR_VERSION = "1.0.0"
MAX_MAP = 36 * 1024 * 1024
MAX_TEXT = 2 * 1024 * 1024
MAX_PIXELS = 10_000_000
MAX_EDITS = 1000
FOLDER = re.compile(r"^(?:data/world/maps/base|data/world/maps/campaign/[A-Za-z0-9_-]{1,80})$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
KEYS = {"schema", "editor_version", "scope", "engine", "comparison_baseline", "folder", "sea_colors",
        "map", "regions", "terrain", "edits"}
MAP_KEYS = {"path", "original_bytes", "original_sha256", "original_base64", "output_bytes", "output_sha256"}
TEXT_KEYS = {"path", "bytes", "sha256", "base64"}
FOOTER = b"TRUEVISION-XFILE.\0"


def need(ok, message: str) -> None:
    if not ok:
        raise ForgeError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _b64(value, limit: int) -> bytes:
    need(isinstance(value, str) and len(value) <= (limit * 4) // 3 + 8, "Base64 payload is too large.")
    try:
        return base64.b64decode(value, validate=True)
    except ValueError:
        raise ForgeError("Invalid base64 payload.") from None


def _rgb(value) -> Tuple[int, int, int]:
    need(isinstance(value, list) and len(value) == 3 and
         all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in value),
         "An RGB colour is three integers from 0 to 255.")
    return tuple(value)


# -- the Forge's TGA rules -----------------------------------------------------
@dataclass
class ForgeImage:
    width: int
    height: int
    start: int                     # where the pixels start (18 + image id)
    stride: int
    footer: bool
    top: bool
    rgb: np.ndarray                # (h, w, 3) top row first
    alpha: np.ndarray              # (h, w)
    original: bytes


def decode(data: bytes) -> ForgeImage:
    """The map image, refused when the Forge's editor would refuse it."""
    need(18 <= len(data) <= MAX_MAP, "TGA input must be between 18 bytes and 36 MiB.")
    need(not data[:200].lstrip().startswith(b"version https://git-lfs.github.com/spec/v1"),
         "Git LFS pointer detected. Load actual TGA bytes.")
    id_len, cmap, kind = data[0], data[1], data[2]
    depth, desc = data[16], data[17]
    need(cmap == 0 and data[3:8] == b"\0" * 5, "Colour-mapped TGA images are unsupported.")
    need(kind in (2, 10), "Only uncompressed or RLE true-colour TGA types 2 and 10 are supported.")
    need(depth in (24, 32), "Only 24-bit RGB and 32-bit RGBA TGA are supported.")
    need(desc & 0xC0 == 0 and desc & 0x10 == 0 and
         ((desc & 15) == 0 if depth == 24 else (desc & 15) in (0, 8)),
         "Unsupported TGA attribute/interleave descriptor.")
    w, h = struct.unpack_from("<HH", data, 12)
    need(1 <= w <= 8192 and 1 <= h <= 8192, "TGA sides must be 1 to 8,192 pixels.")
    need(w * h <= MAX_PIXELS, "At most 10,000,000 pixels are supported.")
    footer = data.endswith(FOOTER) and len(data) >= 18 + 26 and data[-26:-18] == b"\0" * 8
    rgb, layout = tga.read(data)
    need(rgb.shape[:2] == (h, w), "The TGA's pixels don't match its size.")
    a = layout.alpha
    alpha = (np.full((h, w), a, np.uint8) if not isinstance(a, np.ndarray) else a.astype(np.uint8)) \
        if depth == 32 else np.full((h, w), 255, np.uint8)
    stride = depth // 8
    start = 18 + id_len
    if kind == 2:
        end = start + w * h * stride
        need(len(data) in (end, end + 26) and (len(data) == end or footer),
             "Unsupported TGA extension/trailer; only simple native TGA files are supported.")
    else:
        need(not layout.tail or (footer and len(layout.tail) == 26),
             "Unsupported TGA extension/trailer; only simple native TGA files are supported.")
    need(start + w * h * stride + (26 if footer else 0) <= MAX_MAP,
         "Uncompressed edited TGA would exceed 36 MiB.")
    return ForgeImage(w, h, start, stride, footer, bool(desc & 0x20), rgb, alpha, bytes(data))


def encode(img: ForgeImage, rgb: np.ndarray) -> bytes:
    """As the Forge writes an edited map: uncompressed (type 2), the
    original header (image id, origin, descriptor) and footer kept."""
    head = bytearray(img.original[:img.start])
    head[2] = 2
    rows = rgb if img.top else rgb[::-1]
    if img.stride == 4:
        alpha = img.alpha if img.top else img.alpha[::-1]
        body = np.dstack([rows[..., 2], rows[..., 1], rows[..., 0], alpha])
    else:
        body = rows[..., ::-1]
    out = bytes(head) + np.ascontiguousarray(body, dtype=np.uint8).tobytes()
    if img.footer:
        out += img.original[-26:]
    return out


# -- checks against the open map ---------------------------------------------------
@dataclass
class PixelPlan:
    idx: np.ndarray                 # flat pixel indices, row order
    after: np.ndarray               # (n, 3)
    rows: List[Tuple[int, int, str, str]]    # x, y, from province, to province
    baseline: str = ""
    engine: str = ""


def _map_rel(doc) -> str:
    return doc.mod.rel(doc.map_dir)


def _disk(doc, name: str) -> Tuple[str, Optional[bytes]]:
    path = doc.mod.map_file(doc.map_dir, name)
    return doc.mod.rel(path), (path.read_bytes() if path.is_file() else None)


def _rules(doc, keys: np.ndarray, edits: List[Tuple[int, int, Tuple, Tuple]]) -> List[Tuple[int, int, str, str]]:
    """The Forge's protections, against the map as it was (``keys``)."""
    regions = doc.regions_file.by_key()
    counts: Dict[int, int] = {}
    present = {}
    rows = []
    for x, y, before, after in edits:
        bk, ak = vocab.pack(before), vocab.pack(after)
        need(bk != ak, f"({x}, {y}): the target must be a different region.")
        need(int(keys[y, x]) == bk, f"({x}, {y}): the pixel's colour isn't {before}.")
        src, dst = regions.get(bk), regions.get(ak)
        need(src is not None, f"({x}, {y}): city, port, sea and unknown pixels are protected.")
        need(dst is not None, f"({x}, {y}): {after} is not a declared region's colour.")
        need(not src.wasteland and not dst.wasteland,
             f"({x}, {y}): wasteland (cityless) regions are protected as both source and target.")
        for k in (bk, ak):
            if k not in counts:
                counts[k] = present[k] = int(np.count_nonzero(keys == k))
        counts[bk] -= 1
        counts[ak] += 1
        rows.append((x, y, src.name, dst.name))
    for k, before in present.items():
        need(before == 0 or counts[k] > 0,
             f"{regions[k].name} would lose its last pixel; the Forge refuses that.")
    return rows


def read_change(change: dict) -> dict:
    need(isinstance(change, dict) and set(change) == KEYS, "Invalid map changeset fields.")
    need(change["schema"] == SCHEMA and change["editor_version"] == EDITOR_VERSION
         and change["scope"] == "selected-region-map", "Unsupported map changeset schema/scope.")
    need(change["engine"] in ("M2TW", "M2EX"), "Select M2TW or M2EX; RTW map editing is not supported.")
    need(isinstance(change["comparison_baseline"], str) and COMMIT.match(change["comparison_baseline"]),
         "The changeset has no 40-character comparison commit.")
    need(isinstance(change["folder"], str) and FOLDER.match(change["folder"]),
         "The changeset doesn't name a canonical base-map or campaign-map folder.")
    sea = change["sea_colors"]
    need(isinstance(sea, list) and 1 <= len(sea) <= 32, "Declare 1 to 32 sea colours.")
    keys = [vocab.pack(_rgb(c)) for c in sea]
    need(len(set(keys)) == len(keys) and all(k not in (0, 0xFFFFFF) for k in keys),
         "Sea colours must be unique and can't be the city or port marker colours.")
    m = change["map"]
    need(isinstance(m, dict) and set(m) == MAP_KEYS, "Invalid map file fields.")
    for name in ("regions", "terrain"):
        need(isinstance(change[name], dict) and set(change[name]) == TEXT_KEYS, f"Invalid {name} file fields.")
    folder = change["folder"]
    need(m["path"] == folder + "/map_regions.tga" and change["regions"]["path"] == folder + "/descr_regions.txt"
         and change["terrain"]["path"] == folder + "/descr_terrain.txt", "Map bundle paths mismatch.")
    before = _b64(m["original_base64"], MAX_MAP)
    regions = _b64(change["regions"]["base64"], MAX_TEXT)
    terrain = _b64(change["terrain"]["base64"], MAX_TEXT)
    need(isinstance(m["output_sha256"], str) and SHA.match(m["output_sha256"]), "Invalid output SHA-256.")
    need(m["original_bytes"] == len(before) and change["regions"]["bytes"] == len(regions)
         and change["terrain"]["bytes"] == len(terrain) and sha(before) == m["original_sha256"]
         and sha(regions) == change["regions"]["sha256"] and sha(terrain) == change["terrain"]["sha256"],
         "Map bundle size or SHA-256 mismatch.")
    edits = change["edits"]
    need(isinstance(edits, list) and 1 <= len(edits) <= MAX_EDITS, "A map changeset needs 1 to 1,000 pixel edits.")
    out = []
    for e in edits:
        need(isinstance(e, dict) and set(e) == {"x", "y", "before_rgb", "after_rgb"}, "Invalid pixel edit fields.")
        need(all(isinstance(e[k], int) and not isinstance(e[k], bool) for k in ("x", "y")), "Pixel x and y are integers.")
        out.append((e["x"], e["y"], _rgb(e["before_rgb"]), _rgb(e["after_rgb"])))
    return {"before": before, "regions": regions, "terrain": terrain, "edits": out, "sea": keys}


def check_import(doc, change: dict) -> PixelPlan:
    """Is ``change`` a valid Forge map changeset for the map open in
    ``doc``, as it is on disk? Returns the edits to make."""
    c = read_change(change)
    need(change["folder"] == _map_rel(doc),
         f"The changeset is for {change['folder']}; the open map is {_map_rel(doc)}.")
    layer = doc.layers["regions"]
    need(not layer.dirty, "The regions layer has unsaved changes. Save or undo them first, so the "
                          "changeset is checked against the map it was made from.")
    for name in ("regions", "terrain"):
        need(not doc.text_dirty(name), f"descr_{name}.txt has unsaved changes. Save or undo them first.")
    rel, disk = _disk(doc, "map_regions.tga")
    need(disk == c["before"], f"{rel} on disk is not the changeset's original (SHA-256 "
                              f"{sha(disk or b'')[:12]}..., expected {change['map']['original_sha256'][:12]}...).")
    for name, key in (("descr_regions.txt", "regions"), ("descr_terrain.txt", "terrain")):
        rel, data = _disk(doc, name)
        need(data == c[key], f"{rel} on disk differs from the copy in the changeset.")
    img = decode(c["before"])
    need((img.width, img.height) == (layer.width, layer.height), "The changeset's map is a different size.")
    need((img.rgb == layer.pixels).all(), "The open regions layer differs from the changeset's original.")
    keys = _pack(img.rgb)
    # the Forge also refuses a map with colours it can't name
    known = set(doc.regions_file.by_key()) | {0, 0xFFFFFF} | set(c["sea"])
    unknown = np.setdiff1d(np.unique(keys), np.array(sorted(known), dtype=keys.dtype))
    need(not len(unknown), f"The map has {len(unknown)} colour(s) that are neither a region, a marker nor a "
                           f"declared sea colour; the Forge holds such a map.")
    last = -1
    for x, y, _b, _a in c["edits"]:
        need(0 <= x < img.width and 0 <= y < img.height, f"({x}, {y}) is off the map.")
        i = y * img.width + x
        need(i > last, "Pixel edits must be unique and in row order.")
        last = i
    rows = _rules(doc, keys, c["edits"])
    new = img.rgb.copy()
    for x, y, _b, a in c["edits"]:
        new[y, x] = a
    out = encode(img, new)
    need(len(out) == change["map"]["output_bytes"] and sha(out) == change["map"]["output_sha256"],
         "The edits don't re-encode to the changeset's output bytes; it holds something besides those edits.")
    idx = np.array([y * img.width + x for x, y, _b, _a in c["edits"]], dtype=np.int64)
    after = np.array([a for _x, _y, _b, a in c["edits"]], dtype=np.uint8)
    return PixelPlan(idx, after, rows, change["comparison_baseline"], change["engine"])


def apply_import(doc, plan: PixelPlan) -> int:
    """The edits as one undo step on the regions layer."""
    with doc.step(f"Forge map changeset ({len(plan.idx)} pixels)"):
        return doc.put("regions", plan.idx, plan.after)


def _pack(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 0].astype(np.int64) << 16) | (rgb[..., 1].astype(np.int64) << 8) | rgb[..., 2].astype(np.int64)


def export(doc, baseline: str, engine: str = "M2EX") -> dict:
    """The open map's unsaved region pixels as a Forge map changeset."""
    need(engine in ("M2TW", "M2EX"), "Engine is M2TW or M2EX.")
    need(isinstance(baseline, str) and COMMIT.match(baseline),
         "Give the 40-character commit of the source this map comes from.")
    folder = _map_rel(doc)
    need(FOLDER.match(folder), f"{folder} is not a canonical base-map or campaign-map folder.")
    for name in ("regions", "terrain"):
        need(not doc.text_dirty(name), f"descr_{name}.txt has unsaved changes; the Forge checks the edits "
                                       f"against the files on disk. Save them first.")
    rel, before = _disk(doc, "map_regions.tga")
    need(before is not None and rel == folder + "/map_regions.tga",
         "This campaign reads its regions from another folder; export from that map.")
    _r, regions = _disk(doc, "descr_regions.txt")
    _t, terrain = _disk(doc, "descr_terrain.txt")
    need(regions is not None and terrain is not None, "The map's definition files are missing.")
    need(len(regions) <= MAX_TEXT and len(terrain) <= MAX_TEXT, "Definition files over 2 MiB can't go to the Forge.")
    img = decode(before)
    cur = doc.layers["regions"].pixels
    need(cur.shape == img.rgb.shape, "The regions layer has been resized; the Forge can't take that.")
    mask = (cur != img.rgb).any(axis=2)
    flat = np.flatnonzero(mask)
    need(len(flat), "No region pixels have been painted since the last save.")
    need(len(flat) <= MAX_EDITS, f"{len(flat)} pixels changed; a Forge changeset holds at most {MAX_EDITS}.")
    keys = _pack(img.rgb)
    edits = []
    for i in flat:
        y, x = divmod(int(i), img.width)
        edits.append((x, y, tuple(int(v) for v in img.rgb[y, x]), tuple(int(v) for v in cur[y, x])))
    _rules(doc, keys, edits)
    declared = set(doc.regions_file.by_key()) | {0, 0xFFFFFF}
    sea = [int(k) for k in np.unique(keys) if int(k) not in declared]
    need(1 <= len(sea) <= 32, f"The map has {len(sea)} colours that are neither a region nor a marker; the "
                              f"Forge takes 1 to 32 sea colours.")
    out = encode(img, cur)
    need(len(out) <= MAX_MAP, "The uncompressed edited map would exceed 36 MiB.")
    b64 = lambda d: base64.b64encode(d).decode("ascii")       # noqa: E731
    return {"schema": SCHEMA, "editor_version": EDITOR_VERSION, "scope": "selected-region-map",
            "engine": engine, "comparison_baseline": baseline, "folder": folder,
            "sea_colors": [list(vocab.unpack(k)) for k in sea],
            "map": {"path": folder + "/map_regions.tga", "original_bytes": len(before),
                    "original_sha256": sha(before), "original_base64": b64(before),
                    "output_bytes": len(out), "output_sha256": sha(out)},
            "regions": {"path": folder + "/descr_regions.txt", "bytes": len(regions),
                        "sha256": sha(regions), "base64": b64(regions)},
            "terrain": {"path": folder + "/descr_terrain.txt", "bytes": len(terrain),
                        "sha256": sha(terrain), "base64": b64(terrain)},
            "edits": [{"x": x, "y": y, "before_rgb": list(b), "after_rgb": list(a)} for x, y, b, a in edits]}
