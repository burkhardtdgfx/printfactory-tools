"""Fenster „Farbe suchen“: die ähnlichsten Spotfarben zu einem Lab-Wert."""
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence, QPainter, QPixmap, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QMenu, QPushButton, QSpinBox, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout)

from . import convert, match
from .libpick_dialog import LibraryPickDialog, CAT_LABEL


def _swatch(rgb, w=34, h=18):
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setPen(QColor(128, 128, 128, 160))
    p.setBrush(QColor(*rgb))
    p.drawRoundedRect(0, 1, w - 2, h - 3, 3, 3)
    p.end()
    return QIcon(pm)


def _hide_spin_buttons(sp):
    """Pfeiltasten ausblenden wie in ArgyllCal/PageView (Mausrad und Pfeiltasten gehen weiter).
    NoButtons lässt mit Fusion + pf_style das Eingabefeld auf 1 px schrumpfen."""
    cls = type(sp).__name__
    sp.setStyleSheet(f"{cls} {{ padding: 3px 6px; }}"
                     f"{cls}::up-button, {cls}::down-button {{ width: 0; border: none; }}"
                     f"{cls}::up-arrow, {cls}::down-arrow {{ image: none; width: 0; height: 0; }}")


def _rgb(lab):
    return convert._lab_to_srgb(*lab)


def _f(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


def _esc(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class MatchDialog(QDialog):
    """Nicht modal; main liefert Einstellungen, Farben, geladene Paletten."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        s = main.settings
        self.setWindowTitle("Farbe suchen – ähnlichste Spotfarben")
        self.resize(820, 600)
        self._libs = None               # (Bibliotheken, Ordner, ausgeschaltet)
        self._libkey = None
        self._ref = None                # Bezugsfarbe (Name, Quelle, Lab, Art) oder None

        lay = QVBoxLayout(self)
        lay.setSpacing(8)

        # ---- Suchwert -----------------------------------------------------
        row = QHBoxLayout()
        self.sp = []
        for label, lo, hi in (("L", 0.0, 100.0), ("a", -128.0, 128.0), ("b", -128.0, 128.0)):
            row.addWidget(QLabel(label))
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(2)
            sp.setSingleStep(0.5)
            sp.setKeyboardTracking(False)
            sp.setFixedWidth(92)
            _hide_spin_buttons(sp)
            sp.valueChanged.connect(self._lab_edited)
            row.addWidget(sp)
            row.addSpacing(6)
            self.sp.append(sp)
        self.patch = QLabel()
        self.patch.setFixedSize(54, 26)
        self.patch.setFrameShape(QFrame.Box)
        row.addWidget(self.patch)
        row.addSpacing(8)
        b = QToolButton()
        b.setText("Einfügen")
        b.setToolTip("Lab-Wert aus der Zwischenablage, z. B. „67,0 / 66,0 / 60,0“ oder „67 66 60“")
        b.clicked.connect(self.paste_lab)
        row.addWidget(b)
        self.b_sel = QToolButton()
        self.b_sel.setText("Aus Farbliste")
        self.b_sel.setToolTip("Lab-Wert der markierten Farbe in der Farbliste übernehmen")
        self.b_sel.clicked.connect(self.take_selected)
        row.addWidget(self.b_sel)
        self.b_lib = QToolButton()
        self.b_lib.setText("Aus Bibliothek …")
        self.b_lib.setToolTip("Bezugsfarbe aus allen Spotfarben-Bibliotheken wählen (Strg+B)")
        self.b_lib.clicked.connect(self.pick_from_library)
        row.addWidget(self.b_lib)
        row.addStretch(1)
        lay.addLayout(row)
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+B"))
        a.triggered.connect(self.pick_from_library)
        self.addAction(a)

        self.lb_ref = QLabel("")
        self.lb_ref.setWordWrap(True)
        self.lb_ref.setVisible(False)
        lay.addWidget(self.lb_ref)

        # ---- Optionen -----------------------------------------------------
        row = QHBoxLayout()
        row.addWidget(QLabel("Anzahl"))
        self.sp_n = QSpinBox()
        self.sp_n.setRange(1, 200)
        self.sp_n.setValue(int(s.match_n or 10))
        self.sp_n.setFixedWidth(64)
        _hide_spin_buttons(self.sp_n)
        self.sp_n.valueChanged.connect(self._schedule)
        row.addWidget(self.sp_n)
        row.addSpacing(10)
        self.cb_f = QComboBox()
        for k, (t, _fn) in match.FORMULAS.items():
            self.cb_f.addItem(t, k)
        self.cb_f.setCurrentIndex(max(0, self.cb_f.findData(s.match_formula)))
        self.cb_f.setToolTip("ΔE00 (CIEDE2000) entspricht dem Eindruck am besten; ΔE76 = Abstand im Lab-Raum")
        self.cb_f.currentIndexChanged.connect(self._schedule)
        row.addWidget(self.cb_f)
        row.addSpacing(16)
        self.chk_libs = QCheckBox("Spotfarben-Bibliotheken")
        self.chk_libs.setChecked(bool(s.match_libs))
        self.chk_pals = QCheckBox("geladene Paletten")
        self.chk_pals.setChecked(bool(s.match_pals))
        self.chk_off = QCheckBox("auch ausgeschaltete")
        self.chk_off.setToolTip("Auch die in ProofView/PrimeView ausgeschalteten Bibliotheken durchsuchen")
        self.chk_off.setChecked(bool(s.match_off))
        for c in (self.chk_libs, self.chk_pals, self.chk_off):
            c.toggled.connect(self._schedule)
            row.addWidget(c)
        row.addStretch(1)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.lb_cats = QLabel("Bibliotheken:")
        row.addWidget(self.lb_cats)
        self.chk_cat = {}
        cats = set(s.match_cats if isinstance(s.match_cats, list) else match.CATEGORIES)
        tips = {"foil": "Folienbibliotheken (Oracal, X-Film, Grafitack, MACal, PMF, Avery, 3M …)",
                "print": "Druckfarben (PANTONE, HKS, CMYK-Paletten …)",
                "other": "Sonstige (RAL, RGB-Paletten, Funktionsfarben, eigene Bibliotheken …)"}
        for c in match.CATEGORIES:
            cb = QCheckBox(match.CAT_PLURAL[c])
            cb.setChecked(c in cats)
            cb.setToolTip(tips[c] + "\nDie Einordnung einer Bibliothek lässt sich in „Aus Bibliothek …“ "
                          "per Rechtsklick ändern.")
            cb.toggled.connect(self._schedule)
            row.addWidget(cb)
            self.chk_cat[c] = cb
        row.addStretch(1)
        lay.addLayout(row)
        self.chk_libs.toggled.connect(self._libs_enabled)
        self._libs_enabled()

        row = QHBoxLayout()
        self.lb_src = QLabel("")
        self.lb_src.setObjectName("muted")
        self.lb_src.setWordWrap(True)
        row.addWidget(self.lb_src, 1)
        b = QToolButton()
        b.setText("Ordner …")
        b.setToolTip("Anderen Bibliotheksordner durchsuchen (Rechtsklick: zurück zur Einstellung aus ProofView)")
        b.clicked.connect(self._pick_dir)
        b.setContextMenuPolicy(Qt.CustomContextMenu)
        b.customContextMenuRequested.connect(lambda _p: self._set_dir(""))
        row.addWidget(b)
        b = QToolButton()
        b.setText("↻")
        b.setToolTip("Bibliotheken neu einlesen")
        b.clicked.connect(self._reload)
        row.addWidget(b)
        lay.addLayout(row)

        # ---- Ergebnis -----------------------------------------------------
        self.res = QTreeWidget()
        self.res.setHeaderLabels(["#", "", "Name", "Quelle", "Art", "L", "a", "b", "ΔE"])
        self.res.setRootIsDecorated(False)
        self.res.setUniformRowHeights(True)
        self.res.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.res.setIconSize(QPixmap(34, 18).size())
        hv = self.res.header()
        hv.setStretchLastSection(False)
        hv.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hv.setSectionResizeMode(1, QHeaderView.Fixed)
        hv.resizeSection(1, 46)
        hv.setSectionResizeMode(2, QHeaderView.Stretch)
        hv.setSectionResizeMode(3, QHeaderView.Interactive)
        hv.resizeSection(3, 200)
        for c in range(4, 9):
            hv.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.res.setContextMenuPolicy(Qt.CustomContextMenu)
        self.res.customContextMenuRequested.connect(self._menu)
        self.res.itemDoubleClicked.connect(lambda it, _c: self._as_ref(it))
        lay.addWidget(self.res, 1)
        a = QAction(self)
        a.setShortcut(QKeySequence.Copy)
        a.triggered.connect(lambda: self._copy(self.res.selectedItems(), names=True))
        self.addAction(a)

        row = QHBoxLayout()
        self.lb_info = QLabel("")
        self.lb_info.setObjectName("muted")
        self.lb_info.setWordWrap(True)
        row.addWidget(self.lb_info, 1)
        b = QPushButton("Schließen")
        b.clicked.connect(self.close)
        row.addWidget(b)
        lay.addLayout(row)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.search)
        lab = s.match_lab if isinstance(s.match_lab, list) and len(s.match_lab) == 3 else [50, 0, 0]
        self.set_lab(lab, run=False)

    # ------------------------------------------------------------------
    def set_lab(self, lab, run=True, ref=None):
        for sp, v in zip(self.sp, lab):
            sp.blockSignals(True)
            sp.setValue(float(v))
            sp.blockSignals(False)
        self._set_ref(ref)
        if run:
            self.search()
        else:
            self._schedule()

    def _set_ref(self, ref):
        self._ref = ref
        if ref is None:
            self.lb_ref.setVisible(False)
            self.lb_ref.setText("")
            return
        name, src, lab, cat = ref
        art = CAT_LABEL.get(cat, "")
        self.lb_ref.setText(f"Bezug: <b>{_esc(name)}</b> · {_esc(src)}" + (f" ({art})" if art else "")
                            + f" · L {_f(lab[0])}  a {_f(lab[1])}  b {_f(lab[2])}")
        self.lb_ref.setToolTip("Die Bezugsfarbe selbst steht nicht in der Ergebnisliste. "
                               "Eine Änderung an L, a oder b hebt den Bezug auf.")
        self.lb_ref.setVisible(True)

    def _lab_edited(self, *_):
        if self._ref is not None:
            self._set_ref(None)
        self._schedule()

    def _libs_enabled(self, *_):
        on = self.chk_libs.isChecked()
        self.lb_cats.setEnabled(on)
        for cb in self.chk_cat.values():
            cb.setEnabled(on)

    def _as_ref(self, it):
        d = it.data(2, Qt.UserRole) if it is not None else None
        if d:
            name, lab, src, cat = d
            self.set_lab(lab, ref=(name, src, lab, cat))

    def _on_category(self, path, cat):
        s = self.main.settings
        k = match.cat_key(path)
        if cat:
            s.lib_cat[k] = cat
        else:
            s.lib_cat.pop(k, None)
        if self._libs is not None:
            match.apply_categories(self._libs[0], s.lib_cat)
        self._schedule()

    def pick_from_library(self):
        """Auswahlfenster mit allen Bibliotheken (unabhängig vom Art-Filter der Suche)."""
        s = self.main.settings
        libs, _folder, _n_off = self._library_sources()
        sources = [dict(title=l.title, path=l.path, cat=l.category, auto=l.auto_category,
                        reason=getattr(l, "auto_reason", ""), colors=l.colors, kind="lib") for l in libs]
        if self.chk_pals.isChecked():
            pals, _skipped = self.main.palette_labs()
            for title, colors in pals:
                if colors:
                    sources.append(dict(title=title, path="pal:" + title, cat="pal", auto="pal",
                                        reason="", colors=colors, kind="pal"))
        if not sources:
            self.lb_info.setText("Keine Bibliothek gefunden – Ordner prüfen („Ordner …“)")
            return
        dlg = LibraryPickDialog(self, sources, s, _swatch, _rgb, _f, self._on_category)
        if dlg.exec() and dlg.choice:
            name, src, lab, cat = dlg.choice
            self.set_lab(lab, ref=(name, src, lab, cat))
        s.save()

    def lab(self):
        return tuple(sp.value() for sp in self.sp)

    def paste_lab(self):
        lab = match.parse_lab(QGuiApplication.clipboard().text())
        if lab is None:
            self.lb_info.setText("Kein Lab-Wert in der Zwischenablage (erwartet drei Zahlen L, a, b)")
            return
        self.set_lab(lab)

    def take_selected(self):
        lab = self.main.selected_lab()
        if lab is None:
            self.lb_info.setText("In der Farbliste ist keine Farbe markiert (CMYK braucht ein CMYK-Profil)")
            return
        self.set_lab(lab)

    def _schedule(self, *_):
        self._timer.start()

    def _pick_dir(self):
        start = self.main.settings.match_dir or match.proofview_config()[0] or match.default_dir()
        d = QFileDialog.getExistingDirectory(self, "Bibliotheksordner wählen", start)
        if d:
            self._set_dir(os.path.normpath(d))

    def _set_dir(self, d):
        self.main.settings.match_dir = d
        self._libs = None
        self.search()

    def _reload(self):
        match._cache.clear()
        self._libs = None
        self.search()

    def _library_sources(self):
        key = (self.main.settings.match_dir, self.chk_off.isChecked())
        if self._libs is None or self._libkey != key:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._libs = match.libraries(self.main.settings.match_dir or None, self.chk_off.isChecked(),
                                             self.main.settings.lib_cat)
            finally:
                QApplication.restoreOverrideCursor()
            self._libkey = key
        return self._libs

    def search(self):
        self._timer.stop()
        target = self.lab()
        self.patch.setStyleSheet("background: rgb(%d,%d,%d);" % _rgb(target))
        sources, info = [], []
        n_colors = 0
        if self.chk_libs.isChecked():
            libs, folder, n_off = self._library_sources()
            cats = {c for c, cb in self.chk_cat.items() if cb.isChecked()}
            per = {c: 0 for c in match.CATEGORIES}
            used = 0
            for lib in libs:
                if lib.category not in cats:
                    continue
                sources.append(((lib.title, lib.category), lib.colors))
                n_colors += len(lib)
                per[lib.category] += 1
                used += 1
            parts = ", ".join(f"{per[c]} {match.CAT_PLURAL[c]}" for c in match.CATEGORIES if c in cats)
            txt = f"{used} von {len(libs)} Bibliothek(en)" if used != len(libs) else f"{len(libs)} Bibliothek(en)"
            txt += f" ({parts}) in {folder or '–'}" if parts else f" in {folder or '–'}"
            if n_off and not self.chk_off.isChecked():
                txt += f" · {n_off} ausgeschaltet (wie in ProofView/PrimeView)"
            if self.main.settings.match_dir:
                txt += " · eigener Ordner"
            info.append(txt)
        if self.chk_pals.isChecked():
            pals, skipped = self.main.palette_labs()
            for title, colors in pals:
                sources.append(((title, "pal"), colors))
                n_colors += len(colors)
            t = f"{len(pals)} geladene Palette(n)"
            if skipped:
                t += f" · {skipped} CMYK-Farbe(n) ohne CMYK-Profil übersprungen"
            info.append(t)
        self.lb_src.setText("  ·  ".join(info) if info else "Keine Quelle gewählt")
        fkey = self.cb_f.currentData()
        n = self.sp_n.value()
        ref = self._ref
        rows = match.nearest(target, sources, n + (3 if ref else 0), fkey) if sources else []
        hidden = 0
        if ref is not None:
            keep = []
            for r in rows:
                if r[1] == ref[0] and r[2][0] == ref[1] and match.delta_e76(r[3], ref[2]) < 0.01:
                    hidden += 1
                    continue
                keep.append(r)
            rows = keep
        rows = rows[:n]
        fname = match.FORMULAS[fkey][0]
        self.res.headerItem().setText(8, fname)
        self.res.clear()
        items = []
        for i, (de, name, (src, cat), lab) in enumerate(rows, 1):
            art = CAT_LABEL.get(cat, "")
            it = QTreeWidgetItem([str(i), "", name, src, art, _f(lab[0]), _f(lab[1]), _f(lab[2]), _f(de)])
            it.setIcon(1, _swatch(_rgb(lab)))
            it.setData(2, Qt.UserRole, (name, lab, src, cat))
            it.setToolTip(2, f"{name}\n{src} ({art})\nL {_f(lab[0])}  a {_f(lab[1])}  b {_f(lab[2])}\n"
                             f"{fname} {_f(de)} · Doppelklick: als Bezug übernehmen und weitersuchen")
            it.setToolTip(3, f"{src} ({art})")
            for c in range(5, 9):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            it.setTextAlignment(0, Qt.AlignRight | Qt.AlignVCenter)
            if de <= 1.0:
                it.setForeground(8, QColor(self.main.colors["ok"]))
            elif de > 5.0:
                it.setForeground(8, QColor(self.main.colors["muted"]))
            items.append(it)
        self.res.addTopLevelItems(items)
        info = f"{n_colors} Farben durchsucht" if sources else ""
        if hidden:
            info += " · Bezugsfarbe selbst nicht aufgeführt"
        self.lb_info.setText(info)
        s = self.main.settings
        s.match_lab = [round(v, 2) for v in target]
        s.match_n, s.match_formula = self.sp_n.value(), fkey
        s.match_libs, s.match_pals = self.chk_libs.isChecked(), self.chk_pals.isChecked()
        s.match_off = self.chk_off.isChecked()
        s.match_cats = [c for c in match.CATEGORIES if self.chk_cat[c].isChecked()]

    # ------------------------------------------------------------------
    def _copy(self, items, names=True):
        rows = [it.data(2, Qt.UserRole) for it in items if it.data(2, Qt.UserRole)]
        if not rows:
            return
        if names:
            txt = "\n".join(r[0] for r in rows)
        else:
            txt = "\n".join(f"{_f(r[1][0])} / {_f(r[1][1])} / {_f(r[1][2])}" for r in rows)
        QGuiApplication.clipboard().setText(txt)
        self.lb_info.setText(("Name" if names else "Lab-Wert") + (" kopiert" if len(rows) == 1 else "e kopiert"))

    def _menu(self, pos):
        it = self.res.itemAt(pos)
        sel = self.res.selectedItems() or ([it] if it else [])
        m = QMenu(self)
        m.addAction("Name kopieren", lambda: self._copy(sel, True)).setEnabled(bool(sel))
        m.addAction("Lab-Wert kopieren", lambda: self._copy(sel, False)).setEnabled(bool(sel))
        if it is not None:
            m.addSeparator()
            m.addAction("Als Bezug übernehmen und weitersuchen", lambda: self._as_ref(it))
        m.exec(self.res.viewport().mapToGlobal(pos))

    def closeEvent(self, e):
        self.main.settings.save()
        super().closeEvent(e)
