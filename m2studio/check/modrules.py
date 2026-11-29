"""Check map's whole-mod rules: the cross-references the game resolves when
it starts or loads a campaign, between units, battle models, skeletons,
factions, cultures, religions, names, sounds, text and descr_strat.txt.

Each rule needs certain files loose in the mod's data folder; when one is
missing (left in the game's packs) the rule says nothing rather than guess.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple

from ..edit.mapdoc import MapDoc
from ..formats.text import TextDoc
from ..game.moddata import ModData, unit_refs
from .rules import Finding, _capped, _rel, rule

UNIT_TEXT_SUFFIXES = ("", "_descr", "_descr_short")
STRING_HEADER = "¬"


def _md(doc: MapDoc) -> ModData:
    md = getattr(doc, "_moddata", None)
    if md is None:
        md = ModData(doc.mod.data)
        doc._moddata = md
    return md


def _r(doc: MapDoc, md: ModData, key: str) -> str:
    return doc.mod.rel(md.path(key))


def _factions(md: ModData) -> Set[str]:
    return set(md.names_of("factions"))


@rule("mod.duplicate", "Units, models or factions defined twice", "fatal")
def _dupes(doc: MapDoc):
    md = _md(doc)
    for key, what in (("units", "unit"), ("models", "battle model"), ("factions", "faction"),
                      ("mounts", "mount"), ("engines", "siege engine"), ("traits", "trait"),
                      ("ancillaries", "ancillary"), ("characters", "character type")):
        f = md.file(key)
        if f is None:
            continue
        seen: Dict[str, int] = {}
        for b in f.blocks:
            low = b.name.lower()
            if low in seen:
                yield Finding("mod.duplicate", "fatal",
                              f"The {what} {b.name} is defined twice (lines {seen[low] + 1} and {b.start + 1}).",
                              file=_r(doc, md, key), line=b.start + 1)
            seen.setdefault(low, b.start)


@rule("mod.max_factions", "More factions than descr_ex.txt allows", "fatal")
def _max_factions(doc: MapDoc):
    md = _md(doc)
    n = len(_factions(md))
    mx = md.max_factions()
    if (md.data / "descr_ex.txt").is_file() and mx is None:
        yield Finding("mod.max_factions", "warn", "descr_ex.txt has no max_factions line.",
                      file=doc.mod.rel(md.data / "descr_ex.txt"))
    elif mx is not None and n and mx < n:
        yield Finding("mod.max_factions", "fatal",
                      f"descr_ex.txt allows {mx} factions but descr_sm_factions.txt defines {n}.",
                      file=doc.mod.rel(md.data / "descr_ex.txt"))


@rule("mod.faction_refs", "A faction's culture or religion doesn't exist", "fatal")
def _faction_refs(doc: MapDoc):
    md = _md(doc)
    f = md.file("factions")
    if f is None:
        return
    cultures = {c.lower() for c in md.names_of("cultures")} if md.has("cultures") else None
    religions = {r.lower() for r in md.religions()} or None
    for b in f.blocks:
        for key, known, file in (("culture", cultures, "descr_cultures.txt"),
                                 ("religion", religions, "descr_religions.txt")):
            v = b.value(key)
            if v and known is not None and v.split()[0].lower() not in known:
                yield Finding("mod.faction_refs", "fatal",
                              f"{b.name}'s {key} {v.split()[0]} isn't in {file}.",
                              file=_r(doc, md, "factions"), line=b.values(key)[0][0] + 1)


@rule("mod.units", "Units pointing at things that don't exist", "fatal")
def _units(doc: MapDoc):
    md = _md(doc)
    f = md.file("units")
    if f is None:
        return
    models, where = md.model_names()
    factions = {x.lower() for x in _factions(md)}
    cultures = {x.lower() for x in md.names_of("cultures")}
    accents = {x.lower() for x in md.names_of("accents")}
    mounts = {x.lower() for x in md.names_of("mounts")}
    engines = {x.lower() for x in md.names_of("engines")}
    strings = md.unit_strings()
    rel = _r(doc, md, "units")
    items: List[Finding] = []
    for b in f.blocks:
        refs = unit_refs(b)
        if models:
            for i, m in refs.get("model", []):
                if m.lower() not in models:
                    items.append(Finding("mod.units", "fatal",
                                         f"{b.name} uses the battle model {m}, which isn't in {where}.",
                                         file=rel, line=i + 1))
        if factions:
            for i, o in refs.get("ownership", []) + refs.get("era", []):
                if o.lower() not in factions and o.lower() not in cultures and o.lower() != "all":
                    items.append(Finding("mod.units", "fatal",
                                         f"{b.name} is owned by {o}, which is neither a faction nor a culture.",
                                         file=rel, line=i + 1))
        for key, known, file in (("accent", accents, "descr_sounds_accents.txt"),
                                 ("mount", mounts, "descr_mount.txt"),
                                 ("engine", engines, "descr_engines.txt")):
            if not known:
                continue
            for i, v in refs.get(key, []):
                if v.lower() not in known:
                    items.append(Finding("mod.units", "fatal", f"{b.name}'s {key} {v} isn't in {file}.",
                                         file=rel, line=i + 1))
        dic = refs.get("dictionary")
        if not dic:
            items.append(Finding("mod.units", "fatal", f"{b.name} has no dictionary line.", file=rel,
                                 line=b.start + 1))
        elif strings:
            key = dic[0][1]
            missing = [key + s for s in UNIT_TEXT_SUFFIXES if key + s not in strings]
            if missing:
                items.append(Finding("mod.units", "warn",
                                     f"{b.name}: {', '.join(missing)} missing from export_units.txt.",
                                     file=rel, line=dic[0][0] + 1))
        # ownership and era lines go together, in order, before recruit_priority_offset
        rank = {"ownership": 0, "era 0": 1, "era 1": 2, "era 2": 3}
        last, seen, terminal = -1, set(), False
        for i in range(b.start + 1, b.stop):
            t = b.file.doc.lines[i].split(";")[0].strip()
            if not t:
                continue
            w = t.split()
            if w[0] == "recruit_priority_offset":
                terminal = True
                continue
            key = "ownership" if w[0] == "ownership" else (f"era {w[1]}" if w[0] == "era" and len(w) > 1 else None)
            if key not in rank:
                continue
            why = ("comes after recruit_priority_offset" if terminal else
                   "appears twice" if key in seen else
                   "is out of order (ownership, era 0, era 1, era 2)" if rank[key] < last else "")
            if why:
                items.append(Finding("mod.units", "fatal",
                                     f"{b.name}: its {key} line {why}; the game stops reading units there.",
                                     file=rel, line=i + 1))
            seen.add(key)
            last = max(last, rank[key])
    return _capped(items, "... and {n:,} more unit problems.")


@rule("mod.models", "Battle models pointing at missing skeletons or factions", "fatal")
def _models(doc: MapDoc):
    md = _md(doc)
    db = md.modeldb()
    if db is not None:
        return _modeldb_models(md, db)
    f = md.text_models()
    if f is None:
        return
    skeletons = {x.lower() for x in md.names_of("skeletons")}
    factions = {x.lower() for x in _factions(md)}
    rel = _r(doc, md, "models")
    items = []
    for b in f.blocks:
        if skeletons:
            for key in ("skeleton", "skeleton_attachment_primary", "skeleton_attachment_secondary"):
                for i, v in b.values(key):
                    for sk in (x.strip() for x in v.split(",")):
                        if sk and sk.lower() not in skeletons:
                            items.append(Finding("mod.models", "fatal",
                                                 f"Model {b.name} uses the skeleton {sk}, which isn't in descr_skeleton.txt.",
                                                 file=rel, line=i + 1))
        if factions:
            for i, v in b.values("texture"):
                fac = v.split(",")[0].strip()
                if fac and fac.lower() != "merc" and fac.lower() not in factions and "/" not in fac and "." not in fac:
                    items.append(Finding("mod.models", "fatal",
                                         f"Model {b.name} has a texture for {fac}, which isn't a faction.",
                                         file=rel, line=i + 1))
    return _capped(items, "... and {n:,} more model problems.")


@rule("mod.sounds", "Sound accents and factions that don't match", "warn")
def _sounds(doc: MapDoc):
    md = _md(doc)
    f = md.file("accents")
    if f is None:
        return
    factions = _factions(md)
    low = {x.lower() for x in factions}
    covered: Set[str] = set()
    rel = _r(doc, md, "accents")
    for b in f.blocks:
        for i, v in b.values("factions"):
            for fac in (x.strip() for x in v.split(",")):
                if not fac:
                    continue
                covered.add(fac.lower())
                if low and fac.lower() not in low:
                    yield Finding("mod.sounds", "warn",
                                  f"Accent {b.name} lists {fac}, which isn't a faction.", file=rel, line=i + 1)
    for fac in sorted(factions):
        if fac.lower() not in covered:
            yield Finding("mod.sounds", "warn", f"{fac} has no sound accent, so its units are silent.",
                          file=rel)


@rule("mod.names", "Factions without names, or names for missing factions", "warn")
def _names(doc: MapDoc):
    md = _md(doc)
    f = md.file("names")
    factions = _factions(md)
    if f is None or not factions:
        return
    have = {x.lower() for x in f.names()}
    rel = _r(doc, md, "names")
    for fac in sorted(factions):
        if fac.lower() not in have:
            yield Finding("mod.names", "fatal", f"{fac} has no block in descr_names.txt, so its "
                          f"characters can't be named.", file=rel)
    low = {x.lower() for x in factions}
    for b in f.blocks:
        if b.name.lower() not in low:
            yield Finding("mod.names", "warn", f"descr_names.txt has names for {b.name}, which isn't a faction.",
                          file=rel, line=b.start + 1)


@rule("mod.text_header", "String tables without their header line", "warn")
def _text_header(doc: MapDoc):
    md = _md(doc)
    t = md.text_dir()
    for name in ("export_units.txt", "expanded.txt", "names.txt", "campaign_descriptions.txt"):
        p = t / name
        if not p.is_file():
            continue
        first = next((l for l in TextDoc.read(p).lines if l.strip()), "")
        if not first.lstrip().startswith(STRING_HEADER):
            yield Finding("mod.text_header", "warn",
                          f"{name} doesn't start with the '¬' header line the game's string "
                          f"tables have.", file=doc.mod.rel(p))


@rule("mod.strat_refs", "descr_strat.txt naming factions, units, traits or ancillaries that don't exist",
      "fatal")
def _strat_refs(doc: MapDoc):
    md = _md(doc)
    st = doc.strat
    if st is None:
        return
    rel = _rel(doc, "strat")
    factions = {x.lower() for x in _factions(md)}
    units = {x.lower() for x in md.names_of("units")}
    traits = {x.lower() for x in md.names_of("traits")}
    ancs = {x.lower() for x in md.names_of("ancillaries")}
    items: List[Finding] = []
    if factions:
        for fac in st.factions:
            if fac.name.lower() not in factions:
                items.append(Finding("mod.strat_refs", "fatal",
                                     f"The campaign has a faction {fac.name} that descr_sm_factions.txt doesn't define.",
                                     file=rel, line=fac.start + 1))
    for c in st.characters():
        if units:
            for i, u in c.unit_lines:
                if u.lower() not in units:
                    items.append(Finding("mod.strat_refs", "fatal",
                                         f"{c.name}'s army has a unit '{u}', which export_descr_unit.txt doesn't define.",
                                         file=rel, line=i + 1))
        if traits:
            for i, t, _ in c.traits:
                if t.lower() not in traits:
                    items.append(Finding("mod.strat_refs", "fatal",
                                         f"{c.name} has the trait {t}, which isn't in export_descr_character_traits.txt.",
                                         file=rel, line=i + 1))
        if ancs:
            for i, a in c.ancillaries:
                if a.lower() not in ancs:
                    items.append(Finding("mod.strat_refs", "fatal",
                                         f"{c.name} has the ancillary {a}, which isn't in export_descr_ancillaries.txt.",
                                         file=rel, line=i + 1))
    return _capped(items, "... and {n:,} more references to things that don't exist.")


TRIGGER_FILES = (("traits", "export_descr_character_traits.txt"),
                 ("ancillaries", "export_descr_ancillaries.txt"))
#: FactionType, CharFactionType, TargetFactionType and the like
_FACTION_TEST = re.compile(r"\b([A-Za-z]*FactionType)\s+([A-Za-z0-9_]+)")


@rule("mod.trigger_factions", "Triggers testing for factions the mod doesn't have", "warn")
def _trigger_factions(doc: MapDoc):
    md = _md(doc)
    factions = {x.lower() for x in _factions(md)}
    if not factions:
        return
    for key, name in TRIGGER_FILES:
        path = md.data / name
        if not path.is_file():
            continue
        found: Dict[str, List[int]] = {}
        for i, line in enumerate(TextDoc.read(path).lines):
            code = line.split(";", 1)[0]
            for m in _FACTION_TEST.finditer(code):
                if m.group(2).lower() not in factions:
                    found.setdefault(m.group(2), []).append(i)
        for fac, lines in sorted(found.items()):
            yield Finding("mod.trigger_factions", "warn",
                          f"{name} tests for the faction {fac} {len(lines):,} time(s), and the mod has no "
                          f"faction {fac}. The game logs \"resolveFaction: '{fac}' is not a known "
                          f"faction\" every time such a trigger is tested, and the test never passes.",
                          file=doc.mod.rel(path), line=lines[0] + 1)


@rule("mod.unit_values", "Unit lines with words or numbers the game doesn't take", "warn")
def _unit_values(doc: MapDoc):
    from ..edit.dataschema import unit_value_problems
    md = _md(doc)
    f = md.file("units")
    if f is None:
        return
    rel = _r(doc, md, "units")
    strings = md.unit_strings()
    items: List[Finding] = []
    for b in f.blocks:
        lines: Dict[str, List[Tuple[int, str]]] = {}
        for i in range(b.start + 1, b.stop):
            t = b.file.doc.lines[i].split(";")[0].strip()
            if t:
                w = t.split(None, 1)
                lines.setdefault(w[0], []).append((i, w[1].strip() if len(w) > 1 else ""))
        cat = (lines.get("category") or [(0, "")])[0][1]
        for key, msg in unit_value_problems(lambda k: [v for _, v in lines.get(k, [])], cat):
            at = (lines.get(key) or [(b.start, "")])[0][0]
            items.append(Finding("mod.unit_values", "warn", f"{b.name}: {msg}", file=rel, line=at + 1))
        dic = lines.get("dictionary")
        if dic and strings:
            key = dic[0][1].split()[0] if dic[0][1].split() else ""
            if key in strings and not strings[key].strip():
                items.append(Finding("mod.unit_values", "warn", f"{b.name}: its name {{{key}}} in export_units.txt "
                                     f"is empty.", file=rel, line=dic[0][0] + 1))
    return _capped(items, "... and {n:,} more unit value problems.")


@rule("mod.building_values", "Building levels with a material or settlement level the game doesn't take", "warn")
def _building_values(doc: MapDoc):
    p = doc.mod.data / "export_descr_buildings.txt"
    if not p.is_file():
        return
    allowed = {"material": {"wooden", "stone"},
               "settlement_min": {"village", "town", "large_town", "city", "large_city", "huge_city"},
               "classification": {"fortification", "infrastructure", "military", "religious", "convertion",
                                  "conversion", "guild", "other"}}
    items: List[Finding] = []
    for i, raw in enumerate(TextDoc.read(p).lines):
        w = raw.split(";")[0].split()
        if len(w) >= 2 and w[0] in allowed and w[1].lower() not in allowed[w[0]]:
            items.append(Finding("mod.building_values", "warn",
                                 f"{w[0]} {w[1]} isn't one the game knows ({', '.join(sorted(allowed[w[0]]))}).",
                                 file="data/export_descr_buildings.txt", line=i + 1))
    return _capped(items, "... and {n:,} more.")


@rule("mod.unused", "Battle models and mounts nothing uses", "note")
def _unused(doc: MapDoc):
    md = _md(doc)
    used: Set[str] = set()
    for rel in ("export_descr_unit.txt", "descr_mount.txt", "descr_engines.txt", "descr_sm_factions.txt",
                "descr_character.txt", "descr_rebel_factions.txt"):
        q = md.data / rel
        if q.is_file():
            for raw in TextDoc.read(q).lines:
                for w in re.split(r"[\s,]+", raw.split(";")[0]):
                    if w:
                        used.add(w.lower())
    if not used:
        return
    db = md.modeldb() if md.has_modeldb() else None
    names = [m.name for m in db.models] if db is not None else (md.names_of("models") if md.has("models") else [])
    idle = [n for n in names if n.lower() not in used and n.lower() != "blank"]
    if idle:
        yield Finding("mod.unused", "note",
                      f"{len(idle)} battle model(s) no unit, mount, engine or faction names "
                      f"({', '.join(idle[:8])}{'...' if len(idle) > 8 else ''}). They cost loading time; "
                      f"the game doesn't mind them.", file="data/unit_models/battle_models.modeldb")
    mf = md.file("mounts")
    eu = md.file("units")
    if mf is not None and eu is not None:
        mused = set()
        for b in eu.blocks:
            v = b.value("mount")
            if v:
                mused.add(v.strip().lower())
        for raw in (md.data / "descr_engines.txt").read_text("latin-1").splitlines() \
                if (md.data / "descr_engines.txt").is_file() else []:
            w = raw.split(";")[0].split(None, 1)
            if len(w) == 2 and w[0] in ("mount", "engine_mount"):
                mused.add(w[1].strip().lower())
        idle_m = [b.name for b in mf.blocks if b.name.lower() not in mused]
        if idle_m and len(idle_m) < len(mf.blocks):
            yield Finding("mod.unused", "note",
                          f"{len(idle_m)} mount(s) no unit rides ({', '.join(idle_m[:8])}"
                          f"{'...' if len(idle_m) > 8 else ''}).", file="data/descr_mount.txt")


# every faction of Medieval II and its four Kingdoms campaigns, so a vanilla
# name left in a script or sound file is caught even where the line's shape
# isn't known
VANILLA_FACTIONS = {
    "england", "scotland", "france", "hre", "denmark", "spain", "portugal", "milan", "venice", "papal_states",
    "sicily", "poland", "russia", "hungary", "byzantium", "moors", "egypt", "turks", "timurids", "mongols",
    "aztecs", "normans", "saxons", "teutonic_order", "lithuania", "novgorod", "norway", "wales", "ireland",
    "jerusalem", "antioch", "apachean", "chichimec", "mayans", "tarascans"}
_XML_FACTION = re.compile(r"<Faction>\s*([\w-]+)\s*</Faction>|\bFaction\s*=\s*\"([\w-]+)\"|"
                          r"<faction\s+name\s*=\s*\"([\w-]+)\"|<name>\s*([\w-]+)\s*</name>", re.I)
_TXT_FACTION = re.compile(r"\b(?:FactionType|I_IsFactionAIControlled|I_LocalFaction|I_FactionBesieging|"
                          r"I_FactionBesieged|I_NumberOfSettlements|I_FactionLeaderAttribute|"
                          r"I_FactionNearTile|I_CharacterTypeNearTile|IsFactionAIControlled|faction_name|"
                          r"set_faction_banner|kill_faction|set_faction_standing|faction|relationship\s+\w+)"
                          r"\s+([a-z][\w]*)", re.I)
_FACTION_FILES = ("export_descr_sounds_prebattle.txt", "descr_sounds_prebattle.txt", "descr_sounds_generic.txt",
                  "descr_sounds_db.xml", "descr_movies_tracks.xml", "descr_banners_new.xml",
                  "export_descr_advice.txt")
_CAMPAIGN_FILES = ("campaign_script.txt", "descr_events.txt", "descr_faction_movies.xml", "descr_mercenaries.txt")


def faction_names_in(text: str, xml: bool) -> List[Tuple[int, str]]:
    """(line, name) for every faction name a text names, as far as its shape tells."""
    out: List[Tuple[int, str]] = []
    for i, raw in enumerate(text.splitlines()):
        line = raw if xml else raw.split(";", 1)[0]
        if not line.strip():
            continue
        got = set()
        if xml:
            for m in _XML_FACTION.finditer(line):
                got.add(next(g for g in m.groups() if g))
        else:
            for m in _TXT_FACTION.finditer(line):
                got.add(m.group(1))
            for w in re.findall(r"[a-z_]+", line):
                if w in VANILLA_FACTIONS:
                    got.add(w)
        out += [(i + 1, g) for g in got]
    return out


@rule("mod.faction_names", "Scripts, sounds, movies and banners naming factions the mod doesn't have", "warn")
def _faction_names(doc: MapDoc):
    md = _md(doc)
    known = {x.lower() for x in _factions(md)}
    if not known:
        return
    known |= {x.lower() for x in md.names_of("cultures")} | {"none", "all", "slave", "default", "rebels"}
    files = [(md.data / rel, f"data/{rel}") for rel in _FACTION_FILES]
    for c in doc.mod.campaigns():
        cd = doc.mod.campaign_dir(c)
        files += [(cd / rel, doc.mod.rel(cd / rel)) for rel in _CAMPAIGN_FILES]
    for path, rel in files:
        if not path.is_file():
            continue
        text = TextDoc.read(path).text
        bad: Dict[str, List[int]] = {}
        for ln, name in faction_names_in(text, path.suffix.lower() == ".xml"):
            low = name.lower()
            if low in known:
                continue
            if path.name == "descr_sounds_db.xml" or low in VANILLA_FACTIONS or path.suffix.lower() != ".xml" \
                    and re.search(r"FactionType|relationship|faction", text.splitlines()[ln - 1], re.I):
                bad.setdefault(name, []).append(ln)
        for name, lines in sorted(bad.items(), key=lambda kv: kv[1][0]):
            sev = "fatal" if "sounds" in path.name else "warn"
            why = (" One bad faction name makes the game drop the whole sound database (it runs without sound)."
                   if sev == "fatal" else "")
            yield Finding("mod.faction_names", sev,
                          f"{path.name} names {name}, which isn't a faction of this mod "
                          f"(line{'s' if len(lines) > 1 else ''} {', '.join(map(str, lines[:6]))}"
                          f"{'...' if len(lines) > 6 else ''}).{why}", file=rel, line=lines[0])


_BIK = re.compile(r"[\w/\\.\-]+\.bik\b", re.I)


@rule("mod.movies", "Movies the mod's lists name that exist nowhere", "warn")
def _movies(doc: MapDoc):
    md = _md(doc)
    if md.packs is None and md.game_data is None:
        return                                  # the game's own movies can't be looked for
    lists = [(md.data / "descr_movies_tracks.xml", "data/descr_movies_tracks.xml")]
    for c in doc.mod.campaigns():
        p = doc.mod.campaign_dir(c) / "descr_faction_movies.xml"
        lists.append((p, doc.mod.rel(p)))
    for path, rel in lists:
        if not path.is_file():
            continue
        missing: Dict[str, int] = {}
        for i, raw in enumerate(TextDoc.read(path).lines):
            for m in _BIK.finditer(raw):
                name = m.group(0).replace("\\", "/")
                r = name if name.lower().startswith(("data/", "fmv/")) else f"fmv/{name}"
                if md.where(r) is None and name not in missing:
                    missing[name] = i + 1
        if missing:
            names = list(missing)
            yield Finding("mod.movies", "warn",
                          f"{path.name} names {len(names)} movie(s) found nowhere: {', '.join(names[:6])}"
                          f"{'...' if len(names) > 6 else ''}. The game stops on a missing movie with \"can't open "
                          f"video clip\" (M2EX's no_background_fmv skips the menu ones).",
                          file=rel, line=missing[names[0]])


@rule("mod.projectiles", "Unit weapons firing projectiles descr_projectile.txt doesn't have", "fatal")
def _projectiles(doc: MapDoc):
    md = _md(doc)
    f = md.file("units")
    raw = md.read_any("descr_projectile.txt")
    if f is None or raw is None:
        return
    text = raw.decode("latin-1", errors="replace")
    known = {m.group(1).lower() for m in re.finditer(r"^\s*projectile\s+(\S+)", text, re.M)}
    if not known:
        return
    rel = _r(doc, md, "units")
    items: List[Finding] = []
    for b in f.blocks:
        for key in ("stat_pri", "stat_sec", "stat_ter"):
            for i, v in b.values(key):
                p = [x.strip() for x in v.split(",")]
                if len(p) > 2 and p[2] and p[2].lower() != "no" and p[2].lower() not in known:
                    items.append(Finding("mod.projectiles", "fatal",
                                         f"{b.name}'s {key} fires {p[2]}, which isn't in descr_projectile.txt.",
                                         file=rel, line=i + 1))
    return _capped(items, "... and {n:,} more.")


@rule("mod.unit_cards", "Unit cards and info pictures", "warn")
def _unit_cards(doc: MapDoc):
    from ..game import cards
    md = _md(doc)
    if md.file("units") is None or not md.has("factions"):
        return
    found, orphans = cards.survey(md)
    present = {kind: (md.data / base).is_dir() for base, _, kind in cards.KINDS}
    # a mod with no such folder at all takes every picture from the game's packs
    for fc in found:
        for base, pattern, kind in cards.KINDS:
            if not present[kind]:
                continue
            folder = fc.folder.get(kind)
            miss = fc.missing.get(kind) or []
            if not miss:
                continue
            fallback = f"{base}/{cards.FALLBACK[kind]}"
            if folder is None:
                sug = fc.suggestion.get(kind)
                hint = (f" The folder {base}/{sug[0]} (named for no faction) has {sug[1]} of them: "
                        f"Mod > Unit card folders can copy them across." if sug else "")
                yield Finding("mod.unit_cards", "warn",
                              f"{fc.faction} has no {base}/{fc.faction} folder, and {len(miss)} of the "
                              f"{len(fc.units)} unit(s) it owns have no {kind} in {fallback} either "
                              f"({', '.join(miss[:5])}{'...' if len(miss) > 5 else ''}).{hint}",
                              file=f"data/{base}")
            else:
                yield Finding("mod.unit_cards", "note",
                              f"{len(miss)} of {fc.faction}'s {len(fc.units)} unit(s) have no {kind} in "
                              f"{base}/{folder} or {fallback} ({', '.join(miss[:5])}"
                              f"{'...' if len(miss) > 5 else ''})"
                              + ("." if md.packs is not None else "; the game's packs weren't looked in, so "
                                 "some may be vanilla pictures."), file=f"data/{base}/{folder}")


_FILE_REF = re.compile(r"[\w./\\\-' #\[\]]+?\.(?:mesh|texture|dds|tga|spr|cas)\b", re.IGNORECASE)


def referenced_files(md: ModData) -> Dict[str, List[str]]:
    """file that names them -> files it names (relative to data), each once."""
    out: Dict[str, List[str]] = {}
    db = md.modeldb()
    if db is not None:
        out["unit_models/battle_models.modeldb"] = sorted({f.replace("\\", "/") for m in db.models for f in m.files()})
    elif md.text_models() is not None:
        t = (md.data / "descr_model_battle.txt").read_text(encoding="latin-1", errors="replace")
        out["descr_model_battle.txt"] = sorted({m.strip().replace("\\", "/") for m in _FILE_REF.findall(
            "\n".join(l.split(";")[0] for l in t.splitlines()))})
    for name in ("descr_model_strat.txt", "descr_banners_new.xml"):
        p = md.data / name
        if p.is_file():
            t = p.read_text(encoding="latin-1", errors="replace")
            if name.endswith(".txt"):
                t = "\n".join(l.split(";")[0] for l in t.splitlines())
            refs = set()
            for m in _FILE_REF.findall(t):
                m = m.strip().strip('"').replace("\\", "/")
                m = m.split(">")[-1].split("=")[-1].strip().strip('"')
                if "/" in m:
                    refs.add(m)
            out[name] = sorted(refs)
    f = md.file("factions")
    if f is not None:
        refs = set()
        for b in f.blocks:
            for key in ("symbol", "rebel_symbol", "loading_logo"):
                v = b.value(key)
                if v:
                    refs.add(v.split()[0].replace("\\", "/"))
        out["descr_sm_factions.txt"] = sorted(refs)
    return out


@rule("mod.files", "Files the mod names that exist nowhere", "warn")
def _named_files(doc: MapDoc):
    md = _md(doc)
    packs = md.packs
    for src, refs in referenced_files(md).items():
        missing = [r for r in refs if md.where(r) is None]
        if not missing:
            continue
        if packs is None:
            yield Finding("mod.files", "note",
                          f"{src} names {len(missing):,} file(s) (of {len(refs):,}) that are neither in the mod "
                          f"nor in the game's loose data, e.g. {', '.join(missing[:4])}. The game's packs couldn't "
                          f"be looked in (the mod isn't inside a game's mods folder), so many of these may be "
                          f"vanilla files.", file=f"data/{src}")
            continue
        yield Finding("mod.files", "warn",
                      f"{src} names {len(missing):,} file(s) (of {len(refs):,}) found neither in the mod, the "
                      f"game's data folder nor its packs: {', '.join(missing[:8])}"
                      f"{'...' if len(missing) > 8 else ''}", file=f"data/{src}")


def _modeldb_models(md: ModData, db):
    """The same checks on a binary modeldb: each mount's skeletons and each
    texture set's faction."""
    skeletons = {x.lower() for x in md.names_of("skeletons")}
    factions = {x.lower() for x in _factions(md)}
    rel = "data/unit_models/battle_models.modeldb"
    bad_sk: Dict[str, List[str]] = {}
    bad_fac: Dict[str, List[str]] = {}
    for m in db.models:
        if skeletons:
            for mt in m.mounts:
                for sk in (mt.skeleton, mt.skeleton2):
                    if sk and sk != "0" and sk.lower() not in skeletons:
                        bad_sk.setdefault(sk, []).append(m.name)
        if factions:
            for t in m.textures + m.attachments:
                f = t.faction
                if f and f.lower() != "merc" and f.lower() not in factions:
                    bad_fac.setdefault(f, []).append(m.name)
    items = []
    for sk, models in sorted(bad_sk.items()):
        ms = sorted(set(models))
        items.append(Finding("mod.models", "fatal",
                             f"{len(ms)} model(s) use the skeleton {sk}, which isn't in descr_skeleton.txt: "
                             f"{', '.join(ms[:6])}{'...' if len(ms) > 6 else ''}.", file=rel))
    for fac, models in sorted(bad_fac.items()):
        ms = sorted(set(models))
        items.append(Finding("mod.models", "warn",
                             f"{len(ms)} model(s) have textures for {fac}, which isn't a faction here, so those "
                             f"texture sets are never used: "
                             f"{', '.join(ms[:6])}{'...' if len(ms) > 6 else ''}.", file=rel))
    return _capped(items, "... and {n:,} more model problems.")


@rule("mod.dmb", "A descr_model_battle.txt Medieval II doesn't read", "note")
def _dmb(doc: MapDoc):
    md = _md(doc)
    if not (md.data / "descr_model_battle.txt").is_file():
        return
    if md.has_modeldb():
        yield Finding("mod.dmb", "note",
                      "This mod has a descr_model_battle.txt beside unit_models/battle_models.modeldb. Medieval II "
                      "reads only the modeldb (descr_model_battle.txt is Rome: Total War's file), so this one is "
                      "ignored, and the Studio ignores it too.", file="data/descr_model_battle.txt")
    else:
        yield Finding("mod.dmb", "note",
                      "This mod keeps its battle models in descr_model_battle.txt and has no "
                      "unit_models/battle_models.modeldb. Medieval II reads its models from the modeldb "
                      "(descr_model_battle.txt is Rome: Total War's file), so the game uses vanilla's models.",
                      file="data/descr_model_battle.txt")


def missing_files_report(md: ModData) -> str:
    """Every file the mod names and where the game would find it, as text:
    a summary per source file, then each missing file in full."""
    import datetime
    refs = referenced_files(md)
    out = [f"Files named by {md.data.parent.name} - {datetime.date.today().isoformat()}",
           "Looked for in the mod, the game's data folder and the packs "
           + ("(the mod's own, then the game's)." if md.packs is not None else
              "- the packs couldn't be looked in (the mod isn't inside a game's mods folder)."), ""]
    missing_all = {}
    for src, names in refs.items():
        counts = {"mod": 0, "game": 0, "pack": 0, None: 0}
        missing = []
        for r in names:
            w = md.where(r)
            counts[w] += 1
            if w is None:
                missing.append(r)
        missing_all[src] = missing
        out.append(f"{src}: {len(names):,} file(s) - {counts['mod']:,} in the mod, {counts['game']:,} in the "
                   f"game's data, {counts['pack']:,} in packs, {counts[None]:,} missing")
    for src, missing in missing_all.items():
        if missing:
            out += ["", f"== Missing, named by {src} ({len(missing):,}) =="] + missing
    if not any(missing_all.values()):
        out += ["", "Nothing is missing."]
    return "\r\n".join(out) + "\r\n"
