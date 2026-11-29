"""The base game's packs (``packs/data_0.pack`` ... ``data_4.pack``,
``localized.pack``, ``voices.pack``), read without unpacking them.

A mod ships only what it changes; the game finds everything else in these
packs. Reading their index tells a check whether a file a mod names is a
vanilla file (fine) or missing everywhere; reading a file out gives the
base game's own copy (used by New mod folder instead of an empty file).

Layout, little endian::

    "PACK"  u16 0  u16 version  u32 files  u32 index-bytes  u32 blocks  u32 0
    u32 x (files - 1)    where each record starts, after the first
    u32 x blocks         packed size of each block
    records:  u32 offset  u32 first-block  u32 size  u32 packed-size  name NUL (padded to 4)
    then the file data, block by block

A file is cut into 64 KiB pieces, each compressed on its own with LZO1X; a
block whose packed size equals its real size is stored as it is.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

BLOCK = 0x10000
PACK_NAMES = ("data_0.pack", "data_1.pack", "data_2.pack", "data_3.pack", "data_4.pack",
              "localized.pack", "voices.pack")


class PackError(ValueError):
    pass


# ---------------------------------------------------------------------------
# LZO1X decompression

def lzo1x(src: bytes, out_len: int) -> bytes:
    """Decode one LZO1X stream to ``out_len`` bytes."""
    out = bytearray()
    ip = 0
    n = len(src)

    def need(k):
        if ip + k > n:
            raise PackError("an LZO block ends early")

    def zeros_then(base):
        nonlocal ip
        t = 0
        while True:
            need(1)
            b = src[ip]
            if b:
                break
            t += 255
            ip += 1
        ip += 1
        return t + base + b

    def copy_back(dist, length):
        start = len(out) - dist
        if start < 0:
            raise PackError("an LZO match points before the start of the block")
        if dist >= length:
            out.extend(out[start:start + length])
        else:
            for k in range(length):
                out.append(out[start + k])

    need(1)
    t = src[ip]
    state = 0                      # 0: read an instruction; 1: just after a literal run; 2: trailing literals
    if t > 17:
        ip += 1
        t -= 17
        need(t)
        out.extend(src[ip:ip + t])
        ip += t
        state = 1 if t >= 4 else 3
    while True:
        if state == 0:
            need(1)
            t = src[ip]
            ip += 1
            if t < 16:
                if t == 0:
                    t = zeros_then(15)
                need(t + 3)
                out.extend(src[ip:ip + t + 3])
                ip += t + 3
                state = 1
                continue
        elif state == 1:
            need(1)
            t = src[ip]
            ip += 1
            if t < 16:
                need(1)
                dist = 1 + 0x0800 + (t >> 2) + (src[ip] << 2)
                ip += 1
                copy_back(dist, 3)
                state = 2
                t_trail = src[ip - 2] & 3
                if t_trail == 0:
                    state = 0
                    continue
                need(t_trail)
                out.extend(src[ip:ip + t_trail])
                ip += t_trail
                need(1)
                t = src[ip]
                ip += 1
                state = 4
        if state == 3:
            # a first literal run of 1-3 bytes: the next instruction is a match
            need(1)
            t = src[ip]
            ip += 1
            state = 4
        # a match instruction in t (state 0 with t >= 16, or 4 with any t)
        while True:
            if t >= 64:
                need(1)
                dist = 1 + ((t >> 2) & 7) + (src[ip] << 3)
                ip += 1
                copy_back(dist, (t >> 5) + 1)
            elif t >= 32:
                length = t & 31
                if length == 0:
                    length = zeros_then(31)
                need(2)
                dist = 1 + ((src[ip] | (src[ip + 1] << 8)) >> 2)
                ip += 2
                copy_back(dist, length + 2)
            elif t >= 16:
                length = t & 7
                if length == 0:
                    length = zeros_then(7)
                need(2)
                d = ((t & 8) << 11) + ((src[ip] | (src[ip + 1] << 8)) >> 2)
                ip += 2
                if d == 0:
                    if len(out) != out_len:
                        raise PackError(f"an LZO block decoded to {len(out)} bytes, not {out_len}")
                    return bytes(out)
                copy_back(d + 0x4000, length + 2)
            else:
                need(1)
                dist = 1 + (t >> 2) + (src[ip] << 2)
                ip += 1
                copy_back(dist, 2)
            trail = src[ip - 2] & 3
            if trail == 0:
                state = 0
                break
            need(trail)
            out.extend(src[ip:ip + trail])
            ip += trail
            need(1)
            t = src[ip]
            ip += 1


# ---------------------------------------------------------------------------
# one pack

@dataclass
class Entry:
    name: str           # data/..., lower case
    offset: int
    first_block: int
    size: int
    packed: int


class Pack:
    def __init__(self, path):
        self.path = Path(path)
        with open(self.path, "rb") as f:
            head = f.read(24)
            if len(head) < 24 or head[:4] != b"PACK":
                raise PackError(f"{self.path.name} isn't a game pack")
            _, version, files, index_bytes, blocks, _ = struct.unpack("<HHIIII", head[4:24])
            offsets = struct.unpack(f"<{max(0, files - 1)}I", f.read(4 * max(0, files - 1)))
            self.block_sizes = struct.unpack(f"<{blocks}I", f.read(4 * blocks))
            records = f.read(index_bytes)
        self.version = version
        self.entries: Dict[str, Entry] = {}
        starts = (0,) + offsets
        for s in starts:
            off, fb, size, packed = struct.unpack_from("<IIII", records, s)
            end = records.index(b"\0", s + 16)
            name = records[s + 16:end].decode("latin-1").replace("\\", "/").lower()
            self.entries[name] = Entry(name, off, fb, size, packed)

    def __contains__(self, name: str) -> bool:
        return name.lower().replace("\\", "/") in self.entries

    def read(self, name: str) -> bytes:
        e = self.entries.get(name.lower().replace("\\", "/"))
        if e is None:
            raise KeyError(name)
        out = bytearray()
        with open(self.path, "rb") as f:
            f.seek(e.offset)
            left, b = e.size, e.first_block
            while left > 0:
                want = min(BLOCK, left)
                psize = self.block_sizes[b]
                chunk = f.read(psize)
                out += chunk if psize == want else lzo1x(chunk, want)
                left -= want
                b += 1
        if len(out) != e.size:
            raise PackError(f"{name} read out at {len(out)} bytes, not {e.size}")
        return bytes(out)


class GamePacks:
    """Every pack of a game install, opened on first use. Names are looked up
    as the game does, ``data/<path>``, ignoring case."""

    def __init__(self, game_root):
        self.root = Path(game_root)
        self._packs: Optional[List[Pack]] = None
        self.problems: List[str] = []

    @classmethod
    def for_mod(cls, data_dir) -> Optional["GamePacks"]:
        """The packs the game reads for a mod in ``<game>/mods/<mod>/data``:
        the mod's own ``packs`` folder first (the Kingdoms campaigns keep most
        of their files there), then the game's. None when there are neither."""
        d = Path(data_dir)
        root = d.parent
        own = ModPacks.of(root)
        game = None
        if root.parent.name.lower() == "mods" and (root.parent.parent / "packs").is_dir():
            game = cls(root.parent.parent)
        if own is not None and game is not None:
            return PackChain([own, game])
        return own or game

    def _names(self) -> List[str]:
        return list(PACK_NAMES)

    @property
    def packs(self) -> List[Pack]:
        if self._packs is None:
            self._packs = []
            for name in self._names():
                p = self.root / "packs" / name
                if p.is_file():
                    try:
                        self._packs.append(Pack(p))
                    except (OSError, PackError, struct.error) as exc:
                        self.problems.append(f"{name}: {exc}")
        return self._packs

    #: what a file's name starts with inside these packs, tried in turn
    prefixes = ("data/", "")

    @staticmethod
    def _rel(rel: str) -> str:
        r = rel.replace("\\", "/").lower().lstrip("/")
        return r[5:] if r.startswith("data/") else r

    def _key(self, p: Pack, rel: str) -> Optional[str]:
        for pre in self.prefixes:
            k = pre + rel
            if k in p.entries:
                return k
        return None

    def where(self, rel: str) -> Optional[Pack]:
        r = self._rel(rel)
        for p in self.packs:
            if self._key(p, r):
                return p
        return None

    def has(self, rel: str) -> bool:
        return self.where(rel) is not None

    def read(self, rel: str) -> Optional[bytes]:
        r = self._rel(rel)
        for p in self.packs:
            k = self._key(p, r)
            if k:
                return p.read(k)
        return None

    def names(self) -> Iterator[str]:
        """Every file, as ``data/<path>`` (lower case)."""
        for p in self.packs:
            for n in p.entries:
                for pre in self.prefixes:
                    if pre and n.startswith(pre):
                        yield "data/" + n[len(pre):]
                        break


class ModPacks(GamePacks):
    """The packs in a mod's own ``packs`` folder, whatever they're called."""

    @classmethod
    def of(cls, mod_root) -> Optional["ModPacks"]:
        d = Path(mod_root) / "packs"
        if d.is_dir() and any(f.suffix.lower() == ".pack" for f in d.iterdir()):
            return cls(mod_root)
        return None

    def _names(self) -> List[str]:
        return sorted(f.name for f in (self.root / "packs").iterdir() if f.suffix.lower() == ".pack")

    @property
    def prefixes(self):
        # the Kingdoms campaigns name their files mods/<campaign>/data/...
        return (f"mods/{self.root.name.lower()}/data/", "data/", "")


class PackChain(GamePacks):
    """Several sets of packs looked in, in order."""

    def __init__(self, parts: List[GamePacks]):
        super().__init__(parts[0].root)
        self.parts = parts

    @property
    def packs(self) -> List[Pack]:
        out: List[Pack] = []
        for p in self.parts:
            out += p.packs
        self.problems = [x for p in self.parts for x in p.problems]
        return out

    @property
    def own(self) -> GamePacks:
        return self.parts[0]

    def where(self, rel: str) -> Optional[Pack]:
        for part in self.parts:
            p = part.where(rel)
            if p is not None:
                return p
        return None

    def read(self, rel: str) -> Optional[bytes]:
        for part in self.parts:
            if part.where(rel) is not None:
                return part.read(rel)
        return None

    def names(self) -> Iterator[str]:
        for part in self.parts:
            yield from part.names()
