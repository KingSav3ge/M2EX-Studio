"""The main window: every TWEX tool, for people.

One row at the top names the mod (folder, base data, campaign, game); each
page (chosen from the rail on the left) gathers the tools for one job and calls twex.actions, the same functions the
command line and the MCP server use. Results come back as readable text (the
same text as "twex --text"), with the raw data one tick away.

Anything that writes is a two-step: Preview shows the plan (every file and
why), and Save is offered only for the plan just previewed, after a question.
Saves go through the same backup-and-undo path as the command line, and the
History page undoes them.

Long jobs (a batch of simulations, unpacking an archive) run off the window's
own thread, so the window stays usable and shows that it is busy.

The review-then-save flow and the look of the findings list follow M2EX
Studio by KingSav3ge / Ian Cameron of T!DEMarch Studios, and since 0.5.0 the
Studio's own editor is the Map page (twex.studio, see gui/map_page.py). The
page rail, type size and formatted results are in gui/look.py.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .. import ALSO_BUILDS_ON, CREDITS, PROJECT, SUMMARY, __version__, actions, qtexit, readable, runlog
from .look import NavPages, apply_look, results_html
from .map_page import MapPage
from .ai_page import AiPages
from .campaign_page import CampaignPages
from .ex_page import ExPages
from .anim_page import AnimPages
from .more_page import PAGE_INTROS, PAGES, MorePages
from .build_page import BuildPages
from ..inspect import campaign_summary
from ..sim import SimConfig, run_batch, simulate

SEVERITY_COLOURS = {"fatal": "#b3261e", "error": "#c4621a", "warning": "#8a6d00", "note": "#4a5560"}
RECENT_MAX = 10

# what each campaign edit does, in a line, for the operation picker
OP_HELP = {
    "set_value": "Change a campaign setting, such as start_date, end_date or timescale.",
    "set_flag": "Turn a campaign switch on or off, such as night_battles_enabled.",
    "set_roster": "Set which factions are in a list: playable, unlockable or nonplayable.",
    "faction_field": "Change one value of a faction, such as its denari.",
    "set_owner": "Give a region's settlement to another faction.",
    "settlement_field": "Change one value of a settlement, such as its population.",
    "add_settlement": "Add a settlement to a faction in a region that has none.",
    "remove_settlement": "Remove the settlement in a region.",
    "move_character": "Move a character to another map tile.",
    "remove_character": "Remove a character (and the army with them).",
    "add_faction": "Add a faction section to the campaign.",
    "remove_faction": "Remove a faction; its settlements go to the heir.",
    "relation": "Set how two factions start: at war, allied and so on (M2EX).",
    "standing": "Set one faction's standing with another (M2EX).",
    "number": "Set a REX diplomacy number, such as relationship (REX).",
}
LIST_KEYS = {"factions"}
FACTION_KEYS = {"faction", "target", "heir"}
REGION_KEYS = {"region"}


def about_html() -> str:
    rows = "".join(f"<p><b>{c['work']}</b><br>by <b>{c['by']}</b><br><a href='{c['url']}'>{c['url']}</a></p>"
                   for c in CREDITS)
    more = "".join(f"<li>{c['work']} - {c['by']}</li>" for c in ALSO_BUILDS_ON)
    return (f"<h2>{PROJECT}</h2><p>Version {__version__}</p><p>{SUMMARY}</p><p>Built from:</p>{rows}"
            f"<p>With thanks also to:</p><ul>{more}</ul>"
            "<p>Licence: CC BY-NC-SA 4.0 plus a source-availability requirement (see LICENSE.md and NOTICE.md).</p>"
            "<p>Unofficial fan tool. Not affiliated with Creative Assembly, SEGA or Feral Interactive.</p>")


def op_examples() -> Dict[str, dict]:
    """Each campaign edit operation and the example arguments its documentation gives."""
    out = {}
    for line in actions.strat_ops()["examples"]:
        text = line.split("}", 1)[0] + "}"
        try:
            d = json.loads(text)
        except json.JSONDecodeError:
            continue
        out[d.pop("op")] = d
    for name in actions.strat_ops()["operations"]:
        out.setdefault(name, {})
    return out


def parse_value(text: str, example=None):
    """What a person typed, as the value an operation wants: a number, true/false, a list or text."""
    t = text.strip()
    if isinstance(example, list):
        return [x.strip() for x in t.split(",") if x.strip()]
    if isinstance(example, str):
        return t
    try:
        got = json.loads(t)
    except json.JSONDecodeError:
        return t
    return got if isinstance(got, (int, float, bool, list)) else t


def mcp_command() -> List[str]:
    """The command an AI client runs to reach TWEX's MCP server, from this install."""
    if getattr(sys, "frozen", False):                       # TWEX.exe built with PyInstaller: twex.exe beside it
        exe = Path(sys.executable).with_name("twex.exe" if os.name == "nt" else "twex")
        return [str(exe), "mcp"]
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe":                     # the window runs without a console; the server needs one
        py = py.with_name("python.exe")
    return [str(py), "-m", "twex", "mcp"]


def mcp_setup_text() -> str:
    cmd = mcp_command()
    desktop = {"mcpServers": {"twex": {"command": cmd[0], "args": cmd[1:]}}}
    quoted = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    return ("Claude Code: run this once in a terminal, in your mod's repository:\n\n"
            f"  claude mcp add twex -- {quoted}\n\n"
            "Claude Desktop, or any client that reads an mcpServers file: add this to its config:\n\n"
            + json.dumps(desktop, indent=2))


def settings() -> QSettings:
    path = os.environ.get("TWEX_SETTINGS")
    if path:
        return QSettings(path, QSettings.IniFormat)
    return QSettings("T!DEMarch Studios", "TWEX")


class PathField(QWidget):
    """A path box with a Browse button: kind is dir, file or save."""

    def __init__(self, kind: str = "dir", placeholder: str = "", filter: str = "All files (*)", parent=None):
        super().__init__(parent)
        self.kind, self.filter = kind, filter
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        b = QPushButton("Browse…")
        b.clicked.connect(self.browse)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.edit, 1)
        lay.addWidget(b)
        self.textChanged = self.edit.textChanged

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, text: str) -> None:
        self.edit.setText(text)

    def browse(self) -> None:
        start = self.text()
        if self.kind == "dir":
            got = QFileDialog.getExistingDirectory(self, "Choose a folder", start)
        elif self.kind == "save":
            got, _ = QFileDialog.getSaveFileName(self, "Save as", start, self.filter)
        else:
            got, _ = QFileDialog.getOpenFileName(self, "Choose a file", start, self.filter)
        if got:
            self.setText(got)


class _Bridge(QObject):
    done = Signal(int, bool, object)


def _run_name(fn) -> str:
    """The window action a function belongs to, as the run log names it: MainWindow.do_check.<locals>.f is "check"."""
    for part in getattr(fn, "__qualname__", "").split("."):
        if part.startswith("do_"):
            return part[3:]
    return "window"


class _Job(QRunnable):
    def __init__(self, token: int, fn: Callable[[], object], bridge: _Bridge):
        super().__init__()
        self.token, self.fn, self.bridge = token, fn, bridge

    def run(self) -> None:
        try:
            self.bridge.done.emit(self.token, True, self.fn())
        except Exception as e:                    # every failure is an answer for the person at the window
            self.bridge.done.emit(self.token, False, e)


def problem_text(e: Exception) -> str:
    plain = (ValueError, FileNotFoundError, NotADirectoryError, PermissionError)
    name = type(e).__name__
    return (f"That didn't work: {e}" if isinstance(e, plain) or name in ("ModError", "SaveError", "ArchiveError")
            else f"That didn't work ({name}): {e}")


def _box(title: str, *rows) -> QGroupBox:
    g = QGroupBox(title)
    lay = QVBoxLayout(g)
    for r in rows:
        if isinstance(r, QWidget):
            lay.addWidget(r)
        else:
            lay.addLayout(r)
    return g


def _row(*items, stretch: bool = True) -> QHBoxLayout:
    lay = QHBoxLayout()
    for it in items:
        if isinstance(it, QWidget):
            lay.addWidget(it)
        elif isinstance(it, str):
            lay.addWidget(QLabel(it))
        else:
            lay.addLayout(it)
    if stretch:
        lay.addStretch(1)
    return lay


def _note(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color: #555")
    return lab


def _scroll(*parts) -> QScrollArea:
    inner = QWidget()
    lay = QVBoxLayout(inner)
    for p in parts:
        if isinstance(p, QWidget):
            lay.addWidget(p)
        else:
            lay.addLayout(p)
    lay.addStretch(1)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(inner)
    return area


class MainWindow(AiPages, ExPages, AnimPages, MorePages, BuildPages, CampaignPages, QMainWindow):
    def __init__(self, mod: Optional[str] = None, background: bool = True):
        super().__init__()
        qtexit.at_exit()
        self.setWindowTitle(f"TWEX {__version__}: {PROJECT}")
        self.resize(1200, 860)
        self.background = background                            # False: every job runs at once (tests, scripts)
        self._pending: Optional[Callable[[], dict]] = None     # the save for the plan now on screen
        self._last = None                                       # the last result, for Save report and raw view
        self._token = 0
        self._then: Dict[int, tuple] = {}
        self._pool = QThreadPool.globalInstance()
        self._bridge = _Bridge()
        self._bridge.done.connect(self._finished)
        self._factions: List[str] = []
        self._regions: List[str] = []
        self.settings = settings()

        self._build_top()
        self.tabs = NavPages()
        T = self.tabs.addTab
        T(self._mod_tab(), "Mod", "Pick the mod in the top row. Then see which engine it is for and what its "
          "campaign holds, make a working copy to try changes on, or start a new mod.")
        self.map_page = MapPage(self._mod_and_campaign)
        T(self.map_page, "Map", wrap=False)
        T(self._check_tab(), "Check and fix", "Everything wrong with the mod, worst first, with the file and line. "
          "Tick the fixes TWEX can make, preview them, then save.")
        T(self._crash_tab(), "Play and test", "Start the game with the mod, test that it loads without you "
          "watching, and read the game's log after a crash.")
        T(self._campaign_tab(), "Campaign", "Change the campaign's start (descr_strat.txt) from a form: owners, "
          "settlements, factions, money and diplomacy. Only the lines concerned change.")
        T(self._ced_tab(), "Campaign editors", "Family trees, campaign rules, data forms and many settlements at "
          "once: change the cells of a table, preview, save.")
        T(self._sim_tab(), "Simulation", "Play the campaign forward without the game, many times, to see who "
          "tends to win, and compare two versions of a mod.")
        T(self._script_tab(), "Scripting", "The engine's events, conditions and Squirrel API; check a mod's "
          "scripts; convert an old campaign script to Squirrel or Lua.")
        T(self._templates_tab(), "Script templates", "KingSav3ge's script templates (M2EX and REX sets): what each does and "
          "needs, add them to a game with what they need, and check Squirrel scripts with their three checkers.")
        T(self._testpack_tab(), "Test packs", "Packs that try one engine feature (the REX/M2EX testing hub's format): "
          "make, check, install with undo, see which the installed build can run, fill in the report; and the "
          "feature scan of a mod.")
        T(self._archive_tab(), "Archives", "Look inside the games' .pack and .pak files, unpack them to use as "
          "base data, build new ones from a folder, and read .strings.bin text files.")
        T(self._ui_tab(), "Interface", "Rome's menu and interface pictures: the sprite sheets (.sd.xml) and the "
          "menu layouts (.lnt). Medieval II's HUD is in the Map page under Mod data.")
        T(self._cai_tab(), "Campaign AI", "How factions decide on war, peace and defence: every label and who "
          "uses it, test what a label decides, build profiles from presets, give them to factions, share them.")
        T(self._bai_tab(), "Battle AI", "How the AI fights: what each battle setting ends up as, presets, the "
          "difficulty levels M2EX added, the formations and which factions use them.")
        T(self._ex_tab(), "Engine additions", "What M2EX and REX added: the switch files (descr_caps_ex, "
          "descr_ex), the new unit lines (dismounting, crowd spacing, several models per unit), REX's senates, "
          "event counters and pools, and the current script API in Squirrel and Lua.")
        T(self._anim_tab(), "Animations", "Battle animations: which route the game reads them by, every skeleton "
          "type and the models using it, a clip's keys and bones with a moving preview, retiming and other clip "
          "changes, edits to descr_skeleton.txt and descr_skeleton_ex.txt, and the animation packs.")
        for _i, _name in enumerate(PAGES):          # 1.1.0: sounds, textures, languages, battles, saves, release, ...
            T(self._more_tab(_i), _name, PAGE_INTROS[_i])
        T(self._engine_tab(), "Engine", "The engine source: check a checkout, plan or run a build, see which "
          "build a game folder has, and install a new one.")
        T(self._engine_edits_tab(), "Engine edits", "Add to the engine and its data, as the M2TW Build Tool does: "
          "events for a mod as campaign script, Squirrel or Lua; conditions, EDB conditions, script commands, "
          "Squirrel bindings and native events committed to an engine branch; exact data edits and trait triggers; "
          "branches and builds on a Windows machine over SSH.")
        T(self._ai_tab(), "AI and agents", "Let Claude Code, Codex or another AI use TWEX, and install the M2EX "
          "modding agent and its helpers.")
        T(self._history_tab(), "History", "Every save TWEX (and its map editor) made in a folder, newest first. "
          "Undo puts the files back as they were.")
        self.about = QTextBrowser()
        self.about.setOpenExternalLinks(True)
        self.about.setHtml(about_html())
        T(self.about, "About", "Version, credits and licence.")

        self.out = QTextBrowser()
        self.out.setObjectName("results")
        self.out.setOpenLinks(False)
        self.out.setPlaceholderText("Results appear here. Nothing is written to your files until you press "
                                    "Save on a plan you have previewed.")
        self.raw = QCheckBox("Show the raw data (JSON)")
        self.raw.toggled.connect(lambda _=False: self._redraw())
        self.save_btn = QPushButton("Save this plan (with a backup)")
        self.save_btn.setObjectName("primary")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save_pending)
        copy_btn = QPushButton("Copy")
        copy_btn.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.out.toPlainText()))
        report_btn = QPushButton("Save report…")
        report_btn.clicked.connect(self.save_report)
        results = QWidget()
        rl = QVBoxLayout(results)
        rl.setContentsMargins(16, 4, 16, 6)
        title = QLabel("Results")
        title.setObjectName("resultsTitle")
        rl.addLayout(_row(title, self.raw, copy_btn, report_btn))
        rl.addWidget(self.out, 1)
        rl.addWidget(self.save_btn)
        self.results = results

        split = QSplitter(Qt.Vertical)
        split.addWidget(self.tabs)
        split.addWidget(results)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.split = split
        self.tabs.currentChanged.connect(self._page_changed)
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.addWidget(self.top)
        body.addWidget(split, 1)
        w = QWidget()
        w.setLayout(body)
        self.setCentralWidget(w)
        apply_look(self)

        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setMaximumWidth(160)
        self.busy.hide()
        self.statusBar().addPermanentWidget(self.busy)
        self._build_menus()
        self.statusBar().showMessage("M2EX Studio by KingSav3ge / Ian Cameron of T!DEMarch Studios  ·  "
                                     "M2TW Build Tool by Warrior_Queen")
        self._restore(mod)

    # -- the top row, menus and settings ------------------------------------------------
    def _build_top(self) -> None:
        self.mod = QLineEdit()
        self.mod.setPlaceholderText("The mod folder (the one with data inside it)")
        self.base = QLineEdit()
        self.base.setPlaceholderText("Optional: the game or parent mod it builds on")
        self.campaign = QLineEdit()
        self.campaign.setPlaceholderText("imperial_campaign")
        self.campaign.setMaximumWidth(170)
        self.game = QComboBox()
        self.game.addItems(["auto", "m2ex", "rex"])
        self.recent_btn = QToolButton()
        self.recent_btn.setText("Recent")
        self.recent_btn.setPopupMode(QToolButton.InstantPopup)
        self.recent_menu = QMenu(self)
        self.recent_btn.setMenu(self.recent_menu)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        for r, (label, field) in enumerate((("Mod", self.mod), ("Base data", self.base))):
            grid.addWidget(QLabel(label), r, 0)
            grid.addWidget(field, r, 1)
            b = QPushButton("Browse…")
            b.clicked.connect(lambda _=False, f=field: self._browse(f))
            grid.addWidget(b, r, 2)
        grid.addWidget(self.recent_btn, 0, 3)
        grid.addWidget(QLabel("Campaign"), 0, 4)
        grid.addWidget(self.campaign, 0, 5)
        grid.addWidget(QLabel("Game"), 1, 4)
        grid.addWidget(self.game, 1, 5)
        grid.setColumnStretch(1, 1)
        self.top = QWidget()
        self.top.setLayout(grid)
        self.mod.editingFinished.connect(self._mod_changed)

    def _build_menus(self) -> None:
        m = self.menuBar().addMenu("&File")
        m.addAction("Open a mod folder…", lambda: self._browse(self.mod))
        m.addMenu(self.recent_menu).setText("Recent mods")
        m.addSeparator()
        quit_act = QAction("Quit", self)
        quit_act.triggered.connect(self.close)
        m.addAction(quit_act)
        h = self.menuBar().addMenu("&Help")
        h.addAction("Show the README", self._open_readme)
        h.addAction("About and credits", lambda: self.tabs.setCurrentWidget(self.about))

    def _open_readme(self) -> None:
        for p in (Path(__file__).resolve().parents[3] / "README.md", Path(sys.executable).with_name("README.md")):
            if p.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
                return
        self.show_result("The README isn't beside this copy of TWEX. It is in the TWEX folder you unzipped.")

    def _restore(self, mod: Optional[str]) -> None:
        s = self.settings
        self.mod.setText(mod or s.value("mod", "", str))
        self.base.setText(s.value("base_data", "", str))
        self.campaign.setText(s.value("campaign", "", str))
        i = self.game.findText(s.value("game", "auto", str))
        self.game.setCurrentIndex(max(i, 0))
        self._fill_recent()
        self._mod_changed()

    def _remember(self) -> None:
        s = self.settings
        s.setValue("mod", self.mod.text().strip())
        s.setValue("base_data", self.base.text().strip())
        s.setValue("campaign", self.campaign.text().strip())
        s.setValue("game", self.game.currentText())
        folder = self.mod.text().strip()
        if folder and Path(folder).is_dir():
            recent = [r for r in self._recent() if os.path.normcase(r) != os.path.normcase(folder)]
            s.setValue("recent", json.dumps([folder] + recent[:RECENT_MAX - 1]))
            self._fill_recent()
        s.sync()

    def _recent(self) -> List[str]:
        try:
            got = json.loads(self.settings.value("recent", "[]", str))
        except json.JSONDecodeError:
            return []
        return [g for g in got if isinstance(g, str)]

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        recent = self._recent()
        for r in recent:
            self.recent_menu.addAction(r, lambda r=r: self.open_mod(r))
        if not recent:
            self.recent_menu.addAction("No recent mods yet").setEnabled(False)

    def open_mod(self, folder: str) -> None:
        self.mod.setText(folder)
        self._mod_changed()

    def _mod_changed(self) -> None:
        folder = self.mod.text().strip()
        if hasattr(self, "hist_folder") and (not self.hist_folder.text() or self._hist_follows_mod):
            self.hist_folder.setText(folder)
            self._hist_follows_mod = True
        self._factions, self._regions = [], []
        if hasattr(self, "history"):
            self.refresh_history()

    def closeEvent(self, event) -> None:
        if not self.map_page.settle():
            event.ignore()
            return
        self._remember()
        super().closeEvent(event)

    def _mod_and_campaign(self) -> tuple:
        return self.mod.text().strip(), self.campaign.text().strip() or None

    def _page_changed(self, i: int) -> None:
        """The map editor has its own results and save; the shared Results pane is for the other pages."""
        on_map = self.tabs.widget(i) is self.map_page
        self.results.setVisible(not on_map)

    def show_map(self) -> None:
        """Go to the Map page (the editor opens the top row's mod there)."""
        self.tabs.setCurrentWidget(self.map_page)

    # -- shared -----------------------------------------------------------------
    def _browse(self, field: QLineEdit) -> None:
        got = QFileDialog.getExistingDirectory(self, "Choose a folder", field.text())
        if got:
            field.setText(got)
            if field is self.mod:
                self._mod_changed()

    def args(self, campaign: bool = True) -> dict:
        if not self.mod.text().strip():
            raise ValueError("Name the mod folder first (top row).")
        out = {"mod": self.mod.text().strip(), "base_data": self.base.text().strip() or None,
               "game": None if self.game.currentText() == "auto" else self.game.currentText()}
        if campaign:
            out["campaign"] = self.campaign.text().strip() or None
        return out

    SAVE_NOTE = ("Nothing is written yet. Check the plan, then press \u201cSave this plan (with a backup)\u201d "
                 "below to write it.")

    def show_result(self, data, save: Optional[Callable[[], dict]] = None) -> None:
        savable = False
        if save is not None and isinstance(data, dict) and not data.get("saved"):
            if "plan" in data:
                savable = bool((data.get("plan") or {}).get("changes"))
            elif "skipped_existing" in data:                  # unpacking an archive: nothing to replace
                savable = bool(data.get("files"))
            elif data.get("dry_run"):                          # a copy into TWEX's own folder (ex api-sync)
                savable = True
        if savable and str(data.get("note", "")).startswith("A dry run"):
            data = {**data, "note": self.SAVE_NOTE}             # the command line's wording names --save
        self._last = data
        self._redraw()
        self._pending = save if savable else None
        self.save_btn.setEnabled(self._pending is not None)

    def _redraw(self) -> None:
        data = self._last
        if data is None:
            self.out.clear()
        elif isinstance(data, str):
            self.out.setHtml(results_html(data))
        elif self.raw.isChecked():
            self.out.setPlainText(json.dumps(data, indent=1, ensure_ascii=False))
        else:
            self.out.setHtml(results_html(readable.render(data)))

    def act(self, build: Callable[[], object], then: Optional[Callable[[object], None]] = None, name: str = ""):
        """build() runs here and reads the window; it returns the work to do, a function, or
        (function, save function). The work itself runs off the window's thread."""
        try:
            got = build()
        except Exception as e:
            self.show_result(problem_text(e))
            return None
        fn, save = got if isinstance(got, tuple) else (got, None)
        return self.run(fn, save, then, name or _run_name(build))

    def run(self, fn: Callable[[], object], save: Optional[Callable[[], dict]] = None,
            then: Optional[Callable[[object], None]] = None, name: str = ""):
        """Call fn and show its result; problems are shown, never raised into Qt.
        With background off the result is also returned."""
        name = self._run_label = name or _run_name(fn)
        if name != "stats":                         # looking at the log is no run worth counting
            work, mod = fn, self.mod.text().strip() or None
            fn = lambda: runlog.call("window", name, work, mod)     # noqa: E731
        if not self.background:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                data = fn()
            except Exception as e:
                self.show_result(problem_text(e))
                return None
            finally:
                QApplication.restoreOverrideCursor()
            self.show_result(data, save)
            if then:
                then(data)
            return data
        self._token += 1
        self._then[self._token] = (save, then)
        self._set_busy(True)
        self._pool.start(_Job(self._token, fn, self._bridge))
        return None

    def _finished(self, token: int, ok: bool, payload) -> None:
        save, then = self._then.pop(token, (None, None))
        if not self._then:
            self._set_busy(False)
        if not ok:
            self.show_result(problem_text(payload))
            return
        self.show_result(payload, save)
        if then:
            then(payload)

    def _set_busy(self, busy: bool) -> None:
        self.tabs.setEnabled(not busy)
        self.top.setEnabled(not busy)
        self.busy.setVisible(busy)
        if busy:
            self.save_btn.setEnabled(False)
            self.out.setPlainText("Working…")
            self.statusBar().showMessage("Working…")
        else:
            self.statusBar().clearMessage()

    def _save_pending(self) -> None:
        if self._pending is None:
            return
        data = self._last if isinstance(self._last, dict) else {}
        question = ("Unpack these files? Files already in the folder are never replaced." if "skipped_existing" in data
                    else "Write the new save? The old one stays as it is." if "untried" in data
                    else "Write the plan shown below? Every file it replaces is backed up first and the History "
                         "page can undo it.")
        if QMessageBox.question(self, "Save", question) != QMessageBox.Yes:
            return
        save, self._pending = self._pending, None
        self._remember()
        self.run(save, then=lambda _d: self.refresh_history(), name=self._run_label)

    def save_report(self) -> None:
        if self._last is None:
            self.show_result("Run something first: there is no result to save yet.")
            return
        got, _ = QFileDialog.getSaveFileName(self, "Save the result", "twex-result.txt",
                                             "Text (*.txt);;JSON data (*.json)")
        if got:
            self.write_report(got)

    def write_report(self, path: str) -> None:
        data = self._last
        text = (json.dumps(data, indent=1, ensure_ascii=False) if path.lower().endswith(".json")
                and not isinstance(data, str) else self.out.toPlainText())
        Path(path).write_text(text, encoding="utf-8")
        self.statusBar().showMessage(f"Saved {path}", 5000)

    def _button(self, text: str, slot, tip: str = "") -> QPushButton:
        b = QPushButton(text)
        b.clicked.connect(lambda _=False: slot())
        if tip:
            b.setToolTip(tip)
        return b

    def _job(self, fn: Callable[[], object]) -> Callable[[], None]:
        """A button slot that runs fn (which reads nothing from the window)."""
        return lambda: self.act(lambda: fn)

    # -- Mod ------------------------------------------------------------------------
    def _mod_tab(self) -> QWidget:
        look = _box("This mod",
                    _note("Pick the mod in the top row, then:"),
                    _row(self._button("Which engine is it for?", self.do_detect),
                         self._button("Campaign summary", self.do_summary),
                         self._button("Start the game with it", self.do_play)))
        self.copy_dest = PathField("dir", "A new folder for the copy, such as MyMod_test")
        copy = _box("Working copy",
                    _note("A copy of the mod to try changes on, without its history. Compare it with the original "
                          "on the Simulation page."),
                    _row("Copy to", self.copy_dest, self._button("Make the copy", self.do_copy), stretch=False))
        self.new_parent = PathField("dir", "M2EX: the game's mods folder.  REX: the Rome folder")
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText("Letters, digits, _ and -, no spaces")
        self.new_game = QComboBox()
        self.new_game.addItems(["m2ex", "rex"])
        self.new_base = PathField("dir", "Optional: a game folder to copy a campaign from")
        self.new_campaign = QLineEdit()
        self.new_campaign.setPlaceholderText("Optional: a campaign to copy, such as imperial_campaign")
        self.new_script = QLineEdit()
        self.new_script.setPlaceholderText("Optional: a name for a first Squirrel script")
        self.new_kind = QComboBox()
        self.new_kind.addItems(["module", "plugin"])
        form = QFormLayout()
        form.addRow("Put it in", self.new_parent)
        form.addRow("Name", self.new_name)
        form.addRow("Game", self.new_game)
        form.addRow("Base data", self.new_base)
        form.addRow("Copy campaign", self.new_campaign)
        form.addRow("First script", self.new_script)
        form.addRow("Script kind", self.new_kind)
        new = _box("New mod", form, _row(self._button("Preview the new mod", self.do_new_mod)))
        return _scroll(look, copy, new)

    def do_detect(self):
        def build():
            a = self.args()
            return lambda: {**actions.open_mod(a["mod"], a["base_data"]).detect_game(a["campaign"]), "mod": a["mod"]}
        return self.act(build)

    def do_summary(self):
        def build():
            a = self.args()
            return lambda: campaign_summary(actions.open_mod(a["mod"], a["base_data"]), a["campaign"], a["game"])
        return self.act(build, self._learn_names)

    def _learn_names(self, summary) -> None:
        if isinstance(summary, dict) and "factions" in summary:
            self._factions = [f["faction"] for f in summary["factions"]]
            self._regions = sorted({r for f in summary["factions"] for r in f["settlements"]})
            if hasattr(self, "op_fields"):
                self._show_op_fields()

    def do_play(self, start: bool = True):
        def build():
            a = self.args(campaign=False)
            return lambda: actions.play(a["mod"], a["base_data"], a["game"], start=start)
        return self.act(build)

    def do_copy(self, ask: bool = True):
        def build():
            a = self.args(campaign=False)
            dest = self.copy_dest.text()
            if not dest:
                raise ValueError("Name the folder for the copy first.")
            if ask and QMessageBox.question(self, "Copy", f"Copy the mod to {dest}?") != QMessageBox.Yes:
                return lambda: "Nothing copied."
            return lambda: actions.copy_mod(a["mod"], dest)
        return self.act(build)

    def do_new_mod(self):
        def build():
            parent, name = self.new_parent.text(), self.new_name.text().strip()
            if not parent or not name:
                raise ValueError("Say where the mod goes and what it is called first.")
            kw = dict(base_data=self.new_base.text() or None, from_campaign=self.new_campaign.text().strip() or None,
                      script=self.new_script.text().strip() or None, script_kind=self.new_kind.currentText())
            game = self.new_game.currentText()
            return (lambda: actions.new_mod(parent, name, game, do_save=False, **kw),
                    lambda: actions.new_mod(parent, name, game, do_save=True, **kw))
        return self.act(build, self._offer_new_mod)

    def _offer_new_mod(self, data) -> None:
        if isinstance(data, dict) and data.get("saved") and data.get("mod") and self.background:
            if QMessageBox.question(self, "New mod", f"Open {data['mod']} in TWEX now?") == QMessageBox.Yes:
                self.open_mod(data["mod"])

    # -- Check and fix ------------------------------------------------------------------
    def _check_tab(self) -> QWidget:
        info = actions.list_fixes()
        self.groups: Dict[str, QCheckBox] = {}
        group_row = QHBoxLayout()
        group_row.addWidget(QLabel("Check:"))
        for g in info["rule_groups"]:
            box = QCheckBox(g)
            box.setChecked(True)
            self.groups[g] = box
            group_row.addWidget(box)
        group_row.addStretch(1)
        self.check_limit = QSpinBox()
        self.check_limit.setRange(1, 100000)
        self.check_limit.setValue(300)
        self.baseline = PathField("dir", "Optional: a known-good copy of the mod; empty uses its last good start "
                                  "(kept when the game reaches the campaign) for triage")
        self.findings = QTableWidget(0, 5)
        self.findings.setHorizontalHeaderLabels(["Severity", "Code", "File", "Line", "What"])
        self.findings.horizontalHeader().setStretchLastSection(True)
        self.findings.setEditTriggers(QTableWidget.NoEditTriggers)
        self.findings.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.findings.setToolTip("Double-click a finding to open its file.")
        self.findings.cellDoubleClicked.connect(self._open_finding)
        self.fix_list = QListWidget()
        self.fix_list.setMaximumHeight(130)
        for code, label in info["fixes"].items():
            it = QListWidgetItem(f"{code}: {label}")
            it.setData(Qt.UserRole, code)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.fix_list.addItem(it)
        lay = QVBoxLayout()
        lay.addLayout(group_row)
        lay.addLayout(_row(self._button("Check the mod", self.do_check), "Show at most", self.check_limit,
                           self._button("Triage (checks + the game's log)", self.do_triage)))
        lay.addLayout(_row("Baseline", self.baseline,
                           self._button("What changed since the baseline", self.do_mod_diff),
                           self._button("Keep this version as the last good start", self.do_last_good),
                           stretch=False))
        lay.addWidget(self.findings, 1)
        lay.addWidget(QLabel("Automatic fixes (a check ticks the ones that apply):"))
        lay.addWidget(self.fix_list)
        lay.addLayout(_row(self._button("Preview the ticked fixes", self.do_fix_ticked),
                           self._button("Preview every fix", self.do_fix)))
        w = QWidget()
        w.setLayout(lay)
        return w

    def do_check(self):
        def build():
            a = self.args()
            only = [g for g, box in self.groups.items() if box.isChecked()]
            if not only:
                raise ValueError("Tick at least one kind of check.")
            only = None if len(only) == len(self.groups) else only
            limit = self.check_limit.value()
            baseline = self.baseline.text() or None
            return lambda: actions.check(only=only, limit=limit, baseline=baseline, **a)
        return self.act(build, self._fill_findings)

    def _fill_findings(self, rep) -> None:
        self.findings.setRowCount(0)
        if not isinstance(rep, dict) or "findings" not in rep:
            return
        for f in rep["findings"]:
            r = self.findings.rowCount()
            self.findings.insertRow(r)
            for col, value in enumerate((f["severity"], f["code"], f.get("file", ""), f.get("line") or "",
                                         f["message"] + (f"   (fix: {f['fix']})" if f.get("fix") else "")
                                         + ("   (baseline has it too)" if f.get("in_baseline") else ""))):
                item = QTableWidgetItem(str(value))
                if col == 0:
                    item.setForeground(QColor(SEVERITY_COLOURS.get(f["severity"], "#000000")))
                if f.get("in_baseline"):
                    item.setForeground(QColor("#8a8a8a"))          # the known-good copy has it too
                self.findings.setItem(r, col, item)
        self.findings.resizeColumnsToContents()
        for i in range(self.fix_list.count()):
            it = self.fix_list.item(i)
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in rep.get("fixes", {}) else Qt.Unchecked)
        c = rep["counts"]
        head = (f"{rep['game']}: {c['fatal']} fatal, {c['error']} error, {c['warning']} warning, {c['note']} note."
                + (f"\nAutomatic fixes: {', '.join(rep['fixes'])} (ticked below)" if rep["fixes"] else ""))
        if self.raw.isChecked():
            self.out.setPlainText(json.dumps(rep, indent=1, ensure_ascii=False))
        else:
            self.out.setHtml(results_html(head + "\n\n" + readable.render(rep)))

    def _open_finding(self, row: int, _col: int) -> None:
        rel = self.findings.item(row, 2).text() if self.findings.item(row, 2) else ""
        if not rel:
            return
        for root in (self.mod.text().strip(), self.base.text().strip()):
            p = Path(root) / rel if root else Path(rel)
            if p.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
                return
        self.statusBar().showMessage(f"{rel} isn't in the mod or the base data.", 5000)

    def do_triage(self):
        def build():
            a = self.args()
            log = self.triage_log.text() or None
            baseline = self.baseline.text() or None
            return lambda: actions.triage(log=log, baseline=baseline, **a)
        return self.act(build)

    def do_mod_diff(self):
        def build():
            a = self.args()
            old = self.baseline.text()
            if old:
                return lambda: actions.mod_diff(old, a["mod"], a.get("base_data"))
            return lambda: actions.mod_diff(a["mod"], None, a.get("base_data"))     # since the last good start
        return self.act(build)

    def do_last_good(self):
        def build():
            mod = self.args()["mod"]
            return lambda: actions.last_good(mod, take=True)
        return self.act(build)

    def _fix_codes(self, codes: List[str]):
        def build():
            if not codes:
                raise ValueError("Tick at least one fix first, or run a check to tick the ones that apply.")
            a = self.args()
            return (lambda: actions.fix(codes=codes, **a), lambda: actions.fix(codes=codes, do_save=True, **a))
        return self.act(build)

    def do_fix(self):
        return self._fix_codes(["all"])

    def do_fix_ticked(self):
        return self._fix_codes([self.fix_list.item(i).data(Qt.UserRole) for i in range(self.fix_list.count())
                                if self.fix_list.item(i).checkState() == Qt.Checked])

    # -- Interface (Rome's sprite sheets and menu layouts) --------------------------------
    def _ui_tab(self) -> QWidget:
        from .ui_page import LayoutView, UiEditor
        self.ui_file = PathField("file", "A sprite sheet (.sd.xml, or an old .sd/.rsd) or a menu layout (.lnt) in the mod's data",
                                 "Interface files (*.sd.xml *.lnt *.xml *.sd *.rsd);;All files (*)")
        self.ui_page_pick = QComboBox()
        self.ui_table = QTableWidget(0, 6)
        self.ui_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.ui_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.ui_picture = QLabel("Open a file to see it here.")
        self.ui_picture.setAlignment(Qt.AlignCenter)
        self.ui_picture.setMinimumSize(280, 220)
        self.ui_view = LayoutView()
        self.ui_view.hide()
        self.ui = UiEditor(self.ui_table, self.ui_picture, self.ui_view, self.ui_page_pick)
        pics = QWidget()
        pl = QVBoxLayout(pics)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(self.ui_picture, 1)
        pl.addWidget(self.ui_view, 1)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.ui_table)
        split.addWidget(pics)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setMinimumHeight(320)
        box = _box("Sprites and menu pieces",
                   _note("Open a file, change the numbers in the table (where each sprite sits on its picture, or "
                         "where each menu piece sits on screen), then preview and save. Only those numbers change "
                         "in the file. From Warrior_Queen's UI editor. Medieval II's HUD is edited on the Map page, "
                         "under Mod data."),
                   _row("File", self.ui_file, self._button("Open", self.do_ui_read), stretch=False),
                   _row("Show", self.ui_page_pick, stretch=False),
                   split,
                   _row(self._button("Preview the changes", self.do_ui_preview),
                        self._button("Put the numbers back", lambda: self.ui.load(str(self.ui.path), self.ui.data)
                                     if self.ui.path else None),
                        self._button("Old .sd/.rsd to .sd.xml", self.do_ui_sd_to_xml)))
        return _scroll(box)

    def do_ui_read(self):
        def build():
            f = self.ui_file.text()
            if not f:
                raise ValueError("Choose a .sd.xml or .lnt file first.")
            if f.lower().endswith(".lnt"):
                return lambda: actions.ui_layout(f)
            return lambda: actions.ui_sprites(f)
        return self.act(build, lambda data: self.ui.load(self.ui_file.text(), data)
                        if isinstance(data, dict) and ("sprites" in data or "pieces" in data) else None)

    def do_ui_sd_to_xml(self):
        def build():
            f = self.ui_file.text()
            if not f.lower().endswith((".sd", ".rsd")):
                raise ValueError("Choose a binary .sd (Medieval II) or .rsd (Rome) sprite sheet first.")
            return (lambda: actions.ui_sd_to_xml(f), lambda: actions.ui_sd_to_xml(f, do_save=True))
        return self.act(build)

    def do_ui_preview(self):
        def build():
            if self.ui.path is None:
                raise ValueError("Open a file first.")
            edits = self.ui.edits()
            if not edits:
                raise ValueError("Nothing has changed in the table yet.")
            f = str(self.ui.path)
            fn = actions.ui_edit_sprites if self.ui.kind == "sprites" else actions.ui_edit_layout
            return (lambda: fn(f, edits, None, False), lambda: fn(f, edits, None, True))

        def after(data):
            if isinstance(data, dict) and data.get("saved"):
                self.do_ui_read()
        return self.act(build, after)

    # -- Play and crashes ------------------------------------------------------------------
    def _crash_tab(self) -> QWidget:
        play = _box("Start the game",
                    _note("TWEX starts the engine's exe from the game folder with the mod (its .cfg for M2EX, "
                          "-mod: for REX). The mod has to sit in the game's mods folder (M2EX) or the Rome folder "
                          "(REX), or name the game folder as Base data."),
                    _row(self._button("How it starts", lambda: self.do_play(start=False)),
                         self._button("Start the game with the mod", self.do_play)))
        self.triage_log = PathField("file", "Optional: the game's system.log.txt, if the mod isn't in a game folder",
                                    "Logs (*.txt *.log);;All files (*)")
        tri = _box("After a crash or a bad load",
                   _note("Triage puts the checks, the game's last log and crash report, and the likeliest causes "
                         "into one report, with what to do first."),
                   _row("Log", self.triage_log, stretch=False),
                   _row(self._button("Triage the mod", self.do_triage)))
        self.log_file = PathField("file", "A system.log.txt (or leave empty to use the mod's game folder)",
                                  "Logs (*.txt *.log);;All files (*)")
        self.log_worst = QComboBox()
        self.log_worst.addItems(["fatal", "error", "warning", "info"])
        self.log_worst.setCurrentText("warning")
        self.log_limit = QSpinBox()
        self.log_limit.setRange(1, 10000)
        self.log_limit.setValue(100)
        log = _box("Read a game log",
                   _row("Log", self.log_file, stretch=False),
                   _row("Show down to", self.log_worst, "at most", self.log_limit, "problems",
                        self._button("Read the log", self.do_log)))
        self.lt_game_dir = PathField("dir", "The game folder with M2EX.exe or REX.exe (default: Base data)")
        self.lt_cases: Dict[str, QCheckBox] = {}
        for c, text in (("menu", "Main menu"), ("campaign", "Campaign map"), ("battle", "A battle")):
            self.lt_cases[c] = QCheckBox(text)
            self.lt_cases[c].setChecked(c == "menu")
        self.lt_mod = QLineEdit()
        self.lt_mod.setPlaceholderText("Optional: the mod, such as mods/my_mod (default: the top row's mod)")
        self.lt_runner = QLineEdit()
        self.lt_runner.setPlaceholderText("Off Windows only: the command that starts a Windows program, such as wine")
        if os.name == "nt":
            self.lt_runner.setEnabled(False)
        test = _box("Test that it loads",
                    _note("TWEX starts the game with no one watching, once for each thing ticked, and reads its log: "
                          "a pass means the game reached that point and was still running. Each start is stopped "
                          "when it passes, fails or runs out of time (90 seconds for the menu, 150 otherwise). "
                          "From Warrior_Queen's M2TW Build Tool."),
                    _row("Game folder", self.lt_game_dir, stretch=False),
                    _row("Reach", *self.lt_cases.values()),
                    _row("Mod", self.lt_mod, stretch=False),
                    _row("Runner", self.lt_runner, stretch=False),
                    _row(self._button("Show what it would start", lambda: self.do_load_test(run=False)),
                         self._button("Start the test", self.do_load_test)))
        return _scroll(play, test, tri, log)

    def _load_test_args(self) -> dict:
        gd = self.lt_game_dir.text() or self.base.text().strip()
        if not gd:
            raise ValueError("Choose the game folder (or name it as Base data in the top row) first.")
        cases = [c for c, box in self.lt_cases.items() if box.isChecked()]
        if not cases:
            raise ValueError("Tick at least one thing for the game to reach.")
        game = self.game.currentText()
        if game == "auto":
            game = "rex" if (Path(gd) / "REX.exe").is_file() else "m2ex"
        mod = self.lt_mod.text().strip()
        if not mod and self.mod.text().strip():
            try:
                mod = Path(self.mod.text().strip()).resolve().relative_to(Path(gd).resolve()).as_posix()
            except ValueError:
                mod = ""
        runner = self.lt_runner.text().split() or None
        return dict(game_dir=gd, game=game, cases=cases, mod=mod or None, campaign=self.campaign.text().strip()
                    or "imperial_campaign", runner=runner)

    def do_load_test(self, run: bool = True, ask: bool = True):
        def build():
            kw = self._load_test_args()
            if run and ask and QMessageBox.question(
                    self, "Test that it loads", f"Start the game {len(kw['cases'])} time(s) to test it? Each start "
                    "is stopped when the test ends.") != QMessageBox.Yes:
                return lambda: "Nothing was started."
            return lambda: actions.load_test(run=run, **kw)
        return self.act(build)

    def do_log(self):
        def build():
            log = self.log_file.text() or None
            mod = None if log else self.args()["mod"]
            game = None if self.game.currentText() == "auto" else self.game.currentText()
            worst, limit = self.log_worst.currentText(), self.log_limit.value()
            return lambda: actions.log_report(log, mod, game, worst, limit)
        return self.act(build)

    # -- Campaign ------------------------------------------------------------------------
    def _campaign_tab(self) -> QWidget:
        self.op_examples = op_examples()
        self.op_pick = QComboBox()
        for name in self.op_examples:
            self.op_pick.addItem(name)
        self.op_pick.currentTextChanged.connect(lambda _t: self._show_op_fields())
        self.op_help = _note("")
        self.op_form = QFormLayout()
        self.op_fields: Dict[str, QWidget] = {}
        builder = _box("Build an edit",
                       _row("Operation", self.op_pick,
                            self._button("Fill names from the campaign", self.do_summary,
                                         "Reads the campaign so faction and region boxes offer its names")),
                       self.op_help, self.op_form,
                       _row(self._button("Add to the list", self.add_op), self._button("Clear the list",
                                                                                     lambda: self.ops.clear())))
        self.ops = QPlainTextEdit()
        self.ops.setFont(QFont("monospace"))
        self.ops.setPlaceholderText('The edits to make, one JSON object each, in a list. "Add to the list" fills '
                                    'this in; you can also type or paste here, for example:\n[{"op": '
                                    '"faction_field", "faction": "england", "key": "denari", "value": 20000}]')
        self.adopt = QCheckBox("If the campaign is the base game's, put an edited copy in the mod")
        lay = QVBoxLayout()
        lay.addWidget(builder)
        lay.addWidget(QLabel("The edits to make:"))
        lay.addWidget(self.ops, 1)
        lay.addWidget(self.adopt)
        lay.addLayout(_row(self._button("Preview the edit", self.do_edit), self._button("Campaign summary",
                                                                                        self.do_summary)))
        w = QWidget()
        w.setLayout(lay)
        self._show_op_fields()
        return w

    def _show_op_fields(self) -> None:
        while self.op_form.rowCount():
            self.op_form.removeRow(0)
        self.op_fields = {}
        name = self.op_pick.currentText()
        self.op_help.setText(OP_HELP.get(name, ""))
        for key, example in self.op_examples.get(name, {}).items():
            if isinstance(example, bool):
                field: QWidget = QCheckBox()
                field.setChecked(example)
            elif key in FACTION_KEYS | REGION_KEYS and (self._factions or self._regions):
                field = QComboBox()
                field.setEditable(True)
                field.addItems(self._factions if key in FACTION_KEYS else self._regions)
            else:
                field = QLineEdit()
                hint = ", ".join(example) if isinstance(example, list) else str(example)
                field.setPlaceholderText(f"for example {hint}" + ("  (comma separated)" if key in LIST_KEYS else ""))
            self.op_fields[key] = field
            self.op_form.addRow(key, field)

    def current_op(self) -> dict:
        name = self.op_pick.currentText()
        op = {"op": name}
        for key, field in self.op_fields.items():
            example = self.op_examples[name].get(key)
            if isinstance(field, QCheckBox):
                op[key] = field.isChecked()
                continue
            text = field.currentText() if isinstance(field, QComboBox) else field.text()
            if not text.strip():
                raise ValueError(f"{name}: fill in {key}.")
            op[key] = parse_value(text, example if isinstance(example, (list, str)) and key not in ("value",)
                                  else None)
        return op

    def add_op(self) -> None:
        try:
            op = self.current_op()
            have = json.loads(self.ops.toPlainText() or "[]")
        except json.JSONDecodeError as e:
            self.show_result(f"The list of edits isn't valid JSON, so nothing was added: {e}")
            return
        except ValueError as e:
            self.show_result(problem_text(e))
            return
        have = have if isinstance(have, list) else [have]
        have.append(op)
        self.ops.setPlainText("[\n" + ",\n".join("  " + json.dumps(o, ensure_ascii=False) for o in have) + "\n]")

    def do_edit(self):
        def build():
            ops = json.loads(self.ops.toPlainText() or "[]")
            ops = ops if isinstance(ops, list) else [ops]
            if not ops:
                raise ValueError("Add an edit to the list first.")
            a, adopt = self.args(), self.adopt.isChecked()
            return (lambda: actions.strat_edit(ops=ops, adopt=adopt, do_save=False, **a),
                    lambda: actions.strat_edit(ops=ops, adopt=adopt, do_save=True, **a))
        return self.act(build)

    # -- Simulation ---------------------------------------------------------------------
    def _sim_tab(self) -> QWidget:
        self.turns, self.runs, self.seed = QSpinBox(), QSpinBox(), QSpinBox()
        for box, top, value in ((self.turns, 2000, 50), (self.runs, 5000, 20), (self.seed, 10 ** 9, 0)):
            box.setRange(0 if box is self.seed else 1, top)
            box.setValue(value)
        self.adjacency = QComboBox()
        self.adjacency.addItems(["auto", "complete"])
        self.timeline = QCheckBox("Every faction's numbers each turn (one campaign)")
        self.events = QCheckBox("Keep the list of events (one campaign)")
        self.events.setChecked(True)
        form = QFormLayout()
        form.addRow("Turns", self.turns)
        form.addRow("Campaigns in a batch", self.runs)
        form.addRow("Seed", self.seed)
        form.addRow("Neighbours", self.adjacency)
        form.addRow("", self.timeline)
        form.addRow("", self.events)
        self.against = QLineEdit()
        self.against.setPlaceholderText("Another mod folder to compare with, such as an edited working copy")
        b = QPushButton("Browse…")
        b.clicked.connect(lambda: self._browse(self.against))
        form.addRow("Compare with", _row(self.against, b, stretch=False))
        self.overrides = QPlainTextEdit()
        self.overrides.setPlaceholderText('Or a what-if on this mod, as JSON, for example {"factions": {"england": '
                                          '{"money": 20000}}}. Leave "Compare with" empty to use it.')
        self.overrides.setMaximumHeight(70)
        self.sim_config = QPlainTextEdit()
        self.sim_config.setPlaceholderText("Optional: the simulator's settings as JSON. Fill in the defaults to "
                                           "see them all and change any.")
        self.sim_config.setMaximumHeight(90)
        self.links = QLineEdit()
        self.links.setPlaceholderText('Optional: extra region links as [["Region_A", "Region_B"], ...]')
        self.sim_parts = {}
        grid = QGridLayout()
        labels = {"family": "Family and traits", "agents": "Agents", "diplomacy": "Diplomacy offers",
                  "religion": "Religion", "unrest": "Public order and revolts", "pope": "The Pope (M2EX)",
                  "senate": "The senate (REX)", "missions": "Missions", "buildings": "Buildings by name",
                  "mercenaries": "Mercenaries", "fleets": "Fleets and sea crossings", "hordes": "Hordes",
                  "emergence": "Emerging factions", "forts": "Forts", "script": "Campaign script (safe part)",
                  "cai": "Campaign AI labels: their decisions (M2EX)",
                  "cai_scale": "Campaign AI labels: scaled odds (M2EX, instead of the one above)"}
        for i, (key, on) in enumerate(SimConfig().parts.items()):
            box = QCheckBox(labels.get(key, key))
            box.setChecked(on)
            box.setToolTip("A part also stays off when the mod lacks the files it reads; each result lists why.")
            self.sim_parts[key] = box
            grid.addWidget(box, i // 3, i % 3)
        parts_box = QWidget()
        parts_box.setLayout(grid)
        adv = _box("What-if and settings",
                   QLabel("What-if"), self.overrides,
                   _row(QLabel("Settings"), self._button("Fill in the defaults", self.fill_sim_defaults)),
                   self.sim_config, _row("Region links", self.links, stretch=False))
        runs = _row(self._button("Run one campaign", lambda: self.do_sim(False)),
                    self._button("Run a batch", lambda: self.do_sim(True)),
                    self._button("What moved between the two?", self.do_sim_diff))
        self.checkpoints = QLineEdit("10,25,50")
        self.checkpoints.setToolTip("Turns at which a baseline records each faction's numbers")
        self.base_a, self.base_b = QLineEdit(), QLineEdit()
        self.base_a.setPlaceholderText("Baseline A (a .json file Save report… kept)")
        self.base_b.setPlaceholderText("Baseline B")
        baselines = _box("Baselines: test data from many campaigns",
                         _note("A baseline runs a batch and keeps each faction's medians and quartiles at the "
                               "checkpoint turns, with the seeds, settings and files read, so a later run or a real "
                               "campaign can be set beside it."),
                         _row("Checkpoints", self.checkpoints,
                              self._button("Make a baseline", self.do_sim_baseline), stretch=False),
                         _row(self.base_a, self.base_b,
                              self._button("Compare the two", self.do_sim_baseline_compare), stretch=False))
        parts = _box("Parts of the campaign to model", parts_box)
        return _scroll(_note("The simulator is a strategic model, not the engine: compare runs with each other, and "
                             "read the assumptions in each result. Save report… keeps a result as JSON."),
                       form, runs, baselines, parts, adv)

    def fill_sim_defaults(self) -> None:
        self.sim_config.setPlainText(json.dumps(SimConfig().to_dict(), indent=1))

    def _sim_extras(self) -> dict:
        def load(text: str, what: str):
            text = text.strip()
            if not text:
                return None
            try:
                return json.loads(text)
            except json.JSONDecodeError as e:
                raise ValueError(f"{what} isn't valid JSON: {e}")
        config = load(self.sim_config.toPlainText(), "Settings")
        off = {k: False for k, box in self.sim_parts.items() if not box.isChecked()}
        if off:
            config = dict(config or {})
            config["parts"] = {**(config.get("parts") or {}), **off}
        return {"config": config,
                "overrides": load(self.overrides.toPlainText(), "What-if"),
                "links": load(self.links.text(), "Region links")}

    def do_sim(self, batch: bool):
        def build():
            a, x = self.args(), self._sim_extras()
            kw = dict(campaign=a["campaign"], game=a["game"], turns=self.turns.value(), seed=self.seed.value(),
                      cfg=SimConfig.from_dict(x["config"]) if x["config"] else None, overrides=x["overrides"],
                      adjacency=self.adjacency.currentText(), links=x["links"])
            runs, timeline, events = self.runs.value(), self.timeline.isChecked(), self.events.isChecked()

            def fn():
                mod = actions.open_mod(a["mod"], a["base_data"])
                if batch:
                    return run_batch(mod, runs=runs, **kw)
                return simulate(mod, events=events, timeline=timeline, **kw)
            return fn
        return self.act(build)

    def do_sim_baseline(self):
        def build():
            from ..sim import baseline as bl
            a, x = self.args(), self._sim_extras()
            cps = [int(c) for c in self.checkpoints.text().replace(" ", "").split(",") if c.isdigit()]
            kw = dict(campaign=a["campaign"], game=a["game"], turns=self.turns.value(), seed=self.seed.value(),
                      runs=self.runs.value(), cfg=SimConfig.from_dict(x["config"]) if x["config"] else None,
                      overrides=x["overrides"], checkpoints=cps or (self.turns.value(),))
            return lambda: bl.baseline(actions.open_mod(a["mod"], a["base_data"]), **kw)
        return self.act(build)

    def do_sim_baseline_compare(self):
        def build():
            from ..sim import baseline as bl
            pa, pb = self.base_a.text().strip(), self.base_b.text().strip()
            if not pa or not pb:
                raise ValueError("Name two baseline files first.")
            return lambda: bl.compare(json.loads(Path(pa).read_text(encoding="utf-8")),
                                      json.loads(Path(pb).read_text(encoding="utf-8")))
        return self.act(build)

    def do_sim_diff(self):
        def build():
            a, x = self.args(), self._sim_extras()
            against = self.against.text().strip() or None
            if against is None and x["overrides"] is None:
                raise ValueError("Name the other mod folder in 'Compare with', or write a what-if, first.")
            kw = dict(against=against, overrides=None if against else x["overrides"], base_data=a["base_data"],
                      campaign=a["campaign"], game=a["game"], turns=self.turns.value(), runs=self.runs.value(),
                      seed=self.seed.value(), config=x["config"], adjacency=self.adjacency.currentText(),
                      links=x["links"])
            return lambda: actions.sim_diff(a["mod"], **kw)
        return self.act(build)

    # -- Scripting ------------------------------------------------------------------------
    def _script_tab(self) -> QWidget:
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search word, such as Turn or money (empty: everything, or a summary)")
        self.script_game = QComboBox()
        self.script_game.addItems(["m2ex", "rex"])
        self.vocab_category = QLineEdit()
        self.vocab_category.setPlaceholderText("Optional category")
        self.api_class = QLineEdit()
        self.api_class.setPlaceholderText("Optional class, or Enum.<name>")
        self.api_kind = QComboBox()
        self.api_kind.addItems(["any member", "function", "property", "enum"])
        self.search_limit = QSpinBox()
        self.search_limit.setRange(0, 100000)
        self.search_limit.setValue(40)
        self.search_limit.setToolTip("0 for all")
        self.engine_src = PathField("dir", "Optional: an engine source checkout, for the engines' own API files")
        self.api_file = QComboBox()
        self.api_file.setEditable(True)
        self.api_file.addItems(["shipped", "m2ex", "rex"])
        self.api_file.setToolTip("shipped: the API file TWEX carries. m2ex / rex: that engine's file in the "
                                 "engine source. Or type a path to an api.d.nut.")
        search = _box("Look things up",
                      _row(self.query, "for", self.script_game, stretch=False),
                      _row("Events/conditions in", self.vocab_category, "API in", self.api_class, self.api_kind,
                           "at most", self.search_limit),
                      _row(self._button("Events", lambda: self.do_vocab("events")),
                           self._button("Conditions", lambda: self.do_vocab("conditions")),
                           self._button("Commands", lambda: self.do_vocab("commands")),
                           self._button("Squirrel API", self.do_api_search),
                           self._button("Events one engine lacks", self._job(lambda: actions.script_compare("events"))),
                           self._button("Conditions one engine lacks",
                                        self._job(lambda: actions.script_compare("conditions")))))
        self.diff_b = QComboBox()
        self.diff_b.setEditable(True)
        self.diff_b.addItems(["shipped", "m2ex", "rex"])
        apis = _box("API files",
                    _row("Engine source", self.engine_src, stretch=False),
                    _row("API file", self.api_file, "compared with", self.diff_b,
                         self._button("Compare the API files", self.do_api_diff)))
        mod_tools = _box("This mod's scripts",
                         _row(self._button("Check the mod's scripts", self.do_script_check),
                              self._button("What would porting to the other engine take?", self.do_port_report)))
        self.script_name = QLineEdit()
        self.script_name.setPlaceholderText("Name for a new Squirrel script")
        self.script_kind = QComboBox()
        self.script_kind.addItems(["module", "plugin"])
        new = _box("New script", _row(self.script_name, self.script_kind,
                                      self._button("Preview a new script", self.do_new_script), stretch=False))
        self.conv_src = PathField("file", "A campaign script, such as campaign_script.txt",
                                  "Scripts (*.txt *.lua *.nut);;All files (*)")
        self.conv_from, self.conv_to = QComboBox(), QComboBox()
        self.conv_game = QComboBox()
        self.conv_game.addItems(["from the profiles", "m2ex defaults", "rex defaults"])
        try:
            from ..script import convert
            profiles = convert.profiles()
        except Exception:                       # the converter's files are missing: say so when it is used
            profiles = []
        self.conv_from.addItem("")
        self.conv_to.addItem("")
        for p in profiles:
            if p.get("source"):
                self.conv_from.addItem(p["id"])
            if p.get("target"):
                self.conv_to.addItem(p["id"])
        self.conv_edb = PathField("file", "Optional: export_descr_buildings.txt, for hidden resources")
        self.conv_res = PathField("file", "Optional: descr_sm_resources.txt")
        self.conv_opt = QCheckBox("Optimise")
        conv = _box("Convert a campaign script",
                    _row("Script", self.conv_src, stretch=False),
                    _row("From", self.conv_from, "to", self.conv_to, "or use", self.conv_game, self.conv_opt,
                         self._button("Formats", self._job(lambda: {"profiles": __import__(
                             "twex.script.convert", fromlist=["profiles"]).profiles()}))),
                    _row("Buildings", self.conv_edb, stretch=False),
                    _row("Resources", self.conv_res, stretch=False),
                    _row(self._button("Preview the result", lambda: self.do_convert("show")),
                         self._button("Save it as a file…", lambda: self.do_convert("file")),
                         self._button("Preview putting it in the mod", lambda: self.do_convert("mod"))))
        return _scroll(search, apis, mod_tools, new, conv)

    def _api_args(self) -> dict:
        f = self.api_file.currentText().strip()
        return {"api_file": None if f in ("", "shipped") else f, "engine_source": self.engine_src.text() or None}

    def do_vocab(self, kind: str):
        def build():
            g, q, cat, lim = (self.script_game.currentText(), self.query.text().strip(),
                              self.vocab_category.text().strip(), self.search_limit.value())
            return lambda: actions.script_vocab(kind, g, q, cat, lim)
        return self.act(build)

    def do_api_search(self):
        def build():
            kind = self.api_kind.currentText()
            kw = dict(query=self.query.text().strip(), owner=self.api_class.text().strip(),
                      game=self.script_game.currentText(), kind="" if kind == "any member" else kind,
                      limit=self.search_limit.value(), **self._api_args())
            return lambda: actions.script_api_search(**kw)
        return self.act(build)

    def do_api_diff(self):
        def build():
            a = self.api_file.currentText().strip() or "shipped"
            b = self.diff_b.currentText().strip() or "shipped"
            src = self.engine_src.text() or None
            return lambda: actions.script_api_diff(a, b, src)
        return self.act(build)

    def do_script_check(self):
        def build():
            a, x = self.args(campaign=False), self._api_args()
            return lambda: actions.script_check(a["mod"], a["game"], x["api_file"], x["engine_source"])
        return self.act(build)

    def do_port_report(self):
        def build():
            a = self.args()
            src_dir = self.engine_src.text() or None

            def fn():
                src = actions.game_of(actions.open_mod(a["mod"], a["base_data"]), a["game"]).id
                return actions.port_report(a["mod"], "rex" if src == "m2ex" else "m2ex", a["base_data"],
                                           a["campaign"], a["game"], src_dir)
            return fn
        return self.act(build)

    def do_new_script(self):
        def build():
            a, name, kind = self.args(campaign=False), self.script_name.text().strip(), self.script_kind.currentText()
            if not name:
                raise ValueError("Name the new script first.")
            return (lambda: actions.script_new(a["mod"], name, kind, a["game"], do_save=False),
                    lambda: actions.script_new(a["mod"], name, kind, a["game"], do_save=True))
        return self.act(build)

    def do_convert(self, where: str = "show", out: Optional[str] = None):
        def build():
            src = self.conv_src.text()
            if not src:
                raise ValueError("Choose the script to convert first.")
            mode = self.conv_game.currentText()
            kw = dict(source_profile=self.conv_from.currentText() or None,
                      target_profile=self.conv_to.currentText() or None,
                      game=mode.split()[0] if mode != "from the profiles" else None,
                      edb=self.conv_edb.text() or None, resources=self.conv_res.text() or None,
                      optimize=self.conv_opt.isChecked())
            if where == "mod":
                mod = self.args()["mod"]
                return (lambda: actions.script_convert_file(src, mod=mod, do_save=False, **kw),
                        lambda: actions.script_convert_file(src, mod=mod, do_save=True, **kw))
            if where == "file":
                target = out or QFileDialog.getSaveFileName(self, "Save the converted script", "",
                                                            "Scripts (*.nut *.lua *.txt);;All files (*)")[0]
                if not target:
                    return lambda: "Nothing saved."
                mod = self.mod.text().strip()
                if mod and Path(target).resolve().is_relative_to(Path(mod).resolve()):
                    raise ValueError("That file is inside the mod: use 'Preview putting it in the mod' instead, "
                                     "so it gets a backup and an undo.")
                return lambda: actions.script_convert_file(src, out=target, **kw)
            return lambda: actions.script_convert_file(src, **kw)
        return self.act(build)

    # -- Archives ------------------------------------------------------------------------
    def _archive_tab(self) -> QWidget:
        flt = "Total War archives (*.pack *.pak);;All files (*)"
        self.arc_file = PathField("file", "A .pack (Medieval II) or .pak (Rome)", flt)
        self.arc_match = QLineEdit()
        self.arc_match.setPlaceholderText("Optional: name patterns, comma separated, such as *.txt or data/world/*")
        self.arc_limit = QSpinBox()
        self.arc_limit.setRange(0, 1000000)
        self.arc_limit.setValue(200)
        self.arc_limit.setToolTip("0 for all")
        look = _box("What is in an archive",
                    _row("Archive", self.arc_file, stretch=False),
                    _row("Only", self.arc_match, "at most", self.arc_limit,
                         self._button("List the files", self.do_archive_list), stretch=False))
        self.arc_list = QListWidget()
        self.arc_list.setMaximumHeight(120)
        self.arc_dest = PathField("dir", "The folder to unpack into (files already there are never replaced)")
        self.arc_match2 = QLineEdit()
        self.arc_match2.setPlaceholderText("Optional: only these names, such as *.txt,*.xml")
        unpack = _box("Unpack archives, to use as base data",
                      _note("List the archives in the order the game prefers them: the first one that has a file "
                            "wins."),
                      self.arc_list,
                      _row(self._button("Add archives…", self.add_archives),
                           self._button("Remove", lambda: [self.arc_list.takeItem(self.arc_list.row(i))
                                                           for i in self.arc_list.selectedItems()]),
                           self._button("Up", lambda: self._move_archive(-1)),
                           self._button("Down", lambda: self._move_archive(1))),
                      _row("Into", self.arc_dest, stretch=False),
                      _row("Only", self.arc_match2, self._button("Preview unpacking", self.do_extract),
                           stretch=False))
        self.build_folder = PathField("dir", "The folder whose files go in the archive")
        self.build_out = PathField("save", "The archive to write, such as my_mod/packs/my_mod_0.pack",
                                   "Total War archives (*.pack *.pak);;All files (*)")
        self.build_format = QComboBox()
        for code, text in (("pack3", "Medieval II .pack (the game's own layout)"), ("pack4", "M2EX .pack v4"),
                           ("pak0", "Rome .pak (PAK0)"), ("pak1", "Rome .pak (PAK1, aligned)")):
            self.build_format.addItem(text, code)
        self.build_prefix = QLineEdit()
        self.build_prefix.setPlaceholderText("Optional: put this before each name, such as data")
        self.build_match = QLineEdit()
        self.build_match.setPlaceholderText("Optional: only these names, such as *.txt,world/*")
        self.build_compress = QCheckBox("Compress")
        self.build_compress.setChecked(True)
        self.build_compress.setToolTip("Medieval II .pack: LZO1X blocks, as the game's own packs; M2EX .pack v4: "
                                       "zstd when Python has it; Rome's .pak is always stored")
        build = _box("Build an archive",
                     _note("Puts a folder's files into a new .pack or .pak; a Medieval II .pack is compressed as the "
                           "game's own are. No archive built by TWEX has been loaded by the game yet: try it on a "
                           "copy of the game first, and use the engine's pack.exe for a release."),
                     _row("Files from", self.build_folder, stretch=False),
                     _row("Write to", self.build_out, stretch=False),
                     _row("Kind", self.build_format, "Names start with", self.build_prefix, self.build_compress,
                          stretch=False),
                     _row("Only", self.build_match, self._button("Preview the archive", self.do_archive_build),
                          stretch=False))
        self.strings_file = PathField("file", "A .strings.bin, such as data/text/menu_english.txt.strings.bin",
                                      "Compiled text (*.strings.bin);;All files (*)")
        self.strings_out = PathField("save", "Optional: the .txt to write", "Text (*.txt);;All files (*)")
        strings = _box("Compiled text (.strings.bin)",
                       _note("The base game ships its text compiled. Read it, or turn it into the .txt a mod keeps."),
                       _row("File", self.strings_file, stretch=False),
                       _row("Text file", self.strings_out, self._button("Read it", self.do_strings), stretch=False))
        self.sb_txt = PathField("file", "A mod's strings .txt, such as data/text/menu_english.txt",
                                "Text (*.txt);;All files (*)")
        self.sb_style = QComboBox()
        self.sb_style.addItems(["auto", "hashed", "enumerated"])
        compile_box = _box("Compile text into a .strings.bin",
                           _note("The engine also reads compiled text, but only where there is no .txt of the same "
                                 "name. Auto picks the form the engine reads for that file (shared, tooltips, "
                                 "battle, strat and battle_ed are read by position)."),
                           _row("Text file", self.sb_txt, "Form", self.sb_style,
                                self._button("Preview the .strings.bin", self.do_strings_build), stretch=False))
        return _scroll(look, unpack, build, strings, compile_box)

    def do_strings_build(self):
        def build():
            f, style = self.sb_txt.text(), self.sb_style.currentText()
            if not f:
                raise ValueError("Choose the .txt first.")
            return (lambda: actions.strings_build(f, None, style, "m2ex", False),
                    lambda: actions.strings_build(f, None, style, "m2ex", True))
        return self.act(build)

    def do_archive_build(self):
        def build():
            folder, out = self.build_folder.text(), self.build_out.text()
            if not folder or not out:
                raise ValueError("Choose the folder of files and the archive to write first.")
            fmt, prefix, match = self.build_format.currentData(), self.build_prefix.text().strip(), \
                self.build_match.text().strip()
            comp = self.build_compress.isChecked()
            return (lambda: actions.archive_build(folder, out, fmt, prefix, match, False, comp),
                    lambda: actions.archive_build(folder, out, fmt, prefix, match, True, comp))
        return self.act(build)

    def do_strings(self):
        def build():
            f, out = self.strings_file.text(), self.strings_out.text() or None
            if not f:
                raise ValueError("Choose a .strings.bin first.")
            if out:
                return (lambda: actions.strings_bin(f, out, False), lambda: actions.strings_bin(f, out, True))
            return lambda: actions.strings_bin(f)
        return self.act(build)

    def add_archives(self, paths: Optional[List[str]] = None) -> None:
        if paths is None:
            paths, _ = QFileDialog.getOpenFileNames(self, "Choose archives", "",
                                                    "Total War archives (*.pack *.pak);;All files (*)")
        for p in paths:
            self.arc_list.addItem(p)

    def _move_archive(self, step: int) -> None:
        r = self.arc_list.currentRow()
        if r < 0 or not 0 <= r + step < self.arc_list.count():
            return
        it = self.arc_list.takeItem(r)
        self.arc_list.insertItem(r + step, it)
        self.arc_list.setCurrentRow(r + step)

    def do_archive_list(self):
        def build():
            arc = self.arc_file.text()
            if not arc:
                raise ValueError("Choose an archive first.")
            match, limit = self.arc_match.text().strip(), self.arc_limit.value()
            return lambda: actions.archive_list(arc, match, limit)
        return self.act(build)

    def do_extract(self):
        def build():
            archives = [self.arc_list.item(i).text() for i in range(self.arc_list.count())]
            dest, match = self.arc_dest.text(), self.arc_match2.text().strip()
            if not archives or not dest:
                raise ValueError("Add at least one archive and choose the folder to unpack into.")
            return (lambda: actions.archive_extract(archives, dest, match, False),
                    lambda: actions.archive_extract(archives, dest, match, True))
        return self.act(build)

    # -- Engine ---------------------------------------------------------------------------
    def _engine_tab(self) -> QWidget:
        self.source = PathField("dir", "A checkout of the engine source (the folder with build.py)")
        self.game_dir = PathField("dir", "A game folder (Rome or Medieval II, with data inside)")
        self.package = PathField("dir", "A built package: build.py's release folder, or an unpacked REX.7z / M2EX.7z")
        self.matrix = PathField("file", "Optional: another build matrix file", "JSON (*.json);;All files (*)")
        self.plan_game = QComboBox()
        self.plan_game.addItems(["all", "m2ex", "rex"])
        self.plan_config = QComboBox()
        self.plan_config.setEditable(True)
        self.plan_config.addItems(["Release", "Debug", "Fast", "Bench", "Retail"])
        self.plan_package = QCheckBox("Package")
        self.plan_steam = QCheckBox("Deploy to Steam folders")
        self.plan_first = QCheckBox("First-time setup steps")
        self.install_data = QCheckBox("Install the package's data tree too")
        self.plan_method = QComboBox()
        self.plan_method.addItem("with build.py", "build.py")
        self.plan_method.addItem("with MSBuild (the Build Tool's steps)", "msbuild")
        src = _box("Engine source",
                   _row("Source", self.source, stretch=False),
                   _row(self._button("The two engines", self._job(actions.games)),
                        self._button("Can this machine build?", self._job(actions.engine_doctor)),
                        self._button("Check the source", self.do_source_check)),
                   _row("Build", self.plan_game, "as", self.plan_config, self.plan_method),
                   _row(self.plan_package, self.plan_steam, self.plan_first),
                   _row(self._button("Build plan (runs nothing)", self.do_engine_plan),
                        self._button("Build now", self.do_engine_build,
                                     "Windows with Visual Studio only. The compiler's output goes to a log in "
                                     "TWEX's settings folder.")))
        inst = _box("A game folder",
                    _row("Game folder", self.game_dir, stretch=False),
                    _row("Matrix", self.matrix, self._button("Which build is installed?", self.do_engine_status),
                         stretch=False),
                    _row("Package", self.package, stretch=False),
                    _row(self.install_data, self._button("Preview installing the package", self.do_install)))
        return _scroll(src, inst)

    def do_source_check(self):
        def build():
            src = self.source.text()
            if not src:
                raise ValueError("Choose the engine source folder first.")
            return lambda: actions.engine_source_check(src)
        return self.act(build)

    def do_engine_plan(self):
        def build():
            src = self.source.text()
            if not src:
                raise ValueError("Choose the engine source folder first.")
            return lambda: actions.engine_plan(src, **self._build_kw())
        return self.act(build)

    def _build_kw(self) -> dict:
        return dict(game=self.plan_game.currentText(), config=self.plan_config.currentText() or "Release",
                    package=self.plan_package.isChecked(), steam=self.plan_steam.isChecked(),
                    first_time=self.plan_first.isChecked(), method=self.plan_method.currentData())

    def do_engine_build(self, ask: bool = True):
        def build():
            src = self.source.text()
            if not src:
                raise ValueError("Choose the engine source folder first.")
            kw = self._build_kw()
            if ask and QMessageBox.question(self, "Build", "Build the engines now? It can take a long "
                                                           "time.") != QMessageBox.Yes:
                return lambda: "Nothing was built."
            return lambda: actions.engine_build(src, run=True, **kw)
        return self.act(build)

    def do_engine_status(self):
        def build():
            gd, matrix = self.game_dir.text(), self.matrix.text() or None
            if not gd:
                raise ValueError("Choose the game folder first.")
            return lambda: actions.engine_status(gd, matrix)
        return self.act(build)

    def do_install(self):
        def build():
            pkg, gd, data = self.package.text(), self.game_dir.text(), self.install_data.isChecked()
            if not pkg or not gd:
                raise ValueError("Choose the package and the game folder first.")
            return (lambda: actions.engine_install(pkg, gd, data, do_save=False),
                    lambda: actions.engine_install(pkg, gd, data, do_save=True))
        return self.act(build)

    # -- AI and agents --------------------------------------------------------------------
    def _ai_tab(self) -> QWidget:
        self.agent_table = QTableWidget(0, 2)
        self.agent_table.setHorizontalHeaderLabels(["Agent", "What it does"])
        self.agent_table.horizontalHeader().setStretchLastSection(True)
        self.agent_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.agent_table.setWordWrap(True)
        for a in actions.agents_list()["agents"]:
            r = self.agent_table.rowCount()
            self.agent_table.insertRow(r)
            name = QTableWidgetItem(a["name"])
            if a["role"] == "lead":
                name.setToolTip("The lead agent: it plans the job and hands work to the helpers")
            name.setFlags(name.flags() | Qt.ItemIsUserCheckable)
            name.setCheckState(Qt.Checked)
            self.agent_table.setItem(r, 0, name)
            self.agent_table.setItem(r, 1, QTableWidgetItem(a["description"]))
        self.agent_table.resizeColumnToContents(0)
        self.agent_table.resizeRowsToContents()
        self.agent_project = PathField("dir", "The project folder, such as your mod's repository")
        self.plugin_folder = PathField("dir", "A folder for the whole plugin, such as C:\\Tools\\twex-agent")
        agents = _box("The M2EX modding agent for Claude Code",
                      _note("The TWEX Agent by KingSav3ge / Ian Cameron: twex-modder leads "
                            "and hands focused work to its helpers, all working through TWEX. Installing puts the "
                            "ticked agents in the project's .claude/agents folder and their skill in .claude/skills. "
                            "For its commands and edit guard too, write the whole plugin and add it to Claude Code."),
                      self.agent_table,
                      _row("Project", self.agent_project, self._button("Use the mod folder", lambda:
                           self.agent_project.setText(self.mod.text().strip())), stretch=False),
                      _row(self._button("Preview installing the ticked agents", self.do_agents_install)),
                      _row("Plugin folder", self.plugin_folder, stretch=False),
                      _row(self._button("Preview writing the plugin", self.do_agents_plugin)))
        self.mcp_text = QPlainTextEdit(mcp_setup_text())
        self.mcp_text.setReadOnly(True)
        self.mcp_text.setMaximumHeight(170)
        mcp = _box("Let an AI use TWEX (MCP server)",
                   _note("TWEX's MCP server gives an AI client the same tools as this window. These lines point "
                         "the client at this copy of TWEX."),
                   self.mcp_text,
                   _row(self._button("Copy", lambda: QGuiApplication.clipboard().setText(self.mcp_text.toPlainText())),
                        self._button("List the MCP tools", self.do_mcp_tools)))
        return _scroll(agents, mcp)

    def ticked_agents(self) -> List[str]:
        return [self.agent_table.item(r, 0).text() for r in range(self.agent_table.rowCount())
                if self.agent_table.item(r, 0).checkState() == Qt.Checked]

    def do_agents_install(self):
        def build():
            dest, names = self.agent_project.text(), self.ticked_agents()
            if not dest:
                raise ValueError("Choose the project folder first.")
            if not names:
                raise ValueError("Tick at least one agent.")
            names = None if len(names) == self.agent_table.rowCount() else names
            return (lambda: actions.agents_install(dest, names, False),
                    lambda: actions.agents_install(dest, names, True))
        return self.act(build)

    def do_agents_plugin(self):
        def build():
            dest = self.plugin_folder.text()
            if not dest:
                raise ValueError("Choose the plugin folder first.")
            return (lambda: actions.agents_plugin(dest, False), lambda: actions.agents_plugin(dest, True))
        return self.act(build)

    def do_mcp_tools(self):
        def fn():
            from ..mcp.server import TOOLS
            return {"tools": [{"name": k, "description": v[0]} for k, v in TOOLS.items()],
                    "server": " ".join(mcp_command())}
        return self.act(lambda: fn)

    # -- History --------------------------------------------------------------------------
    def _history_tab(self) -> QWidget:
        self._hist_follows_mod = True
        self.hist_folder = PathField("dir", "The folder whose saves to list: the mod, a game folder, a project")
        self.hist_folder.edit.textEdited.connect(lambda _t: setattr(self, "_hist_follows_mod", False))
        self.despite = QCheckBox("Undo even if the files have changed since that save")
        self.history = QTableWidget(0, 4)
        self.history.setHorizontalHeaderLabels(["Entry", "When", "What", "Files"])
        self.history.horizontalHeader().setStretchLastSection(True)
        self.history.setEditTriggers(QTableWidget.NoEditTriggers)
        self.history.setSelectionBehavior(QTableWidget.SelectRows)
        lay = QVBoxLayout()
        lay.addLayout(_row("Folder", self.hist_folder, self._button("Use the mod folder", self._hist_to_mod),
                           stretch=False))
        lay.addLayout(_row(self._button("Refresh", self.refresh_history),
                           self._button("Undo the selected save", self.do_undo), self.despite))
        lay.addWidget(self.history)
        w = QWidget()
        w.setLayout(lay)
        self.hist_folder.textChanged.connect(lambda _t: self.refresh_history())
        return w

    def _hist_to_mod(self) -> None:
        self._hist_follows_mod = True
        self.hist_folder.setText(self.mod.text().strip())

    def refresh_history(self) -> None:
        self.history.setRowCount(0)
        folder = self.hist_folder.text() or self.mod.text().strip()
        if not folder:
            return
        try:
            entries = actions.history(folder)["entries"]
        except Exception:
            return
        for e in entries:
            r = self.history.rowCount()
            self.history.insertRow(r)
            for col, value in enumerate((e["id"], e["time"], e["label"], ", ".join(e["files"]))):
                self.history.setItem(r, col, QTableWidgetItem(str(value)))

    def do_undo(self, ask: bool = True):
        r = self.history.currentRow()
        if r < 0:
            self.show_result("Select a save in the list first.")
            return None
        entry = self.history.item(r, 0).text()
        folder = self.hist_folder.text() or self.mod.text().strip()
        what = (f"the TWEX Agent's hand edits ({entry})" if entry.startswith("agent-") else f"save {entry}")
        if ask and QMessageBox.question(self, "Undo", f"Put back the files as they were before {what}?") \
                != QMessageBox.Yes:
            return None
        despite = self.despite.isChecked()
        return self.run(lambda: actions.undo(folder, entry, despite), then=lambda _d: self.refresh_history())
