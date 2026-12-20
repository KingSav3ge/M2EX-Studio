"""Animation .cas files: read, check, change and write.

A battle animation is a .cas file, the format Creative Assembly's 3ds Max
exporter writes and the engine reads with its cas loader. TWEX reads it from
the layout the engine's loader expects (src/core/cas_loader in the REX/M2EX
source, read for facts; no code is copied):

* a float version number (the loader refuses anything newer than 3.23);
* a scene chunk (from version 2.16 every chunk starts with its size and its
  class number): start and end time, background and ambient colour keys;
* chunks, each ``[u32 size][i32 class]``: 0 animation, 1 rigid, 2 flexi,
  3 weighted, 5 materials, 6 camera, 7 lights, 8 animated mesh, 9 scene,
  10 bezier, 11 bezier spline, 12 morph mesh, 13 export record.

The animation chunk: the number of nodes (u16 from 3.045, u8 before), each
node's parent (i32), the number of keys (i32), one time code per key (f32),
then per node its name (i32 length + bytes, from 2.13), its rotation and
translation key counts, two offsets the loader ignores, four flags (from
2.11) and a property text (from 3.13); then every node's rotation keys
(quaternions i j k w), every node's translation keys (x y z), one base pose
(x y z) per node. Node 0 is the scene root the exporter adds; the engine
skips it, so a skeleton's bones are nodes 1 onwards.

What the engine does with it (src/game/display/anim_db.cpp): it plays 20
frames a second and steps two frames at a time, so the number of keys must
be odd. An even one is fixed on loading: M2EX drops the last key when the
clip loops (first and last pose the same), and repeats the last key of a
one-shot clip; the original game always dropped the last key. A node has
either no keys, or one key per frame (a single key is read past its end).
M2EX takes up to 96 bones (the original game 64).

Chunks TWEX doesn't change are written back byte for byte, so reading and
writing a file without a change gives the same bytes.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import struct
from typing import Dict, List, Optional, Sequence, Tuple

Quat = Tuple[float, float, float, float]       # i j k w
Vec = Tuple[float, float, float]

LOADER_MAX_VERSION = 3.23
DEFAULT_VERSION = 3.22
FPS = 20.0
MAX_BONES = {"m2ex": 96, "rex": 96, "original": 64}
CLASS_NAMES = {0: "animation", 1: "rigid mesh", 2: "flexi mesh", 3: "weighted mesh", 4: "unused", 5: "materials",
               6: "camera", 7: "lights", 8: "animated mesh", 9: "scene", 10: "bezier", 11: "bezier spline",
               12: "morph mesh", 13: "export record"}
ANIM_CLASS, SCENE_CLASS = 0, 9


class CasError(ValueError):
    pass


# ---------------------------------------------------------------------------
# the data

@dataclass
class Node:
    name: str
    parent: int
    rkeys: List[Quat] = field(default_factory=list)
    tkeys: List[Vec] = field(default_factory=list)
    base_pose: Vec = (0.0, 0.0, 0.0)
    flags: bytes = b"\0\0\0\0"          # look at camera + three unused flags
    props: bytes = b""                  # the exporter's property text, as stored (with its NUL)
    raw_name: Optional[bytes] = None    # the name as stored (kept for an exact rewrite)
    offsets: Tuple[int, int] = (0, 0)   # stored offsets (the loader ignores them)


@dataclass
class Chunk:
    cls: int
    raw: bytes                          # the whole chunk, size and class included (empty before 2.16 headers)


@dataclass
class CasAnim:
    version: float
    nodes: List[Node]
    times: List[float]
    scene_start: float = 0.0
    scene_end: float = 0.0
    chunks: List[Chunk] = field(default_factory=list)   # in file order; the animation chunk is cls 0 with raw b""
    version_raw: bytes = b""
    scene_raw: bytes = b""
    source: str = ""
    warnings: List[str] = field(default_factory=list)
    anim_chunks: int = 1
    _orig: bytes = b""

    # -- what it is -------------------------------------------------------
    @property
    def num_keys(self) -> int:
        return len(self.times)

    @property
    def bones(self) -> List[Node]:
        """The nodes the engine uses: all but the scene root."""
        return self.nodes[1:]

    @property
    def length_seconds(self) -> float:
        """How long the engine plays it: (keys - 1) frames at 20 a second."""
        return max(self.num_keys - 1, 0) / FPS

    def bone_names(self) -> List[str]:
        return [n.name for n in self.bones]

    def hierarchy(self) -> List[Tuple[str, int]]:
        return [(n.name, n.parent) for n in self.nodes]

    def copy(self) -> "CasAnim":
        import copy
        c = copy.deepcopy(self)
        c._orig = b""
        return c


# ---------------------------------------------------------------------------
# reading

class _R:
    def __init__(self, data: bytes, pos: int = 0, end: Optional[int] = None):
        self.d, self.p, self.end = data, pos, len(data) if end is None else end

    def take(self, n: int) -> bytes:
        if n < 0 or self.p + n > self.end:
            raise CasError(f"the file ends early (wanted {n} bytes at {self.p}, {self.end - self.p} left)")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def f(self) -> float:
        return struct.unpack("<f", self.take(4))[0]

    def i(self) -> int:
        return struct.unpack("<i", self.take(4))[0]

    def u(self) -> int:
        return struct.unpack("<I", self.take(4))[0]


def _read_anim(r: _R, version: float) -> Tuple[List[Node], List[float]]:
    n = struct.unpack("<H", r.take(2))[0] if version >= 3.045 else r.take(1)[0]
    parents = [r.i() for _ in range(n)]
    nkeys = r.i()
    if nkeys < 0 or nkeys > 100000:
        raise CasError(f"{nkeys} keys: not an animation the loader can read")
    if version < 2.16:
        r.take(2)
    times = list(struct.unpack(f"<{nkeys}f", r.take(4 * nkeys))) if nkeys else []
    nodes: List[Node] = []
    counts = []
    for k in range(n):
        raw_name = b""
        if version >= 2.13:
            ln = r.i()
            if ln < 0 or ln >= 256:
                raise CasError(f"node {k}: a name {ln} bytes long (the loader takes up to 255)")
            raw_name = r.take(ln)
        nr, nt = r.i(), r.i()
        if nr < 0 or nt < 0 or nr > 100000 or nt > 100000:
            raise CasError(f"node {k}: {nr} rotation and {nt} translation keys")
        offs = (r.i(), r.i())
        flags = r.take(4) if version >= 2.11 else b"\0\0\0\0"
        props = b""
        if version >= 3.13:
            ln = r.i()
            if ln < 0 or ln > r.end - r.p:
                raise CasError(f"node {k}: a property text {ln} bytes long")
            props = r.take(ln) if ln else b""
        name = raw_name.split(b"\0", 1)[0].decode("latin-1")
        nodes.append(Node(name, parents[k], flags=flags, props=props, raw_name=raw_name, offsets=offs))
        counts.append((nr, nt))
    for node, (nr, _nt) in zip(nodes, counts):
        node.rkeys = [tuple(struct.unpack("<4f", r.take(16))) for _ in range(nr)]
    for node, (_nr, nt) in zip(nodes, counts):
        node.tkeys = [tuple(struct.unpack("<3f", r.take(12))) for _ in range(nt)]
    for node in nodes:
        node.base_pose = tuple(struct.unpack("<3f", r.take(12)))
    return nodes, times


def parse(data: bytes, source: str = "") -> CasAnim:
    if len(data) < 8:
        raise CasError("too short for a .cas file")
    r = _R(data)
    version_raw = r.take(4)
    version = round(struct.unpack("<f", version_raw)[0], 4)
    if not (0.5 < version < 20):
        raise CasError(f"version {version}: not a .cas file")
    out = CasAnim(version, [], [], version_raw=version_raw, source=source, _orig=data)
    if version > LOADER_MAX_VERSION + 1e-4:
        out.warnings.append(f"Version {version} is newer than the engine's loader takes ({LOADER_MAX_VERSION}): the "
                            "game refuses this file.")
    # scene
    s0 = r.p
    if version >= 2.16:
        r.u()
        cls = r.i()
        if cls != SCENE_CLASS:
            raise CasError(f"the file doesn't start with a scene chunk (class {cls}); is it a .cas file?")
    out.scene_start, out.scene_end = r.f(), r.f()
    for _ in range(2):               # background colour keys, ambient light keys
        nk = r.i()
        if nk < 0 or nk > 100000:
            raise CasError("bad scene chunk")
        r.take(7 * nk)
    out.scene_raw = data[s0:r.p]
    found = 0
    while r.p < len(data):
        start = r.p
        size = None
        if version >= 2.16:
            if len(data) - r.p < 8:
                out.warnings.append(f"{len(data) - r.p} stray bytes at the end of the file.")
                out.chunks.append(Chunk(-1, data[r.p:]))
                break
            size = r.u()
        cls = r.i()
        end = start + size if size else len(data)
        if size is not None and (size < 8 or end > len(data)):
            raise CasError(f"chunk at byte {start} claims {size} bytes; the file has {len(data) - start} left")
        if cls == ANIM_CLASS:
            nodes, times = _read_anim(_R(data, r.p, end if size else len(data)), version)
            found += 1
            out.nodes, out.times = nodes, times
            out.chunks = [c for c in out.chunks if c.cls != ANIM_CLASS]  # the loader keeps the last one
            out.chunks.append(Chunk(ANIM_CLASS, b""))
            if size is None:
                break
            # what the loader would read must fill the chunk (else it logs "out of sync")
            used = _anim_size(nodes, times, version)
            if used != size - 8:
                out.warnings.append(f"The animation chunk is {size - 8} bytes but its contents take {used}: the "
                                    "game logs 'out of sync' for this file (a bad export or a cut-off file).")
        else:
            if size is None:
                out.chunks.append(Chunk(cls, data[start:]))
                break
            out.chunks.append(Chunk(cls, data[start:end]))
        r.p = end
    out.anim_chunks = found
    if not found:
        raise CasError("no animation in this .cas file (it holds " +
                       (", ".join(CLASS_NAMES.get(c.cls, str(c.cls)) for c in out.chunks) or "only a scene") + ")")
    if found > 1:
        out.warnings.append(f"{found} animations in one file: the engine keeps only the last.")
    return out


def read(path) -> CasAnim:
    p = Path(path)
    try:
        data = p.read_bytes()
    except OSError as e:
        raise CasError(f"{p}: {e}") from e
    return parse(data, str(p))


# ---------------------------------------------------------------------------
# writing

def _name_bytes(n: Node) -> bytes:
    if n.raw_name is not None and n.raw_name.split(b"\0", 1)[0].decode("latin-1") == n.name:
        return n.raw_name
    return n.name.encode("latin-1", "replace") + b"\0"


def _anim_size(nodes: List[Node], times: List[float], version: float) -> int:
    size = (2 if version >= 3.045 else 1) + 4 * len(nodes) + 4 + (2 if version < 2.16 else 0) + 4 * len(times)
    for n in nodes:
        if version >= 2.13:
            size += 4 + len(_name_bytes(n))
        size += 16 + (4 if version >= 2.11 else 0)
        if version >= 3.13:
            size += 4 + len(n.props)
        size += 16 * len(n.rkeys) + 12 * len(n.tkeys) + 12
    return size


def _anim_bytes(a: CasAnim) -> bytes:
    v = a.version
    out = bytearray()
    out += struct.pack("<H", len(a.nodes)) if v >= 3.045 else bytes([len(a.nodes)])
    out += b"".join(struct.pack("<i", n.parent) for n in a.nodes)
    out += struct.pack("<i", len(a.times))
    if v < 2.16:
        out += b"\0\0"
    out += struct.pack(f"<{len(a.times)}f", *a.times)
    roff = toff = 0
    for n in a.nodes:
        if v >= 2.13:
            nb = _name_bytes(n)
            out += struct.pack("<i", len(nb)) + nb
        out += struct.pack("<ii", len(n.rkeys), len(n.tkeys))
        out += struct.pack("<ii", *(n.offsets if n.offsets != (0, 0) else (roff, toff)))
        roff += len(n.rkeys)
        toff += len(n.tkeys)
        if v >= 2.11:
            out += (n.flags + b"\0\0\0\0")[:4]
        if v >= 3.13:
            out += struct.pack("<i", len(n.props)) + n.props
    for n in a.nodes:
        for q in n.rkeys:
            out += struct.pack("<4f", *q)
    for n in a.nodes:
        for t in n.tkeys:
            out += struct.pack("<3f", *t)
    for n in a.nodes:
        out += struct.pack("<3f", *n.base_pose)
    return bytes(out)


def _scene_bytes(a: CasAnim) -> bytes:
    if a.scene_raw:
        head = 8 if a.version >= 2.16 else 0
        raw = bytearray(a.scene_raw)
        struct.pack_into("<ff", raw, head, a.scene_start, a.scene_end)
        return bytes(raw)
    body = struct.pack("<ffii", a.scene_start, a.scene_end, 0, 0)
    if a.version >= 2.16:
        return struct.pack("<Ii", len(body) + 8, SCENE_CLASS) + body
    return body


def to_bytes(a: CasAnim) -> bytes:
    """The file. Unchanged chunks are copied; the animation chunk and the scene's times are written new."""
    version_raw = a.version_raw if a.version_raw and round(struct.unpack("<f", a.version_raw)[0], 4) == a.version \
        else struct.pack("<f", a.version)
    out = bytearray(version_raw)
    out += _scene_bytes(a)
    chunks = a.chunks or [Chunk(ANIM_CLASS, b"")]
    for c in chunks:
        if c.cls == ANIM_CLASS and not c.raw:
            body = _anim_bytes(a)
            if a.version >= 2.16:
                out += struct.pack("<Ii", len(body) + 8, ANIM_CLASS)
            else:
                out += struct.pack("<i", ANIM_CLASS)
            out += body
        else:
            out += c.raw
    data = bytes(out)
    if a._orig and data != a._orig and _same_as_read(a):
        return a._orig          # nothing changed: keep the file's own bytes (padding, stray bytes)
    return data


def _same_as_read(a: CasAnim) -> bool:
    try:
        b = parse(a._orig)
    except CasError:
        return False
    return (b.times == a.times and b.version == a.version and b.scene_start == a.scene_start
            and b.scene_end == a.scene_end and len(b.nodes) == len(a.nodes)
            and all(x.name == y.name and x.parent == y.parent and x.rkeys == y.rkeys and x.tkeys == y.tkeys
                    and x.base_pose == y.base_pose and x.flags == y.flags and x.props == y.props
                    for x, y in zip(b.nodes, a.nodes)))


def new_anim(names: Sequence[str], parents: Sequence[int], rkeys: Sequence[Sequence[Quat]],
             tkeys: Sequence[Sequence[Vec]], base_poses: Sequence[Vec], frames: int,
             version: float = DEFAULT_VERSION, source: str = "") -> CasAnim:
    """A new animation (nodes given with the scene root first)."""
    nodes = [Node(nm, p, list(r), list(t), tuple(b)) for nm, p, r, t, b in
             zip(names, parents, rkeys, tkeys, base_poses)]
    times = [i / FPS for i in range(frames)]
    return CasAnim(version, nodes, times, 0.0, times[-1] if times else 0.0, [Chunk(ANIM_CLASS, b"")], source=source)


# ---------------------------------------------------------------------------
# what is wrong with it

def problems(a: CasAnim, engine: str = "m2ex") -> List[dict]:
    """What the engine would do with this file that the animator may not want."""
    out = [{"severity": "error" if "refuses" in w else "warning", "message": w} for w in a.warnings]
    n = a.num_keys
    if n == 0:
        out.append({"severity": "error", "message": "The animation has no keys."})
    elif n == 1:
        out.append({"severity": "warning", "message": "The animation has one key: it plays as a still pose."})
    elif n % 2 == 0:
        loop = is_loop(a)
        what = ("M2EX drops the last key (the clip loops: its last pose is its first)" if loop else
                "M2EX repeats the last key (a one-shot clip) and logs 'Duplicating last frame'")
        out.append({"severity": "warning", "code": "even_keys",
                    "message": f"{n} keys, an even number: the engine plays odd ones (it steps two frames at a time). "
                               f"{what}; the original game always dropped it. `make_odd` fixes the file."})
    bones = len(a.bones)
    limit = MAX_BONES.get(engine, 96)
    if bones > limit:
        out.append({"severity": "error", "message": f"{bones} bones: the engine takes up to {limit}."})
    elif bones > MAX_BONES["original"]:
        out.append({"severity": "note", "message": f"{bones} bones: more than the original game's 64 (M2EX and REX "
                                                   "take 96)."})
    for k, node in enumerate(a.nodes):
        for what, keys in (("rotation", node.rkeys), ("translation", node.tkeys)):
            if len(keys) not in (0, n) and not (k == 0):
                sev = "error" if len(keys) < n else "warning"
                out.append({"severity": sev, "message": f"Bone '{node.name}' has {len(keys)} {what} key(s) for "
                                                        f"{n} frames: the engine reads one per frame"
                                                        + (" (past the end of its keys)." if len(keys) < n else ".")})
        for q in node.rkeys[:1]:
            m = math.sqrt(sum(x * x for x in q))
            if abs(m - 1) > 0.01:
                out.append({"severity": "warning", "message": f"Bone '{node.name}': its rotations aren't unit "
                                                              f"quaternions (length {m:.3f}); `normalise` fixes it."})
                break
        if any(not math.isfinite(x) for q in node.rkeys for x in q) or \
                any(not math.isfinite(x) for t in node.tkeys for x in t):
            out.append({"severity": "error", "message": f"Bone '{node.name}' has keys that aren't numbers."})
    if n > 1:
        steps = [b - a_ for a_, b in zip(a.times, a.times[1:])]
        if any(s <= 0 for s in steps):
            out.append({"severity": "warning", "message": "The time codes don't rise from key to key."})
        elif max(abs(s - 1 / FPS) for s in steps) > 0.002:
            out.append({"severity": "note", "message": f"The keys aren't 1/20 s apart (first gap {steps[0]:.4f} s). The "
                                                       "engine ignores the times and plays one key per 1/20 s; "
                                                       "`times` rewrites them."})
    seen = {}
    for node in a.bones:
        if node.name in seen:
            out.append({"severity": "warning", "message": f"Two bones are called '{node.name}'."})
            break
        seen[node.name] = 1
    for k, node in enumerate(a.nodes):
        if node.parent >= k and k > 0:
            out.append({"severity": "warning", "message": f"Bone '{node.name}' names a parent after itself: the "
                                                          "loader doesn't attach it."})
    return out


def is_loop(a: CasAnim) -> bool:
    """The engine's test: every bone with a full track has the same rotation first and last."""
    n = a.num_keys
    if n < 3:
        return False
    compared = False
    for node in a.nodes[1:]:
        if len(node.rkeys) < n:
            continue
        compared = True
        q0, q1 = node.rkeys[0], node.rkeys[n - 1]
        if abs(sum(x * y for x, y in zip(q0, q1))) < 0.99999:
            return False
    return compared


def info(a: CasAnim, engine: str = "m2ex") -> dict:
    moved = [n.name for n in a.bones if len(n.tkeys) > 0]
    return {"file": a.source, "version": a.version, "keys": a.num_keys, "frames_played": _played(a),
            "seconds": round(a.length_seconds, 3), "bones": len(a.bones), "loops": is_loop(a),
            "bones_with_translation": moved,
            "root": a.nodes[1].name if len(a.nodes) > 1 else None,
            "chunks": [CLASS_NAMES.get(c.cls, str(c.cls)) for c in a.chunks],
            "root_travel": _travel(a), "problems": problems(a, engine)}


def _played(a: CasAnim) -> int:
    n = a.num_keys
    if n >= 2 and n % 2 == 0:
        return n - 1 if is_loop(a) else n + 1
    return n


def _travel(a: CasAnim) -> Optional[List[float]]:
    if len(a.nodes) < 2 or not a.nodes[1].tkeys:
        return None
    t0, t1 = a.nodes[1].tkeys[0], a.nodes[1].tkeys[-1]
    return [round(t1[i] - t0[i], 4) for i in range(3)]


def hierarchy_differences(a: CasAnim, b: CasAnim, limit: int = 20) -> List[str]:
    """How two animations' bones differ: what keeps them from sharing a skeleton."""
    out = []
    if len(a.nodes) != len(b.nodes):
        out.append(f"{len(a.bones)} bones against {len(b.bones)}")
    for k, (x, y) in enumerate(zip(a.nodes, b.nodes)):
        if k == 0:
            continue
        if x.name.lower() != y.name.lower():
            out.append(f"bone {k}: '{x.name}' against '{y.name}'")
        elif x.parent != y.parent:
            out.append(f"bone {k} '{x.name}': parent {x.parent} against {y.parent}")
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# maths

def _norm(q: Quat) -> Quat:
    m = math.sqrt(sum(x * x for x in q)) or 1.0
    return tuple(x / m for x in q)


def slerp(q0: Quat, q1: Quat, t: float) -> Quat:
    d = sum(x * y for x, y in zip(q0, q1))
    if d < 0:
        q1, d = tuple(-x for x in q1), -d
    if d > 0.9995:
        return _norm(tuple(a + t * (b - a) for a, b in zip(q0, q1)))
    th = math.acos(max(-1.0, min(1.0, d)))
    s = math.sin(th)
    w0, w1 = math.sin((1 - t) * th) / s, math.sin(t * th) / s
    return tuple(w0 * a + w1 * b for a, b in zip(q0, q1))


def lerp(v0: Vec, v1: Vec, t: float) -> Vec:
    return tuple(a + t * (b - a) for a, b in zip(v0, v1))


def qmul(a: Quat, b: Quat) -> Quat:
    ai, aj, ak, aw = a
    bi, bj, bk, bw = b
    return (aw * bi + ai * bw + aj * bk - ak * bj,
            aw * bj - ai * bk + aj * bw + ak * bi,
            aw * bk + ai * bj - aj * bi + ak * bw,
            aw * bw - ai * bi - aj * bj - ak * bk)


def qrotate(q: Quat, v: Vec) -> Vec:
    """v turned by q, with the engine's quaternion-to-matrix convention."""
    i, j, k, w = q
    x, y, z = v
    m00, m11, m22 = 1 - 2 * (j * j + k * k), 1 - 2 * (i * i + k * k), 1 - 2 * (i * i + j * j)
    m10, m01 = 2 * (i * j + w * k), 2 * (i * j - w * k)
    m20, m02 = 2 * (i * k - w * j), 2 * (i * k + w * j)
    m21, m12 = 2 * (j * k + w * i), 2 * (j * k - w * i)
    return (m00 * x + m01 * y + m02 * z, m10 * x + m11 * y + m12 * z, m20 * x + m21 * y + m22 * z)


def _sample(keys: list, f: float, fn):
    if not keys:
        return None
    if len(keys) == 1 or f <= 0:
        return keys[0]
    if f >= len(keys) - 1:
        return keys[-1]
    i = int(f)
    return fn(keys[i], keys[i + 1], f - i)


def pose(a: CasAnim, frame: float) -> List[dict]:
    """Every node's place in the world at a frame (fractions blend between keys), built up the
    hierarchy as the engine does: rotation, then translation key plus base pose, under the parent."""
    world_q: List[Quat] = []
    world_t: List[Vec] = []
    out = []
    for k, n in enumerate(a.nodes):
        q = _sample(n.rkeys, frame, slerp) or (0.0, 0.0, 0.0, 1.0)
        t = _sample(n.tkeys, frame, lerp) or (0.0, 0.0, 0.0)
        local_t = tuple(x + y for x, y in zip(t, n.base_pose))
        p = n.parent
        if 0 <= p < k:
            wq = qmul(world_q[p], q)
            r = qrotate(world_q[p], local_t)
            wt = tuple(a_ + b for a_, b in zip(world_t[p], r))
        else:
            wq, wt = q, local_t
        world_q.append(wq)
        world_t.append(wt)
        out.append({"node": k, "name": n.name, "parent": p, "position": [round(x, 5) for x in wt]})
    return out


# ---------------------------------------------------------------------------
# changes: each returns a new animation and a sentence on what changed

def _resample_track(keys: list, n_old: int, n_new: int, fn) -> list:
    if len(keys) != n_old or n_old < 2:
        return list(keys)
    out = []
    for i in range(n_new):
        f = i * (n_old - 1) / (n_new - 1) if n_new > 1 else 0.0
        out.append(_sample(keys, f, fn))
    return out


def resample(a: CasAnim, keys: int) -> Tuple[CasAnim, str]:
    """Stretch or squeeze to a number of keys (rotations blended along the shortest arc)."""
    if keys < 2:
        raise CasError("an animation needs at least 2 keys")
    if a.num_keys < 2:
        raise CasError("a one-key animation can't be retimed")
    b = a.copy()
    old = a.num_keys
    for n in b.nodes:
        n.rkeys = _resample_track(n.rkeys, old, keys, slerp)
        n.tkeys = _resample_track(n.tkeys, old, keys, lerp)
    _retime(b, keys)
    return b, f"{old} keys to {keys} ({old / FPS - 1 / FPS:.2f} s to {(keys - 1) / FPS:.2f} s at 20 a second)"


def _retime(b: CasAnim, keys: int) -> None:
    b.times = [i / FPS for i in range(keys)]
    b.scene_start = 0.0
    b.scene_end = b.times[-1]


def speed(a: CasAnim, factor: float, odd: bool = True) -> Tuple[CasAnim, str]:
    """Play faster (factor > 1) or slower: the number of keys becomes (keys - 1) / factor + 1, odd by default."""
    if factor <= 0:
        raise CasError("the speed factor must be above 0")
    keys = max(2, int(round((a.num_keys - 1) / factor)) + 1)
    if odd and keys % 2 == 0:
        keys += 1
    b, said = resample(a, keys)
    return b, f"speed x{factor:g}: {said}"


def duration(a: CasAnim, seconds: float, odd: bool = True) -> Tuple[CasAnim, str]:
    keys = max(2, int(round(seconds * FPS)) + 1)
    if odd and keys % 2 == 0:
        keys += 1
    return resample(a, keys)


def trim(a: CasAnim, first: int, last: int) -> Tuple[CasAnim, str]:
    n = a.num_keys
    if first < 0:
        first += n
    if last < 0:
        last += n
    if not (0 <= first < last < n):
        raise CasError(f"keys {first} to {last} aren't inside 0 to {n - 1}")
    b = a.copy()
    for node in b.nodes:
        if len(node.rkeys) == n:
            node.rkeys = node.rkeys[first:last + 1]
        if len(node.tkeys) == n:
            node.tkeys = node.tkeys[first:last + 1]
    _retime(b, last - first + 1)
    return b, f"kept keys {first} to {last} ({last - first + 1} of {n})"


def reverse(a: CasAnim) -> Tuple[CasAnim, str]:
    b = a.copy()
    n = a.num_keys
    for node in b.nodes:
        if len(node.rkeys) == n:
            node.rkeys = node.rkeys[::-1]
        if len(node.tkeys) == n:
            node.tkeys = node.tkeys[::-1]
    return b, f"played backwards ({n} keys)"


def make_odd(a: CasAnim, how: str = "auto") -> Tuple[CasAnim, str]:
    """An odd number of keys, as the engine would make it (auto), or by dropping or repeating the last key."""
    n = a.num_keys
    if n % 2 == 1 or n < 2:
        return a.copy(), f"already {n} keys"
    if how == "auto":
        how = "drop" if is_loop(a) else "repeat"
    b = a.copy()
    for node in b.nodes:
        if how == "drop":
            if len(node.rkeys) == n:
                node.rkeys = node.rkeys[:-1]
            if len(node.tkeys) == n:
                node.tkeys = node.tkeys[:-1]
        elif how == "repeat":
            if len(node.rkeys) == n:
                node.rkeys = node.rkeys + [node.rkeys[-1]]
            if len(node.tkeys) == n:
                node.tkeys = node.tkeys + [node.tkeys[-1]]
        else:
            raise CasError("how is auto, drop or repeat")
    _retime(b, n - 1 if how == "drop" else n + 1)
    return b, f"{n} keys to {b.num_keys} ({'dropped' if how == 'drop' else 'repeated'} the last key)"


def close_loop(a: CasAnim) -> Tuple[CasAnim, str]:
    """Make the last pose the first one, so a cycle (walk, run, idle) joins without a jump."""
    n = a.num_keys
    if n < 3:
        raise CasError("too short to loop")
    b = a.copy()
    for k, node in enumerate(b.nodes):
        if len(node.rkeys) == n:
            node.rkeys[-1] = node.rkeys[0]
        if len(node.tkeys) == n and k != 1:
            node.tkeys[-1] = node.tkeys[0]
    return b, "set the last pose to the first (the root bone's travel is kept)"


def scale(a: CasAnim, factor: float) -> Tuple[CasAnim, str]:
    """Scale every translation and base pose (a bigger or smaller body moving the same way)."""
    b = a.copy()
    for node in b.nodes:
        node.tkeys = [tuple(x * factor for x in t) for t in node.tkeys]
        node.base_pose = tuple(x * factor for x in node.base_pose)
    return b, f"translations scaled x{factor:g}"


def travel(a: CasAnim, factor: float) -> Tuple[CasAnim, str]:
    """Scale how far the root bone moves across the ground (x and z), leaving its height and every other bone."""
    if len(a.nodes) < 2 or not a.nodes[1].tkeys:
        raise CasError("the root bone has no translation keys: the clip doesn't travel")
    b = a.copy()
    root = b.nodes[1]
    x0, _y0, z0 = root.tkeys[0]
    root.tkeys = [(x0 + (x - x0) * factor, y, z0 + (z - z0) * factor) for x, y, z in root.tkeys]
    return b, f"ground travel x{factor:g}"


def normalise(a: CasAnim) -> Tuple[CasAnim, str]:
    b = a.copy()
    fixed = 0
    for node in b.nodes:
        new = [_norm(q) for q in node.rkeys]
        if new != node.rkeys:
            fixed += 1
        node.rkeys = new
    return b, f"rotations of {fixed} bone(s) made unit length"


def times(a: CasAnim) -> Tuple[CasAnim, str]:
    b = a.copy()
    _retime(b, a.num_keys)
    return b, "time codes rewritten 1/20 s apart"


def _subtree(a: CasAnim, root: int) -> List[int]:
    out = [root]
    for k, n in enumerate(a.nodes):
        if k > root and n.parent in out:
            out.append(k)
    return out


def bone_index(a: CasAnim, name: str) -> int:
    for k, n in enumerate(a.nodes):
        if n.name.lower() == name.lower():
            return k
    raise CasError(f"no bone called '{name}' (bones: {', '.join(a.bone_names()[:12])}...)")


def graft(a: CasAnim, other: CasAnim, bone: str) -> Tuple[CasAnim, str]:
    """Take one bone and everything under it (an arm, the upper body) from another clip of the same
    skeleton, stretched to this clip's length."""
    diff = hierarchy_differences(a, other)
    if diff:
        raise CasError("the two clips don't have the same bones: " + "; ".join(diff[:4]))
    k = bone_index(a, bone)
    keys = a.num_keys
    src = other if other.num_keys == keys else resample(other, keys)[0]
    b = a.copy()
    moved = _subtree(a, k)
    for i in moved:
        if len(b.nodes[i].rkeys) == keys and len(src.nodes[i].rkeys) == keys:
            b.nodes[i].rkeys = list(src.nodes[i].rkeys)
        if i != 1 and len(src.nodes[i].tkeys) == keys:
            b.nodes[i].tkeys = list(src.nodes[i].tkeys)
    return b, f"'{a.nodes[k].name}' and the {len(moved) - 1} bone(s) under it taken from {Path(other.source).name or 'the other clip'}"


def join(a: CasAnim, other: CasAnim, blend: int = 0) -> Tuple[CasAnim, str]:
    """Play one clip after the other (same bones), with an optional blend of a few keys between them."""
    diff = hierarchy_differences(a, other)
    if diff:
        raise CasError("the two clips don't have the same bones: " + "; ".join(diff[:4]))
    n1, n2 = a.num_keys, other.num_keys
    b = a.copy()
    for k, (x, y) in enumerate(zip(b.nodes, other.nodes)):
        if len(x.rkeys) == n1 and len(y.rkeys) == n2:
            tail = list(y.rkeys[1:])
            for i in range(min(blend, len(tail))):
                tail[i] = slerp(x.rkeys[-1], tail[i], (i + 1) / (blend + 1))
            x.rkeys = x.rkeys + tail
        elif len(x.rkeys) == n1:
            x.rkeys = x.rkeys + [x.rkeys[-1]] * (n2 - 1)
        if len(x.tkeys) == n1 and len(y.tkeys) == n2:
            if k == 1:      # the root keeps travelling from where the first clip ended
                off = tuple(e - s for e, s in zip(x.tkeys[-1], y.tkeys[0]))
                off = (off[0], 0.0, off[2])
                tail = [tuple(v + o for v, o in zip(t, off)) for t in y.tkeys[1:]]
            else:
                tail = list(y.tkeys[1:])
            for i in range(min(blend, len(tail))):
                tail[i] = lerp(x.tkeys[-1], tail[i], (i + 1) / (blend + 1))
            x.tkeys = x.tkeys + tail
        elif len(x.tkeys) == n1:
            x.tkeys = x.tkeys + [x.tkeys[-1]] * (n2 - 1)
    _retime(b, n1 + n2 - 1)
    return b, f"{n1} + {n2} keys joined into {n1 + n2 - 1}"


OPS = {
    "speed": ("factor", "Play faster or slower: keys become (keys - 1) / factor + 1, kept odd."),
    "duration": ("seconds", "Stretch or squeeze to a length in seconds (kept odd)."),
    "resample": ("keys", "Stretch or squeeze to an exact number of keys."),
    "trim": ("first, last", "Keep keys first to last (counted from 0; negative counts from the end)."),
    "reverse": ("", "Play backwards."),
    "make_odd": ("how: auto|drop|repeat", "Fix an even number of keys as the engine would, or as asked."),
    "close_loop": ("", "Make the last pose the first, for cycles."),
    "scale": ("factor", "Scale every translation and base pose."),
    "travel": ("factor", "Scale how far the root bone moves across the ground."),
    "normalise": ("", "Make every rotation a unit quaternion."),
    "times": ("", "Rewrite the time codes 1/20 s apart."),
    "graft": ("from, bone", "Take a bone and the bones under it from another clip of the same skeleton."),
    "join": ("with, blend", "Play another clip of the same skeleton after this one."),
}


def apply_op(a: CasAnim, op: dict, read_other=read) -> Tuple[CasAnim, str]:
    kind = op.get("op")
    if kind == "speed":
        return speed(a, float(op["factor"]), bool(op.get("odd", True)))
    if kind == "duration":
        return duration(a, float(op["seconds"]), bool(op.get("odd", True)))
    if kind == "resample":
        return resample(a, int(op["keys"]))
    if kind == "trim":
        return trim(a, int(op["first"]), int(op["last"]))
    if kind == "reverse":
        return reverse(a)
    if kind == "make_odd":
        return make_odd(a, op.get("how", "auto"))
    if kind == "close_loop":
        return close_loop(a)
    if kind == "scale":
        return scale(a, float(op["factor"]))
    if kind == "travel":
        return travel(a, float(op["factor"]))
    if kind == "normalise":
        return normalise(a)
    if kind == "times":
        return times(a)
    if kind == "graft":
        return graft(a, read_other(op["from"]), op["bone"])
    if kind == "join":
        return join(a, read_other(op["with"]), int(op.get("blend", 0)))
    raise CasError(f"no change called '{kind}'; changes: {', '.join(OPS)}")
