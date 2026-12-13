"""The assistant plugin's source (integration/assistant-plugin) agrees with
itself and with the Studio it drives."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from m2studio.mcp.server import Server  # noqa: E402

INTEGRATION = HERE.parent / "integration"
PLUGIN = INTEGRATION / "assistant-plugin"
SKILL = PLUGIN / "skills" / "develop-m2ex-studio"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def manifest(rel: str) -> dict:
    return json.loads(text(PLUGIN / rel))


class AssistantPlugin(unittest.TestCase):
    def test_manifests_agree(self):
        ms = [manifest(r) for r in ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json")]
        self.assertEqual(len({(m["name"], m["version"]) for m in ms}), 1)
        faces = [ms[2]["interface"]] + [m["extensions"]["com.openai"]["interface"] for m in ms[:2]]
        self.assertEqual(len({(f["displayName"], f["websiteURL"]) for f in faces}), 1)

    def test_claude_starts_both_servers_and_codex_neither(self):
        servers = manifest(".claude-plugin/plugin.json")["mcpServers"]
        self.assertEqual(set(servers), {"m2ex-studio", "dlva-forge-snapshot"})
        self.assertEqual(servers["m2ex-studio"]["args"][-2:], ["${M2EX_STUDIO_HOME}/run.py", "--mcp"])
        script = servers["dlva-forge-snapshot"]["args"][0].replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN))
        self.assertTrue(Path(script).is_file())
        # Codex registers the Studio itself (Connect Codex.cmd); twice would be two sessions.
        self.assertNotIn("mcpServers", manifest(".codex-plugin/plugin.json"))
        self.assertFalse((PLUGIN / ".mcp.json").exists())

    def test_skill_names_every_studio_tool(self):
        with tempfile.TemporaryDirectory() as tmp, open(os.devnull, "w") as out:
            tools = {t["name"] for t in Server(Path(tmp), out=out).tool_list()}
        self.assertEqual(set(re.findall(r"`(studio_[a-z_]+)`", text(SKILL / "SKILL.md"))), tools)

    def test_copies_match_the_studio(self):
        for name in ("forge-inbox.schema.json", "selection-context.schema.json"):
            self.assertEqual(json.loads(text(SKILL / "references" / name)), json.loads(text(INTEGRATION / name)))
        self.assertEqual(text(SKILL / "references/local-codex.md").strip(), text(INTEGRATION / "CODEX.md").strip())

    def test_skill_links_resolve(self):
        for skill in PLUGIN.glob("skills/*/SKILL.md"):
            for link in re.findall(r"\]\(([^)#:]+)\)", text(skill)):
                self.assertTrue((skill.parent / link).exists(), f"{skill.parent.name}: {link}")

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_snapshot_server_answers(self):
        asks = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "dlva_project_brief", "arguments": {}}}]
        r = subprocess.run(["node", str(PLUGIN / "servers/forge-snapshot-server.mjs")],
                           input="".join(json.dumps(a) + "\n" for a in asks),
                           capture_output=True, encoding="utf-8", timeout=30)
        got = {m["id"]: m for m in map(json.loads, r.stdout.splitlines()) if "id" in m}
        self.assertEqual(len(got[2]["result"]["tools"]), 5)
        self.assertFalse(got[3]["result"].get("isError"), got[3])


if __name__ == "__main__":
    unittest.main()
