"""Einstellungen und Hilfe."""
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QComboBox, QCheckBox,
                               QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QLabel,
                               QFileDialog, QWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem,
                               QHeaderView, QDoubleSpinBox, QSpinBox)

from . import APP_NAME, __version__
from .colors import find_cmyk_profile, profile_name, monitor_profile
from .proofview_link import find_proofview, find_printfactory, find_coreldraw


IMG_BLEED_TIP = ("Überfüllung für Bilder an der Schneidekontur (Vektorobjekte werden immer in ihrer Farbe verlängert):\n"
                 "• Kantenpixel verlängern – jeder neue Pixel bekommt die Farbe des nächsten Bildpixels an der Kante\n"
                 "  (wie im RIP; unauffällig bei Flächen und Verläufen am Rand)\n"
                 "• spiegeln – das Bild wird an der Kante gespiegelt fortgesetzt (natürlicher bei Struktur wie Holz,\n"
                 "  Stein, Laub; sichtbar bei Personen oder Schrift am Rand)\n"
                 "Bildteile, die schon über die Schnittlinie hinausreichen (z. B. beschnittenes Bild), bleiben echt.")


def img_bleed_combo(current="edges"):
    """Auswahl „Bilder: Kantenpixel verlängern / spiegeln“ neben dem Feld „Überfüllung“."""
    cb = QComboBox()
    cb.addItem("Bilder: Kantenpixel verlängern", "edges")
    cb.addItem("Bilder: spiegeln", "mirror")
    cb.setCurrentIndex(1 if current == "mirror" else 0)
    cb.setToolTip(IMG_BLEED_TIP)
    return cb


class _FileRow(QWidget):
    def __init__(self, value, placeholder, title, parent=None,
                 flt="ICC-Profile (*.icc *.icm)"):
        super().__init__(parent)
        self._flt = flt
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(value)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setMinimumWidth(320)
        b = QPushButton("…")
        b.setFixedWidth(36)
        b.clicked.connect(lambda: self._pick(title))
        c = QPushButton("Automatisch")
        c.clicked.connect(lambda: self.edit.setText(""))
        lay.addWidget(self.edit, 1)
        lay.addWidget(b)
        lay.addWidget(c)

    def _pick(self, title):
        start = os.path.dirname(self.edit.text()) if self.edit.text() else ""
        p, _ = QFileDialog.getOpenFileName(self, title, start, self._flt)
        if p:
            self.edit.setText(p)

    def value(self):
        return self.edit.text().strip()


class _DirRow(_FileRow):
    """Ordnerfeld mit „…“ und „Automatisch“."""

    def _pick(self, title):
        start = self.edit.text() or self.edit.placeholderText().split(": ", 1)[-1]
        d = QFileDialog.getExistingDirectory(self, title, start if os.path.isdir(start) else "")
        if d:
            self.edit.setText(os.path.normpath(d))


CUT_SPOT_CHOICES = ("CutPath", "CutContour", "Thru-cut", "Kiss-cut", "Cut")
CUT_MAP_TEXT = (("ask", "fragen"), ("always", "immer umwandeln"), ("never", "nie umwandeln"))


class ForeignCutDialog(QDialog):
    """Abfrage beim Öffnen (Punkt 89, wie „Spot to Cut Tool mappings“ im PrintFactory Editor): Schneidekonturen in fremden
    Spotfarben in PrimeView-Schneidekonturen der eingestellten Spotfarbe (Vorgabe CutPath) umwandeln?
    rows = [(Name, Konturen, Seiten-Text)]."""

    def __init__(self, rows, target, parent=None, dedup=True, close_tol=0.5, nopen=0):
        super().__init__(parent)
        self.setWindowTitle("Schneidekonturen umwandeln")
        lay = QVBoxLayout(self)
        info = QLabel(f"Die Datei enthält Schneidekonturen in Spotfarben, die PrintFactory Layout nicht als "
                      f"Schnitt erkennt (Layout erkennt „{target}“).<br>Umgewandelt werden sie zu "
                      f"PrimeView-Schneidekonturen in „{target}“ – danach lassen sie sich versetzen, abrunden, "
                      f"mit Überfüllung versehen und einzeln entfernen. Offene Linien werden – soweit sie sich mit der "
                      f"Toleranz unten schließen oder zu Ringen verketten lassen – ebenfalls umgewandelt, die übrigen "
                      f"bleiben offene Schneidelinien ohne Überfüllung (rot markiert).<br>"
                      f"Nach „Speichern unter“ erkennt Layout sie auch beim direkten Öffnen. Strg+Z nimmt es zurück.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels(["Spotfarbe", "Konturen", "Seiten"])
        for name, n, pages in rows:
            it = QTreeWidgetItem([name, str(n), pages])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked)
            it.setData(0, Qt.UserRole, name)
            it.setTextAlignment(1, Qt.AlignCenter)
            self.tree.addTopLevelItem(it)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.setMinimumHeight(min(260, 60 + 26 * len(rows)))
        lay.addWidget(self.tree)
        self.cb_remember = QCheckBox("Wahl merken und nicht mehr fragen (Merkliste in den Einstellungen)")
        self.cb_remember.setToolTip("Angehakte Spotfarben werden künftig beim Öffnen ohne Nachfrage umgewandelt, "
                                    "die anderen nie.\nÄndern unter Einstellungen › Schneidekontur › Merkliste.")
        lay.addWidget(self.cb_remember)
        self.cb_dedup = QCheckBox(f"Doppelte Schnittkonturen entfernen")
        self.cb_dedup.setToolTip(f"Liegen „{target}“-Linien der Datei auf einer umgewandelten Kontur (≥ 0,5 mm "
                                 f"deckungsgleich), entsteht\nsonst ein doppelter Schnitt. Geschlossene Linien werden mit "
                                 f"umgewandelt und mit der Kontur zu einer\nAußenlinie vereinigt, offene Linien, die ganz "
                                 f"doppelt liegen, entfernt.")
        self.cb_dedup.setChecked(bool(dedup))
        lay.addWidget(self.cb_dedup)
        tr = QHBoxLayout()                  # Punkt 146 (seit 1.9.12): offene Linien schließen/verketten
        tl = QLabel("Offene Linien schließen und verketten bis")
        self.sp_tol = QDoubleSpinBox()
        self.sp_tol.setRange(0.0, 10.0)
        self.sp_tol.setDecimals(2)
        self.sp_tol.setSingleStep(0.1)
        self.sp_tol.setSuffix(" mm")
        self.sp_tol.setValue(float(close_tol or 0.0))
        tip = ("Enden einer offenen Linie, die höchstens so weit auseinanderliegen, werden verbunden (Linie wird "
               "geschlossen); offene Stücke, deren Enden sich so treffen, werden zu Ringen verkettet.\nWas danach noch "
               "offen ist, bleibt eine offene Schneidelinie ohne Überfüllung und wird rot markiert. 0 = nicht schließen.")
        self.sp_tol.setToolTip(tip)
        tl.setToolTip(tip)
        tr.addWidget(tl)
        tr.addWidget(self.sp_tol)
        if nopen:
            nl = QLabel(f"({nopen} offene Linie(n))")
            nl.setObjectName("muted")
            tr.addWidget(nl)
        tr.addStretch(1)
        lay.addLayout(tr)
        bb = QDialogButtonBox()
        self.b_ok = bb.addButton("Umwandeln", QDialogButtonBox.AcceptRole)
        b_no = bb.addButton("Nicht umwandeln", QDialogButtonBox.RejectRole)
        self.b_ok.setDefault(True)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        b_no.setToolTip("Die Datei bleibt, wie sie ist (Umwandeln geht später per Rechtsklick auf die Kontur).")
        lay.addWidget(bb)
        self.tree.itemChanged.connect(lambda *_: self.b_ok.setEnabled(bool(self.chosen())))
        self.resize(560, self.sizeHint().height())

    def chosen(self):
        return [self.tree.topLevelItem(i).data(0, Qt.UserRole) for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i).checkState(0) == Qt.Checked]

    def names(self):
        return [self.tree.topLevelItem(i).data(0, Qt.UserRole) for i in range(self.tree.topLevelItemCount())]

    def remember(self):
        return self.cb_remember.isChecked()

    def dedup(self):
        return self.cb_dedup.isChecked()

    def close_tol(self):
        return float(self.sp_tol.value())


class CutMapDialog(QDialog):
    """Merkliste der Schneide-Spotfarben: je Name „fragen“ / „immer umwandeln“ / „nie umwandeln“."""

    def __init__(self, cut_map, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Merkliste Schneide-Spotfarben")
        lay = QVBoxLayout(self)
        info = QLabel("Was PrimeView beim Öffnen mit Schneidekonturen in diesen Spotfarben macht. "
                      "„fragen“ entfernt den Eintrag aus der Liste.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        lay.addWidget(info)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels(["Spotfarbe", "beim Öffnen"])
        self.combos = {}
        for name in sorted(cut_map, key=str.lower):
            self._add(name, cut_map[name])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setMinimumSize(420, 200)
        lay.addWidget(self.tree)
        hb = QHBoxLayout()
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Spotfarbe hinzufügen, z. B. Thru-cut")
        b_add = QPushButton("Hinzufügen")
        b_add.clicked.connect(self._new)
        self.ed.returnPressed.connect(self._new)
        hb.addWidget(self.ed, 1)
        hb.addWidget(b_add)
        lay.addLayout(hb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _add(self, name, mode):
        it = QTreeWidgetItem([name, ""])
        self.tree.addTopLevelItem(it)
        cb = QComboBox()
        for k, txt in CUT_MAP_TEXT:
            cb.addItem(txt, k)
        cb.setCurrentIndex(max(0, cb.findData(mode)))
        self.tree.setItemWidget(it, 1, cb)
        self.combos[name] = cb

    def _new(self):
        n = self.ed.text().strip()
        if n and n not in self.combos:
            self._add(n, "always")
        self.ed.clear()

    def result_map(self):
        return {n: cb.currentData() for n, cb in self.combos.items() if cb.currentData() in ("always", "never")}


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle("Einstellungen")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)

        path, desc = find_cmyk_profile("")
        auto = f"Automatisch: {desc}" if path else "Automatisch: ISO Coated v2 nicht gefunden"
        self.cmyk = _FileRow(settings.cmyk_profile, auto, "CMYK-Profil wählen")
        form.addRow("CMYK-Profil:", self.cmyk)
        hint = QLabel("Gilt für CMYK-Inhalte ohne eigenes Profil (DeviceCMYK). Gesucht wird "
                      "ISO Coated v2 im Profilordner von PrimeView und ProofView sowie im "
                      "Windows-Farbordner.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        form.addRow("", hint)
        self.oi = QCheckBox("Output Intent der PDF verwenden, wenn vorhanden")
        self.oi.setChecked(settings.prefer_output_intent)
        form.addRow("", self.oi)

        mon = monitor_profile("")
        self.mon = _FileRow(settings.monitor_profile, f"Automatisch: {profile_name(mon)}",
                            "Monitorprofil wählen")
        form.addRow("Monitorprofil:", self.mon)

        self.theme = QComboBox()
        for k, t in (("auto", "Automatisch (wie Windows)"), ("light", "Hell"), ("dark", "Dunkel")):
            self.theme.addItem(t, k)
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.theme)))
        form.addRow("Erscheinungsbild:", self.theme)
        from . import spots
        cfg = spots.proofview_config()
        folder = cfg.folder() or "nicht gefunden"
        lw = QWidget()
        ll = QVBoxLayout(lw)
        ll.setContentsMargins(0, 0, 0, 0)
        b_libs = QPushButton("Bibliotheken verwalten …")
        b_libs.clicked.connect(self._libs)
        hb = QHBoxLayout()
        hb.addWidget(b_libs)
        hb.addStretch(1)
        ll.addLayout(hb)
        self.lib_info = QLabel("")
        self.lib_info.setWordWrap(True)
        self.lib_info.setObjectName("muted")
        ll.addWidget(self.lib_info)
        self._lib_text(cfg)
        form.addRow("Spotfarben:", lw)
        from .recolor_dialog import default_save_dir
        self.rc_dir = _DirRow(settings.recolor_dir, f"Automatisch: {default_save_dir()}",
                              "Ordner für Farbzuordnungen wählen")
        self.rc_dir.setToolTip("Hier speichert „Farben ersetzen“ die Zuordnungen (*.pvcolors); "
                               "„Laden“ zeigt die Dateien aus diesem Ordner.")
        form.addRow("Farbzuordnungen:", self.rc_dir)
        cw = QWidget()
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(0, 0, 0, 0)
        ch = QHBoxLayout()
        self.cut_spot = QComboBox()
        self.cut_spot.setEditable(True)
        self.cut_spot.addItems(list(CUT_SPOT_CHOICES))
        self.cut_spot.setCurrentText(getattr(settings, "cut_spot", "CutPath") or "CutPath")
        self.cut_spot.setToolTip("Spotfarbe für neue Schneidekonturen (Objektauswahl, „Farben ersetzen“ › ✂, Umwandeln).\n"
                                 "PrintFactory Layout erkennt ohne Workflow-Editor nur „CutPath“ als Schnitt; der Editor\n"
                                 "fragt beim Öffnen nach seiner eigenen Liste. Bestehende Zuweisungen behalten ihren Namen.")
        ch.addWidget(QLabel("Spotfarbe:"))
        ch.addWidget(self.cut_spot, 1)
        ch.addWidget(QLabel("Flex-cut:"))
        self.cut_flex = QComboBox()
        self.cut_flex.setEditable(True)
        self.cut_flex.addItems(["Thru-cut", "Flex-cut", "FlexCut"])
        self.cut_flex.setCurrentText(getattr(settings, "cut_flex_spot", "Thru-cut") or "Thru-cut")
        self.cut_flex.setToolTip("Spotfarbe für Flex-cut-Konturen (Art „Flex-cut“ beim Anlegen, seit 1.16.0).\n"
                                 "Der PrintFactory Editor legt aus „Thru-cut“ eine Flex-cut-Ebene an; im PrintFactory\n"
                                 "Layout sind die Thru-cut-Parameter einstellbar.")
        ch.addWidget(self.cut_flex, 1)
        self._cut_map = dict(getattr(settings, "cut_map", {}) or {})
        self.b_cut_map = QPushButton("Merkliste …")
        self.b_cut_map.clicked.connect(self._edit_cut_map)
        ch.addWidget(self.b_cut_map)
        cl.addLayout(ch)
        fh = QHBoxLayout()                  # 284: Weiß/Lack mit Methode – Graustufen
        fh.addWidget(QLabel("Weiß/Lack-Graustufen (Bilder/Verläufe):"))
        self.finish_dpi = QSpinBox()
        self.finish_dpi.setRange(72, 1200)
        self.finish_dpi.setSingleStep(50)
        self.finish_dpi.setSuffix(" dpi")
        self.finish_dpi.setValue(int(getattr(settings, "finish_dpi", 300) or 300))
        self.finish_dpi.setToolTip("Auflösung, mit der PrimeView Transparency, Density und Inv. Density (und Under "
                                   "Color/White) für Bilder und Verläufe als Graustufenbild in White/Varnish schreibt")
        fh.addWidget(self.finish_dpi)
        fh.addStretch(1)
        cl.addLayout(fh)
        self.cut_ask = QCheckBox("Beim Öffnen fragen, ob Schneidekonturen in anderen Spotfarben umgewandelt werden")
        self.cut_ask.setChecked(bool(getattr(settings, "cut_ask", True)))
        self.cut_ask.setToolTip("Wie im PrintFactory Editor: Enthält eine Datei Schneidekonturen z. B. in CutContour oder\n"
                                "Thru-cut, bietet PrimeView an, sie in PrimeView-Schneidekonturen der obigen Spotfarbe\n"
                                "umzuwandeln. Einträge „immer“ der Merkliste gelten auch ohne dieses Häkchen.")
        cl.addWidget(self.cut_ask)
        self._cut_map_info = QLabel("")
        self._cut_map_info.setObjectName("muted")
        cl.addWidget(self._cut_map_info)
        self._cut_map_text()
        form.addRow("Schneidekontur:", cw)
        self.img_ppi = QDoubleSpinBox()
        self.img_ppi.setRange(1.0, 2400.0)
        self.img_ppi.setDecimals(0)
        self.img_ppi.setSuffix(" ppi")
        try:
            self.img_ppi.setValue(float(getattr(settings, "image_ppi", 120.0) or 120.0))
        except (TypeError, ValueError):
            self.img_ppi.setValue(120.0)
        self.img_ppi.setToolTip("JPG, PNG und TIFF werden in eine PDF verpackt; die Seitengröße ergibt sich aus dem\n"
                                "Pixelmaß und diesem Wert (wie in ProofView, Standard 120 ppi). Die Auflösungsangabe\n"
                                "der Datei steht nur als Info in der Statuszeile. Größe danach über „Zuschneiden und\n"
                                "skalieren“ (Breite/Höhe in mm).")
        ir = QWidget()
        il = QHBoxLayout(ir)
        il.setContentsMargins(0, 0, 0, 0)
        il.addWidget(self.img_ppi)
        il.addWidget(QLabel("Seitengröße = Pixelmaß ÷ Wert (gilt beim nächsten Öffnen)"))
        il.addStretch(1)
        form.addRow("Bilder öffnen mit:", ir)
        self.osk = QCheckBox("Bildschirmtastatur einblenden, wenn ein Eingabefeld mit dem "
                             "Finger angetippt wird")
        self.osk.setChecked(settings.touch_keyboard)
        form.addRow("Touchscreen:", self.osk)

        pv = find_proofview("")
        self.pv = _FileRow(settings.proofview_exe,
                           f"Automatisch: {pv}" if pv else "Automatisch: ProofView nicht gefunden",
                           "ProofView.exe wählen", flt="Programme (*.exe)")
        form.addRow("ProofView:", self.pv)
        self.pf = {}
        for which, label, cur in (("layout", "PrintFactory Layout:", settings.pf_layout_exe),
                                  ("editor", "PrintFactory Editor:", settings.pf_editor_exe)):
            auto = find_printfactory(which, "")
            row = _FileRow(cur, f"Automatisch: {auto}" if auto else "Automatisch: nicht gefunden",
                           f"{label.rstrip(':')} – Programm wählen", flt="Programme (*.exe)")
            form.addRow(label, row)
            self.pf[which] = row
        self.pf_inv = QCheckBox("Bei der Übergabe an PrintFactory unsichtbare Elemente entfernen")
        self.pf_inv.setChecked(getattr(settings, "pf_invisible", True))
        self.pf_inv.setToolTip("Flächen, Konturen und Text mit Deckkraft 0 werden aus der temporären Datei "
                               "entfernt – z. B. die unsichtbaren Link- und Alt-Text-Flächen oder Textkopien "
                               "aus Canva.\nSonst bleibt der Inhalt unverändert. Die geöffnete Datei wird nicht "
                               "verändert.")
        form.addRow("", self.pf_inv)
        self.grow_media = QCheckBox("Überfüllung über den Seitenrand: Seite darum erweitern (Anzeige, Speichern, Übergabe)")
        self.grow_media.setChecked(getattr(settings, "bleed_grow_media", True))
        self.grow_media.setToolTip("Ragt die Überfüllung einer Schneidekontur über die Seite, wachsen Media-, Crop- und "
                                   "BleedBox um die Überfüllung – schon in der Anzeige („Media“ zeigt den Beschnitt mit "
                                   "der Trim-Linie); die TrimBox bleibt das Endformat, die Kontur bleibt an ihrer Stelle. "
                                   "Sonst schneidet die Seitenkante die Überfüllung ab.")
        form.addRow("", self.grow_media)
        cd = find_coreldraw("")
        self.corel = _FileRow(settings.corel_exe,
                              f"Automatisch: {cd}" if cd else "Automatisch: CorelDRAW nicht gefunden",
                              "CorelDRW.exe wählen", flt="Programme (*.exe)")
        form.addRow("CorelDRAW:", self.corel)
        self.cocut_dir = _DirRow(getattr(settings, "cocut_dir", ""), f"Automatisch: {default_cocut_dir()}",
                                 "Ordner für „An CoCut übergeben“ wählen")
        self.cocut_dir.setToolTip("Hierhin legt „An CoCut übergeben“ die aufbereiteten PDFs. In CoCut Professional "
                                  "im Dateien-Reiter als Suchpfad mit Hotfolder-Option eintragen.")
        form.addRow("CoCut-Ordner:", self.cocut_dir)
        self.cocut_exe = _FileRow(getattr(settings, "cocut_exe", ""),
                                  "leer = CoCut nicht starten (Datei nur in den Ordner legen)",
                                  "CoCut-Programm wählen", flt="Programme (*.exe)")
        self.cocut_exe.setToolTip("Optional: CoCut-Programm, das mit der übergebenen Datei gestartet wird.")
        form.addRow("CoCut-Programm:", self.cocut_exe)
        from .upscale import find_esrgan
        es = find_esrgan("")
        self.esrgan = _FileRow(getattr(settings, "esrgan_exe", ""),
                               f"Automatisch: {es}" if es else "Automatisch: nicht gefunden (z. B. C:\\Tools\\Real-ESRGAN)",
                               "realesrgan-ncnn-vulkan.exe wählen", flt="Programme (*.exe)")
        self.esrgan.setToolTip("Für „Bild hochrechnen“ mit KI: realesrgan-ncnn-vulkan.exe (Windows-Fassung aus den\n"
                               "GitHub-Releases von Real-ESRGAN) oder upscayl-bin.exe; der Ordner „models“ muss daneben\n"
                               "liegen – alle Modelle darin (.param + .bin) sind wählbar. Wird nicht mit PrimeView installiert.")
        form.addRow("Real-ESRGAN:", self.esrgan)
        from .upscale import TILE_CHOICES
        self.up_tile = QComboBox()
        for t in TILE_CHOICES:
            self.up_tile.addItem("automatisch" if t == 0 else f"{t} px", t)
        i = self.up_tile.findData(int(getattr(settings, "up_tile", 0) or 0))
        self.up_tile.setCurrentIndex(max(0, i))
        self.up_tile.setToolTip("Kachelgröße für Real-ESRGAN. Bricht die Grafikkarte ab („vkQueueSubmit failed“, Bild\n"
                                "teilweise schwarz – z. B. Intel-Onboard-Grafik), versucht PrimeView es selbst mit kleinerer\n"
                                "Kachel und merkt sich den Wert, der funktioniert hat. Kleinere Kacheln dauern länger.")
        form.addRow("Real-ESRGAN Kachel:", self.up_tile)
        from .imgedit import find_rembg
        rb = find_rembg("")
        self.rembg = _FileRow(getattr(settings, "rembg_exe", ""),
                              f"Automatisch: {rb}" if rb else "Automatisch: nicht gefunden (z. B. C:\\Tools\\rembg\\.venv\\Scripts)",
                              "rembg.exe wählen", flt="Programme (*.exe);;Alle Dateien (*.* *)")
        self.rembg.setToolTip("Für „Bild freistellen“ mit KI: rembg.exe aus einer eigenen Python-Umgebung, z. B.\n"
                              "py -m venv C:\\Tools\\rembg\\.venv, dann C:\\Tools\\rembg\\.venv\\Scripts\\pip install \"rembg[cpu,cli]\"\n"
                              "und die Modelle vorab mit „rembg d“ laden. Wird nicht mit PrimeView installiert.")
        form.addRow("rembg (Freistellen):", self.rembg)
        self.low_ppi = QDoubleSpinBox()
        self.low_ppi.setRange(0, 600)
        self.low_ppi.setDecimals(0)
        self.low_ppi.setSuffix(" ppi")
        self.low_ppi.setSpecialValueText("aus")
        self.low_ppi.setValue(float(getattr(settings, "low_ppi", 100.0) or 0.0))
        self.low_ppi.setToolTip("Sind markierte Bilder (Objektauswahl) auf der Seite geringer aufgelöst, erscheint ein\n"
                                "Hinweis in der Statuszeile mit dem Weg zu „Bild hochrechnen“. 0 = aus.")
        form.addRow("Mindestauflösung Bilder:", self.low_ppi)

        # 331: Produktionscheck
        self.check_on = QCheckBox("Beim Öffnen prüfen (still im Hintergrund, Ampel in der Statuszeile)")
        self.check_on.setChecked(bool(getattr(settings, "check_on", True)))
        form.addRow("Produktionscheck:", self.check_on)
        self.check_hair = QDoubleSpinBox()
        self.check_hair.setRange(0, 2)
        self.check_hair.setDecimals(2)
        self.check_hair.setSingleStep(0.05)
        self.check_hair.setSuffix(" mm")
        self.check_hair.setSpecialValueText("nur Breite 0")
        self.check_hair.setValue(float(getattr(settings, "check_hair_mm", 0.1) or 0.0))
        self.check_hair.setToolTip("Linien dünner als dieser Wert meldet der Produktionscheck als Haarlinie")
        form.addRow("Haarlinie unter:", self.check_hair)
        # 333: Entgittern
        self.weed_spot = QComboBox()
        self.weed_spot.setEditable(True)
        for nm in ("WeedLine", "CutPath", "Thru-cut", "Kiss-cut"):
            self.weed_spot.addItem(nm)
        self.weed_spot.setCurrentText(getattr(settings, "weed_spot", "WeedLine") or "WeedLine")
        self.weed_spot.setToolTip("Spotfarbe für Entgitterrahmen und -linien – im RIP/Plotter einem eigenen Werkzeug\n"
                                  "bzw. Durchgang zuordnen. CutPath = im selben Schnitt wie die Konturen.")
        form.addRow("Entgitter-Spotfarbe:", self.weed_spot)
        # 330/332: Vorgaben und Tastenkürzel (eigene Dialoge)
        row = QHBoxLayout()
        b_keys = QPushButton("Tastenkürzel …")
        b_pre = QPushButton("Vorgaben …")
        par = parent
        b_keys.clicked.connect(lambda: par.edit_shortcuts() if hasattr(par, "edit_shortcuts") else None)
        b_pre.clicked.connect(lambda: par.edit_presets() if hasattr(par, "edit_presets") else None)
        b_keys.setEnabled(hasattr(par, "edit_shortcuts"))
        b_pre.setEnabled(hasattr(par, "edit_presets"))
        row.addWidget(b_keys)
        row.addWidget(b_pre)
        row.addStretch(1)
        form.addRow("", row)

        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _cut_map_text(self):
        a = sorted(n for n, v in self._cut_map.items() if v == "always")
        nv = sorted(n for n, v in self._cut_map.items() if v == "never")
        parts = []
        if a:
            parts.append("immer: " + ", ".join(a))
        if nv:
            parts.append("nie: " + ", ".join(nv))
        self._cut_map_info.setText("Merkliste – " + " · ".join(parts) if parts else "Merkliste leer")

    def _edit_cut_map(self):
        dlg = CutMapDialog(self._cut_map, self)
        if dlg.exec():
            self._cut_map = dlg.result_map()
            self._cut_map_text()

    def _lib_text(self, cfg):
        folder = cfg.folder() or "nicht gefunden"
        off = len(cfg.spotlib_off or [])
        self.lib_info.setText(f"Ordner: {folder}" + (f" · {off} Bibliothek(en) aus" if off else "")
                              + "\nGemeinsam mit ProofView. Ein/Aus der Anzeige: Farbfächer-Symbol "
                              "in der Werkzeugleiste oder Taste S.")

    def _libs(self):
        p = self.parent()
        if p is not None and hasattr(p, "spot_libraries"):
            if p.spot_libraries(self):
                from . import spots
                self._lib_text(spots.config() or spots.proofview_config())

    def apply(self):
        s = self.s
        s.cmyk_profile = self.cmyk.value()
        s.prefer_output_intent = self.oi.isChecked()
        s.monitor_profile = self.mon.value()
        s.theme = self.theme.currentData()
        s.touch_keyboard = self.osk.isChecked()
        s.image_ppi = round(self.img_ppi.value(), 0)
        s.recolor_dir = self.rc_dir.value()
        s.cut_spot = self.cut_spot.currentText().strip() or "CutPath"
        s.cut_flex_spot = self.cut_flex.currentText().strip() or "Thru-cut"
        s.finish_dpi = int(self.finish_dpi.value())
        s.cut_ask = self.cut_ask.isChecked()
        s.cut_map = dict(self._cut_map)
        s.proofview_exe = self.pv.value()
        s.pf_layout_exe = self.pf["layout"].value()
        s.pf_editor_exe = self.pf["editor"].value()
        s.pf_invisible = self.pf_inv.isChecked()
        s.bleed_grow_media = self.grow_media.isChecked()
        s.corel_exe = self.corel.value()
        s.cocut_dir = self.cocut_dir.value()
        s.cocut_exe = self.cocut_exe.value()
        s.esrgan_exe = self.esrgan.value()
        s.up_tile = int(self.up_tile.currentData() or 0)
        s.rembg_exe = self.rembg.value()
        s.low_ppi = round(self.low_ppi.value(), 0)
        s.check_on = self.check_on.isChecked()
        s.check_hair_mm = round(self.check_hair.value(), 2)
        s.weed_spot = self.weed_spot.currentText().strip() or "WeedLine"
        s.save()


HELP = f"""
<h3>{APP_NAME} {__version__}</h3>
<p>Schneller PDF-Viewer mit Seitenbearbeitung und Druck. CMYK wird über ISO Coated v2,
RGB über sRGB auf das Monitorprofil umgerechnet. Für die genaue Prüfung von Druckdaten
(Auszüge, Preflight, Druckerprofil) ist ProofView gedacht.</p>
<h4>Seiten bearbeiten</h4>
<table cellpadding="2">
<tr><td><b>Ziehen</b></td><td>Miniaturen ziehen = Reihenfolge ändern (auch mehrere)</td></tr>
<tr><td><b>Strg/Umschalt + Klick</b></td><td>mehrere Seiten markieren, Strg+A = alle</td></tr>
<tr><td><b>Entf</b></td><td>markierte Seiten löschen</td></tr>
<tr><td><b>Strg+D</b></td><td>markierte Seiten duplizieren (Kopie direkt dahinter, getrennt bearbeitbar)</td></tr>
<tr><td><b>Strg+Alt+L / Strg+Alt+R</b></td><td>markierte Seiten −90° / +90° drehen (seit 1.15.0; Strg+L = Kombinieren)</td></tr>
<tr><td><b>Strg+R</b></td><td>Befehl wiederholen: letzten Objektbefehl (Verschieben/Skalieren/Drehen, auch als Kopie, Farbe, Umriss, Deckkraft, Ecken, Formen, Ausrichten, Anordnen, Duplizieren) auf die aktuelle Auswahl anwenden</td></tr>
<tr><td><b>Ziehen + Rechtsklick / Alt</b></td><td>Objekte als Kopie verschieben, skalieren oder drehen: während des Ziehens rechts klicken oder beim Loslassen Alt halten (Umschalt+Alt: Kopie und waagerecht/senkrecht)</td></tr>
<tr><td><b>Alt+Umschalt+R</b></td><td>Lineale ein/aus (seit 1.16.18, Schaltfläche neben „Messen“): aus dem Lineal Hilfslinien ziehen, ins Lineal zurück = löschen; Hilfslinie anklicken + Entf löscht, Doppelklick = Lage in mm, Rechtsklick = Sperren/Löschen; Lineal-Ecke = Nullpunkt (Doppelklick: Endformat). Hilfslinien gelten je Seite bis zum Schließen, Fang an Knoten/Kanten (Alt: ohne)</td></tr>
<tr><td><b>Strg+Umschalt+A</b></td><td>Befehl suchen (seit 1.16.23): Suchfeld über alle Funktionen, auch das Rechtsklickmenü zur aktuellen Auswahl – Enter führt aus. Tastenkürzel frei belegen: Datei › Tastenkürzel …</td></tr>
<tr><td><b>Vorgabe anwenden</b></td><td>Datei bzw. Rechtsklick (seit 1.16.23): gespeicherte Schritte (Zuschneiden, Schneidekontur, Weiß/Lack, Entgittern, Übergabe) mit einem Klick auf die markierten Seiten – ohne Objektauswahl für alle Objekte der Seite. Anlegen mit „Als Vorgabe speichern …“ in den Dialogen oder Datei › Vorgaben verwalten …</td></tr>
<tr><td><b>Ampel in der Statuszeile</b></td><td>Produktionscheck (seit 1.16.23): Klick öffnet die Befunde (Auflösung, Schneidekonturen, doppelte Konturen, Haarlinien, Spotfarben, Schriften …); Klick auf einen Befund zeigt die Stelle, „Beheben …“ öffnet die passende Funktion</td></tr>
<tr><td><b>Entgittern</b></td><td>Rechtsklick auf die Seite oder Schneidekonturen (seit 1.16.23): Rahmen um alle Konturen und Trennlinien in den freien Streifen, eigene Spotfarbe „WeedLine“</td></tr>
<tr><td><b>Formen › Überlappungen entfernen</b></td><td>Rechtsklick auf Objekte (seit 1.16.22): überlappende Teilpfade je Objekt zu einem sauberen Umriss (z. B. Buchstaben variabler Schriften); „Verschmelzen“ mit einem Objekt macht dasselbe</td></tr>
<tr><td><b>Deckkraft …</b></td><td>Rechtsklick auf Objekte: gleichmäßige Deckkraft für Fläche/Bild und Kontur (seit 1.16.18) – Weiß/Lack bleiben unverändert, Schneidekonturen bekommen keine</td></tr>
<tr><td><b>B / Trim · Media · Alles</b></td><td>Anzeige umschalten: Endformat → ganze Seite → alles (auch Objekte außerhalb der Seite, Fläche außerhalb abgedunkelt; nur Anzeige)</td></tr>
<tr><td><b>Seite auf alle Objekte erweitern</b></td><td>Rechtsklick in der Miniaturleiste: Seite so vergrößern, dass auch Objekte außerhalb mit gespeichert und übergeben werden</td></tr>
<tr><td><b>Strg+Alt+P</b></td><td>In Behälter legen (wie PowerClip): Inhalt markieren, Behälter (Fläche/Kontur) zuletzt anklicken – Rechtsklick › Behälter</td></tr>
<tr><td><b>F8 / ▸ ◂</b></td><td>Objektmanager: alle Objekte der Seite in Stapelreihenfolge (oben = vorne), Gruppen und Text › Wort › Buchstaben aufklappbar, Kennzeichen 🔒 ◌ ⇱ ✂ W L hinter dem Namen (Tooltip), Ersatzfarben aus „Farben ersetzen“ als „Farbe → Ersatzfarbe“ mit deren Farbfeld (seit 1.15.8), Zuweisungen als Unterpunkt, Auswahl synchron, Rechtsklick = Objektmenü, Doppelklick = Knoten bearbeiten; ▸ klappt ein, ◂ am rechten Rand aus</td></tr>
<tr><td><b>Strg+Umschalt+D</b></td><td>Kopieren in Reihe: markierte Objekte waagerecht/senkrecht kopieren (Anzahl, Abstand oder Versatz, Richtung; beides = Raster) mit Vorschau</td></tr>
<tr><td><b>Alt+Enter</b></td><td>Eigenschaften der Datei und der markierten Seiten (auch Rechtsklick in der Miniaturleiste)</td></tr>
<tr><td><b>Strg+I</b></td><td>Seiten aus einer anderen PDF einfügen (oder PDF in die Miniaturleiste ziehen)</td></tr>
<tr><td><b>Farben ersetzen (Strg+Umschalt+F)</b></td><td>Vektorfarben (Flächen, Konturen, Text in
CMYK, RGB, Grau) von Hand Spotfarben aus der Farbbibliothek zuordnen – exakter Farbwert, im ganzen
Dokument. Die Spotfarbe trägt den Bibliotheksnamen; Alternativfarbe wahlweise der Lab-Wert der
Bibliothek (Standard, auch Layout/Acrobat zeigen die Spotfarbe) oder der bisherige Wert.
Danach „Speichern unter“ (Vorschlag „…_spot.pdf“) oder „In PrintFactory Layout öffnen“</td></tr>
<tr><td><b>Strg+Z / Strg+Y</b></td><td>Rückgängig / Wiederholen</td></tr>
<tr><td><b>T</b></td><td>Text auswählen: Ziehen markiert Text, Doppelklick = Wort, Dreifachklick = Zeile,
Strg+A = ganze Seite, Strg+C kopiert. Rechtsklick → „Text der Seite kopieren“. Nochmal T = Hand. Seit 1.15.10 zeigt
die Statuszeile Schrift und Größe des markierten Texts</td></tr>
<tr><td><b>Datei ▾</b></td><td>Öffnen (Strg+O), Zuletzt geöffnet, Speichern unter (Strg+S), Drucken (Strg+P),
Einstellungen (Strg+,)</td></tr>
<tr><td><b>Bilder öffnen</b></td><td>JPG, PNG und TIFF werden in eine PDF verpackt (eine Seite je Bild bzw. TIFF-Seite,
Farbraum und Profil bleiben); Seitengröße = Pixelmaß ÷ „Bilder öffnen mit … ppi“ (Einstellungen, Standard 120 ppi).
Größe danach über Rechtsklick › Zuschneiden und skalieren. Gespeichert wird als PDF</td></tr>
<tr><td><b>Strg+S</b></td><td>Speichern unter … (das Original bleibt unverändert)</td></tr>
<tr><td><b>Strg+E</b></td><td>markierte Seiten als neue PDF speichern</td></tr>
<tr><td><b>Strg+P</b></td><td>Drucken (eigener Dialog mit Vorschau) – sind mehrere Miniaturen
markiert, ist „Markierte Seiten“ vorgewählt; Rechtsklick auf Miniaturen → „Markierte Seiten drucken …“</td></tr>
<tr><td><b>Rechtsklick → Schriften anzeigen</b></td><td>Schriften der markierten Seiten (Datei ▾ → Schriften:
ganzes Dokument) – Art, eingebettet, installiert, in Kurven umwandelbar, Seiten</td></tr>
<tr><td><b>Rechtsklick → An CoCut übergeben</b></td><td>markierte Seiten aufbereitet zum Schneiden
(verschmelzen, Doppelte/Weiß weg, Kurven glätten) als PDF in den CoCut-Ordner legen, optional CoCut starten. Seit
1.15.10: Farben wählen (Vorgabe: alle; „Nur Schneidekonturen“ per Schaltfläche), „Seitenumriss je Farbe“ (seit 1.15.11:
jede Farbe bekommt das Rechteck des Endformats in ihrer Farbe, Flächen werden dafür zum Haarlinien-Umriss in ihrer
Füllfarbe – in CoCut sind die Objekte selbst die Schnittlinie) und „Je Seite und Farbe zu einem Objekt kombinieren“ –
CoCut fasst jeden Import zu einer Gruppe; nach „Gruppierung auflösen“ bleibt je Seite und Farbe ein Objekt, die
Folienoptimierung behandelt es als Einheit</td></tr>
<tr><td><b>Rechtsklick → CorelDRAW</b></td><td>markierte Seiten als temporäre, für CorelDRAW
aufbereitete PDF in CorelDRAW öffnen (Optionen: Linien in Objekte, Doppelkonturen kennzeichnen)</td></tr>
<tr><td><b>Rechtsklick → PrintFactory</b></td><td>markierte Seiten als temporäre PDF in
PrintFactory Layout oder Editor öffnen (nur wenn installiert). Für den Editor mit Dialog: Linien in Objekte,
gleichfarbige Objekte verschmelzen, Doppeltes entfernen, Kurven glätten, Haarlinien auf Mindestbreite</td></tr>
<tr><td><b>Strg+Umschalt+P</b></td><td>markierte Seiten zur Analyse in ProofView anzeigen
(auch per Rechtsklick auf die Miniaturen) – öffnet ein neues ProofView-Fenster</td></tr>
<tr><td><b>Rechtsklick › Zuschneiden und skalieren …</b></td><td>markierte Seiten auf den sichtbaren Inhalt
zuschneiden (wahlweise ohne Hintergrund in Seitengröße), skalieren (Prozent, Breite oder Höhe des Motivs in mm)
und einen Rand je Seite anfügen. Der Rand gehört zum Endformat und wird ab einer Schneidekontur gemessen;
deren Abstand bleibt in mm gleich, Linienbreiten werden mitskaliert. „Weißen Rand hinzufügen“ schneidet den Inhalt
rechteckig am Motiv (bzw. an der Schneidekontur) ab, der Rand bleibt papierweiß. Größe „Endformat“: Seite
B × H mm (Vorgabe „Ausgangsformat beibehalten“), Rand = Mindestrand; „Einpassen“ legt den übrigen Platz nach der
Ausrichtung in den Rand; „Füllen – Rand wird schmaler“ macht das Motiv so groß, dass es die Fläche füllt, und zieht
den Überstand vom Rand auf der Gegenseite der Ausrichtung ab (nichts wird abgeschnitten); „Füllen – Motiv wird
beschnitten“ hält den Rand genau ein und schneidet den Überstand des Motivs ab. Ränder, die sich aus Endformat und
Ausrichtung ergeben, stehen gesperrt im Randfeld („· berechnet“). Strg+Z macht es rückgängig</td></tr>
<tr><td><b>Rechtsklick › In Einzelobjekte zerlegen …</b></td><td>Sammelbogen: jedes Objekt der markierten Seiten wird
eine eigene Seite in seiner Größe, direkt hinter der Originalseite (die bleibt). Objekte näher als der Abstand zählen als
eines, innen liegende gehören zum umgebenden. In der Vorschau Klick = weglassen, Umschalt+Klick = markieren und
„Markierte zusammenfassen“. Strg+Z macht es rückgängig</td></tr>
</table>
<h4>Ansicht</h4>
<table cellpadding="2">
<tr><td><b>Strg + Mausrad</b></td><td>Zoom</td></tr>
<tr><td><b>Z / Strg + Rahmen</b></td><td>Lupe: Rahmen aufziehen zoomt darauf, Klick vergrößert, Alt+Klick
verkleinert, Esc beendet. Ohne Werkzeug: Strg gedrückt halten und Rahmen ziehen. Doppelklick auf die Schaltfläche:
Seite einpassen</td></tr>
<tr><td><b>V / Pfeil</b></td><td>Objekte auswählen: Klick wählt das oberste Objekt (Buchstaben wortweise),
Umschalt+Klick fügt hinzu/entfernt, Rahmen ziehen wählt alles vollständig darin – wie in CorelDRAW: Alt + Rahmen
wählt alles, was der Rahmen berührt, Umschalt + Rahmen fügt hinzu bzw. wählt ab (Umschalt+Alt: berührte umschalten);
Doppelklick = alle Objekte
gleicher Farbe, Alt+Klick = Objekt darunter, Esc hebt auf. Rechtsklick (seit 1.16.14 aufgeräumt): „Weiß / Lack …“ legt
Weiß/Lack an bzw. bearbeitet oder entfernt sie, das Untermenü „Schneidekontur“ bündelt Anlegen (mit Abstand), Aus
Bildumriss, Bearbeiten, Knoten, Flex-cut, Umwandeln und Entfernen; „Gruppieren“ (Strg+G) fasst die markierten
Objekte bzw. Gruppen zu einer Gruppe zusammen (verschachtelbar wie in CorelDRAW): ein Klick wählt danach die ganze Gruppe,
Strg+Klick ein einzelnes Element darin (grauer gestrichelter Rahmen um die Gruppe), der Rahmen wählt Gruppen nur ganz;
„Gruppierung aufheben“ (Strg+U) löst die äußerste Ebene, mit gedrückter Umschalttaste alle Ebenen. Wörter sind Gruppen:
Strg+U macht ihre Buchstaben einzeln wählbar, Strg+G auf diesen Buchstaben fasst sie wieder zusammen. „Kombination aufheben“
(Strg+K) trennt ein Objekt wie „Trennen“ in CorelDRAW echt in der Datei: jeder Teilpfad (z. B. Punzen, QR-Code-Module)
wird ein eigenes, voll gefülltes Objekt, Löcher liegen darüber und sind direkt anklickbar – gedruckt wird, was zu sehen ist
(Gruppen gelten nur in PrimeView); „Kombinieren“ (Strg+L) kombiniert mehrere Objekte echt zu einem Pfad (Farbe und Füllregel des
zuletzt angeklickten) – die Löcher eines getrennten Objekts kommen dabei wieder; „Farbe zuordnen …“ gibt
nur den markierten Objekten eine Spotfarbe aus der Bibliothek (Tonwert bleibt) oder CMYK-, RGB- bzw. Graustufenwerte
(numerisch, vorbelegt mit der Farbe des Objekts) – nur Flächen (die Linienfarbe über „Umriss …“); „⊠ Keine Fläche“ (Farbfeld X, seit 1.15.6)
entfernt die Fläche von Objekten mit Fläche und Kontur (reine Flächen bleiben); „Löschen“ (oder Entf)
löscht die ausgewählten Objekte (Text der Seite wird dabei zu Kurven, Strg+Z holt sie zurück); „Schneidekontur › Bearbeiten …“
versetzt eine Schneidekontur (auch nach innen), schaltet innere Konturen und die Überfüllung – für Zuweisungen der Objektauswahl,
Konturen aus „Farben ersetzen“ (werden auf den markierten Seiten in eine Zuweisung umgewandelt) und Schneidekontur-Linien der
Datei; „Schneidekontur › Schneidekontur entfernen“ nimmt sie weg. Überfüllung: jedes Objekt, das auf mindestens 3 pt Länge an einer
Schneidekontur ohne Abstand oder mit Abstand nach innen (seit 1.16.28) liegt (auch wenn es nur zum Teil innen liegt), wird dort in seiner Farbe nach außen verlängert
(zählt nicht zur Objektgröße; was außerhalb der Kontur liegt, ist Abfall): Kanten, die auf die Schnittlinie treffen, laufen
in ihrer Richtung weiter (an Ecken der Kontur in beide Richtungen; Kanten flacher als ca. 40° zur Schnittlinie senkrecht
nach außen). Seit 1.15.6: die Überfüllung liegt nur im eigenen Streifen der Kontur – liegen zwei Schneidekonturen näher
beieinander als zweimal die Überfüllung, bekommt jede die Hälfte des Spalts; innerhalb der Schnittlinie nie über einem
anderen Objekt; Lücken im Streifen (z. B. an nach innen gerichteten Ecken) werden mit der Farbe des nächstgelegenen
Objekts geschlossen. Seit 1.15.10 „Verfahren“ neben dem Feld: Vektor (wie beschrieben), gerastert (der Bereich an der
Schnittlinie wird ohne Schneidekonturen, Weiß und Lack mit 300 ppi gerendert – CMYK, wenn die Seite CMYK enthält, sonst
RGB –, die Pixel wachsen nach außen bzw. werden gespiegelt; nahtlos über Bild-/Vektorgrenzen, z. B. bei Bildkacheln aus
der Transparenzreduzierung; Spotfarben werden dort zur Näherung, Farbregeln wirken nicht) oder automatisch (gerastert,
sobald Bilder oder Verläufe an der Kontur liegen, sonst Vektor; Vorgabe). Gilt für alle Schneidekonturen. Bilder an der
Kontur werden je nach Auswahl neben dem
Feld „Überfüllung“ mit verlängerten Kantenpixeln oder gespiegelt fortgesetzt; ragt die Überfüllung über die Seite, wird
die Seite darum erweitert – seit 1.9.12 schon in der Anzeige, „Media“ zeigt den Beschnitt mit der Trim-Linie
(Media-/Crop-/BleedBox, die TrimBox bleibt das Endformat; abschaltbar in den Einstellungen).
Strg+A wählt alle Objekte der Seite (in der Miniaturleiste weiterhin alle Seiten)</td></tr>
<tr><td><b>Schneidekontur markieren</b></td><td>Mit „Objekte auswählen“ direkt auf die Linie einer Schneidekontur
klicken (magenta markiert); Umschalt+Klick fügt weitere hinzu bzw. nimmt sie heraus, Strg+A markiert alle Schneidekonturen
der Seite. Entf oder Rechtsklick › „Löschen (inkl. Überfüllung)“ löscht sie samt Überfüllung – bleibt keine Kontur auf der
Seite, geht die Überfüllung der Seite mit. Gilt für Konturen der Objektauswahl, aus „Farben ersetzen“ (nur auf dieser
Seite) und Schneidekontur-Linien der Datei. Rechtsklick bietet außerdem „Bearbeiten …“ (versetzen,
Überfüllung), „Knoten bearbeiten …“ (F10; Rechteck/Vieleck im Punkteditor) und für Linien der Datei „In PrimeView-Schneidekontur
umwandeln“ (geschlossene Linien werden zu eigenen, bearbeitbaren Konturen in derselben Spotfarbe)</td></tr>
<tr><td><b>Schneidekontur als Rechteck</b></td><td>Im Dialog „Schneidekontur“ Form „Rechteck“ = kleinstes Rechteck um
die markierten Objekte (Abstand und Ecken abrunden wirken). Mit „Danach Punkte bearbeiten“: Punkte ziehen (rasten an den
Objektecken ein, Alt = frei), an einer Kante ziehen fügt einen Punkt ein, Doppelklick/Rechtsklick/Entf auf einem Punkt
entfernt ihn, Enter übernimmt, Esc bricht ab. Schneidet die Kontur markierte Objekte an, meldet es die Statuszeile.
„Farben ersetzen“ mit einer Schneide-Spotfarbe (✂) für Konturen wandelt geschlossene Konturen immer in
PrimeView-Schneidekonturen um, offene Linien werden umgefärbt. „In Einzelobjekte zerlegen“ und „Auf Inhalt
zuschneiden“ messen ab der Schneidekontur (auch über den Seitenrand hinaus); die Überfüllung kommt als Beschnitt dazu
bzw. liegt im weißen Rand</td></tr>
<tr><td><b>Ebenen ▾</b></td><td>Druck, Weiß, Lack und Schnittkontur + Überfüllung je mit Auge (ein-/ausblenden) und Schloss
(gesperrt = nicht auswählbar). Nur Anzeige – die Datei enthält die Ebenen Druck, „Schnittkontur + Überfüllung“, Weiß und
Lack immer eingeschaltet (PrintFactory und CorelDRAW übernehmen sie so), der Druck immer alles. In „Schnittkontur +
Überfüllung“ liegen die Überfüllung und alle Schneidekonturen – auch Schneidelinien, die schon in der Datei stehen. Die Überfüllung wird am Bildschirm abgesoftet (50 %)
gezeigt. „Schnittkontur hervorheben“ zeigt alle Schneidekonturen als kräftige magenta Linie über dem Seitenbild (nur
Anzeige)</td></tr>
<tr><td><b>Spotfarbe der Schneidekontur</b></td><td>Neue Schneidekonturen bekommen die Spotfarbe aus den Einstellungen
(Vorgabe „CutPath“ – die erkennt PrintFactory Layout als Schnitt). Enthält eine geöffnete Datei Schneidekonturen in
anderen Spotfarben (z. B. CutContour, Thru-cut), fragt PrimeView, ob sie in PrimeView-Schneidekonturen „CutPath“
umgewandelt werden; die Wahl lässt sich je Spotfarbe merken (Einstellungen › Schneidekontur › Merkliste)</td></tr>
<tr><td><b>Schneidekontur je Kontur</b></td><td>„Schneidekontur bearbeiten“ ändert nur die markierten Konturen
(Abstand, innere Konturen, Ecken, Überfüllung); die übrigen behalten ihre Werte. Die Überfüllung gehört zur einzelnen
Kontur; zwischen zwei Konturen mit verschiedener Überfüllung gilt die kleinere. Linien der Datei werden dabei in
PrimeView-Schneidekonturen umgewandelt</td></tr>
<tr><td><b>Schneidekonturen markieren und kombinieren</b></td><td>Ist eine Schneidekontur markiert, wählt der
Rahmen Konturen (ohne Taste umschlossene, Alt berührte, Umschalt umschalten). Strg+L kombiniert die markierten Konturen
zu einer (überlappende verschmolzen, danach eine Einheit), Strg+K trennt sie wieder. Bei verschiedenen Werten:
„Werte behalten und nur verschmelzen“ – jede Kontur mit ihren Werten, danach vereinigt (wie eine Kombination: einzeln nur
nach Strg+K). Strg+G gruppiert markierte Konturen ohne zu verschmelzen (jede behält ihre Werte): Klick wählt die Gruppe,
Strg+Klick eine einzelne Kontur darin (gestrichelt), Strg+U hebt die Gruppe auf. Strg+K auf einer einzelnen Kontur
mit Löchern löst sie auf: Außenkontur und jedes Loch sind danach einzeln markierbar (die Kontur wird mit ihrer fertigen
Form ohne Abstand festgehalten) – ein Loch mit Entf vom Schneiden ausnehmen; die Außenkontur entfernen nimmt ihre Löcher
mit. Rechtsklick › „Kleine Schneidekonturen markieren …“ markiert alle Konturen der Seite unter einem Maß in mm
(gemerkt) – danach Entf</td></tr>
<tr><td><b>Bild hochrechnen</b></td><td>Objektauswahl, Rechtsklick auf ein Bild: mehr Pixel in gleicher Lage und
Größe bis zur Ziel-Auflösung – klassisch (Lanczos + Schärfen, Farbraum/Profil/Transparenz bleiben) oder KI mit dem
externen Real-ESRGAN (Pfad in den Einstellungen; angeboten werden alle Modelle im Ordner „models“, mit Hinweis zu
Wirkung und Lizenz). Die Statuszeile warnt bei Bildern unter der Mindestauflösung; ist
genau ein Bild markiert, nennt sie Pixel, Farbraum/Profil, Bittiefe, effektive Auflösung und Größe (bei beschnittenen
Bildern für den sichtbaren Ausschnitt). Der Ausschnitt der
100-%-Vorschau lässt sich in der Übersicht wählen. Bei beschnittenen Bildern rechnet „Nur den sichtbaren Ausschnitt
hochrechnen“ nur den sichtbaren Teil (plus 2 % Reserve) – Lage und Beschneidung bleiben, der verdeckte Teil entfällt;
„Danach die Seite auf den Bildausschnitt zuschneiden“ bzw. Rechtsklick › „Seite auf Bildausschnitt zuschneiden“ macht
den sichtbaren Bildrahmen zum neuen Endformat</td></tr>
<tr><td><b>Bild: Farbe, Freistellen, Kontur</b></td><td>Rechtsklick auf ein Bild: „Bild bearbeiten …“ (bis 1.10.0 „Farbe anpassen“; Helligkeit,
Kontrast, Sättigung, Tonwertkorrektur mit Histogramm, Gradationskurve und Pipetten für Schwarz/Grau/Weiß – je Kanal oder
„Gesamt“; Reiter „Körnung“ gegen den Wachs-Eindruck nach dem KI-Hochrechnen: Stärke, Korngröße in mm im Druck, Struktur
des Originals, nur glatte Flächen, Pinsel für den Wirkungsbereich, Ansicht „Druckgröße 1:1“ mit Monitorabgleich und
Betrachtungsabstand, die Übersicht zur Wahl der Stelle steht links im Reiter; Reiter „Retusche“ mit Kopierstempel: Alt+Klick setzt die Quelle, Ziehen malt, „Ausgerichtet“
hält den Abstand Quelle–Ziel, Pinselgröße/Härte/Deckkraft, [ und ] ändern die Größe, Strg+Z nimmt den letzten Strich
zurück, Lupe am Mauszeiger – gerechnet vor der Farbanpassung; immer vom Original aus gerechnet, jederzeit nachregelbar, „Alles zurücksetzen“ = Original; CMYK: „Gesamt“ und
H/K/S über Lab – der Schwarzaufbau entsteht neu –, Einzelkanäle C/M/Y/K direkt), „Bild freistellen …“ (einfarbiger
Hintergrund vom Rand aus oder KI mit dem externen rembg, Modelle u. a. BiRefNet und BRIA RMBG (nur nicht gewerblich) – es entsteht eine Transparenzmaske, die Pixel bleiben; gerechnet wird mit dem Bild so aufrecht, wie es auf der Seite steht; mit
Rechteck oder Lasso nur einen Bereich freistellen – die Vorschau zeigt den Bereich dann maximal groß (Klick mit Rechteck/Lasso
zeigt wieder das ganze Bild), und das Bild wird in der Datei auf den Bereich zugeschnitten (beim Lasso auf sein
Hüllrechteck, außerhalb des Lassos transparent; die Lage auf der Seite bleibt, seit 1.15.4); Klickpunkte „Gehört dazu“/„Gehört nicht dazu“: die KI (Modell SAM
über rembg, beim ersten Klick ca. 360 MB Download) erkennt das ganze Objekt unter dem Punkt und nimmt es dazu bzw. weg;
„Lasso mit Modell“: dieser Bereich wird mit einem anderen Modell gerechnet und weich übergeblendet; „Kante“: verschieben
(+ außen, − innen) und weich, „Farbsaum entfernen“ rechnet den alten Hintergrund aus den Randpixeln heraus (ändert die
Bildpixel am Rand); mit dem Pinsel „Behalten“/„Entfernen“ zuletzt von Hand nacharbeiten; alle Striche und Punkte bleiben
farbig sichtbar, „Striche anzeigen“ blendet sie aus, „Strich rückgängig“ nimmt den letzten zurück; „Ansicht“: Ergebnis
(Schachbrett, vor Weiß, Schwarz oder Grau), Weggeschnittenes durchscheinend, rote Maske oder Original, Leertaste gedrückt
halten = Original; „Lupe am Mauszeiger“ zeigt die Stelle für Klickpunkte, Pinsel und Lasso vergrößert, Umschalt
schaltet sie vorübergehend um; bei beschnittenen Bildern ist der sichtbare Ausschnitt als Bereich vorgewählt – auch
„Bild bearbeiten“ zeigt dann nur diesen Ausschnitt mit seinem Histogramm), „Schneidekontur aus Bildumriss …“ (Kontur entlang der
Transparenz mit Schwelle, kleinster Fläche und Glätten, danach Abstand/Ecken/Überfüllung wie bei jeder Schneidekontur;
auch als Form „Bildumriss“ im Schneidekontur-Dialog)</td></tr>
<tr><td><b>Bild vektorisieren</b></td><td>Rechtsklick auf ein Bild › „Bild vektorisieren …“ (seit 1.11.0, VTracer,
MIT-Lizenz): das Bild wird durch echte Vektorflächen in gleicher Lage und Größe ersetzt, gruppiert, ein Rückgängig-Schritt.
Modus Farbe (Anzahl Farben 2–64, reduziert in Lab; Füllfarben = Mittel der Originalwerte im Farbraum des Bildes – CMYK
bleibt CMYK, ICC-, Spotfarben- und DeviceN-Farbräume bleiben) oder Schwarzweiß mit Schwelle (Scans, Strichzeichnungen;
Bildmasken in ihrer Füllfarbe). Hintergrund (häufigste Randfarbe) behalten, vom Rand aus oder überall weglassen;
transparente Bildteile werden nicht nachgezeichnet. Kanten glätten, Flecken entfernen bis x px, Ecken ab Winkel, Knoten
reduzieren, Kurven oder Geraden, Flächen übereinander gestapelt oder ausgeschnitten (Mosaik), Rechengröße. Vorschau
„Ergebnis“ / „Umrisse“ (mit Knoten) / „Original“, Mausrad zoomt, Ziehen verschiebt. Wahlweise bleibt das Bild unter den
Flächen. Text der Seite ist danach in Kurven (wie bei „Kombinieren“). Seit 1.15.9: bei beschnittenen Bildern
(Behälter, Bildrahmen) wird nur der sichtbare Ausschnitt nachgezeichnet (Häkchen „Nur sichtbaren Ausschnitt“);
Anzahl Farben, Modus und Schwelle beginnen bei jedem Aufruf mit dem Standard – „Als Standard speichern“ legt ihn fest,
die übrigen Einstellungen merkt sich der Dialog</td></tr>
<tr><td><b>Behälter (wie PowerClip)</b></td><td>Objektauswahl, Rechtsklick › „Behälter“ (seit 1.15.4, beliebige Objekte seit 1.15.5):
„In Behälter legen“ (Strg+Alt+P) – Inhalt markieren (Flächen, Konturen, Text in Kurven, Bilder, Verläufe, Gruppen), den
Behälter (Fläche bzw. Kontur) zuletzt anklicken (Umschalt+Klick; ohne Klick, z. B. nach Rahmenauswahl, gesperrt); der
Inhalt wird in seiner Stapelreihenfolge mit dem Pfad der Form beschnitten und liegt direkt über ihr, die Form bleibt als Hintergrund, ihre Kontur kommt als Kopie obenauf (nicht bei Schneidekonturen);
alles wird gruppiert und lässt sich gemeinsam verschieben, skalieren und drehen. „Beim Hineinlegen“: Lage und Größe
beibehalten, proportional einpassen (ganz sichtbar), Rahmen füllen oder nur zentrieren (gemerkt). „Inhalt einpassen“
passt den Inhalt (Hüllrechteck aller Inhaltsobjekte) neu ein, „Inhalt entnehmen“ legt ihn wieder ohne Beschneidung auf die Seite (Kontur-Kopie
entfällt, Gruppe wird gelöst). „Beim Hineinlegen › Behälterform entfernen (nur Beschneidung)“ (seit 1.15.6): der Pfad
der Form wird nur noch zur Beschneidung, die Form selbst entfällt – unsichtbarer Behälter ohne Restobjekt; Einpassen und
Entnehmen arbeiten dann mit der Beschneidung. Schneidekontur, Weiß und Lack, die Inhaltsobjekten zugewiesen sind, enden
am Behälter. „Bild auf Behälter zuschneiden“ (seit 1.15.9): Bilder im Behälter auf das Rechteck um den Behälter
zuschneiden – Pixel außerhalb verschwinden aus der Datei, Lage und Beschneidung bleiben, keine Transparenz.
Kein Behälter in einem Behälter.
Formen › „Aneinanderstoßende verschmelzen (Fugen schließen) …“ (seit 1.15.10): wie Verschmelzen, schließt schmale Fugen bis
zur eingegebenen Breite (z. B. Rundungsfugen zwischen QR-Code-Modulen); seit 1.15.11 auch für EIN Objekt (QR-Code als ein
Pfad mit vielen Teilen). Formen › „In Farbflächen umwandeln“ (seit 1.15.12): Linien in Objekte, weiße Flächen ausstanzen
(die Spotfarbe „Weiß“ bleibt), gleichfarbige Elemente verschmelzen – je Farbe ein Objekt, gruppiert; verdeckte Teile
werden beschnitten, damit das Aussehen gleich bleibt. Strg+Z nimmt jeden Schritt zurück.</td></tr>
<tr><td><b>Weggeschnittene Objekte</b></td><td>Seit 1.15.6: Objekte, die vollständig außerhalb ihrer Beschneidung liegen (z. B. Reste
einer in InDesign platzierten Grafik außerhalb des Rahmens), sind unsichtbar und nicht anklickbar; der Objektmanager
kennzeichnet sie mit ⊘. Rechtsklick in der Miniaturleiste bzw. auf die Seite › „Weggeschnittene Objekte entfernen …“
entfernt sie aus den markierten Seiten, wahlweise auch vollständig verdeckte Objekte (unter deckenden Flächen/Bildern
ohne Transparenz und Überdrucken; Schneidekonturen, Weiß und Lack bleiben). Strg+Z holt sie zurück.</td></tr>
<tr><td><b>Objekte: Formen, Anordnen, Ausrichten, Knoten</b></td><td>Objektauswahl, Rechtsklick (seit 1.12.0):
„Formen“ – Verschmelzen, Zuschneiden (die oberen schneiden das unterste, sie selbst bleiben), Schnittmenge, Ausschließen,
Vorne minus hinten, Hinten minus vorne, Aufteilen (jedes Stück in der Farbe des Objekts, das dort oben lag; Stücke
gruppiert); Farbe/Farbraum/Deckkraft vom obersten (bei Zuschneiden und Hinten minus vorne vom untersten) Objekt;
„Ausgangsobjekte behalten“ (gemerkt; das Menü bleibt beim Umschalten offen). Konturen zählen mit Linienbreite, bei Fläche+Kontur nur die Fläche; Bilder,
Verläufe und Text ohne Kurven nicht. Auch für PrimeView-Schneidekonturen (Verschmelzen, Zuschneiden der größten,
Schnittmenge, Ausschließen – Ergebnis als neue Form-Kontur).
„Anordnen“ – nach ganz vorne (Umschalt+Bild↑), eine Ebene nach vorne (Strg+Bild↑), eine nach hinten (Strg+Bild↓),
nach ganz hinten (Umschalt+Bild↓).
„Ausrichten und verteilen“ – L/R/T/B links/rechts/oben/unten, C Mittelpunkte vertikal, E Mittelpunkte horizontal, P
Auswahl auf die Seite zentrieren; Bezug ist das zuletzt angeklickte Objekt (bei Rahmenauswahl das unterste, bei einem
Objekt die angezeigte Seite), wahlweise immer die angezeigte Seite; Gruppen bewegen sich als Ganzes; Verteilen mit
gleichen Abständen bzw. gleichmäßig verteilten Mittelpunkten (ab drei). Die Buchstaben wirken nur bei Objektauswahl
(sonst B = Trim/Media, C = Beschneiden, T = Text).
„Knoten bearbeiten …“ (F10 oder Strg+Doppelklick auf das Objekt) – Knoten und Bézier-Griffe einer Fläche/Kontur bzw. einer
PrimeView-Schneidekontur auf der Seite:
ziehen (Umschalt beim Ziehen = nur waagerecht/senkrecht, Griffe waagerecht/senkrecht zum Knoten, seit 1.15.8;
gelöschte Knoten in Kurven: die Nachbarn werden spitz, die Kurve dazwischen folgt dem bisherigen Verlauf, seit 1.15.9;
Übernehmen per Klick ins Leere auf der Seite bleibt im Knotenmodus, seit 1.15.13 übernimmt auch ein Doppelklick ins Leere
sofort – Enter, Esc bzw. Klick neben die Seite beenden ihn),
Umschalt+Klick = mehrere, Rahmen wählt Knoten, Griffe (glatte Knoten bleiben glatt, Alt = Ecke), Kurve direkt
anziehen, Doppelklick löscht/fügt ein, Entf, Pfeiltasten (0,1 mm, Umschalt 1 mm), Strg+Z im Editor, Rechtsklick
Kurve/Linie, spitz/glatt/symmetrisch, öffnen/schließen, „An Knoten trennen“ (öffnet bzw. teilt die Kontur am markierten
Knoten), „Endknoten mit Linie verbinden“ (zwei markierte Endknoten offener Konturen), „Kombination aufheben und
übernehmen“ (je Außenform samt Löchern ein eigenes Objekt, gruppiert, bzw. eine eigene Schneidekontur); die Lupe der
Werkzeugleiste zoomt, ohne den Editor zu beenden; Enter übernimmt, Esc bricht ab. Schneidekonturen mit Abstand
werden dabei zur Form-Kontur ohne Abstand (der Abstand ist eingerechnet). Alles ein Rückgängig-Schritt; Text der
Seite ist danach in Kurven</td></tr>
<tr><td><b>Objekte verschieben, skalieren, drehen</b></td><td>Seit 1.13.0 bei Objektauswahl: markierte Objekte
ziehen = verschieben (Umschalt: nur waagerecht/senkrecht), Griffe am Auswahlrahmen = skalieren (Ecken proportional,
Umschalt: von der Mitte), ein Klick auf die markierten Objekte schaltet auf Drehen (Griffe an den Ecken, Drehpunkt in der
Mitte frei verschiebbar – bleibt stehen, Doppelklick = zurück –, Umschalt: 15°-Schritte). Teile einer aufgehobenen
Kombination werden dabei als eigene Objekte herausgelöst. Seit 1.15.8 sitzen die Griffe etwas außerhalb des Rahmens
(wie CorelDRAW), damit Ecken und Kantenmitten des Objekts als Haltepunkte greifbar bleiben. Nach dem Loslassen steht das
Ergebnis sofort da; neu gerendert wird nur der geänderte Bereich (ab dem zweiten Schritt auf derselben Seite), Objektmanager
und Miniatur folgen nach einer kurzen Pause. Form-Schneidekonturen (z. B. aus dem Bildumriss) ziehen mit ihren Objekten
mit. Bezugspunkt (seit 1.13.1): Klick auf einen der 9 Punkte des Auswahlrahmens
(Ecken, Kantenmitten, Mitte) wählt ihn (gefüllt), Ziehen an einem Griff skaliert bzw. verschiebt wie bisher. Leiste über
der Seite: X, Y, B, H in mm, Drehen in ° (Winkel des Objekts, Eingabe dreht auf diesen Winkel; „–“ = verschiedene),
im Drehmodus Drehpunkt X/Y, Bezugspunkt,
Proportional, Linien mitskalieren, Schrittweite der Pfeiltasten, Fang. Pfeiltasten verschieben die Auswahl (Umschalt ×10,
Strg ×0,1), geschrieben nach kurzer Pause. Strg+C / Strg+V kopieren und fügen Objekte an gleicher Stelle ein (auch auf
anderen Seiten und in anderen Dateien, ohne Zuweisungen), Strg+D dupliziert an Ort und Stelle (ohne Objektauswahl:
Seite duplizieren). Rechtsklick › „Ecken“: abrunden, Kerbe, Fase mit Radius</td></tr>
<tr><td><b>M / Messen</b></td><td>Seit 1.13.2: Rechteck aufziehen (ohne Werkzeug Strg+Umschalt+Ziehen) – Breite
oben, Höhe rechts in mm, Diagonale und Winkel in der Statuszeile; Fang an Knoten, Mitten, Kanten und der Seite (Alt:
frei), Anfasser zum Nachjustieren; Esc blendet aus</td></tr>
<tr><td><b>Umriss / Kontur in Fläche</b></td><td>Seit 1.14.0: Rechtsklick › „Umriss …“ (Linienstärke, Farbe, Ecken,
Enden, entfernen); „Kontur in Fläche umwandeln“ (Strg+Umschalt+Q) macht aus der Linie ein gefülltes Band in der
Linienfarbe. Strg+X schneidet Objekte aus</td></tr>
<tr><td><b>Knotenwerkzeuge</b></td><td>Seit 1.14.0 im Knotenmodus: Ecke schärfen, Glätten / Knoten reduzieren (Toleranz,
Vorschau), Knoten ausrichten, zusammenführen, Segment löschen, markierte Knoten transformieren; für ganze Objekte
Rechtsklick › Ecken › „Rundungen schärfen“ bzw. „Glätten“</td></tr>
<tr><td><b>Objekt sperren</b></td><td>Rechtsklick › „Objekt sperren“: bleibt wählbar (Schlösser am Rahmen), lässt sich
aber nicht verschieben, ändern oder löschen; Rechtsklick › „Sperre aufheben“. Nur in PrimeView, Strg+Z</td></tr>
<tr><td><b>Fang (Alt+Y)</b></td><td>Verschieben, Skalieren, Zeichnen und Knoteneditor rasten an Knoten, Objektmitten,
Kantenmitten, Objektkanten und an der Seite (Ecken, Kantenmitten, Mitte) ein; eine grüne Marke zeigt das Ziel. Seit 1.13.3 rasten beim Verschieben die Knoten der Kontur des Objekts ein (nicht der Auswahlrahmen), auch Kante an
Knoten; beim Skalieren der Knoten nächst dem Griff. Alt hält
den Fang beim Ziehen aus. Seit 1.15.8: Mitten gerader Linien sind Fangpunkte („Linienmitte“). Haltepunkt: fährt der
Mauszeiger über einen Fangpunkt des markierten Objekts (Knoten, Linienmitte, Mitte, Kantenmitte), zeigt ein blaues
Quadrat ihn an; wer dort zieht, hält das Objekt an diesem Punkt – er folgt genau dem Mauszeiger und rastet am Ziel ein
(grüne Marke). Rastet er nirgends ein, rasten die übrigen Punkte wie bisher ein. Die Fangziele werden einmal je
Seitenstand vorbereitet, das Ziehen bleibt auch bei Seiten mit über 1000 Objekten flüssig. Skalieren über die Griffe
(seit 1.15.13): die Fangpunkte des markierten Objekts werden mitskaliert, der Punkt nächst dem Mauszeiger ist der
Haltepunkt (blau) und rastet am Punkt bzw. an der Kante des Objekts unter dem Mauszeiger ein (grün); an den Kantengriffen
in der Achse des Griffs, an den Eckgriffen proportional. Seit 1.15.14 wie in CorelDRAW: der Haltepunkt wird beim Drücken
festgelegt (gegriffener Fangpunkt, sonst die Klickstelle; beim Skalieren der Punkt nächst dem Griff) und rastet nur an
Zielen nahe dem Mauszeiger ein – Vorrang hat das Objekt unter dem Mauszeiger (Punkte, dann Kante), dann die übrigen
Objekte und Schneidekonturen, zuletzt die Seite; ohne Treffer folgt das Objekt frei. Beim Skalieren über der Auswahl
selbst rastet es an deren Punkten und Kanten vor dem Zug ein (z. B. Kantengriff auf die eigene Mitte = halbe Breite).
Schneidekonturen sind Fangziele, auch für das Messwerkzeug. Seit 1.15.15 rastet beim Skalieren der Punkt des
Auswahlrahmens am gegriffenen Griff ein – wie beim Messwerkzeug am nächsten Punkt, sonst an der nächsten Kante; seit
1.15.16 bestimmt der Mauszeiger das Ziel, der Rahmenpunkt springt darauf (Eckgriffe nur, wenn erreichbar)</td></tr>
<tr><td><b>F6 / F7 Rechteck, Ellipse</b></td><td>Aufziehen (Strg = Quadrat/Kreis, Umschalt = von der Mitte) oder Maße
in der Leiste eingeben und „Erzeugen“; Eckenradius, Fläche/Kontur („Farbe …“: Spotfarbe, CMYK, RGB, Graustufen mit
Palette und „Zuletzt verwendet“, oder keine), Konturbreite; „Als Schneidekontur“ erzeugt eine PrimeView-Schneidekontur
(CutPath) – seit 1.15.14 lässt sie sich markiert wie ein Objekt verschieben, skalieren, drehen (Griffe, Leiste,
Pfeiltasten, Alt = Kopie); seit 1.15.15 auch Strg+C/Strg+V/Strg+D/Strg+X, und Umschalt+Klick markiert freie
Schneidekonturen zusammen mit Objekten (gemeinsam verschieben, skalieren, drehen, ausrichten am zuletzt angeklickten
Element, kopieren, löschen). Die neue Form ist danach markiert (Rechtsklick = Objektmenü, Strg+R, Entf), das Werkzeug bleibt aktiv.
Doppelklick auf „Rechteck zeichnen“: Rechteck im Format der angezeigten Seite. Esc beendet</td></tr>
<tr><td><b>C / Beschneiden</b></td><td>Startet mit der ganzen Seite als Rahmen: Kanten und Griffe nach innen ziehen,
innen einen neuen Rahmen aufziehen oder den Rahmen verschieben; Maße X, Y, Breite, Höhe in mm in der
Leiste darüber; Bezugspunkt: Klick auf einen der 9 Punkte des Rahmens. Rastet an Seitenkanten, Inhalt und Objektkanten ein (Alt: frei, Umschalt: Seitenverhältnis).
Enter/„Anwenden“ beschneidet sofort ohne Dialog: die Seite wird so groß wie der Rahmen, Objekte ganz außerhalb werden
entfernt, angeschnittene am Rahmen abgeschnitten (nicht skaliert, kein Rand – dafür Rechtsklick › Zuschneiden und
skalieren). Gilt für alle in der Miniaturleiste markierten Seiten (gleiche Größe und Lage zum Bezugspunkt). Esc: zurück
auf die ganze Seite, nochmal Esc beendet</td></tr>
<tr><td><b>U / Umrisse ▾</b></td><td>Umrisse wie in ProofView: Pfade, Text als Konturen, Bilder als Rahmen;
Spotfarben orange, Schnitt-/Stanzkonturen magenta, Weiß/Lack türkis, rot = doppelte Schnittkontur bzw. doppelte
Kontur in derselben Spotfarbe, gestrichelt hellblau = Objekte, deren Farbe in „Farben ersetzen“ auf „Nicht drucken“
steht (seit 1.15.5, nur in „Umrisse“ und „über der Seite“ – z. B. unsichtbare Behälterflächen). Pfeil:
nur Umrisse / über der Seite / Schnittvorschau (so, wie „An CoCut übergeben“ die Seite aufbereiten würde) /
Lack / Weiß / Schnittkontur (Seite grau, Lack rosa, Weiß mint, Schneidekontur magenta, doppelte Konturen rot) –
dort sind die Schneidekonturen auch ohne Werkzeug wählbar: Klick auf die Linie oder in ihre Fläche markiert (blau),
Umschalt schaltet hinzu/ab, Entf entfernt, Rechtsklick bearbeitet, Esc hebt auf</td></tr>
<tr><td><b>Strg+0 / Strg+2 / Strg+1</b></td><td>Seite einpassen / Breite einpassen / 100 %</td></tr>
<tr><td><b>Bild↑ / Bild↓, Pos1 / Ende</b></td><td>Seite wechseln, erste / letzte Seite</td></tr>
<tr><td><b>← / →, Leertaste</b></td><td>Seite (Doppelseite: Bogen) zurück / vor; ↑ / ↓ verschieben die
gezoomte Seite und blättern am Rand weiter</td></tr>
<tr><td><b>B / Trim · Media</b></td><td>Anzeige umschalten: Endformat (TrimBox; ohne TrimBox die CropBox)
oder ganze Seite (MediaBox, Endformat als blaue Linie). Die Statusleiste zeigt die Größe der angezeigten
Box, die andere in Klammern. Ist die Seite um die Überfüllung erweitert, zeigt „Media“ den Beschnitt samt
Endformat-Linie. Drucken: eigene Auswahl „Seitenformat“ im Druckdialog</td></tr>
<tr><td><b>S / Farbfächer</b></td><td>Spotfarben mit den Werten der Farbbibliothek (wie ProofView,
z. B. PrintFactory-Bibliotheken) oder mit der Alternativfarbe der PDF anzeigen. Nur Anzeige und Druck,
die Datei bleibt unverändert; keine Ausgabesimulation</td></tr>
<tr><td><b>H / Seitenhintergrund</b></td><td>Hintergrund der Seite: Weiß, Grau oder transparentes Raster
(Klick schaltet weiter, Pfeil wählt). Auf dem Raster liegt die Seite wie auf Klarfolie: weiße Objekte und
Weiß-Flächen werden sichtbar. Nur Anzeige – Datei, Miniaturen und Druck bleiben auf Weiß</td></tr>
<tr><td><b>F11</b></td><td>Vollbild – nur die Seite; Maus bewegen zeigt die Bedienleiste, Klick an den
linken/rechten Rand blättert; Esc beendet</td></tr>
<tr><td><b>Touchscreen</b></td><td>Wischen ← / → = blättern, zwei Finger = zoomen, Doppeltippen =
eingepasst ↔ 100 %, mit einem Finger ziehen = gezoomte Seite verschieben. Miniaturleiste: wischen =
scrollen, tippen = Seite wählen, halten und ziehen = umsortieren, halten und loslassen = Menü; „Auswählen“ = mehrere Seiten durch Antippen
markieren, „⋮“ = Menü. Seitenansicht: halten = Menü. Eingabefeld antippen (z. B. Seitenzahl) =
Bildschirmtastatur; Enter oder Tippen auf die Seite blendet sie wieder aus</td></tr>
<tr><td><b>(14)</b></td><td>Zahl in Klammern = Seitennummer der PDF selbst (Page Label), wenn sie von der
Seitenzahl abweicht</td></tr>
<tr><td><b>Vergleich</b></td><td>zwei Seiten nebeneinander; links = gewählte Miniatur, rechts über
das Feld „Rechts“ oder Rechtsklick auf eine Miniatur. Die Kette (Synchron) koppelt Zoom, Bildlauf
und Umrisse; aus = jede Seite für sich (Pfeil: Umrisse mitkoppeln).
Klick in eine Seite: Zoom, Drehen und Umrisse wirken dort („● aktiv“); Klick in die Miniaturleiste:
Drehen wirkt wieder auf die markierten Miniaturen. <b>Esc</b> beendet den Vergleich.</td></tr>
<tr><td><b>F9</b></td><td>Miniaturleiste ein-/ausblenden; Größe mit dem Regler darüber</td></tr>
</table>
<p>Beim Speichern werden die Seiten nur neu zusammengestellt – Inhalte, Bilder, Schriften,
Spotfarben, Ebenen und Output Intent bleiben unverändert.</p>
"""


class CorelDialog(QDialog):
    """Optionen für „In CorelDRAW öffnen“ (mode="corel"), „An CoCut übergeben“ (mode="cocut") bzw.
    „In PrintFactory Editor öffnen“ (mode="pfe"). Die Einstellungen liegen getrennt unter corel_*,
    cocut_* bzw. pfe_*."""

    def __init__(self, settings, parent=None, fonts=None, mode="corel", target_dir="", colors=None):
        super().__init__(parent)
        self.mode = mode
        self.colors = colors or []
        p = mode if mode in ("cocut", "pfe") else "corel"
        get = lambda k, d=False: bool(getattr(settings, f"{p}_{k}", d))      # noqa: E731
        prep = mode in ("cocut", "pfe")       # Standard: Aufbereitung an
        lay = QVBoxLayout(self)
        if mode == "pfe":
            self.setWindowTitle("In PrintFactory Editor öffnen")
            info = QLabel("Öffnet die markierten Seiten als temporäre PDF im PrintFactory Editor – auf Wunsch\n"
                          "aufbereitet: Linien als Objekte, gleichfarbige Objekte verschmolzen, Doppeltes weg,\n"
                          "Haarlinien mit Mindestbreite. Farben, Spotfarben, Überdrucken, CMYK-Output-Intent und\n"
                          "Ebenen bleiben. Ist nichts angehakt, geht die Datei unverändert an den Editor\n"
                          "(nur unsichtbare Elemente und ein RGB-Output-Intent – z. B. sRGB aus Canva – entfernt).")
        elif mode == "cocut":
            self.setWindowTitle("An CoCut übergeben")
            info = QLabel("Speichert die markierten Seiten aufbereitet zum Schneiden als PDF in den CoCut-Ordner:\n"
                          f"{target_dir or '(nicht eingestellt)'}\n"
                          "In CoCut Professional im Dateien-Reiter öffnen (Ordner als Suchpfad mit\n"
                          "Hotfolder-Option: neue Dateien erscheinen mit gelbem Stern). Ist unter Einstellungen\n"
                          "ein CoCut-Programm eingetragen, wird CoCut mit der Datei gestartet.\n"
                          "Jede Farbe wird in CoCut ein Schneide-Layer.")
        else:
            self.setWindowTitle("In CorelDRAW öffnen")
            info = QLabel("Öffnet die markierten Seiten als temporäre PDF in CorelDRAW – aufbereitet,\n"
                          "damit CorelDRAW sie lesen kann (z. B. Canva-PDFs mit „Ungültiges Dateiformat“).\n"
                          "Farben und Spotfarben bleiben, unsichtbare Objekte (Deckkraft 0) werden\n"
                          "entfernt. Das geöffnete Dokument bleibt unverändert.\n"
                          "In CorelDRAW als CDR (oder unter neuem Namen) speichern – die temporäre\n"
                          "Datei wird nach 3 Tagen gelöscht.")
            info.setToolTip("Entfernt werden Struktur-Markierungen (Marked Content), Strukturbaum, Lesezeichen, "
                            "XMP-Metadaten, Output Intent und unsichtbare Objekte (z. B. Link-Flächen aus Canva); "
                            "gespeichert als PDF 1.4 ohne Objektströme. Geöffnet wird per Automation wie über "
                            "„Datei → Öffnen“: Seitenformat und Ebenen der PDF bleiben.")
        lay.addWidget(info)
        if fonts is not None:
            lay.addWidget(self._font_list(fonts))
        self.cb_text = QCheckBox("Text in Kurven umwandeln")
        self.cb_text.setToolTip("Schriften werden aus den eingebetteten Schriftdaten zu Kurven (TrueType, "
                                "OpenType/CFF, Type 1) – das Zielprogramm braucht die Schrift dann nicht und "
                                "ersetzt nichts. Text ohne eingebettete Schrift (oder Type 3) bleibt Text; die "
                                "Statuszeile nennt ihn. Ohne diese Option nennt die Statuszeile die "
                                "Schriften, die auf diesem Rechner nicht installiert sind.")
        self.cb_text.setChecked(get("text", True))
        lay.addWidget(self.cb_text)
        self.cb_strokes = QCheckBox("Linien in Objekte umwandeln")
        self.cb_strokes.setToolTip("Konturen werden zu gefüllten Flächen in der Konturfarbe (wie „Kontur in "
                                   "Objekt umwandeln“ in CorelDRAW) – mit Linienbreite, Linienenden, Ecken und "
                                   "Strichmuster. Haarlinien (Breite 0) und Konturen mit Muster bleiben Linien.")
        self.cb_strokes.setChecked(get("strokes", prep))
        lay.addWidget(self.cb_strokes)
        self.cb_flat = QCheckBox("Gruppierte Inhalte auflösen (Form-XObjects)")
        self.cb_flat.setToolTip("Inhalte aus Form-XObjects direkt in die Seite schreiben (ohne "
                                "Transparenzgruppe). Nur nötig, wenn CorelDRAW die Datei sonst nicht öffnet.")
        self.cb_flat.setChecked(get("flatten"))
        lay.addWidget(self.cb_flat)
        cut_lbl = QLabel(("Aufbereitung" if mode == "pfe" else "Zum Schneiden") +
                         " (Seiten nur aus Flächen werden neu aufgebaut, fast gleiche Farben vereinheitlicht):")
        cut_lbl.setWordWrap(True)
        lay.addWidget(cut_lbl)
        self.cb_weld = QCheckBox("Gleichfarbige Objekte verschmelzen")
        self.cb_weld.setToolTip(
            "Überlappende bzw. sich berührende Objekte derselben Farbe werden zu einem Objekt vereinigt – wie "
            "„Verschmelzen“ in CorelDRAW, z. B. Buchstabe + Kontur oder aneinanderstoßende Linien. Fast gleiche "
            "Farben (z. B. 124/172/180 und 123/173/179) und Fläche/Kontur gelten als gleich. Die Stapelreihenfolge "
            "bleibt erhalten: verdeckt ein andersfarbiges Objekt dazwischen, wird nicht darüber hinweg vereinigt.")
        self.cb_weld.setChecked(get("weld", prep))
        self.cb_hidden = QCheckBox("Doppelte und verdeckte Objekte entfernen")
        self.cb_hidden.setToolTip(
            "Objekte, die vollständig von darüberliegenden Objekten verdeckt sind, entfallen – z. B. deckungsgleich "
            "doppelt gezeichnete Objekte oder ein doppelter Hintergrund. Ein doppelter Schnitt geht sonst leicht "
            "durch das Trägerpapier. Die Darstellung ändert sich nicht.")
        self.cb_hidden.setChecked(get("hidden", prep))
        self.cb_white = QCheckBox("Weiße Flächen weglassen (aussparen)")
        self.cb_white.setToolTip(
            "Weiße Flächen werden aus den darunterliegenden Farben ausgespart und entfallen danach – weiße Schrift "
            "auf einer Farbfläche wird so zum Loch in der Folie, ein weißer Hintergrund verschwindet. Auf weißem "
            "Untergrund sieht es gleich aus.")
        self.cb_white.setChecked(get("white", mode == "cocut"))
        self.cb_smooth = QCheckBox("Kurven glätten (Bézierkurven statt Linienzüge)")
        self.cb_smooth.setToolTip(
            "Die beim Umwandeln entstehenden fein unterteilten Linienzüge werden wieder zu Bézierkurven "
            "(Abweichung höchstens ca. 0,035 mm); Ecken bleiben Ecken, Geraden bleiben Geraden. Viel weniger "
            "Knoten – der Plotter fährt ruhiger, Rundungen werden sauber geschnitten.\n"
            "Text wird nicht geglättet: Buchstaben behalten die Originalkurven der Schrift. Nur Buchstaben, die "
            "ein gleichfarbiges Objekt überlappen (z. B. verbundene Schreibschrift), werden mit verschmolzen.")
        self.cb_smooth.setChecked(get("smooth", prep))
        self._cut_boxes = (self.cb_weld, self.cb_hidden, self.cb_white, self.cb_smooth)
        for cb in self._cut_boxes:
            lay.addWidget(cb)
            cb.toggled.connect(self._cut_toggled)
        self._cut_toggled()
        hint = QLabel(("Die Aufbereitung" if mode == "pfe" else "Die Schneide-Optionen") +
                      " schaltet „Text in Kurven“ und „Linien in Objekte“ mit ein. Buchstaben "
                      "behalten ihre Originalkurven, Bilder bleiben unverändert. Seiten mit Verläufen, Mustern oder "
                      "Transparenzmasken werden nicht aufbereitet." +
                      (" Soll Text im Editor bearbeitbar bleiben, die vier Aufbereitungs-Optionen abwählen."
                       if mode == "pfe" else ""))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        lay.addWidget(hint)
        # Haarlinien (nur PrintFactory Editor – beim Schneiden würde aus der Linie ein Band mit zwei Schnitten)
        self.cb_hair = QCheckBox("Haarlinien auf Mindestbreite setzen")
        self.cb_hair.setToolTip(
            "Linien mit Breite 0 druckt der RIP als ein Gerätepixel (bei 1200 dpi ca. 0,02 mm) – praktisch "
            "unsichtbar. Sie bekommen die eingestellte Breite (wirksam auf der Seite, Skalierung eingerechnet) "
            "und werden mit „Linien in Objekte“ danach zu Flächen.\n"
            "„alle dünneren Linien“ hebt zusätzlich jede Kontur unter der Mindestbreite an.\n"
            "Schneidekonturen bleiben unverändert.")
        self.sp_hair = QDoubleSpinBox()
        self.sp_hair.setRange(0.02, 2.0)
        self.sp_hair.setSingleStep(0.05)
        self.sp_hair.setDecimals(2)
        self.sp_hair.setSuffix(" mm")
        self.cb_hair_scope = QComboBox()
        self.cb_hair_scope.addItems(["nur Haarlinien (Breite 0)", "alle dünneren Linien"])
        hair_row = QHBoxLayout()
        hair_row.addWidget(self.cb_hair)
        hair_row.addWidget(self.sp_hair)
        hair_row.addWidget(self.cb_hair_scope)
        hair_row.addStretch(1)
        if mode == "pfe":
            self.cb_hair.setChecked(get("hair", True))
            try:
                self.sp_hair.setValue(float(getattr(settings, "pfe_hair_mm", 0.1)))
            except (TypeError, ValueError):
                self.sp_hair.setValue(0.1)
            self.cb_hair_scope.setCurrentIndex(1 if get("hair_all") else 0)
            self.cb_hair.toggled.connect(self._hair_toggled)
            self._hair_toggled()
            lay.addLayout(hair_row)
            self.cb_flat.hide()
            self.cb_white.setToolTip(self.cb_white.toolTip() + "\nNur für opake Medien – auf Klarfolie mit "
                                     "Weißdruck sollen weiße Flächen ja gedruckt werden.")
        else:
            for wdg in (self.cb_hair, self.sp_hair, self.cb_hair_scope):
                wdg.hide()
        self.cb_doubles = QCheckBox("Doppelkonturen kennzeichnen (nicht druckende Ebenen)")
        self.cb_doubles.setToolTip(
            "Markiert Stellen, die im Umrissmodus von CorelDRAW nicht zu erkennen sind, auf zwei eigenen "
            "Ebenen, die nicht gedruckt werden:\n"
            "• „Doppelkonturen“ (magenta): Linien, die auf derselben Bahn übereinanderliegen, und Objekte "
            "(auch unterschiedlicher Farbe), die deckungsgleich übereinanderliegen.\n"
            "• „Fläche + Kontur“ (orange, halbtransparent): Objekte aus Füllung und Kontur – nach „Linien "
            "in Objekte umwandeln“ werden daraus zwei Objekte übereinander. Darüber liegt die vereinigte Form "
            "(wie „Verschmelzen“), alle Stellen der Seite als eine Kombination.\n"
            "Mit „verschmelzen“ bzw. „verdeckte entfernen“ entfällt, was dabei ohnehin zu einem Objekt wird bzw. "
            "wegfällt. Die Ebenen in CorelDRAW nach der Kontrolle löschen oder ausblenden.")
        self.cb_doubles.setChecked(get("doubles") and mode == "corel")
        if mode == "corel":
            lay.addWidget(self.cb_doubles)
        else:
            self.cb_flat.hide()
        self.color_boxes = []
        if mode == "cocut":                         # Punkt 237: Farben, Seitenumriss, Kombination je Seite
            lay.addWidget(self._cocut_box(settings))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Übergeben" if mode == "cocut" else "Öffnen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.setMinimumWidth(560)

    def _cocut_box(self, settings):
        from PySide6.QtWidgets import QGroupBox, QScrollArea, QPushButton
        from PySide6.QtGui import QPixmap, QIcon, QColor
        from . import cocutpost
        box = QGroupBox("Übergeben (jede Farbe wird in CoCut ein Schneide-Layer)")
        v = QVBoxLayout(box)
        any_cut = any(c["cut"] for c in self.colors)
        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setContentsMargins(2, 2, 2, 2)
        for c in self.colors:
            cb = QCheckBox(f"{c['label']}  ({c['count']})" + ("  ✂" if c["cut"] else ""))
            if c.get("rgb"):
                pm = QPixmap(14, 14)
                pm.fill(QColor(*c["rgb"]))
                cb.setIcon(QIcon(pm))
            cb.setChecked(c["key"] != cocutpost.IMAGES)      # Vorgabe: alle Farben – die Objekte sind die Schnittlinie
            cb.setProperty("ckey", c["key"])
            self.color_boxes.append(cb)
            iv.addWidget(cb)
        if not self.colors:
            iv.addWidget(QLabel("(keine Farben gefunden)"))
        iv.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(inner)
        sc.setMaximumHeight(150)
        v.addWidget(sc)
        row = QHBoxLayout()
        b1 = QPushButton("Nur Schneidekonturen")
        b1.clicked.connect(lambda: [cb.setChecked(c["cut"]) for cb, c in zip(self.color_boxes, self.colors)])
        b1.setEnabled(any_cut)
        b2 = QPushButton("Alle Farben")
        b2.clicked.connect(lambda: [cb.setChecked(c["key"] != cocutpost.IMAGES)
                                    for cb, c in zip(self.color_boxes, self.colors)])
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        v.addLayout(row)
        self.cb_frame = QCheckBox("Seitenumriss je Farbe (Endformat)")
        self.cb_frame.setToolTip("Jede Farbe bekommt das Rechteck des Endformats (TrimBox) in ihrer Farbe. Flächen werden "
                                 "dafür zum Haarlinien-Umriss in ihrer Füllfarbe (in CoCut sind die Objekte selbst die "
                                 "Schnittlinie) – mit „je Seite kombinieren“ ist jede Farbe einer Seite samt Umriss EIN "
                                 "Objekt.")
        self.cb_frame.setChecked(bool(getattr(settings, "cocut_frame", False)))
        v.addWidget(self.cb_frame)
        self.cb_combine = QCheckBox("Je Seite und Farbe zu einem Objekt kombinieren")
        self.cb_combine.setToolTip("CoCut fasst jeden Import zu einer Gruppe zusammen; nach „Gruppierung auflösen“ "
                                   "bleibt je Seite und Farbe EIN Objekt (Kombination). Die Folienoptimierung "
                                   "behandelt jede Kombination als eine Einheit. Eine Kombination hat immer eine "
                                   "Farbe – mehrere Farben einer Seite ergeben mehrere Objekte.")
        self.cb_combine.setChecked(bool(getattr(settings, "cocut_combine", True)))
        v.addWidget(self.cb_combine)
        return box

    def _cut_toggled(self, *_a):
        on = any(cb.isChecked() for cb in self._cut_boxes)
        for cb in (self.cb_text, self.cb_strokes):
            if on:
                cb.setChecked(True)
            cb.setEnabled(not on)

    def _hair_toggled(self, *_a):
        on = self.cb_hair.isChecked()
        self.sp_hair.setEnabled(on)
        self.cb_hair_scope.setEnabled(on)

    def options(self):
        o = {"text": self.cb_text.isChecked(), "strokes": self.cb_strokes.isChecked(),
             "flatten": self.cb_flat.isChecked(),
             "doubles": self.cb_doubles.isChecked() and self.mode == "corel",
             "weld": self.cb_weld.isChecked(), "hidden": self.cb_hidden.isChecked(),
             "white": self.cb_white.isChecked(), "smooth": self.cb_smooth.isChecked()}
        if self.mode == "pfe":
            o.update(hair=self.cb_hair.isChecked(), hair_mm=round(self.sp_hair.value(), 2),
                     hair_all=self.cb_hair_scope.currentIndex() == 1)
        if self.mode == "cocut":
            keys = [cb.property("ckey") for cb in self.color_boxes if cb.isChecked()]
            allc = len(keys) == len(self.color_boxes)
            o.update(frame=self.cb_frame.isChecked(), combine=self.cb_combine.isChecked(),
                     keep=None if allc else [tuple(k) if isinstance(k, (list, tuple)) else k for k in keys])
        return o

    @staticmethod
    def _font_list(fonts):
        return font_list_widget(fonts, "Schriften auf den markierten Seiten", max_rows=6)


def default_cocut_dir():
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    old = os.path.join(docs, "PageView-CoCut")      # bis 1.7.14 – ist in CoCut als Hotfolder eingetragen
    return old if os.path.isdir(old) else os.path.join(docs, "PrimeView-CoCut")


def font_list_widget(fonts, title, max_rows=6):
    """Schriftliste: Name, Art, eingebettet, installiert, in Kurven umwandelbar, Seiten."""
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 6, 0, 2)
    if not fonts:
        v.addWidget(QLabel(f"{title}: keine (kein Text)."))
        return box
    v.addWidget(QLabel(f"{title} ({len(fonts)}):"))
    tw = QTreeWidget()
    tw.setRootIsDecorated(False)
    tw.setHeaderLabels(["Schrift", "Art", "Eingebettet", "Installiert", "→ Kurven", "Seiten"])
    tw.setSelectionMode(QTreeWidget.NoSelection)
    yes = "✓"
    for e in fonts:
        pages = sorted(e["pages"])
        ptxt = _pages_text(pages)
        emb = (("Teilmenge" if e["subset"] else "ganz") if e["embedded"] else "nein")
        inst = "?" if e["installed"] is None else (yes if e["installed"] else "nein")
        it = QTreeWidgetItem([e["name"], e["kind"], emb, inst, yes if e["curves"] else "nein", ptxt])
        tips = []
        if not e["embedded"]:
            tips.append("Nicht eingebettet – CorelDRAW und der RIP brauchen die installierte Schrift.")
        if not e["curves"]:
            tips.append("Kann nicht in Kurven umgewandelt werden – bleibt Text.")
        if e["installed"] is False:
            tips.append("Auf diesem Rechner nicht installiert – CorelDRAW ersetzt sie, wenn der Text "
                        "Text bleibt.")
        if e["installed"] is None:
            tips.append("Installierte Schriften konnten nicht geprüft werden.")
        for c in range(6):
            it.setToolTip(c, "\n".join(tips) or e["name"])
        if not e["curves"] or (e["installed"] is False and not e["embedded"]):
            for c in range(6):
                it.setForeground(c, QColor(200, 60, 40))
        tw.addTopLevelItem(it)
    hdr = tw.header()
    hdr.setSectionResizeMode(0, QHeaderView.Stretch)
    for c in range(1, 6):
        hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
    rows = min(len(fonts), max_rows)
    rh = tw.sizeHintForRow(0)
    tw.setFixedHeight(rh * rows + tw.header().sizeHint().height() + 6 if rh > 0 else 140)
    v.addWidget(tw)
    return box


def _pages_text(pages):
    """[1,2,3,5,7,8] → „1–3, 5, 7–8“."""
    out, i = [], 0
    while i < len(pages):
        j = i
        while j + 1 < len(pages) and pages[j + 1] == pages[j] + 1:
            j += 1
        out.append(str(pages[i]) if i == j else f"{pages[i]}–{pages[j]}")
        i = j + 1
    return ", ".join(out)


class FontsDialog(QDialog):
    """„Schriften anzeigen“ – Schriften des Dokuments bzw. der markierten Seiten."""

    def __init__(self, fonts, scope, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Schriften")
        lay = QVBoxLayout(self)
        lay.addWidget(font_list_widget(fonts, f"Schriften – {scope}", max_rows=16))
        if fonts:
            n_bad = sum(1 for e in fonts if not e["curves"])
            n_miss = sum(1 for e in fonts if e["installed"] is False)
            n_emb = sum(1 for e in fonts if not e["embedded"])
            parts = []
            if n_emb:
                parts.append(f"{n_emb} nicht eingebettet")
            if n_miss:
                parts.append(f"{n_miss} auf diesem Rechner nicht installiert")
            if n_bad:
                parts.append(f"{n_bad} nicht in Kurven umwandelbar")
            note = QLabel(("Hinweis: " + ", ".join(parts) + ".") if parts else
                          "Alle Schriften eingebettet und in Kurven umwandelbar.")
            note.setWordWrap(True)
            lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Schließen")
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)
        self.resize(720, self.sizeHint().height())


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} – Info und Bedienung")
        self.resize(640, 600)
        lay = QVBoxLayout(self)
        tb = QTextBrowser()
        tb.setHtml(HELP)
        lay.addWidget(tb)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Schließen")
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


_NEG_MARGIN_TIP = ("Negativer Rand: das Motiv ragt über das Endformat hinaus, der Überstand bleibt als Beschnitt "
                   "erhalten (TrimBox = Endformat, MediaBox größer – sichtbar über Trim/Media)")


class FitDialog(QDialog):
    """„Zuschneiden und skalieren“: auf Inhalt zuschneiden, Größe ändern, Rand (gehört zum Endformat)."""

    def __init__(self, settings, preview=None, n_pages=1, parent=None, rect=None, motif=None, page_size=None,
                 margins_fn=None):
        super().__init__(parent)
        self.margins_fn = margins_fn        # Funktion(FitParams) -> tatsächliche Ränder (oben, unten, links, rechts) mm
        self.page_size = page_size          # Funktion() -> (Breite, Höhe) der (ersten) Seite in mm (wie angezeigt)
        self.n_pages = n_pages
        self.motif = motif                  # Funktion(FitParams) -> (Breite, Höhe) des Motivs in mm (wie angezeigt)
        from PySide6.QtWidgets import QGridLayout
        self.rect = rect                    # Beschneiden: Rahmen (PDF-Koordinaten) – Inhalt außerhalb wird entfernt
        self.setWindowTitle("Beschneiden" if rect else "Zuschneiden und skalieren")
        self.preview = preview              # Funktion(FitParams) -> Text der Vorschau
        lay = QVBoxLayout(self)
        if rect:
            info = QLabel("Die Seite wird auf den Rahmen beschnitten: Objekte ganz außerhalb werden aus der Datei\n"
                          "entfernt, angeschnittene Objekte am Rahmen abgeschnitten. Danach optional skalieren und\n"
                          "einen Rand anfügen (gehört zum Endformat, wird nicht mitskaliert). Rückgängig mit Strg+Z.")
        else:
            info = QLabel(("Markierte Seiten" if n_pages > 1 else "Die Seite") +
                          " auf den sichtbaren Inhalt zuschneiden, skalieren und mit einem Rand versehen. Der Rand\n"
                          "gehört zum Endformat und wird nicht mitskaliert. Schneidekonturen mit Abstand zählen zum\n"
                          "Inhalt, ihr Abstand bleibt in mm gleich. Linienbreiten werden mitskaliert. Rückgängig mit Strg+Z.")
        lay.addWidget(info)
        self.cb_crop = QCheckBox("Auf den Inhalt zuschneiden (kleinstes Rechteck aller sichtbaren Objekte)")
        self.cb_crop.setChecked(bool(getattr(settings, "fit_crop", True)))
        self.cb_bg = QCheckBox("Hintergrund in Seitengröße ignorieren")
        self.cb_bg.setToolTip("Flächen, Bilder oder Verläufe, die (fast) die ganze Seite bedecken, zählen nicht zum Inhalt.")
        self.cb_bg.setChecked(bool(getattr(settings, "fit_bg", True)))
        self.cb_white = QCheckBox("Weißen Rand hinzufügen (Hintergrund am Motiv abschneiden)")
        self.cb_white.setToolTip("Alles außerhalb des Motivs (bzw. außerhalb der Schneidekontur mit Abstand) wird\n"
                                 "rechteckig abgeschnitten – der Rand bleibt papierweiß.")
        self.cb_white.setChecked(bool(getattr(settings, "fit_white", False)))
        lay.addWidget(self.cb_crop)
        lay.addWidget(self.cb_bg)
        lay.addWidget(self.cb_white)
        brow = QHBoxLayout()
        self.cb_bleed = QCheckBox("Überfüllung:")
        self.cb_bleed.setChecked(bool(getattr(settings, "fit_bleed_on", False)))
        from .spin import BleedSpin             # 343
        self.sp_bleed = BleedSpin()
        self.sp_bleed.setRange(0.0, 20.0)
        self.sp_bleed.setDecimals(1)
        self.sp_bleed.setSuffix(" mm")
        self.sp_bleed.setValue(float(getattr(settings, "fit_bleed", 2.0)))
        tip = ("Seiten mit Schneidekontur: Objekte, deren Kante auf der Kontur liegt (ohne Abstand oder nach innen),\n"
               "werden in ihrer "
               "Farbe um diesen Wert nach außen verlängert – gegen weiße Blitzer beim Konturschnitt.\n"
               "Seiten ohne Schneidekontur: Überfüllung an den Seitenrändern – randabfallende Objekte werden über das\n"
               "Endformat hinaus verlängert (keine Schneidekontur in der Datei); Inhalt, der schon darüber reicht, bleibt.\n"
               "Zählt nicht zur Größe; Media-/BleedBox werden größer, das Endformat (TrimBox) bleibt.\n"
               "Verfahren (Vektor/gerastert) wie bei den Schneidekonturen. Häkchen aus: Überfüllung bleibt, wie sie ist.")
        for w in (self.cb_bleed, self.sp_bleed):
            w.setToolTip(tip)
        self.cb_img = img_bleed_combo(getattr(settings, "img_bleed", "edges"))
        self.sp_bleed.setEnabled(self.cb_bleed.isChecked())
        self.cb_img.setEnabled(self.cb_bleed.isChecked())
        self.cb_bleed.toggled.connect(self.sp_bleed.setEnabled)
        self.cb_bleed.toggled.connect(self.cb_img.setEnabled)
        # Verfahren der Überfüllung auch hier (Punkt 261, seit 1.15.19) – gilt wie im Schneidekontur-Dialog für alle
        self.cb_meth = QComboBox()
        self.cb_meth.addItem("Verfahren: automatisch", "auto")
        self.cb_meth.addItem("Verfahren: Vektor (Kanten verlängern)", "vector")
        self.cb_meth.addItem("Verfahren: gerastert (Pixel verlängern)", "raster")
        self.cb_meth.setCurrentIndex(max(0, self.cb_meth.findData(getattr(settings, "bleed_raster", "auto"))))
        self.cb_meth.setToolTip("Vektor: Objekte werden in ihrer Farbe als Flächen verlängert. Gerastert: der Rand wird "
                                "als Bild gerechnet und die Randpixel nach außen verlängert (für Bilder/Verläufe am Rand). "
                                "Automatisch: gerastert, wenn am Rand Bilder oder Verläufe liegen, sonst Vektor. Gilt für "
                                "alle Überfüllungen.")
        self.cb_meth.setEnabled(self.cb_bleed.isChecked())
        self.cb_bleed.toggled.connect(self.cb_meth.setEnabled)
        brow.addWidget(self.cb_bleed)
        brow.addWidget(self.sp_bleed)
        brow.addWidget(self.cb_img)
        brow.addWidget(self.cb_meth)
        brow.addStretch(1)
        lay.addLayout(brow)
        if rect:
            self.cb_crop.hide()
            self.cb_bg.hide()
            self.cb_white.setText("Weißen Rand hinzufügen (sonst Rand in der Hintergrundfarbe)")
        row = QHBoxLayout()
        row.addWidget(QLabel("Größe:"))
        self.cb_mode = QComboBox()
        what = "Rahmens" if rect else "Motivs"
        for txt, key in (("unverändert", "none"), ("Prozent", "percent"), (f"Breite des {what} (mm)", "width"),
                         (f"Höhe des {what} (mm)", "height"), ("Endformat (Seite in mm)", "format")):
            self.cb_mode.addItem(txt, key)
        self.cb_mode.setCurrentIndex(max(0, self.cb_mode.findData(getattr(settings, "fit_mode", "none"))))
        self.sp_val = QDoubleSpinBox()
        self.sp_val.setRange(0.1, 100000.0)
        self.sp_val.setDecimals(1)
        self.sp_val.setValue(float(getattr(settings, "fit_value", 100.0) or 100.0))
        row.addWidget(self.cb_mode)
        row.addWidget(self.sp_val)
        row.addStretch(1)
        lay.addLayout(row)
        # Endformat: B × H, Ausgangsformat, Einpassen/Füllen, Ausrichtung
        from .fitpage import ALIGN
        self.fmt_box = QWidget()
        fg = QGridLayout(self.fmt_box)
        fg.setContentsMargins(0, 0, 0, 0)
        self.cb_keep = QCheckBox("Ausgangsformat beibehalten")
        self.cb_keep.setToolTip("Endformat = bisherige Seitengröße – bei mehreren markierten Seiten jede in ihrer eigenen Größe")
        self.cb_keep.setChecked(bool(getattr(settings, "fit_fmt_keep", True)))
        self.sp_fw, self.sp_fh = QDoubleSpinBox(), QDoubleSpinBox()
        for sp, txt, v in ((self.sp_fw, " mm breit", getattr(settings, "fit_fmt_w", 594.0)),
                           (self.sp_fh, " mm hoch", getattr(settings, "fit_fmt_h", 420.0))):
            sp.setRange(1.0, 100000.0)
            sp.setDecimals(1)
            sp.setSuffix(txt)
            sp.setValue(float(v or 100.0))
        self.cb_fill = QComboBox()
        self.cb_fill.addItem("Einpassen – ganzes Motiv, Rand mindestens wie angegeben", "")
        self.cb_fill.addItem("Füllen – Rand wird schmaler: ganzes Motiv, Überstand geht vom Rand ab", "shrink")
        self.cb_fill.addItem("Füllen – Motiv wird beschnitten: Rand genau, Überstand wird abgeschnitten", "crop")
        ff = getattr(settings, "fit_fill", "")
        ff = "crop" if ff is True else (ff if ff in ("shrink", "crop") else "")
        self.cb_fill.setCurrentIndex(max(0, self.cb_fill.findData(ff)))
        self.cb_fill.setToolTip("Einpassen: der übrige Platz geht nach der Ausrichtung zusätzlich in den Rand.\n"
                                "Rand wird schmaler: das Motiv füllt die Fläche, der Rand auf der Gegenseite der Ausrichtung\n"
                                "wird um den Überstand schmaler (z. B. oben 7, unten 2,9 mm) – nichts wird abgeschnitten.\n"
                                "Motiv wird beschnitten: Rand überall genau, der Überstand des Motivs fällt weg.")
        self.cb_align = QComboBox()
        for lab, _ax, _ay in ALIGN:
            self.cb_align.addItem(lab)
        self.cb_align.setCurrentIndex(min(8, max(0, int(getattr(settings, "fit_align", 4)))))
        self.cb_align.setToolTip("Einpassen: wohin das Motiv rückt (der übrige Platz geht auf die Gegenseite in den Rand).\n"
                                 "Rand wird schmaler: auf welcher Seite der Rand genau bleibt (die Gegenseite wird schmaler).\n"
                                 "Motiv wird beschnitten: welcher Teil des Motivs stehen bleibt (der Überstand fällt auf der Gegenseite weg).")
        fg.addWidget(QLabel("Endformat:"), 0, 0)
        fg.addWidget(self.cb_keep, 0, 1, 1, 2)
        fg.addWidget(self.sp_fw, 1, 1)
        fg.addWidget(self.sp_fh, 1, 2)
        fg.addWidget(QLabel("Motiv:"), 2, 0)
        fg.addWidget(self.cb_fill, 2, 1, 1, 3)
        fg.addWidget(QLabel("Ausrichtung:"), 3, 0)
        fg.addWidget(self.cb_align, 3, 1)
        fg.setColumnStretch(3, 1)
        lay.addWidget(self.fmt_box)
        g = QGridLayout()
        self.lbl_rand = QLabel("Rand (mm):")
        g.addWidget(self.lbl_rand, 0, 0)
        self.sp_m = {}
        mm = list(getattr(settings, "fit_margins", [0, 0, 0, 0]) or [0, 0, 0, 0]) + [0, 0, 0, 0]
        for i, (key, txt, r_, c_) in enumerate((("t", "oben", 0, 2), ("l", "links", 1, 1), ("r", "rechts", 1, 3),
                                                ("b", "unten", 2, 2))):
            sp = QDoubleSpinBox()
            sp.setRange(-200.0, 1000.0)       # negativ: Endformat im Motiv, Überstand bleibt Beschnitt (seit 1.9.12)
            sp.setDecimals(1)
            sp.setSuffix(f" mm {txt}")
            sp.setToolTip(_NEG_MARGIN_TIP)
            self.sp_m[key] = sp
            g.addWidget(sp, r_, c_)
        for key, v in zip(("t", "b", "l", "r"), mm[:4]):
            self.sp_m[key].setValue(float(v))
        self._entered = {k: self.sp_m[k].value() for k in ("t", "b", "l", "r")}   # Eingabe (Grundlage der Rechnung)
        self._computed = set()              # Seiten, deren Feld gerade den berechneten Rand zeigt
        self._side = {"t": "oben", "b": "unten", "l": "links", "r": "rechts"}
        self.cb_link = QCheckBox("alle gleich")
        self.cb_link.setChecked(bool(getattr(settings, "fit_link", True)))
        g.addWidget(self.cb_link, 1, 2, Qt.AlignCenter)
        lay.addLayout(g)
        self.lbl = QLabel("")
        self.lbl.setObjectName("muted")
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset)
        bb.button(QDialogButtonBox.Ok).setText("Anwenden")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        b_reset = bb.button(QDialogButtonBox.Reset)
        b_reset.setText("Zurücksetzen")
        b_reset.setToolTip("Alle Felder auf die Grundeinstellung: auf den Inhalt zuschneiden, Hintergrund ignorieren,\n"
                           "Größe unverändert, Ränder 0 mm (alle gleich), kein weißer Rand, Endformat = Ausgangsformat\n"
                           "(Einpassen, Mitte), Überfüllung aus (2 mm). Gespeichert wird erst mit „Anwenden“.")
        b_reset.clicked.connect(self.reset_defaults)
        self._bb = bb
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._sync = False
        for sp in self.sp_m.values():
            sp.valueChanged.connect(lambda v, sp=sp: self._margin_changed(sp, v))
        self.cb_link.toggled.connect(lambda on: on and self._margin_changed(self.sp_m["t"], self.sp_m["t"].value()))
        self.cb_mode.currentIndexChanged.connect(self._mode_changed)
        for w in (self.cb_crop, self.cb_bg, self.cb_white):
            w.toggled.connect(lambda _on: self._update())
        self.sp_val.valueChanged.connect(lambda _v: self._update())
        for w in (self.cb_crop, self.cb_bg):
            w.toggled.connect(lambda _on: self._fill_value())
        self.cb_keep.toggled.connect(lambda _on: self._keep_changed())
        for sp in (self.sp_fw, self.sp_fh):
            sp.valueChanged.connect(lambda _v: self._update())
        for w in (self.cb_fill, self.cb_align):
            w.currentIndexChanged.connect(lambda _i: self._update())
        self._keep_changed(update=False)
        self._mode_changed()

    def reset_defaults(self):
        """„Zurücksetzen“: alle Felder auf die Vorgaben aus settings.py (gespeichert wird erst mit „Anwenden“)."""
        from .settings import Settings
        d = Settings()
        widgets = [self.cb_crop, self.cb_bg, self.cb_white, self.cb_bleed, self.sp_bleed, self.cb_img, self.cb_mode, self.sp_val,
                   self.cb_keep, self.sp_fw, self.sp_fh, self.cb_fill, self.cb_align, self.cb_link,
                   *self.sp_m.values()]
        for w in widgets:
            w.blockSignals(True)
        try:
            if not self.rect:
                self.cb_crop.setChecked(bool(d.fit_crop))
                self.cb_bg.setChecked(bool(d.fit_bg))
            self.cb_white.setChecked(bool(d.fit_white))
            self.cb_bleed.setChecked(bool(d.fit_bleed_on))
            self.sp_bleed.setValue(float(d.fit_bleed))
            self.sp_bleed.setEnabled(self.cb_bleed.isChecked())
            self.cb_img.setCurrentIndex(1 if d.img_bleed == "mirror" else 0)
            self.cb_img.setEnabled(self.cb_bleed.isChecked())
            self.cb_meth.setCurrentIndex(max(0, self.cb_meth.findData(getattr(d, "bleed_raster", "auto"))))
            self.cb_meth.setEnabled(self.cb_bleed.isChecked())
            self.cb_mode.setCurrentIndex(max(0, self.cb_mode.findData(d.fit_mode)))
            self.sp_val.setValue(float(d.fit_value))
            self.cb_keep.setChecked(bool(d.fit_fmt_keep))
            self.sp_fw.setValue(float(d.fit_fmt_w))
            self.sp_fh.setValue(float(d.fit_fmt_h))
            self.cb_fill.setCurrentIndex(max(0, self.cb_fill.findData(d.fit_fill or "")))
            self.cb_align.setCurrentIndex(int(d.fit_align))
            self.cb_link.setChecked(bool(d.fit_link))
            for k, v in zip(("t", "b", "l", "r"), list(d.fit_margins) + [0, 0, 0, 0]):
                self.sp_m[k].setValue(float(v))
                self._entered[k] = float(v)
            self._computed = set()
        finally:
            for w in widgets:
                w.blockSignals(False)
        self._keep_changed(update=False)
        self._mode_changed()

    def _keep_changed(self, update=True):
        keep = self.cb_keep.isChecked()
        self.sp_fw.setEnabled(not keep)
        self.sp_fh.setEnabled(not keep)
        if keep and self.page_size is not None:
            try:
                w, h = self.page_size()
                for sp, v in ((self.sp_fw, w), (self.sp_fh, h)):
                    sp.blockSignals(True)
                    sp.setValue(round(v, 1))
                    sp.blockSignals(False)
            except Exception:
                pass
        if update:
            self._update()

    def _margin_changed(self, sp, v):
        if self._sync:
            return
        k = next((key for key, o in self.sp_m.items() if o is sp), None)
        if k is None or k in self._computed:
            return
        self._entered[k] = v
        if self.cb_link.isChecked():
            self._sync = True
            for o_key, o in self.sp_m.items():
                if o_key != k:
                    self._entered[o_key] = v
                    if o_key not in self._computed:
                        o.setValue(v)
            self._sync = False
        self._update()

    def _show_computed(self):
        """Endformat: Ränder, die sich aus Endformat und Ausrichtung ergeben, im Feld zeigen (gesperrt); die Eingabe
        bleibt intern Grundlage der Rechnung."""
        comp = {}
        if self.cb_mode.currentData() == "format" and self.margins_fn is not None:
            try:
                actual = self.margins_fn(self.params())
                for k, a in zip(("t", "b", "l", "r"), actual):
                    if abs(float(a) - self._entered[k]) > 0.05:
                        comp[k] = float(a)
            except Exception:
                comp = {}
        self._sync = True
        for k, sp in self.sp_m.items():
            sp.blockSignals(True)
            if k in comp:
                sp.setValue(round(comp[k], 1))
                sp.setEnabled(False)
                sp.setSuffix(f" mm {self._side[k]} · berechnet")
                sp.setToolTip(f"Berechnet aus Endformat, Motiv und Ausrichtung – eingegeben "
                              f"{self._entered[k]:.1f} mm".replace(".", ","))
            else:
                if abs(sp.value() - self._entered[k]) > 1e-6:
                    sp.setValue(self._entered[k])
                sp.setEnabled(True)
                sp.setSuffix(f" mm {self._side[k]}")
                sp.setToolTip(_NEG_MARGIN_TIP)
            sp.blockSignals(False)
        self._sync = False
        self._computed = set(comp)

    def _mode_changed(self, *_a):
        mode = self.cb_mode.currentData()
        self.sp_val.setVisible(mode != "format")
        self.fmt_box.setVisible(mode == "format")
        self.sp_val.setEnabled(mode != "none")
        self.sp_val.setSuffix(" %" if mode in ("percent", "none") else " mm")
        self._fill_value()

    def _fill_value(self):
        """Wertfeld mit der aktuellen Größe vorbelegen: Prozent/unverändert 100 %, Breite bzw. Höhe des Motivs."""
        mode = self.cb_mode.currentData()
        val = 100.0
        if mode in ("width", "height") and self.motif is not None:
            try:
                w, h = self.motif(self.params())
                val = w if mode == "width" else h
            except Exception:
                val = self.sp_val.value()
        self.sp_val.blockSignals(True)
        self.sp_val.setValue(round(val, 1))
        self.sp_val.blockSignals(False)
        self._update()

    def _update(self):
        self.cb_bg.setEnabled(self.cb_crop.isChecked())
        if hasattr(self, "_entered"):
            QTimer.singleShot(0, self._show_computed)
        fmt = self.cb_mode.currentData() == "format"
        self.lbl_rand.setText("Rand (mm, mindestens):" if fmt and not self.cb_fill.currentData() else "Rand (mm):")
        if fmt and self.cb_keep.isChecked() and self.n_pages > 1:
            self.cb_keep.setText("Ausgangsformat beibehalten (jede Seite ihre eigene Größe)")
        else:
            self.cb_keep.setText("Ausgangsformat beibehalten")
        if self.preview is None:
            return
        try:
            self.lbl.setText(self.preview(self.params()))
        except Exception as e:
            self.lbl.setText(f"⚠ {e}")

    def add_preset_button(self, save):
        """330: „Als Vorgabe speichern …“ – save(FitParams, Dialog)."""
        bb = getattr(self, "_bb", None)
        if bb is None or getattr(self, "rect", None):
            return
        b = bb.addButton("Als Vorgabe speichern …", QDialogButtonBox.ActionRole)
        b.setAutoDefault(False)
        b.setToolTip("Diese Werte als Schritt „Zuschneiden und skalieren“ in einer Vorgabe speichern")
        b.clicked.connect(lambda: save(self.params(), self))

    def params(self):
        from .fitpage import FitParams
        return FitParams(self.cb_crop.isChecked() if not self.rect else False,
                         self.cb_bg.isChecked() if not self.rect else True, self.cb_mode.currentData(),
                         self.sp_val.value(), tuple(self._entered[k] for k in ("t", "b", "l", "r")),
                         self.cb_white.isChecked(), self.rect,
                         None if self.cb_keep.isChecked() else (self.sp_fw.value(), self.sp_fh.value()),
                         self.cb_fill.currentData() or "", self._align(),
                         bleed=round(self.sp_bleed.value(), 1) if self.cb_bleed.isChecked() else None,
                         bleed_mode=self.cb_img.currentData() or "edges", edge=True)

    def _align(self):
        from .fitpage import ALIGN
        _lab, ax, ay = ALIGN[max(0, self.cb_align.currentIndex())]
        return (ax, ay)

    def store(self, settings):
        p = self.params()
        if not self.rect:
            settings.fit_crop, settings.fit_bg = p.crop, p.ignore_bg
        settings.fit_mode, settings.fit_value = p.mode, p.value
        settings.fit_margins = list(p.margins)
        settings.fit_link = self.cb_link.isChecked()
        settings.fit_white = p.white
        settings.fit_fmt_keep = self.cb_keep.isChecked()
        settings.fit_fmt_w, settings.fit_fmt_h = self.sp_fw.value(), self.sp_fh.value()
        settings.fit_fill = p.fill
        settings.fit_align = self.cb_align.currentIndex()
        settings.fit_bleed_on = self.cb_bleed.isChecked()
        settings.fit_bleed = round(self.sp_bleed.value(), 1)
        if self.cb_bleed.isChecked():
            settings.img_bleed = self.cb_img.currentData() or "edges"
            m = self.cb_meth.currentData() or "auto"
            settings.bleed_raster = m
            from . import bleed as _bl
            _bl.RASTER_MODE = m
