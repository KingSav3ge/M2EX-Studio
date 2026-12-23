"""Offline checks for the Codex adapter. Run with the bundled Python."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "TWIT" / "src"
SRC = SRC if SRC.is_dir() else ROOT.parent / "src"
PYTHON = sys.executable


def run_python(script, *args, input=None):
    return subprocess.run(
        [PYTHON, "-B", str(ROOT / script), *map(str, args)],
        input=input, capture_output=True, text=True, encoding="utf-8", timeout=90,
    )


class CodexIntegrationTests(unittest.TestCase):
    def test_mcp_and_roles(self):
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "codex-adapter-test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "twit_about", "arguments": {}}},
        ]
        p = run_python("bin/twit_mcp.py", input="".join(json.dumps(x) + "\n" for x in messages))
        self.assertEqual(p.returncode, 0, p.stderr)
        replies = {r["id"]: r for r in map(json.loads, p.stdout.splitlines())}
        tools = {t["name"] for t in replies[2]["result"]["tools"]}
        self.assertGreaterEqual(sum(n.startswith("twit_") for n in tools), 176)
        self.assertGreaterEqual(sum(n.startswith("studio_") for n in tools), 35)
        self.assertEqual(json.loads(replies[3]["result"]["content"][0]["text"])["version"], "1.3.5")
        skill = (ROOT / "codex/skills/twit-modding/SKILL.md").read_text(encoding="utf-8")
        named = set(re.findall(r"\btwit_[a-z_]+[a-z]\b", skill)) - {"twit_launch"}
        self.assertFalse(named - tools, f"Missing tools {named - tools}")
        agents = [tomllib.loads(p.read_text(encoding="utf-8"))
                  for p in (ROOT / "codex/agents").glob("*.toml")]
        self.assertEqual(len(agents), 33)
        self.assertEqual(len({a["name"] for a in agents}), 33)
        self.assertIn("twit-modder", {a["name"] for a in agents})
        for a in agents:
            self.assertTrue(all(a.get(k) for k in ("name", "description", "developer_instructions")))

    def test_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "mod"
            data = root / "data"
            data.mkdir(parents=True)
            (data / "export_descr_unit.txt").write_text("before", encoding="utf-8")
            critical = data / "descr_strat.txt"
            critical.write_text("campaign", encoding="utf-8")

            def guard(path):
                event = {"session_id": "test-session", "cwd": str(root), "tool_name": "apply_patch",
                         "tool_input": {"command": f"*** Begin Patch\n*** Update File: {path}\n*** End Patch"}}
                p = run_python("codex/hooks/twit_edit_guard.py", input=json.dumps(event))
                self.assertEqual(p.returncode, 0, p.stderr)
                return json.loads(p.stdout) if p.stdout.strip() else {}

            denied = guard(critical)["hookSpecificOutput"]
            self.assertEqual(denied["permissionDecision"], "deny")
            self.assertIn("twit_strat_edit", denied["permissionDecisionReason"])
            (root / ".twex-codex-hand-edit.json").write_text(json.dumps(
                {"session_id": "test-session", "paths": ["data/descr_strat.txt"]}), encoding="utf-8")
            self.assertNotIn("permissionDecision", guard(critical).get("hookSpecificOutput", {}))
            self.assertIn("additionalContext", guard(data / "export_descr_unit.txt")["hookSpecificOutput"])
            backups = list((root / ".twex-agent-backups").rglob("export_descr_unit.txt"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "before")
            self.assertEqual(guard(Path(d) / "unrelated.txt"), {})

            font = data / "descr_font_db.txt"
            font.write_text("fonts", encoding="utf-8")
            denied = guard(font)["hookSpecificOutput"]
            self.assertEqual(denied["permissionDecision"], "deny")
            self.assertIn("Unrecognised font type", denied["permissionDecisionReason"])

            new_file = data / "descr_new_thing.txt"
            guard(new_file)
            manifests = list((root / ".twex-agent-backups").rglob("edits.json"))
            self.assertEqual(len(manifests), 1)
            files = {f["rel"]: f["existed"] for f in json.loads(manifests[0].read_text(encoding="utf-8"))["files"]}
            self.assertTrue(files["data/export_descr_unit.txt"])
            self.assertFalse(files["data/descr_new_thing.txt"])

            # TWIT itself lists the session and can undo it.
            sys.path.insert(0, str(SRC))
            from twit import save
            (data / "export_descr_unit.txt").write_text("after", encoding="utf-8")
            new_file.write_text("created", encoding="utf-8")
            entries = [e for e in save.history(root) if e["id"].startswith("agent-")]
            self.assertEqual(len(entries), 1)
            save.undo_save(root, entries[0]["id"])
            self.assertEqual((data / "export_descr_unit.txt").read_text(encoding="utf-8"), "before")
            self.assertFalse(new_file.exists())

    def test_no_edit_and_no_install_without_a_right_backup(self):
        """Copies that come out empty, or fail, as on a full disk."""
        broken = {"empty": "shutil.copyfileobj = lambda a, b, *c: None\n",
                  "failed": "def no(a, b, *c):\n    b.write(b'be')\n    raise OSError(28, 'No space left on device')\nshutil.copyfileobj = no\n"}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "mod"
            (root / "data").mkdir(parents=True)
            edu = root / "data/export_descr_unit.txt"
            edu.write_text("before", encoding="utf-8")
            event = {"session_id": "s", "cwd": str(root), "tool_name": "apply_patch",
                     "tool_input": {"command": f"*** Begin Patch\n*** Update File: {edu}\n*** End Patch"}}

            def guard(how):
                code = f"import runpy, shutil, sys\n{how}runpy.run_path(sys.argv[1], run_name='__main__')"
                p = subprocess.run([PYTHON, "-B", "-c", code, str(ROOT / "codex/hooks/twit_edit_guard.py")], input=json.dumps(event),
                                   capture_output=True, text=True, encoding="utf-8", timeout=90)
                self.assertEqual(p.returncode, 0, p.stderr)
                return json.loads(p.stdout)["hookSpecificOutput"]
            for name, how in broken.items():
                self.assertEqual(guard(how).get("permissionDecision"), "deny", name)
            self.assertNotIn("permissionDecision", guard(""))
            kept = next((root / ".twex-agent-backups").rglob("export_descr_unit.txt"))
            self.assertEqual(kept.read_text(encoding="utf-8"), "before")

            edu.write_text("edited once", encoding="utf-8")
            self.assertNotIn("permissionDecision", guard(""))
            for spoil in (lambda: kept.write_text("", encoding="utf-8"), kept.unlink):
                spoil()
                self.assertEqual(guard("").get("permissionDecision"), "deny")
            self.assertFalse(kept.exists())

            home = Path(d) / "home"
            (home / ".codex").mkdir(parents=True)
            config = home / ".codex/config.toml"
            config.write_text('model = "existing"\n', encoding="utf-8")
            code = ("import pathlib, runpy, sys\nw = pathlib.Path.write_bytes\n"
                    "pathlib.Path.write_bytes = lambda p, b: w(p, b'' if p.suffix == '.bak' else b)\n"
                    "sys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')")
            p = subprocess.run([PYTHON, "-B", "-c", code, str(ROOT / "install.py"), "--home", str(home)], capture_output=True, text=True,
                               encoding="utf-8", timeout=90)
            self.assertEqual(p.returncode, 1, p.stdout)
            self.assertIn("Nothing was changed", p.stderr)
            self.assertEqual(config.read_text(encoding="utf-8"), 'model = "existing"\n')

    def test_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            codex = home / ".codex"
            codex.mkdir()
            config = codex / "config.toml"
            config.write_text('model = "existing"\n', encoding="utf-8")
            def install(*args):
                return run_python("install.py", "--home", home, *args)
            self.assertEqual(install("--dry-run").returncode, 0)
            self.assertFalse((home / ".agents").exists())
            self.assertEqual(install().returncode, 0)
            parsed = tomllib.loads(config.read_text(encoding="utf-8"))
            self.assertEqual(parsed["model"], "existing")
            self.assertIn("twit", parsed["mcp_servers"])
            self.assertIn("PreToolUse", parsed["hooks"])
            self.assertEqual(install().returncode, 0)
            agent = codex / "agents/twit-modder.toml"
            self.assertTrue(agent.exists())
            original = agent.read_bytes()
            agent.write_bytes(original + b"\n# user edit\n")
            self.assertNotEqual(install("--uninstall").returncode, 0)
            agent.write_bytes(original)
            self.assertEqual(install("--uninstall").returncode, 0)
            self.assertFalse(agent.exists())
            self.assertEqual(tomllib.loads(config.read_text(encoding="utf-8"))["model"], "existing")
            self.assertNotIn("twit", tomllib.loads(config.read_text(encoding="utf-8")).get("mcp_servers", {}))

    def test_config_rewritten_by_codex(self):
        """Codex saves config.toml without comments and with its own layout."""
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            config = home / ".codex/config.toml"
            config.parent.mkdir()

            def install(*args):
                return run_python("install.py", "--home", home, *args)

            def rewrite(extra=""):
                p = tomllib.loads(config.read_text(encoding="utf-8"))
                s = p["mcp_servers"]["twit"]
                g = [g for g in p["hooks"]["PreToolUse"] if g["matcher"] == "^apply_patch$"][0]
                h = g["hooks"][0]
                config.write_text(
                    'model = "existing"\n\n[mcp_servers.other]\ncommand = "other"\n\n'
                    f"[mcp_servers.twit]\ncommand = '{s['command']}'\nargs = [\n    \"-B\",\n    '{s['args'][1]}',\n]\n"
                    f"startup_timeout_sec = 60\ntool_timeout_sec = 1800\n{extra}\n[features]\nmemories = true\n\n"
                    '[[hooks.PreToolUse]]\nmatcher = "mine"\n\n[[hooks.PreToolUse.hooks]]\ntype = "command"\n'
                    'command = "my-own"\n\n[[hooks.PreToolUse]]\nmatcher = "^apply_patch$"\n\n'
                    f"[[hooks.PreToolUse.hooks]]\ntype = \"command\"\ncommand = '{h['command']}'\n"
                    f"command_windows = '{h['command_windows']}'\ntimeout = 15\n"
                    'statusMessage = "Backing up TWIT mod edits"\n\n[windows]\nsandbox = "elevated"\n', encoding="utf-8")

            def check_others(twit):
                p = tomllib.loads(config.read_text(encoding="utf-8"))
                self.assertEqual(p["model"], "existing")
                self.assertEqual(p["features"], {"memories": True})
                self.assertEqual(p["windows"], {"sandbox": "elevated"})
                self.assertEqual(sorted(p["mcp_servers"]), ["other", "twit"] if twit else ["other"])
                self.assertEqual([g["matcher"] for g in p["hooks"]["PreToolUse"]],
                                 ["mine", "^apply_patch$"] if twit else ["mine"])

            self.assertEqual(install().returncode, 0)
            rewrite()
            before = config.read_bytes()
            r = install("--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(config.read_bytes(), before)
            r = install()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(config.read_text(encoding="utf-8").count("# BEGIN TWIT CODEX"), 1)
            check_others(twit=True)
            self.assertEqual(install().returncode, 0)       # and the markers work again

            rewrite()
            r = install("--uninstall")
            self.assertEqual(r.returncode, 0, r.stderr)
            check_others(twit=False)

            # A server the user changed is left alone.
            self.assertEqual(install().returncode, 0)
            rewrite('env = { MINE = "1" }\n')
            before = config.read_bytes()
            r = install()
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("aren't as installed", r.stderr)
            self.assertEqual(config.read_bytes(), before)

    def as_twex(self, home, version="1.7.0", markers=True):
        """Install, then turn the result into what the installer left when TWIT was called TWEX."""
        self.assertEqual(run_python("install.py", "--home", home).returncode, 0)
        codex = home / ".codex"
        old = lambda t: t.replace("twit", "twex").replace("TWIT", "TWEX")
        record = json.loads((codex / "twit-codex-receipt.json").read_text(encoding="utf-8"))
        (codex / "twit-codex-receipt.json").unlink()
        files = {}
        for name in record["files"]:
            p = Path(name)
            q = home / old(str(p.relative_to(home)))
            q.parent.mkdir(parents=True, exist_ok=True)
            p.replace(q)
            files[str(q)] = hashlib.sha256(q.read_bytes()).hexdigest()
        config = codex / "config.toml"
        text = config.read_text(encoding="utf-8")
        text = text.replace(str(ROOT).replace("\\", "\\\\"), "@@").replace(str(ROOT), "@")
        text = old(text).replace("@@", str(ROOT).replace("\\", "\\\\")).replace("@", str(ROOT))
        block = text[text.index("# BEGIN TWEX"):]
        if not markers:
            text = "\n".join(x for x in text.splitlines() if not x.startswith("# ")) + "\n"
        config.write_text(text, encoding="utf-8", newline="\n")
        (codex / "twex-codex-receipt.json").write_text(json.dumps({
            "version": version, "root": str(ROOT), "files": files,
            "block_sha256": hashlib.sha256(block.encode()).hexdigest()}), encoding="utf-8")

    def test_an_earlier_twex_installation_is_replaced(self):
        for markers in (True, False):
            for uninstall in (False, True):
                with self.subTest(markers=markers, uninstall=uninstall), tempfile.TemporaryDirectory() as d:
                    home = Path(d).resolve()
                    codex = home / ".codex"
                    codex.mkdir()
                    config = codex / "config.toml"
                    config.write_text('model = "existing"\n', encoding="utf-8")
                    self.as_twex(home, markers=markers)
                    self.assertTrue((codex / "agents/twex-modder.toml").is_file())
                    r = run_python("install.py", "--home", home, *(["--uninstall"] if uninstall else []))
                    self.assertEqual(r.returncode, 0, r.stderr)
                    p = tomllib.loads(config.read_text(encoding="utf-8"))
                    self.assertEqual(p["model"], "existing")
                    self.assertEqual(list(p.get("mcp_servers", {})), [] if uninstall else ["twit"])
                    self.assertEqual(len(p.get("hooks", {}).get("PreToolUse", [])), 0 if uninstall else 1)
                    self.assertFalse((codex / "twex-codex-receipt.json").exists())
                    self.assertFalse(list((codex / "agents").glob("twex-*")))
                    self.assertEqual((codex / "agents/twit-modder.toml").exists(), not uninstall)

    def test_twex_2_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            (home / ".codex").mkdir()
            self.as_twex(home, version="2.0.0")
            for args in ([], [], ["--uninstall"]):
                r = run_python("install.py", "--home", home, *args)
                self.assertEqual(r.returncode, 0, r.stderr)
                servers = tomllib.loads((home / ".codex/config.toml").read_text(encoding="utf-8"))["mcp_servers"]
                self.assertEqual(sorted(servers), ["twex"] if args else ["twex", "twit"])
            self.assertTrue((home / ".codex/twex-codex-receipt.json").is_file())
            self.assertTrue((home / ".codex/agents/twex-modder.toml").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
