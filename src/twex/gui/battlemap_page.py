"""Battle maps in the window: which settlement models a mod has and whether their files are all there, and the user's own
copy of IWTE to look at one or change one.

IWTE is a separate program by wilddog and Makanyane, building on work by Argantonio and KnightErrant; TWEX doesn't include it.
Written for TWEX.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QProgressDialog, QTableWidgetItem, QVBoxLayout, QWidget

from .. import actions

COLS = ("Model", "For", "Culture", "Type", "Complete", "File")


class BattleMapPages:
    """Mixed into MorePages."""

    def _battlemap_tab(self) -> QWidget:
        from .campaign_page import _table
        from .models_page import ModelView
        from .window import PathField, _box, _note, _row, _scroll
        self.bmp_all, self.bmp_match = QCheckBox("The game's own too"), QLineEdit()
        self.bmp_match.setPlaceholderText("only those with this in their name, culture, type or path")
        self.bmp_table = _table(COLS, 260)
        self.bmp_table.itemSelectionChanged.connect(self._bmp_chosen)
        self.iwt_exe, self.iwt_state = PathField("file", "your copy of IWTE", "IWTE (*.exe)"), _note("")
        self.iwt_world = QLineEdit()
        self.iwt_world.setPlaceholderText("settlements/.../x.world, or choose one in the list")
        self.iwt_view = ModelView()
        self.iwt_view.empty = "Choose a battle map and press Show it"
        self.iwt_view.failed.connect(lambda t: self.show_result(t))
        link = QLabel(" · ".join(f'<a href="{u}">{t}</a>' for u, t in (("https://github.com/makanyane/IWTE", "IWTE on GitHub"), (
            "https://www.twcenter.net/resources/iwte.2741/", "IWTE on TWCenter"))))
        link.linkActivated.connect(lambda u: QDesktopServices.openUrl(QUrl(u)))
        side = _scroll(
            _box("Battle maps of settlements",
                 _note("Medieval II only. A settlement in battle is a set of files: a .worldpkgdesc that says what it is for, the "
                       ".world and what belongs to it. This looks whether each set is complete. It changes nothing. Uses the mod at "
                       "the top."),
                 _row(self._button("List and check them", self.do_battle_maps), self.bmp_all, self.bmp_match),
                 self.bmp_table),
            _box("Look at one, or change it, with IWTE",
                 _note("IWTE is a separate program by wilddog and Makanyane, building on work by Argantonio and KnightErrant. TWEX "
                       "doesn't include or download it. Get it from its own page, then say here where its .exe is."),
                 link,
                 _row("Your IWTE", self.iwt_exe, self._button("Use this one", self.do_iwte_find), stretch=False),
                 self.iwt_state,
                 _row("Battle map", self.iwt_world, stretch=False),
                 _row(self._button("Show it", self.do_iwte_view), self._button("Open it in IWTE", self.do_iwte_open)),
                 _note("Opening makes a copy in a scratch folder, so the mod stays as it is. Save in IWTE in that same folder, then "
                       "bring the changes in: you see them first, and they are backed up."),
                 _row(self._button("What did I change?", self.do_iwte_works), self._button("Bring the changes in", self.do_iwte_bring))))
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        left.addWidget(self.iwt_view)
        lay.addLayout(left, 5)
        lay.addWidget(side, 6)
        self._iwt_say()
        return w

    def _iwt_say(self) -> None:
        s = actions.iwte_status()
        if s["exe"]:
            self.iwt_exe.setText(s["exe"])
        self.iwt_state.setText((f"Ready: {s['version'] or 'version unknown'}. " + s.get("note", "")) if s["ready"] else s["next"])

    def _bmp_args(self) -> dict:
        a = self.args(False)
        return {k: a[k] for k in ("mod", "base_data", "game")}

    def _bmp_chosen(self) -> None:
        rows = self.bmp_table.selectionModel().selectedRows() or self.bmp_table.selectedIndexes()
        if rows:
            self.iwt_world.setText(self.bmp_table.item(rows[0].row(), 0).data(Qt.UserRole))

    def _iwt_which(self) -> str:
        w = self.iwt_world.text().strip()
        if not w:
            raise ValueError("Choose a battle map in the list, or write its path.")
        return w

    # -- what the buttons do ------------------------------------------------------------------
    def do_battle_maps(self):
        def build():
            a, m, e = self._bmp_args(), self.bmp_match.text().strip(), self.bmp_all.isChecked()
            return lambda: actions.battles_maps(match=m, everything=e, limit=1000, **a)

        def fill(data):
            t = self.bmp_table
            t.setRowCount(0)
            for r in data["maps"]:
                n = t.rowCount()
                t.insertRow(n)
                for k, v in enumerate((r["name"], r["for"], r.get("culture", ""), r.get("type", ""), "yes" if r["complete"] else
                                       "no: " + ", ".join(x.rsplit("/", 1)[-1] for x in r["missing"]), r["file"])):
                    c = QTableWidgetItem(v)
                    c.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    c.setData(Qt.UserRole, r["world"])
                    t.setItem(n, k, c)
            t.resizeColumnsToContents()
        return self.act(build, fill)

    def do_iwte_find(self):
        def build():
            p = self.iwt_exe.text().strip()
            return lambda: actions.iwte_status(p or "none")
        return self.act(build, lambda _d: self._iwt_say())

    def do_iwte_view(self):
        stop = {"now": False}

        def build():
            a, w = self._bmp_args(), self._iwt_which()

            def work():
                from ..battles import iwte
                from ..campaign.api import _open
                m, _g = _open(a["mod"], a["base_data"], a["game"])
                parts, said = iwte.export(m, w, 300, lambda: stop["now"])
                self._iwt_new = (parts, iwte.lighter(parts), iwte.bounds(parts))
                return said
            if self.background:                                             # the page itself waits, so stopping has its own window
                d = self._iwt_wait = QProgressDialog("IWTE is reading the model. A huge city takes about half a minute.", "Stop", 0, 0, self)
                d.setWindowTitle("IWTE")
                d.setMinimumDuration(0)
                d.canceled.connect(lambda: stop.update(now=True))
                d.show()
            return self._iwt_done(work)

        def fill(_d):
            parts, light, frame = self._iwt_new
            self.iwt_view.show_model(self._iwt_maker(parts, light, frame))
            self.iwt_view.yaw, self.iwt_view.pitch = -35.0, 35.0
            self.iwt_view.redraw(True)
        return self.act(build, fill)

    def _iwt_done(self, work):
        """work, and after it the little waiting window closes, whatever happened"""
        d = getattr(self, "_iwt_wait", None)
        self._iwt_wait = None
        if d is None:
            return work

        def do_iwte_view():
            try:
                return work()
            finally:
                from PySide6.QtCore import QMetaObject
                QMetaObject.invokeMethod(d, "deleteLater", Qt.QueuedConnection)
        return do_iwte_view

    @staticmethod
    def _iwt_maker(parts, light, frame):
        from ..anim import view3d as v3

        def make(w, h, v, sharp):
            if sharp:
                return v3.draw(parts, w, h, v3.Camera(v.yaw, v.pitch, v.zoom, v.x, v.y), 2, frame)
            small = v3.draw(light, max(w // 2, 8), max(h // 2, 8), v3.Camera(v.yaw, v.pitch, v.zoom, v.x, v.y), 1, frame)
            return small.repeat(2, 0).repeat(2, 1)
        return make

    def do_iwte_open(self):
        def build():
            a, w = self._bmp_args(), self._iwt_which()
            return lambda: actions.iwte_open(a["mod"], w, a["base_data"], a["game"], True)
        return self.act(build)

    def do_iwte_works(self):
        return self.act(lambda: actions.iwte_works)

    def do_iwte_bring(self):
        def build():
            a = self._bmp_args()
            return (lambda: actions.iwte_bring(a["mod"], "", a["base_data"], a["game"]),
                    lambda: actions.iwte_bring(a["mod"], "", a["base_data"], a["game"], True))
        return self.act(build)
