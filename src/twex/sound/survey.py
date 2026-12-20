"""A mod's sounds as the engine will see them: which route the sound events
come by, which packs the samples come from, and every sample named.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ..mod import Mod
from . import descr
from . import pack as pk


def game_key(game: str) -> str:
    return "rex" if game in ("rex", "rtw", "rome") else "m2ex"


@dataclass
class PackRef:
    name: str
    idx: Path
    own: bool
    source: str                     # "mod", "parent mod", "game"
    pack: Optional[pk.SoundPack] = None
    error: str = ""


@dataclass
class Survey:
    game: str
    route: str = "text"             # text / pack
    route_why: str = ""
    events_pack: Optional[dict] = None
    events_pack_own: bool = False
    db: Optional[descr.SoundDB] = None
    packs: List[PackRef] = field(default_factory=list)
    packed: Dict[str, str] = field(default_factory=dict)       # lower path -> pack name
    own_text: List[str] = field(default_factory=list)          # sound text files the mod has itself

    def sample_source(self, mod: Mod, path: str) -> Optional[str]:
        """Where a sample comes from: 'loose', a pack's name, or None when it is nowhere."""
        low = path.replace("\\", "/").lower()
        if low in self.packed:
            return self.packed[low]
        rel = low[5:] if low.startswith("data/") else low
        p = mod.find(rel)
        if p is not None:
            return "loose" if not str(p) in mod.from_packs else "archive"
        return None


def _pack_files(mod: Mod, game: str) -> List[PackRef]:
    out: List[PackRef] = []
    own = mod.data
    for name, _prefix in pk.MOD_PACKS:
        p = own / "sounds" / f"{name}.idx"
        if p.is_file():
            out.append(PackRef(name, p, True, "mod"))
    for parent in mod.parent_mods:
        for name, _prefix in pk.MOD_PACKS:
            p = parent / "data" / "sounds" / f"{name}.idx"
            if p.is_file():
                out.append(PackRef(name, p, False, "parent mod"))
    if mod.base_data:
        base = mod.data_dirs[-1]
        for name, _prefix in pk.GAME_PACKS:
            p = base / "sounds" / f"{name}.idx"
            if p.is_file():
                out.append(PackRef(name, p, False, "game"))
    return out


def survey(mod: Mod, game: str, read_samples: bool = True) -> Survey:
    game = game_key(game)
    s = Survey(game)
    # the events: a non-empty events.dat in the mod (or a mod it sits in) means the pack; else the text
    probes = [mod.data / "sounds" / "events.dat"] + [q / "data" / "sounds" / "events.dat" for q in mod.parent_mods]
    found = next((p for p in probes if p.is_file() and p.stat().st_size > 0), None)
    if found is not None:
        s.events_pack = pk.events_header(found, game)
        s.events_pack_own = mod.is_own(found)
        if s.events_pack.get("read"):
            s.route, s.route_why = "pack", (f"{mod.rel(found)} is there and not empty, so the game reads the sound "
                                            "events from it and never reads descr_sounds.txt")
        else:
            s.route = "text"
            s.route_why = (f"{mod.rel(found)} is there but the engine refuses it ({s.events_pack.get('why')}), so it "
                           "falls back to descr_sounds.txt")
    else:
        s.route_why = ("no non-empty data/sounds/events.dat in the mod, so the game reads descr_sounds.txt and the "
                       "files it includes (the mod's copies first, then the game's)")
    s.db = descr.read(lambda n: mod.find(n))
    for f in s.db.files:
        p = mod.find(f, own=True)
        if p is not None:
            s.own_text.append(f)
    s.packs = _pack_files(mod, game)
    if read_samples:
        for r in s.packs:
            try:
                r.pack = pk.read(r.idx)
            except (pk.SoundPackError, OSError) as e:
                r.error = str(e)
                continue
            if r.pack.loads():
                for smp in r.pack.samples:
                    s.packed.setdefault(smp.path.replace("\\", "/").lower(), f"{r.source} {r.name}")
    return s
