"""The campaign AI's decisions in the simulator (TWEX 0.8.1).

With the part "cai" on, a faction's wars and peace come from its label in
descr_campaign_ai_db_ex.xml, read the way the engine reads it
(ai.cai_eval.evaluate), instead of the simulator's flat war chance.

Each turn, for every other faction it borders or is at war with, the
faction's label is asked what it decides about that faction. The situation
is measured from the simulated campaign: strengths on the shared frontier,
whole armies, income, attitudes, wars, turn and settlements. Then:

* not at war: of the targets whose decision is to invade, the one with the
  highest invade priority (after the label's globals) may get a war. The
  chance comes from the kind of invasion (immediate is likelier than
  buildup) and grows with the priority, so a label that invades more and
  harder makes more wars;
* at war: a decision with want_peace makes peace likelier; the kind of
  invasion sets how strong an army must be before it attacks that enemy
  (immediate lower, buildup higher);
* want_ally raises the faction's opinion of that faction, so the
  simulator's alliance offers follow;
* the defence decision sets how many units stay home when armies march.

What is the model's own: the measures of the situation, the war chance per
kind of invasion and the effects on attacks and garrisons. They follow the
meaning of each field and decision, not the engine's code for carrying the
decisions out, and haven't been fitted to real campaigns yet (SimConfig
cai_* values).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ..ai import cai_eval

# relation and attitude -> the engine's stance names
def stance_of(relation: str, attitude: float) -> str:
    if relation == "war":
        return "AtWar"
    if relation == "allied":
        return "Allied"
    if attitude <= -0.5:
        return "Hostile"
    if attitude <= -0.15:
        return "Suspicious"
    return "Neutral"


class CaiMixin:
    """Mixed into Simulation; uses its world, config and helpers."""

    # -- measures ------------------------------------------------------------------
    def _fronts(self, f) -> Dict[str, Tuple[float, float]]:
        """other -> (f's strength on their shared frontier, theirs), counting armies inside the other's lands.
        Worked out from f's own regions and armies only, so rebels' many towns cost nothing."""
        w = self.w
        mine, theirs = {}, {}
        for r in self.owned(f.name):
            here = r.forces.get(f.name, [])
            owners = {w.regions[n].owner for n in r.neighbours} - {f.name}
            if here and owners:
                st = self.strength(here)
                for g in owners:
                    mine[g] = mine.get(g, 0.0) + st
            for g, units in r.forces.items():          # their armies inside our lands
                if g != f.name and units:
                    theirs[g] = theirs.get(g, 0.0) + self.strength(units)
            for n in r.neighbours:                     # their forces in their towns beside ours
                rn = w.regions[n]
                g = rn.owner
                if g != f.name and rn.forces.get(g) and (g, n) not in self._front_seen:
                    self._front_seen.add((g, n))
                    theirs[g] = theirs.get(g, 0.0) + self.strength(rn.forces[g])
        for n in self.army_at.get(f.name, ()):          # our armies inside their lands
            r = w.regions[n]
            if r.owner != f.name and r.forces.get(f.name):
                mine[r.owner] = mine.get(r.owner, 0.0) + self.strength(r.forces[f.name])
        return {g: (mine.get(g, 0.0), theirs.get(g, 0.0)) for g in set(mine) | set(theirs)}

    def _ratio(self, x: float, y: float) -> float:
        if y <= 0:
            return 10.0 if x > 0 else 1.0
        return round(min(10.0, x / y), 3)

    def _wars_of(self, name: str) -> List[str]:
        w = self.w
        out = []
        for (a, b), state in w.relations.items():
            if state == "war" and name in (a, b):
                o = b if a == name else a
                if o != w.rebels and o in w.factions and w.factions[o].alive:
                    out.append(o)
        return out

    def cai_situation(self, f, g: str, beside: set, strongest: Optional[str]) -> Dict[str, object]:
        w, c = self.w, self.cfg
        rel = w.relation(f.name, g)
        att = w.attitude.get((f.name, g), 0.0)
        their_att = w.attitude.get((g, f.name), 0.0)
        own, theirs = self.fstrength(f.name), self.fstrength(g)
        allies = [o for (a, b), s in w.relations.items() if s == "allied" and f.name in (a, b)
                  for o in [(b if a == f.name else a)] if o in w.factions and w.factions[o].alive]
        their_enemies = [e for e in self._wars_of(g) if e != f.name]
        my_wars = self._wars_of(f.name)
        busy = [e for e in my_wars if e in beside]
        front_own, front_theirs = self.front_now.get(g, (0.0, 0.0))
        key = (f.name, g) if f.name < g else (g, f.name)
        cease = self.peace_turn.get(key)
        allied_since = self.allied_turn.get(key)
        fg = w.factions[g]
        return {
            "stance": stance_of(rel, att),
            "frontline_balance": self._ratio(front_own, front_theirs),
            "free_strength_balance": self._ratio(front_own, max(front_theirs, 0.5 * theirs)),
            "military_balance": self._ratio(own, theirs),
            "production_balance": self._ratio(max(0, f.income), max(0, fg.income)),
            "military_balance_plus_enemies": self._ratio(own, theirs + sum(self.fstrength(e) for e in their_enemies)),
            "alliance_military_balance": self._ratio(own + sum(self.fstrength(a) for a in allies), theirs),
            "faction_standing": round(att, 3),
            "target_faction_standing": round(their_att, 3),
            "target_global_standing": 0.0,
            "global_standing": 0.0,
            "num_enemies": len(my_wars),
            "target_num_enemies": len(self._wars_of(g)),
            "num_busy_enemies": len(busy),
            "is_neighbour": g in beside,
            "strongest_neighbour": g == strongest,
            "target_human": False,
            "excommunicated": bool(getattr(f, "excommunicated", False)),
            "enemy_excommunicated": bool(getattr(fg, "excommunicated", False)),
            "trusted_ally": rel == "allied" and att >= 0.5 and their_att >= 0.5,
            "trusted_ally_enemy": any(w.relation(a, g) == "war" for a in allies
                                      if w.attitude.get((f.name, a), 0.0) >= 0.5),
            "is_protectorate": w.vassals.get(g) == f.name,
            "target_faction": g,
            "target_religion": fg.religion or "",
            "num_turns_allied": (self.turn - allied_since) if allied_since is not None else 0,
            "num_turns_ceasfire": (self.turn - cease) if cease is not None else -1,
            "turn_number": self.turn,
            "num_settlements": len(self.owned(f.name)),
            "rand": round(self.rng.random(), 3),
            "difficulty": c.cai_difficulty,
        }

    def cai_decide(self, f, g: str, beside: set, strongest: Optional[str]) -> dict:
        w = self.w
        label = w.labels.get(f.name)
        sit = self.cai_situation(f, g, beside, strongest)
        r = cai_eval.evaluate(label, sit, w.cai_orders, w.cai_globals)
        a = r["attitude"]
        pri = r["invade_priority_after_globals"]
        if pri is None:
            pri = a.get("invade_priority", 0)
        return {"invade": a.get("invade", "invade_none"), "priority": int(pri or 0),
                "defense": a.get("defense", "defend_normal"), "want_peace": bool(a.get("want_peace")),
                "want_ally": bool(a.get("want_ally")), "force": bool(a.get("force_invade"))}

    # -- the turn ------------------------------------------------------------------
    def cai_diplomacy(self, f) -> None:
        """Wars, peace and friendships from the faction's label (replaces the flat war chance)."""
        w, c = self.w, self.cfg
        mine = self.owned(f.name)
        beside = {w.regions[n].owner for r in mine for n in r.neighbours} - {f.name, w.rebels}
        beside = {g for g in beside if g in w.factions and w.factions[g].alive}
        enemies = set(self._wars_of(f.name))
        strongest = max(sorted(beside), key=self.fstrength) if beside else None
        self.army_at = {}
        for n, r in w.regions.items():
            for g, units in r.forces.items():
                if units:
                    self.army_at.setdefault(g, []).append(n)
        self._front_seen = set()
        self.front_now = self._fronts(f)
        decisions: Dict[str, dict] = {}
        for g in sorted(beside | enemies):
            decisions[g] = self.cai_decide(f, g, beside, strongest)
        if w.rebels in w.factions and any(w.regions[n].owner == w.rebels for r in mine for n in r.neighbours):
            decisions[w.rebels] = self.cai_decide(f, w.rebels, beside, strongest)   # how keen on rebel towns
        self.cai_seen[f.name] = decisions
        # defence: the strongest kind it asks for against any enemy or neighbour
        rank = {"defend_minimal": 0, "defend_normal": 1, "defend_raid": 1, "defend_frontline": 2,
                "defend_fortified": 3, "defend_deep": 3}
        worst = max((rank.get(d["defense"], 1) for g, d in decisions.items() if g in enemies and g != w.rebels),
                    default=1)
        self.cai_garrison[f.name] = {0: -1, 1: 0, 2: 0, 3: 1}[worst]
        # a new war: the highest invade priority among targets not yet at war
        cands = []
        for g, d in decisions.items():
            if g in enemies or g == w.rebels or d["invade"] == "invade_none":
                continue
            if w.relation(f.name, g) == "allied" and not d["force"]:
                continue
            if w.vassals.get(g) == f.name or w.vassals.get(f.name) == g:
                continue
            if self.senate_keeps_peace(f.name, g):
                continue
            if w.on("pope") and w.pope in (f.name, g) and not (w.factions[g].excommunicated or f.excommunicated):
                continue
            cands.append((d["priority"], g, d))
        if cands:
            pri, g, d = max(cands)
            chance = c.cai_war_chance.get(d["invade"], 0.0) * min(2.0, max(0.25, pri / c.cai_priority_scale))
            if d["force"] or self.rng.random() < chance:
                was = w.relation(f.name, g)
                self.set_relation(f.name, g, "war")
                self.log("war", faction=f.name, against=g, why=d["invade"], priority=pri,
                         **({"broke_alliance": True} if was == "allied" else {}))
                self.call_allies(f.name, g)
                if w.on("diplomacy"):
                    self.adjust_attitude(g, f.name, -0.5)
        # peace and friendship
        for g, d in decisions.items():
            if g == w.rebels:
                continue
            if g in enemies and d["want_peace"]:
                there = w.factions[g]
                if self.crusade and g == self.crusade.get("target") and f.name in self.crusade.get("joined", ()):
                    continue
                if there.horde:
                    continue
                # the other side agrees when its own label also wants peace, or it is losing
                their = self.cai_seen.get(g, {}).get(f.name)
                agree = (their["want_peace"] if their else False) or self.fstrength(g) < 0.7 * self.fstrength(f.name)
                if agree and self.rng.random() < c.cai_peace_chance:
                    self.set_relation(f.name, g, "neutral")
                    self.log("peace", faction=f.name, with_faction=g, why="want_peace")
            elif d["want_ally"] and w.relation(f.name, g) != "war" and w.on("diplomacy"):
                self.adjust_attitude(f.name, g, c.cai_ally_warmth)

    def cai_need(self, f, owner: str, need: float) -> float:
        """The strength ratio an army needs to attack owner's settlement, after the label's kind of invasion."""
        d = self.cai_seen.get(f.name, {}).get(owner)
        if not d:
            return need
        factor = self.cfg.cai_attack_factor.get(d["invade"], 1.0)
        if owner == self.w.rebels:      # rebel towns: the keener the label (its priority), the smaller the edge it needs
            factor *= 1.15 - 0.3 * min(1.0, max(0, d["priority"]) / self.cfg.cai_rebel_priority)
        return need * factor
