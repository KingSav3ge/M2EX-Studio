"""Religion, public order and revolt, emerging factions and hordes, the Pope
(M2EX), the senate (REX), diplomacy offers and missions.

The rules are the model's own. Where the mod's descr_campaign_db.xml has the
engine's own number for something (conversion rates, religious unrest,
revolt chance caps, agent and bribe chances, when crusades start) that number
is used.
"""
from __future__ import annotations

import math

from collections import deque
from typing import Dict, List, Optional

from ..formats.strat import pair
from .world import FactionState, RegionState, Unit

EMERGE_FLAGS = ("dead_until_emerged", "re_emergent", "dead_until_resurrected")


class SocietyMixin:
    # -- religion and order -------------------------------------------------------------
    def convert(self, r: RegionState, religion: str, rate: float) -> None:
        if rate <= 0 or not religion:
            return
        rel = r.religions
        rate = min(rate, 1.0)
        for k in list(rel):
            rel[k] *= (1 - rate)
        rel[religion] = rel.get(religion, 0.0) + rate
        total = sum(rel.values()) or 1.0
        for k in list(rel):
            rel[k] /= total
            if rel[k] < 0.001:
                del rel[k]

    def capital(self, f: FactionState) -> str:
        r = self.w.regions.get(f.capital)
        if r is None or r.owner != f.name:
            mine = self.owned(f.name)
            f.capital = max(mine, key=lambda r: (r.population, r.name)).name if mine else ""
        return f.capital

    def hops_from_capital(self, f: FactionState) -> Dict[str, int]:
        start = self.capital(f)
        if not start:
            return {}
        out = {start: 0}
        q = deque([start])
        while q:
            n = q.popleft()
            for m in self.w.regions[n].neighbours:
                if m not in out and self.w.regions[m].owner == f.name:
                    out[m] = out[n] + 1
                    q.append(m)
        return out

    def order_turn(self, f: FactionState) -> None:
        """Religion moves towards the owner's; public order is worked out; unruly
        settlements may revolt and rebels gather."""
        w, c, rng = self.w, self.cfg, self.rng
        religion_on, unrest_on = w.on("religion"), w.on("unrest")
        if not (religion_on or unrest_on):
            return
        mine = self.owned(f.name)
        hops = self.hops_from_capital(f) if unrest_on else {}
        own_rate = w.db_num("religion.owner_conversion_default_rate", c.conversion_rate)
        rel_unrest = w.db_num("settlement.religion_unrest_modifier", c.religion_unrest * 100) / 100
        heresy_unrest = w.db_num("settlement.heresy_unrest_modifier", 30) / 100
        excom = w.db_num("revolt.excommunicated_modifier", 15) / 100
        for r in mine:
            if religion_on and r.religions and f.religion:
                rate = own_rate + c.religion_building_rate * self.cap_sum(r, f, "religion_level")
                governor = self.commander(f.name, r)
                if governor is not None:
                    rate += w.db_num("religion.governor_conversion_rate_offset", 0.0)
                self.convert(r, f.religion, rate)
            if not unrest_on:
                continue
            order = 1.0 + c.building_order * (self.cap_sum(r, f, "law_bonus") + self.cap_sum(r, f, "happiness_bonus")
                                              + self.cap_sum(r, f, "population_loyalty_bonus"))
            order += c.garrison_order * min(8, len(r.forces.get(f.name, ())))
            gov = self.commander(f.name, r)
            if gov is not None:
                order += 0.03 * (gov.a("law") + gov.a("chivalry") - gov.a("unrest"))
            cap = self.thresholds[r.level + 1] * 1.25 if r.level < self.top else c.top_level_capacity
            order -= c.squalor_unrest * min(1.5, r.population / cap)
            order -= c.distance_unrest * min(15, hops.get(r.name, 15))
            if r.religions and f.religion:
                order -= rel_unrest * (1 - r.religions.get(f.religion, 0.0))
                order -= heresy_unrest * r.religions.get("heretic", 0.0)
            elif w.game.id == "rex" and r.culture and f.culture and r.culture != f.culture:
                order -= c.culture_unrest
            if f.excommunicated:
                order -= excom * (r.religions.get(self.pope_religion, 0.0) if r.religions else 1.0)
            since = self.turn - r.taken_turn
            if since < 10:
                order -= c.conquest_unrest * (10 - since) / 10
            if r.occupied:
                order -= 0.2
            r.order = round(order, 3)
            if order < c.revolt_below:
                lo = w.db_num("revolt.min_revolt_chance", 0.0) / 100
                hi = w.db_num("revolt.max_revolt_chance", 80.0) / 100
                odds = max(lo, min(hi, (c.revolt_below - order) * c.revolt_rate))
                odds *= w.db_num("revolt.ai_revolt_modifier", 1.0)
                garrison = self.strength(r.forces.get(f.name, []))
                odds /= 1 + garrison / max(500.0, r.population * 1.5)
                if rng.random() < odds:
                    self.revolt(r, f)
                    continue
                if rng.random() < c.brigand_chance and w.rebels in w.factions:
                    self.spawn_units(w.rebels, r, max(1, r.population // 2500), "brigands")

    def revolt(self, r: RegionState, f: FactionState) -> None:
        """A settlement throws off its owner: an emerging faction takes it if one
        is waiting for this, else the rebels."""
        w = self.w
        taker = self.emerging_for(r, f) if w.on("emergence") else None
        old = r.owner
        r.forces.pop(old, None)
        if taker is not None:
            self.emerge(taker, r, old)
        else:
            self.set_owner(r, w.rebels)
            self.spawn_units(w.rebels, r, max(1, r.population // 2000), "rebels")
        self.evacuate(r, old, "revolt")
        self.log("revolt", faction=old, region=r.name, to=r.owner)
        if old != w.rebels and not self.owned(old) and w.factions[old].alive:
            self.no_land(w.factions[old], taker or w.rebels)

    def spawn_units(self, owner: str, r: RegionState, count: int, why: str) -> None:
        roster = self.w.rosters.get(owner) or []
        if not roster:
            return
        cheap = roster[:max(1, len(roster) // 3)]
        stack = r.forces.setdefault(owner, [])
        for i in range(count):
            u = cheap[i % len(cheap)]
            men = max(1, round(u.soldiers * self.cfg.unit_scale))
            stack.append(Unit(type=u.type, stats=u, soldiers=men, full=men))
        if why == "brigands":
            self.log("brigands", faction=r.owner, region=r.name, units=count)

    # -- emerging factions and hordes -------------------------------------------------------
    def dormant(self, f: FactionState) -> bool:
        info = self.w.info.get(f.name.lower())
        return bool(f.flags & set(EMERGE_FLAGS)) or bool(info and set(info.attributes) &
                                                          {"spawned_on_event", "shadowing", "spawned_by",
                                                           "spawns_on_revolt"})

    def emerging_for(self, r: RegionState, old: FactionState) -> Optional[str]:
        w = self.w
        for name, f in w.factions.items():
            if f.alive or name == w.rebels:
                continue
            info = w.info.get(name.lower())
            attrs = info.attributes if info else {}
            if attrs.get("shadowing") == old.name.lower() or attrs.get("spawned_by") == old.name.lower():
                return name
            if attrs.get("spawns_on_revolt") in (r.name.lower(), r.settlement.lower(), old.name.lower()):
                return name
            if r.creator == name.lower() and f.flags & {"dead_until_emerged", "re_emergent"}:
                return name
        return None

    def emerge(self, name: str, r: RegionState, against: str) -> None:
        w, c = self.w, self.cfg
        f = w.factions[name]
        f.alive, f.eliminated_turn, f.gone, f.horde = True, None, "", False
        f.emerged_turn = self.turn + 1
        f.money = max(f.money, c.emerge_money)
        self.set_owner(r, name)
        r.taken_turn = self.turn
        roster = w.rosters.get(name) or []
        if roster:
            stack = r.forces.setdefault(name, [])
            for i in range(c.emerge_garrison):
                u = roster[min(len(roster) - 1, i % max(1, len(roster) // 2 + 1))]
                men = max(1, round(u.soldiers * c.unit_scale))
                stack.append(Unit(type=u.type, stats=u, soldiers=men, full=men))
        if w.on("family"):
            lead = self.new_char(f, f"{name} leader", "family", "male", 35.0, r.name)
            lead.role = "leader"
            self.new_char(f, f"{name} heir", "family", "male", 18.0, r.name).role = "heir"
            f.has_family = True
        if against and against != w.rebels and against in w.factions:
            self.set_relation(name, against, "war")
        self.log("emerged", faction=name, region=r.name, against=against)

    def can_horde(self, f: FactionState) -> bool:
        if not self.w.on("hordes"):
            return False
        info = self.w.info.get(f.name.lower())
        if not info or info.horde.get("min_units", 0) <= 0:
            return False
        return self.w.game.id == "rex" or "spawned_on_event" in info.attributes

    def no_land(self, f: FactionState, by: Optional[str]) -> None:
        """A faction has lost its last settlement: it becomes a horde if it can, else it is out."""
        info = self.w.info.get(f.name.lower())
        units = sum(len(r.forces.get(f.name, ())) for r in self.w.regions.values())
        if self.can_horde(f) and info:
            fam = len([x for x in self.members(f.name) if x.family and x.region is not None])
            need = info.horde.get("min_named_characters", 0)
            if units >= max(1, info.horde.get("min_units", 1) // 2) and (not self.w.on("family") or fam >= min(need, 1)):
                f.horde = True
                f.hordes_formed += 1
                self.log("horde", faction=f.name, units=units)
                return
        self.eliminate(f, by, "lost its last settlement")

    def start_hordes(self) -> None:
        """Before the first turn: factions with armies, no land and horde lines march as hordes."""
        w = self.w
        for f in w.factions.values():
            if f.name == w.rebels or self.owned(f.name):
                continue
            armies = any(f.name in r.forces for r in w.regions.values())
            if armies and self.can_horde(f) and not (f.flags & set(EMERGE_FLAGS)):
                f.horde = True
                f.hordes_formed = 1
                self.log("horde", faction=f.name, units=sum(len(r.forces.get(f.name, ())) for r in w.regions.values()))
            else:
                f.alive = False
                f.gone = "dormant" if self.dormant(f) else "no land at the start"
                for r in w.regions.values():
                    r.forces.pop(f.name, None)
                for x in list(self.members(f.name)):
                    if x.region is not None:
                        self.place(x, None)

    def settle_horde(self, f: FactionState, r: RegionState) -> None:
        info = self.w.info.get(f.name.lower())
        f.horde = False
        share = (info.horde.get("disband_percent_on_settlement_capture", 0) if info else 0) / 100
        stack = r.forces.get(f.name, [])
        drop = int(len(stack) * share)
        if drop:
            del stack[:drop]
        self.log("horde_settles", faction=f.name, region=r.name, disbanded=drop)

    # -- diplomacy offers ------------------------------------------------------------------------
    def adjust_attitude(self, a: str, b: str, by: float) -> None:
        self.w.attitude[(a, b)] = max(-1.0, min(1.0, self.w.attitude.get((a, b), 0.0) + by))

    def set_relation(self, a: str, b: str, state: str) -> None:
        w = self.w
        key = pair(a, b)
        old = w.relations.get(key, "neutral")
        if old == state:
            return
        w.relations[key] = state
        if state == "war":
            w.war_since[key] = self.turn
            w.trade.discard(key)
            if w.vassals.get(a) == b:
                del w.vassals[a]
            if w.vassals.get(b) == a:
                del w.vassals[b]
        else:
            w.war_since.pop(key, None)
        if old == "war" and state != "war" and hasattr(self, "peace_turn"):
            self.peace_turn[key] = self.turn          # the campaign AI's num_turns_ceasfire
        if state == "allied" and hasattr(self, "allied_turn"):
            self.allied_turn[key] = self.turn
        elif old == "allied" and hasattr(self, "allied_turn"):
            self.allied_turn.pop(key, None)

    def near_factions(self, name: str) -> set:
        w = self.w
        out = set()
        for r in self.owned(name):
            for n in r.neighbours:
                out.add(w.regions[n].owner)
            for n in r.sea_neighbours:
                out.add(w.regions[n].owner)
        out.discard(name)
        out.discard(w.rebels)
        return {g for g in out if w.factions[g].alive}

    def offers(self, f: FactionState) -> None:
        if not self.w.on("diplomacy"):
            return
        w, c, rng = self.w, self.cfg, self.rng
        near = sorted(self.near_factions(f.name))
        # attitudes drift
        for g in near:
            rel = w.relation(f.name, g)
            self.adjust_attitude(f.name, g, -0.02 if rel == "war" else 0.01 if rel == "allied" else 0.0)
            if pair(f.name, g) in w.trade:
                self.adjust_attitude(f.name, g, 0.005)
            if f.religion and f.religion == w.factions[g].religion:
                self.adjust_attitude(f.name, g, 0.003)
        # vassals pay and may be annexed
        over = w.vassals.get(f.name)
        if over:
            o = w.factions.get(over)
            if not o or not o.alive:
                del w.vassals[f.name]
            else:
                tribute = round(max(0, f.income) * c.vassal_tribute)
                f.money -= tribute
                o.money += tribute
                since = self.vassal_since.setdefault(f.name, self.turn)
                if c.vassal_annex_turns and self.turn - since >= c.vassal_annex_turns:
                    self.annex(o, f)
                    return
        chance = c.offer_chance * (1 + 0.3 * self.diplomats.get(f.name, 0))
        if not near or rng.random() > chance:
            return
        own = self.fstrength(f.name)
        g = rng.choice(near)
        rel = w.relation(f.name, g)
        theirs = self.fstrength(g)
        att = w.attitude.get((g, f.name), 0.0)
        key = pair(f.name, g)
        if rel == "war":
            lasted = self.turn - w.war_since.get(key, self.turn)
            k = f.cai if w.on("cai_scale") else {}
            if own < c.peace_weakness * min(1.25, math.sqrt(k.get("peace", 1.0))) * theirs or \
                    (lasted > 10 and rng.random() < min(0.9, 0.3 * k.get("peace", 1.0))):
                small = len(self.owned(f.name)) <= 2
                if small and theirs > c.vassal_ratio * max(own, 1.0) and w.on("diplomacy") and f.name not in w.vassals:
                    self.set_relation(f.name, g, "allied")
                    w.vassals[f.name] = g
                    self.vassal_since[f.name] = self.turn
                    self.log("vassal", faction=f.name, overlord=g)
                elif theirs < 1.5 * own or rng.random() < 0.25 + 0.2 * att:
                    self.set_relation(f.name, g, "neutral")
                    self.log("peace_offer", faction=f.name, with_faction=g, accepted=True)
            return
        if rel == "neutral":
            common = any(w.relation(f.name, e) == "war" and w.relation(g, e) == "war"
                         for e in near if e not in (f.name, g))
            if (att >= c.alliance_attitude or common) and w.attitude.get((f.name, g), 0.0) > -0.2 \
                    and rng.random() < (0.5 + att) * (f.cai.get("ally", 1.0) if w.on("cai_scale") else 1.0):
                self.set_relation(f.name, g, "allied")
                self.log("alliance", faction=f.name, with_faction=g)
                return
            if key not in w.trade and att > -0.3 and rng.random() < 0.6:
                w.trade.add(key)
                self.log("trade_rights", faction=f.name, with_faction=g)
            return
        if rel == "allied":
            if key not in w.trade:
                w.trade.add(key)
                self.log("trade_rights", faction=f.name, with_faction=g)
            shared_border = g in {w.regions[n].owner for r in self.owned(f.name) for n in r.neighbours}
            if (w.attitude.get((f.name, g), 0.0) < -0.3 or (own > 3 * theirs and shared_border
                                                            and rng.random() < c.betrayal_chance * 10 * (f.cai.get("betray", 1.0) if w.on("cai_scale") else 1.0))) \
                    and w.vassals.get(g) != f.name and w.vassals.get(f.name) != g:
                self.set_relation(f.name, g, "neutral")
                self.adjust_attitude(g, f.name, -0.4)
                self.log("alliance_broken", faction=f.name, with_faction=g)

    def call_allies(self, attacker: str, defender: str) -> None:
        """Allies of a faction attacked by a new war may join it."""
        w = self.w
        if not w.on("diplomacy"):
            return
        for (a, b), state in sorted(w.relations.items()):
            if state != "allied" or defender not in (a, b):
                continue
            ally = b if a == defender else a
            if ally in (attacker, w.rebels) or not w.factions[ally].alive or w.relation(ally, attacker) == "war":
                continue
            if w.vassals.get(ally) == defender or self.rng.random() < self.cfg.call_to_arms:
                self.set_relation(ally, attacker, "war")
                self.log("joins_war", faction=ally, against=attacker, ally=defender)

    def annex(self, over: FactionState, sub: FactionState) -> None:
        for r in self.owned(sub.name):
            stack = r.forces.pop(sub.name, [])
            if stack:
                r.forces.setdefault(over.name, []).extend(stack)
            self.set_owner(r, over.name)
        self.log("annexed", faction=over.name, vassal=sub.name)
        self.eliminate(sub, over.name, "annexed by its overlord")

    # -- the Pope -------------------------------------------------------------------------------------
    def papal_battle(self, attacker: str, defender: str, captured: bool) -> None:
        w, c = self.w, self.cfg
        if not w.on("pope") or attacker == w.pope or w.rebels in (attacker, defender):
            return
        a, d = w.factions.get(attacker), w.factions.get(defender)
        if not a or not d or a.religion != self.pope_religion or d.religion != self.pope_religion:
            return
        if d.excommunicated or self.crusade and self.crusade.get("target") == defender:
            return
        # once a turn for each pair, so a big army's many battles don't each count
        key = (self.turn, attacker, defender)
        loss = (0 if key in self.papal_hits else c.papal_war_penalty) + (c.papal_capture_penalty if captured else 0)
        self.papal_hits.add(key)
        a.papal = max(0.0, a.papal - loss)

    def pope_turn(self) -> None:
        w, c, rng = self.w, self.cfg, self.rng
        if not w.on("pope"):
            return
        pope = w.factions.get(w.pope)
        rel = self.pope_religion
        for f in w.factions.values():
            if not f.alive or f.religion != rel or f.name in (w.pope, w.rebels):
                continue
            f.papal += c.papal_drift * (0.5 - f.papal)
            f.papal -= 0.002 * self.cap_sum_faction(f, "pope_disapproval")
            f.papal += 0.002 * self.cap_sum_faction(f, "pope_approval")
            if pope and pope.alive and w.relation(f.name, w.pope) == "war":
                f.papal -= 0.05
            f.papal = max(0.0, min(1.0, f.papal))
            if not f.excommunicated and f.papal < c.excommunicate_below:
                f.excommunicated = True
                self.log("excommunicated", faction=f.name)
                for g in w.factions.values():
                    if g.alive and g.religion == rel and g.name != f.name:
                        self.adjust_attitude(g.name, f.name, -0.3)
            elif f.excommunicated and f.papal > c.pardon_above:
                f.excommunicated = False
                self.log("pardoned", faction=f.name)
        # crusades
        start = int(w.db_num("crusades.crusade_called_start_turn", 20))
        if self.crusade:
            cr = self.crusade
            t = w.regions[cr["region"]]
            if t.owner in cr["joined"]:
                self.log("crusade_won", region=t.name, by=t.owner)
                w.factions[t.owner].papal = min(1.0, w.factions[t.owner].papal + 0.2)
                self.crusade = None
            elif self.turn >= cr["ends"]:
                self.log("crusade_ends", region=t.name, held_by=t.owner)
                self.crusade = None
            return
        if self.turn < start or rng.random() > c.crusade_chance:
            return
        self.call_holy_war(rel, "crusade")

    def call_holy_war(self, rel: str, kind: str) -> None:
        w, c = self.w, self.cfg
        believers = {f.name for f in w.factions.values() if f.alive and f.religion == rel and f.name != w.rebels}
        options = []
        for r in w.regions.values():
            owner = w.factions[r.owner]
            if r.owner in believers and not owner.excommunicated:
                continue
            near = {w.regions[n].owner for n in r.neighbours} & believers
            if near:
                options.append((-len(near), -r.religions.get(rel, 0.0), r.name))
        if not options:
            return
        target = w.regions[min(options)[2]]
        joined = []
        for g in sorted(believers):
            gf = w.factions[g]
            if g == target.owner or gf.excommunicated or (kind == "crusade" and gf.papal < 0.4):
                continue
            if target.name in self.hops_from(g, 3):
                joined.append(g)
                if target.owner != w.rebels:
                    self.set_relation(g, target.owner, "war")
                if kind == "crusade":
                    gf.papal = min(1.0, gf.papal + 0.05)
        if not joined:
            return
        self.crusade = {"region": target.name, "target": target.owner, "joined": joined, "kind": kind,
                        "ends": self.turn + c.crusade_turns}
        self.log(kind, region=target.name, target=target.owner, joined=joined)

    def hops_from(self, name: str, limit: int) -> set:
        """Regions within limit steps of the faction's own lands."""
        w = self.w
        seen = {r.name for r in self.owned(name)}
        frontier = list(seen)
        for _ in range(limit):
            nxt = []
            for n in frontier:
                for m in w.regions[n].neighbours:
                    if m not in seen:
                        seen.add(m)
                        nxt.append(m)
            frontier = nxt
        return seen

    def jihad_turn(self) -> None:
        w, c, rng = self.w, self.cfg, self.rng
        if w.game.id != "m2ex" or not w.on("religion") or self.crusade:
            return
        if self.turn < int(w.db_num("crusades.jihad_called_start_turn", 20)) or rng.random() > c.crusade_chance / 2:
            return
        need = w.db_num("crusades.required_jihad_piety", 4)
        for rel in c.jihad_religions:
            imams = [x for f in w.factions.values() if f.alive and f.religion == rel
                     for x in self.members(f.name) if x.kind == "priest" and x.a("piety") >= need]
            if imams:
                self.call_holy_war(rel, "jihad")
                return

    # -- the senate (REX) ---------------------------------------------------------------------------
    def senate_turn(self) -> None:
        w, c = self.w, self.cfg
        if not w.on("senate"):
            return
        groups: Dict[str, List[str]] = {}
        for f in w.factions.values():
            if f.superfaction and f.alive and f.name.lower() != f.superfaction:
                groups.setdefault(f.superfaction, []).append(f.name)
        for sup, members in groups.items():
            senate = next((n for n in w.factions if n.lower() == sup), None)
            lands = {m: len(self.owned(m)) for m in members}
            total = sum(lands.values()) + (len(self.owned(senate)) if senate else 0)
            for m in members:
                f = w.factions[m]
                if f.civil_war or not total:
                    continue
                if lands[m] >= c.civil_war_regions and lands[m] / total >= c.civil_war_share:
                    f.civil_war = True
                    for other in members + ([senate] if senate else []):
                        if other != m and w.factions[other].alive:
                            self.set_relation(m, other, "war")
                    self.log("civil_war", faction=m, against=sup)
                f.senate = max(0.0, min(1.0, f.senate + 0.01 * (0.5 - f.senate)))

    def senate_keeps_peace(self, a: str, b: str) -> bool:
        """Members of a superfaction don't declare war on each other or on the senate before a civil war."""
        w = self.w
        if not w.on("senate"):
            return False
        fa, fb = w.factions[a], w.factions[b]
        sup_a, sup_b = fa.superfaction, fb.superfaction
        if fa.civil_war or fb.civil_war:
            return False
        return bool((sup_a and (sup_a == sup_b or b.lower() == sup_a)) or (sup_b and a.lower() == sup_b))

    # -- missions -------------------------------------------------------------------------------------
    def missions_turn(self, f: FactionState) -> None:
        w, c, rng = self.w, self.cfg, self.rng
        if not w.on("missions"):
            return
        for m in list(f.missions):
            r = w.regions[m["region"]]
            if r.owner == f.name:
                f.money += m["reward"]
                if m["from"] == "pope":
                    f.papal = min(1.0, f.papal + 0.1)
                if m["from"] == "senate":
                    f.senate = min(1.0, f.senate + 0.1)
                f.missions.remove(m)
                self.log("mission_done", faction=f.name, giver=m["from"], region=r.name, reward=m["reward"])
            elif self.turn >= m["ends"]:
                f.missions.remove(m)
                if m["from"] == "pope":
                    f.papal = max(0.0, f.papal - 0.05)
                if m["from"] == "senate":
                    f.senate = max(0.0, f.senate - 0.1)
                self.log("mission_failed", faction=f.name, giver=m["from"], region=r.name)
        if f.missions or rng.random() > c.mission_chance:
            return
        targets = sorted(self.frontier_targets(f.name, include_neutral=True),
                         key=lambda r: (r.owner != w.rebels, self.defence(r), r.name))
        if not targets:
            return
        t = targets[0]
        giver = "council"
        if w.on("pope") and f.religion == self.pope_religion and f.name != w.pope:
            owner = w.factions[t.owner]
            if t.owner == w.rebels or owner.religion != self.pope_religion or owner.excommunicated:
                giver = "pope" if rng.random() < 0.4 else giver
        if w.on("senate") and f.superfaction and rng.random() < 0.5:
            giver = "senate"
        reward = c.senate_reward if giver == "senate" else (w.mission_reward or c.mission_reward)
        f.missions.append({"region": t.name, "from": giver, "reward": reward, "ends": self.turn + c.mission_turns})
        self.log("mission", faction=f.name, giver=giver, region=t.name, reward=reward)

    @property
    def pope_religion(self) -> str:
        p = self.w.factions.get(self.w.pope)
        return p.religion if p else ""
