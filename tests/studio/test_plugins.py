"""The plugin system: finding plugins, refusing bad ones, loading a user
plugin, keeping a broken one out, and switching one off."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from fixtures import make_mod  # noqa: E402
from twex.studio import plugins  # noqa: E402
from twex.studio.ui.window import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])

GOOD = '''
from PySide6.QtWidgets import QLabel
seen = []
def register(ctx):
    ctx.add_system("hello", "Hello", QLabel("hi"))
    ctx.on_doc(lambda doc: seen.append(("doc", doc.mod.root.name)))
    ctx.on_selection(lambda info: seen.append(("sel", info.title if info else None)))
    ctx.settings["count"] = ctx.settings.get("count", 0) + 1
'''


def manifest(folder: Path, pid: str, **over) -> None:
    folder.mkdir(parents=True)
    data = {"format": plugins.FORMAT, "id": pid, "name": pid.title(), "version": "0.1", "api": 1}
    data.update(over)
    (folder / "plugin.json").write_text(json.dumps(data), encoding="utf-8")


class Discover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_forge_is_built_in(self):
        found = {p.id: p for p in plugins.discover(None)}
        self.assertIn("forge", found)
        self.assertTrue(found["forge"].builtin)
        self.assertEqual(found["forge"].problem, "")

    def test_bad_manifests_are_reported_not_raised(self):
        manifest(self.dir / "newer", "newer", api=99)
        (self.dir / "newer" / "plugin.py").write_text("", encoding="utf-8")
        manifest(self.dir / "named", "other")
        manifest(self.dir / "nocode", "nocode")
        manifest(self.dir / "forge", "forge")
        (self.dir / "forge" / "plugin.py").write_text("", encoding="utf-8")
        (self.dir / "junk").mkdir()
        (self.dir / "junk" / "plugin.json").write_text("{not json", encoding="utf-8")
        got = {p.folder.name: p.problem for p in plugins.discover(self.dir) if not p.builtin}
        self.assertIn("interface 99", got["newer"])
        self.assertIn("folder's name", got["named"])
        self.assertIn("no plugin.py", got["nocode"])
        self.assertIn("already has the id forge", got["forge"])
        self.assertIn("can't be read", got["junk"])


class Host(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = make_mod(base / "mod")
        self.user = base / "plugins"
        self.settings = base / "config" / "settings.json"

    def tearDown(self):
        self.tmp.cleanup()

    def window(self):
        w = MainWindow(self.settings, plugin_dir=self.user)
        return w

    def test_user_plugin_adds_a_system_and_hears_the_studio(self):
        manifest(self.user / "hello", "hello")
        (self.user / "hello" / "plugin.py").write_text(GOOD, encoding="utf-8")
        w = self.window()
        info = {p.id: p for p in w.plugin_host.plugins}["hello"]
        self.assertEqual(info.status, "loaded")
        self.assertIn("hello", w.systems.keys)
        self.assertIsInstance(w.systems.pages["hello"], QLabel)
        w.open_mod(str(self.root))
        w.runner.wait()
        app.processEvents()
        mod = sys.modules["m2studio_user_plugin_hello"]
        self.assertIn(("doc", "mod"), mod.seen)
        w._clicked(3, 6)
        app.processEvents()
        self.assertTrue(any(k == "sel" and v for k, v in mod.seen))
        self.assertEqual(w.settings["plugin_settings"]["hello"]["count"], 1)
        self.assertEqual(w.plugin_host.contexts[-1].data_dir, self.settings.parent / "plugin-data" / "hello")
        w.doc.mark_saved()
        w.close()

    def test_a_broken_plugin_stays_out_and_the_studio_starts(self):
        manifest(self.user / "broken", "broken")
        (self.user / "broken" / "plugin.py").write_text(
            "from PySide6.QtWidgets import QLabel\n"
            "def register(ctx):\n    ctx.add_system('broken', 'Broken', QLabel('x'))\n    raise RuntimeError('boom')\n",
            encoding="utf-8")
        w = self.window()
        info = {p.id: p for p in w.plugin_host.plugins}["broken"]
        self.assertIn("boom", info.status)
        self.assertNotIn("broken", w.systems.keys)
        self.assertEqual(len(w.systems.keys), w.systems.rail.count())
        self.assertEqual(w.systems.rail.count(), w.systems.stack.count())
        self.assertIn("forge", w.systems.keys)
        w.close()

    def test_a_plugin_cannot_take_a_studio_system(self):
        manifest(self.user / "taker", "taker")
        (self.user / "taker" / "plugin.py").write_text(
            "from PySide6.QtWidgets import QLabel\ndef register(ctx):\n    ctx.add_system('paint', 'Mine', QLabel())\n",
            encoding="utf-8")
        w = self.window()
        info = {p.id: p for p in w.plugin_host.plugins}["taker"]
        self.assertIn("already has a system called paint", info.status)
        self.assertEqual(w.systems.keys.count("paint"), 1)
        w.close()

    def test_switched_off_plugins_do_not_load(self):
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text(json.dumps({"recent": [], "plugins_off": ["forge"]}), encoding="utf-8")
        w = self.window()
        info = {p.id: p for p in w.plugin_host.plugins}["forge"]
        self.assertEqual(info.status, "switched off")
        self.assertNotIn("forge", w.systems.keys)
        self.assertIn("plugins", w.systems.keys)
        w.plugin_host.set_enabled("forge", True)
        self.assertEqual(w.settings["plugins_off"], [])
        w.close()

    def test_last_place_in_a_plugin_comes_back(self):
        w = self.window()
        w.systems.show("forge/validation")
        w.close()
        w2 = self.window()
        self.assertEqual(w2.systems.place(), "forge/validation")
        w2.close()


if __name__ == "__main__":
    unittest.main()
