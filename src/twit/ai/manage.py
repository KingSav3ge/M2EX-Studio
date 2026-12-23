"""Campaign and battle AI in a mod: finding the files, who uses which label,
profiles that travel between mods, and the save plans that change them.

Nothing here writes. Every change comes back as a save plan (save.py);
actions.commit() shows it and applies it only when asked, with backups.

A CAI profile is a JSON file (format twit.cai-profile/1) holding one
faction_ai_label in plain form, the descr_strat personas that go with it,
and where it came from. Export one from any mod, keep it in a library,
import it into another mod under any label name - faction names it
mentions can be mapped to the new mod's - and assign it to factions.

A BAI profile (twit.bai-profile/1) holds config_ai_battle.xml values by
path, and optionally formations from descr_formations_ai.txt.

Written for this project.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .. import save
from ..formats.text import TextDoc, read_text
from ..games import GameProfile
from ..mod import Mod, ModError
from . import bai, cai, cai_eval, formations, presets, schema

CAI_FORMAT = "twit.cai-profile/1"
BAI_FORMAT = "twit.bai-profile/1"
OLD_FORMATS = {"twex.cai-profile/1": CAI_FORMAT, "twex.bai-profile/1": BAI_FORMAT}     # up to 1.3.3


def _version() -> str:
    from .. import __version__
    return __version__


# -- finding things ---------------------------------------------------------------
def files(mod: Mod, game: GameProfile) -> dict:
    """Which AI files the engine would read for this mod, and whose they are."""
    out = {}
    names = [cai.FILE_M2EX, cai.FILE_RETAIL, bai.FILE, formations.FILE, "descr_ex.txt"]
    for n in names:
        p = mod.find(n)
        out[n] = None if p is None else {"path": mod.rel(p), "own": mod.is_own(p)}
    out["reads"] = ({"campaign AI": cai.FILE_M2EX + " (the retail descr_campaign_ai_db.xml is ignored)",
                     "battle AI": f"{bai.FILE} and {formations.FILE}",
                     "personas": "descr_strat.txt faction lines, ai_label lines"} if game.id == "m2ex" else
                    {"campaign AI": "no file: the engine's own rules, steered by the descr_strat personas",
                     "battle AI": f"{formations.FILE} and the engine",
                     "personas": "descr_strat.txt faction lines"})
    return out


def orders(mod: Mod) -> cai_eval.Orders:
    sm = mod.find("descr_sm_factions.txt")
    rel = mod.find("descr_religions.txt")
    return cai_eval.Orders(cai.faction_order(read_text(sm) if sm else None),
                           cai.religion_order(read_text(rel) if rel else None))


def load_cai(mod: Mod, engine_source=None, need: bool = True) -> Tuple[Optional[cai.CaiDb], Optional[Path]]:
    p = mod.find(cai.FILE_M2EX)
    if p is None and engine_source:
        q = Path(engine_source) / "data_m2tw" / "data" / cai.FILE_M2EX
        p = q if q.is_file() else None
    if p is None:
        if need:
            raise ModError(f"no {cai.FILE_M2EX} in the mod or its base data. Pass base_data or engine_source "
                           f"(the engine ships one), or start one with twit ai cai-new.")
        return None, None
    return cai.read(p), p


def globals_of(db: Optional[cai.CaiDb]) -> Dict[str, object]:
    return {k: (db.global_value(k) if db else schema.GLOBALS[k][1]) for k in schema.GLOBALS}


def label_usage(mod: Mod, game: GameProfile, campaign: Optional[str] = None) -> dict:
    """Which factions start with which label, and the labels scripts switch to."""
    use: Dict[str, List[str]] = {}
    personas: Dict[str, dict] = {}
    camps = [campaign] if campaign else mod.campaigns()
    for camp in camps:
        try:
            strat = mod.strat(camp)
        except Exception:
            continue
        for f in strat.factions:
            lab = f.ai_label or ("default" if game.id == "m2ex" else "")
            if lab:
                use.setdefault(lab, [])
                if f.name not in use[lab]:
                    use[lab].append(f.name)
            personas[f.name] = {"building": f.ai_economic, "troops": f.ai_military, "betrayal": f.ai_extra,
                                "label": f.ai_label, "line": f.line, "campaign": camp}
    scripts = script_labels(mod, camps)
    return {"labels": use, "personas": personas, "script_labels": scripts}


_SCRIPT_PATTERNS = (
    (re.compile(r"^\s*link_faction_ai\s+(\w+)\s+(\w+)", re.M), "link_faction_ai"),
    (re.compile(r"\bI_FactionAILabel\s+\w+\s+(\w+)"), "I_FactionAILabel"),
    (re.compile(r"(?<!I_)\bFactionAILabel\s+(\w+)"), "FactionAILabel"),
    (re.compile(r"\.aiLabel\s*=\s*\"(\w+)\""), "aiLabel"),
)


def script_labels(mod: Mod, camps: List[str]) -> List[dict]:
    out = []
    paths = []
    for camp in camps:
        p = mod.campaign_file(camp, "campaign_script.txt")
        if p:
            paths.append(p)
    for base in [mod.root] + ([Path(d).parent for d in mod.data_dirs[1:]]):
        sd = base / "script"
        if sd.is_dir():
            paths += sorted(sd.rglob("*.nut"))
    for p in paths:
        try:
            t = read_text(p)
        except OSError:
            continue
        for pat, how in _SCRIPT_PATTERNS:
            for m in pat.finditer(t):
                label = m.group(m.lastindex)
                out.append({"label": label, "how": how, "file": mod.rel(p), "line": t.count("\n", 0, m.start()) + 1})
    return out


def overview(mod: Mod, game: GameProfile, campaign=None, engine_source=None) -> dict:
    out = {"game": game.id, "files": files(mod, game)}
    use = label_usage(mod, game, campaign)
    if game.id == "m2ex":
        db, p = load_cai(mod, engine_source, need=False)
        if db:
            o = orders(mod)
            labels = []
            for lb in db.labels:
                d = lb.as_dict()
                labels.append({"name": lb.name, "line": lb.line, "defend": len(lb.defend),
                               "invasion": len(lb.invasion), "used_by": use["labels"].get(lb.name, []),
                               "factions_named": lb.referenced_factions()[:12],
                               "never_reached": len(cai_eval.shadowed(d, o))})
            out["cai"] = {"file": mod.rel(p), "labels": labels,
                          "globals": {k: db.global_value(k) for k in schema.GLOBALS},
                          "labels_missing": sorted(set(use["labels"]) - set(db.names()))}
    out["factions"] = use["personas"]
    out["script_labels"] = use["script_labels"]
    return out


# -- writing the CAI file ----------------------------------------------------------------
def _cai_target(mod: Mod, engine_source=None) -> Tuple[cai.CaiDb, str, List[str]]:
    """The database to change and the path in the mod it is written to (a copy when it is the base's)."""
    db, p = load_cai(mod, engine_source)
    notes = []
    if mod.is_own(p):
        rel = mod.rel(p)
    else:
        rel = "data/" + cai.FILE_M2EX
        notes.append(f"The mod had no {cai.FILE_M2EX} of its own: the plan puts an edited copy of "
                     f"{p} in the mod. The original is not changed.")
    return db, rel, notes


def new_cai_text(preset: str = "balanced") -> str:
    """A whole new descr_campaign_ai_db_ex.xml: the engine's default globals and a default label."""
    nl = "\r\n"
    lines = ["<?xml version=\"1.0\"?>", "<root>", "\t<!-- Written by TWIT: campaign AI for M2EX. "
             "Every faction's ai_label in descr_strat.txt must be one of the faction_ai_label names below; "
             "'default' is used when it isn't. -->", ""]
    for name, (kind, default, _d) in schema.GLOBALS.items():
        v = ("true" if default else "false") if kind == "bool" else (str(default) if kind == "int"
                                                                     else cai._num(float(default)))
        lines.append(f'\t<{name} {kind}="{v}"/>')
    lines.append("")
    lines.append(cai.label_xml(presets.build_label("default", preset), nl))
    lines += ["", "</root>", ""]
    return nl.join(lines)


def plan_cai_text(mod: Mod, rel: str, text: str, label: str, why: str, notes=()) -> save.SavePlan:
    cai.read_text(text)                     # never plan a file the engine couldn't read
    p = save.plan_files(mod.root, {rel: cai.encode(text)}, label, {rel: why})
    p.notes.extend(notes)
    return p


# -- profiles -------------------------------------------------------------------------------
def cai_profile(label: dict, personas: Optional[dict] = None, notes: str = "", source: Optional[dict] = None,
                game: str = "m2ex", globals_: Optional[dict] = None) -> dict:
    names = sorted({v for d in label.get("defend", []) + label.get("invasion", [])
                    for part in ("min", "max") for k, v in d.get(part, {}).items() if k == "target_faction"})
    rels = sorted({v for d in label.get("defend", []) + label.get("invasion", [])
                   for part in ("min", "max") for k, v in d.get(part, {}).items() if k == "target_religion"})
    out = {"format": CAI_FORMAT, "name": label["name"], "notes": notes, "game": game, "label": label,
           "personas": personas or {}, "factions_named": names, "religions_named": rels,
           "made_with": f"TWIT {_version()}", "made": _dt.date.today().isoformat(), "source": source or {}}
    if globals_:
        out["globals"] = globals_
    return out


def read_profile(path) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    d["format"] = OLD_FORMATS.get(d.get("format"), d.get("format"))
    if d["format"] not in (CAI_FORMAT, BAI_FORMAT):
        raise ValueError(f"{path} isn't a TWIT AI profile (format {d['format']!r})")
    return d


def remap_factions(label: dict, remap: Dict[str, str], known: Optional[set] = None,
                   drop_unknown: bool = False) -> Tuple[dict, List[str]]:
    """Rename target_faction values; with drop_unknown, take out entries naming factions the mod lacks."""
    import copy
    lab = copy.deepcopy(label)
    said = []
    for which in cai.LISTS:
        keep = []
        for d in lab.get(which, []):
            named = set()
            for part in ("min", "max"):
                v = d.get(part, {}).get("target_faction")
                if v is not None:
                    if v in remap:
                        d[part]["target_faction"] = remap[v]
                    named.add(d[part]["target_faction"])
            missing = [n for n in named if known is not None and n not in known]
            if missing and drop_unknown:
                said.append(f"dropped a {which} decision about {', '.join(missing)} (not in this mod)")
                continue
            keep.append(d)
        lab[which] = keep
    if remap:
        said.insert(0, "renamed factions: " + ", ".join(f"{a} -> {b}" for a, b in remap.items()))
    return lab, said


def persona_ops(factions: List[str], label: Optional[str], personas: Optional[dict], game: str,
                current: Dict[str, dict]) -> Tuple[List[dict], List[str]]:
    """descr_strat operations that set factions' ai_label and personas."""
    ops, said = [], []
    for f in factions:
        if f not in current:
            raise ValueError(f"no faction {f} in this campaign")
        if label and game == "m2ex":
            ops.append({"op": "faction_field", "faction": f, "key": "ai_label", "value": label})
        if personas:
            cur = current[f]
            b = personas.get("building") or cur.get("building") or "balanced"
            t = personas.get("troops") or cur.get("troops") or "smith"
            x = personas.get("betrayal", cur.get("betrayal") or "")
            if b not in schema.BUILDING_PERSONAS:
                raise ValueError(f"{b!r} isn't a building persona: {', '.join(schema.BUILDING_PERSONAS)}")
            if t not in schema.TROOP_PERSONAS[game]:
                raise ValueError(f"{t!r} isn't a troop persona in this game: {', '.join(schema.TROOP_PERSONAS[game])}")
            if x and x not in schema.BETRAYAL_PERSONAS:
                raise ValueError(f"{x!r} isn't a betrayal persona: {', '.join(schema.BETRAYAL_PERSONAS)}")
            ops.append({"op": "faction_field", "faction": f, "key": "ai", "value": " ".join(w for w in (b, t, x) if w)})
        said.append(f"{f}: " + ", ".join(bit for bit in (f"label {label}" if label and game == "m2ex" else "",
                                                        f"personas {ops[-1]['value']}" if personas else "") if bit))
    return ops, said


def merge_plans(mod: Mod, plans: List[save.SavePlan], label: str) -> save.SavePlan:
    out = save.SavePlan(mod.root, label)
    for p in plans:
        out.changes.extend(p.changes)
        out.notes.extend(p.notes)
    return out


def bai_profile(values: Dict[str, object], notes: str = "", source: Optional[dict] = None,
                formation_blocks: Optional[List[dict]] = None) -> dict:
    return {"format": BAI_FORMAT, "notes": notes, "settings": values, "formations": formation_blocks or [],
            "made_with": f"TWIT {_version()}", "made": _dt.date.today().isoformat(), "source": source or {}}


def formation_text(doc: TextDoc, f: formations.Formation) -> str:
    return "\n".join(doc.lines[f.line - 1:f.end_line])
