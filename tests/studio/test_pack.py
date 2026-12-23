"""The game's packs and compiled strings files."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

from twit.studio.formats import pack, stringsbin  # noqa: E402


def make_pack(path: Path, files):
    """A pack with every block stored as it is (the reader's raw path)."""
    names = list(files)
    blocks, recs, data = [], [], b""
    header_guess = 0
    # records first, to know the index size
    for n in names:
        rec = struct.pack("<IIII", 0, 0, 0, 0) + n.encode() + b"\0"
        rec += b"\0" * (-len(rec) % 4)
        recs.append(rec)
    nblocks = sum(max(1, -(-len(files[n]) // pack.BLOCK)) for n in names)
    index = b"".join(recs)
    head_len = 24 + 4 * (len(names) - 1) + 4 * nblocks + len(index)
    offset, first, out_recs, body = head_len, 0, [], b""
    for n in names:
        d = files[n]
        chunks = [d[i:i + pack.BLOCK] for i in range(0, len(d), pack.BLOCK)] or [b""]
        rec = struct.pack("<IIII", offset, first, len(d), len(d)) + n.encode() + b"\0"
        rec += b"\0" * (-len(rec) % 4)
        out_recs.append(rec)
        for c in chunks:
            blocks.append(len(c))
            body += c
        offset += len(d)
        first += len(chunks)
    starts, pos = [], 0
    for r in out_recs[:-1]:
        pos += len(r)
        starts.append(pos)
    index = b"".join(out_recs)
    head = b"PACK" + struct.pack("<HHIIII", 0, 3, len(names), len(index), len(blocks), 0)
    path.write_bytes(head + struct.pack(f"<{len(starts)}I", *starts) + struct.pack(f"<{len(blocks)}I", *blocks)
                     + index + body)


class Packs(unittest.TestCase):
    def test_lzo_streams(self):
        self.assertEqual(pack.lzo1x(b"\x16hello\x11\x00\x00", 5), b"hello")
        self.assertEqual(pack.lzo1x(b"\x14abc" + bytes([168, 0]) + b"\x11\x00\x00", 9), b"abcabcabc")
        with self.assertRaises(pack.PackError):
            pack.lzo1x(b"\x16hel", 5)

    def test_pack_index_and_read(self):
        with tempfile.TemporaryDirectory() as t:
            game = Path(t) / "game"
            (game / "packs").mkdir(parents=True)
            big = bytes(range(256)) * 600                     # over one block
            make_pack(game / "packs" / "data_0.pack", {"data/descr_walls.txt": b"walls\r\n",
                                                        "data/ui/units/england/#knights.tga": big})
            (game / "mods" / "m" / "data").mkdir(parents=True)
            gp = pack.GamePacks.for_mod(game / "mods" / "m" / "data")
            self.assertTrue(gp.has("descr_walls.txt"))
            self.assertTrue(gp.has("UI/Units/England/#Knights.tga"))
            self.assertEqual(gp.read("descr_walls.txt"), b"walls\r\n")
            self.assertEqual(gp.read("ui/units/england/#knights.tga"), big)
            self.assertIsNone(gp.read("nothing.txt"))

    def test_strings_bin(self):
        def s(v):
            return struct.pack("<H", len(v)) + v.encode("utf-16-le")
        data = struct.pack("<HHI", 2, 2048, 2) + s("A") + s("Alpha") + s("B") + s("Beta") + struct.pack("<I", 0)
        self.assertEqual(stringsbin.read(data), [("A", "Alpha"), ("B", "Beta")])
        txt = stringsbin.to_txt(stringsbin.read(data)).decode("utf-16")
        self.assertIn("{B}Beta", txt)
        self.assertTrue(txt.startswith("¬"))


if __name__ == "__main__":
    unittest.main()
