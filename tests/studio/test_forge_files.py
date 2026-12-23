"""The hosted Forge's own record files coming in through the inbox: the
handoff Markdown (Export handoff), the work-item list and the validation
gates. The samples copy the shapes the Forge web app 0.6.1 writes, with
made-up content."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication  # noqa: E402

from fixtures import make_mod  # noqa: E402
from twit.studio.plugins.forge import forgefiles, inbox, snapshot  # noqa: E402
from twit.studio.plugins.forge.workspace import WorkItem, Workspace  # noqa: E402
from twit.studio.ui.window import MainWindow  # noqa: E402
from test_forge import tiny_snapshot  # noqa: E402

app = QApplication.instance() or QApplication([])
A, B, C = "a" * 40, "b" * 40, "c" * 40

HANDOFF = f"""# Deus Lo Vult: Ascendance — development handoff

Imported source: KingSav3ge/Deus-Lo-Vult@{A}
Read branch: main; declared branch: main
Snapshot date: 2026-10-30

## Source limits
- Imported project snapshot at {A}, not a live GitHub connection.
- Summer 1180 remains an editing fixture.

## Development board
- [Done] Reconcile the working branch and source contract — Release; Critical; baseline {A}
  The imported source contract names main as authoritative.
- [Blocked] Qualify the deployed development build — Runtime / QA; Critical; baseline {B}
  First note line.

  Second note paragraph.

- [In progress] Review dated identities; with a semicolon — Factions / history; High; baseline {C}
  Notes.

## Validation evidence
- Source verification: passed; baseline {A}; workspace evidence
  Tests ran clean on the stated commit.
- Movement and end turn: reported; baseline {B}; workspace evidence
  Reported by the repository, not re-run.
- Archive integrity: not_run; baseline {A}; repository snapshot

Recorded release readiness: incomplete
Recorded evidence is user-supplied. This workspace does not execute M2EX or repository validators.
"""

ITEMS = {"items": [
    {"id": "source-identity", "title": "Reconcile the working branch and source contract", "area": "Release",
     "status": "Done", "priority": "Critical", "notes": "The imported source contract names main as authoritative.",
     "baseline_sha": A, "revision": 0, "updated_at": "2026-10-30T00:00:00Z"},
    {"id": "campaign-start", "title": "Qualify the deployed development build", "area": "Runtime / QA",
     "status": "Blocked", "priority": "Critical", "notes": "First note line.", "baseline_sha": B, "revision": 6,
     "updated_at": "2026-11-01T22:25:00Z"},
]}

GATES = {"ready": False, "baseline_consistent": False, "notice": "Recorded evidence is user-supplied.", "gates": [
    {"id": "source", "title": "Source verification", "command": "python tools/verify_current.py --archive",
     "status": "passed", "evidence": "Tests ran   clean on the stated commit.", "baseline_sha": A, "revision": 14,
     "updated_at": "", "attribution": "workspace"},
    {"id": "battle", "title": "Battle load and resolution", "command": "", "status": "reported",
     "evidence": "A battle loaded in an earlier build.", "baseline_sha": B, "revision": 2, "updated_at": "",
     "attribution": "workspace"},
    {"id": "release", "title": "Archive integrity", "command": "", "status": "not_run", "evidence": "",
     "baseline_sha": A, "revision": 0, "updated_at": "", "attribution": "repository"},
]}


class Parse(unittest.TestCase):
    def test_handoff_markdown(self):
        self.assertTrue(forgefiles.is_handoff(HANDOFF))
        got = forgefiles.parse_handoff(HANDOFF)
        self.assertEqual(got["source"], {"repo": "KingSav3ge/Deus-Lo-Vult", "commit": A})
        self.assertEqual([(i["status"], i["area"], i["priority"]) for i in got["items"]],
                         [("Done", "Release", "Critical"), ("Blocked", "Runtime / QA", "Critical"),
                          ("In progress", "Factions / history", "High")])
        self.assertEqual(got["items"][2]["title"], "Review dated identities; with a semicolon")
        self.assertEqual(got["items"][1]["notes"], "First note line.\n\nSecond note paragraph.")
        self.assertEqual([(v["check"], v["outcome"]) for v in got["validations"]],
                         [("offline validation", "passed"), ("movement / end turn", "reported"),
                          ("archive integrity", "not run")])
        self.assertIn("editing fixture", got["limits"])

    def test_a_changed_shape_is_refused_not_guessed(self):
        with self.assertRaises(ValueError):
            forgefiles.parse_handoff(HANDOFF.replace("— Release; Critical;", "- Release, Critical,"))
        with self.assertRaises(ValueError):
            forgefiles.parse_handoff(HANDOFF.replace("Source verification:", "Mystery gate:"))

    def test_steady_ids_from_titles(self):
        self.assertEqual(forgefiles.slug("Review dated identities; with a semicolon"),
                         "forge-review-dated-identities-with-a-semicolon")
        self.assertLessEqual(len(forgefiles.slug("x" * 300)), 120)


class Inbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.config = base / "config"
        self.data = self.config / "plugin-data" / "forge"
        self.box = inbox.folder(self.data)
        self.box.mkdir(parents=True)
        self.ws = Workspace.open(self.data / "workspace.json")
        self.root = make_mod(base / "mod")

    def tearDown(self):
        self.tmp.cleanup()

    def drop(self, name, content):
        (self.box / name).write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def run_box(self):
        return inbox.process(self.ws, self.box, None, log=lambda *_: None)

    def test_the_downloaded_handoff_comes_straight_in(self):
        self.drop("DLVA_Development_Handoff.md", HANDOFF)
        self.assertEqual(self.run_box(), 0)
        ids = sorted(self.ws.items)
        self.assertEqual(ids, ["forge-qualify-the-deployed-development-build",
                               "forge-reconcile-the-working-branch-and-source-contract",
                               "forge-review-dated-identities-with-a-semicolon"])
        self.assertTrue(all(i.source == "forge" for i in self.ws.items.values()))
        self.assertEqual({v.outcome for v in self.ws.validations}, {"passed", "reported", "not run"})
        self.assertIn("Source limits", self.ws.received[-1]["handoff"])
        self.assertTrue((self.box / "done" / "DLVA_Development_Handoff.md").exists())
        self.assertEqual(self.ws.pending(), {"items": [], "validations": []})
        # the same download again changes nothing
        self.drop("DLVA_Development_Handoff.md", HANDOFF)
        self.run_box()
        self.assertEqual(len(self.ws.items), 3)
        self.assertEqual(len(self.ws.validations), 3)

    def test_real_ids_take_over_items_known_by_title(self):
        self.drop("DLVA_Development_Handoff.md", HANDOFF)
        self.run_box()
        self.ws.items["forge-qualify-the-deployed-development-build"].selections = [{"format": "x"}]
        self.drop("items.json", ITEMS)
        self.assertEqual(self.run_box(), 0)
        self.assertNotIn("forge-qualify-the-deployed-development-build", self.ws.items)
        it = self.ws.items["campaign-start"]
        self.assertEqual((it.revision, it.title, it.selections), (6, "Qualify the deployed development build",
                                                                   [{"format": "x"}]))
        self.assertEqual(self.ws.items["source-identity"].revision, 0)
        r = json.loads((self.box / "done" / "items.receipt.json").read_text(encoding="utf-8"))
        self.assertIn("forge-qualify-the-deployed-development-build -> campaign-start", r["records"]["merged"])
        # a later handoff Markdown finds them by title rather than making copies
        self.drop("DLVA_Development_Handoff.md", HANDOFF)
        self.run_box()
        self.assertEqual(sorted(self.ws.items), ["campaign-start", "forge-review-dated-identities-with-a-semicolon",
                                                 "source-identity"])
        self.assertEqual(self.ws.items["campaign-start"].revision, 6)

    def test_item_list_fills_in_snapshot_rows(self):
        snapshot.merge(self.ws, snapshot.read(json.dumps(tiny_snapshot()).encode()))
        self.drop("items.json", {"items": [dict(ITEMS["items"][1], id="two")]})
        self.run_box()
        self.assertEqual(self.ws.items["two"].title, "Qualify the deployed development build")
        self.assertEqual(self.ws.items["two"].source, "forge")

    def test_gates_and_their_matches(self):
        self.drop("DLVA_Development_Handoff.md", HANDOFF)
        self.run_box()
        self.drop("readiness.json", GATES)
        self.assertEqual(self.run_box(), 0)
        checks = sorted((v.check, v.outcome) for v in self.ws.validations)
        # source verification and archive integrity were already there (spacing ignored); battle is new
        self.assertEqual(checks, [("archive integrity", "not run"), ("battle", "reported"),
                                  ("movement / end turn", "reported"), ("offline validation", "passed")])
        battle = next(v for v in self.ws.validations if v.check == "battle")
        self.assertIn("Battle load and resolution (revision 2)", battle.notes)

    def test_a_change_made_in_the_studio_is_kept(self):
        self.ws.save_item(WorkItem("campaign-start", "Runtime / QA", status="In progress", title="Mine"), None)
        self.drop("items.json", ITEMS)
        self.run_box()
        self.assertEqual(self.ws.items["campaign-start"].title, "Mine")

    def test_other_markdown_is_refused(self):
        self.drop("notes.md", "# Shopping list\n- bread\n")
        self.assertEqual(self.run_box(), 1)
        self.assertTrue((self.box / "refused" / "notes.md").exists())

    def test_the_window_takes_a_dropped_handoff_by_itself(self):
        win = MainWindow(self.config / "settings.json", plugin_dir=self.config / "none")
        try:
            forge = win.plugin_host.contexts[0].forge
            self.drop("DLVA_Development_Handoff.md", HANDOFF)
            forge.inbox.refresh()
            self.assertEqual(len(forge.ws.items), 3)
            self.assertEqual(forge.inbox.received.topLevelItemCount(), 1)
            self.assertIn("forge-review-dated-identities-with-a-semicolon", forge.ws.items)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
