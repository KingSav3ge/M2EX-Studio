"""Writing the games' archives: Medieval II's .pack (v3 and v4) and Rome's
.pak (PAK0 and PAK1), from files you give.

None of Warrior_Queen's repositories writes archives (the Build Tool leaves
packing to the engine's own tools/pack.exe), so this is written for TWIT from
the two readers it has to satisfy:

  .pack v3   the layout of the game's own packs, as M2EX Studio reads them
             (formats/pack.py of M2EX Studio by KingSav3ge / Ian Cameron, run
             on the real localized.pack and data_4.pack): a 24-byte header,
             where each record after the first starts, each block's stored
             size, the records, then the data. Files are cut into 64 KiB
             blocks. TWIT stores every block as it is (a block whose stored
             size equals its real size is read raw), so no LZO encoder is
             needed; the archive is larger than one pack.exe would make.
  .pack v4   the engine notes' layout that twit.formats.archive reads: name
             offsets, records (64-bit offset, size, stored size, codec, name),
             each file one zstd frame (codec 2) when Python has zstd (3.14's
             compression.zstd or the zstandard package) and it gains
             something, else stored raw (codec 0).
  .pak       "PAK0" or "PAK1" (PAK1 aligns each file), UTF-16 names, a table
             of where each file ends, the files.

Every archive written here reads back through twit.formats.archive (and v3
through the ported M2EX Studio reader too) in the tests. None has been
loaded by the game yet: try a built pack on a copy of the game before you
ship it, and prefer the engine's pack.exe for a release.
"""
from __future__ import annotations

from pathlib import Path
import struct
from typing import Dict, Iterable, List, Tuple

BLOCK = 1 << 16
FORMATS = ("pack3", "pack4", "pak0", "pak1")
MAX_BYTES = 1 << 30        # archives are built in memory: refuse more than 1 GiB of files at once


class PackWriteError(ValueError):
    pass


def _name(n: str) -> str:
    n = n.replace("\\", "/").lstrip("/")
    if not n or ".." in n.split("/"):
        raise PackWriteError(f"refusing the archive name {n!r}")
    return n


def _sorted(files: Dict[str, bytes]) -> List[Tuple[str, bytes]]:
    total = sum(len(v) for v in files.values())
    if total > MAX_BYTES:
        raise PackWriteError(f"{total / 2**20:,.0f} MiB of files: TWIT builds archives in memory and stops at "
                             f"{MAX_BYTES / 2**20:,.0f} MiB. Split them into several archives.")
    return sorted(((_name(k), v) for k, v in files.items()), key=lambda kv: kv[0].lower())


def _lzo_block(block: bytes) -> bytes:
    from .archive import lzo1x_decompress
    from .lzo import compress
    z = compress(block)
    if len(z) >= len(block):
        return block                                 # stored: the reader takes size == stored as raw
    if lzo1x_decompress(z, len(block)) != block:     # never expected; a block is never trusted unread
        raise PackWriteError("an LZO block didn't decode back to its data; nothing was written")
    return z


def _zstd_compressor():
    try:
        from compression import zstd                 # Python 3.14
        return zstd.compress
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdCompressor(level=19).compress
    except ImportError:
        return None


def zstd_available() -> bool:
    return _zstd_compressor() is not None


def pack3(files: Dict[str, bytes], compress: bool = True) -> bytes:
    items = _sorted(files)
    if not items:
        raise PackWriteError("no files to pack")
    records = bytearray()
    starts: List[int] = []
    blocks: List[int] = []
    layout = []                                      # (record start, first block)
    for name, data in items:
        starts.append(len(records))
        first = len(blocks)
        n = (len(data) - 1) // BLOCK + 1 if data else 0
        blocks += [min(BLOCK, len(data) - k * BLOCK) for k in range(n)]
        layout.append(first)
        raw = name.encode("latin-1", errors="strict") + b"\0"
        raw += b"\0" * (-(16 + len(raw)) % 4)
        records += b"\0" * 16 + raw                  # offsets filled in below
    head_len = 24 + 4 * (len(items) - 1) + 4 * len(blocks)
    data_at = head_len + len(records)
    body = bytearray()
    for (name, data), st, first in zip(items, starts, layout):
        start = len(body)
        n = (len(data) - 1) // BLOCK + 1 if data else 0
        for k in range(n):
            block = data[k * BLOCK:(k + 1) * BLOCK]
            stored = _lzo_block(block) if compress else block
            blocks[first + k] = len(stored)
            body += stored
        struct.pack_into("<4I", records, st, data_at + start, first, len(data), len(body) - start)
    head = b"PACK" + struct.pack("<HHIIII", 0, 3, len(items), len(records), len(blocks), 0)
    return (head + struct.pack(f"<{len(items) - 1}I", *starts[1:]) + struct.pack(f"<{len(blocks)}I", *blocks)
            + bytes(records) + bytes(body))


def pack4(files: Dict[str, bytes], compress: bool = True) -> bytes:
    items = _sorted(files)
    zc = _zstd_compressor() if compress else None
    if not items:
        raise PackWriteError("no files to pack")
    recs = []
    for name, data in items:
        recs.append(name.encode("utf-8") + b"\0")
    rec_len = [8 + 4 + 4 + 1 + len(r) for r in recs]
    table_len = sum(rec_len)
    data_at = 20 + 4 * len(items) + table_len
    offsets, table, body = [], bytearray(), bytearray()
    for (name, data), r in zip(items, recs):
        offsets.append(len(table))
        stored, codec = data, 0
        if zc and data:
            z = zc(data)
            if len(z) < len(data):
                stored, codec = z, 2
        table += struct.pack("<QIIB", data_at + len(body), len(data), len(stored), codec) + r
        body += stored
    return (struct.pack("<5I", 0x4B434150, 0x00040000, len(items), len(table), 0)
            + struct.pack(f"<{len(items)}I", *offsets) + bytes(table) + bytes(body))


def pak(files: Dict[str, bytes], kind: str = "PAK0", align: int = 4) -> bytes:
    items = _sorted(files)
    if not items:
        raise PackWriteError("no files to pack")
    names = "".join(n + "\0" for n, _ in items)
    units = [ord(c) for c in names]
    if any(u > 0xFFFF for u in units):
        raise PackWriteError("a name has a character Rome's archives can't hold")
    head = kind.encode("ascii") + struct.pack("<I", len(units)) + struct.pack("<I", len(items))
    if kind == "PAK1":
        head += struct.pack("<I", align)
    first = len(head) + 2 * len(units) + 4 * len(items)
    ends, body, pos = [], bytearray(), first
    for _n, data in items:
        if kind == "PAK1" and align > 1:
            pad = -pos % align
            body += b"\0" * pad
            pos += pad
        body += data
        pos += len(data)
        ends.append(pos)
    return head + struct.pack(f"<{len(units)}H", *units) + struct.pack(f"<{len(ends)}I", *ends) + bytes(body)


def build(files: Dict[str, bytes], fmt: str, compress: bool = True) -> bytes:
    """An archive of files. compress: LZO1X blocks in pack3, zstd in pack4 when Python has it;
    Rome's .pak has no compression, so it is stored either way."""
    if fmt == "pack3":
        return pack3(files, compress)
    if fmt == "pack4":
        return pack4(files, compress)
    if fmt in ("pak0", "pak1"):
        return pak(files, fmt.upper())
    raise PackWriteError(f"unknown archive format {fmt!r}; one of {', '.join(FORMATS)}")


def gather(folder, prefix: str = "", match: Iterable[str] = ()) -> Dict[str, bytes]:
    """Every file under folder, named by its path from folder (forward slashes), with prefix before it."""
    import fnmatch
    root = Path(folder)
    if not root.is_dir():
        raise PackWriteError(f"{folder} is not a folder")
    pats = [m.strip() for m in match if m.strip()]
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".twex" not in p.relative_to(root).parts:
            rel = p.relative_to(root).as_posix()
            if pats and not any(fnmatch.fnmatch(rel.lower(), m.lower()) for m in pats):
                continue
            out[(prefix.rstrip("/") + "/" if prefix else "") + rel] = p.read_bytes()
    return out
