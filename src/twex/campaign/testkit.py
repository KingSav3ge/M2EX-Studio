"""Small mods to try in the game what TWEX can't prove without it: one folder per feature, each with a list of what to look for.

Every mod is made from the game's own data folder and holds only the files the feature changes. The change is made with the
same function as everywhere else in TWEX. Nothing is put in the game folder and the game isn't started.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX.
"""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import tempfile
from typing import Dict, List, Optional

NOTHING_WRONG = "system.log.txt, beside the game's exe, has no error lines that a start without the mod doesn't have"


class _Kit:
    def __init__(self, base: Path, root: Path, game: str):
        self.base, self.root, self.game = base, root, game
        self.at = dict(base_data=str(base), game=game)

    def m(self):
        from .api import _open
        return _open(self.root, str(self.base), self.game)[0]

    def own(self, *rels: str) -> None:
        """copies files of the game into the mod, so that they can be changed there"""
        for rel in rels:
            p = self.m().find(rel)
            if p is None:
                raise ValueError(f"{rel} isn't in {self.base}")
            to = self.root / "data" / rel
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(p.read_bytes())

    def own_map(self) -> str:
        """the campaign map and the first campaign"""
        from ..mod import Mod
        src = Mod(self.base)
        c = src.default_campaign()
        for part in ("base", f"campaign/{c}"):
            folder = src.data / "world" / "maps" / part
            if not folder.is_dir():
                raise ValueError(f"{folder} isn't there: the game's data has to be unpacked for this one")
            for p in folder.iterdir():
                if p.is_file() and p.suffix.lower() in (".txt", ".tga", ".hgt", ".xml", ".dds"):
                    to = self.root / "data" / "world" / "maps" / part / p.name
                    to.parent.mkdir(parents=True, exist_ok=True)
                    to.write_bytes(p.read_bytes())
        self.own_names(src, c)
        return c

    def own_names(self, src, campaign: str) -> None:
        """the regions' and settlements' shown names, as text also where the game only has them compiled"""
        from ..formats.strings import decode_txt
        from ..studio.formats import stringsbin
        for name in dict.fromkeys(f"{c}_regions_and_settlement_names.txt" for c in ("imperial_campaign", campaign)):
            to = self.root / "data" / "text" / name
            p, packed = src.find(f"text/{name}") or src.find(f"text/english/{name}"), src.find(f"text/{name}.strings.bin")
            if p is None and packed is None:
                continue
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(b"\xff\xfe" + decode_txt(p.read_bytes()).lstrip("\ufeff").encode("utf-16-le") if p is not None else
                           stringsbin.to_txt(stringsbin.read(packed.read_bytes()), f"from {packed.name} by TWEX"))


def _mixed_model(k: _Kit):
    """A battle model mixed from two, with sprites of its own"""
    from . import models as mo
    lib = mo.library(k.root, **{"base_data": str(k.base), "game": k.game})
    foot = [u for u in mo.units(lib.m).values() if u.category == "infantry" and u.models and u.owners and not u.engine]
    worn, tries = lib.worn(), 0
    plain = sorted(foot, key=lambda u: "militia" not in u.name.lower())                 # a plain man with a knight's head shows best
    rich = sorted(foot, key=lambda u: "dismounted" not in u.name.lower())
    for u in plain:
        base = worn.get(u.models[0].lower())
        if base is None or not base.lods or not base.figure:
            continue
        for v in rich:
            if v is u or v.models[0].lower() == u.models[0].lower() or not set(v.owners) & set(u.owners):
                continue
            tries += 1
            if tries > 60:
                raise ValueError("no two foot soldiers of the game fit together")
            try:
                have, other = (_heads(lib, x.models[0]) for x in (u, v))
                if not have or not other:
                    continue
                figures = {f.lower() for f in base.figure}
                both = [o for o in u.owners if o in v.owners and o.lower() in figures and o.lower() != "slave"][:3]
                owner = both[0]
                r = mo.models_mix(k.root, "twex_mixed", u.models[0], take={v.models[0]: other}, factions_=both, do_save=True, **k.at)
            except (ValueError, IndexError):
                continue
            k.own("export_descr_unit.txt")
            p = k.root / "data" / "export_descr_unit.txt"
            p.write_bytes(_wears(p.read_bytes(), u.name, "twex_mixed"))
            return (f"{u.name} wears a new model: {u.models[0]} with the {', '.join(other)} of {v.models[0]}",
                    [("in a custom battle", f"Custom battle, {owner}, unit {u.name}. The men have the {', '.join(other).lower()} of {v.name} on the "
                      f"body of {u.name}, with the right pictures on both"),
                     ("close up", "No gap or flicker at neck, wrists and waist; nobody stands with the arms spread; weapons and shields sit in the hands"),
                     ("moving", "They walk, run, fight, fall and die like other men"),
                     ("far away", "Zoom out until the men turn into flat pictures: they keep their colours and size, face the way they walk, and "
                                  f"don't flicker ({r['sprites']} sprite file(s) drawn by TWEX)"),
                     ("other units", "Units beside them look as always")])
    raise ValueError("no two foot soldiers of the game fit together")


def _heads(lib, name: str) -> List[str]:
    from . import mixparts
    return [g for g in mixparts.parts_of(lib, name) if re.match(r"(head|helmet|hat|hood)", g, re.I)]


def _wears(data: bytes, unit: str, model: str) -> bytes:
    """export_descr_unit.txt with another model for one unit, on foot at every armour level"""
    out, here = [], False
    for ln in data.split(b"\n"):
        w = ln.split(b";")[0].split(None, 1)
        if len(w) == 2 and w[0].lower() == b"type":
            here = w[1].strip().decode("latin-1").lower() == unit.lower()
        elif here and len(w) == 2 and w[0].lower() in (b"soldier", b"armour_ug_models"):
            old = w[1].rstrip(b"\r")
            new = [model.encode()] * len(old.split(b",")) if w[0].lower() != b"soldier" else [model.encode()] + old.split(b",")[1:]
            sep = b"," if w[0].lower() == b"soldier" else b", "
            ln = ln.replace(old, sep.join(new), 1)
        out.append(ln)
    return b"\n".join(out)


def _own_place(k: _Kit):
    """A settlement with a campaign map model of its own"""
    from .places import places_set, places_show
    k.own_map()                                         # only to find the places; the game's own map stays in use
    ps = [p for p in places_show(k.root, "settlement", limit=100000, **k.at)["places"] if p["models"] and p["owner"] not in ("slave", None)] or \
        places_show(k.root, "settlement", limit=100000, **k.at)["places"]
    if not ps:
        raise ValueError("no settlement has a model TWEX can find")
    p = ps[0]
    other = next((q["models"][0] for q in ps if q["models"] and q["models"][0].lower() != p["models"][0].lower()), p["models"][0])
    places_set(k.root, p["place"], other, size=1.8, turn=45, do_save=True, **k.at)
    shutil.rmtree(k.root / "data" / "world" / "maps")
    return (f"{p['town']} ({p['place']}) looks like {Path(other).stem}, larger and turned",
            [("the settlement", f"Start a campaign as {p['owner']} and look at {p['town']}, tile {p['tile'][0]},{p['tile'][1]}: a {Path(other).stem.replace('_', ' ')}, "
              "nearly twice the size and turned by 45 degrees, and not the usual model under it"),
             ("only that one", "Other settlements look as always"),
             ("it still works", "Click it, open its scroll, move an army in and out, end the turn: the model stays"),
             ("after loading", "Save, go back to the menu and load: the model is still there")])


def _renamed(k: _Kit):
    """A faction with another internal name"""
    from .api import _factions, faction_rename
    from ..mod import Mod
    k.own_map()
    m = k.m()
    have = [f.name for f in _factions(m)[2] if f.name.lower() not in ("slave", "papal_states", "mongols", "timurids", "aztecs", "romans_senate")]
    strat = m.campaign_file(m.default_campaign(), "descr_strat.txt").read_text("latin-1")
    free = re.search(r"^\s*playable\b(.*?)^\s*end\b", strat, re.S | re.M | re.I)
    old = next((f for f in have if not free or re.search(rf"^\s*{re.escape(f)}\s*$", free.group(1), re.M | re.I)), None)
    if old is None:
        raise ValueError("no playable faction to rename")
    for p in Mod(k.base).data.rglob("*.txt"):                                       # every plain list that names it
        rel = p.relative_to(Mod(k.base).data).as_posix()
        if rel.lower().startswith(("descr_", "export_", "text/", "world/maps/campaign/")) and p.stat().st_size < 12_000_000 and \
                not (k.root / "data" / rel).exists() and re.search(rf"(?i)(?<![a-z0-9_]){re.escape(old)}(?![a-z0-9])", p.read_bytes().decode("latin-1")):
            k.own(rel)
    db = m.find("unit_models/battle_models.modeldb")
    if db is not None:
        k.own("unit_models/battle_models.modeldb")
    new = (old[:12] + "_twex")
    faction_rename(k.root, old, new, do_save=True, **k.at)
    return (f"the faction {old} is called {new} in the files",
            [("the menu", f"New campaign: the faction is in the list with its usual name, symbol, pictures and description (inside it is now {new})"),
             ("the campaign", "Its settlements, family, armies, colours, captains' cards and banners are as before"),
             ("recruiting", "Its settlements offer its usual units and buildings, with their pictures"),
             ("a battle", "Fight one with it: its men have their own colours, not another faction's, and the speeches and voices are there"),
             ("a few turns", "End ten turns: it acts, gets missions and marries as before")])


def _joined(k: _Kit):
    """Two neighbouring regions joined"""
    from .api import regions_merge, settlements_show
    c = k.own_map()
    rows = settlements_show(k.root, campaign=c, **k.at)["settlements"]
    owner = {r["region"]: r["faction"] for r in rows}
    many = [f for f in owner.values()]
    from ..studio.edit import mapops
    from ..studio.edit.mapdoc import MapDoc
    doc = MapDoc(k.root, c)
    # a rebel region if there is one, else one of a faction that keeps others; never a faction's first (its capital)
    spare = [r for i, (r, f) in enumerate(owner.items()) if many.count(f) > 1 and f in many[:i]]
    for x in sorted(spare, key=lambda r: owner[r] != "slave"):
        for into, touch in sorted(mapops.neighbours(doc, x), key=lambda q: (owner.get(q[0]) == "slave", -q[1])):
            if touch < 3 or into not in owner:
                continue
            region = doc.region_named[x]
            try:
                regions_merge(k.root, x, into, do_save=True, campaign=c)
            except ValueError:
                continue
            return (f"{x} is part of {into}",
                    [("it starts", "The campaign loads (the first time takes longer: the game builds its map again)"),
                     ("the map", f"{region.settlement} is gone, its land has the border and colour of {into}, also on the small map"),
                     ("walking", "An army can cross the joined land; nothing stops it where the old border was"),
                     ("a few turns", "End ten turns; look at the scroll of the settlement that got the land"),
                     ("after loading", "Save, go back to the menu and load")])
    raise ValueError("no two neighbouring regions could be joined")


def _copied(k: _Kit):
    """A second campaign, copied from the first"""
    from .api import campaigns_new
    c = k.own_map()
    r = campaigns_new(k.root, "twex_copy", c, "TWEX copy", "A copy of the first campaign, made to try copying.", do_save=True, **k.at)
    return (f"a second campaign, {r['campaign']}, copied from {c}",
            [("the menu", "Single player, custom campaigns: TWEX copy is there with its name and text, and the first campaign is still where it was"),
             ("it starts", "It loads with every faction, settlement and army of the first"),
             ("a few turns", "End five turns; events and missions of the campaign script come as in the first"),
             ("both saves", "Save in both campaigns; each save loads into its own")])


def _larger(k: _Kit):
    """The campaign map with sea and land added at the sides"""
    from .api import map_resize
    c = k.own_map()
    map_resize(k.root, north=8, south=4, west=6, east=10, campaign=c, do_save=True)
    return ("the map has 8 more rows in the north, 4 in the south, and 6 and 10 more columns in the west and east",
            [("it starts", "The campaign loads (the first time takes longer: the game builds its map again)"),
             ("everything is in its place", "Settlements, ports, armies, resources, rivers and roads are where they belong on the land; ships are on the sea"),
             ("the new edge", "The camera goes to the new edges; the added strip continues what was at the edge"),
             ("the small map", "It fits the map: click a place on it and the camera goes there"),
             ("walking", "An army and a ship can move into the added strip"),
             ("a few turns", "End ten turns, save and load")])


FEATURES = {"mixed-model": _mixed_model, "own-place-model": _own_place, "renamed-faction": _renamed, "joined-regions": _joined,
            "copied-campaign": _copied, "larger-map": _larger}


def kits(parent, base_data, which: Optional[List[str]] = None, game: Optional[str] = None, do_save: bool = False) -> dict:
    """The mods in parent, one per feature (FEATURES). base_data is the game folder, with its data unpacked."""
    from .. import actions, modnew, save
    from ..games import get_game
    from .api import _open
    parent = Path(parent)
    if not parent.is_dir():
        raise ValueError(f"{parent} isn't a folder")
    if not base_data or not Path(base_data).is_dir():
        raise ValueError("give the game folder as base data: the test mods are made from the game's own files")
    base = Path(base_data)
    which = list(which or FEATURES)
    for w in which:
        if w not in FEATURES:
            raise ValueError(f"no test {w}; there are {', '.join(FEATURES)}")
    g = get_game(game or _open(base, None, None)[1])
    files: Dict[str, bytes] = {}
    made, left = [], []
    for w in which:
        name = "twex_test_" + w.replace("-", "_")
        if (parent / name).exists():
            left.append(f"{w}: {parent / name} is there already")
            continue
        with tempfile.TemporaryDirectory(prefix="twex_kit_") as t:
            root = Path(t) / name
            for rel, data in modnew.launcher(name, g).items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(data)
            (root / "data").mkdir(exist_ok=True)
            try:
                what, tests = FEATURES[w](_Kit(base, root, g.id))
            except (ValueError, OSError, KeyError) as e:
                left.append(f"{w}: {e}")
                continue
            tests = tests + [("the log", NOTHING_WRONG)]
            own = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and ".twex" not in p.parts}
        own["WHAT-TO-LOOK-FOR.txt"] = _list(name, w, what, tests, g)
        files.update({f"{name}/{rel}": data for rel, data in own.items()})
        made.append({"test": w, "folder": str(parent / name), "what": what, "files": len(own),
                     "megabytes": round(sum(map(len, own.values())) / 1e6, 1), "look_for": [f"{a}: {b}" for a, b in tests]})
    p = save.plan_files(parent, files, "test mods: " + ", ".join(x["test"] for x in made), {})
    return actions.commit(p, do_save, {"mods": made, "left": left, "notes": [
        "TWEX has put nothing in the game folder and hasn't started the game. To try one, copy its folder into the game's "
        + ("mods folder" if g.id == "m2ex" else "folder") + " and start its .bat.",
        "They hold copies of the game's own files, so keep them to yourself."]})


def _list(name: str, test: str, what: str, tests, g) -> bytes:
    where = f"{g.base_game}/mods/{name}" if g.id == "m2ex" else f"{g.base_game}/{name}"
    rows = [f"TWEX test: {test}", "=" * 60, "", f"What was changed: {what}.", "", f"1. Copy this folder to {where}", f"2. Start {name}.bat",
            "3. Go through the list; write yes or no before each line.", ""]
    rows += [f"[   ] {a}: {b}" for a, b in tests]
    rows += ["", "This mod holds copies of the game's own files. Keep it to yourself, and delete the folder when you are done.", ""]
    return "\r\n".join(rows).encode("utf-8")
