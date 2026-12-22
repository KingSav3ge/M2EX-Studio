"""Campaign map character animations: descr_model_strat.txt and the clips its skeletons play.

A campaign map character (general, agent, admiral) is a strat model in
descr_model_strat.txt. TWEX reads that file the way the engine's model
database does (src/game/display/model_db.cpp, read for facts; no code is
copied): each entry starts ``type <name>``, then ``skeleton <type>
[<second type>]`` (required; ``skeleton_*`` lines after it are passed over),
an optional ``scale``, ``indiv_range`` (required), optional ``male``,
``female``, ``aged`` and ``ethnic_combination`` lines, texture lines, then its
models: ``model [<ethnicity|Default>,] <path>[, <range>, ..., max]`` lines (a
LOD set <path>_lod0.cas ... or _high/_med/_low/_lowest, or one <path>.cas) or
``model_flexi`` / ``model_flexi_m`` lines (a .cas and a range), and
``model_sprite`` / ``model_tri`` lines. A skeleton the battle skeleton file
doesn't give stops the whole database.

The skeleton is a type from the same descr_skeleton.txt the battles use. On
the map a character plays these slots (character_render.cpp,
character_locomotion.cpp, common_actions.cpp): standing (stand_a_idle and its
turns), being selected, walking (start, cycle, stop; also backwards), and the
agent and army actions. The engine needs ground travel in the walk clips: it
divides the path by their travel to count the cycles.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc
from . import skeleton as sk

FILE = "descr_model_strat.txt"

# slot word -> what the map uses it for; "need" marks the ones the engine counts on
STRAT_SLOTS: List[Tuple[str, str, bool]] = [
    ("default", "default pose (skinning)", True),
    ("stand_a_idle", "standing", True),
    ("stand_a_to_walk", "start walking", True),
    ("walk", "walking (its travel sets the pace)", True),
    ("walk_to_stand_a", "stop walking", True),
    ("stand_a_to_walk_backward", "start walking backwards", False),
    ("walk_backward", "walking backwards", False),
    ("walk_backward_to_stand_a", "stop walking backwards", False),
    ("stand_a_turn_90_cw_1", "turn right", False),
    ("stand_a_turn_90_ccw_1", "turn left", False),
    ("stand_a_turn_90_cw_2", "turn right, then selected", False),
    ("stand_a_turn_90_ccw_2", "turn left, then selected", False),
    ("stand_to_selected", "selected (start)", False),
    ("selected", "selected", False),
    ("selected_to_stand", "selected (end)", False),
    ("stand_to_ambush", "lying in ambush (start)", False),
    ("ambush", "lying in ambush", False),
    ("ambush_to_stand", "lying in ambush (end)", False),
    ("stand_to_no_mp", "out of movement (start)", False),
    ("no_mp", "out of movement", False),
    ("no_mp_to_stand", "out of movement (end)", False),
    ("stand_to_siege", "besieging (start)", False),
    ("siege_action", "besieging (every 10 seconds)", False),
    ("siege_idle", "besieging", False),
    ("siege_to_stand", "besieging (end)", False),
    ("stand_to_build_settlement", "building (start)", False),
    ("build_settlement", "building", False),
    ("build_settlement_to_stand", "building (end)", False),
    ("spy_stand_to_idle", "spy waiting (start)", False),
    ("spy_idle", "spy waiting", False),
    ("spy_idle_to_stand", "spy waiting (end)", False),
    ("assassinate", "assassination", False),
    ("sabotage", "sabotage", False),
    ("spying_action", "spying", False),
    ("conduct_diplomacy", "diplomacy", False),
    ("capture_settlement", "capturing a settlement", False),
    ("refuse", "refusing", False),
    ("victory", "victory", False),
    ("die_forward_1", "dying", False),
    ("stand_a_to_ready", "attack (start)", False),
    ("attack_right_high_1", "attack", False),
    ("ready_to_stand_a", "attack (end)", False),
]
# Rome's descr_skeleton.txt has its own words for these slots, and no default pose.
ROME_SLOTS = {"stand_a_idle": "stand", "stand_a_to_walk": "stand_to_walk", "walk_to_stand_a": "walk_to_stand",
              "stand_a_to_walk_backward": "stand_to_walk_backwards", "walk_backward": "walk_backwards",
              "walk_backward_to_stand_a": "walk_backwards_to_stand", "stand_a_turn_90_cw_1": "stand_turn_cw_1",
              "stand_a_turn_90_ccw_1": "stand_turn_ccw_1", "stand_a_turn_90_cw_2": "stand_turn_cw_2",
              "stand_a_turn_90_ccw_2": "stand_turn_ccw_2", "stand_a_to_ready": "stand_to_ready",
              "ready_to_stand_a": "ready_to_stand"}
NEEDED = [w for w, _d, need in STRAT_SLOTS if need]
WALK_SET = ("stand_a_to_walk", "walk", "walk_to_stand_a")


@dataclass
class ModelFile:
    line: int
    kind: str                     # model / model_flexi / model_flexi_m / shadow... / model_sprite / model_tri
    path: str
    name: str = "Default"         # ethnicity for model lines
    ranges: List[str] = field(default_factory=list)
    faction: str = ""             # Rome Remastered: model <faction>, <ethnicity> <path>
    no_variation: bool = False    # Rome Remastered: the model used when Unit Variation is off


@dataclass
class StratModel:
    name: str
    line: int
    skeletons: List[str] = field(default_factory=list)
    skeleton_line: Optional[int] = None
    scale: float = 1.0
    indiv_range: Optional[str] = None
    textures: List[Tuple[str, int]] = field(default_factory=list)
    models: List[ModelFile] = field(default_factory=list)
    issues: List[dict] = field(default_factory=list)


@dataclass
class StratFile:
    path: str
    models: List[StratModel] = field(default_factory=list)
    issues: List[dict] = field(default_factory=list)


def _phrases(code: str) -> List[str]:
    out, i = [], 0
    while True:
        ws = sk.words(code[i:])
        if not ws:
            return out
        k = i + ws[0][0]
        ph, end = sk.phrase_at(code, k)
        out.append(ph.strip())
        i = max(end, k + 1)


def _is_path(w: str) -> bool:
    return "/" in w or "\\" in w


def _model_line(rest: str) -> Tuple[str, str, str, List[str]]:
    """The part of a model line after the word model: (faction, ethnicity, path, ranges).
    Rome: ``model <path>, <range>...`` or ``model <ethnicity>, <path>, ...``; Rome Remastered also writes
    the ethnicity (and a faction before it) with a space before the path: ``model carthage, African
    data/characters/x``."""
    ph = [p for p in _phrases(rest) if p]
    if not ph:
        return "", "Default", "", []
    k = next((i for i, p in enumerate(ph) if any(_is_path(w) for w in p.split())), None)
    if k is None:
        return "", "Default", ph[0], ph[1:]
    words = ph[k].split()
    j = next(i for i, w in enumerate(words) if _is_path(w))
    quals = [q for p in ph[:k] for q in p.split()] + words[:j]
    path = " ".join(words[j:])
    faction, eth = "", "Default"
    if quals:
        eth = quals[-1]
        if len(quals) > 1:
            faction = quals[0]
    return faction, eth, path, ph[k + 1:]


def parse(doc: TextDoc, path: str = FILE, rr: bool = False) -> StratFile:
    """rr: Rome Remastered data, whose own strat models leave indiv_range out (read from the RR install's
    descr_model_strat.txt, which the game loads), so it isn't reported missing there."""
    sf = StratFile(path)
    cur: Optional[StratModel] = None
    for n, raw in enumerate(doc.lines):
        code = sk._code(raw)
        ws = [w for _i, w in sk.words(code)]
        if not ws:
            continue
        no_var = False
        if ws[0] == "no_variation" and len(ws) > 1:
            # Rome Remastered: the same line, used when the Unit Variation setting is off
            no_var = True
            code = code[code.find("no_variation") + len("no_variation"):]
            ws = ws[1:]
        head = ws[0]
        if not rr and (no_var or head == "pbr_texture"):
            # the REX and M2EX builds (Pontus, Dec 2026) name neither word: a Rome Remastered line
            sf.issues.append({"line": n + 1, "severity": "warning", "code": "strat.rr_line",
                              "message": f"'{'no_variation' if no_var else head}' is a Rome Remastered line; the EX "
                                         "engines don't read it."})
            if no_var:
                continue
        if head == "ignore_registry":
            continue
        if head == "type":
            cur = StratModel(" ".join(ws[1:2]) if len(ws) > 1 else "", n)
            if not cur.name:
                sf.issues.append({"line": n + 1, "severity": "fatal", "code": "strat.type_no_name",
                                  "message": "A 'type' line with no name: the engine stops reading the file here."})
            sf.models.append(cur)
            continue
        if cur is None:
            sf.issues.append({"line": n + 1, "severity": "fatal", "code": "strat.expected_type",
                              "message": f"'{head}' before any 'type' line: the engine wants 'type' first and "
                                         "refuses the file."})
            continue
        if head == "skeleton":
            ph = _phrases(code[code.find("skeleton") + len("skeleton"):])
            cur.skeletons = [p for p in ph if p][:2]
            cur.skeleton_line = n
        elif head.startswith("skeleton_"):
            continue
        elif head == "scale" and len(ws) > 1:
            try:
                cur.scale = float(ws[1])
            except ValueError:
                pass
        elif head == "indiv_range":
            cur.indiv_range = ws[1] if len(ws) > 1 else ""
        elif head in ("texture", "texture_no_move", "team_colour_texture", "pbr_texture"):
            cur.textures.append((" ".join(ws[1:]), n))
        elif head == "model":
            faction, name, mpath, ranges = _model_line(code[code.find("model") + len("model"):])
            if mpath:
                cur.models.append(ModelFile(n, "model", mpath, name, ranges, faction, no_var))
        elif head in ("model_flexi", "model_flexi_m", "model_flexi_c", "shadow_model_flexi", "shadow_model_flexi_m",
                      "model_sprite", "model_tri"):
            ph = _phrases(code[code.find(head) + len(head):])
            faction = ""
            if ph and len(ph) > 1 and not _is_path(ph[0]):
                faction, ph = ph[0], ph[1:]     # <line> <faction>, <path>, <range> (model_sprite; RR flexi lines)
            if ph:
                cur.models.append(ModelFile(n, head, ph[0], "Default", ph[1:], faction, no_var))
    for m in sf.models:
        if not m.skeletons:
            m.issues.append({"line": m.line + 1, "severity": "fatal", "code": "strat.no_skeleton",
                             "message": f"Strat model '{m.name}' has no skeleton line: the engine refuses the whole "
                                        "database."})
        if m.indiv_range is None and not rr:
            m.issues.append({"line": m.line + 1, "severity": "fatal", "code": "strat.no_indiv_range",
                             "message": f"Strat model '{m.name}' has no indiv_range line: the engine refuses the "
                                        "whole database."})
    return sf


def read(path, rr: bool = False) -> StratFile:
    p = Path(path)
    return parse(TextDoc.read(p), str(p), rr)


def cas_files(m: StratModel, find) -> List[dict]:
    """The .cas files a strat model's lines name, and whether each is found (find: data path -> Path or None)."""
    out = []
    for f in m.models:
        if f.kind in ("model_sprite", "model_tri"):
            continue
        p = f.path.replace("\\", "/")
        if p.lower().startswith("data/"):
            p = p[5:]
        if f.kind == "model":
            stem = p[:-4] if p.lower().endswith(".cas") else p
            n = len(f.ranges) or 4
            files = [f"{stem}_lod{i}.cas" for i in range(n)]
            alt = [f"{stem}_{s}.cas" for s in ("high", "med", "low", "lowest")]
            if not find(files[0]) and find(alt[0]):
                files = alt
            elif not find(files[0]) and find(stem + ".cas"):
                files = [stem + ".cas"]
        else:
            files = [p if p.lower().endswith(".cas") else p.split(".")[0] + ".cas"]
        for x in files:
            found = find(x)
            row = {"line": f.line + 1, "kind": f.kind, "ethnicity": f.name, "file": x,
                   "found": bool(found), "path": str(found) if found else None}
            if f.faction:
                row["faction"] = f.faction
            if f.no_variation:
                row["no_variation"] = True
            out.append(row)
    return out


def slot_table(t: Optional[sk.SkelType], all_types: Dict[str, sk.SkelType], rome: bool = False) -> List[dict]:
    """Which campaign map slots a skeleton type has, its own or from its parents. rome: in Rome's words."""
    seen = set()
    own: Dict[str, Tuple[str, str]] = {}
    cur, depth = t, 0
    while cur is not None and cur.name not in seen and depth < 20:
        seen.add(cur.name)
        for a in cur.anims:
            own.setdefault(a.slot, (a.cas, cur.name))
        cur = all_types.get(cur.parent) if cur.parent else None
        depth += 1
    rows = []
    for w, what, need in STRAT_SLOTS:
        if rome:
            if w == "default":
                continue
            w = ROME_SLOTS.get(w, w)
        got = own.get(w)
        rows.append({"slot": w, "for": what, "needed": need, "cas": got[0] if got else None,
                     "from_type": got[1] if got else None})
    return rows
