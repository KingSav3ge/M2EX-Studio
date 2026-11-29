"""Resources, forts and watchtowers on the campaign map (descr_strat.txt).

Positions here are image tile coordinates, like everything else in the
editor; they are turned into the file's game coordinates on the way in.
"""
from __future__ import annotations

from dataclasses import dataclass
import random
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..formats.text import TextDoc, strip_comment
from ..game import vocab
from ..game.strat import MapObject
from .mapdoc import MapDoc, StudioError

KINDS = ("resource", "fort", "watchtower")


def resource_types(doc: MapDoc) -> List[str]:
    """Resource types from data/descr_sm_resources.txt (``type <name>``
    lines), else those already on the map."""
    out: List[str] = []
    path = doc.mod.data / "descr_sm_resources.txt"
    if path.is_file():
        for line in TextDoc.read(path).lines:
            w = strip_comment(line).split()
            if len(w) >= 2 and w[0] == "type" and w[1] not in out:
                out.append(w[1])
    if doc.strat:
        for o in doc.strat.objects:
            if o.kind == "resource" and o.type and o.type not in out:
                out.append(o.type)
    return out


def fort_types(doc: MapDoc) -> List[str]:
    found: List[str] = []
    if doc.strat:
        for o in doc.strat.objects:
            if o.kind == "fort" and o.type and o.type not in found:
                found.append(o.type)
    return found


def _need_strat(doc: MapDoc):
    if doc.strat is None:
        raise StudioError("This campaign has no descr_strat.txt to put objects in.")
    return doc.strat


def where_problem(doc: MapDoc, x: int, y: int) -> Optional[str]:
    if not doc.on_map(x, y):
        return "That's off the map."
    if doc.water[y, x]:
        return f"{x},{y} is water; objects go on land."
    if int(doc.keys[y, x]) in (vocab.SETTLEMENT_KEY, vocab.PORT_KEY):
        return f"{x},{y} is a settlement or port."
    return None


def objects_at(doc: MapDoc, x: int, y: int) -> List[MapObject]:
    if doc.strat is None:
        return []
    gx, gy = doc.game_xy(x, y)
    return [o for o in doc.strat.objects if (o.x, o.y) == (gx, gy)]


def add(doc: MapDoc, kind: str, x: int, y: int, type_: str = "", extra: str = "") -> str:
    st = _need_strat(doc)
    if kind not in KINDS:
        raise StudioError(f"{kind} isn't something that can be placed.")
    if kind == "resource" and not type_:
        raise StudioError("Choose the resource's type first.")
    bad = where_problem(doc, x, y)
    if bad:
        raise StudioError(bad)
    gx, gy = doc.game_xy(x, y)
    with doc.step(f"add {kind} {type_}".strip()):
        with doc.edit_text("strat"):
            st.add_object(kind, gx, gy, type_, extra)
    return f"Added a {kind}{' of ' + type_ if type_ else ''} at {x},{y} (game {gx},{gy})."


def move(doc: MapDoc, obj: MapObject, x: int, y: int) -> str:
    st = _need_strat(doc)
    bad = where_problem(doc, x, y)
    if bad:
        raise StudioError(bad)
    gx, gy = doc.game_xy(x, y)
    with doc.step(f"move {obj.kind} {obj.type}".strip()):
        with doc.edit_text("strat"):
            live = next(o for o in st.objects if o.line == obj.line)
            st.move_object(live, gx, gy)
    return f"Moved the {obj.kind} to {x},{y} (game {gx},{gy})."


def delete(doc: MapDoc, obj: MapObject) -> str:
    st = _need_strat(doc)
    with doc.step(f"delete {obj.kind} {obj.type}".strip()):
        with doc.edit_text("strat"):
            live = next(o for o in st.objects if o.line == obj.line)
            st.remove_object(live)
    return f"Deleted the {obj.kind} at game {obj.x},{obj.y}."


@dataclass
class ScatterResult:
    placed: List[Tuple[str, int, int]]          # type, image x, y
    short: Dict[str, int]                       # type -> how many didn't fit


def scatter_plan(doc: MapDoc, counts: Dict[str, int], spacing: int = 4,
                 away_from_settlements: int = 2, provinces: Sequence[str] = (),
                 seed: Optional[int] = None) -> ScatterResult:
    """Where ``counts[type]`` new resources of each type could go: random
    land tiles, not water, impassable, a river or a marker, at least
    ``away_from_settlements`` tiles from any settlement or port and at least
    ``spacing`` tiles from every other resource (old and new), optionally
    only inside ``provinces``."""
    st = _need_strat(doc)
    ok = ~doc.water & ~np.isin(doc.keys, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
    if doc.usable("ground_types"):
        ok &= doc.tile_keys("ground_types") != vocab.GROUND["impassable_land"].key
    if doc.usable("features"):
        ok &= doc.tile_keys("features") == 0
    if provinces:
        keys = [doc.region_named[p].key for p in provinces if p in doc.region_named]
        ok &= np.isin(doc.keys, keys)
    if away_from_settlements > 0:
        marks = np.isin(doc.keys, (vocab.SETTLEMENT_KEY, vocab.PORT_KEY))
        near = marks.copy()
        for _ in range(away_from_settlements):
            g = near.copy()
            g[1:] |= near[:-1]
            g[:-1] |= near[1:]
            g[:, 1:] |= g[:, :-1].copy()
            g[:, :-1] |= g[:, 1:].copy()
            near = g
        ok &= ~near
    ys, xs = np.nonzero(ok)
    rnd = random.Random(seed)
    order = np.random.default_rng(seed).permutation(len(xs))
    # existing resources occupy their cells too
    cell = max(1, spacing)
    taken: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}

    def free(x: int, y: int) -> bool:
        cx, cy = x // cell, y // cell
        for ax in (cx - 1, cx, cx + 1):
            for ay in (cy - 1, cy, cy + 1):
                for px, py in taken.get((ax, ay), ()):
                    if max(abs(px - x), abs(py - y)) < spacing:
                        return False
        return True

    def take(x: int, y: int) -> None:
        taken.setdefault((x // cell, y // cell), []).append((x, y))

    for o in st.objects:
        if o.kind == "resource":
            take(*doc.image_xy(o.x, o.y))
    want = [t for t, n in counts.items() for _ in range(max(0, int(n)))]
    rnd.shuffle(want)
    placed: List[Tuple[str, int, int]] = []
    i = 0
    for t in want:
        while i < len(order):
            j = order[i]
            i += 1
            x, y = int(xs[j]), int(ys[j])
            if free(x, y):
                take(x, y)
                placed.append((t, x, y))
                break
        else:
            break
    short: Dict[str, int] = {}
    got = {}
    for t, _, _ in placed:
        got[t] = got.get(t, 0) + 1
    for t, n in counts.items():
        if got.get(t, 0) < n:
            short[t] = n - got.get(t, 0)
    return ScatterResult(placed, short)


def scatter_apply(doc: MapDoc, res: ScatterResult) -> str:
    st = _need_strat(doc)
    if not res.placed:
        raise StudioError("There's nowhere left that meets those rules.")
    items = [("resource",) + doc.game_xy(x, y) + (t, "") for t, x, y in res.placed]
    with doc.step(f"scatter {len(items)} resource(s)"):
        with doc.edit_text("strat"):
            st.add_objects(items)
    msg = f"Placed {len(items):,} resource(s)."
    if res.short:
        msg += " Not enough room for " + ", ".join(f"{n} {t}" for t, n in res.short.items()) + "."
    return msg
