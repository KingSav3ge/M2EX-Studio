"""A small mod written on disk for tests: 32 x 24 tiles, two provinces side
by side (A on the left, B on the right), sea along the bottom third, A's
settlement at (3, 3), B's at (28, 3) and B's port on the coast at (28, 15)."""
from pathlib import Path

import numpy as np
from PIL import Image

A_RGB, B_RGB, SEA_RGB = (90, 40, 30), (30, 100, 50), (0, 90, 200)


def make_mod(root: Path, width: int = 32, height: int = 24) -> Path:
    base = root / "data/world/maps/base"
    base.mkdir(parents=True)
    (base / "descr_terrain.txt").write_bytes(
        (f"dimensions\r\n{{\r\n\twidth  {width}\r\n\theight  {height}\r\n}}\r\n"
         "heights\r\n{\r\n\tmin_sea_height  -100.000\r\n\tmax_land_height  1000.000\r\n}\r\n"
         "roughness\r\n{\r\n\tmin  50.000\r\n\tmax  200.000\r\n}\r\n"
         "fractal\r\n{\r\n\tmultiplier  0.500\r\n}\r\n"
         "lattitude\r\n{\r\n\tmin  22.000\r\n\tmax  56.000\r\n}\r\n").encode())
    recs = []
    for name, rgb in (("A", A_RGB), ("B", B_RGB)):
        recs.append(f"{name}_Province\r\n\t{name}town\r\n\tslave\r\n\tslave\r\n"
                    f"\t{rgb[0]} {rgb[1]} {rgb[2]}\r\n\tgold\r\n\t5\r\n\t4\r\n"
                    "\treligions { catholic 100 orthodox 0 }\r\n")
    (base / "descr_regions.txt").write_bytes("".join(recs).encode())
    sea_row = height * 2 // 3
    reg = np.empty((height, width, 3), np.uint8)
    reg[:] = A_RGB
    reg[:, width // 2:] = B_RGB
    reg[sea_row:] = SEA_RGB
    reg[3, 3] = (0, 0, 0)
    reg[3, width - 4] = (0, 0, 0)
    reg[sea_row - 1, width - 4] = (255, 255, 255)
    Image.fromarray(reg).save(base / "map_regions.tga", compression="tga_rle")
    for code, land, sea, rule in (
        ("heights", (70, 70, 70), (0, 0, 200), "centre"),
        ("ground_types", (96, 160, 64), (128, 0, 0), "centre"),
        ("climates", (200, 100, 50), (200, 100, 50), "centre"),
        ("features", (0, 0, 0), (0, 0, 0), "tile"),
        ("trade_routes", (0, 0, 0), (0, 0, 0), "tile"),
        ("roughness", (0, 0, 0), (0, 0, 0), "double"),
        ("fog", (255, 255, 255), (255, 255, 255), "centre"),
    ):
        sw, sh = ((width, height) if rule == "tile" else (2 * width, 2 * height)
                  if rule == "double" else (2 * width + 1, 2 * height + 1))
        img = np.empty((sh, sw, 3), np.uint8)
        img[:] = land
        if sea != land:
            img[sea_row * 2 + 1:] = sea
        Image.fromarray(img).save(base / f"map_{code}.tga", compression="tga_rle")
    (base / "map.rwm").write_bytes(b"compiled map cache")
    camp = root / "data/world/maps/campaign/imperial_campaign"
    camp.mkdir(parents=True)
    (camp / "descr_strat.txt").write_bytes((
        "campaign imperial_campaign\r\nplayable\r\n\tslave\r\nend\r\n"
        "start_date 1180 summer\r\nend_date 1200 winter\r\ntimescale 2.00\r\n\r\n"
        "resource gold, 5, 20\r\n\r\n"
        "faction slave, balanced smith\r\ndenari 10000\r\n\r\n"
        + "".join(f"settlement\r\n{{\r\n\tlevel village\r\n\tregion {n}_Province\r\n\r\n"
                  "\tyear_founded 0\r\n\tpopulation 500\r\n\tplan_set default_set\r\n"
                  "\tfaction_creator slave\r\n}\r\n\r\n" for n in ("A", "B"))
        + "character\tBob, general, male, age 30, x 4, y 20\r\narmy\r\nunit\t\tPeasants\t\texp 0 armour 0 weapon_lvl 0\r\n"
    ).encode())
    (camp / "descr_regions_and_settlement_name_lookup.txt").write_bytes(
        b"A_Province\r\nAtown\r\nB_Province\r\nBtown\r\n")
    text = root / "data/text/imperial_campaign_regions_and_settlement_names.txt"
    text.parent.mkdir(parents=True)
    text.write_bytes("﻿¬ test names\r\n{A_Province}Aland\r\n{Atown}Atown\r\n"
                     "{B_Province}Bland\r\n{Btown}Btown\r\n".encode("utf-16-le"))
    return root


MOD_DATA = {
    "descr_sm_factions.txt": "faction slave\r\nculture southern_european\r\nreligion catholic\r\n\r\n"
                             "faction england\r\nculture northern_european\r\nreligion catholic\r\n",
    "descr_cultures.txt": "culture northern_european\r\n{\r\n}\r\nculture southern_european\r\n{\r\n}\r\n",
    "descr_religions.txt": "religions\r\n{\r\n\tcatholic\r\n\torthodox\r\n}\r\n",
    "descr_names.txt": "faction: slave\r\n\tcharacters\r\n\t\tBob\r\n\r\nfaction: england\r\n\tcharacters\r\n\t\tAlfred\r\n",
    "descr_sounds_accents.txt": "accent English\r\n\tfactions england, slave\r\n",
    "descr_skeleton.txt": "type fs_swordsman\r\n\tanim x\r\n",
    "descr_model_battle.txt": "type peasant\r\nskeleton fs_swordsman\r\ntexture england, unit_models/x.tga\r\n\r\n"
                              "type knight\r\nskeleton fs_swordsman\r\ntexture merc, unit_models/y.tga\r\n",
    "export_descr_unit.txt": "type             Peasants\r\ndictionary       Peasants\r\ncategory         infantry\r\n"
                             "soldier          peasant, 60, 0, 1\r\naccent           English\r\n"
                             "ownership        slave, england\r\nera 0            slave\r\nrecruit_priority_offset 0\r\n\r\n"
                             "type             Knights\r\ndictionary       Knights\r\ncategory         cavalry\r\n"
                             "soldier          knight, 40, 0, 1\r\nownership        england\r\nrecruit_priority_offset 0\r\n",
    "export_descr_character_traits.txt": "Trait GoodCommander\r\n    Characters family\r\n",
    "export_descr_ancillaries.txt": "Ancillary drillmaster\r\n    Type Military\r\n",
    "unit_models/x.tga": "",
    "unit_models/y.tga": "",
}
UNIT_TEXT = ("¬ units\r\n{Peasants}Peasants\r\n{Peasants_descr}Farmers.\r\n{Peasants_descr_short}Farmers.\r\n"
             "{Knights}Knights\r\n{Knights_descr}Riders.\r\n{Knights_descr_short}Riders.\r\n")


def add_mod_data(root: Path) -> Path:
    """The global data files of a tiny but consistent mod: two factions, two
    units with models, names, sounds, a trait and an ancillary."""
    data = root / "data"
    for name, text in MOD_DATA.items():
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_bytes(text.encode("latin-1"))
    (data / "text" / "export_units.txt").write_bytes(b"\xff\xfe" + UNIT_TEXT.encode("utf-16-le"))
    strat = data / "world/maps/campaign/imperial_campaign/descr_strat.txt"
    strat.write_bytes(strat.read_bytes() + b"traits GoodCommander 1\r\nancillaries drillmaster\r\n")
    return root
