"""Check map rules and their fixes, each fault planted in the test map."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import A_RGB, B_RGB, SEA_RGB, make_mod  # noqa: E402
from twex.studio.check import fixes, rules  # noqa: E402
from twex.studio.edit import paint, save, shapes  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc  # noqa: E402
from twex.studio.game import vocab  # noqa: E402
from twex.studio.game.strat import lint  # noqa: E402
from twex.studio.formats.text import TextDoc  # noqa: E402


def t(*pairs):
    return np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.doc = MapDoc(make_mod(Path(self.tmp.name)))

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self, *only):
        return {f.rule for f in rules.run(self.doc, only or None).findings}

    def test_clean_map_has_no_faults(self):
        rep = rules.run(self.doc)
        self.assertEqual(rep.failed, {})
        self.assertEqual([f for f in rep.findings if f.severity != "note"], [])

    def test_markers(self):
        d = self.doc
        paint._write(d, "regions", *t((3, 3)), A_RGB)                  # A loses its settlement
        paint._write(d, "regions", *t((20, 5), (22, 5)), (0, 0, 0))    # B gets two more
        paint._write(d, "regions", *t((5, 20)), (0, 0, 0))             # a settlement in the sea
        got = self.codes()
        self.assertTrue({"marker.no_settlement", "marker.extra", "marker.orphan"} <= got)

    def test_colours_and_records(self):
        d = self.doc
        paint._write(d, "regions", *t((10, 10)), (9, 9, 9))            # undeclared, on land
        paint._write(d, "ground_types", *t((1, 1)), (1, 2, 3))
        paint._write(d, "features", *t((2, 2)), (1, 1, 1))
        with d.edit_text("regions"):
            d.regions_file.set_field("A_Province", "religions", [("catholic", 90)])
            d.regions_file.set_field("B_Province", "rgb", A_RGB)
        got = self.codes()
        self.assertTrue({"region.undeclared", "ground.unknown", "feature.unknown",
                         "region.record", "region.duplicate_colour"} <= got)

    def test_rivers(self):
        d = self.doc
        river = vocab.FEATURE["river"].rgb
        paint._write(d, "features", *t((5, 5), (6, 6), (10, 2)), river)
        paint._write(d, "features", *t((20, 2), (21, 2), (20, 3), (21, 3)), river)   # a loop
        got = self.codes()
        self.assertTrue({"river.diagonal", "river.isolated", "river.rejoin", "river.no_source"} <= got)

    def test_black_heights_and_fix(self):
        d = self.doc
        paint._write(d, "heights", *t((4, 4), (5, 4)), (0, 0, 0))
        self.assertIn("height.ambiguous", self.codes("height.ambiguous"))
        self.assertTrue(d.water[4, 4])
        self.assertEqual(fixes.FIXES["heights_black"].count(d), 2)
        fixes.apply(d, "heights_black")
        self.assertFalse(d.water[4, 4])
        self.assertNotIn("height.ambiguous", self.codes("height.ambiguous"))

    def test_ford_in_sea_and_fix(self):
        d = self.doc
        paint._write(d, "features", *t((10, 20)), vocab.FEATURE["river_crossing"].rgb)
        self.assertFalse(d.water[20, 10])            # a crossing is never water...
        self.assertIn("feature.ford_in_sea", self.codes("feature.ford_in_sea"))
        fixes.apply(d, "ford_none")
        self.assertTrue(d.water[20, 10])             # ...so removing it makes it sea again

    def test_uneven_crossing_and_fix(self):
        d = self.doc
        paint.heights(d, shapes.rect((6, 4), (14, 12), 32, 24), "set", level=200)
        paint.heights(d, t((10, 8)), "set", level=40)
        paint._write(d, "features", *t((10, 8)), vocab.FEATURE["river_crossing"].rgb)
        self.assertIn("feature.crossing_uneven", self.codes("feature.crossing_uneven"))
        fixes.apply(d, "crossing_smooth")
        self.assertNotIn("feature.crossing_uneven", self.codes("feature.crossing_uneven"))
        self.assertEqual(paint.height_at(d, 10, 8), 40)            # the crossing stays put

    def test_objects_and_fix(self):
        d = self.doc
        with d.edit_text("strat"):
            obj = d.strat.objects[0]
            d.strat.move_object(obj, 5, 2)                         # game y 2 = image row 21: sea
        self.assertIn("strat.object_position", self.codes("strat.object_position"))
        fixes.apply(d, "object_position")
        o = d.strat.objects[0]
        x, y = d.image_xy(o.x, o.y)
        self.assertFalse(d.water[y, x])
        self.assertEqual(len(d.undo_steps), 2)
        d.undo()
        d.undo()
        self.assertTrue(save.plan(d).empty())

    def test_strat_rules(self):
        d = self.doc
        with d.edit_text("strat"):
            d.strat.remove_settlement("B_Province")
            d.strat.doc.append(["faction_standings slave 0.0 , slave", "faction late, smith"])
            d.strat.parse()
        got = self.codes()
        self.assertIn("strat.region_unowned", got)
        self.assertIn("strat.faction_after_diplomacy", got)

    def test_lint(self):
        doc = TextDoc.decode(b"campaign x\r\nplayable\r\n\tslave\r\nend\r\nfaction slave, smith\r\n"
                             b"character\tBob, general, male, x 1, y 2\r\narmy\r\n"
                             b"unit\t\tPeasants\t\texp 1 rmour 0 weapon_lv\r\n"
                             b"settlement qwerty\r\n{\r\n\tlevel town\r\n}\r\nbogus_word 3\r\n"
                             b"script\r\ncampaign_script.txt\r\n")
        msgs = [m for _, m in lint(doc)]
        self.assertIn("character has no age", msgs)
        self.assertIn("'rmour' should be `armour`", msgs)
        self.assertIn("'weapon_lv' should be `weapon_lvl`", msgs)
        self.assertTrue(any("qwerty" in m for m in msgs))
        self.assertTrue(any("bogus_word" in m for m in msgs))
        self.assertFalse(any("campaign_script" in m or "slave" in m for m in msgs))


if __name__ == "__main__":
    unittest.main()
