"""Family, traits and agents: the characters of a campaign.

The rules are the model's own. The ages come from descr_campaign_db.xml's
family_tree section where the mod has one, the starting characters and their
trait effects from descr_strat.txt and export_descr_character_traits.txt.
Trait triggers are not run.
"""
from __future__ import annotations

import math
from typing import List, Optional

from . import data as D
from .world import AGENT_KINDS, DEFAULT_AGENTS, Character, FactionState, RegionState


class PeopleMixin:
    # -- lookups -----------------------------------------------------------------------
    def chars_of(self, name: str, kinds=None, on_map: Optional[bool] = None) -> List[Character]:
        out = []
        for c in self.members(name):
            if kinds is None or c.kind in kinds:
                if on_map is None or (c.region is not None) == on_map:
                    out.append(c)
        return out

    def commander(self, name: str, r: RegionState) -> Optional[Character]:
        best = None
        for c in r.chars.get(name, ()):
            if c.alive and c.kind in ("family", "general") and c.sex == "male" and c.age >= self.manhood:
                if best is None or (c.a("command"), c.role == "leader", -c.id) > (best.a("command"), best.role == "leader", -best.id):
                    best = c
        return best

    def place(self, c: Character, region: Optional[str]) -> None:
        """Move a character to a region (None: off the map, to the court)."""
        w = self.w
        if c.region is not None:
            lst = w.regions[c.region].chars.get(c.faction)
            if lst and c in lst:
                lst.remove(c)
                if not lst:
                    del w.regions[c.region].chars[c.faction]
        else:
            court = w.factions[c.faction].court
            if c in court:
                court.remove(c)
        c.region = region
        if not c.alive:
            return
        if region is not None:
            w.regions[region].chars.setdefault(c.faction, []).append(c)
        else:
            w.factions[c.faction].court.append(c)

    def kill(self, c: Character, why: str) -> None:
        if not c.alive:
            return
        self.place(c, None)
        c.alive = False
        court = self.w.factions[c.faction].court
        if c in court:
            court.remove(c)
        if c.spouse and c.spouse in self.w.characters:
            self.w.characters[c.spouse].spouse = None
        if c.family or c.role:
            self.log("death", faction=c.faction, character=c.name, role=c.role or c.kind, age=int(c.age), cause=why)
        if c.role == "leader" or c.role == "heir":
            self.succession(self.w.factions[c.faction])

    def new_char(self, f: FactionState, name: str, kind: str, sex: str, age: float, region: Optional[str],
                 attrs=None, father: Optional[int] = None) -> Character:
        c = Character(id=self.w.new_id(), name=name, faction=f.name, kind=kind, sex=sex, age=age, region=None,
                      attrs=dict(attrs or {}), father=father)
        self.w.characters[c.id] = c
        self.index.setdefault(f.name, []).append(c)
        f.court.append(c)
        if region is not None:
            self.place(c, region)
        return c

    # -- family ------------------------------------------------------------------------------
    def family_turn(self, f: FactionState) -> None:
        if not self.w.on("family") or not f.has_family:
            self.age_agents(f)
            return
        c, w, rng = self.cfg, self.w, self.rng
        step = c.ageing_per_turn
        members = list(self.members(f.name))
        for x in members:
            x.age += step
            yearly = c.death_base + c.death_gompertz * math.exp(0.085 * x.age) * (0.9 ** x.a("health"))
            if x.age >= self.max_age or rng.random() < 1 - (1 - min(1.0, yearly)) ** step:
                self.kill(x, "old age" if x.age >= 60 else "illness")
        if not f.alive:
            return
        fam = [x for x in self.members(f.name) if x.family]
        men = [x for x in fam if x.sex == "male"]
        # children come of age
        capital = self.capital(f)
        for x in men:
            if x.region is None and x.age >= self.manhood and capital:
                self.place(x, capital)
                self.log("comes_of_age", faction=f.name, character=x.name)
        for x in fam:
            if x.sex == "female" and x.spouse is None and x.region is None and self.consent <= x.age < 30 \
                    and x.father and self.w.info.get(f.name.lower(), D.FactionInfo(f.name)).can_have_princess \
                    and self.w.on("agents") and capital:
                x.kind = "princess"
                self.place(x, capital)
        # marriage
        for x in men:
            if x.spouse is None and self.manhood <= x.age <= self.max_marry and rng.random() < c.marriage_chance:
                wife = self.new_char(f, f"wife of {x.name}", "family", "female",
                                     max(self.consent, x.age - rng.randint(0, 10)), None)
                x.spouse, wife.spouse = wife.id, x.id
                self.log("marriage", faction=f.name, character=x.name)
        # births
        for x in fam:
            if x.sex != "female" or not x.spouse or x.age > self.fertile_until or x.age < self.consent:
                continue
            husband = w.characters.get(x.spouse)
            if not husband or not husband.alive or husband.children >= self.max_children:
                continue
            fert = 1 + 0.1 * (husband.a("fertility") + x.a("fertility"))
            if rng.random() < 1 - (1 - min(0.95, c.birth_chance * fert)) ** step:
                sex = "male" if rng.random() < 0.5 else "female"
                kid = self.new_char(f, f"child of {husband.name}", "family", sex, 0.0, None, father=husband.id)
                husband.children += 1
                self.log("birth", faction=f.name, father=husband.name, sex=kid.sex)
        # adoption: the best grown general joins the family
        grown = [x for x in men if x.age >= self.manhood]
        if len(grown) < c.family_target and rng.random() < c.adoption_chance:
            gens = [x for x in self.members(f.name) if x.kind == "general"
                    and x.region is not None and x.age >= self.manhood]
            if gens:
                best = max(gens, key=lambda g: (g.a("command") + g.a("influence"), -g.id))
                best.kind = "family"
                self.log("adoption", faction=f.name, character=best.name)
        if not any(x.role == "leader" for x in fam) or not any(x.role == "heir" for x in fam):
            self.succession(f)

    def age_agents(self, f: FactionState) -> None:
        """Without the family part agents still grow old and die."""
        if not self.w.on("agents"):
            return
        step = self.cfg.ageing_per_turn
        for x in [x for x in self.members(f.name) if x.kind in AGENT_KINDS]:
            x.age += step
            if x.age >= self.max_age:
                self.kill(x, "old age")

    def succession(self, f: FactionState) -> None:
        if not f.alive or not f.has_family or not self.w.on("family"):
            return
        fam = [x for x in self.members(f.name) if x.family and x.sex == "male"]
        leader = next((x for x in fam if x.role == "leader"), None)

        def worth(x: Character):
            return (x.age >= self.manhood, x.a("influence") + x.a("command") + x.a("management"), x.age, -x.id)
        if leader is None:
            heir = next((x for x in fam if x.role == "heir"), None)
            if heir is None and fam:
                heir = max(fam, key=worth)
            if heir is not None:
                heir.role = "leader"
                leader = heir
                self.log("new_leader", faction=f.name, character=heir.name)
                for r in self.owned(f.name):
                    r.order -= 0.05
            elif D.truthy(self.w.caps.get("outside_family_succession")):
                gens = [x for x in self.members(f.name) if x.kind == "general" and x.age >= self.manhood]
                if gens:
                    g = max(gens, key=worth)
                    g.kind, g.role = "family", "leader"
                    leader = g
                    self.log("new_house", faction=f.name, character=g.name)
            if leader is None:
                self.eliminate(f, None, "no family left")
                return
        if not any(x.role == "heir" for x in fam):
            rest = [x for x in fam if x is not leader]
            if rest:
                h = max(rest, key=worth)
                h.role = "heir"

    # -- agents --------------------------------------------------------------------------------
    def agent_kinds_for(self, f: FactionState, r: RegionState) -> List[str]:
        """The agents a settlement can train: its buildings' agent lines, or the game's defaults."""
        if self.w.on("buildings") and r.named:
            kinds = set()
            for lv in self.levels_of(r):
                for cap in lv.caps:
                    if cap.key == "agent" and self.cap_holds(cap, f, r):
                        kinds.add(cap.target)
            if kinds or self.w.chains:
                return sorted(k for k in kinds if k in self.cfg.agent_cost)
        if r.level < 1:
            return []
        return [k for k in DEFAULT_AGENTS.get(self.w.game.id, ()) if k != "priest" or f.religion]

    def train_agents(self, f: FactionState) -> None:
        if not self.w.on("agents"):
            return
        c, w = self.cfg, self.w
        mine = self.owned(f.name)
        if not mine:
            return
        have = {}
        for x in self.members(f.name):
            if x.kind in AGENT_KINDS:
                have[x.kind] = have.get(x.kind, 0) + 1
        cap = max(1, round(c.agents_per_region * len(mine)))
        per_turn = int(w.db_num("recruitment.max_agents_per_turn", 2))
        trained = 0
        at_war = any(w.relation(f.name, g) == "war" and g != w.rebels for g in w.factions if g != f.name)
        wanted = ["merchant", "priest", "diplomat"] + (["spy", "assassin"] if at_war else ["spy"])
        for kind in wanted:
            if trained >= per_turn or have.get(kind, 0) >= cap:
                continue
            cost = round(c.agent_cost.get(kind, 500) * w.unit_cost_mult)
            if f.money - cost < 2 * c.reserve:
                continue
            for r in sorted(mine, key=lambda r: -r.level):
                if kind in self.agent_kinds_for(f, r):
                    self.new_char(f, f"{kind} {w.next_id}", kind, "male", 25.0, r.name, {self.skill_attr(kind): c.agent_skill})
                    f.money -= cost
                    trained += 1
                    have[kind] = have.get(kind, 0) + 1
                    break

    @staticmethod
    def skill_attr(kind: str) -> str:
        return {"spy": "subterfuge", "assassin": "subterfuge", "diplomat": "influence", "merchant": "trade",
                "priest": "piety", "princess": "charm", "heretic": "piety", "witch": "piety",
                "inquisitor": "piety"}.get(kind, "subterfuge")

    def chance(self, base: float, lo: float = 5, hi: float = 95) -> float:
        return max(lo, min(hi, base)) / 100.0

    def agents_turn(self, f: FactionState) -> None:
        if not self.w.on("agents"):
            return
        w, c, rng = self.w, self.cfg, self.rng
        agents = [x for x in self.members(f.name) if x.kind in AGENT_KINDS and x.region is not None]
        if not agents:
            return
        mine = self.owned(f.name)
        enemies = [r for r in self.frontier_targets(f.name) if r.owner != w.rebels]
        for a in agents:
            if not a.alive or not f.alive:
                continue
            skill = max(0, a.a(self.skill_attr(a.kind)))
            if a.kind == "spy" and enemies:
                t = rng.choice(enemies)
                if rng.random() < self.chance(w.db_num("agents.spy_base_chance", 40) + 8 * skill):
                    self.spied.add((f.name, t.name))
                    t.order -= c.spy_unrest
                elif rng.random() < 0.3:
                    self.kill(a, "caught spying")
            elif a.kind == "assassin":
                targets = [x for r in enemies for g, lst in r.chars.items() if g != f.name for x in lst if x.alive]
                if targets:
                    t = rng.choice(targets)
                    if rng.random() < 0.5:
                        continue
                    guard = max(0, t.a("subterfuge")) + (4 if t.role else 1 if t.family else 0)
                    base = w.db_num("agents.assassinate_base_chance", 33) * 0.75 ** guard * (1 + 0.1 * skill)
                    lo = w.db_num("agents.assassinate_chance_min", 5)
                    hi = w.db_num("agents.assassinate_chance_max", 95)
                    if rng.random() < self.chance(base, lo, hi):
                        self.log("assassination", faction=f.name, target=t.name, target_faction=t.faction,
                                 role=t.role or t.kind)
                        self.kill(t, "assassinated")
                    elif rng.random() < 0.5:
                        self.kill(a, "caught assassinating")
            elif a.kind == "diplomat":
                self.diplomats[f.name] = self.diplomats.get(f.name, 0) + 1 + 0.2 * skill
                rebel = [self.w.regions[n] for r in mine for n in sorted(r.neighbours)
                         if self.w.regions[n].owner == w.rebels]
                if rebel:
                    t = rebel[0]
                    cost = round(c.bribe_cost_per_pop * t.population)
                    base = w.db_num("bribery.base_settlement_chance", 0.8) * 100 * (1 + 0.1 * skill) / 2
                    if f.money - cost > 3 * c.reserve and rng.random() < self.chance(base):
                        f.money -= cost
                        t.forces.pop(w.rebels, None)
                        self.set_owner(t, f.name)
                        self.log("bribe", faction=f.name, region=t.name, cost=cost)
            elif a.kind == "merchant":
                gain = c.merchant_income * (1 + 0.2 * skill) * w.db_num("merchants.base_income_modifier", 1.0)
                f.money += round(gain)
                self.merchant_money[f.name] = self.merchant_money.get(f.name, 0) + round(gain)
            elif a.kind in ("priest", "inquisitor") and f.religion and self.w.on("religion"):
                r = w.regions[a.region]
                if r.owner != f.name and mine:
                    self.place(a, min(mine, key=lambda r: r.religions.get(f.religion, 0)).name)
                    r = w.regions[a.region]
                rate = w.db_num("religion.priest_conversion_rate_offset", 0.015) + \
                    w.db_num("religion.priest_conversion_rate_modifier", 0.004) * skill
                self.convert(r, f.religion, rate)
                if f.name != w.pope and f.religion == self.pope_religion:
                    f.papal = min(1.0, f.papal + 0.003)
            elif a.kind in ("heretic", "witch") and self.w.on("religion"):
                r = w.regions[a.region]
                if "heretic" in self.w.religion_names:
                    self.convert(r, "heretic", w.db_num("religion.heretic_conversion_rate_offset", 0.025))
                r.order -= 0.05
            elif a.kind == "princess":
                self.princess_turn(f, a)

    def princess_turn(self, f: FactionState, p: Character) -> None:
        """A princess marries into another faction (better relations, maybe an
        alliance) or into her own faction's best general (he joins the family)."""
        w, rng = self.w, self.rng
        if rng.random() > 0.15:
            return
        others = [g for g in sorted(self.near_factions(f.name)) if w.relation(f.name, g) != "war"
                  and w.factions[g].has_family]
        if others and self.w.on("diplomacy") and rng.random() < 0.6:
            g = rng.choice(others)
            self.adjust_attitude(f.name, g, 0.3)
            self.adjust_attitude(g, f.name, 0.3)
            self.log("royal_marriage", faction=f.name, with_faction=g, character=p.name)
            if w.relation(f.name, g) == "neutral" and w.attitude.get((g, f.name), 0) >= self.cfg.alliance_attitude:
                self.set_relation(f.name, g, "allied")
            self.kill_quietly(p)
            return
        gens = [x for x in self.members(f.name) if x.kind == "general" and x.spouse is None and x.age >= self.manhood]
        if gens:
            g = max(gens, key=lambda x: (x.a("command"), -x.id))
            g.kind, g.spouse = "family", p.id
            p.kind, p.spouse = "family", g.id
            self.place(p, None)
            self.log("marriage", faction=f.name, character=g.name, adopted=True)

    def kill_quietly(self, c: Character) -> None:
        self.place(c, None)
        c.alive = False
        court = self.w.factions[c.faction].court
        if c in court:
            court.remove(c)
