"""Codex registration preserves settings and launches the real Studio server."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from m2studio.mcp import codex_setup as setup
from fixtures import make_mod

ROOT = Path(__file__).resolve().parents[1]


class CodexSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Studio space é ")
        self.base = Path(self.tmp.name)
        self.server = setup.server_config(Path(sys.executable), ROOT, self.base / "settings")

    def tearDown(self):
        self.tmp.cleanup()

    def test_registration_preserves_other_settings_and_is_idempotent(self):
        old = (b'# Keep this comment\r\nmodel = "user-choice"\r\n'
               b'[mcp_servers.other]\r\ncommand = "other-tool"\r\n')
        path = self.base / "codex" / "config.toml"
        path.parent.mkdir()
        path.write_bytes(old)
        result = setup.install(path, self.server)
        self.assertTrue(result["changed"])
        self.assertEqual(Path(result["backup"]).read_bytes(), old)
        data = path.read_bytes()
        self.assertTrue(data.startswith(old))
        parsed = setup.parse_toml(data.decode())
        self.assertEqual(parsed["model"], "user-choice")
        self.assertEqual(parsed["mcp_servers"]["other"], {"command": "other-tool"})
        self.assertEqual(parsed["mcp_servers"][setup.NAME], self.server)
        self.assertFalse(setup.install(path, self.server)["changed"])
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(len(list(path.parent.glob("*.m2ex-backup-*"))), 1)

    def test_relocation_replaces_only_its_own_block(self):
        path = self.base / "config.toml"
        setup.install(path, self.server)
        server = setup.server_config(Path(sys.executable), self.base / "Moved Studio", self.base / "new settings")
        setup.install(path, server)
        self.assertEqual(setup.parse_toml(path.read_text(encoding="utf-8"))["mcp_servers"][setup.NAME], server)
        self.assertEqual(path.read_text(encoding="utf-8").count(setup.BEGIN), 1)

    def test_conflicting_or_invalid_config_is_not_written(self):
        for old in (b'[mcp_servers.m2ex-studio]\ncommand = "my-launcher"\n',
                    b'bad = [\n',
                    b'# BEGIN M2EX Studio Codex integration\n',
                    b'mcp_servers = {}\n', b'mcp_servers = "invalid"\n'):
            path = self.base / "config.toml"
            path.write_bytes(old)
            with self.assertRaises(setup.SetupError):
                setup.install(path, self.server)
            self.assertEqual(path.read_bytes(), old)
            self.assertFalse(list(self.base.glob("*.m2ex-backup-*")))

    def test_foreign_settings_inside_managed_block_are_not_removed(self):
        old = (setup.config_block(self.server).replace(setup.END,
               '[mcp_servers.other]\ncommand = "other"\n' + setup.END)).encode()
        with self.assertRaises(setup.SetupError):
            setup.merge_config(old, dict(self.server, command="new-python"))

    def test_virtualenv_executable_is_not_dereferenced(self):
        link = self.base / "venv-python"
        try:
            link.symlink_to(sys.executable)
        except OSError:
            self.skipTest("Symlinks unavailable")
        server = setup.server_config(link, ROOT, self.base)
        self.assertEqual(server["command"], str(link))

    def test_config_symlink_is_retained(self):
        target = self.base / "dotfiles.toml"
        target.write_text('model = "user-choice"\n')
        link = self.base / "config.toml"
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("Symlinks unavailable")
        setup.install(link, self.server)
        self.assertTrue(link.is_symlink())
        self.assertEqual(setup.parse_toml(target.read_text(encoding="utf-8"))["model"], "user-choice")

    def test_windows_paths_are_literal_toml_strings(self):
        server = dict(self.server, command='C:\\Users\\Ian é\\Python\\python.exe',
                      args=['-X', 'utf8', 'C:\\Studio space\\run.py', '--mcp'],
                      env={"M2EX_STUDIO_CONFIG": 'C:\\Studio space\\config'})
        self.assertEqual(setup.parse_toml(setup.config_block(server))["mcp_servers"][setup.NAME], server)

    def test_probe_real_process_checks_all_tools_without_changing_mod(self):
        mod = make_mod(self.base / "mod é with spaces")
        original = {p.relative_to(mod): p.read_bytes() for p in mod.rglob("*") if p.is_file()}
        checked = setup.probe(self.server, str(mod))
        self.assertEqual(checked["tool_count"], 35)
        self.assertTrue(setup.EXPECTED_TOOLS <= set(checked["tools"]))
        self.assertTrue(checked["mod"]["open"])
        self.assertEqual(checked["mod"]["size"], [32, 24])
        self.assertFalse((self.base / "settings").exists())
        self.assertEqual(original, {p.relative_to(mod): p.read_bytes() for p in mod.rglob("*") if p.is_file()})

    def test_failed_probe_never_writes_config(self):
        path = self.base / "codex" / "config.toml"
        proc = subprocess.run([sys.executable, str(ROOT / "run.py"), "--setup-codex",
                               "--config", str(path), str(self.base / "missing-mod")],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(path.exists())

    def test_setup_entrypoint_and_check_do_not_load_qt(self):
        path = self.base / "codex" / "config.toml"
        proc = subprocess.run([sys.executable, "-X", "utf8", "-E", "-s", "-B", str(ROOT / "run.py"),
                               "--setup-codex", "--config", str(path)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("35 local tools verified", proc.stdout)
        self.assertEqual(setup.parse_toml(path.read_text(encoding="utf-8"))["mcp_servers"][setup.NAME]["command"],
                         sys.executable)


if __name__ == "__main__":
    unittest.main()
