"""The Forge inbox: Codex's Forge work coming into the Studio, from the
command line (twit map forge-inbox) and in the window's Inbox tab."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication  # noqa: E402

from fixtures import B_RGB, make_mod  # noqa: E402
from twit.studio.edit import save  # noqa: E402
from twit.studio.edit.mapdoc import MapDoc  # noqa: E402
from twit.studio.formats import tga  # noqa: E402
from twit.studio.plugins.forge import inbox, mapchange  # noqa: E402
from twit.studio.plugins.forge.workspace import WorkItem, Workspace  # noqa: E402
from twit.studio.ui.window import MainWindow  # noqa: E402
from test_forge import COMMIT, STRAT, native_change, paint_pixels, tiny_snapshot  # noqa: E402

app = QApplication.instance() or QApplication([])


def package(**over) -> dict:
    p = {"format": inbox.FORMAT, "from": "Codex", "created_utc": "2026-11-29T21:00:00Z",
         "note": "coast work from the Forge",
         "items": [{"id": "coast-a", "area": "Map / geography", "status": "In progress", "priority": "High",
                    "revision": 4, "title": "Province A's coast"}],
         "validations": [{"check": "editor", "outcome": "passed", "evidence": "validation/coast-a.md",
                          "baseline": COMMIT, "item": "coast-a"}],
         "changesets": [], "handoff": "Handoff from Codex to Claude\nArea: map."}
    p.update(over)
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = make_mod(base / "mod")
        self.config = base / "config"
        self.data = self.config / "plugin-data" / "forge"
        self.box = inbox.folder(self.data)
        self.box.mkdir(parents=True)
        self.ws = Workspace.open(self.data / "workspace.json")
        self.logs = []

    def tearDown(self):
        self.tmp.cleanup()

    def drop(self, name, obj) -> Path:
        p = self.box / name
        p.write_text(json.dumps(obj), encoding="utf-8")
        return p

    def run_inbox(self, apply=False) -> int:
        return inbox.process(self.ws, self.box, self.root, apply=apply, log=self.logs.append)

    def receipt(self, where, name) -> dict:
        return json.loads((self.box / where / (Path(name).stem + ".receipt.json")).read_text(encoding="utf-8"))

    def map_change(self) -> dict:
        doc = MapDoc(self.root)
        paint_pixels(doc)
        return mapchange.export(doc, COMMIT)


class Headless(Base):
    def test_records_come_straight_in(self):
        self.drop("records.json", package())
        self.assertEqual(self.run_inbox(), 0)
        it = self.ws.items["coast-a"]
        self.assertEqual((it.source, it.revision, it.title), ("forge", 4, "Province A's coast"))
        self.assertEqual(self.ws.validations[0].source, "forge")
        self.assertEqual(self.ws.pending(), {"items": [], "validations": []})     # nothing to send back
        self.assertEqual(self.ws.received[0]["handoff"], "Handoff from Codex to Claude\nArea: map.")
        self.assertFalse((self.box / "records.json").exists())
        self.assertEqual(self.receipt("done", "records.json")["records"]["items"], 1)
        # the same results again aren't doubled
        self.drop("again.json", package())
        self.run_inbox()
        self.assertEqual(len(self.ws.validations), 1)
        # the workspace on disk has it all
        self.assertEqual(Workspace.open(self.data / "workspace.json").items["coast-a"].source, "forge")

    def test_a_change_made_in_the_studio_is_kept(self):
        self.ws.save_item(WorkItem("coast-a", "Map / geography", status="Blocked", title="Mine"), None)
        self.drop("records.json", package())
        self.run_inbox()
        self.assertEqual(self.ws.items["coast-a"].title, "Mine")
        self.assertEqual(self.receipt("done", "records.json")["records"]["kept"], ["coast-a"])

    def test_native_changeset_dry_run_then_apply(self):
        strat = self.root / STRAT
        before = strat.read_bytes()
        after = before.replace(b"denari 10000", b"denari 15000")
        self.drop("treasury.json", package(changesets=[native_change(STRAT, before, after)]))
        self.assertEqual(self.run_inbox(apply=False), 0)
        self.assertEqual(strat.read_bytes(), before)
        self.assertTrue((self.box / "treasury.json").exists())
        self.assertNotIn("coast-a", self.ws.items)              # nothing taken on a dry run
        self.assertEqual(self.run_inbox(apply=True), 0)
        self.assertEqual(strat.read_bytes(), after)
        entry = save.history(self.root)[0]
        self.assertIn("Forge inbox", entry["label"])
        self.assertEqual(self.receipt("done", "treasury.json")["saved"], [entry["id"]])
        save.undo_save(self.root, entry["id"])
        self.assertEqual(strat.read_bytes(), before)

    def test_map_changeset_saved_through_the_studio(self):
        change = self.map_change()
        tga_path = self.root / "data/world/maps/base/map_regions.tga"
        self.drop("map.json", change)                           # a bare changeset, as the Forge exports it
        self.assertEqual(self.run_inbox(apply=True), 0)
        rgb, _ = tga.read(tga_path)
        self.assertTrue((rgb[5:8, 15] == B_RGB).all())
        self.assertIn("Forge inbox", save.history(self.root)[0]["label"])

    def test_stale_changesets_are_refused_and_the_mod_is_untouched(self):
        strat = self.root / STRAT
        before = strat.read_bytes()
        bad = native_change(STRAT, before.replace(b"denari 10000", b"denari 1"),
                            before.replace(b"denari 10000", b"denari 2"))
        self.drop("stale.json", package(changesets=[bad]))
        self.assertEqual(self.run_inbox(apply=True), 1)
        self.assertEqual(strat.read_bytes(), before)
        r = self.receipt("refused", "stale.json")
        self.assertIn("changed since", r["reason"])
        self.assertEqual(r["records"]["items"], 1)              # the records still came in
        self.assertEqual(save.history(self.root), [])

    def test_unknown_files_are_refused_not_deleted(self):
        self.drop("what.json", {"hello": 1})
        (self.box / "broken.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.run_inbox(), 2)
        self.assertTrue((self.box / "refused" / "what.json").exists())
        self.assertTrue((self.box / "refused" / "broken.json").exists())

    def test_a_snapshot_dropped_in(self):
        self.drop("snapshot.json", tiny_snapshot())
        self.run_inbox()
        self.assertEqual(len(self.ws.registry), 2)
        self.assertEqual(self.ws.snapshot["file"], "snapshot.json")

    def test_twit_map_forge_inbox(self):
        strat = self.root / STRAT
        before = strat.read_bytes()
        after = before.replace(b"denari 10000", b"denari 15000")
        self.drop("treasury.json", package(changesets=[native_change(STRAT, before, after)]))
        env = dict(os.environ, TWIT_CONFIG=str(self.config), PYTHONPATH=str(HERE.parents[1] / "src"))
        run = [sys.executable, "-B", "-m", "twit", "map", "forge-inbox", str(self.root)]
        r = subprocess.run(run, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("dry run", r.stdout)
        self.assertEqual(strat.read_bytes(), before)
        r = subprocess.run(run + ["--apply"], env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("saved as history entry", r.stdout)
        self.assertEqual(strat.read_bytes(), after)
        self.assertEqual(Workspace.open(self.data / "workspace.json").items["coast-a"].source, "forge")


class InWindow(Base):
    def setUp(self):
        super().setUp()
        self.win = MainWindow(self.config / "settings.json", plugin_dir=self.config / "none")
        self.win.open_mod(str(self.root))
        self.win.runner.wait()
        app.processEvents()
        self.forge = self.win.plugin_host.contexts[0].forge
        self.page = self.forge.inbox
        self.errors = []
        self.win.show_error = lambda m, d="": self.errors.append(m)

    def tearDown(self):
        if self.win.doc is not None:
            self.win.doc.mark_saved()
        self.win.close()
        super().tearDown()

    def test_records_arrive_by_themselves(self):
        self.assertEqual(self.forge.ws.path, self.data / "workspace.json")
        self.drop("records.json", package())
        self.page.refresh()                                     # what the folder watcher does
        self.assertIn("coast-a", self.forge.ws.items)
        self.assertEqual(self.page.received.topLevelItemCount(), 1)
        self.assertTrue((self.box / "done" / "records.json").exists())

    def test_map_changeset_waits_then_becomes_an_undo_step(self):
        change = self.map_change()
        self.drop("map.json", package(changesets=[change]))
        self.page.refresh()
        self.assertEqual(self.win.systems.labels["forge/inbox"], "Inbox (1)")
        self.assertIn("Changeset 1 ok", self.page.review.toPlainText())
        self.assertNotIn("coast-a", self.forge.ws.items)
        self.assertTrue(self.page.apply_selected(), self.errors)
        doc = self.win.doc
        self.assertEqual(doc.undo_steps[-1].label, "Forge map changeset (3 pixels)")
        self.assertTrue((doc.layers["regions"].pixels[5:8, 15] == B_RGB).all())
        self.assertIn("coast-a", self.forge.ws.items)
        self.assertIn("not saved yet", self.receipt("done", "map.json")["map"])
        self.assertEqual(self.win.systems.labels["forge/inbox"], "Inbox")

    def test_native_changeset_saved_and_the_mod_reopened(self):
        strat = self.root / STRAT
        before = strat.read_bytes()
        after = before.replace(b"denari 10000", b"denari 15000")
        self.drop("treasury.json", package(changesets=[native_change(STRAT, before, after)]))
        self.page.refresh()
        self.assertTrue(self.page.apply_selected(), self.errors)
        self.win.runner.wait()
        app.processEvents()
        self.assertEqual(strat.read_bytes(), after)
        self.assertEqual(self.win.doc.strat.doc.encode(), after)
        self.assertIn("Forge inbox from Codex", save.history(self.root)[0]["label"])

    def test_refused_ones_say_why_and_change_nothing(self):
        change = self.map_change()
        change["edits"][0]["after_rgb"] = [0, 0, 0]              # onto a settlement colour
        self.drop("bad.json", package(changesets=[change]))
        self.page.refresh()
        self.assertIn("would be refused", self.page.review.toPlainText())
        self.assertFalse(self.page.apply_selected())
        self.assertTrue(self.errors)
        self.assertFalse(self.win.doc.unsaved())
        self.assertTrue((self.box / "bad.json").exists())         # still there to look at
        self.page.refuse_selected()
        self.assertTrue((self.box / "refused" / "bad.json").exists())


if __name__ == "__main__":
    unittest.main()
