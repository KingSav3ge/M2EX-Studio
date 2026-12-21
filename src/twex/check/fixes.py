"""Automatic fixes for findings of twex check.

A fix never writes. It returns the new contents of the files it would
change; the caller turns those into a save plan (save.plan_files), shows it,
and applies it only when asked, with the replaced files kept in the mod's
history. Fixes change the mod's own files only: when the file at fault is
the base game's, the fix puts a corrected copy in the mod, which is how a
mod overrides a file anyway.
"""
from __future__ import annotations

import codecs
from pathlib import Path
import tempfile
from typing import Callable, Dict, Optional, Tuple

from ..formats import moddata
from ..formats.text import TextDoc, read_text, strip_comment
from ..games import GameProfile
from ..mod import Mod
from ..save import SavePlan, plan_files

Files = Dict[str, Optional[bytes]]      # None deletes the file


def _pretty(key: str) -> str:
    return " ".join(w.capitalize() if w.islower() else w for w in key.replace("_", " ").split())


def add_missing_unit_names(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Give every unit whose dictionary key has no text a name and the two
    description entries, so it shows a name instead of nothing."""
    edu = mod.find("export_descr_unit.txt")
    src = mod.text_file("export_units.txt")
    if edu is None or src is None:
        return {}, "needs export_descr_unit.txt and text/export_units.txt"
    doc = TextDoc.read(src)
    keys = {k.lower() for k in moddata.parse_string_keys(doc.text)}
    new = []
    for u in moddata.parse_unit_refs(read_text(edu)):
        d = u.dictionary
        if d and d.lower() not in keys:
            keys.add(d.lower())
            name = _pretty(u.type)
            new += ["", "{" + d + "}" + name,
                    "{" + d + "_descr}" + name + " (description to be written)",
                    "{" + d + "_descr_short}" + name]
    if not new:
        return {}, "every unit has a name"
    doc.append(new)
    own = mod.text_file("export_units.txt", own=True)
    rel = mod.rel(own) if own else mod.data_rel(src)
    return {rel: doc.encode()}, f"{len(new) // 4} unit name(s) added to {rel}"


def add_missing_rosters(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Add the playable / unlockable / nonplayable lists the campaign lacks, empty."""
    p = mod.campaign_file(campaign, "descr_strat.txt") if campaign else None
    if p is None or not mod.is_own(p):
        return {}, "the campaign's descr_strat.txt isn't in the mod"
    doc = TextDoc.read(p)
    have, last_end, in_list = set(), None, False
    first_content = None
    for i, raw in enumerate(doc.lines):
        s = strip_comment(raw)
        if not s:
            continue
        if in_list:
            if s == "end":
                in_list, last_end = False, i
            continue
        if s in ("playable", "unlockable", "nonplayable"):
            have.add(s)
            in_list = True
        elif first_content is None and not s.startswith("campaign"):
            first_content = i
    missing = [r for r in ("playable", "unlockable", "nonplayable") if r not in have]
    if not missing:
        return {}, "all three lists are there"
    at = last_end + 1 if last_end is not None else (first_content if first_content is not None else len(doc))
    doc.insert(at, [line for r in missing for line in (r, "end")])
    return {mod.rel(p): doc.encode()}, "added " + ", ".join(missing)


def list_unlisted_factions(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Put every faction that has a section but is in no list into nonplayable.
    That is the choice that changes least: the faction is in the campaign, as
    its section says, and nobody can pick it. Move it to playable by hand, or
    with twex strat edit set_roster, if that is what was lost."""
    from ..edit import strat as es
    p = mod.campaign_file(campaign, "descr_strat.txt") if campaign else None
    if p is None or not mod.is_own(p):
        return {}, "the campaign's descr_strat.txt isn't in the mod"
    sf = es.StratFile(TextDoc.read(p), game.id)
    cs = es.CampaignSettings(sf)
    rosters = cs.rosters()
    listed = {f.lower() for names in rosters.values() for f in names}
    defined = mod.find("descr_sm_factions.txt")
    known = {f.name.lower() for f in moddata.parse_sm_factions(read_text(defined))} if defined else None
    unlisted, skipped = [], []
    for f in sf.factions:
        if f.name.lower() in listed or f.name in unlisted or f.name in skipped:
            continue
        # a faction no file defines is a different problem; listing it would only move the finding
        (unlisted if known is None or f.name.lower() in known else skipped).append(f.name)
    left = f"; left alone, not defined anywhere: {', '.join(skipped)}" if skipped else ""
    if not unlisted:
        return {}, "every defined faction with a section is in a list" + left
    cs.set_roster("nonplayable", rosters["nonplayable"] + unlisted)
    return {mod.rel(p): sf.doc.encode()}, "added to nonplayable: " + ", ".join(unlisted) + left


def strings_to_utf16(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Re-encode the mod's own strings files that aren't UTF-16 (the game reads them as UTF-16)."""
    out: Files = {}
    for folder in [d / "text" for d in mod.data_dirs if mod.is_own(d)]:     # the mod's own, never the base game's
        if not folder.is_dir():
            continue
        for q in sorted(folder.rglob("*.txt")):
            if mod.rel(q) in out:
                continue
            data = q.read_bytes()
            if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) or b"{" not in data:
                continue
            text = data[3:].decode("utf-8", "replace") if data[:3] == codecs.BOM_UTF8 else None
            if text is None:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = data.decode("cp1252", "replace")
            out[mod.rel(q)] = codecs.BOM_UTF16_LE + text.encode("utf-16-le")
    return out, f"{len(out)} strings file(s) re-encoded as UTF-16" if out else "every strings file is UTF-16"


def delete_stale_rwm(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Delete the mod's own map.rwm when a map file is newer, so the game builds it again.
    (From Rovdyr's notes for A World in Total War: after a map change, map.rwm must go.)"""
    from . import _newest
    rwm = mod.campaign_file(campaign, "map.rwm") if campaign else None
    if rwm is None or not mod.is_own(rwm):
        return {}, "the mod has no map.rwm of its own"
    sources = [mod.campaign_file(campaign, n) for n in ("descr_regions.txt", "map_regions.tga", "map_heights.tga",
                                                        "map_ground_types.tga", "map_climates.tga", "map_features.tga")]
    newest = _newest(q for q in sources if q is not None and mod.is_own(q))
    if not newest or newest[0] <= rwm.stat().st_mtime:
        return {}, "map.rwm is newer than the map files"
    return {mod.rel(rwm): None}, f"map.rwm deleted (older than {newest[1].name}); the game builds it again"


def delete_stale_strings_bins(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Delete the mod's own .strings.bin files that are older than their .txt, so the game
    makes them again from the text."""
    out: Files = {}
    folder = mod.data / "text"
    if folder.is_dir():
        for b in sorted(folder.rglob("*.strings.bin")):
            txt = b.with_name(b.name[:-len(".strings.bin")])
            if txt.is_file() and txt.stat().st_mtime > b.stat().st_mtime:
                out[mod.rel(b)] = None
    return out, f"{len(out)} stale .strings.bin file(s) deleted" if out else "no stale .strings.bin files"


def descr_to_crlf(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Give the mod's own descr_*.txt and export_descr_*.txt CRLF line ends (the engine's parser needs them)."""
    from .enginetools import lone_lf, own_descr_files, to_crlf
    out: Files = {}
    for q in own_descr_files(mod):
        data = q.read_bytes()
        if lone_lf(data)[0]:
            out[mod.rel(q)] = to_crlf(data)
    return out, f"{len(out)} descr_ file(s) given CRLF line ends" if out else "every descr_ file has CRLF line ends"


def _overlay(mod: Mod, files: Files, scratch: Path) -> Mod:
    """The mod as it would be with files written: a scratch folder holding those files, with the
    mod itself (and its base data) behind it. With no files yet, the mod itself."""
    if not files:
        return mod
    for rel, data in files.items():
        if data is None:          # a delete: later fixes don't read these files
            continue
        q = scratch / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(data)
    (scratch / "data").mkdir(exist_ok=True)
    return _View(scratch, mod)


class _View(Mod):
    """A Mod whose own folder is a scratch copy of some files, reading everything else from the
    real mod, and reporting paths as the real mod would."""

    def __init__(self, scratch: Path, real: Mod):
        super().__init__(scratch, real.root)
        self.data_dirs = [self.data_dirs[0]] + list(real.data_dirs)
        self._real, self._scratch = real, scratch.resolve()

    def is_own(self, path) -> bool:
        return Path(path).resolve().is_relative_to(self._scratch) or self._real.is_own(path)

    def rel(self, path) -> str:
        path = Path(path).resolve()
        if path.is_relative_to(self._scratch):
            return path.relative_to(self._scratch).as_posix()
        return self._real.rel(path)


def fix_anim_options(mod: Mod, game: GameProfile, campaign: Optional[str]) -> Tuple[Files, str]:
    """Put the options of descr_skeleton.txt anim lines in the order the engine reads them (twex.anim)."""
    from ..anim import skeleton as sk
    from ..anim import survey as sv
    files: Files = {}
    said = []
    for name in (sv.BATTLE, sv.EXTRA):
        p = mod.find(name)
        if not p:
            continue
        doc = TextDoc.read(p)
        sf = sk.parse(doc, sv.game_key(game.id))
        n = 0
        for t in sf.types:
            for a in t.anims:
                if a.ignored and not a.why_ignored.startswith("the reader doesn't step") and sk.fix_params(doc, sf, a.line, sf.game):
                    n += 1
        if n:
            files["data/" + name] = doc.encode()
            said.append(f"{n} line(s) of {name}")
    return files, ("options reordered on " + ", ".join(said)) if said else "no anim line to reorder"


FIXES: Dict[str, Tuple[str, Callable[[Mod, GameProfile, Optional[str]], Tuple[Files, str]]]] = {
    "units.add_missing_names": ("Add a name and descriptions for units that have none", add_missing_unit_names),
    "strat.add_missing_rosters": ("Add the campaign lists that are missing, empty", add_missing_rosters),
    "strat.list_unlisted_factions": ("List factions that have a section but are in no list as nonplayable",
                                     list_unlisted_factions),
    "text.to_utf16": ("Re-encode strings files as UTF-16", strings_to_utf16),
    "map.delete_rwm": ("Delete a map.rwm older than the map files, so the game builds it again", delete_stale_rwm),
    "anim.fix_options": ("Put descr_skeleton.txt anim options in the order the engine reads them", fix_anim_options),
    "text.delete_stale_bins": ("Delete .strings.bin files older than their .txt", delete_stale_strings_bins),
    "files.to_crlf": ("Give descr_ and export_descr_ files CRLF line ends", descr_to_crlf),
}


def plan(mod: Mod, game: GameProfile, campaign: Optional[str], codes) -> Tuple[SavePlan, Dict[str, str]]:
    """One save plan for the fixes named, and what each would do."""
    unknown = [c for c in codes if c not in FIXES]
    if unknown:
        raise ValueError(f"no fix called {', '.join(unknown)}; fixes: {', '.join(FIXES)}")
    files: Files = {}
    why: Dict[str, str] = {}
    did: Dict[str, str] = {}
    # Fixes run one after another on the files as the earlier ones leave them, so two fixes
    # of one file add up. A scratch copy of the mod's changed files makes that possible
    # without writing to the mod.
    with tempfile.TemporaryDirectory() as tmp:
        for code in codes:
            view = _overlay(mod, files, Path(tmp) / code.replace(".", "_"))
            new, note = FIXES[code][1](view, game, campaign)
            did[code] = note
            for rel, data in new.items():
                files[rel] = data
                why[rel] = (why[rel] + "; " if rel in why else "") + FIXES[code][0]
    return plan_files(mod.root, files, "fix: " + ", ".join(codes), why), did
