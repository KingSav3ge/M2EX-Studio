"""twex mod-diff: what changed between two snapshots of a mod."""
from pathlib import Path
import shutil
import tempfile
import unittest

from twex import actions, readable

from . import fixtures_full as ff

EDU = "data/export_descr_unit.txt"
STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
REGIONS = "data/world/maps/base/descr_regions.txt"


class ModDiff(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        self.old = ff.make_m2ex_mod(tmp / "old")
        self.new = tmp / "new"
        shutil.copytree(self.old, self.new)

    def test_same_mod_has_nothing(self):
        d = actions.mod_diff(self.old, self.new)
        self.assertEqual(d["summary"], ["Nothing differs in what TWEX compares."])
        self.assertEqual(d["problems"], [])
        self.assertGreater(d["units"]["counts"]["same"], 0)

    def test_each_kind_of_change(self):
        ff.edit(self.new / EDU, "ownership        england\r\n", "ownership        england, france\r\n")
        ff.edit(self.new / STRAT, "denari\t8000", "denari\t9000")
        ff.edit(self.new / STRAT, "level large_town", "level city")
        ff.edit(self.new / STRAT, "Rebel Two", "Rebel Three")
        ff.edit(self.new / REGIONS, "Gammatown", "Gammaburg")
        (self.new / "data" / "extra.txt").write_text("x")
        (self.new / ".twex").mkdir()
        (self.new / ".twex" / "ignored.txt").write_text("x")
        d = actions.mod_diff(self.old, self.new)
        self.assertEqual(d["files"]["added"], ["data/extra.txt"])
        self.assertEqual(set(d["files"]["changed"]), {EDU, STRAT, REGIONS})
        unit = d["units"]["changed"][0]
        self.assertEqual(unit["fields"]["owners"]["now"], ["england", "france"])
        fr = next(c for c in d["factions"]["changed"] if c["name"] == "france")
        self.assertEqual(fr["fields"]["denari"], {"was": 8000, "now": 9000})
        alpha = next(c for c in d["settlements"]["changed"] if c["name"] == "Alpha_Province")
        self.assertEqual(alpha["fields"]["level"], {"was": "large_town", "now": "city"})
        self.assertEqual(d["regions"]["changed"][0]["fields"]["settlement"], {"was": "Gammatown", "now": "Gammaburg"})
        self.assertEqual(d["characters"]["added"], ["slave: Rebel Three"])
        self.assertEqual(d["characters"]["removed"], ["slave: Rebel Two"])
        text = readable.render(d)
        self.assertIn("denari: 8000 -> 9000", text)
        self.assertIn("+ slave: Rebel Three", text)

    def test_a_removed_unit(self):
        text = (self.new / EDU).read_bytes().decode("cp1252")
        start = text.index("type             Sergeant Spearmen")
        nxt = text.find("type ", start + 10)
        (self.new / EDU).write_bytes((text[:start] + (text[nxt:] if nxt > 0 else "")).encode("cp1252"))
        d = actions.mod_diff(self.old, self.new)
        self.assertEqual(d["units"]["removed"], ["sergeant spearmen"])


if __name__ == "__main__":
    unittest.main()
