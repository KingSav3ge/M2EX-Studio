"""M2EX Studio as a plugin: the MCP tool server (twex map mcp), spoken to
over its real stdin/stdout protocol, and the session behind it."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import B_RGB, make_mod  # noqa: E402
from twex.studio.edit import save  # noqa: E402
from twex.studio.formats import tga  # noqa: E402
from twex.studio.mcp.server import Server  # noqa: E402
from test_forge import STRAT, native_change  # noqa: E402
from test_forge_inbox import package  # noqa: E402
from test_signed_heights import add_hgt  # noqa: E402


class Protocol(unittest.TestCase):
    """The server as a separate process, as Claude or Codex starts it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = make_mod(base / "mod")
        self.config = base / "config"
        env = dict(os.environ, TWEX_CONFIG=str(self.config), PYTHONPATH=str(HERE.parents[1] / "src"))
        self.proc = subprocess.Popen([sys.executable, "-B", "-m", "twex", "map", "mcp"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env=env, text=True, encoding="utf-8")
        self.n = 0

    def tearDown(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=30)
        self.proc.stdout.close()
        self.proc.stderr.close()
        self.tmp.cleanup()

    def rpc(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        if notify:
            return None
        reply = json.loads(self.proc.stdout.readline())
        self.assertEqual(reply["id"], self.n)
        return reply

    def tool(self, tool, **args):
        r = self.rpc("tools/call", {"name": tool, "arguments": args})["result"]
        return r

    def test_a_whole_session(self):
        init = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "test", "version": "1"}})["result"]
        self.assertEqual(init["serverInfo"]["name"], "m2ex-studio")
        self.assertEqual(init["protocolVersion"], "2025-06-18")
        self.rpc("notifications/initialized", notify=True)
        names = {t["name"] for t in self.rpc("tools/list")["result"]["tools"]}
        self.assertTrue({"studio_open", "studio_paint", "studio_check", "studio_save", "studio_undo_save",
                         "studio_forge_inbox"} <= names)
        r = self.tool("studio_open", mod=str(self.root))
        self.assertFalse(r.get("isError"), r)
        self.assertEqual(r["structuredContent"]["size"], [32, 24])
        tile = self.tool("studio_inspect_tile", x=3, y=6)["structuredContent"]
        self.assertEqual(tile["province"], "A_Province")
        self.assertEqual(tile["selection_context"]["format"], "m2ex-studio.selection/1")
        painted = self.tool("studio_paint", layer="regions", value="B_Province", area={"rect": [14, 5, 15, 7]})
        self.assertEqual(painted["structuredContent"]["changed"], 6)
        self.assertTrue(self.tool("studio_status")["structuredContent"]["unsaved"])
        plan = self.tool("studio_plan_save")["structuredContent"]
        self.assertIn("data/world/maps/base/map_regions.tga", [c["file"] for c in plan["changes"]])
        tga_change = next(c for c in plan["changes"] if c["file"].endswith("map_regions.tga"))
        self.assertEqual(tga_change["lines"]["kind"], "binary")
        check = self.tool("studio_check")["structuredContent"]
        self.assertIn("summary", check)
        saved = self.tool("studio_save", label="assistant test")["structuredContent"]
        self.assertTrue(saved["saved"])
        rgb, _ = tga.read(self.root / "data/world/maps/base/map_regions.tga")
        self.assertTrue((rgb[5:8, 14] == B_RGB).all())
        hist = self.tool("studio_history")["structuredContent"]["saves"]
        self.assertEqual(hist[0]["label"], "assistant test")
        undone = self.tool("studio_undo_save", entry=saved["entry"])["structuredContent"]
        self.assertTrue(undone["undone"])
        rgb, _ = tga.read(self.root / "data/world/maps/base/map_regions.tga")
        self.assertFalse((rgb[5:8, 14] == B_RGB).any())

    def test_refusals_are_tool_errors_not_crashes(self):
        self.rpc("initialize", {"protocolVersion": "2024-11-05"})
        r = self.tool("studio_paint", layer="regions", value="B_Province", area={"rect": [0, 0, 1, 1]})
        self.assertTrue(r["isError"])
        self.assertIn("Open a mod first", r["content"][0]["text"])
        self.tool("studio_open", mod=str(self.root))
        r = self.tool("studio_paint", layer="regions", value="Nowhere", area={"rect": [0, 0, 1, 1]})
        self.assertTrue(r["isError"])
        self.assertTrue(self.tool("studio_open", mod=str(self.root / "nothing"))["isError"])
        self.assertEqual(self.rpc("no/such")["error"]["code"], -32601)
        self.assertTrue(self.tool("studio_status")["structuredContent"]["open"])     # still alive


class SessionTests(unittest.TestCase):
    """The same server in-process, for the edits that need a closer look."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = make_mod(base / "mod")
        self.config = base / "config"
        self.server = Server(self.config, out=open(os.devnull, "w"))
        self.s = self.server.session

    def tearDown(self):
        self.server.out.close()
        self.tmp.cleanup()

    def call(self, tool, **args):
        r = self.server.call(tool, args)
        if r.get("isError"):
            raise AssertionError(r["content"][0]["text"])
        return r["structuredContent"]

    def refused(self, tool, **args) -> str:
        r = self.server.call(tool, args)
        self.assertTrue(r.get("isError"), r)
        return r["content"][0]["text"]

    def test_markers_are_left_alone_and_undo_works(self):
        self.call("studio_open", mod=str(self.root))
        before = self.s.doc.layers["regions"].pixels.copy()
        r = self.call("studio_paint", layer="regions", value="B_Province", area={"tiles": [[3, 3], [4, 3]]})
        self.assertEqual((r["changed"], r["protected"]), (1, 1))            # (3, 3) is a settlement
        self.call("studio_undo")
        self.assertTrue((self.s.doc.layers["regions"].pixels == before).all())
        self.call("studio_redo")
        self.assertFalse((self.s.doc.layers["regions"].pixels == before).all())

    def test_edit_province_and_its_rules(self):
        self.call("studio_open", mod=str(self.root))
        r = self.call("studio_edit_province", name="A_Province",
                      fields={"farming": 3, "shown": "Aquitaine", "religions": [["catholic", 80], ["orthodox", 20]]})
        self.assertEqual(sorted(r["changed"]), ["farming", "religions", "shown"])
        self.assertEqual(self.call("studio_province", name="A_Province")["record"]["shown"], "Aquitaine")
        self.assertIn("add up to 100", self.refused("studio_edit_province", name="A_Province",
                                                    fields={"religions": [["catholic", 50]]}))
        self.assertIn("Unknown field", self.refused("studio_edit_province", name="A_Province",
                                                    fields={"colour": "red"}))
        self.assertIn("unsaved", self.refused("studio_open", mod=str(self.root)))
        self.call("studio_open", mod=str(self.root), discard=True)
        self.assertFalse(self.s.doc.unsaved())

    def test_signed_heights_stay_signed(self):
        add_hgt(self.root)
        st = self.call("studio_open", mod=str(self.root))
        self.assertTrue(st["signed_heights"])
        r = self.call("studio_heights", op="raise", area={"circle": [5, 6, 2]}, amount=2.5)
        self.assertTrue(r["signed"])
        files = [c["file"] for c in self.call("studio_plan_save")["changes"]]
        self.assertIn("data/world/maps/base/map_heights.hgt", files)
        self.assertNotIn("data/world/maps/base/map_heights.tga", files)
        self.assertIn("signed", self.refused("studio_make_sea", area={"rect": [2, 2, 3, 3]}).lower())

    def test_lists_palettes_and_fixes(self):
        self.call("studio_open", mod=str(self.root))
        provs = self.call("studio_list_provinces", query="atown")["provinces"]
        self.assertEqual([p["name"] for p in provs], ["A_Province"])
        values = [v["value"] for v in self.call("studio_palette", layer="regions")["values"]]
        self.assertEqual(values[0], "@sea")
        self.assertIn("fixes", self.call("studio_check"))
        self.assertIn("No fix called", self.refused("studio_fix", code="nope"))

    def test_forge_inbox_from_the_plugin(self):
        self.call("studio_open", mod=str(self.root))
        strat = self.root / STRAT
        before = strat.read_bytes()
        after = before.replace(b"denari 10000", b"denari 15000")
        box = self.config / "plugin-data/forge/inbox"
        box.mkdir(parents=True)
        (box / "t.json").write_text(json.dumps(package(changesets=[native_change(STRAT, before, after)])),
                                    encoding="utf-8")
        dry = self.call("studio_forge_inbox")
        self.assertEqual(strat.read_bytes(), before)
        self.assertTrue(any("dry run" in line for line in dry["log"]))
        self.call("studio_forge_inbox", apply=True)
        self.assertEqual(strat.read_bytes(), after)
        self.assertEqual(self.s.doc.strat.doc.encode(), after)              # reopened from disk
        self.assertIn("Forge inbox", save.history(self.root)[0]["label"])


if __name__ == "__main__":
    unittest.main()
