"""The two test mods of fixtures.py with the files twit check follows
references through: factions, cultures, buildings, unit names, and Rome's
model file."""
import codecs
from pathlib import Path

from . import fixtures

M2_FACTIONS = ("england", "france", "slave")
REX_FACTIONS = ("romans_julii", "gauls", "slave")


def _factions(names, m2: bool) -> bytes:
    out = []
    for i, n in enumerate(names):
        out.append(f"faction\t\t{n}{', spinning' if m2 else ''}\r\nculture\t\t{'northern' if i == 0 else 'barbarian'}\r\n"
                   f"symbol\t\tmodels_strat/symbol_{n}.CAS\r\n"
                   + ("" if m2 else f"rebel_symbol\tmodels_strat/symbol_slaves.CAS\r\n"
                                    f"loading_logo\tloading_screen/symbols/symbol128_{n}.tga\r\n")
                   + f"standard_index\t{i}\r\n\r\n")
    return "".join(out).encode("cp1252")


def _edb(m2: bool) -> bytes:
    recruit = 'recruit_pool "Peasants"  1   0.2   2  0  requires factions { england, france, }' if m2 else \
        'recruit "peasant"  0  requires factions { romans_julii, gauls, }'
    return ("hidden_resources sparta rome\r\n\r\nbuilding core_building\r\n{\r\n    levels wooden_pallisade wooden_wall\r\n"
            "    {\r\n        wooden_pallisade requires factions { northern, barbarian, }\r\n        {\r\n"
            "            capability\r\n            {\r\n                " + recruit + "\r\n            }\r\n"
            "        }\r\n    }\r\n}\r\n").encode("cp1252")


def _names(keys) -> bytes:
    text = "\u00ac Unit names\r\n" + "".join(f"{{{k}}}{k.replace('_', ' ')}\r\n{{{k}_descr}}x\r\n{{{k}_descr_short}}x\r\n"
                                              for k in keys)
    return codecs.BOM_UTF16_LE + text.encode("utf-16-le")


def _fill(root: Path, m2: bool) -> Path:
    data = root / "data"
    (data / "text").mkdir()
    (data / "descr_sm_factions.txt").write_bytes(_factions(M2_FACTIONS if m2 else REX_FACTIONS, m2))
    (data / "descr_cultures.txt").write_bytes(b"culture northern\r\n{\r\n}\r\nculture barbarian\r\n{\r\n}\r\n")
    (data / "export_descr_buildings.txt").write_bytes(_edb(m2))
    keys = ("Peasants", "Feudal_Knights", "Sergeant_Spearmen", "Cog") if m2 else \
        ("roman_hastati", "warband_swordsmen", "peasant")
    (data / "text" / "export_units.txt").write_bytes(_names(keys))
    if not m2:
        (data / "descr_model_battle.txt").write_bytes(
            b"type\t\troman_hastati\r\nskeleton\tfs_spearman\r\n\r\ntype\t\twarband_sword\r\n\r\ntype\t\tpeasant\r\n")
    return root


def make_m2ex_mod(root: Path) -> Path:
    return _fill(fixtures.make_m2ex_mod(root), True)


def make_rex_mod(root: Path) -> Path:
    return _fill(fixtures.make_rex_mod(root), False)


def edit(path: Path, old: str, new: str, count: int = 1) -> None:
    """Replace text in a cp1252 file, failing if it isn't there."""
    data = path.read_bytes()
    assert old.encode("cp1252") in data, old
    path.write_bytes(data.replace(old.encode("cp1252"), new.encode("cp1252"), count))
