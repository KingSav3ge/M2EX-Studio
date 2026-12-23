"""Campaign edits as data: a list of operations on a campaign's
descr_strat.txt, turned into a save plan.

Each operation is a dict with "op" and its arguments, so the command line,
the MCP server and a script all say the same thing:

    {"op": "set_value", "key": "start_date", "value": "1180 summer"}
    {"op": "set_flag", "flag": "night_battles_enabled", "on": true}
    {"op": "set_roster", "roster": "playable", "factions": ["england", "france"]}
    {"op": "faction_field", "faction": "england", "key": "denari", "value": 20000}
    {"op": "set_owner", "region": "Alpha_Province", "faction": "france"}
    {"op": "settlement_field", "region": "Alpha_Province", "key": "population", "value": 4100}
    {"op": "add_settlement", "faction": "france", "region": "Gamma_Province", "level": "town"}
    {"op": "remove_settlement", "region": "Gamma_Province"}
    {"op": "move_character", "name": "William", "faction": "england", "x": 3, "y": 4}
    {"op": "remove_character", "name": "William", "faction": "england"}
    {"op": "add_faction", "faction": "milan", "ai": "balanced smith", "denari": 8000, "roster": "playable"}
    {"op": "remove_faction", "faction": "milan", "heir": "slave"}
    {"op": "relation", "faction": "england", "target": "france", "kind": "at_war_with"}     (M2EX)
    {"op": "standing", "faction": "england", "target": "france", "value": 0.2}               (M2EX)
    {"op": "number", "kind": "relationship", "faction": "gauls", "target": "slave", "value": 600}   (REX)

The editing itself is edit/strat.py (M2EX Studio's line-level editor,
extended to REX): only the lines an operation is about change. After the
operations the result is linted, and a plan whose result has new problems
is refused, so a save can't leave a campaign the game won't read.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ..formats.text import TextDoc
from ..games import GameProfile
from ..mod import Mod, ModError
from ..save import SavePlan, plan_files
from . import strat as es


def _need(op: dict, *keys: str) -> list:
    missing = [k for k in keys if k not in op]
    if missing:
        raise ValueError(f"{op.get('op')}: needs {', '.join(missing)}")
    return [op[k] for k in keys]


def _character(sf: es.StratFile, op: dict) -> es.Character:
    name, faction = op.get("name"), op.get("faction")
    hits = [c for c in sf.characters() if c.name == name and (not faction or c.faction == faction)]
    if not hits:
        raise ValueError(f"no character {name!r}" + (f" in {faction}" if faction else ""))
    nth = int(op.get("nth", 0))
    if len(hits) > 1 and "nth" not in op:
        raise ValueError(f"{len(hits)} characters are called {name!r}: give faction, or nth (0 is the first)")
    return hits[nth]


def _one(sf: es.StratFile, op: dict) -> str:
    kind = op.get("op")
    cs = es.CampaignSettings(sf)
    if kind == "set_value":
        key, value = _need(op, "key", "value")
        cs.set_value(str(key), str(value))
        return f"{key} is {value}"
    if kind == "set_flag":
        flag, on = _need(op, "flag", "on")
        cs.set_flag(str(flag), bool(on))
        return f"{flag} {'on' if on else 'off'}"
    if kind == "set_roster":
        roster, factions = _need(op, "roster", "factions")
        cs.set_roster(str(roster), [str(f) for f in factions])
        return f"{roster}: {', '.join(factions) or '(empty)'}"
    if kind == "faction_field":
        faction, key, value = _need(op, "faction", "key", "value")
        if sf.faction(faction) is None:
            raise ValueError(f"no faction {faction} in this campaign")
        cs.set_faction_field(str(faction), str(key), str(value))
        return f"{faction}: {key} {value}"
    if kind == "set_owner":
        region, faction = _need(op, "region", "faction")
        if sf.settlement(region) is None:
            raise ValueError(f"no settlement in {region}")
        if sf.faction(faction) is None:
            raise ValueError(f"no faction {faction} in this campaign")
        sf.set_owner(region, faction)
        return f"{region} goes to {faction}"
    if kind == "settlement_field":
        region, key, value = _need(op, "region", "key", "value")
        if sf.settlement(region) is None:
            raise ValueError(f"no settlement in {region}")
        sf.set_settlement_field(region, str(key), str(value))
        return f"{region}: {key} {value}"
    if kind == "add_settlement":
        faction, region = _need(op, "faction", "region")
        try:
            sf.add_settlement(faction, region, op.get("level", "village"), op.get("creator"),
                              int(op.get("population", 400)))
        except KeyError as e:
            raise ValueError(str(e).strip("'\""))
        return f"{region} added for {faction}"
    if kind == "remove_settlement":
        (region,) = _need(op, "region")
        if sf.settlement(region) is None:
            raise ValueError(f"no settlement in {region}")
        sf.remove_settlement(region)
        return f"{region}'s settlement removed"
    if kind == "move_character":
        x, y = _need(op, "x", "y")
        ch = _character(sf, op)
        sf.move_character(ch, int(x), int(y))
        return f"{ch.name} moves to {x}, {y}"
    if kind == "remove_character":
        ch = _character(sf, op)
        es.remove_character(sf, ch)
        return f"{ch.name} removed"
    if kind == "add_faction":
        (faction,) = _need(op, "faction")
        es.add_faction(sf, faction, op.get("ai", "balanced smith"), int(op.get("denari", 10000)),
                       op.get("roster", "playable"))
        return f"{faction} added"
    if kind == "remove_faction":
        (faction,) = _need(op, "faction")
        if sf.faction(faction) is None:
            raise ValueError(f"no faction {faction} in this campaign")
        notes = es.remove_faction(sf, faction, op.get("heir"))
        return f"{faction} removed" + (": " + "; ".join(notes) if notes else "")
    if kind == "relation":
        faction, target = _need(op, "faction", "target")
        cs.set_relation(faction, target, op.get("kind") or None)
        return f"{faction} to {target}: {op.get('kind') or 'neutral'}"
    if kind == "standing":
        faction, target = _need(op, "faction", "target")
        cs.set_standing(faction, target, op.get("value"))
        return f"{faction}'s standing with {target}: {op.get('value')}"
    if kind == "number":
        faction, target = _need(op, "faction", "target")
        cs.set_number(op.get("kind", "relationship"), faction, target, op.get("value"))
        return f"{faction} to {target}: {op.get('kind', 'relationship')} {op.get('value')}"
    raise ValueError(f"no operation called {kind!r}; see twit strat ops")


OPS = ("set_value", "set_flag", "set_roster", "faction_field", "set_owner", "settlement_field", "add_settlement",
       "remove_settlement", "move_character", "remove_character", "add_faction", "remove_faction", "relation",
       "standing", "number")


def plan_ops(mod: Mod, game: GameProfile, campaign: Optional[str], ops: List[dict],
             adopt: bool = False) -> Tuple[SavePlan, Dict[str, object]]:
    """A save plan for the operations, and what each did. Writes nothing.

    The campaign file must be the mod's own. When it is the base game's, adopt
    puts an edited copy of it in the mod (which is how a mod overrides it)."""
    campaign = campaign or mod.default_campaign()
    path = mod.campaign_file(campaign, "descr_strat.txt")
    if path is None:
        raise ModError(f"campaign {campaign!r} has no descr_strat.txt")
    if mod.is_own(path):
        rel = mod.rel(path)
    elif adopt:
        rel = mod.data_rel(path)
    else:
        raise ModError(f"{campaign}'s descr_strat.txt is the base game's, not the mod's. Pass adopt to put an "
                       f"edited copy in the mod; the base game's file is never changed.")
    doc = TextDoc.read(path)
    before = {why for _i, why in es.lint(doc, game.id)}
    sf = es.StratFile(doc, game.id)
    done = []
    for n, op in enumerate(ops, 1):
        if not isinstance(op, dict) or "op" not in op:
            raise ValueError(f"operation {n} isn't an object with an \"op\"")
        try:
            done.append(_one(sf, op))
        except (KeyError, IndexError) as e:
            raise ValueError(f"operation {n} ({op.get('op')}): {e}")
    new_problems = [f"line {i + 1}: {why}" for i, why in es.lint(sf.doc, game.id) if why not in before]
    new_problems += [p for p in sf.problems]
    if new_problems:
        raise ValueError("The result would not read cleanly, so nothing is planned: " + "; ".join(new_problems[:6]))
    plan = plan_files(mod.root, {rel: sf.doc.encode()}, "campaign: " + "; ".join(done)[:120],
                      {rel: "; ".join(done)})
    return plan, {"campaign": campaign, "file": rel, "done": done, "game": game.id}
