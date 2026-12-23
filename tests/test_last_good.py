"""The last good start: a snapshot kept when the game reaches the campaign map, used by triage and mod-diff."""
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

from twit import actions, crashlog, goodcopy

from . import fixtures_full as ff

STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
CAMPAIGN_LOG = "17:00:00.000 [system.rpt] [info] phase DataBuild -> CampaignStart\n"


def stand_in_game(game: Path, log: str, code: int = 0) -> None:
    exe = game / "M2EX.exe"
    exe.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport sys\n"
                   f"(Path(sys.argv[0]).resolve().parent / 'system.log.txt').write_text({log!r})\nsys.exit({code})\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)


class Snapshot(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.game = self.tmp / "game"
        (self.game / "mods").mkdir(parents=True)
        self.mod = ff.make_m2ex_mod(self.game / "mods" / "mymod")
        os.environ[crashlog.CRASH_DIR_ENV] = str(self.tmp / "desk")
        self.addCleanup(os.environ.pop, crashlog.CRASH_DIR_ENV, None)

    def test_take_keeps_text_and_lists_the_rest(self):
        (self.mod / "data" / "textures").mkdir()
        (self.mod / "data" / "textures" / "big.dds").write_bytes(b"DDS " + bytes(1000))
        rec = goodcopy.take(self.mod)
        snap = goodcopy.folder(self.mod)
        self.assertTrue((snap / STRAT).is_file())
        self.assertTrue((snap / "data/world/maps/base/map_regions.tga").is_file())     # the map checks read it
        self.assertFalse((snap / "data/textures/big.dds").exists())
        self.assertIn("data/textures/big.dds", rec["files"])
        again = goodcopy.take(self.mod)
        self.assertEqual(again["counts"]["copied_now"], 0)                            # nothing changed since
        self.assertEqual(actions.last_good(self.mod)["time"], again["time"])

    def test_mod_diff_and_triage_use_it(self):
        self.assertIsNone(actions.last_good(self.mod)["last_good"])
        with self.assertRaises(ValueError):
            actions.mod_diff(self.mod)
        # the known-good version already has a fatal finding
        ff.edit(self.mod / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        actions.last_good(self.mod, take=True)
        ff.edit(self.mod / STRAT, "denari\t8000", "denari\t9000")
        (self.mod / "data" / "textures").mkdir()
        (self.mod / "data" / "textures" / "new.dds").write_bytes(b"DDS ")
        d = actions.mod_diff(self.mod)
        self.assertEqual(d["files"]["changed"], [STRAT])
        self.assertEqual(d["files"]["added"], ["data/textures/new.dds"])
        fr = next(c for c in d["factions"]["changed"] if c["name"] == "france")
        self.assertEqual(fr["fields"]["denari"], {"was": 8000, "now": 9000})
        tri = actions.triage(self.mod)
        self.assertIn("the last good start", tri["check"]["baseline"]["from"])
        self.assertEqual(tri["check"]["baseline"]["new"]["fatal"], 0)
        self.assertTrue(any("also in the baseline" in t for t in tri["do_first"]))
        self.assertNotIn("baseline", actions.triage(self.mod, baseline="none")["check"])

    @unittest.skipIf(sys.platform == "win32", "the stand-in game is a script")
    def test_a_start_that_reaches_the_campaign_is_kept(self):
        stand_in_game(self.game, CAMPAIGN_LOG)
        got = actions.game_watch(self.mod)
        self.assertFalse(got["failed"])
        self.assertTrue(got["last_good"])
        self.assertEqual(goodcopy.info(self.mod)["why"], "the game reached the campaign map")

    @unittest.skipIf(sys.platform == "win32", "the stand-in game is a script")
    def test_a_start_that_stops_at_the_menu_is_not(self):
        stand_in_game(self.game, "17:00:00.000 [game] [info] phase ProcessInit -> DataBuild\n", code=0)
        got = actions.game_watch(self.mod)
        self.assertIsNone(got["last_good"])
        self.assertIsNone(goodcopy.info(self.mod))

    @unittest.skipIf(sys.platform == "win32", "the stand-in game is a script")
    def test_a_crash_after_the_campaign_started_still_counts_as_started(self):
        stand_in_game(self.game, CAMPAIGN_LOG, code=3)
        got = actions.game_watch(self.mod)
        self.assertTrue(got["failed"])
        self.assertTrue(got["last_good"])


if __name__ == "__main__":
    unittest.main()
