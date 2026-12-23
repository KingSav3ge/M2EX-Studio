"""Which battle AI settings an engine checkout reads, found in its source.

The engine reads config_ai_battle.xml one path at a time:
g_BattleAiConfig->GetValue("gta/defend-line/formed-percentage", 80). A path
the file lacks, or whose text doesn't convert to the default's type, gives
the default. scan() finds every such call in src/game (M2EX; REX has no
battle AI file) with its default, works out the type from the default, and
expands the paths the engine builds at run time (one per difficulty, per
settlement level). TWIT ships the result for the engine it was written
against (data/bai_settings.json); `twit ai bai-settings --engine-source`
scans a newer checkout.

Written for this project.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Dict

from .schema import DIFFICULTIES

ENGINE_COMMIT = "51f32919834f5323f91e1d911188d9a16a9dc30b"
SHIPPED = Path(__file__).with_name("data") / "bai_settings.json"

_CALL = re.compile(r'g_BattleAiConfig\s*->\s*GetValue\s*(?:<\s*([\w:]+)\s*>)?\s*\(\s*((?:"[^"]*"\s*)+)\s*,\s*'
                   r'([^,;()]+(?:\([^()]*\))?)', re.S)
_MEMBERS = {"m_AssaultDst": "20.0f", "m_ContactDst": "120.0f", "m_CloseApproachDst": "230.0f",
            "m_DistantApproachDst": "500.0f", "m_EnemyFarDst": "200.0f", "m_EnemyNearDst": "100.0f"}
LEVELS = ("village", "town", "large_town", "city", "large_city", "huge_city", "motte_and_bailey", "wooden_castle",
          "castle", "fortress", "citadel", "fort")


def _kind(typ: str, default: str):
    d = default.strip()
    d = _MEMBERS.get(d, d)
    if typ and "string" in typ or d.startswith('"') or d.startswith("std::string"):
        m = re.search(r'"([^"]*)"', d)
        return "text", m.group(1) if m else ""
    if d in ("true", "false"):
        return "bool", d == "true"
    m = re.fullmatch(r"([+-]?\d+\.\d*|\.\d+)f?", d)
    if m:
        return "float", float(m.group(1))
    m = re.fullmatch(r"([+-]?\d+)\s*\*\s*(\d+)", d)
    if m:
        return "int", int(m.group(1)) * int(m.group(2))
    m = re.fullmatch(r"[+-]?\d+", d)
    if m:
        return ("float" if typ in ("float", "float32") else "int"), int(d)
    return "float" if "f" in d else "unknown", None


def scan(engine_root) -> Dict[str, dict]:
    root = Path(engine_root)
    src = root / "src" / "game"
    if not src.is_dir():
        raise ValueError(f"{engine_root}: no src/game folder; give the engine checkout")
    out: Dict[str, dict] = {}
    for f in sorted(src.rglob("*")):
        if f.suffix not in (".cpp", ".h", ".inl") or not f.is_file():
            continue
        t = f.read_text(errors="replace")
        if "g_BattleAiConfig" not in t:
            continue
        for m in _CALL.finditer(t):
            path = "".join(re.findall(r'"([^"]*)"', m.group(2))).strip("/")
            kind, default = _kind(m.group(1) or "", m.group(3))
            line = t.count("\n", 0, m.start()) + 1
            e = out.setdefault(path, {"type": kind, "default": default, "read_in": []})
            e["read_in"].append(f"{f.relative_to(root).as_posix()}:{line}")
    # paths built at run time
    built = {}
    for loc in ("open", "settlement"):
        for cat in ("infantry", "cavalry", "missile"):
            for d in DIFFICULTIES:
                built[f"melee-manager/{loc}/{cat}/max-engage-dist/{d}"] = ("float", 180.0, "ai_melee_analyser.cpp")
    for d in DIFFICULTIES:
        built[f"melee-manager/retreat-analyser/retreat-counter/{d}"] = ("int", 100, "ai_melee_retreat_analyser.cpp")
        built[f"gta/attack-battlegroup/formation/{d}"] = ("formation", "ai_triple_missiles_in_front",
                                                         "ai_tactic_attack_battlegroup.cpp, ai_tactic_defend_line.cpp")
    for name, member in (("assault-dist", "m_AssaultDst"), ("contact-dist", "m_ContactDst"),
                         ("close-approach-dist", "m_CloseApproachDst"),
                         ("distant-approach-dist", "m_DistantApproachDst"), ("enemy-far-dist", "m_EnemyFarDst"),
                         ("enemy-near-dist", "m_EnemyNearDst")):
        built[f"gta/{name}"] = ("float", float(_MEMBERS[member].rstrip("f")), "ai_battle_config.cpp (read at start)")
    for lv in LEVELS:
        built[f"gta/defend-settlement/stage-configuration/defend-streets/permitted-settlements/{lv}"] = \
            ("bool", False, "ai_detachment_defend_settlement.cpp")
    for p, (kind, default, where) in built.items():
        out.setdefault(p, {"type": kind, "default": default, "read_in": [f"src/game/ai/{where}" + ("" if "read at start" in where else " (built at run time)")]})
    for p, e in out.items():
        if e["type"] == "text" and p.startswith("gta/attack-crossing/") and p.endswith("-formation"):
            e["type"] = "purpose"           # read as a formation purpose (formation_purpose_from_string)
        elif e["type"] == "text" and p.endswith("formation"):
            e["type"] = "formation"         # a formation name in descr_formations_ai.txt
            if e["default"] == "":
                e["required"] = True        # the engine asserts when it is missing
    return dict(sorted(out.items()))


def shipped() -> dict:
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


def write_shipped(engine_root) -> dict:
    data = {"engine": "M2EX (KingSav3ge/m2tw, branch 2022)", "commit": ENGINE_COMMIT,
            "note": "Every config_ai_battle.xml path the engine reads, its type and its default. Generated by "
                    "twit.ai.engine_scan from the engine source.", "settings": scan(engine_root)}
    SHIPPED.parent.mkdir(parents=True, exist_ok=True)
    SHIPPED.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return data
