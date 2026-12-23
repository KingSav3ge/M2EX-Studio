"""The campaign AI in the simulator (0.8.1): each faction's M2EX campaign AI label, read from
descr_campaign_ai_db_ex.xml, sets how readily it starts wars, presses them, asks for peace, seeks
allies and turns on them.

The simulator does not run the engine's campaign AI. Instead each label is surveyed with TWIT's own
reading of the engine's decision rules (twit.ai.cai_eval) over a spread of situations against a
computer-run neighbour, and a few shares are taken from the survey:

  start   share of situations, at peace with a neighbour, in which it plans an invasion
  press   share of situations at war in which it attacks (immediate or build-up)
  peace   share of situations at war in which it wants peace
  ally    share of situations at peace in which it wants an alliance
  betray  share of situations allied in which it plans an invasion

Each share is set against the same share of TWIT's "balanced" preset label, and the ratios scale the
simulator's own numbers (war_chance, war_ratio, attack_ratio, peace_chance, peace_weakness, the
alliance chance and the chance of breaking an alliance). A faction whose label the file lacks uses
the file's "default" label, as the engine does; with no file, every factor is 1.

These factors are this tool's model of a label's temperament, not the engine's behaviour, and they
haven't been fitted to real campaigns. Labels switched during the game by script (set_ai_personality
or M2EX's scripting) are not followed: the label a faction starts with is used throughout.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Dict, Optional, Tuple

FIXED = {"target_human": False, "difficulty": "medium"}
NEUTRAL_STANCES = ("Neutral",)
_REF: Optional[Dict[str, float]] = None
_MEM: Dict[str, Dict[str, Dict[str, float]]] = {}


GRID = {
    "stance": ("Allied", "Neutral", "AtWar"),
    "frontline_balance": (0.5, 0.9, 1.2, 1.5, 2.0, 3.0),
    "military_balance": (0.7, 1.0, 1.5, 2.5),
    "is_neighbour": (True,),
    "faction_standing": (-0.5, 0.0, 0.3),
    "num_enemies": (0, 1, 2),
}


def shares(label: dict) -> Dict[str, float]:
    """Shares of decisions over neighbours, against a computer-run target on medium difficulty."""
    from ..ai import cai_eval
    n = {"Allied": 0, "Neutral": 0, "AtWar": 0}
    start = press = peace = ally = betray = 0
    for s in cai_eval.situations(FIXED, GRID):
        a = cai_eval.evaluate(label, s)["attitude"]
        st = s["stance"]
        n[st] += 1
        inv = a["invade"]
        if st == "Neutral":
            start += inv not in ("invade_none", "none", "")
            ally += bool(a["want_ally"])
        elif st == "AtWar":
            press += inv in ("invade_immediate", "invade_buildup")
            peace += bool(a["want_peace"])
        else:
            betray += inv not in ("invade_none", "none", "")
    return {"start": start / max(1, n["Neutral"]), "press": press / max(1, n["AtWar"]),
            "peace": peace / max(1, n["AtWar"]), "ally": ally / max(1, n["Neutral"]),
            "betray": betray / max(1, n["Allied"])}


def reference() -> Dict[str, float]:
    global _REF
    if _REF is None:
        from ..ai import presets
        _REF = shares(presets.build_label("twit_reference", "balanced"))
    return _REF


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def factors(sh: Dict[str, float], ref: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """Multipliers on the simulator's numbers; 1.0 behaves as the balanced preset."""
    r = ref or reference()
    war = _clamp((sh["start"] + 0.02) / (r["start"] + 0.02), 0.2, 3.0)
    press = _clamp((sh["press"] + 0.05) / (r["press"] + 0.05), 0.4, 2.0)
    peace = _clamp((sh["peace"] + 0.05) / (r["peace"] + 0.05), 0.3, 3.0)
    ally = _clamp(0.6 + 4.0 * sh["ally"], 0.3, 3.0)          # the balanced preset never asks: an absolute scale
    betray = _clamp(1.0 + 10.0 * sh["betray"], 0.2, 4.0)        # likewise
    return {
        "war_chance": round(war, 3),                              # chance to look for a new war each turn
        "war_ratio": round(_clamp(1 / math.sqrt(war), 0.7, 1.5), 3),   # edge wanted before declaring one
        "attack_ratio": round(_clamp(1 / math.sqrt(press), 0.75, 1.35), 3),  # odds wanted before an attack
        "peace": round(peace, 3),                                  # peace chance and readiness to sue
        "ally": round(ally, 3),                                    # alliance acceptance
        "betray": round(betray, 3),                                # breaking an alliance
    }


def religion_preference(label: dict, religions, orders=None) -> Dict[str, float]:
    """How much more (or less) readily the label plans a war on a neighbour of each religion, at peace."""
    from ..ai import cai_eval
    uses = any("target_religion" in (e.get("min") or {}) or "target_religion" in (e.get("max") or {})
               for e in label.get("invasion", []))
    if not uses or not religions:
        return {}
    grid = dict(GRID, stance=("Neutral",))
    base = None
    out = {}
    for r in [""] + list(religions):
        n = 0
        pri = 0.0
        for s in cai_eval.situations(dict(FIXED, target_religion=r), grid):
            a = cai_eval.evaluate(label, s, orders)["attitude"]
            n += 1
            if a["invade"] not in ("invade_none", "none", ""):
                pri += max(0, a["invade_priority"])
        score = pri / max(1, n)                  # mean planned-invasion priority, 0 where it plans none
        if r == "":
            base = score
        else:
            out[r] = round(_clamp(math.sqrt((score + 20.0) / ((base or 0.0) + 20.0)), 0.25, 4.0), 3)
    return {k: v for k, v in out.items() if abs(v - 1.0) > 0.01}


def _cache_dir() -> Path:
    d = Path(os.environ.get("TWIT_CACHE") or Path.home() / ".cache" / "twit") / "sim-cai"
    d.mkdir(parents=True, exist_ok=True)
    return d


def temperaments(path: Path, religions=None, orders=None) -> Tuple[Dict[str, Dict[str, float]], str]:
    """label -> factors for every label in the file (cached by the file's hash)."""
    raw = Path(path).read_bytes()
    key = "g5-" + hashlib.sha256(raw + ",".join(religions or []).encode()).hexdigest()[:20]
    if key in _MEM:
        return _MEM[key], key
    cf = _cache_dir() / f"{key}.json"
    if cf.is_file():
        try:
            out = json.loads(cf.read_text())
            _MEM[key] = out
            return out, key
        except ValueError:
            pass
    from ..ai import cai
    db = cai.read_text(raw.decode("latin-1"))
    ref = reference()
    out = {}
    for lb in db.labels:
        sh = shares(lb.as_dict())
        out[lb.name] = dict(factors(sh, ref), **{"share_" + k: round(v, 4) for k, v in sh.items()})
        rp = religion_preference(lb.as_dict(), religions or [], orders)
        if rp:
            out[lb.name]["religion"] = rp
    cf.write_text(json.dumps(out))
    _MEM[key] = out
    return out, key


def apply(world, strat, mod, notes) -> None:
    """Give each faction its label's factors (world.factions[x].cai)."""
    if world.game.id != "m2ex":
        world.parts["cai_scale"] = "off: only M2EX has campaign AI labels"
        return
    p = mod.find("descr_campaign_ai_db_ex.xml")
    if not p:
        world.parts["cai_scale"] = "off: no descr_campaign_ai_db_ex.xml"
        return
    from ..ai.cai_eval import Orders
    rels = list(world.religion_names or [])
    orders = Orders(religions={r: i for i, r in enumerate(rels)})
    temps, key = temperaments(p, rels, orders)
    labels = {f.name: (getattr(f, "ai_label", "") or "").strip() for f in strat.factions}
    missing = set()
    for name, f in world.factions.items():
        lab = labels.get(name) or "default"
        t = temps.get(lab) or temps.get("default")
        if lab not in temps:
            missing.add(lab)
        f.cai = dict(t or {})
        f.cai_label = lab if lab in temps else ("default" if "default" in temps else "")
    notes.append(f"campaign AI: {len(set(labels.values()))} labels from descr_campaign_ai_db_ex.xml (file {key}) set "
                 "each faction's war, peace and alliance tendencies, as surveyed by TWIT against its balanced "
                 "preset; labels switched later by script are not followed"
                 + (f"; {len(missing)} labels missing, default used" if missing else ""))
