"""Rome's interface files: sprite sheets (*.sd.xml) and menu layouts (*.lnt).

Ported from Warrior_Queen's REX/M2EX menu, campaign and battle UI editor
(https://github.com/unlimited-fun-ship-it/rex-m2ex-menu-campaign-battle-ui-editor,
commit f81784a: improved4/sd_xml.py and LntFile in
total_war_ui_studio-v0.0018.py), under its CC BY-NC-SA 4.0 plus
source-availability licence. Modified for TWIT: no window code here; the
files are edited as text, so only the numbers that change are rewritten and
every other byte stays (the editor rewrote .sd.xml through ElementTree);
saves go through TWIT's save plan, with a backup in .twex/history, instead
of a .bak beside the file; sprites and pieces off their page are reported.

A sprite sheet names, for each page (a .tga picture), the sprites cut from
it:  <page file="..." w=".." h=".."> <sprite name="..." x=".." y=".." w=".." h=".."/> </page>.
x, y, w and h are where the sprite sits in the picture.

A menu layout (.lnt) holds pages of <UI piece> blocks, each with an
identifier, object_id, menu_id, its text and where it sits on screen (x, y,
width, height on the layout's own grid, layout_width by layout_height), and
<texture> blocks whose <region>s cut pictures out of .tga files under
data/menu. The editor's note stands: the campaign and battle HUD positions
are fixed in the game's exe, so a HUD layout is a picture of the HUD, not a
file the game reads; the menus' .lnt files are read.
"""
from __future__ import annotations

import codecs
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET


class UiFileError(ValueError):
    pass


# -- text that keeps its encoding --------------------------------------------------
def decode(data: bytes) -> Tuple[str, str]:
    """The text and the name of its encoding ('utf-16', 'utf-8-sig', 'utf-8' or 'latin-1')."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16"), "utf-16"
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", "replace"), "utf-8-sig"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def encode(text: str, enc: str) -> bytes:
    if enc == "utf-16":
        return codecs.BOM_UTF16_LE + text.encode("utf-16-le")
    if enc == "utf-8-sig":
        return codecs.BOM_UTF8 + text.encode("utf-8")
    return text.encode(enc)


def _int(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


# -- sprite sheets ------------------------------------------------------------------
_SPRITE = re.compile(r"<sprite\b[^>]*>", re.I)
_ATTR = re.compile(r'(\b(?:name|x|y|w|h)\s*=\s*)(["\'])(.*?)\2', re.I)


def read_sprites(path) -> dict:
    data = Path(path).read_bytes()
    text, enc = decode(data)
    try:
        plain = data if enc == "utf-8" else re.sub(r"^\s*<\?xml[^>]*\?>", "", text).encode("utf-8")
        root = ET.fromstring(plain)
    except ET.ParseError as e:
        raise UiFileError(f"{Path(path).name}: not readable XML ({e})")
    pages, sprites, problems = [], [], []
    for i, page in enumerate(root.iter("page")):
        pw, ph = _int(page.get("w")), _int(page.get("h"))
        pages.append({"index": i, "file": page.get("file", ""), "w": pw, "h": ph})
        for el in page.iter("sprite"):
            s = {"name": el.get("name", ""), "page": i, "page_file": page.get("file", ""),
                 "x": _int(el.get("x")), "y": _int(el.get("y")), "w": _int(el.get("w")), "h": _int(el.get("h"))}
            if pw and ph and (s["x"] < 0 or s["y"] < 0 or s["x"] + s["w"] > pw or s["y"] + s["h"] > ph):
                problems.append(f"sprite {s['name']} ({s['x']}, {s['y']}, {s['w']} x {s['h']}) goes outside its "
                                f"page {s['page_file']} ({pw} x {ph})")
            sprites.append(s)
    names = [s["name"] for s in sprites]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        problems.append("sprite names used twice: " + ", ".join(dupes[:20]))
    return {"file": str(path), "encoding": enc, "pages": pages, "sprites": sprites, "problems": problems}


def edit_sprites(path, edits: List[dict]) -> Tuple[bytes, List[str]]:
    """New bytes for a sprite sheet with each edit applied: {"name": ..., and any of x, y, w, h}.
    Only those numbers change. Returns (bytes, what changed)."""
    text, enc = decode(Path(path).read_bytes())
    want: Dict[str, dict] = {}
    for e in edits:
        if not isinstance(e, dict) or not e.get("name"):
            raise UiFileError('each sprite edit needs a "name"')
        bad = sorted(set(e) - {"name", "x", "y", "w", "h"})
        if bad:
            raise UiFileError(f"sprite {e['name']}: unknown fields {', '.join(bad)} (x, y, w, h)")
        for k in "xywh":
            if k in e and (not isinstance(e[k], int) or e[k] < 0):
                raise UiFileError(f"sprite {e['name']}: {k} must be a whole number, 0 or more")
        want[e["name"]] = e
    done, said = set(), []

    def fix(m: re.Match) -> str:
        tag = m.group(0)
        attrs = {a.group(1).strip().rstrip("=").strip().lower(): a.group(3) for a in _ATTR.finditer(tag)}
        e = want.get(attrs.get("name", ""))
        if e is None:
            return tag
        done.add(e["name"])

        def one(a: re.Match) -> str:
            key = a.group(1).strip().rstrip("=").strip().lower()
            if key in "xywh" and key in e and len(key) == 1:
                if str(e[key]) != a.group(3):
                    said.append(f"{e['name']}: {key} {a.group(3)} -> {e[key]}")
                return f"{a.group(1)}{a.group(2)}{e[key]}{a.group(2)}"
            return a.group(0)
        new = _ATTR.sub(one, tag)
        missing = [k for k in "xywh" if k in e and k not in attrs]
        if missing:
            end = "/>" if new.rstrip().endswith("/>") else ">"
            body = new[:len(new) - len(end)].rstrip()
            new = body + "".join(f' {k}="{e[k]}"' for k in missing) + (" " if end == "/>" else "") + end
            said.extend(f"{e['name']}: {k} added as {e[k]}" for k in missing)
        return new
    out = _SPRITE.sub(fix, text)
    unknown = sorted(set(want) - done)
    if unknown:
        raise UiFileError("no sprite called " + ", ".join(unknown) + f" in {Path(path).name}. Nothing was changed.")
    return encode(out, enc), said


# -- menu layouts (.lnt) ----------------------------------------------------------------
_PAGES = [
    (r'<lpage\b[^>]*\bname="([^"]+)"[^>]*>(.*?)</lpage>', 2),
    (r'<screen\b[^>]*\bname="([^"]+)"[^>]*>(.*?)</screen>', 2),
    (r'<menu\b[^>]*\bname="([^"]+)"[^>]*>(.*?)</menu>', 2),
    (r'<page\b[^>]*\bname="([^"]+)"[^>]*>(.*?)</page>', 2),
    (r'<lpage\b[^>]*>(.*?)</lpage>', 1),
    (r'<screen\b[^>]*>(.*?)</screen>', 1),
    (r'<menu\b[^>]*>(.*?)</menu>', 1),
]
_PIECE = re.compile(r"<UI piece>\s*([^\s<]+)(.*?)</UI piece>", re.S)
_GEOM = (("x", "x"), ("y", "y"), ("w", "width"), ("h", "height"))


def _field(inner: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\s*([^<]+?)\s*</{tag}>", inner)
    return m.group(1).strip() if m else ""


def _page_name(body: str, idx: int) -> str:
    for tag in ("name", "menu_id", "page_id"):
        v = _field(body, tag)
        if v:
            return v
    m = re.search(r"<UI piece>\s*([^\s<]+)", body)
    return f"(page {idx}: {m.group(1)[:24]})" if m else f"(page {idx})"


def _pieces(text: str, start: int, end: int) -> List[dict]:
    out = []
    for m in _PIECE.finditer(text, start, end):
        inner = m.group(2)
        d = {"name": m.group(1), "identifier": _field(inner, "identifier"), "object_id": _field(inner, "object_id"),
             "menu_id": _field(inner, "menu_id"), "text": "", "span": [m.start(), m.end()]}
        t = re.search(r"<UI text>\s*([^\s<]+)", inner)
        d["text"] = t.group(1).strip() if t else ""
        for key, tag in _GEOM:
            g = re.search(rf"<{tag}>\s*(-?\d+)\s*</{tag}>", inner)
            d[key] = int(g.group(1)) if g else None
        out.append(d)
    return out


def _keys(text: str) -> Dict[Tuple[int, int], str]:
    """Each UI piece's place in the file and its key: its name, or name#2 for the second of that name."""
    counts: Dict[str, int] = {}
    out = {}
    for m in _PIECE.finditer(text):
        counts[m.group(1)] = counts.get(m.group(1), 0) + 1
        out[(m.start(), m.end())] = m.group(1) if counts[m.group(1)] == 1 else f"{m.group(1)}#{counts[m.group(1)]}"
    return out


def read_layout(path) -> dict:
    text, enc = decode(Path(path).read_bytes())
    w = re.search(r"<layout_width>\s*(\d+)\s*</layout_width>", text)
    h = re.search(r"<layout_height>\s*(\d+)\s*</layout_height>", text)
    width, height = int(w.group(1)) if w else 1024, int(h.group(1)) if h else 768
    by_page: List[Tuple[str, List[dict]]] = []
    for pat, groups in _PAGES:
        found = list(re.finditer(pat, text, re.S | re.I))
        if not found:
            continue
        for i, m in enumerate(found):
            name = m.group(1).strip() if groups == 2 else ""
            body_at = m.start(groups)
            ps = _pieces(text, body_at, m.end(groups))
            if ps:
                by_page.append((name or _page_name(m.group(groups), i + 1), ps))
        break
    else:
        everything = _pieces(text, 0, len(text))
        menus: Dict[str, List[dict]] = {}
        for p in everything:
            menus.setdefault(p["menu_id"] or "(no menu)", []).append(p)
        by_page = list(menus.items()) if len(menus) > 1 else [("(all pieces)", everything)]
    keys = _keys(text)
    pages, pieces, seen = [], [], {}
    for name, ps in by_page:
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name = f"{name} #{seen[name]}"
        pages.append(name)
        for p in ps:
            p["key"] = keys.get(tuple(p["span"]), p["name"])
            p["page"] = name
            pieces.append(p)
    textures = []
    for t in re.finditer(r"<texture>\s*([^<\r\n]+)(.*?)</texture>", text, re.S | re.I):
        body = t.group(2)
        regions = []
        for r in re.finditer(r"<region>\s*([^\s<]+)(.*?)</region>", body, re.S | re.I):
            nums = {k: (int(v.group(1)) if (v := re.search(rf"<{k}>\s*(-?\d+)\s*</{k}>", r.group(2), re.I)) else None)
                    for k in ("left", "top", "right", "bottom")}
            regions.append({"name": r.group(1).strip(), **nums})
        textures.append({"file": t.group(1).strip().replace("\\", "/"), "path": _field(body, "path"),
                         "regions": regions})
    problems = []
    for p in pieces:
        if None not in (p["x"], p["y"], p["w"], p["h"]) and (
                p["x"] < 0 or p["y"] < 0 or p["x"] + p["w"] > width or p["y"] + p["h"] > height):
            problems.append(f"piece {p['key']} on {p['page']} goes outside the {width} x {height} layout")
    return {"file": str(path), "encoding": enc, "width": width, "height": height, "pages": pages,
            "pieces": [{k: v for k, v in p.items() if k != "span"} for p in pieces],
            "textures": textures, "problems": problems}


def edit_layout(path, edits: List[dict]) -> Tuple[bytes, List[str]]:
    """New bytes for a menu layout: each edit is {"piece": name (or name#2 for the second of that
    name), and any of x, y, w, h}. A number the piece doesn't have yet is not added (the editor
    never added them either): say so instead."""
    text, enc = decode(Path(path).read_bytes())
    spans = {key: span for span, key in _keys(text).items()}
    said, changes = [], []
    for e in edits:
        key = e.get("piece") if isinstance(e, dict) else None
        if not key:
            raise UiFileError('each layout edit needs a "piece"')
        bad = sorted(set(e) - {"piece", "x", "y", "w", "h"})
        if bad:
            raise UiFileError(f"piece {key}: unknown fields {', '.join(bad)} (x, y, w, h)")
        if key not in spans:
            raise UiFileError(f"no UI piece called {key} in {Path(path).name}. Nothing was changed.")
        start, end = spans[key]
        block = text[start:end]
        new = block
        for k, tag in _GEOM:
            if k not in e:
                continue
            if not isinstance(e[k], int) or e[k] < 0:
                raise UiFileError(f"piece {key}: {k} must be a whole number, 0 or more")
            m = re.search(rf"<{tag}>\s*(-?\d+)\s*</{tag}>", new)
            if not m:
                raise UiFileError(f"piece {key} has no <{tag}> to change. Nothing was changed.")
            if m.group(1) != str(e[k]):
                said.append(f"{key}: {tag} {m.group(1)} -> {e[k]}")
            new = new[:m.start()] + f"<{tag}>{e[k]}</{tag}>" + new[m.end():]
        changes.append((start, end, new))
    for start, end, new in sorted(changes, reverse=True):
        text = text[:start] + new + text[end:]
    return encode(text, enc), said


def find_mod_root(path) -> Path:
    """The folder a save of this file is planned from: the nearest folder above it that holds
    'data' (the mod), else the file's own folder."""
    p = Path(path).resolve()
    for parent in p.parents:
        if (parent / "data").is_dir() and p.is_relative_to(parent / "data"):
            return parent
    return p.parent


def tga_crop_rgba(tga_path, box: Optional[Tuple[int, int, int, int]] = None):
    """(width, height, RGBA bytes) of a picture or a box of it (x, y, w, h), with Pillow."""
    from PIL import Image
    img = Image.open(tga_path).convert("RGBA")
    if box:
        x, y, w, h = box
        img = img.crop((x, y, x + w, y + h))
    return img.width, img.height, img.tobytes()
