"""twex check: what is wrong with a mod, for both games, as one list.

Every finding has a code, a severity, the file and line where there is one,
and the code of an automatic fix where there is one (see fixes.py). Rules
follow references between files - the campaign to the factions, regions,
units and buildings it names; units to their names and models; buildings to
the units they recruit - through the mod and then the base data behind it,
as the engine does.

Where the rules come from:

  * rex_data_lint in the REX/M2EX testing hub by Warrior_Queen
    (https://github.com/unlimited-fun-ship-it/rex-m2ex-testing-hub): the
    campaign sections, header factions, strat references, duplicate region
    ownership, unit ownership, max_factions and slave-order rules. Rewritten
    here on this project's readers, for both games.
  * M2EX Studio's Check map by KingSav3ge / Ian Cameron of T!DEMarch Studios
    (https://github.com/KingSav3ge/M2EX-Studio): the descr_strat.txt line
    lint (ported in edit/strat.py), and the unit-name, unit-in-army and
    building-reference rules, reworked for both games.
  * Rovdyr's development notes for A World in Total War
    (Rovdyr740/World_In_Total_War, _dev/agents): what a ported unit needs
    (mount, projectiles, cards, names, model), the battle-model file's
    length-prefixed strings, the map's size rule for map_heights.tga, ports
    on the coast, map.rwm after map changes, strings-file keys and region
    names. His notes carry no licence, so the facts were taken and the
    rules written here in this project's words (the "Rovdyr's notes" section).

Severities, worst first: fatal (the game won't load the campaign, or
crashes), error (it loads wrong), warning (probably a mistake), note.
"""
from __future__ import annotations

import difflib
from collections import Counter
from dataclasses import asdict, dataclass
import re
from typing import Callable, Dict, List, Optional

from ..edit import strat as edit_strat
from ..formats import mapscan, moddata
from ..formats import modeldb as modeldb_fmt
from ..formats.tga import TgaError, read_size, read_tga
from ..formats.text import TextDoc, clean_lines, read_text
from ..games import GameProfile
from ..mod import Mod, ModError

SEVERITIES = ("fatal", "error", "warning", "note")


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    file: str = ""
    line: Optional[int] = None
    fix: str = ""

    def as_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in ("", None)}

    def text(self) -> str:
        where = f"  [{self.file}{':' + str(self.line) if self.line else ''}]" if self.file else ""
        return f"{self.severity:<7} {self.code}: {self.message}{where}" + (f"  (fix: {self.fix})" if self.fix else "")


class Context:
    """What the rules share: the mod, its game, and each file read once."""

    def __init__(self, mod: Mod, game: GameProfile, campaign: Optional[str]):
        self.mod, self.game, self.campaign = mod, game, campaign
        self.findings: List[Finding] = []
        self._cache: Dict[str, object] = {}

    def add(self, code: str, severity: str, message: str, path=None, line: Optional[int] = None,
            fix: str = "") -> None:
        self.findings.append(Finding(code, severity, message, self.mod.rel(path) if path else "", line, fix))

    def _once(self, key: str, make: Callable[[], object]):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    def file(self, rel: str):
        return self._once("file:" + rel, lambda: self.mod.find(rel))

    def text(self, rel: str) -> Optional[str]:
        p = self.file(rel)
        return self._once("text:" + rel, lambda: read_text(p)) if p else None

    # -- parsed files, None when the mod and its base don't have them --------
    @property
    def factions(self) -> Optional[List[moddata.FactionDef]]:
        t = self.text("descr_sm_factions.txt")
        return self._once("factions", lambda: moddata.parse_sm_factions(t)) if t is not None else None

    @property
    def rr(self) -> bool:
        """Rome Remastered data (see twex.rr): some of its files are read in RR's forms."""
        if self.game.id != "rex":
            return False
        from .. import rr as rr_mod
        return self._once("rr", lambda: rr_mod.is_rr(self.mod))

    @property
    def faction_names(self) -> Optional[set]:
        return {f.name for f in self.factions} if self.factions is not None else None

    @property
    def faction_groups(self) -> set:
        """Rome Remastered's faction groups (fgroup_*): each faction's tags in descr_sm_factions.txt, and the
        groups descr_faction_groups.txt names. EDB and EDU factions { } lists may name a group."""
        def read():
            out = set()
            for f in self.factions or ():
                out |= {t.lower() for t in (f.fields.get("tags") or "").split()}
            t = self.text("descr_faction_groups.txt")
            if t is not None:
                out |= {m.group(1).lower() for _n, s in clean_lines(t)
                        for m in [re.match(r"(?:group\s+)?(fgroup_\w+)", s, re.I)] if m}
            return out
        return self._once("faction_groups", read)

    @property
    def cultures(self) -> set:
        t = self.text("descr_cultures.txt")
        return set(self._once("cultures", lambda: moddata.parse_cultures(t))) if t is not None else set()

    @property
    def units(self) -> Optional[List[moddata.UnitRef]]:
        t = self.text("export_descr_unit.txt")
        return self._once("units", lambda: moddata.parse_unit_refs(t)) if t is not None else None

    @property
    def eop_units(self) -> set:
        """Unit types an EOP mod adds from files at run time (eopData, M2TWEOPDU.addEopEduEntryFromFile)."""
        from ..ex import eop
        return self._once("eop_units", lambda: {u["type"] for u in eop.eop_units(self.mod.root)})

    @property
    def buildings(self):
        t = self.text("export_descr_buildings.txt")
        return self._once("buildings", lambda: moddata.parse_buildings(t)) if t is not None else None

    @property
    def strat_path(self):
        return self.mod.campaign_file(self.campaign, "descr_strat.txt") if self.campaign else None

    @property
    def strat(self):
        p = self.strat_path
        return self._once("strat", lambda: self.mod.strat(self.campaign)) if p else None

    @property
    def regions(self):
        if not self.campaign or not self.mod.campaign_file(self.campaign, "descr_regions.txt"):
            return None
        return self._once("regions", lambda: self.mod.regions(self.campaign))


    @property
    def map_path(self):
        return self.mod.campaign_file(self.campaign, "map_regions.tga") if self.campaign else None

    @property
    def map_scan(self):
        """The scan of map_regions.tga, or None when there is no map or it can't be read (a rule says why)."""
        p = self.map_path
        if p is None or is_lfs_pointer(p):
            return None

        def make():
            try:
                return mapscan.scan(read_tga(p))
            except (TgaError, OSError):
                return None
        return self._once("map", make)


def is_lfs_pointer(path) -> bool:
    """A Git LFS pointer: the small text file left where a large file belongs until git lfs pull fetches it."""
    try:
        with open(path, "rb") as f:
            return f.read(40).startswith(b"version https://git-lfs.github.com/spec")
    except OSError:
        return False


RULES: List[tuple] = []     # (code prefix, games, function)


def rule(prefix: str, games=("m2ex", "rex")):
    def deco(fn):
        RULES.append((prefix, tuple(games), fn))
        return fn
    return deco


# ---------------------------------------------------------------------------
# the campaign

@rule("strat")
def _strat_lines(c: Context) -> None:
    p = c.strat_path
    if p is None:
        return
    doc = TextDoc.read(p)
    for i, why in edit_strat.lint(doc, c.game.id):
        c.add("strat.line", "error", why, p, i + 1)
    for problem in c.strat.problems:
        c.add("strat.unread", "warning", problem, p)


@rule("strat")
def _strat_rosters(c: Context) -> None:
    st, p = c.strat, c.strat_path
    if st is None:
        return
    for roster in ("playable", "unlockable", "nonplayable"):
        if roster not in st.lists:
            c.add("strat.roster_missing", "fatal",
                  f"The campaign has no '{roster}' list. All three must be there, even if empty.", p,
                  fix="strat.add_missing_rosters")
    listed = Counter(n.lower() for names in st.lists.values() for n in names)
    known = c.faction_names
    for name, n in listed.items():
        if n > 1:
            c.add("strat.roster_twice", "error", f"{name} is in the playable/unlockable/nonplayable lists {n} times.", p)
        if known is not None and name not in known:
            c.add("strat.roster_unknown", "fatal", f"The campaign lists {name}, which descr_sm_factions.txt doesn't define.", p)
    seen = Counter(f.name.lower() for f in st.factions)
    for f in st.factions:
        name = f.name.lower()
        if known is not None and name not in known:
            c.add("strat.faction_unknown", "fatal", f"faction {f.name} isn't defined in descr_sm_factions.txt.", p, f.line)
        if name not in listed:
            c.add("strat.faction_unlisted", "error",
                  f"faction {f.name} has a section but is in none of the playable/unlockable/nonplayable lists.", p, f.line,
                  fix="strat.list_unlisted_factions")
        if seen[name] > 1:
            c.add("strat.faction_twice", "fatal", f"faction {f.name} has {seen[name]} sections.", p, f.line)
            seen[name] = 0
    for name in listed:
        if name not in seen:
            c.add("strat.roster_no_section", "error", f"{name} is listed but has no faction section.", p)
    # the slave faction's section comes last (rex_data_lint: strat-order)
    names = [f.name.lower() for f in st.factions]
    # Rome only: Medieval II campaigns with factions after the rebels load (seen in a large M2EX mod)
    if c.game.id == "rex" and c.game.rebel_faction in names and names[-1] != c.game.rebel_faction:
        after = names[names.index(c.game.rebel_faction) + 1:]
        c.add("strat.slave_not_last", "warning",
              f"{', '.join(after)} come{'s' if len(after) == 1 else ''} after the {c.game.rebel_faction} section; "
              f"the rebels are expected last.", p)


@rule("strat")
def _strat_army_size(c: Context) -> None:
    """descr_strat armies over the army-size cap (ex.limits): extra units are skipped."""
    from ..ex import limits
    st = c.strat
    if st is None:
        return
    small, large = limits.army_cap(False), limits.army_cap(True)
    for f in st.factions:
        for name, n, line in ([(f"{ch.name}'s army", len(ch.units), ch.line) for ch in f.characters]
                              + [(f"{s.region}'s garrison", len(s.garrison), s.line) for s in f.settlements]):
            if n > large:
                c.add("strat.army_over_cap", "error",
                      f"{f.name}: {name} has {n} units; no army can hold more than {large}, so the "
                      f"engine skips the last {n - large}.", c.strat_path, line)
            elif n > small:
                c.add("strat.army_over_classic_cap", "warning",
                      f"{f.name}: {name} has {n} units. Players on the 20-unit army size lose the last "
                      f"{n - small}; only the 40-unit modes keep them all.", c.strat_path, line)


@rule("strat")
def _strat_regions(c: Context) -> None:
    st, p = c.strat, c.strat_path
    if st is None:
        return
    regions = {r.name.lower() for r in c.regions} if c.regions else None
    owners: Dict[str, List[str]] = {}
    for f in st.factions:
        for s in f.settlements:
            if not s.region:
                c.add("strat.settlement_no_region", "fatal", f"A settlement of {f.name} has no region line.", p, s.line)
                continue
            owners.setdefault(s.region.lower(), []).append(f.name)
            if regions is not None and s.region.lower() not in regions:
                c.add("strat.region_unknown", "fatal",
                      f"{f.name} has a settlement in {s.region}, which descr_regions.txt doesn't have.", p, s.line)
    for region, who in owners.items():
        if len(who) > 1:
            c.add("strat.region_twice", "fatal", f"{region} has {len(who)} settlements ({', '.join(who)}).", p)
    if regions is not None and owners:
        cityless = {r.name.lower() for r in c.regions if r.wasteland}
        empty = sorted(regions - set(owners) - cityless)
        if empty:
            c.add("strat.region_no_settlement", "warning",
                  f"{len(empty)} region(s) in descr_regions.txt have no settlement in the campaign: "
                  + ", ".join(empty[:8]) + (" ..." if len(empty) > 8 else ""), p)
    for f in st.factions:
        flags = set(f.flags)
        emerging = flags & {"dead_until_resurrected", "dead_until_emerged"}
        if f.name.lower() != c.game.rebel_faction and not emerging:
            if not f.settlements and not f.characters:
                c.add("strat.faction_empty", "warning",
                      f"{f.name} starts with no settlement and no character, and isn't marked as emerging later.", p, f.line)


def _unit_case(c: Context, code: str, where: str, name: str, spelled: str, path, line) -> None:
    """A unit named with other capitals than export_descr_unit.txt gives it. M2EX Studio's checks
    (run on real mods) treat it as the same unit; how the engine treats it isn't confirmed, so it is a
    warning, not a fatal error."""
    c.add(code, "warning", f"{where} '{name}', which export_descr_unit.txt spells '{spelled}'. Other checks "
          "count this as the same unit, but whether the game does isn't confirmed: match the capitals to be "
          "safe.", path, line)


@rule("strat")
def _strat_units(c: Context) -> None:
    st, p = c.strat, c.strat_path
    if st is None or c.units is None:
        return
    known = {u.type for u in c.units} | c.eop_units
    low = {**{u.lower(): u for u in c.eop_units}, **{u.type.lower(): u.type for u in c.units}}
    for f in st.factions:
        for who, units in ([(f"{ch.name} of {f.name} leads", ch.units) for ch in f.characters]
                           + [(f"{s.region}'s garrison has", s.garrison) for s in f.settlements]):
            for u in units:
                if u.type in known:
                    continue
                if u.type.lower() in low:
                    _unit_case(c, "strat.unit_case", who, u.type, low[u.type.lower()], p, u.line)
                else:
                    c.add("strat.unit_unknown", "fatal",
                          f"{who} '{u.type}', which export_descr_unit.txt doesn't have.", p, u.line)


@rule("strat")
def _strat_buildings(c: Context) -> None:
    st, p = c.strat, c.strat_path
    if st is None or c.buildings is None:
        return
    trees = {t.name: set(t.levels) for t in c.buildings[0]}
    for f in st.factions:
        for s in f.settlements:
            for tree, level in s.buildings:
                if tree.lower() not in trees:
                    c.add("strat.building_unknown", "fatal",
                          f"{s.region} starts with building '{tree}', which export_descr_buildings.txt doesn't have.", p, s.line)
                elif level.lower() not in trees[tree.lower()]:
                    c.add("strat.building_level_unknown", "fatal",
                          f"{s.region} starts with {tree} {level}, a level that building doesn't have.", p, s.line)


# ---------------------------------------------------------------------------
# factions

@rule("factions")
def _factions(c: Context) -> None:
    facs, p = c.factions, c.file("descr_sm_factions.txt")
    if facs is None:
        return
    if not facs:
        from ..formats import feraljson
        t = c.text("descr_sm_factions.txt") or ""
        if feraljson.looks_like(t):
            _f, err = moddata.read_sm_factions_rr(t)
            line = None
            mline = re.match(r"line (\d+): ", err)
            if mline:
                line = int(mline.group(1))
            c.add("factions.rr_unreadable", "fatal", "descr_sm_factions.txt is in Rome Remastered's JSON form, "
                  f"and it can't be read: {err or 'no factions in it'}.", p, line)
            return
        c.add("factions.none", "fatal", "descr_sm_factions.txt defines no factions. A mod's file replaces the "
              "game's whole file, so an empty one means a game with no factions.", p)
        return
    seen = Counter(f.name for f in facs)
    for f in facs:
        if seen[f.name] > 1:
            c.add("factions.twice", "fatal", f"{f.name} is defined {seen[f.name]} times.", p, f.line)
            seen[f.name] = 0
        culture = f.fields.get("culture", "").lower()
        if not culture:
            c.add("factions.no_culture", "fatal", f"{f.name} has no culture.", p, f.line)
        elif c.cultures and culture not in c.cultures:
            c.add("factions.culture_unknown", "fatal", f"{f.name} has culture {culture}, which descr_cultures.txt doesn't define.", p, f.line)
    ex = c.text("descr_ex.txt")
    if ex is not None:
        setting = moddata.parse_ex_settings(ex).get("max_factions")
        if setting and setting[0].isdigit() and len(facs) > int(setting[0]):
            c.add("factions.over_max", "fatal",
                  f"{len(facs)} factions are defined but descr_ex.txt sets max_factions {setting[0]}.",
                  c.file("descr_ex.txt"), setting[1])
    elif len(facs) > c.game.vanilla_faction_limit:
        c.add("factions.over_vanilla_limit", "warning",
              f"{len(facs)} factions: the original game stops at {c.game.vanilla_faction_limit}. "
              f"{c.game.title} takes more with max_factions in descr_ex.txt.", p)
    if c.faction_names and c.game.rebel_faction not in c.faction_names:
        c.add("factions.no_rebels", "fatal", f"There is no {c.game.rebel_faction} faction: the game needs it for rebels.", p)


# ---------------------------------------------------------------------------
# units

@rule("units")
def _units(c: Context) -> None:
    units, p = c.units, c.file("export_descr_unit.txt")
    if units is None:
        return
    seen = Counter(u.type for u in units)
    dicts = Counter(u.dictionary.lower() for u in units if u.dictionary)
    owners_ok = (c.faction_names or set()) | c.cultures | {"all"}
    for u in units:
        if seen[u.type] > 1:
            c.add("units.type_twice", "fatal", f"Unit type '{u.type}' is defined {seen[u.type]} times.", p, u.line)
            seen[u.type] = 0
        if not u.dictionary:
            c.add("units.no_dictionary", "fatal", f"'{u.type}' has no dictionary line.", p, u.line)
        elif dicts[u.dictionary.lower()] > 1:
            c.add("units.dictionary_twice", "error",
                  f"dictionary {u.dictionary} is used by {dicts[u.dictionary.lower()]} units; they will share a name and card.",
                  p, u.dictionary_line)
            dicts[u.dictionary.lower()] = 0
        if c.faction_names:
            for o in u.owners:
                if o not in owners_ok:
                    c.add("units.owner_unknown", "error", f"'{u.type}' is owned by '{o}', which is no faction or culture.", p, u.owners_line)


@rule("units")
def _unit_names(c: Context) -> None:
    units = c.units
    if units is None:
        return
    p = c.mod.text_file("export_units.txt")
    if p is None:
        return        # the names are in the game's compiled strings: nothing to compare with
    keys = {k.lower() for k in moddata.parse_string_keys(read_text(p))}
    missing = [u for u in units if u.dictionary and u.dictionary.lower() not in keys]
    edu = c.file("export_descr_unit.txt")
    for u in missing[:200]:
        c.add("units.name_missing", "error",
              f"'{u.type}' has no name: {{{u.dictionary}}} isn't in {c.mod.rel(p)}.", edu, u.dictionary_line,
              fix="units.add_missing_names")


@rule("units", games=("rex",))
def _unit_models_rex(c: Context) -> None:
    units, dmb = c.units, c.text("descr_model_battle.txt")
    if units is None or dmb is None:
        return
    models = moddata.parse_model_types(dmb)
    p = c.file("export_descr_unit.txt")
    for u in units:
        if u.soldier and u.soldier.lower() not in models:
            c.add("units.model_unknown", "fatal",
                  f"'{u.type}' uses soldier model {u.soldier}, which descr_model_battle.txt doesn't have.", p, u.soldier_line)


@rule("units", games=("m2ex",))
def _unit_models_m2ex(c: Context) -> None:
    caps = c.text("descr_caps_ex.txt")
    if caps and re.search(r"^\s*model_battle_source\s+text\b", caps, re.M):
        # M2EX then reads descr_model_battle.txt and never opens battle_models.modeldb
        units, dmb = c.units, c.text("descr_model_battle.txt")
        if units is None or dmb is None:
            return
        models = moddata.parse_model_types(dmb)
        p = c.file("export_descr_unit.txt")
        for u in units:
            if u.soldier and u.soldier.lower() not in models:
                c.add("units.model_unknown", "fatal", f"'{u.type}' uses soldier model {u.soldier}, which "
                      "descr_model_battle.txt doesn't have (descr_caps_ex.txt: model_battle_source text).",
                      p, u.soldier_line)
        return
    units, db = c.units, c.file("unit_models/battle_models.modeldb")
    if units is None or db is None:
        return
    names = moddata.parse_modeldb_names(db.read_bytes().decode("latin-1"))
    if not names:
        return
    p = c.file("export_descr_unit.txt")
    for u in units:
        if u.soldier and u.soldier.lower() not in names:
            c.add("units.model_unknown", "fatal",
                  f"'{u.type}' uses soldier model {u.soldier}, which battle_models.modeldb doesn't have.", p, u.soldier_line)


# ---------------------------------------------------------------------------
# buildings

@rule("buildings")
def _buildings(c: Context) -> None:
    if c.buildings is None:
        return
    trees, _hidden = c.buildings
    p = c.file("export_descr_buildings.txt")
    seen = Counter(t.name for t in trees)
    for t in trees:
        if seen[t.name] > 1:
            c.add("buildings.tree_twice", "fatal", f"building {t.name} is defined {seen[t.name]} times.", p, t.line)
            seen[t.name] = 0
        if not t.levels:
            c.add("buildings.no_levels", "error", f"building {t.name} has no levels line.", p, t.line)
    if c.units is not None:
        known = {u.type for u in c.units} | c.eop_units
        low = {**{u.lower(): u for u in c.eop_units}, **{u.type.lower(): u.type for u in c.units}}
        reported = set()
        for t in trees:
            for unit, line in t.recruits:
                if unit in known or unit in reported:
                    continue
                reported.add(unit)
                if unit.lower() in low:
                    _unit_case(c, "buildings.unit_case", f"{t.name} recruits", unit, low[unit.lower()], p, line)
                else:
                    c.add("buildings.unit_unknown", "fatal",
                          f"{t.name} recruits '{unit}', which export_descr_unit.txt doesn't have.", p, line)
    if c.faction_names:
        ok = c.faction_names | c.cultures | c.faction_groups | {"all"}
        unknown = Counter(name for t in trees for name, _line in t.faction_refs if name not in ok)
        if unknown:
            # the original games' own file names factions that aren't in play, so this is a note
            c.add("buildings.faction_unknown", "note",
                  "Building requirements name factions or cultures that aren't defined: "
                  + ", ".join(f"{n} ({k})" for n, k in unknown.most_common(8)) + (" ..." if len(unknown) > 8 else ""), p)
    if len(trees) > c.game.vanilla_building_tree_limit:
        c.add("buildings.over_vanilla_limit", "note",
              f"{len(trees)} building trees: the original game stops at {c.game.vanilla_building_tree_limit}.", p)


@rule("buildings")
def _buildings_levels(c: Context) -> None:
    """The traps the engine's building explorer notes describe: an upgrade with construction 0 never finishes,
    a level > 0 that no upgrades entry points to can never be built, a level 0 with construction 0 is never
    offered as new construction, and upgrades only go to a later level of the levels line."""
    t = c.text("export_descr_buildings.txt")
    if t is None:
        return
    p = c.file("export_descr_buildings.txt")
    for ch in moddata.parse_edb_levels(t):
        order = {name: i for i, name in enumerate(ch.levels)}
        targets = set()
        for lv in ch.defined.values():
            i = order.get(lv.name)
            for target, ln in lv.upgrades:
                targets.add(target)
                j = order.get(target)
                if j is None:
                    c.add("buildings.upgrade_unknown", "error", f"building {ch.name}: {lv.name} upgrades to "
                          f"{target}, which isn't in the chain's levels line.", p, ln)
                elif i is not None and j <= i:
                    c.add("buildings.upgrade_backwards", "error", f"building {ch.name}: {lv.name} upgrades to "
                          f"{target}, which comes before it in the levels line; the engine only takes upgrades to "
                          "a later level and rejects this one.", p, ln)
        for lv in ch.defined.values():
            i = order.get(lv.name)
            if i is None:
                continue
            if i > 0 and lv.name not in targets:
                c.add("buildings.level_unreachable", "warning", f"building {ch.name}: no upgrades entry leads to "
                      f"{lv.name}, so it can never be built (the engine fills each level's faction list only "
                      "along upgrade edges).", p, lv.line)
            if lv.construction == 0:
                if i > 0:
                    c.add("buildings.construction_zero", "error", f"building {ch.name}: {lv.name} has construction "
                          "0; the upgrade is offered but never finishes (0 points never reach 100%), unless a "
                          "turn-reduction bonus lifts it to 1. Give it construction 1 or more.", p,
                          lv.construction_line)
                else:
                    c.add("buildings.construction_zero_root", "note", f"building {ch.name}: {lv.name} is level 0 "
                          "with construction 0, so it is never offered as new construction; only descr_strat or a "
                          "script can place it.", p, lv.construction_line)


@rule("buildings")
def _buildings_rr_grammar(c: Context) -> None:
    """Rome Remastered's EDB grammar: tags, alias, tag, classification, no_building_tagged, is_toggled and
    extra_*_points. Rome Remastered reads all of it. The Pontus REX build reads tags, alias, classification,
    no_building_tagged and display_string, but not is_toggled or extra_*_points. M2EX isn't known to read any."""
    t = c.text("export_descr_buildings.txt")
    if t is None:
        return
    g = moddata.parse_edb_grammar(t)
    if not g.used():
        return
    p = c.file("export_descr_buildings.txt")
    rex_reads = c.rr or c.game.id == "rex"
    if not rex_reads:
        used = ([("tags { }", g.tags_line)] if g.tags_line else []) \
            + [(f"alias {a}", ln) for a, (ln, _d) in g.aliases.items()] \
            + [("tag", ln) for _b, _t, ln in g.building_tags] + [("classification", ln) for _b, _v, ln in g.classifications] \
            + [("no_building_tagged", ln) for _t, ln in g.tagged_refs] + [("is_toggled", ln) for _t, ln in g.toggles] \
            + [(w, ln) for w, ln in g.extra_points]
        used.sort(key=lambda x: x[1])
        kinds = sorted({k.split()[0] for k, _ln in used})
        c.add("buildings.rr_grammar", "warning",
              f"{len(used)} line(s) use Rome Remastered's EDB grammar ({', '.join(kinds)}); {c.game.title} isn't "
              "known to read it, and an EDB line the engine doesn't know can stop the file being read.",
              p, used[0][1])
        return
    from ..formats import rrfiles
    for name, ln in g.toggles:
        if name.lower() not in rrfiles.TOGGLE_FEATURES:
            c.add("buildings.toggle_unknown", "warning", f'is_toggled "{name}" isn\'t one of RR\'s toggle '
                  "features (toggles/classic and remastered)." + rrfiles._near(name.lower(), rrfiles.TOGGLE_FEATURES),
                  p, ln)
    if not c.rr:
        rr_only = [(f'is_toggled "{n}"', ln) for n, ln in g.toggles] + list(g.extra_points)
        if rr_only:
            rr_only.sort(key=lambda x: x[1])
            c.add("buildings.rr_only", "warning",
                  f"{len(rr_only)} line(s) use Rome Remastered EDB lines the Pontus REX build doesn't read "
                  f"({', '.join(sorted({w.split()[0] for w, _ in rr_only}))}): REX ignores them or stops at them.",
                  p, rr_only[0][1])
    for b, tag, ln in g.building_tags:
        if tag not in g.tags:
            c.add("buildings.tag_undeclared", "error",
                  f"building {b} has tag {tag}, which the tags {{ }} block doesn't declare.", p, ln)
    seen = set()
    for tag, ln in g.tagged_refs:
        if tag not in g.tags and tag not in seen:
            seen.add(tag)
            c.add("buildings.tag_undeclared", "error",
                  f"no_building_tagged {tag}: the tags {{ }} block doesn't declare {tag}.", p, ln)
    for b, v, ln in g.classifications:
        if v in moddata.EDB_CLASSIFICATIONS_DEPRECATED:
            c.add("buildings.classification_deprecated", "warning",
                  f"building {b}: classification {v} is recognised but deprecated; Feral's guide says it no "
                  f"longer works. Use one of {', '.join(moddata.EDB_CLASSIFICATIONS)}.", p, ln)
        elif v not in moddata.EDB_CLASSIFICATIONS:
            c.add("buildings.classification_unknown", "error",
                  f"building {b}: classification {v} isn't one of {', '.join(moddata.EDB_CLASSIFICATIONS)}.", p, ln)
    keys = None
    for name in ("expanded_bi.txt", "expanded.txt"):
        tp = c.mod.text_file(name)
        if tp:
            keys = (keys or set()) | {k.lower() for k in moddata.parse_string_keys(read_text(tp))}
    if keys is not None:
        for a, (ln, key) in g.aliases.items():
            if key and key.lower() not in keys:
                c.add("buildings.alias_string_missing", "warning",
                      f"alias {a}: display_string {key} isn't in text/expanded_bi.txt; the panel shows the key.", p, ln)


@rule("files")
def _pip_backgrounds(c: Context) -> None:
    """descr_pip_backgrounds_ex.txt (the EX engines' pip plates; newer engine source than the Pontus builds)."""
    t = c.text("descr_pip_backgrounds_ex.txt")
    if t is None:
        return
    from ..formats import pipbg
    p = c.file("descr_pip_backgrounds_ex.txt")
    rep = pipbg.check(t, c.game.id)
    for f in rep["findings"]:
        c.add(f["code"], f["severity"], f["message"], p, f["line"])
    if rep["pips"]:
        images = set()
        for d in c.mod.data_dirs:
            if (d / "ui").is_dir():
                images |= {q.name.lower() for q in (d / "ui").rglob("*") if q.suffix.lower() in (".tga", ".dds")}
        if images:
            for name, ln in rep["pips"].items():
                if name not in images:
                    c.add("pipbg.pip_unknown", "note", f"No pip image named {name} is under data/ui (it may be in "
                          "the game's packs); the line matches nothing.", p, ln)


@rule("files")
def _battle_map_saves(c: Context) -> None:
    """map.wfc battle maps saved by x64 builds before the road-count fix load flat (twex.formats.wfc)."""
    folder = c.mod.data / "world" / "maps" / "battle"
    if not folder.is_dir():
        return
    from ..formats import wfc
    for q in sorted(folder.rglob("*")):
        if q.name.lower() != "map.wfc" or not q.is_file():
            continue
        for f in wfc.check(q.read_bytes()):
            c.add(f["code"], f["severity"], f"{q.parent.name}: {f['message']}", q)


# Rome Remastered's switch files (Feral's data_controlled_features.md and descr_campaigns.md)
RR_FEATURES = ["opaque_black_fow", "region_name_in_tags", "public_order_bonuses",
               "type_specific_movement_point_modifiers", "night_control", "disable_friendly_fire",
               "disable_torch_allocation"]
RR_VARIABLES = {"order_income_bonus_start": "public_order_bonuses", "order_income_bonus_multiplier": "public_order_bonuses",
                "order_construction_bonus_threshold": "public_order_bonuses",
                "order_recruitment_bonus_threshold": "public_order_bonuses",
                "torches_min_sun_angle": "night_control", "torches_max_sun_angle": "night_control"}
RR_CAMPAIGN_FEATURES = ["loyalty", "religion", "rebel merchants"]


def _rr_json(c: Context, rel: str):
    """(path, value) of one of RR's JSON-like files, or None; an unreadable file is reported."""
    from ..formats import feraljson
    t = c.text(rel)
    if t is None:
        return None
    p = c.file(rel)
    try:
        return p, feraljson.loads(t)
    except feraljson.FeralJsonError as exc:
        c.add("rr.unreadable", "error", f"{rel} can't be read as Rome Remastered reads it: {exc}", p,
              getattr(exc, "line", None))
        return None


@rule("files")
def _rr_switch_files(c: Context) -> None:
    """data_controlled_features.json, data_controlled_variables.json and descr_campaigns.txt."""
    if not (c.rr or c.game.id == "rex"):
        return
    for rel in ("data_controlled_features.json", "data_controlled_variables.json", "descr_campaigns.txt",
                *RR_FERAL_FILES, "toggles/toggle button states.txt"):
        if c.text(rel) is not None and not c.rr:
            c.add("rr.file_not_read", "note", f"{rel} is a Rome Remastered file; the Pontus REX build doesn't "
                  "read it, so it changes nothing on REX.", c.file(rel))
    got = _rr_json(c, "data_controlled_features.json")
    on = set()
    if got:
        p, feats = got
        if not isinstance(feats, dict):
            c.add("rr.features_shape", "error", "data_controlled_features.json should be one { } of "
                  '"feature": true|false.', p)
        else:
            for k, v in feats.items():
                ln = getattr(feats, "lines", {}).get(k)
                if k not in RR_FEATURES:
                    near = difflib.get_close_matches(k, RR_FEATURES, n=1)
                    c.add("rr.feature_unknown", "warning", f"{k} isn't a feature Feral's guide lists; the game "
                          "ignores it." + (f" Did you mean {near[0]}?" if near else ""), p, ln)
                elif not isinstance(v, bool):
                    c.add("rr.feature_value", "error", f"{k} should be true or false, not {v!r}.", p, ln)
                elif v:
                    on.add(k)
    got = _rr_json(c, "data_controlled_variables.json")
    if got:
        p, vars_ = got
        if isinstance(vars_, dict):
            for k, v in vars_.items():
                ln = getattr(vars_, "lines", {}).get(k)
                if k not in RR_VARIABLES:
                    near = difflib.get_close_matches(k, list(RR_VARIABLES), n=1)
                    c.add("rr.variable_unknown", "warning", f"{k} isn't a variable Feral's guide lists; the game "
                          "ignores it." + (f" Did you mean {near[0]}?" if near else ""), p, ln)
                elif isinstance(v, bool) or not isinstance(v, (int, float)):
                    c.add("rr.variable_value", "error", f"{k} should be a number, not {v!r}.", p, ln)
                elif RR_VARIABLES[k] not in on and c.text("data_controlled_features.json") is not None:
                    c.add("rr.variable_unused", "note", f"{k} is read only when {RR_VARIABLES[k]} is true in "
                          "data_controlled_features.json, and it isn't.", p, ln)
            a, b = vars_.get("torches_min_sun_angle"), vars_.get("torches_max_sun_angle")
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a > b:
                c.add("rr.variable_value", "warning", f"torches_min_sun_angle ({a}) is above torches_max_sun_angle "
                      f"({b}).", p, getattr(vars_, "lines", {}).get("torches_min_sun_angle"))
    got = _rr_json(c, "descr_campaigns.txt")
    if got:
        p, camp = got
        lst = camp.get("campaign list") if isinstance(camp, dict) else None
        if not isinstance(lst, list) or not lst:
            c.add("rr.campaigns_shape", "error", 'descr_campaigns.txt has no "campaign list": [ { ... } ].', p)
            return
        folders = []
        for e in lst:
            ln = getattr(e, "line", None)
            if not isinstance(e, dict):
                c.add("rr.campaigns_shape", "error", "Each entry of the campaign list should be a { }.", p, ln)
                continue
            for key in ("menu", "title", "folder"):
                if not isinstance(e.get(key), str) or not e.get(key):
                    c.add("rr.campaign_field", "error", f"A campaign entry has no \"{key}\".", p, ln)
            folder = e.get("folder")
            if isinstance(folder, str) and folder:
                folders.append(folder.lower())
                if not any((d / "world/maps/campaign" / folder).is_dir() for d in c.mod.data_dirs):
                    c.add("rr.campaign_folder_missing", "warning" if len(c.mod.data_dirs) > 1 else "note",
                          f"Campaign folder {folder} isn't in data/world/maps/campaign (it may be in the game's "
                          "packs).", p, ln)
            feats = e.get("features")
            if isinstance(feats, dict):
                for k, v in feats.items():
                    fl = getattr(feats, "lines", {}).get(k)
                    if k not in RR_CAMPAIGN_FEATURES:
                        c.add("rr.campaign_feature_unknown", "warning", f"Campaign feature \"{k}\" isn't one of "
                              + ", ".join(RR_CAMPAIGN_FEATURES) + "; the game ignores it.", p, fl)
                    elif not isinstance(v, bool):
                        c.add("rr.feature_value", "error", f"Campaign feature \"{k}\" should be true or false.", p, fl)
        for f, n in Counter(folders).items():
            if n > 1:
                c.add("rr.campaign_twice", "warning", f"Campaign folder {f} is listed {n} times.", p)


RR_FERAL_FILES = ("feral_descr_movement_multipliers.txt", "feral_descr_grass_textures.txt",
                  "feral_descr_grass_usage.txt", "feral_descr_tonemap_lut.txt",
                  "feral_descr_reputations_and_relations.txt", "feral_descr_ai_personality.txt")


@rule("files")
def _rr_feral_files(c: Context) -> None:
    """Rome Remastered's toggles/ and feral_descr_* files, as Feral's guides describe them (twex.formats.rrfiles)."""
    if not (c.rr or c.game.id == "rex"):
        return
    from ..formats import rrfiles

    def put(findings, rel):
        p = c.file(rel)
        for f in findings:
            c.add(f["code"], f["severity"], f"{rel}: {f['message']}", p, f["line"])
    rel = "toggles/toggle button states.txt"
    t = c.text(rel)
    if t is not None:
        put(rrfiles.check_toggle_states(t), rel)
    for side in ("classic", "remastered"):
        for d in c.mod.data_dirs[:1]:
            folder = d / "toggles" / side
            if folder.is_dir():
                for q in sorted(folder.glob("*.txt")):
                    toggle = q.stem.lower()
                    r = f"toggles/{side}/{q.name}"
                    if toggle not in rrfiles.TOGGLES:
                        c.add("rr.toggle_unknown", "warning", f"{r}: {q.stem} isn't one of RR's toggles.", q)
                        continue
                    put(rrfiles.check_toggle_file(read_text(q), toggle), r)
                    other = d / "toggles" / ("remastered" if side == "classic" else "classic") / q.name
                    if side == "classic" and not other.is_file():
                        c.add("rr.toggle_pair", "note", f"{r} has no remastered/{q.name} beside it; the game's "
                              "own is used for the remastered side.", q)
    t = c.text("feral_descr_movement_multipliers.txt")
    if t is not None:
        put(rrfiles.check_movement(t), "feral_descr_movement_multipliers.txt")
    textures = None
    t = c.text("feral_descr_grass_textures.txt")
    if t is not None:
        textures, found = rrfiles.read_grass_textures(t)
        put(found, "feral_descr_grass_textures.txt")
    t = c.text("feral_descr_grass_usage.txt")
    if t is not None:
        put(rrfiles.check_grass_usage(t, textures), "feral_descr_grass_usage.txt")
    for rel, fn in (("feral_descr_tonemap_lut.txt", rrfiles.check_tonemap),
                    ("feral_descr_reputations_and_relations.txt", rrfiles.check_reputations)):
        t = c.text(rel)
        if t is not None:
            put(fn(t), rel)
    t = c.text("feral_descr_ai_personality.txt")
    if t is not None:
        put(rrfiles.read_ai_personality(t)[2], "feral_descr_ai_personality.txt")
    got = _rr_json(c, "descr_sm_resources.txt") if c.rr and c.text("descr_sm_resources.txt") is not None \
        and _looks_json(c.text("descr_sm_resources.txt")) else None
    if got:
        put(rrfiles.read_resources_json(got[1])[2], "descr_sm_resources.txt")


def _looks_json(text: Optional[str]) -> bool:
    from ..formats import feraljson
    return bool(text) and feraljson.looks_like(text)


def _resource_names(c: Context) -> Optional[set]:
    """The resources descr_sm_resources.txt defines: type lines, or the names in RR's JSON form."""
    t = c.text("descr_sm_resources.txt")
    if t is not None and _looks_json(t):
        from ..formats import feraljson, rrfiles
        try:
            return set(rrfiles.read_resources_json(feraljson.loads(t))[0])
        except feraljson.FeralJsonError:
            return None
    return _names_after(t, "type")


# ---------------------------------------------------------------------------
# scripts

@rule("script")
def _script(c: Context) -> None:
    st = c.strat
    if st is not None and st.script:
        name = st.script.replace("\\", "/").split("/")[-1]
        if not c.mod.campaign_file(c.campaign, name):
            # without the base game's files (and inside its archives) this can't be told for sure
            c.add("script.missing", "warning" if len(c.mod.data_dirs) > 1 else "note",
                  f"The campaign names the script {st.script}, which isn't in the campaign folder "
                  f"(it may be in the game's archives).", c.strat_path)
    p = c.mod.campaign_file(c.campaign, "campaign_script.txt") if c.campaign else None
    if p is not None:
        from ..script import vocab
        events = vocab.events(c.game.id)
        if events:
            low = {e.lower(): e for e in events}
            for name, line in moddata.parse_script_events(read_text(p)):
                if name not in events:
                    hint = f" (the engine writes it {low[name.lower()]})" if name.lower() in low else ""
                    c.add("script.event_unknown", "warning",
                          f"monitor_event {name}: {c.game.title}'s event list has no such event{hint}.", p, line)
        conditions = vocab.conditions(c.game.id)
        if conditions:
            low = {e.lower(): e for e in conditions}
            unknown: Dict[str, list] = {}
            for name, line in moddata.parse_script_conditions(read_text(p)):
                if name not in conditions and not name.isdigit():
                    unknown.setdefault(name, []).append(line)
            for name, lines in unknown.items():
                hint = f" (the engine writes it {low[name.lower()]})" if name.lower() in low else ""
                c.add("script.condition_unknown", "warning",
                      f"{name}: {c.game.title}'s condition list has no such condition{hint}; used on "
                      f"{len(lines)} line(s).", p, lines[0])
        if c.game.id == "rex" and not c.rr:
            # Rome Remastered syntax REX's reader doesn't have yet (RR's own data reads it as RR does)
            from ..script import rexlimits
            build = c._once("rex_build", lambda: rexlimits.installed_build(c.mod))
            for f in rexlimits.scan(read_text(p), build):
                c.add("script.rex_" + f["code"], f["severity"], f["message"], p, f["line"])

        events_stub = {n for n, e in events.items() if e.get("stub")} if events else set()
        for name, line in moddata.parse_script_events(read_text(p)):
            if name in events_stub:
                c.add("script.event_never_fires", "note",
                      f"monitor_event {name}: {c.game.title} accepts it (for Rome Remastered scripts) but never "
                      f"fires it, so this monitor never runs.", p, line)
        commands = vocab.commands(c.game.id)
        if commands:
            low = {e.lower() for e in commands}
            unknown = {}
            for name, line in moddata.parse_script_commands(read_text(p)):
                if name.lower() not in low:
                    unknown.setdefault(name, []).append(line)
            other = "rex" if c.game.id == "m2ex" else "m2ex"
            other_low = {e.lower() for e in vocab.commands(other)}
            for name, lines in unknown.items():
                hint = (f" ({'REX' if other == 'rex' else 'M2EX'} has it)" if name.lower() in other_low else "")
                c.add("script.command_unknown", "warning",
                      f"{name}: {c.game.title} has no such campaign-script command{hint}; a script with an "
                      f"unknown command stops loading. Used on {len(lines)} line(s).", p, lines[0])
    root = c.mod.root
    manifest = next((q for q in (root / "script").glob("manifest.nut")), None) if (root / "script").is_dir() else None
    if manifest is not None:
        text = read_text(manifest)
        for key in ("name", "entry", "apiVersion"):
            if not re.search(r"\b" + key + r"\s*=", text):
                c.add("script.manifest_field", "error", f"script/manifest.nut has no {key}.", manifest)
        m = re.search(r'\bentry\s*=\s*"([^"]+)"', text)
        if m and not (root / "script" / (m.group(1) + ".nut")).is_file():
            c.add("script.entry_missing", "fatal", f"script/manifest.nut names the entry {m.group(1)}, but "
                  f"script/{m.group(1)}.nut isn't in the mod. An entry is read from its own mod only.", manifest)


# ---------------------------------------------------------------------------
# files

@rule("files")
def _files(c: Context) -> None:
    by_low: Dict[str, List[str]] = {}
    for q in c.mod.data.rglob("*"):
        rel = q.relative_to(c.mod.root).as_posix()
        by_low.setdefault(rel.lower(), []).append(rel)
    for low, names in sorted(by_low.items()):
        if len(names) > 1:
            c.add("files.case_clash", "warning",
                  "Two entries differ only in the case of their letters: " + ", ".join(sorted(names))
                  + ". Windows keeps one of them.", c.mod.root / names[0])


@rule("files")
def _strings_encoding(c: Context) -> None:
    folder = c.mod.data / "text"
    if not folder.is_dir():
        return
    for q in sorted(folder.rglob("*.txt")):
        with q.open("rb") as f:
            head = f.read(4096)
        if head[:2] not in (b"\xff\xfe", b"\xfe\xff") and b"{" in head:
            c.add("text.not_utf16", "warning",
                  "This strings file isn't UTF-16. The original games read strings files as UTF-16 and show "
                  "nothing, or the wrong letters, for one that isn't. (Not confirmed either way for the EX engines.)",
                  q, fix="text.to_utf16")


# ---------------------------------------------------------------------------
# references from the campaign's other files

def _names_after(text: Optional[str], keyword: str) -> Optional[set]:
    """The first word after keyword at the start of a line, lower case: Trait X, Ancillary X, type X, rebel_type X."""
    if text is None:
        return None
    return {m.group(1).lower() for _n, s in clean_lines(text)
            for m in [re.match(rf"{keyword}\s+(\S+)", s)] if m}


def _campaign_text(c: Context, name: str):
    p = c.mod.campaign_file(c.campaign, name) if c.campaign else None
    return (p, read_text(p)) if p else (None, None)


@rule("refs")
def _strat_traits(c: Context) -> None:
    p, text = _campaign_text(c, "descr_strat.txt")
    if text is None:
        return
    traits = _names_after(c.text("export_descr_character_traits.txt"), "Trait")
    ancs = _names_after(c.text("export_descr_ancillaries.txt"), "Ancillary")
    resources = _resource_names(c)
    for n, line in clean_lines(text):
        head, _, rest = line.partition(" ")
        if "\t" in head:
            head, _, rest = line.partition("\t")
        if head == "traits" and traits:
            for item in rest.split(","):
                w = item.split()
                if w and w[0].lower() not in traits:
                    c.add("strat.trait_unknown", "fatal", f"Trait {w[0]} isn't in export_descr_character_traits.txt.", p, n)
        elif head == "ancillaries" and ancs:
            for item in rest.split(","):
                w = item.strip()
                if w and w.lower() not in ancs:
                    c.add("strat.ancillary_unknown", "fatal", f"Ancillary {w} isn't in export_descr_ancillaries.txt.", p, n)
        elif head == "resource" and resources:
            w = rest.split(",")[0].strip()
            if w and w.lower() not in resources:
                c.add("strat.resource_unknown", "fatal", f"Resource {w} isn't in descr_sm_resources.txt.", p, n)


@rule("refs")
def _mercenaries(c: Context) -> None:
    p, text = _campaign_text(c, "descr_mercenaries.txt")
    if text is None:
        return
    units = ({**{u.lower(): u for u in c.eop_units}, **{u.type.lower(): u.type for u in c.units}}
             if c.units is not None else None)
    regions = {r.name.lower() for r in c.regions} if c.regions is not None else None
    for n, line in clean_lines(text):
        w = line.split()
        if w[0] == "unit" and units is not None:
            m = re.match(r"unit\s+(.+?)(?:\t|\s{2,}|\s+exp\b)", line)
            name = m.group(1).strip().rstrip(",").strip() if m else ""      # "unit merc cog,  exp 0": a separator
            if name and name.lower() not in units:
                c.add("mercs.unit_unknown", "fatal", f"Mercenary unit '{name}' isn't in export_descr_unit.txt.", p, n)
            elif name and units[name.lower()] != name:
                _unit_case(c, "mercs.unit_case", "The mercenary pool offers", name, units[name.lower()], p, n)
        elif w[0] == "regions" and regions is not None:
            for name in (x.strip(",") for x in w[1:]):          # Rome's own file has "Pripet, Hyperboria"
                if name and name.lower() not in regions:
                    c.add("mercs.region_unknown", "fatal", f"Mercenary pool region {name} isn't in descr_regions.txt.", p, n)


@rule("refs", games=("m2ex",))      # Rome's file is laid out by position, not by keyword
def _win_conditions(c: Context) -> None:
    p, text = _campaign_text(c, "descr_win_conditions.txt")
    if text is None:
        return
    factions = c.faction_names
    regions = {r.name.lower() for r in c.regions} if c.regions is not None else None
    for n, line in clean_lines(text):
        w = line.split()
        if w[0] == "short_campaign":
            w = w[1:]
        if not w:
            continue
        if w[0] == "hold_regions" and regions is not None:
            for name in w[1:]:
                if name.lower() not in regions:
                    c.add("win.region_unknown", "error", f"Win condition region {name} isn't in descr_regions.txt.", p, n)
        elif w[0] == "outlive" and factions is not None:
            for name in w[1:]:
                if name.lower() not in factions:
                    c.add("win.faction_unknown", "error", f"Win condition names {name}, which is no faction.", p, n)
        elif len(w) == 1 and factions is not None and w[0] not in ("take_regions",) and w[0].lower() not in factions:
            c.add("win.faction_unknown", "error", f"Win conditions are given for {w[0]}, which is no faction.", p, n)


@rule("refs")
def _region_refs(c: Context) -> None:
    regions = c.regions
    if regions is None:
        return
    p = c.mod.campaign_file(c.campaign, "descr_regions.txt")
    factions = c.faction_names
    rebel_text = c.text("descr_rebel_factions.txt")
    rebels = _names_after(rebel_text, "rebel_type")
    religions = None
    rel_text = c.text("descr_religions.txt") if c.game.regions_have_religions else None
    if rel_text is not None:
        religions = {s.lower() for _n, s in clean_lines(rel_text) if re.fullmatch(r"\w+", s) and s != "religions"}
    seen: Dict[str, int] = {}
    for r in regions:
        if r.wasteland and not r.creator:       # the short record: no settlement, owner or rebels to look up
            continue
        low = r.settlement.lower()
        if low in seen:
            c.add("regions.settlement_twice", "warning", f"Settlement name {r.settlement} is used by two regions "
                  f"(also at line {seen[low]}).", p, r.line)
        seen.setdefault(low, r.line)
        if factions is not None and r.creator.lower() not in factions:
            c.add("regions.creator_unknown", "fatal", f"{r.name} names the faction {r.creator}, which "
                  f"descr_sm_factions.txt doesn't define.", p, r.line)
        if rebels and r.rebels.lower() not in rebels:
            c.add("regions.rebels_unknown", "fatal", f"{r.name} names the rebels {r.rebels}, which "
                  f"descr_rebel_factions.txt doesn't define.", p, r.line)
        if religions and r.religions:
            inner = r.religions[r.religions.find("{") + 1:r.religions.rfind("}")].split()
            for name in inner[0::2]:
                if name.lower() not in religions:
                    c.add("regions.religion_unknown", "fatal", f"{r.name} names the religion {name}, which "
                          f"descr_religions.txt doesn't define.", p, r.line)
    if rebel_text is not None and c.units is not None:
        units = {**{u.lower(): u for u in c.eop_units}, **{u.type.lower(): u.type for u in c.units}}
        rp = c.file("descr_rebel_factions.txt")
        for n, line in clean_lines(rebel_text):
            m = re.match(r"unit\s+(.+)$", line)
            if not m:
                continue
            name = m.group(1).strip()
            if name.lower() not in units:
                c.add("rebels.unit_unknown", "fatal", f"Rebel unit '{name}' isn't in "
                      f"export_descr_unit.txt.", rp, n)
            elif units[name.lower()] != name:
                _unit_case(c, "rebels.unit_case", "The rebels field", name, units[name.lower()], rp, n)


# ---------------------------------------------------------------------------
# Rome's own files (rex_data_lint's remaining rules, by Warrior_Queen)

ORDER_CATEGORIES = {
    "garrison", "law", "fun", "buildings_fun", "influence", "governor_influence", "governor", "tax_bonus", "triumph",
    "wonder", "boom", "entertained", "entertainment", "health", "squalour", "squalor", "distance_to_capital",
    "culture_penalty", "no_governance", "tax_penalty", "turmoil", "underpopulation", "besieged", "blockaded",
    "recession", "governor_religion_unrest", "leader_religion_unrest", "faction_leader_religion_unrest",
    "public_order", "total", "order", "public_order_percent"}


def _has_asset(c: Context, rel: str) -> bool:
    rel = rel.replace("\\", "/").lstrip("/")
    if rel.lower().startswith("data/"):
        rel = rel[5:]
    return c.mod.find(rel) is not None or c.mod.find(rel + ".dds") is not None


@rule("factions", games=("rex",))
def _rex_faction_fields(c: Context) -> None:
    facs = c.factions
    if not facs:
        return
    p = c.file("descr_sm_factions.txt")
    assets = [(f, k, f.fields[k]) for f in facs for k in ("symbol", "rebel_symbol", "loading_logo") if f.fields.get(k)]
    # the art is only looked for when some of it is there to find: a mod checked without the
    # game's loose files would otherwise have every faction reported
    look = any(_has_asset(c, v) for _f, _k, v in assets[:12])
    by_index: Dict[str, list] = {}
    for f in facs:
        for k in ("culture", "symbol", "rebel_symbol", "loading_logo", "standard_index"):
            if k not in f.fields:
                c.add("factions.field_missing", "error", f"{f.name} has no {k} line.", p, f.line)
        if f.fields.get("standard_index"):
            by_index.setdefault(f.fields["standard_index"], []).append(f.name)
    if look:
        for f, k, v in assets:
            if not _has_asset(c, v):
                c.add("factions.asset_missing", "warning", f"{f.name}: the {k} file {v} wasn't found.", p, f.line)
    for idx, names in by_index.items():
        if len(names) > 1:
            c.add("factions.standard_index_twice", "warning",
                  f"standard_index {idx} is used by {len(names)} factions: {', '.join(names)}.", p)


@rule("factions", games=("rex",))
def _rex_faction_entries(c: Context) -> None:
    facs = c.factions
    if not facs:
        return
    for rel, pattern, what in (("descr_character.txt", r"faction\s+(\w+)", "character models"),
                               ("descr_banners.txt", r"faction\s+(\w+)", "banners"),
                               ("descr_lbc_db.txt", r"faction\s+(\w+)", "loading-bar colours"),
                               ("descr_names.txt", r"faction:\s*(\w+)", "names")):
        text = c.text(rel)
        if text is None:
            continue
        found = {m.group(1).lower() for _n, s in clean_lines(text) for m in [re.match(pattern, s, re.I)] if m}
        if not found:
            continue
        missing = [f.name for f in facs if f.name not in found]
        if missing:
            c.add("factions.no_entry", "warning", f"{rel} ({what}) has no entry for: {', '.join(missing)}.", c.file(rel))


@rule("factions", games=("rex",))
def _rex_senate(c: Context) -> None:
    text, names = c.text("descr_senate_ex.txt"), c.faction_names
    if text is None or names is None:
        return
    p, senate = c.file("descr_senate_ex.txt"), None
    for n, s in clean_lines(text):
        m = re.match(r"senate\s+(\w+)", s, re.I)
        if m:
            senate = m.group(1)
            continue
        m = re.match(r"superfactions?\s+(.+)", s, re.I)
        if m and senate:
            for f in re.split(r"[\s,]+", m.group(1).strip()):
                if f and f.lower() not in names:
                    c.add("senate.superfaction_unknown", "fatal",
                          f"senate {senate} names the superfaction {f}, which descr_sm_factions.txt doesn't define.", p, n)


@rule("strat", games=("rex",))
def _rex_clones(c: Context) -> None:
    st, p = c.strat, c.strat_path
    if st is None:
        return
    text = read_text(p)
    relatives = [s for _n, s in clean_lines(text) if s.lower().startswith("relative")]
    for f in st.factions:
        if "clone" not in f.name.lower():
            continue
        if not f.settlements:
            c.add("strat.clone_no_settlement", "fatal", f"clone faction {f.name} has no starting settlement.", p, f.line)
        leaders = [ch for ch in f.characters if ch.role == "leader"]
        if not f.characters:
            c.add("strat.clone_no_leader", "fatal", f"clone faction {f.name} has no starting character.", p, f.line)
        for ch in leaders[:1]:
            first = ch.name.split()[0]
            if not any(first in r for r in relatives):
                c.add("strat.clone_no_family", "error", f"clone faction {f.name}: its leader {ch.name} is in no "
                      f"relative line, so the faction has no family tree.", p, ch.line)


@rule("buildings", games=("rex",))
def _rex_order_levels(c: Context) -> None:
    text = c.text("export_descr_buildings.txt")
    if text is None:
        return
    p = c.file("export_descr_buildings.txt")
    for n, s in clean_lines(text):
        m = re.match(r"settlement_order_level\s+(\S+)\s+\S+\s+-?\d+", s, re.I)
        if m and m.group(1).lower() not in ORDER_CATEGORIES:
            c.add("buildings.order_category_unknown", "error",
                  f"settlement_order_level names the category {m.group(1)}, which isn't one the engine has.", p, n)


@rule("units", games=("rex",))
def _rex_model_files(c: Context) -> None:
    for rel, sev, code, what in (("descr_model_battle.txt", "fatal", "units.model_twice", "battle model"),
                                 ("descr_model_strat.txt", "warning", "units.strat_model_twice", "campaign-map model")):
        text = c.text(rel)
        if text is None:
            continue
        seen: Dict[str, int] = {}
        for n, s in clean_lines(text):
            m = re.match(r"type\s+(.+)$", s, re.I)
            if m:
                name = m.group(1).strip().lower()
                if name in seen:
                    c.add(code, sev, f"{what} type '{name}' is defined again (first at line {seen[name]}).", c.file(rel), n)
                seen.setdefault(name, n)


# ---------------------------------------------------------------------------
# the map

def _xy(at) -> str:
    return f"x {at[0]}, y {at[1]} from the top left"


@rule("map")
def _map_regions(c: Context) -> None:
    regions, p = c.regions, c.map_path
    if regions is None:
        return
    rp = c.mod.campaign_file(c.campaign, "descr_regions.txt")
    by_colour: Dict[tuple, list] = {}
    for r in regions:
        by_colour.setdefault(tuple(r.rgb), []).append(r)
    for rgb, rs in by_colour.items():
        if len(rs) > 1 and all(r.wasteland for r in rs):
            c.add("map.wasteland_colour_twice", "warning", f"{', '.join(r.name for r in rs)} are wastelands "
                  f"with the same colour {rgb[0]} {rgb[1]} {rgb[2]}. A wasteland has no settlement or owner, "
                  "but the map still can't tell them apart: give each its own colour unless one region is meant.",
                  rp, rs[1].line)
        elif len(rs) > 1:
            c.add("map.colour_twice", "fatal", f"{', '.join(r.name for r in rs)} have the same colour "
                  f"{rgb[0]} {rgb[1]} {rgb[2]}: the game can't tell them apart.", rp, rs[1].line)
    if p is None:
        return
    if is_lfs_pointer(p):
        c.add("map.not_fetched", "note", "map_regions.tga is a Git LFS pointer, not the picture: run git lfs pull "
              "to fetch it. The map was not checked.", p)
        return
    scan = c.map_scan
    if scan is None:
        c.add("map.unreadable", "error", "map_regions.tga could not be read as a 24 or 32 bit TGA.", p)
        return
    special = (mapscan.CITY, mapscan.PORT)
    absent = [r for r in regions if tuple(r.rgb) not in scan.tiles]
    for r in absent[:60]:
        c.add("map.region_not_on_map", "error", f"{r.name} (colour {r.rgb[0]} {r.rgb[1]} {r.rgb[2]}) has no tile "
              f"on map_regions.tga.", rp, r.line)
    if len(absent) > 60:
        c.add("map.region_not_on_map", "error", f"... and {len(absent) - 60} more regions with no tile on the map.", rp)
    strays = sorted(((n, rgb) for rgb, n in scan.tiles.items()
                     if rgb not in by_colour and rgb not in special and not mapscan.is_sea(rgb)),
                    reverse=True)
    for n, rgb in strays[:40]:
        c.add("map.colour_unknown", "fatal", f"{n} tile(s) of colour {rgb[0]} {rgb[1]} {rgb[2]} belong to no region "
              f"in descr_regions.txt; the first is at {_xy(scan.first[rgb])}.", p)
    if len(strays) > 40:
        c.add("map.colour_unknown", "fatal", f"... and {len(strays) - 40} more colours that belong to no region.", p)
    on_map = [r for r in regions if tuple(r.rgb) in scan.tiles]
    for label, code, found in (("settlement", "map.settlement", scan.cities), ("port", "map.port", scan.ports)):
        for r in on_map:
            at = found.get(tuple(r.rgb), [])
            if len(at) > 1:
                c.add(code + "_twice", "fatal", f"{r.name} has {len(at)} {label} tiles: at "
                      + "; ".join(_xy(a) for a in at[:4]) + ".", p)
            elif not at and label == "settlement" and not r.wasteland:     # a wasteland is cityless on purpose
                c.add("map.settlement_missing", "fatal", f"{r.name} has no settlement tile (a black tile) "
                      f"on map_regions.tga.", p)
        for at in found.get(None, [])[:20]:
            c.add(code + "_at_sea", "error", f"A {label} tile at {_xy(at)} touches no region.", p)


# ---------------------------------------------------------------------------
# Rovdyr's notes: rules from the development notes of A World in Total War
# (Rovdyr740), written here in this project's words. See the module's doc.

SETTLEMENT_LEVELS = ("village", "town", "large_town", "city", "large_city", "huge_city")


def _asset(c: Context, rel: str):
    rel = rel.replace("\\", "/").lstrip("/")
    return c.mod.find(rel[5:] if rel.lower().startswith("data/") else rel)


@rule("units", games=("m2ex",))
def _unit_mounts_missiles(c: Context) -> None:
    """A unit's mount must be a type in descr_mount.txt, and each projectile its weapons
    fire (third field of stat_pri, stat_sec, stat_ter) a projectile in descr_projectile.txt."""
    units = c.units
    if units is None:
        return
    p = c.file("export_descr_unit.txt")
    mt, pt = c.text("descr_mount.txt"), c.text("descr_projectile.txt")
    mounts = moddata.parse_type_names(mt) if mt is not None else None
    missiles = moddata.parse_type_names(pt, "projectile") if pt is not None else None
    for u in units:
        if mounts is not None and u.mount:
            name = " ".join(u.mount.split()).lower()
            if name not in mounts:
                c.add("units.mount_unknown", "fatal",
                      f"'{u.type}' rides '{u.mount}', which descr_mount.txt doesn't have.", p, u.mount_line)
        if missiles is not None:
            for name, line in u.missiles:
                if name.lower() not in missiles:
                    c.add("units.projectile_unknown", "fatal",
                          f"'{u.type}' fires '{name}', which descr_projectile.txt doesn't have.", p, line)


@rule("units", games=("m2ex",))
def _unit_cards(c: Context) -> None:
    """Every faction that owns a unit has a card (ui/units/<faction>/#<dictionary>.tga)
    and an info picture (ui/unit_info/<faction>/<dictionary>_info.tga) for it. Looked
    for only where the mod has unit cards of its own: the game keeps its own in archives."""
    units, names = c.units, c.faction_names
    if units is None or not names or not (c.mod.data / "ui" / "units").is_dir():
        return
    p = c.file("export_descr_unit.txt")
    shown = 0
    for u in units:
        if not u.dictionary:
            continue
        owners = [o for o in u.owners if o in names]
        cards = [o for o in owners if not (_asset(c, f"ui/units/{o}/#{u.dictionary}.tga")
                                           or _asset(c, f"ui/units/{o}/#{u.dictionary}.tga.dds"))]
        infos = [o for o in owners if not (_asset(c, f"ui/unit_info/{o}/{u.dictionary}_info.tga")
                                           or _asset(c, f"ui/unit_info/{o}/{u.dictionary}_info.tga.dds"))]
        for code, missing, what in (("units.card_missing", cards, f"#{u.dictionary}.tga in ui/units"),
                                    ("units.info_missing", infos, f"{u.dictionary}_info.tga in ui/unit_info")):
            if missing and shown < 200:
                shown += 1
                c.add(code, "warning", f"'{u.type}' has no {what} for: {', '.join(missing[:10])}"
                      + (" ..." if len(missing) > 10 else "") + ". The game expects one in each owning "
                      "faction's folder.", p, u.owners_line or u.line)


@rule("models", games=("m2ex",))
def _modeldb(c: Context) -> None:
    db = c.file("unit_models/battle_models.modeldb")
    if db is None:
        return
    if is_lfs_pointer(db):
        c.add("modeldb.not_fetched", "note", "battle_models.modeldb is a Git LFS pointer, not the file: run "
              "git lfs pull to fetch it. It was not checked.", db)
        return
    sc = modeldb_fmt.scan(db.read_bytes().decode("latin-1"))
    if not sc.header_ok:
        c.add("modeldb.header", "fatal", "battle_models.modeldb doesn't start with \"22 serialization::archive\": "
              "the game can't read it.", db, 1)
        return
    for b in sc.bad[:60]:
        given = "no length" if b.given is None else f"the length {b.given}"
        c.add("modeldb.length_wrong", "fatal", f"'{b.text}' has {given} in front of it but is {b.actual} letters "
              "long. Every string in the file is written as its length and then the string; one wrong length "
              "and the game reads the rest wrongly and stops on loading.", db, b.line)
    for b in sc.trailing[:20]:
        c.add("modeldb.trailing_space", "warning", f"'{b.text}' is written with {b.given - b.actual} space(s) at its "
              "end, counted in its length. The file still reads, but the spaces are part of the name, so it "
              "doesn't match the same name without them.", db, b.line)
    if len(sc.trailing) > 20:
        c.add("modeldb.trailing_space", "warning", f"... and {len(sc.trailing) - 20} more names ending in a space.", db)
    if len(sc.bad) > 60:
        c.add("modeldb.length_wrong", "fatal", f"... and {len(sc.bad) - 60} more strings with a wrong length.", db)
    files = [(rel, line) for rel, line in sc.paths if not rel.lower().endswith(".spr")]
    # the game's own models are in its archives: look only when some of them are loose to find
    if files and any(_asset(c, rel) for rel, _l in files[:40]):
        missing: Dict[str, int] = {}
        for rel, line in files:
            if rel.lower() not in missing and not _asset(c, rel):
                missing[rel.lower()] = line
        for rel, line in list(missing.items())[:60]:
            c.add("modeldb.file_missing", "warning", f"battle_models.modeldb names {rel}, which isn't in the mod "
                  "or the base data.", db, line)
        if len(missing) > 60:
            c.add("modeldb.file_missing", "warning", f"... and {len(missing) - 60} more files not found.", db)


@rule("files")
def _strings_keys(c: Context) -> None:
    folder = c.mod.data / "text"
    if not folder.is_dir():
        return
    for q in sorted(folder.rglob("*.txt")):
        keys: Dict[str, int] = {}
        twice = []
        for n, raw in enumerate(read_text(q).splitlines(), 1):
            m = re.match(r"\s*\{([^}]+)\}", raw)
            if m:
                k = m.group(1).lower()
                if k in keys:
                    twice.append((m.group(1), n, keys[k]))
                else:
                    keys[k] = n
        for k, n, first in twice[:30]:
            c.add("text.key_twice", "warning", f"{{{k}}} is in this file twice (first at line {first}); the game "
                  "shows one of them.", q, n)
        if len(twice) > 30:
            c.add("text.key_twice", "warning", f"... and {len(twice) - 30} more keys given twice.", q)


@rule("files", games=("m2ex",))
def _strings_bin(c: Context) -> None:
    folder = c.mod.data / "text"
    if not folder.is_dir():
        return
    for b in sorted(folder.rglob("*.strings.bin")):
        txt = b.with_name(b.name[:-len(".strings.bin")])
        if txt.is_file() and txt.stat().st_mtime > b.stat().st_mtime:
            c.add("text.strings_bin_stale", "warning", f"{b.name} is older than {txt.name}. The game reads the "
                  ".strings.bin while it is there, so the newer text doesn't show: delete the .bin and the game "
                  "makes a new one from the .txt.", b, fix="text.delete_stale_bins")


@rule("refs")
def _region_names(c: Context) -> None:
    regions = c.regions
    if not regions:
        return
    rp = c.mod.campaign_file(c.campaign, "descr_regions.txt")
    seen: Dict[str, int] = {}
    for r in regions:
        low = r.name.lower()
        if low in seen:
            c.add("regions.name_twice", "fatal", f"Region {r.name} is in descr_regions.txt twice (first at line "
                  f"{seen[low]}).", rp, r.line)
        seen.setdefault(low, r.line)
        for what, name in (("region", r.name), ("settlement", r.settlement)):
            if not re.fullmatch(r"[\x21-\x7e]+", name):
                c.add("regions.name_unsafe", "warning", f"The {what} name '{name}' has a space or a letter outside "
                      "plain ASCII. Internal names are safest as plain letters, digits and underscores; the name "
                      "players see goes in the strings file.", rp, r.line)
    tp = c.mod.text_file("imperial_campaign_regions_and_settlement_names.txt")
    if tp is None:
        return
    keys = {k.lower() for k in moddata.parse_string_keys(read_text(tp))}
    missing = [(r, n) for r in regions for n in (r.name, r.settlement) if n.lower() not in keys]
    for r, n in missing[:60]:
        c.add("regions.display_missing", "error", f"{{{n}}} isn't in {c.mod.rel(tp)}, so "
              f"{'the region' if n == r.name else 'the settlement of ' + r.name} has no name to show.", rp, r.line)
    if len(missing) > 60:
        c.add("regions.display_missing", "error", f"... and {len(missing) - 60} more names missing.", rp)


@rule("buildings", games=("m2ex",))
def _building_names(c: Context) -> None:
    if c.buildings is None:
        return
    tp = c.mod.text_file("export_buildings.txt")
    if tp is None:
        return
    keys = [k.lower() for k in moddata.parse_string_keys(read_text(tp))]
    have = set(keys)
    p = c.file("export_descr_buildings.txt")
    for t in c.buildings[0]:
        missing = [lv for lv in t.levels if lv not in have and not any(k.startswith(lv + "_") for k in keys)]
        if missing:
            c.add("buildings.name_missing", "warning", f"building {t.name}: {', '.join(missing)} "
                  f"{'has' if len(missing) == 1 else 'have'} no name in {c.mod.rel(tp)}.", p, t.line)


@rule("strat", games=("m2ex",))
def _settlement_levels(c: Context) -> None:
    st, p = c.strat, c.strat_path
    if st is None:
        return
    for f in st.factions:
        for s in f.settlements:
            if s.level and s.level.lower() not in SETTLEMENT_LEVELS:
                c.add("strat.settlement_level_unknown", "fatal", f"{s.region} starts at level '{s.level}'; the "
                      f"levels are {', '.join(SETTLEMENT_LEVELS)}.", p, s.line)


@rule("factions", games=("m2ex",))
def _faction_names_m2(c: Context) -> None:
    facs, text = c.factions, c.text("descr_names.txt")
    if not facs or text is None:
        return
    found = {m.group(1).lower() for _n, s in clean_lines(text) for m in [re.match(r"faction:\s*(\w+)", s, re.I)] if m}
    if not found:
        return
    st = c.strat
    in_play = {f.name.lower() for f in st.factions} if st is not None else {f.name for f in facs}
    missing = [f.name for f in facs if f.name not in found and f.name in in_play]
    if missing:
        c.add("factions.no_names", "error", f"descr_names.txt has no character names for: {', '.join(missing)}.",
              c.file("descr_names.txt"))


def _newest(paths) -> Optional[tuple]:
    got = [(q.stat().st_mtime, q) for q in paths if q is not None and q.is_file()]
    return max(got) if got else None


@rule("map")
def _map_sizes(c: Context) -> None:
    regions_tga, heights = c.map_path, (c.mod.campaign_file(c.campaign, "map_heights.tga") if c.campaign else None)
    if regions_tga is not None and heights is not None and not is_lfs_pointer(regions_tga) \
            and not is_lfs_pointer(heights):
        try:
            (w, h), (hw, hh) = read_size(regions_tga), read_size(heights)
        except (TgaError, OSError):
            return
        if (hw, hh) != (2 * w + 1, 2 * h + 1):
            c.add("map.heights_size", "fatal", f"map_heights.tga is {hw} x {hh}; with map_regions.tga at {w} x {h} "
                  f"it must be {2 * w + 1} x {2 * h + 1} (twice the regions map, plus one).", heights)
    scan = c.map_scan
    if scan is not None:
        for at in scan.dry_ports[:20]:
            c.add("map.port_dry", "error", f"The port tile at {_xy(at)} has no sea tile next to it: a port has to "
                  "touch the sea.", c.map_path)


@rule("map")
def _map_rwm(c: Context) -> None:
    """map.rwm is the game's compiled copy of the map. After a map change it must be
    deleted so the game builds it again; a stale one doesn't show the change, or crashes."""
    if not c.campaign:
        return
    rwm = c.mod.campaign_file(c.campaign, "map.rwm")
    if rwm is None or not c.mod.is_own(rwm):
        return
    sources = [c.mod.campaign_file(c.campaign, n) for n in ("descr_regions.txt", "map_regions.tga",
                                                            "map_heights.tga", "map_ground_types.tga",
                                                            "map_climates.tga", "map_features.tga")]
    newest = _newest(q for q in sources if q is not None and c.mod.is_own(q))
    if newest and newest[0] > rwm.stat().st_mtime:
        c.add("map.rwm_stale", "warning", f"map.rwm is older than {newest[1].name}. Delete map.rwm so the game "
              "builds it again from the map files; a stale one can crash the campaign on loading. (File dates "
              "can mislead after a copy or an unzip.)", rwm, fix="map.delete_rwm")


# ---------------------------------------------------------------------------
# campaign and battle AI (rules in ai/check.py)

@rule("ai")
def _ai(c: Context) -> None:
    from ..ai import check as ai_check
    ai_check.run(c)


# ---------------------------------------------------------------------------
# what the EX engines added (rules in ex/check.py)

@rule("ex")
def _ex(c: Context) -> None:
    from ..ex import check as ex_check
    ex_check.run(c)


# ---------------------------------------------------------------------------
# battle animations (rules in anim/check.py)

@rule("anim")
def _anim(c: Context) -> None:
    from ..anim import check as anim_check
    anim_check.run(c)


# ---------------------------------------------------------------------------
# 1.1.0: sounds, textures, languages, battles, the .cfg, the engine's files

@rule("sound")
def _sound(c: Context) -> None:
    from ..sound import check as sound_check
    sound_check.run(c)


@rule("texture", games=("m2ex",))
def _texture(c: Context) -> None:
    from ..texture import check as texture_check
    texture_check.run(c)


@rule("lang")
def _lang(c: Context) -> None:
    from ..lang import check as lang_check
    lang_check.run(c)


@rule("battles")
def _battles(c: Context) -> None:
    from ..battles import check as battles_check
    battles_check.run(c)


@rule("battlemap", games=("m2ex",))
def _battlemap(c: Context) -> None:
    from ..battles import worldfiles
    worldfiles.run(c)


@rule("antitraits", games=("m2ex",))
def _antitraits(c: Context) -> None:
    from .. import savetool
    savetool.check(c)


@rule("cfg")
def _cfg(c: Context) -> None:
    from ..settings import check as cfg_check
    cfg_check.run(c)


@rule("files")
def _engine_files(c: Context) -> None:
    from ..files import check as files_check
    files_check.run(c)


from . import enginetools  # noqa: E402,F401  (registers its rules)


@rule("build")
def _installed_build(c: Context) -> None:
    """The mod against the engine build installed next to it (or in the base data's game folder): what that
    build doesn't know yet (ex.facts.against_build)."""
    from ..ex import facts
    folders = [c.mod.base_data.parent if c.mod.base_data and c.mod.base_data.name.lower() == "data"
               else c.mod.base_data, c.mod.root.parent.parent, c.mod.root.parent]
    hit = facts.installed_build([f for f in folders if f], c.game.id)
    if hit is None:
        return
    commit, folder = hit
    b = facts.find_build(commit)
    if b is None or c.game.id not in b.get("lacks", {}):
        return
    for f in facts.against_build(c.mod, c.game.id, b, c.campaign):
        c.add(f["code"], f["severity"], f["message"] + f" (installed in {folder})", f["path"], f["line"])


def groups() -> List[str]:
    return sorted({prefix for prefix, _g, _f in RULES})


def run(mod: Mod, game: GameProfile, campaign: Optional[str] = None, only: Optional[List[str]] = None) -> dict:
    """Run the rules for a game over a mod. only names rule groups (strat, units ...)."""
    unknown = [o for o in (only or []) if o not in groups()]
    if unknown:
        raise ValueError(f"no rule group called {', '.join(unknown)}; groups: {', '.join(groups())}")
    if campaign is None:
        try:
            campaign = mod.default_campaign()
        except ModError:
            campaign = None
    ctx = Context(mod, game, campaign)
    failed = []
    for prefix, games, fn in RULES:
        if game.id not in games or (only and prefix not in only):
            continue
        try:
            fn(ctx)
        except Exception as e:       # one rule failing must not hide the others' findings
            failed.append(f"{fn.__name__}: {type(e).__name__}: {e}")
    order = {s: i for i, s in enumerate(SEVERITIES)}
    found = sorted(ctx.findings, key=lambda f: (order[f.severity], f.file, f.line or 0, f.code))
    counts = {s: sum(f.severity == s for f in found) for s in SEVERITIES}
    fixes = Counter(f.fix for f in found if f.fix)
    files = (("descr_strat.txt", ctx.strat_path), ("descr_regions.txt", ctx.regions is not None),
             ("descr_sm_factions.txt", ctx.factions is not None), ("export_descr_unit.txt", ctx.units is not None),
             ("export_descr_buildings.txt", ctx.buildings is not None),
             ("map_regions.tga", ctx.map_path is not None and not is_lfs_pointer(ctx.map_path)))
    checked = [name for name, got in files if got]
    absent = [name for name, got in files if not got]
    notes = []
    if absent:
        notes.append("Not found, so nothing that depends on them was checked: " + ", ".join(absent) + ".")
    if mod.from_packs:
        notes.append(f"{len(mod.from_packs)} file(s) the mod and base data don't have loose were read from the "
                     "game's archives (shown as '(pack NAME) data/...').")
    if len(mod.data_dirs) < 2 and not mod.pack_chain():
        notes.append("No base data folder was given: files the mod leaves to the game were not followed. "
                     "Pass --base-data with the game's folder to check against them.")
    return {"mod": str(mod.root), "game": game.id, "campaign": campaign, "counts": counts,
            "ok": counts["fatal"] == 0 and counts["error"] == 0, "files_read": checked,
            "files_not_found": absent, "read_from_packs": sorted(mod.from_packs.values()),
            "fixes": dict(fixes), "rules_failed": failed, "notes": notes,
            "findings": [f.as_dict() for f in found]}
