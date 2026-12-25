"""Touchscreen-Bedienung (ohne Stift).

Seitenansicht:
  1 Finger ziehen     gezoomte Seite verschieben
  Wischen ← / →       nächste / vorherige Seite (wenn die Seite in der Breite passt oder
                      der Rand schon erreicht ist); Einzel-/Doppelseite auch ↑ / ↓
  2 Finger            zoomen um den Punkt zwischen den Fingern (und verschieben)
  Doppeltippen        eingepasst ↔ 100 %
  Tippen              Ansicht aktivieren (Vergleich), im Vollbild Leiste / Rand blättert
Touchpad-Zoom (Windows-Präzisionstouchpad) über NativeGesture.

Miniaturleiste:
  Wischen             scrollen
  Tippen              Seite wählen
  Halten + ziehen     Seiten umsortieren
  Halten + loslassen  Kontextmenü
"""
import math
import time

from PySide6.QtCore import Qt, QEvent, QObject, QPointF, QPoint, QTimer, Signal
from PySide6.QtGui import QEventPoint

TAP_MOVE = 14          # px – mehr Bewegung ist kein Tippen
TAP_TIME = 0.35        # s
DOUBLE_TAP = 0.35      # s zwischen zwei Tipps
SWIPE_MIN = 80         # px
SWIPE_TIME = 0.8       # s
HOLD_MS = 500
HOLD_MOVE = 20         # px – so viel darf sich der Finger beim Halten bewegen


def _pts(e):
    return [p for p in e.points() if p.state() != QEventPoint.State.Released] or list(e.points())


def _is_touchscreen(e):
    try:
        from PySide6.QtGui import QInputDevice
        return e.device().type() == QInputDevice.DeviceType.TouchScreen
    except Exception:
        return True


class CanvasTouch(QObject):
    tapped = Signal(QPointF)        # Viewport-Koordinaten
    long_pressed = Signal(QPointF)  # Halten + Loslassen → Menü

    def __init__(self, canvas):
        super().__init__(canvas)
        self.cv = canvas
        vp = canvas.viewport()
        vp.setAttribute(Qt.WA_AcceptTouchEvents, True)
        vp.installEventFilter(self)
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.setInterval(HOLD_MS + 100)
        self.hold.timeout.connect(self._on_hold)
        self.held = False
        self._reset()
        self._last_tap = (0.0, QPointF())

    def _reset(self):
        self.start = None
        self.t0 = 0.0
        self.last = None
        self.moved = 0.0
        self.pinch = None
        self.was_pinch = False
        self.edge_l = self.edge_r = self.edge_t = self.edge_b = False
        self.held = False
        if hasattr(self, "hold"):
            self.hold.stop()

    def _on_hold(self):
        if self.start is not None and self.pinch is None and self.moved <= HOLD_MOVE:
            self.held = True

    # ------------------------------------------------------------------
    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.NativeGesture:
            return self._native(e)
        if t not in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel):
            return False
        if not _is_touchscreen(e):
            return False
        if t == QEvent.TouchCancel:
            # Windows übernimmt langes Drücken manchmal selbst → Menü trotzdem öffnen
            if self.held and self.last is not None:
                self.long_pressed.emit(QPointF(self.last))
            self._reset()
            e.accept()
            return True
        pts = _pts(e)
        if t == QEvent.TouchBegin:
            self._begin(pts)
        elif t == QEvent.TouchUpdate:
            self._update(pts)
        else:
            self._end(e)
        e.accept()
        return True

    def _begin(self, pts):
        self._reset()
        p = pts[0].position()
        self.start = QPointF(p)
        self.last = QPointF(p)
        self.t0 = time.monotonic()
        h, v = self.cv.horizontalScrollBar(), self.cv.verticalScrollBar()
        self.edge_l = h.value() <= h.minimum()
        self.edge_r = h.value() >= h.maximum()
        self.edge_t = v.value() <= v.minimum()
        self.edge_b = v.value() >= v.maximum()
        if len(pts) >= 2:
            self._pinch_start(pts)
        else:
            self.hold.start()
            if self.cv.text_mode:
                self.cv.text_press(QPointF(p))

    def _pinch_start(self, pts):
        a, b = pts[0].position(), pts[1].position()
        c = (a + b) / 2
        self.hold.stop()
        self.pinch = {"d0": max(10.0, math.dist((a.x(), a.y()), (b.x(), b.y()))),
                      "z0": self.cv.z, "sp": self.cv.mapToScene(c.toPoint())}
        self.was_pinch = True

    def _update(self, pts):
        cv = self.cv
        if len(pts) >= 2:
            if self.pinch is None:
                self._pinch_start(pts)
            a, b = pts[0].position(), pts[1].position()
            c = (a + b) / 2
            d = max(10.0, math.dist((a.x(), a.y()), (b.x(), b.y())))
            z = self.pinch["z0"] * d / self.pinch["d0"]
            cv.set_zoom(z, None)
            # Szenenpunkt zwischen den Fingern bleibt unter den Fingern
            vp = cv.mapFromScene(self.pinch["sp"])
            h, v = cv.horizontalScrollBar(), cv.verticalScrollBar()
            h.setValue(h.value() + round(vp.x() - c.x()))
            v.setValue(v.value() + round(vp.y() - c.y()))
            return
        if self.pinch is not None:
            # von zwei auf einen Finger: nicht springen
            self.pinch = None
            self.last = QPointF(pts[0].position())
            return
        p = pts[0].position()
        dx, dy = p.x() - self.last.x(), p.y() - self.last.y()
        self.last = QPointF(p)
        self.moved = max(self.moved, math.dist((p.x(), p.y()), (self.start.x(), self.start.y())))
        if self.moved > HOLD_MOVE:
            self.hold.stop()
        if self.held:
            return
        if self.moved > TAP_MOVE and cv.text_mode:
            cv.text_drag(QPointF(p))           # Textmodus: Finger markiert statt verschiebt
            return
        if self.moved > TAP_MOVE:
            h, v = cv.horizontalScrollBar(), cv.verticalScrollBar()
            h.setValue(round(h.value() - dx))
            v.setValue(round(v.value() - dy))

    def _end(self, e):
        cv = self.cv
        if self.start is None:
            return
        pts = list(e.points())
        p = pts[0].position() if pts else self.last
        dt = time.monotonic() - self.t0
        dx, dy = p.x() - self.start.x(), p.y() - self.start.y()
        if self.was_pinch:
            cv.schedule()
            self._reset()
            return
        if cv.text_mode:
            cv.text_release()
        if self.held:
            self._reset()
            self.long_pressed.emit(QPointF(p))
            return
        if cv.text_mode and self.moved > TAP_MOVE:
            self._reset()                      # Textauswahl: kein Wischen/Blättern
            return
        if self.moved <= TAP_MOVE and dt <= TAP_TIME:
            now = time.monotonic()
            lt, lp = self._last_tap
            if now - lt <= DOUBLE_TAP and math.dist((p.x(), p.y()), (lp.x(), lp.y())) < 40:
                self._last_tap = (0.0, QPointF())
                self._double_tap()
            else:
                self._last_tap = (now, QPointF(p))
                cv.setFocus(Qt.MouseFocusReason)
                self.tapped.emit(QPointF(p))
            self._reset()
            return
        if dt <= SWIPE_TIME:
            h, v = cv.horizontalScrollBar(), cv.verticalScrollBar()
            if abs(dx) >= SWIPE_MIN and abs(dx) > 1.5 * abs(dy):
                fits = h.maximum() <= h.minimum()
                if dx < 0 and (fits or self.edge_r):
                    cv.step_page(1)
                elif dx > 0 and (fits or self.edge_l):
                    cv.step_page(-1)
            elif (abs(dy) >= SWIPE_MIN and abs(dy) > 1.5 * abs(dx)
                  and cv.mode in ("single", "spread")):
                fits = v.maximum() <= v.minimum()
                if dy < 0 and (fits or self.edge_b):
                    cv.step_page(1)
                elif dy > 0 and (fits or self.edge_t):
                    cv.step_page(-1)
        cv.schedule()
        self._reset()

    def _double_tap(self):
        cv = self.cv
        if cv.text_mode:
            lt, lp = self._last_tap
            cv.text_press(self.last or QPointF(), 2)   # Textmodus: Doppeltippen = Wort
            return
        if cv.fit:
            cv.zoom_100()
        else:
            cv.apply_fit("page")

    def _native(self, e):
        """Touchpad-Zoom (Präzisionstouchpad)."""
        try:
            if e.gestureType() == Qt.ZoomNativeGesture:
                self.cv.zoom_by(1.0 + e.value())
                e.accept()
                return True
        except Exception:
            pass
        return False


class ThumbTouch(QObject):
    """Touch in der Miniaturleiste: wischen = scrollen, halten = umsortieren/Menü."""

    def __init__(self, lst):
        super().__init__(lst)
        self.lst = lst
        vp = lst.viewport()
        vp.setAttribute(Qt.WA_AcceptTouchEvents, True)
        vp.installEventFilter(self)
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.setInterval(HOLD_MS)
        self.hold.timeout.connect(self._on_hold)
        self._reset()

    def _reset(self):
        self.start = None
        self.last = None
        self.t0 = 0.0
        self.moved = 0.0
        self.holding = False
        self.dragged = False
        self.hold.stop()
        if getattr(self.lst, "_hold_row", None) is not None:
            self.lst._hold_row = None
            self.lst.viewport().update()

    def eventFilter(self, obj, e):
        t = e.type()
        if t not in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel):
            return False
        if not _is_touchscreen(e):
            return False
        lst = self.lst
        if t == QEvent.TouchCancel:
            lst._drop_at = None
            lst.viewport().update()
            # Windows-„Gedrückt halten“ bricht die Berührung ab → Menü trotzdem zeigen
            show_menu = self.holding and not self.dragged and self.last is not None
            pos = self.last.toPoint() if self.last is not None else None
            self._reset()
            if show_menu:
                lst.context.emit(pos)
        elif t == QEvent.TouchBegin:
            self._reset()
            p = _pts(e)[0].position()
            self.start = self.last = QPointF(p)
            self.t0 = time.monotonic()
            self.hold.start()
        elif t == QEvent.TouchUpdate and self.start is not None:
            p = _pts(e)[0].position()
            dy = p.y() - self.last.y()
            self.last = QPointF(p)
            self.moved = max(self.moved, math.dist((p.x(), p.y()), (self.start.x(), self.start.y())))
            if self.holding:
                self.dragged = self.dragged or self.moved > HOLD_MOVE
                if self.dragged:
                    lst._drop_at = lst._target(p.toPoint())
                    lst.viewport().update()
                    # am Rand weiterscrollen
                    sb = lst.verticalScrollBar()
                    if p.y() < 30:
                        sb.setValue(sb.value() - 15)
                    elif p.y() > lst.viewport().height() - 30:
                        sb.setValue(sb.value() + 15)
            elif self.moved > TAP_MOVE:
                if self.moved > HOLD_MOVE:
                    self.hold.stop()
                sb = lst.verticalScrollBar()
                sb.setValue(round(sb.value() - dy))
        elif t == QEvent.TouchEnd and self.start is not None:
            pts = list(e.points())
            p = pts[0].position() if pts else self.last
            self.hold.stop()
            if self.holding:
                if self.dragged:
                    target = lst._target(p.toPoint())
                    lst._drop_at = None
                    lst.viewport().update()
                    uids = lst.selected_uids()
                    if uids:
                        lst.moved.emit(uids, target)
                else:
                    pos = p.toPoint()
                    self._reset()
                    lst.context.emit(pos)
                    e.accept()
                    return True
            elif self.moved <= TAP_MOVE:
                it = lst.itemAt(p.toPoint())
                if it is not None:
                    lst.setFocus(Qt.MouseFocusReason)
                    if getattr(lst, "select_mode", False):
                        # Auswahlmodus: Antippen schaltet die Markierung um
                        it.setSelected(not it.isSelected())
                        lst.setCurrentItem(it, lst.selectionModel().SelectionFlag.NoUpdate)
                    else:
                        lst.clearSelection()
                        lst.setCurrentItem(it)
                        it.setSelected(True)
                        lst.activated_page.emit(lst.row(it))
            self._reset()
        e.accept()
        return True

    def _on_hold(self):
        lst = self.lst
        if self.start is None or self.moved > HOLD_MOVE:
            return
        it = lst.itemAt(self.start.toPoint())
        if it is None:
            return
        self.holding = True
        lst._hold_row = lst.row(it)          # kurzer Rahmen als Rückmeldung
        lst.viewport().update()
        if not it.isSelected():
            if not getattr(lst, "select_mode", False):
                lst.clearSelection()
            it.setSelected(True)
        lst.setCurrentItem(it, lst.selectionModel().SelectionFlag.NoUpdate)
        lst.setFocus(Qt.MouseFocusReason)
