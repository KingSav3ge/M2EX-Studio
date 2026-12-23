"""Sound packs: the three spare bytes behind each name, as in every pack of the game."""
from pathlib import Path
import tempfile
import unittest

from twit import actions
from twit.sound import pack


class Records(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.idx = Path(t.name) / "SFX.idx"

    def write(self, spare: bytes, game="m2ex", data=(b"one", b"three", b"seventeen")):
        head = pack.HEADER.pack(pack.TAG, pack.VERSION[game], len(data), 0, 0)
        idx, dat = head, head
        for n, d in enumerate(data):
            idx += pack.RECORD.pack(len(dat), len(d), 0, 0, 0, 1) + b"data/sounds/SFX/reed%d.wav\0" % n + spare
            dat += d
        self.idx.write_bytes(idx)
        self.idx.with_suffix(".dat").write_bytes(dat)
        return pack.read(self.idx)

    def test_a_pack_as_the_game_has_them(self):
        for spare in (b"\0\0\0", b".mp", b"3\n\0"):                      # what stands in them doesn't matter
            p = self.write(spare)
            self.assertEqual(([s.path for s in p.samples], p.problems), ([f"data/sounds/SFX/reed{n}.wav" for n in range(3)], []))
            self.assertEqual(pack.sample_bytes(p, p.samples[2]), b"seventeen")
            self.assertTrue(p.loads("m2ex"))

    def test_a_pack_without_them_is_read_and_named(self):
        p = self.write(b"")
        self.assertEqual(len(p.samples), 3)
        self.assertEqual(p.samples[2].path, "data/sounds/SFX/reed2.wav")
        self.assertIn("Build the pack again", " ".join(p.problems))
        self.assertFalse(p.loads("m2ex"))

    def test_the_sounds_come_out_of_a_pack_without_them(self):
        self.write(b"")
        out = self.idx.parent / "out"
        r = actions.sound_pack_extract(str(self.idx), str(out), do_save=True)
        self.assertEqual(r["samples"], 3)
        self.assertEqual((out / "data/sounds/SFX/reed1.wav").read_bytes(), b"three")
        self.idx.with_suffix(".dat").unlink()
        with self.assertRaises(ValueError):
            actions.sound_pack_extract(str(self.idx), str(out), do_save=True)

    def test_what_twit_builds(self):
        idx, dat = pack.build([("data/sounds/SFX/reed.wav", b"one"), ("data/sounds/SFX/mud.wav", b"two")])
        self.assertEqual(idx.count(b".wav\0\0\0\0"), 2)
        self.idx.write_bytes(idx)
        self.idx.with_suffix(".dat").write_bytes(dat)
        p = pack.read(self.idx)
        self.assertEqual((p.problems, [s.path for s in p.samples]), ([], ["data/sounds/SFX/mud.wav", "data/sounds/SFX/reed.wav"]))

    def test_mp3_entries_hold_zeros_as_the_games_own_do(self):
        mp3 = b"\xff\xfb\x90\x00" + bytes(40)                              # 44100 Hz, two channels
        wav = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + pack.struct.pack("<HHIIHH", 1, 1, 22050, 44100, 2, 16)
        idx, dat = pack.build([("data/sounds/Music/reed.mp3", mp3), ("data/sounds/SFX/mud.wav", wav)])
        self.idx.write_bytes(idx)
        self.idx.with_suffix(".dat").write_bytes(dat)
        p = pack.read(self.idx)
        self.assertEqual([(s.rate, s.bits, s.channels, s.fmt) for s in p.samples], [(0, 0, 0, 13), (22050, 16, 1, 1)])
        real = idx.replace(pack.RECORD.pack(24, len(mp3), 0, 0, 0, 13), pack.RECORD.pack(24, len(mp3), 44100, 16, 2, 13))   # as TWIT wrote them
        self.assertNotEqual(real, idx)
        self.idx.write_bytes(real)
        p = pack.read(self.idx)
        self.assertEqual((p.samples[0].rate, p.problems, p.loads("m2ex")), (44100, [], True))

    def test_a_pack_that_ends_early(self):
        self.write(b"\0\0\0")
        self.idx.write_bytes(self.idx.read_bytes()[:-30])
        self.assertIn("the .idx ends after 2 of 3 records", pack.read(self.idx).problems)


if __name__ == "__main__":
    unittest.main()
