"""Every number the simulator uses that the mod's files don't supply.

These are the model's own values, chosen to give plausible campaigns. They
are not read from the engine and haven't been fitted to real campaigns yet.
Override any of them with a JSON object of the same names.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Dict, List


@dataclass
class SimConfig:
    # economy
    tax_factor: float = 1.5            # tax = tax_factor * population ** tax_power
    tax_power: float = 0.75
    farm_income: float = 80.0          # per farm level
    trade_income: float = 60.0         # per resource, scaled up with settlement level
    building_income: float = 30.0      # per building
    castle_income_factor: float = 0.7
    upgrade_costs: List[int] = field(default_factory=lambda: [0, 600, 1200, 2400, 4800, 9600])
    building_cost: int = 800           # one more building in a settlement
    max_buildings_per_level: int = 4
    reserve: int = 500                 # money the AI keeps back
    # population
    growth_base: float = 0.010
    growth_per_farm: float = 0.004
    growth_squalor: float = 0.020      # taken off as the settlement fills its level
    top_level_capacity: int = 40000
    sack_population_loss: float = 0.25
    # recruitment
    recruit_slots_base: int = 1
    recruit_slots_per_two_levels: int = 1
    upkeep_cap: float = 0.75           # army upkeep as a share of income the AI will accept
    unit_scale: float = 1.0            # soldiers per unit against export_descr_unit.txt
    generic_unit: Dict[str, int] = field(default_factory=lambda: {
        "soldiers": 60, "attack": 5, "charge": 2, "armour": 3, "defence": 3, "shield": 0,
        "hit_points": 1, "morale": 5, "cost": 400, "upkeep": 120})
    # battles
    stat_scale: float = 20.0
    morale_scale: float = 40.0
    exp_bonus: float = 0.05
    battle_sigma: float = 0.25         # spread of battle luck
    wall_bonus_per_level: float = 0.15
    castle_defence_bonus: float = 0.25
    winner_loss_factor: float = 0.5
    loser_loss_min: float = 0.6
    unit_break_share: float = 0.15     # a unit under this share of its men is disbanded
    garrison_units: int = 1            # units left at home when an army marches
    # AI
    attack_ratio: Dict[str, float] = field(default_factory=lambda: {
        "genghis": 1.0, "napoleon": 1.1, "caesar": 1.2, "mao": 1.3, "henry": 1.4,
        "stalin": 1.5, "smith": 1.6, "default": 1.3})
    war_chance: float = 0.04           # per turn, for a faction with nothing to attack
    war_ratio: float = 1.2             # own strength over the target's before declaring war
    peace_chance: float = 0.10         # per turn, for a war with no shared border
    rebel_garrison_growth: float = 0.0 # rebel garrisons regain this share of their men per turn
    # the campaign AI's labels (0.8.1, part "cai"): wars come from each faction's label. The other reading,
    # part "cai_scale" (off by default), scales the numbers above by shares from each label instead
    cai_war_chance: Dict[str, float] = field(default_factory=lambda: {
        "invade_immediate": 0.60, "invade_start": 0.40, "invade_opportunistic": 0.30, "invade_raids": 0.25,
        "invade_buildup": 0.12, "invade_none": 0.0})       # per turn, at invade priority cai_priority_scale
    cai_priority_scale: float = 400.0  # the chance above doubles at twice this priority (at most), quarters below
    cai_peace_chance: float = 0.35     # per turn, when the label wants peace and the other side agrees
    cai_ally_warmth: float = 0.03      # opinion gained per turn towards a faction the label wants as an ally
    cai_attack_factor: Dict[str, float] = field(default_factory=lambda: {
        "invade_immediate": 0.85, "invade_start": 0.95, "invade_opportunistic": 0.95, "invade_raids": 1.0,
        "invade_buildup": 1.2, "invade_none": 1.35})       # times the troop persona's attack ratio, per enemy
    cai_rebel_priority: float = 600.0  # a label's invade priority on rebels at which it attacks them on the least edge
    cai_difficulty: str = "medium"     # the campaign difficulty the labels see
    # parts of the campaign to model (0.6); a part also stays off when the mod lacks its files
    parts: Dict[str, bool] = field(default_factory=lambda: {
        "family": True, "agents": True, "diplomacy": True, "religion": True, "unrest": True, "pope": True,
        "senate": True, "missions": True, "buildings": True, "mercenaries": True, "fleets": True, "hordes": True,
        "emergence": True, "forts": True, "script": True, "cai": True, "cai_scale": False})
    # family and traits (descr_campaign_db.xml family_tree values replace the ages where the mod has them)
    ageing_per_turn: float = 0.5        # years a character ages each turn
    death_base: float = 0.004           # yearly chance of death at any age
    death_gompertz: float = 0.00012     # yearly chance of death grows as this * e ** (0.085 * age)
    marriage_chance: float = 0.15       # per turn, an unmarried grown man of the family
    birth_chance: float = 0.30          # per year, a married couple of child-bearing age
    adoption_chance: float = 0.10       # per turn, while the family has fewer grown men than family_target
    family_target: int = 3
    command_bonus: float = 0.06         # battle strength per point of the commander's command
    management_bonus: float = 0.03      # income per point of the governor's management
    general_death_loser: float = 0.25   # chance the beaten commander dies
    general_death_winner: float = 0.04
    command_gain_chance: float = 0.30   # a winning commander gains a point of command
    # agents
    agent_cost: Dict[str, int] = field(default_factory=lambda: {
        "spy": 400, "assassin": 600, "diplomat": 300, "merchant": 500, "priest": 500})
    agents_per_region: float = 0.25     # most agents of a kind: this * regions, at least one
    agent_skill: int = 2                # starting skill of an agent the model trains
    spy_attack_bonus: float = 0.15      # an attack on a region a spy has scouted
    spy_unrest: float = 0.10
    merchant_income: float = 60.0       # per merchant per turn, scaled by skill
    bribe_cost_per_pop: float = 2.0     # money per head to bribe a rebel settlement
    # diplomacy offers
    offer_chance: float = 0.25          # per turn, a faction makes one offer
    alliance_attitude: float = 0.25     # least attitude for an alliance
    trade_income: float = 0.04          # extra income per trading partner, as a share of income
    peace_weakness: float = 0.8         # sues for peace when its strength falls under this share of the enemy's
    vassal_ratio: float = 4.0           # a small faction at war with one this many times stronger may submit
    vassal_tribute: float = 0.15        # share of a vassal's income paid to its overlord
    vassal_annex_turns: int = 0         # 0: never; else turns as a vassal before the overlord annexes it
    betrayal_chance: float = 0.01       # per turn, a strong ally with a shared border breaks the alliance
    call_to_arms: float = 0.5           # chance an ally joins a war declared on its friend
    # religion and public order
    conversion_rate: float = 0.02       # per turn towards the owner's religion (descr_campaign_db owner_conversion_default_rate)
    religion_building_rate: float = 0.004   # per religion_level point of the settlement's buildings
    religion_unrest: float = 0.20       # descr_campaign_db religion_unrest_modifier / 100
    culture_unrest: float = 0.15        # Rome: settlement of another culture
    distance_unrest: float = 0.03       # per region between the settlement and its faction's capital
    conquest_unrest: float = 0.25       # fades over ten turns
    squalor_unrest: float = 0.25        # at a full settlement
    building_order: float = 0.04        # per law_bonus or happiness_bonus point
    garrison_order: float = 0.03        # per unit in the settlement, up to 8 units
    revolt_below: float = 0.6           # public order under which a settlement may revolt
    revolt_rate: float = 0.3            # chance per turn per point of order under revolt_below (capped)
    brigand_chance: float = 0.05        # unruly region: rebels gather there this turn
    # the Pope (M2EX) and the senate (REX)
    excommunicate_below: float = 0.15
    pardon_above: float = 0.45
    papal_war_penalty: float = 0.03     # each battle a Catholic starts against a Catholic
    papal_capture_penalty: float = 0.08
    papal_drift: float = 0.02           # back towards 0.5 each turn
    crusade_chance: float = 0.10        # per turn once crusades may be called
    crusade_turns: int = 10
    crusade_bonus: float = 0.15
    jihad_religions: List[str] = field(default_factory=lambda: ["islam"])
    civil_war_share: float = 0.40       # a member holding this share of its superfaction's lands
    civil_war_regions: int = 12         # ... and at least this many regions
    senate_reward: int = 2000
    # missions
    mission_chance: float = 0.06
    mission_turns: int = 10
    mission_reward: int = 1500          # when descr_missions.txt has no money paybacks
    # buildings by name
    cap_income: float = 40.0            # income per trade_base_income_bonus / income_bonus point
    cap_growth: float = 0.002           # population growth per population_growth_bonus point
    wall_bonus_per_cap: float = 0.10    # defence per wall_level / tower_level / gate_strength point
    # mercenaries
    merc_reserve: int = 2000            # money a faction keeps when hiring
    merc_upkeep_factor: float = 1.0
    # fleets
    sea_grid_max: int = 1200            # big maps are read at a coarser scale to find the seas
    sea_range: float = 0.12             # coasts this share of the map's width apart by sea are linked
    naval_battle_chance: float = 0.35
    blockade_loss: float = 0.5          # trade income a blockaded settlement loses
    landing_penalty: float = 0.85       # an army attacking from the sea
    navy_share: float = 0.15            # share of military spending a coastal faction puts into ships
    # hordes and emerging factions
    emerge_garrison: int = 4            # units an emerging faction starts with
    emerge_money: int = 3000
    # forts
    fort_bonus: float = 0.3
    # run
    stop_when_one_left: bool = True

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "SimConfig":
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError("unknown sim config keys: " + ", ".join(unknown))
        cfg = cls()
        for k, v in data.items():
            cur = getattr(cfg, k)
            if isinstance(cur, dict):
                if not isinstance(v, dict):
                    raise ValueError(f"sim config {k} must be an object")
                if k == "parts":
                    bad = sorted(set(v) - set(cur))
                    if bad:
                        raise ValueError("unknown sim parts: " + ", ".join(bad) + " (known: " + ", ".join(cur) + ")")
                    v = {p: bool(x) for p, x in v.items()}
                cur.update(v)
            else:
                setattr(cfg, k, type(cur)(v) if not isinstance(cur, list) else list(v))
        return cfg

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)
