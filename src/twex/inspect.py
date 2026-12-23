"""Read-only summaries of a mod, as plain data for the CLI and the MCP server."""
from __future__ import annotations

from typing import Optional

from .mod import Mod


def campaign_summary(mod: Mod, campaign: Optional[str] = None, game: Optional[str] = None) -> dict:
    campaign = campaign or mod.default_campaign()
    c = mod.strat(campaign)
    detected = mod.detect_game(campaign)
    regions = mod.regions(campaign)
    units = mod.units()
    factions = []
    for f in c.factions:
        armies = [ch for ch in f.characters if ch.units]
        factions.append({
            "faction": f.name, "ai": " ".join(x for x in (f.ai_economic, f.ai_military, f.ai_extra) if x),
            "ai_label": f.ai_label, "superfaction": f.superfaction, "denari": f.denari,
            "kings_purse": f.kings_purse, "settlements": [s.region for s in f.settlements],
            "characters": len(f.characters), "armies": len(armies),
            "units": sum(len(x) for x in [ch.units for ch in armies] + [s.garrison for s in f.settlements]), "flags": f.flags})
    used = {u.type for f in c.factions for x in [ch.units for ch in f.characters] + [s.garrison for s in f.settlements]
            for u in x}
    return {
        "mod": str(mod.root), "campaign": campaign, "campaigns": mod.campaigns(),
        "game": game or detected["game"], "game_detection": detected,
        "name": c.name, "start": [c.start_year, c.start_season], "end": [c.end_year, c.end_season],
        "timescale": c.timescale, "turns_per_year": c.turns_per_year, "multipliers": c.multipliers,
        "header": c.header, "lists": c.lists, "script": c.script,
        "counts": {"factions": len(c.factions), "settlements": sum(len(f.settlements) for f in c.factions),
                   "regions_file": len(regions), "unit_types": len(units), "resources": len(c.resources),
                   "wars": sum(1 for v in c.relations.values() if v == "war"),
                   "alliances": sum(1 for v in c.relations.values() if v == "allied")},
        "factions": factions,
        "units_missing_from_edu": sorted(used - set(units)) if units else [],
        "problems": c.problems,
    }
