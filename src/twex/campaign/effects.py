"""The effects text of traits and ancillaries, written from their Effect lines.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
Written for TWEX; no code, text or layout of RMCE is used.

The game shows only the text under a level's EffectsDescription key, so a changed Effect line leaves the old words on
screen until somebody rewrites them. This writes them: Effect Command 2 and Effect Law -1 give "+2 Command, -1 Law".
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc, strip_comment

FILES = {"traits": ("export_descr_character_traits.txt", "export_VnVs.txt"),
         "ancillaries": ("export_descr_ancillaries.txt", "export_ancillaries.txt")}
WORDS = {"TroopMorale": "Troop Morale", "LocalPopularity": "Popularity", "PersonalSecurity": "Personal Security",
         "PublicSecurity": "Public Security", "HitPoints": "Hit Points", "LineOfSight": "Line of Sight",
         "Subterfuge": "Agent Skill", "SiegeEngineering": "Siege Build Points", "Farming": "Farming Output",
         "BodyguardSize": "Bodyguard Size", "BodyguardValour": "Bodyguard Experience"}
PERCENT = {"TaxCollection": "Tax Income", "Trading": "Trade Income", "Mining": "Mining Income",
           "MovementPoints": "Movement Points", "Looting": "Money from Looting", "BattleSurgery": "Casualties Recovered",
           "Construction": "Off Construction Costs", "TrainingUnits": "Off Unit Training Costs",
           "TrainingAgents": "Off Agent Training Costs", "TrainingAnimalUnits": "Off Animal Unit Training Costs"}
FIVES = ("movementpoints", "traininganimalunits")       # both engines take 5% for each point of these
COMMAND = {"Attack": "when attacking", "Defence": "when defending", "SiegeAttack": "when assaulting walls",
           "SiegeDefence": "when defending walls", "Ambush": "when ambushing", "NightBattle": "at night",
           "NavalCommand": "at sea", "InfantryCommand": "with infantry", "CavalryCommand": "with cavalry",
           "GunpowderCommand": "with gunpowder troops", "ArtilleryCommand": "with artillery"}


@dataclass
class Level:
    owner: str                       # the trait or ancillary
    name: str
    key: str                         # its EffectsDescription
    effects: List[Tuple[str, int]] = field(default_factory=list)


def levels(text: str) -> List[Level]:
    """Every trait level and ancillary with an EffectsDescription, in file order."""
    out: List[Level] = []
    owner, cur = "", None
    for raw in text.splitlines():
        w = strip_comment(raw).split()
        if not w:
            continue
        k = w[0].lower()
        if k in ("trait", "trigger", "ancillary", "level") and len(w) > 1:
            if k in ("trait", "ancillary"):
                owner = w[1]
            cur = Level(owner, w[1], "") if k in ("level", "ancillary") else None
            if cur is not None:
                out.append(cur)
        elif cur is not None and k == "effectsdescription" and len(w) > 1:
            cur.key = w[1]
        elif cur is not None and k == "effect" and len(w) > 2 and re.fullmatch(r"[+-]?\d+", w[2]):
            cur.effects.append((w[1], int(w[2])))
    return [x for x in out if x.key]


def describe(effects: List[Tuple[str, int]], names: Optional[Dict[str, str]] = None) -> str:
    """The words for a list of effects. names: factions and religions as players read them."""
    words = {k.lower(): v for k, v in WORDS.items()}
    percent = {k.lower(): v for k, v in PERCENT.items()}
    command = {k.lower(): v for k, v in COMMAND.items()}
    out, total, first = [], {}, {}
    for name, value in effects:                     # two lines for the same thing add up
        total[name.lower()] = total.get(name.lower(), 0) + value
        first.setdefault(name.lower(), name)
    for low, value in total.items():
        name = first[low]
        if not value:
            continue
        n = f"{value:+d}"
        m = re.fullmatch(r"combat_v_(?:faction|religion)_(\w+)", low)
        if m:
            who = (names or {}).get(m.group(1)) or name.split("_", 3)[3].replace("_", " ").title()
            out.append(f"{n} Command against {who}")
        elif low in percent:
            out.append(f"{value * (5 if low in FIVES else 1):+d}% {percent[low]}")
        elif low in command:
            out.append(f"{n} Command {command[low]}")
        else:
            out.append(f"{n} " + (words.get(low) or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).replace("_", " ")))
    return ", ".join(out)


def spans(d: TextDoc) -> Dict[str, Tuple[int, int]]:
    """key in small letters -> its lines (start, stop) in a strings file."""
    out: Dict[str, Tuple[int, int]] = {}
    key, start, last = None, 0, 0
    for i, raw in enumerate(d.lines + ["{"]):
        s = raw.lstrip("\ufeff \t")
        if s.startswith(("{", "¬", "/¬")):
            if key is not None:
                out.setdefault(key, (start, last + 1))
            m = re.match(r"\{([^}]*)\}", s)
            key, start, last = (m.group(1).strip().lower() if m else None), i, i
        elif s.strip():
            last = i
    return out


def write(d: TextDoc, todo: List[Level], overwrite: bool, names: Optional[Dict[str, str]] = None) -> List[dict]:
    """Put the words into a strings file; without overwrite, only where there are none yet."""
    said, at = [], spans(d)
    jobs, new, seen = [], [], set()
    for lv in todo:
        text = describe(lv.effects, names)
        key = lv.key.lower()
        if not text or key in seen:
            continue
        seen.add(key)
        if key not in at:
            new.append(f"{{{lv.key}}}{text}")
            was = None
        else:
            a, b = at[key]
            was = " ".join(x.strip() for x in ("\n".join(d.lines[a:b]).split("}", 1)[1]).split("\n")).strip()
            if was == text or was and not overwrite:
                continue
            jobs.append((a, b, d.lines[a].split("}", 1)[0] + "}" + text))
        said.append({"of": lv.owner, "level": lv.name, "key": lv.key, "was": was, "text": text})
    for a, b, line in sorted(jobs, reverse=True):
        d.replace_span(a, b, [line])
    if new:
        d.append(new)
    return said
