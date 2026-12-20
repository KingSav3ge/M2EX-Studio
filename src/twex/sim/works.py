"""Buildings by name, recruit pools, mercenaries, fleets and the campaign
script's safe subset.

Buildings come from export_descr_buildings.txt (costs, turns, settlement
levels, requirements and capabilities), mercenaries from descr_mercenaries.txt
and the script from campaign_script.txt as data.parse_campaign_script reads
it. The choices the AI makes with them are the model's own.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from . import data as D
from .world import FactionState, Fleet, RegionState, Unit

INCOME_CAPS = ("trade_base_income_bonus", "income_bonus", "taxable_income_bonus", "trade_level_bonus",
               "mine_resource")
WALL_CAPS = ("wall_level", "tower_level", "gate_strength", "gate_defences")


class WorksMixin:
    # -- buildings ------------------------------------------------------------------------
    def levels_of(self, r: RegionState) -> List[D.BuildingLevel]:
        out = []
        for chain, i in r.named.items():
            ch = self.w.chains.get(chain)
            if ch and 0 <= i < len(ch.levels):
                out.append(ch.levels[i])
        return out

    def _req(self, req: str, f: FactionState, r: RegionState) -> bool:
        if not req:
            return True
        cache = self.req_cache.setdefault(r.name, {})
        key = (req, f.name)
        hit = cache.get(key)
        if hit is None:
            ok, understood = D.requirement_holds(req, f.name.lower(), f.culture, r.resource_names,
                                                 r.religions, set(r.named))
            if not understood:
                self.req_unread.add(req)
            hit = cache[key] = ok
        return hit

    def cap_holds(self, cap: D.Capability, f: FactionState, r: RegionState) -> bool:
        return self._req(cap.requires, f, r)

    def cap_sum(self, r: RegionState, f: FactionState, key: str) -> float:
        if not r.named or not self.w.on("buildings"):
            return 0.0
        sums = self.cap_cache.get(r.name)
        if sums is None or sums[0] != f.name:
            totals: Dict[str, float] = {}
            for lv in self.levels_of(r):
                for cap in lv.caps:
                    if cap.key != "recruit" and self.cap_holds(cap, f, r):
                        totals[cap.key] = totals.get(cap.key, 0.0) + cap.amount
            sums = self.cap_cache[r.name] = (f.name, totals)
        return sums[1].get(key, 0.0)

    def cap_sum_faction(self, f: FactionState, key: str) -> float:
        return sum(self.cap_sum(r, f, key) for r in self.owned(f.name))

    def level_allowed(self, lv: D.BuildingLevel, f: FactionState, r: RegionState) -> bool:
        if lv.settlement_min in self.level_index and r.level < self.level_index[lv.settlement_min]:
            return False
        if lv.kind == "castle" and not r.castle or lv.kind == "city" and r.castle:
            return False
        return self._req(lv.requires, f, r)

    def build_options(self, f: FactionState, r: RegionState) -> list:
        """What the settlement could build next, with what each level offers; kept until the settlement changes."""
        hit = self.option_cache.get(r.name)
        if hit is not None and hit[0] == f.name:
            return hit[1]
        out = []
        for chain in self.w.chains.values():
            i = r.named.get(chain.name, -1) + 1
            if i >= len(chain.levels):
                continue
            lv = chain.levels[i]
            if lv.cost <= 0 or not self.level_allowed(lv, f, r):
                continue
            income = order = walls = recruits = faith = growth = 0.0
            for cap in lv.caps:
                if cap.requires and not self.cap_holds(cap, f, r):
                    continue
                if cap.key in INCOME_CAPS or cap.key in ("farming_level", "farms"):
                    income += cap.amount
                elif cap.key in ("law_bonus", "happiness_bonus"):
                    order += cap.amount
                elif cap.key in WALL_CAPS:
                    walls += cap.amount
                elif cap.key == "recruit":
                    recruits = 1.0
                elif cap.key == "religion_level":
                    faith += cap.amount
                elif cap.key == "population_growth_bonus":
                    growth += cap.amount
            out.append((chain.name, i, lv, income, order, walls, recruits, faith, growth))
        self.option_cache[r.name] = (f.name, out)
        return out

    def construct(self, f: FactionState, r: RegionState) -> bool:
        """Carry on with the settlement's building, or start the most useful one it can afford."""
        c, w = self.cfg, self.w
        if r.building:
            chain, i, left = r.building
            if left > 1:
                r.building = (chain, i, left - 1)
                return True
            r.named[chain] = i
            r.buildings = max(r.buildings, len(r.named))
            r.building = None
            self.drop_cache(r)
            self.log("built", faction=f.name, region=r.name, building=w.chains[chain].levels[i].name)
            return True
        options = []
        at_war = self.at_war(f.name)
        for chain, i, lv, income, order, walls, recruits, faith, growth in self.build_options(f, r):
            cost = round(lv.cost * w.building_cost_mult)
            if f.money - cost < 2 * c.reserve:
                continue
            value = (1.0 + 3 * income + (2 * order if r.order < 1.0 else 0) + (2 * walls if at_war else 0)
                     + recruits * (0.3 if at_war else 0.1) + 0.5 * faith + 0.5 * growth)
            options.append((value / (cost + 1) * 1000, -i, chain, i, lv, cost))
        if not options:
            return False
        options.sort(key=lambda o: (-o[0], o[1], o[2]))
        _v, _neg, chain, i, lv, cost = options[0]
        f.money -= cost
        r.building = (chain, i, lv.turns)
        return True

    def drop_cache(self, r: RegionState) -> None:
        self.req_cache.pop(r.name, None)
        self.cap_cache.pop(r.name, None)
        self.option_cache.pop(r.name, None)
        self.recruit_cache.pop(r.name, None)

    # -- recruitment from the buildings ---------------------------------------------------------
    def building_roster(self, f: FactionState, r: RegionState) -> Optional[List[Tuple[str, float, float, float]]]:
        """(unit, initial, replenish, max) the settlement's buildings let this faction
        recruit, or None when the model should fall back to the roster from
        export_descr_unit.txt alone."""
        if not self.w.on("buildings") or not r.named:
            return None
        key = (f.name, tuple(sorted(r.named.items())))
        hit = self.recruit_cache.get(r.name)
        if hit and hit[0] == key:
            return hit[1]
        out: Dict[str, Tuple[float, float, float]] = {}
        for lv in self.levels_of(r):
            for cap in lv.caps:
                if cap.key != "recruit" or cap.target not in self.w.unit_types:
                    continue
                u = self.w.unit_types[cap.target]
                if not (set(u.owners) & {f.name.lower(), f.culture, "all"}) or not self.cap_holds(cap, f, r):
                    continue
                old = out.get(cap.target, (0.0, 0.0, 0.0))
                out[cap.target] = (max(old[0], cap.pool[0]), max(old[1], cap.pool[1]), max(old[2], cap.pool[2]))
        res = [(u, *v) for u, v in sorted(out.items())]
        self.recruit_cache[r.name] = (key, res)
        return res

    def refill_pools(self, f: FactionState, r: RegionState, roster) -> None:
        pools = self.w.game.id == "m2ex"
        for unit, initial, replenish, top in roster:
            if unit not in r.pools:
                r.pools[unit] = initial if pools else top
            elif pools:
                r.pools[unit] = min(top, r.pools[unit] + replenish)
            else:
                r.pools[unit] = top

    # -- mercenaries ----------------------------------------------------------------------------
    def merc_round(self) -> None:
        if not self.w.on("mercenaries"):
            return
        year = self.date()["year"]
        for pool in self.w.merc_pools:
            for entry in pool["units"]:
                e = entry["e"]
                if (e.start_year is not None and year < e.start_year) or (e.end_year is not None and year > e.end_year):
                    continue
                entry["n"] = min(float(e.max), entry["n"] + self.rng.uniform(*e.replenish))

    def hire(self, f: FactionState) -> None:
        w, c = self.w, self.cfg
        if not w.on("mercenaries") or not self.at_war(f.name):
            return
        year = self.date()["year"]
        crusading = bool(self.crusade and f.name in self.crusade.get("joined", ()))
        upkeep = f.upkeep
        for r in self.owned(f.name):
            if f.money < c.merc_reserve + c.reserve:
                break
            if not any(self.targets(f.name, w.regions[r.name])) and not self.threatened(f.name, r):
                continue
            for pi in w.region_pools.get(r.name, ()):
                for entry in w.merc_pools[pi]["units"]:
                    e = entry["e"]
                    if entry["n"] < 1 or e.unit not in w.unit_types:
                        continue
                    if (e.start_year is not None and year < e.start_year) or \
                            (e.end_year is not None and year > e.end_year):
                        continue
                    if e.religions and f.religion not in e.religions:
                        continue
                    if e.events or (e.crusading and not crusading):
                        continue
                    u = w.unit_types[e.unit]
                    if u.is_ship:
                        continue
                    keep = round(u.upkeep * w.unit_upkeep_mult * c.merc_upkeep_factor)
                    if f.money - e.cost < c.merc_reserve or upkeep + keep > c.upkeep_cap * max(1, f.income):
                        continue
                    men = max(1, round(u.soldiers * c.unit_scale))
                    r.forces.setdefault(f.name, []).append(Unit(type=e.unit, stats=u, soldiers=men, full=men,
                                                                 exp=e.exp, merc=True))
                    entry["n"] -= 1
                    f.money -= e.cost
                    upkeep += keep
                    self.log("mercenaries", faction=f.name, region=r.name, unit=e.unit, cost=e.cost)
                    break
        f.upkeep = upkeep

    # -- fleets ---------------------------------------------------------------------------------
    def navy(self, name: str, sea: int) -> float:
        n = self.navies.get((name, sea))
        if n is None:
            n = self.navies[(name, sea)] = sum(self.strength(fl.ships) for fl in self.w.fleets
                                               if fl.faction == name and fl.sea == sea)
        return n

    def can_cross(self, name: str, sea: int) -> bool:
        """An army crosses a sea where its faction has ships and no enemy fleet outmatches them."""
        key = (name, sea)
        hit = self.cross_cache.get(key)
        if hit is not None:
            return hit
        own = self.navy(name, sea)
        ok = own > 0
        if ok:
            w = self.w
            for other in self.sea_factions.get(sea, ()):
                if other != name and w.relation(name, other) == "war" and self.navy(other, sea) > 1.5 * own:
                    ok = False
                    break
        self.cross_cache[key] = ok
        return ok

    def reset_navies(self) -> None:
        self.navies = {}
        self.cross_cache = {}
        self.sea_factions = {}
        for fl in self.w.fleets:
            self.sea_factions.setdefault(fl.sea, set()).add(fl.faction)

    def build_ships(self, f: FactionState) -> None:
        w, c = self.w, self.cfg
        if not w.on("fleets") or not w.ship_rosters.get(f.name):
            return
        coast = [r for r in self.owned(f.name) if r.seas]
        if not coast:
            return
        info = w.info.get(f.name.lower())
        share = c.navy_share * (1.5 if info and info.prefers_naval else 1.0)
        land = self.fstrength(f.name)
        for r in sorted(coast, key=lambda r: -r.level):
            sea = min(r.seas)
            own = self.navy(f.name, sea)
            ships = sum(len(fl.ships) for fl in w.fleets if fl.faction == f.name and fl.sea == sea)
            if ships >= 2 + sum(1 for x in coast if sea in x.seas) or f.money < 4 * c.reserve:
                continue
            enemy = max([self.navy(g.faction, sea) for g in w.fleets
                         if g.sea == sea and w.relation(f.name, g.faction) == "war"] or [0.0])
            if own > max(share * land, 1.2 * enemy) and own > 0:
                continue
            ship = None
            for u in w.ship_rosters[f.name]:
                cost = round(u.cost * w.unit_cost_mult)
                if f.money - cost >= 2 * c.reserve and r.level >= 1:
                    ship = u
            if ship is None:
                continue
            f.money -= round(ship.cost * w.unit_cost_mult)
            men = max(1, round(ship.soldiers * c.unit_scale))
            fl = next((x for x in w.fleets if x.faction == f.name and x.sea == sea), None)
            if fl is None:
                fl = Fleet(id=w.new_id(), faction=f.name, sea=sea)
                w.fleets.append(fl)
            fl.ships.append(Unit(type=ship.type, stats=ship, soldiers=men, full=men))
            self.navies.pop((f.name, sea), None)
            self.cross_cache = {}
            self.sea_factions.setdefault(sea, set()).add(f.name)
            self.log("ship", faction=f.name, region=r.name, unit=ship.type)
            break

    def naval_round(self) -> None:
        """Enemy fleets on the same sea may fight; the stronger fleet blockades the other's ports."""
        w, c, rng = self.w, self.cfg, self.rng
        if not w.on("fleets"):
            return
        w.fleets = [fl for fl in w.fleets if fl.ships and w.factions[fl.faction].alive]
        self.reset_navies()
        by_sea: Dict[int, List[Fleet]] = {}
        for fl in w.fleets:
            by_sea.setdefault(fl.sea, []).append(fl)
        self.blockaded = set()
        for sea, fleets in sorted(by_sea.items()):
            if len(fleets) < 2:
                continue
            for i, a in enumerate(fleets):
                for b in fleets[i + 1:]:
                    if not a.ships or not b.ships or w.relation(a.faction, b.faction) != "war":
                        continue
                    if rng.random() > c.naval_battle_chance:
                        continue
                    sa, sb = self.strength(a.ships), self.strength(b.ships)
                    ra, rb = sa * rng.lognormvariate(0, c.battle_sigma), sb * rng.lognormvariate(0, c.battle_sigma)
                    win, lose = (a, b) if ra > rb else (b, a)
                    hi, lo = max(ra, rb), min(ra, rb)
                    sink = w.db_num("autoresolve.naval_sink_modifier", 1.5)
                    self.take_losses(win.ships, min(0.6, c.winner_loss_factor * (lo / max(hi, 1e-9)) ** 1.5))
                    self.take_losses(lose.ships, min(1.0, rng.uniform(c.loser_loss_min, 1.0) * sink / 1.5))
                    win.ships, lose.ships = self.survivors(win.ships), self.survivors(lose.ships)
                    self.log("sea_battle", sea=sea, attacker=a.faction, defender=b.faction, winner=win.faction)
            for fl in fleets:
                if not fl.ships:
                    continue
                mine = self.navy(fl.faction, sea)
                for r in w.regions.values():
                    if sea in r.seas and w.relation(fl.faction, r.owner) == "war" and r.owner != w.rebels \
                            and mine > 1.2 * self.navy(r.owner, sea):
                        self.blockaded.add(r.name)
        w.fleets = [fl for fl in w.fleets if fl.ships]
        self.reset_navies()

    # -- the campaign script --------------------------------------------------------------------
    def script_start(self) -> None:
        w = self.w
        if not w.on("script") or w.script is None:
            return
        for act in w.script.start:
            self.script_act(act, None)

    def script_turn(self, f: FactionState, when: str) -> None:
        w = self.w
        if not w.on("script") or w.script is None:
            return
        events = ("factionturnstart", "prefactionturnstart") if when == "start" else ("factionturnend",)
        turn = self.turn
        for i, mon in enumerate(w.script.monitors):
            if mon.event not in events or i in self.script_done:
                continue
            if mon.faction and mon.faction != f.name.lower():
                continue
            if mon.religion and mon.religion != f.religion:
                continue
            if mon.turn_op:
                ops = {"=": turn == mon.turn, "==": turn == mon.turn, ">": turn > mon.turn, ">=": turn >= mon.turn,
                       "<": turn < mon.turn, "<=": turn <= mon.turn, "!=": turn != mon.turn}
                if not ops.get(mon.turn_op, False):
                    continue
            if mon.chance < 100 and self.rng.random() * 100 >= mon.chance:
                continue
            for act in mon.actions:
                self.script_act(act, f)
            if mon.once:
                self.script_done.add(i)

    def script_act(self, act: D.ScriptAction, f: Optional[FactionState]) -> None:
        w = self.w
        target = w.factions.get(next((n for n in w.factions if n.lower() == act.faction), "")) if act.faction else f
        if act.kind == "personality" and target:
            words = act.other.split()
            if len(words) > 1:
                target.ai_military = words[1]
            self.log("script", action="personality", faction=target.name, value=act.other)
        elif act.kind == "money" and target:
            target.money += act.amount
            self.log("script", action="money", faction=target.name, amount=act.amount)
        elif act.kind == "kings_purse" and target:
            target.kings_purse += act.amount
            self.log("script", action="kings_purse", faction=target.name, amount=act.amount)
        elif act.kind == "set_kings_purse" and target:
            target.kings_purse = act.amount
            self.log("script", action="kings_purse", faction=target.name, amount=act.amount)
        elif act.kind == "stance" and target:
            other = next((n for n in w.factions if n.lower() == act.other), None)
            state = {"war": "war", "allied": "allied", "neutral": "neutral", "peace": "neutral"}.get(act.stance)
            if other and state and other != target.name:
                self.set_relation(target.name, other, state)
                self.log("script", action="stance", faction=target.name, with_faction=other, stance=state)
        elif act.kind == "spawn_army" and target:
            self.script_spawn(target, act)

    def script_spawn(self, f: FactionState, act: D.ScriptAction) -> None:
        from .world import region_at
        w, c = self.w, self.cfg
        gi = self.map_grid
        where = None
        if gi is not None:
            where = region_at(gi[0], gi[1], gi[2], act.x, act.y, w.regions, radius=6)
        if where is None:
            where = self.capital(f) or None
        if where is None:
            self.log("script", action="spawn_army", faction=f.name, placed=False)
            return
        stack = w.regions[where].forces.setdefault(f.name, [])
        for unit, exp in act.units:
            u = w.unit_types.get(unit)
            if u is None or u.is_ship:
                continue
            men = max(1, round(u.soldiers * c.unit_scale))
            stack.append(Unit(type=unit, stats=u, soldiers=men, full=men, exp=exp))
        if not stack:
            del w.regions[where].forces[f.name]
            return
        if not f.alive:
            f.alive, f.gone, f.eliminated_turn = True, "", None
            f.emerged_turn = self.turn + 1
            if not self.owned(f.name):
                f.horde = self.can_horde(f) or True
            self.log("emerged", faction=f.name, region=where, against=w.regions[where].owner, by="script")
        if act.character and w.on("family"):
            g = self.new_char(f, act.character, "family" if not f.has_family else "general", "male", 35.0, where)
            if not any(x.role == "leader" for x in self.members(f.name)):
                g.role, g.kind, f.has_family = "leader", "family", True
        owner = w.regions[where].owner
        if owner not in (f.name, w.rebels) and w.factions[owner].alive:
            self.set_relation(f.name, owner, "war")
        self.log("script", action="spawn_army", faction=f.name, region=where, units=len(act.units))
