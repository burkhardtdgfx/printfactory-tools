"""Dialog „Farbnamen anpassen“: Ersetzen-Regeln, Präfix/Suffix, Leerzeichen, Vorschau."""
import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import convert


class RenameDialog(QDialog):
    def __init__(self, parent, title, swatches, rules, strip_dot, colors, n_palettes=1):
        super().__init__(parent)
        self.setWindowTitle(f"Farbnamen anpassen – {title}")
        self.resize(900, 620)
        self.swatches = swatches                 # Originale (nach Quelle, vor Regeln)
        self.strip_dot = strip_dot
        self.colors = colors
        self.rules = copy.deepcopy(rules) if rules else convert.empty_rules()
        self.rules.setdefault("overrides", {})

        lay = QVBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)

        # ---- links: Regeln ---------------------------------------------------
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 6, 0)
        lab = QLabel("ERSETZEN")
        lab.setObjectName("sech")
        ll.addWidget(lab)
        hint = QLabel("Ersetzen leer lassen = Text entfernen, z. B. „ MACal“ → „“. Regeln wirken von oben "
                      "nach unten.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        ll.addWidget(hint)
        self.tab = QTableWidget(0, 3)
        self.tab.setHorizontalHeaderLabels(["Suchen", "Ersetzen durch", "RegEx"])
        hv = self.tab.horizontalHeader()
        hv.setSectionResizeMode(0, QHeaderView.Stretch)
        hv.setSectionResizeMode(1, QHeaderView.Stretch)
        hv.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tab.verticalHeader().setVisible(False)
        self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.itemChanged.connect(self._changed)
        ll.addWidget(self.tab, 1)
        row = QHBoxLayout()
        b = QPushButton("+ Regel")
        b.clicked.connect(lambda: self._add_row("", "", False, edit=True))
        row.addWidget(b)
        b = QPushButton("Entfernen")
        b.clicked.connect(self._del_rows)
        row.addWidget(b)
        row.addStretch(1)
        ll.addLayout(row)

        f = QFormLayout()
        f.setContentsMargins(0, 8, 0, 0)
        self.ed_pre = QLineEdit(self.rules.get("prefix", ""))
        self.ed_pre.setPlaceholderText("z. B. „Mactac “")
        self.ed_suf = QLineEdit(self.rules.get("suffix", ""))
        self.ed_pre.textChanged.connect(self._changed)
        self.ed_suf.textChanged.connect(self._changed)
        f.addRow("Präfix", self.ed_pre)
        f.addRow("Suffix", self.ed_suf)
        self.chk_clean = QCheckBox("Leerzeichen bereinigen (doppelte, am Anfang/Ende)")
        self.chk_clean.setChecked(bool(self.rules.get("clean", True)))
        self.chk_clean.toggled.connect(self._changed)
        f.addRow("", self.chk_clean)
        ll.addLayout(f)
        self.lb_ov = QLabel("")
        self.lb_ov.setObjectName("muted")
        self.lb_ov.setWordWrap(True)
        ll.addWidget(self.lb_ov)
        self.b_ov = QPushButton("Einzeln geänderte Namen zurücksetzen")
        self.b_ov.clicked.connect(self._clear_overrides)
        ll.addWidget(self.b_ov)
        split.addWidget(left)

        # ---- rechts: Vorschau -------------------------------------------------
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        lab = QLabel("VORSCHAU")
        lab.setObjectName("sech")
        rl.addWidget(lab)
        self.prev = QTreeWidget()
        self.prev.setHeaderLabels(["Original", "Neu"])
        self.prev.setRootIsDecorated(False)
        self.prev.setUniformRowHeights(True)
        self.prev.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.prev.header().resizeSection(0, 230)
        rl.addWidget(self.prev, 1)
        self.lb_state = QLabel("")
        self.lb_state.setWordWrap(True)
        rl.addWidget(self.lb_state)
        split.addWidget(right)
        split.setSizes([420, 480])
        lay.addWidget(split, 1)

        row = QHBoxLayout()
        self.chk_all = QCheckBox(f"Regeln für alle {n_palettes} Paletten der Liste übernehmen")
        self.chk_all.setToolTip("Ersetzen, Präfix/Suffix und Leerzeichen für alle Paletten – einzeln geänderte "
                                "Namen bleiben je Palette")
        self.chk_all.setVisible(n_palettes > 1)
        row.addWidget(self.chk_all)
        row.addStretch(1)
        b = QPushButton("Alles zurücksetzen")
        b.clicked.connect(self._reset)
        row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Übernehmen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.bb = bb

        self._loading = True
        for r in self.rules.get("replace", []):
            self._add_row(r[0] if r else "", r[1] if len(r) > 1 else "", bool(len(r) > 2 and r[2]))
        if not self.rules.get("replace"):
            self._add_row("", "", False)
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._update)
        self._update()

    # ------------------------------------------------------------------
    def _add_row(self, find, repl, regex, edit=False):
        self._loading, was = True, self._loading
        r = self.tab.rowCount()
        self.tab.insertRow(r)
        self.tab.setItem(r, 0, QTableWidgetItem(find))
        self.tab.setItem(r, 1, QTableWidgetItem(repl))
        it = QTableWidgetItem()
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
        it.setCheckState(Qt.Checked if regex else Qt.Unchecked)
        it.setToolTip("Suchen als regulären Ausdruck auswerten (Python), Gruppen im Ersetzen mit \\1, \\2 …")
        self.tab.setItem(r, 2, it)
        self._loading = was
        if edit:
            self.tab.setCurrentCell(r, 0)
            self.tab.editItem(self.tab.item(r, 0))
        self._changed()

    def _del_rows(self):
        rows = sorted({i.row() for i in self.tab.selectedIndexes()}, reverse=True)
        if not rows and self.tab.currentRow() >= 0:
            rows = [self.tab.currentRow()]
        for r in rows:
            self.tab.removeRow(r)
        self._changed()

    def _clear_overrides(self):
        self.rules["overrides"] = {}
        self._changed()

    def _reset(self):
        self._loading = True
        self.tab.setRowCount(0)
        self.ed_pre.clear()
        self.ed_suf.clear()
        self.chk_clean.setChecked(True)
        self.rules["overrides"] = {}
        self._loading = False
        self._add_row("", "", False)

    def _changed(self, *_):
        if not getattr(self, "_loading", False) and hasattr(self, "_timer"):
            self._timer.start()

    def current_rules(self):
        rep = []
        for r in range(self.tab.rowCount()):
            find = self.tab.item(r, 0).text() if self.tab.item(r, 0) else ""
            repl = self.tab.item(r, 1).text() if self.tab.item(r, 1) else ""
            rx = self.tab.item(r, 2).checkState() == Qt.Checked if self.tab.item(r, 2) else False
            if find:
                rep.append([find, repl, rx])
        return {"replace": rep, "prefix": self.ed_pre.text(), "suffix": self.ed_suf.text(),
                "clean": self.chk_clean.isChecked(), "overrides": dict(self.rules.get("overrides", {}))}

    def _update(self):
        rules = self.current_rules()
        errs = convert.rule_errors(rules)
        new = convert.apply_names(self.swatches, rules, self.strip_dot)
        dup = convert.duplicate_names(new)
        self.prev.clear()
        changed = 0
        items = []
        ov = rules["overrides"]
        for old, nw in zip(self.swatches, new):
            it = QTreeWidgetItem([old.name, nw.name])
            if nw.name != old.name:
                changed += 1
                f = it.font(1)
                f.setBold(True)
                it.setFont(1, f)
            if old.name in ov:
                it.setToolTip(1, "einzeln geändert")
                it.setForeground(1, QColor(self.colors["head"]))
            if nw.name in dup:
                it.setForeground(1, QColor(self.colors["err"]))
                it.setToolTip(1, "doppelter Name – wird beim Speichern durchnummeriert")
            items.append(it)
        self.prev.addTopLevelItems(items)
        n_ov = len([k for k in ov if any(s.name == k for s in self.swatches)])
        self.lb_ov.setText(f"{n_ov} Name(n) einzeln geändert (Doppelklick in der Farbliste)" if n_ov else
                           "Einzelne Namen: Doppelklick auf den Namen in der Farbliste")
        self.b_ov.setEnabled(bool(n_ov))
        lines = [f"{changed} von {len(self.swatches)} Namen geändert"]
        col = self.colors["muted"]
        if dup:
            lines.append(f"<span style='color:{self.colors['err']}'>⚠ {len(dup)} Name(n) doppelt</span>")
        for e in errs:
            lines.append(f"<span style='color:{self.colors['err']}'>✕ {e}</span>")
        self.lb_state.setText(f"<span style='color:{col}'>" + "<br>".join(lines) + "</span>")
        self.bb.button(QDialogButtonBox.Ok).setEnabled(not errs)
