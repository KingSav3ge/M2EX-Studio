"""A mod's animations as a whole: which files the engine will read, and how
they fit together. Used by the checks (rule group "anim"), the actions and
the window.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc
from . import pack as pack_mod
from . import skeleton as sk

BATTLE = "descr_skeleton.txt"
EXTRA = "descr_skeleton_ex.txt"          # M2EX and REX: text types on top of either route
FERAL = "descr_skeleton_feral_overrides.txt"   # Rome Remastered: its new and updated skeletons
ENGINES = "descr_engine_skeleton.txt"
MONSTERS = "descr_monsters.txt"          # M2EX monster skeletons built from packed ones
EVENT_WORDS = {"SOUND", "SOUND_BANK", "SHOCKWAVE", "SOUND_VOICE", "SOUND_AMBIENT", "DETACH", "ATTACH"}


def game_key(game: str) -> str:
    return "rex" if game in ("rex", "rtw", "rome") else "m2ex"


def strip_data(path: str) -> str:
    p = path.replace("\\", "/").strip()
    return p[5:] if p.lower().startswith("data/") else p


@dataclass
class Packs:
    folder: Optional[Path]
    own: bool
    clips: Optional[dict] = None
    skeletons: Optional[dict] = None
    error: str = ""


@dataclass
class Survey:
    game: str
    battle_path: Optional[Path] = None
    battle: Optional[sk.SkeletonFile] = None
    battle_doc: Optional[TextDoc] = None
    extra_path: Optional[Path] = None
    extra: Optional[sk.SkeletonFile] = None
    feral_path: Optional[Path] = None
    feral: Optional[sk.SkeletonFile] = None
    engines_path: Optional[Path] = None
    engines: Optional[sk.SkeletonFile] = None
    packs: List[Packs] = field(default_factory=list)
    route: str = "text"                  # packs / text
    route_why: str = ""

    def all_types(self) -> Dict[str, Tuple[str, Optional[sk.SkelType]]]:
        """Every skeleton type the game will have: id -> (where from, text type or None for packed)."""
        out: Dict[str, Tuple[str, Optional[sk.SkelType]]] = {}
        if self.route == "packs":
            for p in self.packs:
                for s in (p.skeletons or {}).get("skeletons", []):
                    out.setdefault(s["name"], ("skeletons.dat" + ("" if p.own else " (base)"), None))
        elif self.battle:
            for t in self.battle.types:
                out.setdefault(t.name, (BATTLE, t))
        if self.extra:
            for t in self.extra.types:
                out.setdefault(t.name, (EXTRA, t))
        if self.feral:
            for t in self.feral.types:
                out.setdefault(t.name, (FERAL, t))
        return out

    def packed_clip_paths(self) -> Dict[str, str]:
        out = {}
        for p in self.packs:
            for c in (p.clips or {}).get("clips", []):
                out.setdefault(c["path"].lower(), "pack.dat" + ("" if p.own else " (base)"))
        return out


def _anim_dirs(mod) -> List[Tuple[Path, bool]]:
    out = []
    for i, d in enumerate(mod.data_dirs):
        a = d / "animations"
        if a.is_dir():
            out.append((a, i == 0))
    return out


def _find_ci(folder: Path, name: str) -> Optional[Path]:
    p = folder / name
    if p.is_file():
        return p
    low = name.lower()
    for q in folder.iterdir():
        if q.name.lower() == low:
            return q
    return None


def survey(mod, game: str, read_packs: bool = True) -> Survey:
    g = game_key(game)
    s = Survey(g)
    s.battle_path = mod.find(BATTLE)
    if s.battle_path:
        s.battle_doc = TextDoc.read(s.battle_path)
        s.battle = sk.parse(s.battle_doc, g)
    s.extra_path = mod.find(EXTRA)
    if s.extra_path:
        s.extra = sk.parse(TextDoc.read(s.extra_path), g)
    s.feral_path = mod.find(FERAL)
    if s.feral_path:
        try:
            s.feral = sk.parse(TextDoc.read(s.feral_path), g)
        except Exception:        # its layout is taken to be descr_skeleton.txt's; one that isn't adds nothing
            s.feral = None
    s.engines_path = mod.find(ENGINES)
    if s.engines_path:
        s.engines = sk.parse(TextDoc.read(s.engines_path), g, kind="engine")
    descr_v = s.battle.version if s.battle else None
    for folder, own in _anim_dirs(mod):
        p = Packs(folder, own)
        if not read_packs:
            s.packs.append(p)
            continue
        try:
            if _find_ci(folder, "pack.idx") and _find_ci(folder, "pack.dat"):
                p.clips = pack_mod.list_clips(_find_ci(folder, "pack.idx"), g)
            if _find_ci(folder, "skeletons.idx") and _find_ci(folder, "skeletons.dat"):
                p.skeletons = pack_mod.list_skeletons(_find_ci(folder, "skeletons.idx"), g, descr_v)
        except (pack_mod.PackError, OSError) as e:
            p.error = str(e)
        if p.clips or p.skeletons or p.error:
            s.packs.append(p)
    # the route the engine takes
    ok_layers = []
    for p in s.packs:
        sp = p.skeletons
        if not sp or sp.get("problems"):
            continue
        ok_layers.append(p)
    clip_layers = [p for p in s.packs if p.clips and not p.clips.get("problems")]
    if ok_layers and clip_layers:
        s.route = "packs"
        s.route_why = ("skeletons.dat " + ("(the mod's)" if ok_layers[0].own else "(the base game's)") +
                       " matches the Version line of descr_skeleton.txt, so the game uses the packs and doesn't read "
                       "descr_skeleton.txt.")
    else:
        s.route = "text"
        if any(p.skeletons for p in s.packs):
            s.route_why = ("A skeletons.dat is there but doesn't fit (see its problems), so the game reads "
                           "descr_skeleton.txt as text: every .cas it names must be found loose or in the archives.")
        elif not s.packs:
            s.route_why = ("No animation packs were found (give the base game folder to see the game's), so the "
                           "game is taken to read descr_skeleton.txt as text.")
        else:
            s.route_why = "No usable skeletons.dat, so the game reads descr_skeleton.txt as text."
    return s


def find_cas(mod, path: str) -> Optional[Path]:
    return mod.find(strip_data(path))


def read_evt(path: Path) -> Tuple[List[dict], List[str]]:
    """An event file: 'event TYPE id frame [end] [RANDOM] [LOOPED]' lines."""
    events, problems = [], []
    for n, raw in enumerate(TextDoc.read(path).lines, 1):
        code = sk._code(raw)
        ws = [w for _i, w in sk.words(code)]
        if not ws:
            continue
        if ws[0] != "event":
            problems.append(f"line {n}: expected 'event', found '{ws[0]}' (the engine stops reading the file)")
            break
        if len(ws) < 4 or ws[1].upper() not in EVENT_WORDS:
            problems.append(f"line {n}: expected 'event TYPE id frame' with TYPE one of {', '.join(sorted(EVENT_WORDS))}")
            break
        try:
            f0 = int(ws[3])
            f1 = int(ws[4]) if len(ws) > 4 and re.fullmatch(r"-?\d+", ws[4]) else f0
        except ValueError:
            problems.append(f"line {n}: the frame '{ws[3]}' isn't a whole number")
            continue
        events.append({"line": n, "type": ws[1].upper(), "id": ws[2], "frame": f0, "end": max(f0, f1),
                       "random": "RANDOM" in ws[4:], "looped": "LOOPED" in ws[4:]})
    return events, problems


def skeleton_users(mod) -> Dict[str, List[str]]:
    """Which battle models use each skeleton: from battle_models.modeldb, or descr_model_battle.txt."""
    out: Dict[str, List[str]] = {}
    db = mod.find("unit_models/battle_models.modeldb")
    if db:
        try:
            from ..studio.formats.modeldb import ModelDb
            for m in ModelDb.read(db).models:
                for mt in m.mounts:
                    for s in (mt.skeleton, mt.skeleton2):
                        if s and s != "0":
                            out.setdefault(s, []).append(m.name)
            return out
        except Exception:      # an unreadable modeldb is reported by the model checks
            pass
    dmb = mod.find("descr_model_battle.txt")
    if dmb:
        model = None
        for raw in TextDoc.read(dmb).lines:
            ws = [w for _i, w in sk.words(sk._code(raw))]
            if not ws:
                continue
            if ws[0] == "type" and len(ws) > 1:
                model = ws[1]
            elif ws[0].startswith("skeleton") and model:
                for s in ws[1:]:
                    if s != "none":
                        out.setdefault(s, []).append(model)
    return out
