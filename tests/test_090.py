"""TWEX 0.9.0: archive compression and .strings.bin writing, checks that read the game's packs, the M2EX
script templates and their checkers, test packs and the feature scan, and the M2TW Build Tool's engine
modding, branches and remote builds."""
import codecs
import contextlib
import io
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest import mock

from twit import actions, cli
from twit.formats import lzo, packwrite, strings
from twit.formats.archive import Archive, lzo1x_decompress
from twit.mod import Mod
from twit.save import history

try:
    import lzo as reference_lzo
except ImportError:
    reference_lzo = None

HAVE_GIT = shutil.which("git") is not None


class Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self._env = mock.patch.dict(os.environ, {"TWIT_CONFIG": str(self.tmp / "cfg")})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._td.cleanup()


def samples():
    rnd = random.Random(7)
    out = [b"", b"a", b"ab", b"abc", b"abcd", b"aaaa" * 300, b"x" * 70000, bytes(range(256)) * 300,
           (Path(__file__).read_bytes() * 3)[:65536]]
    far = bytes(rnd.getrandbits(8) for _ in range(20000))
    out.append(far + bytes(rnd.getrandbits(8) for _ in range(30000)) + far[:6000])     # matches 48 KiB back
    for _ in range(120):
        alpha = b"abcdef"[:rnd.randint(1, 6)]
        out.append(bytes(rnd.choice(alpha) for _ in range(rnd.randint(0, 3000))))
        out.append(bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 200))) + b"monitor_event " * rnd.randint(0, 60))
    return out


class Lzo(unittest.TestCase):
    def test_every_stream_reads_back_through_both_decoders(self):
        from twit.studio.formats.pack import lzo1x
        for data in samples():
            z = lzo.compress(data)
            self.assertEqual(lzo1x_decompress(z, len(data)), data)
            if data:
                self.assertEqual(lzo1x(z, len(data)), data)

    @unittest.skipUnless(reference_lzo, "python-lzo (the reference library) isn't installed")
    def test_the_reference_library_reads_it(self):
        for data in samples():
            if data and len(data) <= 65536:
                self.assertEqual(reference_lzo.decompress(lzo.compress(data), False, len(data), algorithm="LZO1X"),
                                 data)

    def test_text_gets_smaller_and_the_same_files_make_the_same_archive(self):
        text = (Path(__file__).read_bytes() * 4)[:65536]
        self.assertLess(len(lzo.compress(text)), len(text) // 2)
        self.assertEqual(lzo.compress(text), lzo.compress(text))


FILES = {"data/export_descr_unit.txt": b"type Peasants\r\ndictionary Peasants\r\n" * 2000,
         "data/text/menu_english.txt": "¬\r\n{A}x\r\n".encode("utf-16"),
         "data/empty.txt": b"",
         "data/noise.bin": random.Random(3).randbytes(70000)}


class Archives(Tmp):
    def test_pack3_is_compressed_and_reads_back_with_both_readers(self):
        from twit.studio.formats.pack import Pack
        raw = packwrite.pack3(FILES, compress=False)
        z = packwrite.pack3(FILES)
        self.assertLess(len(z), len(raw) * 0.8)
        p = self.tmp / "data_0.pack"
        p.write_bytes(z)
        a, b = Archive(p), Pack(p)
        for name, data in FILES.items():
            self.assertEqual(a.read(name), data)
            self.assertEqual(b.read(name.lower()), data)
        noise = a.entries["data/noise.bin"]
        self.assertEqual(a._chunks[noise.index], 65536)          # random data: the block stays stored

    def test_build_reports_the_compression_and_store_turns_it_off(self):
        src = self.tmp / "src"
        (src / "text").mkdir(parents=True)
        (src / "text" / "a.txt").write_bytes(b"hello hello hello hello " * 500)
        out = actions.archive_build(src, self.tmp / "out" / "m.pack", "pack3", "data")
        self.assertIn("LZO1X", out["compression"])
        self.assertLess(out["bytes"], out["bytes_of_files"])
        stored = actions.archive_build(src, self.tmp / "out" / "m.pack", "pack3", "data", compress=False)
        self.assertGreater(stored["bytes"], out["bytes"])
        pak = actions.archive_build(src, self.tmp / "out" / "m.pak", "pak0")
        self.assertIn("no compression", pak["compression"])

    def test_pack4_stores_or_compresses_by_what_python_has(self):
        p = self.tmp / "v4.pack"
        p.write_bytes(packwrite.pack4(FILES))
        a = Archive(p)
        codecs_used = {e.codec for e in a.entries.values()}
        self.assertEqual(codecs_used <= {"stored", "zstd"}, True)
        if not packwrite.zstd_available():
            self.assertEqual(codecs_used, {"stored"})
            for name, data in FILES.items():
                self.assertEqual(a.read(name), data)


class StringsBin(Tmp):
    TXT = "¬ comment line\r\n{HELLO}Hello\\nworld\r\n{BYE}Goodbye\r\n\r\n¬{OFF}not this\r\n{TWO}two ¬ trailing note\r\n" \
          "{HELLO}Hello again\r\n"

    def write(self, name="menu_english.txt"):
        p = self.tmp / "data" / "text" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(codecs.BOM_UTF16_LE + self.TXT.encode("utf-16-le"))
        return p

    def test_parse_like_the_engine(self):
        got = strings.parse_txt(self.TXT)
        self.assertEqual(got, [("HELLO", "Hello again"), ("BYE", "Goodbye"), ("TWO", "two ")])
        self.assertEqual(strings.unescape("a\\nb\\tc\\0gone"), "a\nb\tc")

    def test_the_engine_header_and_round_trip(self):
        from twit.studio.formats import stringsbin
        data = strings.write_bin([("A", "x"), ("B", "yz")])
        self.assertEqual(struct.unpack_from("<I", data)[0], 0x8000002)
        self.assertEqual(struct.unpack_from("<HH", data), (2, 2048))      # how M2EX Studio's reader sees it
        self.assertEqual(stringsbin.read(data), [("A", "x"), ("B", "yz")])
        enum = strings.write_bin([("A", "x")], strings.ENUMERATED)
        self.assertEqual(struct.unpack_from("<I", enum)[0], 0x8000001)
        self.assertEqual(stringsbin.read(enum), [("", "x")])
        with self.assertRaises(strings.StringsError):
            strings.write_bin([("A", "bad\0value")])

    def test_strings_build_plans_beside_the_txt_and_picks_the_style(self):
        p = self.write()
        out = actions.strings_build(p)
        self.assertEqual(out["style"], "hashed")
        self.assertFalse(out["saved"])
        self.assertEqual(out["plan"]["changes"][0]["file"], "menu_english.txt.strings.bin")
        self.assertEqual(actions.strings_build(self.write("shared.txt"))["style"], "enumerated")
        saved = actions.strings_build(p, do_save=True)
        self.assertTrue(saved["saved"])
        back = actions.strings_bin(p.with_name("menu_english.txt.strings.bin"))
        self.assertEqual(back["entries"], 3)
        self.assertEqual(back["first"][0], {"tag": "HELLO", "text": "Hello again"})


def game_with_packs(root: Path) -> Path:
    """A game folder whose data is only in packs/data_0.pack, as a real install keeps it."""
    from .fixtures_full import make_m2ex_mod
    loose = make_m2ex_mod(root.parent / "loose")
    files = {"data/" + p.relative_to(loose / "data").as_posix(): p.read_bytes()
             for p in (loose / "data").rglob("*") if p.is_file()}
    (root / "packs").mkdir(parents=True)
    (root / "packs" / "data_0.pack").write_bytes(packwrite.pack3(files))
    (root / "data").mkdir()
    return root


class ChecksReadPacks(Tmp):
    def test_a_mod_finds_files_only_in_the_games_packs(self):
        try:
            game = game_with_packs(self.tmp / "game")
        except ImportError:
            self.skipTest("no full fixture")
        mod = self.tmp / "game" / "mods" / "m" / "data"
        mod.mkdir(parents=True)
        m = Mod(mod.parent, game)
        p = m.data_file("export_descr_unit.txt")
        self.assertIsNotNone(p)
        self.assertIn("(pack data_0.pack)", m.rel(p))
        self.assertTrue(str(p).startswith(str(self.tmp / "cfg")))
        self.assertIn("imperial_campaign", m.campaigns())
        off = Mod(mod.parent, game, packs=False)
        self.assertIsNone(off.data_file("export_descr_unit.txt"))
        with mock.patch.dict(os.environ, {"TWIT_PACKS": "0"}):
            self.assertIsNone(Mod(mod.parent, game).data_file("export_descr_unit.txt"))

    def test_check_reports_what_it_read_from_packs(self):
        try:
            game = game_with_packs(self.tmp / "game")
        except ImportError:
            self.skipTest("no full fixture")
        mod = self.tmp / "game" / "mods" / "m"
        (mod / "data").mkdir(parents=True)
        rep = actions.check(mod, game, game="m2ex")
        self.assertTrue(rep["read_from_packs"])
        self.assertIn("descr_strat.txt", rep["files_read"])
        self.assertTrue(any("archives" in n for n in rep["notes"]))


class Templates(Tmp):
    def test_sixty_seven_templates_with_what_they_need(self):
        from twit.script import templates
        cat = templates.catalogue()
        self.assertEqual(len(cat), 74)
        self.assertTrue(all(v["about"] for v in cat.values()))
        self.assertEqual(cat["court_favour"]["needs"], ["00_panel_kit", "01_event_engine"])
        # court_favour is written once for both games: the set's file is a stub, the header is the shared file's
        self.assertEqual(cat["court_favour"]["shared_file"], "script/dlva/panels/court_favour.nut")
        self.assertIn("02_options", cat["court_favour"]["optional"])
        self.assertEqual(templates.closure(["culture_mechanics"]),
                         ["00_panel_kit", "01_event_engine", "03_customs_engine", "culture_mechanics"])

    def test_add_plans_the_modules_and_the_renderer(self):
        game = self.tmp / "game"
        game.mkdir()
        out = actions.script_template_add(game, ["court_favour"])
        rels = sorted(c["file"] for c in out["plan"]["changes"])
        self.assertEqual(rels, ["script/dlva/battle_stats.nut", "script/dlva/game_core.nut", "script/dlva/map_layers.nut",
                                "script/dlva/models.nut", "script/dlva/panel_kit.nut", "script/dlva/panels.nut",
                                "script/dlva/panels/art.nut", "script/dlva/panels/court_favour.nut",
                                "script/dlva/panels/event_engine.nut", "script/dlva/panels_config.nut",
                                "script/dlva/ui_registry.nut", "script/m2ex/00_panel_kit.nut",
                                "script/m2ex/01_event_engine.nut", "script/m2ex/court_favour.nut",
                                "script/modules/00_compat.nut", "script/ui/dlva.nut", "script/ui/dlva/draw.nut",
                                "script/ui/dlva/game.nut", "script/ui/dlva/input.nut", "script/ui/dlva/marks.nut",
                                "script/ui/dlva/movie.nut", "script/ui/dlva/scrolls.nut", "script/ui/dlva/services.nut",
                                "script/ui/dlva/settings.nut", "script/ui/dlva/theme.nut", "script/ui/dlva/widgets.nut",
                                "script/ui/panel_kit_renderer.nut"])
        self.assertTrue(any("ui_main_patch" in n for n in out["notes"]))
        saved = actions.script_template_add(game, ["ai_navy"], do_save=True)
        self.assertTrue((game / "script" / "m2ex" / "ai_navy.nut").is_file())
        self.assertTrue((game / "script" / "modules" / "00_compat.nut").is_file())
        self.assertTrue(any("dry run" in n for n in saved["notes"]))
        self.assertEqual(len(history(game)), 1)

    def test_the_rex_set(self):
        from twit.script import templates
        cat = templates.catalogue("rex")
        self.assertEqual(len(cat), 62)          # 61 modules and 00_core
        self.assertNotIn("holy_cities", cat)
        # 00_core's services now live in dlva/game_core.nut, which ships with the UI framework (00_panel_kit)
        self.assertEqual(cat["vassal_annexation"]["shared_file"], "script/dlva/panels/vassal_annexation.nut")
        self.assertIn("00_panel_kit", cat["vassal_annexation"]["needs"])
        self.assertIn("00_panel_kit", cat["00_core"]["needs"])
        game = self.tmp / "rome"
        game.mkdir()
        out = actions.script_template_add(game, ["vassal_annexation"], game="rex")
        rels = sorted(c["file"] for c in out["plan"]["changes"])
        self.assertIn("script/dlva/game_core.nut", rels)
        self.assertIn("script/dlva/panels/vassal_annexation.nut", rels)
        self.assertIn("script/modules/00_compat.nut", rels)
        self.assertFalse(any(r.startswith("script/m2ex/") for r in rels))
        with self.assertRaisesRegex(ValueError, "only in the M2EX"):
            actions.script_template_add(game, ["holy_cities"], game="rex")

    def test_documents_and_source(self):
        self.assertIn("belongsHere", actions.script_template("load_modules")["text"])
        self.assertIn("PREFIX", actions.script_template("ai_navy", source=True)["source"])
        with self.assertRaises(ValueError):
            actions.script_template("no_such_template")


class SquirrelCheckers(Tmp):
    BAD = ('local base = 1\nlocal t = {}\ndelete t["a"]\nlocal s = "x".find("y")\n::campaign.foo()\n'
           'later()\nlocal function later() { return format("%d", 1) }\n::game.runScriptCommand("set_religion x c")\n'
           'local u = {}\nu.name = "y"\n')

    def test_each_pitfall(self):
        from twit.script import nutcheck
        kinds = {f["check"] for f in nutcheck.pitfalls(self.BAD)}
        for k in ("base", "delete", "find", "campaign", "hoist", "onestring"):
            self.assertIn("pitfalls." + k, kinds)

    def test_lint_and_free_names(self):
        from twit.script import nutcheck
        found = nutcheck.lint("function f() {\n  local x = [1, 2\n}\n")
        self.assertTrue(any(f["check"] == "lint.brackets" for f in found))
        free = {f["what"].split()[0] for f in nutcheck.freevars(self.BAD)}
        self.assertIn("format", free)

    @unittest.skipUnless(Path(__file__).resolve().parents[1].joinpath("src/twit/script/templates/script").is_dir(),
                         "templates not shipped")
    def test_the_shipped_templates_compile_their_brackets(self):
        res = actions.script_lint(Path(__file__).resolve().parents[1] / "src/twit/script/templates/script",
                                  ["lint"])
        # m2ex 74, rex 62, the loader, the kit core, the renderer and the 39 other UI framework files
        # (21 of them the modules written once for both games, in script/dlva/panels)
        self.assertEqual(res["files"], 178)
        self.assertFalse([r["file"] for r in res["results"] if any(f["check"] == "lint.brackets" for f in r["findings"])])

    def test_lint_on_a_file_from_the_command_line(self):
        f = self.tmp / "bad.nut"
        f.write_text(self.BAD, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["script", "lint", str(f), "--only", "pitfalls"]), 1)


class TestPacks(Tmp):
    def mod(self):
        m = self.tmp / "mod"
        (m / "data" / "world" / "maps" / "campaign" / "imperial_campaign").mkdir(parents=True)
        (m / "data" / "world" / "maps" / "campaign" / "imperial_campaign" / "campaign_script.txt").write_text(
            "script\nmessage_prompt hello\nend_script\n")
        (m / "data" / "descr_ex.txt").write_text("unit_replenish_rate 0.2\n")
        return m

    def test_feature_scan_follows_the_hub_catalogue(self):
        out = actions.feature_scan(self.mod(), used_only=True)
        used = {f["id"] for f in out["features"]}
        self.assertEqual(used, {"message_prompt", "autoreplenishment"})
        self.assertEqual(out["total"], 85)

    def test_new_check_install_undo_and_report(self):
        packs = self.tmp / "packs"
        actions.testpack_new(packs, "m2ex-prompt-basics", "m2ex", features=["message_prompt"], do_save=True)
        pack = packs / "m2ex-prompt-basics"
        self.assertTrue(actions.testpack_check(pack)["ok"])
        (pack / "overlay" / "data" / "descr_ex.txt").write_text("unit_replenish_rate 0.5\n")
        mod = self.mod()
        out = actions.testpack_install(pack, mod, do_save=True)
        self.assertTrue(out["saved"])
        self.assertIn("0.5", (mod / "data" / "descr_ex.txt").read_text())
        entry = history(mod)[0]["id"]
        actions.undo(mod, entry)
        self.assertIn("0.2", (mod / "data" / "descr_ex.txt").read_text())
        rep = actions.testpack_report(pack, result="PASS", results={"it loads": "PASS"})
        self.assertIn("m2ex-prompt-basics", rep["text"])
        self.assertIn("it loads: PASS", rep["text"])

    def test_bad_packs_and_which_builds_can_run_them(self):
        bad = self.tmp / "packs" / "Bad Id"
        bad.mkdir(parents=True)
        (bad / "pack.json").write_text(json.dumps({"schema": 2, "id": "Bad Id", "engine": "x", "tests": []}))
        v = actions.testpack_check(bad)
        self.assertFalse(v["ok"])
        self.assertGreaterEqual(len(v["problems"]), 4)
        actions.testpack_new(self.tmp / "packs", "rex-prompt", "rex", features=["message_prompt"], do_save=True)
        actions.testpack_new(self.tmp / "packs", "rex-future", "rex", features=["something_new"], do_save=True)
        game = self.tmp / "game"
        game.mkdir()
        (game / "REX.exe").write_bytes(b"MZ" + b"\0" * 100)
        fake = {"folder": str(game), "installs": [{"game": "rex", "commit": "fe8291f3f",
                                                   "matrix": {"label": "x", "features": ["message_prompt"]}}]}
        with mock.patch("twit.engine.detect.status", return_value=fake):
            got = {r["id"]: r for r in actions.testpack_list(self.tmp / "packs", game)["packs"] if r["id"]}
        self.assertTrue(got["rex-prompt"]["applies"])
        self.assertFalse(got["rex-future"]["applies"])


EVENT = {"name": "ModTestGoldenAge", "port": "m2ex", "kind": "native", "trigger_source": "state",
         "context": "faction", "conditions": ["FactionIsLocal"],
         "actions": [{"action": "set_event_counter", "counter": "golden_age", "value": 1}]}


class EngineModding(Tmp):
    def mod(self):
        m = self.tmp / "mod"
        camp = m / "data" / "world" / "maps" / "campaign" / "imperial_campaign"
        camp.mkdir(parents=True)
        (camp / "campaign_script.txt").write_bytes(b"script\r\nend_script\r\n")
        (m / "data" / "export_descr_buildings.txt").write_bytes(b"building x\r\n    cost 100\r\n")
        (m / "data" / "export_descr_character_traits.txt").write_bytes(
            b"Trait GoodCommander\r\n    Characters family\r\n    Level Good\r\n        Effect Command 1\r\n")
        return m

    def test_catalogues(self):
        self.assertEqual(actions.engine_mod_catalog("hooks", limit=0)["total"], 24)
        self.assertGreater(actions.engine_mod_catalog("conditions", "rex", limit=0)["total"], 100)
        self.assertTrue(actions.engine_mod_catalog("events", "m2ex", "FactionTurnStart")["items"])

    def test_validate_and_render(self):
        ok = actions.engine_mod_validate(EVENT, None, "campaign")
        self.assertTrue(ok["ok"], ok["errors"])
        bad = actions.engine_mod_validate({**EVENT, "conditions": ["NoSuchCondition"]})
        self.assertFalse(bad["ok"])
        r = actions.engine_mod_render(EVENT, "campaign")
        self.assertIn("monitor_event", r["content"])
        sq = actions.engine_mod_render(EVENT, "squirrel")     # plugins can't see the event: the Build Tool's rule
        self.assertFalse(sq["ok"])
        self.assertIn("context-free", sq["errors"][0])
        self.assertTrue(actions.engine_mod_render({**EVENT, "conditions": []}, "squirrel")["ok"])

    def test_apply_is_a_plan_then_a_save_with_undo(self):
        mod = self.mod()
        before = (mod / "data/world/maps/campaign/imperial_campaign/campaign_script.txt").read_bytes()
        plan = actions.engine_mod_apply(EVENT, mod)
        self.assertFalse(plan["saved"])
        self.assertEqual(len(plan["plan"]["changes"]), 2)
        self.assertEqual((mod / "data/world/maps/campaign/imperial_campaign/campaign_script.txt").read_bytes(),
                         before)
        saved = actions.engine_mod_apply(EVENT, mod, do_save=True)
        text = (mod / "data/world/maps/campaign/imperial_campaign/campaign_script.txt").read_bytes()
        self.assertIn(b"include_script m2tw_build_manager/mod_test_golden_age.txt\r\n", text)   # CRLF kept
        self.assertFalse((mod / ".m2tw-build-manager").exists())       # TWIT's history, not the Build Tool's
        self.assertTrue(saved["saved"])
        actions.undo(mod, history(mod)[0]["id"])
        self.assertEqual((mod / "data/world/maps/campaign/imperial_campaign/campaign_script.txt").read_bytes(),
                         before)

    def test_squirrel_output_makes_a_plugin_manifest(self):
        mod = self.mod()
        out = actions.engine_mod_apply({**EVENT, "conditions": []}, mod, "squirrel")
        rels = {c["file"] for c in out["plan"]["changes"]}
        self.assertIn("script/manifest.nut", rels)
        self.assertIn("script/m2tw_build_manager/mod_test_golden_age_events.nut", rels)

    def test_edit_data_and_trigger(self):
        mod = self.mod()
        out = actions.engine_mod_edit_data(mod, {"operations": [{"op": "replace", "target": "edb", "old": "cost 100",
                                                                  "new": "cost 150"}]}, do_save=True)
        self.assertTrue(out["saved"])
        self.assertIn(b"cost 150\r\n", (mod / "data/export_descr_buildings.txt").read_bytes())
        with self.assertRaises(ValueError):
            actions.engine_mod_edit_data(mod, [{"op": "replace", "path": "../outside.txt", "old": "a", "new": "b"}])
        trig = {"name": "MOD_Trait_Trigger", "target": "trait", "when_to_test": "CharacterTurnStart",
                "conditions": [{"condition": "IsGeneral"}], "effects": [{"trait": "GoodCommander", "points": 1,
                                                                          "chance": 20}]}
        t = actions.engine_mod_trigger(trig, mod, do_save=True)
        self.assertTrue(t["ok"], t.get("errors"))
        self.assertIn(b"Trigger MOD_Trait_Trigger", (mod / "data/export_descr_character_traits.txt").read_bytes())

    def test_additions_preview_without_a_branch(self):
        cond = {"name": "ModTestCharacterPresent", "port": "both", "context": "character",
                "requirements": "character_record", "expression": "et.character_record() != null",
                "description": "x", "sample": "ModTestCharacterPresent"}
        out = actions.engine_mod_add("condition", cond)
        self.assertTrue(out["ok"])
        self.assertIn("ModTestCharacterPresent", out["snippets"]["condition"])
        self.assertFalse(out["saved"])
        dup = actions.engine_mod_add("condition", {**cond, "name": "IsGeneral"})
        self.assertFalse(dup["ok"])
        ev = actions.engine_mod_add("event", EVENT)
        self.assertFalse(ev["ok"])                   # a state event goes into a mod, not the engine
        with self.assertRaises(ValueError):
            actions.engine_mod_add("condition", cond, do_save=True)         # no repo or branch


@unittest.skipUnless(HAVE_GIT, "git isn't installed")
class Branches(Tmp):
    def source(self):
        src = self.tmp / "m2tw"
        src.mkdir()
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@t"}
        subprocess.run(["git", "init", "-q", "-b", "2022", str(src)], check=True, env=env)
        (src / "build.py").write_text("print('build')\n")
        subprocess.run(["git", "-C", str(src), "add", "-A"], check=True, env=env)
        subprocess.run(["git", "-C", str(src), "commit", "-q", "-m", "first"], check=True, env=env)
        return src

    def test_repo_branch_and_checkout(self):
        src = self.source()
        repo = self.tmp / "branches.git"
        plan = actions.engine_branch_repo(repo, str(src))
        self.assertFalse(plan["ran"])
        self.assertFalse(repo.exists())
        self.assertTrue(actions.engine_branch_repo(repo, str(src), run=True)["ok"])
        st = actions.engine_branches(repo)
        self.assertTrue(st["bare"])
        self.assertTrue(actions.engine_branch_new(repo, "my-feature", "origin/2022", run=True)["ok"])
        self.assertIn("my-feature", [b["name"] for b in actions.engine_branches(repo)["branches"]])
        with self.assertRaises(ValueError):
            actions.engine_branch_new(repo, "my-feature")
        out = actions.engine_branch_checkout(repo, "my-feature", self.tmp / "wt", run=True)
        self.assertTrue(out["ok"])
        self.assertTrue((self.tmp / "wt" / "build.py").is_file())

    def test_remote_build_is_a_plan_of_commands(self):
        src = self.source()
        out = actions.engine_remote_build(src, "builder@winbox", config="Release", game="m2ex",
                                          out=self.tmp / "back")
        self.assertFalse(out["ran"])
        cmds = [s["command"] for s in out["steps"]]
        self.assertTrue(any("bundle create" in c for c in cmds))
        self.assertTrue(any("py build.py m2 --release --build --pack" in c for c in cmds))
        self.assertTrue(any("M2EX.7z" in c for c in cmds))
        with self.assertRaises(ValueError):
            actions.engine_remote_build(src, "x; rm -rf /")
        with self.assertRaises(ValueError):
            actions.engine_remote_build(src, "builder@winbox", config="Fast")        # build.py can't
        fast = actions.engine_remote_build(src, "builder@winbox", config="Fast", method="msbuild")
        self.assertEqual(fast["packages"], [])

    def test_vm_check_reads_only(self):
        out = actions.engine_vm_check()
        self.assertIn("git", out["found"])


class Commands(Tmp):
    def test_the_new_commands_parse(self):
        p = cli.build_parser()
        for argv in (["archive", "strings-build", "x.txt"], ["script", "templates"], ["script", "lint", "x"],
                     ["testpack", "list", "x"], ["features", "m"], ["engine", "mod-catalog", "hooks"],
                     ["engine", "add", "condition", "d.json"], ["engine", "remote-build", "s", "h"],
                     ["engine", "vm-check"]):
            p.parse_args(argv)

    def test_engine_catalog_from_the_command_line(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["engine", "mod-catalog", "hooks", "--limit", "3"]), 0)


if __name__ == "__main__":
    unittest.main()
