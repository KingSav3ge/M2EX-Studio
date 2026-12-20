"""How the window looks: easier to read than 0.4.0's tabs.

- A rail of pages down the left (as in M2EX Studio), each page with a title
  and a sentence on what it is for.
- A bigger type size and more room between things.
- Results as formatted text: the first line as a heading, findings coloured
  by how serious they are, section names in bold.

The colours come from the system palette (palette(...) in the style sheet),
so the window follows Windows' light or dark mode; only the severity colours
are fixed, and they are chosen to read on both.
"""
from __future__ import annotations

import html
import os
import re
from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QPalette
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout,
                               QWidget)

#: the smallest type size the window uses (Windows' own default is 9 pt)
BASE_POINTS = 10.5

SEVERITY = {"fatal": "#d93025", "error": "#e8710a", "warning": "#b08800", "note": "#5f8fbf"}

STYLE = """
QListWidget#navRail { border: none; padding: 6px 0; font-size: 11pt; }
QListWidget#navRail::item { padding: 9px 12px; margin: 1px 6px; border-radius: 6px; }
QListWidget#navRail::item:selected { background: palette(highlight); color: palette(highlighted-text); }
QLabel#pageTitle { font-size: 16pt; font-weight: 600; }
QLabel#pageIntro { font-size: 10.5pt; }
QLabel#resultsTitle { font-size: 12pt; font-weight: 600; }
QGroupBox { font-weight: 600; font-size: 11pt; border: 1px solid palette(mid); border-radius: 8px;
            margin-top: 16px; padding: 14px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; }
QGroupBox QWidget { font-weight: normal; font-size: 10.5pt; }
QPushButton { padding: 5px 14px; }
QPushButton#primary { font-weight: 600; padding: 7px 18px; }
QTextBrowser#results { padding: 6px; }
"""


def mono_family() -> str:
    return "Consolas" if os.name == "nt" else "DejaVu Sans Mono"


def apply_look(widget: QWidget) -> None:
    """The type size and style sheet, on a window (and all it holds)."""
    f = widget.font()
    if f.pointSizeF() < BASE_POINTS:
        f.setPointSizeF(BASE_POINTS)
        widget.setFont(f)
    widget.setStyleSheet(STYLE)


def is_dark() -> bool:
    pal = QGuiApplication.palette()
    return pal.color(QPalette.Window).lightness() < 128


_SEV_LINE = re.compile(r"^(\s*)(fatal|error|errors|warning|warnings|note|notes)\b(.*)$", re.I)


def results_html(text: str) -> str:
    """Readable result text as HTML: the same words, easier to scan."""
    out: List[str] = []
    lines = text.split("\n")
    first = next((i for i, l in enumerate(lines) if l.strip()), None)
    for i, line in enumerate(lines):
        esc = html.escape(line)
        m = _SEV_LINE.match(line)
        if i == first:
            esc = f"<span style='font-size:12.5pt; font-weight:600'>{esc}</span>"
        elif m and m.group(1):                                  # an indented finding: "  fatal   code: ..."
            word = m.group(2).lower().rstrip("s")
            colour = SEVERITY.get(word, "")
            esc = (f"{html.escape(m.group(1))}<b style='color:{colour}'>{html.escape(m.group(2))}</b>"
                   f"{html.escape(m.group(3))}")
        elif line and not line.startswith(" ") and line.rstrip().endswith(":"):
            esc = f"<b>{esc}</b>"
        elif line.startswith(("Fix available:", "Saved", "A dry run", "Nothing would change")):
            esc = f"<b>{esc}</b>"
        out.append(esc)
    return (f"<pre style=\"font-family:'{mono_family()}', monospace; font-size:10.5pt; "
            f"white-space:pre-wrap; margin:0\">" + "\n".join(out) + "</pre>")


class NavPages(QWidget):
    """Pages chosen from a rail on the left. Offers the parts of QTabWidget's
    interface the window uses (addTab, count, tabText, setCurrentWidget...)."""

    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rail = QListWidget()
        self.rail.setObjectName("navRail")
        self.rail.setFixedWidth(190)
        self.rail.setFocusPolicy(Qt.StrongFocus)
        self.stack = QStackedWidget()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.rail)
        lay.addWidget(self.stack, 1)
        self._labels: List[str] = []
        self._bodies: List[QWidget] = []
        self.rail.currentRowChanged.connect(self._go)

    def addTab(self, body: QWidget, label: str, intro: str = "", wrap: bool = True) -> int:
        """A page: its title and a sentence above the body (unless wrap is False)."""
        page = body
        if wrap:
            page = QWidget()
            v = QVBoxLayout(page)
            v.setContentsMargins(16, 12, 16, 4)
            title = QLabel(label)
            title.setObjectName("pageTitle")
            v.addWidget(title)
            if intro:
                lab = QLabel(intro)
                lab.setObjectName("pageIntro")
                lab.setWordWrap(True)
                v.addWidget(lab)
            v.addWidget(body, 1)
        self.stack.addWidget(page)
        self._labels.append(label)
        self._bodies.append(body)
        item = QListWidgetItem(label)
        if intro:
            item.setToolTip(intro)
        self.rail.addItem(item)
        if self.rail.currentRow() < 0:
            self.rail.setCurrentRow(0)
        return len(self._labels) - 1

    def _go(self, row: int) -> None:
        if 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)
            self.currentChanged.emit(row)

    def count(self) -> int:
        return len(self._labels)

    def tabText(self, i: int) -> str:
        return self._labels[i]

    def indexOf(self, w: QWidget) -> int:
        for i, b in enumerate(self._bodies):
            if b is w or self.stack.widget(i) is w:
                return i
        return -1

    def setCurrentIndex(self, i: int) -> None:
        self.rail.setCurrentRow(i)

    def currentIndex(self) -> int:
        return self.rail.currentRow()

    def setCurrentWidget(self, w: QWidget) -> None:
        i = self.indexOf(w)
        if i >= 0:
            self.setCurrentIndex(i)

    def currentWidget(self) -> Optional[QWidget]:
        i = self.currentIndex()
        return self._bodies[i] if 0 <= i < len(self._bodies) else None

    def widget(self, i: int) -> QWidget:
        return self._bodies[i]

    def find(self, label: str) -> int:
        return self._labels.index(label) if label in self._labels else -1


def heading_font(points: float = 12.0) -> QFont:
    f = QFont()
    f.setPointSizeF(points)
    f.setWeight(QFont.DemiBold)
    return f
