"""Sparse signed-height candidates: a list of HGT sample edits made outside
the Studio (DLVA's CANDIDATE.json, schema dlva-caux-eawy-sparse-pair/1),
applied with the Studio's own land-only tools so they undo and save like a
brush stroke.

Only the map_heights.hgt section is read. Each forward row is
``[x, y, offset, old_hex, new_hex]``: y counted from the south edge, offset
``8 + 4 * (width * y + x)``, values as little-endian float32 hex. A candidate
is refused unless every offset agrees with x and y and every sample on the
map still holds the row's old value, so it never lands on a different map.
Other layers in the file (ground types and so on) are ignored.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List

import numpy as np

from ..formats import hgt
from . import paint
from .mapdoc import MapDoc, StudioError

HGT_KEY = "data/world/maps/base/map_heights.hgt"


@dataclass
class HgtCandidate:
    path: Path
    xs: np.ndarray                  # sample x
    ys: np.ndarray                  # sample y, from the south edge
    offsets: np.ndarray
    old: np.ndarray                 # float32
    new: np.ndarray                 # float32
    before_sha: str = ""
    after_sha: str = ""
    ignored: List[str] = None


def _f32(hexes) -> np.ndarray:
    return np.frombuffer(b"".join(bytes.fromhex(h) for h in hexes), dtype="<f4").astype(np.float32)


def read(path) -> HgtCandidate:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        layer = data["layers"][HGT_KEY]
        rows = layer["forward"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise StudioError(f"{path.name} has no map_heights.hgt edits to read ({exc}).") from None
    if not rows:
        raise StudioError(f"{path.name} lists no map_heights.hgt edits.")
    try:
        xs = np.array([int(r[0]) for r in rows], np.int64)
        ys = np.array([int(r[1]) for r in rows], np.int64)
        offs = np.array([int(r[2]) for r in rows], np.int64)
        old, new = _f32(r[3] for r in rows), _f32(r[4] for r in rows)
    except (ValueError, IndexError, TypeError) as exc:
        raise StudioError(f"{path.name}: a map_heights.hgt edit row is malformed ({exc}).") from None
    if len(old) != len(rows) or len(new) != len(rows):
        raise StudioError(f"{path.name}: every value must be 4 bytes of float32 hex.")
    return HgtCandidate(path, xs, ys, offs, old, new, layer.get("before", ""), layer.get("after", ""),
                        [k for k in data.get("layers", {}) if k != HGT_KEY])


def apply(doc: MapDoc, cand: HgtCandidate, label: str = "") -> paint.Result:
    """Apply the candidate to ``doc`` as one undo step. Refused (nothing
    changed) if the map is not the one it was made for."""
    if not doc.signed_usable():
        raise StudioError(doc.signed.problem if doc.signed else "This map has no map_heights.hgt.")
    hh, ww = doc.signed.samples.shape
    if (cand.xs.min() < 0 or cand.xs.max() >= ww or cand.ys.min() < 0 or cand.ys.max() >= hh):
        raise StudioError(f"{cand.path.name} has samples off this map's {ww} x {hh} height grid.")
    want = np.array([hgt.offset(ww, int(x), int(y)) for x, y in zip(cand.xs, cand.ys)], np.int64)
    if not np.array_equal(want, cand.offsets):
        raise StudioError(f"{cand.path.name}: its byte offsets don't match a {ww}-wide grid.")
    now = doc.signed.samples[cand.ys, cand.xs]
    stale = now.view(np.uint32) != cand.old.view(np.uint32)
    if stale.any():
        i = int(np.flatnonzero(stale)[0])
        raise StudioError(f"{int(stale.sum())} of {cand.path.name}'s samples no longer hold their old "
                          f"value (the first at x {int(cand.xs[i])}, y {int(cand.ys[i])}: "
                          f"{float(now[i])} on the map, {float(cand.old[i])} expected); nothing was changed.")
    res = paint.set_signed_samples(doc, cand.xs, cand.ys, cand.new,
                                   label=label or f"signed heights from {cand.path.parent.parent.name or cand.path.name}")
    if cand.ignored:
        res.notes.append("not applied (not signed heights): " + ", ".join(cand.ignored))
    return res
