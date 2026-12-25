"""Vollbild (Kiosk): nur die Seite auf dunklem Grund, Bedienleiste erscheint bei Mausbewegung."""
from PySide6.QtCore import Qt, QEvent, QObject, QTimer, QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget, QHBoxLayout, QToolButton, QLabel

HIDE_MS = 2500
EDGE = 0.12          # Klick in die äußeren 12 % links/rechts blättert


class KioskBar(QWidget):
    """Halbtransparente Leiste unten in der Mitte."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("kioskbar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            "#kioskbar { background: rgba(20,21,24,0.82); border-radius: 10px; }"
            "#kioskbar QToolButton { color: #e6e6e6; background: transparent; border: none;"
            " padding: 6px 12px; font-size: 14px; border-radius: 6px; }"
            "#kioskbar QToolButton:hover { background: rgba(255,255,255,0.14); }"
            "#kioskbar QLabel { color: #e6e6e6; font-size: 14px; padding: 0 10px; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(2)
        self.b_prev = self._btn("◀", "Vorherige Seite (←)")
        self.lbl = QLabel("")
        self.lbl.setMinimumWidth(150)
        self.lbl.setAlignment(Qt.AlignCenter)
        self.b_next = self._btn("▶", "Nächste Seite (→)")
        self.b_fit = self._btn("Einpassen", "Seite einpassen (Strg+0)")
        self.b_exit = self._btn("✕  Vollbild beenden", "Vollbild beenden (Esc oder F11)")
        for w in (self.b_prev, self.lbl, self.b_next, self.b_fit, self.b_exit):
            lay.addWidget(w)
        self.hide()

    def _btn(self, text, tip):
        b = QToolButton(self)
        b.setText(text)
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def place(self):
        p = self.parentWidget()
        if p is None:
            return
        self.adjustSize()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 28)
        self.raise_()


class Kiosk(QObject):
    """Steuert den Vollbildmodus eines PrimeView-Hauptfensters."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.active = False
        self._state = {}
        self.bar = KioskBar(win.centralWidget())
        self.bar.b_prev.clicked.connect(lambda: self._step(-1))
        self.bar.b_next.clicked.connect(lambda: self._step(1))
        self.bar.b_fit.clicked.connect(lambda: win._zoom_cmd(lambda c: c.apply_fit("page")))
        self.bar.b_exit.clicked.connect(self.leave)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(HIDE_MS)
        self.timer.timeout.connect(self._hide_bar)
        self._press = None

    # ------------------------------------------------------------------
    def toggle(self):
        self.leave() if self.active else self.enter()

    def enter(self):
        w = self.win
        if self.active or not w.doc:
            return
        self.active = True
        self._state = {
            "maximized": w.isMaximized(),
            "tb": w.tb.isVisible(),
            "tb2": w.tb2.isVisible(),
            "dock": w.dock.isVisible(),
            "status": w.statusBar().isVisible(),
            "cmp": w.cmp_bar.isVisible(),
        }
        w.tb.hide()
        w.tb2.hide()
        w.dock.hide()
        if getattr(w, "pages_side", None) is not None:      # 273: Leiste ▸ der Seitenleiste
            w.pages_side.hide()
        w.statusBar().hide()
        w.cmp_bar.hide()
        for c in (w.canvas, w.canvas2):
            c.set_background(QColor(14, 15, 17))
            c.viewport().setMouseTracking(True)
            c.viewport().installEventFilter(self)
        w.showFullScreen()
        w._update_actions()
        QTimer.singleShot(50, lambda: (w._zoom_cmd(lambda c: c.apply_fit(c.fit or "page")),
                                       w.active.setFocus(), self._show_bar()))

    def leave(self):
        w = self.win
        if not self.active:
            return
        self.active = False
        self.timer.stop()
        self.bar.hide()
        for c in (w.canvas, w.canvas2):
            c.viewport().removeEventFilter(self)
            c.viewport().unsetCursor()
        w._apply_canvas_bg()
        st = self._state
        # Leisten nach Einstellung wiederherstellen – nicht nach dem Schnappschuss beim
        # Einschalten (beim Drehen des Bildschirms meldet Windows sie kurz als unsichtbar)
        w.tb.show()
        w.tb2.show()
        w.statusBar().show()
        w.dock.setVisible(bool(w.settings.panel_visible))
        if getattr(w, "pages_side", None) is not None:
            w.pages_side.setVisible(not w.settings.panel_visible)
        w.cmp_bar.setVisible(w._mode() == "compare")
        if st.get("maximized", True):
            w.showMaximized()
        else:
            w.showNormal()
        w._update_actions()
        QTimer.singleShot(50, lambda: (w._wrap_toolbars(),
                                       w._zoom_cmd(lambda c: c.apply_fit(c.fit) if c.fit else None)))

    # ------------------------------------------------------------------
    def _step(self, d):
        cv = self.win.active if self.win._mode() == "compare" else self.win.canvas
        cv.step_page(d)
        self.update_label()
        self._show_bar()

    def update_label(self):
        w = self.win
        if not w.doc:
            return
        cv = w.active if w._mode() == "compare" else w.canvas
        i = cv.current()
        if 0 <= i < len(w.doc.pages):
            self.bar.lbl.setText(f"Seite {w.doc.page_text(w.doc.pages[i], i + 1)} / "
                                 f"{len(w.doc.pages)}")

    def _show_bar(self):
        if not self.active:
            return
        self.update_label()
        self.bar.place()
        self.bar.show()
        for c in (self.win.canvas, self.win.canvas2):
            c.viewport().setCursor(Qt.OpenHandCursor)
        self.timer.start()

    def _hide_bar(self):
        if not self.active:
            return
        if self.bar.underMouse():
            self.timer.start()
            return
        self.bar.hide()
        for c in (self.win.canvas, self.win.canvas2):
            c.viewport().setCursor(Qt.BlankCursor)

    def on_tap(self, canvas, pos):
        """Tippen auf dem Touchscreen: Leiste zeigen, am Rand blättern."""
        if not self.active:
            return
        wdt = canvas.viewport().width()
        if pos.x() < wdt * EDGE:
            canvas.step_page(-1)
        elif pos.x() > wdt * (1 - EDGE):
            canvas.step_page(1)
        self._show_bar()

    def eventFilter(self, obj, e):
        if not self.active:
            return False
        t = e.type()
        if t == QEvent.MouseMove:
            self._show_bar()
        elif t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            self._press = e.position().toPoint()
        elif t == QEvent.MouseButtonRelease and e.button() == Qt.LeftButton and self._press:
            pos = e.position().toPoint()
            moved = (pos - self._press).manhattanLength()
            self._press = None
            if moved <= 4:
                wdt = obj.width()
                x = pos.x()
                cv = obj.parentWidget()
                if x < wdt * EDGE:
                    cv.step_page(-1)
                elif x > wdt * (1 - EDGE):
                    cv.step_page(1)
                self.update_label()
        return False
