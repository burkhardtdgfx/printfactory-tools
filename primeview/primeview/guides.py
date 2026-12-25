"""Lineale und Hilfslinien (Punkt 320, seit 1.16.18).

Hilfslinien gelten je Seite (PageRef.uid) und nur bis zum Schließen der Datei – sie werden nie gespeichert, gedruckt oder
übergeben. Gespeichert werden sie im PDF-Benutzerraum der Seite (Achse „x“ = senkrechte Linie x = Wert, „y“ = waagerechte
Linie y = Wert), damit sie Trim/Media/Alles und Seitendrehung überstehen; angezeigt werden sie über den Mapper der Seite
als waagerechte („h“) bzw. senkrechte („v“) Linie in Anzeige-pt des PageItems.

Lineale (`Ruler`) oben und links neben einer Ansicht zeigen mm ab dem Nullpunkt (Vorgabe: linke obere Ecke des
Endformats der aktuellen Seite, aus der Lineal-Ecke verschiebbar, Doppelklick auf die Ecke setzt zurück). Aus dem Lineal
gezogen entsteht eine Hilfslinie.
"""
import math

from PySide6.QtCore import Qt, QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QFontMetricsF
from PySide6.QtWidgets import QWidget, QGridLayout

MM = 25.4 / 72.0
THICK = 20                          # Breite der Lineale in px
GUIDE_COLOR = QColor(0, 140, 255)
GUIDE_SEL = QColor(220, 40, 40)
GUIDE_LOCK = QColor(130, 140, 155)
HIT_PX = 4.0


class Store:
    """Hilfslinien und Nullpunkte aller Seiten eines Dokuments (gemeinsam für beide Ansichten)."""

    def __init__(self):
        self.pages = {}             # uid -> [{"a": "x"|"y", "v": float, "lock": bool}]
        self.origin = {}            # uid -> (x, y) im PDF-Benutzerraum
        self.rev = 0
        self.listeners = []

    def export(self, refs):
        """Hilfslinien je Seitenposition (zum Wiederherstellen nach „Speichern unter“, wo die Datei neu geöffnet wird)."""
        return [([dict(g) for g in self.pages.get(r.uid, [])], self.origin.get(r.uid)) for r in refs]

    def reset(self, refs, carry=None):
        """Neues Dokument: alles verwerfen (320: Hilfslinien gelten nur bis zum Schließen) – außer nach dem Speichern."""
        self.pages.clear()
        self.origin.clear()
        if carry and len(carry) == len(refs):
            for r, (gl, org) in zip(refs, carry):
                if gl:
                    self.pages[r.uid] = gl
                if org is not None:
                    self.origin[r.uid] = org
        self.touch()

    def of(self, uid):
        return self.pages.get(uid, [])

    def touch(self):
        self.rev += 1
        for f in list(self.listeners):
            try:
                f()
            except Exception:
                pass

    def add(self, uid, g):
        self.pages.setdefault(uid, []).append(g)
        self.touch()
        return len(self.pages[uid]) - 1

    def remove(self, uid, idx):
        lst = self.pages.get(uid)
        if lst and 0 <= idx < len(lst):
            del lst[idx]
            self.touch()

    def clear(self, uid=None):
        if uid is None:
            self.pages.clear()
        else:
            self.pages.pop(uid, None)
        self.touch()


def page_mapper(doc, it):
    """Mapper PDF → Anzeige des PageItems (wie bei den Bohrmarken) – ohne Aufbereitung der Seite."""
    from . import objsel
    po = objsel.empty_page(doc.sources[it.ref.src].path, it.ref.index)
    return po.mapper(it.box, it.ref.rot)


def to_view(mp, g):
    """Hilfslinie → ("h"|"v", Lage in Anzeige-pt)."""
    if g["a"] == "x":
        a, b = mp((g["v"], 0.0)), mp((g["v"], 100.0))
    else:
        a, b = mp((0.0, g["v"])), mp((100.0, g["v"]))
    if abs(a[0] - b[0]) < 1e-6:
        return "v", float(a[0])
    return "h", float(a[1])


def from_view(mp, orient, pos):
    """("h"|"v", Lage in Anzeige-pt) → Hilfslinie im PDF-Benutzerraum."""
    from . import objsel
    if orient == "v":
        p, q = objsel.to_pdf(mp, pos, 0.0), objsel.to_pdf(mp, pos, 100.0)
    else:
        p, q = objsel.to_pdf(mp, 0.0, pos), objsel.to_pdf(mp, 100.0, pos)
    if abs(p[0] - q[0]) < 1e-6:
        return {"a": "x", "v": float(p[0]), "lock": False}
    return {"a": "y", "v": float(p[1]), "lock": False}


def fmt_mm(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def nice_step(px_per_mm, min_px):
    """Kleinster „runder“ Teilstrich in mm, der mindestens min_px breit ist."""
    for s in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000):
        if s * px_per_mm >= min_px:
            return s
    return 10000


class Ruler(QWidget):
    """Lineal oben („top“, x-Achse) bzw. links („left“, y-Achse) neben einer PageCanvas."""

    def __init__(self, canvas, side):
        super().__init__()
        self.cv = canvas
        self.side = side
        self.setMouseTracking(True)
        if side == "top":
            self.setFixedHeight(THICK)
        else:
            self.setFixedWidth(THICK)
        self._drag = False
        self.setToolTip("Lineal (mm) – ziehen erzeugt eine Hilfslinie; Hilfslinie zurück ins Lineal ziehen = löschen")

    def sizeHint(self):
        return QSize(THICK, THICK)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = self.cv.guide_new_start("h" if self.side == "top" else "v")
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag:
            self.cv.guide_new_move(e.globalPosition().toPoint())
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.cv.guide_new_end(e.globalPosition().toPoint())
        e.accept()

    def paintEvent(self, _e):
        p = QPainter(self)
        dark = self.palette().window().color().lightness() < 128
        bg = QColor(52, 56, 62) if dark else QColor(236, 238, 241)
        fg = QColor(200, 205, 212) if dark else QColor(70, 76, 86)
        p.fillRect(self.rect(), bg)
        p.setPen(QPen(QColor(0, 0, 0, 60), 1))
        if self.side == "top":
            p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        else:
            p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        info = self.cv.ruler_info()
        if info is None:
            p.end()
            return
        o, s, mouse = info                      # Nullpunkt in Viewport-px, px je pt, Mauslage (Viewport-px)
        off = self.cv.viewport().geometry().x() if self.side == "top" else self.cv.viewport().geometry().y()
        o0 = (o.x() if self.side == "top" else o.y()) + off
        L = self.width() if self.side == "top" else self.height()
        pxmm = s / MM
        major = nice_step(pxmm, 50)
        for div in (10, 5, 2, 1):
            minor = major / div
            if minor * pxmm >= 5:
                break
        f = QFont(self.font())
        f.setPointSizeF(7.0)
        p.setFont(f)
        fm = QFontMetricsF(f)
        a = math.floor((0 - o0) / pxmm / minor) - 1
        b = math.ceil((L - o0) / pxmm / minor) + 1
        if b - a > 4000:
            p.end()
            return
        p.setPen(QPen(fg, 1))
        T = THICK
        for k in range(int(a), int(b) + 1):
            v = k * minor
            x = o0 + v * pxmm
            is_major = abs(v / major - round(v / major)) < 1e-6
            half = not is_major and div in (10, 2) and abs(v / (major / 2) - round(v / (major / 2))) < 1e-6
            ln = T * (0.55 if is_major else 0.35 if half else 0.2)
            if self.side == "top":
                p.drawLine(QPointF(x, T - ln), QPointF(x, T))
            else:
                p.drawLine(QPointF(T - ln, x), QPointF(T, x))
            if is_major:
                txt = fmt_mm(v)
                if self.side == "top":
                    p.drawText(QPointF(x + 2, fm.ascent() + 1), txt)
                else:
                    p.save()
                    p.translate(fm.ascent() + 1, x - 2)
                    p.rotate(-90)
                    p.drawText(QPointF(0, 0), txt)
                    p.restore()
        if mouse is not None:
            m = (mouse.x() if self.side == "top" else mouse.y()) + off
            p.setPen(QPen(GUIDE_SEL, 1))
            if self.side == "top":
                p.drawLine(QPointF(m, 0), QPointF(m, T))
            else:
                p.drawLine(QPointF(0, m), QPointF(T, m))
        p.end()


class Corner(QWidget):
    """Lineal-Ecke: ziehen verschiebt den Nullpunkt, Doppelklick setzt ihn zurück."""

    def __init__(self, canvas):
        super().__init__()
        self.cv = canvas
        self.setFixedSize(THICK, THICK)
        self._drag = False
        self.setToolTip("Nullpunkt: aus der Ecke auf die Seite ziehen · Doppelklick = Endformat oben links")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = True
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag:
            self.cv.origin_drag(e.globalPosition().toPoint(), False)

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.cv.origin_drag(e.globalPosition().toPoint(), True)

    def mouseDoubleClickEvent(self, e):
        self.cv.origin_reset()

    def paintEvent(self, _e):
        p = QPainter(self)
        dark = self.palette().window().color().lightness() < 128
        p.fillRect(self.rect(), QColor(52, 56, 62) if dark else QColor(236, 238, 241))
        p.setPen(QPen(QColor(120, 128, 140), 1))
        c = THICK / 2
        p.drawLine(QPointF(c, 4), QPointF(c, THICK - 4))
        p.drawLine(QPointF(4, c), QPointF(THICK - 4, c))
        p.drawRect(QRectF(c - 3, c - 3, 6, 6))
        p.end()


class CanvasFrame(QWidget):
    """Ansicht mit Linealen oben und links (Lineale ausblendbar)."""

    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.corner = Corner(canvas)
        self.top = Ruler(canvas, "top")
        self.left = Ruler(canvas, "left")
        lay.addWidget(self.corner, 0, 0)
        lay.addWidget(self.top, 0, 1)
        lay.addWidget(self.left, 1, 0)
        lay.addWidget(canvas, 1, 1)
        canvas.rulers = [self.top, self.left]
        canvas.zoom_changed.connect(lambda *_a: self.update_rulers())
        canvas.view_scrolled.connect(self.update_rulers)
        canvas.current_changed.connect(lambda *_a: self.update_rulers())
        self.set_rulers(False)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.update_rulers()

    def set_rulers(self, on):
        for w in (self.corner, self.top, self.left):
            w.setVisible(bool(on))
        self.canvas.rulers_on = bool(on)
        self.update_rulers()

    def update_rulers(self):
        for r in (self.top, self.left):
            if r.isVisible():
                r.update()


class GuideMixin:
    """Hilfslinien in der PageCanvas (320) – wird von PageCanvas geerbt, Zustand siehe `_guides_init`."""

    def _guides_init(self):
        self.guide_store = None
        self.rulers = []
        self.rulers_on = False
        self._gsel = None           # markierte Hilfslinie (uid, Nummer)
        self._gdrag = None          # Ziehen: {"uid", "idx" (None = neu aus dem Lineal), "o", "pos", "line", "moved"}
        self._gmarks = []
        self._g_hover = False
        self._ruler_mouse = None    # Mauslage im Viewport (für die Marke im Lineal)
        self._odrag = None          # Nullpunkt ziehen: Linien

    def leaveEvent(self, e):
        self._ruler_mouse = None
        self._rulers_update()
        super().leaveEvent(e)

    def set_guide_store(self, st):
        self.guide_store = st
        st.listeners.append(self.refresh_guides)

    # ---------- Grundlagen
    def _gmapper(self, it):
        mp = getattr(it, "_gmp", None)
        if mp is None:
            mp = it._gmp = page_mapper(self.doc, it)
        return mp

    def _guides_view(self, it):
        st = self.guide_store
        if st is None or not self.doc:
            return []
        gl = st.of(it.ref.uid)
        if not gl:
            return []
        try:
            mp = self._gmapper(it)
            return [to_view(mp, g) for g in gl]
        except Exception:
            return []

    def snap_guides(self, it):
        """Hilfslinien als Fangziele für snap.SnapBase: [(o, Lage, Eigentümer)] und Stand (für den Zwischenspeicher)."""
        st = self.guide_store
        if st is None:
            return (), 0
        return tuple((o, p, -200 - k) for k, (o, p) in enumerate(self._guides_view(it))), st.rev

    def _guide_ext(self, it):
        from .canvas import GAP
        return GAP * 0.45 if self.mode != "single" else 0.2 * max(it.w, it.h)

    def _guide_ok(self):
        """Hilfslinien greifbar: ohne Werkzeug bzw. mit „Objekte auswählen“, nicht bei laufender Bearbeitung."""
        if self.guide_store is None or not self.doc:
            return False
        meas = getattr(self, "_meas", None)
        return not (self._nodes is not None or self._poly is not None or self.crop_tool or self.zoom_tool
                    or self.measure_tool or self.draw_tool or self.text_mode or self._xf_drag is not None
                    or (meas is not None and meas.get("drag") is not None))

    def _origin_view(self, it):
        """Nullpunkt der Lineale in Anzeige-pt der Seite."""
        st = self.guide_store
        org = st.origin.get(it.ref.uid) if st is not None else None
        if org is not None:
            try:
                x, y = self._gmapper(it)(org)
                return float(x), float(y)
            except Exception:
                pass
        fr = getattr(it, "frame", None)
        if fr is not None:
            r = fr.rect()
            return r.x(), r.y()
        return 0.0, 0.0

    def to_mm(self, it, o, pos):
        ox, oy = self._origin_view(it)
        return (pos - (oy if o == "h" else ox)) * MM

    # ---------- Anzeige
    def _draw_guides(self, it):
        from PySide6.QtWidgets import QGraphicsLineItem
        for gi in getattr(it, "guide_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        it.guide_items = []
        gv = self._guides_view(it)
        if not gv:
            return
        ext = self._guide_ext(it)
        gl = self.guide_store.of(it.ref.uid)
        for k, ((o, p), g) in enumerate(zip(gv, gl)):
            if o == "h":
                ln = QGraphicsLineItem(-ext, p, it.w + ext, p, it)
            else:
                ln = QGraphicsLineItem(p, -ext, p, it.h + ext, it)
            sel = self._gsel == (it.ref.uid, k)
            pen = QPen(GUIDE_SEL if sel else GUIDE_LOCK if g.get("lock") else GUIDE_COLOR, 1.0)
            pen.setCosmetic(True)
            if not sel:
                pen.setStyle(Qt.DashLine)
            ln.setPen(pen)
            ln.setZValue(28)
            ln.setAcceptedMouseButtons(Qt.NoButton)
            ln.setToolTip("Hilfslinie" + (" (gesperrt)" if g.get("lock") else "")
                          + f": {fmt_mm(self.to_mm(it, o, p))} mm")
            it.guide_items.append(ln)

    def refresh_guides(self):
        if self._gsel is not None and self.guide_store is not None:
            uid, k = self._gsel
            if k >= len(self.guide_store.of(uid)):
                self._gsel = None
        for it in self.items:
            self._draw_guides(it)
        self._rulers_update()

    def _rulers_update(self):
        for r in self.rulers:
            if r.isVisible():
                r.update()

    def ruler_info(self):
        """(Nullpunkt im Viewport, px je pt, Mauslage im Viewport) der aktuellen Seite bzw. None."""
        if not self.doc or not self.items:
            return None
        it = self.current_item()
        if it is None:
            return None
        ox, oy = self._origin_view(it)
        o = self.viewportTransform().map(it.mapToScene(QPointF(ox, oy)))
        return o, self._view_scale(), self._ruler_mouse

    # ---------- Treffer
    def guide_hit(self, vp, locked=True):
        """(PageItem, Nummer, "h"|"v") der Hilfslinie unter vp (Viewport) bzw. None."""
        st = self.guide_store
        if st is None or not st.pages or not self.doc:
            return None
        sp = self.mapToScene(vp.toPoint() if hasattr(vp, "toPoint") else vp)
        tol = HIT_PX / self._view_scale()
        best = None
        for it in self.items:
            gl = st.of(it.ref.uid)
            if not gl:
                continue
            q = it.mapFromScene(sp)
            ext = self._guide_ext(it) + tol
            if not (-ext <= q.x() <= it.w + ext and -ext <= q.y() <= it.h + ext):
                continue
            for k, (o, p) in enumerate(self._guides_view(it)):
                if not locked and gl[k].get("lock"):
                    continue
                d = abs((q.y() if o == "h" else q.x()) - p)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, it, k, o)
        return None if best is None else best[1:]

    def _guide_target(self, vp):
        it, _p = self._item_at_view(vp)
        return it if it is not None else self.current_item()

    # ---------- Ziehen
    def _gmarks_clear(self):
        for gi in self._gmarks:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._gmarks = []

    def _gsnap(self, it, x, y, mods, exclude):
        """Fang für Hilfslinie/Nullpunkt: (x, y, Art)."""
        if not getattr(self, "snap_on", True) or (mods & Qt.AltModifier):
            return x, y, None
        try:
            sn = self.snapper(it, exclude=exclude)
            return sn.snap_at(x, y, 8.0 / self._view_scale())
        except Exception:
            return x, y, None

    def _guide_drag_to(self, it, d, vp, mods):
        from PySide6.QtWidgets import QGraphicsLineItem
        from .canvas import snap_mark_items
        from . import snap
        q = it.mapFromScene(self.mapToScene(vp.toPoint() if hasattr(vp, "toPoint") else vp))
        ex = {snap.GUIDE_OWNER}
        if d.get("idx") is not None:
            ex.add(-200 - d["idx"])
        x, y, kind = self._gsnap(it, q.x(), q.y(), mods, ex)
        self._gmarks_clear()
        if kind:
            self._gmarks = snap_mark_items(it, x, y, kind)
        pos = y if d["o"] == "h" else x
        d["pos"] = pos
        d["uid"] = it.ref.uid
        ln = d.get("line")
        if ln is None or ln.parentItem() is not it:
            if ln is not None and ln.scene() is not None:
                ln.scene().removeItem(ln)
            ln = d["line"] = QGraphicsLineItem(it)
            pen = QPen(GUIDE_SEL, 1.0)
            pen.setCosmetic(True)
            ln.setPen(pen)
            ln.setZValue(29)
            ln.setAcceptedMouseButtons(Qt.NoButton)
        ln.setVisible(True)
        ext = self._guide_ext(it)
        if d["o"] == "h":
            ln.setLine(-ext, pos, it.w + ext, pos)
        else:
            ln.setLine(pos, -ext, pos, it.h + ext)
        if d.get("idx") is not None:
            items = getattr(it, "guide_items", [])
            if d["idx"] < len(items):
                items[d["idx"]].setVisible(False)
        self._hint(("Waagerechte" if d["o"] == "h" else "Senkrechte") + f" Hilfslinie: {fmt_mm(self.to_mm(it, d['o'], pos))}"
                   " mm" + (f" · {kind}" if kind else "") + " – ins Lineal ziehen = löschen, Alt = ohne Fang", 4000)

    def _gdrag_end(self):
        d = self._gdrag
        self._gdrag = None
        self._gmarks_clear()
        if d is not None:
            ln = d.get("line")
            if ln is not None and ln.scene() is not None:
                ln.scene().removeItem(ln)
        return d

    def guide_press(self, e):
        if e.button() != Qt.LeftButton or not self._guide_ok():
            return False
        h = self.guide_hit(e.position(), locked=False)
        if h is None:
            if self._gsel is not None:
                self._gsel = None
                self.refresh_guides()
            return False
        it, k, o = h
        self._gsel = (it.ref.uid, k)
        self._gdrag = {"uid": it.ref.uid, "idx": k, "o": o, "pos": None, "moved": False, "press": e.position()}
        self.refresh_guides()
        self.setFocus(Qt.MouseFocusReason)
        return True

    def guide_move(self, e):
        d = self._gdrag
        if d is None or d.get("new"):
            return False
        if not d["moved"] and (e.position() - d["press"]).manhattanLength() < 3:
            return True
        d["moved"] = True
        it = self._item_by_uid(d["uid"])
        if it is not None:
            self._guide_drag_to(it, d, e.position(), e.modifiers())
        return True

    def guide_release(self, e):
        d = self._gdrag
        if d is None or d.get("new"):
            return False
        self._gdrag_end()
        st = self.guide_store
        if not d["moved"] or d["pos"] is None:
            self.refresh_guides()
            return True
        if not self.viewport().rect().contains(e.position().toPoint()):
            st.remove(d["uid"], d["idx"])
            self._gsel = None
            st.touch()
            self._hint("Hilfslinie gelöscht", 3000)
            return True
        it = self._item_by_uid(d["uid"])
        gl = st.of(d["uid"])
        if it is not None and d["idx"] < len(gl):
            g = from_view(self._gmapper(it), d["o"], d["pos"])
            g["lock"] = gl[d["idx"]].get("lock", False)
            gl[d["idx"]] = g
        st.touch()
        return True

    def guide_cancel(self):
        if self._gdrag is None:
            return False
        self._gdrag_end()
        self.refresh_guides()
        return True

    # ---------- aus dem Lineal
    def guide_new_start(self, o):
        if not self.doc or not self.items or self.guide_store is None:
            return False
        if self._gdrag is not None:
            self.guide_cancel()
        self._gdrag = {"uid": None, "idx": None, "o": o, "pos": None, "moved": True, "new": True}
        return True

    def guide_new_move(self, gp):
        from PySide6.QtWidgets import QApplication
        d = self._gdrag
        if d is None or not d.get("new"):
            return
        vp = QPointF(self.viewport().mapFromGlobal(gp))
        self._ruler_mouse = vp
        self._rulers_update()
        if not self.viewport().rect().contains(vp.toPoint()):
            if d.get("line") is not None:
                d["line"].setVisible(False)
            self._gmarks_clear()
            d["pos"] = None
            return
        it = self._guide_target(vp)
        if it is not None:
            self._guide_drag_to(it, d, vp, QApplication.keyboardModifiers())

    def guide_new_end(self, gp):
        d = self._gdrag
        if d is None or not d.get("new"):
            return
        self._gdrag_end()
        vp = self.viewport().mapFromGlobal(gp)
        if d["uid"] is None or d["pos"] is None or not self.viewport().rect().contains(vp):
            self.refresh_guides()
            return
        it = self._item_by_uid(d["uid"])
        if it is None:
            return
        g = from_view(self._gmapper(it), d["o"], d["pos"])
        st = self.guide_store
        k = len(st.of(d["uid"]))
        self._gsel = (d["uid"], k)
        st.add(d["uid"], g)

    def add_guide(self, it, o, pos):
        """Hilfslinie in Anzeige-pt anlegen (auch für Tests)."""
        g = from_view(self._gmapper(it), o, pos)
        return self.guide_store.add(it.ref.uid, g)

    # ---------- Bearbeiten
    def guide_dialog(self, it, k):
        from PySide6.QtWidgets import QInputDialog
        st = self.guide_store
        gl = st.of(it.ref.uid)
        if not (0 <= k < len(gl)):
            return
        o, p = self._guides_view(it)[k]
        v, ok = QInputDialog.getDouble(
            self, "Hilfslinie", ("Waagerechte Hilfslinie – Abstand vom Nullpunkt nach unten (mm):" if o == "h" else
                                 "Senkrechte Hilfslinie – Abstand vom Nullpunkt nach rechts (mm):"),
            round(self.to_mm(it, o, p), 3), -100000.0, 100000.0, 2)
        if not ok:
            return
        ox, oy = self._origin_view(it)
        pos = (oy if o == "h" else ox) + v / MM
        g = from_view(self._gmapper(it), o, pos)
        g["lock"] = gl[k].get("lock", False)
        gl[k] = g
        st.touch()

    def guide_double(self, e):
        if e.button() != Qt.LeftButton or not self._guide_ok():
            return False
        h = self.guide_hit(e.position(), locked=False)
        if h is None:
            return False
        self.guide_cancel()
        it, k, _o = h
        self.guide_dialog(it, k)
        e.accept()
        return True

    def guide_key(self, e):
        k = e.key()
        if self._gdrag is not None and k == Qt.Key_Escape:
            return self.guide_cancel()
        if self._gsel is not None and k in (Qt.Key_Delete, Qt.Key_Backspace) and self._gdrag is None:
            uid, i = self._gsel
            self._gsel = None
            self.guide_store.remove(uid, i)
            self._hint("Hilfslinie gelöscht", 3000)
            return True
        return False

    def guide_menu(self, pos):
        """Rechtsklick auf eine Hilfslinie: eigenes Menü. True = erledigt."""
        from PySide6.QtWidgets import QMenu
        if self.guide_store is None or not self._guide_ok():
            return False
        vp = pos.toPoint() if hasattr(pos, "toPoint") else pos
        h = self.guide_hit(QPointF(vp), locked=True)
        if h is None:
            return False
        it, k, _o = h
        st = self.guide_store
        uid = it.ref.uid
        g = st.of(uid)[k]
        self._gsel = (uid, k)
        self.refresh_guides()
        m = QMenu(self)
        a_pos = m.addAction("Position …")
        a_lock = m.addAction("Entsperren" if g.get("lock") else "Sperren")
        a_del = m.addAction("Löschen")
        m.addSeparator()
        a_page = m.addAction("Alle Hilfslinien dieser Seite löschen")
        a_all = m.addAction("Alle Hilfslinien löschen")
        a = m.exec(self.viewport().mapToGlobal(vp))
        if a is a_pos:
            self.guide_dialog(it, k)
        elif a is a_lock:
            g["lock"] = not g.get("lock")
            st.touch()
        elif a is a_del:
            self._gsel = None
            st.remove(uid, k)
        elif a is a_page:
            self._gsel = None
            st.clear(uid)
        elif a is a_all:
            self._gsel = None
            st.clear()
        else:
            self.refresh_guides()
        return True

    # ---------- Nullpunkt
    def origin_drag(self, gp, final):
        from PySide6.QtWidgets import QApplication, QGraphicsLineItem
        from . import objsel
        st = self.guide_store
        if st is None or not self.doc:
            return
        vp = QPointF(self.viewport().mapFromGlobal(gp))
        it = self.current_item()
        if it is None:
            return
        for gi in (self._odrag or []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._odrag = None
        self._gmarks_clear()
        if final:
            st.touch()
            return
        if not self.viewport().rect().contains(vp.toPoint()):
            return
        q = it.mapFromScene(self.mapToScene(vp.toPoint()))
        x, y, kind = self._gsnap(it, q.x(), q.y(), QApplication.keyboardModifiers(), ())
        try:
            st.origin[it.ref.uid] = tuple(objsel.to_pdf(self._gmapper(it), x, y))
        except Exception:
            return
        lines = []
        for x0, y0, x1, y1 in ((x, -it.h, x, 2 * it.h), (-it.w, y, 2 * it.w, y)):
            ln = QGraphicsLineItem(x0, y0, x1, y1, it)
            pen = QPen(GUIDE_SEL, 1.0)
            pen.setCosmetic(True)
            pen.setStyle(Qt.DotLine)
            ln.setPen(pen)
            ln.setZValue(29)
            lines.append(ln)
        self._odrag = lines
        if kind:
            from .canvas import snap_mark_items
            self._gmarks = snap_mark_items(it, x, y, kind)
        self._rulers_update()

    def origin_reset(self):
        st = self.guide_store
        it = self.current_item()
        if st is None or it is None:
            return
        st.origin.pop(it.ref.uid, None)
        st.touch()
