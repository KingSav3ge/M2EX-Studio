"""Whole-map operations: deleting a province, resizing the map, and the
map bundle.

Deleting a province is an ordinary edit of the open document (one undo
step). Resizing changes the size of every layer, which pixel undo can't
express, so it is planned as a save instead: reviewed, backed up, written,
and taken back from History like any save.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import io
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..formats import tga
from ..formats.text import TextDoc
from ..game import vocab
from ..game.strat import StratFile
from ..game.terrain import LAYERS, Terrain, layer_size
from . import paint
from .mapdoc import RWM_NAME, MapDoc, StudioError
from .save import FileChange, SavePlan


# ---------------------------------------------------------------------------
# deleting a province

def neighbours(doc: MapDoc, name: str) -> List[Tuple[str, int]]:
    """Provinces sharing an edge with ``name``, with how many tile edges
    they share, most first."""
    r = doc.region_named.get(name)
    if r is None:
        raise StudioError(f"There's no province called {name}.")
    k = doc.keys
    mine = k == r.key
    counts: Dict[int, int] = {}
    for a, b in ((mine[:, :-1], k[:, 1:]), (mine[:, 1:], k[:, :-1]),
                 (mine[:-1], k[1:]), (mine[1:], k[:-1])):
        vals, n = np.unique(b[a], return_counts=True)
        for v, c in zip(vals.tolist(), n.tolist()):
            counts[v] = counts.get(v, 0) + c
    out = [(doc.region_of_key[v].name, c) for v, c in counts.items()
           if v in doc.region_of_key and v != r.key]
    return sorted(out, key=lambda t: -t[1])


def script_mentions(doc: MapDoc, names: List[str]) -> List[str]:
    """Lines of campaign scripts and events that name any of ``names``,
    as 'file:line: text' (they are listed, never edited)."""
    files = []
    for c in doc.mod.campaigns():
        cdir = doc.mod.campaign_dir(c)
        files += [p for p in cdir.glob("*.txt") if p.name not in (
            "descr_strat.txt", "descr_regions_and_settlement_name_lookup.txt")]
    scripts = doc.mod.data / "scripts"
    if scripts.is_dir():
        files += list(scripts.rglob("*.txt"))
    pat = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b")
    out = []
    for p in files:
        try:
            lines = TextDoc.read(p).lines
        except (OSError, UnicodeError):
            continue
        for i, line in enumerate(lines):
            if pat.search(line) and not line.lstrip().startswith(";"):
                out.append(f"{doc.mod.rel(p)}:{i + 1}: {line.strip()[:120]}")
    return out


def delete_province(doc: MapDoc, name: str, heir: str, keep_port: bool = True) -> paint.Result:
    """Remove ``name`` everywhere the game names it and give its tiles to
    ``heir``, a neighbour. Its settlement pixel goes; its port stays for
    the heir when ``keep_port`` and the heir has none and the game would
    give it to the heir, otherwise it goes too. One undo step."""
    r = doc.region_named.get(name)
    h = doc.region_named.get(heir)
    if r is None or h is None:
        raise StudioError("Choose the province to delete and the one that takes its land.")
    if heir not in dict(neighbours(doc, name)):
        raise StudioError(f"{doc.label(heir)} doesn't share an edge with {doc.label(name)}.")
    res = paint.Result()
    settle = doc.marker_of(name, "settlement")
    port = doc.marker_of(name, "port")
    heir_port = doc.marker_of(heir, "port")
    strats = {doc.campaign: doc.strat} if doc.strat else {}
    strats.update(doc.other_strats())
    lookups = {doc.campaign: doc.lookup} if doc.lookup else {}
    lookups.update(doc.other_lookups())
    keys = ["regions", "names"] + [k for k in doc.texts if k.startswith(("strat", "lookup"))]
    ys, xs = np.nonzero(doc.keys == r.key)
    with doc.step(f"delete province {name}"):
        res.changed = paint._write(doc, "regions", xs.astype(np.int64), ys.astype(np.int64), h.rgb)
        if settle:
            paint._write(doc, "regions", np.array([settle[0]]), np.array([settle[1]]), h.rgb)
        if port:
            kept = False
            if keep_port and heir_port is None and doc.marker_owner("port", *port) == heir:
                kept = True
                res.notes.append(f"Its port at {port[0]},{port[1]} now belongs to {doc.label(heir)}.")
            if not kept:
                paint._write(doc, "regions", np.array([port[0]]), np.array([port[1]]), h.rgb)
                res.notes.append(f"Its port at {port[0]},{port[1]} was removed.")
        with doc.edit_text(*keys):
            index = doc.regions_file.names().index(name)
            doc.regions_file.remove(name)
            for key in (name, r.settlement):
                doc.names.remove(key)
            for c, lf in lookups.items():
                lf.remove([name, r.settlement])
            for c, sf in strats.items():
                s = sf.settlement(name)
                if s:
                    res.notes.append(f"{c}: the settlement held by {s.faction} is gone.")
                    sf.remove_settlement(name)
                sf.remove_region_lines(name)
    later = len(doc.regions_file.regions) - index
    if later:
        res.notes.append(f"The {later} province(s) after it in descr_regions.txt move up one "
                         f"place, so their region numbers drop by one.")
    mentions = script_mentions(doc, [name, r.settlement])
    if mentions:
        res.warnings.append(paint.Warning(
            f"{len(mentions)} script or event line(s) still name it; edit them by hand: "
            + "; ".join(mentions[:5]) + (" ..." if len(mentions) > 5 else "")))
    return res


# ---------------------------------------------------------------------------
# resizing

@dataclass
class ResizePlan:
    plan: SavePlan
    size: Tuple[int, int]
    refused: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _sea_fill(doc: MapDoc) -> Dict[str, Tuple[int, int, int]]:
    """The colour each layer gets in new open sea: what that layer most
    often holds on this map's water tiles."""
    out = dict(doc.water_colours())
    mask = doc.water
    for code in ("climates", "fog", "features", "trade_routes", "roughness"):
        if not doc.usable(code):
            continue
        if code in ("features", "trade_routes", "roughness"):
            out[code] = (0, 0, 0)
            continue
        k = doc.tile_keys(code)[mask] if mask.any() else doc.tile_keys(code).ravel()
        vals, counts = np.unique(k, return_counts=True)
        out[code] = vocab.unpack(int(vals[np.argmax(counts)]))
    return out


def resize_plan(doc: MapDoc, north: int = 0, south: int = 0, west: int = 0,
                east: int = 0) -> ResizePlan:
    """Add (positive) or remove (negative) tiles on each side. Every layer
    is padded with this map's own sea or cropped, descr_terrain.txt gets the
    new size, and every coordinate in every campaign's descr_strat.txt moves
    with the map. Refused (``refused`` filled) if a shrink would cut off a
    settlement, port, resource, fort, watchtower or character."""
    if doc.unsaved():
        raise StudioError("Save or undo your changes first: resizing writes the map files directly.")
    if doc.signed_mode:
        raise StudioError("This map uses signed heights (map_heights.hgt). Resizing would leave that "
                          "file the wrong size, so it is off until it can resize the HGT too.")
    W, H = doc.width, doc.height
    nw, nh = W + west + east, H + north + south
    if nw < 8 or nh < 8:
        raise StudioError(f"A {nw} x {nh} map is too small.")
    if nw > 32767 or nh > 32767:
        raise StudioError(f"A {nw} x {nh} map is larger than a TGA layer can hold.")
    if not any((north, south, west, east)):
        raise StudioError("Every side is 0: nothing to resize.")
    rp = ResizePlan(SavePlan(doc.mod.root, f"resize map to {nw} x {nh}"), (nw, nh))

    # what would fall off
    def kept(x: int, y: int) -> bool:          # image tile coordinates, old map
        return -west <= x < W + east and -north <= y < H + south

    for m in doc.markers():
        if not kept(m.x, m.y):
            rp.refused.append(f"{doc.label(m.region) if m.region else 'A province'}'s {m.kind} at "
                              f"{m.x},{m.y}")
    strats = {doc.campaign: doc.strat} if doc.strat else {}
    strats.update(doc.other_strats())
    for c, sf in strats.items():
        for o in sf.objects:
            x, y = doc.image_xy(o.x, o.y)
            if not kept(x, y):
                rp.refused.append(f"{c}: {o.kind} {o.type} at {o.x},{o.y}".replace("  ", " "))
        for ch in sf.characters():
            x, y = doc.image_xy(ch.x, ch.y)
            if not kept(x, y):
                rp.refused.append(f"{c}: {ch.name} ({ch.faction}) at {ch.x},{ch.y}")
    if rp.refused:
        return rp

    fills = _sea_fill(doc)
    jobs = []
    for spec in LAYERS:
        layer = doc.layers[spec.code]
        if not layer.present or spec.rule == "any":
            continue
        if layer.problem:
            raise StudioError(f"{spec.file} has a problem ({layer.problem}); fix it before resizing.")
        f = 1 if spec.rule == "tile" else 2
        px = layer.pixels
        # crop first (negative sides), then pad (positive sides)
        top, bottom = max(0, -north) * f, max(0, -south) * f
        left, right = max(0, -west) * f, max(0, -east) * f
        px = px[top:px.shape[0] - bottom, left:px.shape[1] - right]
        pads = ((max(0, north) * f, max(0, south) * f), (max(0, west) * f, max(0, east) * f))
        out = np.empty((px.shape[0] + sum(pads[0]), px.shape[1] + sum(pads[1]), 3), np.uint8)
        out[:] = fills.get(spec.code, (0, 0, 0))
        out[pads[0][0]:pads[0][0] + px.shape[0], pads[1][0]:pads[1][0] + px.shape[1]] = px
        want = layer_size(spec.rule, nw, nh)
        assert (out.shape[1], out.shape[0]) == want, (spec.code, out.shape, want)
        jobs.append((layer, spec, out))
    for (layer, spec, _), data in zip(jobs, tga.encode_many((o, l.layout) for l, _, o in jobs)):
        rp.plan.changes.append(FileChange(doc.mod.rel(layer.path), "write", data, f"{spec.label} resized"))
    jobs.clear()
    terrain = Terrain.parse(doc.terrain.text().copy())
    terrain.set("width", nw)
    terrain.set("height", nh)
    rp.plan.changes.append(FileChange(doc.mod.rel(doc.map_dir / "descr_terrain.txt"), "write",
                                      terrain.doc.encode(), "new map size"))
    # game y counts from the bottom, so rows added at the bottom (south) shift y
    for c, sf in strats.items():
        copy = StratFile(sf.doc.copy())
        n = copy.shift(west, south)
        if n:
            rp.plan.changes.append(FileChange(doc.mod.rel(sf.doc.path), "write", copy.doc.encode(),
                                              f"{n} coordinate line(s) moved with the map"))
    rwm = doc.map_dir / RWM_NAME
    if rwm.is_file():
        rp.plan.changes.append(FileChange(doc.mod.rel(rwm), "delete", None,
                                          "the game's compiled map is out of date"))
    others = [p for p in script_files(doc) if _has_coordinates(p)]
    if others:
        rp.notes.append("These files may hold map coordinates and are not moved; check them: "
                        + ", ".join(doc.mod.rel(p) for p in others[:8]))
    fe = [s.file for s in LAYERS if s.rule == "any" and doc.layers[s.code].present]
    if fe:
        rp.notes.append(f"{', '.join(fe)} keep their own size (they are pictures, not tile layers).")
    return rp


def script_files(doc: MapDoc) -> List[Path]:
    out = []
    for c in doc.mod.campaigns():
        out += [p for p in doc.mod.campaign_dir(c).glob("*.txt")
                if p.name not in ("descr_strat.txt", "descr_regions_and_settlement_name_lookup.txt",
                                  "descr_mercenaries.txt")]
    return out


def _has_coordinates(path: Path) -> bool:
    try:
        text = path.read_bytes()[:2_000_000].decode("latin-1")
    except OSError:
        return False
    return bool(re.search(r"\b(position|x)\s+-?\d+\s*,?\s*(y\s+)?-?\d+", text))


# ---------------------------------------------------------------------------
# the bundle

def bundle(doc: MapDoc, dest: Path) -> int:
    """Every layer file as it is on disk, descr_terrain.txt and
    descr_regions.txt, plus ``reference/map_regions.txt`` (one province per
    line: name, settlement, R G B), into a zip. The mod is not changed.
    Returns the number of files written."""
    n = 0
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for spec in LAYERS:
            p = doc.mod.map_file(doc.map_dir, spec.file)
            if p.is_file():
                z.write(p, spec.file)
                n += 1
        for name in ("descr_terrain.txt", "descr_regions.txt"):
            p = doc.mod.map_file(doc.map_dir, name)
            if p.is_file():
                z.write(p, name)
                n += 1
        lines = [f"{r.name}\t{r.settlement}\t{r.rgb[0]} {r.rgb[1]} {r.rgb[2]}"
                 for r in doc.provinces()]
        z.writestr("reference/map_regions.txt", "\r\n".join(lines) + "\r\n")
        n += 1
    return n
