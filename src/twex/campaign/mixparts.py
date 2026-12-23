"""A new battle model from the parts of several: this body, that helmet, another one's shield.

The parts keep their own pictures: the sources' sheets are stacked into one sheet a side, and each part's texture
coordinates are moved to its band. Medieval II's .mesh models only, and only models with the same bones. A part can also come
from a Milkshape file (.ms3d) with the game's bones: it is turned into the same kind of mesh first.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Needs NumPy and Pillow. Written for TWEX.
"""
from __future__ import annotations

from array import array
from dataclasses import replace
import io
from pathlib import Path
import re
import struct
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..anim import mesh as mm
from ..texture import fmt
from .models import Library, _pick

NOT_READY = ("Not proven game-ready: TWEX checked the files, but nobody has seen this model in a battle. Seams at neck, wrists and waist may show. Look at it in "
             "a custom battle before you release it.")
MAX_SIDE = 4096


# ---------------------------------------------------------------------------
# the mesh

def _array(s: mm.Stream) -> np.ndarray:
    n = {"2f": 2, "3f": 3, "C32": 1}[s.kind]
    return np.frombuffer(s.data, dtype=np.uint32 if s.kind == "C32" else np.float32).reshape(-1, n)


def body_bones(m: mm.Mesh) -> Dict[int, str]:
    """number -> name of the bones of the body; what is held has numbers and names of its own"""
    return {s: n.lower() for n, s in m.bonemap if not re.search("weapon|shield|bow|sling|bolt", n, re.I)}


def join(sources: Sequence[Tuple[mm.MeshList, Sequence[Tuple[mm.Variation, str, str]], int]], bands: int) -> mm.MeshList:
    """One mesh list from (mesh list, [(variation, its group, its name in the result)], the band its pictures are in)."""
    base = sources[0][0]
    first = base.meshes[0]
    out = mm.Mesh(sphere=first.sphere, bonemap=list(first.bonemap))
    kinds = [(k, s.semantic, s.name) for k in ("2f", "3f", "C32") for s in first.streams[k]]
    columns: Dict[Tuple[str, int], List[np.ndarray]] = {(k, sem): [] for k, sem, _n in kinds}
    count, bones = 0, body_bones(first)
    for ml, parts, band in sources:
        m = ml.meshes[0]
        other = body_bones(m)
        wrong = [f"{other[k]} for {v}" for k, v in bones.items() if k in other and other[k] != v]
        if wrong:
            raise ValueError(f"the models have different skeletons ({wrong[0]}), so their parts can't be joined")
        if not parts:
            continue
        used = np.unique(np.concatenate([np.array(v.tris, dtype=np.int64) for v, _g, _n in parts]))
        if len(used) and used[-1] >= m.num_vertices:
            raise ValueError("a part names vertices its model doesn't have")
        new = np.zeros(m.num_vertices, np.int64)
        new[used] = np.arange(len(used)) + count
        # what is held: the same name keeps its number, a new name gets the next one
        have, slot = {n.lower(): s for n, s in out.bonemap}, np.arange(256, dtype=np.uint32)
        for s in sorted({s for _n, s in m.bonemap if s not in bones and 0 <= s < 256}):
            names = [n for n, k in m.bonemap if k == s]
            to = next((have[n.lower()] for n in names if n.lower() in have), None)
            if to is None:
                to = max(have.values(), default=-1) + 1
                out.bonemap += [(n, to) for n in names]
                have.update({n.lower(): to for n in names})
            slot[s] = to
        for k, sem, _n in kinds:
            s = m.stream(sem, (k,))
            if s is None:
                if sem in (mm.POSITION, mm.BLEND_INDICES, mm.BLEND_WEIGHTS, mm.TEXCOORD0, mm.NORMAL):
                    raise ValueError(f"a source model has no {mm.SEMANTIC_NAMES[sem]}")
                a = np.zeros((len(used), {"2f": 2, "3f": 3, "C32": 1}[k]), np.uint32 if k == "C32" else np.float32)
            else:
                a = _array(s)[used].copy()
            if sem == mm.BLEND_INDICES:
                a = (a & 0xFF0000FF) | slot[(a >> 16) & 255] << 16 | slot[(a >> 8) & 255] << 8
            if sem == mm.TEXCOORD0 and bands > 1:
                v = a[:, 1]
                a[:, 1] = (np.where((v < 0) | (v > 1), v - np.floor(v), v) + band) / bands
            columns[k, sem].append(a)
        count += len(used)
        for v, g, n in parts:
            out.variations.append(mm.Variation(g, n, array("H", new[np.array(v.tris, dtype=np.int64)].astype(np.uint16).tobytes())
                                               if count <= 65535 else array("H"), v.optional))
    if count > 65535:
        raise ValueError(f"the parts have {count:,} vertices together; a model file holds 65,535")
    out.num_vertices = count
    for k, sem, name in kinds:
        data = np.concatenate(columns[k, sem]).astype(np.uint32 if k == "C32" else np.float32)
        out.streams[k].append(mm.Stream(k, sem, array("I" if k == "C32" else "f", data.tobytes()), name))
    p = _array(out.stream(mm.POSITION, ("3f",)))
    mid = (p.min(0) + p.max(0)) / 2
    out.sphere = (*map(float, mid), float(np.linalg.norm(p - mid, axis=1).max()))
    return mm.MeshList([out], list(base.materials), out.sphere, tracked=base.tracked)


# ---------------------------------------------------------------------------
# a Milkshape file as one more source

def _packed(v: np.ndarray) -> np.ndarray:
    """directions as the .mesh keeps them: x, y, z in a byte each"""
    b = np.clip(np.rint((v + 1) * 127.5), 0, 255).astype(np.uint32)
    return (b[:, 0] << 16 | b[:, 1] << 8 | b[:, 2]).reshape(-1, 1)


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def from_ms3d(o, like: mm.MeshList) -> mm.MeshList:
    """The parts of a .ms3d (twex.anim.ms3d) as a mesh with like's streams and bone numbers. Milkshape's x runs the other
    way; each triangle's corners have their own normals and texture coordinates, so points are split where these differ."""
    base = like.meshes[0]
    if not o.joints:
        raise ValueError("the .ms3d has no bones; its points must be hung on the game's bones (bone_head and so on)")
    have = {n.lower(): s for n, s in base.bonemap}
    slots, bonemap = [], list(base.bonemap)
    for j in o.joints:
        low = j.name.lower()
        if low not in have:
            have[low] = max(have.values(), default=-1) + 1
            bonemap.append((j.name, have[low]))
        slots.append(have[low])
    used = {b for t in o.triangles for v in t[0] for b, _w in o.weights[v]}
    known = body_bones(base)
    if used and max(used) >= len(slots):
        raise ValueError("the .ms3d hangs points on a bone it doesn't have")
    lost = sorted(o.joints[b].name for b in used if slots[b] not in known
                  and not re.search("weapon|shield|bow|sling|bolt", o.joints[b].name, re.I))
    if lost:
        raise ValueError(f"the .ms3d hangs points on {', '.join(lost[:6])}, which this model doesn't have")
    spell = {v.group.lower(): v.group for v in base.variations}
    first_like: Dict[tuple, int] = {}
    same = [first_like.setdefault((*p, *w), k) for k, (p, w) in enumerate(zip(o.vertices, o.weights))]
    corners: Dict[tuple, int] = {}
    variations: Dict[Tuple[str, str], list] = {}
    for g in o.groups:
        name = g.name or "part"
        group = next((spell[s] for s in sorted(spell, key=len, reverse=True) if re.match(re.escape(s) + r"(?![a-z])", name, re.I)), name)
        tris = variations.setdefault((group, name), [])
        for t in g.triangles:
            vs, n, s, w = o.triangles[t]
            if any(not o.weights[v] for v in vs):
                raise ValueError(f"the part {name} has points that hang on no bone")
            for k in (0, 2, 1):                                         # mirrored, so the other way round
                key = (same[vs[k]], *(round(x, 4) for x in n[3 * k:3 * k + 3]), round(s[k], 6), round(w[k], 6))
                tris.append(corners.setdefault(key, len(corners)))
    if not corners:
        raise ValueError("the .ms3d has no triangles")
    c = np.array(list(corners), np.float64)
    p = np.array([o.vertices[int(i)] for i in c[:, 0]]) * (-1, 1, 1)
    n, uv = _unit(c[:, 1:4] * (-1, 1, 1)), c[:, 4:6]
    tri = np.concatenate([np.array(t, np.int64) for t in variations.values()]).reshape(-1, 3)
    e1, e2 = p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]]
    d1, d2 = uv[tri[:, 1]] - uv[tri[:, 0]], uv[tri[:, 2]] - uv[tri[:, 0]]
    turn = np.sign(d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1])[:, None]
    along = [np.zeros_like(p), np.zeros_like(p)]
    for way, d in zip(along, ((e1 * d2[:, 1:] - e2 * d1[:, 1:]) * -turn, (e2 * d1[:, :1] - e1 * d2[:, :1]) * -turn)):
        for k in range(3):
            np.add.at(way, tri[:, k], _unit(d))
    first, second, share = np.zeros(len(p), np.uint32), np.zeros(len(p), np.uint32), np.ones((len(p), 2))
    for k, i in enumerate(c[:, 0]):
        ws = sorted(o.weights[int(i)], key=lambda x: -x[1])[:2]           # the game's men have two bones a point at most
        first[k], share[k, 1] = slots[ws[0][0]], 0
        if len(ws) > 1:
            second[k], share[k] = slots[ws[1][0]], np.array([ws[0][1], ws[1][1]]) / (ws[0][1] + ws[1][1])
    made = {mm.POSITION: p, mm.TEXCOORD0: uv, mm.NORMAL: _packed(n), mm.TANGENT: _packed(_unit(along[0])),
            mm.BINORMAL: _packed(_unit(along[1])), mm.BLEND_WEIGHTS: share, mm.BLEND_INDICES: (first << 16 | second << 8).reshape(-1, 1)}
    if len(p) > 65535:
        raise ValueError(f"the .ms3d has {len(p):,} points; a model file holds 65,535")
    out = mm.Mesh(num_vertices=len(p), bonemap=bonemap)
    for k in ("2f", "3f", "C32"):
        for s in base.streams[k]:
            if s.semantic in made and made[s.semantic].shape[1] == {"2f": 2, "3f": 3, "C32": 1}[k]:
                a = made[s.semantic].astype(np.uint32 if k == "C32" else np.float32)
                out.streams[k].append(mm.Stream(k, s.semantic, array("I" if k == "C32" else "f", a.tobytes()), s.name))
    out.variations = [mm.Variation(g, v, array("H", t)) for (g, v), t in variations.items() if t]
    mid = (p.min(0) + p.max(0)) / 2
    out.sphere = (*map(float, mid), float(np.linalg.norm(p - mid, axis=1).max()))
    return mm.MeshList([out], list(like.materials), out.sphere)


def _beside(path: Path, names: Sequence[str]) -> str:
    there = {p.name.lower(): p for p in path.parent.iterdir()}
    for n in names:
        stem = re.sub(r"(\.(dds|tga|png|bmp|jpg|jpeg|texture))+$", "", re.split(r"[\\/]", n)[-1], flags=re.I).lower()
        for e in ("", ".texture", ".dds", ".tga", ".tga.dds", ".tga.texture", ".png", ".jpg", ".bmp"):
            p = there.get((stem + e) if e else re.split(r"[\\/]", n)[-1].lower())
            if stem and p and p.is_file():
                return str(p)
    return ""


def ms3d_model(lib: Library, path: str, base, skin: str = ""):
    """(the .ms3d as a battle model drawn from memory, its picture, its normal map or "")"""
    from ..anim import ms3d
    from .models import Worn
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"{path} isn't there")
    o = ms3d.read(p.read_bytes())
    lib._mesh[path] = from_ms3d(o, lib.mesh(base.lods[0][0]))
    pic = skin or _beside(p, [m[1] for m in o.materials if m[1]] + [p.stem])
    if not pic or not Path(pic).is_file():
        raise ValueError(f"{p.name} needs its picture: put {next((m[1] for m in o.materials if m[1]), p.stem + '.dds')} beside it, or name one")
    stem = re.sub(r"(\.(dds|tga|png|bmp|jpg|jpeg|texture))+$", "", Path(pic).name, flags=re.I)
    bump = _beside(Path(pic), [stem + e for e in ("_normal", "_norm", "norm", "_n", "_bump")])
    return Worn(path, [(path, base.lods[0][1])], {"": pic}, {"": pic} if base.attach else {}, list(base.stands)), pic, bump


# ---------------------------------------------------------------------------
# pictures

def stack(pics: Sequence[Optional[np.ndarray]]) -> np.ndarray:
    """The pictures under each other, all at the size of the largest, in a sheet whose sides are powers of two."""
    from PIL import Image
    have = [p for p in pics if p is not None]
    if not have:
        raise ValueError("none of the pictures is there")
    w, h = max(p.shape[1] for p in have), max(p.shape[0] for p in have)
    while h * len(pics) > MAX_SIDE:
        w, h = max(w // 2, 4), max(h // 2, 4)
    out = np.zeros((h * len(pics), w, 4), np.uint8)
    for k, p in enumerate(pics):
        if p is None:
            out[k * h:(k + 1) * h] = np.median(have[0].reshape(-1, 4)[::97], axis=0)
        elif p.shape[:2] == (h, w):
            out[k * h:(k + 1) * h] = p
        else:                                                   # each channel alone: a normal map keeps one in its alpha
            out[k * h:(k + 1) * h] = np.stack([np.asarray(Image.fromarray(p[..., c]).resize((w, h), Image.LANCZOS))
                                               for c in range(4)], -1)
    return out


def dds(pic: np.ndarray, kind: str = "DXT5") -> bytes:
    """A block-compressed DDS with all its smaller sizes."""
    from PIL import Image
    h, w = pic.shape[:2]
    levels, a = [], pic.astype(np.float32)
    while True:
        lh, lw = a.shape[:2]
        block = np.pad(a, ((0, -lh % 4), (0, -lw % 4), (0, 0)), "edge")
        b = io.BytesIO()
        Image.fromarray(np.clip(block + 0.5, 0, 255).astype(np.uint8)).save(b, "DDS", pixel_format=kind)
        levels.append(b.getvalue()[128:])
        if lh == lw == 1:
            break
        if lh > 1:
            a = (a[0::2] + a[1::2]) / 2
        if lw > 1:
            a = (a[:, 0::2] + a[:, 1::2]) / 2
    head = struct.pack("<4s7I", b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000, h, w, len(levels[0]), 0, len(levels))
    head += bytes(44) + struct.pack("<2I4s5I", 32, 0x4, kind.encode(), 0, 0, 0, 0, 0) + struct.pack("<5I", 0x401008, 0, 0, 0, 0)
    return head + b"".join(levels)


# ---------------------------------------------------------------------------
# the recipe

def is_ms3d(name: str) -> bool:
    return name.lower().endswith(".ms3d")


def parts_of(lib: Library, name: str, base: str = "") -> Dict[str, List[str]]:
    from ..anim.view3d import groups
    if is_ms3d(name):
        from ..anim import ms3d
        if not Path(name).is_file():
            raise ValueError(f"{name} isn't there")
        return groups(from_ms3d(ms3d.read(Path(name).read_bytes()), lib.mesh(_model(lib, base).lods[0][0])).meshes[0])
    w = _model(lib, name)
    return groups(lib.mesh(w.lods[0][0]).meshes[0])


def _model(lib: Library, name: str):
    from .models import look_up
    w, _u = look_up(lib, name)
    if not w.lods:
        raise ValueError(f"{w.name} names no model file")
    if not isinstance(lib.mesh(w.lods[0][0]), mm.MeshList):
        raise ValueError("parts are mixed from Medieval II's .mesh models; this one is a .cas")
    return w


def _sorted_out(lib: Library, base, take: Dict[str, List[str]], brought: Dict[str, tuple] = {}):
    """The sources, base first, as [(model, wanted groups)], and which groups the base gives up."""
    from ..anim.view3d import groups
    others, gone, who = [], set(), {}
    for name, gs in take.items():
        w = brought[name][0] if name in brought else _model(lib, name)
        have = {g.lower(): g for g in groups(lib.mesh(w.lods[0][0]).meshes[0])}
        want = []
        for g in gs:
            if g.lower() not in have:
                raise ValueError(f"{w.name} has no part {g}; it has {', '.join(have.values())}")
            if g.lower() in who:
                raise ValueError(f"{g} is taken from both {who[g.lower()]} and {w.name}")
            who[g.lower()] = w.name
            want.append(g.lower())
            gone.add(g.lower())
        if want:
            others.append((w, want))
    return others, gone


def build(lib: Library, name: str, base: str, take: Dict[str, List[str]], factions: Optional[List[str]] = None,
          weapons_from: str = "", drop: Sequence[str] = (), folder: str = "", skin: str = ""):
    """({path under data: bytes}, the new model for battle_models.modeldb, facts about it, warnings).

    take: {model: [parts]}, put in place of the base's parts of that name, or added; a model can be the path of a .ms3d, with
    its picture beside it or in skin. weapons_from: the model whose
    skeletons and way of fighting the new one gets; the base unless given. Drawn from memory with Library.part."""
    from ..anim import view3d as v3
    from ..studio.formats.modeldb import ModelDb, TextureSet
    if not re.fullmatch(r"[A-Za-z0-9_]{1,60}", name):
        raise ValueError("a model's name has letters, numbers and _ only")
    b = _model(lib, base)
    brought = {n: ms3d_model(lib, n, b, skin) for n in take if is_ms3d(n)}
    others, gone = _sorted_out(lib, b, take, brought)
    groups_there = {g.lower() for g in v3.groups(lib.mesh(b.lods[0][0]).meshes[0])}
    for d in drop:
        if d.lower() not in groups_there:
            raise ValueError(f"{b.name} has no part {d}")
    gone |= {d.lower() for d in drop}
    if not others and not drop:
        raise ValueError("name at least one part from another model, or one to leave out")
    for w, _g in others:
        if bool(w.attach) != bool(b.attach):
            raise ValueError(f"{w.name} and {b.name} lay out their pictures differently, so their parts can't share a sheet")
    db = ModelDb.read(lib.m.find("unit_models/battle_models.modeldb"))
    entry = {w.name.lower(): db.get(w.name) for w in [b] + [w for w, _g in others] if w.name not in brought}
    warn: List[str] = []
    for n, (w, pic, bump) in brought.items():
        one = [TextureSet("merc", pic, bump, "")]
        entry[n.lower()] = SimpleNamespace(textures=one, attachments=one)
        short = Path(n).name
        if len(b.lods) > 1:
            warn.append(f"{short} is used at every distance, so far-off men are drawn with all its triangles")
        if not bump:
            warn.append(f"{short} has no normal map beside its picture, so it gets a flat one")
        big, own = lib.mesh(n).meshes[0].sphere[3], lib.mesh(b.lods[0][0]).meshes[0].sphere[3]
        if big > 3 * own:
            warn.append(f"{short} is {big / own:.0f} times the size of {b.name}; check its scale (1 is a metre)")
    models = [b] + [w for w, _g in others]

    # the pictures: one sheet for every different set of source pictures
    def sets(e, which):
        return {t.faction.lower(): t for t in getattr(e, which)}
    kinds = ["textures"] + (["attachments"] if b.attach else [])
    owners = [t.faction for t in entry[b.name.lower()].textures]
    if factions:
        low = {f.lower() for f in factions}
        missing = low - {o.lower() for o in owners}
        if missing:
            raise ValueError(f"{b.name} has no texture for {', '.join(sorted(missing))}")
        owners = [o for o in owners if o.lower() in low]
    bands = 1 if len(models) == 1 else 2 if len(models) == 2 else 4 if len(models) <= 4 else 8
    if len(models) > 8:
        raise ValueError("parts from at most eight models")
    folder = (folder or f"unit_models/_Units/{name}").strip("/")
    files: Dict[str, bytes] = {}
    made: Dict[tuple, str] = {}
    new_sets: Dict[str, List[TextureSet]] = {}
    for which in kinds:
        new_sets[which] = []
        for f in owners:
            src = []
            for w in models:
                t = sets(entry[w.name.lower()], which)
                src.append(t.get(f.lower()) or t.get("merc") or next(iter(t.values()), None))
                if f.lower() not in t and w.name not in brought:
                    warn.append(f"{w.name} has no {'texture' if which == 'textures' else 'attachment texture'} for {f}, so another's is used")
            got = {}
            for attr in ("texture", "normal"):
                key = (attr, *((getattr(s, attr) or "").lower() if s else "" for s in src))
                if key not in made:
                    pics = [lib.picture(getattr(s, attr)) if s and getattr(s, attr) else None for s in src]
                    pics += [None] * (bands - len(pics))
                    tag = "att" if which == "attachments" else "fig"
                    rel = f"{folder}/textures/{name}_{tag}_{sum(1 for k, v in made.items() if k[0] == attr and f'_{tag}_' in v) + 1}{'_normal' if attr == 'normal' else ''}.texture"
                    if attr == "normal" and any(w.name in brought and not brought[w.name][2] for w in models):
                        flat = next((p for p in pics if p is not None), None)
                        flat = None if flat is None else np.full((4, 4, 4), np.median(flat.reshape(-1, 4)[::97], axis=0), np.uint8)
                        pics = [flat if n < len(models) and p is None else p for n, p in enumerate(pics)]
                    sheet = stack(pics)
                    lib._pics[rel] = sheet
                    files[f"data/{rel}"] = fmt.wrap(dds(sheet))
                    made[key] = rel
                got[attr] = made[key]
            own = sets(entry[b.name.lower()], which).get(f.lower())
            new_sets[which].append(TextureSet(f, got["texture"], got["normal"], own.sprite if own else ""))

    # the meshes, a file for every distance
    lods = []
    for k, (rel, dist) in enumerate(b.lods):
        sources = []
        for n, (w, want) in enumerate([(b, None)] + others):
            ml = lib.mesh(w.lods[min(k, len(w.lods) - 1)][0])
            spell = {v.group.lower(): v.group for v in lib.mesh(rel).meshes[0].variations}
            parts = [(v, spell.get(v.group.lower(), v.group), v.name) for v in ml.meshes[0].variations
                     if (v.group.lower() not in gone if want is None else v.group.lower() in want)]
            sources.append((ml, parts, n))
            if want and k == 0:
                uv = _array(ml.meshes[0].stream(mm.TEXCOORD0, ("2f",)))
                t = [np.array(v.tris, dtype=np.int64).reshape(-1, 3) for v, _g, _n in parts]
                v3_ = uv[np.concatenate(t), 1] if t else np.zeros((0, 3))
                if len(v3_) and ((v3_.min(1) < -0.001) & (v3_.max(1) > 0.001) | (v3_.min(1) < 0.999) & (v3_.max(1) > 1.001)).any():
                    warn.append(f"{w.name}: a texture runs over the edge of its picture, so it may look wrong on that part")
        ml = join(sources, bands)
        new = f"{folder}/{name}_lod{k}.mesh"
        lib._mesh[new] = ml
        files[f"data/{new}"] = mm.to_bytes(ml)
        lods.append((new, dist))
    fights = db.get(_model(lib, weapons_from).name) if weapons_from else entry[b.name.lower()]
    held = sorted({g for _w, want in others for g in want if re.match("primary|secondary", g)})
    if held and not weapons_from:
        warn.append(f"the weapons in {', '.join(held)} come from another model, but it still fights like {b.name}; "
                    "name the model to fight like if the weapon is of another kind")
    got_bones = {n.lower() for n, _s in lib._mesh[lods[0][0]].meshes[0].bonemap}
    for mt in fights.mounts:
        for skel in {*mt.weapons, *mt.weapons2}:
            sk = lib.skeletons.get(skel)
            lost = [x.name for x in (sk.bones[1:] if sk else ()) if x.name.lower() not in got_bones]
            if lost:
                warn.append(f"the weapon skeleton {skel} moves {', '.join(lost)}, which no part has")
    new_model = replace(entry[b.name.lower()], name=name, lods=lods, textures=new_sets["textures"],
                        attachments=new_sets.get("attachments", []), mounts=list(fights.mounts))
    m = lib._mesh[lods[0][0]].meshes[0]
    facts = {"model": name, "base": b.name, "from": {Path(w.name).name if w.name in brought else w.name: want for w, want in others}, "vertices": m.num_vertices,
             "parts": v3.groups(m), "factions": len(owners), "pictures": sum(1 for x in files if x.endswith(".texture"))}
    known = {p["message"] for w in models if w.name not in brought for p in mm.problems(lib.mesh(w.lods[0][0]))}        # the sources' own quirks
    warn += [p["message"] for p in mm.problems(lib._mesh[lods[0][0]]) if p["message"] not in known]
    return files, new_model, facts, list(dict.fromkeys(warn))


def worn(model):
    """The new model as Library.part draws it."""
    from .models import Worn
    return Worn(model.name, list(model.lods), {t.faction: t.texture for t in model.textures},
                {t.faction: t.texture for t in model.attachments},
                [(t.kind.lower(), t.skeleton, t.weapons, t.weapons2) for t in model.mounts])
