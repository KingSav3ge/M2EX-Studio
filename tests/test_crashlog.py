"""A mod started from TWIT that fails leaves one Markdown file with every log about it.

Asked for after the first outside test: the log, crash report, dump and .cfg
were spread over the game folder, and a tester couldn't send them easily."""
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
import unittest

from twit import actions, crashlog, gamelog

from . import fixtures_full as ff

LOG = r"""17:56:57.711 [core.assert] [fatal] ERROR: src\game\UI\ui_font_manager.cpp(581)
Unrecognised font type: map_names_fallback
  at   src/game/romans.cpp (958): WinMainInner+840
"""
REPORT = "Crash report\nException: EXCEPTION_ACCESS_VIOLATION\nThe game was loading the interface fonts.\n"


def stand_in_game(game: Path, crash: bool, report: bool = True) -> None:
    """An M2EX.exe that writes what the real one would, and exits."""
    exe = game / "M2EX.exe"
    body = (f"from pathlib import Path\nimport sys\nhere = Path(sys.argv[0]).resolve().parent\n"
            f"(here / 'system.log.txt').write_text({(LOG if crash else '17:00:00.000 [game] [info] fine' + chr(10))!r})\n")
    if crash and not report:
        body += "sys.exit(3)\n"
    elif crash:
        body += (f"(here / 'reports').mkdir(exist_ok=True)\n"
                 f"(here / 'reports' / 'report-1.txt').write_text({REPORT!r})\nsys.exit(3)\n")
    exe.write_text(f"#!{sys.executable}\n" + body)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)


@unittest.skipIf(sys.platform == "win32", "the stand-in game is a script")
class CrashFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = Path(self._tmp.name)
        self.game = tmp / "game"
        (self.game / "mods").mkdir(parents=True)
        self.mod = ff.make_m2ex_mod(self.game / "mods" / "mymod")
        (self.mod / "mymod.cfg").write_text("[features]\nmod = mods/mymod\n")
        self.desk = tmp / "desk"
        os.environ[crashlog.CRASH_DIR_ENV] = str(self.desk)
        self.addCleanup(os.environ.pop, crashlog.CRASH_DIR_ENV, None)
        os.environ["TWIT_HOME"] = str(tmp / "twit-home")
        self.addCleanup(os.environ.pop, "TWIT_HOME", None)

    def test_a_crash_leaves_one_file_with_everything(self):
        stand_in_game(self.game, crash=True)
        (self.mod / "data" / "descr_font_db.txt").write_text("map_names_fallback\n")
        got = actions.game_watch(self.mod)
        self.assertTrue(got["failed"])
        self.assertEqual(got["exit_code"], 3)
        path = Path(got["crash_file"])
        self.assertEqual(path.parent, self.desk)
        self.assertTrue(path.name.startswith("TWIT crash - mymod - ") and path.suffix == ".md")
        text = path.read_text(encoding="utf-8")
        for part in ("exit code 3", "it wrote a crash report", "fatal error", "## What to do first",
                     "The game stopped on an unknown font type 'map_names_fallback'",   # triage's reading
                     "EXCEPTION_ACCESS_VIOLATION",                                       # the crash report
                     "mod = mods/mymod",                                                 # the .cfg
                     "Unrecognised font type: map_names_fallback"):                      # the log itself
            self.assertIn(part, text)

    def test_a_normal_close_leaves_nothing(self):
        stand_in_game(self.game, crash=False)
        got = actions.game_watch(self.mod)
        self.assertFalse(got["failed"])
        self.assertIsNone(got["crash_file"])
        self.assertFalse(self.desk.exists())

    def test_old_reports_dont_count(self):
        stand_in_game(self.game, crash=False)
        (self.game / "reports").mkdir()
        old = self.game / "reports" / "report-0.txt"
        old.write_text(REPORT)
        os.utime(old, (time.time() - 3600, time.time() - 3600))
        self.assertFalse(actions.game_watch(self.mod)["failed"])

    def test_an_old_crash_report_isnt_read_as_this_starts(self):
        """On Windows the triage quoted a crash report from days before the start."""
        stand_in_game(self.game, crash=True, report=False)
        (self.game / "reports").mkdir()
        old = self.game / "reports" / "report-0.txt"
        old.write_text("Crash report\nException: OLD_CRASH_FROM_LAST_WEEK\n")
        os.utime(old, (time.time() - 3600, time.time() - 3600))
        got = actions.game_watch(self.mod)
        self.assertTrue(got["failed"])
        text = Path(got["crash_file"]).read_text(encoding="utf-8")
        self.assertNotIn("OLD_CRASH_FROM_LAST_WEEK", text)
        self.assertNotIn("crashed last time", text)
        self.assertIn("The game wrote no crash report for this start.", text)

    def test_the_last_log_is_kept_before_the_game_rewrites_it(self):
        stand_in_game(self.game, crash=True)
        log = self.game / "system.log.txt"
        log.write_text("17:00:00.000 [game] [info] the session before this one\n")
        os.utime(log, (time.time() - 3600, time.time() - 3600))
        got = actions.game_watch(self.mod)
        kept = Path(got["previous_log"])
        self.assertEqual(kept.parent, gamelog.logs_dir("m2ex"))
        self.assertIn("the session before this one", kept.read_text())
        self.assertNotIn("the session before this one", log.read_text())     # the game rewrote it
        self.assertIn(f"| Previous log | `{kept}`", Path(got["crash_file"]).read_text(encoding="utf-8"))

    def test_only_the_newest_logs_are_kept(self):
        s = gamelog.setup(self.mod, self.game)
        log = self.game / "system.log.txt"
        for i in range(gamelog.KEEP_LOGS + 3):
            log.write_text(f"log {i}\n")
            os.utime(log, (1_700_000_000 + i, 1_700_000_000 + i))
            gamelog.keep_previous_log(s)
        kept = sorted(gamelog.logs_dir("m2ex").glob("system.log.*.txt"))
        self.assertEqual(len(kept), gamelog.KEEP_LOGS)
        self.assertEqual(kept[-1].read_text(), f"log {gamelog.KEEP_LOGS + 2}\n")

    def test_the_times_are_the_games_own(self):
        stand_in_game(self.game, crash=True)
        before = time.time()
        got = actions.game_watch(self.mod)
        text = Path(got["crash_file"]).read_text(encoding="utf-8")
        started = next(l for l in text.splitlines() if l.startswith("| Started |"))
        self.assertGreaterEqual(time.mktime(time.strptime(started.split("|")[2].strip(), "%Y-%m-%d %H:%M:%S")),
                                int(before))
        self.assertNotIn("when this file was written", text)

    def test_play_hands_the_game_to_a_watcher_that_outlives_it(self):
        stand_in_game(self.game, crash=True)
        out = actions.play(self.mod, start=True)
        self.assertTrue(out["started"])
        self.assertEqual(out["crash_file_folder"], str(self.desk))
        for _ in range(150):                                  # the watcher runs on its own
            got = list(self.desk.glob("TWIT crash - mymod - *.md")) if self.desk.is_dir() else []
            if got:
                break
            time.sleep(0.2)
        self.assertEqual(len(got), 1)

    def test_a_code_fence_in_a_log_cant_end_the_block(self):
        self.assertTrue(crashlog._fence("a\n```\nb").startswith("````\n"))

    def test_the_watcher_command(self):
        cmd = crashlog.watcher_command(self.mod, "C:/Games/M2", "m2ex")
        self.assertEqual(cmd[1:], ["-m", "twit", "game-watch", str(self.mod), "--base-data", "C:/Games/M2",
                                   "--game", "m2ex"])

    def test_failure_reasons(self):
        s = gamelog.setup(self.mod, self.game)
        self.assertEqual(crashlog.failure(s, time.time(), 0), [])
        self.assertIn("0xC0000005", crashlog.failure(s, time.time(), -1073741819)[0])


if __name__ == "__main__":
    unittest.main()
