"""Run the mod with M2EX and read what the game wrote: the errors in
system.log.txt with the file and line behind each, and the crash report."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..edit import gamelog as G
from ..formats.text import TextDoc


class RunDialog(QDialog):
    def __init__(self, window, doc):
        super().__init__(window)
        self.doc = doc
        self.setWindowTitle(f"Run {doc.mod.root.name} with M2EX")
        self.setup = G.setup(doc.mod.root)
        self.proc = None
        self.started = 0.0
        self.problems: List[G.Problem] = []
        lay = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.info)
        row = QHBoxLayout()
        self.b_run = QPushButton("Start the mod")
        self.b_run.clicked.connect(self.start)
        row.addWidget(self.b_run)
        b = QPushButton("Read the last log")
        b.clicked.connect(self.read_log)
        row.addWidget(b)
        b = QPushButton("Read the last crash report")
        b.clicked.connect(self.read_crash)
        row.addWidget(b)
        b = QPushButton("Read a log file...")
        b.clicked.connect(self.pick_log)
        row.addWidget(b)
        row.addStretch(1)
        row.addWidget(QLabel("Show"))
        self.level = QComboBox()
        self.level.addItem("errors", "error")
        self.level.addItem("errors and warnings", "warning")
        self.level.currentIndexChanged.connect(self.read_log)
        row.addWidget(self.level)
        from PySide6.QtWidgets import QCheckBox
        self.show_harmless = QCheckBox("and messages that are only information")
        self.show_harmless.toggled.connect(self.read_log)
        row.addWidget(self.show_harmless)
        lay.addLayout(row)
        split = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Level", "Times", "Message", "File and line"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.currentCellChanged.connect(lambda r, *_: self.show_problem(r))
        split.addWidget(self.table)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        split.addWidget(self.detail)
        split.setSizes([360, 260])
        lay.addWidget(split, 1)
        row = QHBoxLayout()
        self.b_open = QPushButton("Open the file")
        self.b_open.clicked.connect(self.open_file)
        self.b_open.setEnabled(False)
        row.addWidget(self.b_open)
        self.b_show = QPushButton("Show the line here")
        self.b_show.clicked.connect(self.show_file)
        self.b_show.setEnabled(False)
        row.addWidget(self.b_show)
        row.addStretch(1)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self._log_path: Optional[Path] = self.setup.log
        self._show_setup()
        self.resize(1000, 720)

    def _show_setup(self, extra: str = "") -> None:
        s = self.setup
        parts = [f"<b>M2EX:</b> {s.exe or 'not found'}",
                 f"<b>Settings:</b> {s.cfg.name if s.cfg else 'no .cfg file (started with --features.mod)'}",
                 f"<b>Log:</b> {s.log or '-'}"]
        if s.exe:
            parts.append(f"<b>Command:</b> {' '.join(s.command()[1:])} (from {s.game})")
        parts += [f"<b>Note:</b> {p}" for p in s.problems]
        if self.doc.unsaved():
            parts.append("<b>Note:</b> there are unsaved changes; the game reads what's on disk.")
        if extra:
            parts.append(extra)
        self.info.setText("<br>".join(parts))
        self.b_run.setEnabled(s.exe is not None and self.proc is None)

    # -- running -----------------------------------------------------------------
    def start(self) -> None:
        self._previous_log = self._keep_previous_log()
        try:
            self.proc = G.launch(self.setup)
        except (RuntimeError, OSError) as exc:
            QMessageBox.warning(self, "Run", str(exc))
            self.proc = None
            return
        self.began = time.time()
        self.started = self.began - 2
        self._seen = (0, 0.0)
        self.timer.start(3000)
        self._show_setup("<b>Running...</b> the list follows the log as the game writes it.")

    def _poll(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            p = self._log_path
            try:
                st = p.stat() if p is not None else None
            except OSError:
                st = None
            if st is not None and st.st_mtime >= self.started and (st.st_size, st.st_mtime) != self._seen:
                self._seen = (st.st_size, st.st_mtime)
                self.read_log(live=True)
            return
        if self.proc is None:
            return
        code = self.proc.returncode
        self.ended = time.time()                # within one poll (3 s) of the game's exit
        self.proc = None
        self.timer.stop()
        rep = G.newest_report(self.setup, self.started)
        saved = self._crash_file(code)
        self._show_setup(f"<b>The game closed</b> (exit code {code})." + (" It crashed: see the report below."
                                                                            if rep else "")
                         + (f"<br><b>Every log about it is in one file:</b> {saved}" if saved else ""))
        self.read_log()
        if rep is not None:
            self._crash(rep)

    def _keep_previous_log(self) -> Optional[Path]:
        """twit: the game rewrites system.log.txt on every start, so copy the last one aside first."""
        try:
            from ... import gamelog as twit_gamelog
            return twit_gamelog.keep_previous_log(twit_gamelog.setup(self.doc.mod.root, self.setup.game, "m2ex"))
        except Exception:
            return None

    def _crash_file(self, code) -> Optional[str]:
        """twit: if the start failed, every log about it in one Markdown file on the desktop."""
        try:
            from ... import crashlog, gamelog as twit_gamelog
            s = twit_gamelog.setup(self.doc.mod.root, self.setup.game, "m2ex")
            path = crashlog.after_run(self.doc.mod.root, s, self.started, code,
                                      started=getattr(self, "began", None), ended=getattr(self, "ended", None),
                                      previous_log=getattr(self, "_previous_log", None))
            return str(path) if path else None
        except Exception:                       # never let the report stop the window
            return None

    # -- reading -----------------------------------------------------------------
    def pick_log(self) -> None:
        start = str(self.setup.game or self.doc.mod.root)
        path, _ = QFileDialog.getOpenFileName(self, "A log file", start, "Logs (*.txt *.log);;All files (*)")
        if path:
            self._log_path = Path(path)
            self.read_log()

    def read_log(self, live: bool = False) -> None:
        p = self._log_path
        if p is None or not p.is_file():
            self.detail.setPlainText(f"There's no log at {p}.")
            return
        entries = G.read_log(p)
        self.problems = [x for x in G.summarize(entries, self.level.currentData())
                         if self.show_harmless.isChecked() or not x.harmless]
        keep = self.table.currentRow() if live else 0
        self.table.setRowCount(len(self.problems))
        for r, pr in enumerate(self.problems):
            where = f"{pr.file}:{pr.line}" if pr.line else pr.file
            if len(pr.examples) > 1:
                where = f"{where} (+{len(pr.examples) - 1} more)" if where else f"{len(pr.examples)} different"
            for c, v in enumerate((pr.level, str(pr.count), pr.message, where)):
                it = QTableWidgetItem(v)
                if c == 2 and pr.hint:
                    it.setToolTip(pr.hint)
                self.table.setItem(r, c, it)
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))
        self.detail.setPlainText(f"{p} ({when}): {len(entries)} messages, {len(self.problems)} problem(s) shown.")
        if self.problems:
            self.table.setCurrentCell(max(0, min(keep, len(self.problems) - 1)), 0)

    def show_problem(self, row: int) -> None:
        if not 0 <= row < len(self.problems):
            return
        p = self.problems[row]
        out = [f"{p.level} in {p.channel}, first at {p.first_time} (log line {p.log_line}), {p.count} time(s)", ""]
        if p.hint:
            out += ["What it means: " + p.hint, ""]
        out += p.detail
        if len(p.examples) > 1:
            out += ["", f"The same message for {len(p.examples)}{'+' if len(p.examples) >= 80 else ''} "
                        f"different names or files:"] + [f"  {e}" for e in p.examples[:40]]
        f = G.mod_file(self.doc.mod.root, p.file) if p.file else None
        if p.file:
            out += ["", f"File: {f if f else p.file + ' (not in the mod: the game or a pack)'}"]
        if f is not None and p.line and f.suffix.lower() in (".txt", ".xml"):
            try:
                lines = TextDoc.read(f).lines
            except Exception:
                lines = []
            lo, hi = max(1, p.line - 4), min(len(lines), p.line + 4)
            out.append("")
            for n in range(lo, hi + 1):
                mark = ">>" if n == p.line else "  "
                text = lines[n - 1]
                out.append(f"{mark}{n:6}  {text}")
                if n == p.line and p.column:
                    out.append(" " * (10 + p.column - 1) + "^")
        self.detail.setPlainText("\n".join(out))
        self.b_open.setEnabled(f is not None)
        self.b_show.setEnabled(f is not None and f.suffix.lower() in (".txt", ".xml", ".cfg", ".lua"))
        self._file, self._line = f, p.line

    def open_file(self) -> None:
        f = getattr(self, "_file", None)
        if f is None:
            return
        if sys.platform.startswith("win"):
            os.startfile(str(f))              # noqa: the user's own editor for that kind of file
        else:
            QMessageBox.information(self, "Open", str(f))

    def show_file(self) -> None:
        f = getattr(self, "_file", None)
        if f is None:
            return
        FileView(self, f, getattr(self, "_line", 0)).show()

    def read_crash(self) -> None:
        rep = G.newest_report(self.setup)
        if rep is None:
            QMessageBox.information(self, "Crash reports", f"No crash report in {self.setup.reports()}.")
            return
        self._crash(rep)

    def _crash(self, rep: Path) -> None:
        c = G.read_crash(rep)
        lines = G.crash_summary(c) + ["", f"Report: {rep}"]
        if c.mod and not c.mod.replace("\\", "/").lower().endswith(self.doc.mod.root.name.lower()):
            lines.insert(1, f"Note: this report is from another mod ({c.mod}).")
        self.detail.setPlainText("\n".join(lines))

    def closeEvent(self, ev) -> None:
        self.timer.stop()
        super().closeEvent(ev)


class FileView(QDialog):
    """A mod file, read-only, at the line the game named."""

    def __init__(self, parent, path: Path, line: int = 0):
        super().__init__(parent)
        from PySide6.QtGui import QColor, QFont, QTextCursor, QTextFormat
        from PySide6.QtWidgets import QTextEdit
        self.setWindowTitle(f"{path.name}" + (f" - line {line}" if line else ""))
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(str(path)))
        ed = QPlainTextEdit()
        ed.setReadOnly(True)
        ed.setLineWrapMode(QPlainTextEdit.NoWrap)
        ed.setFont(QFont("Consolas", 10))
        try:
            text = "\n".join(f"{n:6}  {t}" for n, t in enumerate(TextDoc.read(path).lines, 1))
        except Exception as exc:                  # noqa: BLE001 - anything unreadable is shown as such
            text = f"Can't read it: {exc}"
        ed.setPlainText(text)
        lay.addWidget(ed)
        if line:
            block = ed.document().findBlockByNumber(line - 1)
            cur = QTextCursor(block)
            ed.setTextCursor(cur)
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor(255, 235, 140))
            sel.format.setProperty(QTextFormat.FullWidthSelection, True)
            sel.cursor = cur
            ed.setExtraSelections([sel])
            ed.centerCursor()
        self.resize(900, 600)
