"""Whole-map operations: deleting a province, resizing the map, and the
map bundle.

Deleting a province is an ordinary edit of the open document (one undo
step). Resizing changes the size of every layer, which pixel undo can't
express, so it is planned as a save instead: reviewed, backed up, written,
and taken back from History like any save.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..formats.text import TextDoc
from ..game import vocab
from ..game.terrain import LAYERS
from . import paint
from .mapdoc import MapDoc, StudioError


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

def resize_plan(doc: MapDoc, north: int = 0, south: int = 0, west: int = 0, east: int = 0, factor=None):
    """Add (positive) or remove (negative) tiles on each side, or make every
    tile ``factor`` tiles wide and high. See mapsize.py; the plan's
    ``refused`` is filled when a smaller map would cut something off."""
    from . import mapsize
    return mapsize.plan(doc, north, south, west, east, factor)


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
