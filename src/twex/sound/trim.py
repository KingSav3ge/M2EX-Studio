"""Cutting a sound to a part of itself, without decoding what doesn't need it.

- wav, plain PCM: cut to the sample; fades are possible.
- wav, IMA or Microsoft ADPCM: cut to the nearest whole block, a few hundredths of a second.
- mp3: cut to whole frames (about 0.03 s) and never encoded again, so nothing is lost. The first frame or two after a cut can
  lean on data from before it and stay silent.

Written for TWEX.
"""
from __future__ import annotations

import array
from pathlib import Path
import struct
import sys
from typing import Dict, List, Optional, Tuple

from .. import save


class SoundError(ValueError):
    pass


# ---------------------------------------------------------------------------
# wav

def _chunks(b: bytes) -> List[Tuple[bytes, bytes]]:
    out, at = [], 12
    while at + 8 <= len(b):
        n = struct.unpack_from("<I", b, at + 4)[0]
        out.append((b[at:at + 4], b[at + 8:at + 8 + n]))
        at += 8 + n + (n & 1)
    return out


def _wav(b: bytes) -> dict:
    chunks = _chunks(b)
    f, d = next((c for k, c in chunks if k == b"fmt "), b""), next((c for k, c in chunks if k == b"data"), None)
    if len(f) < 16 or d is None:
        raise SoundError("the .wav has no format or no sound in it")
    tag, ch, rate, _bps, align, bits = struct.unpack_from("<HHIIHH", f)
    if tag == 0xFFFE and len(f) >= 26:
        tag = struct.unpack_from("<H", f, 24)[0]
    if not (ch and rate and align):
        raise SoundError("the .wav's format makes no sense")
    each = 1
    if tag in (2, 0x11):
        each = struct.unpack_from("<H", f, 18)[0] if len(f) >= 20 else 0
        if not each:
            each = (align - 4 * ch) * 2 // ch + 1 if tag == 0x11 else (align - 7 * ch) * 2 // ch + 2
    elif tag not in (1, 3):
        raise SoundError(f"the .wav's sound is packed in a way TWEX can't cut (kind {tag:#x})")
    whole = len(d) // align * each
    fact = next((c for k, c in chunks if k == b"fact"), b"")
    if each > 1 and len(fact) >= 4:
        whole = min(whole, struct.unpack_from("<I", fact)[0]) or whole
    return {"chunks": chunks, "data": d, "tag": tag, "channels": ch, "rate": rate, "align": align, "bits": bits, "each": each,
            "samples": whole, "kind": {1: "PCM wav", 2: "Microsoft ADPCM wav", 3: "float wav", 0x11: "IMA ADPCM wav"}[tag]}


def _cut_wav(b: bytes, start: float, end: float, fade_in: float, fade_out: float) -> bytes:
    w = _wav(b)
    each, align = w["each"], w["align"]
    a, z = round(start * w["rate"] / each), round(end * w["rate"] / each)
    d = w["data"][a * align:max(z, a + 1) * align]
    if not d:
        raise SoundError("nothing is left between start and end")
    if fade_in or fade_out:
        if (w["tag"], w["bits"]) not in ((1, 8), (1, 16)):
            raise SoundError("fades need a plain PCM .wav with 8 or 16 bits")
        d = _fade(d, w, fade_in, fade_out)
    left = len(d) // align * each
    if each > 1:
        left = min(left, max(w["samples"] - a * each, 0)) or left
    out = bytearray()
    for k, c in w["chunks"]:
        if k == b"data":
            c = d
        elif k == b"fact":
            c = struct.pack("<I", left) + c[4:]
        elif k in (b"cue ", b"smpl", b"plst"):                      # they point into the sound as it was
            continue
        out += k + struct.pack("<I", len(c)) + c + b"\0" * (len(c) & 1)
    return b"RIFF" + struct.pack("<I", 4 + len(out)) + b"WAVE" + bytes(out)


def _fade(d: bytes, w: dict, first: float, last: float) -> bytes:
    a = array.array("B" if w["bits"] == 8 else "h", d)
    if w["bits"] == 16 and sys.byteorder == "big":
        a.byteswap()
    ch, mid = w["channels"], 128 if w["bits"] == 8 else 0
    n = len(a) // ch
    for count, at in ((min(int(first * w["rate"]), n), lambda i: i), (min(int(last * w["rate"]), n), lambda i: n - 1 - i)):
        for i in range(count):
            for c in range(ch):
                k = at(i) * ch + c
                a[k] = mid + int((a[k] - mid) * i / count)
    if w["bits"] == 16 and sys.byteorder == "big":
        a.byteswap()
    return a.tobytes()


# ---------------------------------------------------------------------------
# mp3

_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
_BITS1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_BITS2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)


def _frame(b: bytes, at: int) -> Optional[Tuple[int, int, int]]:
    """(length, samples, rate) of the layer 3 frame that starts there"""
    if at + 4 > len(b) or b[at] != 0xFF or b[at + 1] & 0xE0 != 0xE0:
        return None
    ver, layer, br, ri = (b[at + 1] >> 3) & 3, (b[at + 1] >> 1) & 3, b[at + 2] >> 4, (b[at + 2] >> 2) & 3
    if ver == 1 or layer != 1 or br in (0, 15) or ri == 3:
        return None
    rate = _RATES[ver][ri]
    per = 1152 if ver == 3 else 576
    return per // 8 * (_BITS1 if ver == 3 else _BITS2)[br] * 1000 // rate + ((b[at + 2] >> 1) & 1), per, rate


def _mp3(b: bytes) -> dict:
    at = 10 + ((b[6] << 21) | (b[7] << 14) | (b[8] << 7) | b[9]) if b[:3] == b"ID3" and len(b) > 10 else 0
    frames: List[Tuple[int, int]] = []
    per = rate = 0
    while at + 4 <= len(b):
        f = _frame(b, at)
        if f is None or (not frames and at + f[0] < len(b) - 4 and _frame(b, at + f[0]) is None):
            if frames and b[at:at + 3] == b"TAG":
                break
            at += 1
            continue
        frames.append((at, f[0]))
        per, rate = f[1], f[2]
        at += f[0]
    if not frames:
        raise SoundError("there is no mp3 sound in it")
    first = b[frames[0][0]:sum(frames[0])]
    if b"Xing" in first[:60] or b"Info" in first[:60] or b"VBRI" in first[:60]:       # says how long the old one was
        frames = frames[1:] or frames
    return {"frames": frames, "per": per, "rate": rate, "samples": len(frames) * per, "kind": "MP3"}


def _cut_mp3(b: bytes, start: float, end: float) -> bytes:
    m = _mp3(b)
    a, z = round(start * m["rate"] / m["per"]), round(end * m["rate"] / m["per"])
    take = m["frames"][a:max(z, a + 1)]
    if not take:
        raise SoundError("nothing is left between start and end")
    return b"".join(b[p:p + n] for p, n in take)


# ---------------------------------------------------------------------------

def _read(b: bytes, name: str) -> dict:
    if b[:4] == b"RIFF" and b[8:12] == b"WAVE":
        return _wav(b)
    if b[:4] == b"OggS":
        raise SoundError("TWEX can't cut Ogg sounds")
    if b[:3] == b"ID3" or b[:1] == b"\xff" or name.lower().endswith(".mp3"):
        return _mp3(b)
    raise SoundError("it isn't a .wav or .mp3")


def length(b: bytes, name: str = "") -> float:
    w = _read(b, name)
    return w["samples"] / w["rate"]


def sound_trim(path, start: float = 0, end: Optional[float] = None, out=None, fade_in: float = 0, fade_out: float = 0, root=None,
               do_save: bool = False) -> dict:
    """Cuts a .wav or .mp3 to what lies between start and end (seconds; an end below 0 counts from the end). In its own place,
    with a backup, or to out. Without start, end and fades it only says how long the sound is. Dry run until do_save."""
    from ..texture.api import _root
    p = Path(path)
    b = p.read_bytes()
    w = _read(b, p.name)
    long = w["samples"] / w["rate"]
    a = {"file": str(p), "kind": w["kind"], "rate": w["rate"], "seconds": round(long, 3)}
    if not start and end is None and not fade_in and not fade_out:
        return a
    z = long if end is None else long + end if end < 0 else min(end, long)
    if start < 0 or fade_in < 0 or fade_out < 0 or z <= start:
        raise SoundError(f"start has to be before end, and both within the sound's {long:.2f} seconds")
    if w["kind"] == "MP3":
        if fade_in or fade_out:
            raise SoundError("fades need a plain PCM .wav; an mp3 would have to be encoded again")
        new = _cut_mp3(b, start, z)
    else:
        new = _cut_wav(b, start, z, fade_in, fade_out)
    to = Path(out) if out else p
    if to.suffix.lower() != p.suffix.lower():
        raise SoundError(f"the result is a {p.suffix} too, so give out that ending")
    base = _root(to, root)
    if not to.resolve().is_relative_to(base):
        raise SoundError(f"{to} is outside {base}")
    rel = to.resolve().relative_to(base).as_posix()
    files: Dict[str, bytes] = {rel: new}
    now = length(new, p.name)
    plan = save.plan_files(base, files, f"{to.name} cut to {now:.2f} s", {rel: f"{long:.2f} s before, {now:.2f} s now"})
    plan.notes.append("If the game plays this sound from a pack (.idx and .dat), build the pack again.")
    from ..actions import commit
    return commit(plan, do_save, {**a, "seconds_now": round(now, 3), "bytes_now": len(new)})
