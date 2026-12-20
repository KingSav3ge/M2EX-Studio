import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from twex import CREDITS
from twex.cli import main
from twex.mcp.server import TOOLS, handle

from . import fixtures

SRC = str(Path(__file__).resolve().parents[1] / "src")


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.m2 = str(fixtures.make_m2ex_mod(Path(cls.tmp.name) / "m2"))
        cls.rex = str(fixtures.make_rex_mod(Path(cls.tmp.name) / "rex"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_about_names_both_authors(self):
        code, out, _ = run("about")
        data = json.loads(out)
        self.assertEqual(code, 0)
        by = " ".join(c["work"] + " " + c["by"] for c in data["credits"])
        for needle in ("M2EX Studio", "KingSav3ge", "Ian Cameron", "T!DEMarch Studios", "M2TW Build Tool",
                       "Warrior_Queen"):
            self.assertIn(needle, by)
        code, out, _ = run("--text", "about")
        self.assertIn("Warrior_Queen", out)
        self.assertIn("Ian Cameron of T!DEMarch Studios", out)

    def test_detect_and_campaign(self):
        self.assertEqual(json.loads(run("detect", self.rex)[1])["game"], "rex")
        data = json.loads(run("campaign", self.m2)[1])
        self.assertEqual((data["game"], data["counts"]["factions"], data["counts"]["settlements"]), ("m2ex", 3, 4))
        self.assertEqual(data["units_missing_from_edu"], [])
        self.assertIn("england", run("--text", "campaign", self.m2)[1])

    def test_sim_run_and_batch(self):
        code, out, _ = run("sim", "run", self.rex, "--turns", "20", "--seed", "4", "--timeline")
        data = json.loads(out)
        self.assertEqual((code, data["seed"], len(data["timeline"])), (0, 4, data["turns_run"]))
        code, out, _ = run("sim", "batch", self.m2, "--turns", "15", "--runs", "4",
                           "--config", '{"war_chance": 0.2}',
                           "--overrides", '{"factions": {"england": {"money": 50000}}}')
        self.assertEqual((code, json.loads(out)["runs"]), (0, 4))
        self.assertIn("This is a model, not the game", run("--text", "sim", "run", self.rex, "--turns", "5")[1])
        self.assertIn("survives", run("--text", "sim", "batch", self.rex, "--turns", "5", "--runs", "2")[1])
        self.assertIn("tax_factor", json.loads(run("sim", "config")[1]))

    def test_out_file_and_errors(self):
        out_file = Path(self.tmp.name) / "result.json"
        self.assertEqual(run("sim", "run", self.m2, "--turns", "5", "--out", str(out_file))[0], 0)
        self.assertEqual(json.loads(out_file.read_text())["kind"], "campaign_simulation")
        code, _, err = run("sim", "run", self.m2, "--out", str(Path(self.m2) / "data" / "x.json"))
        self.assertEqual(code, 2)
        self.assertIn("inside the mod", json.loads(err)["error"])
        self.assertFalse((Path(self.m2) / "data" / "x.json").exists())
        self.assertEqual(run("campaign", self.tmp.name)[0], 1)
        self.assertEqual(run("sim", "run", self.m2, "--config", "{bad")[0], 2)
        self.assertEqual(run("sim", "run", self.m2, "--overrides", '{"factions": {"x": {}}}')[0], 2)


class McpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.rex = str(fixtures.make_rex_mod(Path(cls.tmp.name) / "rex"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def call(self, name, **args):
        reply = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
        return reply["result"]["isError"], json.loads(reply["result"]["content"][0]["text"])

    def test_tools(self):
        listed = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([t["name"] for t in listed if not t["name"].startswith("studio_")], list(TOOLS))
        self.assertGreaterEqual(sum(t["name"].startswith("studio_") for t in listed), 35)   # the map editor's
        self.assertTrue(all(t["inputSchema"]["type"] == "object" for t in listed))
        self.assertEqual(self.call("twex_about")[1]["credits"], CREDITS)
        self.assertEqual(self.call("twex_detect_game", mod=self.rex)[1]["game"], "rex")
        self.assertEqual(self.call("twex_campaign", mod=self.rex)[1]["counts"]["factions"], 3)
        bad, res = self.call("twex_sim_run", mod=self.rex, turns=10, seed=2, events=False)
        self.assertFalse(bad)
        self.assertNotIn("events", res)
        self.assertEqual(self.call("twex_sim_batch", mod=self.rex, turns=10, runs=3)[1]["runs"], 3)
        self.assertIn("war_chance", self.call("twex_sim_config")[1])

    def test_errors_are_answers(self):
        self.assertTrue(self.call("twex_campaign", mod=self.tmp.name + "/none")[0])
        bad, res = self.call("twex_sim_run", mod=self.rex, turnz=3)
        self.assertTrue(bad)
        self.assertIn("turnz", res["error"])
        self.assertIn("missing", self.call("twex_campaign")[1]["error"])
        self.assertIn("error", handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "x"}}))
        self.assertIn("error", handle({"jsonrpc": "2.0", "id": 3, "method": "nope"}))
        self.assertIsNone(handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_over_stdio(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": "twex_sim_run", "arguments": {"mod": self.rex, "turns": 5}}}]
        proc = subprocess.run([sys.executable, "-m", "twex", "mcp"], capture_output=True, text=True, timeout=60,
                              input="".join(json.dumps(m) + "\n" for m in msgs) + "not json\n",
                              env={**os.environ, "PYTHONPATH": SRC})
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r.get("id") for r in replies], [1, 2, None])
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "twex")
        self.assertEqual(json.loads(replies[1]["result"]["content"][0]["text"])["turns_run"] > 0, True)
        self.assertEqual(replies[2]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
