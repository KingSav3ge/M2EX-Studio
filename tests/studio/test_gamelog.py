"""Reading M2EX's system.log.txt and crash reports, and finding how to start a mod."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from twex.studio.edit import gamelog as G  # noqa: E402

LOG = """09:12:43.945 [core.options] [warning] medieval2.preference.cfg: no value given: network.use_ip
09:12:44.015 [system.rpt] [info] Mod: mods/Test_Mod
09:12:47.197 [script.err] [warning] Trigger parsing warning in data/export_descr_character_traits.txt, at line 16606, column 32 :
we should only have trait(Title_Heraldry) additional affects for triggers(Clean_up01)
09:12:48.936 [script.err] [error] Script Error in data/export_descr_sounds_prebattle.txt, at line 3, column 5
Wrong faction type: 'milan'
09:12:48.936 [core.assert] [fatal] ERROR: src\\game\\sample_banks.cpp(4618)
Script Error in data/export_descr_sounds_prebattle.txt, at line 3, column 5
Wrong faction type: 'milan'
  at   src/core/system/assert.cpp (477): Core::RetailAssertLog+187
  at   src/game/sample_banks.cpp (4795): PREBATTLE_SPEECH_SAMPLE_BANK::parse_category+2E1C
09:12:53.429 [core.assert] [fatal] ERROR: src\\game\\world_map.cpp(8851)
we already have a port position in this region
  at   src/game/world_map.cpp (8853): WORLD_MAP::create_regions+1612
09:15:37.226 [core.assert] [error] DATA: src\\game\\world.cpp(1020)

we shouldn't be setting up a sub faction for a non slave faction. It will be ignored anyway.
09:17:39.194 [game.script] [error] resolveFaction: 'hre' is not a known faction
09:17:39.195 [game.script] [error] resolveFaction: 'hre' is not a known faction
09:17:40.000 [bink] [error] [data/fmv/logos.bik] Open failed: Error opening file.
09:17:41.000 [game.script] [error] resolveFaction: 'milan' is not a known faction
09:17:42.000 [system.io] [warning] mounted pack packs/data_0.pack to scope ''
09:17:43.000 [ui.sprite] [warning] Sprite definition(ui/strategy.sd:FACTION_LOGO_KIEV) cannot be resolved, defaulting to index 0
09:17:43.100 [ui.sprite] [warning] Sprite definition(ui/strategy.sd:FACTION_LOGO_WALES) cannot be resolved, defaulting to index 0
"""

REPORT = """Mon Nov  2 18:40:57 2026
Build: development x64 078b01a2c (Oct  5 2026 21:26:32)
Mod: mods/Test_Mod

Address: 00000001408427F9  0001:008417F9  C:\\Games\\M2EX.exe
Exception C0000005  EXCEPTION_ACCESS_VIOLATION

Stack
0x00000001412FCB3D  0x000000000015E410  SETTLEMENT::first_round_init+2ED  src/game/settlement.cpp(1813)
0x0000000140F2C323  0x000000000015E5A0  FACTION::init+2A3  src/game/faction.cpp(502)

Stack
0x00000001412FCB3D  0x000000000015E410  SETTLEMENT::first_round_init+2ED  src/game/settlement.cpp(1813)

Scripting
  VMs: Lua=up Squirrel=up
  Phase: CampaignStart
"""


class Log(unittest.TestCase):
    def test_summary(self):
        probs = G.summarize(G.parse(LOG), "warning")
        first = probs[0]
        self.assertEqual((first.level, first.count, first.file, first.line, first.column),
                         ("fatal", 1, "data/export_descr_sounds_prebattle.txt", 3, 5))
        self.assertIn("descr_sm_factions", first.hint)
        self.assertTrue(any(d.startswith("at src/game/sample_banks") for d in first.detail))
        msgs = {p.message: p for p in probs}
        self.assertEqual(msgs["we already have a port position in this region"].level, "fatal")
        self.assertIn("port pixels", msgs["we already have a port position in this region"].hint)
        rf = msgs["resolveFaction: 'hre' is not a known faction"]
        self.assertEqual((rf.count, rf.examples), (3, ["hre", "milan"]))
        sp = next(p for p in probs if p.message.startswith("Sprite definition"))
        self.assertEqual((sp.count, sp.examples), (2, ["FACTION_LOGO_KIEV", "FACTION_LOGO_WALES"]))
        self.assertTrue(sp.hint)
        self.assertTrue(next(p for p in probs if p.message.startswith("mounted pack")).harmless)
        self.assertIn("we shouldn't be setting up a sub faction for a non slave faction. It will be ignored anyway.",
                      msgs)
        self.assertEqual(msgs["[data/fmv/logos.bik] Open failed: Error opening file."].file, "data/fmv/logos.bik")
        trig = next(p for p in probs if "Trigger parsing" in p.message)
        self.assertEqual((trig.file, trig.line), ("data/export_descr_character_traits.txt", 16606))
        self.assertNotIn("Mod: mods/Test_Mod", msgs)                   # info lines aren't problems
        self.assertFalse(any(p.level == "warning" for p in G.summarize(G.parse(LOG), "error")))

    def test_crash(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "report-x-1-26_11_02.txt"
            p.write_text(REPORT)
            c = G.read_crash(p)
        self.assertEqual(c.mod, "mods/Test_Mod")
        self.assertEqual(c.frames[0], ("SETTLEMENT::first_round_init+2ED", "src/game/settlement.cpp(1813)"))
        self.assertEqual(len(c.frames), 2)                      # the first stack only
        text = "\n".join(G.crash_summary(c))
        self.assertIn("setting up a settlement", text)
        self.assertIn("Game phase: CampaignStart", text)

    def test_setup(self):
        with tempfile.TemporaryDirectory() as t:
            game = Path(t) / "Medieval II Total War"
            mod = game / "mods" / "Test_Mod"
            (mod / "data").mkdir(parents=True)
            (game / "M2EX.exe").write_bytes(b"")
            s = G.setup(mod)
            self.assertEqual(s.command()[1], "--features.mod=mods/Test_Mod")
            self.assertEqual(s.log, game / "system.log.txt")
            (mod / "test.cfg").write_text("[features]\nmod = mods/Test_Mod\n\n[log]\nto = mods/Test_Mod/run.log\n")
            s = G.setup(mod)
            self.assertEqual(s.command()[1], "@mods\\Test_Mod\\test.cfg")
            self.assertEqual(s.log, game / "mods/Test_Mod/run.log")
            (mod / "data/descr_x.txt").write_text("a\n")
            self.assertEqual(G.mod_file(mod, "data/DESCR_X.txt"), mod / "data/descr_x.txt")
            rep = game / "reports"
            rep.mkdir()
            (rep / "report-a.txt").write_text(REPORT)
            self.assertEqual(G.newest_report(s).name, "report-a.txt")
            self.assertIsNone(G.newest_report(s, since=4e9))
            self.assertEqual(G.setup(Path(t) / "elsewhere").exe, None)


if __name__ == "__main__":
    unittest.main()
