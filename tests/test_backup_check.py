"""No file is overwritten or deleted before its backup has been read back and found right."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from twit import actions, agents, gamelog, goodcopy, save
from twit.games import get_game
from twit.studio.edit import save as studio_save

COPY = shutil.copy2


def empty_copy(src, dst, **_k):
    """A copy that comes out empty, and says nothing."""
    Path(dst).write_bytes(b"")
    return dst


def cut_copy(src, dst, **_k):
    COPY(src, dst)
    with open(dst, "r+b") as f:
        f.truncate(2)
    return dst


def no_copy(src, dst, **_k):
    raise OSError(28, "No space left on device")


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name) / "mod"
        (self.root / "data").mkdir(parents=True)
        self.a, self.b = self.root / "data/a.txt", self.root / "data/b.txt"
        self.a.write_bytes(b"heron\r\n")
        self.b.write_bytes(b"reeds\r\n")

    def untouched(self):
        self.assertEqual((self.a.read_bytes(), self.b.read_bytes()), (b"heron\r\n", b"reeds\r\n"))
        self.assertEqual(list(self.root.rglob("*.twex-tmp")), [])


class Saves(Case):
    def test_a_bad_backup_stops_the_save(self):
        for mod in (save, studio_save):
            error = save.SaveError if mod is save else studio_save.StudioError
            for copy in (empty_copy, cut_copy, no_copy):
                with self.subTest(mod=mod.__name__, copy=copy.__name__):
                    plan = mod.SavePlan(self.root, "x", [mod.FileChange("data/a.txt", "write", b"new"), mod.FileChange("data/b.txt", "delete")])
                    with mock.patch("shutil.copy2", copy), self.assertRaisesRegex(error, "backup of data/a.txt.*Nothing was changed"):
                        mod.apply(plan)
                    self.untouched()
                    self.assertEqual(save.history(self.root), [])

    def test_a_bad_backup_of_the_last_file_leaves_the_first_alone(self):
        for mod in (save, studio_save):
            error = save.SaveError if mod is save else studio_save.StudioError
            plan = mod.SavePlan(self.root, "x", [mod.FileChange("data/a.txt", "write", b"new"), mod.FileChange("data/b.txt", "delete")])
            with mock.patch("shutil.copy2", lambda s, d, **k: (empty_copy if Path(s).name == "b.txt" else COPY)(s, d)), \
                    self.assertRaisesRegex(error, "data/b.txt"):
                mod.apply(plan)
            self.untouched()

    def test_the_record_is_read_back_too(self):
        write = Path.write_text

        def lost(p, text, *a, **k):
            return write(p, "" if p.name == "save.json" else text, *a, **k)
        for mod in (save, studio_save):
            error = save.SaveError if mod is save else studio_save.StudioError
            with mock.patch.object(Path, "write_text", lost), self.assertRaisesRegex(error, "record.*Nothing was changed"):
                mod.apply(mod.SavePlan(self.root, "x", [mod.FileChange("data/a.txt", "write", b"new")]))
            self.untouched()

    def test_a_backup_damaged_later_is_not_put_back(self):
        for mod in (save, studio_save):
            error = save.SaveError if mod is save else studio_save.StudioError
            entry = mod.apply(mod.SavePlan(self.root, "x", [mod.FileChange("data/a.txt", "write", b"new"), mod.FileChange("data/b.txt", "delete")]))
            kept = self.root / save.HISTORY_DIR / entry["id"] / "before/data/b.txt"
            for spoil in (lambda: kept.write_bytes(b""), kept.unlink):
                spoil()
                with self.assertRaisesRegex(error, "data/b.txt.*Nothing was changed"):
                    mod.undo_save(self.root, entry["id"])
                self.assertEqual(self.a.read_bytes(), b"new")
            kept.write_bytes(b"reeds\r\n")
            mod.undo_save(self.root, entry["id"])
            self.untouched()

    def test_an_entry_from_an_older_twit_is_undone_as_before(self):
        entry = save.apply(save.plan_files(self.root, {"data/a.txt": b"new"}))
        meta = self.root / save.HISTORY_DIR / entry["id"] / "save.json"
        d = json.loads(meta.read_text("utf-8"))
        for f in d["files"]:
            f.pop("sha_before")
        meta.write_text(json.dumps(d), "utf-8")
        save.undo_save(self.root, entry["id"])
        self.untouched()


class LastGood(Case):
    def test_a_bad_copy_keeps_the_last_good_start(self):
        goodcopy.take(self.root)
        self.a.write_bytes(b"heron again\r\n")
        before = {p.relative_to(goodcopy.folder(self.root)).as_posix(): p.read_bytes()
                  for p in goodcopy.folder(self.root).rglob("*") if p.is_file()}
        for copy in (empty_copy, no_copy):
            with mock.patch("shutil.copy2", copy), self.assertRaisesRegex(ValueError, "last good start.*as it was"):
                goodcopy.take(self.root)
            self.assertEqual({p.relative_to(goodcopy.folder(self.root)).as_posix(): p.read_bytes()
                              for p in goodcopy.folder(self.root).rglob("*") if p.is_file()}, before)
        goodcopy.take(self.root)
        self.assertEqual((goodcopy.folder(self.root) / "data/a.txt").read_bytes(), b"heron again\r\n")


class Logs(Case):
    def test_a_bad_copy_of_the_log_is_not_kept(self):
        with mock.patch.object(gamelog, "logs_dir", lambda g: self.root / "logs"):
            s = mock.Mock(log=self.a, game_id="m2ex")
            with mock.patch("shutil.copy2", empty_copy):
                self.assertIsNone(gamelog.keep_previous_log(s))
            self.assertEqual(gamelog.keep_previous_log(s).read_bytes(), b"heron\r\n")


class HandEdits(Case):
    GUARD = agents.PLUGIN / "hooks" / "guard.py"

    def guard(self, path, copy=""):
        """The guard as Claude Code runs it, with a copy that goes wrong if asked."""
        ev = {"session_id": "sess1234", "cwd": str(self.root), "tool_input": {"file_path": str(path)}}
        code = ("import runpy, shutil, sys\nfrom pathlib import Path\n"
                + ({"empty": "shutil.copy2 = lambda s, d, **k: Path(d).write_bytes(b'')\n",
                    "none": "def no(*a, **k): raise OSError(28, 'No space left on device')\nshutil.copy2 = no\n"}.get(copy, ""))
                + "runpy.run_path(sys.argv[1], run_name='__main__')")
        r = subprocess.run([sys.executable, "-c", code, str(self.GUARD)], input=json.dumps(ev), capture_output=True, text=True, env=os.environ)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else {}

    def test_no_hand_edit_without_a_right_backup(self):
        for copy in ("empty", "none"):
            out = self.guard(self.a, copy)
            self.assertEqual(out.get("permissionDecision"), "deny", copy)
            self.assertIn("backup", out["permissionDecisionReason"])
        self.assertNotIn("permissionDecision", self.guard(self.a))          # and a bad copy isn't taken for a good one later
        self.a.write_bytes(b"edited")
        actions.undo(self.root, actions.history(self.root)["entries"][0]["id"])
        self.untouched()

    def test_a_backup_damaged_later_is_not_put_back(self):
        self.guard(self.a)
        self.a.write_bytes(b"edited")
        next((self.root / save.AGENT_DIR).rglob("a.txt")).write_bytes(b"")
        with self.assertRaisesRegex(save.SaveError, "data/a.txt.*Nothing was changed"):
            actions.undo(self.root, save.history(self.root)[0]["id"])
        self.assertEqual(self.a.read_bytes(), b"edited")


    def test_a_missing_backup_stops_the_undo(self):
        for p in (self.a, self.b):
            self.guard(p)
            p.write_bytes(b"edited")
        next((self.root / save.AGENT_DIR).rglob("b.txt")).unlink()
        with self.assertRaisesRegex(save.SaveError, "data/b.txt.*Nothing was changed"):
            actions.undo(self.root, save.history(self.root)[0]["id"])
        self.assertEqual((self.a.read_bytes(), self.b.read_bytes()), (b"edited", b"edited"))

    def test_an_older_session_names_the_file_that_never_had_a_copy(self):
        folder = self.root / save.AGENT_DIR / "20261220_oldsess1"
        (folder / "data").mkdir(parents=True)
        (folder / "data/a.txt").write_bytes(self.a.read_bytes())
        (folder / save.AGENT_MANIFEST).write_text(json.dumps({"session": "oldsess1", "time": "2026-12-20 10:00:00", "files": [
            {"rel": "data/a.txt", "existed": True}, {"rel": "data/b.txt", "existed": True}]}), "utf-8")
        self.a.write_bytes(b"edited")
        self.b.write_bytes(b"edited")
        plan = save.undo_plan(self.root, "agent-20261220_oldsess1")
        self.assertIn("data/b.txt", " ".join(plan.notes))
        done = actions.undo(self.root, "agent-20261220_oldsess1")
        self.assertEqual((self.a.read_bytes(), self.b.read_bytes()), (b"heron\r\n", b"edited"))
        self.assertEqual(done["not_put_back"], ["data/b.txt"])
        self.assertIn("data/b.txt", done["note"])
        with self.assertRaisesRegex(save.SaveError, "data/b.txt"):          # and when nothing else is left to do
            actions.undo(self.root, "agent-20261220_oldsess1", despite_conflicts=True)

    def test_the_sessions_backup_is_checked_before_each_edit(self):
        self.guard(self.a)
        self.a.write_bytes(b"edited once")
        self.assertNotIn("permissionDecision", self.guard(self.a))
        kept = next((self.root / save.AGENT_DIR).rglob("a.txt"))
        for spoil in (lambda: kept.write_bytes(b""), kept.unlink):
            spoil()
            out = self.guard(self.a)
            self.assertEqual(out.get("permissionDecision"), "deny")
            self.assertIn("backup", out["permissionDecisionReason"])
        self.assertFalse(kept.exists())                                     # no copy of the edited file in its place
        self.assertNotIn("permissionDecision", self.guard(self.b))

    def test_a_backup_that_cannot_be_noted_stops_the_edit(self):
        self.guard(self.b)
        manifest = next((self.root / save.AGENT_DIR).rglob(save.AGENT_MANIFEST))
        manifest.write_text("{", "utf-8")
        self.assertEqual(self.guard(self.a).get("permissionDecision"), "deny")


class Outputs(Case):
    def test_a_converted_script_is_not_written_over_another_file(self):
        lua, out = self.root / "x.lua", self.root / "mine.nut"
        lua.write_text("function f() end\n", "utf-8")
        out.write_text("// mine\n", "utf-8")
        draft = {"output": "// new\n", "summary": "", "mapped": 0, "approximate": 0, "unmapped": 0, "unknown_members": [], "notes": []}
        with mock.patch("twit.ex.eop.to_squirrel", lambda *a: draft):
            with self.assertRaisesRegex(ValueError, "there already"):
                actions.ex_eop_convert(str(lua), "m2ex", out=str(out))
            actions.ex_eop_convert(str(lua), "m2ex", out=str(self.root / "new.nut"))
        self.assertEqual(out.read_text("utf-8"), "// mine\n")

    def test_a_converted_campaign_script_is_not_either(self):
        src, out = self.root / "campaign_script.txt", self.root / "mine.nut"
        src.write_text("script\nadd_money veldt 5\nend_script\n", "utf-8")
        out.write_text("// mine\n", "utf-8")
        for writer in ("twit", "original"):
            with self.subTest(writer=writer):
                with self.assertRaisesRegex(ValueError, "there already"):
                    actions.script_convert_file(str(src), game="m2ex", out=str(out), writer=writer)
                actions.script_convert_file(str(src), game="m2ex", out=str(self.root / f"{writer}.nut"), writer=writer)
        self.assertEqual(out.read_text("utf-8"), "// mine\n")


class OtherWriters(Case):
    """Test packs and engine installs write through the same plan, so a bad backup stops them too."""

    def test_an_engine_install(self):
        from twit.engine import install
        game, package = self.root / "game", self.root / "package"
        for d, text in ((game, b"old engine"), (package, b"new engine")):
            d.mkdir()
            (d / "M2EX.exe").write_bytes(text)
        (game / "data").mkdir()
        plan = install.plan_install(package, game, get_game("m2ex"))
        with mock.patch("shutil.copy2", empty_copy), self.assertRaisesRegex(save.SaveError, "M2EX.exe.*Nothing was changed"):
            save.apply(plan)
        self.assertEqual((game / "M2EX.exe").read_bytes(), b"old engine")

    def test_a_test_pack(self):
        packs = self.root / "packs"
        actions.testpack_new(str(packs), "reeds", "m2ex", do_save=True)
        over = packs / "reeds/overlay/data"
        over.mkdir(parents=True, exist_ok=True)
        (over / "a.txt").write_bytes(b"from the pack")
        with mock.patch("shutil.copy2", empty_copy), self.assertRaisesRegex(save.SaveError, "data/a.txt.*Nothing was changed"):
            actions.testpack_install(str(packs / "reeds"), str(self.root), do_save=True)
        self.untouched()
        actions.testpack_install(str(packs / "reeds"), str(self.root), do_save=True)
        self.assertEqual(self.a.read_bytes(), b"from the pack")


if __name__ == "__main__":
    unittest.main()
