"""A unit named with other capitals than export_descr_unit.txt gives it.

From a tester's report ("it's there, not sure why it's giving an error"): twit
check called this fatal for the campaign start and buildings, while M2EX
Studio's checks (run on real mods) and twit's own mercenary and rebel checks
let it pass. How the engine treats it isn't confirmed, so every check now
gives the same warning, and a name missing under any spelling stays fatal."""
from pathlib import Path
import tempfile
import unittest

from twit import actions

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


class UnitCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.m2 = ff.make_m2ex_mod(Path(self._tmp.name) / "m2")

    def findings(self):
        return actions.check(self.m2, limit=0)["findings"]

    def test_campaign_start(self):
        ff.edit(self.m2 / STRAT, "Feudal Knights", "feudal knights")
        got = [f for f in self.findings() if f["code"].startswith("strat.unit_")]
        self.assertEqual([(f["code"], f["severity"]) for f in got], [("strat.unit_case", "warning")])
        self.assertIn("spells 'Feudal Knights'", got[0]["message"])

    def test_buildings(self):
        ff.edit(self.m2 / "data/export_descr_buildings.txt", 'recruit_pool "Peasants"', 'recruit_pool "PEASANTS"')
        codes = {f["code"]: f["severity"] for f in self.findings()}
        self.assertEqual(codes.get("buildings.unit_case"), "warning")
        self.assertNotIn("buildings.unit_unknown", codes)

    def test_a_missing_unit_is_still_fatal(self):
        ff.edit(self.m2 / STRAT, "Feudal Knights", "Feudal Knightz")
        codes = {f["code"]: f["severity"] for f in self.findings()}
        self.assertEqual(codes.get("strat.unit_unknown"), "fatal")
        self.assertNotIn("strat.unit_case", codes)


if __name__ == "__main__":
    unittest.main()
