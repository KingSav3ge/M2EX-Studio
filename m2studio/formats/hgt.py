"""map_heights.hgt: M2EX's signed height grid.

    offset 0   uint32 little-endian  width
    offset 4   uint32 little-endian  height
    offset 8   float32 little-endian samples, width * height of them

Rows run south to north and samples west to east in each row (x fastest), so
sample (x, y) - y counted from the south edge - is at byte
``8 + 4 * (width * y + x)``. The grid is the map's corner grid, 2W+1 x 2H+1
for a W x H tile map, the same points as map_heights.tga. Land is above 0 and
water below it, in game height units.

Arrays here keep the file's own order (row 0 is the south edge). Turning it
the other way up for the screen is the caller's job: ``samples[::-1]`` is a
view with row 0 at the north edge, like a TGA's top row.

A file that is not exactly this - wrong length, a zero or absurd dimension, a
NaN or an infinity - is refused with HgtError rather than read as something
else. Nothing here falls back to the TGA.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

import numpy as np

HEADER = 8
#: the largest side accepted; M2EX maps are far smaller (DLVA: 6801 x 3081)
MAX_SIDE = 1 << 16
DTYPE = np.dtype("<f4")


class HgtError(ValueError):
    """The bytes are not a map_heights.hgt this Studio can trust."""


def offset(width: int, x: int, y: int) -> int:
    """Byte offset of sample (x, y), y from the south edge."""
    return HEADER + 4 * (width * y + x)


def decode(data: bytes, expect: Optional[Tuple[int, int]] = None) -> np.ndarray:
    """The samples as a (height, width) float32 array, row 0 = south edge.

    ``expect`` is the (width, height) the map needs; a file of any other size
    is refused."""
    if len(data) < HEADER:
        raise HgtError(f"is {len(data)} bytes; the 8-byte header alone is longer.")
    w, h = (int(v) for v in np.frombuffer(data, dtype="<u4", count=2))
    if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
        raise HgtError(f"says it is {w} x {h} samples, which is not a usable grid.")
    want = HEADER + 4 * w * h
    if len(data) != want:
        raise HgtError(f"says {w} x {h} samples, which is {want:,} bytes, "
                       f"but the file is {len(data):,} bytes.")
    if expect is not None and (w, h) != tuple(expect):
        raise HgtError(f"is {w} x {h} samples; this map's height grid is "
                       f"{expect[0]} x {expect[1]}.")
    samples = np.frombuffer(data, dtype=DTYPE, offset=HEADER).reshape(h, w)
    bad = ~np.isfinite(samples)
    if bad.any():
        y, x = (int(v[0]) for v in np.nonzero(bad))
        raise HgtError(f"has {int(bad.sum()):,} sample(s) that are not finite numbers, "
                       f"the first at x {x}, y {y} (from the south edge).")
    return samples.astype(np.float32, copy=True)


def encode(samples: np.ndarray) -> bytes:
    """The whole file for a (height, width) array, row 0 = south edge."""
    a = np.asarray(samples)
    if a.ndim != 2 or not a.size:
        raise HgtError("needs a two-dimensional grid of samples.")
    if a.dtype != np.float32:
        raise HgtError("samples must already be float32: converting here would hide rounding.")
    if not np.isfinite(a).all():
        raise HgtError("will not write samples that are not finite numbers.")
    h, w = a.shape
    if not (w <= MAX_SIDE and h <= MAX_SIDE):
        raise HgtError(f"{w} x {h} is too large a grid.")
    return np.array([w, h], dtype="<u4").tobytes() + np.ascontiguousarray(a, dtype=DTYPE).tobytes()


def read(path, expect: Optional[Tuple[int, int]] = None) -> Tuple[np.ndarray, bytes]:
    """``(samples, the file's bytes)``. The bytes are kept so a caller can
    prove a later write is a no-op."""
    data = Path(path).read_bytes()
    try:
        return decode(data, expect), data
    except HgtError as exc:
        raise HgtError(f"{Path(path).name} {exc}") from None


def write(path, samples: np.ndarray) -> bytes:
    data = encode(samples)
    Path(path).write_bytes(data)
    return data
