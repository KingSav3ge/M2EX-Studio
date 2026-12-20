"""The turn loop: economy, growth, recruitment, war and battles, and the parts
added in 0.6 (family and traits, agents, diplomacy offers, religion and
unrest, the Pope and the senate, missions, buildings by name, mercenaries,
fleets, hordes, emerging factions, forts and the campaign script's safe
subset).

A run is decided by its seed: the same mod, settings and seed give the same
campaign. Nothing here touches the mod's files.
"""
from __future__ import annotations

from collections import deque
import copy
import math
import random
from typing import Dict, List, Optional

from .. import __version__
from ..formats.strat import pair
from ..mod import Mod
from . import data as D
from .cai import CaiMixin
from .config import SimConfig
from .people import PeopleMixin
from .society import SocietyMixin
from .works import INCOME_CAPS, WALL_CAPS, WorksMixin
from .world import AGENT_KINDS, Character, FactionState, RegionState, Unit, World, build_world

FIDELITY = ("A strategic model run outside the game. It does not run the engine's AI, battles, campaign script "
            "or pathfinding. Use it to compare starts and changes with each other, not to predict a real campaign.")
SEASONS = ("summer", "winter")


class Simulation(PeopleMixin, SocietyMixin, WorksMixin, CaiMixin):
    def __init__(self, world: World, cfg: Optional[SimConfig] = None, seed: int = 0):
        self.w = world
        self.cfg = cfg or SimConfig()
        self.seed = seed
        self.rng = random.Random(seed)
        self.turn = 0
        self.events: List[dict] = []
        self.timeline: List[dict] = []
        self.thresholds = [p for _, p in world.game.settlement_levels]
        self.top = len(self.thresholds) - 1
        self.rix = {n: i for i, n in enumerate(world.regions)}
        self.owners: Dict[str, set] = {}
        for r in world.regions.values():
            self.owners.setdefault(r.owner, set()).add(r.name)
        self.index: Dict[str, List[Character]] = {}
        for c in world.characters.values():
            self.index.setdefault(c.faction, []).append(c)
        self.strength_cache: Dict[str, float] = {}
        self.req_cache: dict = {}
        self.cap_cache: dict = {}
        self.option_cache: dict = {}
        self.recruit_cache: dict = {}
        self.req_unread: set = set()
        self.navies: dict = {}
        self.cross_cache: dict = {}
        self.sea_factions: dict = {}
        self.level_index = {n: i for i, (n, _p) in enumerate(world.game.settlement_levels)}
        self.spied: set = set()
        self.diplomats: Dict[str, float] = {}
        self.merchant_money: Dict[str, int] = {}
        self.vassal_since: Dict[str, int] = {}
        self.blockaded: set = set()
        self.crusade: Optional[dict] = None
        self.papal_hits: set = set()
        self.script_done: set = set()
        self.peace_turn: Dict[tuple, int] = {}      # the campaign AI's ceasefire and alliance clocks
        self.allied_turn: Dict[tuple, int] = {}
        self.cai_seen: Dict[str, dict] = {}         # faction -> other -> its label's last decision
        self.cai_garrison: Dict[str, int] = {}
        self.ready = False
        num = world.db_num
        self.manhood = num("family_tree.age_of_manhood", 16)
        self.consent = num("family_tree.daughters_age_of_consent", 16)
        self.max_age = num("family_tree.max_age_before_death", num("family_tree.max_age", 90))
        self.max_marry = num("family_tree.max_age_for_marriage_for_male", 50)
        self.fertile_until = num("family_tree.daughters_retirement_age", 40)
        self.max_children = int(num("family_tree.max_number_of_children", 12))
        gi = world.grid_info
        self.map_grid = (gi["grid"], gi["w"], gi["h"]) if gi and gi.get("grid") is not None else None
        self.start = self.snapshot()

    # -- indexes -----------------------------------------------------------------------------
    def owned(self, name: str) -> List[RegionState]:
        names = self.owners.get(name, ())
        return [self.w.regions[n] for n in sorted(names, key=self.rix.__getitem__)]

    def set_owner(self, r: RegionState, new: str) -> None:
        self.owners.get(r.owner, set()).discard(r.name)
        r.owner = new
        self.owners.setdefault(new, set()).add(r.name)
        r.building = None
        r.pools = {}
        self.drop_cache(r)

    def members(self, name: str) -> List[Character]:
        lst = self.index.get(name, [])
        if len(lst) > 32 and sum(1 for c in lst if not c.alive) > len(lst) // 2:
            lst = self.index[name] = [c for c in lst if c.alive]
        return [c for c in lst if c.alive]

    # -- measures ----------------------------------------------------------------------------
    def power(self, u: Unit) -> float:
        s, c = u.stats, self.cfg
        skill = 1 + (s.attack + 0.3 * s.charge + s.armour + s.defence + 0.5 * s.shield) / c.stat_scale
        return u.soldiers * s.hit_points * max(0.1, skill) * (1 + s.morale / c.morale_scale) * (1 + c.exp_bonus * u.exp)

    def strength(self, units: List[Unit]) -> float:
        return sum(self.power(u) for u in units)

    def faction_units(self, name: str) -> List[Unit]:
        return [u for r in self.w.regions.values() for u in r.forces.get(name, ())]

    def fstrength(self, name: str) -> float:
        v = self.strength_cache.get(name)
        if v is None:
            if not self.strength_cache.get("\0all"):
                # one pass over the map for every faction (0.8.1: the campaign AI asks about many factions a turn);
                # each faction's units are added in the same order as faction_units, so the sums are the same
                acc: Dict[str, float] = {}
                for r in self.w.regions.values():
                    for g, units in r.forces.items():
                        t = acc.get(g, 0.0)
                        for u in units:
                            t += self.power(u)
                        acc[g] = t
                self.strength_cache.update(acc)
                self.strength_cache["\0all"] = 1.0
            v = self.strength_cache.get(name)
            if v is None:       # changed since the pass (a battle, a recruit): count it again on its own
                v = self.strength_cache[name] = self.strength(self.faction_units(name))
        return v

    def upkeep(self, name: str) -> int:
        free = 0
        if self.w.on("buildings"):
            f = self.w.factions[name]
            free = int(sum(self.cap_sum(r, f, "free_upkeep") for r in self.owned(name)))
        units = self.faction_units(name)
        if free:
            units = sorted(units, key=lambda u: -u.stats.upkeep)[free:]
        return round(sum(u.stats.upkeep for u in units) * self.w.unit_upkeep_mult)

    def at_war(self, name: str) -> bool:
        w = self.w
        return any(state == "war" and name in k and w.rebels not in k for k, state in w.relations.items())

    def income_of(self, r: RegionState) -> float:
        c, w = self.cfg, self.w
        f = w.factions[r.owner]
        farms = r.farm_level + self.cap_sum(r, f, "farming_level") + self.cap_sum(r, f, "farms")
        trade = c.trade_income * r.resources * (1 + 0.25 * r.level)
        if r.name in self.blockaded:
            trade *= 1 - c.blockade_loss
        extra = c.cap_income * sum(self.cap_sum(r, f, k) for k in INCOME_CAPS)
        inc = (c.tax_factor * r.population ** c.tax_power + c.farm_income * farms + trade
               + c.building_income * r.buildings + extra)
        gov = self.commander(r.owner, r)
        if gov is not None:
            inc *= 1 + c.management_bonus * max(-5, gov.a("management") + 0.5 * gov.a("trade"))
        if r.occupied:
            inc *= 0.3
        return inc * (c.castle_income_factor if r.castle else 1.0)

    def defence(self, r: RegionState) -> float:
        c = self.cfg
        f = self.w.factions[r.owner]
        levy = r.population * 0.015
        walls = 1 + c.wall_bonus_per_level * r.level + (c.castle_defence_bonus if r.castle else 0)
        walls += c.wall_bonus_per_cap * sum(self.cap_sum(r, f, k) for k in WALL_CAPS)
        if self.w.on("forts") and r.fort == r.owner and r.forces.get(r.owner):
            walls += c.fort_bonus
        units = r.forces.get(r.owner, [])
        return (self.strength(units) + levy) * walls * self.command_factor(r.owner, r)

    def command_factor(self, name: str, r: RegionState) -> float:
        if not r.chars:
            return 1.0
        g = self.commander(name, r)
        return 1 + self.cfg.command_bonus * max(-3, g.a("command") + 0.3 * g.a("morale")) if g else 1.0

    def date(self, turn: Optional[int] = None) -> Dict[str, object]:
        t = self.turn if turn is None else turn
        w = self.w
        first = SEASONS.index(w.start_season) if w.start_season in SEASONS else 0
        ypt = w.years_per_turn
        year = w.start_year + math.floor(t * ypt + (first * ypt if ypt < 1 else 0))
        return {"turn": t + 1, "year": int(year), "season": SEASONS[(first + t) % 2]}

    def log(self, kind: str, **data) -> None:
        self.events.append({"turn": self.turn + 1, "type": kind, **data})

    def snapshot(self) -> dict:
        out = {}
        w = self.w
        units_by: Dict[str, List[Unit]] = {}
        for r in w.regions.values():
            for name, stack in r.forces.items():
                units_by.setdefault(name, []).extend(stack)
        fam: Dict[str, int] = {}
        agents: Dict[str, int] = {}
        for c in w.characters.values():
            if c.alive:
                if c.family:
                    fam[c.faction] = fam.get(c.faction, 0) + 1
                elif c.kind in AGENT_KINDS:
                    agents[c.faction] = agents.get(c.faction, 0) + 1
        ships: Dict[str, int] = {}
        for fl in w.fleets:
            ships[fl.faction] = ships.get(fl.faction, 0) + len(fl.ships)
        for name, f in w.factions.items():
            units = units_by.get(name, [])
            mine = self.owned(name)
            row = {"alive": f.alive, "regions": len(mine), "money": f.money,
                   "units": len(units), "soldiers": sum(u.soldiers for u in units),
                   "strength": round(self.strength(units)), "income": f.income, "upkeep": f.upkeep,
                   "family": fam.get(name, 0), "agents": agents.get(name, 0), "ships": ships.get(name, 0)}
            if w.on("religion") and f.religion and mine:
                pop = sum(r.population for r in mine) or 1
                row["own_religion"] = round(sum(r.population * r.religions.get(f.religion, 0.0) for r in mine) / pop, 3)
            if w.on("unrest") and mine:
                row["order"] = round(sum(r.order for r in mine) / len(mine), 3)
            if w.on("pope") and f.religion and f.religion == self.pope_religion and name != w.pope:
                row["papal_standing"] = round(f.papal, 3)
                row["excommunicated"] = f.excommunicated
            if w.on("senate") and f.superfaction:
                row["senate_standing"] = round(f.senate, 3)
                row["civil_war"] = f.civil_war
            if name in w.vassals:
                row["vassal_of"] = w.vassals[name]
            if f.horde:
                row["horde"] = True
            out[name] = row
        return out

    # -- one faction's turn --------------------------------------------------------------------
    def faction_turn(self, f: FactionState) -> None:
        self.strength_cache = {}
        f.was_alive = True
        self.script_turn(f, "start")
        self.family_turn(f)
        if not f.alive:
            return
        self.economy(f)
        self.order_turn(f)
        if not f.alive:
            return
        self.develop(f)
        self.recruit(f)
        self.build_ships(f)
        self.hire(f)
        self.train_agents(f)
        self.diplomacy(f)
        self.offers(f)
        if not f.alive:
            return
        self.agents_turn(f)
        if not f.alive:
            return
        self.campaign(f)
        if f.alive:
            self.missions_turn(f)
            self.script_turn(f, "end")

    def economy(self, f: FactionState) -> None:
        w, c = self.w, self.cfg
        mine = self.owned(f.name)
        for r in mine:
            r.occupied = any(g != f.name and w.relation(f.name, g) == "war" for g in r.forces)
        f.income = round(sum(self.income_of(r) for r in mine)) + (0 if f.horde else f.kings_purse)
        if w.on("diplomacy"):
            partners = sum(1 for k in w.trade if f.name in k)
            f.income += round(f.income * c.trade_income * partners)
        f.upkeep = 0 if f.horde else self.upkeep(f.name)
        f.money += f.income - f.upkeep
        if f.money >= 0:
            return
        disbanded = 0
        stacks = [(r, u) for r in w.regions.values() for u in r.forces.get(f.name, ())]
        patch = D.truthy(w.caps.get("ai_disband_when_broke"))
        if patch:
            # the debt patch: up to three units a turn, mercenaries first, then the least experienced;
            # the last two units in a settlement stay
            stacks.sort(key=lambda ru: (not ru[1].merc, ru[1].exp, -ru[1].stats.upkeep))
        else:
            stacks.sort(key=lambda ru: -ru[1].stats.upkeep)
        for r, u in stacks:
            if f.upkeep <= f.income or (patch and disbanded >= 3):
                break
            if patch and r.owner == f.name and len(r.forces.get(f.name, ())) <= 2:
                continue
            r.forces[f.name].remove(u)
            if not r.forces[f.name]:
                del r.forces[f.name]
            f.upkeep -= round(u.stats.upkeep * w.unit_upkeep_mult)
            disbanded += 1
        if disbanded:
            self.strength_cache.pop(f.name, None)
            self.log("disband", faction=f.name, units=disbanded, money=f.money)

    def develop(self, f: FactionState) -> None:
        c = self.cfg
        named = self.w.on("buildings") and bool(self.w.chains)
        for r in sorted(self.owned(f.name), key=lambda r: -r.population):
            cap = self.thresholds[r.level + 1] * 1.25 if r.level < self.top else c.top_level_capacity
            rate = c.growth_base + c.growth_per_farm * r.farm_level - c.growth_squalor * (r.population / cap)
            if named:
                rate += c.cap_growth * (self.cap_sum(r, f, "population_growth_bonus")
                                        + 0.5 * self.cap_sum(r, f, "population_health_bonus"))
            r.population = max(100, int(r.population * (1 + max(-0.02, min(0.05, rate)))))
            if r.level < self.top and r.population >= self.thresholds[r.level + 1]:
                costs = c.upgrade_costs
                cost = round(costs[min(r.level + 1, len(costs) - 1)] * self.w.building_cost_mult)
                if f.money - cost >= c.reserve:
                    f.money -= cost
                    r.level += 1
                    self.drop_cache(r)
                    self.log("upgrade", faction=f.name, region=r.name, level=self.w.game.settlement_levels[r.level][0])
                    continue
            if named:
                self.construct(f, r)
                continue
            cost = round(c.building_cost * (r.level + 1) * self.w.building_cost_mult)
            if r.buildings < c.max_buildings_per_level * (r.level + 1) and f.money - cost >= 2 * c.reserve:
                f.money -= cost
                r.buildings += 1

    def recruit(self, f: FactionState) -> None:
        c, w = self.cfg, self.w
        roster = w.rosters.get(f.name) or []
        if not roster or f.horde:
            return
        upkeep, bought, spent = f.upkeep, 0, 0

        def frontier(r: RegionState) -> bool:
            return any(w.regions[n].owner != f.name for n in r.neighbours)

        slots_db = int(w.db_num("recruitment.recruitment_slots", c.recruit_slots_base))
        for r in sorted(self.owned(f.name), key=lambda r: (not frontier(r), -r.level)):
            from_buildings = self.building_roster(f, r)
            if from_buildings is not None:
                self.refill_pools(f, r, from_buildings)
                allowed = [w.unit_types[u] for u, *_ in from_buildings if not w.unit_types[u].is_ship]
                slots = max(1, slots_db + int(self.cap_sum(r, f, "recruitment_slots")))
            else:
                allowed = roster[:max(1, math.ceil(len(roster) * (r.level + 1) / (self.top + 1)))]
                slots = c.recruit_slots_base + (r.level // 2) * c.recruit_slots_per_two_levels
            for _ in range(slots):
                options, weights = [], []
                for u in allowed:
                    if from_buildings is not None and r.pools.get(u.type, 0) < 1:
                        continue
                    cost = round(u.cost * w.unit_cost_mult)
                    keep = round(u.upkeep * w.unit_upkeep_mult)
                    men = max(1, round(u.soldiers * c.unit_scale))
                    if cost > f.money - c.reserve or upkeep + keep > c.upkeep_cap * f.income:
                        continue
                    if w.game.recruits_drain_population and r.population - men < 400:
                        continue
                    unit = Unit(type=u.type, stats=u, soldiers=men, full=men)
                    options.append((unit, cost, keep))
                    weights.append(self.power(unit) / (cost + 8 * keep + 1))
                if not options:
                    break
                unit, cost, keep = self.rng.choices(options, weights)[0]
                r.forces.setdefault(f.name, []).append(unit)
                if from_buildings is not None:
                    r.pools[unit.type] -= 1
                f.money -= cost
                upkeep += keep
                bought += 1
                spent += cost
                if w.game.recruits_drain_population:
                    r.population -= unit.soldiers
        if bought:
            f.upkeep = upkeep
            self.strength_cache.pop(f.name, None)
            self.log("recruit", faction=f.name, units=bought, spent=spent)

    def frontier_targets(self, name: str, include_neutral: bool = False) -> List[RegionState]:
        w = self.w
        seen, out = set(), []
        for r in self.owned(name):
            for n in sorted(r.neighbours) + sorted(r.sea_neighbours):
                t = w.regions[n]
                if n in seen or t.owner == name:
                    continue
                rel = w.relation(name, t.owner)
                if rel == "war" or (include_neutral and rel == "neutral"):
                    seen.add(n)
                    out.append(t)
        return out

    def threatened(self, name: str, r: RegionState) -> bool:
        w = self.w
        for n in r.neighbours:
            t = w.regions[n]
            if t.owner != w.rebels and w.relation(name, t.owner) == "war" and t.forces.get(t.owner):
                return True
        return False

    def targets(self, name: str, r: RegionState) -> List[RegionState]:
        w = self.w
        near = [w.regions[n] for n in sorted(r.neighbours)]
        if r.sea_neighbours and w.on("fleets"):
            near += [w.regions[n] for n, sea in sorted(r.sea_neighbours.items())
                     if n not in r.neighbours and self.can_cross(name, sea)]
        if r.owner != name:
            near.insert(0, r)
        return [t for t in near if t.owner != name and w.relation(name, t.owner) == "war"]

    def diplomacy(self, f: FactionState) -> None:
        w, c = self.w, self.cfg
        if w.on("cai") and f.name in w.labels:
            self.cai_diplomacy(f)
            return
        mine = self.owned(f.name)
        has_target = any(self.targets(f.name, r) for r in mine)
        beside = sorted({w.regions[n].owner for r in mine for n in r.neighbours} - {f.name, w.rebels})
        k = f.cai if self.w.on("cai_scale") else {}
        if self.rng.random() < (c.war_chance if has_target else 5 * c.war_chance) * k.get("war_chance", 1.0):
            own = self.fstrength(f.name)
            neutral = []
            for g in beside:
                if w.relation(f.name, g) != "neutral" or w.vassals.get(g) == f.name or w.vassals.get(f.name) == g:
                    continue
                if self.senate_keeps_peace(f.name, g):
                    continue
                if w.on("pope") and w.pope in (f.name, g) and not (w.factions[g].excommunicated or f.excommunicated):
                    continue
                pref = k.get("religion", {}).get(w.factions[g].religion, 1.0) if k else 1.0
                neutral.append((self.fstrength(g) * (1.3 - 0.6 * w.attitude.get((f.name, g), 0.0)) / pref
                                if w.on("diplomacy") else self.fstrength(g) / pref, g))
            if neutral:
                theirs, g = min(neutral)
                if own >= c.war_ratio * k.get("war_ratio", 1.0) * theirs:
                    self.set_relation(f.name, g, "war")
                    self.log("war", faction=f.name, against=g)
                    self.call_allies(f.name, g)
                    if w.on("diplomacy"):
                        self.adjust_attitude(g, f.name, -0.5)
        for (a, b), state in sorted(w.relations.items()):
            if state != "war" or f.name not in (a, b) or w.rebels in (a, b):
                continue
            other = b if a == f.name else a
            there = w.factions.get(other)
            if self.crusade and other == self.crusade.get("target") and f.name in self.crusade.get("joined", ()):
                continue
            if other not in beside and there and there.alive and not there.horde and self.rng.random() < c.peace_chance * k.get("peace", 1.0):
                self.set_relation(a, b, "neutral")
                self.log("peace", faction=f.name, with_faction=other)

    def step_towards(self, start: str, goal, through_own: Optional[str], sea_for: Optional[str] = None) -> Optional[str]:
        """The first step on the shortest way from start to a region that passes goal()."""
        w = self.w
        seen = {start}
        queue = deque([(start, None)])
        while queue:
            name, first = queue.popleft()
            if name != start and goal(w.regions[name]):
                return first
            r = w.regions[name]
            nxt = sorted(r.neighbours)
            if sea_for and r.sea_neighbours:
                nxt += [n for n, sea in sorted(r.sea_neighbours.items()) if self.can_cross(sea_for, sea)]
            for n in nxt:
                if n in seen or (through_own and w.regions[n].owner != through_own):
                    continue
                seen.add(n)
                queue.append((n, first or n))
        return None

    def campaign(self, f: FactionState) -> None:
        w, c = self.w, self.cfg
        need = c.attack_ratio.get(f.ai_military, c.attack_ratio["default"])
        if w.on("cai_scale"):
            need *= f.cai.get("attack_ratio", 1.0)
        info = w.info.get(f.name.lower())
        sea = f.name if w.on("fleets") and any(fl.faction == f.name for fl in w.fleets) else None
        crusader = bool(self.crusade and f.name in self.crusade.get("joined", ()))
        # an enemy army inside our own lands comes first
        for r in self.owned(f.name):
            for g in sorted(r.forces):
                if g == f.name or g not in r.forces or w.relation(f.name, g) != "war":
                    continue
                home = r.forces.get(f.name)
                if home and self.strength(home) * self.command_factor(f.name, r) >= 0.8 * self.strength(r.forces[g]):
                    self.field_battle(f.name, g, r)
        for name in sorted((n for n, r in w.regions.items() if r.forces.get(f.name)), key=self.rix.__getitem__):
            if not f.alive:
                return
            r = w.regions[name]
            stack = r.forces.get(f.name) or []
            keep = max(0, c.garrison_units + self.cai_garrison.get(f.name, 0))
            marching = sorted(stack, key=self.power)[keep:] if r.owner == f.name else list(stack)
            if not marching:
                continue
            force = self.strength(marching) * self.command_factor(f.name, r)
            if crusader:
                force *= 1 + c.crusade_bonus
            targets = self.targets(f.name, r)
            if r.owner == f.name:
                threats = [t for t in targets if t.owner != w.rebels and t.forces.get(t.owner)]
                if threats:
                    targets = threats
            need_here = need
            if f.horde and not targets:
                # a horde with no enemy beside it picks the weakest settlement near it and declares war
                near = [w.regions[n] for n in sorted(r.neighbours) if w.regions[n].owner != f.name]
                if near:
                    t = min(near, key=lambda t: (self.defence(t), t.name))
                    if t.owner != w.rebels and w.relation(f.name, t.owner) != "war":
                        self.set_relation(f.name, t.owner, "war")
                        self.log("war", faction=f.name, against=t.owner, horde=True)
                    targets, need_here = [t], min(need, 0.9)
            options = []
            for t in targets:
                odds = force / max(1.0, self.defence(t))
                if w.on("cai"):
                    odds *= need_here / self.cai_need(f, t.owner, need_here)
                if (f.name, t.name) in self.spied:
                    odds *= 1 + c.spy_attack_bonus
                if t is not r and t.name not in r.neighbours:
                    odds *= c.landing_penalty * (1.1 if info and info.prefers_naval else 1.0)
                if crusader and t.name == self.crusade.get("region"):
                    odds *= 1.3
                options.append((odds, t.name))
            if options:
                ratio, target = max(options)
                if ratio >= need_here:
                    self.battle(f, marching, r, w.regions[target])
                    continue
                if f.horde or r.owner == f.name:
                    continue
            if f.horde:
                continue
            if r.owner != f.name:
                step = self.step_towards(name, lambda t: t.owner == f.name, None, sea)
            else:
                step = self.step_towards(name, lambda t: bool(self.targets(f.name, t)), f.name, sea)
            if step:
                self.move(f.name, marching, r, w.regions[step])

    def move(self, name: str, units: List[Unit], src: RegionState, dst: Optional[RegionState]) -> None:
        gone = {id(u) for u in units}
        src.forces[name] = [u for u in src.forces.get(name, []) if id(u) not in gone]
        if not src.forces[name]:
            del src.forces[name]
        if units and dst is not None:
            dst.forces.setdefault(name, []).extend(units)
            if src.chars.get(name):
                g = self.commander(name, src)
                if g is not None and (src.owner != name or len(src.chars.get(name, ())) > 1
                                      or not src.forces.get(name)):
                    self.place(g, dst.name)

    def take_losses(self, units: List[Unit], share: float) -> int:
        lost = 0
        for u in units:
            hit = min(u.soldiers, int(u.soldiers * min(1.0, share * self.rng.uniform(0.7, 1.3))))
            u.soldiers -= hit
            lost += hit
        return lost

    def survivors(self, units: List[Unit]) -> List[Unit]:
        return [u for u in units if u.soldiers >= max(1, self.cfg.unit_break_share * u.full)]

    def generals_after(self, winner: str, loser: str, wr: RegionState, lr: RegionState) -> None:
        """The beaten commander may die, the winner may grow in command."""
        c, rng = self.cfg, self.rng
        wg = self.commander(winner, wr) if wr.chars.get(winner) else None
        lg = self.commander(loser, lr) if lr.chars.get(loser) else None
        if wg is not None:
            if rng.random() < c.command_gain_chance:
                wg.attrs["command"] = min(10, wg.a("command") + 1)
            if rng.random() < c.general_death_winner:
                self.kill(wg, "battle")
        if lg is not None and rng.random() < c.general_death_loser * (0.5 if lg.role else 1.0):
            self.kill(lg, "battle")

    def field_battle(self, owner: str, intruder: str, r: RegionState) -> None:
        """The owner's army attacks enemies standing in its own region."""
        c, rng, w = self.cfg, self.rng, self.w
        home, them = r.forces.get(owner, []), r.forces.get(intruder, [])
        a = self.strength(home) * self.command_factor(owner, r)
        d = self.strength(them) * self.command_factor(intruder, r)
        ra, rd = a * rng.lognormvariate(0, c.battle_sigma), d * rng.lognormvariate(0, c.battle_sigma)
        won = ra > rd
        hi, lo = (ra, rd) if won else (rd, ra)
        wl = min(0.8, c.winner_loss_factor * (lo / max(hi, 1e-9)) ** 1.5)
        ll = rng.uniform(c.loser_loss_min, 1.0)
        a_lost = self.take_losses(home, wl if won else ll)
        d_lost = self.take_losses(them, ll if won else wl)
        for name, stack in ((owner, home), (intruder, them)):
            left = self.survivors(stack)
            if left:
                r.forces[name] = left
            else:
                r.forces.pop(name, None)
        self.generals_after(owner if won else intruder, intruder if won else owner, r, r)
        if won and intruder in r.forces:
            refuge = [n for n in sorted(r.neighbours) if w.regions[n].owner == intruder]
            stack = r.forces.pop(intruder)
            if refuge:
                w.regions[refuge[0]].forces.setdefault(intruder, []).extend(stack)
        self.log("battle", attacker=owner, defender=intruder, region=r.name, origin=r.name,
                 attacker_strength=round(a), defender_strength=round(d), winner=owner if won else intruder,
                 attacker_losses=a_lost, defender_losses=d_lost, captured=False, field=True)
        self.strength_cache.pop(owner, None)
        self.strength_cache.pop(intruder, None)
        lf = w.factions.get(intruder)
        if won and lf and lf.horde and lf.alive and not any(intruder in x.forces for x in w.regions.values()):
            self.eliminate(lf, owner, "horde destroyed")

    def battle(self, f: FactionState, marching: List[Unit], src: RegionState, dst: RegionState) -> None:
        w, c, rng = self.w, self.cfg, self.rng
        owner = dst.owner
        defenders = list(dst.forces.get(owner, []))
        a = self.strength(marching) * self.command_factor(f.name, src)
        if self.crusade and f.name in self.crusade.get("joined", ()):
            a *= 1 + c.crusade_bonus
        if (f.name, dst.name) in self.spied:
            a *= 1 + c.spy_attack_bonus
        if dst is not src and dst.name not in src.neighbours:
            a *= c.landing_penalty
        d = self.defence(dst)
        ra, rd = a * rng.lognormvariate(0, c.battle_sigma), d * rng.lognormvariate(0, c.battle_sigma)
        won = ra > rd
        hi, lo = (ra, rd) if won else (rd, ra)
        winner_loss = min(0.8, c.winner_loss_factor * (lo / max(hi, 1e-9)) ** 1.5)
        loser_loss = rng.uniform(c.loser_loss_min, 1.0)
        a_lost = self.take_losses(marching, winner_loss if won else loser_loss)
        d_lost = self.take_losses(defenders, loser_loss if won else winner_loss)
        a_left, d_left = self.survivors(marching), self.survivors(defenders)
        for u in (a_left if won else d_left):
            u.exp = min(9, u.exp + 1)
        attacker_general = self.commander(f.name, src) if src.chars.get(f.name) else None
        self.move(f.name, marching, src, None)
        dst.forces.pop(owner, None)
        self.strength_cache.pop(f.name, None)
        self.strength_cache.pop(owner, None)
        self.log("battle", attacker=f.name, defender=owner, region=dst.name, origin=src.name,
                 attacker_strength=round(a), defender_strength=round(d), winner=f.name if won else owner,
                 attacker_losses=a_lost, defender_losses=d_lost, captured=won)
        self.papal_battle(f.name, owner, won)
        if not won:
            if d_left:
                dst.forces[owner] = d_left
            if a_left:
                src.forces.setdefault(f.name, []).extend(a_left)
            self.generals_after(owner, f.name, dst, src)
            return
        refuge = [w.regions[n] for n in sorted(dst.neighbours) if w.regions[n].owner == owner]
        if d_left and refuge:
            refuge[0].forces.setdefault(owner, []).extend(d_left)
        self.evacuate(dst, owner, "settlement taken")
        self.set_owner(dst, f.name)
        dst.taken_turn = self.turn
        dst.population = max(100, int(dst.population * (1 - c.sack_population_loss)))
        dst.buildings = int(dst.buildings * 0.8)
        for chain in sorted(dst.named):
            if rng.random() < 0.2:
                dst.named[chain] -= 1
                if dst.named[chain] < 0:
                    del dst.named[chain]
        if a_left:
            dst.forces.setdefault(f.name, []).extend(a_left)
            if attacker_general is not None and attacker_general.alive and \
                    (src.owner != f.name or len(src.chars.get(f.name, ())) > 1):
                self.place(attacker_general, dst.name)
        self.log("conquest", faction=f.name, region=dst.name, taken_from=owner)
        if f.horde:
            self.settle_horde(f, dst)
        self.generals_after(f.name, owner, dst, dst)
        loser = w.factions.get(owner)
        if loser and owner != w.rebels and loser.alive and not self.owned(owner):
            self.no_land(loser, f.name)

    def evacuate(self, r: RegionState, owner: str, why: str) -> None:
        """The owner's characters leave a lost settlement for the nearest of its own,
        or go to court when it has none near; agents with nowhere to go are lost."""
        w = self.w
        refuge = [n for n in sorted(r.neighbours) if w.regions[n].owner == owner]
        home = refuge[0] if refuge else self.capital(w.factions[owner]) or None
        for x in list(r.chars.get(owner, ())):
            if home and home != r.name:
                self.place(x, home)
            elif x.family:
                self.place(x, None)
            else:
                self.kill(x, why)

    def eliminate(self, f: FactionState, by: Optional[str], why: str) -> None:
        w = self.w
        if not f.alive:
            return
        f.alive = False
        f.horde = False
        f.eliminated_turn = self.turn + 1
        f.gone = why
        for r in self.owned(f.name):
            r.forces.pop(f.name, None)
            self.set_owner(r, w.rebels)
            self.spawn_units(w.rebels, r, 2, "rebels")
        for r in w.regions.values():
            r.forces.pop(f.name, None)
        for x in list(self.members(f.name)):
            self.kill_quietly(x)
        w.fleets = [fl for fl in w.fleets if fl.faction != f.name]
        w.vassals.pop(f.name, None)
        for sub in [s for s, o in w.vassals.items() if o == f.name]:
            del w.vassals[sub]
        self.strength_cache.pop(f.name, None)
        self.log("eliminated", faction=f.name, by=by or "", why=why)

    def rebels_turn(self) -> None:
        g = self.cfg.rebel_garrison_growth
        if g <= 0:
            return
        for r in self.owned(self.w.rebels):
            for u in r.forces.get(self.w.rebels, []):
                u.soldiers = min(u.full, u.soldiers + max(1, int(u.full * g)))

    # -- the run ---------------------------------------------------------------------------
    def setup(self) -> None:
        """Before the first turn: dormant factions sleep, hordes march, the script's
        opening lines run, and every faction has a leader and an heir."""
        if self.ready:
            return
        self.ready = True
        w = self.w
        self.start_hordes()
        self.script_start()
        for f in w.factions.values():
            if f.alive and f.name != w.rebels:
                self.succession(f)
        self.start = self.snapshot()

    def run(self, turns: int, timeline: bool = False) -> str:
        w = self.w
        self.setup()
        stopped = "turn limit"
        for _ in range(turns):
            if w.end_year is not None and self.date()["year"] > w.end_year:
                stopped = "end date"
                break
            self.spied = set()
            self.diplomats = {}
            self.merc_round()
            self.naval_round()
            for f in list(w.factions.values()):
                if f.alive and f.name != w.rebels:
                    self.faction_turn(f)
            self.pope_turn()
            self.jihad_turn()
            self.senate_turn()
            self.rebels_turn()
            if timeline:
                self.timeline.append({**self.date(), "factions": self.snapshot()})
            self.turn += 1
            alive = [f for f in w.factions.values() if f.alive and f.name != w.rebels]
            if self.cfg.stop_when_one_left and len(alive) <= 1:
                stopped = "one faction left"
                break
        return stopped

    def ranking(self) -> List[dict]:
        snap = self.snapshot()
        rows = []
        for name, s in snap.items():
            f = self.w.factions[name]
            if name == self.w.rebels or (not self.start[name]["regions"] and not s["regions"] and not f.was_alive):
                continue
            row = {"faction": name, **s, "start_regions": self.start[name]["regions"],
                   "eliminated_turn": f.eliminated_turn}
            if f.gone and not f.alive:
                row["gone"] = f.gone
            if f.emerged_turn:
                row["emerged_turn"] = f.emerged_turn
            rows.append(row)
        rows.sort(key=lambda r: (-r["regions"], -r["strength"], r["faction"]))
        return rows


def apply_overrides(world: World, overrides: Optional[dict]) -> None:
    """What-if changes to the starting position, without editing the mod."""
    if not overrides:
        return
    unknown = sorted(set(overrides) - {"factions", "regions", "relations"})
    if unknown:
        raise ValueError("unknown override sections: " + ", ".join(unknown))
    for name, change in (overrides.get("factions") or {}).items():
        f = world.factions.get(name)
        if f is None:
            raise ValueError(f"override: no faction {name!r}")
        for k, v in change.items():
            if k in ("money", "kings_purse"):
                setattr(f, k, int(v))
            elif k == "ai_military":
                f.ai_military = str(v).lower()
            elif k == "religion":
                f.religion = str(v).lower()
            elif k == "papal_standing":
                f.papal = max(0.0, min(1.0, float(v)))
            elif k == "excommunicated":
                f.excommunicated = bool(v)
            else:
                raise ValueError(f"override: factions can set money, kings_purse, ai_military, religion, "
                                 f"papal_standing or excommunicated, not {k!r}")
    for name, change in (overrides.get("regions") or {}).items():
        r = world.regions.get(name)
        if r is None:
            raise ValueError(f"override: no region {name!r}")
        for k, v in change.items():
            if k == "owner":
                if v not in world.factions:
                    raise ValueError(f"override: no faction {v!r}")
                if v != r.owner:
                    r.forces.pop(r.owner, None)
                r.owner = v
            elif k in ("population", "level", "farm_level", "resources", "buildings"):
                setattr(r, k, int(v))
            elif k == "castle":
                r.castle = bool(v)
            elif k == "religions":
                if not isinstance(v, dict):
                    raise ValueError("override: a region's religions are {religion: share}")
                total = sum(float(x) for x in v.values()) or 1.0
                r.religions = {str(a).lower(): float(b) / total for a, b in v.items() if float(b) > 0}
            else:
                raise ValueError(f"override: regions can't set {k!r}")
    for row in overrides.get("relations") or []:
        if len(row) != 3 or row[2] not in ("war", "allied", "neutral"):
            raise ValueError("override: relations are [faction, faction, war|allied|neutral]")
        for name in row[:2]:
            if name not in world.factions:
                raise ValueError(f"override: no faction {name!r}")
        world.relations[pair(row[0], row[1])] = row[2]


def _result(sim: Simulation, stopped: str, turns: int, events: bool, timeline: bool) -> dict:
    counts: Dict[str, int] = {}
    for e in sim.events:
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    ranking = sim.ranking()
    out = {
        "tool": "twex " + __version__, "kind": "campaign_simulation", "fidelity": FIDELITY,
        "game": sim.w.game.id, "campaign": sim.w.campaign, "seed": sim.seed,
        "turns_asked": turns, "turns_run": sim.turn, "stopped": stopped,
        "start_date": sim.date(0), "end_date": sim.date(max(0, sim.turn - 1)),
        "leader": ranking[0]["faction"] if ranking else None,
        "ranking": ranking, "event_counts": counts, "parts": dict(sim.w.parts),
        "assumptions": list(sim.w.assumptions) + _run_notes(sim),
    }
    if events:
        out["events"] = sim.events
    if timeline:
        out["timeline"] = sim.timeline
    return out


def _run_notes(sim: Simulation) -> List[str]:
    out = []
    if sim.req_unread:
        out.append(f"{len(sim.req_unread)} different building requirements have conditions the model can't test "
                   "(such as event counters) and were read as not met")
    return out


def simulate(mod: Mod, campaign: Optional[str] = None, game: Optional[str] = None, turns: int = 50,
             seed: int = 0, cfg: Optional[SimConfig] = None, overrides: Optional[dict] = None,
             adjacency: str = "auto", links=None, events: bool = True, timeline: bool = False,
             world: Optional[World] = None) -> dict:
    """Run one campaign and return it as plain data."""
    cfg = cfg or SimConfig()
    if turns < 1:
        raise ValueError("turns must be at least 1")
    if world is None:
        world = build_world(mod, campaign, game, cfg, adjacency, links)
        apply_overrides(world, overrides)
    sim = Simulation(world, cfg, seed)
    stopped = sim.run(turns, timeline=timeline)
    return _result(sim, stopped, turns, events, timeline)


BATCH_MEANS = ("family", "agents", "ships", "own_religion", "order", "papal_standing")


def run_batch(mod: Mod, runs: int = 20, campaign: Optional[str] = None, game: Optional[str] = None,
              turns: int = 50, seed: int = 0, cfg: Optional[SimConfig] = None,
              overrides: Optional[dict] = None, adjacency: str = "auto", links=None) -> dict:
    """Run the same start with seeds seed, seed + 1, ... and add the campaigns up."""
    cfg = cfg or SimConfig()
    if runs < 1:
        raise ValueError("runs must be at least 1")
    base = build_world(mod, campaign, game, cfg, adjacency, links)
    apply_overrides(base, overrides)
    per: Dict[str, dict] = {}
    stopped: Dict[str, int] = {}
    totals: Dict[str, int] = {}
    turns_run = 0
    for i in range(runs):
        res = simulate(mod, turns=turns, seed=seed + i, cfg=cfg, events=False, world=copy.deepcopy(base))
        stopped[res["stopped"]] = stopped.get(res["stopped"], 0) + 1
        turns_run += res["turns_run"]
        for k, v in res["event_counts"].items():
            totals[k] = totals.get(k, 0) + v
        for row in res["ranking"]:
            p = per.setdefault(row["faction"], {"start_regions": row["start_regions"], "regions": [], "money": [],
                                                "strength": [], "survived": 0, "led": 0, "out": [], "runs": 0,
                                                "emerged": 0, "excommunicated": 0, "horde": 0,
                                                **{k: [] for k in BATCH_MEANS}})
            p["runs"] += 1
            p["regions"].append(row["regions"])
            p["money"].append(row["money"])
            p["strength"].append(row["strength"])
            p["survived"] += 1 if row["alive"] else 0
            p["led"] += 1 if row["faction"] == res["leader"] else 0
            p["emerged"] += 1 if row.get("emerged_turn") else 0
            p["excommunicated"] += 1 if row.get("excommunicated") else 0
            p["horde"] += 1 if row.get("horde") else 0
            for k in BATCH_MEANS:
                if k in row:
                    p[k].append(row[k])
            if row["eliminated_turn"]:
                p["out"].append(row["eliminated_turn"])

    def mean(xs):
        return round(sum(xs) / len(xs), 2) if xs else None

    factions = []
    for name, p in per.items():
        # a faction that took part in only some runs (it emerged in them) holds nothing in the others
        regions = p["regions"] + [0] * (runs - p["runs"])
        row = {
            "faction": name, "start_regions": p["start_regions"], "survival_rate": round(p["survived"] / runs, 3),
            "lead_rate": round(p["led"] / runs, 3), "regions_mean": mean(regions),
            "regions_min": min(regions), "regions_max": max(regions), "money_mean": mean(p["money"]),
            "strength_mean": mean(p["strength"]), "eliminated_turn_mean": mean(p["out"])}
        for k in BATCH_MEANS:
            if p[k]:
                row[k + "_mean"] = mean(p[k])
        for k in ("emerged", "excommunicated", "horde"):
            if p[k]:
                row[k + "_rate"] = round(p[k] / runs, 3)
        factions.append(row)
    factions.sort(key=lambda r: (-r["regions_mean"], r["faction"]))
    return {
        "tool": "twex " + __version__, "kind": "campaign_simulation_batch", "fidelity": FIDELITY,
        "game": base.game.id, "campaign": base.campaign, "runs": runs, "first_seed": seed, "turns_asked": turns,
        "turns_run_mean": round(turns_run / runs, 2), "stopped": stopped,
        "events_per_run": {k: round(v / runs, 2) for k, v in sorted(totals.items())},
        "factions": factions, "parts": dict(base.parts), "assumptions": base.assumptions,
    }
