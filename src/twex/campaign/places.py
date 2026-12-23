"""A model of its own for one place on the campaign map, and the map's bridge models.

The game chooses a settlement's, port's, fort's or watchtower's model by culture and level, and a resource's by its kind.
M2EX and REX scripts can set the model of one tile (game.models.setOnTile), draw one over it (addLayerOnTile) or stand one
on empty ground (drawAt). The engine doesn't keep that in a save, so the script written here sets it again every time the
campaign map opens. That script is also where TWEX keeps the list: one line a place.

Bridges have no such call: every bridge over a road of one kind has the same model, one of three files.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
"""
from __future__ import annotations

from dataclasses import dataclass
import io
import math
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from ..anim import cas, casgeo
from . import map3d
from . import models as mo

NAME = "twex_places.nut"
MARK = "// twex places: made by TWEX."
OWN = "data/models_strat/own"
BRIDGES = {"dirt": "bridge_dirt.cas", "stone": "bridge_stone.cas", "highway": "bridge_highway.cas"}
BRIDGE_DIR = "data/terrain/aerial_map/bridges"
FIRST_ID = 41000
HOW = ("instead", "also", "alone")
NOT_READY = ("Not proven in the game: look at the place on the campaign map, and in the log for lines that start with "
             "[TWEX PLACES].")


@dataclass
class Row:
    kind: str                   # settlement, port, fort, watchtower, resource; scenery for empty ground
    place: str                  # its name, for people and for the check
    x: int
    y: int
    how: str                    # instead of the game's model, also (over it), or alone (scenery)
    model: str
    second: str = ""            # a fort's walls or a port's dock
    size: str = ""              # the map's size in tiles: another campaign's map is left alone

    def line(self) -> str:
        return (f'    {{ kind = "{self.kind}", place = "{self.place}", x = {self.x}, y = {self.y}, how = "{self.how}", '
                f'model = "{self.model}", second = "{self.second}", map = "{self.size}" }}')


ROW = re.compile(r'^\s*\{ kind = "(\w+)", place = "([^"]*)", x = (\d+), y = (\d+), how = "(\w+)", model = "([^"]*)", '
                 r'second = "([^"]*)", map = "([^"]*)" \}\s*$')


def script_rel(m, game: str) -> str:
    # a mod with the compat loader keeps each engine's scripts in script/<engine>
    return f"script/{game}/{NAME}" if (m.root / "script/modules/00_compat.nut").is_file() else f"script/modules/{NAME}"


def rows(m, game: str) -> List[Row]:
    p = m.root / script_rel(m, game)
    return read(p) if p.is_file() else []


def read(p: Path) -> List[Row]:
    text = p.read_text(encoding="utf-8")
    if MARK not in text:
        raise ValueError(f"{p.name} is there but TWEX didn't make it; rename it first")
    out = []
    for line in text.split("local PLACES = [", 1)[-1].split("\n]", 1)[0].splitlines():
        if not line.strip():
            continue
        g = ROW.match(line)
        if not g:
            raise ValueError(f"{p.name}: TWEX can't read this line: {line.strip()[:120]}")
        out.append(Row(g[1], g[2], int(g[3]), int(g[4]), g[5], g[6], g[7], g[8]))
    return out


def script(rs: List[Row]) -> bytes:
    rs = sorted(rs, key=lambda r: (r.kind, r.place.lower(), r.x, r.y))
    return ("""// twex_places.nut - models of their own for single places on the campaign map.
""" + MARK + """ Change it with TWEX (Campaign editors, Map in 3D) or `twex places`; keep one place a line.
//
// The engine doesn't keep these in a save, so they are set again each time the campaign map opens.
// how: "instead" of the game's model, "also" drawn over it, "alone" on empty ground.
// Console: sq ::twex_places()   set them again now and say what happened

local FIRST_ID = """ + str(FIRST_ID) + """
local PLACES = [
""" + "\n".join(r.line() for r in rs) + """
]

local function log(m) { println("[TWEX PLACES] " + m) }

local function put() {
    local size = "" + ::stratMap.width() + "x" + ::stratMap.height()
    local ids = {}
    local next = FIRST_ID
    local done = 0
    local failed = 0
    foreach (p in PLACES) {
        if (p.map != size) continue
        try {
            local town = p.kind == "settlement" || p.kind == "fort" || p.kind == "port"
            foreach (path in [p.model, p.second]) {
                local key = path + (town ? "|town" : "")
                if (path == "" || (key in ids)) continue
                ::game.models.stopDrawing(next)     // else the map draws a lone model once more at each opening
                ids[key] <- ::game.models.add(path, next, town) ? next : -1
                next++
            }
            local tail = town ? "|town" : ""
            local id = ids[p.model + tail]
            local id2 = p.second == "" ? id : ids[p.second + tail]
            local ok = false
            if (id >= 0) {
                if (p.how == "instead") ok = ::game.models.setOnTile(p.x, p.y, id, id2)
                else if (p.how == "also") ok = ::game.models.addLayerOnTile(p.x, p.y, id)
                else ok = ::game.models.drawAt(id, p.x, p.y, 1.0)
            }
            if (ok) done++
            else { failed++; log("not set: " + p.kind + " " + p.place + " at " + p.x + ", " + p.y + " (" + p.model + ")") }
        } catch (e) { failed++; log("failed: " + p.kind + " " + p.place + ": " + e) }
    }
    log(done + " places set, " + failed + " not")
    return failed == 0
}

::twex_places <- function() { return put() }

::events.on("campaignMapLoaded", function(...) { put() })
""").encode("utf-8")


# ---------------------------------------------------------------------------
# a model, its pictures, and changes to it

def source(lib: mo.Library, what: str) -> str:
    """The model somebody named: a file on the disk, or a path in the mod or the game (data/models_strat/...)."""
    t = what.strip().strip('"')
    if not t.lower().endswith(".cas"):
        raise ValueError("the model is a .cas file")
    p = Path(t)
    if p.is_absolute():
        if not p.is_file():
            raise ValueError(f"{t} isn't there")
        # one of the mod's own files is better called by its place in the mod
        return "data/" + p.resolve().relative_to(lib.m.data.resolve()).as_posix() if lib.m.is_own(p) and \
            p.resolve().is_relative_to(lib.m.data.resolve()) else p.as_posix()
    t = t.replace("\\", "/")
    t = t if t.lower().startswith("data/") else f"data/{t}"
    if lib.m.find(t[5:]) is None:
        raise ValueError(f"{t} isn't in the mod or the game")
    return t


def changed(lib: mo.Library, rel: str, size: float = 1.0, turn: float = 0.0, lift: float = 0.0) -> cas.CasAnim:
    a = lib.mesh(rel)
    if not 0.05 <= size <= 20:
        raise ValueError("size goes from 0.05 to 20")
    if (size, turn % 360, lift) != (1.0, 0.0, 0.0):
        a = cas.parse(cas.to_bytes(a), rel)
        try:
            casgeo.place(a, size, turn, lift)
        except casgeo.GeoError as e:
            raise ValueError(f"{rel}: {e}")
    return a


def _picture_file(lib: mo.Library, rel: str, name: str) -> Optional[Path]:
    full = f"{rel.rpartition('/')[0]}/{name.replace(chr(92), '/').strip('/')}"
    for q in (full, full + ".dds", re.sub(r"\.\w+$", ".dds", full)):
        p = Path(q) if Path(q).is_absolute() else lib.m.find(q[5:])
        if p is not None and p.is_file():
            return p
    return None


def copied(lib: mo.Library, rel: str, folder: str, name: str, pictures: str, prefix: str = "", size: float = 1.0,
           turn: float = 0.0, lift: float = 0.0, picture=None) -> Tuple[Dict[str, bytes], List[str]]:
    """({file in the mod: bytes}, notes): the model as folder/name with the pictures it names in the folder pictures."""
    a, notes, files = changed(lib, rel, size, turn, lift), [], {}
    try:
        names, inside = casgeo.materials(a), casgeo.pictures_inside(a)
    except casgeo.GeoError as e:
        raise ValueError(f"{rel}: {e}")
    new: Dict[int, str] = {}
    if picture:
        from PIL import Image
        pic = mo.v3.picture(picture)
        side = [2 ** max(2, min(11, round(math.log2(max(n, 1))))) for n in (pic.shape[1], pic.shape[0])]
        b = io.BytesIO()
        Image.fromarray(pic).resize(side, Image.LANCZOS).save(b, "TGA")
        fresh = f"{prefix}{Path(name).stem}.tga"
        files[f"{pictures}/{fresh}"] = b.getvalue()
    for k, n in enumerate(names):
        if not n or "." not in n or k in inside:
            continue
        if picture:
            new[k] = f"\\textures\\{fresh}"
            continue
        p = _picture_file(lib, rel, n)
        if p is None:
            notes.append(f"the picture {n} of {rel} isn't there, so the model would be white")
            continue
        last = n.replace("\\", "/").rpartition("/")[2]
        # a .dds the engine finds for x.tga is called x.tga.dds or x.dds: keep what follows the name
        tail = p.name[len(last):] if p.name.lower().startswith(last.lower()) else None
        out = f"{prefix}{last}{tail}" if tail is not None else f"{prefix}{Path(last).stem}{p.suffix}"
        files[f"{pictures}/{out}"] = p.read_bytes()
        new[k] = f"\\textures\\{prefix}{last}"
    if new and any(names[k] != v for k, v in new.items()):
        a = cas.parse(cas.to_bytes(a), rel)
        casgeo.retexture(a, new)
    files[f"{folder}/{name}"] = cas.to_bytes(a)
    return files, notes


def _name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "model"


def _bytes(m, rel: str) -> Optional[bytes]:
    p = m.root / rel
    return p.read_bytes() if p.is_file() else None


def _unused(m, before: List[Row], after: List[Row]) -> Dict[str, None]:
    """The files of models TWEX copied that no place uses any more."""
    now = {x.rpartition("/")[0].lower() for r in after for x in (r.model, r.second) if x}
    out: Dict[str, None] = {}
    for r in before:
        for x in (r.model, r.second):
            folder = x.rpartition("/")[0]
            if folder.lower().startswith(OWN + "/") and folder.lower() not in now:
                for p in sorted((m.root / folder).rglob("*")):
                    if p.is_file():
                        out[m.rel(p)] = None
    return out


# ---------------------------------------------------------------------------
# what the command, the tools and the window call

def _world(mod, base_data, game, campaign):
    from .api import _open
    m, g = _open(mod, base_data, game, campaign)
    lib = mo.Library(m)
    return m, g, lib, map3d.World(m, lib, g, campaign)


def _where(world: map3d.World, text: str) -> map3d.Place:
    got = re.fullmatch(r"scenery\s*:\s*(\d+)\s*[, ]\s*(\d+)", text.strip(), re.I)
    if not got:
        return world.find(text)
    x, y = int(got[1]), int(got[2])
    if not (x < world.w and y < world.h):
        raise ValueError(f"the map has tiles 0 to {world.w - 1} and 0 to {world.h - 1}")
    return map3d.Place("scenery", x, y)


def _said(p: map3d.Place) -> str:
    return re.sub(r'["\\]', "", p.name) or f"{p.x},{p.y}"


def places_show(mod, kind: Optional[str] = None, find: Optional[str] = None, own: bool = False, limit: int = 200,
                base_data=None, game=None, campaign=None) -> dict:
    """The places on the campaign map that have a model: settlements, ports, forts, watchtowers and resources, with the
    model the game gives them or the one set with places_set; and what is wrong with those that were set."""
    m, g, lib, world = _world(mod, base_data, game, campaign)
    rs = [r for r in rows(m, g) if r.size == f"{world.w}x{world.h}"]
    at: Dict[Tuple[int, int], List[Row]] = {}
    for r in rs:
        at.setdefault((r.x, r.y), []).append(r)
    ps = world.places()
    count = {k: sum(p.kind == k for p in ps) for k in map3d.KINDS}
    out = []
    for p in ps:
        mine = [r for r in at.get((p.x, p.y), []) if r.kind == p.kind]
        if kind and p.kind != kind or own and not mine or find and not any(
                find.lower() in t.lower() for t in (p.name, p.town, p.owner, *p.models)):
            continue
        out.append({"kind": p.kind, "place": p.name, "town": p.town, "owner": p.owner, "tile": [p.x, p.y],
                    "models": list(p.models), "own": [{"how": r.how, "model": r.model, "second": r.second} for r in mine]})
    if kind in (None, "scenery"):
        out += [{"kind": "scenery", "place": r.place, "town": "", "owner": "", "tile": [r.x, r.y], "models": [],
                 "own": [{"how": r.how, "model": r.model, "second": ""}]} for r in rs if r.kind == "scenery"
                and (not find or find.lower() in (r.place + r.model).lower())]
    bridges = {}
    for k, f in BRIDGES.items():
        q = m.find(f"{BRIDGE_DIR[5:]}/{f}")
        bridges[k] = None if q is None else m.rel(q)
    return {"campaign": world.doc.campaign, "map": [world.w, world.h], "counts": count, "own": len(rs),
            "script": script_rel(m, g) if rs else None, "bridges": bridges, "places": out[:limit], "more": max(len(out) - limit, 0),
            "findings": findings(lib, world, rs), "notes": world.notes[:20]}


def findings(lib: mo.Library, world: map3d.World, rs: List[Row]) -> List[dict]:
    here = {(p.kind, p.x, p.y): p for p in world.places()}
    out = []
    for r in rs:
        who = f"{r.kind} {r.place} ({r.x}, {r.y})"
        p = here.get((r.kind, r.x, r.y))
        if r.kind != "scenery" and p is None:
            out.append({"severity": "warning", "message": f"{who}: no {r.kind} stands on that tile any more, so its model isn't drawn"})
        elif p is not None and r.kind in ("settlement", "port") and _said(p) != r.place:
            out.append({"severity": "warning", "message": f"{who}: the tile is {p.name}'s now"})
        for x in (r.model, r.second):
            if x and lib.m.find(re.sub("^data/", "", x, flags=re.I)) is None:
                out.append({"severity": "error", "message": f"{who}: {x} isn't there"})
    return out


def places_set(mod, place: str, model: str, second: Optional[str] = None, also: bool = False, name: str = "",
               size: float = 1.0, turn: float = 0.0, lift: float = 0.0, picture=None, base_data=None, game=None, campaign=None,
               do_save: bool = False) -> dict:
    """Give one place its own campaign map model. place: a settlement or region name, port:NAME, a tile x,y, or
    scenery:x,y for empty ground. model: a .cas on the disk, or one in the mod or the game (data/models_strat/...).
    second: a fort's walls or a port's dock; the game's own unless given. also: draw it over the game's model instead of
    in its place. size, turn (degrees, clockwise), lift (tiles) and picture change a copy of the model."""
    from .api import _commit
    m, g, lib, world = _world(mod, base_data, game, campaign)
    p = _where(world, place)
    before = rows(m, g)
    here = f"{world.w}x{world.h}"
    files: Dict[str, Optional[bytes]] = {}
    notes: List[str] = []

    def bring(what: str, label: str, edits: dict) -> str:
        rel = source(lib, what)
        if not Path(rel).is_absolute() and not any(edits.values()):
            mo.cas_model(lib, rel)                              # so that a file the game can't read is refused here
            return rel
        folder = f"{OWN}/{label}"
        got, said = copied(lib, rel, folder, f"{label}.cas", f"{folder}/textures", **{k: v for k, v in edits.items() if v})
        files.update(got)
        notes.extend(said)
        return f"{folder}/{label}.cas"
    edits = {"size": size if size != 1.0 else 0, "turn": turn % 360, "lift": lift, "picture": picture}
    label = _name(name or f"{p.kind}_{p.name or 'at'}" + ("" if p.kind in ("settlement", "port") else f"_{p.x}_{p.y}"))
    if also:
        label += "" if name else "_over"
    used = {x.lower() for r in before if (r.x, r.y, r.kind) != (p.x, p.y, p.kind) for x in (r.model, r.second)}
    if f"{OWN}/{label}/{label}.cas" in used:
        raise ValueError(f"another place uses the model {label}; give this one another name")
    how = "alone" if p.kind == "scenery" else "also" if also else "instead"
    first = bring(model, label, edits)
    two = ""
    if how == "instead" and p.kind in ("fort", "port"):
        if second:
            two = bring(second, f"{label}_2", {k: v for k, v in edits.items() if k != "picture"})
        elif len(p.models) > 1:
            two = p.models[1]
            notes.append(f"the {'dock' if p.kind == 'port' else 'walls'} stay the game's: {two}")
        else:
            notes.append(f"the {p.kind} has one model at the start; if it gets a {'dock' if p.kind == 'port' else 'wall'} "
                         "later, the engine draws this model there too unless you give a second one")
    elif second:
        raise ValueError("only a fort (its walls) and a port (its dock) have a second model, and only in place of the game's")
    keep = [r for r in before if not (r.kind == p.kind and (r.x, r.y, r.size) == (p.x, p.y, here) and r.how == how)]
    after = keep + [Row(p.kind, _said(p), p.x, p.y, how, first, two, here)]
    files = {**_unused(m, before, after), **files}
    files[script_rel(m, g)] = script(after)
    files = {k: v for k, v in files.items() if v is None or _bytes(m, k) != v}
    said = [f"{k}: " + ("taken away: no place uses it now" if v is None else
                        f"{p.kind} {_said(p)} ({p.x}, {p.y}) has the model {first}" if k.endswith(NAME) else "new") for k, v in files.items()]
    return _commit(m, files, f"own model for {p.kind} {_said(p)}", said, True, do_save,
                   {"place": {"kind": p.kind, "name": p.name, "town": p.town, "tile": [p.x, p.y], "game_models": list(p.models)},
                    "model": first, "second": two, "how": how, "warnings": notes, "game_ready": False, "about_that": NOT_READY,
                    "own": len(after)}, [NOT_READY, *notes, *lib.notes[:6]])


def places_clear(mod, place: Optional[str] = None, all_: bool = False, base_data=None, game=None, campaign=None,
                 do_save: bool = False) -> dict:
    """Give a place (or all of them) the game's model back, and take away the copied models nothing uses."""
    from .api import _commit
    m, g, lib, world = _world(mod, base_data, game, campaign)
    before = rows(m, g)
    if bool(place) == bool(all_):
        raise ValueError("give a place, or all")
    if all_:
        gone = list(before)
    else:
        got = re.fullmatch(r"(?:(\w+)\s*:\s*)?(\d+)\s*[, ]\s*(\d+)", place.strip())     # a tile may have lost its place
        if got:
            gone = [r for r in before if (r.x, r.y) == (int(got[2]), int(got[3])) and got[1] in (None, r.kind)]
        else:
            p = world.find(place)
            gone = [r for r in before if (r.kind, r.x, r.y) == (p.kind, p.x, p.y)]
        gone = [r for r in gone if r.size == f"{world.w}x{world.h}"]
    if not gone:
        raise ValueError("no place of its own model there" if place else "no place has a model of its own")
    after = [r for r in before if r not in gone]
    files: Dict[str, Optional[bytes]] = dict(_unused(m, before, after))
    files[script_rel(m, g)] = script(after) if after else None
    said = [f"{k}: " + ("taken away" if v is None else "without " + ", ".join(f"{r.kind} {r.place}" for r in gone[:8])) for k, v in files.items()]
    return _commit(m, files, f"the game's model back for {len(gone)} place(s)", said, True, do_save,
                   {"cleared": [f"{r.kind} {r.place} ({r.x}, {r.y})" for r in gone], "own": len(after)})


def places_bridge(mod, kind: str, model: str, size: float = 1.0, turn: float = 0.0, lift: float = 0.0, picture=None,
                  base_data=None, game=None, do_save: bool = False) -> dict:
    """Another model for every bridge of a kind: dirt, stone or highway, after the road that crosses it. For one bridge
    only, set scenery on its tile: it is drawn with the bridge."""
    from .api import _commit, _open
    if kind not in BRIDGES:
        raise ValueError(f"bridges are {', '.join(BRIDGES)}")
    m, _g = _open(mod, base_data, game)
    lib = mo.Library(m)
    rel = source(lib, model)
    target = f"{BRIDGE_DIR}/{BRIDGES[kind]}"
    files, notes = copied(lib, rel, BRIDGE_DIR, BRIDGES[kind], f"{BRIDGE_DIR}/textures", f"own_{kind}_", size, turn, lift, picture)
    new = cas.parse(files[target], target)
    was = m.find(target[5:])

    def box(a):
        lo, hi = mo.v3.bounds([mo._cas_part(a, None)])
        return [round(float(v), 2) for v in hi - lo]
    sizes = {"new": box(new)}
    if was is not None:
        sizes["now"] = box(cas.read(was))
        a, b = sizes["new"][2], sizes["now"][2]
        if not 0.7 * b <= a <= 1.4 * b:
            notes.append(f"it is {a} tiles long and the bridge there now {b}: a bridge runs north to south in its file and spans "
                         f"one river, so try size {b / max(a, 0.01):.2f} or turn 90")
    files = {k: v for k, v in files.items() if _bytes(m, k) != v}
    said = [f"{k}: {'the ' + kind + ' bridge' if k == target else 'its picture'}" for k in files]
    return _commit(m, files, f"another {kind} bridge", said, True, do_save,
                   {"bridge": kind, "file": target, "from": rel, "tiles": sizes, "warnings": notes, "game_ready": False,
                    "about_that": "Not proven in the game: look at a bridge on the campaign map."}, notes)


def map3d_picture(mod, out=None, at: str = "", span: float = 40, yaw: float = 0, pitch: float = 48, colours: str = "land",
                  relief: float = 1, borders: bool = True, rivers: bool = True, kinds: Optional[List[str]] = None,
                  width: int = 1200, height: int = 800, base_data=None, game=None, campaign=None, do_save: bool = True,
                  season: str = "summer", extras: Optional[List[str]] = None) -> dict:
    """A picture of the campaign map in 3D around a place (a name, port:NAME or x,y; the middle of the map unless given),
    span tiles across: the ground from heights, ground types and climates, rivers, borders, what stands on it, and (extras: all
    of mountains, trees, roads, characters unless given) what the game puts over it, in summer or winter."""
    m, g, lib, world = _world(mod, base_data, game, campaign)
    if not (64 <= width <= 4096 and 64 <= height <= 4096):
        raise ValueError("width and height go from 64 to 4096")
    bad = set(kinds or ()) - set(map3d.KINDS)
    if bad:
        raise ValueError(f"no kind {sorted(bad)[0]}; there are {', '.join(map3d.KINDS)}")
    bad = set(extras or ()) - set(map3d.EXTRAS)
    if bad:
        raise ValueError(f"no {sorted(bad)[0]} to draw; there are {', '.join(map3d.EXTRAS)}")
    dress(world, rows(m, g))
    v = view_at(world, at, span, yaw=yaw, pitch=pitch, colours=colours, relief=min(max(relief, 0.0), 20.0), borders=borders,
                rivers=rivers, kinds=tuple(kinds or map3d.KINDS), season=season,
                extras=map3d.EXTRAS if extras is None else tuple(extras))
    parts = map3d.scene(world, v, width, height)
    x0, y0, x1, y1 = map3d.seen(world, v, width, height)
    near = [p for p in world.places() if p.kind in v.kinds and x0 <= p.x < x1 and y0 <= p.y < y1]
    res = {"campaign": world.doc.campaign, "map": [world.w, world.h], "middle": [int(v.x), int(v.y)], "tiles_across": v.span,
           "tiles_drawn": [x0, y0, x1, y1], "places_drawn": {k: sum(p.kind == k for p in near) for k in v.kinds},
           "drawn_as": "models" if v.span <= map3d.MODELS_UP_TO else "pins",
           "season": v.season, "over_the_ground": list(v.extras) if v.span <= map3d.MODELS_UP_TO else [],
           "about_that": "Which trees, rock and road stand where is worked out by the game as it runs: here they are like "
                         "the game's, not the same.",
           "settlements": [p.town or p.name for p in near if p.kind == "settlement"][:60],
           "triangles": sum(len(p.tris) for p in parts), "notes": (world.notes + lib.notes)[:30]}
    if out and do_save:
        from .api import _write_out
        pic = mo.v3.draw(parts, width, height, v.camera(), 2, fixed=(map3d.middle(world, v), width / v.span))
        res["wrote"] = _write_out(out, mo.png(pic))
    return res


def view_at(world: map3d.World, at: str, span: float, **k) -> map3d.View:
    x, y = world.w // 2, world.h // 2
    if at.strip():
        got = re.fullmatch(r"\s*(\d+)\s*[, ]\s*(\d+)\s*", at)
        if got:
            x, y = min(int(got[1]), world.w - 1), min(int(got[2]), world.h - 1)
        else:
            p = world.find(at)
            x, y = p.x, p.y
    return map3d.View(x, y, min(max(float(span), 3.0), 1.2 * max(world.w, world.h)), **k)


def dress(world: map3d.World, rs: List[Row]) -> None:
    """Put the models of their own on the 3D map."""
    world.own, world.over = {}, []
    for r in rs:
        if r.size != f"{world.w}x{world.h}":
            continue
        if r.how == "instead":
            world.own[(r.kind, r.x, r.y)] = tuple(x for x in (r.model, r.second) if x)
        else:
            world.over.append(r)
