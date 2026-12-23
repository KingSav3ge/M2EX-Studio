"""Triage names the file and line behind an 'Unrecognised font type' crash.

From a tester's report: after an agent session the game stopped at start-up
with a fatal assert in the font manager, and nothing told them which file
held the unknown type."""
from pathlib import Path
import tempfile
import unittest

from twit import actions, gamelog
from tests import fixtures_full as ff

LOG = r"""17:56:57.711 [core.assert] [fatal] ERROR: src\game\UI\ui_font_manager.cpp(581)
Unrecognised font type: map_names_fallback
  at   src/core/system/assert.cpp (477): Core::RetailAssertLog+187
  at   src/game/ui/ui_font_manager.cpp (582): UI::UI_FONT_MANAGER::font_type_from_string+28C
  at   src/game/ui/ui_font_manager.cpp (592): UI::UI_FONT_MANAGER::open+291
  at   src/game/romans.cpp (958): WinMainInner+840
"""


class UnknownFontType(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")
        self.log = self.tmp / "system.log.txt"
        self.log.write_text(LOG)

    def test_the_log_gets_a_hint(self):
        p = gamelog.report(self.log)["problems"][0]
        self.assertEqual(p["level"], "fatal")
        self.assertEqual(p["message"], "Unrecognised font type: map_names_fallback")
        self.assertIn("descr_font_db", p["hint"])

    def test_triage_finds_the_line(self):
        (self.m2 / "data" / "descr_font_db.txt").write_text("normal_font\nmap_names_fallback\nmap_names_fallback_2\n")
        rep = actions.triage(self.m2, log=self.log)
        u = rep["unknown_names"]
        self.assertEqual([(x["what"], x["name"]) for x in u], [("font type", "map_names_fallback")])
        self.assertEqual([(h["file"], h["line"]) for h in u[0]["in_mod"]], [("data/descr_font_db.txt", 2)])
        self.assertIsNone(u[0]["in_base"])
        self.assertTrue(rep["do_first"][0].startswith("The game stopped on an unknown font type 'map_names_fallback'"))
        self.assertIn("data/descr_font_db.txt:2", rep["do_first"][0])
        self.assertNotIn("base game", rep["do_first"][0])          # no base data given: nothing said about it

    def test_with_base_data_it_says_whether_the_game_has_it(self):
        (self.m2 / "data" / "descr_font_db.txt").write_text("map_names_fallback\n")
        base = self.tmp / "game" / "data"
        base.mkdir(parents=True)
        (base / "descr_font_db.txt").write_text("normal_font\n")
        u = actions.triage(self.m2, base_data=self.tmp / "game", log=self.log)["unknown_names"][0]
        self.assertIs(u["in_base"], False)
        self.assertIn("The base game's files don't have it.",
                      actions.triage(self.m2, base_data=self.tmp / "game", log=self.log)["do_first"][0])
        self.assertEqual(len(u["in_mod"]), 1)


if __name__ == "__main__":
    unittest.main()
