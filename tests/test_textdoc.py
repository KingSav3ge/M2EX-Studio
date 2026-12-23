import codecs
import os
from pathlib import Path
import tempfile
import unittest

from twit.formats.text import TextDoc, clean_lines, indent_of, read_text


class TextDocTests(unittest.TestCase):
    def test_bytes_come_back_unchanged(self):
        cases = [
            b"",
            b"one\r\ntwo\r\n",
            b"no final newline",
            b"mixed\r\nends\nand a bare\rreturn\r\n\r\n",
            b"8-bit: Orl\xe9ans \x80 \x9d \xff\r\n",                 # 0x9d has no Windows-1252 character
            codecs.BOM_UTF16_LE + "{Paris}Paris\r\n{Köln}Köln".encode("utf-16-le"),
            codecs.BOM_UTF16_BE + "a\r\nb\r\n".encode("utf-16-be"),
            codecs.BOM_UTF8 + "utf-8 é\nwith a bad byte ".encode("utf-8") + b"\xff\n",
        ]
        for raw in cases:
            self.assertEqual(TextDoc.decode(raw).encode(), raw, raw[:20])

    def test_what_is_read(self):
        d = TextDoc.decode(b"a\r\nb\nc")
        self.assertEqual((d.lines, d.endings, d.newline, d.encoding), (["a", "b", "c"], ["\r\n", "\n", ""], "\r\n", "latin-1"))
        self.assertEqual(TextDoc.decode(b"a\nb\nc\r\n").newline, "\n")
        u = TextDoc.decode(codecs.BOM_UTF16_LE + "{A}B\r\n".encode("utf-16-le"))
        self.assertTrue(u.utf16)
        self.assertEqual((u.lines, u.text, len(u)), (["{A}B"], "{A}B\r\n", 1))

    def test_edits_touch_only_their_lines(self):
        d = TextDoc.decode(b"; keep\tthis  \r\nfaction a\ndenari 5\r\nlast")
        d.set(2, "denari 9")
        self.assertEqual(d.encode(), b"; keep\tthis  \r\nfaction a\ndenari 9\r\nlast")
        d.insert(1, ["new"])
        self.assertEqual(d.encode(), b"; keep\tthis  \r\nnew\r\nfaction a\ndenari 9\r\nlast")
        d.append(["end"])                                   # the old last line gains its newline
        self.assertEqual(d.encode(), b"; keep\tthis  \r\nnew\r\nfaction a\ndenari 9\r\nlast\r\nend\r\n")
        self.assertEqual(d.version, 3)

    def test_file_without_final_newline_keeps_that(self):
        d = TextDoc.decode(b"a\r\nb\r\nc")
        d.delete(2, 3)
        self.assertEqual(d.encode(), b"a\r\nb")
        d = TextDoc.decode(b"a\r\nb\r\nc")
        d.replace_span(1, 3, ["x", "y"])
        self.assertEqual(d.encode(), b"a\r\nx\r\ny")
        d = TextDoc.decode(b"a\r\nb\r\nc\r\n")
        d.replace_span(0, 1, [])
        self.assertEqual(d.encode(), b"b\r\nc\r\n")

    def test_new_copy_and_files(self):
        self.assertEqual(TextDoc.new(["a", "b"]).encode(), b"a\r\nb\r\n")
        self.assertEqual(TextDoc.new(["a"], final_newline=False, newline="\n").encode(), b"a")
        self.assertEqual(TextDoc.new(["{A}é"], utf16=True).encode(), codecs.BOM_UTF16_LE + "{A}é\r\n".encode("utf-16-le"))
        d = TextDoc.new(["a"])
        c = d.copy()
        c.set(0, "b")
        self.assertEqual(d.lines, ["a"])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "f.txt"
            p.write_bytes(b"x\r\n")
            doc = TextDoc.read(p)
            doc.append(["y"])
            doc.write()
            self.assertEqual(p.read_bytes(), b"x\r\ny\r\n")

    def test_a_character_the_file_cannot_hold(self):
        d = TextDoc.decode(b"name\r\n")
        d.set(0, "Kraków €")                                # the euro sign is in Windows-1252, ó is in both
        self.assertEqual(d.encode(), "Kraków €\r\n".encode("cp1252"))

    def test_helpers(self):
        self.assertEqual(indent_of("\t  x "), "\t  ")
        self.assertEqual(clean_lines("; c\n\n a ; b\n"), [(3, "a")])

    def test_real_files_round_trip(self):
        ref = os.environ.get("TWIT_REFERENCE")
        if not ref or not Path(ref).is_dir():
            self.skipTest("set TWIT_REFERENCE to a folder of real mod files")
        seen = 0
        for p in Path(ref).rglob("*.txt"):
            raw = p.read_bytes()
            self.assertEqual(TextDoc.decode(raw).encode(), raw, str(p))
            self.assertIsInstance(read_text(p), str)
            seen += 1
        self.assertGreater(seen, 0)


if __name__ == "__main__":
    unittest.main()
