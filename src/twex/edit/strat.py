"""descr_strat.txt as an editable index over its own lines.

Ported from M2EX Studio (m2studio/game/strat.py) by KingSav3ge / Ian Cameron
of T!DEMarch Studios, https://github.com/KingSav3ge/M2EX-Studio. Modified for
this project so that it also handles REX (Rome: Total War) files; every
change is marked with "twex:" in a comment. The changes:

  * a StratFile knows its game ("m2ex" or "rex"), given or worked out
  * REX's core_attitudes and superfaction_setup end the faction sections
  * REX's numeric faction_relationships and core_attitudes are indexed and
    edited (CampaignSettings.numbers / set_number); the M2EX word forms
    (at_war_with, allied_to, faction_standings) are refused on a REX file
    and the numeric ones on an M2EX file
  * character lines without a sex, and REX's empty field before x, are kept
  * "character sub_faction x, Name, ..." lines are read with the right name
    and kind, and written back with their sub_faction
  * a new faction gets ai_label and denari_kings_purse on M2EX only
  * the REX/M2EX cost multipliers are header values, inserted where the
    engines read them
  * lint takes the game and knows the REX and M2EX header lines

The file is read into an index over its own lines rather than into a model
that gets written back out, so every edit touches only the lines it is about
and the rest of a hand-maintained file survives untouched.

What is indexed:

  * the header: campaign name, playable / unlockable / nonplayable lists
    (each closed by ``end``), start and end dates, timescale
  * map objects before the factions: ``resource type, x, y``,
    ``fort x y type culture c``, ``watchtower x y``, ``landmark ...``
  * each ``faction name, ai ai`` section and inside it
      - ``settlement { ... }`` blocks (with their ``region``, ``level``,
        ``faction_creator`` and ``building`` blocks)
      - ``character`` lines with their position and the ``traits`` /
        ``ancillaries`` / ``army`` / ``unit`` lines that follow
      - ``character_record`` and ``relative`` lines
  * after the factions: ``faction_relationships``, ``faction_standings``,
    ``core_attitudes``, per-region ``region`` / ``farming_level`` /
    ``famine_threat`` lines, and the ``script`` line.

Coordinates in this file are game coordinates: y counts up from the bottom
of the map.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc, indent_of, strip_comment

_XY = re.compile(r"\bx\s+(-?\d+)\s*,\s*y\s+(-?\d+)")


@dataclass
class MapObject:
    kind: str                      # resource, fort, watchtower, landmark
    x: int
    y: int
    line: int
    type: str = ""                 # resource type, fort type, landmark name
    extra: str = ""                # rest of a fort line ("culture greek")


@dataclass
class Settlement:
    region: str
    level: str
    start: int                     # the "settlement" line
    stop: int                      # one past the closing brace
    creator: str = ""
    buildings: List[str] = field(default_factory=list)   # "chain level"
    faction: str = ""


@dataclass
class Character:
    name: str
    kind: str                      # named character, general, admiral, spy ...
    x: int
    y: int
    line: int
    stop: int                      # one past its last army/unit/trait line
    faction: str = ""
    units: int = 0
    traits: List[Tuple[int, str, int]] = field(default_factory=list)       # line, name, level
    ancillaries: List[Tuple[int, str]] = field(default_factory=list)
    unit_lines: List[Tuple[int, str]] = field(default_factory=list)         # line, unit type


@dataclass
class Faction:
    name: str
    ai: str
    start: int
    stop: int = 0
    settlements: List[Settlement] = field(default_factory=list)
    characters: List[Character] = field(default_factory=list)
    header_end: int = 0            # one past ai_label / denari lines


# twex: core_attitudes and superfaction_setup (REX) added
_TOP_AFTER_FACTIONS = ("faction_relationships", "faction_standings", "script",
                       "region", "farming_level", "famine_threat",
                       "core_attitudes", "superfaction_setup")
GAMES = ("m2ex", "rex")
_CHAR_TAIL = ("traits", "ancillaries", "army", "unit")


class StratFile:
    def __init__(self, doc: TextDoc, game: Optional[str] = None):
        self.doc = doc
        # twex: which engine the file is for; worked out from the file when not given
        if game is None:
            from ..formats.strat import parse_strat
            game = parse_strat(doc.text).game_guess or "m2ex"
        if game not in GAMES:
            raise ValueError(f"unknown game {game!r}: use m2ex or rex")
        self.game = game
        self.parse()

    @classmethod
    def read(cls, path: Path, game: Optional[str] = None) -> "StratFile":
        return cls(TextDoc.read(path), game)

    # -- reading ---------------------------------------------------------
    def parse(self) -> None:
        self.campaign = ""
        self.lists: Dict[str, List[str]] = {}
        self.dates: Dict[str, str] = {}
        self.objects: List[MapObject] = []
        self.factions: List[Faction] = []
        self.region_lines: Dict[str, int] = {}
        #: first faction_relationships / faction_standings line
        self.diplomacy_line: Optional[int] = None
        self.problems: List[str] = []
        lines = self.doc.lines
        n = len(lines)
        i = 0
        current_list: Optional[str] = None
        fac: Optional[Faction] = None
        char: Optional[Character] = None
        while i < n:
            text = strip_comment(lines[i])
            if not text:
                i += 1
                continue
            words = text.replace(",", " ").split()
            head = words[0]
            if current_list is not None:
                if head == "end":
                    current_list = None
                else:
                    self.lists[current_list].append(head)
                i += 1
                continue
            if head in ("playable", "unlockable", "nonplayable") and fac is None:
                current_list = head
                self.lists.setdefault(head, [])
                i += 1
                continue
            if head == "campaign" and len(words) > 1:
                self.campaign = words[1]
            elif head in ("start_date", "end_date", "timescale") and fac is None:
                self.dates[head] = text.split(None, 1)[1] if len(words) > 1 else ""
            elif head in ("resource", "fort", "watchtower", "landmark") and fac is None:
                obj = _object(head, text, i)
                if obj:
                    self.objects.append(obj)
                else:
                    self.problems.append(f"line {i + 1}: can't read {head} position")
            elif head == "faction" and len(words) > 1 and not text.startswith("faction_"):
                if fac:
                    fac.stop = _back_over_blank(lines, i)
                char = None
                parts = [p.strip() for p in text.split(None, 1)[1].split(",")]
                fac = Faction(parts[0], ", ".join(parts[1:]), i)
                fac.header_end = i + 1
                self.factions.append(fac)
            elif head in _TOP_AFTER_FACTIONS:
                if fac:
                    fac.stop = _back_over_blank(lines, i)
                    fac = None
                char = None
                # twex: core_attitudes (REX) counts as diplomacy
                if head in ("faction_relationships", "faction_standings", "core_attitudes") \
                        and self.diplomacy_line is None:
                    self.diplomacy_line = i
                if head == "region" and len(words) > 1:
                    self.region_lines.setdefault(words[1], i)
            elif fac is not None:
                if head in ("ai_label", "denari", "denari_kings_purse") or head.startswith("denari"):
                    if not fac.settlements and not fac.characters:
                        fac.header_end = i + 1
                elif head == "settlement":
                    stop = _block_end(lines, i + 1)
                    s = _settlement(lines, i, stop)
                    s.faction = fac.name
                    fac.settlements.append(s)
                    char = None
                    i = stop
                    continue
                elif head == "character":
                    m = _XY.search(text)
                    parts = [p.strip() for p in text.split(None, 1)[1].split(",")] if len(words) > 1 else [""]
                    if parts[0].startswith("sub_faction") and len(parts) > 1:      # twex
                        parts = parts[1:]
                    name = parts[0]
                    kind = parts[1] if len(parts) > 1 else ""
                    if m:
                        char = Character(name, kind, int(m.group(1)), int(m.group(2)), i, i + 1, fac.name)
                        fac.characters.append(char)
                    else:
                        self.problems.append(f"line {i + 1}: character without a position")
                        char = None
                elif head in _CHAR_TAIL and char is not None:
                    char.stop = i + 1
                    if head == "unit":
                        char.units += 1
                        char.unit_lines.append((i, unit_name(text)))
                    elif head == "traits":
                        for part in text.split(None, 1)[1].split(",") if len(words) > 1 else []:
                            w = part.split()
                            if w:
                                lvl = int(w[1]) if len(w) > 1 and w[1].lstrip("-").isdigit() else 1
                                char.traits.append((i, w[0], lvl))
                    elif head == "ancillaries":
                        for part in text.split(None, 1)[1].split(",") if len(words) > 1 else []:
                            if part.strip():
                                char.ancillaries.append((i, part.strip()))
                elif head in ("character_record", "relative"):
                    char = None
            i += 1
        if fac:
            fac.stop = _back_over_blank(lines, n)

    # -- questions -------------------------------------------------------
    def faction(self, name: str) -> Optional[Faction]:
        return next((f for f in self.factions if f.name == name), None)

    def settlements(self) -> List[Settlement]:
        return [s for f in self.factions for s in f.settlements]

    def settlement(self, region: str) -> Optional[Settlement]:
        return next((s for s in self.settlements() if s.region == region), None)

    def owner(self, region: str) -> Optional[str]:
        s = self.settlement(region)
        return s.faction if s else None

    def characters(self) -> List[Character]:
        return [c for f in self.factions for c in f.characters]

    def faction_names(self) -> List[str]:
        return [f.name for f in self.factions]

    # -- editing ---------------------------------------------------------
    def add_settlement(self, faction: str, region: str, level: str = "village",
                       creator: Optional[str] = None, population: int = 400,
                       plan_set: str = "default_set") -> None:
        """A new settlement block for ``region``, owned by ``faction``, after
        the faction's last settlement (or its header lines)."""
        if self.settlement(region):
            raise ValueError(f"{region} already has a settlement in descr_strat.txt")
        fac = self.faction(faction)
        if fac is None:
            raise KeyError(f"no faction {faction} in descr_strat.txt")
        indent = "\t"
        if fac.settlements:
            last = fac.settlements[-1]
            at = last.stop
            for j in range(last.start + 1, last.stop):
                if strip_comment(self.doc.lines[j]).startswith("level"):
                    indent = indent_of(self.doc.lines[j]) or "\t"
                    break
        else:
            at = fac.header_end
        block = ["", "settlement", "{", f"{indent}level {level}", f"{indent}region {region}", "",
                 f"{indent}year_founded 0", f"{indent}population {population}",
                 f"{indent}plan_set {plan_set}", f"{indent}faction_creator {creator or faction}", "}"]
        self.doc.insert(at, block)
        self.parse()

    def remove_settlement(self, region: str) -> None:
        s = self.settlement(region)
        if s is None:
            return
        start = s.start
        if start > 0 and not self.doc.lines[start - 1].strip():
            start -= 1
        self.doc.delete(start, s.stop)
        self.parse()

    def rename_region(self, old: str, new: str) -> int:
        """Rename a region everywhere the file names it; returns how many lines."""
        pat = re.compile(r"(\bregion\s+)" + re.escape(old) + r"(?=\s|$|;)")
        count = 0
        for i, line in enumerate(self.doc.lines):
            if old in line:
                new_line, k = pat.subn(lambda m: m.group(1) + new, line)
                if k:
                    self.doc.set(i, new_line)
                    count += k
        self.parse()
        return count

    def set_owner(self, region: str, faction: str) -> None:
        """Move a settlement block to another faction's section."""
        s = self.settlement(region)
        if s is None or s.faction == faction:
            return
        block = self.doc.lines[s.start:s.stop]
        self.remove_settlement(region)
        fac = self.faction(faction)
        if fac is None:
            raise KeyError(faction)
        at = fac.settlements[-1].stop if fac.settlements else fac.header_end
        self.doc.insert(at, [""] + block)
        self.parse()

    def set_settlement_field(self, region: str, key: str, value: str) -> None:
        """Change one ``key value`` line of a settlement block (level,
        population, plan_set, faction_creator, year_founded), adding it
        after the region line if the block lacks it."""
        s = self.settlement(region)
        if s is None:
            raise KeyError(region)
        region_line = None
        for j in range(s.start + 1, s.stop):
            t = strip_comment(self.doc.lines[j])
            w = t.split()
            if not w:
                continue
            if w[0] == "region":
                region_line = j
            if w[0] == key:
                line = self.doc.lines[j]
                self.doc.set(j, re.sub(r"^(\s*" + re.escape(key) + r"\s+)\S+", lambda m: m.group(1) + value, line))
                self.parse()
                return
            if w[0] == "building":
                break
        at = (region_line if region_line is not None else s.start + 1) + 1
        indent = indent_of(self.doc.lines[at - 1]) or "\t"
        self.doc.insert(at, [f"{indent}{key} {value}"])
        self.parse()

    def remove_region_lines(self, region: str) -> int:
        """Remove a top-level ``region <name>`` line and the farming_level /
        famine_threat lines that follow it. Returns lines removed."""
        i = self.region_lines.get(region)
        if i is None:
            return 0
        j = i + 1
        while j < len(self.doc.lines):
            w = strip_comment(self.doc.lines[j]).split()
            if not w or w[0] in ("farming_level", "famine_threat"):
                if not w and j + 1 < len(self.doc.lines) and \
                        strip_comment(self.doc.lines[j + 1]).split()[:1] not in (["farming_level"], ["famine_threat"]):
                    break
                j += 1
                continue
            break
        self.doc.delete(i, j)
        self.parse()
        return j - i

    def add_object(self, kind: str, x: int, y: int, type_: str = "", extra: str = "") -> None:
        """A new resource, fort or watchtower line after the last one of its
        kind (or before the first faction)."""
        if kind == "resource":
            line = f"resource\t{type_},\t{x},\t{y}"
        elif kind == "fort":
            line = f"fort\t{x} {y}" + (f" {type_}" if type_ else "") + (f" {extra}" if extra else "")
        elif kind == "watchtower":
            line = f"watchtower\t{x} {y}"
        else:
            raise ValueError(f"can't add a {kind}")
        same = [o.line for o in self.objects if o.kind == kind]
        if same:
            at = max(same) + 1
        elif self.objects:
            at = max(o.line for o in self.objects) + 1
        elif self.factions:
            at = _back_over_blank(self.doc.lines, self.factions[0].start)
        else:
            at = len(self.doc.lines)
        self.doc.insert(at, [line])
        self.parse()

    def add_objects(self, items) -> None:
        """Many ``(kind, x, y, type, extra)`` at once, each kind after the
        last line of its kind; one re-read of the file at the end."""
        by_kind: Dict[str, List[str]] = {}
        for kind, x, y, type_, extra in items:
            if kind == "resource":
                by_kind.setdefault(kind, []).append(f"resource\t{type_},\t{x},\t{y}")
            elif kind == "fort":
                by_kind.setdefault(kind, []).append(
                    f"fort\t{x} {y}" + (f" {type_}" if type_ else "") + (f" {extra}" if extra else ""))
            elif kind == "watchtower":
                by_kind.setdefault(kind, []).append(f"watchtower\t{x} {y}")
        # insert from the bottom of the file up so earlier positions hold
        spots = []
        for kind, lines in by_kind.items():
            same = [o.line for o in self.objects if o.kind == kind]
            if same:
                at = max(same) + 1
            elif self.objects:
                at = max(o.line for o in self.objects) + 1
            elif self.factions:
                at = _back_over_blank(self.doc.lines, self.factions[0].start)
            else:
                at = len(self.doc.lines)
            spots.append((at, lines))
        for at, lines in sorted(spots, key=lambda t: -t[0]):
            self.doc.insert(at, lines)
        self.parse()

    def remove_object(self, obj: MapObject) -> None:
        self.doc.delete(obj.line, obj.line + 1)
        self.parse()

    def shift(self, dx: int, dy: int) -> int:
        """Move every coordinate in the file (objects, landmarks and
        characters) by (dx, dy) in game coordinates. Returns lines changed."""
        n = 0
        for o in list(self.objects):
            line = self.doc.lines[o.line]
            if o.kind == "resource":
                new = re.sub(r"^(\s*resource\s+[^,]+,\s*)(-?\d+)(\s*,\s*)(-?\d+)",
                             lambda m: f"{m.group(1)}{int(m.group(2)) + dx}{m.group(3)}{int(m.group(4)) + dy}", line)
            elif o.kind == "landmark":
                new = re.sub(r"(-?\d+)(\s*,?\s*)(-?\d+)",
                             lambda m: f"{int(m.group(1)) + dx}{m.group(2)}{int(m.group(3)) + dy}", line, count=1)
            else:
                new = re.sub(r"^(\s*\w+\s+)(-?\d+)(\s+)(-?\d+)",
                             lambda m: f"{m.group(1)}{int(m.group(2)) + dx}{m.group(3)}{int(m.group(4)) + dy}", line)
            if new != line:
                self.doc.set(o.line, new)
                n += 1
        for c in self.characters():
            line = self.doc.lines[c.line]
            new = _XY.sub(lambda m: f"x {int(m.group(1)) + dx}, y {int(m.group(2)) + dy}", line, count=1)
            if new != line:
                self.doc.set(c.line, new)
                n += 1
        self.parse()
        return n

    def move_object(self, obj: MapObject, x: int, y: int) -> None:
        line = self.doc.lines[obj.line]
        if obj.kind == "resource":
            new = re.sub(r"^(\s*resource\s+[^,]+,\s*)(-?\d+)(\s*,\s*)(-?\d+)",
                         lambda m: f"{m.group(1)}{x}{m.group(3)}{y}", line)
        else:
            new = re.sub(r"^(\s*\w+\s+)(-?\d+)(\s+)(-?\d+)",
                         lambda m: f"{m.group(1)}{x}{m.group(3)}{y}", line)
        self.doc.set(obj.line, new)
        self.parse()

    def move_character(self, ch: Character, x: int, y: int) -> None:
        line = self.doc.lines[ch.line]
        self.doc.set(ch.line, _XY.sub(f"x {x}, y {y}", line, count=1))
        self.parse()


def unit_name(text: str) -> str:
    """The unit type on a ``unit`` line: everything before ``exp`` (names
    may hold spaces)."""
    rest = text.split(None, 1)[1] if len(text.split()) > 1 else ""
    m = re.match(r"(.*?)\s+exp\s", rest + " ")
    return (m.group(1) if m else rest).strip()


def _object(kind: str, text: str, i: int) -> Optional[MapObject]:
    rest = text.split(None, 1)[1] if " " in text or "\t" in text else ""
    if kind == "resource":
        parts = [p.strip() for p in rest.split(",")]
        nums = [p for p in parts[1:] if re.fullmatch(r"-?\d+", p)]
        if len(nums) >= 2:
            return MapObject(kind, int(nums[-2]), int(nums[-1]), i, parts[0])
        return None
    words = rest.replace(",", " ").split()
    if kind == "landmark":
        nums = [w for w in words if re.fullmatch(r"-?\d+", w)]
        if len(nums) >= 2:
            return MapObject(kind, int(nums[0]), int(nums[1]), i, words[0])
        return None
    if len(words) >= 2 and all(re.fullmatch(r"-?\d+", w) for w in words[:2]):
        return MapObject(kind, int(words[0]), int(words[1]), i,
                         words[2] if len(words) > 2 else "", " ".join(words[3:]))
    return None


def _block_end(lines: List[str], i: int) -> int:
    """One past the brace that closes the first block opened at or after i."""
    depth = 0
    opened = False
    n = len(lines)
    while i < n:
        t = strip_comment(lines[i])
        depth += t.count("{")
        if t.count("{"):
            opened = True
        depth -= t.count("}")
        i += 1
        if opened and depth <= 0:
            return i
    return n


def _settlement(lines: List[str], start: int, stop: int) -> Settlement:
    s = Settlement(region="", level="", start=start, stop=stop)
    depth = 0
    for j in range(start + 1, stop):
        t = strip_comment(lines[j])
        if not t:
            continue
        if depth == 1:
            w = t.split()
            if w[0] == "region" and len(w) > 1:
                s.region = w[1]
            elif w[0] == "level" and len(w) > 1:
                s.level = w[1]
            elif w[0] == "faction_creator" and len(w) > 1:
                s.creator = w[1]
        elif depth == 2:
            w = t.split()
            if w[0] == "type" and len(w) > 2:
                s.buildings.append(f"{w[1]} {w[2]}")      # chain and level
        depth += t.count("{") - t.count("}")
    return s


def _back_over_blank(lines: List[str], i: int) -> int:
    while i > 0 and not lines[i - 1].strip():
        i -= 1
    return i


# ---------------------------------------------------------------------------
# lines the game won't read as intended

UNIT_KEYS = ("exp", "armour", "weapon_lvl")
_TOP_WORDS = {"campaign", "playable", "unlockable", "nonplayable", "end", "start_date", "end_date",
              "timescale", "resource", "fort", "watchtower", "landmark", "faction", "superfaction",
              "faction_relationships", "faction_standings", "region", "farming_level",
              "famine_threat", "script", "marian_reforms_activated", "marian_reforms_disabled",
              "rebelling_characters_active", "gladiator_uprising_disabled", "night_battles_enabled",
              "show_date_as_turns", "brigand_spawn_value", "pirate_spawn_value", "landmark",
              "ai_label", "denari", "denari_kings_purse", "settlement", "character", "traits",
              "ancillaries", "army", "unit", "character_record", "relative", "dead_until_resurrected",
              "re_emergent", "undiscovered", "dead_until_emerged", "family_tree", "navy",
              "battle_model", "hero_ability", "ai_personality", "free_upkeep_forts",
              "start_date_as_turns", "seasons", "custom_unit_limits",
              # twex: REX and M2EX additions
              "core_attitudes", "superfaction_setup", "land_bridge_toggle", "unit_cost_multiplier",
              "unit_upkeep_multiplier", "building_cost_multiplier", "random_persona_weights",
              "ethnic_combination", "turns_per_year", "do_not_rescale_units",
              # twex: found in the engine repository's own Barbarian Invasion and Alexander campaigns
              "options", "road_level", "show_date_as_turns_remaining", "siege_equipment",
              "ai_do_not_attack_faction"}


def _near(word: str, choices) -> Optional[str]:
    import difflib
    got = difflib.get_close_matches(word, list(choices), n=1, cutoff=0.6)
    return got[0] if got else None


def lint(doc: TextDoc, game: str = "m2ex") -> List[Tuple[int, str]]:
    """(line number, what's wrong) for lines that won't read as intended:
    unit lines with misspelled or missing exp / armour / weapon_lvl,
    characters without an age or position, empty comma fields, settlement
    headers that aren't ``settlement`` or ``settlement castle``, map objects
    in the wrong shape, and lines whose first word means nothing."""
    out: List[Tuple[int, str]] = []
    depth = 0
    in_list = False
    after_script = False
    for i, raw in enumerate(doc.lines):
        text = strip_comment(raw)
        if not text:
            continue
        first = text.split()[0]
        if in_list:
            in_list = first != "end"
            continue
        if after_script:                       # the line after `script` is its file name
            after_script = False
            continue
        if first in ("playable", "unlockable", "nonplayable") and len(text.split()) == 1:
            in_list = True
            continue
        if first == "script" and len(text.split()) == 1:
            after_script = True
            continue
        opens, closes = text.count("{"), text.count("}")
        inside = depth > 0
        depth = max(0, depth + opens - closes)
        if inside or text.startswith(("{", "}")):
            continue
        words = text.replace(",", " ").split()
        head = words[0]
        if head == "unit":
            rest = re.split(r"\s{2,}|\t+", text.split(None, 1)[1].strip()) if len(words) > 1 else []
            tail = " ".join(rest[1:]).split() if len(rest) > 1 else []
            seen = []
            for k in range(0, len(tail), 2):
                word = tail[k]
                if word not in UNIT_KEYS:
                    sug = _near(word, UNIT_KEYS)
                    out.append((i, f"'{word}' should be `{sug}`" if sug else
                                f"'{word}' isn't something a unit line takes"))
                    word = sug or word
                if k + 1 >= len(tail) or not re.fullmatch(r"-?\d+", tail[k + 1]):
                    out.append((i, f"{word} has no value"))
                seen.append(word)
            continue
        if head == "character" and len(words) > 1:
            fields = [f.strip() for f in text.split(None, 1)[1].split(",")]
            # twex: a REX character line has one empty field before its x
            if sum(f == "" for f in fields) > (1 if game == "rex" else 0):
                out.append((i, "a trailing or doubled comma leaves an empty field"))
            if not any(re.match(r"age\s+\d+$", f) for f in fields):
                out.append((i, "character has no age"))
            if not _XY.search(text):
                out.append((i, "character has no x, y position"))
            continue
        if head == "settlement" and len(words) > 1 and (words[1] != "castle" or game == "rex"):
            # twex: REX has no castles
            out.append((i, f"settlement header says '{words[1]}'; the game knows `settlement`"
                           + ("" if game == "rex" else " and `settlement castle`")))
            continue
        if head in ("fort", "watchtower"):
            nums = words[1:3]
            if len(nums) < 2 or not all(re.fullmatch(r"-?\d+", w) for w in nums):
                out.append((i, f"{head} line doesn't start with its x and y"))
            elif head == "watchtower" and len(words) > 3:
                out.append((i, "watchtower line has more than an x and y"))
            elif head == "fort" and len(words) > 3 and not (
                    (len(words) in (4, 6) and (len(words) == 4 or words[4] == "culture"))
                    or (len(words) == 5 and words[3] == "culture")):   # twex: `fort x y culture c` (Alexander)
                out.append((i, "fort line doesn't read as `fort <x> <y> [<type>] [culture <culture>]`"))
            continue
        if head == "resource":
            if len([w for w in words[1:] if re.fullmatch(r"-?\d+", w)]) < 2:
                out.append((i, "resource line has no x and y"))
            continue
        if head not in _TOP_WORDS and not head.startswith("denari"):
            sug = _near(head, _TOP_WORDS)
            out.append((i, f"'{head}' isn't a word descr_strat.txt uses"
                           + (f" (`{sug}`?)" if sug else "")))
    return out


# ---------------------------------------------------------------------------
# campaign settings and diplomacy

# twex: the REX/M2EX cost multipliers added
MULTIPLIERS = ("unit_cost_multiplier", "unit_upkeep_multiplier", "building_cost_multiplier")
HEADER_VALUES = ("start_date", "end_date", "timescale", "brigand_spawn_value",
                 "pirate_spawn_value", "free_upkeep_forts") + MULTIPLIERS
FLAGS = ("marian_reforms_disabled", "marian_reforms_activated", "rebelling_characters_active",
         "gladiator_uprising_disabled", "night_battles_enabled", "show_date_as_turns")
ROSTERS = ("playable", "unlockable", "nonplayable")
#: twex: protectorate_of and client_of added; M2EX reads them (the first faction is the subject of the second)
RELATIONS = ("at_war_with", "allied_to", "protectorate_of", "client_of")
#: twex: REX's numeric lines, as DiplomacyLine kinds and as the words in the file
NUMBERS = {"relationship": "faction_relationships", "core_attitude": "core_attitudes"}


@dataclass
class DiplomacyLine:
    line: int
    kind: str                      # standing, at_war_with, allied_to; REX: relationship, core_attitude
    faction: str
    value: Optional[float]         # standings, and REX's numbers
    targets: List[str]


def _settings_index(sf: "StratFile"):
    """Line numbers of header values, flags, roster blocks and diplomacy."""
    head: Dict[str, int] = {}
    flags: Dict[str, int] = {}
    rosters: Dict[str, Tuple[int, int]] = {}      # name -> (header line, end line)
    diplo: List[DiplomacyLine] = []
    lines = sf.doc.lines
    first_faction = sf.factions[0].start if sf.factions else len(lines)
    open_roster = None
    for i, raw in enumerate(lines):
        t = strip_comment(raw)
        if not t:
            continue
        w = t.split()
        if open_roster:
            if w[0] == "end":
                rosters[open_roster] = (rosters[open_roster][0], i)
                open_roster = None
            continue
        if i < first_faction:
            if w[0] in ROSTERS and len(w) == 1:
                open_roster = w[0]
                rosters[w[0]] = (i, i)
            elif w[0] in HEADER_VALUES:
                head.setdefault(w[0], i)
            elif w[0] in FLAGS:
                flags.setdefault(w[0], i)
        if w[0] == "faction_standings" and len(w) > 1:
            m = re.match(r"faction_standings\s+([^,\s]+)\s*,\s*(-?[\d.]+)\s+(.*)$", t)
            if m:
                tg = [x.strip() for x in m.group(3).split(",") if x.strip()]
                try:
                    diplo.append(DiplomacyLine(i, "standing", m.group(1), float(m.group(2)), tg))
                except ValueError:
                    pass
        elif w[0] == "faction_relationships" and len(w) > 1:
            m = re.match(r"faction_relationships\s+([^,\s]+)\s*,\s*(\w+)\s+(.*)$", t)
            if m and m.group(2) in RELATIONS:
                tg = [x.strip() for x in m.group(3).split(",") if x.strip()]
                diplo.append(DiplomacyLine(i, m.group(2), m.group(1), None, tg))
            else:
                _number_line(diplo, "relationship", i, t)             # twex: REX
        elif w[0] == "core_attitudes" and len(w) > 1:
            _number_line(diplo, "core_attitude", i, t)                # twex: REX
    return head, flags, rosters, diplo


def _number_line(diplo: List[DiplomacyLine], kind: str, i: int, t: str) -> None:
    """twex: a REX line such as ``faction_relationships a, 600 b, c`` or ``core_attitudes a, -10 b``."""
    m = re.match(r"\w+\s+([^,\s]+)\s*,\s*(-?\d+(?:\.\d+)?)\s+(.*)$", t)
    if m:
        tg = [x.strip() for x in m.group(3).split(",") if x.strip()]
        diplo.append(DiplomacyLine(i, kind, m.group(1), float(m.group(2)), tg))


def _number_text(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


class CampaignSettings:
    """Reading and editing the campaign-wide parts of a :class:`StratFile`.
    Each method edits the file's lines in place and re-reads the index."""

    def __init__(self, sf: "StratFile"):
        self.sf = sf

    @property
    def doc(self) -> TextDoc:
        return self.sf.doc

    def _index(self):
        return _settings_index(self.sf)

    # -- reading ---------------------------------------------------------
    def values(self) -> Dict[str, str]:
        head, _, _, _ = self._index()
        out = {}
        for k, i in head.items():
            t = strip_comment(self.doc.lines[i])
            out[k] = t.split(None, 1)[1].strip() if len(t.split()) > 1 else ""
        return out

    def flags(self) -> Dict[str, bool]:
        _, flags, _, _ = self._index()
        return {f: f in flags for f in FLAGS}

    def rosters(self) -> Dict[str, List[str]]:
        return {k: list(self.sf.lists.get(k, [])) for k in ROSTERS}

    def faction_fields(self, name: str) -> Dict[str, str]:
        f = self.sf.faction(name)
        if f is None:
            raise KeyError(name)
        out = {"ai": f.ai}
        for i in range(f.start + 1, f.stop):
            w = strip_comment(self.doc.lines[i]).split()
            if not w:
                continue
            if w[0] in ("settlement", "character"):
                break
            if w[0] in ("ai_label", "denari", "denari_kings_purse"):
                out[w[0]] = w[1] if len(w) > 1 else ""
        return out

    def standings(self) -> Dict[Tuple[str, str], float]:
        _, _, _, diplo = self._index()
        out = {}
        for d in diplo:
            if d.kind == "standing":
                for t in d.targets:
                    out[(d.faction, t)] = d.value
        return out

    def relations(self) -> Dict[Tuple[str, str], str]:
        _, _, _, diplo = self._index()
        out = {}
        for d in diplo:
            if d.kind in RELATIONS:
                for t in d.targets:
                    out[(d.faction, t)] = d.kind
        return out

    # -- editing ---------------------------------------------------------
    def set_value(self, key: str, value: str) -> None:
        if key not in HEADER_VALUES:
            raise KeyError(key)
        head, flags, rosters, _ = self._index()
        if key in head:
            i = head[key]
            line = self.doc.lines[i]
            m = re.match(r"(\s*" + key + r"\s+)([^;]*?)(\s*(;.*)?)$", line)
            self.doc.set(i, (m.group(1) + value + (m.group(3) or "")) if m else f"{key}\t{value}")
        elif key in MULTIPLIERS:
            # twex: the engines read these in a fixed place: after the last multiplier already
            # there, else after end_date (REX) or timescale / turns_per_year / seasons (M2EX)
            order = MULTIPLIERS if any(k in head for k in MULTIPLIERS) else (
                ("end_date",) if self.sf.game == "rex" else ("timescale", "turns_per_year", "seasons"))
            stop = self.sf.factions[0].start if self.sf.factions else len(self.doc.lines)
            found = [i for i in range(stop) if strip_comment(self.doc.lines[i]).split()[:1] in [[k] for k in order]]
            if not found:
                raise KeyError(f"no {' or '.join(order)} line to put {key} after")
            self.doc.insert(max(found) + 1, [f"{key}\t{value}"])
        else:
            anchors = [head[k] for k in head] + [flags[k] for k in flags] + [b[1] for b in rosters.values()]
            at = max(anchors) + 1 if anchors else 1
            self.doc.insert(at, [f"{key}\t{value}"])
        self.sf.parse()

    def set_flag(self, flag: str, on: bool) -> None:
        if flag not in FLAGS:
            raise KeyError(flag)
        head, flags, rosters, _ = self._index()
        if on and flag not in flags:
            anchors = [flags[k] for k in flags] or [head[k] for k in head] or [b[1] for b in rosters.values()]
            at = max(anchors) + 1 if anchors else 1
            self.doc.insert(at, [flag])
        elif not on and flag in flags:
            self.doc.delete(flags[flag], flags[flag] + 1)
        self.sf.parse()

    def set_roster(self, name: str, factions: List[str]) -> None:
        if name not in ROSTERS:
            raise KeyError(name)
        _, _, rosters, _ = self._index()
        body = [f"\t{f}" for f in factions]
        if name in rosters:
            a, b = rosters[name]
            self.doc.replace_span(a + 1, b, body)
        else:
            after = max([r[1] for r in rosters.values()] + [0]) + 1 if rosters else 1
            self.doc.insert(after, [name] + body + ["end"])
        self.sf.parse()

    def set_faction_field(self, name: str, key: str, value: str) -> None:
        f = self.sf.faction(name)
        if f is None:
            raise KeyError(name)
        if key == "ai":
            line = self.doc.lines[f.start]
            m = re.match(r"(\s*faction\s+[^,]+,)(\s*)([^;]*?)(\s*(;.*)?)$", line)
            self.doc.set(f.start, m.group(1) + (m.group(2) or " ") + value + (m.group(4) or "")
                         if m else f"faction\t{name}, {value}")
            self.sf.parse()
            return
        for i in range(f.start + 1, f.stop):
            w = strip_comment(self.doc.lines[i]).split()
            if not w:
                continue
            if w[0] in ("settlement", "character"):
                break
            if w[0] == key:
                line = self.doc.lines[i]
                self.doc.set(i, re.sub(r"^(\s*" + key + r"\s+)\S+", lambda m: m.group(1) + value, line))
                self.sf.parse()
                return
        self.doc.insert(f.header_end, [f"{key}\t{value}"])
        self.sf.parse()

    def _drop_target(self, faction: str, target: str, kinds) -> None:
        """Take ``target`` off every line of ``faction`` of the given kinds."""
        _, _, _, diplo = self._index()
        for d in sorted(diplo, key=lambda d: -d.line):
            if d.faction != faction or d.kind not in kinds or target not in d.targets:
                continue
            rest = [t for t in d.targets if t != target]
            if not rest:
                self.doc.delete(d.line, d.line + 1)
            else:
                line = self.doc.lines[d.line]
                comment = line[line.find(";"):] if ";" in line else ""
                if d.kind == "standing":
                    new = f"faction_standings\t{faction},\t{d.value:.2f}\t{', '.join(rest)}"
                elif d.kind in NUMBERS:                               # twex: REX
                    new = f"{NUMBERS[d.kind]}\t{faction},\t{_number_text(d.value)}\t{', '.join(rest)}"
                else:
                    new = f"faction_relationships\t{faction},\t{d.kind}\t{', '.join(rest)}"
                self.doc.set(d.line, new + (" " + comment if comment else ""))
        self.sf.parse()

    def _append_diplomacy(self, kind: str, new_line: str, faction: str) -> None:
        _, _, _, diplo = self._index()
        # twex: lines group by the word they start with, so REX's two kinds stay apart
        def word(k: str) -> str:
            return "faction_standings" if k == "standing" else NUMBERS.get(k, "faction_relationships")
        same = [d.line for d in diplo if word(d.kind) == word(kind)]
        mine = [d.line for d in diplo if d.faction == faction and word(d.kind) == word(kind)]
        if mine:
            at = max(mine) + 1
        elif same:
            at = max(same) + 1
        elif self.sf.diplomacy_line is not None:
            at = self.sf.diplomacy_line
        else:
            at = len(self.doc.lines)
            # before a trailing script line, if there is one
            for i in range(len(self.doc.lines) - 1, -1, -1):
                if strip_comment(self.doc.lines[i]).split()[:1] == ["script"]:
                    at = i
                    break
        self.doc.insert(at, [new_line])
        self.sf.parse()

    def set_standing(self, faction: str, target: str, value: Optional[float]) -> None:
        """How ``faction`` regards ``target`` (-1..1), or None to drop it."""
        self._only("m2ex", "faction_standings")
        self._drop_target(faction, target, ("standing",))
        if value is not None:
            v = max(-1.0, min(1.0, float(value)))
            self._append_diplomacy("standing", f"faction_standings\t{faction},\t{v:.2f}\t{target}", faction)

    def set_relation(self, faction: str, target: str, kind: Optional[str]) -> None:
        """at_war_with, allied_to, or None (neutral)."""
        if kind is not None and kind not in RELATIONS:
            raise KeyError(kind)
        self._only("m2ex", "at_war_with and allied_to")
        self._drop_target(faction, target, RELATIONS)
        if kind is None:
            return
        _, _, _, diplo = self._index()
        line = next((d for d in diplo if d.faction == faction and d.kind == kind), None)
        if line is not None:
            text = self.doc.lines[line.line]
            comment = text[text.find(";"):] if ";" in text else ""
            new = f"faction_relationships\t{faction},\t{kind}\t{', '.join(line.targets + [target])}"
            self.doc.set(line.line, new + (" " + comment if comment else ""))
            self.sf.parse()
        else:
            self._append_diplomacy(kind, f"faction_relationships\t{faction},\t{kind}\t{target}", faction)

    # twex: REX's numeric diplomacy -----------------------------------------
    def _only(self, game: str, what: str) -> None:
        if self.sf.game != game:
            raise ValueError(f"{what} belongs to {game.upper()} files; this descr_strat.txt is for "
                             f"{self.sf.game.upper()}")

    def numbers(self, kind: str = "relationship") -> Dict[Tuple[str, str], float]:
        """REX: the numbers on faction_relationships (kind "relationship"; 600 is war) or
        core_attitudes (kind "core_attitude") lines, by (faction, target)."""
        if kind not in NUMBERS:
            raise KeyError(kind)
        _, _, _, diplo = self._index()
        return {(d.faction, t): d.value for d in diplo if d.kind == kind for t in d.targets}

    def set_number(self, kind: str, faction: str, target: str, value: Optional[float]) -> None:
        """REX: set one of those numbers, or drop it with None. The target joins a line of
        this faction that already has the value, else gets a line of its own."""
        if kind not in NUMBERS:
            raise KeyError(kind)
        self._only("rex", NUMBERS[kind] + " numbers")
        self._drop_target(faction, target, (kind,))
        if value is None:
            return
        _, _, _, diplo = self._index()
        line = next((d for d in diplo if d.faction == faction and d.kind == kind and d.value == float(value)), None)
        if line is not None:
            text = self.doc.lines[line.line]
            comment = text[text.find(";"):] if ";" in text else ""
            new = f"{NUMBERS[kind]}\t{faction},\t{_number_text(value)}\t{', '.join(line.targets + [target])}"
            self.doc.set(line.line, new + (" " + comment if comment else ""))
            self.sf.parse()
        else:
            self._append_diplomacy(kind, f"{NUMBERS[kind]}\t{faction},\t{_number_text(value)}\t{target}", faction)


# ---------------------------------------------------------------------------
# characters and factions in the campaign

CHARACTER_KINDS = ("named character", "general", "admiral", "spy", "assassin", "diplomat",
                   "merchant", "priest", "princess", "heretic", "witch", "inquisitor")


@dataclass
class CharacterSpec:
    name: str
    kind: str = "named character"
    gender: str = "male"                            # twex: "" on REX, whose lines have none
    blank_before_x: bool = False                    # twex: REX's empty field between age and x
    sub_faction: str = ""                           # twex: "character sub_faction x, Name, ..."
    role: str = ""                                  # leader, heir or ""
    age: int = 30
    x: int = 0
    y: int = 0
    extras: List[str] = field(default_factory=list)            # portrait ..., label ..., and so on
    traits: List[Tuple[str, int]] = field(default_factory=list)
    ancillaries: List[str] = field(default_factory=list)
    units: List[Tuple[str, int, int, int]] = field(default_factory=list)   # type, exp, armour, weapon
    kept: List[str] = field(default_factory=list)              # comment lines carried along

    def lines(self) -> List[str]:
        head = ([f"sub_faction {self.sub_faction}"] if self.sub_faction else []) + \
               [self.name, self.kind] + ([self.gender] if self.gender else []) + \
               ([self.role] if self.role else []) + [f"age {self.age}"] + \
               ([""] if self.blank_before_x else []) + [f"x {self.x}", f"y {self.y}"] + self.extras
        out = ["character\t" + ", ".join(head)]
        if self.traits:
            out.append("traits " + ", ".join(f"{t} {lvl}" for t, lvl in self.traits))
        if self.ancillaries:
            out.append("ancillaries " + ", ".join(self.ancillaries))
        out += self.kept
        if self.units:
            out.append("army")
            for u, e, a, w in self.units:
                out.append(f"unit\t\t{u}\t\texp {e} armour {a} weapon_lvl {w}")
        return out


def character_spec(sf: "StratFile", ch: Character) -> CharacterSpec:
    lines = sf.doc.lines
    head = strip_comment(lines[ch.line])
    fields = [f.strip() for f in head.split(None, 1)[1].split(",")]
    sub_faction = ""
    if fields and fields[0].startswith("sub_faction") and len(fields) > 1:        # twex
        sub_faction = fields.pop(0).split(None, 1)[1] if " " in fields[0] else ""
    spec = CharacterSpec(fields[0] if fields else ch.name, x=ch.x, y=ch.y, sub_faction=sub_faction)
    rest = fields[1:]
    if rest:
        spec.kind = rest.pop(0)
    if rest and rest[0] in ("male", "female"):
        spec.gender = rest.pop(0)
    else:
        spec.gender = ""                             # twex: none on the line, none written back
    spec.blank_before_x = "" in rest                 # twex
    for f in rest:
        w = f.split()
        if not w:
            continue
        if f in ("leader", "heir"):
            spec.role = f
        elif w[0] == "age" and len(w) > 1 and w[1].isdigit():
            spec.age = int(w[1])
        elif w[0] in ("x", "y") and len(w) > 1:
            pass
        else:
            spec.extras.append(f)
    spec.traits = [(t, lvl) for _, t, lvl in ch.traits]
    spec.ancillaries = [a for _, a in ch.ancillaries]
    for i in range(ch.line + 1, ch.stop):
        t = strip_comment(lines[i])
        if t.split()[:1] == ["unit"]:
            m = re.search(r"exp\s+(-?\d+)\s+armour\s+(-?\d+)\s+weapon_lvl\s+(-?\d+)", t)
            e, a, w = (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (0, 0, 0)
            spec.units.append((unit_name(t), e, a, w))
        elif not t and lines[i].strip():
            spec.kept.append(lines[i])               # a comment line inside the block
    return spec


def replace_character(sf: "StratFile", ch: Character, spec: CharacterSpec) -> None:
    sf.doc.replace_span(ch.line, ch.stop, spec.lines())
    sf.parse()


def add_character(sf: "StratFile", faction: str, spec: CharacterSpec) -> None:
    """After the faction's last character (before its family records)."""
    f = sf.faction(faction)
    if f is None:
        raise KeyError(faction)
    if f.characters:
        at = f.characters[-1].stop
    else:
        at = f.stop
        for i in range(f.start, f.stop):
            if strip_comment(sf.doc.lines[i]).split()[:1] in (["character_record"], ["relative"]):
                at = i
                break
    sf.doc.insert(at, [""] + spec.lines())
    sf.parse()


def remove_character(sf: "StratFile", ch: Character) -> None:
    start = ch.line
    if start > 0 and not sf.doc.lines[start - 1].strip():
        start -= 1
    sf.doc.delete(start, ch.stop)
    sf.parse()


def add_faction(sf: "StratFile", name: str, ai: str = "balanced smith", denari: int = 10000,
                roster: str = "playable") -> None:
    """A new, empty faction section after the last one, and its place in a
    roster list. Settlements and characters are added afterwards."""
    if sf.faction(name):
        raise ValueError(f"{name} is already in this campaign")
    at = sf.factions[-1].stop if sf.factions else (
        sf.diplomacy_line if sf.diplomacy_line is not None else len(sf.doc.lines))
    # twex: ai_label and denari_kings_purse are M2EX lines
    if sf.game == "rex":
        sf.doc.insert(at, ["", f"faction\t{name}, {ai}", f"denari\t{denari}"])
    else:
        sf.doc.insert(at, ["", f"faction\t{name}, {ai}", "ai_label default", f"denari\t{denari}",
                           "denari_kings_purse\t0"])
    sf.parse()
    if roster:
        cs = CampaignSettings(sf)
        r = cs.rosters()
        if name not in r.get(roster, []):
            cs.set_roster(roster, r.get(roster, []) + [name])


def remove_faction(sf: "StratFile", name: str, heir: Optional[str] = None) -> List[str]:
    """Take a faction out of the campaign: its settlements go to ``heir``
    (or are removed when there is none), its section with its characters
    goes, and so do its roster entries and diplomacy. Returns what was done."""
    f = sf.faction(name)
    if f is None:
        raise KeyError(name)
    done = []
    regions = [s.region for s in f.settlements]
    if heir:
        for r in regions:
            sf.set_owner(r, heir)
        if regions:
            done.append(f"{len(regions)} settlement(s) passed to {heir}")
    elif regions:
        done.append(f"{len(regions)} settlement(s) removed with it: {', '.join(regions[:8])}")
    f = sf.faction(name)
    start = f.start
    while start > 0 and not sf.doc.lines[start - 1].strip():
        start -= 1
    sf.doc.delete(start, f.stop)
    sf.parse()
    cs = CampaignSettings(sf)
    for r, members in cs.rosters().items():
        if name in members:
            cs.set_roster(r, [m for m in members if m != name])
    # diplomacy: its own lines go; it comes off every other line
    _, _, _, diplo = _settings_index(sf)
    for d in sorted(diplo, key=lambda d: -d.line):
        if d.faction == name:
            sf.doc.delete(d.line, d.line + 1)
    sf.parse()
    for other in [x.name for x in sf.factions]:
        cs._drop_target(other, name, ("standing",) + RELATIONS + tuple(NUMBERS))    # twex: REX kinds
    done.append(f"{len(f.characters)} character(s), roster entries and diplomacy removed")
    return done
