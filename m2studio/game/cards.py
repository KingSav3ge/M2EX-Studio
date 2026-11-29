"""Unit cards and unit info pictures.

The game finds a unit's card at ``ui/units/<faction>/#<dictionary>.tga`` and
its info picture at ``ui/unit_info/<faction>/<dictionary>_info.tga``, with the
folder named exactly after the faction (every faction of a complete mod has
one). When the faction's folder hasn't got it, it looks in ``ui/units/mercs``
and ``ui/unit_info/merc``; a unit can also be pointed at a folder of its own
with ``card_pic_dir`` / ``info_pic_dir`` in the EDU (M2TWEOP). Any of these
may be in the game's packs rather than the mod. When factions are renamed and the folders aren't, the cards are still
there but nothing finds them: :func:`suggest_folders` matches each faction
without a folder to the orphan folder that holds most of its cards.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .moddata import ModData, unit_refs

KINDS = (("ui/units", "#{}.tga", "card"), ("ui/unit_info", "{}_info.tga", "info picture"))
FALLBACK = {"card": "mercs", "info picture": "merc"}
PIN = {"card": "card_pic_dir", "info picture": "info_pic_dir"}


def folder_index(base: Path) -> Dict[str, Tuple[str, Set[str]]]:
    """lower folder name -> (folder name, lower file names), one level down."""
    out: Dict[str, Tuple[str, Set[str]]] = {}
    if not base.is_dir():
        return out
    for e in os.scandir(base):
        if e.is_dir():
            try:
                names = {f.name.lower() for f in os.scandir(e.path) if f.is_file()}
            except OSError:
                names = set()
            out[e.name.lower()] = (e.name, names)
    return out


@dataclass
class FactionCards:
    faction: str
    units: List[str] = field(default_factory=list)          # dictionary keys it owns
    folder: Dict[str, Optional[str]] = field(default_factory=dict)       # kind -> folder name or None
    missing: Dict[str, List[str]] = field(default_factory=dict)          # kind -> keys without a picture
    suggestion: Dict[str, Tuple[str, int]] = field(default_factory=dict)  # kind -> (orphan folder, cards it has)


def survey(md: ModData) -> Tuple[List[FactionCards], Dict[str, List[str]]]:
    """Per faction that owns units: its folders and missing pictures; and per
    kind the folders named for no faction (orphans)."""
    factions = md.names_of("factions")
    low = {f.lower(): f for f in factions}
    units = md.file("units")
    owned: Dict[str, List[str]] = {f: [] for f in factions}
    pins: Dict[str, Dict[str, str]] = {"card": {}, "info picture": {}}
    if units is not None:
        for b in units.blocks:
            r = unit_refs(b)
            dic = (r.get("dictionary") or [(0, "")])[0][1]
            if not dic:
                continue
            for kind, key in PIN.items():
                v = b.value(key)
                if v:
                    pins[kind][dic] = v.strip().strip('"').replace("\\", "/").strip("/")
            for _, o in r.get("ownership", []):
                f = low.get(o.lower())
                if f and dic not in owned[f]:
                    owned[f].append(dic)
    out: List[FactionCards] = []
    orphans: Dict[str, List[str]] = {}
    indexes = {}
    for base, pattern, kind in KINDS:
        idx = folder_index(md.data / base)
        indexes[kind] = (idx, pattern)
        orphans[kind] = sorted(name for k, (name, _) in idx.items()
                               if k not in low and k not in ("mercs", "merc", "rebels", "construction"))
    base_of = {kind: base for base, _, kind in KINDS}

    def found(kind: str, faction: str, key: str, names: Set[str]) -> bool:
        idx, pattern = indexes[kind]
        pic = pattern.format(key).lower()
        if pic in names:
            return True
        fb = idx.get(FALLBACK[kind])
        if fb and pic in fb[1]:
            return True
        pin = pins[kind].get(key)
        if pin and md.where(f"{pin}/{pattern.format(key)}"):
            return True
        if md.packs is not None:
            base = base_of[kind]
            if md.packs.has(f"{base}/{faction}/{pattern.format(key)}") or \
                    md.packs.has(f"{base}/{FALLBACK[kind]}/{pattern.format(key)}"):
                return True
        return False

    for f in factions:
        keys = owned.get(f) or []
        if not keys:
            continue
        fc = FactionCards(f, keys)
        for kind, (idx, pattern) in indexes.items():
            got = idx.get(f.lower())
            fc.folder[kind] = got[0] if got else None
            names = got[1] if got else set()
            fc.missing[kind] = [k for k in keys if not found(kind, f, k, names)]
            if not got:
                best, n = "", 0
                for o in orphans[kind]:
                    have = idx[o.lower()][1]
                    c = sum(1 for k in keys if pattern.format(k).lower() in have)
                    if c > n:
                        best, n = o, c
                if best and n >= max(1, len(keys) // 4):
                    fc.suggestion[kind] = (best, n)
        out.append(fc)
    return out, orphans


def copy_plan(md: ModData, pairs: Dict[str, Dict[str, str]], fill_any: bool = False):
    """(source file, rel path) copies giving each faction the folder
    chosen for it: ``pairs[kind][faction] = folder``. Only the pictures of
    units the faction owns are copied, and nothing that exists. With
    ``fill_any``, a picture the chosen folder lacks is taken from mercs or
    any other folder that has one."""
    found, _ = survey(md)
    by = {fc.faction: fc for fc in found}
    out: List[Tuple[Path, str]] = []
    for base, pattern, kind in KINDS:
        for faction, orphan in (pairs.get(kind) or {}).items():
            fc = by.get(faction)
            if fc is None:
                continue
            src_dir = md.data / base / orphan
            if not src_dir.is_dir():
                continue
            files = {f.name.lower(): f for f in src_dir.iterdir() if f.is_file()}
            others = []
            if fill_any:
                root = md.data / base
                dirs = sorted((d for d in root.iterdir() if d.is_dir() and d.name.lower() != faction.lower()),
                              key=lambda d: (d.name.lower() not in ("mercs", "merc"), d.name.lower()))
                others = [{f.name.lower(): f for f in d.iterdir() if f.is_file()} for d in dirs]
            for k in fc.units:
                want = pattern.format(k).lower()
                f = files.get(want)
                if f is None:
                    f = next((o[want] for o in others if want in o), None)
                if f is None:
                    continue
                rel = f"{base}/{faction}/{pattern.format(k)}"
                if not (md.data / rel).is_file() and rel not in {r for _, r in out}:
                    out.append((f, rel))
    return out
