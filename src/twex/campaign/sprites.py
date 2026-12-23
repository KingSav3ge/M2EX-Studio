"""Unit sprites: the small flat pictures a battle shows instead of a model that is far away. Read, checked and drawn.

A .spr file is a list of cut-outs from sheets of 256 x 256: for each of 16 movements, for every second frame, from four
sides (the game mirrors them for the other four), where the cut-out is and where the middle of the body is in it. The
sheets lie beside it, <name>_000.texture and so on. TWEX draws them from the model itself: its farthest file, posed by the
skeleton's own clips, without weapons and shields, evenly lit, as the game's own generator does.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Needs NumPy and Pillow. Written for TWEX.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import struct
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..anim import view3d as v3
from ..texture import fmt
from .models import Library, Worn, _pick, look_up, units

MAGIC = 0xDEBFADAD
SIDE = 256                              # of a sheet
#: what the 16 lists of a file are, and the skeleton's slot for each
MOVES = ("stand_a_idle", "walk", "run", "ready", "advance", "charge", "retreat", "attack_missile_ready", "attack_missile_hold",
         "attack_missile_release", "attack", "defend", "die_backward_1", "die_falling_end", "hide", "swim")
STILL = {"stand_a_idle", "ready", "attack_missile_hold", "die_falling_end", "hide"}       # one frame, the clip's last
EYE = np.array([0.0, 4.0, -14.1]) * 0.475                       # where the game looks from, in metres from the pelvis
OPEN = np.tan(np.radians(37.5))                                 # half of its view
SHARP = 4                                                       # drawn this many times larger, then made smaller
ABOUT = ("Drawn by TWEX the way the game's own generator does it, but not yet seen in a battle: walk the camera away from the "
         "unit until it turns into its sprite.")


class SpriteError(ValueError):
    pass


@dataclass
class Sprite:
    """A .spr file. moves: 16 lists of (middle u, v, left, top, right, bottom, sheet), all but the last from 0 to 1."""
    scale: float                                                # metres a whole sheet's width covers
    pages: int
    moves: List[List[tuple]] = field(default_factory=list)


def parse(data: bytes) -> Sprite:
    try:
        magic, scale, pages, n = struct.unpack_from("<IfII", data)
        if magic != MAGIC:
            raise SpriteError("this isn't a unit sprite file")
        at, s = 16, Sprite(scale, pages)
        for _ in range(n):
            k, = struct.unpack_from("<I", data, at)
            if k * 28 > len(data):
                raise SpriteError("the sprite file is damaged")
            s.moves.append([struct.unpack_from("<6fI", data, at + 4 + 28 * i) for i in range(k)])
            at += 4 + 28 * k
    except struct.error:
        raise SpriteError("the sprite file stops in the middle")
    return s


def to_bytes(s: Sprite) -> bytes:
    out = [struct.pack("<IfII", MAGIC, s.scale, s.pages, len(s.moves))]
    for rows in s.moves:
        out.append(struct.pack("<I", len(rows)))
        out += [struct.pack("<6fI", *r) for r in rows]
    return b"".join(out)


def page_name(spr: str, page: int) -> str:
    return f"{spr[:-4]}_{page:03}.texture"


# ---------------------------------------------------------------------------
# drawing

def slot_for(have: Dict[str, object], move: str) -> str:
    """The skeleton's slot for a movement; '' for none, and then the game shows no such frames."""
    if move == "attack":
        for side in ("centre", "right", "left"):
            for s in have:
                if re.search(rf"attack_{side}_mid_.*success$", s):
                    return s
        return "stand_a_idle"
    if move == "defend":
        found = [s for s in have if re.search(r"defend_mid_.*med", s)]
        return next((s for s in found if "stab" in s), found[0] if found else "stand_a_idle")
    return "" if move == "retreat" else move                    # retreating is advancing, backwards


def poses(lib: Library, w: Worn, mount: str = "") -> List[Tuple[str, List[float]]]:
    """[(slot, [how far into its clip])] for the 16 movements"""
    st = next((s for s in w.stands if mount and s[0] == mount), w.stands[0] if w.stands else None)
    sk = lib.skeletons.get(st[1]) if st else None
    if sk is None:
        raise ValueError(f"{w.name}: its skeleton {st[1] if st else ''} isn't in the packed animations, so it can't be posed")
    have = {e.word.lower(): e for e in sk.slots}
    out = []
    for move in MOVES:
        s = slot_for(have, move)
        clip = lib.skeletons.clip(have[s].path) if s in have else None
        n = clip.frames // 2 if clip else 0
        frames = [n - 1] if n and s in STILL else range(n)
        out.append((s, [2 * k / max(clip.frames - 1, 1) for k in frames]))
    return out


def seen(p: v3.Part, side: int) -> v3.Part:
    """The part turned to one of the four sides and seen by the game's camera, ready for view3d.draw's straight view."""
    a = np.pi / 8 * (1 + 2 * side)
    c, s = np.cos(a), np.sin(a)
    v = p.verts @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T
    far = np.linalg.norm(EYE)
    ahead = -EYE / far
    right = np.cross([0.0, 1.0, 0.0], ahead)
    right /= np.linalg.norm(right)
    up = np.cross(ahead, right)
    q = v - EYE
    z = np.maximum(q @ ahead, 0.05)
    flat = np.stack([-(q @ right) * far / z, (q @ up) * far / z, far - z], 1)
    return v3.Part(flat, p.uv, p.tris, p.sheet, p.pictures, p.body, np.zeros_like(flat))


HELD = re.compile(r"(shield|weapon|primary|secondary|ramrod|cannon ball|ballista arrow)", re.I)     # not in a sprite
MASK = np.array([[[255, 0, 255, 255]]], np.uint8)               # what the horse is drawn in, to be taken out again


def cut_outs(lib: Library, w: Worn, figures: List[np.ndarray], mount: str = "", step=None):
    """For every texture: [[(picture, its left edge from the middle, its top edge)]] for the 16 movements."""
    ride = lib.mounts().get(mount.lower()) if mount else None
    cls = (ride or {}).get("class", "horse") if ride else ""
    under = lib.worn().get(ride.get("model", "").lower()) if ride else None
    beast = None
    if under is not None and under.name != w.name:
        beast, stands = lib.part(under, lod=99)
        beast.verts = beast.verts - (stands[3] if stands else 0) - np.array(ride["offset"])
        beast.pictures = [MASK] * len(beast.pictures)
    px = SIDE / (np.linalg.norm(EYE) * OPEN * 4)                # pixels in a metre on a sheet
    out = [[[] for _m in MOVES] for _f in figures]
    todo = poses(lib, w, cls)
    ml = lib.mesh(w.lods[-1][0])
    if not hasattr(ml, "meshes"):
        raise ValueError(f"{w.name}: sprites are drawn for Medieval II's .mesh models only")
    bare = {g: "none" for g in v3.groups(ml.meshes[0]) if HELD.match(g)}
    made: Dict[tuple, list] = {}
    for k, (slot, ats) in enumerate(todo):
        for at in ats:
            if (slot, at) not in made:
                man, stands = lib.part(w, "", cls, slot=slot, at=at, picks=bare, lod=99)
                if stands:                                      # walking on the spot: the game moves him itself
                    man.verts = man.verts - stands[3] * (1, 0, 1)
                man.sheet = np.zeros(len(man.tris), int)
                got = [[] for _f in figures]
                for side in range(4):
                    flat = [seen(p, side) for p in ([man] if beast is None else [man, beast])]
                    for f, fig in enumerate(figures):
                        flat[0].pictures = [fig]
                        got[f].append(_cut(flat, px))
                made[slot, at] = got
            for f in range(len(figures)):
                out[f][k] += made[slot, at][f]
        if step:
            step(k + 1, len(todo))
    return out


def _cut(flat: List[v3.Part], px: float):
    pts = flat[0].verts[np.unique(flat[0].tris)] * px
    if not len(pts):
        return np.zeros((1, 1, 4), np.uint8), 0, 0
    x0, x1 = int(np.floor((-pts[:, 0]).min())) - 1, int(np.ceil((-pts[:, 0]).max())) + 1
    y0, y1 = int(np.floor(-pts[:, 1].max())) - 1, int(np.ceil(-pts[:, 1].min())) + 1
    w, h = min(x1 - x0, SIDE - 1), min(y1 - y0, SIDE - 1)
    mid = np.array([-(x0 + w / 2) / px, -(y0 + h / 2) / px, 0.0])
    pic = v3.draw(flat, w * SHARP, h * SHARP, v3.Camera(0, 0), 1, fixed=(mid, px * SHARP), even=True).astype(np.float32)
    keep = (pic[..., 3] > 0) & ~((pic[..., 0] == 255) & (pic[..., 1] == 0) & (pic[..., 2] == 255))
    pic[~keep] = 0
    small = pic.reshape(h, SHARP, w, SHARP, 4).sum((1, 3))
    n = np.maximum(small[..., 3:] / 255, 1)
    small[..., :3] /= n
    small[..., 3] /= SHARP * SHARP
    return np.clip(small + 0.5, 0, 255).astype(np.uint8), x0, y0


def bleed(sheet: np.ndarray, times: int = 3) -> np.ndarray:
    """The colours at the edges carried on into the empty places, so that no dark rim shows."""
    a = sheet.astype(np.float32)
    have = a[..., 3] > 0
    for _ in range(times):
        total, n = np.zeros_like(a[..., :3]), np.zeros(have.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            h = np.roll(have, (dy, dx), (0, 1))
            total += np.roll(a[..., :3], (dy, dx), (0, 1)) * h[..., None]
            n += h
        new = ~have & (n > 0)
        a[new, :3] = total[new] / n[new, None]
        have |= new
    return np.clip(a + 0.5, 0, 255).astype(np.uint8)


def packed(cuts) -> Tuple[Sprite, List[np.ndarray]]:
    """The cut-outs of one texture, laid out on sheets."""
    sheets, moves, places = [np.zeros((SIDE, SIDE, 4), np.uint8)], [], {}
    x = y = low = 0
    for rows in cuts:
        got = []
        for pic, left, top in rows:
            if id(pic) not in places:
                h, w = pic.shape[:2]
                if x + w >= SIDE:
                    x, y = 0, low
                if y + h + 1 >= SIDE:
                    sheets.append(np.zeros((SIDE, SIDE, 4), np.uint8))
                    x = y = low = 0
                sheets[-1][y:y + h, x:x + w] = pic
                places[id(pic)] = ((x - left) / SIDE, (y - top) / SIDE, x / SIDE, y / SIDE, (x + w) / SIDE, (y + h) / SIDE, len(sheets) - 1)
                x, low = x + w, max(low, y + h + 1)
            got.append(places[id(pic)])
        moves.append(got)
    return Sprite(float(np.linalg.norm(EYE) * OPEN * 4), len(sheets), moves), [bleed(s) for s in sheets]


def for_model(lib: Library, w: Worn, mount: str = "", factions: Optional[List[str]] = None, folder: str = "unit_sprites", step=None):
    """({path under data: bytes}, {faction: its .spr}): factions that share a texture share a sprite."""
    from ..texture.change import dds
    if not w.lods:
        raise ValueError(f"{w.name} names no model file")
    only = {f.lower() for f in factions or ()}
    by: Dict[str, List[str]] = {}
    for f, tex in w.figure.items():
        if tex and (not only or f.lower() in only):
            by.setdefault(tex.lower(), []).append(f)
    pics, whose = [], []
    for fs in by.values():
        pic = lib.picture(_pick(w.figure, fs[0]))
        if pic is not None:
            pics.append(pic)
            whose.append(fs)
    if not pics:
        raise ValueError(f"{w.name}: none of its textures are there" if by else f"{w.name} has no texture for {', '.join(factions or ['anybody'])}")
    files, said = {}, {}
    for cuts, fs in zip(cut_outs(lib, w, pics, mount, step), whose):
        rel = f"{folder}/{fs[0]}_{w.name}_sprite.spr".lower().replace(" ", "_")
        s, sheets = packed(cuts)
        files[rel] = to_bytes(s)
        for k, sheet in enumerate(sheets):
            files[page_name(rel, k)] = fmt.wrap(dds(sheet))
        said.update(dict.fromkeys(fs, rel))
    return files, said


def rider_of(lib: Library, name: str) -> str:
    """The mount of the first unit that wears a model ('' on foot)."""
    if lib.m.find("export_descr_unit.txt"):
        for u in units(lib.m).values():
            if name.lower() in {x.lower() for x in u.models}:
                return u.mount
    return ""


# ---------------------------------------------------------------------------
# looking at one

def look(s: Sprite, sheets: List[Optional[np.ndarray]], most: int = 12) -> np.ndarray:
    """A picture of a sprite's movements: a row for each, its frames from the first side."""
    rows = []
    for got in s.moves:
        if not got:
            continue
        cells = got[::4][:most]
        rows.append([sheets[p][round(t * sheets[p].shape[0]):round(b * sheets[p].shape[0]),
                               round(l * sheets[p].shape[1]):round(r * sheets[p].shape[1])] if sheets[p] is not None else np.zeros((8, 8, 4), np.uint8)
                     for _u, _v, l, t, r, b, p in cells])
    wide = max(sum(c.shape[1] + 2 for c in r) for r in rows)
    tall = sum(max(c.shape[0] for c in r) + 2 for r in rows)
    out, y = np.zeros((tall, wide, 4), np.uint8), 0
    for r in rows:
        x = 0
        for c in r:
            out[y:y + c.shape[0], x:x + c.shape[1]] = c
            x += c.shape[1] + 2
        y += max(c.shape[0] for c in r) + 2
    return out


def opened(lib: Library, rel: str):
    p = lib.m.find(rel)
    if p is None:
        raise ValueError(f"{rel} isn't there")
    s = parse(p.read_bytes())
    return s, [lib.picture(page_name(rel, k)) for k in range(s.pages)]


def first(files: Dict[str, bytes]) -> np.ndarray:
    """What look() shows, of the first sprite in files that aren't written yet ({data/path: bytes})."""
    rel = next(k for k in files if k.endswith(".spr"))
    s = parse(files[rel])
    return look(s, [v3.decoded(fmt.unwrap(files[page_name(rel, k)])) for k in range(s.pages)])


def problems(lib: Library, rel: str) -> List[str]:
    try:
        s, sheets = opened(lib, rel)
    except ValueError as e:
        return [str(e)]
    out = [f"{page_name(rel, k)} isn't there" for k, p in enumerate(sheets) if p is None]
    if len(s.moves) != len(MOVES):
        out.append(f"{rel} has {len(s.moves)} movements where the game wants {len(MOVES)}")
    if any(r[6] >= s.pages for m in s.moves for r in m):
        out.append(f"{rel} points at a sheet it doesn't have")
    if s.moves and not s.moves[0]:
        out.append(f"{rel} has no picture of standing still")
    return out


# ---------------------------------------------------------------------------
# for the command, the tools and the window

def models_sprites(mod, what: Optional[List[str]] = None, missing: bool = False, factions: Optional[List[str]] = None,
                   out=None, most: int = 40, base_data=None, game=None, do_save: bool = False) -> dict:
    """Sprites for battle models (or units' models), drawn from the models; battle_models.modeldb is pointed at them.
    missing: every model whose sprite isn't there. what: one .spr file only looks at it. out: a PNG of the first one."""
    from dataclasses import replace
    from ..studio.formats.modeldb import ModelDb
    from . import models as mo
    from .api import _commit, _write_out
    lib = mo.library(mod, base_data, game)
    what = [w.strip() for w in what or () if w.strip()]
    if len(what) == 1 and what[0].lower().endswith(".spr"):
        rel = re.sub(r"^data/", "", what[0].replace("\\", "/"))
        s, sheets = opened(lib, rel)
        res = {"sprite": rel, "sheets": s.pages, "metres_a_sheet": round(s.scale, 2), "frames": {m: len(r) // 4 for m, r in zip(MOVES, s.moves)},
               "problems": problems(lib, rel)}
        if out and do_save and any(x is not None for x in sheets):
            res["wrote"] = _write_out(out, mo.png(look(s, sheets)))
        return res
    p = lib.m.find("unit_models/battle_models.modeldb")
    if p is None:
        raise ValueError("there is no battle_models.modeldb; TWEX draws sprites for Medieval II only. For Rome, use the engine's "
                         "own: game.models.generateSprite")
    db = ModelDb.read(p)
    names = {}
    for n in what:
        w, u = mo.look_up(lib, n)
        for x in (u.models if u and u.models and u.category != "ship" else [w.name]):
            names.setdefault(x.lower(), x)
    lost = {}
    if missing or not names:
        there = {x: lib.m.find(x) is not None for x in {t.sprite for e in db.models for t in e.textures if t.sprite}}
        for e in db.models:
            gone = sorted({t.sprite for t in e.textures if t.sprite and not there[t.sprite]})
            if gone:
                lost[e.name] = gone
        if not missing:
            return {"models": len(db.models), "without_their_sprite": lost,
                    "next": "Name models to draw, or ask for the missing ones. Without its sprite a unit far away can't be seen."}
        for x in lost:
            names.setdefault(x.lower(), x)
    files, made, left, pairs = {}, [], [], []
    for n in list(names.values())[:most]:
        e = db.get(n)
        if e is None:
            left.append(f"{n} isn't in battle_models.modeldb")
            continue
        if e.padded:
            left.append(f"{n} is the file's first entry, which TWEX leaves as it is")
            continue
        try:
            got, said = for_model(lib, lib.worn()[n.lower()], rider_of(lib, n), factions)
        except (ValueError, OSError) as x:
            left.append(f"{n}: {x}")
            continue
        files.update({f"data/{k}": b for k, b in got.items()})
        pairs.append((e, replace(e, textures=[replace(t, sprite=said.get(t.faction, t.sprite)) for t in e.textures])))
        made.append({"model": n, "sprites": sorted(set(said.values())), "factions": len(said)})
    if len(names) > most:
        left.append(f"stopped at {most} models; run it again for the rest")
    extra = {"made": made, "left": left, "game_ready": False, "about_that": ABOUT, "notes": lib.notes[:50]}
    if not files:
        return {**extra, "changes": [], "next": "Nothing to draw."}
    if out:
        extra["picture"] = _write_out(out, mo.png(first(files)))
    own = lib.m.is_own(p)
    change = [(e, new) for e, new in pairs if new.textures != e.textures]
    if change:
        db.replace_many(change)
        files[lib.m.rel(p) if own else lib.m.data_rel(p)] = db.encode()
    said = [f"{x['model']}: {len(x['sprites'])} sprites for {x['factions']} factions" for x in made]
    return _commit(lib.m, files, f"sprites of {len(made)} battle models", said, own or not change, do_save, extra, [ABOUT, *left][:12])

