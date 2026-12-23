"""twit check and twit fix on the two test mods, whole and then broken one way at a time."""
import codecs
from pathlib import Path
import tempfile
import unittest

from twit import actions, save

from . import fixtures_full as ff

M2_STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")
        self.rex = ff.make_rex_mod(self.tmp / "rex")

    def codes(self, mod, **kw):
        return {f["code"]: f for f in actions.check(mod, **kw)["findings"]}


class WholeMods(Base):
    def test_whole_mods_have_nothing_serious(self):
        for mod, game in ((self.m2, "m2ex"), (self.rex, "rex")):
            rep = actions.check(mod)
            self.assertEqual(rep["game"], game)
            self.assertEqual((rep["counts"]["fatal"], rep["counts"]["error"]), (0, 0), rep["findings"])
            self.assertEqual(rep["fixes"], {})

    def test_only_and_limit(self):
        ff.edit(self.m2 / M2_STRAT, "unit\t\tCog", "unit\t\tGalleon")
        self.assertNotIn("strat.unit_unknown", self.codes(self.m2, only=["factions", "units"]))
        self.assertIn("strat.unit_unknown", self.codes(self.m2, only=["strat"]))
        rep = actions.check(self.m2, limit=0)
        self.assertEqual(rep["shown"], len(rep["findings"]))
        with self.assertRaises(ValueError):
            actions.check(self.m2, only=["nonsense"])


class BrokenMods(Base):
    def test_unknown_unit_in_an_army(self):
        ff.edit(self.m2 / M2_STRAT, "unit\t\tCog", "unit\t\tGalleon")
        f = self.codes(self.m2)["strat.unit_unknown"]
        self.assertEqual((f["severity"], f["file"]), ("fatal", M2_STRAT))
        self.assertIn("Galleon", f["message"])
        self.assertGreater(f["line"], 1)

    def test_unknown_region_and_double_settlement(self):
        ff.edit(self.rex / M2_STRAT, "region Gamma_Province", "region Omega_Province")
        self.assertIn("strat.region_unknown", self.codes(self.rex))
        ff.edit(self.m2 / M2_STRAT, "region Gamma_Province", "region Delta_Province")
        got = self.codes(self.m2)
        self.assertIn("strat.region_twice", got)
        self.assertIn("strat.region_no_settlement", got)

    def test_faction_problems(self):
        ff.edit(self.m2 / M2_STRAT, "faction\tfrance,", "faction\tmilan,")
        got = self.codes(self.m2)
        self.assertEqual(got["strat.faction_unknown"]["severity"], "fatal")
        self.assertIn("strat.roster_no_section", got)
        ff.edit(self.rex / "data/descr_sm_factions.txt", "culture\t\tnorthern", "culture\t\tmartian")
        self.assertIn("factions.culture_unknown", self.codes(self.rex))

    def test_no_rebels_and_twice(self):
        ff.edit(self.rex / "data/descr_sm_factions.txt", "faction\t\tslave", "faction\t\tgauls")
        got = self.codes(self.rex)
        self.assertIn("factions.twice", got)
        self.assertIn("factions.no_rebels", got)

    def test_unit_file_problems(self):
        edu = self.m2 / "data/export_descr_unit.txt"
        ff.edit(edu, "type             Cog", "type             Peasants")
        self.assertEqual(self.codes(self.m2)["units.type_twice"]["severity"], "fatal")
        ff.edit(self.rex / "data/export_descr_unit.txt", "ownership        romans_julii\r\n", "ownership        carthage\r\n")
        self.assertIn("units.owner_unknown", self.codes(self.rex))

    def test_rex_model_and_recruit(self):
        ff.edit(self.rex / "data/export_descr_unit.txt", "soldier          peasant,", "soldier          no_such_model,")
        self.assertEqual(self.codes(self.rex)["units.model_unknown"]["severity"], "fatal")
        ff.edit(self.rex / "data/export_descr_buildings.txt", 'recruit "peasant"', 'recruit "pikeman"')
        self.assertIn("buildings.unit_unknown", self.codes(self.rex))
        ff.edit(self.m2 / "data/export_descr_buildings.txt", 'recruit_pool "Peasants"', 'recruit_pool "Pikemen"')
        self.assertIn("buildings.unit_unknown", self.codes(self.m2))

    def test_unknown_building_in_a_settlement(self):
        ff.edit(self.m2 / M2_STRAT, "type core_building wooden_pallisade", "type core_building stone_keep")
        self.assertIn("strat.building_level_unknown", self.codes(self.m2))
        ff.edit(self.m2 / M2_STRAT, "type core_building wooden_pallisade", "type smithy wooden_pallisade")
        self.assertIn("strat.building_unknown", self.codes(self.m2))

    def test_script_rules(self):
        s = self.m2 / "script"
        s.mkdir()
        (s / "manifest.nut").write_text('return {\n    name = "x"\n    entry = "x_main"\n}\n')
        got = self.codes(self.m2)
        self.assertIn("script.manifest_field", got)
        self.assertEqual(got["script.entry_missing"]["severity"], "fatal")

    def test_campaign_script_names(self):
        camp = self.m2 / "data/world/maps/campaign/imperial_campaign"
        (camp / "campaign_script.txt").write_text(
            "script\nmonitor_event FactionTurnStart FactionIsLocal\n    and I_TurnNumber > 2\n"
            "    and not I_MadeUpCondition 3\nend_monitor\nmonitor_event NoSuchEvent TrueCondition\nend_monitor\n"
            "if i_turnnumber = 4\nend_if\nend_script\n")
        got = self.codes(self.m2, only=["script"])
        self.assertIn("NoSuchEvent", got["script.event_unknown"]["message"])
        msgs = [f["message"] for f in actions.check(self.m2, only=["script"])["findings"]
                if f["code"] == "script.condition_unknown"]
        self.assertTrue(any(m.startswith("I_MadeUpCondition") for m in msgs), msgs)
        self.assertTrue(any("the engine writes it I_TurnNumber" in m for m in msgs), msgs)
        self.assertFalse(any(m.startswith(("I_TurnNumber", "FactionIsLocal")) for m in msgs), msgs)

    def test_case_clash(self):
        data = self.m2 / "data"
        if (data / "Export_Descr_Unit.txt").exists():
            self.skipTest("this disk ignores case in file names (Windows, macOS), so two can't clash")
        (data / "Export_Descr_Unit.txt").write_bytes(b"")
        f = self.codes(self.m2, only=["files"]).get("files.case_clash")
        self.assertIsNotNone(f)
        self.assertEqual(f["severity"], "warning")


class References(Base):
    def setUp(self):
        super().setUp()
        d = self.m2 / "data"
        camp = d / "world/maps/campaign/imperial_campaign"
        (d / "export_descr_character_traits.txt").write_bytes(b"Trait GoodCommander\r\n    Characters family\r\n")
        (d / "export_descr_ancillaries.txt").write_bytes(b"Ancillary crown\r\n    Type Item\r\n")
        (d / "descr_sm_resources.txt").write_bytes(b"type\t\tgold\r\ntrade_value\t10\r\n\r\ntype\t\twine\r\n")
        (d / "descr_rebel_factions.txt").write_bytes(
            b"".join(b"rebel_type\t%s_Rebels\r\nunit\t\tPeasants\r\n\r\n" % n for n in (b"Alpha", b"Beta", b"Gamma", b"Delta")))
        (d / "descr_religions.txt").write_bytes(b"religions\r\n{\r\n\tcatholic\r\n\torthodox\r\n}\r\n")
        (camp / "descr_mercenaries.txt").write_bytes(
            b"pool North\r\n\tregions Alpha_Province Beta_Province\r\n"
            b"\tunit Feudal Knights\t\texp 2 cost 100 replenish 0.1 - 0.2 max 1 initial 1\r\n")
        (camp / "descr_win_conditions.txt").write_bytes(
            b"england\r\nhold_regions Alpha_Province Beta_Province\r\ntake_regions 3\r\noutlive france\r\n"
            b"short_campaign hold_regions Alpha_Province\r\ntake_regions 2\r\n")
        ff.edit(self.m2 / M2_STRAT, "army\r\n", "ancillaries crown\r\narmy\r\n")
        self.camp = camp

    def test_whole_references_are_clean(self):
        self.assertEqual(actions.check(self.m2, only=["refs", "map"])["findings"], [])

    def test_broken_references(self):
        d = self.m2 / "data"
        ff.edit(self.m2 / M2_STRAT, "traits GoodCommander 1", "traits GoodCommander 1 , Drunkard 2")
        ff.edit(self.m2 / M2_STRAT, "ancillaries crown", "ancillaries crown, sceptre")
        ff.edit(self.m2 / M2_STRAT, "resource\tgold,", "resource\tamber,")
        ff.edit(self.camp / "descr_mercenaries.txt", "unit Feudal Knights", "unit Free Company")
        ff.edit(self.camp / "descr_mercenaries.txt", "Beta_Province", "Omega_Province")
        ff.edit(self.camp / "descr_win_conditions.txt", "outlive france", "outlive milan")
        ff.edit(self.camp / "descr_win_conditions.txt", "short_campaign hold_regions Alpha_Province", "short_campaign hold_regions Zeta_Province")
        ff.edit(d / "descr_rebel_factions.txt", "rebel_type\tGamma_Rebels\r\nunit\t\tPeasants", "rebel_type\tOther\r\nunit\t\tBandits")
        ff.edit(d / "descr_religions.txt", "\torthodox\r\n", "")
        ff.edit(d / "world/maps/base/descr_regions.txt", "Betatown\r\n\tslave", "Betatown\r\n\tmilan")
        got = self.codes(self.m2, only=["refs"])
        for code in ("strat.trait_unknown", "strat.ancillary_unknown", "strat.resource_unknown", "mercs.unit_unknown",
                     "mercs.region_unknown", "win.faction_unknown", "win.region_unknown", "regions.rebels_unknown",
                     "regions.religion_unknown", "regions.creator_unknown", "rebels.unit_unknown"):
            self.assertIn(code, got)
        self.assertIn("Drunkard", got["strat.trait_unknown"]["message"])
        self.assertIn("Free Company", got["mercs.unit_unknown"]["message"])


class RomeFiles(Base):
    """The rules for files only Rome has."""

    def test_faction_fields_and_entries(self):
        d = self.rex / "data"
        facs = d / "descr_sm_factions.txt"
        facs.write_bytes(facs.read_bytes().replace(b"standard_index\t1", b"standard_index\t0")
                         .replace(b"symbol\t\tmodels_strat/symbol_gauls.CAS\r\n", b""))
        (d / "descr_character.txt").write_bytes(b"type\tnamed character\r\nfaction\tromans_julii\r\nfaction\tslave\r\n")
        (d / "descr_names.txt").write_bytes(b"faction: romans_julii\r\n\tcharacters\r\n\t\tFlavius\r\n"
                                            b"faction: gauls\r\nfaction: slave\r\n")
        got = self.codes(self.rex, only=["factions"])
        self.assertIn("gauls has no symbol", got["factions.field_missing"]["message"])
        self.assertIn("standard_index 0", got["factions.standard_index_twice"]["message"])
        entries = [f["message"] for f in actions.check(self.rex, only=["factions"])["findings"] if f["code"] == "factions.no_entry"]
        self.assertEqual(len(entries), 1)
        self.assertIn("descr_character.txt", entries[0])
        self.assertIn("gauls", entries[0])
        self.assertNotIn("factions.asset_missing", got)                 # no art is there to compare with
        (d / "models_strat").mkdir()
        (d / "models_strat" / "symbol_romans_julii.CAS").write_bytes(b"x")
        self.assertIn("factions.asset_missing", self.codes(self.rex, only=["factions"]))
        self.assertNotIn("factions.field_missing", self.codes(self.m2, only=["factions"]))

    def test_senate_models_and_order_levels(self):
        d = self.rex / "data"
        (d / "descr_senate_ex.txt").write_bytes(b"senate league\r\n{\r\n    superfactions gauls, atlantis\r\n}\r\n")
        self.assertIn("atlantis", self.codes(self.rex, only=["factions"])["senate.superfaction_unknown"]["message"])
        with (d / "descr_model_battle.txt").open("ab") as f:
            f.write(b"\r\ntype\t\tpeasant\r\n")
        self.assertEqual(self.codes(self.rex, only=["units"])["units.model_twice"]["severity"], "fatal")
        with (d / "export_descr_buildings.txt").open("ab") as f:
            f.write(b"settlement_order_level law 2 10\r\nsettlement_order_level happiness 2 10\r\n")
        got = [f for f in actions.check(self.rex, only=["buildings"])["findings"] if f["code"] == "buildings.order_category_unknown"]
        self.assertEqual(len(got), 1)
        self.assertIn("happiness", got[0]["message"])

    def test_clone_factions(self):
        strat = self.rex / M2_STRAT
        ff.edit(strat, "faction\tgauls,", "faction\tgauls_clone,")
        ff.edit(strat, "\tgauls\r\nend", "\tgauls_clone\r\nend")
        ff.edit(self.rex / "data/descr_sm_factions.txt", "faction\t\tgauls", "faction\t\tgauls_clone")
        got = self.codes(self.rex, only=["strat"])
        self.assertIn("Brennus", got["strat.clone_no_family"]["message"])
        with strat.open("ab") as f:
            f.write(b"relative\tBrennus,\tBrigid,\tend\r\n")
        self.assertNotIn("strat.clone_no_family", self.codes(self.rex, only=["strat"]))


class MapRules(Base):
    def paint(self, mod, changes):
        from twit.formats.tga import Image, read_tga, write_tga
        p = mod / "data/world/maps/base/map_regions.tga"
        img = read_tga(p)
        rgb = bytearray(img.rgb)
        for (x, y), colour in changes.items():
            rgb[(y * img.width + x) * 3:(y * img.width + x) * 3 + 3] = bytes(colour)
        write_tga(p, Image(img.width, img.height, bytes(rgb)))

    def test_fixture_maps_are_clean(self):
        for mod in (self.m2, self.rex):
            rep = actions.check(mod, only=["map"])
            self.assertEqual(rep["findings"], [])
            self.assertIn("map_regions.tga", rep["files_read"])

    def test_settlement_and_port_tiles(self):
        self.paint(self.m2, {(1, 2): (90, 40, 30),                 # Alpha loses its settlement
                             (6, 3): (0, 0, 0),                    # Beta gets a second one
                             (9, 5): (255, 255, 255), (10, 5): (90, 40, 31),   # a port for Gamma; a stray colour
                             (14, 7): (0, 0, 0)})                  # a settlement in the sea
        got = self.codes(self.m2, only=["map"])
        self.assertIn("Alpha_Province", got["map.settlement_missing"]["message"])
        self.assertIn("Beta_Province has 2", got["map.settlement_twice"]["message"])
        self.assertIn("90 40 31", got["map.colour_unknown"]["message"])
        self.assertIn("x 10, y 5", got["map.colour_unknown"]["message"])
        self.assertIn("x 14, y 7", got["map.settlement_at_sea"]["message"])
        self.assertNotIn("map.port_twice", got)
        self.paint(self.m2, {(11, 5): (255, 255, 255)})
        self.assertIn("Gamma_Province has 2 port", self.codes(self.m2, only=["map"])["map.port_twice"]["message"])

    def test_region_colours(self):
        regions = self.rex / "data/world/maps/base/descr_regions.txt"
        ff.edit(regions, "120 20 160", "200 180 20")
        got = self.codes(self.rex, only=["map"])
        self.assertIn("map.colour_twice", got)
        self.assertIn("map.colour_unknown", got)
        ff.edit(regions, "200 180 20\r\n\tgold, wine\r\n\t5\r\n\t4\r\n" if False else "30 100 50", "31 100 50")
        self.assertIn("Beta_Province", self.codes(self.rex, only=["map"])["map.region_not_on_map"]["message"])

    def test_lfs_pointer_is_named_not_read(self):
        p = self.m2 / "data/world/maps/base/map_regions.tga"
        p.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:00\nsize 5\n")
        rep = actions.check(self.m2, only=["map"])
        self.assertEqual([f["code"] for f in rep["findings"]], ["map.not_fetched"])
        self.assertIn("map_regions.tga", rep["files_not_found"])
        p.write_bytes(b"not a tga at all, but long enough to have a header")
        self.assertEqual([f["code"] for f in actions.check(self.m2, only=["map"])["findings"]], ["map.unreadable"])


class Fixes(Base):
    def test_missing_unit_names_fixed_and_undone(self):
        names = self.m2 / "data/text/export_units.txt"
        text = names.read_bytes()[2:].decode("utf-16-le")
        cut = text.replace("{Cog}Cog\r\n", "")
        names.write_bytes(codecs.BOM_UTF16_LE + cut.encode("utf-16-le"))
        before = names.read_bytes()
        rep = actions.check(self.m2)
        self.assertEqual(rep["findings"][0]["fix"] if rep["findings"][0]["code"] == "units.name_missing" else
                         [f for f in rep["findings"] if f["code"] == "units.name_missing"][0]["fix"],
                         "units.add_missing_names")
        self.assertIn("units.add_missing_names", rep["fixes"])

        dry = actions.fix(self.m2, ["all"])
        self.assertFalse(dry["saved"])
        self.assertEqual(names.read_bytes(), before)
        self.assertEqual([c["file"] for c in dry["plan"]["changes"]], ["data/text/export_units.txt"])

        done = actions.fix(self.m2, ["units.add_missing_names"], do_save=True)
        self.assertTrue(done["saved"])
        after = names.read_bytes()
        self.assertEqual(after[:2], codecs.BOM_UTF16_LE)
        self.assertIn("{Cog}Cog", after[2:].decode("utf-16-le"))
        self.assertTrue(after[2:].decode("utf-16-le").startswith(cut.rstrip("\r\n")[:40]))
        self.assertNotIn("units.name_missing", self.codes(self.m2))

        hist = actions.history(self.m2)["entries"]
        self.assertEqual(hist[0]["id"], done["history_entry"])
        actions.undo(self.m2, done["history_entry"])
        self.assertEqual(names.read_bytes(), before)

    def test_missing_rosters(self):
        strat = self.m2 / M2_STRAT
        ff.edit(strat, "unlockable\r\nend\r\n", "")
        self.assertEqual(self.codes(self.m2)["strat.roster_missing"]["fix"], "strat.add_missing_rosters")
        done = actions.fix(self.m2, ["all"], do_save=True)
        self.assertIn("unlockable", done["fixes"]["strat.add_missing_rosters"])
        self.assertIn(b"unlockable\r\nend\r\n", strat.read_bytes())
        self.assertNotIn("strat.roster_missing", self.codes(self.m2))

    def test_a_lost_list_and_its_factions_are_fixed_together(self):
        strat = self.rex / M2_STRAT
        ff.edit(strat, "unlockable\r\n\tgauls\r\nend\r\n", "")
        rep = actions.check(self.rex)
        self.assertEqual(set(rep["fixes"]), {"strat.add_missing_rosters", "strat.list_unlisted_factions"})
        dry = actions.fix(self.rex, ["all"])
        self.assertEqual(len(dry["plan"]["changes"]), 1)
        self.assertIn("gauls", dry["fixes"]["strat.list_unlisted_factions"])
        names = self.rex / "data/text/export_units.txt"
        names.write_bytes(names.read_bytes()[2:].decode("utf-16-le").encode("utf-8"))    # and a third fix's work
        done = actions.fix(self.rex, ["all"], do_save=True)
        self.assertIn("1 strings file", done["fixes"]["text.to_utf16"])
        text = strat.read_bytes().decode("cp1252")
        self.assertIn("unlockable\r\nend\r\n", text)
        self.assertIn("nonplayable\r\n\tslave\r\n\tgauls\r\nend\r\n", text)
        after = actions.check(self.rex)
        self.assertEqual((after["counts"]["fatal"], after["counts"]["error"]), (0, 0), after["findings"])
        self.assertEqual(len(actions.history(self.rex)["entries"]), 1)

    def test_an_undefined_faction_is_not_listed(self):
        strat = self.m2 / M2_STRAT
        ff.edit(strat, "\tfrance\r\nend", "end")
        ff.edit(strat, "faction\tslave,", "faction\tatlantis,")
        ff.edit(strat, "nonplayable\r\n\tslave\r\n", "nonplayable\r\n")
        done = actions.fix(self.m2, ["strat.list_unlisted_factions"], do_save=True)
        note = done["fixes"]["strat.list_unlisted_factions"]
        self.assertIn("added to nonplayable: france", note)
        self.assertIn("left alone, not defined anywhere: atlantis", note)
        self.assertIn(b"nonplayable\r\n\tfrance\r\nend\r\n", strat.read_bytes())

    def test_strings_to_utf16(self):
        names = self.m2 / "data/text/export_units.txt"
        text = names.read_bytes()[2:].decode("utf-16-le")
        names.write_bytes(text.encode("utf-8"))
        english = self.m2 / "data/text/english"
        english.mkdir()
        (english / "expanded.txt").write_bytes("{KEY}Caf\u00e9\r\n".encode("cp1252"))
        (english / "notes.txt").write_bytes(b"no keys here")
        rep = actions.check(self.m2, only=["files"])
        flagged = sorted(f["file"] for f in rep["findings"] if f["code"] == "text.not_utf16")
        self.assertEqual(flagged, ["data/text/english/expanded.txt", "data/text/export_units.txt"])
        self.assertEqual(rep["fixes"]["text.to_utf16"]["findings"], 2)
        done = actions.fix(self.m2, ["text.to_utf16"], do_save=True)
        self.assertEqual((english / "expanded.txt").read_bytes()[2:].decode("utf-16-le"), "{KEY}Caf\u00e9\r\n")
        self.assertEqual((english / "notes.txt").read_bytes(), b"no keys here")
        self.assertEqual(actions.check(self.m2, only=["files"])["findings"], [])
        self.assertTrue(done["saved"])
        self.assertEqual(names.read_bytes(), codecs.BOM_UTF16_LE + text.encode("utf-16-le"))

    def test_nothing_to_fix_and_unknown_fix(self):
        self.assertFalse(actions.fix(self.m2, ["all"], do_save=True)["saved"])
        self.assertEqual(actions.history(self.m2)["entries"], [])
        with self.assertRaises(ValueError):
            actions.fix(self.m2, ["nope"])

    def test_undo_refuses_when_changed_since(self):
        strat = self.m2 / M2_STRAT
        ff.edit(strat, "unlockable\r\nend\r\n", "")
        done = actions.fix(self.m2, ["all"], do_save=True)
        strat.write_bytes(strat.read_bytes() + b"; edited by hand\r\n")
        with self.assertRaises(save.SaveError):
            actions.undo(self.m2, done["history_entry"])
        self.assertIn(b"edited by hand", strat.read_bytes())
        out = actions.undo(self.m2, done["history_entry"], despite_conflicts=True)
        self.assertEqual(out["conflicts"], [M2_STRAT])
        self.assertNotIn(b"edited by hand", strat.read_bytes())


class Triage(Base):
    def test_triage_says_what_to_do_first(self):
        rep = actions.triage(self.m2)
        self.assertEqual(rep["game"], "m2ex")
        self.assertIn("M2EX.exe", rep["launch"])
        self.assertIn("Nothing found", rep["do_first"][0])
        ff.edit(self.m2 / M2_STRAT, "unit\t\tCog", "unit\t\tGalleon")
        rep = actions.triage(self.m2)
        self.assertIn("fatal", rep["do_first"][0])
        self.assertIn("-mod:rex", actions.triage(self.rex)["launch"])

    def test_copy_mod(self):
        (self.m2 / ".twex").mkdir()
        (self.m2 / ".twex" / "x").write_text("x")
        out = actions.copy_mod(self.m2, self.tmp / "copy")
        self.assertFalse((self.tmp / "copy" / ".twex").exists())
        self.assertTrue((self.tmp / "copy" / M2_STRAT).is_file())
        self.assertGreater(out["files"], 5)
        with self.assertRaises(ValueError):
            actions.copy_mod(self.m2, self.tmp / "copy")
        with self.assertRaises(ValueError):
            actions.copy_mod(self.m2, self.m2 / "inner")


if __name__ == "__main__":
    unittest.main()
