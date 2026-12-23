"""The data editors: units, buildings, traits and ancillaries."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twex.studio.edit import save  # noqa: E402
from twex.studio.edit.dataedit import DataSession, Pool  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc, StudioError  # noqa: E402

UNIT = """type             Spear Militia
dictionary       Spear_Militia      ; Spear Militia
category         infantry
class            spearmen
voice_type       Light
soldier          peasant, 60, 0, 1
attributes       sea_faring, hide_forest, can_sap
formation        1.2, 1.2, 2.4, 2.4, 4, square
stat_health      1, 0
stat_pri         4, 2, no, 0, 0, melee, melee_simple, piercing, spear, 25, 1
stat_pri_attr    spear, light_spear
stat_sec         0, 0, no, 0, 0, no, melee_simple, blunt, none, 25, 1
stat_sec_attr    no
stat_pri_armour  2, 4, 3, leather
stat_sec_armour  0, 0, flesh
stat_heat        1
stat_ground      0, 0, 0, 0
stat_mental      4, normal, untrained
stat_charge_dist 30
stat_fire_delay  0
stat_food        60, 300
stat_cost	1, 200, 100, 40, 40, 200, 4, 50   ; tab after the key
armour_ug_levels 0, 1
armour_ug_models peasant, peasant
ownership        england
recruit_priority_offset 0
"""

EDB = """hidden_resources rome america

building barracks
{
    levels muster_field militia_barracks
    {
        muster_field city requires factions { england, }
        {
            capability
            {
                recruit_pool "Spear Militia" 1 0.5 4 0 requires factions { england, }  ; levy
            }
            material wooden
            construction  2
            cost  600
            settlement_min town
            upgrades
            {
                militia_barracks
            }
        }
        militia_barracks city requires factions { england, } and hidden_resource america
        {
            material wooden
            construction  3
            cost  1200
            settlement_min large_town
            upgrades
            {
            }
        }
    }
    plugins
    {
    }
}

building market
{
    levels stall
    {
        stall requires factions { all, }
        {
            capability
            {
                trade_base_income_bonus bonus 1
            }
            construction  1
            cost  400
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

TRAITS = """;------------------------------------------
Trait GoodCommander
    Characters family

    Level Fine_Commander
        Description Fine_Commander_desc
        EffectsDescription Fine_Commander_effects_desc
        Threshold  1

        Effect Command  1

    Level Great_Commander
        Description Great_Commander_desc
        EffectsDescription Great_Commander_effects_desc
        Threshold  3

        Effect Command  2

;------------------------------------------
Trigger Won
    WhenToTest PostBattle

    Condition WonBattle
          and IsGeneral

    Affects GoodCommander  1  Chance  50
"""

ANCS = """Ancillary drillmaster
    Type Military
    Transferable  1
    Image drillmaster.tga
    Description drillmaster_desc
    EffectsDescription drillmaster_effects_desc
    Effect Command  1

;------------------------------------------
Trigger drill
    WhenToTest PostBattle

    Condition WonBattle

    AcquireAncillary drillmaster chance  10
"""


def utf16(text):
    return b"\xff\xfe" + text.replace("\n", "\r\n").encode("utf-16-le")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = add_mod_data(make_mod(Path(self.tmp.name) / "mod"))
        data = self.root / "data"
        edu = data / "export_descr_unit.txt"
        edu.write_bytes(edu.read_bytes() + b"\r\n" + UNIT.replace("\n", "\r\n").encode())
        (data / "export_descr_buildings.txt").write_bytes(EDB.replace("\n", "\r\n").encode())
        (data / "export_descr_character_traits.txt").write_bytes(TRAITS.replace("\n", "\r\n").encode())
        (data / "export_descr_ancillaries.txt").write_bytes(ANCS.replace("\n", "\r\n").encode())
        units = (data / "text/export_units.txt").read_bytes()
        (data / "text/export_units.txt").write_bytes(units + "{Spear_Militia}Spear Militia\r\n"
                                                     "{Spear_Militia_descr}Townsmen with spears.\r\n"
                                                     "{Spear_Militia_descr_short}Spears.\r\n".encode("utf-16-le"))
        (data / "text/export_buildings.txt").write_bytes(utf16(
            "¬ buildings\n{muster_field}Muster Field\n{muster_field_desc}A field.\n{muster_field_desc_short}Field.\n"
            "{militia_barracks}Militia Barracks\n{militia_barracks_desc}Barracks.\n"
            "{militia_barracks_desc_short}Barracks.\n{stall}Stall\n{stall_desc}A stall.\n{stall_desc_short}Stall.\n"))
        (data / "text/export_VnVs.txt").write_bytes(utf16(
            "¬ traits\n{Fine_Commander}Fine Commander\n{Fine_Commander_desc}Good.\n"
            "{Fine_Commander_effects_desc}+1 Command\n{Great_Commander}Great Commander\n"
            "{Great_Commander_desc}Very good.\n{Great_Commander_effects_desc}+2 Command\n"))
        (data / "text/export_ancillaries.txt").write_bytes(utf16(
            "¬ ancillaries\n{drillmaster}Drillmaster\n{drillmaster_desc}Shouts.\n"
            "{drillmaster_effects_desc}+1 Command\n"))
        self.doc = MapDoc(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, kind):
        return DataSession(self.doc, kind)


class Units(Base):
    def test_model_pools_and_crowd_spacing(self):
        s = self.session("units")
        text = UNIT.replace("soldier          peasant, 60, 0, 1\n",
                            "soldiers         60, 0, 1\n{\n    skeleton peasant\n    default { peasant peasant }\n"
                            "    armour 1 { peasant }\n}\n")
        text = "".join(ln + "\n" for ln in text.splitlines() if not ln.startswith("armour_ug"))
        s.set_block_text("Spear Militia", text)
        self.assertEqual(s.problems("Spear Militia"), [])
        s.add_line("Spear Militia", "morale_spacing", "0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3")
        s.add_line("Spear Militia", "spacing_factor", "1.25")
        s.add_line("Spear Militia", "officer", "peasant")
        self.assertEqual(s.problems("Spear Militia"), [])
        keys = [ln.key for ln in s.lines("Spear Militia")]
        self.assertLess(keys.index("spacing_factor"), keys.index("morale_spacing"))
        self.assertEqual(keys[keys.index("officer") - 1], "}")
        at = next(ln.at for ln in s.lines("Spear Militia") if ln.key == "morale_spacing")
        s.set_value("Spear Militia", at, "0.7, 0.8")
        s.add_line("Spear Militia", "armour_ug_levels", "0, 1")
        got = "\n".join(s.problems("Spear Militia"))
        self.assertIn("morale_spacing has 2 value(s), not 7", got)
        self.assertIn("a soldiers block and a armour_ug_levels line", got)

    def test_clean_unit_and_planted_faults(self):
        s = self.session("units")
        self.assertIn("Spear Militia", s.names())
        self.assertEqual(s.problems("Spear Militia"), [])
        cost = next(ln for ln in s.lines("Spear Militia") if ln.key == "stat_cost")
        s.set_value("Spear Militia", cost.at, "1, 200, 100")
        pri = next(ln for ln in s.lines("Spear Militia") if ln.key == "stat_pri")
        s.set_value("Spear Militia", pri.at, "x, 2, no, 0, 0, melee, melee_simple, piercing, spear, 25, 1")
        own = next(ln for ln in s.lines("Spear Militia") if ln.key == "ownership")
        s.set_value("Spear Militia", own.at, "england, atlantis")
        sold = next(ln for ln in s.lines("Spear Militia") if ln.key == "soldier")
        s.set_value("Spear Militia", sold.at, "no_such_model, 60, 0, 1")
        got = "\n".join(s.problems("Spear Militia"))
        self.assertIn("stat_cost has 3 value(s), not 8", got)
        self.assertIn("stat_pri's attack 'x' isn't a number", got)
        self.assertIn("ownership atlantis: no such faction", got)
        self.assertIn("soldier no_such_model: no such model", got)

    def test_edit_keeps_layout_and_saves_only_what_changed(self):
        s = self.session("units")
        before = (self.root / "data/export_descr_unit.txt").read_bytes()
        cost = next(ln for ln in s.lines("Spear Militia") if ln.key == "stat_cost")
        s.set_value("Spear Militia", cost.at, "1, 250, 100, 40, 40, 250, 4, 50")
        self.assertEqual(s.text.lines[cost.at], "stat_cost\t1, 250, 100, 40, 40, 250, 4, 50   ; tab after the key")
        s.set_string("Spear_Militia_descr_short", "Cheap spears.")
        plan = s.plan()
        rels = {c.rel for c in plan.changes}
        self.assertEqual(rels, {"data/export_descr_unit.txt", "data/text/export_units.txt"})
        save.apply(plan)
        after = (self.root / "data/export_descr_unit.txt").read_bytes()
        changed = [i for i, (a, b) in enumerate(zip(before.split(b"\r\n"), after.split(b"\r\n"))) if a != b]
        self.assertEqual(len(changed), 1)
        self.assertEqual(len(before.split(b"\r\n")), len(after.split(b"\r\n")))
        s2 = self.session("units")
        self.assertEqual(s2.string("Spear_Militia_descr_short"), "Cheap spears.")
        self.assertEqual(s2.string("Spear_Militia"), "Spear Militia")

    def test_duplicate_rename_delete_undo(self):
        s = self.session("units")
        new = s.duplicate("Spear Militia", "Town Spears")
        self.assertEqual(new, "Town Spears")
        self.assertEqual(s.value("Town Spears", "dictionary"), "Town_Spears")
        self.assertEqual(s.string("Town_Spears_descr"), "Townsmen with spears.")
        self.assertEqual([p for p in s.problems("Town Spears") if not p.startswith("Note:")], [])
        s.undo()                                            # one step: the copy and its text
        self.assertNotIn("Town Spears", s.names())
        self.assertIsNone(s.string("Town_Spears_descr"))
        s.redo()
        self.assertIn("Town Spears", s.names())
        s.rename("Town Spears", "Burgher Spears")
        self.assertIn("Burgher Spears", s.names())
        s.delete("Burgher Spears")
        self.assertNotIn("Burgher Spears", s.names())
        with self.assertRaises(StudioError):
            s.duplicate("Spear Militia", "Peasants")       # taken
        uses = s.uses("Peasants")
        self.assertTrue(any("descr_strat" in u[0] or "export_descr_unit" in u[0] for u in uses) or uses == [])

    def test_new_unit_from_template_and_whole_text(self):
        s = self.session("units")
        s.new_entry("Hobilars")
        bad = s.problems("Hobilars")
        self.assertTrue(all("No text" in p or "model" in p or p.startswith("Note:") for p in bad), bad)
        text = s.block_text("Hobilars").replace("class            light", "class            heavy")
        self.assertEqual(s.set_block_text("Hobilars", text), "Hobilars")
        self.assertEqual(s.value("Hobilars", "class"), "heavy")
        with self.assertRaises(StudioError):
            s.set_block_text("Hobilars", "not a header\nclass heavy")
        with self.assertRaises(StudioError):
            s.set_block_text("Hobilars", text + "\ntype Sneaky")


class Buildings(Base):
    def test_levels_pools_and_checks(self):
        s = self.session("buildings")
        self.assertEqual(s.names(), ["building barracks", "building market"])
        lv = s.levels("building barracks")
        self.assertEqual([(x.name, x.settlement) for x in lv], [("muster_field", "city"), ("militia_barracks", "city")])
        self.assertEqual(s.levels("building market")[0].settlement, "")
        pools = s.pools("building barracks", "muster_field")
        self.assertEqual((pools[0].unit, pools[0].maximum), ("Spear Militia", "4"))
        self.assertEqual(s.problems("building barracks"), [])
        p = pools[0]
        p.maximum = "6"
        s.set_pool("building barracks", p)
        self.assertIn('"Spear Militia" 1 0.5 6 0 requires factions { england, }  ; levy', s.text.lines[p.at])
        at = s.add_pool("building barracks", "militia_barracks", Pool(0, "Knights", "1", "0.3", "2", "1", ""))
        self.assertEqual([x.unit for x in s.pools("building barracks", "militia_barracks")], ["Knights"])
        self.assertEqual(s.text.lines[at].strip(), 'recruit_pool "Knights" 1 0.3 2 1')
        s.add_pool("building barracks", "muster_field", Pool(0, "Phantoms", "1", "x", "2", "0", ""))
        got = "\n".join(s.problems("building barracks"))
        self.assertIn('recruits "Phantoms", which isn\'t in export_descr_unit.txt', got)
        self.assertIn("has 'x' where a number goes", got)
        s.undo()
        s.remove_pool("building barracks", s.pools("building barracks", "militia_barracks")[0])
        self.assertEqual(s.pools("building barracks", "militia_barracks"), [])

    def test_more_building_faults(self):
        s = self.session("buildings")
        text = s.block_text("building barracks")
        text = text.replace("militia_barracks\n            }", "castle_barracks\n            }")
        text = text.replace("{ england, }", "{ england, atlantis, }", 1)
        text = text.replace("hidden_resource america", "hidden_resource mars")
        s.set_block_text("building barracks", text)
        s.duplicate("building market", "bazaar")
        got = "\n".join(s.problems("building barracks"))
        self.assertIn("upgrades to castle_barracks", got)
        self.assertIn("atlantis, which doesn't exist", got)
        self.assertIn("hidden_resource mars", got)
        self.assertIn("The level stall is also a level of market", "\n".join(s.problems("building bazaar")))
        self.assertEqual(s.string_keys("building market")[0][:3], ["stall", "stall_desc", "stall_desc_short"])


class TraitsAndAncillaries(Base):
    def test_traits(self):
        s = self.session("traits")
        self.assertEqual(s.names(), ["Trait GoodCommander", "Trigger Won"])
        self.assertEqual(s.problems("Trait GoodCommander"), [])
        self.assertEqual(s.problems("Trigger Won"), [])
        th = [ln for ln in s.lines("Trait GoodCommander") if ln.key == "Threshold"][1]
        s.set_value("Trait GoodCommander", th.at, "1")
        self.assertTrue(any("isn't above the level before" in p for p in s.problems("Trait GoodCommander")))
        aff = next(ln for ln in s.lines("Trigger Won") if ln.key == "Affects")
        s.set_value("Trigger Won", aff.at, "BadCommander  1  Chance  50")
        self.assertTrue(any("which is no trait" in p for p in s.problems("Trigger Won")))
        new = s.new_entry("Brave")
        self.assertEqual(new, "Trait Brave")
        missing = s.problems("Trait Brave")
        self.assertTrue(missing and all("No text" in p for p in missing), missing)
        for key in s.string_keys("Trait Brave")[0]:
            s.set_string(key, "x")
        self.assertEqual(s.problems("Trait Brave"), [])
        path, held = s.strings_path, s.strings_path.read_bytes()
        path.unlink()
        said = self.session("traits").problems("Trait GoodCommander")
        self.assertEqual(len(said), 1, said)
        self.assertIn("has no text/", said[0])
        path.write_bytes(held)
        trig = s.new_entry("BraveTest", "Trigger")
        self.assertEqual(trig, "Trigger BraveTest")

    def test_ancillaries(self):
        s = self.session("ancillaries")
        self.assertEqual(s.problems("Ancillary drillmaster"), [])
        self.assertEqual(s.problems("Trigger drill"), [])
        s.duplicate("Ancillary drillmaster", "sergeant")
        self.assertEqual(s.value("Ancillary sergeant", "Description"), "sergeant_desc")
        self.assertEqual(s.string("sergeant_desc"), "Shouts.")
        self.assertEqual(s.problems("Ancillary sergeant"), [])
        acq = next(ln for ln in s.lines("Trigger drill") if ln.key == "AcquireAncillary")
        s.set_value("Trigger drill", acq.at, "quartermaster chance 10")
        self.assertTrue(any("which is no ancillary" in p for p in s.problems("Trigger drill")))
        plan = s.plan()
        self.assertEqual({c.rel for c in plan.changes},
                         {"data/export_descr_ancillaries.txt", "data/text/export_ancillaries.txt"})

    def test_no_file_says_so(self):
        (self.root / "data/export_descr_buildings.txt").unlink()
        with self.assertRaises(StudioError):
            self.session("buildings")


@unittest.skipIf(os.environ.get("M2EX_NO_UI"), "no Qt")
class Window(Base):
    def test_editor_window(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from twex.studio.ui.dataedit import DataEditor

        class FakeWindow:
            def __init__(self):
                self.plans = []

            def review_plan(self, plan, notes, warnings, title, on_done=None):
                self.plans.append(plan)
                save.apply(plan)
                on_done(None)

        from PySide6.QtWidgets import QWidget
        host = QWidget()
        fake = FakeWindow()
        dlg = DataEditor(host, self.doc, "units")
        dlg.window_ = fake
        dlg.select("Spear Militia")
        self.assertEqual(dlg.current, "Spear Militia")
        row = next(r for r in range(dlg.table.rowCount()) if dlg.table.item(r, 0).text() == "stat_cost")
        dlg.table.setCurrentCell(row, 1)
        self.assertEqual(len(dlg.parts_edits), 8)                     # one box per value
        dlg.parts_edits[1].setText("300")
        dlg._apply_parts()
        self.assertEqual(dlg.s.value("Spear Militia", "stat_cost"), "1, 300, 100, 40, 40, 200, 4, 50")
        self.assertEqual(dlg.problems.item(0).text(), "No problems found.")
        dlg.save()
        self.assertEqual(len(fake.plans), 1)
        self.assertFalse(dlg.s.unsaved())
        self.assertIn(b"1, 300, 100", (self.root / "data/export_descr_unit.txt").read_bytes())
        b = DataEditor(host, self.doc, "buildings")
        b.select("building barracks")
        self.assertEqual(b.levels.count(), 2)
        self.assertEqual(b.pools.rowCount(), 1)
        b.pools.item(0, 3).setText("8")                          # edit "Most"
        self.assertEqual(b.s.pools("building barracks", "muster_field")[0].maximum, "8")
        b.pool_find.setText("archer")
        self.assertTrue(b.pools.isRowHidden(0))
        b.pool_find.setText("spear")
        self.assertFalse(b.pools.isRowHidden(0))
        self.assertEqual(b.pool_count.text(), "1 of 1")
        b.pool_faction.addItem("venice", "venice")
        b.pool_faction.setCurrentIndex(b.pool_faction.findData("venice"))
        self.assertTrue(b.pools.isRowHidden(0))
        b.s._orig = (b.s.text.encode(), b.s.strings.encode())     # no unsaved-changes question on close
        t = DataEditor(host, self.doc, "traits")
        t.select("Trait GoodCommander")
        t.effects_btn.click()
        self.assertEqual(t.s.string("Fine_Commander_effects_desc"), "+1 Command")
        t.undo()
        self.assertFalse(t.s.unsaved())
        dlg.close()
        b.close()
        t.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
