"""The battle AI's formations: descr_formations_ai.txt (both games).

Read the way the engines' GROUP_FORMATION_PARSER reads it (src/game and
src/game_rtw group_formation_parser.cpp, read and rewritten here), so the
reader finds what the engine would refuse. One thing matters most: when a
formation has an error the engine stops reading the file there, and every
formation after it is never loaded. A typo near the top can quietly take
most of the AI's formations away.

Formations are how the battle AI differs by faction: supported_factions
limits a formation to the factions named, so a faction can be given its
own battle lines. The edits here (supported factions, priority, purposes,
copy, remove) change only the lines they concern.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc

FILE = "descr_formations_ai.txt"
MAX_SPANNED_BLOCKS = 16

PURPOSES = {
    "m2ex": ("attack", "defend", "crossing_block", "crossing_defend", "crossing_assault_force",
             "crossing_assault_cover", "crossing_assault_buffer", "breach_defense_force", "wall_assault_force",
             "standard_siege_attacker_deployment", "standard_ambush_defender_deployment", "hiding", "anti_cavalry",
             "anti_infantry", "settlement", "artillery", "plaza", "street"),
    "rex": ("attack", "defend", "pursue", "crossing_block", "crossing_defend", "crossing_assault_force",
            "crossing_assault_cover", "march", "gate_assault_force", "gate_assault_cover", "bombardment",
            "breach_defense_force", "breach_defense_cover", "wall_assault_force",
            "standard_siege_attacker_deployment", "standard_ambush_defender_deployment",
            "alternate_ambush_defender_deployment"),
}
UNIT_CLASSES = ("light", "heavy", "spearmen", "skirmish", "missile")
UNIT_CATEGORIES = {"m2ex": ("monster", "infantry", "cavalry", "siege", "non_combatant", "ship", "handler"),
                   "rex": ("infantry", "cavalry", "siege", "non_combatant", "ship", "handler")}
SPECIAL_TYPES = {"m2ex": ("any", "general_unit", "phalanx", "non_phalanx_spear", "shield_wall", "chanting_screeching",
                          "ranged_missile_infantry", "elephants", "light_pilum_infantry", "heavy_pilum_infantry",
                          "spearmen_pilum_infantry", "carrying_siege_engine", "swimming"),
                 "rex": ("any", "general_unit", "phalanx", "non_phalanx_spear", "shield_wall", "chanting_screeching",
                         "ranged_missile_infantry", "elephants", "heavy_chariots", "light_pilum_infantry",
                         "heavy_pilum_infantry", "spearmen_pilum_infantry", "carrying_siege_engine", "swimming")}
UNIT_FORMATIONS = {"m2ex": ("horde", "column", "square", "square_hollow", "wedge", "phalanx", "schiltrom", "shield_wall"),
                   "rex": ("horde", "column", "square", "square_hollow", "wedge", "testudo", "phalanx", "schiltrom",
                           "shield_wall")}
ENGINE_CLASSES = {"m2ex": ("catapult", "onager", "trebuchet", "heavy_onager", "ballista", "scorpion", "bombard",
                           "grand_bombard", "huge_bombard", "culverin", "basilisk", "cannon", "mortar", "serpentine",
                           "rocket_launcher", "ribault", "monster_ribault", "tower", "ram", "ladder", "sap_point",
                           "holy_cart", "mangonel"),
                  "rex": ("onager", "heavy_onager", "catapult", "trebuchet", "ballista", "repeating_ballista",
                          "scorpion", "tower", "ram", "ladder", "sap_point")}
MELEE_STATES = ("hold_fire", "engage_at_will", "hold_fire_and_engage_at_will", "defend", "hold_fire_and_defend",
                "fire_at_will", "fire_at_will_and_engage_at_will", "fire_at_will_and_defend", "skirmish",
                "hold_fire_and_skirmish", "engage_at_will_and_skirmish", "hold_fire_and_engage_at_will_and_skirmish",
                "defend_and_skirmish", "hold_fire_and_defend_and_skirmish", "fire_at_will_and_skirmish",
                "fire_at_will_and_engage_at_will_and_skirmish", "fire_at_will_and_defend_and_skirmish")


@dataclass
class Block:
    index: int
    line: int
    dummy: bool = False
    min_units: Optional[int] = None
    max_units: Optional[int] = None
    unit_types: List[Tuple[str, float]] = field(default_factory=list)
    formation: str = ""
    block_formation: str = ""
    position: str = ""           # normalised, relative, spans, spacer


@dataclass
class Formation:
    name: str
    line: int                    # begin_formation
    end_line: int = 0            # end_formation (0 when the engine never reached it)
    purposes: List[str] = field(default_factory=list)
    ai_priority: float = 1.0
    supported_factions: Optional[List[str]] = None       # None: every faction
    general_order: str = ""
    blocks: List[Block] = field(default_factory=list)
    loaded: bool = True

    def summary(self) -> dict:
        return {"name": self.name, "line": self.line, "purposes": self.purposes, "ai_priority": self.ai_priority,
                "factions": self.supported_factions or "all", "blocks": len(self.blocks),
                "units": [(t, p) for b in self.blocks for t, p in b.unit_types][:12], "loaded": self.loaded}


@dataclass
class FormationsFile:
    formations: List[Formation] = field(default_factory=list)
    problems: List[dict] = field(default_factory=list)      # {line, message, severity}
    stopped_at: Optional[int] = None                         # the line where the engine stops reading
    doc: Optional[TextDoc] = field(default=None, repr=False)

    def get(self, name: str) -> Optional[Formation]:
        for f in self.formations:
            if f.name == name:
                return f
        return None

    def names(self, loaded_only: bool = True) -> List[str]:
        return [f.name for f in self.formations if f.loaded or not loaded_only]


class _Stop(Exception):
    pass


class _Cursor:
    def __init__(self, lines, last_line):
        self.lines, self.pos, self.last = lines, 0, last_line

    def cur(self):
        return self.lines[self.pos] if self.pos < len(self.lines) else (self.last, [])

    def adv(self):
        self.pos += 1


def _words(line: str) -> List[str]:
    return [w for w in re.split(r"[\s,]+", line.split(";")[0]) if w]


def _num(w: str) -> bool:
    return re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", w) is not None


def parse(doc: TextDoc, game: str = "m2ex", factions: Optional[set] = None,
          voices: Optional[set] = None) -> FormationsFile:
    """factions: the names in descr_sm_factions.txt, to check supported_factions as the engine does."""
    out = FormationsFile(doc=doc)
    lines = [(i + 1, _words(t)) for i, t in enumerate(doc.lines)]
    lines = [(n, w) for n, w in lines if w]
    cu = _Cursor(lines, len(doc.lines))
    cur = cu.cur

    def problem(line, msg, severity="error"):
        out.problems.append({"line": line, "message": msg, "severity": severity})

    def stop(line, msg):
        problem(line, msg + " - the engine stops reading the file here; no formation from here on is loaded",
                "error")
        out.stopped_at = line
        raise _Stop()

    purposes = PURPOSES[game]
    try:
        while cu.pos < len(lines):
            n, w = cur()
            if w[0] != "begin_formation":
                if out.formations or w[0] not in ("end_formation",):
                    # the engine ends quietly when the next formation doesn't start where it expects one
                    problem(n, f"expected begin_formation, found {w[0]!r}: the engine stops reading here, quietly",
                            "error" if any(x[1] and x[1][0] == "begin_formation" for x in lines[cu.pos:]) else "warning")
                    out.stopped_at = n
                break
            if len(w) < 2:
                stop(n, "begin_formation needs a name")
            f = Formation(w[1], n)
            out.formations.append(f)
            cu.adv()
            n, w = cur()
            if w and w[0] == "general_order":
                if voices is not None and (len(w) < 2 or w[1] not in voices):
                    stop(n, f"unknown general_order voice {w[1] if len(w) > 1 else ''!r}")
                f.general_order = w[1] if len(w) > 1 else ""
                cu.adv()
            while True:
                n, w = cur()
                if w and w[0] in purposes:
                    f.purposes.append(w[0])
                    cu.adv()
                else:
                    break
            n, w = cur()
            if w and w[0] in PURPOSES["m2ex" if game == "rex" else "rex"] and w[0] not in purposes:
                problem(n, f"{w[0]!r} is a formation purpose in the other game only, not in "
                           f"{'Medieval II' if game == 'm2ex' else 'Rome'}", "error")
            if w and w[0] == "ai_priority":
                f.ai_priority = float(w[1]) if len(w) > 1 and _num(w[1]) else 0.0
                cu.adv()
            n, w = cur()
            if w and w[0] == "supported_factions":
                f.supported_factions = []
                for name in w[1:]:
                    if factions is not None and name not in factions:
                        stop(n, f"supported_factions names {name!r}, which descr_sm_factions.txt lacks")
                    f.supported_factions.append(name)
                cu.adv()
            spec = None
            k = 0
            while True:
                n, w = cur()
                if not w or w[0] not in ("begin_block", "begin_dummy_block"):
                    break
                b, ptype = _block(cu, w, n, k, game, problem, stop)
                if k and ptype != spec:
                    stop(n, "every block's position must be given the same way (all normalised_pos, or "
                            "all block_relative_pos and dummy blocks)")
                spec = ptype
                f.blocks.append(b)
                k += 1
            n, w = cur()
            if w and w[0] == "main_line":
                if game == "rex":
                    problem(n, "main_line is Medieval II only; Rome stops at it", "error")
                cu.adv()
            n, w = cur()
            if not f.blocks:
                problem(n, f"{f.name}: at least one block is required", "error")
            if not w or w[0] != "end_formation":
                stop(n, f"{f.name}: expected end_formation, found {w[0] if w else 'the end of the file'!r}")
            f.end_line = n
            cu.adv()
    except _Stop:
        pass
    if out.stopped_at:
        for f in out.formations:
            if f.end_line == 0 or f.line >= out.stopped_at:
                f.loaded = False
    if not any(f.loaded for f in out.formations):
        problem(1, "no formation loads: the battle AI has none", "error")
    seen = {}
    for f in out.formations:
        if f.name in seen and f.loaded:
            problem(f.line, f"{f.name} again (first on line {seen[f.name]}): the engine uses the first", "warning")
        seen.setdefault(f.name, f.line)
    return out


def _block(cu: _Cursor, w, n, k, game, problem, stop):
    """One block, as parse_formation_block. Returns (Block, position type)."""
    c, adv = cu.cur, cu.adv

    dummy = w[0] == "begin_dummy_block"
    idx = int(w[1]) if len(w) > 1 and re.fullmatch(r"\d+", w[1]) else -1
    b = Block(idx, n, dummy)
    if idx != k:
        stop(n, f"blocks must be numbered from 0 in order: expected {k}, found {w[1] if len(w) > 1 else ''!r}")
    adv()
    if dummy:
        ln, ww = c()
        if ww and ww[0] == "spans":
            if len(ww) - 1 > MAX_SPANNED_BLOCKS:
                stop(ln, f"a dummy block spans at most {MAX_SPANNED_BLOCKS} blocks")
            b.position = "spans"
        elif ww and ww[0] == "spacer":
            b.position = "spacer"
        else:
            stop(ln, "a dummy block needs spans or spacer")
        adv()
        ln, ww = c()
        if not ww or ww[0] != "end_dummy_block":
            stop(ln, "a dummy block ends with end_dummy_block")
        adv()
        return b, "relative"
    for key in ("min_units", "max_units"):
        ln, ww = c()
        if ww and ww[0] == key:
            v = int(ww[1]) if len(ww) > 1 and re.fullmatch(r"\d+", ww[1]) else 0
            setattr(b, key, v)
            adv()
    ln, ww = c()
    if ww and ww[0] == "not_general":
        adv()
    found = False
    while True:
        ln, ww = c()
        if not ww or ww[0] != "unit_type":
            break
        found = True
        rest = ww[1:]
        if rest and rest[0] in SPECIAL_TYPES[game]:
            if rest[0] == "carrying_siege_engine" and len(rest) > 2:
                if rest[1] not in ENGINE_CLASSES[game]:
                    problem(ln, f"unknown siege engine class {rest[1]!r}", "error")
                b.unit_types.append((f"carrying_siege_engine {rest[1]}", float(rest[2]) if _num(rest[2]) else 0.0))
            else:
                b.unit_types.append((rest[0], float(rest[1]) if len(rest) > 1 and _num(rest[1]) else 0.0))
                if len(rest) < 2 or not _num(rest[1]):
                    problem(ln, f"unit_type {rest[0]} needs a priority number (read as 0)", "warning")
        elif rest and rest[0] in SPECIAL_TYPES["m2ex" if game == "rex" else "rex"]:
            problem(ln, f"{rest[0]!r} is a unit type in the other game only", "error")
        else:
            words = list(rest)
            cls = words.pop(0) if words and words[0] in UNIT_CLASSES else ""
            cat = words.pop(0) if words and words[0] in UNIT_CATEGORIES[game] else ""
            pri = words[0] if words else ""
            if not cls and not cat:
                problem(ln, f"unit_type {' '.join(rest)!r}: neither a unit class ({', '.join(UNIT_CLASSES)}) nor a "
                            f"category ({', '.join(UNIT_CATEGORIES[game])}): a preference no unit can match", "error")
            elif not _num(pri):
                problem(ln, f"unit_type {' '.join(rest)!r}: {pri or 'nothing'!r} where the priority number "
                            "should be (read as 0)", "error")
            b.unit_types.append((" ".join(x for x in (cls, cat) if x), float(pri) if _num(pri) else 0.0))
        adv()
    if not found:
        stop(ln, f"block {k}: at least one unit_type is required")
    ln, ww = c()
    if ww and ww[0] == "default_melee_state":
        if len(ww) < 2 or ww[1] not in MELEE_STATES:
            problem(ln, f"unknown default_melee_state {ww[1] if len(ww) > 1 else ''!r}", "error")
        adv()
    ln, ww = c()
    if ww and ww[0] == "unit_formation":
        if len(ww) < 2 or ww[1] not in UNIT_FORMATIONS[game]:
            stop(ln, f"unknown unit_formation {ww[1] if len(ww) > 1 else ''!r} (this game has "
                     f"{', '.join(UNIT_FORMATIONS[game])})")
        b.formation = ww[1]
        adv()
    ln, ww = c()
    if ww and ww[0] == "unit_density":
        if len(ww) < 2 or ww[1] not in ("close", "loose"):
            stop(ln, "unit_density is close or loose")
        adv()
    for key in ("min_unit_width", "max_unit_width"):
        ln, ww = c()
        if ww and ww[0] == key:
            adv()
    ln, ww = c()
    if not ww or ww[0] != "block_formation":
        stop(ln, f"block {k}: expected block_formation")
    if len(ww) < 2 or ww[1] not in ("square", "column", "line"):
        stop(ln, "block_formation is square, column or line")
    b.block_formation = ww[1]
    adv()
    ln, ww = c()
    if ww and ww[0] == "normalised_pos":
        nums = [float(x) if _num(x) else 0.0 for x in ww[1:3]] + [0.0, 0.0]
        if not all(0.0 <= x <= 1.0 for x in nums[:2]):
            stop(ln, "a normalised position is 0.0 to 1.0")
        b.position = "normalised"
        adv()
        ln, ww = c()
        if not ww or ww[0] != "normalised_rot":
            stop(ln, "normalised_pos must be followed by normalised_rot")
        rot = float(ww[1]) if len(ww) > 1 and _num(ww[1]) else 0.0
        if not 0.0 <= rot < 360.0:
            stop(ln, "a normalised rotation is 0 to under 360 degrees")
        adv()
        ptype = "normalised"
    elif ww and ww[0] == "block_relative_pos":
        rel = int(ww[1]) if len(ww) > 1 and re.fullmatch(r"\d+", ww[1]) else 0
        if rel > k:
            stop(ln, f"block {k} is placed relative to block {rel}, which comes later")
        if game == "rex" and len(ww) > 4:
            problem(ln, "Rome reads no rotation on block_relative_pos; the fourth number is ignored", "warning")
        b.position = "relative"
        adv()
        ptype = "relative"
    else:
        stop(ln, f"block {k}: expected normalised_pos or block_relative_pos")
    for key, msg in (("inter_unit_spacing", "expected inter_unit_spacing"), ("priority", "expected priority"),
                     ("end_block", "a block ends with end_block")):
        ln, ww = c()
        if not ww or ww[0] != key:
            stop(ln, f"block {k}: {msg}")
        adv()
    return b, ptype


def read(path, game: str = "m2ex", factions: Optional[set] = None, voices: Optional[set] = None) -> FormationsFile:
    return parse(TextDoc.read(path), game, factions, voices)


# -- edits: line changes inside one formation ------------------------------------------------
def _span(ff: FormationsFile, name: str) -> Formation:
    f = ff.get(name)
    if f is None:
        raise ValueError(f"no formation called {name}")
    if not f.end_line:
        raise ValueError(f"{name} doesn't end where the engine can read it; fix the file first")
    return f


def _header_lines(doc: TextDoc, f: Formation) -> Dict[str, int]:
    """Line index (0-based) of each header line in a formation, and of its first block."""
    out = {}
    for i in range(f.line, f.end_line - 1):
        w = _words(doc.lines[i])
        if not w:
            continue
        if w[0] in ("begin_block", "begin_dummy_block"):
            out.setdefault("first_block", i)
            break
        out.setdefault(w[0], i)
    return out


def _indent(doc: TextDoc, f: Formation) -> str:
    for i in range(f.line, f.end_line - 1):
        if doc.lines[i].strip():
            return re.match(r"\s*", doc.lines[i]).group(0)
    return "    "


def set_header(ff: FormationsFile, name: str, key: str, value) -> str:
    """supported_factions (a list, or None for all), ai_priority (a number) or purposes (a list)."""
    doc = ff.doc
    f = _span(ff, name)
    h = _header_lines(doc, f)
    ind = _indent(doc, f)
    if key == "supported_factions":
        if value is None or value == "all":
            if "supported_factions" in h:
                doc.delete(h["supported_factions"], h["supported_factions"] + 1)
            return f"{name}: every faction may use it"
        names = [str(v) for v in value]
        line = f"{ind}supported_factions\t" + " ".join(names)
        if "supported_factions" in h:
            doc.set(h["supported_factions"], line)
        else:
            doc.insert(h.get("first_block", f.end_line - 1), [line])
        return f"{name}: only {', '.join(names)}"
    if key == "ai_priority":
        line = f"{ind}ai_priority\t{float(value):g}"
        if "ai_priority" in h:
            doc.set(h["ai_priority"], line)
        else:
            doc.insert(h.get("supported_factions", h.get("first_block", f.end_line - 1)), [line])
        return f"{name}: ai_priority {float(value):g}"
    if key == "purposes":
        for i in sorted((i for k, i in h.items() if k in sum(PURPOSES.values(), ())), reverse=True):
            doc.delete(i, i + 1)
        h = _header_lines(doc, f)
        at = h["general_order"] + 1 if "general_order" in h else f.line
        doc.insert(at, [f"{ind}{p}" for p in value])
        return f"{name}: purposes {', '.join(value)}"
    raise ValueError("a formation's header settings are supported_factions, ai_priority and purposes")


def copy_formation(ff: FormationsFile, name: str, new_name: str) -> str:
    doc = ff.doc
    f = _span(ff, name)
    if ff.get(new_name):
        raise ValueError(f"there is already a formation called {new_name}")
    if not re.fullmatch(r"\w+", new_name):
        raise ValueError("a formation name is one word")
    body = list(doc.lines[f.line - 1:f.end_line])
    body[0] = re.sub(r"(begin_formation\s+)\S+", lambda m: m.group(1) + new_name, body[0], count=1)
    doc.insert(f.end_line, [""] + body)
    return f"{new_name}: a copy of {name}, after it"


def remove_formation(ff: FormationsFile, name: str) -> str:
    f = _span(ff, name)
    ff.doc.delete(f.line - 1, f.end_line)
    return f"{name}: removed"


def edit(path_or_doc, ops: List[dict], game: str = "m2ex", factions: Optional[set] = None) -> Tuple[bytes, List[str]]:
    """Apply ops in order, re-reading the file between them. ops: {"op": "factions", "formation", "factions": [..]
    or null}, {"op": "priority", "formation", "value"}, {"op": "purposes", "formation", "purposes": [..]},
    {"op": "copy", "formation", "name"}, {"op": "remove", "formation"}."""
    doc = path_or_doc if isinstance(path_or_doc, TextDoc) else TextDoc.read(path_or_doc)
    doc = doc.copy()
    said = []
    for op in ops:
        ff = parse(doc, game, factions)
        kind = op.get("op")
        fname = op.get("formation")
        if kind == "factions":
            said.append(set_header(ff, fname, "supported_factions", op.get("factions")))
        elif kind == "priority":
            said.append(set_header(ff, fname, "ai_priority", op["value"]))
        elif kind == "purposes":
            bad = [p for p in op["purposes"] if p not in PURPOSES[game]]
            if bad:
                raise ValueError(f"not a purpose in this game: {', '.join(bad)}")
            said.append(set_header(ff, fname, "purposes", op["purposes"]))
        elif kind == "copy":
            said.append(copy_formation(ff, fname, op["name"]))
        elif kind == "remove":
            said.append(remove_formation(ff, fname))
        else:
            raise ValueError(f"no formation operation {kind!r} (factions, priority, purposes, copy, remove)")
    after = parse(doc, game, factions)
    if after.stopped_at and not parse(path_or_doc if isinstance(path_or_doc, TextDoc) else TextDoc.read(path_or_doc),
                                      game, factions).stopped_at:
        raise ValueError("the result would stop the engine reading the file: " + after.problems[-1]["message"])
    return doc.encode(), said
