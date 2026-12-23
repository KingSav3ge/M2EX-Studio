"""Writing skeletons.dat: every field of a Medieval II skeleton record, read, written and worked out.

UNTESTED AGAINST A REAL FILE. TWIT writes skeletons.idx/.dat by following the
engine source (src/game/display/skeleton.cpp pack/unpack/finalise,
strike_table.cpp, defense_table.cpp, zone_scanner.cpp and anim_db.h's text
reader; read for facts, no code copied). Nobody has yet compared what TWIT
derives with a skeletons.dat the engine wrote. Until someone runs
``twit anim skelpack-verify`` against the game's own pack and it comes back
clean, treat a written pack as a test: keep the game's pack backed up and try
it on a copy of the mod. The parts most likely to differ are listed in
``UNSURE`` and in docs/ANIMATION.md.

A record, in order (all little-endian, no padding between fields unless said):

* f32 scale, u16 bone count, f32 IK blend (1 / number of IK bones, 0 if none);
* per bone: i32 bone type, 3 f32 base pose (scaled), i32 parent (-1 for the
  root), u8 "has translation", u8 "apply IK", 2 padding bytes, i32 IK
  controller (-1), then its inverse default-pose matrix (3 x 4 f32, rows) and
  its name (NUL-terminated);
* 687 animation slots in the engine's slot order: an empty path (one NUL), or
  the path and its parameters: i16 turn over the clip, 3 f32 impact point,
  i16 impact angle, f32 impact distance on the ground, u16 impact frame, f32
  root travel to the impact frame, i16 and i16 turn limits, 3 f32 launch
  direction, u32 event count and the events (u32 type, u16 frame, u16 end,
  id NUL, u8 random, u8 looped), u32 defence style, u16 probability;
* 3 f32 walk, run and charge speed, u8 can shoot, u8 can turn on the spot;
* u8 has strike table, then the table: u32 + strikes (48 bytes each: i16
  chain, 2 padding, i32 style override, i32 distance override, 4 results of
  i32 result and i32 slot, f32 probability), u32 + chains (i16 style, u32 +
  i16 strikes, f32 probability), u32 + styles (i16 zone, u32 + i16 chains, f32
  total), u32 + zones (3 i8 place, 3 i8 alternate place, u32 + i16 styles, f32
  average, f32 total), 3 x 4 x 5 i16 zone numbers, f32 typical range, i16
  typical field of view, i32 typical contact frame;
* u8 has defence table, then 4 x 5 x 2 i32 slots and i32 typical contact frame;
* the variant skeleton id (NUL-terminated, empty for none);
* the strike settings: 5 i16 directions, 4 f32 heights, 5 f32 squared
  distances, 3 i16 angles (awareness, zone, centre).

Angles are the engine's 16-bit steps: round-to-even(radians x 32768 / pi).

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import re
import struct
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import cas as cas_mod
from . import engine_scan
from . import pack as pack_mod
from . import skeleton as sk

UNTESTED = ("TWIT's skeletons.dat writer follows the engine source but has not yet been checked against a pack "
            "the engine wrote. Run 'twit anim skelpack-verify' on the game's own skeletons.dat first; until it "
            "comes back clean, keep the game's pack backed up and try a written pack on a copy of the mod.")
UNSURE = [
    "The two padding bytes after each bone's flags, and the two after a strike's chain number, are written as 0; "
    "the engine copies whatever was in memory.",
    "Each bone's 'has translation' flag is written as 0: the text reader never sets it.",
    "Floating point sums are worked out in double precision and stored as float; the engine adds in single "
    "precision and multiplies matrices with fused multiply-add, so the last bit of some floats can differ.",
    "Events on the same frame are kept in the .evt file's order; the engine's shell sort may swap them.",
    "Types with a reference_points line take their impact point from the .ref file, which TWIT doesn't read; "
    "such slots get the -id point or the default.",
    "Clip paths are written as descr_skeleton.txt spells them (backslashes made forward slashes, doubled "
    "slashes and trailing spaces dropped), as the engine stores them.",
]

SLOTS = len(engine_scan.slots("m2ex"))
WORDS = [w for _s, w in engine_scan.slots("m2ex")]
INDEX = {w: k for k, w in enumerate(WORDS)}                       # descr_skeleton word -> slot
ENUM = {e[5:].lower(): k for k, (e, _w) in enumerate(engine_scan.slots("m2ex"))}   # engine name -> slot

DIRECTIONS, HEIGHTS, DISTANCES, STYLES, RESULTS, WEIGHTS = 3, 4, 5, 5, 4, 2
DIR_WORD = {"centre": 0, "left": 1, "right": 2}
HEIGHT_WORD = {"overhead": 0, "hi": 1, "mid": 2, "lo": 3}
DIST_WORD = {"a": 0, "b": 1, "c": 2, "d": 3, "e": 4}
STYLE_WORD = {"stab": 0, "slashrl": 1, "slashlr": 2, "punch": 3, "push": 4}
RESULT_WORD = {"success": 0, "fail": 1, "fatality": 2, "victim": 3}
BONE_TYPES = [("bone_h_saddle", 1), ("bone_camel_root", 1), ("bone_e_platform", 2), ("bone_wheel", 3),
              ("bone_lhand", 4), ("bone_rhand", 5), ("bone_head", 6), ("bone_torso", 7), ("bone_abs", 8),
              ("bone_pelvis", 9)]
BONE_LHAND, BONE_RHAND = 4, 5
DS = {"-evade": 1, "-parry": 2}
EVENT_CODE = {v: k for k, v in pack_mod.EVENT_TYPES.items()}
MIN_TURN_DEG, MAX_TURN_DEG = 10.0, 179.0
TURN_TOLERANCE = math.pi * 0.1
Y_COMPENSATED = ("climb_up", "climb_down")


class SkelPackError(ValueError):
    pass


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def tab(rad: float) -> int:
    """The engine's 16-bit angle: round to nearest, ties to even (SSE rounding), wrapped to int16."""
    v = int(round(f32(f32(rad) * f32(0x8000 / math.pi))))
    return ((v + 0x8000) & 0xFFFF) - 0x8000


def deg2rad(d: float) -> float:
    return f32(f32(d) * f32(math.pi / 180.0))


def bone_type(name: str) -> int:
    low = name.lower()
    if low.startswith("bone_lwheel") or low.startswith("bone_rwheel"):
        return 3
    for word, kind in BONE_TYPES:
        if low == word:
            return kind
    return 0


def engine_path(path: str) -> str:
    """A path as the engine keeps it: backslashes to slashes, no doubled slashes, no trailing spaces."""
    p = re.sub(r"[\\/]+", "/", path)
    return p.rstrip(" \t")


# ---------------------------------------------------------------------------
# the record

@dataclass
class Bone:
    name: str
    kind: int = 0
    base: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    parent: int = -1
    has_trans: bool = False
    apply_ik: bool = False
    pad: bytes = b"\0\0"
    ik_ctrl: int = -1
    inv: Tuple[float, ...] = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0)


@dataclass
class Event:
    type: int
    frame: int
    end: int
    id: str
    random: bool = False
    looped: bool = False


@dataclass
class Slot:
    path: str
    delta_rot: int = 0
    impact: Tuple[float, float, float] = (0.0, 0.0, 1.6)
    delta_angle: int = 0
    delta_length: float = 0.0
    impact_frame: int = 0
    impact_dist: float = 0.0
    min_turn: int = 0
    max_turn: int = 0
    launch: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    events: List[Event] = field(default_factory=list)
    defence: int = 0
    probability: int = 50
    # kept for the tables and speeds, not written
    length_time: float = 0.0
    length_dist: float = 0.0
    frames: int = 0


@dataclass
class Strike:
    chain: int
    style_override: int
    distance_override: int
    results: List[Tuple[int, int]] = field(default_factory=lambda: [(RESULTS, -1)] * RESULTS)
    probability: float = 1.0
    pad: bytes = b"\0\0"


@dataclass
class StrikeTable:
    strikes: List[Strike] = field(default_factory=list)
    chains: List[Tuple[int, List[int], float]] = field(default_factory=list)
    styles: List[Tuple[int, List[int], float]] = field(default_factory=list)
    zones: List[dict] = field(default_factory=list)       # spec, alt, styles, average, total
    zone_map: List[int] = field(default_factory=lambda: [-1] * (DIRECTIONS * HEIGHTS * DISTANCES))
    typical_range: float = 0.0
    typical_fov: int = 0
    typical_contact: int = 0


@dataclass
class DefenceTable:
    anims: List[int] = field(default_factory=lambda: [-1] * (HEIGHTS * STYLES * WEIGHTS))
    typical_contact: int = 0


@dataclass
class Scanner:
    directions: List[int] = field(default_factory=lambda: [tab(-1.53), tab(-0.785), tab(0.0), tab(0.785),
                                                           tab(1.53)])
    heights: List[float] = field(default_factory=lambda: [0.7, 0.4, -0.4, -0.7])
    distances_sq: List[float] = field(default_factory=lambda: [f32(1.15 * 1.15), f32(1.4 * 1.4),
                                                               f32(1.75 * 1.75), f32(2.1 * 2.1), f32(3.0 * 3.0)])
    awareness: int = field(default_factory=lambda: tab(deg2rad(110.0)))
    zone: int = field(default_factory=lambda: tab(deg2rad(67.5)))
    centre: int = field(default_factory=lambda: tab(deg2rad(22.5)))


@dataclass
class Record:
    name: str
    scale: float = 1.0
    ik_lerp: float = 0.0
    bones: List[Bone] = field(default_factory=list)
    slots: List[Optional[Slot]] = field(default_factory=lambda: [None] * SLOTS)
    walk: float = 0.0
    run: float = 0.0
    charge: float = 0.0
    missile: bool = False
    static_turn: bool = False
    strike: Optional[StrikeTable] = None
    defence: Optional[DefenceTable] = None
    variant: str = ""
    scanner: Scanner = field(default_factory=Scanner)
    notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# bytes

class _In:
    def __init__(self, d: bytes):
        self.d, self.p = d, 0

    def u(self, fmt: str):
        fmt = "<" + fmt
        n = struct.calcsize(fmt)
        if self.p + n > len(self.d):
            raise SkelPackError(f"the record ends early (byte {self.p})")
        v = struct.unpack_from(fmt, self.d, self.p)
        self.p += n
        return v if len(v) > 1 else v[0]

    def raw(self, n: int) -> bytes:
        if self.p + n > len(self.d):
            raise SkelPackError(f"the record ends early (byte {self.p})")
        self.p += n
        return self.d[self.p - n:self.p]

    def s(self) -> str:
        e = self.d.find(b"\0", self.p)
        if e < 0:
            raise SkelPackError(f"a name with no end (byte {self.p})")
        v = self.d[self.p:e].decode("latin-1")
        self.p = e + 1
        return v

    def arr16(self) -> List[int]:
        n = self.u("I")
        return list(self.u(f"{n}h")) if n > 1 else ([self.u("h")] if n == 1 else [])


def parse_record(name: str, data: bytes) -> Record:
    r = Record(name)
    b = _In(data)
    r.scale = b.u("f")
    n = b.u("H")
    r.ik_lerp = b.u("f")
    for _ in range(n):
        kind, x, y, z, parent, has_t, ik = b.u("i3fi??")
        pad = b.raw(2)
        ctrl = b.u("i")
        inv = b.u("12f")
        r.bones.append(Bone(b.s(), kind, (x, y, z), parent, has_t, ik, pad, ctrl, tuple(inv)))
    for k in range(SLOTS):
        path = b.s()
        if not path:
            continue
        s = Slot(path)
        s.delta_rot = b.u("h")
        s.impact = b.u("3f")
        s.delta_angle = b.u("h")
        s.delta_length = b.u("f")
        s.impact_frame = b.u("H")
        s.impact_dist = b.u("f")
        s.min_turn, s.max_turn = b.u("h"), b.u("h")
        s.launch = b.u("3f")
        for _ in range(b.u("I")):
            t, f0, f1 = b.u("IHH")
            s.events.append(Event(t, f0, f1, b.s(), b.u("?"), b.u("?")))
        s.defence = b.u("I")
        s.probability = b.u("H")
        r.slots[k] = s
    r.walk, r.run, r.charge = b.u("3f")
    r.missile, r.static_turn = b.u("?"), b.u("?")
    if b.u("?"):
        t = StrikeTable()
        for _ in range(b.u("I")):
            chain = b.u("h")
            pad = b.raw(2)
            so, do = b.u("ii")
            res = [b.u("ii") for _r in range(RESULTS)]
            t.strikes.append(Strike(chain, so, do, [tuple(x) for x in res], b.u("f"), pad))
        for _ in range(b.u("I")):
            st = b.u("h")
            t.chains.append((st, b.arr16(), b.u("f")))
        for _ in range(b.u("I")):
            z = b.u("h")
            t.styles.append((z, b.arr16(), b.u("f")))
        for _ in range(b.u("I")):
            spec, alt = b.u("3b"), b.u("3b")
            styles = b.arr16()
            avg, tot = b.u("ff")
            t.zones.append({"spec": tuple(spec), "alt": tuple(alt), "styles": styles, "average": avg, "total": tot})
        t.zone_map = list(b.u(f"{DIRECTIONS * HEIGHTS * DISTANCES}h"))
        t.typical_range = b.u("f")
        t.typical_fov = b.u("h")
        t.typical_contact = b.u("i")
        r.strike = t
    if b.u("?"):
        d = DefenceTable(list(b.u(f"{HEIGHTS * STYLES * WEIGHTS}i")), 0)
        d.typical_contact = b.u("i")
        r.defence = d
    r.variant = b.s()
    sc = Scanner()
    sc.directions = list(b.u("5h"))
    sc.heights = list(b.u("4f"))
    sc.distances_sq = list(b.u("5f"))
    sc.awareness, sc.zone, sc.centre = b.u("3h")
    r.scanner = sc
    if b.p != len(data):
        r.notes.append(f"{len(data) - b.p} bytes after the strike settings")
    return r


def _arr16(v: List[int]) -> bytes:
    return struct.pack(f"<I{len(v)}h", len(v), *v)


def record_bytes(r: Record) -> bytes:
    o = bytearray(struct.pack("<fHf", r.scale, len(r.bones), r.ik_lerp))
    for bn in r.bones:
        o += struct.pack("<i3fi??", bn.kind, *bn.base, bn.parent, bn.has_trans, bn.apply_ik)
        o += bn.pad[:2].ljust(2, b"\0")
        o += struct.pack("<i12f", bn.ik_ctrl, *bn.inv)
        o += bn.name.encode("latin-1", "replace") + b"\0"
    for s in r.slots:
        if s is None:
            o += b"\0"
            continue
        o += s.path.encode("latin-1", "replace") + b"\0"
        o += struct.pack("<h3fhfHfhh3fI", s.delta_rot, *s.impact, s.delta_angle, s.delta_length, s.impact_frame,
                         s.impact_dist, s.min_turn, s.max_turn, *s.launch, len(s.events))
        for e in s.events:
            o += struct.pack("<IHH", e.type, e.frame, e.end) + e.id.encode("latin-1", "replace") + b"\0"
            o += struct.pack("<??", e.random, e.looped)
        o += struct.pack("<IH", s.defence, s.probability)
    o += struct.pack("<3f??", r.walk, r.run, r.charge, r.missile, r.static_turn)
    o += struct.pack("<?", r.strike is not None)
    if r.strike is not None:
        t = r.strike
        o += struct.pack("<I", len(t.strikes))
        for st in t.strikes:
            o += struct.pack("<h", st.chain) + st.pad[:2].ljust(2, b"\0")
            o += struct.pack("<ii", st.style_override, st.distance_override)
            for res, anim in st.results:
                o += struct.pack("<ii", res, anim)
            o += struct.pack("<f", st.probability)
        o += struct.pack("<I", len(t.chains))
        for st, strikes, prob in t.chains:
            o += struct.pack("<h", st) + _arr16(strikes) + struct.pack("<f", prob)
        o += struct.pack("<I", len(t.styles))
        for z, chains, tot in t.styles:
            o += struct.pack("<h", z) + _arr16(chains) + struct.pack("<f", tot)
        o += struct.pack("<I", len(t.zones))
        for z in t.zones:
            o += struct.pack("<3b3b", *z["spec"], *z["alt"]) + _arr16(z["styles"])
            o += struct.pack("<ff", z["average"], z["total"])
        o += struct.pack(f"<{len(t.zone_map)}h", *t.zone_map)
        o += struct.pack("<fhi", t.typical_range, t.typical_fov, t.typical_contact)
    o += struct.pack("<?", r.defence is not None)
    if r.defence is not None:
        o += struct.pack(f"<{len(r.defence.anims)}ii", *r.defence.anims, r.defence.typical_contact)
    o += r.variant.encode("latin-1", "replace") + b"\0"
    sc = r.scanner
    o += struct.pack("<5h4f5f3h", *sc.directions, *sc.heights, *sc.distances_sq, sc.awareness, sc.zone, sc.centre)
    return bytes(o)


def pack_version(descr_version: int) -> int:
    return (pack_mod.SKEL_PACK_BASE << 16) | (descr_version & 0xFFFF)


def write_pack(records: Sequence[Record], descr_version: int) -> Tuple[bytes, bytes]:
    head = pack_mod.HEADER.pack(pack_mod.SKEL_TAG, pack_version(descr_version), len(records))
    idx, dat = bytearray(head), bytearray(head)
    for r in records:
        body = record_bytes(r)
        ib = r.name.encode("latin-1", "replace") + b"\0"
        idx += struct.pack("<III", len(ib), len(dat), len(body)) + ib
        dat += body
    return bytes(idx), bytes(dat)


def read_pack(base) -> Tuple[dict, List[Record]]:
    head, recs, dat = pack_mod.records(base)
    out = []
    for rc in recs:
        name = rc.idx.split(b"\0", 1)[0].decode("latin-1")
        out.append(parse_record(name, dat[rc.offset:rc.offset + rc.size]))
    return head, out


# ---------------------------------------------------------------------------
# the strike list: every attack slot word, taken apart

def strike_rows() -> List[dict]:
    """The engine's strike list in slot order, read off the attack slot words:
    attack_<direction>_<height>_<distance>_<style>[_v<n>][_s<n>[_<style>]]_<result>."""
    rows = []
    for w, k in ENUM.items():
        p = w.split("_")
        if len(p) < 6 or p[0] != "attack" or p[1] not in DIR_WORD or p[2] not in HEIGHT_WORD \
                or p[3] not in DIST_WORD or p[4] not in STYLE_WORD or p[-1] not in RESULT_WORD:
            continue
        variant, chain, override = 0, 0, STYLE_WORD[p[4]]
        for q in p[5:-1]:
            if re.fullmatch(r"v\d", q):
                variant = int(q[1:])
            elif re.fullmatch(r"s\d", q):
                chain = int(q[1:])
            elif q in STYLE_WORD:
                override = STYLE_WORD[q]
        rows.append({"slot": k, "direction": DIR_WORD[p[1]], "height": HEIGHT_WORD[p[2]],
                     "distance": DIST_WORD[p[3]], "style": STYLE_WORD[p[4]], "variant": variant, "chain": chain,
                     "distance_override": DIST_WORD[p[3]], "style_override": override,
                     "result": RESULT_WORD[p[-1]]})
    return rows


DEFENCE_ROWS = [(h, s, w, f"defend_{hw}_{sw}{ws}") for h, hw in enumerate(("overhead", "hi", "mid", "lo"))
                for s, sw in enumerate(("stab", "slashrl", "slashlr", "punch", "push"))
                for w, ws in (((0, "_light"), (1, "_med")) if h in (1, 2) and s < 3 else ((2, ""),))]


def _zone_index(d: int, h: int, dist: int) -> int:
    return (d * HEIGHTS + h) * DISTANCES + dist


def build_strike(r: Record) -> Optional[StrikeTable]:
    t = StrikeTable()
    valid = False
    prev = {"zone": None, "style_t": STYLES, "variant": 2, "chain": 3, "style": None, "chainh": None,
            "strike": None}
    zone_strikes = num = sum_contact = 0
    sum_ranges = 0.0

    def close_zone(zh):
        if zh is None:
            return
        z = t.zones[zh]
        z["average"] = f32(z["total"] / zone_strikes) if zone_strikes else 0.0
    for row in strike_rows():
        s = r.slots[row["slot"]]
        if s is None:
            continue
        valid = True
        zi = _zone_index(row["direction"], row["height"], row["distance"])
        if t.zone_map[zi] == -1:
            t.zone_map[zi] = len(t.zones)
            t.zones.append({"spec": (row["direction"], row["height"], row["distance"]), "alt": (-1, -1, -1),
                            "styles": [], "average": 1.0, "total": 0.0})
        zh = t.zone_map[zi]
        if zh != prev["zone"]:
            prev.update(style=None, chainh=None, strike=None, style_t=STYLES, variant=2, chain=3)
            close_zone(prev["zone"])
            zone_strikes = 0
        if row["style"] != prev["style_t"]:
            sh = len(t.styles)
            t.zones[zh]["styles"].append(sh)
            t.styles.append((zh, [], 0.0))
            prev.update(chainh=None, strike=None, variant=2, chain=3)
        else:
            sh = prev["style"]
        if row["variant"] != prev["variant"]:
            ch = len(t.chains)
            st = t.styles[sh]
            st[1].append(ch)
            t.chains.append((sh, [], 0.0))
            prev.update(strike=None, chain=3)
        else:
            ch = prev["chainh"]
        if row["chain"] != prev["chain"]:
            t.chains[ch][1].append(len(t.strikes))
            stk = Strike(ch, row["style_override"], row["distance_override"])
            stk.results = list(stk.results)
            t.strikes.append(stk)
            ki = len(t.strikes) - 1
        else:
            ki = prev["strike"]
        stk = t.strikes[ki]
        stk.results[row["result"]] = (row["result"], row["slot"])
        if row["result"] == 0:
            sum_contact += s.impact_frame
            sum_ranges = f32(sum_ranges + s.delta_length)
            stk.probability = f32(0.01 * s.probability)
            chain = t.chains[ch]
            if len(chain[1]) == 1:
                t.chains[ch] = (chain[0], chain[1], stk.probability)
                st = t.styles[sh]
                t.styles[sh] = (st[0], st[1], f32(st[2] + stk.probability))
                t.zones[zh]["total"] = f32(t.zones[zh]["total"] + stk.probability)
                zone_strikes += 1
            num += 1
        prev.update(style_t=row["style"], variant=row["variant"], chain=row["chain"], zone=zh, style=sh,
                    chainh=ch, strike=ki)
    close_zone(prev["zone"])
    if num:
        inv = f32(1.0 / num)
        t.typical_range = f32(inv * sum_ranges)
        t.typical_contact = int(round(f32(inv * sum_contact)))
    else:
        t.typical_range, t.typical_contact = 2.0, 10
    t.typical_fov = tab(deg2rad(67.5))
    if not valid:
        return None
    _expand_strike(t)
    return t


def _expand_strike(t: StrikeTable) -> None:
    zm = t.zone_map
    for d in range(DIRECTIONS):
        for h in range(HEIGHTS):
            for dist in range(DISTANCES):
                if zm[_zone_index(d, h, dist)] != -1:
                    continue
                for far in range(dist + 1, DISTANCES):
                    if zm[_zone_index(d, h, far)] != -1:
                        zm[_zone_index(d, h, dist)] = len(t.zones)
                        t.zones.append({"spec": (d, h, dist), "alt": (d, h, far), "styles": [], "average": 1.0,
                                        "total": 1.0})
                        break
    for d in (1, 2):
        for h in range(HEIGHTS):
            for dist in range(DISTANCES - 1):
                zi = _zone_index(d, h, dist)
                if zm[zi] == -1:
                    test = dist if dist == 0 else dist + 1
                    c = zm[_zone_index(0, h, test)]
                    if c != -1:
                        zm[zi] = len(t.zones)
                        centre = t.zones[c]
                        alt = centre["alt"] if centre["alt"][0] != -1 else (0, h, test)
                        t.zones.append({"spec": (d, h, dist), "alt": alt, "styles": [], "average": 1.0,
                                        "total": 1.0})
                elif dist == 0 and t.zones[zm[zi]]["alt"][0] != -1:
                    c = zm[_zone_index(0, h, 0)]
                    if c != -1 and t.zones[c]["styles"]:
                        t.zones[zm[zi]]["alt"] = (0, h, 0)


def build_defence(r: Record) -> Optional[DefenceTable]:
    t = DefenceTable(anims=[-1] * (HEIGHTS * STYLES * WEIGHTS + 1))   # one past the end: see below
    valid = False
    num = contact = 0
    for h, s, w, word in DEFENCE_ROWS:
        k = ENUM.get(word)
        if k is None or r.slots[k] is None:
            continue
        valid = True
        # the engine writes these rows at weight 2 of a two-weight block: that lands on the next block's
        # first weight (and after the last block, on the field that follows, which is then overwritten)
        t.anims[(h * STYLES + s) * WEIGHTS + w] = k
        contact += r.slots[k].impact_frame
        num += 1
    t.anims = t.anims[:HEIGHTS * STYLES * WEIGHTS]
    if num:
        t.typical_contact = int(round(f32(float(contact) / num)))
    if not valid:
        return None

    def at(h, s, w):
        return t.anims[(h * STYLES + s) * WEIGHTS + w]

    def put(h, s, w, v):
        t.anims[(h * STYLES + s) * WEIGHTS + w] = v

    def ok(v):
        return v != -1 and (r.slots[v] is None or r.slots[v].defence != 2)
    for h in range(HEIGHTS):
        for s in range(STYLES):
            if at(h, s, 0) == -1:
                put(h, s, 0, at(h, s, 1))
    for h in range(HEIGHTS):
        for s in range(STYLES):
            for w in range(WEIGHTS):
                if at(h, s, w) != -1:
                    continue
                order = list(range(s - 1, -1, -1)) + list(range(s + 1, STYLES))
                for o in order:
                    if ok(at(h, o, w)):
                        put(h, s, w, at(h, o, w))
                        break
    for h in range(HEIGHTS):
        for s in range(STYLES):
            for w in range(WEIGHTS):
                if at(h, s, w) != -1:
                    continue
                order = list(range(h - 1, -1, -1)) + list(range(h + 1, HEIGHTS))
                for o in order:
                    if ok(at(o, s, w)):
                        put(h, s, w, at(o, s, w))
                        break
    return t


# ---------------------------------------------------------------------------
# working a record out from descr_skeleton.txt and the clips

def _quat_mat(q):
    i, j, k, w = q
    return (1 - 2 * j * j - 2 * k * k, 2 * i * j - 2 * w * k, 2 * i * k + 2 * w * j,
            2 * i * j + 2 * w * k, 1 - 2 * i * i - 2 * k * k, 2 * j * k - 2 * w * i,
            2 * i * k - 2 * w * j, 2 * j * k + 2 * w * i, 1 - 2 * i * i - 2 * j * j)


def _yaw(q) -> float:
    m = _quat_mat(q)
    return math.atan2(m[2], m[8])


def delta_rot(clip: pack_mod.Clip) -> int:
    if clip.frames < 1 or not clip.rkeys:
        return 0
    a = _yaw(clip.rkeys[0]) - 0.0
    b = _yaw(clip.rkeys[clip.bones * (clip.frames - 1)])
    d = f32(b) - f32(a)
    return tab(d) if abs(d) > TURN_TOLERANCE else 0


def default_inverse(nodes: List[Bone], clip: pack_mod.Clip) -> List[Tuple[float, ...]]:
    """The inverse of each bone's place in frame 0 of the default clip (loaded without moves)."""
    from . import mesh as mesh_mod
    moving = clip.moving_bones()
    stride = max(clip.moving, 1)
    tpos = {b: col for col, b in enumerate(moving)}
    world: List[tuple] = []
    for x, bn in enumerate(nodes):
        q = clip.rkeys[x] if x < len(clip.rkeys) else (0.0, 0.0, 0.0, 1.0)
        if x in tpos and clip.tkeys:
            t = clip.tkeys[tpos[x]] if stride else bn.base
        else:
            t = bn.base
        local = mesh_mod.mat_from(q, t)
        p = bn.parent
        world.append(mesh_mod.mat_mul(world[p], local) if 0 <= p < x else local)
    return [tuple(f32(v) for v in mesh_mod.mat_inverse(m)) for m in world]


@dataclass
class DeriveContext:
    """What working a type out needs: the types read so far (for parents), and how to get a clip
    (path, scale, deltas, y compensation -> pack.Clip and the .cas) and an event file."""
    load: Callable[[str, float, bool, bool], Tuple[pack_mod.Clip, cas_mod.CasAnim]]
    events: Callable[[str], List[dict]]
    done: Dict[str, Record] = field(default_factory=dict)


def _scanner(t: sk.SkelType) -> Scanner:
    sc = Scanner()

    def nums(word, n):
        v = t.strike.get(word)
        if not v:
            return None
        try:
            return [float(x) for x in v[0][:n]]
        except ValueError:
            return None
    d = nums("strike_directions", 5)
    if d and len(d) == 5:
        sc.directions = [tab(x) for x in d]
    hv = nums("strike_heights", 4)
    if hv and len(hv) == 4:
        sc.heights = [f32(x) for x in hv]
    ds = nums("strike_distances", 5)
    if ds and len(ds) == 5:
        sc.distances_sq = [f32(f32(x) * f32(x)) for x in ds]
    for word, attr in (("in_awareness", "awareness"), ("in_zone", "zone"), ("in_centre", "centre")):
        v = nums(word, 1)
        if v:
            setattr(sc, attr, tab(deg2rad(v[0])))
    return sc


def _params(line: sk.AnimLine, clip: pack_mod.Clip, force_hit: bool, events) -> Slot:
    s = Slot(engine_path(line.cas))
    names = {p.name: p for p in line.params}
    s.defence = DS.get("-evade" if "-evade" in names else "-parry" if "-parry" in names else "", 0)
    if "-prob" in names:
        try:
            s.probability = int(float(names["-prob"].args[0])) & 0xFFFF
        except (ValueError, IndexError):
            s.probability = 0
    s.delta_rot = 0 if "-fr" in names else delta_rot(clip)
    impact = (0.0, 0.0, 0.0)
    if "-id" in names:
        try:
            impact = tuple(f32(float(x)) for x in names["-id"].args[:3])
        except ValueError:
            pass
        if len(impact) == 3:
            xz = math.hypot(impact[0], impact[2])
            if force_hit and 0.0 < xz < 1.0:
                impact = (f32(impact[0] / xz), impact[1], f32(impact[2] / xz))
    if "-if" in names:
        try:
            s.impact_frame = int(float(names["-if"].args[0])) & 0xFFFF
        except (ValueError, IndexError):
            s.impact_frame = 0
        if s.impact_frame >= clip.frames:
            s.impact_frame = clip.frames >> 1
        a, b = clip.root_offsets[s.impact_frame], clip.root_offsets[0]
        s.impact_dist = f32(math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b))))
    else:
        s.impact_frame, s.impact_dist = clip.frames >> 1, 0.0
    s.min_turn = tab(deg2rad(float(names["-mintd"].args[0]))) if "-mintd" in names and names["-mintd"].args \
        else tab(deg2rad(MIN_TURN_DEG))
    s.max_turn = tab(deg2rad(float(names["-maxtd"].args[0]))) if "-maxtd" in names and names["-maxtd"].args \
        else tab(deg2rad(MAX_TURN_DEG))
    if "-ld" in names:
        try:
            v = [float(x) for x in names["-ld"].args[:3]]
            n = math.sqrt(sum(x * x for x in v))
            s.launch = tuple(f32(x / n) for x in v) if n > 0 else (0.0, 0.0, 1.0)
        except ValueError:
            s.launch = (0.0, 0.0, 1.0)
    if "-evt" in names and names["-evt"].args:
        evs = sorted(events(names["-evt"].args[0]), key=lambda e: e["frame"])
        s.events = [Event(EVENT_CODE.get(str(e["type"]).upper(), 0), e["frame"], max(e.get("end", e["frame"]),
                                                                                       e["frame"]),
                          str(e.get("id", "")), bool(e.get("random")), bool(e.get("looped"))) for e in evs]
    if impact == (0.0, 0.0, 0.0):
        s.impact, s.delta_angle, s.delta_length = (0.0, 0.0, f32(1.6)), tab(0.0), 0.0
    else:
        s.impact = impact
        s.delta_angle = tab(math.atan2(impact[0], impact[2]))
        s.delta_length = f32(math.hypot(impact[0], impact[2]))
    s.length_time, s.length_dist, s.frames = clip.length_time, clip.length_dist, clip.frames
    return s


ATTACK_FIRST = ENUM.get("attack_centre_overhead_a_stab_success", -1)
ATTACK_LAST = ENUM.get("attack_right_lo_c_slashlr_fail", -1)


def derive(t: sk.SkelType, ctx: DeriveContext) -> Record:
    """Work one type out as the engine's text reader and finalise do. Raises SkelPackError for a type the
    engine would drop (a .cas missing, a bad bone count) or refuse (an unknown parent)."""
    r = Record(t.name)
    scale = t.scale
    force_hit = "force_hit_positions_to_cylinder" in t.header
    no_deltas = "no_deltas" in t.header
    r.variant = t.variant or ""
    r.scanner = _scanner(t)
    if "reference_points" in t.header:
        r.notes.append("has reference_points: impact points from the .ref file are not read by TWIT")
    parent = None
    if t.parent:
        parent = ctx.done.get(t.parent)
        if parent is None:
            raise SkelPackError(f"type {t.name}: parent {t.parent} is not a type read before it")
        r.scale, r.ik_lerp = parent.scale, parent.ik_lerp
        r.bones = [Bone(b.name, b.kind, b.base, b.parent, False, b.apply_ik, b"\0\0", b.ik_ctrl, b.inv)
                   for b in parent.bones]
    first = parent is None
    for line in t.anims:
        k = INDEX.get(line.slot)
        if k is None:
            raise SkelPackError(f"type {t.name}: unknown slot {line.slot} (the engine refuses the file)")
        deltas = (not no_deltas) and k != ENUM.get("default")
        try:
            clip, casa = ctx.load(line.cas, scale, deltas, k in (ENUM.get("climb_up"), ENUM.get("climb_down")))
        except (OSError, cas_mod.CasError, pack_mod.PackError) as e:
            raise SkelPackError(f"type {t.name}: {line.cas} can't be read ({e}); the engine skips this type")
        slot = _params(line, clip, force_hit, ctx.events)
        if first:
            first = False
            bones = casa.nodes[1:]
            if not bones or len(bones) > cas_mod.MAX_BONES["m2ex"]:
                raise SkelPackError(f"type {t.name}: {len(bones)} bones; the engine takes 1 to 96 and skips it")
            r.scale = scale
            r.bones = [Bone(n.name, bone_type(n.name), tuple(f32(v * scale) for v in n.base_pose),
                            (n.parent - 1) if x else -1) for x, n in enumerate(bones)]
            _mark_ik(r)
        r.slots[k] = slot
        if k == ENUM.get("default"):
            r._default_clip = clip            # type: ignore[attr-defined]
    if parent is not None:
        for k in range(SLOTS):
            if t.header.get("remove_attack_anims") is not None and ATTACK_FIRST <= k <= ATTACK_LAST:
                continue
            if r.slots[k] is None and parent.slots[k] is not None:
                r.slots[k] = parent.slots[k]
        if getattr(r, "_default_clip", None) is None:
            r._default_clip = getattr(parent, "_default_clip", None)   # type: ignore[attr-defined]
    _finalise(r)
    ctx.done[t.name] = r
    return r


def _mark_ik(r: Record) -> None:
    def find(kind):
        return next((i for i, b in enumerate(r.bones) if b.kind == kind), -1)
    lh, rh, count = find(BONE_LHAND), find(BONE_RHAND), 0
    while lh > 0 and rh > 0:
        lh, rh = r.bones[lh].parent, r.bones[rh].parent
        if lh and lh == rh:
            r.bones[lh].apply_ik = True
            count += 1
    r.ik_lerp = f32(1.0 / count) if count else 0.0


def _speed(s: Optional[Slot]) -> float:
    return f32(s.length_dist / s.length_time) if s and s.length_time > 0 else 0.0


def _finalise(r: Record) -> None:
    def has(w):
        k = ENUM.get(w)
        return k is not None and r.slots[k] is not None
    r.missile = has("attack_missile_ready") and has("attack_missile_hold") and has("attack_missile_release")
    r.static_turn = has("stand_a_turn_90_cw_1") and has("stand_a_turn_90_ccw_1") and \
        (not has("ready") or (has("ready_turn_cw_90") and has("ready_turn_ccw_90")))
    r.walk = _speed(r.slots[ENUM["walk"]]) if "walk" in ENUM else 0.0
    r.run = _speed(r.slots[ENUM["run"]]) if "run" in ENUM else 0.0
    r.charge = _speed(r.slots[ENUM["charge"]]) if "charge" in ENUM else 0.0
    r.strike = build_strike(r)
    r.defence = build_defence(r)
    clip = getattr(r, "_default_clip", None)
    if has("default") and has("stand_a_idle") and clip is not None:
        for b, inv in zip(r.bones, default_inverse(r.bones, clip)):
            b.inv = inv
    else:
        r.notes.append("no default or stand_a_idle clip: the bind matrices stay as the engine starts them")


def derive_file(sf: sk.SkeletonFile, ctx: DeriveContext, only: Optional[Sequence[str]] = None) -> Tuple[
        List[Record], List[dict]]:
    """Every type of a skeleton file worked out (parents first, as the file orders them). Types the engine
    would drop are reported, not written."""
    out, dropped = [], []
    for t in sf.types:
        try:
            rec = derive(t, ctx)
        except SkelPackError as e:
            dropped.append({"type": t.name, "line": t.line + 1, "why": str(e)})
            continue
        if only is None or t.name in only:
            out.append(rec)
    return out, dropped


# ---------------------------------------------------------------------------
# comparing with a real pack

def _close(a, b, tol=1e-4) -> bool:
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return abs(a - b) <= tol * max(1.0, abs(a), abs(b))
    return a == b


def compare(ours: Record, theirs: Record, limit: int = 40) -> List[str]:
    """Field by field differences between a record TWIT worked out and one from a real pack."""
    out: List[str] = []

    def diff(what, a, b, tol=1e-4):
        if not _close(a, b, tol) and len(out) < limit:
            out.append(f"{what}: TWIT {a!r}, pack {b!r}")
    diff("scale", ours.scale, theirs.scale)
    diff("IK blend", ours.ik_lerp, theirs.ik_lerp)
    diff("bone count", len(ours.bones), len(theirs.bones))
    for k, (a, b) in enumerate(zip(ours.bones, theirs.bones)):
        for f in ("name", "kind", "parent", "has_trans", "apply_ik", "ik_ctrl"):
            diff(f"bone {k} {f}", getattr(a, f), getattr(b, f))
        diff(f"bone {k} base", a.base, b.base)
        diff(f"bone {k} inverse bind", a.inv, b.inv, 1e-3)
    for k in range(SLOTS):
        a, b = ours.slots[k], theirs.slots[k]
        if (a is None) != (b is None):
            diff(f"slot {WORDS[k]}", a.path if a else None, b.path if b else None)
            continue
        if a is None:
            continue
        for f in ("path", "delta_rot", "delta_angle", "impact_frame", "min_turn", "max_turn", "defence",
                  "probability"):
            diff(f"{WORDS[k]} {f}", getattr(a, f), getattr(b, f))
        for f in ("impact", "delta_length", "impact_dist", "launch"):
            diff(f"{WORDS[k]} {f}", getattr(a, f), getattr(b, f), 1e-3)
        diff(f"{WORDS[k]} events", [(e.type, e.frame, e.end, e.id, e.random, e.looped) for e in a.events],
             [(e.type, e.frame, e.end, e.id, e.random, e.looped) for e in b.events])
    for f in ("walk", "run", "charge"):
        diff(f, getattr(ours, f), getattr(theirs, f), 1e-3)
    diff("can shoot", ours.missile, theirs.missile)
    diff("turns on the spot", ours.static_turn, theirs.static_turn)
    diff("variant", ours.variant, theirs.variant)
    diff("has strike table", ours.strike is not None, theirs.strike is not None)
    if ours.strike and theirs.strike:
        a, b = ours.strike, theirs.strike
        diff("strike count", len(a.strikes), len(b.strikes))
        diff("strikes", [(s.chain, s.style_override, s.distance_override, s.results) for s in a.strikes],
             [(s.chain, s.style_override, s.distance_override, [tuple(x) for x in s.results]) for s in b.strikes])
        diff("strike probabilities", [s.probability for s in a.strikes], [s.probability for s in b.strikes])
        diff("chains", a.chains, b.chains)
        diff("styles", a.styles, b.styles)
        diff("zones", [(z["spec"], z["alt"], z["styles"]) for z in a.zones],
             [(z["spec"], z["alt"], z["styles"]) for z in b.zones])
        diff("zone probabilities", [(z["average"], z["total"]) for z in a.zones],
             [(z["average"], z["total"]) for z in b.zones])
        diff("zone map", a.zone_map, b.zone_map)
        diff("typical range", a.typical_range, b.typical_range)
        diff("typical field of view", a.typical_fov, b.typical_fov)
        diff("typical contact frame", a.typical_contact, b.typical_contact)
    diff("has defence table", ours.defence is not None, theirs.defence is not None)
    if ours.defence and theirs.defence:
        diff("defence slots", ours.defence.anims, theirs.defence.anims)
        diff("defence contact frame", ours.defence.typical_contact, theirs.defence.typical_contact)
    sa, sb = ours.scanner, theirs.scanner
    diff("strike settings", (sa.directions, sa.heights, sa.distances_sq, sa.awareness, sa.zone, sa.centre),
         (sb.directions, sb.heights, sb.distances_sq, sb.awareness, sb.zone, sb.centre))
    return out


def summary(r: Record) -> dict:
    return {"name": r.name, "scale": round(r.scale, 4), "bones": len(r.bones),
            "slots": sum(1 for s in r.slots if s is not None),
            "walk_speed": round(r.walk, 3), "run_speed": round(r.run, 3), "charge_speed": round(r.charge, 3),
            "can_shoot": r.missile, "turns_on_the_spot": r.static_turn,
            "strike_zones": len(r.strike.zones) if r.strike else 0,
            "strikes": len(r.strike.strikes) if r.strike else 0,
            "defence_table": r.defence is not None, "variant": r.variant, "notes": r.notes}
