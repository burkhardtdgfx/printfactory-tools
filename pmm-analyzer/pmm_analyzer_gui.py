#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PMM-Analyzer GUI (Qt / PySide6)
===============================
Oberfläche im Stil von ProofView: Fusion-Style, helles/dunkles Design
(Standard: Systemeinstellung), Werkzeugleiste mit Datei / Referenz und den Ansichten
Ausgabe / 3D-Gamut / Linearisierung, Hauptbereich und Seitenleiste mit den Kerndaten.

Dateien: Datei > Öffnen (1 Datei = Einzelanalyse, 2 = Vergleich) oder per
Drag & Drop. Der HTML-Report wird bei "Report speichern unter" aus den bereits
berechneten Daten erzeugt (inkl. aktueller 3D-Ansicht) und im Browser geöffnet.

Diese Datei erwartet pmm_analyzer.py im selben Ordner.
"""

import base64
import html
import io
import json
import os
import re
import sys
import threading
import traceback
import webbrowser
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

os.environ.setdefault("QT_API", "pyside6")

from PySide6.QtCore import Qt, QObject, Signal, QEvent  # noqa: E402
from PySide6.QtGui import (QAction, QActionGroup, QColor, QCursor, QFont, QGuiApplication,  # noqa: E402
                           QIcon, QKeySequence, QPainter, QPalette, QPen, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox,  # noqa: E402
                               QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QSplitter, QSplitterHandle, QStackedWidget, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QTextEdit, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pmm_analyzer as core  # noqa: E402
import pmm_output  # noqa: E402
import certify_view  # noqa: E402
import laminat  # noqa: E402
import spot_rating  # noqa: E402
import monitor_color  # noqa: E402
import pf_certify  # noqa: E402
from pf_style import COLORS, apply_app_theme, system_is_dark  # noqa: E402

WIN = sys.platform == "win32"
MONO_FONT = "Consolas" if WIN else "DejaVu Sans Mono"

# Referenz-Auswahl: Anzeigename -> reference_space (None = keine / Datei)
REF_ITEMS = [("Keine Referenz", None), ("ISOcoated v2", "ISOcoated_v2"), ("sRGB", "sRGB"),
             ("AdobeRGB", "AdobeRGB"), ("Display P3", "DisplayP3")]
REF_FILE_LABEL = "ICC-Datei wählen…"

# Farben (aus ProofView uebernommen) fuer Log und Bereiche
# --------------------------------------------------------------------------
# Einstellungen
# --------------------------------------------------------------------------
def settings_path():
    if WIN:
        base = os.environ.get("APPDATA") or str(Path.home())
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "PMM-Analyzer" / "settings.json"


def load_settings():
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(data):
    try:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def run_captured(func, *args, **kwargs):
    """Führt func aus, fängt print()-Ausgaben und Exceptions als Text ab.
    Rückgabe: (ausgabe, fehlertext_oder_None, rueckgabewert)."""
    buf = io.StringIO()
    try:
        with redirect_stdout(buf), redirect_stderr(buf):
            value = func(*args, **kwargs)
        return buf.getvalue(), None, value
    except Exception:
        return buf.getvalue(), traceback.format_exc(), None


# --------------------------------------------------------------------------
# Theme (Palette wie ProofView)
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
class Bridge(QObject):
    analysis_done = Signal(object)
    report_done = Signal(object, object)


def _short(path, n=34):
    name = os.path.splitext(os.path.basename(path))[0]
    return name if len(name) <= n else name[:n - 1] + "…"


def _lab_txt(lab):
    if lab is None:
        return "–"
    return f"{lab[0]:.1f} / {lab[1]:+.1f} / {lab[2]:+.1f}"


def _prtr(profiles):
    return next((p for p in (profiles or []) if p.profile_class == "prtr"
                 and p.gamut_points_lab is not None), None)


TOUCH_ROTATE_DEG = 6.0      # 3D-Gamut: Grad je 120 Einheiten horizontalem Touchpad-Wischen (negativ = Richtung umkehren)
SPOT_OVER_DE = 4.0          # Filter 3D-Gamut: Messung ueber dE 4

_INK_ABBR = {"cyan": "C", "lightcyan": "LC", "magenta": "M", "lightmagenta": "LM",
             "yellow": "Y", "black": "K", "lightblack": "LK", "orange": "O", "red": "R"}


def _ink_abbr(name):
    """Tintenname -> Kuerzel (C/LC/M/LM/Y/K/LK/O/R); unbekannte Tinten behalten den Namen."""
    return _INK_ABBR.get(re.sub(r"[^a-z]", "", str(name).lower()), str(name))


HELP_HTML = """
<h2>PMM-Analyzer {version}</h2>
<p>PrintFactory-PMM-Dateien (Linearisierung und ICC-Profile) auswerten und vergleichen,
Certify-Reports einlesen. Zwei Dateien lassen sich als <b>A</b> und <b>B</b> vergleichen.</p>
<h3>Ansichten (Strg+1 … 4)</h3>
<table cellpadding="3">
<tr><td><b>Ausgabe</b></td><td>Analyse als strukturierte Tabellen (Kalibrierung, Profil-Varianten,
Sättigungspunkte, Solidfarben, Diagramme); Speichern als HTML-Report über Datei.</td></tr>
<tr><td><b>3D-Gamut</b></td><td>Farbraumvolumen und Hülle in Lab (glatt und schattiert aus den abgetasteten Geräteflächen des Profils, Tintensumme bis TotalInkLimit; „Darstellung der Hülle“ schaltet auf die konvexe Hülle bis 2.7 um). Maus: drehen (links), zoomen (rechts);
← → oder Touchpad (zwei Finger horizontal wischen) drehen um die Vertikalachse (Umschalt = fein). Spotfarben aus einem Certify-Report: Ring = Referenz,
Punkt = Messung, Raute = Profil-Vorhersage; Maus darüber = Werte und dE.</td></tr>
<tr><td><b>Linearisierung</b></td><td>Tonwert-, L*-Verlauf bzw. Dot-Gain-Korrektur (TonalCorrection aus der PMM) je Tintenkanal; Umschalter über dem Diagramm
(Tooltip erklärt die Darstellung). Kanäle einzeln ein-/ausblenden; A durchgezogen, B gestrichelt.</td></tr>
<tr><td><b>Zertifizierung</b></td><td>Certify-Report (PDF) neben die PMM legen: Kennzahlen, Felderliste mit
Referenz/Messung/ΔL/Δa/Δb/dE, Filter (z. B. Spotfarben außerhalb Farbraum), A/B-Vergleich, a*/b*-Diagramm (Strg+D). „Simulation“: erwartete Werte mit dem Kurvenvorschlag aus „Laminat“ als B neben dem laminierten Report A.</td></tr>
<tr><td><b>Laminat</b></td><td>Ziel: möglichst gute Annäherung des laminierten an den unlaminierten Druck (nur Prozessfelder, Spotfarben bleiben außen vor). Kurvenvorschlag (Master/C/M/Y/K, Vorwärtsmodell + Optimierung), Ziel = unlaminierter Report ohne Kurven; unter Linearisierung ▸ „Correction“ als Diagramm mit Wertetabelle. Ablauf: ① Report ohne Laminat laden, ② Report mit Laminat laden (Zuordnung nach Dateiname …_oL / …_mL, sonst Reihenfolge; „Mehr …“ = Tauschen und Ziel-Report), ③ Vorschlag prüfen, ④ „Simulation ansehen“. Zwei Certify-Reports derselben PMM (ohne / mit Laminat) wählen: Modell XYZ<sub>Laminat</sub> = τ·XYZ<sub>ohne</sub> + F je Kanal, Modellgüte, Zonentabelle nach Helligkeit, Diagramm ΔL*/Δb* und Einstufung je Feld (korrigierbar / Papierweiß-Grenze / Schwarzboden).</td></tr>
</table>
<h3>Datei und Einstellungen</h3>
<p>PMM-Dateien (.pmm/.zip) und Certify-PDFs lassen sich auch ins Fenster ziehen. Unter
<i>Datei → Einstellungen</i>: Erscheinungsbild (Hell/Dunkel/System), Monitorprofil für die
Farbfelder, Startordner für PMM und Reports, „Laminat-Funktionen anzeigen“ (aus: Reiter Laminat, Correction und Simulation sind ausgeblendet). Sind zwei PMMs geladen (A/B-Vergleich), ist der Reiter Laminat ausgegraut.</p>
<h3>Tasten</h3>
<table cellpadding="3">
<tr><td><b>Strg+O</b></td><td>PMM öffnen</td></tr>
<tr><td><b>Strg+N</b></td><td>Neu (Ausgangsstellung)</td></tr>
<tr><td><b>i</b> (Werkzeugleiste)</td><td>Erklärtexte ein-/ausblenden</td></tr>
<tr><td><b>Strg+1 … 5</b></td><td>Ausgabe / 3D-Gamut / Linearisierung / Zertifizierung / Laminat</td></tr>
<tr><td><b>Strg+D</b></td><td>Diagramm in der Zertifizierung ein-/ausblenden</td></tr>
<tr><td><b>F9</b></td><td>Seitenleiste ein-/ausklappen</td></tr>
<tr><td><b>F1</b></td><td>diese Hilfe</td></tr>
</table>
<h3>Hinweise</h3>
<p>dE im Certify-Report ist ΔE2000; die Profil-Vorhersage (Raute) rechnet Lab → Profil → Lab, relativ
farbmetrisch (B2A1/A2B1). Bewertung der Spotfarben wie in ProofView (gemeinsames Modul spot_rating):
ΔE00 Referenz ↔ Vorhersage unter 1 = im Farbraum, bis 3 = knapp außerhalb (erreichbar), darüber = außerhalb.
Tinten-Kürzel: C / LC / M / LM / Y / K / LK / O / R.</p>
"""


class _NumItem(QTableWidgetItem):
    """Tabellenzelle, die nach einem Zahlenwert (UserRole) statt nach dem Text sortiert."""

    def __lt__(self, other):
        a, b = self.data(Qt.UserRole), other.data(Qt.UserRole)
        try:
            return float(a) < float(b)
        except (TypeError, ValueError):
            return super().__lt__(other)


class _ThinHandle(QSplitterHandle):
    """Griff mit grossem Anfassbereich, aber nur einer duennen Trennlinie."""
    def paintEvent(self, _e):
        col = QApplication.instance().property("pf_border") or "#888888"
        p = QPainter(self)
        p.setPen(QPen(QColor(col), 1))
        r = self.rect()
        if self.orientation() == Qt.Horizontal:
            x = r.center().x(); p.drawLine(x, 0, x, r.height())
        else:
            y = r.center().y(); p.drawLine(0, y, r.width(), y)
        p.end()


class _ThinSplitter(QSplitter):
    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(7)
        self.setChildrenCollapsible(False)

    def createHandle(self):
        return _ThinHandle(self.orientation(), self)


class _OutlineDelegate(QStyledItemDelegate):
    """Ausgewaehlte Tabellenzeile: nur eine duenne Outline in der Akzentfarbe, keine Fuellung
    (die Farbfelder der Messwerte bleiben sichtbar)."""
    accent = QColor("#2b6cd4")

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        sel = bool(opt.state & QStyle.State_Selected)
        if sel:
            opt.state &= ~QStyle.State_Selected
            opt.state &= ~QStyle.State_HasFocus
        super().paint(painter, opt, index)
        if not sel:
            return
        painter.save()
        painter.setPen(QPen(self.accent, 2))      # 2 px: Linie liegt auf Zeilenkante, innen bündig
        r = option.rect
        x0, x1, y0, y1 = r.left() + 1, r.right(), r.top() + 1, r.bottom()
        painter.drawLine(x0 - 1, y0, x1 + 1, y0)
        painter.drawLine(x0 - 1, y1, x1 + 1, y1)
        if index.column() == 0:
            painter.drawLine(x0, y0, x0, y1)
        if index.column() == index.model().columnCount() - 1:
            painter.drawLine(x1, y0, x1, y1)
        painter.restore()


class _Host(QWidget):
    """Container, der beim Groessenwechsel ein Overlay neu positioniert."""
    def __init__(self, on_resize, parent=None):
        super().__init__(parent)
        self._on_resize = on_resize

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._on_resize()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.theme = self.settings.get("theme", "auto")
        self.show_hints = bool(self.settings.get("show_hints", True))   # Erklaertexte ein-/ausblenden („i“)
        self.show_lam = bool(self.settings.get("show_lam", True))       # Laminat-Funktionen anzeigen (2.7.6)
        self.gamut_style = self.settings.get("gamut_style", "gbd")      # 3D-Hülle: "gbd" (neu, ab 2.8.0) | "hull" (konvexe Hülle)
        if self.gamut_style not in ("gbd", "hull"):
            self.gamut_style = "gbd"
        self.last_dir = self.settings.get("last_dir", "")
        self.pmm_dir = self.settings.get("pmm_dir", "")       # fester Startordner PMM-Dateien
        self.report_dir = self.settings.get("report_dir", "")  # fester Startordner Certify-Reports
        self.recent = [p for p in self.settings.get("recent", []) if isinstance(p, str)][:8]
        self.ref_file = self.settings.get("reference_path", "")
        self.ref_space = self.settings.get("reference_space", "ISOcoated_v2")
        self.monitor = monitor_color.MonitorColor(self.settings.get("monitor_profile", ""))
        self.path_a = ""
        self.path_b = ""
        self.log_lines = []
        self.out_text = ""            # Analyse-Ausgabe (Konsolentext), wird strukturiert dargestellt
        self._out_dirty = False
        self.hidden_files = set()      # 'A'/'B': Tonwertkurven dieser Datei ausgeblendet
        self.file_checks = {}
        self.certs = {"A": [], "B": []}     # Certify-Reports je Slot (Liste von Report-Dicts)
        self._sim = None                    # Simulation (laminierter Report, simulierter Report) oder None
        self.cert_cur = {"A": 0, "B": 0}
        self.cert_filter = "all"
        self._dirty_3d = False        # Spotfarben/Reports haben sich seit dem letzten 3D-Zeichnen geaendert
        self._spot_hover = []         # Treffer fuer den Tooltip in der 3D-Ansicht
        self._spot_pred_cache = {}
        self._cert_rows = []
        self.canvas_z = None
        self._pending_certs = []
        self.analysis = None
        self.busy = False
        self.pending = False          # Änderung während laufender Analyse
        self.canvas = None
        self.colors = COLORS["dark"]
        self.dark = True
        self.bridge = Bridge()
        self.bridge.analysis_done.connect(self._on_analysis_done)
        self.bridge.report_done.connect(self._on_report_done)
        self.setAcceptDrops(True)
        self._set_icon()
        self._build_ui()
        self._build_menus()
        self.apply_theme(self.theme)
        geo = self.settings.get("geometry")
        if isinstance(geo, list) and len(geo) == 2:
            self.resize(int(geo[0]), int(geo[1]))
        else:
            self.resize(1200, 860)
        self._update_title()
        self._check_dependencies()
        self._show_welcome()
        self._render_sidebar()

    # ------------------------------------------------------------------
    def _set_icon(self):
        base = core._bundled_data_dir()
        for name in ("pmm_analyzer.ico", "pmm_analyzer_icon.png"):
            p = os.path.join(base, name)
            if os.path.isfile(p):
                self.setWindowIcon(QIcon(p))
                return

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Werkzeugleiste: Datei | Referenz | Ansicht ------------------
        tb = QFrame(); tb.setObjectName("toolbar")
        tl = QHBoxLayout(tb); tl.setContentsMargins(12, 8, 12, 8); tl.setSpacing(8)
        self.btn_file = self._menu_button("Datei  ▾")
        self.btn_ref = self._menu_button("Referenz  ▾")
        tl.addWidget(self.btn_file)
        tl.addWidget(self.btn_ref)
        self.tbsep = QFrame(); self.tbsep.setObjectName("tbsep")
        self.tbsep.setFixedWidth(1); self.tbsep.setFixedHeight(22)
        tl.addWidget(self.tbsep)
        self.btn_v_out = QToolButton(); self.btn_v_3d = QToolButton(); self.btn_v_curves = QToolButton()
        self.btn_v_cert = QToolButton(); self.btn_v_lam = QToolButton()
        for b in (self.btn_v_out, self.btn_v_3d, self.btn_v_curves, self.btn_v_cert, self.btn_v_lam):
            b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            b.setCursor(Qt.PointingHandCursor)
            tl.addWidget(b)
        tl.addStretch(1)
        self.btn_info = QToolButton(); self.btn_info.setText("i")
        self.btn_info.setCheckable(True); self.btn_info.setChecked(self.show_hints)
        self.btn_info.setToolTip("Erklärtexte ein-/ausblenden")
        self.btn_info.setCursor(Qt.PointingHandCursor)
        self.btn_info.setProperty("compact", True)
        self.btn_info.toggled.connect(self._set_hints)
        tl.addWidget(self.btn_info)
        self.btn_help = QToolButton(); self.btn_help.setText("?")
        self.btn_help.setToolTip("Info und Bedienung (F1)")
        self.btn_help.setCursor(Qt.PointingHandCursor)
        self.btn_help.setProperty("compact", True)
        self.btn_help.clicked.connect(self._show_help)
        tl.addWidget(self.btn_help)
        sc_help = QShortcut(QKeySequence(Qt.Key_F1), self)
        sc_help.activated.connect(self._show_help)
        root.addWidget(tb)

        # --- Hauptbereich + Seitenleiste ---------------------------------
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.stack = QStackedWidget()
        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setAcceptDrops(False)
        self.log.setLineWrapMode(QTextEdit.WidgetWidth)
        self.view3d = QWidget(); self.v3l = QVBoxLayout(self.view3d)
        self.v3l.setContentsMargins(0, 0, 0, 0)
        self.hint3d = QLabel("Noch keine Daten – Datei öffnen oder PMM ins Fenster ziehen.")
        self.hint3d.setAlignment(Qt.AlignCenter); self.hint3d.setObjectName("muted")
        self.v3l.addWidget(self.hint3d)
        self.viewc = QWidget(); self.vcl = QVBoxLayout(self.viewc)
        self.vcl.setContentsMargins(0, 0, 0, 0)
        self.curve_mode = "tone"
        self.curve_mode_bar = QWidget(); mb = QHBoxLayout(self.curve_mode_bar)
        mb.setContentsMargins(8, 6, 8, 0); mb.setSpacing(6)
        self.btn_mode_tone = QPushButton("Tonwert"); self.btn_mode_l = QPushButton("L*-Verlauf")
        self.btn_mode_dg = QPushButton("Dot Gain"); self.btn_mode_sim = QPushButton("Correction")
        grp = QButtonGroup(self); grp.setExclusive(True)
        for b_, m_ in ((self.btn_mode_tone, "tone"), (self.btn_mode_l, "lstar"), (self.btn_mode_dg, "dotgain"),
                       (self.btn_mode_sim, "sim")):
            if m_ == "dotgain":                     # Dot Gain / Simulation als eigene, abgesetzte Gruppe
                mb.addSpacing(22)
                self.cmsep = QFrame(); self.cmsep.setObjectName("cmsep")
                self.cmsep.setFixedWidth(1); self.cmsep.setFixedHeight(20)
                mb.addWidget(self.cmsep); mb.addSpacing(16)
            b_.setCheckable(True); b_.setChecked(m_ == "tone"); grp.addButton(b_)
            b_.clicked.connect(lambda _c=False, m=m_: self._set_curve_mode(m))
            mb.addWidget(b_)
        mb.addStretch(1)
        self.curve_mode_bar.setVisible(False)
        self.vcl.addWidget(self.curve_mode_bar)
        self.hintc = QLabel("Noch keine Daten – Datei öffnen oder PMM ins Fenster ziehen.")
        self.hintc.setAlignment(Qt.AlignCenter); self.hintc.setObjectName("muted")
        self.vcl.addWidget(self.hintc)
        self.canvas_c = None
        self._build_cert_view()
        self._build_lam_view()
        self.stack.addWidget(self.log); self.stack.addWidget(self.view3d)
        self.stack.addWidget(self.viewc); self.stack.addWidget(self.viewz)
        self.stack.addWidget(self.viewl)
        self.split.addWidget(self.stack)

        side = QFrame(); side.setObjectName("sidebar")
        sl = QVBoxLayout(side); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(0)
        shead = QFrame(); shl = QHBoxLayout(shead); shl.setContentsMargins(6, 4, 6, 0)
        shl.addStretch(1)
        self.btn_side_hide = QToolButton(); self.btn_side_hide.setText("▸")
        self.btn_side_hide.setProperty("flat", True); self.btn_side_hide.setProperty("compact", True)
        self.btn_side_hide.setToolTip("Seitenleiste ausblenden (F9)")
        self.btn_side_hide.setCursor(Qt.PointingHandCursor)
        self.btn_side_hide.clicked.connect(lambda: self.act_side.setChecked(False))
        shl.addWidget(self.btn_side_hide)
        sl.addWidget(shead)
        # fester (nicht scrollender) Bereich oben: 3D-Optionen
        self.opt3d = QWidget(); ol = QVBoxLayout(self.opt3d)
        ol.setContentsMargins(14, 6, 14, 8); ol.setSpacing(4)
        h = QLabel("3D-ANSICHT"); h.setObjectName("sech"); ol.addWidget(h)
        ol.addWidget(QLabel("Volumen (farbig):"))
        self.combo_vol = QComboBox(); ol.addWidget(self.combo_vol)
        ol.addWidget(QLabel("Hüllvolumen (transparent grau):"))
        self.combo_wire = QComboBox(); ol.addWidget(self.combo_wire)
        self.chk_trans = QCheckBox("Volumen halbtransparent"); ol.addWidget(self.chk_trans)
        ol.addWidget(QLabel("Darstellung der Hülle:"))
        self.combo_style = QComboBox()
        self.combo_style.addItem("Glatt, schattiert (Geräteflächen)", "gbd")
        self.combo_style.addItem("Konvexe Hülle (wie bis 2.7)", "hull")
        self.combo_style.setCurrentIndex(0 if self.gamut_style == "gbd" else 1)
        self.combo_style.setToolTip("Glatt, schattiert: Oberfläche aus den abgetasteten Geräteflächen des Profils (Tintensumme "
                                    "bis TotalInkLimit), beleuchtet. Konvexe Hülle: Darstellung der Versionen bis 2.7.\n"
                                    "Hüllvolumen und die Prüfung „außerhalb Farbraum“ rechnen in beiden Fällen mit der konvexen Hülle.")
        ol.addWidget(self.combo_style)
        self.btn_reset = QPushButton("Ansicht zurücksetzen"); ol.addWidget(self.btn_reset)
        h3 = QLabel("SPOTFARBEN (CERTIFY)"); h3.setObjectName("sech"); ol.addWidget(h3)
        self.combo_spots = QComboBox()
        for label, key in (("Aus", "off"), ("100 % und 50 %", "both"), ("nur 100 %", "100"), ("nur 50 %", "50"),
                           ("Nicht im Farbraum (knapp + außerhalb)", "outside"),
                           ("Profil innerhalb, Messung über dE4 Toleranz", "overtol")):
            self.combo_spots.addItem(label, key)
        ol.addWidget(self.combo_spots)
        self.spot_ab = QWidget(); sab = QHBoxLayout(self.spot_ab)
        sab.setContentsMargins(0, 0, 0, 0); sab.setSpacing(14)
        self.chk_spot_a = QCheckBox("Report A"); self.chk_spot_b = QCheckBox("Report B")
        for cb_, tg_ in ((self.chk_spot_a, "A"), (self.chk_spot_b, "B")):
            cb_.setChecked(True)
            cb_.setStyleSheet(f"QCheckBox{{color:{certify_view.TAG_COLORS[tg_]};}}")
            sab.addWidget(cb_)
        sab.addStretch(1)
        ol.addWidget(self.spot_ab)
        self.spot_ab.setVisible(False)
        self.chk_pred = QCheckBox("Profil-Vorhersage (Raute)"); self.chk_pred.setChecked(True)
        ol.addWidget(self.chk_pred)
        self.lbl_spots = QLabel(""); self.lbl_spots.setObjectName("muted"); self.lbl_spots.setWordWrap(True)
        ol.addWidget(self.lbl_spots)
        sep = QFrame(); sep.setFrameShape(QFrame.HLine); sep.setObjectName("sideline")
        ol.addWidget(sep)
        sl.addWidget(self.opt3d)
        self.opt3d.setVisible(False)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget(); inner.setObjectName("sideinner")
        il = QVBoxLayout(inner); il.setContentsMargins(14, 12, 14, 12); il.setSpacing(6)
        self.side_files = QWidget(); self.side_files_l = QVBoxLayout(self.side_files)
        self.side_files_l.setContentsMargins(0, 0, 0, 0); self.side_files_l.setSpacing(2)
        self.side_space = self._rich_label()
        self.side_solids = self._rich_label()
        self.side_notes = self._rich_label()
        il.addWidget(self.side_files)
        il.addWidget(self.side_space)
        il.addWidget(self.side_solids)
        il.addWidget(self.side_notes)

        # Hinweis zur 3D-Bedienung (scrollt mit, nur in der 3D-Ansicht sichtbar)
        self.opt3d_hint = QLabel("Maus: drehen (links) / zoomen (rechts)\n←  → : um die Vertikalachse "
                                 "drehen (Umschalt = fein)\nSpotfarben: Maus darüber halten = "
                                 "Feldname, Werte und dE")
        self.opt3d_hint.setObjectName("muted"); self.opt3d_hint.setWordWrap(True)
        self.opt3d_hint.setContentsMargins(0, 6, 0, 0)
        il.addWidget(self.opt3d_hint)
        self.opt3d_hint.setVisible(False)

        # Optionen Tonwertkurven (nur in dieser Ansicht sichtbar)
        self.optc = QWidget(); cl_ = QVBoxLayout(self.optc)
        cl_.setContentsMargins(0, 6, 0, 0); cl_.setSpacing(4)
        h2 = QLabel("LINEARISIERUNG"); h2.setObjectName("sech"); cl_.addWidget(h2)
        cl_.addWidget(QLabel("Kanäle anzeigen:"))
        self.curve_box = QGridLayout(); self.curve_box.setHorizontalSpacing(4)
        self.curve_box.setVerticalSpacing(2); cl_.addLayout(self.curve_box)
        row = QHBoxLayout()
        self.btn_c_all = QPushButton("Alle"); self.btn_c_none = QPushButton("Keine")
        row.addWidget(self.btn_c_all); row.addWidget(self.btn_c_none); row.addStretch(1)
        cl_.addLayout(row)
        self._update_curve_help()
        il.insertWidget(0, self.optc)   # Kanalauswahl oben, damit sie ohne Scrollen erreichbar ist

        # Optionen Zertifizierung (nur in dieser Ansicht sichtbar)
        self.optz = QWidget(); zl = QVBoxLayout(self.optz)
        zl.setContentsMargins(0, 6, 0, 0); zl.setSpacing(4)
        self.side_cert = self._rich_label(); zl.addWidget(self.side_cert)
        il.insertWidget(0, self.optz)
        self.curve_checks = {}
        self.curve_labels, self.curve_swatches = {}, {}
        self.curve_hidden = set()
        il.addStretch(1)
        scroll.setWidget(inner)
        sl.addWidget(scroll)
        side.setMinimumWidth(300)
        self.split.addWidget(side)
        self.split.setStretchFactor(0, 1); self.split.setStretchFactor(1, 0)
        self.split.setSizes([860, 340])
        self.side_frame = side
        # schmale Leiste am rechten Rand zum Wieder-Einblenden (wie in ProofView)
        self.side_strip = QFrame(); self.side_strip.setObjectName("sidestrip")
        self.side_strip.setFixedWidth(30)
        stl = QVBoxLayout(self.side_strip); stl.setContentsMargins(3, 4, 3, 0)
        btn_show = QToolButton(); btn_show.setText("◂")
        btn_show.setProperty("flat", True); btn_show.setProperty("compact", True)
        btn_show.setToolTip("Seitenleiste einblenden (F9)"); btn_show.setCursor(Qt.PointingHandCursor)
        btn_show.clicked.connect(lambda: self.act_side.setChecked(True))
        stl.addWidget(btn_show); stl.addStretch(1)
        body = QWidget(); bl = QHBoxLayout(body); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(0)
        bl.addWidget(self.split, 1); bl.addWidget(self.side_strip)
        root.addWidget(body, 1)
        self.act_side = QAction("Seitenleiste", self, checkable=True)
        self.act_side.setShortcut(QKeySequence(Qt.Key_F9))
        self.act_side.toggled.connect(self._set_side_visible)
        self.addAction(self.act_side)
        self.act_side.setChecked(bool(self.settings.get("sidebar_visible", True)))
        self._set_side_visible(self.act_side.isChecked())

        self.combo_vol.activated.connect(self._on_vol_changed)
        self.combo_wire.activated.connect(self._on_wire_changed)
        self._prev_vol = 0; self._prev_wire = 0
        self.btn_c_all.clicked.connect(lambda: self._set_all_curves(True))
        self.btn_c_none.clicked.connect(lambda: self._set_all_curves(False))
        self.chk_trans.toggled.connect(lambda _c: self._redraw_3d(keep_view=True))
        self.combo_style.activated.connect(self._on_style_changed)
        self.chk_pred.toggled.connect(lambda _c: self._redraw_3d(keep_view=True))
        self.chk_spot_a.toggled.connect(lambda _c: self._redraw_3d(keep_view=True))
        self.chk_spot_b.toggled.connect(lambda _c: self._redraw_3d(keep_view=True))
        self.combo_spots.activated.connect(lambda _i: (self._sync_spot_controls(),
                                                        self._redraw_3d(keep_view=True)))
        self.btn_reset.clicked.connect(lambda: self._redraw_3d(keep_view=False))

        self.status = QLabel("Bereit.")
        self.statusBar().addWidget(self.status, 1)
        self.statusBar().addPermanentWidget(QLabel(f"PMM-Analyzer {core.__version__}"))
        self.statusBar().setSizeGripEnabled(False)

        # Pfeiltasten: 3D-Ansicht um die Vertikalachse drehen
        for key, step in ((Qt.Key_Left, -5), (Qt.Key_Right, 5),
                          (Qt.SHIFT | Qt.Key_Left, -1), (Qt.SHIFT | Qt.Key_Right, 1)):
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(lambda s=step: self._rotate(s))

    def _set_hints(self, on):
        """„i“-Schaltfläche: Erklärtexte (Hinweiszeilen, Fußnoten, Bedienhinweise, Tooltips der Diagrammumschalter)
        ein-/ausblenden. Messwerte, Tabellen und Warnungen bleiben sichtbar."""
        self.show_hints = bool(on)
        self.opt3d_hint.setVisible(self.act_v_3d.isChecked() and self.show_hints)
        self._update_curve_help()
        self._render_sidebar()
        self._refresh_cert()
        self._refresh_lam()
        self._save_settings()

    def _show_help(self):
        dlg = QDialog(self); dlg.setWindowTitle(f"PMM-Analyzer {core.__version__} – Info und Bedienung")
        dlg.resize(680, 640)
        lay = QVBoxLayout(dlg)
        tb = QTextBrowser(); tb.setOpenExternalLinks(True); tb.setHtml(HELP_HTML.replace(
            "{version}", core.__version__))
        lay.addWidget(tb)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Schließen")
        bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        dlg.exec()

    def _menu_button(self, text):
        b = QToolButton(); b.setText(text)
        b.setPopupMode(QToolButton.InstantPopup)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _rich_label(self):
        lab = QLabel(); lab.setTextFormat(Qt.RichText); lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        return lab

    def _build_menus(self):
        # Datei
        m = QMenu(self)
        self.act_open = QAction("Öffnen …", self, shortcut=QKeySequence("Ctrl+O"),
                                triggered=self._open_files)
        self.act_new = QAction("Neu", self, shortcut=QKeySequence("Ctrl+N"), triggered=self._new_session)
        self.act_add = QAction("Datei zum Vergleich hinzufügen …", self,
                               shortcut=QKeySequence("Ctrl+Shift+O"), triggered=self._add_file)
        self.act_rem = QAction("Vergleichsdatei entfernen", self, triggered=self._remove_b)
        self.menu_recent = QMenu("Zuletzt geöffnet", m)
        self.act_report = QAction("Report speichern unter …", self,
                                  shortcut=QKeySequence("Ctrl+S"), triggered=self._save_report)
        self.act_cert = QAction("Certify-Report hinzufügen …", self,
                                shortcut=QKeySequence("Ctrl+Shift+C"), triggered=self._add_cert)
        act_quit = QAction("Beenden", self, shortcut=QKeySequence("Ctrl+Q"), triggered=self.close)
        for a in (self.act_open, self.act_new, self.act_add, self.act_rem):
            m.addAction(a)
        m.addAction(self.act_cert)
        m.addMenu(self.menu_recent)
        m.addSeparator(); m.addAction(self.act_report); m.addSeparator()
        # Einstellungen > Darstellung (Hell / Dunkel / System)
        sm = m.addMenu("Einstellungen")
        sm.addSection("Darstellung")
        self.theme_group = QActionGroup(self); self.theme_group.setExclusive(True)
        self.theme_actions = {}
        for key, label in (("light", "Hell"), ("dark", "Dunkel"), ("auto", "System")):
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _c=False, k=key: self.apply_theme(k))
            self.theme_group.addAction(a); sm.addAction(a); self.theme_actions[key] = a
        sm.addSection("Monitorprofil für Farbfelder (Zertifizierung)")
        self.mon_group = QActionGroup(self); self.mon_group.setExclusive(True)
        self.act_mon_auto = QAction("Automatisch (Windows-Monitorprofil)", self, checkable=True)
        self.act_mon_srgb = QAction("sRGB", self, checkable=True)
        self.act_mon_file = QAction("ICC-Datei wählen …", self, checkable=True)
        self.act_mon_auto.triggered.connect(lambda _c=False: self._set_monitor(""))
        self.act_mon_srgb.triggered.connect(lambda _c=False: self._set_monitor("srgb"))
        self.act_mon_file.triggered.connect(self._choose_monitor_file)
        for a in (self.act_mon_auto, self.act_mon_srgb, self.act_mon_file):
            self.mon_group.addAction(a); sm.addAction(a)
        self._sync_monitor_menu()
        sm.addSection("Ordner (Startordner der Öffnen-Dialoge)")
        self.act_pmm_dir = QAction(self, triggered=lambda _c=False: self._choose_dir("pmm"))
        self.act_rep_dir = QAction(self, triggered=lambda _c=False: self._choose_dir("report"))
        self.act_dirs_reset = QAction("Ordner zurücksetzen (zuletzt benutzter Ordner)", self,
                                      triggered=self._reset_dirs)
        for a in (self.act_pmm_dir, self.act_rep_dir, self.act_dirs_reset):
            sm.addAction(a)
        self._sync_dir_menu()
        sm.addSection("Funktionen")
        self.act_show_lam = QAction("Laminat-Funktionen anzeigen", self, checkable=True, checked=self.show_lam)
        self.act_show_lam.setToolTip("Aus: Reiter Laminat, Correction und Simulation sind ausgeblendet.")
        self.act_show_lam.toggled.connect(self._set_show_lam)
        sm.addAction(self.act_show_lam)
        m.addSeparator(); m.addAction(act_quit)
        self.addAction(self.act_open); self.addAction(self.act_add); self.addAction(self.act_report)
        self.addAction(self.act_cert)
        self.btn_file.setMenu(m)
        self._fill_recent()

        # Referenz
        rm = QMenu(self)
        self.ref_group = QActionGroup(self); self.ref_group.setExclusive(True)
        self.ref_actions = []
        for label, space in REF_ITEMS:
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _c=False, sp=space: self._set_reference(sp))
            self.ref_group.addAction(a); rm.addAction(a); self.ref_actions.append((a, space))
        rm.addSeparator()
        self.act_ref_file = QAction("ICC-Datei wählen …", self, checkable=True)
        self.act_ref_file.triggered.connect(self._choose_ref_file)
        self.ref_group.addAction(self.act_ref_file); rm.addAction(self.act_ref_file)
        self.btn_ref.setMenu(rm)
        self._sync_ref_menu()

        # Ansichten: drei Schaltflaechen in der Werkzeugleiste (exklusiv)
        self.view_group = QActionGroup(self); self.view_group.setExclusive(True)
        self.act_v_out = QAction("Ausgabe", self, checkable=True, checked=True,
                                 shortcut=QKeySequence("Ctrl+1"))
        self.act_v_3d = QAction("3D-Gamut", self, checkable=True, shortcut=QKeySequence("Ctrl+2"))
        self.act_v_curves = QAction("Linearisierung", self, checkable=True,
                                    shortcut=QKeySequence("Ctrl+3"))
        self.act_v_cert = QAction("Zertifizierung", self, checkable=True,
                                  shortcut=QKeySequence("Ctrl+4"))
        self.act_v_lam = QAction("Laminat", self, checkable=True, shortcut=QKeySequence("Ctrl+5"))
        for a, b in ((self.act_v_out, self.btn_v_out), (self.act_v_3d, self.btn_v_3d),
                     (self.act_v_curves, self.btn_v_curves), (self.act_v_cert, self.btn_v_cert),
                     (self.act_v_lam, self.btn_v_lam)):
            self.view_group.addAction(a); self.addAction(a)
            a.triggered.connect(self._switch_view)
            b.setDefaultAction(a)
        self._switch_view()
        self._update_actions()

    def _set_show_lam(self, on):
        """Einstellungen ▸ „Laminat-Funktionen anzeigen“: Reiter Laminat, Correction und Simulation ein-/ausblenden."""
        self.show_lam = bool(on)
        self._update_lam_enabled()
        self._save_settings()

    def _update_lam_enabled(self):
        """Laminat-Funktionen: aus (Einstellung) = alles ausgeblendet; zwei PMMs geladen (A/B-Vergleich) = Reiter
        ausgegraut, Correction und Simulation ausgeblendet (Laminat arbeitet mit einer PMM und zwei Reports)."""
        if not hasattr(self, "act_v_lam"):
            return
        show, locked = self.show_lam, bool(self.path_b)
        usable = show and not locked
        self.btn_v_lam.setVisible(show)
        self.act_v_lam.setEnabled(usable)
        self.act_v_lam.setToolTip(
            "Laminat arbeitet mit einer PMM und zwei Certify-Reports – bei zwei geladenen PMMs "
            "(A/B-Vergleich) nicht verfügbar." if (show and locked) else "")
        if hasattr(self, "act_show_lam") and self.act_show_lam.isChecked() != show:
            self.act_show_lam.blockSignals(True); self.act_show_lam.setChecked(show)
            self.act_show_lam.blockSignals(False)
        if hasattr(self, "btn_mode_sim"):
            self.btn_mode_sim.setVisible(usable)
        if hasattr(self, "btn_cert_sim"):
            self.btn_cert_sim.setVisible(usable)
        if usable:
            return
        if self.act_v_lam.isChecked():
            self.act_v_out.setChecked(True)
            self._switch_view()
        if getattr(self, "curve_mode", "tone") == "sim" and getattr(self, "curve_checks", None) is not None:
            self._set_curve_mode("tone")
        if getattr(self, "_sim", None) is not None:
            self._sim_off()
            self._refresh_cert()

    def _fill_recent(self):
        self.menu_recent.clear()
        self.menu_recent.setEnabled(bool(self.recent))
        for p in self.recent:
            a = self.menu_recent.addAction(os.path.basename(p))
            a.setToolTip(p)
            a.triggered.connect(lambda _c=False, path=p: self._load_files([path]))

    def _update_actions(self):
        self.act_add.setEnabled(bool(self.path_a))
        self.act_rem.setEnabled(bool(self.path_b))
        self.act_report.setEnabled(self.analysis is not None and not self.busy)
        self._update_lam_enabled()

    # ------------------------------------------------------------------
    # Theme
    def apply_theme(self, theme):
        self.theme = theme
        app = QApplication.instance()
        self.dark, self.colors = apply_app_theme(theme)
        if hasattr(self, "theme_actions"):
            self.theme_actions[theme].setChecked(True)
        self.tbsep.setStyleSheet(f"QFrame#tbsep {{ background: {self.colors['border']}; border: none; }}")
        if hasattr(self, "cmsep"):
            self.cmsep.setStyleSheet(f"QFrame#cmsep {{ background: {self.colors['border']}; border: none; }}")
        app.setProperty("pf_border", self.colors["border"])
        if hasattr(self, "side_strip"):
            self.side_strip.setStyleSheet(
                f"QFrame#sidestrip {{ background: {self.colors['bar']}; "
                f"border-left: 1px solid {self.colors['border']}; }}")
        if hasattr(self, "cert_delegate"):
            self.cert_delegate.accent = QColor(self.colors["accent"])
            self.cert_table.viewport().update()
            c = self.colors
            self.cert_strip.setStyleSheet(
                f"QFrame#certstrip {{ background: {c['bar']}; border-bottom: 1px solid {c['border']}; }}")
            self.cert_table.setStyleSheet(
                f"QTableView {{ selection-background-color: transparent; selection-color: {c['fg']}; }} "
                f"QTableView::item {{ padding-left: 8px; }} "
                f"QTableView::item:selected, QTableView::item:selected:!active "
                f"{{ background: transparent; color: {c['fg']}; }}")
            if self.cert_overlay is not None:
                self.cert_overlay.setStyleSheet(
                    f"QFrame#certoverlay {{ background: {c['deep']}; border: 1px solid {c['accent']}; "
                    f"border-radius: 6px; }} "
                    f"QFrame#certoverlaybar {{ background: {c['bar']}; border: none; "
                    f"border-bottom: 1px solid {c['border']}; border-top-left-radius: 5px; "
                    f"border-top-right-radius: 5px; }}")
        self._render_log()
        self._render_sidebar()
        if self.canvas is not None:
            self._redraw_3d(keep_view=True)
        if self.canvas_c is not None:
            self._build_curve_checks()
            self._redraw_curves()
        if hasattr(self, "cert_table"):
            self._refresh_cert()
        if hasattr(self, "lam_text"):
            self._refresh_lam()

    # ------------------------------------------------------------------
    # Referenz
    def _sync_ref_menu(self):
        label = None
        if self.ref_space == "(Datei)" and self.ref_file:
            self.act_ref_file.setChecked(True)
            label = "ICC: " + os.path.basename(self.ref_file)
            self.act_ref_file.setText("ICC-Datei: " + os.path.basename(self.ref_file) + " …")
        else:
            for a, sp in self.ref_actions:
                if sp == self.ref_space or (sp is None and not self.ref_space):
                    a.setChecked(True); label = a.text()
        self.btn_ref.setText(f"Referenz: {label or 'Keine Referenz'}  ▾")

    def _set_side_visible(self, on):
        self.side_frame.setVisible(on)
        self.side_strip.setVisible(not on)

    def _sync_monitor_menu(self):
        st = self.monitor.setting
        (self.act_mon_srgb if st == "srgb" else self.act_mon_file if st else
         self.act_mon_auto).setChecked(True)
        auto = self.monitor.__class__("").description() if not st else ""
        self.act_mon_auto.setText("Automatisch (Windows-Monitorprofil)"
                                  + (f": {auto}" if auto else ""))
        self.act_mon_file.setText(f"ICC-Datei: {os.path.basename(st)} …"
                                  if st and st != "srgb" else "ICC-Datei wählen …")

    def _set_monitor(self, setting):
        self.monitor.set_setting(setting)
        self._sync_monitor_menu()
        self._refresh_cert()

    def _start_dir(self, kind):
        d = self.pmm_dir if kind == "pmm" else self.report_dir
        return d if d and os.path.isdir(d) else self.last_dir

    def _sync_dir_menu(self):
        def short(p):
            return ((p if len(p) <= 40 else "…" + p[-39:]) if p else "nicht festgelegt")
        self.act_pmm_dir.setText(f"PMM-Dateien: {short(self.pmm_dir)} …")
        self.act_rep_dir.setText(f"Certify-Reports: {short(self.report_dir)} …")
        self.act_dirs_reset.setEnabled(bool(self.pmm_dir or self.report_dir))

    def _choose_dir(self, kind):
        title = "Ordner für PMM-Dateien wählen" if kind == "pmm" else "Ordner für Certify-Reports wählen"
        d = QFileDialog.getExistingDirectory(self, title, self._start_dir(kind))
        if d:
            if kind == "pmm":
                self.pmm_dir = d
            else:
                self.report_dir = d
            self._sync_dir_menu()
            self._save_settings()

    def _reset_dirs(self):
        self.pmm_dir = self.report_dir = ""
        self._sync_dir_menu()
        self._save_settings()

    def _choose_monitor_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Monitorprofil wählen", self.last_dir, "ICC-Profile (*.icc *.icm);;Alle Dateien (*)")
        if path:
            self.last_dir = os.path.dirname(path)
            self._set_monitor(path)
        else:
            self._sync_monitor_menu()

    def _set_reference(self, space):
        self.ref_space = space or ""
        self._sync_ref_menu()
        self._request_analysis()

    def _choose_ref_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Referenz-ICC-Profil wählen", self.last_dir,
            "ICC-Profile (*.icc *.icm);;Alle Dateien (*)")
        if path:
            self.ref_file = path; self.ref_space = "(Datei)"
            self.last_dir = os.path.dirname(path)
            self._sync_ref_menu()
            self._request_analysis()
        else:
            self._sync_ref_menu()

    def _reference_args(self):
        if self.ref_space == "(Datei)":
            return (self.ref_file or None), None
        return None, (self.ref_space or None)

    # ------------------------------------------------------------------
    # Dateien
    def _update_title(self):
        t = f"PMM-Analyzer {core.__version__}"
        if self.path_a:
            t += " – " + os.path.basename(self.path_a)
            if self.path_b:
                t += "  ↔  " + os.path.basename(self.path_b)
        self.setWindowTitle(t)

    def _open_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "PMM-Datei(en) öffnen (2 Dateien = Vergleich)", self._start_dir("pmm"),
            "PMM-Dateien (*.pmm *.zip);;Alle Dateien (*)")
        if paths:
            self._load_files(paths[:2])

    def _add_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Datei zum Vergleich hinzufügen", self._start_dir("pmm"),
            "PMM-Dateien (*.pmm *.zip);;Alle Dateien (*)")
        if path:
            self._load_files([self.path_a, path])

    def _remove_b(self):
        if self.path_a:
            self._load_files([self.path_a])

    def _new_session(self):
        """Datei ▸ Neu: zurück in die Ausgangsstellung (ohne PMMs, Reports, Simulation und Auswahlen).
        Einstellungen (Thema, Monitorprofil, Ordner, Referenzprofil) bleiben."""
        if self.busy:
            self.statusBar().showMessage("Die Analyse läuft noch – bitte kurz warten.", 4000)
            return
        self.pending = False
        self.path_a = self.path_b = ""
        self.analysis = None
        self._last_files = None
        self.out_text = ""; self.log_lines = []; self._out_dirty = False
        self.hidden_files = set(); self.curve_hidden = set(); self.file_checks = {}
        self.certs = {"A": [], "B": []}; self.cert_cur = {"A": 0, "B": 0}
        self._pending_certs = []
        self._sim_off(); self._sim_note = ""
        self._dirty_3d = False; self._spot_hover = []; self._spot_pred_cache = {}; self._cert_rows = []
        self._lam_names = []
        for cb in (self.cb_lam_ol, self.cb_lam_lam, self.cb_lam_tgt):
            cb.blockSignals(True); cb.clear(); cb.blockSignals(False)
        self.cert_filter = "all"
        if hasattr(self, "combo_cert_filter"):
            self.combo_cert_filter.blockSignals(True); self.combo_cert_filter.setCurrentIndex(0)
            self.combo_cert_filter.blockSignals(False)
        if self.curve_mode != "tone":
            self._set_curve_mode("tone")
        self._update_title()
        self._update_actions()
        self._render_sidebar()
        self._setup_3d(); self._setup_curves()
        self.hint3d.setText("Noch keine Daten – Datei öffnen oder PMM ins Fenster ziehen.")
        self.hintc.setText("Noch keine Daten – Datei öffnen oder PMM ins Fenster ziehen.")
        self.act_v_out.setChecked(True)
        self._switch_view()
        self._refresh_cert(); self._refresh_lam()
        self._show_welcome()
        self.statusBar().showMessage("Neu – keine Datei geladen.", 4000)

    def _load_files(self, files):
        files = [f for f in files if f]
        for f in files:
            if not os.path.isfile(f):
                QMessageBox.critical(self, "PMM-Analyzer", f"Datei nicht gefunden:\n{f}")
                return
        if not files:
            return
        self.path_a = files[0]
        self.path_b = files[1] if len(files) > 1 else ""
        self.last_dir = os.path.dirname(files[0])
        for f in files:
            if f in self.recent:
                self.recent.remove(f)
            self.recent.insert(0, f)
        self.recent = self.recent[:8]
        self._fill_recent()
        self._update_title()
        self._request_analysis()

    # Drag & Drop (nativ)
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        files = [f for f in files if os.path.isfile(f)]
        pdfs = [f for f in files if f.lower().endswith(".pdf")]
        files = [f for f in files if f not in pdfs]
        if pdfs:
            self._add_certs(pdfs, after_load=bool(files))
        if len(files) > 2:
            QMessageBox.information(self, "PMM-Analyzer", f"{len(files)} Dateien abgelegt – es "
                                    "werden nur die ersten beiden für den Vergleich verwendet.")
        if files:
            self._load_files(files[:2])

    # ------------------------------------------------------------------
    # Log
    def _show_welcome(self):
        self._log("PMM-Analyzer – PMM-Datei mit Datei > Öffnen (Strg+O) laden oder ins Fenster "
                  "ziehen.\n1 Datei = Einzelanalyse, 2 Dateien = Vergleich.\n", "muted")

    def _check_dependencies(self):
        missing = []
        if not core.HAVE_COLOUR:
            missing.append("colour-science (Linearisierungs-Messpunkte werden nicht ausgewertet)")
        if not core.HAVE_SCIPY:
            missing.append("scipy (Hüllvolumen und 3D-Gamut nicht verfügbar)")
        if not core.HAVE_MPL:
            missing.append("matplotlib (keine Charts, kein 3D-Gamut)")
        if missing:
            self._log("Hinweis: folgende Pakete fehlen:\n  - " + "\n  - ".join(missing) +
                      "\nInstallieren mit: pip install -r requirements.txt\n", "warn")

    def _classify(self, line):
        s = line.strip(); low = s.lower()
        if s.startswith("---") or s.startswith("==="):
            return "head"
        if "fehler" in low and not low.startswith("keine"):
            return "err"
        if "warnung" in low or "achtung" in low or s.startswith("!") or "⚠" in s:
            return "warn"
        return None

    def _log(self, text, tag=None):
        for line in text.splitlines(keepends=True):
            self.log_lines.append((line, tag or self._classify(line)))
        self._render_log()

    def _render_log(self):
        c = self.colors
        parts = []
        if self.out_text and self.analysis is not None:
            vw = self.log.viewport().width() if self.log.viewport() else 800
            cw = max(420, min(820, vw - 70))
            parts.append(pmm_output.render_output_html(
                self.out_text, c, dark=self.dark, chart_src=self._output_chart_uri(cw), chart_w=cw))
        out = []
        for line, tag in self.log_lines:
            esc = html.escape(line.rstrip("\n")).replace(" ", "&nbsp;")
            col = {"head": c["head"], "warn": c["warn"], "err": c["err"], "ok": c["ok"],
                   "muted": c["muted"]}.get(tag)
            out.append(f'<span style="color:{col}">{esc}</span>' if col else esc)
        if out:
            parts.append(f'<div style="white-space:pre; font-family:{MONO_FONT}; margin:6px 10px">'
                         + "<br>".join(out) + "</div>")
        sb = self.log.verticalScrollBar()
        keep = sb.value()
        self.log.setHtml("".join(parts))
        sb = self.log.verticalScrollBar()
        sb.setValue(sb.maximum() if not (self.out_text and self.analysis is not None) else keep)
        self._out_dirty = False

    def _output_chart_uri(self, width_px=760):
        """Tonwertkurven als PNG-Data-URI fuer die Ausgabe (gleiche Darstellung wie die Ansicht)."""
        if not core.HAVE_MPL:
            return None
        cals, labels = self._curve_cals_shown()
        if not any(cl is not None for cl in cals):
            return None
        try:
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            from matplotlib.figure import Figure
            fig = Figure(figsize=(width_px / 100.0, width_px * 5.2 / 9.0 / 100.0))
            FigureCanvasAgg(fig)
            ax = fig.add_subplot(111)
            core.draw_tone_curves(ax, cals, labels, dark=self.dark, visible=self._visible_curves(),
                                  mode=self.curve_mode, sim=self._sim_curve_data())
            if self.curve_mode != "sim":
                fig.subplots_adjust(left=0.08, right=0.98, bottom=0.10, top=0.97)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=200, facecolor=fig.get_facecolor())
            return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            return None

    def _refresh_output(self):
        """Ausgabe neu zeichnen, sobald sie sichtbar ist (sonst beim Umschalten)."""
        if self.stack.currentIndex() == 0:
            self._render_log()
        else:
            self._out_dirty = True

    # ------------------------------------------------------------------
    # Analyse (läuft automatisch nach dem Laden bzw. bei Referenzwechsel)
    def _set_busy(self, busy, text=None):
        self.busy = busy
        self.status.setText(text or ("Läuft…" if busy else "Bereit."))
        if busy:
            QApplication.setOverrideCursor(Qt.BusyCursor)
        else:
            QApplication.restoreOverrideCursor()
        self._update_actions()

    def _request_analysis(self):
        if not self.path_a:
            return
        if self.busy:
            self.pending = True
            return
        self._run_analysis()

    def _run_analysis(self):
        a, b = self.path_a, self.path_b
        ref_path, ref_space = self._reference_args()
        self.log_lines = []; self.out_text = ""; self._render_log()
        self.analysis = None
        self._update_actions()
        self._set_busy(True, "Analyse läuft…")
        mode = "compare" if b else "info"
        threading.Thread(target=self._analysis_worker,
                         args=(mode, a, b, ref_path, ref_space), daemon=True).start()

    def _analysis_worker(self, mode, a, b, ref_path, ref_space):
        data = {"mode": mode, "a": a, "b": b, "ref_path": ref_path, "ref_space": ref_space}
        try:
            if mode == "info":
                out, err, val = run_captured(core.print_info, a, reference_path=ref_path,
                                             reference_space=ref_space)
            else:
                out, err, val = run_captured(core.compare_pmms, a, b, reference_path=ref_path,
                                             reference_space=ref_space)
            data.update(output=out, err=err, value=val)
            if not err and val is not None:
                if mode == "info":
                    data["cal_a"], data["icc_a"] = val[1], val[2]
                    data["cal_b"], data["icc_b"] = None, []
                else:
                    data["cal_a"], data["icc_a"] = val["cal_a"], val["icc_a"]
                    data["cal_b"], data["icc_b"] = val["cal_b"], val["icc_b"]
                data["prof_a"], data["prof_b"] = _prtr(data["icc_a"]), _prtr(data["icc_b"])
                ref, ref_label = core._resolve_reference(ref_path, ref_space)
                data["ref"], data["ref_label"] = ref, ref_label
        except Exception:
            data.update(output=data.get("output", ""), err=traceback.format_exc(), value=None)
        self.bridge.analysis_done.emit(data)

    def _on_analysis_done(self, data):
        if self.pending:      # inzwischen neue Dateien/Referenz gewählt -> verwerfen, neu rechnen
            self.pending = False
            self._set_busy(False)
            self._run_analysis()
            return
        if data.get("err"):
            self.analysis = None
            self.out_text = ""
            self._log(data.get("output", ""))
            self._log("\n--- FEHLER ---\n" + data["err"], "err")
            self._set_busy(False, "Fehler bei der Analyse.")
            self._render_sidebar()
            QMessageBox.critical(self, "PMM-Analyzer",
                                 "Bei der Analyse ist ein Fehler aufgetreten (Details in der Ausgabe).")
            return
        self.analysis = data
        self.out_text = data.get("output", "")
        self._set_busy(False, "Analyse fertig.")
        self._render_sidebar()
        key = (data.get("a"), data.get("b"))
        new_files = key != getattr(self, "_last_files", None)
        self._last_files = key
        if new_files:                      # neue Datei(en): Vergleich mit halbtransparentem Volumen
            self.chk_trans.blockSignals(True)
            self.chk_trans.setChecked(data.get("prof_b") is not None or data.get("ref") is not None)
            self.chk_trans.blockSignals(False)
        if new_files:
            self.curve_hidden = set()
            self.hidden_files = set()
            self._reassign_certs()
        if self._pending_certs:
            paths, self._pending_certs = self._pending_certs, []
            self._add_certs(paths, show=False)
        self._setup_3d()
        self._setup_curves()
        self._render_log()
        self.log.verticalScrollBar().setValue(0)
        if new_files and self.canvas is not None and not self.canvas.isHidden():
            self.act_v_3d.setChecked(True)     # beim Öffnen gleich die 3D-Ansicht zeigen
            self._switch_view()

    # ------------------------------------------------------------------
    # Seitenleiste
    def _clear_layout(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()

    def _update_file_checks(self):
        vis = self.act_v_curves.isChecked()
        for cb in self.file_checks.values():
            cb.setVisible(vis)

    def _on_file_toggled(self, tag, on):
        (self.hidden_files.discard if on else self.hidden_files.add)(tag)
        self._redraw_curves()
        self._refresh_output()

    def _sec(self, title):
        c = self.colors
        return (f'<div style="color:{c["muted"]};font-weight:600;letter-spacing:1px;'
                f'margin-top:10px">{html.escape(title.upper())}</div>')

    def _kv(self, rows, c):
        t = '<table cellspacing="0" cellpadding="1" style="margin-top:2px">'
        for k, v in rows:
            t += (f'<tr><td style="color:{c["muted"]};padding-right:10px">{k}</td>'
                  f'<td>{v}</td></tr>')
        return t + "</table>"

    def _card(self, tag, color, path, cal, c):
        name = html.escape(os.path.basename(path))
        rows = []
        if cal is not None:
            def add(k, v):
                if v not in (None, "", "-"):
                    rows.append((k, html.escape(str(v))))
            add("Drucker", cal.profile_group)
            hf = cal.header_fields or {}
            add("Medium", hf.get("Media"))
            add("Modus", hf.get("Mode"))
            if cal.creation:
                add("Erstellt", cal.creation.replace("T", " ")[:16])
            if cal.modification:
                add("Kalibriert", cal.modification.replace("T", " ")[:16])
            if cal.total_ink_limit is not None:
                add("TotalInkLimit", f"{cal.total_ink_limit:.0f} %")
            if cal.inks:
                add("Tinten", f"{len(cal.inks)}: " + "/".join(_ink_abbr(n) for n in cal.inks))
            tcs = core.tonal_corrections(cal)
            add("Dot Gain", ("aktiv: " + ", ".join(n if n == "Master" else _ink_abbr(n) for n in tcs))
                if tcs else "linear")
            if cal.target_fields:
                add("Messfelder", f"{cal.target_fields}" +
                    (f" ({cal.target_instrument})" if cal.target_instrument else ""))
        head = (f'<span style="background:{color};color:#fff;'
                f'font-weight:700">&nbsp;{tag}&nbsp;</span>&nbsp;<b>{name}</b>')
        return head, self._kv(rows, c)

    def _render_sidebar(self):
        c = self.colors
        d = self.analysis
        self._clear_layout(self.side_files_l)
        self.file_checks = {}
        if d is None:
            lab = QLabel(f'<span style="color:{c["muted"]}">Keine Datei geladen.</span>')
            lab.setTextFormat(Qt.RichText)
            self.side_files_l.addWidget(lab)
            for lab in (self.side_space, self.side_solids, self.side_notes):
                lab.setText("")
            return
        col_a, col_b = "#3f7ad6", "#d6803f"
        h = self._rich_label(); h.setText(self._sec("Dateien")); self.side_files_l.addWidget(h)
        files = [("A", col_a, d["a"], d.get("cal_a"))]
        if d.get("cal_b") is not None:
            files.append(("B", col_b, d["b"], d["cal_b"]))
        for tag, color, path, cal in files:
            head, body = self._card(tag, color, path, cal, c)
            row = QWidget(); rl = QHBoxLayout(row); rl.setContentsMargins(0, 6, 0, 0); rl.setSpacing(6)
            hl = self._rich_label(); hl.setText(head)
            rl.addWidget(hl, 1)
            cb = QCheckBox(); cb.setChecked(tag not in self.hidden_files)
            cb.setToolTip(f"Tonwertkurven von {tag} anzeigen")
            cb.toggled.connect(lambda on, t=tag: self._on_file_toggled(t, on))
            rl.addWidget(cb, 0, Qt.AlignTop)
            self.file_checks[tag] = cb
            self.side_files_l.addWidget(row)
            bl = self._rich_label(); bl.setText(body); self.side_files_l.addWidget(bl)
        self._update_file_checks()

        # Farbraum
        pa, pb, ref = d.get("prof_a"), d.get("prof_b"), d.get("ref")
        rl = d.get("ref_label") or "Referenz"
        entries = [("A", col_a, pa, d.get("cal_a"))]
        if d.get("cal_b") is not None:
            entries.append(("B", col_b, pb, d.get("cal_b")))
        if ref is not None:
            entries.append((rl, c["muted"], ref, None))

        def block(title, fn):
            s = f'<div style="margin-top:6px"><b>{title}</b></div><table cellspacing="0" cellpadding="1">'
            for tag, color, prof, cal in entries:
                val = fn(prof, cal)
                s += (f'<tr><td style="color:{color};padding-right:8px"><b>{html.escape(tag)}</b></td>'
                      f'<td>{val}</td></tr>')
            return s + "</table>"

        sp = self._sec("Farbraum (L* / a* / b*)")
        sp += block("Weißpunkt", lambda p, cl: _lab_txt(p.white_lab) if p else "–")
        sp += block("Schwarzpunkt", lambda p, cl: _lab_txt(p.black_lab) if p else "–")
        va = pa.gamut_hull_volume if pa else None

        def vol(p, cl):
            v = p.gamut_hull_volume if p else None
            if v is None:
                return "–"
            s = f"{v:,.0f}".replace(",", ".")
            if p is not pa and va:
                dp = (v / va - 1) * 100
                colr = c["ok"] if dp >= 0 else c["warn"]
                s += f' <span style="color:{colr}">({dp:+.1f} %)</span>'
            return s
        sp += block("Hüllvolumen (Lab³)", vol)
        if d.get("cal_b") is not None:
            def pfv(p, cl):
                v = cl.gamut_volume if cl else None
                return f"{v:,.0f}".replace(",", ".") if v else "nicht in PMM"
            sp += block("GamutVolume (PrintFactory)", lambda p, cl: pfv(p, cl) if cl else "")
        else:
            gv = d["cal_a"].gamut_volume if d.get("cal_a") else None
            sp += (f'<div style="margin-top:6px"><b>GamutVolume (PrintFactory)</b><br>'
                   f'{(f"{gv:,.0f}".replace(",", ".")) if gv else "nicht in PMM vorhanden"}</div>')
        # Weißpunkt-ΔE
        lines = []
        try:
            if pa and pb and pa.white_lab and pb.white_lab:
                lines.append(f"A ↔ B: ΔE2000 = {float(core._delta_e00(pa.white_lab, pb.white_lab)):.2f}")
            for tag, prof in (("A", pa), ("B", pb)):
                wd = core.white_point_delta(prof, ref) if prof and ref is not None else None
                if wd:
                    lines.append(f"{tag} ↔ {html.escape(rl)}: ΔE2000 = {wd['dE00']:.2f}")
        except Exception:
            pass
        if lines:
            sp += '<div style="margin-top:6px"><b>Weißpunkt-Abweichung</b><br>' + "<br>".join(lines) + "</div>"
        self.side_space.setText(sp)

        # Sättigungspunkte
        self.side_solids.setText(self._solids_html(d, c, col_a, col_b) + self._inkclip_html(d, c)
                                 + self._dotgain_html(d, c))

        # Hinweise (Vergleich)
        notes = ""
        if d["mode"] == "compare" and isinstance(d.get("value"), dict):
            v = d["value"]
            nv = len(v.get("variant_diffs") or []); ns = len(v.get("spot_diffs") or [])
            a2 = v.get("a2b0") or {}
            notes = self._sec("Unterschiede A ↔ B")
            notes += self._kv([
                ("Profil-Varianten", f"{nv} Abweichung(en)" if nv else "keine"),
                ("Spot-Einstellungen", f"{ns} Abweichung(en)" if ns else "keine"),
                ("A2B0 mittel ΔE2000", f"{a2['mean']:.2f} (max {a2['max']:.1f})"
                 if a2 and "error" not in a2 and "mean" in a2 else "nicht vergleichbar"),
            ], c)
            if self.show_hints:
                notes += (f'<div style="color:{c["muted"]};margin-top:4px">Details im Reiter Ausgabe.</div>')
        self.side_notes.setText(notes)

    def _inkclip_html(self, d, c):
        """Ink clip wie im PrintFactory Calibrator: gedruckte Tintenmenge bei 100 % Eingabe
        (Ende der ResultCurve) der Hauptkanaele."""
        ca, cb = d.get("cal_a"), d.get("cal_b")
        if ca is None:
            return ""

        def val(cal, name):
            cl = cal.colors.get(name) if cal else None
            if not cl:
                return None
            si = next((x for x in cl.sub_inks if x.name == name), None)
            return si.result_end if si else None

        names = [n for n in core.CANONICAL_INK_ORDER if n in ca.colors] or list(ca.colors)
        rows = [(n, val(ca, n), val(cb, n) if cb else None) for n in names]
        rows = [r for r in rows if r[1] is not None]
        if not rows:
            return ""
        s = self._sec("Ink clip (Druck bei 100 % Eingabe)")
        s += '<table cellspacing="0" cellpadding="1" style="margin-top:2px">'
        if cb is not None:
            s += (f'<tr><td></td><td style="color:{c["muted"]};padding-right:8px">A / B</td>'
                  f'<td style="color:{c["muted"]}">Differenz</td></tr>')
        for n, a, b in rows:
            if cb is None:
                s += (f'<tr><td style="padding-right:12px">{html.escape(n)}</td>'
                      f'<td>{a:.0f} %</td></tr>')
            elif b is not None:
                dv = b - a
                colr = c["warn"] if abs(dv) >= 5 else c["muted"]
                s += (f'<tr><td style="padding-right:12px">{html.escape(n)}</td>'
                      f'<td style="padding-right:8px">{a:.0f} / {b:.0f} %</td>'
                      f'<td style="color:{colr}">{dv:+.0f} %</td></tr>')
        return s + "</table>"

    def _dotgain_html(self, d, c):
        """Dot-Gain-Korrektur (TonalCorrection) aus der PMM: Stützpunkte Eingang→Ausgang."""
        ca, cb = d.get("cal_a"), d.get("cal_b")
        if ca is None:
            return ""
        ta, tb = core.tonal_corrections(ca), core.tonal_corrections(cb) if cb else {}
        s = self._sec("Dot-Gain-Korrektur")
        if not ta and not tb:
            return s + f'<div style="color:{c["muted"]}">keine – alle Kurven linear</div>'
        names = sorted(set(ta) | set(tb), key=lambda n: (n != "Master", core._ink_sort_key(n)))
        s += '<table cellspacing="0" cellpadding="1" style="margin-top:2px">'
        for n in names:
            if cb is None:
                s += (f'<tr><td style="padding-right:10px">{html.escape(_ink_abbr(n) if n != "Master" else n)}</td>'
                      f'<td>{html.escape(core.tonal_inner_text(ta[n], "  "))}</td></tr>')
            else:
                for tag, tt in (("A", ta), ("B", tb)):
                    txt = core.tonal_inner_text(tt[n], "  ") if n in tt else "linear"
                    colr = None if n in tt else c["muted"]
                    s += (f'<tr><td style="padding-right:10px">{html.escape(_ink_abbr(n) if n != "Master" else n) if tag == "A" else ""}</td>'
                          f'<td style="color:{c["muted"]};padding-right:6px">{tag}</td>'
                          f'<td{(" style=color:" + colr) if colr else ""}>{html.escape(txt)}</td></tr>')
        s += "</table>"
        s += (f'<div style="color:{c["muted"]};margin-top:3px">Eingang→Ausgang in %; Diagramm: '
              f'Linearisierung ▸ Dot Gain.</div>')
        return s

    def _solids_html(self, d, c, col_a, col_b):
        ca, cb = d.get("cal_a"), d.get("cal_b")
        if ca is None:
            return ""

        def solid(cal, name):
            cl = cal.colors.get(name) if cal else None
            if not cl or not cl.ink_points:
                return None
            clip = cl.clip if cl.clip else 100.0
            return clip, core._lab_at_ink_percent(cl.ink_points, clip)

        names = [n for n in core.CANONICAL_INK_ORDER if n in ca.colors] or list(ca.colors)
        s = self._sec("Sättigungspunkte")
        s += '<table cellspacing="0" cellpadding="1" style="margin-top:2px">'
        if cb is None:
            for n in names:
                r = solid(ca, n)
                if r:
                    s += (f'<tr><td style="padding-right:8px">{html.escape(n)}</td>'
                          f'<td style="color:{c["muted"]};padding-right:8px">{r[0]:.0f} %</td>'
                          f'<td>{_lab_txt(r[1])}</td></tr>')
        else:
            s += (f'<tr><td></td><td style="color:{c["muted"]};padding-right:8px">Clip A/B</td>'
                  f'<td style="color:{c["muted"]}">ΔE76</td></tr>')
            for n in names:
                ra, rb = solid(ca, n), solid(cb, n)
                if ra and rb:
                    de = float(core.delta_e76(ra[1], rb[1]))
                    colr = c["err"] if de > 3 else (c["warn"] if de > 2 else c["ok"])
                    s += (f'<tr><td style="padding-right:8px">{html.escape(n)}</td>'
                          f'<td style="color:{c["muted"]};padding-right:8px">'
                          f'{ra[0]:.0f} / {rb[0]:.0f} %</td>'
                          f'<td style="color:{colr}"><b>{de:.1f}</b></td></tr>')
        return s + "</table>"

    # ------------------------------------------------------------------
    # 3D-Ansicht
    def _switch_view(self, *_):
        is3d = self.act_v_3d.isChecked()
        isc = self.act_v_curves.isChecked()
        isz = self.act_v_cert.isChecked()
        isl = self.act_v_lam.isChecked()
        self.stack.setCurrentIndex(1 if is3d else (2 if isc else (3 if isz else (4 if isl else 0))))
        self.opt3d.setVisible(is3d)
        self.opt3d_hint.setVisible(is3d and self.show_hints)
        self.optc.setVisible(isc)
        self.optz.setVisible(isz)
        self._update_file_checks()
        if isz:
            self._refresh_cert()
        if isl:
            self._refresh_lam()
        if not is3d and not isc and not isz and not isl and self._out_dirty:
            self._render_log()
        if is3d and self.canvas is not None:
            self._sync_spot_controls()
            if self._dirty_3d:
                self._redraw_3d(keep_view=True)
            self.canvas.draw_idle()
        if isc and self.canvas_c is not None:
            self.canvas_c.draw_idle()

    def _view_items(self):
        d = self.analysis
        items = []
        if d is None:
            return items
        if d.get("prof_a") is not None:
            items.append(("A", d["prof_a"], "A: " + _short(d["a"])))
        if d.get("prof_b") is not None:
            items.append(("B", d["prof_b"], "B: " + _short(d["b"])))
        if d.get("ref") is not None:
            items.append(("R", d["ref"], d.get("ref_label") or "Referenz"))
        return items

    def _setup_3d(self):
        items = self._view_items()
        if not (core.HAVE_MPL and core.HAVE_SCIPY) or not items:
            self.hint3d.setText("3D-Gamut nicht verfügbar (fehlende Pakete oder kein Druckerprofil).")
            self.hint3d.setVisible(True)
            if self.canvas is not None:
                self.canvas.setVisible(False)
            return
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        if self.canvas is None:
            self.canvas = FigureCanvasQTAgg(Figure(figsize=(8, 6)))
            self.canvas.setMinimumHeight(300)
            self.canvas.setAcceptDrops(False)
            self.canvas.mpl_connect("motion_notify_event", self._on_3d_motion)
            self.canvas.installEventFilter(self)
            self.v3l.addWidget(self.canvas, 1)
        self.hint3d.setVisible(False); self.canvas.setVisible(True)
        keys = [k for k, _p, _l in items]
        for combo in (self.combo_vol, self.combo_wire):
            combo.blockSignals(True); combo.clear()
        for _k, _p, label in items:
            self.combo_vol.addItem(label); self.combo_wire.addItem(label)
        self.combo_wire.addItem("Kein Hüllvolumen")
        self.combo_vol.setCurrentIndex(0)
        prof = {k: p for k, p, _l in items}
        other = "B" if "B" in keys else ("R" if "R" in keys else None)
        if "A" in keys and other:
            # Vergleich: kleineres Hüllvolumen farbig, größeres als graue Hülle
            va = core.profile_hull_volume(prof["A"])
            vo = core.profile_hull_volume(prof[other])
            if va is not None and vo is not None and vo < va:
                self.combo_vol.setCurrentIndex(keys.index(other))
                self.combo_wire.setCurrentIndex(keys.index("A"))
            else:
                self.combo_wire.setCurrentIndex(keys.index(other))
        else:
            self.combo_wire.setCurrentIndex(len(items))
        for combo in (self.combo_vol, self.combo_wire):
            combo.blockSignals(False)
        self._prev_vol = self.combo_vol.currentIndex()
        self._prev_wire = self.combo_wire.currentIndex()
        self._redraw_3d(keep_view=False)

    def _on_style_changed(self, _i=0):
        self.gamut_style = self.combo_style.currentData() or "gbd"
        self._redraw_3d(keep_view=True)
        self._save_settings()

    def _on_vol_changed(self, i):
        """Nie dasselbe Profil in beiden Darstellungen: kollidiert die Wahl mit der Hülle,
        bekommt die Hülle das bisherige Profil des Volumen-Feldes (Tausch)."""
        n = len(self._view_items())
        if i < n and i == self.combo_wire.currentIndex() and self._prev_vol != i:
            self.combo_wire.setCurrentIndex(self._prev_vol)
        self._prev_vol = self.combo_vol.currentIndex()
        self._prev_wire = self.combo_wire.currentIndex()
        self._redraw_3d(keep_view=True)

    def _on_wire_changed(self, i):
        """Gegenstück: kollidiert die Hüllen-Wahl mit dem Volumen, bekommt das Volumen das
        bisherige Profil der Hülle. War die Hülle vorher 'Kein Hüllvolumen', nimmt das
        Volumen ein anderes vorhandenes Profil; gibt es keins, bleibt die Hülle aus."""
        n = len(self._view_items())
        if i < n and i == self.combo_vol.currentIndex():
            old = self._prev_wire
            if old < n and old != i:
                self.combo_vol.setCurrentIndex(old)
            else:
                other = next((k for k in range(n) if k != i), None)
                if other is not None:
                    self.combo_vol.setCurrentIndex(other)
                else:
                    self.combo_wire.setCurrentIndex(old)
        self._prev_vol = self.combo_vol.currentIndex()
        self._prev_wire = self.combo_wire.currentIndex()
        self._redraw_3d(keep_view=True)

    # ------------------------------------------------------------------
    # Tonwertkurven
    def _curve_cals(self):
        """Alle geladenen Kalibrierungen (A, B) mit Beschriftung - unabhaengig von der Auswahl."""
        d = self.analysis
        if d is None:
            return [], []
        cals, labels = [], []
        if d.get("cal_a") is not None:
            cals.append(d["cal_a"]); labels.append(_short(d["a"]))
        if d.get("cal_b") is not None:
            cals.append(d["cal_b"]); labels.append(_short(d["b"]))
        return cals, labels

    def _curve_cals_shown(self):
        """Wie _curve_cals, ausgeblendete Dateien als None (Linienstil A/B bleibt erhalten)."""
        cals, labels = self._curve_cals()
        tags = ["A", "B"]
        return [None if tags[i] in self.hidden_files else cl for i, cl in enumerate(cals)], labels

    def _visible_curves(self):
        if not self.curve_checks:
            return None
        return {n for n in self.curve_checks if n not in self.curve_hidden}

    def _setup_curves(self):
        cals, _labels = self._curve_cals()
        if not core.HAVE_MPL or not cals:
            self.curve_mode_bar.setVisible(False)
            self.hintc.setText("Tonwertkurven nicht verfügbar (fehlende Pakete oder keine Kalibrierung).")
            self.hintc.setVisible(True)
            if self.canvas_c is not None:
                self.canvas_c.setVisible(False)
            return
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        if self.canvas_c is None:
            self.canvas_c = FigureCanvasQTAgg(Figure(figsize=(8, 6)))
            self.canvas_c.setMinimumHeight(300)
            self.canvas_c.setAcceptDrops(False)
            self.vcl.addWidget(self.canvas_c, 1)
        self.hintc.setVisible(False); self.canvas_c.setVisible(True)
        self.curve_mode_bar.setVisible(True)
        self._build_curve_checks()
        self._redraw_curves()

    def _build_curve_checks(self):
        """Kanalliste der Seitenleiste: je Eintrag Farbfeld · Kürzel · Checkbox; „Master“ (schwarz) zuerst. Welche Einträge
        wählbar sind, hängt von der Darstellung ab (_update_curve_enabled)."""
        cals, _l = self._curve_cals()
        while self.curve_box.count():
            it = self.curve_box.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        self.curve_checks, self.curve_labels, self.curve_swatches = {}, {}, {}
        cols = 5
        for i, name in enumerate(["Master"] + core.tone_curve_names(cals)):
            cell = QWidget(); row = QHBoxLayout(cell)
            row.setContentsMargins(0, 0, 0, 0); row.setSpacing(3)
            col = core.master_plot_color(self.dark) if name == "Master" else core.ink_plot_color(name, self.dark)
            sw = QLabel("■"); sw.setFixedWidth(12)
            sw.setStyleSheet(f"color:{col};font-size:14px;")
            lab = QLabel("Master" if name == "Master" else _ink_abbr(name))
            cb = QCheckBox(); cb.setChecked(name not in self.curve_hidden)
            tip = "Master (Dot-Gain-Korrektur für alle Kanäle)" if name == "Master" else name
            cb.setToolTip(tip); sw.setToolTip(tip); lab.setToolTip(tip)
            lab.mousePressEvent = (lambda ev, c=cb: c.click() if c.isEnabled() else None)   # Klick aufs Kürzel schaltet mit
            cb.toggled.connect(lambda on, n=name: self._on_curve_toggled(n, on))
            row.addWidget(sw); row.addWidget(lab); row.addWidget(cb); row.addStretch(1)
            self.curve_box.addWidget(cell, i // cols, i % cols)
            self.curve_checks[name] = cb; self.curve_labels[name] = lab; self.curve_swatches[name] = sw
        self._update_curve_enabled()

    def _curve_available(self):
        """Namen der Kanäle, die in der aktuellen Darstellung im Diagramm vorkommen können."""
        names = list(self.curve_checks)
        if self.curve_mode in ("dotgain", "sim"):
            keep = {"Master", "Cyan", "Magenta", "Yellow", "Black"}
            cals, _l = self._curve_cals()
            for cal in cals:
                keep |= set(core.tonal_corrections(cal))
            return {n for n in names if n in keep}
        return {n for n in names if n != "Master"}

    def _update_curve_enabled(self):
        """Nicht vorhandene Kanäle der Darstellung ausgrauen (Tonwert/L*: ohne Master; Dot Gain/Correction: nur
        Master, C, M, Y, K)."""
        avail = self._curve_available()
        for name, cb in self.curve_checks.items():
            on = name in avail
            cb.setEnabled(on)
            self.curve_labels[name].setEnabled(on)
            self.curve_swatches[name].setEnabled(on)
            self.curve_swatches[name].setStyleSheet(
                f"color:{(core.master_plot_color(self.dark) if name == 'Master' else core.ink_plot_color(name, self.dark)) if on else self.colors['border']};"
                "font-size:14px;")

    def _update_curve_help(self):
        """Erklaertexte als Tooltip der Umschalter Tonwert / L*-Verlauf (mit „i“ ausgeblendet)."""
        if not getattr(self, "show_hints", True):
            for b in (self.btn_mode_tone, self.btn_mode_l, self.btn_mode_sim, self.btn_mode_dg):
                b.setToolTip("")
            return
        self.btn_mode_tone.setToolTip(
            "Tonwert = relativer Farbabstand (ΔE76) zum Papier, auf den Sättigungspunkt "
            "(Clip) normiert (Prinzip ISO 20654).\nPunkt = Sättigungspunkt, gepunktet = ideal "
            "linear. A durchgezogen, B gestrichelt.")
        self.btn_mode_l.setToolTip(
            "L*-Verlauf = gemessene Helligkeit L* über dem Farbauftrag.\nPunkt = "
            "Sättigungspunkt. A durchgezogen, B gestrichelt.")
        self.btn_mode_sim.setToolTip(
            "Correction: zeigt im Dot-Gain-Diagramm die vorgeschlagenen Kurven (Master, C/M/Y/K) aus der Ansicht "
            "„Laminat“ (Annäherung des laminierten an den unlaminierten Druck).\nDünn = aktuelle Kurven der PMM, "
            "gestrichelt = Vorschlag. Braucht zwei Certify-Reports (ohne / mit Laminat); die Kanäle folgen der "
            "Auswahl links. Unter dem Diagramm stehen die Änderungen je Stützpunkt (→ neuer Wert).")
        self.btn_mode_dg.setToolTip(
            "Dot-Gain-Korrektur aus der PMM (TonalCorrection, Master und Kanäle): Differenz "
            "Ausgang − Eingang in %-Punkten über dem Eingangs-Tonwert.\nPunkte = Stützpunkte der "
            "Kurve. A durchgezogen, B gestrichelt. Der Master ist immer sichtbar, die Kanäle "
            "folgen der Auswahl links.")

    def _sim_curve_data(self):
        """Kurvenvorschlag der Ansicht Laminat fuer das Dot-Gain-Diagramm {Name: (x, aktuell, Vorschlag)}; None ausser im
        Modus Simulation, {} wenn kein Vorschlag berechnet werden kann."""
        if self.curve_mode != "sim":
            return None
        sel = self._lam_select()
        if sel is None:
            return {}
        ro, rl, rt = sel
        try:
            curves, _cal = self._lam_curves()
            sg = laminat.suggest(rt, ro, rl, curves)
        except Exception:
            return {}
        if not sg:
            return {}
        xs = list(laminat.NODES)
        out = {"Master": (xs, sg["master"]["cur"], sg["master"]["new"])}
        for name, ch in sg["ch"].items():
            if ch["shown"]:
                out[name] = (xs, ch["cur"], ch["new"])
        return out

    def _set_curve_mode(self, mode):
        self.curve_mode = mode
        self.btn_mode_tone.setChecked(mode == "tone"); self.btn_mode_l.setChecked(mode == "lstar")
        self.btn_mode_dg.setChecked(mode == "dotgain"); self.btn_mode_sim.setChecked(mode == "sim")
        if self.curve_checks:
            self._update_curve_enabled()
        self._redraw_curves()
        self._refresh_output()

    def _on_curve_toggled(self, name, on):
        (self.curve_hidden.discard if on else self.curve_hidden.add)(name)
        self._redraw_curves()
        self._refresh_output()

    def _set_all_curves(self, on):
        for name, cb in self.curve_checks.items():
            if not cb.isEnabled():                    # nur Kanäle der aktuellen Darstellung
                continue
            cb.blockSignals(True); cb.setChecked(on); cb.blockSignals(False)
            (self.curve_hidden.discard if on else self.curve_hidden.add)(name)
        self._redraw_curves()
        self._refresh_output()

    def _redraw_curves(self):
        if self.canvas_c is None or self.analysis is None:
            return
        cals, labels = self._curve_cals_shown()
        visible = self._visible_curves()
        fig = self.canvas_c.figure
        fig.clear()
        ax = fig.add_subplot(111)
        try:
            core.draw_tone_curves(ax, cals, labels, dark=self.dark, visible=visible,
                                  mode=self.curve_mode, sim=self._sim_curve_data())
            if self.curve_mode != "sim":              # Correction legt Diagramm und Tabelle selbst an
                fig.subplots_adjust(left=0.08, right=0.97, bottom=0.09, top=0.97)
        except Exception:
            self._log("\n--- FEHLER Tonwertkurven ---\n" + traceback.format_exc(), "err")
        self.canvas_c.draw_idle()

    def _selection(self):
        items = self._view_items()
        vi, wi = self.combo_vol.currentIndex(), self.combo_wire.currentIndex()
        vol = items[vi] if 0 <= vi < len(items) else None
        wire = items[wi] if 0 <= wi < len(items) else None
        return vol, wire

    def _current_view(self):
        try:
            ax = self.canvas.figure.axes[0]
            return ax.elev, ax.azim
        except Exception:
            return 24, -62

    def eventFilter(self, obj, ev):
        """Zwei-Finger-Wischen (horizontales Scrollen) auf dem Touchpad dreht das 3D-Gamut um die L-Achse."""
        if obj is self.canvas and ev.type() == QEvent.Wheel and self.act_v_3d.isChecked():
            ad, pd = ev.angleDelta(), ev.pixelDelta()
            dx, dy = (ad.x(), ad.y()) if not ad.isNull() else (pd.x() * 2, pd.y() * 2)
            if abs(dx) > abs(dy):
                self._rotate(-dx / 120.0 * TOUCH_ROTATE_DEG)
                ev.accept()
                return True
        return super().eventFilter(obj, ev)

    def _rotate(self, step):
        if self.canvas is None or not self.act_v_3d.isChecked() or not self.canvas.isVisible():
            return
        try:
            ax = self.canvas.figure.axes[0]
            ax.view_init(elev=ax.elev, azim=ax.azim + step)
            self.canvas.draw_idle()
        except Exception:
            pass

    def _redraw_3d(self, keep_view=True):
        if self.canvas is None or self.analysis is None:
            return
        elev, azim = self._current_view() if keep_view else (24, -62)
        vol, wire = self._selection()
        fig = self.canvas.figure
        fig.clear()
        fig.set_facecolor(self.colors["tb"] if self.dark else "#ffffff")
        ax = fig.add_subplot(111, projection="3d")
        try:
            spots = self._spot_data() if self._spots_on() else []
            core.draw_gamut_3d(ax, vol[1] if vol else None, vol[2] if vol else None,
                               wire[1] if wire else None, wire[2] if wire else None,
                               dark=self.dark, transparent=self.chk_trans.isChecked(),
                               elev=elev, azim=azim, spots=spots, style=self.gamut_style)
            fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
            self._spot_hover = self._spot_hover_points(spots)
        except Exception:
            self._spot_hover = []
            self._log("\n--- FEHLER 3D-Darstellung ---\n" + traceback.format_exc(), "err")
        self._dirty_3d = False
        self.canvas.draw_idle()

    # --- Spotfarben in der 3D-Ansicht
    def _spots_on(self):
        return (self.combo_spots.currentData() or "off") != "off"

    def _sync_spot_controls(self):
        reps = self._cert_reps()
        n = sum(1 for _t, r in reps for p in r["patches"] if p["kind"] == "spot")
        have = n > 0
        on = have and self._spots_on()
        two = len(reps) > 1
        self.spot_ab.setVisible(two)
        self.spot_ab.setEnabled(on)
        self.combo_spots.setEnabled(have)
        self.chk_pred.setEnabled(on)
        self.lbl_spots.setText("" if have else "Certify-Report laden (Datei ▸ Certify-Report "
                               "hinzufügen), um Spotfarben zu zeigen.")
        self.lbl_spots.setVisible(not have)

    def _spot_pred(self, tag, rep, prof):
        """Profil-Vorhersage je Spotfarbe (gemeinsame Bewertung mit ProofView, spot_rating):
        Lab -> Profil -> Lab, relativ farbmetrisch."""
        r = certify_view.spot_ratings(rep, prof)
        return None if r is None else {n: tuple(v[2]) for n, v in r.items()}

    def _spot_data(self):
        """Spotfarben der geladenen Reports (je A/B) fuer draw_gamut_3d."""
        sel = self.combo_spots.currentData() or "both"
        if sel == "off":
            return []
        want_pred = self.chk_pred.isChecked()
        out = []
        reps = self._cert_reps()
        show = {"A": self.chk_spot_a.isChecked(), "B": self.chk_spot_b.isChecked()}
        for tag, rep in reps:
            if len(reps) > 1 and not show.get(tag, True):
                continue
            _cal, prof = self._cal_prof_cert(tag)
            need = want_pred or sel == "overtol"
            preds = self._spot_pred(tag, rep, prof) if (need and prof is not None) else None
            ratings = certify_view.spot_ratings(rep, prof) if prof is not None else None
            ratings = ratings or {}
            outside = {n for n, v in ratings.items() if v[1] != spot_rating.INSIDE}
            far = {n for n, v in ratings.items() if v[1] == spot_rating.OUTSIDE}
            for p in rep["patches"]:
                if p["kind"] != "spot":
                    continue
                if sel == "100" and not p["name"].endswith("100%"):
                    continue
                if sel == "50" and not p["name"].endswith("50%"):
                    continue
                if sel == "outside" and p["name"] not in outside:
                    continue
                if sel == "overtol":
                    tol = certify_view.patch_tol(p, rep.get("summary"))
                    pr = (preds or {}).get(p["name"])
                    # Profil erreicht die Referenz (nicht außerhalb, Vorhersage <= Spot-Toleranz),
                    # die Messung liegt aber ueber dE 4
                    if (p["name"] in far or pr is None or tol is None
                            or p["dE"] <= SPOT_OVER_DE
                            or certify_view.dE00(pr, p["ref"]) > tol):
                        continue
                out.append(dict(name=p["name"], ref=p["ref"], meas=p["meas"], dE=p["dE"], tag=tag,
                                tag_color=certify_view.TAG_COLORS[tag],
                                pred=((preds or {}).get(p["name"]) if want_pred else None),
                                outside=p["name"] in outside,
                                rating=ratings.get(p["name"])))
        return out

    def _spot_hover_points(self, spots):
        """Punkte (Messung, Referenz, Vorhersage) mit Tooltip-Text fuer die Maus ueber der 3D-Ansicht."""
        pts = []
        for s in spots:
            lines = [f'{certify_view.patch_display_name(dict(kind="spot", name=s["name"]))}'
                     + (f' ({s["tag"]})' if len(self._cert_reps()) > 1 else ""),
                     f'Referenz   {_lab_txt(s["ref"])}',
                     f'Messung   {_lab_txt(s["meas"])}   dE {s["dE"]:.2f}']
            if s["pred"] is not None:
                dpm = certify_view.dE00(s["pred"], s["meas"])
                dpr = certify_view.dE00(s["pred"], s["ref"])
                lines.append(f'Vorhersage {_lab_txt(s["pred"])}')
                lines.append(f'Profil ↔ Referenz dE {dpr:.2f} · Vorhersage ↔ Messung dE {dpm:.2f}')
            rt = s.get("rating")
            lines.append(spot_rating.label(rt[0]) if rt else "Farbraum nicht prüfbar")
            txt = "\n".join(lines)
            for key in ("meas", "ref", "pred"):
                v = s.get(key)
                if v is not None:
                    pts.append(((v[1], v[2], v[0]), txt))
        return pts

    def _on_3d_motion(self, ev):
        if not self._spot_hover or ev.inaxes is None or ev.x is None:
            return
        try:
            from mpl_toolkits.mplot3d import proj3d
            ax = self.canvas.figure.axes[0]
            M = ax.get_proj()
            best, bd = None, 14.0 ** 2
            for (x, y, z), txt in self._spot_hover:
                x2, y2, _z2 = proj3d.proj_transform(x, y, z, M)
                px, py = ax.transData.transform((x2, y2))
                d = (px - ev.x) ** 2 + (py - ev.y) ** 2
                if d < bd:
                    best, bd = txt, d
            if best is not None:
                QToolTip.showText(QCursor.pos(), best, self.canvas)
            else:
                QToolTip.hideText()
        except Exception:
            pass


    # ------------------------------------------------------------------
    # Zertifizierung (PrintFactory Certify)
    # ------------------------------------------------------------------
    # Laminat-Ansicht
    def _lam_reports(self):
        return self.certs["A"] + self.certs["B"]

    def _build_lam_view(self):
        self.viewl = QWidget(); vl = QVBoxLayout(self.viewl)
        vl.setContentsMargins(0, 0, 0, 0); vl.setSpacing(0)
        self.lam_steps = QLabel(); self.lam_steps.setTextFormat(Qt.RichText)
        self.lam_steps.setContentsMargins(12, 8, 12, 0)
        vl.addWidget(self.lam_steps)
        bar = QWidget(); bl = QHBoxLayout(bar); bl.setContentsMargins(10, 8, 10, 4); bl.setSpacing(6)
        self.cb_lam_ol = QComboBox(); self.cb_lam_lam = QComboBox()
        for cb in (self.cb_lam_ol, self.cb_lam_lam):
            cb.setMinimumWidth(180); cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(18)
            cb.currentIndexChanged.connect(self._lam_changed)
        self.btn_lam_swap = QToolButton(); self.btn_lam_swap.setText("⇄")
        self.btn_lam_swap.setToolTip("ohne / mit Laminat vertauschen")
        self.btn_lam_swap.clicked.connect(self._swap_lam)
        bl.addWidget(QLabel("ohne Laminat:")); bl.addWidget(self.cb_lam_ol, 1)
        bl.addWidget(self.btn_lam_swap)
        bl.addWidget(QLabel("mit Laminat:")); bl.addWidget(self.cb_lam_lam, 1)
        self.btn_lam_add = QPushButton("Certify-Report hinzufügen …")
        self.btn_lam_add.clicked.connect(self._add_cert)
        self.btn_lam_sim = QPushButton("Simulation ansehen ▸")
        self.btn_lam_sim.setToolTip("Zertifizierung mit Simulation: A = ohne Laminat, B = erwartete Werte mit den Kurven")
        self.btn_lam_sim.clicked.connect(self._lam_show_sim)
        self.btn_lam_more = QToolButton(); self.btn_lam_more.setText("Mehr …"); self.btn_lam_more.setCheckable(True)
        self.btn_lam_more.setToolTip("Ziel-Report wählen und ohne/mit vertauschen")
        self.btn_lam_more.toggled.connect(self._lam_more_toggled)
        bl.addWidget(self.btn_lam_add); bl.addWidget(self.btn_lam_sim); bl.addWidget(self.btn_lam_more)
        vl.addWidget(bar)
        self.lam_bar2 = QWidget(); b2 = QHBoxLayout(self.lam_bar2); b2.setContentsMargins(10, 0, 10, 6); b2.setSpacing(6)
        self.cb_lam_tgt = QComboBox(); self.cb_lam_tgt.setMinimumWidth(180)
        self.cb_lam_tgt.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_lam_tgt.setMinimumContentsLength(18)
        self.cb_lam_tgt.setToolTip("Unlaminierter Report OHNE Kurven = Ziel der Korrektur. Mit aktiven Kurven in der "
                                   "PMM hier den Report vom ersten Durchlauf (ohne Kurven) wählen.")
        self.cb_lam_tgt.currentIndexChanged.connect(self._refresh_lam)
        self.btn_lam_copy = QPushButton("Vorschlag kopieren")
        self.btn_lam_copy.clicked.connect(self._copy_lam_suggestion)
        b2.addWidget(QLabel("Ziel (ohne Laminat, ohne Kurven):")); b2.addWidget(self.cb_lam_tgt, 1)
        b2.addWidget(self.btn_lam_copy)
        vl.addWidget(self.lam_bar2)
        self.btn_lam_swap.setVisible(False); self.lam_bar2.setVisible(False)
        self._lam_more_auto = False
        self._lam_sugg_text = ""
        self.lam_text = QTextBrowser(); self.lam_text.setOpenLinks(False)
        self.lam_text.setAcceptDrops(False)
        vl.addWidget(self.lam_text, 1)
        self._lam_names = []

    def _lam_more_toggled(self, on):
        """„Mehr …“: Tauschen (⇄) und Ziel-Report; öffnet sich von selbst, wenn die PMM aktive Kurven hat."""
        self.btn_lam_swap.setVisible(bool(on)); self.lam_bar2.setVisible(bool(on))

    def _lam_show_sim(self):
        """Weiter zu Schritt 4: Zertifizierung mit eingeschalteter Simulation."""
        self.act_v_cert.setChecked(True)
        self._switch_view()
        if self.btn_cert_sim.isEnabled() and not self.btn_cert_sim.isChecked():
            self.btn_cert_sim.setChecked(True)

    @staticmethod
    def _guess_lam(path):
        """„ol“ / „lam“ nach Teilen des Dateinamens (…_oL.pdf, …_mL.pdf, …_ML.pdf), sonst None."""
        name = os.path.splitext(os.path.basename(path or ""))[0]
        toks = {t.lower() for t in re.split(r"[ _\-.()]+", name)}
        if toks & {"ol", "olpdf", "ohne"}:
            return "ol"
        if toks & {"ml", "mlpdf", "mit", "lam"}:
            return "lam"
        return None

    def _lam_steps_html(self, n, have_sugg):
        """Schrittleiste: 1 ohne Laminat laden · 2 mit Laminat laden · 3 Vorschlag prüfen · 4 Simulation."""
        c = self._cert_colors()
        labels = ["Report ohne Laminat laden", "Report mit Laminat laden", "Vorschlag prüfen",
                  "Simulation in Zertifizierung"]
        done = [n >= 1, n >= 2, bool(have_sugg), getattr(self, "_sim", None) is not None]
        cur = next((i for i, d in enumerate(done) if not d), None)
        parts = []
        for i, (t, d) in enumerate(zip(labels, done)):
            if d:
                parts.append(f'<span style="color:{c["ok"]}">✓</span> <span style="color:{c["muted"]}">{t}</span>')
            elif i == cur:
                parts.append(f'<b style="color:{c["fg"]}">{i + 1}  {t}</b>')
            else:
                parts.append(f'<span style="color:{c["muted"]}">{i + 1}  {t}</span>')
        return "&nbsp;&nbsp;›&nbsp;&nbsp;".join(parts)

    def _copy_lam_suggestion(self):
        if self._lam_sugg_text:
            QGuiApplication.clipboard().setText(self._lam_sugg_text)
            self.statusBar().showMessage("Kurvenvorschlag in die Zwischenablage kopiert.", 4000)

    def _swap_lam(self):
        a, b = self.cb_lam_ol.currentIndex(), self.cb_lam_lam.currentIndex()
        self.cb_lam_ol.blockSignals(True); self.cb_lam_lam.blockSignals(True)
        self.cb_lam_ol.setCurrentIndex(b); self.cb_lam_lam.setCurrentIndex(a)
        self.cb_lam_ol.blockSignals(False); self.cb_lam_lam.blockSignals(False)
        self._lam_changed()

    def _lam_changed(self, *_):
        """Auswahl in der Ansicht Laminat geaendert: Zertifizierung zieht mit (A = ohne Laminat, B = mit Laminat)."""
        self._follow_lam_order()
        self._refresh_lam()
        self._refresh_cert()

    def _follow_lam_order(self):
        """Liegt der Report „ohne Laminat“ in Slot B und „mit Laminat“ in Slot A, werden die Slots getauscht."""
        reps = self._lam_reports()
        i, j = self.cb_lam_ol.currentIndex(), self.cb_lam_lam.currentIndex()
        if len(reps) < 2 or not (0 <= i < len(reps) and 0 <= j < len(reps)) or i == j:
            return False
        so, sl = reps[i].get("_slot", "A"), reps[j].get("_slot", "A")
        if not (so == "B" and sl == "A"):
            return False
        self._sim_off()
        self.certs = {"A": self.certs["B"], "B": self.certs["A"]}
        self.cert_cur = {"A": self.cert_cur["B"], "B": self.cert_cur["A"]}
        for tag in ("A", "B"):
            for r in self.certs[tag]:
                r["_slot"] = tag
        return True

    def _refresh_lam(self, *_):
        if not hasattr(self, "lam_text") or not hasattr(self, "act_v_lam") or not self.act_v_lam.isChecked():
            return
        reps = self._lam_reports()
        paths = [r.get("path") for r in reps]
        if paths != self._lam_names:                       # Auswahl nur bei geaenderter Berichtsliste neu
            old = self._lam_names
            def _was(cb, off=0):                           # bisher gewaehlter Pfad (Auswahl bleibt nach Pfad erhalten)
                k = cb.currentIndex() - off
                return old[k] if 0 <= k < len(old) else None
            prev = {id(self.cb_lam_ol): _was(self.cb_lam_ol), id(self.cb_lam_lam): _was(self.cb_lam_lam),
                    id(self.cb_lam_tgt): _was(self.cb_lam_tgt, 1)}
            self._lam_names = paths
            self._lam_more_auto = False
            g = [self._guess_lam(pp) for pp in paths]
            d_ol = g.index("ol") if "ol" in g else 0
            d_lam = g.index("lam") if "lam" in g else (1 if d_ol == 0 else 0)
            if d_lam == d_ol:
                d_lam = 1 if d_ol == 0 else 0
            guessed = "ol" in g and "lam" in g
            for cb, dflt in ((self.cb_lam_ol, d_ol), (self.cb_lam_lam, d_lam)):
                cb.blockSignals(True); cb.clear()
                for r in reps:
                    h = r.get("header", {})
                    cb.addItem(f"{os.path.basename(r.get('path', ''))} · {h.get('date', '')[:10]}")
                if reps:
                    k = paths.index(prev[id(cb)]) if prev[id(cb)] in paths else dflt
                    cb.setCurrentIndex(min(k, len(reps) - 1))
                cb.blockSignals(False)
            self.cb_lam_tgt.blockSignals(True); self.cb_lam_tgt.clear()
            self.cb_lam_tgt.addItem("wie „ohne Laminat“")
            for r in reps:
                self.cb_lam_tgt.addItem(os.path.basename(r.get("path", "")))
            if prev[id(self.cb_lam_tgt)] in paths:
                self.cb_lam_tgt.setCurrentIndex(paths.index(prev[id(self.cb_lam_tgt)]) + 1)
            self.cb_lam_tgt.blockSignals(False)
            if guessed and len(reps) >= 2 and self._follow_lam_order():   # Reihenfolge nach Dateinamen: Zertifizierung zieht mit
                self._lam_names = []
                return self._refresh_lam()
        c = self._cert_colors()
        self.btn_lam_add.setVisible(len(reps) < 2); self.btn_lam_sim.setVisible(len(reps) >= 2)
        self.lam_steps.setVisible(self.show_hints)
        self.lam_steps.setText(self._lam_steps_html(len(reps), False))
        if len(reps) < 2:
            self.lam_text.setHtml(
                f'<div style="margin:16px 14px;color:{c["muted"]}">Für das Laminat-Modell werden zwei '
                'Certify-Reports derselben PMM/Variante gebraucht: einmal ohne, einmal mit Laminat '
                '(Datei ▸ „Certify-Report hinzufügen …“).</div>')
            return
        i, j = self.cb_lam_ol.currentIndex(), self.cb_lam_lam.currentIndex()
        if i < 0 or j < 0 or i == j:
            self.lam_text.setHtml(f'<div style="margin:16px 14px;color:{c["muted"]}">Bitte zwei '
                                  'verschiedene Reports wählen.</div>')
            return
        ro, rl = reps[i], reps[j]
        try:
            res = laminat.fit(ro, rl)
            warns = laminat.check(ro, rl, res)
            uri = None
            if res is not None:
                b64 = laminat.chart_png_b64(res, dark=self.dark)
                uri = None if b64 is None else "data:image/png;base64," + b64
            cw = max(420, min(760, self.lam_text.viewport().width() - 60))
            extra = ""
            self._lam_sugg_text = ""
            if res is not None:
                ti = self.cb_lam_tgt.currentIndex() - 1
                rt = reps[ti] if 0 <= ti < len(reps) else ro
                cal = None
                for tg in ("A", "B"):
                    cal = self._cal_prof_cert(tg)[0]
                    if cal is not None:
                        break
                curves = core.tonal_corrections(cal) if cal is not None else {}
                note = None
                if curves and rt is ro:
                    note = ("Die PMM hat aktive Kurven, das Ziel ist aber der Report „ohne Laminat“ – als Ziel den "
                            "unlaminierten Report OHNE Kurven wählen (Auswahl „Ziel“ oben).")
                elif cal is None:
                    note = "Keine PMM geladen: aktuelle Kurven werden als linear angenommen."
                if note and curves and rt is ro and not self._lam_more_auto:   # Ziel-Auswahl von selbst öffnen
                    self._lam_more_auto = True
                    self.btn_lam_more.setChecked(True)
                sg = laminat.suggest(rt, ro, rl, curves)
                self.lam_steps.setText(self._lam_steps_html(len(reps), sg is not None))
                self._lam_sugg_text = laminat.suggestion_text(sg)
                extra = laminat.suggestion_html(sg, c, note, hints=self.show_hints)
            self.lam_text.setHtml(laminat.report_html(
                res, warns, c, names=(os.path.basename(ro["path"]), os.path.basename(rl["path"])),
                chart_src=uri, chart_w=cw, extra=extra, hints=self.show_hints))
        except Exception as e:                              # nie die GUI wegen einer Auswertung abstuerzen
            self.lam_text.setHtml(f'<div style="margin:16px 14px;color:{c["err"]}">Laminat-Auswertung '
                                  f'fehlgeschlagen: {html.escape(str(e))}</div>')

    def _build_cert_view(self):
        self.viewz = QWidget(); vz = QVBoxLayout(self.viewz)
        vz.setContentsMargins(0, 0, 0, 0); vz.setSpacing(0)
        self.hintz = QLabel("Noch kein Certify-Report – Datei ▸ „Certify-Report hinzufügen …“ "
                            "oder die PDF ins Fenster ziehen.")
        self.hintz.setAlignment(Qt.AlignCenter); self.hintz.setObjectName("muted")
        self.hintz.setWordWrap(True)
        self.hint_box = QWidget(); hb = QVBoxLayout(self.hint_box)
        hb.addStretch(1); hb.addWidget(self.hintz)
        self.btn_cert_add2 = QPushButton("Certify-Report hinzufügen …")
        self.btn_cert_add2.setFixedWidth(240)
        self.btn_cert_add2.clicked.connect(self._add_cert)
        hb.addWidget(self.btn_cert_add2, 0, Qt.AlignHCenter); hb.addStretch(1)
        self.cert_split = _ThinSplitter(Qt.Vertical)

        # oben: Dateien | Auswertung (zwei Bereiche, dünne Trennlinie)
        top = _ThinSplitter(Qt.Horizontal)
        self.cert_info = QTextBrowser(); self.cert_info.setOpenLinks(False)
        self.cert_info.setAcceptDrops(False)
        self.cert_eval = QTextBrowser(); self.cert_eval.setOpenLinks(False)
        self.cert_eval.setAcceptDrops(False)
        # Optionen (bleiben beim Scrollen sichtbar)
        self.cert_opts = QWidget(); zl = QVBoxLayout(self.cert_opts)
        zl.setContentsMargins(12, 8, 12, 8); zl.setSpacing(4)
        self.cert_rows_w = {}
        for tag in ("A", "B"):
            w = QWidget(); rl_ = QHBoxLayout(w); rl_.setContentsMargins(0, 0, 0, 0); rl_.setSpacing(6)
            lab = QLabel(f'<b style="color:{certify_view.TAG_COLORS[tag]}">{tag}</b>')
            lab.setTextFormat(Qt.RichText)
            cb = QComboBox(); cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(10)
            btn = QPushButton("×"); btn.setFixedWidth(38); btn.setToolTip(f"Report {tag} entfernen")
            rl_.addWidget(lab); rl_.addWidget(cb, 1); rl_.addWidget(btn)
            cb.activated.connect(lambda i, t=tag: self._cert_pick(t, i))
            btn.clicked.connect(lambda _c=False, t=tag: self._cert_remove(t))
            zl.addWidget(w)
            self.cert_rows_w[tag] = (w, cb)
        lbl = QLabel("Diagramm:"); lbl.setObjectName("muted"); zl.addWidget(lbl)
        self.combo_cert_chart = QComboBox()
        self.combo_cert_chart.addItem("Abweichung Δa*/Δb* (vom Nullpunkt)", "delta")
        self.combo_cert_chart.addItem("Pfeile Referenz → Messung (a*/b*)", "arrows")
        self.combo_cert_chart.setToolTip(
            "Art des Diagramms (Schaltfläche „Diagramm“ über der Tabelle, Strg+D): Abweichung je Feld "
            "(Messung − Referenz) oder Pfeile Referenz → Messung.\n"
            "Zeile anklicken hebt das Feld im Diagramm hervor, Spaltenköpfe sortieren.")
        self.combo_cert_chart.activated.connect(lambda _i: self._redraw_cert_chart())
        zl.addWidget(self.combo_cert_chart)
        lbl = QLabel("Felder:"); lbl.setObjectName("muted"); zl.addWidget(lbl)
        self.combo_cert_filter = QComboBox()
        for label, key in certify_view.FILTERS:
            self.combo_cert_filter.addItem(label, key)
        self.combo_cert_filter.setToolTip("Welche Felder Tabelle und Diagramm zeigen. Bei zwei Reports (A/B) "
                                          "steht der Vergleich der Abweichungen (dE2000) in der Tabelle.")
        self.combo_cert_filter.activated.connect(self._cert_filter_changed)
        zl.addWidget(self.combo_cert_filter)
        self.btn_cert_add = QPushButton("Certify-Report hinzufügen …")
        self.btn_cert_add.clicked.connect(self._add_cert)
        zl.addWidget(self.btn_cert_add)
        zl.addStretch(1)
        top.addWidget(self.cert_info); top.addWidget(self.cert_eval); top.addWidget(self.cert_opts)
        top.setStretchFactor(0, 3); top.setStretchFactor(1, 2); top.setStretchFactor(2, 2)
        top.setSizes([440, 380, 330])
        self.cert_opts.setMinimumWidth(260)

        # unten: Leiste + Tabelle, Diagramm schwebt als Overlay darüber
        self.cert_host = _Host(self._place_cert_overlay)
        hl = QVBoxLayout(self.cert_host); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(0)
        self.cert_strip = QFrame(); self.cert_strip.setObjectName("certstrip")
        sl = QHBoxLayout(self.cert_strip); sl.setContentsMargins(10, 4, 8, 4); sl.setSpacing(8)
        self.lbl_cert_count = QLabel(""); self.lbl_cert_count.setObjectName("muted")
        sl.addWidget(self.lbl_cert_count, 1)
        self.btn_cert_sim = QPushButton("Simulation")
        self.btn_cert_sim.setCheckable(True)
        self.btn_cert_sim.setEnabled(False)
        self.btn_cert_sim.setToolTip("Erwartete Verbesserung mit dem Kurvenvorschlag simulieren: A bleibt, "
                                     "B = Simulation (Auswahl wie in der Ansicht Laminat; braucht Reports ohne und "
                                     "mit Laminat)")
        self.btn_cert_sim.toggled.connect(self._toggle_cert_sim)
        sl.addWidget(self.btn_cert_sim)
        self.btn_cert_chart = QPushButton("Diagramm")
        self.btn_cert_chart.setCheckable(True)
        self.btn_cert_chart.setToolTip("Diagramm über der Tabelle ein-/ausblenden (Strg+D)")
        self.btn_cert_chart.setEnabled(core.HAVE_MPL)
        self.btn_cert_chart.toggled.connect(self._toggle_cert_chart)
        sl.addWidget(self.btn_cert_chart)
        hl.addWidget(self.cert_strip)

        self.cert_table = QTableWidget()
        self.cert_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cert_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cert_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.cert_table.verticalHeader().setVisible(False)
        self.cert_table.setAlternatingRowColors(True)
        self.cert_table.setAcceptDrops(False)
        self.cert_table.setFrameShape(QFrame.NoFrame)
        self.cert_delegate = _OutlineDelegate(self.cert_table)
        self.cert_table.setItemDelegate(self.cert_delegate)
        self.cert_table.itemSelectionChanged.connect(self._cert_selection_changed)
        hl.addWidget(self.cert_table, 1)

        self.cert_overlay = None
        if core.HAVE_MPL:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
            ov = QFrame(self.cert_host); ov.setObjectName("certoverlay")
            ol = QVBoxLayout(ov); ol.setContentsMargins(1, 1, 1, 1); ol.setSpacing(0)
            bar = QFrame(); bar.setObjectName("certoverlaybar")
            bl = QHBoxLayout(bar); bl.setContentsMargins(10, 3, 4, 3)
            self.lbl_cert_overlay = QLabel(""); self.lbl_cert_overlay.setObjectName("muted")
            bx = QToolButton(); bx.setText("×"); bx.setProperty("flat", True)
            bx.setToolTip("Diagramm ausblenden"); bx.clicked.connect(
                lambda: self.btn_cert_chart.setChecked(False))
            bl.addWidget(self.lbl_cert_overlay, 1); bl.addWidget(bx)
            self.canvas_z = FigureCanvasQTAgg(Figure(figsize=(5, 5)))
            self.canvas_z.setAcceptDrops(False)
            ol.addWidget(bar); ol.addWidget(self.canvas_z, 1)
            ov.setVisible(False)
            self.cert_overlay = ov
            QShortcut(QKeySequence("Ctrl+D"), self,
                      activated=lambda: self.act_v_cert.isChecked() and
                      self.btn_cert_chart.isEnabled() and
                      self.btn_cert_chart.setChecked(not self.btn_cert_chart.isChecked()))

        self.cert_split.addWidget(top); self.cert_split.addWidget(self.cert_host)
        self.cert_split.setSizes([250, 540])
        vz.addWidget(self.hint_box, 1); vz.addWidget(self.cert_split, 1)
        self.cert_split.setVisible(False)

    def _place_cert_overlay(self):
        ov = self.cert_overlay
        if ov is None or ov.isHidden():
            return
        w, h = self.cert_host.width(), self.cert_host.height()
        y = self.cert_strip.height() + 8
        ow = max(300, min(int(w * 0.5), w - 24))
        oh = max(260, min(h - y - 12, ow + 30))
        ov.setGeometry(max(8, w - ow - 14), y, ow, oh)
        ov.raise_()

    def _toggle_cert_chart(self, on):
        if self.cert_overlay is None:
            return
        self.cert_overlay.setVisible(bool(on))
        if on:
            self._place_cert_overlay()
            self._redraw_cert_chart()

    def _cal_prof(self, tag):
        d = self.analysis
        if d is None:
            return None, None
        return d.get("cal_" + tag.lower()), d.get("prof_" + tag.lower())

    def _cal_prof_cert(self, tag):
        """Kalibrierung/Profil zu einem Report-Slot. Ist nur eine PMM geladen (A), gehoeren auch
        die Reports in Slot B zu dieser PMM (Vergleich zweier Reports derselben PMM)."""
        cal, prof = self._cal_prof(tag)
        if cal is None and tag == "B":
            return self._cal_prof("A")
        return cal, prof

    def _add_cert(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Certify-Report (PDF) öffnen", self._start_dir("report"),
            "PDF-Dateien (*.pdf);;Alle Dateien (*)")
        if paths:
            self.last_dir = os.path.dirname(paths[0])
            self._add_certs(paths[:2])

    def _place_cert(self, rep, slot):
        self._sim_off()
        rep["_slot"] = slot
        lst = self.certs[slot]
        for i, r in enumerate(lst):          # gleiche Datei ersetzen
            if r.get("path") == rep.get("path"):
                lst[i] = rep; self.cert_cur[slot] = i
                return
        lst.append(rep); self.cert_cur[slot] = len(lst) - 1

    def _add_certs(self, paths, show=True, after_load=False):
        if after_load:                      # PMM wird gerade geladen: erst danach zuordnen
            self._pending_certs += list(paths)
            return
        added = False
        for path in paths:
            try:
                rep = pf_certify.read_certify_report(path)
            except Exception as e:
                QMessageBox.warning(self, "PMM-Analyzer",
                                    f"Certify-Report konnte nicht gelesen werden:\n"
                                    f"{os.path.basename(path)}\n\n{e}")
                continue
            cal_a, _pa = self._cal_prof("A"); cal_b, _pb = self._cal_prof("B")
            if cal_a is not None and cal_b is None:
                # nur eine PMM: erster Report -> A, weiterer (anderer) Report -> B zum Vergleichen
                same_a = any(r.get("path") == rep.get("path") for r in self.certs["A"])
                slot = "A" if (same_a or not self.certs["A"]) else "B"
            else:
                slot = certify_view.best_slot(rep, cal_a, cal_b) if cal_a is not None else "A"
            if slot is None:
                slot = "A"
                if cal_b is not None:
                    box = QMessageBox(self); box.setWindowTitle("PMM-Analyzer")
                    box.setText(f"Zu welcher PMM gehört der Report?\n{os.path.basename(path)}\n\n"
                                f"{certify_view.profile_parts(rep)[0]} > "
                                f"{certify_view.profile_parts(rep)[1]}")
                    ba = box.addButton(f"A: {_short(self.path_a, 28)}", QMessageBox.AcceptRole)
                    bb = box.addButton(f"B: {_short(self.path_b, 28)}", QMessageBox.AcceptRole)
                    box.exec()
                    slot = "B" if box.clickedButton() is bb else "A"
            self._place_cert(rep, slot)
            added = True
        if added and show:
            self.act_v_cert.setChecked(True)
            self._switch_view()
        self._refresh_cert()

    def _reassign_certs(self):
        self._sim_off()
        """Neue PMM(s) geladen: vorhandene Reports neu A/B zuordnen."""
        old = self.certs["A"] + self.certs["B"]
        self.certs = {"A": [], "B": []}; self.cert_cur = {"A": 0, "B": 0}
        cal_a, _ = self._cal_prof("A"); cal_b, _ = self._cal_prof("B")
        for rep in old:
            if cal_b is None:                # nur eine PMM: Slot beibehalten (A = erster, B = Vergleichsreport)
                slot = rep.get("_slot", "A")
            else:
                slot = certify_view.best_slot(rep, cal_a, cal_b)
                if slot is None:
                    slot = rep.get("_slot", "A")
            self._place_cert(rep, slot)

    def _cert_pick(self, tag, i):
        if 0 <= i < len(self.certs[tag]):
            self.cert_cur[tag] = i
            self._refresh_cert()

    def _cert_remove(self, tag):
        lst = self.certs[tag]
        if lst:
            lst.pop(self.cert_cur[tag])
            self.cert_cur[tag] = max(0, min(self.cert_cur[tag], len(lst) - 1))
            self._refresh_cert()

    def _cert_filter_changed(self, _i=0):
        self.cert_filter = self.combo_cert_filter.currentData() or "all"
        self._refresh_cert()

    def _lam_select(self):
        """(ohne Laminat, mit Laminat, Ziel) aus der Auswahl der Ansicht Laminat; ohne Auswahl die ersten zwei Reports."""
        reps = self._lam_reports()
        if len(reps) < 2:
            return None
        i, j = self.cb_lam_ol.currentIndex(), self.cb_lam_lam.currentIndex()
        if not (0 <= i < len(reps) and 0 <= j < len(reps)) or i == j:
            i, j = 0, 1
        ti = self.cb_lam_tgt.currentIndex() - 1
        rt = reps[ti] if 0 <= ti < len(reps) else reps[i]
        return reps[i], reps[j], rt

    def _lam_curves(self):
        cal = None
        for tg in ("A", "B"):
            cal = self._cal_prof_cert(tg)[0]
            if cal is not None:
                break
        return (core.tonal_corrections(cal) if cal is not None else {}), cal

    def _sim_off(self):
        self._sim = None
        if hasattr(self, "btn_cert_sim") and self.btn_cert_sim.isChecked():
            self.btn_cert_sim.blockSignals(True); self.btn_cert_sim.setChecked(False)
            self.btn_cert_sim.blockSignals(False)

    def _toggle_cert_sim(self, on):
        if not on:
            self._sim = None
            self._refresh_cert()
            return
        sel = self._lam_select()
        sim = None
        if sel is not None:
            ro, rl, rt = sel
            try:
                curves, _cal = self._lam_curves()
                sim = laminat.simulate(ro, rl, laminat.suggest(rt, ro, rl, curves))
            except Exception as e:                          # Auswertung darf die GUI nie abstuerzen lassen
                self.statusBar().showMessage(f"Simulation fehlgeschlagen: {e}", 6000)
        if sim is None:
            self.btn_cert_sim.blockSignals(True); self.btn_cert_sim.setChecked(False)
            self.btn_cert_sim.blockSignals(False)
            QMessageBox.information(self, "Simulation", "Für die Simulation werden zwei Certify-Reports derselben "
                                    "PMM gebraucht (ohne und mit Laminat, Auswahl in der Ansicht „Laminat“).")
            return
        self._sim_note = ""
        if curves and rt is ro:
            self._sim_note = ("Die PMM hat aktive Kurven, das Ziel ist aber der Report „ohne Laminat“ – in der Ansicht "
                              "„Laminat“ den unlaminierten Report OHNE Kurven als Ziel wählen, sonst stimmt die Simulation nicht.")
        self._sim = (rl, sim, ro)           # (laminierter Report, Simulation, Report ohne Laminat = A)
        self._refresh_cert()

    def _cert_reps(self):
        sim = getattr(self, "_sim", None)
        if sim is not None:                  # A bleibt (Report ohne Laminat), B = erwartete Werte
            return [("A", sim[2]), ("B", sim[1])]
        out = []
        for tag in ("A", "B"):
            if self.certs[tag]:
                out.append((tag, self.certs[tag][min(self.cert_cur[tag], len(self.certs[tag]) - 1)]))
        return out

    def _cert_entries(self):
        """Eintraege fuer den HTML-Report (leer = kein Abschnitt)."""
        out = []
        for tag, rep in self._cert_reps():
            cal, _p = self._cal_prof_cert(tag)
            out.append((tag, certify_view.TAG_COLORS[tag], rep["path"], rep, cal))
        return out

    def _cert_colors(self):
        c = dict(self.colors)
        c["tile_ok"] = "#1f3a2a" if self.dark else "#e3f3e8"
        c["tile_bad"] = "#4a2323" if self.dark else "#fae3e3"
        return c

    def _refresh_cert(self):
        self._refresh_lam()
        if hasattr(self, "btn_cert_sim"):
            self.btn_cert_sim.setEnabled(len(self._lam_reports()) >= 2 or getattr(self, "_sim", None) is not None)
        reps = self._cert_reps()
        self._dirty_3d = True                   # 3D-Spotfarben beim naechsten Anzeigen neu zeichnen
        self._sync_spot_controls()
        for tag in ("A", "B"):
            w, cb = self.cert_rows_w[tag]
            lst = self.certs[tag]
            w.setVisible(bool(lst))
            cb.blockSignals(True); cb.clear()
            for r in lst:
                h = r.get("header", {})
                cb.addItem(f"{certify_view.profile_parts(r)[2]} · {h.get('date', '')[:10]}",
                           r.get("path"))
                cb.setItemData(cb.count() - 1, r.get("path"), Qt.ToolTipRole)
            if lst:
                cb.setCurrentIndex(min(self.cert_cur[tag], len(lst) - 1))
            cb.blockSignals(False)
        if not reps:
            self.hint_box.setVisible(True); self.cert_split.setVisible(False)
            self.side_cert.setText("")
            return
        self.hint_box.setVisible(False); self.cert_split.setVisible(True)
        if not self.act_v_cert.isChecked():     # nur zeichnen, wenn sichtbar
            return
        c = self._cert_colors()

        # --- Dateien (links) und Auswertung als Liste (rechts)
        info = ""
        for tag, rep in reps:
            cal, _p = self._cal_prof_cert(tag)
            ok = cal is not None and certify_view.match_score(rep, cal) == 2
            hdr = " · ".join(f"{k}: {html.escape(str(v))}" for k, v in certify_view.header_rows(rep))
            chip = (f'<span style="background:{certify_view.TAG_COLORS[tag]};color:#fff;'
                    f'font-weight:700">&nbsp;{tag}&nbsp;</span>')
            warn = ("" if ok or cal is None else
                    f' <span style="color:{c["warn"]}">⚠ Medium/Modus passen nicht zur PMM</span>')
            info += (f'<div style="margin-top:4px">{chip}&nbsp;<b>{html.escape(os.path.basename(rep["path"]))}'
                     f'</b>{warn}<br><span style="color:{c["muted"]};font-size:9pt">{hdr}</span></div>')
        var0 = reps[0][1]
        if self.show_hints:
            info += (f'<div style="color:{c["head"]};font-size:9pt;margin:8px 0 2px 0">ⓘ '
                     f'{html.escape(certify_view.variant_note(var0))}</div>')
        if getattr(self, "_sim", None) is not None:
            if self.show_hints:
                info += (f'<div style="color:{c["warn"]};font-size:9pt;margin:8px 0 2px 0">Simulation: B = erwartete Werte '
                         f'mit dem Kurvenvorschlag (Prozessfelder; Spotfarben unverändert; „Primaries“ und „Grays“ '
                         f'nur geschätzt) – keine Messung.</div>')
            if getattr(self, "_sim_note", ""):
                info += f'<div style="color:{c["err"]};font-size:9pt;margin:4px 0">⚠ {html.escape(self._sim_note)}</div>'
        self.cert_info.setHtml(f'<div style="margin:6px 10px">{info}</div>')
        mode = self.cert_filter
        outs = [self._cert_outside(tag, rep) for tag, rep in reps]
        ev = certify_view.summary_html([r for _t, r in reps], c, tags=[t for t, _r in reps],
                                       mode=mode,
                                       gamut=[None if o is None else (len(o[0]), o[1], len(o[2]) if len(o) > 2 else 0)
                                              for o in outs])
        if mode == "nospot" and self.show_hints:
            ev += (f'<div style="color:{c["muted"]};font-size:8pt;margin-top:6px">Ohne Spotfarben: '
                   f'Spot maximum entfällt, Maximum und Mittelwert aus den übrigen Feldern '
                   f'berechnet, Primärfarben (CMYK) = Mittelwert von C, M, Y, K.</div>')
        elif mode == "primary" and self.show_hints:
            ev += (f'<div style="color:{c["muted"]};font-size:8pt;margin-top:6px">'
                   f'Primärfarben (CMYK) = Mittelwert von C, M, Y, K.</div>')
        if mode in certify_view.GAMUT_ROW_MODES:
            names = ""
            for (tag, _rep), o in zip(reps, outs):
                if o is not None and o[0]:
                    pre = f"{tag}: " if len(reps) > 1 else ""
                    near = o[2] if len(o) > 2 else set()
                    names += (f'<div>{pre}' + ", ".join(html.escape(n) + (" (knapp)" if n in near else "")
                                                          for n in sorted(o[0])) + '</div>')
            if names:
                ev += (f'<div style="color:{c["muted"]};font-size:8pt;margin-top:6px">Nicht im '
                       f'Farbraum (ΔE00 Referenz ↔ Profil-Vorhersage ab '
                       f'{spot_rating.fmt(spot_rating.DE_INSIDE)}; bis '
                       f'{spot_rating.fmt(spot_rating.DE_REACH)} knapp außerhalb, erreichbar – '
                       f'Bewertung wie in ProofView):{names}</div>')
        self.cert_eval.setHtml(f'<div style="margin:6px 10px">{ev}</div>')

        # --- Tabelle + Diagramm
        self._fill_cert_table(reps, c)
        self._redraw_cert_chart()
        self._cert_sidebar(reps, c)

    def _cert_outside(self, tag, rep):
        """(Namen der Spotfarben ausserhalb des Gamuts, Anzahl Spotfarben) oder None."""
        _cal, prof = self._cal_prof_cert(tag)
        if prof is None:
            return None
        return certify_view.spots_outside_gamut(rep, prof)

    def _swatch_item(self, lab):
        it = QTableWidgetItem("")
        it.setBackground(QColor(self.monitor.hex(lab) or certify_view.lab_hex(lab)))
        it.setData(Qt.UserRole, float(lab[0]))
        it.setToolTip(f"L* {lab[0]:.1f}  a* {lab[1]:+.1f}  b* {lab[2]:+.1f}")
        return it

    def _num_item(self, val, fmt="{:.2f}", sortval=None, color=None, bold=False, signed=False):
        txt = ("{:+.2f}" if signed else fmt).format(val)
        it = _NumItem(txt)
        it.setData(Qt.UserRole, float(val if sortval is None else sortval))
        it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        if color:
            it.setForeground(QColor(color))
        if bold:
            f = it.font(); f.setBold(True); it.setFont(f)
        return it

    def _fill_cert_table(self, reps, c):
        t = self.cert_table
        mode = self.cert_filter
        t.setSortingEnabled(False)
        t.clear()
        compare = len(reps) == 2
        t.setColumnCount(0)
        if not compare:
            tag, rep = reps[0]
            sm = rep.get("summary")
            o1 = self._cert_outside(tag, rep)
            rows = certify_view.filter_patches(rep["patches"], mode, sm,
                                               outside=o1[0] if o1 else None)
            hdr = ["Feld", "Referenz L* a* b*", "R", "", tag, "", "Messung L* a* b*",
                   "dE2000", "ΔL*", "Δa*", "Δb*"]
            t.setColumnCount(len(hdr)); t.setHorizontalHeaderLabels(hdr)
            t.setRowCount(len(rows))
            for r, p in enumerate(rows):
                fail = certify_view.patch_fail(p, sm)
                nm = QTableWidgetItem(certify_view.patch_display_name(p))
                nm.setData(Qt.UserRole + 1, p["name"])
                t.setItem(r, 0, nm)
                t.setItem(r, 1, QTableWidgetItem(_lab_txt(p["ref"])))
                t.setItem(r, 2, self._swatch_item(p["ref"]))
                t.setItem(r, 4, self._swatch_item(p["meas"]))
                t.setItem(r, 6, QTableWidgetItem(_lab_txt(p["meas"])))
                t.setItem(r, 7, self._num_item(p["dE"], color=c["err"] if fail else None, bold=fail))
                for col, key in ((8, "dL"), (9, "da"), (10, "db")):
                    t.setItem(r, col, self._num_item(p[key], signed=True))
            sort_col = 7
            fixed = {2: 38, 3: 7, 4: 38, 5: 24}
        else:
            (ta, ra), (tb, rb) = reps
            sa, sb = ra.get("summary"), rb.get("summary")
            pairs = certify_view.compare_patches(ra, rb, outer=True)
            oa, ob = self._cert_outside(ta, ra), self._cert_outside(tb, rb)
            oa, ob = (oa[0] if oa else None), (ob[0] if ob else None)
            sel = []
            for name, pa, pb in pairs:
                if mode == "fail":
                    ok = ((pa is not None and certify_view.patch_fail(pa, sa)) or
                          (pb is not None and certify_view.patch_fail(pb, sb)))
                else:
                    ok = ((pa is not None and bool(certify_view.filter_patches([pa], mode, sa, oa))) or
                          (pb is not None and bool(certify_view.filter_patches([pb], mode, sb, ob))))
                if ok:
                    sel.append((name, pa, pb))
            hdr = ["Feld", "Referenz L* a* b*", "R", "", "A", "B", "", "Messung A L* a* b*",
                   "Messung B L* a* b*", "dE A", "dE B", "ΔBA",
                   "ΔL* A", "Δa* A", "Δb* A", "ΔL* B", "Δa* B", "Δb* B"]
            t.setColumnCount(len(hdr)); t.setHorizontalHeaderLabels(hdr)
            t.horizontalHeaderItem(11).setToolTip("Differenz dE B − dE A (sortiert nach Betrag)")
            t.setRowCount(len(sel))
            def dash():                     # Feld fehlt in diesem Report
                it = _NumItem("–"); it.setData(Qt.UserRole, -1.0)
                it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                return it
            real_b = {}                     # Sortierung wie ohne Simulation: nach dem echten laminierten Report
            if getattr(self, "_sim", None) is not None:
                real_b = {q["name"]: q["dE"] for q in self._sim[0]["patches"]}
            for r, (name, pa, pb) in enumerate(sel):
                ref = (pa or pb)["ref"]
                nm = QTableWidgetItem(certify_view.patch_display_name(pa or pb))
                nm.setData(Qt.UserRole + 1, name)
                t.setItem(r, 0, nm)
                t.setItem(r, 1, QTableWidgetItem(_lab_txt(ref)))
                t.setItem(r, 2, self._swatch_item(ref))
                t.setItem(r, 4, self._swatch_item(pa["meas"]) if pa else QTableWidgetItem(""))
                t.setItem(r, 5, self._swatch_item(pb["meas"]) if pb else QTableWidgetItem(""))
                t.setItem(r, 7, QTableWidgetItem(_lab_txt(pa["meas"]) if pa else "–"))
                t.setItem(r, 8, QTableWidgetItem(_lab_txt(pb["meas"]) if pb else "–"))
                fa = pa is not None and certify_view.patch_fail(pa, sa)
                fb = pb is not None and certify_view.patch_fail(pb, sb)
                t.setItem(r, 9, self._num_item(pa["dE"], color=c["err"] if fa else None, bold=fa)
                          if pa else dash())
                t.setItem(r, 10, self._num_item(pb["dE"], color=c["err"] if fb else None, bold=fb)
                          if pb else dash())
                if pa and pb:
                    d = pb["dE"] - pa["dE"]
                    col = c["ok"] if d < -0.05 else (c["warn"] if d > 0.05 else c["muted"])
                    sv = abs(real_b[name] - pa["dE"]) if name in real_b else abs(d)
                    t.setItem(r, 11, self._num_item(d, signed=True, sortval=sv, color=col, bold=True))
                else:
                    t.setItem(r, 11, dash())
                for cc, src, key in ((12, pa, "dL"), (13, pa, "da"), (14, pa, "db"),
                                     (15, pb, "dL"), (16, pb, "da"), (17, pb, "db")):
                    t.setItem(r, cc, self._num_item(src[key], signed=True) if src else dash())
            sort_col = 11
            fixed = {2: 38, 3: 7, 4: 38, 5: 38, 6: 24}
        for gcol in (c_ for c_ in fixed if fixed[c_] in (7, 24)):     # Abstandsspalten: leere Zellen,
            for r in range(t.rowCount()):                             # damit der Zeilenton durchläuft
                t.setItem(r, gcol, QTableWidgetItem(""))
        n = t.rowCount()
        flt = self.combo_cert_filter.currentText()
        self.lbl_cert_count.setText(f"{n} Felder · {flt}")
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setMinimumSectionSize(1)               # sonst werden schmale Abstandsspalten aufgeweitet
        for i, wpx in fixed.items():              # Farbfelder und Abstandsspalten
            hh.setSectionResizeMode(i, QHeaderView.Fixed); t.setColumnWidth(i, wpx)
        t.setColumnHidden(3, False)               # Abstand Referenz | A bzw. A/B immer gleich (7 px)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setStretchLastSection(False)
        hh.setMaximumSectionSize(230)
        hh.setSortIndicator(sort_col, Qt.DescendingOrder)
        t.setSortingEnabled(True)
        t.sortByColumn(sort_col, Qt.DescendingOrder)
        self._cert_compare = compare

    def _cert_series(self):
        reps = self._cert_reps()
        if not reps:
            return []
        sel_names = self._cert_visible_names()
        out = []
        for tag, rep in reps:
            ps = [p for p in rep["patches"] if p["name"] in sel_names]
            out.append((f"{tag}: {certify_view.profile_parts(rep)[2]}", ps,
                        certify_view.TAG_COLORS[tag]))
        return out

    def _cert_visible_names(self):
        t = self.cert_table
        col = 0
        names = set()
        for r in range(t.rowCount()):
            it = t.item(r, col)
            if it is not None:
                names.add(it.data(Qt.UserRole + 1))
        return names

    def _cert_selected_name(self):
        rows = self.cert_table.selectionModel().selectedRows() if self.cert_table.selectionModel() else []
        if not rows:
            return None
        col = 0
        it = self.cert_table.item(rows[0].row(), col)
        return it.data(Qt.UserRole + 1) if it is not None else None

    def _redraw_cert_chart(self):
        if self.canvas_z is None or self.cert_overlay is None or self.cert_overlay.isHidden():
            return
        self.lbl_cert_overlay.setText(self.combo_cert_chart.currentText())
        fig = self.canvas_z.figure
        fig.clear()
        ax = fig.add_subplot(111)
        try:
            fn = (certify_view.draw_arrows if self.combo_cert_chart.currentData() == "arrows"
                  else certify_view.draw_deltas)
            fn(ax, self._cert_series(), dark=self.dark, highlight=self._cert_selected_name())
            fig.subplots_adjust(left=0.12, right=0.97, bottom=0.10, top=0.97)
        except Exception:
            self._log("\n--- FEHLER Zertifizierung ---\n" + traceback.format_exc(), "err")
        self.canvas_z.draw_idle()

    def _cert_selection_changed(self):
        self._redraw_cert_chart()
        reps = self._cert_reps()
        if reps:
            self._cert_sidebar(reps, self._cert_colors())

    def _cert_sidebar(self, reps, c):
        s = ""
        name = self._cert_selected_name()
        if name:
            s += self._sec("Ausgewähltes Feld")
            rows = []
            for tag, rep in reps:
                p = next((x for x in rep["patches"] if x["name"] == name), None)
                if p is None:
                    continue
                tol = certify_view.patch_tol(p, rep.get("summary"))
                fail = tol is not None and p["dE"] > tol
                col = c["err"] if fail else c["ok"]
                rows.append((f'<span style="color:{certify_view.TAG_COLORS[tag]}"><b>{tag}</b></span>',
                             f'Ref {_lab_txt(p["ref"])}<br>Mess. {_lab_txt(p["meas"])}<br>'
                             f'ΔL* {p["dL"]:+.2f} · Δa* {p["da"]:+.2f} · Δb* {p["db"]:+.2f}<br>'
                             f'dE2000 <span style="color:{col}"><b>{p["dE"]:.2f}</b></span>'
                             + (f' / Toleranz {tol:g}' if tol is not None else "")))
            first = next((x for _t, rp in reps for x in rp["patches"] if x["name"] == name), None)
            title = certify_view.patch_display_name(first) if first else name
            s += f'<div style="margin-top:2px"><b>{html.escape(title)}</b></div>'
            s += self._kv(rows, c)
        for tag, rep in reps:
            cal, prof = self._cal_prof_cert(tag)
            if cal is None:
                continue
            s += self._sec(f"Einstellungen {tag} (laut PMM)")
            vr = certify_view.variant_rows(rep, cal)
            s += self._kv([(html.escape(k), html.escape(str(v)) + (
                f' <span style="color:{c["warn"]}">({html.escape(n)})</span>' if n else ""))
                for k, v, n in vr], c)
            sp = certify_view.special_field_info(rep, cal, prof)
            if sp:
                s += f'<div style="margin-top:6px"><b>ICC-Profil ↔ Messung</b></div>'
                for label, meas, icc, kind in sp:
                    if kind == "white":
                        de = certify_view.dE00(meas, icc)
                        colr = c["err"] if de > 3 else (c["warn"] if de > 1.5 else c["ok"])
                        val = f'ΔE2000 <span style="color:{colr}"><b>{de:.2f}</b></span>'
                        extra = ""
                    else:       # Schwarzpunkt = alle Tinten, K 100 % allein ist heller
                        val = f'ΔL* <b>{meas[0] - icc[0]:+.1f}</b>'
                        extra = (f'<div style="color:{c["muted"]}">Der Profil-Schwarzpunkt gilt für alle '
                                 f'Tinten zusammen; K 100 % allein ist heller – nur Anhaltspunkt.</div>'
                                 if self.show_hints else "")
                    s += (f'<div style="margin-top:3px">{html.escape(label)}<br>Mess. {_lab_txt(meas)}'
                          f'<br>ICC {_lab_txt(icc)} · {val}</div>{extra}')
        self.side_cert.setText(s)

    # ------------------------------------------------------------------
    # Report: speichern unter + im Browser anzeigen
    def _save_report(self):
        d = self.analysis
        if d is None or self.busy:
            return
        base = os.path.splitext(os.path.basename(d["a"]))[0]
        if d["mode"] == "compare":
            base += "_vs_" + os.path.splitext(os.path.basename(d["b"]))[0]
        start = os.path.join(os.path.dirname(d["a"]), f"{base}_bericht.html")
        out, _ = QFileDialog.getSaveFileName(self, "HTML-Report speichern unter", start,
                                             "HTML-Datei (*.html)")
        if not out:
            return
        if not out.lower().endswith(".html"):
            out += ".html"
        vol, wire = self._selection()
        elev, azim = self._current_view()
        transparent = self.chk_trans.isChecked()
        self._set_busy(True, "Report wird erzeugt…")
        certify = self._cert_entries() or None
        threading.Thread(target=self._report_worker,
                         args=(d, out, vol, wire, elev, azim, transparent, certify), daemon=True).start()

    def _report_worker(self, d, out, vol, wire, elev, azim, transparent, certify=None):
        def build():
            img = None
            if vol is not None or wire is not None:
                img = core.chart_gamut_3d(vol[1] if vol else None, vol[2] if vol else None,
                                          wire[1] if wire else None, wire[2] if wire else None,
                                          elev=elev, azim=azim, transparent=transparent,
                                          style=self.gamut_style)
            if d["mode"] == "info":
                core.build_info_report(d["a"], out, reference_path=d["ref_path"],
                                       reference_space=d["ref_space"], loaded=d["value"],
                                       l_values=(), gamut3d_b64=img or "", certify=certify)
            else:
                core.build_compare_report(d["a"], d["b"], out, result=d["value"],
                                          reference_path=d["ref_path"],
                                          reference_space=d["ref_space"], l_values=(),
                                          gamut3d_b64=img or "", certify=certify)
        output, err, _ = run_captured(build)
        self.bridge.report_done.emit(out, (output, err))

    def _on_report_done(self, path, info):
        output, err = info
        if err:
            self._set_busy(False, "Fehler beim Erzeugen des Reports.")
            self._log("\n--- FEHLER (Report) ---\n" + err, "err")
            QMessageBox.critical(self, "PMM-Analyzer", "Report konnte nicht erzeugt werden "
                                 "(Details in der Ausgabe).")
            return
        self._set_busy(False, f"Report gespeichert: {path}")
        self._log(f"\nReport gespeichert: {path}\n", "ok")
        webbrowser.open(Path(path).resolve().as_uri())

    # ------------------------------------------------------------------
    def _save_settings(self):
        save_settings({
            "theme": self.theme, "reference_space": self.ref_space,
            "reference_path": self.ref_file, "last_dir": self.last_dir,
            "pmm_dir": self.pmm_dir, "report_dir": self.report_dir,
            "monitor_profile": self.monitor.setting,
            "sidebar_visible": self.act_side.isChecked(), "show_hints": self.show_hints,
            "show_lam": self.show_lam, "gamut_style": self.gamut_style,
            "recent": self.recent, "geometry": [self.width(), self.height()],
        })

    def closeEvent(self, e):
        self._save_settings()
        super().closeEvent(e)


def main():
    if WIN:
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PMMAnalyzer.GUI")
        except Exception:
            pass
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("PMM-Analyzer")
    win = MainWindow()
    win.show()
    args = [a for a in sys.argv[1:] if os.path.isfile(a)]      # "Öffnen mit" / Kommandozeile
    pdfs = [a for a in args if a.lower().endswith(".pdf")]
    pmms = [a for a in args if a not in pdfs]
    if pmms or pdfs:
        from PySide6.QtCore import QTimer
        if pmms:
            QTimer.singleShot(0, lambda: win._load_files(pmms[:2]))
        if pdfs:
            QTimer.singleShot(50, lambda: win._add_certs(pdfs[:2], after_load=bool(pmms)))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
