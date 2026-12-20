"""Campaign AI and battle AI (twex/ai): reading, checks, the decision tester, presets, profiles,
battle settings and formations. All on files written here; DLVA, when TWEX_DLVA_MOD names its
live-mod folder, is read too."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.ai import bai, cai, cai_eval, formations, presets, schema
from twex.formats import xmlspan
from twex.formats.text import TextDoc
from twex.mcp import server
from . import fixtures_full as ff

CAI = """<?xml version="1.0"?>
<root>
\t<!-- a note at the top -->
\t<invade_priority_max int="1000"/>
\t<use_cheat_overrides bool="false"/>

\t<faction_ai_label name="default">
\t\t<defend_decisions>
\t\t\t<decision_entry>
\t\t\t\t<min_entry\tstance="AtWar"/>
\t\t\t\t<faction_attitude\tdefense="defend_frontline"/>
\t\t\t</decision_entry>
\t\t\t<decision_entry>
\t\t\t\t<faction_attitude\tdefense="defend_normal"/>
\t\t\t</decision_entry>
\t\t</defend_decisions>
\t\t<invasion_decisions>
\t\t\t<decision_entry>
\t\t\t\t<!-- rivals first -->
\t\t\t\t<min_entry\ttarget_faction="france"/>
\t\t\t\t<max_entry\ttarget_faction="france"/>
\t\t\t\t<faction_attitude\tinvade_priority="100" continue="true"/>
\t\t\t</decision_entry>
\t\t\t<decision_entry>
\t\t\t\t<min_entry\tstance="Neutral" frontline_balance="2.0"/>
\t\t\t\t<max_entry\tstance="Neutral"/>
\t\t\t\t<faction_attitude\tinvade="invade_buildup" invade_priority="400"/>
\t\t\t</decision_entry>
\t\t\t<decision_entry>
\t\t\t\t<faction_attitude\tinvade="invade_none"/>
\t\t\t</decision_entry>
\t\t\t<decision_entry>
\t\t\t\t<min_entry\tstance="AtWar"/>
\t\t\t\t<faction_attitude\tinvade="invade_immediate"/>
\t\t\t</decision_entry>
\t\t</invasion_decisions>
\t</faction_ai_label>

\t<faction_ai_label name="careful">
\t\t<defend_decisions>
\t\t\t<decision_entry>
\t\t\t\t<min_entry\tnum_turns_ceasefire="3" stance="Peaceful"/>
\t\t\t\t<faction_attitude\tdefense="defend_deep" want_peace="yes"/>
\t\t\t</decision_entry>
\t\t</defend_decisions>
\t\t<invasion_decisions>
\t\t\t<decision_entry>
\t\t\t\t<min_entry\tfrontline_balance="3.0"/>
\t\t\t\t<max_entry\tfrontline_balance="1.0" target_faction="nowhere"/>
\t\t\t\t<faction_attitude\tinvade="invade_start"/>
\t\t\t</decision_entry>
\t\t</invasion_decisions>
\t</faction_ai_label>
</root>
"""

BAI = """<config>
    <gta>
        <defend-line>
            <!-- how formed a line must be -->
            <formed-percentage>15.0</formed-percentage>
        </defend-line>
        <attack-battlegroup>
            <formation>my_line</formation>
        </attack-battlegroup>
        <defend-settlement>
            <threat-assessment>
                <sally-out-ratio>2.5</sally-out-ratio>
            </threat-assessment>
        </defend-settlement>
        <attack-settlement>
            <tactics>
                <assault-gate><formation>gate_push</formation></assault-gate>
                <reform><formation>my_line</formation></reform>
            </tactics>
        </attack-settlement>
    </gta>
    <melee-manager>
        <attack-dist-multiplier>3</attack-dist-multiplier>
        <open>
            <infantry>
                <max-engage-dist>
                    <easy>180</easy>
                    <medium>180</medium>
                    <hard>200</hard>
                    <very_hard>220</very_hard>
                </max-engage-dist>
            </infantry>
        </open>
        <retreat-analyser><retreat-counter>100</retreat-counter></retreat-analyser>
        <attack-dist-multipler>2</attack-dist-multipler>
    </melee-manager>
</config>
<variations>
</variations>
"""

FORMS = """; formations for the tests
begin_formation my_line
    defend
    attack
    ai_priority 1.0
    begin_block 0
        unit_type               infantry    1.0
        block_formation         line
        block_relative_pos      0 0.0 0.0
        inter_unit_spacing      0.0
        priority                1.0
    end_block
end_formation

begin_formation gate_push
    attack
    supported_factions england
    begin_block 0
        unit_type               heavy infantry    1.0
        unit_type               skirmisher infantry 0.3
        block_formation         column
        block_relative_pos      0 0.0 0.0
        inter_unit_spacing      0.0
        priority                1.0
    end_block
end_formation
"""


def crlf(s: str) -> bytes:
    return s.replace("\n", "\r\n").encode("latin-1")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.mod = ff.make_m2ex_mod(self.tmp / "m2")
        data = self.mod / "data"
        (data / cai.FILE_M2EX).write_bytes(crlf(CAI))
        (data / bai.FILE).write_bytes(crlf(BAI))
        (data / formations.FILE).write_bytes(crlf(FORMS))
        (data / "descr_religions.txt").write_bytes(b"religions\r\n{\r\n\tcatholic\r\n\tislam\r\n}\r\n")
        self.strat = data / "world/maps/campaign/imperial_campaign/descr_strat.txt"


class Reading(Base):
    def test_labels_and_globals(self):
        db = cai.read(self.mod / "data" / cai.FILE_M2EX)
        self.assertEqual(db.names(), ["default", "careful"])
        lb = db.label("default")
        self.assertEqual((len(lb.defend), len(lb.invasion)), (2, 4))
        self.assertEqual(lb.invasion[0].note, "rivals first")
        self.assertTrue(lb.invasion[0].continues)
        self.assertEqual(db.global_value("invade_priority_max"), 1000)
        self.assertEqual(db.global_value("invade_priority_min"), 50)        # not in the file: the engine's default
        self.assertIs(db.global_value("use_cheat_overrides"), False)

    def test_a_label_round_trips_and_other_text_stays(self):
        db = cai.read(self.mod / "data" / cai.FILE_M2EX)
        d = db.label("default").as_dict()
        text = cai.put_label(db, d)
        again = cai.read_text(text)
        self.assertEqual(again.label("default").as_dict(), d)
        self.assertIn("rivals first", text)
        self.assertEqual(text.split('<faction_ai_label name="careful">')[1],     # the other label untouched
                         db.src.split('<faction_ai_label name="careful">')[1])

    def test_set_global_changes_one_value(self):
        db = cai.read(self.mod / "data" / cai.FILE_M2EX)
        text = cai.set_global(db, "invade_priority_max", 1500)
        self.assertEqual(text.replace('int="1500"', 'int="1000"'), db.src)
        text = cai.set_global(cai.read_text(text), "invade_priority_min", 80)        # a new one
        self.assertEqual(cai.read_text(text).global_value("invade_priority_min"), 80)

    def test_xmlspan_reports_where(self):
        with self.assertRaises(xmlspan.XmlError) as e:
            xmlspan.read("<root>\n<a>\n</root>")
        self.assertEqual(e.exception.line, 3)

    def test_engine_value_rules(self):
        self.assertEqual(schema.atoi("1.5"), 1)
        self.assertEqual(schema.atof("0.5f"), 0.5)
        self.assertEqual(schema.rank("count", "-1"), 2 ** 32 - 1)
        self.assertEqual(schema.rank("bool", "yes"), 0)
        self.assertLess(schema.rank("difficulty", "very_hard"), schema.rank("difficulty", "fair"))


class Deciding(Base):
    def orders(self):
        return cai_eval.Orders({"england": 0, "france": 1, "slave": 2}, {"catholic": 0, "islam": 1})

    def test_first_match_stops_and_continue_adds(self):
        lab = cai.read(self.mod / "data" / cai.FILE_M2EX).label("default").as_dict()
        r = cai_eval.evaluate(lab, {"stance": "Neutral", "frontline_balance": 2.5, "target_faction": "france",
                                    "faction_standing": -0.5}, self.orders(), {"invade_priority_fs_modifier": -400})
        self.assertEqual(r["attitude"]["invade"], "invade_buildup")
        self.assertEqual(r["attitude"]["invade_priority"], 500)                   # 100 (continue) + 400
        self.assertEqual(r["invade_priority_after_globals"], 700)                  # + -0.5 x -400
        self.assertEqual([t["entry"] for t in r["trace"] if t["list"] == "invasion"], [1, 2])

    def test_shadowed_entries(self):
        lab = cai.read(self.mod / "data" / cai.FILE_M2EX).label("default").as_dict()
        self.assertEqual(cai_eval.shadowed(lab, self.orders()), [("invasion", 4, 3)])

    def test_survey_and_compare(self):
        lab = presets.build_label("x", "defensive")
        s = cai_eval.survey(lab, self.orders())
        self.assertEqual(s["situations"], 1728)
        c = cai_eval.compare(lab, presets.build_label("x", "horde"), self.orders())
        self.assertGreater(c["differ"], 100)

    def test_every_preset_reads_cleanly_and_differs(self):
        means = {}
        for name in presets.PRESETS:
            lab = presets.build_label("p_" + name, name, {"hostile_religions": ["islam"]})
            cai._check_label_dict(lab)
            self.assertEqual(cai_eval.shadowed(lab, self.orders()), [], name)
            means[name] = cai_eval.survey(lab, self.orders())["by_stance"]["Neutral"]["mean_invade_priority"]
        self.assertGreater(means["horde"], means["balanced"])
        self.assertGreater(means["balanced"], means["defensive"])

    def test_edit_operations(self):
        lab = cai.read(self.mod / "data" / cai.FILE_M2EX).label("default").as_dict()
        out, said = cai.edit_label(lab, [{"op": "move", "list": "invasion", "index": 3, "to": 2},
                                         {"op": "scale", "field": "invade_priority", "by": 2},
                                         {"op": "target", "faction": "england", "stance": "friend"}])
        self.assertEqual(out["invasion"][2]["attitude"]["invade"], "invade_immediate")
        self.assertEqual(out["invasion"][1]["attitude"]["invade_priority"], "800")
        self.assertEqual(out["defend"][0]["min"]["target_faction"], "england")
        with self.assertRaises(ValueError):
            cai.edit_label(lab, [{"op": "set", "list": "invasion", "index": 0, "part": "min",
                                  "field": "num_turns_ceasefire", "value": 1}])


class Checks(Base):
    def codes(self):
        r = actions.check(self.mod, only=["ai"], limit=0)
        return r, {(f["code"], f["severity"]) for f in r["findings"]}, r["findings"]

    def test_the_rules(self):
        ff.edit(self.strat, "faction\tfrance, balanced napoleon\r\nai_label\t\tdefault",
                "faction\tfrance, craftsmen napoleon backstabber\r\nai_label\t\taggressive")
        _r, codes, found = self.codes()
        for code in [("ai.cai_unknown_field", "warning"), ("ai.cai_bad_value", "error"),
                     ("ai.cai_bad_value", "warning"), ("ai.cai_min_above_max", "error"),
                     ("ai.cai_never_reached", "warning"), ("ai.cai_label_missing", "error"),
                     ("ai.persona_building", "warning"), ("ai.persona_betrayal", "error"),
                     ("ai.bai_bad_value", "warning"), ("ai.bai_unread", "warning"), ("ai.bai_after_root", "note"),
                     ("ai.formation", "error"), ("ai.bai_formation_unknown", "error")]:
            self.assertIn(code, codes)
        text = " ".join(f["message"] for f in found)
        self.assertIn("did you mean num_turns_ceasfire", text)
        self.assertIn("did you mean melee-manager/attack-dist-multiplier", text)
        self.assertIn("'15.0' doesn't convert to int", text)
        self.assertIn("craftsman", text)

    def test_retail_file_is_flagged(self):
        data = self.mod / "data"
        (data / cai.FILE_M2EX).rename(data / cai.FILE_RETAIL)
        _r, codes, _f = self.codes()
        self.assertIn(("ai.cai_retail_name", "warning"), codes)
        out = actions.ai_cai_import_retail(self.mod, do_save=True)
        self.assertTrue((data / cai.FILE_M2EX).is_file())
        self.assertTrue(out["plan"]["notes"])

    def test_a_formation_error_stops_the_rest(self):
        ff.edit(self.mod / "data" / formations.FILE, "begin_formation my_line\r\n    defend",
                "begin_formation my_line\r\n    defend\r\n    supported_factions nobody")
        ffile = formations.read(self.mod / "data" / formations.FILE, "m2ex", {"england", "france", "slave"})
        self.assertEqual(ffile.stopped_at, 4)
        self.assertEqual([f.loaded for f in ffile.formations], [False])
        _r, codes, _f = self.codes()
        self.assertIn(("ai.formations_lost", "error"), codes)

    def test_rex(self):
        rex = ff.make_rex_mod(self.tmp / "rex")
        (rex / "data" / cai.FILE_M2EX).write_bytes(crlf(CAI))
        r = actions.check(rex, only=["ai"], limit=0)
        self.assertIn("ai.rex_unread_file", {f["code"] for f in r["findings"]})
        with self.assertRaises(ValueError):
            actions.ai_cai_label(rex, "default")
        out = actions.ai_assign(rex, ["gauls"], personas={"building": "trader", "troops": "napoleon",
                                                          "betrayal": "loyal"}, do_save=True)
        self.assertTrue(out["saved"])
        self.assertIn("faction\tgauls, trader napoleon loyal", (rex / "data/world/maps/campaign/imperial_campaign/"
                                                                       "descr_strat.txt").read_text("latin-1"))
        with self.assertRaises(ValueError):
            actions.ai_assign(rex, ["gauls"], personas={"troops": "saladin"})       # a Medieval II persona


class Building(Base):
    def test_build_assign_and_undo(self):
        out = actions.ai_cai_build(self.mod, "anglo_expansion", "expansionist", {"max_wars": 2},
                                   factions=["england"], rules=[{"faction": "france", "stance": "rival"}],
                                   do_save=True)
        self.assertTrue(out["saved"])
        self.assertEqual(sorted(c["file"] for c in out["plan"]["changes"]),
                         ["data/descr_campaign_ai_db_ex.xml", "data/world/maps/campaign/imperial_campaign/descr_strat.txt"])
        strat = self.strat.read_text("latin-1")
        self.assertIn("faction\tengland, balanced genghis opportunist", strat)
        self.assertIn("anglo_expansion", strat)
        db = cai.read(self.mod / "data" / cai.FILE_M2EX)
        self.assertIsNotNone(db.label("anglo_expansion"))
        self.assertIn("<!-- rivals first -->", db.src)
        actions.undo(self.mod, out["history_entry"])
        self.assertIsNone(cai.read(self.mod / "data" / cai.FILE_M2EX).label("anglo_expansion"))

    def test_edit_shows_how_behaviour_moved(self):
        out = actions.ai_cai_edit(self.mod, "default", [{"op": "move", "list": "invasion", "index": 3, "to": 2}])
        self.assertGreater(out["behaviour_change"]["differ"], 0)
        self.assertEqual(out["never_reached_after"], [])
        self.assertFalse(out["saved"])

    def test_profiles_go_between_mods(self):
        lib = self.tmp / "lib" / "careful.json"
        actions.ai_cai_build(self.mod, "steady", "defensive", factions=["france"], do_save=True)
        actions.ai_profile_export(self.mod, "steady", lib, notes="for tests", personas_of="france", do_save=True)
        prof = json.loads(lib.read_text("utf-8"))
        self.assertEqual(prof["format"], "twex.cai-profile/1")
        self.assertEqual(prof["personas"]["troops"], "henry")
        other = ff.make_m2ex_mod(self.tmp / "other")
        (other / "data" / cai.FILE_M2EX).write_bytes(crlf(CAI))
        out = actions.ai_profile_import(other, lib, as_name="steady_ally", assign=["england"], do_save=True)
        self.assertTrue(out["saved"])
        self.assertIn("steady_ally", (other / "data/world/maps/campaign/imperial_campaign/descr_strat.txt")
                      .read_text("latin-1"))
        both = actions.ai_cai_compare(self.mod, {"label": "steady"}, {"mod": str(other), "label": "steady_ally"})
        self.assertEqual(both["differ"], 0)

    def test_import_names_missing_factions(self):
        lab = presets.build_label("x", "balanced")
        lab, _ = cai.edit_label(lab, [{"op": "target", "faction": "byzantium", "stance": "rival"}])
        p = self.tmp / "p.json"
        from twex.ai import manage
        p.write_text(json.dumps(manage.cai_profile(lab)), encoding="utf-8")
        with self.assertRaises(ValueError) as e:
            actions.ai_profile_import(self.mod, p)
        self.assertIn("byzantium", str(e.exception))
        out = actions.ai_profile_import(self.mod, p, remap={"byzantium": "france"})
        self.assertTrue(out["plan"]["changes"])

    def test_new_file(self):
        (self.mod / "data" / cai.FILE_M2EX).unlink()
        out = actions.ai_cai_new(self.mod, "merchant", do_save=True)
        db = cai.read(self.mod / "data" / cai.FILE_M2EX)
        self.assertEqual(db.names(), ["default"])
        self.assertEqual(set(db.globals), set(schema.GLOBALS))
        self.assertTrue(out["saved"])


class Battle(Base):
    def test_show_set_fill_and_profiles(self):
        r = actions.ai_bai_show(self.mod)
        by = {x["path"]: x for x in r["settings"]}
        self.assertEqual(by["gta/defend-line/formed-percentage"]["from"], "engine default")
        self.assertEqual(by["gta/defend-settlement/threat-assessment/sally-out-ratio"]["value"], 2.5)
        self.assertIn("melee-manager/retreat-analyser/retreat-counter",
                      [u["path"] for u in r["unread"] if u.get("read_as")])
        out = actions.ai_bai_set(self.mod, {"gta/defend-line/formed-percentage": 75}, fill_difficulties="very_hard",
                                 do_save=True)
        f = bai.read(self.mod / "data" / bai.FILE)
        self.assertEqual(f.leaves["gta/defend-line/formed-percentage"].text, "75")
        self.assertEqual(f.leaves["melee-manager/open/infantry/max-engage-dist/hell"].text, "220.0")
        self.assertIn("<!-- how formed a line must be -->", f.src)
        self.assertTrue(out["saved"])
        with self.assertRaises(ValueError):
            actions.ai_bai_set(self.mod, {"gta/defend-line/formed-percentag": 75})
        out = actions.ai_bai_set(self.mod, preset="aggressive", do_save=True)
        self.assertEqual(bai.report(bai.read(self.mod / "data" / bai.FILE), bai.settings_table())["problems"], [])
        prof = self.tmp / "bai.json"
        actions.ai_bai_profile_export(self.mod, prof, with_formations=True, do_save=True)
        other = ff.make_m2ex_mod(self.tmp / "other")
        (other / "data" / bai.FILE).write_bytes(crlf(BAI))
        (other / "data" / formations.FILE).write_bytes(crlf(FORMS.split("begin_formation gate_push")[0]))
        out = actions.ai_bai_profile_apply(other, prof, do_save=True)
        self.assertIn("formation gate_push added", out["changes"])
        self.assertEqual(sorted(formations.read(other / "data" / formations.FILE).names()), ["gate_push", "my_line"])

    def test_formations_per_faction(self):
        out = actions.ai_formations_edit(self.mod, [
            {"op": "copy", "formation": "my_line", "name": "french_line"},
            {"op": "factions", "formation": "french_line", "factions": ["france"]},
            {"op": "priority", "formation": "french_line", "value": 1.5}], do_save=True)
        self.assertTrue(out["saved"])
        names = [x["name"] for x in actions.ai_formations(self.mod, faction="france")["formations"]]
        self.assertIn("french_line", names)
        self.assertNotIn("gate_push", names)
        self.assertNotIn("french_line", [x["name"] for x in actions.ai_formations(self.mod, faction="england")
                                         ["formations"]])
        with self.assertRaises(ValueError):
            actions.ai_formations_edit(self.mod, [{"op": "factions", "formation": "my_line", "factions": ["nobody"]}])

    def test_rex_formation_vocabulary(self):
        doc = TextDoc.new(FORMS.replace("infantry    1.0", "monster    1.0").splitlines())
        r = formations.parse(doc, "rex")
        self.assertTrue(any("neither a unit class" in p["message"] for p in r.problems))

    def test_the_shipped_settings(self):
        t = bai.settings_table()
        self.assertEqual(len(t), 253)
        self.assertEqual(t["gta/contact-dist"]["default"], 120.0)
        self.assertEqual(t["gta/attack-settlement/tactics/assault-gate/formation"]["type"], "formation")
        self.assertEqual(t["gta/attack-crossing/tactics/assault/phases/phase1/melee-formation"]["type"], "purpose")
        self.assertEqual({p.rsplit("/", 1)[1] for p in t if p.startswith("melee-manager/retreat-analyser/retreat-counter/")},
                         set(schema.DIFFICULTIES))


class Surface(Base):
    def test_mcp_tools_and_cli(self):
        ai_tools = [n for n in server.TOOLS if n.startswith("twex_ai_")]
        self.assertEqual(len(ai_tools), 24)
        r = server.handle({"id": 1, "method": "tools/call", "params": {"name": "twex_ai_cai_explain", "arguments": {
            "mod": str(self.mod), "label": "default", "situation": {"stance": "AtWar"}}}})
        self.assertFalse(r["result"]["isError"])
        self.assertIn("invade_none", r["result"]["content"][0]["text"])    # entry 3 stops it: entry 4 is hidden
        from twex import cli
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["ai", "survey", str(self.mod), "--preset", "horde"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())["situations"], 1728)


@unittest.skipUnless(os.environ.get("TWEX_DLVA_MOD"), "TWEX_DLVA_MOD names DLVA's live-mod folder")
class Dlva(unittest.TestCase):
    def test_reads_and_checks(self):
        mod = os.environ["TWEX_DLVA_MOD"]
        o = actions.ai_overview(mod)
        self.assertGreater(len(o["cai"]["labels"]), 100)
        r = actions.check(mod, only=["ai"], limit=0)
        self.assertEqual(r["counts"]["fatal"], 0)
        s = actions.ai_cai_survey(mod, "default")
        self.assertEqual(s["situations"], 1728)


if __name__ == "__main__":
    unittest.main()


class StalematePeace(unittest.TestCase):
    def test_even_war_asks_for_peace_only_with_the_knob(self):
        from twex.ai import cai_eval, presets
        sit = {"stance": "AtWar", "frontline_balance": 1.0, "military_balance": 1.0, "rand": 0.1}
        plain = cai_eval.evaluate(presets.build_label("x", "balanced"), sit)
        self.assertFalse(plain["attitude"]["want_peace"])
        lab = presets.build_label("x", "balanced", {"stalemate_peace": 0.3})
        self.assertTrue(cai_eval.evaluate(lab, sit)["attitude"]["want_peace"])
        self.assertFalse(cai_eval.evaluate(lab, {**sit, "rand": 0.5})["attitude"]["want_peace"])
        self.assertFalse(cai_eval.evaluate(lab, {**sit, "frontline_balance": 2.0})["attitude"]["want_peace"])
