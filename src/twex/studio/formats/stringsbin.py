"""Compiled strings files (``*.txt.strings.bin``) - how the base game ships
its text. Read here so its own copy of a text file can be written out as the
``.txt`` a mod keeps.

Layout, little endian: ``u16 style`` (2: tag and value per entry, 1: value
only), ``u16 2048``, ``u32 count``, then each entry as strings, then (tagged
files) an index of tags. A string is a ``u16`` count of UTF-16 code units and
the units themselves.
"""
from __future__ import annotations

import codecs
import struct
from typing import List, Tuple


class StringsBinError(ValueError):
    pass


def read(data: bytes) -> List[Tuple[str, str]]:
    if len(data) < 8:
        raise StringsBinError("too short to be a strings file")
    style, _, count = struct.unpack_from("<HHI", data, 0)
    if style not in (1, 2):
        raise StringsBinError(f"unknown strings file style {style}")
    pos = 8

    def s():
        nonlocal pos
        (n,) = struct.unpack_from("<H", data, pos)
        pos += 2
        v = data[pos:pos + 2 * n].decode("utf-16-le", errors="replace")
        pos += 2 * n
        return v

    out = []
    for _ in range(count):
        if style == 2:
            out.append((s(), s()))
        else:
            out.append(("", s()))
    return out


def to_txt(entries: List[Tuple[str, str]], note: str = "") -> bytes:
    """A mod's ``.txt``: UTF-16 with a BOM, the ``¬`` line, ``{tag}value``."""
    lines = [f"¬ {note}" if note else "¬"]
    for tag, value in entries:
        lines.append(f"{{{tag}}}{value}" if tag else value)
    return codecs.BOM_UTF16_LE + ("\r\n".join(lines) + "\r\n").encode("utf-16-le")
