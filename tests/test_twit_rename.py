"""TWIT was called TWEX up to 1.3.3: what people have from then still works."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from twit import actions, goodcopy, paths, runlog, save
from twit.ai import cai, manage
from twit.anim import bridge
from twit.release import api as release

try:
    from PySide6.QtCore import QSettings
except ImportError:
    QSettings = None

ROOT = Path(__file__).resolve().parents[1]


class Rename(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("TWIT_", "TWEX_"))}
        clean.update(APPDATA=str(self.tmp), XDG_CONFIG_HOME=str(self.tmp))
        env = mock.patch.dict(os.environ, clean, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def write(self, rel, text="x"):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def test_old_environment_names_answer(self):
        os.environ["TWEX_CONFIG"] = str(self.tmp / "old")
        os.environ["TWEX_RUN_LOG"] = "0"
        self.assertEqual(paths.config_dir(), self.tmp / "old")
        self.assertFalse(runlog.enabled())
        os.environ["TWIT_CONFIG"] = str(self.tmp / "new")
        os.environ["TWIT_RUN_LOG"] = "1"
        self.assertEqual(paths.config_dir(), self.tmp / "new")
        self.assertTrue(runlog.enabled())

    def test_the_old_settings_folder_is_copied_once_and_left_alone(self):
        self.write("TWEX/map-editor.json", "mine")
        self.write("TWEX/plugins/a/plugin.json")
        self.write("TWEX/plugins/a/logs/kept.txt")
        self.write("TWEX/pack-cache/big")
        got = paths.config_dir()
        self.assertEqual(got, self.tmp / "TWIT")
        self.assertEqual((got / "map-editor.json").read_text("utf-8"), "mine")
        self.assertTrue((got / "plugins/a/logs/kept.txt").is_file())
        self.assertFalse((got / "pack-cache").exists())
        self.assertTrue((self.tmp / "TWEX/pack-cache/big").is_file())
        self.write("TWEX/map-editor.json", "changed by TWEX 2.0")
        self.assertEqual((paths.config_dir() / "map-editor.json").read_text("utf-8"), "mine")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["TWEX", "TWIT"])

    def test_without_an_old_folder_nothing_is_made(self):
        self.assertEqual(paths.config_dir(), self.tmp / "TWIT")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_saves_stay_in_the_twex_folder(self):
        mod = self.tmp / "mod"
        f = self.write("mod/data/a.txt", "before")
        save.apply(save.plan_files(mod, {"data/a.txt": b"after"}, "edit"))
        self.assertEqual([p.name for p in mod.iterdir() if p.name != "data"], [".twex"])
        save.undo_save(mod, save.history(mod)[0]["id"])
        self.assertEqual(f.read_text("utf-8"), "before")

    def test_old_files_are_read(self):
        profile = self.write("p.json", json.dumps({"format": "twex.cai-profile/1", "name": "n"}))
        self.assertEqual(manage.read_profile(profile)["format"], manage.CAI_FORMAT)
        self.write("mod/" + goodcopy.MANIFEST, json.dumps({"format": "twex.last-good/1"}))
        self.assertTrue(goodcopy.is_snapshot(self.tmp / "mod"))
        clip = self.write("c.twexanim.json", json.dumps({"format": "twex-anim", "version": 1}))
        self.assertEqual(bridge.read_json(clip)["version"], 1)

    def test_an_old_manifest_verifies(self):
        self.write("mod/data/a.txt")
        release.release_manifest(self.tmp / "mod", do_save=True)
        (self.tmp / "mod/twit-manifest.json").rename(self.tmp / "mod/twex-manifest.json")
        got = release.release_verify(self.tmp / "mod")
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["extra"], [])

    def test_an_old_target_rule_is_replaced(self):
        kind = next(iter(cai.TARGET_RULES))
        lab = {}
        op = {"faction": "france", "stance": kind}
        cai._target_rule(lab, op)
        which = cai.TARGET_RULES[kind][0]
        lab[which][0]["note"] = lab[which][0]["note"].replace("TWIT", "TWEX")
        cai._target_rule(lab, op)
        self.assertEqual(len(lab[which]), 1)

    def test_an_old_run_log_book_is_read(self):
        p = self.write("b.json", json.dumps({"issues": {"k": {"status": "cleared_by_twex"}},
                                             "totals": {"solved": 1, "cleared_by_twex": 2}}))
        book = runlog._book(p)
        self.assertEqual((book["totals"]["cleared_by_twit"], book["issues"]["k"]["status"]), (2, "cleared_by_twit"))

    def test_old_agents_in_a_project_are_named(self):
        self.write("proj/.claude/agents/twex-modder.md")
        got = actions.agents_install(self.tmp / "proj", ["twit-validator"])
        self.assertIn("called TWEX", json.dumps(got))

    @unittest.skipUnless(QSettings, "PySide6 isn't installed")
    def test_the_windows_settings_come_over(self):
        from twit.gui import window
        ini = self.tmp / "ini"
        fake = lambda org, app: QSettings(str(ini / f"{app}.ini"), QSettings.IniFormat)
        old = fake("", "TWEX")
        old.setValue("mod", "C:/mods/m")
        old.sync()
        with mock.patch.object(window, "QSettings", side_effect=fake):
            self.assertEqual(window.settings().value("mod"), "C:/mods/m")
            window.settings().setValue("mod", "other")
            self.assertEqual(window.settings().value("mod"), "other")
        self.assertEqual(fake("", "TWEX").value("mod"), "C:/mods/m")

    def test_no_twex_command_is_left(self):
        self.assertNotIn("twex", (ROOT / "pyproject.toml").read_text("utf-8").lower())
        self.assertFalse([p for p in ROOT.rglob("*twex*") if ".git" not in p.parts and p.suffix in (".py", ".bat", ".cmd", ".toml")])


if __name__ == "__main__":
    unittest.main()
