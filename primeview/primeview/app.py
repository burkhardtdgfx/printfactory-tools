"""PrimeView – Hauptfenster."""
import math
import tempfile
import os
import pikepdf
import sys
import time

from PySide6.QtCore import Qt, QSize, QTimer, QProcess, QObject, QEvent
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPalette, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QToolBar, QComboBox, QLabel, QSpinBox,
                               QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QSlider,
                               QFileDialog, QMessageBox, QSplitter, QToolButton, QMenu,
                               QCheckBox, QListWidgetItem, QSizePolicy, QDialog,
                               QAbstractItemView, QProgressDialog, QInputDialog)

from . import APP_NAME, __version__
from .canvas import PageCanvas
from .colors import find_cmyk_profile, monitor_profile, profile_name, MonitorTransform
from .dialogs import SettingsDialog, HelpDialog, CorelDialog, FontsDialog
from .document import Document, finish_write
from . import text as pagetext
from . import boxes as pboxes
from . import spots
from . import spotlib
from . import recolor
from . import outline as outl
from . import svgdoc, aidoc, imagedoc, slim
from .icons import make_icon
from .kiosk import Kiosk
from .osk import TouchKeyboard
from .touch import CanvasTouch, ThumbTouch
from .pf_style import apply_app_theme
from .printing import print_pages
from .printdialog import PrintDialog
from .proofview_link import (cleanup_temp, find_proofview, temp_target, find_printfactory,
                             find_coreldraw, open_in_coreldraw, PF_NAMES, shell_open_with)
from .render import RenderWorker
from .settings import Settings, app_dir
from .thumbs import ThumbList, UID, PIX, CUR, ROT, SIZE, LABEL

try:            # große Bilder (Hochrechnen, Überfüllung, Bilder öffnen): Pillow-Schutz „Decompression Bomb“ aus
    from PIL import Image as _PILImage
    _PILImage.MAX_IMAGE_PIXELS = None
except Exception:
    pass

MM = 25.4 / 72.0
THUMB_MAX = 640                 # 313: größte Miniatur (logische Pixel)
THUMB_LAZY = 320                # 313: darüber nur Miniaturen im Umkreis der Ansicht rechnen
THUMB_BYTES = 300 * 1024 * 1024  # 313: Speicher für Miniaturen
# Vergleich/Kette: aktiv im normalen Schaltflächengrau mit dünnem blauen Rand (wie ProofView)
OUTLINE_CHECKED = ("QToolButton:checked { background: palette(button); border: 1px solid %s; }"
                   "QToolButton:checked:hover { background: palette(midlight); }")

VIEW_MODES = (("single", "Einzelseite"), ("continuous", "Fortlaufend"),
              ("spread", "Doppelseite (Titel einzeln)"), ("spread1", "Doppelseite (1 | 2)"),
              ("compare", "Vergleich"))


def app_icon():
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))):
        if base:
            for p in (os.path.join(base, "primeview", "icon.png"), os.path.join(base, "icon.png")):
                if os.path.isfile(p):
                    return QIcon(p)
    return QIcon()


from PySide6.QtWidgets import QLayout as _QLayout, QWidgetItem as _QWidgetItem, QSpacerItem as _QSpacerItem
from PySide6.QtCore import QRect as _QRect, QPoint as _QPoint


class FlowRow(_QLayout):
    """Leiste, die bei Platzmangel in die nächste Zeile umbricht (seit 1.15.6): ersetzt QHBoxLayout in den Leisten
    für Objekte, Beschneiden, Zeichnen und Vergleich – sonst erzwingt die Leiste eine Mindestbreite des Fensters, die
    größer als der Bildschirm sein kann (Schaltflächen rechts rutschten aus dem Bild). Widgets mit der Eigenschaft
    „flow_fill“ (Hinweistexte) nehmen den Rest der Zeile und werden abgeschnitten statt umzubrechen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._hs, self._vs = 6, 2

    def addItem(self, item):
        self._items.append(item)

    def addWidget(self, w, stretch=0, *args):
        """Wie QHBoxLayout.addWidget; Widgets mit waagerechter Größenregel „Ignored“ füllen den Zeilenrest."""
        try:
            if w.sizePolicy().horizontalPolicy() == QSizePolicy.Ignored:
                w.setProperty("flow_fill", True)
        except Exception:
            pass
        super().addWidget(w)

    def addSpacing(self, w):
        self.addItem(_QSpacerItem(int(w), 1))

    def addStretch(self, _f=1):
        pass                                           # Rest der Zeile bleibt ohnehin frei

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(_QRect(0, 0, w, 0), True)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._do(r, False)

    def sizeHint(self):
        m = self.contentsMargins()
        w = sum(self._hint(it).width() + self._hs for it in self._items if self._vis(it))
        h = max([self._hint(it).height() for it in self._items if self._vis(it)] or [0])
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def minimumSize(self):
        m = self.contentsMargins()
        w = max([self._hint(it).width() for it in self._items if self._vis(it) and not self._fill(it)] or [0])
        h = max([self._hint(it).height() for it in self._items if self._vis(it)] or [0])
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    @staticmethod
    def _vis(it):
        w = it.widget()
        return w is None or not w.isHidden()

    @staticmethod
    def _fill(it):
        w = it.widget()
        return w is not None and bool(w.property("flow_fill"))

    @staticmethod
    def _hint(it):
        w = it.widget()
        if w is not None:
            sh = w.sizeHint().expandedTo(w.minimumSizeHint())
            return QSize(max(sh.width(), w.minimumWidth()), sh.height())
        return it.sizeHint()

    def _do(self, rect, test):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = r.x(), r.y(), 0
        rows, row = [], []
        vis = [it for it in self._items if self._vis(it)]
        for k, it in enumerate(vis):
            sh = self._hint(it)
            w = sh.width()
            need = w                                   # Beschriftung bleibt bei ihrem Feld
            wd = it.widget()
            if isinstance(wd, QLabel) and not self._fill(it) and k + 1 < len(vis) and not self._fill(vis[k + 1]) \
                    and not isinstance(vis[k + 1].widget(), QLabel) and vis[k + 1].widget() is not None:
                need = w + self._hs + self._hint(vis[k + 1]).width()
            if self._fill(it):
                rest = r.right() - x + 1
                if rest < min(160, w) and row:
                    rows.append((row, line_h))
                    x, y, line_h, row = r.x(), y + line_h + self._vs, 0, []
                    rest = r.width()
                w = max(0, min(w, rest))
            elif x + need > r.right() + 1 and row:
                rows.append((row, line_h))
                x, y, line_h, row = r.x(), y + line_h + self._vs, 0, []
            row.append((it, x, w, sh.height()))
            x += w + self._hs
            line_h = max(line_h, sh.height())
        if row:
            rows.append((row, line_h))
        if not test:
            yy = r.y()
            for row, lh in rows:
                for it, xx, w, h in row:
                    it.setGeometry(_QRect(_QPoint(xx, yy + (lh - h) // 2), QSize(w, h)))
                yy += lh + self._vs
        total = sum(lh for _r, lh in rows) + self._vs * max(0, len(rows) - 1)
        return total + m.top() + m.bottom()


def _hide_spin_buttons(sp):
    """Pfeiltasten ausblenden (NoButtons würde mit dem Stylesheet das Feld zusammenschieben)."""
    sp.setStyleSheet("QSpinBox { padding: 3px 2px; }"
                     "QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }"
                     "QSpinBox::up-arrow, QSpinBox::down-arrow { image: none; width: 0; height: 0; }")
    sp.setAlignment(Qt.AlignCenter)


class _DoubleClick(QObject):
    """Doppelklick auf eine Schaltfläche der Werkzeugleiste (z. B. Lupe → Seite einpassen, 142)."""

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.MouseButtonDblClick and ev.button() == Qt.LeftButton:
            QTimer.singleShot(0, self.fn)
        return False


PAGE_BGS = (("white", "Weiß"), ("gray", "Grau"), ("checker", "Transparentes Raster (Klarfolie)"))


def cutshape_is_line(desc):
    from . import cutshape
    return cutshape.is_line(desc)



from .spin import StepSpin, BleedSpin, step_value     # noqa: F401 – 340/343 (seit 1.16.30 eigenes Modul)


def _visible_layers_only(path, hidden):
    """292: Übergabedatei auf die in PrimeView eingeblendeten Ebenen beschränken – Objekte ausgeblendeter Ebenen
    (Druck, Weiß, Lack, Schnittkontur + Überfüllung) werden entfernt (wie die Anzeige, viewlayers.build); bei
    ausgeblendeter Schnittkontur auch die Blöcke Überfüllung/Schneidekonturen von PrimeView."""
    from . import viewlayers, layers as _layers
    from .document import _strip_tags
    hidden = frozenset(h for h in (hidden or ()) if h in viewlayers.KINDS)
    if not hidden:
        return
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=d)
    os.close(fd)
    try:
        viewlayers.build(path, tmp, hidden)
        if viewlayers.SCHNITT in hidden:
            with pikepdf.open(tmp, allow_overwriting_input=True) as pdf:
                for pg in pdf.pages:
                    try:
                        _strip_tags(pdf, pg, {_layers.BLEED_TAG, _layers.CUT_TAG})
                    except Exception:
                        pass
                pdf.save(tmp)
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        try:
            from . import bleed as _bl
            _bl.RASTER_MODE = self.settings.bleed_raster if self.settings.bleed_raster in ("auto", "vector",
                                                                                           "raster") else "auto"
        except Exception:
            pass
        recolor.set_cut_default(getattr(self.settings, "cut_spot", "CutPath"))
        recolor.set_flex_default(getattr(self.settings, "cut_flex_spot", "Thru-cut"))
        from . import finishgen as _fg
        _fg.set_dpi(getattr(self.settings, "finish_dpi", 300))
        from . import document as _docmod
        _docmod.EXPAND_MEDIA = bool(getattr(self.settings, "bleed_grow_media", True))
        self.dark, self.colors = apply_app_theme(self.settings.theme)
        self.setWindowIcon(app_icon())
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1400, 900)
        self.doc = None
        self.thumb_cache = {}
        self._old_temps = []            # Kopien mit ersetzten Farben, die gelöscht werden sollen
        recolor.cleanup_old()
        self._sync_guard = False
        self._pages_before = None

        # Spotfarben-Bibliotheken: Einstellungen von ProofView, im Hintergrund vorladen
        spots.configure(spots.proofview_config())
        if self.settings.spot_library:
            spots.preload()
        self.worker = RenderWorker(self)
        self.worker.done.connect(self._on_rendered)
        self.worker.start()
        self._configure_color()

        # --- Ansicht: links Hauptansicht, rechts Vergleich ---------------------------
        self.canvas = PageCanvas(self.worker)
        self.canvas2 = PageCanvas(self.worker)
        for _c in (self.canvas, self.canvas2):           # Seitenhintergrund (Punkt 135)
            _c.page_bg = getattr(self.settings, "page_bg", "white") \
                if getattr(self.settings, "page_bg", "white") in ("white", "gray", "checker") else "white"
        # Umrisse: ein Hintergrund-Thread für beide Ansichten
        self.outlines = outl.OutlineWorker(self)
        self.outlines.start()
        from .canvas import CutLineWorker
        self.cutlines = CutLineWorker(self)
        self.cutlines.start()
        self._outline_last = outl.PLAIN
        self._was_compare = False
        for c in (self.canvas, self.canvas2):
            c.outlines = self.outlines
            self.outlines.done.connect(c.on_outline_done)
            c.cutlines = self.cutlines
            c.cut_highlight = bool(getattr(self.settings, "cut_highlight", True))
            self.cutlines.done.connect(c.on_cutlines_done)
            c.outline_shown.connect(lambda k, d, cv=c: self._on_outline_shown(cv, k, d))
        self.active = self.canvas
        self._edit_from_view = False    # Vergleich: Drehen wirkt auf die angeklickte Ansicht
        self._mode_before_compare = "single"
        for c in (self.canvas, self.canvas2):
            c.files_dropped.connect(self._on_canvas_drop)
            c.zoom_changed.connect(lambda _p, cv=c: self._on_zoom(cv))
            c.view_scrolled.connect(lambda cv=c: self._on_scrolled(cv))
        self.canvas.current_changed.connect(self._on_current)
        self.canvas2.current_changed.connect(self._on_current2)
        from . import guides as _guides                # 320: Lineale und Hilfslinien (je Seite, bis zum Schließen)
        self.guides = _guides.Store()
        self.frame1 = _guides.CanvasFrame(self.canvas)
        self.frame2 = _guides.CanvasFrame(self.canvas2)
        for c in (self.canvas, self.canvas2):
            c.set_guide_store(self.guides)
        self._guides_carry = None
        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(self.frame1)
        self.split.addWidget(self.frame2)
        self.canvas2.hide()
        self.frame2.hide()
        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.cmp_bar = self._compare_bar()
        cl.addWidget(self.cmp_bar)
        self.crop_bar = self._crop_bar()
        cl.addWidget(self.crop_bar)
        self.xf_bar = self._xf_bar()
        cl.addWidget(self.xf_bar)
        self.draw_bar = self._draw_bar()
        cl.addWidget(self.draw_bar)
        self.nd_bar = self._nd_bar()                    # 337: Knotenmodus – X/Y und Schritt
        cl.addWidget(self.nd_bar)
        cl.addWidget(self.split, 1)
        self.nd_bar.hide()
        self.cmp_bar.hide()
        self.crop_bar.hide()
        self.xf_bar.hide()
        self.draw_bar.hide()
        self.setCentralWidget(central)
        QApplication.instance().focusChanged.connect(self._on_focus)

        self._build_toolbar()
        self._build_thumbs()
        self._build_objmgr()
        self._build_status()
        self.kiosk = Kiosk(self)
        # Touchscreen: Wischen, Zwei-Finger-Zoom, Doppeltippen; Miniaturleiste wischen/halten
        self._touch = []
        for c in (self.canvas, self.canvas2):
            t = CanvasTouch(c)
            t.tapped.connect(lambda pos, cv=c: self.kiosk.on_tap(cv, pos))
            t.long_pressed.connect(lambda pos, cv=c: self._canvas_menu(cv, pos))
            c.setContextMenuPolicy(Qt.CustomContextMenu)
            c.customContextMenuRequested.connect(lambda pos, cv=c: self._canvas_menu(cv, pos))
            c.obj_selection_changed.connect(lambda cv=c: self._on_obj_selection(cv))
            c.obj_selection_changed.connect(lambda: self.objmgr.sync() if self.objmgr.isVisible() else None)
            c.current_changed.connect(lambda _i: self.objmgr.schedule())
            c.cut_selection_changed.connect(lambda cv=c: self._on_cut_selection(cv))
            c.poly_finished.connect(lambda ok, cv=c: self._on_poly_finished(cv, ok))
            c.nodes_finished.connect(lambda ok, cv=c: self._on_nodes_finished(cv, ok))
            c.text_selected.connect(lambda cv=c: self._on_text_selected(cv))
            c.node_edit_requested.connect(lambda cv=c: self._edit_nodes_here(cv))
            c.box_hit = (lambda it, b, cv=c: self._box_hit(cv, it, b))           # 210 Stufe 2
            c.box_edit_requested.connect(lambda uid, b, cv=c: self._box_edit_start(cv, uid, b))
            c.xform_done.connect(lambda d, cv=c: self._on_xform_done(cv, d))
            c.obj_nudge.connect(lambda dx, dy, cv=c: self._on_obj_nudge(cv, dx, dy))
            c.draw_done.connect(lambda d, cv=c: self._on_draw_done(cv, d))
            c.anchor_changed.connect(lambda which, cv=c: self._on_anchor(cv, which))
            c.lock_fn = self._idxs_locked
            c.measure_changed.connect(self._on_measure)
            c.measure_requested.connect(self._measure_requested)
            c.xf_anchor = tuple(float(v) for v in (getattr(self.settings, "xf_anchor", None) or (0, 0)))[:2]
            c.crop_anchor = tuple(float(v) for v in (getattr(self.settings, "crop_anchor", None) or (0, 0)))[:2]
            c.snap_on = bool(getattr(self.settings, "snap_on", True))
            c.snap_dyn = bool(getattr(self.settings, "snap_dyn", True))
            c.obj_key.connect(lambda name, cv=c: self._on_obj_key(cv, name))
            c.crop_changed.connect(lambda cv=c: self._on_crop_changed(cv))
            c.crop_apply.connect(self._crop_apply)
            self._touch.append(t)
        self._touch.append(ThumbTouch(self.thumbs))
        # Bildschirmtastatur, wenn ein Eingabefeld mit dem Finger angetippt wird
        self.osk = TouchKeyboard(QApplication.instance(), self.settings.touch_keyboard)
        self._apply_canvas_bg()
        self._update_actions()
        self.setAcceptDrops(True)
        self._rebuild_presets()                      # 330
        self._apply_shortcuts()                      # 332
        outl.set_extra_cut([getattr(self.settings, "weed_spot", "WeedLine")])     # 333
        self._build_check()                          # 331

    # =====================================================================
    # Aufbau
    # =====================================================================
    def _build_toolbar(self):
        tb = QToolBar("Werkzeuge")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        self.tb = tb
        self._icon_actions = []

        # „Datei ▾“: Öffnen, Zuletzt geöffnet, Speichern unter, Drucken, Einstellungen
        self.a_open = QAction("Öffnen …", self)
        self.a_open.setShortcut(QKeySequence.Open)
        self.a_open.triggered.connect(self.open_dialog)
        self.addAction(self.a_open)
        self.recent_menu = QMenu("Zuletzt geöffnet", self)
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        self.a_save = QAction("Speichern unter …", self)
        self.a_save.setShortcuts([QKeySequence("Ctrl+S"), QKeySequence("Ctrl+Shift+S")])
        self.a_save.setToolTip("Als neue PDF speichern (Strg+S) – das Original bleibt unverändert")
        self.a_save.triggered.connect(self.save_as)
        self.addAction(self.a_save)
        self.a_print = QAction("Drucken …", self)
        self.a_print.setShortcut(QKeySequence.Print)
        self.a_print.setToolTip("Drucken (Strg+P)")
        self.a_print.triggered.connect(self.print_doc)
        self.a_set = QAction("Einstellungen …", self)
        self.a_set.setShortcut(QKeySequence("Ctrl+,"))
        self.a_set.setToolTip("Einstellungen (Strg+,)")
        self.a_set.triggered.connect(self.open_settings)
        self.addAction(self.a_set)
        self.a_props = QAction("Eigenschaften …", self)       # 198 (seit 1.15.1)
        self.a_props.setShortcut(QKeySequence("Alt+Return"))
        self.a_props.setToolTip("Eigenschaften der Datei und der markierten Seiten (Alt+Enter): Metadaten, Output Intent, "
                                "Boxen, Farbräume, Spotfarben, Schriften, Bilder, Ebenen")
        self.a_props.triggered.connect(self.show_properties)
        self.addAction(self.a_props)
        self.a_fonts = QAction("Schriften anzeigen …", self)
        self.a_fonts.setToolTip("Schriften der markierten Seiten: Art, eingebettet, installiert, in Kurven umwandelbar")
        self.a_fonts.triggered.connect(lambda: self.show_fonts(selected=True))
        self.a_fonts_all = QAction("Schriften …", self)
        self.a_fonts_all.setToolTip("Schriften des ganzen Dokuments")
        self.a_fonts_all.triggered.connect(lambda: self.show_fonts(selected=False))
        self.file_menu = QMenu(self)
        self.file_menu.addAction(self.a_open)
        self.file_menu.addMenu(self.recent_menu)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.a_save)
        self.file_menu.addAction(self.a_print)
        self.file_menu.addAction(self.a_fonts_all)
        self.file_menu.addSeparator()
        self.a_box = QAction("Anzeige: Endformat → ganze Seite → alles", self)   # drei Stellungen (202, seit 1.15.2)
        self.a_box.setShortcut(QKeySequence(Qt.Key_B))
        self.a_box.triggered.connect(self._cycle_box)
        self.addAction(self.a_box)
        self.file_menu.addAction(self.a_box)
        self.a_rulers = QAction("Lineale", self)          # 320
        self.a_rulers.setCheckable(True)
        self.a_rulers.setShortcut(QKeySequence("Alt+Shift+R"))
        self.a_rulers.setToolTip("Lineale ein/aus (Alt+Umschalt+R) – aus dem Lineal Hilfslinien ziehen")
        self.a_rulers.toggled.connect(self._set_rulers)
        self.addAction(self.a_rulers)
        self.file_menu.addAction(self.a_rulers)
        self.a_rulers.setChecked(bool(getattr(self.settings, "rulers_on", False)))
        self.file_menu.addSeparator()
        self.a_palette = QAction("Befehl suchen …", self)          # 332
        self.a_palette.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.a_palette.setToolTip("Befehlspalette (Strg+Umschalt+A): alle Funktionen per Suche, auch die des "
                                  "Rechtsklickmenüs zur aktuellen Auswahl")
        self.a_palette.triggered.connect(self.command_palette)
        self.addAction(self.a_palette)
        self.file_menu.addAction(self.a_palette)
        self.preset_menu = QMenu("Vorgabe anwenden", self)            # 330
        self.preset_menu.setToolTipsVisible(True)
        self.file_menu.addMenu(self.preset_menu)
        self.a_presets = QAction("Vorgaben verwalten …", self)
        self.a_presets.setToolTip("Vorgaben anlegen, bearbeiten, umbenennen und löschen")
        self.a_presets.triggered.connect(lambda: self.edit_presets())
        self.addAction(self.a_presets)
        self.file_menu.addAction(self.a_presets)
        self.file_menu.addSeparator()
        self.a_weed = QAction("Entgittern (Rahmen und Trennlinien) …", self)      # 333
        self.a_weed.setToolTip("Entgitterrahmen um die Schneidekonturen und Trennlinien zwischen den Teilen als "
                               "eigene Spotfarbe (Einstellungen: Entgitter-Spotfarbe)")
        self.a_weed.triggered.connect(self.weed_pages)
        self.addAction(self.a_weed)
        self.a_keys = QAction("Tastenkürzel …", self)
        self.a_keys.setToolTip("Tastenkürzel aller Befehle ansehen und frei belegen")
        self.a_keys.triggered.connect(self.edit_shortcuts)
        self.addAction(self.a_keys)
        self.file_menu.addAction(self.a_set)
        self.file_menu.addAction(self.a_keys)
        self.file_btn = QToolButton()
        self.file_btn.setText("Datei")
        self.file_btn.setMenu(self.file_menu)
        self.file_btn.setPopupMode(QToolButton.InstantPopup)
        self.file_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.file_btn.setToolTip("Öffnen, zuletzt geöffnet, Speichern unter, Drucken, Einstellungen")
        self.a_help = QAction("?", self)
        self.a_help.setToolTip("Info und Bedienung")
        self.a_help.triggered.connect(lambda: HelpDialog(self).exec())

        # zweite Leiste (Ansicht, Seiten bearbeiten, Drucken): steht rechts daneben, in schmalen
        # Fenstern (Hochformat) darunter – Anordnung wie in ProofView
        tb = QToolBar("Ansicht und Bearbeiten")
        tb.setObjectName("toolbar_view")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        self.tb2 = tb
        self._tb_broken = False

        self.a_prev = QAction("◀", self)
        self.a_prev.setShortcut(QKeySequence(Qt.Key_PageUp))
        self.a_prev.setToolTip("Vorherige Seite (Bild↑)")
        self.a_prev.triggered.connect(lambda: self.goto(self.canvas.current() - 1))
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setMaximum(1)
        self.page_spin.setFixedWidth(58)
        self.page_spin.setAlignment(Qt.AlignCenter)
        _hide_spin_buttons(self.page_spin)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.valueChanged.connect(lambda v: self.goto(v - 1))
        self.page_spin.editingFinished.connect(self._page_spin_done)
        self.page_lbl = QLabel(" / 0 ")
        self.a_next = QAction("▶", self)
        self.a_next.setShortcut(QKeySequence(Qt.Key_PageDown))
        self.a_next.setToolTip("Nächste Seite (Bild↓)")
        self.a_next.triggered.connect(lambda: self.goto(self.canvas.current() + 1))
        for key, fn in ((Qt.Key_Home, lambda: self.goto(0)),
                        (Qt.Key_End, lambda: self.goto(len(self.doc.pages) - 1 if self.doc else 0))):
            a = QAction(self)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(fn)
            self.addAction(a)

        self.mode_combo = QComboBox()
        for k, t in VIEW_MODES:
            self.mode_combo.addItem(t, k)
        mode = self.settings.view_mode
        if mode == "spread" and not self.settings.cover_single:
            mode = "spread1"
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(mode)))
        self.mode_combo.currentIndexChanged.connect(self._on_mode)
        self.mode_combo.setToolTip("Ansicht")
        self.mode_combo.setMaximumWidth(165)
        self._box_label()
        self.a_spot = QAction("Spotfarben: Bibliothek", self)
        self.a_spot.setCheckable(True)
        self.a_spot.setChecked(self.settings.spot_library)
        self.a_spot.setShortcut(QKeySequence(Qt.Key_S))
        self.a_spot.setToolTip("Spotfarben mit den Werten der Farbbibliothek anzeigen (S) – "
                               "aus: Alternativfarbe der PDF. Bibliotheken wie in ProofView eingestellt.")
        self.a_spot.toggled.connect(self._set_spot)
        self.addAction(self.a_spot)
        self._icon_actions.append((self.a_spot, "fan"))
        # Seitenhintergrund (Punkt 135): Weiß / Grau / transparentes Raster (Klarfolie) – Klick schaltet weiter
        self.a_bg = QAction("Seitenhintergrund", self)
        self.a_bg.setShortcut(QKeySequence(Qt.Key_H))
        self.a_bg.triggered.connect(self._cycle_page_bg)
        self.addAction(self.a_bg)
        self.bg_menu = QMenu(self)
        self._bg_acts = {}
        for key, label in PAGE_BGS:
            act = self.bg_menu.addAction(label)
            act.setCheckable(True)
            act.triggered.connect(lambda _c=False, k=key: self.set_page_bg(k))
            self._bg_acts[key] = act
        self._icon_actions.append((self.a_bg, "paper"))
        self._bg_label()
        # Umrisse wie in ProofView (U schaltet ein/aus, Pfeil = Modus wählen)
        self.a_outline = QAction("Umrisse", self)
        self.a_outline.setCheckable(True)
        self.a_outline.setShortcut(QKeySequence(Qt.Key_U))
        self.a_outline.setToolTip("Umrisse (U): Pfade, Text als Konturen, Bilder als Rahmen – "
                                  "Spotfarben orange, Schnitt-/Stanzkonturen magenta, Weiß/Lack türkis, "
                                  "doppelte Schnittkontur bzw. doppelte Kontur in Spotfarbe rot.\nPfeil: nur Umrisse / über der Seite / "
                                  "Schnittvorschau (wie „An CoCut übergeben“) / "
                                  "Lack / Weiß / Schnittkontur (Flächen rosa und mint, Schneidekontur magenta)")
        self.a_outline.toggled.connect(self._on_outline_toggled)
        self.outline_menu = QMenu(self)
        self._outline_acts = {}
        for key, label in outl.MODES[1:]:
            act = self.outline_menu.addAction(label)
            act.setCheckable(True)
            act.triggered.connect(lambda _c=False, k=key: self.set_outline_mode(k))
            self._outline_acts[key] = act
        self.outline_menu.addSeparator()
        act = self.outline_menu.addAction("Aus")
        act.triggered.connect(lambda: self.set_outline_mode(None))
        self._icon_actions.append((self.a_outline, "outline"))
        self._build_layers_menu()

        self.a_fit = QAction("Einpassen", self)
        self.a_fit.setShortcut(QKeySequence("Ctrl+0"))
        self.a_fit.setToolTip("Seite einpassen (Strg+0)")
        self.a_fit.triggered.connect(lambda: self._zoom_cmd(lambda c: c.apply_fit("page")))
        self._icon_actions.append((self.a_fit, "fit"))
        self.a_fitw = QAction("Breite", self)
        self.a_fitw.setShortcut(QKeySequence("Ctrl+2"))
        self.a_fitw.setToolTip("Breite einpassen (Strg+2)")
        self.a_fitw.triggered.connect(lambda: self._zoom_cmd(lambda c: c.apply_fit("width")))
        self._icon_actions.append((self.a_fitw, "fitw"))
        self.a_full = QAction("Vollbild", self)
        self.a_full.setShortcut(QKeySequence(Qt.Key_F11))
        self.a_full.setToolTip("Vollbild – nur die Seite (F11, beenden mit Esc)")
        self.a_full.triggered.connect(lambda: self.kiosk.toggle())
        self._icon_actions.append((self.a_full, "full"))
        self.a_text = QAction("Text auswählen (T)", self)
        self.a_text.setIconText("T")
        self.a_text.setCheckable(True)
        self.a_text.setShortcut(QKeySequence(Qt.Key_T))
        self.a_text.setToolTip("Text auswählen (T): Ziehen markiert Text, Strg+C kopiert – "
                               "nochmal T = Seite wieder mit der Hand verschieben")
        self.a_text.toggled.connect(self._set_text_mode)
        self.a_zoom = QAction("Lupe", self)
        self.a_zoom.setCheckable(True)
        self.a_zoom.setShortcut(QKeySequence(Qt.Key_Z))
        self.a_zoom.setToolTip("Lupe (Z): Rahmen aufziehen zum Zoomen, Klick vergrößert, "
                               "Alt+Klick verkleinert, Esc beendet.\n"
                               "Ohne Werkzeug: Strg + Rahmen ziehen.\nDoppelklick auf die Schaltfläche: Seite einpassen.")
        self.a_zoom.toggled.connect(self._set_zoom_tool)
        self._icon_actions.append((self.a_zoom, "lupe"))
        self.a_measure = QAction("Messen", self)              # Messwerkzeug (seit 1.13.2, Punkt 172)
        self.a_measure.setCheckable(True)
        self.a_measure.setShortcut(QKeySequence(Qt.Key_M))
        self.a_measure.setToolTip("Messen (M): Rechteck aufziehen – Breite oben, Höhe rechts, Diagonale in der Statuszeile "
                                  "(mm, wie angezeigt). Rastet an Knoten, Objektmitten, Kanten und der Seite ein (Alt: "
                                  "frei); an den Anfassern nachjustieren. Ohne Werkzeug: Strg+Umschalt+Ziehen. Esc blendet "
                                  "die Messung aus.")
        self.a_measure.toggled.connect(self._set_measure_tool)
        self._icon_actions.append((self.a_measure, "ruler"))
        self._icon_actions.append((self.a_rulers, "rulers"))       # 323: Lineale in der Werkzeugleiste
        self.a_select = QAction("Objekte auswählen", self)
        self.a_select.setCheckable(True)
        self.a_select.setShortcut(QKeySequence(Qt.Key_V))
        self.a_select.setToolTip(
            "Objekte auswählen (V): Klick wählt das oberste Objekt (Buchstaben wortweise), Umschalt+Klick "
            "fügt hinzu/entfernt, Rahmen ziehen wählt alles darin (wie CorelDRAW: Alt = alles, was der Rahmen berührt, "
            "Umschalt = hinzufügen/abwählen), Doppelklick = "
            "alle Objekte gleicher Farbe, Alt+Klick = Objekt darunter.\nRechtsklick: Schneidekontur, Lack oder Weiß zuweisen, "
            "Gruppieren (Strg+G) / Gruppierung aufheben (Strg+U) wie CorelDRAW – Klick wählt die Gruppe, Strg+Klick ein "
            "einzelnes Element darin –, Kombination aufheben (trennt in Einzelobjekte) oder Löschen (auch Entf). Esc hebt die "
            "Auswahl auf.")
        self.a_select.toggled.connect(self._set_select_tool)
        self._icon_actions.append((self.a_select, "select"))
        self.a_crop = QAction("Beschneiden", self)
        self.a_crop.setCheckable(True)
        self.a_crop.setShortcut(QKeySequence(Qt.Key_C))
        self.a_crop.setToolTip(
            "Beschneiden (C): startet mit der ganzen Seite als Rahmen – Kanten/Griffe nach innen ziehen oder neuen Rahmen "
            "aufziehen; Maße in mm in der Leiste darüber. Rastet an Seite, Inhalt und Objekten ein (Alt: frei, Umschalt: "
            "Seitenverhältnis). Enter = Anwenden (ohne Dialog, Seite = Rahmen), Esc = Abbrechen.\n"
            "Skalieren und Rand: Rechtsklick → Zuschneiden und skalieren.")
        self.a_crop.toggled.connect(self._set_crop_tool)
        self._icon_actions.append((self.a_crop, "crop"))
        # Rechteck/Ellipse zeichnen und Fang (seit 1.13.0, Punkte 154/160)
        self.a_rect = QAction("Rechteck zeichnen", self)
        self.a_rect.setCheckable(True)
        self.a_rect.setShortcut(QKeySequence(Qt.Key_F6))
        self.a_rect.setToolTip("Rechteck zeichnen (F6): aufziehen, Strg = Quadrat, Umschalt = von der Mitte aus, Alt = ohne "
                               "Fang. Maße, Eckenradius, Farbe und „als Schneidekontur“ in der Leiste darüber.")
        self.a_rect.toggled.connect(lambda on: self._set_draw_tool("rect", on))
        self._icon_actions.append((self.a_rect, "rect"))
        self.a_ellipse = QAction("Ellipse zeichnen", self)
        self.a_ellipse.setCheckable(True)
        self.a_ellipse.setShortcut(QKeySequence(Qt.Key_F7))
        self.a_ellipse.setToolTip("Ellipse zeichnen (F7): aufziehen, Strg = Kreis, Umschalt = von der Mitte aus, Alt = ohne "
                                  "Fang. Maße, Farbe und „als Schneidekontur“ in der Leiste darüber.")
        self.a_ellipse.toggled.connect(lambda on: self._set_draw_tool("ellipse", on))
        self._icon_actions.append((self.a_ellipse, "ellipse"))
        self.a_line = QAction("Linie zeichnen", self)          # 268 (seit 1.16.0)
        self.a_line.setCheckable(True)
        self.a_line.setShortcut(QKeySequence(Qt.Key_F5))
        self.a_line.setToolTip("Linie zeichnen (F5): aufziehen = gerade Linie; Klicks setzen Punkte eines Linienzugs, "
                               "Doppelklick/Enter/Rechtsklick beendet, Rücktaste nimmt den letzten Punkt zurück. "
                               "Umschalt = 0/45/90°, Alt = ohne Fang. Farbe, Breite und „als Schneidekontur“ "
                               "(Kiss-cut/Flex-cut, z. B. Abrisslinie) in der Leiste darüber.")
        self.a_line.toggled.connect(lambda on: self._set_draw_tool("line", on))
        self._icon_actions.append((self.a_line, "line"))
        self.a_snap = QAction("Fang", self)
        self.a_snap.setCheckable(True)
        self.a_snap.setChecked(bool(getattr(self.settings, "snap_on", True)))
        self.a_snap.setShortcut(QKeySequence("Alt+Y"))
        self.a_snap.setToolTip("Fang (Alt+Y): beim Verschieben, Skalieren, Zeichnen und im Knoteneditor an Knoten, Mitten, "
                               "Objektkanten und der Seite einrasten. Beim Ziehen hält Alt den Fang kurz aus.")
        self.a_snap.toggled.connect(self._set_snap)
        self._icon_actions.append((self.a_snap, "magnet"))
        self.a_snap_dyn = QAction("Dynamische Hilfslinien", self)      # 336
        self.a_snap_dyn.setCheckable(True)
        self.a_snap_dyn.setChecked(bool(getattr(self.settings, "snap_dyn", True)))
        self.a_snap_dyn.setToolTip("Beim Verschieben und Skalieren an Kanten und Mitten der sichtbaren Objekte in der Nähe "
                                   "einrasten – mit Hilfslinie und Abstand in mm (Teil des Fangs; Alt beim Ziehen hält "
                                   "ihn kurz aus)")
        self.a_snap_dyn.toggled.connect(self._set_snap_dyn)
        self.snap_menu = QMenu(self)
        self.snap_menu.setToolTipsVisible(True)
        self.snap_menu.addAction(self.a_snap_dyn)
        self.a_snap.setMenu(self.snap_menu)
        a = QAction(self)
        a.setShortcut(QKeySequence.Paste)
        a.triggered.connect(self._paste_objects)
        self.addAction(a)
        a = QAction(self)                                      # Kontur in Fläche (seit 1.14.0, Punkt 179)
        a.setShortcut(QKeySequence("Ctrl+Shift+Q"))
        a.triggered.connect(lambda: self._outline_to_fill(self.active))
        self.addAction(a)
        for seq, horiz in (("Ctrl+Shift+H", True), ("Ctrl+Shift+V", False)):     # Spiegeln (Punkt 260, 1.16.0)
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(lambda _c=False, h=horiz: self._mirror(self.active, h, False))
            self.addAction(a)
        a = QAction(self)                                      # Ausschneiden (seit 1.14.0, Punkt 178)
        a.setShortcut(QKeySequence.Cut)
        a.triggered.connect(self._cut_objects)
        self.addAction(a)
        self.a_copy = QAction("Text kopieren", self)
        self.a_copy.setShortcut(QKeySequence.Copy)
        self.a_copy.triggered.connect(self.copy_text)
        self.addAction(self.a_copy)
        self.a_copy_page = QAction("Text der Seite kopieren", self)
        self.a_copy_page.triggered.connect(self.copy_page_text)
        a = self.a_zout = QAction("−", self)
        a.setShortcuts([QKeySequence("Ctrl+-"), QKeySequence(QKeySequence.ZoomOut)])
        a.setToolTip("Verkleinern (Strg+−)")
        a.triggered.connect(lambda: self._zoom_cmd(lambda c: c.zoom_by(1 / 1.25)))
        self.zoom_btn = QToolButton()
        self.zoom_btn.setText(" 100 % ")
        self.zoom_btn.setProperty("flat", True)
        self.zoom_btn.setMinimumWidth(62)
        self.zoom_btn.setToolTip("Zoom – Klick: Originalgröße 100 % (Strg+1)")
        self.zoom_btn.clicked.connect(lambda: self._zoom_cmd(lambda c: c.zoom_100()))
        a = QAction(self)
        a.setShortcut(QKeySequence(Qt.Key_Escape))
        a.triggered.connect(self._on_escape)
        self.addAction(a)
        a100 = QAction(self)
        a100.setShortcut(QKeySequence("Ctrl+1"))
        a100.triggered.connect(lambda: self._zoom_cmd(lambda c: c.zoom_100()))
        self.addAction(a100)
        a = self.a_zin = QAction("+", self)
        a.setShortcuts([QKeySequence("Ctrl++"), QKeySequence("Ctrl+="),
                        QKeySequence(QKeySequence.ZoomIn)])
        a.setToolTip("Vergrößern (Strg++)")
        a.triggered.connect(lambda: self._zoom_cmd(lambda c: c.zoom_by(1.25)))

        self.a_rotl = QAction("−90°", self)
        self.a_rotl.setShortcut(QKeySequence("Ctrl+Alt+L"))
        self.a_rotl.setToolTip("Markierte Seiten 90° gegen den Uhrzeigersinn drehen (Strg+Alt+L)")
        self.a_rotl.triggered.connect(lambda: self.rotate_pages(-90))
        # Strg+L: mit Objektauswahl Kombinieren (wie CorelDRAW; Seiten drehen seit 1.15.0 mit Strg+Alt+L); Strg+K: Kombination aufheben
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+L"))
        a.triggered.connect(self._key_ctrl_l)
        self.addAction(a)
        a = QAction(self)                    # F10: Knoten bearbeiten (189, wie das Form-Werkzeug in CorelDRAW)
        a.setShortcut(QKeySequence("F10"))
        a.triggered.connect(lambda: self._edit_nodes_here())
        self.addAction(a)
        a = QAction(self)                    # Strg+Alt+P: Bild in Behälter legen (210, wie PowerClip)
        a.setShortcut(QKeySequence("Ctrl+Alt+P"))
        a.triggered.connect(lambda: self._box_put() if self.a_select.isChecked() else None)
        self.addAction(a)
        a = QAction(self)                    # Strg+Umschalt+D: Kopieren in Reihe (203)
        a.setShortcut(QKeySequence("Ctrl+Shift+D"))
        a.triggered.connect(lambda: self._step_dialog())
        self.addAction(a)
        self.a_repeat = QAction("Befehl wiederholen", self)   # Strg+R (193, wie CorelDRAW)
        self.a_repeat.setShortcut(QKeySequence("Ctrl+R"))
        self.a_repeat.setToolTip("Letzten Objektbefehl auf die aktuelle Auswahl anwenden (Strg+R)")
        self.a_repeat.triggered.connect(lambda: self._repeat_cmd())
        self.addAction(self.a_repeat)
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+K"))
        a.triggered.connect(lambda: self._key_split("uncombine"))
        self.addAction(a)
        # Strg+G / Strg+U: Gruppieren / Gruppierung aufheben wie CorelDRAW (Punkt 102)
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+G"))
        a.triggered.connect(self._key_group)
        self.addAction(a)
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+U"))
        a.triggered.connect(lambda: self._key_ungroup(False))
        self.addAction(a)
        self.a_rotr = QAction("+90°", self)
        self.a_rotr.setShortcut(QKeySequence("Ctrl+Alt+R"))
        self.a_rotr.setToolTip("Markierte Seiten 90° im Uhrzeigersinn drehen (Strg+Alt+R)")
        self.a_rotr.triggered.connect(lambda: self.rotate_pages(90))
        self.a_del = QAction("Löschen", self)
        self.a_del.setShortcut(QKeySequence.Delete)
        self.a_del.setToolTip("Markierte Seiten löschen (Entf)")
        self.a_del.triggered.connect(self.delete_pages)
        self.a_dup = QAction("Seite duplizieren", self)
        self.a_dup.setShortcut(QKeySequence("Ctrl+D"))
        self.a_dup.setToolTip("Markierte Seiten duplizieren (Strg+D) – die Kopie kommt direkt hinter das Original und "
                              "lässt sich getrennt bearbeiten")
        self.a_dup.triggered.connect(self.duplicate_pages)
        self.addAction(self.a_dup)
        self.a_blank = QAction("Leere Seite einfügen", self)       # seit 1.14.0, Punkt 177
        self.a_blank.setToolTip("Leere Seite in der Größe der markierten Seite direkt dahinter einfügen (bei mehreren "
                                "markierten hinter die letzte)")
        self.a_blank.triggered.connect(self.insert_blank_page)
        self.a_fitpage = QAction("Zuschneiden und skalieren …", self)
        self.a_fitpage.setToolTip("Markierte Seiten auf den sichtbaren Inhalt zuschneiden, skalieren und mit Rand versehen")
        self.a_fitpage.triggered.connect(self.fit_pages)
        self.a_grow = QAction("Seite auf alle Objekte erweitern", self)      # 205 (seit 1.15.2)
        self.a_grow.setToolTip("Markierte Seiten so vergrößern, dass alle Objekte – auch außerhalb der Seite (Ansicht "
                               "„Alles“) – darauf liegen; danach gehen sie mit in Speichern, Druck und alle Übergaben")
        self.a_grow.triggered.connect(lambda: self.grow_pages())
        self.a_clean = QAction("Weggeschnittene Objekte entfernen …", self)     # 220 (seit 1.15.6)
        self.a_clean.setToolTip("Objekte, die vollständig außerhalb ihrer Beschneidung liegen (z. B. Reste einer "
                                "platzierten Grafik außerhalb des InDesign-Rahmens), aus den markierten Seiten entfernen "
                                "– wahlweise auch vollständig verdeckte Objekte")
        self.a_clean.triggered.connect(lambda: self.remove_clipped())
        self.a_edge = QAction("Überfüllung an den Seitenrändern …", self)      # 258
        self.a_edge.setToolTip("Randabfallende Objekte der markierten Seiten über das Endformat hinaus verlängern – "
                               "ohne Schneidekontur (Seiten mit Schneidekontur: Überfüllung an der Kontur)")
        self.a_edge.triggered.connect(self.edge_bleed_pages)
        self.a_holes = QAction("Bohrmarken …", self)          # 302, seit 1.16.15 Einstellung je Seite (312)
        self.a_holes.setToolTip("Markierungen für Lochbohrungen (Kreis mit Zentrierkreuz) auf den markierten Seiten – "
                                "Abstand vom Endformat, Anzahl waagerecht/senkrecht; nur angezeigt, mitgedruckt bei "
                                "„An PrintFactory Layout übergeben“")
        self.a_holes.triggered.connect(self.hole_marks_pages)
        self.a_split = QAction("In Einzelobjekte zerlegen …", self)
        self.a_split.setToolTip("Sammelbogen: jedes Objekt der markierten Seiten wird eine eigene Seite in seiner Größe "
                                "(hinter der Originalseite, die bleibt)")
        self.a_split.triggered.connect(self.split_pages)
        self.a_ins = QAction("Einfügen …", self)
        self.a_ins.setShortcut(QKeySequence("Ctrl+I"))
        self.a_ins.setToolTip("Seiten aus einer anderen PDF hinter der aktuellen Seite einfügen "
                              "(Strg+I) – oder PDF in die Miniaturleiste ziehen")
        self.a_ins.triggered.connect(self.insert_dialog)
        self.file_menu.insertAction(self.a_save, self.a_ins)     # auch im Menü „Datei“ (141)
        self.a_recolor = QAction("Farben ersetzen …", self)
        self.a_recolor.setIconText("Farben")
        self.a_recolor.setShortcut(QKeySequence("Ctrl+Shift+F"))
        self.a_recolor.setToolTip("Prozessfarben (Vektorobjekte) durch Spotfarben aus der "
                                  "Farbbibliothek ersetzen (Strg+Umschalt+F)")
        self.a_recolor.triggered.connect(self.recolor_dialog)
        self.a_extract = QAction("Auswahl speichern …", self)
        self.a_extract.setShortcut(QKeySequence("Ctrl+E"))
        self.a_extract.setToolTip("Markierte Seiten als neue PDF speichern (Strg+E)")
        self.a_extract.triggered.connect(self.save_selection)
        self.addAction(self.a_extract)
        a = QAction(self)
        a.setShortcut(QKeySequence.SelectAll)
        a.triggered.connect(self.thumbs_select_all)
        self.addAction(a)
        self.a_undo = QAction("Rückgängig", self)
        self.a_undo.setShortcut(QKeySequence.Undo)
        self.a_undo.setToolTip("Rückgängig (Strg+Z)")
        self.a_undo.triggered.connect(self.undo)
        self._icon_actions.append((self.a_undo, "undo"))
        self.a_redo = QAction("Wiederholen", self)
        self.a_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.a_redo.setToolTip("Wiederholen (Strg+Y)")
        self.a_redo.triggered.connect(self.redo)
        self._icon_actions.append((self.a_redo, "redo"))
        self.a_print_sel = QAction("Markierte Seiten drucken …", self)
        self.a_print_sel.setToolTip("Nur die in der Miniaturleiste markierten Seiten drucken")
        self.a_print_sel.triggered.connect(self.print_selection)
        self.addAction(self.a_print_sel)
        self.a_proof = QAction("Zur Analyse in ProofView anzeigen", self)
        self.a_proof.setShortcut(QKeySequence("Ctrl+Shift+P"))
        self.a_proof.setToolTip("Markierte Seiten als eigene PDF in einem neuen ProofView-Fenster "
                                "öffnen (Strg+Umschalt+P)")
        self.a_proof.triggered.connect(self.open_in_proofview)
        self.addAction(self.a_proof)
        self.a_corel = QAction("In CorelDRAW öffnen …", self)
        self.a_corel.setToolTip("Markierte Seiten als temporäre, für CorelDRAW aufbereitete PDF in CorelDRAW "
                                "öffnen (Struktur bereinigt, optional Linien in Objekte und Doppelkonturen "
                                "gekennzeichnet) – das geöffnete Dokument bleibt unverändert")
        self.a_corel.triggered.connect(self.open_in_corel)
        self.a_cocut = QAction("An CoCut übergeben …", self)
        self.a_cocut.setToolTip("Markierte Seiten aufbereitet zum Schneiden (verschmelzen, Doppelte und Weiß weg, "
                                "Kurven glätten) als PDF in den CoCut-Ordner legen, optional CoCut starten")
        self.a_cocut.triggered.connect(self.open_in_cocut)
        self.a_pf_layout = QAction("In PrintFactory Layout öffnen", self)
        self.a_pf_layout.setToolTip("Markierte Seiten als temporäre PDF in PrintFactory Layout öffnen")
        self.a_pf_layout.triggered.connect(lambda: self.open_in_printfactory("layout"))
        self.a_pf_editor = QAction("In PrintFactory Editor öffnen …", self)
        self.a_pf_editor.setToolTip("Markierte Seiten als temporäre PDF im PrintFactory Editor öffnen – auf Wunsch "
                                    "aufbereitet (Linien in Objekte, verschmelzen, Doppeltes weg, Haarlinien)")
        self.a_pf_editor.triggered.connect(lambda: self.open_in_printfactory("editor"))

        # Vergleich und Kette (Synchron) als Schaltflächen wie in ProofView
        self.cmp_btn = QToolButton()
        self.cmp_btn.setCheckable(True)
        self.cmp_btn.setToolTip("Vergleich: zwei Seiten nebeneinander – links die gewählte Seite, rechts über "
                                "das Feld „Rechts“ oder Rechtsklick auf eine Miniatur.\nKlick in eine Seite "
                                "macht sie aktiv (Zoom, Drehen, Umrisse). Esc beendet den Vergleich.")
        self.cmp_btn.clicked.connect(self._on_cmp_btn)
        self.link_btn = QToolButton()
        self.link_btn.setCheckable(True)
        self.link_btn.setEnabled(False)
        self.link_btn.setToolTip("Synchron (im Vergleich): Zoom, Bildlauf und Umrisse beider Seiten abgleichen.\n"
                                 "Aus: jede Seite für sich – Zoom, Bildlauf und Umrisse gelten für die aktive "
                                 "Seite.\nPfeil: Umrisse mitkoppeln.")
        self.link_btn.setPopupMode(QToolButton.MenuButtonPopup)
        link_menu = QMenu(self)
        self.a_link_outline = link_menu.addAction("Umrisse mitkoppeln")
        self.a_link_outline.setCheckable(True)
        self.a_link_outline.setChecked(self.settings.link_outline)
        self.a_link_outline.toggled.connect(self._on_link_outline)
        self.link_btn.setMenu(link_menu)
        self.link_btn.toggled.connect(self._on_link_toggled)
        self._icon_buttons = [(self.cmp_btn, "compare"), (self.link_btn, "link")]

        # Leiste 1 wie ProofView: Datei │ Seite │ Einpassen │ Zoom · Lupe · T │ Drehen · Vergleich · Kette
        t1, t2 = self.tb, self.tb2
        t1.addWidget(self.file_btn)
        t1.addSeparator()
        t1.addAction(self.a_prev)
        t1.addWidget(self.page_spin)
        t1.addWidget(self.page_lbl)
        t1.addAction(self.a_next)
        t1.addSeparator()
        t1.addAction(self.a_fit)
        t1.addAction(self.a_fitw)
        t1.addSeparator()
        t1.addAction(self.a_zout)
        t1.addWidget(self.zoom_btn)
        t1.addAction(self.a_zin)
        t1.addAction(self.a_zoom)
        t1.addAction(self.a_measure)
        t1.addAction(self.a_rulers)          # 323: neben dem Messlineal
        zb = t1.widgetForAction(self.a_zoom)
        if zb is not None:                  # Doppelklick auf die Lupe: Seite einpassen (142)
            self._zoom_dbl = _DoubleClick(lambda: self.a_fit.trigger(), self)
            zb.installEventFilter(self._zoom_dbl)
        t1.addAction(self.a_text)
        t1.addAction(self.a_select)
        t1.addAction(self.a_crop)
        t1.addAction(self.a_rect)
        rb = t1.widgetForAction(self.a_rect)
        if rb is not None:                  # Doppelklick: Rechteck in Seitengröße (164)
            self._rect_dbl = _DoubleClick(self._page_rect, self)
            rb.installEventFilter(self._rect_dbl)
        t1.addAction(self.a_ellipse)
        t1.addAction(self.a_line)
        t1.addAction(self.a_snap)
        try:
            from PySide6.QtWidgets import QToolButton as _TB
            b_ = t1.widgetForAction(self.a_snap)
            if isinstance(b_, _TB):
                b_.setPopupMode(_TB.MenuButtonPopup)        # Klick = Fang an/aus, Pfeil = Menü (336)
        except Exception:
            pass
        t1.addSeparator()
        t1.addAction(self.a_rotl)
        t1.addAction(self.a_rotr)
        t1.addWidget(self.cmp_btn)
        t1.addWidget(self.link_btn)
        # Leiste 2: Ansicht │ Seiten bearbeiten │ Drucken … ?
        t2.addWidget(self.mode_combo)
        t2.addAction(self.a_box)
        t2.addAction(self.a_spot)
        t2.addAction(self.a_bg)
        gb = t2.widgetForAction(self.a_bg)
        if isinstance(gb, QToolButton):
            gb.setMenu(self.bg_menu)
            gb.setPopupMode(QToolButton.MenuButtonPopup)
        t2.addAction(self.a_outline)
        ob = t2.widgetForAction(self.a_outline)
        if isinstance(ob, QToolButton):
            ob.setMenu(self.outline_menu)
            ob.setPopupMode(QToolButton.MenuButtonPopup)
        t2.addAction(self.a_layers)
        lb = t2.widgetForAction(self.a_layers)
        if isinstance(lb, QToolButton):
            lb.setMenu(self.layers_menu)
            lb.setPopupMode(QToolButton.InstantPopup)
        t2.addAction(self.a_full)
        t2.addSeparator()
        for a in (self.a_recolor, self.a_undo, self.a_redo):
            t2.addAction(a)
        for a in (self.a_del, self.a_ins, self.a_print):          # nicht mehr in der Leiste (163), Tasten bleiben
            self.addAction(a)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        spacer.setMinimumWidth(8)
        t2.addWidget(spacer)
        t2.addAction(self.a_help)
        # doppelte Trenner und Trenner am Rand entfernen
        for bar in (t1, self.tb2):
            prev_sep = True
            for a in bar.actions():
                if a.isSeparator():
                    if prev_sep:
                        bar.removeAction(a)
                    prev_sep = True
                else:
                    prev_sep = False
            acts = bar.actions()
            if acts and acts[-1].isSeparator():
                bar.removeAction(acts[-1])
        bw = self.tb2.widgetForAction(self.a_box)
        if isinstance(bw, QToolButton):
            bw.setToolButtonStyle(Qt.ToolButtonTextOnly)
            bw.setMinimumWidth(58)
        for bar in (t1, self.tb2):
            for act in bar.actions():
                if act.iconText() in ("◀", "▶", "−", "+", "?", "−90°", "+90°", "T"):
                    w = bar.widgetForAction(act)
                    if w is not None:
                        w.setProperty("compact", True)
        self._refresh_icons()

    def _refresh_icons(self):
        col = "#dfe1e5" if self.dark else "#1f2328"
        for act, name in self._icon_actions:
            act.setIcon(make_icon(name, col))
            w = self.tb.widgetForAction(act) or self.tb2.widgetForAction(act)
            if isinstance(w, QToolButton):
                w.setToolButtonStyle(Qt.ToolButtonIconOnly)
                w.setProperty("compact", True)
        acc = "#3f7ad6" if self.dark else "#2b6cd4"
        for btn, name in getattr(self, "_icon_buttons", ()):
            # wie ProofView: Symbol auch aktiv in Textfarbe, Rand in Akzentblau
            btn.setIcon(make_icon(name, col, on_color=col))
            btn.setIconSize(QSize(18, 18))
            btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
            btn.setProperty("compact", True)
            btn.setStyleSheet(OUTLINE_CHECKED % acc)
        if hasattr(self, "panel_btn"):
            self.panel_btn.setIcon(make_icon("pages", col))
        self._layer_icons()

    def _build_objmgr(self):
        """Objektmanager (204, seit 1.15.2) als andockbares Fenster rechts, F8 blendet ein/aus."""
        from .objmgr import ObjectManager
        self.objmgr = ObjectManager(self)
        dock = QDockWidget("Objekte", self)
        dock.setObjectName("objects")
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        dock.setWidget(self.objmgr)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self.objmgr_dock = dock
        self.a_objmgr = QAction("Objektmanager", self)
        self.a_objmgr.setCheckable(True)
        self.a_objmgr.setShortcut(QKeySequence(Qt.Key_F8))
        self.a_objmgr.setToolTip("Objektmanager (F8): alle Objekte der Seite in Stapelreihenfolge, Auswahl synchron")
        self.a_objmgr.setChecked(bool(getattr(self.settings, "objmgr_on", False)))
        self.a_objmgr.toggled.connect(self._set_objmgr)
        dock.visibilityChanged.connect(self._objmgr_visible)
        self.addAction(self.a_objmgr)
        self.file_menu.addAction(self.a_objmgr)
        a_mem = QAction("Speicher und Leistung …", self)          # 279
        a_mem.setToolTip("Arbeitsspeicher, Fassungen, Rückgängig-Schritte, offene Dokumente, temporäre Dateien – "
                         "mit „Aufräumen“")
        a_mem.triggered.connect(self._mem_dialog)
        self.file_menu.addAction(a_mem)
        # Ein-/Ausklappen wie in ProofView (206): ▸ in der Titelzeile, schmale Leiste mit ◂ am rechten Rand
        title = QWidget()
        tl = QHBoxLayout(title)
        tl.setContentsMargins(6, 3, 3, 3)
        tl.addWidget(QLabel("Objekte"))
        tl.addStretch()
        collapse = QToolButton()
        collapse.setText("▸")
        collapse.setAutoRaise(True)
        collapse.setToolTip("Objektmanager nach rechts einklappen (F8)")
        collapse.clicked.connect(lambda: self.a_objmgr.setChecked(False))
        tl.addWidget(collapse)
        dock.setTitleBarWidget(title)
        self.obj_side = QToolBar("Objektmanager einblenden")
        self.obj_side.setObjectName("obj_side")
        self.obj_side.setMovable(False)
        self.obj_side.setOrientation(Qt.Vertical)
        a_open = QAction("◂", self)
        a_open.setToolTip("Objektmanager ausklappen (F8): alle Objekte der Seite")
        a_open.triggered.connect(lambda: self.a_objmgr.setChecked(True))
        self.obj_side.addAction(a_open)
        self.addToolBar(Qt.RightToolBarArea, self.obj_side)
        on = self.a_objmgr.isChecked()
        dock.setVisible(on)
        self.obj_side.setVisible(not on)
        self.resizeDocks([dock], [self._objmgr_width()], Qt.Horizontal)

    @staticmethod
    def _proc_rss_mb():
        """Arbeitsspeicher des Prozesses in MB (Windows: Arbeitssatz) oder None."""
        try:
            import psutil
            return psutil.Process().memory_info().rss / 2 ** 20
        except Exception:
            pass
        try:
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            c = PMC()
            c.cb = ctypes.sizeof(PMC)
            h = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
                return c.WorkingSetSize / 2 ** 20
        except Exception:
            pass
        try:
            with open("/proc/self/status") as f:
                for ln in f:
                    if ln.startswith("VmRSS:"):
                        return int(ln.split()[1]) / 1024
        except Exception:
            pass
        return None

    def _mem_stats(self):
        """279: Kennzahlen für „Speicher und Leistung“ als [(Bezeichnung, Wert)]."""
        import glob
        from . import objsel, snap
        rows = []
        rss = self._proc_rss_mb()
        rows.append(("Arbeitsspeicher", f"{rss:,.0f} MB".replace(",", ".") if rss is not None else "unbekannt"))
        d = self.doc
        if d is not None:
            alive = [s for s in d.sources if not getattr(s, "pruned", False)]
            rows.append(("Fassungen der Datei", f"{len(d.sources)} angelegt, {len(alive)} im Speicher"))
            rows.append(("Rückgängig / Wiederholen", f"{d._undo.real_len()} von {d.UNDO_MAX} / {len(d._redo)}"))
            la = getattr(d, "last_apply_s", None)
            if la is not None:
                rows.append(("Letzter Neuaufbau (Zuweisungen)", f"{la:.2f} s".replace(".", ",")))
        op = getattr(self.worker, "opener", None)
        rows.append(("Offene Dokumente (Anzeige)", str(len(op.docs)) if op is not None else "0"))
        rows.append(("Zwischenspeicher Objekte", f"{len(objsel._cache)} Seiten, {len(objsel._GEO_CACHE)} Pfade"))
        rows.append(("Zwischenspeicher Fang", str(len(getattr(snap, "_PT_CACHE", {})))))
        try:
            fs = glob.glob(os.path.join(recolor.temp_dir(), "*.pdf"))
            mb = sum(os.path.getsize(f) for f in fs) / 2 ** 20
            rows.append(("Temporäre Dateien", f"{len(fs)} ({mb:,.0f} MB)".replace(",", ".")))
        except Exception:
            pass
        return rows

    def _mem_dialog(self):
        """279: Speicher und Leistung anzeigen, „Aufräumen“ gibt nicht mehr benötigte Fassungen und Dokumente frei."""
        from PySide6.QtWidgets import QFormLayout, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Speicher und Leistung")
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        lay.addLayout(form)
        labels = {}

        def fill():
            for name, val in self._mem_stats():
                if name not in labels:
                    labels[name] = QLabel(val)
                    form.addRow(name + ":", labels[name])
                else:
                    labels[name].setText(val)
        fill()
        note = QLabel("Rückgängig hält höchstens 30 Schritte; ältere Fassungen gibt PrimeView selbst frei. "
                      "„Aufräumen“ schließt zusätzlich alle für die Anzeige geöffneten Dokumente und leert die "
                      "Zwischenspeicher – die Seiten werden danach neu aufgebaut.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b_clean = bb.addButton("Aufräumen", QDialogButtonBox.ActionRole)
        bb.rejected.connect(dlg.reject)
        bb.button(QDialogButtonBox.Close).setText("Schließen")

        def clean():
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._mem_cleanup()
            finally:
                QApplication.restoreOverrideCursor()
            fill()
        b_clean.clicked.connect(clean)
        lay.addWidget(bb)
        tm = QTimer(dlg)
        tm.timeout.connect(fill)
        tm.start(2000)
        dlg.exec()

    def _mem_cleanup(self):
        """279: nicht mehr benötigte Fassungen freigeben, Anzeige-Dokumente schließen, Zwischenspeicher leeren."""
        import gc
        from . import objsel
        if self.doc is not None:
            self.doc.prune_sources()
        try:
            self.worker.release(5)
        except Exception:
            pass
        with objsel._lock:
            objsel._cache.clear()
            objsel._order.clear()
        objsel._GEO_CACHE.clear()
        gc.collect()
        self._reset_renders()

    def _objmgr_visible(self, v):
        """Dock per X geschlossen: Häkchen nachführen (nicht beim Minimieren/Beenden)."""
        try:
            if self.isMinimized() or not self.isVisible():
                return
            self.a_objmgr.blockSignals(True)
            self.a_objmgr.setChecked(bool(v))
            self.a_objmgr.blockSignals(False)
            if hasattr(self, "obj_side"):
                self.obj_side.setVisible(not v)
            if not v and getattr(self.settings, "objmgr_on", False):
                self.settings.objmgr_on = False
                self.settings.save()
        except RuntimeError:
            pass

    def _panel_width(self):
        """327: Breite der Seitenleiste – zuletzt gezogene, sonst aus der Miniaturgröße."""
        w = int(getattr(self.settings, "panel_w", 0) or 0)
        return w if w >= 80 else max(200, min(self.settings.thumb_size, THUMB_LAZY) * 2 + 70)

    def _objmgr_width(self):
        """327: Breite des Objektmanagers – zuletzt gezogene, sonst 420 px."""
        w = int(getattr(self.settings, "objmgr_w", 0) or 0)
        return w if w >= 120 else 420

    def _remember_layout(self):
        """327: Fenster und Breiten der Seitenleisten merken (beim Schließen und vor dem Ausblenden)."""
        st = self.settings
        try:
            if self.dock.isVisible() and not self.dock.isFloating() and self.dock.width() >= 80:
                st.panel_w = int(self.dock.width())
            if self.objmgr_dock.isVisible() and not self.objmgr_dock.isFloating() and self.objmgr_dock.width() >= 120:
                st.objmgr_w = int(self.objmgr_dock.width())
            st.win_geom = bytes(self.saveGeometry().toBase64()).decode("ascii")
        except Exception:
            pass

    def restore_window(self):
        """327: gespeicherte Fenstergröße/-lage wiederherstellen. True = erledigt (dann show() statt maximiert)."""
        g = str(getattr(self.settings, "win_geom", "") or "")
        if not g:
            return False
        try:
            from PySide6.QtCore import QByteArray
            return bool(self.restoreGeometry(QByteArray.fromBase64(g.encode("ascii"))))
        except Exception:
            return False

    def restore_dock_widths(self):
        """327: nach dem Anzeigen die gespeicherten Breiten setzen (vorher kennt Qt die Fenstergröße nicht)."""
        docks, ws = [], []
        if self.dock.isVisible() and not self.dock.isFloating():
            docks.append(self.dock)
            ws.append(self._panel_width())
        if self.objmgr_dock.isVisible() and not self.objmgr_dock.isFloating():
            docks.append(self.objmgr_dock)
            ws.append(self._objmgr_width())
        if docks:
            self.resizeDocks(docks, ws, Qt.Horizontal)

    def _set_objmgr(self, on):
        if not on and self.objmgr_dock.isVisible():
            self._remember_layout()
        self.objmgr_dock.setVisible(bool(on))
        self.obj_side.setVisible(not on)
        if on:
            self.resizeDocks([self.objmgr_dock], [self._objmgr_width()], Qt.Horizontal)
        self.settings.objmgr_on = bool(on)
        self.settings.save()
        if on:
            self.objmgr.schedule(0)

    def _build_thumbs(self):
        dock = QDockWidget("Seiten", self)
        dock.setObjectName("pages")
        dock.setFeatures(QDockWidget.DockWidgetMovable)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        row = QHBoxLayout()
        self.thumb_info = QLabel("")
        self.thumb_info.setObjectName("muted")
        row.addWidget(self.thumb_info, 1)
        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(60, THUMB_MAX)          # 313: bis 640 (vorher 320)
        self.size_slider.setValue(int(self.settings.thumb_size))
        self.size_slider.setFixedWidth(120)
        self.size_slider.setToolTip("Größe der Miniaturen")
        self.size_slider.valueChanged.connect(self._on_thumb_size)
        row.addWidget(QLabel("Größe"))
        row.addWidget(self.size_slider)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.setSpacing(4)
        self.btn_select = QToolButton()
        self.btn_select.setText("Auswählen")
        self.btn_select.setCheckable(True)
        self.btn_select.setToolTip("Auswahlmodus: Antippen markiert mehrere Seiten (für Touch)")
        self.btn_select.toggled.connect(self._set_select_mode)
        row2.addWidget(self.btn_select)
        self.btn_sel_all = QToolButton()
        self.btn_sel_all.setText("Alle")
        self.btn_sel_all.clicked.connect(self.thumbs_select_all_touch)
        row2.addWidget(self.btn_sel_all)
        self.btn_sel_none = QToolButton()
        self.btn_sel_none.setText("Keine")
        self.btn_sel_none.clicked.connect(lambda: self.thumbs.clearSelection())
        row2.addWidget(self.btn_sel_none)
        row2.addStretch(1)
        self.btn_menu = QToolButton()
        self.btn_menu.setText("⋮")
        self.btn_menu.setToolTip("Menü für die markierten Seiten")
        self.btn_menu.setMinimumWidth(32)
        self.btn_menu.clicked.connect(self._thumb_menu_button)
        row2.addWidget(self.btn_menu)
        lay.addLayout(row2)
        self.thumbs = ThumbList()
        self.thumbs.set_thumb_size(self.settings.thumb_size)
        self.thumbs.activated_page.connect(self._on_thumb_clicked)
        self.thumbs.pressed_left.connect(self._deselect_objects)
        self.thumbs.moved.connect(self._on_thumbs_moved)
        self.thumbs.files_dropped.connect(self._on_thumbs_files)
        self.thumbs.context.connect(self._thumb_menu)
        self.thumbs.itemSelectionChanged.connect(self._update_actions)
        self.thumbs.itemSelectionChanged.connect(self._update_thumb_info)
        self.thumbs.itemSelectionChanged.connect(
            lambda: self.a_crop.isChecked() and self._crop_fill_spins() if hasattr(self, "a_crop") else None)
        self.thumbs.verticalScrollBar().valueChanged.connect(lambda _v: self._thumb_timer.start())
        self.thumbs.resized.connect(lambda: self._thumb_timer.start())                  # 313
        lay.addWidget(self.thumbs, 1)
        dock.setWidget(w)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        self.resizeDocks([dock], [self._panel_width()], Qt.Horizontal)          # 327: zuletzt gezogene Breite
        self.dock = dock
        self._thumb_timer = QTimer(self)
        self._thumb_timer.setSingleShot(True)
        self._thumb_timer.setInterval(250)
        self._thumb_timer.timeout.connect(self._request_thumbs)
        self.a_panel = QAction("Seitenleiste", self)
        self.a_panel.setShortcut(QKeySequence(Qt.Key_F9))
        self.a_panel.setCheckable(True)
        self.a_panel.setChecked(self.settings.panel_visible)
        self.a_panel.setToolTip("Miniaturleiste ein-/ausblenden (F9)")
        self.a_panel.toggled.connect(self._toggle_panel)
        self.addAction(self.a_panel)
        # 273: Ein-/Ausklappen wie beim Objektmanager rechts – ◂ in der Titelzeile, schmale Leiste mit ▸ am linken Rand
        title = QWidget()
        tl = QHBoxLayout(title)
        tl.setContentsMargins(6, 3, 3, 3)
        tl.addWidget(QLabel("Seiten"))
        tl.addStretch()
        collapse = QToolButton()
        collapse.setText("◂")
        collapse.setAutoRaise(True)
        collapse.setToolTip("Seitenleiste nach links einklappen (F9)")
        collapse.clicked.connect(lambda: self.a_panel.setChecked(False))
        tl.addWidget(collapse)
        dock.setTitleBarWidget(title)
        self.pages_side = QToolBar("Seitenleiste einblenden")
        self.pages_side.setObjectName("pages_side")
        self.pages_side.setMovable(False)
        self.pages_side.setOrientation(Qt.Vertical)
        a_open = QAction("▸", self)
        a_open.setToolTip("Seitenleiste ausklappen (F9)")
        a_open.triggered.connect(lambda: self.a_panel.setChecked(True))
        self.pages_side.addAction(a_open)
        self.addToolBar(Qt.LeftToolBarArea, self.pages_side)
        dock.setVisible(self.settings.panel_visible)
        self.pages_side.setVisible(not self.settings.panel_visible)

    def _toggle_panel(self, on):
        if not on and self.dock.isVisible():
            self._remember_layout()
        self.dock.setVisible(on)
        if on:
            QTimer.singleShot(0, lambda: self.resizeDocks([self.dock], [self._panel_width()], Qt.Horizontal))
        if hasattr(self, "pages_side"):
            self.pages_side.setVisible(not on)
        self.settings.panel_visible = on
        self.settings.save()

    def _compare_bar(self):
        w = QWidget()
        w.setObjectName("toolbar")
        lay = FlowRow(w)                     # bricht bei Platzmangel um (1.15.6)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.addWidget(QLabel("Links: Seite"))
        self.cmp_left = QSpinBox()
        _hide_spin_buttons(self.cmp_left)
        self.cmp_left.setFixedWidth(58)
        self.cmp_left.setMinimum(1)
        self.cmp_left.setKeyboardTracking(False)
        self.cmp_left.valueChanged.connect(lambda v: self.goto(v - 1))
        lay.addWidget(self.cmp_left)
        lay.addSpacing(24)
        lay.addWidget(QLabel("Rechts: Seite"))
        self.cmp_right = QSpinBox()
        _hide_spin_buttons(self.cmp_right)
        self.cmp_right.setFixedWidth(58)
        self.cmp_right.setMinimum(1)
        self.cmp_right.setKeyboardTracking(False)
        self.cmp_right.valueChanged.connect(lambda v: self.canvas2.goto(v - 1))
        lay.addWidget(self.cmp_right)
        lay.addSpacing(24)
        hint = QLabel("Klick in eine Seite: Zoom, Drehen und Umrisse wirken dort · Kette = synchron")
        hint.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        hint.setToolTip("Klick in eine Seite: Zoom und Drehen wirken auf diese Seite "
                        "(Kennzeichen „● aktiv“).\nKette in der Werkzeugleiste: Zoom, Bildlauf und "
                        "Umrisse beider Seiten synchron – aus: jede Seite für sich.\nKlick in die Miniaturleiste: Drehen wirkt "
                        "auf die markierten Miniaturen.\nRechtsklick auf eine Miniatur → "
                        "„Rechts im Vergleich anzeigen“.\nEsc beendet den Vergleich.")
        # darf schrumpfen, damit die Leiste das Fenster nie breiter als den Bildschirm macht
        hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hint.setMinimumWidth(0)
        hint.setObjectName("muted")
        lay.addWidget(hint, 1)
        lay.addSpacing(12)
        b = QToolButton()
        b.setText("✕ Beenden")
        b.setToolTip("Zurück zur vorherigen Ansicht (Esc)")
        b.clicked.connect(self.exit_compare)
        lay.addWidget(b)
        return w

    def _build_status(self):
        sb = self.statusBar()
        self.st_page = QLabel("")
        self.st_color = QLabel("")
        self.st_outline = QLabel(
            "Umrisse: <span style='color:#ff8c00'>■</span> Spotfarbe  "
            "<span style='color:#e6007e'>■</span> Schnitt/Stanz  "
            "<span style='color:#00b4c8'>■</span> Weiß/Lack  "
            "<span style='color:#ff2020'>■</span> doppelt   ")
        self.st_outline.setToolTip(outl.DOUBLE_TIP)
        self.st_outline.hide()
        self.st_sel = QLabel("")                    # Objektauswahl mit Farbfeldern (seit 1.13.0, Punkt 156)
        self.st_sel.setTextFormat(Qt.RichText)
        self.st_sel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.st_sel.setTextInteractionFlags(Qt.NoTextInteraction)
        for lb in (self.st_page, self.st_color, self.st_outline):     # schrumpfen statt das Fenster zu verbreitern
            lb.setMinimumWidth(60)                                    # (1.15.6)
        sb.addWidget(self.st_page, 0)               # Seitenformat links (seit 1.13.2, Punkt 169)
        sb.addWidget(self.st_sel, 4)
        sb.addPermanentWidget(self.st_outline)
        self.st_viewer = QToolButton()                 # 255: Viewer-Modus
        self.st_viewer.setText("Viewer-Modus ▾")
        self.st_viewer.setAutoRaise(True)
        self.st_viewer.setPopupMode(QToolButton.InstantPopup)
        vm = QMenu(self.st_viewer)
        vm.addAction("Diese Seite bearbeiten …", self._viewer_edit_page)
        vm.addAction("Viewer-Modus beenden (alles bearbeiten)", self._viewer_off)
        self.st_viewer.setMenu(vm)
        self.st_viewer.hide()
        sb.addPermanentWidget(self.st_viewer)
        sb.addPermanentWidget(self.st_color)
        self._update_color_status()

    def _apply_canvas_bg(self):
        col = QColor(52, 54, 58) if self.dark else QColor(196, 199, 204)
        for c in (self.canvas, self.canvas2):
            c.set_background(col)
        # Trennlinie im Vergleich: im hellen Design hell (pf_style nimmt die Rahmenfarbe)
        self.split.setHandleWidth(4)
        self.split.setStyleSheet("" if self.dark else
                                 "QSplitter::handle { background: #e4e6ea; }")

    # =====================================================================
    # Farbe
    # =====================================================================
    def _configure_color(self):
        path, desc = find_cmyk_profile(self.settings.cmyk_profile)
        icc = None
        if path:
            try:
                with open(path, "rb") as f:
                    icc = f.read()
            except OSError:
                icc, desc = None, None
        self.cmyk_desc = desc if icc else None
        from . import colors as _colors
        _colors.set_cmyk_path(path if icc else None)
        mon = monitor_profile(self.settings.monitor_profile)
        self.mon_desc = profile_name(mon)
        self.icc = icc
        self.worker.configure(icc, self.settings.prefer_output_intent, MonitorTransform(mon))

    def _update_color_status(self):
        cm = self.cmyk_desc or "ISO Coated v2 nicht gefunden (MuPDF-Standard)"
        oi = " (Output Intent der PDF hat Vorrang)" if self.settings.prefer_output_intent else ""
        self._color_full = f"CMYK: {cm}{oi}   ·   Monitor: {self.mon_desc}  "
        self._color_short = f"CMYK: {cm}{oi}  "
        self.st_color.setToolTip(f"CMYK: {cm}{oi}\nMonitor: {self.mon_desc}")
        self._fit_color_status()

    def _fit_color_status(self):
        """Bei Platzmangel in der Statusleiste fällt zuerst das Monitorprofil weg (Punkt 191, seit 1.15.0)."""
        full = getattr(self, "_color_full", None)
        if full is None:
            return
        fm = self.st_color.fontMetrics()
        sel_w = self.st_sel.sizeHint().width() if self.st_sel.text() else 0
        used = self.st_page.sizeHint().width() + sel_w + (self.st_outline.sizeHint().width()
                                                          if self.st_outline.isVisible() else 0)
        avail = self.statusBar().width() - 40
        txt = full if used + fm.horizontalAdvance(full) <= avail else self._color_short
        if self.st_color.text() != txt:
            self.st_color.setText(txt)

    # =====================================================================
    # Datei
    # =====================================================================
    def open_dialog(self):
        if not self._confirm_discard():
            return
        start = self.settings.last_dir or (os.path.dirname(self.doc.display_path) if self.doc else "")
        p, _ = QFileDialog.getOpenFileName(self, "PDF, SVG, AI oder Bild öffnen", start, svgdoc.FILE_FILTER)
        if p:
            self.open_file(p, confirmed=True)

    def open_file(self, path, confirmed=False, keep_page=None, force_edit=False):
        if not confirmed and not self._confirm_discard():
            return False
        svg = ai = img = None
        slimmed = None
        self._merged_msg = None
        kind = svgdoc.kind_of(path)            # nach dem Inhalt (Punkt 111), sonst nach der Endung
        if kind is None or kind == "ps":
            QMessageBox.warning(self, APP_NAME, f"{os.path.basename(path)}\n\n" + (
                "PostScript/EPS wird nicht unterstützt – bitte als PDF speichern." if kind == "ps"
                else "Dateiformat nicht erkannt. PrimeView öffnet PDF, SVG, Illustrator (mit PDF-Kompatibilität) "
                     "sowie JPEG-, PNG- und TIFF-Bilder."))
            return False
        try:
            if kind == "svg":
                svg = self._convert_svg(path)
                if svg is None:
                    return False
                doc = Document(svg.pdf)
                doc.origin = os.path.abspath(path)
            elif kind == "ai":
                ai = self._convert_ai(path)
                if ai is None:
                    return False
                doc = Document(ai.pdf)
                doc.origin = os.path.abspath(path)
            elif kind == "image":
                img = self._convert_image(path)
                if img is None:
                    return False
                doc = Document(img.pdf)
                doc.origin = os.path.abspath(path)
            else:
                from .document import pv_prepare, estimate_prep, VIEWER_SEC, has_pv_state
                orig_path = path
                slimmed = self._slim_pdf(path)          # 311: aufgeblähten Seiteninhalt bereinigen (Kopie)
                if slimmed is not None:
                    path = slimmed.pdf
                prep = None
                big = None
                if not force_edit:                  # 295: Viewer-Modus zuerst prüfen (schnell, ohne Aufbereitung)
                    est0 = estimate_prep(path)
                    if est0["seconds"] > VIEWER_SEC:
                        big = est0
                if big is None:
                    merged = self._merge_pdf(path)  # 335: CAD-Linien zusammenfassen (Kopie)
                    if merged is not None:
                        path = merged.pdf
                        self._merged_msg = merged.message()
                        if slimmed is None:
                            slimmed = merged
                if big is None:
                    try:
                        prep = pv_prepare(path)     # 288: PrimeView-Konturen samt Überfüllung wiederherstellen
                    except Exception:
                        prep = None
                if prep:
                    doc = Document(prep[0])
                    doc.origin = os.path.abspath(orig_path)
                    doc.pv_tmp = prep[0]
                    try:
                        nrest = doc.restore_pv(prep[1])
                    except Exception:
                        nrest = 0
                    if nrest:
                        self.statusBar().showMessage(
                            f"{nrest} Schneidekontur(en) mit Überfüllung aus PrimeView wiederhergestellt – "
                            f"wieder bearbeitbar", 8000)
                else:
                    doc = Document(path)
                    if slimmed is not None:
                        doc.origin = os.path.abspath(orig_path)
                    if big is not None:
                        doc.viewer = True
                        doc.viewer_est = big
                        doc.pv_pending = has_pv_state(path)     # beim Wechsel zur Bearbeitung wiederherstellen
            # 255: Viewer-Modus, wenn die Aufbereitung zur Bearbeitung voraussichtlich zu lange dauert
            if not force_edit and kind not in ("svg", "image", "pdf") and not getattr(doc, "viewer", False):
                from .document import estimate_prep, VIEWER_SEC
                est = estimate_prep(doc.sources[0].path)
                if est["seconds"] > VIEWER_SEC:
                    doc.viewer = True
                    doc.viewer_est = est
        except PermissionError:
            QMessageBox.warning(self, APP_NAME, "Die Datei ist passwortgeschützt und kann nicht "
                                "geöffnet werden.")
            return False
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Die Datei konnte nicht geöffnet werden:\n{e}")
            return False
        if spots.configure(spots.proofview_config()):
            self._configure_color()       # Bibliothekseinstellung in ProofView geändert
        if self.doc is not None:
            self._old_temps += self.doc.temp_files()
        doc.spot = bool(self.settings.spot_library)
        doc.box = self.settings.page_box if self.settings.page_box in (pboxes.TRIM, pboxes.MEDIA, pboxes.ALL) \
            else pboxes.TRIM
        if doc.box == pboxes.ALL:
            try:
                doc._apply_rules()
            except Exception:
                pass
        doc.view_layers = (self._layer_hidden, True)        # Ebenen-Einstellung gilt auch für neue Dokumente
        doc.layer_lock = self._layer_locked
        self.doc = doc
        pagetext.release()
        self._drop_temps()
        self.thumb_cache.clear()
        self.thumb_last = {}
        self.settings.last_dir = os.path.dirname(doc.display_path)
        self._add_recent(doc.display_path)
        self._apply_mode(rebuild=False)
        carry, self._guides_carry = self._guides_carry, None
        self.guides.reset(doc.pages, carry)            # 320: Hilfslinien gelten nur bis zum Schließen
        for c in (self.canvas, self.canvas2):
            c.fit = "page"
            c.set_document(doc)
        self._fill_thumbs()
        page = 0 if keep_page is None else min(keep_page, len(doc.pages) - 1)
        self.goto(page)
        if kind == "pdf" and slimmed is not None:
            msg = slimmed.message()
            mm = getattr(self, "_merged_msg", None)
            if mm and mm != msg:
                msg += " · " + mm
            self.statusBar().showMessage(msg, 15000)
        if self._mode() == "compare":
            self.canvas2.goto(min(page + 1, len(doc.pages) - 1))
        for c in (self.canvas, self.canvas2):
            c.apply_fit("page")
        self._after_change(rebuild=False)
        if svg is not None:
            w, h = svg.size_mm
            msg = (f"SVG umgewandelt: {w:.1f} × {h:.1f} mm".replace(".", ",")
                   + "".join(" · " + n for n in svg.notes))
            self.statusBar().showMessage(msg, 20000 if svg.notes else 8000)
        if ai is not None:
            self.statusBar().showMessage("Illustrator-Datei: " + " · ".join(ai.notes), 12000)
        if img is not None:
            self.statusBar().showMessage(img.message(), 20000)
        self._update_viewer_status()
        if doc.viewer:
            QTimer.singleShot(0, lambda d=doc: self._viewer_notice(d))
        elif keep_page is None:
            QTimer.singleShot(0, lambda d=doc: self._check_foreign_cuts(d))
        return True

    # ---- Viewer-Modus (Punkt 255) ----------------------------------------------------------------------------------
    VIEWER_ACTIONS = ("a_select", "a_crop", "a_rect", "a_ellipse", "a_line", "a_measure", "a_outline", "a_fitpage", "a_grow",
                      "a_clean", "a_edge", "a_split", "a_recolor", "a_corel", "a_cocut", "a_pf_editor", "a_props",
                      "a_repeat")

    @staticmethod
    def _secs_text(sec):
        sec = float(sec)
        if sec < 90:
            return f"etwa {max(1, round(sec))} s"
        if sec < 5400:
            return f"etwa {round(sec / 60)} min"
        return f"etwa {sec / 3600:.1f} h".replace(".", ",")

    def _viewer_notice(self, doc):
        """Hinweis nach dem Öffnen im Viewer-Modus: nur anzeigen, eine Seite bearbeiten oder trotzdem alles bearbeiten."""
        if doc is not self.doc or not doc.viewer:
            return
        est = doc.viewer_est or {}
        n_obj = f"{est.get('page_objs', 0):,}".replace(",", ".")
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME + " – Viewer-Modus")
        box.setIcon(QMessageBox.Information)
        box.setText("Große Datei – geöffnet im Viewer-Modus (nur anzeigen).")
        box.setInformativeText(
            f"Die Aufbereitung zur Bearbeitung (Objekte auswählen, Schneidekonturen, Umrisse, Farben ersetzen …) würde "
            f"voraussichtlich {self._secs_text(est.get('seconds', 0))} dauern (bis zu ca. {n_obj} Objekte auf einer "
            f"Seite). Anzeigen, Zoomen, Blättern, Drucken und Seiten verwalten gehen ohne Wartezeit.\n\n"
            f"„Diese Seite bearbeiten“ öffnet nur die aktuelle Seite als eigenes Dokument zur Bearbeitung.")
        b_view = box.addButton("Nur anzeigen", QMessageBox.AcceptRole)
        b_page = box.addButton("Diese Seite bearbeiten …", QMessageBox.ActionRole)
        b_all = box.addButton("Trotzdem alles bearbeiten", QMessageBox.DestructiveRole)
        box.setDefaultButton(b_view)
        box.exec()
        c = box.clickedButton()
        if c is b_page:
            self._viewer_edit_page()
        elif c is b_all:
            self._viewer_off()

    def _viewer_edit_page(self):
        """Aktuelle Seite als eigene PDF öffnen und zur Bearbeitung aufbereiten (Viewer-Modus, 255)."""
        doc = self.doc
        if not doc:
            return
        cv = self.active
        it = cv.current_item() if cv is not None else None
        ref = it.ref if it is not None else (doc.pages[0] if doc.pages else None)
        if ref is None:
            return
        from .document import extract_page, estimate_prep
        src = doc.sources[ref.src]
        stem = os.path.splitext(os.path.basename(doc.display_path))[0]
        pos = doc.find(ref.uid) + 1
        out = os.path.join(recolor.temp_dir(), f"{stem}_Seite{pos}.pdf")
        k = 2
        while os.path.exists(out):
            out = os.path.join(recolor.temp_dir(), f"{stem}_Seite{pos}_{k}.pdf")
            k += 1
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                extract_page(src.path, ref.index, out)
                est = estimate_prep(out)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Seite konnte nicht herausgelöst werden:\n{e}")
            return
        if est["seconds"] > 3 and QMessageBox.question(
                self, APP_NAME, f"Die Aufbereitung dieser Seite dauert voraussichtlich {self._secs_text(est['seconds'])} "
                "(erste Objektauswahl bzw. Hervorhebung der Schneidekonturen). Seite jetzt zur Bearbeitung öffnen?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        if self.open_file(out, force_edit=True):
            self.statusBar().showMessage(f"Seite {pos} aus „{os.path.basename(doc.display_path)}“ zur Bearbeitung "
                                         "geöffnet – „Speichern unter“ speichert nur diese Seite", 12000)

    def _viewer_off(self):
        """Viewer-Modus beenden: alles wird wie gewohnt aufbereitet (bei Bedarf, seitenweise)."""
        if not self.doc or not self.doc.viewer:
            return
        if not self.doc.modified and len(self.doc.sources) == 1 and slim.needs_merge(self.doc.sources[0].path):
            # 335: CAD-Plan – mit zusammengefassten Linien neu öffnen (sonst ist die Bearbeitung kaum möglich)
            p_ = self.doc.display_path
            pg_ = self.canvas.current()
            self._guides_carry = self.guides.export(self.doc.pages)
            if self.open_file(p_, confirmed=True, keep_page=pg_, force_edit=True):
                return
        if getattr(self.doc, "pv_pending", False) and not self.doc.modified:
            # 295: aus PrimeView gespeicherte Datei – jetzt mit Wiederherstellen der Zuweisungen öffnen
            p_ = self.doc.display_path
            pg_ = self.canvas.current()
            self._guides_carry = self.guides.export(self.doc.pages)
            if self.open_file(p_, confirmed=True, keep_page=pg_, force_edit=True):
                self.statusBar().showMessage("Viewer-Modus beendet – Zuweisungen aus PrimeView wiederhergestellt", 10000)
                return
        self.doc.viewer = False
        self._update_actions()
        self._update_viewer_status()
        for c in (self.canvas, self.canvas2):
            try:
                c.refresh_cutlines()
            except Exception:
                pass
        QTimer.singleShot(0, lambda d=self.doc: self._check_foreign_cuts(d))
        self.statusBar().showMessage("Viewer-Modus beendet – die erste Bearbeitung je Seite kann lange dauern", 10000)

    def _update_viewer_status(self):
        btn = getattr(self, "st_viewer", None)
        if btn is None:
            return
        on = bool(self.doc is not None and self.doc.viewer)
        btn.setVisible(on)
        if on:
            est = self.doc.viewer_est or {}
            btn.setToolTip("Große Datei: nur anzeigen – die Aufbereitung zur Bearbeitung würde voraussichtlich "
                           f"{self._secs_text(est.get('seconds', 0))} dauern.\nKlick: eine Seite bearbeiten oder "
                           "Viewer-Modus beenden.")

    def _check_foreign_cuts(self, doc):
        """Nach dem Öffnen (Punkt 89): Schneidekonturen in fremden Spotfarben (alles außer der eingestellten, Vorgabe
        CutPath) in PrimeView-Schneidekonturen umwandeln – je Spotfarbe laut Merkliste immer / nie / fragen. Umwandeln =
        Farbregel Spotfarbe → CutPath (wie „Farben ersetzen“ mit Schneide-Spotfarbe, Punkt 85): geschlossene Konturen
        werden PrimeView-Konturen, offene Linien umbenannt; ein Rückgängig-Schritt."""
        if doc is not self.doc or not doc.pages or getattr(doc, "viewer", False):
            return
        from . import spotlib
        target = recolor.cut_default()
        cmap = dict(getattr(self.settings, "cut_map", {}) or {})
        ask = bool(getattr(self.settings, "cut_ask", True))
        try:
            names = set()
            for si in sorted({r.src for r in doc.pages}):
                names |= recolor.file_cut_spots(doc.sources[si].path)
        except Exception:
            return
        tn = spotlib.norm(target)
        # 259: Flex-cut (Thru-cut) wird nie in die Kiss-cut-Spotfarbe umgewandelt
        names = {n for n in names if spotlib.norm(n) != tn and cmap.get(n) != "never" and not recolor.is_flex_name(n)}

        def is_auto(n):                         # 263: bekannte Kiss-cut-Namen ohne Rückfrage (Merkliste „nie“ gilt)
            return cmap.get(n) == "always" or (recolor.is_kiss_name(n) and cmap.get(n) != "never")
        if not names or (not ask and not any(is_auto(n) for n in names)):
            return
        try:
            cols = doc.colors()
        except Exception:
            return
        found = {}
        for dk, u in cols.items():
            if not recolor.is_spot_key(dk) or not u.stroke:
                continue
            n = dk[0][1]
            if n in names:
                f = found.setdefault(n, [dk, 0, set()])
                f[1] += u.stroke
                f[2] |= u.spages
        if not found:
            return
        auto = [n for n in found if is_auto(n)]
        rest = [n for n in found if n not in auto]
        chosen = list(auto)
        if rest and ask:
            from .dialogs import ForeignCutDialog, _pages_text
            rows = [(n, found[n][1], _pages_text(sorted(found[n][2]))) for n in sorted(rest, key=str.lower)]
            try:
                n_open0 = self._count_open_cuts(doc, rest, found)
            except Exception:
                n_open0 = 0
            dlg = ForeignCutDialog(rows, target, self, dedup=bool(getattr(self.settings, "cut_dedup", True)),
                                   close_tol=float(getattr(self.settings, "cut_close_tol", 0.5)), nopen=n_open0)
            ok = dlg.exec()
            pick = dlg.chosen() if ok else []
            if ok:
                self.settings.cut_dedup = dlg.dedup()
                self.settings.cut_close_tol = dlg.close_tol()
                self.settings.save()
            if dlg.remember():
                for n in dlg.names():
                    cmap[n] = "always" if n in pick else "never"
                self.settings.cut_map = cmap
                self.settings.save()
            chosen += pick
        if not chosen or doc is not self.doc:
            return
        if chosen == auto:
            # 263: nur automatische Umwandlung – erst bei der ersten Bearbeitung, beim Speichern bzw. bei einer Übergabe
            # (die Datei gilt nach dem Öffnen nicht als geändert)
            doc.pending_conv = {"chosen": list(chosen), "found": found, "auto": list(auto), "rest": [],
                                "base": len(doc._undo)}
            self.statusBar().showMessage(
                f"Schneidekonturen in {', '.join(sorted(chosen, key=str.lower))} werden bei der ersten Bearbeitung "
                f"(bzw. beim Speichern oder Übergeben) in PrimeView-Schneidekonturen „{target}“ umgewandelt", 10000)
            return
        self._run_cut_conv(doc, chosen, found, auto, rest)

    def _flush_cut_conv(self, squash_last=False):
        """263: aufgeschobene automatische Umwandlung jetzt ausführen. squash_last: mit dem letzten Rückgängig-Schritt
        (der ersten Bearbeitung) zusammenfassen."""
        doc = self.doc
        pc = getattr(doc, "pending_conv", None) if doc else None
        if not pc:
            return False
        doc.pending_conv = None
        n0 = len(doc._undo) - 1 if squash_last and len(doc._undo) > pc.get("base", 0) else None
        ok = self._run_cut_conv(doc, pc["chosen"], pc["found"], pc["auto"], pc["rest"])
        if ok and n0 is not None and n0 >= 0:
            try:
                doc.squash_undo(n0)
            except Exception:
                pass
        return ok

    def _run_cut_conv(self, doc, chosen, found, auto, rest):
        """Umwandlung der fremden Schneide-Spotfarben `chosen` ausführen (Punkt 89/263). Rückgabe: geändert?"""
        from . import spotlib
        target = recolor.cut_default()
        try:
            hit = spotlib.lookup(target, spots.libs())
        except Exception:
            hit = None
        tname, lab = (hit[2], tuple(round(float(v), 2) for v in hit[0])) if hit else (target, recolor.CUT_LAB)
        rules = dict(doc.rules)
        for n in chosen:
            rules[(found[n][0], "a")] = (tname, lab)
        nopen = self._count_open_cuts(doc, chosen, found)
        self._pages_before = list(doc.pages)
        n_undo = len(doc._undo)
        dedup = bool(getattr(self.settings, "cut_dedup", True))
        tol_mm = float(getattr(self.settings, "cut_close_tol", 0.5) or 0.0)
        dd = (0, 0, 0)
        closed = [0, 0]                         # verkettete/geschlossene Ringe, übrige offene Linien (Punkt 146)

        def work(prog):
            nonlocal dd
            ch = doc.set_rules(rules, prog)
            if ch and dedup:
                try:
                    dd = doc.dedup_conv_cuts([tname, target], lab, prog)
                except Exception:
                    dd = (0, 0, 0)
            if ch and nopen and tol_mm > 0:
                try:
                    closed[:] = self._close_open_cuts(doc, chosen, found, tname, lab, tol_mm, prog)
                except Exception:
                    pass
            if ch:
                doc.squash_undo(n_undo)
            return ch
        try:
            changed = self._busy(work, "Schneidekonturen werden umgewandelt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Umwandeln fehlgeschlagen:\n{e}")
            return False
        if not changed:
            return False
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        msg = (f"Schneidekonturen in {', '.join(sorted(chosen, key=str.lower))} in PrimeView-Schneidekonturen „{tname}“ "
               "umgewandelt" + (" (laut Merkliste)" if auto and not rest else ""))
        if closed[0]:
            msg += f" · {closed[0]} offene Kontur(en) geschlossen bzw. verkettet"
        if nopen:
            left = closed[1] if closed[0] or tol_mm > 0 else nopen
            if left:
                msg += f" · {left} offene Linie(n) bleiben offene Schneidelinien ohne Überfüllung (rot markiert)"
        if dd[0] or dd[1]:
            msg += f" · {dd[0] + dd[1]} doppelte Schnittkontur(en) entfernt"
        if dd[2]:
            msg += f" · {dd[2]} offene Linie(n) teilweise doppelt belassen (rot markiert)"
        self.statusBar().showMessage(msg + " – speichern mit „Speichern unter“ (Strg+Z nimmt es zurück)", 15000)
        return True

    def _close_open_cuts(self, doc, names, found, tname, lab, tol_mm, prog=None):
        """Nach dem Umwandeln (Punkt 146): offene Linien der umgewandelten Spotfarben je Seite schließen bzw. zu Ringen
        verketten (Toleranz tol_mm) – sie werden PrimeView-Schneidekonturen in `tname`, die übrigen bleiben offene
        Schneidelinien. Rückgabe [Ringe, übrige offene Linien]."""
        from . import objsel
        want = set(names)
        pos = set()
        for n in names:
            pos |= found[n][2]
        tol = tol_mm * 72.0 / 25.4
        rings = left = 0
        for uid in [doc.pages[p - 1].uid for p in sorted(pos) if 1 <= p <= len(doc.pages)]:
            i = doc.find(uid)
            if i < 0:
                continue
            ref = doc.pages[i]
            po = objsel.page_objects(doc.sources[ref.src].path, ref.index, raw=True)   # umgewandelte zählen mit
            items = []
            for o in po.objs:
                if not o.visible or not o.scol or not o.subs or o.kind not in ("stroke", "both"):
                    continue
                if not (set(objsel._spot_names(o.scol[0])) & want):
                    continue
                if any(not sb[3] for sb in o.subs):
                    objsel.parts(po, o.idx)
                    if o.part_sub and len(o.part_sub) > 1:
                        items += [(o.idx, k) for k, s_ in enumerate(o.part_sub)
                                  if s_ is not None and not o.subs[s_][3]]
                    elif all(not sb[3] for sb in o.subs):
                        items.append(o.idx)
            if not items:
                continue
            rep = {}
            doc.convert_file_cuts(ref, items, lambda _n: lab, prog, tol=tol, keep_open=True, name=tname, report=rep)
            rings += rep.get("rings", 0)
            left += len(rep.get("left", ()))
        return [rings, left]

    def _count_open_cuts(self, doc, names, found):
        """Offene Linien (ohne Fläche) in den gewählten Schneide-Spotfarben zählen – sie werden nur umbenannt."""
        from . import objsel
        want = set(names)
        pos = set()
        for n in names:
            pos |= found[n][2]
        nopen = 0
        for p in sorted(pos):
            if not 1 <= p <= len(doc.pages):
                continue
            ref = doc.pages[p - 1]
            try:
                po = objsel.page_objects(doc.sources[ref.src].path, ref.index)
            except Exception:
                continue
            for o in po.objs:
                if not o.scol or o.kind not in ("stroke", "both"):
                    continue
                if not (set(objsel._spot_names(o.scol[0])) & want):
                    continue
                nopen += sum(1 for sb in (o.subs or ()) if not sb[3])
        return nopen

    def _convert_image(self, path):
        """Bilddatei (JPG/PNG/TIFF) in eine temporäre PDF verpacken (Seitengröße aus „Bilder öffnen mit … ppi“);
        None bei Fehler (mit Meldung)."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return imagedoc.convert(path, getattr(self.settings, "image_ppi", imagedoc.DEFAULT_PPI))
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Das Bild {os.path.basename(path)} konnte nicht geöffnet "
                                f"werden:\n{e}")
            return None
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

    def _slim_pdf(self, path):
        """311: Bereinigte Kopie, wenn der Seiteninhalt überwiegend aus wirkungslosen Zustandsbefehlen besteht
        (SlimResult), sonst None. Die Datei selbst bleibt unverändert."""
        try:
            if not slim.needs_slim(path):
                return None
            return self._busy(lambda prog: slim.slim_copy(path, prog), "Seiteninhalt wird bereinigt …")
        except Exception:
            return None

    def _merge_pdf(self, path):
        """335: Kopie mit zusammengefassten Linien (CAD-Pläne mit sehr vielen einzelnen Konturen), sonst None."""
        try:
            if not slim.needs_merge(path):
                return None
            return self._busy(lambda prog: slim.merge_copy(path, prog), "Linien werden zusammengefasst …")
        except Exception:
            return None

    def _convert_ai(self, path):
        """Illustrator-Datei prüfen und als schlanke temporäre PDF bereitstellen; None bei Fehler (mit Meldung)."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return aidoc.convert(path)
        except aidoc.AiError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, APP_NAME, f"{os.path.basename(path)}\n\n{e}")
            return None
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Die Illustrator-Datei {os.path.basename(path)} konnte nicht "
                                f"geöffnet werden:\n{e}")
            return None
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

    def _convert_svg(self, path):
        """SVG in eine temporäre PDF umwandeln (mit Wartecursor); None bei Fehler."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return svgdoc.convert(path)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Die SVG-Datei {os.path.basename(path)} konnte nicht "
                                f"umgewandelt werden:\n{e}")
            return None
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

    def _confirm_discard(self):
        if not self.doc or not self.doc.modified:
            return True
        r = QMessageBox.question(
            self, APP_NAME, "Die Seiten wurden geändert. Vorher als neue PDF speichern?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Cancel:
            return False
        if r == QMessageBox.Save:
            return self.save_as()
        return True

    def _suggest_name(self, suffix):
        """Dateinamenvorschlag „<Name>_<suffix>.pdf“ im Ordner der geöffneten Datei (bei SVG/AI der Ordner des
        Originals). Zuletzt zum Speichern benutzter Ordner nur, wenn es den Ordner nicht gibt oder er im Temp-Ordner
        liegt (z. B. Datei aus einer Übergabe)."""
        import tempfile
        stem = os.path.splitext(os.path.basename(self.doc.display_path))[0]
        folder = os.path.dirname(os.path.abspath(self.doc.display_path))
        tmp = os.path.normcase(os.path.realpath(tempfile.gettempdir()))
        real = os.path.normcase(os.path.realpath(folder)) if folder else ""
        in_temp = bool(real) and (real == tmp or real.startswith(tmp + os.sep))
        if not folder or not os.path.isdir(folder) or in_temp:
            last = self.settings.last_save_dir
            if last and os.path.isdir(last):
                folder = last
            elif not folder or not os.path.isdir(folder):
                folder = os.path.expanduser("~")
        base = os.path.join(folder, stem)
        cand = f"{base}_{suffix}.pdf"
        k = 2
        while os.path.exists(cand):
            cand = f"{base}_{suffix}_{k}.pdf"
            k += 1
        return cand

    def _remember_save_dir(self, path):
        d = os.path.dirname(os.path.abspath(path))
        if d and d != self.settings.last_save_dir:
            self.settings.last_save_dir = d
            self.settings.save()

    def _write(self, target, refs=None):
        """Schreiben; überschreibt ggf. eine geöffnete Quelle sicher."""
        tmp = self.doc.write(target, refs)
        srcs = {os.path.normcase(s.path) for s in self.doc.sources}
        if os.path.normcase(os.path.abspath(target)) in srcs:
            self.worker.release()
            pagetext.release()
        finish_write(tmp, target)

    def save_as(self):
        if not self.doc:
            return False
        if not self._offer_grow(list(self.doc.pages)):
            return False
        p, _ = QFileDialog.getSaveFileName(self, "Speichern unter",
                                           self._suggest_name("spot" if self.doc.rules else
                                                              "bearbeitet"),
                                           "PDF-Dateien (*.pdf)")
        if not p:
            return False
        if not p.lower().endswith(".pdf"):
            p += ".pdf"
        page = self.canvas.current()
        self._flush_cut_conv()                  # 263
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._write(p)
            grown = self._grown_text()
            self._remember_save_dir(p)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Speichern fehlgeschlagen:\n{e}")
            return False
        QApplication.restoreOverrideCursor()
        # die gespeicherte Datei ist ab jetzt das geöffnete Dokument
        self._old_temps += self.doc.temp_files()
        self._guides_carry = self.guides.export(self.doc.pages)     # 320: Hilfslinien bleiben nach dem Speichern
        self.doc = None
        self.open_file(p, confirmed=True, keep_page=page)
        self.statusBar().showMessage(f"Gespeichert: {p}{grown}", 10000 if grown else 6000)
        return True

    def _grown_text(self):
        """Hinweis nach dem Schreiben: Seiten um die Überfüllung erweitert (Punkt 129)."""
        g = getattr(self.doc, "last_grown", None) or {}
        if not g:
            return ""
        mx = max(g.values())
        return (f" · {len(g)} Seite(n) um bis " + f"{mx:.1f}".replace(".", ",") +
                " mm erweitert (Überfüllung über den Rand, Endformat bleibt)")

    def _export_for(self, refs, nums, target, mode):
        """Seiten schreiben, Schriften prüfen, Dialog (CorelDRAW/CoCut/PrintFactory Editor), aufbereiten nach target.
        Rückgabe (Bericht, Optionen) oder None."""
        from . import corel
        self._flush_cut_conv()                  # 263
        tmp = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            tmp = self.doc.write(target, refs)
            with pikepdf.open(tmp) as pdf:
                fonts = corel.font_report(pdf)
            for e in fonts:      # Seitenzahlen der Kopie → Seitenzahlen im Dokument
                e["pages"] = {nums[p - 1] for p in e["pages"] if 0 < p <= len(nums)}
        except Exception:
            fonts = None
        finally:
            QApplication.restoreOverrideCursor()

        def drop_tmp():
            if tmp and os.path.normcase(os.path.abspath(tmp)) != os.path.normcase(os.path.abspath(target)) \
                    and os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        if tmp is None:
            QMessageBox.warning(self, APP_NAME, "Die Seiten konnten nicht vorbereitet werden.")
            return None
        colors = None
        if mode == "cocut":                           # Farben für die Auswahl (237)
            try:
                from . import cocutpost
                with pikepdf.open(tmp) as _p:
                    _n = len(_p.pages)
                colors = cocutpost.collect(tmp, range(_n))
            except Exception:
                colors = []
        dlg = CorelDialog(self.settings, self, fonts=fonts, mode=mode,
                          target_dir=os.path.dirname(target) if mode == "cocut" else "", colors=colors)
        if not dlg.exec():
            drop_tmp()
            return None
        opts = dlg.options()
        cut = opts["weld"] or opts["hidden"] or opts["white"] or opts["smooth"]
        pre = mode if mode in ("cocut", "pfe") else "corel"
        for k, v in opts.items():
            if cut and k in ("text", "strokes"):
                continue                 # durch die Schneide-Optionen erzwungen – nicht als Wunsch merken
            if k == "keep":
                continue
            if hasattr(self.settings, f"{pre}_{k}"):
                setattr(self.settings, f"{pre}_{k}", v)
        self.settings.save()
        if pre == "cocut":
            for c in (self.canvas, self.canvas2):
                if c.outline_mode in outl.CUTS:      # Schnittvorschau mit den neuen Einstellungen
                    c.set_outline_mode(c.outline_mode, self._cut_opts())
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if mode == "pfe":
                info = corel.export(tmp, target, flatten=False, strokes=opts["strokes"], doubles=False,
                                    invisible=self.settings.pf_invisible, text=opts["text"],
                                    weld=opts["weld"], hidden=opts["hidden"], white=opts["white"],
                                    smooth=opts["smooth"], hair=opts["hair_mm"] if opts["hair"] else None,
                                    hair_all=opts["hair_all"], target="pf")
            else:
                info = corel.export(tmp, target, flatten=opts["flatten"], strokes=opts["strokes"],
                                    doubles=opts["doubles"] and mode != "cocut", text=opts["text"],
                                    weld=opts["weld"], hidden=opts["hidden"], white=opts["white"],
                                    smooth=opts["smooth"], strip_bleed=(mode == "cocut"))
                if mode == "cocut":       # Farbauswahl, Seitenumriss, Kombination je Seite und Farbe (237)
                    from . import cocutpost
                    info = list(info) + cocutpost.post(target, opts.get("keep"),
                                                       recolor.cut_default() if opts.get("frame") else None,
                                                       bool(opts.get("combine")))
        except ImportError:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, "Für diese Optionen fehlt das Paket shapely in dieser Installation.")
            return None
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Aufbereiten fehlgeschlagen:\n{e}")
            return None
        finally:
            drop_tmp()
        QApplication.restoreOverrideCursor()
        return info, opts

    def open_in_cocut(self):
        """Markierte Seiten zum Schneiden aufbereiten und als PDF in den CoCut-Ordner legen
        (CoCut Professional: Dateien-Reiter mit Hotfolder-Option); optional CoCut damit starten."""
        if not self.doc or not self._offer_grow():
            return False
        refs = self._selected_refs()
        if not refs:
            return False
        from .dialogs import default_cocut_dir
        folder = self.settings.cocut_dir or default_cocut_dir()
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"CoCut-Ordner nicht verfügbar:\n{folder}\n{e}")
            return False
        nums = [self.doc.pages.index(r) + 1 for r in refs]
        base = os.path.splitext(os.path.basename(self.doc.display_path or "Dokument"))[0].replace(",", "")
        if len(nums) < len(self.doc.pages):
            from .proofview_link import page_label
            base += "_S" + page_label(nums).replace(",", "+")
        target = os.path.join(folder, base + "_cocut.pdf")
        k = 2
        while os.path.exists(target):
            target = os.path.join(folder, f"{base}_cocut_{k}.pdf")
            k += 1
        res = self._export_for(refs, nums, target, "cocut")
        if res is None:
            return False
        info, _opts = res
        exe = self.settings.cocut_exe
        started = ""
        if exe and os.path.isfile(exe):
            ok = QProcess.startDetached(exe, [target], os.path.dirname(exe))
            if isinstance(ok, tuple):
                ok = ok[0]
            started = ", CoCut gestartet" if ok else ", CoCut konnte nicht gestartet werden"
        self.statusBar().showMessage(
            f"An CoCut übergeben ({', '.join(info)}){started}: {target}", 20000)
        return True

    def open_in_corel(self):
        """Markierte Seiten für CorelDRAW aufbereiten (Struktur bereinigt, optional Linien in Objekte,
        Doppelkonturen) und als temporäre PDF in CorelDRAW öffnen."""
        if not self.doc or not self._offer_grow():
            return False
        exe = find_coreldraw(self.settings.corel_exe)
        if not exe:
            r = QMessageBox.question(
                self, APP_NAME, "CorelDRAW wurde nicht gefunden.\n\nCorelDRW.exe jetzt auswählen? "
                "(Der Pfad wird in den Einstellungen gespeichert.)",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r != QMessageBox.Yes:
                return False
            p, _ = QFileDialog.getOpenFileName(self, "CorelDRW.exe auswählen",
                                               os.path.join(os.environ.get("ProgramFiles", ""), "Corel"),
                                               "Programme (*.exe)")
            if not p:
                return False
            self.settings.corel_exe = p
            self.settings.save()
            exe = p
        refs = self._selected_refs()
        if not refs:
            return False
        nums = [self.doc.pages.index(r) + 1 for r in refs]
        target = temp_target(self.doc.display_path, nums, "CorelDRAW", "_spot" if self.doc.rules else "")
        res = self._export_for(refs, nums, target, "corel")
        if res is None:
            return False
        info, opts = res
        doubles = opts["doubles"]
        from . import corel
        from .proofview_link import COREL_LOG, COREL_FAIL, COREL_OK
        log = os.path.join(os.path.dirname(target), COREL_LOG)
        ok = open_in_coreldraw(exe, target, list(corel.LAYERS) if doubles else ())
        if not ok:
            ok = QProcess.startDetached(exe, [target], os.path.dirname(exe))
            if isinstance(ok, tuple):
                ok = ok[0]
        if not ok:
            QMessageBox.warning(self, APP_NAME, f"CorelDRAW konnte nicht gestartet werden:\n{exe}")
            return False
        self.statusBar().showMessage(
            f"{len(refs)} Seite(n) in CorelDRAW geöffnet ({', '.join(info)}): {os.path.basename(target)}",
            15000)

        tries = [0]

        def check_log():
            # Protokoll des Startskripts: Fehler melden; solange CorelDRAW noch startet, weiter warten
            try:
                with open(log, encoding="utf-8-sig") as f:
                    lines = [ln.strip() for ln in f if ln.strip()]
            except OSError:
                lines = []
            fail = [ln for ln in lines if COREL_FAIL in ln]
            if fail:
                self.statusBar().showMessage(
                    "CorelDRAW-Automation fehlgeschlagen – Datei per Programmstart übergeben (Seitenformat "
                    f"ggf. falsch): {fail[-1].split(COREL_FAIL, 1)[1].strip()[:200]}", 20000)
                return
            if any(COREL_OK in ln for ln in lines):
                if doubles and any("Ebenen nicht druckbar: 0" in ln for ln in lines):
                    self.statusBar().showMessage(
                        "CorelDRAW: Markierungsebenen nicht gefunden – bitte im Objekt-Manager auf „nicht drucken/"
                        "exportieren“ setzen.", 15000)
                return
            tries[0] += 1
            if tries[0] < 70:
                QTimer.singleShot(3000, check_log)
            else:
                self.statusBar().showMessage("CorelDRAW hat die Datei nicht geöffnet – Protokoll: " + log, 20000)
        QTimer.singleShot(3000, check_log)
        return True

    def show_properties(self):
        """Eigenschaften der Datei und der markierten Seiten (198)."""
        if not self.doc:
            return
        refs = self._selected_refs() or ([self.doc.pages[self.active.current()]] if self.doc.pages else [])
        if not refs:
            return
        from . import props, objsel, corel, outline
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            secs = props.file_info(self.doc.path, self.doc.display_path)
            nums = []
            for r in refs[:props.MAX_PAGES]:
                n = self.doc.pages.index(r) + 1
                nums.append(n)
                src = self.doc.sources[r.src]
                fonts = None
                try:
                    s1, one = outline._single_page(src.path, r.index)
                    try:
                        fonts = corel.font_report(one)
                    finally:
                        one.close()
                        s1.close()
                except Exception:
                    fonts = None
                try:
                    po = objsel.page_objects(src.path, r.index, raw=True)
                except Exception:
                    po = None
                xo = {}
                try:
                    ps, prep, _n = objsel.prepared_page(src.path, r.index)
                    xd = prep.pages[0].obj.get("/Resources", {}).get("/XObject")
                    if isinstance(xd, pikepdf.Dictionary):
                        xo = {str(k): v for k, v in xd.items()}
                except Exception:
                    prep = ps = None
                edited = os.path.abspath(src.path) != os.path.abspath(self.doc.path)
                title = f"Seite {n}" + (" (bearbeitete Fassung)" if edited else "") + \
                    (f" – angezeigt um {r.rot}° gedreht" if getattr(r, "rot", 0) else "")
                secs += props.page_info(src.path, r.index, po, title, fonts, xo)
                for p_ in (prep, ps):
                    try:
                        p_.close()
                    except Exception:
                        pass
        finally:
            QApplication.restoreOverrideCursor()
        if len(refs) > props.MAX_PAGES:
            secs.append(("Hinweis", [("Seiten", f"nur die ersten {props.MAX_PAGES} von {len(refs)} markierten Seiten")]))
        from PySide6.QtWidgets import QTextBrowser, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Eigenschaften – " + os.path.basename(self.doc.display_path))
        dlg.resize(760, 720)
        lay = QVBoxLayout(dlg)
        tb = QTextBrowser()
        tb.setHtml(props.to_html(secs))
        lay.addWidget(tb, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bc = bb.addButton("Kopieren", QDialogButtonBox.ActionRole)
        bc.clicked.connect(lambda: (QApplication.clipboard().setText(props.to_text(secs)),
                                    self.statusBar().showMessage("Eigenschaften als Text kopiert", 4000)))
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.exec()

    def show_fonts(self, selected=True):
        """Schriften der markierten Seiten bzw. des ganzen Dokuments anzeigen."""
        if not self.doc:
            return
        refs = self._selected_refs() if selected else list(self.doc.pages)
        if not refs:
            return
        from . import corel
        import tempfile
        fd, tmp_target = tempfile.mkstemp(suffix=".pdf", prefix="pv_fonts_")
        os.close(fd)
        tmp = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            tmp = self.doc.write(tmp_target, refs)
            with pikepdf.open(tmp) as pdf:
                fonts = corel.font_report(pdf)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Schriften konnten nicht gelesen werden:\n{e}")
            return
        finally:
            for f in {tmp, tmp_target}:
                if f and os.path.exists(f):
                    try:
                        os.remove(f)
                    except OSError:
                        pass
        QApplication.restoreOverrideCursor()
        # Seitenzahlen der Kopie → Seitenzahlen im Dokument
        nums = [self.doc.pages.index(r) + 1 for r in refs]
        for e in fonts:
            e["pages"] = {nums[p - 1] for p in e["pages"] if 0 < p <= len(nums)}
        if not selected or len(refs) == len(self.doc.pages):
            scope = "ganzes Dokument"
        elif len(refs) == 1:
            scope = f"Seite {nums[0]}"
        else:
            from .dialogs import _pages_text
            scope = f"Seiten {_pages_text(sorted(nums))}"
        FontsDialog(fonts, scope, self).exec()

    def save_selection(self):
        if not self.doc or not self._offer_grow():
            return
        refs = self._selected_refs()
        if not refs:
            return
        p, _ = QFileDialog.getSaveFileName(self, "Markierte Seiten speichern",
                                           self._suggest_name("auswahl_spot" if self.doc.rules
                                                              else "auswahl"),
                                           "PDF-Dateien (*.pdf)")
        if not p:
            return
        if not p.lower().endswith(".pdf"):
            p += ".pdf"
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            self._write(p, refs)
            self._remember_save_dir(p)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Speichern fehlgeschlagen:\n{e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"{len(refs)} Seite(n) gespeichert: {p}", 6000)

    def _fill_recent(self):
        m = self.recent_menu
        m.clear()
        files = [f for f in self.settings.recent_files if isinstance(f, str)]
        if not files:
            a = m.addAction("Noch keine Dateien geöffnet")
            a.setEnabled(False)
            return
        for i, f in enumerate(files):
            ok = os.path.isfile(f)
            label = os.path.basename(f).replace("&", "&&") + ("" if ok else "  (nicht gefunden)")
            a = m.addAction((f"&{i + 1}  " if i < 9 else "10  ") + label)
            a.setToolTip(f)
            a.setEnabled(ok)
            a.triggered.connect(lambda _=False, p=f: self.open_file(p))
        m.setToolTipsVisible(True)
        m.addSeparator()
        m.addAction("Liste leeren", self._clear_recent)

    def _clear_recent(self):
        self.settings.recent_files = []
        self.settings.save()

    def _add_recent(self, path):
        n = os.path.normcase(path)
        rest = [f for f in self.settings.recent_files
                if isinstance(f, str) and os.path.normcase(f) != n]
        self.settings.recent_files = [path] + rest[:9]
        self.settings.save()

    # =====================================================================
    # ProofView
    # =====================================================================
    def open_in_proofview(self):
        """Markierte Seiten (Stand in PrimeView, auch ungespeichert) in neuem ProofView-Fenster."""
        if not self.doc or not self._offer_grow():
            return
        exe = find_proofview(self.settings.proofview_exe)
        if not exe:
            r = QMessageBox.question(
                self, APP_NAME, "ProofView wurde nicht gefunden.\n\nProofView.exe jetzt "
                "auswählen? (Der Pfad wird in den Einstellungen gespeichert.)",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r != QMessageBox.Yes:
                return
            p, _ = QFileDialog.getOpenFileName(self, "ProofView.exe auswählen",
                                               os.environ.get("ProgramFiles", ""),
                                               "Programme (*.exe)")
            if not p:
                return
            self.settings.proofview_exe = p
            self.settings.save()
            exe = p
        self._hand_over(exe, "ProofView", "ProofView", only_visible=True)     # 292: nur aktive Ebenen

    def open_in_printfactory(self, which):
        """Markierte Seiten als temporäre PDF an PrintFactory Layout / Editor übergeben."""
        if not self.doc:
            return
        custom = self.settings.pf_layout_exe if which == "layout" else self.settings.pf_editor_exe
        exe = find_printfactory(which, custom)
        if not exe:
            QMessageBox.information(self, APP_NAME, f"{PF_NAMES[which]} wurde nicht gefunden.\n"
                                    "Pfad unter Einstellungen → PrintFactory eintragen.")
            return
        if which == "editor":
            self._open_in_pf_editor(exe)
            return
        # 277: keine Flex-cut-Warnung mehr – die neue Layout-Version kennt Schneideparameter für Thru-cut
        self._hand_over(exe, PF_NAMES[which], "PrintFactory", clean=self.settings.pf_invisible, pf=True)

    def _has_flex(self, refs):
        """259: Flex-cut-Konturen (PrimeView-Konturen bzw. Linien der Datei in der Flex-cut-Spotfarbe) auf den Seiten?"""
        if not self.doc or not refs:
            return False
        want = {(r.src, r.index) for r in refs}
        if any(recolor.is_flex_name(k[3]) for k in self.doc.sel_rules if (k[0], k[1]) in want and k[2] == recolor.CUT):
            return True
        try:
            for si in {r.src for r in refs}:
                if any(recolor.is_flex_name(n) for n in recolor.file_cut_spots(self.doc.sources[si].path)):
                    return True
        except Exception:
            pass
        return False

    def _open_in_pf_editor(self, exe):
        """Markierte Seiten mit Dialog aufbereiten (Linien in Objekte, verschmelzen, Doppeltes weg, glätten,
        Haarlinien) und im PrintFactory Editor öffnen."""
        refs = self._selected_refs()
        if not refs:
            return
        nums = [self.doc.pages.index(r) + 1 for r in refs]
        target = temp_target(self.doc.display_path, nums, "PrintFactory", "_spot" if self.doc.rules else "")
        res = self._export_for(refs, nums, target, "pfe")
        if res is None:
            return
        info, _opts = res
        # Editor lädt Dateien nur über die Windows-Dateiverknüpfung („Öffnen mit“)
        ok = shell_open_with(exe, target)
        if not ok:
            ok = QProcess.startDetached(exe, [target], os.path.dirname(exe))
            if isinstance(ok, tuple):
                ok = ok[0]
        if not ok:
            QMessageBox.warning(self, APP_NAME, f"{PF_NAMES['editor']} konnte nicht gestartet werden:\n{exe}")
            return
        self.statusBar().showMessage(
            f"{len(refs)} Seite(n) an {PF_NAMES['editor']} übergeben"
            + (f" ({', '.join(info)})" if info else "") + f": {os.path.basename(target)}", 20000)

    def _hand_over(self, exe, name, sub, via_shell=False, clean=False, pf=False, only_visible=False):
        """Markierte Seiten (Stand in PrimeView) als temporäre PDF schreiben und `exe` starten. only_visible (292):
        nur die in PrimeView eingeblendeten Ebenen übergeben."""
        self._flush_cut_conv()                  # 263
        if not self._offer_grow():
            return
        refs = self._selected_refs()
        if not refs:
            return
        nums = [self.doc.pages.index(r) + 1 for r in refs]
        target = temp_target(self.doc.display_path, nums, sub, "_spot" if self.doc.rules else "")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            tmp = self.doc.write(target, refs, holes_out=pf and name == PF_NAMES["layout"])   # 312
            grown = self._grown_text()
            finish_write(tmp, target)
            removed, oi = _clean_pf_file(target, clean, pf) if (clean or pf) else (0, 0)
            if only_visible:
                _visible_layers_only(target, (getattr(self.doc, "view_layers", None) or (frozenset(), True))[0])
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Übergabe an {name} fehlgeschlagen:\n{e}")
            return
        QApplication.restoreOverrideCursor()
        ok = via_shell and shell_open_with(exe, target)
        if not ok:
            ok = QProcess.startDetached(exe, [target], os.path.dirname(exe))
            if isinstance(ok, tuple):
                ok = ok[0]
        if not ok:
            QMessageBox.warning(self, APP_NAME, f"{name} konnte nicht gestartet werden:\n{exe}")
            return
        self.statusBar().showMessage(
            f"{len(refs)} Seite(n) an {name} übergeben: {os.path.basename(target)}"
            + (f" · {removed} unsichtbare(s) Objekt(e) entfernt" if removed else "")
            + (" · RGB-Output-Intent entfernt" if oi else "") + grown
            + (f" · {self.doc.last_holes} Bohrmarke(n) mitgedruckt" if getattr(self.doc, "last_holes", 0) and pf
               and name == PF_NAMES["layout"] else ""),
            10000 if (removed or oi or grown) else 6000)

    # =====================================================================
    # Drucken
    # =====================================================================
    def print_selection(self):
        """Markierte Miniaturen drucken (Druckdialog mit „Auswahl“ vorbelegt)."""
        self.print_doc(selection=True)

    def print_doc(self, selection=False):
        if not self.doc:
            return
        self._flush_cut_conv()                  # 263
        sel = self.thumbs.selected_uids()
        if selection and not sel:
            sel = [self.doc.pages[self.canvas.current()].uid]
        dlg = PrintDialog(self.doc, self.settings, self.icc, self.canvas.current(), sel,
                          self.dark, self, prefer_selection=selection)
        if dlg.exec() != QDialog.Accepted:
            return
        printer = dlg.printer
        printer.setDocName(os.path.basename(self.doc.display_path))
        refs = dlg.result_refs
        try:
            done, cancelled = print_pages(self, printer, self.doc, refs, self.icc,
                                          self.settings.prefer_output_intent,
                                          self.settings.print_scale, self.settings.print_autorotate,
                                          box=self.settings.print_box, spot=self.doc.spot)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Drucken fehlgeschlagen:\n{e}")
            return
        msg = f"{done} Seite(n) an den Drucker gesendet" + (" – abgebrochen" if cancelled else "")
        self.statusBar().showMessage(msg, 6000)

    # =====================================================================
    # Seiten bearbeiten
    # =====================================================================
    def _selected_uids(self):
        uids = self.thumbs.selected_uids()
        if not uids and self.doc:
            uids = [self.doc.pages[self.canvas.current()].uid]
        return uids

    def _selected_refs(self):
        uids = set(self._selected_uids())
        return [r for r in self.doc.pages if r.uid in uids]

    def thumbs_select_all(self):
        fw = QApplication.focusWidget()
        if fw is not None and fw.inherits("QAbstractSpinBox"):
            fw.selectAll()
            return
        if self.a_text.isChecked() and fw in (self.canvas, self.canvas2):
            fw.select_all_text()        # Textmodus: ganzen Text der Seite markieren
            return
        if self.a_select.isChecked() and self.doc and fw in (self.canvas, self.canvas2):
            # Objektauswahl: mit markierter Schneidekontur alle Konturen der Seite, sonst alle Objekte der Seite
            if fw.cut_selection() is not None:
                fw.select_all_cuts()
            elif not fw.select_all_objects():
                self.statusBar().showMessage("Auf dieser Seite gibt es keine auswählbaren Objekte", 4000)
            self.active = fw
            return
        self.thumbs.selectAll()
        self._edit_from_view = False      # Strg+A: Drehen wirkt auf alle markierten Seiten
        self._mark_active()

    def _obj_tool(self):
        """Objektbefehle möglich: Werkzeug „Objekte auswählen“ oder Rechteck/Ellipse mit markierter (neuer) Form (196)."""
        if self.a_select.isChecked():
            return True
        drawing = getattr(self, "a_rect", None) is not None and (self.a_rect.isChecked() or self.a_ellipse.isChecked()
                                                                 or self.a_line.isChecked())
        return bool(drawing and any(c.obj_selection() is not None for c in (self.canvas, self.canvas2)))

    def _obj_canvas(self):
        """Ansicht mit Objektauswahl (Werkzeug „Objekte auswählen“) oder None."""
        if not self.doc or not self._obj_tool():
            return None
        for cv in (self.active, self.canvas, self.canvas2):
            if cv.obj_selection() is not None:
                return cv
        return None

    def _cut_canvas(self):
        """Ansicht mit markierten Schneidekonturen (Werkzeug „Objekte auswählen“) oder None."""
        if not self.doc or not self.a_select.isChecked():
            return None
        for cv in (self.active, self.canvas, self.canvas2):
            if cv.cut_selection() is not None:
                return cv
        return None

    def _key_ctrl_l(self):
        cc = self._cut_canvas()
        if cc is not None:
            self._combine_cuts(cc)
        elif self._obj_canvas() is not None:
            self._key_split("combine")
        else:
            self.statusBar().showMessage("Strg+L kombiniert markierte Objekte – Seiten drehen jetzt mit Strg+Alt+L / "
                                         "Strg+Alt+R", 6000)

    def _key_split(self, key):
        """Tastenkürzel Strg+L / Strg+K in der Objektauswahl."""
        if key == "uncombine" and self._cut_canvas() is not None:
            self._uncombine_cuts(self._cut_canvas())
            return
        cv = self._obj_canvas()
        if cv is None:
            return
        it, po, idxs = cv.obj_selection()
        if not self._split_state(it, po, idxs)[key]:
            self.statusBar().showMessage(("Kombinieren" if key == "combine" else "Kombination aufheben")
                                         + " ist für diese Auswahl nicht möglich", 5000)
            return
        self.active = cv
        self._split_sel(cv, key)

    def delete_pages(self):
        if not self.doc:
            return
        if self.a_crop.isChecked() and self._crop_current() is not None:     # 267: Entf im Beschneiden-Werkzeug
            _cv, _it, _r = self._crop_current()
            if not _cv.crop_is_full(_it, _r):
                self._crop_remove()
                return
        for c in (self.canvas, self.canvas2):
            if c.poly_active():                 # Punkte bearbeiten: Entf entfernt den Punkt unter dem Zeiger
                c.poly_remove_hover()
                return
            if c.node_active():                 # Knoten bearbeiten: markierte Knoten löschen
                c.node_delete()
                return
        for cv in (self.active, self.canvas, self.canvas2):
            if cv.mixed_selection() and self._obj_tool():      # 254: Objekte und freie Schneidekonturen zusammen
                sel = cv.obj_selection()
                keep = (sel[0].ref.uid, set(sel[2])) if sel is not None else None
                n_undo = len(self.doc._undo)
                self._delete_cuts(cv)
                if keep is not None:
                    it2 = cv._item_by_uid(keep[0])
                    if it2 is not None:
                        cv.set_obj_selection(it2, keep[1])
                        self._delete_sel(cv)
                if len(self.doc._undo) > n_undo + 1:
                    self.doc.squash_undo(n_undo)
                return
            if cv.cut_selection() is not None and (self.a_select.isChecked() or cv.finish_view()):
                self._delete_cuts(cv)                  # markierte Schneidekontur(en) entfernen (auch 145)
                return
        if self._obj_tool():                   # Werkzeug „Objekte auswählen“ mit Auswahl: Elemente entfernen
            for cv in (self.active, self.canvas, self.canvas2):
                if cv.obj_selection() is not None:
                    self._delete_sel(cv)
                    return
        uids = self._selected_uids()
        if len(uids) >= len(self.doc.pages):
            QMessageBox.information(self, APP_NAME, "Es muss mindestens eine Seite übrig bleiben.")
            return
        first = min(self.doc.find(u) for u in uids)
        self._pages_before = list(self.doc.pages)
        if self.doc.delete(uids):
            self._after_change(select_index=min(first, len(self.doc.pages) - 1))

    def duplicate_pages(self):
        if not self.doc:
            return
        if self._duplicate_objects():             # mit Objektauswahl: Objekte an gleicher Stelle duplizieren (157)
            return
        uids = self._selected_uids()
        if not uids:
            return
        self._pages_before = list(self.doc.pages)
        try:
            new = self._busy(lambda prog: self.doc.duplicate(uids), "Seiten werden dupliziert …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Duplizieren fehlgeschlagen:\n{e}")
            return
        if new:
            self._after_change(select_uids=[r.uid for r in new])
            self.statusBar().showMessage(f"{len(new)} Seite(n) dupliziert – die Kopien sind markiert", 6000)

    def insert_blank_page(self):
        if not self.doc:
            return
        uids = self._selected_uids()
        if not uids:
            cur = self.active.current() if self.doc.pages else -1
            uids = [self.doc.pages[cur].uid] if 0 <= cur < len(self.doc.pages) else []
        if not uids:
            return
        last = [r.uid for r in self.doc.pages if r.uid in set(uids)][-1]
        self._pages_before = list(self.doc.pages)
        try:
            new = self.doc.insert_blank(last)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Leere Seite einfügen fehlgeschlagen:\n{e}")
            return
        if new is not None:
            self._after_change(select_uids=[new.uid])
            self.statusBar().showMessage("Leere Seite eingefügt – Strg+Z nimmt es zurück", 6000)

    def rotate_pages(self, delta):
        if not self.doc:
            return
        uids = self._selected_uids()
        if self._mode() == "compare" and self._edit_from_view:
            # Vergleich: die Seite der zuletzt angeklickten Ansicht drehen
            cv = self.active
            i = cv.single_index if cv.mode == "single" else cv.current()
            if 0 <= i < len(self.doc.pages):
                uids = [self.doc.pages[i].uid]
        self._pages_before = list(self.doc.pages)
        if self.doc.rotate(uids, delta):
            # beide Ansichten bleiben auf ihrer Seite (wichtig im Vergleich)
            self._after_change(select_uids=uids, follow=False)

    @staticmethod
    def _fit_margin_txt(p, pl):
        """Endformat: tatsächliche Ränder für die Vorschau."""
        if p.mode != "format":
            return ""
        t, b, l, r = pl.get("margins_mm", p.margins)
        return f"\nRänder: oben {t:.1f} · unten {b:.1f} · links {l:.1f} · rechts {r:.1f} mm"

    @staticmethod
    def _fit_step(params):
        """330: FitParams → JSON-fähige Werte (ohne festen Rahmen)."""
        d = dict(vars(params))
        d["rect"] = None
        for k in ("margins", "fmt", "align"):
            if d.get(k) is not None:
                d[k] = list(d[k])
        return d

    def fit_pages(self, refs=None, title=None):
        """Markierte Seiten auf den Inhalt zuschneiden, skalieren, Rand anfügen (fitpage). refs/title (334): für
        andere Seiten (z. B. die neue Seite mit Objektkopien). Rückgabe: True, wenn umgerechnet wurde."""
        if not self.doc:
            return False
        from . import fitpage
        from .dialogs import FitDialog
        refs = list(refs) if refs else self._selected_refs()
        if not refs:
            return False
        doc = self.doc
        cache = {}
        plans = {}

        def plan_of(p):
            key = p.key()
            if key not in plans:
                plans.clear()
                plans[key] = fitpage.plan(doc, refs[0], p)
            return plans[key]

        def preview(p):
            key = p.key()
            if key not in cache:
                pl = plan_of(p)
                w, h = pl["size_mm"]
                txt = f"Neue Größe: {w:.1f} × {h:.1f} mm (Maßstab {pl['scale'] * 100:.1f} %)"
                txt += self._fit_margin_txt(p, pl)
                if len(refs) > 1:
                    txt += f" – erste von {len(refs)} Seiten"
                if pl["notes"]:
                    txt += "\n" + "\n".join("⚠ " + n for n in pl["notes"])
                cache.clear()
                cache[key] = txt.replace(".", ",")
            return cache[key]
        def motif(p):
            q = fitpage.FitParams(p.crop, p.ignore_bg, "none", 100.0, (0, 0, 0, 0), p.white, p.rect)
            return fitpage.plan(doc, refs[0], q)["motif_mm"]
        def page_size():
            return fitpage.plan(doc, refs[0], fitpage.FitParams(False, True, "none"))["page_mm"]
        dlg = FitDialog(self.settings, preview, len(refs), self, motif=motif, page_size=page_size,
                        margins_fn=lambda p: plan_of(p)["margins_mm"])
        dlg.add_preset_button(lambda p, d=None: self._preset_save_step({"kind": "fit", "params": self._fit_step(p)},
                                                                         d))
        if title:
            dlg.setWindowTitle(title)
        if dlg.exec() != QDialog.Accepted:
            return False
        dlg.store(self.settings)
        self.settings.save()
        params = dlg.params()
        self._last_step("fit", {"params": self._fit_step(params)})      # 330
        self._pages_before = list(doc.pages)
        try:
            plans = self._busy(lambda prog: doc.fit_pages(refs, params, prog), "Seiten werden umgerechnet …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Zuschneiden und skalieren nicht möglich:\n{e}")
            return False
        self._reset_renders()
        self._after_change(select_uids=[r.uid for r in refs], follow=False)
        if plans:
            sizes = sorted({f"{p['size_mm'][0]:.1f} × {p['size_mm'][1]:.1f} mm".replace(".", ",")
                            for _r, p in plans})
            self.statusBar().showMessage(f"{len(plans)} Seite(n) umgerechnet: " + ", ".join(sizes[:3])
                                         + (" …" if len(sizes) > 3 else ""), 8000)
        return True

    def _drop_orphan_cuts(self, ref):
        """334: Auf der neuen Seite nur die Schneidekonturen der markierten Objekte behalten. Form-Konturen (Rechteck,
        Bildumriss, Punkte, Linien, Entgittern) hängen nach dem Entfernen der übrigen Objekte an keinem Objekt mehr
        (SHAPE_ONLY) – sie gehörten zu nicht markierten Objekten bzw. zu gar keinem und werden entfernt; ohne
        verbleibende Schneidekontur entfällt auch die Überfüllung der Seite."""
        from . import cutshape
        doc = self.doc
        r = doc.pages[doc.find(ref.uid)]
        si, pi = r.src, r.index
        orph = {k for k, v in doc.sel_rules.items()
                if k[0] == si and k[1] == pi and k[2] == recolor.CUT and v == cutshape.SHAPE_ONLY}
        if not orph:
            return
        sel = {k: v for k, v in doc.sel_rules.items() if k not in orph}
        shapes = {k: v for k, v in doc.sel_shape.items() if k not in orph}
        self._busy(lambda prog: doc.set_cut_edits(sel=sel, shapes=shapes, progress=prog), "Objekte werden kopiert …")
        r = doc.pages[doc.find(ref.uid)]
        if (r.src, r.index) in doc.page_bleed and not doc.cut_units(r.src, r.index):
            bleed = {k: v for k, v in doc.page_bleed.items() if k != (r.src, r.index)}
            self._busy(lambda prog: doc.set_cut_edits(bleed=bleed, progress=prog), "Objekte werden kopiert …")

    def _copies_to_page(self, cv):
        """334 (seit 1.16.24): markierte Objekte als Kopie auf eine neue Seite direkt hinter der Ausgangsseite und
        diese mit „Zuschneiden und skalieren“ einrichten. Weg: Seite duplizieren → auf der Kopie alle nicht markierten
        Objekte entfernen → Dialog. Zuweisungen der markierten Objekte (Schneidekontur, Weiß/Lack, Überfüllung) gehen
        dabei mit. Alles ist ein Rückgängig-Schritt; Abbrechen im Dialog nimmt die neue Seite wieder weg."""
        from . import objsel
        sel = cv.obj_selection() if cv is not None else None
        if sel is None or not self.doc or getattr(self.doc, "viewer", False):
            return
        it, po, idxs = sel
        keep = {objsel.base_index(i) for i in idxs}
        keep = {b for b in keep if isinstance(b, int)}
        if not keep:
            return
        drop = [o.idx for o in po.objs if o.idx not in keep]
        doc = self.doc
        n_undo = len(doc._undo)
        self._pages_before = list(doc.pages)
        try:
            new = self._busy(lambda prog: doc.duplicate([it.ref.uid]), "Objekte werden kopiert …")
            if not new:
                return
            nref = new[0]
            if drop:
                self._busy(lambda prog: doc.delete_objects(nref, drop, prog), "Objekte werden kopiert …")
            self._drop_orphan_cuts(nref)
        except Exception as e:
            if len(doc._undo) > n_undo:
                doc.squash_undo(n_undo)
                doc.undo()
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
            QMessageBox.warning(self, APP_NAME, f"Objektkopien auf eigene Seite nicht möglich:\n{e}")
            return
        cv.clear_obj_selection()
        nref = doc.pages[doc.find(nref.uid)]
        self._reset_renders()
        self._after_change(select_uids=[nref.uid], follow=True)
        ok = self.fit_pages(refs=[nref], title=f"Objektkopien auf eigene Seite – {len(keep)} Objekt(e)")
        if len(doc._undo) > n_undo + 1:
            doc.squash_undo(n_undo)
        if not ok:                                  # Abbrechen: neue Seite wieder entfernen
            doc.undo()
            self._reset_renders()
            self._after_change(select_uids=[it.ref.uid], follow=True)
            self.statusBar().showMessage("Objektkopien auf eigene Seite abgebrochen", 5000)
            return
        pos = doc.find(nref.uid)
        self.statusBar().showMessage(f"{len(keep)} Objekt(e) als Kopie auf neue Seite {pos + 1} – Strg+Z nimmt sie "
                                     "wieder weg. Auf der neuen Seite ist Text in Kurven umgewandelt.", 10000)

    def hole_marks_pages(self):
        """302/312: Bohrmarken (Kreis mit Zentrierkreuz) für die markierten Seiten – seit 1.16.15 als Einstellung je
        Seite: angezeigt als Überlagerung, in die Datei nur bei „An PrintFactory Layout übergeben“ (holes.py)."""
        if not self.doc:
            return
        from PySide6.QtWidgets import QDialogButtonBox, QDoubleSpinBox, QSpinBox, QFormLayout
        from . import holes
        refs = self._selected_refs()
        if not refs:
            return
        cur = [self.doc.page_holes.get(r.uid) for r in refs]
        have = [c for c in cur if c]
        last = dict(have[0] if have else (getattr(self.settings, "holes", {}) or {}))
        dlg = QDialog(self)
        dlg.setWindowTitle("Bohrmarken")
        lay = QFormLayout(dlg)
        n = len(refs)
        info = QLabel(("Für " + (f"die {n} markierten Seiten" if n > 1 else "diese Seite") + ": ") +
                      "Kreis mit Zentrierkreuz (halber Durchmesser) je Bohrung, Abstand der Mittelpunkte vom Endformat "
                      "(TrimBox). Die Anzahl gilt je Kante (oben und unten bzw. links und rechts); die Ecken zählen in "
                      "beiden Richtungen.\nDie Marken werden nur angezeigt und erst bei „An PrintFactory Layout "
                      "übergeben“ mitgedruckt – sie sind keine Objekte.")
        info.setWordWrap(True)
        lay.addRow(info)
        if have:
            hl = QLabel(f"{len(have)} der {n} Seite(n) haben schon Bohrmarken – die Werte unten gelten danach für alle "
                        "markierten Seiten." if len(have) < n else "Die markierten Seiten haben Bohrmarken.")
            hl.setWordWrap(True)
            hl.setObjectName("muted")
            lay.addRow(hl)

        def dsp(v, lo, hi, dec=1):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(dec)
            sp.setSuffix(" mm")
            sp.setValue(v)
            return sp

        def isp(v):
            sp = QSpinBox()
            sp.setRange(0, 100)
            sp.setValue(int(v))
            return sp
        d_sp = dsp(float(last.get("d", 8.0)), 0.5, 200.0)
        mx_sp = dsp(float(last.get("mx", 15.0)), 0.0, 2000.0)
        my_sp = dsp(float(last.get("my", 15.0)), 0.0, 2000.0)
        nh_sp = isp(last.get("nh", 2))
        nv_sp = isp(last.get("nv", 2))
        lw_sp = dsp(float(last.get("lw", 0.25)), 0.05, 5.0, 2)
        nh_sp.setToolTip("Bohrungen je waagerechter Kante (oben und unten), Ecken eingeschlossen – 0 = keine")
        nv_sp.setToolTip("Bohrungen je senkrechter Kante (links und rechts), Ecken eingeschlossen – 0 = keine")
        lw_sp.setToolTip("Gedruckte Linie: dünn, aber gut sichtbar (Vorgabe 0,25 mm, Schwarz)")
        lay.addRow("Durchmesser", d_sp)
        lay.addRow("Randabstand waagerecht (links/rechts)", mx_sp)
        lay.addRow("Randabstand senkrecht (oben/unten)", my_sp)
        lay.addRow("Anzahl waagerecht (oben/unten)", nh_sp)
        lay.addRow("Anzahl senkrecht (links/rechts)", nv_sp)
        lay.addRow("Linienstärke", lw_sp)
        cnt = QLabel()
        lay.addRow(cnt)
        try:
            from . import objsel
            pg0 = objsel.empty_page(self.doc.sources[refs[0].src].path, refs[0].index)
            box0, rot0 = holes.page_box(pg0.info)
            rot0 = (rot0 + refs[0].rot) % 360
        except Exception:
            box0 = None

        def vals():
            return {"d": d_sp.value(), "mx": mx_sp.value(), "my": my_sp.value(), "nh": nh_sp.value(),
                    "nv": nv_sp.value(), "lw": lw_sp.value()}

        def upd():
            if box0 is None:
                cnt.setText("")
                return
            k = len(holes.points(box0, rot0, vals()))
            cnt.setText(f"{k} Bohrmarke(n) je Seite")
        for w in (mx_sp, my_sp, nh_sp, nv_sp):
            w.valueChanged.connect(lambda *_a: upd())
        upd()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Übernehmen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        removed = []
        if have:
            rb = bb.addButton("Bohrmarken entfernen", QDialogButtonBox.DestructiveRole)
            rb.clicked.connect(lambda: (removed.append(True), dlg.accept()))
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        uids = [r.uid for r in refs]
        if removed:
            if self.doc.set_holes(uids, None):
                self._after_change(follow=False, keep_view=True)
                self.statusBar().showMessage(f"Bohrmarken auf {len(have)} Seite(n) entfernt – Strg+Z", 8000)
            return
        v = vals()
        self.settings.holes = v
        self.settings.save()
        spec = holes.norm(v)
        changed = self.doc.set_holes(uids, spec)
        if changed:
            self._after_change(follow=False, keep_view=True)
        if spec is None:
            self.statusBar().showMessage("Bohrmarken entfernt (Anzahl 0)" if changed else "Keine Bohrmarken gesetzt",
                                         8000)
            return
        k = len(holes.points(box0, rot0, spec)) if box0 is not None else 0
        self.statusBar().showMessage(
            f"Bohrmarken für {n} Seite(n) gesetzt ({k} je Seite, Ø {v['d']:.1f} mm, Linie {v['lw']:.2f} mm) – "
            "werden bei „An PrintFactory Layout übergeben“ mitgedruckt · Strg+Z".replace(".", ","), 10000)

    def edge_bleed_pages(self):
        """Überfüllung an den Seitenrändern (Punkt 258) für die markierten Seiten: randabfallende Objekte werden über das
        Endformat hinaus verlängert, ohne Schneidekontur. Seiten mit Schneidekontur bleiben unverändert."""
        if not self.doc:
            return
        from PySide6.QtWidgets import QDialogButtonBox, QDoubleSpinBox
        from .dialogs import img_bleed_combo
        refs = self._selected_refs()
        if not refs:
            return
        doc = self.doc
        cur = [doc.page_bleed.get((r.src, r.index)) for r in refs if doc.page_edge.get((r.src, r.index))]
        dlg = QDialog(self)
        dlg.setWindowTitle("Überfüllung an den Seitenrändern")
        lay = QVBoxLayout(dlg)
        n = len(refs)
        info = QLabel(("Gilt für " + (f"die {n} markierten Seiten" if n > 1 else "diese Seite") + ". ") +
                      "Objekte, die bis an den Rand des Endformats reichen, werden in ihrer Farbe nach außen verlängert "
                      "– ohne Schneidekontur. Inhalt, der schon über das Endformat hinausreicht, bleibt. Die Seite wird "
                      "um die Überfüllung erweitert (Media-/BleedBox), das Endformat (TrimBox) bleibt.\n"
                      "Seiten mit Schneidekontur werden übersprungen – dort gilt die Überfüllung an der Kontur.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        row.addWidget(QLabel("Überfüllung:"))
        sp = QDoubleSpinBox()
        sp.setRange(0.0, 20.0)
        sp.setDecimals(1)
        sp.setSuffix(" mm")
        sp.setValue(float(cur[0]) if cur and cur[0] else float(getattr(self.settings, "fit_bleed", 2.0) or 2.0))
        sp.setProperty("pfNeutral", 2.0)            # 351
        sp.setToolTip("0 mm entfernt die Seitenrand-Überfüllung der markierten Seiten")
        row.addWidget(sp)
        mode0 = doc.page_bleed_mode.get((refs[0].src, refs[0].index)) if cur else getattr(self.settings, "img_bleed",
                                                                                            "edges")
        ib = img_bleed_combo("mirror" if mode0 == "mirror" else "edges")
        row.addWidget(ib)
        rb = QComboBox()
        rb.addItem("Verfahren: automatisch", "auto")
        rb.addItem("Verfahren: Vektor (Kanten verlängern)", "vector")
        rb.addItem("Verfahren: gerastert (Pixel verlängern)", "raster")
        rb.setCurrentIndex(max(0, rb.findData(getattr(self.settings, "bleed_raster", "auto"))))
        rb.setToolTip("Gilt für alle Überfüllungen (auch an Schneidekonturen). Automatisch: gerastert, wenn am Rand "
                      "Bilder oder Verläufe liegen, sonst Vektor.")
        row.addWidget(rb)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b_rm = None
        if cur:
            b_rm = bb.addButton("Entfernen", QDialogButtonBox.DestructiveRole)
            b_rm.clicked.connect(lambda: (sp.setValue(0.0), dlg.accept()))
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        mm = round(sp.value(), 1)
        mode = ib.currentData() or "edges"
        if mm > 0:
            self.settings.fit_bleed = mm
            self.settings.img_bleed = mode
            self.settings.save()
        from . import bleed as _bl
        rmode = rb.currentData() or "auto"
        if rmode != _bl.RASTER_MODE:
            _bl.RASTER_MODE = rmode
            self.settings.bleed_raster = rmode
            self.settings.save()
        try:
            done, skipped = self._busy(lambda prog: doc.set_edge_bleed(refs, mm, mode, prog),
                                       "Überfüllung wird berechnet …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Überfüllung an den Seitenrändern nicht möglich:\n{e}")
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        if not done:
            msg = "Nichts geändert"
        elif mm > 0:
            msg = f"Überfüllung an den Seitenrändern ({mm:.1f} mm) auf {done} Seite(n)".replace(".", ",")
            r0 = next((r for r in refs if doc.page_edge.get((r.src, r.index))), None)
            if r0 is not None:
                note = self._bleed_note(r0.src, r0.index)
                if note.startswith(" – keine Objekte"):
                    note = " – keine randabfallenden Objekte gefunden"
                msg += note
        else:
            msg = f"Seitenrand-Überfüllung von {done} Seite(n) entfernt"
        if skipped:
            msg += f" · {skipped} Seite(n) mit Schneidekontur übersprungen (dort Überfüllung an der Kontur)"
        self.statusBar().showMessage(msg + (" · Strg+Z nimmt es zurück" if done else ""), 12000)

    def split_pages(self):
        """Markierte Seiten (Sammelbogen) in Einzelobjekte zerlegen: je Objekt eine neue Seite hinter dem Original."""
        if not self.doc:
            return
        from . import fitpage
        from .splitdlg import SplitDialog
        refs = self._selected_refs()
        if not refs:
            return
        doc = self.doc

        def detect(ref, gap, bg, inner=False):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                return fitpage.find_objects(doc, ref, gap, bg, inner)
            finally:
                QApplication.restoreOverrideCursor()

        def render(ref):
            from PySide6.QtGui import QImage
            from .render import PdfOpener, render_pil
            w, h = doc.size(ref)
            scale = min(1400.0 / max(w, 1.0), 900.0 / max(h, 1.0))
            op = PdfOpener(self.icc, self.settings.prefer_output_intent)
            try:
                img = render_pil(op, doc.sources[ref.src].disp_path, ref.index, ref.rot, scale, box=doc.box,
                                 spot=doc.spot, layers=doc.view_layers)
            finally:
                op.close()
            data = img.convert("RGB").tobytes()
            qi = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888).copy()
            return QPixmap.fromImage(qi), scale

        def label(ref):
            return doc.page_text(ref, doc.find(ref.uid) + 1)
        dlg = SplitDialog(refs, detect, render, label, self.settings, self)
        if dlg.exec() != QDialog.Accepted:
            return
        dlg.store(self.settings)
        self.settings.save()
        jobs = [(ref, [fitpage.shown_to_pdf(doc, ref, r) for r in rs]) for ref, rs in dlg.result_jobs() if rs]
        if not jobs:
            return
        self._pages_before = list(doc.pages)
        try:
            made = self._busy(lambda prog: doc.split_objects(jobs, prog, bleed=dlg.bleed(),
                                                                      bleed_mode=dlg.bleed_mode()), "Objekte werden zu Seiten …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Zerlegen nicht möglich:\n{e}")
            return
        self._reset_renders()
        self._after_change(select_uids=[r.uid for r, _pl in made], follow=False)
        nd = sum(len(pl.get("delete") or ()) for _r, pl in made)
        self.statusBar().showMessage(f"{len(made)} Objekt(e) als eigene Seiten eingefügt (hinter der Originalseite)"
                                     + (" · Text dort in Kurven" if nd else "") + " – Strg+Z macht es rückgängig", 10000)

    def _on_thumbs_moved(self, uids, target):
        if self.doc:
            self._pages_before = list(self.doc.pages)
        if self.doc and self.doc.move(uids, target):
            self._after_change(select_uids=uids)

    def _on_thumbs_files(self, files, target):
        self._insert_files(files, target)

    def insert_dialog(self):
        if not self.doc:
            return
        start = self.settings.last_dir or os.path.dirname(self.doc.display_path)
        files, _ = QFileDialog.getOpenFileNames(self, "Seiten einfügen aus …", start,
                                                svgdoc.FILE_FILTER)
        if files:
            sel = self.thumbs.selected_uids()
            if sel:
                target = max(self.doc.find(u) for u in sel) + 1
            else:
                target = self.canvas.current() + 1
            self._insert_files(files, target)

    def _insert_files(self, files, target):
        if not self.doc:
            if files:
                self.open_file(files[0])
                if len(files) > 1 and self.doc:
                    self._insert_files(files[1:], len(self.doc.pages))
            return
        added, t = [], target
        self._pages_before = list(self.doc.pages)
        for f in files:
            kind = svgdoc.kind_of(f)
            if kind is None or kind == "ps":
                QMessageBox.warning(self, APP_NAME, f"{os.path.basename(f)}: " + (
                    "PostScript/EPS wird nicht unterstützt." if kind == "ps" else "Dateiformat nicht erkannt."))
                continue
            if kind in ("svg", "ai", "image"):
                res = (self._convert_svg(f) if kind == "svg" else self._convert_ai(f) if kind == "ai"
                       else self._convert_image(f))
                if res is None:
                    continue
                f = res.pdf
            else:
                res = self._slim_pdf(f)              # 311
                if res is not None:
                    f = res.pdf
                    self.statusBar().showMessage(res.message(), 8000)
            try:
                n = self.doc.insert_file(f, t)
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"{os.path.basename(f)} konnte nicht "
                                    f"eingefügt werden:\n{e}")
                continue
            added += [r.uid for r in self.doc.pages[t:t + n]]
            t += n
        if added:
            self._after_change(select_uids=added)
            self.statusBar().showMessage(f"{len(added)} Seite(n) eingefügt", 5000)

    def undo(self):
        if self.doc and self.doc.can_undo():
            self._pages_before = list(self.doc.pages)
            if self._busy(lambda prog: self.doc.undo(prog), "Farben werden zurückgesetzt …"):
                self._reset_renders()
            self._after_change(follow=False, keep_view=True)

    def redo(self):
        if self.doc and self.doc.can_redo():
            self._pages_before = list(self.doc.pages)
            if self._busy(lambda prog: self.doc.redo(prog), "Farben werden ersetzt …"):
                self._reset_renders()
            self._after_change(follow=False, keep_view=True)

    # ---- Farben ersetzen ------------------------------------------------
    def _busy(self, fn, text):
        """fn(progress) mit Fortschrittsanzeige (erscheint erst, wenn es länger dauert)."""
        dlg = QProgressDialog(text, None, 0, 100, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(400)
        dlg.setCancelButton(None)

        def prog(a, b):
            dlg.setValue(int(100 * a / max(b, 1)))
            QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return fn(prog)
        finally:
            QApplication.restoreOverrideCursor()
            dlg.close()

    def _reset_renders(self, uids=None):
        """Nach geänderten Farben: alle Bilder neu rendern. uids: nur die Miniaturen dieser Seiten (224)."""
        if uids is None:
            self.thumb_cache.clear()    # Miniaturen zeigen bis zum neuen Bild das letzte (thumb_last)
        else:
            for k in [k for k in self.thumb_cache if k[0] in uids]:
                del self.thumb_cache[k]
        # Seitenbilder nicht freigeben: rebuild() lässt das bisherige Bild stehen, bis das neue gerendert ist
        pagetext.release()

    def _drop_temps(self):
        """Kopien mit ersetzten Farben früherer Dokumente löschen (soweit nicht mehr offen)."""
        if not self._old_temps:
            return
        self.worker.release()
        left = []
        for p in self._old_temps:
            try:
                os.remove(p)
            except FileNotFoundError:
                pass
            except OSError:
                left.append(p)
        self._old_temps = left

    def recolor_dialog(self):
        if not self.doc or self.kiosk.active:
            return
        try:
            colors, alias = self._busy(lambda prog: self.doc.colors_merged(prog), "Farben werden gelesen …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Die Farben konnten nicht gelesen werden:\n{e}")
            return
        if not colors:
            QMessageBox.information(self, APP_NAME, "Im Dokument wurden keine Vektorfarben in "
                                    "Grau, RGB oder CMYK und keine Spotfarben gefunden.")
            return
        self._libs_changed()            # Auswahl evtl. in ProofView geändert
        from .recolor_dialog import RecolorDialog
        try:
            canon_of = {m: c for c, ms in alias.items() for m in ms}
            rules_in = {}                   # 244: Regeln der zusammengefassten Schlüssel auf den Stellvertreter
            for (k, use), v in self.doc.rules.items():
                rules_in.setdefault((canon_of.get(k, k), use), v)
            dlg = RecolorDialog(colors, rules_in, self.icc, self,
                                alt=self.settings.recolor_alt, spot_info=self.doc.spot_info(),
                                manage_libs=self.spot_libraries, icc_name=self.doc.icc_name,
                                save_dir=self.settings.recolor_dir,
                                tolerance=self.settings.recolor_tol, doc_name=self.doc.display_path,
                                picker=self.pick_page_rgb)
        except Exception as e:      # nie stumm scheitern
            import traceback
            QMessageBox.warning(self, APP_NAME, "Der Dialog „Farben ersetzen“ konnte nicht geöffnet "
                                f"werden:\n{e}\n\n{traceback.format_exc()[-1500:]}")
            return
        dlg.color_alias = alias
        # „Übernehmen“ wendet an, das Fenster bleibt offen (schließen: Abbrechen bzw. X)
        dlg.apply_requested.connect(lambda: self._apply_recolor(dlg))
        dlg.exec()
        if dlg.tolerance() != self.settings.recolor_tol:
            self.settings.recolor_tol = dlg.tolerance()
            self.settings.save()

    def _apply_recolor(self, dlg):
        """Zuordnung aus dem offenen Dialog „Farben ersetzen“ anwenden."""
        self.settings.recolor_alt = dlg.alt_mode()
        rules = dlg.result_rules()
        alias = getattr(dlg, "color_alias", None) or {}
        if alias:                                   # 244: Zuordnung gilt für alle zusammengefassten Schlüssel
            rules = {(m, use): v for (k, use), v in rules.items() for m in alias.get(k, [k])}
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_rules(rules, prog),
                                 "Farben werden ersetzt …")
        except Exception as e:
            QMessageBox.warning(dlg, APP_NAME, f"Ersetzen fehlgeschlagen:\n{e}")
            return
        if not changed:
            dlg.mark_applied()
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        hid = sum(1 for v in self.doc.rules.values() if v[0] == recolor.HIDE)
        cut = sum(1 for (_k, u) in self.doc.rules if u == recolor.CUT)
        glo = sum(1 for (_k, u) in self.doc.rules if u == recolor.GLOSS)
        whi = sum(1 for (_k, u) in self.doc.rules if u == recolor.WHITE)
        n = len(self.doc.rules) - hid - cut - glo - whi
        parts = []
        if n:
            parts.append(f"{n} Farbe(n) durch Spotfarben ersetzt")
        if cut:
            parts.append(f"Schneidekontur um {cut} Farbe(n)")
        if glo:
            parts.append(f"Lackfläche für {glo} Farbe(n)")
        if whi:
            parts.append(f"Weißfläche für {whi} Farbe(n)")
        if hid:
            parts.append(f"{hid} Farbe(n) werden nicht gedruckt")
        self.statusBar().showMessage(
            (" · ".join(parts) + " – speichern mit „Speichern unter“ oder „In PrintFactory Layout "
             "öffnen“") if parts else "Ersetzte Farben zurückgenommen", 8000)
        dlg.mark_applied("Übernommen ✓ – " + (" · ".join(parts) if parts else "keine Zuordnung"))

    def _view_uid(self, cv, before):
        """uid der Seite, die eine Ansicht gerade zeigt (aus der Seitenliste `before`)."""
        i = cv.single_index if cv.mode == "single" else cv.current()
        return before[i].uid if 0 <= i < len(before) else None

    def _view_state(self):
        """Zoom und Bildlauf beider Ansichten samt angezeigter Seite und Seitengröße."""
        out = {}
        for c in (self.canvas, self.canvas2):
            it = c.current_item()
            out[c] = (c.z, c.fit, c.horizontalScrollBar().value(), c.verticalScrollBar().value(),
                      (it.ref.uid, round(it.w, 2), round(it.h, 2)) if it is not None else None)
        return out

    def _restore_view(self, state):
        """Zoom und Bildlauf wiederherstellen, wenn dieselbe Seite in gleicher Größe angezeigt wird."""
        for c, (z, fit, hx, vy, page) in state.items():
            it = c.current_item()
            if page is None or it is None or (it.ref.uid, round(it.w, 2), round(it.h, 2)) != page:
                continue
            if abs(c.z - z) > 1e-9 or c.fit != fit:
                c.set_zoom(z, fit)
            c.horizontalScrollBar().setValue(hx)
            c.verticalScrollBar().setValue(vy)

    def _after_change(self, select_uids=None, select_index=None, rebuild=True, follow=True,
                      before=None, keep_view=False):
        """Nach einer Änderung der Seitenliste neu aufbauen.
        follow=False: beide Ansichten bleiben auf ihrer Seite stehen (z. B. Drehen).
        keep_view=True: zusätzlich Zoom und Ausschnitt behalten (Objekte bearbeitet, Farben, Rückgängig)."""
        view = self._view_state() if keep_view else None
        self._after_change_inner(select_uids, select_index, rebuild, follow, before)
        pc = getattr(self.doc, "pending_conv", None) if self.doc else None
        if pc and len(self.doc._undo) > pc.get("base", 0):     # 263: erste Bearbeitung – jetzt umwandeln
            QTimer.singleShot(0, lambda: self._flush_cut_conv(True))
        if view is not None:
            self._restore_view(view)
            QTimer.singleShot(0, lambda: self._restore_view(view))     # nach verzögertem Einpassen

    def _after_change_inner(self, select_uids=None, select_index=None, rebuild=True, follow=True, before=None):
        doc = self.doc
        if hasattr(self, "objmgr"):
            self.objmgr.schedule()
        if rebuild and doc:
            before = before if before is not None else getattr(self, "_pages_before", None)
            self._pages_before = None
            keep = {}
            if before:
                for c in (self.canvas, self.canvas2):
                    keep[c] = self._view_uid(c, before)
            n = len(doc.pages)
            # jede Ansicht bleibt auf derselben Seite wie vorher (auch nach Löschen/Verschieben);
            # die rechte Vergleichsansicht folgt nie der Auswahl
            for c in (self.canvas, self.canvas2):
                j = doc.find(keep[c]) if keep.get(c) else -1
                if j < 0:
                    j = min(c.single_index if c.mode == "single" else c.current(), n - 1)
                if c.mode == "single":
                    c.single_index = j
                c._current = j
            for c in (self.canvas, self.canvas2):
                c.rebuild(keep_view=True)
            self._on_current2(self.canvas2.current())
            self._fill_thumbs(select_uids)
            left = doc.find(keep[self.canvas]) if keep.get(self.canvas) else -1
            if not follow and left >= 0:
                self.goto(left)
            elif select_index is not None:
                self.goto(select_index)
            elif select_uids:
                i = doc.find(select_uids[0])
                if i >= 0:
                    self.goto(i)
            else:
                self.goto(min(self.canvas.current(), len(doc.pages) - 1))
        if doc:
            n = len(doc.pages)
            self.page_spin.setMaximum(n)
            self.page_lbl.setText(f" / {n} ")
            for s in (self.cmp_left, self.cmp_right):
                s.setMaximum(n)
            star = " *" if doc.modified else ""
            self.setWindowTitle(f"{os.path.basename(doc.display_path)}{star} – {APP_NAME} {__version__}")
        self._update_actions()
        self._update_page_status()

    def _update_actions(self):
        has = self.doc is not None
        self.schedule_check()                               # 331
        for a in (self.a_crop, self.a_save, self.a_corel, self.a_cocut, self.a_fonts, self.a_fonts_all, self.a_props, self.a_grow, self.a_print, self.a_rotl, self.a_rotr, self.a_del, self.a_ins,
                  self.a_fitpage, self.a_edge, self.a_holes, self.a_split, self.a_weed, self.a_recolor, self.a_extract, self.a_fit, self.a_fitw, self.a_proof, self.a_print_sel):
            a.setEnabled(has)
        self._update_preset_enabled()                       # 330
        self.a_undo.setEnabled(has and self.doc.can_undo())
        self.a_redo.setEnabled(has and self.doc.can_redo())
        self.a_full.setEnabled(has)
        viewer = bool(has and getattr(self.doc, "viewer", False))       # 255: Bearbeitung gesperrt
        off = getattr(self, "_viewer_disabled", None)
        if off is None:
            off = self._viewer_disabled = set()
        for name in self.VIEWER_ACTIONS:
            a = getattr(self, name, None)
            if a is None:
                continue
            if viewer:
                if a.isCheckable() and a.isChecked():
                    a.setChecked(False)
                if a.isEnabled():
                    off.add(name)
                a.setEnabled(False)
            elif name in off:
                a.setEnabled(has)
        if not viewer:
            off.clear()
        if getattr(self, "kiosk", None) is not None and self.kiosk.active:
            # im Vollbild nichts verändern
            for a in (self.a_rotl, self.a_rotr, self.a_del, self.a_ins, self.a_fitpage, self.a_edge, self.a_holes, self.a_split, self.a_recolor,
                      self.a_undo, self.a_redo):
                a.setEnabled(False)

    # =====================================================================
    # Miniaturen
    # =====================================================================
    def _fill_thumbs(self, select_uids=None):
        tl = self.thumbs
        tl.blockSignals(True)
        tl.clear()
        if self.doc:
            cur = self.canvas.current()
            sel = set(select_uids or [])
            for i, ref in enumerate(self.doc.pages):
                it = QListWidgetItem()
                it.setData(UID, ref.uid)
                it.setData(SIZE, self.doc.size(ref))
                it.setData(ROT, ref.rot)
                it.setData(LABEL, self.doc.label(ref, i + 1))
                it.setData(CUR, i == cur)
                it.setToolTip(self._page_tip(ref))
                pm = self._thumb_pm(ref)
                if pm is not None:
                    it.setData(PIX, pm)
                tl.addItem(it)
                if ref.uid in sel:
                    it.setSelected(True)
        tl.blockSignals(False)
        self._request_thumbs()
        n = len(self.doc.pages) if self.doc else 0
        self._update_thumb_info()

    def _page_tip(self, ref):
        src = self.doc.sources[ref.src]
        t = self._box_describe(ref).replace("   (", "\n(")
        if ref.src != 0:
            t += f"\naus {os.path.basename(src.path)}, Seite {ref.index + 1}"
        if ref.rot:
            t += f"\ngedreht um {ref.rot}°"
        return t

    def _thumb_px(self):
        return int(self.thumbs.eff() * self.devicePixelRatioF())

    def _thumb_pm(self, ref):
        pm = self.thumb_cache.get((ref.uid, ref.rot, self.doc.box, (self.doc.spot, self.doc.gen),
                                   self._thumb_px()))
        if pm is None:          # bis zum neuen Bild das zuletzt gerenderte dieser Seite zeigen
            pm = getattr(self, "thumb_last", {}).get((ref.uid, ref.rot, self.doc.box, self._thumb_px()))
        return pm

    def _request_thumbs(self):
        if not self.doc:
            return
        hold = getattr(self, "_thumb_hold", 0.0) - time.time()
        if hold > 0:                                        # nach dem Bearbeiten erst nach einer Pause (224)
            if not hasattr(self, "_thumb_timer"):
                self._thumb_timer = QTimer(self)
                self._thumb_timer.setSingleShot(True)
                self._thumb_timer.timeout.connect(self._request_thumbs)
            self._thumb_timer.start(int(hold * 1000) + 20)
            return
        px = self._thumb_px()
        box = self.doc.box
        spot = (self.doc.spot, self.doc.gen)
        self.worker.cancel(lambda k: k[0] == "th")
        # sichtbare Miniaturen zuerst
        vis = set()
        vr = self.thumbs.viewport().rect()
        lazy = self.thumbs.eff() > THUMB_LAZY            # 313: große Miniaturen nur im Umkreis der Ansicht
        near = vr.adjusted(0, -vr.height(), 0, vr.height())
        around = set()
        for i in range(self.thumbs.count()):
            r = self.thumbs.visualItemRect(self.thumbs.item(i))
            if r.intersects(vr):
                vis.add(i)
            if r.intersects(near):
                around.add(i)
            elif around and r.top() > near.bottom():
                break
        for i, ref in enumerate(self.doc.pages):
            if (ref.uid, ref.rot, box, spot, px) in self.thumb_cache:
                continue
            if lazy and i not in around:
                continue
            w, h = self.doc.size(ref)
            scale = px / max(w, h)
            src = self.doc.sources[ref.src]
            self.worker.request(("th", ref.uid, ref.rot, box, spot, px), src.disp_path,
                                ref.index, ref.rot, scale, prio=(4 if i in vis else 5) + i * 1e-6,
                                meta=None, box=box, spot=spot[0], layers=self.doc.view_layers)

    def _on_rendered(self, key, qimg, meta):
        if key[0] != "th" or qimg.isNull():
            return
        _t, uid, rot, box, spot, px = key
        pm = QPixmap.fromImage(qimg)
        self.thumb_cache[(uid, rot, box, spot, px)] = pm
        if not hasattr(self, "thumb_last"):
            self.thumb_last = {}
        self.thumb_last[(uid, rot, box, px)] = pm
        self._trim_thumb_cache()
        if not self.doc:
            return
        i = self.doc.find(uid)
        if 0 <= i < self.thumbs.count():
            it = self.thumbs.item(i)
            if (it.data(UID) == uid and it.data(ROT) == rot and box == self.doc.box
                    and spot == (self.doc.spot, self.doc.gen)):
                it.setData(PIX, pm)

    def _trim_thumb_cache(self):
        """313: Miniaturen-Speicher nach Größe begrenzen (THUMB_BYTES) statt nach Anzahl – älteste zuerst. thumb_last
        behält je Seite nur das neueste Bild."""
        def size(pm):
            return pm.width() * pm.height() * 4
        total = sum(size(pm) for pm in self.thumb_cache.values())
        if total > THUMB_BYTES or len(self.thumb_cache) > 4000:
            for k in list(self.thumb_cache):
                if total <= THUMB_BYTES * 0.8 and len(self.thumb_cache) <= 3000:
                    break
                total -= size(self.thumb_cache.pop(k))
        last = getattr(self, "thumb_last", {})
        if len(last) > 2 * max(1, len(self.doc.pages) if self.doc else 1):
            seen = {}
            for k in last:                     # Einfügereihenfolge: das letzte je Seite gewinnt
                seen[k[0]] = k
            keep = set(seen.values())
            for k in [k for k in last if k not in keep]:
                del last[k]

    def _on_thumb_size(self, v):
        self.thumbs.set_thumb_size(v)
        self.settings.thumb_size = int(v)
        self._thumb_timer.start()     # vorhandene Bilder werden bis dahin skaliert gezeigt

    def _update_thumb_info(self):
        n = len(self.doc.pages) if self.doc else 0
        k = len(self.thumbs.selectedItems())
        self.thumb_info.setText(f"{n} Seite(n)" + (f" · {k} markiert" if k > 1 or
                                                     self.thumbs.select_mode and k else ""))

    def _set_select_mode(self, on):
        """Auswahlmodus (Touch): Antippen/Klicken schaltet Markierungen um, Haken sichtbar."""
        tl = self.thumbs
        tl.select_mode = on
        tl.setSelectionMode(QAbstractItemView.MultiSelection if on
                            else QAbstractItemView.ExtendedSelection)
        tl.viewport().update()
        self._update_thumb_info()

    def thumbs_select_all_touch(self):
        self.thumbs.selectAll()
        self._edit_from_view = False
        self._mark_active()

    def _thumb_menu_button(self):
        """„⋮“: Menü für die markierten Seiten (ohne Markierung: aktuelle Seite)."""
        if not self.doc:
            return
        tl = self.thumbs
        if not tl.selectedItems():
            it = tl.item(self.canvas.current())
            if it is not None:
                it.setSelected(True)
        rows = sorted(tl.row(i) for i in tl.selectedItems())
        if not rows:
            return
        b = self.btn_menu
        self._page_menu(rows[0], b.mapToGlobal(b.rect().bottomLeft()))

    def _canvas_menu(self, cv, pos):
        """Rechtsklick / Halten in der Seitenansicht: Menü für die angezeigte Seite."""
        if getattr(cv, "_suppress_ctx", False) or cv._xf_drag is not None:   # Rechtsklick beim Ziehen = Kopie (192)
            cv._suppress_ctx = False
            return
        if not self.doc or cv.poly_active():         # Punkte bearbeiten: Rechtsklick entfernt einen Punkt
            return
        if cv.guide_menu(pos):                       # 320: Rechtsklick auf eine Hilfslinie
            return
        if cv.node_active():                         # Knoten bearbeiten: eigenes Menü
            vp = pos.toPoint() if hasattr(pos, "toPoint") else pos
            cv.node_menu(cv.viewport().mapToGlobal(vp))
            return
        i = cv.single_index if cv.mode == "single" else cv.current()
        if not (0 <= i < len(self.doc.pages)):
            return
        if self.a_select.isChecked() or (cv.draw_tool and cv.obj_selection() is not None):
            vp = pos.toPoint() if hasattr(pos, "toPoint") else pos
            from PySide6.QtCore import QPointF
            r = cv.obj_menu_select(QPointF(vp))
            if r == "cut":
                self.active = cv
                self._cut_menu(cv, cv.viewport().mapToGlobal(vp))
                return
            if r:
                self.active = cv
                self._obj_menu(cv, cv.viewport().mapToGlobal(vp))
                return
        elif cv.finish_view():                       # 145: Konturen auch ohne Werkzeug
            vp = pos.toPoint() if hasattr(pos, "toPoint") else pos
            from PySide6.QtCore import QPointF
            if cv.cut_menu_select(QPointF(vp)):
                self.active = cv
                self._cut_menu(cv, cv.viewport().mapToGlobal(vp))
                return
        tl = self.thumbs
        it = tl.item(i)
        if it is not None and not it.isSelected():
            tl.clearSelection()
            it.setSelected(True)
        self.active = cv
        self._menu_canvas = cv
        self._edit_from_view = self._mode() == "compare"
        self._show_outline_state()
        self._mark_active()
        self._page_menu(i, cv.viewport().mapToGlobal(pos.toPoint() if hasattr(pos, "toPoint")
                                                       else pos), from_view=True)

    def _page_spin_done(self):
        """Enter im Seitenfeld: mit Bildschirmtastatur zurück zur Seite (Tastatur geht zu)."""
        if self.page_spin.hasFocus() and getattr(self, "osk", None) and self.osk.shown_by_us:
            self.active.setFocus()

    # ---- Endformat / ganze Seite ------------------------------------------
    BOX_TEXT = {pboxes.TRIM: "Trim", pboxes.MEDIA: "Media", pboxes.ALL: "Alles"}

    def _box_mode(self):
        b = self.settings.page_box
        return b if b in self.BOX_TEXT else pboxes.TRIM

    def _box_label(self):
        mode = self._box_mode()
        self.a_box.setIconText(self.BOX_TEXT[mode])
        self.a_box.setText({pboxes.TRIM: "Anzeige: Endformat (TrimBox)", pboxes.MEDIA: "Anzeige: ganze Seite (MediaBox)",
                            pboxes.ALL: "Anzeige: alles – auch außerhalb der Seite"}[mode] + "\tB")
        self.a_box.setToolTip(
            {pboxes.TRIM: "Angezeigt: Endformat (TrimBox; ohne TrimBox die CropBox)",
             pboxes.MEDIA: "Angezeigt: ganze Seite (MediaBox), Endformat als blaue Linie",
             pboxes.ALL: "Angezeigt: ganze Seite und alle Objekte außerhalb (Fläche außerhalb abgedunkelt, nur Anzeige)"}
            [mode] + " – Klick oder B schaltet um: Trim → Media → Alles")

    def _box_describe(self, ref):
        if self.doc.box == pboxes.ALL:
            src = self.doc.sources[ref.src]
            t = pboxes.describe(src.boxes[ref.index], pboxes.MEDIA, ref.rot)
            return t + ("   (Ansicht: alles)" if (getattr(src, "all_rect", None) or {}).get(ref.index) else "")
        return pboxes.describe(self.doc.boxes(ref), self.doc.box, ref.rot)

    def _cycle_box(self):
        order = [pboxes.TRIM, pboxes.MEDIA, pboxes.ALL]
        self._set_box(order[(order.index(self._box_mode()) + 1) % 3])

    def _set_box(self, box):
        if box is True or box is False:                 # alte Aufrufe (an/aus)
            box = pboxes.MEDIA if box else pboxes.TRIM
        self.settings.page_box = box
        self._box_label()
        if not self.doc or self.doc.box == box:
            return
        self.doc.box = box
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.doc._apply_rules()                     # Ansicht „Alles“: Anzeige-Kopien mit erweiterten Boxen (202)
        except Exception:
            pass
        finally:
            QApplication.restoreOverrideCursor()
        self._reset_renders()
        sel = self.thumbs.selected_uids()
        for c in (self.canvas, self.canvas2):
            cur = c.current()
            fit = c.fit
            c.rebuild()
            c.goto(cur)
            if fit:
                c.apply_fit(fit)
        self._fill_thumbs(select_uids=sel)
        self._update_page_status()
        self.objmgr.schedule()
        if self.kiosk.active:
            self.kiosk.update_label()
        msg = {pboxes.MEDIA: "Anzeige: ganze Seite (MediaBox) – Endformat als blaue Linie",
               pboxes.TRIM: "Anzeige: Endformat (TrimBox)"}.get(box)
        if box == pboxes.ALL:
            n = sum(1 for s_ in self.doc.sources for _ in (getattr(s_, "all_rect", None) or {}))
            msg = ("Anzeige: alles – " + (f"{n} Seite(n) mit Objekten außerhalb der Seite (Fläche außerhalb abgedunkelt) · "
                                          "nur Anzeige – zum Weitergeben Rechtsklick › „Seite auf alle Objekte erweitern“"
                                          if n else "keine Objekte außerhalb der Seite"))
        self.statusBar().showMessage(msg, 6000)

    # ---- Seitenhintergrund (Punkt 135) -----------------------------------
    def _page_bg(self):
        v = getattr(self.settings, "page_bg", "white")
        return v if v in dict(PAGE_BGS) else "white"

    def _bg_label(self):
        cur = self._page_bg()
        for k, a in self._bg_acts.items():
            a.setChecked(k == cur)
        self.a_bg.setToolTip(f"Seitenhintergrund: {dict(PAGE_BGS)[cur]} – Klick oder H schaltet weiter, Pfeil wählt.\n"
                             "Transparentes Raster: die Seite liegt wie auf Klarfolie, weiße Objekte und Weiß-Flächen "
                             "werden sichtbar. Nur Anzeige – Datei und Druck bleiben unverändert.")

    def _cycle_page_bg(self):
        keys = [k for k, _l in PAGE_BGS]
        self.set_page_bg(keys[(keys.index(self._page_bg()) + 1) % len(keys)])

    def set_page_bg(self, mode):
        if mode not in dict(PAGE_BGS):
            mode = "white"
        changed = mode != self._page_bg() or any(c.page_bg != mode for c in (self.canvas, self.canvas2))
        self.settings.page_bg = mode
        self._bg_label()
        for c in (self.canvas, self.canvas2):
            c.page_bg = mode
        if changed and self.doc:
            self.doc.gen += 1             # Seitenbilder neu (Hintergrund ist im Bild)
            self._reset_renders()
            self._after_change(select_uids=self.thumbs.selected_uids(), follow=False, keep_view=True)
        if changed:
            self.statusBar().showMessage(f"Seitenhintergrund: {dict(PAGE_BGS)[mode]} (nur Anzeige)", 4000)

    # ---- Spotfarben -----------------------------------------------------
    def _set_spot(self, on):
        self.settings.spot_library = bool(on)
        if not self.doc or self.doc.spot == bool(on):
            return
        self.doc.spot = bool(on)
        sel = self.thumbs.selected_uids()
        for c in (self.canvas, self.canvas2):
            c.rebuild(keep_view=True)
        self._fill_thumbs(select_uids=sel)
        if on:
            n = len(spots.libs())
            msg = (f"Spotfarben: Werte aus {n} Farbbibliothek(en)" if n else
                   "Spotfarben: keine Farbbibliothek gefunden – es gilt die Alternativfarbe der PDF")
        else:
            msg = "Spotfarben: Alternativfarbe der PDF"
        self.statusBar().showMessage(msg, 5000)

    # ---- Lupe und Umrisse -----------------------------------------------------
    def _set_zoom_tool(self, on):
        if on and getattr(self, "a_measure", None) is not None and self.a_measure.isChecked():
            self.a_measure.setChecked(False)
        nodes = any(c.node_active() for c in (self.canvas, self.canvas2))
        if on:
            self._uncheck_draw()
        if on and self.a_crop.isChecked():
            self.a_crop.setChecked(False)
        if on and self.a_text.isChecked():
            self.a_text.setChecked(False)
        if on and self.a_select.isChecked():
            if nodes:            # 305: Knoteneditor bleibt offen (167), Auswahlwerkzeug sichtbar aus, ein Klick zurück
                self._zoom_over_nodes = True
                self._keep_sel_canvas = True
                try:
                    self.a_select.setChecked(False)
                finally:
                    self._keep_sel_canvas = False
            else:
                self.a_select.setChecked(False)
        for c in (self.canvas, self.canvas2):
            c.set_zoom_tool(on)
        if not on and getattr(self, "_zoom_over_nodes", False):
            self._zoom_over_nodes = False
            if not self.a_select.isChecked():   # Lupe aus (Esc, Klick aufs Auswahlwerkzeug, Ende) → Auswahl wieder an
                self.a_select.setChecked(True)
        self.statusBar().showMessage("Lupe: Rahmen aufziehen zoomt, Klick vergrößert, Alt+Klick "
                                     "verkleinert, Esc beendet" if on else
                                     "Hand: Ziehen verschiebt die Seite (Lupe auch mit Strg + Rahmen)", 5000)

    # ---- Objekte auswählen: Schneidekontur / Lack / Weiß ------------------------
    def _set_select_tool(self, on):
        if not on and getattr(self, "_keep_sel_canvas", False):
            return                               # 305: nur die Schaltfläche (Lupe über dem Knoteneditor)
        if on:
            self._end_measure()                      # 250
            self._uncheck_draw()
        if on:
            for a in (self.a_zoom, self.a_text, self.a_crop):
                if a.isChecked():
                    a.setChecked(False)
        for c in (self.canvas, self.canvas2):
            c.set_select_tool(on)
        self.statusBar().showMessage(
            "Objekte auswählen: Klick wählt, Umschalt+Klick fügt hinzu, Rahmen ziehen (Alt: alles Berührte, "
            "Umschalt: hinzufügen/abwählen), Doppelklick = gleiche Farbe, Alt+Klick = Objekt darunter – Rechtsklick weist Schneidekontur, Lack oder Weiß zu"
            if on else "Hand: Ziehen verschiebt die Seite", 8000)

    # ---- Beschneiden per Rahmen ---------------------------------------------------
    CROP_ANCHORS = (("oben links", 0, 0), ("oben Mitte", .5, 0), ("oben rechts", 1, 0),
                    ("Mitte links", 0, .5), ("Mitte", .5, .5), ("Mitte rechts", 1, .5),
                    ("unten links", 0, 1), ("unten Mitte", .5, 1), ("unten rechts", 1, 1))

    def _crop_bar(self):
        from PySide6.QtWidgets import QDoubleSpinBox, QPushButton
        w = QWidget()
        w.setObjectName("toolbar")
        lay = FlowRow(w)                     # bricht bei Platzmangel um (1.15.6)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.addWidget(QLabel("Beschneiden:"))
        self.crop_sp = {}
        for key, lab in (("x", "X"), ("y", "Y"), ("w", "B"), ("h", "H")):
            lay.addWidget(QLabel(lab))
            sp = QDoubleSpinBox()
            sp.setRange(0.0, 100000.0)
            sp.setDecimals(1)
            sp.setSuffix(" mm")
            sp.setKeyboardTracking(False)
            sp.setMinimumWidth(92)
            sp.valueChanged.connect(lambda _v, k=key: self._crop_spin(k))
            sp.setProperty("pfNoReset", True)       # 351
            self.crop_sp[key] = sp
            lay.addWidget(sp)
        lay.addSpacing(8)
        self.crop_anchor_lb = QLabel("")
        self.crop_anchor_lb.setToolTip("Bezugspunkt für X und Y: Klick auf einen der neun Punkte im Rahmen (er bleibt beim "
                                       "Ändern von Breite und Höhe stehen)")
        lay.addWidget(self.crop_anchor_lb)
        self.crop_ratio_cb = QCheckBox("Seitenverhältnis")
        self.crop_ratio_cb.setToolTip("Seitenverhältnis des Rahmens beibehalten (beim Ziehen auch mit Umschalt)")
        self.crop_ratio_cb.toggled.connect(lambda on: [setattr(c, "crop_ratio", on) for c in (self.canvas, self.canvas2)])
        lay.addWidget(self.crop_ratio_cb)
        self.crop_snap_cb = QCheckBox("Einrasten")
        self.crop_snap_cb.setChecked(True)
        self.crop_snap_cb.setToolTip("An Seitenkanten, Inhalt und Objektkanten einrasten (Alt hält es beim Ziehen aus)")
        self.crop_snap_cb.toggled.connect(lambda on: [setattr(c, "crop_snap", on) for c in (self.canvas, self.canvas2)])
        lay.addWidget(self.crop_snap_cb)
        lay.addStretch(1)
        self.crop_hint = QLabel("Rahmen auf der Seite aufziehen")
        self.crop_hint.setObjectName("muted")
        self.crop_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.crop_hint, 1)
        b = QPushButton("Anwenden")
        b.setToolTip("Auf den Rahmen beschneiden – Seite = Rahmen, Objekte außerhalb werden entfernt (Enter)")
        b.clicked.connect(self._crop_apply)
        self.crop_ok = b
        lay.addWidget(b)
        b3 = QPushButton("Entfernen")                  # Punkt 267
        b3.setToolTip("Alles löschen, was ganz im Rahmen liegt (Objekte, Wörter, Gruppen, Schneidekonturen) – die "
                      "Seite bleibt gleich groß; angeschnittene Objekte bleiben (Entf)")
        b3.clicked.connect(self._crop_remove)
        self.crop_del = b3
        lay.addWidget(b3)
        b2 = QPushButton("Abbrechen")
        b2.clicked.connect(lambda: self.a_crop.setChecked(False))
        lay.addWidget(b2)
        self._crop_guard = False
        return w

    def _set_crop_tool(self, on):
        if on:
            self._end_measure()                      # 250
            self._uncheck_draw()
        if on:
            for a in (self.a_zoom, self.a_text, self.a_select):
                if a.isChecked():
                    a.setChecked(False)
        for c in (self.canvas, self.canvas2):
            c.set_crop_tool(on)
        self.crop_bar.setVisible(bool(on))
        if on and self.doc:
            self.active.crop_full_page()          # Start: ganze Seite als Rahmen
        self._crop_fill_spins()
        self.statusBar().showMessage(
            "Beschneiden: Kanten nach innen ziehen oder neuen Rahmen aufziehen, Maße in der Leiste – Enter beschneidet, "
            "Esc bricht ab" if on else "Hand: Ziehen verschiebt die Seite", 8000)

    def _crop_follow_page(self):
        """Seitenwechsel bei aktivem Beschneiden: unveränderter (seitengroßer) Rahmen wandert zur neuen Seite."""
        if not self.doc or not self.a_crop.isChecked():
            return
        cur = self._crop_current()
        it = self.active.current_item()
        if it is None:
            return
        if cur is None or (cur[1] is not it and cur[0].crop_is_full(cur[1], cur[2])):
            for c in (self.canvas, self.canvas2):
                if c is not self.active:
                    c.clear_crop()
            self.active.crop_full_page(it)
        self._crop_fill_spins()

    def _crop_current(self):
        for cv in (self.active, self.canvas, self.canvas2):
            cr = cv.crop_rect()
            if cr is not None:
                return cv, cr[0], cr[1]
        return None

    def _on_crop_changed(self, cv):
        self.active = cv if cv.crop_rect() is not None else self.active
        self._crop_fill_spins()

    def _crop_fill_spins(self):
        if not hasattr(self, "crop_sp"):
            return
        cur = self._crop_current()
        if hasattr(self, "crop_anchor_lb"):
            self.crop_anchor_lb.setText(f"Bezug: {self._anchor('crop')[0]}")
        self._crop_guard = True
        try:
            n = len(self._selected_refs()) if self.doc else 0
            for_n = f" · gilt für {n} markierte Seiten" if n > 1 else ""
            if cur is None:
                it = self.active.current_item() if self.doc else None
                pw, ph = (it.w, it.h) if it is not None else (0.0, 0.0)
                _lab, ax, ay = self._anchor("crop")
                self.crop_sp["x"].setValue(ax * pw * MM)
                self.crop_sp["y"].setValue(ay * ph * MM)
                self.crop_sp["w"].setValue(pw * MM)
                self.crop_sp["h"].setValue(ph * MM)
                self.crop_hint.setText("Rahmen aufziehen oder Maße eingeben · Alt: ohne Einrasten · Umschalt: "
                                       "Seitenverhältnis" + for_n)
                self.crop_ok.setEnabled(False)
                self.crop_del.setEnabled(False)
                return
            _cv, _it, r = cur
            _lab, ax, ay = self._anchor("crop")
            self.crop_sp["x"].setValue((r.left() + ax * r.width()) * MM)
            self.crop_sp["y"].setValue((r.top() + ay * r.height()) * MM)
            self.crop_sp["w"].setValue(r.width() * MM)
            self.crop_sp["h"].setValue(r.height() * MM)
            full = _cv.crop_is_full(_it, r)
            self.crop_hint.setText((f"{r.width() * MM:.1f} × {r.height() * MM:.1f} mm".replace(".", ",")
                                    + (" · ganze Seite – Kanten nach innen ziehen oder neuen Rahmen aufziehen" if full
                                       else " · Enter = Anwenden")) + for_n)
            self.crop_ok.setEnabled(r.width() > 0.5 and r.height() > 0.5 and not full)
            self.crop_del.setEnabled(r.width() > 0.5 and r.height() > 0.5 and not full)
        finally:
            self._crop_guard = False

    def _crop_spin(self, key):
        if self._crop_guard or not self.doc:
            return
        from PySide6.QtCore import QRectF
        cur = self._crop_current()
        if cur is None:
            cv = self.active
            it = cv.current_item()
            if it is None:
                return
            r = QRectF(0, 0, it.w, it.h)
        else:
            cv, it, r = cur
        _lab, ax, ay = self._anchor("crop")
        w = self.crop_sp["w"].value() / MM
        h = self.crop_sp["h"].value() / MM
        if self.crop_ratio_cb.isChecked() and r.width() > 0 and r.height() > 0:
            if key == "w":
                h = w * r.height() / r.width()
            elif key == "h":
                w = h * r.width() / r.height()
        if key in ("x", "y"):
            px, py = self.crop_sp["x"].value() / MM, self.crop_sp["y"].value() / MM
        else:                                   # Bezugspunkt bleibt stehen
            px, py = r.left() + ax * r.width(), r.top() + ay * r.height()
        if w <= 0.01 or h <= 0.01:              # nie einen Rahmen ohne Fläche anlegen
            self._crop_fill_spins()
            return
        nr = QRectF(px - ax * w, py - ay * h, w, h).intersected(QRectF(0, 0, it.w, it.h))
        if nr.width() <= 0.01 or nr.height() <= 0.01:
            self._crop_fill_spins()
            return
        cv.set_crop_rect(it, nr)
        self._crop_fill_spins()

    def _crop_apply(self):
        cur = self._crop_current()
        if cur is None or not self.doc:
            return
        cv, it, r = cur
        if r.width() < 0.5 or r.height() < 0.5 or cv.crop_is_full(it, r):
            return
        from . import fitpage
        doc = self.doc
        refs, rects = self._crop_rects(it, r, skip_full=True)
        if not refs:
            QMessageBox.information(self, APP_NAME, "Auf den markierten Seiten gibt es mit diesem Rahmen nichts zu "
                                    "beschneiden (Rahmen außerhalb oder größer als die Seite).")
            return
        self._crop_apply_rects(cv, refs, rects)

    def _crop_rects(self, it, r, skip_full=True):
        """Rahmen r (angezeigte Seite it) je markierter Seite: gleiche Größe, gleiche Lage zum Bezugspunkt; PDF-Koordinaten.
        Rückgabe (Seiten, {uid: (x0, y0, x1, y1)})."""
        from . import objsel
        doc = self.doc
        refs = self._selected_refs() or [it.ref]
        # Rahmen je markierter Seite: gleiche Größe, gleiche Lage zum Bezugspunkt der angezeigten Seite
        _lab, ax, ay = self._anchor("crop")
        dx = r.left() + ax * r.width() - ax * it.w
        dy = r.top() + ay * r.height() - ay * it.h
        rects, sizes = {}, set()
        for rf in refs:
            pw, ph = doc.size(rf)
            sizes.add((round(pw, 1), round(ph, 1)))
            px, py = ax * pw + dx, ay * ph + dy
            x0 = max(0.0, px - ax * r.width())
            y0 = max(0.0, py - ay * r.height())
            x1 = min(pw, px - ax * r.width() + r.width())
            y1 = min(ph, py - ay * r.height() + r.height())
            if x1 - x0 < 0.5 or y1 - y0 < 0.5:
                continue                        # Rahmen liegt außerhalb dieser Seite
            if skip_full and x0 <= 0.5 and y0 <= 0.5 and x1 >= pw - 0.5 and y1 >= ph - 0.5:
                continue                        # Rahmen umfasst diese Seite ganz – nichts zu beschneiden
            mp = objsel.page_objects(doc.sources[rf.src].path, rf.index).mapper(doc.box, rf.rot)
            pts = [objsel.to_pdf(mp, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            rects[rf.uid] = (min(p[0] for p in pts), min(p[1] for p in pts),
                             max(p[0] for p in pts), max(p[1] for p in pts))
        return [rf for rf in refs if rf.uid in rects], rects

    def _merge_images(self, cv):
        """272: markierte Bilder zu einem Bild zusammenfassen – an der Stelle des oberen Bildes, ein Rückgängig-Schritt."""
        from . import objsel, imgmerge
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        ref = it.ref
        path = self.doc.sources[ref.src].path
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            items = imgmerge.collect(path, ref.index, po, idxs)
            grid = imgmerge.plan(items)
            clipped = imgmerge.check_top(items, grid)
            arr, alpha = imgmerge.compose(items, grid)
        except imgmerge.MergeError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.information(self, APP_NAME, f"Bilder zusammenfassen nicht möglich:\n{e}")
            return
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, f"Bilder zusammenfassen fehlgeschlagen:\n{e}")
            return
        QApplication.restoreOverrideCursor()
        top = items[-1]["o"].idx
        others = [e["o"].idx for e in items[:-1]]
        from shapely.geometry import box as _box
        area = _box(*grid[:4])
        between = [o.idx for o in po.objs if others and min(others) < o.idx < top and o.idx not in others
                   and o.visible and o.geom is not None and o.geom.intersects(area)]
        if between:
            r = QMessageBox.question(
                self, APP_NAME, f"Zwischen den Bildern liegen {len(between)} weitere Objekt(e). Das zusammengefasste "
                "Bild kommt an die Stelle des oberen Bildes – Teile der unteren Bilder würden diese Objekte dann "
                "verdecken.\n\nTrotzdem zusammenfassen?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
        ctm_top = list(items[-1]["o"].ctm)
        unclip = items[-1]["o"].xname if clipped else None
        n_undo = len(self.doc._undo)
        self._pages_before = list(self.doc.pages)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done, skipped, _notes, ois, nsi = self.doc.edit_images(
                ref, [top], lambda x, pdf, oi, n, cnt: imgmerge.write_into(x, pdf, arr, alpha, grid, ctm_top,
                                                                           unclip) and None,
                "zusammen_")
            if not done:
                raise imgmerge.MergeError(", ".join(skipped) or "Bild nicht geändert")
            self.doc.img_adjust.pop((nsi, 0, top), None)
            nref = self.doc.pages[self.doc.find(ref.uid)]
            po_n = objsel.page_objects(self.doc.sources[nref.src].path, nref.index)
            g_new = po_n.objs[top].geom if top < len(po_n.objs) and po_n.objs[top].kind == "image" else None
            if g_new is None or g_new.area < 0.98 * area.area:      # Ergebnis würde noch beschnitten
                raise imgmerge.MergeError("Das zusammengefasste Bild wäre durch einen Clip-Pfad beschnitten, der auch "
                                          "andere Objekte betrifft – nicht zusammengefasst.")
            self.doc.delete_objects(nref, set(others))
        except Exception as e:
            QApplication.restoreOverrideCursor()
            while len(self.doc._undo) > n_undo:
                self.doc.undo()
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
            if isinstance(e, imgmerge.MergeError):
                QMessageBox.information(self, APP_NAME, f"Bilder zusammenfassen nicht möglich:\n{e}")
            else:
                QMessageBox.warning(self, APP_NAME, f"Bilder zusammenfassen fehlgeschlagen:\n{e}")
            return
        QApplication.restoreOverrideCursor()
        if len(self.doc._undo) > n_undo + 1:
            self.doc.squash_undo(n_undo)
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        nref = self.doc.pages[self.doc.find(ref.uid)]
        try:                                       # zusammengefasstes Bild markieren
            po2 = objsel.page_objects(self.doc.sources[nref.src].path, nref.index)
            cand = [o.idx for o in po2.objs if o.kind == "image" and o.geom is not None
                    and o.geom.intersects(area) and abs(o.geom.area - area.area) < 0.02 * area.area + 1.0]
            if cand:
                self._reselect(cv, nref, [cand[-1]])
        except Exception:
            pass
        X0, Y0, X1, Y1, ppt, W, H, exact = grid
        self.statusBar().showMessage(
            f"{len(items)} Bilder zu einem zusammengefasst: {W} × {H} Pixel, {ppt * 72:.0f} ppi"
            + (" (Pixel kopiert, verlustfrei)" if exact else " (auf gemeinsame Auflösung umgerechnet)")
            + (", Lücken transparent" if alpha is not None else "") + " – Strg+Z nimmt es zurück", 12000)

    def _crop_clear_images(self, ref, rect, rb):
        """267: Bilder, die den Rahmen nur teilweise überdecken, bekommen im Rahmen transparente Pixel (SMask; eine
        vorhandene Freistellung bleibt). Rückgabe: Anzahl geänderter Bilder."""
        from . import objsel, imgedit, upscale
        doc = self.doc
        po = objsel.page_objects(doc.sources[ref.src].path, ref.index)
        cand = []
        for o in po.objs:
            if o.kind != "image" or not o.visible or o.geom is None or o.ctm is None:
                continue
            try:
                if o.geom.intersects(rb) and not rb.contains(o.geom) and o.geom.intersection(rb).area > 0.01:
                    cand.append(o.idx)
            except Exception:
                continue
        if not cand:
            return 0
        np = imgedit._np()
        Image = upscale._pil()
        from PIL import ImageDraw
        x0, y0, x1, y1 = rect

        def fn(x, pdf, oi, _n, _cnt):
            o = po.objs[oi]
            w, h = int(x.get("/Width", 0)), int(x.get("/Height", 0))
            if w <= 0 or h <= 0:
                raise ValueError("Bildgröße unbekannt")
            inv = objsel._inv(o.ctm)
            poly = []
            for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                ux, uy = inv[0] * px + inv[2] * py + inv[4], inv[1] * px + inv[3] * py + inv[5]
                poly.append((ux * w, (1.0 - uy) * h))
            m = Image.new("L", (w, h), 0)
            ImageDraw.Draw(m).polygon(poly, fill=255)
            cut = np.asarray(m, dtype=np.uint8)
            if not cut.any():
                raise ValueError("Rahmen trifft das Bild nicht")
            a = imgedit.alpha_of(x)
            base = np.full((h, w), 255, np.uint8) if a is None else np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)
            base[cut > 0] = 0
            imgedit.set_smask(x, pdf, base)
            return None

        done, _sk, _notes, ois, nsi = doc.edit_images(ref, cand, fn, "ausschnitt_")
        for oi in ois:                     # die Maske ist jetzt Teil des Bildes (wie nach dem Freistellen, 266)
            doc.img_adjust.pop((nsi, 0, oi), None)
        return done or 0

    def _crop_remove(self):
        """Punkt 267: alles löschen, was ganz im Beschneiden-Rahmen liegt – Objekte (Wörter und Gruppen nur ganz),
        Schneidekonturen; Zuweisungen (Weiß/Lack/Kontur) der entfernten Objekte gehen mit. Seite bleibt gleich groß,
        angeschnittene Objekte bleiben. Alle markierten Seiten, ein Rückgängig-Schritt."""
        cur = self._crop_current()
        if cur is None or not self.doc:
            return
        cv, it, r = cur
        if r.width() < 0.5 or r.height() < 0.5:
            return
        if cv.crop_is_full(it, r):
            self.statusBar().showMessage("Entfernen: erst einen Rahmen aufziehen (der ganze Seitenrahmen löscht nichts)",
                                         6000)
            return
        from shapely.geometry import box
        from . import objsel
        doc = self.doc
        refs, rects = self._crop_rects(it, r, skip_full=False)
        if not refs:
            return
        n_undo = len(doc._undo)
        self._pages_before = list(doc.pages)
        n_obj = n_cut = n_img = 0
        try:
            for rf in refs:
                rect = rects[rf.uid]
                rb = box(*rect).buffer(0.01)
                si, pi = rf.src, rf.index
                # 1. Schneidekonturen ganz im Rahmen
                ids = []
                for u in doc.cut_units(si, pi):
                    g = u.get("line")
                    try:
                        if g is not None and not g.is_empty and rb.contains(g):
                            ids.append(u["id"])
                    except Exception:
                        continue
                file_items = []
                if ids:
                    shapes = {}
                    new_sel, new_skip, file_items = doc.cut_removal(si, pi, ids, shapes=shapes)
                    nb, nm = self._bleed_after_removal(si, pi, new_sel, skip=new_skip, drop_file=file_items)
                    if nb is None:
                        nb, nm = dict(doc.page_bleed), dict(doc.page_bleed_mode)
                    doc.set_cut_edits(sel=new_sel, bleed=nb, skip=new_skip, mode=nm, shapes=shapes)
                    n_cut += len(ids)
                # 2. Objekte ganz im Rahmen (Wörter/Gruppen nur ganz)
                ref = doc.pages[doc.find(rf.uid)]
                po = objsel.page_objects(doc.sources[ref.src].path, ref.index)
                idxs = objsel.in_rect(po, rect)
                keep = set()
                for u in objsel.word_units(po, idxs):
                    if len(u) == 1 or u <= idxs:
                        keep |= u
                idxs = keep
                iv = cv._item_by_uid(ref.uid)
                if iv is not None:
                    try:
                        idxs = set(cv._layer_filter(po, idxs))
                        idxs = cv._rect_groups(iv, po, idxs, False)
                    except Exception:
                        pass
                idxs |= set(file_items)
                if idxs:
                    n_obj += doc.delete_objects(ref, idxs) or 0
                # 3. angeschnittene Bilder: Bereich im Rahmen transparent (Maske, Bildpixel bleiben)
                n_img += self._crop_clear_images(doc.pages[doc.find(rf.uid)], rect, rb)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Entfernen nicht möglich:\n{e}")
        if len(doc._undo) > n_undo + 1:
            doc.squash_undo(n_undo)
        for c in (self.canvas, self.canvas2):
            c.clear_crop()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        if not n_obj and not n_cut and not n_img:
            self.statusBar().showMessage("Im Rahmen liegt nichts vollständig – nichts entfernt", 6000)
            return
        parts = []
        if n_obj:
            parts.append(f"{n_obj} Objekt(e)")
        if n_cut:
            parts.append(f"{n_cut} Schneidekontur(en)")
        if n_img:
            parts.append(f"Bereich aus {n_img} Bild(ern) (transparent)")
        self.statusBar().showMessage(" und ".join(parts) + f" im Rahmen entfernt ({len(refs)} Seite(n)) – Strg+Z "
                                     "holt sie zurück", 10000)

    def _crop_apply_rects(self, cv, refs, rects):
        from . import fitpage
        doc = self.doc
        # ohne Dialog: Seite = Rahmen, nicht skalieren, kein Rand (Skalieren/Rand: Rechtsklick → Zuschneiden und skalieren)
        params = fitpage.FitParams(False, True, "none", 100.0, (0, 0, 0, 0), True, rects[refs[0].uid])
        self._pages_before = list(doc.pages)
        try:
            plans = self._busy(lambda prog: doc.fit_pages(refs, params, prog, rects=rects),
                               "Seiten werden beschnitten …" if len(refs) > 1 else "Seite wird beschnitten …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Beschneiden nicht möglich:\n{e}")
            return
        for c in (self.canvas, self.canvas2):
            c.clear_crop()
        self.a_crop.setChecked(False)
        self._reset_renders()
        self._after_change(select_uids=[rf.uid for rf in refs], follow=False)
        if plans:
            sz = sorted({f"{p['size_mm'][0]:.1f} × {p['size_mm'][1]:.1f} mm".replace(".", ",") for _r, p in plans})
            msg = f"{len(plans)} Seite(n) beschnitten: " + ", ".join(sz[:3]) + (" …" if len(sz) > 3 else "")
            nd = sum(len(p.get("delete") or ()) for _r, p in plans)
            if nd:
                msg += f" · {nd} Objekt(e) außerhalb entfernt (Text dort in Kurven)"
            self.statusBar().showMessage(msg + " – Strg+Z macht es rückgängig", 10000)

    def _offer_grow(self, refs=None):
        """Ansicht „Alles“: Liegen auf den weitergegebenen Seiten Objekte außerhalb der Seite, vorher fragen, ob die
        Seite erweitert werden soll (sonst kommt nur der Seitenbereich mit). False = abgebrochen."""
        if not self.doc or self.doc.box != pboxes.ALL:
            return True
        refs = list(refs) if refs is not None else (self._selected_refs() or list(self.doc.pages))
        out = [r for r in refs if (getattr(self.doc.sources[r.src], "all_rect", None) or {}).get(r.index)]
        if not out:
            return True
        b = QMessageBox.question(
            self, APP_NAME, f"{len(out)} Seite(n) haben Objekte außerhalb der Seite. Weitergegeben wird sonst nur der "
            "Seitenbereich.\n\nSeite vorher auf alle Objekte erweitern?",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
        if b == QMessageBox.Cancel:
            return False
        if b == QMessageBox.Yes:
            self.grow_pages(out)
        return True

    @staticmethod
    def _clipped_objects(po, covered=False):
        """Objekte einer Seite, die vollständig beschnitten (unsichtbar) bzw. – mit covered – vollständig von darüber-
        liegenden deckenden Objekten verdeckt sind (220). Schneidekonturen, Weiß/Lack und Text bleiben."""
        from . import corel, objsel
        from shapely.strtree import STRtree
        from shapely.ops import unary_union
        kinds = ("fill", "stroke", "both", "image", "shade")

        def special(o):
            if objsel.is_cut_obj(o):
                return True
            for col in (o.fcol, o.scol):
                try:
                    if col and isinstance(col[0], tuple) and corel.is_finish_space(col[0]):
                        return True
                except Exception:
                    pass
            return False
        clipped = [o.idx for o in po.objs if o.kind in kinds and o.visible and (o.geom is None or o.geom.is_empty)
                   and not special(o)]
        hidden = []
        if covered:
            def opaque(o):
                if not o.visible or o.geom is None or o.geom.is_empty or special(o):
                    return False
                if o.kind in ("fill", "both"):
                    return o.fa >= 0.999 and not o.fop and (o.kind == "fill" or (o.sa >= 0.999 and not o.sop))
                if o.kind == "image":
                    return not (o.imginfo or {}).get("alpha") and getattr(o, "fa", 1.0) >= 0.999
                return False
            occ = [(o.idx, o.geom) for o in po.objs if opaque(o)]
            if occ:
                tree = STRtree([g for _i, g in occ])
                for o in po.objs:
                    if o.kind not in kinds or not o.visible or o.geom is None or o.geom.is_empty or special(o):
                        continue
                    above = [occ[k][1] for k in tree.query(o.geom) if occ[k][0] > o.idx]
                    if not above:
                        continue
                    try:
                        if o.geom.difference(unary_union(above)).area <= 1e-3:
                            hidden.append(o.idx)
                    except Exception:
                        continue
        return clipped, hidden

    def remove_clipped(self, refs=None):
        """Weggeschnittene (und wahlweise verdeckte) Objekte der markierten Seiten entfernen (220), ein Rückgängig-
        Schritt."""
        if not self.doc:
            return
        from PySide6.QtWidgets import QCheckBox
        from . import objsel
        doc = self.doc
        if refs is None or refs is False:
            refs = self._selected_refs() or ([doc.pages[self.active.current()]] if doc.pages else [])
        found = {}
        for rf in refs:
            try:
                po = objsel.page_objects(doc.sources[rf.src].path, rf.index, raw=True)
            except Exception:
                continue
            found[rf.uid] = self._clipped_objects(po, True)
        nc = sum(len(v[0]) for v in found.values())
        nh = sum(len(v[1]) for v in found.values())
        if not nc and not nh:
            self.statusBar().showMessage("Keine weggeschnittenen oder verdeckten Objekte auf "
                                         + ("der Seite" if len(refs) == 1 else f"den {len(refs)} Seiten"), 8000)
            return
        box = QMessageBox(self)
        box.setWindowTitle("Weggeschnittene Objekte entfernen")
        box.setIcon(QMessageBox.Question)
        box.setText(f"{nc} Objekt(e) liegen vollständig außerhalb ihrer Beschneidung (unsichtbar)"
                    + (f", {nh} weitere sind vollständig von deckenden Objekten verdeckt." if nh else ".")
                    + "\n\nEntfernen? Strg+Z holt sie zurück; auf den betroffenen Seiten ist Text danach in Kurven.")
        cb = QCheckBox(f"Auch vollständig verdeckte Objekte entfernen ({nh})")
        cb.setChecked(bool(getattr(self.settings, "clean_covered", False)) and nh > 0)
        cb.setEnabled(nh > 0)
        box.setCheckBox(cb)
        box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        box.button(QMessageBox.Ok).setText("Entfernen")
        box.button(QMessageBox.Cancel).setText("Abbrechen")
        if box.exec() != QMessageBox.Ok:
            return
        cov = cb.isChecked()
        if nh:
            self.settings.clean_covered = cov
            self.settings.save()
        n_undo = len(doc._undo)
        self._pages_before = list(doc.pages)
        total = 0
        try:
            for rf in refs:
                c, h = found.get(rf.uid, ([], []))
                idxs = sorted(set(c) | (set(h) if cov else set()))
                if not idxs:
                    continue
                pos = doc.find(rf.uid)
                if pos is None or pos < 0:
                    continue
                ref = doc.pages[pos]
                lk = set(doc.locked_of(ref.src, ref.index) or ())
                idxs = [i for i in idxs if i not in lk]
                if idxs:
                    total += self._busy(lambda prog, ref=ref, idxs=idxs: doc.delete_objects(ref, idxs, prog),
                                        "Objekte werden entfernt …") or 0
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Entfernen fehlgeschlagen:\n{e}")
        if total and len(doc._undo) > n_undo + 1:
            doc.squash_undo(n_undo)
        if not total:
            self._pages_before = None
            return
        for c in (self.canvas, self.canvas2):
            c.clear_obj_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        self.statusBar().showMessage(f"{total} Objekt(e) entfernt – Strg+Z holt sie zurück", 10000)

    def grow_pages(self, refs=None):
        """Seite auf alle Objekte erweitern (205): neue Seite = MediaBox ∪ Hüllrechteck aller sichtbaren Objekte
        (TrimBox = MediaBox = neues Format, nicht skaliert, nichts abgeschnitten); ein Rückgängig-Schritt."""
        if not self.doc:
            return
        from . import fitpage, objsel
        doc = self.doc
        if refs is None or refs is False:
            refs = self._selected_refs() or ([doc.pages[self.active.current()]] if doc.pages else [])
        rects = {}
        for rf in refs:
            src = doc.sources[rf.src]
            try:
                with pikepdf.open(src.path) as pdf:
                    v = [float(x) for x in pdf.pages[rf.index].mediabox]
                mb = (min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3]))
                po = objsel.page_objects(src.path, rf.index, raw=True)
            except Exception:
                continue
            bs = [o.geom.bounds for o in po.objs if o.visible and o.geom is not None and not o.geom.is_empty]
            if not bs:
                continue
            u = (min([mb[0]] + [b[0] for b in bs]), min([mb[1]] + [b[1] for b in bs]),
                 max([mb[2]] + [b[2] for b in bs]), max([mb[3]] + [b[3] for b in bs]))
            if all(abs(a - b) < 0.5 for a, b in zip(u, mb)):
                continue                                    # nichts außerhalb der Seite
            rects[rf.uid] = u
        refs = [rf for rf in refs if rf.uid in rects]
        if not refs:
            self.statusBar().showMessage("Seite erweitern: auf den markierten Seiten liegt nichts außerhalb der Seite", 6000)
            return
        params = fitpage.FitParams(False, False, "none", 100.0, (0, 0, 0, 0), False, rects[refs[0].uid])
        self._pages_before = list(doc.pages)
        try:
            plans = self._busy(lambda prog: doc.fit_pages(refs, params, prog, rects=rects), "Seite wird erweitert …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Seite erweitern nicht möglich:\n{e}")
            return
        self._reset_renders()
        self._after_change(select_uids=[rf.uid for rf in refs], follow=False)
        sz = sorted({f"{p['size_mm'][0]:.1f} × {p['size_mm'][1]:.1f} mm".replace(".", ",") for _r, p in plans})
        self.statusBar().showMessage(f"{len(plans)} Seite(n) auf alle Objekte erweitert: " + ", ".join(sz[:3])
                                     + " – alles geht jetzt mit in Speichern und Übergaben; Strg+Z nimmt es zurück", 10000)

    def _crop_page_to(self, it, rect, prefix=""):
        """Seite auf das Rechteck rect (PDF-Koordinaten, z. B. sichtbarer Rahmen eines Bildes) beschneiden – Punkt 130b,
        wie „Beschneiden“ ohne Dialog (Objekte außerhalb entfernt, angeschnittene abgeschnitten). True bei Erfolg."""
        from . import fitpage
        if not self.doc or rect is None:
            return False
        ref = it.ref
        try:
            with pikepdf.open(self.doc.sources[ref.src].path) as _p:
                mb = [float(v) for v in _p.pages[ref.index].mediabox]
            mx0, my0, mx1, my1 = (min(mb[0], mb[2]), min(mb[1], mb[3]), max(mb[0], mb[2]), max(mb[1], mb[3]))
        except Exception:
            mx0 = my0 = -1e9
            mx1 = my1 = 1e9
        x0, y0, x1, y1 = (max(rect[0], mx0), max(rect[1], my0), min(rect[2], mx1), min(rect[3], my1))
        if x1 - x0 < 0.5 or y1 - y0 < 0.5:
            self.statusBar().showMessage(prefix + "Bildausschnitt liegt außerhalb der Seite", 8000)
            return False
        r = (x0, y0, x1, y1)
        params = fitpage.FitParams(False, True, "none", 100.0, (0, 0, 0, 0), True, r)
        self._pages_before = list(self.doc.pages)
        try:
            plans = self._busy(lambda prog: self.doc.fit_pages([ref], params, prog, rects={ref.uid: r}),
                               "Seite wird auf den Bildausschnitt zugeschnitten …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Zuschneiden nicht möglich:\n{e}")
            return False
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False)
        if plans:
            p = plans[0][1]
            msg = prefix + "Seite auf den Bildausschnitt zugeschnitten: " + \
                f"{p['size_mm'][0]:.1f} × {p['size_mm'][1]:.1f} mm".replace(".", ",")
            nd = len(p.get("delete") or ())
            if nd:
                msg += f" · {nd} Objekt(e) außerhalb entfernt"
            self.statusBar().showMessage(msg + " – Strg+Z macht es rückgängig", 12000)
        return True

    def _on_obj_selection(self, cv):
        sel = cv.obj_selection()
        if sel is None and self._copy_on():
            QTimer.singleShot(400, self._copy_off_check)
        self.st_sel.setText("")
        self._fit_color_status()
        self._xf_sync(cv)
        if sel is None:
            self.statusBar().showMessage("Keine Objekte ausgewählt", 3000)
            return
        from . import objsel
        it, po, idxs = sel
        msg = f"{len(idxs)} Objekt(e) ausgewählt: {objsel.describe(po, idxs)}" + self._obj_group_text(cv)
        done = self.doc.sel_assigned(it.ref.src, it.ref.index, idxs) if self.doc else []
        if done:
            msg += " · zugewiesen: " + ", ".join(self._sel_use_text(u, name, off) + f" ({n})"
                                                 for u, name, off, n in done)
        try:
            rr = objsel.replace_rules(self.doc, it.ref.src)      # Ersatzfarben aus „Farben ersetzen“ (226)
        except Exception:
            rr = None
        try:
            sty = objsel.style_info(po, idxs, rules=rr)       # Farbe/Kontur, Überdrucken, Deckkraft (147)
        except Exception:
            sty = ""
        if sty:
            msg += " · " + sty
        if po.note:
            msg += " · " + po.note
        imgs = [po.objs[b] for b in sorted({objsel.base_index(i) for i in idxs}) if po.objs[b].kind == "image"]
        if len(imgs) == 1:                     # Bildinfos nur bei genau einem markierten Bild (Punkt 110)
            t = self._image_status(it.ref, imgs[0])
            if t:
                msg += " · " + t
        low = self._low_res(po, idxs)
        if low:
            msg += f" · ⚠ Bild mit {low:.0f} ppi – Rechtsklick › „Bild hochrechnen …“"
        try:
            sty_h = objsel.style_info(po, idxs, html=True, rules=rr) if sty else ""
        except Exception:
            sty_h = ""
        if sty_h:                                 # mit Farbfeldern: als Text-Feld statt Meldung (bleibt stehen)
            import html as _h
            self.statusBar().clearMessage()
            self.st_sel.setText(_h.escape(msg).replace(_h.escape(" · " + sty), " · " + sty_h, 1))
            self._fit_color_status()
            self.st_sel.setToolTip(msg)
            return
        self.statusBar().showMessage(msg, 15000)

    def _on_text_selected(self, cv):
        """Textmodus: Schrift und Größe des markierten Texts in der Statuszeile (234)."""
        if not cv.text_mode:
            return
        if not cv.has_text_selection():
            self.statusBar().clearMessage()
            return
        try:
            fs = cv.selected_fonts()
        except Exception:
            fs = []
        s = cv._sel
        nw = abs(s["b"] - s["a"]) + 1
        def num(v):
            return f"{v:g}".replace(".", ",")
        if fs:
            parts = [f"{f} {num(z)} pt" for f, z, _n in fs[:3]]
            t = ", ".join(parts) + (f" (+{len(fs) - 3})" if len(fs) > 3 else "")
        else:
            t = "Schrift nicht ermittelt"
        self.statusBar().showMessage(f"Text: {nw} Wort/Wörter markiert · {t} · Strg+C kopiert", 0)

    def _image_status(self, ref, o):
        """„Bild: 2400 × 1600 px, CMYK (ISO Coated v2), 8 Bit, JPEG, freigestellt · effektiv 152 × 150 ppi ·
        401 × 271 mm“ (seit 1.9.6). Beschnittene Bilder (seit 1.9.7, Punkt 113): sichtbarer Ausschnitt in Pixeln und mm,
        dazu die Werte des ganzen Bildes."""
        import math
        from . import upscale
        inf = getattr(o, "imginfo", None)
        if not inf:
            return ""
        t = "Bild: " + inf["text"]
        if o.ctm and o.px:
            try:
                px, py = upscale.effective_ppi(o.ctm, *o.px)
                a, b, c, d = [float(v) for v in o.ctm[:4]]
                wmm, hmm = math.hypot(a, b) / 72 * 25.4, math.hypot(c, d) / 72 * 25.4
                vis = self._visible_part(o)
                if vis is not None:
                    u0, v0, u1, v1, rect = vis
                    W, H = o.px
                    vw, vh = max(1, int(round((u1 - u0) * W))), max(1, int(round((v1 - v0) * H)))
                    t = (f"Bild: sichtbar {vw} × {vh} px (von {W} × {H}), "
                         + inf["text"].split(", ", 1)[1] if ", " in inf["text"] else t)
                    t += f" · effektiv {px:.0f} × {py:.0f} ppi · sichtbar {(u1 - u0) * wmm:.0f} × {(v1 - v0) * hmm:.0f} mm" \
                         + ("" if rect else " (Hüllrechteck, Ausschnitt nicht rechteckig)") \
                         + f" (ganzes Bild {wmm:.0f} × {hmm:.0f} mm)"
                else:
                    t += f" · effektiv {px:.0f} × {py:.0f} ppi · {wmm:.0f} × {hmm:.0f} mm"
            except Exception:
                pass
        adj = self.doc.img_adjust.get((ref.src, ref.index, o.idx)) if self.doc else None
        if adj:
            from . import imgedit
            t += " · bearbeitet (" + imgedit.describe_vals(adj[0]) + ")"
        return t

    @staticmethod
    def _visible_part(o):
        """Sichtbarer Teil eines beschnittenen Bildes in Bildkoordinaten (0–1, v = 0 oben): (u0, v0, u1, v1,
        rechteckig?) oder None (nicht beschnitten)."""
        from shapely import affinity
        from . import objsel
        g = o.geom
        if g is None or g.is_empty:
            return None
        full = objsel._quad(o.ctm)
        if full.is_empty or g.area >= full.area * 0.995:
            return None
        inv = objsel._inv(o.ctm)
        if inv is None:
            return None
        gu = affinity.affine_transform(g, [inv[0], inv[2], inv[1], inv[3], inv[4], inv[5]])
        x0, y0, x1, y1 = gu.bounds
        x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)
        if x1 <= x0 or y1 <= y0:
            return None
        rect = gu.area >= (x1 - x0) * (y1 - y0) * 0.99
        return x0, 1.0 - y1, x1, 1.0 - y0, rect

    def _low_res(self, po, idxs):
        """Kleinste effektive Auflösung der markierten Bilder, wenn sie unter der Mindestauflösung liegt (sonst 0)."""
        from . import objsel, upscale
        lim = float(getattr(self.settings, "low_ppi", 100.0) or 0.0)
        if lim <= 0:
            return 0
        worst = 0.0
        for i in {objsel.base_index(i) for i in idxs}:
            o = po.objs[i]
            if o.kind != "image" or not o.px or not o.ctm:
                continue
            try:
                p = min(upscale.effective_ppi(o.ctm, *o.px))
            except Exception:
                continue
            if 0 < p < lim and (not worst or p < worst):
                worst = p
        return worst

    def _upscale_sel(self, cv):
        """Markierte Bilder hochrechnen (Punkt 101, seit 1.9.0): Dialog, dann neue Fassung der Seite mit ersetzten
        Bildern (gleiche Lage und Größe), ein Rückgängig-Schritt."""
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel, upscale
        from .upscaledlg import UpscaleDialog
        it, po, idxs = sel
        ref = it.ref
        imgs = sorted({objsel.base_index(i) for i in idxs if po.objs[objsel.base_index(i)].kind == "image"})
        if not imgs:
            self.statusBar().showMessage("Keine Bilder markiert", 5000)
            return
        psrc, prep, _note = objsel.prepared_page(self.doc.sources[ref.src].path, ref.index)
        try:
            res = prep.pages[0].obj.get("/Resources")
            xod = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
            items, inline = [], 0
            for i in imgs:
                o = po.objs[i]
                x = xod.get(o.xname) if (o.xname and isinstance(xod, pikepdf.Dictionary)) else None
                if x is None or not o.ctm:
                    inline += 1
                    continue
                try:
                    upscale.normalize(x)                # indiziert/Maske → einfaches Bild (197)
                except Exception:
                    pass
                inf = upscale.Info(x)
                vis = self._visible_part(o)
                # nur den sichtbaren Ausschnitt (130a) – nicht, wenn dasselbe Bild mehrfach auf der Seite steht
                uses = sum(1 for p_ in po.objs if p_.kind == "image" and p_.xname == o.xname)
                box = upscale.crop_box(vis, inf.w, inf.h) if (vis and inf.ok and uses == 1) else None
                items.append(dict(idx=i, info=inf, ppi=upscale.effective_ppi(o.ctm, inf.w, inf.h), x=x, vis=vis,
                                  box=box, geom=o.geom))
            if not items:
                self.statusBar().showMessage("Inline-Bilder lassen sich nicht hochrechnen", 6000)
                return
            exe = upscale.find_esrgan(getattr(self.settings, "esrgan_exe", ""))
            tile = int(getattr(self.settings, "up_tile", 0) or 0)

            def preview(e, f, opts):
                t = int(getattr(self.settings, "up_tile", 0) or 0)     # gemerkte Kachel gilt sofort
                upscale.LAST_TILE = None
                r = upscale.preview_crop(e["x"], f, tile=t, **opts)
                self._remember_tile(t)
                return r
            dlg = UpscaleDialog(items, self.settings, exe, preview, self, thumb=lambda e: upscale.thumbnail(
                e["x"], box=tuple(e["vis"][:4]) if e.get("vis") else None))
            if dlg.exec() != QDialog.Accepted:
                return
            dlg.store(self.settings)
            self.settings.save()
            opts = dlg.options()
            jpeg = dlg.jpeg_mode()
            sizes, crops = {}, {}
            for e in items:
                ts = dlg.target_for(e)
                if ts:
                    sizes[e["idx"]] = ts
                    if dlg.crop_for(e):
                        crops[e["idx"]] = dlg.crop_for(e)
            page_rect = None
            if dlg.page_to_crop():
                ev = [e for e in items if e.get("vis")]
                if ev and ev[0]["geom"] is not None:
                    page_rect = ev[0]["geom"].bounds
        finally:
            for p in (prep, psrc):
                try:
                    p.close()
                except Exception:
                    pass
        if not sizes:
            if page_rect:
                self._crop_page_to(it, page_rect)
            return
        pd = QProgressDialog("Bilder werden hochgerechnet …", "Abbrechen", 0, 1000, self)
        pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(0)
        pd.setWindowTitle("Bild hochrechnen")

        def cancel():
            QApplication.processEvents()
            return pd.wasCanceled()

        def fn(x, oi, n, total, pdf=None):
            def prog(f, text):
                pd.setLabelText(f"Bild {n + 1} von {total} – {text}")
                pd.setValue(int(1000 * (n + max(0.0, min(1.0, f))) / max(1, total)))
                QApplication.processEvents()
            nw, nh = sizes[oi]
            t = int(getattr(self.settings, "up_tile", 0) or 0)
            upscale.LAST_TILE = None
            from . import imgedit
            origin = imgedit.origin_of(x) or (self.doc.sources[ref.src].path, ref.index, imgedit.image_key(x))
            box = crops.get(oi)
            if box and pdf is not None and str(x.get("/Subtype", "")) == "/Image":
                w0, h0 = int(x.get("/Width")), int(x.get("/Height"))
                c = imgedit.compose_crop(origin, w0, h0, box)
                origin = tuple(origin[:3]) + (c,)
                x = upscale.crop_to_form(pdf, x, box)        # nur der sichtbare Ausschnitt (130a)
            else:
                box = None
            note = upscale.process_xobject(x, nw, nh, tile=t, jpeg_mode=jpeg, progress=prog, cancel=cancel,
                                           label=f"{nw} × {nh} px", crop=box, **opts)
            imgedit.set_origin(x, *origin)     # für „Struktur des Originals“ bei der Körnung (Punkt 115)
            if box:
                note = (note + " · " if note else "") + "nur sichtbarer Ausschnitt"
            self._remember_tile(t)        # verkleinerte Kachel gilt gleich für die nächsten Bilder
            prog(1.0, "fertig")
            return note
        self._pages_before = list(self.doc.pages)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done, skipped, notes = self.doc.upscale_images(ref, sorted(sizes), fn)
        except upscale.Cancelled:
            self._pages_before = None
            self.statusBar().showMessage("Hochrechnen abgebrochen – nichts geändert", 6000)
            return
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Bild hochrechnen fehlgeschlagen:\n{e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
            pd.close()
            self._remember_tile(int(getattr(self.settings, "up_tile", 0) or 0))
        skip_txt = ", ".join(f"{v} übersprungen ({k})" for k, v in skipped.items())
        if not done:
            self._pages_before = None
            if skipped:
                QMessageBox.warning(self, APP_NAME, "Kein Bild hochgerechnet:\n"
                                    + "\n".join(f"• {k}" + (f" ({v}×)" if v > 1 else "") for k, v in skipped.items()))
            else:
                self.statusBar().showMessage("Kein Bild hochgerechnet", 10000)
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        meth = "KI (Real-ESRGAN)" if opts["method"] == upscale.AI else "klassisch"
        extra = sorted(set(notes))
        msg = (f"{done} Bild(er) auf {dlg.target_ppi():.0f} ppi hochgerechnet ({meth})"
               + (" · " + ", ".join(extra) if extra else "") + (f" · {skip_txt}" if skip_txt else ""))
        if page_rect:
            it2 = next((i_ for i_ in cv.items if i_.ref.uid == ref.uid), None)
            if it2 is not None and self._crop_page_to(it2, page_rect, msg + " · "):
                return
        self.statusBar().showMessage(msg + " – Strg+Z nimmt es zurück", 12000)

    def _vectorize_sel(self, cv):
        """Bild vektorisieren (Punkt 148, Stufe 1, seit 1.11.0): VTracer zeichnet die markierten Bilder nach; jedes
        Bild wird durch seine Flächen ersetzt (gleiche Lage, Farben im Farbraum des Bildes), die Flächen eines Bildes
        sind gruppiert – ein Rückgängig-Schritt."""
        r = self._sel_images(cv)
        if r is None:
            return
        from . import vectorize
        from .vectorizedlg import VectorizeDialog
        ok, why = vectorize.available()
        if not ok:
            QMessageBox.warning(self, APP_NAME, f"Bild vektorisieren nicht möglich: {why}.\n"
                                "Der Build muss das Paket „vtracer“ enthalten (requirements.txt).")
            return
        it, po, imgs = r
        ref = it.ref
        items, opened = self._open_images(ref, po, imgs)
        prof_path, _desc = find_cmyk_profile(self.settings.cmyk_profile)
        try:
            if not items:
                self.statusBar().showMessage("Inline-Bilder lassen sich nicht vektorisieren", 6000)
                return
            entries = []
            for n, e in enumerate(items):
                o = po.objs[e["idx"]]
                px = f"{o.px[0]} × {o.px[1]} px" if o.px else ""
                # nur sichtbarer Ausschnitt (229) – nicht, wenn dasselbe Bild mehrfach auf der Seite steht
                uses = sum(1 for p_ in po.objs if p_.kind == "image" and p_.xname == o.xname)
                vis = e.get("vis") if uses == 1 else None
                entries.append(dict(idx=e["idx"], label=f"Bild {n + 1}" + (f" ({px})" if px else ""), vis=vis,
                                    load=lambda vis_on=True, x=e["x"], v=vis:
                                    vectorize.Source(x, prof_path).cropped(v if vis_on else None)))
            dlg = VectorizeDialog(entries, self.settings, self)
            if dlg.exec() != QDialog.Accepted:
                return
            dlg.store(self.settings)
            self.settings.save()
            opts = dlg.options()
            jobs, skipped = {}, {}
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                for e in entries:
                    try:
                        res = dlg.result_for(e, opts)
                        if not res.shapes:
                            raise ValueError("keine Flächen (alles Hintergrund bzw. transparent)")
                        jobs[e["idx"]] = (res, dlg.source(e), opts["keep_image"])
                    except Exception as ex:
                        k = str(ex) or type(ex).__name__
                        skipped[k] = skipped.get(k, 0) + 1
            finally:
                QApplication.restoreOverrideCursor()
        finally:
            self._close_all(opened)
        if not jobs:
            QMessageBox.warning(self, APP_NAME, "Kein Bild vektorisiert:\n"
                                + "\n".join(f"• {k}" + (f" ({v}×)" if v > 1 else "") for k, v in skipped.items()))
            return
        self._pages_before = list(self.doc.pages)
        try:
            nref, new = self._busy(lambda prog: self.doc.vectorize_images(ref, jobs, prog), "Bild wird vektorisiert …")
        except Exception as ex:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Bild vektorisieren fehlgeschlagen:\n{ex}")
            return
        if nref is None:
            self._pages_before = None
            self.statusBar().showMessage("Nichts vektorisiert", 8000)
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        nit = cv._item_by_uid(ref.uid)
        if nit is not None and new:
            try:
                cv.set_obj_selection(nit, set(new))
            except Exception:
                pass
        self._update_actions()
        nshape = sum(len(j[0].shapes) for j in jobs.values())
        ncol = sum(j[0].used_colors() for j in jobs.values())
        sk = self._skip_text(skipped)
        self.statusBar().showMessage(
            f"{len(jobs)} Bild(er) vektorisiert: {nshape} Flächen in {ncol} Farben, gruppiert"
            + (" · Bild darunter behalten" if opts["keep_image"] else "")
            + (f" · {sk}" if sk else "") + " · Text auf dieser Seite ist jetzt in Kurven – Strg+Z nimmt es zurück",
            15000)

    # ---- Bildbearbeitung (seit 1.9.6, Punkte 104–107) ------------------------------------------------------------
    def _sel_images(self, cv):
        """(PageItem, PageObjects, Bild-Objektnummern) der Objektauswahl oder None (mit Hinweis)."""
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return None
        from . import objsel
        it, po, idxs = sel
        imgs = sorted({objsel.base_index(i) for i in idxs if po.objs[objsel.base_index(i)].kind == "image"})
        if not imgs:
            self.statusBar().showMessage("Keine Bilder markiert", 5000)
            return None
        return it, po, imgs

    def _open_images(self, ref, po, imgs):
        """Bilder der aufbereiteten Seite (nur lesen): ([dict(idx, x, info, info_text, ctm, geom)], offene PDFs)."""
        from . import objsel, imgedit
        psrc, prep, _n = objsel.prepared_page(self.doc.sources[ref.src].path, ref.index)
        res = prep.pages[0].obj.get("/Resources")
        xod = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
        items = []
        for i in imgs:
            o = po.objs[i]
            x = xod.get(o.xname) if (o.xname and isinstance(xod, pikepdf.Dictionary)) else None
            if x is None or not o.ctm:
                continue
            inf = imgedit.info_of(x)
            try:
                vis = self._visible_part(o)
            except Exception:
                vis = None
            items.append(dict(idx=i, x=x, info=inf, info_text=inf.text() if inf.ok else inf.reason, ctm=o.ctm,
                              geom=o.geom, vis=vis))
        return items, (prep, psrc)

    @staticmethod
    def _close_all(pdfs):
        for p in pdfs:
            try:
                p.close()
            except Exception:
                pass

    def _deselect_objects(self):
        """Objekt- und Konturauswahl in beiden Ansichten aufheben (Klick in die Miniaturleiste, 139)."""
        for cv in (getattr(self, "canvas", None), getattr(self, "canvas2", None)):
            if cv is None:
                continue
            try:
                if cv.obj_selection() is not None:
                    cv.clear_obj_selection()
                cv.clear_cut_selection()
            except Exception:
                pass

    def _skip_text(self, skipped):
        return ", ".join(f"{v} übersprungen ({k})" for k, v in skipped.items())

    def _adjust_sel(self, cv):
        """Farbe anpassen (Punkt 105, Tonwertkorrektur/Gradation/Pipetten Punkt 112): gerechnet vom Bild vor der ersten
        Anpassung."""
        r = self._sel_images(cv)
        if r is None:
            return
        from . import imgedit, upscale
        from .imgeditdlg import AdjustDialog
        it, po, imgs = r
        ref = it.ref
        items, opened = self._open_images(ref, po, imgs)
        cache = imgedit.BaseCache()
        prof_path, prof_desc = find_cmyk_profile(self.settings.cmyk_profile)
        try:
            usable = [e for e in items if e["info"].ok]
            if not usable:
                QMessageBox.information(self, APP_NAME, "Bild bearbeiten ist für diese Bilder nicht möglich:\n"
                                        + "\n".join(f"• {e['info'].reason}" for e in items) if items
                                        else "Inline-Bilder lassen sich nicht bearbeiten.")
                return
            rec0 = self.doc.img_adjust.get((ref.src, ref.index, usable[0]["idx"]))
            # 347: Ansichten aufrecht wie auf der Seite (Platzierung und Seitendrehung); gerechnet und gespeichert
            # wird weiter in der Lage des Bildes, Striche werden beim Öffnen/Übernehmen umgerechnet
            prot = (self.doc.sources[ref.src].rotations[ref.index] + ref.rot) % 360
            for e in usable:
                e["ori"] = imgedit.orient_of(e["ctm"], prot)

            def prep(e):
                if "small" not in e:
                    rec = self.doc.img_adjust.get((ref.src, ref.index, e["idx"]))
                    src = cache.image(rec[1]) if rec else None
                    src = src if src is not None else e["x"]
                    inf = imgedit.info_of(src)
                    arr = upscale.read_pixels(src, inf)
                    v = e.get("vis")
                    ori = e.get("ori")
                    e["udims"] = imgedit.orient_dims(inf.w, inf.h, ori)
                    if v:                       # beschnittenes Bild: nur den sichtbaren Ausschnitt zeigen (130c)
                        import math as _m
                        H_, W_ = arr.shape[:2]
                        bx = (max(0, int(_m.floor(v[0] * W_))), max(0, int(_m.floor(v[1] * H_))),
                              min(W_, int(_m.ceil(v[2] * W_))), min(H_, int(_m.ceil(v[3] * H_))))
                        if bx[2] - bx[0] >= 2 and bx[3] - bx[1] >= 2:
                            e["vbox_s"] = bx
                            e["vbox"] = imgedit.orient_box(bx, inf.w, inf.h, ori)
                            arr = arr[bx[1]:bx[3], bx[0]:bx[2]]
                    arr = imgedit.orient(arr, ori)
                    e["small"] = imgedit.small(arr, 420)
                    e["mid"] = imgedit.small(arr, 1260)       # Lupe (132)
                    e["sinfo"] = inf
                    e["inv"] = imgedit._decode_inverted(src, arr.shape[2])
                    e["prof"] = (imgedit.embedded_icc(src) or prof_path) if inf.family == "cmyk" else None
                    e["before"] = imgedit.to_rgb8(e["small"], inf, e["inv"], e["prof"])
                    e["ppi"] = min(p for p in upscale.effective_ppi(e["ctm"], inf.w, inf.h) if p > 0) \
                        if any(p > 0 for p in upscale.effective_ppi(e["ctm"], inf.w, inf.h)) else 0.0
                    org = imgedit.origin_of(src)
                    e["origin"] = org if (org and cache.image(org) is not None) else None
                    e["src"] = src
                    e["rec"] = ((imgedit.orient_vals(rec[0], ori),) + tuple(rec[1:])) if rec else rec
                    # 266: aktuelle Freistellung (SMask des Bildes auf der Seite) für die Vorschau
                    try:
                        al = imgedit.alpha_of(e["x"])
                    except Exception:
                        al = None
                    if al is not None:
                        if al.shape[:2] != (inf.h, inf.w):
                            from PIL import Image as _I
                            al = __import__("numpy").asarray(_I.fromarray(al).resize((inf.w, inf.h), _I.BILINEAR),
                                                             dtype="float32")
                        bx = e.get("vbox_s")
                        if bx:
                            al = al[bx[1]:bx[3], bx[0]:bx[2]]
                        al = imgedit.orient(al, ori)
                    e["alpha"] = al
                    if al is not None:
                        e["before"] = _with_alpha(e["before"], al)
                return e

            def full(e):
                """Bild in voller Auflösung (für die Körnung in Druckgröße), einmal je Bild."""
                e = prep(e)
                if "full" not in e:
                    e["full"] = imgedit.orient(upscale.read_pixels(e["src"], e["sinfo"]), e.get("ori"))
                    e["oy"] = imgedit.origin_light((1, 1, 1, 100, True, 1, (), e["origin"]), cache, prof_path) \
                        if e["origin"] else None
                    if e["oy"] is not None and hasattr(e["oy"], "shape"):
                        e["oy"] = imgedit.orient(e["oy"], e.get("ori"))
                return e

            def view_of(e):
                """Lage der Vorschau im ganzen Bild für die Retusche (137): (W, H, vx, vy, vw, vh)."""
                W_, H_ = e["udims"]
                b = e.get("vbox") or (0, 0, W_, H_)
                return (W_, H_, b[0], b[1], b[2] - b[0], b[3] - b[1])

            def preview(e, vals):
                e = prep(e)
                if imgedit.is_neutral(vals):
                    return e["before"], e["before"], "unverändert (Original)"
                out, note = imgedit.adjust_array(e["small"], e["sinfo"], vals, e["inv"], e["prof"], grain=False,
                                                 view=view_of(e))
                al = imgedit.erased_alpha(e.get("alpha"), imgedit.norm_vals(vals)[5], out.shape, view_of(e))
                return e["before"], _with_alpha(imgedit.to_rgb8(out, e["sinfo"], e["inv"], e["prof"]), al), note

            def hi(e, vals):
                """Lupenbild (132): vorher/nachher in höherer Auflösung (ohne Körnung)."""
                e = prep(e)
                if "mid_before" not in e:
                    e["mid_before"] = _with_alpha(imgedit.to_rgb8(e["mid"], e["sinfo"], e["inv"], e["prof"]),
                                                  e.get("alpha"))
                if imgedit.is_neutral(vals):
                    return e["mid_before"], e["mid_before"]
                out, _n = imgedit.adjust_array(e["mid"], e["sinfo"], vals, e["inv"], e["prof"], grain=False,
                                               view=view_of(e))
                al = imgedit.erased_alpha(e.get("alpha"), imgedit.norm_vals(vals)[5], out.shape, view_of(e))
                return e["mid_before"], _with_alpha(imgedit.to_rgb8(out, e["sinfo"], e["inv"], e["prof"]), al)

            def crop(e, vals, box, grain=True):
                """Ausschnitt box = (x0, y0, w, h) in voller Auflösung: (vorher RGB, nachher RGB)."""
                e = full(e)
                x0, y0, w, h = box
                a = e["full"][y0:y0 + h, x0:x0 + w]
                inf = e["sinfo"]
                rt = imgedit.norm_vals(vals)[5]
                ra = a
                if rt:                          # Retusche auf dem ganzen Bild (Quellen außerhalb des Ausschnitts)
                    if e.get("rfull", (None,))[0] != rt:
                        e["rfull"] = (rt, imgedit.apply_retouch(e["full"], rt))
                    ra = e["rfull"][1][y0:y0 + h, x0:x0 + w]
                UW, UH = e["udims"]
                out, _n = imgedit.adjust_array(ra, inf, vals, e["inv"], e["prof"], origin_y=e["oy"],
                                               region=(UW, UH, x0, y0), grain=grain, retouch=False)
                al = None
                if e.get("alpha") is not None:         # 266: Freistellung auch in der Druckgrößen-Ansicht
                    if "alpha_full" not in e:
                        try:
                            e["alpha_full"] = imgedit.orient(imgedit.alpha_of(e["x"]), e.get("ori"))
                        except Exception:
                            e["alpha_full"] = None
                    af = e["alpha_full"]
                    if af is not None and af.shape[:2] == (UH, UW):
                        al = af[y0:y0 + h, x0:x0 + w]
                al2 = imgedit.erased_alpha(al, rt, out.shape, (UW, UH, x0, y0, w, h)) if rt else al
                return (_with_alpha(imgedit.to_rgb8(a, inf, e["inv"], e["prof"]), al),
                        _with_alpha(imgedit.to_rgb8(out, inf, e["inv"], e["prof"]), al2))

            def mask(e, g):
                """Wirkungsbereich der Körnung in Vorschaugröße (0–1) – Glätte-Maske aus voller Auflösung."""
                import numpy as np
                e = full(e)
                key = ("mask", bool(g[4]))
                if key not in e:
                    if g[4]:
                        y = imgedit.grain_light(imgedit.unit_values(e["full"], e["inv"]), e["sinfo"])
                        m = imgedit.smooth_mask(y * 255.0)
                        if e.get("vbox"):
                            bx = e["vbox"]
                            m = np.ascontiguousarray(m[bx[1]:bx[3], bx[0]:bx[2]])
                        sh, sw = e["small"].shape[:2]
                        from PIL import Image
                        e[key] = np.asarray(Image.fromarray(m.astype(np.float32), "F").resize((sw, sh), Image.BOX),
                                            dtype=np.float32)
                    else:
                        e[key] = np.ones(e["small"].shape[:2], np.float32)
                return e[key]
            dlg = AdjustDialog(usable, imgedit.orient_vals(rec0[0], usable[0]["ori"]) if rec0 else (0, 0, 0), preview,
                               has_cmyk=any(e["info"].family == "cmyk" for e in usable),
                               profile_text=(prof_desc or "") if prof_path else "kein CMYK-Profil gefunden – Näherung",
                               parent=self, prep=prep, crop=crop, mask=mask, settings=self.settings, hi=hi)
            ok = dlg.exec() == QDialog.Accepted
            per = {e["idx"]: imgedit.orient_vals(dlg.values_for(k), e["ori"], inverse=True)
                   for k, e in enumerate(usable)}
            vals = per[usable[0]["idx"]]
            idx = [e["idx"] for e in usable]
            dlg.store(self.settings)
            self.settings.save()
        finally:
            cache.close()
            self._close_all(opened)
        if not ok:
            return
        self._pages_before = list(self.doc.pages)
        try:
            done, skipped, notes = self._busy(
                lambda prog: self.doc.adjust_images(ref, per, prof_path or None, prog),
                "Bild wird bearbeitet …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Bild bearbeiten fehlgeschlagen:\n{e}")
            return
        if not done:
            self._pages_before = None
            self.statusBar().showMessage("Kein Bild geändert" + (f" – {self._skip_text(skipped)}" if skipped else ""),
                                         10000)
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        what = "auf das Original zurückgesetzt" if all(imgedit.is_neutral(v) for v in per.values()) else \
            f"bearbeitet ({imgedit.describe_vals(vals)})"
        extra = sorted(set(n for n in notes if n))
        sk = self._skip_text(skipped)
        self.statusBar().showMessage(f"{done} Bild(er) {what}" + (" · " + ", ".join(extra) if extra else "")
                                     + (f" · {sk}" if sk else "") + " – nachregeln mit „Bild bearbeiten …“, Strg+Z "
                                     "nimmt es zurück", 12000)

    def _cutout_sel(self, cv, contour=None):
        """Freistellen (Punkte 106/107): Transparenzmaske aus einfarbigem Hintergrund oder mit rembg (KI); seit 1.9.7 mit
        Bereich (Rechteck/Lasso) und Pinsel „behalten“/„entfernen“ (Punkt 114); seit 1.9.10 Klickpunkte mit SAM (121),
        Modell je Bereich (122), Kante verschieben/weich und Farbsaum entfernen (123)."""
        r = self._sel_images(cv)
        if r is None:
            return
        from . import imgedit, upscale
        from .imgeditdlg import CutoutDialog
        it, po, imgs = r
        ref = it.ref
        items, opened = self._open_images(ref, po, imgs)
        prof_path, _d = find_cmyk_profile(self.settings.cmyk_profile)
        exe = imgedit.find_rembg(getattr(self.settings, "rembg_exe", ""))
        xcache = {}         # Klickpunkte/Modell-Bereiche: (Bild, Art, Modell, Punkte) → Maske in KI-Größe (1024 px)
        import numpy as np
        cboxes = {}         # Bild → sichtbarer Ausschnitt (0–1, aufgerichtet), gerechnet wird nur darin (133)

        def crop_px(cb, arr):
            """Pixelrechteck (x0, y0, x1, y1) des sichtbaren Ausschnitts im aufgerichteten Bild oder None."""
            if not cb:
                return None
            import math as _m
            H_, W_ = arr.shape[:2]
            bx = (max(0, int(_m.floor(cb[0] * W_))), max(0, int(_m.floor(cb[1] * H_))),
                  min(W_, int(_m.ceil(cb[2] * W_))), min(H_, int(_m.ceil(cb[3] * H_))))
            if bx[2] - bx[0] < 8 or bx[3] - bx[1] < 8 or (bx[2] - bx[0]) * (bx[3] - bx[1]) >= 0.99 * W_ * H_:
                return None
            return bx

        def extra_fn(oi, get_rgb, progress=None, cancel=None):
            """Maske eines Klickpunkts bzw. Modell-Bereichs (gerechnet auf dem Bild mit 1024 px, gemerkt) in w × h."""
            import numpy as np

            def ex(st, w, h):
                key = (oi, st[0], st[1] if st[0] == imgedit.MODEL else "", tuple(st[3]))
                mm = xcache.get(key)
                if mm is None:
                    if not exe:
                        return None
                    rgb = get_rgb()
                    if st[0] in imgedit.SAM_MODES:
                        mm = imgedit.sam_mask(exe, rgb, st[3][0][0], st[3][0][1], progress, cancel)
                    else:
                        mm = imgedit.model_area_mask(exe, rgb, st[1], st[3], progress, cancel)
                    xcache[key] = mm
                return imgedit.resize_mask(mm, w, h).astype(np.float32) / 255.0
            return ex

        def busy_progress():
            """Fortschritt für Klickpunkte/Modell-Bereiche in der Vorschau (erster SAM-Lauf lädt das Modell)."""
            box = []

            def prog(text):
                if not box:
                    d = QProgressDialog(text, None, 0, 0, QApplication.activeWindow() or self)
                    d.setWindowTitle("Bild freistellen")
                    d.setWindowModality(Qt.WindowModal)
                    d.setMinimumDuration(0)
                    d.setCancelButton(None)
                    box.append(d)
                box[0].setLabelText(text)
                QApplication.processEvents()

            def close():
                for d in box:
                    d.close()
            return prog, close

        try:
            usable = [e for e in items if e["info"].ok]
            if not usable:
                QMessageBox.information(self, APP_NAME, "Freistellen ist für diese Bilder nicht möglich:\n"
                                        + "\n".join(f"• {e['info'].reason}" for e in items) if items
                                        else "Inline-Bilder lassen sich nicht bearbeiten.")
                return

            def prep(e):
                if "small" not in e:
                    arr = imgedit.orient(upscale.read_pixels(e["x"], e["info"]), orients[e["idx"]])
                    bx = crop_px(cboxes.get(e["idx"]), arr)
                    if bx:                      # nur der sichtbare Ausschnitt (133)
                        arr = np.ascontiguousarray(arr[bx[1]:bx[3], bx[0]:bx[2]])
                        e["cbox"] = bx
                        e["cpx"] = max(arr.shape[:2])
                    e["inv"] = imgedit._decode_inverted(e["x"], arr.shape[2])
                    e["prof"] = (imgedit.embedded_icc(e["x"]) or prof_path) if e["info"].family == "cmyk" else None
                    e["small"] = imgedit.small(arr, 480)
                    e["scale"] = e["small"].shape[1] / float(max(1, arr.shape[1]))
                    e["rgb"] = imgedit.to_rgb8(e["small"], e["info"], e["inv"], e["prof"])
                    e["mid"] = imgedit.small(arr, 1024)          # KI-Vorschau in der Größe, mit der die Modelle rechnen
                    e["mid_rgb"] = imgedit.to_rgb8(e["mid"], e["info"], e["inv"], e["prof"])
                return e

            def preview(e, o, region=None, strokes=None, compute=True):
                e = prep(e)
                reg = region if imgedit.region_ok(region) else None
                key = (o["method"], o["model"]) if o["method"] == imgedit.AI else (o["method"], o["tol"], o["soft"])
                key = key + (repr(reg),)
                base = e.setdefault("bases", {}).get(key)
                xst = [st for st in strokes or () if st[0] in imgedit.EXTRA_MODES]
                if base is None and not compute and not xst:
                    msg = "KI-Vorschau für diesen Bereich: Knopf „Vorschau“" if o["method"] == imgedit.AI else ""
                    return e["rgb"], imgedit.apply_strokes(imgedit.np_full(e["rgb"].shape[:2], 255), strokes), msg, e["mid_rgb"]
                oo = dict(o, scale=e["scale"])
                prog, close = busy_progress()
                try:
                    if base is None and o["method"] == imgedit.AI:
                        bm, _b, _n = imgedit.cutout_mask(e["mid"], e["info"], oo, reg, None, e["inv"], e["prof"],
                                                         rgb=e["mid_rgb"], progress=prog)
                        base = imgedit.resize_mask(bm, e["rgb"].shape[1], e["rgb"].shape[0])
                    m, base, note = imgedit.cutout_mask(e["small"], e["info"], oo, reg, strokes, e["inv"], e["prof"],
                                                        rgb=e["rgb"], base=base,
                                                        extra=extra_fn(e["idx"], lambda: e["mid_rgb"], prog))
                finally:
                    close()
                e["bases"][key] = base
                rgb = e["rgb"]
                if o.get("defringe"):
                    rgb = imgedit.defringe(rgb, m, max(1.0, imgedit.defringe_radius(o, max(e["info"].w, e["info"].h))
                                                       * e["scale"]))
                share = float((m < 128).mean())
                nsam = sum(1 for st in xst if st[0] in imgedit.SAM_MODES)
                nmod = len(xst) - nsam
                npin = len(strokes or ()) - len(xst)
                what = (f"KI ({o['model']})" if o["method"] == imgedit.AI else "einfarbig") + \
                    (", nur Bereich" if reg else "") + (f", {nmod} Modell-Bereich(e)" if nmod else "") + \
                    (f", {nsam} Klickpunkt(e)" if nsam else "") + (f", {npin} Pinselstrich(e)" if npin else "")
                txt = f"{share * 100:.0f} % transparent – {what} (Vorschau verkleinert" + \
                    (", nur sichtbarer Ausschnitt)" if e.get("cbox") else ")")
                return rgb, m, (f"⚠ {note} · " + txt) if note else txt, e["mid_rgb"]
            prot = (self.doc.sources[ref.src].rotations[ref.index] + ref.rot) % 360
            orients = {e["idx"]: imgedit.orient_of(e["ctm"], prot) for e in usable}
            for e in usable:                    # beschnittenes Bild: nur der sichtbare Ausschnitt (130c, 133)
                v = e.get("vis")
                if v:
                    pa = imgedit.orient_uv(v[0], v[1], orients[e["idx"]])
                    pb = imgedit.orient_uv(v[2], v[3], orients[e["idx"]])
                    cboxes[e["idx"]] = (min(pa[0], pb[0]), min(pa[1], pb[1]), max(pa[0], pb[0]), max(pa[1], pb[1]))
            dlg = CutoutDialog(usable, self.settings, exe, preview, self)
            if contour is not None:
                dlg.cb_contour.setChecked(bool(contour))
            ok = dlg.exec() == QDialog.Accepted
            if ok:
                dlg.store(self.settings)
                self.settings.save()
            o = dlg.options()
            want_contour = dlg.cb_contour.isChecked()
            idx = [e["idx"] for e in usable]
            areas = {e["idx"]: dlg.area_for(k) for k, e in enumerate(usable)}
        finally:
            self._close_all(opened)
        if not ok:
            return
        pd = QProgressDialog("Bilder werden freigestellt …", "Abbrechen", 0, 1000, self)
        pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(0)
        pd.setWindowTitle("Bild freistellen")

        def cancel():
            QApplication.processEvents()
            return pd.wasCanceled()

        def fn(x, pdf, oi, n, total):
            def prog(text):
                pd.setLabelText(f"Bild {n + 1} von {total} – {text}")
                pd.setValue(int(1000 * (n + 0.5) / max(1, total)))
                QApplication.processEvents()
            info = imgedit.info_of(x)
            if not info.ok:
                raise ValueError(info.reason)
            prog("Bild lesen")
            ori = orients.get(oi, imgedit.ORIENT_NONE)
            full_arr = imgedit.orient(upscale.read_pixels(x, info), ori)   # aufrecht wie auf der Seite (120)
            bx = crop_px(cboxes.get(oi), full_arr)
            arr = np.ascontiguousarray(full_arr[bx[1]:bx[3], bx[0]:bx[2]]) if bx else full_arr
            reg, strokes = areas.get(oi, (None, []))
            inv = imgedit._decode_inverted(x, arr.shape[2])
            prof = (imgedit.embedded_icc(x) or prof_path) if info.family == "cmyk" else None
            xst = [st for st in strokes or () if st[0] in imgedit.EXTRA_MODES]
            pin = len(strokes or ()) > len(xst)
            mid = []

            def mid_rgb():
                if not mid:
                    mid.append(imgedit.to_rgb8(imgedit.small(arr, 1024), info, inv, prof))
                return mid[0]
            m, _b, xnote = imgedit.cutout_mask(arr, info, o, reg, strokes, inv, prof, progress=prog, cancel=cancel,
                                               extra=extra_fn(oi, mid_rgb, prog, cancel))
            if xnote:
                raise RuntimeError(xnote)
            note = "KI (rembg)" if o["method"] == imgedit.AI else ""
            edge = bool(o.get("shift") or o.get("feather"))
            if reg or strokes or edge or o.get("defringe"):
                note = ", ".join(t for t in (note, "Bereich" if reg else "",
                                             "Modell-Bereich" if any(st[0] == imgedit.MODEL for st in xst) else "",
                                             "Klickpunkte" if any(st[0] in imgedit.SAM_MODES for st in xst) else "",
                                             "Kante" if edge else "", "Farbsaum" if o.get("defringe") else "",
                                             "Pinsel" if pin else "") if t)
            if int(m.min()) >= 250:
                raise ValueError("nichts freigestellt")
            if cancel():
                raise upscale.Cancelled()
            if o.get("defringe"):
                prog("Farbsaum entfernen")
                arr2 = imgedit.defringe(arr, m, imgedit.defringe_radius(o, max(arr.shape[:2])))
                if bx:
                    full2 = full_arr.copy()
                    full2[bx[1]:bx[3], bx[0]:bx[2]] = arr2
                    arr2 = full2
                upscale.write_image(x, imgedit.unorient(arr2, ori), info, upscale.JPEG_KEEP)
            if bx:                              # außerhalb des sichtbaren Ausschnitts transparent (verdeckt)
                fm = np.zeros(full_arr.shape[:2], m.dtype)
                fm[bx[1]:bx[3], bx[0]:bx[2]] = m
                m = fm
                note = ", ".join(t for t in (note, "nur sichtbarer Ausschnitt") if t)
            if reg and reg[0] in ("rect", "lasso"):     # 212: Bild auf den Bereich zuschneiden (in der Datei)
                box = imgedit.mask_box(m, ori)
                if box:
                    prog("auf den Bereich zuschneiden")
                    if imgedit.crop_placed(pdf, x, box, upscale.read_pixels, upscale.write_image, info,
                                           upscale.JPEG_KEEP, imgedit.unorient(m, ori)):
                        cropped.append(oi)
                        return ", ".join(t for t in (note, "auf den Bereich zugeschnitten") if t)
            imgedit.set_smask(x, pdf, imgedit.unorient(m, ori))
            return note
        cropped = []
        self._pages_before = list(self.doc.pages)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done, skipped, notes, ois, _nsi = self.doc.edit_images(ref, idx, fn, "frei_")
            # 266: nach dem Freistellen ist das aktuelle Bild das neue Ausgangsbild von „Bild bearbeiten“ – bisherige
            # Anpassungen sind darin fest enthalten (Strg+Z holt den Stand davor zurück)
            for oi in set(ois) | set(cropped):
                self.doc.img_adjust.pop((_nsi, 0, oi), None)
        except upscale.Cancelled:
            self._pages_before = None
            self.statusBar().showMessage("Freistellen abgebrochen – nichts geändert", 6000)
            return
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Freistellen fehlgeschlagen:\n{e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
            pd.close()
        if not done:
            self._pages_before = None
            QMessageBox.information(self, APP_NAME, "Kein Bild freigestellt:\n"
                                    + "\n".join(f"• {k}" + (f" ({v}×)" if v > 1 else "") for k, v in skipped.items()))
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        sk = self._skip_text(skipped)
        meth = f"KI, rembg {o['model']}" if o["method"] == imgedit.AI else "Hintergrund einfarbig"
        if o["method"] == imgedit.AI and o["model"] in imgedit.REMBG_NC:
            meth += " – Lizenz nur nicht gewerblich"
        if any(a[0] for a in areas.values()):
            meth += ", mit Bereich"
        if any(st[0] == imgedit.MODEL for a in areas.values() for st in a[1]):
            meth += ", Modell je Bereich"
        if any(st[0] in imgedit.SAM_MODES for a in areas.values() for st in a[1]):
            meth += ", Klickpunkte"
        if o.get("shift") or o.get("feather"):
            meth += ", Kante angepasst"
        if o.get("defringe"):
            meth += ", Farbsaum entfernt"
        if any(st[0] in (imgedit.KEEP, imgedit.REMOVE) for a in areas.values() for st in a[1]):
            meth += ", mit Pinsel"
        if cropped:
            meth += f", {len(cropped)} auf den Bereich zugeschnitten"
        self.statusBar().showMessage(f"{done} Bild(er) freigestellt ({meth})" + (f" · {sk}" if sk else "")
                                     + " – Strg+Z nimmt es zurück", 12000)
        if want_contour:
            nit = cv._item_by_uid(ref.uid)
            if nit is not None:
                cv.set_obj_selection(nit, set(ois))
                QTimer.singleShot(0, lambda: self._contour_sel(cv))

    def _contour_sel(self, cv, cut=None):
        """Schneidekontur aus dem Bildumriss (Punkt 104): Umriss der Transparenz als Form-Kontur. cut = Werte aus dem
        Schneidekontur-Dialog (schon abgefragt) oder None (danach abfragen)."""
        r = self._sel_images(cv)
        if r is None:
            return
        from . import cutshape, imgedit, upscale
        from .imgeditdlg import ContourDialog
        it, po, imgs = r
        ref = it.ref
        items, opened = self._open_images(ref, po, imgs)
        geoms = []
        try:
            with_alpha = [e for e in items if isinstance(e["x"].get("/SMask"), pikepdf.Stream)]
            if not with_alpha:
                self._close_all(opened)
                opened = ()
                q = QMessageBox.question(self, APP_NAME, "Das Bild hat keine Transparenz – die Kontur wäre nur das "
                                         "Bildrechteck.\n\nJetzt freistellen (Hintergrund einfarbig oder mit KI) und danach "
                                         "die Schneidekontur anlegen?", QMessageBox.Yes | QMessageBox.No)
                if q == QMessageBox.Yes:
                    self._cutout_sel(cv, contour=True)
                return

            def prep(e):
                if "alpha" not in e:
                    e["alpha"] = imgedit.alpha_of(e["x"])
                    arr = upscale.read_pixels(e["x"], e["info"]) if e["info"].ok else None
                    sm = imgedit.small(e["alpha"][..., None], 480)[..., 0]
                    if arr is not None:
                        prof = None
                        if e["info"].family == "cmyk":
                            prof = imgedit.embedded_icc(e["x"]) or find_cmyk_profile(self.settings.cmyk_profile)[0]
                        rgb = imgedit.to_rgb8(imgedit.small(arr, 480), e["info"],
                                              imgedit._decode_inverted(e["x"], arr.shape[2]), prof)
                        if rgb.shape[:2] != sm.shape:
                            from PIL import Image
                            import numpy as np
                            sm = np.asarray(Image.fromarray(sm.astype("float32")).resize(
                                (rgb.shape[1], rgb.shape[0]), Image.BILINEAR))
                    else:
                        import numpy as np
                        rgb = np.full(sm.shape + (3,), 128, np.uint8)
                    e["prev"] = imgedit.checker(rgb, sm)
                return e

            def to_prev(e, pts):
                A, B, C, D, E, F = [float(v) for v in e["ctm"][:6]]
                det = A * D - B * C
                ph, pw = e["prev"].shape[:2]
                out = []
                for x, y in pts:
                    x0, y0 = x - E, y - F
                    u = (D * x0 - C * y0) / det
                    v = (-B * x0 + A * y0) / det
                    out.append((u * pw, (1.0 - v) * ph))
                return out

            def preview(e, thr, mn, sm):
                e = prep(e)
                g = imgedit.contour_geom(e["alpha"], e["ctm"], thr, mn, sm, clip=e["geom"], maxdim=700)
                rings, nh = [], 0
                for p in (getattr(g, "geoms", [g]) if g is not None else []):
                    if p.geom_type != "Polygon":
                        continue
                    rings.append(to_prev(e, p.exterior.coords))
                    for h in p.interiors:
                        rings.append(to_prev(e, h.coords))
                        nh += 1
                n = len(rings) - nh
                return e["prev"], rings, (f"{n} Kontur(en), {nh} Loch/Löcher (Vorschau verkleinert)" if g is not None
                                          else "keine Fläche über der Schwelle")
            dlg = ContourDialog(with_alpha, self.settings, preview, self)
            ok = dlg.exec() == QDialog.Accepted
            if ok:
                dlg.store(self.settings)
                self.settings.save()
                thr, mn, sm = dlg.values()

                def build(prog):
                    for k, e in enumerate(with_alpha):
                        prog(k, len(with_alpha))
                        if "alpha" not in e:
                            e["alpha"] = imgedit.alpha_of(e["x"])
                        g = imgedit.contour_geom(e["alpha"], e["ctm"], thr, mn, sm, clip=e["geom"])
                        if g is not None:
                            geoms.append(g)
                self._busy(build, "Umriss wird berechnet …")
            idx = [e["idx"] for e in with_alpha]
        finally:
            self._close_all(opened)
        if not ok:
            return
        from shapely.ops import unary_union
        desc = cutshape.to_desc(unary_union(geoms)) if geoms else None
        if desc is None:
            self.statusBar().showMessage("Kein Umriss über der Schwelle gefunden – Schwelle verringern?", 8000)
            return
        if cut is None:
            cut = self._cut_dialog(note="Schneidekontur aus Bildumriss – Abstand, innere Konturen (Löcher im Motiv), "
                                        "Ecken und Überfüllung:")
            if cut is None:
                return
        off, holes, bleed, rnd, bmode = cut
        self._assign_apply(cv, it, po, set(idx), (recolor.CUT,), off, holes, bleed, rnd, bmode, desc=desc, img=True)

    def _remember_tile(self, tile):
        """Hat Real-ESRGAN erst mit kleinerer Kachel funktioniert, diese für die nächsten Male merken."""
        from . import upscale
        t = upscale.LAST_TILE
        if t is not None and t != tile and t != 0:
            self.settings.up_tile = int(t)
            self.settings.save()

    @staticmethod
    def _sel_use_text(u, name, off=0):
        t = {recolor.CUT: "Schneidekontur", recolor.GLOSS: "Lack", recolor.WHITE: "Weiß"}.get(u, u)    # Name folgt
        if u == recolor.CUT and off:
            t += f" {off:g} mm".replace(".", ",")
        return f"{t} {name}"

    def _shape_target(self, use, art=None):
        """Spotfarbe einer Funktion: Schreibweise und Lab aus den Bibliotheken, sonst Vorgabe. Schneidekontur der Art
        „flex“ (Punkt 259): Spotfarbe für Flex-cut (Vorgabe Thru-cut)."""
        from . import spotlib
        art = art or getattr(self, "_cut_art", "kiss")
        if use == recolor.CUT and art == "flex":
            dname, dlab = recolor.flex_default(), recolor.FLEX_LAB
        else:
            dname, dlab = recolor.SHAPE_DEFAULT[use]
        if use in (recolor.GLOSS, recolor.WHITE):          # 278: immer Varnish/White mit eigener Alternativfarbe
            return dname, tuple(dlab)
        try:
            hit = spotlib.lookup(dname, spots.libs())
        except Exception:
            hit = None
        if hit:
            return hit[2], tuple(round(float(v), 2) for v in hit[0])
        return dname, tuple(dlab)

    def _obj_menu(self, cv, gpos):
        sel = cv.obj_selection()
        if sel is None:
            return
        it, po, idxs = sel
        from . import objsel
        m = QMenu(self)
        head = m.addAction(f"{len(idxs)} Objekt(e): {objsel.describe(po, idxs)}")
        head.setEnabled(False)
        m.addSeparator()
        if self._idxs_locked(it, idxs):                 # gesperrt: wie CorelDRAW nur „Sperre aufheben“ (171)
            m.addAction("Sperre aufheben", lambda: self._lock_sel(cv, False))
            n_lk = len(self.doc.locked_of(it.ref.src, it.ref.index))
            if n_lk > 1:
                m.addAction(f"Alle Sperren der Seite aufheben ({n_lk})", lambda: self._unlock_page(cv, it))
            m.addSeparator()
            m.addAction("Auswahl aufheben", cv.clear_obj_selection)
            m.exec(gpos)
            return
        from .icons import finish_icon
        from . import vecedit as V
        base = sorted({objsel.base_index(i) for i in idxs})
        kinds = {po.objs[b].kind for b in base}
        m.setToolTipsVisible(True)
        # ---- 310: Farbe, Umriss, Weiß/Lack (ein Eintrag), Schneidekontur (Untermenü) ----
        m.addAction("Farbe zuordnen …", lambda: self._spot_sel(cv))
        a = m.addAction("Umriss …", lambda: self._outline_dialog(cv))
        a.setEnabled(kinds <= {"fill", "stroke", "both"})
        a = m.addAction("Deckkraft …", lambda: self._opacity_dialog(cv))       # 321
        a.setEnabled(any(V.opacity_skip(po.objs[b]) is None for b in base))
        a.setToolTip("Gleichmäßige Deckkraft für Fläche/Bild und Kontur – Weiß/Lack und Schneidekonturen bleiben "
                     "unberührt")
        fin_cur = self._finish_current(it, idxs)
        a = m.addAction(finish_icon("gw"), "Weiß / Lack …", lambda: self._finish_sel(cv))
        a.setToolTip("Weiß und/oder Lack anlegen (Methode, Deckkraft, Spread/Choke) – sind schon Weiß/Lack zugewiesen, "
                     "werden sie hier bearbeitet oder entfernt" + (" (zugewiesen: " + ", ".join(
                         self._shape_target(u)[0] for u in fin_cur) + ")" if fin_cur else ""))
        tg = self._cut_targets(it, po, idxs)
        self._cut_submenu(m, cv, it, po, idxs, tg)
        # ---- Kombinieren, Gruppieren, Knoten – gleiche Einträge wie im Menü der Schneidekonturen ----
        m.addSeparator()
        st = self._split_state(it, po, idxs, quick=True)
        a = m.addAction("Kombinieren\tStrg+L", lambda: self._split_sel(cv, "combine"))
        a.setEnabled(bool(st["combine"]))
        a = m.addAction("Kombination aufheben\tStrg+K", lambda: self._split_sel(cv, "uncombine"))
        a.setEnabled(bool(st["uncombine"]))
        gst = self._group_state(cv)
        a = m.addAction("Gruppieren\tStrg+G", lambda: self._group_obj(cv))
        a.setEnabled(bool(gst["group"]))
        a = m.addAction("Gruppierung aufheben\tStrg+U", lambda: self._ungroup_obj(cv, self._shift_held()))
        a.setEnabled(bool(gst["ungroup"]))
        a.setToolTip("Mit gedrückter Umschalttaste: alle Gruppierungen aufheben (alle Ebenen)")
        a = m.addAction("Knoten bearbeiten …\tF10", lambda: self._edit_nodes_obj(cv))
        a.setEnabled(len(base) == 1 and po.objs[base[0]].kind in V.SHAPEABLE)
        a.setToolTip("Knoten und Bézier-Griffe der Fläche/Kontur auf der Seite bearbeiten (wie das Form-Werkzeug in "
                     "CorelDRAW)")
        # ---- Untermenüs ----
        m.addSeparator()
        self._shape_menus(m, cv, it, po, idxs)
        from . import gradient as _gr
        is_gr = any(_gr.is_gradient(po, po.objs[b]) for b in base)
        masks = self._opacity_masks(it, base)                          # 348
        if is_gr or masks:                                             # 297
            gm = m.addMenu("Verlauf")
            gm.setToolTipsVisible(True)
            if is_gr:
                gm.addAction("Verlaufsfarben bearbeiten …", lambda: self._grad_edit(cv))
                gm.addAction("In Vollfläche umwandeln …", lambda: self._grad_solid(cv))
            if masks:
                if is_gr:
                    gm.addSeparator()
                a = gm.addAction("Deckkraftverlauf bearbeiten …", lambda: self._mask_edit(cv))
                a.setToolTip("Das Objekt wird über eine weiche Maske (Grauverlauf) nach und nach durchsichtig – z. B. "
                             "InDesign-Verlaufsweiche oder Illustrator-Deckkraftmaske. Deckkraft am Anfang und Ende "
                             "einstellen; die Farbe des Objekts bleibt")
                a = gm.addAction("Deckkraftverlauf entfernen", lambda: self._mask_remove(cv))
                a.setToolTip("Maske entfernen – das Objekt wird wieder voll deckend")
        if "image" in kinds:
            im = m.addMenu("Bild")
            im.setToolTipsVisible(True)
            im.addAction("Bild hochrechnen …", lambda: self._upscale_sel(cv))
            im.addAction("Bild bearbeiten (Farbe, Tonwert, Körnung, Retusche) …", lambda: self._adjust_sel(cv))
            im.addAction("Bild freistellen …", lambda: self._cutout_sel(cv))
            im.addAction("Bild vektorisieren …", lambda: self._vectorize_sel(cv))
            n_im = len([b for b in base if po.objs[b].kind == "image"])
            a = im.addAction("Bilder zusammenfassen", lambda: self._merge_images(cv))        # 272
            a.setEnabled(n_im >= 2 and n_im == len(base))
            a.setToolTip("Die markierten Bilder zu einem Bild über den gemeinsamen Rahmen zusammensetzen (verlustfrei, "
                         "Überlappung: oberes Bild, Lücken transparent) – danach als ein Bild bearbeiten")
            ims = [po.objs[b] for b in base if po.objs[b].kind == "image"]
            a = im.addAction("Seite auf Bildausschnitt zuschneiden",
                             lambda: self._crop_page_to(it, ims[0].geom.bounds) if ims and ims[0].geom is not None
                             else None)
            a.setEnabled(len(ims) == 1 and ims[0].geom is not None and not ims[0].geom.is_empty)
            a.setToolTip("Neues Endformat = sichtbarer Rahmen des Bildes (wie „Beschneiden“, Objekte außerhalb werden "
                         "entfernt, Strg+Z)")
        um = m.addMenu("Umwandeln")
        um.setToolTipsVisible(True)
        a = um.addAction("Kontur in Fläche umwandeln\tStrg+Umschalt+Q", lambda: self._outline_to_fill(cv))
        a.setEnabled(bool(kinds & {"stroke", "both"}))
        lines = [i for i in idxs if (isinstance(i, int) or (isinstance(i, tuple) and isinstance(i[1], int)))
                 and po.objs[objsel.base_index(i)].kind == "stroke" and po.objs[objsel.base_index(i)].subs]
        a = um.addAction(finish_icon("c"), "Linie als Schneidekontur übernehmen …",
                         lambda: self._cut_form_sel(cv, "line"))
        a.setEnabled(bool(lines))
        a.setToolTip("Die markierte Kontur wird Schneidekontur (CutPath) und nicht mehr gedruckt – Gegenstück zu "
                     "„In normale Kontur umwandeln“ im Menü der Schneidekonturen")
        self._arrange_menu(m, cv, it, po, idxs)
        self._preset_submenu(m)                                 # 330
        # ---- Sperren / Ausblenden (direkt im Menü) ----
        m.addSeparator()
        m.addAction("Objekt sperren" if len(base) == 1 else "Objekte sperren", lambda: self._lock_sel(cv, True))
        a = m.addAction("Objektkopien auf eigene Seite …", lambda: self._copies_to_page(cv))      # 334
        a.setToolTip("Die markierten Objekte als Kopie auf eine neue Seite hinter dieser – eingerichtet mit „Zuschneiden "
                     "und skalieren“ (Größe, Ränder, Endformat, Überfüllung). Zuweisungen gehen mit.")
        nb = set(base)
        n_pvh = sum(1 for b in nb if 0 <= b < len(po.objs) and getattr(po.objs[b], "pvh", False))
        if n_pvh < len(nb):                                  # 253
            m.addAction("Ausblenden", lambda: self._hide_sel(cv, True))
        if n_pvh:
            m.addAction(f"Einblenden ({n_pvh})", lambda: self._hide_sel(cv, False))
        n_hid = len(self._hidden_on_page(cv, it))
        if n_hid > n_pvh:
            m.addAction(f"Alle ausgeblendeten Objekte der Seite einblenden ({n_hid})", lambda: self._unhide_page(cv, it))
        n_lk = len(self.doc.locked_of(it.ref.src, it.ref.index))
        if n_lk:
            m.addAction(f"Alle Sperren der Seite aufheben ({n_lk})", lambda: self._unlock_page(cv, it))
        m.addSeparator()
        m.addAction((f"Löschen ({len(idxs)})" if len(idxs) > 1 else "Löschen") + "\tEntf",
                    lambda: self._delete_sel(cv))
        m.addAction("Auswahl aufheben\tEsc", cv.clear_obj_selection)
        m.exec(gpos)

    def _cut_submenu(self, m, cv, it, po, idxs, tg):
        """310: Untermenü „Schneidekontur“ der Objektauswahl – alles zum Schneiden an einer Stelle."""
        from .icons import finish_icon
        from . import objsel
        cm = m.addMenu(finish_icon("c"), "Schneidekontur")
        cm.setToolTipsVisible(True)
        cm.addAction(f"Anlegen ({self._shape_target(recolor.CUT)[0]}) …", lambda: self._assign_sel(cv, (recolor.CUT,)))
        if any(po.objs[objsel.base_index(i)].kind == "image" for i in idxs):
            cm.addAction("Aus Bildumriss …", lambda: self._contour_sel(cv))
        has = bool(tg["sel"] or tg["color"] or tg["file"])
        cm.addSeparator()
        a = cm.addAction("Bearbeiten (Abstand, Überfüllung) …", lambda: self._edit_cut_sel(cv, it, idxs, tg))
        a.setEnabled(has)
        a = cm.addAction("Knoten der Schneidekontur bearbeiten …", lambda: self._edit_cut_nodes(cv, it, tg))
        a.setEnabled(self._cut_nodes_ok(tg))
        self._cut_more_actions(cm, cv, it, tg)
        cm.addSeparator()
        a = cm.addAction("Schneidekontur entfernen", lambda: self._edit_cut(cv, tg, remove=True))
        a.setEnabled(has)
        if not has:
            cm.setToolTip("An den markierten Objekten ist noch keine Schneidekontur")

    def _cut_nodes_ok(self, tg):
        return len(tg["sel"]) == 1 and not tg["color"] and not tg["file"]

    def _edit_cut_nodes(self, cv, it, tg):
        """310: Knoten einer Schneidekontur bearbeiten – Rechteck/Vieleck-Formen im Punkteditor, sonst Bézier-Knoten."""
        from . import cutshape
        if not self._cut_nodes_ok(tg):
            self.statusBar().showMessage("Knoten bearbeiten: genau eine PrimeView-Schneidekontur markieren (Linien der "
                                         "Datei erst umwandeln)", 8000)
            return
        k = self._editable_shape(tg)
        if k is not None and not cutshape.bez_of(self.doc.sel_shape.get(k)):
            self._edit_points(cv, it, k)
        else:
            self._edit_nodes_cut(cv, it, tg["sel"][0])

    def _cut_form_sel(self, cv, form):
        """310: Schneidekontur-Dialog mit vorgewählter Form (z. B. „Linie übernehmen“)."""
        self.settings.sel_cut_form = form
        self._assign_sel(cv, (recolor.CUT,))

    def _finish_sel(self, cv):
        """310: ein Eintrag für Weiß/Lack – anlegen, oder (wenn schon zugewiesen) bearbeiten bzw. entfernen."""
        from . import finishdlg, objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        cur = self._finish_current(it, idxs)
        if not cur:
            want = tuple(u for u in (getattr(self.settings, "fin_uses", None) or [recolor.WHITE])
                         if u in (recolor.WHITE, recolor.GLOSS)) or (recolor.WHITE,)
            self._assign_sel(cv, want)
            return
        if self._locked_refuse(cv):
            return
        fin = finishdlg.ask(self, list(cur), self.settings, init=cur, edit=True, remove=True,
                            names={u: self._shape_target(u)[0] for u in (recolor.WHITE, recolor.GLOSS)},
                            info=f"{len({objsel.base_index(i) for i in idxs})} Objekt(e) markiert")
        if fin is None:
            return
        if fin == "remove":
            self._assign_apply(cv, it, po, frozenset(idxs), tuple(cur), 0.0, False, None, True, "edges", drop=True)
            return
        gone = tuple(u for u in cur if u not in fin)
        n_undo = len(self.doc._undo)
        if gone:
            self._assign_apply(cv, it, po, frozenset(idxs), gone, 0.0, False, None, True, "edges", drop=True)
        self._assign_apply(cv, it, po, frozenset(idxs), tuple(fin), 0.0, False, None, True, "edges", finish=fin)
        if gone:
            self.doc.squash_undo(n_undo)

    # ---- Gruppieren wie CorelDRAW (Punkt 102, seit 1.9.4) – nur Auswahlhilfe, die Datei bleibt unverändert --------
    def _key_group(self):
        cc = self._cut_canvas()
        if cc is not None:
            self.active = cc
            self._group_cut(cc)
            return
        cv = self._obj_canvas()
        if cv is not None:
            self.active = cv
            self._group_obj(cv)

    def _key_ungroup(self, all_levels=False):
        cc = self._cut_canvas()
        if cc is not None:
            self.active = cc
            self._ungroup_cut(cc, all_levels)
            return
        cv = self._obj_canvas()
        if cv is not None:
            self.active = cv
            self._ungroup_obj(cv, all_levels)

    def _word_letters(self, po, words):
        return {o.idx for o in po.objs if o.word in words and o.geom is not None}

    def _group_state(self, cv):
        """{"group": bool, "ungroup": bool, "regroup": Wörter, "words": Wörter} für die Objektauswahl."""
        from . import groups
        sel = cv.obj_selection()
        out = {"group": False, "ungroup": False, "regroup": set(), "words": set()}
        if sel is None:
            return out
        it, po, idxs = sel
        si, pi = it.ref.src, it.ref.index
        free, _split = self.doc.split_of(si, pi)
        og = self.doc.groups_of(si, pi)[0]
        ints = [i for i in idxs if not isinstance(i, tuple)]
        words = {po.objs[i].word for i in ints if po.objs[i].word is not None}
        tops = groups.tops_in(og, idxs)
        # Buchstaben genau eines/mehrerer aufgehobener Wörter: Strg+G fasst sie wieder zum Wort zusammen
        if words and words <= set(free) and not tops and set(idxs) == self._word_letters(po, words):
            out["regroup"] = words
        units = set(tops)
        for i in idxs:
            if groups.top_of(og, i) is None:
                w = po.objs[i].word if not isinstance(i, tuple) else None
                units.add(("w", w) if (w is not None and w not in free) else ("i", i))
        out["group"] = bool(out["regroup"]) or len(units) >= 2
        whole_words = {w for w in words - set(free) if self._word_letters(po, {w}) <= set(idxs)}
        out["words"] = whole_words
        out["ungroup"] = bool(tops) or bool(whole_words)
        return out

    def _group_obj(self, cv):
        from . import groups
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        si, pi = it.ref.src, it.ref.index
        st = self._group_state(cv)
        free, _split = self.doc.split_of(si, pi)
        if st["regroup"]:
            self.doc.set_split(si, pi, words=set(free) - st["regroup"])
            cv.set_obj_selection(it, idxs)
            self._update_actions()
            self.statusBar().showMessage(f"{len(st['regroup'])} Wort/Wörter wieder gruppiert (Strg+Z)", 8000)
            return
        og = self.doc.groups_of(si, pi)[0]
        new, gid = groups.group(og, idxs)
        if gid is None:
            self.statusBar().showMessage("Zum Gruppieren mindestens zwei Elemente bzw. Gruppen markieren", 6000)
            return
        self.doc.set_groups(si, pi, obj=new)
        cv.set_obj_selection(it, cv.expand_obj_groups(it, po, idxs))
        self._update_actions()
        self.statusBar().showMessage(f"Gruppe aus {groups.count_units(new, gid)} Elementen – Klick wählt die Gruppe, "
                                     "Strg+Klick ein einzelnes Element, Strg+U hebt sie auf (nur Auswahl in PrimeView, "
                                     "die Datei bleibt unverändert; Strg+Z)", 12000)

    def _ungroup_obj(self, cv, all_levels=False):
        from . import groups
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        si, pi = it.ref.src, it.ref.index
        og = self.doc.groups_of(si, pi)[0]
        tops = groups.tops_in(og, idxs)
        if tops:
            new = groups.ungroup(og, set(tops), all_levels)
            self.doc.set_groups(si, pi, obj=new)
            cv.set_obj_selection(it, idxs)
            self._update_actions()
            self.statusBar().showMessage(f"{len(tops)} Gruppe(n) aufgehoben" + (" (alle Ebenen)" if all_levels else "")
                                         + " – Strg+Z nimmt es zurück", 8000)
            return
        st = self._group_state(cv)
        if st["words"]:                       # Wörter sind Gruppen: Buchstaben einzeln wählbar
            free, _split = self.doc.split_of(si, pi)
            self.doc.set_split(si, pi, words=set(free) | st["words"])
            cv.set_obj_selection(it, idxs)
            self._update_actions()
            self.statusBar().showMessage(f"Gruppierung aufgehoben: {len(st['words'])} Wort/Wörter – Buchstaben sind jetzt "
                                         "einzeln wählbar (Strg+G fasst sie wieder zusammen; Strg+Z)", 10000)
            return
        self.statusBar().showMessage("Keine Gruppe markiert", 5000)

    def _obj_group_text(self, cv):
        try:
            r = cv.single_in_group()
        except Exception:
            r = None
        if not r:
            return ""
        whole, part = r
        parts = []
        for _t, _n, units in whole:
            parts.append(f"Gruppe aus {units} Elementen")
        for _t, n, _units in part:
            parts.append(f"{n} Element(e) aus einer Gruppe (Strg+Klick, grauer Rahmen)")
        return " · " + ", ".join(parts) if parts else ""

    def _cut_group_info(self, cv, it, units):
        """(ganze Gruppen [(gid, n)], einzelne aus Gruppen [(gid, n)]) der markierten Schneidekonturen."""
        from . import groups
        cg = self.doc.groups_of(it.ref.src, it.ref.index)[1] if self.doc else ()
        if not cg:
            return [], []
        allu = cv._cut_units(it)
        match, _by = groups.cut_resolver(cg, allu)
        ids = {u["id"] for u in units}
        whole, part = [], []
        for t in {groups.top_of(cg, i, match) for i in ids} - {None}:
            sigs = groups.leaves(cg, t)
            members = {u["id"] for u in allu if any(match(sg, u["id"]) for sg in sigs)}
            (whole if members <= ids else part).append((t, len(members & ids), len(members)))
        return whole, part

    def _cut_group_text(self, cv, it, units):
        try:
            whole, part = self._cut_group_info(cv, it, units)
        except Exception:
            return ""
        parts = [f"Gruppe aus {n} Konturen" for _t, _k, n in whole]
        parts += [f"{k} Kontur(en) aus einer Gruppe (gestrichelt, Strg+Klick)" for _t, k, _n in part]
        return ("; " + ", ".join(parts)) if parts else ""

    def _cut_group_state(self, cv):
        from . import groups
        out = {"group": False, "ungroup": False}
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return out
        it, units = sel
        cg = self.doc.groups_of(it.ref.src, it.ref.index)[1]
        allu = cv._cut_units(it)
        match, _by = groups.cut_resolver(cg, allu) if cg else (None, None)
        tops = {groups.top_of(cg, u["id"], match) for u in units} - {None} if cg else set()
        loose = [u for u in units if not cg or groups.top_of(cg, u["id"], match) is None]
        out["group"] = len(tops) + len(loose) >= 2
        out["ungroup"] = bool(tops)
        return out

    def _group_cut(self, cv):
        from . import groups
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        if len({self._unit_art(u, it) for u in units}) > 1:     # 259
            self.statusBar().showMessage("Gruppieren nur innerhalb einer Art – Kiss-cut und Flex-cut bleiben getrennt",
                                         6000)
            return
        si, pi = it.ref.src, it.ref.index
        cg = self.doc.groups_of(si, pi)[1]
        allu = cv._cut_units(it)
        match = groups.cut_resolver(cg, allu)[0] if cg else None
        tops, loose = set(), []
        for u in units:
            t = groups.top_of(cg, u["id"], match) if cg else None
            if t is not None:
                tops.add(t)
            else:
                sg = groups.cut_sig(u)
                if sg is not None:
                    loose.append(sg)
        if len(tops) + len(loose) < 2:
            self.statusBar().showMessage("Zum Gruppieren mindestens zwei Schneidekonturen bzw. Gruppen markieren", 6000)
            return
        gid = groups.new_gid(cg)
        new = tuple((g, (gid if g in tops else p), items) for g, p, items in cg) + ((gid, None, frozenset(loose)),)
        ids = {u["id"] for u in units}
        self.doc.set_groups(si, pi, cut=new)
        cv.set_cut_selection(it, cv.expand_cut_groups(it, ids))
        self.statusBar().showMessage(f"Gruppe aus {len(tops) + len(loose)} Schneidekonturen – jede behält ihre Werte "
                                     "(kein Verschmelzen); Klick wählt die Gruppe, Strg+Klick eine einzelne Kontur, "
                                     "Strg+U hebt sie auf (nur Auswahl in PrimeView; Strg+Z)", 12000)

    def _ungroup_cut(self, cv, all_levels=False):
        from . import groups
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        si, pi = it.ref.src, it.ref.index
        cg = self.doc.groups_of(si, pi)[1]
        if not cg:
            self.statusBar().showMessage("Keine Gruppe markiert", 5000)
            return
        match = groups.cut_resolver(cg, cv._cut_units(it))[0]
        tops = {groups.top_of(cg, u["id"], match) for u in units} - {None}
        if not tops:
            self.statusBar().showMessage("Keine Gruppe markiert", 5000)
            return
        ids = {u["id"] for u in units}
        self.doc.set_groups(si, pi, cut=groups.ungroup(cg, tops, all_levels))
        cv.set_cut_selection(it, ids)
        self.statusBar().showMessage(f"{len(tops)} Konturgruppe(n) aufgehoben" + (" (alle Ebenen)" if all_levels else "")
                                     + " – Strg+Z nimmt es zurück", 8000)

    def _split_state(self, it, po, idxs, quick=False):
        """Was Gruppieren/Kombinieren für die Auswahl ändern würde: Wörter, Objekte bzw. Auswahl-Elemente je Aktion.
        combine: ("whole", Objekt) – Teile wieder zum ganzen Objekt; ("combo", Objekt, Teile) – eigene Kombination
        aus Teilen eines Objekts; ("file", Elemente) – mehrere Objekte echt zu einem Pfad kombinieren."""
        from . import objsel
        free, split = self.doc.split_of(it.ref.src, it.ref.index)
        ints = [i for i in idxs if not isinstance(i, tuple)]
        words = {po.objs[i].word for i in ints if po.objs[i].word is not None}
        if quick:                       # 304: fürs Menü reicht das erste trennbare Objekt
            uncombine = set()
            for i in ints:
                if i not in split and objsel.splittable(po, i):
                    uncombine.add(i)
                    break
        else:
            uncombine = {i for i in ints if i not in split and objsel.splittable(po, i)}
        uncombine |= {i for i in idxs if isinstance(i, tuple) and isinstance(i[1], tuple)}
        bases = {objsel.base_index(i) for i in idxs}
        combine = None
        if len(bases) == 1:
            b = next(iter(bases))
            if b in split:
                ks = set()
                for i in idxs:
                    if isinstance(i, tuple):
                        ks |= objsel.item_parts(i)
                n = len(objsel.parts(po, b))
                if len(idxs) == 1 or len(ks) >= n:
                    combine = ("whole", b)
                else:
                    combine = ("combo", b, tuple(sorted(ks)))
        elif len(bases) >= 2:
            ok = all(po.objs[b].kind in ("fill", "stroke", "both") for b in bases)
            combine = ("file", set(idxs)) if ok else None
        return {"ungroup": words - free, "group": words & free, "uncombine": uncombine, "combine": combine}

    def _split_sel(self, cv, key):
        """Gruppierung/Kombination für die Objektauswahl aufheben bzw. herstellen. Kombinieren mehrerer Objekte ändert
        die Datei (neue Fassung der Seite), alles andere nur die Auswahl in PrimeView."""
        if key == "combine" and self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel
        it, po, idxs = sel
        si, pi = it.ref.src, it.ref.index
        free, split = self.doc.split_of(si, pi)
        combos = {(i, ks) for i, kl in self.doc.combos_of(si, pi).items() for ks in kl}
        st = self._split_state(it, po, idxs)[key]
        new = set(idxs)
        if key == "uncombine" and any(not isinstance(i, tuple) for i in st):
            self._break_apart(cv, it, sorted(i for i in st if not isinstance(i, tuple)), idxs)
            return
        if key == "ungroup":
            self.doc.set_split(si, pi, words=free | st)
            msg = f"Gruppierung aufgehoben: {len(st)} Wort/Wörter – Buchstaben sind jetzt einzeln wählbar"
        elif key == "group":
            self.doc.set_split(si, pi, words=free - st)
            new = objsel.with_word(po, new, free - st)
            msg = f"{len(st)} Wort/Wörter wieder gruppiert"
        elif key == "uncombine":
            objs = {i for i in st if not isinstance(i, tuple)}
            gone = {i for i in st if isinstance(i, tuple)}
            self.doc.set_split(si, pi, objs=split | objs, combos=combos - gone)
            new = {i for i in new if i not in st}
            for i in objs:
                new |= {(i, k) for k in range(len(objsel.parts(po, i)))}
            for i, ks in gone:
                new |= {(i, k) for k in ks}
            n = sum(len(objsel.parts(po, i)) for i in objs) + sum(len(ks) for _i, ks in gone)
            msg = f"Kombination aufgehoben: {len(st)} Element(e) → {n} Teile, einzeln wählbar"
        elif st[0] == "whole":
            b = st[1]
            self.doc.set_split(si, pi, objs=split - {b}, combos={c for c in combos if c[0] != b})
            new = {b}
            msg = "Teile wieder zum ganzen Objekt kombiniert"
        elif st[0] == "combo":
            b, ks = st[1], st[2]
            keep = {c for c in combos if not (c[0] == b and set(c[1]) & set(ks))}
            self.doc.set_split(si, pi, combos=keep | {(b, ks)})
            new = {(b, ks)}
            msg = f"{len(ks)} Teile zu einer eigenen Kombination zusammengefasst"
        else:
            self._combine_file(cv, it, st[1])
            return
        cv.set_obj_selection(it, new)
        self._update_actions()
        self.statusBar().showMessage(msg + " (nur Auswahl in PrimeView, die Datei bleibt unverändert; Strg+Z)", 10000)

    def _break_apart(self, cv, it, objs, idxs):
        """318: Kombination echt aufheben wie CorelDRAW (Strg+K) – jeder Teilpfad wird ein eigenes, voll gefülltes
        Objekt, Löcher liegen darüber; Strg+L kombiniert wieder (Löcher kommen zurück). Ein Rückgängig-Schritt."""
        from . import fitpage, vecedit as V
        if self._locked_refuse(cv):
            return
        r = self._vec_run(cv, it, lambda pg: V.break_apart(pg, objs), "Kombination wird aufgehoben …")
        if not r:
            return
        nref, rest, pl = r
        split = rest[0] if rest else {}
        new = set()
        for x in idxs:
            new.update(fitpage.remap_many(x, pl))
        n = sum(len(v) for v in split.values())
        self._reselect(cv, nref, new)
        if cv._osel is not None:
            cv._osel["last"] = None
        cv._sel_last = None
        self.statusBar().showMessage(f"Kombination aufgehoben: {len(split)} Objekt(e) → {n} einzelne Objekte "
                                     "(Löcher als volle Flächen darüber, wie CorelDRAW) – Strg+L kombiniert wieder, "
                                     "Strg+Z nimmt es zurück", 12000)

    def _combine_file(self, cv, it, items):
        """Mehrere Objekte/Teile echt zu einem Pfad kombinieren (wie CorelDRAW): Farbe, Grafikzustand und Stapelposition
        des zuletzt angeklickten Objekts (194, seit 1.15.0), ohne Klickreihenfolge des obersten."""
        from . import objsel
        ref = it.ref
        bases = {objsel.base_index(i) for i in items}
        last = cv.obj_last()
        target = last if last in bases else None
        self._pages_before = list(self.doc.pages)
        try:
            r = self._busy(lambda prog: self.doc.combine_objects(ref, items, prog, target=target),
                           "Objekte werden kombiniert …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Kombinieren fehlgeschlagen:\n{e}")
            return
        if isinstance(r, str) or r is None:
            self._pages_before = None
            self.statusBar().showMessage(f"Kombinieren nicht möglich: {r}", 10000)
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        nit = cv._item_by_uid(ref.uid)
        if nit is not None:
            cv.set_obj_selection(nit, {r})
        self._update_actions()
        self.statusBar().showMessage(f"{len(items)} Elemente zu einem Objekt kombiniert – Farbe und Position des "
                                     + ("zuletzt angeklickten" if target is not None else "obersten") + ";"
                                     " auf dieser Seite ist Text jetzt in Kurven; Strg+Z nimmt es zurück", 12000)

    def _spot_sel(self, cv):
        """Den markierten Objekten eine Spotfarbe aus der Bibliothek geben (neue Fassung der Seite, Strg+Z)."""
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel
        from .recolor_dialog import SpotPickDialog
        it, po, idxs = sel
        objs = {objsel.base_index(i) for i in idxs}
        names = {"fill": "Fläche(n)", "stroke": "Kontur(en)", "both": "Fläche+Kontur", "image": "Bild(er)",
                 "shade": "Verlauf/Verläufe", "text": "Text ohne Kurven"}
        kinds = {}
        for i in objs:
            k = names.get(po.objs[i].kind, po.objs[i].kind)
            kinds[k] = kinds.get(k, 0) + 1
        self._libs_changed()
        nparts = sum(1 for i in idxs if isinstance(i, tuple))
        if nparts:
            kinds["Teil(e) aus aufgehobener Kombination"] = nparts
        # 309 (1.16.13): „Farbe zuordnen“ färbt nur Flächen – Konturen über „Umriss“
        n_closed = sum(1 for i in objs if po.objs[i].kind == "stroke" and po.objs[i].subs
                       and all(sb[3] for sb in po.objs[i].subs))
        n_open = sum(1 for i in objs if po.objs[i].kind == "stroke") - n_closed
        if n_closed:
            kinds["davon geschlossene Kontur(en): bekommen eine Fläche bis zur Linienmitte"] = n_closed
        if n_open:
            kinds["davon offene Kontur(en): bleiben unverändert (Linienfarbe über „Umriss“)"] = n_open
        init = self._device_init(po, objs)
        dlg = SpotPickDialog(len(idxs), kinds, self, manage_libs=self.spot_libraries,
                             last_target="fill", last_name=self.settings.sel_spot_last,
                             n_both=0, modes=True, init=init,
                             last_mode=getattr(self.settings, "sel_color_mode", "spot"),
                             recent=list(getattr(self.settings, "color_recent", []) or []), no_fill=True,
                             picker=self.pick_page_color)
        if dlg.exec() != QDialog.Accepted:
            return
        if dlg.no_fill:                                     # 215: Farbfeld X – Fläche entfernen
            self._remove_fill(cv)
            return
        device = dlg.device()
        if device is None and dlg.choice() is None:
            return
        self.settings.sel_color_mode = dlg.mode()
        ent = dlg.recent_entry()
        if ent is not None:                                 # „zuletzt verwendet“ (180)
            rec = [e for e in (getattr(self.settings, "color_recent", []) or []) if list(e) != ent]
            self.settings.color_recent = [ent] + rec[:15]
        if device is None:
            name, lab, _title = dlg.choice()
            self.settings.sel_spot_last = name
        else:
            name, lab = dlg.device_text(), None
        target = "fill_only"                                # 309: nur Flächen
        self.settings.save()
        self._spot_apply(cv, name, lab, target, device)

    def _remove_fill(self, cv):
        """Fläche der markierten Objekte entfernen (215): Fläche+Kontur → reine Kontur."""
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel, vecedit as V
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        if not any(po.objs[b].kind == "both" for b in base):
            self.statusBar().showMessage("Keine Fläche entfernt: nur Objekte mit Fläche UND Kontur verlieren die Fläche "
                                         "(reine Flächen wären danach unsichtbar – zum Entfernen Entf)", 10000)
            return
        self._remember_cmd("nofill", txt="Fläche entfernen")
        r = self._vec_run(cv, it, lambda pg: V.remove_fill(pg, base), "Fläche wird entfernt …")
        if not r:
            return
        nref, rest, _pl = r
        done, skipped = rest[0], rest[1]
        self._reselect(cv, nref, done)
        self.statusBar().showMessage(f"{len(done)} Objekt(e) ohne Fläche (nur Kontur)" +
                                     (f" · {skipped} übersprungen (reine Fläche/Kontur, Bild …)" if skipped else "")
                                     + " – Strg+Z nimmt es zurück", 10000)

    def _spot_apply(self, cv, name, lab, target, device):
        """Farbe zuordnen ohne Dialog (aus _spot_sel und für „Befehl wiederholen“)."""
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, _po, idxs = sel
        self._remember_cmd("spot", name=name, lab=lab, target=target, device=device,
                           txt=f"Farbe {name}")
        ref = it.ref
        self._pages_before = list(self.doc.pages)
        try:
            n, skipped = self._busy(lambda prog: self.doc.recolor_objects(ref, idxs, name, lab, target, prog,
                                                                         device=device),
                                    "Farbe wird zugeordnet …")
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Farbe zuordnen fehlgeschlagen:\n{e}")
            return
        skip_txt = ", ".join(f"{v} übersprungen ({k})" for k, v in skipped.items())
        if not n:
            self._pages_before = None
            self.statusBar().showMessage("Keine Objekte umgefärbt" + (f": {skip_txt}" if skip_txt else ""), 10000)
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        what = {"fill": "Fläche", "stroke": "Kontur", "both": "Fläche und Kontur"}.get(target)   # fill_only: kein Zusatz
        self.statusBar().showMessage(f"{n} Objekt(e)/Teil(e) → {name}" + (f" (bei Fläche+Kontur: {what})" if what else "") + (f" · {skip_txt}" if skip_txt else "")
                                     + " – auf dieser Seite ist Text jetzt in Kurven; Strg+Z nimmt es zurück", 12000)

    def _delete_sel(self, cv):
        """Ausgewählte Objekte echt entfernen (neue Fassung der Seite, Rückgängig mit Strg+Z)."""
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        ref = it.ref
        from . import objsel
        cuts = [i for i in idxs if objsel.is_cut_obj(po.objs[objsel.base_index(i)])]
        self._pages_before = list(self.doc.pages)
        try:
            if cuts:                           # letzte Schneidekontur der Seite gelöscht: Überfüllung mit
                nb, nm = self._bleed_after_removal(ref.src, ref.index, self.doc.sel_rules, drop_file=cuts)
                if nb is not None:
                    self._busy(lambda prog: self.doc.set_cut_edits(bleed=nb, progress=prog, mode=nm),
                               "Überfüllung wird entfernt …")
                    ref = self.doc.pages[self.doc.find(ref.uid)]
            n = self._busy(lambda prog: self.doc.delete_objects(ref, idxs, prog), "Objekte werden entfernt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Entfernen fehlgeschlagen:\n{e}")
            return
        cv.clear_obj_selection()
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        self.statusBar().showMessage(f"{n} Objekt(e) entfernt – Strg+Z holt sie zurück. Auf dieser Seite ist Text "
                                     "jetzt in Kurven umgewandelt.", 10000)

    # ---- Ebenen (Anzeige): Druck, Weiß, Lack, Schnittkontur + Überfüllung ---------------------------
    def _build_layers_menu(self):
        from PySide6.QtWidgets import QGridLayout, QWidgetAction
        from . import layers
        self._layer_hidden = frozenset()
        self._layer_locked = frozenset()
        self.a_layers = QAction("Ebenen", self)
        self.a_layers.setToolTip("Ebenen: Druck, Weiß, Lack und Schnittkontur + Überfüllung einzeln ein-/ausblenden "
                                 "(Auge) und sperren (Schloss – Objekte darauf sind nicht auswählbar).\nWirkt nur auf "
                                 "die Anzeige; Datei und Druck enthalten immer alle Ebenen.\nDie Überfüllung wird "
                                 "am Bildschirm immer abgesoftet (50 %) gezeigt.")
        self.a_layers.triggered.connect(lambda: None)
        self._icon_actions.append((self.a_layers, "layers"))
        self.layers_menu = QMenu(self)
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(10, 8, 10, 8)
        g.setHorizontalSpacing(8)
        head = QLabel("Ebenen (nur Anzeige)")
        head.setStyleSheet("font-weight: bold")
        g.addWidget(head, 0, 0, 1, 3)
        self._layer_btns = {}
        for r, (key, label) in enumerate(layers.UI, start=1):
            g.addWidget(QLabel(label), r, 0)
            eye = QToolButton()
            eye.setCheckable(True)
            eye.setChecked(True)
            eye.setAutoRaise(True)
            eye.setToolTip(f"{label} ein-/ausblenden")
            lock = QToolButton()
            lock.setCheckable(True)
            lock.setAutoRaise(True)
            lock.setToolTip(f"{label} sperren (nicht auswählbar)")
            eye.toggled.connect(self._on_layers_changed)
            lock.toggled.connect(self._on_layers_changed)
            g.addWidget(eye, r, 1)
            g.addWidget(lock, r, 2)
            self._layer_btns[key] = (eye, lock)
        b = QToolButton()
        b.setText("Alle einblenden, nichts gesperrt")
        b.setAutoRaise(True)
        b.clicked.connect(self._layers_reset)
        g.addWidget(b, len(layers.UI) + 1, 0, 1, 3)
        self.cb_cut_hl = QCheckBox("Schnittkontur hervorheben (magenta)")
        self.cb_cut_hl.setChecked(bool(getattr(self.settings, "cut_highlight", True)))
        self.cb_cut_hl.setToolTip("Schneidekonturen in der Seitenansicht als kräftige magenta Linie mit weißem Saum über "
                                  "dem Seitenbild zeigen –\nfeste Bildschirmbreite, unabhängig vom Zoom, auch über "
                                  "verdeckten Konturen. Nur Anzeige: Datei, Miniaturen,\nDruck und Umrisse bleiben "
                                  "unverändert. Folgt dem Auge „Schnittkontur + Überfüllung“.")
        self.cb_cut_hl.toggled.connect(self._set_cut_highlight)
        g.addWidget(self.cb_cut_hl, len(layers.UI) + 2, 0, 1, 3)
        wa = QWidgetAction(self.layers_menu)
        wa.setDefaultWidget(w)
        self.layers_menu.addAction(wa)

    def _set_rulers(self, on):
        """320: Lineale beider Ansichten ein/aus."""
        self.settings.rulers_on = bool(on)
        for f in (self.frame1, self.frame2):
            f.set_rulers(on)

    def _set_cut_highlight(self, on):
        self.settings.cut_highlight = bool(on)
        for c in (self.canvas, self.canvas2):
            c.cut_highlight = bool(on)
            c.refresh_cutlines()

    def _layer_icons(self):
        col = "#dfe1e5" if getattr(self, "dark", False) else "#1f2328"
        for eye, lock in getattr(self, "_layer_btns", {}).values():
            eye.setIcon(make_icon("eye" if eye.isChecked() else "eye_off", col, on_color=col))
            lock.setIcon(make_icon("lock" if lock.isChecked() else "unlock", col, on_color=col))
            eye.setIconSize(QSize(18, 18))
            lock.setIconSize(QSize(18, 18))

    def _layers_reset(self):
        for eye, lock in self._layer_btns.values():
            for b, v in ((eye, True), (lock, False)):
                b.blockSignals(True)
                b.setChecked(v)
                b.blockSignals(False)
        self._on_layers_changed()

    def _on_layers_changed(self, _on=None):
        hidden = frozenset(k for k, (eye, _l) in self._layer_btns.items() if not eye.isChecked())
        locked = frozenset(k for k, (_e, lock) in self._layer_btns.items() if lock.isChecked())
        self._layer_icons()
        old_hidden = self._layer_hidden
        self._layer_hidden, self._layer_locked = hidden, locked
        self.a_layers.setText("Ebenen" + (" *" if hidden or locked else ""))
        if not self.doc:
            return
        self.doc.view_layers = (hidden, True)
        self.doc.layer_lock = locked
        for c in (self.canvas, self.canvas2):     # Auswahl auf jetzt gesperrten/ausgeblendeten Ebenen aufheben
            c.clear_obj_selection()
            c.clear_cut_selection()
        if hidden != old_hidden:
            self.doc.gen += 1
            self._reset_renders()
            self._after_change(select_uids=self.thumbs.selected_uids(), follow=False, keep_view=True)
        for c in (self.canvas, self.canvas2):
            c.refresh_cutlines()
        from . import layers
        names = dict(layers.UI)
        parts = []
        if hidden:
            parts.append("ausgeblendet: " + ", ".join(names[k] for k in names if k in hidden))
        if locked:
            parts.append("gesperrt: " + ", ".join(names[k] for k in names if k in locked))
        self.statusBar().showMessage("Ebenen – " + ("; ".join(parts) if parts else "alle sichtbar und auswählbar"),
                                     6000)

    def _on_cut_selection(self, cv):
        self._xf_sync(cv)                                   # 248: Leiste auch für freie Schneidekonturen
        sel = cv.cut_selection()
        if sel is None:
            if self._copy_on():
                QTimer.singleShot(400, self._copy_off_check)
            return
        _it, units = sel
        kinds = {"sel": "Objektauswahl", "color": "Farbregel", "file": "Datei"}
        src = ", ".join(sorted({kinds[u["kind"]] for u in units}))
        src += self._cut_group_text(cv, _it, units)
        self.statusBar().showMessage(f"{len(units)} Schneidekontur(en) markiert ({src}){self._units_text(_it, units)}"
                                     " – Rahmen wählt jetzt Konturen, Strg+L kombiniert, Strg+K löst Löcher einzeln – "
                                     "Entf entfernt sie samt "
                                     "Überfüllung, Strg+A markiert alle Konturen der Seite, Umschalt+Klick "
                                     "fügt hinzu/entfernt", 15000)

    def _cut_menu(self, cv, gpos):
        sel = cv.cut_selection()
        if sel is None:
            return
        _it, units = sel
        from .icons import finish_icon
        m = QMenu(self)
        head = m.addAction(f"{len(units)} Schneidekontur(en) markiert" + self._units_text(_it, units))
        head.setEnabled(False)
        m.addSeparator()
        m.setToolTipsVisible(True)
        tg = self._unit_targets(_it, units)
        # ---- 310: Schneidekontur-Funktionen ----
        m.addAction(finish_icon("c"), "Bearbeiten (Abstand, Überfüllung) …",
                    lambda: self._edit_cut_units(cv, _it, units))
        self._cut_more_actions(m, cv, _it, tg)
        free = [u for u in units if u["kind"] == "sel" and not u.get("open")
                and not self._unit_free(u)]
        a = m.addAction("Von Objekten lösen (freie Schneidekontur)", lambda: self._detach_cuts(cv))   # 298
        a.setEnabled(bool(free))
        a.setToolTip("Die Kontur hängt danach an keinem Objekt mehr: sie bleibt beim Verschieben/Ändern der Objekte "
                     "stehen, Abstand und Ecken sind eingerechnet, die Überfüllung bleibt")
        m.addAction("In normale Kontur umwandeln …", lambda: self._cut_to_stroke(cv))              # 300
        # ---- gleiche Einträge wie bei Objekten ----
        m.addSeparator()
        a = m.addAction("Kombinieren\tStrg+L", lambda: self._combine_cuts(cv))
        a.setEnabled(len(units) > 1)
        a.setToolTip("Schneidekonturen verschmelzen bzw. als Einheit kombinieren")
        combo = any(u.get("combo") or u.get("member") for u in units)
        a = m.addAction("Kombination aufheben\tStrg+K" if combo else "Kontur auflösen (Löcher einzeln)\tStrg+K",
                        lambda: self._uncombine_cuts(cv))
        if combo:
            a.setEnabled(True)
        else:
            a.setToolTip("Außenkontur und Löcher werden einzeln markierbar – ein Loch mit Entf vom Schneiden ausnehmen")
            a.setEnabled(any(u["kind"] in ("sel", "color") and not u.get("ring") and any(
                len(p.interiors) for p in getattr(u.get("area"), "geoms", [u.get("area")])
                if p is not None and p.geom_type == "Polygon") for u in units))
        gst = self._cut_group_state(cv)
        a = m.addAction("Gruppieren\tStrg+G", lambda: self._group_cut(cv))
        a.setEnabled(bool(gst["group"]))
        a = m.addAction("Gruppierung aufheben\tStrg+U", lambda: self._ungroup_cut(cv, self._shift_held()))
        a.setEnabled(bool(gst["ungroup"]))
        a.setToolTip("Mit gedrückter Umschalttaste: alle Gruppierungen aufheben (alle Ebenen)")
        a = m.addAction("Knoten bearbeiten …\tF10", lambda: self._edit_cut_nodes(cv, _it, tg))
        a.setEnabled(self._cut_nodes_ok(tg))
        if not self._cut_nodes_ok(tg):
            a.setToolTip("Genau eine PrimeView-Schneidekontur markieren (Linien der Datei erst umwandeln, Konturen aus "
                         "Farbregeln erst über „Bearbeiten“ herauslösen)")
        # ---- Untermenüs ----
        m.addSeparator()
        self._cut_vec_menus(m, cv, _it, tg)
        if cv.cut_xf_ok(units):                              # 265: freie Konturen ausrichten (auch an der Seite)
            self._align_menu(m, cv, len(units))
        sm = m.addMenu("Auswählen")
        sm.addAction("Alle Schneidekonturen der Seite\tStrg+A", cv.select_all_cuts)
        sm.addAction("Kleine Schneidekonturen markieren …", lambda: self._mark_small_cuts(cv, _it))
        m.addSeparator()
        m.addAction("Löschen (inkl. Überfüllung)\tEntf", lambda: self._delete_cuts(cv))
        m.addAction("Auswahl aufheben\tEsc", cv.clear_cut_selection)
        m.addSeparator()
        m.addAction(self.a_weed)                                # 333
        m.exec(gpos)

    # ---- 297: Verläufe ------------------------------------------------------------------------------------------
    def _pick_color_spec(self, title, n=1, init=None):
        """Farbe wählen (Spotfarbe oder Gerätefarbe) → Angabe wie vecedit._color_ops oder None."""
        from .recolor_dialog import SpotPickDialog
        d = SpotPickDialog(n, {title: n}, self, manage_libs=self.spot_libraries,
                           last_name=self.settings.sel_spot_last, modes=True, init=init,
                           last_mode=getattr(self.settings, "sel_color_mode", "spot"),
                           recent=list(getattr(self.settings, "color_recent", []) or []),
                           picker=self.pick_page_color)
        d.setWindowTitle(title)
        if d.exec() != QDialog.Accepted:
            return None
        dev = d.device()
        if dev is None:
            ch = d.choice()
            if ch is None:
                return None
            name, lab, _t = ch
            return ("spot", name, tuple(lab) if lab else None, 1.0)
        ent = d.recent_entry() if hasattr(d, "recent_entry") else None
        if ent is not None:
            rec = [e for e in (getattr(self.settings, "color_recent", []) or []) if list(e) != ent]
            self.settings.color_recent = [ent] + rec[:15]
        return (dev[0], tuple(dev[1])) if dev[0] in ("cmyk", "rgb", "gray") else \
            (dev[0], dev[1], tuple(dev[2] or ()) or None, dev[3])

    def _grad_page(self, it):
        from . import objsel, vecedit as V
        path = self.doc.sources[it.ref.src].path
        _s, one, _n = objsel.prepared_page(path, it.ref.index)
        return V.Page(one, objsel.raw_cached(path, it.ref.index))

    def _opacity_masks(self, it, base):
        """348: markierte Objekte mit bearbeitbarem Deckkraftverlauf → {Nummer: [(Position, Deckkraft)]}."""
        import pikepdf
        from . import gradient as G, objsel
        try:
            path = self.doc.sources[it.ref.src].path
            _s, one, _n = objsel.prepared_page(path, it.ref.index)
            try:
                res = one.pages[0].obj.get("/Resources")
                egs = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
                if not isinstance(egs, pikepdf.Dictionary) or not any(
                        isinstance(e, pikepdf.Dictionary) and isinstance(e.get("/SMask"), pikepdf.Dictionary)
                        for e in egs.values()):
                    return {}
                from . import vecedit as V
                pg = V.Page(one, objsel.raw_cached(path, it.ref.index))
                return G.opacity_masks(pg, [b for b in base if 0 <= b < len(pg.objs)])
            finally:
                self._close_quiet((one, _s))
        except Exception:
            return {}

    def _mask_edit(self, cv):
        """348: Deckkraft am Anfang/Ende eines Deckkraftverlaufs (weiche Maske mit Grauverlauf) einstellen."""
        from PySide6.QtWidgets import QDialogButtonBox, QFormLayout, QPushButton, QSpinBox
        from . import gradient as G, objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        masks = self._opacity_masks(it, base)
        if not masks:
            self.statusBar().showMessage("Deckkraftverlauf: kein bearbeitbarer Deckkraftverlauf markiert", 8000)
            return
        stops = masks[min(masks)]
        dlg = QDialog(self)
        dlg.setWindowTitle("Deckkraftverlauf bearbeiten")
        form = QFormLayout(dlg)
        info = QLabel(f"{len(masks)} Objekt(e) mit Deckkraftverlauf"
                      + (f" ({len(stops)} Stufen – Zwischenstufen werden anteilig mitgeführt)" if len(stops) > 2 else "")
                      + ". 100 % = voll deckend, 0 % = durchsichtig. Die Farbe des Objekts bleibt.")
        info.setWordWrap(True)
        form.addRow(info)
        sp0, sp1 = QSpinBox(), QSpinBox()
        for sp, v in ((sp0, stops[0][1]), (sp1, stops[-1][1])):
            sp.setRange(0, 100)
            sp.setSuffix(" %")
            sp.setValue(int(round(v * 100)))
        form.addRow("Deckkraft am Anfang:", sp0)
        form.addRow("Deckkraft am Ende:", sp1)
        b_swap = QPushButton("Richtung umkehren")
        b_swap.clicked.connect(lambda: (lambda a, b: (sp0.setValue(b), sp1.setValue(a)))(sp0.value(), sp1.value()))
        form.addRow("", b_swap)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        a, b = sp0.value() / 100.0, sp1.value() / 100.0
        res = self._vec_run(cv, it, lambda pg: G.set_opacity_mask(pg, list(masks), a, b),
                            "Deckkraftverlauf wird geändert …")
        if not res:
            return
        nref, rest, pl = res
        self._reselect_remap(cv, nref, base, pl)
        self.statusBar().showMessage(f"Deckkraftverlauf: {sp0.value()} % → {sp1.value()} % ({rest[0]} Objekt(e)) – "
                                     "Strg+Z", 8000)

    def _mask_remove(self, cv):
        from . import gradient as G, objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        masks = self._opacity_masks(it, base)
        if not masks:
            self.statusBar().showMessage("Deckkraftverlauf: kein bearbeitbarer Deckkraftverlauf markiert", 8000)
            return
        res = self._vec_run(cv, it, lambda pg: G.remove_opacity_mask(pg, list(masks)),
                            "Deckkraftverlauf wird entfernt …")
        if not res:
            return
        nref, rest, pl = res
        self._reselect_remap(cv, nref, base, pl)
        self.statusBar().showMessage(f"Deckkraftverlauf entfernt ({rest[0]} Objekt(e) wieder voll deckend) – Strg+Z",
                                     8000)

    def _reselect_remap(self, cv, nref, base, pl):
        from . import fitpage
        self._reselect(cv, nref, {j for j in (fitpage.remap_index(i, pl) for i in base) if isinstance(j, int)})

    def _grad_solid(self, cv):
        """297: markierte Verläufe in Vollflächen einer wählbaren Farbe umwandeln."""
        from . import gradient as G
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, po, idxs = sel
        spec = self._pick_color_spec("Farbe der Vollfläche")
        if spec is None:
            return
        res = self._vec_run(cv, it, lambda pg: G.to_solid(pg, idxs, spec), "Verlauf wird umgewandelt …")
        if not res:
            return
        nref, rest, pl = res
        self.statusBar().showMessage(f"Verlauf in Vollfläche umgewandelt ({G.spec_text(spec)}) – Strg+Z", 8000)

    def _grad_edit(self, cv):
        """297: Farben der Verlaufsstufen ändern (auch Spotfarben). Gilt für alle markierten Verläufe mit derselben
        Anzahl Stufen wie der erste."""
        from PySide6.QtWidgets import QDialogButtonBox, QGridLayout, QPushButton
        from . import gradient as G, objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, po, idxs = sel
        try:
            pg = self._grad_page(it)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Verlauf lesen fehlgeschlagen:\n{e}")
            return
        first, why = None, None
        for i in sorted({objsel.base_index(i) for i in idxs}):
            o = pg.objs[i] if i < len(pg.objs) else None
            if o is None or not G.is_gradient(pg, o):
                continue
            info = G.shading_of(pg, o)
            if info is None:
                why = "Verlauf nicht gefunden"
                continue
            try:
                first = G.read(info[0])
                break
            except G.GradError as e:
                why = str(e)
        if first is None:
            self.statusBar().showMessage(f"Verlaufsfarben: {why or 'kein bearbeitbarer Verlauf markiert'}", 10000)
            return
        stops = list(first["stops"])
        dom = first["domain"]
        new = {"stops": [list(s) for s in stops]}
        dlg = QDialog(self)
        dlg.setWindowTitle("Verlaufsfarben bearbeiten")
        lay = QVBoxLayout(dlg)
        info = QLabel(f"{len(stops)} Stufen – Farbe je Stufe ändern (Spotfarbe oder CMYK/RGB/Grau). Positionen bleiben. "
                      "Gemischte Stufen (Spotfarbe + Prozessfarbe) werden als DeviceN geschrieben.")
        info.setWordWrap(True)
        lay.addWidget(info)
        bar = QLabel()
        bar.setFixedHeight(26)
        lay.addWidget(bar)
        grid = QGridLayout()
        lay.addLayout(grid)
        rows = []

        def css(spec):
            r, g, b = G.spec_rgb(spec)[:3]
            return f"rgb({int(r)},{int(g)},{int(b)})"

        def refresh():
            span = (dom[1] - dom[0]) or 1.0
            parts = ", ".join(f"stop:{max(0.0, min(1.0, (t - dom[0]) / span)):.4f} {css(sp)}"
                              for t, sp in new["stops"])
            bar.setStyleSheet(f"border: 1px solid #888; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {parts});")
            for k, (sw, tx) in enumerate(rows):
                sp = new["stops"][k][1]
                sw.setStyleSheet(f"background: {css(sp)}; border: 1px solid #888;")
                tx.setText(G.spec_text(sp))

        def change(k):
            spec = self._pick_color_spec(f"Farbe der Stufe {k + 1}")
            if spec is None:
                return
            new["stops"][k][1] = spec
            refresh()

        for k, (t, sp) in enumerate(stops):
            span = (dom[1] - dom[0]) or 1.0
            grid.addWidget(QLabel(f"{(t - dom[0]) / span * 100:.0f} %"), k, 0)
            sw = QLabel()
            sw.setFixedSize(40, 20)
            grid.addWidget(sw, k, 1)
            tx = QLabel()
            grid.addWidget(tx, k, 2)
            b = QPushButton("Farbe …")
            b.clicked.connect(lambda _c=False, kk=k: change(kk))
            grid.addWidget(b, k, 3)
            rows.append((sw, tx))
        refresh()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        changed = [k for k in range(len(stops)) if new["stops"][k][1] != stops[k][1]]
        if not changed:
            return
        n_st = len(stops)
        skipped = []

        def stops_of(_i, old):
            if len(old) != n_st:
                skipped.append(_i)
                return None
            return [(old[k][0], new["stops"][k][1] if k in changed else old[k][1]) for k in range(n_st)]
        res = self._vec_run(cv, it, lambda pg_: G.set_stops(pg_, idxs, stops_of), "Verlauf wird geändert …")
        if not res:
            return
        nref, _rest, _pl = res
        self._reselect(cv, nref, sorted({objsel.base_index(i) for i in idxs}))
        msg = f"Verlaufsfarben geändert ({len(changed)} Stufe(n))"
        if skipped:
            msg += f" – {len(skipped)} Verlauf/Verläufe mit anderer Stufenzahl unverändert"
        self.statusBar().showMessage(msg + " · Strg+Z", 10000)

    def _unit_free(self, u):
        """298: Einheit ist schon eine freie Form-Kontur (an kein Objekt gekoppelt)."""
        from . import cutshape
        k = u.get("key")
        return k in self.doc.sel_shape and self.doc.sel_rules.get(k) == cutshape.SHAPE_ONLY

    def _unit_desc(self, si, pi, u):
        """298/300: Form-Beschreibung (Seitenkoordinaten der Quelle) einer Schneidekontur-Einheit wie gezeichnet –
        Abstand und Ecken eingerechnet; Bézierkurven bleiben, wo es geht (ohne Abstand)."""
        from . import cutshape, objsel, vecedit as V
        k = u["key"]
        d0 = self.doc.sel_shape.get(k)
        off = abs(float(k[5] or 0.0)) if len(k) > 5 else 0.0
        if d0 is not None and not u.get("ring") and not u.get("member") and off < 0.005:
            g = u.get("area")
            if g is not None and cutshape.geom(d0) is not None and \
                    cutshape.geom(d0).symmetric_difference(g).area < max(1.0, g.area * 1e-3):
                return d0
        d = cutshape.to_desc(u["area"]) if u.get("area") is not None else None
        if d is None or off >= 0.005 or d0 is not None:
            return d
        objs = sorted(i for i in (u.get("objs") or ()) if isinstance(i, int))
        if len(objs) == 1:                                   # eine Fläche ohne Abstand: Kurven des Objekts
            try:
                path = self.doc.sources[si].path
                _s, one, _n = objsel.prepared_page(path, pi)
                pg = V.Page(one, objsel.raw_cached(path, pi))
                subs = V.object_subpaths(pg, objs[0])
                subs = subs[0] if isinstance(subs, tuple) else subs
                g = V.subpaths_geom(subs)
                if g is not None and g.symmetric_difference(u["area"]).area < max(1.0, u["area"].area * 1e-3):
                    return cutshape.with_bez(d, V.subs_to_tuple(subs))
            except Exception:
                pass
        return d

    def _detach_cuts(self, cv):
        """298: markierte Schneidekonturen von ihren Objekten lösen – je Einheit eine freie Form-Kontur (Abstand und
        Ecken eingerechnet, Name, Überfüllung, Kombination bleiben). Ein Rückgängig-Schritt."""
        from . import cutshape
        from .document import _uid
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        si, pi = it.ref.src, it.ref.index
        units = [u for u in self._expand_groups(si, pi, units) if u["kind"] == "sel" and not u.get("open")
                 and not self._unit_free(u)]
        if not units:
            self.statusBar().showMessage("Von Objekten lösen: keine an Objekte gekoppelte PrimeView-Schneidekontur "
                                         "markiert", 8000)
            return
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        all_units = self.doc.cut_units(si, pi)
        n = 0
        by_key = {}
        for u in units:
            by_key.setdefault(u["key"], []).append(u)
        for key, us in by_key.items():
            if key not in new_sel:
                continue
            mine = [x for x in all_units if x["kind"] == "sel" and x["key"] == key]
            whole = len(us) >= len(mine) or any(u.get("combo") for u in us)
            if whole and key in new_shapes and not any(u.get("ring") for u in us):
                new_sel[key] = cutshape.SHAPE_ONLY             # Form-Kontur: nur die Kopplung lösen
                n += len(us)
                continue
            descs = [self._unit_desc(si, pi, u) for u in us]
            descs = [d for d in descs if d is not None]
            if not descs:
                continue
            if whole:
                new_sel.pop(key, None)
                new_shapes.pop(key, None)
            else:
                rest = frozenset(new_sel[key]) - frozenset().union(*[frozenset(u.get("objs") or ()) for u in us])
                new_sel[key] = rest or cutshape.SHAPE_ONLY
            for d in descs:
                k2 = tuple(key[:5]) + (0.0, True, True, next(_uid)) + tuple(key[9:])
                new_sel[k2] = cutshape.SHAPE_ONLY
                new_shapes[k2] = d
                n += 1
        if not n:
            return
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                       "Schneidekonturen werden gelöst …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Von Objekten lösen fehlgeschlagen:\n{e}")
            return
        cv.clear_cut_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        self.statusBar().showMessage(f"{n} Schneidekontur(en) von den Objekten gelöst – sie bleiben jetzt beim "
                                     "Verschieben der Objekte stehen (Strg+Z)", 10000)

    def _cut_to_stroke(self, cv):
        """300: markierte Schneidekonturen in normale Konturen (Umriss-Linien, gedruckt) umwandeln – Linienstärke und
        Farbe wie im Dialog „Umriss“, Vorgabe schwarze Haarlinie; die Schneidekontur entfällt. Ein Rückgängig-Schritt."""
        from PySide6.QtWidgets import QDoubleSpinBox, QDialogButtonBox, QFormLayout, QPushButton
        from . import cutshape, vecedit as V, colors
        from .recolor_dialog import SpotPickDialog
        sel = cv.cut_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, units = sel
        si, pi, uid = it.ref.src, it.ref.index, it.ref.uid
        subs = []
        for u in self._expand_groups(si, pi, units):
            k = u.get("key")
            d = self.doc.sel_shape.get(k) if u["kind"] == "sel" else None
            if d is not None and cutshape.is_line(d) and len(d) > 2 and d[2]:
                subs += V.subs_from_tuple(d[2])                 # offene Linie mit Knoten
                continue
            if u["kind"] == "sel" and not u.get("open"):
                dd = self._unit_desc(si, pi, u)
                if dd is not None and len(dd) > 2 and dd[2]:
                    subs += [dict(sb, closed=True) for sb in V.subs_from_tuple(dd[2])]
                    continue
            ln = u.get("line")
            for ls in getattr(ln, "geoms", [ln]):
                if ls is None or ls.is_empty:
                    continue
                c = list(ls.coords)
                closed = len(c) > 2 and abs(c[0][0] - c[-1][0]) < 1e-6 and abs(c[0][1] - c[-1][1]) < 1e-6
                if closed:
                    c = c[:-1]
                subs.append({"nodes": [[float(x), float(y), None, None, "corner"] for x, y in c[:]], "closed": closed})
        subs = [sb for sb in subs if len(sb["nodes"]) >= 2]
        if not subs:
            self.statusBar().showMessage("In normale Kontur umwandeln: keine Linie gefunden", 8000)
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Schneidekontur → normale Kontur")
        lay = QFormLayout(dlg)
        info = QLabel(f"{len(units)} Schneidekontur(en) werden zu gedruckten Linien (eigene Objekte, obenauf); die "
                      "Schneidekontur entfällt.")
        info.setWordWrap(True)
        lay.addRow(info)
        sp = QDoubleSpinBox()
        sp.setRange(0.0, 1000.0)
        sp.setDecimals(3)
        sp.setSingleStep(0.05)
        sp.setSuffix(" mm")
        sp.setValue(0.0)
        sp.setToolTip("Linienstärke (0 = Haarlinie, die dünnste druckbare Linie)")
        lay.addRow("Linienstärke", sp)
        state = {"color": ("cmyk", (0.0, 0.0, 0.0, 1.0))}
        roww = QWidget()
        rl = QHBoxLayout(roww)
        rl.setContentsMargins(0, 0, 0, 0)
        sw = QLabel()
        sw.setFixedSize(40, 20)
        txt = QLabel("CMYK 0/0/0/100")
        bcol = QPushButton("Farbe …")
        rl.addWidget(sw)
        rl.addWidget(txt, 1)
        rl.addWidget(bcol)
        lay.addRow("Farbe", roww)

        def show_col():
            c = state["color"]
            if c[0] == "cmyk":
                rgb = colors.cmyk_to_rgb(*c[1])
            elif c[0] == "rgb":
                rgb = tuple(int(round(v * 255)) for v in c[1])
            elif c[0] == "gray":
                rgb = (int(round(c[1][0] * 255)),) * 3
            else:
                from . import objsel
                rgb = objsel._lab_rgb(c[2]) if c[2] else (230, 0, 126)
            sw.setStyleSheet(f"background: rgb{tuple(int(v) for v in rgb[:3])}; border: 1px solid #888;")

        def pick():
            d = SpotPickDialog(len(units), {"Kontur": len(units)}, self, manage_libs=self.spot_libraries,
                               last_name=self.settings.sel_spot_last, modes=True, init=None,
                               last_mode=getattr(self.settings, "sel_color_mode", "spot"),
                               recent=list(getattr(self.settings, "color_recent", []) or []),
                               picker=self.pick_page_color)
            d.setWindowTitle("Farbe der Kontur")
            if d.exec() != QDialog.Accepted:
                return
            dev = d.device()
            if dev is None:
                ch = d.choice()
                if ch is None:
                    return
                name, lab, _t = ch
                state["color"] = ("spot", name, lab, 1.0)
                txt.setText(name)
            else:
                state["color"] = dev
                txt.setText(d.device_text())
            show_col()
        bcol.clicked.connect(pick)
        show_col()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        lw = sp.value() / MM
        c = state["color"]
        stroke = (c[0], tuple(c[1])) if c[0] in ("cmyk", "rgb", "gray") else (c[0], c[1], tuple(c[2] or ()), c[3])
        ops = V.to_ops(subs)
        n_undo = len(self.doc._undo)
        # erst die Schneidekonturen entfernen, dann die Linien als Objekte anlegen
        shapes = {}
        new_sel, new_skip, file_items = self.doc.cut_removal(si, pi, [u["id"] for u in units], shapes=shapes)
        nb, nm = self._bleed_after_removal(si, pi, new_sel, skip=new_skip, drop_file=file_items)
        if nb is None:
            nb, nm = dict(self.doc.page_bleed), dict(self.doc.page_bleed_mode)
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, bleed=nb, skip=new_skip, progress=prog,
                                                           mode=nm, shapes=shapes), "Konturen werden umgewandelt …")
            if file_items:
                cur = self.doc.pages[self.doc.find(uid)]
                self._busy(lambda prog: self.doc.delete_objects(cur, file_items, prog), "Konturen werden umgewandelt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"In normale Kontur umwandeln fehlgeschlagen:\n{e}")
            return
        cv.clear_cut_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        it2 = next((x for x in cv.items if x.ref.uid == uid), None)
        if it2 is None:
            return
        res = self._vec_run(cv, it2, lambda pg: V.append_shape(pg, ops, None, stroke, lw),
                            "Konturen werden umgewandelt …")
        if not res:
            return
        try:
            self.doc.squash_undo(n_undo)
        except Exception:
            pass
        nref, rest, _pl = res
        if rest and rest[0]:
            self._reselect(cv, nref, rest[0])
        self.statusBar().showMessage(f"{len(units)} Schneidekontur(en) in eine normale Kontur umgewandelt "
                                     f"({'Haarlinie' if lw <= 0 else f'{sp.value():.2f} mm'}) – markiert (Strg+Z)"
                                     .replace(".", ","), 10000)

    def _unit_targets(self, it, units):
        """Markierte Schneidekonturen (cut_units) → Ziele wie `_cut_targets` (für „Schneidekontur bearbeiten“)."""
        si, pi = it.ref.src, it.ref.index
        units = self._expand_groups(si, pi, units)
        dks = {u["key"] for u in units if u["kind"] == "color"}
        try:
            color = [(dk, tgt, g) for dk, tgt, g in self.doc.color_cuts(si, pi) if dk in dks] if dks else []
        except Exception:
            color = []
        return {"sel": sorted({u["key"] for u in units if u["kind"] == "sel"}, key=repr), "color": color,
                "file": sorted({u["key"] for u in units if u["kind"] == "file"}),
                "file_items": [u["item"] for u in units if u["kind"] == "file"]}

    def _editable_shape(self, tg):
        """Schlüssel der einen Form-Kontur, deren Punkte sich bearbeiten lassen (ein Vieleck ohne Löcher), sonst None."""
        from . import cutshape
        keys = [k for k in tg["sel"] if k in self.doc.sel_shape]
        if len(keys) != 1 or tg["color"] or tg["file"]:
            return None
        d = self.doc.sel_shape[keys[0]]
        if not d or len(d[1]) != 1 or d[1][0][1] or len(d[1][0][0]) > 400:
            return None
        return keys[0]

    def _cut_more_actions(self, m, cv, it, tg):
        """„Flex-cut-Kontur hinzufügen“ (PrimeView-Konturen) und „In PrimeView-Schneidekontur umwandeln“ (Linien der
        Datei) – im Untermenü „Schneidekontur“ der Objektauswahl und im Menü der Schneidekonturen (310)."""
        if tg["file"]:
            items = tg.get("file_items") or tg["file"]
            m.addAction(f"In PrimeView-Schneidekontur umwandeln ({len(items)})",
                        lambda: self._convert_file_cuts(cv, it, items))
        kiss = [k for k in tg["sel"] if not recolor.is_flex_name(k[3])
                and not cutshape_is_line(self.doc.sel_shape.get(k))]
        if kiss:                                             # 269
            m.addAction(f"Flex-cut-Kontur hinzufügen ({recolor.flex_default()}) …",
                        lambda: self._add_flex(cv, it, kiss))

    def _add_flex(self, cv, it, keys):
        """269: zu den markierten Kiss-cut-Konturen gekoppelte Flex-cut-Konturen mit einstellbarem Abstand anlegen."""
        from PySide6.QtWidgets import QDoubleSpinBox, QDialogButtonBox
        if not self.doc or self.doc.find(it.ref.uid) < 0:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Flex-cut-Kontur hinzufügen")
        lay = QVBoxLayout(dlg)
        lab = QLabel(f"Zu {len(keys)} Kiss-cut-Kontur(en) je eine Flex-cut-Kontur („{recolor.flex_default()}“) "
                     "anlegen. Sie wandert mit der Kiss-cut-Kontur (verschieben, Form, Abstand) und lässt sich einzeln "
                     "entfernen. Überlappende Flex-cut-Konturen werden beim Schreiben verschmolzen (kein doppelter "
                     "Schnitt).")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        row = QHBoxLayout()
        row.addWidget(QLabel("Abstand zur Kiss-cut-Kontur (+ außen, − innen):"))
        sp = QDoubleSpinBox()
        sp.setRange(-50.0, 100.0)
        sp.setDecimals(1)
        sp.setSuffix(" mm")
        sp.setValue(float(getattr(self.settings, "flex_off_mm", 3.0)))
        row.addWidget(sp)
        lay.addLayout(row)
        cr = QCheckBox("Ecken abrunden")
        cr.setChecked(bool(getattr(self.settings, "flex_round", True)))
        lay.addWidget(cr)
        warn = QLabel("⚠ Abstand 0: die Flex-cut-Kontur liegt genau auf der Kiss-cut-Kontur – doppelter Schnitt.")
        warn.setWordWrap(True)
        lay.addWidget(warn)
        note = QLabel(self._flex_warn_text())
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)

        def upd(_v=None):
            warn.setVisible(abs(sp.value()) < 0.05)
            cr.setEnabled(abs(sp.value()) >= 0.05)
        sp.valueChanged.connect(upd)
        upd()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        delta = round(float(sp.value()), 1)
        self.settings.flex_off_mm = delta
        self.settings.flex_round = cr.isChecked()
        self.settings.save()
        name, lab_ = self._shape_target(recolor.CUT, "flex")
        self._pages_before = list(self.doc.pages)
        try:
            n = self._busy(lambda prog: self.doc.add_flex_companions(keys, delta, cr.isChecked(), name, lab_, prog),
                           "Flex-cut-Konturen werden erzeugt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Flex-cut-Kontur hinzufügen fehlgeschlagen:\n{e}")
            return
        if not n:
            self.statusBar().showMessage("Keine Flex-cut-Kontur erzeugt", 6000)
            return
        cv.clear_cut_selection()
        cv.clear_obj_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        self.statusBar().showMessage(f"{n} Flex-cut-Kontur(en) „{name}“ mit {self._mm(delta)} mm Abstand angelegt – "
                                     "gekoppelt an die Kiss-cut-Kontur (Strg+Z)", 10000)

    # ---- Vektorobjekte bearbeiten (seit 1.12.0): Anordnen 153, Ausrichten 152, Formen 151, Knoten 148 ----------
    ALIGN_TEXT = (("left", "Links ausrichten", "L"), ("right", "Rechts ausrichten", "R"),
                  ("top", "Oben ausrichten", "T"), ("bottom", "Unten ausrichten", "B"),
                  ("vcenter", "Mittelpunkte vertikal ausrichten", "C"),
                  ("hcenter", "Mittelpunkte horizontal ausrichten", "E"),
                  ("page", "Auf Seite zentrieren", "P"))
    DIST_TEXT = (("dist_h", "Horizontal verteilen (gleiche Abstände)"), ("dist_v", "Vertikal verteilen (gleiche Abstände)"),
                 ("dist_hc", "Mittelpunkte horizontal verteilen"), ("dist_vc", "Mittelpunkte vertikal verteilen"))
    ARRANGE_TEXT = (("front", "Nach ganz vorne", "Umschalt+Bild↑"), ("forward", "Eine Ebene nach vorne", "Strg+Bild↑"),
                    ("backward", "Eine Ebene nach hinten", "Strg+Bild↓"), ("back", "Nach ganz hinten", "Umschalt+Bild↓"))

    BOX_FIT_TEXT = (("keep", "Lage und Größe beibehalten"), ("fit", "Proportional einpassen (ganz sichtbar)"),
                    ("fill", "Rahmen proportional füllen"), ("center", "Nur zentrieren"))

    def _box_target(self, cv, po, base):
        """(Behälter, Inhalte) für „In Behälter legen“ (216): Behälter = zuletzt angeklicktes Objekt (Fläche/Kontur),
        Inhalte = die übrigen markierten Objekte; sonst (None, Grund)."""
        from . import objsel, vecedit as V
        last = cv.obj_last() if cv is not None else None
        last = objsel.base_index(last) if last is not None else None
        if last is None or last not in base:
            return None, "Behälter zuletzt anklicken (Umschalt+Klick)"
        if po.objs[last].kind not in V.SHAPEABLE:
            return None, "das zuletzt angeklickte Objekt ist keine Fläche bzw. Kontur"
        items = [b for b in base if b != last]
        if not items:
            return None, "Inhalt und Behälter markieren, Behälter zuletzt anklicken"
        if any(po.objs[b].kind not in V.MOVABLE for b in items):
            return None, "Inhalt: nur Flächen, Konturen, Bilder und Verläufe"
        return last, items

    def _box_menu(self, m, cv, it, po, base):
        """Untermenü „Behälter“ (210/216, wie PowerClip): Objekte in eine Fläche/Kontur legen, einpassen, entnehmen."""
        bm = m.addMenu("Behälter")
        bm.setToolTipsVisible(True)
        cont, why = self._box_target(cv, po, base)
        a = bm.addAction("In Behälter legen\tStrg+Alt+P", lambda: self._box_put(cv))
        a.setEnabled(cont is not None)
        a.setToolTip("Inhalt markieren, den Behälter (Fläche/Kontur) zuletzt anklicken: der Inhalt wird mit der Form "
                     "beschnitten, die Form bleibt als Hintergrund, ihre Kontur liegt obenauf; alles wird gruppiert"
                     + ("" if cont is not None else f"\n– {why}"))
        boxed = self._boxed(it, base)
        frames = [] if boxed else self._frames(it, base)           # 210 Stufe 2: fremde Bildrahmen
        part = bool(boxed) or bool(frames) or self._box_member(it, base)
        a = bm.addAction("Inhalt bearbeiten\tDoppelklick", lambda: self._box_edit_start(cv))
        a.setEnabled(part)
        a.setToolTip("Inhalt im Behälter verschieben, skalieren, drehen – der Rahmen bleibt stehen, die übrige Seite "
                     "wird abgeblendet; Esc beendet. Geht auch mit Bildrahmen aus Canva, InDesign oder Illustrator "
                     "(ein Bild mit einer Beschneidung – wird dabei als Behälter übernommen)")
        if frames:
            a = bm.addAction(f"Bildrahmen als Behälter übernehmen ({len(frames)})", lambda: self._box_adopt(cv))
            a.setToolTip("Bilder, die in der Datei mit einem Beschneidungspfad (Bildrahmen, Maske) liegen, in Behälter "
                         "von PrimeView umwandeln – sieht gleich aus, lässt sich danach wie ein eigener Behälter "
                         "bearbeiten, einpassen, entnehmen und zuschneiden")
        ok = bool(boxed) or bool(frames)
        fm = bm.addMenu("Inhalt einpassen")
        for how, text in self.BOX_FIT_TEXT[1:]:
            fm.addAction(text, lambda h=how: self._box_refit(cv, h)).setEnabled(ok)
        fm.setEnabled(ok)
        a = bm.addAction("Inhalt entnehmen", lambda: self._box_out(cv))
        a.setEnabled(ok)
        a.setToolTip("Inhalt wieder ohne Beschneidung auf die Seite legen (Kontur-Kopie entfällt, Gruppe wird gelöst)")
        a = bm.addAction("Bild auf Behälter zuschneiden", lambda: self._box_crop(cv))      # 231
        a.setEnabled(ok)
        a.setToolTip("Bilder im Behälter auf das Rechteck um den Behälter zuschneiden: Pixel außerhalb werden aus der "
                     "Datei entfernt (Datei kleiner), Lage und Beschneidung bleiben; innerhalb des Rechtecks bleibt das "
                     "Bild vollständig (weiter von der Behälterform ausgeblendet)")
        bm.addSeparator()
        sm = bm.addMenu("Beim Hineinlegen")
        self._menu_radio(sm, self.BOX_FIT_TEXT, getattr(self.settings, "box_fit", "keep"), self._set_box_fit)
        sm.addSeparator()
        self._menu_check(sm, "Behälterform entfernen (nur Beschneidung)", bool(getattr(self.settings, "box_drop", False)),
                         self._set_box_drop)            # 215: unsichtbarer Behälter

    def _set_box_fit(self, how):
        self.settings.box_fit = how
        self.settings.save()

    def _set_box_drop(self, on):
        self.settings.box_drop = bool(on)
        self.settings.save()

    def _box_page(self, it):
        from . import objsel, vecedit as V
        path = self.doc.sources[it.ref.src].path
        src, one, _n = objsel.prepared_page(path, it.ref.index)
        return V.Page(one, objsel.raw_cached(path, it.ref.index)), (one, src)

    @staticmethod
    def _close_quiet(objs):
        for x in objs:
            try:
                x.close()
            except Exception:
                pass

    def _boxed(self, it, base):
        """Markierte Objekte, die als Inhalt in einem Behälter liegen (Nummern)."""
        from . import vecedit as V
        try:
            pg, keep = self._box_page(it)
            try:
                return V.boxed_many(pg, [b for b in base if 0 <= b < len(pg.objs)])      # 286: ein Durchlauf
            finally:
                self._close_quiet(keep)
        except Exception:
            return []

    def _box_squash(self, n0):
        """Übernahme eines Bildrahmens und die folgende Behälter-Aktion = ein Rückgängig-Schritt."""
        try:
            if self.doc and len(self.doc._undo) > n0 + 1:
                self.doc.squash_undo(n0)
        except Exception:
            pass

    def _frames(self, it, base):
        """210 Stufe 2: markierte Bilder in einem einfachen fremden Bildrahmen (Nummern)."""
        from . import vecedit as V
        try:
            pg, keep = self._box_page(it)
            try:
                return V.clip_frames(pg, [b for b in base if 0 <= b < len(pg.objs)])
            finally:
                self._close_quiet(keep)
        except Exception:
            return []

    def _box_struct(self, it, pg):
        """Behälter der Seite: [{"contents", "strokes", "container"}] – Behälterform wie bei „Inhalt einpassen“: das
        oberste Vektorobjekt der Behältergruppe unter dem ersten Inhalt (ohne Gruppe bzw. 215: keine)."""
        from . import groups, vecedit as V
        tree = V.box_tree(pg)
        og = self.doc.groups_of(it.ref.src, it.ref.index)[0] if self.doc else ()
        for b in tree:
            b["container"] = None
            if not og:
                continue
            gid = groups.direct_of(og, b["contents"][0])
            if gid is None:
                continue
            first = min(b["contents"])
            cand = [x for x in groups.leaves(og, gid) if isinstance(x, int) and 0 <= x < first
                    and x not in b["strokes"] and pg.objs[x].kind in V.SHAPEABLE]
            if cand:
                b["container"] = max(cand)
        return tree

    def _box_tree_of(self, it):
        """210 Stufe 2 (6): Behälter der Seite für den Objektmanager (zwischengespeichert; ohne /PVbox in der Seite
        wird der Inhalt gar nicht erst gelesen)."""
        import pikepdf
        from . import objsel, vecedit as V
        if not self.doc:
            return []
        try:
            og = repr(self.doc.groups_of(it.ref.src, it.ref.index)[0])
        except Exception:
            og = ""
        key = (it.ref.uid, it.ref.src, it.ref.index, getattr(self.doc, "gen", None), og)
        c = getattr(self, "_box_tree_cache", None)
        if c is not None and c[0] == key:
            return c[1]
        tree = []
        try:
            path = self.doc.sources[it.ref.src].path
            src, one, _n = objsel.prepared_page(path, it.ref.index)
            try:
                res = one.pages[0].obj.get("/Resources")
                egs = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
                if isinstance(egs, pikepdf.Dictionary) and V.BOX_GS in egs:
                    pg = V.Page(one, objsel.raw_cached(path, it.ref.index))
                    tree = self._box_struct(it, pg)
            finally:
                self._close_quiet((one, src))
        except Exception:
            tree = []
        self._box_tree_cache = (key, tree)
        return tree

    def _box_member(self, it, base):
        """Gehört eines der Objekte zu einem Behälter (Inhalt, Behälterform, Kontur-Kopie)?"""
        bs = set(base)
        return any(bs & (set(b["contents"]) | set(b["strokes"]) | {b["container"]}) for b in self._box_tree_of(it))

    def _box_hit(self, cv, it, b):
        """Doppelklick (210 Stufe 2): Objekt b gehört zu einem Behälter oder ist ein Bild in einem fremden Bildrahmen."""
        if not self.doc or getattr(self.doc, "viewer", False):
            return False
        return self._box_member(it, [b]) or bool(self._frames(it, [b]))

    def _box_adopt(self, cv=None, quiet=False):
        """Markierte Bilder in einfachen fremden Bildrahmen als Behälter übernehmen; True, wenn übernommen."""
        cv = cv or self.active
        if cv is None or self._locked_refuse(cv):
            return False
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return False
        from . import fitpage, objsel, vecedit as V
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        frames = self._frames(it, base)
        if not frames:
            self.statusBar().showMessage("Bildrahmen übernehmen: kein Bild in einem einfachen Bildrahmen markiert "
                                         "(ein Bild mit genau einer Beschneidung, die nur dieses Bild betrifft)", 8000)
            return False
        r = self._vec_run(cv, it, lambda pg: V.adopt_clip(pg, frames), "Bildrahmen wird als Behälter übernommen …")
        if not r:
            return False
        nref, rest, pl = r
        keep = {j for j in (fitpage.remap_index(i, pl) for i in base) if isinstance(j, int)} | set(rest[0])
        self._reselect(cv, nref, keep)
        if not quiet:
            self.statusBar().showMessage(f"{len(rest[0])} Bildrahmen als Behälter übernommen – Doppelklick bearbeitet "
                                         "den Inhalt, Strg+Z nimmt es zurück", 10000)
        return True

    def _box_edit_start(self, cv=None, uid=None, b=None):
        """210 Stufe 2 (3): Inhalt im Behälter bearbeiten – nur die Inhalte sind wählbar, die Seite außerhalb des
        Rahmens wird abgeblendet; Verschieben/Skalieren/Drehen verändert nur den Inhalt. Esc beendet."""
        cv = cv or self.active
        if cv is None or not self.doc or self._locked_refuse(cv):
            return
        from . import objsel
        if uid is not None:
            it0 = cv._item_by_uid(uid)
            if it0 is None:
                return
            if not self._obj_tool():
                self.a_select.setChecked(True)
            cv.set_obj_selection(it0, {b})
        sel = cv.obj_selection()
        if sel is None:
            return
        it, po, idxs = sel
        base = set(objsel.base_index(i) for i in idxs)
        n0 = len(self.doc._undo)
        try:
            pg, keep = self._box_page(it)
            try:
                box = next((bx for bx in self._box_struct(it, pg)
                            if base & (set(bx["contents"]) | set(bx["strokes"]) | {bx["container"]})), None)
            finally:
                self._close_quiet(keep)
        except Exception:
            box = None
        frames = self._frames(it, sorted(base)) if box is None else []
        if box is None and frames:
            cv.set_obj_selection(it, {min(frames)})
            if not self._box_adopt(cv, quiet=True):
                return
            sel = cv.obj_selection()
            if sel is None:
                return
            it, po, idxs = sel
            base = set(objsel.base_index(i) for i in idxs)
            pg, keep = self._box_page(it)
            try:
                box = next((bx for bx in self._box_struct(it, pg) if base & set(bx["contents"])), None)
            finally:
                self._close_quiet(keep)
        if box is None:
            self.statusBar().showMessage("Inhalt bearbeiten: kein Behälter bzw. einfacher Bildrahmen markiert", 8000)
            return
        self._box_edit_show(cv, it, box["contents"])
        self.statusBar().showMessage(
            "Inhalt bearbeiten: Inhalt verschieben, skalieren, drehen – der Rahmen bleibt stehen"
            + (" (Bildrahmen als Behälter übernommen)" if len(self.doc._undo) > n0 else "")
            + " · Esc oder Klick daneben beendet", 15000)

    def _box_edit_show(self, cv, it, members, select=None):
        from . import vecedit as V
        members = sorted(members)
        _po, mapper = cv.obj_context(it)
        hole, frames = [], []
        pg, keep = self._box_page(it)
        try:
            for i in members:
                inf = V.box_info(pg, i) if 0 <= i < len(pg.objs) else None
                if inf is not None and not hole:
                    hole = inf[0]
                frames.append(inf[1] if inf is not None and inf[1] else [])
        finally:
            self._close_quiet(keep)

        def md(pts):
            return [tuple(mapper(p)) for p in pts]
        cv.set_box_edit(it, members, [md(p) for p in hole], [md(f) for f in frames])
        cv.set_obj_selection(it, set(select if select is not None else members))
        self._update_actions()

    def _box_edit_finish(self, cv):
        """Esc: Inhalt bearbeiten beenden, die ganze Behältergruppe markieren."""
        be = cv._box_edit
        if be is None:
            return
        members, uid = set(be["members"]), be["uid"]
        cv.end_box_edit()
        it = cv._item_by_uid(uid)
        if it is not None and members:
            try:
                po, _m = cv.obj_context(it)
                cv.set_obj_selection(it, cv.expand_obj_groups(it, po, members))
            except Exception:
                pass
        self.statusBar().showMessage("Inhalt bearbeiten beendet", 4000)
        self._update_actions()

    def _box_put(self, cv=None):
        cv = cv or self.active
        if cv is None or self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import groups, objsel, vecedit as V
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        cont, items = self._box_target(cv, po, base)
        if cont is None:
            self.statusBar().showMessage(f"In Behälter legen: {items}", 8000)
            return
        fit = getattr(self.settings, "box_fit", "keep")
        drop = bool(getattr(self.settings, "box_drop", False))
        n_undo = len(self.doc._undo)
        r = self._vec_run(cv, it, lambda pg: V.clip_into(pg, items, cont, fit, drop),
                          "Inhalt wird in den Behälter gelegt …")
        if not r:
            return
        nref, rest, _pl = r
        new = rest[0]
        og = self.doc.groups_of(nref.src, nref.index)[0]
        og2, gid = groups.group(og, set(new))
        if gid is not None:
            self.doc.set_groups(nref.src, nref.index, obj=og2)
            self.doc.squash_undo(n_undo)
        self._reselect(cv, nref, new)
        self.statusBar().showMessage(f"{len(items)} Objekt(e) im Behälter" + (" (nur Beschneidung, Behälterform entfernt)"
                                     if drop else "") + (" – gruppiert" if gid is not None else "")
                                     + " · „Behälter › Inhalt entnehmen“ holt sie wieder heraus, Strg+Z nimmt es zurück",
                                     10000)

    def _box_sel(self, cv):
        """(Seite, Elemente der Behältergruppe, Gruppe) zur Auswahl oder None."""
        sel = cv.obj_selection() if cv is not None else None
        if sel is None or not self.doc:
            return None
        from . import groups, objsel
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        boxed = self._boxed(it, base)
        if not boxed and self._frames(it, base):           # 210 Stufe 2: fremden Bildrahmen erst übernehmen
            if self._box_adopt(cv, quiet=True):
                sel = cv.obj_selection()
                if sel is None:
                    return None
                it, po, idxs = sel
                base = sorted({objsel.base_index(i) for i in idxs})
                boxed = self._boxed(it, base)
        if not boxed:
            self.statusBar().showMessage("Behälter: kein Inhalt eines Behälters markiert", 8000)
            return None
        og = self.doc.groups_of(it.ref.src, it.ref.index)[0]
        gid = groups.direct_of(og, boxed[0]) if og else None
        mem = set(base) | (set(groups.leaves(og, gid)) if gid is not None else set())
        return it, sorted(mem), gid

    def _box_crop(self, cv=None):
        n0 = len(self.doc._undo) if self.doc else 0
        try:
            return self._box_crop_core(cv)
        finally:
            self._box_squash(n0)

    def _box_crop_core(self, cv=None):
        """231: Bilder eines Behälters auf das Rechteck um den Behälter zuschneiden (= 210 (7) „Pixel außerhalb
        verwerfen“) – neues, kleineres Bild an derselben Stelle, Beschneidung bleibt, ohne Transparenz."""
        cv = cv or self.active
        if cv is None or self._locked_refuse(cv):
            return
        bs = self._box_sel(cv)
        if bs is None:
            return
        from . import imgedit, upscale
        it, mem, _gid = bs
        po = cv.obj_context(it)[0]
        boxes, skipped = {}, {}
        for b in mem:
            o = po.objs[b] if 0 <= b < len(po.objs) else None
            if o is None or o.kind != "image":
                continue
            if not o.px or not o.xname:
                skipped["Inline-Bild"] = skipped.get("Inline-Bild", 0) + 1
                continue
            if sum(1 for p_ in po.objs if p_.kind == "image" and p_.xname == o.xname) > 1:
                skipped["Bild mehrfach auf der Seite"] = skipped.get("Bild mehrfach auf der Seite", 0) + 1
                continue
            vis = self._visible_part(o)
            if not vis:
                skipped["ragt nicht über den Behälter"] = skipped.get("ragt nicht über den Behälter", 0) + 1
                continue
            w, h = o.px
            u0, v0, u1, v1 = vis[:4]
            box = (max(0, int(math.floor(u0 * w)) - 1), max(0, int(math.floor(v0 * h)) - 1),
                   min(w, int(math.ceil(u1 * w)) + 1), min(h, int(math.ceil(v1 * h)) + 1))
            if (box[2] - box[0]) * (box[3] - box[1]) >= 0.995 * w * h:
                skipped["ragt nicht über den Behälter"] = skipped.get("ragt nicht über den Behälter", 0) + 1
                continue
            boxes[b] = box
        if not boxes:
            self.statusBar().showMessage("Bild auf Behälter zuschneiden: nichts zu tun"
                                         + (f" ({self._skip_text(skipped)})" if skipped else ""), 8000)
            return

        def fn(x, pdf, oi, _n, _total):
            upscale.normalize(x)
            info = upscale.Info(x)
            if not info.ok:
                raise ValueError(info.reason)
            if not imgedit.crop_placed(pdf, x, boxes[oi], upscale.read_pixels, upscale.write_image, info,
                                       upscale.JPEG_KEEP):
                raise ValueError("nicht zugeschnitten")
            w0, h0 = boxes[oi][2] - boxes[oi][0], boxes[oi][3] - boxes[oi][1]
            return f"{w0} × {h0} px"
        ref = it.ref
        self._pages_before = list(self.doc.pages)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done, sk2, notes, ois, nsi = self.doc.edit_images(ref, sorted(boxes), fn, "zuschnitt_")
            for oi in ois:                          # Anpassungen bezogen sich auf das alte Bild
                self.doc.img_adjust.pop((nsi, 0, oi), None)
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Bild auf Behälter zuschneiden fehlgeschlagen:\n{e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        for k, v in sk2.items():
            skipped[k] = skipped.get(k, 0) + v
        if not done:
            self._pages_before = None
            self.statusBar().showMessage("Bild auf Behälter zuschneiden: nichts geändert"
                                         + (f" ({self._skip_text(skipped)})" if skipped else ""), 8000)
            return
        self._reset_renders()
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        self._reselect(cv, self.doc.pages[self.doc.find(ref.uid)], mem)
        self.statusBar().showMessage(f"{done} Bild(er) auf den Behälter zugeschnitten ({', '.join(notes)})"
                                     + (f" · {self._skip_text(skipped)}" if skipped else "") + " – Strg+Z", 10000)

    def _box_out(self, cv=None):
        n0 = len(self.doc._undo) if self.doc else 0
        try:
            return self._box_out_core(cv)
        finally:
            self._box_squash(n0)

    def _box_out_core(self, cv=None):
        cv = cv or self.active
        if cv is None or self._locked_refuse(cv):
            return
        bs = self._box_sel(cv)
        if bs is None:
            return
        from . import groups, vecedit as V
        it, mem, gid = bs
        n_undo = len(self.doc._undo)
        r = self._vec_run(cv, it, lambda pg: V.unclip(pg, mem), "Inhalt wird entnommen …")
        if not r:
            return
        nref, rest, pl = r
        new = rest[0]
        og = self.doc.groups_of(nref.src, nref.index)[0]
        if og and gid is not None:
            t = groups.direct_of(og, new[0])
            if t is not None:
                self.doc.set_groups(nref.src, nref.index, obj=groups.ungroup(og, [t], False))
                self.doc.squash_undo(n_undo)
        self._reselect(cv, nref, new)
        self.statusBar().showMessage(f"Inhalt entnommen ({len(new)} Objekt(e)) – Strg+Z nimmt es zurück", 8000)

    def _box_refit(self, cv, how):
        n0 = len(self.doc._undo) if self.doc else 0
        try:
            return self._box_refit_core(cv, how)
        finally:
            self._box_squash(n0)

    def _box_refit_core(self, cv, how):
        if cv is None or self._locked_refuse(cv):
            return
        bs = self._box_sel(cv)
        if bs is None:
            return
        from . import groups, vecedit as V
        it, mem, gid = bs
        n_undo = len(self.doc._undo)
        r = self._vec_run(cv, it, lambda pg: V.refit(pg, mem, how), "Inhalt wird eingepasst …")
        if not r:
            return
        nref, rest, _pl = r
        og = self.doc.groups_of(nref.src, nref.index)[0]      # Kontur-Kopie ist neu: Gruppe neu bilden
        probe = (rest[0][1] if len(rest[0]) > 1 else rest[0][0]) if rest[0] else None
        t = groups.direct_of(og, probe) if og and probe is not None else None
        if t is not None:
            og = groups.ungroup(og, [t], False)
        og2, gid2 = groups.group(og, set(rest[0]))
        if gid2 is not None:
            self.doc.set_groups(nref.src, nref.index, obj=og2)
            self.doc.squash_undo(n_undo)
        self._reselect(cv, nref, rest[0])
        self.statusBar().showMessage(f"Inhalt: {dict(self.BOX_FIT_TEXT)[how]} – Strg+Z nimmt es zurück", 8000)

    def _menu_radio(self, menu, items, current, slot):
        """Auswahlgruppe im Menü, die das Menü beim Umschalten nicht schließt (219)."""
        from PySide6.QtWidgets import QButtonGroup, QRadioButton, QWidgetAction
        grp = QButtonGroup(menu)
        for key, text in items:
            wa = QWidgetAction(menu)
            rb = QRadioButton(text)
            rb.setChecked(key == current)
            rb.setStyleSheet("QRadioButton { padding: 4px 12px 4px 8px; }")
            rb.toggled.connect(lambda on, k=key: slot(k) if on else None)
            grp.addButton(rb)
            wa.setDefaultWidget(rb)
            menu.addAction(wa)
        return grp

    def _menu_check(self, menu, text, checked, slot):
        """Ankreuzfeld im Menü, das das Menü beim Umschalten nicht schließt (214); der nächste Klick schließt es."""
        from PySide6.QtWidgets import QCheckBox, QWidgetAction
        wa = QWidgetAction(menu)
        cb = QCheckBox(text)
        cb.setChecked(checked)
        cb.setStyleSheet("QCheckBox { padding: 4px 12px 4px 8px; }")
        cb.toggled.connect(slot)
        wa.setDefaultWidget(cb)
        menu.addAction(wa)
        return cb

    def _shape_menus(self, m, cv, it, po, idxs):
        """Untermenüs Formen / Ecken / Behälter der Objektauswahl."""
        from . import objsel, vecedit as V
        base = sorted({objsel.base_index(i) for i in idxs})
        kinds = {po.objs[b].kind for b in base}
        shape_ok = len(base) >= 2 and kinds <= set(V.SHAPEABLE)
        sm = m.addMenu("Formen")
        for op in (V.WELD, V.TRIM, V.INTERSECT, V.EXCLUDE, V.FRONT_MINUS, V.BACK_MINUS, V.DIVIDE):
            a = sm.addAction(V.OP_NAMES[op], lambda o=op: self._shape_op(cv, o))
            a.setEnabled(shape_ok or (op == V.WELD and len(base) == 1 and kinds <= {"fill", "both"}))
            if op == V.WELD:
                a.setToolTip("Mehrere Objekte: zu einem verschmelzen · ein Objekt: Überlappungen darin entfernen")
        a = sm.addAction("Überlappungen entfernen", lambda: self._remove_overlaps(cv))                    # 328
        a.setEnabled(bool(kinds & {"fill", "both"}) and kinds <= set(V.SHAPEABLE))
        a.setToolTip("Je Objekt die Überlappungen innerhalb entfernen (z. B. Buchstaben variabler Schriften aus "
                     "übereinanderliegenden Teilen) – die Objekte bleiben getrennt, Farbe und Kontur bleiben")
        a = sm.addAction("Aneinanderstoßende verschmelzen (Fugen schließen) …", lambda: self._weld_gap(cv))   # 236
        a.setEnabled(len(base) >= 1 and kinds <= set(V.SHAPEABLE))     # auch EIN Objekt (QR-Code als ein Pfad)
        a.setToolTip("Wie „Verschmelzen“, schließt dabei schmale Fugen zwischen aneinanderstoßenden Flächen (z. B. "
                     "QR-Code-Module mit Rundungsfugen) – ein Pfad statt vieler Teile")
        a = sm.addAction(V.COLOR_AREAS_NAME, lambda: self._color_areas(cv))                              # 240
        a.setEnabled(len(base) >= 1 and kinds <= set(V.SHAPEABLE))
        a.setToolTip("In einem Schritt: 1. Linien in Objekte umwandeln, 2. weiße Flächen ausstanzen, 3. gleichfarbige "
                     "Elemente verschmelzen – je Farbe ein Objekt, Aussehen unverändert (verdeckte Teile werden "
                     "beschnitten). Die Spotfarbe „Weiß“ wird nicht ausgestanzt.")
        sm.addSeparator()
        self._menu_check(sm, "Ausgangsobjekte behalten", bool(getattr(self.settings, "shape_keep", False)),
                         self._set_shape_keep)          # 214: Menü bleibt nach dem Umschalten offen
        sm.setToolTipsVisible(True)
        if not shape_ok:
            sm.setToolTip("Mindestens zwei Flächen bzw. Konturen markieren (keine Bilder, Verläufe, Text ohne Kurven)")
        cm = m.addMenu("Ecken")
        for kind, text in (("round", "Ecken abrunden …"), ("scallop", "Ecken mit Kerbe …"),
                           ("chamfer", "Ecken abschrägen (Fase) …")):
            a = cm.addAction(text, lambda k=kind: self._corner_objects(cv, k))
            a.setEnabled(bool(base) and kinds <= set(V.SHAPEABLE))
        cm.addSeparator()
        a = cm.addAction("Rundungen schärfen …", lambda: self._subs_tool(cv, "sharpen"))
        a.setEnabled(bool(base) and kinds <= set(V.SHAPEABLE))
        a = cm.addAction("Glätten / Knoten reduzieren …", lambda: self._subs_tool(cv, "smooth"))
        a.setEnabled(bool(base) and kinds <= set(V.SHAPEABLE))
        self._box_menu(m, cv, it, po, base)

    def _align_menu(self, m, cv, n_units):
        al = m.addMenu("Ausrichten und verteilen")
        for how, text, key in self.ALIGN_TEXT:
            al.addAction(f"{text}\t{key}", lambda h=how: self._align(cv, h))
        al.addSeparator()
        for how, text in self.DIST_TEXT:
            a = al.addAction(text, lambda h=how: self._align(cv, h))
            a.setEnabled(n_units >= 3)
        sl = getattr(cv, "_sel_last", None)                   # 265: Bezug Seite per Klick auf den Seitenrand
        if sl is not None and sl[0] == "page":
            al.addSeparator()
            a = al.addAction("Bezug: Seite (Klick auf den Seitenrand)")
            a.setEnabled(False)
        return al

    def _arrange_menu(self, m, cv, it, po, idxs):
        """310: Untermenü „Anordnen und transformieren“ – Stapelfolge, Ausrichten, Spiegeln, Drehung, Kopieren in Reihe."""
        am = m.addMenu("Anordnen und transformieren")
        for how, text, key in self.ARRANGE_TEXT:
            am.addAction(f"{text}\t{key}", lambda h=how: self._arrange(cv, h))
        am.addSeparator()
        self._align_menu(am, cv, len(self._align_units(cv, it, po, idxs)[0]))
        am.addSeparator()
        am.addAction("Horizontal spiegeln\tStrg+Umschalt+H", lambda: self._mirror(cv, True, False))      # 260
        am.addAction("Vertikal spiegeln\tStrg+Umschalt+V", lambda: self._mirror(cv, False, False))
        am.addAction("Horizontal spiegeln mit Kopie", lambda: self._mirror(cv, True, True))
        am.addAction("Vertikal spiegeln mit Kopie", lambda: self._mirror(cv, False, True))
        ang = self._sel_angle(cv)
        if ang:
            am.addAction(f"Drehung zurücksetzen ({ang:g}° → 0°)".replace(".", ","), lambda: self._rotate_to(cv, 0.0))
        am.addSeparator()
        am.addAction("Kopieren in Reihe …\tStrg+Umschalt+D", lambda: self._step_dialog(cv))

    # ---- 1.13.0: Fang, Transformieren, Pfeiltasten, Zeichnen, Zwischenablage, Ecken ---------------------------
    def _set_snap_dyn(self, on):
        self.settings.snap_dyn = bool(on)
        self.settings.save()
        for c in (self.canvas, self.canvas2):
            c.snap_dyn = bool(on)
        if hasattr(self, "xf_dyn"):
            self.xf_dyn.blockSignals(True)
            self.xf_dyn.setChecked(bool(on))
            self.xf_dyn.blockSignals(False)

    def _set_snap(self, on):
        self.settings.snap_on = bool(on)
        self.settings.save()
        for c in (self.canvas, self.canvas2):
            c.snap_on = bool(on)
            if c._nodes is not None:
                c._nodes.snap_on = bool(on)
        if hasattr(self, "xf_snap"):
            for cb in (self.xf_snap, self.dr_snap):
                cb.blockSignals(True)
                cb.setChecked(bool(on))
                cb.blockSignals(False)

    def _uncheck_draw(self):
        for a in (getattr(self, "a_rect", None), getattr(self, "a_ellipse", None), getattr(self, "a_line", None)):
            if a is not None and a.isChecked():
                a.setChecked(False)

    def _set_draw_tool(self, kind, on):
        if on:
            self._end_measure()                      # 250
            for a in (self.a_zoom, self.a_text, self.a_select, self.a_crop):
                if a.isChecked():
                    a.setChecked(False)
            for other in (self.a_rect, self.a_ellipse, self.a_line):
                if other is not getattr(self, "a_" + kind) and other.isChecked():
                    other.blockSignals(True)
                    other.setChecked(False)
                    other.blockSignals(False)
        active = "rect" if self.a_rect.isChecked() else ("ellipse" if self.a_ellipse.isChecked() else
                                                          ("line" if self.a_line.isChecked() else None))
        for c in (self.canvas, self.canvas2):
            c.set_draw_tool(active)
        self.draw_bar.setVisible(active is not None)
        if active:
            self._draw_bar_mode(active)
        if active == "line":
            self.statusBar().showMessage("Linie zeichnen: aufziehen = gerade Linie, Klicks = Linienzug (Doppelklick, Enter "
                                         "oder Rechtsklick beendet), Umschalt = 0/45/90°, Alt = ohne Fang – oder Start, "
                                         "Länge und Winkel in der Leiste eingeben und „Erzeugen“ – Esc beendet", 10000)
            return
        if active:
            self.dr_title.setText("Rechteck:" if active == "rect" else "Ellipse:")
            self.dr_sp["r"].setEnabled(active == "rect")
            self._draw_fill_size()
            self.statusBar().showMessage(("Rechteck" if active == "rect" else "Ellipse") + " zeichnen: aufziehen (Strg = "
                                         + ("Quadrat" if active == "rect" else "Kreis") + ", Umschalt = von der Mitte, Alt "
                                         "= ohne Fang) oder Maße in der Leiste eingeben und „Erzeugen“ – Esc beendet", 10000)

    def _mm_spin(self, lo, hi, dec=2, suffix=" mm", width=88):
        from PySide6.QtWidgets import QDoubleSpinBox
        sp = StepSpin() if 0.0 <= lo < 1.0 and suffix.strip() == "mm" else QDoubleSpinBox()   # 340: gestuft
        sp.setRange(lo, hi)
        sp.setDecimals(dec)
        sp.setSuffix(suffix)
        sp.setKeyboardTracking(False)
        sp.setMinimumWidth(width)
        return sp

    def _xf_bar(self):
        """Leiste der Objektauswahl (Punkt 155): Lage, Größe, Drehung, Bezugspunkt, Schrittweite der Pfeiltasten."""
        from PySide6.QtWidgets import QPushButton
        w = QWidget()
        w.setObjectName("toolbar")
        lay = FlowRow(w)                     # bricht bei Platzmangel um (1.15.6)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.addWidget(QLabel("Objekte:"))
        self.xf_sp = {}
        for key, lab in (("x", "X"), ("y", "Y"), ("w", "B"), ("h", "H")):
            lay.addWidget(QLabel(lab))
            sp = self._mm_spin(-100000.0 if key in "xy" else 0.01, 100000.0)
            sp.valueChanged.connect(lambda _v, k=key: self._xf_spin(k))
            sp.setProperty("pfNoReset", True)       # 351: Doppelklick setzt Lage/Größe nicht zurück
            self.xf_sp[key] = sp
            lay.addWidget(sp)
        lay.addWidget(QLabel("Drehen"))
        sp = self._mm_spin(-360.5, 360.0, 1, " °", 70)
        sp.setSpecialValueText("–")
        sp.setToolTip("Drehwinkel der Auswahl (positiv = gegen den Uhrzeigersinn). Eingabe dreht auf diesen Winkel um den "
                      "Drehpunkt. Bilder: Winkel aus der Platzierung; Pfade: Summe der Drehungen in PrimeView. "
                      "„–“ = verschiedene Winkel")
        sp.valueChanged.connect(lambda _v: self._xf_spin("a"))
        self.xf_sp["a"] = sp
        lay.addWidget(sp)
        for txt, horiz, tip in (("⇆", True, "Horizontal spiegeln (Strg+Umschalt+H) – Achse durch den Bezugspunkt bzw. "
                                            "den frei gesetzten Drehpunkt; Umschalt+Klick = Kopie spiegeln"),
                                ("⇅", False, "Vertikal spiegeln (Strg+Umschalt+V) – Achse durch den Bezugspunkt bzw. "
                                             "den frei gesetzten Drehpunkt; Umschalt+Klick = Kopie spiegeln")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.setFixedWidth(42)
            f_ = b.font()
            f_.setPointSizeF(max(f_.pointSizeF(), 9.0) * 1.6)        # 260: größere Symbole
            b.setFont(f_)
            b.clicked.connect(lambda _c=False, h=horiz: self._mirror(self.active, h))
            lay.addWidget(b)
        self.xf_copy = QPushButton("Kopie")                # 271: Änderungen wirken auf eine Kopie
        self.xf_copy.setCheckable(True)
        self.xf_copy.setToolTip("Kopie: Änderungen über X/Y, B/H, Drehen und ⇆/⇅ (und Strg+R) wirken auf eine Kopie, das "
                                "Original bleibt. Weitertippen im selben Feld verändert diese Kopie; nach Enter bzw. "
                                "Verlassen des Feldes entsteht bei der nächsten Eingabe wieder eine neue Kopie. Geht aus, "
                                "wenn die Auswahl aufgehoben wird.")
        self.xf_copy.setStyleSheet("QPushButton:checked { background: #e6007e; color: white; font-weight: bold; }")
        self.xf_copy.toggled.connect(lambda _on: setattr(self, "_copy_field", None))
        lay.addWidget(self.xf_copy)
        for k_, sp_ in self.xf_sp.items():                 # Ende der Eingabe im Feld: nächste Eingabe = neue Kopie
            sp_.editingFinished.connect(lambda k=k_: self._copy_field_done(k))
        self.xf_pv_lb = QLabel("Drehpunkt")
        lay.addWidget(self.xf_pv_lb)
        self.xf_pv = {}
        for key, lab in (("px", "X"), ("py", "Y")):
            sp = self._mm_spin(-100000.0, 100000.0)
            sp.setToolTip("Drehpunkt (frei verschiebbar im Drehmodus; Doppelklick auf den Drehpunkt = zurück auf den "
                          "Bezugspunkt)")
            sp.valueChanged.connect(lambda _v: self._xf_pivot_spin())
            self.xf_pv[key] = sp
            lay.addWidget(sp)
        lay.addSpacing(6)
        self.xf_anchor_lb = QLabel("")
        self.xf_anchor_lb.setToolTip("Bezugspunkt für X/Y, Breite/Höhe und Drehen: Klick (ohne Ziehen) auf einen der neun "
                                     "Punkte im Auswahlrahmen")
        lay.addWidget(self.xf_anchor_lb)
        self.xf_ratio = QCheckBox("Proportional")
        self.xf_ratio.setChecked(bool(getattr(self.settings, "xf_ratio", True)))
        self.xf_ratio.toggled.connect(lambda on: (setattr(self.settings, "xf_ratio", bool(on)), self.settings.save()))
        lay.addWidget(self.xf_ratio)
        self.xf_lines = QCheckBox("Linien mitskalieren")
        self.xf_lines.setChecked(bool(getattr(self.settings, "scale_lines", True)))
        self.xf_lines.setToolTip("Konturbreiten beim Skalieren mitskalieren (aus: Linienbreite bleibt)")
        self.xf_lines.toggled.connect(lambda on: (setattr(self.settings, "scale_lines", bool(on)), self.settings.save()))
        lay.addWidget(self.xf_lines)
        lay.addSpacing(6)
        lay.addWidget(QLabel("Schritt"))
        sp = self._mm_spin(0.01, 100.0, 2, " mm", 76)
        sp.setValue(float(getattr(self.settings, "nudge_mm", 0.1)))
        sp.setToolTip("Pfeiltasten verschieben die markierten Objekte um diesen Wert (Umschalt ×10, Strg ×0,1)")
        sp.valueChanged.connect(lambda v: (setattr(self.settings, "nudge_mm", float(v)), self.settings.save(),
                                           hasattr(self, "nd_step") and self.nd_step.setValue(float(v))))
        self.xf_step = sp
        lay.addWidget(sp)
        self.xf_snap = QCheckBox("Fang")
        self.xf_snap.setChecked(bool(getattr(self.settings, "snap_on", True)))
        self.xf_snap.toggled.connect(lambda on: self.a_snap.setChecked(on))
        lay.addWidget(self.xf_snap)
        self.xf_dyn = QCheckBox("Hilfslinien")                  # 336
        self.xf_dyn.setChecked(bool(getattr(self.settings, "snap_dyn", True)))
        self.xf_dyn.setToolTip("Dynamische Hilfslinien: beim Verschieben und Skalieren an Kanten und Mitten der sichtbaren "
                               "Objekte in der Nähe einrasten – mit Abstand in mm (Teil des Fangs)")
        self.xf_dyn.toggled.connect(lambda on: self.a_snap_dyn.setChecked(on))
        lay.addWidget(self.xf_dyn)
        lay.addStretch(1)
        self.xf_hint = QLabel("")
        self.xf_hint.setObjectName("muted")
        self.xf_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.xf_hint, 1)
        self._xf_guard = False
        _ = QPushButton
        return w

    # ---- 337: Knoten numerisch und mit Pfeiltasten verschieben ---------------------------------------------------
    def _nd_bar(self):
        """Leiste im Knotenmodus: Lage der markierten Knoten (ein Knoten: seine Position; mehrere: Bezugspunkt der
        Gruppe) und die Schrittweite der Pfeiltasten (gemeinsam mit der Objektleiste)."""
        w = QWidget()
        w.setObjectName("toolbar")
        lay = FlowRow(w)
        lay.setContentsMargins(10, 4, 10, 4)
        self.nd_title = QLabel("Knoten:")
        lay.addWidget(self.nd_title)
        self.nd_sp = {}
        for key, lab in (("x", "X"), ("y", "Y")):
            lay.addWidget(QLabel(lab))
            sp = self._mm_spin(-100000.0, 100000.0)
            sp.setToolTip("Lage des markierten Knotens bzw. – bei mehreren – des Bezugspunkts der Gruppe. Eingabe "
                          "verschiebt die markierten Knoten dorthin (Griffe gehen mit).")
            sp.valueChanged.connect(lambda _v, k=key: self._nd_spin(k))
            self.nd_sp[key] = sp
            lay.addWidget(sp)
        self.nd_anchor_lb = QLabel("Bezug")
        lay.addWidget(self.nd_anchor_lb)
        self.nd_anchor = QComboBox()
        for a_, name in self.ANCHOR_NAMES.items():
            self.nd_anchor.addItem(name, a_)
        self.nd_anchor.setToolTip("Bezugspunkt für X/Y bei mehreren markierten Knoten (wie der Bezugspunkt der "
                                  "Objektleiste)")
        self.nd_anchor.currentIndexChanged.connect(self._nd_anchor_changed)
        lay.addWidget(self.nd_anchor)
        lay.addSpacing(6)
        lay.addWidget(QLabel("Schritt"))
        sp = self._mm_spin(0.01, 100.0, 2, " mm", 76)
        sp.setValue(float(getattr(self.settings, "nudge_mm", 0.1)))
        sp.setToolTip("Pfeiltasten verschieben die markierten Knoten um diesen Wert (Umschalt ×10, Strg ×0,1)")
        sp.valueChanged.connect(self._nd_step_changed)
        self.nd_step = sp
        lay.addWidget(sp)
        lay.addStretch(1)
        self.nd_hint = QLabel("")
        self.nd_hint.setObjectName("muted")
        self.nd_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.nd_hint, 1)
        self._nd_guard = False
        return w

    def _nd_step_changed(self, v):
        self.settings.nudge_mm = float(v)
        self.settings.save()
        if hasattr(self, "xf_step") and abs(self.xf_step.value() - v) > 1e-9:
            self.xf_step.blockSignals(True)
            self.xf_step.setValue(v)
            self.xf_step.blockSignals(False)
        for c in (self.canvas, self.canvas2):
            if c._nodes is not None:
                c._nodes.step_mm = float(v)

    def _nd_anchor_changed(self, _i):
        if self._nd_guard:
            return
        a = self.nd_anchor.currentData()
        if a is None:
            return
        self.settings.xf_anchor = list(a)
        self.settings.save()
        for c in (self.canvas, self.canvas2):
            c.xf_anchor = tuple(a)
        self._nd_sync(self.active)

    def _nd_show(self, cv):
        ne = cv._nodes
        if ne is None:
            return
        ne.step_mm = float(getattr(self.settings, "nudge_mm", 0.1))
        ne.on_change = lambda c=cv: self._nd_sync(c)
        self._nd_guard = True
        try:
            self.nd_step.setValue(ne.step_mm)
            a = tuple(float(v) for v in (getattr(self.settings, "xf_anchor", None) or (0, 0)))[:2]
            k = self.nd_anchor.findData(a)
            self.nd_anchor.setCurrentIndex(max(0, k))
        finally:
            self._nd_guard = False
        self.nd_bar.show()
        self._nd_sync(cv)

    def _nd_ref(self, pts):
        """Bezugspunkt der markierten Knoten: ein Knoten = er selbst, mehrere = Punkt am Hüllrechteck."""
        if len(pts) == 1:
            return pts[0]
        _lab, ax, ay = self._anchor("xf")
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs) + ax * (max(xs) - min(xs)), min(ys) + ay * (max(ys) - min(ys))

    def _nd_sync(self, cv):
        if cv is None or not hasattr(self, "nd_bar"):
            return
        ne = cv._nodes
        if ne is None:
            self.nd_bar.hide()
            return
        pts = ne.sel_points()
        multi = len(pts) > 1
        self.nd_anchor_lb.setVisible(multi)
        self.nd_anchor.setVisible(multi)
        for sp in self.nd_sp.values():
            sp.setEnabled(bool(pts))
        self.nd_title.setText("Knoten:" if len(pts) <= 1 else f"{len(pts)} Knoten:")
        self.nd_hint.setText("Pfeiltasten verschieben die markierten Knoten (Umschalt ×10, Strg ×0,1) · Rechtsklick: "
                             "„Markierte Knoten transformieren …“ für Versetzen, Skalieren, Drehen")
        if not pts:
            return
        it = ne.item()
        ox, oy = self._page_origin(cv, it)
        x, y = self._nd_ref(pts)
        self._nd_guard = True
        try:
            self.nd_sp["x"].setValue((x - ox) * MM)
            self.nd_sp["y"].setValue((y - oy) * MM)
        finally:
            self._nd_guard = False

    def _nd_spin(self, key):
        if self._nd_guard:
            return
        cv = self.active
        ne = cv._nodes if cv is not None else None
        if ne is None:
            return
        pts = ne.sel_points()
        if not pts:
            return
        ox, oy = self._page_origin(cv, ne.item())
        x, y = self._nd_ref(pts)
        if key == "x":
            dx, dy = self.nd_sp["x"].value() / MM + ox - x, 0.0
        else:
            dx, dy = 0.0, self.nd_sp["y"].value() / MM + oy - y
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            return
        ne.nudge(dx, dy)

    def _xf_sync(self, cv):
        """Leiste an die aktuelle Auswahl anpassen (sichtbar bei Werkzeug „Objekte auswählen“ mit Auswahl)."""
        if not hasattr(self, "xf_bar"):
            return
        sel = cv.obj_selection() if cv is not None else None
        on = bool(self.doc) and self.a_select.isChecked() and (sel is not None or cv.cut_xf_active()) \
            and not cv.node_active()
        self.xf_bar.setVisible(on)
        if not on:
            return
        R = cv._xf_R
        if R is None:
            return
        self._xf_guard = True
        self.xf_anchor_lb.setText(f"Bezug: {self._anchor('xf')[0]}")
        try:
            _lab, ax, ay = self._anchor("xf")
            ox, oy = self._page_origin(cv)
            self.xf_sp["x"].setValue((R.left() + ax * R.width() - ox) * MM)
            self.xf_sp["y"].setValue((R.top() + ay * R.height() - oy) * MM)
            self.xf_sp["w"].setValue(max(0.01, R.width() * MM))
            self.xf_sp["h"].setValue(max(0.01, R.height() * MM))
            ang = self._sel_angle(cv)
            self.xf_sp["a"].setValue(self.xf_sp["a"].minimum() if ang is None else ang)
            rot = cv._xf_mode == "rotate" and not cv.sel_locked()
            for wdg in (self.xf_pv_lb, *self.xf_pv.values()):
                wdg.setVisible(rot)
            pv = cv.xf_pivot_point()
            if rot and pv is not None:
                self.xf_pv["px"].setValue((pv.x() - ox) * MM)
                self.xf_pv["py"].setValue((pv.y() - oy) * MM)
            self.xf_hint.setText("Klick auf einen der 9 Punkte = Bezug · Ziehen verschiebt · Griffe skalieren (Umschalt: "
                                 "von der Mitte) · nochmal klicken: drehen (Umschalt: 15°) · Pfeiltasten")
        finally:
            self._xf_guard = False

    # ---- Drehwinkel je Objekt (Punkt 175) und freier Drehpunkt (Punkt 174), seit 1.13.2 -------------------------
    @staticmethod
    def _norm_angle(a):
        a = math.fmod(a, 360.0)
        if a <= -180.0:
            a += 360.0
        elif a > 180.0:
            a -= 360.0
        return 0.0 if abs(a) < 1e-6 else round(a, 4)

    def _obj_angles(self, it, po, bases):
        """{Objekt: Winkel} – Bilder aus der Platzierung, sonst aus den Drehungen in PrimeView (0 ohne Eintrag)."""
        from . import corel
        mapper = po.mapper(it.box, it.ref.rot)
        out = {}
        for b in bases:
            o = po.objs[b] if 0 <= b < len(po.objs) else None
            a = None
            if o is not None and o.kind == "image" and o.ctm:
                p0 = mapper(corel._tp(o.ctm, 0.0, 0.0))
                p1 = mapper(corel._tp(o.ctm, 1.0, 0.0))
                if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 1e-9:
                    a = math.degrees(math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0]))
            if a is None:
                a = self.doc.obj_angle(it.ref.src, it.ref.index, b) or 0.0
            out[b] = self._norm_angle(a)
        return out

    def _sel_angle(self, cv):
        """Gemeinsamer Drehwinkel der Auswahl bzw. None bei verschiedenen Winkeln."""
        sel = cv.obj_selection() if cv is not None else None
        if sel is None or not self.doc:
            return 0.0
        from . import objsel
        it, po, idxs = sel
        angs = set(self._obj_angles(it, po, {objsel.base_index(i) for i in idxs}).values())
        if len(angs) > 1 and max(angs) - min(angs) > 0.05:
            return None
        return angs.pop() if angs else 0.0

    @staticmethod
    def _shift_held():
        """260: Umschalt gedrückt (Klick auf ⇆/⇅) → Kopie spiegeln."""
        return bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)

    def _copy_on(self):
        return getattr(self, "xf_copy", None) is not None and self.xf_copy.isChecked()

    def _copy_mode(self, key):
        """271: Schaltfläche „Kopie“ an – erste Übernahme im Feld key erzeugt eine Kopie, weitere Übernahmen im selben
        Feld (Tipp-Pause, bis Enter/Verlassen) verändern diese Kopie."""
        if not self._copy_on():
            return False
        if getattr(self, "_copy_field", None) == key:
            return False
        self._copy_field = key
        return True

    def _copy_field_done(self, key):
        if getattr(self, "_copy_field", None) == key:
            self._copy_field = None

    def _copy_off_check(self):
        """271: „Kopie“ geht aus, wenn die Auswahl aufgehoben ist (verzögert geprüft – Bearbeitungen markieren neu)."""
        if not self._copy_on():
            return
        cv = self.active
        if cv is not None and (cv.obj_selection() is not None or cv.cut_selection() is not None):
            return
        self.xf_copy.setChecked(False)

    def _xf_apply(self, cv, T, txt, copy):
        """Transformation anwenden – mit copy=True auf eine Kopie (Original bleibt, 260/271)."""
        if copy:
            self._apply_disp_transform(cv, T, txt + " (Kopie)", copy=True)
        else:
            self._apply_disp_transform(cv, T, txt)

    def _mirror(self, cv, horiz, copy=None):
        """Punkt 260: markierte Objekte bzw. freie Schneidekonturen spiegeln – Achse durch den Bezugspunkt (9 Punkte)
        bzw. den frei gesetzten Drehpunkt; Umschalt = Kopie spiegeln; ein Rückgängig-Schritt, Strg+R wiederholt."""
        if copy is None:
            copy = self._shift_held() or self._copy_on()
        if not self.doc or cv is None or getattr(self.doc, "viewer", False):
            return
        if cv.obj_selection() is None and not cv.cut_xf_active():
            self.statusBar().showMessage("Spiegeln: erst Objekte bzw. Schneidekonturen markieren", 5000)
            return
        if self._locked_refuse(cv):
            return
        if cv._xf_R is None:
            cv._draw_osel()
        R = cv._xf_R
        if cv._xf_pivot is not None and cv._xf_pivot_page == cv.current():
            px, py = cv._xf_pivot.x(), cv._xf_pivot.y()     # frei gesetzter Drehpunkt
            fix = ("abs", px, py)
        elif R is not None:                                 # sonst Achse durch den Bezugspunkt der Auswahl
            _lab, ax, ay = self._anchor("xf")
            px, py = R.left() + ax * R.width(), R.top() + ay * R.height()
            fix = ("rel", ax, ay)
        else:
            return
        T = [-1.0, 0.0, 0.0, 1.0, 2.0 * px, 0.0] if horiz else [1.0, 0.0, 0.0, -1.0, 0.0, 2.0 * py]
        txt = "Horizontal gespiegelt" if horiz else "Vertikal gespiegelt"
        self._xf_apply(cv, T, txt, copy)
        self._remember_cmd("xform", T=list(T), txt=txt + (" (Kopie)" if copy else ""), fix=fix, copy=copy)

    def _rotate_to(self, cv, target, copy=False):
        """Auswahl auf den Winkel target drehen (um den Drehpunkt); bei verschiedenen Winkeln um target. copy (271):
        eine Kopie drehen."""
        cur = self._sel_angle(cv)
        delta = self._norm_angle(target - (cur or 0.0))
        if abs(delta) < 1e-6:
            return
        pv = cv.xf_pivot_point()
        if pv is None:
            return
        px, py = pv.x(), pv.y()
        ang = math.radians(delta)
        c, s_ = math.cos(-ang), math.sin(-ang)              # Anzeige: y nach unten → gegen den Uhrzeigersinn
        from .canvas import mat_mul
        T = mat_mul(mat_mul([1, 0, 0, 1, -px, -py], [c, s_, -s_, c, 0, 0]), [1, 0, 0, 1, px, py])
        fix = self._xf_fixpoint(cv, T)
        self._xf_apply(cv, T, f"Gedreht auf {target:g}°".replace(".", ",") if cur is not None
                       else f"Gedreht um {delta:g}°".replace(".", ","), copy)
        # 262: Strg+R wiederholt die Drehung um denselben Winkel (nicht „auf“ den Winkel), 271: ggf. mit Kopie
        self._remember_cmd("xform", T=list(T), txt=f"Gedreht um {delta:g}°".replace(".", ",") + (" (Kopie)" if copy
                                                                                                  else ""),
                           fix=fix, copy=copy)

    def _page_origin(self, cv, it=None):
        """Ansicht „Alles“ (202): linke obere Ecke der eigentlichen Seite in der erweiterten Anzeige (pt) – X/Y in den
        Leisten bleiben auf die Seite bezogen. Sonst (0, 0)."""
        if not self.doc or self.doc.box != pboxes.ALL:
            return 0.0, 0.0
        if it is None:
            sel = cv.obj_selection()
            it = sel[0] if sel is not None else cv.current_item()
        if it is None:
            return 0.0, 0.0
        r = self.doc.page_rect_in_view(it.ref)
        return (float(r[0]), float(r[1])) if r else (0.0, 0.0)

    def _xf_pivot_spin(self):
        if self._xf_guard or not self.doc:
            return
        cv = self.active
        if cv.obj_selection() is None:
            return
        from PySide6.QtCore import QPointF
        ox, oy = self._page_origin(cv)
        cv.set_xf_pivot(QPointF(self.xf_pv["px"].value() / MM + ox, self.xf_pv["py"].value() / MM + oy))

    def _xf_spin(self, key):
        if self._xf_guard or not self.doc:
            return
        cv = self.active
        sel = cv.obj_selection() or (True if cv.cut_xf_active() else None)
        R = cv._xf_R
        if sel is None or R is None:
            return
        _lab, ax, ay = self._anchor("xf")
        px, py = R.left() + ax * R.width(), R.top() + ay * R.height()
        if key == "a":
            sp = self.xf_sp["a"]
            if sp.value() <= sp.minimum():
                return
            self._rotate_to(cv, sp.value(), self._copy_mode("a"))
            return
        copy = self._copy_mode(key)                         # 271: Schaltfläche „Kopie“
        w = self.xf_sp["w"].value() / MM
        h = self.xf_sp["h"].value() / MM
        if self.xf_ratio.isChecked() and R.width() > 1e-6 and R.height() > 1e-6:
            if key == "w":
                h = w * R.height() / R.width()
            elif key == "h":
                w = h * R.width() / R.height()
        sx = w / R.width() if R.width() > 1e-6 else 1.0
        sy = h / R.height() if R.height() > 1e-6 else 1.0
        if key in ("x", "y"):
            ox, oy = self._page_origin(cv)
            nx, ny = self.xf_sp["x"].value() / MM + ox, self.xf_sp["y"].value() / MM + oy
            T = [1, 0, 0, 1, nx - px, ny - py]
            txt = "Verschoben"
        else:
            T = [sx, 0, 0, sy, px - sx * px, py - sy * py]
            txt = f"Skaliert auf {w * MM:.2f} × {h * MM:.2f} mm".replace(".", ",")
        fix = self._xf_fixpoint(cv, T)
        self._xf_apply(cv, T, txt, copy)
        ks = " (Kopie)" if copy else ""
        if key in ("x", "y"):                               # 262: Strg+R wiederholt die Verschiebung um Δ
            self._remember_cmd("xform", T=list(T), txt="Verschoben" + ks, fix=None, copy=copy)
        else:                                               # … bzw. die Skalierung mit demselben Faktor
            self._remember_cmd("xform", T=list(T), txt=f"Skaliert {sx * 100:.1f} × {sy * 100:.1f} %".replace(".", ",")
                               + ks, fix=fix, copy=copy)

    def _disp_to_pdf(self, mapper, T):
        """Matrix in Seitenkoordinaten wie angezeigt → Matrix im PDF-Seitenraum."""
        from .canvas import mat_mul, mat_inv
        o = mapper((0.0, 0.0))
        ex = mapper((1.0, 0.0))
        ey = mapper((0.0, 1.0))
        A = [ex[0] - o[0], ex[1] - o[1], ey[0] - o[0], ey[1] - o[1], o[0], o[1]]
        Ai = mat_inv(A)
        return mat_mul(mat_mul(A, T), Ai), A, Ai

    def _apply_disp_transform(self, cv, T, txt, copy=False):
        if cv.cut_xf_active() and cv.obj_selection() is None:     # 248: Leiste, Pfeiltasten, Strg+R
            self._xform_cuts(cv, T, txt, copy=copy)
            return
        if cv.mixed_selection() and cv._xf_cut:                   # 254: Objekte + freie Schneidekonturen
            self._xform_mixed(cv, T, txt, copy=copy)
            return
        self._detached_run(cv, lambda: self._apply_disp_transform_core(cv, T, txt, copy))

    @staticmethod
    def _unit_uids(units):
        """Form-Nummern (Stelle 8 des Schlüssels) markierter freier Schneidekonturen – bleiben beim Bearbeiten der Seite
        erhalten, auch wenn die Seite eine neue Quelle bekommt (254)."""
        out = set()
        for u in units:
            for k in (u.get("keys") or [u.get("key")]):
                if k is not None and len(k) > 8 and k[8] is not None:
                    out.add(k[8])
        return out

    def _transform_cut_uids(self, it, moves, copy=False, label="Schneidekontur wird verändert …", cv=None):
        """Freie Schneidekonturen der Seite it per Form-Nummer verändern: moves = {Nummer: Matrix (Anzeige)}.
        copy=True legt Kopien an (eigene Nummern, kopierte Gruppen als neue Gruppe). Rückgabe: neue/geänderte
        Schlüssel bzw. None bei Fehler."""
        from . import cutshape
        from .document import _uid
        si, pi = it.ref.src, it.ref.index
        cv = cv or self.active
        _po, mapper = cv.obj_context(it)
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        want, gmap = [], {}
        for k in list(self.doc.sel_rules):
            if k[0] != si or k[1] != pi or len(k) <= 8 or k[8] not in moves or k not in self.doc.sel_shape:
                continue
            M, _A, _Ai = self._disp_to_pdf(mapper, moves[k[8]])
            dsc = cutshape.transform(self.doc.sel_shape[k], M)
            if copy:
                # neue Form-Nummer an Stelle 8 – Überfüllung (9), kombiniert (10) und Gruppe (11) bleiben erhalten
                k2 = tuple(k[:8]) + (next(_uid),) + tuple(k[9:])
                g = recolor.cut_group_of(k2)
                if g is not None:
                    if g not in gmap:
                        gmap[g] = next(_uid)
                    k2 = recolor.with_cut_group(k2, gmap[g])
                new_sel[k2] = cutshape.SHAPE_ONLY
                new_shapes[k2] = dsc
                want.append(k2)
            else:
                new_shapes[k] = dsc
                want.append(k)
        if not want:
            return []
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog), label)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekontur verändern fehlgeschlagen:\n{e}")
            return None
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        return want

    def _select_cut_keys(self, cv, keys, keep_objs=False):
        it2 = cv.current_item()
        if it2 is None or not keys:
            return
        ks = set(keys)
        ids = [u["id"] for u in cv._cut_units(it2) if set(u.get("keys") or [u.get("key")]) & ks]
        if ids:
            cv.set_cut_selection(it2, ids, keep_objs=keep_objs)

    def _group_copies(self, ref, new, n_undo0=None):
        """283: die Kopien eines Kopiervorgangs (Verschieben/Skalieren/Drehen/Spiegeln mit Kopie, Kopieren in Reihe,
        Duplizieren) als eigene Objektgruppe – nie mit dem Original, nie mit anderen Kopien; bei nur einem Element
        keine Gruppe. Gleicher Rückgängig-Schritt wie das Kopieren."""
        from . import groups
        if not self.doc or len(new) < 2:
            return
        si, pi = ref.src, ref.index
        og = self.doc.groups_of(si, pi)[0]
        og = groups.ungroup(og, set(groups.tops_in(og, new)), True) if groups.tops_in(og, new) else og
        g2, gid = groups.group(og, new)
        if gid is None:
            return
        self.doc.set_groups(si, pi, obj=g2)
        if n_undo0 is not None and len(self.doc._undo) > n_undo0 + 1:
            self.doc.squash_undo(n_undo0)

    def _group_copy_cuts(self, cv, n_undo0=None):
        """283: gerade kopierte (markierte) Schneidekonturen als eigene Gruppe (je Art Kiss-/Flex-cut)."""
        from . import groups
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        if len(units) < 2 or len({self._unit_art(u, it) for u in units}) > 1:
            return
        si, pi = it.ref.src, it.ref.index
        cg = self.doc.groups_of(si, pi)[1]
        sigs = [sg for sg in (groups.cut_sig(u) for u in units) if sg is not None]
        if len(sigs) < 2:
            return
        gid = groups.new_gid(cg)
        self.doc.set_groups(si, pi, cut=tuple(cg) + ((gid, None, frozenset(sigs)),))
        if n_undo0 is not None and len(self.doc._undo) > n_undo0 + 1:
            self.doc.squash_undo(n_undo0)
        try:
            cv.set_cut_selection(it, cv.expand_cut_groups(it, {u["id"] for u in units}))
        except Exception:
            pass

    def _xform_cuts(self, cv, T, txt, copy=False):
        """248: markierte Schneidekonturen ohne eigenes Objekt (z. B. mit „Als Schneidekontur“ gezeichnet) wie Objekte
        verschieben, skalieren, drehen – die Formbeschreibung wird umgerechnet; Alt = Kopie. Ein Rückgängig-Schritt."""
        sel = cv.cut_selection()
        cv._xf_preview = None
        if not self.doc or sel is None or not cv.cut_xf_ok(sel[1]):
            cv._draw_csel()
            return
        it, units = sel
        n_undo0 = len(self.doc._undo)
        want = self._transform_cut_uids(it, {u: T for u in self._unit_uids(units)}, copy, cv=cv)
        if want is None:
            cv._draw_csel()
            return
        self._select_cut_keys(cv, want)
        if copy:                                            # 283: kopierte Konturen als eigene Gruppe
            self._group_copy_cuts(cv, n_undo0)
        self._remember_cmd("xform", T=list(T), txt=txt, fix=self._xf_fixpoint(cv, T))
        self.statusBar().showMessage(f"{txt}: {len(units)} Schneidekontur(en)" + (" (Kopie)" if copy else "")
                                     + " – Strg+Z nimmt es zurück", 6000)

    def _xform_mixed(self, cv, T, txt, copy=False):
        """254: Objekte und freie Schneidekonturen gemeinsam verändern – ein Rückgängig-Schritt."""
        csel = cv.cut_selection()
        uids = self._unit_uids(csel[1]) if csel is not None and cv.cut_xf_ok(csel[1]) else set()
        n_undo = len(self.doc._undo)
        self._detached_run(cv, lambda: self._apply_disp_transform_core(cv, T, txt, copy))
        it2 = cv.current_item()
        want = self._transform_cut_uids(it2, {u: T for u in uids}, copy, cv=cv) if (uids and it2 is not None) else []
        if want:
            self._select_cut_keys(cv, want, keep_objs=True)
            if copy:                                        # 283
                self._group_copy_cuts(cv, None)
        if len(self.doc._undo) > n_undo + 1:
            self.doc.squash_undo(n_undo)
        self._remember_cmd("xform", T=list(T), txt=txt, fix=self._xf_fixpoint(cv, T))

    def _apply_disp_transform_core(self, cv, T, txt, copy=False):
        sel = cv.obj_selection()
        if sel is None:
            return
        from . import fitpage, objsel, vecedit as V
        it, po, idxs = sel
        mapper = po.mapper(it.box, it.ref.rot)
        M, _A, _Ai = self._disp_to_pdf(mapper, T)
        base = {objsel.base_index(i) for i in idxs}
        rot_d = None                                        # reine Drehung: Winkel je Objekt mitführen (175)
        if abs(T[0] * T[3] - T[1] * T[2] - 1.0) < 1e-3 and abs(T[0] - T[3]) < 1e-6 and abs(T[1] + T[2]) < 1e-6:
            rot_d = -math.degrees(math.atan2(T[1], T[0]))
            if abs(rot_d) < 1e-6:
                rot_d = None
        mir = abs(T[1]) < 1e-9 and abs(T[2]) < 1e-9 and T[0] * T[3] < 0 and abs(abs(T[0]) - 1) < 1e-6 \
            and abs(abs(T[3]) - 1) < 1e-6                   # 260: Spiegeln – Winkel je Objekt wird zu −Winkel
        old_ang = self._obj_angles(it, po, base) if (rot_d is not None or mir) else {}
        last = cv.obj_last()
        mode = cv._xf_mode
        lines = bool(getattr(self.settings, "scale_lines", True))
        n_undo0 = len(self.doc._undo)
        box_mem = cv.box_edit_members() if cv.box_edit_active() else set()
        inside = set(base) if (box_mem and not copy and base <= box_mem) else set()     # 210 Stufe 2
        if copy:
            def fn(pg):                                     # Kopie beim Ziehen (192): in EINEM Durchgang
                data, _n = V.copy_objects(pg, base)
                _pl, added = V.paste_objects(pg, data)
                pg2 = pg.reload()
                pl2, _k = V.transform(pg2, {j: M for j in added}, lines)
                pl2.pop("xform", None)                      # Nummern der neuen Fassung – kein Mitziehen/Teilbild
                pg._written, pg._out_walk = pg2._written, pg2._out_walk
                return pl2, [pl2["perm"].get(j, j) for j in added]
        else:
            def fn(pg):
                return V.transform(pg, {b: M for b in base}, lines, inside=inside)
        if not copy and not inside:                         # im Behälter: Rahmen bleibt, kein Platzhalter
            try:
                cv.show_placeholder(T)                     # 224 (1): Ergebnis sofort zeigen
            except Exception:
                pass
        r = self._vec_run(cv, it, fn, "Objekte werden " + ("kopiert …" if copy else "verändert …"))
        if not r:
            cv.preview_transform(None)
            return
        nref, rest, pl = r
        if copy:
            new = set(rest[0])
            src_of = dict(zip(rest[0], sorted(base)))
        else:
            new = {j for j in (fitpage.remap_index(i, pl) for i in idxs) if j is not None}
            src_of = {}
        for b, a0 in old_ang.items():
            j = fitpage.remap_index(b, pl)
            if copy:
                j = next((k for k, v in src_of.items() if v == b), None)
            if j is not None and not isinstance(j, tuple) and po.objs[b].kind != "image":
                na = -a0 if mir else a0 + rot_d
                self.doc.set_obj_meta(nref.src, nref.index, [j], push=False,
                                      angle=self._norm_angle(na) or None)
        if copy and new:                                    # 283: Kopien als eigene Gruppe (nicht mit dem Original)
            self._group_copies(nref, new, n_undo0)
        nit = cv._item_by_uid(nref.uid)
        if inside and nit is not None:                      # 210 Stufe 2: weiter im Behälter bearbeiten
            nm = {j for j in (fitpage.remap_index(i, pl) for i in box_mem) if isinstance(j, int)}
            try:
                self._box_edit_show(cv, nit, nm, select=new)
            except Exception:
                cv.end_box_edit()
        if nit is not None and new:
            cv.set_obj_selection(nit, new)
            cv._xf_mode = mode
            if cv._osel is not None and last is not None:
                cv._osel["last"] = (next((k for k, v in src_of.items() if v == last), None) if copy
                                    else fitpage.remap_index(last, pl))
            cv._draw_osel()
        self._xf_sync(cv)
        self._update_actions()
        self.statusBar().showMessage(f"{txt}: {len(base)} Objekt(e) – Strg+Z nimmt es zurück", 6000)

    # ---- Objekte sperren (Punkt 171, seit 1.13.2) – nur in PrimeView, die Datei bleibt unverändert --------------
    # ---- Messwerkzeug (Punkt 172, seit 1.13.2) ------------------------------------------------------------------
    def _measure_requested(self):
        """250: Messen per Strg+Umschalt begonnen – das Werkzeug „Messen“ wird auch in der Leiste aktiv."""
        if not self.a_measure.isChecked():
            self.a_measure.setChecked(True)

    def _end_measure(self):
        """250: ein anderes Werkzeug wird aktiv – Messen beenden (ohne das vorige Werkzeug zurückzuholen)."""
        if self.a_measure.isChecked():
            self._meas_prev_select = False
            self.a_measure.setChecked(False)

    def _set_measure_tool(self, on):
        if on and self.a_zoom.isChecked():
            self.a_zoom.setChecked(False)
        if on:                                       # 250: Messen ist ein eigenes Werkzeug
            self._meas_prev_select = self.a_select.isChecked()
            self._uncheck_draw()
            for a in (self.a_select, self.a_text, self.a_crop):
                if a.isChecked():
                    a.setChecked(False)
        for c in (self.canvas, self.canvas2):
            c.set_measure_tool(on)
        if not on and getattr(self, "_meas_prev_select", False):
            self._meas_prev_select = False            # Esc bzw. Knopf aus: vorher aktives Auswählen zurück
            self.a_select.setChecked(True)
        if on:
            self.statusBar().showMessage("Messen: Rechteck aufziehen (Alt = ohne Fang), Anfasser ziehen, Esc blendet aus",
                                         6000)

    def _on_measure(self, txt):
        if txt:
            self.statusBar().showMessage(txt)
        else:
            self.statusBar().clearMessage()

    def _idxs_locked(self, it, idxs):
        if not self.doc or it is None:
            return False
        from . import objsel
        lk = self.doc.locked_of(it.ref.src, it.ref.index)
        return bool(lk) and any(objsel.base_index(i) in lk for i in idxs)

    def _locked_refuse(self, cv):
        sel = cv.obj_selection() if cv is not None else None
        if sel is None or not self._idxs_locked(sel[0], sel[2]):
            return False
        self.statusBar().showMessage("Objekt gesperrt – Rechtsklick › „Sperre aufheben“", 6000)
        return True

    def _lock_sel(self, cv, on):
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel
        it, _po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        if self.doc.set_obj_meta(it.ref.src, it.ref.index, base, lock=bool(on)):
            self._update_actions()
            self._update_page_status()
        cv._draw_osel()
        self.statusBar().showMessage((f"{len(base)} Objekt(e) gesperrt – lassen sich nicht verschieben, ändern oder "
                                      "löschen (Rechtsklick › „Sperre aufheben“)") if on else
                                     f"Sperre aufgehoben: {len(base)} Objekt(e)", 6000)

    def _hide_sel(self, cv, hide=True):
        """253: markierte Objekte in PrimeView ausblenden bzw. einblenden. Ausgeblendete Objekte bleiben in der Datei,
        werden aber nicht gezeigt, gedruckt, ausgewählt oder übergeben; im Objektmanager gekennzeichnet."""
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        from . import objsel, vecedit as V
        it, _po, idxs = sel
        base = {objsel.base_index(i) for i in idxs}
        r = self._vec_run(cv, it, lambda pg: V.set_hidden(pg, base, hide),
                          "Objekte werden " + ("ausgeblendet …" if hide else "eingeblendet …"))
        if not r:
            if r is False:
                self.statusBar().showMessage("Nichts zu ändern" if hide else "Keine ausgeblendeten Objekte markiert",
                                             5000)
            return
        nref, rest, _pl = r
        done = rest[0]
        if hide:
            cv.clear_obj_selection()
            self.statusBar().showMessage(f"{len(done)} Objekt(e) ausgeblendet – werden nicht gezeigt, gedruckt oder "
                                         "übergeben; Objektmanager: ⊝, Rechtsklick › „Einblenden“ · Strg+Z", 10000)
        else:
            self._reselect(cv, nref, done)
            self.statusBar().showMessage(f"{len(done)} Objekt(e) eingeblendet · Strg+Z", 6000)
        self.objmgr.schedule() if hasattr(self, "objmgr") else None

    def _hidden_on_page(self, cv, it):
        try:
            po, _m = cv.obj_context(it)
            return [o.idx for o in po.objs if getattr(o, "pvh", False)]
        except Exception:
            return []

    def _unhide_page(self, cv, it):
        """253: alle ausgeblendeten Objekte der Seite wieder einblenden."""
        from . import vecedit as V
        if not self.doc or it is None:
            return
        hid = self._hidden_on_page(cv, it)
        if not hid:
            self.statusBar().showMessage("Auf dieser Seite ist nichts ausgeblendet", 5000)
            return
        r = self._vec_run(cv, it, lambda pg: V.set_hidden(pg, hid, False), "Objekte werden eingeblendet …")
        if r:
            nref, rest, _pl = r
            self._reselect(cv, nref, rest[0])
            self.statusBar().showMessage(f"{len(rest[0])} Objekt(e) eingeblendet · Strg+Z", 6000)

    def _unlock_page(self, cv, it):
        if not self.doc or it is None:
            return
        lk = self.doc.locked_of(it.ref.src, it.ref.index)
        if lk and self.doc.set_obj_meta(it.ref.src, it.ref.index, lk, lock=False):
            self._update_actions()
            self._update_page_status()
        cv._draw_osel()
        self.statusBar().showMessage(f"Sperre aufgehoben: {len(lk)} Objekt(e) auf dieser Seite", 6000)

    def _detached_run(self, cv, fn):
        """Sind Teile einer nur in der Auswahl aufgehobenen Kombination markiert, werden sie vorher als eigene Objekte
        herausgelöst (seit 1.13.2, Punkt 170) – zusammen mit fn ein Rückgängig-Schritt."""
        if self._locked_refuse(cv):
            cv.preview_transform(None)
            cv._draw_osel()
            return
        n_undo = len(self.doc._undo) if self.doc else 0
        det = self._detach_sel(cv)
        if det is None:
            cv.preview_transform(None)
            cv._draw_osel()
            return
        fn()
        if det and self.doc is not None and len(self.doc._undo) > n_undo + 1:
            self.doc.squash_undo(n_undo)

    def _detach_sel(self, cv):
        """True = Teile herausgelöst (Auswahl zeigt die neuen Objekte), False = nichts zu tun, None = fehlgeschlagen."""
        from . import fitpage, vecedit as V
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return False
        it, _po, idxs = sel
        by = {}
        for x in idxs:
            if isinstance(x, tuple):
                by.setdefault(x[0], []).append(set(x[1]) if isinstance(x[1], tuple) else {x[1]})
        if not by:
            return False
        last = cv.obj_last()
        mode = cv._xf_mode
        cur = set(idxs)
        ref_it = it
        todo = sorted(by)
        while todo:
            b = todo.pop()
            ks = by.pop(b)
            r = self._vec_run(cv, ref_it, lambda pg, b=b, ks=ks: V.detach_parts(pg, b, ks), "Teile werden herausgelöst …")
            if not r:
                return None
            nref, rest, pl = r
            new = list(rest[0]) if rest else []
            cur = {j for j in (fitpage.remap_index(x, pl) for x in cur
                               if not (isinstance(x, tuple) and x[0] == b)) if j is not None} | set(new)
            by = {fitpage.remap_index(k, pl): v for k, v in by.items()}
            by.pop(None, None)
            todo = sorted(by)
            if last is not None and not isinstance(last, tuple):
                last = fitpage.remap_index(last, pl) if last != b else (new[0] if new else None)
            ref_it = cv._item_by_uid(nref.uid)
            if ref_it is None:
                return None
        cv.set_obj_selection(ref_it, cur)
        cv._xf_mode = mode
        if cv._osel is not None and last is not None:
            cv._osel["last"] = last
        cv._draw_osel()
        return True

    # ---- Kopieren in Reihe (203, seit 1.15.2) -------------------------------------------------------------------
    def _sel_rect(self, cv):
        """Hüllrechteck der Auswahl (Seitenkoordinaten wie angezeigt)."""
        op = getattr(cv, "_osel_path", None)
        if op is not None and cv._osel is not None:
            return op[1].boundingRect()
        return cv._xf_R

    @staticmethod
    def _step_offsets(R, h, v):
        """Versätze (dx, dy) aller Kopien; h/v = [Anzahl, "gap"|"offset", mm, ±1]; beide Richtungen = Raster."""
        nh, nv = max(0, int(h[0])), max(0, int(v[0]))
        dx = ((R.width() + h[2] / MM) if h[1] == "gap" else h[2] / MM) * (1 if h[3] >= 0 else -1)
        dy = ((R.height() + v[2] / MM) if v[1] == "gap" else v[2] / MM) * (1 if v[3] >= 0 else -1)
        return [(i * dx, j * dy) for j in range(nv + 1) for i in range(nh + 1) if (i, j) != (0, 0)]

    def _step_dialog(self, cv=None):
        from PySide6.QtWidgets import (QDialogButtonBox, QGridLayout, QGroupBox, QComboBox)
        cv = cv or self.active
        if not self.doc or not self._obj_tool() or cv.obj_selection() is None:
            self.statusBar().showMessage("Kopieren in Reihe: erst Objekte markieren", 5000)
            return
        if self._locked_refuse(cv):
            return
        R = self._sel_rect(cv)
        if R is None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Kopieren in Reihe")
        lay = QVBoxLayout(dlg)
        info = QLabel(f"Markierte Objekte ({R.width() * MM:.1f} × {R.height() * MM:.1f} mm) waagerecht und/oder "
                      "senkrecht kopieren – beide Richtungen ergeben ein Raster. Vorschau gestrichelt auf der Seite."
                      .replace(".", ",", 2))
        info.setWordWrap(True)
        lay.addWidget(info)
        rows = {}
        for key, title, dirs, cur in (("h", "Waagerecht", ("nach rechts", "nach links"), self.settings.rep_h),
                                      ("v", "Senkrecht", ("nach unten", "nach oben"), self.settings.rep_v)):
            gb = QGroupBox(title)
            gl = QGridLayout(gb)
            n = QSpinBox()
            n.setRange(0, 500)
            n.setValue(int(cur[0]))
            n.setSuffix(" Kopien")
            mode = QComboBox()
            mode.addItem("Abstand zwischen den Objekten", "gap")
            mode.addItem("Versatz (Mitte zu Mitte)", "offset")
            mode.setCurrentIndex(0 if cur[1] == "gap" else 1)
            val = StepSpin()                    # 340: gestufte Schrittweite
            val.setRange(-10000.0, 10000.0)
            val.setDecimals(2)
            val.setSuffix(" mm")
            val.setValue(float(cur[2]))
            dr = QComboBox()
            for t, sgn in zip(dirs, (1, -1)):
                dr.addItem(t, sgn)
            dr.setCurrentIndex(0 if int(cur[3]) >= 0 else 1)
            gl.addWidget(QLabel("Anzahl"), 0, 0)
            gl.addWidget(n, 0, 1)
            gl.addWidget(dr, 0, 2)
            gl.addWidget(mode, 1, 0, 1, 2)
            gl.addWidget(val, 1, 2)
            lay.addWidget(gb)
            rows[key] = (n, mode, val, dr)
        summ = QLabel("")
        summ.setObjectName("muted")
        lay.addWidget(summ)

        def params():
            return {k: [w[0].value(), w[1].currentData(), w[2].value(), w[3].currentData()] for k, w in rows.items()}

        def upd():
            p = params()
            offs = self._step_offsets(R, p["h"], p["v"])
            cv.set_ghosts(offs)
            nh, nv = p["h"][0], p["v"][0]
            if nh and nv:
                summ.setText(f"Raster {nh + 1} × {nv + 1} – {len(offs)} Kopien")
            else:
                summ.setText(f"{len(offs)} Kopie(n)")
            ok.setEnabled(bool(offs))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok = bb.button(QDialogButtonBox.Ok)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        for n, mode, val, dr in rows.values():
            n.valueChanged.connect(lambda _v: upd())
            val.valueChanged.connect(lambda _v: upd())
            mode.currentIndexChanged.connect(lambda _i: upd())
            dr.currentIndexChanged.connect(lambda _i: upd())
        upd()
        res = dlg.exec()
        cv.set_ghosts(None)
        if res != QDialog.Accepted:
            return
        p = params()
        self.settings.rep_h, self.settings.rep_v = p["h"], p["v"]
        self.settings.save()
        self._step_apply(cv, p["h"], p["v"])

    def _step_apply(self, cv, h, v):
        R = self._sel_rect(cv)
        if R is None or cv.obj_selection() is None:
            return
        offs = self._step_offsets(R, h, v)
        if not offs:
            return
        self._remember_cmd("step", h=list(h), v=list(v), txt="Kopieren in Reihe")
        self._detached_run(cv, lambda: self._step_core(cv, offs))

    def _step_core(self, cv, offs):
        from . import objsel, vecedit as V
        sel = cv.obj_selection()
        if sel is None:
            return
        it, po, idxs = sel
        mapper = po.mapper(it.box, it.ref.rot)
        pdf_offs = []
        for dx, dy in offs:
            M, _A, _Ai = self._disp_to_pdf(mapper, [1, 0, 0, 1, dx, dy])
            pdf_offs.append((M[4], M[5]))
        base = sorted({objsel.base_index(i) for i in idxs})

        def fn(pg):
            data, _n = V.copy_objects(pg, set(base))
            pl, added = V.paste_objects(pg, V.repeat_clip(data, pdf_offs))
            return pl, added
        r = self._vec_run(cv, it, fn, f"{len(offs)} Kopie(n) werden erzeugt …")
        if not r:
            return
        nref, rest, _pl = r
        self._reselect(cv, nref, base + list(rest[0]))
        self.statusBar().showMessage(f"Kopieren in Reihe: {len(offs)} Kopie(n) von {len(base)} Objekt(en) – Original und "
                                     "Kopien markiert; Strg+R wiederholt, Strg+Z nimmt es zurück", 8000)

    # ---- Befehl wiederholen (193) ---------------------------------------------------------------------------------
    def _remember_cmd(self, cmd, **p):
        kind = cmd
        if getattr(self, "_repeating", False) and kind == "dup" and self._last_cmd and self._last_cmd[0] == "xform":
            return
        self._last_cmd = (kind, p)
        if hasattr(self, "a_repeat"):
            self.a_repeat.setText(f"Wiederholen: {p.get('txt', kind)}")
            self.a_repeat.setToolTip(f"Wiederholen: {p.get('txt', kind)} (Strg+R)")

    def _repeat_cmd(self):
        rec = getattr(self, "_last_cmd", None)
        cv = self.active
        if rec is None:
            self.statusBar().showMessage("Strg+R: noch kein Befehl zum Wiederholen", 5000)
            return
        if not self.doc or not self._obj_tool() or (cv.obj_selection() is None
                                                     and not (rec[0] == "xform" and cv.cut_xf_active())):
            self.statusBar().showMessage(f"Strg+R ({rec[1].get('txt', rec[0])}): erst Objekte markieren", 5000)
            return
        if self._locked_refuse(cv):
            return
        kind, p = rec
        self._repeating = True
        try:
            if kind == "xform":
                T = self._xf_repeat_T(cv, p)
                if p.get("copy") or self._copy_on():
                    if cv.obj_selection() is None:          # nur freie Schneidekonturen
                        self._apply_disp_transform(cv, T, p["txt"], copy=True)
                    else:
                        self._copy_transform(cv, T, p["txt"].replace(" (Kopie)", ""), p.get("fix"))
                else:
                    self._apply_disp_transform(cv, T, p["txt"])
            elif kind == "spot":
                self._spot_apply(cv, p["name"], p["lab"], p["target"], p["device"])
            elif kind == "nofill":
                self._remove_fill(cv)
            elif kind == "subs":
                self._subs_tool(cv, p["tool"], p["value"])
            elif kind == "corner":
                self._corner_objects(cv, p["ckind"], p["value"])
            elif kind == "to_fill":
                self._outline_to_fill(cv)
            elif kind == "outline":
                self._outline_apply(cv, p["lw"], p["color"], p["join"], p["cap"])
            elif kind == "opacity":
                self._opacity_apply(cv, p["fill"], p["stroke"])
            elif kind == "overlaps":
                self._remove_overlaps(cv)
            elif kind == "arrange":
                self._arrange(cv, p["how"])
            elif kind == "align":
                self._align(cv, p["how"])
            elif kind == "shape":
                self._shape_op(cv, p["op"], p.get("gap", 0.0))
            elif kind == "color_areas":
                self._color_areas(cv)
            elif kind == "dup":
                self._duplicate_objects()
            elif kind == "step":
                self._step_apply(cv, p["h"], p["v"])
        finally:
            self._repeating = False
        self._last_cmd = rec

    def _xf_repeat_T(self, cv, p):
        """Gespeicherte Transformation für die aktuelle Auswahl: Verschiebung unverändert, Skalierung/Drehung um den
        entsprechenden Fixpunkt der neuen Auswahl."""
        T = [float(v) for v in p["T"]]
        fix = p.get("fix")
        if fix is None:
            return T
        a, b, c, d = T[:4]
        if fix[0] == "abs":
            px, py = fix[1], fix[2]
        else:
            R = cv._xf_R
            if R is None:
                cv._draw_osel()
                R = cv._xf_R
            if R is None:
                return T
            px, py = R.left() + fix[1] * R.width(), R.top() + fix[2] * R.height()
        return [a, b, c, d, px - (a * px + c * py), py - (b * px + d * py)]

    def _on_xform_done(self, cv, d):
        self.active = cv
        kind = d.get("kind")
        txt = {"move": "Verschoben", "scale": "Skaliert", "rot": "Gedreht"}.get(kind, "Verändert")
        if kind == "rot" and d.get("angle") is not None:
            txt = f"Gedreht um {-d['angle']:.1f}°".replace(".", ",")
        fix = self._xf_fixpoint(cv, d["T"])
        if d.get("cuts") and cv.obj_selection() is not None:   # 254: gemischte Auswahl
            self._xform_mixed(cv, d["T"], txt, copy=bool(d.get("copy")))
            return
        if d.get("cuts"):                                   # 248: Schneidekonturen ohne eigenes Objekt
            self._xform_cuts(cv, d["T"], txt, copy=bool(d.get("copy")))
            return
        if d.get("copy"):
            self._copy_transform(cv, d["T"], txt, fix)
            return
        self._apply_disp_transform(cv, d["T"], txt)
        self._remember_cmd("xform", T=list(d["T"]), txt=txt, fix=fix)

    def _xf_fixpoint(self, cv, T):
        """Fixpunkt einer Skalierung/Drehung für „Befehl wiederholen“ (193): frei gesetzter Drehpunkt absolut
        ("abs", x, y), sonst relativ zum Auswahlrahmen ("rel", fx, fy); None bei reiner Verschiebung."""
        a, b, c, d, e, f = (float(v) for v in T)
        if abs(a - 1) < 1e-9 and abs(d - 1) < 1e-9 and abs(b) < 1e-9 and abs(c) < 1e-9:
            return None
        if cv._xf_pivot is not None and cv._xf_pivot_page == cv.current() and cv._xf_mode == "rotate":
            return ("abs", cv._xf_pivot.x(), cv._xf_pivot.y())
        det = (1 - a) * (1 - d) - b * c          # (I − L)·F = t
        R = cv._xf_R
        if abs(det) > 1e-9:
            fx = ((1 - d) * e + c * f) / det
            fy = (b * e + (1 - a) * f) / det
        elif R is not None:
            fx, fy = R.center().x(), R.center().y()
        else:
            return ("rel", 0.5, 0.5)
        if R is None or R.width() < 1e-9 or R.height() < 1e-9:
            return ("rel", 0.5, 0.5)
        return ("rel", (fx - R.left()) / R.width(), (fy - R.top()) / R.height())

    def _copy_transform(self, cv, T, txt, fix=None):
        """Kopie beim Ziehen (192): markierte Objekte kopieren und die Kopie verändern – das Original bleibt; ein
        Durchgang, ein Rückgängig-Schritt."""
        if not self.doc or cv.obj_selection() is None:
            cv.preview_transform(None)
            return
        self.active = cv
        self._apply_disp_transform(cv, T, txt + " (Kopie)", copy=True)
        self._remember_cmd("xform", T=list(T), txt=txt, copy=True, fix=fix)

    def _on_obj_nudge(self, cv, dx, dy):
        """Pfeiltasten (Punkt 162): sofort als Vorschau, geschrieben nach kurzer Pause (ein Rückgängig-Schritt)."""
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None and not cv.cut_xf_active():
            return
        step = float(getattr(self.settings, "nudge_mm", 0.1)) / MM
        acc = getattr(self, "_nudge", None)
        if acc is None or acc[0] is not cv:
            acc = [cv, 0.0, 0.0]
        acc[1] += dx * step
        acc[2] += dy * step
        self._nudge = acc
        cv.preview_transform([1, 0, 0, 1, acc[1], acc[2]])
        self.statusBar().showMessage(f"Verschieben: {acc[1] * MM:+.2f} / {acc[2] * MM:+.2f} mm".replace(".", ","), 3000)
        if not hasattr(self, "_nudge_timer"):
            from PySide6.QtCore import QTimer
            self._nudge_timer = QTimer(self)
            self._nudge_timer.setSingleShot(True)
            self._nudge_timer.timeout.connect(self._nudge_apply)
        self._nudge_timer.start(450)

    def _nudge_apply(self):
        acc = getattr(self, "_nudge", None)
        self._nudge = None
        if acc is None:
            return
        cv, dx, dy = acc
        cv._xf_preview = None
        if abs(dx) < 1e-6 and abs(dy) < 1e-6:
            cv._xf_redraw()
            return
        self._apply_disp_transform(cv, [1, 0, 0, 1, dx, dy], "Verschoben")
        self._remember_cmd("xform", T=[1, 0, 0, 1, dx, dy], txt="Verschoben")

    # ---- Zeichnen ----------------------------------------------------------------------------------------------
    def _draw_bar(self):
        from PySide6.QtWidgets import QPushButton, QToolButton as TB
        w = QWidget()
        w.setObjectName("toolbar")
        lay = FlowRow(w)                     # bricht bei Platzmangel um (1.15.6)
        lay.setContentsMargins(10, 4, 10, 4)
        self.dr_title = QLabel("Rechteck:")
        lay.addWidget(self.dr_title)
        self.dr_sp = {}
        self.dr_lab = {}
        for key, lab in (("x", "X"), ("y", "Y"), ("w", "B"), ("h", "H")):
            ql = QLabel(lab)
            self.dr_lab[key] = ql
            lay.addWidget(ql)
            sp = self._mm_spin(-100000.0 if key in "xy" else 0.1, 100000.0, 1)
            sp.setValue(10.0 if key in "xy" else 50.0)
            self.dr_sp[key] = sp
            lay.addWidget(sp)
        ql = QLabel("Länge")                                # 268: Linie – Länge und Winkel
        self.dr_lab["len"] = ql
        lay.addWidget(ql)
        sp = self._mm_spin(0.1, 100000.0, 1)
        sp.setValue(100.0)
        self.dr_sp["len"] = sp
        lay.addWidget(sp)
        ql = QLabel("Winkel")
        self.dr_lab["ang"] = ql
        lay.addWidget(ql)
        sp = self._mm_spin(-360.0, 360.0, 1, " °", 70)
        sp.setValue(0.0)
        sp.setToolTip("0° = waagerecht nach rechts, 90° = senkrecht nach oben")
        self.dr_sp["ang"] = sp
        lay.addWidget(sp)
        ql = QLabel("Radius")
        self.dr_lab["r"] = ql
        lay.addWidget(ql)
        sp = self._mm_spin(0.0, 10000.0, 1, " mm", 70)
        sp.setValue(float(getattr(self.settings, "draw_radius_mm", 0.0)))
        sp.valueChanged.connect(lambda v: (setattr(self.settings, "draw_radius_mm", float(v)), self.settings.save()))
        self.dr_sp["r"] = sp
        lay.addWidget(sp)
        b = QPushButton("Erzeugen")
        b.setToolTip("Form mit diesen Maßen erzeugen (X/Y = oben links auf der angezeigten Seite)")
        b.clicked.connect(self._draw_numeric)
        lay.addWidget(b)
        lay.addSpacing(8)
        self.dr_fill = TB()
        self.dr_fill.setPopupMode(TB.InstantPopup)
        self.dr_stroke = TB()
        self.dr_stroke.setPopupMode(TB.InstantPopup)
        for btn, which in ((self.dr_fill, "fill"), (self.dr_stroke, "stroke")):
            m = QMenu(btn)
            m.addAction("Farbe …", lambda wh=which: self._draw_color(wh, "pick"))
            m.addAction("Keine", lambda wh=which: self._draw_color(wh, "none"))
            btn.setMenu(m)
        lay.addWidget(QLabel("Fläche"))
        lay.addWidget(self.dr_fill)
        lay.addWidget(QLabel("Kontur"))
        lay.addWidget(self.dr_stroke)
        sp = self._mm_spin(0.0, 50.0, 2, " mm", 70)
        sp.setValue(float(getattr(self.settings, "draw_lw_mm", 0.25)))
        sp.setToolTip("Konturbreite (0 = Haarlinie)")
        sp.valueChanged.connect(lambda v: (setattr(self.settings, "draw_lw_mm", float(v)), self.settings.save()))
        self.dr_lw = sp
        lay.addWidget(sp)
        self.dr_cut = QCheckBox("Als Schneidekontur")
        self.dr_cut.setChecked(bool(getattr(self.settings, "draw_cut", False)))
        self.dr_cut.setToolTip("Statt eines Druckobjekts eine PrimeView-Schneidekontur (Spotfarbe aus den Einstellungen, "
                               "Vorgabe CutPath) erzeugen")
        self.dr_cut.toggled.connect(lambda on: (setattr(self.settings, "draw_cut", bool(on)), self.settings.save(),
                                                self._draw_color_labels()))
        lay.addWidget(self.dr_cut)
        self.dr_art = self._art_combo("kiss")              # 259: Kiss-cut / Flex-cut (nicht gespeichert)
        self.dr_art.setEnabled(self.dr_cut.isChecked())
        self.dr_cut.toggled.connect(self.dr_art.setEnabled)
        self.dr_art.currentIndexChanged.connect(lambda _i: self._draw_color_labels())
        lay.addWidget(self.dr_art)
        self.dr_snap = QCheckBox("Fang")
        self.dr_snap.setChecked(bool(getattr(self.settings, "snap_on", True)))
        self.dr_snap.toggled.connect(lambda on: self.a_snap.setChecked(on))
        lay.addWidget(self.dr_snap)
        lay.addStretch(1)
        self._draw_color_labels()
        self._draw_bar_mode("rect")
        return w

    def _draw_bar_mode(self, kind):
        """Felder der Zeichenleiste je Werkzeug: Rechteck/Ellipse (B, H, Radius) bzw. Linie (Länge, Winkel, 268)."""
        line = kind == "line"
        for k in ("w", "h", "r"):
            self.dr_sp[k].setVisible(not line)
            self.dr_lab[k].setVisible(not line)
        for k in ("len", "ang"):
            self.dr_sp[k].setVisible(line)
            self.dr_lab[k].setVisible(line)
        if line:
            self.dr_title.setText("Linie:")
        self._draw_color_labels()

    @staticmethod
    def _spec_text(spec):
        if not spec:
            return "keine"
        if spec[0] == "cmyk":
            return "CMYK " + "/".join(f"{float(v) * 100:g}" for v in spec[1])
        if spec[0] == "rgb":
            return "RGB " + "/".join(f"{round(float(v) * 255):d}" for v in spec[1])
        if spec[0] == "gray":
            return f"Grau {(1 - float(spec[1][0])) * 100:g} %"
        if spec[0] == "spot":
            return f"{spec[1]}" + (f" {float(spec[3]) * 100:g} %" if float(spec[3]) < 0.999 else "")
        return "?"

    def _spec_rgb(self, spec):
        """Anzeigefarbe einer Zeichenfarbe (CMYK über das Profil der Seitenanzeige wie „Farbe zuordnen“)."""
        from . import colors, objsel
        try:
            if spec[0] == "cmyk":
                return tuple(int(v) for v in colors.cmyk_to_rgb(*spec[1])[:3])
            if spec[0] == "rgb":
                return tuple(int(round(float(v) * 255)) for v in spec[1])
            if spec[0] == "gray":
                return (int(round(float(spec[1][0]) * 255)),) * 3
            if spec[0] == "spot":
                return tuple(int(v) for v in objsel._lab_rgb(spec[2])[:3])
        except Exception:
            pass
        return None

    def _swatch_icon(self, rgb):
        from PySide6.QtGui import QPixmap, QPainter, QColor, QIcon
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setPen(QColor(136, 136, 136))
        if rgb is None:
            p.setBrush(QColor(255, 255, 255))
            p.drawRect(0, 0, 13, 13)
            p.setPen(QColor(200, 40, 40))
            p.drawLine(1, 12, 12, 1)
        else:
            p.setBrush(QColor(*rgb))
            p.drawRect(0, 0, 13, 13)
        p.end()
        return QIcon(pm)

    def _draw_color_labels(self):
        from PySide6.QtCore import Qt as _Qt
        cut = self.dr_cut.isChecked()
        for btn, spec in ((self.dr_fill, self.settings.draw_fill), (self.dr_stroke, self.settings.draw_stroke)):
            btn.setText(self._spec_text(spec))
            btn.setIcon(self._swatch_icon(self._spec_rgb(spec) if spec else None))
            btn.setToolButtonStyle(_Qt.ToolButtonTextBesideIcon)
        for wdg in (self.dr_fill, self.dr_stroke, self.dr_lw):
            wdg.setEnabled(not cut)
        if getattr(self, "a_line", None) is not None and self.a_line.isChecked():
            self.dr_fill.setEnabled(False)               # Linie: nur Kontur

    def _draw_color(self, which, how):
        """Farbe für Fläche bzw. Kontur neuer Formen (195, seit 1.15.1): derselbe Dialog wie „Farbe zuordnen“ –
        Spotfarbe, CMYK, RGB, Graustufen mit Palette und „zuletzt verwendet“ – oder keine."""
        spec = None
        if how == "pick":
            from .recolor_dialog import SpotPickDialog
            cur = getattr(self.settings, "draw_" + which) or []
            init, mode, last_name = {}, getattr(self.settings, "sel_color_mode", "spot"), self.settings.sel_spot_last
            if cur and cur[0] in ("cmyk", "rgb", "gray"):
                init[cur[0]] = [float(v) for v in cur[1]]
                mode = cur[0]
            elif cur and cur[0] == "spot":
                mode, last_name = "spot", cur[1]
            self._libs_changed()
            what = "Fläche" if which == "fill" else "Kontur"
            dlg = SpotPickDialog(1, {"neue Form": 1}, self, manage_libs=self.spot_libraries, last_target="both",
                                 last_name=last_name, modes=True, init=init, last_mode=mode,
                                 recent=list(getattr(self.settings, "color_recent", []) or []),
                                 picker=self.pick_page_color,
                                 info=f"{what} für neu gezeichnete Rechtecke und Ellipsen – eine Spotfarbe aus der "
                                      "Bibliothek oder CMYK-, RGB- bzw. Graustufenwerte. Gilt für alle folgenden Formen.")
            dlg.setWindowTitle(f"Farbe der {what} (neue Formen)")
            if dlg.exec() != QDialog.Accepted:
                return
            dev = dlg.device()
            if dev is None:
                ch = dlg.choice()
                if ch is None:
                    return
                name, lab, _t = ch
                spec = ["spot", name, [round(float(v), 2) for v in lab], 1.0]
                self.settings.sel_spot_last = name
            else:
                spec = [dev[0], [float(v) for v in dev[1]]]
                ent = dlg.recent_entry()
                if ent is not None:
                    rec = [e for e in (getattr(self.settings, "color_recent", []) or []) if list(e) != ent]
                    self.settings.color_recent = [ent] + rec[:15]
            self.settings.sel_color_mode = dlg.mode()
        if which == "fill":
            self.settings.draw_fill = spec or []
        else:
            self.settings.draw_stroke = spec or []
        self.settings.save()
        self._draw_color_labels()

    def _draw_fill_size(self):
        pass

    def _on_draw_done(self, cv, d):
        it = cv._item_by_uid(d["uid"])
        if it is None or not self.doc:
            return
        self.active = cv
        if d.get("kind") == "line":
            self._make_line(cv, it, d["pts"], closed=bool(d.get("closed")))
            return
        r = d["rect"]
        self._make_shape(cv, it, d["kind"], r.left(), r.top(), r.width(), r.height())

    def _draw_numeric(self):
        cv = self.active
        it = cv.current_item() if self.doc else None
        if it is None:
            return
        ox, oy = self._page_origin(cv, it)
        if self.a_line.isChecked():                      # 268: Start, Länge, Winkel
            import math as _m
            x, y = self.dr_sp["x"].value() / MM + ox, self.dr_sp["y"].value() / MM + oy
            ln = self.dr_sp["len"].value() / MM
            a = _m.radians(self.dr_sp["ang"].value())
            self._make_line(cv, it, [(x, y), (x + ln * _m.cos(a), y - ln * _m.sin(a))])
            return
        kind = "rect" if self.a_rect.isChecked() else "ellipse"
        x, y = self.dr_sp["x"].value() / MM + ox, self.dr_sp["y"].value() / MM + oy
        w, h = self.dr_sp["w"].value() / MM, self.dr_sp["h"].value() / MM
        self._make_shape(cv, it, kind, x, y, w, h)

    def _make_line(self, cv, it, pts, closed=False):
        """268: Linie/Linienzug (Punkte in Seitenkoordinaten wie angezeigt) als Konturobjekt bzw. als offene
        Schneidekontur (Kiss-cut oder Flex-cut, z. B. Abrisslinie) erzeugen; das Objekt bleibt markiert."""
        from . import cutshape, vecedit as V
        from .document import _uid
        if len(pts) < 2:
            return
        po, mapper = cv.obj_context(it)
        _M, _A, Ai = self._disp_to_pdf(mapper, [1, 0, 0, 1, 0, 0])
        pp = [(Ai[0] * a + Ai[2] * b + Ai[4], Ai[1] * a + Ai[3] * b + Ai[5]) for a, b in pts]
        ops = [V._ins(list(pp[0]), "m")] + [V._ins(list(q), "l") for q in pp[1:]]
        if closed:                                          # 275: auf den Startpunkt geschlossen
            ops.append(V._ins([], "h"))
        ln = sum(((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                 for i in range(len(pts) - 1))
        ox, oy = self._page_origin(cv, it)
        self.dr_sp["x"].setValue((pts[0][0] - ox) * MM)
        self.dr_sp["y"].setValue((pts[0][1] - oy) * MM)
        if len(pts) == 2:
            import math as _m
            self.dr_sp["len"].setValue(ln * MM)
            self.dr_sp["ang"].setValue(round(_m.degrees(_m.atan2(-(pts[1][1] - pts[0][1]), pts[1][0] - pts[0][0])), 1))
        what = "Linie" if len(pts) == 2 else (f"geschlossener Linienzug ({len(pts)} Punkte)" if closed
                                               else f"Linienzug ({len(pts)} Punkte)")
        if self.dr_cut.isChecked():
            subs = V.subpaths_from_ops(ops)
            if closed:                                      # geschlossen: normale Form-Kontur (mit Fläche)
                g = V.subpaths_geom(subs)
                dsc = cutshape.with_bez(cutshape.to_desc(g), V.subs_to_tuple(subs)) if g is not None else None
            else:
                dsc = cutshape.line_desc(subs)
            if dsc is None:
                return
            art = self.dr_art.currentData() or "kiss"
            cname, lab = self._shape_target(recolor.CUT, art)
            si, pi = it.ref.src, it.ref.index
            k = (si, pi, recolor.CUT, cname, tuple(lab), 0.0, False, True, next(_uid))
            new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
            new_sel[k] = cutshape.SHAPE_ONLY
            new_shapes[k] = dsc
            self._pages_before = list(self.doc.pages)
            try:
                self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                           "Schneidekontur wird erzeugt …")
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"Schneidekontur erzeugen fehlgeschlagen:\n{e}")
                return
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
            kind_t = "Flex-cut" if art == "flex" else "Kiss-cut"
            self.statusBar().showMessage(f"{what} als {'' if closed else 'offene '}{kind_t}-Schneidekontur ({cname}) erzeugt: "
                                         f"{ln * MM:.1f} mm (Strg+Z)".replace(".", ",")
                                         , 10000)
            return
        stroke = self.settings.draw_stroke or None
        if not stroke:
            stroke = ("gray", (0.0,))                     # ohne Konturfarbe: schwarz (eine Linie braucht eine Kontur)
        stroke = (stroke[0], tuple(stroke[1])) if stroke[0] in ("cmyk", "rgb", "gray") else \
            (stroke[0], stroke[1], tuple(stroke[2]), stroke[3])
        lw = float(self.dr_lw.value()) / MM
        res = self._vec_run(cv, it, lambda pg: V.append_shape(pg, ops, None, stroke, lw), f"{what} wird erzeugt …")
        if not res:
            return
        nref, rest, _pl = res
        if rest and rest[0]:
            self._reselect(cv, nref, rest[0])
        self.statusBar().showMessage(f"{what} erzeugt und markiert: {ln * MM:.1f} mm – Rechtsklick für Farbe, Umriss; "
                                     "V = Objekte auswählen; Strg+Z nimmt es zurück".replace(".", ","), 8000)
        return rest[0] if rest else None

    def _make_shape(self, cv, it, kind, x, y, w, h):
        """Rechteck/Ellipse (Seitenkoordinaten wie angezeigt) als neues Objekt bzw. als Schneidekontur erzeugen."""
        from . import cutshape, objsel, vecedit as V
        from .document import _uid
        po, mapper = cv.obj_context(it)
        _M, _A, Ai = self._disp_to_pdf(mapper, [1, 0, 0, 1, 0, 0])
        r = float(self.dr_sp["r"].value()) / MM if kind == "rect" else 0.0
        ops_d = V.rect_ops(x, y, w, h, r) if kind == "rect" else V.ellipse_ops(x + w / 2, y + h / 2, w / 2, h / 2)
        ops = []
        for ins in ops_d:                                 # Anzeige → PDF-Seitenraum
            op = str(ins.operator)
            v = [float(a) for a in ins.operands]
            if op == "re":
                xx, yy, ww, hh = v
                pts = [(xx, yy), (xx + ww, yy), (xx + ww, yy + hh), (xx, yy + hh)]
                pp = [(Ai[0] * a + Ai[2] * b + Ai[4], Ai[1] * a + Ai[3] * b + Ai[5]) for a, b in pts]
                ops += [V._ins(list(pp[0]), "m")] + [V._ins(list(q), "l") for q in pp[1:]] + \
                    [V.CSI([], V.OP("h"))]
                continue
            out = []
            for i in range(0, len(v), 2):
                a, b = v[i], v[i + 1]
                out += [Ai[0] * a + Ai[2] * b + Ai[4], Ai[1] * a + Ai[3] * b + Ai[5]]
            ops.append(V._ins(out, op))
        ox, oy = self._page_origin(cv, it)
        self.dr_sp["x"].setValue((x - ox) * MM)
        self.dr_sp["y"].setValue((y - oy) * MM)
        self.dr_sp["w"].setValue(w * MM)
        self.dr_sp["h"].setValue(h * MM)
        name = "Rechteck" if kind == "rect" else "Ellipse"
        if self.dr_cut.isChecked():
            subs = V.subpaths_from_ops(ops)
            g = V.subpaths_geom(subs)
            dsc = cutshape.to_desc(g) if g is not None else None
            if dsc is None:
                return
            dsc = cutshape.with_bez(dsc, V.subs_to_tuple(subs))
            si, pi = it.ref.src, it.ref.index
            cname, lab = self._shape_target(recolor.CUT, self.dr_art.currentData() or "kiss")
            k = (si, pi, recolor.CUT, cname, tuple(lab), 0.0, True, True, next(_uid))
            new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
            new_sel[k] = cutshape.SHAPE_ONLY
            new_shapes[k] = dsc
            self._pages_before = list(self.doc.pages)
            try:
                self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                           "Schneidekontur wird erzeugt …")
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"Schneidekontur erzeugen fehlgeschlagen:\n{e}")
                return
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
            self.statusBar().showMessage(f"{name} als Schneidekontur ({cname}) erzeugt: {w * MM:.1f} × {h * MM:.1f} mm "
                                         "(Strg+Z)".replace(".", ","), 8000)
            return
        fill = self.settings.draw_fill or None
        stroke = self.settings.draw_stroke or None
        fill = (fill[0], tuple(fill[1])) if fill and fill[0] in ("cmyk", "rgb", "gray") else \
            ((fill[0], fill[1], tuple(fill[2]), fill[3]) if fill else None)
        stroke = (stroke[0], tuple(stroke[1])) if stroke and stroke[0] in ("cmyk", "rgb", "gray") else \
            ((stroke[0], stroke[1], tuple(stroke[2]), stroke[3]) if stroke else None)
        lw = float(self.dr_lw.value()) / MM
        res = self._vec_run(cv, it, lambda pg: V.append_shape(pg, ops, fill, stroke, lw), f"{name} wird erzeugt …")
        if not res:
            return
        nref, rest, _pl = res
        if rest and rest[0]:                                  # neue Form markieren (196)
            self._reselect(cv, nref, rest[0])
        self.statusBar().showMessage(f"{name} erzeugt und markiert: {w * MM:.1f} × {h * MM:.1f} mm – Rechtsklick für Farbe, "
                                     "Umriss, Ecken; V = Objekte auswählen; Strg+Z nimmt es zurück".replace(".", ","), 8000)
        _ = objsel
        return rest[0]

    # ---- Zwischenablage (Punkt 157) ---------------------------------------------------------------------------
    def _cut_clip_data(self, cv):
        """252: markierte Schneidekonturen für die Zwischenablage – Form in Anzeige-Koordinaten der Seite samt Werten
        (Spotfarbe, Abstand, Löcher, Ecken, Überfüllung, Gruppe). Gebundene Konturen (Bildumriss, Auswahl, Farbregel,
        Linie der Datei) werden mit ihrem aktuellen Umriss als freie Form übernommen. None ohne Konturauswahl."""
        from . import cutshape, spotlib, spots
        from .canvas import _closed_area
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return None
        it, units = sel
        si, pi = it.ref.src, it.ref.index
        _po, mapper = cv.obj_context(it)
        _M, A, _Ai = self._disp_to_pdf(mapper, [1, 0, 0, 1, 0, 0])
        out = []
        for u in units:
            if u.get("member"):
                continue
            keys = [k for k in (u.get("keys") or [u.get("key")]) if k is not None]
            if cv.cut_xf_ok([u]):
                for k in keys:
                    out.append({"vals": tuple(k[2:8]), "rest": tuple(k[9:]),
                                "desc": cutshape.transform(self.doc.sel_shape[k], A)})
                continue
            g = u.get("area")
            if g is None:
                g = _closed_area(u.get("line"))
            dsc = cutshape.to_desc(g) if g is not None and not g.is_empty else None
            if dsc is None:
                continue
            name = self._unit_spot(si, pi, u)
            lab = recolor.SHAPE_DEFAULT[recolor.CUT][1]
            try:
                hit = spotlib.lookup(name, spots.libs())
                if hit:
                    lab = tuple(round(float(v), 2) for v in hit[0])
            except Exception:
                pass
            if u["kind"] == "sel" and keys and len(keys[0]) > 4:
                lab = tuple(keys[0][4])
            rest = ()
            if u["kind"] == "sel" and keys and recolor.cut_bleed_of(keys[0]) is not None:
                rest = (recolor.cut_bleed_of(keys[0]),)
            out.append({"vals": (recolor.CUT, name, tuple(lab), 0.0, True, True), "rest": rest,
                        "desc": cutshape.transform(dsc, A)})
        return out or None

    def _paste_cuts(self, cv, it, clip):
        """252: Schneidekonturen aus der Zwischenablage als freie Konturen auf die Seite it (gleiche Stelle).
        Rückgabe: neue Schlüssel bzw. None."""
        from . import cutshape
        from .document import _uid
        if not clip or it is None:
            return None
        si, pi = it.ref.src, it.ref.index
        _po, mapper = cv.obj_context(it)
        _M, _A, Ai = self._disp_to_pdf(mapper, [1, 0, 0, 1, 0, 0])
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        want, gmap = [], {}
        for e in clip:
            k = (si, pi) + tuple(e["vals"]) + (next(_uid),) + tuple(e["rest"])
            g = recolor.cut_group_of(k)
            if g is not None:
                if g not in gmap:
                    gmap[g] = next(_uid)
                k = recolor.with_cut_group(k, gmap[g])
            new_sel[k] = cutshape.SHAPE_ONLY
            new_shapes[k] = cutshape.transform(e["desc"], Ai)
            want.append(k)
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                       "Schneidekonturen werden eingefügt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekonturen einfügen fehlgeschlagen:\n{e}")
            return None
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        return want

    def _copy_objects(self, quiet=False):
        """Strg+C mit Objektauswahl: markierte Objekte in die interne Zwischenablage (ohne Zuweisungen); seit 1.15.15
        auch markierte Schneidekonturen (252), bei gemischter Auswahl beides (254)."""
        if not self.doc or not self._obj_tool():
            return False
        cv = self.active
        sel = cv.obj_selection()
        cuts = self._cut_clip_data(cv) if (cv.cut_selection() is not None
                                           and (sel is None or cv.mixed_selection())) else None
        if sel is None:
            if not cuts:
                return False
            self._cut_clip = cuts
            self._obj_clip = None
            if not quiet:
                self.statusBar().showMessage(f"{len(cuts)} Schneidekontur(en) kopiert – Strg+V fügt sie an gleicher "
                                             "Stelle ein (auch auf einer anderen Seite)", 8000)
            return True
        self._cut_clip = cuts
        from . import objsel, vecedit as V
        it, po, idxs = sel
        base = {objsel.base_index(i) for i in idxs}
        whole = {i for i in idxs if isinstance(i, int)}
        part_sel = {}                                   # 296: aus aufgehobenen Kombinationen nur markierte Teile
        for i in idxs:
            if isinstance(i, tuple) and i[0] not in whole:
                ks = objsel.item_parts(i)
                if ks:
                    part_sel.setdefault(i[0], set()).update(ks)
        path = self.doc.sources[it.ref.src].path
        src, one, _n = objsel.prepared_page(path, it.ref.index)
        try:
            data, n = V.copy_objects(V.Page(one, objsel.raw_cached(path, it.ref.index)), base, part_sel)
        except V.Refused as e:
            self.statusBar().showMessage(f"Kopieren nicht möglich: {e}", 8000)
            return True
        finally:
            for p in (one, src):
                try:
                    p.close()
                except Exception:
                    pass
        self._obj_clip = data
        if not quiet:
            extra = f" und {len(cuts)} Schneidekontur(en)" if cuts else ""
            self.statusBar().showMessage(f"{n} Objekt(e){extra} kopiert – Strg+V fügt sie an gleicher Stelle ein (auch "
                                         "auf einer anderen Seite oder in einer anderen Datei)", 8000)
        return True

    def _cut_objects(self):
        """Strg+X mit Objektauswahl: kopieren und löschen (ein Rückgängig-Schritt); gesperrte Objekte bleiben."""
        if not self.doc or not self._obj_tool():
            return
        cv = self.active
        if cv.cut_selection() is not None:                 # 252/254: Schneidekonturen (auch gemischt)
            if self._copy_objects(quiet=True):
                self.delete_pages()
                self.statusBar().showMessage("Ausgeschnitten – Strg+V fügt an gleicher Stelle ein", 8000)
            return
        sel = cv.obj_selection()
        if sel is None or self._locked_refuse(cv):
            return
        n = len(sel[2])
        old = getattr(self, "_obj_clip", None)
        self._obj_clip = None
        if not self._copy_objects(quiet=True) or self._obj_clip is None:
            self._obj_clip = old
            return
        self._delete_sel(cv)
        self.statusBar().showMessage(f"{n} Objekt(e) ausgeschnitten – Strg+V fügt sie an gleicher Stelle ein", 8000)

    def _paste_objects(self, data=None, label="eingefügt", it=None, cv=None):
        fw = QApplication.focusWidget()
        if fw is not None and (fw.inherits("QAbstractSpinBox") or fw.inherits("QLineEdit")):
            le = fw.lineEdit() if hasattr(fw, "lineEdit") else fw
            le.paste()
            return
        if isinstance(data, bool):                          # Aufruf über die Tastenkombination: Qt übergibt „checked“
            data = None
        cut_clip = getattr(self, "_cut_clip", None) if data is None else None
        data = data or getattr(self, "_obj_clip", None)
        if self.doc and not data and cut_clip:              # 252: nur Schneidekonturen in der Zwischenablage
            cv = cv or self.active
            it = it or cv.current_item()
            if not self.a_select.isChecked():
                self.a_select.setChecked(True)
            want = self._paste_cuts(cv, it, cut_clip)
            if want:
                self._select_cut_keys(cv, want)
                self.statusBar().showMessage(f"{len(want)} Schneidekontur(en) {label} – an gleicher Stelle · Strg+Z "
                                             "nimmt es zurück", 8000)
            return
        if not self.doc or not data:
            self.statusBar().showMessage("Zwischenablage für Objekte ist leer – mit „Objekte auswählen“ markieren und "
                                         "Strg+C", 5000)
            return
        from . import vecedit as V
        cv = cv or self.active
        it = it or cv.current_item()
        if it is None:
            return
        if not self.a_select.isChecked():
            self.a_select.setChecked(True)
        n_undo0 = len(self.doc._undo)
        res = self._vec_run(cv, it, lambda pg: V.paste_objects(pg, data), "Objekte werden eingefügt …")
        if not res:
            return
        nref, rest, _pl = res
        self._reselect(cv, nref, rest[0])
        extra = ""
        if cut_clip:                                        # 254: mitkopierte Schneidekonturen dazu
            want = self._paste_cuts(cv, cv.current_item(), cut_clip)
            if len(self.doc._undo) > n_undo0 + 1:
                self.doc.squash_undo(n_undo0)
            if want:
                self._select_cut_keys(cv, want, keep_objs=True)
                extra = f" und {len(want)} Schneidekontur(en)"
        self.statusBar().showMessage(f"{len(rest[0])} Objekt(e){extra} {label} – an gleicher Stelle, obenauf · Text auf "
                                     "dieser Seite ist jetzt in Kurven – Strg+Z nimmt es zurück", 8000)

    def _duplicate_objects(self):
        """Strg+D mit Objektauswahl: an gleicher Stelle duplizieren (wie CorelDRAW), Zwischenablage bleibt; seit 1.15.15
        auch freie Schneidekonturen (252) bzw. gemischt (254)."""
        cv = self.active
        if self._obj_tool() and cv.cut_xf_active() and cv.obj_selection() is None:
            self._xform_cuts(cv, [1, 0, 0, 1, 0, 0], "Dupliziert", copy=True)
            return True
        if self._obj_tool() and cv.cut_selection() is not None and cv.obj_selection() is None:
            clip = self._cut_clip_data(cv)                  # 252: gebundene Konturen als freie Kopie
            want = self._paste_cuts(cv, cv.current_item(), clip) if clip else None
            if want:
                self._select_cut_keys(cv, want)
                self.statusBar().showMessage(f"{len(want)} Schneidekontur(en) dupliziert – als freie Kontur an gleicher "
                                             "Stelle · Strg+Z", 8000)
            return True
        if self._obj_tool() and cv.mixed_selection() and cv._xf_cut:
            self._xform_mixed(cv, [1, 0, 0, 1, 0, 0], "Dupliziert", copy=True)
            return True
        if not self._obj_tool() or self.active.obj_selection() is None:
            return False
        keep = getattr(self, "_obj_clip", None)
        if self._copy_objects(quiet=True):
            data = getattr(self, "_obj_clip", None)
            self._obj_clip = keep
            if data:
                self._paste_objects(data, "dupliziert")
                self._remember_cmd("dup", txt="Duplizieren")
        return True

    # ---- Ecken ganzer Objekte (Punkt 159) ---------------------------------------------------------------------
    def _subs_tool(self, cv, tool, value=None):
        """Rundungen schärfen bzw. Glätten für ganze Objekte (seit 1.14.0, Punkte 183/184); value: ohne Dialog."""
        if self._locked_refuse(cv):
            return
        from PySide6.QtWidgets import QInputDialog
        from . import objsel, nodetools as NT, vecedit as V
        sel = cv.obj_selection()
        if sel is None:
            return
        it, _po, idxs = sel
        base = {objsel.base_index(i) for i in idxs}
        last = getattr(self, "_subs_tool_last", {"sharpen": 3.0, "smooth": 0.1})
        if tool == "sharpen":
            def calc(vv, subs):
                new, n = NT.sharpen_subs(subs, None, vv / MM)
                return (new if n else None), (f"{n} Rundung(en)" if n else None)
            v, ok = (value, True) if value is not None else self._preview_value(
                cv, "Rundungen schärfen", "Rundungen zwischen zwei Geraden bis Radius:", last["sharpen"], 0.01,
                10000.0, 2, calc)
            fn = lambda subs: NT.sharpen_subs(subs, None, v / MM)            # noqa: E731
            name = "Rundungen geschärft"
        else:
            def calc(vv, subs):
                new, b, a = NT.smooth_subs(subs, None, tol=vv / MM)
                return (new if a < b else None), (f"Knoten {b} → {a}" if a < b else None)
            v, ok = (value, True) if value is not None else self._preview_value(
                cv, "Glätten / Knoten reduzieren", "Toleranz (Ecken ab 40° bleiben):", last["smooth"], 0.005, 20.0,
                3, calc)

            def fn(subs):
                new, b, a = NT.smooth_subs(subs, None, tol=v / MM)
                fn.stat[0] += b
                fn.stat[1] += a
                return new, (1 if a < b else 0)
            fn.stat = [0, 0]
            name = "Geglättet"
        if not ok:
            return
        self._subs_tool_last = dict(last, **{tool: v})
        self._remember_cmd("subs", tool=tool, value=v, txt=name)
        res = self._vec_run(cv, it, lambda pg: V.object_subs_edit(pg, base, fn), f"{name} …")
        if res is False or (res and not res[1][0]):
            self.statusBar().showMessage(f"{name}: nichts geändert", 6000)
            return
        if not res:
            return
        nref, rest, _pl = res
        self._reselect(cv, nref, sorted(base))
        extra = f" ({fn.stat[0]} → {fn.stat[1]} Knoten)" if tool == "smooth" else f": {rest[0]}"
        self.statusBar().showMessage(f"{name}{extra} – Strg+Z nimmt es zurück", 8000)

    def _preview_value(self, cv, title, label, value, lo, hi, dec, calc, stepped=False):
        """270: Wert abfragen mit Vorschau auf der Seite. calc(v, subs) -> (neue Teilpfade, Hinweis) je Objekt der
        Auswahl (Teilpfade in Seitenkoordinaten der Quelle). Rückgabe (Wert, ok)."""
        from PySide6.QtWidgets import QDoubleSpinBox, QDialogButtonBox
        from . import objsel, vecedit as V
        sel = cv.obj_selection()
        if sel is None:
            return value, False
        it, po, idxs = sel
        orig = []
        try:
            path = self.doc.sources[it.ref.src].path
            _s, one, _n = objsel.prepared_page(path, it.ref.index)
            pg = V.Page(one, objsel.raw_cached(path, it.ref.index))
            for i in sorted({objsel.base_index(i) for i in idxs}):
                o = po.objs[i]
                if o.kind in V.SHAPEABLE:
                    orig.append(V.object_subpaths(pg, i))
        except Exception:
            orig = []
        mapper = po.mapper(it.box, it.ref.rot)
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        lay = QVBoxLayout(dlg)
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        sp = StepSpin() if stepped else QDoubleSpinBox()     # 303: gestufte Schrittweite
        sp.setRange(lo, hi)
        sp.setDecimals(dec)
        sp.setSingleStep(10 ** -dec * (10 if dec >= 2 else 1))
        sp.setSuffix(" mm")
        sp.setValue(value)
        row.addWidget(sp)
        lay.addLayout(row)
        cb = QCheckBox("Vorschau")
        cb.setChecked(bool(getattr(self.settings, "tool_preview", True)))
        lay.addWidget(cb)
        info = QLabel("")
        info.setObjectName("muted")
        lay.addWidget(info)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        tm = QTimer(dlg)
        tm.setSingleShot(True)

        def run():
            if not cb.isChecked() or not orig:
                cv.set_tool_preview(None, None)
                info.setText("" if orig else "Vorschau nicht verfügbar")
                return
            polys, notes = [], []
            for subs in orig:
                try:
                    new, note = calc(sp.value(), subs)
                except Exception:
                    new, note = None, None
                if note:
                    notes.append(note)
                for sb in (new or []):
                    pts = [mapper(q) for q in V.flatten(sb)]
                    polys.append((pts, bool(sb.get("closed"))))
            cv.set_tool_preview(it, polys)
            info.setText(" · ".join(notes[:3]) + (" …" if len(notes) > 3 else ""))
        tm.timeout.connect(run)
        sp.valueChanged.connect(lambda _v: tm.start(150))
        cb.toggled.connect(lambda _v: tm.start(0))
        run()
        ok = dlg.exec() == QDialog.Accepted
        cv.set_tool_preview(None, None)
        self.settings.tool_preview = cb.isChecked()
        return sp.value(), ok

    def _corner_objects(self, cv, kind, value=None):
        if self._locked_refuse(cv):
            return
        from . import objsel, vecedit as V
        sel = cv.obj_selection()
        if sel is None:
            return
        it, po, idxs = sel
        names = {"round": "Ecken abrunden", "scallop": "Ecken mit Kerbe", "chamfer": "Ecken abschrägen (Fase)"}
        last = getattr(self, "_corner_last", {}).get(kind, 3.0)

        def calc(v, subs):
            new, n, li = V.corner_subs(subs, kind, v / MM)
            return (new if n else None), (f"{n} Ecke(n)" + (f", {li} begrenzt" if li else "") if n else None)
        v, ok = (value, True) if value is not None else self._preview_value(
            cv, names[kind], "Radius:" if kind != "chamfer" else "Abstand von der Ecke:", last, 0.01, 10000.0, 2, calc,
            stepped=True)
        if not ok:
            return
        self._remember_cmd("corner", ckind=kind, value=v, txt=names[kind])
        self._corner_last = dict(getattr(self, "_corner_last", {}), **{kind: v})
        base = {objsel.base_index(i) for i in idxs}
        res = self._vec_run(cv, it, lambda pg: V.object_corners(pg, base, kind, v / MM), f"{names[kind]} …")
        if res is False:
            self.statusBar().showMessage(f"{names[kind]}: keine spitzen Ecken gefunden", 6000)
            return
        if not res:
            return
        nref, rest, _pl = res
        self._reselect(cv, nref, sorted(base))
        self.statusBar().showMessage(f"{names[kind]}: {rest[0]} Ecke(n)" + (f", {rest[1]} auf die halbe Strecke "
                                     "begrenzt" if rest[1] else "") + " – Strg+Z nimmt es zurück", 8000)

    # ---- 1.13.1 ----------------------------------------------------------------------------------------------
    ANCHOR_NAMES = {(0.0, 0.0): "oben links", (.5, 0.0): "oben Mitte", (1.0, 0.0): "oben rechts",
                    (0.0, .5): "links Mitte", (.5, .5): "Mitte", (1.0, .5): "rechts Mitte",
                    (0.0, 1.0): "unten links", (.5, 1.0): "unten Mitte", (1.0, 1.0): "unten rechts"}

    def _anchor(self, which):
        """("Name", ax, ay) des Bezugspunkts (Klick auf einen der 9 Punkte im Rahmen, Punkt 166)."""
        a = tuple(float(v) for v in (getattr(self.settings, which + "_anchor", None) or (0, 0)))[:2]
        return self.ANCHOR_NAMES.get(a, "oben links"), a[0], a[1]

    def _on_anchor(self, cv, which):
        if which == "pivot":                                # Drehpunkt bzw. Drehmodus geändert (174)
            self._xf_sync(cv)
            return
        a = list(cv.xf_anchor if which == "xf" else cv.crop_anchor)
        setattr(self.settings, which + "_anchor", a)
        self.settings.save()
        for c in (self.canvas, self.canvas2):
            if which == "xf":
                c.xf_anchor = tuple(a)
            else:
                c.crop_anchor = tuple(a)
                if c is not cv and c._crop is not None:
                    c._draw_crop()
        name = self._anchor(which)[0]
        if which == "xf":
            self._xf_sync(cv)
        else:
            self._crop_fill_spins()
        self.statusBar().showMessage(f"Bezugspunkt: {name}", 3000)

    # ---- Umriss / Kontur in Fläche (Punkt 179, seit 1.14.0) -----------------------------------------------------
    def _outline_to_fill(self, cv):
        if not self.doc or not self._obj_tool() or cv.obj_selection() is None or self._locked_refuse(cv):
            return
        from . import objsel, vecedit as V
        it, po, idxs = cv.obj_selection()
        base = {objsel.base_index(i) for i in idxs}
        self._remember_cmd("to_fill", txt="Kontur in Fläche")
        r = self._vec_run(cv, it, lambda pg: V.outline_to_fill(pg, base), "Kontur wird umgewandelt …")
        if not r:
            return
        nref, rest, pl = r
        from . import fitpage
        keep = {j for j in (fitpage.remap_index(b, pl) for b in base) if j is not None}
        self._reselect(cv, nref, sorted(keep | set(rest[0])))
        self.statusBar().showMessage(f"Kontur in Fläche umgewandelt: {rest[1]} Fläche(n) in der Konturfarbe – "
                                     "Strg+Z nimmt es zurück", 8000)

    JOIN_TEXT = (("mitre", "spitz"), ("round", "rund"), ("bevel", "abgeschrägt"))
    CAP_TEXT = (("butt", "gerade"), ("round", "rund"), ("square", "überstehend"))

    def _outline_dialog(self, cv):
        """Umriss zuweisen, ändern oder entfernen (Linienstärke, Farbe, Ecken, Enden)."""
        if self._locked_refuse(cv):
            return
        from PySide6.QtWidgets import (QDialog, QFormLayout, QDoubleSpinBox, QComboBox, QDialogButtonBox, QLabel,
                                       QPushButton, QHBoxLayout, QWidget)
        from . import objsel, vecedit as V, colors
        from .recolor_dialog import SpotPickDialog
        sel = cv.obj_selection()
        if sel is None:
            return
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        objs = [po.objs[b] for b in base]
        has_stroke = [o for o in objs if o.kind in ("stroke", "both")]
        lw0 = next((o.lw for o in has_stroke if o.lw), None)
        dlg = QDialog(self)
        dlg.setWindowTitle("Umriss")
        lay = QFormLayout(dlg)
        sp = QDoubleSpinBox()
        sp.setRange(0.0, 1000.0)
        sp.setDecimals(3)
        sp.setSingleStep(0.05)
        sp.setSuffix(" mm")
        sp.setValue(lw0 * MM if lw0 else float(getattr(self.settings, "outline_lw_mm", 0.25)))
        sp.setToolTip("Linienstärke; der Umriss liegt mittig auf der Kante (0 = Haarlinie)")
        lay.addRow("Linienstärke", sp)
        cj, cc = QComboBox(), QComboBox()
        for k, t in self.JOIN_TEXT:
            cj.addItem(t, k)
        for k, t in self.CAP_TEXT:
            cc.addItem(t, k)
        lay.addRow("Ecken", cj)
        lay.addRow("Linienenden", cc)
        state = {"color": None}
        roww = QWidget()
        rl = QHBoxLayout(roww)
        rl.setContentsMargins(0, 0, 0, 0)
        sw = QLabel()
        sw.setFixedSize(40, 20)
        txt = QLabel("wie bisher" if has_stroke else "CMYK 0/0/0/100")
        bcol = QPushButton("Farbe …")
        rl.addWidget(sw)
        rl.addWidget(txt, 1)
        rl.addWidget(bcol)
        lay.addRow("Farbe", roww)

        def show_col():
            c = state["color"]
            if c is None:
                rgb = (0, 0, 0) if not has_stroke else objsel.color_rgb(has_stroke[0].scol) or (0, 0, 0)
            elif c[0] == "cmyk":
                rgb = colors.cmyk_to_rgb(*c[1])
            elif c[0] == "rgb":
                rgb = tuple(int(round(v * 255)) for v in c[1])
            elif c[0] == "gray":
                rgb = (int(round(c[1][0] * 255)),) * 3
            else:
                rgb = objsel._lab_rgb(c[2]) if c[2] else (230, 0, 126)
            sw.setStyleSheet(f"background: rgb{tuple(int(v) for v in rgb[:3])}; border: 1px solid #888;")

        def pick():
            init = self._device_init(po, [o.idx for o in has_stroke] or base)
            d = SpotPickDialog(len(base), {"Umriss": len(base)}, self, manage_libs=self.spot_libraries,
                               last_name=self.settings.sel_spot_last, modes=True, init=init,
                               last_mode=getattr(self.settings, "sel_color_mode", "spot"),
                               recent=list(getattr(self.settings, "color_recent", []) or []),
                               picker=self.pick_page_color)
            d.setWindowTitle("Farbe des Umrisses")
            if d.exec() != QDialog.Accepted:
                return
            dev = d.device()
            if dev is None:
                ch = d.choice()
                if ch is None:
                    return
                name, lab, _t = ch
                state["color"] = ("spot", name, lab, 1.0)
                txt.setText(name)
            else:
                state["color"] = dev
                txt.setText(d.device_text())
                ent = d.recent_entry()
                if ent is not None:
                    rec = [e for e in (getattr(self.settings, "color_recent", []) or []) if list(e) != ent]
                    self.settings.color_recent = [ent] + rec[:15]
            show_col()
        bcol.clicked.connect(pick)
        show_col()
        res = {"remove": False, "cut": None}
        cutw = QWidget()                            # 282: Umriss als PrimeView-Schneidekontur
        cl_ = QHBoxLayout(cutw)
        cl_.setContentsMargins(0, 0, 0, 0)
        from .icons import finish_icon
        for art_, nm_ in (("kiss", recolor.SHAPE_DEFAULT[recolor.CUT][0]), ("flex", recolor.flex_default())):
            b_ = QPushButton(finish_icon("c"), nm_)
            b_.setToolTip(("Kiss-cut" if art_ == "kiss" else "Flex-cut") + f": Umriss als PrimeView-Schneidekontur „{nm_}“ "
                          "(Haarlinie, Ebene Schnittkontur, ✂ im Objektmanager) – Flächen: Kontur genau auf der "
                          "Objektkante, das Objekt bleibt; reine Konturen/Linien werden selbst zur Schneidekontur "
                          "(nicht mehr gedruckt" + (", offene Linien als Flex-cut-Linien" if art_ == "flex" else "")
                          + ")")
            b_.clicked.connect(lambda _c=False, a_=art_: (res.update(cut=a_), dlg.accept()))
            cl_.addWidget(b_)
        cl_.addStretch(1)
        lay.addRow("Als Schneidekontur", cutw)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        brem = bb.addButton("Umriss entfernen", QDialogButtonBox.DestructiveRole)
        brem.setEnabled(any(o.kind == "both" for o in objs))
        brem.setToolTip("Nur bei Flächen mit Kontur – reine Konturen würden verschwinden")
        brem.clicked.connect(lambda: (res.update(remove=True), dlg.accept()))
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        if res["cut"]:
            self._outline_to_cut(cv, res["cut"])
            return
        if res["remove"]:
            lw = None
        else:
            lw = sp.value() / MM
            self.settings.outline_lw_mm = sp.value()
        self.settings.save()
        self._outline_apply(cv, lw, state["color"], cj.currentData(), cc.currentData())

    def _opacity_dialog(self, cv):
        """321: gleichmäßige Deckkraft in % für Fläche/Bild und Kontur getrennt. Weiß/Lack werden davon nicht berührt,
        Schneidekonturen (und Weiß/Lack-Spotfarben in der Datei) bekommen keine Deckkraft."""
        if self._locked_refuse(cv):
            return
        from PySide6.QtWidgets import (QDialog, QFormLayout, QSpinBox, QSlider, QDialogButtonBox, QLabel, QCheckBox,
                                       QHBoxLayout, QWidget)
        from . import objsel, vecedit as V
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        objs = [po.objs[b] for b in base if 0 <= b < len(po.objs)]
        ok = [o for o in objs if V.opacity_skip(o) is None]
        skipped = {}
        for o in objs:
            w = V.opacity_skip(o)
            if w:
                skipped[w] = skipped.get(w, 0) + 1
        if not ok:
            self.statusBar().showMessage("Deckkraft: nicht möglich – " + ", ".join(
                f"{n}× {w}" for w, n in skipped.items()), 8000)
            return
        fobj = [o for o in ok if o.kind in ("fill", "both", "image", "shade")]
        sobj = [o for o in ok if o.kind in ("stroke", "both")]
        dlg = QDialog(self)
        dlg.setWindowTitle("Deckkraft")
        lay = QFormLayout(dlg)
        rows = {}

        def row(key, label, lst, attr):
            vals = sorted({round(float(getattr(o, attr) if getattr(o, attr) is not None else 1.0) * 100) for o in lst})
            w = QWidget()
            hl = QHBoxLayout(w)
            hl.setContentsMargins(0, 0, 0, 0)
            cb = QCheckBox()
            cb.setChecked(True)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, 100)
            sl.setMinimumWidth(180)
            sp = QSpinBox()
            sp.setRange(0, 100)
            sp.setSuffix(" %")
            sp.setValue(int(vals[0]) if len(vals) == 1 else 100)
            sl.setValue(sp.value())
            sl.valueChanged.connect(sp.setValue)
            sp.valueChanged.connect(sl.setValue)
            cb.toggled.connect(sl.setEnabled)
            cb.toggled.connect(sp.setEnabled)
            hl.addWidget(cb)
            hl.addWidget(sl, 1)
            hl.addWidget(sp)
            if len(vals) > 1:
                cb.setChecked(False)
                cb.setToolTip(f"Unterschiedlich ({', '.join(str(v) + ' %' for v in vals[:4])}) – anhaken zum Ändern")
            else:
                cb.setToolTip("Anhaken: diese Deckkraft zuweisen")
            lay.addRow(label, w)
            rows[key] = (cb, sp)
        if fobj:
            lab = ("Fläche / Bild" if any(o.kind in ("image", "shade") for o in fobj)
                   and any(o.kind in ("fill", "both") for o in fobj) else
                   "Bild" if all(o.kind == "image" for o in fobj) else "Fläche")
            row("fill", lab, fobj, "fa")
        if sobj:
            row("stroke", "Kontur", sobj, "sa")
        info = "100 % = deckend. Weiß und Lack bleiben unverändert (auch die Methoden Transparency/Density)."
        if skipped:
            info += "\nOhne Deckkraft bleiben: " + ", ".join(f"{n}× {w}" for w, n in skipped.items()) + "."
        lb = QLabel(info)
        lb.setWordWrap(True)
        lb.setStyleSheet("color: palette(mid);")
        lay.addRow(lb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bfull = bb.addButton("Deckend (100 %)", QDialogButtonBox.ResetRole)
        res = {"full": False}
        bfull.clicked.connect(lambda: (res.update(full=True), dlg.accept()))
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        if res["full"]:
            fill = 1.0 if fobj else None
            stroke = 1.0 if sobj else None
        else:
            fill = rows["fill"][1].value() / 100.0 if "fill" in rows and rows["fill"][0].isChecked() else None
            stroke = rows["stroke"][1].value() / 100.0 if "stroke" in rows and rows["stroke"][0].isChecked() else None
        if fill is None and stroke is None:
            return
        self._opacity_apply(cv, fill, stroke)

    def _opacity_apply(self, cv, fill, stroke):
        """321: Deckkraft ohne Dialog (0…1, None = so lassen) – auch für Strg+R."""
        from . import objsel, vecedit as V
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, _po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})

        def pc(v):
            return f"{round(v * 100):d} %"
        txt = "Deckkraft " + " · ".join(x for x in (
            f"Fläche {pc(fill)}" if fill is not None else "", f"Kontur {pc(stroke)}" if stroke is not None else "") if x)
        self._remember_cmd("opacity", fill=fill, stroke=stroke, txt=txt)
        r = self._vec_run(cv, it, lambda pg: V.set_opacity(pg, base, fill, stroke), "Deckkraft wird zugewiesen …")
        if r is False:
            self.statusBar().showMessage("Deckkraft: nichts geändert", 6000)
            return
        if not r:
            return
        nref, rest, _pl = r
        self._reselect(cv, nref, base)
        done, skipped = rest[0], rest[1]
        msg = f"{txt}: {len(done)} Objekt(e)"
        if skipped:
            msg += " – unverändert: " + ", ".join(f"{n}× {w}" for w, n in skipped.items())
        self.statusBar().showMessage(msg + " – Strg+Z nimmt es zurück", 8000)

    def _outline_to_cut(self, cv, art):
        """282: Umriss der markierten Objekte als echte PrimeView-Schneidekontur (CutPath bzw. Thru-cut): Flächen →
        Kontur ohne Abstand auf der Objektkante (Objekt bleibt), reine Konturen → „Linie übernehmen“ (werden selbst zur
        Schneidekontur; bei Thru-cut offene Linien als Flex-cut-Linien). Ein Rückgängig-Schritt."""
        from . import objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, po, idxs = sel
        lines = [i for i in idxs if (isinstance(i, int) or (isinstance(i, tuple) and isinstance(i[1], int)))
                 and po.objs[objsel.base_index(i)].kind == "stroke" and po.objs[objsel.base_index(i)].subs]
        rest = set(idxs) - set(lines)
        flex = art == "flex"
        bleed = 0.0 if flex else float(getattr(self.settings, "sel_cut_bleed", 0.0) or 0.0)
        bmode = getattr(self.settings, "img_bleed", "edges") or "edges"
        n_undo = len(self.doc._undo)
        if rest:
            self._cut_art = art
            self._assign_apply(cv, it, po, frozenset(rest), (recolor.CUT,), 0.0, False, bleed, True, bmode)
        if lines:
            it2 = cv._item_by_uid(it.ref.uid) or cv.current_item()
            if it2 is not None:
                self._cut_art = art
                self._adopt_lines(cv, it2, lines, 0.0, False, bleed, True, bmode,
                                  float(getattr(self.settings, "cut_close_tol", 0.0) or 0.0))
        self._cut_art = "kiss"
        if len(self.doc._undo) > n_undo + 1:
            self.doc.squash_undo(n_undo)

    def _outline_apply(self, cv, lw, color, join, cap):
        """Umriss setzen/entfernen ohne Dialog (lw in pt, None = entfernen)."""
        from . import objsel, vecedit as V
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, _po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        self._remember_cmd("outline", lw=lw, color=color, join=join, cap=cap,
                           txt="Umriss entfernen" if lw is None else f"Umriss {round(lw * MM, 3):g} mm".replace(".", ","))
        r = self._vec_run(cv, it, lambda pg: V.set_outline(pg, base, lw, color, join, cap), "Umriss wird gesetzt …")
        if r is False:
            self.statusBar().showMessage("Umriss: nichts geändert", 6000)
            return
        if not r:
            return
        nref, rest, _pl = r
        self._reselect(cv, nref, base)
        self.statusBar().showMessage(("Umriss entfernt" if lw is None else
                                      f"Umriss {round(lw * MM, 3):g} mm".replace(".", ",")) + f": {rest[0]} Objekt(e) – "
                                     "Strg+Z nimmt es zurück", 8000)

    def _device_init(self, po, objs):
        """Vorbelegung für „Farbe zuordnen“ aus der Farbe des ersten markierten Objekts (CMYK/RGB/Grau)."""
        out = {}
        for i in sorted(objs):
            o = po.objs[i]
            for col in (o.fcol, o.scol):
                if not col:
                    continue
                fam, vals = col
                v = [float(x) for x in (vals or ())]
                kind = fam[0] if isinstance(fam, tuple) and fam else fam
                n = fam[1] if isinstance(fam, tuple) and len(fam) > 1 and kind == "ICC" else len(v)
                key = {"/DeviceCMYK": "cmyk", "/DeviceRGB": "rgb", "/DeviceGray": "gray", "/CalRGB": "rgb",
                       "/CalGray": "gray", "cmyk": "cmyk", "rgb": "rgb", "gray": "gray"}.get(str(kind))
                if kind == "ICC":
                    key = {1: "gray", 3: "rgb", 4: "cmyk"}.get(n)
                if key and key not in out and len(v) >= {"cmyk": 4, "rgb": 3, "gray": 1}[key]:
                    out[key] = v
            if out:
                break
        return out

    def _page_rect(self):
        """Doppelklick auf „Rechteck zeichnen“: Rechteck in Größe der angezeigten Seite (aktuelle Seite, 164)."""
        if not self.doc:
            return
        cv = self.active
        it = cv.current_item()
        if it is None:
            return
        from PySide6.QtCore import QTimer

        def run():
            self._uncheck_draw()
            r = self.doc.page_rect_in_view(it.ref)          # Ansicht „Alles“: eigentliche Seite (202)
            x0, y0, x1, y1 = r if r else (0.0, 0.0, float(it.w), float(it.h))
            new = self._make_shape(cv, it, "rect", x0, y0, x1 - x0, y1 - y0)
            if new:
                self.a_select.setChecked(True)
                self._reselect(cv, self.doc.pages[self.doc.find(it.ref.uid)], new)
        QTimer.singleShot(0, run)

    def _set_shape_keep(self, on):
        self.settings.shape_keep = bool(on)
        self.settings.save()

    def _set_align_page(self, on):
        self.settings.align_page = bool(on)
        self.settings.save()

    def _on_obj_key(self, cv, name):
        """Tasten der Objektauswahl wie CorelDRAW (Ausrichten L/R/T/B/C/E/P, Anordnen Strg/Umschalt+Bild↑/↓)."""
        if not self.a_select.isChecked() or (cv.obj_selection() is None and not cv.cut_xf_active()):
            return
        self.active = cv
        if cv.obj_selection() is None and name in ("front", "back", "forward", "backward"):
            return
        if name in ("front", "back", "forward", "backward"):
            self._arrange(cv, name)
        else:
            self._align(cv, name)

    def _vec_run(self, cv, it, fn, busy):
        """fn(vecedit.Page) auf der Seite ausführen (neue Fassung, Rückgängig). Rückgabe (neue PageRef, Rest, Plan)
        oder None (Meldung schon gezeigt)."""
        from . import vecedit as V
        ref = it.ref
        holder = {}

        def wrapped(pg):
            r = fn(pg)
            if r is not None:
                holder["pl"] = r[0]
            return r
        self._pages_before = list(self.doc.pages)
        try:
            nref, rest = self._busy(lambda prog: self.doc.vec_edit(ref, wrapped, prog), busy)
        except V.Refused as e:
            self._pages_before = None
            self.statusBar().showMessage(f"Nicht möglich: {e}", 10000)
            return None
        except Exception as e:
            self._pages_before = None
            QMessageBox.warning(self, APP_NAME, f"Bearbeiten fehlgeschlagen:\n{e}")
            return None
        if nref is None:
            self._pages_before = None
            return False
        pl = holder.get("pl")
        patch = self._vec_patch(cv, it, pl)
        self._reset_renders(uids={ref.uid})                # nur die geänderte Seite (224, Stufe 3)
        self._thumb_hold = time.time() + 1.5                # Miniatur erst nach einer kurzen Pause
        self._after_change(select_uids=[ref.uid], follow=False, keep_view=True)
        if hasattr(self, "objmgr"):
            if patch is not None and patch[2]:
                self.objmgr.patch_hint(nref, patch[1])     # nur die geänderten Zeilen
            self.objmgr.schedule(450)
        return nref, rest, pl

    def _vec_patch(self, cv, it, pl):
        """224 (2): bei verschobenen/skalierten/gedrehten Objekten (Plan mit „xform“) nur den geänderten Bereich der
        Seite neu rendern. Rückgabe (alte Rechtecke, neue Nummern, Reihenfolge unverändert) bzw. None."""
        xf = (pl or {}).get("xform")
        if not xf or cv is None:
            return None
        try:
            from . import fitpage
            # die erste Bearbeitung einer Seite setzt Text in Kurven – dann einmal die ganze Seite neu
            if os.path.abspath(self.doc.sources[it.ref.src].path) not in fitpage.PREPARED_OUT:
                return None
            po, mapper = cv.obj_context(it)
            rects = []
            for i in xf:
                if not 0 <= i < len(po.objs):
                    return None
                g = po.objs[i].geom
                if g is None or g.is_empty:
                    continue
                b = g.bounds
                a, c = mapper((b[0], b[1])), mapper((b[2], b[3]))
                rects.append((min(a[0], c[0]), min(a[1], c[1]), max(a[0], c[0]), max(a[1], c[1])))
            new = [fitpage.remap_index(i, pl) for i in xf]
            if any(not isinstance(j, int) for j in new):
                return None
            same = all(fitpage.remap_index(k, pl) == k for k in range(len(po.objs)))
            cv.patch_next(it.ref.uid, rects, new)
            return rects, new, same
        except Exception:
            return None

    def _reselect(self, cv, ref, idxs):
        nit = cv._item_by_uid(ref.uid)
        if nit is not None and idxs:
            try:
                cv.set_obj_selection(nit, set(idxs))
            except Exception:
                pass
        self._update_actions()

    def _arrange(self, cv, how):
        self._remember_cmd("arrange", how=how, txt="Anordnen")
        self._detached_run(cv, lambda: self._arrange_core(cv, how))

    def _arrange_core(self, cv, how):
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel, vecedit as V
        it, po, idxs = sel
        base = {objsel.base_index(i) for i in idxs}
        r = self._vec_run(cv, it, lambda pg: V.arrange(pg, base, how), "Objekte werden angeordnet …")
        names = dict((h, t) for h, t, _k in self.ARRANGE_TEXT)
        if r is False:
            self.statusBar().showMessage(f"{names[how]}: die Auswahl liegt schon dort", 6000)
            return
        if not r:
            return
        nref, rest, _pl = r
        self._reselect(cv, nref, rest[0])
        self.statusBar().showMessage(f"{names[how]}: {len(base)} Objekt(e) – Strg+Z nimmt es zurück", 8000)

    def _align_units(self, cv, it, po, idxs):
        """Einheiten fürs Ausrichten: Gruppen bzw. einzelne Objekte. Rückgabe ([(Schlüssel, [Objekte], Rahmen in
        Anzeige-Koordinaten)], mapper)."""
        from . import groups, objsel
        si, pi = it.ref.src, it.ref.index
        og = self.doc.groups_of(si, pi)[0]
        mapper = po.mapper(it.box, it.ref.rot)
        units = {}
        for i in sorted(idxs, key=lambda x: (objsel.base_index(x), repr(x))):
            b = objsel.base_index(i)
            t = groups.top_of(og, i) if og else None
            key = ("g", t) if t is not None else ("o", b)
            units.setdefault(key, set()).add(b)
        out = []
        for key, mem in units.items():
            xs, ys = [], []
            for b in mem:
                g = objsel.item_geom(po, b)
                if g is None or g.is_empty:
                    continue
                x0, y0, x1, y1 = g.bounds
                for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                    dq = mapper(q)
                    xs.append(dq[0])
                    ys.append(dq[1])
            if xs:
                out.append((key, sorted(mem), (min(xs), min(ys), max(xs), max(ys))))
        return out, mapper

    def _align(self, cv, how):
        self._remember_cmd("align", how=how, txt="Ausrichten")
        self._detached_run(cv, lambda: self._align_core(cv, how))

    def _align_core(self, cv, how):
        sel = cv.obj_selection()
        csel = cv.cut_selection()
        free = csel is not None and cv.cut_xf_ok(csel[1]) and (sel is None or cv.mixed_selection())
        if (sel is None and not free) or not self.doc:
            return
        from . import objsel, vecedit as V
        if sel is not None:
            it, po, idxs = sel
        else:
            it = csel[0]
            po, _m = cv.obj_context(it)
            idxs = set()
        old_last = cv.obj_last()
        units, mapper = self._align_units(cv, it, po, idxs) if idxs else ([], po.mapper(it.box, it.ref.rot))
        cut_uids = {}                                       # 254: freie Schneidekonturen als eigene Einheiten
        if free:
            for u in csel[1]:
                xs, ys = [], []
                for ln in getattr(u["line"], "geoms", [u["line"]]):
                    for q in ln.coords:
                        dq = mapper(q)
                        xs.append(dq[0])
                        ys.append(dq[1])
                if xs:
                    key = ("c", u["id"])
                    units.append((key, [], (min(xs), min(ys), max(xs), max(ys))))
                    cut_uids[key] = self._unit_uids([u])
        if not units:
            return
        page = (0.0, 0.0, float(it.w), float(it.h))
        deltas = {}
        if how.startswith("dist_"):
            if len(units) < 3:
                self.statusBar().showMessage("Verteilen: mindestens drei Objekte bzw. Gruppen markieren", 6000)
                return
            horiz = how in ("dist_h", "dist_hc")
            ax = 0 if horiz else 1
            us = sorted(units, key=lambda u: (u[2][ax] + u[2][ax + 2]) / 2.0)
            if how in ("dist_hc", "dist_vc"):
                c0 = (us[0][2][ax] + us[0][2][ax + 2]) / 2.0
                c1 = (us[-1][2][ax] + us[-1][2][ax + 2]) / 2.0
                for k, u in enumerate(us[1:-1], 1):
                    want = c0 + (c1 - c0) * k / (len(us) - 1)
                    d = want - (u[2][ax] + u[2][ax + 2]) / 2.0
                    deltas[u[0]] = (d, 0.0) if horiz else (0.0, d)
            else:
                lo = min(u[2][ax] for u in us)
                hi = max(u[2][ax + 2] for u in us)
                sizes = sum(u[2][ax + 2] - u[2][ax] for u in us)
                gap = (hi - lo - sizes) / (len(us) - 1)
                us = sorted(units, key=lambda u: u[2][ax])
                pos = lo
                for u in us:
                    d = pos - u[2][ax]
                    deltas[u[0]] = (d, 0.0) if horiz else (0.0, d)
                    pos += (u[2][ax + 2] - u[2][ax]) + gap
            ref_txt = ""
        else:
            sl0 = getattr(cv, "_sel_last", None)
            to_page = how == "page" or len(units) == 1 or (sl0 is not None and sl0[0] == "page")   # 265
            if to_page:
                R = page
                ref_txt = "" if how == "page" else " an der Seite"
                target = None
            else:
                last = cv.obj_last()
                sl = getattr(cv, "_sel_last", None)
                target = None
                if sl is not None and sl[0] == "cut":       # 254: zuletzt angeklickte Schneidekontur als Bezug
                    target = next((u for u in units if u[0] in cut_uids and cut_uids[u[0]] & set(sl[1])), None)
                elif sl is not None and sl[0] == "obj" and sl[1] is not None:
                    target = next((u for u in units if sl[1] in u[1]), None)
                if target is None:
                    target = next((u for u in units if last is not None and last in u[1]), None)
                if target is None:                     # Rahmenauswahl: unterstes Objekt (wie CorelDRAW)
                    target = min(units, key=lambda u: min(u[1]))
                    ref_txt = " am untersten Objekt"
                else:
                    ref_txt = " am zuletzt angeklickten Objekt"
                R = target[2]
            if how == "page":                          # ganze Auswahl auf die Seitenmitte
                xs0 = min(u[2][0] for u in units)
                ys0 = min(u[2][1] for u in units)
                xs1 = max(u[2][2] for u in units)
                ys1 = max(u[2][3] for u in units)
                d = ((page[0] + page[2]) / 2.0 - (xs0 + xs1) / 2.0, (page[1] + page[3]) / 2.0 - (ys0 + ys1) / 2.0)
                for u in units:
                    deltas[u[0]] = d
            else:
                for u in units:
                    if target is not None and u[0] == target[0]:
                        continue
                    b = u[2]
                    if how == "left":
                        d = (R[0] - b[0], 0.0)
                    elif how == "right":
                        d = (R[2] - b[2], 0.0)
                    elif how == "top":
                        d = (0.0, R[1] - b[1])
                    elif how == "bottom":
                        d = (0.0, R[3] - b[3])
                    elif how == "vcenter":
                        d = ((R[0] + R[2]) / 2.0 - (b[0] + b[2]) / 2.0, 0.0)
                    else:
                        d = (0.0, (R[1] + R[3]) / 2.0 - (b[1] + b[3]) / 2.0)
                    deltas[u[0]] = d
        p0 = objsel.to_pdf(mapper, 0.0, 0.0)
        moves = {}
        cmoves = {}
        for u in units:
            d = deltas.get(u[0])
            if not d or (abs(d[0]) < 1e-4 and abs(d[1]) < 1e-4):
                continue
            if u[0] in cut_uids:                            # 254: Schneidekontur um (dx, dy) in Anzeige-Koordinaten
                for uid in cut_uids[u[0]]:
                    cmoves[uid] = [1, 0, 0, 1, d[0], d[1]]
                continue
            p1 = objsel.to_pdf(mapper, d[0], d[1])
            for b in u[1]:
                moves[b] = (p1[0] - p0[0], p1[1] - p0[1])
        names = dict((h, t) for h, t, _k in self.ALIGN_TEXT)
        names.update(dict(self.DIST_TEXT))
        if not moves and not cmoves:
            self.statusBar().showMessage(f"{names.get(how, how)}: schon ausgerichtet", 6000)
            return
        n_undo = len(self.doc._undo)
        all_cut_uids = set().union(*cut_uids.values()) if cut_uids else set()
        r = None
        if moves:
            r = self._vec_run(cv, it, lambda pg: V.translate(pg, moves), "Objekte werden ausgerichtet …")
            if not r and not cmoves:
                if r is False:
                    self.statusBar().showMessage(f"{names.get(how, how)}: schon ausgerichtet", 6000)
                return
        if cmoves:
            it2 = cv.current_item()
            if it2 is not None:
                self._transform_cut_uids(it2, cmoves, cv=cv, label="Schneidekonturen werden ausgerichtet …")
            if len(self.doc._undo) > n_undo + 1:
                self.doc.squash_undo(n_undo)
        if not r:                                           # nur Schneidekonturen bewegt
            it2 = cv.current_item()
            si2, pi2 = (it2.ref.src, it2.ref.index) if it2 is not None else (None, None)
            keys = [k for k in self.doc.sel_rules if k[0] == si2 and k[1] == pi2 and len(k) > 8
                    and k[8] in all_cut_uids]
            if idxs and it2 is not None:
                cv.set_obj_selection(it2, {fitpage_remap for fitpage_remap in idxs})
            self._select_cut_keys(cv, keys, keep_objs=bool(idxs))
            self._update_actions()
            self.statusBar().showMessage(f"{names.get(how, how)}{ref_txt}: {len(cmoves)} Schneidekontur(en) verschoben – "
                                         "Strg+Z nimmt es zurück", 8000)
            return
        nref, _rest, pl = r
        from . import fitpage
        new = {j for j in (fitpage.remap_index(i, pl) for i in idxs) if j is not None} if pl else set()
        nit = cv._item_by_uid(nref.uid)
        if nit is not None and new:
            cv.set_obj_selection(nit, new)
            if cv._osel is not None and old_last is not None and pl:
                cv._osel["last"] = fitpage.remap_index(old_last, pl)      # Bezug bleibt für die nächste Taste
        if all_cut_uids:                                    # 254: Schneidekonturen wieder dazu markieren
            it2 = cv.current_item()
            if it2 is not None:
                keys = [k for k in self.doc.sel_rules if k[0] == it2.ref.src and k[1] == it2.ref.index
                        and len(k) > 8 and k[8] in all_cut_uids]
                self._select_cut_keys(cv, keys, keep_objs=True)
            sl = getattr(cv, "_sel_last", None)
            if sl is not None and sl[0] == "obj" and pl:
                cv._sel_last = ("obj", fitpage.remap_index(sl[1], pl))
        self._update_actions()
        self.statusBar().showMessage(f"{names.get(how, how)}{ref_txt}: {len(moves)} Objekt(e) verschoben – "
                                     "Strg+Z nimmt es zurück", 8000)

    def _weld_gap(self, cv):
        """236: markierte Flächen verschmelzen und Fugen bis zur Toleranz schließen."""
        v, ok = step_value("Aneinanderstoßende verschmelzen",
                           "Fugen schließen bis (mm):\n(Rundungsfugen in QR-Codes sind meist unter 0,01 mm)",
                           float(getattr(self.settings, "weld_gap", 0.01) or 0.01), 0.001, 2.0, 3, self)   # 340
        if not ok:
            return
        self.settings.weld_gap = float(v)
        self.settings.save()
        self._shape_op(cv, None, gap=float(v) * 72.0 / 25.4)

    def _color_areas(self, cv):
        """Formen › „In Farbflächen umwandeln“ (240): Linien → Flächen, Weiß ausstanzen, je Farbe verschmelzen."""
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import groups, objsel, vecedit as V
        it, po, idxs = sel
        base = {objsel.base_index(i) for i in idxs}
        n_undo = len(self.doc._undo)
        self._remember_cmd("color_areas", txt=V.COLOR_AREAS_NAME)
        r = self._vec_run(cv, it, lambda pg: V.to_color_areas(pg, base), f"{V.COLOR_AREAS_NAME} …")
        if not r:
            if r is False:
                self.statusBar().showMessage(f"{V.COLOR_AREAS_NAME}: nichts geändert", 6000)
            return
        nref, rest, _pl = r
        new, st = rest[0], rest[1]
        if len(new) > 1:                              # die Farbflächen bleiben als Gruppe zusammen
            og = self.doc.groups_of(nref.src, nref.index)[0]
            og2, gid = groups.group(og, set(new))
            if gid is not None:
                self.doc.set_groups(nref.src, nref.index, obj=og2)
                self.doc.squash_undo(n_undo)
        self._reselect(cv, nref, new)
        wt = f", {st['white']} weiße Fläche(n) ausgestanzt" if st["white"] else ""
        self.statusBar().showMessage(f"{V.COLOR_AREAS_NAME}: {len(base)} Objekt(e) → {st['colors']} Farbfläche(n) "
                                     f"(je Farbe ein Objekt){wt} · Strg+R wiederholt · Text auf dieser Seite ist jetzt "
                                     "in Kurven – Strg+Z nimmt es zurück", 12000)

    def _shape_op(self, cv, op, gap=0.0):
        if self._locked_refuse(cv):
            return
        from . import vecedit as V
        if op is None:
            op = V.WELD
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        if op == V.WELD and not gap:
            from . import objsel as _os
            if len({_os.base_index(i) for i in sel[2]}) == 1:
                self._remove_overlaps(cv)          # 328: Verschmelzen auf EIN Objekt = Überlappungen entfernen
                return
        from . import groups, objsel, vecedit as V
        it, po, idxs = sel
        base = {objsel.base_index(i) for i in idxs}
        keep = bool(getattr(self.settings, "shape_keep", False))
        n_undo = len(self.doc._undo)
        self._remember_cmd("shape", op=op, gap=gap, txt=V.OP_NAMES[op] + (" (Fugen schließen)" if gap else ""))
        r = self._vec_run(cv, it, lambda pg: V.shapes(pg, base, op, keep, gap), f"{V.OP_NAMES[op]} …")
        if not r:
            if r is False:
                self.statusBar().showMessage(f"{V.OP_NAMES[op]}: nichts geändert", 6000)
            return
        nref, rest, _pl = r
        new, nres = rest[0], rest[1]
        if len(new) > 1:                              # Stücke (Aufteilen) bzw. mehrteiliges Ergebnis gruppieren
            og = self.doc.groups_of(nref.src, nref.index)[0]
            og2, gid = groups.group(og, set(new))
            if gid is not None:
                self.doc.set_groups(nref.src, nref.index, obj=og2)
                self.doc.squash_undo(n_undo)
        self._reselect(cv, nref, new)
        kept = " (schneidende Objekte bleiben)" if op == V.TRIM else (" · Ausgangsobjekte behalten" if keep else "")
        self.statusBar().showMessage(f"{V.OP_NAMES[op]}: {len(base)} Objekte → {nres} Fläche(n){kept}, Farbe "
                                     + ("des untersten" if op in (V.TRIM, V.BACK_MINUS) else "des obersten")
                                     + " Objekts · Text auf dieser Seite ist jetzt in Kurven – Strg+Z nimmt es zurück",
                                     12000)

    def _remove_overlaps(self, cv):
        """328: Überlappungen innerhalb der markierten Flächen entfernen (jedes Objekt für sich)."""
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import objsel, vecedit as V
        it, _po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        self._remember_cmd("overlaps", txt="Überlappungen entfernen")
        r = self._vec_run(cv, it, lambda pg: V.remove_overlaps(pg, base), "Überlappungen entfernen …")
        if not r:
            if r is False:
                self.statusBar().showMessage("Überlappungen entfernen: keine Überlappungen gefunden – nichts geändert",
                                             8000)
            return
        nref, rest, _pl = r
        done, skipped = rest[0], rest[1]
        self._reselect(cv, nref, base)
        msg = f"Überlappungen entfernt: {len(done)} Objekt(e)"
        if skipped:
            msg += " – unverändert: " + ", ".join(f"{n}× {w}" for w, n in skipped.items())
        self.statusBar().showMessage(msg + " · Text auf dieser Seite ist jetzt in Kurven – Strg+Z nimmt es zurück",
                                     12000)

    # ---- Knoten bearbeiten (148 Stufe 2/3) ------------------------------------------------------------------
    def _edit_nodes_here(self, cv=None):
        """F10 bzw. Strg+Doppelklick (189): Knoten der markierten Schneidekontur bzw. des markierten Objekts bearbeiten."""
        if not self.doc or not self.a_select.isChecked():
            return
        cvs = [cv] if cv is not None else [self.active, self.canvas, self.canvas2]
        for c in cvs:
            if c is None or c.node_active():
                continue
            sel = c.cut_selection()
            if sel is not None:
                it, units = sel
                self._edit_cut_nodes(c, it, self._unit_targets(it, units))     # 310: wie im Menü
                return
            if c.obj_selection() is not None:
                self._edit_nodes_obj(c)
                return

    def _edit_nodes_obj(self, cv):
        if self._locked_refuse(cv):
            return
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        from . import cutshape, objsel, vecedit as V
        it, po, idxs = sel
        base = sorted({objsel.base_index(i) for i in idxs})
        if len(base) != 1:
            self.statusBar().showMessage("Knoten bearbeiten: genau ein Objekt markieren", 6000)
            return
        i = base[0]
        src, one, _n = objsel.prepared_page(self.doc.sources[it.ref.src].path, it.ref.index)
        try:
            subs = V.object_subpaths(V.Page(one), i)
        except V.Refused as e:
            self.statusBar().showMessage(f"Knoten bearbeiten nicht möglich: {e}", 8000)
            return
        finally:
            for p in (one, src):
                try:
                    p.close()
                except Exception:
                    pass
        n = sum(len(s["nodes"]) for s in subs)
        if n > 5000:
            self.statusBar().showMessage(f"Knoten bearbeiten: {n} Knoten sind zu viele", 8000)
            return
        mapper = po.mapper(it.box, it.ref.rot)
        subs_d = V.transform_subs(subs, lambda x, y: tuple(mapper((x, y))))
        self._node_job = {"kind": "obj", "cv": cv, "uid": it.ref.uid, "mapper": mapper, "idx": i}
        for c in (self.canvas, self.canvas2):
            c.clear_obj_selection()
            c.clear_cut_selection()
        self.active = cv
        cv.start_node_edit(it, subs_d, cv.snapper(it, exclude={i}), closed_only=False, cut=False)
        cv._nodes.snap_on = bool(getattr(self.settings, "snap_on", True))
        self.xf_bar.hide()
        self._nd_show(cv)                                   # 337
        self._node_hint(n)

    def _node_hint(self, n):
        self.statusBar().showMessage(
            f"Knoten bearbeiten ({n} Knoten): ziehen (Umschalt = waagerecht/senkrecht) · Umschalt+Klick = mehrere · Rahmen wählt Knoten · Griffe formen die "
            "Kurve (Alt = Ecke) · Kurve anziehen verformt sie · Doppelklick: Knoten löschen bzw. einfügen · Entf, "
            "Pfeiltasten, Strg+Z · Rechtsklick: Kurve/Linie, spitz/glatt · Enter übernimmt, Esc bricht ab", 0)

    def _edit_nodes_cut(self, cv, it, key):
        """Knoten einer PrimeView-Schneidekontur (Zuweisung `key`) bearbeiten."""
        from . import cutshape, vecedit as V
        from shapely.ops import unary_union
        si, pi = it.ref.src, it.ref.index
        d = self.doc.sel_shape.get(key)
        off = float(key[5] or 0.0)
        subs = None
        if d is not None and abs(off) < 0.05:
            bez = cutshape.bez_of(d)
            if bez:
                subs = V.subs_from_tuple(bez)
            elif cutshape.kind_of(d) == cutshape.POLY:
                subs = [{"closed": True, "nodes": [[float(x), float(y), None, None, "corner"] for x, y in r]}
                        for ext, holes in d[1] for r in (ext,) + tuple(holes)]
        if subs is None:                              # fertige Kontur (mit Abstand) als Grundlage
            areas = [u["area"] for u in self.doc.cut_units(si, pi) if u["kind"] == "sel" and u["key"] == key
                     and u.get("area") is not None]
            if not areas:
                self.statusBar().showMessage("Knoten bearbeiten: Kontur nicht gefunden", 6000)
                return
            subs = V.fit_subpaths(unary_union(areas))
        n = sum(len(s["nodes"]) for s in subs)
        if not n:
            return
        if n > 5000:
            self.statusBar().showMessage(f"Knoten bearbeiten: {n} Knoten sind zu viele", 8000)
            return
        po, mapper = cv.obj_context(it)
        subs_d = V.transform_subs(subs, lambda x, y: tuple(mapper((x, y))))
        self._node_job = {"kind": "cut", "cv": cv, "uid": it.ref.uid, "mapper": mapper, "key": key}
        for c in (self.canvas, self.canvas2):
            c.clear_obj_selection()
            c.clear_cut_selection()
        self.active = cv
        own = {cv.cut_owner(n) for n, u in enumerate(cv._cut_units(it))          # 316: eigene Kontur nicht aus dem
               if u.get("kind") == "sel" and u.get("key") == key}               # Ausgangsstand fangen (aktueller
        cv.start_node_edit(it, subs_d, cv.snapper(it, exclude=own),             # Stand: nodeedit._own_edge_snap)
                           closed_only=not cutshape.is_line(d), cut=True)
        cv._nodes.snap_on = bool(getattr(self.settings, "snap_on", True))
        self.xf_bar.hide()
        self._nd_show(cv)                                   # 337
        self._node_hint(n)

    def _on_nodes_finished(self, cv, ok):
        from . import objsel, vecedit as V
        if hasattr(self, "nd_bar"):
            self.nd_bar.hide()                              # 337
        job = getattr(self, "_node_job", None)
        r = cv.node_subpaths()
        uncombine = bool(cv._nodes is not None and getattr(cv._nodes, "uncombine", False))
        stay = bool(getattr(cv, "_nodes_stay", False))          # Übernehmen per Klick ins Leere: Modus bleibt (232)
        cv._nodes_stay = False
        cv.end_node_edit()
        if self.a_zoom.isChecked():
            self.a_zoom.setChecked(False)
        self._node_job = None
        self.statusBar().clearMessage()
        if not ok or job is None or r is None or job["cv"] is not cv:
            if job is not None:
                self.statusBar().showMessage("Knoten bearbeiten abgebrochen", 4000)
            return
        it, subs, changed = r
        if not changed:
            self.statusBar().showMessage("Knoten bearbeiten: nichts geändert", 4000)
            return
        subs_pdf = V.transform_subs(subs, lambda x, y: tuple(objsel.to_pdf(job["mapper"], x, y)))
        n = sum(len(s["nodes"]) for s in subs_pdf)
        if uncombine:
            self._uncombine_nodes(cv, it, job, subs_pdf)
            return
        flags = [bool(s_.get("piece")) for s_ in subs]
        if any(flags) and self._split_pieces(cv, it, job, subs_pdf, flags):
            return
        if job["kind"] == "obj":
            res = self._vec_run(cv, it, lambda pg: V.set_object_path(pg, job["idx"], subs_pdf, ret_new=True),
                                "Pfad wird geschrieben …")
            if res:
                newl = list(res[1][0]) if res[1] and res[1][0] else []
                self._reselect(cv, res[0], [job["idx"]] + newl)
                if newl or any(not s_["closed"] for s_ in subs_pdf):
                    stay = False                 # Objekt hat sich geteilt/ist jetzt Kontur – Editor neu öffnen
                    self.statusBar().showMessage("Offene Teilpfade sind jetzt Konturen ohne Füllung"
                                                 + (" (eigenes Objekt über der Fläche)" if newl else "")
                                                 + " · Strg+Z", 10000)
                    return
                self.statusBar().showMessage(f"Pfad mit {n} Knoten übernommen · Text auf dieser Seite ist jetzt in "
                                             "Kurven – Strg+Z nimmt es zurück", 10000)
                if stay:
                    QTimer.singleShot(0, lambda: self._edit_nodes_obj(cv))
            return
        self._apply_cut_nodes(job["key"], subs_pdf, n)

    def _split_pieces(self, cv, it, job, subs_pdf, flags):
        """319: An zwei Knoten getrennt – die beiden geschlossenen Stücke werden eigene Objekte bzw. eigene
        Schneidekonturen (Löcher, die ganz in einem Stück liegen, gehen mit); der Rest bleibt kombiniert und in seiner
        Gruppe, die Stücke verlassen die Gruppe. Rückgabe True, wenn erledigt."""
        from . import vecedit as V
        groups_, has_rest = V.piece_groups(subs_pdf, flags)
        if groups_ is None:
            return False
        if job["kind"] == "obj":
            res = self._vec_run(cv, it, lambda pg: V.split_pieces(pg, job["idx"], subs_pdf, flags),
                                "Stücke werden gelöst …")
            if not res:
                return True
            nref, rest, _pl = res
            new = list(rest[0]) if rest else []
            pieces = new[1:] if has_rest else new
            self._reselect(cv, nref, pieces)
            self.statusBar().showMessage(f"An 2 Knoten getrennt: {len(pieces)} eigene Objekte, aus Kombination und "
                                         "Gruppe gelöst" + (" – der Rest bleibt kombiniert" if has_rest else "")
                                         + " · Strg+Z", 10000)
            return True
        self._cut_parts(job["key"], groups_, has_rest, f"An 2 Knoten getrennt: {len(groups_) - has_rest} eigene "
                        "Schneidekonturen" + (" – der Rest bleibt eine Kontur" if has_rest else "") + " (Strg+Z)")
        return True

    def _cut_parts(self, key, parts, keep_first, msg):
        """Schneidekontur `key` durch eine Form-Kontur je Teil ersetzen (Teil = Liste von Teilpfaden); der erste Teil
        behält die Objekte der Zuweisung (keep_first bzw. sonst ohnehin), die übrigen sind freie Konturen."""
        from . import cutshape, vecedit as V
        from .document import _uid
        if key not in self.doc.sel_rules:
            return
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        objs = new_sel.pop(key)
        new_shapes.pop(key, None)
        n = 0
        for part in parts:
            g = V.subpaths_geom(part)
            d = cutshape.to_desc(g) if g is not None else None
            if d is None:
                continue
            d = cutshape.with_bez(d, V.subs_to_tuple(part))
            k2 = tuple(key[:5]) + (0.0, True, True, next(_uid)) + tuple(key[9:])
            new_sel[k2] = objs if n == 0 else cutshape.SHAPE_ONLY
            new_shapes[k2] = d
            n += 1
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                       "Konturen werden erzeugt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekontur teilen fehlgeschlagen:\n{e}")
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        self.statusBar().showMessage(msg, 8000)

    def _uncombine_nodes(self, cv, it, job, subs_pdf):
        """Knoteneditor › „Kombination aufheben und übernehmen“ (168): je Teil (Außenform samt Löchern) ein eigenes
        Objekt bzw. eine eigene Schneidekontur; Objekte werden gruppiert."""
        from . import cutshape, groups, vecedit as V
        from .document import _uid
        if job["kind"] == "obj":
            n_undo = len(self.doc._undo)
            res = self._vec_run(cv, it, lambda pg: V.uncombine_object(pg, job["idx"], subs_pdf),
                                "Kombination wird aufgehoben …")
            if not res:
                return
            nref, rest, _pl = res
            new = rest[0]
            was_split = any(not s_["closed"] for s_ in subs_pdf)     # 306: an Knoten getrennt → nicht gruppieren
            og = self.doc.groups_of(nref.src, nref.index)[0]
            if was_split:
                gids = {g for x in new for g in [groups.direct_of(og, x)] if g is not None
                        and set(groups.leaves(og, g)) <= set(new)}      # nur Gruppen allein aus den Teilen
                if gids:
                    og2 = groups.ungroup(og, gids)
                    self.doc.set_groups(nref.src, nref.index, obj=og2)
                    self.doc.squash_undo(n_undo)
            elif len(new) > 1:
                og2, gid = groups.group(og, set(new))
                if gid is not None:
                    self.doc.set_groups(nref.src, nref.index, obj=og2)
                    self.doc.squash_undo(n_undo)
            self._reselect(cv, nref, new)
            self.statusBar().showMessage(f"Kombination aufgehoben: {len(new)} Objekte"
                                         + (" (einzeln, nicht gruppiert)" if was_split else " (gruppiert)")
                                         + " · Text auf dieser Seite ist jetzt in Kurven – Strg+Z nimmt es zurück",
                                         10000)
            return
        key = job["key"]
        parts = V.group_subpaths(subs_pdf)
        if len(parts) < 2 or key not in self.doc.sel_rules:
            self._apply_cut_nodes(key, subs_pdf, sum(len(s["nodes"]) for s in subs_pdf))
            return
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        objs = new_sel.pop(key)
        new_shapes.pop(key, None)
        n = 0
        for part in parts:
            g = V.subpaths_geom(part)
            d = cutshape.to_desc(g) if g is not None else None
            if d is None:
                continue
            d = cutshape.with_bez(d, V.subs_to_tuple(part))
            k2 = tuple(key[:5]) + (0.0, True, True, next(_uid)) + tuple(key[9:])
            new_sel[k2] = objs if n == 0 else cutshape.SHAPE_ONLY
            new_shapes[k2] = d
            n += 1
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                       "Konturen werden erzeugt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Kombination aufheben fehlgeschlagen:\n{e}")
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        self.statusBar().showMessage(f"Kombination aufgehoben: {n} einzelne Schneidekonturen (Strg+Z)", 8000)

    def _apply_cut_nodes(self, key, subs_pdf, n):
        from . import cutshape, vecedit as V
        from .document import _uid
        if cutshape.is_line(self.doc.sel_shape.get(key)):    # offene Flex-cut-Linie (259): bleibt offen
            d = cutshape.line_desc(subs_pdf)
            if d is None or key not in self.doc.sel_rules:
                return
            new_shapes = dict(self.doc.sel_shape)
            new_shapes[key] = d
            self._pages_before = list(self.doc.pages)
            try:
                changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=dict(self.doc.sel_rules),
                                                                         shapes=new_shapes, progress=prog),
                                     "Linie wird erzeugt …")
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"Knoten übernehmen fehlgeschlagen:\n{e}")
                return
            if changed:
                self._reset_renders()
                self._after_change(follow=False, keep_view=True)
                self.statusBar().showMessage(f"Flex-cut-Linie mit {n} Knoten übernommen (Strg+Z)", 8000)
            return
        if any(not sb["closed"] for sb in subs_pdf) and key in self.doc.sel_rules:
            # 294: an Knoten getrennt/geöffnet – die Schneidekontur wird eine offene Linie (geschlossene Teilpfade
            # bleiben als Linienzug auf ihren Startpunkt geschlossen)
            ls = []
            for sb in subs_pdf:
                ns = [list(x) for x in sb["nodes"]]
                if sb["closed"] and len(ns) >= 2:
                    f = ns[0]
                    ns.append([f[0], f[1], f[2], None, f[4]])
                    ns[0] = [f[0], f[1], None, f[3], f[4]]
                ls.append({"closed": False, "nodes": ns})
            d = cutshape.line_desc(ls)
            if d is None:
                return
            new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
            objs = new_sel.pop(key)
            new_shapes.pop(key, None)
            k2 = tuple(key[:5]) + (0.0, True, True, next(_uid)) + tuple(key[9:])
            new_sel[k2] = objs
            new_shapes[k2] = d
            self._pages_before = list(self.doc.pages)
            try:
                self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                           "Linie wird erzeugt …")
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"Knoten übernehmen fehlgeschlagen:\n{e}")
                return
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
            self.statusBar().showMessage(f"Schneidekontur getrennt: jetzt offene Linie mit {n} Knoten (Strg+Z)", 8000)
            return
        g = V.subpaths_geom(subs_pdf)
        d = cutshape.to_desc(g) if g is not None else None
        if d is None:
            QMessageBox.warning(self, APP_NAME, "Die bearbeitete Kontur hat keine Fläche.")
            return
        d = cutshape.with_bez(d, V.subs_to_tuple(subs_pdf))
        if key not in self.doc.sel_rules:
            return
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        if key in new_shapes and abs(float(key[5] or 0.0)) < 0.05:
            new_shapes[key] = d
        else:                                         # Abstand einrechnen: neue Form-Kontur ohne Abstand
            objs = new_sel.pop(key)
            new_shapes.pop(key, None)
            k2 = tuple(key[:5]) + (0.0, True, True, next(_uid)) + tuple(key[9:])
            new_sel[k2] = objs
            new_shapes[k2] = d
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                                 "Kontur wird erzeugt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Knoten übernehmen fehlgeschlagen:\n{e}")
            return
        if changed:
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
            self.statusBar().showMessage(f"Schneidekontur mit {n} Knoten übernommen (Strg+Z)", 8000)

    # ---- Schneidekonturen: Knoten und Formen --------------------------------------------------------------
    def _cut_vec_menus(self, m, cv, it, tg):
        from . import vecedit as V
        sel = cv.cut_selection()
        units = sel[1] if sel else []
        sm = m.addMenu("Formen")
        good = len(units) >= 2 and all(u["kind"] == "sel" and not u.get("keys") and not u.get("member")
                                       for u in units)
        for op in (V.WELD, V.TRIM, V.INTERSECT, V.EXCLUDE):
            a = sm.addAction(V.OP_NAMES[op] + (" (größte Kontur)" if op == V.TRIM else ""),
                             lambda o=op: self._cut_shape_op(cv, o))
            a.setEnabled(good)
        sm.addSeparator()
        self._menu_check(sm, "Ausgangskonturen behalten", bool(getattr(self.settings, "shape_keep", False)),
                         self._set_shape_keep)

    def _cut_shape_op(self, cv, op):
        """Formen für PrimeView-Schneidekonturen: Ergebnis als neue Form-Kontur (ohne Abstand)."""
        from . import cutshape, vecedit as V
        from .document import _uid
        from shapely.ops import unary_union
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        si, pi = it.ref.src, it.ref.index
        units = self._expand_groups(si, pi, units)
        if len(units) < 2 or any(u["kind"] != "sel" or u.get("open") or u.get("keys") or u.get("member") or u.get("area") is None
                                 for u in units):
            self.statusBar().showMessage("Formen: mindestens zwei PrimeView-Schneidekonturen markieren (Linien der "
                                         "Datei bzw. Konturen aus Farbregeln vorher umwandeln)", 8000)
            return
        keep = bool(getattr(self.settings, "shape_keep", False))
        if op == V.TRIM:
            units = sorted(units, key=lambda u: -u["area"].area)      # größte zuerst = wird zugeschnitten
        res = [g for g, _k in V.boolean_geoms(op, [u["area"] for u in units]) if g is not None]
        G = unary_union(res) if res else None
        if G is None or G.is_empty:
            self.statusBar().showMessage(f"{V.OP_NAMES[op]}: das Ergebnis ist leer (keine Überlappung)", 8000)
            return
        drop = [units[0]] if op == V.TRIM else ([] if keep else list(units))
        new_sel, new_shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        all_units = self.doc.cut_units(si, pi)
        for u in drop:
            key = u["key"]
            if key not in new_sel:
                continue
            if key in new_shapes:
                dd = cutshape.without(new_shapes[key], u["area"])
                if dd is None:
                    new_sel.pop(key, None)
                    new_shapes.pop(key, None)
                else:
                    new_shapes[key] = dd
            else:
                mine = [x for x in all_units if x["kind"] == "sel" and x["key"] == key]
                gone = [x for x in drop if x["key"] == key]
                if len(gone) >= len(mine):
                    new_sel.pop(key, None)
                else:
                    rest = frozenset(new_sel[key]) - frozenset(u.get("objs") or ())
                    new_sel[key] = rest or cutshape.SHAPE_ONLY
        k0 = units[-1]["key"] if op != V.TRIM else units[0]["key"]
        k = (si, pi, recolor.CUT, k0[3], k0[4], 0.0, True, True, next(_uid))
        k = recolor.with_cut_bleed(k, recolor.cut_bleed_of(k0))
        d = cutshape.to_desc(G)
        if d is None:
            return
        new_sel[k] = cutshape.SHAPE_ONLY
        new_shapes[k] = d
        self._pages_before = list(self.doc.pages)
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                       "Konturen werden erzeugt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"{V.OP_NAMES[op]} fehlgeschlagen:\n{e}")
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        cur = self.doc.pages[self.doc.find(it.ref.uid)]
        it2 = cv._item_by_uid(cur.uid)
        if it2 is not None:
            ids = [u["id"] for u in self.doc.cut_units(cur.src, cur.index) if u["kind"] == "sel" and u["key"] == k]
            if ids:
                cv.set_cut_selection(it2, ids)
        self.statusBar().showMessage(f"{V.OP_NAMES[op]}: {len(units)} Schneidekonturen → neue Kontur"
                                     + (" · Ausgangskonturen behalten" if keep and op != V.TRIM else "")
                                     + " (Strg+Z)", 10000)

    # ---- Vieleck bearbeiten (seit 1.8.38) -------------------------------------------------------------------
    def _start_poly(self, cv, it, pts, apply, what):
        """Punkte-Editor starten; apply(desc) übernimmt das fertige Vieleck (PDF-Koordinaten der Quellseite)."""
        from . import cutshape
        po, mapper = cv.obj_context(it)
        snaps = cutshape.corner_points(po, mapper)
        self._poly_job = {"cv": cv, "it": it, "mapper": mapper, "apply": apply}
        for c in (self.canvas, self.canvas2):
            c.clear_obj_selection()
            c.clear_cut_selection()
        self.active = cv
        cv.start_poly_edit(it, pts, snaps)
        self.statusBar().showMessage(
            f"{what}: Punkte ziehen (rasten an Objektecken ein, Alt = frei) · an einer Kante ziehen fügt einen Punkt ein · "
            "Doppelklick/Rechtsklick/Entf auf einem Punkt entfernt ihn · Enter übernimmt, Esc bricht ab", 0)

    def _on_poly_finished(self, cv, ok):
        from . import cutshape, objsel
        job = getattr(self, "_poly_job", None)
        pp = cv.poly_points()
        cv.end_poly_edit()
        self._poly_job = None
        self.statusBar().clearMessage()
        if not ok or job is None or pp is None or job["cv"] is not cv:
            if job is not None:
                self.statusBar().showMessage("Punkte bearbeiten abgebrochen", 4000)
            return
        _it, pts = pp
        pdf = [objsel.to_pdf(job["mapper"], x, y) for x, y in pts]
        job["apply"](cutshape.poly_desc(pdf))

    def _edit_points(self, cv, it, key):
        """Punkte einer Form-Kontur bearbeiten."""
        from . import cutshape
        d = self.doc.sel_shape.get(key)
        if not d:
            return
        _po, mapper = cv.obj_context(it)
        pts = [mapper(p) for p in cutshape.points(d)]

        def apply(desc):
            if key not in self.doc.sel_rules:
                return
            shapes = dict(self.doc.sel_shape)
            shapes[key] = desc
            self._pages_before = list(self.doc.pages)
            try:
                changed = self._busy(lambda prog: self.doc.set_cut_edits(shapes=shapes, progress=prog),
                                     "Kontur wird erzeugt …")
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"Punkte übernehmen fehlgeschlagen:\n{e}")
                return
            if changed:
                self._reset_renders()
                self._after_change(follow=False, keep_view=True)
                self.statusBar().showMessage(f"Schneidekontur mit {len(cutshape.points(desc))} Punkten übernommen "
                                             "(Strg+Z)", 8000)
        self._start_poly(cv, it, pts, apply, "Schneidekontur bearbeiten")

    def _convert_file_cuts(self, cv, it, items):
        """Schneidekontur-Linien der Datei in PrimeView-Schneidekonturen umwandeln (Punkt 83)."""
        from . import spotlib

        def lab_of(name):
            hit = spotlib.lookup(name, spots.libs())
            return tuple(round(float(v), 2) for v in hit[0]) if hit else None
        ref = it.ref
        tol = 0.0
        n_open = self._open_subs(ref, items)
        if n_open:                              # Punkt 146: offene Linien schließen/verketten?
            v = self._ask_close_tol(n_open)
            if v is None:
                return
            tol = v * 72.0 / 25.4
        self._pages_before = list(self.doc.pages)
        rep = {}
        try:
            n, nopen = self._busy(lambda prog: self.doc.convert_file_cuts(ref, list(items), lab_of, prog, tol=tol,
                                                                          report=rep),
                                  "Konturen werden umgewandelt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Umwandeln fehlgeschlagen:\n{e}")
            return
        for c in (self.canvas, self.canvas2):
            c.clear_obj_selection()
            c.clear_cut_selection()
        if not n:
            self.statusBar().showMessage("Keine geschlossene Schneidekontur zum Umwandeln gefunden"
                                         + (f" ({nopen} offene Linie(n) bleiben, rot markiert – Toleranz erhöhen?)"
                                            if nopen else ""), 10000)
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        msg = f"{n} Schneidekontur(en) der Datei in PrimeView-Schneidekonturen umgewandelt – jetzt versetzen, " \
              "abrunden, Punkte bearbeiten und Überfüllung möglich"
        if rep.get("rings"):
            msg += f" · davon {rep['rings']} aus offenen Linien geschlossen bzw. verkettet"
        if rep.get("lines"):
            msg += f" · davon {rep['lines']} offene Flex-cut-Linie(n)"
        if nopen:
            msg += f" · {nopen} offene Linie(n) bleiben offene Schneidelinien ohne Überfüllung (rot markiert)"
        self.statusBar().showMessage(msg + " (Strg+Z)", 12000)

    def _open_subs(self, ref, items):
        """Anzahl offener Teilpfade in den Linien `items` (Objekt bzw. (Objekt, Teil))."""
        from . import objsel
        try:
            po = objsel.page_objects(self.doc.sources[ref.src].path, ref.index)
        except Exception:
            return 0
        n = 0
        for x in items:
            oi = x[0] if isinstance(x, tuple) else x
            if not 0 <= oi < len(po.objs):
                continue
            o = po.objs[oi]
            subs = o.subs or ()
            if isinstance(x, tuple):
                objsel.parts(po, oi)
                s_ = o.part_sub[x[1]] if o.part_sub and x[1] < len(o.part_sub) else None
                n += 1 if s_ is not None and s_ < len(subs) and not subs[s_][3] else 0
            else:
                n += sum(1 for sb in subs if not sb[3])
        return n

    def _ask_close_tol(self, n_open):
        """Toleranz zum Schließen/Verketten offener Linien abfragen (mm, 0 = nicht schließen) oder None (Abbrechen)."""
        from PySide6.QtWidgets import QDoubleSpinBox, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Offene Linien")
        lay = QVBoxLayout(dlg)
        lab = QLabel(f"{n_open} offene Linie(n) dabei. Enden, die höchstens so weit auseinanderliegen, werden "
                     "verbunden – die Linie wird geschlossen bzw. offene Stücke werden zu Ringen verkettet und mit "
                     "umgewandelt. Was offen bleibt, bleibt eine offene Schneidelinie ohne Überfüllung (rot markiert).")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        row = QHBoxLayout()
        row.addWidget(QLabel("Schließen und verketten bis"))
        sp = QDoubleSpinBox()
        sp.setRange(0.0, 10.0)
        sp.setDecimals(2)
        sp.setSingleStep(0.1)
        sp.setSuffix(" mm")
        sp.setValue(float(getattr(self.settings, "cut_close_tol", 0.5) or 0.0))
        sp.setToolTip("0 = offene Linien nicht schließen")
        row.addWidget(sp)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return None
        self.settings.cut_close_tol = round(float(sp.value()), 2)
        self.settings.save()
        return self.settings.cut_close_tol

    def _delete_cuts(self, cv):
        """Markierte Schneidekonturen entfernen: Zuweisungen der Objektauswahl kürzen, Konturen aus Farbregeln auf
        dieser Seite ausnehmen (übrige Konturen der Regel bleiben als Zuweisung), Konturlinien der Datei löschen.
        Bleibt keine Kontur auf der Seite, geht auch die Überfüllung."""
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        ref = it.ref
        si, pi = ref.src, ref.index
        shapes = {}
        new_sel, new_skip, file_items = self.doc.cut_removal(si, pi, [u["id"] for u in units], shapes=shapes)
        nb, nm = self._bleed_after_removal(si, pi, new_sel, skip=new_skip, drop_file=file_items)
        if nb is None:
            nb, nm = dict(self.doc.page_bleed), dict(self.doc.page_bleed_mode)
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, bleed=nb, skip=new_skip,
                                                                     progress=prog, mode=nm, shapes=shapes),
                                 "Konturen werden entfernt …")
            nfile = 0
            if file_items:
                cur = self.doc.pages[self.doc.find(ref.uid)]
                nfile = self._busy(lambda prog: self.doc.delete_objects(cur, file_items, prog),
                                   "Konturen werden entfernt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekontur entfernen fehlgeschlagen:\n{e}")
            return
        cv.clear_cut_selection()
        if not changed and not nfile:
            self.statusBar().showMessage("Nichts geändert", 5000)
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        msg = f"{len(units)} Schneidekontur(en) entfernt"
        if (si, pi) in self.doc.page_bleed:
            msg += " – Überfüllung der übrigen Konturen bleibt"
        elif nb is not None and (si, pi) not in nb:
            msg += " – mit Überfüllung"
        self.statusBar().showMessage(msg + " · Strg+Z holt sie zurück", 8000)

    def _art_combo(self, art="kiss"):
        """259: Auswahl der Art einer neuen Schneidekontur – Kiss-cut (CutPath) oder Flex-cut (Thru-cut). Vorgabe immer
        Kiss-cut; die Wahl wird nicht gespeichert."""
        from PySide6.QtWidgets import QComboBox
        c = QComboBox()
        c.addItem(f"Kiss-cut ({recolor.cut_default()})", "kiss")
        c.addItem(f"Flex-cut ({recolor.flex_default()}) – Perforation, Abrisslinie", "flex")
        c.setCurrentIndex(1 if art == "flex" else 0)
        c.setToolTip("Kiss-cut: Anschnitt bis auf das Trägermaterial (Spotfarbe der Schneidekontur, z. B. CutPath).\n"
                     f"Flex-cut: Spotfarbe „{recolor.flex_default()}“ – der PrintFactory Editor legt daraus eine "
                     "Flex-cut-Ebene an, im PrintFactory Layout sind die Thru-cut-Parameter einstellbar.")
        return c

    @staticmethod
    def _flex_warn_text():
        return ("Flex-cut: Spotfarbe „" + recolor.flex_default() + "“ – der PrintFactory Editor legt daraus eine "
                "Flex-cut-Ebene an; im Layout die Thru-cut-Parameter einstellen.")

    def _cut_dialog(self, off=None, holes=None, bleed=None, holes_on=True, edit=False, note="", rnd=None, bmode=None,
                    form_on=False, img_on=False, line_on=False, line_open=0, art=None, art_on=True, open_line=False):
        """Abstand der Schneidekontur, „Innere Konturen mitschneiden“, Ecken runden und Überfüllung abfragen →
        (mm, Löcher, Überfüllung mm, rund, Form der Überfüllung) oder None. edit=True: vorhandene Kontur bearbeiten (Abstand auch nach
        innen). Ohne Abstand liegt die Kontur exakt auf der Objektkante (Ecken wie das Objekt)."""
        from PySide6.QtWidgets import QDoubleSpinBox, QDialogButtonBox, QComboBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Schneidekontur bearbeiten" if edit else "Schneidekontur")
        lay = QVBoxLayout(dlg)
        self._cut_art = "kiss"
        if note:
            nl = QLabel(note)
            nl.setWordWrap(True)
            lay.addWidget(nl)
        ac = aw = None
        if art_on:                              # 259: Art Kiss-cut / Flex-cut
            arow = QHBoxLayout()
            arow.addWidget(QLabel("Art:"))
            ac = self._art_combo(art or "kiss")
            arow.addWidget(ac, 1)
            lay.addLayout(arow)
            aw = QLabel(self._flex_warn_text())
            aw.setWordWrap(True)
            aw.setObjectName("muted")
            lay.addWidget(aw)
            aw.setVisible(ac.currentData() == "flex")
            ac.currentIndexChanged.connect(lambda _i: (aw.setVisible(ac.currentData() == "flex"), dlg.adjustSize()))
        fc = pc = None
        if form_on:                             # seit 1.8.38: Form der Kontur
            frow = QHBoxLayout()
            frow.addWidget(QLabel("Form:"))
            fc = QComboBox()
            fc.addItem("Objektkontur (folgt der Form der Objekte)", "obj")
            fc.addItem("Rechteck (kleinstes Rechteck um die markierten Objekte)", "rect")
            if img_on:                          # seit 1.9.6: Umriss der Transparenz eines Bildes (Punkt 104)
                fc.addItem("Bildumriss (Transparenz des Bildes) – Schwelle und Glätten im nächsten Schritt", "img")
            if line_on:                         # seit 1.9.12: markierte Kontur wird die Schneidekontur (Punkt 140)
                fc.addItem("Linie übernehmen (die markierte Kontur wird Schneidekontur, nicht mehr gedruckt)", "line")
            want = getattr(self.settings, "sel_cut_form", "obj")
            ok_want = (want != "img" or img_on) and (want != "line" or line_on)
            fc.setCurrentIndex(max(0, fc.findData(want if ok_want else "obj")))
            frow.addWidget(fc, 1)
            lay.addLayout(frow)
            pc = QCheckBox("Danach Punkte bearbeiten (verschieben, einfügen – rasten an Objektecken ein)")
            pc.setToolTip("Das Rechteck erscheint auf der Seite: Punkte ziehen, an einer Kante ziehen fügt einen Punkt "
                          "ein, Enter übernimmt. Abstand und Ecken abrunden wirken danach auf das Vieleck.")
            pc.setChecked(bool(getattr(self.settings, "sel_cut_points", False)))
            lay.addWidget(pc)
        tl_row = tol_sp = None
        if form_on and line_on:                 # Linie übernehmen: offene Linien schließen/verketten (Punkt 146)
            tl_row = QWidget()
            tlh = QHBoxLayout(tl_row)
            tlh.setContentsMargins(0, 0, 0, 0)
            tlh.addWidget(QLabel("Offene Linien schließen und verketten bis"))
            tol_sp = QDoubleSpinBox()
            tol_sp.setRange(0.0, 10.0)
            tol_sp.setDecimals(2)
            tol_sp.setSingleStep(0.1)
            tol_sp.setSuffix(" mm")
            tol_sp.setValue(float(getattr(self.settings, "cut_close_tol", 0.5) or 0.0))
            tol_sp.setToolTip("Enden, die höchstens so weit auseinanderliegen, werden verbunden (Linie geschlossen, "
                              "offene Stücke zu Ringen verkettet). Offen bleibende Linien werden nicht übernommen und "
                              "bleiben gedruckt. 0 = nicht schließen.")
            tlh.addWidget(tol_sp)
            if line_open:
                tlh.addWidget(QLabel(f"({line_open} offen)"))
            tlh.addStretch(1)
            lay.addWidget(tl_row)
        lay.addWidget(QLabel("Abstand der Schneidekontur zum Objekt (mm, negativ = nach innen):" if not edit
                             else "Kontur versetzen – Abstand zum Objekt (mm, negativ = nach innen):"))
        sp = QDoubleSpinBox()
        sp.setRange(-20.0, 100.0)               # negativ = Kontur nach innen (seit 1.8.36 auch beim Anlegen)
        sp.setDecimals(1)
        sp.setSuffix(" mm")
        sp.setValue(float(self.settings.sel_cut_mm or 0.0) if off is None else float(off))
        lay.addWidget(sp)
        cb = QCheckBox("Innere Konturen (Löcher, Punzen) mitschneiden")
        cb.setToolTip("Aus: nur die Außenkontur um die gewählten Objekte – Löcher (z. B. Punzen eines „O“ oder das Innere "
                      "eines Rahmens) werden nicht geschnitten.\nAn: auch um jedes Loch eine Kontur.")
        cb.setChecked(bool(self.settings.sel_cut_holes) if holes is None else bool(holes))
        cb.setEnabled(holes_on)
        lay.addWidget(cb)
        cr = QCheckBox("Ecken abrunden (nur mit Abstand)")
        cr.setToolTip("An: die Kontur mit Abstand läuft an Ecken rund um das Objekt.\nAus: Ecken spitz wie beim Objekt "
                      "(sehr spitze Ecken werden gekappt).\nOhne Abstand liegt die Kontur immer exakt auf der Objektkante.")
        cr.setChecked(bool(getattr(self.settings, "sel_cut_round", True)) if rnd is None else bool(rnd))
        lay.addWidget(cr)
        row = QHBoxLayout()
        bl_lab = QLabel("Überfüllung:")
        row.addWidget(bl_lab)
        bl = BleedSpin()                        # 343: bis 3 mm je 0,1, darüber je 0,5
        bl.setRange(0.0, 20.0)
        bl.setDecimals(1)
        bl.setSuffix(" mm")
        bl.setValue(float(self.settings.sel_cut_bleed or 0.0) if bleed is None else float(bleed))
        tip = ("Objekte, deren Kante auf der Schneidekontur liegt, werden in ihrer Farbe um diesen Wert nach außen "
               "verlängert (gegen weiße Blitzer beim Konturschnitt). Zählt nicht zur Objektgröße; gilt für diese "
               "Schneidekontur (jede Kontur hat ihren eigenen Wert). 0 = keine Überfüllung.\nBei Abstand nach innen "
               "(negativ) wird ab der Schnittlinie gemessen – der Überstand des Motivs zählt mit. Bei Abstand nach "
               "außen bleibt der weiße Zwischenraum – dann keine Überfüllung.")
        bl.setToolTip(tip)
        bl_lab.setToolTip(tip)
        row.addWidget(bl)
        from .dialogs import img_bleed_combo
        ib = img_bleed_combo(bmode if bmode in ("edges", "mirror") else getattr(self.settings, "img_bleed", "edges"))
        row.addWidget(ib)
        rb = QComboBox()                                    # 235: Vektor / Raster / Automatisch
        rb.addItem("Verfahren: automatisch", "auto")
        rb.addItem("Verfahren: Vektor (Kanten verlängern)", "vector")
        rb.addItem("Verfahren: gerastert (Pixel verlängern)", "raster")
        rb.setCurrentIndex(max(0, rb.findData(getattr(self.settings, "bleed_raster", "auto"))))
        rb.setToolTip("Vektor: jedes Objekt verlängert seine Kanten in seiner Farbe.\nGerastert: der Bereich an der "
                      "Schnittlinie wird gerendert (CMYK, 300 ppi), die Pixel wachsen nach außen – nahtlos über "
                      "Bild-/Vektorgrenzen (z. B. Bildkacheln aus Transparenzreduzierung). Spotfarben werden in der "
                      "Überfüllung zur CMYK-Näherung.\nAutomatisch: gerastert, wenn an der Kontur Bilder oder "
                      "Verläufe liegen, sonst Vektor.\nGilt für alle Schneidekonturen; „Bilder: …“ wählt dabei "
                      "Kantenpixel bzw. spiegeln.")
        row.addWidget(rb)
        row.addStretch(1)
        lay.addLayout(row)

        if open_line:                           # offene Flex-cut-Linie: ohne Abstand, Löcher, Ecken, Überfüllung
            sp.setValue(0.0)
            bl.setValue(0.0)
            for w_ in (sp, cb, cr, bl, bl_lab, ib, rb):
                w_.setEnabled(False)

        def upd(_v=None):
            if open_line:
                return
            on = sp.value() < 0.05              # 339: Überfüllung bei Abstand 0 und negativ
            bl.setEnabled(on)
            bl_lab.setEnabled(on)
            ib.setEnabled(on)
            rb.setEnabled(on)
            cr.setEnabled(abs(sp.value()) >= 0.05)
            if fc is not None:
                rect = fc.currentData() == "rect"
                pc.setEnabled(rect)
                cb.setEnabled(holes_on and not rect)
                if fc.currentData() == "img":
                    pc.setEnabled(False)
                if tl_row is not None:
                    tl_row.setVisible(fc.currentData() == "line")
        sp.valueChanged.connect(upd)
        if fc is not None:
            fc.currentIndexChanged.connect(upd)
        upd()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        if form_on and not edit and not open_line:          # 330: Werte als Schritt einer Vorgabe
            def cut_step():
                o_ = round(float(sp.value()), 1)
                return {"kind": "cut", "form": (fc.currentData() if fc is not None else "obj") or "obj",
                        "art": (ac.currentData() if ac is not None else None) or "kiss", "off": o_,
                        "holes": bool(cb.isChecked()), "rnd": bool(cr.isChecked()) if abs(o_) >= 0.05 else True,
                        "bleed": round(float(bl.value()), 1), "bmode": ib.currentData() or "edges"}
            b_pre = bb.addButton("Als Vorgabe speichern …", QDialogButtonBox.ActionRole)
            b_pre.setToolTip("Diese Werte als Schritt „Schneidekontur“ in einer Vorgabe speichern")
            b_pre.setAutoDefault(False)

            def save_pre():
                st = cut_step()
                if st["form"] not in ("obj", "rect"):
                    QMessageBox.information(dlg, "Vorgabe", "Vorgaben unterstützen die Formen Objektkontur und "
                                            "Rechteck.")
                    return
                self._preset_save_step(st, dlg)
            b_pre.clicked.connect(save_pre)
        lay.addWidget(bb)
        sp.setFocus()
        sp.selectAll()
        if dlg.exec() != QDialog.Accepted:
            return None
        art_v = (ac.currentData() if ac is not None else None) or "kiss"
        self._cut_art = art_v
        self._cut_extra = {"form": "obj", "points": False, "art": art_v}
        if fc is not None:
            self._cut_extra = {"form": fc.currentData() or "obj", "points": bool(pc.isChecked()), "art": art_v}
            self.settings.sel_cut_form = self._cut_extra["form"]
            self.settings.sel_cut_points = self._cut_extra["points"]
            if tol_sp is not None and self._cut_extra["form"] == "line":
                self._cut_extra["tol"] = round(float(tol_sp.value()), 2)
                self.settings.cut_close_tol = self._cut_extra["tol"]
        o = round(float(sp.value()), 1)
        b = round(float(bl.value()), 1)
        if open_line:
            return 0.0, False, 0.0, True, "edges"
        self.settings.sel_cut_mm = o
        if holes_on and cb.isEnabled():
            self.settings.sel_cut_holes = cb.isChecked()
        im = ib.currentData() or "edges"
        if abs(o) < 0.05:
            self.settings.sel_cut_bleed = b
            self.settings.img_bleed = im
            self._set_bleed_raster(rb.currentData() or "auto")
        else:
            self.settings.sel_cut_round = cr.isChecked()
        self.settings.save()
        return o, cb.isChecked(), b, (cr.isChecked() if abs(o) >= 0.05 else True), im

    def _set_bleed_raster(self, mode):
        """235: Verfahren der Überfüllung (alle Schneidekonturen) – Anzeige-Dateien neu, wenn geändert."""
        from . import bleed
        mode = mode if mode in ("auto", "vector", "raster") else "auto"
        if mode == bleed.RASTER_MODE:
            return
        bleed.RASTER_MODE = mode
        self.settings.bleed_raster = mode
        self.settings.save()
        if self.doc:
            QTimer.singleShot(0, self._reapply_bleed)

    def _reapply_bleed(self):
        if not self.doc:
            return
        try:
            self._busy(lambda prog: self.doc._apply_rules(prog), "Überfüllung wird neu berechnet …")
        except Exception:
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)

    def _finish_current(self, it, idxs):
        """284: Weiß/Lack-Zuordnungen der markierten Objekte: {Funktion: (spec, Spread mm)} (erste je Funktion)."""
        from . import finishgen
        if not self.doc or it is None:
            return {}
        si, pi = it.ref.src, it.ref.index
        out = {}
        for k, v in self.doc.sel_rules.items():
            if k[0] != si or k[1] != pi or k[2] not in (recolor.WHITE, recolor.GLOSS) or not v or not (v & set(idxs)):
                continue
            if k[2] in out:
                continue
            spec = k[6] if len(k) > 6 and finishgen.is_spec(k[6]) else None
            out[k[2]] = (spec, float(k[5] or 0.0) if spec else 0.0)
        return out

    def _finish_edit(self, cv):
        """284: Methode/Deckkraft/Spread der Weiß-/Lack-Zuordnung der markierten Objekte ändern (gleicher Dialog)."""
        from . import finishdlg, objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc or self._locked_refuse(cv):
            return
        it, po, idxs = sel
        cur = self._finish_current(it, idxs)
        if not cur:
            return
        fin = finishdlg.ask(self, list(cur), self.settings, init=cur, edit=True,
                            names={u: self._shape_target(u)[0] for u in (recolor.WHITE, recolor.GLOSS)},
                            info=f"{len({objsel.base_index(i) for i in idxs})} Objekt(e) markiert")
        if fin is None:
            return
        self._assign_apply(cv, it, po, frozenset(idxs), tuple(fin), 0.0, False, None, True, "edges", finish=fin)

    def _assign_sel(self, cv, uses):
        """Schneidekontur/Lack/Weiß für die ausgewählten Objekte (uses leer = Zuweisung entfernen). Schneidekontur als
        Rechteck um die Objekte, auf Wunsch danach mit bearbeitbaren Punkten (seit 1.8.38)."""
        from . import cutshape, objsel
        sel = cv.obj_selection()
        if sel is None or not self.doc:
            return
        it, po, idxs = sel
        off, holes, bleed, rnd, bmode = 0.0, False, None, True, "edges"
        desc = None
        fin = None
        if any(u in (recolor.WHITE, recolor.GLOSS) for u in uses):     # 284: Methode, Deckkraft, Spread/Choke
            from . import finishdlg
            fills = sorted(i for i in idxs if isinstance(i, int) and po.objs[i].kind in ("fill", "both"))
            rep = [] if fills and recolor.CUT not in uses and not self._idxs_locked(it, idxs) else None
            fin = finishdlg.ask(self, [u for u in uses if u in (recolor.WHITE, recolor.GLOSS)], self.settings,
                                names={u: self._shape_target(u)[0] for u in (recolor.WHITE, recolor.GLOSS)},
                                info=f"{len({objsel.base_index(i) for i in idxs})} Objekt(e) markiert",
                                replace=rep)
            if fin is None:
                return
            self.settings.fin_uses = list(fin)          # 310: Vorauswahl für „Weiß / Lack …“
            self._last_step("finish", {"fin": dict(fin)})     # 330
            uses = tuple(u for u in uses if u == recolor.CUT) + tuple(fin)
            if rep and rep[0]:                   # 308: Weiß/Lack als freie Form, danach die Flächen löschen
                rest = frozenset(i for i in idxs if i not in fills)
                if rest:
                    self._assign_apply(cv, it, po, rest, uses, off, holes, bleed, rnd, bmode, finish=fin)
                self._finish_replace(cv, it.ref.uid, fills, fin)
                return
        if recolor.CUT in uses:
            img_on = any(po.objs[objsel.base_index(i)].kind == "image"
                         and (po.objs[objsel.base_index(i)].imginfo or {}).get("alpha") for i in idxs)
            line_objs = [i for i in idxs if (isinstance(i, int) or (isinstance(i, tuple) and isinstance(i[1], int)))
                         and po.objs[objsel.base_index(i)].kind == "stroke"      # reine Konturen (Fläche bleibt sonst)
                         and po.objs[objsel.base_index(i)].subs]
            line_open = self._open_subs(it.ref, line_objs) if line_objs else 0
            r = self._cut_dialog(form_on=True, img_on=img_on, line_on=bool(line_objs), line_open=line_open)
            if r is None:
                return
            off, holes, bleed, rnd, bmode = r
            ex = getattr(self, "_cut_extra", {}) or {}
            if ex.get("form") in ("obj", "rect"):           # 330: zuletzt benutzte Werte
                self._last_step("cut", {"form": ex.get("form"), "art": ex.get("art") or "kiss", "off": off,
                                        "holes": bool(holes), "rnd": bool(rnd), "bleed": float(bleed or 0.0),
                                        "bmode": bmode or "edges"})
            if ex.get("form") == "line":
                if set(uses) != {recolor.CUT}:      # Lack/Weiß wie bisher aus den Objekten
                    self._assign_apply(cv, it, po, idxs, tuple(u for u in uses if u != recolor.CUT), off, holes,
                                       bleed, rnd, bmode, finish=fin)
                self._adopt_lines(cv, it, line_objs, off, holes, bleed, rnd, bmode, ex.get("tol", 0.0))
                return
            if ex.get("form") == "img":
                if set(uses) != {recolor.CUT}:      # Lack/Weiß wie bisher aus den Objekten
                    self._assign_apply(cv, it, po, idxs, tuple(u for u in uses if u != recolor.CUT), off, holes,
                                       bleed, rnd, bmode, finish=fin)
                self._contour_sel(cv, cut=r)
                return
            if ex.get("form") == "rect":
                holes = False
                _po, mapper = cv.obj_context(it)
                rect = cutshape.bbox_rect(po, idxs, mapper)
                if not rect:
                    self.statusBar().showMessage("Für die Auswahl lässt sich kein Rechteck bilden", 6000)
                    return
                args = (cv, it, po, idxs, uses, off, holes, bleed, rnd, bmode)
                if ex.get("points"):
                    self._start_poly(cv, it, rect, lambda d: self._assign_apply(*args, desc=d, finish=fin),
                                     "Schneidekontur (Rechteck)")
                    return
                desc = cutshape.poly_desc([objsel.to_pdf(mapper, x, y) for x, y in rect])
        self._assign_apply(cv, it, po, idxs, uses, off, holes, bleed, rnd, bmode, desc=desc, finish=fin)

    def _finish_replace(self, cv, uid, fills, fin):
        """308: Weiß/Lack (Methode Shape) als freie Formen aus den Flächen der Objekte `fills` anlegen und danach deren
        Füllung entfernen (Kontur bleibt). Ein Rückgängig-Schritt."""
        from . import cutshape, objsel, vecedit as V
        from .document import _uid
        if not self.doc or self.doc.find(uid) < 0:
            return
        cur = self.doc.pages[self.doc.find(uid)]
        si, pi = cur.src, cur.index
        path = self.doc.sources[si].path
        po = objsel.page_objects(path, pi)
        try:
            _s, one, _n = objsel.prepared_page(path, pi)
            pg = V.Page(one, objsel.raw_cached(path, pi))
        except Exception:
            pg = None
        descs = []
        for i in fills:
            o = po.objs[i]
            g = o.fgeom if o.kind == "both" and getattr(o, "fgeom", None) is not None else o.geom
            if g is None or g.is_empty:
                continue
            d = cutshape.to_desc(g)
            if d is None:
                continue
            try:                                 # Kurven der Vorlage behalten, wo die Form passt
                subs = V.object_subpaths(pg, i) if pg is not None else None
                if subs:
                    gs = V.subpaths_geom(subs)
                    if gs is not None and gs.symmetric_difference(g).area < max(0.5, g.area * 1e-3):
                        d = cutshape.with_bez(d, V.subs_to_tuple([dict(sb, closed=True) for sb in subs]))
            except Exception:
                pass
            descs.append(d)
        if not descs:
            self.statusBar().showMessage("Vorhandene Farbe ersetzen: keine Fläche gefunden", 8000)
            return
        n_undo = len(self.doc._undo)
        self._pages_before = list(self.doc.pages)
        try:
            nref, _rest = self._busy(lambda prog: self.doc.vec_edit(cur, lambda p: V.remove_fills(p, fills), prog,
                                                                    prefix="ersetzt_"), "Flächen werden ersetzt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Vorhandene Farbe ersetzen fehlgeschlagen:\n{e}")
            return
        if nref is None:
            return
        si2, pi2 = nref.src, nref.index
        new_sel, shapes = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
        for u, (spec, spread) in fin.items():
            name, lab = self._shape_target(u)
            for d in descs:
                key = (si2, pi2, u, name, lab, float(spread) if spec else 0.0, spec or False, True, next(_uid))
                new_sel[key] = cutshape.SHAPE_ONLY
                shapes[key] = d
        try:
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=shapes, progress=prog),
                       "Formen werden erzeugt …")
            self.doc.squash_undo(n_undo)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Weiß/Lack anlegen fehlgeschlagen:\n{e}")
            return
        cv.clear_obj_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        what = " und ".join(self._shape_target(u)[0] for u in fin)
        self.statusBar().showMessage(f"{len(descs)} Fläche(n) durch {what} ersetzt (freie Form, Kontur bleibt) – "
                                     "Strg+Z", 10000)

    def _adopt_lines(self, cv, it, items, off, holes, bleed, rnd, bmode, tol_mm):
        """„Linie übernehmen“ (Punkt 140): die markierten Konturen werden PrimeView-Schneidekonturen (Spotfarbe der
        Schneidekontur, z. B. CutPath) und aus dem Druck entfernt; offene Linien werden mit der Toleranz geschlossen bzw.
        verkettet (Punkt 146), übrige bleiben unverändert."""
        if not self.doc or self.doc.find(it.ref.uid) < 0 or not items:
            return
        name, lab = self._shape_target(recolor.CUT)
        flex = getattr(self, "_cut_art", "kiss") == "flex"
        self._cut_art = "kiss"
        ref = it.ref
        self._pages_before = list(self.doc.pages)
        rep = {}
        bl = (float(bleed or 0.0), bmode) if off < 0.05 else None     # 339: auch negativ
        try:
            n, nopen = self._busy(lambda prog: self.doc.convert_file_cuts(
                ref, list(items), lambda _n: lab, prog, tol=0.0 if flex else float(tol_mm or 0.0) * 72.0 / 25.4,
                keep_open=True,
                name=name, off=off, holes=holes, rnd=rnd, bleed=bl, report=rep, open_as_line=flex),
                "Linien werden übernommen …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Linie übernehmen fehlgeschlagen:\n{e}")
            return
        for c in (self.canvas, self.canvas2):
            c.clear_obj_selection()
            c.clear_cut_selection()
        if not n:
            self.statusBar().showMessage("Keine geschlossene Linie zum Übernehmen gefunden" +
                                         (f" ({nopen} offene Linie(n) – Toleranz erhöhen?)" if nopen else ""), 10000)
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        msg = f"{n} Linie(n) als Schneidekontur „{name}“ übernommen – nicht mehr gedruckt"
        if rep.get("rings"):
            msg += f" · davon {rep['rings']} aus offenen Linien geschlossen bzw. verkettet"
        if nopen:
            msg += f" · {nopen} offene Linie(n) nicht übernommen (bleiben gedruckt)"
        self.statusBar().showMessage(msg + " (Strg+Z)", 12000)

    def _assign_apply(self, cv, it, po, idxs, uses, off, holes, bleed, rnd, bmode, desc=None, img=False, finish=None,
                      drop=False):
        """Zuweisung ausführen; desc = Form der Schneidekontur (Vieleck, Bildumriss) statt der Objektform.
        drop=True (310): die Funktionen `uses` für die Objekte nur entfernen (z. B. Weiß/Lack, Kontur bleibt)."""
        from . import cutshape
        from .document import _uid
        if not self.doc or self.doc.find(it.ref.uid) < 0:
            return
        si, pi = it.ref.src, it.ref.index
        new = {}
        shapes = dict(self.doc.sel_shape)
        for k, v in self.doc.sel_rules.items():
            s_, p_, u_ = k[:3]
            if s_ == si and p_ == pi and (not uses or u_ in uses):
                if len(k) > 8 and k[8] is not None:      # Form-Kontur: gleiche Objekte neu zuweisen bzw. entfernen
                    if v & idxs and (not uses or v <= idxs):
                        shapes.pop(k, None)
                        continue
                else:
                    v = v - idxs          # dieselbe Funktion neu zuweisen bzw. entfernen
            if v:
                new[k] = v
        for u in (() if drop else uses):
            name, lab = self._shape_target(u)
            cut = u == recolor.CUT
            fs, fsp = (finish or {}).get(u, (None, 0.0)) if not cut else (None, 0.0)
            key = (si, pi, u, name, lab, off if cut else (float(fsp) if fs else 0.0), holes if cut else (fs or False),
                   rnd if cut else True)                    # 284: Weiß/Lack mit Methode (spec an Stelle 6)
            if cut and desc is not None:
                key = key + (next(_uid),)
                shapes[key] = desc
            if cut and off < 0.05:                       # Überfüllung gehört zur Kontur (seit 1.8.40; 339: auch negativ)
                d = shapes.pop(key, None)
                key = recolor.with_cut_bleed(key, (float(bleed or 0.0), bmode))
                if d is not None:
                    shapes[key] = d
            new[key] = frozenset(new.get(key, frozenset()) | idxs)
        used_names = {u: self._shape_target(u)[0] for u in uses}
        self._cut_art = "kiss"                       # 259: Art gilt nur für diese eine Kontur
        nb = nm = None
        if not uses:
            nb, nm = self._bleed_after_removal(si, pi, new)
        shrink = ""
        if recolor.CUT in uses:
            if desc is None:
                shrink = self._shrink_note(si, pi, idxs, off, holes, rnd)
            elif img:
                try:
                    g = recolor.sel_cut_shape(cutshape.geom(desc), off, holes, rnd)
                    if g is None or g.is_empty:
                        shrink = " – ⚠ Kontur nach innen: alle Teile zu klein, es entsteht keine Schneidekontur"
                except Exception:
                    pass
            else:
                try:
                    g = recolor.sel_cut_shape(cutshape.geom(desc), off, False, rnd)
                    n = len(cutshape.cut_objects(po, g, idxs))
                    if n:
                        shrink = f" – ⚠ die Kontur schneidet {n} markierte(s) Objekt(e) an"
                except Exception:
                    pass
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new, bleed=nb, progress=prog, mode=nm,
                                                                     shapes=shapes),
                                 "Formen werden erzeugt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Zuweisen fehlgeschlagen:\n{e}")
            return
        if not changed:
            if not uses or drop:
                self.statusBar().showMessage("Für die ausgewählten Objekte ist nichts zugewiesen", 5000)
            return
        if desc is not None:
            cv.clear_obj_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        if drop:
            self.statusBar().showMessage(f"{len(idxs)} Objekt(e): " + " und ".join(
                used_names.get(u) or self._shape_target(u)[0] for u in uses) + " entfernt", 6000)
        elif uses:
            what = ", ".join(self._sel_use_text(u, used_names.get(u) or self._shape_target(u)[0], off) for u in uses)
            if recolor.CUT in uses:
                if desc is not None and img:
                    n = len(desc[1])
                    what += f" (Bildumriss, {n} Teil{'e' if n != 1 else ''})" + \
                        (" mit inneren Konturen" if holes else "")
                elif desc is not None:
                    what += " (Rechteck)" if len(cutshape.points(desc)) == 4 else \
                        f" (Vieleck, {len(cutshape.points(desc))} Punkte)"
                else:
                    what += " (mit inneren Konturen)" if holes else " (nur Außenkontur)"
                if off < 0.05 and bleed:
                    what += f", Überfüllung {self._mm(bleed)} mm" + self._bleed_note(si, pi)
                what += shrink
            self.statusBar().showMessage(f"{len(idxs)} Objekt(e): {what} – Kontrolle in der Ansicht "
                                         "„Lack / Weiß / Schnittkontur“ (Umrisse) oder in der Schnittvorschau", 10000)
        else:
            self.statusBar().showMessage(f"Zuweisung für {len(idxs)} Objekt(e) entfernt", 6000)

    def _shrink_note(self, si, pi, items, off, holes, rnd):
        """Kontur nach innen (negativer Abstand): Hinweis, wenn Teile beim Einschrumpfen entfallen oder zerfallen."""
        if off is None or off > -0.05:
            return ""
        try:
            from . import objsel
            g = objsel.shape(self.doc.sources[si].path, pi, items)
            if g is None or g.is_empty:
                return ""

            def n_parts(x):
                return 0 if x is None or x.is_empty else len(getattr(x, "geoms", [x]))
            a = n_parts(recolor.sel_cut_shape(g, 0.0, holes, rnd))
            b = n_parts(recolor.sel_cut_shape(g, off, holes, rnd))
        except Exception:
            return ""
        if b == 0:
            return " – ⚠ Kontur nach innen: alle Teile zu klein, es entsteht keine Schneidekontur"
        if b < a:
            return f" – ⚠ Kontur nach innen: {a - b} Teil(e) zu klein, entfallen"
        if b > a:
            return f" – ⚠ Kontur nach innen: dünne Stellen trennen, {b} statt {a} Teil(e)"
        return ""

    @staticmethod
    def _mm(v):
        return f"{float(v):.1f}".replace(".", ",")

    def _bleed_note(self, si, pi):
        n = self.doc.bleed_count(si, pi)
        if n is None:
            return ""
        if not n:
            return " – keine Objekte mit Kante auf der Schneidekontur gefunden"
        ni = self.doc.bleed_img_count(si, pi)
        msg = f" ({n} Objekt(e) verlängert" + (f", davon {ni} Bild(er)/Verläufe" if ni else "") + ")"
        if self.doc.bleed_outside(si, pi):
            from . import document as _docmod
            if _docmod.EXPAND_MEDIA:
                msg += (" – die Überfüllung ragt über die Seite: die Seite ist darum erweitert (Media-/BleedBox, das "
                        "Endformat bleibt; „Media“ zeigt den Beschnitt mit der Trim-Linie)")
            else:
                msg += (" – die Überfüllung ragt über die Seite und wird an der Seitenkante abgeschnitten (Erweitern ist in "
                        "den Einstellungen aus)")
        return msg

    def _no_cuts_left(self, si, pi, sel, skip, drop_file=()):
        """Bleibt nach einer Änderung (Zuweisungen `sel`, Ausnahmen `skip`, entfernte Konturlinien der Datei `drop_file`)
        keine Schneidekontur mehr auf der Seite?"""
        from . import objsel
        if any(k[0] == si and k[1] == pi and k[2] == recolor.CUT and v for k, v in sel.items()):
            return False
        try:
            if self.doc.color_cuts(si, pi, skip=skip):
                return False
        except Exception:
            return False
        try:
            po = objsel.page_objects(self.doc.sources[si].path, pi)
        except Exception:
            return False
        drop = {i for i in drop_file if not isinstance(i, tuple)}     # nur ganz gelöschte Konturlinien
        return not any(o.visible and objsel.is_cut_obj(o) and o.idx not in drop for o in po.objs)

    def _bleed_after_removal(self, si, pi, sel, skip=None, drop_file=()):
        """Überfüllung nach dem Entfernen von Konturen: (page_bleed, page_bleed_mode) – ohne die Seite, wenn dort keine
        Kontur mehr bleibt, sonst (None, None) = unverändert."""
        skip = self.doc.rule_skip if skip is None else skip
        if self.doc.page_edge.get((si, pi)):
            return None, None              # 258: Seitenrand-Überfüllung bleibt auch ohne Kontur
        if (si, pi) in self.doc.page_bleed and self._no_cuts_left(si, pi, sel, skip, drop_file):
            nb, nm = dict(self.doc.page_bleed), dict(self.doc.page_bleed_mode)
            nb.pop((si, pi), None)
            nm.pop((si, pi), None)
            return nb, nm
        return None, None

    def _cut_targets(self, it, po, idxs):
        """Schneidekonturen, die die Objektauswahl betrifft: sel = Schlüssel der Objektauswahl-Zuweisungen,
        color = [(Regel-Schlüssel, (Name, Lab), Fläche)] aus Farbregeln, file = Schneidekontur-Linien der Datei."""
        from . import objsel
        si, pi = it.ref.src, it.ref.index
        out = {"sel": [], "color": [], "file": []}
        idset = set(idxs)
        for k, v in self.doc.sel_rules.items():
            if k[0] == si and k[1] == pi and k[2] == recolor.CUT and v & idset:
                out["sel"].append(k)
        bases = {objsel.base_index(i) for i in idxs}
        convk = self.doc.conv_keys(si)
        out["file"] = sorted(b for b in bases if objsel.is_cut_obj(po.objs[b])
                             and not any(recolor.scol_matches(po.objs[b].scol, k) for k in convk))
        if any(u == recolor.CUT for (_k, u) in self.doc.rules) or recolor.conv_rules(self.doc.rules):
            try:
                cuts = self.doc.color_cuts(si, pi)
            except Exception:
                cuts = []
            geoms = [g for g in (objsel.item_geom(po, i) for i in idxs) if g is not None]
            for dk, tgt, g in cuts:
                try:
                    zone = g.buffer(0.6)
                    if any(x.within(zone) and x.intersects(g) for x in geoms):
                        out["color"].append((dk, tgt, g))
                except Exception:
                    continue
        return out

    # ---- Schneidekontur je Kontur bearbeiten (seit 1.8.40, Punkt 92) ----------------------------------------
    def _expand_groups(self, si, pi, units):
        """Gruppen verschmolzener Konturen mit eigenen Werten (Punkt 99) in ihre einzelnen Konturen auflösen."""
        if not any(u.get("keys") for u in units):
            return list(units)
        try:
            mem = [u for u in self.doc.cut_units(si, pi, members=True) if u.get("member")]
        except Exception:
            return list(units)
        out, seen = [], set()
        for u in units:
            if u.get("keys"):
                for m in mem:
                    if m.get("group") == u.get("group") and m["id"] not in seen:
                        seen.add(m["id"])
                        out.append(m)
            elif u.get("id") not in seen:
                seen.add(u.get("id"))
                out.append(u)
        return out

    def _unit_vals(self, si, pi, u):
        """Einstellungen einer Schneidekontur (cut_units-Eintrag): dict(off, holes, rnd, bleed (mm), mode, own)."""
        pb = self.doc.page_bleed.get((si, pi))
        pm = self.doc.page_bleed_mode.get((si, pi), "edges")
        d = {"off": 0.0, "holes": True, "rnd": True, "bleed": float(pb or 0.0), "mode": pm, "own": None}
        if u["kind"] == "sel":
            k = u["key"]
            d["off"] = float(k[5] or 0.0)
            d["holes"] = bool(k[6]) if len(k) > 6 else False
            d["rnd"] = bool(k[7]) if len(k) > 7 else True
            ob = recolor.cut_bleed_of(k)
            if ob is not None:
                d["own"] = tuple(ob)
                d["bleed"], d["mode"] = float(ob[0] or 0.0), ob[1]
        return d

    def _units_text(self, it, units):
        """Werte der markierten Kontur(en) für Statuszeile und Menükopf, z. B. „ – 2 mm, rund, Überfüllung 3 mm“."""
        try:
            vs = [self._unit_vals(it.ref.src, it.ref.index, u)
                  for u in self._expand_groups(it.ref.src, it.ref.index, units)]
        except Exception:
            return ""
        if not vs:
            return ""

        def one(v):
            if abs(v["off"]) >= 0.05:
                return f"{self._mm(v['off'])} mm, " + ("rund" if v["rnd"] else "spitz")
            return "auf der Kante, " + (f"Überfüllung {self._mm(v['bleed'])} mm" if v["bleed"] > 0 else
                                        "ohne Überfüllung") + ("" if v["own"] is not None or not v["bleed"] else
                                                               " (Seite)")
        texts = {one(v) for v in vs}
        return " – " + (texts.pop() if len(texts) == 1 else "verschiedene Werte")

    def _edit_cut_sel(self, cv, it, idxs, tg):
        """„Schneidekontur bearbeiten“ aus der Objektauswahl: nur die Konturen der markierten Objekte."""
        from . import objsel
        si, pi = it.ref.src, it.ref.index
        ids = set(idxs) | {objsel.base_index(i) for i in idxs}
        try:
            units = [u for u in self.doc.cut_units(si, pi)
                     if (u["kind"] in ("sel", "color") and (set(u.get("objs") or ()) & ids))
                     or (u["kind"] == "file" and u["key"] in set(tg["file"]))]
        except Exception:
            units = []
        if not units:
            return self._edit_cut(cv, tg)
        self._edit_cut_units(cv, it, units)

    def _edit_cut_units(self, cv, it, units):
        """Markierte Schneidekonturen bearbeiten – jede Kontur für sich (Punkt 92): Konturen einer Zuweisung bzw.
        Farbregel, die nicht markiert sind, behalten ihre Werte; markierte werden dafür herausgelöst. Konturlinien der
        Datei werden in PrimeView-Schneidekonturen umgewandelt. Felder mit verschiedenen Werten bleiben je Kontur
        erhalten, wenn sie im Dialog nicht geändert werden. Ein Rückgängig-Schritt."""
        from . import cutshape, objsel
        from .document import _uid
        if not self.doc or not units or self.doc.find(it.ref.uid) < 0:
            return
        ref = it.ref
        si, pi = ref.src, ref.index
        units = self._expand_groups(si, pi, units)        # Gruppe: jede Kontur behält nicht geänderte Werte
        vals = [self._unit_vals(si, pi, u) for u in units]
        fields = ("off", "holes", "rnd", "bleed", "mode")
        first = dict(vals[0])
        mixed = [f for f in fields if any(v[f] != first[f] for v in vals[1:])]
        labels = {"off": "Abstand", "holes": "innere Konturen", "rnd": "Ecken abrunden", "bleed": "Überfüllung",
                  "mode": "Bildverfahren"}
        nsel = sum(1 for u in units if u["kind"] == "sel")
        ncol = sum(1 for u in units if u["kind"] == "color")
        nfile = sum(1 for u in units if u["kind"] == "file")
        parts = [f"{len(units)} Schneidekontur(en) – nur diese werden geändert, alle anderen behalten ihre Werte"]
        if ncol:
            parts.append(f"{ncol} aus „Farben ersetzen“ (wird auf dieser Seite zur eigenen Zuweisung)")
        if nfile:
            parts.append(f"{nfile} Linie(n) der Datei (werden in PrimeView-Schneidekonturen umgewandelt)")
        if mixed:
            parts.append("verschiedene Werte bei: " + ", ".join(labels[f] for f in mixed)
                         + " – unverändert lassen = jede Kontur behält ihren Wert")
        sel_units = [u for u in units if u["kind"] == "sel"]
        arts = {("flex" if recolor.is_flex_name(u["key"][3]) else "kiss") for u in sel_units}
        art0 = arts.pop() if len(arts) == 1 else "kiss"
        lines_only = bool(sel_units) and len(sel_units) == len(units) and all(u.get("open") for u in sel_units)
        if lines_only:
            parts = [f"{len(units)} offene Flex-cut-Linie(n) – ohne Abstand, Ecken und Überfüllung"]
        res = self._cut_dialog(off=first["off"], holes=first["holes"], bleed=first["bleed"], holes_on=True,
                               edit=True, note=". ".join(parts) + ".", rnd=first["rnd"], bmode=first["mode"],
                               art=art0, art_on=bool(sel_units) and len(sel_units) == len(units),
                               open_line=lines_only)
        if res is None:
            return
        art_new = (getattr(self, "_cut_extra", {}) or {}).get("art", art0)
        self._cut_art = "kiss"
        n_arts = len({("flex" if recolor.is_flex_name(u["key"][3]) else "kiss") for u in sel_units})
        art_change = bool(sel_units) and (art_new != art0 or (n_arts > 1 and art_new == "flex"))
        art_tgt = self._shape_target(recolor.CUT, art_new) if art_change else None
        got = dict(zip(("off", "holes", "bleed", "rnd", "mode"), res))     # Rückgabe von _cut_dialog
        changed_f = {f for f in fields if f not in mixed or got[f] != first[f]}
        if lines_only:
            changed_f = set()

        def new_vals(v):
            n = {f: (got[f] if f in changed_f else v[f]) for f in fields}
            own = v["own"]
            if "bleed" in changed_f or "mode" in changed_f:
                own = (float(n["bleed"]), n["mode"])
            return n, own

        def mkkey(name, lab, n, own, token=None):
            k = (si, pi, recolor.CUT, name, tuple(lab) if lab is not None else None, round(float(n["off"]), 1),
                 bool(n["holes"]), bool(n["rnd"]) if abs(n["off"]) >= 0.05 else True)
            return recolor.with_cut_bleed(k + (token,), own)

        def polys(g):
            return [p for p in getattr(g, "geoms", [g]) if p is not None and p.geom_type == "Polygon" and not p.is_empty]

        new_sel = dict(self.doc.sel_rules)
        new_shapes = dict(self.doc.sel_shape)
        new_skip = dict(self.doc.rule_skip)
        try:
            all_units = self.doc.cut_units(si, pi)
        except Exception:
            all_units = []
        # 1) Zuweisungen der Objektauswahl
        by_key = {}
        for u, v in zip(units, vals):
            if u["kind"] == "sel":
                by_key.setdefault(u["key"], []).append((u, v))
        for key, lst in by_key.items():
            objs = new_sel.get(key)
            if not objs:
                continue
            n, own = new_vals(lst[0][1])
            mine = [u for u in all_units if u["kind"] == "sel" and u["key"] == key]
            token = key[8] if len(key) > 8 else None
            if lst[0][0].get("open"):                    # offene Linie: bleibt ohne Abstand
                n = dict(n, off=0.0, holes=False, rnd=True)
                own = None
            k2 = mkkey(art_tgt[0] if art_tgt else key[3], art_tgt[1] if art_tgt else key[4], n, own, token)
            if recolor.cut_combo_of(key):
                k2 = recolor.with_cut_combo(k2, True)
            if recolor.cut_group_of(key) is not None:     # bleibt in ihrer Gruppe (Punkt 99)
                k2 = recolor.with_cut_group(k2, recolor.cut_group_of(key))
            if len(lst) >= len(mine):                     # alle Konturen der Zuweisung markiert
                if k2 == key:
                    continue
                v0 = new_sel.pop(key)
                d = new_shapes.pop(key, None)
                if d is not None and k2 in new_sel:
                    k2 = k2[:8] + (next(_uid),) + k2[9:]
                new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | v0)
                if d is not None:
                    new_shapes[k2] = d
                continue
            areas = [u["area"] for u, _v in lst if u.get("area") is not None]
            if key in new_shapes:                         # Form-Kontur: Teilflächen der Form aufteilen
                base = polys(cutshape.geom(new_shapes[key]))
                pick = [p for p in base if any(p.intersects(a) for a in areas)]
                rest = [p for p in base if p not in pick]
                if not pick:
                    continue
                if not rest:
                    d = new_shapes.pop(key)
                    v0 = new_sel.pop(key)
                    k2 = k2[:8] + (next(_uid),) + k2[9:]
                    new_sel[k2], new_shapes[k2] = v0, d
                    continue
                from shapely.ops import unary_union
                dp, dr = cutshape.to_desc(unary_union(pick)), cutshape.to_desc(unary_union(rest))
                if dp is None or dr is None:
                    continue
                po = objsel.page_objects(self.doc.sources[si].path, pi)
                zone = unary_union(pick).buffer(0.6)
                op = frozenset(i for i in objs if i != -1 and objsel.item_geom(po, i) is not None
                               and objsel.item_geom(po, i).intersects(zone))
                new_shapes[key] = dr
                new_sel[key] = (objs - op) or cutshape.SHAPE_ONLY
                k2 = k2[:8] + (next(_uid),) + k2[9:]
                new_sel[k2] = op or cutshape.SHAPE_ONLY
                new_shapes[k2] = dp
            else:                                         # Objektkontur: Objekte der markierten Konturen herauslösen
                op = frozenset().union(*[u["objs"] for u, _v in lst])
                rest = objs - op
                if rest:
                    new_sel[key] = rest
                else:
                    new_sel.pop(key, None)
                new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | op)
        # 2) Konturen aus Farbregeln: Regel auf dieser Seite ausnehmen, jede Kontur als eigene Zuweisung
        col = [(u, v) for u, v in zip(units, vals) if u["kind"] == "color"]
        notes = []
        if col:
            from shapely.ops import unary_union
            po = objsel.page_objects(self.doc.sources[si].path, pi)
            chosen_areas = {}
            for u, v in col:
                chosen_areas.setdefault(u["key"], []).append((u["area"], v))
            for dk, picked in chosen_areas.items():
                new_skip[(si, pi)] = frozenset(new_skip.get((si, pi), frozenset()) | dk)
                conv = self.doc.is_conv_key(dk)
                for u in all_units:
                    if u["kind"] != "color" or u["key"] != dk:
                        continue
                    hit = next((v for a, v in picked if a is u["area"] or a.equals(u["area"])), None)
                    dflt = {"off": 0.0, "holes": True, "rnd": True, "bleed": 0.0, "mode": "edges", "own": None}
                    n, own = new_vals(hit) if hit is not None else (dflt, None)
                    name, lab = u["tgt"]
                    if conv:                              # umgewandelte Linien: Kontur bleibt in ihrer Form
                        d = cutshape.to_desc(u["area"])
                        if d is None:
                            continue
                        k2 = mkkey(name, lab, n, own, next(_uid))
                        new_sel[k2] = u["objs"] or cutshape.SHAPE_ONLY
                        new_shapes[k2] = d
                    else:
                        if not u["objs"]:
                            notes.append("keine Objekte zu einer Kontur gefunden")
                            continue
                        k2 = mkkey(name, lab, n, own)
                        new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | u["objs"])
        self._pages_before = list(self.doc.pages)
        n_undo = len(self.doc._undo)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, skip=new_skip, progress=prog,
                                                                     shapes=new_shapes),
                                 "Konturen werden erzeugt …")
            nconv = nopen = 0
            files = [u for u in units if u["kind"] == "file"]
            if files:
                # 3) Linien der Datei umwandeln (Form-Konturen), danach die gewählten Werte setzen
                from . import spotlib

                def lab_of(nm):
                    hit = spotlib.lookup(nm, spots.libs())
                    return tuple(round(float(x), 2) for x in hit[0]) if hit else None
                cur = self.doc.pages[self.doc.find(ref.uid)]
                before = {k[2:] for k in self.doc.sel_rules}
                items = [u.get("item", u["key"]) for u in files]
                nconv, nopen = self._busy(lambda prog: self.doc.convert_file_cuts(cur, items, lab_of, prog),
                                          "Konturen werden umgewandelt …")
                if nconv:
                    cur = self.doc.pages[self.doc.find(ref.uid)]
                    fv = {"off": 0.0, "holes": True, "rnd": True, "bleed": 0.0, "mode": "edges", "own": None}
                    for u, v in zip(units, vals):
                        if u["kind"] == "file":
                            fv = v
                            break
                    n, own = new_vals(fv)
                    sel2, shp2 = dict(self.doc.sel_rules), dict(self.doc.sel_shape)
                    for k in list(sel2):
                        if k[2:] in before or k[0] != cur.src or k[1] != cur.index or k[2] != recolor.CUT:
                            continue
                        v0 = sel2.pop(k)
                        d = shp2.pop(k, None)
                        k2 = (k[0], k[1], recolor.CUT, k[3], k[4], round(float(n["off"]), 1), bool(n["holes"]),
                              bool(n["rnd"]) if abs(n["off"]) >= 0.05 else True,
                              k[8] if len(k) > 8 else None)
                        k2 = recolor.with_cut_bleed(k2, own)
                        sel2[k2] = v0
                        if d is not None:
                            shp2[k2] = d
                    self._busy(lambda prog: self.doc.set_cut_edits(sel=sel2, shapes=shp2, progress=prog),
                               "Konturen werden erzeugt …")
                changed = changed or bool(nconv)
            self.doc.squash_undo(n_undo)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekontur bearbeiten fehlgeschlagen:\n{e}")
            return
        if not changed:
            self.statusBar().showMessage("Nichts geändert", 5000)
            return
        cv.clear_obj_selection()
        cv.clear_cut_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        n0, own0 = new_vals(vals[0])
        msg = f"{len(units)} Schneidekontur(en) geändert: "
        if "off" in changed_f:
            msg += f"Abstand {self._mm(n0['off'])} mm"
        else:
            msg += "Abstand je Kontur unverändert"
        if "bleed" in changed_f or "mode" in changed_f:
            msg += (f", Überfüllung {self._mm(n0['bleed'])} mm" if n0["bleed"] > 0 else ", ohne Überfüllung")
            cur = self.doc.pages[self.doc.find(ref.uid)]
            if n0["bleed"] > 0 and n0["off"] < 0.05:
                msg += self._bleed_note(cur.src, cur.index)
        msg += " – die übrigen Konturen behalten ihre Werte"
        if nfile:
            msg += f" · {nconv} Linie(n) der Datei umgewandelt" if nconv else ""
            if nopen:
                msg += f" · {nopen} offene Linie(n) unverändert (nicht umwandelbar)"
        if notes:
            msg += " · " + "; ".join(sorted(set(notes)))
        self.statusBar().showMessage(msg + " (Strg+Z)", 12000)

    def _unit_art(self, u, it=None):
        """259: Art einer Schneidekontur-Einheit – "flex" (Spotfarbe Thru-cut o. ä.) oder "kiss"."""
        if u.get("kind") == "sel":
            nm = u["key"][3]
        elif u.get("kind") == "color":
            nm = (u.get("tgt") or ("",))[0]
        elif it is not None:
            nm = self._unit_spot(it.ref.src, it.ref.index, u)
        else:
            nm = ""
        return "flex" if recolor.is_flex_name(nm) else "kiss"

    # ---- Schneidekonturen kombinieren / trennen (seit 1.8.41, Punkt 95) --------------------------------------
    def _combine_cuts(self, cv):
        """Markierte Schneidekonturen zu EINER Kontur kombinieren: überlappende verschmelzen, in PrimeView danach eine
        Einheit (ein Klick markiert alle, Bearbeiten/Entfernen wirken auf alle, Strg+K trennt). Gemeinsame Werte von der
        zuerst markierten Kontur; weichen die Werte ab, erscheint der Bearbeiten-Dialog. Linien der Datei werden vorher
        umgewandelt, Konturen aus Farbregeln auf dieser Seite herausgelöst. Ein Rückgängig-Schritt."""
        from . import cutshape, objsel
        from .document import _uid
        from shapely.ops import unary_union
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        if len(units) < 2:
            self.statusBar().showMessage("Zum Kombinieren mindestens zwei Schneidekonturen markieren "
                                         "(Umschalt+Klick oder Rahmen)", 6000)
            return
        ref = it.ref
        si, pi = ref.src, ref.index
        units = self._expand_groups(si, pi, units)
        if any(u.get("open") for u in units):         # 259: offene Flex-cut-Linien lassen sich nicht kombinieren
            self.statusBar().showMessage("Offene Flex-cut-Linien lassen sich nicht kombinieren", 6000)
            return
        if len({self._unit_art(u, it) for u in units}) > 1:
            self.statusBar().showMessage("Kombinieren nur innerhalb einer Art – Kiss-cut und Flex-cut bleiben getrennt",
                                         6000)
            return
        vals = [self._unit_vals(si, pi, u) for u in units]
        fields = ("off", "holes", "rnd", "bleed", "mode")
        first = dict(vals[0])
        target = vals[0]
        if any(v[f] != first[f] for v in vals[1:] for f in fields):
            labels = {"off": "Abstand", "holes": "innere Konturen", "rnd": "Ecken abrunden", "bleed": "Überfüllung",
                      "mode": "Bildverfahren"}
            mixed = [f for f in fields if any(v[f] != first[f] for v in vals[1:])]
            # Punkt 99 (a): gemeinsame Werte setzen oder jede Kontur mit ihren Werten nur verschmelzen
            mb = QMessageBox(self)
            mb.setWindowTitle("Schneidekonturen kombinieren")
            mb.setIcon(QMessageBox.Question)
            mb.setText(f"Die {len(units)} Schneidekonturen haben verschiedene Werte ("
                       + ", ".join(labels[f] for f in mixed) + ").")
            mb.setInformativeText("„Werte behalten“: jede Kontur wird mit ihren eigenen Werten gebildet, danach "
                                  "werden überlappende zu einer Außenlinie verschmolzen (nicht überlappende bleiben "
                                  "getrennt, gelten aber als eine Einheit). Die Überfüllung bleibt je Kontur.")
            b_common = mb.addButton("Gemeinsame Werte setzen …", QMessageBox.AcceptRole)
            b_keep = mb.addButton("Werte behalten und nur verschmelzen", QMessageBox.AcceptRole)
            mb.addButton("Abbrechen", QMessageBox.RejectRole)
            mb.setDefaultButton(b_keep)
            mb.exec()
            if mb.clickedButton() is b_keep:
                self._group_cuts(cv, it, units)
                return
            if mb.clickedButton() is not b_common:
                return
            res = self._cut_dialog(off=first["off"], holes=first["holes"], bleed=first["bleed"], holes_on=True,
                                   edit=True, rnd=first["rnd"], bmode=first["mode"],
                                   note=f"{len(units)} Schneidekonturen kombinieren – die Werte weichen ab ("
                                        + ", ".join(labels[f] for f in mixed) + "). Gemeinsame Werte für die "
                                        "kombinierte Kontur:")
            if res is None:
                return
            got = dict(zip(("off", "holes", "bleed", "rnd", "mode"), res))
            target = dict(got, own=(float(got["bleed"]), got["mode"]))
        own = target.get("own")
        if own is None and target["off"] < 0.05:
            own = (float(target["bleed"]), target["mode"])
        # Spotfarbe der ersten Kontur
        u0 = units[0]
        if u0["kind"] == "sel":
            name, lab = u0["key"][3], u0["key"][4]
        elif u0["kind"] == "color":
            name, lab = u0["tgt"]
        else:
            name, lab = self._shape_target(recolor.CUT)
        self._pages_before = list(self.doc.pages)
        n_undo = len(self.doc._undo)
        try:
            files = [u for u in units if u["kind"] == "file"]
            if files:                                     # Linien der Datei zuerst umwandeln
                from . import spotlib

                def lab_of(nm):
                    hit = spotlib.lookup(nm, spots.libs())
                    return tuple(round(float(x), 2) for x in hit[0]) if hit else None
                before = {k[2:] for k in self.doc.sel_rules}
                old = [u for u in units if u["kind"] != "file"]
                items = [u.get("item", u["key"]) for u in files]
                self._busy(lambda prog: self.doc.convert_file_cuts(ref, items, lab_of, prog),
                           "Konturen werden umgewandelt …")
                cur = self.doc.pages[self.doc.find(ref.uid)]
                si, pi = cur.src, cur.index
                newu = self.doc.cut_units(si, pi)
                units = [u for u in newu if u["kind"] == "sel" and u["key"][2:] not in before]
                for o in old:                             # übrige markierte Konturen auf der neuen Seite wiederfinden
                    for u in newu:
                        try:
                            if u["kind"] == o["kind"] and u["area"].symmetric_difference(o["area"]).area \
                                    <= 0.01 * max(o["area"].area, 1e-6):
                                units.append(u)
                                break
                        except Exception:
                            continue
            all_units = self.doc.cut_units(si, pi)
            new_sel = dict(self.doc.sel_rules)
            new_shapes = dict(self.doc.sel_shape)
            new_skip = dict(self.doc.rule_skip)
            path = self.doc.sources[si].path
            p_objs, p_geom = set(), []
            p_shape_objs = set()              # Objekte, deren Form die Kontur bestimmt (Objektkonturen)

            def polys(g):
                return [q for q in getattr(g, "geoms", [g]) if q is not None and q.geom_type == "Polygon"
                        and not q.is_empty]
            by_key = {}
            for u in units:
                if u["kind"] == "sel":
                    by_key.setdefault(u["key"], []).append(u)
            for key, lst in by_key.items():
                objs = new_sel.get(key)
                if not objs:
                    continue
                mine = [u for u in all_units if u["kind"] == "sel" and u["key"] == key]
                if key in new_shapes:
                    base = polys(cutshape.geom(new_shapes[key]))
                    if len(lst) >= len(mine):
                        pick, rest = base, []
                    else:
                        areas = [u["area"] for u in lst]
                        pick = [q for q in base if any(q.intersects(a) for a in areas)]
                        rest = [q for q in base if q not in pick]
                    p_geom += pick
                    p_objs |= {i for i in objs if i != -1}
                    if rest:
                        new_shapes[key] = cutshape.to_desc(unary_union(rest))
                    else:
                        new_sel.pop(key, None)
                        new_shapes.pop(key, None)
                else:
                    op = objs if len(lst) >= len(mine) else frozenset().union(*[u["objs"] for u in lst])
                    p_objs |= set(op)
                    p_shape_objs |= set(op)
                    rest = objs - op
                    if rest:
                        new_sel[key] = rest
                    else:
                        new_sel.pop(key, None)
            col = [u for u in units if u["kind"] == "color"]
            for dk in {u["key"] for u in col}:
                new_skip[(si, pi)] = frozenset(new_skip.get((si, pi), frozenset()) | dk)
                conv = self.doc.is_conv_key(dk)
                picked = [u["area"] for u in col if u["key"] == dk]
                for u in all_units:
                    if u["kind"] != "color" or u["key"] != dk:
                        continue
                    chosen = any(a is u["area"] or a.equals(u["area"]) for a in picked)
                    nm, lb = u["tgt"]
                    if chosen:
                        if conv:
                            p_geom.append(u["area"])
                        else:
                            p_shape_objs |= set(u["objs"])
                        p_objs |= set(u["objs"])
                        continue
                    k2 = (si, pi, recolor.CUT, nm, tuple(lb) if lb is not None else None, 0.0, True, True)
                    if conv:
                        d = cutshape.to_desc(u["area"])
                        if d is not None:
                            k2 = k2 + (next(_uid),)
                            new_sel[k2] = u["objs"] or cutshape.SHAPE_ONLY
                            new_shapes[k2] = d
                    elif u["objs"]:
                        new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | u["objs"])
            key = (si, pi, recolor.CUT, name, tuple(lab) if lab is not None else None,
                   round(float(target["off"]), 1), bool(target["holes"]),
                   bool(target["rnd"]) if abs(target["off"]) >= 0.05 else True)
            if p_geom:                                    # Form-Kontur aus allen Teilen (überlappende verschmolzen)
                parts = list(p_geom)
                if p_shape_objs:                          # Konturen um Objekte: deren Form gehört dazu
                    g_o = objsel.shape(path, pi, list(p_shape_objs))
                    if g_o is not None and not g_o.is_empty:
                        parts.append(g_o)
                d = cutshape.to_desc(objsel.close_gaps(unary_union(parts)))
                if d is None:
                    raise ValueError("keine Fläche zum Kombinieren")
                key = key + (next(_uid),)
                key = recolor.with_cut_combo(recolor.with_cut_bleed(key, own), True)
                new_sel[key] = frozenset(p_objs) or cutshape.SHAPE_ONLY
                new_shapes[key] = d
            else:
                key = recolor.with_cut_combo(recolor.with_cut_bleed(key + (None,), own), True)
                new_sel[key] = frozenset(new_sel.get(key, frozenset()) | p_objs)
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, skip=new_skip, shapes=new_shapes,
                                                           progress=prog), "Konturen werden kombiniert …")
            self.doc.squash_undo(n_undo)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekonturen kombinieren fehlgeschlagen:\n{e}")
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        cv.clear_obj_selection()
        cur = self.doc.pages[self.doc.find(ref.uid)]
        it2 = cv._item_by_uid(cur.uid)
        if it2 is not None:                               # kombinierte Kontur markiert lassen
            ids = [u["id"] for u in self.doc.cut_units(cur.src, cur.index) if u["kind"] == "sel" and u["key"] == key]
            if ids:
                cv.set_cut_selection(it2, ids)
        self.statusBar().showMessage(f"{len(units)} Schneidekonturen kombiniert (überlappende verschmolzen) – "
                                     "Strg+K trennt sie wieder (Strg+Z)", 10000)

    def _unit_spot(self, si, pi, u):
        """Spotfarbe einer Schneidekontur (cut_units-Eintrag)."""
        from . import objsel
        if u["kind"] == "sel":
            return u["key"][3]
        if u["kind"] == "color":
            return u["tgt"][0]
        try:
            o = objsel.page_objects(self.doc.sources[si].path, pi).objs[u["key"]]
            return (objsel._spot_names(o.scol[0]) or [recolor.cut_default()])[0]
        except Exception:
            return recolor.cut_default()

    def _group_cuts(self, cv, it, units):
        """Punkt 99 (seit 1.9.0): markierte Schneidekonturen mit ihren eigenen Werten verschmelzen – jede Kontur wird
        mit Abstand, Ecken, inneren Konturen und Form gebildet, danach vereinigt (eine Außenlinie, kein doppelter
        Schnitt); nicht überlappende bleiben getrennte Linien, gelten in PrimeView aber als eine Einheit. Überfüllung je
        Kontur. Nur gleiche Spotfarbe. Linien der Datei werden vorher umgewandelt, Konturen aus Farbregeln auf dieser
        Seite herausgelöst. Ein Rückgängig-Schritt."""
        from . import cutshape, objsel, spotlib
        from .document import _uid
        from shapely.ops import unary_union
        ref = it.ref
        si, pi = ref.src, ref.index
        names = {spotlib.norm(self._unit_spot(si, pi, u)) for u in units}
        if len(names) > 1:
            self.statusBar().showMessage("Werte behalten und verschmelzen geht nur bei Schneidekonturen derselben "
                                         "Spotfarbe (z. B. nicht CutPath mit CutContour)", 10000)
            return
        self._pages_before = list(self.doc.pages)
        n_undo = len(self.doc._undo)
        gid = next(_uid)

        def tag(k):
            return recolor.with_cut_group(k, gid)

        def polys(g):
            return [q for q in getattr(g, "geoms", [g]) if q is not None and q.geom_type == "Polygon" and not q.is_empty]
        try:
            files = [u for u in units if u["kind"] == "file"]
            if files:                                     # Linien der Datei zuerst umwandeln
                def lab_of(nm):
                    hit = spotlib.lookup(nm, spots.libs())
                    return tuple(round(float(x), 2) for x in hit[0]) if hit else None
                before = set(self.doc.sel_rules)
                old = [u for u in units if u["kind"] != "file"]
                items = [u.get("item", u["key"]) for u in files]
                self._busy(lambda prog: self.doc.convert_file_cuts(ref, items, lab_of, prog),
                           "Konturen werden umgewandelt …")
                cur = self.doc.pages[self.doc.find(ref.uid)]
                si, pi = cur.src, cur.index
                newu = self.doc.cut_units(si, pi, members=True)
                units = [u for u in newu if u["kind"] == "sel" and not u.get("keys")
                         and u["key"] not in before and u["key"][2:] not in {k[2:] for k in before}]
                for o in old:                             # übrige markierte Konturen auf der neuen Seite wiederfinden
                    for u in newu:
                        try:
                            if u["kind"] == o["kind"] and bool(u.get("member")) == bool(o.get("member")) \
                                    and not u.get("keys") and u["area"].symmetric_difference(o["area"]).area \
                                    <= 0.01 * max(o["area"].area, 1e-6):
                                units.append(u)
                                break
                        except Exception:
                            continue
            all_units = self.doc.cut_units(si, pi)
            new_sel = dict(self.doc.sel_rules)
            new_shapes = dict(self.doc.sel_shape)
            new_skip = dict(self.doc.rule_skip)
            by_key = {}
            for u in units:
                if u["kind"] == "sel":
                    by_key.setdefault(u["key"], []).append(u)
            for key, lst in by_key.items():
                objs = new_sel.get(key)
                if not objs:
                    continue
                mine = [u for u in all_units if u["kind"] == "sel" and u["key"] == key and not u.get("keys")]
                whole = any(u.get("member") for u in lst) or len(lst) >= len(mine)
                if whole:                                 # ganze Zuweisung in die Gruppe
                    v0 = new_sel.pop(key)
                    d = new_shapes.pop(key, None)
                    k2 = tag(key)
                    if d is None:                         # Objektkontur (ohne Kennung): gleiche Werte = gleicher Schlüssel
                        new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | v0)
                        continue
                    if k2 in new_sel:
                        k2 = tag(tuple(key[:8]) + (next(_uid),) + tuple(key[9:]))
                    new_sel[k2] = v0
                    new_shapes[k2] = d
                    continue
                base_key = tuple(key[:8]) + (next(_uid) if key in new_shapes else None,) + tuple(key[9:])
                if key in new_shapes:                     # Teilflächen einer Form-Kontur herauslösen
                    base = polys(cutshape.geom(new_shapes[key]))
                    areas = [u["area"] for u in lst]
                    pick = [q for q in base if any(q.intersects(a) for a in areas)]
                    rest = [q for q in base if q not in pick]
                    if not pick:
                        continue
                    dp = cutshape.to_desc(unary_union(pick))
                    if dp is None:
                        continue
                    if rest:
                        new_shapes[key] = cutshape.to_desc(unary_union(rest))
                    else:
                        new_sel.pop(key, None)
                        new_shapes.pop(key, None)
                    new_sel[tag(base_key)] = objs
                    new_shapes[tag(base_key)] = dp
                else:                                     # Objekte der markierten Konturen herauslösen
                    op = frozenset().union(*[u["objs"] for u in lst])
                    rest = objs - op
                    if rest:
                        new_sel[key] = rest
                    else:
                        new_sel.pop(key, None)
                    new_sel[tag(base_key)] = frozenset(new_sel.get(tag(base_key), frozenset()) | op)
            col = [u for u in units if u["kind"] == "color"]
            for dk in {u["key"] for u in col}:
                new_skip[(si, pi)] = frozenset(new_skip.get((si, pi), frozenset()) | dk)
                conv = self.doc.is_conv_key(dk)
                picked = [u["area"] for u in col if u["key"] == dk]
                for u in all_units:
                    if u["kind"] != "color" or u["key"] != dk:
                        continue
                    chosen = any(a is u["area"] or a.equals(u["area"]) for a in picked)
                    nm, lb = u["tgt"]
                    k2 = (si, pi, recolor.CUT, nm, tuple(lb) if lb is not None else None, 0.0, True, True,
                          next(_uid) if conv else None)
                    if chosen:
                        k2 = tag(k2)
                    if conv:
                        d = cutshape.to_desc(u["area"])
                        if d is not None:
                            new_sel[k2] = u["objs"] or cutshape.SHAPE_ONLY
                            new_shapes[k2] = d
                    elif u["objs"]:
                        new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | u["objs"])
            n_in = sum(1 for k in new_sel if recolor.cut_group_of(k) == gid)
            if n_in < 2:
                raise ValueError("weniger als zwei Konturen")
            self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, skip=new_skip, shapes=new_shapes,
                                                           progress=prog), "Konturen werden verschmolzen …")
            self.doc.squash_undo(n_undo)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekonturen verschmelzen fehlgeschlagen:\n{e}")
            return
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        cv.clear_obj_selection()
        cur = self.doc.pages[self.doc.find(ref.uid)]
        it2 = cv._item_by_uid(cur.uid)
        if it2 is not None:                               # Gruppe markiert lassen
            ids = [u["id"] for u in self.doc.cut_units(cur.src, cur.index) if u.get("group") == gid]
            if ids:
                cv.set_cut_selection(it2, ids)
        self.statusBar().showMessage(f"{n_in} Schneidekonturen mit ihren eigenen Werten verschmolzen – Strg+K trennt sie "
                                     "wieder (Strg+Z)", 12000)

    def _uncombine_cuts(self, cv):
        """Kombinierte Schneidekontur(en) wieder in einzelne Konturen mit denselben Werten trennen (Strg+K).
        Beim Kombinieren verschmolzene Konturen bleiben eine Kontur."""
        sel = cv.cut_selection()
        if sel is None or not self.doc:
            return
        it, units = sel
        keys = set()
        for u in units:
            if u.get("keys"):                      # Gruppe mit eigenen Werten (Punkt 99): alle Konturen trennen
                keys |= set(u["keys"])
            elif u.get("combo") or u.get("member"):    # einzelne Kontur der Gruppe: nur sie lösen
                keys.add(u["key"])
        if not keys:
            self._split_cut_rings(cv, it, units)
            return
        new_sel = dict(self.doc.sel_rules)
        new_shapes = dict(self.doc.sel_shape)
        for k in keys:
            v = new_sel.pop(k, None)
            d = new_shapes.pop(k, None)
            if not v:
                continue
            k2 = recolor.with_cut_combo(k, False)
            new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | v) if d is None else v
            if d is not None:
                new_shapes[k2] = d
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                                 "Kombination wird aufgehoben …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Kombination aufheben fehlgeschlagen:\n{e}")
            return
        if not changed:
            return
        cv.clear_cut_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        n = sum(1 for u in self.doc.cut_units(it.ref.src, it.ref.index)
                if u["kind"] == "sel" and recolor.with_cut_combo(u["key"], False) in
                {recolor.with_cut_combo(k, False) for k in keys})
        self.statusBar().showMessage(f"Kombination aufgehoben – {n} einzelne Schneidekontur(en) (Strg+Z)", 8000)

    def _split_cut_rings(self, cv, it, units):
        """Kontur mit Löchern auflösen (Strg+K, Punkt 125): Außenkontur und jedes Loch einzeln markierbar – danach lässt
        sich ein Loch mit Entf vom Schneiden ausnehmen. Die Kontur wird dabei mit ihrer fertigen Form festgehalten."""
        ref = it.ref
        si, pi = ref.src, ref.index
        shapes = {}
        new_sel, new_skip, n = self.doc.cut_split_rings(si, pi, [u["id"] for u in units], shapes=shapes)
        if not n:
            self.statusBar().showMessage("Nichts aufzulösen – die markierte Kontur hat keine inneren Konturen (Löcher) "
                                         "oder ist schon aufgelöst; kombinierte Konturen trennt Strg+K wieder", 8000)
            return
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, skip=new_skip, shapes=shapes,
                                                                     progress=prog), "Kontur wird aufgelöst …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Kontur auflösen fehlgeschlagen:\n{e}")
            return
        if not changed:
            return
        cv.clear_cut_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        cur = self.doc.pages[self.doc.find(ref.uid)]
        holes = sum(1 for u in self.doc.cut_units(cur.src, cur.index) if u.get("hole"))
        self.statusBar().showMessage(f"{n} Kontur(en) aufgelöst – Außenkontur und {holes} Loch/Löcher einzeln markierbar: "
                                     "Loch markieren und Entf = wird nicht geschnitten; Außenkontur entfernen nimmt ihre "
                                     "Löcher mit (Strg+Z)", 15000)

    def _mark_small_cuts(self, cv, it):
        """Kleine Schneidekonturen markieren (Punkt 125c): alle Konturen der Seite, deren Breite und Höhe unter dem
        eingegebenen Maß liegen – danach Entf."""
        mm, ok = QInputDialog.getDouble(self, "Kleine Schneidekonturen markieren",
                                        "Konturen markieren, die in Breite und Höhe kleiner sind als (mm):",
                                        float(getattr(self.settings, "cut_small_mm", 3.0) or 3.0), 0.1, 1000.0, 1)
        if not ok:
            return
        self.settings.cut_small_mm = round(float(mm), 1)
        self.settings.save()
        lim = mm * 72.0 / 25.4
        mm_t = f"{mm:.1f}".replace(".", ",")
        units = cv._cut_units(it)
        ids = []
        for u in units:
            try:
                x0, y0, x1, y1 = u["line"].bounds
            except Exception:
                continue
            if x1 - x0 < lim and y1 - y0 < lim:
                ids.append(u["id"])
        if not ids:
            cv.clear_cut_selection()
            self.statusBar().showMessage(f"Keine Schneidekontur kleiner als {mm_t} mm – Löcher einer Kontur werden erst "
                                         "nach „Kontur auflösen“ (Strg+K) einzeln erfasst", 10000)
            return
        cv.set_cut_selection(it, ids)
        self.statusBar().showMessage(f"{len(ids)} Schneidekontur(en) kleiner als {mm_t} mm markiert – Entf nimmt sie vom "
                                     "Schneiden aus, Umschalt+Klick ändert die Auswahl. Löcher einer Kontur werden erst "
                                     "nach „Kontur auflösen“ (Strg+K) einzeln erfasst", 15000)

    def _edit_cut(self, cv, tg, remove=False, it=None):
        """Schneidekontur bearbeiten (Abstand, innere Konturen, Überfüllung) bzw. entfernen – für Zuweisungen der
        Objektauswahl, Konturen aus Farbregeln (werden auf den markierten Seiten in eine Zuweisung umgewandelt) und
        Schneidekontur-Linien der Datei (werden versetzt bzw. gelöscht)."""
        from . import objsel, cutshape
        from .document import _uid
        if not self.doc:
            return
        if it is None:
            sel = cv.obj_selection()
            if sel is None:
                return
            it = sel[0]
        if self.doc.find(it.ref.uid) < 0:
            return
        ref = it.ref
        si, pi = ref.src, ref.index
        off, holes, rnd = 0.0, None, None
        if tg["sel"]:
            k = tg["sel"][0]
            off, holes = float(k[5] or 0.0), bool(k[6]) if len(k) > 6 else False
            rnd = bool(k[7]) if len(k) > 7 else True
        elif tg["color"]:
            holes = True                       # Konturen aus Farbregeln schneiden auch Löcher
        bleed = self.doc.page_bleed.get((si, pi))
        bmode = self.doc.page_bleed_mode.get((si, pi), "edges")
        res = None
        if not remove:
            parts = []
            if tg["sel"]:
                parts.append("Zuweisung der Objektauswahl")
            if tg["color"]:
                n = len(self._selected_refs())
                parts.append("Kontur aus „Farben ersetzen“ – wird auf "
                             + (f"den {n} markierten Seiten" if n > 1 else "dieser Seite")
                             + " in eine Zuweisung der Objektauswahl umgewandelt (die Farbregel gilt dort nicht mehr)")
            if tg["file"]:
                parts.append(f"{len(tg['file'])} Schneidekontur-Linie(n) der Datei – Versetzen ersetzt die Linie")
            res = self._cut_dialog(off=off, holes=holes, bleed=bleed if bleed is not None else None,
                                   holes_on=bool(tg["sel"] or tg["color"]), edit=True,
                                   note="Betrifft: " + "; ".join(parts) + ".", rnd=rnd, bmode=bmode)
            if res is None:
                return
            off, holes, bleed, rnd, bmode = res
        new_sel = dict(self.doc.sel_rules)
        new_bleed = dict(self.doc.page_bleed)
        new_mode = dict(self.doc.page_bleed_mode)
        new_skip = dict(self.doc.rule_skip)
        new_shapes = dict(self.doc.sel_shape)
        for k in tg["sel"]:
            v = new_sel.pop(k, frozenset())
            d = new_shapes.pop(k, None)
            if not remove and v:
                k2 = tuple(k[:5]) + (off, holes, rnd) + tuple(k[8:])
                new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | v)
                if d is not None:
                    new_shapes[k2] = d
        notes = []
        if tg["color"]:
            refs = self._selected_refs()
            if ref.uid not in {r.uid for r in refs}:
                refs.append(ref)
            done = set()
            for r in refs:
                key = (r.src, r.index)
                if key in done:
                    continue
                done.add(key)
                for dk, tgt, g in (self.doc.color_cuts(r.src, r.index) if key != (si, pi) else tg["color"]):
                    if key != (si, pi) and not any(dk & d for d, _t, _g in tg["color"]):
                        continue
                    new_skip[key] = frozenset(new_skip.get(key, frozenset()) | dk)
                    if remove:
                        continue
                    po2 = objsel.page_objects(self.doc.sources[r.src].path, r.index)
                    zone = g.buffer(0.6)
                    ids = frozenset(o.idx for o in po2.objs
                                    if o.visible and o.geom is not None and not objsel.is_cut_obj(o)
                                    and o.geom.within(zone))
                    name, lab = tgt
                    k2 = (r.src, r.index, recolor.CUT, name, tuple(lab) if lab is not None else None, off, holes, rnd)
                    if self.doc.is_conv_key(dk):     # umgewandelte Linien: Kontur bleibt in ihrer Form (Form-Kontur)
                        d = cutshape.to_desc(g)
                        if d is None:
                            continue
                        k2 = k2 + (next(_uid),)
                        new_sel[k2] = ids or cutshape.SHAPE_ONLY
                        new_shapes[k2] = d
                    else:
                        if not ids:
                            notes.append(f"S. {self.doc.find(r.uid) + 1}: keine Objekte zur Kontur gefunden")
                            continue
                        new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | ids)
                    if off < 0.05:
                        if bleed and bleed > 0:
                            new_bleed[key] = bleed
                        else:
                            new_bleed.pop(key, None)
                        if bmode == "mirror":
                            new_mode[key] = "mirror"
                        else:
                            new_mode.pop(key, None)
        if not remove and abs(off) < 0.05 and (tg["sel"] or tg["file"]):
            if bleed and bleed > 0:
                new_bleed[(si, pi)] = bleed
            else:
                new_bleed.pop((si, pi), None)
            if bmode == "mirror":
                new_mode[(si, pi)] = "mirror"
            else:
                new_mode.pop((si, pi), None)
        if remove and self._no_cuts_left(si, pi, new_sel, new_skip, drop_file=set(tg["file"])):
            new_bleed.pop((si, pi), None)          # letzte Kontur der Seite entfernt: Überfüllung mit
            new_mode.pop((si, pi), None)
        self._pages_before = list(self.doc.pages)
        try:
            changed = self._busy(lambda prog: self.doc.set_cut_edits(sel=new_sel, bleed=new_bleed, skip=new_skip,
                                                                     progress=prog, mode=new_mode, shapes=new_shapes),
                                 "Konturen werden erzeugt …")
            nfile, skipped = 0, {}
            if tg["file"]:
                cur = self.doc.pages[self.doc.find(ref.uid)]
                if remove:
                    nfile = self._busy(lambda prog: self.doc.delete_objects(cur, tg["file"], prog),
                                       "Konturen werden entfernt …")
                elif abs(off) >= 0.05:
                    nfile, skipped, _r = self._busy(
                        lambda prog: self.doc.offset_cuts(cur, {i: (off, rnd) for i in tg["file"]}, prog),
                        "Konturen werden versetzt …")
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Schneidekontur bearbeiten fehlgeschlagen:\n{e}")
            return
        if not changed and not nfile:
            why = "; ".join(f"{k}: {v}" for k, v in skipped.items())
            self.statusBar().showMessage("Nichts geändert" + (f" ({why})" if why else ""), 6000)
            return
        cv.clear_obj_selection()
        cv.clear_cut_selection()
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        if remove:
            msg = "Schneidekontur entfernt"
        else:
            msg = f"Schneidekontur: Abstand {self._mm(off)} mm"
            if tg["sel"] or tg["color"]:
                msg += ", mit inneren Konturen" if holes else ", nur Außenkontur"
            if off < 0.05:
                if bleed:
                    cur = self.doc.pages[self.doc.find(ref.uid)]
                    msg += f", Überfüllung {self._mm(bleed)} mm" + self._bleed_note(cur.src, cur.index)
                else:
                    msg += ", ohne Überfüllung"
        if tg["file"] and not remove and abs(off) >= 0.05:
            msg += f" – {nfile} Linie(n) der Datei versetzt"
        if skipped:
            msg += " – übersprungen: " + ", ".join(f"{k} ({v})" for k, v in skipped.items())
        if notes:
            msg += " – " + "; ".join(notes)
        self.statusBar().showMessage(msg + " (Strg+Z)", 12000)

    def pick_page_color(self, gpos):
        """276: Pipette „Farbe zuordnen“ – Farbe des obersten Objekts am Bildschirmpunkt gpos (Fläche vor Kontur):
        {"mode": spot|cmyk|rgb|gray|other, "vals", "name", "txt"} oder None."""
        from . import objsel
        for cv in (self.canvas, self.canvas2):
            if not cv.isVisible() or not self.doc:
                continue
            vp = cv.viewport().mapFromGlobal(gpos)
            if not cv.viewport().rect().contains(vp):
                continue
            it, p = cv._item_at_view(vp)
            if it is None:
                continue
            po, _m = cv.obj_context(it)
            for idx in reversed(cv._objs_under(it, p.x(), p.y())):
                o = po.objs[idx]
                for col, what in ((o.fcol, "Fläche"), (o.scol, "Kontur")):
                    if not col:
                        continue
                    fam, vals = col
                    v = [float(x) for x in (vals or ())]
                    if isinstance(fam, tuple) and fam and fam[0] in ("Sep", "DevN"):
                        names = objsel._spot_names(fam)
                        if len(names) == 1 and names[0].lower() not in objsel.PROCESS_NAMES:
                            t = f" {v[0] * 100:.0f} %" if v and v[0] < 0.999 else ""
                            return {"mode": "spot", "name": names[0], "vals": v,
                                    "txt": f"{what} {names[0]}{t}".replace(".", ",")}
                    kind = fam[0] if isinstance(fam, tuple) and fam else fam
                    key = {"/DeviceCMYK": "cmyk", "/DeviceRGB": "rgb", "/DeviceGray": "gray", "/CalRGB": "rgb",
                           "/CalGray": "gray", "cmyk": "cmyk", "rgb": "rgb", "gray": "gray"}.get(str(kind))
                    if kind == "ICC":
                        key = {1: "gray", 3: "rgb", 4: "cmyk"}.get(fam[1] if len(fam) > 1 else len(v))
                    need = {"cmyk": 4, "rgb": 3, "gray": 1}.get(key)
                    if key and len(v) >= need:
                        if key == "cmyk":
                            t = "CMYK " + " / ".join(f"{x * 100:.0f}" for x in v[:4])
                        elif key == "rgb":
                            t = "RGB " + " / ".join(f"{x * 255:.0f}" for x in v[:3])
                        else:
                            t = f"Grau {(1 - v[0]) * 100:.0f} %"
                        return {"mode": key, "vals": v[:need], "txt": f"{what} {t}"}
                    return {"mode": "other", "txt": what}
            return None
        return None

    def pick_page_rgb(self, gpos):
        """Pipette: Farbe der Seite am Bildschirmpunkt gpos als (r, g, b) in sRGB – aus der
        Originaldatei gerendert (ohne Farbzuordnungen, ohne Bibliothekswerte, ohne Monitorprofil),
        damit sie zu den Farbfeldern im Dialog „Farben ersetzen“ passt. None: keine Seite getroffen."""
        from .render import PdfOpener, render_pil
        for cv in (self.canvas, self.canvas2):
            if not cv.isVisible() or not self.doc:
                continue
            vp = cv.viewport().mapFromGlobal(gpos)
            if not cv.viewport().rect().contains(vp):
                continue
            it, p = cv._item_at_view(vp)
            if it is None:
                continue
            src = self.doc.sources[it.ref.src]
            x, y = p.x(), p.y()
            op = PdfOpener(self.icc, self.settings.prefer_output_intent)
            try:
                img = render_pil(op, src.path, it.ref.index, it.ref.rot, 12.0,
                                 clip=(x - 0.25, y - 0.25, x + 0.25, y + 0.25), box=it.box, spot=False)
                return tuple(img.getpixel((img.width // 2, img.height // 2)))[:3]
            except Exception:
                return None
            finally:
                op.close()
        return None

    def _cut_opts(self):
        st = self.settings
        return {"weld": st.cocut_weld, "hidden": st.cocut_hidden, "white": st.cocut_white,
                "smooth": st.cocut_smooth, "flatten": st.cocut_flatten}

    def _on_outline_toggled(self, on):
        self.set_outline_mode(self._outline_last if on else None)

    # ---- Vergleich: Schaltfläche und Kette (Synchron) -------------------------
    def _linked(self):
        """Vergleich mit eingeschalteter Kette: Zoom und Bildlauf beider Seiten gekoppelt."""
        return self._mode() == "compare" and self.link_btn.isChecked()

    def _outline_split(self):
        """Vergleich, in dem jede Seite ihre eigene Umrissansicht hat (Kette aus oder
        „Umrisse mitkoppeln“ aus)."""
        return self._mode() == "compare" and not (self.link_btn.isChecked()
                                                  and self.a_link_outline.isChecked())

    def _on_cmp_btn(self, checked):
        if checked:
            if not self.doc:
                self._sync_cmp_btn()
                return
            self._mode_before_compare = self._mode()
            self.mode_combo.setCurrentIndex(self.mode_combo.findData("compare"))
        else:
            self.exit_compare()
        self._sync_cmp_btn()

    def _sync_cmp_btn(self):
        cmp = self._mode() == "compare"
        self.cmp_btn.blockSignals(True)
        self.cmp_btn.setChecked(cmp)
        self.cmp_btn.blockSignals(False)
        self.link_btn.setEnabled(cmp)

    def _on_link_toggled(self, on):
        if self._mode() != "compare":
            return
        if on:
            self._sync_from(self.active)
            self._join_outlines()
        self._show_outline_state()
        self.statusBar().showMessage(
            "Synchron: Zoom, Bildlauf" + (" und Umrisse" if self.a_link_outline.isChecked() else "")
            + " beider Seiten gekoppelt" if on else
            "Nicht synchron: Zoom, Bildlauf und Umrisse gelten für die aktive Seite", 5000)

    def _on_link_outline(self, on):
        self.settings.link_outline = bool(on)
        self.settings.save()
        if on and self._linked():
            self._join_outlines()
        self._show_outline_state()

    def _join_outlines(self):
        """Gekoppelt: beide Seiten übernehmen die Umrissansicht der aktiven Seite."""
        if self._outline_split():
            return
        mode = self.active.outline_mode
        other = self.canvas2 if self.active is self.canvas else self.canvas
        if other.outline_mode != mode:
            other.set_outline_mode(mode, self._cut_opts())

    def _show_outline_state(self):
        """Schaltfläche, Menü und Legende zeigen die Umrissansicht der aktiven Seite."""
        mode = self.active.outline_mode
        self.a_outline.blockSignals(True)
        self.a_outline.setChecked(bool(mode))
        self.a_outline.blockSignals(False)
        for k, act in self._outline_acts.items():
            act.setChecked(k == mode)
        cmp = self._mode() == "compare"
        self.st_outline.setVisible(bool(mode) or (cmp and bool(self.canvas.outline_mode
                                                               or self.canvas2.outline_mode)))

    def set_outline_mode(self, mode):
        if mode:
            self._outline_last = mode
        targets = [self.active] if self._outline_split() else [self.canvas, self.canvas2]
        for c in targets:
            c.set_outline_mode(mode, self._cut_opts())
        self._show_outline_state()
        if mode:
            label = dict(outl.MODES)[mode]
            self.statusBar().showMessage(f"{label} – werden je Seite berechnet …", 4000)

    def _on_outline_shown(self, cv, key, data):
        it = cv.current_item()
        if it is None or it.outline_key != key:
            return
        msg = data.get("error") or data.get("info") or ""
        if cv.outline_mode == outl.FINISH and not data.get("error"):
            lay = data["layers"]
            nw, ng = len(lay.get("_white") or ()), len(lay.get("_varnish") or ())
            msg = (f"Lack / Weiß / Schnittkontur: Lack rosa ({ng} Objekt(e)), Weiß mint ({nw} Objekt(e))"
                   + (", Schneidekontur magenta" if lay.get("cut") else "") if (nw or ng or lay.get("cut"))
                   else "Lack / Weiß / Schnittkontur: auf dieser Seite keine Lack-, Weiß- oder Schneidekontur-Objekte")
            dbl = lay.get("_doubles") or ()
            if dbl:
                msg += "; " + "; ".join(outl.double_title(d) for d in dbl) + " – rot markiert"
            self.statusBar().showMessage(msg, 20000 if dbl else 12000)
            return
        if key[5] == "cut" and not data.get("error"):
            msg = "Schnittvorschau: " + (msg or "keine Änderungen")
        elif data.get("error"):
            msg = "Umrisse: " + msg
        dbl = data["layers"].get("_doubles") or ()
        if dbl:
            msg = (msg + "; " if msg else "") + "; ".join(outl.double_title(d) for d in dbl) + " – rot markiert"
        if key[5] != "cut":                            # 218: Farben „nicht drucken“ gestrichelt
            try:
                from . import objsel
                nh = len(objsel.hidden_lines(self.doc.sources[it.ref.src].path, it.ref.index))
            except Exception:
                nh = 0
            if nh:
                msg = (msg + "; " if msg else "") + "gestrichelt hellblau = Farbe „nicht drucken“ (nur Anzeige)"
        if msg:
            self.statusBar().showMessage(msg, 20000 if dbl else 12000)

    # ---- Text ---------------------------------------------------------------
    def _set_text_mode(self, on):
        if on:
            self._end_measure()                      # 250
            self._uncheck_draw()
        if on and self.a_crop.isChecked():
            self.a_crop.setChecked(False)
        if on and self.a_zoom.isChecked():
            self.a_zoom.setChecked(False)
        if on and self.a_select.isChecked():
            self.a_select.setChecked(False)
        for c in (self.canvas, self.canvas2):
            c.set_text_mode(on)
        self.statusBar().showMessage("Text auswählen: Ziehen markiert, Doppelklick = Wort, "
                                     "Dreifachklick = Zeile, Strg+C kopiert" if on else
                                     "Hand: Ziehen verschiebt die Seite", 5000)

    def _set_clipboard(self, txt, what):
        if not txt.strip():
            QMessageBox.information(
                self, APP_NAME, "Hier ist kein Text vorhanden.\n\nMögliche Gründe: Schrift in "
                "Pfade umgewandelt, gescannte Seite (nur Bild) oder kein Text auf der Seite.")
            return
        QApplication.clipboard().setText(txt)
        self.statusBar().showMessage(f"{what} kopiert ({len(txt)} Zeichen)", 4000)

    def copy_text(self):
        if self._copy_objects():
            return
        fw = QApplication.focusWidget()
        if fw is not None and fw.inherits("QAbstractSpinBox"):
            fw.lineEdit().copy() if hasattr(fw, "lineEdit") else None
            return
        for cv in (self.active, self.canvas, self.canvas2):
            if cv.has_text_selection():
                self._set_clipboard(cv.selected_text(), "Text")
                return
        self.statusBar().showMessage("Kein Text markiert – mit „T“ in den Textmodus wechseln "
                                     "und über den Text ziehen", 5000)

    def copy_page_text(self):
        cv = getattr(self, "_menu_canvas", None) or self.active
        self._set_clipboard(cv.page_text(), "Text der Seite")

    def _on_thumb_clicked(self, i):
        if self.thumbs.select_mode:
            return          # Auswahlmodus: nur markieren
        mods = QApplication.keyboardModifiers()
        if mods & (Qt.ControlModifier | Qt.ShiftModifier):
            return          # nur markieren
        self.goto(i)

    def _thumb_menu(self, pos):
        if not self.doc:
            return
        it = self.thumbs.itemAt(pos)
        row = None
        if it is not None:
            row = self.thumbs.row(it)
            if not it.isSelected():
                if not self.thumbs.select_mode:
                    self.thumbs.clearSelection()
                it.setSelected(True)
            self._edit_from_view = False
            self._mark_active()
        self._page_menu(row, self.thumbs.viewport().mapToGlobal(pos))

    def _page_menu(self, row, global_pos, from_view=False):
        m = QMenu(self)
        if row is not None:
            a = m.addAction("Rechts im Vergleich anzeigen")
            a.triggered.connect(lambda: self._show_right(row))
            n = len(self.thumbs.selected_uids())
            self.a_proof.setText("Zur Analyse in ProofView anzeigen"
                                 + (f" ({n} Seiten)" if n > 1 else ""))
            m.addAction(self.a_proof)
            self.a_corel.setText("In CorelDRAW öffnen …" + (f" ({n} Seiten)" if n > 1 else ""))
            m.addAction(self.a_corel)
            self.a_cocut.setText("An CoCut übergeben …" + (f" ({n} Seiten)" if n > 1 else ""))
            m.addAction(self.a_cocut)
            for which, act in (("layout", self.a_pf_layout), ("editor", self.a_pf_editor)):
                custom = (self.settings.pf_layout_exe if which == "layout"
                          else self.settings.pf_editor_exe)
                act.setEnabled(bool(find_printfactory(which, custom)))
                act.setText(f"In {PF_NAMES[which]} öffnen" + (" …" if which == "editor" else "")
                            + (f" ({n} Seiten)" if n > 1 else ""))
                m.addAction(act)
            self.a_print_sel.setText("Markierte Seiten drucken …" if n > 1
                                     else "Diese Seite drucken …")
            m.addAction(self.a_print_sel)
            self.a_fonts.setText("Schriften anzeigen …" + (f" ({n} Seiten)" if n > 1 else ""))
            m.addAction(self.a_fonts)
            m.addAction(self.a_props)
            m.addSeparator()
        m.addAction(self.a_rotl)
        m.addAction(self.a_rotr)
        n_sel = len(self._selected_uids()) if self.doc else 0
        self.a_dup.setText(f"Markierte Seiten duplizieren ({n_sel})\tStrg+D" if n_sel > 1 else "Seite duplizieren\tStrg+D")
        m.addAction(self.a_dup)
        m.addAction(self.a_blank)
        m.addAction(self.a_fitpage)
        m.addAction(self.a_edge)
        m.addAction(self.a_holes)
        m.addAction(self.a_grow)
        m.addAction(self.a_clean)
        cvh = self.active
        ith = cvh.current_item() if (self.doc and cvh is not None) else None
        n_hid = len(self._hidden_on_page(cvh, ith)) if ith is not None else 0
        if n_hid:                                            # 253
            m.addAction(f"Ausgeblendete Objekte einblenden ({n_hid})", lambda: self._unhide_page(cvh, ith))
        m.addAction(self.a_split)
        m.addAction(self.a_weed)                                # 333
        self._preset_submenu(m)                                 # 330
        m.addAction(self.a_del)
        m.addSeparator()
        m.addAction(self.a_ins)
        m.addAction(self.a_recolor)
        m.addAction(self.a_extract)
        if from_view:
            m.addSeparator()
            cv = getattr(self, "_menu_canvas", None) or self.active
            if cv.has_text_selection():
                m.addAction(self.a_copy)
            m.addAction(self.a_copy_page)
            m.addAction(self.a_text)
            m.addAction(self.a_zoom)
            m.addMenu(self.outline_menu).setText("Umrisse")
            m.addSeparator()
            m.addAction(self.a_fit)
            m.addAction(self.a_box)
            m.addAction(self.a_rulers)
            st = self.guides
            pg = self.doc.pages[row].uid if self.doc and 0 <= row < len(self.doc.pages) else None
            if pg is not None and st.of(pg):
                m.addAction("Alle Hilfslinien dieser Seite löschen", lambda u=pg: st.clear(u))
            m.addAction(self.a_full)
        m.exec(global_pos)

    def _show_right(self, row):
        if self._mode() != "compare":
            self.mode_combo.setCurrentIndex(self.mode_combo.findData("compare"))
        self.canvas2.goto(row)

    # =====================================================================
    # Ansicht
    # =====================================================================
    def _mode(self):
        return self.mode_combo.currentData()

    def _on_mode(self, _i):
        m = self._mode()
        if m != "compare":
            self._mode_before_compare = m
        self.settings.view_mode = "spread" if m == "spread1" else m
        if m in ("spread", "spread1"):
            self.settings.cover_single = m == "spread"
        self.settings.save()
        self._apply_mode()

    def _on_escape(self):
        """Esc: zuerst das Vollbild beenden, dann die Lupe, dann (beim nächsten Esc) den Vergleich."""
        for c in (self.canvas, self.canvas2):
            if c.box_edit_active():                 # 210 Stufe 2: Inhalt bearbeiten beenden
                self._box_edit_finish(c)
                return
        if any(c._meas is not None for c in (self.canvas, self.canvas2)):      # Messung ausblenden (172)
            for c in (self.canvas, self.canvas2):
                c.clear_measure()
            if self.a_measure.isChecked():          # 211: Messwerkzeug gleich mit beenden
                self.a_measure.setChecked(False)
            return
        if self.a_measure.isChecked():
            self.a_measure.setChecked(False)
            return
        for c in (self.canvas, self.canvas2):
            if c.poly_active():                 # Punkte der Schneidekontur bearbeiten: abbrechen
                c.finish_poly(False)
                return
            if c.node_active():                 # Knoten bearbeiten: erst die Lupe beenden, dann abbrechen
                if self.a_zoom.isChecked():
                    self.a_zoom.setChecked(False)
                    return
                c.finish_nodes(False)
                return
        for c in (self.canvas, self.canvas2):
            if c.line_active():                 # 268: Linienzug abbrechen
                c.finish_line(False)
                return
        if self.a_rect.isChecked() or self.a_ellipse.isChecked() or self.a_line.isChecked():
            self._uncheck_draw()
            return
        if self.kiosk.active:
            self.kiosk.leave()
        elif self.a_crop.isChecked():
            cur = self._crop_current()
            if cur is not None and not cur[0].crop_is_full(cur[1], cur[2]):
                for c in (self.canvas, self.canvas2):
                    c.clear_crop()
                self.active.crop_full_page()      # erst zurück auf die ganze Seite, dann Werkzeug aus
            else:
                self.a_crop.setChecked(False)
        elif self.a_select.isChecked():
            if any(c.obj_selection() or c.cut_selection() for c in (self.canvas, self.canvas2)):
                for c in (self.canvas, self.canvas2):
                    c.clear_obj_selection()
                    c.clear_cut_selection()
            else:
                self.a_select.setChecked(False)
        elif self.a_zoom.isChecked():
            self.a_zoom.setChecked(False)
        elif any(c.cut_selection() for c in (self.canvas, self.canvas2)):
            for c in (self.canvas, self.canvas2):    # Konturauswahl in „Lack / Weiß / Schnittkontur“ (145)
                c.clear_cut_selection()
        else:
            self.exit_compare()

    def exit_compare(self):
        """Vergleich beenden (Esc) – zurück zur Ansicht, die vorher eingestellt war."""
        if self._mode() != "compare":
            return
        prev = self._mode_before_compare or "single"
        i = self.mode_combo.findData(prev)
        self.mode_combo.setCurrentIndex(i if i >= 0 else self.mode_combo.findData("single"))

    def _apply_mode(self, rebuild=True):
        # während des Umschaltens nicht synchronisieren – sonst verstellt der Bildlauf der
        # neu eingeblendeten Vergleichsansicht die Seite der Hauptansicht
        guard, self._sync_guard = self._sync_guard, True
        try:
            self._apply_mode_inner(rebuild)
        finally:
            self._sync_guard = guard

    def _apply_mode_inner(self, rebuild):
        m = self._mode()
        cmp = m == "compare"
        cur = self.canvas.current()
        self.canvas2.setVisible(cmp)
        self.frame2.setVisible(cmp)
        self.cmp_bar.setVisible(cmp)
        if m in ("spread", "spread1"):
            mode, cover = "spread", m == "spread"
        elif cmp:
            mode, cover = "single", None
        else:
            mode, cover = m, None
        self.canvas.mode = mode
        if cover is not None:
            self.canvas.cover_single = cover
        self.canvas2.mode = "single"
        if not cmp:
            self.active = self.canvas
        if self.canvas2.outline_mode != self.canvas.outline_mode and (not cmp or not self._outline_split()
                                                                      or not self._was_compare):
            # außerhalb des Vergleichs und beim Start des Vergleichs: rechts wie links
            self.canvas2.set_outline_mode(self.canvas.outline_mode, self._cut_opts())
        if cmp != self._was_compare:        # wie ProofView: jeder Vergleich beginnt synchron
            self.link_btn.blockSignals(True)
            self.link_btn.setChecked(cmp)
            self.link_btn.blockSignals(False)
        self._was_compare = cmp
        self._sync_cmp_btn()
        self._show_outline_state()
        self._mark_active()
        if not rebuild or not self.doc:
            return
        self.canvas.set_mode(mode, cover)
        self.canvas.fit = self.canvas.fit or "page"
        self.canvas.apply_fit()
        if cmp:
            self.split.setSizes([1, 1])
            self.canvas2.set_mode("single")
            self.canvas2.goto(min(cur + 1, len(self.doc.pages) - 1))
            self.canvas2.fit = "page"
            QTimer.singleShot(0, lambda: (self.canvas.apply_fit("page"),
                                          self.canvas2.apply_fit("page")))
        self.goto(cur)

    def goto(self, i):
        if not self.doc:
            return
        i = max(0, min(i, len(self.doc.pages) - 1))
        self.canvas.goto(i)
        if self.canvas.fit and self.canvas.mode == "single":
            self.canvas.apply_fit()
        self._on_current(i)

    def _on_current(self, i):
        if not self.doc:
            return
        if getattr(self, "a_crop", None) is not None and self.a_crop.isChecked():
            QTimer.singleShot(0, self._crop_follow_page)
        for spin in (self.page_spin, self.cmp_left):
            spin.blockSignals(True)
            spin.setValue(i + 1)
            spin.blockSignals(False)
        tl = self.thumbs
        for k in range(tl.count()):
            it = tl.item(k)
            want = k == i
            if bool(it.data(CUR)) != want:
                it.setData(CUR, want)
        if 0 <= i < tl.count():
            tl.scrollToItem(tl.item(i))
        self._update_page_status()
        if getattr(self, "kiosk", None) is not None and self.kiosk.active:
            self.kiosk.update_label()

    def _on_current2(self, i):
        self.cmp_right.blockSignals(True)
        self.cmp_right.setValue(i + 1)
        self.cmp_right.blockSignals(False)
        if getattr(self, "kiosk", None) is not None and self.kiosk.active:
            self.kiosk.update_label()
        if self.canvas2.fit:
            self.canvas2.apply_fit()

    def _update_page_status(self):
        if not self.doc:
            self.st_page.setText("Keine Datei geöffnet – PDF öffnen oder ins Fenster ziehen")
            return
        i = self.canvas.current()
        ref = self.doc.pages[i]
        t = (f"Seite {self.doc.page_text(ref, i + 1)} von {len(self.doc.pages)}   ·   "
             + self._box_describe(ref))
        if self.doc.modified:
            t += "   ·   geändert (noch nicht gespeichert)"
        self.st_page.setText(t)

    def _zoom_cmd(self, fn):
        targets = [self.active]
        if self._linked():
            targets = [self.canvas, self.canvas2]
        for c in targets:
            fn(c)

    def _on_zoom(self, cv):
        if cv is self.active or (self._mode() != "compare" and cv is self.canvas):
            self.zoom_btn.setText(f" {cv.zoom_percent():.0f} % ")
        if self._linked() and not self._sync_guard:
            self._sync_from(cv)

    def _on_scrolled(self, cv):
        if self._linked() and not self._sync_guard:
            other = self.canvas2 if cv is self.canvas else self.canvas
            self._sync_guard = True
            try:
                other.set_scroll_fraction(*cv.scroll_fraction())
            finally:
                self._sync_guard = False

    def _sync_from(self, cv):
        other = self.canvas2 if cv is self.canvas else self.canvas
        self._sync_guard = True
        try:
            if abs(other.z - cv.z) > 1e-6:
                other.set_zoom(cv.z, cv.fit)
            other.set_scroll_fraction(*cv.scroll_fraction())
        finally:
            self._sync_guard = False

    def _on_focus(self, _old, new):
        w = new
        while w is not None:
            if w is self.canvas or w is self.canvas2:
                self.active = w
                self._edit_from_view = True
                self.zoom_btn.setText(f" {w.zoom_percent():.0f} % ")
                self._show_outline_state()
                self._mark_active()
                return
            if w is self.thumbs:
                self._edit_from_view = False
                self._mark_active()
                return
            w = w.parentWidget()

    def _mark_active(self):
        """Im Vergleich die zuletzt angeklickte Ansicht mit einem kleinen „aktiv“-Symbol
        kennzeichnen (links: oben rechts, rechts: oben links – jeweils zur Mitte hin)."""
        if hasattr(self, "objmgr"):
            self.objmgr.schedule()
        cmp = self._mode() == "compare"
        for c, corner in ((self.canvas, "right"), (self.canvas2, "left")):
            on = cmp and c is self.active and self._edit_from_view
            c.set_badge(on, corner)

    # =====================================================================
    # Einstellungen, Ziehen & Ablegen, Schließen
    # =====================================================================
    def spot_libraries(self, parent=None):
        """Dialog „Spotfarben-Bibliotheken“ (gemeinsam mit ProofView). True bei Änderung."""
        from .spotlib_dialog import SpotLibDialog
        cur = spots.proofview_config()
        dlg = SpotLibDialog(cur, parent or self)
        if not dlg.exec():
            return False
        new = dlg.result_config()
        if new.key() == cur.key():
            return False
        try:
            spots.save_proofview_config(new)
        except Exception as e:
            QMessageBox.warning(parent or self, APP_NAME,
                                f"Die Bibliothekseinstellungen konnten nicht gespeichert werden:\n{e}")
            return False
        self._libs_changed(new)
        return True

    def _libs_changed(self, cfg=None):
        """Neue Bibliothekseinstellung anwenden: Anzeige mit Bibliothekswerten neu rendern."""
        if not spots.configure(cfg or spots.proofview_config()):
            return False
        from . import objsel as _os
        _os._CODE_LIB.clear()
        self._configure_color()
        self.thumb_cache.clear()
        if self.doc:
            for c in (self.canvas, self.canvas2):
                for it in c.items:
                    it.release()
                c.schedule()
            self._fill_thumbs(self.thumbs.selected_uids())
        return True

    # ---- 331: Produktionscheck ------------------------------------------------------------
    def _build_check(self):
        from .checkdock import Bridge, Light, CheckPanel
        self._chk_gen = 0
        self._chk_findings = []
        self._chk_bridge = Bridge(self)
        self._chk_bridge.done.connect(self._check_done)
        self._chk_timer = QTimer(self)
        self._chk_timer.setSingleShot(True)
        self._chk_timer.timeout.connect(self.run_check)
        self.check_panel = CheckPanel(self)
        dock = QDockWidget("Produktionscheck", self)
        dock.setObjectName("check")
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        dock.setWidget(self.check_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        dock.hide()
        self.check_dock = dock
        self.a_check = QAction("Produktionscheck", self)
        self.a_check.setCheckable(True)
        self.a_check.setToolTip("Produktionscheck: Befunde der Datei mit „Beheben …“ (Klick auf die Ampel)")
        self.a_check.toggled.connect(self._set_check_panel)
        dock.visibilityChanged.connect(lambda v: (self.a_check.blockSignals(True), self.a_check.setChecked(v),
                                                  self.a_check.blockSignals(False)))
        self.addAction(self.a_check)
        self.file_menu.insertAction(self.a_objmgr, self.a_check)
        self.chk_light = Light(self)
        self.chk_light.clicked.connect(lambda: self.a_check.toggle())
        self.statusBar().addPermanentWidget(self.chk_light)
        self._check_light()

    def _set_check_panel(self, on):
        self.check_dock.setVisible(on)
        if on:
            if self.doc and not self._chk_findings and self._chk_timer.isActive() is False:
                self.run_check()
            else:
                self.check_panel.show_findings(self._chk_findings)

    def schedule_check(self, delay=900):
        """Nach Öffnen/Änderung: Prüfung entprellt im Hintergrund starten (nur wenn eingeschaltet oder Panel offen)."""
        if not hasattr(self, "_chk_timer"):
            return
        if not self.doc:
            self._chk_gen += 1
            self._chk_findings = []
            self._check_light()
            return
        if not getattr(self.settings, "check_on", True) and not self.check_dock.isVisible():
            self._check_light()
            return
        self._chk_timer.start(delay)

    def run_check(self, force=False):
        import threading
        from . import check
        if not self.doc or getattr(self.doc, "viewer", False):
            self._chk_findings = []
            self._check_light()
            return
        if force:
            with check._lock:
                check._page_cache.clear()
                check._src_cache.clear()
        doc = self.doc
        off = set(getattr(self.settings, "check_off", None) or [])
        jobs = [(n + 1, r.uid, doc.sources[r.src].path, r.index) for n, r in enumerate(doc.pages)]
        paths = list(dict.fromkeys(doc.sources[r.src].path for r in doc.pages))
        try:
            libs = spots.libs()
        except Exception:
            libs = None
        opts = {"src": {"cut_default": recolor.cut_default(), "weed": getattr(self.settings, "weed_spot", "WeedLine"),
                        "libs": libs},
                "page": {"low_ppi": 0.0 if "lowres" in off else float(getattr(self.settings, "low_ppi", 100.0) or 0),
                         "hair_mm": float(getattr(self.settings, "check_hair_mm", 0.1) or 0.0),
                         "doubles": "double" not in off, "max_objs": 0 if force else check.MAX_OBJS}}
        self._chk_gen += 1
        gen = self._chk_gen
        self._chk_running = True
        self._check_light()
        if self.check_dock.isVisible():
            self.check_panel.set_running()
        bridge = self._chk_bridge

        def work():
            try:
                res = check.run(jobs, paths, opts, cancel=lambda: gen != self._chk_gen)
            except Exception:
                res = []
            try:
                bridge.done.emit(gen, res)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True, name="produktionscheck").start()

    def _check_done(self, gen, res):
        if gen != self._chk_gen or res is None or not self.doc:
            return
        self._chk_running = False
        off = set(getattr(self.settings, "check_off", None) or [])
        res = [f for f in res if f["id"] not in off]
        if "smallcut" not in off:
            lim = float(getattr(self.settings, "cut_small_mm", 3.0) or 3.0) * 72.0 / 25.4
            for n, r in enumerate(self.doc.pages):
                try:
                    from . import objsel as _os
                    if not _os.is_cached(self.doc.sources[r.src].path, r.index):    # nur schon analysierte Seiten
                        continue
                    if not self.doc.cut_possible(r.src, r.index):
                        continue
                    small = 0
                    for u in self.doc.cut_units(r.src, r.index):
                        g = u.get("line")
                        if g is None or g.is_empty:
                            continue
                        b = g.bounds
                        if b[2] - b[0] < lim and b[3] - b[1] < lim:
                            small += 1
                except Exception:
                    continue
                if small:
                    res.append(dict(id="smallcut", level="warn", page=n + 1, uid=r.uid, idxs=[],
                                    title=f"{small} kleine Schneidekontur(en) unter "
                                          f"{self._mm(lim * 25.4 / 72.0)} mm",
                                    detail="Sehr kleine Teile lassen sich schlecht entgittern und reißen ab. "
                                           "Markieren und mit Entf entfernen.",
                                    fix="smallcut", fix_label="Markieren …"))
        self._chk_findings = res
        self._check_light()
        if self.check_dock.isVisible():
            self.check_panel.show_findings(res)

    def _check_light(self):
        from . import check
        if not hasattr(self, "chk_light"):
            return
        if not self.doc:
            self.chk_light.set_state("grey", "Prüfung", "Kein Dokument")
            return
        if getattr(self, "_chk_running", False) and self._chk_gen:
            self.chk_light.set_state("grey", "Prüfung …", "Prüfung läuft im Hintergrund")
            return
        if not getattr(self.settings, "check_on", True) and not self._chk_findings:
            self.chk_light.set_state("grey", "Prüfung", "Prüfung beim Öffnen ist ausgeschaltet (Einstellungen)")
            return
        n = check.summary(self._chk_findings)
        col = check.light(self._chk_findings)
        txt = (f"{n['error']} Fehler" if n["error"] else (f"{n['warn']} Warnung(en)" if n["warn"] else "OK"))
        tip = f"{n['error']} Fehler · {n['warn']} Warnung(en) · {n['info']} Hinweis(e)"
        self.chk_light.set_state(col, txt, tip)

    def set_check_enabled(self, cid, on):
        off = set(getattr(self.settings, "check_off", None) or [])
        if on:
            off.discard(cid)
        else:
            off.add(cid)
        self.settings.check_off = sorted(off)
        self.settings.save()
        self.run_check()

    def check_show(self, f):
        """Befund anzeigen: zur Seite, betroffene Objekte markieren."""
        if not self.doc:
            return None
        uid = f.get("uid")
        if uid is None:
            return None
        pos = self.doc.find(uid)
        if pos < 0:
            return None
        self.goto(pos)
        cv = self.canvas
        self.active = cv
        QApplication.processEvents()
        it = cv._item_by_uid(uid) or cv.current_item()
        idxs = [i for i in (f.get("idxs") or []) if isinstance(i, int)]
        if it is not None and idxs:
            if not self.a_select.isChecked():
                self.a_select.setChecked(True)
            try:
                cv.set_obj_selection(it, set(idxs))
            except Exception:
                pass
        return it

    def check_fix(self, f):
        fx = f.get("fix")
        if fx == "fonts":
            self.show_fonts(selected=False)
            return
        if fx == "spotlib":
            self.recolor_dialog()
            return
        if fx == "cutspot":
            self._check_foreign_cuts(self.doc)
            return
        if fx == "recheck":
            self.run_check(force=True)
            return
        it = self.check_show(f)
        if it is None:
            return
        cv = self.canvas
        if fx == "upscale":
            self._upscale_sel(cv)
        elif fx == "hair":
            self._outline_dialog(cv)
        elif fx == "opencut":
            self._convert_file_cuts(cv, it, [i for i in f.get("idxs") or [] if isinstance(i, int)])
        elif fx == "outside":
            self.grow_pages(refs=[it.ref])
        elif fx == "double":
            self.set_outline_mode(outl.FINISH)
        elif fx == "smallcut":
            self._mark_small_cuts(cv, it)

    # ---- 333: Entgittern -------------------------------------------------------------
    WEED_LAB = (60.0, -55.0, 45.0)                  # Alternativfarbe der Entgitter-Spotfarbe (grün), ohne Bibliothek

    def _weed_target(self):
        from . import spotlib
        name = (getattr(self.settings, "weed_spot", "") or "WeedLine").strip()
        try:
            hit = spotlib.lookup(name, spots.libs())
        except Exception:
            hit = None
        if hit:
            return hit[2], tuple(round(float(v), 2) for v in hit[0])
        return name, self.WEED_LAB

    @staticmethod
    def weed_plan(units, frame_pt, gap_pt, lines=True, clip=None):
        """Entgitterrahmen und Trennlinien aus den Schneidekonturen (Hüllrechtecke je Kontur, PDF-Koordinaten).
        Rückgabe: (Rahmen [x0, y0, x1, y1] oder None, [((x0, y0), (x1, y1)) Trennlinien]). Waagerechte Linien laufen
        durchgehend durch freie Streifen (Abstand ≥ gap zu jeder Kontur), senkrechte je Zeile zwischen den
        waagerechten Linien."""
        boxes = [b for b in units if b and b[2] > b[0] - 1e-9 and b[3] > b[1] - 1e-9]
        if not boxes:
            return None, []
        x0 = min(b[0] for b in boxes)
        y0 = min(b[1] for b in boxes)
        x1 = max(b[2] for b in boxes)
        y1 = max(b[3] for b in boxes)
        m = frame_pt if frame_pt > 0 else gap_pt
        fr = [x0 - m, y0 - m, x1 + m, y1 + m]
        if clip:
            fr = [max(fr[0], clip[0]), max(fr[1], clip[1]), min(fr[2], clip[2]), min(fr[3], clip[3])]

        def gaps(iv, lo, hi):
            """Mitten der freien Abschnitte zwischen den (um gap erweiterten) Intervallen innerhalb lo..hi."""
            iv = sorted((a - gap_pt, b + gap_pt) for a, b in iv)
            out, end = [], None
            for a, b in iv:
                if end is None:
                    end = b
                    continue
                if a > end and lo < (a + end) / 2 < hi:
                    out.append((end + a) / 2)
                end = max(end, b)
            return out
        segs = []
        if lines:
            hy = gaps([(b[1], b[3]) for b in boxes], y0, y1)
            for y in hy:
                segs.append(((fr[0], y), (fr[2], y)))
            bands = [fr[1]] + sorted(hy) + [fr[3]]
            for lo, hi in zip(bands[:-1], bands[1:]):
                row = [b for b in boxes if b[1] >= lo - 1e-6 and b[3] <= hi + 1e-6]
                if len(row) < 2:
                    continue
                for x in gaps([(b[0], b[2]) for b in row], min(b[0] for b in row), max(b[2] for b in row)):
                    segs.append(((x, lo), (x, hi)))
        return (fr if frame_pt > 0 else None), segs

    def _weed_apply(self, ref, st, quiet=False):
        """Entgitterrahmen/-linien für eine Seite als offene Schneidekontur in der Entgitter-Spotfarbe; vorhandene
        Entgitterlinien der Seite werden ersetzt. Rückgabe: (Rahmen?, Anzahl Linien) bzw. None ohne Konturen."""
        from . import cutshape, objsel, outline, vecedit as V
        from .document import _uid
        doc = self.doc
        si, pi = ref.src, ref.index
        wname, wlab = self._weed_target()
        units = []
        for u in doc.cut_units(si, pi):
            k = u.get("key")
            if isinstance(k, tuple) and len(k) > 3 and k[2] == recolor.CUT and k[3] == wname:
                continue
            g = u.get("line")
            if g is not None and not g.is_empty:
                units.append(g.bounds)
        mm = 72.0 / 25.4
        clip = None
        try:
            clip = outline.display_box(objsel.page_objects(doc.sources[si].path, pi).info, "media")
        except Exception:
            pass
        fr, segs = self.weed_plan(units, float(st.get("frame", 5.0)) * mm, float(st.get("gap", 3.0)) * mm,
                                  bool(st.get("lines", True)), clip)
        if fr is None and not segs:
            return None
        ops = []
        if fr is not None:
            for k_, q in enumerate([(fr[0], fr[1]), (fr[2], fr[1]), (fr[2], fr[3]), (fr[0], fr[3]), (fr[0], fr[1])]):
                ops.append(V._ins(list(q), "m" if k_ == 0 else "l"))
        for a, b in segs:
            ops.append(V._ins(list(a), "m"))
            ops.append(V._ins(list(b), "l"))
        dsc = cutshape.line_desc(V.subpaths_from_ops(ops))
        if dsc is None:
            return None
        new_sel, new_shapes = {}, dict(doc.sel_shape)
        for k, v in doc.sel_rules.items():              # alte Entgitterlinien der Seite ersetzen
            if k[0] == si and k[1] == pi and k[2] == recolor.CUT and k[3] == wname:
                new_shapes.pop(k, None)
                continue
            new_sel[k] = v
        key = (si, pi, recolor.CUT, wname, tuple(wlab), 0.0, False, True, next(_uid))
        new_sel[key] = cutshape.SHAPE_ONLY
        new_shapes[key] = dsc
        self._pages_before = list(doc.pages)
        self._busy(lambda prog: doc.set_cut_edits(sel=new_sel, shapes=new_shapes, progress=prog),
                   "Entgitterlinien werden erzeugt …")
        if not quiet:
            self._reset_renders()
            self._after_change(follow=False, keep_view=True)
        return fr is not None, len(segs)

    def weed_pages(self):
        """333: Rechtsklick „Entgittern (Rahmen und Trennlinien) …“ für die markierten Seiten."""
        from . import presets as pr
        if not self.doc:
            return
        refs = self._selected_refs()
        if not refs:
            return
        st = {"kind": "weed", "frame": float(getattr(self.settings, "weed_frame_mm", 5.0)),
              "lines": bool(getattr(self.settings, "weed_lines", True)),
              "gap": float(getattr(self.settings, "weed_gap_mm", 3.0))}
        dlg = pr._WeedStepDialog(st, self)
        dlg.setWindowTitle("Entgittern")
        wname, _l = self._weed_target()
        info = QLabel(f"Rahmen um alle Schneidekonturen der Seite und Trennlinien durch die freien Streifen zwischen "
                      f"den Teilen – als offene Schneidekontur in der Spotfarbe „{wname}“ (Einstellungen), im RIP "
                      f"einem eigenen Werkzeug bzw. Durchgang zuordnen. Vorhandene Entgitterlinien der Seite werden "
                      f"ersetzt; Strg+Z macht alles rückgängig.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        dlg.layout().insertRow(0, info)
        from PySide6.QtWidgets import QDialogButtonBox as _BB
        bb = dlg.findChild(_BB)
        if bb is not None:
            b = bb.addButton("Als Vorgabe speichern …", _BB.ActionRole)
            b.setAutoDefault(False)
            b.clicked.connect(lambda: self._preset_save_step(dlg.step(st), dlg))
        if dlg.exec() != QDialog.Accepted:
            return
        st = dlg.step(st)
        self.settings.weed_frame_mm, self.settings.weed_lines, self.settings.weed_gap_mm = \
            st["frame"], st["lines"], st["gap"]
        self.settings.save()
        self._last_step("weed", st)
        n_undo = len(self.doc._undo)
        res = []
        for r in refs:
            pos = self.doc.find(r.uid)
            if pos >= 0:
                try:
                    res.append(self._weed_apply(self.doc.pages[pos], st, quiet=True))
                except Exception as e:
                    QMessageBox.warning(self, APP_NAME, f"Entgittern fehlgeschlagen:\n{e}")
                    break
        if len(self.doc._undo) > n_undo + 1:
            self.doc.squash_undo(n_undo)
        self._reset_renders()
        self._after_change(follow=False, keep_view=True)
        ok = [x for x in res if x]
        if not ok:
            self.statusBar().showMessage("Entgittern: keine Schneidekonturen auf den markierten Seiten", 8000)
            return
        nl = sum(x[1] for x in ok)
        self.statusBar().showMessage(f"Entgittern ({wname}): {len(ok)} Seite(n), "
                                     f"{sum(1 for x in ok if x[0])} Rahmen, {nl} Trennlinie(n) – Kontrolle in der "
                                     "Ansicht „Lack / Weiß / Schnittkontur“ (Strg+Z)", 10000)

    # ---- 330: Vorgaben --------------------------------------------------------------
    def _rebuild_presets(self):
        """Menü „Vorgabe anwenden“ neu aufbauen; je Vorgabe eine Aktion am Fenster (Kürzel über 332)."""
        from . import presets as pr
        for a in getattr(self, "_preset_actions", []):
            self.removeAction(a)
            a.deleteLater()
        self._preset_actions = []
        m = self.preset_menu
        m.clear()
        for p in pr.load(self.settings):
            a = QAction(p["name"], self)
            a.setProperty("pv_cid", "preset:" + p["name"])
            a.setToolTip("\n".join(pr.describe(st) for st in p["steps"]) or "keine Schritte")
            a.triggered.connect(lambda _c=False, n=p["name"]: self.apply_preset(n))
            self.addAction(a)
            m.addAction(a)
            self._preset_actions.append(a)
        if not self._preset_actions:
            e = m.addAction("(noch keine Vorgaben)")
            e.setEnabled(False)
        m.addSeparator()
        m.addAction(self.a_presets)
        self._update_preset_enabled()

    def _update_preset_enabled(self):
        on = bool(self.doc) and not getattr(self.doc, "viewer", False)
        for a in getattr(self, "_preset_actions", []):
            a.setEnabled(on)

    def _preset_submenu(self, m):
        """Untermenü „Vorgabe anwenden“ für die Rechtsklickmenüs."""
        if not getattr(self, "_preset_actions", None):
            return
        sm = m.addMenu("Vorgabe anwenden")
        sm.setToolTipsVisible(True)
        for a in self._preset_actions:
            sm.addAction(a)

    def _last_step(self, kind, step):
        """Zuletzt benutzte Werte eines Dialogs merken (Vorgaben-Editor: „zuletzt benutzte Werte“)."""
        if not hasattr(self, "_last_steps"):
            self._last_steps = {}
        self._last_steps[kind] = dict(step, kind=kind)

    def _preset_save_step(self, step, parent=None):
        """„Als Vorgabe speichern …“ aus einem Dialog."""
        from . import presets as pr
        name = pr.save_step(parent or self, self.settings, step)
        if name:
            self._rebuild_presets()
            self._apply_shortcuts()
            self.statusBar().showMessage(f"Vorgabe „{name}“ gespeichert: {pr.describe(step)}", 8000)

    def edit_presets(self):
        from . import presets as pr, finishdlg

        def edit_finish(st):
            fin = st.get("fin") or {}
            uses = list(fin) or ["w"]
            r = finishdlg.ask(self, uses, self.settings, init=fin or None, edit=bool(fin),
                              names={u: self._shape_target(u)[0] for u in (recolor.WHITE, recolor.GLOSS)},
                              info="Schritt einer Vorgabe")
            return r if isinstance(r, dict) else None
        dlg = pr.PresetEditor(self.settings, last=lambda: dict(getattr(self, "_last_steps", {}) or {}),
                              edit_finish=edit_finish, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        old = {"preset:" + p["name"] for p in pr.load(self.settings)}
        pr.store(self.settings, dlg.result())
        new = {"preset:" + p["name"] for p in dlg.result()}
        sc = dict(getattr(self.settings, "shortcuts", {}) or {})
        for cid in old - new:                       # Kürzel gelöschter Vorgaben verwerfen
            sc.pop(cid, None)
        self.settings.shortcuts = sc
        self.settings.save()
        self._rebuild_presets()
        self._apply_shortcuts()

    def _preset_items(self, si, pi, ignore_bg):
        """Alle sichtbaren Objekte einer Seite für Schritte ohne Auswahl (ohne Schneidelinien der Datei, ohne
        seitengroßen Hintergrund, ohne ausgeblendete/gesperrte Ebenen)."""
        from . import objsel, outline, fitpage
        po = objsel.page_objects(self.doc.sources[si].path, pi)
        page = outline.display_box(po.info, None)
        pw, ph = page[2] - page[0], page[3] - page[1]
        out = []
        for o in po.objs:
            if not o.visible or o.geom is None or o.geom.is_empty:
                continue
            try:
                if objsel.is_cut_obj(o):
                    continue
            except Exception:
                pass
            b = o.geom.bounds
            if ignore_bg and (b[2] - b[0]) >= fitpage.BG_SHARE * pw and (b[3] - b[1]) >= fitpage.BG_SHARE * ph:
                continue
            out.append(o.idx)
        try:
            out = self.canvas._layer_filter(po, out)
        except Exception:
            pass
        return po, out

    def apply_preset(self, name):
        """Vorgabe auf die markierten Seiten anwenden (ein Rückgängig-Schritt für alles, was sich rückgängig machen
        lässt; Übergaben zuletzt)."""
        from . import presets as pr, objsel, cutshape, fitpage
        if not self.doc or getattr(self.doc, "viewer", False):
            return
        p = next((x for x in pr.load(self.settings) if x["name"] == name), None)
        if p is None:
            return
        if not p["steps"]:
            self.statusBar().showMessage(f"Vorgabe „{name}“ hat keine Schritte", 6000)
            return
        cv = self.active if self.active in (self.canvas, self.canvas2) else self.canvas
        uids = [r.uid for r in self._selected_refs()]
        if not uids:
            return
        sel = cv.obj_selection()
        sel_map = {sel[0].ref.uid: frozenset(sel[2])} if sel is not None and len(uids) == 1 else {}
        doc = self.doc
        n_undo = len(doc._undo)
        done, notes, hands = [], [], []

        class _It:
            def __init__(self, ref):
                self.ref = ref
        for st in p["steps"]:
            k = st.get("kind")
            if k == "hand":
                hands.append(st.get("to"))
                continue
            if k == "fit":
                d = dict(st.get("params") or {})
                d["rect"] = None
                try:
                    params = fitpage.FitParams(**d)
                except TypeError:
                    notes.append("Zuschneiden: Werte unvollständig")
                    continue
                refs = [r for r in doc.pages if r.uid in set(uids)]
                try:
                    self._busy(lambda prog: doc.fit_pages(refs, params, prog), "Seiten werden umgerechnet …")
                except Exception as e:
                    notes.append(f"Zuschneiden nicht möglich: {e}")
                    continue
                self._reset_renders()
                self._after_change(select_uids=uids, follow=False)
                sel_map = {}
                done.append("zugeschnitten")
                continue
            n_pages = 0
            for uid in uids:
                pos = doc.find(uid)
                if pos < 0:
                    continue
                ref = doc.pages[pos]
                if uid in sel_map:
                    po = objsel.page_objects(doc.sources[ref.src].path, ref.index)
                    idxs = sel_map[uid]
                else:
                    po, idxs = self._preset_items(ref.src, ref.index, p.get("ignore_bg", True))
                    idxs = frozenset(idxs)
                if not idxs:
                    continue
                it = _It(ref)
                if k == "cut":
                    desc = None
                    off = float(st.get("off", 0.0))
                    holes = bool(st.get("holes", False))
                    if st.get("form") == "rect":
                        holes = False
                        bx = None
                        for i in idxs:
                            g = objsel.item_geom(po, i)
                            if g is not None and not g.is_empty:
                                b = g.bounds
                                bx = b if bx is None else (min(bx[0], b[0]), min(bx[1], b[1]),
                                                           max(bx[2], b[2]), max(bx[3], b[3]))
                        if bx is None:
                            continue
                        desc = cutshape.poly_desc([(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])])
                    self._cut_art = st.get("art") or "kiss"
                    self._assign_apply(cv, it, po, idxs, (recolor.CUT,), off, holes, float(st.get("bleed") or 0.0),
                                       bool(st.get("rnd", True)), st.get("bmode") or "edges", desc=desc)
                elif k == "finish":
                    fin = st.get("fin") or {}
                    if not fin:
                        continue
                    self._assign_apply(cv, it, po, idxs, tuple(fin), 0.0, False, None, True, "edges", finish=fin)
                elif k == "weed":
                    self._weed_apply(ref, st, quiet=True)
                n_pages += 1
            if n_pages:
                done.append({"cut": "Schneidekontur", "finish": "Weiß/Lack", "weed": "Entgittern"}.get(k, k))
        if len(doc._undo) > n_undo + 1:
            doc.squash_undo(n_undo)
        self._after_change(select_uids=uids, follow=False, keep_view=True)
        msg = f"Vorgabe „{name}“ auf {len(uids)} Seite(n): " + (", ".join(done) or "nichts geändert")
        if notes:
            msg += " – ⚠ " + "; ".join(notes)
        self.statusBar().showMessage(msg, 10000)
        for to in hands:
            if to == "layout":
                self.open_in_printfactory("layout")
            elif to == "editor":
                self.open_in_printfactory("editor")
            elif to == "cocut":
                self.open_in_cocut()
            elif to == "save":
                self.save_as()

    # ---- 332: Befehlspalette und Tastenkürzel ----------------------------------
    def _menu_paths(self):
        """{id(QAction): Bereich} aus den Menüs des Hauptfensters."""
        names = {id(self.file_menu): "Datei", id(getattr(self, "preset_menu", None)): "Vorgabe anwenden"}
        out = {}
        for m in self.findChildren(QMenu):
            title = names.get(id(m)) or m.title().replace("&", "").strip()
            for a in m.actions():
                if not a.isSeparator() and id(a) not in out and title:
                    out[id(a)] = title
        return out

    def _cmd_actions(self):
        """Belegbare Befehle des Hauptfensters: [(cid, QAction, Titel, Bereich)]."""
        from PySide6.QtWidgets import QWidgetAction
        from . import palette as pal
        attr = {}
        for k, v in list(self.__dict__.items()):
            if isinstance(v, QAction) and id(v) not in attr:
                attr[id(v)] = k
        paths = self._menu_paths()
        seen, out, used = set(), [], set()
        for a in self.findChildren(QAction):
            if id(a) in seen or a.isSeparator() or isinstance(a, QWidgetAction) or a.menu() is not None:
                continue
            par = a.parent()
            if par is not self and not isinstance(par, QMenu):     # z. B. Leisten-Schalter, Felder in Dialogen
                continue
            if isinstance(par, QMenu) and id(a) not in paths:      # Einträge namenloser Hilfsmenüs
                continue
            seen.add(id(a))
            title, _k = pal.split_text(a.text())
            if not title or title in ("?",):
                title = (a.toolTip() or "").split("(")[0].strip() if title == "?" else title
            if not title:
                continue
            cid = a.property("pv_cid") or attr.get(id(a)) or ("t:" + pal.norm(title))
            if cid in used:
                continue
            used.add(cid)
            out.append((cid, a, title, paths.get(id(a), "Werkzeugleiste")))
        return out

    def _apply_shortcuts(self):
        """Eigene Kürzel aus den Einstellungen anwenden (Standard je Aktion beim ersten Mal gemerkt)."""
        from . import palette as pal
        over = dict(getattr(self.settings, "shortcuts", None) or {})
        for cid, a, _t, _p in self._cmd_actions():
            if a.property("pv_default") is None:
                a.setProperty("pv_default", pal.portable(a.shortcuts()))
            dflt = pal.parse(a.property("pv_default"))
            if cid in over:
                v = over[cid]
                a.setShortcuts([] if v == "-" else pal.parse(v))
            else:
                a.setShortcuts(dflt)

    def edit_shortcuts(self):
        from . import palette as pal
        self._apply_shortcuts()                     # Standardwerte sicher gemerkt
        rows = []
        for cid, a, title, path in sorted(self._cmd_actions(), key=lambda r: (r[3], pal.norm(r[2]))):
            rows.append((cid, title, path, pal.parse(a.property("pv_default")), list(a.shortcuts())))
        dlg = pal.ShortcutDialog(rows, self)
        if dlg.exec() != QDialog.Accepted:
            return
        self.settings.shortcuts = dlg.result_map()
        self.settings.save()
        self._apply_shortcuts()
        n = len(self.settings.shortcuts)
        self.statusBar().showMessage(f"Tastenkürzel übernommen ({n} eigene Belegung(en))", 6000)

    def _ctx_entries(self, keep):
        """Einträge des Rechtsklickmenüs zur aktuellen Auswahl (Objekte, Schneidekonturen, Seite). Die Menüs werden
        aufgebaut, aber nicht angezeigt (QMenu des Moduls vorübergehend durch eine Unterklasse ersetzt); keep hält sie
        am Leben."""
        from . import palette as pal
        if not self.doc:
            return []
        cv = self.active if self.active in (self.canvas, self.canvas2) else self.canvas
        caught = []
        g = globals()
        orig = g["QMenu"]

        class _CapMenu(orig):                       # Menü aufbauen, aber nicht zeigen
            def exec(self, *a, **k):
                caught.append(self)
                return None
        groups = []
        g["QMenu"] = _CapMenu
        try:
            from PySide6.QtCore import QPoint
            gp = cv.viewport().mapToGlobal(QPoint(10, 10))
            try:
                if cv.cut_selection() is not None:
                    n0 = len(caught)
                    self._cut_menu(cv, gp)
                    groups.append(("Schneidekontur", caught[n0:]))
                elif cv.obj_selection() is not None:
                    n0 = len(caught)
                    self._obj_menu(cv, gp)
                    groups.append(("Objekt", caught[n0:]))
            except Exception:
                pass
            try:
                i = cv.single_index if cv.mode == "single" else cv.current()
                if 0 <= i < len(self.doc.pages):
                    n0 = len(caught)
                    self._page_menu(i, gp, from_view=True)
                    groups.append(("Seite", caught[n0:]))
            except Exception:
                pass
        finally:
            g["QMenu"] = orig
        keep.extend(caught)
        out = []

        def walk(menu, path, first):
            for k, a in enumerate(menu.actions()):
                if a.isSeparator():
                    continue
                if a.menu() is not None:
                    walk(a.menu(), path + " › " + pal.split_text(a.menu().title())[0], False)
                    continue
                t, keys = pal.split_text(a.text())
                if not t or (first and k == 0 and not a.isEnabled()):
                    continue
                out.append((a, t, path, keys))
        for name, ms in groups:
            for m in ms[:1]:
                walk(m, "Rechtsklick › " + name, True)
        return out

    def command_palette(self):
        from . import palette as pal
        self._apply_shortcuts()
        keep = []
        entries, seen = [], set()
        for a, t, path, keys in self._ctx_entries(keep):
            if id(a) in seen:
                continue
            seen.add(id(a))
            entries.append(pal.Entry(t, path, keys, a.isEnabled(), a.toolTip() if a.toolTip() != t else "",
                                     a.trigger))
        for cid, a, t, path in self._cmd_actions():
            if id(a) in seen:
                continue
            seen.add(id(a))
            en = a.isEnabled() and (a.parent() is self or a.isVisible() or a.associatedObjects())
            tip = a.toolTip() if a.toolTip() and pal.norm(a.toolTip()) != pal.norm(t) else ""
            entries.append(pal.Entry(t, path, pal.seq_text(a.shortcuts()), bool(en), tip, a.trigger, cid))
        dlg = pal.CommandPalette(entries, self)
        ok = dlg.exec() == QDialog.Accepted and dlg.chosen is not None
        if ok:
            fn = dlg.chosen.run
            QTimer.singleShot(0, lambda: (fn(), keep.clear()))
        else:
            keep.clear()

    def open_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if not dlg.exec():
            return
        dlg.apply()
        recolor.set_cut_default(self.settings.cut_spot)
        recolor.set_flex_default(getattr(self.settings, "cut_flex_spot", "Thru-cut"))
        outl.set_extra_cut([getattr(self.settings, "weed_spot", "WeedLine")])     # 333
        from . import finishgen as _fg
        dpi_old = _fg.DPI[0]
        _fg.set_dpi(getattr(self.settings, "finish_dpi", 300))
        if self.doc and dpi_old != _fg.DPI[0]:
            try:
                self.doc._apply_rules()
                self._reset_renders()
            except Exception:
                pass
        from . import document as _docmod
        grow_old = _docmod.EXPAND_MEDIA
        _docmod.EXPAND_MEDIA = bool(getattr(self.settings, "bleed_grow_media", True))
        regrow = False
        if self.doc and grow_old != _docmod.EXPAND_MEDIA:   # Anzeige-Kopie mit/ohne erweiterte Seite (Punkt 134)
            try:
                regrow = bool(self.doc._apply_rules())
            except Exception:
                pass
        self.osk.enabled = self.settings.touch_keyboard
        self.dark, self.colors = apply_app_theme(self.settings.theme)
        self._refresh_icons()
        self._apply_canvas_bg()
        self._configure_color()
        self._update_color_status()
        self.thumb_cache.clear()
        if self.doc:
            for c in (self.canvas, self.canvas2):
                for it in c.items:
                    it.release()
                c.schedule()
            self._fill_thumbs(self.thumbs.selected_uids())
            if regrow:
                self._after_change(select_uids=self.thumbs.selected_uids(), follow=False, keep_view=True)

    def _on_canvas_drop(self, files):
        if self.doc is None:
            self._insert_files(files, 0)
        else:
            self.open_file(files[0])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls()
                 if svgdoc.is_openable(u.toLocalFile())]
        if files:
            self._on_canvas_drop(files)

    def _wrap_toolbars(self):
        """Werkzeugleiste zweizeilig, wenn das Fenster (z. B. im Hochformat) zu schmal ist."""
        if not hasattr(self, "tb2") or not self.tb.isVisible():
            return
        need = self.tb.sizeHint().width() + self.tb2.sizeHint().width() + 8
        broken = self.width() < need
        if broken != self._tb_broken:
            if broken:
                self.insertToolBarBreak(self.tb2)
            else:
                self.removeToolBarBreak(self.tb2)
            self._tb_broken = broken

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._wrap_toolbars()
        if hasattr(self, "st_color"):
            self._fit_color_status()
        k = getattr(self, "kiosk", None)
        if k is not None and k.bar.isVisible():
            k.bar.place()

    def closeEvent(self, e):
        if not self._confirm_discard():
            e.ignore()
            return
        self._remember_layout()                      # 327
        self.settings.save()
        self.worker.stop()
        self.outlines.stop()
        self.cutlines.stop()
        if self.doc is not None:
            self._old_temps += self.doc.temp_files()
        for p in self._old_temps:
            try:
                os.remove(p)
            except OSError:
                pass
        e.accept()


def _disable_press_and_hold(win):
    """Windows-Geste „Gedrückt halten = Rechtsklick“ für dieses Fenster abschalten – PrimeView
    wertet langes Drücken selbst aus (Menü bzw. Umsortieren)."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        name = "MicrosoftTabletPenServiceProperty"
        TABLET_DISABLE_PRESSANDHOLD = 0x00000001
        k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
        k32.GlobalAddAtomW.argtypes = [ctypes.c_wchar_p]
        u32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
        atom = k32.GlobalAddAtomW(name)
        u32.SetPropW(ctypes.c_void_p(int(win.winId())), name,
                     ctypes.c_void_p(TABLET_DISABLE_PRESSANDHOLD))
        if atom:
            k32.GlobalDeleteAtom(atom)
    except Exception:
        pass


def _clean_pf_file(path, invisible=True, pf=True):
    """Übergabe an PrintFactory Layout: Flächen, Konturen und Text mit Deckkraft 0 (z. B. Canva-Link-/Alt-Text-
    Flächen, unsichtbare Textkopien unter Schrift mit Schatten) und einen RGB-Output-Intent (PDF/A-sRGB aus Canva)
    aus der temporären Datei entfernen. Sonst bleibt der Inhalt unverändert. Rückgabe: (Objekte, Output Intents)."""
    import pikepdf
    from .corel import remove_invisible, remove_rgb_output_intent
    with pikepdf.open(path) as pdf:
        n = remove_invisible(pdf) if invisible else 0
        oi = remove_rgb_output_intent(pdf) if pf else 0
        if not n and not oi:
            return 0, 0
        tmp = path + ".tmp"
        pdf.save(tmp)
    os.replace(tmp, path)
    return n, oi


def _clean_old_temp():
    """Temporäre Dateien aus der Zeit vor der Umbenennung (%TEMP%\\PageView) entfernen."""
    import shutil
    import tempfile
    shutil.rmtree(os.path.join(tempfile.gettempdir(), "PageView"), ignore_errors=True)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    if w.restore_window():                       # 327: Fenster wie zuletzt
        w.show()
    else:
        w.showMaximized()
    QTimer.singleShot(0, w.restore_dock_widths)
    QTimer.singleShot(300, w.restore_dock_widths)
    _disable_press_and_hold(w)
    QTimer.singleShot(2000, cleanup_temp)
    QTimer.singleShot(3000, _clean_old_temp)
    QTimer.singleShot(4000, svgdoc.cleanup)
    QTimer.singleShot(4500, aidoc.cleanup)
    QTimer.singleShot(5500, slim.cleanup)
    QTimer.singleShot(5000, imagedoc.cleanup)
    args = [a for a in sys.argv[1:] if svgdoc.is_openable(a) and os.path.isfile(a)]
    if args:
        QTimer.singleShot(0, lambda: w.open_file(args[0]))
    else:
        w._update_page_status()
    sys.exit(app.exec())


def _with_alpha(rgb, alpha, cell=8):
    """Punkt 266: RGB-Vorschau (uint8 h × w × 3) mit Transparenz (float 0–1, beliebige Größe) vor Schachbrett – so
    zeigt „Bild bearbeiten“ das Bild mit seiner aktuellen Freistellung. Ohne Transparenz unverändert."""
    if alpha is None or rgb is None:
        return rgb
    import numpy as np
    h, w = rgb.shape[:2]
    a = alpha
    if a.shape[:2] != (h, w):
        from PIL import Image
        a = np.asarray(Image.fromarray(np.ascontiguousarray(a, dtype=np.float32)).resize((w, h), Image.BILINEAR),
                       dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    chk = np.where(((yy // cell + xx // cell) % 2) == 0, 255, 214).astype(np.float32)[..., None]
    a3 = np.clip(a, 0.0, 1.0)[..., None]
    out = rgb[..., :3].astype(np.float32) * a3 + chk * (1.0 - a3)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)
