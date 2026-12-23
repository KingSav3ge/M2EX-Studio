"""The link to Med2 Save Parser (a separate program by Myarta / Grommit), with a stand-in for it: a save here is a small json."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from twex import actions, savetool as st
from twex.savetool import SaveToolError

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

STAND_IN = r'''
import json, shlex, sys
a = sys.argv[1:]
def opt(k):
    return a[a.index(k) + 1] if k in a else None
def put(text):
    if opt("--out"): open(opt("--out"), "w", encoding="utf-8-sig").write(text)
    else: sys.stdout.buffer.write(text.replace("\n", "\r\n").encode("utf-8"))
if a[0] == "check-antitraits":
    put("x\n3 traits, 2 with AntiTraits, 1 with NoGoingBackLevel\n\n== kingdoms.exe: AntiTraits with NoGoingBackLevel 2 or more: 1 traits\n   about it\n"
        "  line      5  Drink: NoGoingBackLevel 5 of 6\n\n== both engines: traits named by two or more AntiTraits lists: 1\n-- 1 whose\n"
        "  Austere: named by 2 (Drink, Arse)\n      can be held together: x\n")
    sys.exit(0)
d = json.load(open(a[1], encoding="utf-8"))
if d.get("new"):
    sys.stderr.write("classes newer than m2sav\n"); sys.exit(3)
if a[0] == "info":
    put("file          a.sav\ncampaign      campaign/x\nload check    loads\n              flags 1\n")
elif a[0] == "scan":
    put("severity\tcheck\twhere\ttext\nwarning\twalls/level\tPécs (hungary)\tis a village\n" + ("note\tfull\tBéla\tat the limit\n" if "--notes" in a else ""))
elif a[0] == "settlements":
    put("path\tname\tpopulation\n/9/0\tPécs\t%d\n" % d["population"])
elif a[0] == "diff":
    put("date  1 -> 2\n\n== factions\n  hungary: treasury 5 -> 9\n\n== diplomacy: no changes\n")
elif a[0] == "json" and "--raw" in a:
    put(json.dumps({"/": {"$class": "WORLD", "$path": "/", "$offset": 12, "settlements": [
        {"$class": "SETTLEMENT", "$path": "/9/0", "$offset": 100 + len(str(d["treasury"])), "mechanics": {"population": d["population"]}}],
        "economics": {"$class": "ECONOMICS", "$path": "/13/0/2", "$offset": 7, "treasury": d["treasury"]},
        "units": [{"$class": "UNIT", "$path": "/13/0/3/%d" % n, "$offset": 50 + n, "soldiers": 80 + n} for n in range(d["units"])]}}, indent=2, ensure_ascii=False))
elif a[0] == "json":
    put(json.dumps({"mod_folder": d["mod"], "factions": [
        {"name": "hungary", "active": True, "player": True, "treasury": d["treasury"], "leader": "@1", "heir": None, "capital": "Pécs",
         "settlements": ["Pécs"], "stances": {"poland": "allied", "venice": "war"}}, {"name": "poland", "active": False, "stances": {}}],
        "characters": [{"id": "@1", "name": "Béla", "faction": "hungary", "age": 32, "leader": True, "characters_and_agent": "@2",
                        "traits": [{"name": "Drink", "level": 1}], "ancillaries": ["cup"], "path": "/13/0/1"}],
        "characters_and_agents": [{"id": "@2", "name": "Béla", "type": "named character", "faction": "hungary", "x": 3, "y": 4, "path": "/13/0/9"}],
        "armies": [{"faction": "hungary", "garrison_of": "Pécs", "units": [{"type": "Spearmen"}, {"type": "Ghosts"}], "soldiers": 80, "path": "/13/0/3"}],
        "settlements": [{"name": "Pécs", "faction": "hungary", "governor": "@2", "buildings": [{"name": "walls"}], "path": "/9/0"}]}, ensure_ascii=False))
elif a[0] == "apply":
    for n, line in enumerate(open(a[2], encoding="utf-8").read().splitlines(), 1):
        w = shlex.split(line)
        if w[1] not in ("hungary", "Pécs", "none"):
            sys.stderr.write("error: line %d failed: no faction '%s'. Nothing written\n" % (n, w[1])); sys.exit(2)
        print("== line %d: %s" % (n, line)); print("%s: %s" % (w[1], w[2]))
        d[{"set-treasury": "treasury", "set-population": "population", "set-unit": "units"}[w[0]]] = int(w[2])
    json.dump(d, open(opt("--out"), "w", encoding="utf-8"))
    if d.get("touch"): open(a[1], "a").write(" ")
    sys.stderr.write("warning: look at it\n")
'''


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.tool = self.dir / "tool"
        self.tool.mkdir()
        (self.tool / st.CLI).write_bytes(b"")
        (self.dir / "stand_in.py").write_text(STAND_IN, "utf-8")
        for p in (mock.patch.dict(os.environ, {"TWEX_CONFIG": str(self.dir / "config"), "PYTHONIOENCODING": "utf-8"}),
                  mock.patch.object(st, "_command", lambda exe: [sys.executable, str(self.dir / "stand_in.py")])):
            p.start()
            self.addCleanup(p.stop)
        self.mod = self.dir / "mods" / "m"
        d = self.mod / "data"
        (d / "world" / "maps" / "base").mkdir(parents=True)
        (d / "descr_sm_factions.txt").write_text("; x\nfaction\t\thungary, spawned\nculture x\n", "latin-1")
        (d / "export_descr_unit.txt").write_text("type             Spearmen\n", "latin-1")
        (d / "export_descr_character_traits.txt").write_text("\n\n\n\nTrait Drink\n", "latin-1")
        (d / "world" / "maps" / "base" / "descr_regions.txt").write_bytes("Baranya\n\tPécs\n\thungary\n\tRebels\n\t1 2 3\n".encode("latin-1"))
        self.sav = self.save("a.sav")
        self.out = self.dir / "made" / "b.sav"

    def save(self, name, **more):
        p = self.dir / name
        p.write_text(json.dumps({"mod": str(self.mod), "treasury": 5, "population": 900, "units": 3, **more}), "utf-8")
        return p

    def ready(self):
        actions.saves_tool(self.tool)


class Finding(Case):
    def test_nothing_works_without_it_and_the_page_is_named(self):
        self.assertFalse(actions.saves_tool()["ready"])
        with self.assertRaisesRegex(SaveToolError, "github.com/grommit/m2sav-release/releases"):
            actions.saves_show(self.sav)
        self.assertEqual(actions.check(self.mod, only=["antitraits"], game="m2ex")["findings"], [])

    def test_remember_and_forget(self):
        self.assertTrue(actions.saves_tool(self.tool / st.CLI)["ready"])
        self.assertTrue(actions.saves_tool()["ready"])
        with self.assertRaises(SaveToolError):
            actions.saves_tool(self.dir)
        (self.tool / st.CLI).rename(self.tool / "moved")
        self.assertIn("isn't in", actions.saves_tool()["next"])
        self.assertIsNone(actions.saves_tool("none")["folder"])


class Reading(Case):
    def setUp(self):
        super().setUp()
        self.ready()

    def test_every_view(self):
        got = {w: actions.saves_show(self.sav, w)["rows"] for w in st.VIEWS}
        self.assertEqual(got["overview"][2]["is"], "loads; flags 1")
        self.assertEqual(got["problems"][0]["in_the_mod"], "data/world/maps/base/descr_regions.txt:2")
        self.assertEqual((got["factions"][0]["leader"], got["factions"][0]["in_the_mod"]), ("Béla", "data/descr_sm_factions.txt:2"))
        self.assertEqual((got["characters"][0]["role"], got["characters"][0]["x"]), ("leader", 3))
        self.assertEqual((got["settlements"][0]["population"], got["settlements"][0]["governor"]), (900, "Béla"))
        self.assertEqual((got["armies"][0]["army"], got["armies"][0]["not_in_the_mod"]), ("garrison of Pécs", ["Ghosts"]))
        self.assertEqual(got["diplomacy"], [{"faction": "hungary", "allied": "poland", "at_war": "venice", "in_the_mod": "data/descr_sm_factions.txt:2"}])

    def test_narrowed(self):
        self.assertEqual(actions.saves_show(self.sav, "problems", notes=True)["count"], 2)
        self.assertEqual(actions.saves_show(self.sav, "problems", faction="hungary", notes=True)["count"], 1)
        self.assertEqual(actions.saves_show(self.sav, "factions", match="POLAND")["count"], 1)
        with self.assertRaises(SaveToolError):
            actions.saves_show(self.sav, "armies", faction="nobody")

    def test_a_save_from_a_newer_build(self):
        with self.assertRaisesRegex(SaveToolError, "newer engine build"):
            actions.saves_show(self.save("n.sav", new=True))

    def test_compare(self):
        r = actions.saves_compare(self.sav, self.save("b.sav"))
        self.assertEqual((r["changes"]["factions"], r["changes"]["diplomacy"]), (["  hungary: treasury 5 -> 9"], ["no changes"]))

    def test_traits(self):
        self.assertEqual([(t["trait"], t["line"]) for t in actions.saves_antitraits(self.mod)["traits"]], [("Drink", 5), ("Austere", 0)])
        f = actions.check(self.mod, only=["antitraits"], game="m2ex")["findings"]
        self.assertEqual(sorted(x["code"] for x in f), ["antitraits.no_going_back", "antitraits.shared"])


class Editing(Case):
    def setUp(self):
        super().setUp()
        self.ready()

    def edit(self, *lines, out=None, save=False, sav=None):
        return actions.saves_edit(sav or self.sav, list(lines), out or self.out, None, save)

    def test_shown_first_then_written(self):
        before = self.sav.read_bytes()
        r = self.edit("set-treasury hungary 5000", 'set-population "Pécs" 1200')
        self.assertFalse(self.out.exists())
        self.assertEqual([(c["of"], c["field"], c["before"], c["after"]) for c in r["changes"]],
                         [("Pécs", "mechanics.population", "900", "1200"), ("hungary", "treasury", "5", "5000")])
        self.assertEqual(len(r["plan"]["changes"]), 1)
        self.assertTrue(self.edit("set-treasury hungary 5000", save=True)["saved"])
        self.assertEqual(json.loads(self.out.read_text("utf-8"))["treasury"], 5000)
        self.assertEqual(self.sav.read_bytes(), before)
        self.assertEqual(list((self.dir / "config" / "m2sav-work").iterdir()), [])

    def test_records_that_come_and_go(self):
        r = self.edit("set-unit none 5")
        self.assertEqual([(c["record"], c["path"], c["before"], c["after"]) for c in r["changes"] if c["field"] == "units.soldiers" or c["field"] == "soldiers"],
                         [("UNIT", "/13/0/3/3", None, "83"), ("UNIT", "/13/0/3/4", None, "84")])
        r = self.edit("set-unit none 2")
        self.assertEqual([c["before"] for c in r["changes"] if c["field"].endswith("soldiers")], ["82"])

    def test_never_over_a_file_or_in_a_saves_folder(self):
        for bad in (self.sav, self.mod / "saves" / "x.sav", self.dir / "SAVES" / "deeper" / "x.sav", self.dir / "x.txt", ""):
            with self.assertRaises(SaveToolError):
                actions.saves_edit(self.sav, ["set-treasury hungary 1"], bad, None, True)
        self.assertEqual(json.loads(self.sav.read_text("utf-8"))["treasury"], 5)

    def test_refused_edits(self):
        for bad in ("set-treasury hungary", "script-swap a b", "set-treasury hungary 1 --out x", "set-treasury hungary 1\nset-age a 1", 'set-age "x', ""):
            with self.assertRaises(SaveToolError):
                self.edit(bad)
        with self.assertRaisesRegex(SaveToolError, "no faction 'nobody'"):
            self.edit("set-treasury nobody 1", save=True)
        self.assertFalse(self.out.exists())

    def test_nothing_changes(self):
        r = self.edit("set-treasury hungary 5", save=True)
        self.assertEqual((r["saved"], r["plan"]["changes"], self.out.exists()), (False, [], False))

    def test_a_save_that_changes_meanwhile(self):
        with self.assertRaisesRegex(SaveToolError, "changed while"):
            self.edit("set-treasury hungary 6", save=True, sav=self.save("t.sav", touch=True))
        self.assertFalse(self.out.exists())

    def test_the_command_reads_a_list(self):
        from twex import cli
        f = self.dir / "list.txt"
        f.write_text("# mine\nset-treasury hungary 7\n", "utf-8")
        with mock.patch("sys.stdout"):
            cli.main(["saves", "edit", str(self.sav), str(self.out), "--list", str(f), "--save"])
        self.assertEqual(json.loads(self.out.read_text("utf-8"))["treasury"], 7)


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class Window(Case):
    def test_the_page(self):
        from PySide6.QtWidgets import QApplication, QMessageBox
        from twex.gui.window import MainWindow
        _app = QApplication.instance() or QApplication([])
        w = MainWindow(background=False)
        self.addCleanup(w.close)
        w.sv_exe.setText(str(self.tool))
        w.do_saves_tool()
        self.assertIn("Ready", w.sv_state.text())
        w.sv_save.setText(str(self.sav))
        for n, v in enumerate(st.VIEWS):
            w.sv_what.setCurrentIndex(n)
            w.do_saves_show()
            self.assertGreater(w.sv_table.rowCount(), 0, v)
        w.sv_new.setText(str(self.save("b.sav")))
        w.do_saves_compare()
        self.assertEqual(w.sv_changes.rowCount(), 3)
        w.sv_args.setText("hungary 77")
        w._sv_add()
        self.assertEqual(w.sv_list.count(), 1)
        w.sv_out.setText(str(self.out))
        w.do_saves_edit()
        self.assertEqual(w.sv_diff.item(0, 4).text(), "77")
        self.assertIn("treasury  5 -> 77", w.out.toPlainText())
        self.assertTrue(w.save_btn.isEnabled())
        with mock.patch("twex.gui.window.QMessageBox.question", return_value=QMessageBox.Yes) as asked:
            w.save_btn.click()
        self.assertIn("new save", asked.call_args[0][2])
        self.assertEqual(json.loads(self.out.read_text("utf-8"))["treasury"], 77)
        w.mod.setText(str(self.mod))
        w.do_saves_antitraits()
        self.assertEqual(w.sv_table.rowCount(), 2)


if __name__ == "__main__":
    unittest.main()
