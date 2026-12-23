"""The geometry inside a .cas model (campaign map characters, Rome soldiers).

A .cas that is a model rather than a clip carries, besides its animation chunk
(the node hierarchy and its base pose), lists of geometry. TWEX reads them from
the layout the engine's cas loader expects (src/core/cas_loader, read for
facts; no code is copied), to draw the model, and to size, turn, lift or retexture one that stands still:

* rigid (chunk class 1): each object hangs on one node;
* flexi (2): each vertex names its own node;
* weighted (3): each vertex blends a child and a parent node by a weight.

Positions are in their node's space in the bind pose, so a posed vertex is
``W(node) * v`` (rigid, flexi) or the weight's blend of the two nodes' places
(weighted). Per object: a name (and from 3.03 a property text), for rigid
objects a group (from 3.01) and the node, for weighted ones before 3.09 a node,
an origin (from 2.24), vertex and face counts (u16), a textured flag and a
vertex colour flag, then flexi's node per vertex, positions, weighted's weights
(and from 3.09 its parent and child per vertex), normals, faces (three u16),
the material number (from 2.22, before the uvs), uvs when textured, colours,
and the light list (from 2.11). Rigid lists end with selection sets (from
2.21); every list ends with an alpha count.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import struct
from typing import Dict, List, Optional, Sequence, Tuple

from . import cas as cas_mod
from . import mesh as mesh_mod

RIGID, FLEXI, WEIGHTED = 1, 2, 3
KIND = {RIGID: "rigid", FLEXI: "flexi", WEIGHTED: "weighted"}


def _f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


class GeoError(ValueError):
    pass


@dataclass
class GeoObject:
    kind: str
    name: str
    node: int = 0
    vert_node: Optional[List[int]] = None
    positions: List[Tuple[float, float, float]] = field(default_factory=list)
    weights: Optional[List[float]] = None
    parent_h: Optional[List[int]] = None
    child: Optional[List[int]] = None
    faces: List[Tuple[int, int, int]] = field(default_factory=list)
    material: int = 0
    uvs: List[Tuple[float, float]] = field(default_factory=list)
    at: Tuple[int, int, int] = (-1, 0, 0)       # its chunk, and where its positions and normals start in it


class _R:
    def __init__(self, data: bytes, p: int, end: int):
        self.d, self.p, self.end = data, p, end

    def take(self, n: int) -> bytes:
        if n < 0 or self.p + n > self.end:
            raise GeoError(f"a geometry chunk ends early (byte {self.p})")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def u(self, fmt: str):
        v = struct.unpack(fmt, self.take(struct.calcsize(fmt)))
        return v[0] if len(v) == 1 else v

    def many(self, code: str, n: int) -> list:
        return list(struct.unpack(f"<{n}{code}", self.take(struct.calcsize(f"<{n}{code}")))) if n else []

    def lenbytes(self) -> bytes:
        n = self.u("<i")
        if n < 0 or n > (1 << 20):
            raise GeoError(f"bad text length {n} (byte {self.p})")
        return self.take(n)


def _object(r: _R, v: float, cls: int) -> GeoObject:
    name = r.lenbytes().split(b"\0", 1)[0].decode("latin-1")
    if v >= _f32(3.03):
        r.lenbytes()
    o = GeoObject(KIND[cls], name)
    if cls == RIGID:
        if v >= _f32(3.01):
            r.lenbytes()
        o.node = r.u("<i")
    elif cls == WEIGHTED and v < _f32(3.09):
        o.node = r.u("<i")
    if v >= _f32(2.24):
        r.take(28)
    nv, nf = r.u("<HH")
    textured, cverts = r.u("<BB")
    if cls == FLEXI:
        o.vert_node = r.many("i", nv)
    places = r.p
    raw = r.take(12 * nv)
    o.positions = [struct.unpack_from("<3f", raw, 12 * k) for k in range(nv)]
    if cls == WEIGHTED:
        o.weights = r.many("f", nv)
        if v >= _f32(3.09):
            o.parent_h = r.many("i", nv)
            o.child = r.many("i", nv)
    o.at = (-1, places, r.p)
    r.take(12 * nv)                                  # normals
    fr = r.take(6 * nf)
    o.faces = [struct.unpack_from("<3H", fr, 6 * k) for k in range(nf)]
    if v >= _f32(2.22):
        o.material = r.u("<i")
    if textured:
        if v < _f32(2.22):
            o.material = r.u("<i")
        raw = r.take(8 * nv)
        o.uvs = [struct.unpack_from("<2f", raw, 8 * k) for k in range(nv)]
    if cverts:
        r.take(nv * (4 if v >= _f32(3.02) else 3))
    if v >= _f32(2.11):
        if v < _f32(3.17):
            r.u("<B")
        else:
            n = r.u("<i")
            if n < 0 or n > 4096:
                raise GeoError("bad light list")
            r.take(4 * n)
    return o


def objects(a: cas_mod.CasAnim) -> List[GeoObject]:
    """Every geometry object in the file (empty for a plain clip)."""
    v = struct.unpack("<f", a.version_raw)[0] if a.version_raw else _f32(a.version)
    out: List[GeoObject] = []
    if v < _f32(2.13):
        return out
    for k, c in enumerate(a.chunks):
        if c.cls not in KIND or not c.raw:
            continue
        r = _R(c.raw, 8, len(c.raw))
        n = r.u("<i")
        if n < 0 or n > 65535:
            raise GeoError(f"bad object count {n}")
        for _ in range(n):
            out.append(_object(r, v, c.cls))
            out[-1].at = (k, *out[-1].at[1:])
    return out


def summary(a: cas_mod.CasAnim) -> dict:
    try:
        objs = objects(a)
    except GeoError as e:
        return {"objects": [], "problem": str(e)}
    return {"objects": [{"name": o.name, "kind": o.kind, "vertices": len(o.positions), "faces": len(o.faces)}
                        for o in objs]}


def node_worlds(a: cas_mod.CasAnim, frame: float, clip: Optional[cas_mod.CasAnim] = None) -> List[mesh_mod.Mat]:
    """Each node's 3x4 matrix at a frame: the model's own keys, or a clip's keys for the bones it shares
    by name (the model's base pose where the clip has none)."""
    src = clip or a
    by_name = {n.name.lower(): k for k, n in enumerate(src.nodes)}
    mats: List[mesh_mod.Mat] = []
    for k, n in enumerate(a.nodes):
        j = by_name.get(n.name.lower()) if clip is not None else k
        sn = src.nodes[j] if j is not None else None
        q = cas_mod._sample(sn.rkeys, frame, cas_mod.slerp) if sn and sn.rkeys else (0.0, 0.0, 0.0, 1.0)
        t = cas_mod._sample(sn.tkeys, frame, cas_mod.lerp) if sn and sn.tkeys else (0.0, 0.0, 0.0)
        base = sn.base_pose if sn else n.base_pose
        local = mesh_mod.mat_from(q, tuple(x + y for x, y in zip(t, base)))
        p = n.parent
        mats.append(mesh_mod.mat_mul(mats[p], local) if 0 <= p < k else local)
    return mats


def posed(a: cas_mod.CasAnim, frame: float = 0.0, clip: Optional[cas_mod.CasAnim] = None
          ) -> Tuple[List[Tuple[float, float, float]], List[Tuple[int, int, int]]]:
    """The model's vertices placed by the pose, and its triangles (indices into those vertices)."""
    w = node_worlds(a, frame, clip)
    verts: List[Tuple[float, float, float]] = []
    tris: List[Tuple[int, int, int]] = []
    ident = (1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0)

    def m(i: int):
        return w[i] if 0 <= i < len(w) else ident
    for o in objects(a):
        start = len(verts)
        for k, p in enumerate(o.positions):
            if o.kind == "rigid":
                verts.append(mesh_mod.apply(m(o.node), p))
            elif o.kind == "flexi":
                verts.append(mesh_mod.apply(m(o.vert_node[k]), p))
            else:
                if o.child is not None:
                    c, par, wt = o.child[k], o.parent_h[k], o.weights[k]
                    p1, p2 = mesh_mod.apply(m(c), p), mesh_mod.apply(m(par), p)
                    verts.append(tuple(wt * x + (1 - wt) * y for x, y in zip(p1, p2)))
                else:
                    verts.append(mesh_mod.apply(m(o.node), p))
        tris += [(start + a_, start + b, start + c) for a_, b, c in o.faces]
    return verts, tris


# ---------------------------------------------------------------------------
# materials, and a standing model's size, turn and height

MATERIALS = 5


def _materials(a: cas_mod.CasAnim):
    """(chunk number, [(texture name or None, where its text starts, its length with the closing 0, a picture held in the
    file itself as .tga bytes or None)])"""
    for k, c in enumerate(a.chunks):
        if c.cls != MATERIALS or not c.raw:
            continue
        r, out = _R(c.raw, 8, len(c.raw)), []
        n = r.u("<i")
        if not 0 <= n <= 4096:
            raise GeoError(f"bad material count {n}")
        for _ in range(n):
            pics, first = r.u("<i"), None
            if not 0 <= pics <= 4096:
                raise GeoError(f"bad texture count {pics}")
            if pics > 1:
                r.take(8)                                   # when its moving picture starts, and what happens at its end
            for _t in range(pics):
                if pics > 1:
                    r.take(4)
                inside = r.u("<B")
                start = r.p
                stop = c.raw.find(b"\0", start)
                if stop < 0:
                    raise GeoError("a texture name has no end")
                r.take(stop + 1 - start)
                first = first or (c.raw[start:stop].decode("latin-1"), start, stop + 1 - start,
                                  _tga_inside(r) if inside else None)
                if inside and first[1] != start:
                    _tga_inside(r)
            out.append(first or (None, r.p, 0, None))
            r.take(57)                                      # opacity, four colours, sharpness, one-sided
        return k, out
    return None, []


def _tga_inside(r: _R) -> bytes:
    start = r.p
    head = r.take(18)
    if head[1] or head[2] not in (2, 3) or head[16] not in (8, 24, 32):
        raise GeoError("the file holds a picture of a kind TWEX doesn't read")
    w, h = struct.unpack_from("<HH", head, 12)
    r.take(head[0] + w * h * head[16] // 8)
    return r.d[start:r.p]


def pictures_inside(a: cas_mod.CasAnim) -> Dict[int, bytes]:
    """Material number -> the .tga the model file itself holds for it."""
    return {k: m[3] for k, m in enumerate(_materials(a)[1]) if m[3] is not None}


def materials(a: cas_mod.CasAnim) -> List[Optional[str]]:
    """The first texture of every material, as the file names it: from the model's own folder."""
    return [m[0] for m in _materials(a)[1]]


def retexture(a: cas_mod.CasAnim, names: Dict[int, str]) -> None:
    """Give materials (by number) another texture name."""
    k, have = _materials(a)
    if k is None:
        raise GeoError("the model has no materials")
    raw = bytearray(a.chunks[k].raw)
    for i in sorted(names, reverse=True):
        if not 0 <= i < len(have) or have[i][0] is None:
            raise GeoError(f"material {i} has no texture to replace")
        _old, start, n, held = have[i]
        if held is not None:
            raise GeoError(f"material {i} has its picture inside the model file, which TWEX doesn't replace")
        raw[start:start + n] = names[i].encode("latin-1") + b"\0"
    struct.pack_into("<I", raw, 0, len(raw))
    a.chunks[k] = cas_mod.Chunk(MATERIALS, bytes(raw))
    a._orig = b""


def place(a: cas_mod.CasAnim, size: float = 1.0, turn: float = 0.0, lift: float = 0.0) -> None:
    """Size a standing model, turn it (degrees, seen from above, clockwise) and lift it, by moving its vertices."""
    import math
    if any(n.rkeys or n.tkeys for n in a.nodes):
        raise GeoError("the model moves by itself, so TWEX doesn't change its size, turn or height")
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    worlds = node_worlds(a, 0.0)
    raws: Dict[int, bytearray] = {}
    for o in objects(a):
        if o.kind != "rigid":
            raise GeoError("the model has skinned parts, so TWEX doesn't change its size, turn or height")
        raw = raws.setdefault(o.at[0], bytearray(a.chunks[o.at[0]].raw))
        w = worlds[o.node] if 0 <= o.node < len(worlds) else (1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0)
        off = (w[3], w[7], w[11])                           # with no keys a node only moves its parts
        for k, p in enumerate(o.positions):
            x, y, z = (size * (p[i] + off[i]) for i in range(3))
            x, z = c * x + s * z, c * z - s * x
            struct.pack_into("<3f", raw, o.at[1] + 12 * k, x - off[0], y + lift - off[1], z - off[2])
            x, y, z = struct.unpack_from("<3f", raw, o.at[2] + 12 * k)
            struct.pack_into("<3f", raw, o.at[2] + 12 * k, c * x + s * z, y, c * z - s * x)
    for k, raw in raws.items():
        a.chunks[k] = cas_mod.Chunk(a.chunks[k].cls, bytes(raw))
    a._orig = b""


def make_chunk(objs: Sequence[GeoObject], cls: int = FLEXI, version: float = 3.22) -> cas_mod.Chunk:
    """A geometry chunk for these objects (no uvs, no colours) - for tests and examples."""
    v = _f32(version)
    body = bytearray(struct.pack("<i", len(objs)))
    for o in objs:
        nm = o.name.encode("latin-1") + b"\0"
        body += struct.pack("<i", len(nm)) + nm
        if v >= _f32(3.03):
            body += struct.pack("<i", 0)
        if cls == RIGID:
            if v >= _f32(3.01):
                body += struct.pack("<i", 0)
            body += struct.pack("<i", o.node)
        elif cls == WEIGHTED and v < _f32(3.09):
            body += struct.pack("<i", o.node)
        if v >= _f32(2.24):
            body += struct.pack("<7f", 0, 0, 0, 1, 0, 0, 0)
        nv = len(o.positions)
        body += struct.pack("<HHBB", nv, len(o.faces), 0, 0)
        if cls == FLEXI:
            body += struct.pack(f"<{nv}i", *(o.vert_node or [o.node] * nv))
        body += b"".join(struct.pack("<3f", *p) for p in o.positions)
        if cls == WEIGHTED:
            body += struct.pack(f"<{nv}f", *(o.weights or [1.0] * nv))
            if v >= _f32(3.09):
                body += struct.pack(f"<{nv}i", *(o.parent_h or [o.node] * nv))
                body += struct.pack(f"<{nv}i", *(o.child or [o.node] * nv))
        body += struct.pack(f"<{3 * nv}f", *([0.0, 1.0, 0.0] * nv))
        body += b"".join(struct.pack("<3H", *f) for f in o.faces)
        if v >= _f32(2.22):
            body += struct.pack("<i", 0)
        if v >= _f32(2.11):
            body += struct.pack("<B", 0) if v < _f32(3.17) else struct.pack("<i", 0)
    if cls == RIGID and v >= _f32(2.21):
        body += struct.pack("<H", 0)
    body += struct.pack("<i", 0)
    return cas_mod.Chunk(cls, struct.pack("<Ii", len(body) + 8, cls) + bytes(body))
