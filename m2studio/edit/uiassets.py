"""The mod's interface pictures: finding them, and replacing one with a
picture of your own (sized to fit and saved the way the game expects),
copying the game's own into the mod to work on, or going back to the game's.

Pictures are found wherever the game would look: the mod's data folder, the
game's data folder, and the packs. A replacement always goes into the mod,
at the same path, so the game's own files are never touched.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..game.moddata import ModData
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    folders: Tuple[str, ...]          # under data; "{culture}" is each culture
    help: str


CATEGORIES: Tuple[Category, ...] = (
    Category("cards", "Unit cards", ("ui/units",), "ui/units/<faction>/#<dictionary>.tga"),
    Category("info", "Unit info pictures", ("ui/unit_info",), "ui/unit_info/<faction>/<dictionary>_info.tga"),
    Category("buildings", "Building pictures", ("ui/{culture}/buildings",),
             "ui/<culture>/buildings/#<culture>_<level>.tga, and _constructed for the construction picture"),
    Category("portraits", "Portraits", ("ui/{culture}/portraits",), "character portraits, by culture and age"),
    Category("eventpics", "Event pictures", ("ui/{culture}/eventpics",), "pictures in event messages"),
    Category("interface", "Interface sheets", ("ui/{culture}/interface", "ui"),
             "the sheets the interface's buttons and panels are cut from (see Interface sprites)"),
    Category("ancillaries", "Ancillary pictures", ("ui/ancillaries",), "ui/ancillaries/<image>"),
    Category("symbols", "Faction symbols", ("ui/faction_symbols", "loading_screen/symbols"),
             "faction symbols and the loading screen's faction logos"),
    Category("loading", "Loading screens", ("loading_screen",), "loading screen pictures"),
    Category("menu", "Menu pictures", ("menu",), "main menu backgrounds and pictures"),
    Category("other", "Everything else under ui", ("ui",), "every other interface picture"),
)

PICTURE_ENDS = (".tga", ".tga.dds", ".dds", ".png", ".jpg", ".bmp")


def categories() -> List[Category]:
    return list(CATEGORIES)


def pictures(md: ModData, cat: Category) -> List[Tuple[str, str]]:
    """(path, where) of every picture in a category, the mod's copy first."""
    out: Dict[str, str] = {}
    cultures = [c.lower() for c in md.names_of("cultures")] or ["southern_european"]
    for folder in cat.folders:
        targets = [folder.format(culture=c) for c in cultures] if "{culture}" in folder else [folder]
        for t in targets:
            for rel, where in md.list_files(t).items():
                if not rel.endswith(PICTURE_ENDS):
                    continue
                if cat.key == "interface" and t == "ui" and rel.count("/") != 1:
                    continue                           # only the sheets at the top of ui
                if cat.key == "other":
                    if any(rel.startswith(p) for p in ("ui/units/", "ui/unit_info/", "ui/ancillaries/",
                                                       "ui/faction_symbols/")) or \
                            any(f"/{c}/" in "/" + rel for c in cultures):
                        continue
                out.setdefault(rel, where)
    return sorted(out.items())


# -- pictures in and out ---------------------------------------------------------
def load_image(data: bytes):
    """A Pillow image from file bytes (TGA, DDS, PNG, JPG, and a .texture's DDS)."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        return im
    except Exception:
        at = data.find(b"DDS ", 0, 512)
        if at > 0:
            im = Image.open(io.BytesIO(data[at:]))
            im.load()
            return im
        raise StudioError("That picture can't be read.")


def fit(im, size: Tuple[int, int], mode: str = "stretch"):
    """``im`` made exactly ``size``: stretch to it, fit inside it (the rest
    transparent), or fill it (cropping the overflow)."""
    from PIL import Image
    im = im.convert("RGBA")
    w, h = size
    if mode == "stretch" or im.size == (w, h):
        return im.resize((w, h), Image.LANCZOS)
    k = (min if mode == "fit" else max)(w / im.width, h / im.height)
    scaled = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(scaled, ((w - scaled.width) // 2, (h - scaled.height) // 2))
    return out


def encode_like(rel: str, im, original: Optional[bytes] = None) -> bytes:
    """``im`` saved as the file at ``rel`` should be: a TGA (32-bit if the
    original had alpha or there's no original, else 24-bit)."""
    low = rel.lower()
    if low.endswith(".dds") or low.endswith(".texture"):
        raise StudioError(f"{rel.rsplit('/', 1)[-1]} is a DDS picture; the Studio can only write TGA pictures. "
                          f"Edit it in an image editor with DDS support.")
    if not low.endswith(".tga"):
        raise StudioError("Only TGA pictures can be written.")
    keep_alpha = True
    if original is not None:
        try:
            keep_alpha = load_image(original).mode in ("RGBA", "LA", "P")
        except StudioError:
            pass
    buf = io.BytesIO()
    im.convert("RGBA" if keep_alpha else "RGB").save(buf, format="TGA")
    return buf.getvalue()


def recolour(im, hue: float = 0.0, saturation: float = 1.0, brightness: float = 1.0,
             tint: Optional[Tuple[int, int, int]] = None, strength: float = 0.0):
    """Shift the hue (degrees), scale saturation and brightness, and blend
    towards a tint colour; transparency kept."""
    import numpy as np
    from PIL import Image
    a = np.asarray(im.convert("RGBA")).astype(np.float32) / 255.0
    rgb, alpha = a[..., :3], a[..., 3:]
    if hue or saturation != 1.0:
        flat = rgb.reshape(-1, 3)
        hsv = _rgb_to_hsv(flat)
        hsv[:, 0] = (hsv[:, 0] + hue / 360.0) % 1.0
        hsv[:, 1] = np.clip(hsv[:, 1] * saturation, 0, 1)
        rgb = _hsv_to_rgb(hsv).reshape(rgb.shape)
    rgb = np.clip(rgb * brightness, 0, 1)
    if tint is not None and strength > 0:
        t = np.array(tint, dtype=np.float32) / 255.0
        rgb = rgb * (1 - strength) + t * strength
    out = np.concatenate([rgb, alpha], axis=-1)
    return Image.fromarray((out * 255 + 0.5).astype("uint8"), "RGBA")


def _rgb_to_hsv(rgb):
    import numpy as np
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    mx, mn = rgb.max(1), rgb.min(1)
    d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-9
    rc = np.where(m, (mx - r) / np.where(m, d, 1), 0)
    gc = np.where(m, (mx - g) / np.where(m, d, 1), 0)
    bc = np.where(m, (mx - b) / np.where(m, d, 1), 0)
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2.0 + rc - bc, 4.0 + gc - rc))
    h = np.where(m, (h / 6.0) % 1.0, 0)
    s = np.where(mx > 1e-9, d / np.where(mx > 1e-9, mx, 1), 0)
    return np.stack([h, s, mx], 1)


def _hsv_to_rgb(hsv):
    import numpy as np
    h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    i = np.floor(h * 6.0).astype(int) % 6
    f = h * 6.0 - np.floor(h * 6.0)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    choices = [np.stack(c, 1) for c in ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))]
    out = np.zeros_like(hsv)
    for k in range(6):
        out[i == k] = choices[k][i == k]
    return out


# -- plans -----------------------------------------------------------------------
def plan_replace(doc: MapDoc, rel: str, image_bytes: bytes, mode: str = "stretch",
                 size: Optional[Tuple[int, int]] = None) -> SavePlan:
    """Put a picture of your own at ``rel`` in the mod, sized like the
    picture there now (or ``size`` for a new one)."""
    md = ModData(doc.mod.data)
    original = md.read_any(rel)
    if size is None:
        if original is None:
            raise StudioError(f"There's no {rel} to take the size from; give a size.")
        size = load_image(original).size
    im = fit(load_image(image_bytes), size, mode)
    data = encode_like(rel, im, original)
    plan = SavePlan(doc.mod.root, f"replace {rel.rsplit('/', 1)[-1]}")
    action = "write" if md.where(rel) == "mod" else "create"
    plan.changes.append(FileChange(f"data/{_real(md, rel)}", action, data,
                                   f"your picture, {size[0]} x {size[1]}"))
    return plan


def plan_copy_in(doc: MapDoc, rels: List[str]) -> SavePlan:
    """Copy the game's own pictures into the mod (to edit them elsewhere)."""
    md = ModData(doc.mod.data)
    plan = SavePlan(doc.mod.root, "copy pictures into the mod")
    for rel in rels:
        if md.where(rel) == "mod":
            continue
        data = md.read_any(rel)
        if data is None:
            raise StudioError(f"{rel} couldn't be read.")
        plan.changes.append(FileChange(f"data/{rel}", "create", data, "the game's own, to edit"))
    return plan


def plan_revert(doc: MapDoc, rel: str) -> SavePlan:
    """Remove the mod's copy, so the game's own is used again."""
    md = ModData(doc.mod.data)
    if md.where(rel) != "mod":
        raise StudioError("The mod has no copy of its own.")
    plan = SavePlan(doc.mod.root, f"back to the game's {rel.rsplit('/', 1)[-1]}")
    plan.changes.append(FileChange(f"data/{_real(md, rel)}", "delete", None,
                                   "the game's own is used again" if _game_has(md, rel) else
                                   "nothing else has this picture: the game will find none"))
    return plan


def plan_recolour(doc: MapDoc, rel: str, **ops) -> SavePlan:
    md = ModData(doc.mod.data)
    original = md.read_any(rel)
    if original is None:
        raise StudioError(f"{rel} couldn't be read.")
    im = recolour(load_image(original), **ops)
    plan = SavePlan(doc.mod.root, f"recolour {rel.rsplit('/', 1)[-1]}")
    plan.changes.append(FileChange(f"data/{_real(md, rel)}", "write" if md.where(rel) == "mod" else "create",
                                   encode_like(rel, im, original), "recoloured"))
    return plan


def _real(md: ModData, rel: str) -> str:
    """The mod's own spelling of ``rel`` if it has the file (case kept)."""
    got = md.source(rel)
    if isinstance(got, Path):
        try:
            return got.relative_to(md.data).as_posix()
        except ValueError:
            pass
    return rel


def _game_has(md: ModData, rel: str) -> bool:
    g = md.game_data
    if g is not None and md._exists(g, rel):
        return True
    return md.packs is not None and md.packs.has(rel)
