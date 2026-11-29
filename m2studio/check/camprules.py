"""Check map's rules for the mercenary pools, the events and the terrain
textures."""
from __future__ import annotations

import re
from typing import Dict, List, Set

import numpy as np

from ..edit.mapdoc import MapDoc
from ..formats.text import TextDoc
from ..game import vocab
from ..game.mercs import read_aerial, read_events, read_mercs
from .modrules import _md
from .rules import Finding, _capped, rule

AERIAL = "descr_aerial_map_ground_types.txt"
TEXTURES = "terrain/aerial_map/ground_types"
WILDERNESS_USES = "fertility_low"


def _cdir(doc: MapDoc):
    return doc.mod.campaign_dir(doc.campaign) if doc.campaign else None


def _mercs(doc: MapDoc):
    c = _cdir(doc)
    if c is None:
        return None, ""
    p = c / "descr_mercenaries.txt"
    return read_mercs(p), doc.mod.rel(p)


@rule("merc.unknown", "Mercenaries naming units, provinces or religions that don't exist", "warn")
def _merc_unknown(doc: MapDoc):
    pools, rel = _mercs(doc)
    if not pools:
        return
    md = _md(doc)
    units = {u.lower() for u in md.names_of("units")}
    religions = {r.lower() for r in md.religions()}
    items: List[Finding] = []
    for p in pools:
        for i, r in p.regions:
            if r not in doc.region_named:
                items.append(Finding("merc.unknown", "warn",
                                     f"Pool {p.name} lists {r}, which isn't a province.", file=rel, line=i + 1))
        for u in p.units:
            if units and u.name.lower() not in units:
                items.append(Finding("merc.unknown", "warn",
                                     f"Pool {p.name} sells '{u.name}', which export_descr_unit.txt doesn't define.",
                                     file=rel, line=u.line + 1))
            for rg in u.religions:
                if religions and rg.lower() not in religions:
                    items.append(Finding("merc.unknown", "warn",
                                         f"'{u.name}' in pool {p.name} is limited to religion {rg}, which "
                                         f"descr_religions.txt doesn't have.", file=rel, line=u.line + 1))
    return _capped(items, "... and {n:,} more.")


@rule("merc.regions", "Provinces in two mercenary pools, or in none", "warn")
def _merc_regions(doc: MapDoc):
    pools, rel = _mercs(doc)
    if not pools:
        return
    where: Dict[str, str] = {}
    for p in pools:
        for i, r in p.regions:
            if r in where and where[r] != p.name:
                yield Finding("merc.regions", "warn", f"{r} is in pool {where[r]} and pool {p.name}.",
                              file=rel, line=i + 1)
            where.setdefault(r, p.name)
    for r in doc.provinces():
        if r.name not in where:
            yield Finding("merc.regions", "note", f"{doc.label(r.name)} ({r.name}) is in no mercenary pool, "
                          f"so no mercenaries can be hired there.", file=rel)


def _year(text: str):
    m = re.match(r"\s*(-?\d+)", text or "")
    return int(m.group(1)) if m else None


@rule("merc.when", "Mercenaries sold never: outside the campaign's years, or waiting on an event nothing sets",
      "warn")
def _merc_when(doc: MapDoc):
    pools, rel = _mercs(doc)
    if not pools or doc.strat is None:
        return
    start = _year(doc.strat.dates.get("start_date", ""))
    end = _year(doc.strat.dates.get("end_date", ""))
    c = _cdir(doc)
    events = {e.name.lower() for e in (read_events(c / "descr_events.txt") or [])}
    script = ""
    for p in c.glob("*script*.txt"):
        script += TextDoc.read(p).text.lower()
    for p in pools:
        for u in p.units:
            if u.start_year is not None and end is not None and u.start_year > end:
                yield Finding("merc.when", "warn", f"'{u.name}' in pool {p.name} is sold from {u.start_year}, "
                              f"after the campaign ends ({end}).", file=rel, line=u.line + 1)
            if u.end_year is not None and start is not None and u.end_year < start:
                yield Finding("merc.when", "warn", f"'{u.name}' in pool {p.name} is sold until {u.end_year}, "
                              f"before the campaign starts ({start}).", file=rel, line=u.line + 1)
            for ev in u.events:
                if ev.lower() not in events and ev.lower() not in script:
                    yield Finding("merc.when", "warn",
                                  f"'{u.name}' in pool {p.name} waits on the event {ev}, which neither "
                                  f"descr_events.txt nor the campaign script sets.", file=rel, line=u.line + 1)


@rule("event.position", "Events placed off the map or in the sea", "warn")
def _event_position(doc: MapDoc):
    c = _cdir(doc)
    if c is None:
        return
    path = c / "descr_events.txt"
    events = read_events(path)
    if not events:
        return
    rel = doc.mod.rel(path)
    for e in events:
        for line, gx, gy in e.positions:
            x, y = doc.image_xy(gx, gy)
            if not doc.on_map(x, y):
                yield Finding("event.position", "fatal", f"The {e.kind} event {e.name} is placed at {gx},{gy}, "
                              f"off the map.", file=rel, line=line + 1)
            elif doc.water[y, x]:
                yield Finding("event.position", "warn", f"The {e.kind} event {e.name} is placed at {gx},{gy}, "
                              f"in the sea.", (x, y), rel, line + 1)


@rule("terrain.texture", "Tiles the terrain has no texture for", "warn")
def _textures(doc: MapDoc):
    from ..game.moddata import ModData
    path = ModData(doc.mod.data).find(AERIAL)
    table = read_aerial(path)
    if table is None or not doc.usable("ground_types") or not doc.usable("climates"):
        return
    rel = doc.mod.rel(path)
    folder = doc.mod.data / TEXTURES
    have = {p.name.lower() for p in folder.iterdir()} if folder.is_dir() else None
    by_key = {c.key: c for c in doc.climates if c.key is not None}
    ground_name = {s.key: s.code for s in vocab.GROUND_TYPES}
    wet_ground = {vocab.GROUND[c].key for c in vocab.WATER_GROUND}
    land = ~doc.water
    gk = doc.tile_keys("ground_types")[land]
    ck = doc.tile_keys("climates")[land]
    pairs = (ck.astype(np.int64) << 24) | gk.astype(np.int64)
    vals, first, counts = np.unique(pairs, return_index=True, return_counts=True)
    ly, lx = np.nonzero(land)
    for v, i, n in zip(vals.tolist(), first.tolist(), counts.tolist()):
        cl, g = v >> 24, v & 0xFFFFFF
        tile = (int(lx[i]), int(ly[i]))
        if g in wet_ground:
            yield Finding("terrain.texture", "warn",
                          f"{n:,} land tile(s) have a sea ground type; nothing draws them. Fix the ground "
                          f"types or the heights.", tile, doc.mod.rel(doc.layers["ground_types"].path))
            continue
        gname = ground_name.get(g)
        clim = by_key.get(cl)
        if gname is None or clim is None:
            continue                      # Check map's colour rules report these
        look = WILDERNESS_USES if gname == "wilderness" else gname
        entry = (table.get(clim.code, {}).get(look) or table.get("default", {}).get(look)
                 or table.get(clim.code, {}).get(gname) or table.get("default", {}).get(gname))
        if entry is None:
            yield Finding("terrain.texture", "warn",
                          f"{n:,} tile(s) of {gname} in {clim.code} have no texture in {AERIAL} "
                          f"(neither in its climate block nor in default).", tile, rel)
            continue
        if have is None:
            continue
        files = [entry[0]] + ([entry[1]] if clim.winter and entry[1] != entry[0] else [])
        for f in files:
            if f.lower() not in have:
                yield Finding("terrain.texture", "warn",
                              f"{n:,} tile(s) of {gname} in {clim.code} use {f}, which isn't in "
                              f"{TEXTURES}.", tile, doc.mod.rel(folder / f))
