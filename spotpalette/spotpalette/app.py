"""SpotPalette – Hauptfenster."""
import os
import sys

from PySide6.QtCore import Qt, QByteArray, QSize, QTimer, QUrl
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence,
                           QPixmap, QPainter)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                               QRadioButton, QSizePolicy, QSplitter, QTextBrowser, QToolBar,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import APP_NAME, __version__
from . import convert, icc
from .pf_style import apply_app_theme
from .match_dialog import MatchDialog
from .rename_dialog import RenameDialog
from .settings import Settings

COL_FILE, COL_TITLE, COL_COUNT, COL_MODEL, COL_STATE = range(5)


def app_icon():
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))):
        if base:
            for p in (os.path.join(base, "spotpalette", "icon.png"),
                      os.path.join(base, "icon.png")):
                if os.path.isfile(p):
                    return QIcon(p)
    return QIcon()


def _model_label(m):
    return {"LAB": "Lab", "GRAY": "Grau"}.get(m, m)


def swatch_icon(rgb, size=18):
    pm = QPixmap(size + 10, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setPen(QColor(128, 128, 128, 160))
    p.setBrush(QColor(*rgb))
    p.drawRoundedRect(0, 1, size + 8, size - 3, 3, 3)
    p.end()
    return QIcon(pm)


HELP_HTML = """
<h3>SpotPalette</h3>
<p>Wandelt Farbpaletten in <b>CorelDRAW-Paletten mit Volltonfarben</b> um. CorelDRAW schreibt Volltonfarben
beim PDF-Export als Spotfarbe (Separation) mit ihrem Namen – der RIP (z. B. PrintFactory) kann sie dann
über seine Spotfarben-Bibliothek zuordnen. Prozessfarben mit Namen verlieren den Namen dagegen beim Export.</p>

<h4>Eingabe</h4>
<ul>
<li><b>Adobe Swatch Exchange (.ase)</b> – z. B. Farbfächer von Folienherstellern (Mactac, Avery, Orafol …).
Farbmodelle Lab, CMYK, RGB und Grau.</li>
<li><b>CorelDRAW-Palette (.xml)</b> – aus dem Paletten-Editor exportiert (Prozess- oder Volltonfarben).</li>
<li><b>CxF3 (.cxf)</b> – z. B. die Spotfarben-Bibliotheken von PrintFactory
(<tt>C:\\Users\\Public\\PrintFactory\\Libraries</tt>). Lab-Werte werden übernommen; enthält eine Farbe nur ein
Remissionsspektrum (Folienbibliotheken), rechnet das Programm Lab D50/2° nach ASTM E308 – wie ProofView.
Die Farbnamen bleiben unverändert, damit sie im RIP genau zur Bibliothek passen.</li>
<li><b>CorelDRAW-Palette (.cpl)</b> – binäres Format ab CorelDRAW 12 (Kennung 0xDCDD), Farbmodelle RGB, CMYK
und CMY. Andere CPL-Varianten bzw. Farbmodelle meldet das Programm; dann die Palette in CorelDRAW als .xml
exportieren.</li>
</ul>
<p>Dateien über „Hinzufügen“, „Ordner“ oder per Ziehen &amp; Ablegen ins Fenster laden.</p>

<h4>Ausgabe</h4>
<p>Je Palette eine CorelDRAW-XML-Datei. Bei <b>Volltonfarben</b> bekommt jede Farbe einen eigenen
Farbraumeintrag mit ihren Werten (Lab bleibt Lab, CMYK bleibt CMYK); die Palettenfarbe verweist darauf.
Doppelte Farbnamen werden durchnummeriert, weil CorelDRAW eindeutige Volltonnamen braucht.
Der Palettenname (Spalte „Palette“) lässt sich per Doppelklick ändern. Jede Palette bekommt eine neue
GUID und kommt dem Original in CorelDRAW nicht in die Quere.</p>
<p>In CorelDRAW: <i>Fenster → Paletten → Paletten-Manager / Palette öffnen</i> und die XML-Datei wählen.</p>

<h4>Mehrsprachige CorelDRAW-Paletten</h4>
<p>Paletten wie die Standard-CMYK-Palette von CorelDRAW haben keine Namen an den Farben, sondern Kennungen
(<tt>resid</tt>), deren Namen im Abschnitt <tt>&lt;localization&gt;</tt> in bis zu 18 Sprachen stehen. SpotPalette
ordnet sie zu; die Sprache wählt „Corel-Sprache“ (Standard Deutsch, fehlt eine Übersetzung: Englisch). Farben ganz
ohne Namen bekommen einen Namen aus ihren Werten, z. B. „C0 M80 Y40 K0“.</p>

<h4>Farbe suchen</h4>
<p>„Farbe suchen …“ (Strg+F) zeigt zu einem Lab-Wert die ähnlichsten Spotfarben (Standard 10) mit ΔE00 oder ΔE76.
Durchsucht werden die Spotfarben-Bibliotheken wie in ProofView/PrimeView (Ordner und ausgeschaltete Bibliotheken aus
deren Einstellungen, sonst <tt>C:\\Users\\Public\\PrintFactory\\Libraries</tt>; .cxf und .csv) und auf Wunsch die
geladenen Paletten (CMYK über das gewählte CMYK-Profil). Den Lab-Wert tippen, mit „Einfügen“ aus der Zwischenablage
holen („67,0 / 66,0 / 60,0“) oder mit „Aus Farbliste“ bzw. Rechtsklick in der Farbliste übernehmen.
„Aus Bibliothek …“ (Strg+B) zeigt alle Bibliotheken mit Suchfeld; die gewählte Farbe wird Bezugsfarbe
(Zeile „Bezug:“) und steht selbst nicht in den Treffern. Doppelklick auf einen Treffer macht ihn zur neuen
Bezugsfarbe; Strg+C kopiert den Namen, Rechtsklick auch den Lab-Wert.</p>
<p>Jede Bibliothek ist als Folie, Druckfarbe oder Sonstige eingeordnet – automatisch über den Namen (Oracal,
X-Film, Grafitack, MACal, PMF, Avery, 3M … = Folie; PANTONE, HKS, CMYK = Druckfarbe; RAL, RGB, RDG und Unbekanntes =
Sonstige, Bibliotheken nur mit Spektren = Folie). Mit den Häkchen „Bibliotheken: Folien / Druckfarben / Sonstige“
sucht man z. B. zu PANTONE 215 C nur die nächsten Folien. Falsch eingeordnete Bibliotheken in „Aus Bibliothek …“
per Rechtsklick umstellen (gilt nur für SpotPalette).</p>

<h4>Farbnamen anpassen</h4>
<p>„Namen anpassen …“ über der Farbliste ändert die Namen der gewählten Palette per Regel: Text ersetzen oder
entfernen (z. B. „ MACal“ durch nichts), optional als regulärer Ausdruck, Präfix/Suffix, Leerzeichen bereinigen.
Die Vorschau zeigt alt → neu und markiert doppelte Namen rot. Einzelne Namen ändert ein <b>Doppelklick</b> in der
Farbliste (blau = einzeln geändert, Rechtsklick → zurücksetzen). Die Regeln werden je Quelldatei gespeichert
(✎ in der Palettenliste) und gelten für XML und CxF gleich – die Namen müssen im RIP exakt zur Bibliothek passen.</p>

<h4>Ausgabeordner</h4>
<p>XML und CxF haben je einen eigenen Ordner; leer = neben der Quelldatei. So kann die CxF direkt in den
PrintFactory-Bibliotheksordner gehen.</p>

<h4>PrintFactory-CxF</h4>
<p>Mit „PrintFactory-CxF“ entsteht zusätzlich (oder statt der XML) eine <b>Spotfarben-Bibliothek</b> im
Aufbau der PrintFactory-Bibliotheken: je Farbe ein Lab-Wert D50/2°. Die Datei nach
<tt>C:\\Users\\Public\\PrintFactory\\Libraries</tt> kopieren; der Dateiname ist der Bibliotheksname (ohne Zusatz
„_spot“). Lab-Werte werden übernommen, <b>CMYK-Farben</b> über das gewählte CMYK-Profil relativ farbmetrisch nach
Lab umgerechnet (wie der PrintFactory Editor; Profile aus dem Windows-Farbordner und dem Ordner <tt>profile</tt>
neben dem Programm), RGB über sRGB. Der Tooltip der Werte zeigt den Lab-Wert, der in die CxF kommt.</p>
<p><b>Funktionsfarben</b> (CutContour, White, Gloss …) nur dann in eine Bibliothek aufnehmen, wenn PrintFactory die
Schneidkontur bzw. den Tintenkanal dadurch nicht überstimmt – sonst wird die Ersatzfarbe mitgedruckt.</p>

<h4>Farbwerte</h4>
<p>Lab ist für den RIP die beste Alternativfarbe (farbmetrisch, unabhängig vom CMYK-Profil). Die Farbfelder
im Programm sind eine Näherung: Lab und RGB als sRGB, CMYK ohne Profil gerechnet.
In CorelDRAW unter <i>Extras → Farbmanagement → Standardeinstellungen</i> legt „Volltonfarbdefinition“ fest,
mit welchen Werten die Spotfarbe im PDF steht. Beim PDF-Export „Volltonfarben in CMYK umwandeln“ ausschalten.</p>

<h4>Tastatur</h4>
<p>Strg+O Dateien hinzufügen · Entf Entfernen · F5 Umwandeln · F1 Hilfe</p>
"""


class HelpDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} {__version__} – Hilfe")
        self.resize(620, 600)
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
        self.resize(1180, 760)
        self.setAcceptDrops(True)
        self.items = {}                     # Pfad → (QTreeWidgetItem, Palette | None, Fehler)
        self.last_out = {}

        self._build_toolbar()
        self._build_central()
        self._build_status()
        self._load_settings()
        self._update_actions()

    # =====================================================================
    # Aufbau
    # =====================================================================
    def _build_toolbar(self):
        tb = QToolBar("Werkzeuge")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)

        self.a_add = QAction("Hinzufügen …", self)
        self.a_add.setShortcut(QKeySequence("Ctrl+O"))
        self.a_add.setToolTip("Paletten hinzufügen (.ase, .cxf, CorelDRAW-.xml/.cpl) – Strg+O")
        self.a_add.triggered.connect(self.add_files_dialog)
        self.a_add_dir = QAction("Ordner …", self)
        self.a_add_dir.setToolTip("Alle Paletten eines Ordners hinzufügen")
        self.a_add_dir.triggered.connect(self.add_dir_dialog)
        self.a_remove = QAction("Entfernen", self)
        self.a_remove.setShortcut(QKeySequence(Qt.Key_Delete))
        self.a_remove.setToolTip("Markierte Dateien aus der Liste nehmen (Entf)")
        self.a_remove.triggered.connect(self.remove_selected)
        self.a_clear = QAction("Liste leeren", self)
        self.a_clear.triggered.connect(self.clear_list)
        self.a_open_out = QAction("Zielordner öffnen", self)
        self.a_open_out.setToolTip("Zielordner der gewählten Formate öffnen")
        self.a_open_out.triggered.connect(lambda: self.open_out_dir())
        self.a_open_xml = QAction("XML-Ordner öffnen", self)
        self.a_open_xml.triggered.connect(lambda: self.open_out_dir(".xml"))
        self.a_open_cxf = QAction("CxF-Ordner öffnen", self)
        self.a_open_cxf.triggered.connect(lambda: self.open_out_dir(".cxf"))
        self.a_quit = QAction("Beenden", self)
        self.a_quit.setShortcut(QKeySequence("Ctrl+Q"))
        self.a_quit.triggered.connect(self.close)
        for a in (self.a_add, self.a_remove, self.a_quit):
            self.addAction(a)

        m = QMenu(self)
        m.addAction(self.a_add)
        m.addAction(self.a_add_dir)
        m.addAction(self.a_clear)
        m.addSeparator()
        m.addAction(self.a_open_xml)
        m.addAction(self.a_open_cxf)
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
        b.setToolTip("Hinzufügen, Zielordner, Design")
        tb.addWidget(b)
        tb.addSeparator()

        tb.addAction(self.a_add)
        tb.addAction(self.a_add_dir)
        tb.addAction(self.a_remove)
        tb.addSeparator()
        self.a_convert = QAction("▶  Umwandeln", self)
        self.a_convert.setShortcut(QKeySequence(Qt.Key_F5))
        self.a_convert.setToolTip("Alle Paletten der Liste umwandeln (F5)")
        self.a_convert.triggered.connect(self.convert_all)
        tb.addAction(self.a_convert)
        tb.addSeparator()
        tb.addAction(self.a_open_out)
        tb.addSeparator()
        self.a_match = QAction("Farbe suchen …", self)
        self.a_match.setShortcut(QKeySequence("Ctrl+F"))
        self.a_match.setToolTip("Die ähnlichsten Spotfarben zu einem Lab-Wert in den Bibliotheken suchen (Strg+F)")
        self.a_match.triggered.connect(lambda: self.match_dialog())
        tb.addAction(self.a_match)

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
        w = tb.widgetForAction(self.a_convert)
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

    @staticmethod
    def _sech(text):
        lab = QLabel(text)
        lab.setObjectName("sech")
        return lab

    def _build_central(self):
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        self.split = split

        # ---- links: Ausgabe + Dateiliste ----------------------------------
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(12, 10, 10, 12)
        lay.setSpacing(8)

        g, f = self._group("Ausgabe")
        row = QHBoxLayout()
        self.chk_xml = QCheckBox("CorelDRAW-XML")
        self.chk_xml.setToolTip("CorelDRAW-Palette (.xml) zum Laden im Paletten-Manager")
        self.chk_cxf = QCheckBox("PrintFactory-CxF")
        self.chk_cxf.setToolTip("Spotfarben-Bibliothek für PrintFactory (.cxf, Lab D50) – nach\n"
                                "C:\\Users\\Public\\PrintFactory\\Libraries kopieren")
        self.chk_xml.toggled.connect(self._on_format)
        self.chk_cxf.toggled.connect(self._on_format)
        row.addWidget(self.chk_xml)
        row.addSpacing(8)
        row.addWidget(self.chk_cxf)
        row.addStretch(1)
        f.addRow("Format", row)

        row = QHBoxLayout()
        self.rb_spot = QRadioButton("Volltonfarben")
        self.rb_spot.setToolTip("Jede Farbe als Volltonfarbe – Name kommt als Spotfarbe ins PDF")
        self.rb_proc = QRadioButton("Prozessfarben")
        self.rb_proc.setToolTip("Benannte Prozessfarben (Name geht beim PDF-Export verloren)")
        bg = QButtonGroup(self)
        bg.addButton(self.rb_spot)
        bg.addButton(self.rb_proc)
        self.rb_spot.toggled.connect(self._on_mode)
        row.addWidget(self.rb_spot)
        row.addSpacing(8)
        row.addWidget(self.rb_proc)
        row.addStretch(1)
        self.lb_farbart = QLabel("Farbart")
        f.addRow(self.lb_farbart, row)

        self.ed_out, self.btn_out, self.lb_out = {}, {}, {}
        for ext, label, tip in ((".xml", "XML-Ordner", "Zielordner für die CorelDRAW-Paletten"),
                                (".cxf", "CxF-Ordner", "Zielordner für die PrintFactory-Bibliotheken, z. B.\n"
                                 "C:\\Users\\Public\\PrintFactory\\Libraries")):
            row = QHBoxLayout()
            ed = QLineEdit()
            ed.setPlaceholderText("neben der Quelldatei")
            ed.setClearButtonEnabled(True)
            ed.setToolTip(tip + "\nleer = neben der Quelldatei")
            ed.textChanged.connect(self._refresh_targets)
            row.addWidget(ed, 1)
            b = QToolButton()
            b.setText("…")
            b.setToolTip(tip + " wählen")
            b.clicked.connect(lambda _=False, e=ext: self._pick_out(e))
            row.addWidget(b)
            lb = QLabel(label)
            f.addRow(lb, row)
            self.ed_out[ext], self.btn_out[ext], self.lb_out[ext] = ed, b, lb

        row = QHBoxLayout()
        self.ed_suffix = QLineEdit()
        self.ed_suffix.setFixedWidth(110)
        self.ed_suffix.setToolTip("Zusatz am Dateinamen, z. B. RAL.ase → RAL_spot.xml")
        self.ed_suffix.textChanged.connect(self._on_suffix)
        row.addWidget(self.ed_suffix)
        row.addSpacing(12)
        self.chk_over = QCheckBox("vorhandene Dateien überschreiben")
        row.addWidget(self.chk_over)
        row.addStretch(1)
        f.addRow("Zusatz", row)
        self.chk_dots = QCheckBox("Punkt am Ende von Farbnamen entfernen")
        self.chk_dots.setToolTip("Manche Herstellerpaletten haben „Bright Yellow.“ statt „Bright Yellow“")
        self.chk_dots.toggled.connect(lambda _: self._show_current())
        f.addRow("Namen", self.chk_dots)
        self.chk_sort = QCheckBox("nach Nummer sortieren (1, 2 … 10 statt 1, 10, 2)")
        self.chk_sort.setToolTip("Natürliche Reihenfolge der Farbnamen – z. B. für PrintFactory-Bibliotheken,\n"
                                 "die alphabetisch sortiert sind (HKS 1 K, HKS 10 K, HKS 11 K …)")
        self.chk_sort.toggled.connect(lambda _: self._show_current())
        f.addRow("", self.chk_sort)
        self.cb_lang = QComboBox()
        for k, t in convert.COREL_LANGS.items():
            self.cb_lang.addItem(t, k)
        self.cb_lang.setToolTip("Sprache der Farbnamen bei mehrsprachigen CorelDRAW-Paletten (z. B. die\n"
                                "Standard-CMYK-Palette: Namen über resid in <localization>).\n"
                                "Fehlt eine Übersetzung, wird der englische Name genommen.")
        self.cb_lang.currentIndexChanged.connect(lambda _: self._reload_palettes())
        self.lb_lang = QLabel("Corel-Sprache")
        f.addRow(self.lb_lang, self.cb_lang)

        row = QHBoxLayout()
        self.cb_prof = QComboBox()
        self.cb_prof.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_prof.setMinimumContentsLength(20)
        self.cb_prof.setToolTip("CMYK-Profil für den CxF-Export: CMYK-Farben werden relativ farbmetrisch\n"
                                "nach Lab D50 umgerechnet (wie der PrintFactory Editor)")
        self.cb_prof.currentIndexChanged.connect(lambda _: self._on_profile())
        row.addWidget(self.cb_prof, 1)
        self.btn_prof = QToolButton()
        self.btn_prof.setText("…")
        self.btn_prof.setToolTip("Anderes CMYK-Profil wählen (.icc/.icm)")
        self.btn_prof.clicked.connect(self._pick_profile)
        row.addWidget(self.btn_prof)
        self.lb_prof = QLabel("CMYK-Profil")
        f.addRow(self.lb_prof, row)
        lay.addWidget(g)

        row = QHBoxLayout()
        row.addWidget(self._sech("PALETTEN"))
        row.addStretch(1)
        self.lb_count = QLabel("")
        self.lb_count.setObjectName("muted")
        row.addWidget(self.lb_count)
        lay.addSpacing(4)
        lay.addLayout(row)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels(["Datei", "Palette", "Farben", "Modell", "Status"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.tree.setStyleSheet("QTreeView::item { padding: 3px 2px; }")
        hv = self.tree.header()
        hv.setStretchLastSection(True)
        hv.setSectionResizeMode(COL_FILE, QHeaderView.Interactive)
        hv.setSectionResizeMode(COL_TITLE, QHeaderView.Interactive)
        hv.setSectionResizeMode(COL_COUNT, QHeaderView.ResizeToContents)
        hv.setSectionResizeMode(COL_MODEL, QHeaderView.ResizeToContents)
        hv.resizeSection(COL_FILE, 190)
        hv.resizeSection(COL_TITLE, 150)
        self.tree.currentItemChanged.connect(lambda *_: self._show_current())
        self.tree.itemSelectionChanged.connect(self._update_actions)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        lay.addWidget(self.tree, 1)

        self.lb_empty = QLabel("Paletten hier ablegen oder über „Hinzufügen“ laden\n"
                               "(.ase, .cxf, CorelDRAW-.xml/.cpl)")
        self.lb_empty.setObjectName("muted")
        self.lb_empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lb_empty)
        split.addWidget(left)

        # ---- rechts: Farben der gewählten Palette --------------------------
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 10, 12, 12)
        rl.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(self._sech("FARBEN"))
        row.addStretch(1)
        self.btn_names = QToolButton()
        self.btn_names.setText("Namen anpassen …")
        self.btn_names.setToolTip("Farbnamen dieser Palette per Regel ändern (Ersetzen, Entfernen, Präfix/Suffix)\n"
                                  "Einzelne Namen: Doppelklick auf den Namen")
        self.btn_names.clicked.connect(self.rename_dialog)
        row.addWidget(self.btn_names)
        row.addSpacing(6)
        self.ed_filter = QLineEdit()
        self.ed_filter.setPlaceholderText("Suchen …")
        self.ed_filter.setClearButtonEnabled(True)
        self.ed_filter.setFixedWidth(200)
        self.ed_filter.textChanged.connect(self._apply_filter)
        row.addWidget(self.ed_filter)
        rl.addLayout(row)
        self.lb_info = QLabel("")
        self.lb_info.setObjectName("muted")
        self.lb_info.setWordWrap(True)
        rl.addWidget(self.lb_info)

        self.colors_view = QTreeWidget()
        self.colors_view.setColumnCount(5)
        self.colors_view.setHeaderLabels(["", "Name", "Original", "Modell", "Werte"])
        self.colors_view.setRootIsDecorated(False)
        self.colors_view.setUniformRowHeights(True)
        self.colors_view.setIconSize(QSize(28, 18))
        self.colors_view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.colors_view.setStyleSheet("QTreeView::item { padding: 2px 2px; }")
        hv = self.colors_view.header()
        hv.setStretchLastSection(True)
        hv.setSectionResizeMode(0, QHeaderView.Fixed)
        hv.resizeSection(0, 44)
        hv.setSectionResizeMode(1, QHeaderView.Interactive)
        hv.resizeSection(1, 280)
        hv.setSectionResizeMode(2, QHeaderView.Interactive)
        hv.resizeSection(2, 220)
        hv.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.colors_view.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.colors_view.itemChanged.connect(self._on_color_renamed)
        self.colors_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.colors_view.customContextMenuRequested.connect(self._colors_menu)
        rl.addWidget(self.colors_view, 1)

        self.lb_warn = QLabel("")
        self.lb_warn.setWordWrap(True)
        self.lb_warn.setVisible(False)
        self.lb_warn.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rl.addWidget(self.lb_warn)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        self.setCentralWidget(split)

    def _build_status(self):
        sb = self.statusBar()
        self.st_msg = QLabel("")
        self.st_target = QLabel("")
        sb.addWidget(self.st_msg, 1)
        sb.addPermanentWidget(self.st_target)

    # =====================================================================
    # Einstellungen
    # =====================================================================
    def _load_settings(self):
        s = self.settings
        (self.rb_spot if s.spot else self.rb_proc).setChecked(True)
        self.chk_xml.setChecked(s.out_format in ("xml", "both"))
        self.chk_cxf.setChecked(s.out_format in ("cxf", "both"))
        self._fill_profiles(s.cmyk_profile)
        self._on_format()
        self.ed_out[".xml"].setText(s.out_dir_xml)
        self.ed_out[".cxf"].setText(s.out_dir_cxf)
        self.ed_suffix.setText(s.suffix_spot if s.spot else s.suffix_process)
        self.chk_over.setChecked(s.overwrite)
        self.chk_dots.setChecked(s.strip_dots)
        self.chk_sort.setChecked(s.natural_sort)
        self.cb_lang.blockSignals(True)
        self.cb_lang.setCurrentIndex(max(0, self.cb_lang.findData(s.name_lang)))
        self.cb_lang.blockSignals(False)
        if len(s.splitter) == 2:
            self.split.setSizes([int(x) for x in s.splitter])
        else:
            self.split.setSizes([620, 560])
        if s.geometry:
            try:
                self.restoreGeometry(QByteArray.fromBase64(s.geometry.encode("ascii")))
            except Exception:
                pass

    def _collect_settings(self):
        s = self.settings
        s.spot = self.rb_spot.isChecked()
        x, c = self.chk_xml.isChecked(), self.chk_cxf.isChecked()
        s.out_format = "both" if x and c else ("cxf" if c else "xml")
        s.cmyk_profile = self.cb_prof.currentData() or ""
        s.out_dir_xml = self.ed_out[".xml"].text().strip()
        s.out_dir_cxf = self.ed_out[".cxf"].text().strip()
        s.overwrite = self.chk_over.isChecked()
        s.strip_dots = self.chk_dots.isChecked()
        s.natural_sort = self.chk_sort.isChecked()
        s.name_lang = self.cb_lang.currentData() or "DE"
        s.splitter = self.split.sizes()
        s.geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")

    def _set_theme(self, act):
        self.settings.theme = act.data()
        self.dark, self.colors = apply_app_theme(self.settings.theme)
        self.settings.save()
        for path in self.items:
            self._paint_state(path)
        self._show_current()

    def _on_mode(self, spot):
        self.ed_suffix.blockSignals(True)
        self.ed_suffix.setText(self.settings.suffix_spot if spot else self.settings.suffix_process)
        self.ed_suffix.blockSignals(False)
        self._refresh_targets()

    def _on_suffix(self, text):
        if self.rb_spot.isChecked():
            self.settings.suffix_spot = text.strip()
        else:
            self.settings.suffix_process = text.strip()
        self._refresh_targets()

    def _pick_out(self, ext):
        ed = self.ed_out[ext]
        d = QFileDialog.getExistingDirectory(self, ("XML" if ext == ".xml" else "CxF") + "-Ordner wählen",
                                             ed.text() or self.settings.last_dir)
        if d:
            ed.setText(os.path.normpath(d))

    def _out_dir(self, ext):
        return self.ed_out[ext].text().strip()

    def _formats(self):
        out = []
        if not hasattr(self, "chk_xml") or self.chk_xml.isChecked():
            out.append(".xml")
        if hasattr(self, "chk_cxf") and self.chk_cxf.isChecked():
            out.append(".cxf")
        return out

    def _targets(self, path):
        """[(Endung, Zieldatei)] für die gewählten Formate."""
        return [(ext, convert.target_path(path, self._out_dir(ext), self.ed_suffix.text().strip(), ext))
                for ext in self._formats()]

    def _refresh_targets(self, *_):
        for path, (it, pal, err) in self.items.items():
            if pal is not None:
                it.setToolTip(COL_FILE, path + "".join(f"\n→ {t}" for _, t in self._targets(path)))
        self._show_target_status()

    def _show_target_status(self):
        it = self.tree.currentItem()
        if it is None:
            self.st_target.setText("")
            return
        path = it.data(COL_FILE, Qt.UserRole)
        ts = self._targets(path)
        if not ts:
            self.st_target.setText("")
            return
        self.st_target.setText("→ " + "   ·   ".join(t for _, t in ts) + "  ")

    # ---- Format und CMYK-Profil ------------------------------------------
    def _on_format(self, *_):
        if not self.chk_xml.isChecked() and not self.chk_cxf.isChecked():
            sender = self.sender()
            (sender if isinstance(sender, QCheckBox) else self.chk_xml).setChecked(True)
            return
        xml, cxf = self.chk_xml.isChecked(), self.chk_cxf.isChecked()
        for w in (self.rb_spot, self.rb_proc, self.lb_farbart, self.ed_suffix):
            w.setEnabled(xml)
        for w in (self.cb_prof, self.btn_prof, self.lb_prof):
            w.setEnabled(cxf)
        for ext, on in ((".xml", xml), (".cxf", cxf)):
            for w in (self.ed_out[ext], self.btn_out[ext], self.lb_out[ext]):
                w.setEnabled(on)
        self._refresh_targets()
        if hasattr(self, "colors_view"):
            self._show_current()

    @staticmethod
    def _profile_dirs():
        base = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return [os.path.join(base, "profile")]

    def _fill_profiles(self, current=""):
        self.cb_prof.blockSignals(True)
        self.cb_prof.clear()
        found = icc.find_cmyk_profiles(self._profile_dirs())
        paths = [p for p, _ in found]
        if current and os.path.isfile(current) and \
                os.path.normcase(current) not in [os.path.normcase(p) for p in paths]:
            try:
                found.insert(0, (current, icc.CmykToLab(current).description))
            except icc.ProfileError:
                pass
        for p, desc in found:
            self.cb_prof.addItem(desc, p)
            self.cb_prof.setItemData(self.cb_prof.count() - 1, p, Qt.ToolTipRole)
        if not found:
            self.cb_prof.addItem("kein CMYK-Profil gefunden – „…“ wählen", "")
        i = self.cb_prof.findData(current) if current else -1
        self.cb_prof.setCurrentIndex(max(0, i))
        self.cb_prof.blockSignals(False)
        self._cmyk = None

    def _pick_profile(self):
        start = self.cb_prof.currentData() or (icc.color_dirs() or [""])[0]
        p, _ = QFileDialog.getOpenFileName(self, "CMYK-Profil wählen", os.path.dirname(start) if
                                           os.path.isfile(start) else start,
                                           "ICC-Profile (*.icc *.icm);;Alle Dateien (*.*)")
        if not p:
            return
        try:
            icc.CmykToLab(p)
        except icc.ProfileError as e:
            QMessageBox.warning(self, APP_NAME, f"{os.path.basename(p)}:\n{e}")
            return
        self._fill_profiles(os.path.normpath(p))
        self._on_profile()

    def _on_profile(self):
        self._cmyk = None
        self._show_current()

    def _cmyk_converter(self):
        """icc.CmykToLab für das gewählte Profil (zwischengespeichert) oder None."""
        p = self.cb_prof.currentData()
        if not p:
            return None
        if getattr(self, "_cmyk", None) is None or self._cmyk.path != p:
            try:
                self._cmyk = icc.CmykToLab(p)
            except icc.ProfileError:
                self._cmyk = None
        return self._cmyk

    # =====================================================================
    # Dateiliste
    # =====================================================================
    def add_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Paletten hinzufügen", self.settings.last_dir,
            "Paletten (*.ase *.cxf *.xml *.cpl);;Adobe Swatch Exchange (*.ase);;CxF3 (*.cxf);;"
            "CorelDRAW-Palette (*.xml *.cpl);;"
            "Alle Dateien (*.*)")
        if files:
            self.settings.last_dir = os.path.dirname(files[0])
            self.add_paths(files)

    def add_dir_dialog(self):
        d = QFileDialog.getExistingDirectory(self, "Ordner mit Paletten wählen", self.settings.last_dir)
        if d:
            self.settings.last_dir = d
            self.add_paths([d])

    def add_paths(self, paths):
        files = []
        for p in paths:
            if os.path.isdir(p):
                for n in sorted(os.listdir(p), key=str.lower):
                    if n.lower().endswith(convert.SUPPORTED_EXT):
                        files.append(os.path.join(p, n))
            elif os.path.isfile(p):
                files.append(p)
        added, bad, first = 0, 0, None
        self.tree.blockSignals(True)
        for f in files:
            f = os.path.normpath(f)
            if f in self.items:
                first = first or self.items[f][0]
                continue
            pal, err = None, ""
            try:
                pal = convert.read_palette(f, self.cb_lang.currentData() or "DE")
            except convert.PaletteError as e:
                err = str(e)
            except Exception as e:                              # defekte Datei
                err = f"nicht lesbar: {e}"
            if pal is None and f.lower().endswith(".xml") and len(files) > 1 and \
                    "keine CorelDRAW-Palette" in err:
                continue                                        # fremde XML im Ordner still übergehen
            it = QTreeWidgetItem([os.path.basename(f), pal.title if pal else "",
                                  str(len(pal.swatches)) if pal else "",
                                  " / ".join(_model_label(m) for m in pal.models) if pal else "", ""])
            it.setData(COL_FILE, Qt.UserRole, f)
            it.setTextAlignment(COL_COUNT, Qt.AlignRight | Qt.AlignVCenter)
            flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
            if pal is not None:
                flags |= Qt.ItemIsEditable
                it.setToolTip(COL_TITLE, "Palettenname in CorelDRAW (der Zusatz wird angehängt) – "
                                          "Doppelklick zum Ändern")
            it.setFlags(flags)
            self.tree.addTopLevelItem(it)
            self.items[f] = (it, pal, err)
            self._paint_state(f)
            added += 1
            bad += pal is None
            first = first or it
        self.tree.blockSignals(False)
        self._refresh_rename_marks()
        self._refresh_targets()
        if first is not None:
            self.tree.setCurrentItem(first)
        msg = f"{added} Palette(n) hinzugefügt" if added else "Keine neuen Paletten gefunden"
        if bad:
            msg += f", {bad} nicht lesbar"
        self.st_msg.setText(msg)
        self._update_actions()

    def _paint_state(self, path, state=None, text=None):
        it, pal, err = self.items[path]
        if state is None:
            if pal is None:
                state, text = "err", err
            else:
                state = "warn" if pal.warnings else "idle"
                text = f"{len(pal.warnings)} Hinweis(e)" if pal.warnings else "bereit"
        col = {"ok": self.colors["ok"], "err": self.colors["err"], "warn": self.colors["warn"],
               "idle": self.colors["muted"], "skip": self.colors["warn"]}.get(state)
        self.tree.blockSignals(True)
        it.setText(COL_STATE, text)
        it.setToolTip(COL_STATE, text)
        it.setForeground(COL_STATE, QColor(col) if col else self.palette().text().color())
        it.setData(COL_STATE, Qt.UserRole, state)
        self.tree.blockSignals(False)

    def _on_item_changed(self, it, col):
        if col != COL_TITLE:
            return
        path = it.data(COL_FILE, Qt.UserRole)
        _, pal, _ = self.items.get(path, (None, None, None))
        if pal is None:
            return
        new = it.text(COL_TITLE).replace("✎", "").strip()
        if not new:
            self.tree.blockSignals(True)
            it.setText(COL_TITLE, pal.title)
            self.tree.blockSignals(False)
            return
        pal.title = new

    def _tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        m = QMenu(self)
        if it is not None:
            path = it.data(COL_FILE, Qt.UserRole)
            a = m.addAction("Palettenname ändern")
            a.triggered.connect(lambda: self.tree.editItem(it, COL_TITLE))
            a.setEnabled(self.items[path][1] is not None)
            a = m.addAction("Quellordner öffnen")
            a.triggered.connect(lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(os.path.dirname(path))))
            m.addSeparator()
        m.addAction(self.a_add)
        m.addAction(self.a_remove)
        m.addAction(self.a_clear)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _reload_palettes(self):
        """Paletten neu einlesen (z. B. nach Wechsel der Corel-Sprache); Reihenfolge und Auswahl bleiben."""
        self.settings.name_lang = self.cb_lang.currentData() or "DE"
        if not any(pal is not None and pal.languages for _, pal, _ in self.items.values()):
            return
        paths = list(self.items)
        it = self.tree.currentItem()
        cur = it.data(COL_FILE, Qt.UserRole) if it is not None else None
        self.items.clear()
        self.tree.clear()
        self.add_paths(paths)
        if cur in self.items:
            self.tree.setCurrentItem(self.items[cur][0])
        self.st_msg.setText("Farbnamen in " + self.cb_lang.currentText() + " neu eingelesen")

    def remove_selected(self):
        for it in self.tree.selectedItems():
            path = it.data(COL_FILE, Qt.UserRole)
            self.items.pop(path, None)
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(it))
        self._show_current()
        self._update_actions()

    def clear_list(self):
        self.items.clear()
        self.tree.clear()
        self._show_current()
        self._update_actions()

    def _update_actions(self):
        ok = sum(1 for _, pal, _ in self.items.values() if pal is not None)
        self.a_convert.setEnabled(ok > 0)
        self.a_remove.setEnabled(bool(self.tree.selectedItems()))
        self.a_clear.setEnabled(bool(self.items))
        self.lb_empty.setVisible(not self.items)
        n = sum(len(pal.swatches) for _, pal, _ in self.items.values() if pal is not None)
        self.lb_count.setText(f"{ok} Palette(n) · {n} Farben" if self.items else "")

    # =====================================================================
    # Farbansicht
    # =====================================================================
    def _show_current(self):
        self.colors_view.clear()
        self.lb_warn.setVisible(False)
        it = self.tree.currentItem()
        self._show_target_status()
        self.btn_names.setEnabled(False)
        if it is None:
            self.lb_info.setText("")
            return
        path = it.data(COL_FILE, Qt.UserRole)
        _, pal, err = self.items.get(path, (None, None, ""))
        if pal is None:
            self.lb_info.setText(os.path.basename(path))
            self.lb_warn.setText(f"<span style='color:{self.colors['err']}'>✕ {err}</span>")
            self.lb_warn.setVisible(True)
            return
        sws = self._swatches(pal)
        _, dups = convert.unique_names(sws)
        dupset = convert.duplicate_names(sws)
        n_ren = sum(1 for sw in sws if sw.name != sw.name_src)
        info = [f"{pal.kind} · {len(pal.swatches)} Farben · "
                f"{' / '.join(_model_label(m) for m in pal.models)}"]
        if pal.spot_count:
            info.append(f"davon {pal.spot_count} schon als Volltonfarbe")
        if n_ren:
            info.append(f"{n_ren} Namen angepasst")
        self.lb_info.setText(" · ".join(info))
        self.btn_names.setEnabled(True)
        cxf = self.chk_cxf.isChecked()
        cmyk = self._cmyk_converter() if cxf else None
        items = []
        ov = self._rules(pal).get("overrides", {})
        for sw in sws:
            row = QTreeWidgetItem(["", sw.name, sw.name_src if sw.name != sw.name_src else "",
                                   _model_label(sw.model), convert.value_text(sw)])
            row.setData(1, Qt.UserRole, sw.name_src)
            row.setFlags(row.flags() | Qt.ItemIsEditable)
            row.setToolTip(1, "Doppelklick zum Ändern" + (" · einzeln geändert" if sw.name_src in ov else ""))
            if sw.name_src in ov:
                row.setForeground(1, QColor(self.colors["head"]))
            if sw.name in dupset:
                row.setForeground(1, QColor(self.colors["err"]))
            row.setForeground(2, QColor(self.colors["muted"]))
            row.setIcon(0, swatch_icon(convert.preview_rgb(sw)))
            tip = []
            if sw.model in ("LAB", "CMYK", "RGB"):
                cm, t = convert.corel_tints(sw)
                tip.append(f"CorelDRAW: {cm} " + ", ".join(f"{x:.4f}" for x in t))
            if cxf and sw.model != "LAB":
                try:
                    (_, lab), = convert.cxf_labs([sw], cmyk)[0]
                    tip.append("CxF: L {}  a {}  b {}".format(*(convert._n(v, 2) for v in lab)))
                except convert.PaletteError:
                    tip.append("CxF: kein CMYK-Profil")
            if tip:
                row.setToolTip(4, "\n".join(tip))
            items.append(row)
        self.colors_view.blockSignals(True)
        self.colors_view.addTopLevelItems(items)
        self.colors_view.blockSignals(False)
        self.colors_view.setColumnHidden(2, n_ren == 0)
        warns = list(pal.warnings)
        if not self.chk_sort.isChecked() and convert.is_lexically_numbered(pal.swatches):
            warns.insert(0, "Farben sind alphabetisch sortiert (1, 10, 11 … 2) – Option „nach Nummer "
                            "sortieren“ nutzen")
        dots = convert.trailing_dots(pal.swatches)
        if dots and not self.chk_dots.isChecked():
            warns.insert(0, f"{dots} Farbname(n) enden mit Punkt – Option „Punkt am Ende von Farbnamen "
                            "entfernen“ nutzen, falls der Punkt nicht zum Namen gehört")
        if dups:
            warns.insert(0, f"{dups} doppelte(r) Farbname(n) – werden mit (2), (3) … durchnummeriert")
        if cxf:
            n_cmyk = sum(1 for sw in sws if sw.model == "CMYK")
            n_rgb = sum(1 for sw in sws if sw.model in ("RGB", "GRAY"))
            if n_cmyk and cmyk is None:
                warns.insert(0, f"CxF: {n_cmyk} CMYK-Farbe(n), aber kein CMYK-Profil gewählt")
            elif n_cmyk:
                warns.append(f"CxF: {n_cmyk} CMYK-Farbe(n) → Lab über {cmyk.description} "
                             f"(relativ farbmetrisch, {cmyk.method})")
            if n_rgb:
                warns.append(f"CxF: {n_rgb} RGB-/Graufarbe(n) → Lab über sRGB")
        if warns:
            shown = warns[:6] + ([f"… und {len(warns) - 6} weitere"] if len(warns) > 6 else [])
            self.lb_warn.setText("<br>".join(f"<span style='color:{self.colors['warn']}'>⚠ "
                                             f"{w}</span>" for w in shown))
            self.lb_warn.setVisible(True)
        self._apply_filter(self.ed_filter.text())

    @staticmethod
    def _rules_key(path):
        return os.path.basename(path).lower()

    def _rules(self, pal):
        return self.settings.rename_rules.get(self._rules_key(pal.path)) or convert.empty_rules()

    def _set_rules(self, pal, rules):
        key = self._rules_key(pal.path)
        if convert.rules_active(rules):
            self.settings.rename_rules[key] = rules
        else:
            self.settings.rename_rules.pop(key, None)
        self.settings.save()

    def _swatches(self, pal):
        """Farben wie sie gespeichert werden: Punkt entfernen, Namensregeln, Einzelnamen, Sortierung."""
        sws = convert.apply_names(pal.swatches, self._rules(pal), self.chk_dots.isChecked())
        return convert.natural_sorted(sws) if self.chk_sort.isChecked() else sws

    def _current_pal(self):
        it = self.tree.currentItem()
        if it is None:
            return None
        return self.items.get(it.data(COL_FILE, Qt.UserRole), (None, None, None))[1]

    def rename_dialog(self):
        pal = self._current_pal()
        if pal is None:
            return
        n = sum(1 for _, p, _ in self.items.values() if p is not None)
        dlg = RenameDialog(self, pal.title, pal.swatches, self._rules(pal), self.chk_dots.isChecked(),
                           self.colors, n)
        if dlg.exec() != QDialog.Accepted:
            return
        rules = dlg.current_rules()
        self._set_rules(pal, rules)
        if dlg.chk_all.isChecked():
            for _, other, _ in self.items.values():
                if other is None or other is pal:
                    continue
                r = dict(self._rules(other))
                r.update({k: rules[k] for k in ("replace", "prefix", "suffix", "clean")})
                self._set_rules(other, r)
        self._refresh_rename_marks()
        self._show_current()

    def _on_color_renamed(self, item, col):
        if col != 1:
            return
        pal = self._current_pal()
        if pal is None:
            return
        src = item.data(1, Qt.UserRole)
        new = " ".join(item.text(1).split())
        rules = dict(self._rules(pal))
        ov = dict(rules.get("overrides", {}))
        auto = convert.rename(src, {**rules, "overrides": {}}, self.chk_dots.isChecked())
        if not new or new == auto:
            ov.pop(src, None)                       # zurück zur Regel
        else:
            ov[src] = new
        rules["overrides"] = ov
        self._set_rules(pal, rules)
        self._refresh_rename_marks()
        QTimer.singleShot(0, self._show_current)

    def _colors_menu(self, pos):
        pal = self._current_pal()
        if pal is None:
            return
        m = QMenu(self)
        it = self.colors_view.itemAt(pos)
        if it is not None:
            a = m.addAction("Namen ändern")
            a.triggered.connect(lambda: self.colors_view.editItem(it, 1))
        sel = [i.data(1, Qt.UserRole) for i in self.colors_view.selectedItems()]
        ov = self._rules(pal).get("overrides", {})
        a = m.addAction("Einzelnamen zurücksetzen")
        a.setEnabled(any(s in ov for s in sel))
        a.triggered.connect(lambda: self._reset_overrides(pal, sel))
        m.addSeparator()
        m.addAction("Namen anpassen …", self.rename_dialog)
        if it is not None:
            m.addAction("Ähnliche Spotfarben suchen …", lambda: self.match_dialog(self.selected_lab()))
        m.exec(self.colors_view.viewport().mapToGlobal(pos))

    def _reset_overrides(self, pal, names):
        rules = dict(self._rules(pal))
        rules["overrides"] = {k: v for k, v in rules.get("overrides", {}).items() if k not in names}
        self._set_rules(pal, rules)
        self._refresh_rename_marks()
        self._show_current()

    def _refresh_rename_marks(self):
        """Spalte „Palette“: ✎ wenn Namensregeln aktiv sind."""
        self.tree.blockSignals(True)
        for path, (it, pal, _) in self.items.items():
            if pal is None:
                continue
            on = convert.rules_active(self._rules(pal))
            it.setText(COL_TITLE, pal.title + ("  ✎" if on else ""))
            it.setToolTip(COL_TITLE, ("Farbnamen angepasst (Regeln gespeichert)\n" if on else "")
                          + "Palettenname in CorelDRAW (der Zusatz wird angehängt) – Doppelklick zum Ändern")
        self.tree.blockSignals(False)

    def _apply_filter(self, text):
        t = text.strip().lower()
        for i in range(self.colors_view.topLevelItemCount()):
            it = self.colors_view.topLevelItem(i)
            it.setHidden(bool(t) and t not in it.text(1).lower() and t not in it.text(2).lower())

    # =====================================================================
    # Umwandeln
    # =====================================================================
    def convert_all(self):
        self._collect_settings()
        s = self.settings
        for ext in self._formats():
            d = self._out_dir(ext)
            if d:
                try:
                    os.makedirs(d, exist_ok=True)
                except OSError as e:
                    QMessageBox.warning(self, APP_NAME, f"Zielordner kann nicht angelegt werden:\n{d}\n{e}")
                    return
        jobs = [(p, pal) for p, (_, pal, _) in self.items.items() if pal is not None]
        if not jobs:
            return
        cmyk = None
        if self.chk_cxf.isChecked():
            need = [os.path.basename(p) for p, pal in jobs if any(sw.model == "CMYK" for sw in pal.swatches)]
            cmyk = self._cmyk_converter()
            if need and cmyk is None:
                QMessageBox.warning(self, APP_NAME, "Für den CxF-Export brauchen CMYK-Farben ein CMYK-Profil "
                                    "(z. B. ISO Coated v2):\n\n" + "\n".join(need[:8]) +
                                    "\n\nBitte unter „CMYK-Profil“ eines wählen.")
                return
        targets = {}
        for p, pal in jobs:
            for _, t in self._targets(p):
                targets.setdefault(t, []).append(p)
        clash = [t for t, src in targets.items() if len(src) > 1]
        if clash:
            QMessageBox.warning(self, APP_NAME, "Mehrere Paletten würden dieselbe Zieldatei ergeben:\n\n"
                                + "\n".join(os.path.basename(t) for t in clash)
                                + "\n\nBitte den Ordner leeren („neben der Quelldatei“) oder eine der Dateien entfernen.")
            return
        exist = [t for t in targets if os.path.exists(t)]
        if exist and not s.overwrite:
            r = QMessageBox.question(
                self, APP_NAME, f"{len(exist)} Zieldatei(en) gibt es schon:\n\n"
                + "\n".join(os.path.basename(t) for t in exist[:8])
                + ("\n…" if len(exist) > 8 else "") + "\n\nÜberschreiben?",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.No)
            if r == QMessageBox.Cancel:
                return
            skip_existing = r != QMessageBox.Yes
        else:
            skip_existing = False

        ok = fail = skipped = 0
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for p, pal in jobs:
                written, errors, skips = [], [], 0
                sws = self._swatches(pal)
                for ext, dst in self._targets(p):
                    if skip_existing and os.path.exists(dst):
                        skips += 1
                        continue
                    try:
                        if ext == ".xml":
                            suffix = self.ed_suffix.text().strip()
                            title = pal.title if not suffix or pal.title.endswith(suffix) \
                                else pal.title + suffix
                            convert.write_corel_xml(dst, title, sws, spot=s.spot)
                        else:
                            labs, _ = convert.cxf_labs(sws, cmyk)
                            convert.write_cxf(dst, pal.title, labs)
                    except Exception as e:
                        errors.append(f"{os.path.basename(dst)}: {e}")
                        continue
                    written.append(dst)
                    self.last_out[ext] = os.path.dirname(dst)
                if errors:
                    self._paint_state(p, "err", "Fehler: " + "; ".join(errors))
                    fail += 1
                elif written:
                    self._paint_state(p, "ok", "✓ " + " + ".join(
                        os.path.splitext(w)[1][1:].upper() for w in written)
                        + (" (Rest vorhanden)" if skips else ""))
                    self.items[p][0].setToolTip(COL_STATE, "\n".join(written))
                    ok += 1
                else:
                    self._paint_state(p, "skip", "übersprungen (vorhanden)")
                    skipped += 1
        finally:
            QApplication.restoreOverrideCursor()
        s.save()
        fm = []
        if self.chk_xml.isChecked():
            fm.append("CorelDRAW-XML (" + ("Volltonfarben" if s.spot else "Prozessfarben") + ")")
        if self.chk_cxf.isChecked():
            fm.append("PrintFactory-CxF")
        msg = f"{ok} Palette(n) gespeichert: " + " + ".join(fm)
        if skipped:
            msg += f", {skipped} übersprungen"
        if fail:
            msg += f", {fail} mit Fehler"
        self.st_msg.setText(msg)

    def open_out_dir(self, ext=None):
        exts = [ext] if ext else self._formats()
        it = self.tree.currentItem()
        cur = it.data(COL_FILE, Qt.UserRole) if it is not None else None
        dirs = []
        for e in exts:
            d = self._out_dir(e) or self.last_out.get(e) or (os.path.dirname(cur) if cur else "")
            if d and os.path.isdir(d) and d not in dirs:
                dirs.append(d)
        if not dirs:
            self.st_msg.setText("Kein Zielordner vorhanden")
        for d in dirs:
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # =====================================================================
    # Ziehen & Ablegen, Schließen
    # =====================================================================
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths)
            e.acceptProposedAction()

    # =====================================================================
    # Farbe suchen
    # =====================================================================
    def _lab_of(self, sw):
        """Lab D50 einer Palettenfarbe (CMYK über das gewählte Profil) oder None."""
        try:
            (_, lab), = convert.cxf_labs([sw], self._cmyk_converter())[0]
            return lab
        except convert.PaletteError:
            return None

    def selected_lab(self):
        pal = self._current_pal()
        it = self.colors_view.currentItem()
        sel = self.colors_view.selectedItems()
        if sel:
            it = sel[0]
        if pal is None or it is None:
            return None
        src = it.data(1, Qt.UserRole)
        for sw in self._swatches(pal):
            if sw.name_src == src:
                return self._lab_of(sw)
        return None

    def palette_labs(self):
        """[(Quelle, [(Name, Lab)])] der geladenen Paletten und Anzahl übersprungener CMYK-Farben."""
        out, skipped = [], 0
        cmyk = self._cmyk_converter()
        for path, (_it, pal, _err) in self.items.items():
            if pal is None:
                continue
            colors = []
            for sw in self._swatches(pal):
                if sw.model == "CMYK" and cmyk is None:
                    skipped += 1
                    continue
                lab = self._lab_of(sw)
                if lab is not None:
                    colors.append((sw.name, lab))
            out.append((os.path.basename(path), colors))
        return out, skipped

    def match_dialog(self, lab=None):
        dlg = getattr(self, "_match_dlg", None)
        if dlg is None:
            dlg = self._match_dlg = MatchDialog(self)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        if lab is not None:
            dlg.set_lab(lab)
        else:
            dlg.search()

    def closeEvent(self, e):
        self._collect_settings()
        self.settings.save()
        e.accept()


def main():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SpotPalette")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    args = [a for a in sys.argv[1:] if os.path.exists(a)]
    if args:
        QTimer.singleShot(0, lambda: w.add_paths(args))
    sys.exit(app.exec())
