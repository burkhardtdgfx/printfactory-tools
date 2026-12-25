"""Hauptfenster von ProofView."""
import os
import sys
import tempfile
import threading
import time
import traceback

import numpy as np
import pikepdf
from PIL import Image
from PySide6.QtCore import Qt, QObject, Signal, QSize, QUrl, QItemSelectionModel, QTimer, QEvent
from PySide6.QtGui import (QPalette, QAction, QActionGroup, QColor, QIcon, QKeySequence, QPainter, QPixmap,
                           QDesktopServices, QFont, QPainterPath)
from PySide6.QtWidgets import (QApplication, QMainWindow, QToolBar, QComboBox, QLabel, QStatusBar,
                               QSpinBox, QCheckBox, QDockWidget, QTreeWidget,
                               QTreeWidgetItem, QTextBrowser, QWidget, QVBoxLayout,
                               QHBoxLayout, QPushButton, QFileDialog, QMessageBox,
                               QSplitter, QGridLayout, QProgressBar, QSizePolicy,
                               QToolButton, QMenu)

from . import APP_NAME, __version__
from .dialogs import SettingsDialog
from .geometry import PageGeom, MM_PER_PT
from .icons import make_icon
from .pf_style import apply_app_theme
from .gslocate import find_ghostscript, gs_version
from .preflight import (run_preflight, tac_findings, spot_gamut_findings, sort_findings, CATEGORIES,
                        ERROR, WARN, INFO, OK, LEVEL_ORDER, CAT_TAC)
from .profiles import find_output_profiles, default_monitor_profile, IccInfo
from .render import (GhostscriptRenderer, Proofer, RenderError, tac_overlay,
                     separation_image, PROCESS)
from .report import build_html
from .settings import Settings, app_dir
from .viewer import PageView, pil_to_qimage

LEVEL_COLOR = {ERROR: "#d23040", WARN: "#e0a000", INFO: "#5b84c4", OK: "#2e9e5b"}
ANNOT_MODES = (("all", "alle Anmerkungen"), ("noforms", "ohne Formularfelder"),
               ("none", "keine Anmerkungen"))
ANNOT_STATUS = {"noforms": "Formularfelder ausgeblendet", "none": "Anmerkungen ausgeblendet"}

LEVEL_TXT = {ERROR: "Fehler", WARN: "Warnung", INFO: "Info", OK: "OK"}
INTENT_LABEL = {0: "perzeptiv", 1: "relativ farbmetrisch", 2: "Sättigung", 3: "absolut farbmetrisch"}


def _esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;")


def dot_icon(color, size=12):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


def app_icon():
    """Programmsymbol (Lupe mit Farbraum)."""
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.path.join(here, "icon.png")]
    if getattr(sys, "_MEIPASS", None):
        cands.insert(0, os.path.join(sys._MEIPASS, "proofview", "icon.png"))
    for c in cands:
        if os.path.isfile(c):
            return QIcon(c)
    return QIcon()


def apply_theme(theme):
    """Erscheinungsbild: 'auto' (wie Windows), 'light' oder 'dark' – gemeinsamer Look
    mit dem PMM-Analyzer (pf_style)."""
    return apply_app_theme(theme)


class ElideLabel(QLabel):
    """Statuszeilen-Text, der bei Platzmangel mit „…“ gekürzt wird, statt das Fenster
    zu verbreitern (im Vergleich stehen zwei Statuszeilen nebeneinander)."""

    def __init__(self, *a):
        super().__init__(*a)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)

    def setText(self, t):
        super().setText(t)
        self.setToolTip(t if t else "")

    def minimumSizeHint(self):
        h = super().minimumSizeHint()
        return QSize(40, h.height())

    def paintEvent(self, ev):
        p = QPainter(self)
        r = self.contentsRect()
        txt = self.fontMetrics().elidedText(self.text(), Qt.ElideRight, r.width())
        p.setPen(self.palette().color(QPalette.WindowText))
        p.drawText(r, int(Qt.AlignLeft | Qt.AlignVCenter), txt)


class Bridge(QObject):
    rendered = Signal(int, object, object)          # gen, result, QImage
    display_ready = Signal(int, object)             # gen, QImage
    failed = Signal(int, str)
    preflight_progress = Signal(int, int, int)
    preflight_done = Signal(int, object, object)
    tac_progress = Signal(int, int, int)
    tac_done = Signal(int, object, object)          # gen, {page: Finding}, {page: thumb}
    outline_ready = Signal(int, int, object)        # doc_gen, Seite, Daten


# Boxen/Papierweiß: aktiv im normalen Schaltflächengrau mit dünnem blauen Rand
OUTLINE_CHECKED = ("QToolButton:checked { background: palette(button); border: 1px solid %s; }"
                   "QToolButton:checked:hover { background: palette(midlight); }")

class MainWindow(QMainWindow):
    def __init__(self, host=None):
        """host: Vergleich – diese Instanz ist die rechte Seitenansicht (B) im Fenster von host;
        sie wird nie selbst angezeigt, ihre Ansicht, Werkzeugleisten und der Preflight werden in
        host eingebaut."""
        super().__init__()
        self._host = host                # Vergleich: Fenster, in dem diese Ansicht steckt (B)
        self._peer = None                # Vergleich (nur in A): die zweite Ansicht (B)
        self._active = self              # Vergleich (nur in A): aktive Ansicht
        self.settings = Settings.load()
        if host is None:
            apply_theme(self.settings.theme)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(app_icon())
        self.resize(1400, 900)

        self.gs_path, self.gs_problem = find_ghostscript(self.settings.ghostscript)
        self.renderer = GhostscriptRenderer(self.gs_path, self.settings.spot_mode,
                                            self.settings.black_point_comp,
                                            self.settings.overprint_printer,
                                            self.settings.overprint_cmyk)
        self.annot_mode = "all"          # Anmerkungen: "all", "noforms", "none" (nur Anzeige)
        self.spot_lib_map = {}           # Spotfarbe der Datei -> (Lab, Bibliothek, Name, ähnlich)
        self.spot_lib_display = True     # Werkzeugleiste: Bibliothek (an) / PDF (aus)
        self._load_spot_libs()
        self.proofer = Proofer()
        # Arbeitsordner regelmäßig als benutzt markieren (Aufräumen löscht nur Ordner > 6 h)
        self._alive_timer = QTimer(self)
        self._alive_timer.setInterval(20 * 60 * 1000)
        self._alive_timer.timeout.connect(lambda: self.renderer.keep_alive())
        self._alive_timer.start()
        self.monitor = None
        self._update_monitor()

        self.bridge = Bridge()
        self.bridge.rendered.connect(self._on_rendered)
        self.bridge.display_ready.connect(self._on_display)
        self.bridge.failed.connect(self._on_failed)
        self.bridge.preflight_progress.connect(self._on_pf_progress)
        self.bridge.preflight_done.connect(self._on_pf_done)
        self.bridge.tac_progress.connect(self._on_pf_progress)
        self.bridge.tac_done.connect(self._on_tac_done)
        self.bridge.outline_ready.connect(self._on_outline_ready)

        self.pdf_path = None
        self.image_doc = None            # Bilddateien (imagedoc.ImageDoc) oder None
        self.geoms = []
        self.page = 1
        self.result = None
        self.result_key = None
        self.render_gen = 0
        self._disp_req = 0               # Ansichtswechsel: nur die letzte Anfrage zählt
        self.render_cancel = None
        self.pending_dpi = None
        self.doc_gen = 0
        self.pf_cancel = None
        self.findings = []
        self.summary = {}
        self.tac = {}
        self.thumbs = {}
        self.doc_profiles = []
        self.default_cmyk = {}
        from .settings import work_dir
        self.tmpdir = work_dir("profile")
        if not MainWindow._tmp_cleaned:     # nur einmal je Programmstart (nicht für Seite B)
            MainWindow._tmp_cleaned = True
            self._clean_old_tmp()
        self._render_started = 0
        from .outline import OutlineSource
        self.outlines = OutlineSource(self.gs_path, work_dir("cache"),
                                      resolve=lambda p: self.renderer._display_source(p))
        self.outline_data = {}          # Seite -> fertige Umrissdaten
        self._outline_busy = set()
        self.outline_gen = 0

        self._build_ui()
        self._theme_busy = False
        try:      # „Automatisch“: Wechsel des Windows-Designs sofort übernehmen
            QApplication.instance().styleHints().colorSchemeChanged.connect(self._on_system_scheme)
        except Exception:
            pass
        self._load_profiles()
        self._update_actions()

        if not self.gs_path and host is None:
            self._gs_missing()

    # =====================================================================
    # Oberfläche
    # =====================================================================
    def _build_ui(self):
        self.view = PageView()
        self.view.needs_dpi.connect(self._on_needs_dpi)
        self.view.mouse_moved.connect(self._on_mouse)
        self.view.mouse_left.connect(self._on_mouse_left)
        self.view.file_dropped.connect(self.open_file)
        self.view.files_dropped.connect(self.open_paths)
        self.view.zoom_changed.connect(self._on_zoom)
        self.view.zoom_changed.connect(lambda *_: self._link_schedule())
        self.view.horizontalScrollBar().valueChanged.connect(lambda *_: self._link_schedule())
        self.view.verticalScrollBar().valueChanged.connect(lambda *_: self._link_schedule())
        self.view.clicked.connect(self._on_view_clicked)
        self.view.measured.connect(self._on_ruler)
        self.view.right_clicked.connect(self._on_right_click)
        self.view.page_step.connect(self._page_step)
        self.view.words_provider = self._page_words
        self.view.text_menu.connect(self._text_menu)
        if self._host is None:
            QApplication.instance().installEventFilter(self)
        self._last_click = None
        self._pin = None                 # fixierter Messpunkt (Szenenkoordinate) oder None
        from .link import PaneBus
        self.link = PaneBus(self)        # Vergleich: Nachrichten an die andere Ansicht
        self.link.message.connect(self._on_link_msg)
        self._link_on = False
        self._link_applying = False
        self._remote_cur = None
        self._link_timer = QTimer(self)
        self._link_timer.setSingleShot(True)
        self._link_timer.setInterval(40)
        self._link_timer.timeout.connect(self._link_send_view)
        # Mitte: Splitter mit der Seitenansicht (im Vergleich: A | B), jede mit Kopfzeile
        self.pane_box = self._make_pane_box(self.view)
        if self._host is None:
            self.split = QSplitter(Qt.Horizontal)
            self.split.setChildrenCollapsible(False)
            self.split.addWidget(self.pane_box)
            self.setCentralWidget(self.split)
        self.view.viewport().installEventFilter(self)

        tb = QToolBar("Werkzeuge")
        tb.setMovable(False)
        tb.setIconSize(QSize(16, 16))
        self.addToolBar(tb)

        # „Datei“: Öffnen, zuletzt geöffnet, Übergabe an PrintFactory
        a_open = QAction("Öffnen …", self)
        a_open.setShortcut(QKeySequence.Open)
        a_open.triggered.connect(self.open_dialog)
        self.addAction(a_open)              # Strg+O auch ohne Menü
        self.recent_menu = QMenu("Zuletzt geöffnet", self)
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        self.a_pf_layout = QAction("In PrintFactory Layout öffnen", self)
        self.a_pf_layout.setToolTip("Die geöffnete PDF in PrintFactory Layout öffnen")
        self.a_pf_layout.triggered.connect(lambda: self.open_in_printfactory("layout"))
        self.a_pf_editor = QAction("In PrintFactory Editor öffnen", self)
        self.a_pf_editor.setToolTip("Die geöffnete PDF in PrintFactory Editor öffnen")
        self.a_pf_editor.triggered.connect(lambda: self.open_in_printfactory("editor"))
        self.file_menu = QMenu(self)
        self.file_menu.addAction(a_open)
        self.file_menu.addMenu(self.recent_menu)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.a_pf_layout)
        self.file_menu.addAction(self.a_pf_editor)
        self.file_menu.addSeparator()
        self.file_menu.addAction("Vergleich: diese Datei rechts",
                                 lambda: self._win().start_compare(True))
        self.file_menu.addAction("Vergleich: andere Datei rechts …",
                                 lambda: self._win().start_compare(False))
        self.file_menu.addSeparator()
        self._copy_page_menu = self.file_menu.addAction("Text der Seite kopieren",
                                                        lambda: self.copy_page_text())
        self._copy_page_menu.setShortcut(QKeySequence("Ctrl+Shift+C"))
        self._copy_page_menu.setShortcutContext(Qt.WidgetShortcut)    # nur Anzeige im Menü
        self.file_menu.setToolTipsVisible(True)
        self.file_menu.aboutToShow.connect(self._update_pf_actions)
        self.file_btn = QToolButton()
        self.file_btn.setText("Datei")
        self.file_btn.setToolTip("Öffnen (Strg+O), zuletzt geöffnete Dateien, in PrintFactory "
                                 "öffnen, Einstellungen (Strg+,)")
        self.file_btn.setMenu(self.file_menu)
        self.file_btn.setPopupMode(QToolButton.InstantPopup)
        tb.addWidget(self.file_btn)
        self._icon_actions = []
        # Einstellungen nur noch im Menü „Datei“ (Strg+,); „?“ steht ganz rechts
        a_set = QAction("Einstellungen …", self)
        a_set.setShortcut(QKeySequence("Ctrl+,"))
        a_set.triggered.connect(self.open_settings)
        self.addAction(a_set)
        self.file_menu.addSeparator()
        self.file_menu.addAction(a_set)
        self.a_about = QAction("?", self)
        self.a_about.setToolTip("Info und Bedienung (F1)")
        self.a_about.setShortcut(QKeySequence(Qt.Key_F1))
        self.a_about.triggered.connect(self.about)
        self.addAction(self.a_about)
        tb.addSeparator()

        self.a_prev = QAction("◀", self)
        self.a_prev.setShortcut(QKeySequence(Qt.Key_PageUp))
        self.a_prev.setToolTip("Vorherige Seite (Bild ↑)")
        self.a_prev.triggered.connect(lambda: self.goto_page(self.page - 1))
        tb.addAction(self.a_prev)
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.setFixedWidth(54)
        # Pfeiltasten ausblenden (Seitenwechsel über ◀ ▶ und Bild↑/↓); NoButtons würde mit
        # dem Stylesheet das Textfeld auf 1 Pixel zusammenschieben
        self.page_spin.setStyleSheet(
            "QSpinBox { padding: 3px 2px; }"
            "QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }"
            "QSpinBox::up-arrow, QSpinBox::down-arrow { image: none; width: 0; height: 0; }")
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.page_spin.valueChanged.connect(self.goto_page)
        tb.addWidget(self.page_spin)
        self.page_lbl = QLabel(" / 0 ")
        tb.addWidget(self.page_lbl)
        self.a_next = QAction("▶", self)
        self.a_next.setShortcut(QKeySequence(Qt.Key_PageDown))
        self.a_next.setToolTip("Nächste Seite (Bild ↓)")
        self.a_next.triggered.connect(lambda: self.goto_page(self.page + 1))
        tb.addAction(self.a_next)
        tb.addSeparator()

        a_fit = QAction("Einpassen", self)
        a_fit.setToolTip("Seite einpassen (Strg+0)")
        a_fit.setShortcut(QKeySequence("Ctrl+0"))
        a_fit.triggered.connect(self.view.fit)
        tb.addAction(a_fit)
        self._icon_actions.append((a_fit, "fit"))
        a_100 = QAction("100 %", self)
        a_100.setToolTip("Originalgröße (Strg+1)")
        a_100.setShortcut(QKeySequence("Ctrl+1"))
        a_100.triggered.connect(self._zoom_100)
        self.addAction(a_100)              # nur Tastenkürzel; Klick auf die Prozentzahl wirkt gleich
        tb.addSeparator()
        a_out = self.a_zoom_out = QAction("−", self)
        a_out.setToolTip("Verkleinern (Strg+−)")
        self._win_shortcut(QKeySequence.ZoomOut, lambda: self.view.zoom_by(0.8))
        a_out.triggered.connect(lambda: self.view.zoom_by(0.8))
        tb.addAction(a_out)
        self.zoom_lbl = QToolButton()
        self.zoom_lbl.setText(" 100 % ")
        self.zoom_lbl.setToolTip("Zoom – Klick: Originalgröße 100 % (Strg+1)")
        self.zoom_lbl.setProperty("flat", True)
        self.zoom_lbl.setMinimumWidth(62)
        self.zoom_lbl.clicked.connect(self._zoom_100)
        self.a_zoom_lbl = tb.addWidget(self.zoom_lbl)
        a_in = self.a_zoom_in = QAction("+", self)
        a_in.setToolTip("Vergrößern (Strg++)")
        self._win_shortcut(QKeySequence.ZoomIn, lambda: self.view.zoom_by(1.25))
        self._win_shortcut(QKeySequence("Ctrl+="), lambda: self.view.zoom_by(1.25))
        a_in.triggered.connect(lambda: self.view.zoom_by(1.25))
        tb.addAction(a_in)
        self.a_zoom_tool = QAction("Lupe", self)
        self.a_zoom_tool.setCheckable(True)
        self.a_zoom_tool.setShortcut(QKeySequence("Z"))
        self.a_zoom_tool.setToolTip("Lupe (Z): Rahmen aufziehen zum Zoomen, Klick vergrößert, "
                                    "Alt+Klick verkleinert, Esc beendet.\n"
                                    "Ohne Werkzeug: Strg + Rahmen ziehen.")
        self.a_zoom_tool.toggled.connect(self._on_zoom_tool)
        tb.addAction(self.a_zoom_tool)
        self._icon_actions.append((self.a_zoom_tool, "lupe"))
        # Text markieren und kopieren (wie in PageView)
        self.a_text = QAction("T", self)
        self.a_text.setCheckable(True)
        self.a_text.setShortcut(QKeySequence(Qt.Key_T))
        self.a_text.setToolTip("Text markieren (T): Ziehen markiert, Doppelklick = Wort, "
                               "Dreifachklick = Zeile, Strg+A = ganze Seite, Strg+C kopiert.\n"
                               "Rechtsklick = Menü. Esc hebt die Markierung auf bzw. beendet "
                               "den Textmodus.")
        self.a_text.toggled.connect(self._on_text_tool)
        tb.addAction(self.a_text)
        f = self.a_text.font()
        f.setBold(True)
        self.a_text.setFont(f)
        a_copy = QAction("Kopieren", self)
        a_copy.setShortcut(QKeySequence.Copy)
        a_copy.triggered.connect(self.copy_text)
        self.addAction(a_copy)
        a_selall = QAction(self)
        a_selall.setShortcut(QKeySequence.SelectAll)
        a_selall.triggered.connect(self._select_all_text)
        self.addAction(a_selall)
        self.a_copy_page = QAction("Text der Seite kopieren", self)
        self.a_copy_page.setShortcut(QKeySequence("Ctrl+Shift+C"))
        self.a_copy_page.triggered.connect(self.copy_page_text)
        self.addAction(self.a_copy_page)
        a_esc = QAction(self)
        a_esc.setShortcut(QKeySequence(Qt.Key_Escape))
        a_esc.triggered.connect(self._on_escape)
        self.addAction(a_esc)
        tb.addSeparator()
        a_rl = self.a_rot_l = QAction("−90°", self)
        self._win_shortcut(QKeySequence("Ctrl+L"), lambda: self.rotate_view(-90))
        a_rl.setToolTip("Ansicht 90° gegen den Uhrzeigersinn drehen (Strg+L) – nur die Anzeige, "
                        "die Datei bleibt unverändert")
        a_rl.triggered.connect(lambda: self.rotate_view(-90))
        tb.addAction(a_rl)
        a_rr = self.a_rot_r = QAction("+90°", self)
        self._win_shortcut(QKeySequence("Ctrl+R"), lambda: self.rotate_view(90))
        a_rr.setToolTip("Ansicht 90° im Uhrzeigersinn drehen (Strg+R) – nur die Anzeige, "
                        "die Datei bleibt unverändert")
        a_rr.triggered.connect(lambda: self.rotate_view(90))
        tb.addAction(a_rr)
        # Vergleich in diesem Fenster (zwei Seitenansichten, eine Werkzeugleiste)
        self.cmp_btn = QToolButton()
        self.cmp_btn.setCheckable(True)
        self.cmp_btn.setToolTip(
            "Vergleich: zwei Seitenansichten nebeneinander – rechts dieselbe Datei (z. B. mit\n"
            "anderem Profil) oder eine andere Datei. Klick in eine Seite macht sie aktiv: die\n"
            "Werkzeugleiste gilt dann für diese Seite. Esc beendet den Vergleich.\n"
            "Pfeil: andere Datei rechts.")
        self.cmp_btn.setPopupMode(QToolButton.MenuButtonPopup)
        cmp_menu = QMenu(self)
        cmp_menu.addAction("Diese Datei rechts", lambda: self._win().start_compare(True))
        cmp_menu.addAction("Andere Datei rechts …", lambda: self._win().start_compare(False))
        cmp_menu.addSeparator()
        cmp_menu.addAction("Vergleich beenden", lambda: self._win().stop_compare())
        self.cmp_btn.setMenu(cmp_menu)
        self.cmp_btn.clicked.connect(self._on_cmp_btn)
        # Synchron (nur im Vergleich): Zoom, Ausschnitt, Seite, Drehung, Messpunkt
        self.link_btn = QToolButton()
        self.link_btn.setCheckable(True)
        self.link_btn.setToolTip(
            "Synchron (im Vergleich): Zoom, Ausschnitt, Seite, Drehung, Mauszeiger und Messpunkt "
            "beider Seiten abgleichen.\nPfeil: Ansichtsmodus mitkoppeln.")
        self.link_btn.setPopupMode(QToolButton.MenuButtonPopup)
        link_menu = QMenu(self)
        self.a_link_mode = link_menu.addAction("Ansichtsmodus mitkoppeln (Softproof, Auszug …)")
        self.a_link_mode.setCheckable(True)
        self.a_link_mode.setChecked(self.settings.link_mode)
        self.a_link_mode.toggled.connect(self._on_link_mode)
        self.link_btn.setMenu(link_menu)
        self.link_btn.toggled.connect(self._on_link_toggled)
        self.link_btn.setEnabled(False)
        self._icon_buttons_tb1 = [(self.cmp_btn, "compare"), (self.link_btn, "link")]
        tb.addWidget(self.cmp_btn)
        tb.addWidget(self.link_btn)
        tb.addSeparator()

        self.tb1 = tb
        tb = QToolBar("Farbe und Ansicht")
        tb.setObjectName("tb_farbe")
        tb.setMovable(False)
        tb.setIconSize(QSize(16, 16))
        self.addToolBar(tb)
        self.tb2 = tb
        self._tb_wrapped = False
        lbl = QLabel("Profil:")
        lbl.setContentsMargins(2, 0, 4, 0)
        self.a_lbl_profile = tb.addWidget(lbl)
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumContentsLength(28)
        self.profile_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        self.profile_combo.currentIndexChanged.connect(self._update_profile_tooltip)
        tb.addWidget(self.profile_combo)
        tb.addSeparator()

        lbl = QLabel("Ansicht:")
        lbl.setContentsMargins(2, 0, 4, 0)
        self.a_lbl_mode = tb.addWidget(lbl)
        self.mode_combo = QComboBox()
        self.mode_combo.setMinimumContentsLength(12)
        self.mode_combo.currentIndexChanged.connect(self._on_mode)
        tb.addWidget(self.mode_combo)
        self.size_btn = QToolButton()          # Bilder: Ausgabegröße (nur bei Bilddateien sichtbar)
        self.size_btn.clicked.connect(self.set_image_size)
        self.a_size = tb.addWidget(self.size_btn)
        self.a_size.setVisible(False)
        self.boxes_cb = QToolButton()
        self.boxes_cb.setCheckable(True)
        self._icon_buttons = [(self.boxes_cb, "frame")]
        self.boxes_cb.setChecked(self.settings.show_boxes)
        self.boxes_cb.setToolTip("Endformat (grün), Beschnitt (blau), MediaBox (grau)")
        self.boxes_cb.toggled.connect(self._on_boxes)
        tb.addWidget(self.boxes_cb)
        self.paper_btn = QToolButton()
        self.paper_btn.setCheckable(True)
        self.paper_btn.setChecked(self.settings.simulate_paper)
        self.paper_btn.setToolTip("Papierweiß simulieren – Papierton und Tiefe des Druckschwarz "
                                  "(absolut farbmetrisch)")
        self.paper_btn.toggled.connect(self._on_paper)
        self._icon_buttons.append((self.paper_btn, "paper"))
        tb.addWidget(self.paper_btn)
        # Medium: weiß / farbig / transparent (nur Darstellung im Softproof)
        self.medium_btn = QToolButton()
        self.medium_btn.setCheckable(True)
        self.medium_btn.setPopupMode(QToolButton.InstantPopup)
        mm = QMenu(self.medium_btn)
        self._medium_actions = {}
        grp = QActionGroup(self)
        for key, text in (("white", "Weiß (Papierweiß des Profils)"),
                          ("color", "Farbiges Medium"),
                          ("transparent", "Transparent (Klarfolie)")):
            act = mm.addAction(text)
            act.setCheckable(True)
            grp.addAction(act)
            act.triggered.connect(lambda _=False, k=key: self._set_medium(k))
            self._medium_actions[key] = act
        mm.addSeparator()
        mm.addAction("Farbe des Mediums wählen …", self._pick_medium_color)
        self.medium_btn.setMenu(mm)
        self._icon_buttons.append((self.medium_btn, "medium"))
        tb.addWidget(self.medium_btn)
        self._sync_medium_btn()
        self.op_btn = QToolButton()
        self.op_btn.setCheckable(True)
        self.op_btn.toggled.connect(self._on_overprint)
        self._icon_buttons.append((self.op_btn, "overprint"))
        tb.addWidget(self.op_btn)
        self.a_spotlib = QToolButton()
        self.a_spotlib.setCheckable(True)
        self.a_spotlib.setChecked(True)
        self.a_spotlib.toggled.connect(self._toggle_spotlib)
        self._icon_buttons.append((self.a_spotlib, "fan"))
        tb.addWidget(self.a_spotlib)
        self._icon_buttons += self._icon_buttons_tb1
        self._outline_buttons = (self.boxes_cb, self.paper_btn, self.medium_btn, self.op_btn,
                                 self.a_spotlib,
                                 self.link_btn, self.cmp_btn)
        spacer = QWidget()                  # schiebt „?“ an den rechten Fensterrand
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        spacer.setMinimumWidth(8)
        tb.addWidget(spacer)
        tb.addAction(self.a_about)
        self._mark_compact(tb.widgetForAction(self.a_about))
        self._outline_legend_text = (
            " <span style='color:#e6007e'>■</span> Schnitt/Stanze "
            "<span style='color:#00b4c8'>■</span> Weiß/Lack "
            "<span style='color:#ff8c00'>■</span> Spotfarbe "
            "<span style='color:#ff2020'>■</span> doppelt ")
        self.outline_legend = QLabel(self._outline_legend_text)
        self.outline_legend.setToolTip(
            "Umrissansicht:\n"
            "magenta = Kontur in Schneide-/Stanz-/Rill-Spotfarbe (CutContour, Stanze, Thru-cut …)\n"
            "türkis = Weiß und Lack (White, Weiß, Varnish, Lack, Gloss, Primer …)\n"
            "orange = andere Pfade in Spotfarbe\n"
            "rot = übereinanderliegende Konturen gleicher Spotfarbe (doppeltes Schneiden)\n"
            "Bilder = Rahmen mit Kreuz")
        # Legende in der Statusleiste (hält die Werkzeugleiste schmal)
        self.statusBar().addPermanentWidget(self.outline_legend)
        self.outline_legend.setVisible(False)

        # Preflight ein-/ausklappen: nur noch über ▸/◂ am Panel und F9
        self.a_panel = QAction("Preflight", self)
        self.a_panel.setCheckable(True)
        self.a_panel.setShortcut(QKeySequence(Qt.Key_F9))
        a_annot = QAction(self)
        a_annot.setShortcut(QKeySequence("A"))
        a_annot.triggered.connect(self.cycle_annot_mode)
        self.addAction(a_annot)
        self.a_panel.toggled.connect(self._set_panel_visible)
        self.addAction(self.a_panel)
        self.theme_actions = []          # Erscheinungsbild nur noch unter Einstellungen
        self._rebuild_modes([])
        self._finish_toolbar()

        # ---- Preflight-Dock ----------------------------------------------
        dock = QDockWidget("Preflight", self)
        dock.setObjectName("preflight")
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        self.pf_status = QLabel("Keine Datei geöffnet")
        f = self.pf_status.font()
        f.setBold(True)
        self.pf_status.setFont(f)
        self.pf_status.setWordWrap(True)
        lay.addWidget(self.pf_status)
        self.pf_progress = QProgressBar()
        self.pf_progress.setMaximumHeight(8)
        self.pf_progress.setTextVisible(False)
        self.pf_progress.hide()
        lay.addWidget(self.pf_progress)
        self.only_problems = QCheckBox("Nur Fehler und Warnungen")
        self.only_problems.toggled.connect(self._fill_tree)
        lay.addWidget(self.only_problems)
        split = QSplitter(Qt.Vertical)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self._style_selection(self.tree)
        self.tree.currentItemChanged.connect(self._on_finding)
        split.addWidget(self.tree)
        self.detail = QTextBrowser()
        self.detail.setOpenLinks(False)
        self.detail.anchorClicked.connect(self._on_detail_link)
        split.addWidget(self.detail)
        split.setSizes([380, 300])
        lay.addWidget(split, 1)
        row = QHBoxLayout()
        self.btn_report = QPushButton("Bericht speichern …")
        self.btn_report.clicked.connect(self.save_report)
        self.btn_recheck = QPushButton("Neu prüfen")
        self.btn_recheck.clicked.connect(self.start_preflight)
        row.addWidget(self.btn_report)
        row.addWidget(self.btn_recheck)
        lay.addLayout(row)
        dock.setWidget(w)
        dock.setMinimumWidth(330)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self.pf_dock = dock
        title = QWidget()
        tl = QHBoxLayout(title)
        tl.setContentsMargins(6, 3, 3, 3)
        tlab = QLabel("Preflight")
        tl.addWidget(tlab)
        tl.addStretch()
        collapse = QToolButton()
        collapse.setText("▸")
        collapse.setAutoRaise(True)
        collapse.setToolTip("Preflight und Messwerte nach rechts einklappen (F9)")
        collapse.clicked.connect(lambda: self.a_panel.setChecked(False))
        tl.addWidget(collapse)
        dock.setTitleBarWidget(title)

        # ---- Densitometer-Dock -------------------------------------------
        ddock = QDockWidget("Messwerte", self)
        ddock.setObjectName("densitometer")
        ddock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        dw = QWidget()
        self.dens_grid = QGridLayout(dw)
        self.dens_grid.setContentsMargins(8, 6, 8, 6)
        self.dens_grid.setVerticalSpacing(2)
        self.dens_grid.setRowStretch(99, 1)
        self.dens_grid.setColumnStretch(0, 1)
        self.dens_grid.setColumnStretch(1, 0)
        from PySide6.QtWidgets import QScrollArea, QFrame
        dscroll = QScrollArea()
        dscroll.setWidgetResizable(True)
        dscroll.setFrameShape(QFrame.NoFrame)
        dscroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        dscroll.setWidget(dw)
        ddock.setWidget(dscroll)
        self.addDockWidget(Qt.RightDockWidgetArea, ddock)
        self.dens_dock = ddock
        # schmale Leiste am rechten Rand zum Wieder-Ausklappen
        self.side_bar = QToolBar("Preflight einblenden")
        self.side_bar.setObjectName("side_bar")
        self.side_bar.setMovable(False)
        self.side_bar.setOrientation(Qt.Vertical)
        a_open_panel = QAction("◂", self)
        a_open_panel.setToolTip("Preflight und Messwerte ausklappen (F9)")
        a_open_panel.triggered.connect(lambda: self.a_panel.setChecked(True))
        self.side_bar.addAction(a_open_panel)
        self.addToolBar(Qt.RightToolBarArea, self.side_bar)
        self.resizeDocks([self.pf_dock, self.dens_dock], [520, 330], Qt.Vertical)
        self.a_panel.setChecked(self.settings.panel_visible)
        self._set_panel_visible(self.settings.panel_visible)
        self._dens_labels = []
        self._show_density(None)

        self.status_lbl = ElideLabel()
        self.statusBar().addWidget(self.status_lbl, 1)
        self.pos_lbl = QLabel()
        self.statusBar().addPermanentWidget(self.pos_lbl)

    def panel_visible(self):
        return self.a_panel.isChecked()

    def _set_panel_visible(self, on):
        win = self._win()
        if win._peer is not None and (self is win or self is win._peer):
            win._apply_compare_panels(self, on)
            return
        if self._host is not None:          # rechte Ansicht im Aufbau: Docks bleiben verborgen
            return
        self.pf_dock.setVisible(on)
        self.dens_dock.setVisible(on)
        self.side_bar.setVisible(not on)
        if self.settings.panel_visible != on:
            self.settings.panel_visible = on
            self.settings.save()

    def _finish_toolbar(self):
        """Symbole setzen und schmale Schaltflächen markieren (Platz in der Werkzeugleiste)."""
        for a in (self.a_prev, self.a_next):
            self._mark_compact(self.tb1.widgetForAction(a))
        for act in self.tb1.actions():
            if act.text() in ("−", "+", "−90°", "+90°", "?", "T"):
                self._mark_compact(self.tb1.widgetForAction(act))
        for act, _ in self._icon_actions:
            self._mark_compact(self.tb1.widgetForAction(act))
        for btn, _ in self._icon_buttons:
            self._mark_compact(btn)
        self._refresh_icons()
        self._sync_overprint_btn()

    @staticmethod
    def _mark_compact(w):
        if w is not None:
            w.setProperty("compact", True)

    def _refresh_icons(self):
        """Symbole in der Textfarbe des aktuellen Designs neu zeichnen."""
        pal = QApplication.palette()
        dark = pal.color(QPalette.Window).lightness() < 128
        col = "#dfe1e5" if dark else "#1f2328"
        for act, name in self._icon_actions:
            act.setIcon(make_icon(name, col))
            w = self.tb1.widgetForAction(act)
            if isinstance(w, QToolButton):
                w.setToolButtonStyle(Qt.ToolButtonIconOnly)
        for btn, name in self._icon_buttons:
            if btn in getattr(self, "_outline_buttons", ()):
                # Symbol auch aktiv in Textfarbe (Hintergrund bleibt grau), Rand in Akzentblau
                btn.setIcon(make_icon(name, col, on_color=col))
                btn.setStyleSheet(OUTLINE_CHECKED % ("#3f7ad6" if dark else "#2b6cd4"))
            else:
                btn.setIcon(make_icon(name, col))
            btn.setIconSize(QSize(18, 18))
            btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.tb1.setIconSize(QSize(18, 18))

    def _update_toolbar_wrap(self):
        """Zweite Werkzeugleiste in eine eigene Zeile, wenn das Fenster zu schmal ist."""
        win = self._win()
        need = self.tb1.sizeHint().width() + self.tb2.sizeHint().width() + 16
        wrap = win.width() < need
        if wrap and not self._tb_wrapped:
            win.insertToolBarBreak(self.tb2)
        elif not wrap and self._tb_wrapped:
            win.removeToolBarBreak(self.tb2)
        self._tb_wrapped = wrap

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_toolbar_wrap()
        if self._peer is not None:
            self._peer._update_toolbar_wrap()

    def showEvent(self, e):
        super().showEvent(e)
        self._update_toolbar_wrap()

    def _on_system_scheme(self, *_):
        if self.settings.theme == "auto" and not self._theme_busy:
            self.set_theme("auto")

    def set_theme(self, theme):
        self._theme_busy = True
        try:
            apply_theme(theme)
        finally:
            self._theme_busy = False
        if self.settings.theme != theme:
            self.settings.theme = theme
            self.settings.save()
        for a in self.theme_actions:
            a.setChecked(a.data() == theme)
        self._style_selection(self.tree)
        self._refresh_icons()
        if self._peer is not None:
            self._peer._style_selection(self._peer.tree)
            self._peer._refresh_icons()
            self._peer._update_pane_header()
        self._update_pane_header()

    @staticmethod
    def _style_selection(widget):
        """Auswahl deutlich sichtbar – auch wenn die Liste nicht den Fokus hat
        (z. B. nach einem Klick ins Dokument) und im dunklen Windows-Design."""
        pal = QPalette(QApplication.palette())     # immer vom aktuellen Erscheinungsbild ausgehen
        dark = pal.color(QPalette.Base).lightness() < 128
        hl = QColor("#3f7ad6") if dark else QColor("#2b6cd4")
        for group in (QPalette.Active, QPalette.Inactive):
            pal.setColor(group, QPalette.Highlight, hl)
            pal.setColor(group, QPalette.HighlightedText, QColor("#ffffff"))
        widget.setPalette(pal)

    def _rebuild_modes(self, seps):
        cur = self.mode_combo.currentData()
        self.mode_combo.blockSignals(True)
        self.mode_combo.clear()
        self.mode_combo.addItem("Softproof", "proof")
        self.mode_combo.addItem("Umrisse", "outline")
        self.mode_combo.addItem("Umrisse + Softproof", "outline_proof")
        self.mode_combo.addItem("Farbauftrag (TAC)", "tac")
        self.mode_combo.addItem("Außerhalb Farbraum", "gamut")
        self.mode_combo.setItemData(self.mode_combo.count() - 1,
                                    "Stellen, die mit dem gewählten Profil nicht erreichbar sind:\n"
                                    "gelb = ΔE00 3–6, rot = über 6", Qt.ToolTipRole)
        for name in seps:
            label = {"Cyan": "Auszug Cyan", "Magenta": "Auszug Magenta",
                     "Yellow": "Auszug Gelb", "Black": "Auszug Schwarz"}.get(name, f"Auszug {name}")
            self.mode_combo.addItem(label, "sep:" + name)
        if any(n not in PROCESS for n in seps):
            self.mode_combo.addItem("Auszug Spotfarben", "spots")
            self.mode_combo.setItemData(self.mode_combo.count() - 1,
                                        "Alle Spotfarben der Seite gemeinsam auf dem grauen Motiv",
                                        Qt.ToolTipRole)
        i = self.mode_combo.findData(cur)
        self.mode_combo.setCurrentIndex(max(i, 0))
        self.mode_combo.blockSignals(False)

    # =====================================================================
    # Profile
    # =====================================================================
    def _update_monitor(self):
        if self.settings.monitor_profile and os.path.isfile(self.settings.monitor_profile):
            self.monitor = self.settings.monitor_profile
        else:
            self.monitor = default_monitor_profile()

    def _load_profiles(self):
        self.profiles = find_output_profiles(self.settings.profile_folders)
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        doc = list(self.doc_profiles)
        for p in doc + list(self.profiles):
            self.profile_combo.addItem(p.label, p.path)
            # Pfad nur bei Profilen von der Festplatte (eingebettete liegen nur temporär vor)
            tip = p.label + ("\n(in der PDF eingebettet)" if p in doc else f"\n{p.path}")
            self.profile_combo.setItemData(self.profile_combo.count() - 1, tip, Qt.ToolTipRole)
        if self.profile_combo.count() == 0:
            self.profile_combo.addItem("Keine CMYK-Profile gefunden – siehe Einstellungen", "")
        i = self.profile_combo.findData(self.settings.last_profile)
        self.profile_combo.setCurrentIndex(max(i, 0))
        self.profile_combo.blockSignals(False)
        self._update_profile_tooltip()
        if hasattr(self, "op_btn"):
            self._sync_overprint_btn()

    def _update_profile_tooltip(self, _i=None):
        """Kompletter Profilname (und Pfad) als Tooltip – das Feld schneidet lange Namen ab."""
        tip = self.profile_combo.itemData(self.profile_combo.currentIndex(), Qt.ToolTipRole)
        self.profile_combo.setToolTip(tip or self.profile_combo.currentText())

    def current_profile(self):
        return self.profile_combo.currentData() or ""

    def _on_profile_changed(self, _i):
        self._sync_overprint_btn()
        if hasattr(self, "pane_hdr"):
            self._update_pane_header()
        p = self.current_profile()
        if p and p not in {dp.path for dp in self.doc_profiles}:
            self.settings.last_profile = p
            self.settings.save()
        self.result = None
        self.request_render()
        if self.findings:
            self._apply_profile_levels()
            self._fill_tree()
            self.start_tac()

    # =====================================================================
    # Datei
    # =====================================================================
    def open_dialog(self):
        cur = self.source_path()
        start = os.path.dirname(cur) if cur else ""
        ps, _ = QFileDialog.getOpenFileNames(
            self, "PDF oder Bilder öffnen", start,
            "PDF und Bilder (*.pdf *.jpg *.jpeg *.png *.tif *.tiff);;PDF-Dateien (*.pdf);;"
            "Bilder (*.jpg *.jpeg *.png *.tif *.tiff)")
        if ps:
            self.open_paths(ps)

    def open_paths(self, paths):
        """Mehrere Dateien: Bilder gemeinsam (blätterbar wie Seiten), sonst die erste PDF."""
        from .imagedoc import is_image
        imgs = [p for p in paths if is_image(p)]
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if pdfs and (not imgs or paths[0] in pdfs):
            self.open_file(pdfs[0])
        elif imgs:
            self.open_images(imgs)

    def source_path(self, page=None):
        """Originaldatei: bei Bildern das Bild der (aktuellen) Seite, sonst die PDF."""
        doc = getattr(self, "image_doc", None)
        if doc is not None and doc.entries:
            i = max(0, min(len(doc.entries), page or self.page or 1) - 1)
            return doc.entries[i].path
        return self.pdf_path

    def open_images(self, paths, page=1):
        """JPG/PNG/TIFF öffnen: als PDF-Hülle (eine Seite je Bild) in der Ausgabegröße."""
        from .imagedoc import ImageDoc
        from .settings import work_dir
        paths = [os.path.abspath(p) for p in paths]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            doc = ImageDoc(paths, self.settings.image_ppi, work_dir("images"))
            pdf = doc.pdf_for_sizes() if doc.entries else None
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Die Bilder konnten nicht geöffnet werden:\n{e}")
            return
        QApplication.restoreOverrideCursor()
        if doc.errors:
            QMessageBox.warning(self, APP_NAME, "Nicht lesbar:\n" + "\n".join(
                f"{os.path.basename(p)}: {msg}" for p, msg in doc.errors[:10]))
        if pdf:
            self.open_file(pdf, _img=doc, _page=page)

    def set_image_size(self):
        """Ausgabegröße des aktuellen Bildes ändern (Dialog)."""
        doc = self.image_doc
        if doc is None:
            return
        from .dialogs import ImageSizeDialog
        e = doc.entries[self.page - 1]
        dlg = ImageSizeDialog(e, len(doc.entries), self)
        if not dlg.exec():
            return
        ppi = dlg.result_ppi()
        targets = doc.entries if dlg.all.isChecked() else [e]
        if all(abs(t.ppi - ppi) < 1e-6 for t in targets):
            return
        for t in targets:
            t.ppi = ppi
        page = self.page
        try:
            pdf = doc.pdf_for_sizes()
        except Exception as ex:
            QMessageBox.warning(self, APP_NAME, f"Die Ausgabegröße konnte nicht gesetzt werden:\n{ex}")
            return
        self.open_file(pdf, _img=doc, _page=page)

    def _update_size_btn(self):
        doc = getattr(self, "image_doc", None)
        if not hasattr(self, "a_size"):
            return
        self.a_size.setVisible(doc is not None)
        if doc is not None and 1 <= self.page <= len(doc.entries):
            e = doc.entries[self.page - 1]
            self.size_btn.setText(e.label())
            self.size_btn.setToolTip(
                f"{e.name}: {e.w} × {e.h} px – Ausgabegröße {e.label()}.\nKlick: Größe bzw. "
                "Auflösung ändern (Preflight prüft die effektive Auflösung).")

    RECENT_MAX = 10

    # ---------------------------------------------------------------------
    # Übergabe an PrintFactory (wie in PageView)
    # ---------------------------------------------------------------------
    def _pf_exe(self, which):
        from .pflink import find_printfactory
        custom = self.settings.pf_layout_exe if which == "layout" else self.settings.pf_editor_exe
        return find_printfactory(which, custom)

    def _update_pf_actions(self):
        for which, act in (("layout", self.a_pf_layout), ("editor", self.a_pf_editor)):
            exe = self._pf_exe(which)
            act.setEnabled(bool(exe) and bool(self.pdf_path))
            if not exe:
                act.setToolTip("Nicht gefunden – Pfad unter Einstellungen → System eintragen")
            elif not self.pdf_path:
                act.setToolTip("Zuerst eine PDF öffnen")
            else:
                act.setToolTip(f"Die geöffnete PDF mit {exe} öffnen")

    def open_in_printfactory(self, which):
        """Die geöffnete PDF (Originaldatei) an PrintFactory Layout / Editor übergeben."""
        from .pflink import PF_NAMES, shell_open_with
        from PySide6.QtCore import QProcess
        if not self.pdf_path:
            return
        name = PF_NAMES[which]
        exe = self._pf_exe(which)
        if not exe:
            QMessageBox.information(self, APP_NAME, f"{name} wurde nicht gefunden.\n"
                                    "Pfad unter Einstellungen → System eintragen.")
            return
        path = self.pdf_path
        if self.image_doc is not None:
            path = self.source_path()              # Bild der aktuellen Seite (Original)
        elif which == "editor" and len(self.geoms) > 1:
            from .dialogs import EditorPagesDialog
            dlg = EditorPagesDialog(len(self.geoms), self.page or 1, self)
            if not dlg.exec() or not dlg.pages:
                return
            if len(dlg.pages) < len(self.geoms):
                try:
                    path = self._pages_copy(dlg.pages)
                except Exception as e:
                    QMessageBox.warning(self, APP_NAME,
                                        f"Die Seitenauswahl konnte nicht erstellt werden:\n{e}")
                    return
        # Editor lädt Dateien nur über die Windows-Dateiverknüpfung („Öffnen mit“)
        ok = which == "editor" and shell_open_with(exe, path)
        if not ok:
            ok = QProcess.startDetached(exe, [path], os.path.dirname(exe))
            if isinstance(ok, tuple):
                ok = ok[0]
        if not ok:
            QMessageBox.warning(self, APP_NAME, f"{name} konnte nicht gestartet werden:\n{exe}")
            return
        self.statusBar().showMessage(f"{os.path.basename(path)} an {name} übergeben", 6000)

    @staticmethod
    def _page_label(pages):
        """[0,1,2,4] -> „1-3_5“."""
        parts, i = [], 0
        while i < len(pages):
            j = i
            while j + 1 < len(pages) and pages[j + 1] == pages[j] + 1:
                j += 1
            parts.append(str(pages[i] + 1) if i == j else f"{pages[i] + 1}-{pages[j] + 1}")
            i = j + 1
        return "_".join(parts)

    def _pages_copy(self, pages):
        """Kopie der PDF mit nur den gewählten Seiten (Inhalte, Spotfarben, Ebenen und
        Output Intent unverändert) im eigenen Arbeitsordner."""
        from .settings import work_dir
        keep = set(pages)
        stem = os.path.splitext(os.path.basename(self.pdf_path))[0]
        label = self._page_label(pages)
        if len(label) > 40:
            label = f"{len(pages)}Seiten"
        out = os.path.join(work_dir("printfactory"), f"{stem}_S{label}.pdf")
        if os.path.exists(out):
            try:
                os.remove(out)
            except OSError:      # noch im Editor geöffnet: neuen Namen wählen
                k = 2
                while os.path.exists(out[:-4] + f" ({k}).pdf"):
                    k += 1
                out = out[:-4] + f" ({k}).pdf"
        with pikepdf.open(self.pdf_path) as pdf:
            for i in range(len(pdf.pages) - 1, -1, -1):
                if i not in keep:
                    del pdf.pages[i]
            if "/Outlines" in pdf.Root:     # Lesezeichen zeigen sonst ins Leere
                del pdf.Root.Outlines
            pdf.save(out)
        return out

    def _fill_recent_menu(self):
        m = self.recent_menu
        m.clear()
        files = [f for f in (self.settings.recent_files or []) if isinstance(f, str)]
        if not files:
            a = m.addAction("Noch keine Dateien geöffnet")
            a.setEnabled(False)
            return
        for i, f in enumerate(files):
            exists = os.path.isfile(f)
            label = os.path.basename(f).replace("&", "&&") + ("" if exists else "  (nicht gefunden)")
            label = (f"&{i + 1}  " if i < 9 else "10  ") + label
            a = m.addAction(label)
            a.setToolTip(f)
            a.setStatusTip(f)
            a.setEnabled(exists)
            a.triggered.connect(lambda _=False, p=f: self.open_file(p))
        m.setToolTipsVisible(True)
        m.addSeparator()
        m.addAction("Liste leeren", self._clear_recent)

    def _clear_recent(self):
        self.settings.recent_files = []
        self.settings.save()

    def _add_recent(self, path):
        norm = os.path.normcase(path)
        files = [f for f in (self.settings.recent_files or [])
                 if isinstance(f, str) and os.path.normcase(f) != norm]
        self.settings.recent_files = [path] + files[:self.RECENT_MAX - 1]
        self.settings.save()

    def open_file(self, path, _img=None, _page=None):
        path = os.path.abspath(path)
        if _img is None:
            from .imagedoc import is_image
            if is_image(path):
                self.open_images([path])
                return
        # Laufende Prüfung/Messung der bisherigen Datei sofort abbrechen
        for c in (self.pf_cancel, getattr(self, "tac_cancel", None), self.render_cancel):
            if c is not None:
                c.set()
        try:
            pdf = pikepdf.open(path)
        except pikepdf.PasswordError:
            QMessageBox.warning(self, APP_NAME, "Die Datei ist passwortgeschützt und kann "
                                "nicht geöffnet werden.")
            return
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Die Datei konnte nicht geöffnet werden:\n{e}")
            return
        try:
            self.geoms = [PageGeom.from_pikepdf(p) for p in pdf.pages]
            self.doc_profiles = self._extract_doc_profiles(pdf)
            self.hidden_layers = self._hidden_layers(pdf)
            self._map_doc_spots(pdf)
        finally:
            pdf.close()
        if not self.geoms:
            QMessageBox.warning(self, APP_NAME, "Die Datei enthält keine Seiten.")
            return
        self.pdf_path = path
        self.image_doc = _img
        if _img is None:
            self._add_recent(path)
        elif _page is None or _page == 1:
            for e in reversed(_img.entries[:self.RECENT_MAX]):
                self._add_recent(e.path)
        self.doc_gen += 1
        self.findings, self.summary, self.tac, self.thumbs = [], {}, {}, {}
        self.result = None
        self._reset_outlines()
        self.view.set_rotation(0)          # Drehung gilt nur für das jeweilige Dokument
        self.annot_mode = "all"            # Anmerkungen: neue Datei immer vollständig
        self.renderer.annot_mode = "all"
        if _img is not None:
            names = [e.name for e in _img.entries]
            title = names[0] + (f" + {len(names) - 1} weitere Bilder" if len(names) > 1 else "")
        else:
            title = os.path.basename(path)
        self.setWindowTitle(f"{title} – {APP_NAME} {__version__}")
        self._load_profiles()
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(len(self.geoms))
        self.page_spin.setValue(1)
        self.page_spin.blockSignals(False)
        self.page_lbl.setText(f" / {len(self.geoms)} ")
        self.page = 0
        self.goto_page(max(1, min(int(_page or 1), len(self.geoms))))
        if self._link_on:
            # synchron: neue Datei übernimmt die Ansicht der anderen Seite
            self._link_timer.stop()
            self.link.send({"t": "hello"})
        self._update_pane_header()
        self.start_preflight()

    _tmp_cleaned = False

    @staticmethod
    def _clean_old_tmp():
        import shutil
        from .settings import work_dir
        now = time.time()
        # Seitenauswahlen für PrintFactory Editor: nach 3 Tagen entfernen (gesperrte bleiben)
        pf = work_dir("printfactory")
        for name in os.listdir(pf):
            p = os.path.join(pf, name)
            try:
                if now - os.path.getmtime(p) > 3 * 86400:
                    os.remove(p)
            except OSError:
                pass
        try:                     # Bilder als PDF-Hülle: nach einem Tag entfernen
            from .imagedoc import clean_work
            clean_work(work_dir("images"), 24)
        except Exception:
            pass
        base = work_dir("tmp")
        for name in os.listdir(base):
            p = os.path.join(base, name)
            try:
                if now - os.path.getmtime(p) > 6 * 3600:
                    shutil.rmtree(p, ignore_errors=True)
            except OSError:
                pass

    # ---------------------------------------------------------------------
    # Spotfarben-Bibliotheken (PrintFactory-CxF)
    # ---------------------------------------------------------------------
    def _load_spot_libs(self):
        from . import spotlib
        try:
            self.spot_libs = spotlib.active(self.settings)
        except Exception:
            self.spot_libs = []

    def _map_doc_spots(self, pdf):
        """Spotfarben der Datei mit den Bibliotheken abgleichen und dem Renderer geben."""
        from . import spotlib
        from .spots import spot_alternates, collect_spot_labs, devicen_mixes
        self.spot_lib_map = {}
        try:
            self._doc_mixes = devicen_mixes(pdf)
        except Exception:
            self._doc_mixes = set()
        try:
            self._doc_alts = spot_alternates(pdf)
            names = set(self._doc_alts) | set(collect_spot_labs(pdf) or {})
        except Exception:
            self._doc_alts, names = {}, set()
        self._spot_alt_cache = (self.pdf_path, self._doc_alts)
        for n in names:
            hit = (spotlib.lookup(n, self.spot_libs, similar=self.settings.spotlib_similar)
                   if self.spot_libs else None)
            if hit:
                self.spot_lib_map[n] = hit
        self._apply_spot_display()

    def _apply_spot_display(self):
        """Bibliothekswerte an den Renderer geben – oder (Schalter aus) die PDF-Definition."""
        on = getattr(self, "spot_lib_display", True)
        self.renderer.spot_library = ({n: h[0] for n, h in self.spot_lib_map.items()}
                                      if on else {})
        self.renderer.spot_library_mode = self.settings.spotlib_mode
        if hasattr(self, "a_spotlib"):
            self.a_spotlib.blockSignals(True)
            self.a_spotlib.setChecked(on)
            self.a_spotlib.blockSignals(False)
            n = len(self.spot_lib_map)
            self.a_spotlib.setToolTip(
                ("Spotfarben: Bibliothek (an)\nSpotfarben mit Treffer in den "
                 "Spotfarben-Bibliotheken werden mit dem Bibliothekswert angezeigt.\n"
                 "Aus = Alternativfarbe aus der PDF – so druckt ein RIP ohne Bibliothekstreffer."
                 if on else
                 "Spotfarben: PDF (aus)\nAlle Spotfarben mit der Alternativfarbe aus der "
                 "PDF – so druckt ein RIP ohne Bibliothekstreffer.\nAn = Bibliothekswerte.")
                + (f"\n\nIn dieser Datei: {n} Spotfarbe(n) mit Bibliothekstreffer."
                   if self.pdf_path else ""))

    def _toggle_spotlib(self, on):
        self.spot_lib_display = bool(on)
        self._apply_spot_display()
        if self.pdf_path:
            self.statusBar().showMessage(
                "Spotfarben: Bibliothekswerte" if on else
                "Spotfarben: Alternativfarbe aus der PDF (wie ein RIP ohne Bibliothekstreffer)",
                4000)
            self.request_render()

    def _lib_lab_for(self, name):
        """Lab aus der Bibliothek, wenn sie für diese Spotfarbe gilt (Modus beachten)."""
        if not getattr(self, "spot_lib_display", True):
            return None
        hit = self.spot_lib_map.get(name)
        if not hit:
            return None
        if self.settings.spotlib_mode == "nolab":
            alt = (getattr(self, "_doc_alts", {}) or {}).get(name)
            if alt is not None and alt[0] == "Lab":
                return None
        return hit[0]

    @staticmethod
    def _hidden_layers(pdf):
        """Namen der Ebenen, die beim Öffnen ausgeblendet sind (/OCProperties /D /OFF)."""
        out = set()
        try:
            for ocg in pdf.Root.OCProperties.D.get("/OFF", []):
                out.add(str(ocg.get("/Name", "")))
        except Exception:
            pass
        return out

    def _visible_in_view(self, o, x, y, r=None, tol=1.0):
        """Ist das Objekt in der aktuellen Ansicht sichtbar (anklickbar)?"""
        if o.get("layer") and o["layer"] in getattr(self, "hidden_layers", ()):
            return False
        mode = self.mode_combo.currentData() or ""
        if mode == "outline" and r is not None and o.get("kind") == "Bild":
            # reine Umrissansicht: Bilder sind nur Rahmen mit Kreuz -> nur dort anklickbar
            frame = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
            d = min(_seg_dist(x, y, frame, True),
                    _seg_dist(x, y, [frame[0], frame[2]], False),
                    _seg_dist(x, y, [frame[1], frame[3]], False))
            return d <= tol * 1.7
        if not mode.startswith("sep:") or o.get("annot"):
            return True
        name = mode[4:]
        known = False
        for key in ("fill", "stroke"):
            col = o.get(key)
            if not col:
                continue
            v = _channel_value(col, name)
            if v is None:
                continue                  # Farbraum unbekannt -> unten am Auszug prüfen
            known = True
            if v > 0.004:
                return True
        if known and o.get("kind") not in ("Bild",) and not str(o.get("kind", "")).startswith(
                "Verlauf"):
            return False
        # Bilder, Verläufe, RGB/Lab/ICC-Farben: gerenderten Auszug an der Klickstelle prüfen
        res = self.result
        arr = res.sep(name) if res is not None else None
        if arr is None:
            return True
        s = res.dpi / 72.0
        px, py = int(x * s), int(y * s)
        h, w = arr.shape
        r = max(1, int(round(2 * s)))
        win = arr[max(0, py - r):min(h, py + r + 1), max(0, px - r):min(w, px + r + 1)]
        return win.size > 0 and int(win.max()) > 1

    def _extract_doc_profiles(self, pdf):
        """CMYK-Profile aus der Datei: Output Intent und eingebettete ICCBased-Profile."""
        from .profiles import read_icc
        result, seen = [], set()

        self.default_cmyk = {}

        def add(data, source):
            try:
                desc, cs, cls = read_icc(data)
            except Exception:
                return None
            if cs.strip() != "CMYK":
                return None
            import hashlib
            fn = os.path.join(self.tmpdir, hashlib.sha1(data).hexdigest()[:16] + ".icc")
            if desc in seen:
                return next((r.path for r in result if r.description == desc), fn)
            seen.add(desc)
            if not os.path.isfile(fn):
                with open(fn, "wb") as f:
                    f.write(data)
            result.append(IccInfo(fn, desc, "CMYK", cls, source))
            return fn

        for oi in pdf.Root.get("/OutputIntents") or []:
            prof = oi.get("/DestOutputProfile")
            if prof is not None:
                try:
                    add(prof.read_bytes(), "Output Intent der Datei")
                except Exception:
                    pass
        try:   # DefaultCMYK der Seiten: legt fest, als was DeviceCMYK gerendert wird
            from .preflight import default_spaces
            for pno, kind, desc, data, _w in default_spaces(pdf):
                if kind == "CMYK" and data and pno not in self.default_cmyk:
                    fn = add(data, "DefaultCMYK der Datei")
                    if fn:
                        self.default_cmyk[pno] = fn
        except Exception:
            pass
        try:
            for o in pdf.objects:
                if (isinstance(o, pikepdf.Stream) and o.get("/N") == 4
                        and "/FunctionType" not in o and "/Width" not in o
                        and "/Type" not in o and "/Subtype" not in o):
                    try:
                        add(o.read_bytes(), "In der Datei eingebettet")
                    except Exception:
                        pass
        except Exception:
            pass
        return result

    # =====================================================================
    # Navigation & Rendering
    # =====================================================================
    def _page_step(self, d):
        if not self.geoms:
            return
        n = self.page + d
        if 1 <= n <= len(self.geoms):
            self.goto_page(n)
            sb = self.view.verticalScrollBar()
            # beim Zurückblättern unten auf der vorherigen Seite weiterlesen
            QTimer.singleShot(0, lambda: sb.setValue(sb.maximum() if d < 0 else sb.minimum()))

    def eventFilter(self, obj, ev):
        """← / → blättern, außer in Eingabefeldern, Listen und Auswahlfeldern; im Vergleich
        macht ein Klick in eine Seite sie aktiv."""
        if ev.type() == QEvent.MouseButtonPress and obj is self.view.viewport():
            win = self._win()
            if win._peer is not None and win._active is not self:
                win.set_active(self)
            return False
        if (ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Left, Qt.Key_Right)
                and not ev.modifiers() and self.isActiveWindow()):
            tgt = self._active if self._peer is not None else self
            fw = QApplication.focusWidget()
            if tgt.geoms and (fw is None or not (
                    fw.inherits("QLineEdit") or fw.inherits("QAbstractSpinBox")
                    or fw.inherits("QComboBox") or fw.inherits("QAbstractItemView"))):
                tgt._page_step(1 if ev.key() == Qt.Key_Right else -1)
                return True
        return super().eventFilter(obj, ev)

    def goto_page(self, n):
        if not self.geoms:
            return
        n = max(1, min(int(n), len(self.geoms)))
        if n == self.page:
            return
        self.page = n
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(n)
        self.page_spin.blockSignals(False)
        g = self.geoms[n - 1]
        w, h = g.pixel_size(72)
        self.view.set_page_size(w, h)
        self.view.clear_image()
        self.view.set_marks([])
        self._pin = None
        self.view.set_pin(None, None)
        self.view.set_ruler(None)
        self.view.hide_snaps()
        self.view.clear_text_selection()
        self._ruler_on = False
        self._load_snap_points()
        self.result = None
        self.pending_dpi = None
        if self.render_cancel is not None:
            self.render_cancel.set()
        self.render_gen += 1
        self._draw_boxes()
        self._update_actions()
        self._update_outline()
        self.view.set_remote_cursor(None, None)
        self._update_size_btn()
        self.view.fit()     # löst needs_dpi -> Rendering aus
        self._link_schedule()

    def _zoom_100(self):
        self.view.set_scale(self.logicalDpiX() / 72.0)

    def _on_zoom(self, s):
        if self.geoms:
            pct = s * 72 / self.logicalDpiX() * 100
            self.zoom_lbl.setText(f" {pct:.0f} % ")

    def rotate_view(self, delta):
        if not self.geoms:
            return
        self.view.set_rotation(self.view.rotation + delta)
        self._link_schedule()
        if getattr(self, "_ruler_on", False):          # Beschriftung passt nach Drehung nicht mehr
            self._ruler_on = False
            self.view.hide_snaps()
            self.view.set_ruler(None)
        self._on_zoom(self.view.current_scale())

    def _cap_dpi(self):
        g = self.geoms[self.page - 1]
        return g.dpi_for_pixels(self.settings.max_megapixel * 1e6)

    def _on_needs_dpi(self, dpi):
        if not self.pdf_path:
            return
        dpi = max(12.0, min(dpi, self._cap_dpi()))
        cur = self.result.dpi if self.result is not None else 0
        pending = self.pending_dpi or 0
        if dpi > max(cur, pending) * 1.15 or (cur == 0 and pending == 0):
            self.request_render(dpi)

    def _key(self):
        return (self.pdf_path, self.page, self.current_profile(),
                self.settings.cmyk_input_profile, tuple(sorted(self.intents().items())),
                self.gray(), self.annot_mode,
                self.settings.overprint_cmyk, self.settings.overprint_printer)

    def current_info(self):
        p = self.current_profile()
        for i in list(self.doc_profiles) + list(self.profiles):
            if i.path == p:
                return i
        return None

    def reference_cmyk(self):
        """CMYK-Quellprofil für DeviceCMYK, wenn in ein Druckerprofil umgerechnet wird."""
        if self.settings.cmyk_input_profile:
            return self.settings.cmyk_input_profile
        dc = self.page_default_cmyk()          # DefaultCMYK der Seite (so rendert Ghostscript)
        if dc:
            return dc
        for dp in self.doc_profiles:
            if dp.source == "Output Intent der Datei":
                return dp.path
        for key in ("iso coated v2", "fogra39", "pso coated v3", "fogra51", "coated"):
            for i in self.profiles:
                if i.color_space == "CMYK" and i.source != "PMM" and key in i.description.lower():
                    return i.path
        return ""

    def page_default_cmyk(self):
        """Profilpfad des DefaultCMYK der aktuellen Seite oder ""."""
        return (getattr(self, "default_cmyk", None) or {}).get(self.page, "")

    def ref_note(self):
        """Woher das Referenzprofil (DeviceCMYK) im Druckermodus stammt."""
        if self.settings.cmyk_input_profile:
            return "DeviceCMYK laut Einstellungen"
        if self.page_default_cmyk():
            return "DefaultCMYK der Datei"
        if any(dp.source == "Output Intent der Datei" for dp in self.doc_profiles):
            return "Output Intent der Datei"
        return "kein Output Intent – angenommen" if self.reference_cmyk() else "kein Output Intent"

    INTENT_SETTING = {"rgb_img": "intent_rgb_img", "rgb_vec": "intent_rgb_vec",
                      "cmyk_img": "intent_cmyk_img", "cmyk_vec": "intent_cmyk_vec"}

    def intents(self):
        """Rendering Intents je Objektklasse (0 perzeptiv, 1 relativ, 2 Sättigung, 3 absolut)."""
        return {k: int(getattr(self.settings, a, 1)) for k, a in self.INTENT_SETTING.items()}

    def gray(self):
        """Graustufenprofile (Bild, Vektor) – "" = Ghostscript-Standard."""
        return (self.settings.gray_img or "", self.settings.gray_vec or "")

    def eff_intent(self):
        """Intent der Grundklasse (CMYK-Vektor, Grau, Lab, Spotfarben) – auch für Lab-/RGB-
        Ersatzfarben in den Messwerten. Druckermodus: absolut = relativ + Papiersimulation."""
        ci = self.intents()["cmyk_vec"]
        if self._printer_mode():
            return 1 if ci == 3 else ci
        return ci

    def eff_cmyk_intent(self):
        """Intent für CMYK-Quellen (Vektor)."""
        return self.eff_intent()

    def proofing(self):
        """Druckermodus mit mindestens einem absoluten Intent (Papiersimulation der Quelle)."""
        return self._printer_mode() and 3 in self.intents().values()

    def intents_text(self, short=False):
        """„RGB Bild perzeptiv · RGB Vektor relativ · CMYK absolut“ (gleiche zusammengefasst)."""
        ab = {0: "perzeptiv", 1: "relativ", 2: "Sättigung", 3: "absolut"}
        it = self.intents()
        parts = []
        for fam, a, b in (("RGB", "rgb_img", "rgb_vec"), ("CMYK", "cmyk_img", "cmyk_vec")):
            if it[a] == it[b]:
                parts.append(f"{fam} {ab[it[a]]}")
            else:
                parts.append(f"{fam} Bild {ab[it[a]]}, Vektor {ab[it[b]]}")
        return " · ".join(parts)

    def paper_info(self):
        """Proofing im Druckermodus: (Faktoren XYZ oder None, Papier-Lab Referenz, Medienweiß-Lab,
        Name Referenz). Faktoren = min(Weiß Referenz / Medienweiß, 1) je Kanal – None, wenn das
        Referenzpapier überall heller ist (dann auf Medienweiß begrenzt, wie Produktion)."""
        if not self.proofing():
            return None
        ref = self.reference_cmyk()
        prn = self.current_profile()
        key = (ref, prn)
        cache = self.__dict__.get("_paper_info")
        if cache is not None and cache[0] == key:
            return cache[1]
        from .render import paper_scale_factors
        try:
            info = paper_scale_factors(ref, prn)
        except Exception:
            info = None
        if info is not None:
            info = info + (self._profile_name(ref),)
        self._paper_info = (key, info)
        return info

    def paper_scale(self):
        pi = self.paper_info()
        return pi[0] if pi else None

    def _profile_name(self, path):
        if not path:
            return ""
        cache = self.__dict__.setdefault("_pname_cache", {})
        if path not in cache:
            cache[path] = self._profile_name_uncached(path)
        return cache[path]

    def _profile_name_uncached(self, path):
        for i in list(self.doc_profiles) + list(getattr(self, "profiles", [])):
            if i.path == path:
                return i.description
        try:
            from .profiles import read_icc
            with open(path, "rb") as f:
                return read_icc(f.read())[0]
        except Exception:
            return os.path.basename(path)

    def ersatz_ref(self):
        """Womit eine CMYK-Ersatzfarbe gedruckt wird: (Profilpfad, Name, Hinweis)."""
        if self._printer_mode():
            p = self.reference_cmyk()
            return p, self._profile_name(p), self.ref_note()
        if self.settings.cmyk_input_profile:
            p = self.settings.cmyk_input_profile
            return p, self._profile_name(p), "DeviceCMYK laut Einstellungen, umgerechnet ins Ausgabeprofil"
        if self.page_default_cmyk():
            p = self.page_default_cmyk()
            name = self._profile_name(p)
            same = name == self._profile_name(self.current_profile())
            return p, name, ("DefaultCMYK der Datei = Ausgabeprofil" if same
                             else "DefaultCMYK der Datei, umgerechnet ins Ausgabeprofil")
        p = self.current_profile()
        return p, self._profile_name(p), "direkt im Ausgabeprofil"

    def render_plan(self):
        """(Ausgabeprofil für Auszüge, DeviceCMYK-Profil, Druckerprofil oder None)."""
        info = self.current_info()
        p = self.current_profile()
        if info is not None and info.is_printer:
            # Druckerprofile (auch CMYK aus PMMs) immer über den exakten RGB-Weg:
            # Ghostscript würde Spotfarben sonst über CMYK-Ersatzwerte beschneiden.
            return self.reference_cmyk(), "", p
        return p, self.settings.cmyk_input_profile, None

    def request_render(self, dpi=None):
        if not self.pdf_path or not self.gs_path:
            return
        if dpi is None:
            dpi = max(self.result.dpi if self.result is not None else 0,
                      self.view.current_scale() * 72 * self.view.devicePixelRatioF(), 12.0)
            dpi = min(dpi, self._cap_dpi())
        if self.render_cancel is not None:
            self.render_cancel.set()
        self.render_gen += 1
        gen = self.render_gen
        cancel = threading.Event()
        self.render_cancel = cancel
        self.pending_dpi = dpi
        out, cmyk_in, printer = self.render_plan()
        args = dict(pdf=self.pdf_path, page=self.page, dpi=dpi, profile=out, printer=printer,
                    cmyk_in=cmyk_in, intent=self.eff_intent(), cmyk_intent=self.eff_cmyk_intent(),
                    intents=self.intents(), gray=self.gray(), paper_scale=self.paper_scale(),
                    mode=self.mode_combo.currentData(), paper=self.settings.simulate_paper)
        self._render_started = time.time()
        self.status_lbl.setText(f"Rendere Seite {self.page} mit {dpi:.0f} dpi …")
        threading.Thread(target=self._render_worker, args=(gen, cancel, args),
                         daemon=True).start()

    def _render_worker(self, gen, cancel, a):
        try:
            res = self.renderer.render(a["pdf"], a["page"], a["dpi"], a["profile"],
                                       a["cmyk_in"], a["intent"], cancel_event=cancel,
                                       printer_profile=a["printer"],
                                       paper_scale=a["paper_scale"],
                                       cmyk_intent=a["cmyk_intent"], intents=a["intents"],
                                       gray=a["gray"])
            if res is None or cancel.is_set():
                return
            img = self._make_display(res, a["profile"], a["mode"], a["paper"])
            if not cancel.is_set():
                self.bridge.rendered.emit(gen, res, img)
        except RenderError as e:
            self.bridge.failed.emit(gen, str(e))
        except Exception:
            self.bridge.failed.emit(gen, traceback.format_exc())

    # --- Zwischenspeicher der Darstellung (je RenderResult; neues Rendering = leer) -------------
    _DISP_MAX = 8

    def _disp_key(self, mode, paper):
        return (mode, bool(paper), str(self.monitor), getattr(self, "_disp_rev", 0))

    def _cached_display(self, res, mode, paper):
        return (getattr(res, "_disp_cache", None) or {}).get(self._disp_key(mode, paper))

    def _cached_proof(self, res, paper):
        """Softproof einmal je Seite/Profil/Papiersimulation/Monitor rechnen."""
        cache = res.__dict__.setdefault("_proof_cache", {})
        lock = res.__dict__.setdefault("_proof_lock", threading.Lock())
        key = (bool(paper), str(self.monitor), getattr(res, "intent", 1),
               tuple(sorted((getattr(res, "cls_intents", None) or {}).items())),
               getattr(self, "_disp_rev", 0))
        with lock:
            img = cache.get(key)
            if img is None:
                img = self.proofer.proof_result(res, self.monitor, paper, getattr(res, "intent", 1),
                                                self.renderer._cache_dir)
                if len(cache) > 3:
                    cache.clear()
                cache[key] = img
        return img

    def _make_display(self, res, profile, mode, paper):
        hit = self._cached_display(res, mode, paper)
        if hit is not None:
            self._gamut_stats = res.__dict__.get("_gstats")
            self._printer_tac_stats = res.__dict__.get("_tstats")
            return hit
        qimg = pil_to_qimage(self._make_display_img(res, mode, paper))
        cache = res.__dict__.setdefault("_disp_cache", {})
        while len(cache) >= self._DISP_MAX:
            cache.pop(next(iter(cache)))
        cache[self._disp_key(mode, paper)] = qimg
        return qimg

    # --- Medium (weiß / farbig / transparent) -------------------------------------------------
    def _sync_medium_btn(self):
        m = self.settings.medium if self.settings.medium in ("white", "color", "transparent") \
            else "white"
        self._medium_actions[m].setChecked(True)
        self.medium_btn.blockSignals(True)
        self.medium_btn.setChecked(m != "white")
        self.medium_btn.blockSignals(False)
        txt = {"white": "weiß", "color": f"farbig ({self.settings.medium_color})",
               "transparent": "transparent (Schachbrett)"}[m]
        self.medium_btn.setToolTip(
            f"Medium: {txt}\nNur Darstellung im Softproof: Stellen ohne Tinte zeigen das Medium, "
            "Tinte lasiert darüber (multipliziert); Weiß-Spotfarben decken. Messwerte, Farbauftrag "
            "und Auszüge bleiben unverändert.")

    def _set_medium(self, key):
        if key == "color" and self.settings.medium != "color" and not self.settings.medium_color:
            self._pick_medium_color()
            return
        self.settings.medium = key
        self.settings.save()
        self._medium_changed()

    def _pick_medium_color(self):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(self.settings.medium_color or "#e8dcc0"), self,
                                  "Farbe des Mediums")
        if not c.isValid():
            self._sync_medium_btn()
            return
        self.settings.medium_color = c.name()
        self.settings.medium = "color"
        self.settings.save()
        self._medium_changed()

    def _medium_changed(self):
        self._sync_medium_btn()
        self._disp_rev = getattr(self, "_disp_rev", 0) + 1
        other = self._peer or self._host
        if other is not None:
            other.settings.medium = self.settings.medium
            other.settings.medium_color = self.settings.medium_color
            other._sync_medium_btn()
            other._disp_rev = getattr(other, "_disp_rev", 0) + 1
            if other.result is not None:
                other._refresh_display()
        if self.result is not None:
            self._refresh_display()

    def _apply_medium(self, res, img):
        """Softproof auf dem gewählten Medium: ohne Tinte = Medium, Tinte lasiert darüber
        (linear multipliziert, bezogen auf das Papierweiß des Softproofs), Weiß deckt."""
        m = self.settings.medium
        if m not in ("color", "transparent") or img is None:
            return img
        from .outline import finish_kind
        rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
        h, w = rgb.shape[:2]
        ink = np.zeros((h, w), np.float32)
        white = np.zeros((h, w), np.float32)
        for name, arr in res.separations:
            if arr is None or arr.shape != (h, w):
                continue
            k = finish_kind(name) if name not in PROCESS else None
            if k == "white":
                white = np.maximum(white, arr.astype(np.float32) / 255.0)
            elif k != "varnish":
                ink = np.maximum(ink, arr.astype(np.float32) / 255.0)

        def lin(v):
            return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)

        def enc(v):
            v = np.clip(v, 0, 1)
            return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)
        L = lin(rgb)
        bare = (ink < 0.004) & (white < 0.004)
        ref = np.median(L[bare], axis=0) if bare.sum() > 50 else L.reshape(-1, 3).max(axis=0)
        ref = np.maximum(ref, 1e-3)
        if m == "color":
            c = QColor(self.settings.medium_color or "#e8dcc0")
            base = lin(np.array([c.redF(), c.greenF(), c.blueF()], np.float32))[None, None, :]
            base = np.broadcast_to(base, (h, w, 3))
        else:
            sq = max(6, int(round(res.dpi / 72.0 * 8)))        # Schachbrett ≈ 8 pt
            yy, xx = np.indices((h, w))
            chk = ((yy // sq + xx // sq) % 2).astype(np.float32)
            g = lin(np.where(chk > 0, 0.80, 0.62).astype(np.float32))
            base = np.repeat(g[..., None], 3, axis=2)
        base = base * (1 - white[..., None]) + white[..., None]      # Weiß deckt das Medium ab
        out = L / ref[None, None, :] * base
        return Image.fromarray((enc(out) * 255 + 0.5).astype(np.uint8), "RGB")

    def _make_display_img(self, res, mode, paper):
        proof = self._cached_proof(res, paper)
        if mode == "tac":
            self._printer_tac_stats = None
            ptac = None
            if res.rgb is not None and res.printer_profile:
                try:
                    ptac = self._printer_tac(res, res.tac(include_spots=True))
                except Exception:
                    ptac = None
            if ptac is not None:
                til = self._lin.til or self.settings.tac_limit
                self._printer_tac_stats = (float(ptac.max()), til, bool(self._lin.til))
                res._tstats = self._printer_tac_stats
                img = tac_overlay(proof, ptac, til)
            else:
                img = tac_overlay(proof, res.tac(), self.settings.tac_limit)
        elif mode == "gamut":
            img = self._gamut_image(res, proof)
        elif mode == "spots":
            img = self._all_spots_image(res, proof, paper)
        elif mode and mode.startswith("sep:"):
            name = mode[4:]
            arr = res.sep(name)
            if arr is None:
                img = proof
            elif name in PROCESS:
                img = separation_image(arr, name)
            else:
                img = self._spot_sep_image(res, name, arr, proof, paper)
        elif mode in ("proof", "outline_proof", None):
            img = self._apply_medium(res, proof)
        else:
            img = proof
        return img

    def _spot_lab(self, name):
        """Lab des Volltons einer Spotfarbe laut PDF (wie der Softproof sie rechnet)."""
        key = (self.pdf_path, self.settings.spot_mode)
        cache = self.__dict__.get("_spot_lab_cache")
        if cache is None or cache[0] != key:
            labs = {}
            try:
                from .spots import collect_spot_labs
                with pikepdf.open(self.pdf_path) as pdf:
                    labs = collect_spot_labs(pdf, prefer="object" if self.settings.spot_mode
                                             == "object" else "colorants") or {}
            except Exception:
                labs = {}
            cache = (key, labs)
            self._spot_lab_cache = cache
        lab = cache[1].get(name)
        if isinstance(lab, list):
            lab = lab[0] if lab else None
        return lab

    def _paper_rgb(self, res, proof):
        """Papierton der Anzeige: Stellen ohne Farbe im Softproof (sonst Weiß)."""
        try:
            tot = res.tac(include_spots=True)
            mask = tot < 0.5
            if mask.sum() > 50:
                arr = np.asarray(proof.convert("RGB"))[mask]
                return tuple(int(v) for v in np.median(arr, axis=0))
        except Exception:
            pass
        return (255, 255, 255)

    def _spot_sep_image(self, res, name, arr, proof, paper):
        """Spotfarben-Auszug: graues Motiv, darüber die Spotfarbe in ihrer Farbe und Deckung.
        Schnitt-/Stanzkonturen: nur das graue Motiv – die Kontur zeichnet die Ansicht als
        kräftige magenta Linie darüber (wie in der Umrissansicht)."""
        from .render import compose_on_gray, gray_base
        from .outline import is_cut_name
        if is_cut_name(name):
            return Image.fromarray(gray_base(proof).astype(np.uint8), "L").convert("RGB")
        return compose_on_gray(proof, [self._spot_layer(res, name, arr, proof, paper)])

    def _all_spots_image(self, res, proof, paper):
        """Auszug „Spotfarben“: alle Spotfarben der Seite gemeinsam auf dem grauen Motiv
        (Schnitt-/Stanzkonturen kommen als kräftige Linie aus der Umrissberechnung darüber)."""
        from .render import compose_on_gray
        from .outline import is_cut_name
        layers = []
        for name, arr in res.separations:
            if name in PROCESS or arr is None or int(arr.max()) < 3 or is_cut_name(name):
                continue
            layers.append(self._spot_layer(res, name, arr, proof, paper))
        if not layers:
            from .render import gray_base
            return Image.fromarray(gray_base(proof).astype(np.uint8), "L").convert("RGB")
        return compose_on_gray(proof, layers)

    def _spot_layer(self, res, name, arr, proof, paper):
        """(RGB wie gedruckt auf Weiß als float-Array, Deckkraft) einer Spotfarbe – je
        RenderResult zwischengespeichert (Einzelauszug und „Auszug Spotfarben“)."""
        cache = res.__dict__.setdefault("_layer_cache", {})
        key = (name, bool(paper), str(self.monitor), getattr(self, "_disp_rev", 0))
        hit = cache.get(key)
        if hit is None:
            hit = self._spot_layer_calc(res, name, arr, proof, paper)
            cache[key] = hit
        return hit

    def _spot_layer_calc(self, res, name, arr, proof, paper):
        from .outline import finish_kind
        from .render import finish_layer, spot_alpha
        kind = finish_kind(name)
        if kind in ("white", "varnish"):
            return finish_layer(arr, kind), spot_alpha(arr)
        img = self._spot_color_image(res, name, arr, proof, paper)
        return np.asarray(img.convert("RGB"), dtype=np.float32), spot_alpha(arr)

    def _spot_color_image(self, res, name, arr, proof, paper):
        """Spotfarbe in ihrer Farbe und mit ihrer Deckung auf weißem Papier."""
        from .render import spot_separation_image
        pap = (255, 255, 255)
        img = self._alt_sep_image(res, name, arr, paper, pap)
        if img is not None:                 # genau wie im Softproof (Alternativfarbe der PDF)
            return img
        solid = self._solid_from_proof(res, name, arr, proof, pap)
        if solid is not None:
            return spot_separation_image(arr, solid, pap)
        lab = self._spot_lab(name)
        if lab is None:
            return separation_image(arr, name)
        from PIL import ImageCms
        try:
            mon = self.monitor if self.monitor is not None else ImageCms.createProfile("sRGB")
            if isinstance(mon, str):
                mon = ImageCms.getOpenProfile(mon)
            t = ImageCms.buildTransform(ImageCms.createProfile("LAB", 5000), mon, "LAB", "RGB",
                                        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
            L, a, b = lab
            px = Image.new("LAB", (1, 1), (int(round(L * 2.55)), int(round(a)) + 128,
                                           int(round(b)) + 128))
            solid = ImageCms.applyTransform(px, t).getpixel((0, 0))
        except Exception:
            return separation_image(arr, name)
        return spot_separation_image(arr, solid, pap)

    def _alt_sep_image(self, res, name, arr, paper, paper_rgb=None):
        """Spotfarben-Auszug über die Alternativfarbe der PDF: jeder Tonwert wird wie im
        Softproof gerechnet (Tint-Transformation -> Profil -> Monitor, inkl. Papiersimulation).
        None, wenn die Alternativfarbe nicht auswertbar ist."""
        from PIL import ImageCms
        key = self.pdf_path
        cache = self.__dict__.get("_spot_alt_cache")
        if cache is None or cache[0] != key:
            alts = {}
            try:
                from .spots import spot_alternates
                with pikepdf.open(self.pdf_path) as pdf:
                    alts = spot_alternates(pdf)
            except Exception:
                alts = {}
            cache = (key, alts)
            self._spot_alt_cache = cache
        alt = cache[1].get(name)
        lib = self._lib_lab_for(name)
        if lib is not None:                 # Bibliothek: Lab vom Papierweiß zum Vollton
            white = (100.0, 0.0, 0.0)
            alt = ("Lab", [tuple(w + t / 255.0 * (v - w) for v, w in zip(lib, white))
                           for t in range(256)])
        if alt is None:
            return None
        fam, lut = alt
        try:
            mon = self.monitor if self.monitor is not None else ImageCms.createProfile("sRGB")
            if isinstance(mon, str):
                mon = ImageCms.getOpenProfile(mon)
            rel = ImageCms.Intent.RELATIVE_COLORIMETRIC
            if fam == "CMYK":
                prof = res.profile or self.reference_cmyk()
                if not prof:
                    return None
                strip = Image.new("CMYK", (256, 1))
                strip.putdata([tuple(int(round(min(max(v, 0), 1) * 255)) for v in c) for c in lut])
                rgb = self.proofer.proof(strip, prof, self.monitor, paper)
            elif fam in ("RGB", "Gray"):
                strip = Image.new("RGB", (256, 1))
                strip.putdata([tuple(int(round(min(max(c[i if fam == "RGB" else 0], 0), 1) * 255))
                                     for i in range(3)) for c in lut])
                t = ImageCms.buildTransform(ImageCms.createProfile("sRGB"), mon, "RGB", "RGB",
                                            renderingIntent=rel)
                rgb = ImageCms.applyTransform(strip, t)
            else:
                strip = Image.new("LAB", (256, 1))
                strip.putdata([(int(round(min(max(L, 0), 100) * 2.55)), int(round(a)) + 128,
                                int(round(b)) + 128) for L, a, b in lut])
                t = ImageCms.buildTransform(ImageCms.createProfile("LAB", 5000), mon, "LAB",
                                            "RGB", renderingIntent=rel)
                rgb = ImageCms.applyTransform(strip, t)
            table = np.asarray(rgb.convert("RGB"), dtype=np.uint8)[0]      # 256 × 3
            if fam != "CMYK" and paper and paper_rgb is not None:
                # Lab/RGB kennen kein Papier: Papierton wie beim CMYK-Softproof einrechnen
                from .render import _to_lin, _to_srgb
                table = _to_srgb(_to_lin(table) * _to_lin(paper_rgb))
            return Image.fromarray(table[arr], "RGB")
        except Exception:
            return None

    @staticmethod
    def _solid_from_proof(res, name, arr, proof, paper_rgb):
        """Vollton der Spotfarbe so, wie der Softproof ihn zeigt: Stellen, an denen nur diese
        Farbe mit hoher Deckung steht; bei weniger als 100 % per Murray-Davies hochgerechnet.
        Gibt Anzeige-RGB auf weißem Papier zurück oder None."""
        from .render import _to_lin, _to_srgb
        try:
            others = [a for n, a in res.separations if n != name]
            cov = arr.astype(np.int16)
            if cov.max() < 64:
                return None
            sel = cov >= max(int(cov.max()) - 3, 64)
            for a in others:
                sel &= a < 3
            if sel.sum() < 20:
                return None
            pix = np.asarray(proof.convert("RGB"))[sel]
            t = float(cov[sel].mean()) / 255.0
            p_lin = _to_lin(np.median(pix, axis=0))
            paper = _to_lin(paper_rgb)
            solid_on_paper = (p_lin - paper * (1 - t)) / max(t, 1e-3)
            solid = np.clip(solid_on_paper / np.maximum(paper, 1e-3), 0, 1)
            return tuple(int(v) for v in _to_srgb(solid))
        except Exception:
            return None

    def _gamut_image(self, res, proof):
        """Farbraum-Warnung: Quellfarben (großer RGB-Farbraum) gegen das Ausgabeprofil."""
        from .render import gamut_delta, gamut_overlay
        from .iccgen import prophoto_path
        target = res.printer_profile or res.profile
        if not target:
            return proof
        w, h = res.size
        f = min(1.0, (4e6 / max(w * h, 1)) ** 0.5)          # höchstens ~4 MP rechnen
        if res.rgb is not None and res.printer_profile:
            wide = res.rgb
        else:
            dpi = res.dpi * f
            key = (self.pdf_path, res.page, round(dpi, 1), res.profile,
                   self.settings.cmyk_input_profile, self.annot_mode, self.gray())
            cache = self.__dict__.setdefault("_wide_cache", {})
            wide = cache.get(key)
            if wide is None:
                wide = self.renderer.render_wide(self.pdf_path, res.page, dpi,
                                                 self.settings.cmyk_input_profile or res.profile,
                                                 getattr(res, "intent", 1), gray=self.gray())
                if wide is None:
                    return proof
                if len(cache) > 6:
                    cache.clear()
                cache[key] = wide
        if f < 1.0 and wide.size[0] * wide.size[1] > 4.5e6:
            wide = wide.resize((max(1, int(w * f)), max(1, int(h * f))), Image.BILINEAR)
        gkey = (target, getattr(res, "intent", 1), self.settings.cmyk_input_profile,
                self.annot_mode)
        gc = res.__dict__.get("_gamut_de")
        if gc is not None and gc[0] == gkey:
            de = gc[1]
        else:
            de = gamut_delta(wide, prophoto_path(self.renderer._cache_dir), target,
                             getattr(res, "intent", 1))
            res._gamut_de = (gkey, de)
        self._gamut_stats = res._gstats = (float((de > 3).mean()) * 100, float(de.max()))
        return gamut_overlay(proof, de)

    def _show_gamut_stats(self):
        st = getattr(self, "_printer_tac_stats", None)
        if self.mode_combo.currentData() == "tac" and st:
            mx, til, from_pmm = st
            src = "Total Ink Limit der PMM" if from_pmm else "Limit aus den Einstellungen"
            self.status_lbl.setText(
                (f"Tintenmenge Drucker (nach Linearisierung): max. {mx:.0f} % · "
                 f"{src} {til:.0f} %   ·   gelb = bis 20 % darunter, rot = darüber"))
            return
        if self.mode_combo.currentData() == "gamut" and getattr(self, "_gamut_stats", None):
            share, mx = self._gamut_stats
            txt = (f"Außerhalb Farbraum: {share:.1f}".replace(".", ",")
                   + f" % der Seite (ΔE00 > 3), max. ΔE00 {mx:.0f}")
            if share < 0.05:
                txt = "Außerhalb Farbraum: keine Stellen über ΔE00 3"
            self.status_lbl.setText(txt + "   ·   gelb = ΔE 3–6, rot = über 6")
            return
        # andere Ansicht: wieder die normale Statuszeile (nicht die von Farbraum/Farbauftrag)
        cur = self.status_lbl.text()
        if getattr(self, "_base_status", None) and cur.startswith(("Außerhalb Farbraum",
                                                                    "Tintenmenge Drucker")):
            self.status_lbl.setText(self._base_status)

    def _on_rendered(self, gen, res, qimg):
        if gen != self.render_gen:
            return
        self.result = res
        self.result_key = self._key()
        self.pending_dpi = None
        self.view.set_image(qimg, res.dpi)
        self._rebuild_modes([n for n, _ in res.separations])
        self._update_outline()                    # Schnittkonturen im Auszug (hängen am Ergebnis)
        if self._pin is not None:                 # z. B. anderes Profil: Messpunkt neu messen
            self._measure(*self._pin, pinned=True,
                          origin=getattr(self, "_pin_origin", "self"))
        dt = time.time() - self._render_started
        w, h = res.size
        prof = self.profile_combo.currentText().split("  [")[0]
        if res.printer_profile:
            prof += (" (Druckermodus · " + self.intents_text() + (
                " · Papiersimulation" if getattr(res, "paper_scale", None) is not None else "") + ")")
        else:
            prof += " · " + self.intents_text()
        if self.settings.simulate_paper:
            prof += " · Papierweiß simuliert"
        if not (self.settings.overprint_printer if res.printer_profile else self.settings.overprint_cmyk):
            prof += " · ohne Überdrucken"
        if self.annot_mode != "all":
            prof += " · " + ANNOT_STATUS[self.annot_mode]
        self._base_status = (f"Seite {self.page} · {prof} · {res.dpi:.0f} dpi "
                             f"({w}×{h} px) · {dt:.1f} s")
        self.status_lbl.setText(self._base_status)
        self._show_gamut_stats()
        # Bei größerem Zoom ggf. direkt nachschärfen
        self.view._dpi_timer.start()

    def _on_failed(self, gen, msg):
        if gen != self.render_gen:
            return
        self.pending_dpi = None
        self.status_lbl.setText("Rendering fehlgeschlagen")
        QMessageBox.warning(self, APP_NAME, msg)

    def _refresh_display(self):
        """Ansicht/Papierweiß geändert: nur die Darstellung neu berechnen."""
        if self.result is None:
            return
        res = self.result
        gen = self.render_gen
        profile = self.current_profile()
        mode = self.mode_combo.currentData()
        paper = self.settings.simulate_paper
        self._disp_req = getattr(self, "_disp_req", 0) + 1
        req = self._disp_req
        hit = self._cached_display(res, mode, paper)
        if hit is not None:                  # schon gerechnet: sofort zeigen
            self._gamut_stats = res.__dict__.get("_gstats")
            self._printer_tac_stats = res.__dict__.get("_tstats")
            self._on_display(gen, hit)
            return

        def work():
            if req != self._disp_req:        # inzwischen andere Ansicht gewählt
                return
            try:
                img = self._make_display(res, profile, mode, paper)
                if req == self._disp_req:
                    self.bridge.display_ready.emit(gen, img)
            except Exception:
                self.bridge.failed.emit(gen, traceback.format_exc())
        threading.Thread(target=work, daemon=True).start()

    def _on_display(self, gen, qimg):
        if gen == self.render_gen and self.result is not None:
            self.view.set_image(qimg, self.result.dpi)
            self._show_gamut_stats()

    def _on_mode(self, _i):
        self._refresh_display()
        self._update_outline()

    # =====================================================================
    # Umrissansicht
    # =====================================================================
    def cut_names(self):
        """Spotfarben der aktuellen Seite, die nach dem Namen Schnitt-/Stanzkonturen sind."""
        from .outline import is_cut_name
        res = self.result
        if res is None:
            return []
        return [n for n, _a in res.separations if n not in PROCESS and is_cut_name(n)]

    def outline_mode(self):
        """„outline“/„outline_proof“ (Umrissansicht) oder „cut“ (Auszug einer Schnitt-/Stanz-
        Spotfarbe bzw. „Auszug Spotfarben“: Konturen kräftig magenta über dem grauen Motiv)."""
        m = self.mode_combo.currentData()
        if m in ("outline", "outline_proof"):
            return m
        if m and (m == "spots" or m.startswith("sep:")):
            from .outline import is_cut_name
            if m == "spots" and self.cut_names() or m.startswith("sep:") and is_cut_name(m[4:]):
                return "cut"
        return None

    def _update_outline(self):
        mode = self.outline_mode()
        self.outline_legend.setVisible(bool(mode))
        if mode == "cut":
            self.outline_legend.setText(" <span style='color:#e6007e'>■</span> Schnitt/Stanze "
                                        "<span style='color:#ff2020'>■</span> doppelt ")
        else:
            self.outline_legend.setText(self._outline_legend_text)
        if not mode or not self.pdf_path:
            self.view.set_outline(None)
            return
        data = self.outline_data.get(self.page)
        if data is None:
            self.view.set_outline([], only=(mode == "outline"))
            self._start_outline(self.page)
            return
        self._show_outline(data, mode)

    def _show_outline(self, data, mode):
        if mode == "cut":
            m = self.mode_combo.currentData() or ""
            names = self.cut_names() if m == "spots" else [m[4:]]
            cut, dbl = QPainterPath(), QPainterPath()
            for n in names:
                cut.addPath(data.get("cut_by", {}).get(n, QPainterPath()))
                dbl.addPath(data.get("double_by", {}).get(n, QPainterPath()))
            self.view.set_outline([(cut, QColor(230, 0, 126), 2.6),
                                   (dbl, QColor(255, 32, 32, 200), 6.0)], only=False)
            return
        only = mode == "outline"
        base = QColor(30, 30, 30) if only else QColor(0, 80, 255, 210)
        img = QColor(120, 120, 120) if only else QColor(0, 80, 255, 160)
        layers = [(data["base"], base, 0.8), (data["images"], img, 0.8),
                  (data["spot"], QColor(255, 140, 0), 2.0),
                  (data.get("finish", QPainterPath()), QColor(0, 180, 200), 2.4),
                  (data["cut"], QColor(230, 0, 126), 2.6),
                  (data["double"], QColor(255, 32, 32, 200), 6.0)]
        self.view.set_outline(layers, only=only)
        if data.get("error"):
            self.status_lbl.setText("Umrisse: " + data["error"].splitlines()[0])

    def _reset_outlines(self):
        self.outline_gen += 1
        self.outline_data = {}
        self._outline_busy = set()

    def _start_outline(self, pno):
        if pno in self._outline_busy or not self.gs_path:
            return
        self._outline_busy.add(pno)
        gen = self.outline_gen
        path = self.pdf_path
        g = self.geoms[pno - 1]
        overlaps = (self.summary.get("overlaps") or {}).get(pno, {})
        hair = self.settings.hairline_mm
        self.status_lbl.setText(f"Umrisse für Seite {pno} werden berechnet …")

        def work():
            try:
                data = build_outline(self.outlines, path, pno, g, overlaps, hair)
            except Exception:
                data = None
                err = traceback.format_exc()
            else:
                err = None
            if data is None:
                from PySide6.QtGui import QPainterPath
                data = {k: QPainterPath() for k in ("base", "images", "spot", "cut", "finish",
                                                    "double")}
                data["geo"] = {}
                data["error"] = err or "Abgebrochen"
            self.bridge.outline_ready.emit(gen, pno, data)
        threading.Thread(target=work, daemon=True).start()

    def _on_outline_ready(self, gen, pno, data):
        if gen != self.outline_gen:
            return
        self._outline_busy.discard(pno)
        self.outline_data[pno] = data
        if pno == self.page and self.outline_mode():
            self._show_outline(data, self.outline_mode())
            if not data.get("error"):
                self.status_lbl.setText(f"Umrisse Seite {pno}: {data['n_paths']} Pfade"
                                        + (f", {data['n_spot']} in Spotfarbe" if data["n_spot"] else ""))

    def _printer_mode(self):
        if not hasattr(self, "profiles"):
            return False
        info = self.current_info()
        return info is not None and info.is_printer

    def _sync_overprint_btn(self):
        """Schaltfläche zeigt den Zustand des aktuellen Modus (CMYK bzw. Druckerprofil)."""
        printer = self._printer_mode()
        on = self.settings.overprint_printer if printer else self.settings.overprint_cmyk
        self.op_btn.blockSignals(True)
        self.op_btn.setChecked(on)
        self.op_btn.blockSignals(False)
        tip = "Überdrucken simulieren – "
        if printer:
            tip += ("Druckermodus (Standard aus: Ghostscript rechnet Überdrucken nur über CMYK, "
                    "Spotfarben werden dabei stumpfer)")
        else:
            tip += "CMYK-Modus (Standard an, wie im Druck); aus = zeigt, was ohne Überdrucken passiert"
        self.op_btn.setToolTip(tip)

    def _on_overprint(self, on):
        if self._printer_mode():
            self.settings.overprint_printer = on
        else:
            self.settings.overprint_cmyk = on
        self.settings.save()
        self.renderer.overprint_printer = self.settings.overprint_printer
        self.renderer.overprint_cmyk = self.settings.overprint_cmyk
        if self.pdf_path:
            self.result = None
            self.request_render()

    def _on_paper(self, on):
        if on == self.settings.simulate_paper:
            return
        self.settings.simulate_paper = on
        self.settings.save()
        t = self.status_lbl.text()
        if on and "Papierweiß simuliert" not in t and " · " in t:
            parts = t.split(" · ")
            parts.insert(2, "Papierweiß simuliert")
            self.status_lbl.setText(" · ".join(parts))
        elif not on:
            self.status_lbl.setText(t.replace(" · Papierweiß simuliert", ""))
        self._refresh_display()

    def _on_boxes(self, on):
        self.settings.show_boxes = on
        self.settings.save()
        self._draw_boxes()

    def _draw_boxes(self):
        if not self.geoms or not self.boxes_cb.isChecked():
            self.view.set_boxes([])
            return
        g = self.geoms[self.page - 1]
        items = [(g.rect_to_px(g.media, 72), QColor(150, 150, 150), Qt.SolidLine)]
        if g.has_bleed:
            items.append((g.rect_to_px(g.bleed, 72), QColor(40, 120, 255), Qt.DashLine))
        if g.has_trim:
            items.append((g.rect_to_px(g.trim, 72), QColor(20, 190, 80), Qt.SolidLine))
        self.view.set_boxes(items)

    def _update_actions(self):
        n = len(self.geoms)
        self.a_prev.setEnabled(self.page > 1)
        self.a_next.setEnabled(0 < self.page < n)
        self.btn_report.setEnabled(bool(self.findings))
        self.btn_recheck.setEnabled(bool(self.pdf_path))

    # =====================================================================
    # Densitometer
    # =====================================================================
    # =====================================================================
    # Fenster koppeln
    # =====================================================================
    def _trim_origin(self):
        g = self.geoms[self.page - 1]
        r = g.rect_to_px(g.trim, 72)
        return min(r[0], r[2]), min(r[1], r[3])

    def _on_link_toggled(self, on):
        """Synchron (Vergleich): gilt für beide Seiten."""
        self._link_on = bool(on)
        if not getattr(self, "_link_remote_toggle", False):
            self.link.send({"t": "link", "on": self._link_on})
        if on:
            self._link_last = None
            self._link_schedule()
        else:
            self._remote_cur = None
            self.view.set_remote_cursor(None, None)

    def _on_link_mode(self, on):
        self.settings.link_mode = bool(on)
        self.settings.save()
        if on:
            self._link_schedule()

    def _link_schedule(self):
        if self._link_on and not self._link_applying and self.geoms:
            self._link_timer.start()

    def _link_state(self):
        tx, ty = self._trim_origin()
        c = self.view.mapToScene(self.view.viewport().rect().center())
        return {"t": "view", "page": self.page, "scale": self.view.current_scale(),
                "fit": bool(self.view.fit_mode), "cx": c.x() - tx, "cy": c.y() - ty,
                "rot": self.view.rotation,
                "mode": self.mode_combo.currentData() if self.settings.link_mode else None}

    def _link_send_view(self):
        if not self._link_on or self._link_applying or not self.geoms:
            return
        st = self._link_state()
        last = getattr(self, "_link_last", None)
        if last is not None and all(
                (abs(st[k] - last[k]) < 0.5 if isinstance(st[k], float) else st[k] == last[k])
                for k in st):
            return
        self._link_last = st
        self.link.send(st)

    def _link_send_cursor(self, x, y):
        if not self._link_on or not self.geoms:
            return
        if x is None:
            self.link.send({"t": "cur", "x": None})
            return
        tx, ty = self._trim_origin()
        self.link.send({"t": "cur", "page": self.page, "x": x - tx, "y": y - ty})

    def _link_send_pin(self, x, y):
        if not self._link_on or not self.geoms:
            return
        if x is None:
            self.link.send({"t": "pin", "x": None})
            return
        tx, ty = self._trim_origin()
        self.link.send({"t": "pin", "page": self.page, "x": x - tx, "y": y - ty})

    def _on_mouse_left(self):
        if not self._pin:
            self._show_density(None)
        self._link_send_cursor(None, None)

    def _on_link_msg(self, msg):
        t = msg.get("t")
        if t == "link":                     # andere Seite schaltet Synchron
            on = bool(msg.get("on"))
            if on != self.link_btn.isChecked():
                self._link_remote_toggle = True
                try:
                    self.link_btn.setChecked(on)
                finally:
                    self._link_remote_toggle = False
            return
        if not self._link_on or not self.geoms:
            return
        if t == "hello":                    # neue Datei in der anderen Seite: Stand mitteilen
            self._link_last = None
            self._link_schedule()
            return
        self._link_applying = True
        try:
            if t == "view":
                self._link_apply_view(msg)
            elif t == "cur":
                self._link_apply_cursor(msg)
            elif t == "pin":
                if msg.get("x") is None:
                    self._clear_pin()
                elif msg.get("page") == self.page:
                    tx, ty = self._trim_origin()
                    self._set_pin(tx + msg["x"], ty + msg["y"])
        finally:
            self._link_applying = False
        if t == "view":
            self._link_last = self._link_state()

    def _link_apply_view(self, msg):
        page = int(msg.get("page") or 1)
        if page != self.page and 1 <= page <= len(self.geoms):
            self.goto_page(page)
        rot = int(msg.get("rot") or 0) % 360
        if rot != self.view.rotation:
            self.view.set_rotation(rot)
            self._on_zoom(self.view.current_scale())
        mode = msg.get("mode")
        if mode and mode != self.mode_combo.currentData():
            i = self.mode_combo.findData(mode)
            if i >= 0:
                self.mode_combo.setCurrentIndex(i)
        if msg.get("fit"):
            if not self.view.fit_mode:
                self.view.fit()
            return
        sc = float(msg.get("scale") or 0)
        if sc > 0 and abs(sc - self.view.current_scale()) > 1e-4 * sc:
            self.view.set_scale(sc)
        tx, ty = self._trim_origin()
        self.view.centerOn(tx + float(msg.get("cx", 0)), ty + float(msg.get("cy", 0)))

    def _link_apply_cursor(self, msg):
        if self.view.underMouse():          # eigene Maus hat Vorrang
            return
        if msg.get("x") is None or msg.get("page") != self.page:
            if self._remote_cur is not None:
                self._remote_cur = None
                self.view.set_remote_cursor(None, None)
            return
        tx, ty = self._trim_origin()
        x, y = tx + msg["x"], ty + msg["y"]
        self._remote_cur = (x, y)
        self.view.set_remote_cursor(x, y)
        g = self.geoms[self.page - 1]
        mx, my = g.view_point_mm(x, y, self.view.rotation)
        self.pos_lbl.setText(f"⇄ x {mx:.1f} mm   y {my:.1f} mm".replace(".", ","))
        # gekoppelt: die Messwerte schickt das Fenster mit dem Mauszeiger (eine Messwerte-Leiste)

    def _open_paths_now(self):
        """Geöffnete Datei(en) als Liste von Originalpfaden (Bilder: alle Bilder)."""
        if self.image_doc is not None:
            return [e.path for e in self.image_doc.entries]
        return [self.pdf_path] if self.pdf_path else []

    # =====================================================================
    # Vergleich in einem Fenster (zwei Seitenansichten, eine Werkzeugleiste)
    # =====================================================================
    def _win(self):
        """Das sichtbare Fenster (bei der rechten Vergleichsansicht B das Fenster von A)."""
        return self._host or self

    def _pane_letter(self):
        return "B" if self._host is not None else "A"

    def _make_pane_box(self, view):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.pane_hdr = QLabel()
        self.pane_hdr.setTextFormat(Qt.RichText)
        self.pane_hdr.setContentsMargins(8, 3, 8, 3)
        self.pane_hdr.setVisible(False)
        self.pane_hdr.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.pane_hdr.setMinimumWidth(40)
        self.pane_hdr.setToolTip("Klick in die Seite macht diese Ansicht aktiv – Werkzeugleiste, "
                                 "Profil und Preflight gelten dann für sie.")
        lay.addWidget(self.pane_hdr)
        lay.addWidget(view, 1)
        # Statuszeile je Seitenansicht (unter der Seite; im Vergleich beide auf einer Linie)
        self._sbar = QStatusBar()
        self._sbar.setSizeGripEnabled(False)
        lay.addWidget(self._sbar)
        return box

    def statusBar(self):
        """Eigene Statuszeile unter der Seite (nicht die des Hauptfensters)."""
        sb = self.__dict__.get("_sbar")
        return sb if sb is not None else super().statusBar()

    def _update_pane_header(self):
        win = self._win()
        if win._peer is None:
            self.pane_hdr.setVisible(False)
            return
        active = win._active is self
        name = os.path.basename(self.source_path() or "") if self.pdf_path else "(keine Datei)"
        prof = self.profile_combo.currentText().split("  [")[0]
        dark = QApplication.palette().color(QPalette.Window).lightness() < 128
        acc = "#3f7ad6" if dark else "#2b6cd4"
        mark = (f"&nbsp;&nbsp;<span style='color:{acc}'>● aktiv</span>" if active else "")
        self.pane_hdr.setText(f"<b>{self._pane_letter()}</b> &nbsp;{_esc(name)} · {_esc(prof)}{mark}")
        self.pane_hdr.setStyleSheet(
            f"QLabel {{ border-bottom: 2px solid {acc if active else 'transparent'}; }}")
        self.pane_hdr.setVisible(True)
        if active:
            win.setWindowTitle(self.windowTitle() if self is not win else win.windowTitle())

    def _on_cmp_btn(self, checked):
        win = self._win()
        if checked:
            win.start_compare(True)
        else:
            win.stop_compare()
        win._sync_cmp_btns()

    def _sync_cmp_btns(self):
        on = self._peer is not None
        for p in (self, self._peer):
            if p is None:
                continue
            p.cmp_btn.blockSignals(True)
            p.cmp_btn.setChecked(on)
            p.cmp_btn.blockSignals(False)
            p.link_btn.setEnabled(on)

    def start_compare(self, same=True):
        """Vergleich starten (oder rechts eine andere Datei laden): rechts dieselbe Datei
        (z. B. mit anderem Profil) oder eine andere Datei."""
        if same:
            paths = self._open_paths_now()
            if not paths:
                QMessageBox.information(self, APP_NAME, "Zuerst eine Datei öffnen.")
                self._sync_cmp_btns()
                return
        else:
            cur = self.source_path()
            start = os.path.dirname(cur) if cur else ""
            paths, _ = QFileDialog.getOpenFileNames(
                self, "Datei rechts im Vergleich öffnen", start,
                "PDF und Bilder (*.pdf *.jpg *.jpeg *.png *.tif *.tiff)")
            if not paths:
                self._sync_cmp_btns()
                return
        if self._peer is not None:                 # schon im Vergleich: rechts neu laden
            self._peer.open_paths(paths)
            self.set_active(self._peer)
            return
        B = MainWindow(host=self)
        self._peer = B
        w = max(self.split.width(), 400)
        self.split.addWidget(B.pane_box)
        self.split.setSizes([w // 2, w - w // 2])
        self._match_status_font(B.statusBar())
        self.addToolBarBreak()
        self.addToolBar(B.tb1)
        self.addToolBar(B.tb2)
        self.addDockWidget(Qt.RightDockWidgetArea, B.pf_dock)
        self.tabifyDockWidget(self.pf_dock, B.pf_dock)
        self._a_actions = [a for a in self.actions() if not a.shortcut().isEmpty()]
        self._b_actions = [a for a in B.actions() if not a.shortcut().isEmpty()]
        for a in self._b_actions:
            self.addAction(a)
        self.link.peer, B.link.peer = B.link, self.link
        self._sync_cmp_btns()
        B.open_paths(paths)
        self.set_active(self)
        self.link_btn.setChecked(True)
        self.statusBar().showMessage("Vergleich: Klick in eine Seite macht sie aktiv – "
                                     "Werkzeugleiste, Profil und Preflight gelten dann für sie. "
                                     "Esc beendet den Vergleich.", 6000)

    def stop_compare(self):
        B = self._peer
        if B is None:
            self._sync_cmp_btns()
            return
        if self._active is not self:
            self.set_active(self)
        self.link_btn.setChecked(False)
        self.link.peer = B.link.peer = None
        for a in getattr(self, "_b_actions", []):
            self.removeAction(a)
        for a in getattr(self, "_a_actions", []):
            a.setEnabled(True)
        for tb in (B.tb1, B.tb2):
            self.removeToolBarBreak(tb)
            self.removeToolBar(tb)
            tb.setParent(None)
        self.removeDockWidget(B.pf_dock)
        B.pf_dock.setParent(None)
        B.pane_box.setParent(None)

        self._peer = None
        self._active = self
        for c in (B.render_cancel, B.pf_cancel, getattr(B, "tac_cancel", None)):
            if c is not None:
                c.set()
        self.__dict__.setdefault("_old_panes", []).append(B)   # Threads laufen evtl. noch aus
        QTimer.singleShot(5000, lambda: self._drop_pane(B))
        self._sync_cmp_btns()
        self.tb1.setVisible(True)
        self.tb2.setVisible(True)
        self._update_pane_header()
        self._set_panel_visible(self.a_panel.isChecked())
        self._show_density(None)
        self._update_toolbar_wrap()

    def _match_status_font(self, sb):
        """Statuszeile von B: gleiche Schrift und Höhe wie die von A (B ist ein eigenes, nie
        angezeigtes Fenster – Schrift/Skalierung würde sonst davon abgeleitet)."""
        ref = self.statusBar()
        f = ref.font()
        sb.setFont(f)
        for w in sb.findChildren(QWidget):
            w.setFont(f)
        sb.setFixedHeight(ref.height() or ref.sizeHint().height())

    def _drop_pane(self, B):
        try:
            B.renderer.cleanup()
            B.deleteLater()
        except Exception:
            pass
        lst = self.__dict__.get("_old_panes", [])
        if B in lst:
            lst.remove(B)

    def set_active(self, pane):
        """Vergleich: Werkzeugleiste, Tastenkürzel, Preflight gelten für die aktive Seite."""
        B = self._peer
        if B is None:
            return
        self._active = pane
        for p in (self, B):
            on = p is pane
            p.tb1.setVisible(on)
            p.tb2.setVisible(on)
        for a in getattr(self, "_a_actions", []):
            a.setEnabled(pane is self)
        for a in getattr(self, "_b_actions", []):
            a.setEnabled(pane is B)
        self._apply_compare_panels(pane, pane.a_panel.isChecked())
        self._update_pane_header()
        B._update_pane_header()
        pane._update_toolbar_wrap()
        pane.view.setFocus()

    def _apply_compare_panels(self, pane, on):
        """Vergleich: Preflight der aktiven Seite, eine Messwerte-Leiste (rechts)."""
        B = self._peer
        for p in (self, B):
            p.a_panel.blockSignals(True)
            p.a_panel.setChecked(on)
            p.a_panel.blockSignals(False)
        self.pf_dock.setVisible(on and self._active is self)
        B.pf_dock.setVisible(on and self._active is B)
        self.dens_dock.setVisible(on)
        self.side_bar.setVisible(not on)
        B.dens_dock.setVisible(False)
        B.side_bar.setVisible(False)
        if self.settings.panel_visible != on:
            self.settings.panel_visible = on
            self.settings.save()

    def _win_shortcut(self, seq, fn):
        """Tastenkürzel unabhängig von der (evtl. ausgeblendeten) Schaltfläche."""
        a = QAction(self)
        a.setShortcut(seq)
        a.triggered.connect(fn)
        self.addAction(a)
        return a

    def _on_mouse(self, x, y):
        if not self.geoms:
            return
        g = self.geoms[self.page - 1]
        w, h = g.pixel_size(72)
        if not (0 <= x < w and 0 <= y < h):
            if self._pin is None:          # fixierte Messwerte stehen lassen
                self._show_density(None)
            self.pos_lbl.setText("")
            self._link_send_cursor(None, None)
            return
        self._link_send_cursor(x, y)
        if self._remote_cur is not None:
            self._remote_cur = None
            self.view.set_remote_cursor(None, None)
        # wie im Infofenster: ab der links oben sichtbaren Ecke des Endformats
        mx, my = g.view_point_mm(x, y, self.view.rotation)
        self.pos_lbl.setText(f"x {mx:.1f} mm   y {my:.1f} mm".replace(".", ","))
        self.pos_lbl.setToolTip("Mausposition ab Endformat (TrimBox) links oben, so wie die "
                                "Seite angezeigt wird (auch bei gedrehter Ansicht) – "
                                "negative Werte liegen im Beschnitt")
        if self.result is None or self._pin is not None:
            return
        self._measure(x, y)

    def _measure(self, x, y, pinned=False, origin="self"):
        if self.result is None:
            return
        if self._link_on and origin == "remote":
            return                    # gekoppelt: die Werte schickt das Fenster mit dem Cursor
        s = self.result.dpi / 72.0
        px, py = int(x * s), int(y * s)
        vals = self.result.values_at(px, py)
        self._show_density(vals, self._ink_split(px, py, vals), pinned, origin)

    def _set_pin(self, x, y):
        """Messwerte an dieser Stelle festhalten (Klick auf die Seite)."""
        self._pin = (x, y)
        self._pin_origin = "remote" if self._link_applying else "self"
        self.view.set_pin(x, y)
        self._measure(x, y, pinned=True, origin=self._pin_origin)
        if not self._link_applying:
            self._link_send_pin(x, y)

    def _clear_pin(self):
        if self._pin is None:
            return
        self._pin = None
        self.view.set_pin(None, None)
        self._show_density(None, origin="remote" if self._link_applying else "self")
        if not self._link_applying:
            self._link_send_pin(None, None)

    def _on_right_click(self, x, y):
        """Rechtsklick: Messwerte an dieser Stelle fixieren. Rechtsklick auf den fixierten
        Punkt oder außerhalb der Seite: wieder live."""
        if not self.geoms:
            return
        g = self.geoms[self.page - 1]
        w, h = g.pixel_size(72)
        if not (0 <= x < w and 0 <= y < h):
            self._clear_pin()
            return
        if self._pin is not None:
            tol = 6.0 / max(self.view.current_scale(), 1e-6)
            if abs(self._pin[0] - x) <= tol and abs(self._pin[1] - y) <= tol:
                self._clear_pin()
                return
        self._set_pin(x, y)

    def _on_escape(self):
        if self.a_text.isChecked():
            if self.view.has_text_selection():
                self.view.clear_text_selection()
            else:
                self.a_text.setChecked(False)
        elif self.a_zoom_tool.isChecked():
            self.a_zoom_tool.setChecked(False)
        elif getattr(self, "_ruler_on", False):
            self._ruler_on = False
            self.view.set_ruler(None)
            self.view.hide_snaps()
            self.status_lbl.setText("")
        elif self.view.mark_group.childItems() or self.tree.selectedItems():
            self._clear_selection()
        elif self._pin is not None or self._win()._peer is None:
            self._clear_pin()
        else:
            self._win().stop_compare()

    def _clear_selection(self):
        """Esc: Objektauswahl aufheben (Markierung, Preflight-Auswahl, Details)."""
        self._last_click = None
        self.view.set_marks([], focus=False)
        self.tree.blockSignals(True)
        self.tree.clearSelection()
        self.tree.setCurrentItem(None)
        self.tree.blockSignals(False)
        self.detail.clear()

    # ---------------------------------------------------------------------
    # Text markieren und kopieren
    # ---------------------------------------------------------------------
    def _on_zoom_tool(self, on):
        if on and self.a_text.isChecked():
            self.a_text.blockSignals(True)
            self.a_text.setChecked(False)
            self.a_text.blockSignals(False)
            self.view.clear_text_selection()
        self.view.set_tool("zoom" if on else ("text" if self.a_text.isChecked() else "hand"))

    def _on_text_tool(self, on):
        if on and self.a_zoom_tool.isChecked():
            self.a_zoom_tool.blockSignals(True)
            self.a_zoom_tool.setChecked(False)
            self.a_zoom_tool.blockSignals(False)
        if not on:
            self.view.clear_text_selection()
        self.view.set_tool("text" if on else "hand")
        if on:
            self.statusBar().showMessage("Textmodus: Ziehen markiert Text, Strg+C kopiert, "
                                         "Rechtsklick = Menü, Esc beendet", 5000)

    def _text_menu(self, global_pos):
        """Kontextmenü im Textmodus (rechte Maustaste) – wie in PageView."""
        m = QMenu(self)
        if self.view.has_text_selection():
            a = m.addAction("Kopieren", self.copy_text)
            a.setShortcut(QKeySequence.Copy)
        a = m.addAction("Alles markieren", self._select_all_text)
        a.setShortcut(QKeySequence.SelectAll)
        a = m.addAction("Text der Seite kopieren", self.copy_page_text)
        a.setShortcut(QKeySequence("Ctrl+Shift+C"))
        m.addSeparator()
        a = m.addAction("Textmodus beenden", lambda: self.a_text.setChecked(False))
        a.setShortcut(QKeySequence(Qt.Key_T))
        m.addSeparator()
        a = m.addAction("Seite einpassen", self.view.fit)
        a.setShortcut(QKeySequence("Ctrl+0"))
        for act in m.actions():          # Kürzel nur anzeigen, die Fensteraktionen lösen aus
            act.setShortcutContext(Qt.WidgetShortcut)
        m.exec(global_pos)

    def _page_words(self):
        if not self.pdf_path or not self.geoms:
            return []
        from .text import page_words
        return page_words(self.pdf_path, self.page, self.geoms[self.page - 1])

    def _set_clipboard(self, txt, what):
        if not txt:
            self.statusBar().showMessage(
                "Kein Text gefunden (z. B. Schrift in Pfade umgewandelt oder gescannte Seite).",
                5000)
            return
        QApplication.clipboard().setText(txt)
        n = len(txt.split())
        self.statusBar().showMessage(f"{what} kopiert ({n} Wörter)", 4000)

    def copy_text(self):
        if self.view.has_text_selection():
            self._set_clipboard(self.view.selected_text(), "Markierter Text")
        elif self.a_text.isChecked():
            self.statusBar().showMessage("Kein Text markiert – Strg+Umschalt+C kopiert den Text "
                                         "der ganzen Seite.", 4000)

    def _select_all_text(self):
        if not self.a_text.isChecked():
            return
        if not self.view.select_all_text():
            self._set_clipboard("", "")

    def copy_page_text(self):
        if self.pdf_path:
            self._set_clipboard(self.view.page_text(), "Text der Seite")

    def _load_snap_points(self):
        """Knotenpunkte der aktuellen Seite im Hintergrund lesen (Fangfunktion Messrechteck)."""
        self.view.set_snap_points(None, [])
        if not self.pdf_path or not self.geoms:
            return
        from .snap import frame_rects
        frames = frame_rects(self.geoms[self.page - 1])
        self.view.set_snap_points(None, frames)        # Rahmen sofort, Knoten folgen
        key = (self.pdf_path, self.page)
        cache = self.__dict__.setdefault("_snap_cache", {})
        if key in cache:
            self.view.set_snap_points(cache[key], frames)
            return
        path, pno, g = self.pdf_path, self.page, self.geoms[self.page - 1]

        def work():
            try:
                from .snap import page_nodes
                pts = page_nodes(path, pno, g)
            except Exception:
                return
            QTimer.singleShot(0, self, lambda: self._snap_ready(key, pts))
        threading.Thread(target=work, daemon=True).start()

    def _snap_ready(self, key, pts):
        cache = self.__dict__.setdefault("_snap_cache", {})
        if len(cache) > 20:
            cache.clear()
        cache[key] = pts
        if key == (self.pdf_path, self.page):
            from .snap import frame_rects
            self.view.set_snap_points(pts, frame_rects(self.geoms[self.page - 1]))

    def _on_ruler(self, x0, y0, x1, y1, done):
        """Messrechteck (Strg + Umschalt + Ziehen): Breite und Höhe in mm, wie angezeigt."""
        if not self.geoms:
            return
        g = self.geoms[self.page - 1]
        ax, ay = g.view_point_mm(x0, y0, self.view.rotation)
        bx, by = g.view_point_mm(x1, y1, self.view.rotation)
        bw, bh = abs(bx - ax), abs(by - ay)
        import math
        diag = math.hypot(bw, bh)
        fmt = lambda v: f"{v:.1f}".replace(".", ",")
        self.view.set_ruler((x0, y0, x1, y1), (f"{fmt(bw)} mm", f"{fmt(bh)} mm"))
        self._ruler_on = True
        self.status_lbl.setText(f"Messrechteck: Breite {fmt(bw)} mm × Höhe {fmt(bh)} mm   ·   "
                                f"Diagonale {fmt(diag)} mm   ·   links oben x {fmt(min(ax, bx))} "
                                f"y {fmt(min(ay, by))} mm   ·   rastet an Knotenpunkten ein "
                                f"(Alt = frei)   ·   Esc = ausblenden")

    def _printer_lut(self, intent=None, res=None):
        """(PrinterLut, Linearization|None) für das aktuelle Druckerprofil und den Intent
        (Standard: Intent des Renderings, bei getrennten Intents der für Nicht-RGB)."""
        res = res or self.result
        from .icclut import PrinterLut
        from .pmmlin import load as load_lin
        if intent is None:
            intent = getattr(res, "intent", 1)
        key = (res.printer_profile, intent)
        luts = self.__dict__.setdefault("_luts", {})
        if key not in luts:
            lut = PrinterLut(res.printer_profile, intent)
            lin = load_lin(res.printer_profile, lut.raw_names())
            if len(luts) > 6:
                luts.clear()
            luts[key] = (lut, lin)
        self._lut, self._lin = luts[key]
        return luts[key]

    @staticmethod
    def _ink_rows_for_lab(profile):
        """Funktion Lab -> [(Tinte, %, mit Linearisierung)] für ein Druckerprofil (Spotfarben-
        Preflight: womit das Profil die Farbe erzeugt)."""
        from .icclut import PrinterLut
        from .pmmlin import load as load_lin
        state = {}

        def rows(lab):
            if "lut" not in state:
                state["lut"] = PrinterLut(profile, 1)          # relativ farbmetrisch
                try:
                    state["lin"] = load_lin(profile, state["lut"].raw_names())
                except Exception:
                    state["lin"] = None
            lut, lin = state["lut"], state["lin"]
            dev = lut.lab_to_device(*lab)
            out = []
            for k, (n, v) in enumerate(zip(lut.channel_names(), dev)):
                if lin is None:
                    out.append((n, float(v) * 100, False))
                    continue
                parts = lin.split(k, v)
                if parts:
                    out += [(pn, q * 100, True) for pn, q in parts]
                else:
                    out.append((n, float(lin.ink(k, v)) * 100, True))
            return out
        return rows

    def _ink_split(self, px, py, source_vals=None):
        """Druckermodus: Tintenaufteilung an der Pixelposition.
        Gibt (Zeilen [(Name, %)], Linearization|None) zurück; mit Linearisierung aus der PMM
        sind die Werte echte Tintenmengen (inkl. Light-Tinten), sonst Profil-Kanalwerte."""
        res = self.result
        if res is None or not res.printer_profile or res.rgb is None:
            return None
        intent = None
        self._ink_cls = None
        cm = getattr(res, "cls_map", None)
        if cm is not None and 0 <= py < cm.shape[0] and 0 <= px < cm.shape[1]:
            from .render import lcms_intent
            ci = getattr(res, "cls_intents", None) or {}
            c = int(cm[py, px])
            self._ink_cls = (c, int(ci.get(c, 1)))
            if c in ci:
                intent = lcms_intent(ci[c])                 # Objektklasse an der Stelle
        try:
            lut, lin = self._printer_lut(intent)
        except Exception:
            return None
        names = lut.channel_names()
        def rows(dev):
            if lin is None:
                return [(n, float(v) * 100, None) for n, v in zip(names, dev)]
            out = []
            for k, (n, v) in enumerate(zip(names, dev)):
                parts = lin.split(k, v)
                if parts:          # jede Tinte einzeln (Light-Tinten getrennt, wie „Inspect Job“)
                    out += [(pn, q * 100, None) for pn, q in parts]
                else:
                    out.append((n, float(lin.ink(k, v)) * 100, None))
            return out

        if (source_vals is not None and all(v < 0.5 for _n, v in source_vals)
                and getattr(res, "paper_scale", None) is None):
            # In der Datei steht hier keine Farbe (alle Auszüge 0 %): Papier, keine Tinte
            return rows([0.0] * len(names)), lin
        try:
            from PIL import ImageCms
            from .iccgen import prophoto_path
            if res.rgb16 is not None:
                hh, ww = res.rgb16.shape[:2]
                if not (0 <= px < ww and 0 <= py < hh):
                    return None
                from .render import prophoto16_to_lab
                L, a, b = (float(v) for v in prophoto16_to_lab(res.rgb16[py, px]))
                return rows(lut.lab_to_device(L, a, b)), lin
            if getattr(self, "_lab_t", None) is None:
                self._lab_t = ImageCms.buildTransform(
                    ImageCms.getOpenProfile(prophoto_path(self.renderer._cache_dir)),
                    ImageCms.createProfile("LAB", 5000), "RGB", "LAB", 1)
            w, h = res.rgb.size
            if not (0 <= px < w and 0 <= py < h):
                return None
            lab = ImageCms.applyTransform(res.rgb.crop((px, py, px + 1, py + 1)),
                                          self._lab_t).getpixel((0, 0))
            L, a, b = lab[0] / 2.55, lab[1] - 128, lab[2] - 128
            # Papierweiß wird oben über die Auszüge erkannt; L 100 liegt in icclut auf dem
            # obersten Gitterpunkt. Keine Lab-Schwelle (fing helle Töne mit ab).
            return rows(lut.lab_to_device(L, a, b)), lin
        except Exception:
            return None

    def _printer_tac(self, res, src_tac):
        """Druckermodus mit PMM: echte Tintenmenge je Pixel (Summe nach Linearisierung)."""
        from PIL import ImageCms
        from .iccgen import prophoto_path
        lut, lin = self._printer_lut(None, res)
        step = 1
        if lin is None:
            return None
        rgb = res.rgb
        w, h = rgb.size
        f = min(1.0, (3e6 / max(w * h, 1)) ** 0.5)       # höchstens ~3 MP rechnen
        if res.rgb16 is not None:
            from .render import prophoto16_to_lab
            step = max(1, int(round(1 / f)))
            lab = prophoto16_to_lab(res.rgb16[::step, ::step])
            L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
        else:
            small = rgb if f >= 1.0 else rgb.resize((max(1, int(w * f)), max(1, int(h * f))),
                                                    Image.BILINEAR)
            t = ImageCms.buildTransform(
                ImageCms.getOpenProfile(prophoto_path(self.renderer._cache_dir)),
                ImageCms.createProfile("LAB", 5000), "RGB", "LAB", 1)
            raw = np.asarray(ImageCms.applyTransform(small, t))
            L = raw[..., 0].astype(np.float32) / 2.55
            ab = raw[..., 1:].view(np.int8).astype(np.float32)
            A, B = ab[..., 0], ab[..., 1]
        dev = lut.lab_to_device_array(L, A, B)
        cm = getattr(res, "cls_map", None)
        if cm is not None:
            # getrennte Intents: je Objektklasse die Tabelle ihres Intents
            from .render import lcms_intent
            ci = getattr(res, "cls_intents", None) or {}
            base = getattr(res, "intent", 1)
            if res.rgb16 is not None:
                cms = cm[::step, ::step]
            else:
                cms = np.asarray(Image.fromarray(cm).resize((L.shape[1], L.shape[0]), Image.NEAREST))
            cms = cms.ravel()[:dev.shape[0]]
            groups = {}
            for c in np.unique(cms).tolist():
                e = lcms_intent(ci.get(c, base))
                if e != base:
                    groups.setdefault(e, []).append(c)
            for e, cls in groups.items():
                lut2, _lin = self._printer_lut(e, res)
                m = np.isin(cms, cls)
                if m.any():
                    dev[m] = lut2.lab_to_device_array(np.ravel(L)[m], np.ravel(A)[m],
                                                      np.ravel(B)[m])
        tot = np.zeros(dev.shape[0], dtype=np.float32)
        for k in range(dev.shape[1]):
            tot += lin.ink(k, dev[:, k]).astype(np.float32)
        tot = tot.reshape(L.shape) * 100
        img = Image.fromarray(tot, "F")
        if img.size != (w, h):
            img = img.resize((w, h), Image.NEAREST)
        tot = np.asarray(img)
        if src_tac is not None and getattr(res, "paper_scale", None) is None:
            tot = np.where(src_tac < 0.5, 0.0, tot)      # Papier ohne Farbe: keine Tinte
        return tot

    def _dens_rows(self, n):
        """Stellt genau n Zeilen (Name, Wert) im Messwerte-Panel bereit."""
        grid = self.dens_grid
        while len(self._dens_labels) < n:
            r = len(self._dens_labels)
            a, b = QLabel(), QLabel()
            # Name darf umbrechen (lange Spotfarbennamen + Bibliotheksvermerk), der Wert
            # rechts behält immer seine volle Breite und wird nie abgeschnitten
            a.setWordWrap(True)
            a.setMinimumWidth(40)
            a.setTextFormat(Qt.RichText)
            b.setWordWrap(False)
            b.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            b.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(a, r, 0)
            grid.addWidget(b, r, 1)
            self._dens_labels.append((a, b))
        while len(self._dens_labels) > n:
            a, b = self._dens_labels.pop()
            for w in (a, b):
                grid.removeWidget(w)
                w.setParent(None)
                w.deleteLater()
        return self._dens_labels

    def _ersatz_cmyk_t(self, fam, profile, intent):
        """LittleCMS-Transformation Lab/RGB -> CMYK-Ausgabeprofil (für Ersatzfarben)."""
        from PIL import ImageCms
        key = (fam, profile, intent)
        cache = self.__dict__.setdefault("_ersatz_t", {})
        if key not in cache:
            src = (ImageCms.createProfile("LAB", 5000) if fam == "Lab"
                   else ImageCms.createProfile("sRGB"))
            cache[key] = ImageCms.buildTransform(src, ImageCms.getOpenProfile(profile),
                                                 "LAB" if fam == "Lab" else "RGB", "CMYK",
                                                 renderingIntent=int(intent))
        return cache[key]

    def _ersatz_rows(self, values):
        """Bibliothek aus (Schalter „PDF“): je Spotfarbe die Ersatzfarbe aus der PDF an der
        Messstelle – so druckt ein RIP, der den Namen nicht kennt.
        {Name: [Zeilen]}, Schlüssel None = Hinweise am Ende."""
        out = {}
        if getattr(self, "spot_lib_display", True):
            return out
        alts = getattr(self, "_doc_alts", {}) or {}
        mixes = getattr(self, "_doc_mixes", set()) or set()
        printer = self._printer_mode()
        gray = "<span style='color:gray'>↳ Ersatz {}</span>"
        f1 = lambda x: f"{x:.1f}".replace(".", ",")
        present = [(nm, v) for nm, v in values if nm not in PROCESS and v >= 0.05]
        vals = {}
        for nm, v in present:
            alt = alts.get(nm)
            if alt is None:
                continue
            fam, lut = alt
            vals[nm] = (fam, lut[int(round(min(max(v, 0), 100) / 100 * (len(lut) - 1)))])
        used_cmyk = used_other = False
        # DeviceN-Mischung: mehrere Farbmittel an dieser Stelle -> eine Zeile
        mix = [nm for nm, _v in present if nm in mixes and nm in vals and vals[nm][0] == "CMYK"]
        if len(mix) >= 2:
            rest = np.ones(4)
            for nm in mix:
                rest *= 1 - np.clip(np.asarray(vals[nm][1][:4], dtype=float), 0, 1)
            cm = (1 - rest) * 100
            out.setdefault(mix[-1], []).append((
                gray.format(f"CMYK Mischung ({len(mix)} Farben)"),
                " / ".join(f"{c:.0f}" for c in cm) + " %", False, False,
                "DeviceN-Mischung aus " + ", ".join(mix) + ": Ersatzwerte überlagert (Näherung – "
                "die Datei enthält dafür eine eigene Mischfunktion)."))
            used_cmyk = True
        else:
            mix = []
        for nm, (fam, val) in vals.items():
            if nm in mix:
                continue
            rows = out.setdefault(nm, [])
            tip = ("Ersatzfarbe aus der PDF (Tint-Transformation) an dieser Stelle – so druckt ein "
                   "RIP, der den Namen der Spotfarbe nicht in seiner Bibliothek findet.")
            if fam == "CMYK":
                used_cmyk = True
                rows.append((gray.format("CMYK"), " / ".join(f"{c * 100:.0f}" for c in val) + " %",
                             False, False, tip))
                continue
            used_other = True
            if fam == "Lab":
                txt = " / ".join(f1(x) for x in val)
            elif fam == "RGB":
                txt = " / ".join(f"{x * 255:.0f}" for x in val)
            else:
                txt = f"{val[0] * 100:.0f} %"
            label = {"Lab": "Lab", "RGB": "RGB", "Gray": "Grau"}.get(fam, fam)
            rows.append((gray.format(label), txt, False, False, tip))
            prof = self.current_profile()
            if not printer and prof:
                try:
                    from PIL import Image, ImageCms
                    if fam == "Lab":
                        px = Image.new("LAB", (1, 1), (int(round(min(max(val[0], 0), 100) * 2.55)),
                                                       int(round(val[1])) + 128,
                                                       int(round(val[2])) + 128))
                        t = self._ersatz_cmyk_t("Lab", prof, self.eff_intent())
                    else:
                        c = val if fam == "RGB" else (val[0],) * 3
                        px = Image.new("RGB", (1, 1), tuple(int(round(min(max(x, 0), 1) * 255))
                                                            for x in c))
                        t = self._ersatz_cmyk_t("RGB", prof, self.eff_intent())
                    cm = ImageCms.applyTransform(px, t).getpixel((0, 0))
                    rows.append(("<span style='color:gray'>&nbsp;&nbsp;&nbsp;→ im Ausgabeprofil</span>",
                                 " / ".join(f"{x / 2.55:.0f}" for x in cm) + " %", False, False,
                                 f"CMYK, die {_esc(self._profile_name(prof))} aus dieser Ersatzfarbe "
                                 f"macht ({INTENT_LABEL.get(self.eff_intent(), '')})."))
                except Exception:
                    pass
        notes = []
        if used_cmyk:
            _p, name, note = self.ersatz_ref()
            notes.append((f"<span style='color:gray'>Ersatz-CMYK über {_esc(name or '–')} "
                          f"({_esc(note)})</span>", "\x00span", False, False,
                          "Mit diesem Profil wird die CMYK-Ersatzfarbe gedruckt."))
        if used_other and printer:
            notes.append(("<span style='color:gray'>Lab/RGB-Ersatzfarben gehen direkt ins "
                          "Druckerprofil</span>", "\x00span", False, False, ""))
        if notes:
            out[None] = notes
        return out

    def _show_density(self, values, inks=None, pinned=False, origin="self"):
        """Messwerte anzeigen. Im Vergleich gibt es nur eine Messwerte-Leiste (rechts): sie zeigt
        die Seite unter dem Mauszeiger bzw. mit dem gesetzten Messpunkt; Messungen, die nur der
        Mauszeiger/Messpunkt der anderen Seite auslöst (origin „remote“), werden nicht gezeigt."""
        lines = self._density_lines(values, inks, pinned) if values else None
        win = self._win()
        if win._peer is None:
            self._render_density(lines)
            return
        if origin == "remote" and self._link_on:
            return
        win._render_density(lines, self._dens_label(self._pane_letter()))

    def _dens_label(self, who, name=None, prof=None):
        name = name if name is not None else (os.path.basename(self.source_path() or "")
                                              if self.pdf_path else "")
        prof = prof if prof is not None else self.profile_combo.currentText().split("  [")[0]
        return (f"<span style='color:gray'>{_esc(who)}: {_esc(name)}<br>{_esc(prof)}</span>")

    def _render_density(self, lines, header=None):
        if not lines:
            rows = self._dens_rows(2 if header else 1)
            k = 0
            if header:
                rows[0][0].setText(header)
                rows[0][0].setStyleSheet("")
                rows[0][0].setToolTip("")
                rows[0][1].setText("")
                k = 1
            rows[k][0].setText("Mauszeiger über die Seite bewegen,<br>um Farbwerte zu messen.")
            rows[k][0].setStyleSheet("color: gray;")
            rows[k][0].setToolTip("")
            rows[k][1].setText("")
            return
        if header:
            lines = [(header, "\x00span", False, False, "")] + list(lines)
        rows = self._dens_rows(len(lines))
        grid = self.dens_grid
        for r, ((a, b), (nm, val, _bold, red, tip)) in enumerate(zip(rows, lines)):
            span = val == "\x00span"           # Hinweiszeile über beide Spalten
            if span != bool(a.property("span")):
                grid.removeWidget(a)
                grid.addWidget(a, r, 0, 1, 2 if span else 1)
                a.setWordWrap(True)
                b.setVisible(not span)
                a.setProperty("span", span)
            if span:
                val = ""
            a.setText(nm)
            a.setStyleSheet("")
            a.setToolTip(tip)
            b.setToolTip(tip)
            b.setText(val.replace(".", ","))
            b.setStyleSheet(f"color: {LEVEL_COLOR[ERROR]};" if red else "")


    def _density_lines(self, values, inks=None, pinned=False):
        """Zeilen der Messwerte: [(Name, Wert-Text, fett, rot, Tooltip)]."""
        lines = []          # (Name, Wert-Text, fett, rot, Tooltip)
        if pinned:
            lines.append(("<span style='color:#e0a000'>⌖ Messpunkt fixiert</span>",
                          "<span style='color:gray'>Esc = live</span>", False, False,
                          "Rechtsklick auf die Seite fixiert die Messwerte an dieser Stelle "
                          "(erneuter Rechtsklick = anderer Punkt). Esc oder Rechtsklick auf "
                          "den Punkt: wieder dem Mauszeiger folgen."))
        if inks:
            inks, lin = inks
            if lin is not None:
                tip = ("Echte Tintenmenge laut PMM: Separation des Druckerprofils, danach die "
                       "Linearisierung der PMM – jede Tinte einzeln wie in „Inspect Job“. Das Total Ink "
                       "Limit der PMM gilt für diese Summe.")
                head = "<b>Drucker – Tinte laut PMM</b>"
            else:
                tip = ("Tintenaufteilung aus der Separation des Druckerprofils (B2A-Tabelle) – "
                       "ohne Linearisierung und Tintenlimits (kein PMM-Profil).")
                head = "<b>Drucker laut Profil</b>"
            res = self.result
            tip += "\n\nRendering Intents: " + self.intents_text() + "."
            if res is not None and self.proofing():
                pi = self.paper_info()
                tip += (" Absolut: " + (
                    "Der Papierton des Referenzprofils wird mit Tinte simuliert." if pi and pi[0]
                    else "Das Referenzpapier ist heller als das Medium – begrenzt auf das "
                         "Medienweiß, rechnet wie relativ." if pi else ""))
            lines.append((head, "", False, False, tip))
            kc = getattr(self, "_ink_cls", None)
            if kc is not None:
                from .render import CLS_NAMES
                lines.append((f"<span style='color:gray'>{_esc(CLS_NAMES.get(kc[0], ''))} · "
                              f"{INTENT_LABEL.get(kc[1], '')}</span>", "\x00span", False, False,
                              "Objektart an der Messstelle und ihr Rendering Intent ins "
                              "Druckerprofil (Einstellungen → Farbe → Rendering Intents)."))
            if res is not None and getattr(res, "paper_scale", None) is not None and \
                    (kc is None or kc[1] == 3):
                pi = self.paper_info()
                ref = pi[3] if pi and len(pi) > 3 else "Referenzprofil"
                ref += " · " + self.ref_note()
                lines.append((f"<span style='color:gray'>inkl. Papiersimulation {_esc(ref)}</span>",
                              "\x00span", False, False,
                              "Proofing (absolut): Das Referenzpapier ist dunkler oder bunter als "
                              "das Medium – dieser Papierton wird mit Tinte gedruckt und ist in den "
                              "Werten enthalten (auch auf unbedruckten Stellen)."))
            total = 0.0
            for nm, v, _parts in inks:
                total += v
                lines.append((nm, f"{v:5.1f} %", False, False, ""))
            til = lin.til if lin is not None else None
            if til:
                lines.append(("<b>Gesamt (Drucker)</b>",
                              f"<b>{total:5.1f} %</b> <span style='color:gray'>von "
                              f"{til:.0f} %</span>", True, total > til + 0.5, tip))
            else:
                lines.append(("<b>Gesamt (Drucker)</b>", f"<b>{total:5.1f} %</b>", True, False, tip))
            if any(n not in PROCESS and v >= 0.5 for n, v in values):
                lines.append(("<span style='color:#e0a000'>Spotfarbe – PrintFactory separiert "
                              "mit eigener Rezeptur, Werte können abweichen</span>", "\x00span",
                              False, False, ""))
            lines.append(("", "", False, False, ""))
            lines.append(("<b>CMYK (Referenzprofil)</b>", "", False, False,
                          "CMYK und Spotfarben der Datei, bezogen auf das Referenzprofil "
                          "(Output Intent bzw. ISO Coated v2)."))
        names = {"Cyan": "C", "Magenta": "M", "Yellow": "Y", "Black": "K"}
        tac = 0.0
        hidden = []
        ersatz = self._ersatz_rows(values)        # Bibliothek aus: Ersatzfarbe je Spotfarbe
        for nm, v in values:
            if nm in PROCESS:
                tac += v
            elif v < 0.05:                 # Spotfarben ohne Anteil an dieser Stelle ausblenden
                hidden.append(nm)
                continue
            label = names.get(nm, nm)
            if nm not in PROCESS:
                label = label.replace("&", "&amp;").replace("<", "&lt;")
                hit = self.spot_lib_map.get(nm)
                if hit and self._lib_lab_for(nm) is not None:
                    label += ("<br><span style='color:gray'>· Bibliothek"
                              + (" (ähnlicher Name)" if len(hit) > 3 and hit[3] else "")
                              + "</span>")
            lines.append((label, f"{v:5.1f} %", False, False, ""))
            lines += ersatz.get(nm, [])
        lines += ersatz.get(None, [])
        if hidden:
            lines.append((f"<span style='color:gray'>{len(hidden)} weitere Spotfarbe"
                          f"{'n' if len(hidden) > 1 else ''}</span>",
                          "<span style='color:gray'>0 %</span>", False, False,
                          "\n".join(hidden)))
        over = tac > self.settings.tac_limit and not inks
        lines.append(("<b>Gesamt (CMYK)</b>", f"<b>{tac:5.1f} %</b>", True, over, ""))
        return lines

    # =====================================================================
    # Preflight
    # =====================================================================
    def start_preflight(self):
        if not self.pdf_path:
            return
        if self.pf_cancel is not None:
            self.pf_cancel.set()
        cancel = threading.Event()
        self.pf_cancel = cancel
        gen = self.doc_gen
        path = self.pdf_path
        src_path = self.source_path()
        self.findings, self.tac = [], {}
        self.tree.clear()
        self.detail.clear()
        self.pf_status.setText("Prüfe …")
        self.pf_progress.setRange(0, len(self.geoms))
        self.pf_progress.setValue(0)
        self.pf_progress.show()

        def work():
            try:
                f, s = run_preflight(path, self.settings,
                                     progress=lambda i, n: self.bridge.preflight_progress.emit(gen, i, n),
                                     cancel=cancel, source_path=src_path)
                if not cancel.is_set():
                    self.bridge.preflight_done.emit(gen, f, s)
            except Exception:
                self.bridge.preflight_done.emit(gen, None, traceback.format_exc())
        threading.Thread(target=work, daemon=True).start()

    def _on_pf_progress(self, gen, i, n):
        if gen == self.doc_gen:
            self.pf_progress.setRange(0, max(n, 1))
            self.pf_progress.setValue(i)

    def _on_pf_done(self, gen, findings, summary):
        if gen != self.doc_gen:
            return
        if findings is None:
            self.pf_progress.hide()
            self.pf_status.setText("Prüfung fehlgeschlagen")
            self.detail.setPlainText(str(summary))
            return
        if self.image_doc is not None:
            findings = self._image_findings(findings)
        self.findings = findings
        self.summary = summary
        self._apply_profile_levels()
        self._reset_outlines()
        self._update_outline()
        self._fill_tree()
        self._update_actions()
        self.start_tac()

    def _image_findings(self, findings):
        """Bilddateien: PDF-spezifische Prüfungen (Dokument, Format, Schriften, Bildauflösung der
        Hülle) durch die Bild-Prüfungen ersetzen; Farben (RGB, Transparenz) bleiben."""
        from .preflight import Finding, CAT_DOC
        from .imagedoc import entry_findings
        lv = {"info": INFO, "warn": WARN, "error": ERROR}
        doc = self.image_doc
        n = len(doc.entries)
        out = []
        import re
        for f in findings:
            if f.category != "Farben":
                continue
            # „S. 3: …“ -> „Bild 3: …“ (ein Bild: ohne Nummer)
            f.title = re.sub(r"^S\. (\d+): ", (lambda m: f"Bild {m.group(1)}: ") if n > 1 else "",
                             f.title)
            out.append(f)
        out.append(Finding(INFO, CAT_DOC, f"{n} Bild{'er' if n > 1 else ''} geöffnet",
                           "Bilddateien werden für Softproof, Messwerte und Prüfung in eine PDF "
                           "verpackt (eine Seite je Bild, Seitengröße = Ausgabegröße). Die "
                           "Originaldateien bleiben unverändert.\n\n"
                           + "\n".join(f"{i + 1}. {e.path}" for i, e in enumerate(doc.entries[:50]))))
        for i, e in enumerate(doc.entries):
            for level, title, text in entry_findings(e, i, n, self.settings.img_ppi_warn,
                                                     self.settings.img_ppi_error):
                out.append(Finding(lv[level], "Bilder", title, text, page=i + 1))
        return out

    def start_tac(self):
        if not self.pdf_path or not self.gs_path:
            self.pf_progress.hide()
            return
        gen = self.doc_gen
        path = self.pdf_path
        out, cmyk_in, printer = self.render_plan()
        profile = self.current_profile()
        intent = self.eff_intent()
        cintent = self.eff_cmyk_intent()
        intents = self.intents()
        gray = self.gray()
        pscale = self.paper_scale()
        limit = self.settings.tac_limit
        ref_name = ""
        if printer:
            ref_name = next((i.description for i in list(self.doc_profiles) + list(self.profiles)
                             if i.path == out), os.path.basename(out) if out else "Ghostscript-Standard")
        geoms = list(self.geoms)
        paper = self.settings.simulate_paper
        summary = dict(self.summary) if self.summary else None
        spot_mode = self.settings.spot_mode
        pname = self.profile_combo.currentText().split("  [")[0]
        if getattr(self, "tac_cancel", None) is not None:
            self.tac_cancel.set()
        cancel = threading.Event()
        self.tac_cancel = cancel
        self.pf_progress.setRange(0, len(geoms))
        self.pf_progress.setValue(0)
        self.pf_progress.show()

        spot_alts = {n: (a[0], a[1][-1]) for n, a in (getattr(self, "_doc_alts", {}) or {}).items()}
        lib_map = dict(self.spot_lib_map)
        lib_mode = self.settings.spotlib_mode
        libs_loaded = bool(self.spot_libs)
        ref_prof, ref_pname, ref_note = self.ersatz_ref()
        if not ref_prof:
            ci = self.current_info()
            if ci is not None and ci.color_space == "CMYK":
                ref_prof, ref_pname, ref_note = ci.path, ci.description, "direkt im Ausgabeprofil"
        if self._printer_mode():
            if self.intents()["cmyk_vec"] == 3:
                pi = self.paper_info()
                ref_intent = ("CMYK absolut (Proofing): " + (
                    f"Papierton von {ref_pname} wird auf dem Medium mit Tinte simuliert"
                    if pi and pi[0] else
                    f"Papier von {ref_pname} heller als das Medium – begrenzt auf das Medienweiß"
                    if pi else "Medienweiß nicht lesbar – wie Produktion"))
            else:
                ref_intent = "CMYK " + INTENT_LABEL.get(self.eff_intent(), "relativ farbmetrisch")
        else:
            ref_intent = ("" if not self.settings.cmyk_input_profile else
                          "ins Ausgabeprofil " + INTENT_LABEL.get(self.eff_intent(), ""))
        has_oi = any(dp.source == "Output Intent der Datei" for dp in self.doc_profiles)
        mixes = set(getattr(self, "_doc_mixes", set()))
        inks = None
        info = self.current_info()
        if info is not None and info.is_printer and profile:
            inks = self._ink_rows_for_lab(profile)
        max_pages = 50
        skipped = max(0, len(geoms) - max_pages)
        geoms = geoms[:max_pages]

        def work():
            tac, thumbs = {}, {}
            if skipped:
                from .preflight import Finding
                tac[0] = Finding(INFO, CAT_TAC, f"Farbauftrag nur für Seite 1–{max_pages} gemessen",
                                 f"{skipped} weitere Seiten wurden aus Zeitgründen nicht "
                                 "gerendert. Einzelne Seiten lassen sich in der Ansicht "
                                 "„Farbauftrag (TAC)“ und mit den Messwerten prüfen.")
            for i, g in enumerate(geoms):
                if cancel.is_set():
                    return
                self.bridge.tac_progress.emit(gen, i, len(geoms))
                try:
                    dpi = min(g.dpi_for_pixels(3e6), 300)
                    res = self.renderer.render(path, i + 1, dpi, out, cmyk_in, intent,
                                               cancel_event=cancel, printer_profile=printer,
                                               paper_scale=pscale, cmyk_intent=cintent,
                                               intents=intents, gray=gray)
                    if res is None:
                        return
                    f = tac_findings(res, i + 1, limit)
                    if printer:
                        # Im Druckermodus regelt der RIP den Tintenauftrag (Tintenlimits der PMM)
                        if f.level in (ERROR, WARN):
                            f.level = INFO
                        f.detail += (f"\n\nDruckerprofil: Farbauftrag der Datei bezogen auf "
                                     f"{ref_name}. Nur zur Information – der tatsächliche "
                                     "Tintenauftrag wird vom RIP über die Tintenlimits und die "
                                     "Linearisierung der PMM geregelt.")
                    tac[i + 1] = f
                    self._blackop_tac(res, i + 1, g)
                    pv = self.proofer.proof_result(res, None, paper, getattr(res, "intent", intent),
                                                   self.renderer._cache_dir)
                    pv.thumbnail((600, 600))
                    thumbs[i + 1] = pv
                except Exception as e:
                    from .preflight import Finding
                    tac[i + 1] = Finding(WARN, CAT_TAC, f"S. {i + 1}: Farbauftrag nicht messbar",
                                         str(e)[-500:], page=i + 1)
            if profile and summary is not None:
                try:
                    labs = summary.get("spot_labs_object" if spot_mode == "object"
                                       else "spot_labs_colorants") or summary.get("spot_labs", {})
                    for k, f in enumerate(spot_gamut_findings(
                            labs, summary.get("spot_pages", {}), profile, pname,
                            alts=spot_alts, lib_map=lib_map, lib_mode=lib_mode,
                            ref_profile=ref_prof, ref_name=ref_pname, has_oi=has_oi,
                            ref_note=ref_note, ref_intent=ref_intent,
                            libs_loaded=libs_loaded, mixes=mixes, inks=inks)):
                        tac[f"spot{k}"] = f
                except Exception:
                    pass
            if not cancel.is_set():
                self.bridge.tac_done.emit(gen, tac, thumbs)
        threading.Thread(target=work, daemon=True).start()

    def _blackop_tac(self, res, pno, g):
        """„Schwarze Fläche überdruckt Inhalt“ mit dem Rendering prüfen: Farbauftrag innerhalb
        jeder schwarzen Fläche. Ändert der Untergrund ihn nicht (z. B. Tiefschwarz mit allen
        vier Farben überdruckt CMYK – dann wirkt Überdrucken nicht), entfällt die Fläche."""
        black = res.sep("Black")
        if black is None:
            return
        tac = res.tac(include_spots=True)
        k = black.astype(np.float32) / 2.55
        kmin = self.settings.blackop_k - 3
        s = res.dpi / 72.0
        h, w = tac.shape
        cm = MM_PER_PT / 10.0
        for fd in list(self.findings):
            if fd.kind != "blackop" or fd.page != pno or getattr(fd, "_tac_done", False):
                continue
            fd._tac_done = True
            keep, rows = [], []
            for bb in fd.boxes:
                x0, y0, x1, y1 = (v * s for v in g.rect_to_px(bb, 72))
                xa, xb = max(0, int(min(x0, x1)) + 2), min(w, int(max(x0, x1)) - 2)
                ya, yb = max(0, int(min(y0, y1)) + 2), min(h, int(max(y0, y1)) - 2)
                t = tac[ya:yb, xa:xb][k[ya:yb, xa:xb] >= kmin] if xb > xa and yb > ya else []
                if len(t) < 20:
                    keep.append(bb)          # nicht messbar: lieber melden
                    continue
                lo, hi = float(np.percentile(t, 1)), float(np.percentile(t, 99))
                if hi - lo >= 5:
                    keep.append(bb)
                    size = f"{(bb[2] - bb[0]) * cm:.1f} × {(bb[3] - bb[1]) * cm:.1f} cm"
                    rows.append(f"{size}: Farbauftrag {lo:.0f} % … {hi:.0f} % "
                                f"(Absatz {hi - lo:.0f} %)".replace(".", ","))
            base = fd.detail.split("\n\nFarbauftrag")[0]
            sizes = ", ".join(f"{(b[2] - b[0]) * cm:.1f} × {(b[3] - b[1]) * cm:.1f} cm"
                              .replace(".", ",") for b in keep[:5]) + (" …" if len(keep) > 5 else "")
            base = "\n".join(("Größe: " + sizes) if ln.startswith("Größe: ") and keep else ln
                              for ln in base.split("\n"))
            if keep:
                fd.boxes = keep
                fd.count = len(keep)
                fd.title = f"S. {pno}: Schwarze Fläche überdruckt Inhalt ({len(keep)}×)"
                if rows:
                    base += ("\n\nFarbauftrag in der schwarzen Fläche (aus dem Rendering, inkl. "
                             "Spotfarben):\n" + "\n".join(rows))
                fd.detail = base
            else:
                fd.level = INFO
                fd.title = f"S. {pno}: Schwarze Fläche überdruckend – ohne Auswirkung"
                fd.detail = (base + "\n\nIm Rendering ändert der Untergrund den Farbauftrag in "
                             "der schwarzen Fläche nicht (z. B. Tiefschwarz mit allen vier Farben "
                             "– Überdrucken wirkt dann nicht). Nur zur Information.")

    def _on_tac_done(self, gen, tac, thumbs):
        if gen != self.doc_gen:
            return
        if self.image_doc is not None:
            import re
            n = len(self.image_doc.entries)
            for f in tac.values():
                f.title = re.sub(r"^S\. (\d+): ",
                                 (lambda m: f"Bild {m.group(1)}: ") if n > 1 else "", f.title)
        self.tac = tac
        self.thumbs = thumbs
        self.pf_progress.hide()
        self._fill_tree()

    def _apply_profile_levels(self):
        """RGB-Einträge: mit Druckerprofil nur Info (der RIP rechnet RGB direkt ins
        Druckerprofil), mit CMYK-Offsetprofil Warnung."""
        info = self.current_info()
        printer = info is not None and info.is_printer
        for fd in self.findings:
            if not fd.rgb:
                continue
            if not hasattr(fd, "_base_detail"):
                fd._base_detail = fd.detail
            base = fd._base_detail.replace(
                "\nWird bei der Ausgabe nach CMYK umgerechnet – das Ergebnis hängt von der "
                "Druckerei bzw. dem RIP ab. Softproof prüfen.", "")
            if printer and fd.rgb == "icc":
                fd.level = INFO
                fd.detail = (base + "\nDruckerprofil: Der RIP rechnet RGB mit dem eingebetteten "
                             "Profil direkt in das Druckerprofil um – oft mit größerem Farbraum "
                             "als über CMYK. Nur zur Information.")
            elif printer:
                fd.level = INFO
                fd.detail = (base + "\nOhne eingebettetes Profil (DeviceRGB): Der RIP nimmt sein "
                             "Standard-RGB-Profil an (meist sRGB). War das Bild z. B. in Adobe RGB "
                             "angelegt, werden die Farben anders umgerechnet als gedacht.")
            else:
                fd.level = WARN
                fd.detail = fd._base_detail

    def all_findings(self):
        return list(self.findings) + list(self.tac.values())

    def _fill_tree(self):
        self.tree.clear()
        fs = sort_findings(self.all_findings())
        if not fs:
            return
        n_err = sum(f.level == ERROR for f in fs)
        n_warn = sum(f.level == WARN for f in fs)
        if n_err:
            self.pf_status.setText(f"⛔ {n_err} Fehler, {n_warn} Warnung(en)")
            self.pf_status.setStyleSheet(f"color: {LEVEL_COLOR[ERROR]};")
        elif n_warn:
            self.pf_status.setText(f"⚠ {n_warn} Warnung(en)")
            self.pf_status.setStyleSheet(f"color: {LEVEL_COLOR[WARN]};")
        else:
            self.pf_status.setText("✓ Keine Probleme gefunden")
            self.pf_status.setStyleSheet(f"color: {LEVEL_COLOR[OK]};")
        if self.pf_progress.isVisible():
            self.pf_status.setText(self.pf_status.text() + "  (Farbauftrag wird gemessen …)")
        only = self.only_problems.isChecked()
        for cat in CATEGORIES:
            items = [f for f in fs if f.category == cat]
            if only:
                items = [f for f in items if f.level in (ERROR, WARN)]
            if not items:
                continue
            worst = min(items, key=lambda f: LEVEL_ORDER[f.level]).level
            ne = sum(f.level == ERROR for f in items)
            nw = sum(f.level == WARN for f in items)
            extra = []
            if ne:
                extra.append(f"{ne} Fehler")
            if nw:
                extra.append(f"{nw} Warn.")
            top = QTreeWidgetItem([cat + (f"  ({', '.join(extra)})" if extra else "")])
            top.setIcon(0, dot_icon(LEVEL_COLOR[worst]))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.tree.addTopLevelItem(top)
            for fd in items:
                it = QTreeWidgetItem([fd.title])
                it.setIcon(0, dot_icon(LEVEL_COLOR[fd.level], 10))
                it.setData(0, Qt.UserRole, fd)
                it.setToolTip(0, fd.title)
                top.addChild(it)
            top.setExpanded(worst in (ERROR, WARN) or cat == "Dokument")

    def _on_finding(self, item, _prev):
        if item is None:
            return
        fd = item.data(0, Qt.UserRole)
        if fd is None:
            self.detail.clear()
            return
        txt = f"<b>{LEVEL_TXT[fd.level]}:</b> {fd.title}<br><br>" + \
              fd.detail.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
        if fd.page:
            txt += f"<br><br><span style='color:gray'>Seite {fd.page}</span>"
        if fd.kind == "annots":
            txt += "<br><br>" + self._annot_switch_html()
        self.detail.setHtml(txt)
        if fd.page_boxes:
            # seitenübergreifend (z. B. Schriften): aktuelle Seite, sonst erste Seite mit Treffern
            if self.page not in fd.page_boxes:
                self.goto_page(min(fd.page_boxes))
            pages = sorted(fd.page_boxes)
            if len(pages) > 1:
                txt += (f"<br><span style='color:gray'>Markiert auf Seite {self.page} – "
                        f"vorkommend auf Seite(n) {', '.join(map(str, pages[:20]))}"
                        f"{' …' if len(pages) > 20 else ''}</span>")
                self.detail.setHtml(txt)
        elif fd.page and fd.page != self.page:
            self.goto_page(fd.page)
        rects = self._finding_rects(fd, self.page)
        # Format-Infos nicht als Markierung hervorheben (nur Boxen)
        if fd.category == "Format & Beschnitt":
            rects = []
        objs = self._objects_for_finding(fd, rects)
        self._last_click = None
        if len(objs) == 1:
            # genau ein Objekt: volle Objekt-Infos wie beim Klick ins Dokument
            obj, R = objs[0]
            from .objinfo import object_html
            txt += (f"<hr><b style='font-size:110%'>{obj['kind']}</b><br>"
                    + object_html(obj, self.geoms[self.page - 1], self.summary.get("image_uses"),
                                  self.summary.get("layers", False), self.view.rotation))
            self.detail.setHtml(txt)
            if not any(_iou(_grow(r, 1.5), _grow(R, 1.5)) >= 0.6 for r in rects):
                rects = rects + [R]
        elif len(objs) > 1:
            if fd.kind == "annots":
                import html as _h
                items = "".join(f"<li>{_h.escape(o['kind'])}</li>" for o, _ in objs)
                txt += (f"<hr><b>{len(objs)} Anmerkungen</b> auf Seite {self.page} markiert:"
                        f"<ul style='margin:2px 0'>{items}</ul>Klick auf eine Markierung im "
                        "Dokument zeigt die Details.")
            else:
                txt += (f"<hr><b>{len(objs)} Objekte</b> auf Seite {self.page} markiert – "
                        "Klick auf eine Markierung im Dokument zeigt die Details des Objekts.")
            self.detail.setHtml(txt)
            if fd.category != CAT_TAC:
                rects = [R for _, R in objs]
        self.view.set_marks(rects)

    # ---------------------------------------------------------------------
    # Anmerkungen ein-/ausblenden (nur Anzeige – simuliert die RIP-Einstellung)
    # ---------------------------------------------------------------------
    def _visible_annots(self, pno):
        lst = (self.summary.get("annots") or {}).get(pno, [])
        if self.annot_mode == "none":
            return []
        if self.annot_mode == "noforms":
            return [o for o in lst if o.get("subtype") != "Widget"]
        return lst

    def _annot_switch_html(self):
        parts = []
        for mode, label in ANNOT_MODES:
            if mode == self.annot_mode:
                parts.append(f"<b>{label}</b>")
            else:
                parts.append(f"<a href='pv:annots/{mode}'>{label}</a>")
        return ("Anzeige: " + " · ".join(parts) +
                " <span style='color:gray'>(Taste A wechselt)</span>")

    def set_annot_mode(self, mode):
        if mode == self.annot_mode or not self.pdf_path:
            return
        self.annot_mode = mode
        self.renderer.annot_mode = mode
        self.result = None
        self.request_render()
        msg = "Anmerkungen: " + dict(ANNOT_MODES)[mode]
        self.statusBar().showMessage(msg, 4000)
        it = self.tree.currentItem()
        fd = it.data(0, Qt.UserRole) if it is not None else None
        if fd is not None and fd.kind == "annots":
            self._on_finding(it, None)

    def cycle_annot_mode(self):
        if not self.pdf_path:
            return
        if not any((self.summary.get("annots") or {}).values()):
            self.statusBar().showMessage("Die Datei enthält keine Anmerkungen.", 4000)
            return
        order = [m for m, _ in ANNOT_MODES]
        self.set_annot_mode(order[(order.index(self.annot_mode) + 1) % len(order)])

    def _on_detail_link(self, url):
        u = url.toString()
        if u.startswith("pv:annots/"):
            self.set_annot_mode(u.split("/", 1)[1])
        else:
            QDesktopServices.openUrl(url)

    def _objects_for_finding(self, fd, rects):
        """Objekte der aktuellen Seite, auf die sich ein Preflight-Eintrag bezieht."""
        if fd.kind == "annots" and self.geoms:
            g = self.geoms[self.page - 1]
            return [(o, g.rect_to_px(o["bbox"], 72))
                    for o in (self.summary.get("annots") or {}).get(self.page, [])]
        if fd.category in ("Format & Beschnitt", "Dokument", CAT_TAC) or not self.geoms:
            return []
        from .preflight import _font_key
        g = self.geoms[self.page - 1]
        objs = (self.summary.get("objects") or {}).get(self.page, [])
        out = []
        if fd.category == "Schriften":
            name = fd.title.split(" (")[0].split(" – ")[0]
            fk = _font_key(name)
            for o in objs:
                if o["kind"] == "Text" and o.get("font") and _font_key(o["font"]) == fk:
                    out.append((o, g.rect_to_px(o["bbox"], 72)))
            return out
        if not rects:
            return []
        grown = [_grow(r, 1.5) for r in rects]
        for o in objs:
            R = g.rect_to_px(o["bbox"], 72)
            GR = _grow(R, 1.5)
            if any(_iou(r, GR) >= 0.6 for r in grown):
                out.append((o, R))
                continue
            if o["kind"] == "Text":
                # Textstücke eines Eintrags, die im Textobjekt liegen
                for r in rects:
                    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                    if R[0] <= cx <= R[2] and R[1] <= cy <= R[3] and \
                            (r[2] - r[0]) * (r[3] - r[1]) <= (R[2] - R[0]) * (R[3] - R[1]) * 1.5:
                        out.append((o, R))
                        break
        return out

    def _finding_rects(self, fd, pno):
        """Markierungsrechtecke eines Eintrags auf Seite pno (Szenenkoordinaten)."""
        if not self.geoms or not (1 <= pno <= len(self.geoms)):
            return []
        g = self.geoms[pno - 1]
        rects = [g.rect_to_px(b, 72) for b in fd.boxes_on(pno) if b]
        if fd.px_boxes and fd.px_dpi and fd.page == pno:
            s = 72.0 / fd.px_dpi
            rects += [(x0 * s, y0 * s, x1 * s, y1 * s) for x0, y0, x1, y1 in fd.px_boxes]
        return rects

    # =====================================================================
    # Objekt im Dokument anklicken -> Einträge im Preflight markieren
    # =====================================================================
    def _on_view_clicked(self, x, y):
        if not self.geoms:
            return
        scale = max(self.view.current_scale(), 1e-6)
        tol = 3.0 / scale                                     # 3 Bildschirmpixel
        g = self.geoms[self.page - 1]
        objs = (self.summary.get("objects") or {}).get(self.page, [])

        # Alle Objekte unter dem Mauszeiger, oberstes (zuletzt gezeichnetes) zuerst
        cands = []
        odata = self.outline_data.get(self.page) if self.outline_mode() else None
        geo = odata.get("geo", {}) if odata and odata.get("n_objects") == len(objs) else None
        # Anmerkungen liegen über dem Seiteninhalt -> zuerst
        from .annots import hit as annot_hit
        to_px = lambda px, py: g.pdf_to_px(px, py, 72)
        for o in reversed(self._visible_annots(self.page)):
            r = g.rect_to_px(o["bbox"], 72)
            if r[0] - tol <= x <= r[2] + tol and r[1] - tol <= y <= r[3] + tol \
                    and annot_hit(o, x, y, to_px, tol * 1.7):
                cands.append((o, r))
        skip_strokes = bool(QApplication.keyboardModifiers() & Qt.AltModifier)
        px_per_pt = abs(g.pdf_to_px(1, 0, 72)[0] - g.pdf_to_px(0, 0, 72)[0]) or 1.0
        for i in range(len(objs) - 1, -1, -1):
            o = objs[i]
            stroke_only = o.get("kind") == "Kontur (Linie)"
            if stroke_only and skip_strokes:
                continue                                  # Alt+Klick: Konturen überspringen
            r = g.rect_to_px(o["bbox"], 72)
            if r[0] - tol <= x <= r[2] + tol and r[1] - tol <= y <= r[3] + tol:
                if stroke_only and o.get("sgeo") and (geo is None or i not in geo):
                    # reine Kontur: nur auf der Linie treffen (± 3 px + halbe Linienbreite)
                    half = (o.get("lw_mm") or 0) / 25.4 * 72 / 2 * px_per_pt
                    dist = min(_seg_dist(x, y, [to_px(*p) for p in pts], closed)
                               for closed, pts in o["sgeo"])
                    if dist > tol + half:
                        continue
                if geo is not None and i in geo:
                    # Umrissansicht: Pfade nur auf der Linie treffen
                    dist = min(_seg_dist(x, y, pts, closed) for closed, pts in geo[i])
                    if dist > tol * 1.7:
                        continue
                    o = dict(o, _geo=geo[i])
                cands.append((o, r))
        cands = [(o, r) for o, r in cands if self._visible_in_view(o, x, y, r, tol)]
        if not cands:
            self._click_findings_only(x, y, tol)
            return

        idx = 0
        if self._last_click is not None:
            lx, ly, lpage, lidx, lcount = self._last_click
            if (lpage == self.page and abs(lx - x) <= 3 * tol and abs(ly - y) <= 3 * tol
                    and lcount == len(cands)):
                idx = (lidx + 1) % len(cands)
        self._last_click = (x, y, self.page, idx, len(cands))
        obj, R = cands[idx]

        selected = self._findings_for_object(obj, R, x, y)
        self._select_findings(selected)
        self.view.set_marks([R], focus=False)
        self._show_object_info(obj, selected, idx, len(cands), g)

    def _findings_for_object(self, obj, R, x, y):
        from .preflight import _font_key
        from .objinfo import object_colors
        if obj.get("annot"):
            return [fd for fd in self.all_findings() if fd.kind == "annots"]
        area_r = max((R[2] - R[0]) * (R[3] - R[1]), 1e-6)
        selected = []
        for fd in self.all_findings():
            if fd.category in ("Format & Beschnitt", "Dokument"):
                continue
            for r in self._finding_rects(fd, self.page):
                if fd.category == CAT_TAC:
                    if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                        selected.append(fd)
                        break
                    continue
                if fd.category == "Schriften":
                    continue
                if _iou(_grow(r, 1.5), _grow(R, 1.5)) >= 0.6:
                    selected.append(fd)
                    break
                # kleine Einträge (z. B. Textstücke), die im Objekt liegen
                cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                ar = (r[2] - r[0]) * (r[3] - r[1])
                if (obj["kind"] == "Text" and R[0] <= cx <= R[2] and R[1] <= cy <= R[3]
                        and ar <= area_r * 1.5):
                    selected.append(fd)
                    break
        # Schrift-Eintrag zum Textobjekt
        if obj["kind"] == "Text" and obj.get("font"):
            fk = _font_key(obj["font"])
            for fd in self.all_findings():
                if fd.category == "Schriften" and fd not in selected:
                    name = fd.title.split(" (")[0].split(" – ")[0]
                    if _font_key(name) == fk:
                        selected.append(fd)
        # Spotfarben des Objekts -> zugehörige Einträge (Verwendung, Farbraum, Mehrfachdefinition)
        names = set()
        for col in object_colors(obj):
            names.update(n for n in (col[3] or ()) if n not in ("Cyan", "Magenta", "Yellow", "Black"))
        for t in (f.title for f in selected):
            if "„" in t and "“" in t:
                names.add(t.split("„", 1)[1].split("“", 1)[0])
        if names:
            for fd in self.all_findings():
                if (fd not in selected and fd.page in (None, self.page)
                        and any(f"„{n}“" in fd.title for n in names)):
                    selected.append(fd)
        return selected

    def _finding_html(self, fd):
        det = fd.detail.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
        return f"<b>{LEVEL_TXT[fd.level]}:</b> {fd.title}<br><span>{det}</span>"

    def _show_object_info(self, obj, selected, idx, count, geom):
        from .objinfo import object_html
        head = f"<b style='font-size:110%'>{obj['kind']}</b>"
        if count > 1:
            head += (f" <span style='color:gray'>· Objekt {idx + 1} von {count} an dieser "
                     f"Stelle – erneut klicken für das darunterliegende · Alt+Klick überspringt "
                     f"Konturen</span>")
        body = object_html(obj, geom, self.summary.get("image_uses"),
                           self.summary.get("layers", False), self.view.rotation)
        parts = [head, body]
        if obj.get("annot"):
            parts.append(self._annot_switch_html())
        if selected:
            parts.append("<hr><b>Preflight-Einträge zu diesem Objekt</b>")
            parts += [self._finding_html(f) for f in selected]
        else:
            parts.append("<hr><span style='color:gray'>Keine Preflight-Einträge zu diesem "
                         "Objekt.</span>")
        self.detail.setHtml("<br>".join(parts))
        if not self.panel_visible():
            self.statusBar().showMessage(
                f"{obj['kind']} – {len(selected)} Preflight-Eintrag/-Einträge "
                "(Details im Preflight-Bereich, F9)", 8000)

    def _click_findings_only(self, x, y, tol):
        """Kein Objekt getroffen (z. B. leere Stelle): ggf. Farbauftrags-Bereich zeigen."""
        hits = []
        for fd in self.all_findings():
            if fd.category != CAT_TAC:
                continue
            for r in self._finding_rects(fd, self.page):
                if r[0] - tol <= x <= r[2] + tol and r[1] - tol <= y <= r[3] + tol:
                    hits.append(fd)
                    break
        self._last_click = None
        if hits:
            self._select_findings(hits)
            self.detail.setHtml("<br><br>".join(self._finding_html(f) for f in hits))
            return
        self.tree.blockSignals(True)
        self.tree.clearSelection()
        self.tree.blockSignals(False)
        self.view.set_marks([], focus=False)
        self.detail.setHtml("<span style='color:gray'>An dieser Stelle liegt kein Objekt.</span>")

    def _select_findings(self, fds):
        self.tree.blockSignals(True)
        self.tree.clearSelection()
        first = None
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                it = top.child(j)
                if any(it.data(0, Qt.UserRole) is f for f in fds):
                    top.setExpanded(True)
                    it.setSelected(True)
                    if first is None:
                        first = it
        if first is not None:
            self.tree.setCurrentItem(first, 0, QItemSelectionModel.NoUpdate)
            self.tree.scrollToItem(first)
        self.tree.blockSignals(False)

    # =====================================================================
    # Bericht, Einstellungen
    # =====================================================================
    def save_report(self):
        if not self.findings:
            return
        base = os.path.splitext(self.source_path() if self.image_doc is None or
                                len(self.image_doc.entries) == 1 else
                                self.image_doc.entries[0].path)[0] + "_preflight.html"
        p, _ = QFileDialog.getSaveFileName(self, "Bericht speichern", base, "HTML (*.html)")
        if not p:
            return
        html = build_html(self.source_path() or self.pdf_path, self.all_findings(), self.summary,
                          self.profile_combo.currentText(), self.settings, self.thumbs)
        with open(p, "w", encoding="utf-8") as f:
            f.write(html)
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def open_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            old = (self.settings.cmyk_input_profile, tuple(sorted(self.intents().items())),
                   self.gray(), self.settings.ghostscript)
            dlg.apply()
            self._after_settings()
            other = self._peer or self._host
            if other is not None:               # Einstellungen gelten für beide Seiten
                other.settings = Settings.load()
                other._after_settings()

    def _after_settings(self):
        self._disp_rev = getattr(self, "_disp_rev", 0) + 1     # Darstellungs-Zwischenspeicher verwerfen
        if True:
            self.paper_btn.blockSignals(True)
            self.paper_btn.setChecked(self.settings.simulate_paper)
            self.paper_btn.blockSignals(False)
            self._sync_overprint_btn()
            self.set_theme(self.settings.theme)
            self.gs_path, self.gs_problem = find_ghostscript(self.settings.ghostscript)
            self.renderer.cleanup()
            self.renderer = GhostscriptRenderer(self.gs_path, self.settings.spot_mode,
                                            self.settings.black_point_comp,
                                            self.settings.overprint_printer,
                                            self.settings.overprint_cmyk)
            self.renderer.annot_mode = self.annot_mode
            self._load_spot_libs()
            if self.pdf_path:
                try:
                    with pikepdf.open(self.pdf_path) as pdf:
                        self._map_doc_spots(pdf)
                except Exception:
                    pass
            self.outlines.gs = self.gs_path
            self._lab_t = None
            self._luts = {}
            self._update_monitor()
            self.proofer = Proofer()
            self._load_profiles()
            self.result = None
            if self.pdf_path:
                self.request_render()
                self.start_preflight()
            if not self.gs_path:
                self._gs_missing()

    def _gs_missing(self):
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Warning)
        box.setTextFormat(Qt.RichText)
        problem = getattr(self, "gs_problem", None) or "Ghostscript wurde nicht gefunden."
        box.setText(f"<b>{problem}</b><br><br>"
                    "ProofView braucht ein aktuelles Ghostscript für das farbverbindliche Rendering. "
                    "Bitte die 64-Bit-Version (AGPL) installieren:<br>"
                    "<a href='https://ghostscript.com/releases/gsdnld.html'>"
                    "ghostscript.com/releases/gsdnld.html</a><br><br>"
                    "Danach ProofView neu starten oder den Pfad unter "
                    "Einstellungen → System angeben.")
        box.exec()

    def about(self):
        gv = gs_version(self.gs_path) if self.gs_path else "nicht gefunden"
        mon = self.monitor if isinstance(self.monitor, str) else (
            "Windows-Monitorprofil" if self.monitor is not None else "sRGB (kein Monitorprofil gefunden)")
        QMessageBox.about(self, APP_NAME,
                          f"<b>{APP_NAME} {__version__}</b><br>"
                          "PDF-Viewer mit Softproof und Preflight<br><br>"
                          f"Ghostscript: {gv}<br>{self.gs_path or ''}<br><br>"
                          f"Monitorprofil: {mon}<br><br>"
                          "<b>Bedienung</b><br>"
                          "Strg + Mausrad: Zoom · Ziehen: Verschieben<br>"
                          "Klick auf Objekt: Eigenschaften und zugehörige Preflight-Einträge "
                          "(erneut klicken = darunterliegendes Objekt · reine Konturen nur auf der Linie · "
                          "Alt+Klick überspringt Konturen · Esc hebt die Auswahl auf)<br>"
                          "Lupe: Strg + Rahmen ziehen oder Taste Z · Alt+Klick verkleinert · Esc beendet<br>"
                          "Text: Taste T, ziehen markiert · Strg+C kopiert · Rechtsklick = Menü · "
                          "Strg+Umschalt+C Text der Seite<br>"
                          "Messrechteck: Strg + Umschalt + Ziehen · Rechtsklick fixiert die Messwerte (Esc = live)<br>"
                          "Ansicht drehen: Strg+L / Strg+R (nur Anzeige)<br>"
                          "Ansicht „Umrisse“: Schnitt-/Stanzkonturen magenta, andere Spotfarben "
                          "orange, doppelte Konturen rot<br>"
                          "Vergleich (zwei Seiten): rechts dieselbe Datei mit anderem Profil oder "
                          "eine andere Datei; Klick in eine Seite = aktiv (Werkzeugleiste gilt dort); "
                          "Kette = synchron; Esc beendet<br>"
                          "Farbfächer: Spotfarben mit Bibliothekswert (an) oder Alternativfarbe "
                          "der PDF (aus) – aus: Messwerte zeigen die Ersatzfarbe je Spotfarbe<br>"
                          "Druckerprofil Produktion (relativ) / Proofing (absolut, wie PrintFactory) "
                          "und getrennte Intents RGB/CMYK unter Einstellungen → Farbe<br>"
                          "Bilder (JPG, PNG, TIFF): öffnen wie PDFs, mehrere = blättern; "
                          "Ausgabegröße über die Schaltfläche neben „Ansicht“<br>"
                          "F9: Preflight ein-/ausklappen · Hell/Dunkel unter Einstellungen → System<br>"
                          "Bild ↑/↓: Seite wechseln · Strg+0: Einpassen · Strg+1: 100 %")

    def closeEvent(self, e):
        if self._peer is not None:
            try:
                self.stop_compare()
            except Exception:
                pass
        for c in (self.render_cancel, self.pf_cancel, getattr(self, "tac_cancel", None)):
            if c is not None:
                c.set()
        import shutil
        self.renderer.cleanup()
        super().closeEvent(e)


def build_outline(source, path, pno, g, overlaps, hairline_mm):
    """Umrissdaten einer Seite als QPainterPaths in Szenenkoordinaten (läuft im Thread)."""
    from PySide6.QtGui import QPainterPath
    from PySide6.QtCore import QPointF
    from .outline import contour_spot, is_cut_name, finish_spots
    from .preflight import ContentAnalyzer

    def add_poly(pp, closed, pts):
        if len(pts) < 2:
            return
        pp.moveTo(QPointF(*pts[0]))
        for p in pts[1:]:
            pp.lineTo(QPointF(*p))
        if closed:
            pp.closeSubpath()

    data = {k: QPainterPath() for k in ("base", "images", "spot", "cut", "finish", "double")}
    # Grundlinien (inkl. Text als Pfade) aus Ghostscript
    d = source.page(path, pno)
    pw, ph = g.pixel_size(72)
    W, H = d["media"]
    sx, sy = pw / W if W else 1, ph / H if H else 1
    conv = lambda p: (p[0] * sx, (H - p[1]) * sy)
    for closed, pts in d["polys"]:
        add_poly(data["base"], closed, [conv(p) for p in pts])
    for q in d["images"]:
        c = [conv(p) for p in q]
        add_poly(data["images"], True, c)
        add_poly(data["images"], False, [c[0], c[2]])
        add_poly(data["images"], False, [c[1], c[3]])
    data["n_paths"] = len(d["polys"])
    # Spotfarben-Konturen und Geometrie für Klicks aus der Inhaltsanalyse
    pdf = pikepdf.open(path)
    try:
        ana = ContentAnalyzer(hairline_mm)
        ana.run(pdf.pages[pno - 1])
    finally:
        pdf.close()
    geo, n_spot = {}, 0
    to_px = lambda p: g.pdf_to_px(p[0], p[1], 72)
    for i, o in enumerate(ana.objects):
        if not o.get("geo"):
            continue
        sub = [(closed, [to_px(p) for p in pts]) for closed, pts in o["geo"]]
        geo[i] = sub
        name = contour_spot(o)
        if name:
            n_spot += 1
            if is_cut_name(name):
                target = data["cut"]
                cb = data.setdefault("cut_by", {}).setdefault(name, QPainterPath())
                for closed, pts in sub:
                    add_poly(cb, closed, pts)
            elif finish_spots(o):
                target = data["finish"]
            else:
                target = data["spot"]
            for closed, pts in sub:
                add_poly(target, closed, pts)
    for oname, pieces in overlaps.items():
        db = data.setdefault("double_by", {}).setdefault(oname, QPainterPath())
        for p, q in pieces:
            add_poly(data["double"], False, [to_px(p), to_px(q)])
            add_poly(db, False, [to_px(p), to_px(q)])
    data["geo"] = geo
    data["n_objects"] = len(ana.objects)
    data["n_spot"] = n_spot
    return data


_CMYK_IDX = {"Cyan": 0, "Magenta": 1, "Yellow": 2, "Black": 3}


def _channel_value(col, name):
    """Tonwert 0..1 einer Objektfarbe im Auszug name – None, wenn das aus dem Farbraum nicht
    direkt hervorgeht (RGB, Lab, ICC: wird erst beim Rendern umgerechnet)."""
    fam, label, vals = col[0], col[1] or "", col[2] or ()
    names = tuple(col[3] or ()) if len(col) > 3 else ()
    if fam == "CMYK" and "Device" in label and len(vals) >= 4:
        i = _CMYK_IDX.get(name)
        return vals[i] if i is not None else 0.0
    if fam == "Gray" and "Device" in label and vals:
        return (1.0 - vals[0]) if name == "Black" else 0.0
    if fam == "Spot" and names:
        if name in names:
            i = names.index(name)
            return vals[i] if i < len(vals) else 1.0
        if all(n not in ("All",) for n in names):
            return 0.0
    return None


def _seg_dist(px, py, pts, closed):
    """Kleinster Abstand eines Punkts zu einer Polylinie."""
    best = 1e18
    seq = list(pts) + ([pts[0]] if closed and len(pts) > 2 else [])
    for (x0, y0), (x1, y1) in zip(seq, seq[1:]):
        dx, dy = x1 - x0, y1 - y0
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
        ex, ey = x0 + t * dx - px, y0 + t * dy - py
        best = min(best, ex * ex + ey * ey)
    return best ** 0.5


def _grow(r, d):
    return (r[0] - d, r[1] - d, r[2] + d, r[3] + d)


def _iou(a, b):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0.0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
    return inter / union if union > 0 else 0.0


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ProofView.Viewer")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.showMaximized()      # immer maximiert starten (Titelleiste und Taskleiste bleiben)
    from .imagedoc import is_image
    args = [a for a in sys.argv[1:] if (a.lower().endswith(".pdf") or is_image(a))
            and os.path.isfile(a)]
    if args:
        win.open_paths(args)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
