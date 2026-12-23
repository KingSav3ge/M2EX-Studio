"""Two tiny mods written to disk for tests, one per game.

The map is 16 x 8 tiles: four regions side by side (Alpha, Beta, Gamma,
Delta, four tiles wide each) with sea along the bottom two rows. The first
faction holds Alpha, the second Beta, and the rebels hold Gamma and Delta.
"""
from pathlib import Path

from twit.formats.tga import Image, write_tga

COLOURS = {"Alpha": (90, 40, 30), "Beta": (30, 100, 50), "Gamma": (200, 180, 20), "Delta": (120, 20, 160)}
SEA = (41, 140, 233)
W, H = 16, 8


def _map() -> Image:
    rgb = bytearray()
    names = list(COLOURS)
    for y in range(H):
        for x in range(W):
            c = SEA if y >= 6 else COLOURS[names[x // 4]]
            if y == 2 and x % 4 == 1:
                c = (0, 0, 0)                     # settlement marker
            rgb += bytes(c)
    return Image(W, H, bytes(rgb))


def _regions(religions: bool) -> str:
    out = []
    for name, rgb in COLOURS.items():
        out.append(f"{name}_Province\r\n\t{name}town\r\n\tslave\r\n\t{name}_Rebels\r\n"
                   f"\t{rgb[0]} {rgb[1]} {rgb[2]}\r\n\tgold, wine\r\n\t5\r\n\t4\r\n")
        if religions:
            out.append("\treligions { catholic 100 orthodox 0 }\r\n")
    return "; test regions\r\n" + "".join(out)


def _settlement(region: str, level: str, pop: int, creator: str, castle: bool = False) -> str:
    return (f"settlement{' castle' if castle else ''}\r\n{{\r\n\tlevel {level}\r\n\tregion {region}_Province\r\n\r\n"
            f"\tyear_founded 0\r\n\tpopulation {pop}\r\n\tplan_set default_set\r\n\tfaction_creator {creator}\r\n"
            "\tbuilding\r\n\t{\r\n\t\ttype core_building wooden_pallisade\r\n\t}\r\n}\r\n\r\n")


def _army(name: str, extra: str, x: int, y: int, units) -> str:
    return (f"character\t{name}, named character, {extra}age 30, x {x}, y {y}\r\ntraits GoodCommander 1\r\narmy\r\n"
            + "".join(f"unit\t\t{u}\t\t\t\texp 1 armour 0 weapon_lvl 0\r\n" for u in units) + "\r\n")


M2_EDU = """type             Peasants
dictionary       Peasants      ; a comment
category         infantry
class            light
soldier          Peasants, 60, 0, 0.8
attributes       sea_faring, can_withdraw
stat_health      1, 0
stat_pri         4, 1, no, 0, 0, melee, melee_simple, piercing, spear, 25, 1
stat_pri_armour  0, 1, 0, flesh
stat_mental      3, low, untrained
stat_cost        1, 110, 90, 30, 40, 110, 4, 20
ownership        england, france, slave

type             Feudal Knights
dictionary       Feudal_Knights
category         cavalry
class            heavy
soldier          Feudal_Knights, 40, 0, 1
stat_health      1, 0
stat_pri         13, 6, no, 0, 0, melee, melee_blade, piercing, spear, 25, 1
stat_pri_armour  7, 5, 4, metal
stat_mental      9, normal, trained
stat_cost        1, 590, 250, 100, 85, 590, 4, 140
ownership        england

type             Sergeant Spearmen
dictionary       Sergeant_Spearmen
category         infantry
class            spearmen
soldier          Sergeant_Spearmen, 75, 0, 1
stat_health      1, 0
stat_pri         7, 2, no, 0, 0, melee, melee_blade, piercing, spear, 25, 1
stat_pri_armour  5, 2, 6, metal
stat_mental      7, normal, trained
stat_cost        1, 430, 155, 75, 60, 430, 4, 100
ownership        france

type             Cog
dictionary       Cog
category         ship
class            light
soldier          Peasants, 20, 0, 1
stat_cost        1, 600, 100, 0, 0, 600
ownership        england, france
""".replace("\n", "\r\n")

RTW_EDU = """type             roman hastati
dictionary       roman_hastati
category         infantry
class            heavy
soldier          roman_hastati, 40, 0, 1
stat_health      1, 0
stat_pri         7, 2, pilum, 35, 2, thrown, blade, piercing, spear, 13 ,1
stat_pri_armour  5, 4, 5, metal
stat_mental      6, normal, trained
stat_cost        1, 440, 170, 50, 80, 440
ownership        romans_julii

type             warband swordsmen
dictionary       warband_swordsmen
category         infantry
class            light
soldier          warband_sword, 60, 0, 1
stat_health      1, 0
stat_pri         9, 3, no, 0, 0, melee, simple, slashing, sword, 25 ,1
stat_pri_armour  3, 3, 5, flesh
stat_mental      5, impetuous, untrained
stat_cost        1, 400, 200, 40, 60, 400
ownership        gauls, slave

type             peasant
dictionary       peasant
category         infantry
class            light
soldier          peasant, 60, 0, 0.7
stat_health      1, 0
stat_pri         1, 1, no, 0, 0, melee, simple, piercing, knife, 25 ,1
stat_pri_armour  0, 1, 0, flesh
stat_mental      0, low, untrained
stat_cost        1, 100, 100, 20, 30, 100
ownership        romans_julii, gauls, slave
""".replace("\n", "\r\n")


def _write(root: Path, strat: str, regions: str, edu: str) -> Path:
    base = root / "data" / "world" / "maps" / "base"
    camp = root / "data" / "world" / "maps" / "campaign" / "imperial_campaign"
    base.mkdir(parents=True)
    camp.mkdir(parents=True)
    write_tga(base / "map_regions.tga", _map())
    (base / "descr_regions.txt").write_bytes(regions.encode("cp1252"))
    (camp / "descr_strat.txt").write_bytes(strat.encode("cp1252"))
    (root / "data" / "export_descr_unit.txt").write_bytes(edu.encode("cp1252"))
    return root


def make_m2ex_mod(root: Path) -> Path:
    strat = (
        "; test campaign\r\ncampaign\t\timperial_campaign\r\nplayable\r\n\tengland\r\n\tfrance\r\nend\r\n"
        "unlockable\r\nend\r\nnonplayable\r\n\tslave\r\nend\r\n\r\n"
        "start_date\t1080 summer\r\nend_date\t1530 winter\r\ntimescale\t2.00\r\n"
        "unit_upkeep_multiplier 1.0\r\n\r\nresource\tgold,\t2,\t4\r\n\r\n"
        "faction\tengland, balanced smith\r\nai_label\t\tdefault\r\ndenari\t10000\r\ndenari_kings_purse\t2500\r\n"
        + _settlement("Alpha", "large_town", 3000, "england")
        + _army("William", "male, leader, ", 2, 4, ["Feudal Knights", "Peasants", "Peasants"])
        + "character_record\t\tMatilda, \tfemale, age 43, alive, never_a_leader\r\n\r\n"
        "faction\tfrance, balanced napoleon\r\nai_label\t\tdefault\r\ndenari\t8000\r\ndenari_kings_purse\t2000\r\n"
        + _settlement("Beta", "town", 1500, "france", castle=True)
        + _army("Philip", "male, leader, ", 6, 4, ["Sergeant Spearmen", "Peasants"])
        + "character\tHenri, admiral, male, age 30, x 6, y 0\r\narmy\r\nunit\t\tCog\t\t\t\texp 0 armour 0 weapon_lvl 0\r\n\r\n"
        "faction\tslave, balanced smith\r\ndenari\t5000\r\n"
        + _settlement("Gamma", "village", 600, "slave") + _settlement("Delta", "village", 500, "slave")
        + _army("Rebel One", "male, ", 10, 4, ["Peasants"]).replace("named character", "general")
        + _army("Rebel Two", "male, ", 14, 4, ["Peasants"]).replace("named character", "general")
        + "faction_standings\tengland, 0.20\tfrance\r\n"
        "faction_relationships\tengland, at_war_with\tslave\r\n"
        "faction_relationships\tfrance, at_war_with\tslave\r\n\r\n"
        "region Alpha_Province\r\nfarming_level 0\r\n\r\nscript\r\ncampaign_script.txt\r\n")
    return _write(root, strat, _regions(True), M2_EDU)


def make_rex_mod(root: Path) -> Path:
    strat = (
        "campaign\t\timperial_campaign\r\nplayable\r\n\tromans_julii\r\nend\r\nunlockable\r\n\tgauls\r\nend\r\n"
        "nonplayable\r\n\tslave\r\nend\r\n\r\nland_bridge_toggle\r\n\r\n"
        "start_date\t-270 summer\r\nend_date\t14 summer\r\n\r\nunit_cost_multiplier\t\t1.5\r\n\r\n"
        "brigand_spawn_value 10\r\npirate_spawn_value 28\r\n\r\nlandmark\tpharos\t3,\t2\r\n"
        "resource\tgold,\t2,\t4\r\n\r\n"
        "faction\tromans_julii, comfortable caesar random\r\nsuperfaction romans_senate\r\ndenari\t5000\r\n"
        + _settlement("Alpha", "large_town", 4000, "romans_julii")
        + _army("Flavius Julius", "leader, ", 2, 4, ["roman hastati", "roman hastati", "peasant"]).replace(
            "age 30, x", "age 47, , x")
        + "character_record\t\tAmulius Julius, \tmale, command 0, influence 0, management 0, subterfuge 0, "
          "age 13, alive, never_a_leader\r\n\r\n"
        "faction\tgauls, balanced genghis\r\ndenari\t4000\r\n"
        + _settlement("Beta", "town", 1800, "gauls")
        + _army("Brennus", "leader, ", 6, 4, ["warband swordsmen", "peasant"])
        + "faction\tslave, balanced smith\r\ndenari\t5000\r\n"
        + _settlement("Gamma", "town", 900, "slave") + _settlement("Delta", "town", 700, "slave")
        + _army("Rebel One", "", 10, 4, ["peasant"]).replace("named character", "general")
        + "core_attitudes\tromans_julii,\t400\t\tgauls\r\ncore_attitudes\tromans_julii,\t600\t\tslave\r\n"
        "faction_relationships\tromans_julii,\t\t600\t\tslave, gauls\r\n"
        "faction_relationships\tgauls,\t\t600\t\tslave\r\n")
    return _write(root, strat, _regions(False), RTW_EDU)
