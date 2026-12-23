"""Whole-mod checks, and importing units and factions from another mod."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twit.studio.check import rules  # noqa: E402
from twit.studio.edit import modimport, save  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twit.studio.game.moddata import ModData, read_strings  # noqa: E402


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and ".twex" not in p.parts}


def make_source(root: Path) -> Path:
    """Another mod: a Welsh faction and Longbowmen with their model, text and card."""
    data = root / "data"
    data.mkdir(parents=True)
    (data / "descr_sm_factions.txt").write_bytes(
        b"faction wales\r\nculture northern_european\r\nreligion catholic\r\n"
        b"symbol models_strat/symbol_wales.cas\r\n\r\nfaction england\r\nculture northern_european\r\n")
    (data / "descr_names.txt").write_bytes(b"faction: wales\r\n\tcharacters\r\n\t\tLlywelyn\r\n")
    (data / "descr_sounds_accents.txt").write_bytes(b"accent English\r\n\tfactions england, wales\r\n")
    (data / "descr_model_battle.txt").write_bytes(
        b"type archer\r\nskeleton fs_swordsman\r\nmodel_flexi unit_models/archer.mesh, max\r\n"
        b"texture wales, unit_models/textures/archer.texture\r\n")
    (data / "export_descr_unit.txt").write_bytes(
        b"type             Longbowmen\r\ndictionary       Longbowmen\r\ncategory         infantry\r\n"
        b"soldier          archer, 60, 0, 1\r\nownership        wales, england\r\nera 0            wales\r\n"
        b"recruit_priority_offset 0\r\n")
    t = data / "text"
    t.mkdir()
    (t / "export_units.txt").write_bytes(b"\xff\xfe" + ("¬\r\n{Longbowmen}Longbowmen\r\n"
                                         "{Longbowmen_descr}Archers\r\nfrom Wales.\r\n"
                                         "{Longbowmen_descr_short}Archers.\r\n").encode("utf-16-le"))
    (t / "expanded.txt").write_bytes(b"\xff\xfe" + "¬\r\n{WALES}Wales\r\n{WALES_DESCR}The Welsh.\r\n"
                                     .encode("utf-16-le"))
    for rel in ("unit_models/archer.mesh", "unit_models/textures/archer.texture",
                "models_strat/symbol_wales.cas", "ui/units/wales/#longbowmen.tga",
                "ui/unit_info/wales/longbowmen_info.tga"):
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(b"art:" + rel.encode())
    return root


class ModChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = add_mod_data(make_mod(Path(self.tmp.name) / "mod"))
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, name, old, new):
        p = self.root / "data" / name
        p.write_bytes(p.read_bytes().replace(old, new))

    def codes(self):
        return {f.rule for f in rules.run(self.doc).findings}

    def test_consistent_mod_is_clean(self):
        rep = rules.run(self.doc)
        self.assertEqual(rep.failed, {})
        # (the fixture keeps its models in a text descr_model_battle.txt, which gets its own note)
        self.assertEqual([f.message for f in rep.findings if f.rule.startswith("mod.") and f.rule != "mod.dmb"], [])

    def test_each_broken_reference_is_found(self):
        self.edit("export_descr_unit.txt", b"knight, 40", b"ghost, 40")
        self.edit("export_descr_unit.txt", b"ownership        england", b"ownership        france")
        self.edit("descr_model_battle.txt", b"type knight\r\nskeleton fs_swordsman", b"type knight\r\nskeleton fs_ghost")
        self.edit("descr_sm_factions.txt", b"religion catholic\r\n\r\n", b"religion pagan\r\n\r\n")
        self.edit("descr_names.txt", b"faction: england", b"faction: englnd")
        self.edit("descr_sounds_accents.txt", b"england, slave", b"slave")
        (self.root / "data/descr_ex.txt").write_bytes(b"max_factions 1\r\n")
        msgs = [f.message for f in rules.run(self.doc).findings if f.rule.startswith("mod.")]
        joined = "\n".join(msgs)
        for want in ("battle model ghost", "owned by france", "skeleton fs_ghost", "religion pagan",
                     "england has no block in descr_names", "englnd", "england has no sound accent",
                     "allows 1 factions"):
            self.assertIn(want, joined)

    def test_unit_field_order(self):
        self.edit("export_descr_unit.txt", b"ownership        slave, england\r\nera 0            slave\r\nrecruit_priority_offset 0",
                  b"recruit_priority_offset 0\r\nownership        slave, england")
        self.assertTrue(any("after recruit_priority_offset" in f.message for f in rules.run(self.doc).findings))

    def test_strat_references(self):
        p = self.root / "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
        p.write_bytes(p.read_bytes().replace(b"Peasants", b"Peasantz").replace(b"GoodCommander", b"GoodComander"))
        doc = MapDoc(self.root)
        msgs = "\n".join(f.message for f in rules.run(doc).findings if f.rule == "mod.strat_refs")
        self.assertIn("Peasantz", msgs)
        self.assertIn("GoodComander", msgs)


class Import(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = add_mod_data(make_mod(Path(self.tmp.name) / "mod"))
        self.src = make_source(Path(self.tmp.name) / "other")
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_units(self):
        self.assertEqual([u[0] for u in modimport.source_units(self.src)], ["Longbowmen"])
        before = snapshot(self.root)
        ip = modimport.plan_units(self.doc, self.src, ["Longbowmen"])
        self.assertTrue(any("wales" in w for w in ip.warnings))          # owner unknown here, dropped
        e = save.apply(ip.plan)
        md = ModData(self.root / "data")
        u = md.unit("Longbowmen")
        self.assertEqual(u.value("ownership"), "england")
        self.assertIsNotNone(md.file("models").get("archer"))
        s = md.unit_strings()
        self.assertEqual(s["Longbowmen_descr"], "Archers\nfrom Wales.")
        for rel in ("unit_models/archer.mesh", "unit_models/textures/archer.texture",
                    "ui/units/wales/#longbowmen.tga"):
            self.assertTrue((self.root / "data" / rel).is_file(), rel)
        self.assertEqual([f.message for f in rules.run(MapDoc(self.root)).findings
                          if f.rule.startswith("mod.") and f.severity == "fatal"], [])
        again = modimport.plan_units(MapDoc(self.root), self.src, ["Longbowmen"])
        self.assertTrue(again.plan.empty())                                 # nothing overwritten
        save.undo_save(self.root, e["id"])
        self.assertEqual(snapshot(self.root), before)

    def test_units_with_new_owners_and_rename(self):
        ip = modimport.plan_units(self.doc, self.src, ["Longbowmen"], rename={"wales": "slave"})
        save.apply(ip.plan)
        self.assertEqual(ModData(self.root / "data").unit("Longbowmen").value("ownership"), "slave, england")
        self.assertTrue((self.root / "data/ui/units/slave/#longbowmen.tga").is_file())

    def test_faction(self):
        self.assertEqual(modimport.source_factions(self.src), ["wales", "england"])
        with self.assertRaises(StudioError):
            modimport.plan_faction(self.doc, self.src, "england")             # already here
        (self.root / "data/descr_ex.txt").write_bytes(b"max_factions 2\r\n")
        ip = modimport.plan_faction(self.doc, self.src, "wales", "gwynedd")
        save.apply(ip.plan)
        md = ModData(self.root / "data")
        self.assertIn("gwynedd", md.names_of("factions"))
        self.assertIn("gwynedd", md.names_of("names"))
        self.assertIn("gwynedd", md.file("accents").get("English").value("factions"))
        self.assertEqual(md.max_factions(), 3)
        exp = read_strings(md.text_dir() / "expanded.txt")
        self.assertEqual(exp["GWYNEDD"], "Wales")
        self.assertTrue((self.root / "data/models_strat/symbol_wales.cas").is_file())


if __name__ == "__main__":
    unittest.main()


class CampaignFileChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = add_mod_data(make_mod(Path(self.tmp.name) / "mod"))
        self.camp = self.root / "data/world/maps/campaign/imperial_campaign"

    def tearDown(self):
        self.tmp.cleanup()

    def found(self):
        return [(f.rule, f.message) for f in rules.run(MapDoc(self.root)).findings]

    def test_mercenaries(self):
        (self.camp / "descr_mercenaries.txt").write_bytes(
            b"pool West\r\n\tregions A_Province Nowhere_Province\r\n"
            b"\tunit Peasants, exp 0 cost 100 replenish 0.1 - 0.2 max 2 initial 1 religions { catholic pagan }\r\n"
            b"\tunit Ghosts, exp 0 cost 100 replenish 0.1 - 0.2 max 2 initial 1 end_year 900\r\n"
            b"\tunit Knights, exp 0 cost 100 replenish 0.1 - 0.2 max 2 initial 1 events { gunpowder }\r\n"
            b"pool East\r\n\tregions A_Province\r\n")
        got = "\n".join(m for r, m in self.found() if r.startswith("merc."))
        for want in ("Nowhere_Province", "'Ghosts'", "religion pagan", "A_Province is in pool West and pool East",
                     "Bland (B_Province) is in no mercenary pool", "until 900", "event gunpowder"):
            self.assertIn(want, got)

    def test_events(self):
        (self.camp / "descr_events.txt").write_bytes(
            b"event\thistoric\tplague\r\ndate 10 20\r\nposition 5, 20\r\nposition 5, 2\r\nposition 500, 2\r\n")
        got = [(r, m) for r, m in self.found() if r == "event.position"]
        self.assertEqual(len(got), 2)                 # one at sea, one off the map

    def test_textures(self):
        data = self.root / "data"
        (data / "descr_climates.txt").write_bytes(b"climates\r\n{\r\n\tsteppe\r\n}\r\nclimate steppe\r\n{\r\n"
                                                  b"\tcolour 200 100 50\r\n\twinter\r\n}\r\n")
        (data / "descr_aerial_map_ground_types.txt").write_bytes(
            b"climate default\r\n{\r\n\tfertility_medium\tgrass.tga\tgrass_snow.tga\r\n}\r\n")
        folder = data / "terrain/aerial_map/ground_types"
        folder.mkdir(parents=True)
        (folder / "grass.tga").write_bytes(b"x")
        got = [m for r, m in self.found() if r == "terrain.texture"]
        self.assertEqual(len(got), 1)
        self.assertIn("grass_snow.tga", got[0])
        (folder / "grass_snow.tga").write_bytes(b"x")
        self.assertEqual([m for r, m in self.found() if r == "terrain.texture"], [])


class LessonsFromDLVA(unittest.TestCase):
    """Faults and false alarms found by running Check map on a real mod."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # shaped like a game install, so the game's data folder is found
        self.game = Path(self.tmp.name) / "game"
        (self.game / "data").mkdir(parents=True)
        self.root = add_mod_data(make_mod(self.game / "mods" / "mymod"))
        self.data = self.root / "data"

    def tearDown(self):
        self.tmp.cleanup()

    def run_rules(self, *codes):
        return rules.run(MapDoc(self.root), only=codes)

    def test_wasteland_record_is_m2ex_not_truncated(self):
        # DLVA's last record is M2EX's short wasteland form (name, wasteland, colour), which the Studio
        # used to call incomplete
        p = self.data / "world/maps/base/descr_regions.txt"
        p.write_bytes(p.read_bytes() + b"Wasteland\r\n\twasteland\r\n\t122 201 141\r\n")
        d = MapDoc(self.root)
        self.assertEqual(sorted(r.name for r in d.regions_file.regions), ["A_Province", "B_Province", "Wasteland"])
        self.assertTrue(d.regions_file.get("Wasteland").wasteland)
        rep = rules.run(d, only=["region.record", "marker.no_settlement", "region.settlement_twice"])
        self.assertEqual([f.message for f in rep.findings if "Wasteland" in f.message], [])

    def test_truncated_region_record(self):
        p = self.data / "world/maps/base/descr_regions.txt"
        p.write_bytes(p.read_bytes() + b"Broken\r\n\t122 201 141\r\n")
        d = MapDoc(self.root)
        self.assertEqual(sorted(r.name for r in d.regions_file.regions), ["A_Province", "B_Province"])
        rep = rules.run(d, only=["region.record"])
        bad = [f for f in rep.findings if "incomplete" in f.message or "no record around it" in f.message]
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0].severity, "fatal")

    def test_unusual_values_come_as_one_finding(self):
        p = self.data / "world/maps/base/descr_regions.txt"
        lines = p.read_bytes().decode("latin-1").split("\r\n")
        lines = ["\t0" if l.strip() == "5" else l for l in lines]          # every triumph value 0
        p.write_bytes("\r\n".join(lines).encode("latin-1"))
        rep = self.run_rules("region.record")
        tri = [f for f in rep.findings if "triumph" in f.message]
        self.assertEqual(len(tri), 1)
        self.assertIn("2 province(s) have triumph value 0", tri[0].message)

    def test_shared_settlement_name(self):
        p = self.data / "world/maps/base/descr_regions.txt"
        p.write_bytes(p.read_bytes().replace(b"\tBtown", b"\tAtown"))
        rep = self.run_rules("region.settlement_twice")
        self.assertEqual(len(rep.findings), 1)
        self.assertIn("Atown is used by 2 provinces", rep.findings[0].message)

    def test_trigger_factions(self):
        (self.data / "export_descr_ancillaries.txt").write_bytes(
            b"Ancillary drillmaster\r\n    Type Military\r\n\r\nTrigger t1\r\n    WhenToTest CharacterTurnEnd\r\n"
            b"    Condition IsGeneral\r\n          and CharFactionType hre\r\n          and not FactionType england\r\n")
        rep = self.run_rules("mod.trigger_factions")
        self.assertEqual([f.message.split(" tests for the faction ")[1].split()[0] for f in rep.findings], ["hre"])

    def test_modeldb_names_with_apostrophes(self):
        from twit.studio.game.moddata import modeldb_names
        db = self.data / "unit_models" / "battle_models.modeldb"
        db.parent.mkdir(parents=True, exist_ok=True)
        db.write_bytes(b"22 serialization::archive 3 0 0 0 0 1203 0 0 \n12 khan's_guard 1 4 None 5 mongols 30 "
                       b"unit_models/x/khan_guard.texture \n")
        self.assertIn("khan's_guard", modeldb_names(db))

    def test_game_data_fallback(self):
        (self.game / "data" / "descr_aerial_map_ground_types.txt").write_bytes(b"climate default\r\n{\r\n}\r\n")
        md = ModData(self.data)
        self.assertEqual(md.game_data, self.game / "data")
        self.assertEqual(md.find("descr_aerial_map_ground_types.txt"),
                         self.game / "data" / "descr_aerial_map_ground_types.txt")
        self.assertEqual(md.find("descr_sm_factions.txt"), self.data / "descr_sm_factions.txt")

    def test_english_twin_kept_in_step(self):
        text = self.data / "text"
        (text / "english").mkdir(exist_ok=True)
        twin = text / "english" / "imperial_campaign_regions_and_settlement_names.txt"
        twin.write_bytes((text / "imperial_campaign_regions_and_settlement_names.txt").read_bytes()
                         .replace("{Btown}Btown".encode("utf-16-le"), "{Btown}Bburg".encode("utf-16-le")))
        d = MapDoc(self.root)
        with d.edit_text("names"):
            d.names.set("A_Province", "Arland")
        p = save.plan(d)
        rels = {c.rel: c for c in p.changes}
        twin_rel = "data/text/english/imperial_campaign_regions_and_settlement_names.txt"
        self.assertIn(twin_rel, rels)
        save.apply(p)
        from twit.studio.game.names import NamesFile
        t = NamesFile.read(twin)
        self.assertEqual(t.get("A_Province"), "Arland")
        self.assertEqual(t.get("Btown"), "Bburg")                  # its own differences kept

    def test_names_cache_follows_edits(self):
        d = MapDoc(self.root)
        self.assertEqual(d.names.get("A_Province"), "Aland")
        with d.edit_text("names"):
            d.names.set("A_Province", "Arland")
        self.assertEqual(d.names.get("A_Province"), "Arland")
        d.undo()
        self.assertEqual(d.names.get("A_Province"), "Aland")
