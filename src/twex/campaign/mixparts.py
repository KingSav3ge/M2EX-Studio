"""A new battle model from the parts of several: this body, that helmet, another one's shield.

The parts keep their own pictures: the sources' sheets are stacked into one sheet a side, and each part's texture
coordinates are moved to its band. Medieval II's .mesh models only, and only models with the same bones.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Needs NumPy and Pillow. Written for TWEX.
"""
from __future__ import annotations

from array import array
from dataclasses import replace
import io
import re
import struct
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..anim import mesh as mm
from ..texture import fmt
from .models import Library, _pick

NOT_READY = ("Not proven game-ready: TWEX checked the files, but nobody has seen this model in a battle. Far away the game "
             "shows a sprite, and that is still the base model's; seams at neck, wrists and waist may show. Look at it in "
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

def parts_of(lib: Library, name: str) -> Dict[str, List[str]]:
    from ..anim.view3d import groups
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


def _sorted_out(lib: Library, base, take: Dict[str, List[str]]):
    """The sources, base first, as [(model, wanted groups)], and which groups the base gives up."""
    from ..anim.view3d import groups
    others, gone, who = [], set(), {}
    for name, gs in take.items():
        w = _model(lib, name)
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
          weapons_from: str = "", drop: Sequence[str] = (), folder: str = ""):
    """({path under data: bytes}, the new model for battle_models.modeldb, facts about it, warnings).

    take: {model: [parts]}, put in place of the base's parts of that name, or added. weapons_from: the model whose
    skeletons and way of fighting the new one gets; the base unless given. Drawn from memory with Library.part."""
    from ..anim import view3d as v3
    from ..studio.formats.modeldb import ModelDb, TextureSet
    if not re.fullmatch(r"[A-Za-z0-9_]{1,60}", name):
        raise ValueError("a model's name has letters, numbers and _ only")
    b = _model(lib, base)
    others, gone = _sorted_out(lib, b, take)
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
    entry = {w.name.lower(): db.get(w.name) for w in [b] + [w for w, _g in others]}
    warn: List[str] = []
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
                if f.lower() not in t:
                    warn.append(f"{w.name} has no {'texture' if which == 'textures' else 'attachment texture'} for {f}, so another's is used")
            got = {}
            for attr in ("texture", "normal"):
                key = (attr, *((getattr(s, attr) or "").lower() if s else "" for s in src))
                if key not in made:
                    pics = [lib.picture(getattr(s, attr)) if s and getattr(s, attr) else None for s in src]
                    pics += [None] * (bands - len(pics))
                    tag = "att" if which == "attachments" else "fig"
                    rel = f"{folder}/textures/{name}_{tag}_{sum(1 for k, v in made.items() if k[0] == attr and f'_{tag}_' in v) + 1}{'_normal' if attr == 'normal' else ''}.texture"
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
    facts = {"model": name, "base": b.name, "from": {w.name: want for w, want in others}, "vertices": m.num_vertices,
             "parts": v3.groups(m), "factions": len(owners), "pictures": sum(1 for x in files if x.endswith(".texture"))}
    known = {p["message"] for w in models for p in mm.problems(lib.mesh(w.lods[0][0]))}        # the sources' own quirks
    warn += [p["message"] for p in mm.problems(lib._mesh[lods[0][0]]) if p["message"] not in known]
    return files, new_model, facts, list(dict.fromkeys(warn))


def worn(model):
    """The new model as Library.part draws it."""
    from .models import Worn
    return Worn(model.name, list(model.lods), {t.faction: t.texture for t in model.textures},
                {t.faction: t.texture for t in model.attachments},
                [(t.kind.lower(), t.skeleton, t.weapons, t.weapons2) for t in model.mounts])
