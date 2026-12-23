"""Joining two neighbouring regions.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

The map editor's own step for deleting a province does most of it (mapops.delete_province). This adds the files that list
regions by name: mercenary pools, victory conditions and the music's regions, and a note of what else still has the name.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import List, Tuple

from ..formats.text import TextDoc

LISTS = ("descr_mercenaries.txt", "descr_win_conditions.txt", "descr_sounds_music_types.txt")
_LINE = re.compile(r"^(\s*(?:short_campaign\s+)?(?:regions|hold_regions)\s+)([^;]*?)(\s*(?:;.*)?)$", re.I)


def merge(doc, region: str, into: str, keep_port: bool, mapops) -> Tuple[List[str], List[str]]:
    """The step on the open map; returns what was done and the places that still name the region."""
    gone = doc.region_named.get(region)
    names = [region] + ([gone.settlement] if gone is not None else [])
    res = mapops.delete_province(doc, region, into, keep_port)
    said = [f"{region} joined to {into}: {res.changed} tiles"] + list(res.notes)
    files = {x.lower() for x in LISTS}
    left = [x for x in mapops.script_mentions(doc, names)
            if x.split(":", 1)[0].rsplit("/", 1)[-1].lower() not in files]
    word = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b")
    for top in ("script", "scripts", "data/scripts"):
        for p in sorted((doc.mod.root / top).rglob("*")) if (doc.mod.root / top).is_dir() else ():
            if p.suffix.lower() not in (".nut", ".lua"):
                continue
            for i, line in enumerate(TextDoc.read(p).lines):
                if word.search(line) and not line.lstrip().startswith("//"):
                    left.append(f"{doc.mod.rel(p)}:{i + 1}: {line.strip()[:120]}")
    return said, left


def other_files(doc, region: str, into: str, plan, said: List[str]) -> None:
    """The region's name in lists of regions: into takes its place, or it goes where into is there already."""
    from ..studio.edit.save import FileChange
    maps = doc.mod.data / "world" / "maps"
    for p in sorted(maps.rglob("*.txt")) if maps.is_dir() else ():
        if p.name.lower() not in LISTS:
            continue
        d = TextDoc.read(p)
        n, taken = change(d, region, into, once=p.name.lower() == "descr_mercenaries.txt")
        rel = doc.mod.rel(p)
        if taken:
            plan.notes.append(f"{rel}: {taken}")
        if n:
            plan.changes.append(FileChange(rel, "write", d.encode(), f"{region} is now part of {into}"))
            said.append(f"{rel}: {n} list(s) of regions")


def change(d: TextDoc, region: str, into: str, once: bool) -> Tuple[int, str]:
    """Change the lists in one file. once: a region may be in one list only (mercenary pools)."""
    n, note = 0, ""                    # a list that can't be changed is only told of
    rows = [(i, _LINE.match(x)) for i, x in enumerate(d.lines)]
    rows = [(i, m, m.group(2).split()) for i, m in rows if m]
    has = any(into in w for _i, _m, w in rows)
    for i, m, words in rows:
        if region not in words:
            continue
        if into in words or once and has and len(words) > 1:
            words = [w for w in words if w != region]
        elif once and has:
            note = f"the pool at line {i + 1} had only {region}, and {into} is in another pool: delete it or give it a region"
            continue
        else:
            words = [into if w == region else w for w in words]
        d.set(i, m.group(1) + " ".join(words) + m.group(3))
        n += 1
    return n, note
