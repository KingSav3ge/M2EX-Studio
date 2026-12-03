"""Opt-in real Codex client acceptance, with no model request or user config write.

M2EX_CODEX_CLIENT=/path/to/codex python -m pytest -q tests/test_codex_client.py
Uses the installed client's experimental app-server API, not a mock MCP client.
"""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from m2studio.mcp.codex_setup import EXPECTED_TOOLS, server_config
from fixtures import make_mod

ROOT = Path(__file__).resolve().parents[1]


def toml_value(value):
    if isinstance(value, dict):
        return "{" + ", ".join(json.dumps(k) + " = " + toml_value(v) for k, v in value.items()) + "}"
    return json.dumps(value, ensure_ascii=False)


@unittest.skipUnless(os.environ.get("M2EX_CODEX_CLIENT"), "Set M2EX_CODEX_CLIENT for installed Codex acceptance")
class CodexClient(unittest.TestCase):
    def test_codex_discovers_and_uses_studio_through_save_and_inverse(self):
        with tempfile.TemporaryDirectory(prefix="m2ex-codex-client-") as folder:
            base = Path(folder)
            mod = make_mod(base / "disposable mod é")
            files = {p.relative_to(mod): p.read_bytes() for p in mod.rglob("*") if p.is_file()}
            server = server_config(Path(sys.executable), ROOT, base / "studio-config")
            proc = subprocess.Popen([os.environ["M2EX_CODEX_CLIENT"], "app-server", "--stdio",
                                     "-c", "mcp_servers=" + toml_value({"m2ex-studio": server}),
                                     "-c", "sqlite_home=" + toml_value(str(base / "codex-state")),
                                     "-c", "log_dir=" + toml_value(str(base / "codex-logs")),
                                     "-c", "analytics.enabled=false"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8", cwd=ROOT)
            messages = queue.Queue()
            errors = []

            def read():
                for line in proc.stdout:
                    messages.put(json.loads(line))
                messages.put(None)

            def read_errors():
                for line in proc.stderr:
                    errors.append(line)

            reader = threading.Thread(target=read, daemon=True)
            err_reader = threading.Thread(target=read_errors, daemon=True)
            reader.start()
            err_reader.start()
            counter = 0

            def rpc(method, params):
                nonlocal counter
                counter += 1
                proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": counter, "method": method, "params": params}) + "\n")
                proc.stdin.flush()
                while True:
                    msg = messages.get(timeout=120)
                    self.assertIsNotNone(msg, "Codex app-server exited unexpectedly: " + "".join(errors[-5:]))
                    if msg.get("id") == counter:
                        self.assertNotIn("error", msg, msg.get("error"))
                        return msg["result"]

            try:
                rpc("initialize", {"clientInfo": {"name": "m2ex-acceptance", "version": "1"},
                                   "capabilities": {"experimentalApi": True}})
                proc.stdin.write('{"jsonrpc":"2.0","method":"initialized"}\n')
                proc.stdin.flush()
                thread = rpc("thread/start", {"cwd": str(ROOT), "ephemeral": True})
                tid = thread["thread"]["id"]
                inventory = rpc("mcpServerStatus/list", {"threadId": tid, "serverName": "m2ex-studio"})
                matches = [s for s in inventory["data"] if s["name"] == "m2ex-studio"]
                self.assertEqual(len(matches), 1, inventory)
                names = set(matches[0]["tools"])
                self.assertTrue(EXPECTED_TOOLS <= names)

                def tool(name, **arguments):
                    result = rpc("mcpServer/tool/call", {"threadId": tid, "server": "m2ex-studio",
                                                       "tool": name, "arguments": arguments})
                    self.assertFalse(result.get("isError"), result)
                    # Codex returns the MCP result directly in this protocol.
                    return result.get("structuredContent") or json.loads(result["content"][0]["text"])

                self.assertFalse(tool("studio_status")["open"])
                self.assertEqual(tool("studio_open", mod=str(mod))["size"], [32, 24])
                self.assertEqual(tool("studio_inspect_tile", x=4, y=3)["province"], "A_Province")
                tool("studio_paint", layer="regions", value="B_Province", area={"tiles": [[14, 5]]})
                planned = tool("studio_plan_save")
                self.assertIn("data/world/maps/base/map_regions.tga", [c["file"] for c in planned["changes"]])
                self.assertIn("summary", tool("studio_check"))
                self.assertTrue(all((mod / p).read_bytes() == body for p, body in files.items()))
                saved = tool("studio_save", label="Codex client acceptance")
                self.assertTrue(saved["saved"])
                self.assertNotEqual((mod / "data/world/maps/base/map_regions.tga").read_bytes(),
                                    files[Path("data/world/maps/base/map_regions.tga")])
                self.assertEqual(tool("studio_history")["saves"][0]["label"], "Codex client acceptance")
                self.assertTrue(tool("studio_undo_save", entry=saved["entry"])["undone"])
                self.assertTrue(all((mod / p).read_bytes() == body for p, body in files.items()))
                print(f"Codex client: {len(names)} tools discovered; inspect/paint/check/plan/save/history/undo-save passed; original files restored.")
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=15)
                reader.join(timeout=5)
                err_reader.join(timeout=5)
                proc.stdout.close()
                proc.stderr.close()


if __name__ == "__main__":
    unittest.main()
