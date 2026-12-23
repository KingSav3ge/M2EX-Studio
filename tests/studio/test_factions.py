"""New factions made from a template, and edits to existing ones."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from test_dataedit import Base, utf16  # noqa: E402
from test_modeldb import db_text, entry  # noqa: E402
from twit.studio.edit import save  # noqa: E402
from twit.studio.edit.factions import NewFaction, info, plan_edit_faction, plan_new_faction  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twit.studio.formats.modeldb import ModelDb  # noqa: E402
from twit.studio.formats.text import TextDoc  # noqa: E402
from twit.studio.game.moddata import ModData, read_strings  # noqa: E402


class Factions(Base):
    def setUp(self):
        super().setUp()
        data = self.root / "data"
        self.data = data
        (data / "descr_model_battle.txt").unlink()
        (data / "unit_models/battle_models.modeldb").write_bytes(
            db_text([entry("peasant"), entry("knight", ("england", "slave")), entry("archer", ("slave",))]).encode())
        (data / "descr_sm_factions.txt").write_bytes(
            b"faction england\r\nculture northern_european\r\nreligion catholic\r\n"
            b"primary_colour\t\tred 200, green 0, blue 0\r\nloading_logo\t\tloading_screen/symbols/england.tga\r\n\r\n"
            b"faction slave\r\nculture southern_european\r\nreligion catholic\r\n")
        for rel in ("loading_screen/symbols/england.tga", "ui/units/england/#Knights.tga",
                    "ui/unit_info/england/Knights_info.tga"):
            p = data / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(rel.encode())
        (data / "descr_banners_new.xml").write_bytes(
            b'<banners>\r\n  <banner Faction="England" Type="main" File="eng.tga"/>\r\n</banners>\r\n')
        (data / "descr_sounds_music_types.txt").write_bytes(b"music_type english\r\n\tfactions england slave\r\n")
        anc = data / "export_descr_ancillaries.txt"
        anc.write_bytes(anc.read_bytes() + b"\r\nTrigger england_drill\r\n    WhenToTest CharacterTurnEnd\r\n"
                        b"    Condition FactionType england\r\n    AcquireAncillary drillmaster chance 5\r\n\r\n"
                        b"Trigger mixed\r\n    WhenToTest CharacterTurnEnd\r\n"
                        b"    Condition FactionType england\r\n     or FactionType slave\r\n"
                        b"    AcquireAncillary drillmaster chance 5\r\n")
        (data / "text/expanded.txt").write_bytes(utf16(
            "¬ factions\n{ENGLAND}England - Kingdom of England\n{EMT_ENGLAND_KING}King of England\n"
            "{EMT_ENGLAND_HEIR}Prince of England\n"))
        (data / "text/campaign_descriptions.txt").write_bytes(utf16(
            "¬ campaign\n{IMPERIAL_CAMPAIGN_ENGLAND_TITLE}Kingdom of England\n"
            "{IMPERIAL_CAMPAIGN_ENGLAND_DESCR}England rules from London.\n"))
        camp = data / "world/maps/campaign/imperial_campaign"
        (camp / "descr_win_conditions.txt").write_bytes(
            b"england\r\nhold_regions A_Province\r\ntake_regions 20\r\n"
            b"short_campaign hold_regions A_Province\r\ntake_regions 10\r\n\r\n")
        (data / "descr_ex.txt").write_bytes(b"max_factions 2\r\n")
        self.doc = MapDoc(self.root)

    def spec(self, **kw):
        base = dict(name="wessex", template="england", display="Wessex", full="Kingdom of Wessex",
                    religion="orthodox", primary=(10, 20, 30), capital="B_Province",
                    leader=("Alfred", "of Wessex", 45), heir=("Edward", "", 20))
        base.update(kw)
        return NewFaction(**base)

    def test_new_faction_files(self):
        r = plan_new_faction(self.doc, self.spec())
        rels = {c.rel for c in r.plan.changes}
        for rel in ("data/descr_sm_factions.txt", "data/descr_names.txt", "data/export_descr_unit.txt",
                    "data/export_descr_buildings.txt", "data/descr_sounds_accents.txt",
                    "data/descr_sounds_music_types.txt", "data/descr_banners_new.xml",
                    "data/unit_models/battle_models.modeldb", "data/export_descr_ancillaries.txt",
                    "data/text/expanded.txt", "data/text/campaign_descriptions.txt",
                    "data/world/maps/campaign/imperial_campaign/descr_win_conditions.txt", "data/descr_ex.txt",
                    "data/ui/units/wessex/#knights.tga", "data/ui/unit_info/wessex/knights_info.tga",
                    "data/loading_screen/symbols/wessex.tga"):
            self.assertIn(rel, rels)
        self.assertTrue(any("other factions" in w for w in r.warnings))      # the mixed trigger
        save.apply(r.plan)
        md = ModData(self.data)
        self.assertEqual(md.names_of("factions"), ["england", "wessex", "slave"])     # before slave
        self.assertEqual(md.faction_info()["wessex"], ("northern_european", "orthodox"))
        sm = (self.data / "descr_sm_factions.txt").read_text("latin-1")
        self.assertIn("red 10, green 20, blue 30", sm)
        self.assertIn("loading_screen/symbols/wessex.tga", sm)
        edu = (self.data / "export_descr_unit.txt").read_text("latin-1")
        self.assertIn("ownership        slave, england, wessex", edu)
        self.assertIn("ownership        england, wessex", edu)
        self.assertIn("requires factions { england, wessex, }", (self.data / "export_descr_buildings.txt").read_text())
        self.assertIn("factions england, wessex, slave", (self.data / "descr_sounds_accents.txt").read_text())
        self.assertIn("factions england wessex slave", (self.data / "descr_sounds_music_types.txt").read_text())
        self.assertIn('Faction="Wessex"', (self.data / "descr_banners_new.xml").read_text())
        db = ModelDb.read(self.data / "unit_models/battle_models.modeldb")
        self.assertEqual(db.get("knight").factions(), ["england", "slave", "wessex"])
        self.assertNotIn("wessex", db.get("archer").factions())      # no england texture set
        anc = (self.data / "export_descr_ancillaries.txt").read_text()
        self.assertIn("Trigger england_drill_wessex", anc)
        self.assertNotIn("Trigger mixed_wessex", anc)
        exp = read_strings(self.data / "text/expanded.txt")
        self.assertEqual(exp["WESSEX"], "Wessex - Kingdom of Wessex")
        self.assertEqual(exp["EMT_WESSEX_KING"], "King of Wessex")
        self.assertEqual(exp["EMT_ENGLAND_KING"], "King of England")
        cds = read_strings(self.data / "text/campaign_descriptions.txt")
        self.assertEqual(cds["IMPERIAL_CAMPAIGN_WESSEX_TITLE"], "Kingdom of Wessex")
        self.assertEqual(cds["IMPERIAL_CAMPAIGN_WESSEX_DESCR"], "Wessex rules from London.")
        self.assertIn("max_factions 3", (self.data / "descr_ex.txt").read_text())
        win = TextDoc.read(self.data / "world/maps/campaign/imperial_campaign/descr_win_conditions.txt").lines
        i = win.index("wessex")
        self.assertEqual(win[i + 1:i + 5], ["hold_regions B_Province", "take_regions 20",
                                            "short_campaign hold_regions B_Province", "take_regions 10"])

    def test_campaign_part(self):
        r = plan_new_faction(self.doc, self.spec())
        self.assertIn("data/world/maps/campaign/imperial_campaign/descr_strat.txt", {c.rel for c in r.plan.changes})
        self.assertTrue(any("leader" in n for n in r.notes))
        self.assertIsNone(self.doc.strat.faction("wessex"))             # the open campaign isn't touched
        save.apply(r.plan)
        doc = MapDoc(self.root)
        sf = doc.strat
        self.assertEqual(sf.owner("B_Province"), "wessex")
        self.assertEqual(sf.owner("A_Province"), "slave")
        f = sf.faction("wessex")
        self.assertEqual([c.name for c in f.characters], ["Alfred of Wessex", "Edward"])
        self.assertIn("wessex", doc.strat.doc.text.split("end")[0])          # in the playable list

    def test_unsaved_campaign_refused(self):
        with self.doc.step("x"):
            with self.doc.edit_text("strat"):
                self.doc.strat.doc.append(["; a note"])
        with self.assertRaises(StudioError):
            plan_new_faction(self.doc, self.spec())

    def test_movies_sounds_titles(self):
        camp = self.data / "world/maps/campaign/imperial_campaign"
        (camp / "descr_faction_movies.xml").write_bytes(
            b"<faction_movies>\r\n\t<faction>\r\n\t\t<name>england</name>\r\n\t\t<victory>faction/england_win.bik"
            b"</victory>\r\n\t</faction>\r\n</faction_movies>\r\n")
        (self.data / "descr_sounds_db.xml").write_bytes(
            b"<SoundDB>\r\n<OneLiners>\r\n\t<Faction>england</Faction>\r\n</OneLiners>\r\n</SoundDB>\r\n")
        for rel in ("menu/symbols/fe_buttons_48/england.tga", "menu/symbols/fe_buttons_48/france.tga"):
            p = self.data / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
        r = plan_new_faction(self.doc, self.spec(leader_title="King of Wessex"))
        save.apply(r.plan)
        mv = (camp / "descr_faction_movies.xml").read_text()
        self.assertEqual(mv.count("<name>wessex</name>"), 1)
        self.assertIn("<Faction>wessex</Faction>", (self.data / "descr_sounds_db.xml").read_text())
        self.assertTrue((self.data / "menu/symbols/fe_buttons_48/wessex.tga").is_file())
        exp = read_strings(self.data / "text/expanded.txt")
        self.assertEqual(exp["EMT_WESSEX_FACTION_LEADER_TITLE"], "King of Wessex")

    def test_from_nothing(self):
        r = plan_new_faction(self.doc, self.spec(template="", culture="northern_european", religion="catholic"))
        self.assertTrue(any("owns no units" in w for w in r.warnings))
        save.apply(r.plan)
        md = ModData(self.data)
        self.assertEqual(md.faction_info()["wessex"], ("northern_european", "catholic"))
        self.assertIn("wessex", md.names_of("names"))
        self.assertIn("slave, wessex", (self.data / "descr_sounds_accents.txt").read_text())
        self.assertEqual(read_strings(self.data / "text/expanded.txt")["WESSEX"], "Wessex - Kingdom of Wessex")
        self.assertEqual(MapDoc(self.root).strat.owner("B_Province"), "wessex")
        with self.assertRaises(StudioError):
            plan_new_faction(MapDoc(self.root), self.spec(name="mercia", template=""))     # no culture

    def test_refusals(self):
        with self.assertRaises(StudioError):
            plan_new_faction(self.doc, self.spec(name="England"))
        with self.assertRaises(StudioError):
            plan_new_faction(self.doc, self.spec(name="new faction"))
        with self.assertRaises(StudioError):
            plan_new_faction(self.doc, self.spec(template="atlantis"))
        with self.assertRaises(StudioError):
            plan_new_faction(self.doc, self.spec(religion="sun_worship"))

    def test_edit_faction(self):
        fi = info(self.doc, "england")
        self.assertEqual((fi.display, fi.title, fi.hold, fi.take), ("England - Kingdom of England",
                                                                   "Kingdom of England", ["A_Province"], 20))
        r = plan_edit_faction(self.doc, "england", display="England - Angevin Empire", title="Angevin Empire",
                              religion="orthodox", take=25, short_hold=["B_Province"])
        save.apply(r.plan)
        doc = MapDoc(self.root)
        fi = info(doc, "england")
        self.assertEqual((fi.display, fi.title, fi.religion, fi.take, fi.short_hold, fi.short_take),
                         ("England - Angevin Empire", "Angevin Empire", "orthodox", 25, ["B_Province"], 10))

    def test_window(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
        app = QApplication.instance() or QApplication([])  # noqa: F841
        from twit.studio.ui.factions import FactionsDialog
        QMessageBox.information = staticmethod(lambda *a, **k: None)

        class FakeWindow(QWidget):
            def review_plan(self, plan, notes=(), warnings=(), title="", on_done=None, **_kw):
                save.apply(plan)
                if on_done:
                    on_done(None)

        dlg = FactionsDialog(FakeWindow(), self.doc)
        self.assertEqual(dlg.n_leader[0].currentText(), "Alfred")      # the template's names
        dlg.n_name.setText("wessex")
        dlg.n_display.setText("Wessex")
        dlg.n_capital.setCurrentIndex(dlg.n_capital.findData("A_Province"))
        dlg._make()
        self.assertEqual(MapDoc(self.root).strat.owner("A_Province"), "wessex")
        self.assertIn("wessex", ModData(self.data).names_of("factions"))
        # edit tab
        dlg = FactionsDialog(FakeWindow(), MapDoc(self.root))
        dlg.e_list.setCurrentRow(dlg.factions.index("england"))
        dlg.e_title.setText("Angevins")
        dlg._save_edit()
        self.assertEqual(read_strings(self.data / "text/campaign_descriptions.txt")["IMPERIAL_CAMPAIGN_ENGLAND_TITLE"],
                         "Angevins")
        dlg.e_list.setCurrentRow(dlg.factions.index("wessex"))
        dlg.e_denari.setValue(7000)
        dlg._apply_campaign()
        self.assertEqual(dlg.doc.strat and __import__("twit.studio.game.strat", fromlist=["x"]).CampaignSettings(
            dlg.doc.strat).faction_fields("wessex")["denari"], "7000")


if __name__ == "__main__":
    unittest.main()
