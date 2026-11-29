"""Times the common operations on a large map. Usage:
    python tests/benchmark.py <mod folder>"""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from m2studio.edit import paint, save, shapes  # noqa: E402
from m2studio.edit.mapdoc import MapDoc  # noqa: E402
from m2studio.game import vocab  # noqa: E402


def timed(out, name, fn):
    t = time.perf_counter()
    r = fn()
    out[name] = round(time.perf_counter() - t, 3)
    print(f"{name:34s} {out[name]:7.3f}s")
    return r


def main(root):
    out = {}
    d = timed(out, "open", lambda: MapDoc(root))
    w, h = d.width, d.height
    out["size"] = f"{w}x{h}"
    rs = d.provinces()
    r = max(rs, key=lambda r: 0)  # first
    ys, xs = np.nonzero(d.keys == rs[0].key)
    cx, cy = int(np.median(xs)), int(np.median(ys))
    other = rs[1].rgb
    pts = [(cx - 40 + i, cy + int(10 * np.sin(i / 5))) for i in range(80)]
    t = timed(out, "brush 9 wide, 80-tile drag (tiles)", lambda: shapes.brush(pts, 9, True, w, h))
    timed(out, "paint that on regions", lambda: paint.fill(d, "regions", t, other))
    timed(out, "paint that on ground types", lambda: paint.fill(d, "ground_types", t, vocab.GROUND["hills"].rgb))
    timed(out, "raise heights there", lambda: paint.heights(d, t, "raise", 4))
    timed(out, "smooth heights there", lambda: paint.heights(d, t, "smooth", 50))
    timed(out, "undo", d.undo)
    timed(out, "redo", d.redo)
    ring = shapes.polygon([(cx - 60, cy - 60), (cx + 60, cy - 60), (cx + 60, cy + 60), (cx - 60, cy + 60)], w, h, outline=1)
    inside = timed(out, "enclosure search (120-tile ring)", lambda: paint.enclosed(d, "regions", vocab.pack(other), ring))
    timed(out, "paint ring and inside", lambda: paint.fill(d, "regions", (np.concatenate([ring[0], inside[0][0]]), np.concatenate([ring[1], inside[0][1]])), other))
    b = timed(out, "bucket (whole province)", lambda: shapes.bucket(d.keys, cx + 200, cy + 200))
    timed(out, "recolour a province", lambda: paint.recolour(d, rs[2].name, paint.free_colour(d)))
    clip = timed(out, "copy 200x200 on 3 layers", lambda: paint.copy_area(d, (cx - 100, cy - 100, cx + 99, cy + 99), ["regions", "heights", "ground_types"]))
    timed(out, "paste it", lambda: paint.paste_area(d, clip, cx + 150, cy - 100))
    timed(out, "markers()", d.markers)
    timed(out, "save plan (regions, heights, ground)", lambda: save.plan(d))
    print(json.dumps(out))
    return out


if __name__ == "__main__":
    main(sys.argv[1])
