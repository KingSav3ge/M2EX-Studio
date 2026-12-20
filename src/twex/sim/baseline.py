"""Simulation baselines: many seeded campaigns of one start, summed up per faction (TWEX 0.8.1).

A baseline is test data, not a prediction. It records, for every faction, the
spread of results over many seeded runs (median and quartiles, not only the
mean) at a few checkpoint turns: towns, money, income, army strength, wars it
started and was drawn into, peace, alliances, conquests, survival and the
turn it fell. Run the same start again after a change and compare the two
(compare()); play the same start in the game and write the real numbers into
the sheet (sheet_csv()) to see where the simulator's formulae part from the
game. Every baseline names the TWEX version, the seeds, the simulator's
settings and the files it read (by SHA-256), so a later run can be matched to
it exactly.

Written for this project.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from typing import Dict, List, Optional, Sequence

from .. import __version__
from ..mod import Mod
from .config import SimConfig
from .engine import FIDELITY, Simulation, apply_overrides
from .world import build_world

FORMAT = "twex.sim-baseline/1"
FILES = ("descr_strat.txt", "campaign_script.txt", "descr_campaign_ai_db_ex.xml", "export_descr_unit.txt",
         "export_descr_buildings.txt", "descr_sm_factions.txt", "descr_regions.txt", "map_regions.tga",
         "descr_mercenaries.txt", "export_descr_character_traits.txt")
CHECK_KEYS = ("regions", "money", "income", "strength", "units")


def _files(mod: Mod, campaign: str) -> Dict[str, str]:
    out = {}
    for name in FILES:
        p = mod.campaign_file(campaign, name) or mod.find(name)
        if p and p.is_file():
            out[mod.rel(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def run_one(world, cfg: SimConfig, seed: int, turns: int, checkpoints: Sequence[int]) -> dict:
    """One seeded campaign as compact per-faction numbers (what a baseline keeps of a run)."""
    sim = Simulation(copy.deepcopy(world), cfg, seed)
    stopped = sim.run(turns, timeline=True)
    w = sim.w
    per: Dict[str, dict] = {}

    def row(name):
        return per.setdefault(name, {"wars_started": 0, "wars_joined": 0, "wars_received": 0, "peace": 0,
                                     "alliances": 0, "conquests": 0, "towns_lost": 0, "battles_won": 0,
                                     "battles_lost": 0, "first_war_turn": None, "vassal_of": None,
                                     "excommunicated": False})
    for e in sim.events:
        t, f = e["type"], e.get("faction")
        if t == "war":
            row(f)["wars_started"] += 1
            row(e["against"])["wars_received"] += 1
            for x in (f, e["against"]):
                if row(x)["first_war_turn"] is None:
                    row(x)["first_war_turn"] = e["turn"]
        elif t == "joins_war":
            row(f)["wars_joined"] += 1
        elif t in ("peace", "peace_offer") and e.get("accepted", True):
            row(f)["peace"] += 1
            row(e["with_faction"])["peace"] += 1
        elif t == "alliance":
            row(f)["alliances"] += 1
            row(e["with_faction"])["alliances"] += 1
        elif t == "conquest":
            row(f)["conquests"] += 1
            if e.get("taken_from"):
                row(e["taken_from"])["towns_lost"] += 1
        elif t == "battle":
            win = e.get("winner")
            for side in ("attacker", "defender"):
                x = e.get(side)
                if x:
                    row(x)["battles_won" if x == win else "battles_lost"] += 1
        elif t == "vassal":
            row(f)["vassal_of"] = e.get("overlord")
        elif t == "excommunicated":
            row(f)["excommunicated"] = True
    final = sim.snapshot()
    for name, s in final.items():
        if name == w.rebels:
            continue
        f = w.factions[name]
        if not sim.start[name]["regions"] and not s["regions"] and not f.was_alive:
            continue                                   # never in this campaign (an emergent faction that didn't)
        r = row(name)
        r.update({"alive": f.alive, "eliminated_turn": f.eliminated_turn, "emerged_turn": f.emerged_turn,
                  "start_regions": sim.start[name]["regions"]})
        peak, peak_t = sim.start[name]["regions"], 0
        for i, snap in enumerate(sim.timeline, 1):
            v = snap["factions"].get(name, {}).get("regions", 0)
            if v > peak:
                peak, peak_t = v, i
        r["peak_regions"], r["peak_turn"] = peak, peak_t
        for cp in checkpoints:
            snap = sim.timeline[min(cp, len(sim.timeline)) - 1]["factions"].get(name, {}) if sim.timeline else {}
            for k in CHECK_KEYS:
                r[f"{k}@{cp}"] = snap.get(k, 0)
    for name in list(per):
        if "alive" not in per[name]:
            del per[name]                              # rebels, or a faction that never took part
    return {"seed": seed, "stopped": stopped, "turns_run": sim.turn, "factions": per}


def _job(args):
    world, cfg, seed, turns, checkpoints = args
    return run_one(world, cfg, seed, turns, checkpoints)


def _q(xs: List[float], q: float) -> float:
    if not xs:
        return None
    xs = sorted(xs)
    i = (len(xs) - 1) * q
    lo, hi = int(i), min(len(xs) - 1, int(i) + 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (i - lo), 2)


def summarise(runs: List[dict], checkpoints: Sequence[int]) -> Dict[str, dict]:
    names = sorted({n for r in runs for n in r["factions"]})
    out = {}
    numeric = [f"{k}@{cp}" for cp in checkpoints for k in CHECK_KEYS] + [
        "wars_started", "wars_joined", "wars_received", "peace", "alliances", "conquests", "towns_lost",
        "battles_won", "battles_lost", "peak_regions", "peak_turn"]
    for n in names:
        rows = [r["factions"][n] for r in runs if n in r["factions"]]
        s = {"runs": len(rows), "start_regions": rows[0]["start_regions"],
             "survival_rate": round(sum(1 for x in rows if x["alive"]) / len(runs), 3)}
        for k in numeric:
            xs = [x.get(k, 0) for x in rows] + [0] * (len(runs) - len(rows)) if k.startswith("regions@") \
                else [x.get(k, 0) for x in rows]
            s[k] = {"median": _q(xs, 0.5), "p25": _q(xs, 0.25), "p75": _q(xs, 0.75),
                    "mean": round(statistics.fmean(xs), 2) if xs else None}
        for k in ("first_war_turn", "eliminated_turn", "emerged_turn"):
            xs = [x[k] for x in rows if x.get(k) is not None]
            s[k] = {"median": _q(xs, 0.5), "share": round(len(xs) / len(runs), 3)} if xs else None
        s["vassal_rate"] = round(sum(1 for x in rows if x.get("vassal_of")) / len(runs), 3)
        s["excommunicated_rate"] = round(sum(1 for x in rows if x.get("excommunicated")) / len(runs), 3)
        out[n] = s
    return out


def baseline(mod: Mod, runs: int = 20, turns: int = 50, seed: int = 0, campaign: Optional[str] = None,
             game: Optional[str] = None, cfg: Optional[SimConfig] = None, overrides: Optional[dict] = None,
             checkpoints: Sequence[int] = (10, 25, 50), jobs: int = 1, label: str = "",
             keep_runs: bool = False) -> dict:
    """Run seeds seed .. seed + runs - 1 and keep the spread of every faction's results."""
    cfg = cfg or SimConfig()
    campaign = campaign or mod.default_campaign()
    world = build_world(mod, campaign, game, cfg)
    apply_overrides(world, overrides)
    cps = sorted({min(int(c), turns) for c in checkpoints if int(c) > 0} | {turns})
    work = [(world, cfg, seed + i, turns, cps) for i in range(runs)]
    if jobs > 1:
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            results = list(ex.map(_job, work))
    else:
        results = [_job(w) for w in work]
    per = summarise(results, cps)
    out = {
        "format": FORMAT, "tool": "twex " + __version__, "label": label, "fidelity": FIDELITY,
        "mod": mod.root.name, "campaign": campaign, "game": world.game.id,
        "seeds": [seed, seed + runs - 1], "runs": runs, "turns": turns, "checkpoints": cps,
        "start_date": f"{world.start_year:g} {world.start_season}",
        "config": asdict(cfg), "overrides": overrides or {}, "files": _files(mod, campaign),
        "parts": dict(world.parts), "assumptions": list(world.assumptions),
        "stopped": {k: sum(1 for r in results if r["stopped"] == k) for k in {r["stopped"] for r in results}},
        "factions": per,
    }
    if keep_runs:
        out["per_run"] = results
    return out


def compare(a: dict, b: dict, key: str = "regions", top: int = 25) -> dict:
    """Where two baselines of the same start differ: each faction's median at the last checkpoint."""
    cp = min(a["turns"], b["turns"])
    k = f"{key}@{cp}"
    rows = []
    for n in sorted(set(a["factions"]) | set(b["factions"])):
        va = (a["factions"].get(n) or {}).get(k, {}) or {}
        vb = (b["factions"].get(n) or {}).get(k, {}) or {}
        ma, mb = va.get("median"), vb.get("median")
        if ma is None and mb is None:
            continue
        rows.append({"faction": n, "a": ma, "b": mb, "change": round((mb or 0) - (ma or 0), 2),
                     "survival_a": (a["factions"].get(n) or {}).get("survival_rate"),
                     "survival_b": (b["factions"].get(n) or {}).get("survival_rate")})
    rows.sort(key=lambda r: -abs(r["change"]))
    return {"measure": k, "a": a.get("label"), "b": b.get("label"), "factions": rows[:top],
            "same_files": a.get("files") == b.get("files"), "same_seeds": a.get("seeds") == b.get("seeds")}


SHEET_COLUMNS = ("faction", "turn", "towns_sim_median", "towns_sim_p25_p75", "towns_game", "money_sim_median",
                 "money_game", "income_sim_median", "income_game", "wars_started_sim_median", "wars_game",
                 "alive_sim_rate", "alive_game", "notes")


def sheet_csv(b: dict, factions: Optional[Sequence[str]] = None) -> str:
    """A sheet for numbers read from a real campaign of the same start, beside the baseline's."""
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(SHEET_COLUMNS)
    names = factions or sorted(b["factions"], key=lambda n: -b["factions"][n]["start_regions"])
    for n in names:
        s = b["factions"].get(n)
        if not s:
            continue
        for cp in b["checkpoints"]:
            t = s.get(f"regions@{cp}", {})
            wr.writerow([n, cp, t.get("median"), f"{t.get('p25')}-{t.get('p75')}", "",
                         s.get(f"money@{cp}", {}).get("median"), "", s.get(f"income@{cp}", {}).get("median"), "",
                         s["wars_started"]["median"] if cp == b["turns"] else "", "",
                         s["survival_rate"] if cp == b["turns"] else "", "", ""])
    return buf.getvalue()
