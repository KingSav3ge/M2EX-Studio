"""The fixes added for Check map's other findings (edit/repair_more.py)."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import make_mod  # noqa: E402
from twex.studio.check import fixes, rules  # noqa: E402
from twex.studio.edit import paint, save  # noqa: E402
from twex.studio.edit.mapdoc import MapDoc  # noqa: E402
from twex.studio.game import vocab  # noqa: E402

REGIONS = "data/world/maps/base/descr_regions.txt"
STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
NEW = ("climate_nearest", "marker_orphan", "port_coast", "region_values", "character_on_map",
       "port_building_drop", "names_add")


class MoreFixes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, rel, old, new):
        p = self.root / rel
        text = p.read_bytes()
        assert old.encode() in text, old
        p.write_bytes(text.replace(old.encode(), new.encode(), 1))

    def findings(self, doc, code):
        return [f for f in rules.run(doc).findings if f.rule == code]

    def fix(self, doc, code, finding):
        """The finding is there and names the fix; the fix clears it and is one undo step."""
        got = self.findings(doc, finding)
        self.assertTrue(got, finding)
        self.assertTrue(all(f.fix == code for f in got), [f.fix for f in got])
        self.assertGreater(fixes.FIXES[code].count(doc), 0)
        msg = fixes.apply(doc, code)
        self.assertEqual(fixes.FIXES[code].count(doc), 0, msg)
        self.assertEqual(self.findings(doc, finding), [], msg)
        return msg

    def test_a_clean_map_needs_none(self):
        d = MapDoc(self.root)
        for code in NEW:
            self.assertEqual(fixes.FIXES[code].count(d), 0, code)

    def test_religions_resources_and_farming(self):
        self.edit(REGIONS, "\tgold\r\n\t5\r\n\t4\r\n\treligions { catholic 100 orthodox 0 }",
                  "\tgold, gold\r\n\t5\r\n\t-2\r\n\treligions { catholic 30 orthodox 30 }")
        d = MapDoc(self.root)
        self.fix(d, "region_values", "region.record")
        a = d.regions_file.get("A_Province")
        self.assertEqual(a.religions, [("catholic", 50), ("orthodox", 50)])
        self.assertEqual(a.resources, ["gold"])
        self.assertEqual(a.farming, 0)
        lines = save.plan(d).changes[0]
        self.assertEqual(lines.rel, REGIONS)
        d.undo()
        self.assertEqual(d.regions_file.get("A_Province").religions, [("catholic", 30), ("orthodox", 30)])

    def test_a_character_off_the_map(self):
        self.edit(STRAT, "x 4, y 20", "x 40, y 99")
        d = MapDoc(self.root)
        self.fix(d, "character_on_map", "strat.character_position")
        c = d.strat.characters()[0]
        x, y = d.image_xy(c.x, c.y)
        self.assertTrue(d.on_map(x, y) and not d.water[y, x])

    def test_an_object_off_the_map(self):
        self.edit(STRAT, "resource gold, 5, 20", "resource gold, 50, 20")
        d = MapDoc(self.root)
        self.fix(d, "object_position", "strat.object_position")

    def test_an_orphan_marker(self):
        d = MapDoc(self.root)
        # a settlement pixel out at sea: no province is beside it
        paint._write(d, "regions", np.array([5]), np.array([20]), vocab.SETTLEMENT_RGB)
        self.fix(d, "marker_orphan", "marker.orphan")
        self.assertEqual(int(d.keys[20, 5]), d.sea_key())

    def test_an_inland_port_moves_to_the_coast(self):
        d = MapDoc(self.root)
        sea_row = d.height * 2 // 3
        # the heights make the sea tile below B's port land, so the port faces no water
        paint._write(d, "heights", np.array([28]), np.array([sea_row]), (70, 70, 70))
        got = {f.rule: f.fix for f in rules.run(d).findings if f.rule in ("port.inland", "marker.orphan")}
        self.assertEqual(got, {"port.inland": "port_coast", "marker.orphan": "port_coast"})
        self.assertEqual(fixes.FIXES["marker_orphan"].count(d), 0)          # the port is port_coast's
        fixes.apply(d, "port_coast")
        self.assertEqual(self.findings(d, "port.inland") + self.findings(d, "marker.orphan"), [])
        ports = [m for m in d.markers() if m.kind == "port"]
        self.assertEqual(len(ports), 1)
        p = ports[0]
        self.assertEqual(p.region, "B_Province")
        self.assertNotEqual((p.x, p.y), (28, sea_row - 1))
        self.assertTrue(any(d.water[p.y + dy, p.x + dx] for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1))))

    def test_a_port_building_with_no_port(self):
        self.edit(STRAT, "\tfaction_creator slave\r\n}", "\tfaction_creator slave\r\n\tbuilding\r\n\t{\r\n"
                  "\t\ttype port port\r\n\t}\r\n}")                        # A has no port pixel
        d = MapDoc(self.root)
        self.fix(d, "port_building_drop", "strat.port_building")
        self.assertNotIn("type port port", "\n".join(d.strat.doc.lines))
        self.assertEqual(d.strat.settlement("A_Province").buildings, [])

    def test_missing_names(self):
        self.edit(REGIONS, "B_Province\r\n\tBtown", "B_Province\r\n\tBurgh")
        d = MapDoc(self.root)
        self.fix(d, "names_add", "loc.missing")
        self.assertEqual(d.names.get("Burgh"), "Burgh")
        self.assertIn("Burgh", d.lookup)

    def test_undeclared_climates(self):
        data = self.root / "data"
        (data / "descr_climates.txt").write_bytes(
            b"climates\r\n{\r\n\tmediterranean\r\n}\r\nclimate mediterranean\r\n{\r\n\tcolour 200 100 50\r\n}\r\n")
        d = MapDoc(self.root)
        if not d.climates or d.climates[0].rgb is None:
            self.skipTest("this descr_climates layout isn't read")
        paint._write(d, "climates", np.array([5]), np.array([5]), (201, 99, 52))
        self.fix(d, "climate_nearest", "climate.unknown")

    def test_fix_all_mends_several_kinds_in_one_step(self):
        self.edit(REGIONS, "\treligions { catholic 100 orthodox 0 }", "\treligions { catholic 60 orthodox 0 }")
        self.edit(STRAT, "x 4, y 20", "x 40, y 99")
        self.edit(REGIONS, "B_Province\r\n\tBtown", "B_Province\r\n\tBurgh")
        d = MapDoc(self.root)
        paint._write(d, "regions", np.array([5]), np.array([20]), vocab.SETTLEMENT_RGB)
        before = len(d.undo_steps)
        msg = fixes.apply(d, fixes.ALL)
        self.assertEqual(len(d.undo_steps), before + 1)
        for code in ("region_values", "character_on_map", "names_add", "marker_orphan"):
            self.assertEqual(fixes.FIXES[code].count(d), 0, code)
        self.assertIn("Fixed, as one undo step", msg)
        fatal = [f for f in rules.run(d).findings if f.severity == "fatal"]
        self.assertEqual(fatal, [])
        self.assertEqual(fixes.apply(d, fixes.ALL), "None of the automatic fixes has anything to do.")


if __name__ == "__main__":
    unittest.main()
