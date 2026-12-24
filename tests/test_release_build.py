"""The built program's names and the pieces of the release build (1.3.7)."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from twit import __version__, agents, crashlog, paths

HERE = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / "packaging" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Names(unittest.TestCase):
    def test_the_two_programs_differ_by_more_than_case(self):
        spec = (HERE / "packaging/twit.spec").read_text("utf-8")
        self.assertEqual(re.findall(r'name="([^"]+)", console', spec), ["TWIT", "twit-cli"])
        self.assertEqual(paths.cli_exe().stem, "twit-cli")

    def test_versions_agree(self):
        self.assertIn(f'version = "{__version__}"', (HERE / "pyproject.toml").read_text("utf-8"))
        self.assertIn(f"## TWIT {__version__}:", (HERE / "CHANGELOG.md").read_text("utf-8"))
        self.assertEqual(load("build_release").version(), __version__)

    def test_a_built_twit_calls_its_own_command_line(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(crashlog.watcher_command("m"), [str(paths.cli_exe()), "game-watch", "m"])


class Plugin(unittest.TestCase):
    def test_from_source_it_is_as_shipped(self):
        got = agents.plugin_files()
        for rel in agents.PYTHON_USERS:
            self.assertEqual(got[rel], (agents.ROOT / rel).read_bytes())

    def test_from_the_built_twit_it_needs_no_python(self):
        exe = Path(tempfile.gettempdir()) / "TWIT app" / "TWIT.exe"
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(exe)):
            got = agents.plugin_files()
            cli = paths.cli_exe().as_posix()
        for rel in agents.PYTHON_USERS:
            text = got[rel].decode("utf-8")
            json.loads(text)
            self.assertIn(":-" + cli + "}", text)
            self.assertNotIn(":-python}", text)

    def test_the_command_line_stands_in_for_python(self):
        cli = load("twit_cli")
        with mock.patch.object(cli, "main", side_effect=lambda a: a):
            self.assertEqual(cli.run(["-m", "twit", "mcp"]), ["mcp"])
            self.assertEqual(cli.run(["check", "x.py"]), ["check", "x.py"])
            with tempfile.TemporaryDirectory() as t:
                other = Path(t) / "other.py"
                other.write_text("raise SystemExit(9)")
                self.assertEqual(cli.run([str(other)]), [str(other)])       # not a script of the plugin's
        guard = agents.PLUGIN / "hooks" / "guard.py"
        r = subprocess.run([sys.executable, str(HERE / "packaging/twit_cli.py"), str(guard)], input="{}",
                           capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(HERE / "src")})
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)


class Installer(unittest.TestCase):
    def test_the_uninstaller_removes_only_what_was_installed(self):
        b = load("build_release")
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a/b").mkdir(parents=True)
            (Path(t) / "a/b/x$1.txt").write_text("x")
            (Path(t) / "TWIT.exe").write_text("x")
            with mock.patch.object(b, "DIST", Path(t)):
                got = b.removal_list()
        self.assertIn('Delete "$INSTDIR\\a\\b\\x$$1.txt"', got)
        self.assertLess(got.index('RMDir "$INSTDIR\\a\\b"'), got.index('RMDir "$INSTDIR\\a"'))
        nsi = (HERE / "packaging/twit.nsi").read_text("utf-8")
        self.assertNotRegex(nsi + got, r"(?i)rmdir\s+/r")
        self.assertIn("RequestExecutionLevel user", nsi)

    def test_the_notice_names_what_is_carried(self):
        text = (HERE / "packaging/licenses/THIRD-PARTY.txt").read_text("utf-8")
        for word in ("PySide6", "NumPy", "Pillow", "PyInstaller", "Python Software Foundation", "https://github.com/KingSav3ge/TWIT-EMT"):
            self.assertIn(word, text)
