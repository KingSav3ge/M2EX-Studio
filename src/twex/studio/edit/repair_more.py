"""More repairs for Check map findings, each an ordinary undo step (see repair.py):

- climates: a climate colour the mod's descr_climates.txt doesn't declare
  becomes the nearest declared climate colour.
- orphan markers: a settlement pixel no province gets, or a port pixel no
  province gets that has water beside it, becomes the colour most of its eight
  neighbours have (a province's, or the sea's).
- inland ports: a port with no sea beside it (which no province gets) moves to
  the nearest coastal tile (its own colour, with sea north, west, east or
  south) of the province most of its neighbours belong to; with no coast, the
  port goes back to the province's colour.
- province records: religion percentages that don't total 100 are scaled to
  100 (negative ones count as 0), resources listed twice are listed once, and
  a farming level below 0 becomes 0.
- characters off the map go to the nearest land tile on it; resources, forts
  and watchtowers off the map likewise (fixes.object_position).
- port buildings in a settlement whose province has no port pixel are taken
  out of descr_strat.txt (paint a port on the coast instead, if it should
  have one).
- names: provinces and settlements missing from the names file get a line
  (the key with spaces for underscores, which the modder can rename later);
  keys missing from the campaign's lookup file are added to it.
"""
from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..game import vocab
from .mapdoc import MapDoc
from .paint import _write

NEIGHBOURS4 = ((0, -1), (-1, 0), (1, 0), (0, 1))
NEIGHBOURS8 = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))


# -- climates ---------------------------------------------------------------------------
def _climate_bad(doc: MapDoc) -> Tuple[np.ndarray, np.ndarray]:
    from .paint import closed_colours
    if not doc.usable("climates"):
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    allowed = closed_colours(doc, "climates")
    if allowed is None:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    keys = doc.tile_keys("climates")
    return np.nonzero(~np.isin(keys, allowed))


def climate_count(doc: MapDoc) -> int:
    return int(len(_climate_bad(doc)[0]))


def repair_climates(doc: MapDoc) -> str:
    ys, xs = _climate_bad(doc)
    if not len(xs):
        return "Every climate colour is one the mod declares."
    from .repair import _nearest
    choices = [c.rgb for c in doc.climates if c.rgb is not None]
    keys = doc.tile_keys("climates")
    groups: Dict[int, List[int]] = {}
    for i, (x, y) in enumerate(zip(xs.tolist(), ys.tolist())):
        groups.setdefault(int(keys[y, x]), []).append(i)
    with doc.step(f"put {len(xs):,} undeclared climate colour(s) right"):
        for k, idx in groups.items():
            _write(doc, "climates", xs[idx], ys[idx], _nearest(vocab.unpack(k), choices))
    return f"{len(xs):,} tile(s) of {len(groups)} undeclared climate colour(s) set to the nearest declared climate."


# -- markers ------------------------------------------------------------------------------
def _orphans(doc: MapDoc):
    """Settlement pixels no province gets, and ports no province gets that do have water beside
    them (a port with none is port_coast's)."""
    return [m for m in doc.markers() if m.region is None and (m.kind == "settlement" or _seaside(doc, m.x, m.y))]


def orphan_count(doc: MapDoc) -> int:
    return len(_orphans(doc))


def _neighbour_colour(doc: MapDoc, x: int, y: int) -> Optional[Tuple[int, int, int]]:
    """The colour most of a tile's eight neighbours have, among provinces and the sea."""
    sea = doc.sea_key()
    got: Counter = Counter()
    for dx, dy in NEIGHBOURS8:
        a, b = x + dx, y + dy
        if not doc.on_map(a, b):
            continue
        k = int(doc.keys[b, a])
        if k in doc.region_of_key or (sea is not None and k == sea):
            got[k] += 1
    if not got:
        return None
    return vocab.unpack(got.most_common(1)[0][0])


def repair_orphans(doc: MapDoc) -> str:
    bad = _orphans(doc)
    if not bad:
        return "Every settlement and port pixel belongs to a province."
    done, left = 0, 0
    with doc.step(f"paint over {len(bad)} settlement or port pixel(s) no province gets"):
        for m in bad:
            rgb = _neighbour_colour(doc, m.x, m.y)
            if rgb is None:
                left += 1
                continue
            _write(doc, "regions", np.array([m.x]), np.array([m.y]), rgb)
            done += 1
    msg = f"{done} pixel(s) no province got painted the colour around them."
    return msg + (f" {left} have nothing around them to take a colour from." if left else "")


def _seaside(doc: MapDoc, x: int, y: int) -> bool:
    return any(doc.on_map(x + dx, y + dy) and doc.water[y + dy, x + dx] for dx, dy in NEIGHBOURS4)


def _inland_ports(doc: MapDoc):
    return [m for m in doc.markers() if m.kind == "port" and not _seaside(doc, m.x, m.y)]


def _port_province(doc: MapDoc, m):
    """The province an inland port is meant for: the one most of its neighbours belong to."""
    if m.region:
        return doc.region_named[m.region]
    got: Counter = Counter()
    for dx, dy in NEIGHBOURS8:
        a, b = m.x + dx, m.y + dy
        if doc.on_map(a, b):
            r = doc.region_of_key.get(int(doc.keys[b, a]))
            if r is not None:
                got[r.name] += 1
    return doc.region_named[got.most_common(1)[0][0]] if got else None


def inland_port_count(doc: MapDoc) -> int:
    return len(_inland_ports(doc))


def _coast_tiles(doc: MapDoc, key: int) -> List[Tuple[int, int]]:
    mine = doc.keys == key
    wet = doc.water
    beside = np.zeros_like(mine)
    beside[1:, :] |= wet[:-1, :]
    beside[:-1, :] |= wet[1:, :]
    beside[:, 1:] |= wet[:, :-1]
    beside[:, :-1] |= wet[:, 1:]
    ys, xs = np.nonzero(mine & beside & ~wet)
    return list(zip(xs.tolist(), ys.tolist()))


def repair_inland_ports(doc: MapDoc) -> str:
    bad = _inland_ports(doc)
    if not bad:
        return "Every port has sea beside it."
    moved, removed, left = 0, 0, 0
    with doc.step(f"put {len(bad)} port(s) on the coast"):
        for m in bad:
            r = _port_province(doc, m)
            if r is None:
                left += 1
                continue
            coast = _coast_tiles(doc, r.key)
            _write(doc, "regions", np.array([m.x]), np.array([m.y]), r.rgb)
            if coast:
                x, y = min(coast, key=lambda t: (t[0] - m.x) ** 2 + (t[1] - m.y) ** 2)
                _write(doc, "regions", np.array([x]), np.array([y]), vocab.PORT_RGB)
                moved += 1
            else:
                removed += 1
    msg = f"{moved} port(s) moved to the nearest coast of their province."
    msg += f" {removed} province(s) have no coast, so their port was removed." if removed else ""
    return msg + (f" {left} have no province around them and were left." if left else "")


# -- province records ---------------------------------------------------------------------
def _hundred(religions: List[Tuple[str, int]]) -> Optional[List[Tuple[str, int]]]:
    """Percentages scaled to total 100 (largest remainders), or None if they can't be."""
    vals = [max(0, v) for _, v in religions]
    total = sum(vals)
    if total <= 0:
        return None
    exact = [v * 100 / total for v in vals]
    out = [int(e) for e in exact]
    for i in sorted(range(len(exact)), key=lambda i: -(exact[i] - out[i]))[:100 - sum(out)]:
        out[i] += 1
    return [(n, out[i]) for i, (n, _) in enumerate(religions)]


def _record_faults(doc: MapDoc) -> Dict[str, Dict[str, object]]:
    """name -> the fields to set, for the province records this fix can mend."""
    out: Dict[str, Dict[str, object]] = {}
    for r in doc.provinces():
        if r.wasteland:
            continue
        new: Dict[str, object] = {}
        if "religions" in r.lines and r.religions:
            if sum(v for _, v in r.religions) != 100 or any(v < 0 for _, v in r.religions):
                fixed = _hundred(r.religions)
                if fixed is not None:
                    new["religions"] = fixed
        if len(set(r.resources)) != len(r.resources):
            seen: List[str] = []
            for x in r.resources:
                if x not in seen:
                    seen.append(x)
            new["resources"] = seen
        if "farming" in r.lines and r.farming < 0:
            new["farming"] = 0
        if new:
            out[r.name] = new
    return out


def record_count(doc: MapDoc) -> int:
    return sum(len(v) for v in _record_faults(doc).values())


def repair_records(doc: MapDoc) -> str:
    faults = _record_faults(doc)
    if not faults:
        return "No province record values to mend."
    n = 0
    with doc.step(f"mend the records of {len(faults)} province(s)"):
        with doc.edit_text("regions"):
            for name, fields in faults.items():
                for f, v in fields.items():
                    doc.regions_file.set_field(name, f, v)
                    n += 1
    return (f"{n} value(s) mended in {len(faults)} province record(s): religions made to total 100, "
            "resources listed once, farming levels of at least 0.")


# -- characters off the map -----------------------------------------------------------------
def _off_map_characters(doc: MapDoc):
    st = doc.strat
    if st is None:
        return []
    return [c for c in st.characters() if not doc.on_map(*doc.image_xy(c.x, c.y))]


def off_map_count(doc: MapDoc) -> int:
    return len(_off_map_characters(doc))


def on_map_land(doc: MapDoc, x: int, y: int) -> Optional[Tuple[int, int]]:
    """The nearest land tile to (x, y), from the nearest tile on the map."""
    from ..check.rules import nearest_land
    cx, cy = min(max(x, 0), doc.width - 1), min(max(y, 0), doc.height - 1)
    return nearest_land(doc, cx, cy)


def repair_off_map(doc: MapDoc) -> str:
    bad = _off_map_characters(doc)
    if not bad:
        return "Every character starts on the map."
    moved, stuck = 0, 0
    with doc.step(f"bring {len(bad)} character(s) onto the map"):
        with doc.edit_text("strat"):
            for c in sorted(bad, key=lambda c: -c.line):
                near = on_map_land(doc, *doc.image_xy(c.x, c.y))
                if near is None:
                    stuck += 1
                    continue
                ch = next(p for p in doc.strat.characters() if p.line == c.line)
                doc.strat.move_character(ch, *doc.game_xy(*near))
                moved += 1
    msg = f"Moved {moved} character(s) to the nearest land on the map."
    return msg + (f" {stuck} have no land within reach and were left." if stuck else "")


# -- port buildings without a port ---------------------------------------------------------
def _port_building_blocks(doc: MapDoc) -> List[Tuple[str, int, int]]:
    """(region, first line, one past the last) of each building block whose chain is a port,
    in a settlement whose province has no port pixel."""
    st = doc.strat
    if st is None:
        return []
    from ..formats.text import strip_comment
    with_port = {m.region for m in doc.markers() if m.kind == "port" and m.region}
    out = []
    lines = st.doc.lines
    for s in st.settlements():
        if s.region not in doc.region_named or s.region in with_port:
            continue
        j = s.start + 1
        while j < s.stop:
            if strip_comment(lines[j]).split()[:1] == ["building"]:
                k, depth, chain = j + 1, 0, ""
                while k < s.stop:
                    t = strip_comment(lines[k])
                    w = t.split()
                    if w[:1] == ["type"] and len(w) > 1:
                        chain = w[1]
                    depth += t.count("{") - t.count("}")
                    k += 1
                    if depth <= 0 and "}" in t:
                        break
                if "port" in chain.lower():
                    out.append((s.region, j, k))
                j = k
            else:
                j += 1
    return out


def port_building_count(doc: MapDoc) -> int:
    return len({r for r, _, _ in _port_building_blocks(doc)})


def repair_port_buildings(doc: MapDoc) -> str:
    blocks = _port_building_blocks(doc)
    if not blocks:
        return "No port buildings stand where there is no port."
    with doc.step(f"take out {len(blocks)} port building(s) with no port"):
        with doc.edit_text("strat"):
            for _, start, stop in sorted(blocks, key=lambda b: -b[1]):
                doc.strat.doc.delete(start, stop)
            doc.strat.parse()
    regions = sorted({r for r, _, _ in blocks})
    return (f"{len(blocks)} port building(s) taken out of {len(regions)} settlement(s) "
            f"({', '.join(regions[:5])}{' ...' if len(regions) > 5 else ''}). If a province should have a port, "
            "paint one on its coast and add the building back.")


# -- names --------------------------------------------------------------------------------
def _missing_names(doc: MapDoc) -> Tuple[List[str], List[str]]:
    names = doc.names.entries()
    lookup = set(doc.lookup.keys()) if doc.lookup is not None else None
    no_name, no_lookup, seen = [], [], set()
    for r in doc.provinces():
        for key in ((r.name,) if r.wasteland else (r.name, r.settlement)):
            if key in seen:
                continue
            seen.add(key)
            if key not in names:
                no_name.append(key)
            if lookup is not None and key not in lookup:
                no_lookup.append(key)
    return no_name, no_lookup


def names_count(doc: MapDoc) -> int:
    a, b = _missing_names(doc)
    return len(a) + len(b)


def readable_name(key: str) -> str:
    return key.replace("_", " ").strip()


def repair_names(doc: MapDoc) -> str:
    no_name, no_lookup = _missing_names(doc)
    if not no_name and not no_lookup:
        return "Every province and settlement has its names."
    files = ["names"] + (["lookup"] if no_lookup else [])
    with doc.step(f"add {len(no_name) + len(no_lookup)} missing name line(s)"):
        with doc.edit_text(*files):
            for key in no_name:
                doc.names.set(key, readable_name(key))
            if no_lookup:
                doc.lookup.add(no_lookup)
    bits = []
    if no_name:
        bits.append(f"{len(no_name)} name line(s) added to the names file (the key with spaces; rename them "
                    "as you like)")
    if no_lookup:
        bits.append(f"{len(no_lookup)} key(s) added to the lookup file")
    return "; ".join(bits) + "."
