"""An LZO1X compressor, in pure Python, for the blocks of a Medieval II .pack v3.

The game's packs keep each 64 KiB block LZO1X compressed (or stored as it is when
compressing gained nothing). TWEX 0.5 to 0.8 stored every block as it is; 0.9
compresses them with this encoder.

The stream it writes is the LZO1X format that minilzo's lzo1x_decompress reads
(and that twex.formats.archive.lzo1x_decompress and M2EX Studio's reader restate):
a first literal run, then matches, each followed by 0 to 3 literals in its own low
bits or by a longer literal run, and the end marker 0x11 0x00 0x00. Matches use
the three kinds LZO1X-1 writes: M2 (3 to 8 bytes, up to 2 KiB back), M3 (any
length, up to 16 KiB back) and M4 (any length, up to 48 KiB back). This is a
plain greedy encoder with a hash of three bytes, written for TWEX from the format
the decoder defines; it is not minilzo's code, and its output is a little larger
than lzo1x_1's. Every block it writes is read back through the decoder before the
archive is used (twex.formats.packwrite does that).
"""
from __future__ import annotations

M2_MAX_LEN = 8
M2_MAX_OFFSET = 0x0800
M3_MAX_OFFSET = 0x4000
M4_MAX_OFFSET = 0xBFFF
MIN_MATCH = 3
HASH_BITS = 14
END = b"\x11\x00\x00"


def _extend(out: bytearray, n: int) -> None:
    """A long count: zero bytes for each 255, then the rest."""
    while n > 255:
        n -= 255
        out.append(0)
    out.append(n)


def _literals(out: bytearray, data: bytes, start: int, end: int) -> None:
    t = end - start
    if t <= 0:
        return
    if not out:                                     # the first run of the stream
        if t <= 238:
            out.append(17 + t)
        else:
            out.append(0)
            _extend(out, t - 18)
    elif t <= 3:
        out[-2] |= t                                # in the low bits of the last match
    elif t <= 18:
        out.append(t - 3)
    else:
        out.append(0)
        _extend(out, t - 18)
    out += data[start:end]


def _match(out: bytearray, dist: int, length: int) -> None:
    if length <= M2_MAX_LEN and dist <= M2_MAX_OFFSET:
        d = dist - 1
        out.append(((length - 1) << 5) | ((d & 7) << 2))
        out.append(d >> 3)
        return
    if dist <= M3_MAX_OFFSET:
        d = dist - 1
        if length <= 33:
            out.append(32 | (length - 2))
        else:
            out.append(32)
            _extend(out, length - 33)
        out.append((d & 63) << 2)
        out.append(d >> 6)
        return
    d = dist - 0x4000
    hi = (d >> 11) & 8
    if length <= 9:
        out.append(16 | hi | (length - 2))
    else:
        out.append(16 | hi)
        _extend(out, length - 9)
    out.append((d & 63) << 2)
    out.append((d >> 6) & 0xFF)               # bit 14 went into the opcode above


def _hash(data: bytes, i: int, mask: int) -> int:
    # the same on every run, so the same files always make the same archive
    return ((data[i] << 10) ^ (data[i + 1] << 5) ^ data[i + 2]) * 2654435761 >> 13 & mask


def compress(data: bytes) -> bytes:
    """One LZO1X stream for data (at most 64 KiB is what a .pack block holds; longer works too)."""
    n = len(data)
    out = bytearray()
    if n == 0:
        return bytes(END)
    table = {}
    ip = 0
    lit = 0                                          # where the pending literal run starts
    limit = n - MIN_MATCH
    mask = (1 << HASH_BITS) - 1
    while ip <= limit:
        key = data[ip:ip + 3]
        h = _hash(data, ip, mask)
        cand = table.get(h)
        table[h] = ip
        if cand is not None and ip - cand <= M4_MAX_OFFSET and data[cand:cand + 3] == key:
            dist = ip - cand
            length = 3
            while ip + length < n and data[cand + length] == data[ip + length]:
                length += 1
            _literals(out, data, lit, ip)
            _match(out, dist, length)
            end = ip + length
            for k in range(ip + 1, min(end, limit + 1)):
                table[_hash(data, k, mask)] = k
            ip = end
            lit = ip
        else:
            ip += 1
    _literals(out, data, lit, n)
    out += END
    return bytes(out)
