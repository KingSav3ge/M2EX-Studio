"""The Forge plugin: its workspace, snapshot import, validation records,
both Forge changeset formats in and out of the Studio, handoffs, and the
tabs in the window.

Set FORGE_SNAPSHOT to a hosted Forge snapshot.json and FORGE_COMPANION to
the Forge's Forge_Map_Companion.mjs to also check against the real files
(the companion needs Node 22.13+)."""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from fixtures import B_RGB, SEA_RGB, make_mod  # noqa: E402
from twit.studio.edit import save  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc  # noqa: E402
from twit.studio.formats import tga  # noqa: E402
from twit.studio.plugins.forge import handoff, mapchange, native, snapshot  # noqa: E402
from twit.studio.plugins.forge.workspace import ForgeError, Validation, WorkItem, Workspace  # noqa: E402
from twit.studio.ui.window import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])
COMMIT = "a" * 40
STRAT = "data/world/maps/campaign/imperial_campaign/descr_strat.txt"
EDU = ("type             Peasants\r\ndictionary       Peasants\r\ncategory         infantry\r\n"
       "soldier          Peasants, 60, 0, 1\r\nstat_health      1, 0\r\nstat_mental      2, normal, untrained\r\n"
       "stat_cost        1, 100, 50, 10, 10, 100, 4, 50\r\n\r\n"
       "type             Spears\r\ndictionary       Spears\r\nsoldier          Spears, 40, 0, 1\r\n"
       "stat_health      1, 0\r\nstat_mental      5, normal, trained\r\nstat_cost        1, 300, 90, 10, 10, 300, 4, 90\r\n")


def b64(d: bytes) -> str:
    return base64.b64encode(d).decode()


def native_change(path: str, before: bytes, after: bytes, encoding="utf-8", bom=False) -> dict:
    sha = lambda d: hashlib.sha256(d).hexdigest()        # noqa: E731
    return {"schema": native.SCHEMA, "editor_version": native.EDITOR_VERSION, "comparison_baseline": COMMIT,
            "engine": "M2EX", "scope": "selected-native-file",
            "file": {"path": path, "encoding": encoding, "bom": bom, "original_bytes": len(before),
                     "original_sha256": sha(before), "output_bytes": len(after), "output_sha256": sha(after),
                     "original_base64": b64(before), "output_base64": b64(after)}}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "ws" / "workspace.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_items_keep_revisions_and_refuse_stale_saves(self):
        ws = Workspace.open(self.path)
        it = ws.save_item(WorkItem("map-fix-1", "Map / geography", title="Fix the coast"), None)
        self.assertEqual(it.revision, 1)
        with self.assertRaises(ForgeError):
            ws.save_item(WorkItem("map-fix-1", "Map / geography"), None)       # already there
        it2 = ws.save_item(WorkItem("map-fix-1", "Map / geography", status="In progress"), 1)
        self.assertEqual(it2.revision, 2)
        with self.assertRaises(ForgeError) as cm:
            ws.save_item(WorkItem("map-fix-1", "Map / geography", status="Done"), 1)
        self.assertIn("changed since it was read", str(cm.exception))
        for bad in (WorkItem("bad id!", "Release"), WorkItem("x", "Release", status="Maybe"),
                    WorkItem("x", "Release", priority="Urgent"), WorkItem("x", "Release", baseline="abc")):
            with self.assertRaises(ForgeError):
                ws.save_item(bad, None)
        again = Workspace.open(self.path)
        self.assertEqual(again.items["map-fix-1"].status, "In progress")
        self.assertEqual(again.items["map-fix-1"].revision, 2)

    def test_validation_needs_a_commit_and_evidence_and_runs_nothing(self):
        ws = Workspace.open(self.path)
        with self.assertRaises(ForgeError):
            ws.record(Validation("", "editor", "passed", "log.txt", "short"))
        with self.assertRaises(ForgeError):
            ws.record(Validation("", "editor", "passed", "", COMMIT))
        with self.assertRaises(ForgeError):
            ws.record(Validation("", "it works", "passed", "log", COMMIT))
        v = ws.record(Validation("", "campaign start", "not run", "", COMMIT))
        self.assertEqual(v.id, "V0001")
        self.assertEqual(len(ws.pending()["validations"]), 1)

    def test_a_bad_file_is_refused_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"format": "something else"}', encoding="utf-8")
        with self.assertRaises(ForgeError):
            Workspace.open(self.path)


def tiny_snapshot(**over) -> dict:
    snap = {"schema_version": 1, "exported_at_utc": "2026-11-14T22:52:48.521Z",
            "repository": "KingSav3ge/Deus-Lo-Vult", "handoff_repository_baseline_sha": "f" * 40,
            "work_board": {"items": [
                {"id": "one", "area": "Release", "status": "Done", "priority": "High", "revision": 3},
                {"id": "two", "area": "Map / geography", "status": "Blocked", "priority": "Critical", "revision": 9}]},
            "faction_registry": {"registry_version": "0.3.0", "items": [
                {"id": "DLVA-0001", "name": "Kingdom of Pamplona / Navarre", "region": "Iberia",
                 "classification": "Kingdom", "start_year": 824, "end_year": 1620, "review_status": "partial_review"},
                {"id": "DLVA-0002", "name": "Kingdom of León", "region": "Iberia", "classification": "Kingdom",
                 "start_year": 910, "end_year": 1230, "review_status": "unreviewed_inherited"}]}}
    snap.update(over)
    return snap


class SnapshotTests(unittest.TestCase):
    def test_merge_keeps_changes_made_here(self):
        ws = Workspace()
        ws.save_item(WorkItem("two", "Map / geography", status="In progress", title="Mine"), None)
        got = snapshot.merge(ws, snapshot.read(json.dumps(tiny_snapshot()).encode()), "snapshot.json")
        self.assertEqual(got, {"added": 1, "updated": 0, "kept": ["two"], "factions": 2})
        self.assertEqual(ws.items["two"].title, "Mine")
        self.assertEqual(ws.items["one"].source, "snapshot")
        self.assertEqual(ws.items["one"].revision, 3)
        self.assertEqual(ws.snapshot["exported_at_utc"], "2026-11-14T22:52:48.521Z")
        self.assertEqual([r["id"] for r in ws.search_factions("leon")], ["DLVA-0002"])     # accents ignored
        self.assertEqual([r["id"] for r in ws.search_factions(year=1500)], ["DLVA-0001"])
        self.assertEqual([i.id for i in ws.pending()["items"]], ["two"])

    def test_not_a_snapshot(self):
        for data in (b"version https://git-lfs.github.com/spec/v1\noid sha256:x\n", b"[]",
                     json.dumps(tiny_snapshot(schema_version=2)).encode(), b"{nope"):
            with self.assertRaises(ForgeError):
                snapshot.read(data)

    @unittest.skipUnless(os.environ.get("FORGE_SNAPSHOT"), "set FORGE_SNAPSHOT to a real snapshot.json")
    def test_the_real_snapshot(self):
        snap = snapshot.read(Path(os.environ["FORGE_SNAPSHOT"]))
        ws = Workspace()
        got = snapshot.merge(ws, snap)
        self.assertEqual(got["added"], snap["work_board"]["coverage"]["exported_rows"])
        self.assertEqual(got["factions"], snap["faction_registry"]["coverage"]["exported_rows"])
        self.assertTrue(ws.query(status="open"))


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.strat = (self.root / STRAT).read_bytes()

    def tearDown(self):
        self.tmp.cleanup()

    def test_allowed_fields_pass_and_are_listed(self):
        after = self.strat.replace(b"denari 10000", b"denari 12500").replace(b"start_date 1180", b"start_date 1170")
        c = native.validate(native_change(STRAT, self.strat, after))
        self.assertEqual(c.fields, [("campaign: Start year", "1180", "1170"), ("slave: Treasury", "10000", "12500")])
        self.assertEqual([n for n, _a, _b in c.diff], [5, 12])

    def test_units_fields(self):
        before = EDU.encode()
        after = before.replace(b"Spears, 40,", b"Spears, 60,").replace(b"1, 100, 50,", b"2, 120, 55,")
        c = native.validate(native_change("data/export_descr_unit.txt", before, after))
        self.assertEqual([f[0] for f in c.fields],
                         ["Peasants: Recruitment turns", "Peasants: Recruitment cost", "Peasants: Upkeep",
                          "Spears: Soldiers"])

    def test_hidden_and_tampered_changes_are_refused(self):
        cases = {
            "hidden": self.strat.replace(b"playable", b"playable\r\n\tengland"),
            "outside a field": self.strat.replace(b"resource gold, 5, 20", b"resource gold, 9, 20"),
            "out of range": self.strat.replace(b"timescale 2.00", b"timescale 5000"),
            "start after end": self.strat.replace(b"start_date 1180", b"start_date 1300"),
        }
        for name, after in cases.items():
            with self.subTest(name), self.assertRaises(ForgeError):
                native.validate(native_change(STRAT, self.strat, after))
        ch = native_change(STRAT, self.strat, self.strat.replace(b"denari 10000", b"denari 1"))
        ch["file"]["output_sha256"] = "0" * 64
        with self.assertRaises(ForgeError):
            native.validate(ch)
        ch = native_change("data/../evil.txt", self.strat, self.strat)
        with self.assertRaises(ForgeError):
            native.validate(ch)

    def test_stale_target_refused(self):
        after = self.strat.replace(b"denari 10000", b"denari 12500")
        c = native.validate(native_change(STRAT, self.strat, after))
        native.check_target(c, self.strat)
        with self.assertRaises(ForgeError):
            native.check_target(c, after)
        native.check_target(c, after, rollback=True)


def paint_pixels(doc, n=3):
    """n pixels of province A on its border, painted B."""
    w = doc.width
    ys = [5, 6, 7][:n]
    x = w // 2 - 1
    idx = np.array([y * w + x for y in ys])
    with doc.step("test paint"):
        doc.put("regions", idx, np.array(B_RGB, np.uint8))
    return [(x, y) for y in ys]


class MapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_mod(Path(self.tmp.name) / "mod")
        self.tga = self.root / "data/world/maps/base/map_regions.tga"

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip_studio_to_forge_to_studio(self):
        doc = MapDoc(self.root)
        spots = paint_pixels(doc)
        change = mapchange.export(doc, COMMIT)
        self.assertEqual(change["folder"], "data/world/maps/base")
        self.assertEqual([(e["x"], e["y"]) for e in change["edits"]], spots)
        self.assertEqual(change["sea_colors"], [list(SEA_RGB)])
        before_disk = self.tga.read_bytes()
        # the same map, fresh from disk: the changeset comes in as one undo step
        fresh = MapDoc(self.root)
        plan = mapchange.check_import(fresh, change)
        self.assertEqual(len(plan.idx), 3)
        self.assertEqual(plan.rows[0][2:], ("A_Province", "B_Province"))
        self.assertEqual(mapchange.apply_import(fresh, plan), 3)
        self.assertEqual(len(fresh.undo_steps), 1)
        self.assertTrue((fresh.layers["regions"].pixels == doc.layers["regions"].pixels).all())
        save.save(fresh, "forge")
        rgb, _ = tga.read(self.tga)
        self.assertTrue((rgb == doc.layers["regions"].pixels).all())
        self.assertNotEqual(self.tga.read_bytes(), before_disk)
        # and the Forge's encoding of the result is the changeset's output
        img = mapchange.decode(before_disk)
        self.assertEqual(hashlib.sha256(mapchange.encode(img, rgb)).hexdigest(), change["map"]["output_sha256"])

    def test_protections(self):
        doc = MapDoc(self.root)
        w = doc.width
        sea_y = doc.height - 1
        for name, (x, y, rgb) in {"sea": (2, sea_y, B_RGB), "marker": (3, 3, B_RGB),
                                  "to sea": (2, 2, SEA_RGB)}.items():
            d = MapDoc(self.root)
            d.put("regions", np.array([y * w + x]), np.array(rgb, np.uint8))
            with self.subTest(name), self.assertRaises(ForgeError):
                mapchange.export(d, COMMIT)
        with self.assertRaises(ForgeError):
            mapchange.export(doc, COMMIT)                    # nothing painted
        paint_pixels(doc)
        with self.assertRaises(ForgeError):
            mapchange.export(doc, "not-a-commit")

    def test_stale_or_tampered_imports_are_refused(self):
        doc = MapDoc(self.root)
        paint_pixels(doc)
        change = mapchange.export(doc, COMMIT)
        bad = json.loads(json.dumps(change))
        bad["map"]["output_sha256"] = "0" * 64
        with self.assertRaises(ForgeError):
            mapchange.check_import(MapDoc(self.root), bad)
        bad = json.loads(json.dumps(change))
        bad["edits"][0]["after_rgb"] = list(SEA_RGB)
        with self.assertRaises(ForgeError):
            mapchange.check_import(MapDoc(self.root), bad)
        # the open map has unsaved region edits
        with self.assertRaises(ForgeError) as cm:
            mapchange.check_import(doc, change)
        self.assertIn("unsaved", str(cm.exception))
        # the file on disk changed since
        save.save(doc, "moved on")
        with self.assertRaises(ForgeError) as cm:
            mapchange.check_import(MapDoc(self.root), change)
        self.assertIn("not the changeset's original", str(cm.exception))

    @unittest.skipUnless(os.environ.get("FORGE_COMPANION") and shutil.which("node"),
                         "set FORGE_COMPANION to Forge_Map_Companion.mjs (needs Node)")
    def test_the_forge_companion_accepts_the_studio_export(self):
        doc = MapDoc(self.root)
        paint_pixels(doc)
        change = mapchange.export(doc, COMMIT)
        work = Path(self.tmp.name) / "companion"
        work.mkdir()
        comp = work / "Forge_Map_Companion.mjs"
        shutil.copyfile(os.environ["FORGE_COMPANION"], comp)
        (work / "change.json").write_text(json.dumps(change), encoding="utf-8")
        base = self.root / "data/world/maps/base"
        for name in ("map_regions.tga", "descr_regions.txt", "descr_terrain.txt"):
            shutil.copyfile(base / name, work / name)
        args = ["--changeset", "change.json", "--input", "map_regions.tga", "--regions", "descr_regions.txt",
                "--terrain", "descr_terrain.txt", "--baseline", COMMIT]
        run = lambda op, out: subprocess.run(["node", str(comp), op, *args, "--output-name", out],   # noqa: E731
                                             cwd=work, capture_output=True, text=True, timeout=120)
        r = run("plan", "review.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        receipt = json.loads(r.stdout)
        self.assertEqual(receipt["changed_pixels"], 3)
        r = run("apply-copy", "edited.tga")
        self.assertEqual(r.returncode, 0, r.stderr)
        edited = (work / "outputs/map-changesets/edited.tga").read_bytes()
        self.assertEqual(hashlib.sha256(edited).hexdigest(), change["map"]["output_sha256"])
        rgb, _ = tga.read(edited)
        self.assertTrue((rgb == doc.layers["regions"].pixels).all())


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = make_mod(base / "mod")
        self.win = MainWindow(base / "config" / "settings.json", plugin_dir=base / "none")
        self.win.open_mod(str(self.root))
        self.win.runner.wait()
        app.processEvents()
        self.forge = self.win.plugin_host.contexts[0].forge
        self.errors = []
        self.win.show_error = lambda m, d="": self.errors.append(m)

    def tearDown(self):
        if self.win.doc is not None:
            self.win.doc.mark_saved()
        self.win.close()
        self.tmp.cleanup()

    def test_workspace_lives_beside_the_settings_not_in_the_mod(self):
        self.assertEqual(self.forge.ws.path, Path(self.tmp.name) / "config/plugin-data/forge/workspace.json")

    def test_attach_the_selection_to_a_work_item(self):
        b = self.forge.board
        self.win._clicked(3, 6)
        app.processEvents()
        self.assertTrue(b.b_attach.isEnabled())
        b.load(None)
        b.f_id.setText("coast-a")
        b.f_title.setText("Check A's coast")
        b.attach()
        b.save()
        it = self.forge.ws.items["coast-a"]
        self.assertEqual(it.selections[0]["format"], "m2ex-studio.selection/1")
        self.assertEqual(it.selections[0]["selection"]["province"], "A_Province")
        self.assertFalse(self.errors)

    def test_selected_owner_searches_the_registry(self):
        snapshot.merge(self.forge.ws, tiny_snapshot())
        self.forge.changed()
        self.win._clicked(3, 6)
        app.processEvents()
        f = self.forge.factions
        self.assertTrue(f.owner.isEnabled())
        f.use_owner()
        self.assertEqual(f.find.text(), "slave")

    def test_native_changeset_through_the_studio_save_and_undo(self):
        strat = self.root / STRAT
        before = strat.read_bytes()
        after = before.replace(b"denari 10000", b"denari 12500")
        path = Path(self.tmp.name) / "change.json"
        path.write_text(json.dumps(native_change(STRAT, before, after)), encoding="utf-8")
        page = self.forge.changesets
        self.assertTrue(page.open_file(path), page.review.toPlainText())
        self.assertIn("slave: Treasury: 10000 -> 12500", page.review.toPlainText())
        self.assertTrue(page.apply())
        self.win.runner.wait()
        app.processEvents()
        self.assertEqual(strat.read_bytes(), after)
        entry = save.history(self.root)[0]
        self.assertIn("Forge changeset applied", entry["label"])
        self.assertEqual(self.win.doc.strat.doc.encode(), after)     # the mod was reopened
        # applying again is stale
        self.assertTrue(page.open_file(path))
        self.assertFalse(page.apply())
        self.assertIn("changed since", self.errors[-1])
        # roll back through the same page, then undo that save in History
        self.assertTrue(page.open_file(path))
        self.assertTrue(page.apply(rollback=True))
        self.win.runner.wait()
        self.assertEqual(strat.read_bytes(), before)
        save.undo_save(self.root, save.history(self.root)[0]["id"])
        self.assertEqual(strat.read_bytes(), after)

    def test_native_changeset_waits_for_unsaved_work(self):
        strat = self.root / STRAT
        before = strat.read_bytes()
        path = Path(self.tmp.name) / "change.json"
        path.write_text(json.dumps(native_change(STRAT, before, before.replace(b"denari 10000", b"denari 1"))),
                        encoding="utf-8")
        paint_pixels(self.win.doc)
        page = self.forge.changesets
        self.assertTrue(page.open_file(path))
        self.assertFalse(page.apply())
        self.assertIn("Save or undo", self.errors[-1])
        self.assertEqual(strat.read_bytes(), before)

    def test_map_changeset_page(self):
        doc = self.win.doc
        paint_pixels(doc)
        change = mapchange.export(doc, COMMIT)
        doc.undo()
        doc.mark_saved()
        path = Path(self.tmp.name) / "map.json"
        path.write_text(json.dumps(change), encoding="utf-8")
        page = self.forge.changesets
        self.assertTrue(page.open_file(path), page.review.toPlainText())
        self.assertIn("A_Province -> B_Province", page.review.toPlainText())
        self.assertTrue(page.apply())
        self.assertTrue(doc.unsaved())
        self.assertEqual(doc.undo_steps[-1].label, "Forge map changeset (3 pixels)")

    def test_refusals_show_in_the_review(self):
        path = Path(self.tmp.name) / "x.json"
        path.write_text('{"schema": "something"}', encoding="utf-8")
        page = self.forge.changesets
        self.assertFalse(page.open_file(path))
        self.assertTrue(page.review.toPlainText().startswith("Refused:"))
        self.assertFalse(page.apply_btn.isEnabled())

    def test_handoff_lists_what_the_hosted_forge_needs(self):
        ws = self.forge.ws
        ws.save_item(WorkItem("studio-forge-plugin", "Studio / tools", status="Done", title="Forge as a plugin"),
                     None)
        ws.record(Validation("", "editor", "passed", "validation/forge-plugin.md", COMMIT,
                             item="studio-forge-plugin"))
        h = self.forge.handoff
        h.area.setText("Studio: Forge plugin")
        h.branch.setText("claude/forge-plugin")
        h.generate()
        a, s = h.out_a.toPlainText(), h.out_b.toPlainText()
        self.assertIn("— Claude — Studio: Forge plugin", a)
        self.assertIn("work item studio-forge-plugin (rev 1)", a)
        self.assertIn("validation V0001 for studio-forge-plugin: editor passed", a)
        self.assertTrue(s.startswith("Handoff from Claude to Codex"))
        self.assertEqual(handoff.forge_records(Workspace()), [])


if __name__ == "__main__":
    unittest.main()
