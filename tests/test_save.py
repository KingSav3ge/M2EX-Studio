import json
from pathlib import Path
import tempfile
import unittest

from twit import save
from twit.save import FileChange, SaveError, SavePlan


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "mod"
        (self.root / "data" / "world").mkdir(parents=True)
        (self.root / "data" / "a.txt").write_bytes(b"one\r\n")
        (self.root / "data" / "b.txt").write_bytes(b"two\r\n")

    def tearDown(self):
        self.tmp.cleanup()

    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in sorted(self.root.rglob("*"))
                if p.is_file() and ".twex" not in p.parts}

    def test_plan_shows_only_what_would_change(self):
        p = save.plan_files(self.root, {"data/a.txt": b"ONE\r\n", "data/b.txt": b"two\r\n", "data/new/c.txt": b"3",
                                        "data/gone.txt": None}, why={"data/a.txt": "capitals"})
        self.assertEqual([(c.rel, c.action, c.why) for c in p.changes],
                         [("data/a.txt", "write", "capitals"), ("data/new/c.txt", "create", "")])
        self.assertEqual(p.summary(), "1 file changed, 1 new")
        self.assertEqual(self.files(), {"data/a.txt": b"one\r\n", "data/b.txt": b"two\r\n"})   # planning wrote nothing
        empty = save.plan_files(self.root, {"data/a.txt": b"one\r\n"})
        self.assertTrue(empty.empty())
        self.assertEqual(empty.summary(), "Nothing to save.")
        with self.assertRaises(SaveError):
            save.apply(empty)

    def test_save_backs_up_and_undo_puts_everything_back(self):
        before = self.files()
        entry = save.apply(save.plan_files(self.root, {"data/a.txt": b"ONE\r\n", "data/new/c.txt": b"3",
                                                       "data/b.txt": None}, label="first"))
        self.assertEqual(self.files(), {"data/a.txt": b"ONE\r\n", "data/new/c.txt": b"3"})
        self.assertEqual((entry["number"], entry["label"]), (1, "first"))
        folder = self.root / save.HISTORY_DIR / entry["id"]
        self.assertEqual((folder / "before" / "data" / "a.txt").read_bytes(), b"one\r\n")
        self.assertEqual((folder / "before" / "data" / "b.txt").read_bytes(), b"two\r\n")
        self.assertEqual(json.loads((folder / "save.json").read_text())["files"][0]["rel"], "data/a.txt")
        self.assertEqual([e["id"] for e in save.history(self.root)], [entry["id"]])
        self.assertEqual(save.undo_conflicts(self.root, entry["id"]), [])
        self.assertEqual(list(self.root.rglob("*" + save.TMP_SUFFIX)), [])

        undo = save.undo_save(self.root, entry["id"])
        self.assertEqual(self.files(), before)
        self.assertEqual((undo["number"], undo["label"]), (2, "undo first (save 1)"))
        self.assertEqual([e["number"] for e in save.history(self.root)], [2, 1])
        save.undo_save(self.root, undo["id"])                  # an undo can itself be undone
        self.assertEqual(self.files(), {"data/a.txt": b"ONE\r\n", "data/new/c.txt": b"3"})

    def test_undo_reports_files_changed_since(self):
        entry = save.apply(save.plan_files(self.root, {"data/a.txt": b"ONE\r\n", "data/b.txt": None}))
        (self.root / "data" / "a.txt").write_bytes(b"edited by hand\r\n")
        (self.root / "data" / "b.txt").write_bytes(b"came back\r\n")
        self.assertEqual(save.undo_conflicts(self.root, entry["id"]), ["data/a.txt", "data/b.txt"])
        with self.assertRaises(SaveError):
            save.undo_conflicts(self.root, "0099-nothing")

    def test_refuses_paths_outside_the_mod(self):
        outside = Path(self.tmp.name) / "outside.txt"
        for rel in ("../outside.txt", str(outside), "data/../../outside.txt", "", ".twex/history/x", "C:/x.txt",
                    "data\\x.txt"):
            with self.assertRaises(SaveError, msg=rel):
                save.plan_files(self.root, {rel: b"x"})
            plan = SavePlan(self.root, "bad", [FileChange("data/ok.txt", "create", b"ok"),
                                               FileChange(rel, "create", b"x")])
            with self.assertRaises(SaveError, msg=rel):
                save.apply(plan)
        self.assertFalse(outside.exists())
        self.assertFalse((self.root / "data" / "ok.txt").exists(), "a refused plan writes none of its files")
        self.assertEqual(save.history(self.root), [])

    def test_refuses_a_link_that_leads_out_of_the_mod(self):
        away = Path(self.tmp.name) / "away"
        away.mkdir()
        try:
            (self.root / "data" / "link").symlink_to(away, target_is_directory=True)
        except OSError:
            self.skipTest("no symbolic links here")
        with self.assertRaises(SaveError):
            save.plan_files(self.root, {"data/link/x.txt": b"x"})
        self.assertEqual(list(away.iterdir()), [])

    def test_legacy_heights_are_not_saved_beside_signed_heights(self):
        base = self.root / "data" / "world" / "maps" / "base"
        base.mkdir(parents=True)
        (base / "map_heights.hgt").write_bytes(b"signed")
        plan = save.plan_files(self.root, {"data/world/maps/base/map_heights.tga": b"legacy"})
        with self.assertRaises(SaveError):
            save.apply(plan)
        self.assertFalse((base / "map_heights.tga").exists())

    def test_undo_removes_a_compiled_map_built_since(self):
        base = self.root / "data" / "world" / "maps" / "base"
        base.mkdir(parents=True)
        (base / "descr_regions.txt").write_bytes(b"old\r\n")
        entry = save.apply(save.plan_files(self.root, {"data/world/maps/base/descr_regions.txt": b"new\r\n"}))
        (base / "map.rwm").write_bytes(b"built by the game from the new map")
        plan = save.undo_plan(self.root, entry["id"])
        self.assertEqual([(c.rel, c.action) for c in plan.changes],
                         [("data/world/maps/base/descr_regions.txt", "write"),
                          ("data/world/maps/base/map.rwm", "delete")])
        save.apply(plan)
        self.assertFalse((base / "map.rwm").exists())
        self.assertEqual((base / "descr_regions.txt").read_bytes(), b"old\r\n")


if __name__ == "__main__":
    unittest.main()
