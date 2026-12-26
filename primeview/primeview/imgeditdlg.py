"""Dialoge der Bildbearbeitung (seit 1.9.6): Bild bearbeiten (bis 1.10.0 „Farbe anpassen“, 105; Tonwertkorrektur/
Gradation/Pipetten seit 1.9.7, Körnung 1.9.8, Retusche/Kopierstempel seit 1.10.1),
Freistellen (106/107, Bereich und Pinsel seit 1.9.7), Schneidekontur aus dem Bildumriss (104)."""
import math

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, Signal
from PySide6.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QPainterPath, QIcon
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox, QDoubleSpinBox,
                               QSpinBox, QSlider, QPushButton, QDialogButtonBox, QCheckBox, QApplication, QSizePolicy,
                               QFrame, QWidget, QTabWidget, QStackedWidget, QGroupBox)

from . import imgedit

PREVIEW_PX = 360


def pixmap(arr):
    import numpy as np
    a = np.ascontiguousarray(arr, dtype=np.uint8)
    h, w = a.shape[:2]
    qi = QImage(a.data, w, h, w * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qi)


def _img_label():
    lab = QLabel()
    lab.setAlignment(Qt.AlignCenter)
    lab.setMinimumSize(PREVIEW_PX, int(PREVIEW_PX * 0.75))
    lab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    lab.setFrameShape(QFrame.StyledPanel)
    return lab


def _item_combo(items):
    cb = QComboBox()
    for k, e in enumerate(items):
        cb.addItem(f"Bild {k + 1}: {e['info_text']}", k)
    cb.setVisible(len(items) > 1)
    return cb


# ---------------------------------------------------------------------------
class ClickImage(QLabel):
    """Vorschaubild, das das Bild auf die Fläche einpasst und Mausklicks in Bildkoordinaten meldet. Seit 1.9.11 (132)
    mit Lupe am Mauszeiger (loupe; Umschalt kehrt es vorübergehend um), optional aus einem Bild höherer Auflösung (hi);
    hovered meldet die Stelle (0–1) bzw. None, partner zeigt die Lupe an der Stelle des Nachbarbildes (vorher/nachher).
    native=True: Bild in Originalgröße (Druckgrößen-Ansicht) statt eingepasst."""
    clicked = Signal(float, float)
    hovered = Signal(object)

    def __init__(self, parent=None, native=False):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        if not native:
            self.setMinimumSize(PREVIEW_PX, int(PREVIEW_PX * 0.75))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMouseTracking(True)
        self._pm = None
        self._hi = None
        self.native = native
        self.pick_cursor = False
        self.loupe = False
        self.loupe_zoom = 4.0
        self._hover = None
        self.partner = None

    def set_image(self, pm, hi=None):
        self._pm = pm
        self._hi = hi
        self.update()

    def set_hi(self, hi):
        self._hi = hi
        self.update()

    def _geo(self):
        if self._pm is None or self._pm.isNull():
            return None
        r = self.contentsRect()
        if self.native:
            f = 1.0 / max(1e-6, self._pm.devicePixelRatio())
        else:
            f = min(r.width() / self._pm.width(), r.height() / self._pm.height(), 3.0)
        w, h = self._pm.width() * f, self._pm.height() * f
        return r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, f

    def loupe_on(self):
        shift = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
        return self.loupe != shift

    def paintEvent(self, e):
        super().paintEvent(e)
        g = self._geo()
        if g is None:
            return
        x0, y0, f = g
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        from PySide6.QtCore import QRectF
        w, h = self._pm.width() * f, self._pm.height() * f
        p.drawPixmap(QRectF(x0, y0, w, h), self._pm, QRectF(0, 0, self._pm.width(), self._pm.height()))
        q = self._hover if self._hover is not None else self.partner
        if q is not None and self.loupe_on() and 0.0 <= q[0] <= 1.0 and 0.0 <= q[1] <= 1.0:
            self._draw_loupe(p, x0, y0, w, h, q)
        p.end()

    def _draw_loupe(self, p, x0, y0, w, h, q):
        from PySide6.QtCore import QRectF
        c = QPointF(x0 + q[0] * w, y0 + q[1] * h)
        R = min(95.0, max(40.0, min(self.width(), self.height()) / 3.0))
        M = float(self.loupe_zoom)
        src = self._hi if self._hi is not None and not self._hi.isNull() else self._pm
        p.save()
        clip = QPainterPath()
        clip.addEllipse(c, R, R)
        p.setClipPath(clip)
        p.fillPath(clip, self.palette().window())
        p.translate(c)
        p.scale(M, M)
        p.translate(-c)
        p.drawPixmap(QRectF(x0, y0, w, h), src, QRectF(0, 0, src.width(), src.height()))
        p.resetTransform()
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 160), 3.0))
        p.drawEllipse(c, R, R)
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawEllipse(c, R, R)
        if self._hover is not None:
            for col, wd in ((QColor(255, 255, 255), 3.0), (QColor(0, 0, 0), 1.0)):
                p.setPen(QPen(col, wd))
                p.drawLine(c + QPointF(-10, 0), c + QPointF(-3, 0))
                p.drawLine(c + QPointF(3, 0), c + QPointF(10, 0))
                p.drawLine(c + QPointF(0, -10), c + QPointF(0, -3))
                p.drawLine(c + QPointF(0, 3), c + QPointF(0, 10))
        p.restore()

    def to_norm(self, pos):
        g = self._geo()
        if g is None:
            return None
        x0, y0, f = g
        return (pos.x() - x0) / (self._pm.width() * f), (pos.y() - y0) / (self._pm.height() * f)

    def to_image(self, pos):
        g = self._geo()
        if g is None:
            return None
        x0, y0, f = g
        x, y = (pos.x() - x0) / f, (pos.y() - y0) / f
        if 0 <= x < self._pm.width() and 0 <= y < self._pm.height():
            return x, y
        return None

    def mousePressEvent(self, e):
        q = self.to_image(e.position())
        if q is not None and e.button() == Qt.LeftButton:
            self.clicked.emit(*q)

    def mouseMoveEvent(self, e):
        q = self.to_norm(e.position())
        if q is not None and not (0.0 <= q[0] <= 1.0 and 0.0 <= q[1] <= 1.0):
            q = None
        if q != self._hover:
            self._hover = q
            self.hovered.emit(q)
            self.update()

    def leaveEvent(self, e):
        if self._hover is not None:
            self._hover = None
            self.hovered.emit(None)
            self.update()
        super().leaveEvent(e)

    def set_partner(self, q):
        self.partner = q
        self.update()

    def enterEvent(self, e):
        if self.pick_cursor:
            self.setCursor(Qt.CrossCursor)
        else:
            self.unsetCursor()
        super().enterEvent(e)


class LevelsWidget(QWidget):
    """Histogramm mit Reglern für Eingabe-Schwarz/-Gamma/-Weiß und Ausgabe-Schwarz/-Weiß (wie Photoshop)."""
    changed = Signal()
    PAD, HIST_H, BAR_H, TRI = 8, 96, 10, 7

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hist = None
        self.spec = list(imgedit.TONE_NEUTRAL)
        self._drag = None
        self.setMinimumSize(280, self.HIST_H + 2 * self.BAR_H + 4 * self.TRI + 22)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_data(self, hist, spec):
        self.hist = hist
        self.spec = list(imgedit._norm_spec(spec))
        self.update()

    def _x(self, v):
        w = self.width() - 2 * self.PAD
        return self.PAD + w * float(v) / 255.0

    def _v(self, x):
        w = self.width() - 2 * self.PAD
        return min(max((x - self.PAD) / max(w, 1) * 255.0, 0.0), 255.0)

    def _ys(self):
        y_hist = 4
        y_in = y_hist + self.HIST_H + 2
        y_tri_in = y_in + self.BAR_H
        y_out = y_tri_in + 2 * self.TRI + 6
        y_tri_out = y_out + self.BAR_H
        return y_hist, y_in, y_tri_in, y_out, y_tri_out

    def _gx(self):
        ib, iw, g = self.spec[0], self.spec[1], self.spec[2]
        return ib + (iw - ib) * (0.5 ** g)

    def paintEvent(self, e):
        import numpy as np
        from PySide6.QtGui import QLinearGradient, QPolygonF
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        y_hist, y_in, y_tri_in, y_out, y_tri_out = self._ys()
        w = self.width() - 2 * self.PAD
        p.fillRect(self.PAD, y_hist, w, self.HIST_H, pal.base())
        if self.hist is not None and len(self.hist):
            h = np.asarray(self.hist, np.float64)
            top = np.percentile(h[1:-1], 99.5) if len(h) > 2 else h.max()
            top = max(top, 1.0)
            path = QPainterPath(QPointF(self._x(0), y_hist + self.HIST_H))
            for i, c in enumerate(h):
                path.lineTo(QPointF(self._x(i + 0.5), y_hist + self.HIST_H - min(c / top, 1.0) * (self.HIST_H - 2)))
            path.lineTo(QPointF(self._x(255), y_hist + self.HIST_H))
            path.closeSubpath()
            p.fillPath(path, pal.text().color() if False else QColor(110, 110, 110))
        p.setPen(QPen(pal.mid().color(), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.PAD, y_hist, w, self.HIST_H)
        for y in (y_in, y_out):
            gr = QLinearGradient(self.PAD, 0, self.PAD + w, 0)
            gr.setColorAt(0, QColor(0, 0, 0))
            gr.setColorAt(1, QColor(255, 255, 255))
            p.fillRect(self.PAD, y, w, self.BAR_H, gr)
            p.drawRect(self.PAD, y, w, self.BAR_H)

        def tri(x, y, fill):
            t = self.TRI
            poly = QPolygonF([QPointF(x, y), QPointF(x - t, y + 2 * t), QPointF(x + t, y + 2 * t)])
            p.setPen(QPen(QColor(90, 90, 90), 1))
            p.setBrush(fill)
            p.drawPolygon(poly)
        tri(self._x(self.spec[0]), y_tri_in, QColor(0, 0, 0))
        tri(self._x(self._gx()), y_tri_in, QColor(128, 128, 128))
        tri(self._x(self.spec[1]), y_tri_in, QColor(255, 255, 255))
        tri(self._x(self.spec[3]), y_tri_out, QColor(0, 0, 0))
        tri(self._x(self.spec[4]), y_tri_out, QColor(255, 255, 255))
        p.end()

    def _handles(self):
        _yh, _yi, y_tri_in, _yo, y_tri_out = self._ys()
        return [("ib", self._x(self.spec[0]), y_tri_in), ("g", self._x(self._gx()), y_tri_in),
                ("iw", self._x(self.spec[1]), y_tri_in), ("ob", self._x(self.spec[3]), y_tri_out),
                ("ow", self._x(self.spec[4]), y_tri_out)]

    def mousePressEvent(self, e):
        x, y = e.position().x(), e.position().y()
        best = None
        for k, hx, hy in self._handles():
            if hy - 4 <= y <= hy + 2 * self.TRI + 4:
                d = abs(x - hx)
                if d <= self.TRI + 4 and (best is None or d < best[0]):
                    best = (d, k)
        self._drag = best[1] if best else None

    def mouseMoveEvent(self, e):
        if not self._drag:
            return
        v = self._v(e.position().x())
        ib, iw, g, ob, ow = self.spec[:5]
        if self._drag == "ib":
            self.spec[0] = min(v, iw - 2)
        elif self._drag == "iw":
            self.spec[1] = max(v, ib + 2)
        elif self._drag == "g":
            t = (min(max(v, ib + 1), iw - 1) - ib) / max(iw - ib, 1e-6)
            self.spec[2] = round(min(max(math.log(t) / math.log(0.5), 0.1), 9.99), 2)
        elif self._drag == "ob":
            self.spec[3] = v
        elif self._drag == "ow":
            self.spec[4] = v
        self.spec[:5] = [round(x, 1) if i != 2 else x for i, x in enumerate(self.spec[:5])]
        self.update()
        self.changed.emit()

    def mouseReleaseEvent(self, e):
        self._drag = None


class CurveWidget(QWidget):
    """Gradationskurve: Punkte ziehen, Klick auf die Kurve fügt einen Punkt ein, Doppelklick/Rechtsklick entfernt ihn
    (Endpunkte bleiben, lassen sich aber verschieben). Monotone Interpolation."""
    changed = Signal()
    PAD = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pts = [[0.0, 0.0], [255.0, 255.0]]
        self.hist = None
        self._drag = None
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(self, hist, pts):
        self.hist = hist
        self.pts = [list(map(float, q)) for q in pts]
        self.update()

    def points(self):
        return tuple((round(x, 1), round(y, 1)) for x, y in self.pts)

    def _rect(self):
        s = min(self.width(), self.height()) - 2 * self.PAD
        return self.PAD + (self.width() - 2 * self.PAD - s) / 2, self.PAD, s

    def _to_w(self, x, y):
        x0, y0, s = self._rect()
        return QPointF(x0 + s * x / 255.0, y0 + s * (1 - y / 255.0))

    def _to_v(self, pos):
        x0, y0, s = self._rect()
        return (min(max((pos.x() - x0) / s * 255.0, 0.0), 255.0), min(max((1 - (pos.y() - y0) / s) * 255.0, 0.0), 255.0))

    def paintEvent(self, e):
        import numpy as np
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        x0, y0, s = self._rect()
        from PySide6.QtCore import QRectF
        p.fillRect(QRectF(x0, y0, s, s), pal.base())
        if self.hist is not None:
            h = np.asarray(self.hist, np.float64)
            top = max(np.percentile(h[1:-1], 99.5) if len(h) > 2 else h.max(), 1.0)
            path = QPainterPath(QPointF(x0, y0 + s))
            for i, c in enumerate(h):
                path.lineTo(QPointF(x0 + s * (i + 0.5) / 256.0, y0 + s - min(c / top, 1.0) * s * 0.9))
            path.lineTo(QPointF(x0 + s, y0 + s))
            path.closeSubpath()
            p.fillPath(path, QColor(150, 150, 150, 90))
        p.setPen(QPen(pal.mid().color(), 1))
        for k in range(1, 4):
            p.drawLine(QPointF(x0 + s * k / 4, y0), QPointF(x0 + s * k / 4, y0 + s))
            p.drawLine(QPointF(x0, y0 + s * k / 4), QPointF(x0 + s, y0 + s * k / 4))
        p.drawRect(QRectF(x0, y0, s, s))
        p.setPen(QPen(QColor(150, 150, 150), 1, Qt.DashLine))
        p.drawLine(QPointF(x0, y0 + s), QPointF(x0 + s, y0))
        xs = np.linspace(0, 255, 256)
        spec = imgedit.TONE_NEUTRAL[:5] + (self.points(),)
        ys = imgedit.levels_map(spec, xs)
        path = QPainterPath(self._to_w(xs[0], ys[0]))
        for x, y in zip(xs[1:], ys[1:]):
            path.lineTo(self._to_w(x, y))
        p.setPen(QPen(pal.text().color(), 2))
        p.drawPath(path)
        p.setBrush(pal.base())
        for i, (x, y) in enumerate(self.pts):
            q = self._to_w(x, y)
            p.setBrush(QColor(43, 108, 212) if i == self._drag else pal.base())
            p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
        p.end()

    def _hit(self, pos):
        for i, (x, y) in enumerate(self.pts):
            q = self._to_w(x, y)
            if abs(q.x() - pos.x()) <= 7 and abs(q.y() - pos.y()) <= 7:
                return i
        return None

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        if e.button() == Qt.RightButton:
            if i is not None and 0 < i < len(self.pts) - 1:
                del self.pts[i]
                self.update()
                self.changed.emit()
            return
        if i is None:
            x, y = self._to_v(e.position())
            k = next((j for j, q in enumerate(self.pts) if q[0] > x), len(self.pts))
            if 0 < k < len(self.pts) and self.pts[k - 1][0] + 2 < x < self.pts[k][0] - 2:
                self.pts.insert(k, [x, y])
                i = k
                self.changed.emit()
        self._drag = i
        self.update()

    def mouseDoubleClickEvent(self, e):
        i = self._hit(e.position())
        if i is not None and 0 < i < len(self.pts) - 1:
            del self.pts[i]
            self._drag = None
            self.update()
            self.changed.emit()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        i = self._drag
        x, y = self._to_v(e.position())
        lo = self.pts[i - 1][0] + 2 if i > 0 else 0.0
        hi = self.pts[i + 1][0] - 2 if i < len(self.pts) - 1 else 255.0
        self.pts[i] = [min(max(x, lo), hi), y]
        self.update()
        self.changed.emit()

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.update()


def screen_pxmm(widget, settings):
    """(logische Pixel je mm des Monitors, abgeglichen?) – Wert aus dem Abgleich bzw. von Windows."""
    scr = widget.screen() if widget is not None else QApplication.primaryScreen()
    name = scr.name() if scr is not None else ""
    cal = (getattr(settings, "screen_pxmm", None) or {}).get(name) if settings is not None else None
    if cal:
        return float(cal), True, name
    dpi = scr.physicalDotsPerInch() if scr is not None else 96.0
    return (dpi if dpi > 20 else 96.0) / 25.4, False, name


class CalibrateDialog(QDialog):
    """Abgleich der Monitorgröße: ein Balken von 100 mm (nach aktuellem Wert) wird mit einem Lineal nachgemessen."""

    def __init__(self, pxmm, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Monitor abgleichen")
        self.pxmm = pxmm
        lay = QVBoxLayout(self)
        t = QLabel("Miss den schwarzen Balken mit einem Lineal nach und trag die Länge ein. Danach zeigt „Druckgröße 1:1“ "
                   "auf diesem Monitor die echte Größe (gilt je Monitor).")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.bar = QLabel()
        self.bar.setFixedHeight(46)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.addWidget(QLabel("Gemessene Länge:"))
        self.sp = QDoubleSpinBox()
        self.sp.setRange(20.0, 400.0)
        self.sp.setDecimals(1)
        self.sp.setSuffix(" mm")
        self.sp.setValue(100.0)
        row.addWidget(self.sp)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset)
        bb.button(QDialogButtonBox.Reset).setText("Wert von Windows")
        bb.button(QDialogButtonBox.Reset).clicked.connect(self._reset)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.windows = False
        self._draw()

    def _draw(self):
        w = int(round(100.0 * self.pxmm))
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(round((w + 20) * dpr)), int(round(46 * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor(255, 255, 255))
        p = QPainter(pm)
        p.fillRect(10, 14, w, 18, QColor(0, 0, 0))
        p.setPen(QPen(QColor(0, 0, 0), 1))
        for k in range(11):
            x = 10 + w * k / 10.0
            p.drawLine(QPointF(x, 4), QPointF(x, 42))
        p.end()
        self.bar.setPixmap(pm)
        self.setMinimumWidth(w + 60)

    def _reset(self):
        self.windows = True
        self.accept()

    def result_pxmm(self):
        return self.pxmm * 100.0 / max(self.sp.value(), 1.0)


class GrainMaskDialog(QDialog):
    """Wirkungsbereich der Körnung mit dem Pinsel ändern: „Korn hier“ / „hier nicht“ (orange = Körnung)."""

    def __init__(self, rgb, base_mask, strokes, brush=(0.03, 0.8), parent=None):
        super().__init__(parent)
        self.setWindowTitle("Wirkungsbereich der Körnung")
        self.rgb, self.base = rgb, base_mask
        lay = QVBoxLayout(self)
        t = QLabel("Orange = hier kommt Körnung hin. Mit dem Pinsel „Korn hier“ ergänzen bzw. „hier nicht“ ausnehmen, z. B. "
                   "Augen, Schmuck, Text. Die Striche gelten für dieses Bild.")
        t.setWordWrap(True)
        lay.addWidget(t)
        row = QHBoxLayout()
        self.b_keep = QPushButton(stroke_icon(MaskCanvas.KEEP), "Korn hier")
        self.b_rem = QPushButton(stroke_icon(MaskCanvas.REMOVE), "hier nicht")
        for b in (self.b_keep, self.b_rem):
            b.setCheckable(True)
            row.addWidget(b)
        self.b_keep.toggled.connect(lambda on: self._tool(MaskCanvas.KEEP if on else None))
        self.b_rem.toggled.connect(lambda on: self._tool(MaskCanvas.REMOVE if on else None))
        row.addWidget(QLabel("Größe:"))
        self.sl_size = QSlider(Qt.Horizontal)
        self.sl_size.setRange(1, 300)
        self.sl_size.setValue(int(round(brush[0] * 1000)))
        row.addWidget(self.sl_size, 1)
        row.addWidget(QLabel("Härte:"))
        self.sl_hard = QSlider(Qt.Horizontal)
        self.sl_hard.setRange(0, 100)
        self.sl_hard.setValue(int(round(brush[1] * 100)))
        row.addWidget(self.sl_hard, 1)
        b_undo = QPushButton("Rückgängig")
        b_undo.clicked.connect(self._undo)
        b_clr = QPushButton("Alle Striche löschen")
        b_clr.clicked.connect(self._clear)
        row.addWidget(b_undo)
        row.addWidget(b_clr)
        self.cb_show = QCheckBox("Striche anzeigen")
        self.cb_show.setChecked(True)
        row.addWidget(self.cb_show)
        lay.addLayout(row)
        self.canvas = MaskCanvas()
        self.cb_show.toggled.connect(lambda on: (setattr(self.canvas, "show_strokes", bool(on)), self.canvas.update()))
        self.canvas.strokes = list(strokes or ())
        self.canvas.strokeAdded.connect(self._update)
        lay.addWidget(self.canvas, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.sl_size.valueChanged.connect(lambda _v: self._brush())
        self.sl_hard.valueChanged.connect(lambda _v: self._brush())
        self._brush()
        self.b_keep.setChecked(True)
        self.resize(900, 720)
        self._update()

    def _tool(self, k):
        for key, b in ((MaskCanvas.KEEP, self.b_keep), (MaskCanvas.REMOVE, self.b_rem)):
            if key != k and b.isChecked():
                b.blockSignals(True)
                b.setChecked(False)
                b.blockSignals(False)
        self.canvas.tool = k or MaskCanvas.NONE

    def _brush(self):
        self.canvas.brush = (self.sl_size.value() / 1000.0, self.sl_hard.value() / 100.0)
        self.canvas.update()

    def mask(self):
        import numpy as np
        m = np.array(self.base, dtype=np.float32, copy=True)
        h, w = m.shape
        for st in self.canvas.strokes:
            lay = imgedit.stroke_region(st, w, h)
            m = m * (1.0 - lay) + lay if st[0] == imgedit.KEEP else m * (1.0 - lay)
        return m

    def _update(self):
        import numpy as np
        m = self.mask()[..., None]
        col = np.array([255, 140, 0], np.float32)
        out = self.rgb.astype(np.float32) * (1 - 0.45 * m) + col * 0.45 * m
        self.canvas.set_image(pixmap(np.clip(out, 0, 255).astype(np.uint8)))

    def _undo(self):
        if self.canvas.strokes:
            self.canvas.strokes.pop()
            self._update()

    def _clear(self):
        self.canvas.strokes = []
        self._update()

    def strokes(self):
        return tuple(self.canvas.strokes)


class CloneCanvas(QWidget):
    """Kopierstempel (Punkt 137, seit 1.10.1) und Radierer (338, seit 1.16.27): Alt+Klick setzt die Quelle, Ziehen
    malt. „Ausgerichtet“: der Abstand Quelle–Ziel bleibt für alle weiteren Striche, bis eine neue Quelle gesetzt wird
    (wie Photoshop). Koordinaten normiert auf das angezeigte Bild; Lupe am Mauszeiger (Umschalt kehrt sie
    vorübergehend um). Seit 1.16.27: Quelle in der Pinselspitze und live beim Malen, Überlagerung, Zoom wie in der
    Seitenansicht (Touchpad-Zoom/Strg+Rad zum Zeiger, Rad verschiebt, Leertaste/mittlere Taste ziehen, 0 = einpassen,
    1 = 1:1) mit nachgeladenem Ausschnitt in höherer Auflösung. Meldet strokeAdded mit (dx, dy, Größe, Härte,
    Deckkraft, Punkte) bzw. beim Radierer (0, 0, Größe, Härte, Deckkraft, Punkte, "e")."""
    strokeAdded = Signal(tuple)
    sourceChanged = Signal()
    zoomChanged = Signal()
    regionWanted = Signal(tuple)          # (u0, v0, u1, v1, Breite px, Höhe px) – normiert auf das angezeigte Bild
    ZOOM_MAX = 8.0                        # 800 % (Bildpixel des Originals : Bildschirmpixel)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(PREVIEW_PX, int(PREVIEW_PX * 0.75))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, False)
        self._pm = None
        self.brush = (0.03, 0.6, 1.0)     # Durchmesser (Anteil der längeren Seite), Härte, Deckkraft
        self.aligned = True
        self.tool = "stamp"               # "stamp" | "erase"
        self.overlay = False              # Quelle halbtransparent über dem ganzen Bild
        self.source = None                # Quelle (normiert)
        self.offset = None                # Versatz Quelle − Ziel (ausgerichtet)
        self._cur = None
        self._cur_off = None
        self._hover = None
        self.loupe = True
        self.loupe_zoom = 4.0
        self.full_px = None               # (Breite, Höhe) des angezeigten Bildes in Originalpixeln (für 1:1/%)
        self._zoom = 1.0                  # 1 = eingepasst
        self._center = (0.5, 0.5)         # Bildmitte der Ansicht (normiert)
        self._region = None               # (QPixmap, (u0, v0, u1, v1)) – Ausschnitt in höherer Auflösung
        self._pan = None                  # (Startpunkt, Mitte beim Start)
        self._space = False
        self._chk = None
        self._rtimer = QTimer(self)
        self._rtimer.setSingleShot(True)
        self._rtimer.setInterval(180)
        self._rtimer.timeout.connect(self._want_region)

    # ---- Bild und Ansicht ---------------------------------------------------------------------------------------
    def set_image(self, pm):
        same = self._pm is not None and pm is not None and self._pm.size() == pm.size()
        self._pm = pm
        self._region = None
        if not same:
            self._zoom, self._center = 1.0, (0.5, 0.5)
            self.zoomChanged.emit()
        self._rtimer.start()
        self.update()

    def set_region(self, pm, box):
        """Ausschnitt box = (u0, v0, u1, v1) in höherer Auflösung (vom Dialog nachgeladen)."""
        self._region = (pm, tuple(box)) if pm is not None and not pm.isNull() else None
        self.update()

    def reset_source(self):
        self.source, self.offset = None, None
        self.update()

    def _fit(self):
        r = self.rect().adjusted(2, 2, -2, -2)
        return r, min(r.width() / self._pm.width(), r.height() / self._pm.height(), 3.0)

    def _geo(self):
        if self._pm is None or self._pm.isNull():
            return None
        r, f0 = self._fit()
        f = f0 * self._zoom
        w, h = self._pm.width() * f, self._pm.height() * f
        cu, cv = self._center
        x0 = r.x() + r.width() / 2 - cu * w if w > r.width() else r.x() + (r.width() - w) / 2
        y0 = r.y() + r.height() / 2 - cv * h if h > r.height() else r.y() + (r.height() - h) / 2
        return x0, y0, w, h

    def _clamp(self):
        g = self._geo()
        if g is None:
            return
        r, _f = self._fit()
        _x0, _y0, w, h = g
        cu, cv = self._center
        hu = r.width() / 2 / w if w else 0.5
        hv = r.height() / 2 / h if h else 0.5
        cu = 0.5 if hu >= 0.5 else min(max(cu, hu), 1 - hu)
        cv = 0.5 if hv >= 0.5 else min(max(cv, hv), 1 - hv)
        self._center = (cu, cv)

    def zoom_max(self):
        """Höchster Zoom relativ zu eingepasst: 800 % der Originalpixel."""
        if self._pm is None or self._pm.isNull():
            return 1.0
        _r, f0 = self._fit()
        fw = (self.full_px or (self._pm.width(), self._pm.height()))[0]
        return max(1.0, self.ZOOM_MAX * fw / (self._pm.width() * f0))

    def zoom_percent(self):
        """Bildschirmpixel je Originalpixel in Prozent."""
        g = self._geo()
        if g is None:
            return 100.0
        fw = (self.full_px or (self._pm.width(), self._pm.height()))[0]
        return 100.0 * g[2] / float(max(1, fw))

    def zoom_to(self, z, anchor=None):
        """Zoom z (1 = eingepasst); anchor = Widgetpunkt, der an seiner Bildstelle bleibt."""
        g = self._geo()
        if g is None:
            return
        z = min(max(float(z), 1.0), self.zoom_max())
        if anchor is None:
            anchor = QPointF(self.width() / 2, self.height() / 2)
        x0, y0, w, h = g
        au, av = (anchor.x() - x0) / w, (anchor.y() - y0) / h
        self._zoom = z
        _x0, _y0, w2, h2 = self._geo()
        r, _f = self._fit()
        # Ansicht so legen, dass (au, av) unter anchor bleibt
        cu = au - (anchor.x() - (r.x() + r.width() / 2)) / w2
        cv = av - (anchor.y() - (r.y() + r.height() / 2)) / h2
        self._center = (cu, cv)
        self._clamp()
        self._view_changed()

    def zoom_by(self, f, anchor=None):
        self.zoom_to(self._zoom * f, anchor)

    def zoom_fit(self):
        self._zoom, self._center = 1.0, (0.5, 0.5)
        self._view_changed()

    def zoom_100(self):
        """1:1 – ein Originalpixel = ein Bildschirmpixel, um die Mitte bzw. den Zeiger."""
        g = self._geo()
        if g is None:
            return
        fw = (self.full_px or (self._pm.width(), self._pm.height()))[0]
        _r, f0 = self._fit()
        z = fw / (self._pm.width() * f0)
        anchor = self._to_w(*self._hover) if self._hover is not None else None
        self.zoom_to(z, anchor)

    def pan_by(self, dx, dy):
        g = self._geo()
        if g is None:
            return
        self._center = (self._center[0] - dx / g[2], self._center[1] - dy / g[3])
        self._clamp()
        self._view_changed()

    def _view_changed(self):
        self._rtimer.start()
        self.zoomChanged.emit()
        self.update()

    def visible_box(self):
        """Sichtbarer Bildteil (u0, v0, u1, v1) und seine Größe in Bildschirmpixeln."""
        g = self._geo()
        if g is None:
            return None
        x0, y0, w, h = g
        u0, v0 = max(0.0, -x0 / w), max(0.0, -y0 / h)
        u1, v1 = min(1.0, (self.width() - x0) / w), min(1.0, (self.height() - y0) / h)
        if u1 <= u0 or v1 <= v0:
            return None
        return (u0, v0, u1, v1), ((u1 - u0) * w, (v1 - v0) * h)

    def _want_region(self):
        """Höhere Auflösung anfordern, sobald ein Pixel des Vorschaubildes größer als ein Bildschirmpixel ist."""
        vb = self.visible_box()
        g = self._geo()
        if vb is None or g is None or g[2] <= self._pm.width() * 1.15:
            if self._region is not None:
                self._region = None
                self.update()
            return
        (u0, v0, u1, v1), (sw, sh) = vb
        if self._region is not None and self._region[1] == (u0, v0, u1, v1):
            return
        self.regionWanted.emit((u0, v0, u1, v1, int(math.ceil(sw)), int(math.ceil(sh))))

    def _to_n(self, pos):
        g = self._geo()
        if g is None:
            return None
        x0, y0, w, h = g
        return (pos.x() - x0) / w, (pos.y() - y0) / h

    def _to_w(self, u, v):
        x0, y0, w, h = self._geo()
        return QPointF(x0 + u * w, y0 + v * h)

    def _brush_px(self):
        g = self._geo()
        return 0.0 if g is None else self.brush[0] * max(g[2], g[3])

    def _cur_offset(self):
        """Versatz für den nächsten bzw. laufenden Strich (None = noch keine Quelle)."""
        if self.tool == "erase":
            return None
        if self._cur_off is not None:
            return self._cur_off
        if self.aligned and self.offset is not None:
            return self.offset
        if self.source is not None and self._hover is not None:
            return (self.source[0] - self._hover[0], self.source[1] - self._hover[1])
        return None

    def loupe_active(self):
        shift = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
        return (self.loupe != shift) and self._hover is not None and self._pan is None and \
            0.0 <= self._hover[0] <= 1.0 and 0.0 <= self._hover[1] <= 1.0

    # ---- Zeichnen -----------------------------------------------------------------------------------------------
    def _draw_img(self, p, g, du=0.0, dv=0.0):
        """Bild (und nachgeladenen Ausschnitt) um (du, dv) normiert verschoben zeichnen."""
        x0, y0, w, h = g
        x0, y0 = x0 + du * w, y0 + dv * h
        p.drawPixmap(QRectF(x0, y0, w, h), self._pm, QRectF(0, 0, self._pm.width(), self._pm.height()))
        if self._region is not None:
            pm, (u0, v0, u1, v1) = self._region
            p.drawPixmap(QRectF(x0 + u0 * w, y0 + v0 * h, (u1 - u0) * w, (v1 - v0) * h), pm,
                         QRectF(0, 0, pm.width(), pm.height()))

    def _checker(self):
        if self._chk is None:
            im = QImage(16, 16, QImage.Format_RGB32)
            im.fill(QColor(255, 255, 255))
            pp = QPainter(im)
            pp.fillRect(0, 0, 8, 8, QColor(214, 214, 214))
            pp.fillRect(8, 8, 8, 8, QColor(214, 214, 214))
            pp.end()
            from PySide6.QtGui import QBrush
            self._chk = QBrush(im)
        return self._chk

    def _stroke_path(self):
        path = QPainterPath(self._to_w(*self._cur[0]))
        for q in self._cur[1:]:
            path.lineTo(self._to_w(*q))
        if len(self._cur) == 1:
            path.lineTo(self._to_w(*self._cur[0]) + QPointF(0.01, 0))
        from PySide6.QtGui import QPainterPathStroker
        st = QPainterPathStroker()
        st.setWidth(max(1.0, self._brush_px()))
        st.setCapStyle(Qt.RoundCap)
        st.setJoinStyle(Qt.RoundJoin)
        return st.createStroke(path).simplified()

    def _paint_live(self, p, g, clip):
        """Inhalt im Pfad clip: Quelle (Stempel) bzw. Schachbrett (Radierer), mit Deckkraft."""
        p.save()
        p.setClipPath(clip)
        p.setOpacity(max(0.05, min(1.0, self.brush[2])))
        if self.tool == "erase":
            p.fillPath(clip, self._checker())
        else:
            off = self._cur_offset()
            if off is not None:
                self._draw_img(p, g, -off[0], -off[1])
        p.restore()

    def _marks(self, p, c, scale=1.0, origin=None):
        """Pinselkreis am Zeiger und Kreuz an der Quelle (Lupe: um die Mitte vergrößert)."""
        r = self._brush_px() / 2 * scale
        for col, st in ((QColor(255, 255, 255), Qt.SolidLine), (QColor(0, 0, 0), Qt.DotLine)):
            p.setPen(QPen(col, 1, st))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, r, r)
        if self.tool == "erase":
            d = min(6.0, r * 0.5)
            p.setPen(QPen(QColor(220, 30, 30), 1.4))
            p.drawLine(c + QPointF(-d, -d), c + QPointF(d, d))
            p.drawLine(c + QPointF(-d, d), c + QPointF(d, -d))
            return
        off = self._cur_offset()
        if off is None and self.source is not None:
            s = self._to_w(*self.source)
        elif off is not None and self._hover is not None:
            s = self._to_w(self._hover[0] + off[0], self._hover[1] + off[1])
        else:
            return
        if origin is not None:
            s = origin + (s - origin) * scale
        for col, wd in ((QColor(255, 255, 255), 3.0), (QColor(220, 30, 30), 1.4)):
            p.setPen(QPen(col, wd))
            p.drawEllipse(s, r, r)
            p.drawLine(s + QPointF(-8, 0), s + QPointF(8, 0))
            p.drawLine(s + QPointF(0, -8), s + QPointF(0, 8))

    def _paint_content(self, p, g):
        """Bild, Überlagerung, laufender Strich und Quelle in der Pinselspitze."""
        self._draw_img(p, g)
        off = self._cur_offset()
        if self.overlay and off is not None:
            p.save()
            p.setOpacity(0.4)
            self._draw_img(p, g, -off[0], -off[1])
            p.restore()
        if self._cur:
            self._paint_live(p, g, self._stroke_path())
        if self._hover is not None and self._pan is None and (off is not None or self.tool == "erase") \
                and not self._cur:
            clip = QPainterPath()
            r = self._brush_px() / 2
            clip.addEllipse(self._to_w(*self._hover), r, r)
            if self.tool == "erase":
                p.save()
                p.setClipPath(clip)
                p.setOpacity(0.35 * max(0.05, self.brush[2]))
                p.fillPath(clip, self._checker())
                p.restore()
            else:
                self._paint_live(p, g, clip)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom_percent() < 200.0)
        p.fillRect(self.rect(), self.palette().window())
        g = self._geo()
        if g is None:
            p.end()
            return
        self._paint_content(p, g)
        if self.loupe_active():
            self._draw_loupe(p, g)
        elif self._hover is not None and self._pan is None:
            self._marks(p, self._to_w(*self._hover))
        elif self.source is not None and self.tool != "erase":
            s = self._to_w(*self.source)
            p.setPen(QPen(QColor(220, 30, 30), 1.4))
            p.drawLine(s + QPointF(-8, 0), s + QPointF(8, 0))
            p.drawLine(s + QPointF(0, -8), s + QPointF(0, 8))
        if self._zoom > 1.0001:
            t = f"{self.zoom_percent():.0f} %"
            fm = p.fontMetrics()
            rr = QRectF(6, self.height() - fm.height() - 10, fm.horizontalAdvance(t) + 12, fm.height() + 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 140))
            p.drawRoundedRect(rr, 4, 4)
            p.setPen(QColor(255, 255, 255))
            p.drawText(rr, Qt.AlignCenter, t)
        p.end()

    def _draw_loupe(self, p, g):
        c = self._to_w(*self._hover)
        R, M = 110.0, float(self.loupe_zoom)
        p.save()
        clip = QPainterPath()
        clip.addEllipse(c, R, R)
        p.setClipPath(clip)
        p.fillPath(clip, self.palette().window())
        p.translate(c)
        p.scale(M, M)
        p.translate(-c)
        self._paint_content(p, g)
        p.resetTransform()
        p.setClipPath(clip)
        self._marks(p, c, M, origin=c)
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 160), 3.0))
        p.drawEllipse(c, R, R)
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawEllipse(c, R, R)
        p.restore()

    # ---- Eingabe ------------------------------------------------------------------------------------------------
    def event(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.NativeGesture:
            try:
                if e.gestureType() == Qt.ZoomNativeGesture:
                    self.zoom_by(1.0 + e.value(), e.position())
                    e.accept()
                    return True
            except Exception:
                pass
        return super().event(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            d = e.angleDelta().y()
            if d:
                self.zoom_by(1.15 ** (d / 120.0), e.position())
            e.accept()
            return
        if self._zoom <= 1.0001:
            e.ignore()
            return
        pd = e.pixelDelta()
        if not pd.isNull():
            dx, dy = pd.x(), pd.y()
        else:
            ad = e.angleDelta()
            dx, dy = ad.x() / 120.0 * 60, ad.y() / 120.0 * 60
        if e.modifiers() & Qt.ShiftModifier and not dx:
            dx, dy = dy, 0
        self.pan_by(dx, dy)
        e.accept()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space and not e.isAutoRepeat():
            self._space = True
            self.setCursor(Qt.OpenHandCursor)
            return
        if k == Qt.Key_Space:
            return
        if not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            if k == Qt.Key_0:
                self.zoom_fit()
                return
            if k == Qt.Key_1:
                self.zoom_100()
                return
        e.ignore()

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self._space = False
            if self._pan is None:
                self.unsetCursor()
            return
        e.ignore()

    def focusOutEvent(self, e):
        self._space = False
        super().focusOutEvent(e)

    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and self._space):
            self._pan = (QPointF(e.position()), self._center)
            self.setCursor(Qt.ClosedHandCursor)
            self.update()
            return
        if e.button() != Qt.LeftButton:
            return
        q = self._to_n(e.position())
        if q is None:
            return
        if self.tool == "erase":
            self._cur_off = None
            self._cur = [q]
            self.update()
            return
        if e.modifiers() & Qt.AltModifier:
            self.source, self.offset = q, None
            self.sourceChanged.emit()
            self.update()
            return
        if self.source is None and self.offset is None:
            return
        off = self.offset if (self.aligned and self.offset is not None) else \
            (self.source[0] - q[0], self.source[1] - q[1])
        self._cur_off = off
        self._cur = [q]
        self.update()

    def mouseMoveEvent(self, e):
        if self._pan is not None:
            p0, c0 = self._pan
            g = self._geo()
            if g is not None:
                d = e.position() - p0
                self._center = (c0[0] - d.x() / g[2], c0[1] - d.y() / g[3])
                self._clamp()
                self._view_changed()
            return
        q = self._to_n(e.position())
        self._hover = q
        if self._cur is not None and q is not None:
            last = self._to_w(*self._cur[-1])
            if abs(e.position().x() - last.x()) + abs(e.position().y() - last.y()) > 1.5:
                self._cur.append(q)
        self.update()

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self._pan is not None:
            self._pan = None
            if self._space:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            self.update()
            return
        if self._cur is None:
            return
        pts, off = self._cur, self._cur_off
        self._cur, self._cur_off = None, None
        r5 = lambda t: (round(t[0], 5), round(t[1], 5))
        b = (round(self.brush[0], 5), round(self.brush[1], 2), round(self.brush[2], 2), tuple(r5(q) for q in pts))
        if self.tool == "erase":
            self.strokeAdded.emit((0.0, 0.0) + b + (imgedit.ERASE,))
        else:
            if self.aligned:
                self.offset = off
            self.strokeAdded.emit((round(off[0], 5), round(off[1], 5)) + b)
        self.update()


def _side_arrow(color, left):
    """355: kleines Dreieck ◀/▶ (5×9 in 13×13) wie die Pfeile der Zahlenfelder."""
    img = QImage(13, 13, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    path = QPainterPath()
    if left:
        path.moveTo(9, 2)
        path.lineTo(9, 11)
        path.lineTo(4, 6.5)
    else:
        path.moveTo(4, 2)
        path.lineTo(4, 11)
        path.lineTo(9, 6.5)
    path.closeSubpath()
    p.drawPath(path)
    p.end()
    return QIcon(QPixmap.fromImage(img))


class _RgbInfo:
    family = "rgb"


_RGB_INFO = _RgbInfo()


class HueBar(QWidget):
    """346: Farbtonbalken eines eigenen Bereichs – Mitte des Balkens = Mitte des Bereichs (der Balken läuft mit, kein
    Sprung bei 0°/360°). Innere Griffe = voller Bereich, äußere = Ende des weichen Übergangs. Ziehen im Bereich verschiebt
    den Farbton, Klick daneben setzt die Mitte. 353: linke und rechte Seite getrennt; Umschalt beim Ziehen eines Griffs
    stellt beide Seiten gleich."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(34)
        self.setMouseTracking(True)
        self.hc = 0.0
        self.hin, self.hout, self.hin_r, self.hout_r = 15.0, 45.0, 15.0, 45.0
        self._drag = None
        self._cols = None
        self.setFocusPolicy(Qt.ClickFocus)              # 355: Pfeiltasten ←/→ verschieben den Bereich

    def shift(self, deg):
        """355: Mitte des Bereichs um deg verschieben (< 0 = zu den Farben links im Balken)."""
        self.hc = (self.hc + float(deg)) % 360.0
        self.update()
        self.changed.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            step = 10.0 if e.modifiers() & Qt.ShiftModifier else 1.0
            self.shift(-step if e.key() == Qt.Key_Left else step)
            return
        super().keyPressEvent(e)

    def set_range(self, hc, hin, hout, hin_r=None, hout_r=None):
        self.hc = float(hc) % 360.0
        self.hin, self.hout = float(hin), max(float(hin), float(hout))
        self.hin_r = self.hin if hin_r is None else float(hin_r)
        self.hout_r = max(self.hin_r, self.hout if hout_r is None else float(hout_r))
        self.update()

    def _colors(self):
        if self._cols is None:
            import numpy as np
            h = np.radians(np.arange(360, dtype=np.float32))
            lab = np.stack([np.full(360, 62.0, np.float32), 48.0 * np.cos(h), 48.0 * np.sin(h)], axis=-1)[None]
            rgb = (imgedit._lab_to_srgb(lab)[0] * 255.0).round().astype(int)
            self._cols = [QColor(int(r), int(g), int(b)) for r, g, b in rgb]
        return self._cols

    def _x(self, off):
        w = max(1, self.width() - 12)
        return 6 + (off + 180.0) / 360.0 * w

    def _off(self, x):
        w = max(1, self.width() - 12)
        return (x - 6) / w * 360.0 - 180.0

    def _handles(self):
        return (("out_l", -self.hout), ("in_l", -self.hin), ("in_r", self.hin_r), ("out_r", self.hout_r))

    def paintEvent(self, _e):
        p = QPainter(self)
        cols = self._colors()
        w = max(1, self.width() - 12)
        top, hb = 4, self.height() - 14
        for i in range(w):
            hue = int(round(self.hc + (i / w) * 360.0 - 180.0)) % 360
            p.setPen(cols[hue])
            p.drawLine(6 + i, top, 6 + i, top + hb)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        xo0, xo1 = self._x(-self.hout), self._x(self.hout_r)
        p.drawRect(QRectF(6, top, max(0.0, xo0 - 6), hb))
        p.drawRect(QRectF(xo1, top, max(0.0, 6 + w - xo1), hb))
        path = QPainterPath()                                   # Verlauf des Gewichts als Linie
        path.moveTo(self._x(-self.hout), top + hb)
        path.lineTo(self._x(-self.hin), top + 1)
        path.lineTo(self._x(self.hin_r), top + 1)
        path.lineTo(self._x(self.hout_r), top + hb)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 2.0))
        p.drawPath(path)
        p.setPen(QPen(QColor(20, 20, 20), 1.0))
        for name, off in self._handles():
            x = self._x(off)
            p.setBrush(QColor(255, 255, 255) if name.startswith("in") else QColor(160, 160, 160))
            tri = QPainterPath()
            tri.moveTo(x, top + hb + 1)
            tri.lineTo(x - 5, top + hb + 9)
            tri.lineTo(x + 5, top + hb + 9)
            tri.closeSubpath()
            p.drawPath(tri)
        p.end()

    def _hits(self, x):
        """Griffe im Fangbereich, der nächste zuerst; 354: liegen mehrere (fast) gleichauf, alle davon."""
        hs = sorted((abs(self._x(off) - x), name) for name, off in self._handles() if abs(self._x(off) - x) <= 7)
        return [n for d, n in hs if d <= hs[0][0] + 2.0] if hs else []

    def _hit(self, x):
        hs = self._hits(x)
        return hs[0] if hs else None

    @staticmethod
    def _choose(cands, dx):
        """354: bei übereinanderliegenden Griffen entscheidet die Zugrichtung – nach außen der äußere, nach innen
        der innere (auf der Seite, zu der gezogen wird)."""
        right = dx > 0
        outward = [c for c in cands if c.endswith("_r") == right]     # Seite, auf der nach außen gezogen wird
        if outward:
            return next((c for c in outward if c.startswith("out")), outward[0])
        return next((c for c in cands if c.startswith("in")), cands[0])

    def _inside(self, off):
        return -self.hout <= off <= self.hout_r

    def mousePressEvent(self, e):
        x = e.position().x()
        hs = self._hits(x)
        h = hs[0] if len(hs) == 1 else (tuple(hs) if hs else None)   # 354: mehrdeutig → bei der ersten Bewegung
        if h is None:
            off = self._off(x)
            h = "move" if self._inside(off) else None
            if h is None:                                       # Klick daneben: Mitte dorthin
                self.hc = (self.hc + off) % 360.0
                self.update()
                self.changed.emit()
                return
        self._drag = (h, x, self.hc)

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._drag is None:
            self.setCursor(Qt.SizeHorCursor if self._hit(x) else Qt.OpenHandCursor
                           if self._inside(self._off(x)) else Qt.PointingHandCursor)
            return
        kind, x0, hc0 = self._drag
        if isinstance(kind, tuple):                             # 354: Griff nach der Zugrichtung wählen
            if abs(x - x0) < 1.0:
                return
            kind = self._choose(list(kind), x - x0)
            self._drag = (kind, x0, hc0)
        if kind == "move":
            self.hc = (hc0 - (self._off(x) - self._off(x0))) % 360.0
        else:
            off = self._off(x)
            val = min(180.0, max(0.0, -off if kind.endswith("_l") else off))
            both = bool(e.modifiers() & Qt.ShiftModifier)
            sides = ("l", "r") if both else (kind[-1],)
            for sd in sides:
                kin, kout = ("hin", "hout") if sd == "l" else ("hin_r", "hout_r")
                if kind.startswith("in"):
                    setattr(self, kin, val)
                    setattr(self, kout, max(getattr(self, kout), val))
                else:                                           # 354: äußerer schiebt den inneren nach innen mit
                    setattr(self, kout, val)
                    setattr(self, kin, min(getattr(self, kin), val))
        self.update()
        self.changed.emit()

    def mouseReleaseEvent(self, _e):
        self._drag = None


class SelectiveSection(QWidget):
    """346: Abschnitt „Selektive Farbe“ in „Farbe und Tonwert“ (aufklappbar): Bereich wählen (feste Bereiche wie
    Photoshop oder drei eigene mit Farbtonbalken), je Bereich Farbton/Sättigung/Helligkeit und C/M/Y/K."""
    changed = Signal()
    pickToggled = Signal(bool)
    toneToggled = Signal(bool)              # 350: Pipette „Ton übernehmen“ (Färben)

    def __init__(self, sel0=(), parent=None):
        super().__init__(parent)
        self.data = {e[0]: list(e) for e in imgedit.norm_selective(sel0)}
        self._guard = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        self.b_head = QPushButton()
        self.b_head.setCheckable(True)
        self.b_head.setFlat(True)
        self.b_head.setStyleSheet("text-align: left; font-weight: bold")
        self.b_head.toggled.connect(self._fold)
        lay.addWidget(self.b_head)
        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel("Bereich:"))
        self.cb = QComboBox()
        for k in imgedit.SEL_KEYS:
            self.cb.addItem(imgedit.SEL_NAMES[k], k)
        row.addWidget(self.cb, 1)
        self.b_pick = QPushButton("⌖ Wählen")
        self.b_pick.setCheckable(True)
        self.b_pick.setToolTip("Im Bild „vorher“ klicken: feste Bereiche – der passende Bereich wird gewählt; eigener "
                               "Bereich – Farbton dieser Stelle wird die Mitte (Umschalt+Klick erweitert, Alt+Klick "
                               "verkleinert den Bereich)")
        self.b_pick.toggled.connect(self.pickToggled.emit)
        row.addWidget(self.b_pick)
        bl.addLayout(row)
        row2 = QHBoxLayout()
        self.cb_show = QCheckBox("Auswahl zeigen")
        self.cb_show.setToolTip("Im Bild „nachher“ den gewählten Bereich hervorheben (außerhalb grau)")
        self.cb_show.toggled.connect(lambda _on: self.changed.emit())
        row2.addWidget(self.cb_show)
        row2.addStretch(1)
        self.b_reset = QPushButton("Bereich zurücksetzen")
        self.b_reset.clicked.connect(self._reset_cur)
        row2.addWidget(self.b_reset)
        bl.addLayout(row2)
        # eigener Bereich
        self.custom = QWidget()
        cl = QGridLayout(self.custom)
        cl.setContentsMargins(0, 0, 0, 0)
        self.hue = HueBar()
        self.hue.changed.connect(self._hue_changed)
        hrow = QWidget()                                        # 355: ◀ Balken ▶
        hl = QHBoxLayout(hrow)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(2)
        self.b_hl, self.b_hr = QPushButton(), QPushButton()
        for b, sign, tip in ((self.b_hl, -1, "Bereich zu den Farben links verschieben (Farbton −1°)"),
                             (self.b_hr, 1, "Bereich zu den Farben rechts verschieben (Farbton +1°)")):
            b.setIcon(_side_arrow(self.palette().color(self.foregroundRole()), sign < 0))
            b.setFixedSize(20, 22)
            b.setAutoRepeat(True)
            b.setAutoRepeatDelay(350)
            b.setAutoRepeatInterval(60)
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip(tip + " – Umschalt: 10°, Gedrückthalten wiederholt schneller; auch ←/→ im Balken")
            b.clicked.connect(lambda _c=False, b=b, sign=sign: self._nudge(b, sign))
        def _col(b):                                            # Höhe = Farbstreifen des Balkens (oben 4 px, 20 px hoch)
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 3, 0, 0)
            v.addWidget(b)
            v.addStretch(1)
            return w
        hl.addWidget(_col(self.b_hl))
        hl.addWidget(self.hue, 1)
        hl.addWidget(_col(self.b_hr))
        cl.addWidget(hrow, 0, 0, 1, 6)
        self.sp_hc, self.sp_hin, self.sp_hout = QSpinBox(), QSpinBox(), QSpinBox()
        self.sp_hin_r, self.sp_hout_r = QSpinBox(), QSpinBox()            # 353: rechte Seite
        self.sp_minc, self.sp_llo, self.sp_lhi = QSpinBox(), QSpinBox(), QSpinBox()
        for sp, lo, hi, suf in ((self.sp_hc, 0, 359, "°"), (self.sp_hin, 0, 180, "°"), (self.sp_hout, 0, 180, "°"),
                                (self.sp_hin_r, 0, 180, "°"), (self.sp_hout_r, 0, 180, "°"),
                                (self.sp_minc, 0, 100, ""), (self.sp_llo, 0, 100, ""), (self.sp_lhi, 0, 100, "")):
            sp.setProperty("pfNeutral", {id(self.sp_hin): 15, id(self.sp_hout): 45, id(self.sp_hin_r): 15,
                                         id(self.sp_hout_r): 45, id(self.sp_minc): 10,
                                         id(self.sp_lhi): 100}.get(id(sp), 0))     # 351
            sp.setRange(lo, hi)
            sp.setSuffix(suf)
            sp.valueChanged.connect(self._custom_spins)
        self.sp_hc.setWrapping(True)
        def pair(a, b):                         # 353: links | rechts
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            for sp, pre, tip in ((a, "L ", "links der Mitte (Balken links)"), (b, "R ", "rechts der Mitte (Balken rechts)")):
                sp.setPrefix(pre)
                sp.setToolTip(tip)
                sp.setMinimumWidth(56)
                h.addWidget(sp, 1)
            return w
        cells = ((("Farbton:", self.sp_hc, "Mitte des Bereichs (Farbton in LCh)"),
                  ("Mind.-Sättigung:", self.sp_minc, "Buntheit (Chroma), unter der nichts erfasst wird – hält Grau und "
                                                     "fast neutrale Töne heraus")),
                 (("Voll:", pair(self.sp_hin, self.sp_hin_r), "Abstand von der Mitte, bis zu dem voll erfasst wird – links "
                                                              "und rechts getrennt (Umschalt beim Ziehen im Balken: beide "
                                                              "gleich)"),
                  ("Helligkeit ab:", self.sp_llo, "nur Pixel ab dieser Helligkeit (L*)")),
                 (("Übergang:", pair(self.sp_hout, self.sp_hout_r), "bis hierhin läuft die Wirkung weich aus – links und "
                                                                    "rechts getrennt"),
                  ("Helligkeit bis:", self.sp_lhi, "nur Pixel bis zu dieser Helligkeit (L*)")))
        for r, row_ in enumerate(cells):
            for c, (t, sp, tip) in enumerate(row_):
                lb = QLabel(t)
                lb.setToolTip(tip)
                sp.setMinimumWidth(64 if isinstance(sp, QSpinBox) else 120)
                cl.addWidget(lb, r + 1, 2 * c)
                cl.addWidget(sp, r + 1, 2 * c + 1)
        cl.setColumnStretch(1, 1)
        cl.setColumnStretch(3, 1)
        bl.addWidget(self.custom)
        # Regler
        mrow = QHBoxLayout()
        self.b_hsl, self.b_cmyk = QPushButton("Farbton/Sättigung"), QPushButton("CMYK")
        for b in (self.b_hsl, self.b_cmyk):
            b.setCheckable(True)
            b.setAutoExclusive(True)
            mrow.addWidget(b)
        self.b_hsl.setChecked(True)
        mrow.addStretch(1)
        bl.addLayout(mrow)
        self.stack = QStackedWidget()
        self.sl = {}
        pa, pb = QWidget(), QWidget()
        ga, gb = QGridLayout(pa), QGridLayout(pb)
        ga.setContentsMargins(0, 0, 0, 0)
        gb.setContentsMargins(0, 0, 0, 0)
        self.slw = {}
        crow = QHBoxLayout()                    # 350: Färben wie in Photoshop
        self.cb_col = QCheckBox("Färben")
        self.cb_col.setToolTip("Wie Photoshop „Farbton/Sättigung › Färben“: alle Pixel des Bereichs bekommen einen Farbton "
                               "(0–360°, Skala wie Photoshop: 0 Rot, 60 Gelb, 120 Grün, 240 Blau) mit der eingestellten "
                               "Sättigung; die Zeichnung (Helligkeit) bleibt. Mit „Alle Farben“ für das ganze Bild, z. B. "
                               "Sepia: Farbton 35, Sättigung 25")
        self.cb_col.toggled.connect(self._colorize)
        crow.addWidget(self.cb_col)
        self.sw_col = QLabel()
        self.sw_col.setFixedSize(34, 20)
        self.sw_col.setToolTip("gewählter Ton")
        crow.addWidget(self.sw_col)
        crow.addStretch(1)
        self.b_tone = QPushButton("⌖ Ton übernehmen")
        self.b_tone.setCheckable(True)
        self.b_tone.setToolTip("Im Bild „vorher“ oder „nachher“ klicken: Farbton und Sättigung dieser Stelle zum Färben "
                               "übernehmen")
        self.b_tone.toggled.connect(self.toneToggled.emit)
        crow.addWidget(self.b_tone)
        ga.addLayout(crow, 0, 0, 1, 3)
        for r, (k, name, lo, hi) in enumerate(((1, "Farbton", -180, 180), (2, "Sättigung", -100, 100),
                                                (3, "Helligkeit", -100, 100))):
            self._slider(ga, r + 1, k, name, lo, hi)
        for r, (k, name) in enumerate(((4, "Cyan"), (5, "Magenta"), (6, "Gelb"), (7, "Schwarz"))):
            self._slider(gb, r, k, name + " %", -100, 100)
        rr = QHBoxLayout()
        self.b_rel, self.b_abs = QPushButton("Relativ"), QPushButton("Absolut")
        self.b_rel.setToolTip("Relativ: Änderung im Verhältnis zum vorhandenen Anteil (+10 % bei 50 % Magenta → 55 %)")
        self.b_abs.setToolTip("Absolut: fester Zuschlag (+10 % bei 50 % Magenta → 60 %)")
        for b in (self.b_rel, self.b_abs):
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.toggled.connect(self._method)
            rr.addWidget(b)
        self.b_rel.setChecked(True)
        rr.addStretch(1)
        gb.addLayout(rr, 4, 0, 1, 3)
        self.stack.addWidget(pa)
        self.stack.addWidget(pb)
        self.b_hsl.toggled.connect(lambda on: self.stack.setCurrentIndex(0 if on else 1))
        bl.addWidget(self.stack)
        lay.addWidget(self.body)
        self.cb.currentIndexChanged.connect(lambda _i: self._load())
        self.b_head.setChecked(bool(self.data))
        self._fold(bool(self.data))
        self._load()

    def _slider(self, g, r, k, name, lo, hi):
        g.addWidget(QLabel(name + ":"), r, 0)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sl.valueChanged.connect(sp.setValue)
        sp.valueChanged.connect(sl.setValue)
        sp.valueChanged.connect(lambda v, kk=k: self._set(kk, v))
        g.addWidget(sl, r, 1)
        g.addWidget(sp, r, 2)
        g.setColumnStretch(1, 1)
        self.sl[k] = sp
        if hasattr(self, "slw"):
            self.slw[k] = sl

    def key(self):
        return self.cb.currentData() or "red"

    def entry(self):
        k = self.key()
        return imgedit.sel_entry(k, self.data[k][1:]) if k in self.data else imgedit.sel_entry(k)

    def _cur(self):
        k = self.key()
        if k not in self.data:
            self.data[k] = list(imgedit.sel_entry(k))
        return self.data[k]

    def _fold(self, on):
        self.body.setVisible(bool(on))
        self._head_text()

    def _head_text(self):
        n = len(self.values())
        self.b_head.setText(("▾ " if self.b_head.isChecked() else "▸ ") + "Selektive Farbe"
                            + (f"  ({n} Bereich{'e' if n != 1 else ''} aktiv)" if n else ""))
        for i in range(self.cb.count()):
            k = self.cb.itemData(i)
            act = k in self.data and imgedit.sel_active(imgedit.sel_entry(k, self.data[k][1:]))
            self.cb.setItemText(i, ("• " if act else "") + imgedit.SEL_NAMES[k])

    def _load(self):
        self._guard = True
        try:
            e = self.entry()
            col = bool(e[15])
            self._ranges(col)
            for k, sp in self.sl.items():
                sp.setValue(int(round(e[{1: 16, 2: 17}.get(k, k) if col else k])))
            self.cb_col.setChecked(col)
            self.sw_col.setVisible(col)
            self.b_tone.setVisible(col)
            self._swatch(e)
            (self.b_rel if e[8] else self.b_abs).setChecked(True)
            custom = e[0] in imgedit.SEL_CUSTOM
            self.custom.setVisible(custom)
            self.sp_hc.setValue(int(round(e[9])) % 360)
            self.sp_hin.setValue(int(round(e[10])))
            self.sp_hout.setValue(int(round(e[11])))
            self.sp_hin_r.setValue(int(round(e[18])))
            self.sp_hout_r.setValue(int(round(e[19])))
            self.sp_minc.setValue(int(round(e[12])))
            self.sp_llo.setValue(int(round(e[13])))
            self.sp_lhi.setValue(int(round(e[14])))
            self.hue.set_range(e[9], e[10], e[11], e[18], e[19])
        finally:
            self._guard = False

    def _set(self, k, v):
        if self._guard:
            return
        c = self._cur()
        if c[15] and k in (1, 2):               # Färben: Farbton/Sättigung absolut
            k = {1: 16, 2: 17}[k]
        c[k] = float(v)
        self._swatch(c)
        self._emit()

    def _ranges(self, col):
        self.sl[2].setProperty("pfNeutral", 25 if col else 0)     # 351: Färben – Sättigung 25 wie Photoshop
        for k, (lo, hi) in ({1: (0, 359), 2: (0, 100)} if col else {1: (-180, 180), 2: (-100, 100)}).items():
            self.sl[k].setRange(lo, hi)
            if k in self.slw:
                self.slw[k].setRange(lo, hi)
        self.sl[1].setWrapping(bool(col))
        self.sl[1].setSuffix("°")

    def _swatch(self, e):
        if not e[15]:
            return
        r, g, b = imgedit.ps_hue_rgb(e[16])
        t = e[17] / 100.0
        rgb = [int(round(255 * (0.5 + (x - 0.5) * t))) for x in (r, g, b)]
        self.sw_col.setStyleSheet(f"background: rgb({rgb[0]}, {rgb[1]}, {rgb[2]}); border: 1px solid #888; "
                                  "border-radius: 4px;")

    def _colorize(self, on):
        if self._guard:
            return
        self._cur()[15] = bool(on)
        if not on:
            self.b_tone.setChecked(False)
        self._load()
        self._emit()

    def picked_tone(self, probe):
        """350: Pipette „Ton übernehmen“ – Farbton (Photoshop-Skala) und Sättigung der Stelle zum Färben."""
        if probe is None:
            return "Färben nur bei RGB- und CMYK-Bildern"
        c = self._cur()
        c[15] = True
        c[16] = imgedit.lch_to_ps_hue(probe["h"])
        f = imgedit.COLORIZE_C * max(0.15, 1.0 - abs(probe["L"] / 50.0 - 1.0))
        c[17] = float(round(min(100.0, probe["C"] / f)))
        self._load()
        self._emit()
        return f"Färben: Farbton {c[16]:.0f}°, Sättigung {c[17]:.0f}"

    def _method(self, _on):
        if self._guard:
            return
        self._cur()[8] = self.b_rel.isChecked()
        self._emit()

    def _nudge(self, b, sign):
        """355: Klick/Wiederholung auf ◀/▶ – 1°, nach 10 Wiederholungen 2°, nach 25 5°; Umschalt 10°."""
        n = getattr(b, "_pf_rep", 0) if b.isDown() else 0     # isDown nur während der Wiederholung
        b._pf_rep = n + 1
        if QApplication.keyboardModifiers() & Qt.ShiftModifier:
            step = 10.0
        else:
            step = 5.0 if n >= 25 else 2.0 if n >= 10 else 1.0
        self.hue.shift(sign * step)

    def _hue_changed(self):
        if self._guard:
            return
        c = self._cur()
        c[9], c[10], c[11] = self.hue.hc, self.hue.hin, self.hue.hout
        c[18], c[19] = self.hue.hin_r, self.hue.hout_r
        self._guard = True
        try:
            self.sp_hc.setValue(int(round(c[9])) % 360)
            self.sp_hin.setValue(int(round(c[10])))
            self.sp_hout.setValue(int(round(c[11])))
            self.sp_hin_r.setValue(int(round(c[18])))
            self.sp_hout_r.setValue(int(round(c[19])))
        finally:
            self._guard = False
        self._emit()

    def _custom_spins(self, _v):
        if self._guard:
            return
        c = self._cur()
        c[9], c[10] = float(self.sp_hc.value()), float(self.sp_hin.value())
        c[11] = float(max(self.sp_hout.value(), self.sp_hin.value()))
        c[18] = float(self.sp_hin_r.value())
        c[19] = float(max(self.sp_hout_r.value(), self.sp_hin_r.value()))
        c[12] = float(self.sp_minc.value())
        c[13], c[14] = float(self.sp_llo.value()), float(max(self.sp_lhi.value(), self.sp_llo.value()))
        self._guard = True                      # 352: nachgezogene Werte auch in den Feldern zeigen
        try:
            if self.sp_hout.value() != int(round(c[11])):
                self.sp_hout.setValue(int(round(c[11])))
            if self.sp_hout_r.value() != int(round(c[19])):
                self.sp_hout_r.setValue(int(round(c[19])))
            if self.sp_lhi.value() != int(round(c[14])):
                self.sp_lhi.setValue(int(round(c[14])))
        finally:
            self._guard = False
        self.hue.set_range(c[9], c[10], c[11], c[18], c[19])
        self._emit()

    def _emit(self):
        self._head_text()
        self.changed.emit()

    def _reset_cur(self):
        self.data.pop(self.key(), None)
        self._load()
        self._emit()

    def reset(self):
        self.data = {}
        self._load()
        self._emit()

    def values(self):
        return imgedit.norm_selective(tuple(tuple(v) for v in self.data.values()))

    def picked(self, probe, mods):
        """Pipette „Bereich wählen“ mit dem Ergebnis von imgedit.sel_probe."""
        if probe is None:
            return "Selektive Farbe nur bei RGB- und CMYK-Bildern"
        k = self.key()
        if k in imgedit.SEL_CUSTOM:
            c = self._cur()
            h = probe["h"]
            if mods & (Qt.ShiftModifier | Qt.AltModifier):
                ds = (h - c[9] + 180.0) % 360.0 - 180.0
                d = abs(ds)
                ii, io = (18, 19) if ds >= 0 else (10, 11)     # 353: nur die Seite der angeklickten Farbe
                if mods & Qt.ShiftModifier:
                    c[ii] = min(180.0, max(c[ii], d + 3.0))
                else:
                    c[ii] = max(0.0, min(c[ii], d - 3.0))
                c[io] = min(180.0, max(c[io], c[ii] + 10.0))
            else:
                c[9], c[10], c[11], c[18], c[19] = h, 12.0, 35.0, 12.0, 35.0
                c[12] = float(round(max(3.0, min(probe["C"] * 0.5, 30.0))))
            self._load()
            self._emit()
            return (f"Eigener Bereich: Farbton {c[9]:.0f}°, voll links {c[10]:.0f}° / rechts {c[18]:.0f}° "
                    f"(Übergang {c[11]:.0f}° / {c[19]:.0f}°)")
        fx = probe["fixed"]
        best = max(fx, key=fx.get)
        self.cb.setCurrentIndex(self.cb.findData(best))
        return f"Bereich „{imgedit.SEL_NAMES[best]}“ gewählt"


class AdjustDialog(QDialog):
    """Helligkeit / Kontrast / Sättigung, Tonwertkorrektur und Gradationskurve je Kanal, Pipetten (seit 1.9.7).
    preview(Eintrag, Werte) → (vorher RGB, nachher RGB, Hinweis); prep(Eintrag) liefert e["small"], e["sinfo"],
    e["inv"], e["prof"] (verkleinertes Ausgangsbild) für Histogramm und Pipette."""

    def __init__(self, items, init, preview, has_cmyk=False, profile_text="", parent=None, prep=None, crop=None,
                 mask=None, settings=None, hi=None):
        super().__init__(parent)
        self.setWindowTitle("Bild bearbeiten")
        self.items, self.preview_fn, self.prep = items, preview, prep
        self.hi_fn = hi                    # (Eintrag, Werte) → (vorher, nachher) in höherer Auflösung für die Lupe
        self.crop_fn, self.mask_fn, self.settings = crop, mask, settings
        v0 = imgedit.norm_vals(init or (0, 0, 0))
        self.gstrokes = {}                 # Eintrag-Nr. → Pinselstriche der Körnung
        self.rstrokes = {}                 # Eintrag-Nr. → Striche der Retusche (normiert auf das ganze Bild, 137)
        self.rredo = {}                    # Eintrag-Nr. → zurückgenommene Striche (Strg+Y, 338)
        self._gcenter = {}                 # Eintrag-Nr. → Mitte des Druckgrößen-Ausschnitts (normiert)
        self.tone = {k: list(sp) for k, sp in imgedit.tone_dict(v0).items()}
        self._pick = None
        self._guard = False
        lay = QVBoxLayout(self)
        t = QLabel("Helligkeit, Kontrast, Sättigung, Tonwertkorrektur, Gradationskurve, Körnung und Retusche der "
                   "markierten Bilder. Gerechnet wird immer vom Bild vor der ersten Bearbeitung – die Werte lassen sich "
                   "jederzeit neu einstellen (Rechtsklick › „Bild bearbeiten …“), „Alles zurücksetzen“ stellt das "
                   "Original wieder her. Profil und Transparenz bleiben; Strg+Z nimmt es zurück.")
        t.setWordWrap(True)
        lay.addWidget(t)
        if has_cmyk:
            w = QLabel("CMYK-Bilder: „Gesamt“, Helligkeit, Kontrast und Sättigung rechnen über Lab"
                       + (f" ({profile_text})" if profile_text else "") + " – dabei entsteht der Schwarzaufbau neu "
                       "(reines Schwarz kann vierfarbig werden). Einzelkanäle C/M/Y/K wirken direkt auf den Kanal, der "
                       "Schwarzaufbau bleibt. Werte als Helligkeit: 0 = voller Farbauftrag, 255 = Papier.")
            w.setWordWrap(True)
            w.setObjectName("muted")
            lay.addWidget(w)
        self.cb_item = _item_combo(items)
        lay.addWidget(self.cb_item)
        body = QHBoxLayout()
        self.tabs = QTabWidget()
        page1 = QWidget()
        left = QVBoxLayout(page1)
        left.setContentsMargins(6, 6, 6, 6)
        g = QGridLayout()
        self.sl, self.sp = [], []
        for r, name in enumerate(("Helligkeit", "Kontrast", "Sättigung")):
            g.addWidget(QLabel(name + ":"), r, 0)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(-100, 100)
            sp = QSpinBox()
            sp.setRange(-100, 100)
            v = int(round(float(v0[r])))
            sl.setValue(v)
            sp.setValue(v)
            sl.valueChanged.connect(sp.setValue)
            sp.valueChanged.connect(sl.setValue)
            sp.valueChanged.connect(lambda _v: self._kick())
            g.addWidget(sl, r, 1)
            g.addWidget(sp, r, 2)
            self.sl.append(sl)
            self.sp.append(sp)
        g.setColumnStretch(1, 1)
        left.addLayout(g)
        head = QHBoxLayout()
        lt = QLabel("Tonwertkorrektur")
        lt.setStyleSheet("font-weight: bold")
        head.addWidget(lt)
        head.addStretch(1)
        head.addWidget(QLabel("Kanal:"))
        self.cb_chan = QComboBox()
        head.addWidget(self.cb_chan)
        left.addLayout(head)
        self.levels = LevelsWidget()
        left.addWidget(self.levels)
        lg = QGridLayout()
        self.sp_ib, self.sp_g, self.sp_iw = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        self.sp_ob, self.sp_ow = QDoubleSpinBox(), QDoubleSpinBox()
        for sp, lo, hi, dec in ((self.sp_ib, 0, 254, 0), (self.sp_iw, 1, 255, 0), (self.sp_g, 0.1, 9.99, 2),
                                (self.sp_ob, 0, 255, 0), (self.sp_ow, 0, 255, 0)):
            sp.setRange(lo, hi)
            sp.setDecimals(dec)
            sp.setSingleStep(0.05 if dec else 1)
            sp.valueChanged.connect(self._spins_changed)
        lg.addWidget(QLabel("Eingabe:"), 0, 0)
        lg.addWidget(self.sp_ib, 0, 1)
        lg.addWidget(self.sp_g, 0, 2)
        lg.addWidget(self.sp_iw, 0, 3)
        lg.addWidget(QLabel("Ausgabe:"), 1, 0)
        lg.addWidget(self.sp_ob, 1, 1)
        lg.addWidget(self.sp_ow, 1, 3)
        left.addLayout(lg)
        prow = QHBoxLayout()
        self.b_auto = QPushButton("Auto")
        self.b_auto.setToolTip("Schwarz- und Weißpunkt des Kanals so setzen, dass je 0,1 % der Pixel abgeschnitten werden")
        self.b_auto.clicked.connect(self._auto)
        prow.addWidget(self.b_auto)
        self.b_pick = {}
        for kind, text, tip in (("black", "Schwarz", "Schwarzpunkt: im Bild „vorher“ auf die dunkelste Stelle klicken"),
                                ("gray", "Grau", "Graupunkt: auf eine Stelle klicken, die neutral grau sein soll"),
                                ("white", "Weiß", "Weißpunkt: auf die hellste Stelle klicken, die Papierweiß werden soll")):
            b = QPushButton("⌖ " + text)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.toggled.connect(lambda on, k=kind: self._set_pick(k if on else None))
            prow.addWidget(b)
            self.b_pick[kind] = b
        prow.addStretch(1)
        self.b_chan_reset = QPushButton("Kanal zurücksetzen")
        self.b_chan_reset.clicked.connect(self._reset_channel)
        prow.addWidget(self.b_chan_reset)
        left.addLayout(prow)
        lc = QLabel("Gradationskurve (Klick fügt Punkt ein, Doppel-/Rechtsklick entfernt)")
        lc.setStyleSheet("font-weight: bold")
        left.addWidget(lc)
        self.curve = CurveWidget()
        left.addWidget(self.curve, 1)
        self.selsec = SelectiveSection(v0[6])                 # 346: selektive Farbkorrektur (aufklappbar)
        self.selsec.changed.connect(self._kick)
        self.selsec.pickToggled.connect(lambda on: self._set_pick("sel" if on else None))
        self.selsec.toneToggled.connect(lambda on: self._set_pick("tone" if on else None))
        left.addWidget(self.selsec)
        from PySide6.QtWidgets import QScrollArea
        sc1 = QScrollArea()
        sc1.setWidgetResizable(True)
        sc1.setFrameShape(QFrame.NoFrame)
        sc1.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc1.setWidget(page1)
        self.tabs.addTab(sc1, "Farbe und Tonwert")
        self.tabs.addTab(self._grain_page(v0[4]), "Körnung")
        self.tabs.addTab(self._retouch_page(), "Retusche")
        body.addWidget(self.tabs, 2)
        self.stack = QStackedWidget()
        pimg = QWidget()
        imgs = QVBoxLayout(pimg)
        imgs.setContentsMargins(0, 0, 0, 0)
        self.im_before, self.im_after = ClickImage(), ClickImage()
        for cap, lab in (("vorher – mit gewählter Pipette hier klicken", self.im_before), ("nachher", self.im_after)):
            c = QLabel(cap)
            c.setAlignment(Qt.AlignCenter)
            imgs.addWidget(c)
            imgs.addWidget(lab, 1)
        self.im_before.clicked.connect(self._picked)
        self.im_after.clicked.connect(self._picked)
        self.stack.addWidget(pimg)
        self.stack.addWidget(self._grain_view())
        self.clone = CloneCanvas()
        self.clone.strokeAdded.connect(self._retouch_added)
        self.clone.sourceChanged.connect(self._retouch_info)
        self.clone.zoomChanged.connect(self._retouch_zoom_lbl)
        self.clone.regionWanted.connect(self._retouch_region)
        self.clone.overlay = bool(self.cb_roverlay.isChecked())
        self.stack.addWidget(self.clone)
        self._retouch_brush()
        rcol = QVBoxLayout()
        lrow = QHBoxLayout()                # Lupe (132)
        self.cb_loupe = QCheckBox("Lupe am Mauszeiger")
        self.cb_loupe.setChecked(bool(getattr(settings, "adjust_loupe", True)))
        self.cb_loupe.setToolTip("Über den Vorschaubildern zeigt eine Lupe die Stelle vergrößert – im Bild „vorher“ und "
                                 "„nachher“ an derselben Stelle. Umschalt gedrückt halten schaltet sie vorübergehend um.")
        lrow.addWidget(self.cb_loupe)
        lrow.addWidget(QLabel("Vergrößerung:"))
        self.cb_lzoom = QComboBox()
        for z in (2, 3, 4, 6, 8):
            self.cb_lzoom.addItem(f"{z}×", float(z))
        self.cb_lzoom.setCurrentIndex(max(0, self.cb_lzoom.findData(float(getattr(settings, "adjust_loupe_zoom", 4.0)
                                                                              or 4.0))))
        lrow.addWidget(self.cb_lzoom)
        lrow.addStretch(1)
        rcol.addLayout(lrow)
        rcol.addWidget(self.stack, 1)
        body.addLayout(rcol, 3)
        self._loupe_imgs = (self.im_before, self.im_after, self.g_before, self.g_after)
        for a, b in ((self.im_before, self.im_after), (self.g_before, self.g_after)):
            a.hovered.connect(b.set_partner)
            b.hovered.connect(a.set_partner)
        self.cb_loupe.toggled.connect(lambda _on: self._loupe_changed())
        self.cb_lzoom.currentIndexChanged.connect(lambda _i: self._loupe_changed())
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addLayout(body, 1)
        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("muted")
        lay.addWidget(self.lbl_note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset)
        bb.button(QDialogButtonBox.Ok).setText("Anwenden")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.button(QDialogButtonBox.Reset).setText("Alles zurücksetzen")
        bb.button(QDialogButtonBox.Reset).clicked.connect(self._reset)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._preview)
        self.levels.changed.connect(self._levels_changed)
        self.curve.changed.connect(self._curve_changed)
        self.cb_chan.currentIndexChanged.connect(lambda _i: self._load_channel())
        self.cb_item.currentIndexChanged.connect(lambda _i: self._item_changed())
        self._gtimer = QTimer(self)
        self._gtimer.setSingleShot(True)
        self._gtimer.setInterval(250)
        self._gtimer.timeout.connect(self._grain_preview)
        self._htimer = QTimer(self)
        self._htimer.setSingleShot(True)
        self._htimer.setInterval(450)
        self._htimer.timeout.connect(self._hi_preview)
        self._rtimer = QTimer(self)
        self._rtimer.setSingleShot(True)
        self._rtimer.setInterval(60)
        self._rtimer.timeout.connect(self._retouch_preview)
        self._loupe_changed()
        self.resize(1120, 800)
        g = str(getattr(settings, "adjust_geom", "") or "") if settings is not None else ""
        if g:                                       # 351: Größe/Lage vom letzten Mal
            try:
                from PySide6.QtCore import QByteArray
                self.restoreGeometry(QByteArray.fromBase64(g.encode("ascii")))
            except Exception:
                pass
        for sp, n in ((self.sp_iw, 255.0), (self.sp_g, 1.0), (self.sp_ow, 255.0), (self.sp_gamt, imgedit.GRAIN_DEFAULT[0]),
                      (self.sp_gmm, imgedit.GRAIN_DEFAULT[1]), (self.sp_gview, 0.5), (self.sp_gscr, 0.5),
                      (self.sp_rsize, 3.0), (self.sp_rhard, 60), (self.sp_rop, 100)):
            sp.setProperty("pfNeutral", n)          # 351: Doppelklick = Neutralwert
        self._item_changed()

    # ---- Kanäle ------------------------------------------------------------
    def _entry(self):
        e = self.items[self.cb_item.currentData() or 0] if self.items else None
        if e is not None and self.prep is not None:
            e = self.prep(e)
        return e

    def _item_changed(self):
        if getattr(self, "clone", None) is not None:
            self.clone.reset_source()
            if self.tabs.currentIndex() == 2:
                self._retouch_info()
                self._rtimer.start()
        e = self._entry()
        self.cb_chan.blockSignals(True)
        key = self.cb_chan.currentData()
        self.cb_chan.clear()
        if e is not None and "small" in e:
            for k, name in imgedit.channel_names(e["sinfo"], e["small"].shape[2]):
                self.cb_chan.addItem(name, k)
        else:
            self.cb_chan.addItem("Gesamt", imgedit.ALL)
        i = self.cb_chan.findData(key) if key is not None else 0
        self.cb_chan.setCurrentIndex(max(0, i))
        self.cb_chan.blockSignals(False)
        fam = e["sinfo"].family if e is not None and "sinfo" in e else ""
        self.b_pick["gray"].setEnabled(fam in ("rgb", "cmyk"))
        self._load_channel()
        self._grain_item()
        self._kick()

    def _key(self):
        k = self.cb_chan.currentData()
        return imgedit.ALL if k is None else k

    def _spec(self):
        return list(self.tone.get(self._key(), imgedit.TONE_NEUTRAL))

    def _hist(self):
        e = self._entry()
        if e is None or "small" not in e:
            return None
        hk = ("hist", self._key())
        if hk not in e:
            try:
                e[hk] = imgedit.histogram(e["small"], e["sinfo"], self._key(), e["inv"], e["prof"])
            except Exception:
                e[hk] = None
        return e[hk]

    def _load_channel(self):
        sp = imgedit._norm_spec(self._spec())
        h = self._hist()
        self._guard = True
        try:
            self.levels.set_data(h, sp)
            self.curve.set_data(h, sp[5])
            for w, v in zip((self.sp_ib, self.sp_iw, self.sp_g, self.sp_ob, self.sp_ow), sp[:5]):
                w.setValue(v)
        finally:
            self._guard = False

    def _store(self, spec):
        self.tone[self._key()] = list(spec)
        self._kick()

    def _levels_changed(self):
        sp = self._spec()
        sp[:5] = self.levels.spec[:5]
        self._guard = True
        try:
            for w, v in zip((self.sp_ib, self.sp_iw, self.sp_g, self.sp_ob, self.sp_ow), sp[:5]):
                w.setValue(v)
        finally:
            self._guard = False
        self._store(sp)

    def _spins_changed(self, _v=None):
        if self._guard:
            return
        sp = self._spec()
        sp[:5] = [self.sp_ib.value(), self.sp_iw.value(), self.sp_g.value(), self.sp_ob.value(), self.sp_ow.value()]
        sp = list(imgedit._norm_spec(sp))
        self.levels.set_data(self.levels.hist, sp)
        self._store(sp)

    def _curve_changed(self):
        sp = self._spec()
        sp[5] = self.curve.points()
        self._store(sp)

    def _reset_channel(self):
        self.tone.pop(self._key(), None)
        self._load_channel()
        self._kick()

    def _auto(self):
        h = self._hist()
        if h is None:
            return
        lo, hi = imgedit.auto_levels(h)
        sp = self._spec()
        sp[0], sp[1] = lo, hi
        self._store(sp)
        self._load_channel()

    # ---- Pipetten ------------------------------------------------------------
    def _set_pick(self, kind):
        self._pick = kind
        for k, b in list(self.b_pick.items()) + [("sel", self.selsec.b_pick), ("tone", self.selsec.b_tone)]:
            if k != kind and b.isChecked():
                b.blockSignals(True)
                b.setChecked(False)
                b.blockSignals(False)
        for im in (self.im_before, self.im_after):
            im.pick_cursor = kind is not None
            im.setCursor(Qt.CrossCursor) if kind else im.unsetCursor()

    def _picked(self, x, y):
        if not self._pick:
            return
        e = self._entry()
        if e is None or "small" not in e:
            return
        if self._pick == "tone":                      # 350: Ton übernehmen (Färben)
            try:
                aft = getattr(self, "_after_rgb", None)
                if self.sender() is self.im_after and aft is not None and aft.shape[:2] == e["small"].shape[:2]:
                    # 352: auch im Bild „nachher“ (angezeigte RGB-Farbe, ohne „Auswahl zeigen“)
                    probe = imgedit.sel_probe(aft[..., :3], _RGB_INFO, x, y)
                else:
                    probe = imgedit.sel_probe(e["small"], e["sinfo"], x, y, e["inv"], e["prof"])
                self._pick_msg = self.selsec.picked_tone(probe)
            except Exception as ex:
                self._pick_msg = f"⚠ {ex}"
            self.selsec.b_tone.setChecked(False)
            self._kick()
            return
        if self._pick == "sel":                       # 346: Bereich wählen
            mods = QApplication.keyboardModifiers()
            try:
                probe = imgedit.sel_probe(e["small"], e["sinfo"], x, y, e["inv"], e["prof"])
                self._pick_msg = self.selsec.picked(probe, mods)
            except Exception as ex:
                self._pick_msg = f"⚠ {ex}"
            if not (mods & (Qt.ShiftModifier | Qt.AltModifier)):
                self.selsec.b_pick.setChecked(False)
            self._kick()
            return
        try:
            tone, msg = imgedit.pipette(e["small"], e["sinfo"], x, y, self._pick,
                                        {k: tuple(v) for k, v in self.tone.items()}, e["inv"], e["prof"])
        except Exception as ex:
            msg, tone = f"⚠ {ex}", None
        if tone is not None:
            self.tone = {k: list(v) for k, v in tone.items()}
        self.b_pick[self._pick].setChecked(False)
        self._load_channel()
        self._kick()
        self._pick_msg = msg

    # ---- Vorschau ------------------------------------------------------------
    def _reset(self):
        for sp in self.sp:
            sp.setValue(0)
        self.tone = {}
        self.gb_grain.setChecked(False)
        self.gstrokes = {k: () for k in range(len(self.items))}
        self.rstrokes = {k: () for k in range(len(self.items))}
        self.rredo = {}
        self.selsec.reset()
        self.clone.reset_source()
        self._load_channel()
        self._kick()
        self._retouch_info()
        if self.tabs.currentIndex() == 2:
            self._rtimer.start()

    def _kick(self):
        self._timer.start()

    def _preview(self):
        e = self._entry()
        if e is None:
            return
        vals = self.values()
        try:
            before, after, note = self.preview_fn(e, vals)
        except Exception as ex:
            self.lbl_note.setText(f"⚠ {ex}")
            return
        self._after_rgb = after                         # 352: für „Ton übernehmen“ im Bild „nachher“
        ov = self._sel_overlap_note(e, vals)
        if ov:
            note = (note + " · " if note else "") + ov
        if self.selsec.cb_show.isChecked() and not self.selsec.body.isHidden():
            only = imgedit.norm_vals(tuple(vals[:6]) + ((self.selsec.entry(),),))
            if only[6] != vals[6]:                      # 352: nur die Wirkung des gewählten Bereichs zeigen
                try:
                    after = self.preview_fn(e, only)[1]
                except Exception:
                    pass
            after = self._sel_overlay(e, after)        # 346: Auswahl zeigen
        self.im_before.set_image(pixmap(before))
        self.im_after.set_image(pixmap(after))
        if self.hi_fn is not None and self.cb_loupe.isChecked():
            self._htimer.start()             # Lupenbild in höherer Auflösung nachreichen
        msg = getattr(self, "_pick_msg", "")
        self._pick_msg = ""
        gr = "Körnung nur in der Ansicht „Druckgröße 1:1“ (Reiter „Körnung“)" if self.gb_grain.isChecked() else ""
        self.lbl_note.setText(" · ".join(x for x in (msg, note or "Vorschau ohne Farbmanagement des Monitors", gr)
                                         if x))
        if self.tabs.currentIndex() == 1:
            self._gtimer.start()
        elif self.tabs.currentIndex() == 2:
            self._rtimer.start()

    def _sel_overlap_note(self, e, vals):
        """352: Hinweis, wenn aktive Bereiche dieselben Pixel stark erfassen."""
        if len(vals[6]) < 2 or "small" not in e:
            return ""
        try:
            pairs = imgedit.sel_overlaps(imgedit.unit_values(e["small"], e["inv"]), e["sinfo"], vals[6], e["prof"])
        except Exception:
            return ""
        if not pairs:
            return ""
        return ("Bereiche überlappen: " + ", ".join(f"{a} + {b}" for a, b in pairs[:3])
                + (" …" if len(pairs) > 3 else "") + " – Farbton/Sättigung/Helligkeit dort gemittelt, C/M/Y/K addiert")

    def _sel_overlay(self, e, after):
        """Gewählten Bereich hervorheben: außerhalb grau, im Bereich das Bild „nachher“."""
        import numpy as np
        try:
            w = imgedit.selective_weight(imgedit.unit_values(e["small"], e["inv"]), e["sinfo"], self.selsec.entry(),
                                         e["prof"])
        except Exception:
            return after
        if w is None or w.shape[:2] != after.shape[:2]:
            return after
        a = after[..., :3].astype(np.float32)
        g = np.full_like(a, 128.0)
        return np.clip(a * w[..., None] + g * (1.0 - w[..., None]), 0, 255).astype(np.uint8)

    def _loupe_changed(self):
        on, z = self.cb_loupe.isChecked(), float(self.cb_lzoom.currentData() or 4.0)
        for im in self._loupe_imgs + (self.clone,):
            im.loupe, im.loupe_zoom = on, z
            im.update()
        if on and self.hi_fn is not None:
            self._htimer.start()

    def _hi_preview(self):
        e = self._entry()
        if e is None or self.hi_fn is None:
            return
        try:
            bh, ah = self.hi_fn(e, self.values())
        except Exception:
            return
        self.im_before.set_hi(pixmap(bh))
        self.im_after.set_hi(pixmap(ah))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Shift:
            for im in self._loupe_imgs + (self.clone,):
                im.update()
        if self.tabs.currentIndex() == 2 and e.modifiers() & Qt.ControlModifier and e.key() in (Qt.Key_Z, Qt.Key_Y):
            if e.key() == Qt.Key_Y or e.modifiers() & Qt.ShiftModifier:
                self._retouch_redo()
            else:
                self._retouch_undo()
            return
        if self.tabs.currentIndex() == 2 and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier) and \
                e.key() in (Qt.Key_S, Qt.Key_E):
            (self.rb_rstamp if e.key() == Qt.Key_S else self.rb_rerase).setChecked(True)
            return
        if self.tabs.currentIndex() == 2 and e.key() in (Qt.Key_BracketLeft, Qt.Key_BracketRight, Qt.Key_Minus,
                                                          Qt.Key_Plus):
            f = 1.0 / 1.25 if e.key() in (Qt.Key_BracketLeft, Qt.Key_Minus) else 1.25
            self.sp_rsize.setValue(self.sp_rsize.value() * f)
            return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Shift:
            for im in self._loupe_imgs + (self.clone,):
                im.update()
        super().keyReleaseEvent(e)

    def values(self):
        return self.values_for(self.cb_item.currentData() or 0)

    def values_for(self, k):
        """Anpassungswerte für Eintrag k (Körnung je Bild: Korngröße in Pixeln nach seiner Auflösung, eigene
        Pinselstriche, Original vor dem Hochrechnen)."""
        tone = tuple((kk,) + tuple(v) for kk, v in self.tone.items())
        return imgedit.norm_vals(tuple(int(sp.value()) for sp in self.sp) + (tone, self._grain_for(k),
                                                                             self._rstrokes_of(k),
                                                                             self.selsec.values()))

    # ---- Körnung (Punkt 115, seit 1.9.8) ----------------------------------------------------------------------
    def _grain_page(self, g0):
        st = self.settings
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        t = QLabel("Feines Korn gegen den „Wachs“-Eindruck nach dem KI-Hochrechnen (Haut, Himmel, Verläufe). Nur auf der "
                   "Helligkeit, am stärksten in den Mitteltönen; Kanten, Haare und Text bleiben bei „nur glatte Flächen“ "
                   "frei. Beurteilen in der Ansicht „Druckgröße 1:1“ rechts – am besten mit einem Probedruck prüfen.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.gb_grain = QGroupBox("Körnung hinzufügen")
        self.gb_grain.setCheckable(True)
        self.gb_grain.setChecked(bool(g0))
        gl = QGridLayout(self.gb_grain)
        gl.addWidget(QLabel("Stärke:"), 0, 0)
        self.sp_gamt = QDoubleSpinBox()
        self.sp_gamt.setRange(0.0, 20.0)
        self.sp_gamt.setDecimals(1)
        self.sp_gamt.setSingleStep(0.5)
        self.sp_gamt.setSuffix(" %")
        self.sp_gamt.setValue(float(g0[0]) if g0 else float(getattr(st, "grain_amt", 2.5)))
        gl.addWidget(self.sp_gamt, 0, 1)
        gl.addWidget(QLabel("Korngröße:"), 1, 0)
        self.sp_gmm = QDoubleSpinBox()
        self.sp_gmm.setRange(0.05, 3.0)
        self.sp_gmm.setDecimals(2)
        self.sp_gmm.setSingleStep(0.05)
        self.sp_gmm.setSuffix(" mm")
        self.sp_gmm.setToolTip("Größe des Korns im Druck (über die effektive Auflösung des Bildes in Pixel umgerechnet)")
        self.sp_gmm.setValue(float(g0[1]) if g0 else float(getattr(st, "grain_mm", 0.35)))
        gl.addWidget(self.sp_gmm, 1, 1)
        self.lbl_gpx = QLabel("")
        self.lbl_gpx.setObjectName("muted")
        gl.addWidget(self.lbl_gpx, 1, 2)
        gl.addWidget(QLabel("Struktur des Originals:"), 2, 0)
        self.sp_gst = QSpinBox()
        self.sp_gst.setRange(0, 100)
        self.sp_gst.setSuffix(" %")
        self.sp_gst.setValue(int(g0[3]) if g0 else int(getattr(st, "grain_struct", 0)))
        self.sp_gst.setToolTip("Feine Struktur des Bildes vor dem Hochrechnen (klassisch vergrößert) zurückmischen – bringt "
                               "echte Poren zurück, bei stark komprimierten JPEGs aber auch deren Blöcke")
        gl.addWidget(self.sp_gst, 2, 1)
        self.lbl_gst = QLabel("")
        self.lbl_gst.setObjectName("muted")
        self.lbl_gst.setWordWrap(True)
        gl.addWidget(self.lbl_gst, 2, 2)
        self.cb_gauto = QCheckBox("Nur glatte Flächen (Haut, Himmel, Verläufe)")
        self.cb_gauto.setChecked(bool(g0[4]) if g0 else bool(getattr(st, "grain_auto", True)))
        gl.addWidget(self.cb_gauto, 3, 0, 1, 3)
        row = QHBoxLayout()
        self.b_gmask = QPushButton("Wirkungsbereich bearbeiten …")
        self.b_gmask.setToolTip("Pinsel „Korn hier“ / „hier nicht“")
        self.b_gmask.clicked.connect(self._grain_mask)
        row.addWidget(self.b_gmask)
        self.lbl_gmask = QLabel("")
        self.lbl_gmask.setObjectName("muted")
        row.addWidget(self.lbl_gmask, 1)
        gl.addLayout(row, 4, 0, 1, 3)
        row = QHBoxLayout()
        b_seed = QPushButton("Neues Korn")
        b_seed.setToolTip("Anderes Zufallsmuster mit denselben Einstellungen")
        b_seed.clicked.connect(self._new_seed)
        row.addWidget(b_seed)
        row.addStretch(1)
        gl.addLayout(row, 5, 0, 1, 3)
        gl.setColumnStretch(2, 1)
        self._gseed = int(g0[5]) if g0 else 1
        lay.addWidget(self.gb_grain)
        from .upscaledlg import CropPicker     # 213: Übersicht zur Wahl der Stelle links wie beim Hochrechnen
        c = QLabel("Stelle wählen (Rahmen ziehen oder klicken)")
        c.setStyleSheet("font-weight: bold")
        lay.addWidget(c)
        self.gpick = CropPicker()
        self.gpick.fit = True
        self.gpick.setMinimumSize(200, 150)
        self.gpick.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.gpick.moved.connect(self._gpicked)
        lay.addWidget(self.gpick, 1)
        for wdg in (self.sp_gamt, self.sp_gmm, self.sp_gst):
            wdg.valueChanged.connect(lambda _v: self._grain_changed())
        self.cb_gauto.toggled.connect(lambda _v: self._grain_changed())
        self.gb_grain.toggled.connect(lambda _v: self._grain_changed())
        return w

    def _grain_view(self):
        """Druckgrößen-Ansicht der Körnung; die Übersicht zur Wahl der Stelle steht seit 1.15.4 (213) im Reiter links,
        die Druckgrößen-Bilder vorher/nachher bekommen die ganze Breite."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        side = QVBoxLayout()
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Betrachtungsabstand:"))
        self.sp_gview = QDoubleSpinBox()
        self.sp_gview.setRange(0.2, 30.0)
        self.sp_gview.setDecimals(1)
        self.sp_gview.setSingleStep(0.5)
        self.sp_gview.setSuffix(" m")
        self.sp_gview.setValue(float(getattr(self.settings, "grain_view_m", 0.5) or 0.5))
        self.sp_gview.setToolTip("Aus welcher Entfernung der Druck betrachtet wird. Die Ansicht wird so verkleinert, wie "
                                 "der Druck aus dieser Entfernung wirkt, wenn Du im Abstand rechts vor dem Monitor sitzt.")
        r1.addWidget(self.sp_gview)
        r1.addWidget(QLabel("Monitor:"))
        self.sp_gscr = QDoubleSpinBox()
        self.sp_gscr.setRange(0.2, 2.0)
        self.sp_gscr.setDecimals(2)
        self.sp_gscr.setSingleStep(0.05)
        self.sp_gscr.setSuffix(" m")
        self.sp_gscr.setValue(float(getattr(self.settings, "screen_dist_m", 0.5) or 0.5))
        self.sp_gscr.setToolTip("Abstand der Augen zum Monitor")
        r1.addWidget(self.sp_gscr)
        r1.addStretch(1)
        side.addLayout(r1)
        r2 = QHBoxLayout()
        self.lbl_gscr = QLabel("")
        self.lbl_gscr.setObjectName("muted")
        r2.addWidget(self.lbl_gscr, 1)
        b_cal = QPushButton("Monitor abgleichen …")
        b_cal.clicked.connect(self._calibrate)
        r2.addWidget(b_cal)
        side.addLayout(r2)
        self.lbl_ginfo = QLabel("")
        self.lbl_ginfo.setObjectName("muted")
        self.lbl_ginfo.setWordWrap(True)
        side.addWidget(self.lbl_ginfo)
        lay.addLayout(side)
        row = QHBoxLayout()                  # 213: Übersicht steht im Reiter links – die Bilder bekommen die Breite
        self.g_before, self.g_after = ClickImage(native=True), ClickImage(native=True)
        for cap, lab in (("Druckgröße 1:1 – vorher", self.g_before), ("nachher", self.g_after)):
            col = QVBoxLayout()
            c = QLabel(cap)
            c.setAlignment(Qt.AlignCenter)
            col.addWidget(c)
            lab.setMinimumSize(260, 260)
            col.addWidget(lab, 1)
            row.addLayout(col, 1)
        lay.addLayout(row, 1)
        for wdg in (self.sp_gview, self.sp_gscr):
            wdg.valueChanged.connect(lambda _v: self._gtimer.start())
        return w

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "tabs", None) is not None and self.tabs.currentIndex() == 1:
            self._gtimer.start()

    def _tab_changed(self, i):
        self.stack.setCurrentIndex(i if i in (1, 2) else 0)
        if i == 1:
            self._grain_item()
            self._gtimer.start()
        elif i == 2:
            self._retouch_info()
            self._rtimer.start()
            self.clone.setFocus()

    def _gppi(self, e):
        p = float(e.get("ppi") or 0.0) if e else 0.0
        return p if p > 1 else 150.0

    def _strokes_of(self, k):
        if k not in self.gstrokes:
            e = self.items[k] if 0 <= k < len(self.items) else None
            if e is not None and self.prep is not None:
                e = self.prep(e)
            rec = e.get("rec") if e else None
            g = imgedit.norm_vals(rec[0])[4] if rec else ()
            self.gstrokes[k] = tuple(g[6]) if g else ()
        return self.gstrokes[k]

    def _grain_for(self, k):
        if not getattr(self, "gb_grain", None) or not self.gb_grain.isChecked():
            return ()
        e = self.items[k] if 0 <= k < len(self.items) else None
        if e is not None and self.prep is not None:
            e = self.prep(e)
        ppi = self._gppi(e)
        mm = float(self.sp_gmm.value())
        px = mm * ppi / 25.4 / 2.0
        return (float(self.sp_gamt.value()), mm, px, int(self.sp_gst.value()), self.cb_gauto.isChecked(), self._gseed,
                self._strokes_of(k), e.get("origin") if e else None)

    def _grain_item(self):
        e = self._entry()
        if e is None:
            return
        k = self.cb_item.currentData() or 0
        ppi = self._gppi(e)
        px = self.sp_gmm.value() * ppi / 25.4
        self.lbl_gpx.setText(f"≈ {px:.1f} px bei {ppi:.0f} ppi".replace(".", ",") if e.get("ppi") else
                             "Auflösung unbekannt – 150 ppi angenommen")
        has_o = bool(e.get("origin"))
        self.sp_gst.setEnabled(has_o)
        self.lbl_gst.setText("" if has_o else "nur nach „Bild hochrechnen“ in dieser Sitzung")
        n = len(self._strokes_of(k))
        self.lbl_gmask.setText(f"{n} Pinselstrich(e)" if n else "")
        if "small" in e:
            _x0, _y0, vw, vh = self._vbox(e)
            self.gpick.set_image(e["before"], vw, vh, self._crop_size(e)[0])
            self.gpick.set_center(self._gcenter.get(k, (0.5, 0.5)))

    def _grain_changed(self):
        self._grain_item()
        self._kick()
        if self.tabs.currentIndex() == 1:
            self._gtimer.start()

    def _new_seed(self):
        self._gseed = (self._gseed * 1103515245 + 12345) & 0x7FFFFFFF
        self._grain_changed()

    def _gpicked(self, cx, cy):
        self._gcenter[self.cb_item.currentData() or 0] = (cx, cy)
        self._gtimer.start()

    def _calibrate(self):
        pxmm, _cal, name = screen_pxmm(self, self.settings)
        d = CalibrateDialog(pxmm, self)
        if d.exec() != QDialog.Accepted or self.settings is None:
            return
        m = dict(getattr(self.settings, "screen_pxmm", None) or {})
        if d.windows:
            m.pop(name, None)
        else:
            m[name] = round(d.result_pxmm(), 4)
        self.settings.screen_pxmm = m
        self._gtimer.start()

    def _view_geometry(self):
        """(logische px je mm, abgeglichen?, Verkleinerung für den Betrachtungsabstand, Größe der Fläche in px)."""
        pxmm, cal, _n = screen_pxmm(self, self.settings)
        k = min(1.0, float(self.sp_gscr.value()) / max(float(self.sp_gview.value()), 0.01))
        lw = max(120, min(self.g_before.width(), self.g_before.height()) - 6)
        return pxmm, cal, k, lw

    @staticmethod
    def _vbox(e):
        """Angezeigter Ausschnitt in Pixeln des ganzen Bildes (x0, y0, Breite, Höhe) – bei beschnittenen Bildern nur
        der sichtbare Teil (130c), sonst das ganze Bild."""
        W, H = AdjustDialog._dims(e)
        b = e.get("vbox")
        if b:
            return b[0], b[1], b[2] - b[0], b[3] - b[1]
        return 0, 0, W, H

    @staticmethod
    def _dims(e):
        """Größe des ganzen Bildes in der angezeigten (aufrechten) Lage (347)."""
        inf = e["sinfo"]
        return tuple(e.get("udims") or (inf.w, inf.h))

    def _map_strokes(self, e, strokes, to_view):
        """Pinselstriche der Körnung zwischen ganzem Bild (gespeichert) und angezeigtem Ausschnitt umrechnen."""
        if not e.get("vbox") or not strokes:
            return tuple(strokes or ())
        vx, vy, vw, vh = self._vbox(e)
        W, H = (float(t) for t in self._dims(e))
        f = max(W, H) / float(max(vw, vh))
        out = []
        for m, sz, hd, pts in strokes:
            if to_view:
                q = tuple(((u * W - vx) / vw, (v * H - vy) / vh) for u, v in pts)
                out.append((m, sz * f, hd, q))
            else:
                q = tuple(((vx + u * vw) / W, (vy + v * vh) / H) for u, v in pts)
                out.append((m, sz / f, hd, q))
        return tuple(out)

    def _crop_size(self, e):
        """(Ausschnitt in Bildpixeln, mm im Druck) für die Druckgrößen-Ansicht."""
        pxmm, _cal, k, lw = self._view_geometry()
        mm = lw / (pxmm * k)
        c = mm * self._gppi(e) / 25.4               # Bildpixel, die die Fläche in echter Größe zeigt
        return max(8, min(int(round(c)), 3000)), c

    def _grain_preview(self):
        if self.tabs.currentIndex() != 1 or self.crop_fn is None:
            return
        e = self._entry()
        if e is None or "small" not in e:
            return
        k = self.cb_item.currentData() or 0
        vx, vy, vw, vh = self._vbox(e)
        pxmm, cal, kk, lw = self._view_geometry()
        c, c_real = self._crop_size(e)
        cw, ch = min(c, vw), min(c, vh)
        mm_px = 25.4 / self._gppi(e)
        cx, cy = self._gcenter.get(k, (0.5, 0.5))
        x0 = vx + int(round(min(max(cx * vw - cw / 2.0, 0), vw - cw)))
        y0 = vy + int(round(min(max(cy * vh - ch / 2.0, 0), vh - ch)))
        self.gpick.set_image(e["before"], vw, vh, c)
        self.gpick.set_center((cx, cy))
        import numpy as np
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            before, after = self.crop_fn(e, self.values_for(k), (x0, y0, cw, ch))
        except Exception as ex:
            self.lbl_ginfo.setText(f"⚠ {ex}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        dpr = self.devicePixelRatioF()
        scale = lw / float(c_real)                # logische px je Bildpixel (echte Größe)
        from PIL import Image
        for lab, rgb in ((self.g_before, before), (self.g_after, after)):
            tw, th = max(1, int(round(rgb.shape[1] * scale * dpr))), max(1, int(round(rgb.shape[0] * scale * dpr)))
            # flächengemittelt verkleinern (wie das Auge aus der Entfernung), vergrößern weich wie ein RIP
            im = Image.fromarray(np.ascontiguousarray(rgb)).resize(
                (tw, th), Image.LANCZOS if tw < rgb.shape[1] else Image.BICUBIC)
            pm = pixmap(np.asarray(im))
            pm.setDevicePixelRatio(dpr)
            lab.set_image(pm)
        self.lbl_gscr.setText(f"Monitor {pxmm:.2f} px/mm ".replace(".", ",")
                              + ("(abgeglichen)" if cal else "(Wert von Windows – „Monitor abgleichen“ für genaue Größe)"))
        g = self.values_for(k)[4]
        info = [f"Ausschnitt {cw * mm_px:.0f} × {ch * mm_px:.0f} mm im Druck".replace(".", ",")]
        if kk < 0.999:
            info.append(f"verkleinert auf {kk * 100:.0f} % (Betrachtung aus {self.sp_gview.value():.1f} m)"
                        .replace(".", ","))
        if g:
            grain_px = g[1] * pxmm * kk
            info.append(f"Korn {g[1]:.2f} mm ≈ {grain_px:.1f} Monitorpixel".replace(".", ","))
            if grain_px < 1.0:
                info.append("⚠ Korn feiner als ein Monitorpixel – am Bildschirm nicht beurteilbar, Probedruck machen")
        else:
            info.append("Körnung aus")
        self.lbl_ginfo.setText(" · ".join(info))

    def _grain_mask(self):
        e = self._entry()
        if e is None or self.mask_fn is None or "small" not in e:
            return
        k = self.cb_item.currentData() or 0
        g = self._grain_for(k) or imgedit.norm_grain((1,) + tuple(imgedit.GRAIN_DEFAULT[1:4]) + (self.cb_gauto.isChecked(),))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            base = self.mask_fn(e, g)
        finally:
            QApplication.restoreOverrideCursor()
        st = self.settings
        d = GrainMaskDialog(e["before"], base, self._map_strokes(e, self._strokes_of(k), True),
                            (float(getattr(st, "cutout_brush", 3.0) or 3.0) / 100.0,
                             int(getattr(st, "cutout_hard", 80) or 0) / 100.0), self)
        if d.exec() == QDialog.Accepted:
            self.gstrokes[k] = self._map_strokes(e, d.strokes(), False)
            self._grain_changed()

    # ---- Retusche / Kopierstempel (Punkt 137, seit 1.10.1) ----------------------------------------------------
    def _retouch_page(self):
        st = self.settings
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        t = QLabel("Kopierstempel (S): im Bild rechts mit Alt+Klick die Quelle setzen, dann über die Stelle malen, "
                   "die überdeckt werden soll – die Quelle ist schon in der Pinselspitze zu sehen und wird beim Malen "
                   "live mitgenommen. Radierer (E): macht das Bild an den gemalten Stellen durchsichtig (Bildumriss "
                   "und Weiß folgen der neuen Transparenz).\nZoom: Touchpad zusammenziehen oder Strg+Rad (zum Zeiger), "
                   "Rad/Wischen verschiebt (Umschalt = waagerecht), Leertaste oder mittlere Taste + Ziehen, 0 = "
                   "einpassen, 1 = 1:1. Lupe (Umschalt schaltet um), Pinselgröße mit [ und ], Strg+Z / Strg+Y nimmt "
                   "Striche zurück bzw. wiederholt sie.\nNicht zerstörend: die Striche werden mit den übrigen Werten "
                   "gespeichert und vor der Farbanpassung auf das Originalbild gerechnet (jeder Farbraum, CMYK bleibt "
                   "CMYK).")
        t.setWordWrap(True)
        lay.addWidget(t)
        from PySide6.QtWidgets import QRadioButton, QButtonGroup
        trow = QHBoxLayout()
        trow.addWidget(QLabel("Werkzeug:"))
        self.rb_rstamp = QRadioButton("Kopierstempel")
        self.rb_rerase = QRadioButton("Radierer")
        self._rtool_grp = QButtonGroup(w)
        for rb in (self.rb_rstamp, self.rb_rerase):
            self._rtool_grp.addButton(rb)
            trow.addWidget(rb)
        self.rb_rstamp.setChecked(True)
        self.cb_roverlay = QCheckBox("Überlagerung")
        self.cb_roverlay.setToolTip("Quelle halbtransparent über dem ganzen Bild zeigen (wie Photoshop) – zum genauen "
                                    "Ansetzen an Kanten und Linien")
        self.cb_roverlay.setChecked(bool(getattr(st, "retouch_overlay", False)))
        trow.addWidget(self.cb_roverlay)
        trow.addStretch(1)
        lay.addLayout(trow)
        g = QGridLayout()
        g.addWidget(QLabel("Pinselgröße:"), 0, 0)
        self.sp_rsize = QDoubleSpinBox()
        self.sp_rsize.setRange(0.1, 30.0)
        self.sp_rsize.setDecimals(1)
        self.sp_rsize.setSingleStep(0.2)
        self.sp_rsize.setSuffix(" %")
        self.sp_rsize.setToolTip("Durchmesser in Prozent der längeren Seite des angezeigten Bildes")
        self.sp_rsize.setValue(float(getattr(st, "retouch_size", 3.0) or 3.0))
        g.addWidget(self.sp_rsize, 0, 1)
        self.lbl_rpx = QLabel("")
        self.lbl_rpx.setObjectName("muted")
        g.addWidget(self.lbl_rpx, 0, 2)
        g.addWidget(QLabel("Härte:"), 1, 0)
        self.sp_rhard = QSpinBox()
        self.sp_rhard.setRange(0, 100)
        self.sp_rhard.setSuffix(" %")
        self.sp_rhard.setToolTip("100 % = harte Kante, kleiner = weicher Rand (unauffälliger Übergang)")
        self.sp_rhard.setValue(int(getattr(st, "retouch_hard", 60)))
        g.addWidget(self.sp_rhard, 1, 1)
        g.addWidget(QLabel("Deckkraft:"), 2, 0)
        self.sp_rop = QSpinBox()
        self.sp_rop.setRange(5, 100)
        self.sp_rop.setSuffix(" %")
        self.sp_rop.setValue(int(getattr(st, "retouch_opacity", 100)))
        g.addWidget(self.sp_rop, 2, 1)
        self.cb_raligned = QCheckBox("Ausgerichtet")
        self.cb_raligned.setChecked(bool(getattr(st, "retouch_aligned", True)))
        self.cb_raligned.setToolTip("An: Abstand Quelle–Ziel bleibt für alle Striche. Aus: jeder Strich beginnt wieder "
                                    "an der gesetzten Quelle.")
        g.addWidget(self.cb_raligned, 3, 0, 1, 3)
        g.setColumnStretch(2, 1)
        lay.addLayout(g)
        row = QHBoxLayout()
        b = QPushButton("Zurück")
        b.setToolTip("Letzten Strich zurücknehmen (Strg+Z)")
        b.clicked.connect(self._retouch_undo)
        row.addWidget(b)
        b = QPushButton("Wiederholen")
        b.setToolTip("Zurückgenommenen Strich wiederholen (Strg+Y)")
        b.clicked.connect(self._retouch_redo)
        row.addWidget(b)
        b = QPushButton("Alle Striche löschen")
        b.clicked.connect(self._retouch_clear)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        zrow = QHBoxLayout()
        zrow.addWidget(QLabel("Ansicht:"))
        b = QPushButton("Einpassen")
        b.setToolTip("Ganzes Bild zeigen (Taste 0)")
        b.clicked.connect(lambda: self.clone.zoom_fit())
        zrow.addWidget(b)
        b = QPushButton("1:1")
        b.setToolTip("Ein Bildpixel = ein Bildschirmpixel (Taste 1)")
        b.clicked.connect(lambda: self.clone.zoom_100())
        zrow.addWidget(b)
        self.lbl_rzoom = QLabel("")
        self.lbl_rzoom.setObjectName("muted")
        zrow.addWidget(self.lbl_rzoom)
        zrow.addStretch(1)
        lay.addLayout(zrow)
        self.lbl_rinfo = QLabel("")
        self.lbl_rinfo.setObjectName("muted")
        self.lbl_rinfo.setWordWrap(True)
        lay.addWidget(self.lbl_rinfo)
        lay.addStretch(1)
        for wdg in (self.sp_rsize, self.sp_rhard, self.sp_rop):
            wdg.valueChanged.connect(lambda _v: self._retouch_brush())
        self.cb_raligned.toggled.connect(lambda _v: self._retouch_brush())
        self.rb_rerase.toggled.connect(lambda _v: self._retouch_brush())
        self.cb_roverlay.toggled.connect(lambda _v: self._retouch_brush())
        return w

    def _retouch_brush(self):
        if getattr(self, "clone", None) is None:
            return
        self.clone.brush = (self.sp_rsize.value() / 100.0, self.sp_rhard.value() / 100.0, self.sp_rop.value() / 100.0)
        self.clone.aligned = self.cb_raligned.isChecked()
        self.clone.tool = "erase" if self.rb_rerase.isChecked() else "stamp"
        self.clone.overlay = self.cb_roverlay.isChecked()
        self.cb_raligned.setEnabled(self.clone.tool == "stamp")
        self.cb_roverlay.setEnabled(self.clone.tool == "stamp")
        self.clone.update()
        self._retouch_info()

    def _rstrokes_of(self, k):
        if k not in self.rstrokes:
            e = self.items[k] if 0 <= k < len(self.items) else None
            if e is not None and self.prep is not None:
                e = self.prep(e)
            rec = e.get("rec") if e else None
            self.rstrokes[k] = tuple(imgedit.norm_vals(rec[0])[5]) if rec else ()
        return self.rstrokes[k]

    def _retouch_map(self, e, st, to_view):
        """Strich zwischen angezeigtem Ausschnitt (CloneCanvas) und ganzem Bild (gespeichert) umrechnen."""
        if not e or not e.get("vbox"):
            return st
        vx, vy, vw, vh = self._vbox(e)
        W, H = (float(t) for t in self._dims(e))
        f = max(W, H) / float(max(vw, vh))
        dx, dy, sz, hd, op, pts = st[:6]
        tail = tuple(st[6:])                       # 338: Radierer-Kennung
        if to_view:
            return (dx * W / vw, dy * H / vh, sz * f, hd, op, tuple(((u * W - vx) / vw, (v * H - vy) / vh)
                                                                    for u, v in pts)) + tail
        return (dx * vw / W, dy * vh / H, sz / f, hd, op, tuple(((vx + u * vw) / W, (vy + v * vh) / H)
                                                                for u, v in pts)) + tail

    def _retouch_added(self, st):
        e = self._entry()
        if e is None:
            return
        k = self.cb_item.currentData() or 0
        self.rstrokes[k] = tuple(self._rstrokes_of(k)) + (self._retouch_map(e, st, False),)
        self.rredo[k] = []
        self._retouch_info()
        self._kick()
        self._rtimer.start()

    def _retouch_undo(self):
        k = self.cb_item.currentData() or 0
        s = tuple(self._rstrokes_of(k))
        if s:
            self.rstrokes[k] = s[:-1]
            self.rredo.setdefault(k, []).append(s[-1])
            self._retouch_info()
            self._kick()
            self._rtimer.start()

    def _retouch_redo(self):
        """338: zurückgenommenen Strich wiederholen (Strg+Y)."""
        k = self.cb_item.currentData() or 0
        r = self.rredo.get(k) or []
        if r:
            self.rstrokes[k] = tuple(self._rstrokes_of(k)) + (r.pop(),)
            self._retouch_info()
            self._kick()
            self._rtimer.start()

    def _retouch_zoom_lbl(self):
        if getattr(self, "lbl_rzoom", None) is not None and self.clone._pm is not None:
            z = self.clone.zoom_percent()
            self.lbl_rzoom.setText(f"{z:.0f} %" + (" (eingepasst)" if self.clone._zoom <= 1.0001 else ""))

    def _retouch_region(self, req):
        """338: sichtbaren Ausschnitt in höherer Auflösung nachladen (aus dem Originalbild, wie die Lupe)."""
        if self.crop_fn is None or self.tabs.currentIndex() != 2:
            return
        e = self._entry()
        if e is None or "sinfo" not in e:
            return
        u0, v0, u1, v1, sw, sh = req
        vx, vy, vw, vh = self._vbox(e)
        x0, y0 = int(math.floor(vx + u0 * vw)), int(math.floor(vy + v0 * vh))
        x1, y1 = int(math.ceil(vx + u1 * vw)), int(math.ceil(vy + v1 * vh))
        cw, ch = x1 - x0, y1 - y0
        if cw < 2 or ch < 2 or cw * ch > 16_000_000:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            _b, after = self.crop_fn(e, self.values(), (x0, y0, cw, ch), grain=False)
        except Exception as ex:
            self.lbl_note.setText(f"⚠ {ex}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        if cw > sw * 1.5 and sw > 0:              # mehr Pixel als nötig → verkleinern
            from PIL import Image
            import numpy as np
            nw, nh = max(1, int(sw)), max(1, int(round(ch * sw / float(cw))))
            after = np.asarray(Image.fromarray(np.ascontiguousarray(after[..., :3])).resize((nw, nh), Image.BOX))
        box = ((x0 - vx) / vw, (y0 - vy) / vh, (x1 - vx) / vw, (y1 - vy) / vh)
        self.clone.set_region(pixmap(after), box)

    def _retouch_clear(self):
        k = self.cb_item.currentData() or 0
        if self._rstrokes_of(k):
            self.rredo[k] = list(reversed(self._rstrokes_of(k)))   # Strg+Y holt sie Strich für Strich zurück
            self.rstrokes[k] = ()
            self.clone.reset_source()
            self._retouch_info()
            self._kick()
            self._rtimer.start()

    def _retouch_info(self):
        if getattr(self, "lbl_rinfo", None) is None:
            return
        e = self._entry()
        k = self.cb_item.currentData() or 0
        ss = self._rstrokes_of(k)
        ne = sum(1 for x in ss if imgedit.is_erase(x))
        n = len(ss) - ne
        if e is not None and "sinfo" in e:
            _vx, _vy, vw, vh = self._vbox(e)
            self.lbl_rpx.setText(f"≈ {self.sp_rsize.value() / 100.0 * max(vw, vh):.0f} Bildpixel")
        src = "Quelle gesetzt" if self.clone.source is not None else "Quelle: Alt+Klick ins Bild"
        if self.clone.aligned and self.clone.offset is not None:
            src = "ausgerichtet – Abstand zur Quelle bleibt"
        if self.clone.tool == "erase":
            src = "Radierer – gemalte Stellen werden durchsichtig"
        er = f" · {ne} Radierer-Strich(e)" if ne else ""
        self.lbl_rinfo.setText(f"{n} Stempel-Strich(e){er} · {src}")

    def _retouch_preview(self):
        if self.tabs.currentIndex() != 2:
            return
        e = self._entry()
        if e is None:
            return
        try:
            if self.hi_fn is not None:
                _b, after = self.hi_fn(e, self.values())
            else:
                _b, after, _n = self.preview_fn(e, self.values())
        except Exception as ex:
            self.lbl_note.setText(f"⚠ {ex}")
            return
        vx, vy, vw, vh = self._vbox(e) if "sinfo" in e else (0, 0, after.shape[1], after.shape[0])
        self.clone.full_px = (vw, vh)
        self.clone.set_image(pixmap(after))
        self._retouch_brush()
        self._retouch_zoom_lbl()

    def store(self, settings):
        """Vorgaben der Körnung und der Ansicht merken."""
        try:                                        # 351: Fenstergröße/-lage
            settings.adjust_geom = bytes(self.saveGeometry().toBase64()).decode("ascii")
        except Exception:
            pass
        if self.gb_grain.isChecked():
            settings.grain_amt = round(float(self.sp_gamt.value()), 1)
            settings.grain_mm = round(float(self.sp_gmm.value()), 2)
            settings.grain_struct = int(self.sp_gst.value())
            settings.grain_auto = bool(self.cb_gauto.isChecked())
        settings.grain_view_m = round(float(self.sp_gview.value()), 1)
        settings.screen_dist_m = round(float(self.sp_gscr.value()), 2)
        settings.adjust_loupe = bool(self.cb_loupe.isChecked())
        settings.retouch_size = round(float(self.sp_rsize.value()), 1)
        settings.retouch_hard = int(self.sp_rhard.value())
        settings.retouch_opacity = int(self.sp_rop.value())
        settings.retouch_aligned = bool(self.cb_raligned.isChecked())
        settings.retouch_overlay = bool(self.cb_roverlay.isChecked())
        settings.adjust_loupe_zoom = float(self.cb_lzoom.currentData() or 4.0)


# ---------------------------------------------------------------------------
# Farben der Striche (RGB); in der Vorschau halbtransparent
STROKE_COLORS = {imgedit.KEEP: (43, 108, 212), imgedit.REMOVE: (190, 60, 200), imgedit.SAM_ADD: (40, 190, 60),
                 imgedit.SAM_SUB: (230, 45, 45), imgedit.MODEL: (255, 150, 0)}


def stroke_icon(mode, d=14):
    """Kleiner Farbpunkt für die Werkzeugknöpfe."""
    from PySide6.QtGui import QIcon
    pm = QPixmap(d, d)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(60, 60, 60), 1))
    p.setBrush(QColor(*STROKE_COLORS[mode]))
    p.drawEllipse(1, 1, d - 2, d - 2)
    p.end()
    return QIcon(pm)


class MaskCanvas(QWidget):
    """Vorschau beim Freistellen mit Werkzeugen (seit 1.9.7): Rechteck, Lasso, Pinsel behalten/entfernen; seit 1.9.10
    Klickpunkte „gehört dazu“/„gehört nicht dazu“ (SAM) und Lasso mit eigenem Modell. Fertige Striche bleiben farbig
    sichtbar (show_strokes). Koordinaten normiert (0–1). Meldet regionChanged / strokeAdded."""
    regionChanged = Signal()
    strokeAdded = Signal()
    NONE, RECT, LASSO, KEEP, REMOVE = "none", "rect", "lasso", imgedit.KEEP, imgedit.REMOVE
    SAM_ADD, SAM_SUB, MODEL = imgedit.SAM_ADD, imgedit.SAM_SUB, imgedit.MODEL
    PAINT = (imgedit.KEEP, imgedit.REMOVE)
    CLICK = (imgedit.SAM_ADD, imgedit.SAM_SUB)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(PREVIEW_PX, int(PREVIEW_PX * 0.75))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._pm = None
        self.tool = self.NONE
        self.region = None
        self.strokes = []
        self.brush = (0.03, 0.8)          # Durchmesser (Anteil längere Seite), Härte
        self.area_model = ""              # Modell für das Lasso „Modell je Bereich“
        self.model_names = {}             # Modell → Kurzname (Beschriftung der Bereiche)
        self.show_strokes = True
        self._cur = None                  # laufender Zug: Punkte
        self._start = None
        self._hover = None
        self.loupe = False                # Lupe am Mauszeiger (128); Umschalt kehrt es vorübergehend um
        self.loupe_zoom = 4.0
        self._lpm = None                  # Lupenbild in höherer Auflösung (gleiche Ansicht)
        self.zoom = None                  # 212: angezeigter Ausschnitt (u0, v0, u1, v1) – Bereich maximal groß

    def set_zoom(self, box):
        """Ausschnitt (normiert) maximal groß zeigen bzw. None = ganzes Bild."""
        if box is not None:
            u0, v0, u1, v1 = box
            u0, v0, u1, v1 = max(0.0, u0), max(0.0, v0), min(1.0, u1), min(1.0, v1)
            box = None if (u1 - u0 < 0.01 or v1 - v0 < 0.01 or (u1 - u0) * (v1 - v0) > 0.9) else (u0, v0, u1, v1)
        self.zoom = box
        self.update()

    def set_image(self, pm, hi=None):
        self._pm = pm
        self._lpm = hi
        self.update()

    def loupe_active(self):
        shift = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
        return (self.loupe != shift) and self.tool not in (self.NONE, self.RECT) and self._hover is not None \
            and 0.0 <= self._hover[0] <= 1.0 and 0.0 <= self._hover[1] <= 1.0

    def _draw_loupe(self, p, g):
        """Lupe (128): runder Ausschnitt um den Mauszeiger, vergrößert aus dem Lupenbild; Klick setzt genau die Mitte."""
        from PySide6.QtCore import QRectF
        x0, y0, w, h = g
        c = self._to_w(*self._hover)
        R = 95.0
        M = float(self.loupe_zoom)
        src = self._lpm if self._lpm is not None and not self._lpm.isNull() else self._pm
        p.save()
        clip = QPainterPath()
        clip.addEllipse(c, R, R)
        p.setClipPath(clip)
        p.fillPath(clip, self.palette().window())
        p.translate(c)
        p.scale(M, M)
        p.translate(-c)
        p.drawPixmap(QRectF(x0, y0, w, h), src, QRectF(0, 0, src.width(), src.height()))
        if self.show_strokes:
            for st in self.strokes:
                if st[0] in self.PAINT:
                    self._draw_stroke(p, st[0], st[1], st[3])
        if self._cur is not None and self.tool in self.PAINT:
            self._draw_stroke(p, self.tool, self._size(), self._cur, 140)
        p.resetTransform()
        if self.show_strokes:
            for st in self.strokes:
                if st[0] in self.CLICK:
                    q = self._to_w(*st[3][0])
                    q = c + (q - c) * M
                    if (q.x() - c.x()) ** 2 + (q.y() - c.y()) ** 2 <= (R + 8) ** 2:
                        self._draw_point(p, st[0], st[3][0], at=q)
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 160), 3.0))
        p.drawEllipse(c, R, R)
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawEllipse(c, R, R)
        if self.tool in self.PAINT:
            r = self._brush_px() / 2 * M
            p.setPen(QPen(QColor(255, 255, 255), 1))
            p.drawEllipse(c, r, r)
            p.setPen(QPen(QColor(0, 0, 0), 1, Qt.DotLine))
            p.drawEllipse(c, r, r)
        else:
            for col, wd in ((QColor(255, 255, 255), 3.0), (QColor(0, 0, 0), 1.0)):
                p.setPen(QPen(col, wd))
                p.drawLine(c + QPointF(-10, 0), c + QPointF(-3, 0))
                p.drawLine(c + QPointF(3, 0), c + QPointF(10, 0))
                p.drawLine(c + QPointF(0, -10), c + QPointF(0, -3))
                p.drawLine(c + QPointF(0, 3), c + QPointF(0, 10))
        p.restore()

    def _geo(self):
        if self._pm is None or self._pm.isNull():
            return None
        r = self.rect().adjusted(2, 2, -2, -2)
        if self.zoom is not None:                       # 212: Bereich füllt die Vorschau
            u0, v0, u1, v1 = self.zoom
            bw, bh = (u1 - u0) * self._pm.width(), (v1 - v0) * self._pm.height()
            f = min(r.width() / bw, r.height() / bh, 3.0 / max(u1 - u0, v1 - v0))
            w, h = self._pm.width() * f, self._pm.height() * f
            cx, cy = r.x() + r.width() / 2, r.y() + r.height() / 2
            return cx - (u0 + u1) / 2 * w, cy - (v0 + v1) / 2 * h, w, h
        f = min(r.width() / self._pm.width(), r.height() / self._pm.height(), 3.0)
        w, h = self._pm.width() * f, self._pm.height() * f
        return r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, w, h

    def _to_n(self, pos, clamp=True):
        g = self._geo()
        if g is None:
            return None
        x0, y0, w, h = g
        u, v = (pos.x() - x0) / w, (pos.y() - y0) / h
        if clamp:
            u, v = min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0)
        return u, v

    def _to_w(self, u, v):
        x0, y0, w, h = self._geo()
        return QPointF(x0 + u * w, y0 + v * h)

    def _size(self, tool=None):
        return self.brush[0]

    def _brush_px(self, size=None):
        g = self._geo()
        return 0.0 if g is None else (self._size() if size is None else size) * max(g[2], g[3])

    def _draw_stroke(self, p, mode, size, pts, alpha=110):
        if not pts:
            return
        pen = QPen(QColor(*STROKE_COLORS.get(mode, (128, 128, 128)), alpha), max(1.0, self._brush_px(size)),
                   Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(self._to_w(*pts[0]))
        for q in pts[1:]:
            path.lineTo(self._to_w(*q))
        if len(pts) == 1:
            path.lineTo(self._to_w(*pts[0]) + QPointF(0.01, 0))
        p.drawPath(path)

    def paintEvent(self, e):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPolygonF
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), self.palette().window())
        g = self._geo()
        if g is None:
            p.end()
            return
        x0, y0, w, h = g
        src = self._lpm if (self.zoom is not None and self._lpm is not None and not self._lpm.isNull()) else self._pm
        p.drawPixmap(QRectF(x0, y0, w, h), src, QRectF(0, 0, src.width(), src.height()))
        reg = self.region
        if self._cur is not None and self.tool == self.RECT and self._start:
            reg = ("rect", (self._start[0], self._start[1], self._cur[-1][0], self._cur[-1][1]))
        elif self._cur is not None and self.tool == self.LASSO:
            reg = ("lasso", tuple(self._cur)) if len(self._cur) >= 2 else None
        if reg:
            poly = QPolygonF([self._to_w(u, v) for u, v in imgedit.region_poly(reg)])
            if imgedit.region_ok(reg) and self._cur is None:
                outside = QPainterPath()
                outside.addRect(QRectF(x0, y0, w, h))
                inner = QPainterPath()
                inner.addPolygon(poly)
                inner.closeSubpath()
                p.fillPath(outside.subtracted(inner), QColor(0, 0, 0, 90))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255), 1.5))
            p.drawPolygon(poly)
            p.setPen(QPen(QColor(43, 108, 212), 1.5, Qt.DashLine))
            p.drawPolygon(poly)
        if self.show_strokes:
            p.save()
            p.setClipRect(QRectF(x0, y0, w, h))
            for st in self.strokes:
                if st[0] in self.PAINT:
                    self._draw_stroke(p, st[0], st[1], st[3])
            for st in self.strokes:
                if st[0] == self.MODEL:
                    self._draw_area(p, st[3], self.model_names.get(st[1], st[1]))
            for st in self.strokes:
                if st[0] in self.CLICK:
                    self._draw_point(p, st[0], st[3][0])
            p.restore()
        if self._cur is not None and self.tool in self.PAINT:
            self._draw_stroke(p, self.tool, self._size(), self._cur, 140)
        if self._cur is not None and self.tool == self.MODEL and len(self._cur) >= 2:
            self._draw_area(p, self._cur, None)
        if self.loupe_active():
            self._draw_loupe(p, g)
        elif self.tool in self.PAINT and self._hover is not None:
            r = self._brush_px() / 2
            c = self._to_w(*self._hover)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255), 1))
            p.drawEllipse(c, r, r)
            p.setPen(QPen(QColor(0, 0, 0), 1, Qt.DotLine))
            p.drawEllipse(c, r, r)
        p.end()

    def _draw_area(self, p, pts, label):
        from PySide6.QtGui import QPolygonF
        poly = QPolygonF([self._to_w(u, v) for u, v in pts])
        col = QColor(*STROKE_COLORS[self.MODEL])
        p.setBrush(QColor(col.red(), col.green(), col.blue(), 35))
        p.setPen(QPen(QColor(255, 255, 255), 2.0))
        p.drawPolygon(poly)
        p.setPen(QPen(col, 2.0, Qt.DashLine))
        p.drawPolygon(poly)
        if label:
            br = poly.boundingRect()
            g = self._geo()
            top = br.top() - 16 if g is None or br.top() - 16 >= g[1] else br.top() + 2
            p.setPen(QPen(QColor(0, 0, 0)))
            p.fillRect(QRectF(br.left() + 2, top, p.fontMetrics().horizontalAdvance(label) + 8, 16),
                       QColor(255, 255, 255, 210))
            p.drawText(QPointF(br.left() + 6, top + 12), label)

    def _draw_point(self, p, mode, q, at=None):
        c = at if at is not None else self._to_w(*q)
        r = 7.0
        p.setPen(QPen(QColor(255, 255, 255), 2.0))
        p.setBrush(QColor(*STROKE_COLORS[mode]))
        p.drawEllipse(c, r, r)
        p.setPen(QPen(QColor(255, 255, 255), 2.0))
        p.drawLine(c + QPointF(-3.5, 0), c + QPointF(3.5, 0))
        if mode == self.SAM_ADD:
            p.drawLine(c + QPointF(0, -3.5), c + QPointF(0, 3.5))

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self.tool == self.NONE:
            return
        if self.zoom is not None and self.tool in (self.RECT, self.LASSO):
            self.set_zoom(None)                         # 212: erst wieder das ganze Bild, dann neu ziehen
            return
        q = self._to_n(e.position())
        if q is None:
            return
        self._start = q
        self._cur = [q]
        self.update()

    def mouseMoveEvent(self, e):
        q = self._to_n(e.position())
        self._hover = self._to_n(e.position(), clamp=False)
        if self._cur is not None and q is not None:
            last = self._cur[-1]
            if self.tool == self.RECT:
                self._cur = [self._start, q]
            elif abs(q[0] - last[0]) + abs(q[1] - last[1]) > 0.002:
                self._cur.append(q)
        self.update()

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self._cur is None:
            return
        pts, self._cur = self._cur, None
        r3 = lambda t: (round(t[0], 4), round(t[1], 4))
        if self.tool == self.RECT:
            reg = ("rect", (r3(self._start) + r3(pts[-1])))
            if imgedit.region_ok(reg):
                u0, v0, u1, v1 = reg[1]
                self.region = ("rect", (min(u0, u1), min(v0, v1), max(u0, u1), max(v0, v1)))
                self.regionChanged.emit()
        elif self.tool == self.LASSO:
            reg = ("lasso", tuple(r3(q) for q in pts))
            if imgedit.region_ok(reg):
                self.region = reg
                self.regionChanged.emit()
        elif self.tool == self.MODEL:
            if len(pts) >= 3 and self.area_model:
                self.strokes.append((self.MODEL, self.area_model, 0, tuple(r3(q) for q in pts)))
                self.strokeAdded.emit()
        elif self.tool in self.CLICK:
            self.strokes.append((self.tool, 0, 0, (r3(pts[-1]),)))
            self.strokeAdded.emit()
        elif self.tool in self.PAINT:
            self.strokes.append((self.tool, round(self._size(), 4), round(self.brush[1], 2),
                                 tuple(r3(q) for q in pts)))
            self.strokeAdded.emit()
        self.update()


VIEW_RESULT, VIEW_GHOST, VIEW_RED, VIEW_ORIG = "result", "ghost", "red", "orig"
VIEW_WHITE, VIEW_BLACK, VIEW_GREY = "white", "black", "grey"
VIEW_BG = {VIEW_WHITE: 255.0, VIEW_BLACK: 0.0, VIEW_GREY: 128.0}
GHOST_ALPHA = 0.35


def mask_view(rgb, mask, view):
    """Vorschau der Freistellung: Ergebnis (Schachbrett), Weggeschnittenes durchscheinend, rote Maske, Original; seit
    1.9.10 Ergebnis vor Weiß, Schwarz oder Grau (Säume sichtbar)."""
    import numpy as np
    if mask is None or view == VIEW_ORIG:
        return rgb
    a = mask.astype(np.float32) / 255.0
    if view in VIEW_BG:
        out = rgb.astype(np.float32) * a[..., None] + VIEW_BG[view] * (1.0 - a[..., None])
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)
    if view == VIEW_GHOST:
        return imgedit.checker(rgb, a + (1.0 - a) * GHOST_ALPHA)
    if view == VIEW_RED:
        r = (1.0 - a)[..., None] * 0.55
        out = rgb.astype(np.float32) * (1.0 - r) + np.array([230.0, 30.0, 30.0], np.float32) * r
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)
    return imgedit.checker(rgb, mask)


class CutoutDialog(QDialog):
    """Freistellen: einfarbiger Hintergrund (eingebaut) oder KI (rembg), seit 1.9.7 mit Bereich (Rechteck/Lasso) und
    Pinsel „behalten“/„entfernen“, seit 1.9.9 Ansichten (118), seit 1.9.10 Klickpunkte (SAM, 121), Modell je Bereich
    (122) und Kante verschieben/weich/Farbsaum (123).
    preview(Eintrag, Optionen, Bereich, Pinsel, rechnen) → (RGB, Maske uint8 oder None, Hinweis);
    rechnen=False: nur aus dem Zwischenspeicher (KI)."""

    def __init__(self, items, settings, rembg_exe, preview, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bild freistellen")
        self.items, self.preview_fn, self.exe = items, preview, rembg_exe
        self.areas = {}                   # Eintrag-Nr. → (Bereich, [Pinselstriche])
        for k_, e_ in enumerate(items):    # beschnittene Bilder: Bereich = sichtbarer Ausschnitt (130c)
            if e_.get("region0") and imgedit.region_ok(e_["region0"]):
                self.areas[k_] = (e_["region0"], [])
        self._cur_k = None
        self._last = None                 # (RGB, Maske) der letzten Vorschau
        self._space = False
        lay = QVBoxLayout(self)
        t = QLabel("Der Hintergrund wird transparent: die Bildpixel bleiben, es entsteht bzw. ersetzt sich nur die "
                   "Transparenzmaske (SMask). Mit Rechteck oder Lasso wird nur dieser Bereich freigestellt (außerhalb "
                   "transparent). Fehlt ein Teil oder ist zu viel dabei: Klickpunkte „gehört dazu“/„gehört nicht dazu“ "
                   "(die KI erkennt das ganze Objekt unter dem Punkt) oder ein Lasso mit einem anderen Modell; der Pinsel "
                   "korrigiert zuletzt von Hand. Strg+Z nimmt das Freistellen zurück.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.cb_item = _item_combo(items)
        lay.addWidget(self.cb_item)
        body = QHBoxLayout()
        left = QVBoxLayout()
        g = QGridLayout()
        g.addWidget(QLabel("Verfahren:"), 0, 0)
        self.cb_method = QComboBox()
        self.cb_method.addItem("Einfarbiger Hintergrund (vom Rand aus)", imgedit.FLOOD)
        self.cb_method.addItem("KI (rembg)", imgedit.AI)
        if not rembg_exe:
            self.cb_method.model().item(1).setEnabled(False)
            self.cb_method.setItemText(1, "KI (rembg) – Programm nicht gefunden (Einstellungen)")
        self.cb_method.setCurrentIndex(1 if (getattr(settings, "cutout_method", "") == imgedit.AI and rembg_exe) else 0)
        g.addWidget(self.cb_method, 0, 1)
        g.addWidget(QLabel("Toleranz:"), 1, 0)
        self.sp_tol = QDoubleSpinBox()
        self.sp_tol.setRange(0.5, 60.0)
        self.sp_tol.setDecimals(1)
        self.sp_tol.setSuffix(" %")
        self.sp_tol.setValue(float(getattr(settings, "flood_tol", 12.0) or 12.0))
        self.sp_tol.setToolTip("Wie stark ein Pixel von der Hintergrundfarbe (Mittel der Randpixel bzw. der Pixel am "
                               "Bereichsrand) abweichen darf, je Kanal. Nur zusammenhängende Flächen werden transparent.")
        g.addWidget(self.sp_tol, 1, 1)
        g.addWidget(QLabel("Kante weich:"), 2, 0)
        self.sp_soft = QDoubleSpinBox()
        self.sp_soft.setRange(0.0, 5.0)
        self.sp_soft.setDecimals(1)
        self.sp_soft.setSuffix(" px")
        self.sp_soft.setValue(float(getattr(settings, "flood_soft", 1.0)))
        g.addWidget(self.sp_soft, 2, 1)
        g.addWidget(QLabel("KI-Modell:"), 3, 0)
        self.cb_model = QComboBox()
        for k, tx in imgedit.REMBG_MODELS:
            self.cb_model.addItem(tx, k)
        i = self.cb_model.findData(getattr(settings, "rembg_model", ""))
        self.cb_model.setCurrentIndex(max(0, i))
        g.addWidget(self.cb_model, 3, 1)
        g.setColumnStretch(1, 1)
        left.addLayout(g)
        self.lbl_hint = QLabel("")
        self.lbl_hint.setWordWrap(True)
        self.lbl_hint.setObjectName("muted")
        left.addWidget(self.lbl_hint)
        lt = QLabel("Bereich")
        lt.setStyleSheet("font-weight: bold")
        left.addWidget(lt)
        self.b_tool = {}
        row = QHBoxLayout()
        for key, text, tip in ((MaskCanvas.RECT, "▭ Rechteck", "Rechteck um das Motiv ziehen – nur darin wird "
                                "freigestellt"),
                               (MaskCanvas.LASSO, "✎ Lasso", "Bereich frei umfahren (Maustaste gedrückt halten)")):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.toggled.connect(lambda on, k=key: self._set_tool(k if on else MaskCanvas.NONE))
            row.addWidget(b)
            self.b_tool[key] = b
        self.b_clear_reg = QPushButton("Bereich löschen")
        self.b_clear_reg.clicked.connect(self._clear_region)
        row.addWidget(self.b_clear_reg)
        row.addStretch(1)
        left.addLayout(row)
        lt = QLabel("Pinsel")
        lt.setStyleSheet("font-weight: bold")
        left.addWidget(lt)
        row = QHBoxLayout()
        for key, text, tip in ((MaskCanvas.KEEP, "Behalten", "Übermalte Stellen bleiben sichtbar (deckend) – "
                                "wirkt zuletzt, nach KI, Klickpunkten und Kante"),
                               (MaskCanvas.REMOVE, "Entfernen", "Übermalte Stellen werden transparent")):
            b = QPushButton(stroke_icon(key), text)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.toggled.connect(lambda on, k=key: self._set_tool(k if on else MaskCanvas.NONE))
            row.addWidget(b)
            self.b_tool[key] = b
        row.addStretch(1)
        left.addLayout(row)
        bg = QGridLayout()
        bg.addWidget(QLabel("Größe:"), 0, 0)
        self.sl_size = QSlider(Qt.Horizontal)
        self.sl_size.setRange(1, 300)
        self.sl_size.setValue(int(round(float(getattr(settings, "cutout_brush", 3.0) or 3.0) * 10)))
        self.lbl_size = QLabel("")
        self.lbl_size.setMinimumWidth(110)
        bg.addWidget(self.sl_size, 0, 1)
        bg.addWidget(self.lbl_size, 0, 2)
        bg.addWidget(QLabel("Härte:"), 1, 0)
        self.sl_hard = QSlider(Qt.Horizontal)
        self.sl_hard.setRange(0, 100)
        self.sl_hard.setValue(int(getattr(settings, "cutout_hard", 80) or 0))
        self.lbl_hard = QLabel("")
        bg.addWidget(self.sl_hard, 1, 1)
        bg.addWidget(self.lbl_hard, 1, 2)
        bg.setColumnStretch(1, 1)
        left.addLayout(bg)
        def head(text):
            lt_ = QLabel(text)
            lt_.setStyleSheet("font-weight: bold")
            left.addWidget(lt_)
        # Klickpunkte (121)
        head("Klickpunkte (KI erkennt das Objekt unter dem Punkt)")
        row = QHBoxLayout()
        self.x_buttons = []
        for key, text, tip in ((MaskCanvas.SAM_ADD, "Gehört dazu", "In ein fehlendes Teil klicken (Hose, Kameragurt, "
                                "gehaltener Gegenstand) – das ganze Objekt unter dem Punkt kommt dazu. Jeder Klick ist ein "
                                "Objekt; bei Bedarf mehrmals klicken."),
                               (MaskCanvas.SAM_SUB, "Gehört nicht dazu", "In etwas klicken, das weg soll (Sand, Schatten, "
                                "Nachbarobjekt) – das ganze Objekt unter dem Punkt wird transparent.")):
            b = QPushButton(stroke_icon(key), text)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.toggled.connect(lambda on, k=key: self._set_tool(k if on else MaskCanvas.NONE))
            row.addWidget(b)
            self.b_tool[key] = b
            self.x_buttons.append(b)
        row.addStretch(1)
        left.addLayout(row)
        self.lbl_sam = QLabel("")
        self.lbl_sam.setWordWrap(True)
        self.lbl_sam.setObjectName("muted")
        left.addWidget(self.lbl_sam)
        # Modell je Bereich (122)
        head("Modell je Bereich")
        row = QHBoxLayout()
        b = QPushButton(stroke_icon(MaskCanvas.MODEL), "Lasso mit Modell")
        b.setCheckable(True)
        b.setToolTip("Einen Bereich umfahren, der mit dem rechts gewählten Modell neu gerechnet wird – z. B. Haare mit "
                     "BiRefNet, Rest mit BRIA. Die Kante des Bereichs wird weich übergeblendet.")
        b.toggled.connect(lambda on: self._set_tool(MaskCanvas.MODEL if on else MaskCanvas.NONE))
        row.addWidget(b)
        self.b_tool[MaskCanvas.MODEL] = b
        self.x_buttons.append(b)
        self.cb_area_model = QComboBox()
        for k, tx in imgedit.REMBG_MODELS:
            self.cb_area_model.addItem(tx, k)
        self.cb_area_model.setCurrentIndex(max(0, self.cb_area_model.findData(
            getattr(settings, "cutout_area_model", "") or "birefnet-general")))
        self.cb_area_model.currentIndexChanged.connect(lambda _i: self._area_model_changed())
        row.addWidget(self.cb_area_model, 1)
        left.addLayout(row)
        self.x_buttons.append(self.cb_area_model)
        if not rembg_exe:
            for w_ in self.x_buttons:
                w_.setEnabled(False)
        # Kante (123)
        head("Kante")
        eg = QGridLayout()
        eg.addWidget(QLabel("Verschieben:"), 0, 0)
        self.sp_shift = QDoubleSpinBox()
        self.sp_shift.setRange(-30.0, 30.0)
        self.sp_shift.setDecimals(0)
        self.sp_shift.setSuffix(" px")
        self.sp_shift.setToolTip("Kante des Motivs nach außen (+) oder innen (−) verschieben, in Pixeln des Bildes – "
                                 "innen schneidet einen hellen/dunklen Saum ab")
        eg.addWidget(self.sp_shift, 0, 1)
        eg.addWidget(QLabel("Weich:"), 0, 2)
        self.sp_feather = QDoubleSpinBox()
        self.sp_feather.setRange(0.0, 30.0)
        self.sp_feather.setDecimals(1)
        self.sp_feather.setSuffix(" px")
        self.sp_feather.setToolTip("Kante weich auslaufen lassen (Pixel des Bildes)")
        eg.addWidget(self.sp_feather, 0, 3)
        self.cb_defringe = QCheckBox("Farbsaum entfernen")
        self.cb_defringe.setChecked(bool(getattr(settings, "cutout_defringe", False)))
        self.cb_defringe.setToolTip("Randpixel des Motivs bekommen die Farbe der benachbarten Motivpixel – der alte "
                                    "Hintergrund (z. B. grüner Rasen, blauer Himmel) scheint nicht mehr durch. Ändert die "
                                    "Bildpixel am Rand (nicht nur die Maske); Strg+Z nimmt es zurück.")
        eg.addWidget(self.cb_defringe, 1, 0, 1, 4)
        eg.setColumnStretch(4, 1)
        left.addLayout(eg)
        row = QHBoxLayout()
        self.b_undo = QPushButton("Strich rückgängig")
        self.b_undo.setToolTip("Letzten Strich, Klickpunkt oder Modell-Bereich zurücknehmen")
        self.b_undo.clicked.connect(self._undo_stroke)
        self.b_clear_st = QPushButton("Alle Striche löschen")
        self.b_clear_st.clicked.connect(self._clear_strokes)
        self.cb_show = QCheckBox("Striche anzeigen")
        self.cb_show.setChecked(bool(getattr(settings, "cutout_show_strokes", True)))
        self.cb_show.setToolTip("Gemalte Striche farbig über der Vorschau zeigen – aus, um das Ergebnis zu prüfen")
        self.cb_show.toggled.connect(self._show_changed)
        row.addWidget(self.b_undo)
        row.addWidget(self.b_clear_st)
        row.addWidget(self.cb_show)
        row.addStretch(1)
        left.addLayout(row)
        row = QHBoxLayout()
        self.cb_loupe = QCheckBox("Lupe am Mauszeiger")
        self.cb_loupe.setChecked(bool(getattr(settings, "cutout_loupe", True)))
        self.cb_loupe.setToolTip("Bei Klickpunkten, Pinsel und Lasso (nicht beim Rechteck) zeigt eine Lupe die Stelle unter dem Zeiger "
                                 "vergrößert (aus dem Bild mit höherer Auflösung) – der Klick sitzt genau in der Mitte. "
                                 "Umschalt gedrückt halten schaltet sie vorübergehend um.")
        self.cb_loupe.toggled.connect(lambda on: (setattr(self.canvas, "loupe", bool(on)), self.canvas.update()))
        row.addWidget(self.cb_loupe)
        row.addWidget(QLabel("Vergrößerung:"))
        self.cb_lzoom = QComboBox()
        for z in (2, 3, 4, 6, 8):
            self.cb_lzoom.addItem(f"{z}×", float(z))
        self.cb_lzoom.setCurrentIndex(max(0, self.cb_lzoom.findData(float(getattr(settings, "cutout_loupe_zoom", 4.0)))))
        self.cb_lzoom.currentIndexChanged.connect(
            lambda _i: (setattr(self.canvas, "loupe_zoom", float(self.cb_lzoom.currentData() or 4.0)),
                        self.canvas.update()))
        row.addWidget(self.cb_lzoom)
        row.addStretch(1)
        left.addLayout(row)
        self.cb_contour = QCheckBox("Danach Schneidekontur aus dem Bildumriss anlegen")
        self.cb_contour.setChecked(bool(getattr(settings, "cutout_contour", False)))
        left.addWidget(self.cb_contour)
        left.addStretch(1)
        body.addLayout(left, 2)
        right = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("Ansicht:"))
        self.cb_view = QComboBox()
        for k, tx in ((VIEW_RESULT, "Ergebnis"), (VIEW_WHITE, "Ergebnis vor Weiß"), (VIEW_BLACK, "Ergebnis vor Schwarz"),
                      (VIEW_GREY, "Ergebnis vor Grau"), (VIEW_GHOST, "Weggeschnittenes durchscheinend"),
                      (VIEW_RED, "Rote Maske"), (VIEW_ORIG, "Original")):
            self.cb_view.addItem(tx, k)
        self.cb_view.setCurrentIndex(max(0, self.cb_view.findData(getattr(settings, "cutout_view", VIEW_RESULT))))
        self.cb_view.setToolTip("Wie die Vorschau die Maske zeigt. „Durchscheinend“ und „Rote Maske“ zeigen auch, was "
                                "weggeschnitten wurde – dort „Gehört dazu“ klicken. Vor Weiß/Schwarz/Grau zeigt Säume. "
                                "Leertaste gedrückt halten = Original.")
        self.cb_view.currentIndexChanged.connect(lambda _i: self._show_view())
        row.addWidget(self.cb_view)
        lv = QLabel("Leertaste halten = Original")
        lv.setObjectName("muted")
        row.addWidget(lv)
        row.addStretch(1)
        right.addLayout(row)
        row = QHBoxLayout()
        self.b_prev = QPushButton("Vorschau")
        self.b_prev.clicked.connect(lambda: self._preview(True))
        row.addWidget(self.b_prev)
        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("muted")
        self.lbl_note.setWordWrap(True)
        row.addWidget(self.lbl_note, 1)
        right.addLayout(row)
        self.canvas = MaskCanvas()
        right.addWidget(self.canvas, 1)
        body.addLayout(right, 3)
        lay.addLayout(body, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Freistellen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._auto)
        for w in (self.sp_tol, self.sp_soft):
            w.valueChanged.connect(lambda _v: self._timer.start())
        self._etimer = QTimer(self)
        self._etimer.setSingleShot(True)
        self._etimer.setInterval(250)
        self._etimer.timeout.connect(lambda: self._preview(False))
        for w in (self.sp_shift, self.sp_feather):
            w.valueChanged.connect(lambda _v: self._etimer.start())
        self.cb_defringe.toggled.connect(lambda _on: self._etimer.start())
        self.cb_model.currentIndexChanged.connect(lambda _i: self._sync())
        self.cb_item.currentIndexChanged.connect(lambda _i: self._item_changed())
        self.cb_method.currentIndexChanged.connect(lambda _i: self._sync())
        self.sl_size.valueChanged.connect(lambda _v: self._brush_changed())
        self.sl_hard.valueChanged.connect(lambda _v: self._brush_changed())
        self.canvas.show_strokes = self.cb_show.isChecked()
        self.canvas.loupe = self.cb_loupe.isChecked()
        self.canvas.loupe_zoom = float(self.cb_lzoom.currentData() or 4.0)
        self.canvas.regionChanged.connect(self._region_changed)
        self.canvas.strokeAdded.connect(lambda: self._preview(False))
        self._brush_changed()
        self._area_model_changed()
        self._sam_hint()
        self._item_changed(first=True)
        self._sync()
        self.resize(1040, 720)
        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(0, self._auto)

    # ---- Bild / Werkzeuge ----------------------------------------------------
    def _k(self):
        return self.cb_item.currentData() or 0

    def _item_changed(self, first=False):
        if self._cur_k is not None:
            self.areas[self._cur_k] = (self.canvas.region, list(self.canvas.strokes))
        self._cur_k = self._k()
        reg, st = self.areas.get(self._cur_k, (None, []))
        self.canvas.region, self.canvas.strokes = reg, list(st)
        self._zoom_region()
        self._brush_changed()
        if not first:
            self._timer.start()

    def _set_tool(self, key):
        for k, b in self.b_tool.items():
            if k != key and b.isChecked():
                b.blockSignals(True)
                b.setChecked(False)
                b.blockSignals(False)
        self.canvas.tool = key
        if key in (MaskCanvas.RECT, MaskCanvas.LASSO):  # neuen Bereich ziehen: wieder das ganze Bild
            self.canvas.set_zoom(None)
        self.canvas.setCursor(Qt.CrossCursor if key != MaskCanvas.NONE else Qt.ArrowCursor)
        if key == MaskCanvas.SAM_ADD and self.view() in (VIEW_RESULT,) + tuple(VIEW_BG):
            self.cb_view.setCurrentIndex(self.cb_view.findData(VIEW_GHOST))   # Weggeschnittenes muss sichtbar sein
        self.canvas.update()

    def view(self):
        return self.cb_view.currentData() or VIEW_RESULT

    def _show_view(self):
        if self._last is None:
            return
        rgb, m, hi = self._last
        v = VIEW_ORIG if self._space else self.view()
        hp = None
        if hi is not None:
            try:
                hm = None if m is None else imgedit.resize_mask(m, hi.shape[1], hi.shape[0])
                hp = pixmap(mask_view(hi, hm, v))
            except Exception:
                hp = None
        self.canvas.set_image(pixmap(mask_view(rgb, m, v)), hp)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        t = ev.type()
        if t in (QEvent.KeyPress, QEvent.KeyRelease) and ev.key() == Qt.Key_Shift and self.isActiveWindow() \
                and isinstance(obj, QWidget) and obj.window() is self:
            QTimer.singleShot(0, self.canvas.update)          # Lupe vorübergehend umschalten
            return False
        if t in (QEvent.KeyPress, QEvent.KeyRelease) and ev.key() == Qt.Key_Space and self.isActiveWindow():
            if not (isinstance(obj, QWidget) and obj.window() is self):
                return False
            if not ev.isAutoRepeat():
                self._space = t == QEvent.KeyPress
                self._show_view()
            return True                               # Leertaste löst keine Knöpfe aus
        return False

    def done(self, r):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().done(r)

    def _img_px(self):
        e = self.items[self._k()] if self.items else None
        if e and e.get("cpx"):                   # nur sichtbarer Ausschnitt (133)
            return int(e["cpx"])
        inf = e["info"] if e else None
        return max(int(getattr(inf, "w", 0) or 0), int(getattr(inf, "h", 0) or 0)) if inf else 0

    def _brush_changed(self):
        pc = self.sl_size.value() / 10.0
        hard = self.sl_hard.value()
        self.canvas.brush = (pc / 100.0, hard / 100.0)
        n = self._img_px()
        self.lbl_size.setText(f"{pc:.1f} %" + (f" (≈ {pc / 100.0 * n:.0f} px)" if n else ""))
        self.lbl_hard.setText(f"{hard} %")
        self.canvas.update()

    def _area_model_changed(self):
        k = self.cb_area_model.currentData() or ""
        self.canvas.area_model = k
        self.canvas.model_names = {m: tx.split(" (")[0].split(" –")[0] for m, tx in imgedit.REMBG_MODELS}
        self.canvas.update()

    def _sam_hint(self):
        if not self.exe:
            self.lbl_sam.setText("Braucht rembg (Einstellungen).")
        elif imgedit.sam_model_present():
            self.lbl_sam.setText("Jeder Klick rechnet einige Sekunden (Modell SAM).")
        else:
            self.lbl_sam.setText(f"Beim ersten Klick lädt rembg das Modell SAM aus dem Internet (ca. {imgedit.SAM_MB} MB, "
                                 "einmalig), danach einige Sekunden je Klick.")

    def _show_changed(self, on):
        self.canvas.show_strokes = bool(on)
        self.canvas.update()

    def _region_changed(self):
        self._zoom_region()
        self._preview(self.method() == imgedit.FLOOD)

    def _zoom_region(self):
        """212: Bereich (Rechteck/Lasso) maximal groß zeigen – auf ihn wird das Bild auch zugeschnitten."""
        reg = self.canvas.region
        if not imgedit.region_ok(reg) or self.canvas._cur is not None:
            self.canvas.set_zoom(None)
            return
        pts = imgedit.region_poly(reg)
        us, vs = [q[0] for q in pts], [q[1] for q in pts]
        pu, pv = 0.03 * (max(us) - min(us)), 0.03 * (max(vs) - min(vs))
        self.canvas.set_zoom((min(us) - pu, min(vs) - pv, max(us) + pu, max(vs) + pv))

    def _clear_region(self):
        self.canvas.region = None
        self._region_changed()

    def _undo_stroke(self):
        if self.canvas.strokes:
            self.canvas.strokes.pop()
            self._preview(False)

    def _clear_strokes(self):
        if self.canvas.strokes:
            self.canvas.strokes = []
            self._preview(False)

    def _sync(self):
        ai = self.method() == imgedit.AI
        self.sp_tol.setEnabled(not ai)
        self.sp_soft.setEnabled(not ai)
        self.cb_model.setEnabled(ai)
        if ai:
            self.lbl_hint.setText("rembg rechnet auf der CPU bzw. CUDA/ROCm – je nach Modell einige Sekunden bis "
                                  "Minuten; mit Bereich bekommt rembg nur diesen Ausschnitt (schneller, genauer). Beim "
                                  "ersten Lauf lädt rembg das Modell aus dem Internet (bis ca. 1 GB). CMYK-Bilder werden "
                                  "nur für die Maske nach RGB umgerechnet. KI-Vorschau nur auf Knopfdruck; Pinsel, "
                                  "Klickpunkte und Modell-Bereiche wirken sofort." + self._nc_text())
        else:
            self.lbl_hint.setText("Für Bilder mit gleichmäßigem Hintergrund (Produktfoto, Logo auf Weiß). Gesucht wird "
                                  "vom Bildrand aus bzw. vom Rand des Bereichs; innen liegende Flächen in "
                                  "Hintergrundfarbe bleiben, wenn sie nicht damit verbunden sind – dafür den Pinsel "
                                  "„Entfernen“.")
        self._timer.start()

    def _nc_text(self):
        t = imgedit.REMBG_NC.get(self.cb_model.currentData() or "")
        return f"\n⚠ {t}" if t else ""

    # ---- Vorschau ------------------------------------------------------------
    def _auto(self):
        self._preview(self.method() == imgedit.FLOOD)

    def _preview(self, compute=True):
        e = self.items[self._k()] if self.items else None
        if e is None:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = self.preview_fn(e, self.options(), self.canvas.region, list(self.canvas.strokes), compute)
        except Exception as ex:
            self.lbl_note.setText(f"⚠ {ex}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        rgb, m, note = res[:3]
        self._last = (rgb, m, res[3] if len(res) > 3 else None)
        self._show_view()
        self.lbl_note.setText(note)
        if any(st[0] in imgedit.SAM_MODES for st in self.canvas.strokes):
            self._sam_hint()

    def method(self):
        return self.cb_method.currentData() or imgedit.FLOOD

    def options(self):
        self.areas[self._k()] = (self.canvas.region, list(self.canvas.strokes))
        return dict(method=self.method(), tol=float(self.sp_tol.value()), soft=float(self.sp_soft.value()),
                    model=self.cb_model.currentData() or imgedit.REMBG_MODELS[0][0], exe=self.exe,
                    shift=float(self.sp_shift.value()), feather=float(self.sp_feather.value()),
                    defringe=bool(self.cb_defringe.isChecked()))

    def area_for(self, k):
        """(Bereich, Pinselstriche) für Eintrag k (Index in items)."""
        self.areas[self._k()] = (self.canvas.region, list(self.canvas.strokes))
        reg, st = self.areas.get(k, (None, []))
        return (reg if imgedit.region_ok(reg) else None), list(st)

    def store(self, settings):
        settings.cutout_method = self.method()
        settings.flood_tol = round(float(self.sp_tol.value()), 1)
        settings.flood_soft = round(float(self.sp_soft.value()), 1)
        if self.cb_model.currentData():
            settings.rembg_model = self.cb_model.currentData()
        settings.cutout_contour = bool(self.cb_contour.isChecked())
        settings.cutout_brush = round(self.sl_size.value() / 10.0, 1)
        settings.cutout_hard = int(self.sl_hard.value())
        settings.cutout_defringe = bool(self.cb_defringe.isChecked())
        if self.cb_area_model.currentData():
            settings.cutout_area_model = self.cb_area_model.currentData()
        settings.cutout_show_strokes = bool(self.cb_show.isChecked())
        settings.cutout_loupe = bool(self.cb_loupe.isChecked())
        settings.cutout_loupe_zoom = float(self.cb_lzoom.currentData() or 4.0)
        settings.cutout_view = self.view()


# ---------------------------------------------------------------------------
class ContourDialog(QDialog):
    """Schneidekontur aus dem Bildumriss: Schwelle, kleinste Fläche, Glätten mit Vorschau.
    preview(Eintrag, Schwelle 0–1, mm², Glätten) → (RGB vor Schachbrett, [Ring in Vorschau-Pixeln], Hinweis)."""

    def __init__(self, items, settings, preview, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Schneidekontur aus Bildumriss")
        self.items, self.preview_fn = items, preview
        lay = QVBoxLayout(self)
        t = QLabel("Die Kontur folgt der Transparenz des Bildes. Abstand, innere Konturen, Ecken und Überfüllung folgen "
                   "im nächsten Schritt; danach verhält sie sich wie jede Schneidekontur (Gruppen, Ebene „Schnittkontur + "
                   "Überfüllung“, Bearbeiten im Rechtsklickmenü).")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.cb_item = _item_combo(items)
        lay.addWidget(self.cb_item)
        g = QGridLayout()
        g.addWidget(QLabel("Schwelle:"), 0, 0)
        self.sp_thr = QSpinBox()
        self.sp_thr.setRange(1, 99)
        self.sp_thr.setSuffix(" %")
        self.sp_thr.setValue(int(getattr(settings, "cut_img_thr", 50) or 50))
        self.sp_thr.setToolTip("Ab dieser Deckkraft gehört ein Pixel zum Motiv (weiche Kanten, Schatten).")
        g.addWidget(self.sp_thr, 0, 1)
        g.addWidget(QLabel("Kleinste Fläche:"), 1, 0)
        from .app import StepSpin           # 340: gestufte Schrittweite
        self.sp_min = StepSpin()
        self.sp_min.setRange(0.0, 500.0)
        self.sp_min.setDecimals(2)
        self.sp_min.setSuffix(" mm²")
        self.sp_min.setValue(float(getattr(settings, "cut_img_min", 1.0)))
        self.sp_min.setToolTip("Inseln und Löcher, die kleiner sind, entfallen (Staub, Pixelreste).")
        g.addWidget(self.sp_min, 1, 1)
        g.addWidget(QLabel("Glätten:"), 2, 0)
        self.cb_smooth = QComboBox()
        for k, tx in imgedit.SMOOTH:
            self.cb_smooth.addItem(tx, k)
        i = self.cb_smooth.findData(int(getattr(settings, "cut_img_smooth", 1)))
        self.cb_smooth.setCurrentIndex(max(0, i))
        g.addWidget(self.cb_smooth, 2, 1)
        tip = QLabel("Überfüllung (bei Abstand 0 oder nach innen): das Bild wird entlang des Umrisses nach außen verlängert – die "
                     "Farben der deckenden Randpixel wachsen in den transparenten Bereich, auch über den Bildrand hinaus. "
                     "Liegt die Kontur bei niedriger Schwelle im weichen Saum, wachsen die Farben über den Saum bis in "
                     "die Überfüllung; der Saum innerhalb der Linie liegt dann auf den Bildfarben statt auf Papierweiß.")
        tip.setWordWrap(True)
        tip.setObjectName("muted")
        g.addWidget(tip, 0, 2, 3, 1)
        g.setColumnStretch(2, 1)
        lay.addLayout(g)
        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("muted")
        lay.addWidget(self.lbl_note)
        self.im = _img_label()
        lay.addWidget(self.im, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Weiter …")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._preview)
        self.sp_thr.valueChanged.connect(lambda _v: self._timer.start())
        self.sp_min.valueChanged.connect(lambda _v: self._timer.start())
        self.cb_smooth.currentIndexChanged.connect(lambda _i: self._timer.start())
        self.cb_item.currentIndexChanged.connect(lambda _i: self._timer.start())
        self.resize(720, 700)
        QTimer.singleShot(0, self._preview)

    def _preview(self):
        e = self.items[self.cb_item.currentData() or 0] if self.items else None
        if e is None:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rgb, rings, note = self.preview_fn(e, *self.values())
        except Exception as ex:
            self.lbl_note.setText(f"⚠ {ex}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        pm = pixmap(rgb)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        for r in rings:
            if len(r) < 3:
                continue
            path.moveTo(QPointF(*r[0]))
            for q in r[1:]:
                path.lineTo(QPointF(*q))
            path.closeSubpath()
        p.setPen(QPen(QColor(255, 255, 255), 3.0))
        p.drawPath(path)
        p.setPen(QPen(QColor(230, 0, 126), 1.6))
        p.drawPath(path)
        p.end()
        self.im.setPixmap(pm)
        self.lbl_note.setText(note)

    def values(self):
        return (self.sp_thr.value() / 100.0, float(self.sp_min.value()), int(self.cb_smooth.currentData() or 0))

    def store(self, settings):
        thr, mn, sm = self.values()
        settings.cut_img_thr = int(round(thr * 100))
        settings.cut_img_min = round(mn, 2)
        settings.cut_img_smooth = sm
