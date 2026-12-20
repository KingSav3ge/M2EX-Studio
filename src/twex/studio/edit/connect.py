"""Connected areas of a boolean grid, labelled in numpy: joined by sides, or
by corners too when asked.

The grid is cut into horizontal runs of True cells. Two runs belong to the
same area when they sit on neighbouring rows and overlap by at least one
column (or, when corners count, meet at one). Overlapping pairs are found
for all rows at once with two sorted searches, and areas are formed by
repeatedly pointing each run at the smallest run it touches (with path halving) until nothing changes. The cost
follows the number of runs, which for map shapes is far smaller than the
number of cells.
"""
from __future__ import annotations

from typing import Tuple

import numpy as np


def _runs(mask: np.ndarray):
    h, w = mask.shape
    m = np.zeros((h, w + 2), dtype=np.int8)
    m[:, 1:-1] = mask
    d = np.diff(m, axis=1)                         # +1 where a run starts, -1 after it ends
    sr, sc = np.nonzero(d == 1)
    er, ec = np.nonzero(d == -1)
    # both lists are in row-major order, so the i-th start pairs with the i-th end
    return sr.astype(np.int64), sc.astype(np.int64), ec.astype(np.int64)


def label(mask: np.ndarray, corners: bool = False) -> Tuple[np.ndarray, int]:
    """(labels, count): labels is int32 like ``mask``, 0 outside it and
    1..count for its areas, numbered by first appearance. Areas join by their
    sides, and with ``corners`` at their corners too."""
    mask = np.asarray(mask, dtype=bool)
    h, w = mask.shape
    out = np.zeros((h, w), dtype=np.int32)
    if not mask.any():
        return out, 0
    row, start, end = _runs(mask)
    n = len(row)
    span = w + 1
    start_key = row * span + start
    end_key = row * span + end
    # for each run b on row r+1, the runs a on row r with a.start < b.end and a.end > b.start
    # (with corners, <= and >=: the ends are one past the run's last cell)
    has_above = row > 0
    b_idx = np.nonzero(has_above)[0]
    r_up = row[b_idx] - 1
    lo = np.searchsorted(end_key, r_up * span + start[b_idx], side="left" if corners else "right")
    hi = np.searchsorted(start_key, r_up * span + end[b_idx], side="right" if corners else "left")
    cnt = np.maximum(hi - lo, 0)
    total = int(cnt.sum())
    parent = np.arange(n, dtype=np.int64)
    if total:
        b = np.repeat(b_idx, cnt)
        a = np.repeat(lo, cnt) + (np.arange(total) - np.repeat(np.cumsum(cnt) - cnt, cnt))
        while True:
            pa, pb = parent[a], parent[b]
            small, big = np.minimum(pa, pb), np.maximum(pa, pb)
            moving = small != big
            if not moving.any():
                break
            np.minimum.at(parent, big[moving], small[moving])
            while True:
                nxt = parent[parent]
                if np.array_equal(nxt, parent):
                    break
                parent = nxt
    roots, run_label = np.unique(parent, return_inverse=True)
    # number areas by first appearance (unique() already sorts by root, and a
    # root is the earliest run of its area)
    run_label = run_label.astype(np.int32) + 1
    flat = out.ravel()
    lengths = (end - start).astype(np.intp)                 # counts must fit the machine: a browser is 32-bit
    cells = np.repeat(row * w + start, lengths) + (
        np.arange(int(lengths.sum())) - np.repeat(np.cumsum(lengths) - lengths, lengths))
    flat[cells] = np.repeat(run_label, lengths)
    return out, len(roots)


def touching_edge(mask: np.ndarray) -> np.ndarray:
    """Cells of ``mask`` four-connected to the grid's border."""
    lab, n = label(mask)
    if not n:
        return np.zeros_like(mask, dtype=bool)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    keep = np.zeros(n + 1, dtype=bool)
    keep[edge] = True
    keep[0] = False
    return keep[lab]


def reached_from(mask: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    """Cells of ``mask`` four-connected to any True cell of ``seeds``."""
    lab, n = label(mask)
    if not n:
        return np.zeros_like(mask, dtype=bool)
    hit = np.unique(lab[np.asarray(seeds, dtype=bool) & mask])
    keep = np.zeros(n + 1, dtype=bool)
    keep[hit] = True
    keep[0] = False
    return keep[lab]
