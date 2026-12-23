"""The Codex adapter's generated files match the Claude plugin they come from."""
import importlib.util
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "codex-agent"


def _sync():
    spec = importlib.util.spec_from_file_location("codex_sync", ADAPTER / "sync.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(ADAPTER.is_dir(), "no codex-agent folder (the Codex bundle's copy of TWIT)")
class CodexSyncTests(unittest.TestCase):
    def test_generated_files_are_current(self):
        stale = _sync().stale()
        self.assertEqual(stale, [], "Run: python codex-agent/sync.py")

    def test_agents_parse_and_use_codex_names(self):
        for p in (ADAPTER / "codex" / "agents").glob("*.toml"):
            text = p.read_text(encoding="utf-8")
            agent = tomllib.loads(text)
            self.assertEqual(agent["name"], p.stem)
            self.assertNotIn("mcp__plugin_twit-agent", text, p.name)
            self.assertNotIn("/twit-agent:", text, p.name)

    def test_lead_has_the_hand_edit_undo_rule(self):
        lead = tomllib.loads((ADAPTER / "codex/agents/twit-modder.toml").read_text(encoding="utf-8"))
        text = lead["developer_instructions"]
        self.assertIn("agent-<date>_<session>", text)
        self.assertIn("Never invent engine names", text)
        self.assertNotIn("no TWIT history entry", text)

    def test_adapter_checks(self):
        p = subprocess.run([sys.executable, "-B", str(ADAPTER / "tests" / "test_codex_integration.py")],
                           capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
