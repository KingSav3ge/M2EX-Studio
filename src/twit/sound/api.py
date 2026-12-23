"""Sound functions with plain arguments and plain results, for the command
line (twit sound ...), the MCP tools (twit_sound_*) and the window's Sounds
tab. Writes go through a save plan: a dry run until do_save.

Written for this project.
"""
from __future__ import annotations

from collections import Counter
import fnmatch
from pathlib import Path
from typing import Dict

from .. import save
from . import descr
from . import pack as pk
from . import survey as sv


def _ctx(mod, base_data=None, game=None):
    from ..actions import game_of, open_mod
    m = open_mod(mod, base_data)
    return m, sv.game_key(game_of(m, game).id)


def _commit(p, do_save, extra=None):
    from ..actions import commit
    return commit(p, do_save, extra)


def sound_overview(mod, base_data=None, game=None) -> dict:
    """Which route the game takes for sound events (events.dat or descr_sounds.txt), the files read, the packs and
    how many events and samples there are, with how many samples are nowhere."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    db = s.db
    smp = db.samples() if db else []
    where = Counter()
    for x in smp:
        where[s.sample_source(m, x.path) or "missing"] += 1
    return {"mod": str(m.root), "game": g, "route": s.route, "why": s.route_why, "events_pack": s.events_pack,
            "files_read": db.files if db else [], "mod_has_own": s.own_text,
            "events": len(db.events) if db else 0, "banks": [b for b, _f, _l in db.banks] if db else [],
            "samples": len(smp), "samples_from": dict(where.most_common()),
            "accents": {k: len(v) for k, v in (db.accents.items() if db else [])},
            "music_types": db.music_types if db else [],
            "packs": [{"name": r.name, "file": m.rel(r.idx), "from": r.source, "error": r.error,
                       "version": r.pack.version if r.pack else None, "samples": len(r.pack.samples) if r.pack else 0,
                       "problems": r.pack.problems if r.pack else []} for r in s.packs],
            "problems": [{"code": c, "severity": sev, "message": msg, "file": f, "line": ln}
                         for c, sev, msg, f, ln in (db.issues if db else [])],
            "note": ("Samples named by the game's own files count only when the game folder is given as base data."
                     if not m.base_data else "")}


def sound_events(mod, query: str = "", base_data=None, game=None, limit: int = 200) -> dict:
    """Sound events whose name (or a sample's path) contains query, with their samples' count and how many are
    nowhere."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    q = query.lower()
    rows = []
    for e in s.db.events if s.db else []:
        if q and q not in e.name.lower() and not any(q in x.path.lower() for x in e.samples):
            continue
        miss = [x.path for x in e.samples if s.sample_source(m, x.path) is None]
        rows.append({"event": e.name, "bank": e.in_bank, "file": e.file, "line": e.line,
                     "samples": len(e.samples), "missing": len(miss)})
    return {"matching": len(rows), "events": rows[:limit], "more": max(0, len(rows) - limit)}


def sound_event(mod, name: str, base_data=None, game=None) -> dict:
    """One event (or every event of that name in banks): its samples and where each comes from."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    hits = [e for e in (s.db.events if s.db else []) if e.name.lower() == name.lower()]
    if not hits:
        raise ValueError(f"no sound event called {name}")
    return {"event": name, "definitions": [
        {"file": e.file, "line": e.line, "bank": e.in_bank,
         "samples": [{"path": x.path, "line": x.line, "from": s.sample_source(m, x.path) or "MISSING"}
                     for x in e.samples]} for e in hits]}


def sound_find(mod, sample: str, base_data=None, game=None) -> dict:
    """Which events play a sample (any part of its path), and where the sample comes from."""
    m, g = _ctx(mod, base_data, game)
    s = sv.survey(m, g)
    q = sample.lower().replace("\\", "/")
    rows = [{"event": x.event, "path": x.path, "file": x.file, "line": x.line,
             "from": s.sample_source(m, x.path) or "MISSING"} for x in (s.db.samples() if s.db else [])
            if q in x.path.lower()]
    return {"sample": sample, "uses": rows[:300], "count": len(rows)}


def sound_pack_list(path, match: str = "", limit: int = 200) -> dict:
    """List a sample pack (Music.idx, SFX.idx, Voice.idx …): version, every sample's path, size, rate and format,
    and whether the engine would load it. A folder lists every pack in it; events.idx shows its header."""
    p = Path(path)
    if p.is_dir():
        out = []
        for idx in sorted(p.glob("*.idx")):
            if idx.stem.lower() == "events":
                out.append({"file": str(idx), "events_pack": pk.events_header(idx)})
                continue
            try:
                sp = pk.read(idx)
                out.append({k: v for k, v in pk.summary(sp, match, 0).items() if k != "samples"})
            except pk.SoundPackError as e:
                out.append({"file": str(idx), "error": str(e)})
        return {"folder": str(p), "packs": out}
    if p.stem.lower() == "events":
        return {"events_pack": pk.events_header(p)}
    return pk.summary(pk.read(p), match, limit)


def sound_pack_extract(path, dest, match: str = "", limit: int = 0, do_save: bool = False) -> dict:
    """Unpack samples from a pack into dest (each at its path, e.g. dest/data/sounds/...). Dry run until do_save;
    files already in dest are left as they are."""
    sp = pk.read(path)
    if not sp.loads() and not (sp.old_build and sum(x.startswith("refused") for x in sp.problems) == 1):
        raise ValueError(f"{Path(path).name}: the engine wouldn't load this pack ({'; '.join(sp.problems)})")
    pats = [x.strip().lower() for x in match.split(",") if x.strip()]
    files: Dict[str, bytes] = {}
    kept = 0
    for smp in sp.samples:
        low = smp.path.lower()
        if pats and not any(fnmatch.fnmatch(low, x) or x in low for x in pats):
            continue
        rel = smp.path.replace("\\", "/").lstrip("/")
        if (Path(dest) / rel).exists():
            kept += 1
            continue
        files[rel] = pk.sample_bytes(sp, smp)
        if limit and len(files) >= limit:
            break
    p = save.plan_files(Path(dest), files, f"unpack sounds from {Path(path).name}", {k: "unpacked" for k in files})
    return _commit(p, do_save, {"samples": len(files), "already_there": kept})


def sound_pack_build(mod, pack: str = "", source=None, base_data=None, game=None, match: str = "",
                     do_save: bool = False) -> dict:
    """Build the mod's own sample pack (data/sounds/Music, SFX or Voice .idx/.dat) from the loose samples under
    data/sounds/<pack> (or source, a folder laid out as data/sounds/...). The engine reads a mod's own packs
    before the game's, so a sample here replaces the game's sample of the same path. Samples descr_sounds names
    as required (the first in each event, as the engine loads on low settings) aren't singled out: every sample
    is a normal one."""
    m, g = _ctx(mod, base_data, game)
    names = [n for n, _p in pk.MOD_PACKS]
    if pack not in names:
        raise ValueError(f"pack is one of {', '.join(names)}")
    base = Path(source) if source else m.root
    folder = base / "data" / "sounds" / pack
    if not folder.is_dir():
        folder = next((q for q in (base / "data" / "sounds").iterdir() if q.is_dir() and q.name.lower() ==
                       pack.lower()), None) if (base / "data" / "sounds").is_dir() else None
    if folder is None:
        raise ValueError(f"{base}/data/sounds/{pack} isn't there: put the samples there first, laid out as the "
                         "game names them")
    pats = [x.strip().lower() for x in match.split(",") if x.strip()]
    items = []
    for f in sorted(folder.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in (".wav", ".mp3", ".ogg"):
            continue
        rel = "data/" + f.relative_to(base / "data").as_posix()
        if pats and not any(fnmatch.fnmatch(rel.lower(), x) or x in rel.lower() for x in pats):
            continue
        items.append((rel, f.read_bytes()))
    if not items:
        raise ValueError(f"no .wav, .mp3 or .ogg files under {folder}")
    idx, dat = pk.build(items, g)
    files = {f"data/sounds/{pack}.idx": idx, f"data/sounds/{pack}.dat": dat}
    p = save.plan_files(m.root, files, f"sound pack {pack}", {k: f"{len(items)} samples" for k in files})
    p.notes.append("The engine reads a mod's Music, SFX and Voice packs before the game's. Keep the loose files out "
                   "of the release once they are packed, or the game reads them twice over.")
    return _commit(p, do_save, {"samples": len(items), "bytes": len(dat)})


def sound_voicelines(mod, base_data=None, game=None) -> dict:
    """unit_campaign_voicelines.txt: every line, what the engine does with it, and the voice sets the scripts
    define."""
    from ..formats.text import read_text
    from .check import script_voice_sets
    m, g = _ctx(mod, base_data, game)
    p = m.find("unit_campaign_voicelines.txt")
    sets = script_voice_sets(m)
    rows = descr.voicelines(read_text(p)) if p else []
    return {"file": m.rel(p) if p else None, "lines": rows, "sets_defined": sorted(sets) if sets is not None else None,
            "note": "" if p else "No unit_campaign_voicelines.txt: campaign cards use the default voices."}
