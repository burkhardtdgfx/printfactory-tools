"""Gemeinsamer Look für PMM-Analyzer und ProofView (Paletten, Farben, Stylesheet).

Diese Datei ist in beiden Programmen identisch (PMM-Analyzer: pf_style.py,
ProofView: proofview/pf_style.py) und darf keine programmspezifischen Importe enthalten.
"""
import os
import tempfile

from PySide6.QtCore import Qt, QPointF, QObject, QEvent, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPalette, QPixmap, QPainter, QPolygonF
from PySide6.QtWidgets import QApplication, QAbstractSpinBox, QLineEdit

STYLE_VERSION = 3
LIVE_DELAY_MS = 450      # Zahlenfelder ohne Sofortübernahme: Wert nach dieser Tipp-Pause übernehmen

COLORS = {
    "dark": {"tb": "#2c2e31", "deep": "#1e1f22", "bar": "#2b2d30", "fg": "#dfe1e5",
             "muted": "#8c8f94", "border": "#4e5155", "btn": "#3a3d41", "btn_h": "#47494e",
             "accent": "#3f7ad6", "accent_h": "#5a90e6", "head": "#7cb0ff", "warn": "#fbbf24",
             "err": "#f87171", "ok": "#4ade80", "seg_on": "#3f7ad6"},
    "light": {"tb": "#eceef1", "deep": "#ffffff", "bar": "#f4f5f7", "fg": "#1f2328",
              "muted": "#6b7076", "border": "#c4c7cc", "btn": "#e4e6ea", "btn_h": "#d6d9de",
              "accent": "#2b6cd4", "accent_h": "#1f57b3", "head": "#1d4ed8", "warn": "#b45309",
              "err": "#b91c1c", "ok": "#15803d", "seg_on": "#2b6cd4"},
}


def dark_palette():
    p = QPalette()
    base, win, text = QColor(30, 31, 34), QColor(43, 45, 48), QColor(230, 230, 230)
    for group in (QPalette.Active, QPalette.Inactive):
        p.setColor(group, QPalette.Window, win)
        p.setColor(group, QPalette.WindowText, text)
        p.setColor(group, QPalette.Base, base)
        p.setColor(group, QPalette.AlternateBase, QColor(38, 40, 43))
        p.setColor(group, QPalette.ToolTipBase, QColor(50, 52, 56))
        p.setColor(group, QPalette.ToolTipText, text)
        p.setColor(group, QPalette.PlaceholderText, QColor(140, 140, 140))
        p.setColor(group, QPalette.Text, text)
        p.setColor(group, QPalette.Button, QColor(53, 55, 59))
        p.setColor(group, QPalette.ButtonText, text)
        p.setColor(group, QPalette.BrightText, QColor(255, 80, 80))
        p.setColor(group, QPalette.Link, QColor(110, 160, 255))
        p.setColor(group, QPalette.Highlight, QColor(63, 122, 214))
        p.setColor(group, QPalette.HighlightedText, QColor(255, 255, 255))
        p.setColor(group, QPalette.Light, QColor(70, 72, 76))
        p.setColor(group, QPalette.Midlight, QColor(60, 62, 66))
        p.setColor(group, QPalette.Mid, QColor(45, 47, 50))
        p.setColor(group, QPalette.Dark, QColor(25, 26, 28))
        p.setColor(group, QPalette.Shadow, QColor(0, 0, 0))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(120, 120, 120))
    p.setColor(QPalette.Disabled, QPalette.Base, base)
    p.setColor(QPalette.Disabled, QPalette.Window, win)
    p.setColor(QPalette.Disabled, QPalette.Button, QColor(45, 47, 50))
    return p


def light_palette():
    p = QPalette(QColor(244, 245, 247))
    for group in (QPalette.Active, QPalette.Inactive):
        p.setColor(group, QPalette.Window, QColor(244, 245, 247))
        p.setColor(group, QPalette.Base, QColor(255, 255, 255))
        p.setColor(group, QPalette.AlternateBase, QColor(238, 240, 243))
        p.setColor(group, QPalette.Text, QColor(31, 35, 40))
        p.setColor(group, QPalette.WindowText, QColor(31, 35, 40))
        p.setColor(group, QPalette.ButtonText, QColor(31, 35, 40))
        p.setColor(group, QPalette.Button, QColor(228, 230, 234))
        p.setColor(group, QPalette.Highlight, QColor(43, 108, 212))
        p.setColor(group, QPalette.HighlightedText, QColor(255, 255, 255))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(160, 164, 170))
    return p


def system_is_dark():
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def _arrow(color, up):
    """Kleines Dreieck als PNG (für Aufklapp- und Spinbox-Pfeile); Pfad mit '/' für QSS."""
    name = "pfarrow_%s_%s.png" % (color.lstrip("#"), "up" if up else "down")
    path = os.path.join(tempfile.gettempdir(), name)
    if not os.path.isfile(path):
        pm = QPixmap(10, 10)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        pts = [QPointF(1.5, 6.5), QPointF(8.5, 6.5), QPointF(5, 2.5)] if up else \
              [QPointF(1.5, 3.5), QPointF(8.5, 3.5), QPointF(5, 7.5)]
        p.drawPolygon(QPolygonF(pts))
        p.end()
        pm.save(path, "PNG")
    return path.replace("\\", "/")


def build_qss(c):
    down, up = _arrow(c["muted"], False), _arrow(c["muted"], True)
    return f"""
    QFrame#toolbar {{ background: {c['tb']}; border-bottom: 1px solid {c['border']}; }}
    QFrame#sidebar {{ background: {c['bar']}; border-left: 1px solid {c['border']}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QWidget#sideinner {{ background: {c['bar']}; }}
    QLabel#muted {{ color: {c['muted']}; }}
    QLabel#sech {{ color: {c['muted']}; font-weight: 600; letter-spacing: 1px; }}

    QToolBar {{ background: {c['tb']}; border: none; border-bottom: 1px solid {c['border']};
        padding: 6px 8px; spacing: 4px; }}
    QToolBar::separator {{ background: {c['border']}; width: 1px; margin: 4px 3px; }}
    QPushButton, QToolButton {{ background: {c['btn']}; border: 1px solid {c['border']};
        border-radius: 6px; padding: 5px 14px; color: {c['fg']}; }}
    QPushButton:hover, QToolButton:hover {{ background: {c['btn_h']}; }}
    QPushButton:checked, QToolButton:checked {{ background: {c['accent']}; color: #ffffff;
        border-color: {c['accent']}; }}
    QPushButton:disabled, QToolButton:disabled {{ color: {c['muted']}; background: {c['tb']}; }}
    QToolButton::menu-indicator {{ image: none; width: 0px; }}
    QToolButton::menu-button {{ border: none; border-left: 1px solid {c['border']};
        border-top-right-radius: 6px; border-bottom-right-radius: 6px; width: 18px; }}
    QToolButton::menu-arrow {{ image: url({down}); }}
    QToolButton[popupMode="1"] {{ padding-right: 22px; }}
    QToolBar QToolButton {{ padding: 5px 10px; }}
    QToolBar QToolButton[popupMode="1"] {{ padding-right: 22px; }}
    QToolBar QToolButton[compact="true"] {{ padding: 5px 7px; min-width: 18px; }}
    QToolButton[flat="true"] {{ background: transparent; border: 1px solid transparent; }}
    QToolButton[flat="true"]:hover {{ background: {c['btn_h']}; }}

    QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{ background: {c['deep']};
        border: 1px solid {c['border']}; border-radius: 6px; padding: 3px 8px; color: {c['fg']};
        selection-background-color: {c['accent']}; selection-color: #ffffff; }}
    QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{
        border-color: {c['muted']}; }}
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
        border-color: {c['accent']}; }}
    QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {{ color: {c['muted']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
    QComboBox QAbstractItemView {{ background: {c['bar']}; border: 1px solid {c['border']};
        selection-background-color: {c['accent']}; selection-color: #ffffff; outline: 0; }}

    QMenuBar {{ background: {c['tb']}; color: {c['fg']}; }}
    QMenuBar::item {{ padding: 4px 10px; border-radius: 4px; background: transparent; }}
    QMenuBar::item:selected {{ background: {c['btn_h']}; }}
    QMenu {{ background: {c['bar']}; border: 1px solid {c['border']}; padding: 4px; }}
    QMenu::item {{ padding: 5px 24px 5px 20px; border-radius: 4px; color: {c['fg']}; }}
    QMenu::item:selected {{ background: {c['accent']}; color: #ffffff; }}
    QMenu::item:disabled {{ color: {c['muted']}; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 6px; }}
    QToolTip {{ background: {c['bar']}; color: {c['fg']}; border: 1px solid {c['border']};
        padding: 3px 6px; }}

    QTextEdit, QTextBrowser, QPlainTextEdit {{ background: {c['deep']}; border: none;
        color: {c['fg']}; selection-background-color: {c['accent']}; }}
    QTreeView, QTreeWidget, QListView, QListWidget, QTableView {{ background: {c['deep']};
        border: 1px solid {c['border']}; color: {c['fg']}; outline: 0;
        alternate-background-color: {c['bar']}; }}
    QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {{
        background: {c['accent']}; color: #ffffff; }}
    QTreeView::item:selected:!active, QListView::item:selected:!active {{
        background: {c['accent']}; color: #ffffff; }}
    QHeaderView::section {{ background: {c['tb']}; color: {c['muted']}; border: none;
        border-bottom: 1px solid {c['border']}; padding: 4px 8px; }}

    QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 6px; }}
    QTabBar::tab {{ background: {c['tb']}; color: {c['muted']}; border: 1px solid {c['border']};
        border-bottom: none; padding: 5px 14px; border-top-left-radius: 6px;
        border-top-right-radius: 6px; margin-right: 2px; }}
    QTabBar::tab:selected {{ background: {c['bar']}; color: {c['fg']}; }}
    QTabBar::tab:hover {{ color: {c['fg']}; }}

    QDockWidget {{ color: {c['fg']}; }}
    QDockWidget::title {{ background: {c['tb']}; padding: 6px 8px;
        border-bottom: 1px solid {c['border']}; }}
    QProgressBar {{ background: {c['deep']}; border: 1px solid {c['border']};
        border-radius: 6px; text-align: center; color: {c['fg']}; }}
    QProgressBar::chunk {{ background: {c['accent']}; border-radius: 5px; }}
    QGroupBox {{ border: 1px solid {c['border']}; border-radius: 6px; margin-top: 10px;
        padding-top: 8px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px;
        color: {c['muted']}; }}

    QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
    QScrollBar::handle {{ background: {c['border']}; border-radius: 5px; min-height: 24px;
        min-width: 24px; margin: 2px; }}
    QScrollBar::handle:hover {{ background: {c['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

    QStatusBar {{ background: {c['tb']}; color: {c['muted']}; border-top: 1px solid {c['border']}; }}
    QStatusBar QLabel {{ color: {c['muted']}; }}
    QSplitter::handle {{ background: {c['border']}; }}
    """


class _InputHelper(QObject):
    """Eingabefelder für alle Programme gleich:
    - Klick (Maus/Touch) in ein Zahlen- oder Textfeld markiert den ganzen Inhalt (wie Tab) – Tippen ersetzt ihn,
      ein zweiter Klick setzt den Cursor normal.
    - Zahlenfelder, die ihren Wert sonst erst mit Enter/Tab übernehmen (keyboardTracking aus), übernehmen ihn nach
      einer kurzen Tipp-Pause (LIVE_DELAY_MS); Enter/Tab wie bisher."""

    def eventFilter(self, obj, ev):
        try:
            if ev.type() == QEvent.FocusIn and ev.reason() == Qt.MouseFocusReason:
                w = self._field(obj)
                if w is not None:
                    QTimer.singleShot(0, lambda w=w: self._select_all(w))
            elif ev.type() == QEvent.FocusIn and isinstance(obj, QAbstractSpinBox):
                self._live(obj)
        except Exception:
            pass
        return False

    @staticmethod
    def _field(obj):
        if isinstance(obj, QAbstractSpinBox):
            _InputHelper._live(obj)
            return obj
        if isinstance(obj, QLineEdit) and not obj.isReadOnly():
            p = obj.parent()
            return p if isinstance(p, QAbstractSpinBox) else obj
        return None

    @staticmethod
    def _select_all(w):
        try:
            if w.hasFocus() or (isinstance(w, QAbstractSpinBox) and w.lineEdit().hasFocus()):
                w.selectAll()
        except RuntimeError:            # Feld inzwischen gelöscht
            pass

    @staticmethod
    def _live(sb):
        if sb.keyboardTracking() or sb.property("_pf_live") or sb.isReadOnly():
            return
        sb.setProperty("_pf_live", True)
        t = QTimer(sb)
        t.setSingleShot(True)
        t.setInterval(LIVE_DELAY_MS)

        def commit(sb=sb):
            try:
                if sb.hasFocus() and not sb.keyboardTracking():
                    le = sb.lineEdit()
                    txt, cur = le.text(), le.cursorPosition()
                    sb.interpretText()      # wie Enter: valueChanged nur bei geändertem Wert
                    if le.text() != txt:    # getippten Text stehen lassen (z. B. „300“ + „,5“ weiter tippen);
                        le.blockSignals(True)   # formatiert wird beim Verlassen bzw. mit Enter
                        le.setText(txt)
                        le.setCursorPosition(cur)
                        le.blockSignals(False)
            except RuntimeError:
                pass
        t.timeout.connect(commit)
        sb.lineEdit().textEdited.connect(lambda _t: t.start())


def install_input_helper(app=None):
    """Eingabefeld-Verhalten (siehe _InputHelper) einmal an der Anwendung installieren."""
    app = app or QApplication.instance()
    if app is None or getattr(app, "_pf_input_helper", None) is not None:
        return
    helper = _InputHelper(app)
    app.installEventFilter(helper)
    app._pf_input_helper = helper


def apply_app_theme(theme):
    """Setzt Palette und Stylesheet für 'auto' | 'light' | 'dark'.
    Rückgabe: (dark: bool, colors: dict)."""
    app = QApplication.instance()
    install_input_helper(app)
    want = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(
        theme, Qt.ColorScheme.Unknown)
    try:
        app.styleHints().setColorScheme(want)
    except Exception:
        pass
    dark = theme == "dark" or (theme not in ("light", "dark") and system_is_dark())
    colors = dict(COLORS["dark" if dark else "light"])
    app.setPalette(dark_palette() if dark else light_palette())
    app.setStyleSheet(build_qss(colors))
    return dark, colors
