"""Automatic fixes for some Check map findings.

Each fix is an ordinary edit of the open document: one undo step, saved
with Review and save like any painting. Run Check map again afterwards to
see what's left.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

import numpy as np

from ..edit.mapdoc import MapDoc, StudioError
from ..game import vocab
from ..game.terrain import tile_blocks
from . import rules


@dataclass
class Fix:
    code: str
    label: str
    explain: str
    count: Callable[[MapDoc], int]
    apply: Callable[[MapDoc], str]


SIGNED_NOTE = ("This map uses signed heights (map_heights.hgt); fixes that write "
               "map_heights.tga are off.")


def _heights_black_count(doc: MapDoc) -> int:
    if doc.signed_mode:
        return 0
    return len(rules.ambiguous_tiles(doc)) + len(_markers_on_black(doc))


def _markers_on_black(doc: MapDoc) -> List[Tuple[int, int]]:
    """Settlement and port tiles whose height is pure black."""
    if not doc.usable("heights"):
        return []
    hv = doc.tiles("heights")
    return [(m.x, m.y) for m in doc.markers() if (hv[m.y, m.x] == 0).all()]


def _heights_black(doc: MapDoc) -> str:
    if doc.signed_mode:
        return SIGNED_NOTE
    tiles = sorted(set(rules.ambiguous_tiles(doc)) | set(_markers_on_black(doc)))
    if not tiles:
        return "No pure-black land tiles to fix."
    xs = np.array([t[0] for t in tiles], dtype=np.int64)
    ys = np.array([t[1] for t in tiles], dtype=np.int64)
    layer = doc.layers["heights"]
    pix, _ = tile_blocks("centre", xs, ys, layer.width)
    black = (layer.flat[pix] == 0).all(axis=1)
    with doc.step(f"fix {len(tiles)} pure-black land height(s)"):
        doc.put("heights", pix[black], (1, 1, 1))
    return f"{len(tiles):,} tile(s) set from pure black to 1 1 1: land, and no visible change."


def _fords(doc: MapDoc) -> str:
    fords = rules.fords_in_sea(doc)
    if not fords:
        return "No river crossings in open water."
    xs = np.array([f[0] for f in fords], dtype=np.int64)
    ys = np.array([f[1] for f in fords], dtype=np.int64)
    with doc.step(f"remove {len(fords)} crossing(s) in open water"):
        doc.put("features", ys * doc.layers["features"].width + xs, vocab.FEATURE["none"].rgb)
    return f"{len(fords):,} river crossing(s) in open water removed."


def level_crossing(land: np.ndarray, x: int, y: int, limit: float) -> Dict[Tuple[int, int], int]:
    """New heights for the pixels around the crossing on tile (x, y) so the
    land a battle stands on averages within ``limit`` of the crossing.

    The crossing's own height never moves. Around it, land is drawn toward
    that height with a weight of 1 inside a core of radius ``r`` pixels,
    easing to 0 along a cosine curve over the next 5 pixels. The core grows
    one pixel at a time until the average is close enough, so a slight
    fault moves little ground and a pass under a mountain moves more. Water
    is left alone and land never goes below 1. ``land`` is
    :func:`rules.land_heights`; it is not changed."""
    vh, vw = land.shape
    cx, cy = 2 * x + 1, 2 * y + 1
    h = int(land[cy, cx])
    if h <= 0:
        return {}
    reach = 2 * rules.CROSSING_REACH
    span = 4 * rules.CROSSING_REACH + 12
    x0, x1 = max(0, cx - span), min(vw, cx + span + 1)
    y0, y1 = max(0, cy - span), min(vh, cy + span + 1)
    win = land[y0:y1, x0:x1].astype(np.float64)
    dry = win > 0
    yy, xx = np.mgrid[y0:y1, x0:x1]
    dist = np.hypot(xx - cx, yy - cy)
    bx0, bx1 = max(0, cx - reach - 1) - x0, min(vw, cx + reach + 2) - x0
    by0, by1 = max(0, cy - reach - 1) - y0, min(vh, cy + reach + 2) - y0
    new = win
    for r in range(1, span - 5):
        t = np.clip((dist - r) / 5.0, 0.0, 1.0)
        weight = np.cos(t * np.pi / 2) ** 2
        new = np.where(dry, np.maximum(1, np.rint(win + (h - win) * weight)), 0)
        box = new[by0:by1, bx0:bx1]
        boxdry = dry[by0:by1, bx0:bx1]
        if boxdry.any() and abs(box[boxdry].mean() - h) <= limit:
            break
    changed = dry & (new != win)
    out: Dict[Tuple[int, int], int] = {}
    for py, px in zip(*np.nonzero(changed)):
        out[(int(px) + x0, int(py) + y0)] = int(new[py, px])
    return out


def _uneven_count(doc: MapDoc) -> int:
    if doc.signed_mode:
        return 0
    return sum(1 for _, _, h, m in rules.crossing_offsets(doc) if abs(m - h) > rules.CROSSING_LIMIT)


def _crossings(doc: MapDoc) -> str:
    if doc.signed_mode:
        return SIGNED_NOTE
    land = rules.land_heights(doc)
    bad = [(x, y) for x, y, h, m in rules.crossing_offsets(doc, land) if abs(m - h) > rules.CROSSING_LIMIT]
    if not bad:
        return "No river crossings on uneven ground."
    layer = doc.layers["heights"]
    vw = layer.width
    total = 0
    with doc.step(f"level the ground around {len(bad)} river crossing(s)"):
        for x, y in bad:
            got = level_crossing(land, x, y, rules.CROSSING_LIMIT / 2)
            if not got:
                continue
            idx = np.array([py * vw + px for px, py in got], dtype=np.int64)
            vals = np.array(list(got.values()), dtype=np.uint8)
            total += doc.put("heights", idx, np.repeat(vals[:, None], 3, axis=1))
            land.ravel()[idx] = vals
    return f"Levelled the ground around {len(bad):,} river crossing(s) ({total:,} height pixels)."


def _objects(doc: MapDoc) -> List:
    """Resources, forts and watchtowers in the sea or off the map."""
    st = doc.strat
    if st is None:
        return []
    out = []
    for o in st.objects:
        x, y = doc.image_xy(o.x, o.y)
        if not doc.on_map(x, y) or doc.water[y, x]:
            out.append(o)
    return out


def _move_objects(doc: MapDoc) -> str:
    bad = _objects(doc)
    if not bad:
        return "No resources, forts or watchtowers in the sea or off the map."
    moved, stuck = 0, 0
    with doc.step(f"move {len(bad)} object(s) out of the sea"):
        with doc.edit_text("strat"):
            # move from the bottom of the file up so earlier line numbers hold
            for o in sorted(bad, key=lambda o: -o.line):
                near = _more().on_map_land(doc, *doc.image_xy(o.x, o.y))
                if near is None:
                    stuck += 1
                    continue
                gx, gy = doc.game_xy(*near)
                obj = next(p for p in doc.strat.objects if p.line == o.line)
                doc.strat.move_object(obj, gx, gy)
                moved += 1
    msg = f"Moved {moved:,} object(s) to the nearest land."
    if stuck:
        msg += f" {stuck} have no land within reach and were left."
    return msg


FIXES: Dict[str, Fix] = {f.code: f for f in (
    Fix("heights_black", "Pure-black heights on land",
        "Sets each to 1 1 1: land to the game, and no visible change to the map.",
        _heights_black_count, _heights_black),
    Fix("ford_none", "River crossings in open water",
        "Removes the crossing (the tile goes back to no feature).",
        lambda d: len(rules.fords_in_sea(d)), _fords),
    Fix("crossing_smooth", "River crossings on uneven ground",
        "Draws the land around each crossing toward its height, easing back into the hills, "
        "until a battle there sits level with the bridge.",
        _uneven_count, _crossings),
    Fix("object_position", "Resources, forts and watchtowers in the sea or off the map",
        "Moves each to the nearest land tile on the map.",
        lambda d: len(_objects(d)), _move_objects),
    Fix("settlement_place", "Provinces with no settlement, several, or one on bad ground",
        "Keeps a settlement that stands on good ground and removes the others; otherwise puts one on the "
        "nearest tile whose eight neighbours are all the province's own, on land a settlement can stand on, "
        "with no river or volcano.",
        lambda d: _r().settlement_count(d), lambda d: _r().repair_settlements(d)),
    Fix("port_extra", "Provinces with more than one port",
        "Keeps the port with sea beside it and paints the others back to the province's colour.",
        lambda d: _r().port_count(d), lambda d: _r().repair_ports(d)),
    Fix("ground_nearest", "Ground colours that mean nothing",
        "Sets each to the nearest real ground type: land types on land, sea types on water.",
        lambda d: _r().unknown_count(d, "ground_types"), lambda d: _r().repair_ground(d)),
    Fix("feature_none", "Feature colours that mean nothing",
        "Sets each to no feature.",
        lambda d: _r().unknown_count(d, "features"), lambda d: _r().repair_features(d)),
    Fix("speck_join", "Stray specks of colour no province declares",
        "Each speck (a colour on at most 16 tiles) joins the province most of its neighbours belong to, "
        "or the sea. Larger undeclared areas are left: they want a record in descr_regions.txt.",
        lambda d: _r().speck_count(d), lambda d: _r().repair_specks(d)),
    Fix("climate_nearest", "Climate colours the mod doesn't declare",
        "Sets each to the nearest climate colour descr_climates.txt declares.",
        lambda d: _more().climate_count(d), lambda d: _more().repair_climates(d)),
    Fix("marker_orphan", "Settlement or port pixels no province gets",
        "Paints each the colour most of its eight neighbours have (a province's or the sea's).",
        lambda d: _more().orphan_count(d), lambda d: _more().repair_orphans(d)),
    Fix("port_coast", "Ports with no sea beside them",
        "Moves each to the nearest tile of its province that has sea beside it; a province with no "
        "coast loses the port.",
        lambda d: _more().inland_port_count(d), lambda d: _more().repair_inland_ports(d)),
    Fix("region_values", "Province record values the game can't use",
        "Scales religion percentages to total 100 (negative ones count as 0), lists a resource "
        "listed twice once, and sets a farming level below 0 to 0.",
        lambda d: _more().record_count(d), lambda d: _more().repair_records(d)),
    Fix("character_on_map", "Characters who start off the map",
        "Moves each to the nearest land tile on the map.",
        lambda d: _more().off_map_count(d), lambda d: _more().repair_off_map(d)),
    Fix("port_building_drop", "Port buildings where there is no port",
        "Takes the port building out of the settlement's block in descr_strat.txt. If the province "
        "should have a port, paint one on its coast instead.",
        lambda d: _more().port_building_count(d), lambda d: _more().repair_port_buildings(d)),
    Fix("names_add", "Provinces and settlements missing from the names or lookup file",
        "Adds a names-file line for each (its key with spaces for underscores, to rename later) and "
        "adds missing keys to the campaign's lookup file.",
        lambda d: _more().names_count(d), lambda d: _more().repair_names(d)),
)}


def _more():
    from ..edit import repair_more
    return repair_more


def _r():
    from ..edit import repair
    return repair


#: the order "all" runs them in: colours first (a repainted speck can make or clear a marker
#: problem), then markers, then heights and features, then descr_strat.txt and the text files
ALL_ORDER = ("speck_join", "ground_nearest", "feature_none", "climate_nearest", "marker_orphan",
             "port_coast", "port_extra", "settlement_place", "heights_black", "ford_none",
             "crossing_smooth", "object_position", "character_on_map", "port_building_drop",
             "region_values", "names_add")
ALL = "all"


def apply_all(doc: MapDoc, passes: int = 3) -> str:
    """Every fix that has something to do, in ALL_ORDER, as one undo step. A fix can leave work for
    an earlier one (a moved port, a new settlement), so it goes round again, up to passes times."""
    order = [c for c in ALL_ORDER if c in FIXES] + [c for c in FIXES if c not in ALL_ORDER]
    done: List[str] = []
    with doc.step("fix everything Check map can"):
        for _ in range(passes):
            todo = [c for c in order if FIXES[c].count(doc)]
            if not todo:
                break
            for c in todo:
                if FIXES[c].count(doc):
                    done.append(f"{FIXES[c].label}: {FIXES[c].apply(doc)}")
    if not done:
        return "None of the automatic fixes has anything to do."
    left = [f"{FIXES[c].label} ({FIXES[c].count(doc):,})" for c in order if FIXES[c].count(doc)]
    out = "Fixed, as one undo step:\n" + "\n".join("- " + d for d in done)
    return out + ("\nStill there (each needs a look by hand): " + "; ".join(left) if left else "")


def apply(doc: MapDoc, code: str) -> str:
    if code == ALL:
        return apply_all(doc)
    fix = FIXES.get(code)
    if fix is None:
        raise StudioError(f"There is no fix called {code}. Give one of {', '.join(FIXES)}, or all.")
    return fix.apply(doc)
