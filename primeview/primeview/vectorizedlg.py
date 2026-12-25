"""Dialog „Bild vektorisieren …“ (Punkt 148, Stufe 1, seit 1.11.0)."""
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPainterPath, QColor, QPen, QTransform
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox, QSpinBox,
                               QDialogButtonBox, QWidget, QApplication, QSizePolicy, QCheckBox, QButtonGroup,
                               QRadioButton, QFrame, QPushButton)

from . import vectorize

VIEW_VEC, VIEW_LINES, VIEW_ORIG = "vec", "lines", "orig"


def _qimage(rgb, alpha=None):
    import numpy as np
    h, w = rgb.shape[:2]
    if alpha is None:
        a = np.ascontiguousarray(rgb, dtype=np.uint8)
        return QImage(a.data, w, h, w * 3, QImage.Format_RGB888).copy()
    al = np.clip(np.rint(alpha * 255.0), 0, 255).astype(np.uint8)
    a = np.ascontiguousarray(np.dstack([rgb, al]), dtype=np.uint8)
    return QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888).copy()


class VecView(QWidget):
    """Vorschau: Flächen (eingepasst, Mausrad zoomt am Mauszeiger, Ziehen verschiebt, Doppelklick einpassen) vor
    Schachbrett, wahlweise nur Umrisse mit Knoten oder das Original."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.paths = []           # [(QPainterPath, QColor)]
        self.wh = (1, 1)          # Pixel des Nachzeichnens (Koordinaten der Pfade)
        self.orig = None          # QImage des Originals
        self.view = VIEW_VEC
        self.zoom, self.off = 1.0, QPointF(0, 0)     # zusätzlich zum Einpassen
        self._drag = None
        self.busy = ""
        self.setToolTip("Mausrad: zoomen · Ziehen: verschieben · Doppelklick: ganz zeigen")

    def set_result(self, res, colors):
        self.paths = []
        if res is not None:
            for sh in res.shapes:
                p = QPainterPath()
                p.setFillRule(Qt.WindingFill)
                for x0, y0, segs, closed in sh.subs:
                    p.moveTo(x0, y0)
                    for s in segs:
                        if s[0] == "L":
                            p.lineTo(s[1], s[2])
                        else:
                            p.cubicTo(s[1], s[2], s[3], s[4], s[5], s[6])
                    p.closeSubpath()
                r, g, b = colors[sh.group] if sh.group < len(colors) else (128, 128, 128)
                self.paths.append((p, QColor(r, g, b)))
            self.wh = (res.tw, res.th)
        self.busy = ""
        self.update()

    def set_orig(self, img):
        self.orig = img
        self.update()

    def fit_view(self):
        self.zoom, self.off = 1.0, QPointF(0, 0)
        self.update()

    def _base(self):
        w, h = self.wh
        f = min((self.width() - 16) / max(1.0, w), (self.height() - 16) / max(1.0, h))
        return f, (self.width() - w * f) / 2.0, (self.height() - h * f) / 2.0

    def _xf(self):
        f, ox, oy = self._base()
        t = QTransform()
        t.translate(ox + self.off.x(), oy + self.off.y())
        t.scale(f * self.zoom, f * self.zoom)
        return t

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(128, 128, 128) if self.view != VIEW_LINES else QColor(255, 255, 255))
        t = self._xf()
        w, h = self.wh
        r = t.mapRect(QRectF(0, 0, w, h))
        if self.view != VIEW_LINES:
            s = 10
            p.save()
            p.setClipRect(r)
            p.fillRect(r, QColor(255, 255, 255))
            y = int(r.top())
            row = 0
            while y < r.bottom():
                x = int(r.left()) + (s if row % 2 else 0)
                while x < r.right():
                    p.fillRect(x, y, s, s, QColor(221, 221, 221))
                    x += 2 * s
                y += s
                row += 1
            p.restore()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.view == VIEW_ORIG and self.orig is not None:
            p.drawImage(r, self.orig)
        elif self.view == VIEW_LINES:
            p.setTransform(t)
            pen = QPen(QColor(0, 0, 0), 0)
            pen.setCosmetic(True)
            p.setBrush(Qt.NoBrush)
            for path, col in self.paths:
                pen.setColor(col.darker(130) if col.lightness() > 200 else col)
                p.setPen(pen)
                p.drawPath(path)
            sc = t.m11()
            if sc > 1.5 or sum(pp.elementCount() for pp, _c in self.paths) < 1500:      # Knoten nicht im Gewimmel
                p.resetTransform()
                p.setPen(QPen(QColor(0, 90, 255), 1))
                p.setBrush(QColor(255, 255, 255))
                vis = QRectF(self.rect())
                ET = QPainterPath.ElementType
                for path, _c in self.paths:
                    n = path.elementCount()
                    for i in range(n):
                        el = path.elementAt(i)
                        if el.type in (ET.MoveToElement, ET.LineToElement):
                            end = True
                        elif el.type == ET.CurveToDataElement:
                            end = i + 1 >= n or path.elementAt(i + 1).type != ET.CurveToDataElement
                        else:
                            end = False
                        if end:
                            pt = t.map(QPointF(el.x, el.y))
                            if vis.contains(pt):
                                p.drawRect(QRectF(pt.x() - 2, pt.y() - 2, 4, 4))
        else:
            p.setTransform(t)
            p.setPen(Qt.NoPen)
            for path, col in self.paths:
                p.setBrush(col)
                p.drawPath(path)
        if self.busy:
            p.resetTransform()
            p.setPen(QColor(255, 255, 255))
            p.fillRect(QRectF(8, 8, 260, 24), QColor(0, 0, 0, 150))
            p.drawText(QRectF(14, 8, 250, 24), Qt.AlignVCenter, self.busy)
        p.end()

    def wheelEvent(self, e):
        f0 = self.zoom
        step = 1.25 if e.angleDelta().y() > 0 else 0.8
        self.zoom = max(0.2, min(64.0, self.zoom * step))
        k = self.zoom / f0
        pos = e.position()
        f, ox, oy = self._base()
        base = QPointF(ox, oy)
        # Punkt unter dem Mauszeiger bleibt stehen
        self.off = pos - base - (pos - base - self.off) * k
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = (e.position(), QPointF(self.off))
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.off = self._drag[1] + (e.position() - self._drag[0])
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, e):
        self.fit_view()


class Swatch(QFrame):
    def __init__(self, rgb, tip, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self.setFrameShape(QFrame.Box)
        r, g, b = rgb
        self.setStyleSheet(f"background: rgb({r},{g},{b}); border: 1px solid #777;")
        self.setToolTip(tip)


class VectorizeDialog(QDialog):
    """items: [dict(idx, label, load=callable → vectorize.Source)]; Optionen gelten für alle markierten Bilder."""

    def __init__(self, items, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bild vektorisieren")
        self.items = items
        self._src = {}            # Bild → Source bzw. Fehlertext
        self._gcache = {}         # Bild → {Rechengröße: verkleinerte Daten}
        self._groups = {}         # (Bild, Gruppenschlüssel) → Groups
        self._res = {}            # (Bild, Optionen) → Result
        self.settings = settings
        o = vectorize.norm_opts(getattr(settings, "vec_opts", None) or {})
        # 230: Farbanzahl und Farbreduzierung (Modus, Schwelle) beginnen jedes Mal mit dem Standard – eigener Standard
        # über „Als Standard speichern“, alles andere wie zuletzt gewählt
        std = vectorize.norm_opts(getattr(settings, "vec_std", None) or {})
        for k in vectorize.RESET_KEYS:
            o[k] = std[k]
        lay = QVBoxLayout(self)
        info = QLabel("Das Bild wird durch echte Vektorflächen in gleicher Lage und Größe ersetzt (VTracer). Die Farben "
                      "bleiben im Farbraum des Bildes (CMYK bleibt CMYK). Am besten für Logos, Schriftzüge und "
                      "Grafiken mit wenigen Farben. Die Flächen eines Bildes werden gruppiert; Strg+Z nimmt alles "
                      "zurück.")
        info.setWordWrap(True)
        lay.addWidget(info)
        body = QHBoxLayout()
        left = QVBoxLayout()
        g = QGridLayout()
        row = 0
        if len(items) > 1:
            g.addWidget(QLabel("Vorschau für:"), row, 0)
            self.cb_img = QComboBox()
            for e in items:
                self.cb_img.addItem(e["label"])
            self.cb_img.currentIndexChanged.connect(lambda _i: self._schedule(0))
            g.addWidget(self.cb_img, row, 1)
            row += 1
        else:
            self.cb_img = None
        g.addWidget(QLabel("Modus:"), row, 0)
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("Farbe", vectorize.MODE_COLOR)
        self.cb_mode.addItem("Schwarzweiß (Schwelle)", vectorize.MODE_BW)
        self.cb_mode.setCurrentIndex(max(0, self.cb_mode.findData(o["mode"])))
        self.cb_mode.setToolTip("Schwarzweiß: dunkle Pixel werden schwarze Flächen (CMYK: 100 % K), helle entfallen –"
                                " für Scans, Strichzeichnungen, Stempel.")
        g.addWidget(self.cb_mode, row, 1)
        row += 1
        self.lb_colors = QLabel("Anzahl Farben:")
        g.addWidget(self.lb_colors, row, 0)
        self.sp_colors = QSpinBox()
        self.sp_colors.setRange(2, 64)
        self.sp_colors.setValue(o["colors"])
        self.sp_colors.setToolTip("Auf so viele Farben wird das Bild reduziert (k-Means in Lab). Kantenpixel "
                                  "(Kantenglättung, JPEG) bilden oft eine eigene Farbe – dann eine Farbe weniger oder "
                                  "„Kanten glätten“ wählen.")
        g.addWidget(self.sp_colors, row, 1)
        row += 1
        self.lb_thr = QLabel("Schwelle:")
        g.addWidget(self.lb_thr, row, 0)
        self.sp_thr = QSpinBox()
        self.sp_thr.setRange(1, 254)
        self.sp_thr.setValue(o["threshold"])
        self.sp_thr.setToolTip("Helligkeit 0–255: dunkler als die Schwelle wird schwarz")
        g.addWidget(self.sp_thr, row, 1)
        row += 1
        g.addWidget(QLabel("Hintergrund:"), row, 0)
        self.cb_bg = QComboBox()
        self.cb_bg.addItem("behalten", "keep")
        self.cb_bg.addItem("weglassen (vom Rand aus)", "edge")
        self.cb_bg.addItem("weglassen (überall diese Farbe)", "all")
        self.cb_bg.setCurrentIndex(max(0, self.cb_bg.findData(o["bg"])))
        self.cb_bg.setToolTip("Hintergrund = häufigste Farbe am Bildrand. „Vom Rand aus“: nur die mit dem Rand "
                              "zusammenhängende Fläche entfällt (Innenräume wie in „O“ bleiben); „überall“: diese Farbe "
                              "entfällt im ganzen Bild. Transparente Bildteile werden nie nachgezeichnet.")
        g.addWidget(self.cb_bg, row, 1)
        row += 1
        g.addWidget(QLabel("Kanten glätten:"), row, 0)
        self.cb_smooth = QComboBox()
        for k, t in ((0, "aus"), (1, "leicht"), (2, "mittel"), (3, "stark")):
            self.cb_smooth.addItem(t, k)
        self.cb_smooth.setCurrentIndex(max(0, self.cb_smooth.findData(o["smooth"])))
        self.cb_smooth.setToolTip("Vor dem Nachzeichnen: jedes Pixel bekommt die häufigste Farbe seiner Umgebung "
                                  "(3/5/7 px) – weniger Treppen und Kantensäume, kleine Details gehen verloren.")
        g.addWidget(self.cb_smooth, row, 1)
        row += 1
        g.addWidget(QLabel("Flecken entfernen bis:"), row, 0)
        self.sp_speckle = QSpinBox()
        self.sp_speckle.setRange(0, 128)
        self.sp_speckle.setSuffix(" px")
        self.sp_speckle.setValue(o["speckle"])
        self.sp_speckle.setToolTip("Flächen kleiner als etwa x × x Pixel (in Rechengröße) entfallen")
        g.addWidget(self.sp_speckle, row, 1)
        row += 1
        g.addWidget(QLabel("Ecken ab:"), row, 0)
        self.sp_corner = QSpinBox()
        self.sp_corner.setRange(0, 180)
        self.sp_corner.setSuffix(" °")
        self.sp_corner.setValue(o["corner"])
        self.sp_corner.setToolTip("Richtungswechsel ab diesem Winkel werden spitze Ecken, flachere werden Kurven. "
                                  "Kleiner = mehr Ecken (technische Formen), größer = runder.")
        g.addWidget(self.sp_corner, row, 1)
        row += 1
        g.addWidget(QLabel("Linien:"), row, 0)
        self.cb_curves = QComboBox()
        self.cb_curves.addItem("Kurven (Bézier)", True)
        self.cb_curves.addItem("Geraden (Polygon)", False)
        self.cb_curves.setCurrentIndex(0 if o["curves"] else 1)
        g.addWidget(self.cb_curves, row, 1)
        row += 1
        g.addWidget(QLabel("Knoten reduzieren:"), row, 0)
        self.cb_simp = QComboBox()
        for k, t in ((0, "aus"), (1, "leicht"), (2, "mittel"), (3, "stark")):
            self.cb_simp.addItem(t, k)
        self.cb_simp.setCurrentIndex(max(0, self.cb_simp.findData(o["simplify"])))
        self.cb_simp.setToolTip("Nach dem Nachzeichnen überzählige Knoten entfernen (Abweichung bis 0,5 / 1 / 2 px in "
                                "Rechengröße) – glattere Kurven, kleinere Datei.")
        g.addWidget(self.cb_simp, row, 1)
        row += 1
        g.addWidget(QLabel("Stapelung:"), row, 0)
        self.cb_stack = QComboBox()
        self.cb_stack.addItem("übereinander (gestapelt)", vectorize.STACKED)
        self.cb_stack.addItem("ausgeschnitten (Mosaik)", vectorize.CUTOUT)
        self.cb_stack.setCurrentIndex(max(0, self.cb_stack.findData(o["stack"])))
        self.cb_stack.setToolTip("Übereinander: Flächen liegen gestapelt, darunterliegende reichen unter die "
                                 "oberen (keine Blitzer, weniger Knoten). Ausgeschnitten: Flächen stoßen aneinander "
                                 "und überlappen nicht (z. B. für Plotten einzelner Farben).")
        g.addWidget(self.cb_stack, row, 1)
        row += 1
        g.addWidget(QLabel("Rechengröße:"), row, 0)
        self.cb_size = QComboBox()
        for k in vectorize.TRACE_SIZES:
            self.cb_size.addItem(f"{k} px (längere Seite)" if k else "Originalgröße", k)
        self.cb_size.setCurrentIndex(max(0, self.cb_size.findData(o["size"])))
        self.cb_size.setToolTip("Größere Bilder werden zum Nachzeichnen auf diese Größe verkleinert (kleinere bleiben, "
                                "wie sie sind). Mehr = feinere Details, mehr Knoten, langsamer.")
        g.addWidget(self.cb_size, row, 1)
        row += 1
        left.addLayout(g)
        self.ck_keep = QCheckBox("Bild unter den Flächen behalten")
        self.ck_keep.setChecked(o["keep_image"])
        self.ck_keep.setToolTip("Sonst wird das Bild durch die Flächen ersetzt.")
        left.addWidget(self.ck_keep)
        self.ck_vis = QCheckBox("Nur sichtbaren Ausschnitt")          # 229
        self.ck_vis.setChecked(bool(getattr(settings, "vec_visible", True)))
        self.ck_vis.setToolTip("Bei beschnittenen Bildern (Behälter, Bildrahmen, Beschneiden) nur den sichtbaren Teil "
                               "nachzeichnen – der verdeckte Rest des Bildes entfällt.")
        self.ck_vis.setVisible(any(e.get("vis") for e in items))
        self.ck_vis.toggled.connect(self._vis_changed)
        left.addWidget(self.ck_vis)
        self.b_std = QPushButton("Als Standard speichern")            # 230
        self.b_std.setToolTip("Anzahl Farben, Modus und Schwelle als Standard merken – damit beginnt jedes neue Bild. "
                              "Die übrigen Einstellungen merkt sich der Dialog ohnehin.")
        self.b_std.clicked.connect(self._save_std)
        left.addWidget(self.b_std, 0, Qt.AlignLeft)
        left.addSpacing(8)
        self.lbl_stats = QLabel("")
        self.lbl_stats.setWordWrap(True)
        left.addWidget(self.lbl_stats)
        self.sw_box = QHBoxLayout()
        self.sw_box.setSpacing(3)
        sww = QWidget()
        sww.setLayout(self.sw_box)
        left.addWidget(sww)
        left.addStretch(1)
        body.addLayout(left)
        right = QVBoxLayout()
        vb = QHBoxLayout()
        self.view_group = QButtonGroup(self)
        for k, t in ((VIEW_VEC, "Ergebnis"), (VIEW_LINES, "Umrisse"), (VIEW_ORIG, "Original")):
            rb = QRadioButton(t)
            rb.setProperty("view", k)
            self.view_group.addButton(rb)
            vb.addWidget(rb)
            if k == VIEW_VEC:
                rb.setChecked(True)
        self.view_group.buttonClicked.connect(self._set_view)
        vb.addStretch(1)
        b_fit = QPushButton("Ganz zeigen")
        b_fit.clicked.connect(lambda: self.view.fit_view())
        vb.addWidget(b_fit)
        right.addLayout(vb)
        self.view = VecView()
        right.addWidget(self.view, 1)
        body.addLayout(right, 1)
        lay.addLayout(body, 1)
        ok, ver = vectorize.available()
        self.lbl_ver = QLabel(f"VTracer {ver} (MIT-Lizenz, visioncortex)" if ok else ver)
        self.lbl_ver.setObjectName("muted")
        lay.addWidget(self.lbl_ver)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_ok = bb.button(QDialogButtonBox.Ok)
        self.b_ok.setText("Vektorisieren")
        self.b_ok.setEnabled(ok)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._update)
        for w in (self.cb_mode, self.cb_bg, self.cb_smooth, self.cb_simp, self.cb_curves, self.cb_stack, self.cb_size):
            w.currentIndexChanged.connect(lambda _i: self._schedule())
        for w in (self.sp_colors, self.sp_thr, self.sp_speckle, self.sp_corner):
            w.valueChanged.connect(lambda _v: self._schedule())
        self._sync()
        self.resize(1100, 720)
        if ok:
            QTimer.singleShot(0, lambda: self._schedule(0))

    # ---- Optionen ------------------------------------------------------------------------------------------------
    def options(self):
        return vectorize.norm_opts(dict(
            mode=self.cb_mode.currentData(), colors=self.sp_colors.value(), threshold=self.sp_thr.value(),
            bg=self.cb_bg.currentData(), smooth=self.cb_smooth.currentData(), speckle=self.sp_speckle.value(),
            corner=self.sp_corner.value(), simplify=self.cb_simp.currentData(),
            curves=bool(self.cb_curves.currentData()), stack=self.cb_stack.currentData(),
            size=self.cb_size.currentData(), keep_image=self.ck_keep.isChecked()))

    def store(self, settings):
        settings.vec_opts = dict(self.options())
        settings.vec_visible = self.ck_vis.isChecked()

    def _save_std(self):
        o = self.options()
        std = dict(vectorize.norm_opts(getattr(self.settings, "vec_std", None) or {}))
        for k in vectorize.RESET_KEYS:
            std[k] = o[k]
        self.settings.vec_std = std
        self.settings.save()
        mode = "Schwarzweiß, Schwelle " + str(o["threshold"]) if o["mode"] == vectorize.MODE_BW else \
            f"{o['colors']} Farben"
        self.b_std.setText("Als Standard gespeichert ✓")
        self.b_std.setToolTip(f"Standard: {mode}")
        QTimer.singleShot(2500, lambda: self.b_std.setText("Als Standard speichern"))

    def _vis_changed(self, _on):
        self._src.clear()
        self._gcache.clear()
        self._groups.clear()
        self._res.clear()
        self.view._orig_key = None
        self.view.orig = None
        self._schedule(0)

    def _sync(self):
        bw = self.cb_mode.currentData() == vectorize.MODE_BW
        for w in (self.lb_colors, self.sp_colors):
            w.setVisible(not bw)
        for w in (self.lb_thr, self.sp_thr):
            w.setVisible(bw)
        self.cb_bg.setEnabled(not bw)

    def _set_view(self, b):
        self.view.view = b.property("view")
        self.view.update()

    def _schedule(self, ms=350):
        self._sync()
        self.view.busy = "Berechne …"
        self.view.update()
        self._timer.start(ms)

    def _current(self):
        return self.items[self.cb_img.currentIndex() if self.cb_img is not None else 0]

    # ---- Rechnen -------------------------------------------------------------------------------------------------
    def source(self, e):
        k = e["idx"]
        if k not in self._src:
            try:
                self._src[k] = e["load"](self.ck_vis.isChecked())
            except Exception as ex:
                self._src[k] = str(ex) or type(ex).__name__
        return self._src[k]

    def result_for(self, e, o=None):
        """Result für Bild e mit den Optionen o (Standard: aktuelle). Ausnahme bei Fehlern."""
        o = vectorize.norm_opts(o or self.options())
        src = self.source(e)
        if isinstance(src, str):
            raise ValueError(src)
        tkey = tuple(sorted((k, v) for k, v in o.items() if k != "keep_image"))
        rk = (e["idx"], tkey)
        if rk in self._res:
            return self._res[rk]
        gk = (e["idx"], vectorize.group_key(o))
        grp = self._groups.get(gk)
        if grp is None:
            grp = vectorize.make_groups(src, o, self._gcache.setdefault(e["idx"], {}))
            if len(self._groups) > 12:
                self._groups.clear()
            self._groups[gk] = grp
        res = vectorize.trace(grp, o)
        if len(self._res) > 12:
            self._res.clear()
        self._res[rk] = res
        return res

    def _update(self):
        e = self._current()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            src = self.source(e)
            if isinstance(src, str):
                self.view.set_result(None, [])
                self.lbl_stats.setText(f"Nicht möglich: {src}")
                self._swatches(None, None)
                return
            if self.view.orig is None or getattr(self.view, "_orig_key", None) != e["idx"]:
                import numpy as np
                from . import imgedit
                small = imgedit.small(src.rgb, 1600)
                al = None
                if src.alpha is not None:
                    from .vectorize import _resize
                    al = _resize(src.alpha, small.shape[1], small.shape[0])
                if src.color[0] == "mask":
                    small = np.zeros_like(small)
                self.view.set_orig(_qimage(small, al))
                self.view._orig_key = e["idx"]
            try:
                res = self.result_for(e)
            except Exception as ex:
                self.view.set_result(None, [])
                self.lbl_stats.setText(f"Fehler: {ex}")
                self._swatches(None, None)
                return
            cols = vectorize.preview_rgb(res)
            if src.color[0] == "mask":
                cols = [(0, 0, 0)]
            self.view.set_result(res, cols)
            sz = f"{res.tw} × {res.th} px" + ("" if (res.tw, res.th) == (src.w, src.h) else
                                              f" (Bild {src.w} × {src.h} px)")
            self.lbl_stats.setText(f"<b>{len(res.shapes)}</b> Flächen · <b>{res.used_colors()}</b> Farben · "
                                   f"{res.nodes:,} Knoten".replace(",", ".") + f"<br>Rechengröße {sz}")
            self._swatches(res, src)
        finally:
            QApplication.restoreOverrideCursor()

    def _swatches(self, res, src):
        while self.sw_box.count():
            it = self.sw_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if res is None or src is None:
            return
        used = sorted({s.group for s in res.shapes})
        for j in used[:24]:
            rgb = tuple(int(v) for v in res.groups.rgb[j]) if src.color[0] != "mask" else (0, 0, 0)
            self.sw_box.addWidget(Swatch(rgb, _color_text(src, res.groups.native[j])))
        if len(used) > 24:
            self.sw_box.addWidget(QLabel(f"+{len(used) - 24}"))
        self.sw_box.addStretch(1)


def _color_text(src, native):
    kind, val = src.color
    if kind == "mask":
        return "Füllfarbe der Bildmaske"
    vals = [float(v) for v in native]
    if kind == "dev" and val == "k" or (kind == "cs" and src.info.family == "cmyk" and len(vals) == 4):
        return "C {:.0f} M {:.0f} Y {:.0f} K {:.0f} %".format(*[v * 100 for v in vals])
    if kind == "dev" and val == "rg" or (kind == "cs" and src.info.family == "rgb" and len(vals) == 3):
        return "R {:.0f} G {:.0f} B {:.0f}".format(*[v * 255 for v in vals])
    if kind == "dev" and val == "g":
        return f"Grau {vals[0] * 100:.0f} %"
    if src.info.family == "lab":
        return "L {:.0f} a {:.0f} b {:.0f}".format(*vals)
    names = getattr(src.info, "chan_names", None) or []
    if names and len(names) == len(vals):
        return " · ".join(f"{n} {v * 100:.0f} %" for n, v in zip(names, vals))
    return " ".join(f"{v:.3f}" for v in vals)
