"""EOP (M2TWEOP) mods: detection, the Lua check against the engine's eop.lua, EOP units, the converter.

The engine's real api.d.nut and eop.lua are private, so these use small made-up copies."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from twex import actions
from twex.ex import eop

API = """class Character {
    // string (read-only) - Full name.
    fullName = null,
    // @return bool
    function isGeneral() {}
}

::game <- {
    // @param cmd : string
    function runConsoleCommand(cmd) {}
    // @param msg : string
    function log(msg) {}
}

// Event registration.
::events <- {
    // Registers a handler.
    function on(name, handler) {}
    // Event: Engine trigger event.
    // CharacterSelected
    // Event: Engine trigger event.
    // FactionTurnStart
}
"""

LUA = """---@meta

--- Event: Engine trigger event.
---@type fun(eventData: table)
onCharacterSelected = nil

--- Event: Engine trigger event.
---@type fun()
onPluginLoad = nil

---@class M2TWEOP
local M2TWEOP = {}

--- Runs a console command.
function M2TWEOP.callConsole(cmd, args) end

--- Not implemented on this engine: accepted and ignored.
function M2TWEOP.toggleDeveloperMode() end

--- The mod folder.
function M2TWEOP.getModPath() end

---@class M2TWEOPDU
local M2TWEOPDU = {}

--- Adds a unit type.
function M2TWEOPDU.addEopEduEntryFromFile(path, idx) end

---@class character
---@field fullName string The name.
---@field loyaltyBonus integer No game system consumes it.
"""

PLUGIN = """require('myconfig')
local counter = 0
names = {"a", 'b', "c"}
function onPluginLoad()
    M2TWEOP.toggleDeveloperMode()
    M2TWEOP.enableAiBattles(true)
    M2TWEOPDU.addEopEduEntryFromFile(M2TWEOP.getModPath().."/eopData/extra/more.txt", 1000)
    M2TWEOPFBX.addFbxModel("x", "y", 1)
end
function onCharacterSelected(eventData)
    local ch = eventData.character
    if ch ~= nil and not ch:isGeneral() then
        M2TWEOP.callConsole("add_money", "100")
        ch.loyaltyBonus = 2
    else
        for i = 1, #names do
            print(names[i])
        end
    end
end
function onBattleCompleted(eventData) end
-- M2TWEOP.notInAComment()
"""


def _engine(tmp: Path) -> str:
    eng = tmp / "engine" / "docs" / "scripting" / "generated"
    for sub in ("m2", "rtw"):
        (eng / sub).mkdir(parents=True)
        (eng / sub / "api.d.nut").write_text(API, encoding="utf-8")
        (eng / sub / "eop.lua").write_text(LUA, encoding="utf-8")
    return str(tmp / "engine")


def _mod(tmp: Path) -> Path:
    root = tmp / "Third_Age_Test"
    (root / "data").mkdir(parents=True)
    scripts = root / "eopData" / "eopScripts"
    (scripts / "redist").mkdir(parents=True)
    (scripts / "luaPluginScript.lua").write_text(PLUGIN, encoding="utf-8")
    (scripts / "dkjson.lua").write_text("return {}", encoding="utf-8")
    (scripts / "redist" / "lib.lua").write_text("M2TWEOP.nope()", encoding="utf-8")
    (root / "eopData" / "config").mkdir()
    (root / "eopData" / "config" / "gameCfg.json").write_text(
        '{"isTacticalMapViewerNeeded": true, "isDXVKEnabled": false}', encoding="utf-8")
    (root / "eopData" / "unitTypes").mkdir()
    (root / "eopData" / "unitTypes" / "a.txt").write_text("type             My EOP Unit\ndictionary my_eop_unit\n",
                                                          encoding="utf-8")
    (root / "eopData" / "extra").mkdir()
    (root / "eopData" / "extra" / "more.txt").write_text("type             Second Unit\n", encoding="utf-8")
    return root


class Eop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("TWEX_HOME")
        os.environ["TWEX_HOME"] = str(Path(self.tmp.name) / "home")
        self.engine = _engine(Path(self.tmp.name))
        self.root = _mod(Path(self.tmp.name))

    def tearDown(self):
        if self.old is None:
            os.environ.pop("TWEX_HOME", None)
        else:
            os.environ["TWEX_HOME"] = self.old
        self.tmp.cleanup()

    def test_detect_and_files(self):
        d = eop.detect(self.root)
        self.assertTrue(d["is_eop"])
        self.assertEqual(d["known_mod"], "Third Age: Total War")
        self.assertEqual(d["scripts"], ["eopData/eopScripts/luaPluginScript.lua"])   # bundled + redist skipped
        self.assertFalse(eop.detect(Path(self.tmp.name) / "engine")["is_eop"])

    def test_check_lua(self):
        res = eop.check_lua(PLUGIN, "m2ex", self.engine)
        by = {}
        for f in res:
            by.setdefault(f["code"], []).append(f)
        self.assertEqual([f["line"] for f in by["eop.event_missing"]], [21])
        self.assertIn("Oct 2026", by["eop.event_missing"][0]["message"])
        self.assertEqual([f["message"].split(":")[0] for f in by["eop.call_missing"]], ["M2TWEOP.enableAiBattles"])
        self.assertEqual(by["eop.call_missing"][0]["severity"], "error")
        self.assertIn("M2TWEOP.toggleDeveloperMode", by["eop.call_ignored"][0]["message"])
        self.assertEqual(by["eop.table_missing"][0]["message"].split(":")[0], "M2TWEOPFBX")
        self.assertEqual(by["eop.member_ignored"][0]["severity"], "note")
        self.assertNotIn("notInAComment", str(res))
        self.assertEqual(eop.check_lua(PLUGIN, "m2ex", str(Path(self.tmp.name) / "none")), [])

    def test_units_settings_report(self):
        types = sorted(u["type"] for u in eop.eop_units(self.root))
        self.assertEqual(types, ["My EOP Unit", "Second Unit"])
        st = eop.settings(self.root)
        self.assertEqual([s["setting"] for s in st], ["isTacticalMapViewerNeeded"])
        r = eop.report(self.root, "rex", self.engine)
        self.assertEqual(r["lua_api"], "current")
        self.assertEqual(r["counts"]["eop.call_missing"], 1)
        self.assertTrue(any("port-report" in t for t in r["to_do"]))
        none = eop.report(self.root, "m2ex", str(Path(self.tmp.name) / "none"))
        self.assertEqual(none["lua_api"], "none")
        self.assertIn("note", none)

    def test_convert(self):
        r = eop.to_squirrel(PLUGIN, "m2ex", self.engine, name="eop_test")
        out = r["output"]
        self.assertIn('::events.on("CharacterSelected"', out)
        self.assertIn("::game.runConsoleCommand(", out)
        self.assertIn("::names", out)
        self.assertIn(".len()", out)
        self.assertIn("TWEX:", out)
        self.assertIn('require("myconfig")', out)
        self.assertIn('null /* TWEX: removed M2TWEOPFBX.addFbxModel', out)
        self.assertIn("M2TWEOP.callConsole", str(r["mapped"]))
        self.assertTrue(r["notes"])
        with self.assertRaises(ValueError):
            eop.to_squirrel(PLUGIN, "rex", str(Path(self.tmp.name) / "none"))
        sq = shutil.which("sq") or str(Path.home() / "ext" / "quirrel" / "build" / "bin" / "sq")
        if os.path.isfile(sq):
            f = Path(self.tmp.name) / "out.nut"
            f.write_text(out, encoding="utf-8")
            p = subprocess.run([sq, str(f), "--syntax-check"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_actions(self):
        r = actions.ex_eop_convert(str(self.root), "rex", mod=str(self.root), engine_source=self.engine)
        self.assertFalse(r["saved"])
        r = actions.ex_eop_convert(str(self.root), "rex", mod=str(self.root), engine_source=self.engine, do_save=True)
        self.assertTrue((self.root / "script" / "modules" / "eop_luapluginscript.nut").is_file())
        with self.assertRaises(ValueError):
            actions.ex_eop_convert(str(self.root), "m2tw")


if __name__ == "__main__":
    unittest.main()
