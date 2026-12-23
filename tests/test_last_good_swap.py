"""The last good start survives a stop at any moment, and a partial snapshot never counts as one."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from twit import actions, goodcopy

STEPS = {"open", "os.rename", "os.remove", "os.rmdir", "os.mkdir", "os.link"}
_left = [None]                             # how many steps are still allowed; None: not counting


class Stopped(BaseException):
    """Stands for the program being ended: nothing in TWIT may catch it."""


def _hook(event, args):
    if _left[0] is None or event not in STEPS or event == "open" and "mod" not in str(args[0]):
        return
    if _left[0] == 0:
        _left[0] = None
        raise Stopped(event)
    _left[0] -= 1


sys.addaudithook(_hook)


class Swap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(_left.__setitem__, 0, None)
        self.mod = Path(tmp.name) / "mod"
        self.snap = self.mod / ".twex" / "last-good"

    def fresh(self):
        """A mod with one snapshot of its first state, changed since."""
        if self.mod.exists():
            shutil.rmtree(self.mod)
        for n in range(3):
            f = self.mod / "data" / "text" / f"f{n}.txt"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"first %d" % n)
        goodcopy.take(self.mod, "first")
        (self.mod / "data" / "text" / "f0.txt").write_bytes(b"the second one")
        (self.mod / "data" / "text" / "f3.txt").write_bytes(b"new")

    def held(self):
        """What the snapshot in use holds, or None."""
        if goodcopy.info(self.mod) is None:
            return None
        at = goodcopy.folder(self.mod)
        return {p.name: p.read_bytes() for p in (at / "data").rglob("*") if p.is_file()}

    def test_a_stop_at_any_step_leaves_a_good_start(self):
        first = {"f0.txt": b"first 0", "f1.txt": b"first 1", "f2.txt": b"first 2"}
        second = {**first, "f0.txt": b"the second one", "f3.txt": b"new"}
        seen, n = set(), 0
        while True:
            self.fresh()
            _left[0] = n
            try:
                goodcopy.take(self.mod, "second")
                break
            except Stopped as stop:
                with self.subTest(step=n, at=str(stop)):
                    got = self.held()
                    self.assertIn(got, (first, second))
                    why = goodcopy.info(self.mod)["why"]
                    self.assertEqual(got, first if why == "first" else second)
                    seen.add(why)
                    goodcopy.take(self.mod, "again")              # and the next one clears up
                    self.assertEqual(self.held(), second)
                    self.assertEqual([p.name for p in self.snap.parent.iterdir()], ["last-good"])
            finally:
                _left[0] = None
            n += 1
        self.assertGreater(n, 15)
        self.assertEqual(seen, {"first", "second"})
        self.assertEqual(self.held(), second)

    def test_a_partial_one_does_not_count(self):
        for spoil in (lambda p: p.unlink(), lambda p: p.write_bytes(b"cut")):
            self.fresh()
            spoil(self.snap / "data" / "text" / "f1.txt")
            self.assertIsNone(goodcopy.info(self.mod))
            self.assertFalse(goodcopy.is_snapshot(self.snap))
            self.assertIn("isn't whole", actions.last_good(self.mod)["note"])
            goodcopy.take(self.mod)
            self.assertEqual(self.held()["f1.txt"], b"first 1")
            self.assertNotIn("isn't whole", actions.last_good(self.mod).get("note", ""))

    def test_a_partial_one_never_replaces_a_whole_one(self):
        self.fresh()
        shutil.copytree(self.snap, self.snap.with_name("last-good.old"))
        (self.snap / "data" / "text" / "f1.txt").unlink()
        self.assertEqual(self.held()["f1.txt"], b"first 1")
        with mock.patch("shutil.copy2", side_effect=OSError("disk full")), self.assertRaises(ValueError):
            goodcopy.take(self.mod)
        self.assertEqual(self.held()["f1.txt"], b"first 1")

    def test_a_folder_in_use_leaves_the_old_one(self):
        """As when another program has a file of it open: on Windows the folder can't be moved then."""
        real = os.replace
        for part in ("last-good", "last-good.new"):
            self.fresh()

            def refuse(src, dst):
                if Path(src).name == part:
                    raise PermissionError(13, "in use")
                return real(src, dst)
            with mock.patch("os.replace", refuse), self.assertRaisesRegex(ValueError, "in use.*as it was"):
                goodcopy.take(self.mod)
            self.assertEqual(goodcopy.info(self.mod)["why"], "first")
            self.assertEqual([p.name for p in self.snap.parent.iterdir()], ["last-good"])

    def test_a_file_that_changes_just_before_it_is_copied_does_not_spoil_it(self):
        self.fresh()
        real = goodcopy._keep

        def grow(src, *rest):
            if src.name == "f0.txt":
                src.write_bytes(b"longer than it was a moment ago")
            real(src, *rest)
        with mock.patch.object(goodcopy, "_keep", grow):
            goodcopy.take(self.mod)
        self.assertEqual(self.held()["f0.txt"], b"longer than it was a moment ago")


if __name__ == "__main__":
    unittest.main()
