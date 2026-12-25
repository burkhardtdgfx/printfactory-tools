"""Dialog „Spotfarben-Bibliotheken“: Ordner, Auswahl und Reihenfolge – wie in ProofView unter
Einstellungen → Spotfarben und gemeinsam mit ProofView gespeichert."""
import copy
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QComboBox, QCheckBox,
                               QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QLabel,
                               QFileDialog, QListWidget, QListWidgetItem, QAbstractItemView)

from . import spotlib

DUP_DE = 1.0        # wie im Dialog „Farben ersetzen“


def count_dups(libs):
    """Namen, die in mehreren der Bibliotheken mit verschiedenen Werten stehen (ΔE76 > DUP_DE)."""
    first, n = {}, set()
    for lib in libs:
        for k, (_name, lab) in lib.colors.items():
            f = first.get(k)
            if f is None:
                first[k] = lab
            elif k not in n and sum((a - b) ** 2 for a, b in zip(f, lab)) ** 0.5 > DUP_DE:
                n.add(k)
    return len(n)


class SpotLibDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Spotfarben-Bibliotheken")
        self.setMinimumWidth(640)
        self.resize(720, 560)
        self.cfg = cfg
        self._by_path = {}
        lay = QVBoxLayout(self)
        f = QFormLayout()
        lay.addLayout(f)

        self.lib_dir = QLineEdit(cfg.spotlib_dir)
        auto = spotlib.default_dir()
        self.lib_dir.setPlaceholderText(f"automatisch: {auto}" if auto else
                                        f"automatisch: {spotlib.PF_LIBRARY_DIR} (nicht gefunden)")
        b = QPushButton("…")
        b.setFixedWidth(36)
        b.clicked.connect(self._pick_dir)
        a = QPushButton("Automatisch")
        a.clicked.connect(lambda: (self.lib_dir.setText(""), self._fill()))
        self.lib_dir.editingFinished.connect(self._fill)
        row = QHBoxLayout()
        row.addWidget(self.lib_dir, 1)
        row.addWidget(b)
        row.addWidget(a)
        f.addRow("Bibliotheksordner:", row)

        self.libs = QListWidget()
        self.libs.setDragDropMode(QAbstractItemView.InternalMove)
        self.libs.setMinimumHeight(260)
        self.libs.setToolTip("Häkchen = verwenden. Reihenfolge per Ziehen: Kommt ein Name in "
                             "mehreren Bibliotheken vor, gilt die oberste.")
        lay.addWidget(self.libs, 1)
        r2 = QHBoxLayout()
        b_all = QPushButton("Alle an")
        b_none = QPushButton("Alle aus")
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none.clicked.connect(lambda: self._check_all(False))
        r2.addWidget(b_all)
        r2.addWidget(b_none)
        self.dup_lbl = QLabel("")
        self.dup_lbl.setObjectName("muted")
        r2.addWidget(self.dup_lbl, 1)
        lay.addLayout(r2)

        f2 = QFormLayout()
        lay.addLayout(f2)
        self.mode = QComboBox()
        self.mode.addItem("Immer bei Treffer (wie PrintFactory)", "always")
        self.mode.addItem("Nur ohne Lab-Wert in der PDF", "nolab")
        self.mode.setCurrentIndex(max(self.mode.findData(cfg.spotlib_mode), 0))
        f2.addRow("Bibliothekswert verwenden:", self.mode)
        self.similar = QCheckBox("Ähnliche Namen zuordnen (PANT 2955 C → PANTONE 2955 C)")
        self.similar.setChecked(cfg.spotlib_similar)
        f2.addRow("", self.similar)
        hint = QLabel("Gilt gemeinsam für PrimeView und ProofView (gespeichert in den Einstellungen von "
                      "ProofView). Ist ProofView gerade geöffnet, übernimmt es die Änderung beim "
                      "nächsten Start – Einstellungen dort vorher nicht mit OK bestätigen, sonst "
                      "gilt wieder die alte Auswahl.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self.libs.itemChanged.connect(lambda _it: self._update_dups())
        self.libs.model().rowsMoved.connect(lambda *_a: self._update_dups())
        self._fill()

    # ------------------------------------------------------------------
    def _pick_dir(self):
        start = self.lib_dir.text() or spotlib.default_dir() or ""
        d = QFileDialog.getExistingDirectory(self, "Ordner mit Spotfarben-Bibliotheken", start)
        if d:
            self.lib_dir.setText(os.path.normpath(d))
            self._fill()

    def _paths(self):
        return [self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())]

    def _fill(self):
        """Bibliotheken des Ordners (gespeicherte bzw. aktuelle Reihenfolge, Häkchen)."""
        folder = self.lib_dir.text().strip() or spotlib.default_dir()
        if getattr(self, "_folder", None) == folder and self.libs.count():
            return
        if self.libs.count() and any(self._paths()):
            order = [p for p in self._paths() if p]
            off = {self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())
                   if self.libs.item(i).checkState() != Qt.Checked}
        else:
            order, off = list(self.cfg.spotlib_order or []), set(self.cfg.spotlib_off or [])
        self._folder = folder
        self.libs.blockSignals(True)
        self.libs.clear()
        try:
            libs = spotlib.scan(folder)
        except Exception:
            libs = []
        self._by_path = {l.path: l for l in libs}
        pos = {p: i for i, p in enumerate(order)}
        libs.sort(key=lambda l: (pos.get(l.path, 10_000), l.path.lower()))
        for lib in libs:
            rel = os.path.relpath(lib.path, folder) if folder else lib.path
            show_rel = os.path.splitext(rel)[0] != lib.title
            it = QListWidgetItem(f"{lib.title}  ·  {len(lib)} Farben"
                                 + ("  ·  Lab aus Spektren" if lib.spectral else "")
                                 + (f"  ·  {rel}" if show_rel else ""))
            it.setData(Qt.UserRole, lib.path)
            it.setToolTip(lib.path)
            it.setFlags((it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
                        & ~Qt.ItemIsDropEnabled)
            it.setCheckState(Qt.Unchecked if lib.path in off else Qt.Checked)
            self.libs.addItem(it)
        if not libs:
            it = QListWidgetItem("Keine Bibliotheken (.cxf / .csv) gefunden" if folder else
                                 "Kein Bibliotheksordner")
            it.setFlags(Qt.NoItemFlags)
            self.libs.addItem(it)
        self.libs.blockSignals(False)
        self._update_dups()

    def _check_all(self, on):
        self.libs.blockSignals(True)
        for i in range(self.libs.count()):
            it = self.libs.item(i)
            if it.data(Qt.UserRole):
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.libs.blockSignals(False)
        self._update_dups()

    def _active(self):
        out = []
        for i in range(self.libs.count()):
            it = self.libs.item(i)
            p = it.data(Qt.UserRole)
            if p and it.checkState() == Qt.Checked and p in self._by_path:
                out.append(self._by_path[p])
        return out

    def _update_dups(self):
        act = self._active()
        n = count_dups(act)
        ncol = sum(len(l) for l in act)
        txt = f"{len(act)} aktiv · {ncol} Farben"
        if n:
            txt += f" · ⚠ {n} Namen in mehreren Bibliotheken mit verschiedenen Werten"
        elif act:
            txt += " · keine abweichenden Doppelnamen"
        self.dup_lbl.setText(txt)

    # ------------------------------------------------------------------
    def result_config(self):
        c = copy.copy(self.cfg)
        c.spotlib_dir = self.lib_dir.text().strip()
        paths = [p for p in self._paths() if p]
        if paths:
            c.spotlib_order = paths
            c.spotlib_off = [self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())
                             if self.libs.item(i).data(Qt.UserRole)
                             and self.libs.item(i).checkState() != Qt.Checked]
        c.spotlib_mode = self.mode.currentData() or "always"
        c.spotlib_similar = self.similar.isChecked()
        c.from_proofview = True
        return c
