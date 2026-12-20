"""Test mods for the simulator's 0.6 parts: the mods of fixtures.py with the
files each part reads (descr_sm_factions, descr_religions,
descr_campaign_db.xml, traits, buildings, mercenaries, missions, the
campaign script, descr_caps_ex) and a richer descr_strat.txt.

Map as in fixtures.py: Alpha, Beta, Gamma, Delta side by side, sea below.
"""
from pathlib import Path

from . import fixtures

CRLF = "\r\n"


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", CRLF).encode("cp1252"))


def _settlement(region, level, pop, creator, buildings=(), castle=False):
    b = "".join(f"\tbuilding\n\t{{\n\t\ttype {c} {l}\n\t}}\n" for c, l in buildings)
    return (f"settlement{' castle' if castle else ''}\n{{\n\tlevel {level}\n\tregion {region}_Province\n\n"
            f"\tyear_founded 0\n\tpopulation {pop}\n\tplan_set default_set\n\tfaction_creator {creator}\n{b}}}\n\n")


def _char(name, kind, extra, x, y, units=(), traits=""):
    out = f"character\t{name}, {kind}, {extra}x {x}, y {y}\n"
    if traits:
        out += f"traits {traits}\n"
    if units:
        out += "army\n" + "".join(f"unit\t\t{u}\t\t\t\texp 1 armour 0 weapon_lvl 0\n" for u in units)
    return out + "\n"


M2_TRAITS = """Trait GoodCommander
    Characters family
    Level Good_Commander
        Description x
        Threshold  1
        Effect Command  2
    Level Great_Commander
        Description x
        Threshold  3
        Effect Command  4
        Effect Loyalty 1

Trait GoodAdministrator
    Characters family
    Level Good_Administrator
        Threshold  1
        Effect Management  2

Trait NaturalSpy
    Characters spy
    Level Spy
        Threshold  1
        Effect Subterfuge  3

;------------------------------------------
Trigger t1
    WhenToTest PostBattle
    Affects GoodCommander  1  Chance  50
"""

M2_EDB = """hidden_resources sparta rome

building core_building
{
    levels wooden_pallisade wooden_wall
    {
        wooden_pallisade city requires factions { northern_european, southern_european, }
        {
            capability
            {
                recruit_pool "Peasants"  1   0.5   3  0  requires factions { england, france, papal_states, }
                recruit_pool "Feudal Knights"  1   0.3   2  0  requires factions { england, }
                recruit_pool "Sergeant Spearmen"  1   0.3   2  0  requires factions { france, }
                recruit_pool "Cog"  1   0.2   1  0  requires factions { england, france, }
                recruit_pool "Peasants"  1   0.5   3  0  requires factions { england, } and event_counter holy_war 1
                law_bonus bonus 1
                agent spy  0  requires factions { england, france, }
                agent diplomat  0
                agent merchant  0
            }
            material wooden
            construction  2
            cost  800
            settlement_min village
            upgrades
            {
                wooden_wall
            }
        }
        wooden_wall city requires factions { northern_european, southern_european, }
        {
            capability
            {
                recruit_pool "Peasants"  1   0.6   4  0
                wall_level 1
                trade_base_income_bonus bonus 1
                law_bonus bonus 2
            }
            material wooden
            construction  3
            cost  1600
            settlement_min town
            upgrades
            {
            }
        }
    }
    plugins
    {
    }
}

building temple_catholic
{
    levels small_church church
    {
        small_church requires factions { northern_european, southern_european, }
        {
            capability
            {
                religion catholic 1
                religion_level bonus 1
                happiness_bonus bonus 1
                agent priest  0  requires factions { england, france, }
            }
            material wooden
            construction  1
            cost  400
            settlement_min village
            upgrades
            {
                church
            }
        }
        church requires factions { northern_european, southern_european, }
        {
            capability
            {
                religion_level bonus 2
                happiness_bonus bonus 2
                pope_approval 1
            }
            material wooden
            construction  2
            cost  900
            settlement_min town
            upgrades
            {
            }
        }
    }
    plugins
    {
    }
}
"""

M2_SM = """faction\t\tengland
culture\t\tnorthern_european
religion\tcatholic
horde_min_units\t10
horde_unit\tPeasants
prefers_naval_invasions\tyes
can_have_princess\tyes
has_family_tree\tyes

faction\t\tfrance
culture\t\tnorthern_european
religion\tcatholic
can_have_princess\tyes

faction\t\tpapal_states
culture\t\tsouthern_european
religion\tcatholic
special_faction_type\tpapal_faction

faction\t\tmongols, spawned_on_event
culture\t\tnorthern_european
religion\tpagan
horde_min_units\t4
horde_max_units\t20
horde_min_named_characters\t1
horde_disband_percent_on_settlement_capture\t50
horde_unit\tPeasants

faction\t\tbarons, shadowing england
culture\t\tnorthern_european
religion\tcatholic

faction\t\tslave
culture\t\tsouthern_european
religion\tcatholic
special_faction_type\tslave_faction
"""

M2_DB = """<?xml version="1.0"?>
<root>
   <recruitment>
      <recruitment_slots uint="2"/>
      <max_agents_per_turn uint="1"/>
   </recruitment>
   <religion>
      <priest_conversion_rate_offset float="0.02"/>
      <owner_conversion_default_rate float="0.03"/>
   </religion>
   <family_tree>
      <max_age uint="80"/>
      <age_of_manhood uint="16"/>
      <daughters_age_of_consent uint="16"/>
   </family_tree>
   <settlement>
      <religion_unrest_modifier float="25.0"/>
   </settlement>
   <revolt>
      <max_revolt_chance float="80.0"/>
   </revolt>
   <crusades>
      <crusade_called_start_turn int="2"/>
   </crusades>
</root>
"""

M2_MERCS = """pool Everywhere
\tregions Alpha_Province Beta_Province Gamma_Province Delta_Province
\tunit Peasants\t\texp 1 cost 150 replenish 0.5 - 0.9 max 4 initial 2
\tunit Feudal Knights\t\texp 2 cost 900 replenish 0.1 - 0.2 max 1 initial 1 end_year 1200 religions { catholic }
\tunit Sergeant Spearmen\t\texp 1 cost 300 replenish 0.2 - 0.3 max 2 initial 0 events { gunpowder_discovered }
"""

M2_SCRIPT = """script

set_ai_personality france aggressive napoleon

monitor_event FactionTurnStart FactionType england
    and I_TurnNumber = 2
    console_command add_money england, 7777
    terminate_monitor
end_monitor

monitor_event FactionTurnStart FactionIsLocal
    console_command add_money 100000
end_monitor

monitor_event FactionTurnStart FactionType papal_states
    and I_TurnNumber >= 3
    spawn_army
        faction mongols
        character\tBatu, named character, age 30, x 14, y 4
        unit\t\tPeasants\t\t\t\texp 2 armour 0 weapon_lvl 0
        unit\t\tPeasants\t\t\t\texp 2 armour 0 weapon_lvl 0
        unit\t\tPeasants\t\t\t\texp 2 armour 0 weapon_lvl 0
        unit\t\tPeasants\t\t\t\texp 2 armour 0 weapon_lvl 0
    end
    terminate_monitor
end_monitor

monitor_event SettlementSelected GovernorInResidence
    set_event_counter governor 1
end_monitor

end_script
"""


def make_m2ex_sim_mod(root: Path) -> Path:
    fixtures.make_m2ex_mod(root)
    data = root / "data"
    strat = (
        "campaign\t\timperial_campaign\nplayable\n\tengland\n\tfrance\nend\nunlockable\nend\n"
        "nonplayable\n\tpapal_states\n\tmongols\n\tbarons\n\tslave\nend\n\n"
        "start_date\t1080 summer\nend_date\t1530 winter\ntimescale\t2.00\n\n"
        "faction\tengland, balanced smith\nai_label\t\tdefault\ndenari\t10000\ndenari_kings_purse\t2500\n"
        + _settlement("Alpha", "large_town", 3000, "england", [("core_building", "wooden_pallisade")])
        + _char("William", "named character", "male, leader, age 40, ", 2, 4,
                ["Feudal Knights", "Peasants", "Peasants"], "GoodCommander 3 , GoodAdministrator 1")
        + _char("Robert", "named character", "male, heir, age 20, ", 1, 4, [], "GoodCommander 1")
        + _char("Ranulf", "general", "male, age 35, ", 3, 4, ["Peasants"])
        + _char("Ralph", "spy", "male, age 30, ", 3, 3, [], "NaturalSpy 1")
        + "character_record\t\tMatilda, \tfemale, age 38, alive, never_a_leader\n"
        + "character_record\t\tHenry, \tmale, age 10, alive, never_a_leader\n"
        + "character_record\t\tOld Godwin, \tmale, age 70, dead 2, never_a_leader\n"
        + "relative \tWilliam, \tMatilda, \tRobert, \tHenry, \tend\n\n"
        "faction\tfrance, balanced napoleon\nai_label\t\tdefault\ndenari\t8000\ndenari_kings_purse\t2000\n"
        + _settlement("Beta", "town", 1500, "france", [("core_building", "wooden_pallisade")], castle=True)
        + _char("Philip", "named character", "male, leader, age 30, ", 6, 4, ["Sergeant Spearmen", "Peasants"])
        + _char("Louis", "named character", "male, heir, age 18, ", 5, 4)
        + _char("Henri", "admiral", "male, age 30, ", 6, 0, ["Cog"])
        + _char("Anselm", "priest", "male, age 50, ", 7, 4)
        + _char("Adele", "princess", "female, age 17, ", 5, 3)
        + "fort 7 3 wooden_fort culture northern_european\n\n"
        "faction\tpapal_states, balanced smith\ndenari\t5000\n"
        + _settlement("Gamma", "town", 2000, "papal_states")
        + _char("Urban", "named character", "male, leader, age 60, ", 10, 4, ["Peasants", "Peasants"])
        + _char("Odo", "named character", "male, heir, age 40, ", 9, 4)
        + "faction\tmongols, balanced genghis\ndead_until_resurrected\ndenari\t20000\n\n"
        "faction\tbarons, balanced smith\ndead_until_emerged\ndenari\t1000\n\n"
        "faction\tslave, balanced smith\ndenari\t5000\n"
        + _settlement("Delta", "village", 500, "england")
        + _char("Rebel One", "general", "male, age 30, ", 14, 4, ["Peasants"])
        + "faction_standings\tpapal_states, 0.40\tengland\n"
        "faction_standings\tpapal_states, -0.40\tfrance\n"
        "faction_relationships\tengland, at_war_with\tslave\n"
        "faction_relationships\tfrance, at_war_with\tslave\n"
        "faction_relationships\tpapal_states, at_war_with\tslave\n\n"
        "script\ncampaign_script.txt\n")
    camp = data / "world" / "maps" / "campaign" / "imperial_campaign"
    _w(camp / "descr_strat.txt", strat)
    _w(camp / "campaign_script.txt", M2_SCRIPT)
    _w(camp / "descr_mercenaries.txt", M2_MERCS)
    _w(data / "descr_sm_factions.txt", M2_SM)
    _w(data / "descr_religions.txt", "religions\n{\n\tcatholic\n\torthodox\n\tpagan\n\theretic\n}\n")
    _w(data / "descr_campaign_db.xml", M2_DB)
    _w(data / "export_descr_character_traits.txt", M2_TRAITS)
    _w(data / "export_descr_buildings.txt", M2_EDB)
    _w(data / "descr_missions.txt", "mission take_settlement\n{\n    paybacks\n    {\n        money 2500\n    }\n}\n")
    _w(data / "descr_caps_ex.txt", "outside_family_succession true\nai_disband_when_broke true\n")
    regions = data / "world" / "maps" / "base" / "descr_regions.txt"
    text = regions.read_bytes().decode("cp1252")
    # Delta's people are orthodox: owning it costs a Catholic faction order until they convert
    head, sep, tail = text.rpartition("religions { catholic 100 orthodox 0 }")       # the last record is Delta's
    text = head + "religions { catholic 10 orthodox 90 }" + tail
    regions.write_bytes(text.encode("cp1252"))
    return root


REX_SM = """faction\t\tromans_julii
culture\t\troman

faction\t\tromans_senate
culture\t\troman

faction\t\tgauls
culture\t\tbarbarian
horde_min_units\t2
horde_max_units\t20
horde_max_units_reduction_every_horde\t10
horde_unit_per_settlement_population\t250
horde_min_named_characters\t0
horde_max_percent_army_stack\t80
horde_disband_percent_on_settlement_capture\t25
horde_unit\twarband swordsmen

faction\t\tslave
culture\t\tbarbarian
"""


def make_rex_sim_mod(root: Path) -> Path:
    """Rome: the Julii and the senate share a superfaction; the Gauls start with
    no settlement but an army, so they march as a horde."""
    fixtures.make_rex_mod(root)
    data = root / "data"
    strat = (
        "campaign\t\timperial_campaign\nplayable\n\tromans_julii\nend\nunlockable\n\tgauls\nend\n"
        "nonplayable\n\tromans_senate\n\tslave\nend\n\n"
        "start_date\t-270 summer\nend_date\t14 summer\n\n"
        "faction\tromans_julii, comfortable caesar\nsuperfaction romans_senate\ndenari\t9000\n"
        + _settlement("Alpha", "large_town", 4000, "romans_julii")
        + _char("Flavius Julius", "named character", "leader, age 47, ", 2, 4,
                ["roman hastati", "roman hastati", "peasant"])
        + _char("Lucius Julius", "named character", "heir, age 25, ", 1, 4, ["roman hastati"])
        + _char("Gnaeus", "diplomat", "age 40, ", 3, 3)
        + "faction\tromans_senate, comfortable caesar\nsuperfaction romans_senate\ndenari\t5000\n"
        + _settlement("Gamma", "town", 3000, "romans_senate")
        + _char("Senator", "named character", "leader, age 60, ", 10, 4, ["roman hastati"])
        + "faction\tgauls, balanced genghis\ndenari\t4000\n"
        + _char("Brennus", "named character", "leader, age 35, ", 6, 4,
                ["warband swordsmen", "warband swordsmen", "warband swordsmen", "peasant"])
        + "faction\tslave, balanced smith\ndenari\t5000\n"
        + _settlement("Beta", "village", 600, "gauls") + _settlement("Delta", "town", 700, "slave")
        + _char("Rebel One", "general", "", 14, 4, ["peasant"])
        + "core_attitudes\tromans_julii,\t200\t\tromans_senate\n"
        "faction_relationships\tromans_julii,\t\t600\t\tslave\n"
        "faction_relationships\tgauls,\t\t600\t\tslave\n"
        "faction_relationships\tromans_senate,\t\t600\t\tslave\n")
    _w(data / "world" / "maps" / "campaign" / "imperial_campaign" / "descr_strat.txt", strat)
    _w(data / "descr_sm_factions.txt", REX_SM)
    return root
