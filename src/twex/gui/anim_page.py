"""The "Animations" page of the window: battle animations.

It reaches the same functions as `twex anim ...` and the twex_anim_* MCP
tools (twex.anim.api through twex.actions). Results pane, preview of a save
plan and save are the main window's own; this mixin only adds the page.

  * Skeletons: which route the game takes (the packs or descr_skeleton.txt
    as text), every skeleton type with where it comes from and the models
    using it, one type as the engine reads it, and the animation checks.
  * Clips: a .cas file's keys, length, bones and problems, a stick-figure
    preview with a frame slider and Play, and changes (speed, length, trim,
    reverse, odd key count, loop, graft, join) planned to the same or a new
    file.
  * Skeleton files: edits to descr_skeleton.txt, descr_skeleton_ex.txt and
    descr_engine_skeleton.txt as operations, and the option-order fix.
  * Packs: list pack.idx / skeletons.idx, unpack clips back to .cas, build
    the mod's own clip pack.
  * Scripted (M2EX): animations.register definitions, checked and written.
  * 1.1: the clip on a unit's model (.mesh) or a campaign model (.cas);
    Campaign map (descr_model_strat.txt characters and their map slots);
    Skeleton pack (write skeletons.dat - untested - verify and read it);
    Blender (the add-on, a clip out, a clip back).

Written for this project.
"""
from __future__ import annotations

import json
import math
from typing import List, Optional

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QSlider, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from .. import actions

SKEL_FILES = ["descr_skeleton.txt", "descr_skeleton_ex.txt", "descr_engine_skeleton.txt"]
VIEWS = {"Front (x, y)": (0, 1), "Side (z, y)": (2, 1), "Top (x, z)": (0, 2)}


class SkeletonView(QWidget):
    """A clip's bones as lines from each bone to its parent, at one frame."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 320)
        self.anim = None
        self.frame = 0.0
        self.axes = (0, 1)
        self.nodes: List[dict] = []
        self._extent = None
        self.model = None             # ("mesh", MeshList, bones, inverse) or ("cas", CasAnim)
        self.model_verts: list = []
        self.model_tris: list = []

    def set_anim(self, anim) -> None:
        self.anim = anim
        self._extent = None
        self.set_frame(0)

    def set_model(self, model) -> None:
        self.model = model
        self._extent = None
        self.set_frame(self.frame)

    def set_frame(self, frame: float) -> None:
        from ..anim import cas
        self.frame = frame
        self.nodes = cas.pose(self.anim, frame) if self.anim is not None else []
        self.model_verts, self.model_tris = [], []
        if self.model is not None and self.anim is not None:
            try:
                self.model_verts, self.model_tris = self._posed_model(frame)
            except Exception:          # a model that doesn't fit the clip: show the bones alone
                self.model_verts, self.model_tris = [], []
        if self._extent is None and self.anim is not None:
            pts = []
            for f in range(0, max(self.anim.num_keys, 1), max(1, self.anim.num_keys // 8)):
                pts += [n["position"] for n in cas.pose(self.anim, f)[1:]]
            pts += list(self.model_verts)
            self._extent = pts
        self.update()

    def _posed_model(self, frame: float):
        from ..anim import api_more, casgeo
        if self.model[0] == "mesh":
            _k, ml, bones, inv = self.model
            return api_more.pose_model(ml, self.anim, frame, bones, inv)
        return casgeo.posed(self.model[1], frame, clip=self.anim)

    def set_view(self, axes) -> None:
        self.axes = axes
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), self.palette().base())
        if not self.nodes or len(self.nodes) < 2:
            p.drawText(self.rect(), Qt.AlignCenter, "Open a .cas clip to see its bones")
            return
        a, b = self.axes
        pts = self._extent or [n["position"] for n in self.nodes[1:]]
        xs, ys = [q[a] for q in pts], [q[b] for q in pts]
        lo_x, hi_x, lo_y, hi_y = min(xs), max(xs), min(ys), max(ys)
        span = max(hi_x - lo_x, hi_y - lo_y, 1e-3)
        w, h = self.width(), self.height()
        s = 0.85 * min(w, h) / span
        cx, cy = (lo_x + hi_x) / 2, (lo_y + hi_y) / 2

        def to(v):
            return QPointF(w / 2 + (v[a] - cx) * s, h / 2 - (v[b] - cy) * s)
        if self.model_tris:
            depth = 3 - a - b
            sign = -1 if (a, b) == (2, 1) else 1
            mv = self.model_verts
            order = sorted(self.model_tris, key=lambda t: sign * sum(mv[i][depth] for i in t if i < len(mv)))
            p.setPen(QPen(QColor(90, 90, 100), 0.6))
            p.setBrush(QColor(170, 175, 185, 200))
            for t in order:
                if max(t) < len(mv):
                    p.drawPolygon(QPolygonF([to(mv[i]) for i in t]))
            p.setBrush(Qt.NoBrush)
        pen = QPen(self.palette().text().color(), 2)
        p.setPen(pen)
        for n in self.nodes[1:]:
            par = n["parent"]
            if par >= 1:
                p.drawLine(to(self.nodes[par]["position"]), to(n["position"]))
        p.setPen(QPen(QColor(200, 80, 40), 5))
        for n in self.nodes[1:]:
            p.drawPoint(to(n["position"]))
        p.setPen(self.palette().text().color())
        p.drawText(8, 16, f"frame {self.frame:.0f} of {self.anim.num_keys - 1}")


class AnimPages:
    """Mixed into MainWindow."""

    def _anim_tab(self) -> QWidget:
        tabs = QTabWidget()
        tabs.addTab(self._anim_skeletons(), "Skeletons")
        tabs.addTab(self._anim_clips(), "Clips (.cas)")
        tabs.addTab(self._anim_files(), "Skeleton files")
        tabs.addTab(self._anim_packs(), "Packs")
        tabs.addTab(self._anim_scripted(), "Scripted (M2EX)")
        tabs.addTab(self._anim_strat(), "Campaign map")
        tabs.addTab(self._anim_skelpack(), "Skeleton pack")
        tabs.addTab(self._anim_blender(), "Blender")
        self.anim_tabs = tabs
        return tabs

    def _anim_args(self) -> dict:
        a = self.args(False)
        return a

    # -- skeletons -----------------------------------------------------------------------
    def _anim_skeletons(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.an_query = QLineEdit()
        self.an_query.setPlaceholderText("part of a skeleton type")
        self.an_type = QLineEdit()
        self.an_type.setPlaceholderText("skeleton type, e.g. MTW2_Spearman")
        self.an_find = QLineEdit()
        self.an_find.setPlaceholderText("part of a .cas path")
        self.an_table = QTableWidget(0, 6)
        self.an_table.setHorizontalHeaderLabels(["Type", "From", "Parent", "Scale", "Anim lines", "Models"])
        self.an_table.horizontalHeader().setStretchLastSection(True)
        self.an_table.setMinimumHeight(260)
        self.an_table.cellDoubleClicked.connect(self._an_pick_type)
        look = _box("Battle animations",
                    _note("The game reads its animations from the packs in data/animations or, when no skeletons "
                          "pack fits, from descr_skeleton.txt as text: never both. M2EX and REX add "
                          "descr_skeleton_ex.txt on top. One bad line in descr_skeleton.txt can stop the whole "
                          "file, and every unit then stands still; Check animations lists what the engine would "
                          "drop or ignore. Give the base game folder (top row) so the game's packs are seen."),
                    _row(self._button("Overview", self.do_anim_overview),
                         self._button("Check animations", self.do_anim_check), stretch=False),
                    _row("Types", self.an_query, self._button("List", self.do_anim_types), stretch=False),
                    self.an_table,
                    _row("Type", self.an_type, self._button("Show", self.do_anim_type), stretch=False),
                    _row("Who plays", self.an_find, self._button("Find", self.do_anim_find), stretch=False),
                    _row(self._button("Slot words the engine knows", self.do_anim_slots,
                                      "the second word of an anim line; an unknown one stops descr_skeleton.txt"),
                         stretch=False))
        return _scroll(look)

    def do_anim_slots(self):
        def build():
            g = self.game.currentText()
            g = "rex" if g == "rex" else "m2ex"
            return lambda: actions.anim_slots(g, self.an_query.text().strip())
        return self.act(build)

    def do_anim_overview(self):
        return self.act(lambda: (lambda a=self._anim_args(): actions.anim_overview(**a)))

    def do_anim_check(self):
        def build():
            a = self.args(True)
            return lambda: actions.check(only=["anim"], **a)
        return self.act(build)

    def do_anim_types(self):
        def build():
            a, q = self._anim_args(), self.an_query.text().strip()
            return lambda: actions.anim_types(query=q, **a)
        return self.act(build, self._an_fill_types)

    def _an_fill_types(self, data) -> None:
        if not isinstance(data, dict):
            return
        self.an_table.setRowCount(0)
        for r in data.get("types", []):
            i = self.an_table.rowCount()
            self.an_table.insertRow(i)
            for j, k in enumerate(("type", "from", "parent", "scale", "anim_lines", "models")):
                v = r.get(k)
                it = QTableWidgetItem("" if v is None else str(v))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.an_table.setItem(i, j, it)
        self.an_table.resizeColumnsToContents()

    def _an_pick_type(self, row: int, _col: int) -> None:
        it = self.an_table.item(row, 0)
        if it:
            self.an_type.setText(it.text())
            self.do_anim_type()

    def do_anim_type(self):
        def build():
            a, n = self._anim_args(), self.an_type.text().strip()
            if not n:
                raise ValueError("Name a skeleton type (double-click one in the list).")
            return lambda: actions.anim_type(name=n, **a)
        return self.act(build)

    def do_anim_find(self):
        def build():
            a, q = self._anim_args(), self.an_find.text().strip()
            if not q:
                raise ValueError("Type part of a .cas path.")
            return lambda: actions.anim_find(cas=q, **a)
        return self.act(build)

    # -- clips ---------------------------------------------------------------------------
    def _anim_clips(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.an_cas = PathField("file", "a .cas clip", "Animation (*.cas *.CAS);;All files (*)")
        self.an_out = PathField("save", "optional: write the change to this file instead", "Animation (*.cas)")
        self.an_other = PathField("file", "another clip, to compare bones", "Animation (*.cas *.CAS);;All files (*)")
        self.an_view = SkeletonView()
        self.an_slider = QSlider(Qt.Horizontal)
        self.an_slider.valueChanged.connect(lambda v: self.an_view.set_frame(v))
        self.an_viewpick = QComboBox()
        self.an_viewpick.addItems(list(VIEWS))
        self.an_viewpick.currentTextChanged.connect(lambda t: self.an_view.set_view(VIEWS[t]))
        self.an_timer = QTimer(self)
        self.an_timer.setInterval(50)          # the engine's 20 frames a second
        self.an_timer.timeout.connect(self._an_tick)
        self.an_play = QPushButton("Play")
        self.an_play.clicked.connect(self._an_toggle)
        self.an_speed = QDoubleSpinBox()
        self.an_speed.setRange(0.1, 10)
        self.an_speed.setSingleStep(0.1)
        self.an_speed.setValue(1.0)
        self.an_seconds = QDoubleSpinBox()
        self.an_seconds.setRange(0.05, 60)
        self.an_seconds.setDecimals(2)
        self.an_first = QSpinBox()
        self.an_first.setRange(-9999, 9999)
        self.an_last = QSpinBox()
        self.an_last.setRange(-9999, 9999)
        self.an_last.setValue(-1)
        self.an_ops = QPlainTextEdit()
        self.an_ops.setPlaceholderText('[{"op": "graft", "from": "C:/.../other.cas", "bone": "bone_rclavicle"}]')
        self.an_ops.setMaximumHeight(80)
        self.an_model = PathField("file", "a unit model (.mesh) or a campaign model (.cas)",
                                  "Models (*.mesh *.cas);;All files (*)")
        self.an_model_type = QLineEdit()
        self.an_model_type.setPlaceholderText("its skeleton type (for the bind pose)")
        look = _box("A clip",
                    _note("Battle clips play at 20 frames a second, two frames at a time, so the key count should "
                          "be odd; every clip of a skeleton type needs the same bones. Changes are planned first "
                          "and saved with a backup."),
                    _row("Clip", self.an_cas, self._button("Open", self.do_anim_cas), stretch=False),
                    _row("Compare with", self.an_other, self._button("Compare", self.do_anim_compare), stretch=False),
                    _row("Model", self.an_model, self.an_model_type,
                         self._button("Show on it", self.do_anim_model, "skin the model on this clip"),
                         self._button("Hide", self._an_hide_model), stretch=False),
                    _row(self._button("Models wearing the type", self.do_anim_models,
                                      "battle models (and their .mesh files) that use the skeleton type"),
                         stretch=False),
                    _row("View", self.an_viewpick, self.an_play, self.an_slider),
                    self.an_view)
        edits = _box("Change it",
                     _row("Speed x", self.an_speed, self._button("Preview", lambda: self._an_edit(
                         [{"op": "speed", "factor": self.an_speed.value()}])),
                          "Length (s)", self.an_seconds, self._button("Preview", lambda: self._an_edit(
                              [{"op": "duration", "seconds": self.an_seconds.value()}])), stretch=False),
                     _row("Keep keys", self.an_first, "to", self.an_last, self._button("Preview", lambda: self._an_edit(
                         [{"op": "trim", "first": self.an_first.value(), "last": self.an_last.value()}])),
                          stretch=False),
                     _row(self._button("Odd key count", lambda: self._an_edit([{"op": "make_odd"}])),
                          self._button("Close the loop", lambda: self._an_edit([{"op": "close_loop"}])),
                          self._button("Reverse", lambda: self._an_edit([{"op": "reverse"}])),
                          self._button("Rewrite times", lambda: self._an_edit([{"op": "times"}])), stretch=False),
                     _note("Other changes (scale, travel, graft, join, normalise) as operations, see docs/ANIMATION.md:"),
                     self.an_ops,
                     _row(self._button("Preview the operations", self._an_edit_ops), stretch=False),
                     _row("Write to", self.an_out, stretch=False))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(look)
        lay.addWidget(edits)
        return _scroll(w)

    def do_anim_cas(self):
        def build():
            p = self.an_cas.text().strip()
            if not p:
                raise ValueError("Choose a .cas file.")
            return lambda: actions.anim_cas_info(p, bones=True)
        return self.act(build, self._an_load_view)

    def do_anim_compare(self):
        def build():
            a, b = self.an_cas.text().strip(), self.an_other.text().strip()
            if not a or not b:
                raise ValueError("Choose two .cas files.")
            return lambda: actions.anim_cas_compare(a, b)
        return self.act(build)

    def _an_load_view(self, data) -> None:
        from ..anim import cas
        try:
            a = cas.read(self.an_cas.text().strip())
        except Exception:
            return
        self.an_view.set_anim(a)
        self.an_slider.setRange(0, max(a.num_keys - 1, 0))
        self.an_slider.setValue(0)
        self.an_seconds.setValue(max(a.length_seconds, 0.05))

    def _an_toggle(self) -> None:
        if self.an_timer.isActive():
            self.an_timer.stop()
            self.an_play.setText("Play")
        elif self.an_view.anim is not None:
            self.an_timer.start()
            self.an_play.setText("Stop")

    def _an_tick(self) -> None:
        n = self.an_slider.maximum()
        self.an_slider.setValue(0 if self.an_slider.value() >= n else self.an_slider.value() + 1)

    def _an_edit(self, ops) -> None:
        def build():
            p = self.an_cas.text().strip()
            if not p:
                raise ValueError("Choose a .cas file.")
            out = self.an_out.text().strip() or None
            return (lambda: actions.anim_cas_edit(p, ops, out, do_save=False),
                    lambda: actions.anim_cas_edit(p, ops, out, do_save=True))
        self.act(build)

    def _an_edit_ops(self) -> None:
        try:
            ops = json.loads(self.an_ops.toPlainText() or "[]")
        except ValueError as e:
            self.show_result(f"The operations aren't JSON: {e}")
            return
        self._an_edit([ops] if isinstance(ops, dict) else ops)

    # -- skeleton files ------------------------------------------------------------------
    def _anim_files(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.anf_file = QComboBox()
        self.anf_file.addItems(SKEL_FILES)
        self.anf_ops = QPlainTextEdit()
        self.anf_ops.setPlaceholderText(
            '[{"op": "add_type", "name": "my_fast_swordsman", "parent": "MTW2_Swordsman"},\n'
            ' {"op": "set_anim", "type": "my_fast_swordsman", "slot": "attack_centre_mid_a_slashrl_success", '
            '"cas": "data/animations/my/fast_slash.cas", "options": "-fr -if:9"}]')
        self.anf_ops.setMinimumHeight(140)
        look = _box("Change a skeleton file",
                    _note("Edits keep every other line as it is. set_anim, remove_anim, set_header (scale, parent, "
                          "variant_skeleton... placed in the order the engine reads them), add_type (with a parent "
                          "or a copy), rename_type, remove_type, set_version, fix_options. On M2EX with the packs in "
                          "use, descr_skeleton.txt isn't read: put new types in descr_skeleton_ex.txt."),
                    _row("File", self.anf_file, stretch=False),
                    self.anf_ops,
                    _row(self._button("Preview", self.do_anim_edit),
                         self._button("Put options in the engine's order", self.do_anim_fix_options),
                         stretch=False))
        return _scroll(look)

    def do_anim_edit(self):
        def build():
            a, f = self._anim_args(), self.anf_file.currentText()
            ops = json.loads(self.anf_ops.toPlainText() or "[]")
            ops = [ops] if isinstance(ops, dict) else ops
            if not ops:
                raise ValueError("Write the operations first.")
            return (lambda: actions.anim_skeleton_edit(ops=ops, file=f, do_save=False, **a),
                    lambda: actions.anim_skeleton_edit(ops=ops, file=f, do_save=True, **a))
        return self.act(build)

    def do_anim_fix_options(self):
        def build():
            a, f = self._anim_args(), self.anf_file.currentText()
            ops = [{"op": "fix_options"}]
            return (lambda: actions.anim_skeleton_edit(ops=ops, file=f, do_save=False, **a),
                    lambda: actions.anim_skeleton_edit(ops=ops, file=f, do_save=True, **a))
        return self.act(build)

    # -- packs ---------------------------------------------------------------------------
    def _anim_packs(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.anp_folder = PathField("dir", "a data/animations folder with pack.* and skeletons.*")
        self.anp_match = QLineEdit()
        self.anp_match.setPlaceholderText("part of a path or type")
        self.anp_dest = PathField("dir", "where unpacked files go (data/animations/... under it)")
        self.anp_type = QLineEdit()
        self.anp_type.setPlaceholderText("a packed skeleton type")
        look = _box("Animation packs",
                    _note("pack.idx/.dat hold the clips, skeletons.idx/.dat the skeleton types. M2EX layers a mod's "
                          "packs over the game's, so a mod's pack.dat need hold only the clips it adds or changes. "
                          "Unpack turns packed clips back into .cas files (bone names from skeletons.dat). "
                          "Writing skeletons.dat is on the Skeleton pack tab (untested)."),
                    _row("Folder", self.anp_folder, stretch=False),
                    _row("Match", self.anp_match, self._button("List", self.do_anim_pack_list), stretch=False),
                    _row("Packed type", self.anp_type, self._button("Show", self.do_anim_pack_type), stretch=False),
                    _row("Unpack to", self.anp_dest, self._button("Preview unpacking", self.do_anim_unpack),
                         stretch=False),
                    _row(self._button("Build the mod's clip pack", self.do_anim_pack_build,
                                      "pack.idx/.dat in the mod (top row) from its loose .cas"), stretch=False))
        return _scroll(look)

    def do_anim_pack_list(self):
        def build():
            f, m = self.anp_folder.text().strip(), self.anp_match.text().strip()
            if not f:
                raise ValueError("Choose the animations folder.")
            return lambda: actions.anim_pack_list(f, match=m)
        return self.act(build)

    def do_anim_pack_type(self):
        def build():
            from pathlib import Path
            f, n = self.anp_folder.text().strip(), self.anp_type.text().strip()
            if not f or not n:
                raise ValueError("Choose the animations folder and name a type.")
            return lambda: actions.anim_pack_skeleton(Path(f) / "skeletons.idx", n)
        return self.act(build)

    def do_anim_unpack(self):
        def build():
            f, d, m = self.anp_folder.text().strip(), self.anp_dest.text().strip(), self.anp_match.text().strip()
            if not f or not d:
                raise ValueError("Choose the animations folder and where to unpack.")
            return (lambda: actions.anim_pack_unpack(f, d, m, do_save=False),
                    lambda: actions.anim_pack_unpack(f, d, m, do_save=True))
        return self.act(build)

    def do_anim_pack_build(self):
        def build():
            a, m = self._anim_args(), self.anp_match.text().strip()
            return (lambda: actions.anim_pack_build(match=m, do_save=False, **a),
                    lambda: actions.anim_pack_build(match=m, do_save=True, **a))
        return self.act(build)

    # -- scripted ------------------------------------------------------------------------
    def _anim_scripted(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.ans_defs = QPlainTextEdit()
        self.ans_defs.setPlaceholderText('[{"id": "mymod:quick_thrust", "role": "attack", '
                                         '"source": "attack_centre_mid_a_stab_success", "playbackRate": 1.3}]')
        self.ans_defs.setMinimumHeight(140)
        self.ans_file = QLineEdit("data/script/twex_animations.nut")
        look = _box("M2EX scripted animations",
                    _note("M2EX's animations.register makes a new clip from a packed one (or a .cas with the same "
                          "bones) with its own speed, travel, impact and combat settings, built at the next battle "
                          "start. TWEX checks each definition as the engine does and writes the Squirrel; the mod's "
                          "script must load the file."),
                    self.ans_defs,
                    _row("File in the mod", self.ans_file, self._button("Preview", self.do_anim_script),
                         stretch=False))
        return _scroll(look)

    def do_anim_script(self):
        def build():
            defs = json.loads(self.ans_defs.toPlainText() or "[]")
            defs = [defs] if isinstance(defs, dict) else defs
            if not defs:
                raise ValueError("Write at least one definition.")
            mod = self.mod.text().strip() or None
            f = self.ans_file.text().strip()
            if mod is None:
                return lambda: actions.anim_script(defs)
            return (lambda: actions.anim_script(defs, mod, f, False), lambda: actions.anim_script(defs, mod, f, True))
        return self.act(build)

    # -- 1.1: a clip on a model ------------------------------------------------------------
    def do_anim_model(self):
        def build():
            mp, cp = self.an_model.text().strip(), self.an_cas.text().strip()
            if not mp or not cp:
                raise ValueError("Open a clip, then choose a model (.mesh or a campaign .cas).")
            t = self.an_model_type.text().strip()
            if mp.lower().endswith(".mesh"):
                a = self._anim_args() if self.mod.text().strip() else {}
                return lambda: actions.anim_model_pose(mp, cp, self.an_slider.value(), a.get("mod"), t,
                                                       a.get("base_data"), a.get("game"))
            return lambda: actions.anim_cas_info(mp)
        return self.act(build, self._an_load_model)

    def _an_load_model(self, data) -> None:
        from ..anim import api_more, cas, mesh
        mp, cp = self.an_model.text().strip(), self.an_cas.text().strip()
        try:
            clip = self.an_view.anim or cas.read(cp)
            if self.an_view.anim is None:
                self.an_view.set_anim(clip)
            if mp.lower().endswith(".mesh"):
                m = None
                if self.mod.text().strip():
                    from ..actions import open_mod
                    m = open_mod(self.mod.text().strip(), self.base.text().strip() or None)
                bones, inv, _src = api_more.bind_for(m, self.an_model_type.text().strip(), clip)
                self.an_view.set_model(("mesh", mesh.read(mp), bones, inv))
            else:
                self.an_view.set_model(("cas", cas.read(mp)))
        except Exception as e:      # shown in the results pane; the bones stay
            self.show_result(f"The model can't be shown on this clip: {e}")

    def _an_hide_model(self) -> None:
        self.an_view.set_model(None)

    def do_anim_models(self):
        def build():
            a, t = self._anim_args(), self.an_model_type.text().strip()
            return lambda: actions.anim_models(skeleton=t, **a)
        return self.act(build)

    # -- 1.1: campaign map characters -------------------------------------------------------
    def _anim_strat(self) -> QWidget:
        from .window import _box, _note, _row, _scroll
        self.ast_query = QLineEdit()
        self.ast_query.setPlaceholderText("part of a strat model or skeleton")
        self.ast_name = QLineEdit()
        self.ast_name.setPlaceholderText("a strat model, e.g. english_general")
        look = _box("Campaign map characters",
                    _note("descr_model_strat.txt gives every general, agent and admiral on the map a skeleton type "
                          "from the same skeleton files the battles use. The map plays stand_a_idle, the walk set "
                          "(the engine divides the path by its ground travel), selected, the turns and the agent "
                          "actions. A skeleton that isn't a type, or a missing file from a 'model' line, stops the "
                          "whole campaign model database."),
                    _row("Models", self.ast_query, self._button("List", self.do_anim_strat), stretch=False),
                    _row("Model", self.ast_name, self._button("Show", self.do_anim_strat_model),
                         self._button("Preview on its idle clip", self.do_anim_strat_preview), stretch=False))
        return _scroll(look)

    def do_anim_strat(self):
        def build():
            a, q = self._anim_args(), self.ast_query.text().strip()
            return lambda: actions.anim_strat(query=q, **a)
        return self.act(build)

    def do_anim_strat_model(self):
        def build():
            a, n = self._anim_args(), self.ast_name.text().strip()
            if not n:
                raise ValueError("Name a strat model.")
            return lambda: actions.anim_strat_model(name=n, **a)
        return self.act(build)

    def do_anim_strat_preview(self):
        def build():
            a, n = self._anim_args(), self.ast_name.text().strip()
            if not n:
                raise ValueError("Name a strat model.")
            return lambda: actions.anim_strat_model(name=n, **a)
        return self.act(build, self._an_strat_into_view)

    def _an_strat_into_view(self, data) -> None:
        if not isinstance(data, dict):
            return
        from ..actions import open_mod
        from ..anim import survey as sv
        m = open_mod(self.mod.text().strip(), self.base.text().strip() or None)
        f = next((x for x in data.get("model_files", []) if x.get("found")), None)
        slot = next((r for r in data.get("slots", []) if r["slot"] == "stand_a_idle" and r["cas"]), None) or \
            next((r for r in data.get("slots", []) if r["cas"]), None)
        clip = sv.find_cas(m, slot["cas"]) if slot else None
        if not f or not clip:
            self.show_result("No model file or clip found to preview (see the result above).")
            return
        self.an_cas.setText(str(clip))
        self.an_model.setText(f["path"])
        self.an_model_type.setText((data.get("skeletons") or [""])[0])
        self._an_load_view(None)
        self._an_load_model(None)
        self.anim_tabs.setCurrentIndex(1)

    # -- 1.1: skeletons.dat ----------------------------------------------------------------
    def _anim_skelpack(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        from ..anim import skelpack
        self.ask_only = QLineEdit()
        self.ask_only.setPlaceholderText("optional: just these types, separated by spaces")
        self.ask_file = PathField("file", "a skeletons.idx", "Skeleton pack (skeletons.idx);;All files (*)")
        self.ask_type = QLineEdit()
        self.ask_type.setPlaceholderText("a type in that pack")
        warn = QLabel("UNTESTED. " + skelpack.UNTESTED)
        warn.setWordWrap(True)
        warn.setStyleSheet("color: #b05a00; font-weight: bold;")
        look = _box("skeletons.dat",
                    warn,
                    _note("TWEX works every field out from descr_skeleton.txt and the clips the way the engine's "
                          "text reader does: bones and IK, the bind matrices from the default clip, each slot's "
                          "options and events, speeds, the strike and defence tables. Verify compares that with "
                          "the first skeletons pack it finds (give the game folder on the top row to compare with "
                          "the game's own). M2EX layers packs, so a mod's pack can hold only the types it changes. "
                          "descr_skeleton_ex.txt is still the safer way to add types."),
                    _row("Types", self.ask_only, stretch=False),
                    _row(self._button("Verify against a real pack", self.do_anim_skelpack_verify),
                         self._button("Preview writing the mod's pack", self.do_anim_skelpack_build),
                         stretch=False),
                    _row("Read", self.ask_file, self.ask_type, self._button("Show every field",
                                                                            self.do_anim_skelpack_read),
                         stretch=False))
        return _scroll(look)

    def _ask_types(self):
        t = self.ask_only.text().split()
        return t or None

    def do_anim_skelpack_verify(self):
        def build():
            a, only = self._anim_args(), self._ask_types()
            return lambda: actions.anim_skelpack_verify(only=only, **a)
        return self.act(build)

    def do_anim_skelpack_build(self):
        def build():
            a, only = self._anim_args(), self._ask_types()
            return (lambda: actions.anim_skelpack_build(only=only, do_save=False, **a),
                    lambda: actions.anim_skelpack_build(only=only, do_save=True, **a))
        return self.act(build)

    def do_anim_skelpack_read(self):
        def build():
            f, n = self.ask_file.text().strip(), self.ask_type.text().strip()
            if not f or not n:
                raise ValueError("Choose a skeletons.idx and name a type.")
            return lambda: actions.anim_skelpack_read(f, n)
        return self.act(build)

    # -- 1.1: Blender ------------------------------------------------------------------------
    def _anim_blender(self) -> QWidget:
        from .window import PathField, _box, _note, _row, _scroll
        self.abl_dir = PathField("dir", "a folder for the add-on zip")
        self.abl_clip = PathField("file", "a .cas clip to send", "Animation (*.cas *.CAS);;All files (*)")
        self.abl_model = PathField("file", "optional: a unit model (.mesh) to watch", "Model (*.mesh);;All files (*)")
        self.abl_out = PathField("save", "optional: where the .twexanim.json goes", "TWEX clip (*.twexanim.json)")
        self.abl_json = PathField("file", "the .twexanim.json Blender exported", "TWEX clip (*.json);;All files (*)")
        self.abl_dest = PathField("save", "the .cas to write (the original keeps all but its keys)",
                                  "Animation (*.cas)")
        self.abl_tpl = PathField("file", "optional: the original .cas, when writing a new file",
                                 "Animation (*.cas *.CAS);;All files (*)")
        look = _box("Blender",
                    _note("New motion is made in Blender. Install the TWEX add-on once (Edit > Preferences > "
                          "Add-ons > Install..., then tick 'Import-Export: TWEX animation bridge'). Send a clip "
                          "out, animate it in Blender (keep the bones as they are), export it with File > Export > "
                          "TWEX clip, and bring it back: TWEX puts the keys into the original .cas and leaves the "
                          "rest of the file as it was."),
                    _row("Add-on to", self.abl_dir, self._button("Write the add-on", self.do_anim_blender_addon),
                         stretch=False),
                    _row("Clip", self.abl_clip, "Model", self.abl_model, stretch=False),
                    _row("Write to", self.abl_out, self._button("Send to Blender", self.do_anim_blender_export),
                         stretch=False),
                    _row("From Blender", self.abl_json, stretch=False),
                    _row("Into", self.abl_dest, "Original", self.abl_tpl,
                         self._button("Bring back", self.do_anim_blender_import), stretch=False))
        return _scroll(look)

    def do_anim_blender_addon(self):
        def build():
            d = self.abl_dir.text().strip()
            if not d:
                raise ValueError("Choose a folder for the add-on.")
            return (lambda: actions.anim_blender_addon(d, False), lambda: actions.anim_blender_addon(d, True))
        return self.act(build)

    def do_anim_blender_export(self):
        def build():
            c = self.abl_clip.text().strip()
            if not c:
                raise ValueError("Choose a clip to send.")
            mdl, out = self.abl_model.text().strip() or None, self.abl_out.text().strip() or None
            return (lambda: actions.anim_blender_export(c, out, mdl, False),
                    lambda: actions.anim_blender_export(c, out, mdl, True))
        return self.act(build)

    def do_anim_blender_import(self):
        def build():
            j, d = self.abl_json.text().strip(), self.abl_dest.text().strip()
            if not j or not d:
                raise ValueError("Choose the file from Blender and the .cas to write.")
            t = self.abl_tpl.text().strip() or None
            return (lambda: actions.anim_blender_import(j, d, t, False),
                    lambda: actions.anim_blender_import(j, d, t, True))
        return self.act(build)
