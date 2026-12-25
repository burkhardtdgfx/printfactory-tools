"""Dialog „In Einzelobjekte zerlegen“: gefundene Objekte als nummerierte Rahmen auf der Seite, weglassen und zusammenfassen."""
from PySide6.QtCore import Qt, QRectF, QTimer, Signal, QPointF
from PySide6.QtGui import QPainter, QPen, QColor, QBrush, QFont
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QWidget, QDoubleSpinBox, QCheckBox,
                               QPushButton, QDialogButtonBox, QSizePolicy)

from .fitpage import order_rects

MM = 72.0 / 25.4


class _Preview(QWidget):
    clicked = Signal(int, bool)          # Index, Umschalt

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pm = None
        self.scale = 1.0
        self.rects, self.off, self.sel = [], set(), set()
        self.setMinimumSize(640, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.PointingHandCursor)

    def set_page(self, pm, scale):
        self.pm, self.scale = pm, scale
        self.update()

    def _geom(self):
        if self.pm is None:
            return 0, 0, 1.0
        f = min(self.width() / max(1, self.pm.width()), self.height() / max(1, self.pm.height()), 1.0)
        w, h = self.pm.width() * f, self.pm.height() * f
        return (self.width() - w) / 2, (self.height() - h) / 2, f

    def _view_rect(self, r):
        x, y, f = self._geom()
        k = self.scale * f
        return QRectF(x + r[0] * k, y + r[1] * k, (r[2] - r[0]) * k, (r[3] - r[1]) * k)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.pm is None:
            return
        x, y, f = self._geom()
        p.drawPixmap(QRectF(x, y, self.pm.width() * f, self.pm.height() * f), self.pm, QRectF(self.pm.rect()))
        font = QFont(self.font())
        font.setBold(True)
        p.setFont(font)
        n = 0
        for i, r in enumerate(self.rects):
            vr = self._view_rect(r)
            off = i in self.off
            if off:
                p.fillRect(vr, QBrush(QColor(60, 60, 60, 150), Qt.BDiagPattern))
                col = QColor(140, 140, 140)
            else:
                n += 1
                col = QColor(0, 120, 255) if i not in self.sel else QColor(230, 0, 126)
                if i in self.sel:
                    p.fillRect(vr, QColor(230, 0, 126, 40))
            pen = QPen(col, 2 if not off else 1, Qt.SolidLine if not off else Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(vr)
            label = "–" if off else str(n)
            tw = max(22.0, 9.0 * len(label) + 12)
            # Nummer außen über der linken oberen Ecke (seit 1.9.0), damit kleine Elemente nicht verdeckt werden;
            # am Rand der Vorschau nach innen ausweichen
            tx = vr.left() - 1 if vr.left() - 1 + tw <= self.width() else self.width() - tw
            ty = vr.top() - 19
            if ty < 0:
                ty = vr.bottom() + 1 if vr.bottom() + 19 <= self.height() else vr.top()
            tr = QRectF(max(0.0, tx), ty, tw, 18)
            p.fillRect(tr, col)
            p.setPen(QColor(255, 255, 255))
            p.drawText(tr, Qt.AlignCenter, label)

    def mousePressEvent(self, e):
        pos = e.position()
        hit = [i for i, r in enumerate(self.rects) if self._view_rect(r).contains(pos)]
        if hit:      # kleinstes Rechteck unter dem Zeiger
            i = min(hit, key=lambda k: (self.rects[k][2] - self.rects[k][0]) * (self.rects[k][3] - self.rects[k][1]))
            self.clicked.emit(i, bool(e.modifiers() & Qt.ShiftModifier))


class SplitDialog(QDialog):
    """refs: Seiten; detect(ref, gap_mm, ignore_bg, inner_cuts) -> [Rechtecke in Anzeige-pt]; render(ref) -> (QPixmap, px je pt);
    label(ref) -> Seitenbezeichnung."""

    def __init__(self, refs, detect, render, label, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("In Einzelobjekte zerlegen")
        self.refs, self.detect, self.render, self.label = list(refs), detect, render, label
        self.state = {}          # uid -> dict(rects, off, sel, key)
        self.cur = 0
        lay = QVBoxLayout(self)
        info = QLabel("Jedes Objekt wird eine eigene Seite in seiner Größe (ohne Rand), direkt hinter der Originalseite, die "
                      "erhalten bleibt.\nObjekte, die näher als der Abstand beieinanderliegen, zählen als ein Objekt; innen "
                      "liegende gehören zum umgebenden.\nKlick auf einen Rahmen: weglassen / wieder aufnehmen · Umschalt+Klick: "
                      "markieren, dann „Markierte zusammenfassen“.")
        lay.addWidget(info)
        row = QHBoxLayout()
        row.addWidget(QLabel("Abstand zum Zusammenfassen:"))
        self.sp_gap = QDoubleSpinBox()
        self.sp_gap.setRange(0.0, 200.0)
        self.sp_gap.setDecimals(1)
        self.sp_gap.setSuffix(" mm")
        self.sp_gap.setValue(float(getattr(settings, "split_gap", 3.0)))
        row.addWidget(self.sp_gap)
        self.cb_bg = QCheckBox("Hintergrund in Seitengröße ignorieren")
        self.cb_bg.setChecked(bool(getattr(settings, "split_bg", True)))
        row.addWidget(self.cb_bg)
        self.cb_inner = QCheckBox("Schneidekonturen innerhalb eines Elements mitnehmen")
        self.cb_inner.setToolTip("Schneidekonturen, die ganz in einem Element ohne eigene Kontur liegen (z. B. Konturen um\n"
                                 "einzelne Buchstaben eines Schriftzugs), bleiben samt Inhalt auf dessen Seite, statt\n"
                                 "eigene Seiten zu bekommen.")
        self.cb_inner.setChecked(bool(getattr(settings, "split_inner", False)))
        self.cb_bleed = QCheckBox("Überfüllung:")
        self.cb_bleed.setChecked(bool(getattr(settings, "fit_bleed_on", False)))
        from .spin import BleedSpin             # 343
        self.sp_bleed = BleedSpin()
        self.sp_bleed.setRange(0.0, 20.0)
        self.sp_bleed.setDecimals(1)
        self.sp_bleed.setSuffix(" mm")
        self.sp_bleed.setValue(float(getattr(settings, "fit_bleed", 2.0)))
        tip = ("Objekte, deren Kante auf einer Schneidekontur liegt, werden in ihrer Farbe um diesen Wert nach außen\n"
               "verlängert (gegen weiße Blitzer beim Konturschnitt). Zählt nicht zur Objektgröße: die Seite bleibt so\n"
               "groß wie die Schnittlinie (Endformat), die Überfüllung liegt als Beschnitt außerhalb.\n"
               "Nur für Objekte mit Schneidekontur ohne Abstand.")
        for w in (self.cb_bleed, self.sp_bleed):
            w.setToolTip(tip)
        from .dialogs import img_bleed_combo
        self.cb_img = img_bleed_combo(getattr(settings, "img_bleed", "edges"))
        self.sp_bleed.setEnabled(self.cb_bleed.isChecked())
        self.cb_img.setEnabled(self.cb_bleed.isChecked())
        self.cb_bleed.toggled.connect(self.sp_bleed.setEnabled)
        self.cb_bleed.toggled.connect(self.cb_img.setEnabled)
        row.addWidget(self.cb_bleed)
        row.addWidget(self.sp_bleed)
        row.addWidget(self.cb_img)
        row.addStretch(1)
        self.b_merge = QPushButton("Markierte zusammenfassen")
        self.b_merge.clicked.connect(self._merge)
        row.addWidget(self.b_merge)
        self.b_reset = QPushButton("Zurücksetzen")
        self.b_reset.setToolTip("Erkennung dieser Seite neu (Weglassen und Zusammenfassen verwerfen)")
        self.b_reset.clicked.connect(lambda: self._detect(force=True))
        row.addWidget(self.b_reset)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(self.cb_inner)
        row2.addStretch(1)
        lay.addLayout(row2)
        nav = QHBoxLayout()
        self.b_prev = QPushButton("◀")
        self.b_next = QPushButton("▶")
        self.lbl_page = QLabel("")
        for b, d in ((self.b_prev, -1), (self.b_next, 1)):
            b.setFixedWidth(40)
            b.clicked.connect(lambda _c=False, d=d: self._goto(self.cur + d))
        nav.addWidget(self.b_prev)
        nav.addWidget(self.lbl_page)
        nav.addWidget(self.b_next)
        nav.addStretch(1)
        lay.addLayout(nav)
        for w in (self.b_prev, self.b_next, self.lbl_page):
            w.setVisible(len(self.refs) > 1)
        self.view = _Preview()
        self.view.clicked.connect(self._clicked)
        lay.addWidget(self.view, 1)
        self.lbl = QLabel("")
        self.lbl.setObjectName("muted")
        lay.addWidget(self.lbl)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_ok = bb.button(QDialogButtonBox.Ok)
        self.b_ok.setText("Zerlegen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(350)
        self._timer.timeout.connect(self._detect)
        self.sp_gap.valueChanged.connect(lambda _v: self._timer.start())
        self.cb_bg.toggled.connect(lambda _v: self._detect())
        self.cb_inner.toggled.connect(lambda _v: self._detect())
        self.resize(1000, 640)
        self._goto(0)

    # ------------------------------------------------------------------
    def _ref(self):
        return self.refs[self.cur]

    def _goto(self, i):
        self.cur = max(0, min(len(self.refs) - 1, i))
        ref = self._ref()
        try:
            pm, scale = self.render(ref)
        except Exception:
            pm, scale = None, 1.0
        self.view.set_page(pm, scale)
        self.b_prev.setEnabled(self.cur > 0)
        self.b_next.setEnabled(self.cur < len(self.refs) - 1)
        self.lbl_page.setText(f"Seite {self.label(ref)} ({self.cur + 1} von {len(self.refs)} markierten)")
        self._detect()

    def _key(self):
        return (round(self.sp_gap.value(), 1), self.cb_bg.isChecked(), self.cb_inner.isChecked())

    def _detect(self, force=False):
        ref = self._ref()
        key = self._key()
        st = self.state.get(ref.uid)
        if force or st is None or st["key"] != key:
            try:
                rects = self.detect(ref, *key)
            except Exception as e:
                rects = []
                self.lbl.setText(f"⚠ {e}")
            st = {"rects": rects, "off": set(), "sel": set(), "key": key}
            self.state[ref.uid] = st
        self._show()

    def _show(self):
        st = self.state[self._ref().uid]
        self.view.rects, self.view.off, self.view.sel = st["rects"], st["off"], st["sel"]
        self.view.update()
        self.b_merge.setEnabled(len(st["sel"]) >= 2)
        n_here = len(st["rects"]) - len(st["off"])
        total = sum(len(self._page_rects(r)) for r in self.refs)
        sizes = [f"{(r[2] - r[0]) / MM:.1f} × {(r[3] - r[1]) / MM:.1f}" for i, r in enumerate(st["rects"])
                 if i not in st["off"]]
        txt = f"{n_here} Objekt(e) auf dieser Seite" + (f": {', '.join(sizes[:6])}{' …' if len(sizes) > 6 else ''} mm"
                                                         if sizes else "")
        if len(self.refs) > 1:
            txt += f" · zusammen {total} neue Seite(n)"
        self.lbl.setText(txt.replace(".", ","))
        self.b_ok.setEnabled(total > 0)

    def _page_rects(self, ref):
        st = self.state.get(ref.uid)
        if st is None:      # noch nicht angesehene Seite: mit aktuellen Einstellungen erkennen
            try:
                rects = self.detect(ref, *self._key())
            except Exception:
                rects = []
            st = {"rects": rects, "off": set(), "sel": set(), "key": self._key()}
            self.state[ref.uid] = st
        return [r for i, r in enumerate(st["rects"]) if i not in st["off"]]

    def _clicked(self, i, shift):
        st = self.state[self._ref().uid]
        if shift:
            st["off"].discard(i)
            st["sel"] ^= {i}
        else:
            st["sel"].discard(i)
            st["off"] ^= {i}
        self._show()

    def _merge(self):
        st = self.state[self._ref().uid]
        sel = sorted(st["sel"])
        if len(sel) < 2:
            return
        rs = [st["rects"][i] for i in sel]
        m = (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))
        keep = [r for i, r in enumerate(st["rects"]) if i not in st["sel"]]
        offr = [st["rects"][i] for i in st["off"]]
        new = order_rects(keep + [m])
        st["rects"] = new
        st["off"] = {i for i, r in enumerate(new) if r in offr}
        st["sel"] = set()
        self._show()

    # ------------------------------------------------------------------
    def result_jobs(self):
        """[(ref, [Rechtecke in Anzeige-pt])] für alle markierten Seiten."""
        return [(ref, self._page_rects(ref)) for ref in self.refs]

    def store(self, settings):
        settings.split_gap = round(self.sp_gap.value(), 1)
        settings.split_bg = self.cb_bg.isChecked()
        settings.split_inner = self.cb_inner.isChecked()
        settings.fit_bleed_on = self.cb_bleed.isChecked()
        settings.fit_bleed = round(self.sp_bleed.value(), 1)
        if self.cb_bleed.isChecked():
            settings.img_bleed = self.cb_img.currentData() or "edges"

    def bleed(self):
        """Überfüllung in mm oder None (Häkchen aus: Überfüllung der Seiten unverändert)."""
        return round(self.sp_bleed.value(), 1) if self.cb_bleed.isChecked() else None

    def bleed_mode(self):
        """Überfüllung für Bilder (seit 1.8.37): "edges" Kantenpixel verlängern | "mirror" spiegeln."""
        return self.cb_img.currentData() or "edges"
