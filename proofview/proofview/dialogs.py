"""Einstellungsdialog."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QDoubleSpinBox,
                               QComboBox, QListWidget, QPushButton, QHBoxLayout,
                               QVBoxLayout, QWidget, QFileDialog, QLineEdit, QTabWidget,
                               QLabel, QCheckBox, QListWidgetItem, QAbstractItemView, QGridLayout)

from .render import INTENT_NAMES
from .profiles import find_monitor_profiles, find_output_profiles


def _spin(val, lo, hi, step, decimals, suffix):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setDecimals(decimals)
    s.setSuffix(suffix)
    s.setValue(val)
    return s


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Einstellungen")
        self.setMinimumWidth(640)
        self.s = settings
        tabs = QTabWidget()

        # --- Prüfung -------------------------------------------------------
        w = QWidget()
        f = QFormLayout(w)
        self.ppi_warn = _spin(settings.img_ppi_warn, 1, 2400, 10, 0, " ppi")
        self.ppi_err = _spin(settings.img_ppi_error, 1, 2400, 10, 0, " ppi")
        self.tac = _spin(settings.tac_limit, 100, 400, 5, 0, " %")
        self.hair = _spin(settings.hairline_mm, 0.0, 2.0, 0.01, 2, " mm")
        self.bleed = _spin(settings.bleed_min_mm, 0.0, 100.0, 0.5, 1, " mm")
        f.addRow("Bildauflösung – Warnung unter", self.ppi_warn)
        f.addRow("Bildauflösung – Fehler unter", self.ppi_err)
        f.addRow("Max. Gesamtfarbauftrag", self.tac)
        f.addRow("Haarlinie dünner als", self.hair)
        f.addRow("Mindest-Beschnitt", self.bleed)
        self.img_ppi = _spin(getattr(settings, "image_ppi", 120.0), 1, 2400, 10, 0, " ppi")
        self.img_ppi.setToolTip("Bilddateien (JPG, PNG, TIFF): Ausgabegröße beim Öffnen = Pixelmaß "
                                "bei dieser Auflösung. Je Bild änderbar über die Größe in der "
                                "Werkzeugleiste.")
        f.addRow("Bilder: Ausgabeauflösung", self.img_ppi)
        self.bop_k = _spin(settings.blackop_k, 50, 100, 1, 0, " %")
        self.bop_area = _spin(settings.blackop_min_cm2, 0.0, 10000.0, 0.5, 1, " cm²")
        self.bop_side = _spin(settings.blackop_min_mm, 0.0, 1000.0, 1, 1, " mm")
        f.addRow("Schwarz überdruckend – ab K", self.bop_k)
        f.addRow("… Fläche ab", self.bop_area)
        f.addRow("… Breite und Höhe ab", self.bop_side)
        hint = QLabel("Für Großformat sind oft 72–100 ppi im Endformat ausreichend – "
                      "abhängig vom Betrachtungsabstand.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        f.addRow(hint)
        tabs.addTab(w, "Prüfung")

        # --- Farbe ---------------------------------------------------------
        w = QWidget()
        f = QFormLayout(w)
        self.cmyk_in = QComboBox()
        self.cmyk_in.addItem("Automatisch", "")
        self.cmyk_in.setToolTip("Automatisch: Bei CMYK-Druckbedingungen bleiben die CMYK-Werte "
                                "erhalten. Bei Druckerprofilen (PMM, RGB, Mehrkanal) wird "
                                "DeviceCMYK wie im RIP aus dem Output Intent der Datei bzw. "
                                "ISO Coated v2/FOGRA39 umgerechnet.")
        for p in find_output_profiles(settings.profile_folders):
            self.cmyk_in.addItem(p.label, p.path)
        i = self.cmyk_in.findData(settings.cmyk_input_profile)
        self.cmyk_in.setCurrentIndex(max(i, 0))
        f.addRow("DeviceCMYK interpretieren als", self.cmyk_in)

        # Rendering Intents je Objektklasse – wie PrintFactory → Preferences → Color
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.addWidget(QLabel("Bild"), 0, 1)
        grid.addWidget(QLabel("Vektor / Text"), 0, 2)
        self.intent_cb = {}
        for row, (fam, keys) in enumerate((("RGB", ("intent_rgb_img", "intent_rgb_vec")),
                                           ("CMYK", ("intent_cmyk_img", "intent_cmyk_vec"))), 1):
            grid.addWidget(QLabel(fam), row, 0)
            for col, key in enumerate(keys, 1):
                cb = QComboBox()
                cb.addItems(INTENT_NAMES)
                cb.setCurrentIndex(int(getattr(settings, key, 1)))
                grid.addWidget(cb, row, col)
                self.intent_cb[key] = cb
        from .iccgen import GRAY_PROFILES
        grid.addWidget(QLabel("Grau-Profil"), 3, 0)
        self.gray_cb = {}
        for col, key in enumerate(("gray_img", "gray_vec"), 1):
            cb = QComboBox()
            cb.addItem("Ghostscript-Standard", "")
            for k, nm in GRAY_PROFILES.items():
                cb.addItem(nm, k)
            i = cb.findData(getattr(settings, key, "") or "")
            cb.setCurrentIndex(max(0, i))
            cb.setToolTip("Profil für Graustufen ohne eingebettetes Profil (DeviceGray), wie "
                          "Photoshop → Farbeinstellungen → Grau. Dot Gain: Tonwertzuwachs bei 50 %; "
                          "Gray Gamma: wie ein RGB-Graukanal.\nGhostscript-Standard: im CMYK-Modus "
                          "wird Grau als reines K gedruckt, im Druckermodus ≈ Gamma 2.2.\n"
                          "Graustufen mit eingebettetem Profil behalten ihr Profil. Der Intent ist der "
                          "von „CMYK Vektor“.")
            grid.addWidget(cb, 3, col)
            self.gray_cb[key] = cb
        tip = ("Rendering Intent je Objektart, wie in PrintFactory unter Preferences → Color.\n"
               "Absolut farbmetrisch = Proofing: der Papierton der Quelle (Referenzprofil, z. B. ISO "
               "Coated v2) wird simuliert, soweit er dunkler oder bunter ist als das Medium.\n"
               "Perzeptiv komprimiert große Farbräume (Adobe RGB, P3) über die Perceptual-Tabelle des "
               "Druckerprofils in den Druckerfarbraum.\n"
               "Grau, Lab und Spotfarben folgen „CMYK Vektor“. CMYK im CMYK-Modus nur wirksam, wenn "
               "„DeviceCMYK interpretieren als“ ein eigenes Profil hat (sonst bleiben die CMYK-Werte "
               "unverändert).\nDer Rendering Intent in der PDF selbst wird nicht ausgewertet.")
        box = QWidget()
        box.setLayout(grid)
        box.setToolTip(tip)
        f.addRow("Rendering Intents", box)
        self.intent_note = QLabel()
        self.intent_note.setWordWrap(True)
        self.intent_note.setObjectName("muted")
        self.intent_note.setText("Typisch Proofing: RGB Bild perzeptiv, RGB Vektor relativ, CMYK "
                                 "absolut. Typisch Produktion: CMYK relativ farbmetrisch.")
        f.addRow("", self.intent_note)
        self.bpc = QCheckBox("Tiefenkompensierung verwenden")
        self.bpc.setChecked(settings.black_point_comp)
        self.bpc.setToolTip("Wie in Acrobat/Photoshop: Schwarzpunkt beim Umrechnen anpassen.")
        f.addRow("", self.bpc)
        self.paper = QCheckBox("Papierweiß simulieren")
        self.paper.setChecked(settings.simulate_paper)
        self.paper.setToolTip("Absolut farbmetrisch: Papierton und Tiefe des Druckschwarz werden "
                              "simuliert. Aus = relativ farbmetrisch mit Tiefenkompensierung.")
        f.addRow("Softproof", self.paper)

        self.op_printer = QCheckBox("Überdrucken auch bei Druckerprofilen simulieren")
        self.op_printer.setChecked(settings.overprint_printer)
        self.op_printer.setToolTip("Bei Druckerprofilen (PMM, RGB, Mehrkanal) rechnet Ghostscript "
                                   "Überdrucken nur über CMYK. Eingeschaltet werden Spotfarben "
                                   "dabei auf den CMYK-Farbraum der Datei beschnitten und wirken "
                                   "stumpfer als im Druck.")
        f.addRow("", self.op_printer)

        self.monitor = QComboBox()
        self.monitor.addItem("Automatisch (Windows-Monitorprofil)", "")
        for p in find_monitor_profiles():
            self.monitor.addItem(p.description, p.path)
        if settings.monitor_profile and self.monitor.findData(settings.monitor_profile) < 0:
            self.monitor.addItem(os.path.basename(settings.monitor_profile), settings.monitor_profile)
        self.monitor.setCurrentIndex(max(self.monitor.findData(settings.monitor_profile), 0))
        mon_btn = QPushButton("Datei …")
        mon_btn.clicked.connect(self._pick_monitor)
        row = QHBoxLayout()
        row.addWidget(self.monitor, 1)
        row.addWidget(mon_btn)
        f.addRow("Monitorprofil", row)

        self.folders = QListWidget()
        for d in settings.profile_folders:
            self.folders.addItem(d)
        add = QPushButton("Ordner hinzufügen …")
        rem = QPushButton("Entfernen")
        add.clicked.connect(self._add_folder)
        rem.clicked.connect(lambda: [self.folders.takeItem(self.folders.row(i))
                                     for i in self.folders.selectedItems()])
        col = QVBoxLayout()
        col.addWidget(self.folders)
        r2 = QHBoxLayout()
        r2.addWidget(add)
        r2.addWidget(rem)
        r2.addStretch()
        col.addLayout(r2)
        f.addRow("Zusätzliche Profilordner", col)
        hint = QLabel("Hier den Ordner mit den PMM-Dateien bzw. ICC-Profilen aus PrintFactory "
                      "eintragen – die Druckerprofile werden direkt aus den PMMs gelesen. Systemprofile und der Ordner „profile“ neben ProofView "
                      "werden immer durchsucht.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        f.addRow(hint)

        tabs.addTab(w, "Farbe")

        # --- Spotfarben (PrintFactory-Bibliotheken) -------------------------
        w = QWidget()
        f = QFormLayout(w)
        self.spot_mode = QComboBox()
        self.spot_mode.addItem("Colorants-Eintrag (wie im RIP)", "colorants")
        self.spot_mode.addItem("Alternativfarbe des Objekts (wie Acrobat-Normalansicht)", "object")
        self.spot_mode.setCurrentIndex(max(self.spot_mode.findData(settings.spot_mode), 0))
        self.spot_mode.setToolTip("Gilt nur, wenn eine Spotfarbe in der PDF mehrfach mit "
                                  "unterschiedlichen Werten definiert ist (eigene Separation im "
                                  "Objekt und /Colorants-Eintrag eines DeviceN-Farbraums).\n"
                                  "Ein Bibliothekstreffer hat im Modus „Immer“ Vorrang.")
        f.addRow("Mehrfach definiert", self.spot_mode)

        from . import spotlib
        self.lib_dir = QLineEdit(settings.spotlib_dir)
        auto = spotlib.default_dir()
        self.lib_dir.setPlaceholderText(f"automatisch: {auto}" if auto else
                                        f"automatisch: {spotlib.PF_LIBRARY_DIR} (nicht gefunden)")
        lib_btn = QPushButton("…")
        lib_btn.clicked.connect(self._pick_libdir)
        lib_auto = QPushButton("Automatisch")
        lib_auto.clicked.connect(lambda: (self.lib_dir.setText(""), self._fill_libs()))
        self.lib_dir.editingFinished.connect(self._fill_libs)
        row = QHBoxLayout()
        row.addWidget(self.lib_dir, 1)
        row.addWidget(lib_btn)
        row.addWidget(lib_auto)
        f.addRow("Bibliotheksordner", row)
        self.libs = QListWidget()
        self.libs.setDragDropMode(QAbstractItemView.InternalMove)
        self.libs.setMinimumHeight(260)
        self.libs.setToolTip("Häkchen = verwenden. Reihenfolge per Ziehen: Kommt ein Name in "
                             "mehreren Bibliotheken vor, gilt die oberste.")
        f.addRow(self.libs)
        self.lib_mode = QComboBox()
        self.lib_mode.addItem("Immer bei Treffer (wie PrintFactory)", "always")
        self.lib_mode.addItem("Nur ohne Lab-Wert in der PDF", "nolab")
        self.lib_mode.setCurrentIndex(max(self.lib_mode.findData(settings.spotlib_mode), 0))
        f.addRow("Bibliothekswert verwenden", self.lib_mode)
        self.lib_similar = QCheckBox("Ähnliche Namen zuordnen (PANT 2955 C → PANTONE 2955 C)")
        self.lib_similar.setChecked(settings.spotlib_similar)
        self.lib_similar.setToolTip("Nur für die Anzeige – der Preflight warnt, weil ein RIP "
                                    "solche Namen meist nicht erkennt und die Alternativfarbe "
                                    "druckt.")
        f.addRow("", self.lib_similar)
        hint = QLabel("Spotfarben, deren Name in einer aktiven Bibliothek steht, werden mit "
                      "deren Lab-Wert angezeigt (Softproof, Auszüge, Messwerte) und im Preflight "
                      "mit der Alternativfarbe der PDF verglichen.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        f.addRow(hint)
        self._fill_libs()
        tabs.addTab(w, "Spotfarben")

        # --- System --------------------------------------------------------
        w = QWidget()
        f = QFormLayout(w)
        self.gs = QLineEdit(settings.ghostscript)
        self.gs.setPlaceholderText("automatisch suchen")
        gs_btn = QPushButton("…")
        gs_btn.clicked.connect(self._pick_gs)
        row = QHBoxLayout()
        row.addWidget(self.gs, 1)
        row.addWidget(gs_btn)
        f.addRow("Ghostscript (gswin64c.exe)", row)
        self.theme = QComboBox()
        for label, key in (("Automatisch (wie Windows)", "auto"), ("Hell", "light"),
                           ("Dunkel", "dark")):
            self.theme.addItem(label, key)
        self.theme.setCurrentIndex(max(self.theme.findData(settings.theme), 0))
        f.addRow("Erscheinungsbild", self.theme)
        self.mp = _spin(settings.max_megapixel, 4, 200, 4, 0, " MP")
        f.addRow("Max. Renderauflösung", self.mp)
        hint = QLabel("Begrenzt die Pixelzahl beim Hineinzoomen. Höhere Werte zeigen mehr "
                      "Details, brauchen aber mehr Arbeitsspeicher und Rechenzeit.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        f.addRow(hint)
        from .pflink import find_printfactory
        self.pf = {}
        for which, label, cur in (("layout", "PrintFactory Layout", settings.pf_layout_exe),
                                  ("editor", "PrintFactory Editor", settings.pf_editor_exe)):
            auto = find_printfactory(which, "")
            ed = QLineEdit(cur)
            ed.setPlaceholderText(f"automatisch: {auto}" if auto else "automatisch: nicht gefunden")
            b = QPushButton("…")
            b.clicked.connect(lambda _=False, e=ed, t=label: self._pick_exe(e, t))
            r = QHBoxLayout()
            r.addWidget(ed, 1)
            r.addWidget(b)
            f.addRow(label, r)
            self.pf[which] = ed
        tabs.addTab(w, "System")

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    def _pick_libdir(self):
        from . import spotlib
        start = self.lib_dir.text() or spotlib.default_dir() or ""
        d = QFileDialog.getExistingDirectory(self, "Ordner mit Spotfarben-Bibliotheken", start)
        if d:
            self.lib_dir.setText(os.path.normpath(d))
            self._fill_libs()

    def _fill_libs(self):
        """Bibliotheken des Ordners auflisten (gespeicherte Reihenfolge, Häkchen)."""
        from . import spotlib
        folder = self.lib_dir.text().strip() or spotlib.default_dir()
        if getattr(self, "_lib_folder", None) == folder and self.libs.count():
            return
        # aktuelle Auswahl im Dialog übernehmen, sonst die gespeicherte
        if self.libs.count():
            order = [self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())]
            off = {self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())
                   if self.libs.item(i).checkState() != Qt.Checked}
        else:
            order, off = list(self.s.spotlib_order or []), set(self.s.spotlib_off or [])
        self._lib_folder = folder
        self.libs.clear()
        try:
            libs = spotlib.scan(folder)
        except Exception:
            libs = []
        pos = {p: i for i, p in enumerate(order)}
        libs.sort(key=lambda l: (pos.get(l.path, 10_000), l.path.lower()))
        for lib in libs:
            rel = os.path.relpath(lib.path, folder) if folder else lib.path
            show_rel = os.path.splitext(rel)[0] != lib.title
            it = QListWidgetItem(f"{lib.title}  ·  {len(lib)} Farben"
                                 + ("  ·  Lab aus Spektren" if lib.spectral else "")
                                 + (f"  ·  {rel}" if show_rel else ""))
            it.setData(Qt.UserRole, lib.path)
            it.setToolTip(lib.path)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
            it.setFlags(it.flags() & ~Qt.ItemIsDropEnabled)
            it.setCheckState(Qt.Unchecked if lib.path in off else Qt.Checked)
            self.libs.addItem(it)
        if not libs:
            it = QListWidgetItem("Keine Bibliotheken (.cxf / .csv) gefunden" if folder else
                                 "Kein Bibliotheksordner")
            it.setFlags(Qt.NoItemFlags)
            self.libs.addItem(it)

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Profilordner wählen")
        if d:
            self.folders.addItem(os.path.normpath(d))

    def _pick_monitor(self):
        p, _ = QFileDialog.getOpenFileName(self, "Monitorprofil wählen", "",
                                           "ICC-Profile (*.icc *.icm)")
        if p:
            self.monitor.addItem(os.path.basename(p), p)
            self.monitor.setCurrentIndex(self.monitor.count() - 1)

    def _pick_gs(self):
        p, _ = QFileDialog.getOpenFileName(self, "Ghostscript wählen", "",
                                           "Programme (*.exe);;Alle Dateien (*)")
        if p:
            self.gs.setText(os.path.normpath(p))

    def _pick_exe(self, edit, title):
        start = os.path.dirname(edit.text()) if edit.text() else r"C:\Program Files\PrintFactory"
        p, _ = QFileDialog.getOpenFileName(self, f"{title} – Programm wählen", start,
                                           "Programme (*.exe)")
        if p:
            edit.setText(p)

    def apply(self):
        s = self.s
        s.pf_layout_exe = self.pf["layout"].text().strip()
        s.pf_editor_exe = self.pf["editor"].text().strip()
        s.img_ppi_warn = self.ppi_warn.value()
        s.img_ppi_error = self.ppi_err.value()
        s.image_ppi = self.img_ppi.value()
        s.tac_limit = self.tac.value()
        s.hairline_mm = self.hair.value()
        s.bleed_min_mm = self.bleed.value()
        s.blackop_k = self.bop_k.value()
        s.blackop_min_cm2 = self.bop_area.value()
        s.blackop_min_mm = self.bop_side.value()
        s.cmyk_input_profile = self.cmyk_in.currentData() or ""
        for key, cb in self.intent_cb.items():
            setattr(s, key, cb.currentIndex())
        for key, cb in self.gray_cb.items():
            setattr(s, key, cb.currentData() or "")
        s.black_point_comp = self.bpc.isChecked()
        s.simulate_paper = self.paper.isChecked()
        s.monitor_profile = self.monitor.currentData() or ""
        s.spot_mode = self.spot_mode.currentData() or "colorants"
        s.overprint_printer = self.op_printer.isChecked()
        s.spotlib_dir = self.lib_dir.text().strip()
        paths = [self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())]
        if any(paths):
            s.spotlib_order = [p for p in paths if p]
            s.spotlib_off = [self.libs.item(i).data(Qt.UserRole) for i in range(self.libs.count())
                             if self.libs.item(i).data(Qt.UserRole)
                             and self.libs.item(i).checkState() != Qt.Checked]
        s.spotlib_mode = self.lib_mode.currentData() or "always"
        s.spotlib_similar = self.lib_similar.isChecked()
        s.profile_folders = [self.folders.item(i).text() for i in range(self.folders.count())]
        s.ghostscript = self.gs.text().strip()
        s.max_megapixel = self.mp.value()
        s.theme = self.theme.currentData() or "auto"
        s.save()


def parse_pages(text, n):
    """„1-3, 5“ -> [0, 1, 2, 4] (0-basiert, aufsteigend, ohne Doppelte).
    Gibt None zurück, wenn die Eingabe ungültig ist."""
    import re
    out = set()
    parts = [p for p in re.split(r"[,;\s]+", text.strip()) if p]
    if not parts:
        return None
    for p in parts:
        m = re.fullmatch(r"(\d+)?\s*[-–]\s*(\d+)?|(\d+)", p)
        if not m:
            return None
        if m.group(3):
            a = b = int(m.group(3))
        else:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else n
        if a > b:
            a, b = b, a
        if a < 1 or b > n:
            return None
        out.update(range(a - 1, b))
    return sorted(out)


class EditorPagesDialog(QDialog):
    """Seitenauswahl vor der Übergabe an PrintFactory Editor."""

    def __init__(self, n, current, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QRadioButton, QButtonGroup
        self.setWindowTitle("In PrintFactory Editor öffnen")
        self.n = n
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Welche Seiten sollen im Editor geöffnet werden?"))
        self.r_cur = QRadioButton(f"Aktuelle Seite ({current})")
        self.r_all = QRadioButton(f"Alle Seiten ({n}) – Originaldatei")
        self.r_rng = QRadioButton("Seiten:")
        self.rng = QLineEdit()
        self.rng.setPlaceholderText(f"z. B. 1-3, 5  (1–{n})")
        self.rng.textEdited.connect(lambda _t: self.r_rng.setChecked(True))
        self._cur = current
        grp = QButtonGroup(self)
        for r in (self.r_cur, self.r_all, self.r_rng):
            grp.addButton(r)
        self.r_cur.setChecked(True)
        lay.addWidget(self.r_cur)
        lay.addWidget(self.r_all)
        row = QHBoxLayout()
        row.addWidget(self.r_rng)
        row.addWidget(self.rng, 1)
        lay.addLayout(row)
        self.err = QLabel("")
        self.err.setStyleSheet("color: #d9534f;")
        self.err.hide()
        lay.addWidget(self.err)
        hint = QLabel("Eine Teilauswahl wird als Kopie übergeben – Änderungen im Editor "
                      "mit „Speichern unter“ sichern. Die Originaldatei bleibt unverändert.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Öffnen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.pages = None
        self.setMinimumWidth(380)

    def _ok(self):
        if self.r_all.isChecked():
            self.pages = list(range(self.n))
        elif self.r_cur.isChecked():
            self.pages = [self._cur - 1]
        else:
            p = parse_pages(self.rng.text(), self.n)
            if not p:
                self.err.setText(f"Ungültige Seitenangabe – erlaubt sind Seiten 1 bis {self.n}, "
                                 "z. B. „1-3, 5“.")
                self.err.show()
                self.rng.setFocus()
                return
            self.pages = p
        self.accept()


class ImageSizeDialog(QDialog):
    """Ausgabegröße eines Bildes: Breite/Höhe in cm oder Auflösung in ppi (Seitenverhältnis fest)."""

    def __init__(self, entry, n_images, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QDialogButtonBox, QCheckBox as _CB
        self.setWindowTitle("Ausgabegröße")
        self.e = entry
        f = QFormLayout(self)
        info = QLabel(f"{entry.name}<br><span style='color:gray'>{entry.w} × {entry.h} px"
                      + (f" · Datei: {entry.file_dpi:.0f} dpi" if entry.file_dpi else "") + "</span>")
        f.addRow(info)
        bw, bh = entry.size_cm()
        self.wcm = _spin(bw, 0.1, 100000, 1, 2, " cm")
        self.hcm = _spin(bh, 0.1, 100000, 1, 2, " cm")
        self.ppi = _spin(entry.ppi, 1, 2400, 10, 1, " ppi")
        f.addRow("Breite", self.wcm)
        f.addRow("Höhe", self.hcm)
        f.addRow("Auflösung", self.ppi)
        self.all = _CB(f"Für alle {n_images} Bilder dieselbe Auflösung")
        self.all.setVisible(n_images > 1)
        f.addRow("", self.all)
        hint = QLabel("Breite, Höhe und Auflösung hängen zusammen – das Seitenverhältnis bleibt.")
        hint.setStyleSheet("color: gray;")
        hint.setWordWrap(True)
        f.addRow(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self._busy = False
        self.wcm.valueChanged.connect(lambda v: self._from("w", v))
        self.hcm.valueChanged.connect(lambda v: self._from("h", v))
        self.ppi.valueChanged.connect(lambda v: self._from("p", v))

    def _from(self, which, v):
        if self._busy or v <= 0:
            return
        self._busy = True
        try:
            if which == "w":
                ppi = self.e.w / (v / 2.54)
            elif which == "h":
                ppi = self.e.h / (v / 2.54)
            else:
                ppi = v
            if which != "p":
                self.ppi.setValue(ppi)
            if which != "w":
                self.wcm.setValue(self.e.w / ppi * 2.54)
            if which != "h":
                self.hcm.setValue(self.e.h / ppi * 2.54)
        finally:
            self._busy = False

    def result_ppi(self):
        return max(1.0, self.e.w / (self.wcm.value() / 2.54))
