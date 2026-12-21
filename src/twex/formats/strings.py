"""Writing compiled strings files (``<name>.txt.strings.bin``) from the ``.txt``
a mod keeps.

Written for TWEX 0.9 from how the REX/M2EX engine reads them (its string table
manager, read for facts at commit 51f3291; no engine code is copied):

* the file is little endian: a 32-bit version, a 32-bit count, then the
  strings. Each string is a 16-bit count of UTF-16 code units and the units,
  with no terminator and no NUL inside.
* version 0x08000002 ("hashed", style 2): each entry is a tag then its value.
  Seen as two 16-bit numbers this is 2 and 2048, the header M2EX Studio's
  reader (``twex.studio.formats.stringsbin``) reads.
* version 0x08000001 ("enumerated", style 1): values only, by position. The
  engine reads it for the tables whose tags are fixed in the exe (shared,
  tooltips, battle, strat and battle_ed in both games; shortcut in Medieval
  II; diplomacy and expanded in Rome): the n-th value goes to the n-th tag of
  the game's own original list, and from that original name to the tag the
  engine uses now. The engine team never renames an original tag, so an old
  mod's style-1 file keeps working, but it has to keep the vanilla order and
  count, and tags the engine added since are never in it.
* the engine reads a .strings.bin only where the same scope has no .txt of that
  name: it is another way to ship text, not a layer over the .txt. Values in a
  .bin are used as they are, so the escapes a .txt may hold (``\\n``, ``\\r``,
  ``\\t``, ``\\0``) are turned into the characters here, as the engine does
  when it reads the .txt.

The ``.txt`` is read the way the engine reads a tag-style file: ``{tag}`` then
the value up to the next ``{``; line breaks and tabs in a value are dropped,
``¬`` or ``#`` ends the value, a line starting with either is a comment.
"""
from __future__ import annotations

import codecs
import struct
from typing import List, Tuple

VERSION_BASE = 0x8000000
HASHED = 2
ENUMERATED = 1
# the tables the engine reads as positional (style 1), by game
ENUMERATED_TABLES = {
    "m2ex": ("shared.txt", "tooltips.txt", "battle.txt", "strat.txt", "battle_ed.txt", "shortcut.txt"),
    "rex": ("shared.txt", "tooltips.txt", "battle.txt", "strat.txt", "battle_ed.txt", "diplomacy.txt", "expanded.txt"),
}
COMMENTS = ("\u00ac", "#")


class StringsError(ValueError):
    pass


def decode_txt(data: bytes) -> str:
    """A strings .txt: UTF-16 with or without a BOM (the games' own), else UTF-8."""
    if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return data.decode("utf-16")
    if len(data) >= 2 and data[1:2] == b"\0" and data[0:1] != b"\0":
        return data.decode("utf-16-le")
    return data.decode("utf-8-sig")


def unescape(value: str) -> str:
    out = []
    i = 0
    while i < len(value):
        c = value[i]
        if c == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            if nxt == "0":
                break
            out.append({"r": "\r", "n": "\n", "t": "\t"}.get(nxt, nxt))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def parse_txt(text: str) -> List[Tuple[str, str]]:
    """(tag, value) pairs in file order, read as the engine reads a tag-style file. A later
    entry with the same tag replaces the earlier one's value, as the engine's table does."""
    text = text.lstrip("\ufeff")
    first = text.lstrip("\r\n\t")[:1]
    if first not in COMMENTS and not text.lstrip().startswith("{"):
        raise StringsError("this isn't a tag-style strings file ({tag}value lines)")
    entries: List[Tuple[str, str]] = []
    where = {}
    pos = 0
    n = len(text)
    while pos < n:
        a = text.find("{", pos)
        if a < 0:
            break
        b = text.find("}", a + 1)
        if b < 0:
            break
        line_start = text.rfind("\n", 0, a) + 1
        if text[line_start:a].strip()[:1] in COMMENTS:          # a commented-out line
            pos = text.find("\n", a)
            pos = n if pos < 0 else pos + 1
            continue
        tag = text[a + 1:b].rstrip(" ")
        c = text.find("{", b + 1)
        raw = text[b + 1:c if c >= 0 else n]
        value = []
        for ch in raw:
            if ch in COMMENTS:
                break
            if ch in "\r\n\t\u2028\u2029":
                continue
            value.append(ch)
        val = unescape("".join(value))
        pos = c if c >= 0 else n
        if tag and val:
            if tag in where:
                entries[where[tag]] = (tag, val)
            else:
                where[tag] = len(entries)
                entries.append((tag, val))
    return entries


def _string(s: str) -> bytes:
    raw = s.encode("utf-16-le")
    units = len(raw) // 2
    if units > 0xFFFF:
        raise StringsError(f"a string of {units} characters: the format holds at most 65535")
    if "\0" in s:
        raise StringsError("a string holds a NUL character, which the engine refuses")
    return struct.pack("<H", units) + raw


def write_bin(entries: List[Tuple[str, str]], style: int = HASHED) -> bytes:
    if style not in (HASHED, ENUMERATED):
        raise StringsError(f"unknown style {style}")
    out = bytearray(struct.pack("<II", VERSION_BASE + style, len(entries)))
    for tag, value in entries:
        if style == HASHED:
            out += _string(tag)
        out += _string(value)
    return bytes(out)


def style_for(name: str, game: str = "m2ex") -> int:
    """The style the engine reads for a file of this name (shared.txt.strings.bin is enumerated)."""
    base = name.lower()
    if base.endswith(".strings.bin"):
        base = base[:-len(".strings.bin")]
    base = base.rsplit("/", 1)[-1]
    return ENUMERATED if base in ENUMERATED_TABLES.get(game, ()) else HASHED
