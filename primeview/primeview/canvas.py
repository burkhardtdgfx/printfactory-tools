"""Seitenansicht: Einzelseite, fortlaufend oder Doppelseite – Rendern nach Bedarf."""
import math

import os

from PySide6.QtCore import Qt, QRectF, QTimer, Signal, QPointF, QRect, QSize, QThread
import threading
import time

from PySide6.QtGui import (QBrush, QColor, QPainter, QPixmap, QTransform, QPen, QPainterPath,
                           QCursor)
from PySide6.QtWidgets import (QGraphicsColorizeEffect, QGraphicsView, QGraphicsScene, QGraphicsRectItem,
                               QGraphicsPixmapItem, QFrame, QLabel, QGraphicsPathItem,
                               QApplication, QRubberBand)

from . import text as pagetext
from . import boxes as pboxes
from .render import MAX_PIXELS, snap_clip
from .guides import GuideMixin

GAP = 14.0          # Abstand zwischen Seiten (pt)
MARGIN = 18.0       # Rand um die Seiten beim Einpassen (pt)
TRIM_COLOR = QColor(0, 150, 220)     # Endformat-Rahmen in der Anzeige „ganze Seite“

_canvas_ids = iter(range(1, 10 ** 9))

# Umrissfarben wie in ProofView: (Ebene, Farbe nur Umrisse, Farbe über der Seite, Breite px)
OUTLINE_STYLE = [("base", QColor(30, 30, 30), QColor(0, 80, 255, 210), 0.8),
                 ("images", QColor(120, 120, 120), QColor(0, 80, 255, 160), 0.8),
                 ("spot", QColor(255, 140, 0), QColor(255, 140, 0), 2.0),
                 ("finish", QColor(0, 180, 200), QColor(0, 180, 200), 2.4),
                 ("cut", QColor(230, 0, 126), QColor(230, 0, 126), 2.6),
                 ("double", QColor(255, 32, 32, 200), QColor(255, 32, 32, 200), 6.0),
                 ("hidden", QColor(70, 170, 255), QColor(70, 170, 255), 1.4)]   # 218: Farbe „nicht drucken“, gestrichelt


# Ansicht „Lack / Weiß“: Flächen wie in ProofView (Weiß mint, Lack rosa), halbtransparent
FINISH_GRAY = QColor(150, 150, 150)
FINISH_FILL = [("_white", QColor(122, 222, 214, 150)), ("_varnish", QColor(244, 171, 183, 150))]


def magnifier_cursor(minus=False):
    """Lupen-Mauszeiger wie in ProofView (mit + bzw. −)."""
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


class _SnapObj:
    __slots__ = ("geom", "idx")

    def __init__(self, geom, idx):
        self.geom, self.idx = geom, idx


class _SnapPage:
    """Objekte der Seite plus Schneidekonturen (Linien) als Fangziele (249)."""

    def __init__(self, po, units):
        self.objs = list(po.objs)
        for n, u in enumerate(units or []):
            g = u.get("line")
            if g is not None and not g.is_empty:
                self.objs.append(_SnapObj(g, -100 - n))


def _closed_area(line):
    """Fläche der geschlossenen Linienzüge einer Konturlinie (Datei) oder None."""
    if line is None:
        return None
    try:
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        polys = []
        for ln in getattr(line, "geoms", [line]):
            cs = list(ln.coords)
            if len(cs) >= 4 and abs(cs[0][0] - cs[-1][0]) < 0.5 and abs(cs[0][1] - cs[-1][1]) < 0.5:
                pg = Polygon(cs).buffer(0)
                if not pg.is_empty:
                    polys.append(pg)
        return unary_union(polys) if polys else None
    except Exception:
        return None


def page_bg_brush(mode):
    """Pinsel der leeren Seite bis zum fertigen Bild – wie der gerenderte Hintergrund (render.page_bg_image)."""
    from .render import PAGE_BG_GRAY, CHECKER_MM, CHECKER_RGB
    if mode == "gray":
        return QBrush(QColor(PAGE_BG_GRAY, PAGE_BG_GRAY, PAGE_BG_GRAY))
    if mode == "checker":
        sq = CHECKER_MM * 72.0 / 25.4
        n = 16
        pm = QPixmap(2 * n, 2 * n)
        pm.fill(QColor(*(CHECKER_RGB[0],) * 3))
        p = QPainter(pm)
        dark = QColor(*(CHECKER_RGB[1],) * 3)
        p.fillRect(n, 0, n, n, dark)
        p.fillRect(0, n, n, n, dark)
        p.end()
        b = QBrush(pm)
        b.setTransform(QTransform.fromScale(sq / n, sq / n))
        return b
    return QBrush(QColor(255, 255, 255))


class PageItem(QGraphicsRectItem):
    def __init__(self, ref, w, h, box=None, frame=None, spot=False, page_rect=None):
        super().__init__(0, 0, w, h)
        self.page_rect = page_rect  # Ansicht „Alles“ (202): eigentliche Seite (MediaBox) in der erweiterten Anzeige
        self.ref = ref
        self.box = box
        self.spot = spot            # Spotfarben mit Bibliothekswerten
        self.gen = 0                # Stand der Anzeige-Dateien (ersetzte Farben)
        self.w, self.h = w, h
        self.setBrush(QBrush(QColor(255, 255, 255)))
        self.setPen(QPen(QColor(0, 0, 0, 60), 0))
        self.base = QGraphicsPixmapItem(self)
        self.base.setTransformationMode(Qt.SmoothTransformation)
        self.tile = QGraphicsPixmapItem(self)
        self.tile.setTransformationMode(Qt.SmoothTransformation)
        self.base_scale = None      # Auflösung des Grundbilds (px je pt)
        self.tile_info = None       # (Skala, Ausschnitt)
        self.tile_stale = False     # Detailbild aus dem vorigen Stand (bis das neue Grundbild da ist)
        self.frame = None
        self.outline_key = None     # angezeigte Umrisse (Schlüssel im OutlineWorker)
        self.outline_items = []
        self.cut_key = None         # angezeigte Hervorhebung der Schneidekonturen (Schlüssel im CutLineWorker)
        self.cut_polys = []         # deren Linienzüge (Seitenkoordinaten wie angezeigt)
        self.cut_items = []
        if frame is not None:       # Endformat (TrimBox) als dünne Linie
            x0, y0, x1, y1 = frame
            self.frame = QGraphicsRectItem(x0, y0, x1 - x0, y1 - y0, self)
            pen = QPen(TRIM_COLOR, 1)
            pen.setCosmetic(True)
            self.frame.setPen(pen)
            self.frame.setBrush(Qt.NoBrush)
            self.frame.setZValue(5)
        self.desk = None
        if page_rect is not None:   # Fläche außerhalb der Seite abgedunkelt, Seitenrand als Linie (202)
            x0, y0, x1, y1 = page_rect
            pp = QPainterPath()
            pp.setFillRule(Qt.OddEvenFill)
            pp.addRect(0, 0, w, h)
            pp.addRect(x0, y0, x1 - x0, y1 - y0)
            self.desk = QGraphicsPathItem(pp, self)
            self.desk.setBrush(QColor(60, 66, 76, 70))
            pen = QPen(QColor(90, 90, 90, 200), 1)
            pen.setCosmetic(True)
            self.desk.setPen(Qt.NoPen)
            self.desk.setZValue(4)
            edge = QGraphicsRectItem(x0, y0, x1 - x0, y1 - y0, self)
            edge.setPen(pen)
            edge.setBrush(Qt.NoBrush)
            edge.setZValue(4.5)

    def set_base(self, qimg, scale):
        if self.tile_stale:                     # altes Detailbild passt nicht mehr zum neuen Stand
            self.drop_tile()
        self.base.setPixmap(QPixmap.fromImage(qimg))
        # Bild genau auf die Seite legen (ganze Pixel je Achse, siehe render.grid_scale)
        self.base.setTransform(QTransform.fromScale(self.w / max(qimg.width(), 1), self.h / max(qimg.height(), 1)))
        self.base_scale = scale

    def set_tile(self, qimg, scale, clip):
        self.tile_stale = False
        self.tile.setPixmap(QPixmap.fromImage(qimg))
        clip, _n = snap_clip(clip, self.w, self.h, scale)     # wie beim Rendern auf das Pixelraster gelegt
        self.tile.setTransform(QTransform.fromScale((clip[2] - clip[0]) / max(qimg.width(), 1),
                                                    (clip[3] - clip[1]) / max(qimg.height(), 1)))
        self.tile.setPos(clip[0], clip[1])
        self.tile.setVisible(self.base.isVisible())    # „nur Umrisse“: Seitenbild bleibt aus
        self.tile_info = (scale, clip)

    def drop_tile(self):
        self.tile.setPixmap(QPixmap())
        self.tile_info = None
        self.tile_stale = False

    def patch_image(self, kind, qimg, scale, clip):
        """Teilbild (224, Stufe 2) ins vorhandene Grund- bzw. Detailbild einsetzen – gleiche Auflösung, auf dasselbe
        Pixelraster gelegt (render.snap_clip). Rückgabe True, wenn eingesetzt."""
        from .render import grid_scale
        sclip, _n = snap_clip(clip, self.w, self.h, scale)
        sx, sy = grid_scale(self.w, self.h, scale)
        px, py = int(round(sclip[0] * sx)), int(round(sclip[1] * sy))
        if kind == "pbase":
            if self.base_scale is None or abs(self.base_scale - scale) > 1e-9:
                return False
            target = self.base
        else:
            if not self.tile_info or abs(self.tile_info[0] - scale) > 1e-9 or self.tile_stale:
                return False
            tc = self.tile_info[1]
            px -= int(round(tc[0] * sx))
            py -= int(round(tc[1] * sy))
            target = self.tile
        pm = target.pixmap()
        if pm.isNull():
            return False
        p = QPainter(pm)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.drawImage(px, py, qimg)
        p.end()
        target.setPixmap(pm)
        return True

    def _set_gray(self, on):
        """Ansicht „Lack / Weiß“: Seitenbild in reinem Grau, aufgehellt auf 150–255 (wie ProofView)."""
        if bool(on) == getattr(self, "_gray", False):
            return
        self._gray = bool(on)
        for it in (self.base, self.tile):
            if on:
                eff = QGraphicsColorizeEffect()
                eff.setColor(FINISH_GRAY)       # Graustufen, dann mit diesem Grau aufgehellt („Screen“)
                eff.setStrength(1.0)
                it.setGraphicsEffect(eff)
            else:
                it.setGraphicsEffect(None)

    def set_outline(self, key, layers, only):
        """Umrisse anzeigen (layers: {Ebene: [(geschlossen, Punkte)]}) bzw. entfernen (None).
        only: True = nur Umrisse, False = über der Seite, "finish" = Ansicht Lack / Weiß (Seite
        in reinem Grau aufgehellt, Lack rosa und Weiß mint als Flächen, Schneidekonturen als Linie, doppelte Konturen rot)."""
        finish = only == "finish"
        only = only is True
        for it in self.outline_items:
            if it.scene() is not None:
                it.scene().removeItem(it)
        self.outline_items = []
        self.outline_key = key
        self.base.setVisible(not (layers is not None and only))
        self.tile.setVisible(not (layers is not None and only))
        self._set_gray(finish and layers is not None)
        if layers is None:
            return
        if finish:
            for fkey, col0 in FINISH_FILL:
                for eo, subs, *tt in layers.get(fkey) or ():
                    col = QColor(col0)
                    if tt and tt[0] is not None and tt[0] < 0.999:      # 284: Tonwert sichtbar abstufen
                        col.setAlpha(max(25, int(round(col0.alpha() * float(tt[0])))))
                    path = QPainterPath()
                    path.setFillRule(Qt.OddEvenFill if eo else Qt.WindingFill)
                    for pts in subs:
                        path.moveTo(*pts[0])
                        for p in pts[1:]:
                            path.lineTo(*p)
                        path.closeSubpath()
                    it = QGraphicsPathItem(path, self)
                    it.setPen(QPen(Qt.NoPen))
                    it.setBrush(col)
                    it.setZValue(2.8)
                    self.outline_items.append(it)
        for name, c_only, c_over, width in OUTLINE_STYLE:
            polys = layers.get(name) or ()
            if not polys or (finish and name not in ("cut", "double")):
                continue
            path = QPainterPath()
            for closed, pts in polys:
                path.moveTo(*pts[0])
                for p in pts[1:]:
                    path.lineTo(*p)
                if closed:
                    path.closeSubpath()
            it = QGraphicsPathItem(path, self)
            pen = QPen(c_only if only else c_over, width)
            if name == "hidden":
                pen.setStyle(Qt.DashLine)
            pen.setCosmetic(True)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            it.setPen(pen)
            it.setBrush(Qt.NoBrush)
            it.setZValue(3)
            self.outline_items.append(it)

    def release(self):
        self.base.setPixmap(QPixmap())
        self.base_scale = None
        self.drop_tile()

    def set_cutlines(self, key, polys):
        """Schneidekonturen deutlich über dem Seitenbild (Punkt 87, nur Anzeige): kosmetische Linie mit fester
        Bildschirmbreite in Magenta mit weißem Saum, unabhängig vom Zoom; liegt über allen Objekten."""
        for gi in self.cut_items:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self.cut_items = []
        self.cut_key = key
        self.cut_polys = list(polys or [])
        if not self.cut_polys:
            return
        path, red, flex = QPainterPath(), QPainterPath(), QPainterPath()
        for pts in self.cut_polys:
            if len(pts) < 2:
                continue
            sub = QPainterPath(QPointF(*pts[0]))
            for q in pts[1:]:
                sub.lineTo(QPointF(*q))
            (red if isinstance(pts, OpenPts) else flex if isinstance(pts, FlexPts) else path).addPath(sub)
        for col, w, z in ((CUT_HALO, CUT_HALO_W, 9.0), (CUT_LINE, CUT_LINE_W, 9.5)):
            gi = PixelLineItem(path, col, w, self)
            gi.setZValue(z)
            self.cut_items.append(gi)
        if not flex.isEmpty():                  # Flex-cut (Thru-cut, Punkt 259) in eigener Farbe
            for col, w, z in ((CUT_HALO, CUT_HALO_W, 9.0), (CUT_FLEX, CUT_LINE_W, 9.5)):
                gi = PixelLineItem(flex, col, w, self)
                gi.setZValue(z)
                self.cut_items.append(gi)
        if not red.isEmpty():                   # offene Schneidelinien rot darüber (Punkt 146)
            for col, w, z in ((CUT_HALO, CUT_HALO_W, 9.6), (CUT_OPEN, CUT_LINE_W, 9.7)):
                gi = PixelLineItem(red, col, w, self)
                gi.setZValue(z)
                self.cut_items.append(gi)


# Hervorhebung der Schneidekonturen in der Normalansicht (Punkt 87); Breiten in GERÄTEPIXELN (seit 1.8.41, Punkt 93)
CUT_LINE = QColor(240, 0, 135)
CUT_OPEN = QColor(230, 20, 20)          # offene Schneidelinie (schließt nicht, Punkt 146)


CUT_FLEX = QColor(0, 165, 75)           # Flex-cut-Kontur (Thru-cut, seit 1.16.0, Punkt 259)


class OpenPts(list):
    """Linienzug einer offenen Schneidelinie (rot hervorgehoben)."""


class FlexPts(list):
    """Linienzug einer Flex-cut-Kontur (grün hervorgehoben, auch offen – Abrisslinie)."""
CUT_LINE_W = 3                          # 299: eine Stufe deutlicher (bis 1.16.9: 2 px, Saum 4 px, 170)
CUT_HALO = QColor(255, 255, 255, 215)
CUT_HALO_W = 6


class PixelLineItem(QGraphicsPathItem):
    """Kosmetische Linie in ganzen Gerätepixeln ohne Kantenglättung (Punkt 93): waagerechte und senkrechte Kanten sind
    bei jedem Zoom und jeder Windows-Skalierung gleich dick (mit Glättung wechselte eine 1,5-px-Linie je nach Lage zum
    Pixelraster zwischen einem und zwei Pixeln)."""

    def __init__(self, path, color, dev_px, parent=None, dash=False):
        super().__init__(path, parent)
        self._color = QColor(color)
        self._dev = int(dev_px)
        self._dash = bool(dash)
        pen = QPen(self._color, self._dev)           # für boundingRect (großzügig)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setBrush(Qt.NoBrush)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def paint(self, painter, option, widget=None):
        try:
            dpr = float(painter.device().devicePixelRatioF())
        except Exception:
            dpr = 1.0
        dpr = dpr if dpr > 0 else 1.0
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, False)
        pen = QPen(self._color, self._dev / dpr)
        pen.setCosmetic(True)
        pen.setJoinStyle(Qt.MiterJoin)
        pen.setCapStyle(Qt.SquareCap)
        if self._dash:
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern([2.0, 1.5])           # in Linienbreiten: 8 px Strich, 6 px Lücke (bei 4 px)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self.path())
        painter.restore()


MAX_BASE_PIXELS = 8e6      # 279: Grundbild der Seite höchstens 8 Mio. Pixel – Schärfe bei hohem Zoom kommt aus dem Ausschnitt


class CutLineWorker(QThread):
    """Berechnet die Linien der Schneidekonturen je Seite im Hintergrund (neueste Aufträge zuerst, Ergebnisse im
    Speicher). Ein Auftrag ist eine Funktion ohne Argumente; Fehler werden nicht gespeichert (nächster Versuch)."""
    done = Signal(object, object)        # key, data

    MAX_CACHE = 120

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cond = threading.Condition()
        self._jobs = {}
        self._seq = 0
        self._stop = False
        self.cache = {}
        self._order = []

    def get(self, key):
        with self._cond:
            return self.cache.get(key)

    def request(self, key, fn):
        with self._cond:
            if key in self.cache or key in self._jobs:
                return
            self._seq += 1
            self._jobs[key] = (self._seq, fn)
            self._cond.notify()

    def clear(self):
        with self._cond:
            self.cache.clear()
            self._order.clear()
            self._jobs.clear()

    def stop(self):
        with self._cond:
            self._stop = True
            self._cond.notify()
        self.wait(5000)

    def run(self):
        while True:
            with self._cond:
                while not self._jobs and not self._stop:
                    self._cond.wait()
                if self._stop:
                    return
                key = max(self._jobs, key=lambda k: self._jobs[k][0])
                _s, fn = self._jobs.pop(key)
            try:
                data = fn()
            except Exception:
                data = None
            if data is None:
                continue
            with self._cond:
                self.cache[key] = data
                self._order.append(key)
                while len(self._order) > self.MAX_CACHE:
                    self.cache.pop(self._order.pop(0), None)
            self.done.emit(key, data)


class PageCanvas(GuideMixin, QGraphicsView):
    current_changed = Signal(int)          # Index in doc.pages
    zoom_changed = Signal(float)           # Zoom in % (100 % = echte Größe)
    view_scrolled = Signal()
    files_dropped = Signal(list)
    text_selected = Signal()               # Textauswahl geändert
    obj_selection_changed = Signal()       # Objektauswahl geändert (Werkzeug „Objekte auswählen“)
    cut_selection_changed = Signal()       # markierte Schneidekonturen geändert (Werkzeug „Objekte auswählen“)
    crop_changed = Signal()                # Beschneiden: Rahmen geändert
    crop_apply = Signal()                  # Beschneiden: Enter
    outline_shown = Signal(object, object)  # Umrisse einer Seite angezeigt (Schlüssel, Daten)
    poly_finished = Signal(bool)           # Vieleck der Schneidekontur: Enter (True) bzw. Esc (False)
    poly_changed = Signal()
    nodes_finished = Signal(bool)          # Knoten bearbeiten (seit 1.12.0): Enter (True) bzw. Esc (False)
    xform_done = Signal(object)            # Verschieben/Skalieren/Drehen mit der Maus (seit 1.13.0): {"uid", "T"}
    obj_nudge = Signal(float, float)       # Pfeiltasten bei Objektauswahl (seit 1.13.0): Schritte x, y (Faktor eingerechnet)
    draw_done = Signal(object)             # Rechteck/Ellipse aufgezogen (seit 1.13.0): {"uid", "kind", "rect"}
    measure_changed = Signal(str)          # Messwerkzeug (seit 1.13.2): Text für die Statuszeile, "" = aus
    measure_requested = Signal()           # Messen per Strg+Umschalt begonnen: Knopf „Messen“ einschalten (250)
    anchor_changed = Signal(str)           # Bezugspunkt per Klick auf einen Griff (seit 1.13.1): "xf" | "crop"
    node_edit_requested = Signal()         # Strg+Doppelklick auf ein Objekt: Knoten bearbeiten (189, seit 1.15.0)
    box_edit_requested = Signal(object, int)  # Doppelklick auf Behälter/Bildrahmen: Inhalt bearbeiten (210 Stufe 2)
    box_edit_ended = Signal()              # Inhalt bearbeiten beendet (Klick daneben)
    obj_key = Signal(str)                  # Taste der Objektauswahl: Ausrichten (L/R/T/B/C/E/P) bzw. Anordnen

    def __init__(self, worker, parent=None):
        super().__init__(parent)
        self.cid = next(_canvas_ids)
        self.worker = worker
        self.worker.done.connect(self._on_done)
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.setFrameShape(QFrame.NoFrame)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setAcceptDrops(True)
        self.doc = None
        self.mode = "continuous"
        self.cover_single = True
        self.single_index = 0
        self.items = []
        self.z = 1.0                        # Bildschirm-Pixel je pt
        self.fit = "page"                   # "page" | "width" | None
        self._current = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._update_renders)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.horizontalScrollBar().valueChanged.connect(self._on_scroll)
        self.set_background(QColor(60, 62, 66))
        # kleines „aktiv“-Symbol für den Vergleich (liegt über der Ansicht, nicht auf der Seite)
        self._badge = QLabel("● aktiv", self.viewport())
        self._badge.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._badge.setStyleSheet("QLabel { background: rgba(0,0,0,0.38); color: rgba(255,255,255,0.85);"
                                  " border-radius: 8px; padding: 1px 7px; font-size: 11px; }")
        self._badge.adjustSize()
        self._badge.hide()
        self._badge_corner = "right"
        # Text markieren
        self.text_mode = False
        self._sel = None            # dict(item, words, a, b)
        self._sel_drag = False
        self._last_click = (0.0, QPointF(), 0)   # Zeit, Position, Klickzahl
        # Lupe: Rahmen aufziehen (Werkzeug oder Strg + Ziehen)
        self.zoom_tool = False
        self._rb = QRubberBand(QRubberBand.Rectangle, self.viewport())
        self._rb_origin = None
        self._cur_zoom_in = magnifier_cursor(False)
        self._cur_zoom_out = magnifier_cursor(True)
        # Objekte auswählen
        self.select_tool = False
        self._osel = None           # {"uid", "idx": set} – Auswahl auf einer Seite
        self._osel_items = []
        self._box_edit = None                  # 210 Stufe 2: {"uid", "members", "hole", "frames", "items"}
        self.box_hit = None                    # Rückruf (PageItem, Objektnummer) → True: Behälter/Bildrahmen
        self._csel = None           # {"uid", "ids": set} – markierte Schneidekonturen (cut_units) einer Seite
        self._xf_cut = None         # 248: markierte Schneidekonturen mit Griffen {"uid", "ids"} (statt Objekten)
        self._sel_last = None       # 254: zuletzt angeklicktes Element ("obj", Nummer) bzw. ("cut", Kontur-id)
        self._csel_items = []
        self._osel_press = None     # (Position, Modifikatoren) beim Drücken
        self._osel_rb = False
        # Beschneiden (Rahmen)
        self.crop_tool = False
        self.crop_ratio = False     # Seitenverhältnis beim Ziehen beibehalten
        self.crop_snap = True       # Einrasten an Seite, Inhalt und Objekten (Alt: aus)
        self._crop = None           # {"uid", "r": QRectF in Seitenkoordinaten (pt, wie angezeigt)}
        self._crop_items = []
        self._crop_drag = None      # (Modus, Startpunkt, Startrahmen)
        self._crop_snaps = {}       # uid -> (xs, ys)
        # Vieleck einer Schneidekontur bearbeiten (Punkte ziehen, einfügen, entfernen, einrasten)
        self._poly = None           # {"uid", "pts": [[x, y]…] (Seitenkoordinaten wie angezeigt), "snaps", "drag", "hover"}
        self._nodes = None          # nodeedit.NodeEditor beim Knoten bearbeiten (seit 1.12.0)
        self._xf_mode = "scale"     # Griffe der Auswahl (seit 1.13.0): "scale" bzw. "rotate"
        self._xf_drag = None
        self._suppress_ctx = False          # Rechtsklick während des Ziehens: kein Kontextmenü (192)
        self._xf_R = None           # Rahmen der Auswahl (Seitenkoordinaten wie angezeigt)
        self._xf_pivot = None       # frei gesetzter Drehpunkt (Punkt 174) – bleibt bis Doppelklick/Bezugspunkt
        self._xf_pivot_page = None  # Seitennummer, zu der der Drehpunkt gehört
        self.lock_fn = None         # (PageItem, Auswahl) -> gesperrt? (Punkt 171, setzt das Hauptfenster)
        self.measure_tool = False   # Messwerkzeug (Punkt 172)
        self._meas = None           # {"uid", "r": QRectF (Seitenkoordinaten wie angezeigt), "drag", "mark"}
        self._meas_items = []
        self._xf_handles = []       # [(Art, Index, QPointF)]
        self._xf_preview = None     # Matrix der Vorschau (Pfeiltasten)
        self.snap_on = True
        self.snap_dyn = True        # 336: dynamische Hilfslinien an Kanten/Mitten anderer Objekte
        self._snapper = None        # (Schlüssel, snap.SnapBase, po) – je Seitenfassung (225)
        self._guides_init()         # 320: Lineale und Hilfslinien
        self._hold_hover = None     # Fangpunkt der Auswahl unter dem Mauszeiger (225)
        self._patch_next = {}       # uid -> (alte Rechtecke, neue Objektnummern): Teilbild statt ganzer Seite (224)
        self._patch_seq = 0
        self._ph = None             # Sofortanzeige nach dem Loslassen (224, Stufe 1)
        self._hold_items = []
        self.draw_tool = None       # "rect" | "ellipse" | "line" (268) | None
        self.xf_anchor = (0.0, 0.0)  # Bezugspunkt der Auswahl (seit 1.13.1, Punkt 166): Anteil am Rahmen
        self.crop_anchor = (0.0, 0.0)
        self._draw = None
        self._poly_items = []
        # Umrisse
        self.outlines = None        # outline.OutlineWorker (gemeinsam für beide Ansichten)
        self.cutlines = None        # CutLineWorker (gemeinsam für beide Ansichten)
        self.cut_highlight = True   # Schneidekonturen in der Normalansicht hervorheben (Punkt 87)
        self.outline_mode = None    # None | outline.PLAIN | OVER | CUT | CUT_OVER
        self.page_bg = "white"      # Seitenhintergrund: white | gray | checker (Punkt 135, seit 1.9.12)
        self.cut_opts = {}

    def set_badge(self, visible, corner="right"):
        """corner: 'right' = oben rechts (linke Ansicht), 'left' = oben links (rechte Ansicht)."""
        self._badge_corner = corner
        self._badge.setVisible(visible)
        self._place_badge()

    def _place_badge(self):
        b = self._badge
        b.adjustSize()
        m = 8
        x = self.viewport().width() - b.width() - m if self._badge_corner == "right" else m
        b.move(max(0, x), m)
        b.raise_()

    # ------------------------------------------------------------------
    def set_background(self, col):
        self.setBackgroundBrush(QBrush(col))

    def px_per_pt_100(self):
        return self.logicalDpiX() / 72.0

    def zoom_percent(self):
        return self.z / self.px_per_pt_100() * 100.0

    def set_document(self, doc, keep_view=False):
        self.doc = doc
        self.rebuild(keep_view=keep_view)

    def set_mode(self, mode, cover_single=None):
        if cover_single is not None:
            self.cover_single = cover_single
        cur = self._current
        self.mode = mode
        if mode == "single":
            self.single_index = cur
        self.rebuild()
        self.goto(cur)

    # ------------------------------------------------------------------
    def _rows(self):
        n = len(self.doc.pages) if self.doc else 0
        if n == 0:
            return []
        if self.mode == "single":
            i = max(0, min(self.single_index, n - 1))
            return [[i]]
        if self.mode == "spread":
            rows, i = [], 0
            if self.cover_single:
                rows.append([0])
                i = 1
            while i < n:
                rows.append(list(range(i, min(i + 2, n))))
                i += 2
            return rows
        return [[i] for i in range(n)]

    def _add_holes(self, it):
        """312: Bohrmarken der Seite (Einstellung, keine Objekte) als nicht wählbare Linien über der Seite."""
        spec = getattr(self.doc, "page_holes", {}).get(it.ref.uid)
        if not spec:
            return
        try:
            from . import holes, objsel
            po = objsel.empty_page(self.doc.sources[it.ref.src].path, it.ref.index)
            box, rot = holes.page_box(po.info)
            mp = po.mapper(it.box, it.ref.rot)
            sh = holes.shapes(box, (rot + it.ref.rot) % 360, spec)
        except Exception:
            return
        if not sh:
            return
        pp = QPainterPath()
        for (cx, cy), r, h in sh:
            x, y = mp((cx, cy))
            pp.addEllipse(QPointF(x, y), r, r)
            pp.moveTo(x - h, y)
            pp.lineTo(x + h, y)
            pp.moveTo(x, y - h)
            pp.lineTo(x, y + h)
        item = QGraphicsPathItem(pp, it)
        pen = QPen(QColor(0, 0, 0), max(spec.get("lw", 0.25) * 72 / 25.4, 0.1))
        item.setPen(pen)
        item.setBrush(Qt.NoBrush)
        item.setZValue(6)
        item.setAcceptedMouseButtons(Qt.NoButton)
        item.setToolTip("Bohrmarke – wird bei „An PrintFactory Layout übergeben“ mitgedruckt")
        it.hole_item = item

    def rebuild(self, keep_view=False):
        """Szene neu aufbauen (nach Änderungen an der Seitenliste oder am Modus)."""
        old_center = self.mapToScene(self.viewport().rect().center()) if keep_view else None
        self._sel = None            # Auswahl hängt an den alten Seiten-Items
        old = {it.ref.uid: it for it in self.items}
        for it in self.items:
            self.scene_.removeItem(it)
        self.items = []
        self.scene_.clear()
        if not self.doc:
            self.scene_.setSceneRect(QRectF(0, 0, 1, 1))
            return
        y = 0.0
        maxw = 0.0
        rows = self._rows()
        layout = []
        for row in rows:
            sizes = [self.doc.size(self.doc.pages[i]) for i in row]
            rh = max(h for _, h in sizes)
            if self.mode == "spread":
                # Buchansicht: linke Seite endet an der Mitte, rechte beginnt dort
                if len(row) == 1 and (row[0] == 0 and self.cover_single):
                    xs = [GAP / 2]
                elif len(row) == 1:
                    xs = [-sizes[0][0] - GAP / 2]
                else:
                    xs = [-sizes[0][0] - GAP / 2, GAP / 2]
                maxw = max(maxw, 2 * max(w for w, _ in sizes) + GAP)
            else:
                xs = [-sizes[0][0] / 2]
                maxw = max(maxw, sizes[0][0])
            for i, (w, h), x in zip(row, sizes, xs):
                layout.append((i, x, y + (rh - h) / 2, w, h))
            y += rh + GAP
        box = self.doc.box
        spot = self.doc.spot
        ol_only = self._outline_only() is True           # 285: reine Umriss-Ansicht – Farbbild erst beim Umschalten
        for i, x, yy, w, h in layout:
            ref = self.doc.pages[i]
            frame = None
            page_rect = self.doc.page_rect_in_view(ref) if box == pboxes.ALL else None
            if box in (pboxes.MEDIA, pboxes.ALL):
                bx = self.doc.boxes(ref)
                if bx.differs():
                    frame = bx.inner_in_media(ref.rot)
            it = PageItem(ref, w, h, box, frame, spot, page_rect)
            if self.page_bg != "white":
                it.setBrush(page_bg_brush(self.page_bg))
            self._add_holes(it)                         # 312: Bohrmarken als Überlagerung
            self._draw_guides(it)                       # 320: Hilfslinien der Seite
            it.gen = self.doc.gen
            prev = old.get(ref.uid)
            if (prev is not None and prev.ref == ref and prev.box == box and prev.spot == spot
                    and prev.gen == it.gen and prev.base_scale):
                it.base.setPixmap(prev.base.pixmap())
                it.base.setTransform(prev.base.transform())
                it.base_scale = prev.base_scale
            elif (prev is not None and prev.ref.uid == ref.uid and prev.ref.rot == ref.rot and prev.box == box
                  and abs(prev.w - w) < 0.01 and abs(prev.h - h) < 0.01 and not prev.base.pixmap().isNull()):
                # geänderter Inhalt (Zuweisung, Farben, Element entfernen …): bisheriges Bild stehen lassen, bis das
                # neue fertig ist – statt einer weißen Seite während des Renderns (base_scale None = neu anfordern)
                it.base.setPixmap(prev.base.pixmap())
                it.base.setTransform(prev.base.transform())
                if prev.tile_info is not None and not prev.tile.pixmap().isNull():
                    it.tile.setPixmap(prev.tile.pixmap())
                    it.tile.setTransform(prev.tile.transform())
                    it.tile.setPos(prev.tile.pos())
                    it.tile_stale = True
                pn = self._patch_next.pop(ref.uid, None)
                if ol_only:
                    pn = None                               # 285: kein Teilbild, Seite gilt als veraltet
                    it.tile_stale = True
                if pn is not None and prev.base_scale and prev.spot == spot:
                    # 224 (2): nur den geänderten Bereich neu rendern und einsetzen – Bilder gelten weiter
                    it.base_scale = prev.base_scale
                    if prev.tile_info is not None and not prev.tile.pixmap().isNull():
                        it.tile_info = prev.tile_info
                        it.tile_stale = False
                    it._patch = pn
            if (prev is not None and prev.ref.uid == ref.uid and prev.ref.rot == ref.rot and prev.box == box
                    and abs(prev.w - w) < 0.01 and abs(prev.h - h) < 0.01 and prev.cut_polys):
                it.set_cutlines(("alt",), prev.cut_polys)   # bis die neuen Linien berechnet sind
            if (ol_only and prev is not None and prev.ref.uid == ref.uid and prev.ref.rot == ref.rot
                    and prev.box == box and prev.outline_key is not None and self.outlines is not None):
                try:                                        # 285: bisherige Umrisse zeigen, bis die neuen fertig sind
                    od = self.outlines.get(prev.outline_key)
                    if od is not None:
                        it.set_outline(prev.outline_key, self._with_hidden(it, od["layers"]), True)
                except Exception:
                    pass
            it.setPos(x, yy)
            it.index = i
            self.scene_.addItem(it)
            self.items.append(it)
        m = MARGIN
        half = maxw / 2 if self.mode != "single" else self.items[0].w / 2
        self.scene_.setSceneRect(QRectF(-half - m, -m, 2 * half + 2 * m, y - GAP + 2 * m))
        if self.fit:
            self.apply_fit()
        if old_center is not None:
            self.centerOn(old_center)
        self._patch_next.clear()
        for it in self.items:
            pn = getattr(it, "_patch", None)
            if pn is not None:
                it._patch = None
                try:
                    self._start_patch(it, pn)
                except Exception:
                    it.base_scale = None                    # Rückfall: ganze Seite neu rendern
        if self._ph is not None:
            self._ph_attach()
        self._osel_items = []
        if self._osel is not None:
            self._draw_osel()
        self._csel_items = []
        if self._csel is not None:
            if self._item_by_uid(self._csel["uid"]) is None:
                self._csel = None
            else:
                self._draw_csel()
        self._poly_items = []
        if self._poly is not None:
            if self._item_by_uid(self._poly["uid"]) is None:
                self._poly = None
                self.poly_finished.emit(False)
            else:
                self._draw_poly()
        if self._nodes is not None:
            self._nodes.forget_items()
            if self._item_by_uid(self._nodes.uid) is None:
                self._nodes = None
                self.nodes_finished.emit(False)
            else:
                self._nodes.draw()
        self._crop_items = []
        self._crop_snaps = {}
        if self._crop is not None:
            if self._item_by_uid(self._crop["uid"]) is None:
                self._crop = None
                self.crop_changed.emit()
            else:
                self._draw_crop()
        self.schedule()

    # ------------------------------------------------------------------
    def set_zoom(self, z, fit=None, anchor_center=True):
        z = max(0.02, min(z, 64.0))
        self.fit = fit
        if anchor_center:
            self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.setTransform(QTransform.fromScale(z, z))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.z = z
        self.zoom_changed.emit(self.zoom_percent())
        self.schedule()

    def zoom_by(self, f):
        self.set_zoom(self.z * f, None)

    def zoom_100(self):
        self.set_zoom(self.px_per_pt_100(), None)

    def apply_fit(self, fit=None):
        if fit is not None:
            self.fit = fit
        if not self.items:
            return
        vw = max(50, self.viewport().width() - 4)
        vh = max(50, self.viewport().height() - 4)
        if self.mode == "spread":
            row = [it for it in self.items if self._row_of(it) == self._row_of(self._item_at_index(self._current))]
            w = sum(it.w for it in row) + GAP * (len(row) - 1)
            if len(row) == 1:
                w = 2 * row[0].w + GAP
            h = max(it.h for it in row)
        else:
            it = self._item_at_index(self._current) or self.items[0]
            w, h = it.w, it.h
        if self.fit == "width":
            z = vw / (w + 2 * MARGIN)
        else:
            z = min(vw / (w + 2 * MARGIN), vh / (h + 2 * MARGIN))
        fit_mode = self.fit
        self.set_zoom(z, fit_mode)
        self.goto(self._current, align_top=self.fit == "width")

    def _row_of(self, it):
        return round(it.y() + it.h / 2) if it is not None else None

    def _item_at_index(self, i):
        for it in self.items:
            if it.index == i:
                return it
        return None

    # ------------------------------------------------------------------
    def goto(self, i, align_top=True):
        if not self.doc or not self.doc.pages:
            return
        i = max(0, min(i, len(self.doc.pages) - 1))
        if self.mode == "single":
            if i != self.single_index or not self.items:
                self.single_index = i
                # Ziel schon vorher als aktuelle Seite merken: rebuild() → apply_fit() ruft
                # goto(self._current) auf und würde sonst wieder die alte Seite aufbauen
                old = self._current
                self._current = i
                self.rebuild()
                self._current = old
            it = self.items[0]
        else:
            it = self._item_at_index(i)
        if it is None:
            return
        r = it.sceneBoundingRect()
        if align_top:
            vh = self.viewport().height() / self.z
            cx = r.center().x() if self.mode != "spread" else 0.0
            self.centerOn(QPointF(cx, r.top() - MARGIN / 2 + vh / 2))
        else:
            self.centerOn(r.center())
        self._set_current(i)
        self.schedule()

    def current(self):
        return self._current

    def _set_current(self, i):
        if i != self._current:
            self._current = i
            self.current_changed.emit(i)

    def _on_scroll(self, _v=None):
        if self.mode != "single" and self.items:
            vr = self.mapToScene(self.viewport().rect()).boundingRect()
            # Seite mit dem größten sichtbaren Anteil im oberen Drittel
            probe = vr.top() + vr.height() * 0.35
            best, bd = None, 1e18
            for it in self.items:
                r = it.sceneBoundingRect()
                d = 0 if r.top() <= probe <= r.bottom() else min(abs(r.top() - probe),
                                                                  abs(r.bottom() - probe))
                if d < bd or (d == bd and best is not None and it.x() < best.x()):
                    best, bd = it, d
            if best is not None:
                self._set_current(best.index)
        self.view_scrolled.emit()
        self.schedule()

    # ------------------------------------------------------------------
    def schedule(self):
        self._timer.start()

    def _dpr(self):
        return self.devicePixelRatioF()

    def _update_renders(self):
        if not self.doc or not self.items:
            return
        vr = self.mapToScene(self.viewport().rect()).boundingRect()
        ext = vr.adjusted(-vr.width() * 0.5, -vr.height() * 1.0, vr.width() * 0.5,
                          vr.height() * 1.0)
        far = vr.adjusted(-vr.width() * 3, -vr.height() * 4, vr.width() * 3, vr.height() * 4)
        need = self.z * self._dpr()
        prefix = ("cv", self.cid)
        self.worker.cancel(lambda k: k[:2] == prefix)
        for it in self.items:
            r = it.sceneBoundingRect()
            if not r.intersects(ext):
                if not r.intersects(far) and it.base_scale:
                    it.release()
                continue
            if self.outline_mode:
                self._want_outline(it, prio_visible=r.intersects(vr))
            self._want_cutlines(it)
            if self._outline_only() is True and (it.outline_key is not None or not it.base.pixmap().isNull()):
                continue                    # 285: Farbbild in der reinen Umriss-Ansicht nicht rendern
            cap = math.sqrt(MAX_BASE_PIXELS / max(it.w * it.h, 1.0))
            want = min(need, cap)
            visible = r.intersects(vr)
            src = self.doc.sources[it.ref.src]
            if it.base_scale is None or it.base_scale < want * 0.92 or it.base_scale > want * 2.2:
                self.worker.request(prefix + ("base", it.ref, it.box, it.spot, round(want, 3)),
                                    src.disp_path, it.ref.index, it.ref.rot, want,
                                    prio=0 if visible else 2,
                                    meta=(self.cid, it.ref, "base", want, None, it.box,
                                          (it.spot, it.gen)),
                                    box=it.box, spot=it.spot, layers=self._layers())
            # Detail-Ausschnitt, wenn das Grundbild die Zoomstufe nicht schafft
            if want < need * 0.92 and visible:
                ix = r.intersected(vr.adjusted(-vr.width() * 0.15, -vr.height() * 0.15,
                                               vr.width() * 0.15, vr.height() * 0.15))
                clip = (ix.left() - it.x(), ix.top() - it.y(), ix.right() - it.x(),
                        ix.bottom() - it.y())
                ts = min(need, math.sqrt(MAX_PIXELS / max((clip[2] - clip[0]) * (clip[3] - clip[1]), 1.0)))
                ti = it.tile_info
                if not (ti and ti[0] >= ts * 0.92 and _contains(ti[1], _shrink(clip, 0.1))):
                    self.worker.request(prefix + ("tile", it.ref, it.box, it.spot), src.disp_path,
                                        it.ref.index, it.ref.rot, ts, clip=clip, prio=0,
                                        meta=(self.cid, it.ref, "tile", ts, clip, it.box,
                                              (it.spot, it.gen)),
                                        box=it.box, spot=it.spot, layers=self._layers())
            elif it.tile_info is not None and want >= need * 0.92:
                it.drop_tile()

    # ------------------------------------------------------------------
    # Schneidekonturen hervorheben (Punkt 87)
    # ------------------------------------------------------------------
    def _cutline_key(self, it):
        """Schlüssel der Hervorhebung einer Seite oder None (aus, Umrisse-Ansicht, Ebene ausgeblendet)."""
        if not self.doc or self.cutlines is None or not self.cut_highlight or self.outline_mode:
            return None
        if getattr(self.doc, "viewer", False):          # 255: keine Hervorhebung (bräuchte die Aufbereitung)
            return None
        from . import layers
        hidden = (getattr(self.doc, "view_layers", None) or (frozenset(), True))[0]
        if layers.SCHNITT in hidden:
            return None
        src = self.doc.sources[it.ref.src]
        return (id(self.doc), self.doc.gen, src.path, it.ref.src, it.ref.index, it.ref.rot, it.box)

    def _want_cutlines(self, it):
        key = self._cutline_key(it)
        if key is None:
            if it.cut_key is not None:
                it.set_cutlines(None, [])
            return
        if it.cut_key == key:
            return
        data = self.cutlines.get(key)
        if data is not None:
            it.set_cutlines(key, data)
            return
        doc, si, pi, box, rot = self.doc, it.ref.src, it.ref.index, it.box, it.ref.rot

        def job():
            from . import objsel, recolor
            units = doc.cut_units(si, pi)
            if not units and not doc.cut_possible(si, pi):
                return []                       # 324: keine Schneidekonturen möglich – keine Objektanalyse
            po = objsel.page_objects(doc.sources[si].path, pi)
            mapper = po.mapper(box, rot)
            out = []
            raw0 = None
            for u in units:
                fx = False                      # 259: Flex-cut in eigener Farbe
                if u["kind"] == "sel":
                    fx = recolor.is_flex_name(u["key"][3])
                elif u["kind"] == "color":
                    fx = recolor.is_flex_name((u.get("tgt") or ("",))[0])
                elif u["kind"] == "file":
                    try:
                        o = po.objs[u["key"]]
                        fx = bool(o.scol) and any(recolor.is_flex_name(n) for n in objsel._spot_names(o.scol[0]))
                    except Exception:
                        fx = False
                for ln in getattr(u["line"], "geoms", [u["line"]]):
                    pts = [mapper(q) for q in ln.coords]
                    if len(pts) >= 2:
                        out.append(FlexPts(pts) if fx else pts)
            _ = raw0
            # offene Schneidelinien rot (Punkt 146): Linien der Datei bzw. aus umgewandelten Farben, die nicht schließen
            try:
                convk = doc.conv_keys(si)
            except Exception:
                convk = ()
            raw = objsel.page_objects(doc.sources[si].path, pi, raw=True) if convk else po
            for o in raw.objs:
                if not o.visible or not o.subs or o.kind not in ("stroke", "both"):
                    continue
                if not (objsel.is_cut_obj(o) or (convk and any(recolor.scol_matches(o.scol, k) for k in convk))):
                    continue
                if o.scol and any(recolor.is_flex_name(n) for n in objsel._spot_names(o.scol[0])):
                    continue                    # 259: offene Thru-cut-Linien sind gewollt (Abrisslinie) – nicht rot
                for sb in o.subs:
                    if not sb[3] and len(sb[2]) >= 2:
                        out.append(OpenPts(mapper(q) for q in sb[2]))
            return out
        self.cutlines.request(key, job)

    def on_cutlines_done(self, key, data):
        for it in self.items:
            if it.cut_key != key and self._cutline_key(it) == key:
                it.set_cutlines(key, data)

    def refresh_cutlines(self):
        """Nach Ein-/Ausschalten bzw. Ebenenwechsel: Hervorhebung sofort anpassen (ohne neu zu rendern)."""
        for it in self.items:
            self._want_cutlines(it)
        self.schedule()

    def _layers(self):
        """Anzeige der Ebenen (ausgeblendete Ebenen, Überfüllung abgesoftet) – siehe layers.py; dazu der
        Seitenhintergrund, wenn nicht Weiß (Punkt 135)."""
        lay = getattr(self.doc, "view_layers", None) if self.doc else None
        if self.page_bg in ("gray", "checker"):
            lay = tuple(lay[:2]) if lay else (frozenset(), True)
            lay = lay + (self.page_bg,)
        return lay

    # ------------------------------------------------------------------
    # Umrisse
    # ------------------------------------------------------------------
    def set_outline_mode(self, mode, cut_opts=None):
        self.outline_mode = mode
        if cut_opts is not None:
            self.cut_opts = dict(cut_opts)
        for it in self.items:
            self._want_cutlines(it)          # Hervorhebung nur in der Normalansicht
        for it in self.items:
            if not mode:
                it.set_outline(None, None, False)
            elif it.outline_key is not None and it.outline_key != self._outline_key(it):
                it.set_outline(None, None, False)
            elif it.outline_key is not None:
                # gleiche Daten, nur andere Darstellung (über der Seite / nur Umrisse)
                data = self.outlines.get(it.outline_key) if self.outlines else None
                if data is not None:
                    it.set_outline(it.outline_key, self._with_hidden(it, data["layers"]), self._outline_only())
        if self._csel:                           # Konturauswahl: Farbe je Ansicht, ohne Werkzeug nur in FINISH (145)
            if not self.finish_view() and not self.select_tool:
                self.clear_cut_selection()
            else:
                self._draw_csel()
        self.schedule()

    def _outline_only(self):
        from . import outline as ol
        if self.outline_mode == ol.FINISH:
            return "finish"
        return self.outline_mode in (ol.PLAIN, ol.CUT)

    def _outline_key(self, it):
        from . import outline as ol
        if not self.doc:
            return None
        vp = self.doc.sources[it.ref.src].disp_path
        try:
            mt = os.path.getmtime(vp)
        except OSError:
            mt = 0
        cut = self.outline_mode in ol.CUTS
        opts = tuple(sorted(self.cut_opts.items())) if cut else ()
        return (vp, mt, it.ref.index, it.box, it.ref.rot, "cut" if cut else "orig", opts)

    def _with_hidden(self, it, layers):
        """Umrisse plus Objekte mit Farbe „nicht drucken“ (gestrichelt hellblau, Punkt 218) – nur in „Umrisse“ und
        „Umrisse über der Seite“; die Schnittvorschau zeigt, was ankommt."""
        from . import objsel, outline as ol
        if layers is None or self.outline_mode not in (ol.PLAIN, ol.OVER) or not self.doc:
            return layers
        try:
            path = self.doc.sources[it.ref.src].path
            lines = objsel.hidden_lines(path, it.ref.index)
            if not lines:
                return layers
            mp = objsel.page_objects(path, it.ref.index).mapper(it.box, it.ref.rot)
            out = dict(layers)
            out["hidden"] = [(c, [mp(p) for p in pts]) for c, pts in lines]
            return out
        except Exception:
            return layers

    def _want_outline(self, it, prio_visible=True):
        if self.outlines is None:
            return
        key = self._outline_key(it)
        if key is None or it.outline_key == key:
            return
        data = self.outlines.get(key)
        if data is not None:
            it.set_outline(key, self._with_hidden(it, data["layers"]), self._outline_only())
            self.outline_shown.emit(key, data)
            return
        vp = self.doc.sources[it.ref.src].disp_path
        self.outlines.request(key, (vp, it.ref.index, it.box, it.ref.rot, self.outline_mode,
                                    dict(self.cut_opts)))

    def on_outline_done(self, key, data):
        if not self.outline_mode:
            return
        for it in self.items:
            if it.outline_key != key and self._outline_key(it) == key:
                it.set_outline(key, self._with_hidden(it, data["layers"]), self._outline_only())
                self.outline_shown.emit(key, data)

    def outline_data_current(self):
        """Umrissdaten der aktuellen Seite (oder None)."""
        it = self.current_item()
        if it is None or self.outlines is None or not it.outline_key:
            return None
        return self.outlines.get(it.outline_key)

    # ------------------------------------------------------------------
    # Lupe
    # ------------------------------------------------------------------
    def set_zoom_tool(self, on):
        self.zoom_tool = bool(on)
        self._rb.hide()
        self._rb_origin = None
        if on:
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(self._cur_zoom_in)
        elif self._nodes is not None or self.select_tool or self.draw_tool:
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor if self.draw_tool else Qt.ArrowCursor)
        elif self.text_mode:
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.IBeamCursor)
        else:
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()

    def fit_rect(self, rect):
        """Auf ein Szenenrechteck zoomen (Lupe: aufgezogener Rahmen)."""
        if rect.width() <= 0 or rect.height() <= 0:
            return
        vw = max(50, self.viewport().width() - 4)
        vh = max(50, self.viewport().height() - 4)
        self.set_zoom(min(vw / rect.width(), vh / rect.height()), None)
        self.centerOn(rect.center())
        self.schedule()

    def zoom_at(self, vpos, factor):
        """Um factor zoomen, der Punkt unter der Maus bleibt an seiner Stelle."""
        before = self.mapToScene(vpos)
        self.set_zoom(self.z * factor, None)
        after = self.mapFromScene(before)
        d = after - vpos
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + d.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + d.y())

    def _on_done(self, key, qimg, meta):
        if not meta or meta[0] != self.cid or qimg.isNull():
            return
        _cid, ref, kind, scale, clip, box, (spot, gen) = meta
        for it in self.items:
            if it.ref == ref and it.box == box and it.spot == spot and it.gen == gen:
                if kind in ("pbase", "ptile"):              # Teilbild (224)
                    ok = it.patch_image(kind, qimg, scale, clip)
                    if not ok and kind == "pbase":
                        it.base_scale = None
                        self.schedule()
                    w = getattr(it, "_patch_wait", 0) - 1
                    it._patch_wait = max(0, w)
                    if w <= 0:
                        self._ph_clear(ref.uid)
                elif kind == "base":
                    it.set_base(qimg, scale)
                    if not getattr(it, "_patch_wait", 0):
                        self._ph_clear(ref.uid)
                else:
                    it.set_tile(qimg, scale, clip)
                break

    # ------------------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_badge()
        if self.fit:
            self.apply_fit()
        self.schedule()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            d = e.angleDelta().y()
            if d:
                self.zoom_by(1.15 if d > 0 else 1 / 1.15)
            return
        if self.mode == "single" and self.doc:
            sb = self.verticalScrollBar()
            d = e.angleDelta().y()
            if d < 0 and sb.value() >= sb.maximum() and self._current < len(self.doc.pages) - 1:
                self.goto(self._current + 1)
                return
            if d > 0 and sb.value() <= sb.minimum() and self._current > 0:
                self.goto(self._current - 1)
                sb.setValue(sb.maximum())
                return
        super().wheelEvent(e)

    # ------------------------------------------------------------------
    # Text markieren und kopieren
    # ------------------------------------------------------------------
    def set_text_mode(self, on):
        self.text_mode = bool(on)
        if on:
            self.zoom_tool = False
        self.setDragMode(QGraphicsView.NoDrag if (on or self.zoom_tool) else QGraphicsView.ScrollHandDrag)
        if on:
            self.viewport().setCursor(Qt.IBeamCursor)
        else:
            if not self.zoom_tool:
                self.viewport().unsetCursor()
            self.clear_text_selection()

    def _item_at_view(self, vp):
        sp = self.mapToScene(vp.toPoint() if hasattr(vp, "toPoint") else vp)
        for it in self.items:
            if it.sceneBoundingRect().contains(sp):
                return it, it.mapFromScene(sp)
        return None, None

    def _words(self, it):
        if not self.doc:
            return []
        src = self.doc.sources[it.ref.src]
        return pagetext.page_words(src.disp_path, it.ref.index, it.ref.rot, it.box)

    def clear_text_selection(self):
        if self._sel is not None:
            hl = self._sel.get("hl")
            if hl is not None and hl.scene() is not None:
                hl.scene().removeItem(hl)
        self._sel = None
        self.text_selected.emit()

    def _set_sel(self, it, words, a, b):
        if self._sel is None or self._sel["item"] is not it:
            self.clear_text_selection()
            hl = QGraphicsPathItem(it)
            hl.setZValue(10)
            hl.setPen(QPen(Qt.NoPen))
            hl.setBrush(QBrush(QColor(43, 108, 212, 85)))
            self._sel = {"item": it, "words": words, "hl": hl}
        self._sel["a"], self._sel["b"] = a, b
        lo, hi = min(a, b), max(a, b)
        path = QPainterPath()
        for w in words[lo:hi + 1]:
            path.addRect(QRectF(w.x0, w.y0, w.x1 - w.x0, w.y1 - w.y0))
        self._sel["hl"].setPath(path)
        self.text_selected.emit()

    def has_text_selection(self):
        return self._sel is not None and bool(self._sel.get("words"))

    def selected_fonts(self):
        """Schriften der Textauswahl (234): [(Schrift, Größe pt, Wörter)] bzw. []."""
        if not self.has_text_selection():
            return []
        s = self._sel
        it = s["item"]
        src = self.doc.sources[it.ref.src]
        lo, hi = min(s["a"], s["b"]), max(s["a"], s["b"])
        spans = pagetext.page_spans(src.disp_path, it.ref.index, it.ref.rot, it.box)
        return pagetext.fonts_of(spans, s["words"][lo:hi + 1])

    def selected_text(self):
        if not self.has_text_selection():
            return ""
        s = self._sel
        lo, hi = min(s["a"], s["b"]), max(s["a"], s["b"])
        return pagetext.join(s["words"][lo:hi + 1])

    def current_item(self):
        if self.mode == "single":
            return self.items[0] if self.items else None
        return self._item_at_index(self._current)

    def page_text(self, it=None):
        it = it or self.current_item()
        return pagetext.join(self._words(it)) if it is not None else ""

    def select_all_text(self):
        it = self.current_item()
        if it is None:
            return False
        words = self._words(it)
        if not words:
            return False
        self._set_sel(it, words, 0, len(words) - 1)
        return True

    def text_press(self, vp, clicks=1):
        it, p = self._item_at_view(vp)
        if it is None:
            self.clear_text_selection()
            return
        words = self._words(it)
        if not words:
            self.clear_text_selection()
            return
        i = pagetext.nearest(words, p.x(), p.y())
        if i < 0:
            return
        if clicks == 2:
            self._set_sel(it, words, i, i)
            self._sel_drag = False
        elif clicks >= 3:
            a, b = pagetext.line_range(words, i)
            self._set_sel(it, words, a, b)
            self._sel_drag = False
        else:
            if not words[i].contains(p.x(), p.y(), pad=6):
                self.clear_text_selection()
            self._sel_anchor = (it, words, i)
            self._sel_drag = True

    def text_drag(self, vp):
        if not self._sel_drag:
            return
        it0, words, a = self._sel_anchor
        it, p = self._item_at_view(vp)
        if it is not it0:
            # außerhalb der Seite: an den nächsten Rand der Startseite klemmen
            p = it0.mapFromScene(self.mapToScene(vp.toPoint() if hasattr(vp, "toPoint") else vp))
            p.setX(min(max(p.x(), 0), it0.w))
            p.setY(min(max(p.y(), 0), it0.h))
        b = pagetext.nearest(words, p.x(), p.y())
        if b >= 0:
            self._set_sel(it0, words, a, b)

    def text_release(self):
        self._sel_drag = False

    # ------------------------------------------------------------------
    # Objekte auswählen
    # ------------------------------------------------------------------
    def set_select_tool(self, on):
        self.select_tool = bool(on)
        self._osel_press = None
        self._osel_rb = False
        if on:
            self.zoom_tool = False
            if self.text_mode:
                self.text_mode = False
                self.clear_text_selection()
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.ArrowCursor)
        else:
            self.clear_obj_selection()
            self.clear_cut_selection()
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()

    # ---- Beschneiden: Rahmen aufziehen, ändern, einrasten ----------------------------
    def set_crop_tool(self, on):
        self.crop_tool = bool(on)
        self._crop_drag = None
        if on:
            self.zoom_tool = False
            if self.text_mode:
                self.text_mode = False
                self.clear_text_selection()
            if self.select_tool:
                self.select_tool = False
                self.clear_obj_selection()
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor)
        else:
            self.clear_crop()
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()

    def crop_rect(self):
        """(PageItem, QRectF in Seitenkoordinaten) oder None."""
        if not self._crop:
            return None
        it = self._item_by_uid(self._crop["uid"])
        return (it, QRectF(self._crop["r"])) if it is not None else None

    def set_crop_rect(self, it, rect, emit=False):
        r = QRectF(rect).normalized().intersected(QRectF(0, 0, it.w, it.h))
        self._crop = {"uid": it.ref.uid, "r": r}
        self._draw_crop()
        if emit:
            self.crop_changed.emit()

    def crop_is_full(self, it=None, r=None):
        """Rahmen umfasst die ganze Seite (± 0,5 pt) – dann gibt es nichts zu beschneiden."""
        if it is None or r is None:
            cr = self.crop_rect()
            if cr is None:
                return False
            it, r = cr
        return r.left() <= 0.5 and r.top() <= 0.5 and r.right() >= it.w - 0.5 and r.bottom() >= it.h - 0.5

    def crop_full_page(self, it=None):
        """Rahmen = ganze Seite (Start des Werkzeugs Beschneiden)."""
        it = it or self.current_item()
        if it is None:
            return
        self.set_crop_rect(it, QRectF(0, 0, it.w, it.h), emit=True)

    def clear_crop(self):
        had = self._crop is not None
        self._crop = None
        self._crop_drag = None
        self._remove_crop_items()
        if had:
            self.crop_changed.emit()

    def _remove_crop_items(self):
        for gi in self._crop_items:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._crop_items = []

    def _draw_crop(self):
        self._remove_crop_items()
        cr = self.crop_rect()
        if cr is None:
            return
        it, r = cr
        shade = QPainterPath()
        shade.setFillRule(Qt.OddEvenFill)
        shade.addRect(QRectF(0, 0, it.w, it.h))
        shade.addRect(r)
        gi = QGraphicsPathItem(shade, it)
        gi.setPen(QPen(Qt.NoPen))
        gi.setBrush(QBrush(QColor(0, 0, 0, 115)))
        gi.setZValue(12)
        self._crop_items.append(gi)
        for col, style in ((QColor(255, 255, 255), Qt.SolidLine), (QColor(0, 120, 255), Qt.DashLine)):
            fr = QGraphicsRectItem(r, it)
            pen = QPen(col, 1.4, style)
            pen.setCosmetic(True)
            fr.setPen(pen)
            fr.setBrush(Qt.NoBrush)
            fr.setZValue(13)
            self._crop_items.append(fr)
        from PySide6.QtWidgets import QGraphicsItem
        from PySide6.QtWidgets import QGraphicsEllipseItem
        for k, (hx, hy) in enumerate(self._crop_handles(r) + [(r.center().x(), r.center().y())]):
            ax, ay = self.XF_HANDLES[k] if k < 8 else (.5, .5)
            on = (ax, ay) == tuple(self.crop_anchor)
            h = QGraphicsRectItem(QRectF(-4, -4, 8, 8), it) if k < 8 else \
                QGraphicsEllipseItem(QRectF(-3.5, -3.5, 7, 7), it)
            h.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            h.setPos(hx, hy)
            pen = QPen(QColor(0, 120, 255), 1)
            h.setPen(pen)
            h.setBrush(QBrush(QColor(0, 120, 255) if on else QColor(255, 255, 255)))
            h.setZValue(14)
            self._crop_items.append(h)

    @staticmethod
    def _crop_handles(r):
        cx, cy = r.center().x(), r.center().y()
        return [(r.left(), r.top()), (cx, r.top()), (r.right(), r.top()), (r.right(), cy),
                (r.right(), r.bottom()), (cx, r.bottom()), (r.left(), r.bottom()), (r.left(), cy)]

    def _view_scale(self):
        return max(abs(self.transform().m11()), abs(self.transform().m12()), 1e-6)

    def _crop_mode_at(self, it, p):
        """Modus an Punkt p (Seitenkoordinaten): Kante/Ecke (l, r, t, b kombiniert), move oder None."""
        cr = self.crop_rect()
        if cr is None or cr[0] is not it:
            return None
        r = cr[1]
        tol = 7.0 / self._view_scale()
        x, y = p.x(), p.y()
        if not QRectF(r).adjusted(-tol, -tol, tol, tol).contains(p):
            return None
        m = ""
        if abs(x - r.left()) <= tol:
            m += "l"
        elif abs(x - r.right()) <= tol:
            m += "r"
        if abs(y - r.top()) <= tol:
            m += "t"
        elif abs(y - r.bottom()) <= tol:
            m += "b"
        if m:
            return m
        if self.crop_is_full(it, r):
            return None                       # seitengroßer Rahmen: innen ziehen = neuer Rahmen
        return "move" if r.contains(p) else None

    _CURSORS = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
                "lt": Qt.SizeFDiagCursor, "rb": Qt.SizeFDiagCursor, "rt": Qt.SizeBDiagCursor,
                "lb": Qt.SizeBDiagCursor, "move": Qt.SizeAllCursor}

    def _crop_hover(self, vpos):
        it, p = self._item_at_view(vpos)
        m = self._crop_mode_at(it, p) if it is not None else None
        self.viewport().setCursor(self._CURSORS.get(m, Qt.CrossCursor))

    def _crop_snap_lines(self, it):
        """Fanglinien (xs, ys) in Seitenkoordinaten: Seitenkanten, Inhalt-Rechteck, Objektkanten."""
        key = it.ref.uid
        if key in self._crop_snaps:
            return self._crop_snaps[key]
        xs, ys = {0.0, it.w}, {0.0, it.h}
        try:
            po, mapper = self.obj_context(it)
            cbox = None
            n = 0
            for o in po.objs:
                if not o.visible or o.geom is None:
                    continue
                b = o.geom.bounds
                pts = [mapper((b[0], b[1])), mapper((b[2], b[3]))]
                x0, x1 = sorted((pts[0][0], pts[1][0]))
                y0, y1 = sorted((pts[0][1], pts[1][1]))
                if x1 - x0 >= 0.98 * it.w and y1 - y0 >= 0.98 * it.h:
                    continue                    # Hintergrund in Seitengröße
                cbox = (x0, y0, x1, y1) if cbox is None else (min(cbox[0], x0), min(cbox[1], y0),
                                                                max(cbox[2], x1), max(cbox[3], y1))
                if n < 600:
                    xs.update((x0, x1))
                    ys.update((y0, y1))
                    n += 1
            if cbox is not None:
                xs.update((cbox[0], cbox[2]))
                ys.update((cbox[1], cbox[3]))
        except Exception:
            pass
        res = (sorted(v for v in xs if -1 <= v <= it.w + 1), sorted(v for v in ys if -1 <= v <= it.h + 1))
        self._crop_snaps[key] = res
        return res

    def _snap(self, v, lines, mods):
        if not self.crop_snap or (mods & Qt.AltModifier) or not lines:
            return v
        tol = 8.0 / self._view_scale()
        best = min(lines, key=lambda c: abs(c - v))
        return best if abs(best - v) <= tol else v

    def _crop_press(self, vpos, mods):
        it, p = self._item_at_view(vpos)
        if it is None:
            return
        mode = self._crop_mode_at(it, p)
        xs, ys = self._crop_snap_lines(it)
        if mode is None:
            x, y = self._snap(p.x(), xs, mods), self._snap(p.y(), ys, mods)
            self._crop = {"uid": it.ref.uid, "r": QRectF(x, y, 0, 0)}
            mode = "new"
        self._crop_drag = (mode, QPointF(p), QRectF(self._crop["r"]))
        self._crop_click = None                    # Klick auf einen der 9 Punkte = Bezugspunkt (166)
        r = self._crop["r"]
        tol = 7.0 / self._view_scale()
        for k, (hx, hy) in enumerate(self._crop_handles(r) + [(r.center().x(), r.center().y())]):
            if mode != "new" and math.hypot(p.x() - hx, p.y() - hy) <= tol:
                self._crop_click = (k, QPointF(p))
                break
        self._draw_crop()

    def _crop_move(self, vpos, mods):
        cr = self.crop_rect()
        if cr is None or self._crop_drag is None:
            return
        it, _r = cr
        sp = self.mapToScene(vpos.toPoint())
        p = it.mapFromScene(sp)
        mode, p0, r0 = self._crop_drag
        xs, ys = self._crop_snap_lines(it)
        x = min(max(p.x(), 0.0), it.w)
        y = min(max(p.y(), 0.0), it.h)
        if mode == "move":
            dx, dy = x - p0.x(), y - p0.y()
            r = QRectF(r0).translated(dx, dy)
            # Kanten einrasten (linke/obere Kante zuerst, sonst rechte/untere)
            for a, b, lines, horiz in ((r.left(), r.right(), xs, True), (r.top(), r.bottom(), ys, False)):
                sa, sb = self._snap(a, lines, mods), self._snap(b, lines, mods)
                d = (sa - a) if sa != a else (sb - b)
                r.translate(d if horiz else 0, 0 if horiz else d)
            r.moveLeft(min(max(r.left(), 0.0), it.w - r.width()))
            r.moveTop(min(max(r.top(), 0.0), it.h - r.height()))
        elif mode == "new":
            x, y = self._snap(x, xs, mods), self._snap(y, ys, mods)
            r = QRectF(QPointF(r0.left(), r0.top()), QPointF(x, y)).normalized()
            if self.crop_ratio or (mods & Qt.ShiftModifier):
                side = max(r.width(), r.height())
                r = QRectF(r0.left(), r0.top(), side if x >= r0.left() else -side,
                           side if y >= r0.top() else -side).normalized()
        else:
            l, t, rr, b = r0.left(), r0.top(), r0.right(), r0.bottom()
            if "l" in mode:
                l = self._snap(x, xs, mods)
            if "r" in mode:
                rr = self._snap(x, xs, mods)
            if "t" in mode:
                t = self._snap(y, ys, mods)
            if "b" in mode:
                b = self._snap(y, ys, mods)
            if (self.crop_ratio or (mods & Qt.ShiftModifier)) and len(mode) == 2 and r0.height() > 0:
                ratio = r0.width() / r0.height()
                w = abs(rr - l)
                h = w / ratio if ratio else abs(b - t)
                if "t" in mode:
                    t = b - h
                else:
                    b = t + h
            r = QRectF(QPointF(l, t), QPointF(rr, b)).normalized()
        self._crop["r"] = r.intersected(QRectF(0, 0, it.w, it.h))
        self._draw_crop()
        self.crop_changed.emit()

    def _item_by_uid(self, uid):
        return next((it for it in self.items if it.ref.uid == uid), None)

    # ---- Vieleck der Schneidekontur (seit 1.8.38) ------------------------------------------------------------
    # ---- Knoten bearbeiten (Punkt 148 Stufe 2/3, seit 1.12.0) ---------------------------------------------------
    def node_active(self):
        return self._nodes is not None

    def start_node_edit(self, it, subs, snaps=None, closed_only=False, cut=False):
        from .nodeedit import NodeEditor
        self.end_node_edit()
        self._nodes = NodeEditor(self, it, subs, snaps, closed_only, cut)
        self.setDragMode(QGraphicsView.NoDrag)
        self.viewport().setCursor(Qt.ArrowCursor)
        self.setFocus(Qt.OtherFocusReason)

    def node_subpaths(self):
        """(PageItem, Teilpfade, geändert) des Knoteneditors oder None."""
        if self._nodes is None:
            return None
        it = self._item_by_uid(self._nodes.uid)
        return (it, self._nodes.subs, self._nodes.changed) if it is not None else None

    def end_node_edit(self):
        if self._nodes is None:
            return
        self._nodes.clear()
        self._nodes = None
        if self.select_tool or self.text_mode or self.zoom_tool or self.crop_tool:
            self.viewport().setCursor(Qt.ArrowCursor if self.select_tool else Qt.CrossCursor)
        else:
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()

    def finish_nodes(self, ok):
        if self._nodes is not None:
            self.nodes_finished.emit(bool(ok))

    def node_menu(self, gpos):
        if self._nodes is not None:
            self._nodes.menu(gpos, self.finish_nodes)

    def node_delete(self):
        return self._nodes is not None and self._nodes.delete_selected()

    def obj_last(self):
        """Zuletzt angeklicktes Objekt der Auswahl (Bezug fürs Ausrichten) oder None."""
        if not self._osel:
            return None
        from . import objsel
        last = self._osel.get("last")
        if last is None:
            return None
        return last if any(objsel.base_index(x) == last for x in self._osel["idx"]) else None

    def event(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.ShortcutOverride:
            if self._nodes is not None:
                from .nodeedit import NodeEditor
                if NodeEditor.handles_key(e):
                    e.accept()
                    return True
            elif self.select_tool and self._osel and self._osel.get("idx") and \
                    (self._obj_key_name(e) or self._nudge_dir(e) is not None):
                e.accept()
                return True
            elif self.select_tool and self.cut_xf_active() and (self._nudge_dir(e) is not None or
                                                                 self._cut_align_key(e)):   # 248/265
                e.accept()
                return True
        return super().event(e)

    @staticmethod
    def _nudge_dir(e):
        """Pfeiltaste bei Objektauswahl (Punkt 162): (x, y) in Schritten; Umschalt ×10, Strg ×0,1."""
        k = e.key()
        d = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(k)
        if d is None:
            return None
        mods = e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier)
        f = {Qt.NoModifier: 1.0, Qt.ShiftModifier: 10.0, Qt.ControlModifier: 0.1}.get(mods)
        if f is None:
            return None
        return (d[0] * f, d[1] * f)

    @classmethod
    def _cut_align_key(cls, e):
        n = cls._obj_key_name(e)
        return n if n in ("left", "right", "top", "bottom", "vcenter", "hcenter", "page") else None

    @staticmethod
    def _obj_key_name(e):
        """Tasten wie CorelDRAW bei Objektauswahl: L/R/T/B/C/E/P ausrichten, Strg/Umschalt+Bild↑/↓ anordnen."""
        k = e.key()
        mods = e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier)
        if mods == Qt.NoModifier:
            return {Qt.Key_L: "left", Qt.Key_R: "right", Qt.Key_T: "top", Qt.Key_B: "bottom", Qt.Key_C: "vcenter",
                    Qt.Key_E: "hcenter", Qt.Key_P: "page"}.get(k)
        if mods == Qt.ControlModifier:
            return {Qt.Key_PageUp: "forward", Qt.Key_PageDown: "backward", Qt.Key_Home: "front",
                    Qt.Key_End: "back"}.get(k)
        if mods == Qt.ShiftModifier:
            return {Qt.Key_PageUp: "front", Qt.Key_PageDown: "back"}.get(k)
        return None

    def poly_active(self):
        return self._poly is not None

    def start_poly_edit(self, it, pts, snaps):
        """Vieleck auf der Seite bearbeiten: pts = [(x, y)…] in Seitenkoordinaten (wie angezeigt), snaps = Fangpunkte."""
        import numpy as np
        self._poly = {"uid": it.ref.uid, "pts": [list(map(float, p)) for p in pts],
                      "snaps": np.asarray(snaps, dtype=float).reshape(-1, 2) if snaps else np.zeros((0, 2)),
                      "drag": None, "hover": None}
        self.setDragMode(QGraphicsView.NoDrag)
        self.viewport().setCursor(Qt.CrossCursor)
        self._draw_poly()
        self.setFocus(Qt.OtherFocusReason)

    def poly_points(self):
        """(PageItem, [(x, y)…]) des bearbeiteten Vielecks oder None."""
        if self._poly is None:
            return None
        it = self._item_by_uid(self._poly["uid"])
        return (it, [tuple(p) for p in self._poly["pts"]]) if it is not None else None

    def end_poly_edit(self):
        self._poly = None
        self._remove_poly_items()
        if self.select_tool or self.text_mode or self.zoom_tool or self.crop_tool:
            self.viewport().setCursor(Qt.ArrowCursor if self.select_tool else Qt.CrossCursor)
        else:
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()

    def finish_poly(self, ok):
        if self._poly is not None:
            self.poly_finished.emit(bool(ok))

    def _remove_poly_items(self):
        for gi in self._poly_items:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._poly_items = []

    def _draw_poly(self):
        self._remove_poly_items()
        pp = self.poly_points()
        if pp is None:
            return
        it, pts = pp
        if len(pts) < 2:
            return
        path = QPainterPath(QPointF(*pts[0]))
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        for col, w, style in ((QColor(255, 255, 255), 3.4, Qt.SolidLine), (QColor(230, 0, 126), 1.8, Qt.SolidLine)):
            gi = QGraphicsPathItem(path, it)
            pen = QPen(col, w, style)
            pen.setCosmetic(True)
            pen.setJoinStyle(Qt.MiterJoin)
            gi.setPen(pen)
            gi.setBrush(QBrush(QColor(230, 0, 126, 28)) if col.red() == 230 else Qt.NoBrush)
            gi.setZValue(15)
            self._poly_items.append(gi)
        from PySide6.QtWidgets import QGraphicsItem
        for k, (x, y) in enumerate(pts):
            h = QGraphicsRectItem(QRectF(-4.5, -4.5, 9, 9), it)
            h.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            h.setPos(x, y)
            hot = k in (self._poly.get("hover"), self._poly.get("drag"))
            h.setPen(QPen(QColor(230, 0, 126), 1.4))
            h.setBrush(QBrush(QColor(230, 0, 126) if hot else QColor(255, 255, 255)))
            h.setZValue(16)
            self._poly_items.append(h)

    def _poly_hit(self, p):
        """("pt", Index) für einen Punkt, ("edge", Index, Projektion) für eine Kante unter p, sonst None."""
        pts = self._poly["pts"]
        tol = 7.0 / self._view_scale()
        best = None
        for k, (x, y) in enumerate(pts):
            d = math.hypot(p.x() - x, p.y() - y)
            if d <= tol and (best is None or d < best[0]):
                best = (d, k)
        if best is not None:
            return ("pt", best[1])
        n = len(pts)
        for k in range(n):
            ax, ay = pts[k]
            bx, by = pts[(k + 1) % n]
            dx, dy = bx - ax, by - ay
            ll = dx * dx + dy * dy
            if ll <= 1e-9:
                continue
            t = max(0.0, min(1.0, ((p.x() - ax) * dx + (p.y() - ay) * dy) / ll))
            qx, qy = ax + t * dx, ay + t * dy
            if math.hypot(p.x() - qx, p.y() - qy) <= tol:
                return ("edge", k, (qx, qy))
        return None

    def _poly_snap(self, x, y, mods):
        if mods & Qt.AltModifier:
            return x, y
        sn = self._poly["snaps"]
        if not len(sn):
            return x, y
        import numpy as np
        d = np.hypot(sn[:, 0] - x, sn[:, 1] - y)
        k = int(np.argmin(d))
        if d[k] <= 8.0 / self._view_scale():
            return float(sn[k, 0]), float(sn[k, 1])
        return x, y

    def _poly_item_point(self, vpos):
        it = self._item_by_uid(self._poly["uid"])
        if it is None:
            return None, None
        return it, it.mapFromScene(self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos))

    def _poly_press(self, e):
        it, p = self._poly_item_point(e.position())
        if it is None:
            return
        hit = self._poly_hit(p)
        if e.button() == Qt.RightButton:
            if hit and hit[0] == "pt":
                self._poly_remove(hit[1])
            return
        if hit and hit[0] == "pt":
            self._poly["drag"] = hit[1]
        elif hit and hit[0] == "edge":                    # an der Kante ziehen: neuen Punkt einfügen und ziehen
            x, y = self._poly_snap(hit[2][0], hit[2][1], e.modifiers())
            self._poly["pts"].insert(hit[1] + 1, [x, y])
            self._poly["drag"] = hit[1] + 1
            self.poly_changed.emit()
        self._draw_poly()

    def _poly_remove(self, k):
        if len(self._poly["pts"]) > 3:
            del self._poly["pts"][k]
            self._poly["hover"] = None
            self._draw_poly()
            self.poly_changed.emit()

    def poly_remove_hover(self):
        """Entf beim Bearbeiten: Punkt unter dem Zeiger entfernen. True, wenn einer entfernt wurde."""
        if self._poly is None or self._poly.get("hover") is None:
            return False
        self._poly_remove(self._poly["hover"])
        return True

    def _poly_move(self, e):
        it, p = self._poly_item_point(e.position())
        if it is None:
            return
        k = self._poly.get("drag")
        if k is not None and e.buttons() & Qt.LeftButton:
            x, y = self._poly_snap(p.x(), p.y(), e.modifiers())
            self._poly["pts"][k] = [x, y]
            self._draw_poly()
            self.poly_changed.emit()
            return
        hit = self._poly_hit(p)
        hv = hit[1] if hit and hit[0] == "pt" else None
        self.viewport().setCursor(Qt.SizeAllCursor if hv is not None else
                                  (Qt.PointingHandCursor if hit else Qt.CrossCursor))
        if hv != self._poly.get("hover"):
            self._poly["hover"] = hv
            self._draw_poly()

    def obj_context(self, it):
        """(PageObjects, Mapper) der Seite eines PageItems – Objekte aus der Originaldatei der Quelle."""
        from . import objsel
        src = self.doc.sources[it.ref.src]
        if getattr(self.doc, "viewer", False):          # 255: Viewer-Modus – keine Aufbereitung
            po = objsel.empty_page(src.path, it.ref.index)
            return po, po.mapper(it.box, it.ref.rot)
        busy = QApplication.overrideCursor() is None
        if busy:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            po = objsel.page_objects(src.path, it.ref.index)
        finally:
            if busy:
                QApplication.restoreOverrideCursor()
        return po, po.mapper(it.box, it.ref.rot)

    def split_of(self, it):
        """(Wörter mit aufgehobener Gruppierung, Objekte mit aufgehobener Kombination) der Seite eines PageItems."""
        if not self.doc or not hasattr(self.doc, "split_of"):
            return frozenset(), frozenset()
        return self.doc.split_of(it.ref.src, it.ref.index)

    def combos_of(self, it):
        """Eigene Kombinationen aus Teilen {Objekt: [Teile-Tupel]} der Seite eines PageItems."""
        if not self.doc or not hasattr(self.doc, "combos_of"):
            return {}
        return self.doc.combos_of(it.ref.src, it.ref.index)

    # ---- Gruppen (Punkt 102, seit 1.9.4) ---------------------------------------------------------------------
    def obj_groups(self, it):
        if not self.doc or not hasattr(self.doc, "groups_of"):
            return ()
        return self.doc.groups_of(it.ref.src, it.ref.index)[0]

    def cut_groups(self, it):
        if not self.doc or not hasattr(self.doc, "groups_of"):
            return ()
        return self.doc.groups_of(it.ref.src, it.ref.index)[1]

    def expand_obj_groups(self, it, po, items):
        """Auswahl um ganze Gruppen erweitern (Klick auf ein Element = äußerste Gruppe); Objekte mit aufgehobener
        Kombination stehen für ihre Teile."""
        from . import groups, objsel
        gs = self.obj_groups(it)
        if not gs:
            return set(items)
        free, split = self.split_of(it)
        combos = self.combos_of(it)
        out = set()
        for x in groups.expand(gs, items):
            if not isinstance(x, tuple) and x in split and 0 <= x < len(po.objs):
                out |= {y[0] for y in objsel._items_of(po, po.objs[x], split, combos)}
            else:
                out.add(x)
        return objsel.with_word(po, out, free)

    def expand_cut_groups(self, it, ids, units=None):
        """Markierte Schneidekonturen um ganze Konturgruppen erweitern."""
        from . import groups
        gs = self.cut_groups(it)
        if not gs:
            return set(ids)
        units = units if units is not None else self._cut_units(it)
        match, _by = groups.cut_resolver(gs, units)
        out = set(ids)
        for uid in ids:
            t = groups.top_of(gs, uid, match)
            if t is None:
                continue
            sigs = groups.leaves(gs, t)
            out |= {u["id"] for u in units if any(match(sg, u["id"]) for sg in sigs)}
        return out

    # ---- Inhalt im Behälter bearbeiten (Punkt 210 Stufe 2, seit 1.16.32) ----------------------------------------
    def box_edit_active(self):
        return self._box_edit is not None

    def box_edit_members(self):
        return set(self._box_edit["members"]) if self._box_edit is not None else set()

    def set_box_edit(self, it, members, hole, frames):
        """Bearbeitungsmodus: nur die Inhalte members sind wählbar, die Seite außerhalb des Behälterpfads (hole,
        Linienzüge in Seitenkoordinaten wie angezeigt) wird abgeblendet, frames = volle Umrisse der Inhalte."""
        self._remove_box_edit_items()
        self._box_edit = {"uid": it.ref.uid, "members": set(members), "hole": hole or [], "frames": frames or [],
                          "items": []}
        self._draw_box_edit()

    def end_box_edit(self, notify=False):
        if self._box_edit is None:
            return
        self._remove_box_edit_items()
        self._box_edit = None
        if notify:
            self.box_edit_ended.emit()

    def _remove_box_edit_items(self):
        be = self._box_edit
        for gi in (be or {}).get("items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        if be is not None:
            be["items"] = []

    @staticmethod
    def _poly_path(polys):
        path = QPainterPath()
        for pts in polys:
            if len(pts) < 3:
                continue
            sub = QPainterPath(QPointF(*pts[0]))
            for q in pts[1:]:
                sub.lineTo(QPointF(*q))
            sub.closeSubpath()
            path.addPath(sub)
        return path

    def _draw_box_edit(self):
        be = self._box_edit
        if be is None:
            return
        self._remove_box_edit_items()
        it = self._item_by_uid(be["uid"])
        if it is None or it.scene() is None:
            return
        hole = self._poly_path(be["hole"])
        page = QPainterPath()
        page.addRect(QRectF(0, 0, it.w, it.h))
        dim = QGraphicsPathItem(page.subtracted(hole), it)
        dim.setPen(Qt.NoPen)
        dim.setBrush(QBrush(QColor(235, 235, 235, 185)))
        dim.setZValue(10.5)
        be["items"].append(dim)
        if be["frames"]:
            pen = QPen(QColor(230, 0, 126), 1.0, Qt.DashLine)
            pen.setCosmetic(True)
            fr = QGraphicsPathItem(self._poly_path(be["frames"]), it)
            fr.setPen(pen)
            fr.setBrush(Qt.NoBrush)
            fr.setZValue(10.6)
            be["items"].append(fr)
        for col, w, dash in ((QColor(255, 255, 255), 3.0, False), (QColor(0, 120, 215), 1.4, True)):
            pen = QPen(col, w, Qt.DashLine if dash else Qt.SolidLine)
            pen.setCosmetic(True)
            gi = QGraphicsPathItem(hole, it)
            gi.setPen(pen)
            gi.setBrush(Qt.NoBrush)
            gi.setZValue(10.7)
            be["items"].append(gi)

    def _box_edit_pick(self, vpos, mods):
        """Klick im Bearbeitungsmodus: Inhalt unter dem Zeiger wählen (auch außerhalb des Behälterpfads, solange er
        dort liegt); daneben beendet den Modus. True, wenn der Klick erledigt ist."""
        from . import objsel
        be = self._box_edit
        it, p = self._item_at_view(QPointF(vpos))
        if it is None or it.ref.uid != be["uid"]:
            self.end_box_edit(notify=True)
            return False
        po, mapper = self.obj_context(it)
        pt = objsel.to_pdf(mapper, p.x(), p.y())
        _free, split = self.split_of(it)
        hs = [h for h in objsel.hits(po, pt, 3.0 / max(self.z, 1e-6), split, self.combos_of(it))
              if objsel.base_index(h) in be["members"]]
        if not hs:
            inside = any(self._poly_path([f]).contains(p) for f in be["frames"])
            if inside:                                 # in der vollen Fläche eines Inhalts (außerhalb des Rahmens)
                for f_k, f in enumerate(be["frames"]):
                    if self._poly_path([f]).contains(p):
                        hs = [sorted(be["members"])[min(f_k, len(be["members"]) - 1)]]
                        break
        if not hs:
            self.end_box_edit(notify=True)
            return False
        shift = bool(mods & Qt.ShiftModifier)
        self.set_obj_selection(it, {hs[0]}, toggle=shift, add=shift)
        if self._osel is not None:
            self._osel["last"] = objsel.base_index(hs[0])
        return True

    def group_member_pick(self, vpos, toggle=False):
        """Strg+Klick (Punkt 102): ein einzelnes Element (Objekt bzw. Schneidekontur) wählen, auch innerhalb einer
        Gruppe oder eines Wortes. True, wenn etwas getroffen wurde."""
        from . import objsel
        it, p = self._item_at_view(QPointF(vpos))
        if it is None:
            return False
        cid = self._cut_hit(it, p)
        if cid is not None:
            self.set_cut_selection(it, [cid], toggle=toggle)
            return True
        po, mapper = self.obj_context(it)
        pt = objsel.to_pdf(mapper, p.x(), p.y())
        _free, split = self.split_of(it)
        hs = self._layer_filter(po, objsel.hits(po, pt, 3.0 / max(self.z, 1e-6), split, self.combos_of(it)))
        if not hs:
            self._hint("Strg+Klick: kein Objekt unter dem Zeiger")
            return False
        self.set_obj_selection(it, {hs[0]}, toggle=toggle, add=toggle)
        return True

    def obj_selection(self):
        """(PageItem, PageObjects, Objektnummern) der aktuellen Auswahl oder None."""
        if not self._osel or not self._osel["idx"]:
            return None
        it = self._item_by_uid(self._osel["uid"])
        if it is None:
            return None
        po, _m = self.obj_context(it)
        return it, po, set(self._osel["idx"])

    def clear_obj_selection(self):
        changed = bool(self._osel and self._osel["idx"])
        if self._box_edit is not None:
            self.end_box_edit(notify=True)
        self._osel = None
        if self._sel_last is not None and self._sel_last[0] == "page":
            self._sel_last = None                      # 265: Seitenbezug endet mit der Auswahl
        self._remove_osel_items()
        if self._csel and self._csel.get("ids"):       # 254: übrige Schneidekonturen behalten ihre Griffe
            self._draw_csel()
        if changed:
            self.obj_selection_changed.emit()

    def set_ghosts(self, offsets):
        """Vorschau „Kopieren in Reihe“ (203): Umrisse der Auswahl je Versatz (dx, dy, Seitenkoordinaten wie angezeigt)
        gestrichelt; leere Liste/None entfernt die Vorschau."""
        for gi in getattr(self, "_ghost_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._ghost_items = []
        op = getattr(self, "_osel_path", None)
        if not offsets or not op or self._osel is None:
            return
        it, path = op
        if it.scene() is None:
            return
        pen = QPen(QColor(230, 0, 126), 1.2, Qt.DashLine)
        pen.setCosmetic(True)
        for dx, dy in offsets[:2000]:
            gi = QGraphicsPathItem(path.translated(dx, dy), it)
            gi.setPen(pen)
            gi.setBrush(QBrush(QColor(230, 0, 126, 25)))
            gi.setZValue(12)
            self._ghost_items.append(gi)

    def set_tool_preview(self, it, polys):
        """270: Vorschau eines Werkzeugs (Ecken, Rundungen schärfen, Glätten) – Linienzüge in Seitenkoordinaten wie
        angezeigt [(Punkte, geschlossen)], rot gestrichelt über der Seite; None/leer entfernt die Vorschau."""
        for gi in getattr(self, "_tprev_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._tprev_items = []
        if not polys or it is None or it.scene() is None:
            return
        path = QPainterPath()
        for pts, closed in polys:
            if len(pts) < 2:
                continue
            sub = QPainterPath(QPointF(*pts[0]))
            for q in pts[1:]:
                sub.lineTo(QPointF(*q))
            if closed:
                sub.closeSubpath()
            path.addPath(sub)
        for col, w, z, dash in ((QColor(255, 255, 255), 3.2, 13.0, False), (QColor(230, 0, 60), 1.6, 13.5, True)):
            pen = QPen(col, w, Qt.DashLine if dash else Qt.SolidLine)
            pen.setCosmetic(True)
            gi = QGraphicsPathItem(path, it)
            gi.setPen(pen)
            gi.setBrush(Qt.NoBrush)
            gi.setZValue(z)
            self._tprev_items.append(gi)

    def _remove_osel_items(self):
        for gi in self._osel_items:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._osel_items = []
        self._set_hold_mark(None)

    def set_obj_selection(self, it, idxs, add=False, toggle=False, keep_cuts=False):
        idxs = set(idxs)
        self._xf_preview = None
        if not (keep_cuts and self._csel and self._csel["uid"] == it.ref.uid):
            self.clear_cut_selection()
        if self._osel is None or self._osel["uid"] != it.ref.uid or not (add or toggle):
            self._osel = {"uid": it.ref.uid, "idx": set()}
            if self._sel_last is not None and self._sel_last[0] == "page":
                self._sel_last = None                  # 265: neue Auswahl beendet den Seitenbezug
        cur = self._osel["idx"]
        if toggle and idxs and idxs <= cur:
            cur -= idxs
        else:
            cur |= idxs
        be = self._box_edit
        if be is not None and (be["uid"] != it.ref.uid or not cur <= be["members"]):
            self.end_box_edit(notify=True)
        self._draw_osel()
        self.obj_selection_changed.emit()

    def _draw_osel(self):
        if (not self._osel or not self._osel.get("idx")) and self._xf_cut:
            return                                     # 248: Griffe gehören den markierten Schneidekonturen
        self._remove_osel_items()
        if not self._osel or not self._osel["idx"]:
            return
        if self.snap_on and self._xf_drag is None:
            QTimer.singleShot(60, self._prebuild_snap)      # Fangziele im Leerlauf vorbereiten (225)
        it = self._item_by_uid(self._osel["uid"])
        if it is None:
            return
        from . import objsel
        po, mapper = self.obj_context(it)
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        for i in sorted(self._osel["idx"], key=lambda x: (objsel.base_index(x), repr(x))):
            g = objsel.item_geom(po, i)
            if g is None:
                continue
            for poly in getattr(g, "geoms", [g]):
                if poly.geom_type != "Polygon":
                    continue
                for ring in [poly.exterior, *poly.interiors]:
                    pts = [mapper(p) for p in ring.coords]
                    if len(pts) < 3:
                        continue
                    sub = QPainterPath(QPointF(*pts[0]))
                    for q in pts[1:]:
                        sub.lineTo(QPointF(*q))
                    sub.closeSubpath()
                    path.addPath(sub)
        gi = QGraphicsPathItem(path, it)
        pen = QPen(QColor(0, 120, 255), 1.6)
        pen.setCosmetic(True)
        gi.setPen(pen)
        gi.setBrush(QBrush(QColor(0, 120, 255, 45)))
        gi.setZValue(11)
        self._osel_items.append(gi)
        self._osel_path = (it, QPainterPath(path))
        if self._sel_last is not None and self._sel_last[0] == "page" and self._sel_last[1] == it.ref.uid:
            pr = QGraphicsRectItem(QRectF(0, 0, it.w, it.h), it)        # 265: Seite ist Bezug fürs Ausrichten
            ppen = QPen(QColor(255, 140, 0), 2.0, Qt.DashLine)
            ppen.setCosmetic(True)
            pr.setPen(ppen)
            pr.setBrush(Qt.NoBrush)
            pr.setZValue(11.5)
            self._osel_items.append(pr)
        self._draw_group_frames(it, po, mapper)
        if self.select_tool and self._nodes is None:
            R = path.boundingRect()
            if self.mixed_selection():                 # 254: Rahmen um Objekte und freie Schneidekonturen
                cr = self._free_cut_rect(it)
                if cr is not None:
                    R = R.united(cr)
            if self.sel_locked():
                self._draw_lock_marks(it, R)
            else:
                self._draw_xf_handles(it, R)
        if self._xf_preview is not None:
            self._apply_preview(self._xf_preview)

    # ---- Griffe: Verschieben/Skalieren/Drehen (Punkt 155, seit 1.13.0) -------------------------------------------
    XF_HANDLES = ((0, 0), (.5, 0), (1, 0), (1, .5), (1, 1), (.5, 1), (0, 1), (0, .5))
    XF_HANDLE_OFF = 10.0            # Abstand der Griffe vom Rahmen (Bildschirmpixel, seit 1.15.8)

    def xf_pivot_point(self):
        """Drehpunkt (Seitenkoordinaten wie angezeigt): frei gesetzt oder Bezugspunkt des Auswahlrahmens."""
        if self._xf_pivot is not None and self._xf_pivot_page == self.current():
            return QPointF(self._xf_pivot)
        R = self._xf_R
        if R is None:
            return None
        return QPointF(R.left() + self.xf_anchor[0] * R.width(), R.top() + self.xf_anchor[1] * R.height())

    def set_xf_pivot(self, p):
        self._xf_pivot = QPointF(p) if p is not None else None
        self._xf_pivot_page = self.current()
        self._draw_osel()

    # ---- Messwerkzeug (Punkt 172, seit 1.13.2): Rechteck wie in ProofView -----------------------------------------
    def set_measure_tool(self, on):
        self.measure_tool = bool(on)
        if on:
            self.zoom_tool = False
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor)
        else:
            self.clear_measure()
            if self.select_tool or self.crop_tool or self.draw_tool or self._nodes is not None:
                self.setDragMode(QGraphicsView.NoDrag)
                self.viewport().setCursor(Qt.CrossCursor if (self.crop_tool or self.draw_tool) else Qt.ArrowCursor)
            elif self.text_mode:
                self.setDragMode(QGraphicsView.NoDrag)
                self.viewport().setCursor(Qt.IBeamCursor)
            else:
                self.setDragMode(QGraphicsView.ScrollHandDrag)
                self.viewport().unsetCursor()

    def clear_measure(self):
        had = self._meas is not None
        self._meas = None
        self._meas_remove()
        if had:
            self.measure_changed.emit("")

    def _meas_remove(self):
        for gi in self._meas_items:
            try:
                if gi.scene() is not None:
                    gi.scene().removeItem(gi)
            except RuntimeError:                            # Seite inzwischen neu aufgebaut
                pass
        self._meas_items = []

    def _meas_point(self, e, it):
        p = it.mapFromScene(self.mapToScene(e.position().toPoint()))
        x, y = p.x(), p.y()
        if self.snap_on and not (e.modifiers() & Qt.AltModifier):
            sx, sy, k = self.snapper(it).snap(x, y, 8.0 / self._view_scale())
            if k:
                return QPointF(sx, sy), (sx, sy, k)
        return QPointF(x, y), None

    def _meas_hit(self, vpos):
        m = self._meas
        if m is None:
            return None
        it = self._item_by_uid(m["uid"])
        if it is None:
            return None
        p = it.mapFromScene(self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos))
        r = m["r"]
        tol = 7.0 / self._view_scale()
        best = None
        for k, (ax, ay) in enumerate(self.XF_HANDLES):
            q = QPointF(r.left() + ax * r.width(), r.top() + ay * r.height())
            d = math.hypot(p.x() - q.x(), p.y() - q.y())
            if d <= tol and (best is None or d < best[0]):
                best = (d, k)
        return best[1] if best else None

    def _meas_press(self, e):
        h = self._meas_hit(e.position())
        if h is not None:
            self._meas["drag"] = h
            return True
        it, _p = self._item_at_view(e.position())
        if it is None:
            return False
        p, mark = self._meas_point(e, it)
        self._meas = {"uid": it.ref.uid, "r": QRectF(p, p), "drag": 4, "mark": mark}
        if not self.measure_tool:
            self.measure_requested.emit()
        self._meas_draw()
        return True

    def _meas_move(self, e):
        m = self._meas
        it = self._item_by_uid(m["uid"])
        if it is None:
            return
        p, m["mark"] = self._meas_point(e, it)
        r = QRectF(m["r"])
        ax, ay = self.XF_HANDLES[m["drag"]]
        if ax == 0:
            r.setLeft(p.x())
        elif ax == 1:
            r.setRight(p.x())
        if ay == 0:
            r.setTop(p.y())
        elif ay == 1:
            r.setBottom(p.y())
        if r.width() < 0 or r.height() < 0:                 # über die Gegenseite gezogen: Griff wechselt
            nx = (1 - ax) if r.width() < 0 and ax != .5 else ax
            ny = (1 - ay) if r.height() < 0 and ay != .5 else ay
            r = r.normalized()
            m["drag"] = self.XF_HANDLES.index((nx, ny))
        m["r"] = r
        self._meas_draw()

    def _meas_draw(self):
        from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsSimpleTextItem, QGraphicsItem
        self._meas_remove()
        m = self._meas
        if m is None:
            return
        it = self._item_by_uid(m["uid"])
        if it is None:
            return
        r = m["r"]
        mm = 25.4 / 72.0
        col = QColor(230, 0, 126)
        fr = QGraphicsRectItem(r, it)
        pen = QPen(col, 1.4)
        pen.setCosmetic(True)
        fr.setPen(pen)
        fr.setBrush(QBrush(QColor(230, 0, 126, 25)))
        fr.setZValue(20)
        self._meas_items.append(fr)
        w, h = r.width() * mm, r.height() * mm
        dia = math.hypot(w, h)

        def label(txt, pos, anchor):
            t = QGraphicsSimpleTextItem(txt, it)
            t.setBrush(QBrush(QColor(255, 255, 255)))
            t.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            br = t.boundingRect()
            ox = {"c": -br.width() / 2, "l": 4}[anchor[0]]
            oy = {"t": -br.height() - 4, "c": -br.height() / 2}[anchor[1]]
            bg = QGraphicsRectItem(QRectF(ox - 3, oy - 1, br.width() + 6, br.height() + 2), it)
            bg.setBrush(QBrush(col))
            bg.setPen(QPen(Qt.NoPen))
            bg.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            bg.setPos(pos)
            bg.setZValue(21)
            t.setPos(pos)
            t.setTransform(QTransform.fromTranslate(ox, oy))
            t.setZValue(22)
            self._meas_items += [bg, t]
        f = lambda v: f"{v:.2f} mm".replace(".", ",")     # noqa: E731
        label(f(w), QPointF(r.center().x(), r.top()), ("c", "t"))
        label(f(h), QPointF(r.right(), r.center().y()), ("l", "c"))
        for k, (ax, ay) in enumerate(self.XF_HANDLES):
            g = QGraphicsRectItem(QRectF(-3.5, -3.5, 7, 7), it)
            g.setBrush(QBrush(QColor(255, 255, 255)))
            g.setPen(QPen(col, 1.2))
            g.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            g.setPos(QPointF(r.left() + ax * r.width(), r.top() + ay * r.height()))
            g.setZValue(23)
            self._meas_items.append(g)
        if m.get("mark"):
            for gi in snap_mark_items(it, *m["mark"]):
                self._meas_items.append(gi)
        self.measure_changed.emit(f"Messen: Breite {f(w)} · Höhe {f(h)} · Diagonale {f(dia)}"
                                  + (f" · Winkel {math.degrees(math.atan2(h, w)):.1f}°".replace(".", ",")
                                     if w > 1e-6 else ""))

    def sel_locked(self):
        """Auswahl enthält ein gesperrtes Objekt (Punkt 171)."""
        if not self._osel or not self._osel.get("idx") or self.lock_fn is None:
            return False
        it = self._item_by_uid(self._osel["uid"])
        return bool(it is not None and self.lock_fn(it, self._osel["idx"]))

    def _draw_lock_marks(self, it, R):
        """Gesperrte Auswahl: Rahmen mit Schlössern statt Griffen (wie CorelDRAW)."""
        from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsPathItem, QGraphicsItem
        self._xf_R = QRectF(R)
        self._xf_handles = []
        frame = QGraphicsRectItem(R, it)
        pen = QPen(QColor(40, 40, 40), 1, Qt.DashLine)
        pen.setCosmetic(True)
        frame.setPen(pen)
        frame.setZValue(12)
        self._osel_items.append(frame)
        lock = QPainterPath()
        lock.addRect(QRectF(-4, -1, 8, 6))
        arc = QPainterPath()
        arc.moveTo(-2.5, -1)
        arc.lineTo(-2.5, -3)
        arc.arcTo(QRectF(-2.5, -5.5, 5, 5), 180, -180)
        arc.lineTo(2.5, -1)
        for ax, ay in ((0, 0), (1, 0), (1, 1), (0, 1)):
            for pth, brush in ((lock, QBrush(QColor(60, 60, 60))), (arc, Qt.NoBrush)):
                g = QGraphicsPathItem(pth, it)
                g.setPen(QPen(QColor(60, 60, 60), 1.2))
                g.setBrush(brush)
                g.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
                g.setPos(QPointF(R.left() + ax * R.width(), R.top() + ay * R.height()))
                g.setZValue(13)
                g.setData(0, "handle")
                self._osel_items.append(g)

    def _draw_xf_handles(self, it, R):
        from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem
        self._xf_R = QRectF(R)
        self._xf_handles = []
        if R.width() <= 0 and R.height() <= 0:
            return
        frame = QGraphicsRectItem(R, it)
        pen = QPen(QColor(40, 40, 40), 1, Qt.DashLine)
        pen.setCosmetic(True)
        frame.setPen(pen)
        frame.setZValue(12)
        self._osel_items.append(frame)
        rot = self._xf_mode == "rotate"
        anc = tuple(self.xf_anchor)
        self._xf_hoff = {}
        for k, (ax, ay) in enumerate(self.XF_HANDLES):
            pt = QPointF(R.left() + ax * R.width(), R.top() + ay * R.height())
            on = (ax, ay) == anc
            fill = QBrush(QColor(0, 120, 255) if on else QColor(255, 255, 255))
            # Griffe etwas außerhalb des Rahmens (wie CorelDRAW), damit Ecken und Kantenmitten des Objekts als
            # Haltepunkte greifbar bleiben (225); Bezugspunkte an den Kantenmitten beim Drehen bleiben am Rahmen
            ox = oy = 0.0
            if not (rot and k % 2 == 1):
                ox, oy = (ax - .5) * 2 * self.XF_HANDLE_OFF, (ay - .5) * 2 * self.XF_HANDLE_OFF
            self._xf_hoff[k] = (ox, oy)
            if rot and k % 2 == 0:
                g = QGraphicsEllipseItem(QRectF(-5 + ox, -5 + oy, 10, 10), it)
                g.setBrush(fill)
                g.setPen(QPen(QColor(0, 120, 255), 1.6))
                kind = "rot"
            elif rot:
                g = QGraphicsRectItem(QRectF(-3, -3, 6, 6), it)        # Bezugspunkt auch an den Kantenmitten
                g.setBrush(fill)
                g.setPen(QPen(QColor(0, 120, 255), 1.0))
                kind = "anchor"
            else:
                g = QGraphicsRectItem(QRectF(-4 + ox, -4 + oy, 8, 8), it)
                g.setBrush(fill)
                g.setPen(QPen(QColor(0, 120, 255), 1.4))
                kind = "scale"
            g.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            g.setPos(pt)
            g.setZValue(13)
            g.setData(0, "handle")
            self._osel_items.append(g)
            self._xf_handles.append((kind, k, pt))
        if True:                                            # Mitte als neunter Bezugspunkt (auch beim Drehen, 182)
            on = anc == (.5, .5)
            g = QGraphicsEllipseItem(QRectF(-3.5, -3.5, 7, 7), it)
            g.setBrush(QBrush(QColor(0, 120, 255) if on else QColor(255, 255, 255)))
            g.setPen(QPen(QColor(0, 120, 255), 1.2))
            g.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            g.setPos(R.center())
            g.setZValue(13)
            g.setData(0, "handle")
            self._osel_items.append(g)
            self._xf_handles.append(("anchor", 8, R.center()))
        if self._xf_pivot is not None and self._xf_pivot_page != self.current():
            self._xf_pivot = None                       # Drehpunkt gehört zu einer anderen Seite
        if rot:
            pv = self._xf_pivot if self._xf_pivot is not None else \
                QPointF(R.left() + anc[0] * R.width(), R.top() + anc[1] * R.height())
            path = QPainterPath()
            path.addEllipse(QRectF(-5, -5, 10, 10))
            path.moveTo(-8, 0)
            path.lineTo(8, 0)
            path.moveTo(0, -8)
            path.lineTo(0, 8)
            g = QGraphicsPathItem(path, it)
            g.setPen(QPen(QColor(0, 120, 255), 1.4))
            g.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            g.setPos(pv)
            g.setZValue(13)
            g.setData(0, "handle")
            self._osel_items.append(g)
            self._xf_handles.append(("pivot", -1, pv))

    def _apply_preview(self, T):
        qt = QTransform(T[0], T[1], T[2], T[3], T[4], T[5])
        for gi in self._osel_items:
            if gi.data(0) == "handle":
                gi.setVisible(False)
            else:
                gi.setTransform(qt)
        if self._xf_cut:                                # 248 (bzw. 254 gemischt)
            for gi in self._csel_items:
                gi.setTransform(qt)

    def preview_transform(self, T):
        """Vorschau einer Matrix (Seitenkoordinaten wie angezeigt) auf den Auswahlumrissen (Pfeiltasten)."""
        self._xf_preview = list(T) if T is not None else None
        if T is None:
            self._ph_clear(None)
            self._xf_redraw()
        else:
            self._apply_preview(T)

    def _xf_redraw(self):
        if self._xf_cut and not (self._osel and self._osel.get("idx")):
            self._draw_csel()
        elif self.mixed_selection():
            self._draw_csel()
            self._draw_osel()
        else:
            self._draw_osel()

    def cut_xf_active(self):
        """248: Griffe gehören zu markierten Schneidekonturen."""
        return bool(self._xf_cut) and not (self._osel and self._osel.get("idx"))

    def _xf_uid(self):
        """Seite der Griffe: Objektauswahl bzw. transformierbare Schneidekonturen (248)."""
        if self._osel and self._osel.get("idx"):
            return self._osel["uid"]
        if self._xf_cut:
            return self._xf_cut["uid"]
        return None

    def cut_xf_ok(self, units):
        """248: lassen sich die markierten Schneidekonturen wie Objekte verändern? Ja, wenn alle aus Formen ohne eigenes
        Objekt bestehen (gezeichnet mit „Als Schneidekontur“ bzw. Objekt nicht mehr zugeordnet)."""
        if not self.doc or not units:
            return False
        from . import cutshape
        for u in units:
            if u.get("kind") != "sel" or u.get("member"):
                return False
            for k in (u.get("keys") or [u.get("key")]):
                if self.doc.sel_rules.get(k) != cutshape.SHAPE_ONLY or not self.doc.sel_shape.get(k):
                    return False
        return True

    def _cut_xf_owners(self, it, ids):
        return {self.cut_owner(n) for n, u in enumerate(self._cut_units(it)) if u["id"] in ids}

    def _xf_hit(self, vpos):
        uid = self._xf_uid()
        it = self._item_by_uid(uid) if uid is not None else None
        if it is None or not self._xf_handles:
            return None
        sp = self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos)
        p = it.mapFromScene(sp)
        vs = self._view_scale()
        tol = 7.0 / vs
        best = None
        hoff = getattr(self, "_xf_hoff", {})
        for kind, k, pt in self._xf_handles:
            ox, oy = hoff.get(k, (0.0, 0.0)) if kind in ("scale", "rot") else (0.0, 0.0)
            d = math.hypot(p.x() - pt.x() - ox / vs, p.y() - pt.y() - oy / vs)
            if kind == "pivot" and d <= tol:                # Drehpunkt hat Vorrang vor Griffen darunter (182)
                return ("pivot", k)
            if d <= tol and (best is None or d < best[0]):
                best = (d, kind, k)
        return (best[1], best[2]) if best else None

    def _xf_on_selected(self, vpos):
        """Liegt der Punkt auf einem markierten Objekt? (it, Basisnummer) bzw. None."""
        from . import objsel
        if self._xf_cut and not (self._osel and self._osel.get("idx")):      # 248: Schneidekontur unter dem Punkt
            it, p = self._item_at_view(vpos)
            if it is None or it.ref.uid != self._xf_cut["uid"]:
                return None
            cid = self._cut_hit(it, p)
            return (it, -1) if cid in self._xf_cut["ids"] else None
        if not self._osel or not self._osel.get("idx"):
            return None
        it, p = self._item_at_view(vpos)
        if it is None or it.ref.uid != self._osel["uid"]:
            return None
        po, mapper = self.obj_context(it)
        pt = objsel.to_pdf(mapper, p.x(), p.y())
        free, split = self.split_of(it)
        if self._xf_cut and self.mixed_selection():   # 254: auch auf einer markierten Schneidekontur
            cid = self._cut_hit(it, p)
            if cid in self._xf_cut["ids"]:
                return it, -1
        hs = self._layer_filter(po, objsel.hits(po, pt, 3.0 / max(self.z, 1e-6), split, self.combos_of(it)))
        base = {objsel.base_index(i) for i in self._osel["idx"]}
        for h in hs:
            if objsel.base_index(h) in base:
                return it, objsel.base_index(h)
        return None

    def snapper(self, it, exclude=()):
        """Fangziele der Seite: Grundlage je Seitenfassung zwischengespeichert, ausgeschlossene Objekte (z. B. die
        gerade verschobenen) werden erst bei der Abfrage herausgefiltert (seit 1.15.8, Punkt 225)."""
        from . import snap
        po, mapper = self.obj_context(it)
        units = self._cut_units(it)                  # Schneidekonturen sind ebenfalls Fangziele (249, seit 1.15.14)
        gd, grev = self.snap_guides(it)               # 320: Hilfslinien als Fangziele
        key = (it.ref.uid, it.ref.src, it.ref.index, it.ref.rot, self.doc.box if self.doc else None, id(po),
               len(po.objs), round(float(it.w), 3), round(float(it.h), 3), id(units), len(units), grev, gd)
        if self._snapper is None or self._snapper[0] != key or self._snapper[2] is not po:
            self._snapper = (key, snap.SnapBase(_SnapPage(po, units), mapper, (it.w, it.h), guides=gd), po)
        return self._snapper[1].view(exclude)

    @staticmethod
    def cut_owner(n):
        """Fang-Eigentümer der n-ten Schneidekontur (für exclude): negative Zahlen unter −1 (−1 = Seite)."""
        return -100 - int(n)

    def _prebuild_snap(self):
        """Fangziele der aktuellen Seite im Leerlauf vorbereiten, damit das erste Ziehen nicht wartet (225)."""
        try:
            if not self.snap_on or not self._osel or self._xf_drag is not None:
                return
            it = self._item_by_uid(self._osel["uid"])
            if it is not None:
                from . import objsel
                self.snapper(it, exclude={objsel.base_index(i) for i in self._osel["idx"]})
                self._hold_points(it)
        except Exception:
            pass

    # ---- Schneller Neuaufbau nach dem Bearbeiten (224) ---------------------------------------------------------
    def patch_next(self, uid, old_rects, new_idxs):
        """Nach der nächsten Neuaufstellung der Seite uid nur den geänderten Bereich neu rendern: alte Rechtecke
        (Seitenkoordinaten wie angezeigt) plus die neuen Objekte new_idxs der neuen Fassung."""
        self._patch_next[uid] = (list(old_rects), list(new_idxs))

    def _start_patch(self, it, pn):
        old_rects, new_idxs = pn
        po, mapper = self.obj_context(it)
        xs0, ys0, xs1, ys1 = [], [], [], []
        for r in old_rects:
            xs0.append(r[0]), ys0.append(r[1]), xs1.append(r[2]), ys1.append(r[3])
        for j in new_idxs:
            if not (0 <= j < len(po.objs)):
                raise ValueError("Objekt fehlt")
            g = po.objs[j].geom
            if g is None or g.is_empty:
                continue
            b = g.bounds
            a, c = mapper((b[0], b[1])), mapper((b[2], b[3]))
            xs0.append(min(a[0], c[0])), ys0.append(min(a[1], c[1]))
            xs1.append(max(a[0], c[0])), ys1.append(max(a[1], c[1]))
        if not xs0:
            self._ph_clear(it.ref.uid)
            return
        m = 2.0 + 3.0 / max(it.base_scale or 1.0, 1e-6)    # Kantenglättung, Gehrungen
        clip = (max(0.0, min(xs0) - m), max(0.0, min(ys0) - m), min(it.w, max(xs1) + m), min(it.h, max(ys1) + m))
        if clip[2] <= clip[0] or clip[3] <= clip[1]:
            self._ph_clear(it.ref.uid)
            return
        src = self.doc.sources[it.ref.src]
        self._patch_seq += 1
        wait = 0
        jobs = [("pbase", it.base_scale, clip)]
        if it.tile_info is not None:
            tc = it.tile_info[1]
            ic = (max(clip[0], tc[0]), max(clip[1], tc[1]), min(clip[2], tc[2]), min(clip[3], tc[3]))
            if ic[2] > ic[0] and ic[3] > ic[1]:
                jobs.append(("ptile", it.tile_info[0], ic))
        for kind, sc, cl in jobs:
            self.worker.request(("cvp", self.cid, kind, it.ref, it.box, it.spot, self._patch_seq), src.disp_path,
                                it.ref.index, it.ref.rot, sc, clip=cl, prio=-1,
                                meta=(self.cid, it.ref, kind, sc, cl, it.box, (it.spot, it.gen)),
                                box=it.box, spot=it.spot, layers=self._layers())
            wait += 1
        it._patch_wait = wait

    def _sel_outline_path(self, it):
        """Umrisse der markierten Objekte als QPainterPath (Seitenkoordinaten wie angezeigt)."""
        from . import objsel
        po, mapper = self.obj_context(it)
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        for i in sorted(self._osel["idx"], key=lambda x: (objsel.base_index(x), repr(x))):
            g = objsel.item_geom(po, i)
            if g is None:
                continue
            for poly in getattr(g, "geoms", [g]):
                if poly.geom_type != "Polygon":
                    continue
                for ring in [poly.exterior, *poly.interiors]:
                    pts = [mapper(p) for p in ring.coords]
                    if len(pts) < 3:
                        continue
                    sub = QPainterPath(QPointF(*pts[0]))
                    for q in pts[1:]:
                        sub.lineTo(QPointF(*q))
                    sub.closeSubpath()
                    path.addPath(sub)
        return path

    def show_placeholder(self, T):
        """224 (1): beim Loslassen die verschobenen Objekte sofort als Pixelbild an der Zielstelle zeigen und die alte
        Stelle mit der Seitenfarbe übermalen; das Teilbild der neuen Fassung ersetzt es unauffällig."""
        self._ph_clear(None)
        if not self._osel or not self._osel.get("idx") or T is None:
            return
        it = self._item_by_uid(self._osel["uid"])
        if it is None or it.base.pixmap().isNull() or not it.base.isVisible():
            return
        path = self._sel_outline_path(it)
        br = path.boundingRect()
        if br.isEmpty():
            return
        use_tile = it.tile_info is not None and not it.tile_stale and not it.tile.pixmap().isNull() and \
            _contains(it.tile_info[1], (br.left(), br.top(), br.right(), br.bottom()))
        if use_tile:
            src_pm = it.tile.pixmap()
            tc = it.tile_info[1]
            fx = src_pm.width() / max(tc[2] - tc[0], 1e-9)
            fy = src_pm.height() / max(tc[3] - tc[1], 1e-9)
            ox, oy = tc[0], tc[1]
        else:
            src_pm = it.base.pixmap()
            fx, fy = src_pm.width() / max(it.w, 1e-9), src_pm.height() / max(it.h, 1e-9)
            ox, oy = 0.0, 0.0
        x0, y0 = int(math.floor((br.left() - ox) * fx)) - 1, int(math.floor((br.top() - oy) * fy)) - 1
        x1, y1 = int(math.ceil((br.right() - ox) * fx)) + 1, int(math.ceil((br.bottom() - oy) * fy)) + 1
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(src_pm.width(), x1), min(src_pm.height(), y1)
        if x1 - x0 < 1 or y1 - y0 < 1 or (x1 - x0) * (y1 - y0) > 16_000_000:
            return
        crop = src_pm.copy(x0, y0, x1 - x0, y1 - y0)
        masked = QPixmap(crop.size())
        masked.fill(Qt.transparent)
        p = QPainter(masked)
        p.setRenderHint(QPainter.Antialiasing, True)
        to_px = QTransform(fx, 0, 0, fy, -(ox * fx) - x0, -(oy * fy) - y0)
        p.setClipPath(to_px.map(path))
        p.drawPixmap(0, 0, crop)
        p.end()
        # Pixelbild → Seitenkoordinaten, dann die Bearbeitung T
        place = QTransform(1.0 / fx, 0, 0, 1.0 / fy, ox + x0 / fx, oy + y0 / fy)
        qt = QTransform(T[0], T[1], T[2], T[3], T[4], T[5])
        self._ph = {"uid": it.ref.uid, "pm": masked, "path": path, "tf": place * qt, "brush": it.brush(),
                    "items": []}
        self._ph_attach()
        QTimer.singleShot(6000, lambda ph=self._ph: self._ph is ph and self._ph_clear(None))
        self.viewport().repaint()

    def _ph_attach(self):
        from PySide6.QtWidgets import QGraphicsPathItem, QGraphicsPixmapItem
        ph = self._ph
        for gi in ph["items"]:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        ph["items"] = []
        it = self._item_by_uid(ph["uid"])
        if it is None:
            self._ph = None
            return
        cover = QGraphicsPathItem(ph["path"], it)
        cover.setPen(Qt.NoPen)
        cover.setBrush(ph["brush"])
        cover.setZValue(2.5)
        moved = QGraphicsPixmapItem(ph["pm"], it)
        moved.setTransformationMode(Qt.SmoothTransformation)
        moved.setTransform(ph["tf"])
        moved.setZValue(2.6)
        ph["items"] = [cover, moved]

    def _ph_clear(self, uid):
        ph = self._ph
        if ph is None or (uid is not None and ph["uid"] != uid):
            return
        for gi in ph["items"]:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._ph = None

    # ---- Haltepunkte der Auswahl (225): Fangpunkte am markierten Objekt beim Darüberfahren zeigen, beim Ziehen
    # ---- daran festhalten und am Ziel einrasten ------------------------------------------------------------------
    def _hold_points(self, it):
        from . import snap
        po, mapper = self.obj_context(it)
        if self._xf_cut and not (self._osel and self._osel.get("idx")):      # 248: Punkte der Schneidekonturen
            import numpy as np
            units = [u for u in self._cut_units(it) if u["id"] in self._xf_cut["ids"]]
            key = (it.ref.uid, id(po), "cut", frozenset(self._xf_cut["ids"]), id(self._cut_units(it)))
            c = getattr(self, "_hold_cache", None)
            if c is not None and c[0] == key:
                return c[1], c[2]
            pp = []
            for u in units:
                pp += snap._geom_points(u["line"], None, mapper)
            pts = np.asarray([(x, y) for x, y, _k in pp], dtype=float).reshape(-1, 2)
            kinds = [k for _x, _y, k in pp]
            self._hold_cache = (key, pts, kinds)
            return pts, kinds
        mix = self._xf_cut is not None and self.mixed_selection()
        key = (it.ref.uid, id(po), frozenset(map(repr, self._osel["idx"])) if self._osel else None,
               frozenset(self._xf_cut["ids"]) if mix else None)
        c = getattr(self, "_hold_cache", None)
        if c is not None and c[0] == key:
            return c[1], c[2]
        pts, kinds = snap.object_points(po, mapper, self._osel["idx"] if self._osel else ())
        if mix:                                         # 254: Punkte der markierten Schneidekonturen dazu
            import numpy as np
            pp = []
            for u in self._cut_units(it):
                if u["id"] in self._xf_cut["ids"]:
                    pp += snap._geom_points(u["line"], None, mapper)
            if pp:
                pts = np.vstack([np.asarray(pts, dtype=float).reshape(-1, 2),
                                 np.asarray([(x, y) for x, y, _k in pp], dtype=float)])
                kinds = list(kinds) + [k for _x, _y, k in pp]
        self._hold_cache = (key, pts, kinds)
        return pts, kinds

    def _hold_hit(self, vpos):
        """Fangpunkt der Auswahl unter dem Mauszeiger: (x, y, Art) in Seitenkoordinaten bzw. None."""
        uid = self._xf_uid() if self.snap_on else None
        if uid is None:
            return None
        it = self._item_by_uid(uid)
        if it is None:
            return None
        try:
            pts, kinds = self._hold_points(it)
        except Exception:
            return None
        if not len(pts):
            return None
        import numpy as np
        p = it.mapFromScene(self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos))
        d = np.hypot(pts[:, 0] - p.x(), pts[:, 1] - p.y())
        k = int(np.argmin(d))
        if d[k] > 7.0 / self._view_scale():
            return None
        return float(pts[k, 0]), float(pts[k, 1]), kinds[k]

    def _set_hold_mark(self, h):
        if h == getattr(self, "_hold_hover", None):
            return
        for gi in getattr(self, "_hold_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._hold_items = []
        self._hold_hover = h
        uid = self._xf_uid()
        if h is None or uid is None:
            return
        it = self._item_by_uid(uid)
        if it is not None:
            self._hold_items = snap_mark_items(it, h[0], h[1], h[2], hold=True)

    def _xf_start(self, e, hit, hold=None):
        it = self._item_by_uid(self._xf_uid())
        sp = self.mapToScene(e.position().toPoint())
        p = it.mapFromScene(sp)
        R = QRectF(self._xf_R)
        from . import objsel
        cuts = None
        if self._osel and self._osel.get("idx"):
            base = {objsel.base_index(i) for i in self._osel["idx"]}
            if self._xf_cut and self.mixed_selection():     # 254: freie Schneidekonturen ziehen mit
                cuts = set(self._xf_cut["ids"])
                base |= self._cut_xf_owners(it, cuts)
        else:                                           # 248: Schneidekonturen – als Fangziel ausgenommen
            cuts = set(self._xf_cut["ids"])
            base = self._cut_xf_owners(it, cuts)
        self._xf_drag = {"hit": hit, "start": QPointF(p), "R": R, "uid": it.ref.uid, "moved": False,
                         "vstart": e.position(), "pivot": QPointF(self._xf_pivot if self._xf_pivot is not None else
                                                                  QPointF(R.left() + self.xf_anchor[0] * R.width(),
                                                                          R.top() + self.xf_anchor[1] * R.height())),
                         "base": base, "T": None, "hold": hold, "cuts": cuts}
        self._set_hold_mark(None)

    MAX_SNAP_NODES = 200

    def _xf_contour(self, it):
        """Fangpunkte der Auswahl an der Objektkontur (seit 1.13.3, Punkt 176): Knoten, Linienmitten, Mitte und
        Rahmenkantenmitten (Seitenkoordinaten wie angezeigt, seit 1.15.8 aus `snap.object_points`) sowie die
        Umrisslinien für „Kante an Knoten“."""
        from . import objsel, snap
        from shapely.geometry import MultiLineString
        po, mapper = self.obj_context(it)
        pts, kinds = self._hold_points(it)
        order = sorted(range(len(kinds)), key=lambda i: kinds[i] not in (snap.CENTER, snap.MID))
        nodes = [(float(pts[i, 0]), float(pts[i, 1])) for i in order]
        if len(nodes) > self.MAX_SNAP_NODES:                # Mitte/Kantenmitten zuerst, dann ausgedünnt
            head, rest = nodes[:5], nodes[5:]
            step = len(rest) / float(self.MAX_SNAP_NODES - 5)
            nodes = head + [rest[int(i * step)] for i in range(self.MAX_SNAP_NODES - 5)]
        lines = []
        if self._xf_cut:                                # 248 / 254
            for u in self._cut_units(it):
                if u["id"] in self._xf_cut["ids"]:
                    for ln in getattr(u["line"], "geoms", [u["line"]]):
                        cs = [tuple(mapper(q)) for q in ln.coords]
                        if len(cs) >= 2:
                            lines.append(cs)
        for item in (self._osel["idx"] if self._osel else ()):
            g = objsel.item_geom(po, item)
            if g is None or g.is_empty:
                continue
            for poly in getattr(g, "geoms", [g]):
                if poly.geom_type != "Polygon":
                    continue
                for ring in [poly.exterior, *poly.interiors]:
                    cs = [tuple(mapper(q)) for q in ring.coords]
                    if len(cs) >= 2:
                        lines.append(cs)
        out = {"nodes": nodes}
        if lines:
            out["outline"] = MultiLineString(lines)
        return out

    def _snap_edge_to_target(self, d, sn, dx, dy, tol):
        """Umgekehrter Fang: Kante der verschobenen Objekte an Knoten/Punkte der anderen. (ddx, ddy, Punkt, Art) bzw.
        None. Die Zielpunkte werden um −(dx, dy) zurückgeschoben und mit dem Umriss an der Ausgangslage verglichen."""
        import numpy as np
        import shapely
        ol = d.get("outline")
        if ol is None or not len(sn.pts):
            return None
        x0, y0, x1, y1 = ol.bounds
        P = sn.pts - np.array([dx, dy])
        m = (P[:, 0] >= x0 - tol) & (P[:, 0] <= x1 + tol) & (P[:, 1] >= y0 - tol) & (P[:, 1] <= y1 + tol)
        idx = np.nonzero(m)[0][:2000]
        if not len(idx):
            return None
        qs = shapely.points(P[idx])
        dd = shapely.distance(ol, qs)
        k = int(np.argmin(dd))
        if dd[k] > tol:
            return None
        i = int(idx[k])
        q = qs[k]
        near = ol.interpolate(ol.project(q))
        return q.x - near.x, q.y - near.y, (float(sn.pts[i, 0]), float(sn.pts[i, 1])), sn.kinds[i]

    def _xf_move(self, e):
        d = self._xf_drag
        it = self._item_by_uid(d["uid"])
        if it is None:
            return
        if not d["moved"]:
            if (e.position() - d["vstart"]).manhattanLength() < 4:
                return
            d["moved"] = True
        p = it.mapFromScene(self.mapToScene(e.position().toPoint()))
        mods = e.modifiers()
        if d.get("copy") or mods & Qt.AltModifier:
            self.viewport().setCursor(Qt.DragCopyCursor)
        elif self.viewport().cursor().shape() == Qt.DragCopyCursor:
            self.viewport().setCursor(Qt.SizeAllCursor)
        snap_ok = self.snap_on and not (mods & Qt.AltModifier)
        tol = 8.0 / self._view_scale()
        R = d["R"]
        kind, k = d["hit"]
        if kind == "anchor":                                # Bezugspunkt ziehen = verschieben (wie bisher die Mitte)
            kind = "move"
            d["hit"] = ("move", k)
        mark = None
        if kind == "move":
            # Fang wie in CorelDRAW (245, seit 1.15.14): Haltepunkt = gegriffener Fangpunkt der Auswahl (225), sonst die
            # Klickstelle; er folgt dem Mauszeiger und rastet am Ziel unter/nahe dem Mauszeiger ein – ohne Treffer
            # folgt das Objekt frei (keine Suche mehr über alle Knoten)
            if d.get("hold") is not None:
                hx, hy, hk = d["hold"]
            else:
                hx, hy, hk = d["start"].x(), d["start"].y(), None
            dx, dy = p.x() - hx, p.y() - hy
            if mods & Qt.ShiftModifier:
                if abs(dx) > abs(dy):
                    dy = 0.0
                else:
                    dx = 0.0
            guides = []
            if snap_ok:
                sn = self.snapper(it, exclude=d["base"])
                top = self._under_top(it, p, d)
                sx_, sy_, sk = sn.snap_at(hx + dx, hy + dy, tol, () if top is None or top in d["base"] else (top,))
                if sk:
                    if mods & Qt.ShiftModifier:                 # Richtung bleibt waagerecht/senkrecht
                        sx_, sy_ = (sx_, hy) if dy == 0.0 else (hx, sy_)
                    dx, dy = sx_ - hx, sy_ - hy
                    mark = (sx_, sy_, sk)
                elif self.snap_dyn:                             # 336: Kanten/Mitten an anderen Objekte ausrichten
                    cand = self._align_cands(it, d)
                    if cand is not None:
                        lock_x = bool(mods & Qt.ShiftModifier) and dx == 0.0
                        lock_y = bool(mods & Qt.ShiftModifier) and dy == 0.0
                        cx_ = None if lock_x else self._align_best(
                            cand[0], (R.left() + dx, R.center().x() + dx, R.right() + dx), tol)
                        cy_ = None if lock_y else self._align_best(
                            cand[1], (R.top() + dy, R.center().y() + dy, R.bottom() + dy), tol)
                        if cx_ is not None:
                            dx += cx_
                        if cy_ is not None:
                            dy += cy_
                        if cx_ is not None or cy_ is not None:
                            mov = (R.left() + dx, R.top() + dy, R.right() + dx, R.bottom() + dy)
                            guides = [g for g in self._align_lines(cand, mov)
                                      if (cx_ is not None and g[0] == g[2]) or (cy_ is not None and g[1] == g[3])]
            T = [1, 0, 0, 1, dx, dy]
            d["T"] = T
            self._apply_preview(T)
            self._xf_set_guides(it, guides)
            self._xf_set_mark(it, mark)
            self._xf_hold_mark(it, (hx + dx, hy + dy, hk) if (mark is None and hk is not None) else None)
            return
        elif kind == "scale":
            ax, ay = self.XF_HANDLES[k]
            hx, hy = R.left() + ax * R.width(), R.top() + ay * R.height()
            if mods & Qt.ShiftModifier:
                anc = R.center()
                ox, oy = anc.x(), anc.y()
            else:
                ox, oy = R.left() + (1 - ax) * R.width(), R.top() + (1 - ay) * R.height()
            # Griff liegt seit 1.15.8 neben dem Rahmen: Abstand des Mauszeigers beim Drücken nicht mitskalieren
            px, py = hx + p.x() - d["start"].x(), hy + p.y() - d["start"].y()
            sx = (px - ox) / (hx - ox) if ax != .5 and abs(hx - ox) > 1e-9 else 1.0
            sy = (py - oy) / (hy - oy) if ay != .5 and abs(hy - oy) > 1e-9 else 1.0
            if ax != .5 and ay != .5:                      # Eckgriff: proportional
                s = sx if abs(sx) >= abs(sy) else sy
                sx = sy = s
            held = None
            guides = []
            if snap_ok:                                     # Fang beim Skalieren (seit 1.15.13, Punkt 242)
                r = self._xf_scale_snap(it, d, k, ox, oy, sx, sy, p, tol, (hx, hy))
                if r is not None:
                    sx, sy, mark, held = r
                elif self.snap_dyn:                         # 336: bewegte Kante an Kanten/Mitten anderer Objekte
                    cand = self._align_cands(it, d)
                    if cand is not None:
                        nsx = nsy = None
                        if ax != .5 and abs(hx - ox) > 1e-9:
                            c_ = self._align_best(cand[0], (ox + sx * (hx - ox),), tol)
                            if c_ is not None:
                                nsx = (ox + sx * (hx - ox) + c_ - ox) / (hx - ox)
                        if ay != .5 and abs(hy - oy) > 1e-9:
                            c_ = self._align_best(cand[1], (oy + sy * (hy - oy),), tol)
                            if c_ is not None:
                                nsy = (oy + sy * (hy - oy) + c_ - oy) / (hy - oy)
                        if ax != .5 and ay != .5:           # Eckgriff: proportional – die kleinere Korrektur
                            opts_ = [v for v in (nsx, nsy) if v is not None]
                            if opts_:
                                s_ = min(opts_, key=lambda v: abs(v - sx))
                                sx = sy = s_
                        else:
                            sx = nsx if nsx is not None else sx
                            sy = nsy if nsy is not None else sy
                        if nsx is not None or nsy is not None:
                            x0_, x1_ = sorted((ox + sx * (R.left() - ox), ox + sx * (R.right() - ox)))
                            y0_, y1_ = sorted((oy + sy * (R.top() - oy), oy + sy * (R.bottom() - oy)))
                            guides = self._align_lines(cand, (x0_, y0_, x1_, y1_))
            if abs(sx) < 1e-4:
                sx = 1e-4
            if abs(sy) < 1e-4:
                sy = 1e-4
            T = [sx, 0, 0, sy, ox - sx * ox, oy - sy * oy]
            d["T"] = T
            self._apply_preview(T)
            self._xf_set_guides(it, guides)
            self._xf_set_mark(it, mark)
            self._xf_hold_mark(it, held if mark is None else None)
            return
        elif kind == "rot":
            pv = d["pivot"]
            a0 = math.atan2(d["start"].y() - pv.y(), d["start"].x() - pv.x())
            a1 = math.atan2(p.y() - pv.y(), p.x() - pv.x())
            ang = a1 - a0
            if mods & Qt.ShiftModifier:
                step = math.radians(15)
                ang = round(ang / step) * step
            c, s_ = math.cos(ang), math.sin(ang)
            T = mat_mul(mat_mul([1, 0, 0, 1, -pv.x(), -pv.y()], [c, s_, -s_, c, 0, 0]), [1, 0, 0, 1, pv.x(), pv.y()])
            d["angle"] = math.degrees(ang)
        else:                                               # Drehpunkt verschieben
            px, py = p.x(), p.y()
            if snap_ok:
                sn = self.snapper(it, exclude=())
                sx_, sy_, sk = sn.snap(px, py, tol)
                if sk:
                    px, py = sx_, sy_
                    mark = (sx_, sy_, sk)
            self._xf_pivot = QPointF(px, py)
            self._xf_pivot_page = self.current()
            for gi in self._osel_items:
                if gi.data(0) == "handle" and gi.boundingRect().width() < 20 and \
                        abs(gi.pos().x() - d["pivot"].x()) < 1e-6 and abs(gi.pos().y() - d["pivot"].y()) < 1e-6:
                    gi.setPos(self._xf_pivot)
            d["pivot"] = QPointF(px, py)
            self._xf_set_mark(it, mark)
            return
        d["T"] = T
        self._apply_preview(T)
        self._xf_set_mark(it, mark)

    def _under_top(self, it, p, d=None):
        """Oberstes Ziel unter dem Mauszeiger p (Seitenkoordinaten wie angezeigt): Schneidekontur (Fang-Eigentümer)
        bzw. Basisnummer des obersten sichtbaren Objekts – auch eines markierten – oder None (245)."""
        from . import objsel
        try:
            cid = self._cut_hit(it, p)
            if cid is not None:
                for n, u in enumerate(self._cut_units(it)):
                    if u["id"] == cid:
                        return self.cut_owner(n)
            po, mapper = self.obj_context(it)
            pt = objsel.to_pdf(mapper, p.x(), p.y())
            free, split = self.split_of(it)
            hs = self._layer_filter(po, objsel.hits(po, pt, 2.0 / max(self.z, 1e-6), split, self.combos_of(it)))
            return objsel.base_index(hs[0]) if hs else None
        except Exception:
            return None

    # ---- 336: dynamische Hilfslinien (wie Affinity) ------------------------------------------------------------
    ALIGN_MAX = 300                 # höchstens so viele Bezugsobjekte (die nächsten im sichtbaren Ausschnitt)

    def _align_cands(self, it, d):
        """Hüllrechtecke (wie angezeigt) der sichtbaren Objekte im Ausschnitt, ohne die bewegten, ohne seitengroßen
        Hintergrund, die nächsten zuerst – einmal je Zug gemerkt. Rückgabe (X n×3, Y n×3, Rechtecke n×4) oder None."""
        if "align" in d:
            return d["align"]
        d["align"] = None
        try:
            import numpy as np
            from . import objsel
            po, mapper = self.obj_context(it)
            vr = it.mapFromScene(self.mapToScene(self.viewport().rect()).boundingRect()).boundingRect()
            mx, my = vr.width() * 0.15, vr.height() * 0.15
            vx0, vy0, vx1, vy1 = vr.left() - mx, vr.top() - my, vr.right() + mx, vr.bottom() + my
            pw, ph = float(it.w), float(it.h)
            base = d.get("base") or set()
            items = self._layer_filter(po, [o.idx for o in po.objs if o.visible and o.idx not in base
                                            and o.geom is not None and not o.geom.is_empty])
            R = d["R"]
            cx, cy = R.center().x(), R.center().y()
            rects = []
            for i in items:
                b = po.objs[i].geom.bounds
                p0, p1 = mapper((b[0], b[1])), mapper((b[2], b[3]))
                x0, x1 = min(p0[0], p1[0]), max(p0[0], p1[0])
                y0, y1 = min(p0[1], p1[1]), max(p0[1], p1[1])
                if x1 < vx0 or x0 > vx1 or y1 < vy0 or y0 > vy1:
                    continue
                if (x1 - x0) >= 0.98 * pw and (y1 - y0) >= 0.98 * ph:
                    continue
                rects.append((x0, y0, x1, y1))
            if not rects:
                return None
            Rc = np.asarray(rects, dtype=float)
            dist = np.hypot((Rc[:, 0] + Rc[:, 2]) / 2 - cx, (Rc[:, 1] + Rc[:, 3]) / 2 - cy)
            Rc = Rc[np.argsort(dist)[:self.ALIGN_MAX]]
            X = np.stack([Rc[:, 0], (Rc[:, 0] + Rc[:, 2]) / 2, Rc[:, 2]], axis=1)
            Y = np.stack([Rc[:, 1], (Rc[:, 1] + Rc[:, 3]) / 2, Rc[:, 3]], axis=1)
            d["align"] = (X, Y, Rc)
        except Exception:
            d["align"] = None
        return d["align"]

    @staticmethod
    def _align_best(C, vals, tol):
        """Kleinste Korrektur, mit der einer der Werte `vals` auf einen Bezugswert in C (n×3) fällt (|·| ≤ tol).
        Rückgabe Korrektur oder None."""
        import numpy as np
        if C is None or not len(C):
            return None
        diff = C[:, :, None] - np.asarray(vals, dtype=float)[None, None, :]
        a = np.abs(diff)
        k = int(np.argmin(a))
        if a.flat[k] > tol:
            return None
        return float(diff.flat[k])

    def _align_lines(self, cand, mov):
        """Hilfslinien für das Rechteck mov = (x0, y0, x1, y1) nach dem Einrasten: je Achse die Bezugsobjekte, deren
        Kante/Mitte genau auf einer Kante/Mitte von mov liegt. Rückgabe [(x1, y1, x2, y2, Text oder None, (tx, ty))]."""
        import numpy as np
        X, Y, Rc = cand
        out = []
        mx = (mov[0], (mov[0] + mov[2]) / 2, mov[2])
        my = (mov[1], (mov[1] + mov[3]) / 2, mov[3])
        mm = 25.4 / 72.0
        for axis in (0, 1):
            C = X if axis == 0 else Y
            vals = mx if axis == 0 else my
            hit = np.abs(C[:, :, None] - np.asarray(vals)[None, None, :]) < 1e-3
            done = set()
            for n in np.nonzero(hit.any(axis=(1, 2)))[0][:6]:
                r = Rc[n]
                j = int(np.nonzero(hit[n].any(axis=0))[0][0])
                v = vals[j]
                if round(v, 3) in done:
                    continue
                done.add(round(v, 3))
                if axis == 0:                       # senkrechte Linie bei x = v
                    a0, a1 = min(r[1], mov[1]), max(r[3], mov[3])
                    gap = max(r[1] - mov[3], mov[1] - r[3])
                    lab = None
                    if gap > 0.05:
                        ty = (mov[3] + r[1]) / 2 if r[1] > mov[3] else (r[3] + mov[1]) / 2
                        lab = (f"{gap * mm:.1f} mm".replace(".", ","), (v, ty))
                    out.append((v, a0, v, a1) + (lab if lab else (None, None)))
                else:                               # waagerechte Linie bei y = v
                    a0, a1 = min(r[0], mov[0]), max(r[2], mov[2])
                    gap = max(r[0] - mov[2], mov[0] - r[2])
                    lab = None
                    if gap > 0.05:
                        tx = (mov[2] + r[0]) / 2 if r[0] > mov[2] else (r[2] + mov[0]) / 2
                        lab = (f"{gap * mm:.1f} mm".replace(".", ","), (tx, v))
                    out.append((a0, v, a1, v) + (lab if lab else (None, None)))
        return out

    def _xf_set_guides(self, it, lines):
        """Dynamische Hilfslinien zeichnen (magenta, Bildschirmbreite 1 px) samt Abstand in mm."""
        from PySide6.QtWidgets import QGraphicsLineItem, QGraphicsSimpleTextItem, QGraphicsRectItem, QGraphicsItem
        for gi in getattr(self, "_guide_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._guide_items = []
        if it is None or not lines:
            return
        col = QColor(230, 0, 126)
        pen = QPen(col, 1.5)
        pen.setCosmetic(True)
        for x1, y1, x2, y2, txt, pos in lines:
            ln = QGraphicsLineItem(x1, y1, x2, y2, it)
            ln.setPen(pen)
            ln.setZValue(31)
            self._guide_items.append(ln)
            if txt:
                t = QGraphicsSimpleTextItem(txt, it)
                t.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
                t.setPos(pos[0], pos[1])
                t.setBrush(QBrush(col))
                f = t.font()
                f.setPointSizeF(8.0)
                t.setFont(f)
                br = t.boundingRect()
                t.setTransform(QTransform.fromTranslate(4, -br.height() / 2))
                t.setZValue(31)
                bg = QGraphicsRectItem(br.adjusted(-2, 0, 2, 0), it)
                bg.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
                bg.setPos(pos[0], pos[1])
                bg.setTransform(QTransform.fromTranslate(4, -br.height() / 2))
                bg.setPen(Qt.NoPen)
                bg.setBrush(QBrush(QColor(255, 255, 255, 220)))
                bg.setZValue(30.5)
                self._guide_items += [bg, t]

    def _xf_scale_snap(self, it, d, k, ox, oy, sx, sy, p, tol, hpos):
        """Fang beim Skalieren über die Griffe – seit 1.15.15 wie beim Messwerkzeug (251): Haltepunkt ist der Punkt des
        Auswahlrahmens am gegriffenen Griff (Ecke bzw. Kantenmitte); er rastet am nächsten Fangziel ein (Punkt, sonst
        Kante – Objekte, Schneidekonturen, Seite) und auch an den Punkten und Kanten der Auswahl selbst im Zustand vor
        dem Zug (z. B. Rechteck halbieren: Kantengriff auf die eigene Mitte). Ohne Treffer frei.
        Rückgabe (sx, sy, Fangmarke, Haltepunkt) bzw. None."""
        import numpy as np
        from . import snap
        ax, ay = self.XF_HANDLES[k]
        q = (float(hpos[0]), float(hpos[1]))            # Rahmenpunkt am Griff vor dem Zug
        if abs(q[0] - ox) < 1e-6 and abs(q[1] - oy) < 1e-6:
            return None
        if "s_own" not in d:
            try:
                pts, kinds = self._hold_points(it)
            except Exception:
                pts, kinds = np.zeros((0, 2)), []
            pts = np.asarray(pts, dtype=float).reshape(-1, 2)
            d["s_own"] = (pts, list(kinds))
            try:
                d["s_lines"] = self._xf_contour(it).get("outline")
            except Exception:
                d["s_lines"] = None
        hx, hy = ox + sx * (q[0] - ox), oy + sy * (q[1] - oy)
        held = (hx, hy, snap.MID if (ax == .5 or ay == .5) else snap.NODE)

        def fit(t):
            cx = (t[0] - ox) / (q[0] - ox) if ax != .5 and abs(q[0] - ox) > 1e-6 else None
            cy = (t[1] - oy) / (q[1] - oy) if ay != .5 and abs(q[1] - oy) > 1e-6 else None
            if ax != .5 and ay != .5:                   # proportional: der Wert, der das Ziel am besten trifft
                opts = [c for c in (cx, cy) if c is not None]
                if not opts:
                    return None
                c = min(opts, key=lambda c: math.hypot(ox + c * (q[0] - ox) - t[0], oy + c * (q[1] - oy) - t[1]))
                return float(c), float(c)
            return float(cx if cx is not None else sx), float(cy if cy is not None else sy)

        cx_, cy_ = float(p.x()), float(p.y())           # wie beim Messwerkzeug: Ziel am MAUSZEIGER (251)

        def own():                                      # an der Auswahl selbst (Zustand vor dem Zug)
            P, K = d["s_own"]
            if len(P):
                dd = np.hypot(P[:, 0] - cx_, P[:, 1] - cy_)
                far = np.hypot(P[:, 0] - q[0], P[:, 1] - q[1]) > 1e-6      # nicht der eigene Ausgangspunkt
                dd = np.where(far, dd, np.inf)
                i = int(np.argmin(dd))
                if dd[i] <= tol:
                    return float(P[i, 0]), float(P[i, 1]), K[i], float(dd[i])
            ol = d.get("s_lines")
            if ol is not None:
                from shapely.geometry import Point
                pt = Point(cx_, cy_)
                dist = ol.distance(pt)
                if dist <= tol:
                    nr = ol.interpolate(ol.project(pt))
                    if math.hypot(nr.x - q[0], nr.y - q[1]) > 1e-6:
                        return float(nr.x), float(nr.y), snap.EDGE, float(dist)
            return None
        sn = self.snapper(it, exclude=d["base"])
        tx, ty, tk = sn.snap(cx_, cy_, tol)            # wie beim Messwerkzeug: nächster Punkt, sonst Kante
        cands = []
        if tk:
            cands.append((tx, ty, tk, math.hypot(tx - cx_, ty - cy_)))
        r2 = own()
        if r2 is not None:
            cands.append(r2)
        def on_target(r, X, Y):                          # liegt der skalierte Rahmenpunkt wirklich auf dem Ziel?
            if r[2] not in snap.LINE_KINDS:
                return math.hypot(X - r[0], Y - r[1]) <= max(0.5, tol * 0.5)
            if sn.snap(X, Y, 0.5)[2] is not None:
                return True
            ol = d.get("s_lines")
            if ol is not None:
                from shapely.geometry import Point
                return ol.distance(Point(X, Y)) <= 0.5
            return False

        def fit_corner(r):                               # Eckgriff (proportional): nur, wenn das Ziel erreichbar ist
            vx, vy = q[0] - ox, q[1] - oy
            L2 = vx * vx + vy * vy
            opts = []
            if L2 > 1e-12:
                opts.append(((r[0] - ox) * vx + (r[1] - oy) * vy) / L2)
            if abs(vx) > 1e-6:
                opts.append((r[0] - ox) / vx)
            if abs(vy) > 1e-6:
                opts.append((r[1] - oy) / vy)
            best = None
            for c in opts:
                X, Y = ox + c * vx, oy + c * vy
                if abs(c) > 1e-4 and on_target(r, X, Y):
                    dc = math.hypot(X - cx_, Y - cy_)
                    if best is None or dc < best[0]:
                        best = (dc, c)
            return None if best is None else (float(best[1]), float(best[1]))
        for r in sorted(cands, key=lambda c: (c[2] in snap.LINE_KINDS, c[3])):   # Punkt vor Kante, dann der nähere
            f = fit_corner(r) if (ax != .5 and ay != .5) else fit(r)
            if f is not None:
                return f[0], f[1], (float(r[0]), float(r[1]), r[2]), held
        return sx, sy, None, held

    def _xf_hold_mark(self, it, h):
        """Gehaltener Punkt beim Ziehen (blau), solange er an keinem Ziel einrastet (225)."""
        for gi in getattr(self, "_xf_hold_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._xf_hold_items = snap_mark_items(it, *h, hold=True) if (h and it is not None) else []

    def _xf_set_mark(self, it, mark):
        for gi in getattr(self, "_mark_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._mark_items = snap_mark_items(it, *mark) if mark else []

    def _xf_release(self, e):
        d = self._xf_drag
        self._xf_drag = None
        self._xf_set_mark(None, None)
        self._xf_set_guides(None, None)
        self._xf_hold_mark(None, None)
        if d is None:
            return
        if not d["moved"] and d["hit"][0] == "pivot":       # Klick auf den Drehpunkt: bleibt (Doppelklick = zurück)
            self._xf_redraw()
            return
        if not d["moved"] and d["hit"][0] in ("scale", "rot", "anchor"):   # Klick: Bezugspunkt (166)
            k = d["hit"][1]
            self.xf_anchor = (.5, .5) if k in (8, -1) else tuple(float(v) for v in self.XF_HANDLES[k])
            self._xf_pivot = None
            self._xf_redraw()
            self.anchor_changed.emit("xf")
            return
        if d["hit"][0] == "pivot":
            self._xf_redraw()
            self.anchor_changed.emit("pivot")
            return
        if not d["moved"]:
            if d["hit"][0] == "move":
                hit = self._xf_on_selected(d["vstart"])
                if hit is not None and not (e.modifiers() & Qt.ShiftModifier):
                    self._xf_mode = "rotate" if self._xf_mode == "scale" else "scale"
                    if d.get("cuts") is None:
                        self._osel["last"] = hit[1]          # Bezug fürs Ausrichten
                    self._xf_redraw()
                    self.anchor_changed.emit("pivot")     # Leiste: Drehpunkt-Felder ein-/ausblenden
                    return
                self._osel_pick(QPointF(d["vstart"]), e.modifiers())
            self._xf_redraw()
            return
        if d["T"] is None:
            self._xf_redraw()
            return
        copy = bool(d.get("copy")) or bool(e.modifiers() & Qt.AltModifier)    # Alt beim Loslassen = Kopie (192)
        self.xform_done.emit({"uid": d["uid"], "T": list(d["T"]), "kind": d["hit"][0], "angle": d.get("angle"),
                              "copy": copy, "cuts": d.get("cuts")})

    # ---- Rechteck/Ellipse zeichnen (Punkt 160, seit 1.13.0) ------------------------------------------------------
    def set_draw_tool(self, kind):
        for gi in getattr(self, "_hover_items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._hover_items = []
        if self._draw is not None:
            for gi in self._draw.get("items", []):
                if gi.scene() is not None:
                    gi.scene().removeItem(gi)
        self.draw_tool = kind
        self._draw = None
        if kind:
            self.zoom_tool = False
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor)
        elif not (self.select_tool or self.crop_tool or self.text_mode or self.zoom_tool):
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()

    def _draw_point(self, e, it):
        """Punkt beim Zeichnen mit Fang (275): Linienzug-Start (schließen), dann Objekte unter dem Zeiger, Knoten,
        Endpunkte offener Linien, Kanten, zuletzt Seitenrand/-punkte (wie beim Verschieben, snap_at)."""
        p = it.mapFromScene(self.mapToScene(e.position().toPoint()))
        x, y = p.x(), p.y()
        mark = None
        if self.snap_on and not (e.modifiers() & Qt.AltModifier):
            tol = 8.0 / self._view_scale()
            d = self._draw
            if d is not None and d.get("line") and len(d.get("pts", ())) >= 2 and not d.get("first"):
                q0 = d["pts"][0]                       # zurück zum Startpunkt: Linienzug schließen
                if math.hypot(x - q0.x(), y - q0.y()) <= tol:
                    return QPointF(q0.x(), q0.y()), (q0.x(), q0.y(), "Startpunkt")
            try:
                prefer = self._objs_under(it, x, y)
            except Exception:
                prefer = ()
            sx, sy, k = self.snapper(it).snap_at(x, y, tol, prefer)
            if k:
                x, y = sx, sy
                mark = (sx, sy, k)
        return QPointF(x, y), mark

    def _objs_under(self, it, x, y):
        """Objektnummern unter dem Punkt (Seitenkoordinaten wie angezeigt) – Vorrang beim Fang."""
        from shapely.geometry import Point
        po, mapper = self.obj_context(it)
        inv = getattr(self, "_inv_mapper_cache", None)
        try:
            from . import snap as _sn
            aff = _sn._affine(mapper)
            if aff is None:
                return ()
            a, b, c, dd, e, f = aff
            det = a * dd - b * c
            if abs(det) < 1e-12:
                return ()
            px = (dd * (x - e) - c * (y - f)) / det
            py = (-b * (x - e) + a * (y - f)) / det
        except Exception:
            return ()
        _ = inv
        P = Point(px, py)
        return [o.idx for o in po.objs if o.geom is not None and o.visible
                and o.geom.bounds[0] <= px <= o.geom.bounds[2] and o.geom.bounds[1] <= py <= o.geom.bounds[3]
                and o.geom.buffer(1.0).contains(P)][-3:]

    def _draw_hover(self, e):
        """275: vor dem ersten Klick zeigen, wo der Startpunkt einrasten würde (Fangmarke unter dem Zeiger)."""
        old = getattr(self, "_hover_items", [])
        for gi in old:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._hover_items = []
        if not self.draw_tool or self._draw is not None or not self.snap_on:
            return
        it, _p = self._item_at_view(e.position())
        if it is None:
            return
        _q, mark = self._draw_point(e, it)
        if mark:
            self._hover_items = snap_mark_items(it, *mark)

    def _draw_rect(self):
        d = self._draw
        p0, p1 = d["p0"], d["p1"]
        dx, dy = p1.x() - p0.x(), p1.y() - p0.y()
        if d["mods"] & Qt.ControlModifier:                  # Quadrat/Kreis
            m = max(abs(dx), abs(dy))
            dx = math.copysign(m, dx or 1)
            dy = math.copysign(m, dy or 1)
        if d["mods"] & Qt.ShiftModifier:                    # von der Mitte aus
            return QRectF(QPointF(p0.x() - dx, p0.y() - dy), QPointF(p0.x() + dx, p0.y() + dy)).normalized()
        return QRectF(p0, QPointF(p0.x() + dx, p0.y() + dy)).normalized()

    def _draw_update(self):
        from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsEllipseItem
        d = self._draw
        it = self._item_by_uid(d["uid"])
        for gi in d.get("items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        d["items"] = []
        if it is None:
            return
        r = self._draw_rect()
        g = QGraphicsRectItem(r, it) if self.draw_tool == "rect" else QGraphicsEllipseItem(r, it)
        pen = QPen(QColor(0, 120, 255), 1.2, Qt.DashLine)
        pen.setCosmetic(True)
        g.setPen(pen)
        g.setBrush(QBrush(QColor(0, 120, 255, 30)))
        g.setZValue(20)
        d["items"].append(g)
        if d.get("mark"):
            d["items"] += snap_mark_items(it, *d["mark"])

    # ---- Linie zeichnen (Punkt 268, seit 1.16.0) -------------------------------------------------------------
    def line_active(self):
        return self._draw is not None and self._draw.get("line")

    def _line_point(self, e, it, d):
        """Punkt für die Linie: Fang wie beim Zeichnen; Umschalt = Winkel in 45°-Schritten zum letzten Punkt."""
        p, mark = self._draw_point(e, it)
        if d is not None and d.get("pts") and (e.modifiers() & Qt.ShiftModifier):
            q = d["pts"][-1]
            dx, dy = p.x() - q.x(), p.y() - q.y()
            ln = math.hypot(dx, dy)
            if ln > 1e-9:
                a = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
                p = QPointF(q.x() + ln * math.cos(a), q.y() + ln * math.sin(a))
                mark = None
        return p, mark

    def _line_update(self):
        from PySide6.QtWidgets import QGraphicsPathItem
        d = self._draw
        it = self._item_by_uid(d["uid"])
        for gi in d.get("items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        d["items"] = []
        if it is None:
            return
        pts = list(d["pts"]) + ([d["p1"]] if d.get("p1") is not None else [])
        if len(pts) < 2:
            return
        path = QPainterPath(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        g = QGraphicsPathItem(path, it)
        pen = QPen(QColor(0, 120, 255), 1.4, Qt.DashLine)
        pen.setCosmetic(True)
        g.setPen(pen)
        g.setZValue(20)
        d["items"].append(g)
        if d.get("mark"):
            d["items"] += snap_mark_items(it, *d["mark"])

    def finish_line(self, ok=True):
        """Linienzug abschließen (Enter, Doppelklick, Rechtsklick) bzw. abbrechen (Esc)."""
        d = self._draw
        if d is None or not d.get("line"):
            return False
        self._draw = None
        for gi in d.get("items", []):
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        pts = []
        for q in d["pts"]:
            if not pts or math.hypot(q.x() - pts[-1].x(), q.y() - pts[-1].y()) > 0.05:
                pts.append(q)
        closed = len(pts) >= 4 and math.hypot(pts[-1].x() - pts[0].x(), pts[-1].y() - pts[0].y()) <= 0.05
        if closed:
            pts.pop()
        if ok and len(pts) >= 2:
            self.draw_done.emit({"uid": d["uid"], "kind": "line", "pts": [(q.x(), q.y()) for q in pts],
                                 "closed": closed})
        return True

    def _group_rect(self, it, po, mapper, items):
        """Rechteck (Seitenkoordinaten wie angezeigt) um die Elemente einer Gruppe."""
        from . import objsel
        xs, ys = [], []
        for i in items:
            try:
                g = objsel.item_geom(po, i) if not isinstance(i, int) or 0 <= i < len(po.objs) else None
            except Exception:
                g = None
            if g is None or g.is_empty:
                continue
            b = g.bounds
            for x, y in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])):
                X, Y = mapper((x, y))
                xs.append(X)
                ys.append(Y)
        if not xs:
            return None
        return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))

    def _draw_group_frames(self, it, po, mapper):
        """Gruppen der Auswahl kennzeichnen (Punkt 102): gestrichelter Rahmen um jede Gruppe – blau, wenn die ganze
        Gruppe markiert ist, grau, wenn nur einzelne Elemente daraus (Strg+Klick)."""
        from . import groups
        gs = self.obj_groups(it)
        if not gs or not self._osel:
            return
        sel = set(self._osel["idx"])
        for t, _inside in groups.tops_in(gs, sel).items():
            whole = self.expand_obj_groups(it, po, groups.leaves(gs, t))
            r = self._group_rect(it, po, mapper, whole)
            if r is None:
                continue
            full = whole <= sel
            fr = QGraphicsRectItem(r.adjusted(-1.5 / max(self.z, 1e-6), -1.5 / max(self.z, 1e-6),
                                              1.5 / max(self.z, 1e-6), 1.5 / max(self.z, 1e-6)), it)
            pen = QPen(QColor(0, 120, 255) if full else QColor(110, 110, 110), 1.2, Qt.DashLine)
            pen.setCosmetic(True)
            fr.setPen(pen)
            fr.setBrush(Qt.NoBrush)
            fr.setZValue(11.5)
            self._osel_items.append(fr)

    def single_in_group(self):
        """Markierte Elemente, deren Gruppe nicht ganz markiert ist (Strg+Klick in einer Gruppe), als
        (Anzahl Elemente, Anzahl Gruppen ganz markiert, Elemente der Gruppen) – für die Statuszeile."""
        from . import groups
        sel = self.obj_selection()
        if sel is None:
            return None
        it, po, idxs = sel
        gs = self.obj_groups(it)
        if not gs:
            return None
        whole, part = [], []
        for t, inside in groups.tops_in(gs, idxs).items():
            all_ = self.expand_obj_groups(it, po, groups.leaves(gs, t))
            (whole if all_ <= idxs else part).append((t, len(inside), groups.count_units(gs, t)))
        return whole, part

    # ---- Ebenen: ausgeblendete oder gesperrte Ebenen sind nicht auswählbar ----------------
    def _blocked(self):
        """Ebenen (layers.UI-Schlüssel), deren Objekte nicht ausgewählt werden können (ausgeblendet oder gesperrt)."""
        if not self.doc:
            return frozenset()
        hidden = (getattr(self.doc, "view_layers", None) or (frozenset(), True))[0]
        return frozenset(hidden) | frozenset(getattr(self.doc, "layer_lock", frozenset()))

    def _layer_filter(self, po, items):
        """Auswahl-Elemente ohne die auf ausgeblendeten/gesperrten Ebenen (Reihenfolge bleibt)."""
        bl = self._blocked()
        if not bl:
            return list(items)
        from . import layers, objsel
        return [i for i in items if layers.classify(po.objs[objsel.base_index(i)]) not in bl]

    # ---- Schneidekonturen direkt markieren ------------------------------------------------
    def _cut_units(self, it, members=False):
        if not self.doc or not hasattr(self.doc, "cut_units"):
            return []
        from . import layers
        if layers.SCHNITT in self._blocked():
            return []
        try:
            return self.doc.cut_units(it.ref.src, it.ref.index, members=members)
        except TypeError:
            return self.doc.cut_units(it.ref.src, it.ref.index)
        except Exception:
            return []

    def _hint(self, text, ms=8000):
        try:
            self.window().statusBar().showMessage(text, ms)
        except Exception:
            pass

    def _cut_hit(self, it, p):
        """Schneidekontur (Einheit aus cut_units) unter dem Punkt p (Koordinaten des PageItems) oder None."""
        units = self._cut_units(it)
        if not units:
            return None
        from shapely.geometry import Point
        from . import objsel
        _po, mapper = self.obj_context(it)
        pt = Point(objsel.to_pdf(mapper, p.x(), p.y()))
        tol = 3.0 / max(self.z, 1e-6)
        best = None
        for u in units:
            try:
                d = u["line"].distance(pt)
            except Exception:
                continue
            if d <= tol and (best is None or d < best[0]):
                best = (d, u["id"])
        if best is None and self.finish_view():
            # Ansicht „Lack / Weiß / Schnittkontur“ (145): Klick in die Fläche einer Kontur wählt sie (kleinste zuerst)
            for u in units:
                a = u.get("area")
                if a is None:                     # Linie der Datei: geschlossene Teilpfade als Fläche
                    a = _closed_area(u.get("line"))
                try:
                    if a is not None and not a.is_empty and a.contains(pt) and (best is None or a.area < best[0]):
                        best = (a.area, u["id"])
                except Exception:
                    continue
        return None if best is None else best[1]

    def finish_view(self):
        """Ansicht „Lack / Weiß / Schnittkontur“ aktiv (dort sind Schneidekonturen auch ohne Werkzeug wählbar)."""
        from . import outline as ol
        return self.outline_mode == ol.FINISH

    def cut_selection(self):
        """(PageItem, markierte Einheiten aus cut_units) oder None."""
        if not self._csel or not self._csel["ids"]:
            return None
        it = self._item_by_uid(self._csel["uid"])
        if it is None:
            return None
        units = [u for u in self._cut_units(it, members=True) if u["id"] in self._csel["ids"]]
        return (it, units) if units else None

    def set_cut_selection(self, it, ids, toggle=False, keep_objs=False):
        ids = set(ids)
        if self._osel is not None and not (keep_objs and self._osel["uid"] == it.ref.uid):
            self._osel = None
            self._remove_osel_items()
            self.obj_selection_changed.emit()
        if self._csel is None or self._csel["uid"] != it.ref.uid or not toggle:
            self._csel = {"uid": it.ref.uid, "ids": set()}
        cur = self._csel["ids"]
        if toggle and ids and ids <= cur:
            cur -= ids
        else:
            cur |= ids
        self._draw_csel()
        if self.mixed_selection() or (keep_objs and self._osel and self._osel.get("idx")):
            self._draw_osel()                          # 254: gemeinsamer Rahmen
        self.cut_selection_changed.emit()

    def mixed_selection(self):
        """254 (seit 1.15.15): Objekte UND freie Schneidekonturen derselben Seite markiert."""
        return bool(self._osel and self._osel.get("idx") and self._csel and self._csel.get("ids")
                    and self._csel["uid"] == self._osel["uid"])

    def _free_cut_rect(self, it):
        """Rahmen der markierten freien Schneidekonturen (Seitenkoordinaten wie angezeigt) bzw. None."""
        sel = self.cut_selection()
        if sel is None or sel[0] is not it or not self.cut_xf_ok(sel[1]):
            return None
        _po, mapper = self.obj_context(it)
        xs, ys = [], []
        for u in sel[1]:
            for ln in getattr(u["line"], "geoms", [u["line"]]):
                for q in ln.coords:
                    mx, my = mapper(q)
                    xs.append(mx)
                    ys.append(my)
        if not xs:
            return None
        return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))

    def select_all_cuts(self):
        """Alle Schneidekonturen der Seite mit der markierten Kontur (Strg+A). True, wenn etwas markiert ist."""
        if not self._csel:
            return False
        it = self._item_by_uid(self._csel["uid"])
        if it is None:
            return False
        self.set_cut_selection(it, [u["id"] for u in self._cut_units(it)])
        return bool(self._csel and self._csel["ids"])

    def clear_cut_selection(self):
        changed = bool(self._csel and self._csel["ids"])
        self._csel = None
        if self._sel_last is not None and self._sel_last[0] == "page" and not (self._osel and self._osel.get("idx")):
            self._sel_last = None                      # 265: Seitenbezug endet mit der Auswahl
        self._remove_csel_items()
        if self._xf_cut is not None:                  # 248: Griffe der Schneidekonturen entfernen
            self._xf_cut = None
            if not (self._osel and self._osel.get("idx")):
                self._remove_osel_items()
                self._xf_handles = []
        if changed:
            self.cut_selection_changed.emit()

    def _remove_csel_items(self):
        for gi in self._csel_items:
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self._csel_items = []

    def _draw_csel(self):
        self._remove_csel_items()
        had_cut = self._xf_cut is not None
        self._xf_cut = None
        sel = self.cut_selection()
        if sel is None:
            if had_cut and not (self._osel and self._osel.get("idx")):
                self._remove_osel_items()
                self._xf_handles = []
            return
        it, units = sel
        _po, mapper = self.obj_context(it)
        if self._sel_last is not None and self._sel_last[0] == "page" and self._sel_last[1] == it.ref.uid \
                and not (self._osel and self._osel.get("idx")):
            pr = QGraphicsRectItem(QRectF(0, 0, it.w, it.h), it)        # 265: Seite ist Bezug fürs Ausrichten
            ppen = QPen(QColor(255, 140, 0), 2.0, Qt.DashLine)
            ppen.setCosmetic(True)
            pr.setPen(ppen)
            pr.setBrush(Qt.NoBrush)
            pr.setZValue(11.5)
            self._csel_items.append(pr)
        part = self.cut_partial(it, {u["id"] for u in units})
        for dashed in (False, True):
            path = QPainterPath()
            for u in units:
                if (bool(u.get("member")) or u["id"] in part) != dashed:
                    continue
                for ln in getattr(u["line"], "geoms", [u["line"]]):
                    pts = [mapper(q) for q in ln.coords]
                    if len(pts) < 2:
                        continue
                    sub = QPainterPath(QPointF(*pts[0]))
                    for q in pts[1:]:
                        sub.lineTo(QPointF(*q))
                    path.addPath(sub)
            if path.isEmpty():
                continue
            fin = self.finish_view()
            if dashed or fin:
                # einzelne Kontur in einer Gruppe (Strg+Klick, Punkt 102): weiße Unterlage + magenta Striche – sonst
                # schimmert in den Lücken die magenta Hervorhebung durch und die Linie wirkt durchgezogen (seit 1.9.3)
                under = PixelLineItem(path, QColor(255, 255, 255), 6, it)
                under.setZValue(12)
                self._csel_items.append(under)
            # in „Lack / Weiß / Schnittkontur“ sind alle Konturen magenta – die Markierung dort blau (145)
            gi = PixelLineItem(path, QColor(0, 105, 230) if fin else QColor(230, 0, 160), 4, it, dash=dashed)
            gi.setZValue(12.5 if dashed else 12)
            self._csel_items.append(gi)
        # 248: Griffe wie bei Objekten, wenn alle markierten Konturen frei (ohne eigenes Objekt) sind
        if self.mixed_selection() and self.cut_xf_ok(units):          # 254: Griffe zeichnet _draw_osel (gemeinsam)
            self._xf_cut = {"uid": it.ref.uid, "ids": {u["id"] for u in units}, "mixed": True}
        elif self.select_tool and self._nodes is None and not (self._osel and self._osel.get("idx")):
            self._remove_osel_items()
            self._xf_handles = []
            if self.cut_xf_ok(units):
                xs, ys = [], []
                for u in units:
                    for ln in getattr(u["line"], "geoms", [u["line"]]):
                        for q in ln.coords:
                            mx, my = mapper(q)
                            xs.append(mx)
                            ys.append(my)
                if xs:
                    self._xf_cut = {"uid": it.ref.uid, "ids": {u["id"] for u in units}}
                    self._draw_xf_handles(it, QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))))
                    if self._xf_preview is not None:
                        self._apply_preview(self._xf_preview)

    def cut_partial(self, it, ids):
        """Markierte Schneidekonturen, deren Konturgruppe nicht ganz markiert ist (Strg+Klick in einer Gruppe)."""
        from . import groups
        gs = self.cut_groups(it)
        if not gs or not ids:
            return set()
        units = self._cut_units(it)
        match, _by = groups.cut_resolver(gs, units)
        out = set()
        for t in {groups.top_of(gs, i, match) for i in ids} - {None}:
            sigs = groups.leaves(gs, t)
            whole = {u["id"] for u in units if any(match(sg, u["id"]) for sg in sigs)}
            if not whole <= set(ids):
                out |= whole & set(ids)
        return out

    def select_all_objects(self):
        """Strg+A mit dem Auswahlwerkzeug: alle sichtbaren, auswählbaren Objekte der aktuellen Seite (Teile mit
        aufgehobener Kombination einzeln). True, wenn etwas ausgewählt wurde."""
        from . import objsel
        it = self._item_by_uid(self._osel["uid"]) if self._osel else None
        if it is None:
            it = self.current_item()
        if it is None:
            return False
        po, _m = self.obj_context(it)
        free, split = self.split_of(it)
        combos = self.combos_of(it)
        items = []
        for o in po.objs:
            if o.visible and o.geom is not None:
                items += [x[0] for x in objsel._items_of(po, o, split, combos)]
        items = self._layer_filter(po, items)
        if not items:
            return False
        self.set_obj_selection(it, objsel.with_word(po, items, free))
        return True

    def _osel_pick(self, vpos, mods, double=False):
        """Klick mit dem Auswahlwerkzeug: oberstes Objekt (Alt: das darunter), Umschalt: hinzufügen/entfernen,
        Doppelklick: alle Objekte gleicher Farbe."""
        from . import objsel
        if self._box_edit is not None:             # 210 Stufe 2: nur Inhalte des Behälters wählbar
            if self._box_edit_pick(vpos, mods):
                return
            if double:
                return
        elif double and not (mods & (Qt.ShiftModifier | Qt.AltModifier)) and self.box_hit is not None:
            it0, p0 = self._item_at_view(vpos)     # Doppelklick auf Behälter/Bildrahmen: Inhalt bearbeiten
            if it0 is not None:
                po0, mapper0 = self.obj_context(it0)
                pt0 = objsel.to_pdf(mapper0, p0.x(), p0.y())
                _f0, split0 = self.split_of(it0)
                hs0 = self._layer_filter(po0, objsel.hits(po0, pt0, 3.0 / max(self.z, 1e-6), split0,
                                                          self.combos_of(it0)))
                if hs0:
                    b0 = objsel.base_index(hs0[0])
                    try:
                        hit0 = self.box_hit(it0, b0)
                    except Exception:
                        hit0 = False
                    if hit0:
                        self.box_edit_requested.emit(it0.ref.uid, b0)
                        return
        edge = self._page_edge_at(vpos)            # 265: Klick auf den Seitenrand = Seite als Ausrichtungsbezug
        if edge is not None and not double and self._page_ref_ok(edge, mods, vpos):
            self._sel_last = ("page", edge.ref.uid)
            self._draw_osel()
            if not (self._osel and self._osel.get("idx")) and self._csel and self._csel.get("ids"):
                self._draw_csel()                  # 265: auch für freie Schneidekonturen (Rahmen sichtbar)
            self._hint("Bezug: Seite – Ausrichten richtet jetzt am Seitenrand aus (Klick auf ein Objekt der Auswahl "
                       "macht es wieder zum Bezug)", 8000)
            self.obj_selection_changed.emit()
            return
        it, p = self._item_at_view(vpos)
        if it is None:                            # Klick neben die Seite: Auswahl aufheben (auch Konturen, 139)
            if not (mods & Qt.ShiftModifier):
                self.clear_obj_selection()
                self.clear_cut_selection()
            return
        shift = bool(mods & Qt.ShiftModifier)
        if not double:
            cid = self._cut_hit(it, p)            # Schneidekontur direkt auf der Linie getroffen
            if cid is not None:                   # in einer Konturgruppe: ganze Gruppe (Punkt 102)
                ids = self.expand_cut_groups(it, [cid])
                mix = False
                if shift and self._osel and self._osel.get("idx") and self._osel["uid"] == it.ref.uid:
                    units = [u for u in self._cut_units(it) if u["id"] in set(ids)]
                    mix = self.cut_xf_ok(units)   # 254: freie Schneidekontur zur Objektauswahl dazu
                    if not mix:
                        self._hint("Nur freie Schneidekonturen (ohne eigenes Objekt) lassen sich zusammen mit Objekten "
                                   "markieren", 6000)
                        return
                self.set_cut_selection(it, ids, toggle=shift, keep_objs=mix)
                u0 = next((u for u in self._cut_units(it) if u["id"] == cid), None)
                ks = (u0.get("keys") or [u0.get("key")]) if u0 else []
                self._sel_last = ("cut", frozenset(k[8] for k in ks if k is not None and len(k) > 8))
                return
        po, mapper = self.obj_context(it)
        pt = objsel.to_pdf(mapper, p.x(), p.y())
        free, split = self.split_of(it)
        hs = self._layer_filter(po, objsel.hits(po, pt, 3.0 / max(self.z, 1e-6), split, self.combos_of(it)))
        if not hs:
            if not shift:
                self.clear_obj_selection()
                self.clear_cut_selection()
            return
        pick = hs[0]
        if mods & Qt.AltModifier:
            cur = self._osel["idx"] if (self._osel and self._osel["uid"] == it.ref.uid) else set()
            sel_hits = [k for k, h in enumerate(hs) if h in cur]
            if sel_hits:
                pick = hs[(sel_hits[-1] + 1) % len(hs)]
        if double:
            idxs = self._layer_filter(po, objsel.same_color(po, pick, split, self.combos_of(it)))
        else:
            idxs = self.expand_obj_groups(it, po, objsel.with_word(po, [pick], free))
        keep = bool(shift and self._csel and self._csel.get("ids") and self._csel["uid"] == it.ref.uid
                    and self.cut_xf_ok(self.cut_selection()[1] if self.cut_selection() else []))
        self.set_obj_selection(it, idxs, add=shift and double, toggle=shift and not double, keep_cuts=keep)
        if self._osel is not None and not double:
            b = objsel.base_index(pick)
            self._osel["last"] = b if any(objsel.base_index(x) == b for x in self._osel["idx"]) else None
            self._sel_last = ("obj", b)
        if keep:
            self._draw_csel()
            self._draw_osel()

    PAGE_EDGE_PX = 5.0                             # 265: Trefferbreite am Seitenrand (Bildschirmpixel, innen und außen)

    def _page_edge_at(self, vpos):
        """Seite, deren Rand (± PAGE_EDGE_PX) unter dem Mauszeiger liegt, oder None."""
        sp = self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos)
        tol = self.PAGE_EDGE_PX / max(self.z, 1e-6)
        for it in self.items:
            p = it.mapFromScene(sp)
            x, y, w, h = p.x(), p.y(), it.w, it.h
            if -tol <= x <= w + tol and -tol <= y <= h + tol:
                if min(abs(x), abs(x - w)) <= tol or min(abs(y), abs(y - h)) <= tol:
                    return it
        return None

    def _page_ref_ok(self, it, mods, vpos):
        """Seitenrand als Bezug nur bei bestehender Auswahl auf dieser Seite; ohne Umschalt nur, wenn dort kein Objekt
        bzw. keine Schneidekontur getroffen wird (sonst gilt der Klick dem Objekt)."""
        has = (self._osel and self._osel.get("idx") and self._osel["uid"] == it.ref.uid) or \
            (self._csel and self._csel.get("ids") and self._csel["uid"] == it.ref.uid)
        if not has:
            return False
        if mods & Qt.ShiftModifier:
            return True
        try:
            from . import objsel
            sp = it.mapFromScene(self.mapToScene(vpos.toPoint() if hasattr(vpos, "toPoint") else vpos))
            if self._cut_hit(it, sp) is not None:
                return False
            po, mapper = self.obj_context(it)
            pt = objsel.to_pdf(mapper, sp.x(), sp.y())
            free, split = self.split_of(it)
            return not self._layer_filter(po, objsel.hits(po, pt, 3.0 / max(self.z, 1e-6), split, self.combos_of(it)))
        except Exception:
            return True

    def _osel_rect(self, rect, mods):
        from . import objsel
        it, _p = self._item_at_view(QPointF(self._osel_press[0]))
        cut_mode = bool(self._csel and self._csel["ids"]) or self.finish_view()  # 94/145: Rahmen wählt Konturen
        if it is None:                       # von außen aufgezogen: Seite mit der größten Überdeckung
            sr = self.mapToScene(rect).boundingRect()
            best = 0.0
            for cand in self.items:
                ov = cand.sceneBoundingRect().intersected(sr)
                a = ov.width() * ov.height() if not ov.isEmpty() else 0.0
                if a > best:
                    best, it = a, cand
        if it is None:
            return
        po, mapper = self.obj_context(it)
        a = it.mapFromScene(self.mapToScene(rect.topLeft()))
        b = it.mapFromScene(self.mapToScene(rect.bottomRight()))
        p0 = objsel.to_pdf(mapper, a.x(), a.y())
        p1 = objsel.to_pdf(mapper, b.x(), b.y())
        if cut_mode:
            self._cut_rect(it, (p0[0], p0[1], p1[0], p1[1]), mods)
            return
        free, split = self.split_of(it)
        # Tasten wie CorelDRAW: Alt = alle berührten Objekte, Umschalt = umschalten (hinzufügen/abwählen)
        touch = bool(mods & Qt.AltModifier)
        idxs = set(self._layer_filter(po, objsel.in_rect(po, (p0[0], p0[1], p1[0], p1[1]), split,
                                                          self.combos_of(it), touch=touch)))
        if touch:
            idxs = objsel.with_word(po, idxs, free)
        else:
            # Wörter nur ganz: ein Wort zählt, wenn alle seine Buchstaben im Rahmen liegen
            keep = set()
            for u in objsel.word_units(po, idxs, free):
                if len(u) == 1 or u <= idxs:
                    keep |= u
            idxs = keep
        be = self._box_edit
        if be is not None:                         # 210 Stufe 2: nur Inhalte des Behälters
            if be["uid"] != it.ref.uid:
                return
            idxs = {i for i in idxs if objsel.base_index(i) in be["members"]}
        elif not self._obj_member_mode(it, po):   # Punkt 109: nach Strg+Klick in einer Gruppe einzelne Objekte
            idxs = self._rect_groups(it, po, idxs, touch)
        if mods & Qt.ShiftModifier:
            if self._osel is None or self._osel["uid"] != it.ref.uid:
                self._osel = {"uid": it.ref.uid, "idx": set()}
            cur = self._osel["idx"]
            for u in objsel.word_units(po, idxs, free):
                if u <= cur:
                    cur -= u
                else:
                    cur |= u
            self.clear_cut_selection()
            self._draw_osel()
            self.obj_selection_changed.emit()
            return
        self.set_obj_selection(it, idxs)

    def _obj_member_mode(self, it, po):
        """Ist auf dieser Seite ein einzelnes Objekt aus einer Gruppe markiert (Strg+Klick, grauer Gruppenrahmen)? Dann
        wählt der Rahmen einzelne Objekte ohne Rücksicht auf Gruppen (Punkt 109, seit 1.9.6)."""
        if not self._osel or self._osel["uid"] != it.ref.uid or not self._osel["idx"]:
            return False
        from . import groups
        gs = self.obj_groups(it)
        if not gs:
            return False
        sel = set(self._osel["idx"])
        for t in groups.tops_in(gs, sel):
            if not self.expand_obj_groups(it, po, groups.leaves(gs, t)) <= sel:
                return True
        return False

    def _cut_member_mode(self, it, units):
        """Wie _obj_member_mode für Schneidekonturen: einzelne Kontur aus einer Konturgruppe markiert (gestrichelt)."""
        if not self._csel or self._csel["uid"] != it.ref.uid or not self._csel["ids"]:
            return False
        gs = self.cut_groups(it)
        if not gs:
            return False
        from . import groups
        match, _by = groups.cut_resolver(gs, units)
        sel = set(self._csel["ids"])
        for t in {groups.top_of(gs, i, match) for i in sel} - {None}:
            sigs = groups.leaves(gs, t)
            whole = {u["id"] for u in units if any(match(sg, u["id"]) for sg in sigs)}
            if not whole <= sel:
                return True
        return False

    def _rect_groups(self, it, po, idxs, touch):
        """Rahmen und Gruppen (Punkt 102): eine Gruppe zählt nur ganz – ohne Taste, wenn alle ihre Elemente im Rahmen
        liegen, mit Alt (berührt), sobald eines berührt wird."""
        from . import groups
        gs = self.obj_groups(it)
        if not gs or not idxs:
            return idxs
        idxs = set(idxs)
        for t, _inside in groups.tops_in(gs, idxs).items():
            whole = self.expand_obj_groups(it, po, groups.leaves(gs, t))
            if touch or whole <= idxs:
                idxs |= whole
            else:
                idxs -= whole
        return idxs

    def _cut_rect(self, it, r, mods):
        """Schneidekonturen per Rahmen (Punkt 94): ohne Taste vollständig umschlossene, Alt = berührte; Umschalt =
        umschalten (hinzufügen/abwählen), sonst ersetzen. Gesperrte/ausgeblendete Ebene wird übersprungen."""
        from shapely.geometry import box
        units = self._cut_units(it)
        rb = box(min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))
        touch = bool(mods & Qt.AltModifier)
        ids = []
        for u in units:
            try:
                ok = u["line"].intersects(rb) if touch else u["line"].within(rb)
            except Exception:
                ok = False
            if ok:
                ids.append(u["id"])
        gs = self.cut_groups(it)
        if gs and ids and not self._cut_member_mode(it, units):   # Konturgruppen nur ganz (Punkt 102), außer 109
            from . import groups
            match, _by = groups.cut_resolver(gs, units)
            sel = set(ids)
            for t in {groups.top_of(gs, i, match) for i in ids} - {None}:
                sigs = groups.leaves(gs, t)
                whole = {u["id"] for u in units if any(match(sg, u["id"]) for sg in sigs)}
                sel = (sel | whole) if (touch or whole <= sel) else (sel - whole)
            ids = sorted(sel)
        if mods & Qt.ShiftModifier:
            if self._csel is None or self._csel["uid"] != it.ref.uid:
                self._csel = {"uid": it.ref.uid, "ids": set()}
            cur = self._csel["ids"]
            for i in ids:
                if i in cur:
                    cur.discard(i)
                else:
                    cur.add(i)
            self._draw_csel()
            self.cut_selection_changed.emit()
            return
        if ids:
            self.set_cut_selection(it, ids)
        else:
            self.clear_cut_selection()

    def cut_menu_select(self, vpos):
        """Rechtsklick in „Lack / Weiß / Schnittkontur“ ohne Werkzeug (145): Kontur unter dem Zeiger markieren.
        True, wenn danach eine Konturauswahl besteht."""
        it, p = self._item_at_view(vpos)
        if it is None:
            return False
        cid = self._cut_hit(it, p)
        if cid is None:
            return False
        same = self._csel and self._csel["uid"] == it.ref.uid
        if not (same and cid in self._csel["ids"]):
            self.set_cut_selection(it, self.expand_cut_groups(it, [cid]))
        return self.cut_selection() is not None

    def obj_menu_select(self, vpos):
        """Rechtsklick mit dem Auswahlwerkzeug: Objekt unter dem Zeiger auswählen, wenn es nicht schon dazugehört.
        True, wenn danach eine Auswahl besteht."""
        from . import objsel
        it, p = self._item_at_view(vpos)
        if it is not None:
            cid = self._cut_hit(it, p)
            if cid is not None:                  # Rechtsklick auf eine Schneidekontur: Menü für Konturen
                same = self._csel and self._csel["uid"] == it.ref.uid
                if not (same and cid in self._csel["ids"]):
                    self.set_cut_selection(it, self.expand_cut_groups(it, [cid]))
                return "cut"
            po, mapper = self.obj_context(it)
            pt = objsel.to_pdf(mapper, p.x(), p.y())
            free, split = self.split_of(it)
            hs = self._layer_filter(po, objsel.hits(po, pt, 3.0 / max(self.z, 1e-6), split, self.combos_of(it)))
            cur = self._osel["idx"] if (self._osel and self._osel["uid"] == it.ref.uid) else set()
            if hs and not (set(hs) & cur):
                self.set_obj_selection(it, self.expand_obj_groups(it, po, objsel.with_word(po, [hs[0]], free)))
        return self.obj_selection() is not None

    def mousePressEvent(self, e):
        mods = e.modifiers()
        if self._xf_drag is not None and e.button() == Qt.RightButton:
            # Rechtsklick während des Ziehens (192, wie CorelDRAW): beim Loslassen eine Kopie ablegen
            d = self._xf_drag
            d["copy"] = not d.get("copy")
            self._suppress_ctx = True
            self.viewport().setCursor(Qt.DragCopyCursor if d["copy"] else Qt.SizeAllCursor)
            self._hint("Kopie: beim Loslassen bleibt das Original stehen (nochmal Rechtsklick = ohne Kopie)"
                       if d["copy"] else "Ohne Kopie", 4000)
            e.accept()
            return
        if self.guide_press(e):                          # 320: Hilfslinie greifen
            e.accept()
            return
        if e.button() == Qt.LeftButton and self._nodes is None and self._poly is None and (
                self.measure_tool or (mods & Qt.ControlModifier and mods & Qt.ShiftModifier)):
            if self._meas_press(e):
                self.setFocus(Qt.MouseFocusReason)
                e.accept()
                return
        if self._nodes is not None and e.button() in (Qt.LeftButton, Qt.RightButton) \
                and not (e.modifiers() & Qt.ControlModifier) and not self.zoom_tool:
            self._nodes.press(e)
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        if self._poly is not None and e.button() in (Qt.LeftButton, Qt.RightButton) \
                and not (e.modifiers() & Qt.ControlModifier):
            self._poly_press(e)
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        if self.draw_tool == "line" and e.button() == Qt.RightButton and self.line_active():
            self.finish_line(True)
            e.accept()
            return
        if self.draw_tool and e.button() == Qt.LeftButton:
            for gi in getattr(self, "_hover_items", []):
                if gi.scene() is not None:
                    gi.scene().removeItem(gi)
            self._hover_items = []
        if self.draw_tool == "line" and e.button() == Qt.LeftButton:
            d = self._draw
            if d is not None and d.get("line"):
                it = self._item_by_uid(d["uid"])
                if it is not None:
                    d["p1"], d["mark"] = self._line_point(e, it, d)
                    d["press"] = e.position()
                    self._line_update()
            else:
                it, _p = self._item_at_view(e.position())
                if self._osel is not None:
                    self.clear_obj_selection()
                if it is not None:
                    p0, mark = self._draw_point(e, it)
                    self._draw = {"uid": it.ref.uid, "line": True, "pts": [p0], "p1": p0, "mark": mark,
                                  "press": e.position(), "first": True}
                    self._line_update()
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        if self.draw_tool and e.button() == Qt.LeftButton:
            it, _p = self._item_at_view(e.position())
            if self._osel is not None:              # neue Form beginnt: Markierung der vorigen aufheben (196)
                self.clear_obj_selection()
            if it is not None:
                p0, mark = self._draw_point(e, it)
                self._draw = {"uid": it.ref.uid, "p0": p0, "p1": p0, "mods": e.modifiers(), "mark": mark}
                self._draw_update()
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        ctrl = bool(e.modifiers() & Qt.ControlModifier)
        if self.select_tool and e.button() == Qt.LeftButton and not ctrl and \
                ((self._osel and self._osel.get("idx") and not self.sel_locked()) or self.cut_xf_active()):
            hit = self._xf_hit(e.position())
            hold = None
            if (hit is None or hit == ("anchor", 8)) and not (e.modifiers() & (Qt.ShiftModifier | Qt.AltModifier)):
                hold = self._hold_hit(e.position())           # Fangpunkt der Auswahl als Haltepunkt (225)
                if hold is not None and hit is None:
                    hit = ("move", -1)
            if hit is None and not (e.modifiers() & (Qt.ShiftModifier | Qt.AltModifier)) \
                    and self._xf_on_selected(e.position()) is not None:
                hit = ("move", -1)
            if hit is not None:
                self._xf_start(e, hit, hold)
                self.setFocus(Qt.MouseFocusReason)
                e.accept()
                return
        if e.button() == Qt.LeftButton and (self.zoom_tool or ctrl):
            # Lupe: Rahmen aufziehen (Werkzeug Z oder Strg + Ziehen)
            pos = e.position().toPoint()
            self._rb_origin = pos
            self._rb.setGeometry(QRect(pos, QSize()))
            self._rb.show()
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        if self.crop_tool and e.button() == Qt.LeftButton:
            self._crop_press(e.position(), e.modifiers())
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        if self.select_tool and e.button() == Qt.LeftButton:
            self._osel_press = (e.position().toPoint(), e.modifiers())
            self._osel_rb = False
            self.setFocus(Qt.MouseFocusReason)
            e.accept()
            return
        if e.button() == Qt.LeftButton and self.finish_view() and not (self.zoom_tool or self.crop_tool
                                                                       or self.select_tool or self.text_mode):
            self._fin_press = (e.position().toPoint(), e.modifiers())     # Klick ohne Ziehen wählt Kontur (145)
        if self.text_mode and e.button() == Qt.LeftButton:
            now = time.monotonic()
            t, pos, n = self._last_click
            dist = (e.position() - pos).manhattanLength()
            n = n + 1 if (now - t) < QApplication.doubleClickInterval() / 1000 and dist < 6 else 1
            self._last_click = (now, e.position(), n)
            self.setFocus(Qt.MouseFocusReason)
            self.text_press(e.position(), n)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.guide_double(e):                         # 320: Lage der Hilfslinie eingeben
            return
        if self.draw_tool == "line" and e.button() == Qt.LeftButton and self.line_active():
            self.finish_line(True)                      # 268: Doppelklick beendet den Linienzug
            e.accept()
            return
        if self._nodes is not None and e.button() == Qt.LeftButton and not self.zoom_tool:
            self._nodes.double(e)
            e.accept()
            return
        if self._poly is not None and e.button() == Qt.LeftButton:
            it, p = self._poly_item_point(e.position())
            hit = self._poly_hit(p) if it is not None else None
            if hit and hit[0] == "pt":
                self._poly_remove(hit[1])          # Doppelklick auf einen Punkt: entfernen
            e.accept()
            return
        if self.select_tool and e.button() == Qt.LeftButton and (e.modifiers() & Qt.ControlModifier):
            # Strg+Doppelklick (189): Element unter dem Zeiger wählen und Knoten bearbeiten
            self._rb.hide()
            self._rb_origin = None
            self._osel_press = None
            if self.group_member_pick(QPointF(e.position()), toggle=False):
                self.node_edit_requested.emit()
            e.accept()
            return
        if self.select_tool and e.button() == Qt.LeftButton:
            self._osel_press = None
            h = self._xf_hit(e.position()) if self._osel and self._xf_handles else None
            if h is not None and h[0] == "pivot":           # Doppelklick auf den Drehpunkt: zurück auf den Bezugspunkt
                self._xf_pivot = None
                self._draw_osel()
                self.anchor_changed.emit("pivot")
                e.accept()
                return
            self._osel_pick(e.position(), e.modifiers(), double=True)
            e.accept()
            return
        if self.zoom_tool and e.button() == Qt.LeftButton:
            self.mousePressEvent(e)          # schnelles zweites Klicken = weiter zoomen
            return
        if self.text_mode and e.button() == Qt.LeftButton:
            # Qt meldet den 2. Klick als Doppelklick → wie mousePressEvent behandeln
            self.mousePressEvent(e)
            return
        super().mouseDoubleClickEvent(e)

    def mouseMoveEvent(self, e):
        self._ruler_mouse = e.position()                 # 320: Marke in den Linealen
        if self.rulers_on:
            self._rulers_update()
        if self.guide_move(e):
            e.accept()
            return
        if not e.buttons() and self.guide_store is not None and self.guide_store.pages and self._guide_ok():
            h = self.guide_hit(e.position(), locked=False)
            if h is not None:
                self.viewport().setCursor(Qt.SplitVCursor if h[2] == "h" else Qt.SplitHCursor)
                self._g_hover = True
                e.accept()
                return
            if self._g_hover:
                self._g_hover = False
                self.viewport().unsetCursor()
        if self._meas is not None and self._meas.get("drag") is not None and e.buttons() & Qt.LeftButton:
            self._meas_move(e)
            e.accept()
            return
        if self.measure_tool and not e.buttons():
            h = self._meas_hit(e.position())
            self.viewport().setCursor(Qt.CrossCursor if h is None else
                                      (Qt.SizeFDiagCursor if h in (0, 4) else Qt.SizeBDiagCursor if h in (2, 6) else
                                       Qt.SizeVerCursor if h in (1, 5) else Qt.SizeHorCursor))
        if self._draw is not None and self._draw.get("line"):
            it = self._item_by_uid(self._draw["uid"])
            if it is not None:
                self._draw["p1"], self._draw["mark"] = self._line_point(e, it, self._draw)
                self._line_update()
            e.accept()
            return
        if self.draw_tool and self._draw is None and not (e.buttons() & Qt.LeftButton):
            self._draw_hover(e)                       # 275: Fangmarke vor dem Start
        if self._draw is not None and e.buttons() & Qt.LeftButton:
            it = self._item_by_uid(self._draw["uid"])
            if it is not None:
                self._draw["p1"], self._draw["mark"] = self._draw_point(e, it)
                self._draw["mods"] = e.modifiers()
                self._draw_update()
            e.accept()
            return
        if self._xf_drag is not None and e.buttons() & Qt.LeftButton:
            self._xf_move(e)
            e.accept()
            return
        if self.select_tool and self._xf_drag is None and (self._osel or self.cut_xf_active()) and self._xf_handles \
                and not e.buttons():
            h = self._xf_hit(e.position())
            hp = None
            if (h is None or h == ("anchor", 8)) and not self.sel_locked() and not (e.modifiers() & Qt.AltModifier):
                hp = self._hold_hit(e.position())             # Fangpunkt der Auswahl anzeigen (225)
            self._set_hold_mark(hp)
            if hp is not None:
                self.viewport().setCursor(Qt.SizeAllCursor)
            elif h is not None:
                self.viewport().setCursor(Qt.SizeAllCursor if h[0] in ("rot", "pivot") else
                                          (Qt.SizeFDiagCursor if h[1] in (0, 4) else
                                           Qt.SizeBDiagCursor if h[1] in (2, 6) else
                                           Qt.SizeVerCursor if h[1] in (1, 5) else Qt.SizeHorCursor))
            else:
                self.viewport().setCursor(Qt.ArrowCursor)
        if self._nodes is not None and self._rb_origin is None and not self.zoom_tool:
            self._nodes.move(e)
            e.accept()
            return
        if self._poly is not None and self._rb_origin is None:
            self._poly_move(e)
            e.accept()
            return
        if self._rb_origin is not None:
            self._rb.setGeometry(QRect(self._rb_origin, e.position().toPoint()).normalized())
            e.accept()
            return
        if self.crop_tool:
            if self._crop_drag is not None and e.buttons() & Qt.LeftButton:
                self._crop_move(e.position(), e.modifiers())
            else:
                self._crop_hover(e.position())
            e.accept()
            return
        if self.select_tool and self._osel_press is not None and e.buttons() & Qt.LeftButton:
            p0 = self._osel_press[0]
            pos = e.position().toPoint()
            if self._osel_rb or (pos - p0).manhattanLength() > 5:
                self._osel_rb = True
                self._rb.setGeometry(QRect(p0, pos).normalized())
                self._rb.show()
            e.accept()
            return
        if self.text_mode and self._sel_drag and e.buttons() & Qt.LeftButton:
            self.text_drag(e.position())
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.guide_release(e):                        # 320
            e.accept()
            return
        if self._meas is not None and self._meas.get("drag") is not None and e.button() == Qt.LeftButton:
            self._meas["drag"] = None
            self._meas["mark"] = None
            r = self._meas["r"]
            if r.width() < 1e-6 and r.height() < 1e-6:
                self.clear_measure()
            else:
                self._meas_draw()
            e.accept()
            return
        if self._draw is not None and self._draw.get("line") and e.button() == Qt.LeftButton:
            d = self._draw
            it = self._item_by_uid(d["uid"])
            if it is not None:
                d["p1"], d["mark"] = self._line_point(e, it, d)
            pr = d.get("press")
            dragged = pr is not None and (e.position() - pr).manhattanLength() > 4
            if d.get("first") and dragged:              # aufgezogen: eine gerade Linie
                d["pts"].append(d["p1"])
                d["p1"] = None
                self.finish_line(True)
            else:                                       # Klick: Punkt anfügen, weiter bis Doppelklick/Enter
                if not d.get("first"):
                    d["pts"].append(d["p1"])
                d["first"] = False
                if d.get("mark") and d["mark"][2] == "Startpunkt" and len(d["pts"]) >= 4:
                    self.finish_line(True)              # 275: auf den Startpunkt geklickt → geschlossen
                    e.accept()
                    return
                self._line_update()
            e.accept()
            return
        if self._draw is not None and e.button() == Qt.LeftButton:
            d = self._draw
            self._draw = None
            r = None
            if self._item_by_uid(d["uid"]) is not None:
                self._draw = d
                r = self._draw_rect()
                self._draw = None
            for gi in d.get("items", []):
                if gi.scene() is not None:
                    gi.scene().removeItem(gi)
            if r is not None and r.width() > 0.5 and r.height() > 0.5:
                self.draw_done.emit({"uid": d["uid"], "kind": self.draw_tool, "rect": QRectF(r)})
            e.accept()
            return
        if self._xf_drag is not None and e.button() == Qt.LeftButton:
            self._xf_release(e)
            e.accept()
            return
        if self._xf_drag is not None and e.button() == Qt.RightButton:
            e.accept()
            return
        if self._nodes is not None and self._rb_origin is None and not self.zoom_tool:
            self._nodes.release(e)
            e.accept()
            return
        if self._poly is not None and self._rb_origin is None:
            if self._poly.get("drag") is not None:
                self._poly["drag"] = None
                self._draw_poly()
            e.accept()
            return
        if self._rb_origin is not None and e.button() == Qt.LeftButton:
            pos = e.position().toPoint()
            rect = QRect(self._rb_origin, pos).normalized()
            self._rb.hide()
            self._rb_origin = None
            if rect.width() > 6 and rect.height() > 6:
                self.fit_rect(self.mapToScene(rect).boundingRect())
            elif self.select_tool and not self.zoom_tool:
                # Strg+Klick mit dem Auswahlwerkzeug: einzelnes Element, auch in einer Gruppe (Punkt 102)
                self.group_member_pick(QPointF(pos), toggle=bool(e.modifiers() & Qt.ShiftModifier))
            elif self.zoom_tool:
                self.zoom_at(pos, 0.5 if e.modifiers() & Qt.AltModifier else 2.0)
            e.accept()
            return
        if self.crop_tool and e.button() == Qt.LeftButton:
            cc = getattr(self, "_crop_click", None)
            self._crop_click = None
            if self._crop_drag is not None and cc is not None:
                it_, p_ = self._item_at_view(e.position())
                if p_ is not None and math.hypot(p_.x() - cc[1].x(), p_.y() - cc[1].y()) <= 2.0 / self._view_scale():
                    mode, _p0, r0 = self._crop_drag
                    self._crop_drag = None
                    if self._crop is not None:
                        self._crop["r"] = QRectF(r0)
                    k = cc[0]
                    self.crop_anchor = (.5, .5) if k == 8 else tuple(float(v) for v in self.XF_HANDLES[k])
                    self._draw_crop()
                    self.anchor_changed.emit("crop")
                    e.accept()
                    return
            if self._crop_drag is not None:
                self._crop_drag = None
                if self._crop is not None and (self._crop["r"].width() < 1 or self._crop["r"].height() < 1):
                    it = self._item_by_uid(self._crop["uid"])
                    if it is not None:
                        self.set_crop_rect(it, QRectF(0, 0, it.w, it.h))   # Klick ohne Ziehen: wieder ganze Seite
                    else:
                        self.clear_crop()
                self.crop_changed.emit()
            e.accept()
            return
        if self.select_tool and e.button() == Qt.LeftButton and self._osel_press is not None:
            p0, mods = self._osel_press
            if self._osel_rb:
                rect = QRect(p0, e.position().toPoint()).normalized()
                self._rb.hide()
                self._osel_rect(rect, mods)
            else:
                self._osel_pick(QPointF(p0), mods)
            self._osel_press = None
            self._osel_rb = False
            e.accept()
            return
        if self.text_mode and e.button() == Qt.LeftButton:
            self.text_release()
            e.accept()
            return
        fp = getattr(self, "_fin_press", None)
        self._fin_press = None
        super().mouseReleaseEvent(e)
        if fp is not None and e.button() == Qt.LeftButton and self.finish_view() \
                and (e.position().toPoint() - fp[0]).manhattanLength() <= 4:
            self.finish_pick(QPointF(fp[0]), fp[1])

    def finish_pick(self, vpos, mods):
        """Ansicht „Lack / Weiß / Schnittkontur“ ohne Werkzeug (145): Klick wählt die Schneidekontur unter dem Zeiger
        bzw. in deren Fläche, Umschalt schaltet hinzu/ab, Klick daneben hebt auf."""
        it, p = self._item_at_view(vpos)
        shift = bool(mods & Qt.ShiftModifier)
        cid = self._cut_hit(it, p) if it is not None else None
        if cid is None:
            if not shift:
                self.clear_cut_selection()
            return
        self.set_cut_selection(it, self.expand_cut_groups(it, [cid]), toggle=shift)

    def step_page(self, delta):
        """Eine Seite (Doppelseite: einen Bogen) vor oder zurück."""
        if not self.doc or not self.doc.pages:
            return
        cur = self._current
        if self.mode == "spread":
            rows = self._rows()
            r = next((k for k, row in enumerate(rows) if cur in row), 0)
            r = max(0, min(len(rows) - 1, r + delta))
            target = rows[r][0]
        else:
            target = max(0, min(len(self.doc.pages) - 1, cur + delta))
        if target != cur:
            self.goto(target)

    def keyPressEvent(self, e):
        k = e.key()
        if self.guide_key(e):                            # 320: Hilfslinie löschen / Ziehen abbrechen
            return
        if self._nodes is not None:
            if k in (Qt.Key_Return, Qt.Key_Enter):
                self.finish_nodes(True)
                return
            if self._nodes.key(e):
                return
        elif self.select_tool and self._osel and self._osel.get("idx"):
            name = self._obj_key_name(e)
            if name:
                self.obj_key.emit(name)
                return
            nd = self._nudge_dir(e)
            if nd is not None:
                self.obj_nudge.emit(*nd)
                return
        elif self.select_tool and self.cut_xf_active():                  # 248: Schneidekonturen mit Pfeiltasten
            name = self._cut_align_key(e)                                  # 265: L/R/T/B/C/E/P auch für freie Konturen
            if name:
                self.obj_key.emit(name)
                return
            nd = self._nudge_dir(e)
            if nd is not None:
                self.obj_nudge.emit(*nd)
                return
        if self._poly is not None and k in (Qt.Key_Return, Qt.Key_Enter):
            self.finish_poly(True)
            return
        if self.line_active() and k in (Qt.Key_Return, Qt.Key_Enter):      # 268
            self.finish_line(True)
            return
        if self.line_active() and k == Qt.Key_Backspace:                     # letzten Punkt zurücknehmen
            d = self._draw
            if len(d["pts"]) > 1:
                d["pts"].pop()
                self._line_update()
            else:
                self.finish_line(False)
            return
        if self.crop_tool and k in (Qt.Key_Return, Qt.Key_Enter) and self._crop is not None \
                and not self.crop_is_full():
            self.crop_apply.emit()
            return
        if self.zoom_tool and k == Qt.Key_Alt:
            self.viewport().setCursor(self._cur_zoom_out)
        if e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return super().keyPressEvent(e)
        if k == Qt.Key_Space:
            self.step_page(-1 if e.modifiers() & Qt.ShiftModifier else 1)
            return
        if k in (Qt.Key_Left, Qt.Key_Right):
            self.step_page(-1 if k == Qt.Key_Left else 1)
            return
        if k in (Qt.Key_Up, Qt.Key_Down) and self.mode in ("single", "spread"):
            sb = self.verticalScrollBar()
            down = k == Qt.Key_Down
            at_edge = (sb.maximum() <= sb.minimum() or
                       (down and sb.value() >= sb.maximum()) or
                       (not down and sb.value() <= sb.minimum()))
            if at_edge:
                before = self._current
                self.step_page(1 if down else -1)
                if not down and self._current != before:
                    sb.setValue(sb.maximum())     # vorherige Seite: unten weiterlesen
                return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if self.zoom_tool and e.key() == Qt.Key_Alt:
            self.viewport().setCursor(self._cur_zoom_in)
        super().keyReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            files = [u.toLocalFile() for u in e.mimeData().urls()
                     if _openable(u.toLocalFile())]
            if files:
                self.files_dropped.emit(files)
            e.acceptProposedAction()
        else:
            super().dropEvent(e)

    def scroll_fraction(self):
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        fx = (h.value() - h.minimum()) / max(1, h.maximum() - h.minimum())
        fy = (v.value() - v.minimum()) / max(1, v.maximum() - v.minimum())
        return fx, fy

    def set_scroll_fraction(self, fx, fy):
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        h.setValue(round(h.minimum() + fx * (h.maximum() - h.minimum())))
        v.setValue(round(v.minimum() + fy * (v.maximum() - v.minimum())))


def snap_mark_items(parent, x, y, kind, hold=False):
    """Fangmarke (seit 1.13.0, Punkt 154): kleiner Kreis mit Beschriftung am Fangpunkt. hold=True: Haltepunkt am
    markierten Objekt (blaues Quadrat, seit 1.15.8, Punkt 225)."""
    from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsRectItem, QGraphicsSimpleTextItem, QGraphicsItem
    col = QColor(0, 110, 230) if hold else QColor(0, 160, 80)
    e = (QGraphicsRectItem if hold else QGraphicsEllipseItem)(QRectF(-5, -5, 10, 10), parent)
    e.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
    e.setPos(x, y)
    e.setPen(QPen(col, 1.6))
    e.setBrush(Qt.NoBrush)
    e.setZValue(30)
    t = QGraphicsSimpleTextItem(kind, parent)
    if hold:
        e.setBrush(QBrush(QColor(0, 110, 230, 60)))
    t.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
    t.setPos(x, y)
    t.setBrush(QBrush(col))
    f = t.font()
    f.setPointSizeF(8.0)
    t.setFont(f)
    t.setTransform(QTransform.fromTranslate(8, 6))
    t.setZValue(30)
    bg = QGraphicsRectItem(t.boundingRect().adjusted(-2, 0, 2, 0), parent)    # lesbar auf jedem Untergrund (1.15.8)
    bg.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
    bg.setPos(x, y)
    bg.setTransform(QTransform.fromTranslate(8, 6))
    bg.setPen(Qt.NoPen)
    bg.setBrush(QBrush(QColor(255, 255, 255, 210)))
    bg.setZValue(29.5)
    return [e, t, bg]


def mat_mul(a, b):
    """Affine Matrizen (a b c d e f wie PDF): erst a, dann b."""
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def mat_inv(m):
    a, b, c, d, e, f = m
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    ia, ib, ic, id_ = d / det, -b / det, -c / det, a / det
    return [ia, ib, ic, id_, -(e * ia + f * ic), -(e * ib + f * id_)]


def _shrink(r, f):
    w, h = r[2] - r[0], r[3] - r[1]
    return (r[0] + w * f, r[1] + h * f, r[2] - w * f, r[3] - h * f)


def _contains(a, b):
    return a[0] <= b[0] + 0.5 and a[1] <= b[1] + 0.5 and a[2] >= b[2] - 0.5 and a[3] >= b[3] - 0.5


def _open_ext():
    from .svgdoc import OPEN_EXT
    return OPEN_EXT


def _openable(path):
    from .svgdoc import is_openable
    return is_openable(path)
