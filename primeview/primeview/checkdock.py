"""Panel „Produktionscheck“ und Ampel in der Statuszeile (Punkt 331, seit 1.16.23)."""
from PySide6.QtCore import Qt, Signal, QObject, QSize
from PySide6.QtGui import QPixmap, QPainter, QColor, QIcon
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem, QPushButton,
                               QToolButton, QMenu, QHeaderView)

from . import check

COL = {"red": QColor(214, 48, 49), "yellow": QColor(240, 173, 0), "green": QColor(46, 160, 67),
       "grey": QColor(150, 150, 150), "error": QColor(214, 48, 49), "warn": QColor(240, 173, 0),
       "info": QColor(52, 120, 200)}


def dot(color, size=12):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(COL.get(color, COL["grey"]))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


class Bridge(QObject):
    """Ergebnis des Hintergrund-Threads ins Hauptfenster (Signal über Threadgrenzen)."""
    done = Signal(int, object)


class Light(QToolButton):
    """Ampel in der Statuszeile; Klick öffnet/schließt das Panel."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoRaise(True)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(12, 12))
        self.set_state("grey", "Prüfung")

    def set_state(self, color, text, tip=""):
        self.setIcon(dot(color))
        self.setText(text)
        self.setToolTip((tip + "\n" if tip else "") + "Produktionscheck – Klick öffnet das Panel")


class CheckPanel(QWidget):
    """Befunde, nach Stufe sortiert; Klick zeigt die Stelle, „Beheben …“ öffnet die passende Funktion."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.head = QLabel("Noch nicht geprüft")
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Befund", "Seite", ""])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(False)
        self.tree.setWordWrap(True)
        hh = self.tree.header()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setStretchLastSection(False)
        self.tree.itemClicked.connect(lambda it, _c: self._show(it))
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.b_run = QPushButton("Neu prüfen")
        self.b_run.clicked.connect(lambda: self.win.run_check(force=True))
        self.b_which = QToolButton()
        self.b_which.setText("Prüfungen ▾")
        self.b_which.setPopupMode(QToolButton.InstantPopup)
        self.m_which = QMenu(self.b_which)
        self.m_which.aboutToShow.connect(self._fill_which)
        self.b_which.setMenu(self.m_which)
        row.addWidget(self.b_run)
        row.addWidget(self.b_which)
        row.addStretch(1)
        lay.addLayout(row)

    def _fill_which(self):
        m = self.m_which
        m.clear()
        off = set(getattr(self.win.settings, "check_off", None) or [])
        for cid, name in check.CHECKS:
            a = m.addAction(name)
            a.setCheckable(True)
            a.setChecked(cid not in off)
            a.toggled.connect(lambda on, c=cid: self.win.set_check_enabled(c, on))
        m.addSeparator()
        m.addAction("Einstellungen (Grenzwerte) …", self.win.open_settings)

    def set_running(self):
        self.head.setText("Prüfung läuft …")

    def show_findings(self, findings, note=""):
        self.tree.clear()
        order = {lv: i for i, lv in enumerate(check.LEVELS)}
        fs = sorted(findings, key=lambda f: (order.get(f["level"], 9), f.get("page") or 0))
        for f in fs:
            it = QTreeWidgetItem([f["title"], str(f["page"]) if f.get("page") else "Datei", ""])
            it.setIcon(0, dot(f["level"]))
            it.setToolTip(0, check.LEVEL_NAME.get(f["level"], "") + ": " + f["title"] + "\n\n" + (f.get("detail") or ""))
            it.setData(0, Qt.UserRole, f)
            self.tree.addTopLevelItem(it)
            if f.get("fix"):
                b = QPushButton(f.get("fix_label") or "Beheben …")
                b.setToolTip(f.get("detail") or "")
                b.clicked.connect(lambda _c=False, ff=f: self.win.check_fix(ff))
                self.tree.setItemWidget(it, 2, b)
        n = check.summary(findings)
        if not findings:
            self.head.setText("✓ Keine Befunde" + (f" – {note}" if note else ""))
        else:
            self.head.setText(f"{n['error']} Fehler · {n['warn']} Warnung(en) · {n['info']} Hinweis(e)"
                              + (f" – {note}" if note else "") + "\nKlick auf einen Befund zeigt die Stelle.")

    def _show(self, it):
        f = it.data(0, Qt.UserRole)
        if f:
            self.win.check_show(f)
