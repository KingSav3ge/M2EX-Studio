"""The TWIT Agent's hand edits are in the history and can be undone (twit undo).

The edit guard backs up a file before Claude's first hand edit in a session;
before this, twit undo and the History page didn't see those backups, so a
tester whose mod an agent edit broke couldn't put it back with them."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from twit import actions, agents, save

GUARD = agents.PLUGIN / "hooks" / "guard.py"


class AgentUndo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "mod"
        (self.root / "data").mkdir(parents=True)
        self.edu = self.root / "data" / "export_descr_unit.txt"
        self.edu.write_bytes(b"type test\r\n")

    def tearDown(self):
        self.tmp.cleanup()

    def guard(self, path, session="sess1234abcd"):
        ev = {"session_id": session, "cwd": str(self.root), "tool_name": "Edit",
              "tool_input": {"file_path": str(path)}}
        r = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(ev), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def test_hand_edits_are_listed_and_undone(self):
        self.guard(self.edu)
        self.edu.write_bytes(b"type broken\r\n")                    # the agent's edit
        new = self.root / "data" / "fonts" / "extra.txt"
        self.guard(new)
        new.parent.mkdir()
        new.write_text("made by the agent")                          # a file it created
        entries = actions.history(self.root)["entries"]
        self.assertEqual(len(entries), 1)
        e = entries[0]
        self.assertTrue(e["id"].startswith("agent-") and e["id"].endswith("_sess1234"))
        self.assertEqual(sorted(e["files"]), ["data/export_descr_unit.txt", "data/fonts/extra.txt"])
        done = actions.undo(self.root, e["id"])
        self.assertEqual(self.edu.read_bytes(), b"type test\r\n")
        self.assertFalse(new.exists())
        # the undo is a TWIT save of its own, so it can be undone in turn
        actions.undo(self.root, done["as_history_entry"])
        self.assertEqual(self.edu.read_bytes(), b"type broken\r\n")
        self.assertTrue(new.exists())

    def test_backups_without_a_list_still_undo(self):
        # a backup made by agent 1.7.0's guard, before edits.json
        old = self.root / ".twex-agent-backups" / "20261220_oldsess1" / "data" / "export_descr_unit.txt"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"type test\r\n")
        self.edu.write_bytes(b"type broken\r\n")
        e = actions.history(self.root)["entries"][0]
        self.assertEqual(e["id"], "agent-20261220_oldsess1")
        actions.undo(self.root, e["id"])
        self.assertEqual(self.edu.read_bytes(), b"type test\r\n")

    def test_a_later_twit_save_of_the_same_file_is_a_conflict(self):
        self.guard(self.edu)
        self.edu.write_bytes(b"type hand\r\n")
        save.apply(save.plan_files(self.root, {"data/export_descr_unit.txt": b"type saved\r\n"}))
        agent = next(e for e in actions.history(self.root)["entries"] if e["id"].startswith("agent-"))
        with self.assertRaises(save.SaveError):
            actions.undo(self.root, agent["id"])
        self.assertEqual(self.edu.read_bytes(), b"type saved\r\n")
        actions.undo(self.root, agent["id"], despite_conflicts=True)
        self.assertEqual(self.edu.read_bytes(), b"type test\r\n")

    def test_nothing_to_undo_says_so(self):
        self.guard(self.edu)                                         # backed up, never changed
        e = actions.history(self.root)["entries"][0]
        with self.assertRaisesRegex(save.SaveError, "Nothing to undo"):
            actions.undo(self.root, e["id"])

    def test_guard_asks_before_font_list_edits(self):
        fonts = self.root / "data" / "descr_font_db.txt"
        fonts.write_text("fonts\n")
        out = self.guard(fonts)
        hso = out.get("hookSpecificOutput", {})
        self.assertEqual(hso.get("permissionDecision"), "ask")
        self.assertIn("Unrecognised font type", hso.get("permissionDecisionReason", ""))


if __name__ == "__main__":
    unittest.main()
