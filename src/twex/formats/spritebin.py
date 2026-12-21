"""The binary sprite sheets the original games ship: Medieval II's ``.sd``
(version 6) and Rome's ``.rsd`` (versions 2 to 5), read, and written out as the
version-7 ``.sd.xml`` the EX engines read.

Written for this project from a description of the layout (no engine or tool
code is copied):

* little endian. A 32-bit version, a 32-bit page count, a 32-bit sprite count.
* a name is a 32-bit length and that many bytes (no terminator).
* Rome's ``.rsd`` (v2+) then has a name for the sheet. Each page is an absolute
  path (skipped), a relative path, a force-32-bit byte (v4+), width and height
  (v2+), and a collision bit array (v5+): a 32-bit byte count and the bytes.
* Medieval II's ``.sd`` page is the relative path, the force-32-bit byte, width,
  height and the collision bit array.
* each sprite is its name, then (v3+) 16 bytes: five 16-bit numbers (page,
  left, right, top, bottom; right and bottom inclusive), an alpha byte, a cursor
  byte and two 16-bit cursor hotspot offsets. Before v3 the record is six 32-bit
  numbers (page, left, right, top, bottom, alpha) and there are no cursors.
* the collision arrays are made again by the engine, so they aren't kept.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import List
from xml.sax.saxutils import quoteattr


class SpriteBinError(ValueError):
    pass


@dataclass
class Page:
    file: str
    w: int = 0
    h: int = 0
    force32: bool = False


@dataclass
class Sprite:
    name: str
    page: int
    x: int
    y: int
    w: int
    h: int
    alpha: bool = False
    cursor: bool = False
    hotspot_x: int = 0
    hotspot_y: int = 0


@dataclass
class Sheet:
    kind: str                 # "sd" or "rsd"
    version: int
    pages: List[Page] = field(default_factory=list)
    sprites: List[Sprite] = field(default_factory=list)
    name: str = ""


class _Reader:
    def __init__(self, data: bytes):
        self.data, self.at = data, 0

    def take(self, n: int) -> bytes:
        if n < 0 or self.at + n > len(self.data):
            raise SpriteBinError(f"the file ends early (wanted {n} bytes at offset {self.at})")
        b = self.data[self.at:self.at + n]
        self.at += n
        return b

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def u8(self) -> int:
        return self.take(1)[0]

    def name(self) -> str:
        n = self.u32()
        if n > 4096:
            raise SpriteBinError(f"a name {n} bytes long at offset {self.at - 4}: this isn't a sprite sheet")
        return self.take(n).decode("latin-1")

    def skip_bits(self) -> None:
        self.take(self.u32())


def _sprite(r: _Reader, version: int) -> Sprite:
    name = r.name()
    if version >= 3:
        page, left, right, top, bot, alpha, cursor, hx, hy = struct.unpack("<5H2B2H", r.take(16))
    else:
        page, left, right, top, bot, alpha = struct.unpack("<6I", r.take(24))
        cursor, hx, hy = 0, 0, 0
    return Sprite(name, page, left, top, right - left + 1, bot - top + 1, bool(alpha), bool(cursor), hx, hy)


def read(data: bytes, kind: str) -> Sheet:
    """A .sd (kind "sd") or .rsd (kind "rsd") from its bytes."""
    kind = kind.lower().lstrip(".")
    if kind not in ("sd", "rsd"):
        raise SpriteBinError(f"not a binary sprite sheet kind: {kind} (sd or rsd)")
    r = _Reader(data)
    version = r.u32()
    if kind == "sd" and version != 6:
        raise SpriteBinError(f"a .sd is version 6; this one says {version}")
    if kind == "rsd" and not 2 <= version <= 5:
        raise SpriteBinError(f"a .rsd is version 2 to 5; this one says {version}")
    n_pages, n_sprites = r.u32(), r.u32()
    if n_pages > 4096 or n_sprites > 200000:
        raise SpriteBinError(f"{n_pages} pages and {n_sprites} sprites: this isn't a sprite sheet")
    sheet = Sheet(kind, version)
    if kind == "rsd":
        sheet.name = r.name()
    for _ in range(n_pages):
        if kind == "rsd":
            r.name()                     # the path on the original artist's machine
            pg = Page(r.name())
            if version >= 4:
                pg.force32 = bool(r.u8())
            pg.w, pg.h = r.u32(), r.u32()
            if version >= 5:
                r.skip_bits()
        else:
            pg = Page(r.name())
            pg.force32 = bool(r.u8())
            pg.w, pg.h = r.u32(), r.u32()
            r.skip_bits()
        sheet.pages.append(pg)
    for _ in range(n_sprites):
        sheet.sprites.append(_sprite(r, version))
    return sheet


def read_file(path) -> Sheet:
    p = Path(path)
    return read(p.read_bytes(), p.suffix)


def problems(sheet: Sheet) -> List[str]:
    out = []
    for s in sheet.sprites:
        if s.page >= len(sheet.pages):
            out.append(f"sprite {s.name} is on page {s.page}, but the sheet has {len(sheet.pages)} page(s)")
            continue
        pg = sheet.pages[s.page]
        if s.w <= 0 or s.h <= 0:
            out.append(f"sprite {s.name} has no size ({s.w} x {s.h})")
        elif pg.w and pg.h and (s.x + s.w > pg.w or s.y + s.h > pg.h):
            out.append(f"sprite {s.name} ({s.x}, {s.y}, {s.w} x {s.h}) goes outside its page {pg.file} "
                       f"({pg.w} x {pg.h})")
    names = [s.name for s in sheet.sprites]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        out.append("sprite names used twice: " + ", ".join(dupes[:20]))
    return out


def to_xml(sheet: Sheet) -> str:
    """The sheet as a version-7 .sd.xml: one <page> per atlas, its sprites inside (CRLF line ends)."""
    lines = ['<sprite_definitions version="7">']
    by_page: dict = {}
    for s in sheet.sprites:
        by_page.setdefault(s.page, []).append(s)
    for i in sorted(by_page):
        pg = sheet.pages[i] if i < len(sheet.pages) else Page(f"missing_page_{i}")
        lines.append(f"  <page file={quoteattr(pg.file)} w=\"{pg.w}\" h=\"{pg.h}\">")
        for s in by_page[i]:
            a = (f"name={quoteattr(s.name)} x=\"{s.x}\" y=\"{s.y}\" w=\"{s.w}\" h=\"{s.h}\" "
                 f"alpha=\"{int(s.alpha)}\"")
            if s.cursor:
                a += f' cursor="1" hotspot_x="{s.hotspot_x}" hotspot_y="{s.hotspot_y}"'
            lines.append(f"    <sprite {a}/>")
        lines.append("  </page>")
    lines.append("</sprite_definitions>")
    return "\r\n".join(lines) + "\r\n"


def summary(sheet: Sheet, path="") -> dict:
    """The same shape twex ui sprites gives for a .sd.xml."""
    pages = [{"index": i, "file": p.file, "w": p.w, "h": p.h} for i, p in enumerate(sheet.pages)]
    sprites = [{"name": s.name, "page": s.page,
                "page_file": sheet.pages[s.page].file if s.page < len(sheet.pages) else "",
                "x": s.x, "y": s.y, "w": s.w, "h": s.h, **({"cursor": True} if s.cursor else {})}
               for s in sheet.sprites]
    return {"file": str(path), "format": f".{sheet.kind} version {sheet.version}", "pages": pages,
            "sprites": sprites, "problems": problems(sheet)}


def build(sheet: Sheet) -> bytes:
    """Bytes in the sheet's own binary layout: used by the tests, and to make small samples."""
    def nm(s: str) -> bytes:
        b = s.encode("latin-1")
        return struct.pack("<I", len(b)) + b
    out = bytearray(struct.pack("<3I", sheet.version, len(sheet.pages), len(sheet.sprites)))
    if sheet.kind == "rsd":
        out += nm(sheet.name)
    for pg in sheet.pages:
        if sheet.kind == "rsd":
            out += nm("c:/art/" + pg.file) + nm(pg.file)
            if sheet.version >= 4:
                out += bytes([int(pg.force32)])
            out += struct.pack("<2I", pg.w, pg.h)
            if sheet.version >= 5:
                out += struct.pack("<I", 4) + b"\0\0\0\0"
        else:
            out += nm(pg.file) + bytes([int(pg.force32)]) + struct.pack("<2I", pg.w, pg.h)
            out += struct.pack("<I", 4) + b"\0\0\0\0"
    for s in sheet.sprites:
        out += nm(s.name)
        r, b = s.x + s.w - 1, s.y + s.h - 1
        if sheet.version >= 3:
            out += struct.pack("<5H2B2H", s.page, s.x, r, s.y, b, int(s.alpha), int(s.cursor), s.hotspot_x,
                               s.hotspot_y)
        else:
            out += struct.pack("<6I", s.page, s.x, r, s.y, b, int(s.alpha))
    return bytes(out)
