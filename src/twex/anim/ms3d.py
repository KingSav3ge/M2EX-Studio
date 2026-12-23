"""Milkshape 3D's .ms3d files (version 4), read only: vertices, triangles, groups, materials, joints and weights.

From the public description of the format (https://paulbourke.net/dataformats/ms3d).

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import struct
from typing import List, Tuple

MAGIC = b"MS3D000000"


class Ms3dError(ValueError):
    pass


@dataclass
class Group:
    name: str
    triangles: List[int]
    material: int


@dataclass
class Joint:
    name: str
    parent: str
    rotation: Tuple[float, float, float]
    position: Tuple[float, float, float]


@dataclass
class Ms3d:
    vertices: List[Tuple[float, float, float]] = field(default_factory=list)
    weights: List[List[Tuple[int, float]]] = field(default_factory=list)            # (joint, share) for every vertex
    triangles: List[tuple] = field(default_factory=list)            # ((3 vertices), (9 normal numbers), (3 s), (3 t))
    groups: List[Group] = field(default_factory=list)
    materials: List[Tuple[str, str]] = field(default_factory=list)                  # (name, picture)
    joints: List[Joint] = field(default_factory=list)


def _text(b: bytes) -> str:
    return b.split(b"\0")[0].decode("latin-1").strip()


def read(data: bytes) -> Ms3d:
    if data[:10] != MAGIC:
        raise Ms3dError("this isn't a Milkshape 3D file (.ms3d)")
    pos = 10

    def take(fmt: str):
        nonlocal pos
        s = struct.Struct("<" + fmt)
        if pos + s.size > len(data):
            raise Ms3dError("the .ms3d ends too early; it is cut off or damaged")
        got = s.unpack_from(data, pos)
        pos += s.size
        return got

    version, = take("i")
    if version not in (3, 4):
        raise Ms3dError(f"this .ms3d is version {version}; TWEX reads 3 and 4")
    out = Ms3d()
    first = []
    for _ in range(take("H")[0]):
        _flags, x, y, z, bone, _refs = take("B3fbB")
        out.vertices.append((x, y, z))
        first.append(bone)
    for _ in range(take("H")[0]):
        v = take("H3H9f3f3fBB")
        if max(v[1:4]) >= len(out.vertices):
            raise Ms3dError("a triangle names a vertex the .ms3d doesn't have")
        out.triangles.append((v[1:4], v[4:13], v[13:16], v[16:19]))
    for _ in range(take("H")[0]):
        _flags, name, n = take("B32sH")
        tris = list(take(f"{n}H"))
        if tris and max(tris) >= len(out.triangles):
            raise Ms3dError("a group names a triangle the .ms3d doesn't have")
        out.groups.append(Group(_text(name), tris, take("b")[0]))
    for _ in range(take("H")[0]):
        v = take("32s16fffB128s128s")
        out.materials.append((_text(v[0]), _text(v[-2])))
    take("ffi")
    for _ in range(take("H")[0]):
        v = take("B32s32s3f3fHH")
        out.joints.append(Joint(_text(v[1]), _text(v[2]), v[3:6], v[6:9]))
        take(f"{4 * (v[9] + v[10])}f")
    out.weights = [[(b, 1.0)] if b >= 0 else [] for b in first]
    if pos + 4 <= len(data):                            # what later versions added: remarks, then more weights
        _more_weights(data, pos, out, first)
    return out


def _more_weights(data: bytes, pos: int, out: Ms3d, first: List[int]) -> None:
    try:
        sub, = struct.unpack_from("<i", data, pos)
        pos += 4
        if sub != 1:
            return
        for numbered in (True, True, True, False):      # groups, materials, joints, the model
            n, = struct.unpack_from("<I", data, pos)
            pos += 4
            for _ in range(n):
                if numbered:
                    pos += 4
                size, = struct.unpack_from("<i", data, pos)
                pos += 4 + size
        sub, = struct.unpack_from("<i", data, pos)
        pos += 4
        size = {1: 6, 2: 10, 3: 14}.get(sub)
        if size is None or pos + size * len(first) > len(data):
            return
        for k in range(len(first)):
            b1, b2, b3, w0, w1, w2 = struct.unpack_from("<3b3B", data, pos)
            pos += size
            if first[k] < 0 or not (w0 or w1 or w2):
                continue
            shares = [(first[k], w0), (b1, w1), (b2, w2), (b3, 100 - w0 - w1 - w2)]
            got = [(b, w / 100) for b, w in shares if b >= 0 and w > 0]
            total = sum(w for _b, w in got)
            if total:
                out.weights[k] = [(b, w / total) for b, w in got]
    except struct.error:
        return                                          # the first joint of each vertex still counts
