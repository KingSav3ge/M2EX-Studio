"""One emblem for all of a faction's pictures.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

The picture is fitted into the space the old emblem fills in each file, and saved at that file's own size: the campaign
menu's buttons (plain, greyed, lit and chosen), the big menu symbol, the diplomacy symbol, the loading screen's logo, the
banner on the campaign map and the two logos on the interface sheets. Needs Pillow and NumPy.
"""
from __future__ import annotations

import io
from typing import Dict, List, Optional, Tuple

# file, its size when the game has none, how it looks
FILES = tuple((f"menu/symbols/fe_buttons_{n}/symbol{n}_{{f}}{end}.tga", size, look)
              for n, size in ((48, (59, 59)), (24, (32, 41)))
              for end, look in (("", ""), ("_grey", "grey"), ("_roll", "lit"), ("_select", "chosen"))) + (
    ("menu/symbols/fe_symbols_80/{f}.tga", (90, 90), ""), ("ui/faction_symbols/{f}.tga", (54, 54), ""),
    ("models_strat/textures/#banner_symbol_{f}.tga", (128, 128), ""))
SPRITES = (("logo_index", "ui/strategy.sd.xml"), ("small_logo_index", "ui/shared.sd.xml"))


def box(im) -> Tuple[int, int, int, int]:
    """Where a picture isn't see-through."""
    a = im.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 100 else 0)
    return a.getbbox() or (0, 0) + im.size


def draw(emblem, size: Tuple[int, int], where: Tuple[int, int, int, int], look: str = ""):
    """The emblem inside where, on a see-through picture of that size."""
    from PIL import Image, ImageEnhance, ImageFilter
    w, h = where[2] - where[0], where[3] - where[1]
    k = min(w / emblem.width, h / emblem.height)
    part = emblem.resize((max(1, round(emblem.width * k)), max(1, round(emblem.height * k))), Image.LANCZOS)
    rgb, alpha = part.convert("RGB"), part.getchannel("A")
    if look == "grey":
        rgb = rgb.convert("L").convert("RGB")
    elif look:
        rgb = ImageEnhance.Brightness(rgb).enhance(1.25)
    rgb.putalpha(alpha)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    at = (where[0] + (w - part.width) // 2, where[1] + (h - part.height) // 2)
    out.paste(rgb, at)
    if look == "chosen":
        glow = out.getchannel("A").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
        back = Image.new("RGBA", size, (200, 215, 255, 0))
        back.putalpha(glow)
        out = Image.alpha_composite(back, out)
    return out


def pictures(md, faction: str, look: Dict[str, str], emblem_bytes: bytes,
             whole: bool = False) -> Tuple[Dict[str, bytes], List[str], List[str]]:
    """({path under data: new file}, what was done, what was left and why). md: studio ModData; look: the faction's
    lines in descr_sm_factions.txt; whole: fill each picture instead of the space its old emblem has."""
    from ..studio.edit import uiassets
    from ..studio.edit.mapdoc import StudioError
    from ..studio.edit.sprites import SpriteDefs, cultures_with
    try:
        emblem = uiassets.load_image(emblem_bytes).convert("RGBA")
    except StudioError:
        raise ValueError("that picture can't be read; give a PNG or TGA")
    emblem = emblem.crop(box(emblem))
    out: Dict[str, bytes] = {}
    said: List[str] = []
    left: List[str] = []
    files = [(p.format(f=faction), s, how) for p, s, how in FILES]
    if look.get("loading_logo"):
        files.append((look["loading_logo"].replace("\\", "/"), (128, 128), ""))
    shared = {k for k, n in look.get("_shared", {}).items() if n > 1}
    spaces: Dict[str, tuple] = {}
    for rel, size, how in files:
        if rel == look.get("loading_logo", "").replace("\\", "/") and "loading_logo" in shared:
            left.append(f"{rel}: other factions use this loading logo too; give {faction} one of its own first")
            continue
        old = md.read_any(rel)
        dds = md.read_any(rel + ".dds")
        if dds is not None and (old is None or md.where(rel) != "mod"):
            left.append(f"{rel}.dds: a DDS picture, which TWEX doesn't write here")
            continue
        before = uiassets.load_image(old) if old is not None else None
        base = rel.replace("_select.tga", ".tga").replace("_grey.tga", ".tga").replace("_roll.tga", ".tga")
        if before is not None:
            size = before.size
            spaces.setdefault(base, (size, box(before)))
        known, space = spaces.get(base, (size, None))
        if known != size:
            space = None
        elif space and not whole and min((space[2] - space[0]) / size[0], (space[3] - space[1]) / size[1]) < 0.3:
            left.append(f"{rel}: its old picture is a narrow strip, not an emblem; choose whole pictures to replace it")
            continue
        if space is None or whole:
            edge = max(1, round(min(size) * 0.06))
            space = (edge, edge, size[0] - edge, size[1] - edge)
        out[uiassets._real(md, rel) if old is not None else rel] = _tga(draw(emblem, size, space, how))
        said.append(f"{rel} ({size[0]} x {size[1]})")
    for key, sheet in SPRITES:
        name = look.get(key)
        if not name:
            continue
        if key in shared:
            left.append(f"{name} in {sheet}: other factions use this {key} too")
            continue
        try:
            sp = SpriteDefs.read(md, sheet).find(name)
        except StudioError:
            sp = None
        if sp is None:
            left.append(f"{name}: no such sprite in {sheet}")
            continue
        pages = [f"ui/{c.lower()}/interface/{sp.page.file}" for c in cultures_with(md, sp.page.file)]
        pages += [f"ui/{sp.page.file}"] if md.where(f"ui/{sp.page.file}") else []
        for rel in dict.fromkeys(pages):
            real = uiassets._real(md, rel)
            old = out.get(real) or md.read_any(rel)
            if old is None:
                left.append(f"{rel}: a DDS sheet, which TWEX doesn't write here")
                continue
            sheet_im = uiassets.load_image(old).convert("RGBA")
            was = sheet_im.crop((sp.x, sp.y, sp.x + sp.w, sp.y + sp.h))
            sheet_im.paste(draw(emblem, (sp.w, sp.h), box(was)), (sp.x, sp.y))
            try:
                out[real] = uiassets.encode_like(rel, sheet_im, old)
            except StudioError as e:
                left.append(f"{rel}: {e}")
                continue
            said.append(f"{name} on {rel}")
        if not pages:
            left.append(f"{name}: its sheet {sp.page.file} wasn't found")
    return out, said, left


def _tga(im) -> bytes:
    b = io.BytesIO()
    im.save(b, format="TGA")
    return b.getvalue()


def look_of(text: str, faction: str) -> Optional[Dict[str, str]]:
    """The faction's lines in descr_sm_factions.txt, and in _shared how many factions have the same picture."""
    from ..formats.moddata import parse_sm_factions
    facs = parse_sm_factions(text)
    mine = next((f for f in facs if f.name == faction), None)
    if mine is None:
        return None
    out = {k: str(v) for k, v in mine.fields.items()}
    out["_shared"] = {k: sum(str(f.fields.get(k, "")).lower() == out[k].lower() for f in facs)
                      for k in ("loading_logo", "logo_index", "small_logo_index") if out.get(k)}
    return out
