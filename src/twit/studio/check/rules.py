"""Check map: the rules a campaign map has to keep to.

Each rule is a function that looks at the open document and yields
findings. Severity says what happens in the game:

  fatal   the game crashes, refuses to load, or the thing silently doesn't
          exist (a province with no settlement)
  warn    something plays wrong or looks wrong
  note    worth knowing, often harmless (vanilla has some)

Rules work on whole tile grids with numpy, so a 3000 x 3000 map is checked
in seconds. Where a long list of the same finding would only bury the rest,
the first ``ROW_MAX`` are listed and the remainder counted in one line.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import numpy as np

from ..edit import connect, paint
from ..edit.mapdoc import MapDoc
from ..game import vocab
from ..game.terrain import tile_view

ROW_MAX = 200
CROSSING_LIMIT = 15          # grey levels between a ford and the land a battle sits on
CROSSING_REACH = 2           # a battle uses the 5 x 5 tiles around it
TRIUMPH_USUAL = 5
FARMING_RANGE = (0, 7)


@dataclass
class Finding:
    rule: str
    severity: str
    message: str
    tile: Optional[Tuple[int, int]] = None      # image tile coordinates
    file: str = ""                              # path relative to the mod
    line: int = 0                               # 1-based
    fix: str = ""                               # code of a fix that clears it


@dataclass
class Rule:
    code: str
    label: str
    severity: str
    fn: Callable[[MapDoc], Iterable[Finding]]
    fix: str = ""


RULES: List[Rule] = []


def rule(code: str, label: str, severity: str, fix: str = ""):
    def wrap(fn):
        RULES.append(Rule(code, label, severity, fn, fix))
        return fn
    return wrap


def _rel(doc: MapDoc, name: str) -> str:
    obj = doc.texts.get(name)
    if obj is None:
        return ""
    path = doc._doc_of(name).path
    return doc.mod.rel(path) if path else ""


def _layer_rel(doc: MapDoc, code: str) -> str:
    return doc.mod.rel(doc.layers[code].path)


def _capped(items: List[Finding], more: str) -> Iterable[Finding]:
    for f in items[:ROW_MAX]:
        yield f
    if len(items) > ROW_MAX:
        rest = items[ROW_MAX]
        yield Finding(rest.rule, rest.severity, more.format(n=len(items) - ROW_MAX),
                      rest.tile, rest.file, rest.line, rest.fix)


# ---------------------------------------------------------------------------
# layers and region colours

@rule("layer.size", "Layer images of the wrong size or unreadable", "fatal")
def _layer_size(doc: MapDoc):
    for code, layer in doc.layers.items():
        if layer.problem:
            yield Finding("layer.size", "fatal" if layer.spec.required else "warn",
                          layer.problem, file=_layer_rel(doc, code))


@rule("layer.colour_cap", "More region colours than the vanilla engine numbers", "note")
def _colour_cap(doc: MapDoc):
    n = len(np.unique(doc.keys))
    if n > vocab.VANILLA_REGION_LIMIT:
        yield Finding("layer.colour_cap", "note",
                      f"map_regions.tga has {n} colours (markers and sea included). The vanilla "
                      f"engine stops at {vocab.VANILLA_REGION_LIMIT}; M2EX lifts that limit, so "
                      f"this only matters if the mod must also run without M2EX.",
                      file=_layer_rel(doc, "regions"))


@rule("region.duplicate_colour", "Two provinces with the same colour", "fatal")
def _dup_colour(doc: MapDoc):
    seen: Dict[int, str] = {}
    for r in doc.provinces():
        if r.key in seen:
            yield Finding("region.duplicate_colour", "fatal",
                          f"{r.name} has the same colour as {seen[r.key]} (%d %d %d); the game "
                          f"can't tell their tiles apart." % r.rgb,
                          file=_rel(doc, "regions"), line=r.lines.get("rgb", 0) + 1)
        seen.setdefault(r.key, r.name)


@rule("region.reserved_colour", "A province in a marker colour", "fatal")
def _reserved(doc: MapDoc):
    for r in doc.provinces():
        if r.key in (vocab.SETTLEMENT_KEY, vocab.PORT_KEY):
            yield Finding("region.reserved_colour", "fatal",
                          f"{r.name} is declared as %d %d %d, which is the "
                          f"{'settlement' if r.key == vocab.SETTLEMENT_KEY else 'port'} marker "
                          f"colour." % r.rgb,
                          file=_rel(doc, "regions"), line=r.lines.get("rgb", 0) + 1)


@rule("region.no_pixels", "A province with no tiles", "warn")
def _no_pixels(doc: MapDoc):
    present = set(np.unique(doc.keys).tolist())
    items = []
    for r in doc.provinces():
        if r.key not in present:
            items.append(Finding(
                "region.no_pixels", "warn",
                f"{doc.label(r.name)} ({r.name}) is declared but no tile of map_regions.tga is its "
                f"colour. M2EX skips such a record (it counts the provinces from the map); the "
                f"original engine may crash on it. Paint it or delete the record.",
                file=_rel(doc, "regions"), line=r.lines.get("name", 0) + 1))
    return _capped(items, "... and {n:,} more provinces with no tiles.")


@rule("region.undeclared", "Colours on the map no province declares", "fatal")
def _undeclared(doc: MapDoc):
    declared = set(doc.region_of_key) | {vocab.SETTLEMENT_KEY, vocab.PORT_KEY}
    sk = doc.sea_key()
    if sk is not None:
        declared.add(sk)
    keys = doc.keys.ravel()
    vals, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    land = np.bincount(inv, weights=(~doc.water.ravel()).astype(np.float64), minlength=len(vals))
    for i, k in enumerate(vals.tolist()):
        if k in declared:
            continue
        hit = np.nonzero(keys == k)[0][0]
        tile = (int(hit % doc.width), int(hit // doc.width))
        rgb = vocab.unpack(k)
        if land[i] == 0:
            yield Finding("region.undeclared", "note",
                          "%d %d %d is on %d sea tile(s) and no province declares it; it reads as "
                          "another shade of sea." % (*rgb, counts[i]), tile,
                          _layer_rel(doc, "regions"))
        else:
            yield Finding("region.undeclared", "fatal",
                          "%d %d %d covers %d tile(s), %d of them land, and no province in "
                          "descr_regions.txt has that colour." % (*rgb, counts[i], int(land[i])),
                          tile, _layer_rel(doc, "regions"))


@rule("region.record", "Province record values", "warn")
def _record(doc: MapDoc):
    rf = _rel(doc, "regions")
    for p in doc.regions_file.problems:
        if "same colour" in p:
            continue
        sev = "fatal" if "incomplete" in p or "no record around it" in p else "warn"
        yield Finding("region.record", sev, p, file=rf,
                      line=int(p.split()[1].rstrip(":")) if p.startswith("line ") else 0)
    odd_triumph: Dict[int, List] = {}
    high_farming: List = []
    for r in doc.provinces():
        if r.wasteland:                       # the rest of a wasteland's record is read but ignored
            continue
        line = r.lines.get("religions", r.lines.get("name", 0)) + 1
        if "religions" in r.lines:
            total = sum(v for _, v in r.religions)
            if total != 100:
                yield Finding("region.record", "fatal",
                              f"{r.name}: its religion percentages add up to {total}; the game "
                              f"crashes on load unless they total 100.", file=rf, line=line,
                              fix="region_values" if total > 0 else "")
            for name, v in r.religions:
                if v < 0:
                    yield Finding("region.record", "fatal",
                                  f"{r.name}: {name} is {v}%; a percentage can't be negative.",
                                  file=rf, line=line, fix="region_values")
        if "triumph" in r.lines and r.triumph != TRIUMPH_USUAL:
            odd_triumph.setdefault(r.triumph, []).append(r)
        twice = sorted({x for x in r.resources if r.resources.count(x) > 1})
        if twice:
            yield Finding("region.record", "warn",
                          f"{r.name}: {', '.join(twice)} listed twice in its resources.",
                          file=rf, line=r.lines.get("resources", 0) + 1, fix="region_values")
        lo, hi = FARMING_RANGE
        if "farming" in r.lines:
            if r.farming < lo:
                yield Finding("region.record", "warn",
                              f"{r.name}: farming level {r.farming} is below 0.", file=rf,
                              line=r.lines["farming"] + 1, fix="region_values")
            elif r.farming > hi:
                high_farming.append(r)
    # unusual values come in batches in real mods: one finding per batch
    for value, rs in sorted(odd_triumph.items()):
        names = ", ".join(r.name for r in rs[:5]) + (f" and {len(rs) - 5:,} more" if len(rs) > 5 else "")
        yield Finding("region.record", "warn",
                      f"{len(rs):,} province(s) have triumph value {value} ({names}). Vanilla writes "
                      f"{TRIUMPH_USUAL}, and Geomod's manual says other values may cause a crash; if the "
                      f"game runs with these, they are fine.", file=rf, line=rs[0].lines["triumph"] + 1)
    if high_farming:
        rs = high_farming
        top = max(r.farming for r in rs)
        names = ", ".join(f"{r.name} {r.farming}" for r in rs[:5]) + \
            (f" and {len(rs) - 5:,} more" if len(rs) > 5 else "")
        yield Finding("region.record", "note",
                      f"{len(rs):,} province(s) have a farming level above {FARMING_RANGE[1]}, up to {top} "
                      f"({names}). Vanilla and the usual mods stay within 0-{FARMING_RANGE[1]}; nothing "
                      f"documents a ceiling.", file=rf, line=rs[0].lines["farming"] + 1)


@rule("region.settlement_twice", "One settlement name for several provinces", "warn")
def _settlement_name_twice(doc: MapDoc):
    rf = _rel(doc, "regions")
    by: Dict[str, List] = {}
    for r in doc.provinces():
        if not r.wasteland:
            by.setdefault(r.settlement, []).append(r)
    for name, rs in sorted(by.items()):
        if len(rs) > 1:
            yield Finding("region.settlement_twice", "warn",
                          f"The settlement name {name} is used by {len(rs)} provinces "
                          f"({', '.join(r.name for r in rs[:6])}{'...' if len(rs) > 6 else ''}). The game, "
                          f"the names file and scripts know settlements by name, so each needs its own.",
                          file=rf, line=rs[1].lines.get("settlement", 0) + 1)


# ---------------------------------------------------------------------------
# settlements and ports

def _marker_table(doc: MapDoc):
    ms = doc.markers()
    owned: Dict[Tuple[str, str], List] = {}
    for m in ms:
        if m.region:
            owned.setdefault((m.region, m.kind), []).append(m)
    return ms, owned


@rule("marker.no_settlement", "A province with no settlement pixel", "fatal")
def _no_settlement(doc: MapDoc):
    _, owned = _marker_table(doc)
    present = set(np.unique(doc.keys).tolist())
    for r in doc.provinces():
        if r.wasteland:                       # M2EX: a wasteland has no settlement
            continue
        if r.key in present and (r.name, "settlement") not in owned:
            ys, xs = np.nonzero(doc.keys == r.key)
            yield Finding("marker.no_settlement", "fatal",
                          f"{doc.label(r.name)} has no settlement pixel (black) beside its "
                          f"tiles; every province needs exactly one.",
                          (int(xs[len(xs) // 2]), int(ys[len(ys) // 2])), _layer_rel(doc, "regions"),
                          fix="settlement_place")


@rule("marker.extra", "A province with more than one settlement or port", "fatal")
def _extra(doc: MapDoc):
    _, owned = _marker_table(doc)
    for (name, kind), ms in owned.items():
        if len(ms) > 1:
            where = ", ".join(f"{m.x},{m.y}" for m in ms[:6])
            why = (" M2EX stops building the map with \"we already have a port position in this "
                   "region\".") if kind == "port" else ""
            yield Finding("marker.extra", "fatal",
                          f"{doc.label(name)} has {len(ms)} {kind} pixels ({where}); a province "
                          f"has one.{why}", (ms[1].x, ms[1].y), _layer_rel(doc, "regions"),
                          fix="port_extra" if kind == "port" else "settlement_place")


def _seaside(doc: MapDoc, x: int, y: int) -> bool:
    return any(doc.on_map(x + dx, y + dy) and doc.water[y + dy, x + dx] for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)))


@rule("marker.orphan", "A settlement or port pixel belonging to no province", "fatal", fix="marker_orphan")
def _orphan(doc: MapDoc):
    ms, _ = _marker_table(doc)
    for m in ms:
        if m.region is None:
            why = ("no province tile is beside it" if m.kind == "settlement" else
                   "the game can't work out which side faces the sea, so no province gets it")
            yield Finding("marker.orphan", "fatal",
                          f"The {m.kind} pixel at {m.x},{m.y} belongs to no province: {why}.",
                          (m.x, m.y), _layer_rel(doc, "regions"),
                          fix="port_coast" if m.kind == "port" and not _seaside(doc, m.x, m.y) else "marker_orphan")


def _marker_faults(doc: MapDoc):
    out = {"marker.ground": [], "marker.feature": [], "marker.sea": [], "port.inland": []}
    ground = doc.tile_keys("ground_types") if doc.usable("ground_types") else None
    feats = doc.tile_keys("features") if doc.usable("features") else None
    bad_ground = {vocab.GROUND[c].key: vocab.GROUND[c].label for c in vocab.NO_STANDING_GROUND}
    bad_feat = {vocab.FEATURE[c].key: vocab.FEATURE[c].label for c in vocab.NOT_UNDER_MARKERS}
    rel = _layer_rel(doc, "regions")
    for m in doc.markers():
        who = f"{doc.label(m.region)}'s {m.kind}" if m.region else f"The {m.kind}"
        if ground is not None and int(ground[m.y, m.x]) in bad_ground:
            wet_ground = int(ground[m.y, m.x]) in {vocab.GROUND[c].key for c in vocab.WATER_GROUND}
            out["marker.ground"].append(Finding(
                "marker.ground", "warn" if (m.kind == "port" and wet_ground) else "fatal",
                f"{who} at {m.x},{m.y} stands on {bad_ground[int(ground[m.y, m.x])].lower()} "
                f"ground, which nothing can stand on.", (m.x, m.y), rel,
                fix="settlement_place" if m.kind == "settlement" else ""))
        if feats is not None and int(feats[m.y, m.x]) in bad_feat:
            out["marker.feature"].append(Finding(
                "marker.feature", "fatal",
                f"{who} at {m.x},{m.y} stands on a {bad_feat[int(feats[m.y, m.x])].lower()}; the "
                f"game goes back to the menu when it loads that.", (m.x, m.y), rel,
                fix="settlement_place" if m.kind == "settlement" else ""))
        if doc.water[m.y, m.x]:
            out["marker.sea"].append(Finding(
                "marker.sea", "fatal",
                f"{who} at {m.x},{m.y} is on a tile the heights map makes water.", (m.x, m.y),
                _layer_rel(doc, "heights"), fix="heights_black"))
        if m.kind == "port":
            near = [(m.x + dx, m.y + dy) for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1))]
            if not any(doc.on_map(a, b) and doc.water[b, a] for a, b in near):
                out["port.inland"].append(Finding(
                    "port.inland", "fatal",
                    f"{who} at {m.x},{m.y} has no sea beside it, so no ship can use it.",
                    (m.x, m.y), rel, fix="port_coast"))
    return out


@rule("marker.ground", "A settlement or port on ground nothing can stand on", "fatal")
def _m_ground(doc):
    return _marker_faults(doc)["marker.ground"]


@rule("marker.feature", "A settlement or port on a river or volcano", "fatal")
def _m_feature(doc):
    return _marker_faults(doc)["marker.feature"]


@rule("marker.sea", "A settlement or port on a water tile", "fatal")
def _m_sea(doc):
    return _marker_faults(doc)["marker.sea"]


@rule("port.inland", "A port with no sea beside it", "fatal", fix="port_coast")
def _m_inland(doc):
    return _marker_faults(doc)["port.inland"]


# ---------------------------------------------------------------------------
# colours on the other layers

def _unknown(doc: MapDoc, code: str, rule_code: str, what: str):
    if not doc.usable(code):
        return
    allowed = paint.closed_colours(doc, code)
    if allowed is None:
        return
    keys = doc.tile_keys(code)
    bad = ~np.isin(keys, allowed)
    if not bad.any():
        return
    vals, counts = np.unique(keys[bad], return_counts=True)
    for k, c in sorted(zip(vals.tolist(), counts.tolist()), key=lambda t: -t[1])[:ROW_MAX]:
        ys, xs = np.nonzero(keys == k)
        yield Finding(rule_code, "fatal",
                      "%d %d %d is on %d tile(s) of %s and isn't a %s colour."
                      % (*vocab.unpack(k), c, doc.layers[code].spec.file, what),
                      (int(xs[0]), int(ys[0])), _layer_rel(doc, code),
                      fix={"ground_types": "ground_nearest", "features": "feature_none",
                           "climates": "climate_nearest"}.get(code, ""))


@rule("feature.unknown", "Feature colours that mean nothing", "fatal")
def _feat_unknown(doc):
    return _unknown(doc, "features", "feature.unknown", "feature")


@rule("ground.unknown", "Ground colours that mean nothing", "fatal")
def _ground_unknown(doc):
    return _unknown(doc, "ground_types", "ground.unknown", "ground type")


@rule("climate.unknown", "Climate colours the mod doesn't declare", "fatal", fix="climate_nearest")
def _climate_unknown(doc):
    return _unknown(doc, "climates", "climate.unknown", "declared climate")


# ---------------------------------------------------------------------------
# rivers and fords

def _rivers(doc: MapDoc):
    by: Dict[str, List[Finding]] = {}
    rel = _layer_rel(doc, "features")
    for w in paint.river_warnings(doc, None, limit=ROW_MAX):
        by.setdefault(w.rule, []).append(Finding(w.rule, "warn", w.message, w.tile, rel))
    return by


_RIVER_CACHE: Dict[int, Dict] = {}


def _river_rule(code: str):
    def fn(doc: MapDoc):
        key = id(doc)
        cache = _RIVER_CACHE.get(key)
        if cache is None or cache.get("_version") != len(doc.undo_steps):
            cache = _rivers(doc)
            cache["_version"] = len(doc.undo_steps)
            _RIVER_CACHE.clear()
            _RIVER_CACHE[key] = cache
        return cache.get(code, [])
    return fn


for _code, _label in (("river.diagonal", "Rivers joined only at a corner"),
                      ("river.isolated", "A river tile on its own"),
                      ("river.rejoin", "A river that splits and joins again"),
                      ("river.fourway", "A river tile with river on all four sides"),
                      ("river.no_source", "A river with no source")):
    rule(_code, _label, "warn")(_river_rule(_code))


def fords_in_sea(doc: MapDoc) -> List[Tuple[int, int]]:
    """River crossings whose own height reads water and whose four
    neighbours are all water: a speck of land in open sea."""
    if not doc.usable("features") or not doc.usable("heights"):
        return []
    fk = doc.tile_keys("features")
    ford = fk == vocab.FEATURE["river_crossing"].key
    hv = doc.tiles("heights")
    r, g, b = hv[..., 0], hv[..., 1], hv[..., 2]
    height_wet = ((r == 0) & (g == 0) & (b == 0)) | (r != g) | (g != b)
    w = doc.water
    around = np.zeros_like(w)
    around[1:-1, 1:-1] = w[:-2, 1:-1] & w[2:, 1:-1] & w[1:-1, :-2] & w[1:-1, 2:]
    ys, xs = np.nonzero(ford & height_wet & around)
    return list(zip(xs.tolist(), ys.tolist()))


@rule("feature.ford_in_sea", "A river crossing in open water", "warn", fix="ford_none")
def _ford_sea(doc: MapDoc):
    rel = _layer_rel(doc, "features")
    items = [Finding("feature.ford_in_sea", "warn",
                     f"The river crossing at {x},{y} has water on all four sides and its own "
                     f"height reads water. A crossing is never treated as sea, so this is a "
                     f"speck of land in the ocean.", (x, y), rel, fix="ford_none")
             for x, y in fords_in_sea(doc)]
    return _capped(items, "... and {n:,} more crossings in open water.")


def land_heights(doc: MapDoc) -> np.ndarray:
    """map_heights as one int per pixel: its grey level on land, 0 on water."""
    px = doc.layers["heights"].pixels
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    grey = (r == g) & (g == b)
    return np.where(grey, r, 0).astype(np.int32)


def crossing_offsets(doc: MapDoc, land: Optional[np.ndarray] = None):
    """(x, y, height, average of the land around it) for every river
    crossing on land. A battle is built from the 5 x 5 tiles around it,
    whose corners are the 11 x 11 heights pixels around the tile's centre."""
    if not doc.usable("features") or not doc.usable("heights"):
        return []
    land = land_heights(doc) if land is None else land
    fk = doc.tile_keys("features")
    ys, xs = np.nonzero(fk == vocab.FEATURE["river_crossing"].key)
    if not len(xs):
        return []
    # the window of corners around each crossing, gathered at once (a few
    # crossings on a huge map: far cheaper than summed-area tables of it all)
    vh, vw = land.shape
    reach = 2 * CROSSING_REACH
    span = np.arange(-reach, reach + 3)
    tot = np.zeros(len(xs), np.int64)
    cnt = np.zeros(len(xs), np.int64)
    for s0 in range(0, len(xs), 20000):
        yy = 2 * ys[s0:s0 + 20000, None, None] + span[None, :, None]
        xx = 2 * xs[s0:s0 + 20000, None, None] + span[None, None, :]
        inside = (yy >= 0) & (yy < vh) & (xx >= 0) & (xx < vw)
        vals = land[np.clip(yy, 0, vh - 1), np.clip(xx, 0, vw - 1)].astype(np.int64) * inside
        tot[s0:s0 + 20000] = vals.sum(axis=(1, 2))
        cnt[s0:s0 + 20000] = ((vals > 0) & inside).sum(axis=(1, 2))
    h = land[2 * ys + 1, 2 * xs + 1]
    ok = (h > 0) & (cnt > 0)
    mean = np.where(cnt > 0, tot / np.maximum(cnt, 1), 0)
    return [(int(x), int(y), int(hh), float(m)) for x, y, hh, m, k in zip(xs, ys, h, mean, ok) if k]


@rule("feature.crossing_uneven", "A river crossing on uneven ground", "warn", fix="crossing_smooth")
def _crossing(doc: MapDoc):
    rel = _layer_rel(doc, "heights")
    items = []
    for x, y, h, mean in crossing_offsets(doc):
        if abs(mean - h) > CROSSING_LIMIT:
            side = "above" if mean > h else "below"
            items.append(Finding(
                "feature.crossing_uneven", "warn",
                f"The river crossing at {x},{y} is at height {h} and the land around it averages "
                f"{mean:.0f}, {abs(mean - h):.0f} {side}. A battle here is built on that average, "
                f"so the bridge doesn't meet its banks.", (x, y), rel, fix="crossing_smooth"))
    return _capped(items, "... and {n:,} more crossings on uneven ground.")


def ambiguous_tiles(doc: MapDoc) -> List[Tuple[int, int]]:
    """Tiles whose height is pure black (which the game reads as water)
    while their ground type says land."""
    if not doc.usable("heights") or not doc.usable("ground_types"):
        return []
    hv = doc.tiles("heights")
    black = (hv == 0).all(axis=2)
    g = doc.tile_keys("ground_types")
    wet_g = np.isin(g, [vocab.GROUND[c].key for c in vocab.WATER_GROUND])
    known = np.isin(g, [s.key for s in vocab.GROUND_TYPES])
    ys, xs = np.nonzero(black & known & ~wet_g)
    return list(zip(xs.tolist(), ys.tolist()))


@rule("height.ambiguous", "Pure black heights on land", "warn", fix="heights_black")
def _ambiguous(doc: MapDoc):
    rel = _layer_rel(doc, "heights")
    items = [Finding("height.ambiguous", "warn",
                     f"The tile at {x},{y} is land on the ground-type map but pure black on the "
                     f"heights map, which the game reads as water.", (x, y), rel, fix="heights_black")
             for x, y in ambiguous_tiles(doc)]
    return _capped(items, "... and {n:,} more pure-black land tiles.")


# ---------------------------------------------------------------------------
# descr_strat.txt

@rule("strat.parse", "Lines in descr_strat.txt that won't read as intended", "warn")
def _strat_parse(doc: MapDoc):
    if doc.strat is None:
        return
    from ..game.strat import lint
    rel = _rel(doc, "strat")
    items = [Finding("strat.parse", "warn", msg, file=rel, line=i + 1) for i, msg in lint(doc.strat.doc)]
    return _capped(items, "... and {n:,} more lines like that.")


@rule("strat.faction_after_diplomacy", "A faction listed after the diplomacy section", "fatal")
def _faction_order(doc: MapDoc):
    st = doc.strat
    if st is None or st.diplomacy_line is None:
        return
    for f in st.factions:
        if f.start > st.diplomacy_line:
            yield Finding("strat.faction_after_diplomacy", "fatal",
                          f"The faction {f.name} starts on line {f.start + 1}, after the diplomacy "
                          f"section (line {st.diplomacy_line + 1}). The game has stopped reading "
                          f"factions by then, so it has no settlements, characters or armies.",
                          file=_rel(doc, "strat"), line=f.start + 1)


def nearest_land(doc: MapDoc, x: int, y: int, radius: int = 256) -> Optional[Tuple[int, int]]:
    """The closest land tile to (x, y), or None within ``radius``."""
    for r in (4, 16, 64, radius):
        x0, x1 = max(0, x - r), min(doc.width - 1, x + r)
        y0, y1 = max(0, y - r), min(doc.height - 1, y + r)
        dry = ~doc.water[y0:y1 + 1, x0:x1 + 1]
        if dry.any():
            yy, xx = np.nonzero(dry)
            d = (xx + x0 - x) ** 2 + (yy + y0 - y) ** 2
            i = int(np.argmin(d))
            return int(xx[i] + x0), int(yy[i] + y0)
    return None


@rule("strat.object_position", "A resource, fort or watchtower off the map or in the sea", "warn",
      fix="object_position")
def _object_position(doc: MapDoc):
    st = doc.strat
    if st is None:
        return
    rel = _rel(doc, "strat")
    items = []
    for o in st.objects:
        x, y = doc.image_xy(o.x, o.y)
        name = f"{o.kind} {o.type}".strip()
        if not doc.on_map(x, y):
            items.append(Finding("strat.object_position", "fatal",
                                 f"The {name} at {o.x},{o.y} is off the {doc.width} x {doc.height} map.",
                                 None, rel, o.line + 1, fix="object_position"))
        elif doc.water[y, x]:
            near = nearest_land(doc, x, y)
            where = f" The nearest land is at {doc.game_xy(*near)[0]},{doc.game_xy(*near)[1]}." if near else ""
            items.append(Finding("strat.object_position", "warn",
                                 f"The {name} at {o.x},{o.y} is on a water tile; nothing on land "
                                 f"can reach it.{where}", (x, y), rel, o.line + 1, fix="object_position"))
    return _capped(items, "... and {n:,} more objects off the map or in the sea.")


@rule("strat.character_position", "A character off the map", "fatal", fix="character_on_map")
def _character_position(doc: MapDoc):
    st = doc.strat
    if st is None:
        return
    for c in st.characters():
        x, y = doc.image_xy(c.x, c.y)
        if not doc.on_map(x, y):
            yield Finding("strat.character_position", "fatal",
                          f"{c.name} ({c.faction}) starts at {c.x},{c.y}, off the map.",
                          None, _rel(doc, "strat"), c.line + 1, fix="character_on_map")


@rule("strat.settlement_region", "A settlement in a province nobody declares", "fatal")
def _settlement_region(doc: MapDoc):
    st = doc.strat
    if st is None:
        return
    for s in st.settlements():
        if not s.region:
            yield Finding("strat.settlement_region", "fatal",
                          f"The settlement block on line {s.start + 1} names no region.",
                          file=_rel(doc, "strat"), line=s.start + 1)
        elif s.region not in doc.region_named:
            yield Finding("strat.settlement_region", "fatal",
                          f"{s.faction} has a settlement in {s.region}, and descr_regions.txt has "
                          f"no province of that name.", file=_rel(doc, "strat"), line=s.start + 1)


@rule("strat.settlement_twice", "A province with two settlement blocks", "fatal")
def _settlement_twice(doc: MapDoc):
    st = doc.strat
    if st is None:
        return
    seen: Dict[str, str] = {}
    for s in st.settlements():
        if s.region in seen:
            yield Finding("strat.settlement_twice", "fatal",
                          f"{s.region} has a settlement for {seen[s.region]} and another for "
                          f"{s.faction}.", file=_rel(doc, "strat"), line=s.start + 1)
        seen.setdefault(s.region, s.faction)


@rule("strat.region_unowned", "A province no faction starts with", "note")
def _unowned(doc: MapDoc):
    st = doc.strat
    if st is None:
        return
    owned = {s.region for s in st.settlements()}
    for r in doc.provinces():
        if r.name not in owned:
            yield Finding("strat.region_unowned", "note",
                          f"No faction's settlement block in {doc.campaign} claims "
                          f"{doc.label(r.name)} ({r.name}), so nobody starts there.",
                          file=_rel(doc, "strat"))


@rule("strat.port_building", "A port building where there is no port", "fatal", fix="port_building_drop")
def _port_building(doc: MapDoc):
    st = doc.strat
    if st is None:
        return
    with_port = {m.region for m in doc.markers() if m.kind == "port" and m.region}
    for s in st.settlements():
        ports = [b for b in s.buildings if "port" in b.split()[0].lower()]
        if ports and s.region in doc.region_named and s.region not in with_port:
            yield Finding("strat.port_building", "fatal",
                          f"{doc.label(s.region)} starts with a {ports[0].split()[-1]} building but "
                          f"has no port pixel, so it has nowhere to stand.",
                          file=_rel(doc, "strat"), line=s.start + 1, fix="port_building_drop")


# ---------------------------------------------------------------------------
# names

@rule("loc.missing", "Names missing from the names or lookup file", "warn", fix="names_add")
def _names(doc: MapDoc):
    names = doc.names.entries()
    lookup = set(doc.lookup.keys()) if doc.lookup is not None else None
    seen = set()
    for r in doc.provinces():
        for key in ((r.name,) if r.wasteland else (r.name, r.settlement)):
            if key in seen:                   # a settlement name shared by several provinces
                continue
            seen.add(key)
            if key not in names:
                yield Finding("loc.missing", "warn",
                              f"{key} has no line in the names file, so the game shows its key.",
                              file=_rel(doc, "names"), fix="names_add")
            if lookup is not None and key not in lookup:
                yield Finding("loc.missing", "note",
                              f"{key} is missing from descr_regions_and_settlement_name_lookup.txt.",
                              file=_rel(doc, "lookup"), fix="names_add")


# ---------------------------------------------------------------------------

@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)
    seconds: Dict[str, float] = field(default_factory=dict)
    failed: Dict[str, str] = field(default_factory=dict)

    def count(self, severity: str) -> int:
        return sum(f.severity == severity for f in self.findings)

    def summary(self) -> str:
        if not self.findings:
            return "No problems found."
        return (f"{self.count('fatal')} fatal, {self.count('warn')} warnings, "
                f"{self.count('note')} notes")


def run(doc: MapDoc, only: Optional[Iterable[str]] = None) -> Report:
    """Every rule (or the ``only`` ones) over ``doc``. A rule that fails is
    reported, never fatal to the run."""
    rep = Report()
    want = set(only) if only else None
    _RIVER_CACHE.clear()
    doc._moddata = None                     # re-read the mod's data files each run
    for r in RULES:
        if want is not None and r.code not in want:
            continue
        t = time.perf_counter()
        try:
            rep.findings += list(r.fn(doc) or [])
        except Exception as exc:                       # a bug in a rule, not in the map
            rep.failed[r.code] = f"{exc.__class__.__name__}: {exc}"
        rep.seconds[r.code] = time.perf_counter() - t
    _RIVER_CACHE.clear()
    order = {"fatal": 0, "warn": 1, "note": 2}
    rep.findings.sort(key=lambda f: order.get(f.severity, 3))
    return rep


def rule_info(code: str) -> Optional[Rule]:
    return next((r for r in RULES if r.code == code), None)


# the whole-mod rules register themselves into RULES
from . import modrules  # noqa: E402,F401
from . import camprules  # noqa: E402,F401
