"""Checks of the words and numbers in unit and building lines, duplicates of
mounts, engines, traits and ancillaries, and models and mounts nothing uses."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from test_dataedit import Base  # noqa: E402
from twex.studio.check.rules import rule_info  # noqa: E402
from twex.studio.edit.dataschema import unit_value_problems  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc  # noqa: E402


def found(doc, code):
    return list(rule_info(code).fn(doc) or [])


class Values(Base):
    def test_clean(self):
        self.assertEqual(found(self.doc, "mod.unit_values"), [])
        self.assertEqual(found(self.doc, "mod.building_values"), [])
        self.assertEqual(found(self.doc, "mod.duplicate"), [])

    def test_planted(self):
        p = self.root / "data/export_descr_unit.txt"
        t = p.read_bytes().decode("latin-1")
        t = t.replace("melee, melee_simple, piercing, spear, 25, 1", "melee, melee_simple, stabby, spear, 25, 1")
        t = t.replace("spear, light_spear", "spear, light_spaer").replace("4, normal, untrained", "4, calm, untrained")
        t = t.replace("peasant, 60, 0, 1\r\nattributes       sea", "peasant, 2, 0, 1\r\nattributes       sea")
        t = t.replace("2.4, 4, square\r\n", "2.4, 4, blob\r\n").replace("2, 4, 3, leather", "2, 4, 3, cloth")
        p.write_bytes(t.encode("latin-1"))
        e = self.root / "data/export_descr_buildings.txt"
        e.write_bytes(e.read_bytes().replace(b"material wooden", b"material plastic", 1))
        doc = MapDoc(self.root)
        got = {f.message for f in found(doc, "mod.unit_values")}
        joined = "\n".join(got)
        for bit in ("damage type 'stabby'", "ability 'light_spaer'", "discipline 'calm'", "2 men",
                    "formation 'blob'", "sound 'cloth'"):
            self.assertIn(bit, joined)
        lines = {f.line for f in found(doc, "mod.unit_values")}
        self.assertTrue(all(ln and ln > 1 for ln in lines))
        b = found(doc, "mod.building_values")
        self.assertEqual(len(b), 1)
        self.assertIn("material plastic", b[0].message)
        # the data editor shows them too
        self.assertIn("discipline 'calm'", "\n".join(self.session("units").problems("Spear Militia")))

    def test_counts(self):
        vals = {"soldier": ["peasant, 120, 0, 1"], "category": ["infantry"]}
        self.assertEqual(len(unit_value_problems(lambda k: vals.get(k, []), "infantry")), 1)
        self.assertEqual(unit_value_problems(lambda k: vals.get(k, []), "non_combatant"), [])
        vals = {"soldier": ["dog, 4, 16, 1"]}
        self.assertIn("at most 3 each", unit_value_problems(lambda k: vals.get(k, []), "handler")[0][1])

    def test_duplicates_and_unused(self):
        m = self.root / "data/descr_mount.txt"
        m.write_bytes(b"type horse\r\nclass horse\r\n\r\ntype horse\r\nclass horse\r\n\r\ntype camel\r\nclass camel\r\n")
        t = self.root / "data/export_descr_unit.txt"
        t.write_bytes(t.read_bytes().replace(b"stat_health      1, 0\r\n", b"mount horse\r\nstat_health      1, 0\r\n", 1))
        doc = MapDoc(self.root)
        dup = [f.message for f in found(doc, "mod.duplicate")]
        self.assertTrue(any("mount horse is defined twice" in d for d in dup))
        unused = "\n".join(f.message for f in found(doc, "mod.unused"))
        self.assertIn("camel", unused)


if __name__ == "__main__":
    unittest.main()


class MoreChecks(Base):
    def test_faction_names_in_sounds_and_script(self):
        (self.root / "data/export_descr_sounds_prebattle.txt").write_bytes(
            b"accent English\r\n    relationship Hates england\r\n    relationship Hates milan\r\n")
        camp = self.root / "data/world/maps/campaign/imperial_campaign"
        (camp / "campaign_script.txt").write_bytes(
            b"script\r\nmonitor_event FactionTurnStart FactionType hre\r\nend_monitor\r\n"
            b"; a comment naming turks\r\nend_script\r\n")
        (self.root / "data/descr_sounds_db.xml").write_bytes(
            b"<SoundDB>\r\n<Faction>england</Faction>\r\n<Faction>atlantis</Faction>\r\n</SoundDB>\r\n")
        doc = MapDoc(self.root)
        got = {(f.file.rsplit("/", 1)[-1], f.message.split(" names ")[1].split(",")[0]): f
               for f in found(doc, "mod.faction_names")}
        self.assertIn(("export_descr_sounds_prebattle.txt", "milan"), got)
        self.assertEqual(got[("export_descr_sounds_prebattle.txt", "milan")].severity, "fatal")
        self.assertEqual(got[("export_descr_sounds_prebattle.txt", "milan")].line, 3)
        self.assertIn(("campaign_script.txt", "hre"), got)
        self.assertIn(("descr_sounds_db.xml", "atlantis"), got)
        self.assertNotIn(("campaign_script.txt", "turks"), got)          # comments don't count
        self.assertFalse(any(k[1] == "england" for k in got))

    def test_projectiles_and_characters(self):
        (self.root / "data/descr_projectile.txt").write_bytes(b"projectile arrow\r\neffect x\r\n")
        p = self.root / "data/export_descr_unit.txt"
        p.write_bytes(p.read_bytes().replace(b"4, 2, no, 0, 0, melee", b"4, 2, bolt, 0, 0, melee", 1))
        (self.root / "data/descr_character.txt").write_bytes(b"type spy\r\nx 1\r\n\r\ntype spy\r\nx 2\r\n")
        doc = MapDoc(self.root)
        pr = found(doc, "mod.projectiles")
        self.assertEqual(len(pr), 1)
        self.assertIn("bolt", pr[0].message)
        self.assertTrue(any("character type spy" in f.message for f in found(doc, "mod.duplicate")))
