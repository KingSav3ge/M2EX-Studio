"""The engine side, on made-up folders: source check, build plan, build stamps, installing a package."""
from pathlib import Path
import tempfile
import unittest

from twex import actions
from twex.engine import detect


def fake_source(root: Path) -> Path:
    for d in ("src", "runtime", "data_m2tw/data", "data_rtw/data", "data_shared/data", "util", "docs"):
        (root / d).mkdir(parents=True)
    (root / "build.py").write_text("# build\n")
    (root / "vcpkg.json").write_text("{}")
    (root / "src" / "main.cpp").write_text("int main() {}\n")
    (root / "runtime" / "lzo.dll").write_bytes(b"x")
    (root / "medieval2.sln").write_text("")
    (root / "romans.sln").write_text("")
    (root / "data_shared" / "data" / "shared.txt").write_text("x\n")
    return root


def fake_package(root: Path, exe: str, commit: str = "0123abcd4567") -> Path:
    (root / "tools").mkdir(parents=True)
    (root / "data" / "world").mkdir(parents=True)
    (root / exe).write_bytes(b"MZ" + b"\0" * 5000 + b"development x64 " + commit.encode() + b"\0 Jan 12 2026\0")
    (root / exe.replace(".exe", ".xdb")).write_bytes(b"xdb")
    (root / "runtime.dll").write_bytes(b"dll")
    (root / "notes.txt").write_bytes(b"not a program file")
    (root / "tools" / "packer.exe").write_bytes(b"tool")
    (root / "data" / "world" / "descr_ex.txt").write_bytes(b"data")
    return root


class Source(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_games_table_keeps_the_two_engines_apart(self):
        games = {g["game"]: g for g in actions.games()["games"]}
        self.assertEqual((games["m2ex"]["build_key"], games["rex"]["build_key"]), ("m2", "rtw"))
        about = actions.about_games()
        self.assertEqual(about["m2ex"]["start_a_mod"], "M2EX.exe --features.mod=mods/<mod>")
        self.assertEqual(about["rex"]["start_a_mod"], "REX.exe -mod:<mod>")
        self.assertEqual(about["m2ex"]["mod_home"], "mods")

    def test_source_check(self):
        bad = actions.engine_source_check(self.tmp)
        self.assertFalse(bad["ok"])
        self.assertTrue(bad["problems"])
        good = actions.engine_source_check(fake_source(self.tmp / "src_ok"))
        self.assertTrue(good["ok"], good)
        (self.tmp / "src_ok" / "data_m2tw" / "data" / "shared.txt").write_text("x")
        again = actions.engine_source_check(self.tmp / "src_ok")
        self.assertFalse(again["ok"])
        self.assertEqual(again["games"]["m2ex"]["shared_collisions"], ["data/shared.txt"])
        self.assertEqual(again["games"]["rex"]["shared_collisions"], [])

    def test_plan_runs_nothing_and_orders_the_steps(self):
        src = fake_source(self.tmp / "s")
        plan = actions.engine_plan(src, "rex", "Release", package=True)
        runs = [" ".join(s["run"]) if isinstance(s["run"], list) else s["run"] for s in plan["steps"]]
        self.assertTrue(any("build.py rtw" in r for r in runs), runs)
        self.assertFalse(any("build.py m2 " in r + " " for r in runs), runs)
        self.assertTrue(any("--pack" in r for r in runs))
        self.assertTrue(plan["source_ok"])
        both = actions.engine_plan(src, "all", "Debug")
        self.assertGreaterEqual(len(both["steps"]), len(plan["steps"]) - 1)
        with self.assertRaises(ValueError):
            actions.engine_plan(src, "rex", "Fastest")
        self.assertIn("can_build_here", actions.engine_doctor())


class Builds(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.game = self.tmp / "Rome"
        (self.game / "data").mkdir(parents=True)
        (self.game / "my_mod" / "data").mkdir(parents=True)

    def test_status_reads_the_stamp(self):
        self.assertEqual(actions.engine_status(self.game)["installs"], [])
        fake_package(self.tmp / "pkg", "REX.exe")
        (self.game / "rex.exe").write_bytes((self.tmp / "pkg" / "REX.exe").read_bytes())
        got = actions.engine_status(self.game)["installs"]
        self.assertEqual([(i["game"], i["commit"], i["build_date"], i["mods"]) for i in got],
                         [("rex", "0123abcd4567", "Jan 12 2026", ["my_mod"])])
        matrix = {"builds": [{"commit": "0123abc", "engines": ["rex"], "label": "test build", "features": ["x"]}]}
        self.assertEqual(detect.match_build(matrix, "rex", "0123abcd4567")["label"], "test build")
        self.assertIsNone(detect.match_build(matrix, "m2ex", "0123abcd4567"))

    def test_stamp_split_across_chunks_and_log_fallback(self):
        exe = self.game / "REX.exe"
        exe.write_bytes(b"\0" * 100)
        (self.game / "system.log.txt").write_bytes(b"00:00:00.000 [system.rpt] [always] development x64 abcdef123456\n")
        got = actions.engine_status(self.game)["installs"][0]
        self.assertEqual((got["commit"], got["stamp_from"]), ("abcdef123456", "system.log.txt"))

    def test_install_is_a_plan_then_a_save_then_undone(self):
        pkg = fake_package(self.tmp / "release_rtw", "REX.exe")
        (self.game / "REX.exe").write_bytes(b"old build")
        dry = actions.engine_install(pkg, self.game)
        self.assertFalse(dry["saved"])
        self.assertEqual((self.game / "REX.exe").read_bytes(), b"old build")
        files = {c["file"]: c["action"] for c in dry["plan"]["changes"]}
        self.assertEqual(set(files), {"REX.exe", "REX.xdb", "runtime.dll", "tools/packer.exe"})
        done = actions.engine_install(pkg, self.game, do_save=True)
        self.assertEqual((self.game / "REX.exe").read_bytes(), (pkg / "REX.exe").read_bytes())
        self.assertFalse((self.game / "data" / "world" / "descr_ex.txt").exists())
        actions.undo(self.game, done["history_entry"])
        self.assertEqual((self.game / "REX.exe").read_bytes(), b"old build")
        self.assertFalse((self.game / "REX.xdb").exists())
        with_data = actions.engine_install(pkg, self.game, data=True)
        self.assertIn("data/world/descr_ex.txt", [c["file"] for c in with_data["plan"]["changes"]])

    def test_install_refuses_the_wrong_place(self):
        pkg = fake_package(self.tmp / "release", "M2EX.exe")
        with self.assertRaises(ValueError):
            actions.engine_install(pkg, self.tmp, do_save=True)                  # no data folder
        (self.game / "RomeTW.exe").write_bytes(b"x")
        (self.game / "steam_appid.txt").write_text("4760")
        with self.assertRaises(ValueError):
            actions.engine_install(pkg, self.game, do_save=True)                 # Medieval II build, Rome folder
        (self.game / "steam_appid.txt").unlink()
        (self.game / "REX.exe").write_bytes(b"x")
        with self.assertRaises(ValueError):
            actions.engine_install(pkg, self.game, do_save=True)
        with self.assertRaises(ValueError):
            actions.engine_install(self.game / "data", self.game)                # not a package
        self.assertFalse((self.game / "M2EX.exe").exists())


if __name__ == "__main__":
    unittest.main()
