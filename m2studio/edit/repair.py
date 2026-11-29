"""Repairs of the map's own integrity (after the MapBuilder's "auto-repair
map integrity" and "normalize incompatible terrain colours"), each an
ordinary undo step:

- settlements: a province with no settlement pixel, more than one, or one on
  water, on ground nothing stands on, or on a river or volcano gets one on
  the best tile it has - a tile whose eight neighbours are all the
  province's own (well away from its borders), on land, on ground that can
  be stood on, with no feature; the nearest such tile to where it was, or to
  the middle of the province. Provinces too thin for one are reported.
- ports: a province with more than one port keeps the one with sea beside
  it (the first, if several have) and the others go back to the province's
  colour.
- ground and feature colours that mean nothing: each unknown ground colour
  becomes the nearest real ground type of the same kind (land types on
  land, sea types on water); unknown feature colours become no feature.
- specks of colour no province declares (blended or stray pixels, up to
  SPECK tiles of a colour): each joins the province most of its neighbours
  belong to, or the sea when it is on water. Larger undeclared areas are
  left: they want a record in descr_regions.txt, not repainting.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from ..game import vocab
from .mapdoc import MapDoc, StudioError
from .paint import _write

SPECK = 16


# -- settlements ------------------------------------------------------------------
def _bad_tiles(doc: MapDoc) -> np.ndarray:
    """Tiles a settlement can't stand on."""
    bad = doc.water.copy()
    if doc.usable("ground_types"):
        g = doc.tile_keys("ground_types")
        bad |= np.isin(g, [vocab.GROUND[c].key for c in vocab.NO_STANDING_GROUND])
    if doc.usable("features"):
        f = doc.tile_keys("features")
        bad |= np.isin(f, [vocab.FEATURE[c].key for c in vocab.NOT_UNDER_MARKERS])
    return bad


def settlement_spots(doc: MapDoc, key: int, bad: Optional[np.ndarray] = None, depth: int = 1) -> np.ndarray:
    """(n, 2) x, y of the province's tiles whose neighbours within ``depth``
    are all its own, and that a settlement can stand on."""
    if bad is None:
        bad = _bad_tiles(doc)
    mine = doc.keys == key
    ok = mine.copy()
    h, w = mine.shape
    p = np.pad(mine, depth, constant_values=False)
    for dy in range(-depth, depth + 1):
        for dx in range(-depth, depth + 1):
            ok &= p[depth + dy:depth + dy + h, depth + dx:depth + dx + w]
    ok &= ~bad
    ys, xs = np.nonzero(ok)
    return np.stack([xs, ys], axis=1) if len(xs) else np.zeros((0, 2), dtype=np.int64)


def _settlement_trouble(doc: MapDoc) -> Dict[str, List[Tuple[int, int]]]:
    """Province -> its settlement pixels, for every province that needs one put right."""
    bad = _bad_tiles(doc)
    have: Dict[str, List[Tuple[int, int]]] = {}
    for m in doc.markers():
        if m.kind == "settlement" and m.region:
            have.setdefault(m.region, []).append((m.x, m.y))
    present = set(np.unique(doc.keys).tolist())
    out = {}
    for r in doc.provinces():
        if r.wasteland or r.key not in present:
            continue
        mine = have.get(r.name, [])
        if len(mine) != 1 or bad[mine[0][1], mine[0][0]]:
            out[r.name] = mine
    return out


def widen_spot(doc: MapDoc, key: int, bad: np.ndarray) -> Optional[Tuple[Tuple[int, int], List[Tuple[int, int]]]]:
    """For a province too thin for a settlement: the tile to put it on and the
    neighbouring provinces' tiles to take so all eight round it are its own.
    Only land tiles of a province that keeps at least 12 tiles, away from that
    province's own settlement and from any marker, are taken."""
    mine = doc.keys == key
    ys, xs = np.nonzero(mine & ~bad)
    if not len(xs):
        return None
    sizes: Dict[int, int] = {}
    vals, counts = np.unique(doc.keys, return_counts=True)
    sizes = dict(zip(vals.tolist(), counts.tolist()))
    near_marker = np.zeros_like(mine)
    for m in doc.markers():
        near_marker[max(0, m.y - 1):m.y + 2, max(0, m.x - 1):m.x + 2] = True
    best = None
    taken_from: Dict[int, int] = {}
    for x, y in zip(xs.tolist(), ys.tolist()):
        need = []
        ok = True
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if not dx and not dy:
                    continue
                nx, ny = x + dx, y + dy
                if not doc.on_map(nx, ny):
                    ok = False
                    break
                if mine[ny, nx]:
                    continue
                k = int(doc.keys[ny, nx])
                if doc.water[ny, nx] or near_marker[ny, nx] or k not in doc.region_of_key:
                    ok = False
                    break
                need.append((nx, ny))
            if not ok:
                break
        if not ok:
            continue
        per: Dict[int, int] = {}
        for nx, ny in need:
            k = int(doc.keys[ny, nx])
            per[k] = per.get(k, 0) + 1
        if any(sizes.get(k, 0) - n - taken_from.get(k, 0) < 12 for k, n in per.items()):
            continue
        if best is None or len(need) < len(best[1]):
            best = ((x, y), need)
            if not need:
                break
    return best


def settlement_count(doc: MapDoc) -> int:
    return len(_settlement_trouble(doc))


def repair_settlements(doc: MapDoc) -> str:
    trouble = _settlement_trouble(doc)
    if not trouble:
        return "Every province has one settlement on good ground."
    bad = _bad_tiles(doc)
    moved, placed, cleared, thin = 0, 0, 0, []
    widen: List[Tuple[object, List[Tuple[int, int]]]] = []
    plan: List[Tuple[object, List[Tuple[int, int]], Optional[Tuple[int, int]]]] = []
    for name, mine in trouble.items():
        r = doc.region_named[name]
        if any(not bad[p[1], p[0]] for p in mine):          # a good one is kept; the others go
            plan.append((r, mine, next(p for p in mine if not bad[p[1], p[0]])))
            continue
        spots = settlement_spots(doc, r.key, bad)
        if not len(spots):
            w = widen_spot(doc, r.key, bad)
            if w is not None:
                widen.append((r, w[1]))
                plan.append((r, mine, w[0]))
                continue
            spots = settlement_spots(doc, r.key, bad, depth=0)
            # a tile the game still gives to this province
            spots = np.array([s for s in spots.tolist() if doc.marker_owner("settlement", s[0], s[1]) == name]) \
                if len(spots) else spots
        if not len(spots):
            thin.append(doc.label(name))
            continue
        if mine:
            target = mine[0]
        else:
            ys, xs = np.nonzero(doc.keys == r.key)
            target = (int(xs.mean()), int(ys.mean()))
        d = (spots[:, 0] - target[0]) ** 2 + (spots[:, 1] - target[1]) ** 2
        best = tuple(int(v) for v in spots[int(np.argmin(d))])
        plan.append((r, mine, best))
    if not plan:
        raise StudioError("No province could take a settlement: " + ", ".join(thin[:10]) +
                          " are too thin; widen them first.")
    with doc.step(f"put {len(plan)} province(s)' settlements right"):
        for r, tiles in widen:
            _write(doc, "regions", np.array([t[0] for t in tiles]), np.array([t[1] for t in tiles]), r.rgb)
        for r, mine, spot in plan:
            for p in mine:
                if p != spot:
                    _write(doc, "regions", np.array([p[0]]), np.array([p[1]]), r.rgb)
                    cleared += 1
            if spot not in mine:
                _write(doc, "regions", np.array([spot[0]]), np.array([spot[1]]), vocab.SETTLEMENT_RGB)
                if mine:
                    moved += 1
                else:
                    placed += 1
    msg = f"{placed} settlement(s) placed, {moved} moved to good ground, {max(0, cleared - moved)} extra removed."
    if widen:
        msg += (f" {len(widen)} too-thin province(s) widened by {sum(len(t) for _, t in widen)} tile(s) taken "
                f"from their neighbours: {', '.join(doc.label(r.name) for r, _ in widen[:8])}.")
    if thin:
        msg += f" {len(thin)} province(s) have no tile a settlement can stand on: {', '.join(thin[:8])}."
    return msg


# -- ports ------------------------------------------------------------------------
def _ports(doc: MapDoc) -> Dict[str, List[Tuple[int, int]]]:
    out: Dict[str, List[Tuple[int, int]]] = {}
    for m in doc.markers():
        if m.kind == "port" and m.region:
            out.setdefault(m.region, []).append((m.x, m.y))
    return {k: v for k, v in out.items() if len(v) > 1}


def port_count(doc: MapDoc) -> int:
    return len(_ports(doc))


def repair_ports(doc: MapDoc) -> str:
    extra = _ports(doc)
    if not extra:
        return "No province has more than one port."
    n = 0
    with doc.step(f"remove extra ports of {len(extra)} province(s)"):
        for name, ps in extra.items():
            r = doc.region_named[name]

            def seaside(p):
                return any(doc.on_map(p[0] + dx, p[1] + dy) and doc.water[p[1] + dy, p[0] + dx]
                           for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)))
            keep = next((p for p in ps if seaside(p)), ps[0])
            for p in ps:
                if p != keep:
                    _write(doc, "regions", np.array([p[0]]), np.array([p[1]]), r.rgb)
                    n += 1
    return f"{n} extra port(s) removed; each province keeps one."


# -- colours ------------------------------------------------------------------------
def _unknown_keys(doc: MapDoc, code: str) -> Tuple[np.ndarray, np.ndarray]:
    from .paint import closed_colours
    allowed = closed_colours(doc, code)
    if allowed is None or not doc.usable(code):
        return np.zeros((0,), dtype=np.int64), np.zeros((0,), dtype=np.int64)
    keys = doc.tile_keys(code)
    bad = ~np.isin(keys, allowed)
    return np.nonzero(bad)


def unknown_count(doc: MapDoc, code: str) -> int:
    return int(len(_unknown_keys(doc, code)[0]))


def _nearest(rgb, choices) -> Tuple[int, int, int]:
    arr = np.array([c for c in choices], dtype=np.int32)
    d = ((arr - np.array(rgb, dtype=np.int32)) ** 2).sum(axis=1)
    return tuple(int(v) for v in arr[int(np.argmin(d))])


def repair_ground(doc: MapDoc) -> str:
    ys, xs = _unknown_keys(doc, "ground_types")
    if not len(xs):
        return "Every ground colour is a real ground type."
    keys = doc.tile_keys("ground_types")
    water = set(vocab.WATER_GROUND)
    land_c = [s.rgb for s in vocab.GROUND_TYPES if s.code not in water]
    sea_c = [s.rgb for s in vocab.GROUND_TYPES if s.code in water and s.code != "impassable_sea"]
    groups: Dict[Tuple[int, bool], List[int]] = {}
    for i, (x, y) in enumerate(zip(xs.tolist(), ys.tolist())):
        groups.setdefault((int(keys[y, x]), bool(doc.water[y, x])), []).append(i)
    with doc.step(f"put {len(xs):,} unknown ground colour(s) right"):
        for (k, wet), idx in groups.items():
            rgb = _nearest(vocab.unpack(k), sea_c if wet else land_c)
            _write(doc, "ground_types", xs[idx], ys[idx], rgb)
    return f"{len(xs):,} tile(s) of {len({k for k, _ in groups})} unknown ground colour(s) set to the nearest ground type."


def repair_features(doc: MapDoc) -> str:
    ys, xs = _unknown_keys(doc, "features")
    if not len(xs):
        return "Every feature colour means something."
    with doc.step(f"clear {len(xs):,} unknown feature colour(s)"):
        _write(doc, "features", xs, ys, vocab.FEATURE["none"].rgb)
    return f"{len(xs):,} tile(s) of unknown feature colours set to no feature."


def _specks(doc: MapDoc) -> List[int]:
    declared = set(doc.region_of_key) | {vocab.SETTLEMENT_KEY, vocab.PORT_KEY}
    sk = doc.sea_key()
    if sk is not None:
        declared.add(sk)
    vals, counts = np.unique(doc.keys, return_counts=True)
    return [int(k) for k, c in zip(vals.tolist(), counts.tolist()) if k not in declared and c <= SPECK]


def speck_count(doc: MapDoc) -> int:
    if not _specks(doc):
        return 0
    return int(np.isin(doc.keys, _specks(doc)).sum())


def repair_specks(doc: MapDoc) -> str:
    sp = _specks(doc)
    if not sp:
        return "No stray colours."
    stray = np.isin(doc.keys, sp)
    sea = doc.water_colours().get("regions")
    real = np.isin(doc.keys, list(doc.region_of_key))
    ys, xs = np.nonzero(stray)
    land_x, land_y, land_rgb, sea_x, sea_y, left = [], [], [], [], [], 0
    for x, y in zip(xs.tolist(), ys.tolist()):
        if doc.water[y, x] and sea is not None:
            sea_x.append(x)
            sea_y.append(y)
            continue
        votes: Dict[int, int] = {}
        for r in (1, 2, 3):
            y0, y1, x0, x1 = max(0, y - r), min(doc.height, y + r + 1), max(0, x - r), min(doc.width, x + r + 1)
            win = doc.keys[y0:y1, x0:x1][real[y0:y1, x0:x1]]
            for k in win.tolist():
                votes[k] = votes.get(k, 0) + 1
            if votes:
                break
        if not votes:
            left += 1
            continue
        k = max(votes, key=votes.get)
        land_x.append(x)
        land_y.append(y)
        land_rgb.append(doc.region_of_key[k].rgb)
    with doc.step(f"repaint {len(xs):,} stray province colour tile(s)"):
        if land_x:
            _write(doc, "regions", np.array(land_x), np.array(land_y), np.array(land_rgb, dtype=np.uint8))
        if sea_x:
            _write(doc, "regions", np.array(sea_x), np.array(sea_y), sea)
    msg = f"{len(land_x):,} stray tile(s) joined the province around them, {len(sea_x):,} went back to sea."
    if left:
        msg += f" {left} had no province near enough and were left."
    return msg
