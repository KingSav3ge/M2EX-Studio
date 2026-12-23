"""The sample packs (data/sounds/*.idx with *.dat) and the events pack
(data/sounds/events.idx/.dat).

Sample packs, as the engine reads them:

    header (24 bytes, the same in .idx and .dat)
        char[8]  "SND.PACK"
        u32      version            5 for Medieval II (M2EX), 4 for Rome (REX)
        u32      records
        u32      required records   the first N records the engine loads on low settings
        u32      required size      their bytes in the .dat
    .idx record, one after another
        u32 offset in the .dat, u32 size, u32 rate, i32 bits, i32 channels, i32 format, path, NUL,
        and in Medieval II three spare bytes with anything in them
    .dat: the header, then each sample's bytes at its offset.

The format number is the Miles sound system's file type: 1 PCM wav, 2 ADPCM
wav, 13 MP3 and so on (FORMATS below). The engine loads a pack only if both
files carry the tag and the right version and agree on the record count.

The events pack starts with a 20-byte header: char[9] "EVT.PACK" padded to 12,
u32 version, u32 records. M2EX reads versions 73 (the original layout) and 76,
REX 48 (the original) and 54; anything else makes it fall back to descr_sounds.txt.

The three spare bytes were counted in the five packs of the game and one of a mod: 21,981 records, each with them, and the last ends where the file
does. No pack of Rome's was there to look at, so version 4 is written without them, as before, and read either way.

Written for this project from the engine's reader and writer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch
from pathlib import Path
import struct
from typing import Dict, Iterable, List, Optional, Tuple

TAG = b"SND.PACK"
VERSION = {"m2ex": 5, "rex": 4}
HEADER = struct.Struct("<8sIIII")
RECORD = struct.Struct("<IIIiii")
SPARE = {5: 3, 4: 0}               # bytes behind each path's NUL, by version
EVT_TAG = b"EVT.PACK"
EVT_VERSIONS = {"m2ex": (73, 76), "rex": (48, 54)}

FORMATS = {0: "unknown", 1: "PCM wav", 2: "ADPCM wav", 3: "other wav", 4: "VOC", 5: "MIDI", 6: "XMIDI",
           7: "XMIDI DLS", 8: "XMIDI MLS", 9: "DLS", 10: "MLS", 11: "MPEG layer 1", 12: "MPEG layer 2",
           13: "MP3", 14: "other ASI wav", 15: "Xbox ADPCM wav", 16: "Ogg Vorbis", 17: "V12 voice",
           18: "V24 voice", 19: "V29 voice"}

# where each pack's samples live, in the engine's order (inner folders first)
GAME_PACKS = (("Music", "data/sounds/Music"), ("SFX", "data/sounds/SFX"),
              ("Voice1", "data/sounds/Voice/Human/Localized/Battle_Map"),
              ("Voice2", "data/sounds/Voice/Human/Localized/Advice"), ("Voice3", "data/sounds/Voice"))
MOD_PACKS = (("Music", "data/sounds/Music"), ("SFX", "data/sounds/SFX"), ("Voice", "data/sounds/Voice"))


class SoundPackError(Exception):
    pass


@dataclass
class Sample:
    path: str
    offset: int
    size: int
    rate: int
    bits: int
    channels: int
    fmt: int

    def as_dict(self) -> dict:
        return {"path": self.path, "bytes": self.size, "rate": self.rate, "bits": self.bits,
                "channels": self.channels, "format": FORMATS.get(self.fmt, str(self.fmt))}


@dataclass
class SoundPack:
    idx: Path
    version: int = 0
    records: int = 0
    required: int = 0
    required_size: int = 0
    samples: List[Sample] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    old_build: bool = False            # built by TWIT 1.3.4 or earlier, or by TWEX up to 2.0.1, without the spare bytes; its sounds can still be taken out

    @property
    def dat(self) -> Path:
        return self.idx.with_suffix(".dat")

    def game(self) -> Optional[str]:
        return {5: "m2ex", 4: "rex"}.get(self.version)

    def loads(self, game: Optional[str] = None) -> bool:
        """Whether the engine would load it (for that game's version, or either)."""
        ok_v = self.version == VERSION[game] if game else self.version in VERSION.values()
        return ok_v and not any(p.startswith("refused") for p in self.problems)


def _cstr(b: bytes, at: int) -> Tuple[str, int]:
    end = b.find(b"\0", at)
    if end < 0:
        raise SoundPackError("a path runs past the end of the .idx")
    return b[at:end].decode("latin-1"), end + 1


def _fits(raw: bytes, n: int, spare: int) -> bool:
    """Do n records with so many spare bytes end exactly where the file does?"""
    at = HEADER.size
    for _ in range(n):
        end = raw.find(b"\0", at + RECORD.size)
        if end < 0:
            return False
        at = end + 1 + spare
    return at == len(raw)


def read(idx_path, limit: Optional[int] = None) -> SoundPack:
    """Read a sample pack's .idx (and the .dat's header)."""
    idx = Path(idx_path)
    if idx.suffix.lower() != ".idx":
        idx = idx.with_suffix(".idx")
    raw = idx.read_bytes()
    if len(raw) < HEADER.size:
        raise SoundPackError(f"{idx.name} is too short to be a sound pack")
    tag, ver, n, nreq, sreq = HEADER.unpack_from(raw, 0)
    p = SoundPack(idx, ver, n, nreq, sreq)
    if tag != TAG:
        if raw[:8] in (b"ANIM.PAC", b"SKEL.PAC", b"EVT.PACK"):
            raise SoundPackError(f"{idx.name} is an {raw[:9].rstrip(bytes(1)).decode()} file, not a sample pack")
        p.problems.append(f"refused: the tag is {tag!r}, not SND.PACK")
        return p
    if ver not in VERSION.values():
        p.problems.append(f"refused: version {ver}; Medieval II reads 5, Rome 4")
    dat = p.dat
    if not dat.is_file():
        p.problems.append(f"refused: {dat.name} is missing")
    else:
        with dat.open("rb") as f:
            dh = f.read(HEADER.size)
        if len(dh) < HEADER.size:
            p.problems.append(f"refused: {dat.name} is too short")
        else:
            dtag, dver, dn, _a, _b = HEADER.unpack_from(dh, 0)
            if dtag != TAG or dver != ver or dn != n:
                p.problems.append(f"refused: {dat.name}'s header doesn't match the .idx (tag, version or count)")
        dsize = dat.stat().st_size
    spare = SPARE[ver] if ver in SPARE else 0
    if not _fits(raw, n, spare):
        other = next((x for x in (0, 3) if x != spare and _fits(raw, n, x)), None)
        if other is not None:
            if ver == VERSION["m2ex"]:
                p.problems.append(f"refused: {idx.name} lacks the three bytes that the game's own packs have behind each name, so every name after the "
                                  "first is misread. TWIT up to 1.3.4 and TWEX up to 2.0.1 wrote packs like that. Build the pack again; if the loose sounds are gone, unpack it first")
                p.old_build = True
            spare = other
    at = HEADER.size
    for i in range(n):
        if at + RECORD.size > len(raw):
            p.problems.append(f"the .idx ends after {i} of {n} records")
            break
        off, size, rate, bits, ch, fmt = RECORD.unpack_from(raw, at)
        path, at = _cstr(raw, at + RECORD.size)
        at += spare
        s = Sample(path, off, size, rate, bits, ch, fmt)
        if dat.is_file() and off + size > dsize:
            p.problems.append(f"{path}: its bytes run past the end of {dat.name}")
        if limit is None or len(p.samples) < limit:
            p.samples.append(s)
    return p


def summary(p: SoundPack, match: str = "", limit: int = 200) -> dict:
    pats = [m.strip().lower() for m in match.split(",") if m.strip()]
    hits = [s for s in p.samples if not pats or any(fnmatch.fnmatch(s.path.lower(), x) or x in s.path.lower()
                                                     for x in pats)]
    formats: Dict[str, int] = {}
    for s in p.samples:
        k = FORMATS.get(s.fmt, str(s.fmt))
        formats[k] = formats.get(k, 0) + 1
    return {"file": str(p.idx), "version": p.version, "game": p.game(), "records": p.records,
            "required_records": p.required, "required_bytes": p.required_size,
            "bytes": sum(s.size for s in p.samples), "formats": formats, "problems": p.problems,
            "matching": len(hits), "samples": [s.as_dict() for s in hits[:limit]],
            "more": max(0, len(hits) - limit)}


def sample_bytes(p: SoundPack, s: Sample) -> bytes:
    with p.dat.open("rb") as f:
        f.seek(s.offset)
        return f.read(s.size)


# -- reading a sample file's own header, to fill a record ---------------------------------
def describe(data: bytes, name: str = "") -> Tuple[int, int, int, int]:
    """(rate, bits, channels, format) of a wav or mp3, as the engine stores them in a record."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        at = 12
        while at + 8 <= len(data):
            cid, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
            if cid == b"fmt " and at + 24 <= len(data):
                tag, ch, rate = struct.unpack_from("<HHI", data, at + 8)
                bits = struct.unpack_from("<H", data, at + 22)[0]
                fmt = {1: 1, 2: 2, 0x11: 2, 0x55: 14}.get(tag, 3)
                return rate, bits, ch, fmt
            at += 8 + size + (size & 1)
        return 0, 0, 0, 3
    if data[:3] == b"ID3" or (len(data) > 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0) \
            or name.lower().endswith(".mp3"):
        return _mp3(data)
    if data[:4] == b"OggS":
        return 0, 0, 0, 16
    return 0, 0, 0, 0


_MP3_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3(data: bytes) -> Tuple[int, int, int, int]:
    at = 0
    if data[:3] == b"ID3" and len(data) >= 10:
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        at = 10 + size
    while at + 4 <= len(data):
        if data[at] == 0xFF and (data[at + 1] & 0xE0) == 0xE0:
            ver = (data[at + 1] >> 3) & 3
            layer = (data[at + 1] >> 1) & 3
            ri = (data[at + 2] >> 2) & 3
            mode = (data[at + 3] >> 6) & 3
            if ver in _MP3_RATES and ri < 3 and layer:
                fmt = {3: 11, 2: 12, 1: 13}[layer]
                return _MP3_RATES[ver][ri], 16, 1 if mode == 3 else 2, fmt
        at += 1
    return 0, 16, 2, 13


def build(files: Iterable[Tuple[str, bytes]], game: str = "m2ex", required: Iterable[str] = ()) -> Tuple[bytes, bytes]:
    """A sample pack from (path as the game names it, bytes). Samples named in required come first and are
    counted as required. Paths are kept as given, with forward slashes."""
    need = {r.lower() for r in required}
    items = [(p.replace("\\", "/"), d) for p, d in files]
    items.sort(key=lambda x: (x[0].lower() not in need, x[0].lower()))
    nreq = sum(1 for p, _ in items if p.lower() in need)
    sreq = sum(len(d) for p, d in items if p.lower() in need)
    hdr = HEADER.pack(TAG, VERSION[game], len(items), nreq, sreq)
    idx, dat = bytearray(hdr), bytearray(hdr)
    for path, data in items:
        rate, bits, ch, fmt = describe(data, path)
        if fmt == 13 and game == "m2ex":
            rate = bits = ch = 0           # as in all 10,097 MP3 entries of the game's packs and DLVA's
        idx += RECORD.pack(len(dat), len(data), rate, bits, ch, fmt) + path.encode("latin-1") + b"\0" + bytes(SPARE[VERSION[game]])
        dat += data
    return bytes(idx), bytes(dat)


# -- the events pack ------------------------------------------------------------------------
def events_header(path, game: str = "m2ex") -> dict:
    """What the engine makes of data/sounds/events.idx/.dat: tag, version, records, and whether it is read."""
    p = Path(path)
    idx, dat = p.with_suffix(".idx"), p.with_suffix(".dat")
    out = {"idx": str(idx), "dat": str(dat), "exists": dat.is_file(), "empty": dat.is_file() and dat.stat().st_size == 0}
    if not out["exists"] or out["empty"]:
        return out
    if not idx.is_file():
        out.update(read=False, why="events.dat is there but events.idx is missing, so the pack can't load")
        return out
    head = idx.read_bytes()[:20]
    if len(head) < 20:
        out.update(read=False, why="events.idx is too short")
        return out
    tag = head[:9].split(b"\0")[0]
    ver, n = struct.unpack_from("<II", head, 12)
    out.update(tag=tag.decode("latin-1"), version=ver, records=n)
    if tag != EVT_TAG:
        out.update(read=False, why=f"the tag is {tag!r}, not EVT.PACK")
    elif ver not in EVT_VERSIONS[game]:
        a, b = EVT_VERSIONS[game]
        out.update(read=False, why=f"version {ver}: {'REX' if game == 'rex' else 'M2EX'} reads only {a} (the "
                                   f"original layout) and {b}, so the game falls back to descr_sounds.txt")
    else:
        out.update(read=True, why="")
    return out
