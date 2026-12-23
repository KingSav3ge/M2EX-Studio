"""Creating units, buildings, ancillaries and traits, and variants of them
for factions, cultures and religions, from assets the mod already has."""
import sys
import unittest

from PySide6.QtCore import Qt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from test_dataedit import Base  # noqa: E402
from test_modeldb import db_text, entry  # noqa: E402
from twit.studio.edit import create, save  # noqa: E402
from twit.studio.edit.create import (Assets, BuildingSpec, CharacterSpec, Target, UnitSpec,  # noqa: E402
                                  plan_building, plan_character, plan_unit, resolve)
from twit.studio.edit.dataedit import DataSession  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402
from twit.studio.formats.modeldb import ModelDb  # noqa: E402
from twit.studio.game.moddata import ModData  # noqa: E402


class Create(Base):
    def setUp(self):
        super().setUp()
        data = self.root / "data"
        f = data / "descr_sm_factions.txt"
        f.write_bytes(f.read_bytes() + b"\r\n\r\nfaction wales\r\nculture northern_european\r\n"
                      b"religion orthodox\r\n")
        # binary models: peasant (england only) and knight (england + slave)
        (data / "descr_model_battle.txt").unlink()
        (data / "unit_models").mkdir(exist_ok=True)
        (data / "unit_models/battle_models.modeldb").write_bytes(
            db_text([entry("peasant"), entry("knight", ("england", "slave")), entry("Peasants")]).encode())
        for rel in ("ui/units/england/#Peasants.tga", "ui/unit_info/england/Peasants_info.tga",
                    "ui/ancillaries/drillmaster.tga", "ui/ancillaries/sword.tga",
                    "ui/northern_european/buildings/#northern_european_muster_field.tga",
                    "ui/northern_european/buildings/#northern_european_muster_field_constructed.tga",
                    "ui/southern_european/buildings/#southern_european_militia_barracks.tga"):
            p = data / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(rel.encode())
        self.doc = MapDoc(self.root)
        self.md = ModData(data)

    def test_targets(self):
        self.assertEqual(resolve(self.md, Target("religions", ["orthodox"]))[1], ["wales"])
        owners, facs, cults = resolve(self.md, Target("cultures", ["northern_european"]))
        self.assertEqual((owners, sorted(facs)), (["northern_european"], ["england", "wales"]))
        self.assertEqual(resolve(self.md, Target("factions", ["wales"]))[2], ["northern_european"])
        self.assertEqual(resolve(self.md, Target())[0], ["all"])
        with self.assertRaises(StudioError):
            resolve(self.md, Target("factions", ["atlantis"]))
        with self.assertRaises(StudioError):
            resolve(self.md, Target("religions", ["sun_worship"]))

    def test_assets(self):
        a = Assets(self.md)
        self.assertIn(("ui/units/england/#peasants.tga", "mod"), a.unit_cards())
        self.assertEqual(len(a.ancillary_pictures()), 2)
        self.assertEqual(len(a.building_pictures()), 2)            # not the construction pictures
        self.assertIn(("knight", "slave"), a.texture_sets())
        self.assertIn("peasant", a.models())

    def test_unit_variant_for_a_religion(self):
        r = plan_unit(self.doc, UnitSpec(
            "Orthodox Spearmen", Target("religions", ["orthodox"]), base="Spear Militia", model="knight",
            look=("knight", "slave"), card="ui/units/england/#peasants.tga",
            info="ui/unit_info/england/peasants_info.tga", recruit=[("barracks", "muster_field")],
            title="Orthodox Spearmen", description="Spearmen of the faith."))
        rels = {c.rel for c in r.plan.changes}
        self.assertIn("data/ui/units/wales/#Orthodox_Spearmen.tga", rels)
        self.assertIn("data/ui/unit_info/wales/Orthodox_Spearmen_info.tga", rels)
        self.assertIn("data/unit_models/battle_models.modeldb", rels)
        save.apply(r.plan)
        s = DataSession(MapDoc(self.root), "units")
        self.assertEqual(s.value("Orthodox Spearmen", "ownership"), "wales")
        self.assertTrue(s.value("Orthodox Spearmen", "soldier").startswith("knight,"))
        self.assertEqual(s.value("Orthodox Spearmen", "armour_ug_models"), "knight, knight")   # the old model swapped
        self.assertEqual(s.string("Orthodox_Spearmen_descr"), "Spearmen of the faith.")
        self.assertEqual(s.string("Orthodox_Spearmen_descr_short"), "Spears.")      # copied from the base
        db = ModelDb.read(self.root / "data/unit_models/battle_models.modeldb")
        k = db.get("knight")
        self.assertEqual(k.factions(), ["england", "slave", "wales"])
        self.assertEqual(k.textures[2].texture, k.textures[1].texture)               # dressed as slave is
        self.assertEqual(len(db.models), 3)
        b = DataSession(MapDoc(self.root), "buildings")
        pools = b.pools("building barracks", "muster_field")
        self.assertEqual(pools[-1].unit, "Orthodox Spearmen")
        self.assertEqual(pools[-1].requires, "requires factions { wales, }")
        self.assertEqual([p for p in s.problems("Orthodox Spearmen") if not p.startswith("Note")], [])

    def test_new_unit_for_everyone(self):
        r = plan_unit(self.doc, UnitSpec("Levy", Target(), model="Peasants", card="ui/units/england/#peasants.tga"))
        rels = {c.rel for c in r.plan.changes}
        self.assertIn("data/ui/units/mercs/#Levy.tga", rels)
        save.apply(r.plan)
        s = DataSession(MapDoc(self.root), "units")
        self.assertEqual(s.value("Levy", "ownership"), "all")
        self.assertEqual(s.string("Levy"), "Levy")

    def test_building_variant_for_a_culture(self):
        r = plan_building(self.doc, BuildingSpec("norse_barracks", Target("cultures", ["northern_european"]),
                                                 base="barracks", suffix="norse",
                                                 titles={"muster_field_norse": "Thing Field"}))
        save.apply(r.plan)
        s = DataSession(MapDoc(self.root), "buildings")
        n = "building norse_barracks"
        self.assertEqual(s.level_names(n), ["muster_field_norse", "militia_barracks_norse"])
        lv = s.levels(n)
        self.assertIn("factions { northern_european, }", s.text.lines[lv[0].header])
        self.assertIn("hidden_resource america", s.text.lines[lv[1].header])          # the rest is kept
        self.assertIn('"Spear Militia"', "\n".join(s.text.lines[lv[0].open:lv[0].close]))   # units untouched
        self.assertEqual(s.string("muster_field_norse"), "Thing Field")
        self.assertEqual(s.string("militia_barracks_norse_desc"), "Barracks.")
        self.assertEqual(s.problems(n), [])
        ui = self.root / "data/ui/northern_european/buildings"
        self.assertTrue((ui / "#northern_european_muster_field_norse.tga").is_file())
        self.assertTrue((ui / "#northern_european_muster_field_norse_constructed.tga").is_file())
        # militia_barracks had only a southern picture: used for the northern culture
        self.assertEqual((ui / "#northern_european_militia_barracks_norse.tga").read_bytes(),
                         b"ui/southern_european/buildings/#southern_european_militia_barracks.tga")

    def test_new_building_for_factions(self):
        r = plan_building(self.doc, BuildingSpec("chapel", Target("factions", ["england"]),
                                                 picture="ui/northern_european/buildings/"
                                                         "#northern_european_muster_field.tga"))
        save.apply(r.plan)
        s = DataSession(MapDoc(self.root), "buildings")
        lv = s.levels("building chapel")[0]
        self.assertIn("factions { england, }", s.text.lines[lv.header])
        self.assertTrue((self.root / f"data/ui/northern_european/buildings/#northern_european_{lv.name}.tga").is_file())

    def test_ancillary_for_a_religion_and_trait_for_a_culture(self):
        r = plan_character(self.doc, CharacterSpec(
            "ancillaries", "icon_painter", Target("religions", ["orthodox"]), picture="ui/ancillaries/sword.tga",
            type="Religion", effects=[("Piety", "1")], event="CharacterTurnEnd", condition="IsGeneral",
            chance="5", title="Icon Painter", description="Paints icons.", effects_text="+1 Piety"))
        save.apply(r.plan)
        s = DataSession(MapDoc(self.root), "ancillaries")
        a = "Ancillary icon_painter"
        self.assertEqual(s.value(a, "Image"), "sword.tga")
        self.assertEqual(s.value(a, "ExcludeCultures"), "southern_european")
        self.assertEqual(s.values(a, "Effect"), ["Piety  1"])
        t = "Trigger icon_painter_wales"
        self.assertEqual(s.values(t, "Condition"), ["FactionType wales"])
        self.assertEqual(s.values(t, "AcquireAncillary"), ["icon_painter chance  5"])
        self.assertEqual(s.string("icon_painter_effects_desc"), "+1 Piety")
        self.assertEqual(s.problems(a), [])
        self.assertEqual(s.problems(t), [])

        r = plan_character(self.doc, CharacterSpec("traits", "NorthernCommander",
                                                   Target("cultures", ["northern_european"]), base="GoodCommander"))
        save.apply(r.plan)
        s = DataSession(MapDoc(self.root), "traits")
        n = "Trait NorthernCommander"
        self.assertEqual(s.values(n, "Level"), ["Fine_Commander_NorthernCommander", "Great_Commander_NorthernCommander"])
        self.assertEqual(s.string("Great_Commander_NorthernCommander_desc"), "Very good.")
        self.assertEqual(s.value(n, "ExcludeCultures"), "southern_european")
        self.assertEqual(s.problems(n), [])
        self.assertEqual(s.values("Trigger NorthernCommander_given", "Affects"), ["NorthernCommander  1  Chance  10"])


    def test_create_window(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QWidget
        app = QApplication.instance() or QApplication([])
        from twit.studio.ui.create import CreateDialog

        class FakeWindow(QWidget):
            plans = []

            def review_plan(self, plan, notes, warnings, title, **_kw):
                self.plans.append((plan, notes, warnings))

        host = FakeWindow()
        dlg = CreateDialog(host, self.doc)
        dlg.name.setText("Welsh Spears")
        dlg.target.kind.setCurrentIndex(1)                         # factions
        items = dlg.target.list.findItems("wales", Qt.MatchExactly)
        items[0].setCheckState(Qt.Checked)
        self.assertIn("wales", dlg.target.hint.text())
        dlg.u_base.setCurrentText("Spear Militia")
        dlg.u_card.filter.setText("peasants")
        dlg.u_card.list.setCurrentRow(1)
        self.assertEqual(dlg.u_card.value(), "ui/units/england/#peasants.tga")
        self.assertIsNotNone(dlg.u_card.preview.pixmap() or dlg.u_card.preview.text())
        self.assertIn("The card of", dlg.details.text.toPlainText())          # what's selected
        dlg.u_base.setCurrentText("Peasants")
        self.assertIn("Peasants", dlg.details.text.toPlainText())
        dlg.u_base.setCurrentText("Spear Militia")
        dlg.go()
        plan, notes, warnings = host.plans[-1]
        self.assertIn("data/ui/units/wales/#Welsh_Spears.tga", {c.rel for c in plan.changes})
        dlg2 = CreateDialog(host, self.doc)
        dlg2.what.setCurrentIndex(2)
        dlg2.name.setText("harper")
        dlg2.c_ancillaries["picture"].select("ui/ancillaries/sword.tga")
        dlg2.go()
        plan, notes, warnings = host.plans[-1]
        self.assertIn("data/export_descr_ancillaries.txt", {c.rel for c in plan.changes})
        app.processEvents()


    def test_descriptions(self):
        from twit.studio.edit import describe as D
        us, bs = DataSession(self.doc, "units"), DataSession(self.doc, "buildings")
        d = D.unit(self.md, us, "Spear Militia")
        self.assertIn("Attack 4, charge 2", d.text())
        self.assertIn("Recruited at: barracks / muster_field", d.text())
        self.assertIn("Spears.", d.text())
        self.assertIn("knight", D.model(self.md, "knight").text())
        self.assertIn("england, slave", D.model(self.md, "knight").text())
        lk = D.look(self.md, "knight", "slave")
        self.assertTrue(lk.picture.endswith(".texture"))
        b = D.building(self.md, bs, "barracks").text()
        self.assertIn('muster_field ("Muster Field")', b)
        self.assertIn("recruits Spear Militia", b)
        lv = D.level(self.md, bs, "barracks", "muster_field")
        self.assertEqual(lv.picture, "ui/northern_european/buildings/#northern_european_muster_field.tga")
        self.assertIn("Field.", lv.text())                   # its short description
        ancs = DataSession(self.doc, "ancillaries")
        a = D.character(self.md, ancs, "Ancillary drillmaster")
        self.assertEqual(a.picture, "ui/ancillaries/drillmaster.tga")
        self.assertIn('"Drillmaster"', a.title)
        p = D.picture(self.md, "ui/units/england/#peasants.tga", "mod")
        self.assertIn("The card of: Peasants", p.text())
        p = D.picture(self.md, "ui/ancillaries/drillmaster.tga", "mod")
        self.assertIn("Used by: drillmaster", p.text())
        self.assertIn("No such", D.look(self.md, "knight", "atlantis").text())


if __name__ == "__main__":
    unittest.main()
