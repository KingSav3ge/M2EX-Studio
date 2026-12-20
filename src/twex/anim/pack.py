"""The packed animation databases: data/animations/pack.idx + pack.dat (the
clips) and skeletons.idx + skeletons.dat (the skeleton types).

Laid out as the engine's pack reader expects (src/game/pack_file.h and
display/anim_db.cpp in the REX/M2EX source, read for facts; no code copied):

* Both files of a pair open with the same 20-byte header: a 9-letter tag
  (``ANIM.PACK`` or ``SKEL.PACK``) in a 12-byte field, a u32 version, a u32
  record count. A pair whose versions, counts or tags differ is not loaded.
* The .idx holds one record after another: u32 length of its own data, u32
  offset of the record in the .dat, u32 length there, then its data.
* A clip's .idx data: f32 scale, u16 frames, u16 bones, u8 bones that move,
  its path (NUL-terminated). Its .dat record: the same three counts, the
  rotations (frames x bones quaternions, frame after frame), the
  translations of the bones that move, the root's move per frame, the
  distance left per frame, the root's place per frame, length in seconds,
  length in metres, the root's total move, three speeds, and a bit per bone
  that moves (M2EX writes 3 words, 96 bones; packs with 2 still load).
  Medieval II packs are version 9; Rome's 4 (moves and distances every second
  frame).
* A skeleton's .idx data is its id. Its .dat record (Medieval II, version
  ``(24 << 16) | the Version line of descr_skeleton.txt``): scale, bone
  count, IK blend, per bone its type, base pose, parent, two flags, IK
  controller, its inverse bind matrix and its name; then one entry per
  animation slot in the engine's slot order (empty, or the clip's path,
  turn, impact point, impact frame, turn limits, launch direction, events,
  defence style and probability); then speeds, strike and defence tables
  and the strike settings. Rome's skeleton packs are version 3 (REX also
  reads 4); TWEX lists their ids only.

How M2EX uses them (anim_db.cpp, load_anims): packs are layered, the mod's
first, then the mods it is built on, then the game's. A clip or skeleton a
higher layer has hides the same one lower down, so a mod's pack.dat need only
hold the clips it adds or changes. The packs are used when at least one
skeleton layer loads; then descr_skeleton.txt is not read at all, and a
loose .cas with the path of a packed clip is not read either. A skeletons
pack whose version doesn't match the Version line of the descr_skeleton.txt
the game finds is skipped; with no skeleton layer the game reads
descr_skeleton.txt as text, and every .cas it names must then be found
loose or in the game's archives. descr_skeleton_ex.txt (M2EX and REX) is read
as text on top of either route.

TWEX reads both kinds of pack, turns packed clips back into .cas files,
writes the skeletons pack out as descr_skeleton.txt lines, and writes clip
packs. Skeleton packs are written by skelpack.py (1.1), which works their
strike and defence tables out as the engine does; that writer is untested
against a pack the engine wrote.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import struct
from typing import Dict, List, Optional, Sequence, Tuple

from . import cas as cas_mod

HEADER = struct.Struct("<12sII")
ANIM_TAG, SKEL_TAG = b"ANIM.PACK", b"SKEL.PACK"
ANIM_VERSION = {"m2ex": 9, "rex": 4}
SKEL_PACK_BASE = 24
TRANS_CHUNKS = 3
FPS = 20.0
AI_FPS = 10.0
EVENT_TYPES = {1: "SOUND", 2: "SOUND_BANK", 3: "SHOCKWAVE", 4: "SOUND_VOICE", 5: "SOUND_AMBIENT", 6: "DETACH",
               7: "ATTACH"}
DEFENCE = {0: "", 1: "-evade", 2: "-parry"}       # DS_BLOCK, DS_EVADE, DS_PARRY
TAB = math.pi / 0x8000                            # radians per angle step


class PackError(ValueError):
    pass


def skel_version(descr_version: int) -> int:
    return (SKEL_PACK_BASE << 16) | (descr_version & 0xFFFF)


@dataclass
class Record:
    index: int
    idx: bytes
    offset: int
    size: int


def _pair(base) -> Tuple[Path, Path]:
    b = Path(base)
    if b.suffix.lower() in (".idx", ".dat"):
        b = b.with_suffix("")
    return b.with_suffix(".idx"), b.with_suffix(".dat")


def read_header(path) -> dict:
    data = Path(path).read_bytes()[:HEADER.size]
    if len(data) < HEADER.size:
        raise PackError(f"{path}: shorter than a pack header")
    tag, version, n = HEADER.unpack(data)
    return {"tag": tag.split(b"\0", 1)[0][:9].decode("latin-1", "replace"), "version": version, "records": n}


def records(base) -> Tuple[dict, List[Record], bytes]:
    idx_p, dat_p = _pair(base)
    if not idx_p.is_file() or not dat_p.is_file():
        raise PackError(f"{idx_p.name} and {dat_p.name} are both needed (in {idx_p.parent})")
    idx, dat = idx_p.read_bytes(), dat_p.read_bytes()
    if len(idx) < HEADER.size or len(dat) < HEADER.size:
        raise PackError("shorter than a pack header")
    t1, v1, n1 = HEADER.unpack_from(idx)
    t2, v2, n2 = HEADER.unpack_from(dat)
    head = {"tag": t1[:9].decode("latin-1", "replace"), "version": v1, "records": n1, "problems": []}
    if (v1, n1, t1[:9]) != (v2, n2, t2[:9]):
        head["problems"].append(f"The .idx says {t1[:9]!r} version {v1} with {n1} records and the .dat {t2[:9]!r} "
                                f"version {v2} with {n2}: the engine treats the pair as broken and skips it.")
    out = []
    p = HEADER.size
    for i in range(n1):
        if p + 12 > len(idx):
            head["problems"].append(f"The .idx ends after {i} of {n1} records.")
            break
        ln, off, size = struct.unpack_from("<III", idx, p)
        if p + 12 + ln > len(idx) or off + size > len(dat):
            head["problems"].append(f"Record {i} points past the end of its file.")
            break
        out.append(Record(i, idx[p + 12:p + 12 + ln], off, size))
        p += 12 + ln
    return head, out, dat


# ---------------------------------------------------------------------------
# clips

@dataclass
class Clip:
    path: str
    scale: float
    frames: int
    bones: int
    moving: int
    rkeys: List[cas_mod.Quat] = field(default_factory=list)      # frame-major
    tkeys: List[cas_mod.Vec] = field(default_factory=list)       # frame-major, moving bones only
    move_deltas: List[tuple] = field(default_factory=list)
    to_end: List[float] = field(default_factory=list)
    root_offsets: List[cas_mod.Vec] = field(default_factory=list)
    length_time: float = 0.0
    length_dist: float = 0.0
    delta_pos: cas_mod.Vec = (0.0, 0.0, 0.0)
    speed: float = 0.0
    ai_speed: float = 0.0
    frame_speed: float = 0.0
    trans_bits: List[int] = field(default_factory=lambda: [0] * TRANS_CHUNKS)

    def moving_bones(self) -> List[int]:
        return [b for b in range(self.bones) if self.trans_bits[b >> 5] & (1 << (b & 31))]


def _clip_idx(data: bytes) -> Tuple[float, int, int, int, str]:
    scale, frames, bones, moving = struct.unpack_from("<fHHB", data)
    path = data[9:].split(b"\0", 1)[0].decode("latin-1")
    return scale, frames, bones, moving, path


def read_clip(rec: Record, dat: bytes, game: str = "m2ex", keys: bool = True) -> Clip:
    scale, frames, bones, moving, path = _clip_idx(rec.idx)
    c = Clip(path, scale, frames, bones, moving)
    if not keys:
        return c
    d = dat[rec.offset:rec.offset + rec.size]
    p = 5
    n_r, n_t = frames * bones, frames * max(moving, 1)
    c.rkeys = [struct.unpack_from("<4f", d, p + 16 * k) for k in range(n_r)]
    p += 16 * n_r
    c.tkeys = [struct.unpack_from("<3f", d, p + 12 * k) for k in range(n_t)]
    p += 12 * n_t
    half = frames if game != "rex" else frames >> 1
    vec = 8 if game != "rex" else 12
    c.move_deltas = [struct.unpack_from("<2f" if vec == 8 else "<3f", d, p + vec * k) for k in range(half)]
    p += vec * half
    c.to_end = list(struct.unpack_from(f"<{half}f", d, p))
    p += 4 * half
    c.root_offsets = [struct.unpack_from("<3f", d, p + 12 * k) for k in range(frames)]
    p += 12 * frames
    c.length_time, c.length_dist = struct.unpack_from("<ff", d, p)
    p += 8
    c.delta_pos = struct.unpack_from("<3f", d, p)
    p += 12
    c.speed, c.ai_speed, c.frame_speed = struct.unpack_from("<3f", d, p)
    p += 12
    chunks = min(max((len(d) - p) // 4, 0), TRANS_CHUNKS)
    c.trans_bits = list(struct.unpack_from(f"<{chunks}I", d, p)) + [0] * (TRANS_CHUNKS - chunks)
    return c


def list_clips(base, game: str = "m2ex", match: str = "") -> dict:
    head, recs, _dat = records(base)
    want = ANIM_VERSION.get(game, 9)
    if head["tag"] != "ANIM.PACK":
        head["problems"].append(f"Tagged {head['tag']}, not ANIM.PACK: not a clip pack.")
    elif head["version"] != want:
        head["problems"].append(f"Version {head['version']}; {'M2EX' if game != 'rex' else 'REX'} reads version "
                                f"{want} clip packs and skips this one.")
    out = []
    for r in recs:
        scale, frames, bones, moving, path = _clip_idx(r.idx)
        if match and match.lower() not in path.lower():
            continue
        out.append({"path": path, "scale": round(scale, 4), "frames": frames, "bones": bones, "moving_bones": moving,
                    "seconds": round((frames - 1) / FPS, 3), "bytes": r.size})
    return {**head, "clips": out}


def clip_data(c: cas_mod.CasAnim, scale: float, generate_deltas: bool = True, y_compensate: bool = False,
              path: str = "") -> Clip:
    """What the engine makes of a .cas when it reads it for a skeleton at a scale (anim_db.cpp load_anim_file,
    in TWEX's own words): the scene root dropped, an even key count made odd (M2EX's way), translations
    made absolute and scaled, the root's ground travel taken out into per-frame moves."""
    nodes = c.nodes
    bones = len(nodes) - 1
    if bones < 1:
        raise PackError(f"{path or c.source}: no bones")
    keys = c.num_keys
    frames = keys
    if keys >= 2 and keys % 2 == 0:
        frames = keys - 1 if cas_mod.is_loop(c) else keys + 1
    last = max(keys - 1, 0)
    moving = [b for b in range(bones) if nodes[b + 1].tkeys or b == 0]
    out = Clip(path or c.source, scale, frames, bones, len(moving))
    for b in moving:
        out.trans_bits[b >> 5] |= 1 << (b & 31)
    root = nodes[1]
    delta_h = 0.0
    if generate_deltas and y_compensate and root.tkeys:
        hf = last if last < frames else frames - 1
        delta_h = (root.tkeys[hf][1] - root.tkeys[0][1]) * scale
    for x in range(frames):
        f = min(x, last)
        interp = delta_h * x / (frames - 1) if frames > 1 else 0.0
        if root.tkeys:
            t = root.tkeys[min(f, len(root.tkeys) - 1)]
            out.root_offsets.append(tuple((t[i] + root.base_pose[i]) * scale for i in range(3)))
        else:
            out.root_offsets.append(tuple(root.base_pose))
        for b in range(bones):
            n = nodes[b + 1]
            out.rkeys.append(n.rkeys[min(f, len(n.rkeys) - 1)] if n.rkeys else (0.0, 0.0, 0.0, 1.0))
            if b in moving:
                if b == 0:
                    if not n.tkeys:
                        v = (0.0, n.base_pose[1], 0.0) if generate_deltas else tuple(n.base_pose)
                    else:
                        t = n.tkeys[min(f, len(n.tkeys) - 1)]
                        v = (0.0, t[1] + n.base_pose[1] - interp, 0.0) if generate_deltas else \
                            tuple(t[i] + n.base_pose[i] for i in range(3))
                else:
                    t = n.tkeys[min(f, len(n.tkeys) - 1)]
                    v = tuple(t[i] + n.base_pose[i] for i in range(3))
                out.tkeys.append(tuple(x_ * scale for x_ in v))
    ro = out.root_offsets
    out.delta_pos = tuple(ro[-1][i] - ro[0][i] for i in range(3))
    xz = math.hypot(out.delta_pos[0], out.delta_pos[2])
    out.length_dist = xz if xz * xz > 1e-6 else 0.0
    for d in range(frames - 1):
        out.move_deltas.append((ro[d + 1][0] - ro[d][0], ro[d + 1][2] - ro[d][2]) if generate_deltas else (0.0, 0.0))
    out.move_deltas.append((0.0, 0.0))
    for k in range(frames):
        tr = math.hypot(ro[k][0], ro[k][2])
        tr = tr if tr * tr > 1e-6 else 0.0
        out.to_end.append(min(max(out.length_dist - tr, 0.0), out.length_dist))
    out.length_time = (frames - 1) / FPS
    out.speed = out.length_dist / out.length_time if out.length_time > 0 else 0.0
    out.ai_speed = out.speed / AI_FPS
    out.frame_speed = out.length_dist / frames if frames else 0.0
    return out


def _clip_bytes(c: Clip) -> Tuple[bytes, bytes]:
    path = c.path.encode("latin-1", "replace") + b"\0"
    idx = struct.pack("<fHHB", c.scale, c.frames, c.bones, c.moving) + path
    out = bytearray(struct.pack("<HHB", c.frames, c.bones, c.moving))
    out += b"".join(struct.pack("<4f", *q) for q in c.rkeys)
    tk = c.tkeys if c.tkeys else [(0.0, 0.0, 0.0)] * c.frames
    out += b"".join(struct.pack("<3f", *t) for t in tk)
    out += b"".join(struct.pack("<2f", *m) for m in c.move_deltas)
    out += struct.pack(f"<{len(c.to_end)}f", *c.to_end)
    out += b"".join(struct.pack("<3f", *r) for r in c.root_offsets)
    out += struct.pack("<ff", c.length_time, c.length_dist)
    out += struct.pack("<3f", *c.delta_pos)
    out += struct.pack("<3f", c.speed, c.ai_speed, c.frame_speed)
    out += struct.pack(f"<{TRANS_CHUNKS}I", *c.trans_bits[:TRANS_CHUNKS])
    return idx, bytes(out)


def write_pack(clips: Sequence[Clip], game: str = "m2ex") -> Tuple[bytes, bytes]:
    """pack.idx and pack.dat for these clips (Medieval II layout, version 9)."""
    if game == "rex":
        raise PackError("TWEX writes Medieval II clip packs only (Rome's keep moves every second frame)")
    ordered = sorted(clips, key=lambda c: (c.path.encode("latin-1", "replace"), c.scale))
    head = HEADER.pack(ANIM_TAG, ANIM_VERSION["m2ex"], len(ordered))
    idx, dat = bytearray(head), bytearray(head)
    for c in ordered:
        ib, db = _clip_bytes(c)
        idx += struct.pack("<III", len(ib), len(dat), len(db)) + ib
        dat += db
    return bytes(idx), bytes(dat)


# ---------------------------------------------------------------------------
# skeletons

@dataclass
class Bone:
    name: str
    parent: int
    base_pose: cas_mod.Vec
    kind: int = 0
    moves: bool = False
    ik: bool = False


@dataclass
class SlotEntry:
    slot: int
    word: str
    path: str
    delta_rot: int = 0
    impact: cas_mod.Vec = (0.0, 0.0, 0.0)
    impact_frame: int = 0
    min_turn: int = 0
    max_turn: int = 0
    launch: cas_mod.Vec = (0.0, 0.0, 1.0)
    events: List[dict] = field(default_factory=list)
    defence: int = 0
    probability: int = 50


@dataclass
class PackedSkeleton:
    name: str
    scale: float = 1.0
    bones: List[Bone] = field(default_factory=list)
    slots: List[SlotEntry] = field(default_factory=list)
    read_error: str = ""


class _B:
    def __init__(self, d: bytes):
        self.d, self.p = d, 0

    def u(self, fmt: str):
        v = struct.unpack_from("<" + fmt, self.d, self.p)
        self.p += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def s(self) -> str:
        e = self.d.index(b"\0", self.p)
        v = self.d[self.p:e].decode("latin-1")
        self.p = e + 1
        return v


def read_skeleton(name: str, data: bytes, slot_words: Sequence[str]) -> PackedSkeleton:
    sk = PackedSkeleton(name)
    b = _B(data)
    try:
        sk.scale = b.u("f")
        n = b.u("H")
        b.u("f")                                   # IK blend
        for _ in range(n):
            kind, x, y, z, parent, moves, ik = b.u("i3fi??")
            b.p += 2                               # padding
            b.u("i")                               # IK controller
            b.p += 48                              # inverse bind matrix
            sk.bones.append(Bone(b.s(), parent, (x, y, z), kind, moves, ik))
        for slot in range(len(slot_words)):
            path = b.s()
            if not path:
                continue
            e = SlotEntry(slot, slot_words[slot], path)
            e.delta_rot = b.u("h")
            e.impact = b.u("3f")
            b.u("h")                               # impact angle (worked out from the point)
            b.u("f")                               # impact length
            e.impact_frame = b.u("H")
            b.u("f")                               # distance to impact
            e.min_turn, e.max_turn = b.u("h"), b.u("h")
            e.launch = b.u("3f")
            for _ in range(b.u("I")):
                typ, f0, f1 = b.u("IHH")
                ev = {"type": EVENT_TYPES.get(typ, str(typ)), "frame": f0, "end": f1, "id": b.s()}
                ev["random"], ev["looped"] = b.u("?"), b.u("?")
                e.events.append(ev)
            e.defence = b.u("I")
            e.probability = b.u("H")
            sk.slots.append(e)
    except (struct.error, ValueError, IndexError) as ex:
        sk.read_error = f"stopped at byte {b.p}: {ex}"
    return sk


def list_skeletons(base, game: str = "m2ex", descr_version: Optional[int] = None, full: bool = False,
                   match: str = "") -> dict:
    head, recs, dat = records(base)
    if head["tag"] != "SKEL.PACK":
        head["problems"].append(f"Tagged {head['tag']}, not SKEL.PACK.")
    v = head["version"]
    if game != "rex":
        head["descr_version"] = v & 0xFFFF
        head["format"] = v >> 16
        if v >> 16 != SKEL_PACK_BASE:
            head["problems"].append(f"Skeleton format {v >> 16}; M2EX reads {SKEL_PACK_BASE}.")
        if descr_version is not None and (v & 0xFFFF) != descr_version:
            head["problems"].append(
                f"Built for 'Version {v & 0xFFFF}' of descr_skeleton.txt; the descr_skeleton.txt here says "
                f"'Version {descr_version}', so the game skips this pack.")
    elif v not in (3, 4):
        head["problems"].append(f"Version {v}; REX reads 3 and 4.")
    from . import engine_scan
    words = [w for _s, w in engine_scan.slots("m2ex")]
    out = []
    for r in recs:
        name = r.idx.split(b"\0", 1)[0].decode("latin-1")
        if match and match.lower() not in name.lower():
            continue
        if game == "rex" or not full:
            out.append({"name": name, "bytes": r.size})
            continue
        sk = read_skeleton(name, dat[r.offset:r.offset + r.size], words)
        out.append({"name": name, "scale": round(sk.scale, 4), "bones": len(sk.bones),
                    "anims": len(sk.slots), "read_error": sk.read_error})
    return {**head, "skeletons": out}


def skeletons(base) -> Dict[str, PackedSkeleton]:
    from . import engine_scan
    words = [w for _s, w in engine_scan.slots("m2ex")]
    _head, recs, dat = records(base)
    out = {}
    for r in recs:
        name = r.idx.split(b"\0", 1)[0].decode("latin-1")
        out[name] = read_skeleton(name, dat[r.offset:r.offset + r.size], words)
    return out


def _fmt(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))


def skeleton_text(sk: Dict[str, PackedSkeleton], descr_version: int) -> Tuple[List[str], Dict[str, List[str]]]:
    """descr_skeleton.txt lines for packed skeletons, and the .evt files their events need. The strike
    settings, reference points and parents aren't kept in the pack in a form TWEX reads back, so each type
    lists all its clips itself."""
    lines = ["; written by TWEX from skeletons.dat", f"Version {descr_version}", ""]
    evts: Dict[str, List[str]] = {}
    for name in sorted(sk, key=str.lower):
        s = sk[name]
        lines.append(f"type\t\t{name}")
        if abs(s.scale - 1.0) > 1e-6:
            lines.append(f"scale\t\t{_fmt(s.scale)}")
        for e in s.slots:
            opts = []
            if DEFENCE.get(e.defence):
                opts.append(DEFENCE[e.defence])
            if e.probability != 50:
                opts.append(f"-prob {e.probability}")
            if e.delta_rot == 0:
                opts.append("-fr")
            if any(abs(v) > 1e-6 for v in e.impact) and e.impact != (0.0, 0.0, 1.6):
                opts.append("-id:" + ",".join(f"{v:.3f}" for v in e.impact))
            opts.append(f"-if:{e.impact_frame}")
            if e.events:
                evt = e.path.rsplit(".", 1)[0] + ".evt"
                evts[evt] = [f"event\t{ev['type']}\t{ev['id']}\t{ev['frame']}"
                             + (f"\t{ev['end']}" if ev["end"] != ev["frame"] else "")
                             + ("\tRANDOM" if ev["random"] else "") + ("\tLOOPED" if ev["looped"] else "")
                             for ev in e.events]
                opts.append(f"-evt:{evt}")
            lines.append(f"\tanim\t\t{e.word}\t\t{e.path}\t\t" + "\t".join(opts))
        lines.append("")
    return lines, evts


def clip_to_cas(c: Clip, sk: PackedSkeleton) -> cas_mod.CasAnim:
    """A .cas from a packed clip and a skeleton that uses it: bone names, parents and the base pose of the
    bones that don't move come from the skeleton. The root's full path is put back from its per-frame places.
    An even key count fixed on loading can't be told apart, and the time codes are 1/20 s apart."""
    if len(sk.bones) != c.bones:
        raise PackError(f"{c.path}: {c.bones} bones, but skeleton {sk.name} has {len(sk.bones)}")
    scale = c.scale or 1.0
    moving = c.moving_bones()
    names = ["Scene Root"] + [b.name for b in sk.bones]
    parents = [-1] + [(b.parent + 1) if b.parent >= 0 else 0 for b in sk.bones]
    rk: List[List] = [[]] + [[c.rkeys[f * c.bones + b] for f in range(c.frames)] for b in range(c.bones)]
    tk: List[List] = [[] for _ in names]
    base: List[cas_mod.Vec] = [(0.0, 0.0, 0.0)] + [tuple(v / (sk.scale or 1.0) for v in b.base_pose)
                                                  for b in sk.bones]
    stride = max(c.moving, 1)
    for col, b in enumerate(moving):
        if b == 0:
            tk[1] = [tuple(v / scale for v in c.root_offsets[f]) for f in range(c.frames)]
        else:
            tk[b + 1] = [tuple(v / scale for v in c.tkeys[f * stride + col]) for f in range(c.frames)]
        base[b + 1] = (0.0, 0.0, 0.0)
    return cas_mod.new_anim(names, parents, rk, tk, base, c.frames, source=c.path)
