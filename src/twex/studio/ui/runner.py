"""Running slow work off the window's thread.

While a job runs the window keeps drawing but takes no input (an event
filter swallows mouse and key events). If it takes longer than a quarter of
a second a small wait box says what is happening. One job at a time.
"""
from __future__ import annotations

import traceback
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QObject, QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import QApplication, QLabel, QDialog, QVBoxLayout, QProgressBar

from ... import qtexit

_INPUT = {QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick,
          QEvent.MouseMove, QEvent.KeyPress, QEvent.KeyRelease, QEvent.Wheel,
          QEvent.Shortcut, QEvent.ShortcutOverride, QEvent.Close}


class _Worker(QThread):
    finished_ok = Signal(object)
    failed = Signal(object, str)

    def __init__(self, fn: Callable[[], object]):
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        try:
            self.finished_ok.emit(self.fn())
        except Exception as exc:                      # reported to the window
            self.failed.emit(exc, traceback.format_exc())


class _Swallow(QObject):
    def eventFilter(self, obj, ev) -> bool:
        if ev.type() in _INPUT:
            ev.ignore()
            return True
        return False


class WaitBox(QDialog):
    def __init__(self, parent, text: str):
        super().__init__(parent, Qt.Dialog | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self.setWindowTitle("Please wait")
        self.setModal(False)
        lay = QVBoxLayout(self)
        self.label = QLabel(text)
        lay.addWidget(self.label)
        bar = QProgressBar()
        bar.setRange(0, 0)
        lay.addWidget(bar)
        self.setMinimumWidth(320)


class Runner(QObject):
    DELAY_MS = 250

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._worker: Optional[_Worker] = None
        self._box: Optional[WaitBox] = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._show_box)
        self._swallow = _Swallow(self)
        self._text = ""

    @property
    def busy(self) -> bool:
        return self._worker is not None

    def run(self, text: str, fn: Callable[[], object],
            done: Callable[[object], None],
            failed: Optional[Callable[[Exception, str], None]] = None) -> bool:
        if self._worker is not None:
            return False
        self._text = text
        w = _Worker(fn)
        self._worker = w
        qtexit.keep(w)                  # its result comes before the thread has ended; Qt aborts if it is freed then
        app = QApplication.instance()
        app.installEventFilter(self._swallow)
        app.setOverrideCursor(Qt.WaitCursor)

        def finish():
            self._timer.stop()
            if self._box is not None:
                self._box.hide()
                self._box.deleteLater()
                self._box = None
            app.removeEventFilter(self._swallow)
            app.restoreOverrideCursor()
            self._worker = None

        def ok(result):
            finish()
            done(result)

        def bad(exc, tb):
            finish()
            if failed:
                failed(exc, tb)
            else:
                self.window.show_error(str(exc) or exc.__class__.__name__, tb)

        w.finished_ok.connect(ok)
        w.failed.connect(bad)
        w.finished.connect(self._ended)
        self._timer.start(self.DELAY_MS)
        w.start()
        return True

    def _ended(self) -> None:
        qtexit.drop_finished()

    def _show_box(self) -> None:
        if self._worker is None:
            return
        self._box = WaitBox(self.window, self._text)
        self._box.show()

    def wait(self, ms: int = 60000) -> None:
        """For tests: block until the running job (if any) has reported."""
        import time
        end = time.time() + ms / 1000
        while self._worker is not None and time.time() < end:
            QApplication.processEvents()
            time.sleep(0.005)
