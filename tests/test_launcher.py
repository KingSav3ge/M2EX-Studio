"""The double-click launcher's own logic (launcher/twit_launch.py), without installing anything."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("twit_launch", HERE / "launcher" / "twit_launch.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Launcher(unittest.TestCase):
    def setUp(self):
        self.L = load()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "TWIT"
        (self.root / "launcher").mkdir(parents=True)
        shutil.copy(HERE / "pyproject.toml", self.root / "pyproject.toml")

    def fake_venv(self):
        py = self.L.venv_python(self.L.venv_dir(self.root))
        py.parent.mkdir(parents=True)
        py.write_bytes(b"")
        return py

    def test_the_bat_and_the_script_are_where_the_bat_looks(self):
        bat = (HERE / "TWIT.bat").read_bytes()
        self.assertIn(b"\r\n", bat)
        self.assertNotIn(b"\n", bat.replace(b"\r\n", b""))          # every line ends CRLF, as cmd.exe wants
        self.assertIn(rb"%HERE%launcher\twit_launch.py", bat)
        self.assertNotIn(b"&", bat.replace(b">nul", b""))           # no stray & for cmd.exe to read as a command
        self.assertTrue((HERE / "packaging" / "build_exe.bat").is_file())
        self.assertTrue((HERE / "packaging" / "twit.spec").is_file())

    def test_setup_is_needed_until_it_has_finished_for_this_folder_and_version(self):
        self.assertIn("first run", self.L.needs_setup(self.root))
        self.fake_venv()
        self.assertIn("didn't finish", self.L.needs_setup(self.root))
        mark = self.L.venv_dir(self.root) / self.L.STAMP_NAME
        mark.write_text(self.L.stamp(self.root))
        self.assertIsNone(self.L.needs_setup(self.root))
        (self.root / "pyproject.toml").write_text((self.root / "pyproject.toml").read_text() + "\n# 0.4.1\n")
        self.assertIn("changed", self.L.needs_setup(self.root))

    def test_setup_installs_into_its_own_environment_and_stamps_it(self):
        ran = []

        def run(cmd, **kw):
            ran.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch("venv.EnvBuilder") as builder:
            builder.return_value.create.side_effect = lambda path: self.fake_venv()
            self.L.setup(self.root, out=lambda *_: None, run=run)
        self.assertEqual(ran, self.L.setup_commands(self.root))
        self.assertIn(f"{self.root}[gui]", ran[-1])
        self.assertIsNone(self.L.needs_setup(self.root))
        self.assertTrue((self.root / self.L.LOG_NAME).is_file())

    def test_a_failed_install_says_why_and_leaves_no_stamp(self):
        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1)
        with mock.patch("venv.EnvBuilder") as builder:
            builder.return_value.create.side_effect = lambda path: self.fake_venv()
            with self.assertRaisesRegex(RuntimeError, "internet"):
                self.L.setup(self.root, out=lambda *_: None, run=run)
        self.assertIsNotNone(self.L.needs_setup(self.root))

    def test_commands(self):
        w = self.L.window_command(self.root, "C:/mods/m")
        self.assertEqual(w[1:], ["-m", "twit", "gui", "C:/mods/m"])
        self.assertEqual(self.L.cli_command(self.root, ["--text", "about"])[1:], ["-m", "twit", "--text", "about"])

    def test_main_opens_the_window_once_set_up(self):
        self.fake_venv()
        (self.L.venv_dir(self.root) / self.L.STAMP_NAME).write_text(self.L.stamp(self.root))
        with mock.patch.object(self.L, "app_root", return_value=self.root), \
                mock.patch.object(self.L, "open_window", return_value=None) as opened:
            self.assertEqual(self.L.main([]), 0)
            opened.assert_called_once_with(self.root, None)
            self.assertEqual(self.L.main([str(self.root)]), 0)
            self.assertEqual(opened.call_args[0][1], str(self.root.resolve()))
        with mock.patch.object(self.L, "app_root", return_value=self.root), \
                mock.patch("subprocess.call", return_value=0) as called:
            self.assertEqual(self.L.main(["--cli", "about"]), 0)
            self.assertEqual(called.call_args[0][0][-1], "about")

    def test_a_window_that_closes_at_once_is_reported(self):
        py = self.fake_venv()
        if self.L.WINDOWS:
            self.skipTest("uses a shell script as the environment's Python")
        win = py.with_name("pythonw") if self.L.WINDOWS else py
        win.write_text("#!/bin/sh\necho 'no Qt here' >&2\nexit 3\n")
        win.chmod(0o755)
        said = self.L.open_window(self.root, None, wait=5)
        self.assertIn("exit code 3", said)
        self.assertIn("no Qt here", said)

    def test_main_refuses_a_folder_without_pyproject(self):
        (self.root / "pyproject.toml").unlink()
        with mock.patch.object(self.L, "app_root", return_value=self.root):
            self.assertEqual(self.L.main([]), 1)


if __name__ == "__main__":
    unittest.main()
