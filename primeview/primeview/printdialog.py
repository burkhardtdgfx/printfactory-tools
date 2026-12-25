"""Eigener Druckdialog: Drucker, Papier, Seitenauswahl (inkl. markierter Seiten), Kopien,
Größe, Vorschau. Ersetzt den Windows-11-Druckdialog, der keine „Auswahl“ und keine
Vorschau für Desktop-Programme kennt. Treibereinstellungen über „Eigenschaften …“."""
import re

from PySide6.QtCore import Qt, QRectF, QSizeF, QMarginsF
from PySide6.QtGui import QColor, QPainter, QPen, QPageLayout, QPageSize
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo, QPageSetupDialog
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QComboBox, QCheckBox,
                               QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QRadioButton,
                               QButtonGroup, QLineEdit, QSpinBox, QWidget, QToolButton,
                               QSizePolicy, QGridLayout)

from .render import PdfOpener, render_pil, pil_to_qimage

MM = 25.4 / 72.0


# ---------------------------------------------------------------------------
# Seitenauswahl
# ---------------------------------------------------------------------------
def parse_range(text, n):
    """'1-3, 7, 9-' -> [0,1,2,6,8,...]; ValueError bei ungültiger Eingabe."""
    out = []
    t = text.replace(" ", "").replace(";", ",")
    if not t:
        raise ValueError("Bitte Seiten angeben, z. B. 1-3,7")
    for part in t.split(","):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)-(\d*)", part)
        if m:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else n
        elif part.isdigit():
            a = b = int(part)
        else:
            raise ValueError(f"„{part}“ ist keine gültige Angabe")
        if a < 1 or b > n or a > b:
            raise ValueError(f"„{part}“ liegt außerhalb von 1–{n}")
        out += list(range(a - 1, b))
    if not out:
        raise ValueError("Keine Seiten angegeben")
    return out


def label_pages(numbers, limit=60):
    """[1,2,3,7] -> '1–3, 7' (gekürzt)."""
    nums = sorted(set(numbers))
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(str(nums[i]) if i == j else f"{nums[i]}–{nums[j]}")
        i = j + 1
    s = ", ".join(parts)
    return s if len(s) <= limit else s[:limit - 1] + "…"


def _same_size(a, b, tol=1.0):
    """Gleiche Abmessung (mm, Toleranz) – auch wenn eine davon „Benutzerdefiniert“ heißt."""
    try:
        sa, sb = a.size(QPageSize.Millimeter), b.size(QPageSize.Millimeter)
        return abs(sa.width() - sb.width()) < tol and abs(sa.height() - sb.height()) < tol
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Platzierung einer Seite auf dem Papier (gemeinsam für Vorschau und Druck)
# ---------------------------------------------------------------------------
def place(area_w, area_h, page_w, page_h, rot, units_per_pt, scale_mode, autorotate):
    """Seite (pt) in druckbaren Bereich (beliebige Einheit) setzen.
    Gibt (rot, s, QRectF) zurück: Drehung, Maßstab Einheit/pt, Zielrechteck im Bereich."""
    w, h = page_w, page_h
    if autorotate and (w > h) != (area_w > area_h) and abs(w - h) > 1:
        # Richtung so wählen, dass eine vom Nutzer gedrehte Seite wieder aufrecht steht
        rot = (rot - 90) % 360 if rot in (90, 180) else (rot + 90) % 360
        w, h = h, w
    fit = min(area_w / w, area_h / h)
    s = {"actual": units_per_pt, "fit": fit}.get(scale_mode, min(units_per_pt, fit))
    dw, dh = w * s, h * s
    return rot, s, QRectF((area_w - dw) / 2, (area_h - dh) / 2, dw, dh)


# ---------------------------------------------------------------------------
# Vorschau
# ---------------------------------------------------------------------------
class PreviewWidget(QWidget):
    def __init__(self, dark, parent=None):
        super().__init__(parent)
        self.dark = dark
        self.setMinimumSize(300, 340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.paper = None          # (w, h) pt
        self.area = None           # QRectF druckbarer Bereich in pt (relativ zum Papier)
        self.img = None            # QImage der Seite
        self.target = None         # QRectF in pt relativ zum druckbaren Bereich
        self.note = ""

    def set_content(self, paper, area, img, target, note=""):
        self.paper, self.area, self.img, self.target, self.note = paper, area, img, target, note
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        bg = QColor(52, 54, 58) if self.dark else QColor(196, 199, 204)
        p.fillRect(self.rect(), bg)
        if not self.paper:
            p.end()
            return
        pw, ph = self.paper
        m = 16
        sc = min((self.width() - 2 * m) / pw, (self.height() - 2 * m - 18) / ph)
        ox = (self.width() - pw * sc) / 2
        oy = m
        p.fillRect(QRectF(ox + 3, oy + 3, pw * sc, ph * sc), QColor(0, 0, 0, 60))
        p.fillRect(QRectF(ox, oy, pw * sc, ph * sc), Qt.white)
        a = self.area
        ax, ay = ox + a.x() * sc, oy + a.y() * sc
        if self.img is not None and self.target is not None:
            t = self.target
            r = QRectF(ax + t.x() * sc, ay + t.y() * sc, t.width() * sc, t.height() * sc)
            p.save()
            p.setClipRect(QRectF(ax, ay, a.width() * sc, a.height() * sc))
            p.drawImage(r, self.img)
            p.restore()
            p.setPen(QPen(QColor(63, 122, 214, 220), 1.5))     # Seitenkante (blau)
            p.drawRect(r)
        pen = QPen(QColor(150, 150, 150), 1, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(ax, ay, a.width() * sc, a.height() * sc))
        p.setPen(QColor(220, 222, 226) if self.dark else QColor(40, 42, 46))
        p.drawText(QRectF(0, oy + ph * sc + 4, self.width(), 18), Qt.AlignCenter, self.note)
        p.end()


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------
class PrintDialog(QDialog):
    def __init__(self, doc, settings, icc, current, selected_uids, dark, parent=None,
                 prefer_selection=False):
        super().__init__(parent)
        self.doc, self.s, self.icc = doc, settings, icc
        self.current = current
        self.sel_uids = list(selected_uids)
        self.dark = dark
        self.opener = PdfOpener(icc, settings.prefer_output_intent)
        self._img_cache = {}
        self.preview_pos = 0
        self.setWindowTitle("Drucken")
        from .pf_style import COLORS
        c = COLORS["dark" if dark else "light"]
        # Optionsfelder und Kopien-Feld deutlich sichtbar (auch im dunklen Design)
        self.setStyleSheet(f"""
            QRadioButton::indicator {{ width: 12px; height: 12px; border-radius: 8px;
                border: 2px solid {c['muted']}; background: {c['deep']}; }}
            QRadioButton::indicator:hover {{ border-color: {c['fg']}; }}
            QRadioButton::indicator:checked {{ border: 2px solid {c['accent']};
                background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                    stop:0 {c['accent']}, stop:0.55 {c['accent']}, stop:0.62 {c['deep']},
                    stop:1 {c['deep']}); }}
            QRadioButton::indicator:disabled {{ border-color: {c['border']}; }}
            QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
            QSpinBox::up-arrow, QSpinBox::down-arrow {{ image: none; width: 0; height: 0; }}
            QSpinBox {{ padding-right: 8px; }}
        """)
        self.printer = QPrinter(QPrinter.HighResolution)

        root = QHBoxLayout(self)
        left = QVBoxLayout()
        root.addLayout(left, 0)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        left.addLayout(form)

        # Drucker
        self.cb_printer = QComboBox()
        names = QPrinterInfo.availablePrinterNames()
        self.cb_printer.addItems(names)
        want = settings.last_printer if settings.last_printer in names else \
            QPrinterInfo.defaultPrinterName()
        if want in names:
            self.cb_printer.setCurrentText(want)
        self.cb_printer.setMinimumWidth(260)
        prow = QHBoxLayout()
        prow.addWidget(self.cb_printer, 1)
        self.btn_props = QPushButton("Eigenschaften …")
        self.btn_props.setToolTip("Einstellungen des Druckertreibers: Papier, Fach, Qualität …")
        self.btn_props.clicked.connect(self._properties)
        prow.addWidget(self.btn_props)
        form.addRow("Drucker:", prow)

        self.cb_paper = QComboBox()
        form.addRow("Papier:", self.cb_paper)
        self.cb_orient = QComboBox()
        self.cb_orient.addItem("Hochformat", QPageLayout.Portrait)
        self.cb_orient.addItem("Querformat", QPageLayout.Landscape)
        form.addRow("Ausrichtung:", self.cb_orient)

        # Seiten
        n = len(doc.pages)
        self.grp = QButtonGroup(self)
        box = QGridLayout()
        box.setHorizontalSpacing(8)
        self.rb_all = QRadioButton(f"Alle Seiten – {n} Seiten")
        cref = doc.pages[current]
        self.rb_cur = QRadioButton(f"Aktuelle Seite – Seite {doc.page_text(cref, current + 1)}")
        sel_nums = [doc.find(u) + 1 for u in self.sel_uids]
        sel_nums = sorted(x for x in sel_nums if x > 0)
        self.sel_nums = sel_nums
        if not sel_nums:
            t = "Markierte Seiten – keine markiert"
        elif len(sel_nums) == 1:
            k = sel_nums[0]
            t = f"Markierte Seiten – Seite {doc.page_text(doc.pages[k - 1], k)}"
        else:
            t = f"Markierte Seiten – {len(sel_nums)} Seiten: {label_pages(sel_nums, 40)}"
        self.rb_sel = QRadioButton(t)
        self.rb_sel.setEnabled(bool(sel_nums))
        self.rb_rng = QRadioButton("Bereich:")
        self.ed_rng = QLineEdit()
        self.ed_rng.setPlaceholderText("z. B. 1-3,7")
        self.ed_rng.textEdited.connect(lambda _t: self.rb_rng.setChecked(True))
        for k, rb in enumerate((self.rb_all, self.rb_cur, self.rb_sel)):
            self.grp.addButton(rb, k)
            box.addWidget(rb, k, 0, 1, 2)
        self.grp.addButton(self.rb_rng, 3)
        box.addWidget(self.rb_rng, 3, 0)
        box.addWidget(self.ed_rng, 3, 1)
        form.addRow("Seiten:", self._wrap(box))
        if sel_nums and (prefer_selection or len(sel_nums) > 1):
            self.rb_sel.setChecked(True)
        else:
            self.rb_all.setChecked(True)
        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("muted")
        self.lbl_count.setWordWrap(True)
        form.addRow("", self.lbl_count)

        crow = QHBoxLayout()
        self.sp_copies = QSpinBox()
        self.sp_copies.setRange(1, 999)
        self.sp_copies.setValue(1)
        self.sp_copies.setFixedWidth(64)
        self.sp_copies.setAlignment(Qt.AlignCenter)
        b_minus, b_plus = QToolButton(), QToolButton()
        b_minus.setText("−")
        b_plus.setText("+")
        b_minus.clicked.connect(lambda: self.sp_copies.stepBy(-1))
        b_plus.clicked.connect(lambda: self.sp_copies.stepBy(1))
        crow.addWidget(b_minus)
        crow.addWidget(self.sp_copies)
        crow.addWidget(b_plus)
        crow.addSpacing(8)
        self.ck_collate = QCheckBox("Sortieren")
        self.ck_collate.setChecked(True)
        crow.addWidget(self.ck_collate)
        crow.addStretch(1)
        form.addRow("Kopien:", crow)

        self.cb_scale = QComboBox()
        for k, t in (("shrink", "Übergroße Seiten verkleinern"), ("fit", "Auf Papier einpassen"),
                     ("actual", "Tatsächliche Größe")):
            self.cb_scale.addItem(t, k)
        self.cb_scale.setCurrentIndex(max(0, self.cb_scale.findData(settings.print_scale)))
        form.addRow("Größe:", self.cb_scale)
        self.cb_box = QComboBox()
        self.cb_box.addItem("Endformat (TrimBox)", "trim")
        self.cb_box.addItem("Ganze Seite (MediaBox)", "media")
        self.cb_box.setCurrentIndex(max(0, self.cb_box.findData(settings.print_box)))
        self.cb_box.setToolTip("Endformat: auf die TrimBox beschnitten (ohne TrimBox die CropBox)\n"
                               "Ganze Seite: MediaBox mit Beschnitt und Marken")
        form.addRow("Seitenformat:", self.cb_box)
        self.ck_rot = QCheckBox("Seiten automatisch drehen (an Hoch-/Querformat anpassen)")
        self.ck_rot.setChecked(settings.print_autorotate)
        form.addRow("", self.ck_rot)
        hint = QLabel("Die Seiten werden mit bis zu 300 dpi gerastert und in sRGB an den "
                      "Druckertreiber gegeben – für Büro- und Kontrolldrucke.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        hint.setMaximumWidth(420)
        left.addWidget(hint)
        left.addStretch(1)
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText("Drucken")
        self.bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        self.bb.accepted.connect(self._accept)
        self.bb.rejected.connect(self.reject)
        left.addWidget(self.bb)

        # Vorschau
        right = QVBoxLayout()
        root.addLayout(right, 1)
        self.preview = PreviewWidget(dark)
        self.preview.setToolTip("Weiß: Papier · gestrichelt: druckbarer Bereich des Druckers · "
                                "blaue Linie: Kante der PDF-Seite")
        right.addWidget(self.preview, 1)
        nav = QHBoxLayout()
        nav.addStretch(1)
        self.b_prev = QToolButton()
        self.b_prev.setText("◀")
        self.b_prev.clicked.connect(lambda: self._step(-1))
        nav.addWidget(self.b_prev)
        self.lbl_pos = QLabel("")
        self.lbl_pos.setMinimumWidth(110)
        self.lbl_pos.setAlignment(Qt.AlignCenter)
        nav.addWidget(self.lbl_pos)
        self.b_next = QToolButton()
        self.b_next.setText("▶")
        self.b_next.clicked.connect(lambda: self._step(1))
        nav.addWidget(self.b_next)
        nav.addStretch(1)
        right.addLayout(nav)

        # Signale
        self.cb_printer.currentTextChanged.connect(self._on_printer)
        self.cb_paper.currentIndexChanged.connect(self._on_layout)
        self.cb_orient.currentIndexChanged.connect(self._on_layout)
        self.grp.idToggled.connect(lambda _i, on: on and self._update())
        self.ed_rng.textChanged.connect(lambda _t: self._update())
        self.cb_scale.currentIndexChanged.connect(lambda _i: self._update())
        self.cb_box.currentIndexChanged.connect(lambda _i: self._update())
        self.ck_rot.toggled.connect(lambda _b: self._update())
        self.resize(1000, 640)
        self._on_printer(self.cb_printer.currentText())

    @staticmethod
    def _wrap(layout):
        w = QWidget()
        layout.setContentsMargins(0, 0, 0, 0)
        w.setLayout(layout)
        return w

    # ------------------------------------------------------------------
    def _on_printer(self, name):
        if name:
            self.printer.setPrinterName(name)
        self._fill_papers()
        self._sync_orient_from_printer()
        self._update()

    def _fill_papers(self):
        self.cb_paper.blockSignals(True)
        self.cb_paper.clear()
        info = QPrinterInfo.printerInfo(self.printer.printerName())
        sizes = list(info.supportedPageSizes()) if not info.isNull() else []
        cur = self.printer.pageLayout().pageSize()
        if not sizes:
            sizes = [cur]
        # Standardgrößen zuerst, benutzerdefinierte ans Ende
        sizes.sort(key=lambda ps: ps.id() == QPageSize.Custom)
        sel = None
        for i, ps in enumerate(sizes):
            sz = ps.size(QPageSize.Millimeter)
            self.cb_paper.addItem(f"{ps.name()}  ({sz.width():.0f} × {sz.height():.0f} mm)", ps)
            if sel is None and _same_size(ps, cur):
                sel = i
        sel = sel or 0
        ps = self.cb_paper.itemData(sel)
        if ps is not None and not ps.isEquivalentTo(cur):
            self.printer.setPageSize(ps)      # gleich große Standardgröße statt „Benutzerdef.“
        self.cb_paper.setCurrentIndex(sel)
        self.cb_paper.setEnabled(self.cb_paper.count() > 0)
        self.cb_paper.blockSignals(False)

    def _sync_orient_from_printer(self):
        self.cb_orient.blockSignals(True)
        o = self.printer.pageLayout().orientation()
        self.cb_orient.setCurrentIndex(max(0, self.cb_orient.findData(o)))
        self.cb_orient.blockSignals(False)

    def _on_layout(self, _i=None):
        ps = self.cb_paper.currentData()
        if ps is not None:
            self.printer.setPageSize(ps)
        self.printer.setPageOrientation(self.cb_orient.currentData())
        self._update()

    def _properties(self):
        """Treibereinstellungen (Windows: Seite einrichten → Drucker → Eigenschaften)."""
        dlg = QPageSetupDialog(self.printer, self)
        dlg.setWindowTitle("Seite einrichten / Druckereigenschaften")
        if dlg.exec() == QDialog.Accepted:
            name = self.printer.printerName()
            if name and name != self.cb_printer.currentText():
                self.cb_printer.blockSignals(True)
                self.cb_printer.setCurrentText(name)
                self.cb_printer.blockSignals(False)
                self._fill_papers()
            else:
                # Papierliste auf die vom Treiber gewählte Größe setzen
                cur = self.printer.pageLayout().pageSize()
                for i in range(self.cb_paper.count()):
                    if _same_size(self.cb_paper.itemData(i), cur):
                        self.cb_paper.blockSignals(True)
                        self.cb_paper.setCurrentIndex(i)
                        self.cb_paper.blockSignals(False)
                        break
            self._sync_orient_from_printer()
            self._update()

    # ------------------------------------------------------------------
    def refs(self):
        """Zu druckende PageRefs oder ValueError."""
        pages = self.doc.pages
        b = self.grp.checkedId()
        if b == 1:
            return [pages[self.current]]
        if b == 2:
            sel = set(self.sel_uids)
            return [r for r in pages if r.uid in sel]
        if b == 3:
            return [pages[i] for i in parse_range(self.ed_rng.text(), len(pages))]
        return list(pages)

    def _update(self):
        ok = True
        try:
            refs = self.refs()
            nums = [self.doc.pages.index(r) + 1 for r in refs]
            self.lbl_count.setText(f"Gedruckt werden {len(refs)} Seite(n): {label_pages(nums)}")
            self.lbl_count.setStyleSheet("")
        except ValueError as e:
            refs = []
            ok = False
            self.lbl_count.setText(str(e))
            self.lbl_count.setStyleSheet("color: #e5534b;")
        self.bb.button(QDialogButtonBox.Ok).setEnabled(ok and bool(refs) and
                                                      bool(self.cb_printer.currentText()))
        self._refs = refs
        self.preview_pos = min(self.preview_pos, max(0, len(refs) - 1))
        self._draw_preview()

    def _step(self, d):
        if self._refs:
            self.preview_pos = max(0, min(len(self._refs) - 1, self.preview_pos + d))
            self._draw_preview()

    def _draw_preview(self):
        refs = self._refs
        n = len(refs)
        self.b_prev.setEnabled(self.preview_pos > 0)
        self.b_next.setEnabled(self.preview_pos < n - 1)
        lay = self.printer.pageLayout()
        full = lay.fullRect(QPageLayout.Point)
        paint = lay.paintRect(QPageLayout.Point)
        paper = (full.width(), full.height())
        if not n:
            self.lbl_pos.setText("–")
            self.preview.set_content(paper, paint, None, None, "")
            return
        ref = refs[self.preview_pos]
        pos = self.doc.pages.index(ref) + 1
        self.lbl_pos.setText(f"{self.preview_pos + 1} / {n}  ·  Seite {self.doc.page_text(ref, pos)}")
        box = self.cb_box.currentData()
        w, h = self.doc.size(ref, box)
        rot, s, target = place(paint.width(), paint.height(), w, h, ref.rot, 1.0,
                               self.cb_scale.currentData(), self.ck_rot.isChecked())
        key = (ref.uid, rot, box, self.doc.spot, self.doc.gen)
        img = self._img_cache.get(key)
        if img is None:
            try:
                rs = min(2.0, 700.0 / max(w, h))
                img = pil_to_qimage(render_pil(self.opener, self.doc.sources[ref.src].view_path,
                                               ref.index, rot, rs, box=box,
                                               spot=self.doc.spot))
            except Exception:
                img = None
            self._img_cache[key] = img
        pct = s * 100.0
        clip = target.width() > paint.width() + 0.5 or target.height() > paint.height() + 0.5
        pname = self.cb_paper.currentText().split("  (")[0] or "Papier"
        note = (f"Papier {pname} {full.width() * MM:.0f} × {full.height() * MM:.0f} mm  ·  "
                f"{'Ganze Seite' if box == 'media' else 'Endformat'} {w * MM:.0f} × {h * MM:.0f} mm"
                f"  ·  Maßstab {pct:.0f} %"
                + ("  ·  wird abgeschnitten" if clip else ""))
        self.preview.set_content(paper, paint, img, target, note)

    # ------------------------------------------------------------------
    def _accept(self):
        try:
            refs = self.refs()
        except ValueError:
            return
        if not refs:
            return
        self.printer.setCopyCount(self.sp_copies.value())
        self.printer.setCollateCopies(self.ck_collate.isChecked())
        self.result_refs = refs
        s = self.s
        s.last_printer = self.cb_printer.currentText()
        s.print_scale = self.cb_scale.currentData()
        s.print_autorotate = self.ck_rot.isChecked()
        s.print_box = self.cb_box.currentData()
        s.save()
        self.accept()

    def done(self, r):
        try:
            self.opener.close()
        except Exception:
            pass
        super().done(r)
