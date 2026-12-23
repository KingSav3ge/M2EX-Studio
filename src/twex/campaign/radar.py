"""The campaign's small map, radar_map1.tga and radar_map2.tga, drawn from map_regions.tga in the owners' colours.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

Both engines stretch radar_map2.tga over the radar at both zoom levels, so its size in pixels is free. Needs NumPy and
Pillow.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

RGB = Tuple[int, int, int]
SEA: RGB = (52, 78, 104)
UNOWNED: RGB = (128, 128, 128)
WIDEST = 4096


def paint(keys, colours: Dict[int, RGB], land, borders: bool = True, sea: RGB = SEA):
    """The whole map as an RGB array: keys is map_regions.tga as one number a tile (settlements and ports already
    given to their region), colours is a colour for each key, land says which tiles are land."""
    import numpy as np
    vals, inv = np.unique(keys, return_inverse=True)
    table = np.array([colours.get(int(v), UNOWNED) for v in vals], dtype=np.uint8)
    out = table[inv.reshape(keys.shape)]
    out[~land] = sea
    if borders:
        edge = np.zeros(keys.shape, bool)
        same = (keys[:, 1:] == keys[:, :-1]) | ~land[:, 1:] | ~land[:, :-1]
        edge[:, 1:] |= ~same
        same = (keys[1:] == keys[:-1]) | ~land[1:] | ~land[:-1]
        edge[1:] |= ~same
        out[edge] = (out[edge] * 0.6).astype(np.uint8)
    return out


def shrink(img, size: Tuple[int, int]):
    from PIL import Image
    im = Image.fromarray(img, "RGB")
    bigger = size[0] > im.width or size[1] > im.height
    return im.resize(size, Image.NEAREST if bigger else Image.BOX)


def owners(settled: Dict[str, str], colours: Dict[str, RGB], regions) -> Tuple[Dict[int, RGB], List[str]]:
    """key -> colour; regions with no owner."""
    out, none = {}, []
    for r in regions:
        k = r.rgb[0] << 16 | r.rgb[1] << 8 | r.rgb[2]
        who = settled.get(r.name)
        out[k] = colours.get(who or "", UNOWNED)
        if who is None and not r.wasteland:
            none.append(r.name)
    return out, none


def sizes(width: Optional[int], now: Optional[Tuple[int, int]], tiles: Tuple[int, int]) -> Tuple[int, int]:
    """radar_map2's size: as asked, else as it is, else two pixels a tile up to 1024 wide."""
    if width:
        if not 32 <= width <= WIDEST:
            raise ValueError(f"the width goes from 32 to {WIDEST}")
        return width, max(1, round(width * tiles[1] / tiles[0]))
    if now:
        return now
    w = min(1024, tiles[0] * 2)
    return w, max(1, round(w * tiles[1] / tiles[0]))


def colour(text: str) -> Optional[RGB]:
    """A colour line's three numbers: red 121, green 3, blue 3."""
    import re
    got = [int(x) for x in re.findall(r"\d+", text or "")]
    return tuple(got[:3]) if len(got) >= 3 and max(got[:3]) < 256 else None


def files(m, campaign: str, regions_tga, width: Optional[int], borders: bool):
    """({path in the mod: picture}, what was drawn, notes)"""
    import io
    import numpy as np
    from ..formats.mapscan import CITY, PORT
    from ..formats.moddata import parse_sm_factions
    from ..formats.text import read_text
    from ..studio.edit import uiassets
    from ..studio.formats import tga
    px, _layout = tga.read(regions_tga)
    px = px[..., :3].astype(np.int64)
    keys = (px[..., 0] << 16) | (px[..., 1] << 8) | px[..., 2]
    regions = m.regions(campaign)
    known = np.array(sorted({r.rgb[0] << 16 | r.rgb[1] << 8 | r.rgb[2] for r in regions}), dtype=np.int64)
    sea = (px[..., 0] == 41) & ((px[..., 1] == 140) | (px[..., 1] == 141))
    special = [c[0] << 16 | c[1] << 8 | c[2] for c in (CITY, PORT)]
    h, w = keys.shape
    for y, x in zip(*(a.tolist() for a in np.nonzero(np.isin(keys, special)))):
        box = keys[max(0, y - 1):y + 2, max(0, x - 1):x + 2].ravel()
        box = box[np.isin(box, known)]
        if len(box):
            vals, n = np.unique(box, return_counts=True)
            keys[y, x] = vals[n.argmax()]
    sm = m.find("descr_sm_factions.txt")
    cols: Dict[str, RGB] = {}
    for f in parse_sm_factions(read_text(sm)) if sm else ():
        c = colour(str(f.fields.get("primary_colour", "")))
        if c:
            cols[f.name.lower()] = c
    held = {s.region: f.name.lower() for f in m.strat(campaign).factions for s in f.settlements}
    by_key, none = owners(held, cols, regions)
    img = paint(keys, by_key, ~sea, borders)

    def now(name):
        p = m.find(f"world/maps/campaign/{campaign}/{name}")
        return p.read_bytes() if p else None
    old2, old1 = now("radar_map2.tga"), now("radar_map1.tga")
    size = sizes(width, uiassets.load_image(old2).size if old2 else None, (w, h))
    small = uiassets.load_image(old1).size if old1 and not width else (max(1, size[0] // 2), max(1, size[1] // 2))
    out, said = {}, []
    for name, wh, old in (("radar_map2.tga", size, old2), ("radar_map1.tga", small, old1)):
        im = shrink(img, wh)
        if old and uiassets.load_image(old).size == wh:
            data = uiassets.encode_like(name, im.convert("RGBA"), old)
        else:
            b = io.BytesIO()
            im.save(b, format="TGA")
            data = b.getvalue()
        own = m.find(f"world/maps/campaign/{campaign}/{name}", own=True)
        out[m.rel(own) if own else f"data/world/maps/campaign/{campaign}/{name}"] = data
        said.append(f"{name}: {wh[0]} x {wh[1]}")
    notes = []
    if none:
        notes.append(f"{len(none)} region(s) have no owner at the start and are grey: " + ", ".join(none[:8])
                     + (" ..." if len(none) > 8 else ""))
    bare = sorted({o for o in held.values() if o not in cols})
    if bare:
        notes.append("No primary_colour was found for " + ", ".join(bare[:8]) + "; their regions are grey.")
    if abs(size[0] * h - size[1] * w) > 0.02 * size[0] * h:
        notes.append(f"The picture keeps the size it had ({size[0]} x {size[1]}), which isn't the map's shape "
                     f"({w} x {h}). Give a width to draw it in the map's shape.")
    tog = m.find("descr_toggles_ex.txt")
    if tog and any(x.strip().upper().startswith("AERIAL_MAP") for x in read_text(tog).splitlines()):
        notes.append("descr_toggles_ex.txt has an AERIAL_MAP entry: if it names a picture for the radar, the game shows "
                     "that one instead of radar_map2.tga.")
    return out, said, notes
