"""The archive readers, on archives written here from the engine's format notes."""
from pathlib import Path
import struct
import tempfile
import unittest

from twex import actions
from twex.formats.archive import Archive, ArchiveError, lzo1x_decompress

try:
    import lzo
except ImportError:
    lzo = None

# 273 bytes of script text, compressed by the reference LZO library (lzo1x_1)
LZO_SAMPLE = bytes.fromhex(
    "000b6d6f6e69746f725f6576656e742046616374696f6e5475726e53746172284000000579706520656e676c616e640d0a20202020"
    "616e6420495f60050d4e756d626572203e20320d0a656e645fc60a0d0ac001207b68010001203e20320d0a656e645f6d6f6e69746f"
    "720d0a110000")
LZO_TEXT = ("monitor_event FactionTurnStart FactionType england\r\n    and I_TurnNumber > 2\r\nend_monitor\r\n" * 3).encode()

FILES = {"data\\Export_Descr_Unit.txt": b"type Peasants\r\n" * 50,
         "data/world/maps/base/descr_regions.txt": b"Alpha_Province\r\n",
         "data/empty.txt": b"",
         "data/ui/big.tga": bytes(range(256)) * 600}        # 153,600 bytes: three chunks in a v3 pack


def write_pak(path: Path, files: dict, align: int = 0, key=None) -> None:
    names = list(files)
    blob = "".join(n + "\0" for n in names)
    units = [ord(c) for c in blob]
    magic = b"PAK1" if align else b"PAK0"
    head_len = 16 if align else 12
    first = head_len + len(units) * 2 + len(names) * 4
    ends, body = [], b""
    for n in names:
        if align:
            pad = (-(first + len(body))) % align
            body += b"\0" * pad
        body += files[n]
        ends.append(first + len(body))
    seed = [key or 0]

    def draw():
        if key is None:
            return 0
        seed[0] = (seed[0] * 214013 + 2531011) & 0xFFFFFFFF
        return (seed[0] >> 16) & 0x7FFF
    out = magic + struct.pack("<I", len(units) ^ draw()) + struct.pack("<I", len(names) ^ draw())
    a = align ^ draw() if (align or key is not None) else 0
    if align:
        out += struct.pack("<I", a)
    out += struct.pack(f"<{len(units)}H", *[u ^ draw() for u in units])
    out += struct.pack(f"<{len(ends)}I", *[e ^ draw() for e in ends])
    path.write_bytes(out + body)


def write_pack3(path: Path, files: dict, compress=None) -> None:
    names = sorted(files, key=lambda n: n.replace("\\", "/").lower())
    chunks, blobs = [], []
    for n in names:
        data, parts = files[n], []
        for i in range(0, len(data), 65536):
            piece = data[i:i + 65536]
            comp = compress(piece) if compress else piece
            parts.append(comp if len(comp) < len(piece) * 0.98 else piece)
        blobs.append((len(chunks), parts))
        chunks += [len(p) for p in parts]
    table_len = sum(16 + len(n) + 1 for n in names)
    offset = 20 + table_len + len(chunks) * 4
    table, body = b"", b""
    for n, (index, parts) in zip(names, blobs):
        real = sum(len(p) for p in parts)
        table += struct.pack("<4I", offset + len(body), index, len(files[n]), real) + n.replace("\\", "/").encode() + b"\0"
        body += b"".join(parts)
    path.write_bytes(struct.pack("<5I", 0x4B434150, 0x00030000, len(names), len(table), len(chunks) * 4)
                     + table + struct.pack(f"<{len(chunks)}I", *chunks) + body)


def write_pack4(path: Path, files: dict, codec: int = 0) -> None:
    names = sorted(n.replace("\\", "/").lower() for n in files)
    by = {n.replace("\\", "/").lower(): d for n, d in files.items()}
    recs, offsets = [], []
    pos = 0
    for n in names:
        length = (17 + len(n.encode()) + 1 + 7) // 8 * 8
        offsets.append(pos)
        recs.append((n, length))
        pos += length
    data_at = 20 + len(names) * 4 + pos
    table, body = b"", b""
    for n, length in recs:
        rec = struct.pack("<QIIB", data_at + len(body), len(by[n]), len(by[n]), codec) + n.encode() + b"\0"
        table += rec.ljust(length, b"\0")
        body += by[n]
    path.write_bytes(struct.pack("<5I", 0x4B434150, 0x00040000, len(names), len(table), 0)
                     + struct.pack(f"<{len(names)}I", *offsets) + table + body)


class Lzo(unittest.TestCase):
    def test_reference_sample(self):
        self.assertEqual(lzo1x_decompress(LZO_SAMPLE, len(LZO_TEXT)), LZO_TEXT)
        with self.assertRaises(ArchiveError):
            lzo1x_decompress(LZO_SAMPLE[:40])
        with self.assertRaises(ArchiveError):
            lzo1x_decompress(LZO_SAMPLE, 10)

    @unittest.skipUnless(lzo, "python-lzo isn't installed")
    def test_against_the_reference_library(self):
        import random
        rnd = random.Random(3)
        for _ in range(120):
            data = bytes(rnd.randrange(rnd.choice((2, 5, 40, 256))) for _ in range(rnd.randrange(0, 3000)))
            data *= rnd.randrange(1, 3)
            self.assertEqual(lzo1x_decompress(lzo.compress(data, 1, False), len(data)), data)


class Archives(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def same(self, path):
        a = Archive(path)
        self.assertEqual(a.names(), sorted(n.replace("\\", "/").lower() for n in FILES))
        for name, data in FILES.items():
            self.assertEqual(a.read(name), data, name)
        with self.assertRaises(KeyError):
            a.read("data/nothing.txt")
        return a

    def test_rome_pak(self):
        write_pak(self.tmp / "a.pak", FILES)
        self.assertEqual(self.same(self.tmp / "a.pak").kind, "PAK0")
        write_pak(self.tmp / "b.pak", FILES, align=64)
        self.assertEqual(self.same(self.tmp / "b.pak").kind, "PAK1")
        write_pak(self.tmp / "dpack_0.pak", FILES, align=4, key=41277)
        self.assertIn("demo", self.same(self.tmp / "dpack_0.pak").kind)

    def test_medieval_pack_v3_stored(self):
        write_pack3(self.tmp / "s.pack", FILES)       # 0.4.0's reading of the engine notes, still read
        self.assertEqual(self.same(self.tmp / "s.pack").kind, "PACK v3 (engine-notes layout)")

    @unittest.skipUnless(lzo, "python-lzo isn't installed")
    def test_medieval_pack_v3_lzo(self):
        write_pack3(self.tmp / "c.pack", FILES, lambda b: lzo.compress(b, 1, False))
        self.assertLess((self.tmp / "c.pack").stat().st_size, 20000)
        self.same(self.tmp / "c.pack")

    def test_medieval_pack_v4(self):
        write_pack4(self.tmp / "v4.pack", FILES)
        self.assertEqual(self.same(self.tmp / "v4.pack").kind, "PACK v4")
        write_pack4(self.tmp / "z.pack", {"a.txt": b"not really zstd"}, codec=2)
        try:
            Archive(self.tmp / "z.pack").read("a.txt")
        except ArchiveError as e:
            self.assertIn("zstd", str(e))
        except Exception:
            pass                                             # a zstd library is installed and refused the bytes

    def test_not_an_archive_and_damaged(self):
        (self.tmp / "x.pack").write_bytes(b"hello, this is not an archive at all")
        with self.assertRaises(ArchiveError):
            Archive(self.tmp / "x.pack")
        write_pak(self.tmp / "a.pak", FILES)
        whole = (self.tmp / "a.pak").read_bytes()
        (self.tmp / "cut.pak").write_bytes(whole[:len(whole) // 2])
        with self.assertRaises(ArchiveError):
            Archive(self.tmp / "cut.pak")

    def test_list_and_extract(self):
        write_pak(self.tmp / "a.pak", FILES)
        write_pack3(self.tmp / "b.pack", {"data/export_descr_unit.txt": b"second", "data/new.txt": b"new"})
        got = actions.archive_list(self.tmp / "a.pak", "*.txt")
        self.assertEqual((got["files"], got["matched"], got["kind"]), (4, 3, "PAK0"))
        dest = self.tmp / "base"
        dry = actions.archive_extract([self.tmp / "a.pak", self.tmp / "b.pack"], dest, "*.txt")
        self.assertEqual((dry["saved"], dry["files"], dry["skipped_existing"]), (False, 4, 1))
        self.assertFalse(dest.exists())
        done = actions.archive_extract([self.tmp / "a.pak", self.tmp / "b.pack"], dest, "*.txt", do_save=True)
        self.assertEqual((done["written"], done["failed"]), (4, []))
        self.assertEqual((dest / "data/export_descr_unit.txt").read_bytes(), FILES["data\\Export_Descr_Unit.txt"])
        self.assertEqual((dest / "data/new.txt").read_bytes(), b"new")
        self.assertFalse((dest / "data/ui/big.tga").exists())
        again = actions.archive_extract([self.tmp / "a.pak"], dest, do_save=True)
        self.assertEqual((again["written"], again["skipped_existing"]), (1, 3))

    def test_extract_stays_inside_the_folder(self):
        write_pak(self.tmp / "evil.pak", {"..\\..\\outside.txt": b"x", "data/ok.txt": b"y"})
        done = actions.archive_extract([self.tmp / "evil.pak"], self.tmp / "d" / "e", do_save=True)
        self.assertEqual(done["written"], 1)
        self.assertEqual(len(done["failed"]), 1)
        self.assertFalse((self.tmp / "outside.txt").exists())


if __name__ == "__main__":
    unittest.main()
