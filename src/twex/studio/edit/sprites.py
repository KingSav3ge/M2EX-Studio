"""The interface's sprite sheets: ``data/ui/<strategy|shared|battle>.sd.xml``
name every button, panel and icon of the interface and say where it sits
on a page (a TGA sheet): ``<sprite name="..." x= y= w= h= alpha=/>`` inside
``<page file="stratpage_01.tga" w= h=>``. The pages themselves are in
``ui/<culture>/interface/`` (each culture has its own look), or in ``ui/``.

The game draws each sprite at a place on screen fixed by the engine; a mod
changes what is drawn there. Here a sprite's picture can be replaced (your
picture fitted into its rectangle on the page), recoloured, or its rectangle
on the page moved or resized. The definitions file is edited line by line,
so nothing else in it changes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..game.moddata import ModData
from .mapdoc import MapDoc, StudioError
from .save import FileChange, SavePlan
from . import uiassets

SD_FILES = ("ui/strategy.sd.xml", "ui/shared.sd.xml", "ui/battle.sd.xml")
_SPRITE = re.compile(r'<sprite\b([^>]*?)/?>')
_PAGE = re.compile(r'<page\b([^>]*)>')
_ATTR = re.compile(r'(\w+)\s*=\s*"([^"]*)"')


@dataclass
class Sprite:
    name: str
    x: int
    y: int
    w: int
    h: int
    alpha: str
    line: int
    page: "Page" = field(repr=False, default=None)


@dataclass
class Page:
    file: str
    w: int
    h: int
    line: int
    sprites: List[Sprite] = field(default_factory=list)


class SpriteDefs:
    def __init__(self, rel: str, text: str):
        self.rel = rel
        self.newline = "\r\n" if "\r\n" in text else "\n"
        self.lines = text.split(self.newline)
        self.pages: List[Page] = []
        self._parse()

    @classmethod
    def read(cls, md: ModData, rel: str) -> "SpriteDefs":
        data = md.read_any(rel)
        if data is None:
            raise StudioError(f"There's no {rel} in the mod or the game.")
        return cls(rel, data.decode("utf-8", errors="replace"))

    def _parse(self) -> None:
        self.pages = []
        page = None
        for i, ln in enumerate(self.lines):
            m = _PAGE.search(ln)
            if m:
                a = dict(_ATTR.findall(m.group(1)))
                page = Page(a.get("file", ""), int(a.get("w", 0) or 0), int(a.get("h", 0) or 0), i)
                self.pages.append(page)
            for s in _SPRITE.finditer(ln):
                a = dict(_ATTR.findall(s.group(1)))
                if page is None or "name" not in a:
                    continue
                sp = Sprite(a["name"], int(a.get("x", 0)), int(a.get("y", 0)), int(a.get("w", 0)),
                            int(a.get("h", 0)), a.get("alpha", "1"), i, page)
                page.sprites.append(sp)

    def text(self) -> str:
        return self.newline.join(self.lines)

    def sprites(self) -> List[Sprite]:
        return [s for p in self.pages for s in p.sprites]

    def find(self, name: str) -> Optional[Sprite]:
        low = name.lower()
        return next((s for s in self.sprites() if s.name.lower() == low), None)

    def set_rect(self, name: str, x: int, y: int, w: int, h: int) -> None:
        sp = self.find(name)
        if sp is None:
            raise StudioError(f"No sprite {name}.")
        p = sp.page
        if x < 0 or y < 0 or w <= 0 or h <= 0 or (p.w and x + w > p.w) or (p.h and y + h > p.h):
            raise StudioError(f"{name} would not fit on its page ({p.w} x {p.h}).")
        ln = self.lines[sp.line]

        def one(m):
            body = m.group(0)
            if f'name="{sp.name}"' not in body:
                return body
            for k, v in (("x", x), ("y", y), ("w", w), ("h", h)):
                body = re.sub(rf'\b{k}\s*=\s*"[^"]*"', f'{k}="{v}"', body, count=1)
            return body
        self.lines[sp.line] = _SPRITE.sub(one, ln)
        self._parse()


def page_path(md: ModData, file: str, culture: str) -> Optional[str]:
    """Where the game finds a page for a culture: its interface folder, else
    ui/, else (for a culture without its own) another culture's."""
    c = culture.lower()
    for rel in (f"ui/{c}/interface/{file}", f"ui/{file}"):
        if md.where(rel):
            return rel
    return None


def cultures_with(md: ModData, file: str) -> List[str]:
    return [c for c in md.names_of("cultures") if md.where(f"ui/{c.lower()}/interface/{file}")]


def crop(md: ModData, page_rel: str, sp: Sprite):
    data = md.read_any(page_rel)
    if data is None:
        raise StudioError(f"{page_rel} couldn't be read.")
    im = uiassets.load_image(data).convert("RGBA")
    return im.crop((sp.x, sp.y, sp.x + sp.w, sp.y + sp.h))


def _page_targets(md: ModData, file: str, culture: str, all_cultures: bool) -> List[str]:
    if all_cultures:
        out = [f"ui/{c.lower()}/interface/{file}" for c in cultures_with(md, file)]
        if md.where(f"ui/{file}"):
            out.append(f"ui/{file}")
        return out
    p = page_path(md, file, culture)
    return [p] if p else []


def plan_sprite_picture(doc: MapDoc, sd: SpriteDefs, name: str, culture: str, image_bytes: Optional[bytes] = None,
                        mode: str = "fit", all_cultures: bool = False, **recolour) -> SavePlan:
    """Paint into the sprite's rectangle on its page: your picture (fitted),
    or the sprite recoloured. The page is written into the mod (for one
    culture's page, or every culture's)."""
    md = ModData(doc.mod.data)
    sp = sd.find(name)
    if sp is None:
        raise StudioError(f"No sprite {name}.")
    targets = _page_targets(md, sp.page.file, culture, all_cultures)
    if not targets:
        raise StudioError(f"The page {sp.page.file} isn't in the mod or the game for {culture}.")
    plan = SavePlan(doc.mod.root, f"sprite {name}")
    from PIL import Image
    for rel in targets:
        original = md.read_any(rel)
        page = uiassets.load_image(original).convert("RGBA")
        if image_bytes is not None:
            piece = uiassets.fit(uiassets.load_image(image_bytes), (sp.w, sp.h), mode)
            what = "your picture"
        else:
            piece = uiassets.recolour(page.crop((sp.x, sp.y, sp.x + sp.w, sp.y + sp.h)), **recolour)
            what = "recoloured"
        clear = Image.new("RGBA", (sp.w, sp.h), (0, 0, 0, 0))
        page.paste(clear, (sp.x, sp.y))
        page.paste(piece, (sp.x, sp.y))
        plan.changes.append(FileChange(f"data/{uiassets._real(md, rel)}",
                                       "write" if md.where(rel) == "mod" else "create",
                                       uiassets.encode_like(rel, page, original),
                                       f"{name}: {what}, {sp.w} x {sp.h} at {sp.x}, {sp.y}"))
    return plan


def plan_definitions(doc: MapDoc, sd: SpriteDefs) -> SavePlan:
    """Write the sprite definitions (after moving or resizing sprites)."""
    md = ModData(doc.mod.data)
    plan = SavePlan(doc.mod.root, f"edit {sd.rel.rsplit('/', 1)[-1]}")
    plan.changes.append(FileChange(f"data/{uiassets._real(md, sd.rel)}",
                                   "write" if md.where(sd.rel) == "mod" else "create",
                                   sd.text().encode("utf-8"), "sprite rectangles"))
    return plan
