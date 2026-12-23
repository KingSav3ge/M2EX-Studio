"""Save plan previews show the exact lines each file gains and loses."""
from pathlib import Path
import tempfile
import unittest

from twit import actions, readable, save
from twit.studio.edit import linediff


class LineDiffTests(unittest.TestCase):
    def test_changed_lines_by_number(self):
        old = b"a\r\nb\r\nc\r\nd\r\n"
        new = b"a\r\nB\r\nc\r\nd\r\ne\r\n"
        d = linediff.changes(old, new)
        self.assertEqual(d["kind"], "text")
        self.assertEqual((d["added"], d["removed"]), (2, 1))
        self.assertEqual(d["hunks"], [{"line": 2, "removed": ["b"], "added": ["B"]},
                                      {"line": 5, "removed": [], "added": ["e"]}])
        self.assertEqual(linediff.text(d, ""), ["@ line 2", "- b", "+ B", "@ line 5", "+ e"])

    def test_limit_counts_what_is_left_out(self):
        old = b"".join(b"%d\n" % i for i in range(100))
        new = b"".join(b"x%d\n" % i for i in range(100))
        d = linediff.changes(old, new, limit=10)
        self.assertEqual(sum(len(h["removed"]) + len(h["added"]) for h in d["hunks"]), 10)
        self.assertEqual(d["more"], 190)
        self.assertIn("190 more changed lines", linediff.text(d)[-1])

    def test_new_and_deleted_files_and_binaries(self):
        d = linediff.changes(None, b"".join(b"line %d\n" % i for i in range(50)))
        self.assertEqual(d["added"], 50)
        self.assertEqual(d["more"], 50 - linediff.NEW_FILE_LIMIT)
        self.assertEqual(linediff.changes(b"x\n", None)["removed"], 1)
        b = linediff.changes(b"\x00\x01\x02\x03", b"\x00\x09\x02\x03\x04")
        self.assertEqual(b["kind"], "binary")
        self.assertIn("2 bytes differ (first at offset 1)", b["note"])
        self.assertIn("only the line endings", linediff.changes(b"a\nb\n", b"a\r\nb\r\n")["note"])

    def test_encodings(self):
        self.assertEqual(linediff.changes("é\n".encode("cp1252"), "è\n".encode("cp1252"))["hunks"][0]["added"], ["è"])
        u16 = linediff.changes("{A} one\n".encode("utf-16"), "{A} two\n".encode("utf-16"))
        self.assertEqual(u16["kind"], "text")
        self.assertEqual(u16["hunks"][0]["added"], ["{A} two"])


class PlanPreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "mod"
        (self.root / "data").mkdir(parents=True)
        (self.root / "data" / "a.txt").write_bytes(b"keep\r\nold value\r\nkeep\r\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_plan_dict_and_text_carry_the_lines(self):
        p = save.plan_files(self.root, {"data/a.txt": b"keep\r\nnew value\r\nkeep\r\n", "data/b.txt": b"hello\n"})
        out = actions.commit(p, False)
        ch = {c["file"]: c for c in out["plan"]["changes"]}
        self.assertEqual(ch["data/a.txt"]["lines"]["hunks"], [{"line": 2, "removed": ["old value"],
                                                               "added": ["new value"]}])
        self.assertEqual(ch["data/b.txt"]["lines"]["added"], 1)
        text = readable.render(out)
        self.assertIn("@ line 2", text)
        self.assertIn("- old value", text)
        self.assertIn("+ new value", text)
        self.assertIn("+ hello", text)

    def test_saved_result_still_shows_what_changed(self):
        out = actions.commit(save.plan_files(self.root, {"data/a.txt": b"keep\r\n"}), True)
        self.assertTrue(out["saved"])
        self.assertEqual(out["plan"]["changes"][0]["lines"]["removed"], 2)


if __name__ == "__main__":
    unittest.main()
