"""Pictures made larger or smaller, given other colours, or turned into another kind of file. Needs Pillow and NumPy.

Reads .texture, .dds, .tga, .png, .jpg and .bmp; writes .texture, .dds, .tga, .png and .jpg.

Written for TWEX.
"""
from __future__ import annotations

import io
from pathlib import Path
import re
import struct
from typing import Dict, Optional, Tuple

from .. import save
from . import fmt
from .api import _gather, _root

READS = (".texture", ".dds", ".tga", ".png", ".jpg", ".jpeg", ".bmp")
WRITES = ("texture", "dds", "tga", "png", "jpg")
FITS = ("stretch", "crop", "pad")
KINDS = ("auto", "DXT1", "DXT3", "DXT5", "plain")


def _need():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as e:
        raise RuntimeError("Changing pictures needs Pillow and NumPy: py -3 -m pip install pillow numpy") from e
    return np, Image


def dds(pic, kind: str = "DXT5") -> bytes:
    """A DDS with all its smaller sizes, block-compressed or (plain) 32 bits a pixel."""
    np, Image = _need()
    h, w = pic.shape[:2]
    levels, a = [], pic.astype(np.float32)
    while True:
        lh, lw = a.shape[:2]
        whole = np.clip(a + 0.5, 0, 255).astype(np.uint8)
        if kind == "plain":
            levels.append(whole[..., [2, 1, 0, 3]].tobytes())
        else:
            b = io.BytesIO()
            Image.fromarray(np.pad(whole, ((0, -lh % 4), (0, -lw % 4), (0, 0)), "edge")).save(b, "DDS", pixel_format=kind)
            levels.append(b.getvalue()[128:])
        if lh == lw == 1:
            break
        if lh > 1:
            a = (a[0:lh // 2 * 2:2] + a[1:lh // 2 * 2:2]) / 2
        if lw > 1:
            a = (a[:, 0:lw // 2 * 2:2] + a[:, 1:lw // 2 * 2:2]) / 2
    plain = kind == "plain"
    head = struct.pack("<4s7I", b"DDS ", 124, 0x21007 | (0x8 if plain else 0x80000), h, w, w * 4 if plain else len(levels[0]), 0,
                       len(levels)) + bytes(44)
    head += struct.pack("<8I", 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000) if plain else \
        struct.pack("<2I4s5I", 32, 0x4, kind.encode(), 0, 0, 0, 0, 0)
    return head + struct.pack("<5I", 0x401008, 0, 0, 0, 0) + b"".join(levels)


def _colour(text: str) -> Tuple[int, int, int]:
    s = str(text).strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", s):
        raise ValueError(f"{text} isn't a colour such as #8A2B1C")
    return tuple(int(s[k:k + 2], 16) for k in (0, 2, 4))


def recoloured(pic, tint: str = "", strength: float = 1.0, swap: str = "", near: float = 40, hue: float = 0, saturation: float = 1,
               brightness: float = 1, contrast: float = 1):
    """The picture in other colours; how see-through it is stays. swap "#from #to": pixels like the first colour, at most near
    away, take the second and keep their light and dark. tint: every pixel in one colour, by its lightness."""
    np, _I = _need()
    a = pic[..., :3].astype(np.float32)
    grey = np.array([0.299, 0.587, 0.114], np.float32)
    if swap:
        two = re.split(r"[\s,>]+", swap.strip())
        if len(two) != 2:
            raise ValueError("swap takes two colours, such as \"#A01010 #1030A0\"")
        old, new = (np.array(_colour(x), np.float32) for x in two)
        light = (a @ grey) / max(float(old @ grey), 1.0)
        away = np.linalg.norm(a - old * light[..., None], axis=-1) / np.clip(light, 0.2, 1)   # in shade or sun it is still that colour
        part = np.clip((near - away) / max(near * 0.4, 1e-6), 0, 1) * np.clip(np.linalg.norm(a, axis=-1) / 24, 0, 1)
        a += (np.clip(new * light[..., None], 0, 255) - a) * part[..., None]
    if hue or saturation != 1:
        t = np.radians(hue)
        k = np.array([[0.299, 0.587, 0.114]] * 3)
        u = np.array([[0.701, -0.587, -0.114], [-0.299, 0.413, -0.114], [-0.300, -0.588, 0.886]]) * np.cos(t)
        v = np.array([[0.168, 0.330, -0.497], [-0.328, 0.035, 0.292], [1.250, -1.050, -0.203]]) * np.sin(t)
        a = a @ (k + (u + v) * saturation).T.astype(np.float32)
    if tint:
        c = np.array(_colour(tint), np.float32)
        light = (a @ grey)[..., None] / 255
        toned = np.where(light < 0.5, c * light * 2, c + (255 - c) * (light * 2 - 1))
        a += (toned - a) * min(max(strength, 0.0), 1.0)
    if contrast != 1:
        a = (a - 128) * contrast + 128
    if brightness != 1:
        a = a * brightness
    return np.concatenate([np.clip(a + 0.5, 0, 255).astype(np.uint8), pic[..., 3:]], -1)


def resized(pic, width: Optional[int], height: Optional[int], fit: str = "stretch"):
    np, Image = _need()
    h, w = pic.shape[:2]
    if not width and not height:
        return pic
    width = int(width or max(round(w * height / h), 1))
    height = int(height or max(round(h * width / w), 1))
    if not (1 <= width <= 8192 and 1 <= height <= 8192):
        raise ValueError("width and height go from 1 to 8192")
    im = Image.fromarray(pic)
    if fit == "crop":
        k = min(w / width, h / height)
        cw, ch = width * k, height * k
        box = ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)
        return np.asarray(im.resize((width, height), Image.LANCZOS, box))
    if fit == "pad":
        k = min(width / w, height / h)
        small = im.resize((max(round(w * k), 1), max(round(h * k), 1)), Image.LANCZOS)
        under = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        under.paste(small, ((width - small.width) // 2, (height - small.height) // 2))
        return np.asarray(under)
    return np.asarray(im.resize((width, height), Image.LANCZOS))


def _load(p: Path):
    """(pixels, the picture's own header where it has one)"""
    np, Image = _need()
    raw = p.read_bytes()
    if p.suffix.lower() == ".texture":
        raw = fmt.unwrap(raw)
    with Image.open(io.BytesIO(raw)) as im:
        return np.asarray(im.convert("RGBA")), fmt.picture(raw)


def _save(pic, ext: str, kind: str, was: fmt.Picture, wrapped: bool) -> Tuple[bytes, str]:
    np, Image = _need()
    clear = bool((pic[..., 3] < 255).any())
    if ext in ("texture", "dds"):
        if wrapped and ext == "texture" and was.kind == "tga" and kind == "auto":
            return fmt.wrap(_tga(pic, clear)), "TGA"
        k = kind
        if k == "auto":
            k = was.format if was.format in ("DXT1", "DXT3", "DXT5") else "plain" if was.kind == "dds" and not was.block else \
                "DXT5" if clear else "DXT1"
        if k == "DXT1" and clear and ((pic[..., 3] > 8) & (pic[..., 3] < 248)).any():
            k = "DXT5"                                                 # DXT1 knows only there or not there
        data = dds(pic, k)
        return (fmt.wrap(data) if ext == "texture" else data), k
    if ext == "tga":
        return _tga(pic, clear or was.alpha is True), "TGA"
    b = io.BytesIO()
    if ext == "png":
        Image.fromarray(pic).save(b, "PNG")
        return b.getvalue(), "PNG"
    under = Image.new("RGBA", (pic.shape[1], pic.shape[0]), (255, 255, 255, 255))
    under.alpha_composite(Image.fromarray(pic))
    under.convert("RGB").save(b, "JPEG", quality=92)
    return b.getvalue(), "JPEG"


def _tga(pic, alpha: bool) -> bytes:
    """Uncompressed, rows from the bottom up, as the games' own are."""
    h, w = pic.shape[:2]
    rows = pic[::-1][..., [2, 1, 0, 3] if alpha else [2, 1, 0]]
    return struct.pack("<3B5x4H2B", 0, 0, 2, 0, 0, w, h, 32 if alpha else 24, 8 if alpha else 0) + rows.tobytes()


def _stem(p: Path) -> str:
    n = p.name[:-len(p.suffix)]
    return n[:-4] if n.lower().endswith(".tga") and p.suffix.lower() == ".dds" else n


def change(path, out=None, to: str = "", width: Optional[int] = None, height: Optional[int] = None, scale: float = 0,
           fit: str = "stretch", tint: str = "", strength: float = 1.0, swap: str = "", near: float = 40, hue: float = 0,
           saturation: float = 1, brightness: float = 1, contrast: float = 1, kind: str = "auto", match: str = "", root=None,
           do_save: bool = False) -> dict:
    """Resizes, recolours or converts one picture, or every one in a folder. to: texture, dds, tga, png or jpg; the same kind
    unless given. In its own place, with a backup, or under out. Dry run until do_save."""
    to, fit = (to or "").lower().lstrip("."), (fit or "stretch").lower()
    kind = next((k for k in KINDS if k.lower() == (kind or "auto").lower()), None)
    if to and to not in WRITES:
        raise ValueError(f"to is one of {', '.join(WRITES)}")
    if fit not in FITS or kind is None:
        raise ValueError(f"fit is one of {', '.join(FITS)}; kind is one of {', '.join(KINDS)}")
    if (saturation, brightness, contrast) != tuple(max(x, 0) for x in (saturation, brightness, contrast)):
        raise ValueError("saturation, brightness and contrast can't be below 0")
    colours = dict(tint=tint, strength=strength, swap=swap, near=near, hue=hue, saturation=saturation, brightness=brightness,
                   contrast=contrast)
    paint = bool(tint or swap or hue) or (saturation, brightness, contrast) != (1, 1, 1)
    if not (to or width or height or scale or paint or kind != "auto" or out):
        raise ValueError("Say what to change: a size, a colour or a kind of file.")
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(f"{src} isn't there")
    files = [f for f in _gather(src, READS) if match.lower() in f.name.lower()]
    if not files:
        raise ValueError(f"no pictures at {src}")
    if len(files) > 2000:
        raise ValueError(f"{len(files)} pictures are too many at once; choose a smaller folder or use match")
    dest = Path(out) if out else None
    single = dest is not None and not src.is_dir() and dest.suffix.lower().lstrip(".") in WRITES
    base = _root(dest or (src if src.is_dir() else src.parent), root)
    plan: Dict[str, bytes] = {}
    why, rows, left = {}, [], []
    for f in files:
        ext = dest.suffix.lower().lstrip(".") if single else to or {"jpeg": "jpg", "bmp": "png"}.get(f.suffix.lower()[1:], f.suffix.lower()[1:])
        try:
            pic, was = _load(f)
        except (OSError, ValueError, fmt.TextureError, NotImplementedError) as e:
            left.append(f"{f.name}: {e}")
            continue
        new = resized(pic, width or (scale and max(round(pic.shape[1] * scale), 1)), height or (scale and max(round(pic.shape[0] * scale), 1)),
                      fit)
        if paint:
            new = recoloured(new, **colours)
        data, k = _save(new, ext, kind, was, f.suffix.lower() == ".texture")
        name = f.name if f.suffix.lower()[1:] == ext else f"{_stem(f)}.{ext}"
        at = dest if single else (dest / f.relative_to(src).parent if dest and src.is_dir() else dest or f.parent) / name
        if not at.resolve().is_relative_to(base):
            raise ValueError(f"{at} is outside {base}; give root, the folder to write under")
        rel = at.resolve().relative_to(base).as_posix()
        if rel in plan:
            left.append(f"{f.name}: another picture already becomes {rel}")
            continue
        size = f"{new.shape[1]}x{new.shape[0]}"
        plan[rel], why[rel] = data, f"{size} {k}, from {f.name} ({pic.shape[1]}x{pic.shape[0]})"
        odd = fmt.picture_problems(fmt.picture(fmt.unwrap(data) if ext == "texture" else data)) if ext in ("texture", "dds") else []
        rows.append({"file": rel, "size": size, "was": f"{pic.shape[1]}x{pic.shape[0]}", "format": k, **({"problems": odd} if odd else {})})
    if not plan:
        raise ValueError("None of them could be read: " + "; ".join(left[:3]))
    p = save.plan_files(base, plan, f"{len(plan)} picture(s) changed", why)
    from ..actions import commit
    return commit(p, do_save, {"pictures": rows[:200], "left": left[:50]})
