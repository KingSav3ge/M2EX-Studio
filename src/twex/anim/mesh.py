"""Medieval II battle unit models (.mesh): read, write and pose on a skeleton.

A soldier's model is a ``.mesh`` file: a Boost "binary archive" of the
graphics library's mesh list, the way the M2 tools wrote it in 2006. TWEX
reads the layout from the engine source's own notes and loader (read for facts;
no code is copied):

* the header: u32 22, ``serialization::archive``, library version 3, the sizes
  of int, long, float and double (4, 4, 4, 8) and an i32 1;
* every class gets a number the first time it is met. A plain object writes
  its class's tracking and version bytes the first time only (and a u32 object
  number when the class is tracked); a pointer writes an i16 class number (-1
  for none), the class bytes the first time, and the object's number, or the
  number of one already written;
* a shared pointer is an object holding the pointer and a "shared count",
  whose own pointer to a counted block refers back to the object;
* the mesh list: meshes, materials and a bounding sphere. A mesh: its
  variations (group, name, triangles of three u16, optional flag), the vertex
  count, vertex streams of 2 floats, 3 floats, packed colours and bits, a
  bounding sphere and the bone map (name, palette slot).

The streams that matter for posing: positions (semantic 0), blend weights
(1: w and 1 - w), blend indices (2: a packed colour whose red byte is the main
palette slot and green byte the second), normals (3), the first texture
coordinates (4). The engine skins each vertex with
``w * M[main] + (1 - w) * M[second]``, where a bone's M is its place in the
current pose times the inverse of its place in the skeleton's default pose
(the matrices skeletons.dat keeps). The bone map gives each palette slot the
names of the bones that drive it.

A file read and written back without a change is the same bytes.

Written for this project.
"""
from __future__ import annotations

from array import array
from dataclasses import dataclass, field
import math
from pathlib import Path
import struct
from typing import Callable, Dict, List, Optional, Sequence, Tuple

SIGNATURE = b"serialization::archive"
HEADER = struct.pack("<I", len(SIGNATURE)) + SIGNATURE + bytes((3, 4, 4, 4, 8)) + struct.pack("<i", 1)

POSITION, BLEND_WEIGHTS, BLEND_INDICES, NORMAL, TEXCOORD0 = 0, 1, 2, 3, 4
TANGENT, BINORMAL = 10, 11
SEMANTIC_NAMES = {0: "position", 1: "blend weights", 2: "blend indices", 3: "normal", 4: "texture coordinates",
                  10: "tangent", 11: "binormal"}

# (tracking, version) of the classes the M2 tools wrote; pointer classes are tracked
CLASS_BYTES = {"GenMeshList": (0, 0), "GenMesh": (1, 3), "MeshVariations": (1, 0), "Variation": (1, 3),
               "Material": (1, 4), "Stream2f": (1, 0), "Stream3f": (1, 0), "StreamC32": (1, 0),
               "StreamBool": (1, 0), "TriStreamBool": (1, 0)}
KINDS = ("2f", "3f", "C32", "Bool")
_ELEMENT = {"2f": ("Vector2f", 8, "f"), "3f": ("Vector3f", 12, "f"), "C32": ("Colour32", 4, "I")}


class MeshError(ValueError):
    pass


# ---------------------------------------------------------------------------
# the data

@dataclass
class Stream:
    kind: str                       # 2f, 3f, C32 or Bool
    semantic: int
    data: object                    # array('f') / array('I') / (bits, array('I')) for Bool
    name: str = ""

    def count(self) -> int:
        if self.kind == "Bool":
            return self.data[0]
        return len(self.data) // {"2f": 2, "3f": 3, "C32": 1}[self.kind]


@dataclass
class Variation:
    group: str
    name: str
    tris: array                     # u16, three per triangle
    optional: bool = False
    tri_streams: List[tuple] = field(default_factory=list)   # (semantic, bits, blocks, name)


@dataclass
class Mesh:
    variations: List[Variation] = field(default_factory=list)
    num_vertices: int = 0
    streams: Dict[str, List[Stream]] = field(default_factory=lambda: {k: [] for k in KINDS})
    sphere: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    bonemap: List[Tuple[str, int]] = field(default_factory=list)

    def stream(self, semantic: int, kinds: Sequence[str] = KINDS) -> Optional[Stream]:
        for k in kinds:
            for s in self.streams[k]:
                if s.semantic == semantic:
                    return s
        return None


@dataclass
class Material:
    shader: str = ""
    textures: List[str] = field(default_factory=list)
    zcompare: int = 0
    zwrite: int = 0
    culling: int = 0
    alpha: int = 0
    colours: array = field(default_factory=lambda: array("I"))
    floats: array = field(default_factory=lambda: array("f"))
    texmatrix: array = field(default_factory=lambda: array("f"))
    texmatrix_dims: Tuple[int, int] = (0, 0)


@dataclass
class MeshList:
    meshes: List[Mesh] = field(default_factory=list)
    materials: List[Material] = field(default_factory=list)
    sphere: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    source: str = ""
    tracked: bool = False           # the list itself has an object number, as later tools write it


# ---------------------------------------------------------------------------
# the archive: class numbers and object numbers, the same on both sides

class _Classes:
    def __init__(self):
        self.number: Dict[str, int] = {}
        self.seen: set = set()
        self.objects = 0

    def num(self, key: str) -> int:
        return self.number.setdefault(key, len(self.number))

    def next_object(self) -> int:
        n = self.objects
        self.objects += 1
        return n


class _In:
    def __init__(self, data: bytes):
        self.d, self.p = memoryview(data), 0
        self.cls = _Classes()
        self.objects: Dict[int, object] = {}
        if bytes(self.take(len(HEADER))) != HEADER:
            raise MeshError("not a Medieval II .mesh (no Boost archive header of the 2006 tools)")

    def take(self, n: int):
        if n < 0 or self.p + n > len(self.d):
            raise MeshError(f"the file ends early (at byte {self.p})")
        v = self.d[self.p:self.p + n]
        self.p += n
        return v

    def unpack(self, fmt: str):
        v = struct.unpack(fmt, self.take(struct.calcsize(fmt)))
        return v[0] if len(v) == 1 else v

    def string(self) -> str:
        return bytes(self.take(self.unpack("<I"))).decode("latin-1")

    def _class_bytes(self, key: str, want):
        got = (self.unpack("<B"), self.unpack("<B"))
        if want is not None and got != tuple(want):
            raise MeshError(f"{key}: class bytes {got}, expected {tuple(want)} (byte {self.p})")

    def obj(self, key: str, tracking: int = 0, version: int = 0) -> None:
        self.cls.num(key)
        if key not in self.cls.seen:
            self.cls.seen.add(key)
            self._class_bytes(key, (tracking, version))
        if tracking and self.unpack("<I") != self.cls.next_object():
            raise MeshError(f"{key}: object number out of order (byte {self.p})")

    def pointer(self, key: str):
        n = self.cls.num(key)
        got = self.unpack("<h")
        if got == -1:
            return None
        if got != n:
            raise MeshError(f"{key}: class number {got}, expected {n} (byte {self.p})")
        if key not in self.cls.seen:
            self.cls.seen.add(key)
            self._class_bytes(key, CLASS_BYTES.get(key, (1, 0)))
        oid = self.unpack("<I")
        if oid == self.cls.objects:
            self.cls.next_object()
            return True, oid
        if oid in self.objects:
            return False, oid
        raise MeshError(f"{key}: object {oid} not written yet (byte {self.p})")

    def shared(self, key: str, body: Callable):
        self.obj(f"sp<{key}>")
        self.cls.num(f"spc<{key}>")
        got = self.pointer(key)
        value = None
        if got is not None:
            new, oid = got
            if new:
                value = body(self)
                self.objects[oid] = value
            else:
                value = self.objects[oid]
        self.obj("shared_count")
        got = self.pointer(f"spc<{key}>")
        if got is not None:
            new, oid = got
            self.objects[oid] = None
            if new:
                back = self.pointer(key)
                if back is None or back[0] or self.objects.get(back[1]) is not value:
                    raise MeshError(f"{key}: a shared count that doesn't own its object (byte {self.p})")
        return value

    def vector(self, key: str, item: Callable) -> list:
        self.obj(f"vector<{key}>")
        return [item(self) for _ in range(self.unpack("<I"))]

    def pod(self, key: str, size: int, code: str) -> array:
        self.obj(f"vector<{key}>")
        n = self.unpack("<I")
        a = array(code)
        a.frombytes(bytes(self.take(n * size)))
        return a


class _Out:
    def __init__(self):
        self.b = bytearray(HEADER)
        self.cls = _Classes()
        self.ids: Dict[int, int] = {}

    def pack(self, fmt: str, *v) -> None:
        self.b += struct.pack(fmt, *v)

    def string(self, s: str) -> None:
        raw = s.encode("latin-1", "replace")
        self.pack("<I", len(raw))
        self.b += raw

    def obj(self, key: str, tracking: int = 0, version: int = 0) -> None:
        self.cls.num(key)
        if key not in self.cls.seen:
            self.cls.seen.add(key)
            self.pack("<BB", tracking, version)
        if tracking:
            self.pack("<I", self.cls.next_object())

    def pointer(self, key: str, ident: Optional[int] = None) -> bool:
        self.pack("<h", self.cls.num(key))
        if key not in self.cls.seen:
            self.cls.seen.add(key)
            self.pack("<BB", *CLASS_BYTES.get(key, (1, 0)))
        if ident is not None and ident in self.ids:
            self.pack("<I", self.ids[ident])
            return False
        oid = self.cls.next_object()
        if ident is not None:
            self.ids[ident] = oid
        self.pack("<I", oid)
        return True

    def shared(self, key: str, value, body: Callable) -> None:
        self.obj(f"sp<{key}>")
        self.cls.num(f"spc<{key}>")
        if value is None:
            self.pack("<h", -1)
        elif self.pointer(key, id(value)):
            body(self, value)
        self.obj("shared_count")
        if value is None:
            self.pack("<h", -1)
        elif self.pointer(f"spc<{key}>"):
            self.pointer(key, id(value))

    def vector(self, key: str, items: list, item: Callable) -> None:
        self.obj(f"vector<{key}>")
        self.pack("<I", len(items))
        for it in items:
            item(self, it)

    def pod(self, key: str, data: array, count: int) -> None:
        self.obj(f"vector<{key}>")
        self.pack("<I", count)
        self.b += data.tobytes()


# ---------------------------------------------------------------------------
# reading

def _sphere_in(a: _In):
    a.obj("Sphere3f")
    a.obj("Vector3f")
    return a.unpack("<4f")


def _bits_in(a: _In):
    a.obj("dynamic_bitset")
    bits = a.unpack("<I")
    return bits, a.pod("u32", 4, "I")


def _stream_in(kind: str):
    def fn(a: _In) -> Stream:
        sem = a.unpack("<i")
        if kind == "Bool":
            data = _bits_in(a)
        else:
            key, size, code = _ELEMENT[kind]
            data = a.pod(key, size, code)
        return Stream(kind, sem, data, a.string())
    return fn


def _variation_in(a: _In) -> Variation:
    group, name = a.string(), a.string()
    tris = a.pod("Triangle", 6, "H")
    optional = bool(a.unpack("<B"))

    def tri(b: _In):
        sem = b.unpack("<i")
        bits, blocks = _bits_in(b)
        return (sem, bits, blocks, b.string())
    streams = a.vector("TriStreamBoolPtr", lambda b: b.shared("TriStreamBool", tri))
    return Variation(group, name, tris, optional, streams)


def _mesh_in(a: _In) -> Mesh:
    m = Mesh()
    m.variations = a.shared("MeshVariations",
                            lambda b: b.vector("VariationPtr", lambda c: c.shared("Variation", _variation_in)))
    m.num_vertices = a.unpack("<i")
    for k in KINDS:
        m.streams[k] = a.vector(f"Stream{k}Ptr", lambda b, k=k: b.shared(f"Stream{k}", _stream_in(k)))
    m.sphere = _sphere_in(a)
    a.obj("BoneMap")

    def bone(b: _In):
        b.obj("pair<string,uint>")
        return (b.string(), b.unpack("<I"))
    m.bonemap = a.vector("BoneInfo", bone)
    return m


def _material_in(a: _In) -> Material:
    m = Material(shader=a.string())
    m.textures = [a.string() for _ in range(a.unpack("<I"))]
    m.zcompare, m.zwrite, m.culling = a.unpack("<3i")
    m.alpha = a.unpack("<I")
    m.colours = a.pod("Colour32", 4, "I")
    n = a.unpack("<I")                       # a vector of floats carries no class bytes
    m.floats = array("f")
    m.floats.frombytes(bytes(a.take(4 * n)))
    outer, inner = a.unpack("<I"), 0
    for _ in range(outer):                   # a C array of Vector4f pairs: counts, no class bytes
        inner = a.unpack("<I")
        a.obj("Vector4f")
        m.texmatrix.frombytes(bytes(a.take(16 * inner)))
    m.texmatrix_dims = (outer, inner if outer else 0)
    return m


def parse(data: bytes, source: str = "") -> MeshList:
    a = _In(data)
    out = MeshList(source=source)
    try:
        out.tracked = a.d[a.p:a.p + 2] == b"\x01\x00"
        a.obj("GenMeshList", int(out.tracked), CLASS_BYTES["GenMeshList"][1])
        out.meshes = a.vector("GenMeshPtr", lambda b: b.shared("GenMesh", _mesh_in))
        out.materials = a.vector("MaterialPtr", lambda b: b.shared("Material", _material_in))
        out.sphere = _sphere_in(a)
    except struct.error as e:
        raise MeshError(f"the file ends early: {e}")
    if a.p != len(a.d):
        raise MeshError(f"{len(a.d) - a.p} bytes left after the mesh list")
    return out


def read(path) -> MeshList:
    p = Path(path)
    return parse(p.read_bytes(), str(p))


# ---------------------------------------------------------------------------
# writing

def _sphere_out(o: _Out, s) -> None:
    o.obj("Sphere3f")
    o.obj("Vector3f")
    o.pack("<4f", *s)


def _bits_out(o: _Out, bits: int, blocks: array) -> None:
    o.obj("dynamic_bitset")
    o.pack("<I", bits)
    o.pod("u32", blocks, len(blocks))


def _stream_out(o: _Out, s: Stream) -> None:
    o.pack("<i", s.semantic)
    if s.kind == "Bool":
        _bits_out(o, *s.data)
    else:
        o.pod(_ELEMENT[s.kind][0], s.data, s.count())
    o.string(s.name)


def _variation_out(o: _Out, v: Variation) -> None:
    o.string(v.group)
    o.string(v.name)
    o.pod("Triangle", v.tris, len(v.tris) // 3)
    o.pack("<B", 1 if v.optional else 0)

    def tri(p: _Out, t):
        p.pack("<i", t[0])
        _bits_out(p, t[1], t[2])
        p.string(t[3])
    o.vector("TriStreamBoolPtr", v.tri_streams, lambda p, t: p.shared("TriStreamBool", t, tri))


def _mesh_out(o: _Out, m: Mesh) -> None:
    o.shared("MeshVariations", m.variations,
             lambda p, vs: p.vector("VariationPtr", vs, lambda q, v: q.shared("Variation", v, _variation_out)))
    o.pack("<i", m.num_vertices)
    for k in KINDS:
        o.vector(f"Stream{k}Ptr", m.streams[k], lambda p, s, k=k: p.shared(f"Stream{k}", s, _stream_out))
    _sphere_out(o, m.sphere)
    o.obj("BoneMap")

    def bone(p: _Out, b):
        p.obj("pair<string,uint>")
        p.string(b[0])
        p.pack("<I", b[1])
    o.vector("BoneInfo", m.bonemap, bone)


def _material_out(o: _Out, m: Material) -> None:
    o.string(m.shader)
    o.pack("<I", len(m.textures))
    for t in m.textures:
        o.string(t)
    o.pack("<3i", m.zcompare, m.zwrite, m.culling)
    o.pack("<I", m.alpha)
    o.pod("Colour32", m.colours, len(m.colours))
    o.pack("<I", len(m.floats))
    o.b += m.floats.tobytes()
    outer, inner = m.texmatrix_dims
    o.pack("<I", outer)
    for i in range(outer):
        o.pack("<I", inner)
        o.obj("Vector4f")
        o.b += m.texmatrix[i * inner * 4:(i + 1) * inner * 4].tobytes()


def to_bytes(ml: MeshList) -> bytes:
    o = _Out()
    o.obj("GenMeshList", int(ml.tracked), CLASS_BYTES["GenMeshList"][1])
    o.vector("GenMeshPtr", ml.meshes, lambda p, m: p.shared("GenMesh", m, _mesh_out))
    o.vector("MaterialPtr", ml.materials, lambda p, m: p.shared("Material", m, _material_out))
    _sphere_out(o, ml.sphere)
    return bytes(o.b)


# ---------------------------------------------------------------------------
# what it holds

def slots_of(m: Mesh) -> Tuple[List[int], List[int], List[float]]:
    """Each vertex's main slot, second slot and main weight."""
    bi = m.stream(BLEND_INDICES, ("C32",))
    bw = m.stream(BLEND_WEIGHTS, ("2f",))
    n = m.num_vertices
    main = [((c >> 16) & 255) for c in bi.data] if bi else [0] * n
    second = [((c >> 8) & 255) for c in bi.data] if bi else [0] * n
    weight = [bw.data[2 * i] for i in range(n)] if bw else [1.0] * n
    return main, second, weight


def problems(ml: MeshList, bone_names: Sequence[str] = ()) -> List[dict]:
    out = []
    names = {b.lower() for b in bone_names}
    for k, m in enumerate(ml.meshes):
        for kind in ("2f", "3f", "C32"):
            for s in m.streams[kind]:
                if s.count() != m.num_vertices:
                    out.append({"severity": "error", "code": "mesh.stream_length",
                                "message": f"Mesh {k}: the {SEMANTIC_NAMES.get(s.semantic, s.semantic)} stream has "
                                           f"{s.count()} entries for {m.num_vertices} vertices."})
        for v in m.variations:
            if v.tris and max(v.tris) >= m.num_vertices:
                out.append({"severity": "error", "code": "mesh.triangle_index",
                            "message": f"Mesh {k}, {v.group}/{v.name}: a triangle names a vertex past the "
                                       f"{m.num_vertices} the mesh has."})
        if m.stream(POSITION, ("3f",)) is None:
            out.append({"severity": "error", "code": "mesh.no_positions", "message": f"Mesh {k} has no positions."})
        if m.stream(BLEND_INDICES, ("C32",)) is None:
            continue
        main, second, weight = slots_of(m)
        slots = {i for _, i in m.bonemap}
        used = set(main) | set(second)
        if used - slots:
            out.append({"severity": "error", "code": "mesh.slot_unmapped",
                        "message": f"Mesh {k}: vertices use bone slots {sorted(used - slots)} the bone map doesn't "
                                   "name."})
        if names:
            for s in sorted(used & slots):
                if not any(i == s and n.lower() in names for n, i in m.bonemap):
                    out.append({"severity": "warning", "code": "mesh.slot_no_bone",
                                "message": f"Mesh {k}: bone slot {s} names no bone of this skeleton "
                                           f"({', '.join(n for n, i in m.bonemap if i == s) or 'nothing'}); "
                                           "those vertices won't move."})
        if any(not -1e-4 <= w <= 1.0001 for w in weight):
            out.append({"severity": "warning", "code": "mesh.weight_range",
                        "message": f"Mesh {k}: blend weights outside 0 to 1."})
    return out


def info(ml: MeshList, bone_names: Sequence[str] = ()) -> dict:
    meshes = []
    for m in ml.meshes:
        groups: Dict[str, List[dict]] = {}
        for v in m.variations:
            groups.setdefault(v.group, []).append({"name": v.name, "triangles": len(v.tris) // 3,
                                                   "optional": v.optional})
        meshes.append({"vertices": m.num_vertices,
                       "streams": [f"{SEMANTIC_NAMES.get(s.semantic, s.semantic)} ({k})"
                                   for k in KINDS for s in m.streams[k]],
                       "groups": groups,
                       "bone_map": [{"bone": n, "slot": i} for n, i in m.bonemap],
                       "sphere": [round(x, 4) for x in m.sphere]})
    return {"file": ml.source, "meshes": meshes,
            "materials": [{"shader": mt.shader, "textures": mt.textures} for mt in ml.materials],
            "problems": problems(ml, bone_names)}


def lod_files(stem: str, ranges: int = 4) -> List[str]:
    """The files a model line's path names: path_lod0.mesh onwards, else _high/_med/_low/_lowest."""
    return [f"{stem}_lod{i}.mesh" for i in range(ranges)]


# ---------------------------------------------------------------------------
# posing

Mat = Tuple[float, ...]   # 12 floats, a 3x4 matrix, rows


def mat_from(q, t) -> Mat:
    i, j, k, w = q
    return (1 - 2 * j * j - 2 * k * k, 2 * i * j - 2 * w * k, 2 * i * k + 2 * w * j, t[0],
            2 * i * j + 2 * w * k, 1 - 2 * i * i - 2 * k * k, 2 * j * k - 2 * w * i, t[1],
            2 * i * k - 2 * w * j, 2 * j * k + 2 * w * i, 1 - 2 * i * i - 2 * j * j, t[2])


def mat_mul(a: Mat, b: Mat) -> Mat:
    out = []
    for r in range(3):
        a0, a1, a2, a3 = a[4 * r:4 * r + 4]
        for c in range(4):
            v = a0 * b[c] + a1 * b[4 + c] + a2 * b[8 + c]
            out.append(v + (a3 if c == 3 else 0.0))
    return tuple(out)


def mat_inverse(m: Mat) -> Mat:
    a, b, c, tx, d, e, f, ty, g, h, i, tz = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        return (1.0, 0, 0, -tx, 0, 1.0, 0, -ty, 0, 0, 1.0, -tz)
    inv = ((e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det,
           (f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det,
           (d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det)
    t = (-(inv[0] * tx + inv[1] * ty + inv[2] * tz), -(inv[3] * tx + inv[4] * ty + inv[5] * tz),
         -(inv[6] * tx + inv[7] * ty + inv[8] * tz))
    return (inv[0], inv[1], inv[2], t[0], inv[3], inv[4], inv[5], t[1], inv[6], inv[7], inv[8], t[2])


def apply(m: Mat, v) -> Tuple[float, float, float]:
    return (m[0] * v[0] + m[1] * v[1] + m[2] * v[2] + m[3],
            m[4] * v[0] + m[5] * v[1] + m[6] * v[2] + m[7],
            m[8] * v[0] + m[9] * v[1] + m[10] * v[2] + m[11])


def slot_bones(m: Mesh, bone_names: Sequence[str]) -> Dict[int, int]:
    """Palette slot -> bone index in the skeleton, through the bone map's names (case is ignored)."""
    index = {n.lower(): k for k, n in enumerate(bone_names)}
    out: Dict[int, int] = {}
    for name, slot in m.bonemap:
        b = index.get(name.lower())
        if b is not None and slot not in out:
            out[slot] = b
    return out


def pick_variations(m: Mesh, choice: Optional[Dict[str, int]] = None, weapons: bool = True) -> List[Variation]:
    """One variation of every group, as the soldier renderer draws them (the first unless chosen).
    Weapon groups (primaryactive0, secondaryactive0) only when weapons is true."""
    seen: Dict[str, List[Variation]] = {}
    for v in m.variations:
        seen.setdefault(v.group, []).append(v)
    out = []
    for g, vs in seen.items():
        if not weapons and g.lower() in ("primaryactive0", "secondaryactive0"):
            continue
        k = (choice or {}).get(g, 0)
        out.append(vs[min(max(k, 0), len(vs) - 1)])
    return out


def skin(m: Mesh, bone_names: Sequence[str], world: Sequence[Mat], inverse_bind: Sequence[Mat]) -> List[tuple]:
    """Every vertex of a mesh in the pose: w * M[main] + (1 - w) * M[second], M = world * inverse bind."""
    pos = m.stream(POSITION, ("3f",))
    if pos is None:
        return []
    sb = slot_bones(m, bone_names)
    skin_m = [mat_mul(world[b], inverse_bind[b]) for b in range(min(len(world), len(inverse_bind)))]
    ident = (1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0)
    main, second, weight = slots_of(m)
    out = []
    d = pos.data
    for k in range(m.num_vertices):
        v = (d[3 * k], d[3 * k + 1], d[3 * k + 2])
        b1, b2 = sb.get(main[k]), sb.get(second[k])
        m1 = skin_m[b1] if b1 is not None and b1 < len(skin_m) else ident
        w = weight[k]
        p1 = apply(m1, v)
        if w >= 0.9999 or b2 is None or b2 >= len(skin_m):
            out.append(p1)
            continue
        p2 = apply(skin_m[b2], v)
        out.append(tuple(w * x + (1 - w) * y for x, y in zip(p1, p2)))
    return out


def triangles(m: Mesh, variations: Sequence[Variation]) -> List[Tuple[int, int, int]]:
    out = []
    for v in variations:
        t = v.tris
        out += [(t[3 * i], t[3 * i + 1], t[3 * i + 2]) for i in range(len(t) // 3)]
    return out


def new_mesh(positions: Sequence[Sequence[float]], tris: Sequence[Sequence[int]], bones: Sequence[str],
             main: Sequence[int], second: Optional[Sequence[int]] = None, weight: Optional[Sequence[float]] = None,
             group: str = "body", name: str = "body", texture: str = "") -> MeshList:
    """A small mesh list (one mesh, one material) - for tests and for checking a pipeline end to end."""
    n = len(positions)
    second = second or main
    weight = weight or [1.0] * n
    m = Mesh(num_vertices=n)
    m.streams["3f"].append(Stream("3f", POSITION, array("f", [c for p in positions for c in p])))
    m.streams["2f"].append(Stream("2f", BLEND_WEIGHTS, array("f", [c for w in weight for c in (w, 1 - w)])))
    m.streams["C32"].append(Stream("C32", BLEND_INDICES, array("I", [(a << 16) | (b << 8)
                                                                      for a, b in zip(main, second)])))
    m.variations = [Variation(group, name, array("H", [i for t in tris for i in t]))]
    m.bonemap = [(b, k) for k, b in enumerate(bones)]
    xs = [p[0] for p in positions] or [0.0]
    ys = [p[1] for p in positions] or [0.0]
    zs = [p[2] for p in positions] or [0.0]
    c = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    r = max((math.dist(c, p) for p in positions), default=0.0)
    m.sphere = c + (r,)
    mat = Material(shader="skinned", textures=[texture] if texture else [])
    return MeshList([m], [mat], m.sphere)
