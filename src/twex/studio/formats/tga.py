"""Truevision TGA, as the campaign map uses it.

Reading goes through Pillow, which decodes every variant the game ships.
Writing is done here so that a file goes back out in the shape it came in:
the same compression (raw or run-length), the same row order, the same
channel count and alpha bits, the same image id, and a footer only if it had
one. A map layer that changes only in its pixels then changes only in its
pixels.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
import struct
import sys
from typing import Optional, Tuple, Union

import numpy as np
from PIL import Image

FOOTER_SIGNATURE = b"TRUEVISION-XFILE.\x00"


class TgaError(ValueError):
    pass


@dataclass
class TgaLayout:
    """How a TGA file is laid out, apart from its pixels."""
    image_type: int = 2              # 2 raw true-colour, 10 run-length true-colour
    bits: int = 24                   # 24 or 32
    alpha_bits: int = 0
    top_down: bool = False           # descriptor bit 5: first row is the top
    image_id: bytes = b""
    footer: bool = False
    x_origin: int = 0
    y_origin: int = 0
    #: a 32-bit file's alpha: one value for the whole image (the usual case),
    #: or the full (h, w) plane when it varies
    alpha: Union[int, np.ndarray] = 255
    #: everything after the pixel data when the file has a TGA 2.0 footer
    #: (extension area, developer area, footer), re-emitted with its offsets
    #: moved to the new end of the pixels
    tail: bytes = b""
    tail_start: int = 0
    #: run-length packets may run on from one row into the next (TGA 1.0
    #: allows it; many encoders do it). Found by reading the file.
    cross_rows: bool = False

    @property
    def rle(self) -> bool:
        return self.image_type == 10

    @property
    def channels(self) -> int:
        return self.bits // 8

    def describe(self) -> str:
        return (f"{self.bits}-bit {'run-length' if self.rle else 'raw'}, "
                f"{'top-down' if self.top_down else 'bottom-up'}"
                f"{', footer' if self.footer else ''}")


def read_layout(data: bytes) -> TgaLayout:
    if len(data) < 18:
        raise TgaError("too short to be a TGA file")
    (id_len, cmap_type, image_type, _cm_first, _cm_len, _cm_bits, x0, y0,
     _w, _h, bits, desc) = struct.unpack("<BBBHHBHHHHBB", data[:18])
    if cmap_type != 0 or image_type not in (2, 10):
        raise TgaError(f"TGA type {image_type} with colour map {cmap_type}: the campaign map "
                       f"uses true-colour images (type 2 or 10)")
    if bits not in (24, 32):
        raise TgaError(f"{bits}-bit TGA: the campaign map uses 24 or 32 bits")
    return TgaLayout(image_type=image_type, bits=bits, alpha_bits=desc & 0x0F,
                     top_down=bool(desc & 0x20), image_id=data[18:18 + id_len],
                     footer=data.endswith(FOOTER_SIGNATURE), x_origin=x0, y_origin=y0)


def _tail(data: bytes) -> Tuple[bytes, int]:
    if not data.endswith(FOOTER_SIGNATURE) or len(data) < 44:
        return b"", 0
    ext, dev = struct.unpack("<II", data[-26:-18])
    starts = [o for o in (ext, dev) if 18 <= o < len(data) - 26]
    start = min(starts) if starts else len(data) - 26
    return data[start:], start


def read(source: Union[str, Path, bytes]) -> Tuple[np.ndarray, TgaLayout]:
    """Pixels as an (height, width, 3) uint8 RGB array, top row first, and
    the file's layout. A 32-bit file's alpha is dropped from the array (the
    map layers carry their meaning in RGB) and remembered in the layout so a
    write restores an opaque alpha channel."""
    data = Path(source).read_bytes() if not isinstance(source, (bytes, bytearray)) else bytes(source)
    layout = read_layout(data)
    try:
        with Image.open(BytesIO(data)) as img:
            img.load()
            mode = "RGBA" if layout.channels == 4 else "RGB"
            pix = np.asarray(img.convert(mode), dtype=np.uint8)
    except OSError:
        if not layout.rle:
            raise
        pix = _decode_rle(data, layout)        # packets that run across rows
    if layout.channels == 4:
        rgb = pix[..., :3].copy()
        a = pix[..., 3]
        layout.alpha = int(a.flat[0]) if (a == a.flat[0]).all() else a.copy()
    else:
        rgb = pix.copy()
    layout.tail, layout.tail_start = _tail(data)
    if layout.rle:
        layout.cross_rows = _crosses_rows(data, layout, rgb.shape[1], rgb.shape[0])
    return rgb, layout


def _decode_rle(data: bytes, layout: TgaLayout) -> np.ndarray:
    """Our own run-length decoder, for files Pillow refuses. Returns the
    pixels top row first in RGB(A) order."""
    w, h = struct.unpack_from("<HH", data, 12)
    c = layout.channels
    need = w * h
    pos = 18 + len(layout.image_id)
    out = bytearray(need * c)
    done = 0
    mv = memoryview(data)
    while done < need:
        if pos >= len(data):
            raise TgaError("run-length data ends before the image is complete")
        head = data[pos]
        n = min((head & 0x7F) + 1, need - done)
        if head & 0x80:
            out[done * c:(done + n) * c] = bytes(mv[pos + 1:pos + 1 + c]) * n
            pos += 1 + c
        else:
            out[done * c:(done + n) * c] = mv[pos + 1:pos + 1 + n * c]
            pos += 1 + c * ((head & 0x7F) + 1)
        done += n
    pix = np.frombuffer(bytes(out), np.uint8).reshape(h, w, c)
    if not layout.top_down:
        pix = pix[::-1]
    order = [2, 1, 0, 3][:c]                    # BGR(A) to RGB(A)
    return np.ascontiguousarray(pix[..., order])


def _crosses_rows(data: bytes, layout: TgaLayout, w: int, h: int, sample: int = 4096) -> bool:
    """Does any of the first packets run past the end of a row? Walking the
    first few thousand packets answers it without decoding the file."""
    pos = 18 + len(layout.image_id)
    c = layout.channels
    done = 0
    for _ in range(sample):
        if pos >= len(data) or done >= w * h:
            break
        head = data[pos]
        n = (head & 0x7F) + 1
        if done // w != (done + n - 1) // w:
            return True
        done += n
        pos += 1 + (c if head & 0x80 else c * n)
    return False


def encode(rgb: np.ndarray, layout: TgaLayout) -> bytes:
    """A TGA file for ``rgb`` ((h, w, 3) uint8, top row first) in ``layout``."""
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise TgaError("pixels must be an (h, w, 3) uint8 array")
    h, w, _ = rgb.shape
    if w > 0xFFFF or h > 0xFFFF:
        raise TgaError(f"{w} x {h} is larger than a TGA can hold (65535)")
    rows = rgb if layout.top_down else rgb[::-1]
    pix = rows[..., ::-1]                                  # file order is BGR
    if layout.channels == 4:
        alpha = layout.alpha
        if isinstance(alpha, np.ndarray) and alpha.shape == (h, w):
            plane = alpha if layout.top_down else alpha[::-1]
        else:
            plane = np.full((h, w), int(alpha) if not isinstance(alpha, np.ndarray) else 255, np.uint8)
        pix = np.concatenate([pix, plane[..., None].astype(np.uint8)], axis=2)
    pix = np.ascontiguousarray(pix)
    desc = (layout.alpha_bits & 0x0F) | (0x20 if layout.top_down else 0)
    header = struct.pack("<BBBHHBHHHHBB", len(layout.image_id), 0, layout.image_type,
                         0, 0, 0, layout.x_origin, layout.y_origin, w, h, layout.bits, desc)
    body = rle_encode(pix, layout.cross_rows) if layout.rle else pix.tobytes()
    out = header + layout.image_id + body
    if layout.footer and layout.tail:
        out += _moved_tail(layout.tail, layout.tail_start, len(out))
    elif layout.footer:
        out += struct.pack("<II", 0, 0) + FOOTER_SIGNATURE
    return out


def _moved_tail(tail: bytes, old_start: int, new_start: int) -> bytes:
    """The extension/developer areas and footer, with every file offset they
    hold moved by however much the pixel data grew or shrank."""
    delta = new_start - old_start
    t = bytearray(tail)
    ext, dev = struct.unpack("<II", t[-26:-18])

    def moved(o: int) -> int:
        return o + delta if o else 0

    if ext and ext - old_start + 495 <= len(t) - 26:
        base = ext - old_start
        for field in (470, 474, 478):           # colour-correction, stamp, scan-line
            v = struct.unpack_from("<I", t, base + field)[0]
            if v:
                struct.pack_into("<I", t, base + field, moved(v))
    struct.pack_into("<II", t, len(t) - 26, moved(ext), moved(dev))
    return bytes(t)


def encode_many(jobs) -> list:
    """encode() for several (rgb, layout) pairs, two at a time: most of the
    work is numpy, which lets another thread run alongside."""
    jobs = list(jobs)
    if len(jobs) < 2 or sys.platform == "emscripten":      # no threads in a browser
        return [encode(r, l) for r, l in jobs]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(lambda j: encode(*j), jobs))


def write(path: Union[str, Path], rgb: np.ndarray, layout: TgaLayout) -> None:
    Path(path).write_bytes(encode(rgb, layout))


def rle_encode(pix: np.ndarray, cross_rows: bool = False) -> bytes:
    """TGA run-length packets for (h, w, c) pixels already in file order.

    No packet crosses the end of a row. A run of two or more equal pixels is
    a repeat packet (header 0x80 | n-1, then one pixel); lone pixels in a row
    are gathered into raw packets (header n-1, then n pixels); both hold at
    most 128 pixels. Done for the whole image at once with numpy - a map
    layer is millions of pixels and a Python loop per run is far too slow.
    """
    h, w, c = pix.shape
    n = h * w
    if n == 0:
        return b""
    flat = np.ascontiguousarray(pix).reshape(n, c)
    if c == 4:
        keys = flat.view(np.uint32).ravel()
    else:
        keys = flat[:, 0].astype(np.uint32)
        for k in range(1, c):
            keys = (keys << 8) | flat[:, k]
    new_run = np.empty(n, dtype=bool)
    new_run[0] = True
    np.not_equal(keys[1:], keys[:-1], out=new_run[1:])
    del keys
    if not cross_rows:
        new_run[::w] = True                                # rows never share a run
    starts = np.flatnonzero(new_run)
    del new_run
    lengths = np.diff(np.append(starts, n))
    rep = lengths >= 2

    # repeat packets: each run of length L becomes ceil(L/128) packets; a
    # single pixel left over after the 128s is written as a raw packet, the
    # way the game's own files are (L = 129 is a repeat of 128 and a raw 1)
    r_starts, r_lens = starts[rep], lengths[rep]
    left_one = (r_lens % 128 == 1) & (r_lens > 1)
    lone_extra = r_starts[left_one] + r_lens[left_one] - 1
    r_lens = r_lens - left_one
    r_count = (r_lens + 127) // 128
    if len(r_count) and int(r_count.max()) == 1:
        r_start, r_size = r_starts, r_lens
    else:
        r_first = np.repeat(r_starts, r_count)
        r_part = np.arange(int(r_count.sum())) - np.repeat(np.cumsum(r_count) - r_count, r_count)
        r_size = np.minimum(128, np.repeat(r_lens, r_count) - 128 * r_part)
        r_start = r_first + 128 * r_part

    # raw packets: consecutive lone pixels in one row, up to 128 at a time.
    # Marking them on a pixel mask keeps everything in order without a sort.
    lone_mask = np.zeros(n, dtype=bool)
    lone_mask[starts[~rep]] = True
    lone_mask[lone_extra] = True
    lone = np.flatnonzero(lone_mask)
    if len(lone):
        brk = np.ones(len(lone), dtype=bool)
        brk[1:] = lone[1:] != lone[:-1] + 1
        if not cross_rows:
            brk[1:] |= lone[1:] % w == 0
        group = np.cumsum(brk) - 1
        first_of_group = np.flatnonzero(brk)
        rank = np.arange(len(lone)) - first_of_group[group]
        chunk_start = brk | (rank % 128 == 0)
        c_idx = np.flatnonzero(chunk_start)
        l_start = lone[c_idx]
        l_size = np.diff(np.append(c_idx, len(lone)))
    else:
        l_start = l_size = np.zeros(0, dtype=np.int64)

    # packets in file order: every packet starts at a distinct pixel, so a
    # pixel-sized table read back in order sorts them
    at = np.zeros(n, dtype=np.uint8)                       # 1 repeat packet, 2 raw
    at[r_start] = 1
    at[l_start] = 2
    p_start = np.flatnonzero(at)
    p_rep = at[p_start] == 1
    del at
    p_size = np.empty(len(p_start), dtype=np.int64)
    p_size[p_rep] = r_size                                  # both already in pixel order
    p_size[~p_rep] = l_size

    n_pix = np.where(p_rep, 1, p_size)                     # pixels each packet carries
    header = np.where(p_rep, 0x80 | (p_size - 1), p_size - 1).astype(np.uint8)
    pkt_bytes = 1 + n_pix * c
    offsets = np.cumsum(pkt_bytes) - pkt_bytes
    total = int(pkt_bytes.sum())
    # the pixels carried are the repeat packets' first pixels and every lone
    # pixel, and they go out in pixel order
    lone_mask[r_start] = True
    src = np.flatnonzero(lone_mask)
    out = np.empty(total, dtype=np.uint8)
    is_head = np.zeros(total, dtype=bool)
    is_head[offsets] = True
    out[offsets] = header
    out[~is_head] = flat[src].reshape(-1)
    return out.tobytes()
