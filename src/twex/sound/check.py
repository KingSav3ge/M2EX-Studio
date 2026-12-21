"""twex check, rule group "sound": sounds, music and voices.

Each finding says what the engine does about it, from its source: the sound
database not loading at all, an event dropped, a sample that doesn't play, a
pack refused, a whole set of text edits never read.

Written for this project.
"""
from __future__ import annotations

from collections import Counter

from . import descr
from . import survey as sv

CAP = 30


def run(c) -> None:
    mod = c.mod
    s = sv.survey(mod, c.game.id)
    c._cache["sound_survey"] = s
    ep = s.events_pack
    if ep and ep.get("exists") and not ep.get("read"):
        c.add("sound.events_pack_refused", "error", f"The sound events pack can't be used: {ep.get('why')}. The game "
              "then reads descr_sounds.txt; delete events.idx/.dat, or rebuild them with the engine "
              "(twex tools run GAME snd_save_events).", ep.get("dat"))
    if s.route == "pack" and s.events_pack_own:
        own_txt = [f for f in s.own_text if f.lower().startswith(("descr_sounds", "export_descr_sounds"))]
        if own_txt:
            c.add("sound.text_not_read", "warning", f"The mod ships its own events.dat, so the game never reads "
                  f"{', '.join(own_txt[:4])}{' …' if len(own_txt) > 4 else ''}: changes to them don't show. Rebuild "
                  "the pack from the text (twex tools run GAME snd_save_events) or delete events.idx/.dat so the "
                  "text is read.", mod.data / "sounds" / "events.dat")
    db = s.db
    for code, sev, msg, f, line in (db.issues if db else []):
        own = mod.find(f, own=True)
        c.add(code, sev if own else "note", msg, own or mod.find(f) or None, line or None)
    for r in s.packs:
        if r.error:
            c.add("sound.pack_unreadable", "error" if r.own else "note", f"{r.idx.name} can't be read: {r.error}",
                  r.idx)
        elif r.pack and r.pack.problems:
            for prob in r.pack.problems[:5]:
                c.add("sound.pack_problem", "error" if r.own and prob.startswith("refused") else "warning",
                      f"{r.idx.name}: {prob}" + (" The engine skips this pack, so none of its samples play."
                                                  if prob.startswith("refused") else ""), r.idx)
            if r.pack.game() and r.pack.game() != sv.game_key(c.game.id):
                c.add("sound.pack_wrong_game", "error", f"{r.idx.name} is a {r.pack.game().upper()} pack (version "
                      f"{r.pack.version}); this mod is for {c.game.id.upper()}, whose engine refuses it.", r.idx)
    if db and s.route == "text":
        _samples(c, s, db)
    if db:
        _accents(c, db)
    _music_types(c)
    _voicelines(c)


def _samples(c, s, db) -> None:
    mod = c.mod
    have_base = bool(mod.base_data) or any(r.source == "game" for r in s.packs)
    missing = Counter()
    first = {}
    for smp in db.samples():
        own = mod.find(smp.file, own=True)
        if own is None and not have_base:
            continue
        if s.sample_source(mod, smp.path) is None:
            if own is None:
                continue                    # the game's own files: not the mod's to fix
            missing[smp.path] += 1
            first.setdefault(smp.path, smp)
    for n, (path, _k) in enumerate(missing.most_common()):
        if n >= CAP:
            c.add("sound.samples_missing_more", "warning", f"…and {len(missing) - CAP} more samples that are in no "
                  "pack and not loose.")
            break
        smp = first[path]
        c.add("sound.sample_missing", "warning", f"Event '{smp.event}' names {path}, which is in no sound pack and "
              "not loose in the mod or the game: that sample never plays (the event plays its others, or nothing)." +
              ("" if have_base else " (Give the game folder as base data to look in its packs too.)"),
              mod.find(smp.file, own=True), smp.line)


def _accents(c, db) -> None:
    factions = c.faction_names
    if not factions:
        return
    for acc, rows in db.accents.items():
        for fct, f, line in rows:
            if fct not in factions:
                own = c.mod.find(f, own=True)
                if own:
                    c.add("sound.accent_faction", "error", f"Accent '{acc}' names faction '{fct}', which "
                          "descr_sm_factions.txt doesn't have: the sound parser stops with an error there.", own, line)


def _music_types(c) -> None:
    p = c.mod.find("descr_sounds_music_types.txt", own=True)
    if p is None:
        return
    from ..formats.text import read_text
    rows = descr.music_types(read_text(p))
    factions = c.faction_names or set()
    regions = set()
    try:
        regions = {r.name for r in c.mod.regions(c.campaign)} if c.campaign else set()
    except Exception:
        regions = set()
    for mt, regs, facs, line in rows:
        for r in regs:
            if regions and r not in regions:
                c.add("sound.music_region", "warning", f"Music type '{mt}' names region '{r}', which "
                      "descr_regions.txt doesn't have: that region keeps the default music.", p, line)
        for f in facs:
            if factions and f not in factions:
                c.add("sound.music_faction", "warning", f"Music type '{mt}' names faction '{f}', which "
                      "descr_sm_factions.txt doesn't have.", p, line)


def _voicelines(c) -> None:
    p = c.mod.find("unit_campaign_voicelines.txt", own=True)
    if p is None:
        return
    from ..formats.text import read_text
    rows = descr.voicelines(read_text(p))
    units = {u.type for u in (c.units or [])}
    sets = script_voice_sets(c.mod)
    seen = set()
    for r in rows:
        if "bad" in r:
            c.add("sound.voiceline_bad", "warning", f"The engine ignores this line: {r['bad']}.", p, r["line"])
            continue
        key = ("c", r["character"]) if "character" in r else ("u", r["unit"])
        if key in seen:
            c.add("sound.voiceline_duplicate", "warning", "A second line for the same unit or character: the "
                  "engine keeps the first.", p, r["line"])
        seen.add(key)
        if "unit" in r and units and r["unit"] not in units:
            c.add("sound.voiceline_unit", "warning", f"'{r['unit']}' isn't a unit type in export_descr_unit.txt: "
                  "the engine ignores the line.", p, r["line"])
        if sets is not None and r["set"] not in sets:
            c.add("sound.voiceline_set", "warning", f"No script defines the voice set '{r['set']}' "
                  "(campaignVoice.defineSet or game.unitAudio's defineSet): the engine ignores the line.", p, r["line"])


def script_voice_sets(mod):
    """Voice set names the mod's Squirrel scripts define, or None when the mod has no scripts to read."""
    roots = [d / "script" for d in mod.data_dirs] + [mod.root / "script"]
    names, read_any = set(), False
    for r in roots:
        if not r.is_dir():
            continue
        for p in r.rglob("*.nut"):
            read_any = True
            try:
                t = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            names.update(descr.SET_RE.findall(t))
    return names if read_any else None
