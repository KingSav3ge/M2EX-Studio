"""Reading the games' archives: Medieval II's .pack (versions 3 and 4) and
Rome's .pak (PAK0 and PAK1).

The layouts are from docs/pack_formats.md in the REX/M2EX engine source,
which records them as the engine reads them:

  .pack v3   header, name table (offset, chunk index, size, stored span, name),
             a table of chunk sizes, then each file as 64 KB chunks, each
             LZO1X compressed or stored raw when compression gained nothing
  .pack v4   header, name offsets, name table (64-bit offset, size, stored
             size, codec, name), then each file as one zstd frame or raw
  .pak       "PAK0"/"PAK1", 16-bit names, a table of end offsets, raw files

TWEX 0.5.0: a v3 .pack is first read with the layout the game's own packs
have, as M2EX Studio reads them (24-byte header, record starts, block
sizes, records); M2EX Studio's reader was run on the real localized.pack and
data_4.pack. 0.4.0 read v3 with a different layout taken from the engine
notes; that layout is still tried when the first doesn't fit.

Names are folded as the engine folds them: lower case, forward slashes.
Writing archives is formats/packwrite.py. LZO1X is decoded in pure
Python (slow but dependency-free; fine for text files). zstd needs the
standard library's compression.zstd (Python 3.14) or the zstandard package;
without either, v4 entries that are stored raw still read and compressed
ones raise ArchiveError saying so.

Not yet checked against a real archive: the test archives are written by
the tests from the same specification (and LZO by the reference library).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Dict, List, Optional

CHUNK = 1 << 16
PACK_MAGIC = 0x4B434150
DEMO_KEYS = (41277, 40712)      # the 2004 demo's dpack_0 and dpack_1, from the engine's notes


class ArchiveError(ValueError):
    pass


@dataclass
class Entry:
    name: str                 # folded: lower case, forward slashes
    size: int                 # uncompressed
    offset: int
    stored: int               # bytes on disk
    codec: str = "stored"     # stored, lzo, zstd
    index: int = 0            # v3: first chunk in the chunk-size table


def fold(name: str) -> str:
    return name.replace("\\", "/").lower()


def lzo1x_decompress(src: bytes, expected: Optional[int] = None) -> bytes:
    """Decode one LZO1X stream (the decoder of minilzo's lzo1x_decompress, restated)."""
    out = bytearray()
    ip = 0

    def match(dist: int, length: int) -> None:
        start = len(out) - dist
        if dist <= 0 or start < 0:
            raise ArchiveError("LZO data points before the start of the output")
        if dist >= length:
            out.extend(out[start:start + length])
        else:
            for i in range(length):
                out.append(out[start + i])

    try:
        t = src[0]
        mode = "literal"
        if t > 17:
            ip, t = 1, t - 17
            out += src[ip:ip + t]
            ip += t
            if t < 4:
                t = src[ip]
                ip += 1
                mode = "match"
            else:
                mode = "first"
        while True:
            if mode == "literal":
                t = src[ip]
                ip += 1
                if t >= 16:
                    mode = "match"
                    continue
                if t == 0:
                    while src[ip] == 0:
                        t += 255
                        ip += 1
                    t += 15 + src[ip]
                    ip += 1
                out += src[ip:ip + t + 3]
                ip += t + 3
                mode = "first"
                continue
            if mode == "first":
                t = src[ip]
                ip += 1
                if t >= 16:
                    mode = "match"
                    continue
                match(1 + 0x800 + (t >> 2) + (src[ip] << 2), 3)
                ip += 1
            elif t >= 64:
                match(1 + ((t >> 2) & 7) + (src[ip] << 3), (t >> 5) + 1)
                ip += 1
            elif t >= 32:
                t &= 31
                if t == 0:
                    while src[ip] == 0:
                        t += 255
                        ip += 1
                    t += 31 + src[ip]
                    ip += 1
                match(1 + (src[ip] >> 2) + (src[ip + 1] << 6), t + 2)
                ip += 2
            elif t >= 16:
                dist = (t & 8) << 11
                t &= 7
                if t == 0:
                    while src[ip] == 0:
                        t += 255
                        ip += 1
                    t += 7 + src[ip]
                    ip += 1
                dist += (src[ip] >> 2) + (src[ip + 1] << 6)
                ip += 2
                if dist == 0:
                    break                                   # the end marker
                match(dist + 0x4000, t + 2)
            else:
                match(1 + (t >> 2) + (src[ip] << 2), 2)
                ip += 1
            t = src[ip - 2] & 3                             # literals that follow a match
            if t == 0:
                mode = "literal"
                continue
            out += src[ip:ip + t]
            ip += t
            t = src[ip]
            ip += 1
            mode = "match"
    except IndexError:
        raise ArchiveError("LZO data ends early")
    if expected is not None and len(out) != expected:
        raise ArchiveError(f"LZO data decoded to {len(out)} bytes, expected {expected}")
    return bytes(out)


def _zstd(data: bytes, size: int) -> bytes:
    try:
        from compression import zstd                         # Python 3.14
        return zstd.decompress(data)
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(data, max_output_size=size)
    except ImportError:
        raise ArchiveError("this entry is zstd compressed: reading it needs Python 3.14 or the zstandard package "
                           "(pip install zstandard)")


class Archive:
    """An open archive: entries by folded name, and read(name)."""

    def __init__(self, path):
        self.path = Path(path)
        self.kind = ""
        self.entries: Dict[str, Entry] = {}
        self._chunks: List[int] = []
        with self.path.open("rb") as f:
            head = f.read(20)
            if head[:4] in (b"PAK0", b"PAK1"):
                self._open_pak(f, head)
            elif len(head) == 20 and struct.unpack_from("<I", head)[0] == PACK_MAGIC:
                self._open_pack(f, head)
            else:
                raise ArchiveError(f"{self.path.name} is neither a .pack nor a .pak archive")

    # -- Rome ---------------------------------------------------------------
    def _open_pak(self, f, head: bytes) -> None:
        magic = head[:4].decode("ascii")
        f.seek(0)
        data_head = f.read(16)
        for key in (None,) + DEMO_KEYS:
            try:
                self._read_pak(f, magic, data_head, key)
                self.kind = magic + (" (demo, obscured index)" if key else "")
                return
            except ArchiveError:
                self.entries = {}
        raise ArchiveError(f"{self.path.name}: the {magic} index doesn't read (not plain, and not a known demo key)")

    def _read_pak(self, f, magic: str, head: bytes, key: Optional[int]) -> None:
        size = self.path.stat().st_size
        seed = [key or 0]

        def draw() -> int:
            if key is None:
                return 0
            seed[0] = (seed[0] * 214013 + 2531011) & 0xFFFFFFFF
            return (seed[0] >> 16) & 0x7FFF
        blob_len = struct.unpack_from("<I", head, 4)[0] ^ draw()
        count = struct.unpack_from("<I", head, 8)[0] ^ draw()
        align = struct.unpack_from("<I", head, 12)[0] ^ draw() if (magic == "PAK1" or key is not None) else 0
        pos = 16 if magic == "PAK1" else 12
        if blob_len * 2 + count * 4 + pos > size or count > 2_000_000:
            raise ArchiveError("index larger than the file")
        f.seek(pos)
        raw = f.read(blob_len * 2)
        units = list(struct.unpack(f"<{blob_len}H", raw))
        if key is not None:
            units = [u ^ draw() for u in units]
        text = "".join(map(chr, units))
        names = text.split("\0")
        if names and names[-1] == "":
            names.pop()
        if len(names) != count:
            raise ArchiveError("name count doesn't match the header")
        ends = list(struct.unpack(f"<{count}I", f.read(count * 4)))
        if key is not None:
            ends = [e ^ draw() for e in ends]
        first = pos + blob_len * 2 + count * 4
        for name, end in zip(names, ends):
            if magic == "PAK1" and align > 1:
                first = (first + align - 1) // align * align
            if end < first or end > size:
                raise ArchiveError("an entry runs past the end of the file")
            e = Entry(fold(name), end - first, first, end - first)
            self.entries[e.name] = e
            first = end

    # -- Medieval II ----------------------------------------------------------
    def _open_pack(self, f, head: bytes) -> None:
        _magic, version, count, name_size, last = struct.unpack("<5I", head)
        size = self.path.stat().st_size
        if version == 0x00030000:
            if self._open_game_pack3(f, size):
                return
            self.entries, self._chunks = {}, []
            f.seek(20)
            self.kind = "PACK v3 (engine-notes layout)"
            table = f.read(name_size)
            self._chunks = list(struct.unpack(f"<{last // 4}I", f.read(last // 4 * 4)))
            pos = 0
            for _ in range(count):
                if pos + 17 > len(table):
                    raise ArchiveError("the name table ends early")
                offset, index, full, real = struct.unpack_from("<4I", table, pos)
                end = table.index(b"\0", pos + 16)
                e = Entry(fold(table[pos + 16:end].decode("latin-1")), full, offset, real, "lzo", index)
                if offset + real > size:
                    raise ArchiveError(f"{e.name} runs past the end of the file")
                self.entries[e.name] = e
                pos = end + 1
        elif version == 0x00040000:
            if last != 0:
                raise ArchiveError("a .pack v4 with flags this reader doesn't know: it is from a newer engine")
            self.kind = "PACK v4"
            offsets = struct.unpack(f"<{count}I", f.read(count * 4))
            table = f.read(name_size)
            for pos in offsets:
                offset, full, stored, codec = struct.unpack_from("<QIIB", table, pos)
                end = table.index(b"\0", pos + 17)
                if codec not in (0, 2):
                    raise ArchiveError(f"codec {codec} isn't one this format defines")
                e = Entry(fold(table[pos + 17:end].decode("utf-8")), full, offset, stored, "zstd" if codec else "stored")
                if offset + stored > size or (codec == 0 and stored != full):
                    raise ArchiveError(f"{e.name}: sizes don't agree with the file")
                self.entries[e.name] = e
        else:
            raise ArchiveError(f"{self.path.name}: .pack version {version >> 16} isn't known")

    def _open_game_pack3(self, f, size: int) -> bool:
        """The layout the game's own packs have, as M2EX Studio reads them (run there on the real
        localized.pack and data_4.pack): a 24-byte header ("PACK", u16 0, u16 3, files,
        record-bytes, blocks, 0), the start of each record after the first, each block's
        stored size, then the records (offset, first block, size, stored size, name NUL,
        padded to 4). False when the file isn't laid out so."""
        f.seek(0)
        head = f.read(24)
        if len(head) < 24:
            return False
        _z, _v, files, index_bytes, blocks, tail = struct.unpack("<HHIIII", head[4:24])
        if tail != 0 or files == 0 or 24 + 4 * (files - 1 + blocks) + index_bytes > size:
            return False
        try:
            starts = (0,) + struct.unpack(f"<{files - 1}I", f.read(4 * (files - 1)))
            chunks = list(struct.unpack(f"<{blocks}I", f.read(4 * blocks)))
            records = f.read(index_bytes)
            entries = {}
            for st in starts:
                off, first, full, real = struct.unpack_from("<4I", records, st)
                end = records.index(b"\0", st + 16)
                need = (full - 1) // CHUNK + 1 if full else 0
                if off > size or first + need > blocks or off + sum(chunks[first:first + need]) > size:
                    return False
                e = Entry(fold(records[st + 16:end].decode("latin-1")), full, off, real, "lzo", first)
                entries[e.name] = e
        except (struct.error, ValueError):
            return False
        self.entries, self._chunks, self.kind = entries, chunks, "PACK v3"
        return True

    # -- reading ----------------------------------------------------------------
    def names(self) -> List[str]:
        return sorted(self.entries)

    def read(self, name: str) -> bytes:
        e = self.entries.get(fold(name))
        if e is None:
            raise KeyError(name)
        with self.path.open("rb") as f:
            f.seek(e.offset)
            raw = f.read(e.stored)
        if e.codec == "stored":
            return raw
        if e.codec == "zstd":
            data = _zstd(raw, e.size)
            if len(data) != e.size:
                raise ArchiveError(f"{e.name}: decoded to {len(data)} bytes, expected {e.size}")
            return data
        out = bytearray()                                    # v3: 64 KB chunks
        pos = 0
        chunks = (e.size - 1) // CHUNK + 1 if e.size else 0
        for k in range(chunks):
            want = min(CHUNK, e.size - k * CHUNK)
            try:
                comp = self._chunks[e.index + k]
            except IndexError:
                raise ArchiveError(f"{e.name}: its chunks aren't in the chunk table")
            piece = raw[pos:pos + comp]
            pos += comp
            out += piece if comp == want else lzo1x_decompress(piece, want)
        return bytes(out)
