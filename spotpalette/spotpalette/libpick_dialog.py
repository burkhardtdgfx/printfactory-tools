"""Fenster „Aus Bibliothek wählen“: Bezugsfarbe für „Farbe suchen“ aus allen Spotfarben-Bibliotheken.

Die Bibliotheken sind nach Art (Folie / Druckfarbe / Sonstige) gefiltert und als Gruppen aufgeführt;
die Farben einer Gruppe werden erst beim Aufklappen bzw. bei einer Suche angelegt (über 14 000
Farben in 98 Bibliotheken). Die Einordnung einer Bibliothek lässt sich per Rechtsklick ändern.
"""
from PySide6.QtCore import Qt, QTimer, QByteArray, QSize
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from . import match

PAL = "pal"                         # Art der geladenen Paletten (nur hier im Fenster)
CAT_LABEL = dict(match.CAT_TEXT, **{PAL: "Palette"})
SEARCH_CAP = 3000                   # höchstens so viele Treffer anzeigen
ROLE = Qt.UserRole


def _norm(t):
    return " ".join((t or "").lower().replace(",", ".").split())


class LibraryPickDialog(QDialog):
    """sources: [dict(title, path, cat, auto, reason, colors, kind)]; kind "lib" oder "pal".
    on_category(path, Art | None): Einordnung ändern (None = automatisch)."""

    def __init__(self, parent, sources, settings, swatch, rgb, fmt, on_category=None):
        super().__init__(parent)
        self.setWindowTitle("Bezugsfarbe aus Bibliothek wählen")
        self.sources = sources
        self.settings = settings
        self._swatch, self._rgb, self._f = swatch, rgb, fmt
        self.on_category = on_category
        self.choice = None              # (Name, Quelle, Lab, Art)
        self.resize(760, 640)
        if settings.pick_geometry:
            try:
                self.restoreGeometry(QByteArray.fromBase64(settings.pick_geometry.encode()))
            except Exception:
                pass

        lay = QVBoxLayout(self)
        lay.setSpacing(8)

        row = QHBoxLayout()
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Name suchen, z. B. „215“, „pantone 485“ oder „cyan“")
        self.ed.setClearButtonEnabled(True)
        self.ed.textChanged.connect(self._schedule)
        row.addWidget(self.ed, 1)
        self.cb_lib = QComboBox()
        self.cb_lib.setMinimumWidth(260)
        self.cb_lib.setToolTip("Nur in einer Bibliothek suchen")
        self.cb_lib.currentIndexChanged.connect(self._lib_changed)
        row.addWidget(self.cb_lib)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Zeigen:"))
        self.chk = {}
        cats = set(settings.pick_cats or match.CATEGORIES)
        for c in match.CATEGORIES:
            cb = QCheckBox(match.CAT_PLURAL[c])
            cb.setChecked(c in cats)
            cb.toggled.connect(self._cats_changed)
            row.addWidget(cb)
            self.chk[c] = cb
        if any(s["kind"] == "pal" for s in sources):
            cb = QCheckBox("geladene Paletten")
            cb.setChecked(True)
            cb.toggled.connect(self._cats_changed)
            row.addWidget(cb)
            self.chk[PAL] = cb
        row.addStretch(1)
        hint = QLabel("Rechtsklick auf eine Bibliothek: Art ändern")
        hint.setObjectName("muted")
        row.addWidget(hint)
        lay.addLayout(row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Art", "L", "a", "b"])
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setIconSize(QSize(34, 18))
        hv = self.tree.header()
        hv.setStretchLastSection(False)
        hv.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3, 4):
            hv.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tree.itemExpanded.connect(self._fill_group)
        self.tree.itemDoubleClicked.connect(self._double)
        self.tree.currentItemChanged.connect(self._current)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.tree, 1)

        row = QHBoxLayout()
        self.lb_info = QLabel("")
        self.lb_info.setObjectName("muted")
        self.lb_info.setWordWrap(True)
        row.addWidget(self.lb_info, 1)
        self.b_ok = QPushButton("Übernehmen")
        self.b_ok.setDefault(True)
        self.b_ok.setEnabled(False)
        self.b_ok.clicked.connect(self._take_current)
        row.addWidget(self.b_ok)
        b = QPushButton("Abbrechen")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        lay.addLayout(row)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self.rebuild)

        self._fill_combo(settings.pick_lib)
        self.rebuild()
        self.ed.setFocus()

    # ------------------------------------------------------------------
    def _cat_text(self, src):
        t = CAT_LABEL.get(src["cat"], "")
        if src["kind"] == "lib" and src["cat"] != src["auto"]:
            t += " (eigene Einordnung)"
        return t

    def _fill_combo(self, keep=""):
        self.cb_lib.blockSignals(True)
        self.cb_lib.clear()
        self.cb_lib.addItem("Alle Bibliotheken", "")
        for s in self._visible_sources(ignore_lib=True):
            self.cb_lib.addItem(f"{s['title']}  ·  {CAT_LABEL.get(s['cat'], '')}", s["path"])
        i = self.cb_lib.findData(keep) if keep else 0
        self.cb_lib.setCurrentIndex(max(0, i))
        self.cb_lib.blockSignals(False)

    def _visible_sources(self, ignore_lib=False):
        on = {c for c, cb in self.chk.items() if cb.isChecked()}
        lib = "" if ignore_lib else (self.cb_lib.currentData() or "")
        out = []
        for s in self.sources:
            if lib:
                if s["path"] == lib:
                    out.append(s)
                continue
            if s["cat"] in on:
                out.append(s)
        return out

    def _schedule(self, *_):
        self._timer.start()

    def _lib_changed(self, *_):
        self.settings.pick_lib = self.cb_lib.currentData() or ""
        self.rebuild()

    def _cats_changed(self, *_):
        self.settings.pick_cats = [c for c in match.CATEGORIES if self.chk[c].isChecked()]
        self._fill_combo(self.cb_lib.currentData() or "")
        self.rebuild()

    # ------------------------------------------------------------------
    def _group_item(self, src, n_shown=None):
        n = len(src["colors"])
        it = QTreeWidgetItem([src["title"], "", "", "", ""])
        f = QFont(it.font(0))
        f.setBold(True)
        it.setFont(0, f)
        cnt = f"{n} Farben" if n_shown is None else f"{n_shown} von {n} Farben"
        it.setText(1, f"{self._cat_text(src)} · {cnt}")
        tip = f"{src['title']}\n{cnt}"
        if src["kind"] == "lib":
            tip += f"\nArt: {CAT_LABEL.get(src['cat'], '')}"
            if src["cat"] != src["auto"]:
                tip += f" (automatisch wäre: {CAT_LABEL.get(src['auto'], '')})"
            else:
                tip += f" – {src['reason']}"
            tip += f"\n{src['path']}"
        it.setToolTip(0, tip)
        it.setData(0, ROLE, ("group", src))
        it.setFlags(it.flags() & ~Qt.ItemIsSelectable | Qt.ItemIsEnabled)
        return it

    def _color_item(self, src, name, lab):
        f = self._f
        it = QTreeWidgetItem([name, "", f(lab[0]), f(lab[1]), f(lab[2])])
        it.setIcon(0, self._swatch(self._rgb(lab)))
        it.setData(0, ROLE, ("color", (name, src["title"], tuple(lab), src["cat"])))
        it.setToolTip(0, f"{name}\n{src['title']}\nL {f(lab[0])}  a {f(lab[1])}  b {f(lab[2])}\n"
                         "Doppelklick: als Bezugsfarbe übernehmen")
        for c in (2, 3, 4):
            it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        return it

    def _fill_group(self, grp):
        d = grp.data(0, ROLE)
        if not d or d[0] != "group" or grp.childCount():
            return
        src = d[1]
        grp.addChildren([self._color_item(src, n, lab) for n, lab in src["colors"]])

    def rebuild(self):
        self._timer.stop()
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        tokens = _norm(self.ed.text()).split()
        srcs = self._visible_sources()
        single = bool(self.cb_lib.currentData())
        n_hits, capped, n_groups, n_colors = 0, False, 0, 0
        groups = []
        for src in srcs:
            n_colors += len(src["colors"])
            if not tokens:
                g = self._group_item(src)
                groups.append(g)
                continue
            hay_lib = _norm(src["title"])
            hits = []
            for name, lab in src["colors"]:
                hay = _norm(name) + " " + hay_lib
                if all(t in hay for t in tokens):
                    hits.append((name, lab))
            if not hits:
                continue
            room = SEARCH_CAP - n_hits
            if room <= 0:
                capped = True
                break
            if len(hits) > room:
                hits, capped = hits[:room], True
            n_hits += len(hits)
            g = self._group_item(src, len(hits))
            g.addChildren([self._color_item(src, n, lab) for n, lab in hits])
            groups.append(g)
        self.tree.addTopLevelItems(groups)
        n_groups = len(groups)
        if tokens or single:
            for g in groups:
                if single:
                    self._fill_group(g)
                g.setExpanded(True)
        self.tree.setUpdatesEnabled(True)
        if tokens:
            txt = f"{n_hits} Treffer in {n_groups} Bibliothek(en)"
            if not n_hits:
                shown = {id(x) for x in srcs}
                more = sum(1 for x in self.sources if id(x) not in shown for name, _lab in x["colors"]
                           if all(t in _norm(name) + " " + _norm(x["title"]) for t in tokens))
                if more:
                    txt += f" – {more} Treffer in ausgeblendeten Bibliotheken (Häkchen „Zeigen“ bzw. „Alle Bibliotheken“)"
            if capped:
                txt += f" – nur die ersten {SEARCH_CAP} angezeigt, Suche genauer fassen"
        else:
            txt = f"{n_groups} Bibliothek(en) · {n_colors} Farben – aufklappen oder Namen suchen"
        self.lb_info.setText(txt)
        first = None
        if tokens or single:
            for g in groups:
                if g.childCount():
                    first = g.child(0)
                    break
        if first is not None:
            self.tree.setCurrentItem(first)
        else:
            self.b_ok.setEnabled(False)

    # ------------------------------------------------------------------
    def _current(self, cur, _prev=None):
        d = cur.data(0, ROLE) if cur is not None else None
        self.b_ok.setEnabled(bool(d and d[0] == "color"))

    def _double(self, it, _col):
        d = it.data(0, ROLE)
        if d and d[0] == "color":
            self.choice = d[1]
            self.accept()

    def _take_current(self):
        it = self.tree.currentItem()
        if it is not None:
            self._double(it, 0)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is None:
            return
        grp = it if it.parent() is None else it.parent()
        d = grp.data(0, ROLE)
        if not d or d[0] != "group" or d[1]["kind"] != "lib" or self.on_category is None:
            return
        src = d[1]
        m = QMenu(self)
        m.addSection(f"„{src['title']}“ einordnen als")
        for c in match.CATEGORIES:
            a = m.addAction(match.CAT_TEXT[c])
            a.setCheckable(True)
            a.setChecked(src["cat"] == c)
            a.triggered.connect(lambda _=False, c=c: self._set_cat(src, c))
        m.addSeparator()
        a = m.addAction(f"Automatisch ({CAT_LABEL.get(src['auto'], '')})")
        a.setEnabled(src["cat"] != src["auto"])
        a.triggered.connect(lambda: self._set_cat(src, None))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _set_cat(self, src, cat):
        src["cat"] = cat or src["auto"]
        if self.on_category is not None:
            self.on_category(src["path"], cat)
        self._fill_combo(self.cb_lib.currentData() or "")
        self.rebuild()

    def done(self, r):
        self.settings.pick_geometry = bytes(self.saveGeometry().toBase64()).decode()
        super().done(r)
