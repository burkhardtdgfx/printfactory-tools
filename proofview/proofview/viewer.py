"""Seitenansicht: QGraphicsView mit Rendering, Box- und Markierungs-Overlays.

Szenenkoordinaten = Pixel bei 72 dpi (1 Einheit = 1 pt).
"""
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QRect, QSize, QTimer
import math

from PySide6.QtGui import QPixmap, QPen, QColor, QBrush, QPainter, QImage, QCursor, QTransform
from PySide6.QtWidgets import (QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
                               QGraphicsRectItem, QGraphicsItemGroup, QRubberBand,
                               QGraphicsPathItem)

CLICK_TOLERANCE = 4      # Pixel Bewegung, bis aus einem Klick ein Ziehen wird


def magnifier_cursor(minus=False):
    pm = QPixmap(26, 26)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    for color, w in ((QColor(255, 255, 255), 4.0), (QColor(20, 20, 20), 2.0)):
        pen = QPen(color, w)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(2, 2, 15, 15))
        p.drawLine(QPointF(15, 15), QPointF(23, 23))
        p.drawLine(QPointF(6, 9.5), QPointF(13, 9.5))
        if not minus:
            p.drawLine(QPointF(9.5, 6), QPointF(9.5, 13))
    p.end()
    return QCursor(pm, 9, 9)


class PageView(QGraphicsView):
    mouse_moved = Signal(float, float)      # Szenenkoordinate (pt)
    mouse_left = Signal()
    needs_dpi = Signal(float)               # benötigte Renderauflösung
    file_dropped = Signal(str)
    files_dropped = Signal(list)                          # mehrere Dateien (PDF/Bilder)
    zoom_changed = Signal(float)
    clicked = Signal(float, float)          # Klick ohne Ziehen (Szenenkoordinate)
    tool_changed = Signal(str)
    measured = Signal(float, float, float, float, bool)   # Messlineal: x0, y0, x1, y1, fertig
    right_clicked = Signal(float, float)                  # Rechtsklick (Messpunkt fixieren)
    page_step = Signal(int)                               # Pfeiltaste am Rand: Seite −1/+1
    text_selected = Signal()                              # Textauswahl geändert
    text_menu = Signal(object)                            # Rechtsklick im Textmodus (globale Pos.)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        # Scrollbalken immer sichtbar: Bei „Einpassen“ würden sie sonst je nach Seitenformat
        # abwechselnd ein- und ausgeblendet (Größenänderung -> neu einpassen -> Endlosschleife).
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self._fitting = False
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setBackgroundBrush(QBrush(QColor(72, 74, 78)))
        self.paper_item = QGraphicsRectItem()          # weiße Seite für die reine Umrissansicht
        self.paper_item.setBrush(QBrush(QColor(255, 255, 255)))
        self.paper_item.setPen(QPen(Qt.NoPen))
        self.paper_item.hide()
        self.scene().addItem(self.paper_item)
        self.pix_item = QGraphicsPixmapItem()
        self.pix_item.setTransformationMode(Qt.SmoothTransformation)
        self.scene().addItem(self.pix_item)
        self.outline_group = QGraphicsItemGroup()
        self.scene().addItem(self.outline_group)
        self.rotation = 0
        self.box_group = QGraphicsItemGroup()
        self.mark_group = QGraphicsItemGroup()
        self.scene().addItem(self.box_group)
        self.scene().addItem(self.mark_group)
        self.page_w = self.page_h = 0
        self.fit_mode = True
        self._dpi_timer = QTimer(self)
        self._dpi_timer.setSingleShot(True)
        self._dpi_timer.setInterval(250)
        self._dpi_timer.timeout.connect(self._emit_dpi)
        self.tool = "hand"
        self._press_pos = None
        self._rb = QRubberBand(QRubberBand.Rectangle, self.viewport())
        self._rb_origin = None
        self._cur_zoom_in = magnifier_cursor(False)
        self._cur_zoom_out = magnifier_cursor(True)
        self.words_provider = None          # -> [text.Word] der aktuellen Seite (lazy)
        self._sel = None                    # dict(words, a, b)
        self._sel_item = None
        self._sel_drag = False
        self._sel_anchor = None
        self._last_click = (0.0, QPointF(), 0)

    # ---- Werkzeuge ---------------------------------------------------------
    def set_tool(self, tool):
        self.tool = tool
        if tool != "text":
            self._sel_drag = False
        if tool == "zoom":
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(self._cur_zoom_in)
        elif tool == "text":
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.IBeamCursor)
        else:
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()
        self.tool_changed.emit(tool)

    def contextMenuEvent(self, e):
        e.accept()            # rechte Maustaste = Messpunkt, kein Kontextmenü

    def keyPressEvent(self, e):
        if self.tool == "zoom" and e.key() == Qt.Key_Alt:
            self.viewport().setCursor(self._cur_zoom_out)
        if e.key() in (Qt.Key_Up, Qt.Key_Down) and not e.modifiers():
            # ↑/↓ scrollen; am oberen/unteren Rand (oder ohne Bildlauf) blättern
            sb = self.verticalScrollBar()
            if e.key() == Qt.Key_Down and sb.value() >= sb.maximum():
                self.page_step.emit(1)
                return
            if e.key() == Qt.Key_Up and sb.value() <= sb.minimum():
                self.page_step.emit(-1)
                return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if self.tool == "zoom" and e.key() == Qt.Key_Alt:
            self.viewport().setCursor(self._cur_zoom_in)
        super().keyReleaseEvent(e)

    # ---- Inhalt ------------------------------------------------------------
    def set_page_size(self, w_pt, h_pt):
        self.page_w, self.page_h = w_pt, h_pt
        self.scene().setSceneRect(QRectF(-40, -40, w_pt + 80, h_pt + 80))
        self.paper_item.setRect(QRectF(0, 0, w_pt, h_pt))

    # ---- Umrisse -----------------------------------------------------------
    def set_outline(self, layers, only=False):
        """layers: [(QPainterPath, QColor, Breite in Bildschirmpixeln)] – None = aus."""
        for it in self.outline_group.childItems():
            self.scene().removeItem(it)
        self.pix_item.setVisible(not (layers is not None and only))
        self.paper_item.setVisible(layers is not None and only)
        for path, color, width in layers or ():
            it = QGraphicsPathItem(path)
            pen = QPen(color, width)
            pen.setCosmetic(True)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            it.setPen(pen)
            it.setBrush(Qt.NoBrush)
            self.outline_group.addToGroup(it)

    # ---- Fangpunkte (Messrechteck rastet an Knotenpunkten ein) ---------------
    SNAP_PX = 9

    def set_snap_points(self, pts, frames=None):
        """Knotenpunkte (Nx2) und Dokumentrahmen [(l, t, r, b)] für das Einrasten."""
        if frames is not None:
            from .snap import frame_points
            import numpy as np
            fp = frame_points(frames)
            pts = fp if pts is None or len(pts) == 0 else np.vstack([pts, fp])
            self._snap_frames = frames
        self._snap_pts = pts

    def _snapped(self, pos, mods):
        """Szenenpunkt zur Mausposition; mit Fangfunktion auf den nächsten Knotenpunkt
        (Alt gedrückt = frei messen). Gibt (QPointF, eingerastet) zurück."""
        p = self.mapToScene(pos)
        pts = getattr(self, "_snap_pts", None)
        if mods & Qt.AltModifier:
            return p, False
        from .snap import nearest, on_frame
        tol = self.SNAP_PX / max(self.current_scale(), 1e-6)
        hit = nearest(pts, p.x(), p.y(), tol) if pts is not None else None
        if hit is None:          # sonst auf der Kante des Dokumentrahmens einrasten
            hit = on_frame(getattr(self, "_snap_frames", ()), p.x(), p.y(), tol)
        if hit is None:
            return p, False
        return QPointF(*hit), True

    def _show_snap(self, which, pt):
        """Kleines Quadrat am eingerasteten Punkt (which = 0 Anfang, 1 Ende)."""
        from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsItem
        marks = getattr(self, "_snap_marks", None)
        if marks is None:
            marks = self._snap_marks = [None, None]
        it = marks[which]
        if pt is None:
            if it is not None:
                it.hide()
            return
        if it is None or it.scene() is None:
            it = QGraphicsRectItem(-4, -4, 8, 8)
            it.setPen(QPen(QColor(255, 255, 255), 0))
            it.setBrush(QBrush(QColor(230, 0, 126)))
            it.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            it.setZValue(1e6)
            self.scene().addItem(it)
            marks[which] = it
        it.setPos(pt)
        it.show()

    def hide_snaps(self):
        self._show_snap(0, None)
        self._show_snap(1, None)

    @staticmethod
    def _ruler_handles(line):
        """[(Art, Index, QPointF)] – Art 'xy' (Ecke), 'x' (linke/rechte Kante), 'y'."""
        x0, y0, x1, y1 = line
        l, r, t, b = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        cx, cy = (l + r) / 2, (t + b) / 2
        return [("xy", (l, t), QPointF(l, t)), ("xy", (r, t), QPointF(r, t)),
                ("xy", (l, b), QPointF(l, b)), ("xy", (r, b), QPointF(r, b)),
                ("y", (cx, t), QPointF(cx, t)), ("y", (cx, b), QPointF(cx, b)),
                ("x", (l, cy), QPointF(l, cy)), ("x", (r, cy), QPointF(r, cy))]

    def _ruler_hit(self, pos):
        """Anfasser unter der Maus: (Art, fester Gegenpunkt (x, y)) oder None."""
        line = getattr(self, "_ruler_line", None)
        if not line:
            return None
        x0, y0, x1, y1 = line
        l, r, t, b = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        best, bd = None, 9.0
        for kind, (hx, hy), pt in self._ruler_handles(line):
            vp = self.mapFromScene(pt)
            d = math.hypot(vp.x() - pos.x(), vp.y() - pos.y())
            if d <= bd:
                fx = l + r - hx
                fy = t + b - hy
                best, bd = (kind, (fx, fy), (l, t, r, b)), d
        return best

    # ---- Messlineal ----------------------------------------------------------
    def set_ruler(self, line, labels=None):
        """Messrechteck: line = (x0, y0, x1, y1) in Szenenkoordinaten oder None zum Entfernen.
        labels = (Breite-Text, Höhe-Text) – Breite oberhalb, Höhe rechts neben dem Rechteck,
        jeweils so, wie die Seite angezeigt wird (auch gedreht)."""
        from PySide6.QtWidgets import QGraphicsItem, QGraphicsSimpleTextItem
        for it in getattr(self, "_ruler_items", []):
            self.scene().removeItem(it)
        self._ruler_items = []
        self._ruler_line = line
        if line is None:
            return
        x0, y0, x1, y1 = line
        rect = QRectF(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
        # Anfasser an Ecken und Kantenmitten (ziehen = Größe ändern, rastet ein)
        for hp in self._ruler_handles(line):
            h = QGraphicsRectItem(-3.5, -3.5, 7, 7)
            pen = QPen(QColor(0, 120, 215), 1.2)
            pen.setCosmetic(True)
            h.setPen(pen)
            h.setBrush(QBrush(QColor(255, 255, 255)))
            h.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            h.setPos(hp[2])
            h.setZValue(1003)
            self.scene().addItem(h)
            self._ruler_items.append(h)
        for color, width, style in ((QColor(255, 255, 255), 3.5, Qt.SolidLine),
                                    (QColor(0, 120, 215), 1.6, Qt.SolidLine)):
            r = QGraphicsRectItem(rect)
            pen = QPen(color, width, style)
            pen.setCosmetic(True)
            r.setPen(pen)
            r.setBrush(QBrush(QColor(0, 120, 215, 28)))
            r.setZValue(1001)
            self.scene().addItem(r)
            self._ruler_items.append(r)
        if not labels:
            return
        # Ecken des Rechtecks in Bildschirmkoordinaten -> sichtbar oben / rechts
        corners = [rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()]
        vpts = [(self.mapFromScene(c), c) for c in corners]
        top_y = min(p.y() for p, _ in vpts)
        right_x = max(p.x() for p, _ in vpts)
        top = [c for p, c in vpts if abs(p.y() - top_y) <= 1]
        right = [c for p, c in vpts if abs(p.x() - right_x) <= 1]
        mid = lambda pts: QPointF(sum(c.x() for c in pts) / len(pts), sum(c.y() for c in pts) / len(pts))
        for text, anchor, where in ((labels[0], mid(top), "top"), (labels[1], mid(right), "right")):
            t = QGraphicsSimpleTextItem(text)
            f = t.font()
            f.setBold(True)
            t.setFont(f)
            t.setBrush(QBrush(QColor(255, 255, 255)))
            br = t.boundingRect()
            bg = QGraphicsRectItem(br.adjusted(-4, -2, 4, 2))
            bg.setBrush(QBrush(QColor(0, 120, 215, 230)))
            bg.setPen(QPen(Qt.NoPen))
            grp = QGraphicsItemGroup()
            grp.addToGroup(bg)
            grp.addToGroup(t)
            grp.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            grp.setPos(anchor)
            # Beschriftung mittig über bzw. rechts neben der Kante (in Bildschirmpixeln)
            if where == "top":
                grp.setTransform(QTransform().translate(-br.width() / 2, -br.height() - 8))
            else:
                grp.setTransform(QTransform().translate(10, -br.height() / 2))
            grp.setZValue(1002)
            self.scene().addItem(grp)
            self._ruler_items.append(grp)

    # ---- fixierter Messpunkt ----------------------------------------------
    def set_pin(self, x, y):
        if getattr(self, "_pin_item", None) is not None:
            self.scene().removeItem(self._pin_item)
            self._pin_item = None
        if x is None:
            return
        from PySide6.QtGui import QPainterPath
        from PySide6.QtWidgets import QGraphicsItem
        path = QPainterPath()
        for a, b in (((-9, 0), (-3, 0)), ((3, 0), (9, 0)), ((0, -9), (0, -3)), ((0, 3), (0, 9))):
            path.moveTo(*a)
            path.lineTo(*b)
        path.addEllipse(QPointF(0, 0), 5, 5)
        group = QGraphicsItemGroup()
        for color, width in ((QColor(255, 255, 255), 3.5), (QColor(224, 160, 0), 1.6)):
            it = QGraphicsPathItem(path)
            pen = QPen(color, width)
            pen.setCosmetic(True)
            it.setPen(pen)
            group.addToGroup(it)
        group.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        group.setPos(x, y)
        group.setZValue(1000)
        self.scene().addItem(group)
        self._pin_item = group

    # ---- Mauszeiger des gekoppelten Fensters --------------------------------
    def set_remote_cursor(self, x, y):
        if getattr(self, "_remote_item", None) is not None:
            if x is None:
                self.scene().removeItem(self._remote_item)
                self._remote_item = None
            else:
                self._remote_item.setPos(x, y)
            return
        if x is None:
            return
        from PySide6.QtGui import QPainterPath
        from PySide6.QtWidgets import QGraphicsItem
        path = QPainterPath()
        for a, b in (((-12, 0), (-3, 0)), ((3, 0), (12, 0)), ((0, -12), (0, -3)), ((0, 3), (0, 12))):
            path.moveTo(*a)
            path.lineTo(*b)
        group = QGraphicsItemGroup()
        for color, width in ((QColor(255, 255, 255), 3.5), (QColor(0, 150, 220), 1.6)):
            it = QGraphicsPathItem(path)
            pen = QPen(color, width)
            pen.setCosmetic(True)
            it.setPen(pen)
            group.addToGroup(it)
        group.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        group.setPos(x, y)
        group.setZValue(1001)
        self.scene().addItem(group)
        self._remote_item = group

    # ---- Drehung (nur Ansicht) ---------------------------------------------
    def set_rotation(self, deg):
        deg %= 360
        if deg == self.rotation:
            return
        center = self.mapToScene(self.viewport().rect().center())
        self.rotation = deg
        self._apply(self.current_scale())
        if self.fit_mode:
            self.fit()
        else:
            self.centerOn(center)
            self._changed()

    def _apply(self, s):
        t = QTransform()
        t.rotate(self.rotation)
        t.scale(s, s)
        self.setTransform(t)

    def set_image(self, qimage, dpi):
        pm = QPixmap.fromImage(qimage)
        self.pix_item.setPixmap(pm)
        self.pix_item.setScale(72.0 / dpi)

    def clear_image(self):
        self.pix_item.setPixmap(QPixmap())

    def set_boxes(self, boxes):
        """boxes: [(rect_scene(x0,y0,x1,y1), QColor, Qt.PenStyle)]"""
        for it in self.box_group.childItems():
            self.scene().removeItem(it)
        for (x0, y0, x1, y1), color, style in boxes:
            r = QGraphicsRectItem(QRectF(x0, y0, x1 - x0, y1 - y0))
            pen = QPen(color, 1.2, style)
            pen.setCosmetic(True)
            r.setPen(pen)
            self.box_group.addToGroup(r)

    def set_marks(self, rects, focus=True):
        for it in self.mark_group.childItems():
            self.scene().removeItem(it)
        if not rects:
            return
        pen = QPen(QColor(255, 40, 80), 2)
        pen.setCosmetic(True)
        brush = QBrush(QColor(255, 40, 80, 50))
        ux0 = uy0 = 1e18
        ux1 = uy1 = -1e18
        for x0, y0, x1, y1 in rects:
            # Mindestgröße, damit sehr kleine Objekte sichtbar bleiben
            if x1 - x0 < 3:
                cx = (x0 + x1) / 2
                x0, x1 = cx - 1.5, cx + 1.5
            if y1 - y0 < 3:
                cy = (y0 + y1) / 2
                y0, y1 = cy - 1.5, cy + 1.5
            r = QGraphicsRectItem(QRectF(x0, y0, x1 - x0, y1 - y0))
            r.setPen(pen)
            r.setBrush(brush)
            self.mark_group.addToGroup(r)
            ux0, uy0, ux1, uy1 = min(ux0, x0), min(uy0, y0), max(ux1, x1), max(uy1, y1)
        if focus:
            rect = QRectF(ux0, uy0, ux1 - ux0, uy1 - uy0)
            vis = self.mapToScene(self.viewport().rect()).boundingRect()
            if not vis.contains(rect):
                if rect.width() > vis.width() or rect.height() > vis.height():
                    self.fit_rect(rect.adjusted(-20, -20, 20, 20))
                else:
                    self.centerOn(rect.center())

    # ---- Zoom --------------------------------------------------------------
    def current_scale(self):
        t = self.transform()
        return math.hypot(t.m11(), t.m12())

    def fit(self):
        self.fit_mode = True
        if self.page_w and self.page_h:
            self.fitInView(QRectF(0, 0, self.page_w, self.page_h).adjusted(-10, -10, 10, 10),
                           Qt.KeepAspectRatio)
        self._changed()

    def fit_rect(self, rect):
        self.fit_mode = False
        self.fitInView(rect, Qt.KeepAspectRatio)
        self._changed()

    def set_scale(self, s):
        self.fit_mode = False
        s = max(0.01, min(s, 200.0))
        self._apply(s)
        self._changed()

    def zoom_by(self, f):
        self.fit_mode = False
        new = self.current_scale() * f
        if 0.01 <= new <= 200:
            self.scale(f, f)
        self._changed()

    def _changed(self):
        self.zoom_changed.emit(self.current_scale())
        self._dpi_timer.start()

    def _emit_dpi(self):
        dpr = self.devicePixelRatioF()
        self.needs_dpi.emit(self.current_scale() * 72 * dpr)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.fit_mode and not self._fitting:
            self._fitting = True
            try:
                self.fit()
            finally:
                self._fitting = False

    def wheelEvent(self, e):
        # Strg + Mausrad = Zoom, Mausrad = Scrollen (wie in Acrobat)
        if e.modifiers() & Qt.ControlModifier:
            delta = e.angleDelta().y()
            if delta:
                self.zoom_by(1.25 if delta > 0 else 0.8)
            return
        super().wheelEvent(e)

    # ---- Maus --------------------------------------------------------------
    # ---- Text markieren (Werkzeug „T“) --------------------------------------
    def _words(self):
        try:
            return self.words_provider() if self.words_provider else []
        except Exception:
            return []

    def clear_text_selection(self):
        if self._sel_item is not None and self._sel_item.scene() is not None:
            self.scene().removeItem(self._sel_item)
        self._sel_item = None
        self._sel = None
        self._sel_drag = False
        self.text_selected.emit()

    def _set_sel(self, words, a, b):
        from PySide6.QtGui import QPainterPath
        if self._sel_item is None:
            self._sel_item = QGraphicsPathItem()
            self._sel_item.setZValue(900)
            self._sel_item.setPen(QPen(Qt.NoPen))
            self._sel_item.setBrush(QBrush(QColor(43, 108, 212, 85)))
            self.scene().addItem(self._sel_item)
        self._sel = {"words": words, "a": a, "b": b}
        lo, hi = min(a, b), max(a, b)
        path = QPainterPath()
        for w in words[lo:hi + 1]:
            path.addRect(QRectF(w.x0, w.y0, w.x1 - w.x0, w.y1 - w.y0))
        self._sel_item.setPath(path)
        self.text_selected.emit()

    def has_text_selection(self):
        return self._sel is not None and bool(self._sel["words"])

    def selected_text(self):
        from . import text as pagetext
        if not self.has_text_selection():
            return ""
        s = self._sel
        lo, hi = min(s["a"], s["b"]), max(s["a"], s["b"])
        return pagetext.join(s["words"][lo:hi + 1])

    def page_text(self):
        from . import text as pagetext
        return pagetext.join(self._words())

    def select_all_text(self):
        words = self._words()
        if not words:
            return False
        self._set_sel(words, 0, len(words) - 1)
        return True

    def _text_press(self, vpos, clicks):
        from . import text as pagetext
        words = self._words()
        if not words:
            self.clear_text_selection()
            return
        p = self.mapToScene(vpos.toPoint())
        i = pagetext.nearest(words, p.x(), p.y())
        if i < 0:
            return
        if clicks == 2:
            self._set_sel(words, i, i)
            self._sel_drag = False
        elif clicks >= 3:
            self._set_sel(words, *pagetext.line_range(words, i))
            self._sel_drag = False
        else:
            if not words[i].contains(p.x(), p.y(), pad=6):
                self.clear_text_selection()
            self._sel_anchor = (words, i)
            self._sel_drag = True

    def _text_drag(self, vpos):
        from . import text as pagetext
        words, a = self._sel_anchor
        p = self.mapToScene(vpos.toPoint())
        x = min(max(p.x(), 0), self.page_w)
        y = min(max(p.y(), 0), self.page_h)
        b = pagetext.nearest(words, x, y)
        if b >= 0:
            self._set_sel(words, a, b)

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        mods = e.modifiers()
        if (self.tool == "text" and e.button() == Qt.LeftButton
                and not (mods & Qt.ControlModifier)):
            import time
            now = time.monotonic()
            t, lp, n = self._last_click
            from PySide6.QtWidgets import QApplication
            near = (e.position() - lp).manhattanLength() < 6
            n = n + 1 if (now - t) < QApplication.doubleClickInterval() / 1000 and near else 1
            self._last_click = (now, e.position(), n)
            self.setFocus(Qt.MouseFocusReason)
            self._text_press(e.position(), n)
            e.accept()
            return
        if e.button() == Qt.RightButton:
            self._rpress = pos
            e.accept()
            return
        if e.button() == Qt.LeftButton and not (mods & Qt.ControlModifier
                                                 and mods & Qt.ShiftModifier):
            # Anfasser des Messrechtecks (Strg+Umschalt zieht dagegen immer ein neues auf)
            hit = self._ruler_hit(pos)
            if hit is not None:
                self._ruler_edit = hit
                e.accept()
                return
        if (e.button() == Qt.LeftButton and mods & Qt.ControlModifier
                and mods & Qt.ShiftModifier):
            # Messlineal: Strg + Umschalt + Ziehen (rastet an Knotenpunkten ein)
            self._ruler_origin, snapped = self._snapped(pos, mods)
            self._show_snap(0, self._ruler_origin if snapped else None)
            self._show_snap(1, None)
            e.accept()
            return
        if e.button() == Qt.LeftButton and (self.tool == "zoom"
                                            or e.modifiers() & Qt.ControlModifier):
            # Lupe: Rahmen aufziehen (Lupen-Werkzeug oder Strg + Ziehen)
            self._rb_origin = pos
            self._rb.setGeometry(QRect(pos, QSize()))
            self._rb.show()
            e.accept()
            return
        self._press_pos = pos if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def _snap_axis(self, pos, mods, axis):
        """Kante ziehen: nur x bzw. y an einem Knotenpunkt ausrichten (nächster Knoten,
        der in dieser Achse innerhalb der Fangweite liegt)."""
        p = self.mapToScene(pos)
        pts = getattr(self, "_snap_pts", None)
        if pts is None or len(pts) == 0 or mods & Qt.AltModifier:
            return p, None
        tol = self.SNAP_PX / max(self.current_scale(), 1e-6)
        k = 0 if axis == "x" else 1
        v = p.x() if axis == "x" else p.y()
        d = abs(pts[:, k] - v)
        ok = d <= tol
        if not ok.any():
            return p, None
        import numpy as np
        other = abs(pts[:, 1 - k] - (p.y() if axis == "x" else p.x()))
        idx = np.where(ok)[0]
        j = idx[int(np.argmin(d[idx] * 1000 + other[idx]))]
        node = QPointF(float(pts[j, 0]), float(pts[j, 1]))
        snapped = QPointF(node.x(), p.y()) if axis == "x" else QPointF(p.x(), node.y())
        return snapped, node

    def _edit_rect(self, pos, mods):
        kind, (fx, fy), (l, t, r, b) = self._ruler_edit
        self._show_snap(0, None)
        if kind in ("x", "y"):               # nur Breite bzw. nur Höhe ändern
            p, node = self._snap_axis(pos, mods, kind)
            self._show_snap(1, node)
            return (fx, t, p.x(), b) if kind == "x" else (l, fy, r, p.y())
        p, snapped = self._snapped(pos, mods)
        self._show_snap(1, p if snapped else None)
        return fx, fy, p.x(), p.y()

    def mouseDoubleClickEvent(self, e):
        if self.tool == "text" and e.button() == Qt.LeftButton:
            self.mousePressEvent(e)          # 2. Klick kommt als Doppelklick
            return
        super().mouseDoubleClickEvent(e)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self.tool == "text" and self._sel_drag and e.buttons() & Qt.LeftButton:
            self._text_drag(e.position())
            p = self.mapToScene(pos)
            self.mouse_moved.emit(p.x(), p.y())
            return
        if getattr(self, "_ruler_edit", None) is not None:
            self.measured.emit(*self._edit_rect(pos, e.modifiers()), False)
            p = self.mapToScene(pos)
            self.mouse_moved.emit(p.x(), p.y())
            return
        if getattr(self, "_ruler_line", None) and not e.buttons():
            hit = self._ruler_hit(pos)
            if hit is not None:
                shape = {"x": Qt.SizeHorCursor, "y": Qt.SizeVerCursor}.get(hit[0], Qt.SizeAllCursor)
                self.viewport().setCursor(shape)
                self._hover_handle = True
            elif getattr(self, "_hover_handle", False):
                self._hover_handle = False
                self.set_tool(self.tool)          # Cursor des Werkzeugs wiederherstellen
        if getattr(self, "_ruler_origin", None) is not None:
            p, snapped = self._snapped(pos, e.modifiers())
            self._show_snap(1, p if snapped else None)
            o = self._ruler_origin
            self.measured.emit(o.x(), o.y(), p.x(), p.y(), False)
            self.mouse_moved.emit(p.x(), p.y())
            return
        if self._rb_origin is not None:
            self._rb.setGeometry(QRect(self._rb_origin, pos).normalized())
        else:
            super().mouseMoveEvent(e)
        p = self.mapToScene(pos)
        self.mouse_moved.emit(p.x(), p.y())

    def mouseReleaseEvent(self, e):
        pos = e.position().toPoint()
        if self.tool == "text" and e.button() == Qt.LeftButton and self._sel_drag:
            self._sel_drag = False
            e.accept()
            return
        if e.button() == Qt.RightButton:
            rp = getattr(self, "_rpress", None)
            self._rpress = None
            if rp is not None and (pos - rp).manhattanLength() <= 8:
                if self.tool == "text":
                    self.text_menu.emit(self.viewport().mapToGlobal(pos))
                else:
                    p = self.mapToScene(pos)
                    self.right_clicked.emit(p.x(), p.y())
            e.accept()
            return
        if getattr(self, "_ruler_edit", None) is not None and e.button() == Qt.LeftButton:
            rect = self._edit_rect(pos, e.modifiers())
            self._ruler_edit = None
            self.measured.emit(*rect, True)
            e.accept()
            return
        if getattr(self, "_ruler_origin", None) is not None and e.button() == Qt.LeftButton:
            p, snapped = self._snapped(pos, e.modifiers())
            self._show_snap(1, p if snapped else None)
            o = self._ruler_origin
            self._ruler_origin = None
            self.measured.emit(o.x(), o.y(), p.x(), p.y(), True)
            e.accept()
            return
        if self._rb_origin is not None and e.button() == Qt.LeftButton:
            rect = QRect(self._rb_origin, pos).normalized()
            self._rb.hide()
            self._rb_origin = None
            if rect.width() > 6 and rect.height() > 6:
                self.fit_rect(self.mapToScene(rect).boundingRect())
            elif self.tool == "zoom":
                self.zoom_at(pos, 0.5 if e.modifiers() & Qt.AltModifier else 2.0)
            e.accept()
            return
        super().mouseReleaseEvent(e)
        if (self._press_pos is not None and e.button() == Qt.LeftButton
                and (pos - self._press_pos).manhattanLength() <= CLICK_TOLERANCE):
            p = self.mapToScene(pos)
            self.clicked.emit(p.x(), p.y())
        self._press_pos = None
        if self.tool == "hand":
            self.viewport().unsetCursor()

    def zoom_at(self, view_pos, factor):
        """Um Faktor zoomen, Punkt unter der Maus bleibt an seiner Stelle."""
        self.fit_mode = False
        new = self.current_scale() * factor
        if not (0.01 <= new <= 200):
            return
        before = self.mapToScene(view_pos)
        anchor = self.transformationAnchor()
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.scale(factor, factor)
        self.setTransformationAnchor(anchor)
        delta = self.mapFromScene(before) - view_pos
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + delta.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + delta.y())
        self._changed()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.mouse_left.emit()

    # ---- Drag & Drop -------------------------------------------------------
    def dragEnterEvent(self, e):  # noqa: D401
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile()]
        from .imagedoc import is_image
        paths = [p for p in paths if p.lower().endswith(".pdf") or is_image(p)]
        if paths:
            self.files_dropped.emit(paths)


def pil_to_qimage(im):
    im = im.convert("RGB")
    w, h = im.size
    data = im.tobytes("raw", "RGB")
    qi = QImage(data, w, h, 3 * w, QImage.Format_RGB888)
    return qi.copy()
