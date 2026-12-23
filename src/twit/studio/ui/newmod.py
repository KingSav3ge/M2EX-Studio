"""File > New mod folder: the form."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QVBoxLayout)

from ..edit import newmod


class NewModDialog(QDialog):
    def __init__(self, parent, start_parent: str = ""):
        super().__init__(parent)
        self.setWindowTitle("New mod folder")
        lay = QVBoxLayout(self)
        intro = QLabel("Creates a mod folder with the standard folder layout under data and the standard "
                       "files with their proper names. You review every folder and file before anything is "
                       "written, and History can take it back.<br><br><b>An empty file isn't the same as a "
                       "missing one:</b> the game reads a mod's file instead of its own, so an empty "
                       "descr_sm_factions.txt means a game with no factions. Fill files from the base game or "
                       "a working mod, or leave out the groups you aren't ready to write (the game then uses "
                       "its own).")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        row = QHBoxLayout()
        self.parent_dir = QLineEdit(start_parent)
        self.parent_dir.setPlaceholderText("the game's mods folder")
        b = QPushButton("Browse...")
        b.clicked.connect(self._pick_parent)
        row.addWidget(self.parent_dir)
        row.addWidget(b)
        form.addRow("Create it in", row)
        self.name = QLineEdit()
        self.name.setPlaceholderText("My_Mod (the folder name)")
        form.addRow("Mod name", self.name)
        row = QHBoxLayout()
        self.source = QLineEdit()
        self.source.setPlaceholderText("optional: a mod to copy each file from where it has one")
        b = QPushButton("Browse...")
        b.clicked.connect(self._pick_source)
        row.addWidget(self.source)
        row.addWidget(b)
        form.addRow("Copy files from", row)
        lay.addLayout(form)

        box = QGroupBox("Files (the folders are always made)")
        bl = QVBoxLayout(box)
        self.groups = {}
        for key, (label, desc, files) in newmod.GROUPS.items():
            cb = QCheckBox(f"{label} ({len(files)})")
            cb.setToolTip(desc + "\n\n" + "\n".join(files))
            cb.setChecked(key in newmod.DEFAULT_GROUPS)
            self.groups[key] = cb
            bl.addWidget(cb)
        lay.addWidget(box)

        row = QHBoxLayout()
        self.starter = QCheckBox("A blank starter map (all sea), so the Studio can open it:")
        self.starter.setChecked(True)
        self.w = QSpinBox()
        self.h = QSpinBox()
        for sp, v in ((self.w, 120), (self.h, 90)):
            sp.setRange(24, 4095)
            sp.setValue(v)
        row.addWidget(self.starter)
        row.addWidget(self.w)
        row.addWidget(QLabel("x"))
        row.addWidget(self.h)
        row.addWidget(QLabel("tiles"))
        row.addStretch(1)
        lay.addLayout(row)
        self.from_game = QCheckBox("Fill files from the base game (its data folder and packs) where it has them, "
                                   "instead of leaving them empty")
        self.from_game.setChecked(True)
        lay.addWidget(self.from_game)
        self.launcher = QCheckBox("A launcher: <name>.bat to start it with M2EX, and <name>.cfg")
        self.launcher.setChecked(True)
        lay.addWidget(self.launcher)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Plan it...")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(640, 640)

    def _pick_parent(self):
        d = QFileDialog.getExistingDirectory(self, "Where the mod folder goes", self.parent_dir.text())
        if d:
            self.parent_dir.setText(d)

    def _pick_source(self):
        d = QFileDialog.getExistingDirectory(self, "A mod to copy files from", self.source.text())
        if d:
            self.source.setText(d)

    def spec(self) -> newmod.NewModSpec:
        return newmod.NewModSpec(
            parent=Path(self.parent_dir.text().strip() or "."), name=self.name.text().strip(),
            groups=[k for k, cb in self.groups.items() if cb.isChecked()],
            source=Path(self.source.text().strip()) if self.source.text().strip() else None,
            starter_map=self.starter.isChecked(), width=self.w.value(), height=self.h.value(),
            launcher=self.launcher.isChecked(), from_game=self.from_game.isChecked())

    def _ok(self):
        problems = newmod.check(self.spec())
        if problems:
            QMessageBox.warning(self, "New mod folder", "\n\n".join(problems))
            return
        self.accept()
