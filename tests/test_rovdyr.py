"""The rules, triage steps and agents taken from Rovdyr's notes for A World in
Total War (written in this project's words): each rule on the whole test mod
(silent) and then broken one way at a time."""
import codecs
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from twit import actions, agents, diagnose
from twit.formats import modeldb
from twit.formats.tga import Image, write_tga
from twit.mcp.server import handle

from . import fixtures, fixtures_full as ff

DATA = "data"
BASE = "data/world/maps/base"
STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


def utf16(text: str) -> bytes:
    return codecs.BOM_UTF16_LE + text.encode("utf-16-le")


def modeldb_text(name_len=None, path="unit_models/_units/peasant/peasant_lod0.mesh") -> str:
    n = len("Peasants") if name_len is None else name_len
    tex = "unit_models/_units/peasant/textures/peasant_england.texture"
    return ("22 serialization::archive 3 0 0 0 0 2 0 0\n"
            "5 blank 1 1 4 None 0 0 0 0 0 0 0 0 0 0 0 0 0\n"
            f"{n} Peasants 1 1 \n{len(path)} {path} 6400 \n1 7 england "
            f"{len(tex)} {tex} "
            "10 my texture 0 \n0.69999999 -1.#QNAN0 1e-005\n")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m2 = ff.make_m2ex_mod(self.tmp / "m2")

    def put(self, rel: str, data) -> Path:
        p = self.m2 / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode("cp1252"))
        return p

    def findings(self, **kw):
        return actions.check(self.m2, limit=0, **kw)["findings"]

    def codes(self, **kw):
        return {f["code"] for f in self.findings(**kw)}

    def assertClean(self):
        rep = actions.check(self.m2, limit=0)
        self.assertEqual((rep["counts"]["fatal"], rep["counts"]["error"]), (0, 0), rep["findings"])


class Units(Base):
    def test_mounts_and_projectiles(self):
        self.put("data/descr_mount.txt", "type\t\t\t\tbarded horse\r\nclass horse\r\n\r\ntype camel\r\n")
        self.put("data/descr_projectile.txt", "projectile arrow\r\n{\r\n}\r\nprojectile javelin\r\n")
        self.assertClean()
        # the engine reads a unit's mount line after its soldier line (twit check: ex.unit_line_order)
        ff.edit(self.m2 / "data/export_descr_unit.txt", "soldier          Peasants, 60, 0, 0.8",
                "soldier          Peasants, 60, 0, 0.8\r\nmount            barded   horse")
        ff.edit(self.m2 / "data/export_descr_unit.txt", "4, 1, no, 0, 0, melee", "4, 1, javelin, 35, 2, thrown")
        self.assertClean()
        ff.edit(self.m2 / "data/export_descr_unit.txt", "barded   horse", "flying horse")
        ff.edit(self.m2 / "data/export_descr_unit.txt", "4, 1, javelin", "4, 1, rocket")
        got = {f["code"]: f for f in self.findings()}
        self.assertEqual(got["units.mount_unknown"]["severity"], "fatal")
        self.assertIn("flying horse", got["units.mount_unknown"]["message"])
        self.assertIn("rocket", got["units.projectile_unknown"]["message"])
        self.assertEqual(got["units.projectile_unknown"]["file"], "data/export_descr_unit.txt")

    def test_cards_and_info_pictures(self):
        self.put("data/ui/units/england/#Peasants.tga", b"x")
        got = [f for f in self.findings() if f["code"] in ("units.card_missing", "units.info_missing")]
        cards = [f for f in got if f["code"] == "units.card_missing" and "'Peasants'" in f["message"]]
        self.assertIn("france", cards[0]["message"])
        self.assertNotIn("england,", cards[0]["message"])
        self.assertTrue(any(f["code"] == "units.info_missing" and "england" in f["message"] for f in got))
        for fac in ("france", "slave"):
            self.put(f"data/ui/units/{fac}/#Peasants.tga", b"x")
        for fac in ff.M2_FACTIONS:
            self.put(f"data/ui/unit_info/{fac}/Peasants_info.tga", b"x")
        self.assertFalse([f for f in self.findings() if "'Peasants'" in f["message"] and "_missing" in f["code"]])

    def test_no_cards_folder_means_no_card_check(self):
        self.assertFalse({"units.card_missing", "units.info_missing"} & self.codes())


class ModelDb(Base):
    def test_reader(self):
        sc = modeldb.scan(modeldb_text())
        self.assertTrue(sc.header_ok)
        self.assertEqual((sc.declared_entries, sc.bad), (2, []))
        self.assertIn(("unit_models/_units/peasant/peasant_lod0.mesh", 4), sc.paths)
        bad = modeldb.scan(modeldb_text(name_len=9)).bad
        self.assertEqual((bad[0].text, bad[0].given, bad[0].actual, bad[0].line), ("Peasants", 9, 8, 3))
        self.assertEqual(modeldb.scan("21 serialization::archive 3").header_ok, False)
        self.assertTrue(modeldb.scan("22 serialization::archive 3 0 0 0 0 1 0 0\n5 blank 1 1 oops").bad)

    def test_rules(self):
        db = self.put("data/unit_models/battle_models.modeldb", modeldb_text())
        self.assertNotIn("modeldb.length_wrong", self.codes())
        # the soldier model of every unit must be there; the fixture's units use their own names
        self.put("data/unit_models/_units/peasant/peasant_lod0.mesh", b"x")
        self.assertIn("modeldb.file_missing", self.codes())   # the texture isn't there
        db.write_bytes(modeldb_text(name_len=12).encode())
        got = [f for f in self.findings() if f["code"] == "modeldb.length_wrong"]
        self.assertEqual((got[0]["severity"], got[0]["line"]), ("fatal", 3))
        db.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:00\nsize 9\n")
        self.assertIn("modeldb.not_fetched", self.codes())
        db.write_bytes(b"21 serialization::archive 3 0 0 0 0 1 0 0\n")
        self.assertIn("modeldb.header", self.codes(only=["models"]))

    def test_models_group_exists(self):
        from twit.check import groups
        self.assertIn("models", groups())


class Text(Base):
    def test_keys_twice(self):
        self.put("data/text/expanded.txt", utf16("{ENGLAND}England\r\n{FRANCE}France\r\n{england}England again\r\n"))
        f = [f for f in self.findings() if f["code"] == "text.key_twice"][0]
        self.assertEqual((f["line"], f["severity"]), (3, "warning"))

    def test_stale_strings_bin_and_its_fix(self):
        txt = self.m2 / "data/text/export_units.txt"
        b = self.put("data/text/export_units.txt.strings.bin", b"bin")
        old = time.time() - 3600
        os.utime(b, (old, old))
        got = {f["code"]: f for f in self.findings()}
        self.assertEqual(got["text.strings_bin_stale"]["fix"], "text.delete_stale_bins")
        plan = actions.fix(self.m2, ["text.delete_stale_bins"])
        self.assertEqual([c["action"] for c in plan["plan"]["changes"]], ["delete"])
        self.assertTrue(b.is_file())
        actions.fix(self.m2, ["text.delete_stale_bins"], None, None, None, True)
        self.assertFalse(b.is_file())
        self.assertTrue(txt.is_file())


class Regions(Base):
    def test_names(self):
        rp = self.m2 / BASE / "descr_regions.txt"
        ff.edit(rp, "Deltatown", "Delta town")
        got = {f["code"] for f in self.findings()}
        self.assertIn("regions.name_unsafe", got)
        ff.edit(rp, "Delta_Province", "Gamma_Province")
        self.assertIn("regions.name_twice", self.codes())

    def test_display_names(self):
        keys = "".join(f"{{{n}_Province}}{n}\r\n{{{n}town}}{n} Town\r\n" for n in fixtures.COLOURS)
        self.put("data/text/imperial_campaign_regions_and_settlement_names.txt", utf16(keys))
        self.assertNotIn("regions.display_missing", self.codes())
        self.put("data/text/imperial_campaign_regions_and_settlement_names.txt",
                 utf16(keys.replace("{Betatown}Beta Town\r\n", "")))
        f = [f for f in self.findings() if f["code"] == "regions.display_missing"]
        self.assertEqual(len(f), 1)
        self.assertIn("Betatown", f[0]["message"])


class BuildingsStratFactions(Base):
    def test_building_names(self):
        self.put("data/text/export_buildings.txt", utf16("{wooden_pallisade}Palisade\r\n"
                                                         "{wooden_wall_northern}Wall\r\n"))
        self.assertNotIn("buildings.name_missing", self.codes())
        self.put("data/text/export_buildings.txt", utf16("{wooden_pallisade}Palisade\r\n"))
        f = [f for f in self.findings() if f["code"] == "buildings.name_missing"][0]
        self.assertIn("wooden_wall", f["message"])

    def test_settlement_level(self):
        ff.edit(self.m2 / STRAT, "level large_town", "level metropolis")
        f = [f for f in self.findings() if f["code"] == "strat.settlement_level_unknown"][0]
        self.assertEqual(f["severity"], "fatal")

    def test_character_names(self):
        self.put("data/descr_names.txt", "faction: england\n\tcharacters\n\t\tWilliam\nfaction: slave\n")
        f = [f for f in self.findings() if f["code"] == "factions.no_names"][0]
        self.assertIn("france", f["message"])
        self.assertNotIn("england", f["message"])


class Map(Base):
    def test_heights_size(self):
        heights = self.m2 / BASE / "map_heights.tga"
        write_tga(heights, Image(2 * fixtures.W + 1, 2 * fixtures.H + 1, bytes(3 * (2 * fixtures.W + 1) * (2 * fixtures.H + 1))))
        self.assertNotIn("map.heights_size", self.codes())
        write_tga(heights, Image(2 * fixtures.W, 2 * fixtures.H, bytes(3 * 4 * fixtures.W * fixtures.H)))
        f = [f for f in self.findings() if f["code"] == "map.heights_size"][0]
        self.assertIn(f"{2 * fixtures.W + 1} x {2 * fixtures.H + 1}", f["message"])

    def _map_with_port(self, x, y):
        img = fixtures._map()
        rgb = bytearray(img.rgb)
        i = (y * img.width + x) * 3
        rgb[i:i + 3] = b"\xff\xff\xff"
        write_tga(self.m2 / BASE / "map_regions.tga", Image(img.width, img.height, bytes(rgb)))

    def test_ports_touch_the_sea(self):
        self._map_with_port(2, 5)            # just above the sea
        self.assertNotIn("map.port_dry", self.codes())
        self._map_with_port(2, 1)            # inland
        self.assertIn("map.port_dry", self.codes())

    def test_stale_rwm_and_its_fix(self):
        rwm = self.put(BASE + "/map.rwm", b"compiled")
        old = time.time() - 3600
        os.utime(rwm, (old, old))
        f = [f for f in self.findings() if f["code"] == "map.rwm_stale"][0]
        self.assertEqual(f["fix"], "map.delete_rwm")
        done = actions.fix(self.m2, ["map.delete_rwm"], None, None, None, True)
        self.assertTrue(done["saved"])
        self.assertFalse(rwm.is_file())
        actions.undo(self.m2, done["history_entry"])
        self.assertTrue(rwm.is_file())
        os.utime(rwm, None)
        self.assertNotIn("map.rwm_stale", self.codes())


LOG = """12:00:00.100 [system.rpt] [always] development x64 0123abcd4567
12:00:01.000 [data.err] [error] unrecognized unit type 'Galleon' in data/world/maps/campaign/imperial_campaign/descr_strat.txt, at line 40
12:00:02.000 [game.script] [warning] the script waited for an event
12:00:03.000 [data.err] [error] Couldn't load battle_models.modeldb: bad string length for skeleton fs_spearman
"""


class Diagnose(Base):
    def test_last_error_is_the_last_one(self):
        from twit import gamelog
        last = diagnose.last_error(gamelog.parse(LOG))
        self.assertIn("modeldb", last["message"])
        self.assertEqual(last["log_line"], 4)
        only_script = diagnose.last_error(gamelog.parse(LOG.splitlines()[2] + "\n"))
        self.assertEqual(only_script["channel"], "game.script")

    def test_suspects_ranked_with_tests(self):
        from twit import gamelog
        last = diagnose.last_error(gamelog.parse(LOG))
        log_rep = {"problems": [{"level": "error", "message": "Couldn't load battle_models.modeldb"}],
                   "crash": {"summary": ["The game crashed.", "It was loading battle models (battle_models.modeldb)."]},
                   "counts": {"error": 1}}
        got = diagnose.suspects(last, log_rep, None)
        self.assertEqual(got[0]["area"], "battle_models")
        self.assertTrue(all(s["test"] for s in got))
        self.assertLessEqual(len(got), 3)
        self.assertTrue(any("crash report" in w for w in got[0]["evidence"]))

    def test_trace_advice_when_the_log_is_thin(self):
        d = diagnose.diagnose(None, {"crash": {"summary": ["The game crashed.", "In WORLD_MAP::load (map.cpp(10))",
                                                         "It was reading the campaign map."]}, "counts": {}},
                              None, Path("mymod.cfg"))
        self.assertTrue(any("level = * trace" in a and "mymod.cfg" in a for a in d["advice"]))
        self.assertEqual(d["suspects"][0]["area"], "campaign_map")

    def test_triage_carries_the_diagnosis(self):
        ff.edit(self.m2 / STRAT, "unit\t\tCog", "unit\t\tGalleon")
        log = self.tmp / "system.log.txt"
        log.write_text(LOG.splitlines()[0] + "\n" + LOG.splitlines()[1] + "\n")
        rep = actions.triage(self.m2, log=log)
        self.assertIn("Galleon", rep["diagnosis"]["last_error"]["message"])
        self.assertIn(rep["diagnosis"]["suspects"][0]["area"], ("units", "regions", "campaign_map"))
        self.assertTrue(any(t.startswith("Likeliest cause") for t in rep["do_first"]))


class Agents(Base):
    """The M2EX modding agent (twit-agent by KingSav3ge / Ian Cameron), which replaced the nine twit-* agents."""

    def test_the_lead_and_its_helpers(self):
        got = agents.available()
        self.assertEqual(len(got), 33)
        self.assertEqual((got[0]["name"], got[0]["role"]), ("twit-modder", "lead"))
        self.assertEqual({a["role"] for a in got[1:]}, {"helper"})
        names = {a["name"] for a in got}
        for old in ("validator", "crash-debugger", "cartographer", "strat-planner", "roster-merger",
                    "modeldb-surgeon", "unit-balancer", "text-localizer", "art-director"):
            self.assertIn("twit-" + old, names)          # Rovdyr's nine, carried on as helpers
        self.assertTrue({"twit-script-author", "twit-engine-builder", "twit-ai-tuner", "twit-engine-settings",
                         "twit-unit-features", "twit-senate-designer", "twit-sim-analyst", "twit-ui-designer",
                         "twit-release-packager", "twit-porter", "twit-cai-designer", "twit-bai-designer"} <= names)
        for a in got:
            self.assertTrue(a["description"], a)
        self.assertEqual(agents.version(), "1.7.4")
        self.assertFalse(list(Path(agents.__file__).parent.glob("*.md")))   # the old loose agents are gone

    def test_every_twit_tool_the_agent_names_is_served(self):
        import re
        from twit.mcp.server import TOOLS
        named = set()
        for p in agents.PLUGIN.rglob("*.md"):
            named |= set(re.findall(r"\btwit_[a-z_]+[a-z]\b", p.read_text("utf-8")))
        named.discard("twit_launch")
        self.assertEqual(sorted(named - set(TOOLS)), [])

    def test_install_is_a_plan_then_a_save(self):
        proj = self.tmp / "project"
        proj.mkdir()
        dry = actions.agents_install(proj)
        self.assertFalse(dry["saved"])
        rels = [c["file"] for c in dry["plan"]["changes"]]
        self.assertEqual(len([r for r in rels if r.startswith(".claude/agents/")]), 33)
        self.assertIn(".claude/skills/twit-modding/SKILL.md", rels)
        self.assertFalse((proj / ".claude").exists())
        done = actions.agents_install(proj, ["twit-validator"], do_save=True)
        self.assertTrue((proj / ".claude/agents/twit-validator.md").is_file())
        self.assertTrue((proj / ".claude/skills/twit-modding/references/data-files.md").is_file())
        self.assertEqual(done["agents"], ["twit-validator"])
        self.assertIn("Nothing would change", actions.agents_install(proj, ["twit-validator"])["note"])
        with self.assertRaises(ValueError):
            actions.agents_install(proj, ["nobody"])

    def test_plugin_folder(self):
        dest = self.tmp / "twit-agent"
        dry = actions.agents_plugin(dest)
        self.assertFalse(dry["saved"])
        self.assertFalse(dest.exists())
        rels = {c["file"] for c in dry["plan"]["changes"]}
        for rel in (".claude-plugin/marketplace.json", "plugins/twit-agent/.claude-plugin/plugin.json",
                    "plugins/twit-agent/hooks/guard.py", "plugins/twit-agent/agents/twit-modder.md",
                    "managed-agent/agents/twit-modding-agent.md", "TWEX-FEEDBACK.md"):
            self.assertIn(rel, rels)
        done = actions.agents_plugin(dest, do_save=True)
        self.assertTrue(done["saved"])
        self.assertEqual((dest / "plugins/twit-agent/hooks/guard.py").read_bytes(),
                         (agents.PLUGIN / "hooks/guard.py").read_bytes())
        self.assertIn("claude plugin install twit-agent@tidemarch-local", done["then"])

    def test_mcp_and_cli(self):
        reply = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                        "params": {"name": "twit_agents_list", "arguments": {}}})
        body = json.loads(reply["result"]["content"][0]["text"])
        self.assertEqual((len(body["agents"]), body["lead"]), (33, "twit-modder"))
        from twit.cli import main
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["agents", "install", str(self.tmp), "--only", "twit-validator,twit-cartographer"])
        self.assertEqual(code, 0)
        changes = json.loads(out.getvalue())["plan"]["changes"]
        self.assertEqual(len([c for c in changes if c["file"].startswith(".claude/agents/")]), 2)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["agents", "plugin", str(self.tmp / "plug")])
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(out.getvalue())["saved"])


if __name__ == "__main__":
    unittest.main()
