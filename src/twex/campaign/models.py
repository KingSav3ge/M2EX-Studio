"""Unit models in 3D: what a unit wears, drawn in its faction's textures, and unit cards made from that.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Needs NumPy and Pillow. Written for TWEX.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import io
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..anim import mesh as mesh_mod
from ..anim import view3d as v3
from ..formats.text import TextDoc

CARD, INFO = (48, 64), (160, 210)


@dataclass
class Worn:
    """A battle model as the game's list gives it, for either game."""
    name: str
    lods: List[Tuple[str, float]] = field(default_factory=list)
    figure: Dict[str, str] = field(default_factory=dict)        # faction -> picture; "" for all
    attach: Dict[str, str] = field(default_factory=dict)
    stands: List[tuple] = field(default_factory=list)           # (mount kind, skeleton, weapons, second weapons)


def _pick(table: Dict[str, str], faction: str) -> Optional[str]:
    low = {k.lower(): v for k, v in table.items()}
    return low.get((faction or "").lower()) or low.get("") or low.get("merc") or next(iter(low.values()), None)


class Library:
    """The models, skeletons and pictures a mod sees, each read once."""

    def __init__(self, m):
        self.m = m
        self.notes: List[str] = []
        self._worn: Optional[Dict[str, Worn]] = None
        self._pics: Dict[str, Optional[np.ndarray]] = {}
        self._mesh: Dict[str, object] = {}
        self._read: List[str] = []
        self._mounts: Optional[Dict[str, dict]] = None
        self.skeletons = v3.Skeletons(m.data_dirs)

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    # -- the lists
    def worn(self) -> Dict[str, Worn]:
        if self._worn is None:
            self._worn = {}
            db, txt = self.m.find("unit_models/battle_models.modeldb"), self.m.find("descr_model_battle.txt")
            if db:
                from ..studio.formats.modeldb import ModelDb
                for x in ModelDb.read(db).models:
                    self._worn[x.name.lower()] = Worn(
                        x.name, list(x.lods), {t.faction: t.texture for t in x.textures},
                        {t.faction: t.texture for t in x.attachments},
                        [(t.kind.lower(), t.skeleton, t.weapons, t.weapons2) for t in x.mounts])
            elif txt:
                self._worn = _rome(TextDoc.read(txt).lines)
        return self._worn

    def mounts(self) -> Dict[str, dict]:
        """mount type -> {class, model, offset}"""
        if self._mounts is None:
            self._mounts, cur = {}, None
            p = self.m.find("descr_mount.txt")
            for raw in TextDoc.read(p).lines if p else ():
                w = raw.split(";")[0].split(None, 1)
                if len(w) < 2:
                    continue
                k, val = w[0].lower(), w[1].strip()
                if k == "type":
                    cur = self._mounts.setdefault(val.lower(), {"offset": (0.0, 0.0, 0.0)})
                elif cur is not None and k in ("class", "model"):
                    cur.setdefault(k, val.split()[0])
                elif cur is not None and k == "rider_offset" and "seen" not in cur:
                    nums = re.findall(r"-?\d*\.?\d+", val)
                    if len(nums) >= 3:
                        cur["offset"], cur["seen"] = tuple(float(x) for x in nums[:3]), True
        return self._mounts

    def picture(self, rel: Optional[str]) -> Optional[np.ndarray]:
        if not rel:
            return None
        if rel not in self._pics:
            short = re.sub(r"^data/", "", rel.replace("\\", "/"), flags=re.I)
            full = Path(rel) if Path(rel).is_absolute() else None           # a model on the disk, not in the mod yet
            look = (lambda q: (Path(q) if Path(q).is_file() else None)) if full else self.m.find
            p = next((q for q in (look(short + e) for e in ("", ".dds")) if q), None)
            pic = None
            if p is None:
                self.note(f"{rel} isn't there")
            else:
                try:
                    pic = v3.picture(p)
                except Exception as e:
                    for q in (look(short + ".dds"), look(re.sub(r"\.\w+$", ".dds", short))):      # the engine takes a .dds beside it too
                        try:
                            pic = v3.picture(q) if q and q != p else None
                        except Exception:
                            pic = None
                        if pic is not None:
                            break
                    if pic is None:
                        self.note(f"{rel} can't be read: {e}")
            self._pics[rel] = pic
            self._read.append(rel)
            if len(self._read) > 60:                            # a sheet is 4 MB, and a big mod has thousands
                self._pics.pop(self._read.pop(0), None)
        return self._pics[rel]

    def mesh(self, rel: str):
        if rel not in self._mesh:
            p = Path(rel) if Path(rel).is_absolute() else self.m.find(re.sub(r"^data/", "", rel.replace("\\", "/"), flags=re.I))
            if p is None or not p.is_file():
                raise ValueError(f"{rel} isn't in the mod or the game")
            if rel.lower().endswith(".cas"):
                from ..anim import cas
                self._mesh[rel] = cas.read(p)
            else:
                self._mesh[rel] = mesh_mod.read(p)
        return self._mesh[rel]

    # -- drawing
    def part(self, w: Worn, faction: str = "", mount: str = "", picks=None, weapons: str = "primary", slot: str = "",
             at: float = 0.0, lod: int = 0) -> Tuple[v3.Part, Optional[tuple]]:
        """A model ready to draw and the pose it stands in."""
        if not w.lods:
            raise ValueError(f"{w.name} names no model file")
        ml = self.mesh(w.lods[min(max(lod, 0), len(w.lods) - 1)][0])
        fig, att = self.picture(_pick(w.figure, faction)), self.picture(_pick(w.attach, faction))
        if not isinstance(ml, mesh_mod.MeshList):
            return _cas_part(ml, fig), None
        st = next((s for s in w.stands if mount and s[0] == mount.lower()), w.stands[0] if w.stands else None)
        pose = self.skeletons.pose(st[1], slot, at, st[3] if weapons == "secondary" else st[2]) if st and st[1] else None
        if pose is None:
            self.note(f"{w.name}: skeleton {st[1] if st else '(none)'} isn't in the packed animations, so it stands as it was made")
        return v3.part(ml, fig, att, pose, picks, weapons), pose

    def parts(self, w: Worn, faction: str = "", mount: str = "", **how) -> List[v3.Part]:
        """The model, and its mount under it when mount names one of descr_mount.txt."""
        ride = self.mounts().get(mount.lower()) if mount else None
        if mount and ride is None:
            self.note(f"descr_mount.txt has no mount {mount}")
        if not ride:
            return [self.part(w, faction, **how)[0]]
        man, _pose = self.part(w, faction, ride.get("class", "horse"), **how)
        under = self.worn().get(ride.get("model", "").lower())
        if under is None:
            self.note(f"the model of mount {mount} isn't in the list of battle models")
            return [man]
        try:
            beast, stands = self.part(under, faction)
        except ValueError as e:
            self.note(str(e))
            return [man]
        root = stands[3] if stands else np.zeros(3)
        man.verts = man.verts + root + np.array(ride["offset"])
        return [man, beast]


def _rome(lines) -> Dict[str, Worn]:
    """descr_model_battle.txt"""
    out: Dict[str, Worn] = {}
    cur = None
    for raw in lines:
        w = raw.split(";")[0].replace(",", " ").split()
        if len(w) < 2:
            continue
        k = w[0].lower()
        if k == "type":
            cur = out.setdefault(w[1].lower(), Worn(w[1]))
        elif cur is None:
            continue
        elif k.startswith("skeleton") and not cur.stands:
            cur.stands.append(("", w[1], [], []))
        elif k == "texture":
            cur.figure[w[1] if len(w) > 2 else ""] = w[-1]
        elif k.startswith("model_flexi") or k in ("model_rigid", "model_tri") or k == "model":
            path = next((x for x in w[1:] if x.lower().endswith((".cas", ".mesh"))), None)
            if path:
                dist = re.sub(r"[^\d.]", "", w[-1])
                cur.lods.append((path, float(dist) if dist.strip(".") else 0.0))
    return out


def _cas_part(a, picture) -> v3.Part:
    """A Rome model, or a campaign map one, as it was made."""
    from ..anim import casgeo
    verts, tris = casgeo.posed(a)
    uv = [t for o in casgeo.objects(a) for t in (o.uvs or [(0.0, 0.0)] * len(o.positions))]
    v, t = np.array(verts, dtype=float).reshape(-1, 3), np.array(tris, dtype=int).reshape(-1, 3)
    return v3.Part(v, np.array(uv, dtype=float).reshape(-1, 2), t, np.zeros(len(t), int), [picture],
                   np.unique(t))


def cas_model(lib: "Library", rel: str, a=None) -> v3.Part:
    """A campaign map model (.cas) with the pictures its materials name, without the faction's symbol over it.
    a: the model as changed, when it isn't the file's."""
    from ..anim import casgeo
    a = a or lib.mesh(rel)
    try:
        names, objs = casgeo.materials(a), casgeo.objects(a)
        verts, tris = casgeo.posed(a)
    except casgeo.GeoError as e:
        raise ValueError(f"{rel}: {e}")
    folder = rel.replace("\\", "/").rpartition("/")[0]
    pics = [lib.picture(f"{folder}/{n.replace(chr(92), '/').strip('/')}") if n and "." in n else None for n in names] or [None]
    for k, data in casgeo.pictures_inside(a).items():
        pics[k] = v3.decoded(data)
    uv = [t for o in objs for t in (o.uvs or [(0.0, 0.0)] * len(o.positions))]
    keep = [o.name.lower() != "symbol" for o in objs for _f in o.faces]
    sheet = [o.material if 0 <= o.material < len(pics) else 0 for o in objs for _f in o.faces]
    v, t = np.array(verts, dtype=float).reshape(-1, 3), np.array(tris, dtype=int).reshape(-1, 3)
    keep = np.array(keep, dtype=bool)
    t = t[keep]
    return v3.Part(v, np.array(uv, dtype=float).reshape(-1, 2), t, np.array(sheet, dtype=int)[keep], pics, np.unique(t))


# ---------------------------------------------------------------------------
# units

@dataclass
class Unit:
    name: str
    dictionary: str
    models: List[str]           # the soldier's, or the armour levels'
    mount: str
    owners: List[str]
    category: str
    engine: str = ""            # of descr_engines.txt, for siege units and riders with a gun


def units(m) -> Dict[str, Unit]:
    """export_descr_unit.txt, by type"""
    p = m.find("export_descr_unit.txt")
    if p is None:
        raise ValueError("export_descr_unit.txt isn't in the mod or its base data")
    out: Dict[str, Unit] = {}
    cur = None
    for raw in TextDoc.read(p).lines:
        w = raw.split(";")[0].split(None, 1)
        if len(w) < 2:
            continue
        k, val = w[0].lower(), w[1].strip()
        if k == "type":
            cur = out[val.lower()] = Unit(val, val.replace(" ", "_"), [], "", [], "")
        elif cur is None:
            continue
        elif k == "dictionary":
            cur.dictionary = val.split()[0]
        elif k == "category":
            cur.category = val.split()[0].lower()
        elif k == "mount":
            cur.mount = val
        elif k == "engine":
            cur.engine = val
        elif k == "soldier" and not cur.models:
            cur.models = [val.split(",")[0].strip()]
        elif k == "armour_ug_models":
            cur.models = [x.strip() for x in val.split(",") if x.strip()]
        elif k == "ownership":
            cur.owners = [x.strip() for x in val.split(",") if x.strip()]
    return out


def engines(lib: Library) -> Dict[str, List[Tuple[str, str]]]:
    """descr_engines.txt: engine type -> [(culture, the model of one that works, seen from near)]"""
    if not hasattr(lib, "engines"):
        out: Dict[str, List[Tuple[str, str]]] = {}
        p, kind, culture, group = lib.m.find("descr_engines.txt"), "", "all", ""
        for raw in TextDoc.read(p).lines if p else ():
            w = raw.split(";")[0].replace(",", " ").split()
            if len(w) < 2:
                continue
            k = w[0].lower()
            if k == "type":
                kind, culture, group = " ".join(w[1:]).lower(), "all", ""
            elif k == "culture":
                culture = w[1].lower()
            elif k == "engine_model_group":
                group = w[1].lower()
            elif k == "engine_mesh" and group in ("", "normal") and (culture, kind) not in {(c, kind) for c, _m in out.get(kind, ())}:
                out.setdefault(kind, []).append((culture, w[1]))
        lib.engines = out
    return lib.engines


def unit_parts(lib: Library, w: Worn, u: Optional[Unit], faction: str = "", mount: str = "", ship: str = "", **how) -> List[v3.Part]:
    """What to draw for a unit: the man, on his mount; beside his engine; or, for a ship, which has no battle model, the
    ship the campaign map shows for the faction (ship: another, by its name in descr_model_strat.txt or its .cas)."""
    if u is not None and u.category == "ship":
        from . import scenery
        if ship.lower().endswith(".cas"):
            return [cas_model(lib, ship)]
        looks = scenery.strat_looks(lib)
        name = ship or next(iter(looks.get(("admiral", faction.lower())) or looks.get(("admiral", "all")) or ()), "")
        if not name:
            raise ValueError(f"descr_character.txt gives {faction or 'nobody'} no ship; name one of descr_model_strat.txt's")
        return [scenery.strat_part(lib, name, faction)]
    if u is None or not u.engine:
        return lib.parts(w, faction, mount, **how)
    rows = engines(lib).get(u.engine.lower())
    if not rows:
        raise ValueError(f"descr_engines.txt gives no model for the engine {u.engine}")
    if not hasattr(lib, "cultures"):
        lib.cultures = factions(lib.m)[1]
    rel = dict(rows).get(lib.cultures.get(faction, "").lower()) or dict(rows).get("all") or rows[0][1]
    ml = lib.mesh(rel)
    pics = ml.materials[0].textures if ml.materials else []
    engine = v3.part(ml, lib.picture(pics[0] if pics else None), None)
    engine.body = np.unique(engine.tris)
    try:
        man = lib.parts(w, faction, mount, **how)
    except ValueError as e:
        lib.note(f"{u.name}, drawn without its crew: {e}")
        return [engine]
    lo, hi = v3.bounds([engine])
    for p in man:                                       # one of the crew, at its front corner
        p.verts = p.verts + (hi[0] + 0.7, 0.0, lo[2] * 0.4 + hi[2] * 0.6)
    return [engine, *man]


def look_up(lib: Library, what: str, level: int = 0) -> Tuple[Worn, Optional[Unit]]:
    """A unit by type or dictionary name, or a battle model by name."""
    us = units(lib.m) if lib.m.find("export_descr_unit.txt") else {}
    low = what.strip().lower()
    u = us.get(low) or next((x for x in us.values() if x.dictionary.lower() == low), None)
    if u is not None and u.category == "ship":
        return Worn(u.name), u                                      # ships have no battle model
    name = u.models[min(max(level, 0), len(u.models) - 1)] if u and u.models else what.strip()
    w = lib.worn().get(name.lower())
    if w is None:
        raise ValueError(f"no unit or battle model {what}" if u is None else
                         f"{u.name} wears {name}, which the list of battle models doesn't have")
    return w, u


# ---------------------------------------------------------------------------
# pictures

def framed(parts: List[v3.Part], close: bool) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """What to fit: everything, or for a card the man from the waist up."""
    if not close:
        return None
    man = parts[0]
    pts = man.verts[man.body] if man.body is not None and len(man.body) else man.verts
    lo, hi = pts.min(0), pts.max(0)
    tall = hi[1] - lo[1]
    mid = (lo + hi) / 2
    head = pts[pts[:, 1] > hi[1] - 0.25 * tall].mean(0)              # centred between body and head
    x, z = (mid[0] + head[0]) / 2, (mid[2] + head[2]) / 2
    low, top = hi[1] - 0.62 * tall, hi[1] + 0.02 * tall
    r = 0.62 * tall * 0.3
    return np.array([x - r, low, z - r]), np.array([x + r, top, z + r])


def shoot(parts, size: Tuple[int, int], camera: v3.Camera, close: bool = False, background=None) -> np.ndarray:
    """The parts on a background: None see-through, a colour (r, g, b) or a picture (RGBA array)."""
    from PIL import Image
    pic = v3.draw(parts, size[0], size[1], camera, 4 if max(size) < 400 else 2, framed(parts, close))
    if background is None:
        return pic
    if isinstance(background, tuple):
        under = Image.new("RGBA", size, (*background, 255))
    else:
        under = Image.fromarray(background).convert("RGBA").resize(size, Image.LANCZOS)
    under.alpha_composite(Image.fromarray(pic))
    return np.asarray(under)


def tga(pic: np.ndarray) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.fromarray(pic).save(b, "TGA")
    return b.getvalue()


def _usual(lib: Library, faction: str) -> Tuple[int, int]:
    """The size most of a faction's info pictures have, from the first few; the game's own without any."""
    from collections import Counter
    from PIL import Image
    sizes: Counter = Counter()
    for d in lib.m.data_dirs[:1]:
        folder = d / "ui" / "unit_info" / faction
        for p in sorted(folder.glob("*_info.tga"))[:15] if folder.is_dir() else ():
            try:
                with Image.open(p) as im:
                    sizes[im.size] += 1
            except OSError:
                continue
    return sizes.most_common(1)[0][0] if sizes else INFO


def cards(lib: Library, faction_names: List[str], cultures: Dict[str, str], want: Optional[List[str]], faction: Optional[str],
          kinds=("card", "info"), overwrite: bool = False, camera: Optional[v3.Camera] = None, background=None,
          weapons: str = "primary", most: int = 0, ship: str = ""):
    """({path under data: bytes}, [what was made], [what was left out])"""
    from PIL import Image
    files, made, left, usual = {}, [], [], {}
    names, seen = {w.lower() for w in want or ()}, set()
    camera = camera or v3.Camera(yaw=-25, pitch=4)
    whole_camera = v3.Camera(camera.yaw - 15, camera.pitch + 10)
    for u in units(lib.m).values():
        if names and not names & {u.name.lower(), u.dictionary.lower()}:
            continue
        seen |= {u.name.lower(), u.dictionary.lower()}
        own = {o.lower() for o in u.owners}
        for f in faction_names:
            if (faction and f.lower() != faction.lower()) or not own & {f.lower(), cultures.get(f, "").lower(), "all"}:
                continue
            todo = []
            for kind in kinds:
                rel = f"ui/units/{f}/#{u.dictionary}.tga" if kind == "card" else f"ui/unit_info/{f}/{u.dictionary}_info.tga"
                old = lib.m.find(rel) or lib.m.find(rel + ".dds")
                if old is None or overwrite:
                    todo.append((kind, rel, old))
            if not todo:
                continue
            if not u.models:
                left.append(f"{u.name}: no soldier line, so units like this aren't drawn")
                break
            whole = u.category == "ship" or bool(u.engine)          # not the upper half of a man
            if most and len(files) + len(todo) > most:
                left.append(f"stopped at {most} pictures; run it again for the rest")
                return files, made, left
            try:
                w, _u = look_up(lib, u.name)
                parts = unit_parts(lib, w, u, f, u.mount, ship, weapons=weapons)
            except (ValueError, OSError) as e:
                left.append(f"{u.name}{', ' + f if u.category == 'ship' else ''}: {e}")
                if u.category == "ship":
                    continue
                break
            if parts[0].pictures[0] is None:
                left.append(f"{u.name}, {f}: its texture isn't there")
                continue
            for kind, rel, old in todo:
                size = CARD if kind == "card" else usual.get(f) or _usual(lib, f)
                usual[f] = size if kind == "info" else usual.get(f)
                if old is not None and kind == "info":
                    with Image.open(old) as im:
                        size = im.size
                pic = shoot(parts, size, whole_camera if whole else camera, not whole, None if kind == "card" else
                            background if background is not None else (118, 104, 82))
                files[f"data/{rel}"] = tga(pic)
                made.append({"unit": u.name, "faction": f, "file": f"data/{rel}", "new": old is None})
    left += [f"{n}: no such unit" for n in sorted(names - seen)]
    return files, made, left


# ---------------------------------------------------------------------------
# for the command, the tools and the window

def library(mod, base_data=None, game=None) -> Library:
    from .api import _open
    return Library(_open(mod, base_data, game)[0])


def _camera(yaw, pitch, zoom, x=0.0, y=0.0) -> v3.Camera:
    return v3.Camera(float(yaw), float(pitch), min(max(float(zoom), 0.05), 40.0), float(x), float(y))


def _background(text, size=None):
    """None, a colour such as #76685A, or a picture's path"""
    if not text:
        return None
    s = str(text).strip()
    if re.fullmatch(r"#?[0-9A-Fa-f]{6}", s):
        s = s.lstrip("#")
        return tuple(int(s[k:k + 2], 16) for k in (0, 2, 4))
    return v3.picture(s)


def factions(m) -> Tuple[List[str], Dict[str, str]]:
    from ..studio.game.moddata import ModData
    p = m.find("descr_sm_factions.txt")
    info = ModData(p.parent).faction_info() if p else {}
    return list(info), {f: c for f, (c, _r) in info.items()}


def _show_cas(lib: Library, rel: str, out, yaw, pitch, zoom, width, height, background, do_save) -> dict:
    part = cas_model(lib, rel)
    from ..anim import casgeo
    a = lib.mesh(rel)
    lo, hi = v3.bounds([part])
    res = {"model": rel, "parts": {o.name: [o.kind] for o in casgeo.objects(a)}, "triangles": len(part.tris),
           "textures": casgeo.materials(a), "size_in_tiles": [round(float(x), 2) for x in hi - lo],
           "moves": any(n.rkeys or n.tkeys for n in a.nodes), "notes": lib.notes}
    if out and do_save:
        from .api import _write_out
        pic = shoot([part], (width, height), _camera(yaw, pitch, zoom), background=_background(background))
        res["wrote"] = _write_out(out, png(pic))
    return res


def png(pic: np.ndarray) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.fromarray(pic).save(b, "PNG")
    return b.getvalue()


def models_show(mod, what: str, faction: str = "", out=None, picks: Optional[Dict[str, object]] = None, weapons: str = "primary",
                pose: str = "", at: float = 0.0, level: int = 0, lod: int = 0, mount: Optional[str] = None,
                yaw: float = -25, pitch: float = 8, zoom: float = 1, width: int = 700, height: int = 800, background=None,
                base_data=None, game=None, do_save: bool = True, ship: str = "") -> dict:
    """A unit (type or dictionary name) or battle model in a faction's textures: what it is made of, and its picture as a
    PNG when out is given. what may also be a campaign map model, data/models_strat/....cas. picks: {part: variation's
    name or number, or none}. pose: a slot of its skeleton. mount: one of descr_mount.txt, or none; a unit's own unless
    given. A siege unit is drawn with its engine; a ship as on the campaign map (ship: another model for it)."""
    lib = library(mod, base_data, game)
    if what.strip().lower().endswith(".cas"):
        return _show_cas(lib, what.strip(), out, yaw, pitch, zoom, width, height, background, do_save)
    w, u = look_up(lib, what, level)
    f = faction or (u.owners[0] if u and u.owners else "") or next(iter(w.figure), "")
    ride = (u.mount if u else "") if mount is None else "" if mount.lower() == "none" else mount
    if not (16 <= width <= 4096 and 16 <= height <= 4096):
        raise ValueError("width and height go from 16 to 4096")
    parts = unit_parts(lib, w, u, f, ride, ship, picks=picks, weapons=weapons, slot=pose, at=min(max(at, 0.0), 1.0), lod=lod)
    pic = shoot(parts, (width, height), _camera(yaw, pitch, zoom), background=_background(background))
    ml = lib.mesh(w.lods[min(lod, len(w.lods) - 1)][0]) if w.lods else None
    sk = lib.skeletons.get(w.stands[0][1]) if w.stands else None
    res = {"model": w.name, "unit": u.name if u else None, "armour_levels": u.models if u else [], "faction": f, "mount": ride or None,
           "engine": (u.engine if u else "") or None,
           "files": [x for x, _d in w.lods], "parts": v3.groups(ml.meshes[0]) if isinstance(ml, mesh_mod.MeshList) else {},
           "triangles": len(parts[0].tris), "poses": sorted(e.word for e in sk.slots) if sk else [],
           "textures_for": list(w.figure), "notes": lib.notes}
    if out and do_save:
        from .api import _write_out
        b = io.BytesIO()
        from PIL import Image
        Image.fromarray(pic).save(b, "PNG")
        res["wrote"] = _write_out(out, b.getvalue())
    return res


def models_cards(mod, units_: Optional[List[str]] = None, faction: Optional[str] = None, kinds=("card", "info"),
                 overwrite: bool = False, background=None, yaw: float = -25, pitch: float = 4, weapons: str = "primary",
                 most: int = 300, base_data=None, game=None, do_save: bool = False, ship: str = "") -> dict:
    """Unit cards and info pictures drawn from the units' own models, for every owner; only those that are missing
    unless overwrite. background: a colour (#76685A) or a picture for the info pictures; cards stay see-through.
    Siege units are drawn with their engine, ships as on the campaign map: there is one for each faction, so give ship (a name
    in descr_model_strat.txt, or a .cas) for another."""
    from .api import _commit
    lib = library(mod, base_data, game)
    names, cultures = factions(lib.m)
    if faction and faction.lower() not in {n.lower() for n in names}:
        raise ValueError(f"no faction {faction}")
    bad = set(kinds) - {"card", "info"}
    if bad or not kinds:
        raise ValueError("kinds are card and info")
    files, made, left = cards(lib, names, cultures, units_, faction, tuple(kinds), overwrite, _camera(yaw, pitch, 1),
                              _background(background), weapons, most, ship)
    extra = {"made": len(made), "pictures": made[:300], "left": left[:300], "notes": lib.notes[:100]}
    if not files:
        return {**extra, "changes": [], "next": "Nothing to draw: every picture is there. Use overwrite to draw them again."}
    said = [f"{x['file']}: {'new' if x['new'] else 'drawn again'} from the model of {x['unit']}" for x in made]
    return _commit(lib.m, files, f"{len(files)} unit pictures drawn from models", said, True, do_save, extra,
                   (left + lib.notes)[:12])


def mixed(lib: Library, name: str, base: str, take: Dict[str, List[str]], factions_=None, weapons_from: str = "", drop=(),
          folder: str = "", sprites: bool = True, skin: str = ""):
    """mixparts.build, and what goes in battle_models.modeldb: (files, new model, facts, warnings, own)"""
    from ..studio.formats.modeldb import ModelDb, serialize
    from . import mixparts
    m = lib.m
    p = m.find("unit_models/battle_models.modeldb")
    if p is None:
        raise ValueError("there is no battle_models.modeldb; parts are mixed for Medieval II only")
    if name.lower() in lib.worn():
        raise ValueError(f"there is a battle model {name} already")
    files, new, facts, warn = mixparts.build(lib, name, base, take, factions_, weapons_from, drop, folder, skin)
    there = [f for f in files if m.find(f[5:], own=True)]
    if there:
        raise ValueError(f"{there[0]} is there already; give the model another name")
    facts["sprites"] = 0
    if sprites:
        from dataclasses import replace
        from . import sprites as sp
        try:
            drawn, said = sp.for_model(lib, mixparts.worn(new), sp.rider_of(lib, facts["base"]))
            new = replace(new, textures=[replace(t, sprite=said.get(t.faction, t.sprite)) for t in new.textures])
            files.update({f"data/{k}": b for k, b in drawn.items()})
            facts["sprites"] = sum(1 for k in drawn if k.endswith(".spr"))
        except ValueError as e:
            warn.append(f"no sprite of its own, so from far away it looks like {facts['base']}: {e}")
    db = ModelDb.read(p)
    db.append([serialize(new, new.name)])
    own = m.is_own(p)
    files[m.rel(p) if own else m.data_rel(p)] = db.encode()
    return files, new, facts, warn, own


def models_mix(mod, name: str, base: str, take: Optional[Dict[str, List[str]]] = None, drop=(), factions_: Optional[List[str]] = None,
               weapons_from: str = "", folder: str = "", out=None, base_data=None, game=None, do_save: bool = False,
               sprites: bool = True, skin: str = "") -> dict:
    """A new battle model from parts of several: base's, with the parts in take ({model: [parts]}; a model can be a Milkshape
    .ms3d file, whose picture is beside it or in skin) put in, and those in
    drop left out. New .mesh files, textures, sprites for far away and an entry in battle_models.modeldb. out: a PNG of it, also in a dry
    run. Not proven in the game; the result says so."""
    from .api import _commit, _write_out
    from . import mixparts
    lib = library(mod, base_data, game)
    files, new, facts, warn, own = mixed(lib, name, base, take or {}, factions_, weapons_from, drop, folder, sprites, skin)
    extra = {**facts, "warnings": warn, "game_ready": False, "about_that": mixparts.NOT_READY,
             "next": f"Give it to a unit: put {name} in its soldier line (and armour_ug_models), with the unit form."}
    if out:
        from PIL import Image
        b = io.BytesIO()
        pic = shoot(lib.parts(mixparts.worn(new), new.textures[0].faction), (700, 800), v3.Camera(yaw=-25))
        Image.fromarray(pic).save(b, "PNG")
        extra["picture"] = _write_out(out, b.getvalue())
    said = [f"{f}: {'the new entry ' + name if f.endswith('.modeldb') else 'new'}" for f in files]
    return _commit(lib.m, files, f"battle model {name} from parts of {facts['base']}, {', '.join(facts['from'])}".rstrip(", "),
                   said, own, do_save, extra, [mixparts.NOT_READY, *warn])
