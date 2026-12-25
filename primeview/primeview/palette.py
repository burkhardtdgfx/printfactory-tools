"""Befehlspalette und eigene Tastenkürzel (Punkt 332, seit 1.16.23).

Die Palette sucht über alle Befehle des Hauptfensters (Aktionen der Werkzeugleisten und Menüs) und über die Einträge
des Rechtsklickmenüs, das zur aktuellen Auswahl gehört (Objekte, Schneidekonturen, Seite). Tastenkürzel lassen sich
für die Befehle des Hauptfensters frei belegen; gespeichert werden nur Abweichungen vom Standard.
"""
from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QLabel,
                               QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QKeySequenceEdit,
                               QDialogButtonBox, QAbstractItemView)

_UML = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss", "Ä": "a", "Ö": "o", "Ü": "u", "&": ""})


def norm(t):
    """Suchtext: klein, ohne Umlaute, ohne Kaufmanns-Und."""
    return " ".join((t or "").translate(_UML).lower().split())


def split_text(t):
    """„Titel\\tKürzel“ → (Titel, Kürzel)."""
    t = (t or "").replace("&&", "\0").replace("&", "").replace("\0", "&")
    if "\t" in t:
        a, b = t.split("\t", 1)
        return a.strip(), b.strip()
    return t.strip(), ""


def seq_text(seqs):
    """Liste von QKeySequence → Anzeige „Strg+L; F10“."""
    out = []
    for s in seqs:
        try:
            x = s.toString(QKeySequence.NativeText)
        except Exception:
            x = ""
        if x:
            out.append(x)
    return "; ".join(out)


def portable(seqs):
    return "; ".join(s.toString(QKeySequence.PortableText) for s in seqs if not s.isEmpty())


def parse(text):
    """„Ctrl+L; F10“ → [QKeySequence]."""
    out = []
    for part in (text or "").split(";"):
        part = part.strip()
        if part:
            q = QKeySequence(part, QKeySequence.PortableText)
            if not q.isEmpty():
                out.append(q)
    return out


@dataclass
class Entry:
    title: str
    path: str = ""
    keys: str = ""
    enabled: bool = True
    tip: str = ""
    run: object = None          # Callable
    cid: str = ""
    key: str = field(default="", repr=False)

    def __post_init__(self):
        self.key = norm(f"{self.title} {self.path} {self.tip}")
        self.tkey = norm(self.title)


def score(e, words):
    """Rang eines Eintrags für die Suchwörter (None = passt nicht)."""
    if not words:
        return 0
    s = 0
    for w in words:
        if w not in e.key:
            return None
        if e.tkey.startswith(w):
            s -= 30
        elif (" " + w) in (" " + e.tkey):
            s -= 20
        elif w in e.tkey:
            s -= 10
    if not e.enabled:
        s += 50
    return s


class CommandPalette(QDialog):
    """Suchfeld + Trefferliste. Enter führt den markierten Befehl aus, Esc schließt."""

    def __init__(self, entries, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.entries = entries
        self.chosen = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Befehl suchen … (z. B. „überf“, „frei“, „kontur“)")
        self.ed.setClearButtonEnabled(True)
        lay.addWidget(self.ed)
        self.lst = QListWidget()
        self.lst.setUniformItemSizes(True)
        lay.addWidget(self.lst, 1)
        self.info = QLabel()
        self.info.setObjectName("muted")
        lay.addWidget(self.info)
        self.ed.textChanged.connect(self._fill)
        self.ed.installEventFilter(self)
        self.lst.itemActivated.connect(self._take)
        self.lst.itemClicked.connect(self._take)
        self._fill("")
        self.resize(640, 440)
        if parent is not None:
            g = parent.geometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 70)

    def _fill(self, text):
        words = norm(text).split()
        hits = []
        for k, e in enumerate(self.entries):
            sc = score(e, words)
            if sc is not None:
                hits.append((sc, k, e))
        hits.sort(key=lambda h: (h[0], h[1]))
        self.lst.clear()
        grey = QColor(140, 140, 140)
        for _sc, _k, e in hits[:300]:
            txt = e.title + (f"    —  {e.path}" if e.path else "") + (f"    [{e.keys}]" if e.keys else "")
            it = QListWidgetItem(txt)
            it.setData(Qt.UserRole, e)
            if e.tip:
                it.setToolTip(e.tip)
            if not e.enabled:
                it.setForeground(grey)
                it.setToolTip((e.tip + "\n" if e.tip else "") + "Im Moment nicht ausführbar")
            self.lst.addItem(it)
        if self.lst.count():
            first = next((i for i in range(self.lst.count())
                          if self.lst.item(i).data(Qt.UserRole).enabled), 0)
            self.lst.setCurrentRow(first)
        self.info.setText(f"{len(hits)} Befehl(e) · Enter ausführen · Esc schließen")

    def eventFilter(self, obj, ev):
        if obj is self.ed and ev.type() == ev.Type.KeyPress:
            k = ev.key()
            if k in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp):
                self.lst.keyPressEvent(ev)
                return True
            if k in (Qt.Key_Return, Qt.Key_Enter):
                it = self.lst.currentItem()
                if it is not None:
                    self._take(it)
                return True
        return super().eventFilter(obj, ev)

    def _take(self, it):
        e = it.data(Qt.UserRole)
        if e is None or not e.enabled:
            return
        self.chosen = e
        self.accept()


class ShortcutDialog(QDialog):
    """Tastenkürzel aller Befehle des Hauptfensters: rows = [(cid, Titel, Bereich, Standard [QKeySequence],
    aktuell [QKeySequence])]. result_map() = {cid: portabler Text} nur für Abweichungen vom Standard."""

    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tastenkürzel")
        self.rows = rows
        self.cur = {r[0]: list(r[4]) for r in rows}
        self.default = {r[0]: list(r[3]) for r in rows}
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.flt = QLineEdit()
        self.flt.setPlaceholderText("Befehl oder Kürzel suchen …")
        self.flt.setClearButtonEnabled(True)
        top.addWidget(self.flt, 1)
        lay.addLayout(top)
        self.tab = QTableWidget(len(rows), 4)
        self.tab.setHorizontalHeaderLabels(["Befehl", "Bereich", "Kürzel", "Standard"])
        self.tab.verticalHeader().setVisible(False)
        self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.tab.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tab.setColumnWidth(2, 200)
        for r, (cid, title, area, dflt, _cur) in enumerate(rows):
            self.tab.setItem(r, 0, QTableWidgetItem(title))
            self.tab.setItem(r, 1, QTableWidgetItem(area))
            self.tab.setItem(r, 2, QTableWidgetItem(""))
            self.tab.setItem(r, 3, QTableWidgetItem(seq_text(dflt)))
            self.tab.item(r, 0).setData(Qt.UserRole, cid)
        lay.addWidget(self.tab, 1)
        ed_row = QHBoxLayout()
        ed_row.addWidget(QLabel("Kürzel für den markierten Befehl:"))
        self.kedit = QKeySequenceEdit()
        try:
            self.kedit.setClearButtonEnabled(True)
        except Exception:
            pass
        try:
            self.kedit.setMaximumSequenceLength(1)
        except Exception:
            pass
        ed_row.addWidget(self.kedit, 1)
        self.b_set = QPushButton("Zuweisen")
        self.b_add = QPushButton("Hinzufügen")
        self.b_add.setToolTip("Zusätzliches Kürzel – der Befehl hat dann mehrere")
        self.b_clear = QPushButton("Entfernen")
        self.b_reset = QPushButton("Standard")
        for b in (self.b_set, self.b_add, self.b_clear, self.b_reset):
            ed_row.addWidget(b)
        lay.addLayout(ed_row)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color: #c0392b;")
        lay.addWidget(self.warn)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_all = bb.addButton("Alle auf Standard", QDialogButtonBox.ResetRole)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.flt.textChanged.connect(self._filter)
        self.tab.currentCellChanged.connect(lambda *_a: self._sel_changed())
        self.b_set.clicked.connect(lambda: self._assign(False))
        self.b_add.clicked.connect(lambda: self._assign(True))
        self.b_clear.clicked.connect(self._clear)
        self.b_reset.clicked.connect(self._reset_one)
        self.b_all.clicked.connect(self._reset_all)
        self.resize(820, 620)
        self._refresh()
        self.tab.selectRow(0)

    def _cid(self, r=None):
        r = self.tab.currentRow() if r is None else r
        if r < 0:
            return None
        return self.tab.item(r, 0).data(Qt.UserRole)

    def _sel_changed(self):
        cid = self._cid()
        if cid is None:
            return
        cur = self.cur.get(cid) or []
        self.kedit.setKeySequence(cur[0] if cur else QKeySequence())

    def _assign(self, add):
        cid = self._cid()
        q = self.kedit.keySequence()
        if cid is None or q.isEmpty():
            return
        cur = self.cur.get(cid) or []
        if add:
            if all(c != q for c in cur):
                cur = cur + [q]
        else:
            cur = [q]
        self.cur[cid] = cur
        self._refresh()

    def _clear(self):
        cid = self._cid()
        if cid is not None:
            self.cur[cid] = []
            self.kedit.clear()
            self._refresh()

    def _reset_one(self):
        cid = self._cid()
        if cid is not None:
            self.cur[cid] = list(self.default.get(cid) or [])
            self._sel_changed()
            self._refresh()

    def _reset_all(self):
        self.cur = {k: list(v) for k, v in self.default.items()}
        self._sel_changed()
        self._refresh()

    def conflicts(self):
        """{Kürzeltext: [cid, …]} für doppelt belegte Kürzel."""
        use = {}
        for cid, seqs in self.cur.items():
            for q in seqs:
                lst = use.setdefault(q.toString(QKeySequence.PortableText), [])
                if cid not in lst:
                    lst.append(cid)
        return {k: v for k, v in use.items() if len(v) > 1}

    def _refresh(self):
        conf = self.conflicts()
        bad = {c for v in conf.values() for c in v}
        red, norm_c = QColor(192, 57, 43), self.tab.palette().text().color()
        bold_ids = set()
        for r in range(self.tab.rowCount()):
            cid = self._cid(r)
            seqs = self.cur.get(cid) or []
            it = self.tab.item(r, 2)
            it.setText(seq_text(seqs))
            changed = portable(seqs) != portable(self.default.get(cid) or [])
            f = it.font()
            f.setBold(changed)
            it.setFont(f)
            for c in range(4):
                self.tab.item(r, c).setForeground(red if cid in bad else norm_c)
            if changed:
                bold_ids.add(cid)
        if conf:
            names = {self._cid(r): self.tab.item(r, 0).text() for r in range(self.tab.rowCount())}
            parts = [f"{QKeySequence(k, QKeySequence.PortableText).toString(QKeySequence.NativeText)}: "
                     + ", ".join(names.get(c, c) for c in v) for k, v in sorted(conf.items())]
            self.warn.setText("Doppelt belegt (wirkt nicht zuverlässig): " + " · ".join(parts))
        else:
            self.warn.setText("")
        self._filter(self.flt.text())

    def _filter(self, text):
        words = norm(text).split()
        for r in range(self.tab.rowCount()):
            hay = norm(" ".join(self.tab.item(r, c).text() for c in range(4)))
            self.tab.setRowHidden(r, any(w not in hay for w in words))

    def _ok(self):
        if self.conflicts():
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self, "Tastenkürzel", "Einige Kürzel sind doppelt belegt. Trotzdem übernehmen?",
                                    QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                return
        self.accept()

    def result_map(self):
        out = {}
        for cid, seqs in self.cur.items():
            if portable(seqs) != portable(self.default.get(cid) or []):
                out[cid] = portable(seqs) or "-"
        return out

