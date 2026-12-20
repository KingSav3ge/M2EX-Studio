"""Loads the Studio's plugins and gives each one a ``StudioContext``: the
only door a plugin is meant to use into the window.

What a plugin can do through it:

- add its own system to the rail, with parts (``add_system`` / ``add_part``);
- hear when a mod opens, the selection changes or a save is made
  (``on_doc`` / ``on_selection`` / ``on_saved``);
- read the open document (``doc``) and the selection, including the same
  ``m2ex-studio.selection/1`` context the Selection panel exports;
- save files through the Studio's reviewed save, with its backup and
  undo-a-save (``save_files``), then reopen the mod from disk;
- keep its own settings and files (``settings``, ``data_dir``).

A plugin that fails to load, or whose callback raises, is reported and left
out; it never stops the Studio from starting.
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
import traceback
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .. import __version__
from .. import plugins as plug
from ..edit import inspection, save
from ..edit.mapdoc import StudioError


class StudioContext:
    api = plug.API

    def __init__(self, host: "PluginHost", info: plug.PluginInfo):
        self._host = host
        self.plugin = info
        self.studio_version = __version__
        self._doc_cbs: List[Callable] = []
        self._sel_cbs: List[Callable] = []
        self._save_cbs: List[Callable] = []

    # -- what the plugin can see ---------------------------------------------
    @property
    def window(self):
        """The main window, for what the context doesn't cover. Prefer the
        context: the window's insides can change between Studio versions."""
        return self._host.window

    @property
    def doc(self):
        return self._host.window.doc

    @property
    def data_dir(self) -> Optional[Path]:
        """A folder of the plugin's own beside the Studio's settings; None
        when the Studio runs without a settings file (tests)."""
        sp = self._host.window.settings_path
        return None if sp is None else Path(sp).parent / "plugin-data" / self.plugin.id

    @property
    def settings(self) -> dict:
        """The plugin's own part of the Studio settings, saved with them."""
        return self._host.window.settings.setdefault("plugin_settings", {}).setdefault(self.plugin.id, {})

    def selection(self):
        """The selected item's description (``SelectionInfo``) or None."""
        return self._host.window.selection.info

    def selection_context(self) -> Optional[dict]:
        w = self._host.window
        if w.doc is None or w.selection.info is None:
            return None
        return inspection.context(w.doc, w.selection.info)

    # -- what the plugin can add --------------------------------------------
    def add_system(self, key: str, label: str, widget: Optional[QWidget] = None, tip: str = "") -> None:
        S = self._host.window.systems
        if key in S.keys:
            raise plug.PluginError(f"the Studio already has a system called {key}")
        S.add_system(key, label, widget, tip or f"{label} (plugin: {self.plugin.name})")
        self.plugin.systems.append(key)

    def add_part(self, system: str, key: str, label: str, widget: QWidget) -> None:
        if system not in self.plugin.systems:
            raise plug.PluginError(f"{system} is not one of this plugin's systems")
        self._host.window.systems.add_part(system, key, label, widget)

    def show(self, path: str) -> bool:
        return self._host.window.systems.show(path)

    def on_doc(self, cb: Callable) -> None:
        """``cb(doc)`` after a mod opens (or reopens)."""
        self._doc_cbs.append(cb)

    def on_selection(self, cb: Callable) -> None:
        """``cb(info)`` when the selection changes; ``info`` is None when
        nothing is selected."""
        self._sel_cbs.append(cb)

    def on_saved(self, cb: Callable) -> None:
        """``cb(entry)`` after a save; ``entry`` is the save's history record."""
        self._save_cbs.append(cb)

    # -- what the plugin can do ----------------------------------------------
    def message(self, text: str, ms: int = 8000) -> None:
        self._host.window.statusBar().showMessage(text, ms)

    def error(self, text: str) -> None:
        self._host.window.show_error(text)

    def save_files(self, label: str, files: Sequence[Tuple[str, bytes, str]],
                   reopen: bool = True) -> dict:
        """Write ``(path in the mod, bytes, why)`` through the Studio's save:
        each file replaced is backed up, the save shows in History and can be
        undone there. Refused while the open mod has unsaved changes, so a
        later save of the document can't put old text back over these files.
        Reopens the mod from disk afterwards unless ``reopen`` is False."""
        w = self._host.window
        d = w.doc
        if d is None:
            raise StudioError("Open a mod first.")
        if d.unsaved():
            raise StudioError("Save or undo the open mod's changes first, so the two can't "
                              "overwrite each other.")
        root = d.mod.root
        p = save.SavePlan(root, label)
        for rel, data, why in files:
            target = (root / rel).resolve()
            if root.resolve() not in target.parents:
                raise StudioError(f"{rel} is outside the mod folder.")
            old = target.read_bytes() if target.is_file() else None
            if old != data:
                p.changes.append(save.FileChange(Path(rel).as_posix(),
                                                 "write" if old is not None else "create", data, why))
        if p.empty():
            raise StudioError("Those files already hold exactly these bytes; nothing to save.")
        entry = save.apply(p)
        w.history.show_entries(save.history(root))
        if reopen:
            w.open_mod(str(root), d.campaign, quiet=True)
        return entry


class PluginHost:
    def __init__(self, window, user_dir: Optional[Path] = None):
        self.window = window
        self.user_dir = user_dir
        self.plugins: List[plug.PluginInfo] = []
        self.contexts: List[StudioContext] = []

    def disabled(self) -> List[str]:
        return list(self.window.settings.get("plugins_off", []))

    def set_enabled(self, pid: str, on: bool) -> None:
        off = set(self.disabled())
        (off.discard if on else off.add)(pid)
        self.window.settings["plugins_off"] = sorted(off)

    def load(self) -> None:
        self.plugins = plug.discover(self.user_dir, self.disabled())
        for info in self.plugins:
            if info.problem or not info.enabled:
                continue
            ctx = StudioContext(self, info)
            try:
                module = self._import(info)
                register = getattr(module, "register", None)
                if not callable(register):
                    raise plug.PluginError("its module has no register(ctx)")
                register(ctx)
            except Exception as exc:                       # a broken plugin stays out
                info.problem = f"{type(exc).__name__}: {exc}"
                self._forget_systems(info)
                traceback.print_exc()
                continue
            info.loaded = True
            self.contexts.append(ctx)

    def _forget_systems(self, info: plug.PluginInfo) -> None:
        S = self.window.systems
        for key in info.systems:
            if key in S.keys:
                row = S.keys.index(key)
                S.rail.takeItem(row)
                w = S.stack.widget(row)
                S.stack.removeWidget(w)
                S.keys.pop(row)
                for path in [p for p in S.pages if p == key or p.startswith(key + "/")]:
                    S.pages.pop(path, None)
                    S.labels.pop(path, None)
                S.parts.pop(key, None)
                S.part_keys.pop(key, None)
        info.systems.clear()

    def _import(self, info: plug.PluginInfo):
        if info.builtin:
            return importlib.import_module(info.module)
        name = f"m2studio_user_plugin_{info.id}"
        spec = importlib.util.spec_from_file_location(name, info.folder / "plugin.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    # -- telling the plugins ---------------------------------------------------
    def _tell(self, which: str, *args) -> None:
        for ctx in self.contexts:
            for cb in getattr(ctx, which):
                try:
                    cb(*args)
                except Exception as exc:
                    traceback.print_exc()
                    self.window.statusBar().showMessage(
                        f"Plugin {ctx.plugin.name}: {type(exc).__name__}: {exc}", 10000)

    def doc_opened(self, doc) -> None:
        self._tell("_doc_cbs", doc)

    def selection_changed(self, info) -> None:
        self._tell("_sel_cbs", info)

    def saved(self, entry: dict) -> None:
        self._tell("_save_cbs", entry)


class PluginsPage(QWidget):
    """Which plugins the Studio found, whether each loaded, and a switch for
    each (it takes effect the next time the Studio starts)."""

    def __init__(self, host: PluginHost, parent=None):
        super().__init__(parent)
        self.host = host
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        intro = QLabel("Plugins add systems of their own to the rail. Built-in plugins come with the "
                       "Studio; one of your own goes in a folder under <b>plugins</b> in TWEX's settings folder. "
                       "A plugin runs with the Studio's own rights, so only add ones you trust. "
                       "Switching one on or off takes effect the next time the Studio starts.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Plugin", "Version", "Status"])
        self.tree.setRootIsDecorated(False)
        self.tree.itemChanged.connect(self._changed)
        lay.addWidget(self.tree, 1)
        self.where = QLabel()
        self.where.setWordWrap(True)
        self.where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.where)
        self.refresh()

    def refresh(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        for info in self.host.plugins:
            it = QTreeWidgetItem([f"{info.name} ({info.id})", info.version, info.status])
            it.setToolTip(0, info.description or info.name)
            it.setToolTip(2, info.status)
            it.setData(0, Qt.UserRole, info.id)
            if not info.problem:
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Checked if info.enabled else Qt.Unchecked)
            self.tree.addTopLevelItem(it)
        for c in range(3):
            self.tree.resizeColumnToContents(c)
        self.tree.blockSignals(False)
        ud = self.host.user_dir
        self.where.setText(f"Your plugins folder: {ud}" if ud else "")

    def _changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 0:
            return
        self.host.set_enabled(item.data(0, Qt.UserRole), item.checkState(0) == Qt.Checked)
        self.host.window.statusBar().showMessage("The plugin change takes effect when the Studio "
                                                 "next starts.", 8000)
