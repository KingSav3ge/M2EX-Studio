"""The plugin's campaign tools: settings, factions and diplomacy,
characters and armies, resources/forts/watchtowers - each one undo step
through the engine the Campaign, Characters and Objects tabs use."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from fixtures import add_mod_data, make_mod  # noqa: E402
from twex.studio.mcp.server import Server  # noqa: E402

STRAT_REL = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"


class CampaignTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = add_mod_data(make_mod(base / "mod"))
        self.server = Server(base / "config", out=open(os.devnull, "w"))
        self.s = self.server.session
        self.call("studio_open", mod=str(self.root))
        self.disk = (self.root / STRAT_REL).read_bytes()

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

    def strat_text(self) -> str:
        return "\n".join(self.s.doc.strat.doc.lines)

    def test_listed_with_the_other_tools(self):
        names = {t["name"] for t in self.server.tool_list()}
        self.assertTrue({"studio_campaign", "studio_edit_faction", "studio_add_character",
                         "studio_move_object"} <= names)
        self.assertEqual(len(names), 35)

    def test_campaign_settings_and_rosters(self):
        c = self.call("studio_campaign")
        self.assertEqual(c["settings"]["start_date"], "1180 summer")
        self.assertEqual(c["rosters"]["playable"], ["slave"])
        self.assertEqual(c["factions"][0]["name"], "slave")
        self.assertEqual(c["factions"][0]["settlements"], 2)
        self.assertIn("gold", c["resources"])
        r = self.call("studio_edit_campaign", settings={"start_date": "1150 winter", "timescale": "0.50"},
                      flags={"night_battles_enabled": True})
        self.assertEqual(r["settings"]["start_date"], "1150 winter")
        self.assertTrue(r["flags"]["night_battles_enabled"])
        self.assertEqual(self.s.doc.undo_steps[-1].label, "campaign settings (assistant)")
        self.assertIn("Unknown", self.refused("studio_edit_campaign", settings={"weather": "1"}))
        self.assertIn("Not in this campaign", self.refused("studio_edit_campaign",
                                                           rosters={"playable": ["slave", "france"]}))
        self.call("studio_undo")
        self.assertEqual(self.call("studio_campaign")["settings"]["start_date"], "1180 summer")
        self.assertEqual((self.root / STRAT_REL).read_bytes(), self.disk)     # nothing written

    def test_factions_and_diplomacy(self):
        r = self.call("studio_add_faction", name="england", denari=5000)
        self.assertEqual(r["warnings"], [])
        self.assertEqual(r["fields"]["denari"], "5000")
        self.assertEqual(r["roster"], "playable")
        w = self.call("studio_add_faction", name="france", roster="nonplayable")["warnings"]
        self.assertIn("descr_sm_factions.txt", w[0])
        self.assertIn("already", self.refused("studio_add_faction", name="england"))
        r = self.call("studio_edit_faction", name="england", fields={"denari": 7000},
                      standings={"slave": -0.5}, relations={"france": "at_war_with"}, both_ways=True)
        self.assertEqual(r["fields"]["denari"], "7000")
        self.assertEqual(r["standings_towards"], {"slave": -0.5})
        self.assertEqual(r["standings_from"], {"slave": -0.5})
        self.assertEqual(r["relations"], {"france": "at_war_with"})
        self.assertEqual(r["relations_from"], {"france": "at_war_with"})
        r = self.call("studio_edit_faction", name="england", relations={"france": "neutral"})
        self.assertEqual(r["relations"], {})
        self.assertIn("isn't another faction", self.refused("studio_edit_faction", name="england",
                                                             standings={"england": 1}))
        self.call("studio_edit_province", name="A_Province", fields={"owner": "england"})
        gone = self.call("studio_remove_faction", name="england", heir="slave")
        self.assertIn("1 settlement(s) passed to slave", gone["done"][0])
        c = self.call("studio_campaign")
        self.assertNotIn("england", [f["name"] for f in c["factions"]])
        self.assertNotIn("england", self.strat_text())
        self.assertEqual(self.s.doc.owner("A_Province"), "slave")

    def test_characters(self):
        lst = self.call("studio_characters")
        self.assertEqual(lst["total"], 1)
        bob = self.call("studio_character", name="Bob")
        self.assertEqual(bob["kind"], "general")
        self.assertEqual(bob["game"], [4, 20])
        self.assertEqual(bob["tile"], [4, 3])                  # 24-tile map: y from the north
        self.assertEqual(bob["traits"], [["GoodCommander", 1]])
        self.assertEqual(bob["units"][0]["type"], "Peasants")
        r = self.call("studio_edit_character", name="Bob", fields={
            "age": 40, "role": "leader", "traits": [["GoodCommander", 2], ["Brave", 1]],
            "units": [{"type": "Peasants", "exp": 2}, ["Knights", 1, 1, 0]]})
        self.assertEqual(r["age"], 40)
        self.assertEqual(r["role"], "leader")
        self.assertEqual([u["type"] for u in r["units"]], ["Peasants", "Knights"])
        self.assertEqual(r["units"][0]["exp"], 2)
        self.assertTrue(any("Brave" in w for w in r["warnings"]))
        self.assertIn("traits GoodCommander 2, Brave 1", self.strat_text())
        tile = bob["tile"]
        self.assertTrue(self.refused("studio_edit_character", name="Bob", fields={"name": "Bob, the"}))
        self.assertIn("off the", self.refused("studio_edit_character", name="Bob", fields={"tile": [99, 0]}))
        added = self.call("studio_add_character", faction="slave", fields={"name": "Alfred", "kind": "spy"})
        self.assertEqual(added["kind"], "spy")
        self.assertEqual(self.call("studio_characters", faction="slave")["total"], 2)
        added2 = self.call("studio_add_character", faction="slave", fields={"name": "Alfred", "tile": tile})
        self.assertEqual(added2["tile"], tile)
        self.assertIn("nth", self.refused("studio_character", name="Alfred"))
        self.assertEqual(self.call("studio_character", name="Alfred", nth=1)["tile"], tile)
        self.call("studio_remove_character", name="Alfred", nth=0)
        self.assertEqual(self.call("studio_characters", query="alf")["total"], 1)
        steps = len(self.s.doc.undo_steps)
        for _ in range(steps):
            self.call("studio_undo")
        self.assertEqual(self.call("studio_character", name="Bob")["age"], 30)

    def test_characters_stay_off_water_unless_admirals(self):
        d = self.s.doc
        ys, xs = d.water.nonzero()
        sea = [int(xs[0]), int(ys[0])]
        self.assertIn("water", self.refused("studio_edit_character", name="Bob", fields={"tile": sea}))
        r = self.call("studio_edit_character", name="Bob", fields={"tile": sea, "kind": "admiral"})
        self.assertTrue(r["on_water"])
        r = self.call("studio_add_character", faction="slave", fields={"name": "Swimmer", "tile": sea},
                      allow_water=True)
        self.assertTrue(r["on_water"])

    def test_objects(self):
        objs = self.call("studio_objects")
        self.assertEqual(objs["total"], 1)
        gold = objs["objects"][0]
        self.assertEqual(gold["kind"], "resource")
        self.assertEqual(gold["game"], [5, 20])
        d = self.s.doc
        land = next([x, y] for y in range(d.height) for x in range(d.width)
                    if not d.water[y, x] and not objects_here(self, x, y) and
                    int(d.keys[y, x]) not in marker_keys())
        r = self.call("studio_add_object", kind="watchtower", tile=land)
        self.assertIn("watchtower", r["done"])
        self.assertEqual(self.call("studio_objects", kind="watchtower")["total"], 1)
        self.assertIn("type", self.refused("studio_add_object", kind="resource", tile=land))
        self.call("studio_move_object", kind="resource", tile=gold["tile"], to=land)
        self.assertEqual(self.call("studio_objects", area={"tiles": [land]})["total"], 2)
        self.call("studio_delete_object", kind="watchtower", tile=land)
        self.assertEqual(self.call("studio_objects", kind="watchtower")["total"], 0)
        ys, xs = d.water.nonzero()
        self.assertIn("water", self.refused("studio_add_object", kind="fort", tile=[int(xs[0]), int(ys[0])]))
        self.assertIn("No watchtower", self.refused("studio_delete_object", kind="watchtower", tile=land))
        plan = self.call("studio_plan_save")
        self.assertEqual([c["file"] for c in plan["changes"]], [STRAT_REL])
        lines = plan["changes"][0]["lines"]                    # the exact lines the save would change
        self.assertEqual(lines["kind"], "text")
        self.assertTrue(lines["hunks"] and lines["added"] + lines["removed"] > 0)

    def test_save_writes_only_the_campaign(self):
        self.call("studio_edit_faction", name="slave", fields={"denari": 123})
        saved = self.call("studio_save", label="assistant campaign test")
        self.assertEqual(saved["files"], [STRAT_REL])
        self.assertIn(b"denari 123", (self.root / STRAT_REL).read_bytes().replace(b"\t", b" "))
        self.call("studio_undo_save", entry=saved["entry"])
        self.assertEqual((self.root / STRAT_REL).read_bytes(), self.disk)

    def test_check_takes_rule_groups(self):
        self.call("studio_add_object", kind="watchtower", tile=[3, 6])
        st = self.s.doc.strat
        st.doc.set(st.objects[-1].line, "watchtower 99, 99")
        st.parse()
        r = self.call("studio_check", only=["strat"])
        self.assertIn("strat.object_position", {f["rule"] for f in r["findings"]})
        self.assertIn("No rule called stratt", self.refused("studio_check", only=["stratt"]))

    def test_unchecked_names_are_said_so(self):
        (self.root / "data/export_descr_character_traits.txt").unlink()
        r = self.call("studio_edit_character", name="Bob", fields={"traits": [["Anything", 1]]})
        self.assertIn("Couldn't check the traits", " ".join(r["warnings"]))

    def test_needs_a_mod_and_a_campaign(self):
        self.s.doc = None
        self.assertIn("Open a mod first", self.refused("studio_campaign"))


def objects_here(t, x, y):
    from twex.studio.edit import objects
    return objects.objects_at(t.s.doc, x, y)


def marker_keys():
    from twex.studio.game import vocab
    return (vocab.SETTLEMENT_KEY, vocab.PORT_KEY)


if __name__ == "__main__":
    unittest.main()
