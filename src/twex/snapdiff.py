"""What changed between two snapshots of a mod ("since it last worked").

Compares two copies of a mod folder, such as the last version that started
and today's, as the game reads them: units (export_descr_unit.txt), regions
(descr_regions.txt), settlements and factions and characters (descr_strat.txt)
and factions (descr_sm_factions.txt), and which files under data/ were added,
removed or changed. Both are read through the same base data, so a mod that
leaves a file to the game compares the game's copy on both sides.

Reads only. twex triage --baseline marks the findings both versions have;
this says what else moved.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from . import goodcopy
from .formats import moddata
from .formats.text import read_text
from .mod import Mod, ModError

LIMIT = 200          # entries listed per kind; counts are always whole
SKIP_DIRS = {".twex", ".twex-agent-backups", ".m2ex-studio", ".git"}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _files(root: Path) -> Dict[str, Path]:
    data = root / "data"
    if not data.is_dir():
        return {}
    out = {}
    for p in data.rglob("*"):
        rel = p.relative_to(root)
        if p.is_file() and not SKIP_DIRS & set(rel.parts) and not p.name.endswith(".twex-tmp"):
            out[rel.as_posix().lower()] = p
    return out


def _snapshot_files(old: Path, new: Path, limit: int) -> dict:
    """files() when old is a last good start: its record lists every file, and holds copies of some."""
    import json
    rec = json.loads((old / goodcopy.MANIFEST).read_text(encoding="utf-8"))["files"]
    a = {rel.lower(): (rel, info) for rel, info in rec.items()}
    b = _files(new)
    added = sorted(b.keys() - a.keys())
    removed = sorted(a.keys() - b.keys())
    changed = []
    for k in sorted(a.keys() & b.keys()):
        rel, info = a[k]
        st = b[k].stat()
        if st.st_size != info["size"]:
            changed.append(k)
        elif info.get("copied") and (old / rel).is_file():
            if (old / rel).read_bytes() != b[k].read_bytes():
                changed.append(k)
        elif int(st.st_mtime) != info["mtime"]:
            changed.append(k)                   # not kept, so its time is all there is to go by
    return {"added": [b[k].relative_to(new).as_posix() for k in added[:limit]],
            "removed": [a[k][0] for k in removed[:limit]],
            "changed": [b[k].relative_to(new).as_posix() for k in changed[:limit]],
            "counts": {"added": len(added), "removed": len(removed), "changed": len(changed),
                       "same": len(a.keys() & b.keys()) - len(changed)}}


def files(old: Path, new: Path, limit: int = LIMIT) -> dict:
    if goodcopy.is_snapshot(old):
        return _snapshot_files(old, new, limit)
    a, b = _files(old), _files(new)
    added = sorted(b.keys() - a.keys())
    removed = sorted(a.keys() - b.keys())
    changed = sorted(k for k in a.keys() & b.keys()
                     if a[k].stat().st_size != b[k].stat().st_size or _sha(a[k]) != _sha(b[k]))
    def shown(found: Dict[str, Path], root: Path, keys: List[str]) -> List[str]:
        return [found[k].relative_to(root).as_posix() for k in keys[:limit]]
    return {"added": shown(b, new, added), "removed": shown(a, old, removed), "changed": shown(b, new, changed),
            "counts": {"added": len(added), "removed": len(removed), "changed": len(changed),
                       "same": len(a.keys() & b.keys()) - len(changed)}}


def _fields(obj, names: Iterable[str]) -> dict:
    out = {}
    for n in names:
        v = getattr(obj, n)
        out[n] = list(v) if isinstance(v, (list, tuple)) else v
    return out


def _compare(old: Dict[str, dict], new: Dict[str, dict], limit: int = LIMIT) -> dict:
    """old and new: key -> fields. Gives added, removed and changed (each field's before and after)."""
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = []
    for k in sorted(old.keys() & new.keys()):
        moved = {f: {"was": old[k].get(f), "now": new[k].get(f)}
                 for f in sorted(set(old[k]) | set(new[k])) if old[k].get(f) != new[k].get(f)}
        if moved:
            changed.append({"name": k, "fields": moved})
    return {"added": added[:limit], "removed": removed[:limit], "changed": changed[:limit],
            "counts": {"added": len(added), "removed": len(removed), "changed": len(changed),
                       "same": len(old.keys() & new.keys()) - len(changed)}}


UNIT_FIELDS = ("category", "unit_class", "soldiers", "attack", "charge", "armour", "defence", "shield",
               "hit_points", "morale", "turns", "cost", "upkeep", "owners", "attributes")
REGION_FIELDS = ("settlement", "creator", "rebels", "rgb", "resources", "triumph", "farm_level", "religions",
                 "wasteland")


def _units(m: Mod) -> Dict[str, dict]:
    return {name.lower(): _fields(u, UNIT_FIELDS) for name, u in m.units().items()}


def _regions(m: Mod, campaign: Optional[str]) -> Dict[str, dict]:
    return {r.name: {**_fields(r, REGION_FIELDS[:-1]), "wasteland": r.wasteland} for r in m.regions(campaign)}


def _strat(m: Mod, campaign: Optional[str]):
    try:
        return m.strat(campaign)
    except ModError:
        return None


def _settlements(st) -> Dict[str, dict]:
    out = {}
    for f in st.factions if st else []:
        for s in f.settlements:
            out[s.region] = {"owner": f.name, "level": s.level, "castle": s.castle, "population": s.population,
                             "creator": s.creator, "buildings": sorted(f"{a} {b}" for a, b in s.buildings),
                             "garrison": [u.type for u in s.garrison]}
    return out


def _factions(m: Mod, st) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    p = m.data_file("descr_sm_factions.txt")
    for fd in moddata.parse_sm_factions(read_text(p)) if p else []:
        out[fd.name] = {"defined": True, **{f"sm_{k}": v for k, v in fd.fields.items()}}
    for f in st.factions if st else []:
        e = out.setdefault(f.name.lower(), {"defined": False})
        e.update({"in_campaign": True, "ai_label": f.ai_label, "ai": f"{f.ai_economic} {f.ai_military}".strip(),
                  "denari": f.denari, "kings_purse": f.kings_purse, "flags": sorted(f.flags),
                  "settlements": len(f.settlements), "characters": len(f.characters)})
    return out


def _characters(st) -> Dict[str, dict]:
    out = {}
    for f in st.factions if st else []:
        for c in f.characters:
            key = f"{f.name}: {c.name}"
            if key in out:                         # two of one name in a faction: keep both
                key += f" ({c.kind} at {c.x},{c.y})"
            out[key] = {"kind": c.kind, "role": c.role, "age": c.age, "x": c.x, "y": c.y,
                        "units": [u.type for u in c.units], "traits": c.traits}
    return out


def diff(old: Mod, new: Mod, campaign: Optional[str] = None, limit: int = LIMIT) -> dict:
    """Every kind of change between two mods. campaign: the same campaign on both sides
    (default: the new one's default campaign)."""
    if campaign is None:
        try:
            campaign = new.default_campaign()
        except ModError:
            campaign = None
    so, sn = _strat(old, campaign), _strat(new, campaign)
    parts: Dict[str, Callable[[Mod, object], dict]] = {
        "units": lambda m, st: _units(m),
        "regions": lambda m, st: _regions(m, campaign) if campaign else {},
        "settlements": lambda m, st: _settlements(st),
        "factions": lambda m, st: _factions(m, st),
        "characters": lambda m, st: _characters(st),
    }
    out = {"kind": "mod_diff", "old": str(old.root), "new": str(new.root), "campaign": campaign,
           "files": files(old.root, new.root, limit)}
    problems = []
    for kind, read in parts.items():
        try:
            out[kind] = _compare(read(old, so), read(new, sn), limit)
        except Exception as e:                       # one unreadable file must not hide the rest
            problems.append(f"{kind}: {type(e).__name__}: {e}")
    out["problems"] = problems
    out["summary"] = summary(out)
    return out


def summary(d: dict) -> List[str]:
    lines = []
    for kind in ("files", "units", "regions", "settlements", "factions", "characters"):
        c = (d.get(kind) or {}).get("counts")
        if c and (c["added"] or c["removed"] or c["changed"]):
            lines.append(f"{kind}: {c['added']} added, {c['removed']} removed, {c['changed']} changed")
    return lines or ["Nothing differs in what TWEX compares."]
