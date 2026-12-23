"""A small TGA reader (and plain writer) with no dependencies.

Reads true-colour images, 24 or 32 bit, plain or run-length encoded, which is
what the campaign map layers use. Pixels come back as RGB rows, top row first.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct


class TgaError(ValueError):
    pass


@dataclass
class Image:
    width: int
    height: int
    rgb: bytes                    # width * height * 3, top row first

    def pixel(self, x: int, y: int) -> bytes:
        i = (y * self.width + x) * 3
        return self.rgb[i:i + 3]


def read_tga(path) -> Image:
    data = Path(path).read_bytes()
    if len(data) < 18:
        raise TgaError(f"{path}: too short to be a TGA")
    idlen, cmap_type, kind = data[0], data[1], data[2]
    cmap_len, cmap_bits = struct.unpack_from("<HB", data, 5)
    width, height, bpp, desc = struct.unpack_from("<HHBB", data, 12)
    if kind not in (2, 10) or bpp not in (24, 32):
        raise TgaError(f"{path}: only 24/32-bit true-colour TGA is supported (type {kind}, {bpp} bit)")
    step = bpp // 8
    pos = 18 + idlen + (cmap_len * ((cmap_bits + 7) // 8) if cmap_type else 0)
    need = width * height * step
    if kind == 2:
        raw = data[pos:pos + need]
    else:
        out = bytearray()
        n = len(data)
        while len(out) < need and pos < n:
            head = data[pos]
            pos += 1
            count = (head & 0x7F) + 1
            if head & 0x80:
                out += data[pos:pos + step] * count
                pos += step
            else:
                out += data[pos:pos + step * count]
                pos += step * count
        raw = bytes(out[:need])
    if len(raw) < need:
        raise TgaError(f"{path}: pixel data ends early")
    rgb = bytearray(width * height * 3)
    rgb[0::3] = raw[2::step]
    rgb[1::3] = raw[1::step]
    rgb[2::3] = raw[0::step]
    row = width * 3
    if not desc & 0x20:           # stored bottom row first
        rgb = bytearray(b"".join(rgb[i:i + row] for i in range((height - 1) * row, -1, -row)))
    if desc & 0x10:               # stored right to left
        for y in range(height):
            line = rgb[y * row:(y + 1) * row]
            rgb[y * row:(y + 1) * row] = b"".join(line[i:i + 3] for i in range(row - 3, -1, -3))
    return Image(width, height, bytes(rgb))


def read_size(path) -> tuple:
    """(width, height) from a TGA's header, without reading the pixels."""
    with open(path, "rb") as f:
        head = f.read(18)
    if len(head) < 18:
        raise TgaError(f"{path}: too short to be a TGA")
    return struct.unpack_from("<HH", head, 12)


def write_tga(path, image: Image) -> None:
    """Write a plain 24-bit TGA, top row first."""
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, image.width, image.height, 24, 0x20)
    bgr = bytearray(len(image.rgb))
    bgr[0::3] = image.rgb[2::3]
    bgr[1::3] = image.rgb[1::3]
    bgr[2::3] = image.rgb[0::3]
    Path(path).write_bytes(head + bytes(bgr))
