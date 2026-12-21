"""Offline checks for the Codex adapter. Run with the bundled Python."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "TWEX" / "src"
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
             "params": {"name": "twex_about", "arguments": {}}},
        ]
        p = run_python("bin/twex_mcp.py", input="".join(json.dumps(x) + "\n" for x in messages))
        self.assertEqual(p.returncode, 0, p.stderr)
        replies = {r["id"]: r for r in map(json.loads, p.stdout.splitlines())}
        tools = {t["name"] for t in replies[2]["result"]["tools"]}
        self.assertGreaterEqual(sum(n.startswith("twex_") for n in tools), 176)
        self.assertGreaterEqual(sum(n.startswith("studio_") for n in tools), 35)
        self.assertEqual(json.loads(replies[3]["result"]["content"][0]["text"])["version"], "1.2.9")
        skill = (ROOT / "codex/skills/twex-modding/SKILL.md").read_text(encoding="utf-8")
        named = set(re.findall(r"\btwex_[a-z_]+[a-z]\b", skill)) - {"twex_launch"}
        self.assertFalse(named - tools, f"Missing tools {named - tools}")
        agents = [tomllib.loads(p.read_text(encoding="utf-8"))
                  for p in (ROOT / "codex/agents").glob("*.toml")]
        self.assertEqual(len(agents), 32)
        self.assertEqual(len({a["name"] for a in agents}), 32)
        self.assertIn("twex-modder", {a["name"] for a in agents})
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
                p = run_python("codex/hooks/twex_edit_guard.py", input=json.dumps(event))
                self.assertEqual(p.returncode, 0, p.stderr)
                return json.loads(p.stdout) if p.stdout.strip() else {}

            denied = guard(critical)["hookSpecificOutput"]
            self.assertEqual(denied["permissionDecision"], "deny")
            self.assertIn("twex_strat_edit", denied["permissionDecisionReason"])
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

            # TWEX itself lists the session and can undo it.
            sys.path.insert(0, str(SRC))
            from twex import save
            (data / "export_descr_unit.txt").write_text("after", encoding="utf-8")
            new_file.write_text("created", encoding="utf-8")
            entries = [e for e in save.history(root) if e["id"].startswith("agent-")]
            self.assertEqual(len(entries), 1)
            save.undo_save(root, entries[0]["id"])
            self.assertEqual((data / "export_descr_unit.txt").read_text(encoding="utf-8"), "before")
            self.assertFalse(new_file.exists())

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
            self.assertIn("twex", parsed["mcp_servers"])
            self.assertIn("PreToolUse", parsed["hooks"])
            self.assertEqual(install().returncode, 0)
            agent = codex / "agents/twex-modder.toml"
            self.assertTrue(agent.exists())
            original = agent.read_bytes()
            agent.write_bytes(original + b"\n# user edit\n")
            self.assertNotEqual(install("--uninstall").returncode, 0)
            agent.write_bytes(original)
            self.assertEqual(install("--uninstall").returncode, 0)
            self.assertFalse(agent.exists())
            self.assertEqual(tomllib.loads(config.read_text(encoding="utf-8"))["model"], "existing")
            self.assertNotIn("twex", tomllib.loads(config.read_text(encoding="utf-8")).get("mcp_servers", {}))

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
                s = p["mcp_servers"]["twex"]
                g = [g for g in p["hooks"]["PreToolUse"] if g["matcher"] == "^apply_patch$"][0]
                h = g["hooks"][0]
                config.write_text(
                    'model = "existing"\n\n[mcp_servers.other]\ncommand = "other"\n\n'
                    f"[mcp_servers.twex]\ncommand = '{s['command']}'\nargs = [\n    \"-B\",\n    '{s['args'][1]}',\n]\n"
                    f"startup_timeout_sec = 60\ntool_timeout_sec = 1800\n{extra}\n[features]\nmemories = true\n\n"
                    '[[hooks.PreToolUse]]\nmatcher = "mine"\n\n[[hooks.PreToolUse.hooks]]\ntype = "command"\n'
                    'command = "my-own"\n\n[[hooks.PreToolUse]]\nmatcher = "^apply_patch$"\n\n'
                    f"[[hooks.PreToolUse.hooks]]\ntype = \"command\"\ncommand = '{h['command']}'\n"
                    f"command_windows = '{h['command_windows']}'\ntimeout = 15\n"
                    'statusMessage = "Backing up TWEX mod edits"\n\n[windows]\nsandbox = "elevated"\n', encoding="utf-8")

            def check_others(twex):
                p = tomllib.loads(config.read_text(encoding="utf-8"))
                self.assertEqual(p["model"], "existing")
                self.assertEqual(p["features"], {"memories": True})
                self.assertEqual(p["windows"], {"sandbox": "elevated"})
                self.assertEqual(sorted(p["mcp_servers"]), ["other", "twex"] if twex else ["other"])
                self.assertEqual([g["matcher"] for g in p["hooks"]["PreToolUse"]],
                                 ["mine", "^apply_patch$"] if twex else ["mine"])

            self.assertEqual(install().returncode, 0)
            rewrite()
            before = config.read_bytes()
            r = install("--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(config.read_bytes(), before)
            r = install()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(config.read_text(encoding="utf-8").count("# BEGIN TWEX CODEX"), 1)
            check_others(twex=True)
            self.assertEqual(install().returncode, 0)       # and the markers work again

            rewrite()
            r = install("--uninstall")
            self.assertEqual(r.returncode, 0, r.stderr)
            check_others(twex=False)

            # A server the user changed is left alone.
            self.assertEqual(install().returncode, 0)
            rewrite('env = { MINE = "1" }\n')
            before = config.read_bytes()
            r = install()
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("aren't as installed", r.stderr)
            self.assertEqual(config.read_bytes(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
