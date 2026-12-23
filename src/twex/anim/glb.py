"""Reading a .glb (binary glTF 2.0) as parts for TWEX's own viewer: shapes, places and pictures, no animation.

Written for TWEX from the public glTF 2.0 specification.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import struct
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from ..texture.fmt import TextureError
from .view3d import Part, decoded, picture

KINDS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read(b: bytes) -> Tuple[dict, bytes]:
    if len(b) < 20 or b[:4] != b"glTF" or struct.unpack_from("<I", b, 4)[0] != 2:
        raise ValueError("it isn't a glTF 2.0 .glb")
    at, js, blob = 12, None, b""
    while at + 8 <= len(b):
        n, kind = struct.unpack_from("<I4s", b, at)
        chunk = b[at + 8:at + 8 + n]
        if kind == b"JSON" and js is None:
            js = json.loads(chunk)
        elif kind == b"BIN\0" and not blob:
            blob = chunk
        at += 8 + n
    if js is None:
        raise ValueError("the .glb has no description")
    return js, blob


def _array(j: dict, blob: bytes, k: int) -> np.ndarray:
    a = j["accessors"][k]
    kind, n, count = np.dtype(KINDS[a["componentType"]]), SIZES[a["type"]], a["count"]
    if "bufferView" not in a:
        return np.zeros((count, n), np.float32)
    v = j["bufferViews"][a["bufferView"]]
    start, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or kind.itemsize * n
    out = np.ndarray((count, n), kind, blob, start, (step, kind.itemsize))
    if a.get("normalized") and kind.kind in "iu":
        out = np.maximum(out / np.iinfo(kind).max, -1.0)
    return out


def _place(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    m = np.eye(4)
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(node.get("scale", (1, 1, 1)))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def beside(glb: Path, *folders: Path) -> Callable[[str], Optional[np.ndarray]]:
    """Finds a picture by its name, next to the .glb or in the folders, whatever its ending."""
    have: Dict[str, Path] = {}
    for f in (glb.parent, *folders):
        for p in sorted(f.rglob("*")) if f.is_dir() else ():
            if p.suffix.lower() in (".texture", ".dds", ".tga", ".png", ".jpg"):
                have.setdefault(p.name.lower().split(".")[0], p)

    def find(name: str) -> Optional[np.ndarray]:
        stem = name.lower().replace("\\", "/").rsplit("/", 1)[-1].split(".")[0]
        if stem.endswith("_water"):                                    # its picture is only the ripples
            return np.array([[(74, 104, 118, 255)]], np.uint8)
        for want in (stem, re.sub(r"_(dds|tga|png|texture)(_[a-z]+)?$", "", stem)):      # IWTE's names: x_dds, x_dds_alpha
            if want in have:
                return picture(have[want])
        return None
    return find


def parts(b: bytes, find: Callable[[str], Optional[np.ndarray]] = lambda _n: None) -> Tuple[List[Part], List[str]]:
    """(one part for each material, the materials whose picture wasn't found). Shapes without a material, such as the boxes
    around a building, are left out when others have one."""
    j, blob = read(b)
    nodes, gathered = j.get("nodes", []), {}
    todo = [(k, np.eye(4)) for k in (j["scenes"][j.get("scene", 0)].get("nodes", []) if j.get("scenes") else range(len(nodes)))]
    while todo:
        k, above = todo.pop()
        m = above @ _place(nodes[k])
        todo += [(c, m) for c in nodes[k].get("children", ())]
        if "mesh" not in nodes[k]:
            continue
        for p in j["meshes"][nodes[k]["mesh"]]["primitives"]:
            if p.get("mode", 4) != 4 or "POSITION" not in p["attributes"]:
                continue
            v = _array(j, blob, p["attributes"]["POSITION"]) @ m[:3, :3].T + m[:3, 3]
            uv = _array(j, blob, p["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in p["attributes"] else np.zeros((len(v), 2))
            t = (_array(j, blob, p["indices"]).reshape(-1) if "indices" in p else np.arange(len(v))).astype(int)
            gathered.setdefault(p.get("material"), []).append((v, uv, t[:len(t) // 3 * 3].reshape(-1, 3)))
    if len(gathered) > 1:
        gathered.pop(None, None)
    out, unseen = [], []
    for mat, shapes in sorted(gathered.items(), key=lambda x: -1 if x[0] is None else x[0]):
        at, vs, us, ts = 0, [], [], []
        for v, uv, t in shapes:
            vs.append(v)
            us.append(uv)
            ts.append(t + at)
            at += len(v)
        pic = None
        if mat is not None:
            pic = _picture(j, blob, j["materials"][mat], find)
            if pic is None:
                unseen.append(j["materials"][mat].get("name", f"material {mat}"))
        v, t = np.concatenate(vs) * (1.0, 1.0, -1.0), np.concatenate(ts)      # glTF is right-handed, the viewer left-handed
        out.append(Part(v, np.concatenate(us).astype(float), t[:, ::-1], np.zeros(len(t), int), [pic]))
    if not out:
        raise ValueError("there are no shapes in the .glb")
    return out, unseen


def _picture(j: dict, blob: bytes, mat: dict, find) -> Optional[np.ndarray]:
    ref = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
    names = [mat.get("name", "")]
    if ref is not None:
        im = j["images"][j["textures"][ref["index"]]["source"]]
        if "bufferView" in im:
            v = j["bufferViews"][im["bufferView"]]
            return decoded(blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])
        names = [im.get("uri", ""), im.get("name", "")] + names
    for n in names:
        if n:
            try:
                pic = find(n)
            except (OSError, ValueError, TextureError):
                pic = None
            if pic is not None:
                return pic
    return None
