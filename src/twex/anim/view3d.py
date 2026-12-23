"""Battle models as pictures: a .mesh in its textures, posed on its skeleton, drawn with NumPy.

One renderer serves the window, the files and the tests, so it needs no graphics card.

Facts it rests on: a unit's two texture sheets share one set of coordinates, the figure's in the left half (u below 0.5)
and the attachments' in the right; a model without an attachment sheet uses the whole width. Every group shows one of its
variations at a time. The axes are left-handed. The bind pose is the one skeletons.dat keeps, else the first frame of the skeleton's default clip.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from dataclasses import dataclass, field
import io
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import mesh as mesh_mod
from . import pack as pack_mod

#: a soldier's weapon groups: Active in the hand, Passive put away; 0 the plain weapon, 1 the smith's better one
WEAPON = re.compile(r"(primary|secondary)(active|passive)(\d)$", re.I)
SHIELD = re.compile(r"shield(active|passive)(\d)$", re.I)
CHUNK = 3_000_000               # pixels tried at once


@dataclass
class Part:
    """One model ready to draw: places, texture coordinates, triangles and the sheet of each triangle."""
    verts: np.ndarray
    uv: np.ndarray
    tris: np.ndarray
    sheet: np.ndarray           # per triangle: 0 the figure's picture, 1 the attachments'
    pictures: List[Optional[np.ndarray]] = field(default_factory=list)
    body: Optional[np.ndarray] = None       # the vertices to frame: without weapons and shields
    lit: Optional[np.ndarray] = None        # the vertices' normals, when they are known
    cover: Optional[np.ndarray] = None      # per vertex, 0 to 1: how much of what is behind it hides (drawn before it)


# ---------------------------------------------------------------------------
# pictures

def picture(path) -> np.ndarray:
    """A .texture, .dds, .tga or .png as height x width x RGBA."""
    from ..texture import fmt
    data = Path(path).read_bytes()
    if str(path).lower().endswith(".texture"):
        data = fmt.unwrap(data)
    return decoded(data)


def decoded(data: bytes) -> np.ndarray:
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        return np.asarray(im.convert("RGBA"))


# ---------------------------------------------------------------------------
# what is shown

def groups(m: mesh_mod.Mesh) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for v in m.variations:
        out.setdefault(v.group, []).append(v.name)
    return out


def _worn(group: str, weapons: str) -> bool:
    w = WEAPON.match(group)
    if w:
        return w.group(3) == "0" and (w.group(1).lower() == weapons) == (w.group(2).lower() == "active")
    s = SHIELD.match(group)
    return not s or (s.group(2) == "0" and s.group(1).lower() == "active")


def chosen(m: mesh_mod.Mesh, picks: Optional[Dict[str, object]] = None, weapons: str = "primary") -> List[mesh_mod.Variation]:
    """One variation of every group: the first, or the one picks names (its name or number, from 1; "none" hides the
    group). weapons: which are in hand, primary, secondary or none."""
    want = {str(k).lower(): v for k, v in (picks or {}).items()}
    names = {g.lower() for g in groups(m)}
    for g in want:
        if g not in names:
            raise ValueError(f"the model has no part {g}; it has {', '.join(groups(m))}")
    sets: Dict[str, List[mesh_mod.Variation]] = {}
    for v in m.variations:
        sets.setdefault(v.group, []).append(v)
    out = []
    for g, vs in sets.items():
        low = g.lower()
        if low in want:
            w = str(want[low]).strip()
            if w.lower() == "none":
                continue
            hit = next((v for v in vs if v.name.lower() == w.lower()), None)
            if hit is None and w.isdigit() and 1 <= int(w) <= len(vs):
                hit = vs[int(w) - 1]
            if hit is None:
                raise ValueError(f"{g} has no {w}; it has {', '.join(v.name for v in vs)}")
            out.append(hit)
        elif not _worn(low, weapons):
            continue
        else:
            out.append(vs[0])
    return out


# ---------------------------------------------------------------------------
# poses

class Skeletons:
    """The packed skeletons and clips a mod sees, its own first, read once."""

    def __init__(self, data_dirs: Sequence[Path]):
        self.dirs = [Path(d) / "animations" for d in data_dirs if (Path(d) / "animations").is_dir()]
        self._skel: Optional[dict] = None
        self._clips: Dict[Path, tuple] = {}

    def all(self) -> dict:
        if self._skel is None:
            self._skel = {}
            for d in reversed(self.dirs):
                try:
                    self._skel.update(pack_mod.skeletons(d / "skeletons.idx"))
                except (pack_mod.PackError, OSError):
                    continue
        return self._skel

    def get(self, name: str):
        have = self.all()
        return have.get(name) or next((s for k, s in have.items() if k.lower() == name.lower()), None)

    def clip(self, path: str):
        key = path.replace("\\", "/").lower()
        for d in self.dirs:
            if d not in self._clips:
                try:
                    _h, recs, dat = pack_mod.records(d / "pack.idx")
                except (pack_mod.PackError, OSError):
                    self._clips[d] = ({}, b"")
                    continue
                self._clips[d] = ({pack_mod._clip_idx(r.idx)[4].replace("\\", "/").lower(): r for r in recs}, dat)
            recs, dat = self._clips[d]
            if key in recs:
                return pack_mod.read_clip(recs[key], dat)
        return None

    def standing(self, name: str):
        """({bone: number}, 4x4 places of the bones) of a skeleton standing still, or None."""
        sk = self.get(name)
        if sk is None or not sk.bones:
            return None
        by = {e.word.lower(): e for e in sk.slots}
        e = next((by[w] for w in ("stand_a_idle", *STANDS, "default") if w in by), None)
        clip = self.clip(e.path) if e else None
        if clip is None or clip.bones != len(sk.bones):
            return None
        return {b.name.lower(): k for k, b in enumerate(sk.bones)}, _worlds(sk, clip, 0)

    def pose(self, name: str, slot: str = "", at: float = 0.0, weapons: Sequence[str] = ()):
        """(bone names, 4x4 skinning matrices, clip path, root place, the body's own bones) of a skeleton in a slot's clip, at 0 to 1 of its
        length. weapons: skeletons of what is held; their bones go with the hand they start from."""
        sk = self.get(name)
        if sk is None or not sk.bones:
            return None
        by = {e.word.lower(): e for e in sk.slots}
        rest = by.get("default")
        e = by.get(slot.lower()) if slot else next((by[w] for w in STANDS if w in by), rest)
        if e is None:
            raise ValueError(f"skeleton {sk.name} has no slot {slot}")
        clip, base = self.clip(e.path), self.clip(rest.path) if rest else None
        if clip is None or clip.bones != len(sk.bones):
            return None
        if base is None or base.bones != len(sk.bones):
            base = clip
        now = _worlds(sk, clip, round(at * (clip.frames - 1)))
        names, mats = [b.name for b in sk.bones], now @ np.linalg.inv(_worlds(sk, base, 0))
        low, more = [n.lower() for n in names], {}
        for w in weapons:
            ws = self.get(w)
            if ws is not None and ws.bones and ws.bones[0].name.lower() in low:
                for b in ws.bones[1:]:
                    more.setdefault(b.name.lower(), low.index(ws.bones[0].name.lower()))
        for b, hand in HELD.items():
            if hand in low and not any(k in more for k in SAME[b]):
                more.setdefault(b, low.index(hand))
        add = {k: v for k, v in more.items() if k not in low}
        return names + list(add), np.concatenate([mats, mats[list(add.values())]]) if add else mats, e.path, now[0, :3, 3], len(names)


#: the hand a weapon or shield is in when no weapon skeleton says
HELD = {"bone_weapon01": "bone_rhand", "bone_weapon": "bone_rhand", "bone_weapon02": "bone_rhand",
        "bone_shield01": "bone_lhand", "bone_shield": "bone_lhand"}
SAME = {k: [x for x in HELD if x[:8] == k[:8]] for k in HELD}
STANDS = ("ready", "stand_a_idle", "stand_a", "stand_b_idle", "stand_idle", "stand")


def _worlds(sk, c, frame: int) -> np.ndarray:
    moving = {b: col for col, b in enumerate(c.moving_bones())}
    out = np.zeros((c.bones, 4, 4))
    stride = max(c.moving, 1)
    for b, bone in enumerate(sk.bones):
        q = c.rkeys[frame * c.bones + b]
        t = c.root_offsets[frame] if b == 0 else c.tkeys[frame * stride + moving[b]] if b in moving else bone.base_pose
        m = np.eye(4)
        m[:3, :] = np.array(mesh_mod.mat_from(q, t)).reshape(3, 4)
        out[b] = out[bone.parent] @ m if 0 <= bone.parent < b else m
    return out


def part(ml: mesh_mod.MeshList, figure: Optional[np.ndarray], attach: Optional[np.ndarray], pose=None,
         picks: Optional[Dict[str, object]] = None, weapons: str = "primary", move=(0.0, 0.0, 0.0)) -> Part:
    """A model with its pictures and its pose (Skeletons.pose), moved by a distance."""
    m = ml.meshes[0]
    p, t = m.stream(mesh_mod.POSITION, ("3f",)), m.stream(mesh_mod.TEXCOORD0, ("2f",))
    if p is None:
        raise ValueError("the model has no places for its vertices")
    v = np.array(p.data, dtype=float).reshape(-1, 3)
    uv = np.array(t.data, dtype=float).reshape(-1, 2) if t else np.zeros((len(v), 2))
    if pose is not None:
        names = {n.lower(): k for k, n in enumerate(pose[0])}
        mats = np.concatenate([pose[1], np.eye(4)[None]])           # the last for slots that name no bone
        slots = np.full(256, len(pose[0]))
        slots[:pose[4]] = np.arange(pose[4])                          # the game goes by number for the body's bones
        for name, slot in m.bonemap:                                  # and what is held comes after them
            if name.lower() in names and pose[4] <= slot < 256 and slots[slot] == len(pose[0]):
                slots[slot] = names[name.lower()]
        main, second, weight = (np.array(x) for x in mesh_mod.slots_of(m))
        h = np.concatenate([v, np.ones((len(v), 1))], 1)
        a = np.einsum("nij,nj->ni", mats[slots[main]], h)[:, :3]
        b = np.einsum("nij,nj->ni", mats[slots[second]], h)[:, :3]
        v = weight[:, None] * a + (1 - weight[:, None]) * b
    shown = chosen(m, picks, weapons)
    core = [np.array(x.tris, dtype=int) for x in shown if not re.search("active|passive|shield|weapon", x.group, re.I)]
    tris = [np.array(x.tris, dtype=int).reshape(-1, 3) for x in shown]
    tris = np.concatenate(tris) if tris else np.zeros((0, 3), int)
    tris = tris[(tris < len(v)).all(1)]
    sheet = np.zeros(len(tris), int)
    if attach is not None and len(tris):
        sheet = (uv[tris, 0].mean(1) >= 0.5).astype(int)
        uv = uv * (2.0, 1.0)                                          # the picture repeats, so 1 to 2 is 0 to 1
    core = np.unique(np.concatenate(core)) if core else np.zeros(0, int)
    return Part(v + np.array(move, dtype=float), uv, tris, sheet, [figure, attach], core[core < len(v)])


# ---------------------------------------------------------------------------
# drawing

@dataclass
class Camera:
    yaw: float = -25.0          # degrees; 0 looks at the front
    pitch: float = 8.0          # degrees from above
    zoom: float = 1.0           # 1: the whole model fits
    x: float = 0.0              # moved by, in picture widths and heights
    y: float = 0.0


def bounds(parts: Sequence[Part]) -> Tuple[np.ndarray, np.ndarray]:
    used = [p.verts[np.unique(p.tris)] for p in parts if len(p.tris)]
    if not used:
        return np.full(3, -1.0), np.full(3, 1.0)
    a = np.concatenate(used)
    return a.min(0), a.max(0)


def normals(v: np.ndarray, t: np.ndarray) -> np.ndarray:
    """The way each vertex faces."""
    face = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    _u, same = np.unique(np.round(v, 4), axis=0, return_inverse=True)         # vertices split by a texture seam are one
    same = same.reshape(-1)
    n = np.zeros((same.max() + 1 if len(same) else 0, 3))
    for k in range(3):
        np.add.at(n, same[t[:, k]], face)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return n[same]


def turning(c: Camera) -> np.ndarray:
    """The 3x3 matrix from the model's axes to the picture's: right, up, towards us."""
    a, b = np.radians(c.yaw), np.radians(c.pitch)
    return np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]]) @ np.array(
        [[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]) @ np.diag([-1.0, 1.0, 1.0])
    # the game's axes are left-handed: seen from the front, a man's right hand is on our left


def draw(parts: Sequence[Part], width: int, height: int, camera: Optional[Camera] = None, smooth: int = 2,
         frame: Optional[Tuple[np.ndarray, np.ndarray]] = None,
         fixed: Optional[Tuple[np.ndarray, float]] = None, even: bool = False) -> np.ndarray:
    """The parts as a height x width x RGBA picture, see-through where there is nothing. frame: what to fit, lowest and
    highest corner; the parts themselves unless given. fixed: instead, the point in the middle and pixels per unit.
    even: every side as light as its picture."""
    from PIL import Image
    c = camera or Camera()
    w, h = width * smooth, height * smooth
    colour, depth = np.zeros((h * w, 4), np.float32), np.full(h * w, -np.inf, np.float32)
    turn = turning(c)
    if fixed is not None:
        mid, s = np.asarray(fixed[0], dtype=float), fixed[1] * smooth
    else:
        lo, hi = frame or bounds(parts)
        mid = (lo + hi) / 2
        box = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - mid
        size = np.abs(box @ turn.T).max(0) * 2
        s = 0.94 * c.zoom * min(w / max(size[0], 1e-6), h / max(size[1], 1e-6))
    light = np.array([-0.45, 0.65, 0.62])
    light /= np.linalg.norm(light)
    for p in parts:
        if not len(p.tris):
            continue
        q = (p.verts - mid) @ turn.T
        shade = np.ones(len(q)) if even else 0.5 + 0.62 * np.clip((normals(p.verts, p.tris) if p.lit is None else p.lit) @ turn.T @ light, -0.35, 1)
        xy = np.stack([w * (0.5 + c.x) + q[:, 0] * s, h * (0.5 + c.y) - q[:, 1] * s], 1)
        for k, pic in enumerate(p.pictures):
            t = p.tris[p.sheet == k]
            if len(t):
                _fill(colour, depth, w, h, xy[t], q[t, 2], p.uv[t], shade[t], pic, None if p.cover is None else p.cover[t])
    pic = np.clip(colour, 0, 255).astype(np.uint8).reshape(h, w, 4)
    if smooth > 1:                                   # colours weighted by cover, so edges don't darken
        im = Image.fromarray(pic).convert("RGBa").resize((width, height), Image.BOX).convert("RGBA")
        pic = np.asarray(im)
    return pic


def _fill(colour, depth, w, h, xy, z, uv, shade, pic, cover=None) -> None:
    x0, y0 = np.floor(xy.min(1)).astype(int).T
    x1, y1 = np.ceil(xy.max(1)).astype(int).T
    x0, y0, x1, y1 = np.clip(x0, 0, w), np.clip(y0, 0, h), np.clip(x1, 0, w), np.clip(y1, 0, h)
    e1, e2 = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    n = np.where(np.abs(det) > 1e-9, (x1 - x0) * (y1 - y0), 0)
    todo = np.flatnonzero(n > 0)
    if not len(todo):
        return
    part_of = np.cumsum(n[todo]) // CHUNK
    for k in np.unique(part_of):
        t = todo[part_of == k]
        c = n[t]
        i = np.repeat(t, c)
        step = np.arange(c.sum()) - np.repeat(np.cumsum(c) - c, c)
        bw = (x1 - x0)[i]
        px, py = x0[i] + step % bw, y0[i] + step // bw
        dx, dy = px + 0.5 - xy[i, 0, 0], py + 0.5 - xy[i, 0, 1]
        b1 = (dx * e2[i, 1] - dy * e2[i, 0]) / det[i]
        b2 = (dy * e1[i, 0] - dx * e1[i, 1]) / det[i]
        ok = (b1 >= -1e-6) & (b2 >= -1e-6) & (b1 + b2 <= 1 + 1e-6)
        i, b1, b2, at = i[ok], b1[ok], b2[ok], (py * w + px)[ok]
        b0 = 1 - b1 - b2

        def mix(a):
            return b0 * a[i, 0] + b1 * a[i, 1] + b2 * a[i, 2]
        zz = mix(z).astype(np.float32)
        near = zz > depth[at]
        i, b0, b1, b2, at, zz = i[near], b0[near], b1[near], b2[near], at[near], zz[near]
        if pic is None:
            rgba = np.full((len(i), 4), (170, 172, 180, 255), np.float32)
        else:
            u, v = mix(uv[..., 0]), mix(uv[..., 1])
            rgba = pic[(np.floor(v * pic.shape[0]).astype(int)) % pic.shape[0],
                       (np.floor(u * pic.shape[1]).astype(int)) % pic.shape[1]].astype(np.float32)
            solid = rgba[:, 3] >= 128                                 # hair and mail edges are cut out, not blended
            i, b0, b1, b2, at, zz, rgba = (a[solid] for a in (i, b0, b1, b2, at, zz, rgba))
        rgba[:, :3] *= mix(shade)[:, None]
        rgba[:, 3] = 255
        if cover is not None:
            c = mix(cover)[:, None]
            rgba[:, :3] = rgba[:, :3] * c + colour[at, :3] * (1 - c)
        np.maximum.at(depth, at, zz)
        top = zz == depth[at]
        colour[at[top]] = rgba[top]
