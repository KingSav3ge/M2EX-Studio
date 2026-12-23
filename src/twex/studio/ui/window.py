"""The main window."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDockWidget, QFileDialog, QFormLayout, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QScrollArea, QSpinBox, QTabWidget,
                               QTextEdit, QToolBar, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..check import fixes, rules
from ..edit import inspection, paint, save
from ..edit.mapdoc import Change, MapDoc, StudioError
from .canvas import MapCanvas
from .extras import ObjectsLayer, TracingLayer
from .inspection import SelectionPanel
from .painting import PaintPanel
from .panels import HistoryPanel, InspectorPanel, ProblemsPanel, ProvincesPanel, SaveReview, UndoStepsPanel
from .render import VIEW_LABELS, VIEWS, Renderer
from .runner import Runner
from .pluginhost import PluginHost, PluginsPage
from .systems import ActionPage, SystemTabs, scrolled

from ... import qtexit
from ...paths import config_dir, plugins_dir

#: where your own plugins go: a "plugins" folder in TWEX's settings folder
USER_PLUGINS = plugins_dir()


class NewProvinceDialog(QDialog):
    def __init__(self, doc: MapDoc, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New province")
        self.doc = doc
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("The province is declared everywhere the game needs it straight away "
                             "(one undo step). Then paint its tiles and place its settlement."))
        form = QFormLayout()
        self.key = QLineEdit()
        self.key.setPlaceholderText("Name_Province")
        self.settlement = QLineEdit()
        self.settlement.setPlaceholderText("Name")
        self.shown = QLineEdit()
        self.settlement_shown = QLineEdit()
        self.owner = QComboBox()
        names = doc.strat.faction_names() if doc.strat else []
        self.owner.addItems(names)
        if "slave" in names:
            self.owner.setCurrentText("slave")
        self.creator = QComboBox()
        self.creator.setEditable(True)
        self.creator.addItems(names)
        self.creator.setCurrentText(self.owner.currentText())
        self.rebels = QLineEdit("slave")
        self.resources = QLineEdit()
        self.farming = QSpinBox()
        self.farming.setRange(0, 20)
        self.farming.setValue(3)
        self.key.textChanged.connect(self._suggest)
        form.addRow("Province key", self.key)
        form.addRow("Settlement key", self.settlement)
        form.addRow("Province name shown", self.shown)
        form.addRow("Settlement name shown", self.settlement_shown)
        form.addRow("Held at the start by", self.owner)
        form.addRow("Creator faction", self.creator)
        form.addRow("Rebels", self.rebels)
        form.addRow("Resources", self.resources)
        form.addRow("Farming level", self.farming)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _suggest(self, text: str) -> None:
        base = text.replace("_Province", "")
        if not self.settlement.isModified():
            self.settlement.setText(base)
        if not self.shown.isModified():
            self.shown.setText(base.replace("_", " "))
        if not self.settlement_shown.isModified():
            self.settlement_shown.setText(base.replace("_", " "))

    def spec(self) -> paint.NewProvince:
        return paint.NewProvince(
            name=self.key.text().strip(), settlement=self.settlement.text().strip(),
            shown=self.shown.text().strip(), settlement_shown=self.settlement_shown.text().strip(),
            creator=self.creator.currentText().strip(), rebels=self.rebels.text().strip() or "slave",
            owner=self.owner.currentText().strip(),
            resources=[r.strip() for r in self.resources.text().split(",") if r.strip()],
            farming=self.farming.value())


class MainWindow(QMainWindow):
    def __init__(self, settings_path: Optional[Path] = None, plugin_dir: Optional[Path] = USER_PLUGINS):
        super().__init__()
        qtexit.at_exit()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1500, 950)
        self.settings_path = settings_path
        self.settings = self._load_settings()
        self.doc: Optional[MapDoc] = None
        self.renderer: Optional[Renderer] = None
        self.runner = Runner(self)

        self.canvas = MapCanvas()
        self.setCentralWidget(self.canvas)
        self.canvas.hovered.connect(self._hover)
        self.canvas.clicked.connect(self._clicked)
        self.tracing = TracingLayer(self.canvas)
        self.objects_layer = ObjectsLayer(self.canvas)
        self.canvas.extra_layers += [self.tracing, self.objects_layer]

        self.paint_panel = PaintPanel()
        self.canvas.tool = self.paint_panel.tool
        self.paint_panel.tool.canvas = self.canvas
        self.paint_panel.stroked.connect(self._stroked)
        self.paint_panel.painting_toggled.connect(self._painting_toggled)
        self.paint_panel.new_province_wanted.connect(self.new_province)
        self.paint_panel.save_wanted.connect(self.review_and_save)
        self.paint_panel.undo_btn.clicked.connect(self.undo)
        self.paint_panel.redo_btn.clicked.connect(self.redo)

        self.provinces = ProvincesPanel()
        self.provinces.chosen.connect(lambda n: self.select_province(n, centre=True))
        self.problems = ProblemsPanel()
        self.problems.check_wanted.connect(self.check_map)
        self.problems.fix_wanted.connect(self.fix_problems)
        self.problems.fix_all_wanted.connect(self.fix_everything)
        self.problems.jump.connect(lambda x, y: self.canvas.centre_on(x + 0.5, y + 0.5, max(self.canvas.zoom, 8)))
        self.history = HistoryPanel()
        self.history.undo_wanted.connect(self.undo_save)
        from .objects import ObjectsPanel
        self.objects_panel = ObjectsPanel()
        self.objects_panel.jump.connect(lambda x, y: self.canvas.centre_on(x + 0.5, y + 0.5, max(self.canvas.zoom, 8)))
        self.objects_panel.message.connect(lambda m: (self.statusBar().showMessage(m, 8000), self._update_actions()))
        self.objects_panel.mode_changed.connect(self._objects_mode)
        self.objects_panel.chosen.connect(self._object_selected)
        self.objects_panel.scatter_btn.clicked.connect(self.scatter)
        from .characters import CharactersPanel
        self.characters_panel = CharactersPanel()
        self.characters_panel.jump.connect(lambda x, y: self.canvas.centre_on(x + 0.5, y + 0.5, max(self.canvas.zoom, 8)))
        self.characters_panel.message.connect(lambda m: (self.statusBar().showMessage(m, 10000), self._update_actions()))
        self.characters_panel.mode_changed.connect(self._objects_mode)
        self.characters_panel.chosen.connect(self._character_selected)
        from .campaign import CampaignPanel
        self.campaign_panel = CampaignPanel()
        self.campaign_panel.message.connect(lambda m: (self.statusBar().showMessage(m, 8000), self._update_actions()))
        self.inspector = InspectorPanel()
        self.selection = SelectionPanel()
        self.inspector.applied.connect(self._inspector_applied)

        self.undo_list = UndoStepsPanel()
        self.undo_list.undo_btn.clicked.connect(self.undo)
        self.undo_list.redo_btn.clicked.connect(self.redo)
        # one tab per system, down the left; filled in by _build_systems once the actions exist
        self.systems = SystemTabs()
        dock = QDockWidget("Tools")
        dock.setObjectName("browser")
        dock.setWidget(self.systems)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        dock.setMinimumWidth(500)
        idock = QDockWidget("Selection")
        idock.setObjectName("inspector")
        iscroll = QScrollArea()
        details = QWidget()
        details_lay = QVBoxLayout(details)
        details_lay.setContentsMargins(0, 0, 0, 0)
        details_lay.addWidget(self.selection)
        details_lay.addWidget(self.inspector)
        details_lay.addStretch(1)
        self.inspector.setVisible(False)
        iscroll.setWidget(details)
        iscroll.setWidgetResizable(True)
        self.inspector_scroll = iscroll
        idock.setWidget(iscroll)
        self.addDockWidget(Qt.RightDockWidgetArea, idock)
        idock.setMinimumWidth(320)
        self.browser_dock, self.inspector_dock = dock, idock
        self.resizeDocks([dock, idock], [520, 330], Qt.Horizontal)

        self.status_tile = QLabel("")
        self.status_zoom = QLabel("")
        self.statusBar().addPermanentWidget(self.status_tile, 1)
        self.statusBar().addPermanentWidget(self.status_zoom)
        self.canvas.zoomed.connect(lambda z: self.status_zoom.setText(f"zoom {z:.2f}"))

        self._menus()
        self._build_systems()
        # plugins add their own systems after the Studio's, then the last place is restored
        self.plugin_host = PluginHost(self, plugin_dir)
        self.plugin_host.load()
        self.systems.add_system("plugins", "Plugins", PluginsPage(self.plugin_host),
                                "The plugins the Studio found and whether each loaded")
        self.selection.changed.connect(self.plugin_host.selection_changed)
        self.systems.moved.connect(self._moved)
        self.systems.show(self.settings.get("place", "paint"))
        self._update_actions()

    # -- the systems -----------------------------------------------------
    def _build_systems(self) -> None:
        """Each system gets its own tab; one with parts gets a row of tabs
        of its own. Systems that open their own window get a page of
        buttons that are the menu items themselves."""
        S = self.systems
        ed = dict(zip(("factions", "create", "interface", "units", "buildings", "traits", "ancillaries"),
                      self.edit_actions))
        gen = dict(zip(("ground", "climates", "latitude", "adjust", "scale", "picture", "rivers",
                        "box", "heights", "koppen", "osm"), self.gen_actions))

        S.add_system("paint", "Paint", scrolled(self.paint_panel),
                     "Paint the map's layers and heights; copy and paste parts of the map")

        S.add_system("provinces", "Provinces", tip="The provinces: find one, declare or delete one")
        S.add_part("provinces", "list", "List", self.provinces)
        S.add_part("provinces", "manage", "New and delete", ActionPage(
            "Declare a province everywhere the game needs it, or remove one and give its land to "
            "a neighbour. Both are one undo step.",
            [(self.act_new_prov, "Its record, names, lookup entry and a settlement in the campaign; "
                                 "then paint its tiles."),
             (self.act_del_prov, "Select it on the map or in the list first.")]))

        S.add_system("campaign", "Campaign", tip="The campaign file: settings, objects, characters, factions")
        S.add_part("campaign", "settings", "Settings", scrolled(self.campaign_panel))
        S.add_part("campaign", "objects", "Objects", self.objects_panel)
        S.add_part("campaign", "characters", "Characters", self.characters_panel)
        S.add_part("campaign", "factions", "Factions", ActionPage(
            "Factions are edited in their own window: new factions, their banners, titles, "
            "start and AI.",
            [(ed["factions"], "Create a faction or change one already in the mod."),
             (self.act_import_faction, "Bring a faction across from another mod with its files.")]))

        S.add_system("check", "Check", self.problems, "Check the map and fix what it finds (F5)")

        S.add_system("generate", "Generate", tip="Make layers from other layers, a picture or the real world")
        S.add_part("generate", "map", "From the map", ActionPage(
            "Work one layer out from the others. Each opens with a preview and is one undo step.",
            [(gen["ground"], "Ground types from height and slope."),
             (gen["climates"], "Climates from the ground types."),
             (gen["latitude"], "Climates in bands from north to south."),
             (gen["adjust"], "Lift, lower or stretch every land height."),
             (gen["scale"], "Scale land heights to a share of the range."),
             (gen["picture"], "Land, sea and heights traced from a picture."),
             (gen["rivers"], "A river network that runs down the heights.")]))
        S.add_part("generate", "world", "Real world", ActionPage(
            "Place the map on the real world, then take heights, climates and features from it.",
            [(gen["box"], "Which part of the world the map covers (it can be rotated)."),
             (gen["heights"], "Heights from real elevation data."),
             (gen["koppen"], "Climates from the Koppen-Geiger map."),
             (gen["osm"], "Rivers and other features from OpenStreetMap.")]))

        S.add_system("maptools", "Map tools", ActionPage(
            "Change the map as a whole. These write the files directly after a review.",
            [(self.act_resize, "Add or remove tiles on any side; the campaign moves with it."),
             (self.act_bundle, "Every map file in one zip, to share or keep."),
             (self.act_new_map, "A new map and campaign, from a picture or an island generator."),
             (self.act_tracing, "Show a picture over the map to paint along."),
             (self.act_trace_clear, "Take the tracing picture away.")]),
            "Resize, bundle, a new map, tracing picture")

        S.add_system("mod", "Mod data", tip="Units, buildings, traits, ancillaries, the interface, other mods")
        S.add_part("mod", "data", "Units and buildings", ActionPage(
            "The mod's own tables, edited in a window each with checks as you type.",
            [(ed["units"], "export_descr_unit.txt with its names and cards."),
             (ed["buildings"], "export_descr_buildings.txt: levels and recruitment."),
             (ed["traits"], "export_descr_character_traits.txt."),
             (ed["ancillaries"], "export_descr_ancillaries.txt."),
             (ed["create"], "A new unit, building, ancillary or trait from a template.")]))
        S.add_part("mod", "import", "From another mod", ActionPage(
            "Copy units across from another mod with everything they need.",
            [(self.act_import_units, "Units with their models, cards and text."),
             (self.act_card_folders, "Which factions' card folders each unit needs.")]))
        S.add_part("mod", "interface", "Interface", ActionPage(
            "Pictures, interface sprites, faction looks, text and how screens are laid out.",
            [(ed["interface"], "Opens the interface tools.")]))
        S.add_part("mod", "files", "Files", ActionPage(
            "What the mod names but does not have.",
            [(self.act_missing, "Every file a text file names that cannot be found.")]))

        S.add_system("run", "Run", ActionPage(
            "Start the mod with M2EX and read its log while it runs.",
            [(self.act_run, "Problems in the log are grouped, with the file and line (F9).")]),
            "Run the mod and read the log")

        S.add_system("history", "History", tip="Saves made in this mod, and this session's undo steps")
        S.add_part("history", "saves", "Saves", self.history)
        S.add_part("history", "steps", "Undo steps", self.undo_list)


    def _moved(self, place: str) -> None:
        self.settings["place"] = place

    # -- settings -------------------------------------------------------
    def _load_settings(self) -> dict:
        if self.settings_path and self.settings_path.is_file():
            try:
                return json.loads(self.settings_path.read_text(encoding="utf-8"))
            except ValueError:
                pass
        return {"recent": []}

    def _save_settings(self) -> None:
        if not self.settings_path:
            return
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(json.dumps(self.settings, indent=1), encoding="utf-8")

    def _remember(self, path: str) -> None:
        rec = [p for p in self.settings.get("recent", []) if p != path]
        self.settings["recent"] = [path] + rec[:9]
        self._save_settings()
        self._fill_recent()

    # -- menus ----------------------------------------------------------
    def _menus(self) -> None:
        mb = self.menuBar()
        f = mb.addMenu("&File")
        self.act_open = f.addAction("&Open mod...", self.open_dialog, QKeySequence.Open)
        f.addAction("&New mod folder...", self.new_mod)
        self.recent_menu = f.addMenu("Open &recent")
        self._fill_recent()
        self.act_reload = f.addAction("Re&load from disk", self.reload)
        f.addSeparator()
        self.act_save = f.addAction("Review and &save...", self.review_and_save, QKeySequence.Save)
        f.addSeparator()
        f.addAction("&Quit", self.close, QKeySequence.Quit)

        e = mb.addMenu("&Edit")
        self.act_undo = e.addAction("&Undo", self.undo, QKeySequence.Undo)
        self.act_redo = e.addAction("&Redo", self.redo, QKeySequence.Redo)

        v = mb.addMenu("&View")
        self.view_group = QActionGroup(self)
        self.view_actions = {}
        for i, code in enumerate(VIEWS):
            a = QAction(VIEW_LABELS[code], self, checkable=True)
            if i < 10:
                a.setShortcut(QKeySequence(str((i + 1) % 10)))
            a.triggered.connect(lambda _=False, c=code: self.set_view(c))
            self.view_group.addAction(a)
            v.addAction(a)
            self.view_actions[code] = a
        self.view_actions["political"].setChecked(True)
        v.addSeparator()
        self.act_borders = v.addAction("Province &borders", self._overlays)
        self.act_coast = v.addAction("&Coast", self._overlays)
        self.act_rivers = v.addAction("&Rivers and features", self._overlays)
        self.act_grid = v.addAction("&Grid (when zoomed in)", self._overlays)
        self.act_markers = v.addAction("Settlements and &ports", self._overlays)
        self.act_objects = v.addAction("Campaign &objects (resources, forts, characters)", self._overlays)
        for a, on in ((self.act_borders, True), (self.act_coast, False), (self.act_rivers, False),
                      (self.act_grid, True), (self.act_markers, True), (self.act_objects, False)):
            a.setCheckable(True)
            a.setChecked(on)
        v.addSeparator()
        self.act_tracing = v.addAction("&Tracing picture...", self.choose_tracing)
        self.act_trace_clear = v.addAction("Hide tracing picture", self.clear_tracing)
        v.addSeparator()
        v.addAction("Zoom &in", lambda: self.canvas.zoom_by(1.5), QKeySequence.ZoomIn)
        v.addAction("Zoom &out", lambda: self.canvas.zoom_by(1 / 1.5), QKeySequence.ZoomOut)
        v.addAction("&Fit the map", self.canvas.fit, QKeySequence("Ctrl+0"))

        m = mb.addMenu("&Map")
        self.act_check = m.addAction("&Check map", self.check_map, QKeySequence("F5"))
        self.act_fix = m.addAction("&Fix problems...", self.fix_menu)
        self.act_fix_all = m.addAction("Fix &everything Check map can", self.fix_everything)
        m.addSeparator()
        self.act_new_prov = m.addAction("&New province...", self.new_province)
        self.act_del_prov = m.addAction("&Delete the selected province...", self.delete_province)
        self.act_resize = m.addAction("&Resize the map...", self.resize_map)
        self.act_bundle = m.addAction("Export the map as a &bundle (zip)...", self.export_bundle)
        self.act_new_map = m.addAction("New &map and campaign...", self.new_map)
        m.addSeparator()
        self.act_scatter = m.addAction("&Scatter resources...", self.scatter)

        mm = mb.addMenu("M&od")
        self.act_import_units = mm.addAction("Import &units from another mod...", self.import_units)
        self.act_import_faction = mm.addAction("Import a &faction from another mod...", self.import_faction)
        mm.addSeparator()
        self.act_card_folders = mm.addAction("Unit &card folders...", self.card_folders)
        self.act_missing = mm.addAction("&Missing files report...", self.missing_report)
        self.act_run = mm.addAction("&Run with M2EX and read the log...", self.run_mod, QKeySequence("F9"))
        mm.addSeparator()
        self.edit_actions = [mm.addAction("&Factions: new and edit...", self.factions_editor),
                             mm.addAction("&Create a unit, building, ancillary or trait...", self.create_entry),
                             mm.addAction("&Interface: pictures, sprites, faction looks, text, screen...",
                                          self.interface)]
        for kind, label in (("units", "Edit &units..."), ("buildings", "Edit &buildings..."),
                            ("traits", "Edit &traits..."), ("ancillaries", "Edit &ancillaries...")):
            self.edit_actions.append(mm.addAction(label, lambda k=kind: self.edit_data(k)))

        gm = mb.addMenu("&Generate")
        self.gen_actions = []
        #: generators that write map_heights.tga: off on a signed-height map
        self.legacy_height_actions = []
        for code, label in (("ground", "&Ground types from heights..."),
                            ("climates", "&Climates from ground types..."),
                            ("latitude", "Climates by &latitude..."),
                            ("adjust", "&Adjust heights..."),
                            ("scale", "&Scale land heights..."),
                            ("picture", "Land and heights from a &picture..."),
                            ("rivers", "&Rivers from the heights...")):
            self.gen_actions.append(gm.addAction(label, lambda c=code: self.generate(c)))
            if code in ("adjust", "scale", "picture"):
                self.legacy_height_actions.append(self.gen_actions[-1])
        gm.addSeparator()
        self.gen_actions.append(gm.addAction("Real-world &box...", self.real_box))
        self.gen_actions.append(gm.addAction("&Heights from the real world...", self.real_heights))
        self.legacy_height_actions.append(self.gen_actions[-1])
        self.gen_actions.append(gm.addAction("Climates from the &Koppen-Geiger map...", self.real_koppen))
        self.gen_actions.append(gm.addAction("&Features from OpenStreetMap...", self.real_osm))

        h = mb.addMenu("&Help")
        h.addAction("&About", self.about)

        tb = QToolBar("Main")
        tb.setObjectName("main")
        self.addToolBar(tb)
        tb.addAction(self.act_open)
        tb.addAction(self.act_save)
        tb.addSeparator()
        tb.addAction(self.act_undo)
        tb.addAction(self.act_redo)
        tb.addSeparator()
        tb.addWidget(QLabel(" View "))
        self.view_combo = QComboBox()
        for code in VIEWS:
            self.view_combo.addItem(VIEW_LABELS[code], code)
        self.view_combo.currentIndexChanged.connect(lambda i: self.set_view(self.view_combo.itemData(i)))
        tb.addWidget(self.view_combo)
        tb.addWidget(QLabel("  Campaign "))
        self.campaign_combo = QComboBox()
        self.campaign_combo.activated.connect(self._campaign_chosen)
        tb.addWidget(self.campaign_combo)
        tb.addSeparator()
        for a in (self.act_borders, self.act_coast, self.act_rivers, self.act_grid):
            tb.addAction(a)

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        for p in self.settings.get("recent", []):
            self.recent_menu.addAction(p, lambda _=False, path=p: self.open_mod(path))
        self.recent_menu.setEnabled(bool(self.settings.get("recent")))

    def _update_actions(self) -> None:
        have = self.doc is not None
        for a in (self.act_save, self.act_reload, self.act_new_prov, self.act_check, self.act_fix, self.act_fix_all,
                  self.act_del_prov, self.act_resize, self.act_bundle, self.act_new_map, self.act_scatter,
                  self.act_import_units, self.act_import_faction, self.act_card_folders, self.act_missing, self.act_run,
                  *getattr(self, "edit_actions", []),
                  *getattr(self, "gen_actions", [])):
            a.setEnabled(have)
        signed = have and self.doc.signed_mode
        for a in getattr(self, "legacy_height_actions", []):
            a.setEnabled(have and not signed)
            tip = a.text().replace("&", "")
            a.setToolTip(tip + (" - off: this map uses signed heights (map_heights.hgt)" if signed else ""))
        self.act_undo.setEnabled(have and self.doc.can_undo())
        self.act_redo.setEnabled(have and self.doc.can_redo())
        self.undo_list.show_steps(self.doc)
        self.paint_panel.undo_btn.setEnabled(self.act_undo.isEnabled())
        self.paint_panel.redo_btn.setEnabled(self.act_redo.isEnabled())
        if have:
            u, r = self.doc.history_labels()
            self.act_undo.setText(f"&Undo {u[-1]}" if u else "&Undo")
            self.act_redo.setText(f"&Redo {r[-1]}" if r else "&Redo")
            mark = " *" if self.doc.unsaved() else ""
            self.setWindowTitle(f"{self.doc.mod.root.name}{mark} - {APP_NAME} {__version__}")

    # -- opening ----------------------------------------------------------
    def open_dialog(self) -> None:
        if not self._settle_unsaved("open another mod"):
            return
        start = self.settings.get("recent", [""])[0] if self.settings.get("recent") else ""
        path = QFileDialog.getExistingDirectory(self, "Open a mod folder (the one with data inside)", start)
        if path:
            self.open_mod(path)

    def open_mod(self, path: str, campaign: Optional[str] = None, quiet: bool = False) -> None:
        if not quiet and self.doc is not None and not self._settle_unsaved("open another mod"):
            return
        # data editors belong to the mod that was open (each asks about its own unsaved edits)
        for ed in list(getattr(self, "_editors", [])):
            if ed.isVisible() and Path(path).resolve() != ed.doc.mod.root.resolve():
                if not ed.close():
                    return
        self._editors = [e for e in getattr(self, "_editors", []) if e.isVisible()]

        view = self.view_combo.currentData() or "political"
        flags = (self.act_borders.isChecked(), self.act_coast.isChecked(), self.act_rivers.isChecked())

        def work():
            doc = MapDoc(path, campaign)
            r = Renderer(doc)
            r.view = view
            r.show_borders, r.show_coast, r.show_rivers = flags
            r.full()
            return doc, r

        self.runner.run(f"Opening {Path(path).name}...", work, self._opened)

    def _opened(self, result) -> None:
        doc, renderer = result
        if self.doc is not None:
            self.doc.listeners.clear()
        self.doc, self.renderer = doc, renderer
        doc.listeners.append(self._doc_changed)
        self.canvas.set_renderer(renderer)
        self.paint_panel.set_doc(doc)
        self.selection.set_doc(doc)
        self.provinces.set_doc(doc)
        self.inspector.set_doc(doc)
        self.inspector.setVisible(False)
        self.objects_panel.set_doc(doc)
        self.campaign_panel.set_doc(doc)
        self.characters_panel.set_doc(doc)
        self.history.show_entries(save.history(doc.mod.root))
        self.campaign_combo.blockSignals(True)
        self.campaign_combo.clear()
        for c in doc.mod.campaigns() or ["(none)"]:
            own = c != "(none)" and doc.mod.map_dir(c) != doc.mod.base
            self.campaign_combo.addItem(f"{c}  (own map)" if own else c, c)
        self.campaign_combo.setCurrentIndex(max(0, self.campaign_combo.findData(doc.campaign or "(none)")))
        self.campaign_combo.blockSignals(False)
        self._remember(str(doc.mod.root))
        self.plugin_host.doc_opened(doc)
        where = f"{doc.campaign}'s own map" if doc.own_map else "the base map"
        msg = (f"Opened {doc.mod.root.name}, {where}: {doc.width} x {doc.height} tiles, "
               f"{len(doc.provinces())} provinces")
        if doc.problems:
            msg += f"; {len(doc.problems)} layer problem(s) - see Problems"
            self.problems.add("open", [paint.Warning(p) for p in doc.problems])
        self.statusBar().showMessage(msg, 10000)
        self._update_actions()

    def _campaign_chosen(self, _i: int) -> None:
        if self.doc is None:
            return
        c = self.campaign_combo.currentData()
        if c == self.doc.campaign or c == "(none)":
            return
        if not self._settle_unsaved("switch campaign"):
            self.campaign_combo.setCurrentIndex(max(0, self.campaign_combo.findData(self.doc.campaign)))
            return
        self.open_mod(str(self.doc.mod.root), c, quiet=True)

    def reload(self) -> None:
        if self.doc and self._settle_unsaved("reload"):
            self.open_mod(str(self.doc.mod.root), self.doc.campaign, quiet=True)

    def _settle_unsaved(self, what: str) -> bool:
        """True when it's fine to drop the open document."""
        if self.doc is None or not self.doc.unsaved():
            return True
        b = QMessageBox.question(
            self, APP_NAME, f"There are unsaved changes. Save them before you {what}?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if b == QMessageBox.Cancel:
            return False
        if b == QMessageBox.Save:
            return self._save_now()
        return True

    # -- the document changed ------------------------------------------------
    def _doc_changed(self, ch: Change) -> None:
        r = self.renderer
        if r is None:
            return
        if "strat" in ch.texts:
            self.objects_panel.refresh()
            self.campaign_panel.refresh()
            self.characters_panel.refresh()
        if ch.texts & {"regions", "strat"}:
            r.refresh_political()
            if r.view == "political" or ch.markers:
                r.full()
                self.canvas.update()
            self.provinces.refresh()
            self.provinces.select(r.selected)
            if self.paint_panel.code == "regions":
                self.paint_panel.refresh_colours()
        elif ch.box is not None:
            box = r.patch(ch.box)
            self.canvas.redraw_tiles(box)
        if ch.markers:
            self.canvas.update()
        if self.inspector.name and (ch.texts or ch.markers):
            self.inspector.show_province(self.inspector.name)
            self.inspector.setVisible(self.inspector.name is not None)
        self.selection.refresh()
        self._update_actions()

    def _stroked(self, message: str, res) -> None:
        self.statusBar().showMessage(message, 8000)
        if res is not None and res.warnings:
            self.problems.add(message, res.warnings)
            self.statusBar().showMessage(f"{message}  -  {len(res.warnings)} warning(s): "
                                         f"{res.warnings[0].message}", 12000)
            self.systems.set_label("check", f"Check ({self.problems.count()})")
        self._update_actions()

    def _inspector_applied(self, name: str) -> None:
        self.statusBar().showMessage(f"{self.doc.label(name)} changed (not saved yet).", 6000)
        self._update_actions()

    # -- views ----------------------------------------------------------------
    def set_view(self, code: str) -> None:
        if self.view_combo.currentData() != code:
            self.view_combo.blockSignals(True)
            self.view_combo.setCurrentIndex(self.view_combo.findData(code))
            self.view_combo.blockSignals(False)
        self.view_actions[code].setChecked(True)
        if self.renderer:
            self.renderer.view = code
            self.renderer.full()
            self.canvas.update()
        self.selection.refresh(code)

    def _overlays(self, redraw: bool = True) -> None:
        r = self.renderer
        self.canvas.show_grid = self.act_grid.isChecked()
        self.canvas.show_markers = self.act_markers.isChecked()
        self.objects_layer.on = self.act_objects.isChecked()
        if r:
            r.show_borders = self.act_borders.isChecked()
            r.show_coast = self.act_coast.isChecked()
            r.show_rivers = self.act_rivers.isChecked()
            if redraw:
                r.full()
        self.canvas.update()

    def choose_tracing(self) -> None:
        if not self.doc:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Picture to trace over the map", "",
                                              "Pictures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff)")
        if not path:
            return
        try:
            self.tracing.load(Path(path), self.doc.width, self.doc.height)
        except Exception as exc:
            self.show_error(f"That picture can't be read: {exc}")
            return
        from PySide6.QtWidgets import QInputDialog
        v, ok = QInputDialog.getInt(self, "Tracing picture", "How solid (percent)", 50, 5, 100, 5)
        self.tracing.opacity = (v if ok else 50) / 100
        self.canvas.update()

    def clear_tracing(self) -> None:
        self.tracing.clear()
        self.canvas.update()

    # -- selection and hover -----------------------------------------------------
    def _hover(self, x: int, y: int) -> None:
        d = self.doc
        if d is None or x < 0:
            self.status_tile.setText("")
            return
        gx, gy = d.game_xy(x, y)
        r = inspection.region_at(d, x, y)
        where = d.label(r.name) if r else ("sea" if d.water[y, x] else "no province")
        if d.signed_mode:
            sh = paint.signed_height_at(d, x, y)
            hv = ("signed height unreadable" if sh is None
                  else f"signed height {sh:.3f}" + (" (water)" if sh <= 0 or d.water[y, x] else ""))
        else:
            h = paint.height_at(d, x, y)
            hv = f"height {h}" if h is not None else "water"
        v = self.renderer.view if self.renderer else ""
        extra = ""
        if v not in ("political", "regions", "heights") and d.usable(v):
            extra = "  |  %s %d %d %d" % (v.replace("_", " "), *d.colour_at(v, x, y))
        self.status_tile.setText(f"tile {x},{y}  (game {gx},{gy})  |  {where}  |  {hv}{extra}")

    def _clicked(self, x: int, y: int) -> None:
        if self.objects_panel.map_click(x, y) or self.characters_panel.map_click(x, y):
            self.inspect_tile(x, y)
            return
        self.inspect_tile(x, y)

    def _show_selection(self) -> None:
        self.inspector_dock.show()
        self.inspector_dock.raise_()
        self.inspector_scroll.verticalScrollBar().setValue(0)
        if self.selection.info:
            self.statusBar().showMessage(self.selection.info.title, 6000)

    def inspect_tile(self, x: int, y: int) -> None:
        if self.doc is None:
            return
        self.selection.show_tile(x, y, self.renderer.view)
        self._select_province(self.selection.info.province if self.selection.info else None)
        self._show_selection()

    def _object_selected(self, item) -> None:
        if self.doc is None:
            return
        self.selection.show_object(item)
        self._select_province(self.selection.info.province if self.selection.info else None)
        self._show_selection()

    def _character_selected(self, item) -> None:
        if self.doc is None:
            return
        self.selection.show_character(item)
        self._select_province(self.selection.info.province if self.selection.info else None)
        self._show_selection()

    def select_province(self, name: Optional[str], centre: bool = False) -> None:
        self._select_province(name, centre)
        self.selection.show_province(name)
        if name:
            self._show_selection()

    def _select_province(self, name: Optional[str], centre: bool = False) -> None:
        r = self.renderer
        if r is None:
            return
        name = name if name in self.doc.region_named else None
        new = None
        if name != r.selected:
            old = r.selected_box()
            r.selected = name
            new = r.selected_box()
            for box in (old, new):
                if box:
                    self.canvas.redraw_tiles(r.patch(box))
        elif centre:
            new = r.selected_box()
        self.paint_panel.selected_region = name
        self.provinces.select(name)
        self.inspector.show_province(name)
        self.inspector.setVisible(name is not None)
        if self.paint_panel.code == "regions" and name:
            self.paint_panel.select_value(name)
        if centre and new:
            x0, y0, x1, y1 = new
            span = max(x1 - x0, y1 - y0) + 8
            zoom = min(self.canvas.width(), self.canvas.height()) / span
            self.canvas.centre_on((x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2, min(zoom, 24))

    def _painting_toggled(self, on: bool) -> None:
        if not on:
            self.paint_panel.tool.cancel()
        self.canvas.setCursor(Qt.CrossCursor if on else Qt.ArrowCursor)
        self.statusBar().showMessage("Painting: left button paints, right or middle drag pans, "
                                     "Alt+click picks a colour, Esc stops." if on else
                                     "Painting off: click a province to select it.", 6000)

    # -- editing -----------------------------------------------------------------
    def undo(self) -> None:
        if self.doc and not self.doc.in_gesture:
            st = self.doc.undo()
            self.statusBar().showMessage(f"Undid {st.label}." if st else "Nothing to undo.", 4000)
            self._update_actions()

    def redo(self) -> None:
        if self.doc and not self.doc.in_gesture:
            st = self.doc.redo()
            self.statusBar().showMessage(f"Redid {st.label}." if st else "Nothing to redo.", 4000)
            self._update_actions()

    def new_province(self) -> None:
        if not self.doc:
            return
        dlg = NewProvinceDialog(self.doc, self)
        while dlg.exec() == QDialog.Accepted:
            try:
                reg = paint.new_province(self.doc, dlg.spec())
            except StudioError as exc:
                QMessageBox.warning(self, "New province", str(exc))
                continue
            self.paint_panel.set_target("regions")
            self.paint_panel.refresh_colours(keep=reg.name)
            self.select_province(reg.name)
            self.paint_panel.active.setChecked(True)
            self.systems.show("paint")
            self.paint_panel.show_section("layers")
            self.statusBar().showMessage(f"{self.doc.label(reg.name)} declared. Paint its tiles, then "
                                         f"place its settlement with Move settlement.", 10000)
            break

    # -- map menu --------------------------------------------------------------------
    def _objects_mode(self, mode: str) -> None:
        if mode:
            self.paint_panel.active.setChecked(False)
            self.act_objects.setChecked(True)
            self._overlays(redraw=False)
            self.canvas.setCursor(Qt.CrossCursor)
        else:
            self.canvas.unsetCursor()

    def delete_province(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        name = self.renderer.selected if self.renderer else None
        if not name:
            QMessageBox.information(self, "Delete province", "Select the province first (click it "
                                    "with painting off, or pick it in the Provinces list).")
            return
        from .mapmenu import DeleteProvinceDialog
        from ..edit import mapops
        dlg = DeleteProvinceDialog(self, self.doc, name)
        if dlg.exec() != QDialog.Accepted or not dlg.ok:
            return
        try:
            res = mapops.delete_province(self.doc, name, dlg.heir.currentData(), dlg.keep_port.isChecked())
        except StudioError as exc:
            QMessageBox.warning(self, "Delete province", str(exc))
            return
        self.select_province(None)
        self.renderer.full()
        self.canvas.update()
        self._stroked(f"Deleted {name}: {res.summary()}", res)

    def resize_map(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        if self.doc.unsaved():
            QMessageBox.information(self, "Resize the map", "Save or undo your changes first: "
                                    "resizing writes the map files directly.")
            return
        from .mapmenu import ResizeDialog
        from ..edit import mapops
        dlg = ResizeDialog(self, self.doc)
        if dlg.exec() != QDialog.Accepted:
            return
        doc, v = self.doc, dlg.values()
        self.runner.run("Planning the resize...", lambda: mapops.resize_plan(doc, **v), self._resize_planned)

    def _resize_planned(self, rp) -> None:
        if rp.refused:
            QMessageBox.warning(self, "Resize the map",
                                "That would cut these off the map, so nothing was changed:\n\n  "
                                + "\n  ".join(rp.refused[:30]) + ("\n  ..." if len(rp.refused) > 30 else ""))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Review the resize")
        lay = QVBoxLayout(dlg)
        lay.addWidget(SaveReview(rp.plan))
        for n in rp.notes + ([f"Look at these lines: {'; '.join(rp.left[:6])}" + (" ..." if len(rp.left) > 6 else "")] if rp.left else []):
            lab = QLabel(n)
            lab.setWordWrap(True)
            lay.addWidget(lab)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(820, 440)
        if dlg.exec() != QDialog.Accepted:
            return
        root, campaign = str(self.doc.mod.root), self.doc.campaign

        def done(entry):
            self.statusBar().showMessage(f"Saved: {entry['label']}. History can undo it.", 10000)
            self.open_mod(root, campaign, quiet=True)

        self.runner.run("Resizing...", lambda: save.apply(rp.plan), done)

    def new_map(self) -> None:
        if not self.doc:
            return
        from .newmap import NewMapDialog
        from ..edit import newmap as N, osm, realworld as RW
        dlg = NewMapDialog(self, self.doc)
        if dlg.exec() != QDialog.Accepted:
            return
        spec = dlg.spec(fetch=RW.http_fetch(self._cache_dir()),
                        ask=osm.overpass_asker(self._cache_dir().parent / "osm"))
        doc = self.doc

        def work():
            nm = N.build(doc, spec)
            return N.plan(doc, nm)

        def built(result):
            plan, notes, warnings = result
            self.review_plan(plan, notes, warnings, f"New campaign {spec.campaign}", reopen=True,
                             open_campaign=spec.campaign)

        self.runner.run("Making the map...", work, built)

    def review_plan(self, plan, notes=(), warnings=(), title: str = "Review", reopen: bool = False,
                    open_campaign: Optional[str] = None, open_root=None, on_done=None) -> None:
        """Show a planned save with its notes, and apply it if accepted."""
        if plan.empty():
            QMessageBox.information(self, title, "Nothing to write:\n\n" + "\n".join(list(notes) + list(warnings)))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        lay = QVBoxLayout(dlg)
        lay.addWidget(SaveReview(plan))
        for n in list(notes)[:40]:
            lab = QLabel(n)
            lab.setWordWrap(True)
            lay.addWidget(lab)
        for w in list(warnings)[:40]:
            lab = QLabel(f"<b>Note:</b> {w}")
            lab.setWordWrap(True)
            lay.addWidget(lab)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(860, 520)
        if dlg.exec() != QDialog.Accepted:
            return
        if open_root:
            root, campaign = str(open_root), open_campaign
        else:
            root, campaign = str(self.doc.mod.root), open_campaign or self.doc.campaign

        def done(entry):
            if self.doc is not None and Path(root) == self.doc.mod.root:
                self.history.show_entries(save.history(Path(root)))
                self.doc._moddata = None          # the checks read the mod's files afresh
            if on_done is not None:
                on_done(entry)
            self.statusBar().showMessage(f"Saved: {entry['label']}. History can undo it.", 10000)
            if reopen:
                self.open_mod(root, campaign, quiet=True)

        self.runner.run("Writing...", lambda: save.apply(plan), done)

    def import_units(self) -> None:
        if not self.doc:
            return
        from .importer import UnitImportDialog, pick_mod
        src = pick_mod(self, self.settings.get("import_from", ""))
        if not src:
            return
        self.settings["import_from"] = src
        self._save_settings()
        try:
            dlg = UnitImportDialog(self, self.doc, src)
        except StudioError as exc:
            QMessageBox.warning(self, "Import units", str(exc))
            return
        if dlg.exec() != QDialog.Accepted:
            return
        job = dlg.job()
        if job is None:
            return
        self.runner.run("Planning the import...", job,
                        lambda ip: self.review_plan(ip.plan, ip.notes, ip.warnings, "Import units"))

    def import_faction(self) -> None:
        if not self.doc:
            return
        from .importer import FactionImportDialog, pick_mod
        src = pick_mod(self, self.settings.get("import_from", ""))
        if not src:
            return
        self.settings["import_from"] = src
        self._save_settings()
        try:
            dlg = FactionImportDialog(self, self.doc, src)
        except StudioError as exc:
            QMessageBox.warning(self, "Import a faction", str(exc))
            return
        if dlg.exec() != QDialog.Accepted:
            return
        self.runner.run("Planning the import...", dlg.job(),
                        lambda ip: self.review_plan(ip.plan, ip.notes, ip.warnings, "Import a faction"))

    def new_mod(self) -> None:
        from .newmod import NewModDialog
        from ..edit import newmod
        start = ""
        if self.doc is not None and self.doc.mod.root.parent.name.lower() == "mods":
            start = str(self.doc.mod.root.parent)
        dlg = NewModDialog(self, self.settings.get("new_mod_parent", start))
        if dlg.exec() != QDialog.Accepted:
            return
        spec = dlg.spec()
        self.settings["new_mod_parent"] = str(spec.parent)
        self._save_settings()
        try:
            np_ = newmod.plan(spec)
        except StudioError as exc:
            QMessageBox.warning(self, "New mod folder", str(exc))
            return
        if self.doc is not None and spec.starter_map and not self._settle_unsaved("open the new mod"):
            return
        self.review_plan(np_.plan, np_.notes, np_.warnings, f"New mod {spec.name}",
                         reopen=spec.starter_map, open_root=np_.root)

    def card_folders(self) -> None:
        if not self.doc:
            return
        from .importer import CardFoldersDialog
        from ..edit import modimport
        dlg = CardFoldersDialog(self, self.doc)
        if dlg.exec() != QDialog.Accepted:
            return
        doc, pairs, fill = self.doc, dlg.pairs(), dlg.fill.isChecked()
        self.runner.run("Planning the copies...", lambda: modimport.plan_card_folders(doc, pairs, fill),
                        lambda ip: self.review_plan(ip.plan, ip.notes, ip.warnings, "Unit card folders"))

    def interface(self) -> None:
        if not self.doc:
            return
        from .uitools import InterfaceDialog
        dlg = InterfaceDialog(self, self.doc)
        self._editors = [e for e in getattr(self, "_editors", []) if e.isVisible()] + [dlg]
        dlg.show()

    def run_mod(self) -> None:
        if not self.doc:
            return
        from .gamerun import RunDialog
        dlg = RunDialog(self, self.doc)
        self._editors = [e for e in getattr(self, "_editors", []) if e.isVisible()] + [dlg]
        dlg.show()

    def factions_editor(self) -> None:
        if not self.doc:
            return
        from .factions import FactionsDialog
        try:
            dlg = FactionsDialog(self, self.doc)
        except StudioError as exc:
            QMessageBox.warning(self, "Factions", str(exc))
            return
        self._editors = [e for e in getattr(self, "_editors", []) if e.isVisible()] + [dlg]
        dlg.show()

    def create_entry(self) -> None:
        if not self.doc:
            return
        from .create import CreateDialog
        try:
            dlg = CreateDialog(self, self.doc)
        except StudioError as exc:
            QMessageBox.warning(self, "Create", str(exc))
            return
        dlg.exec()

    def edit_data(self, kind: str) -> None:
        if not self.doc:
            return
        from .dataedit import DataEditor
        try:
            dlg = DataEditor(self, self.doc, kind)
        except StudioError as exc:
            QMessageBox.warning(self, "Edit", str(exc))
            return
        self._editors = [e for e in getattr(self, "_editors", []) if e.isVisible()] + [dlg]
        dlg.show()

    def missing_report(self) -> None:
        if not self.doc:
            return
        from ..check import rules  # noqa: F401  (loads the rule modules in the order they need)
        from ..check.modrules import missing_files_report
        from ..game.moddata import ModData
        folder = self.doc.mod.root / ".twex"
        path, _ = QFileDialog.getSaveFileName(self, "Save the missing files report",
                                              str(folder / "missing-files.txt"), "Text (*.txt)")
        if not path:
            return
        data_dir = self.doc.mod.data

        def work():
            text = missing_files_report(ModData(data_dir))
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(text, encoding="utf-8")
            return text

        def done(text):
            QMessageBox.information(self, "Missing files report",
                                    "\n".join(text.splitlines()[:12]) + f"\n\nThe whole list is in {path}.")

        self.runner.run("Looking for every named file...", work, done)

    def export_bundle(self) -> None:
        if not self.doc:
            return
        if self.doc.unsaved():
            QMessageBox.information(self, "Map bundle", "The bundle holds the files as they are on disk; "
                                    "your unsaved changes won't be in it.")
        path, _ = QFileDialog.getSaveFileName(self, "Save the map bundle",
                                              str(self.doc.mod.root / f"{self.doc.mod.root.name}_map.zip"),
                                              "Zip files (*.zip)")
        if not path:
            return
        from ..edit import mapops
        doc = self.doc
        self.runner.run("Writing the bundle...", lambda: mapops.bundle(doc, Path(path)),
                        lambda n: self.statusBar().showMessage(f"Wrote {n} files to {path}.", 10000))

    def scatter(self) -> None:
        if not self.doc or not self.doc.strat:
            return
        from .objects import ScatterDialog
        from ..edit import objects as O
        dlg = ScatterDialog(self, self.doc, self.renderer.selected if self.renderer else None)
        if dlg.exec() != QDialog.Accepted:
            return
        job = dlg.job()
        if job is None:
            return

        def done(res):
            try:
                msg = O.scatter_apply(self.doc, res)
            except StudioError as exc:
                QMessageBox.warning(self, "Scatter resources", str(exc))
                return
            self.act_objects.setChecked(True)
            self._overlays()
            self.objects_panel.refresh()
            self.statusBar().showMessage(msg, 10000)
            self._update_actions()

        self.runner.run("Finding places...", job, done)

    # -- generating ------------------------------------------------------------------
    def generate(self, code: str) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        from .generators import DIALOGS
        cls, layer = DIALOGS[code]
        if code in ("climates", "latitude") and not any(c.rgb for c in self.doc.climates):
            QMessageBox.information(self, "Climates", "This mod's descr_climates.txt declares no "
                                    "climate colours, so there is nothing to paint climates with.")
            return
        dlg = cls(self, self.doc)
        if dlg.exec() != QDialog.Accepted:
            return
        job = dlg.job()
        if job is None:
            return
        self.runner.run("Generating...", job, lambda res: self._generated(res, layer))

    def _generated(self, res, layer: str) -> None:
        from ..edit import generate as G
        try:
            n = G.apply(self.doc, res)
        except StudioError as exc:
            QMessageBox.warning(self, "Generate", str(exc))
            return
        self.set_view(layer)
        text = "\n".join(res.notes + [f"Warning: {w}" for w in res.warnings])
        self.statusBar().showMessage(f"{res.label}: {n:,} pixels changed (Undo takes it back).", 12000)
        if res.warnings:
            QMessageBox.information(self, res.label, text)
        self._update_actions()

    # -- the real world ----------------------------------------------------------------
    def _cache_dir(self) -> Path:
        base = self.settings_path.parent if self.settings_path else config_dir()
        return base / "cache" / "terrarium"

    def real_box(self):
        if not self.doc:
            return None
        from .generators import BoxDialog
        from ..edit import realworld as RW
        dlg = BoxDialog(self, self.doc)
        if dlg.exec() != QDialog.Accepted:
            return None
        try:
            RW.save_box(self.doc, dlg.box())
        except StudioError as exc:
            QMessageBox.warning(self, "Real-world box", str(exc))
            return None
        self.statusBar().showMessage("Real-world box saved in the mod.", 6000)
        return dlg.box()

    def _box_or_ask(self):
        from ..edit import realworld as RW
        box, _ = RW.load_box(self.doc)
        if box is None:
            QMessageBox.information(self, "Real world", "Set where the map lies on Earth first.")
            box = self.real_box()
        return box

    def real_heights(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        box = self._box_or_ask()
        if box is None:
            return
        from .generators import RealHeightsDialog
        dlg = RealHeightsDialog(self, self.doc, box)
        if dlg.exec() != QDialog.Accepted:
            return
        self.runner.run("Downloading elevation and working out heights...", dlg.job(self._cache_dir()),
                        lambda res: self._generated(res, "heights"))

    def real_osm(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        box = self._box_or_ask()
        if box is None:
            return
        from .generators import OsmDialog
        dlg = OsmDialog(self, self.doc, box)
        if dlg.exec() != QDialog.Accepted:
            return
        job = dlg.job(self._cache_dir().parent / "osm")
        if job is None:
            return
        layer = "features" if (dlg.rivers.isChecked() or dlg.cliffs.isChecked() or dlg.volcanoes.isChecked()) \
            else "ground_types"
        self.runner.run("Asking OpenStreetMap...", job, lambda res: self._generated(res, layer))

    def real_koppen(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        if not any(c.rgb for c in self.doc.climates):
            QMessageBox.information(self, "Koppen-Geiger", "This mod's descr_climates.txt declares no "
                                    "climate colours, so there is nothing to paint climates with.")
            return
        box = self._box_or_ask()
        if box is None:
            return
        from .generators import KoppenDialog
        dlg = KoppenDialog(self, self.doc, box, self.settings.get("koppen_file", ""),
                           self.settings.get("koppen_mapping", {}))
        if dlg.exec() != QDialog.Accepted:
            return
        job = dlg.job()
        if job is None:
            return
        self.settings["koppen_file"] = dlg.path.text().strip()
        self.settings["koppen_mapping"] = dlg.mapping()
        self._save_settings()
        self.runner.run("Reading the Koppen-Geiger map...", job, lambda res: self._generated(res, "climates"))

    # -- checking ------------------------------------------------------------------
    def check_map(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        doc = self.doc
        self.runner.run("Checking the map...", lambda: rules.run(doc), self._checked)

    def _checked(self, report) -> None:
        self.last_report = report
        self.problems.show_report(report, rules, fixes, self.doc)
        self.systems.show("check")
        self.statusBar().showMessage(f"Check map: {report.summary()}.", 10000)

    def fix_menu(self) -> None:
        if not self.doc:
            return
        from PySide6.QtWidgets import QInputDialog
        doc = self.doc
        counts = [(c, f, f.count(doc)) for c, f in fixes.FIXES.items()]
        offer = [(c, f, n) for c, f, n in counts if n]
        if not offer:
            QMessageBox.information(self, "Fix problems", "None of the automatic fixes has anything to do.")
            return
        labels = [f"{f.label} ({n})" for _, f, n in offer]
        got, ok = QInputDialog.getItem(self, "Fix problems", "Fix which?", labels, 0, False)
        if ok:
            self.fix_problems(offer[labels.index(got)][0])

    def fix_everything(self, ask: bool = True) -> None:
        if not self.doc:
            return
        offer = [(f, f.count(self.doc)) for f in fixes.FIXES.values()]
        offer = [(f, n) for f, n in offer if n]
        if not offer:
            QMessageBox.information(self, "Fix everything", "None of the automatic fixes has anything to do.")
            return
        if ask:
            listed = "\n".join(f"- {f.label} ({n:,})" for f, n in offer)
            b = QMessageBox.question(self, "Fix everything", f"These fixes have something to do:\n{listed}\n\n"
                                     "They run as one undo step, saved with Review and save.",
                                     QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Ok)
            if b != QMessageBox.Ok:
                return
        try:
            msg = fixes.apply(self.doc, fixes.ALL)
        except StudioError as exc:
            QMessageBox.warning(self, "Fix everything", str(exc))
            return
        self.statusBar().showMessage(msg.splitlines()[0], 10000)
        self._update_actions()
        self.check_map()

    def fix_problems(self, code: str) -> None:
        if not self.doc:
            return
        fx = fixes.FIXES[code]
        n = fx.count(self.doc)
        if not n:
            QMessageBox.information(self, fx.label, "Nothing to fix now.")
            return
        b = QMessageBox.question(self, fx.label, f"{n:,} found. {fx.explain}\n\nIt is one undo step, "
                                 f"saved with Review and save.", QMessageBox.Ok | QMessageBox.Cancel,
                                 QMessageBox.Ok)
        if b != QMessageBox.Ok:
            return
        try:
            msg = fixes.apply(self.doc, code)
        except StudioError as exc:
            QMessageBox.warning(self, fx.label, str(exc))
            return
        self.statusBar().showMessage(msg, 10000)
        self._update_actions()
        self.check_map()

    # -- saving ------------------------------------------------------------------
    def review_and_save(self) -> None:
        if not self.doc or self.doc.in_gesture:
            return
        doc = self.doc
        self.runner.run("Working out what to save...", lambda: save.plan(doc, "save"), self._review)

    def _review(self, plan) -> None:
        if plan.empty():
            QMessageBox.information(self, "Save", "Nothing to save: the files on disk already match.")
            self.doc.mark_saved()
            self._update_actions()
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Review and save")
        lay = QVBoxLayout(dlg)
        lay.addWidget(SaveReview(plan))
        form = QFormLayout()
        label = QLineEdit(self._default_label())
        form.addRow("Describe this save", label)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(820, 420)
        if dlg.exec() != QDialog.Accepted:
            return
        plan.label = label.text().strip() or "save"
        doc = self.doc
        self.runner.run("Saving...", lambda: save.apply_checked(doc, plan), lambda e: self._saved(e, doc))

    def _default_label(self) -> str:
        u, _ = self.doc.history_labels()
        if not u:
            return "save"
        last = list(dict.fromkeys(reversed(u)))[:3]
        return "; ".join(last) + (" and more" if len(set(u)) > 3 else "")

    def _saved(self, entry, doc) -> None:
        doc.mark_saved()
        self.history.show_entries(save.history(doc.mod.root))
        extra = ""
        if entry.get("signed_check"):
            extra = "; signed heights checked on disk" if entry["signed_check"]["ok"] else ""
        self.statusBar().showMessage(f"Saved: {entry['label']} ({len(entry['files'])} files){extra}.", 8000)
        failure = save.signed_failure(entry)
        if failure:
            self.show_error(failure)
        self.plugin_host.saved(entry)
        self._update_actions()

    def _save_now(self) -> bool:
        """Save without the review (when closing). False if it failed."""
        try:
            e = save.save(self.doc, "save before closing")
        except Exception as exc:
            self.show_error(f"Saving failed: {exc}")
            return False
        if e:
            self.history.show_entries(save.history(self.doc.mod.root))
        return True

    def undo_save(self, entry_id: str) -> None:
        if not self.doc:
            return
        root = self.doc.mod.root
        if self.doc.unsaved():
            b = QMessageBox.question(self, "Undo a save",
                                     "Undoing a save reopens the mod from disk, and the changes you "
                                     "haven't saved will be lost. Go on?",
                                     QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if b != QMessageBox.Yes:
                return
        conflicts = save.undo_conflicts(root, entry_id)
        if conflicts:
            b = QMessageBox.warning(
                self, "Undo a save",
                "These files have changed since that save (a later save, the game, or another "
                "tool):\n\n  " + "\n  ".join(conflicts) +
                "\n\nUndoing puts the older copies over them. Undo later saves first to avoid "
                "this. Undo anyway?", QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if b != QMessageBox.Yes:
                return
        campaign = self.doc.campaign

        def done(entry):
            self.statusBar().showMessage(f"Undone: {entry['label']}.", 8000)
            self.open_mod(str(root), campaign, quiet=True)

        self.runner.run("Undoing the save...", lambda: save.undo_save(root, entry_id), done)

    # -- keys, closing, errors ------------------------------------------------------
    def keyPressEvent(self, ev) -> None:
        tool = self.paint_panel.tool
        painting = self.paint_panel.active.isChecked()
        k = ev.key()
        if k == Qt.Key_Escape:
            if not tool.cancel() and painting:
                self.paint_panel.active.setChecked(False)
            return
        if painting and k in (Qt.Key_Return, Qt.Key_Enter) and tool.name == "polygon":
            tool.close_polygon()
            return
        if painting and k == Qt.Key_BracketLeft:
            self.paint_panel.change_size(-2)
            return
        if painting and k == Qt.Key_BracketRight:
            self.paint_panel.change_size(2)
            return
        if painting and not ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            from .painting import TOOLS
            for code, _label, key in TOOLS:
                if ev.text().upper() == key:
                    self.paint_panel.set_tool(code)
                    return
        super().keyPressEvent(ev)

    def closeEvent(self, ev) -> None:
        if self.runner.busy:
            ev.ignore()
            return
        if not self._settle_unsaved("close"):
            ev.ignore()
            return
        self._save_settings()                  # remembers which tab was open
        ev.accept()

    def show_error(self, message: str, details: str = "") -> None:
        box = QMessageBox(QMessageBox.Warning, APP_NAME, message, QMessageBox.Ok, self)
        if details and not isinstance(details, str):
            details = str(details)
        if details and "StudioError" not in details:
            box.setDetailedText(details)
        box.exec()

    def about(self) -> None:
        QMessageBox.about(self, APP_NAME,
                          f"<b>{APP_NAME} {__version__}</b><br>An editor for Medieval II: Total War "
                          f"campaign maps on M2EX.<br><br>Python {sys.version.split()[0]}, "
                          f"Qt {__import__('PySide6').__version__}.")
