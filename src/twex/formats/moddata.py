"""Readers for the data files a check needs to follow references through.

They take what a checker needs (names, where they are, what they point at)
and skip the rest, so an odd line in a mod becomes a finding in twex check
instead of stopping the read. Both games; where the two write a file
differently the difference is noted on the function.

The rules that use these come from M2EX Studio's Check map (KingSav3ge /
Ian Cameron) and rex_data_lint in the REX/M2EX testing hub (Warrior_Queen);
the readers themselves are new.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from .text import clean_lines

_NAME = r"[A-Za-z_][\w\-']*"


@dataclass
class FactionDef:
    name: str
    line: int
    fields: Dict[str, str] = field(default_factory=dict)


# Rome Remastered's JSON faction file: its keys, as the names the line-based files use
_RR_FACTION_FIELDS = (
    (("culture",), "culture"), (("ethnicity",), "ethnicity"), (("string",), "string"),
    (("description",), "description"), (("default religion",), "religion"),
    (("logos", "strat symbol model"), "symbol"), (("logos", "strat rebel symbol model"), "rebel_symbol"),
    (("logos", "loading screen icon"), "loading_logo"), (("logos", "standard index"), "standard_index"),
    (("logos", "rebel standard index"), "rebel_standard_index"), (("logos", "logo index"), "logo_index"),
    (("logos", "rebel logo index"), "rebel_logo_index"), (("shadow faction",), "shadowing"),
    (("default battle ai personality",), "battle_ai_personality"),
)


def parse_sm_factions(text: str) -> List[FactionDef]:
    """descr_sm_factions.txt. Medieval II writes "faction england, spinning",
    Rome "faction romans_julii": the name is the first word either way.
    Rome Remastered's file is JSON (see parse_sm_factions_rr)."""
    from . import feraljson
    if feraljson.looks_like(text):
        return parse_sm_factions_rr(text)
    out: List[FactionDef] = []
    for n, s in clean_lines(text):
        m = re.match(r"faction\s+(" + _NAME + r")", s, re.I)
        if m:
            out.append(FactionDef(m.group(1).lower(), n))
        elif out:
            m = re.match(r"(\w+)\s+(.+)", s)
            if m:
                out[-1].fields.setdefault(m.group(1).lower(), m.group(2).strip())
    return out


def parse_sm_factions_rr(text: str) -> List[FactionDef]:
    """Rome Remastered's descr_sm_factions.txt: ``"factions": [ "huns": { "culture": "hun", ... }, ... ]``.
    The fields come back under the names the line-based files use (culture, symbol, rebel_symbol,
    loading_logo, standard_index...), plus ``tags`` (the faction groups, space separated). A file that can't
    be read gives no factions; read_sm_factions_rr says why."""
    facs, _err = read_sm_factions_rr(text)
    return facs


def read_sm_factions_rr(text: str) -> Tuple[List[FactionDef], str]:
    """parse_sm_factions_rr, with the reason (and line) when the file can't be read."""
    from . import feraljson as fj
    try:
        data = fj.loads(text)
    except fj.FeralJsonError as e:
        return [], str(e)
    block = fj.get(data, "factions")
    if not isinstance(block, dict):
        return [], "no \"factions\" list"
    out: List[FactionDef] = []
    for name, entry in block.items():
        f = FactionDef(str(name).lower(), block.lines.get(name, 0))
        if isinstance(entry, dict):
            for path, key in _RR_FACTION_FIELDS:
                v = fj.get(entry, *path)
                if v is not None and not isinstance(v, (dict, list)):
                    f.fields[key] = str(v).lower() if isinstance(v, bool) else str(v)
            tags = entry.get("tags")
            if isinstance(tags, list):
                f.fields["tags"] = " ".join(str(t) for t in tags)
            horde = entry.get("horde")
            if isinstance(horde, dict) and isinstance(horde.get("horde units"), list):
                f.fields["horde_units"] = ", ".join(str(u) for u in horde["horde units"])
        out.append(f)
    return out, ""


def parse_cultures(text: str) -> List[str]:
    return [m.group(1).lower() for _n, s in clean_lines(text)
            for m in [re.match(r"culture\s+(\w+)", s, re.I)] if m]


@dataclass
class UnitRef:
    """One export_descr_unit.txt entry, as far as references go."""
    type: str
    line: int
    dictionary: str = ""
    dictionary_line: int = 0
    soldier: str = ""
    soldier_line: int = 0
    owners: List[str] = field(default_factory=list)
    owners_line: int = 0
    mount: str = ""
    mount_line: int = 0
    missiles: List[Tuple[str, int]] = field(default_factory=list)    # projectile, line (stat_pri/sec/ter)


def parse_unit_refs(text: str) -> List[UnitRef]:
    """Every entry in file order, duplicates included (formats.units keeps one per type)."""
    out: List[UnitRef] = []
    overlay = False
    for n, s in clean_lines(text):
        parts = s.split(None, 1)
        key, val = parts[0].lower(), (parts[1].strip() if len(parts) > 1 else "")
        if key == "type":
            out.append(UnitRef(val, n))
            overlay = False
        elif not out:
            continue
        elif key == "rebalance_statblock":
            overlay = True          # Rome Remastered's second stat block: same unit, read once
        elif overlay and key not in ("stat_pri", "stat_sec", "stat_ter"):
            continue
        elif key == "dictionary" and val:
            out[-1].dictionary, out[-1].dictionary_line = val.split()[0], n
        elif key == "soldier" and val:
            out[-1].soldier, out[-1].soldier_line = val.split(",")[0].strip(), n
        elif key == "ownership":
            out[-1].owners = [x.strip().lower() for x in val.split(",") if x.strip()]
            out[-1].owners_line = n
        elif key == "mount" and val:
            out[-1].mount, out[-1].mount_line = val, n          # a mount's name may have spaces in it
        elif key in ("stat_pri", "stat_sec", "stat_ter"):
            fields = [x.strip() for x in val.split(",")]
            if len(fields) > 2 and fields[2] and fields[2].lower() != "no" and \
                    not (overlay and fields[2] in [m for m, _l in out[-1].missiles]):
                out[-1].missiles.append((fields[2], n))
    return out


def parse_type_names(text: str, keyword: str = "type") -> Dict[str, int]:
    """Names defined as "<keyword> <name>" at the start of a line, lower case, with their
    line: descr_mount.txt (type, names may have spaces), descr_projectile.txt (projectile),
    descr_skeleton.txt (type)."""
    out: Dict[str, int] = {}
    for n, s in clean_lines(text):
        m = re.match(keyword + r"\s+(.+)$", s, re.I)
        if m:
            out.setdefault(" ".join(m.group(1).split()).lower(), n)
    return out


@dataclass
class BuildingTree:
    name: str
    line: int
    levels: List[str] = field(default_factory=list)
    recruits: List[Tuple[str, int]] = field(default_factory=list)        # unit type, line
    faction_refs: List[Tuple[str, int]] = field(default_factory=list)    # name, line


def parse_buildings(text: str) -> Tuple[List[BuildingTree], List[str]]:
    """export_descr_buildings.txt: the building trees and the hidden resources.
    Medieval II recruits with recruit_pool "Unit", Rome with recruit "unit"."""
    trees: List[BuildingTree] = []
    hidden: List[str] = []
    for n, s in clean_lines(text):
        m = re.match(r"hidden_resources\s+(.+)", s, re.I)
        if m:
            hidden += m.group(1).split()
            continue
        m = re.match(r"building\s+(\w+)", s, re.I)
        if m:
            trees.append(BuildingTree(m.group(1).lower(), n))
            continue
        if not trees:
            continue
        b = trees[-1]
        m = re.match(r"levels\s+(.+)", s, re.I)
        if m and not b.levels:
            # commas between the names are read as spaces (Stainless Steel writes "levels a, b, c")
            b.levels = [x.lower() for x in re.split(r"[\s,]+", m.group(1).split(";")[0]) if x]
        m = re.match(r'recruit(?:_pool)?\s+"([^"]+)"', s, re.I)
        if m:
            b.recruits.append((m.group(1), n))
        for fm in re.finditer(r"factions\s*\{([^}]*)\}", s, re.I):
            for name in re.split(r"[\s,]+", fm.group(1)):
                if name:
                    b.faction_refs.append((name.lower(), n))
    return trees, hidden


@dataclass
class EdbGrammar:
    """Rome Remastered's additions to export_descr_buildings.txt (2.0.2 and 2.0.4), as Feral's EDB guide
    describes them: a tags { } block, alias NAME { requires ... display_string KEY }, a building's tag
    and classification, and the no_building_tagged, is_toggled and extra_*_points lines."""
    tags: Dict[str, int] = field(default_factory=dict)                   # declared tag -> line
    tags_line: int = 0
    aliases: Dict[str, Tuple[int, Optional[str]]] = field(default_factory=dict)  # name -> (line, display_string)
    alias_requires: Dict[str, str] = field(default_factory=dict)         # name -> its condition
    building_tags: List[Tuple[str, str, int]] = field(default_factory=list)       # building, tag, line
    classifications: List[Tuple[str, str, int]] = field(default_factory=list)     # building, value, line
    tagged_refs: List[Tuple[str, int]] = field(default_factory=list)              # no_building_tagged X
    toggles: List[Tuple[str, int]] = field(default_factory=list)                  # is_toggled "X"
    extra_points: List[Tuple[str, int]] = field(default_factory=list)             # extra_*_points

    def used(self) -> bool:
        return bool(self.tags_line or self.aliases or self.building_tags or self.classifications
                    or self.tagged_refs or self.toggles or self.extra_points)


EDB_CLASSIFICATIONS = ["core", "defence", "military", "trade", "water", "culture", "religious"]
EDB_CLASSIFICATIONS_DEPRECATED = ["fortification", "infrastructure", "other"]


def parse_edb_grammar(text: str) -> EdbGrammar:
    g = EdbGrammar()
    block = None            # "tags" or ("alias", name) while inside its braces
    pending = None          # a tags/alias header waiting for its {
    depth = 0
    building = ""
    for n, s in clean_lines(text):
        low = s.lower()
        if block is None and pending is None:
            if re.fullmatch(r"tags\s*(\{.*)?", low):
                pending, g.tags_line = "tags", n
                s = s[4:].strip()
                low = s.lower()
            else:
                m = re.match(r"alias\s+(\w+)\s*(\{.*)?$", s, re.I)
                if m:
                    pending = ("alias", m.group(1).lower())
                    g.aliases[pending[1]] = (n, None)
                    s = (m.group(2) or "").strip()
                    low = s.lower()
        if pending is not None:
            if not s:
                continue
            if s.startswith("{"):
                block, pending, depth = pending, None, 0
            else:
                pending = None
        if block is not None:
            depth += s.count("{") - s.count("}")
            inner = s.replace("{", " ").replace("}", " ").strip()
            if block == "tags":
                for t in re.split(r"[\s,]+", inner):
                    if t:
                        g.tags.setdefault(t.lower(), n)
            else:
                m = re.search(r"\bdisplay_string\s+(\S+)", inner, re.I)
                if m:
                    g.aliases[block[1]] = (g.aliases[block[1]][0], m.group(1))
                m = re.search(r"\brequires\s+(.*?)\s*(?:\bdisplay_string\b.*)?$", s, re.I)
                if m:
                    text = m.group(1)
                    while text.count("}") > text.count("{"):
                        text = text[:text.rindex("}")].rstrip()
                    g.alias_requires[block[1]] = text
                for m in re.finditer(r"\bno_building_tagged\s+(\w+)", inner, re.I):
                    g.tagged_refs.append((m.group(1).lower(), n))
            if depth <= 0:
                block = None
            continue
        m = re.match(r"building\s+(\w+)", s, re.I)
        if m:
            building = m.group(1).lower()
            continue
        m = re.match(r"tag\s+(\w+)\s*$", s, re.I)
        if m and building:
            g.building_tags.append((building, m.group(1).lower(), n))
            continue
        m = re.match(r"classification\s+(\w+)", s, re.I)
        if m and building:
            g.classifications.append((building, m.group(1).lower(), n))
            continue
        for m in re.finditer(r"\bno_building_tagged\s+(\w+)", s, re.I):
            g.tagged_refs.append((m.group(1).lower(), n))
        for m in re.finditer(r'\bis_toggled\s+"([^"]+)"', s, re.I):
            g.toggles.append((m.group(1), n))
        for m in re.finditer(r"\b(extra_(?:recruitment|construction)_points)\b", s, re.I):
            g.extra_points.append((m.group(1).lower(), n))
    return g


@dataclass
class EdbLevel:
    name: str
    line: int
    construction: Optional[int] = None
    construction_line: int = 0
    upgrades: List[Tuple[str, int]] = field(default_factory=list)     # target level, line


@dataclass
class EdbChain:
    name: str
    line: int
    levels: List[str] = field(default_factory=list)                   # the levels line, in order
    defined: Dict[str, EdbLevel] = field(default_factory=dict)        # the levels that have a { } block


def parse_edb_levels(text: str) -> List[EdbChain]:
    """export_descr_buildings.txt's chains with each level's construction turns and upgrades { } targets,
    by brace depth: building (1) > levels (2) > a level (3) > upgrades (4)."""
    chains: List[EdbChain] = []
    depth = 0
    chain: Optional[EdbChain] = None
    level: Optional[EdbLevel] = None
    pending_level: Optional[EdbLevel] = None
    in_upgrades = False
    upgrades_depth = 0
    pending_upgrades = False
    for n, s in clean_lines(text):
        s = re.sub(r"\bfactions\s*\{[^{}]*\}", "factions", s, flags=re.I)      # requires factions { a, b, }
        for part in re.split(r"([{}])", s):
            part = part.strip()
            if not part:
                continue
            if part == "{":
                depth += 1
                if pending_level is not None and depth == 3:
                    level, pending_level = pending_level, None
                    if chain is not None:
                        chain.defined.setdefault(level.name, level)
                if pending_upgrades:
                    in_upgrades, upgrades_depth, pending_upgrades = True, depth, False
                continue
            if part == "}":
                if in_upgrades and depth == upgrades_depth:
                    in_upgrades = False
                if depth == 3:
                    level = None
                depth -= 1
                if depth == 0:
                    chain = None
                continue
            w = part.split()
            low = w[0].lower()
            if depth == 0:
                m = re.match(r"building\s+(\w+)", part, re.I)
                if m:
                    chain = EdbChain(m.group(1).lower(), n)
                    chains.append(chain)
            elif depth == 1 and chain is not None and low == "levels" and not chain.levels:
                chain.levels = [x.lower() for x in re.split(r"[\s,]+", part[6:].split(";")[0]) if x]
            elif depth == 2 and chain is not None:
                pending_level = EdbLevel(low, n)
            elif depth == 3 and level is not None:
                if low == "construction" and len(w) > 1 and re.fullmatch(r"-?\d+", w[1]):
                    level.construction, level.construction_line = int(w[1]), n
                elif low == "upgrades":
                    pending_upgrades = True
            elif in_upgrades and level is not None and depth == upgrades_depth:
                level.upgrades.append((low, n))
    return chains


def parse_string_keys(text: str) -> Dict[str, int]:
    """The {keys} of a strings file (data/text/...) with the line each is on."""
    out: Dict[str, int] = {}
    for n, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"\s*\{([^}]+)\}", raw)
        if m:
            out.setdefault(m.group(1), n)
    return out


def parse_model_types(text: str) -> Dict[str, int]:
    """descr_model_battle.txt (Rome): model type -> line."""
    out: Dict[str, int] = {}
    for n, s in clean_lines(text):
        m = re.match(r"type\s+(.+)$", s, re.I)
        if m:
            out.setdefault(m.group(1).strip().lower(), n)
    return out


def parse_modeldb_names(text: str) -> set:
    """The names in a battle_models.modeldb, lower case. The file is a text
    archive of length-prefixed strings ("14 mailed_knights 1 4"); every
    string that isn't a path is taken, which is more than the model names
    (faction and skeleton names are in there too), so a check against this
    set can miss a wrong name but never reports a right one."""
    names = set()
    # some tools write the whole archive on one line, so an entry may follow any space
    for m in re.finditer(r"(?<!\S)(\d+) (?=(\S+))", text):
        name = m.group(2)
        if len(name) == int(m.group(1)) and "/" not in name:
            names.add(name.lower())
    return names


def parse_script_events(text: str) -> List[Tuple[str, int]]:
    """The events a campaign script waits for: monitor_event <Event> ..."""
    return [(m.group(1), n) for n, s in clean_lines(text)
            for m in [re.match(r"monitor_event\s+(\w+)", s, re.I)] if m]


_CONDITION_AT = (re.compile(r"monitor_event\s+\w+\s+(?:not\s+)?(\w+)", re.I),
                 re.compile(r"monitor_conditions\s+(?:not\s+)?(\w+)", re.I),
                 re.compile(r"(?:and|or|if|while)\s+(?:not\s+)?(\w+)", re.I))


def parse_script_conditions(text: str) -> List[Tuple[str, int]]:
    """The conditions a campaign script tests: the word after monitor_event's
    event, monitor_conditions, and, or, if and while (a leading not is skipped)."""
    out = []
    for n, s in clean_lines(text):
        for rx in _CONDITION_AT:
            m = rx.match(s)
            if m:
                out.append((m.group(1), n))
                break
    return out


#: words that shape a campaign script rather than act: blocks, their ends, and the condition joiners
SCRIPT_STRUCTURE = {"script", "end_script", "monitor_event", "end_monitor", "monitor_conditions", "if",
                    "end_if", "while", "end_while", "else", "and", "or", "not", "for_each", "end_for_each",
                    "end_for"}


#: commands whose following lines are their own data, up to the closing word
SCRIPT_DATA_BLOCKS = {"add_events": "end_add_events", "spawn_army": "end",
                      "set_faction_banner": "end_set_faction_banner"}


def parse_script_commands(text: str) -> List[Tuple[str, int]]:
    """The commands a campaign script runs: the first word of every statement line that isn't block
    structure (monitor_event, if, end_if ...), a condition joiner (and, or) or the data of an
    add_events, spawn_army or set_faction_banner block."""
    out = []
    until = None
    for n, s in clean_lines(text):
        m = re.match(r"([A-Za-z_]\w*)", s)
        if not m:
            continue
        w = m.group(1)
        low = w.lower()
        if until:
            if low == until:
                until = None
            elif low in ("end_monitor", "end_script"):      # the block was never closed
                until = None
            continue
        until = SCRIPT_DATA_BLOCKS.get(low)
        if low in SCRIPT_STRUCTURE or low.startswith("end_"):
            continue
        out.append((w, n))
    return out


def parse_ex_settings(text: str) -> Dict[str, Tuple[str, int]]:
    """descr_ex.txt and the other one-setting-per-line _ex files: key -> (value, line)."""
    out: Dict[str, Tuple[str, int]] = {}
    for n, s in clean_lines(text):
        parts = s.split(None, 1)
        if len(parts) == 2 and re.fullmatch(r"\w+", parts[0]):
            out.setdefault(parts[0].lower(), (parts[1].strip(), n))
    return out
