"""The files behind Medieval II's battle maps of settlements, forts and buildings: is each set complete? Reading only.

A settlement's battle model is a set of files with one name. Facts this rests on, for M2EX:
- packagedb.txt names the folders under data that are searched for .worldpkgdesc files, the mod's and the game's together.
- A .worldpkgdesc says what a model is for (category, culture, type, ...) and which .world it is. A few may share one .world.
- The .world names its .worldterrain, .worldpathfinding, .worldvegetation and .animinstances files itself; an empty name means
  it has none. The .worldcollision is found by the .world's own name.
- For a battle the game looks for category settlement with the settlement's level and its culture (descr_cultures.txt can send
  a culture to another's with package_mapping), first for the surroundings and faction, then "generic". If the culture has
  none it takes any culture's.

Written for TWEX.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import struct
from typing import Dict, List, Optional, Tuple

DESC = ".worldpkgdesc"
PARTS = (".worldterrain", ".worldpathfinding", ".worldvegetation", ".animinstances")
MAGIC = b"serialization::archive"
#: settlement level -> the type a package gives
CITY = {"village": "village", "town": "small_town", "large_town": "large_town", "city": "city", "large_city": "large_city",
        "huge_city": "huge_city"}
CASTLES = ("wooden_castle", "stone_keep", "castle", "fortress", "large_castle")
#: what the engine does when descr_cultures.txt has no package_mapping for these
OLD_MAPPING = {"eastern_european": "northern_european", "greek": "southern_european"}
_REF = re.compile(rb"\.(?:worldterrain|worldpathfinding|worldvegetation|animinstances)", re.I)
_TEX = re.compile(rb"[A-Za-z0-9_][A-Za-z0-9_/\\. ()'-]{2,200}?\.texture", re.I)


class WorldFileError(ValueError):
    pass


@dataclass
class Desc:
    """a .worldpkgdesc"""
    name: str
    category: str
    world: str                                  # path under data
    params: Dict[str, str] = field(default_factory=dict)
    file: str = ""                              # data/... of the .worldpkgdesc
    own: bool = True


def _word(b: bytes, i: int) -> Tuple[str, int]:
    if i + 4 > len(b):
        raise WorldFileError("the file ends too soon")
    n = struct.unpack_from("<I", b, i)[0]
    if n > 1000 or i + 4 + n > len(b):
        raise WorldFileError("a text in it has an impossible length")
    return b[i + 4:i + 4 + n].decode("latin-1"), i + 4 + n


def read_desc(b: bytes) -> Desc:
    if b[4:26] != MAGIC or len(b) < 41:
        raise WorldFileError("it isn't a .worldpkgdesc")
    name, i = _word(b, 37)
    category, i = _word(b, i)
    world, i = _word(b, i + 2)
    if i + 6 > len(b):
        raise WorldFileError("the file ends too soon")
    n = struct.unpack_from("<I", b, i + 2)[0]
    params, i = {}, i + 8
    for _ in range(n):
        k, i = _word(b, i)
        params[k.lower()], i = _word(b, i)
    return Desc(name, category.lower(), world.replace("\\", "/"), params)


def refs(world: bytes) -> List[str]:
    """The files a .world names: its texts are kept with their length before them, so the length tells where one starts."""
    out = []
    for m in _REF.finditer(world):
        for n in range(len(m.group()), 400):
            at = m.end() - n - 4
            if at < 0:
                break
            if struct.unpack_from("<I", world, at)[0] == n:
                text = world[at + 4:m.end()].decode("latin-1").replace("\\", "/")
                if text.isprintable() and text not in out:
                    out.append(text)
                break
    return out


def textures(world: bytes) -> List[str]:
    return sorted({m.group().decode("latin-1").replace("\\", "/").lower() for m in _TEX.finditer(world)})


def folders(mod) -> List[str]:
    out = []
    for d in mod.data_dirs:
        p = d / "packagedb.txt"
        if p.is_file():
            for line in p.read_text("latin-1").splitlines():
                line = line.split(";", 1)[0].strip().replace("\\", "/").removeprefix("./").strip("/")
                if line and line.lower() not in [x.lower() for x in out]:
                    out.append(line)
    return out or ["settlements"]


def descs(mod) -> Tuple[List[Desc], List[Tuple[str, bool, str]]]:
    """(every .worldpkgdesc of the mod and the game, [(file, the mod's own, why it can't be read)])"""
    out, bad, seen = [], [], set()
    for n, d in enumerate(mod.data_dirs):
        for f in folders(mod):
            for p in sorted((d / f).rglob("*")) if (d / f).is_dir() else ():
                rel = p.relative_to(d).as_posix()
                if p.suffix.lower() != DESC or rel.lower() in seen:
                    continue
                seen.add(rel.lower())
                try:
                    x = read_desc(p.read_bytes())
                except WorldFileError as e:
                    bad.append(("data/" + rel, n == 0, str(e)))
                    continue
                x.file, x.own = "data/" + rel, n == 0
                out.append(x)
    for name in mod.pack_names():
        rel = name.removeprefix("data/")
        if rel.endswith(DESC) and rel not in seen:
            p = mod.find(rel)
            if p is not None:
                try:
                    x = read_desc(p.read_bytes())
                except WorldFileError:
                    continue
                x.file, x.own = "data/" + rel, False
                out.append(x)
    return out, bad


def cultures(mod) -> Dict[str, Tuple[str, int]]:
    """culture -> (the culture whose packages it uses, its line)"""
    p = mod.find("descr_cultures.txt")
    out: Dict[str, Tuple[str, int]] = {}
    now = None
    for n, raw in enumerate(p.read_bytes().decode("latin-1").splitlines(), 1) if p else ():
        w = raw.split(";", 1)[0].split()
        if len(w) > 1 and w[0].lower() == "culture":
            now = w[1].lower()
            out[now] = (OLD_MAPPING.get(now, now), n)
        elif len(w) > 1 and w[0].lower() == "package_mapping" and now:
            out[now] = (w[1].lower(), out[now][1])
    return out


def survey(mod, base: bool = False) -> dict:
    """{"sets": rows, "findings": [(severity, code, message, file or None)], "cultures": [...]} for the mod's own sets, or with
    base the game's too."""
    all_, bad = descs(mod)
    found: List[Tuple[str, str, str, Optional[str]]] = []
    for f, own, why in bad:
        if own or base:
            found.append(("error", "battlemap.desc_unreadable", f"{f}: {why}. The game can't use this model.", f))
    rows, seen_world, taken = [], {}, {}
    for d in all_:
        if not (d.own or base):
            continue
        w = mod.find(d.world)
        missing: List[str] = []
        if w is None:
            missing = [d.world]
            found.append(("error", "battlemap.world_missing", f"{d.file} is for {d.world}, which isn't there. A battle that picks "
                          "this model has nothing to load.", d.file))
        else:
            key = str(w).lower()
            if key not in seen_world:
                raw = w.read_bytes()
                need = refs(raw)
                collision = d.world[:d.world.rfind(".")] + ".worldcollision"
                gone = [x for x in need + [collision] if mod.find(x) is None]
                seen_world[key] = (need, gone, [x for x in textures(raw) if mod.find(x) is None and mod.find("blockset/textures/"
                                                + x.rsplit("/", 1)[-1]) is None])
                for x in gone:
                    found.append(("error", "battlemap.part_missing", f"{d.world} needs {x}, which isn't there.", d.file))
                tex = seen_world[key][2]
                if tex:
                    found.append(("warning", "battlemap.texture_missing", f"{d.world} names {len(tex)} texture(s) that aren't there: "
                                  + ", ".join(tex[:4]) + (" ..." if len(tex) > 4 else "") + ".", d.file))
            missing = seen_world[key][1]
        rows.append({"name": d.name, "for": d.category, **{k: v for k, v in d.params.items() if k in ("culture", "type", "size")},
                     "world": d.world, "complete": not missing, "missing": missing, "file": d.file, "own": d.own})
        taken.setdefault((d.category, tuple(sorted(d.params.items())), d.name.lower()), []).append(d)
    for (category, params, name), many in taken.items():
        own = [d for d in many if d.own]
        if len(many) > 1 and own:
            found.append(("warning", "battlemap.same_twice", f"{len(many)} .worldpkgdesc files describe the same model, {many[0].name} "
                          f"({category} {dict(params).get('type', '')}), such as {own[0].file}"
                          + (f" and {own[1].file}" if len(own) > 1 else "") + ". They look like copies whose contents weren't changed, "
                          "so the buildings they were made for don't get a model of their own.", own[0].file))
    named, idle = {d.world.lower() for d in all_}, []
    for f in folders(mod):
        for p in sorted((mod.data / f).rglob("*.world")) if (mod.data / f).is_dir() else ():
            if p.relative_to(mod.data).as_posix().lower() not in named:
                idle.append("data/" + p.relative_to(mod.data).as_posix())
    if idle:
        found.append(("warning", "battlemap.not_named", f"{len(idle)} .world file(s) are in no .worldpkgdesc, so the game never uses "
                      "them: " + ", ".join(idle[:4]) + (" ..." if len(idle) > 4 else "") + ".", idle[0]))
    have = {(d.params.get("culture", "").lower(), d.params.get("type", "").lower()) for d in all_
            if d.category == "settlement" and d.params.get("environment", "generic").lower() == "generic"}
    table = []
    if any(not d.own for d in all_) or len(have) > 6:               # without the game's own sets nothing can be said
        for c, (use, line) in cultures(mod).items():
            types = {t for k, t in have if k == use}
            lack = [t for t in (*CITY.values(), *CASTLES) if t not in types]
            table.append({"culture": c, "uses": use, "lacks": lack})
            if not types:
                found.append(("warning", "battlemap.culture_without", f"The culture {c} has no battle maps for its settlements, so the "
                              "game takes any culture's. A line \"package_mapping middle_eastern\" (or another culture that has "
                              f"them) in its block of descr_cultures.txt (line {line}) chooses which.", "data/descr_cultures.txt"))
    return {"sets": rows, "findings": found, "cultures": table}


def battles_maps(mod, base_data=None, game=None, match: str = "", everything: bool = False, limit: int = 300) -> dict:
    """The battle map sets (.worldpkgdesc and .world with what belongs to it) the mod brings, whether each is complete, and the
    cultures without any for their settlements. everything: the game's own too. match: only those with this in them."""
    from ..campaign.api import _open
    m, g = _open(mod, base_data, game)
    if g != "m2ex":
        raise ValueError("Only Medieval II keeps its battle maps in .world files.")
    s = survey(m, everything)
    rows = [r for r in s["sets"] if match.lower() in " ".join(map(str, r.values())).lower()]
    return {"sets": len(rows), "complete": sum(r["complete"] for r in rows), "maps": rows[:limit], "cultures": s["cultures"],
            "findings": [{"severity": a, "code": b, "message": c, "file": d} for a, b, c, d in s["findings"]],
            "note": "" if m.base_data else "Give the game folder as base data: a mod may leave part of a set to the game."}


def run(c) -> None:
    """twex check, rule group "battlemap" """
    for sev, code, msg, f in survey(c.mod)["findings"]:
        c.add(code, sev, msg, c.mod.find(f[5:]) if f else None)
