"""Dialog „Farben ersetzen“: Prozessfarben von Hand Spotfarben aus der Bibliothek zuordnen."""
import datetime
import io
import json
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QTableWidget, QTableWidgetItem,
                               QHeaderView, QLineEdit, QListWidget, QListWidgetItem, QLabel,
                               QPushButton, QDialogButtonBox, QAbstractItemView, QSplitter, QWidget,
                               QComboBox, QMessageBox, QToolButton, QMenu, QFileDialog, QDoubleSpinBox)

from . import recolor, spotlib, spots
from .icons import finish_icon
from .printdialog import label_pages


# ---------------------------------------------------------------------------
# Farbfelder (nur zur Orientierung, sRGB)
# ---------------------------------------------------------------------------
class Swatches:
    def __init__(self, cmyk_icc=None):
        self._t = None
        if cmyk_icc:
            try:
                from PIL import ImageCms
                src = ImageCms.ImageCmsProfile(io.BytesIO(cmyk_icc))
                self._t = ImageCms.buildTransform(src, ImageCms.createProfile("sRGB"), "CMYK",
                                                  "RGB", renderingIntent=1)
            except Exception:
                self._t = None

    def key_rgb(self, key):
        space, vals = key
        n = recolor.ncomp(space)
        if n == 4:
            if self._t is not None:
                from PIL import Image, ImageCms
                im = Image.new("CMYK", (1, 1), tuple(round(v * 255) for v in vals))
                return ImageCms.applyTransform(im, self._t).getpixel((0, 0))
            c, m, y, k = vals
            return tuple(round(255 * (1 - min(1, v + k))) for v in (c, m, y))
        if n == 3:
            return tuple(round(v * 255) for v in vals)
        g = round(vals[0] * 255)
        return (g, g, g)

    @staticmethod
    def lab_rgb(lab):
        L, a, b = lab
        fy = (L + 16) / 116
        fx, fz = fy + a / 500, fy - b / 200

        def inv(t):
            return t ** 3 if t > 6 / 29 else 3 * (6 / 29) ** 2 * (t - 4 / 29)
        X, Y, Z = 0.9642 * inv(fx), inv(fy), 0.8249 * inv(fz)
        # D50 -> sRGB (Bradford-adaptiert)
        r = 3.1338561 * X - 1.6168667 * Y - 0.4906146 * Z
        g = -0.9787684 * X + 1.9161415 * Y + 0.0334540 * Z
        bl = 0.0719453 * X - 0.2289914 * Y + 1.4052427 * Z

        def enc(v):
            v = max(0.0, min(1.0, v))
            v = 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
            return round(v * 255)
        return (enc(r), enc(g), enc(bl))


def _icon(rgb, size=18):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setPen(QColor(0, 0, 0, 90))
    p.setBrush(QColor(*rgb))
    p.drawRect(0, 0, size - 1, size - 1)
    p.end()
    return QIcon(pm)


DUP_DE = 1.0        # ab diesem ΔE76 gelten gleichnamige Bibliotheksfarben als verschieden


def _de76(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def library_colors():
    """([(Name, Lab, Bibliothek)], Doppelte) aller aktiven Bibliotheken, je Name der erste Treffer
    (wie im RIP: Reihenfolge der Bibliotheken). Doppelte: norm-Name -> [(Bibliothek, Lab), …] für
    Namen, die in mehreren Bibliotheken mit verschiedenen Werten stehen (erster Eintrag = verwendet)."""
    out, first, all_ = [], {}, {}
    for lib in spots.libs():
        for k, (name, lab) in lib.colors.items():
            all_.setdefault(k, []).append((lib.title, tuple(lab)))
            if k in first:
                continue
            first[k] = True
            out.append((name, tuple(lab), lib.title))
    out.sort(key=lambda t: spotlib.norm(t[0]))
    dups = {}
    for k, hits in all_.items():
        if len(hits) > 1 and any(_de76(h[1], hits[0][1]) > DUP_DE for h in hits[1:]):
            dups[k] = hits
    return out, dups


FILE_EXT = ".pvcolors"
FILE_FORMAT = "PrimeView-Farbzuordnungen"
FILE_FORMATS = (FILE_FORMAT, "PageView-Farbzuordnungen")     # Dateien aus PageView (bis 1.7.14) bleiben lesbar
TOLERANCES = (0.0, 0.5, 1.0, 2.0)          # Prozentpunkte je Kanal
USE_TEXT = {"f": "Fläche/Text", "s": "Kontur", "a": "alle", "c": "Schneidekontur", "g": "Lackfläche",
            "w": "Weißfläche"}
SHAPE_ROW = {"c": "Schneidekontur", "g": "Lack (Fläche)", "w": "Weiß (Fläche)"}   # mit Kennzeichen (icons.finish_icon)
SHAPE_TIP = {
    "c": "Schneidekontur: Objekte dieser Farbe (Flächen, Text, Linien) werden verschmolzen; die Haarlinie in der "
         "zugeordneten Spotfarbe läuft um die gemeinsame Form. Die Objekte selbst bleiben unverändert.",
    "g": "Lack: Objekte dieser Farbe (Flächen, Text, Linien) werden verschmolzen; die gemeinsame Form wird "
         "zusätzlich als überdruckende Fläche in der zugeordneten Spotfarbe (Varnish) angelegt. "
         "Das Motiv bleibt unverändert; Anzeige als rosa Schicht.",
    "w": "Weiß: Objekte dieser Farbe (Flächen, Text, Linien) werden verschmolzen; die gemeinsame Form wird "
         "zusätzlich als überdruckende Fläche in der zugeordneten Spotfarbe (White) angelegt. "
         "Das Motiv bleibt unverändert; Anzeige als mintfarbene Schicht."}


def default_save_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    return os.path.join(base, "PrimeView", "Farbzuordnungen")


def _space_text(kind, n, profile):
    fam = {1: "Grau", 3: "RGB", 4: "CMYK"}.get(n, "?")
    if kind == "icc":
        return f"{fam} (ICC{': ' + profile if profile else ''})"
    return f"{fam} (Gerätefarbe)"


def _lab_text(lab):
    return " / ".join(f"{v:.1f}".replace(".", ",") for v in lab)


# ---------------------------------------------------------------------------
class RecolorDialog(QDialog):
    """„Übernehmen“ wendet die Zuordnung an (Signal `apply_requested`), das Fenster bleibt offen;
    geschlossen wird nur über Abbrechen bzw. (X)."""
    apply_requested = Signal()
    COLS = ("", "Farbraum", "Werte", "Verwendung", "Vorkommen", "Seiten", "→ Spotfarbe")

    def __init__(self, colors, rules, cmyk_icc=None, parent=None, alt="lab", spot_info=None,
                 manage_libs=None, icc_name=None, save_dir="", tolerance=0.5, doc_name="", picker=None):
        super().__init__(parent)
        self.picker = picker                     # Pipette: Bildschirmpunkt -> (r, g, b) der Seite oder None
        self._picking = False
        self.row_rgb = {}                        # Zeile -> angezeigte Farbe (für die Pipette)
        self.setWindowTitle("Farben ersetzen")
        self.resize(1180, 700)
        self.colors = colors                     # Dokument-Schlüssel -> ColorUse
        self.icc_name = icc_name or (lambda _space: "")
        self.save_dir = save_dir or default_save_dir()
        self.doc_name = doc_name
        self.extra_lab = {}                      # norm-Name -> Lab (geladen / aus früheren Regeln)
        self.approx = {}                         # Zeile -> Hinweis (ungefährer Treffer beim Laden)
        self.specs = {}                          # 284: Zeile (Weiß/Lack) -> (spec, Spread mm)
        for (rk_, rv_) in (rules or {}).items():
            if rk_[1] in (recolor.WHITE, recolor.GLOSS) and isinstance(rv_, tuple) and len(rv_) > 2 and rv_[2]:
                self.specs[rk_] = (rv_[2], float(rv_[3] or 0.0) if len(rv_) > 3 else 0.0)
        # Farben mit Schneidekontur-Regel bekommen eine eigene Zeile „✂ Schneidekontur“
        self._cut_keys = {(k, u) for (k, u) in rules if u in recolor.SHAPE_USES}
        self.rows = self._build_rows()
        # Zeile (Dokument-Schlüssel, f/s/a) -> Name (die Alternativfarbe wird beim Übernehmen festgelegt)
        self.rules = self._rules_for_rows(rules)
        self.sw = Swatches(cmyk_icc)
        self.manage_libs = manage_libs           # Callback: Bibliotheken verwalten -> bool
        self._load_lib()

        root = QVBoxLayout(self)
        head = QLabel("Links eine oder mehrere Farben des Dokuments wählen, rechts die Spotfarbe "
                      "aus der Bibliothek – dann „Zuordnen“ (oder Doppelklick auf die Spotfarbe). "
                      "Ersetzt wird nur der exakte Farbwert.")
        head.setWordWrap(True)
        root.addWidget(head)
        split = QSplitter(Qt.Horizontal)
        root.addWidget(split, 1)

        # links: Farben im Dokument
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.spot_info = spot_info or {}
        nsp = sum(1 for k in colors if recolor.is_spot_key(k))
        lhead = QHBoxLayout()
        lhead.addWidget(QLabel(f"<b>Farben im Dokument</b> – {len(colors) - nsp} Prozessfarben "
                               f"(Flächen, Konturen, Text)" + (f", {nsp} vorhandene Spotfarbe(n)"
                                                               if nsp else "")), 1)
        self.pick_lbl = QLabel("")
        self.pick_lbl.setObjectName("muted")
        lhead.addWidget(self.pick_lbl)
        self.b_pick = QPushButton("⌖ Pipette")
        self.b_pick.setAutoDefault(False)
        self.b_pick.setToolTip("Farbe in der Seite aufnehmen: Pipette anklicken, dann auf eine Stelle der Seite "
                               "klicken – die passende Farbe wird in der Liste markiert.\nDas Fenster wird solange "
                               "durchscheinend; auch ein Klick durch das Fenster hindurch trifft die Seite. "
                               "Esc oder Rechtsklick bricht ab.")
        self.b_pick.setVisible(picker is not None)
        self.b_pick.clicked.connect(self._start_pick)
        lhead.addWidget(self.b_pick)
        ll.addLayout(lhead)
        self.table = QTableWidget(0, len(self.COLS))
        for c, title in enumerate(self.COLS):
            h = QTableWidgetItem(title)
            # Überschrift so ausrichten wie die Werte darunter
            # Vorkommen und Seiten: Überschrift und Werte zentriert untereinander
            h.setTextAlignment((Qt.AlignHCenter if c in (4, 5) else Qt.AlignLeft) | Qt.AlignVCenter)
            self.table.setHorizontalHeaderItem(c, h)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setSortingEnabled(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(6, QHeaderView.Stretch)     # Spotfarbe bekommt den Rest
        ll.addWidget(self.table, 1)
        split.addWidget(left)

        # rechts: Bibliothek
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        hrow = QHBoxLayout()
        self.lib_head = QLabel("")
        hrow.addWidget(self.lib_head, 1)
        self.b_libs = QPushButton("Bibliotheken …")
        self.b_libs.setToolTip("Bibliotheken ein-/ausschalten und Reihenfolge festlegen "
                               "(gemeinsam mit ProofView)")
        self.b_libs.setAutoDefault(False)
        self.b_libs.setVisible(manage_libs is not None)
        self.b_libs.clicked.connect(self._manage_libs)
        hrow.addWidget(self.b_libs)
        rl.addLayout(hrow)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Suchen, z. B. 185 C oder Cool Gray")
        self.search.setClearButtonEnabled(True)
        rl.addWidget(self.search)
        self.list = QListWidget()
        self.list.setUniformItemSizes(True)
        rl.addWidget(self.list, 1)
        self.nolib = QLabel("")
        self.nolib.setWordWrap(True)
        self.nolib.setObjectName("muted")
        rl.addWidget(self.nolib)
        self._update_lib_head()
        split.addWidget(right)
        split.setSizes([720, 420])

        # Schaltflächen
        row = QHBoxLayout()
        self.b_assign = QPushButton("← Zuordnen")
        self.b_hide = QPushButton("⊘ Nicht drucken")
        self.b_hide.setToolTip("Markierte Farben nicht drucken – Flächen, Konturen und Text in dieser "
                               "Farbe werden aus der Datei entfernt (z. B. Hilfslinien, Bemaßung, Kontur "
                               "für den Plotter). Rückgängig mit „Zuordnung entfernen“ bzw. Strg+Z.")
        self.b_cut = QPushButton("✂ Kontur · Lack · Weiß")
        cutn = recolor.cut_default()
        self.b_cut.setToolTip(
            "Schneidekontur, Lack und Weiß für die markierten Farben. Zuerst werden alle Objekte einer Farbe "
            "verschmolzen (Flächen, Text und Linien, auch in fast gleicher Farbe). Die gemeinsame Form bekommt "
            f"dann\n• Schneidekontur: eine Haarlinie in „{cutn}“ genau auf der Außenkante (ohne Abstand),\n"
            "• Lack: eine überdruckende Fläche in „Varnish“,\n• Weiß: eine überdruckende Fläche in „White“.\n"
            "Einer Farbe können alle drei zugeordnet werden. Das Motiv selbst bleibt unverändert; je Funktion "
            "entsteht eine eigene Zeile, entfernen mit „Zuordnung entfernen“ auf dieser Zeile.\n"
            f"Schneidekontur: ist rechts eine Spotfarbe markiert, wird diese statt „{cutn}“ verwendet.")
        self.cut_menu = QMenu(self)
        for use, text in (("c", f"Schneidekontur ({cutn})"), ("g", "Lack als Fläche (Varnish)"),
                          ("w", "Weiß als Fläche (White)")):
            self.cut_menu.addAction(finish_icon(use), text).triggered.connect(lambda _c=False, u=use: self._cut((u,)))
        self.cut_menu.addSeparator()
        self.cut_menu.addAction(finish_icon("cgw"), "Alle drei").triggered.connect(
            lambda _c=False: self._cut(recolor.SHAPE_USES))
        self.cut_menu.addAction(finish_icon("gw"), "Lack + Weiß").triggered.connect(
            lambda _c=False: self._cut(recolor.FILL_USES))
        self.b_cut.setMenu(self.cut_menu)
        self.b_clear = QPushButton("Zuordnung entfernen")
        self.b_clear_all = QPushButton("Alle Zuordnungen entfernen")
        row.addWidget(self.b_assign)
        row.addWidget(self.b_hide)
        row.addWidget(self.b_cut)
        row.addWidget(self.b_clear)
        row.addWidget(self.b_clear_all)
        row.addStretch(1)
        row.addWidget(QLabel("Alternativfarbe:"))
        self.cb_alt = QComboBox()
        self.cb_alt.addItem("Bibliothekswert (Lab)", "lab")
        self.cb_alt.addItem("bisheriger Farbwert", "orig")
        self.cb_alt.setCurrentIndex(max(0, self.cb_alt.findData(alt)))
        self.cb_alt.setToolTip(
            "Bibliothekswert (Lab): auch Programme ohne Farbbibliothek (Acrobat, PrintFactory "
            "Layout) zeigen die Spotfarbe an; kennt der RIP den Namen nicht, druckt er den "
            "Bibliothekswert.\nBisheriger Farbwert: kennt der RIP den Namen nicht, druckt die "
            "Datei wie vorher – Layout und Acrobat zeigen dann aber die alte Farbe.")
        row.addWidget(self.cb_alt)
        root.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Zuordnungen:"))
        self.b_save = QPushButton("Speichern …")
        self.b_save.setToolTip("Zuordnungen in eine Datei speichern, um sie auf andere Dateien anzuwenden")
        self.b_load = QToolButton()
        self.b_load.setText("Laden")
        self.b_load.setPopupMode(QToolButton.InstantPopup)
        self.b_load.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.b_load.setToolTip("Gespeicherte Zuordnungen laden und auf die Farben dieser Datei anwenden "
                               "(erst mit „Übernehmen“ wirksam)")
        self.load_menu = QMenu(self.b_load)
        self.load_menu.aboutToShow.connect(self._fill_load_menu)
        self.b_load.setMenu(self.load_menu)
        row2.addWidget(self.b_save)
        row2.addWidget(self.b_load)
        row2.addSpacing(16)
        row2.addWidget(QLabel("Toleranz beim Laden:"))
        self.cb_tol = QComboBox()
        for t in TOLERANCES:
            self.cb_tol.addItem("exakt" if t == 0 else f"± {str(t).replace('.', ',').rstrip('0').rstrip(',')} %", t)
        i = min(range(len(TOLERANCES)), key=lambda j: abs(TOLERANCES[j] - float(tolerance or 0)))
        self.cb_tol.setCurrentIndex(i)
        self.cb_tol.setToolTip("Abweichung je Farbkanal in Prozentpunkten, bis zu der eine gespeicherte "
                               "Farbe noch als gleich gilt (z. B. CMYK-Rundung aus anderen Programmen). "
                               "Bei mehreren Treffern gilt der nächstliegende. Ungefähre Treffer – auch "
                               "gleiche Werte als Gerätefarbe statt mit ICC-Profil – sind mit ≈ markiert.")
        row2.addWidget(self.cb_tol)
        row2.addStretch(1)
        root.addLayout(row2)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color: #d29922;")
        self.warn.hide()
        root.addWidget(self.warn)
        hint = QLabel("Prozessfarben: nicht ersetzt werden Bilder, Verläufe, Muster und Anmerkungen. "
                      "Vorhandene Spotfarben (✓ in der Bibliothek, ≈ nur ähnlicher Name, ⚠ nicht "
                      "gefunden) werden beim Zuordnen umbenannt – überall, auch in Bildern und "
                      "Verläufen, Tonwerte bleiben (wird nur die Kontur anders zugeordnet als die Fläche, "
                      "bekommt die Kontur eine eigene Spotfarbe). Die Spotfarbe trägt exakt den "
                      "Bibliotheksnamen. Farben, die für Fläche und Kontur verwendet werden, stehen in "
                      "zwei Zeilen. "
                      "Überdrucken bleibt unverändert. Gilt für das ganze Dokument, Rückgängig mit Strg+Z.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        root.addWidget(hint)
        brow = QHBoxLayout()
        self.applied_lbl = QLabel("")
        self.applied_lbl.setObjectName("muted")
        brow.addWidget(self.applied_lbl, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        self.b_apply = bb.button(QDialogButtonBox.Apply)
        self.b_apply.setText("Übernehmen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        for b in bb.buttons():                  # Enter (z. B. im Suchfeld) löst nichts aus
            b.setAutoDefault(False)
            b.setDefault(False)
        self.b_apply.clicked.connect(self._apply)
        bb.rejected.connect(self.reject)
        brow.addWidget(bb)
        root.addLayout(brow)
        self._applied = self._state()           # zuletzt angewendeter Stand

        self.b_assign.clicked.connect(self._assign)
        self.b_clear.clicked.connect(self._clear)
        self.b_hide.clicked.connect(self._hide)
        self.b_clear_all.clicked.connect(self._clear_all)
        self.b_save.clicked.connect(self._save)
        self.list.itemDoubleClicked.connect(lambda _it: self._assign())
        self.search.textChanged.connect(self._filter)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self.cb_alt.currentIndexChanged.connect(lambda _i: self._update_buttons())

        self._fill_table()
        self._fill_list()
        self._update_buttons()

    # ------------------------------------------------------------------
    def _build_rows(self):
        """Zeilen (Dokument-Schlüssel, Verwendung): Farben mit Fläche/Text und Kontur zweimal."""
        order = sorted(self.colors.items(),
                       key=lambda kv: (not recolor.is_spot_key(kv[0]), -kv[1].count, str(kv[0])))
        rows = []
        for k, u in order:
            if (u.fill + u.other) and u.stroke:
                rows += [(k, "f"), (k, "s")]
            else:
                rows.append((k, "a"))
            for use in recolor.SHAPE_USES:
                if (k, use) in self._cut_keys and (u.fill or u.stroke):
                    rows.append((k, use))
        return rows

    def _rules_for_rows(self, rules):
        """Regeln des Dokuments auf die Zeilen abbilden (Name; Lab merken)."""
        rowset = set(self.rows)
        out = {}
        items = []
        for rk, v in rules.items():
            name, lab = (v[0], v[1] if len(v) > 1 else None) if isinstance(v, tuple) else (v, None)
            if lab is not None and name != recolor.HIDE:
                self.extra_lab[spotlib.norm(name)] = tuple(lab)
            items.append((rk, name))
        for (k, u), name in items:          # genaue Verwendung zuerst
            if (k, u) in rowset:
                out[(k, u)] = name
        for (k, u), name in items:
            if (k, u) in rowset:
                continue
            if u == "a":
                for uu in ("f", "s"):
                    if (k, uu) in rowset:
                        out.setdefault((k, uu), name)
            elif (k, "a") in rowset:
                out.setdefault((k, "a"), name)
        return out

    def _row_use(self, row):
        """(Text, Vorkommen, Seiten) einer Zeile."""
        k, use = row
        u = self.colors[k]
        if use in recolor.SHAPE_USES:
            return SHAPE_ROW[use], u.fill + u.stroke, u.pages
        if use == "f":
            return ("Fläche/Text" + (", Bild/Verlauf" if u.other else ""), u.fill + u.other, u.fpages)
        if use == "s":
            return "Kontur", u.stroke, u.spages
        kinds = []
        if u.fill:
            kinds.append("Fläche/Text")
        if u.stroke:
            kinds.append("Kontur")
        if u.other:
            kinds.append("Bild/Verlauf")
        return ", ".join(kinds), u.count, u.pages

    def _lab_for(self, name):
        k = spotlib.norm(name)
        lab = self.lib_lab.get(k) or self.extra_lab.get(k)
        return tuple(lab) if lab else None

    def _load_lib(self):
        self.lib, self.dups = library_colors()
        self.lib_lab = {spotlib.norm(n): lab for n, lab, _t in self.lib}
        self.lib_title = {spotlib.norm(n): t for n, _lab, t in self.lib}

    def _update_lib_head(self):
        nlibs = len(spots.libs())
        nd = len(self.dups)
        self.lib_head.setText(f"<b>Spotfarben</b> – {len(self.lib)} Farben aus {nlibs} "
                              f"Bibliothek(en)" + (f" · ⚠ {nd} doppelt" if nd else ""))
        self.lib_head.setToolTip(f"{nd} Namen stehen in mehreren aktiven Bibliotheken mit "
                                 "verschiedenen Werten." if nd else "")
        if not self.lib:
            cfg = spots.config() or spots.LibConfig()
            folder = cfg.folder() or "nicht gefunden"
            self.nolib.setText(f"Keine Farbbibliothek aktiv (Ordner: {folder}) – „Bibliotheken …“.")
        self.nolib.setVisible(not self.lib)

    def _manage_libs(self):
        if not self.manage_libs or not self.manage_libs(self):
            return
        self._load_lib()
        self._update_lib_head()
        sel = set(self._rows())
        self.list.clear()
        self._fill_list()
        self._filter(self.search.text())
        self._fill_table()
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        sm, m = self.table.selectionModel(), self.table.model()
        selection = QItemSelection()
        for r in sel:
            if r < self.table.rowCount():
                selection.select(m.index(r, 0), m.index(r, m.columnCount() - 1))
        sm.select(selection, QItemSelectionModel.ClearAndSelect)
        self._update_buttons()

    def _spot_status(self, name):
        """(Zeichen, Text, Lab oder None) für eine vorhandene Spotfarbe."""
        cfg = spots.config() or spots.LibConfig()
        hit = spotlib.lookup(name, spots.libs(), similar=cfg.spotlib_similar)
        if hit is None:
            return "⚠", "nicht in den aktiven Bibliotheken – der RIP nimmt vermutlich die " \
                        "Alternativfarbe der PDF", None
        lab, title, orig, similar = hit
        if similar:
            return "≈", f"nur ähnlicher Name: „{orig}“ in {title}", tuple(lab)
        return "✓", f"in der Bibliothek {title}", tuple(lab)

    def _spot_rgb(self, name, lab):
        if lab is not None:
            return self.sw.lab_rgb(lab)
        sp, c1 = self.spot_info.get(name, (None, None))
        try:
            if sp == "Lab" and c1:
                return self.sw.lab_rgb(c1)
            if sp in ("CMYK", "RGB", "G") and c1:
                return self.sw.key_rgb((sp, tuple(c1)))
        except Exception:
            pass
        return (150, 150, 150)

    def _alt_text(self, name):
        sp, c1 = self.spot_info.get(name, (None, None))
        if not sp:
            return ""
        if c1 and sp in ("CMYK", "RGB", "G"):
            return f"Alternativfarbe {recolor.values_label((sp, tuple(c1)))}"
        if c1 and sp == "Lab":
            return f"Alternativfarbe Lab {_lab_text(c1)}"
        return f"Alternativfarbe {sp}"

    def _fill_table(self):
        # vorhandene Spotfarben zuerst, danach Prozessfarben nach Häufigkeit
        self.keys = list(self.rows)
        by_vals = {}                                     # 244: gleiche Werte mit verschiedenen ICC-Profilen
        for k in {row[0] for row in self.rows}:
            if isinstance(k[0], tuple) and k[0] and k[0][0] == "ICC":
                by_vals.setdefault((k[0][-1], tuple(k[1])), set()).add(k)
        self._icc_twins = {k for ks in by_vals.values() if len(ks) > 1 for k in ks}
        self.table.setRowCount(len(self.rows))
        for r, row in enumerate(self.rows):
            key = row[0]
            sw = QTableWidgetItem()
            if recolor.is_spot_key(key):
                name = key[0][1]
                mark, text, lab = self._spot_status(name)
                self.row_rgb[row] = tuple(self._spot_rgb(name, lab))[:3]
                sw.setIcon(_icon(self.row_rgb[row]))
                v = QTableWidgetItem(f"{mark} {name}")
                alt = self._alt_text(name)
                tip = f"<b>{name}</b><br>{mark} {text}"
                if lab is not None:
                    tip += f"<br>Bibliothek: Lab {_lab_text(lab)}"
                if alt:
                    tip += f"<br>In der PDF: {alt}"
                if spotlib.norm(name) in self.dups:
                    v.setText(f"{mark}⚠ {name}")
                    tip += self._dup_tip(spotlib.norm(name))
                v.setToolTip(tip)
                sw.setToolTip(tip)
                self.table.setItem(r, 0, sw)
                self.table.setItem(r, 1, QTableWidgetItem("Spotfarbe"))
                self.table.setItem(r, 2, v)
            else:
                self.row_rgb[row] = tuple(self.sw.key_rgb(key))[:3]
                sw.setIcon(_icon(self.row_rgb[row]))
                self.table.setItem(r, 0, sw)
                sl = recolor.space_label(key[0])
                if isinstance(key[0], tuple) and key in self._icc_twins:   # 244: verschiedene Profile, gleiche Werte
                    nm = self.icc_name(key[0])
                    sl = f"{sl[:-1]}: {nm})" if nm and sl.endswith(")") else sl
                si_ = QTableWidgetItem(sl)
                if isinstance(key[0], tuple):
                    nm = self.icc_name(key[0])
                    if nm:
                        si_.setToolTip(f"ICC-Profil: {nm}")
                self.table.setItem(r, 1, si_)
                self.table.setItem(r, 2, QTableWidgetItem(recolor.values_label(key)))
            text, count, pages = self._row_use(row)
            ui = QTableWidgetItem(text)
            if row[1] in recolor.SHAPE_USES:
                ui.setIcon(finish_icon(row[1]))
                ui.setToolTip(SHAPE_TIP[row[1]])
            elif row[1] != "a":
                ui.setToolTip("Die Farbe wird für Fläche/Text und Kontur verwendet – beide Zeilen "
                              "lassen sich getrennt zuordnen oder ausblenden.")
            self.table.setItem(r, 3, ui)
            it = QTableWidgetItem(str(count))
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
            self.table.setItem(r, 4, it)
            pg = QTableWidgetItem(label_pages(sorted(pages), 40))
            pg.setToolTip(label_pages(sorted(pages), 2000))
            pg.setTextAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
            self.table.setItem(r, 5, pg)
            self._set_target(r)
        # „Seiten“ nach Inhalt, aber nicht breiter als 220 px (Rest geht an „→ Spotfarbe“)
        hh = self.table.horizontalHeader()
        self.table.resizeColumnsToContents()
        for c in (4, 5):            # etwas Luft links und rechts, damit die Spalten klar getrennt sind
            self.table.setColumnWidth(c, self.table.columnWidth(c) + 16)
        w = min(self.table.columnWidth(5), 220)
        hh.setSectionResizeMode(5, QHeaderView.Interactive)
        self.table.setColumnWidth(5, w)

    def _set_target(self, r):
        key = self.keys[r]
        name = self.rules.get(key)
        it = QTableWidgetItem("")
        approx = self.approx.get(key) if name else None
        if name == recolor.HIDE:
            it.setText(("≈ " if approx else "") + "⊘ nicht drucken")
            it.setToolTip("Objekte in dieser Farbe werden nicht gedruckt (aus der Datei entfernt: "
                          "Flächen und Konturen werden nicht gemalt, Text wird unsichtbar). Bilder und "
                          "Verläufe in dieser Farbe bleiben." + (f"<br><br>≈ {approx}" if approx else ""))
            f = it.font()
            f.setItalic(True)
            f.setBold(True)
            it.setFont(f)
            self.table.setItem(r, 6, it)
            return
        if name:
            k = spotlib.norm(name)
            lab = self._lab_for(name)
            title = self.lib_title.get(k, "")
            if lab:
                it.setIcon(_icon(self.sw.lab_rgb(lab)))
            text = f"{name}  ·  {title}" if title else name
            tip = [f"<b>{name}</b>"]
            if title:
                tip.append(f"Bibliothek: {title}")
            if lab:
                tip.append(f"Lab {_lab_text(lab)}")
            if k not in self.lib_lab:
                tip.append("nicht in den aktiven Bibliotheken" +
                           (" (Lab aus der gespeicherten Zuordnung)" if lab else ""))
            if k in self.dups:
                text = "⚠ " + text
                tip.append(self._dup_tip(k))
            if approx:
                text = "≈ " + text
                tip.append(f"≈ {approx}")
            try:
                from .outline import finish_kind, is_cut_name
                cut = key[1] in ("s", "a") and is_cut_name(name) and finish_kind(name) is None
            except Exception:
                cut = False
            if cut:                            # seit 1.8.38: Konturen werden umgewandelt, nicht nur umgefärbt
                text = "✂ " + text
                tip.append("✂ Schneide-Spotfarbe: geschlossene Konturen werden zu PrimeView-Schneidekonturen "
                           "(Haarlinie obenauf, Überfüllung, versetzen und einzeln entfernen möglich); offene Linien "
                           "werden umgefärbt.")
            sp = self.specs.get(key) if key[1] in (recolor.WHITE, recolor.GLOSS) else None
            if sp and sp[0]:                   # 284: Methode, Deckkraft, Spread/Choke
                from . import finishgen
                text += "  ·  " + finishgen.describe(sp[0], sp[1])
                tip.append("Methode: " + finishgen.describe(sp[0], sp[1]))
            it.setText(text)
            it.setToolTip("<br>".join(tip))
            f = it.font()
            f.setBold(True)
            it.setFont(f)
        self.table.setItem(r, 6, it)

    def _dup_tip(self, k):
        hits = self.dups[k]
        rows = "<br>".join(f"{'→ ' if i == 0 else '   '}{t}: Lab {_lab_text(l)}"
                           for i, (t, l) in enumerate(hits))
        return ("<br><span style='color:#d29922'>⚠ Der Name steht in mehreren aktiven Bibliotheken "
                "mit verschiedenen Werten:</span><br>" + rows +
                "<br>In die PDF wird nur der Name geschrieben – der RIP nimmt vermutlich den Treffer "
                "aus der zuerst gefundenen Bibliothek (→). Reihenfolge der Bibliotheken: ProofView → "
                "Einstellungen → Spotfarben.")

    def _update_warn(self):
        names = sorted({n for n in self.rules.values() if spotlib.norm(n) in self.dups},
                       key=spotlib.norm)
        if not names:
            self.warn.hide()
            return
        self.warn.setText("⚠ " + ", ".join(f"„{n}“" for n in names) +
                          (" steht" if len(names) == 1 else " stehen") +
                          " in mehreren aktiven Bibliotheken mit verschiedenen Werten. In die PDF kommt nur "
                          "der Name – der RIP nimmt vermutlich die zuerst gefundene Bibliothek "
                          "(Details im Tooltip der Zeile).")
        self.warn.show()

    def _fill_list(self):
        self.list.setUpdatesEnabled(False)
        for name, lab, title in self.lib:
            k = spotlib.norm(name)
            dup = k in self.dups
            it = QListWidgetItem(_icon(self.sw.lab_rgb(lab)),
                                 f"{'⚠ ' if dup else ''}{name}    ·  {title}")
            it.setData(Qt.UserRole, name)
            tip = f"<b>{name}</b><br>Bibliothek: {title}<br>Lab {_lab_text(lab)}"
            if dup:
                tip += self._dup_tip(k)
            it.setToolTip(tip)
            self.list.addItem(it)
        self.list.setUpdatesEnabled(True)

    def _filter(self, text):
        words = spotlib.norm(text).split()
        self.list.setUpdatesEnabled(False)
        for i in range(self.list.count()):
            it = self.list.item(i)
            t = spotlib.norm(it.text())
            it.setHidden(bool(words) and not all(w in t for w in words))
        self.list.setUpdatesEnabled(True)

    def _rows(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _update_buttons(self):
        self._update_warn()
        rows = self._rows()
        self.b_assign.setEnabled(bool(rows) and bool(self.list.selectedItems()))
        self.b_hide.setEnabled(any(self.keys[r][1] not in recolor.SHAPE_USES for r in rows))
        self.b_cut.setEnabled(any(self.colors[self.keys[r][0]].fill or self.colors[self.keys[r][0]].stroke
                                   for r in rows))
        self.b_clear.setEnabled(any(self.keys[r] in self.rules for r in rows))
        self.b_clear_all.setEnabled(bool(self.rules))
        if hasattr(self, "b_save"):
            self.b_save.setEnabled(bool(self.rules))
        if hasattr(self, "b_apply"):
            dirty = self.dirty()
            self.b_apply.setEnabled(dirty)
            if dirty:
                self.applied_lbl.setText("Nicht übernommene Änderungen")

    def _assign(self):
        rows = self._rows()
        items = self.list.selectedItems()
        if not rows or not items:
            return
        name = items[0].data(Qt.UserRole)
        for r in rows:
            self.rules[self.keys[r]] = name
            self.approx.pop(self.keys[r], None)
            self._set_target(r)
        self._update_buttons()

    def _shape_name(self, use, selected=None):
        """Spotfarbenname einer Funktion (Schneidekontur/Lack/Weiß): Bibliotheksschreibweise, sonst Vorgabe;
        Lab-Vorgabe merken, wenn die Bibliotheken die Farbe nicht kennen."""
        dname, dlab = recolor.SHAPE_DEFAULT[use]
        name = selected
        if not name and use in (recolor.GLOSS, recolor.WHITE):   # 278: immer Varnish/White
            self.extra_lab[spotlib.norm(dname)] = dlab
            return dname
        if not name:
            want = spotlib.norm(dname)
            name = next((n for n, _lab, _t in self.lib if spotlib.norm(n) == want), dname)
        if self._lab_for(name) is None:
            self.extra_lab[spotlib.norm(name)] = dlab
        return name

    def _cut(self, uses=(recolor.CUT,)):
        """Schneidekontur / Lack / Weiß für die markierten Farben: Zeilen anlegen und Spotfarbe zuordnen."""
        items = self.list.selectedItems()
        sel = items[0].data(Qt.UserRole) if items else None
        keys = []
        for r in self._rows():
            k = self.keys[r][0]
            if (self.colors[k].fill or self.colors[k].stroke) and k not in keys:
                keys.append(k)
        if not keys:
            return
        fin = {}
        if any(u in (recolor.WHITE, recolor.GLOSS) for u in uses):     # 284: Methode, Deckkraft, Spread/Choke
            from . import finishdlg
            par = self.parent()
            fin = finishdlg.ask(self, [u for u in uses if u in (recolor.WHITE, recolor.GLOSS)],
                                getattr(par, "settings", None),
                                names={u: recolor.SHAPE_DEFAULT[u][0] for u in (recolor.WHITE, recolor.GLOSS)},
                                info=f"{len(keys)} Farbe(n) markiert")
            if fin is None:
                return
            uses = tuple(u for u in uses if u == recolor.CUT) + tuple(fin)
        for use in uses:
            name = self._shape_name(use, sel if use == recolor.CUT else None)
            for k in keys:
                row = (k, use)
                if row not in self.rows:
                    at = max(i for i, rw in enumerate(self.rows) if rw[0] == k) + 1
                    self.rows.insert(at, row)
                self.rules[row] = name
                self.approx.pop(row, None)
                if use in fin:
                    if fin[use][0] is not None:
                        self.specs[row] = fin[use]
                    else:
                        self.specs.pop(row, None)
        self._fill_table()
        self.table.clearSelection()
        from PySide6.QtCore import QItemSelectionModel
        sm = self.table.selectionModel()
        for i, rw in enumerate(self.rows):
            if rw[1] in uses and rw[0] in keys:
                sm.select(self.table.model().index(i, 0),
                          QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self._update_buttons()

    def _hide(self):
        for r in self._rows():
            if self.keys[r][1] in recolor.SHAPE_USES:
                continue
            self.rules[self.keys[r]] = recolor.HIDE
            self.approx.pop(self.keys[r], None)
            self._set_target(r)
        self._update_buttons()

    def _clear(self):
        for r in self._rows():
            self.rules.pop(self.keys[r], None)
            self.approx.pop(self.keys[r], None)
            self.specs.pop(self.keys[r], None)
            self._set_target(r)
        self._update_buttons()

    def _clear_all(self):
        self.rules.clear()
        self.approx.clear()
        self.specs.clear()
        for r in range(len(self.keys)):
            self._set_target(r)
        self._update_buttons()

    # ------------------------------------------------------------------
    def _state(self):
        return (dict(self.rules), self.alt_mode())

    def dirty(self):
        return self._state() != self._applied

    def _apply(self):
        if self.dirty():
            self.apply_requested.emit()

    def mark_applied(self, text="Übernommen ✓"):
        """Vom Hauptfenster nach erfolgreichem Anwenden aufgerufen."""
        self._applied = self._state()
        self._update_buttons()
        self.applied_lbl.setText(text)

    # ------------------------------------------------------------------
    # Pipette
    # ------------------------------------------------------------------
    PICK_EXACT = 6          # größte Abweichung je Kanal (0–255) für „gefunden“
    PICK_NEAR = 36          # bis hierhin gilt die ähnlichste Farbe als Treffer („ähnlich“)

    def _start_pick(self):
        if self.picker is None or self._picking:
            return
        self._picking = True
        self.pick_lbl.setText("In die Seite klicken … (Esc bricht ab)")
        self.setWindowOpacity(0.35)
        self.grabMouse(Qt.CrossCursor)
        self.grabKeyboard()

    def _end_pick(self):
        if not self._picking:
            return
        self._picking = False
        self.releaseMouse()
        self.releaseKeyboard()
        self.setWindowOpacity(1.0)

    def mousePressEvent(self, e):
        if not self._picking:
            return super().mousePressEvent(e)
        if e.button() != Qt.LeftButton:
            self._end_pick()
            self.pick_lbl.setText("")
            return
        pos = e.globalPosition().toPoint()
        self._end_pick()
        try:
            rgb = self.picker(pos)
        except Exception:
            rgb = None
        self.select_by_rgb(rgb)

    def keyPressEvent(self, e):
        if self._picking:
            if e.key() == Qt.Key_Escape:
                self._end_pick()
                self.pick_lbl.setText("")
            return
        super().keyPressEvent(e)

    def select_by_rgb(self, rgb):
        """Zeilen der Farbe markieren, die der aufgenommenen Bildschirmfarbe entspricht.
        Rückgabe: Liste der markierten Zeilen."""
        if rgb is None:
            self.pick_lbl.setText("Keine Seite getroffen")
            return []
        best, bd = None, 1e9
        for row in self.rows:
            if row[1] in recolor.SHAPE_USES or row not in self.row_rgb:
                continue
            d = max(abs(a - b) for a, b in zip(self.row_rgb[row], rgb))
            if d < bd:
                best, bd = row[0], d
        txt = f"R {rgb[0]} · G {rgb[1]} · B {rgb[2]}"
        if best is None or bd > self.PICK_NEAR:
            self.pick_lbl.setText(f"{txt}: keine Farbe der Liste (Bild, Verlauf oder Transparenz?)")
            return []
        from PySide6.QtCore import QItemSelectionModel
        self.table.clearSelection()
        sm = self.table.selectionModel()
        hit = []
        for i, row in enumerate(self.rows):
            if row[0] == best and row[1] not in recolor.SHAPE_USES:
                sm.select(self.table.model().index(i, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
                hit.append(row)
                if len(hit) == 1:
                    self.table.scrollToItem(self.table.item(i, 0))
        self.pick_lbl.setText(txt + (" – gefunden" if bd <= self.PICK_EXACT else " – ähnlichste Farbe markiert"))
        self._update_buttons()
        return hit

    def reject(self):
        if self._picking:
            self._end_pick()
            return
        if self.dirty():
            r = QMessageBox.question(
                self, "Farben ersetzen",
                "Es gibt Zuordnungen, die noch nicht übernommen wurden.\n\n"
                "Jetzt übernehmen?",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
            if r == QMessageBox.Cancel:
                return
            if r == QMessageBox.Yes:
                self.apply_requested.emit()
                if self.dirty():                # Anwenden fehlgeschlagen
                    return
        super().reject()

    def alt_mode(self):
        return self.cb_alt.currentData()

    def tolerance(self):
        return float(self.cb_tol.currentData() or 0.0)

    def result_rules(self):
        """{(Dokument-Schlüssel, f/s/a): (Name, Lab oder None)} – Lab = Alternativfarbe aus der
        Bibliothek (bzw. aus einer geladenen Zuordnung)."""
        use_lab = self.alt_mode() == "lab"
        out = {}
        for k, name in self.rules.items():
            if name == recolor.HIDE:
                out[k] = (name, None)
                continue
            shape = k[1] in recolor.SHAPE_USES
            lab = self._lab_for(name) if (use_lab or shape) else None
            if shape and lab is None:
                lab = recolor.SHAPE_DEFAULT[k[1]][1]     # braucht eine sichtbare Alternativfarbe
            sp = self.specs.get(k) if k[1] in (recolor.WHITE, recolor.GLOSS) else None
            out[k] = (name, lab, sp[0], sp[1]) if (sp and sp[0]) else (name, lab)      # 284
        return out

    # ------------------------------------------------------------------
    # Zuordnungen speichern / laden
    # ------------------------------------------------------------------
    def _portable(self, row, name):
        (space, vals), use = row
        e = {"use": use}
        if recolor.is_spot(space):
            e["kind"], e["spot"] = "spot", space[1]
        else:
            n = recolor.ncomp(space)
            if isinstance(space, tuple):
                e["kind"], e["profile"] = "icc", self.icc_name(space)
            else:
                e["kind"] = "device"
            e["n"], e["values"] = n, [round(float(v), 4) for v in vals]
        if name == recolor.HIDE:
            e["hide"] = True
        else:
            e["target"] = name
            sp = self.specs.get(row)
            if sp and sp[0]:                    # 284: Methode mit speichern
                e["finish"] = {"spec": list(sp[0]), "spread": float(sp[1] or 0.0)}
            lab = self._lab_for(name)
            if lab:
                e["target_lab"] = [round(float(v), 3) for v in lab]
        return e

    def _entry_text(self, e):
        use = USE_TEXT.get(e.get("use", "a"), "")
        if e.get("kind") == "spot":
            src = f"Spotfarbe „{e.get('spot', '')}“"
        else:
            vals = tuple(e.get("values") or ())
            n = int(e.get("n", len(vals)) or 0)
            space = {1: "G", 3: "RGB", 4: "CMYK"}.get(n)
            src = (recolor.values_label((space, vals)) if space and len(vals) == n else "?") + \
                f" · {_space_text(e.get('kind'), n, e.get('profile', ''))}"
        tgt = "nicht drucken" if e.get("hide") else e.get("target", "?")
        return f"{src} ({use}) → {tgt}"

    def _save(self):
        if not self.rules:
            return
        try:
            os.makedirs(self.save_dir, exist_ok=True)
        except OSError:
            pass
        base = os.path.splitext(os.path.basename(self.doc_name))[0] if self.doc_name else "Zuordnungen"
        start = os.path.join(self.save_dir, base + FILE_EXT)
        p, _ = QFileDialog.getSaveFileName(self, "Zuordnungen speichern", start,
                                           f"PrimeView-Farbzuordnungen (*{FILE_EXT})")
        if not p:
            return
        if not p.lower().endswith(FILE_EXT):
            p += FILE_EXT
        data = {"format": FILE_FORMAT, "version": 1,
                "created": datetime.datetime.now().isoformat(timespec="seconds"),
                "source": os.path.basename(self.doc_name) if self.doc_name else "",
                "alt": self.alt_mode(),
                "rules": [self._portable(row, name) for row, name in self.rules.items()]}
        try:
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, p)
        except OSError as e:
            QMessageBox.warning(self, "Farben ersetzen", f"Speichern fehlgeschlagen:\n{e}")
            return
        self.applied_lbl.setText(f"Zuordnungen gespeichert: {os.path.basename(p)}")

    def _fill_load_menu(self):
        m = self.load_menu
        m.clear()
        files = []
        try:
            for fn in os.listdir(self.save_dir):
                if fn.lower().endswith(FILE_EXT):
                    fp = os.path.join(self.save_dir, fn)
                    files.append((os.path.getmtime(fp), fp))
        except OSError:
            pass
        files.sort(reverse=True)
        for _t, fp in files[:25]:
            a = m.addAction(os.path.splitext(os.path.basename(fp))[0])
            a.setToolTip(fp)
            a.triggered.connect(lambda _c=False, fp=fp: self.load_file(fp))
        if not files:
            a = m.addAction("(keine gespeicherten Zuordnungen im Ordner)")
            a.setEnabled(False)
        m.addSeparator()
        m.addAction("Datei wählen …", self._load_pick)

    def _load_pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Zuordnungen laden", self.save_dir,
                                           f"PrimeView-Farbzuordnungen (*{FILE_EXT});;Alle Dateien (*)")
        if p:
            self.load_file(p)

    def _compat(self, entry_use, row):
        k, use = row
        if use in recolor.SHAPE_USES or entry_use in recolor.SHAPE_USES:
            return use == entry_use
        if entry_use == "a" or use == entry_use:
            return True
        if use == "a":
            u = self.colors[k]
            return (u.stroke == 0) if entry_use == "f" else (u.fill + u.other == 0)
        return False

    def match_entry(self, e, tol):
        """Beste passende Farbe für einen Eintrag: (Dokument-Schlüssel, Hinweis oder None) oder None."""
        keys = list(self.colors)
        kind = e.get("kind")
        if kind == "spot":
            name = e.get("spot", "")
            for k in keys:
                if recolor.is_spot_key(k) and k[0][1] == name:
                    return k, None
            for k in keys:
                if recolor.is_spot_key(k) and spotlib.norm(k[0][1]) == spotlib.norm(name):
                    return k, f"gespeichert „{name}“, in der Datei „{k[0][1]}“"
            return None
        try:
            vals = [float(v) for v in e.get("values") or ()]
            n = int(e.get("n", len(vals)))
        except (TypeError, ValueError):
            return None
        if not vals or len(vals) != n:
            return None
        prof = e.get("profile", "") or ""
        best = None
        for k in keys:
            space, kv = k
            if recolor.is_spot(space) or recolor.ncomp(space) != n:
                continue
            d = max(abs(a - b) for a, b in zip(vals, kv)) * 100.0
            if d > tol + 1e-6 and d >= 0.005:
                continue
            is_icc = isinstance(space, tuple)
            kprof = self.icc_name(space) if is_icc else ""
            if kind == "icc" and is_icc:
                same_space = bool(prof) and prof == kprof
            else:
                same_space = (kind == "device") and not is_icc
            score = (0 if same_space else 1, d)
            if best is None or score < best[0]:
                best = (score, k, is_icc, kprof)
        if best is None:
            return None
        (diff_space, d), k, is_icc, kprof = best
        if not diff_space and d < 0.005:
            return k, None
        saved = f"{recolor.values_label(({1: 'G', 3: 'RGB', 4: 'CMYK'}[n], tuple(vals)))} · " \
                f"{_space_text(kind, n, prof)}"
        here = f"{recolor.values_label(k)} · {_space_text('icc' if is_icc else 'device', n, kprof)}"
        return k, f"ungefährer Treffer – gespeichert {saved}, in der Datei {here}"

    def load_file(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or data.get("format") not in FILE_FORMATS:
                raise ValueError("keine PrimeView-Farbzuordnung")
            entries = list(data.get("rules") or [])
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Farben ersetzen", f"Die Datei konnte nicht geladen werden:\n{e}")
            return
        tol = self.tolerance()
        got = {}                            # Zeile -> (Rang, Name, Hinweis)
        added_rows = False
        missing, approx_n, found = [], 0, 0
        for e in entries:
            if not isinstance(e, dict):
                continue
            hit = self.match_entry(e, tol)
            eu = e.get("use")
            if hit and eu in recolor.SHAPE_USES and (hit[0], eu) not in self.rows \
                    and (self.colors[hit[0]].fill or self.colors[hit[0]].stroke):
                at = max(i for i, rw in enumerate(self.rows) if rw[0] == hit[0]) + 1
                self.rows.insert(at, (hit[0], eu))
                added_rows = True
            rows = [r for r in self.rows if hit and r[0] == hit[0] and self._compat(e.get("use", "a"), r)]
            if not rows:
                missing.append(self._entry_text(e))
                continue
            found += 1
            k, note = hit
            if note:
                approx_n += 1
            name = recolor.HIDE if e.get("hide") else str(e.get("target", "")).strip()
            if not name:
                continue
            if name != recolor.HIDE and e.get("target_lab"):
                try:
                    self.extra_lab.setdefault(spotlib.norm(name), tuple(float(v) for v in e["target_lab"]))
                except (TypeError, ValueError):
                    pass
            rank = (1 if note else 0, 0 if e.get("use", "a") != "a" else 1)
            fe = None
            try:
                if isinstance(e.get("finish"), dict) and e["finish"].get("spec"):
                    fe = (tuple(e["finish"]["spec"]), float(e["finish"].get("spread", 0.0) or 0.0))
            except Exception:
                fe = None
            for r in rows:
                if r not in got or rank < got[r][0]:
                    got[r] = (rank, name, note, fe)
        for r, (_rank, name, note, fe) in got.items():
            if r[1] in (recolor.WHITE, recolor.GLOSS):
                if fe:
                    self.specs[r] = fe
                else:
                    self.specs.pop(r, None)
            self.rules[r] = name
            if note:
                self.approx[r] = note
            else:
                self.approx.pop(r, None)
        if data.get("alt") in ("lab", "orig"):
            self.cb_alt.setCurrentIndex(max(0, self.cb_alt.findData(data["alt"])))
        if added_rows:
            self._fill_table()
        for i in range(len(self.keys)):
            self._set_target(i)
        self._update_buttons()
        notlib = sorted({n for n in self.rules.values()
                         if n != recolor.HIDE and spotlib.norm(n) not in self.lib_lab})
        msg = [f"„{os.path.splitext(os.path.basename(path))[0]}“: {found} von {len(entries)} "
               f"Zuordnungen gefunden" + (f", davon {approx_n} ungefähr (≈ in der Tabelle)" if approx_n
                                         else "") + "."]
        if missing:
            msg.append("\nNicht in dieser Datei:\n" + "\n".join("  – " + t for t in missing[:15]) +
                       (f"\n  … und {len(missing) - 15} weitere" if len(missing) > 15 else ""))
        if notlib:
            msg.append("\nNicht in den aktiven Bibliotheken: " + ", ".join(notlib[:10]) +
                       (" …" if len(notlib) > 10 else "") + " – Alternativfarbe aus der gespeicherten "
                       "Zuordnung, falls vorhanden.")
        msg.append("\nWirksam erst mit „Übernehmen“.")
        self.applied_lbl.setText(f"Geladen: {found} von {len(entries)} Zuordnungen – noch nicht übernommen")
        QMessageBox.information(self, "Zuordnungen laden", "\n".join(msg))


# ---------------------------------------------------------------------------
# ---- Standardpaletten für „Farbe zuordnen“ (seit 1.14.0, Punkt 180) -------------------------------------------------
def _cmyk_palette():
    bases = [(100, 0, 0, 0), (0, 100, 0, 0), (0, 0, 100, 0), (0, 100, 100, 0), (100, 0, 100, 0), (100, 100, 0, 0),
             (0, 60, 100, 0), (0, 20, 100, 0), (60, 0, 100, 0), (100, 0, 40, 0), (100, 60, 0, 0), (60, 100, 0, 0),
             (0, 100, 40, 0), (0, 60, 100, 40), (100, 60, 0, 40), (40, 100, 0, 40)]
    rows = [[tuple(round(v * f) for v in b[:3]) + (b[3],) for b in bases] for f in (1.0, 0.6, 0.3)]
    rows.append([(0, 0, 0, k) for k in range(0, 101, 10)] + [(60, 40, 40, 100)])
    return rows


def _rgb_palette():
    bases = [(255, 0, 0), (255, 128, 0), (255, 255, 0), (128, 255, 0), (0, 255, 0), (0, 255, 128), (0, 255, 255),
             (0, 128, 255), (0, 0, 255), (128, 0, 255), (255, 0, 255), (255, 0, 128)]
    rows = [bases,
            [tuple(round(v + (255 - v) * 0.5) for v in b) for b in bases],
            [tuple(round(v * 0.55) for v in b) for b in bases],
            [(g, g, g) for g in range(255, -1, -255 // 10)][:11] + [(0, 0, 0)]]
    return rows


PALETTES = {"cmyk": _cmyk_palette(), "rgb": _rgb_palette(), "gray": [[(k,) for k in range(0, 101, 10)]]}


def _swatch_rgb(mode, vals):
    from . import colors
    if mode == "cmyk":
        return colors.cmyk_to_rgb(*[v / 100.0 for v in vals])
    if mode == "rgb":
        return tuple(int(v) for v in vals)
    g = round(255 * (1 - vals[0] / 100.0))
    return (g, g, g)


def _swatch_tip(mode, vals):
    if mode == "cmyk":
        return "CMYK " + "/".join(f"{v:g}" for v in vals)
    if mode == "rgb":
        return "RGB " + "/".join(f"{v:g}" for v in vals)
    return f"Grau {vals[0]:g} % Schwarz"


class _Swatch(QPushButton):
    picked = Signal(str, tuple, bool)            # Farbart, Werte (wie in den Feldern), Doppelklick

    def __init__(self, mode, vals, parent=None):
        super().__init__(parent)
        self.mode_, self.vals = mode, tuple(vals)
        self.setFixedSize(20, 20)
        r, g, b = _swatch_rgb(mode, vals)
        self.setStyleSheet(f"QPushButton {{ background: rgb({r},{g},{b}); border: 1px solid #888; border-radius: 0; "
                           f"padding: 0; min-width: 0; }} QPushButton:hover {{ border: 2px solid #2f81f7; }}")
        self.setToolTip(_swatch_tip(mode, vals) + " – Doppelklick übernimmt sofort")
        self.clicked.connect(lambda: self.picked.emit(self.mode_, self.vals, False))

    def mouseDoubleClickEvent(self, e):
        self.picked.emit(self.mode_, self.vals, True)


class SpotPickDialog(QDialog):
    """„Spotfarbe zuordnen“ für markierte Objekte: Bibliotheksfarbe wählen, Fläche / Kontur / beides."""

    MODES = (("spot", "Spotfarbe"), ("cmyk", "CMYK"), ("rgb", "RGB"), ("gray", "Graustufen"))

    def __init__(self, n_objs, kinds, parent=None, manage_libs=None, last_target="both", last_name="", n_both=0,
                 modes=False, init=None, last_mode="spot", recent=None, info=None, no_fill=False, picker=None):
        super().__init__(parent)
        self.no_fill = False              # 215: Farbfeld X = Fläche entfernen (nur mit no_fill=True angeboten)
        self.picker = picker              # 276: Pipette – Bildschirmpunkt -> Farbe des Objekts dort (dict) oder None
        self._picking = False
        self.setWindowTitle("Farbe zuordnen" if modes else "Spotfarbe zuordnen")
        self.resize(520, 620)
        self.manage_libs = manage_libs
        self.modes = modes
        lay = QVBoxLayout(self)
        info = QLabel(info) if info else QLabel(f"Die {n_objs} markierten Objekte bekommen die gewählte Farbe – eine Spotfarbe aus der Bibliothek "
                      "(Name wie in der Bibliothek, Alternativfarbe = Lab-Wert, vorhandene Spotfarben behalten ihren "
                      "Tonwert) oder CMYK-, RGB- bzw. Graustufenwerte. Andere Objekte gleicher Farbe bleiben unverändert. "
                      "Auf der Seite wird Text dabei in Kurven umgewandelt. Rückgängig mit Strg+Z." if modes else
                      f"Die {n_objs} markierten Objekte bekommen die gewählte Spotfarbe aus der Bibliothek "
                      "(Name wie in der Bibliothek, Alternativfarbe = Lab-Wert der Bibliothek). Andere Objekte gleicher "
                      "Farbe bleiben unverändert. Vorhandene Spotfarben behalten ihren Tonwert. Auf der Seite wird "
                      "Text dabei in Kurven umgewandelt. Rückgängig mit Strg+Z.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.mode_box = QComboBox()
        for key, txt in self.MODES:
            self.mode_box.addItem(txt, key)
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel("Farbe:"))
        mrow.addWidget(self.mode_box)
        mrow.addStretch(1)
        if no_fill:
            bx = QPushButton("⊠  Keine Fläche")
            bx.setToolTip("Fläche entfernen (Farbfeld X): Objekte mit Fläche und Kontur behalten nur die Kontur; reine "
                          "Flächen bleiben unverändert (sie wären sonst unsichtbar – zum Entfernen Entf, als unsichtbarer "
                          "Behälter: Behälter › Beim Hineinlegen › „Behälterform entfernen“)")
            bx.clicked.connect(self._pick_no_fill)
            mrow.addWidget(bx)
        self.pick_lbl = QLabel("")
        self.pick_lbl.setObjectName("muted")
        self.pick_lbl.setWordWrap(True)
        if picker is not None:                     # 276: Farbe eines Objekts der Seite aufnehmen
            bp = QPushButton("⌖ Pipette")
            bp.setAutoDefault(False)
            bp.setToolTip("Farbe von der Seite aufnehmen: Pipette anklicken, dann auf ein Objekt der Seite klicken – "
                          "seine Farbe (Spotfarbe, CMYK, RGB oder Grau, Fläche vor Kontur) wird eingestellt. "
                          "Esc oder Rechtsklick bricht ab.")
            bp.clicked.connect(self._start_pick)
            mrow.insertWidget(mrow.count() - 1 if no_fill else mrow.count(), bp)
        mw = QWidget()
        mw.setLayout(mrow)
        mrow.setContentsMargins(0, 0, 0, 0)
        mw.setVisible(modes or picker is not None)
        if not modes:
            self.mode_box.hide()
            mrow.itemAt(0).widget().hide()
        lay.addWidget(mw)
        lay.addWidget(self.pick_lbl)
        self.spot_box = QWidget()
        outer = lay
        lay = QVBoxLayout(self.spot_box)
        lay.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.spot_box, 1)
        hrow = QHBoxLayout()
        self.head = QLabel("")
        hrow.addWidget(self.head, 1)
        self.b_libs = QPushButton("Bibliotheken …")
        self.b_libs.setAutoDefault(False)
        self.b_libs.setVisible(manage_libs is not None)
        self.b_libs.clicked.connect(self._libs)
        hrow.addWidget(self.b_libs)
        lay.addLayout(hrow)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Suchen, z. B. 185 C oder Cool Gray")
        self.search.setClearButtonEnabled(True)
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setUniformItemSizes(True)
        lay.addWidget(self.list, 1)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color: #d29922;")
        lay.addWidget(self.warn)
        lay = outer
        self.dev_box = QWidget()
        dl = QVBoxLayout(self.dev_box)
        dl.setContentsMargins(0, 6, 0, 0)
        self.dev_rows = {}
        self.dev_sp = {}
        init = init or {}
        self._init_modes = set(init)
        for key, labels, rng, suf in (("cmyk", "CMYK", 100.0, " %"), ("rgb", "RGB", 255.0, ""),
                                      ("gray", ("Schwarz",), 100.0, " %")):
            rw = QWidget()
            rl = QHBoxLayout(rw)
            rl.setContentsMargins(0, 0, 0, 0)
            sps = []
            vals = init.get(key)
            for n_, lab_ in enumerate(labels):
                rl.addWidget(QLabel(lab_))
                sp = QDoubleSpinBox()
                sp.setRange(0.0, rng)
                sp.setDecimals(1 if rng == 100.0 else 0)
                sp.setSuffix(suf)
                if vals is not None and n_ < len(vals):
                    v = float(vals[n_])
                    sp.setValue((1.0 - v) * 100.0 if key == "gray" else v * rng)
                elif key == "cmyk" and n_ == 3:
                    sp.setValue(100.0)
                elif key == "gray":
                    sp.setValue(100.0)
                sp.valueChanged.connect(lambda _v: self._dev_update())
                rl.addWidget(sp)
                sps.append(sp)
            rl.addStretch(1)
            self.dev_rows[key] = rw
            self.dev_sp[key] = sps
            dl.addWidget(rw)
        srow = QHBoxLayout()
        self.dev_swatch = QLabel()
        self.dev_swatch.setFixedSize(64, 40)
        srow.addWidget(self.dev_swatch)
        self.dev_hint = QLabel("")
        self.dev_hint.setWordWrap(True)
        self.dev_hint.setObjectName("muted")
        srow.addWidget(self.dev_hint, 1)
        dl.addLayout(srow)
        self.pal_boxes = {}
        for key in ("cmyk", "rgb", "gray"):                 # Standardpalette je Farbart (180)
            pw = QWidget()
            pl = QVBoxLayout(pw)
            pl.setContentsMargins(0, 6, 0, 0)
            pl.setSpacing(2)
            for row_vals in PALETTES[key]:
                hr = QHBoxLayout()
                hr.setSpacing(2)
                for vals in row_vals:
                    sw = _Swatch(key, vals)
                    sw.picked.connect(self._pal_pick)
                    hr.addWidget(sw)
                hr.addStretch(1)
                pl.addLayout(hr)
            self.pal_boxes[key] = pw
            dl.addWidget(pw)
        self.recent_lb = QLabel("Zuletzt verwendet")
        self.recent_lb.setObjectName("muted")
        dl.addWidget(self.recent_lb)
        self.recent_row = QHBoxLayout()
        self.recent_row.setSpacing(2)
        self.recent = []
        for item in (recent or [])[:16]:
            try:
                rm, rv = item[0], tuple(float(x) for x in item[1])
            except Exception:
                continue
            if rm not in PALETTES:
                continue
            sw = _Swatch(rm, rv)
            sw.picked.connect(self._pal_pick)
            self.recent_row.addWidget(sw)
            self.recent.append((rm, rv))
        self.recent_row.addStretch(1)
        dl.addLayout(self.recent_row)
        self.recent_lb.setVisible(bool(self.recent))
        dl.addStretch(1)
        lay.addWidget(self.dev_box, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Anwenden auf:"))
        self.cb_target = QComboBox()
        for txt, key in (("Fläche", "fill"), ("Kontur", "stroke"), ("Fläche und Kontur", "both")):
            self.cb_target.addItem(txt, key)
        self.cb_target.setCurrentIndex(max(0, self.cb_target.findData(last_target)))
        self.cb_target.setToolTip("Fläche: nur gefüllte Objekte bzw. deren Füllung · Kontur: nur Linien bzw. die Kontur "
                                  "von Objekten mit Fläche und Kontur · Fläche und Kontur: beides")
        row.addWidget(self.cb_target)
        self.n_both = n_both
        if n_both:
            lb = QLabel(f"gilt für {n_both} Objekt(e) mit Fläche und Kontur – reine Flächen bzw. Konturen werden "
                        "immer auf ihrer Fläche bzw. Kontur umgefärbt")
            lb.setObjectName("muted")
            lb.setWordWrap(True)
            row.addWidget(lb, 1)
        else:
            row.addStretch(1)
        self.target_row = QWidget()
        self.target_row.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.target_row.setVisible(bool(n_both))      # nur nötig, wenn Objekte Fläche UND Kontur haben
        lay.addWidget(self.target_row)
        kt = ", ".join(f"{n} {t}" for t, n in kinds.items() if n)
        if kt:
            lk = QLabel("Auswahl: " + kt)
            lk.setObjectName("muted")
            lay.addWidget(lk)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_ok = bb.button(QDialogButtonBox.Ok)
        self.b_ok.setText("Zuordnen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.search.textChanged.connect(self._filter)
        self.list.itemSelectionChanged.connect(self._update)
        self.list.itemDoubleClicked.connect(lambda _it: self.accept())
        self._last = last_name
        self._fill()
        self.search.setFocus()
        self.mode_box.currentIndexChanged.connect(lambda _i: self._mode_changed())
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(last_mode if modes else "spot")))
        self._mode_changed()

    # ---- 276: Pipette ------------------------------------------------------------------------------------------
    def _start_pick(self):
        if self.picker is None or self._picking:
            return
        self._picking = True
        self.pick_lbl.setText("Auf ein Objekt der Seite klicken … (Esc bricht ab)")
        self.setWindowOpacity(0.35)
        self.grabMouse(Qt.CrossCursor)
        self.grabKeyboard()

    def _end_pick(self):
        if not self._picking:
            return
        self._picking = False
        self.releaseMouse()
        self.releaseKeyboard()
        self.setWindowOpacity(1.0)

    def mousePressEvent(self, e):
        if not self._picking:
            return super().mousePressEvent(e)
        pos = e.globalPosition().toPoint()
        right = e.button() != Qt.LeftButton
        self._end_pick()
        if right:
            self.pick_lbl.setText("")
            return
        try:
            res = self.picker(pos)
        except Exception:
            res = None
        self.apply_pick(res)

    def keyPressEvent(self, e):
        if self._picking:
            if e.key() == Qt.Key_Escape:
                self._end_pick()
                self.pick_lbl.setText("")
            return
        super().keyPressEvent(e)

    def reject(self):
        if self._picking:
            self._end_pick()
            self.pick_lbl.setText("")
            return
        super().reject()

    def apply_pick(self, res):
        """Aufgenommene Farbe einstellen. res: {"mode": spot|cmyk|rgb|gray, "vals": 0–1, "name": Spotname,
        "txt": Beschreibung} oder None."""
        if not res:
            self.pick_lbl.setText("Kein Objekt mit Farbe getroffen (Bild, Verlauf oder leere Stelle?)")
            return
        m = res.get("mode")
        txt = res.get("txt", "")
        if m == "spot":
            name = res.get("name", "")
            if self.modes and self.mode() != "spot":
                self.mode_box.setCurrentIndex(max(0, self.mode_box.findData("spot")))
            k = spotlib.norm(name)
            hit = None
            for i in range(self.list.count()):
                d = self.list.item(i).data(Qt.UserRole)
                if d and spotlib.norm(d[0]) == k:
                    hit = self.list.item(i)
                    break
            if hit is not None:
                self.search.clear()
                self.list.setCurrentItem(hit)
                self.list.scrollToItem(hit)
                self.pick_lbl.setText(f"Aufgenommen: {txt} – in der Bibliothek gefunden")
            else:
                self.pick_lbl.setText(f"Aufgenommen: {txt} – nicht in den aktiven Bibliotheken")
            return
        if m in ("cmyk", "rgb", "gray"):
            if not self.modes:
                self.pick_lbl.setText(f"Aufgenommen: {txt} – keine Spotfarbe")
                return
            v = list(res.get("vals") or ())
            if m == "cmyk":
                fv = [round(x * 100.0, 1) for x in v[:4]]
            elif m == "rgb":
                fv = [round(x * 255.0) for x in v[:3]]
            else:
                fv = [round((1.0 - v[0]) * 100.0, 1)]
            self._pal_pick(m, fv, False)
            self.pick_lbl.setText(f"Aufgenommen: {txt}")
            return
        self.pick_lbl.setText(f"Aufgenommen: {txt} – Farbart nicht übernehmbar")

    def _fill(self):
        self.lib, self.dups = library_colors()
        self.list.clear()
        sel = None
        for name, lab, title in self.lib:
            k = spotlib.norm(name)
            dup = k in self.dups
            it = QListWidgetItem(_icon(Swatches.lab_rgb(lab)), f"{'⚠ ' if dup else ''}{name}    ·  {title}")
            it.setData(Qt.UserRole, (name, tuple(lab), title))
            tip = f"<b>{name}</b><br>Bibliothek: {title}<br>Lab {_lab_text(lab)}"
            if dup:
                tip += ("<br><span style='color:#d29922'>⚠ Der Name steht in mehreren aktiven Bibliotheken mit "
                        "verschiedenen Werten:</span><br>" + "<br>".join(
                            f"{'→ ' if i == 0 else '   '}{t}: Lab {_lab_text(l)}" for i, (t, l) in enumerate(self.dups[k])))
            it.setToolTip(tip)
            self.list.addItem(it)
            if self._last and k == spotlib.norm(self._last):
                sel = it
        nl = len(spots.libs())
        self.head.setText(f"<b>Spotfarben</b> – {len(self.lib)} Farben aus {nl} Bibliothek(en)" +
                          (f" · ⚠ {len(self.dups)} doppelt" if self.dups else ""))
        if not self.lib:
            self.head.setText("<b>Keine Farbbibliothek aktiv</b> – „Bibliotheken …“")
        self._filter(self.search.text())
        if sel is not None:
            self.list.setCurrentItem(sel)
            self.list.scrollToItem(sel)
        self._update()

    def _filter(self, text):
        words = spotlib.norm(text).split()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(words) and not all(w in spotlib.norm(it.text()) for w in words))

    def _libs(self):
        if self.manage_libs and self.manage_libs(self):
            self._fill()

    def _pick_no_fill(self):
        self.no_fill = True
        self.accept()

    def mode(self):
        return self.mode_box.currentData() if self.modes else "spot"

    def _mode_changed(self):
        m = self.mode()
        prev = getattr(self, "_prev_mode", None)
        seen = self.__dict__.setdefault("_dev_seen", set(self._init_modes))
        if m != "spot" and m not in seen and prev not in (None, "spot"):
            self._carry(prev, m)                    # Farbe der vorigen Eingabe übernehmen (einfache Umrechnung)
        if m != "spot":
            seen.add(m)
        self._prev_mode = m
        self.spot_box.setVisible(m == "spot")
        self.dev_box.setVisible(m != "spot")
        for k, w in self.dev_rows.items():
            w.setVisible(k == m)
        for k, w in getattr(self, "pal_boxes", {}).items():
            w.setVisible(k == m)
        self._update()
        self._dev_update()

    def _pal_pick(self, mode, vals, accept):
        """Farbfeld der Palette bzw. „zuletzt verwendet“: Werte in die Felder, Doppelklick übernimmt mit OK."""
        if self.mode() != mode:
            self._dev_seen = set(getattr(self, "_dev_seen", set())) | {mode}   # nicht umrechnen
            self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(mode)))
        for sp, v in zip(self.dev_sp[mode], vals):
            sp.setValue(v)
        if accept:
            self.accept()

    def recent_entry(self):
        """[Farbart, Feldwerte] der gewählten Farbe für „zuletzt verwendet“ bzw. None (Spotfarbe)."""
        m = self.mode()
        if m == "spot":
            return None
        return [m, [round(sp.value(), 1) for sp in self.dev_sp[m]]]

    def _carry(self, src, dst):
        d = self.device_for(src)
        if d is None:
            return
        _m, v = d
        from . import colors
        if src == "cmyk":
            rgb = [x / 255.0 for x in colors.cmyk_to_rgb(*v)]
        elif src == "rgb":
            rgb = list(v)
        else:
            rgb = [v[0]] * 3
        if dst == "rgb":
            vals = [round(x * 255) for x in rgb]
        elif dst == "gray":
            vals = [round((1 - (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2])) * 100, 1)]
        else:
            vals = [round(x * 100, 1) for x in colors.rgb_to_cmyk(*rgb)]
        for sp, x in zip(self.dev_sp[dst], vals):
            sp.setValue(x)

    def device_for(self, m):
        if m not in getattr(self, "dev_sp", {}):
            return None
        v = [sp.value() for sp in self.dev_sp[m]]
        if m == "cmyk":
            return ("cmyk", tuple(round(x / 100.0, 4) for x in v))
        if m == "rgb":
            return ("rgb", tuple(round(x / 255.0, 4) for x in v))
        return ("gray", (round(1.0 - v[0] / 100.0, 4),))

    def device(self):
        """("cmyk" | "rgb" | "gray", Werte 0–1) bzw. None bei Spotfarbe."""
        m = self.mode()
        if m == "spot":
            return None
        v = [sp.value() for sp in self.dev_sp[m]]
        if m == "cmyk":
            return ("cmyk", tuple(round(x / 100.0, 4) for x in v))
        if m == "rgb":
            return ("rgb", tuple(round(x / 255.0, 4) for x in v))
        return ("gray", (round(1.0 - v[0] / 100.0, 4),))

    def device_text(self):
        d = self.device()
        if d is None:
            return ""
        m, v = d
        if m == "cmyk":
            return "CMYK " + "/".join(f"{x * 100:g}" for x in v)
        if m == "rgb":
            return "RGB " + "/".join(f"{round(x * 255):d}" for x in v)
        return f"Grau {(1 - v[0]) * 100:g} % Schwarz"

    def _dev_update(self):
        d = self.device()
        if d is None:
            return
        m, v = d
        from . import colors
        if m == "cmyk":
            rgb = colors.cmyk_to_rgb(*v)
        elif m == "rgb":
            rgb = tuple(int(round(x * 255)) for x in v)
        else:
            g = int(round(v[0] * 255))
            rgb = (g, g, g)
        self.dev_swatch.setStyleSheet(f"background: rgb{rgb}; border: 1px solid #888;")
        self.dev_hint.setText("RGB wird beim Druck vom RIP nach CMYK umgerechnet (mit dessen Farbprofil) – für "
                              "Druckdaten meist CMYK oder eine Spotfarbe wählen." if m == "rgb" else
                              (f"Vorschau über {colors.cmyk_desc()} (wie die Seitenanzeige)." if m == "cmyk" else
                               "Graustufen (DeviceGray): gedruckt nur mit Schwarz."))
        self.b_ok.setEnabled(True)

    def _update(self):
        if self.modes and self.mode() != "spot":
            self.warn.setText("")
            self.b_ok.setEnabled(True)
            return
        r = self.choice()
        self.b_ok.setEnabled(r is not None)
        if r and spotlib.norm(r[0]) in self.dups:
            self.warn.setText(f"⚠ „{r[0]}“ steht in mehreren aktiven Bibliotheken mit verschiedenen Werten – in die PDF "
                              "kommt nur der Name, der RIP nimmt vermutlich die zuerst gefundene Bibliothek.")
        else:
            self.warn.setText("")

    def choice(self):
        """(Name, Lab, Bibliothek) der gewählten Farbe oder None."""
        items = self.list.selectedItems()
        return items[0].data(Qt.UserRole) if items else None

    def target(self):
        """Ziel für Objekte mit Fläche und Kontur; „auto“, wenn keine solchen markiert sind."""
        return self.cb_target.currentData() if self.n_both else "auto"
