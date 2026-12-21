"""REX's campaign_script limits for Rome Remastered style scripts (twex.script.rexlimits)."""
import unittest

from twex import actions
from twex.script import rexlimits

from .test_check import Base

RR_SCRIPT = """script
monitor_event FactionTurnEnd FactionType romans_julii
    for_each settlement in faction gauls
        if SettlementUnderSiege
            console_command create_unit local "barb peltast gaul" 6 0 0 0
        end_if
        for_each character in settlement
            console_command add_trait local Supply 1
        end_for
        console_command create_unit local_settlement "barb peltast gaul" 1 0 0 0
    end_for
    for_each unit in faction gauls
        if UnitType "barb peltast gaul"
            inc_counter peltasts 1
        end_if
    end_for
    if I_TurnNumber > 3 && ( I_CompareCounter a = 1 || I_CompareCounter b = 1 )
        console_command destroy_unit local_character "barb peltast gaul" 1 "soldier_count"
    end_if
end_monitor
monitor_event ScriptPromptCallback
end_monitor
for_each settlement in world
    console_command create_unit local_character "x" 1 0 0 0
end_for
end_script
"""


class Scan(unittest.TestCase):
    def test_every_limit(self):
        got = {f["code"]: f for f in rexlimits.scan(RR_SCRIPT)}
        self.assertEqual(set(got), set(rexlimits.LIMITS))
        self.assertEqual(got["for_each_unit"]["severity"], "fatal")
        self.assertEqual(got["for_each_unit"]["line"], 12)
        self.assertEqual(got["local_target"]["lines"], 3)
        self.assertEqual(got["create_unit_local_in_settlement_loop"]["line"], 5)

    def test_what_rex_reads_is_clean(self):
        ok = ("for_each character in world\n  console_command create_unit local \"x\" 1\nend_for\n"
              "for_each character in faction \"local\"\nend_for\n"
              "if I_TurnNumber > 3 && I_CompareCounter a = 1\nend_if\n"
              "console_command add_hidden_resource local gold\n")
        self.assertEqual(rexlimits.scan(ok), [])


class InCheck(Base):
    def test_rex_mod_flags_and_m2ex_does_not(self):
        rel = "data/world/maps/campaign/imperial_campaign/campaign_script.txt"
        for mod in (self.rex, self.m2):
            (mod / rel).write_text(RR_SCRIPT, encoding="utf-8")
        rex = {f["code"] for f in actions.check(self.rex, only=["script"])["findings"]}
        self.assertIn("script.rex_for_each_unit", rex)
        self.assertIn("script.rex_destroy_unit", rex)
        m2 = {f["code"] for f in actions.check(self.m2, only=["script"])["findings"]}
        self.assertFalse(any(c.startswith("script.rex_") for c in m2), m2)


if __name__ == "__main__":
    unittest.main()


EDB_RR = """tags
{
	temple
}
alias no_other_temple
{
	requires no_building_tagged temple queued
	display_string SMT_NO_SUCH_KEY
}
building rr_temple
{
	tag temple
	tag shrine
	classification religious
	icon religion
	levels rr_temple_a
	{
		rr_temple_a requires no_building_tagged altar and is_toggled "settlement condition"
		{
			capability
			{
				extra_recruitment_points 1
			}
			construction 1
			cost 100
			settlement_min town
			upgrades
			{
			}
		}
	}
	plugins
	{
	}
}
building rr_wall
{
	classification fortification
	levels rr_wall_a
	{
	}
}
building rr_gate
{
	classification moat
	levels rr_gate_a
	{
	}
}
"""


class EdbGrammar(Base):
    def add_edb(self, mod):
        p = mod / "data/export_descr_buildings.txt"
        p.write_bytes(p.read_bytes() + b"\r\n" + EDB_RR.replace("\n", "\r\n").encode())
        (mod / "data/text").mkdir(parents=True, exist_ok=True)
        (mod / "data/text/expanded_bi.txt").write_text("\ufeff{SOME_KEY}\tx\n", encoding="utf-16")

    def test_rex_reads_it_and_checks_it(self):
        self.add_edb(self.rex)
        got = {}
        for f in actions.check(self.rex, only=["buildings"])["findings"]:
            got.setdefault(f["code"], []).append(f["message"])
        self.assertNotIn("buildings.rr_grammar", got)
        self.assertEqual(len(got["buildings.tag_undeclared"]), 2, got)           # tag shrine, no_building_tagged altar
        self.assertIn("buildings.classification_deprecated", got)
        self.assertIn("buildings.classification_unknown", got)
        self.assertIn("buildings.rr_only", got)                                    # is_toggled, extra_recruitment_points
        self.assertIn("buildings.alias_string_missing", got)

    def test_m2ex_is_warned(self):
        self.add_edb(self.m2)
        got = {f["code"] for f in actions.check(self.m2, only=["buildings"])["findings"]}
        self.assertIn("buildings.rr_grammar", got)
        self.assertNotIn("buildings.tag_undeclared", got)


class SwitchFiles(Base):
    def test_rr_switch_files(self):
        d = self.rex / "data"
        (d / "data_controlled_features.json").write_text(
            '{\n  "opaque_black_fow": false,\n  "night_control": "yes",\n  "opaque_black_fog": true\n}\n')
        (d / "data_controlled_variables.json").write_text(
            '{\n  "order_income_bonus_start": 120,\n  "torches_min_sun_angle": 300.0,\n'
            '  "torches_max_sun_angle": 90.0,\n  "torch_angle": 1\n}\n')
        (d / "descr_campaigns.txt").write_text(
            ';; list\n"campaign list":\n[\n\t{\n\t\t"menu": "M",\n\t\t"title": "T",\n\t\t"folder": "imperial_campaign",\n'
            '\t\t"features": { "loyalty": false, "religon": true, },\n\t},\n'
            '\t{\n\t\t"menu": "M2",\n\t\t"folder": "nowhere",\n\t},\n],\n')
        got = {}
        for f in actions.check(self.rex, only=["files"])["findings"]:
            got.setdefault(f["code"], []).append(f)
        for code in ("rr.feature_unknown", "rr.feature_value", "rr.variable_unknown", "rr.variable_value",
                     "rr.variable_unused", "rr.campaign_feature_unknown", "rr.campaign_field",
                     "rr.campaign_folder_missing"):
            self.assertIn(code, got, sorted(got))
        self.assertIn("opaque_black_fow", got["rr.feature_unknown"][0]["message"])     # did you mean
        self.assertEqual(got["rr.feature_unknown"][0]["line"], 4)

    def test_unreadable(self):
        (self.rex / "data" / "descr_campaigns.txt").write_text('"campaign list": [ { "menu": } ]\n')
        got = {f["code"] for f in actions.check(self.rex, only=["files"])["findings"]}
        self.assertIn("rr.unreadable", got)

    def test_faction_groups_are_faction_names(self):
        p = self.rex / "data/export_descr_buildings.txt"
        text = p.read_bytes().decode("latin-1")
        new = text.replace("factions {", "factions { fgroup_test, fgroup_nobody,", 1)
        self.assertNotEqual(new, text)
        p.write_bytes(new.encode("latin-1"))
        (self.rex / "data/descr_faction_groups.txt").write_text("group fgroup_test\n")
        msgs = [f["message"] for f in actions.check(self.rex, only=["buildings"])["findings"]
                if f["code"] == "buildings.faction_unknown"]
        self.assertTrue(msgs and "fgroup_nobody" in msgs[0], msgs)
        self.assertNotIn("fgroup_test", msgs[0])


class ByBuild(unittest.TestCase):
    def test_newer_build_has_fewer_limits(self):
        import datetime
        old = {f["code"] for f in rexlimits.scan(RR_SCRIPT, {"date": datetime.date(2026, 12, 7)})}
        mid = {f["code"] for f in rexlimits.scan(RR_SCRIPT, {"date": datetime.date(2026, 12, 11)})}
        new = {f["code"] for f in rexlimits.scan(RR_SCRIPT, {"date": datetime.date(2026, 12, 12)})}
        self.assertEqual(old, set(rexlimits.LIMITS))
        self.assertEqual(mid, {"for_each_unit", "for_each_character_in_settlement", "condition_group"})
        self.assertEqual(new, {"for_each_character_in_settlement"})
        msg = next(f["message"] for f in rexlimits.scan(RR_SCRIPT) if f["code"] == "for_each_unit")
        self.assertIn("Dec 12 2026", msg)

    def test_build_dates(self):
        self.assertEqual(str(rexlimits.parse_build_date("Dec  4 2026")), "2026-12-04")
        self.assertEqual(str(rexlimits.parse_build_date("2026-12-11")), "2026-12-11")
        self.assertIsNone(rexlimits.parse_build_date("soon"))

    def test_installed_build_is_read_from_rex_exe(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as t:
            game = Path(t)
            (game / "REX.exe").write_bytes(b"MZ....development x64 abcdef123 built Dec 12 2026 ....")
            mod = game / "mods" / "m"
            (mod / "data").mkdir(parents=True)
            b = rexlimits.installed_build(SimpleNamespace(root=mod, base_data=None))
            self.assertEqual((b["commit"], str(b["date"])), ("abcdef123", "2026-12-12"))
