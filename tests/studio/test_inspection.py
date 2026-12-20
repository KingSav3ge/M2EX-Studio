"""Selected map values are identified from native data, without changing it."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures import make_mod
from test_signed_heights import add_hgt
from twex.studio.edit import inspection
from twex.studio.edit.mapdoc import MapDoc


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.doc = MapDoc(self.root)

    def test_province_and_marker_clicks_name_their_province(self):
        for xy, kind in (((6, 6), "Province"), ((3, 3), "Settlement"), ((28, 15), "Port")):
            with self.subTest(xy=xy):
                info = inspection.tile(self.doc, *xy, "political")
                self.assertIn(kind, info.title)
                self.assertEqual(info.province, "B_Province" if kind == "Port" else "A_Province")
                self.assertIn("slave", dict(info.rows)["Starting owner"])

    def test_named_ground_and_feature_values_are_shown_with_rgb(self):
        info = inspection.tile(self.doc, 6, 6, "ground_types")
        self.assertIn("Fertile medium", info.title)
        self.assertIn("96 160 64", dict(info.rows)["Ground type"])
        layer = self.doc.layers["features"]
        layer.pixels[6, 6] = (0, 0, 255)
        info = inspection.tile(self.doc, 6, 6, "features")
        self.assertIn("River", info.title)

    def test_sea_and_unknown_land_colours_are_not_mislabelled_as_provinces(self):
        info = inspection.tile(self.doc, 4, 20, "regions")
        self.assertIsNone(info.province)
        self.assertIn("Sea", info.title)
        self.doc.keys[6, 6] = 0x123456
        info = inspection.tile(self.doc, 6, 6, "regions")
        self.assertIsNone(info.province)
        self.assertIn("No province", info.title)
        self.assertIn("18 52 86", dict(info.rows)["Region colour"])

    def test_objects_and_characters_use_game_coordinates_not_image_y(self):
        obj = self.doc.strat.objects[0]
        char = self.doc.strat.characters()[0]
        resource = inspection.object_info(self.doc, obj)
        self.assertIn("Resource", resource.title)
        self.assertIn("gold", resource.title)
        self.assertEqual(dict(resource.rows)["Map tile"], "5, 3")
        self.assertEqual(dict(resource.rows)["Game coordinates"], "5, 20")
        character = inspection.character_info(self.doc, char)
        self.assertIn("Bob", character.title)
        self.assertIn("Peasants", dict(character.rows)["Army"])
        self.assertEqual(dict(character.rows)["Faction"], "slave")

    def test_all_colocated_items_are_visible(self):
        text = self.doc.strat
        # Two real parsed campaign entries, on Bob's existing tile.
        text.add_object("resource", 4, 20, "silver")
        info = inspection.tile(self.doc, 4, 3, "political")
        joined = "\n".join(value for _, value in info.rows)
        self.assertIn("silver", joined)
        self.assertIn("Bob", joined)

    def test_signed_height_is_read_from_hgt_and_never_the_tga(self):
        add_hgt(self.root)
        d = MapDoc(self.root)
        info = inspection.tile(d, 8, 6, "heights")
        self.assertIn("Signed height", info.title)
        self.assertIn(f"{d.signed_at(8, 6):.3f}", dict(info.rows)["Height"])
        self.assertIn("map_heights.hgt", dict(info.rows)["Height"])
        (self.root / "data/world/maps/base/map_heights.hgt").write_bytes(b"broken")
        bad = inspection.tile(MapDoc(self.root), 8, 6, "heights")
        self.assertIn("Unreadable signed heights", dict(bad.rows)["Height"])
        self.assertNotIn("70 / 255", dict(bad.rows)["Height"])

    def test_outside_click_does_not_wrap_to_last_array_row(self):
        for x, y in ((-1, 0), (0, -1), (32, 0), (0, 24)):
            self.assertIsNone(inspection.tile(self.doc, x, y, "regions"))

    def test_inspection_keeps_native_files_and_undo_stack_unchanged(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        for view in ("political", "regions", "heights", "features", "ground_types", "climates"):
            inspection.tile(self.doc, 6, 6, view)
        inspection.province(self.doc, "A_Province")
        self.assertFalse(self.doc.unsaved())
        self.assertFalse(self.doc.undo_steps)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_plugin_context_contains_only_selected_description_and_project_identity(self):
        info = inspection.tile(self.doc, 6, 6, "ground_types")
        context = inspection.context(self.doc, info)
        self.assertEqual(context["format"], "m2ex-studio.selection/1")
        self.assertEqual(context["mod"], "mod")
        self.assertEqual(context["map_size"], [32, 24])
        self.assertEqual(context["selection"]["province"], "A_Province")
        self.assertEqual(context["selection"]["title"], info.title)
        self.assertEqual(context["selection"]["fields"][0], {"label": "Map tile", "value": "6, 6"})
        self.assertNotIn(str(self.root), str(context))
        self.assertFalse(self.doc.unsaved())


if __name__ == "__main__":
    unittest.main()
