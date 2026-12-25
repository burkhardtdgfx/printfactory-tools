"""ArgyllCal – Hauptfenster."""
import html
import os
import sys
import time
from datetime import datetime

from PySide6.QtCore import Qt, QSize, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QFont, QGuiApplication,
                           QIcon, QKeySequence)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                               QPlainTextEdit, QRadioButton, QScrollArea, QSizePolicy, QSpinBox,
                               QSplitter, QTextBrowser, QToolBar, QToolButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import APP_NAME, __version__
from . import argyll, wincolor
from .pf_style import apply_app_theme
from .runner import INTERACTIVE, STEPS, STEP_IDS, Job, Runner
from .settings import Settings, DEFAULT_STEPS

STATE_TEXT = {"run": "läuft", "ok": "OK", "err": "Fehler", "cancel": "abgebrochen",
              "skip": "nicht ausgeführt", "idle": "", "off": "–"}
CREATES = {1: ".cal", 2: ".ti1", 3: ".ti3"}


def app_icon():
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))):
        if base:
            for p in (os.path.join(base, "argyllcal", "icon.png"),
                      os.path.join(base, "icon.png")):
                if os.path.isfile(p):
                    return QIcon(p)
    return QIcon()


def _hide_spin_buttons(sp, width=84):
    """Pfeiltasten ausblenden wie in PageView (Mausrad und Pfeiltasten gehen weiter)."""
    sp.setStyleSheet("QSpinBox { padding: 3px 6px; }"
                     "QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }"
                     "QSpinBox::up-arrow, QSpinBox::down-arrow { image: none; width: 0; height: 0; }")
    sp.setFixedWidth(width)


def new_name():
    host = argyll.safe_name(os.environ.get("COMPUTERNAME", "") or "Monitor")
    return f"{host}_{datetime.now():%Y-%m-%d_%H%M}"


def _mmss(sec):
    sec = max(0, int(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


class ProbeThread(QThread):
    """dispcal -? im Hintergrund (Anzeigen und Messgeräte auflisten dauert einige Sekunden)."""
    done = Signal(object)

    def __init__(self, bin_dir, parent=None):
        super().__init__(parent)
        self.bin_dir = bin_dir

    def run(self):
        self.done.emit(argyll.probe(self.bin_dir))


HELP_HTML = """
<h3>ArgyllCal</h3>
<p>Kalibriert und profiliert Bildschirme mit <b>ArgyllCMS</b> – ohne DisplayCAL. Gedacht für Rechner,
auf denen DisplayCAL mit <i>AttachConsole … Unzulässige Funktion</i> abbricht (Windows-Build 26300).</p>

<h4>Ablauf</h4>
<ol>
<li><b>Kalibrieren</b> (dispcal): Weißpunkt und Tonwertkurve, ohne Justage am Monitor → <tt>NAME.cal</tt></li>
<li><b>Messfelder erzeugen</b> (targen) → <tt>NAME.ti1</tt></li>
<li><b>Messen</b> (dispread) mit geladener Kalibrierung → <tt>NAME.ti3</tt></li>
<li><b>Profil berechnen</b> (colprof). „XYZ-LUT + Matrix“ wie DisplayCAL: LUT- und Matrixprofil aus
denselben Messdaten, die Matrix-Tags kommen ins LUT-Profil. Ein reines LUT-Profil zeigt Windows nicht an.
<tt>NAME_matrix.icm</tt> bleibt als reines Matrixprofil erhalten.</li>
<li><b>Profil prüfen</b> (profcheck): Profil gegen die Messdaten, ΔE00 Mittel und Maximum</li>
<li><b>Installieren</b>: über die Windows-Farbverwaltung (Administratorabfrage), der Anzeige als Standard
zuordnen, Kalibrierung laden</li>
</ol>
<p>Schritt 1 und 3 öffnen ein <b>Konsolenfenster</b>. Dort fordert Argyll dazu auf, das Messgerät auf die
weiße Kachel bzw. auf das Messfeld zu setzen – jeweils mit einer Taste bestätigen. Die Kachelkalibrierung
kommt in Schritt 1 und in Schritt 3, das ist normal. Alle anderen Schritte laufen ohne Fenster, ihre Ausgabe
steht im Protokoll.</p>

<h4>Einzelne Schritte wiederholen</h4>
<p>Haken in der Ablaufliste setzen oder eine Vorauswahl wählen („Ab Profil“ = 4–6). Unter „Messung“ die
vorhandene Messung aus der Liste wählen. Sind die Schritte 1–3 abgewählt, wird automatisch die neueste
Messung mit Messdaten gewählt.</p>

<h4>Vor dem Messen</h4>
<ul>
<li>Bildschirm mindestens 30 Minuten warmlaufen lassen, Helligkeit fest einstellen</li>
<li>Netzteil anschließen; adaptive bzw. inhaltsabhängige Helligkeit und Energiesparmodus aus</li>
<li>Windows Auto Color Management und HDR aus (bei eingebauten Displays danach neu starten)</li>
<li>Touchscreen im Geräte-Manager deaktivieren (das Messgerät liegt auf dem Display)</li>
<li>DisplayCAL schließen (der DisplayCAL Profile Loader darf laufen)</li>
</ul>
<p>Während des Ablaufs verhindert das Programm Standby und Abschalten des Bildschirms.</p>

<h4>Dateien</h4>
<p>Alles liegt im Ausgabeordner (Standard <tt>C:\\Monitorprofile</tt>), je Lauf ein Protokoll
<tt>NAME_log.txt</tt>. Einstellungen: <tt>%APPDATA%\\ArgyllCal\\settings.json</tt>.</p>

<h4>Tastatur</h4>
<p>F5 Start · F1 Hilfe · Strg+N neuer Name · Strg+O Ausgabeordner öffnen</p>
"""


class HelpDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} {__version__} – Hilfe")
        self.resize(640, 640)
        lay = QVBoxLayout(self)
        tb = QTextBrowser()
        tb.setHtml(HELP_HTML)
        tb.setOpenExternalLinks(True)
        lay.addWidget(tb)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.dark, self.colors = apply_app_theme(self.settings.theme)
        self.setWindowIcon(app_icon())
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1180, 800)
        self.runner = None
        self.probe_thread = None
        self.probe = None
        self._step_start = {}
        self._running_step = None
        self._in_console = False
        self._hint_blocking = False

        self._build_toolbar()
        self._build_central()
        self._build_status()
        self._load_settings()

        self.tick = QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self._on_tick)

        self._log("%s %s bereit." % (APP_NAME, __version__), "head")
        QTimer.singleShot(0, self._start_probe)

    # =====================================================================
    # Aufbau
    # =====================================================================
    def _build_toolbar(self):
        tb = QToolBar("Werkzeuge")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        self.tb = tb

        self.a_open_dir = QAction("Ausgabeordner öffnen", self)
        self.a_open_dir.setShortcut(QKeySequence("Ctrl+O"))
        self.a_open_dir.triggered.connect(self.open_out_dir)
        self.addAction(self.a_open_dir)
        self.a_open_log = QAction("Protokoll der Messung öffnen", self)
        self.a_open_log.triggered.connect(self.open_log_file)
        self.a_colorcpl = QAction("Windows-Farbverwaltung öffnen", self)
        self.a_colorcpl.triggered.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(os.path.join(os.environ.get("SystemRoot", "C:\\Windows"),
                                            "System32", "colorcpl.exe"))))
        self.a_quit = QAction("Beenden", self)
        self.a_quit.setShortcut(QKeySequence("Ctrl+Q"))
        self.a_quit.triggered.connect(self.close)
        self.addAction(self.a_quit)

        m = QMenu(self)
        m.addAction(self.a_open_dir)
        m.addAction(self.a_open_log)
        m.addAction(self.a_colorcpl)
        m.addSeparator()
        dm = m.addMenu("Design")
        self.theme_group = QActionGroup(self)
        for key, text in (("auto", "Wie Windows"), ("light", "Hell"), ("dark", "Dunkel")):
            a = QAction(text, self, checkable=True)
            a.setData(key)
            a.setChecked(self.settings.theme == key)
            self.theme_group.addAction(a)
            dm.addAction(a)
        self.theme_group.triggered.connect(self._set_theme)
        m.addSeparator()
        m.addAction(self.a_quit)
        b = QToolButton()
        b.setText("Datei ▾")
        b.setMenu(m)
        b.setPopupMode(QToolButton.InstantPopup)
        b.setToolTip("Ausgabeordner, Protokoll, Windows-Farbverwaltung, Design")
        tb.addWidget(b)
        tb.addSeparator()

        self.a_start = QAction("▶  Start", self)
        self.a_start.setShortcut(QKeySequence(Qt.Key_F5))
        self.a_start.setToolTip("Gewählte Schritte ausführen (F5)")
        self.a_start.triggered.connect(self.start)
        tb.addAction(self.a_start)
        self.a_cancel = QAction("Abbrechen", self)
        self.a_cancel.setToolTip("Laufenden Schritt beenden")
        self.a_cancel.setEnabled(False)
        self.a_cancel.triggered.connect(self.cancel)
        tb.addAction(self.a_cancel)
        tb.addSeparator()
        tb.addAction(self.a_open_dir)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.a_help = QAction("?", self)
        self.a_help.setShortcut(QKeySequence(Qt.Key_F1))
        self.a_help.setToolTip("Hilfe (F1)")
        self.a_help.triggered.connect(lambda: HelpDialog(self).exec())
        tb.addAction(self.a_help)
        w = tb.widgetForAction(self.a_help)
        if w is not None:
            w.setProperty("compact", True)
        w = tb.widgetForAction(self.a_start)
        if w is not None:
            f = w.font()
            f.setBold(True)
            w.setFont(f)

    def _group(self, title):
        g = QGroupBox(title)
        f = QFormLayout(g)
        f.setContentsMargins(12, 14, 12, 10)
        f.setHorizontalSpacing(10)
        f.setVerticalSpacing(7)
        f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        return g, f

    def _build_central(self):
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        self.split = split

        # ---- links: Einstellungen ---------------------------------------
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(12, 10, 10, 12)
        lay.setSpacing(10)

        g, f = self._group("Messung")
        row = QHBoxLayout()
        self.cb_name = QComboBox()
        self.cb_name.setEditable(True)
        self.cb_name.setInsertPolicy(QComboBox.NoInsert)
        self.cb_name.setToolTip("Name für Kalibrierung, Messdaten und Profil – oder eine vorhandene "
                                "Messung aus der Liste wählen")
        self.cb_name.currentTextChanged.connect(self._on_name)
        row.addWidget(self.cb_name, 1)
        b = QToolButton()
        b.setText("Neu")
        b.setToolTip("Neuen Namen mit Datum und Uhrzeit (Strg+N)")
        b.clicked.connect(self.new_measurement)
        row.addWidget(b)
        a = QAction(self)
        a.setShortcut(QKeySequence("Ctrl+N"))
        a.triggered.connect(self.new_measurement)
        self.addAction(a)
        f.addRow("Name", row)
        self.lb_exist = QLabel("")
        self.lb_exist.setObjectName("muted")
        f.addRow("", self.lb_exist)
        row = QHBoxLayout()
        self.ed_out = QLineEdit()
        self.ed_out.editingFinished.connect(self._fill_names)
        row.addWidget(self.ed_out, 1)
        b = QToolButton()
        b.setText("…")
        b.setToolTip("Ausgabeordner wählen")
        b.clicked.connect(self._pick_out)
        row.addWidget(b)
        f.addRow("Ordner", row)
        lay.addWidget(g)

        g, f = self._group("Anzeige und Messgerät")
        self.cb_display = QComboBox()
        self.cb_display.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_display.setMinimumContentsLength(18)
        f.addRow("Anzeige", self.cb_display)
        row = QHBoxLayout()
        self.cb_inst = QComboBox()
        self.cb_inst.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_inst.setMinimumContentsLength(14)
        row.addWidget(self.cb_inst, 1)
        self.btn_probe = QToolButton()
        self.btn_probe.setText("↻")
        self.btn_probe.setToolTip("Anzeigen und Messgeräte neu suchen (z. B. nach dem Anstecken)")
        self.btn_probe.clicked.connect(self._start_probe)
        row.addWidget(self.btn_probe)
        f.addRow("Messgerät", row)
        self.cb_patch = QComboBox()
        for p in argyll.PATCH_SIZES:
            self.cb_patch.addItem(p.replace(".", ","), p)
        self.cb_patch.setToolTip("Größe des Messfelds (Argyll -P, 1,0 = Standard)")
        f.addRow("Messfeldgröße", self.cb_patch)
        self.chk_hires = QCheckBox("HiRes-Spektralmodus (-H)")
        self.chk_hires.setToolTip("Feinere spektrale Auflösung (i1Pro) – günstig für OLED")
        f.addRow("", self.chk_hires)
        self.chk_wdrift = QCheckBox("Weißluminanz-Drift-Kompensation")
        self.chk_wdrift.setToolTip("Für OLED und Displays mit inhaltsabhängiger Helligkeit (-Iw)")
        f.addRow("", self.chk_wdrift)
        self.chk_bdrift = QCheckBox("Schwarz-Drift-Kompensation")
        self.chk_bdrift.setToolTip("Für Spektrometer im Kontaktmodus auf Displays mit stabilem "
                                   "Schwarz (-Ib)")
        f.addRow("", self.chk_bdrift)
        lay.addWidget(g)

        g, f = self._group("Kalibrierung")
        row = QHBoxLayout()
        self.rb_temp = QRadioButton("Tageslicht")
        self.sp_temp = QSpinBox()
        self.sp_temp.setRange(3000, 10000)
        self.sp_temp.setSingleStep(100)
        self.sp_temp.setSuffix(" K")
        _hide_spin_buttons(self.sp_temp)
        self.rb_native = QRadioButton("nativ")
        bg = QButtonGroup(self)
        bg.addButton(self.rb_temp)
        bg.addButton(self.rb_native)
        self.rb_temp.toggled.connect(self.sp_temp.setEnabled)
        row.addWidget(self.rb_temp)
        row.addWidget(self.sp_temp)
        row.addSpacing(8)
        row.addWidget(self.rb_native)
        row.addStretch(1)
        f.addRow("Weißpunkt", row)
        self.cb_tone = QComboBox()
        for k, t in argyll.TONES:
            self.cb_tone.addItem(t, k)
        f.addRow("Tonwertkurve", self.cb_tone)
        self.cb_calq = QComboBox()
        for k, t in argyll.QUALITIES:
            self.cb_calq.addItem(t, k)
        f.addRow("Qualität", self.cb_calq)
        hint = QLabel("Helligkeit: nativ – vorher am Gerät fest einstellen")
        hint.setObjectName("muted")
        f.addRow("", hint)
        lay.addWidget(g)

        g, f = self._group("Profil")
        row = QHBoxLayout()
        self.sp_patches = QSpinBox()
        self.sp_patches.setRange(50, 5000)
        self.sp_patches.setSingleStep(50)
        _hide_spin_buttons(self.sp_patches)
        self.sp_patches.valueChanged.connect(self._update_duration)
        self.chk_hires.toggled.connect(self._update_duration)
        row.addWidget(self.sp_patches)
        row.addSpacing(8)
        self.lb_dur = QLabel("")
        self.lb_dur.setObjectName("muted")
        row.addWidget(self.lb_dur, 1)
        f.addRow("Messfelder", row)
        self.cb_ptype = QComboBox()
        for k, t in argyll.PROFILE_TYPES:
            self.cb_ptype.addItem(t, k)
        self.cb_ptype.setToolTip("XYZ-LUT + Matrix: genau und von Windows angenommen (empfohlen)\n"
                                 "Shaper + Matrix: einfacher, robuster, weniger genau")
        f.addRow("Profiltyp", self.cb_ptype)
        self.cb_profq = QComboBox()
        for k, t in argyll.QUALITIES:
            self.cb_profq.addItem(t, k)
        f.addRow("Qualität", self.cb_profq)
        lay.addWidget(g)

        g, f = self._group("ArgyllCMS")
        row = QHBoxLayout()
        self.ed_bin = QLineEdit()
        self.ed_bin.setPlaceholderText("bin-Ordner (enthält dispcal.exe)")
        self.ed_bin.editingFinished.connect(self._on_bin_edited)
        row.addWidget(self.ed_bin, 1)
        b = QToolButton()
        b.setText("…")
        b.setToolTip("bin-Ordner von ArgyllCMS wählen")
        b.clicked.connect(self._pick_bin)
        row.addWidget(b)
        f.addRow("Programme", row)
        self.lb_argyll = QLabel("")
        self.lb_argyll.setObjectName("muted")
        f.addRow("", self.lb_argyll)
        lay.addWidget(g)
        lay.addStretch(1)

        self.form = left
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setMinimumWidth(400)
        split.addWidget(scroll)

        # ---- rechts: Ablauf und Protokoll --------------------------------
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 10, 12, 12)
        rl.setSpacing(6)
        row = QHBoxLayout()
        lab = QLabel("ABLAUF")
        lab.setObjectName("sech")
        row.addWidget(lab)
        row.addStretch(1)
        for text, steps, tip in (("Alle", [1, 2, 3, 4, 5, 6], "Komplett: kalibrieren, messen, "
                                  "Profil, prüfen, installieren"),
                                 ("Ab Profil", [4, 5, 6], "Aus vorhandenen Messdaten neu "
                                  "berechnen, prüfen und installieren"),
                                 ("Nur installieren", [6], "Vorhandenes Profil installieren")):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, s=steps: self._set_steps(s))
            row.addWidget(b)
        rl.addLayout(row)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Schritt", "Status", "Ergebnis"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.NoSelection)
        self.tree.setFocusPolicy(Qt.NoFocus)
        self.tree.setStyleSheet("QTreeView::item { padding: 4px 2px; }")
        hv = self.tree.header()
        hv.setStretchLastSection(True)
        hv.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hv.setSectionResizeMode(1, QHeaderView.Fixed)
        hv.resizeSection(1, 130)
        self.step_items = {}
        for sid, title, desc in STEPS:
            it = QTreeWidgetItem([f"{sid}   {title}", "", ""])
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked)
            it.setToolTip(0, desc)
            self.tree.addTopLevelItem(it)
            self.step_items[sid] = it
        self.tree.itemChanged.connect(self._on_step_checked)
        rows = len(STEPS)
        self.tree.setFixedHeight(self.tree.sizeHintForRow(0) * rows +
                                 self.tree.header().sizeHint().height() + 6)
        rl.addWidget(self.tree)

        self.lb_hint = QLabel("")
        self.lb_hint.setWordWrap(True)
        self.lb_hint.setVisible(False)
        rl.addWidget(self.lb_hint)

        row = QHBoxLayout()
        lab = QLabel("PROTOKOLL")
        lab.setObjectName("sech")
        row.addWidget(lab)
        row.addStretch(1)
        b = QToolButton()
        b.setText("Leeren")
        b.setProperty("flat", True)
        b.clicked.connect(lambda: self.log.clear())
        row.addWidget(b)
        rl.addSpacing(4)
        rl.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(20000)
        font = QFont("Consolas")
        font.setStyleHint(QFont.Monospace)
        font.setPointSize(9)
        self.log.setFont(font)
        self.log.setFrameShape(QPlainTextEdit.StyledPanel)
        rl.addWidget(self.log, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        self.setCentralWidget(split)

    def _build_status(self):
        sb = self.statusBar()
        self.st_msg = QLabel("")
        self.st_dev = QLabel("")
        sb.addWidget(self.st_msg, 1)
        sb.addPermanentWidget(self.st_dev)

    # =====================================================================
    # Einstellungen
    # =====================================================================
    def _load_settings(self):
        s = self.settings
        self.ed_out.setText(s.out_dir)
        bin_dir = s.argyll_dir if argyll.is_bin(s.argyll_dir) else argyll.find_bin(s.argyll_dir)
        self.ed_bin.setText(bin_dir)
        self._select_data(self.cb_patch, s.patch_size)
        self.chk_hires.setChecked(s.hires)
        self.chk_wdrift.setChecked(s.drift_white)
        self.chk_bdrift.setChecked(s.drift_black)
        self.sp_temp.setValue(int(s.white_k))
        (self.rb_native if s.white_native else self.rb_temp).setChecked(True)
        self.sp_temp.setEnabled(not s.white_native)
        self._select_data(self.cb_tone, s.tone)
        self._select_data(self.cb_calq, s.cal_quality)
        self.sp_patches.setValue(int(s.patches))
        self._select_data(self.cb_ptype, s.profile_type)
        self._select_data(self.cb_profq, s.profile_quality)
        self._fill_numbers(self.cb_display, s.display)
        self._fill_numbers(self.cb_inst, s.instrument)
        self._set_steps([x for x in s.steps if x in STEP_IDS] or DEFAULT_STEPS, quiet=True)
        self._fill_names()
        name = s.last_name if s.last_name and argyll.existing(s.out_dir, s.last_name) else ""
        self.cb_name.setEditText(name or new_name())
        if len(s.splitter) == 2:
            self.split.setSizes([int(x) for x in s.splitter])
        else:
            self.split.setSizes([430, 750])
        self._update_duration()
        self._update_argyll_label()

    def _collect_settings(self):
        s = self.settings
        s.out_dir = self.ed_out.text().strip()
        s.argyll_dir = self.ed_bin.text().strip()
        s.display = int(self.cb_display.currentData() or 1)
        s.instrument = int(self.cb_inst.currentData() or 1)
        s.patch_size = self.cb_patch.currentData()
        s.hires = self.chk_hires.isChecked()
        s.drift_white = self.chk_wdrift.isChecked()
        s.drift_black = self.chk_bdrift.isChecked()
        s.white_native = self.rb_native.isChecked()
        s.white_k = self.sp_temp.value()
        s.tone = self.cb_tone.currentData()
        s.cal_quality = self.cb_calq.currentData()
        s.patches = self.sp_patches.value()
        s.profile_type = self.cb_ptype.currentData()
        s.profile_quality = self.cb_profq.currentData()
        s.steps = self._checked_steps()
        s.last_name = self.cb_name.currentText().strip()
        s.splitter = self.split.sizes()

    @staticmethod
    def _select_data(cb, value):
        i = cb.findData(value)
        if i >= 0:
            cb.setCurrentIndex(i)

    @staticmethod
    def _fill_numbers(cb, current):
        cb.clear()
        for n in range(1, 5):
            cb.addItem(str(n), n)
        i = cb.findData(int(current or 1))
        cb.setCurrentIndex(max(0, i))

    def _set_theme(self, act):
        self.settings.theme = act.data()
        self.dark, self.colors = apply_app_theme(self.settings.theme)
        self.settings.save()
        self._refresh_hint()

    # =====================================================================
    # ArgyllCMS / Geräte
    # =====================================================================
    def _pick_bin(self):
        d = QFileDialog.getExistingDirectory(self, "bin-Ordner von ArgyllCMS wählen",
                                             self.ed_bin.text() or os.environ.get("ProgramFiles", ""))
        if d:
            if not argyll.is_bin(d) and argyll.is_bin(os.path.join(d, "bin")):
                d = os.path.join(d, "bin")
            self.ed_bin.setText(os.path.normpath(d))
            self._on_bin_edited()

    def _on_bin_edited(self):
        self._update_argyll_label()
        if argyll.is_bin(self.ed_bin.text().strip()):
            self.settings.argyll_dir = self.ed_bin.text().strip()
            self.settings.save()
            self._start_probe()

    def _update_argyll_label(self, version=""):
        d = self.ed_bin.text().strip()
        if not argyll.is_bin(d):
            self.lb_argyll.setText("<span style='color:%s'>dispcal.exe nicht gefunden</span>"
                                   % self.colors["err"])
        elif version:
            self.lb_argyll.setText(f"ArgyllCMS {version}")
        else:
            self.lb_argyll.setText("ArgyllCMS gefunden")

    def _start_probe(self):
        d = self.ed_bin.text().strip()
        if not argyll.is_bin(d) or (self.probe_thread and self.probe_thread.isRunning()):
            return
        if self.runner and self.runner.isRunning():
            return
        self.btn_probe.setEnabled(False)
        self.st_msg.setText("Suche Anzeigen und Messgeräte …")
        self.probe_thread = ProbeThread(d, self)
        self.probe_thread.done.connect(self._on_probe)
        self.probe_thread.start()

    def _on_probe(self, p):
        self.btn_probe.setEnabled(True)
        self.probe = p
        if p.error:
            self.st_msg.setText(f"Geräte konnten nicht abgefragt werden: {p.error}")
            self._log(f"dispcal -? : {p.error}", "warn")
            return
        self._update_argyll_label(p.version)
        cur_d = self.cb_display.currentData() or self.settings.display
        cur_i = self.cb_inst.currentData() or self.settings.instrument
        if p.displays:
            self.cb_display.clear()
            for n, desc in p.displays:
                self.cb_display.addItem(f"{n} · {argyll.short_display(desc)}", n)
                self.cb_display.setItemData(self.cb_display.count() - 1, desc, Qt.ToolTipRole)
            self.cb_display.setCurrentIndex(max(0, self.cb_display.findData(cur_d)))
        self.cb_inst.clear()
        if p.instruments:
            for n, desc in p.instruments:
                self.cb_inst.addItem(f"{n} · {argyll.short_instrument(desc)}", n)
                self.cb_inst.setItemData(self.cb_inst.count() - 1, desc, Qt.ToolTipRole)
            self.cb_inst.setCurrentIndex(max(0, self.cb_inst.findData(cur_i)))
        else:
            self.cb_inst.addItem("kein Messgerät erkannt", 1)
        inst = argyll.short_instrument(p.instruments[0][1]) if p.instruments else "kein Messgerät"
        self.st_dev.setText(f"ArgyllCMS {p.version or '?'}  ·  {inst}  ")
        self.st_msg.setText(f"{len(p.displays)} Anzeige(n), {len(p.instruments)} Messgerät(e) "
                            "gefunden" if p.displays or p.instruments else
                            "Keine Geräteliste von dispcal erhalten")
        self._log(f"ArgyllCMS {p.version}: " + ", ".join(
            [f"Anzeige {n}" for n, _ in p.displays] +
            [argyll.short_instrument(d) for _, d in p.instruments]) or "keine Geräte")

    def _gdi_for_display(self, n):
        if self.probe and self.probe.displays:
            for k, desc in self.probe.displays:
                if k == n and argyll.gdi_name(desc):
                    return argyll.gdi_name(desc)
        screens = QGuiApplication.screens()
        if 1 <= n <= len(screens):
            return screens[n - 1].name()
        return ""

    # =====================================================================
    # Namen / Ordner
    # =====================================================================
    def _pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "Ausgabeordner wählen", self.ed_out.text())
        if d:
            self.ed_out.setText(os.path.normpath(d))
            self._fill_names()

    def _fill_names(self):
        cur = self.cb_name.currentText()
        self.cb_name.blockSignals(True)
        self.cb_name.clear()
        for n in argyll.measurements(self.ed_out.text().strip()):
            self.cb_name.addItem(n)
        self.cb_name.setEditText(cur)
        self.cb_name.blockSignals(False)
        self._on_name(cur)

    def _on_name(self, text):
        ex = argyll.existing(self.ed_out.text().strip(), text.strip())
        self.lb_exist.setText(("Vorhanden: " + "  ".join(ex)) if ex else "neue Messung")
        self._refresh_hint()

    def new_measurement(self):
        self.cb_name.setEditText(new_name())
        if not any(s in self._checked_steps() for s in (1, 2, 3)):
            self._set_steps(DEFAULT_STEPS)

    def open_out_dir(self):
        d = self.ed_out.text().strip()
        if d and os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def open_log_file(self):
        p = os.path.join(self.ed_out.text().strip(), self.cb_name.currentText().strip() + "_log.txt")
        if os.path.isfile(p):
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        else:
            self.st_msg.setText("Zu dieser Messung gibt es noch kein Protokoll")

    def _update_duration(self):
        sec = self.sp_patches.value() * argyll.SEC_PER_PATCH[self.chk_hires.isChecked()]
        self.lb_dur.setText(f"Messdauer ca. {round(sec / 60)} min")

    # =====================================================================
    # Schritte
    # =====================================================================
    def _checked_steps(self):
        return [sid for sid, it in self.step_items.items() if it.checkState(0) == Qt.Checked]

    def _set_steps(self, steps, quiet=False):
        self.tree.blockSignals(True)
        for sid, it in self.step_items.items():
            it.setCheckState(0, Qt.Checked if sid in steps else Qt.Unchecked)
        self.tree.blockSignals(False)
        self._on_step_checked(None, 0, quiet=quiet)

    def _on_step_checked(self, _item, _col, quiet=False):
        steps = self._checked_steps()
        for sid, it in self.step_items.items():
            if sid not in steps and it.text(1) in ("", "–"):
                self._set_state(sid, "off", "")
            elif sid in steps and it.text(1) == "–":
                self._set_state(sid, "idle", "")
        # ohne Messen: automatisch die neueste vorhandene Messung wählen
        if steps and not any(s in steps for s in (1, 2, 3)):
            out, base = self.ed_out.text().strip(), self.cb_name.currentText().strip()
            need = ".ti3" if 4 in steps else ".icm"
            if need not in argyll.existing(out, base):
                for n in argyll.measurements(out):
                    if need in argyll.existing(out, n):
                        self.cb_name.setEditText(n)
                        if not quiet:
                            self.st_msg.setText(f"Neueste vorhandene Messung gewählt: {n}")
                        break
        self._refresh_hint()

    def _refresh_hint(self):
        """Hinweis unter der Ablaufliste, wenn Dateien für die gewählten Schritte fehlen."""
        if not hasattr(self, "step_items"):
            return
        steps = self._checked_steps()
        out, base = self.ed_out.text().strip(), self.cb_name.currentText().strip()
        ex = argyll.existing(out, base)
        msg = ""
        if 3 in steps and 2 not in steps and ".ti1" not in ex:
            msg = "Für „Messen“ fehlen die Messfelder (.ti1) – Schritt 2 mit auswählen."
        elif 4 in steps and 3 not in steps and ".ti3" not in ex:
            msg = "Für „Profil berechnen“ fehlen Messdaten (.ti3) – vorhandene Messung wählen."
        elif any(s in steps for s in (5, 6)) and 4 not in steps and ".icm" not in ex:
            msg = "Zu diesem Namen gibt es noch kein Profil (.icm)."
        if msg:
            self.lb_hint.setText(f"<span style='color:{self.colors['warn']}'>⚠ {msg}</span>")
        self.lb_hint.setVisible(bool(msg))
        self._hint_blocking = bool(msg)

    def _set_state(self, sid, state, detail):
        it = self.step_items[sid]
        self.tree.blockSignals(True)
        it.setText(1, STATE_TEXT.get(state, state))
        it.setText(2, detail)
        col = {"ok": self.colors["ok"], "err": self.colors["err"], "cancel": self.colors["warn"],
               "run": self.colors["head"], "skip": self.colors["muted"],
               "off": self.colors["muted"]}.get(state)
        brush = QColor(col) if col else self.palette().text().color()
        it.setForeground(1, brush)
        if state == "run":
            f = it.font(1)
            f.setBold(True)
            it.setFont(1, f)
        else:
            it.setFont(1, self.tree.font())
        self.tree.blockSignals(False)

    # =====================================================================
    # Protokoll
    # =====================================================================
    def _log(self, text, kind="info"):
        c = self.colors
        col = {"ok": c["ok"], "err": c["err"], "warn": c["warn"], "head": c["head"],
               "cmd": c["muted"], "out": c["muted"]}.get(kind)
        t = html.escape(f"{time.strftime('%H:%M:%S')}  {text}").replace("  ", "&nbsp;&nbsp;")
        if kind == "head":
            t = f"<b>{t}</b>"
        self.log.appendHtml(f"<span style='color:{col}'>{t}</span>" if col else t)

    # =====================================================================
    # Ablauf
    # =====================================================================
    def _job(self):
        s = self.settings
        base = argyll.safe_name(self.cb_name.currentText().strip())
        n = int(self.cb_display.currentData() or 1)
        return Job(bin_dir=s.argyll_dir, out_dir=s.out_dir, base=base, steps=s.steps,
                   display=n, instrument=int(self.cb_inst.currentData() or 1),
                   gdi=self._gdi_for_display(n), patch_size=s.patch_size, hires=s.hires,
                   drift_white=s.drift_white, drift_black=s.drift_black,
                   white_native=s.white_native, white_k=s.white_k, tone=s.tone,
                   cal_quality=s.cal_quality, patches=s.patches, profile_type=s.profile_type,
                   profile_quality=s.profile_quality, desc=base)

    def start(self):
        if self.runner and self.runner.isRunning():
            return
        self._collect_settings()
        s = self.settings
        if not argyll.is_bin(s.argyll_dir):
            QMessageBox.warning(self, APP_NAME, "ArgyllCMS wurde nicht gefunden.\n"
                                "Bitte unter „ArgyllCMS“ den bin-Ordner wählen (enthält dispcal.exe).")
            return
        base = argyll.safe_name(self.cb_name.currentText().strip())
        if not base:
            QMessageBox.warning(self, APP_NAME, "Bitte einen Namen für die Messung eingeben.")
            return
        if base != self.cb_name.currentText().strip():
            self.cb_name.setEditText(base)
        if not s.out_dir:
            QMessageBox.warning(self, APP_NAME, "Bitte einen Ausgabeordner wählen.")
            return
        try:
            os.makedirs(s.out_dir, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Ausgabeordner kann nicht angelegt werden:\n{e}")
            return
        steps = s.steps
        if not steps:
            return
        self._refresh_hint()
        if self._hint_blocking:
            QMessageBox.warning(self, APP_NAME, self.lb_hint.text().split("⚠ ", 1)[-1]
                                .replace("</span>", ""))
            return

        ex = argyll.existing(s.out_dir, base)
        over = [CREATES[k] for k in (1, 2, 3) if k in steps and CREATES[k] in ex]
        if over:
            r = QMessageBox.question(
                self, APP_NAME, f"Für „{base}“ gibt es bereits {' '.join(over)}.\n"
                "Diese Dateien werden überschrieben. Fortfahren?\n\n"
                "Für eine neue Messung „Neu“ klicken.", QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No)
            if r != QMessageBox.Yes:
                return

        if any(k in steps for k in INTERACTIVE):
            run = wincolor.running(["DisplayCAL.exe", "dispcal.exe", "dispread.exe"])
            warn = ("\n\nACHTUNG: Es läuft noch " + ", ".join(run) + " – bitte vorher schließen."
                    if run else "")
            mins = round(s.patches * argyll.SEC_PER_PATCH[s.hires] / 60) if 3 in steps else 0
            msg = ("Vor dem Start bitte prüfen:\n\n"
                   "•  Bildschirm mind. 30 Minuten warmgelaufen\n"
                   "•  Helligkeit fest eingestellt, adaptive Helligkeit aus\n"
                   "•  Netzteil angeschlossen\n"
                   "•  Windows Auto Color Management und HDR aus\n"
                   "•  Touchscreen deaktiviert (Messgerät liegt auf dem Display)\n\n"
                   "In den Konsolenfenstern fordert Argyll dazu auf, das Messgerät auf die Kachel "
                   "bzw. auf das Messfeld zu setzen – jeweils mit einer Taste bestätigen."
                   + (f"\n\nMessdauer ca. {mins} min." if mins else "") + warn)
            box = QMessageBox(QMessageBox.Warning if run else QMessageBox.Information,
                              APP_NAME, msg, QMessageBox.Ok | QMessageBox.Cancel, self)
            box.button(QMessageBox.Ok).setText("Starten")
            box.button(QMessageBox.Cancel).setText("Abbrechen")
            if box.exec() != QMessageBox.Ok:
                return

        s.last_name = base
        s.save()
        for sid in STEP_IDS:
            self._set_state(sid, "idle" if sid in steps else "off", "")
        self._step_start.clear()
        self.runner = Runner(self._job(), self)
        self.runner.line.connect(self._log)
        self.runner.state.connect(self._on_state)
        self.runner.console.connect(self._on_console)
        self.runner.finished_run.connect(self._on_finished)
        self._set_running(True)
        self.runner.start()

    def cancel(self):
        if self.runner and self.runner.isRunning():
            self.a_cancel.setEnabled(False)
            self.st_msg.setText("Breche ab …")
            self.runner.cancel()

    def _set_running(self, on):
        self.a_start.setEnabled(not on)
        self.a_cancel.setEnabled(on)
        self.form.setEnabled(not on)
        self.tree.setEnabled(not on)
        self.btn_probe.setEnabled(not on)
        wincolor.keep_awake(on)
        if on:
            self.tick.start()
        else:
            self.tick.stop()
            self._running_step = None

    def _on_state(self, sid, state, detail):
        if state == "run":
            self._running_step = sid
            self._step_start[sid] = time.monotonic()
            self.st_msg.setText(f"Schritt {sid}: {dict((a, b) for a, b, _ in STEPS)[sid]} …")
        self._set_state(sid, state, detail)
        if state == "run":
            self._on_tick()

    def _on_console(self, on):
        self._in_console = on
        if on:
            self.st_msg.setText("Bitte im Konsolenfenster weiter: Messgerät auf die Kachel bzw. "
                                "das Messfeld setzen und mit einer Taste bestätigen")
        self._on_tick()

    def _on_tick(self):
        sid = self._running_step
        if not sid or sid not in self._step_start:
            return
        el = time.monotonic() - self._step_start[sid]
        txt = f"läuft {_mmss(el)}"
        it = self.step_items[sid]
        if sid == 3:
            total = self.settings.patches * argyll.SEC_PER_PATCH[self.settings.hires]
            rest = total - el
            it.setText(2, f"noch ca. {max(1, round(rest / 60))} min" if rest > 30
                       else "gleich fertig …")
        elif self._in_console and sid == 1:
            it.setText(2, "Konsolenfenster")
        self.tree.blockSignals(True)
        it.setText(1, txt)
        self.tree.blockSignals(False)

    def _on_finished(self, ok, cancelled):
        job = self.runner.job if self.runner else None
        self._set_running(False)
        self._fill_names()
        if cancelled:
            self.st_msg.setText("Abgebrochen.")
            return
        if not ok:
            self.st_msg.setText("Mit Fehler beendet – siehe Protokoll.")
            return
        self.st_msg.setText("Fertig.")
        lines = [f"Fertig: {job.base}", "", f"Dateien in {job.out_dir}"]
        pc = job.extra.get("profcheck")
        if pc:
            de = [f"{v:.2f}".replace(".", ",") for v in pc]
            lines.insert(1, f"Profilprüfung: ΔE00 Ø {de[0]} · max {de[1]}")
        if 6 in job.steps:
            lines += ["", "Farbgemanagte Programme (Photoshop, ProofView, PrintFactory …) bitte neu "
                      "starten, damit sie das neue Monitorprofil verwenden."]
        QMessageBox.information(self, APP_NAME, "\n".join(lines))

    # =====================================================================
    # Schließen
    # =====================================================================
    def closeEvent(self, e):
        if self.runner and self.runner.isRunning():
            r = QMessageBox.question(self, APP_NAME, "Es läuft noch ein Schritt. Abbrechen und "
                                     "beenden?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.runner.cancel()
            self.runner.wait(5000)
        if self.probe_thread and self.probe_thread.isRunning():
            self.probe_thread.wait(3000)
        self._collect_settings()
        self.settings.save()
        wincolor.keep_awake(False)
        e.accept()


def main():
    # erhöhter Hilfsprozess für die Profil-Installation (siehe wincolor.install_elevated)
    if len(sys.argv) >= 3 and sys.argv[1] == "--install-profile":
        sys.exit(wincolor.install_direct(sys.argv[2]))
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ArgyllCal")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
