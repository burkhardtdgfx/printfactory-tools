"""Dialog „Bild hochrechnen …“ (Punkt 101, seit 1.9.0)."""
from PySide6.QtCore import Qt, QTimer, Signal, QRectF
from PySide6.QtGui import QImage, QPixmap, QPainter, QPen, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox, QDoubleSpinBox,
                               QPushButton, QDialogButtonBox, QTreeWidget, QTreeWidgetItem, QHeaderView, QScrollArea,
                               QWidget, QApplication, QSizePolicy, QCheckBox)

from . import upscale


def _pix(arr):
    import numpy as np
    a = np.ascontiguousarray(arr)
    h, w = a.shape[:2]
    qi = QImage(a.data, w, h, w * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qi)


class CropPicker(QLabel):
    """Übersicht des Bildes mit dem Rahmen des Vorschauausschnitts (Punkt 108): Klicken/Ziehen setzt die Position. Seit
    1.9.11 (133) optional nur ein Teil des Bildes (view = sichtbarer Ausschnitt, 0–1); center bleibt in Anteilen des
    ganzen Bildes."""
    moved = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(200, 150)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip("Klicken oder ziehen: Ausschnitt der Vorschau wählen")
        self._pm = None
        self._wh = (1, 1)
        self._share = (0.1, 0.1)
        self.view = (0.0, 0.0, 1.0, 1.0)
        self.center = (0.5, 0.5)
        self.fit = False                 # True: Bild in die verfügbare Fläche einpassen (Körnung, 136)

    def set_image(self, rgb, w, h, size, view=None):
        self._pm = _pix(rgb)
        self._wh = (max(1, w), max(1, h))
        self._share = (min(1.0, size / float(self._wh[0])), min(1.0, size / float(self._wh[1])))
        v = view if view and view[2] > view[0] and view[3] > view[1] else (0.0, 0.0, 1.0, 1.0)
        self.view = tuple(float(t) for t in v[:4])
        self.set_center(self.center)
        self.update()

    def _clamp(self, c):
        u0, v0, u1, v1 = self.view
        sw, sh = self._share
        cx = min(max(c[0], u0 + sw / 2), u1 - sw / 2) if u1 - u0 > sw else (u0 + u1) / 2
        cy = min(max(c[1], v0 + sh / 2), v1 - sh / 2) if v1 - v0 > sh else (v0 + v1) / 2
        return (min(1.0, max(0.0, cx)), min(1.0, max(0.0, cy)))

    def set_center(self, c):
        self.center = self._clamp(c)
        self.update()

    def _img_rect(self):
        if self._pm is None:
            return QRectF()
        pw, ph = self._pm.width(), self._pm.height()
        if self.fit:
            f = min((self.width() - 4) / max(1.0, pw), (self.height() - 4) / max(1.0, ph), 3.0)
            pw, ph = pw * f, ph * f
        return QRectF((self.width() - pw) / 2.0, (self.height() - ph) / 2.0, pw, ph)

    def paintEvent(self, e):
        if self._pm is None:
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = self._img_rect()
        p.drawPixmap(r, self._pm, QRectF(0, 0, self._pm.width(), self._pm.height()))
        u0, v0, u1, v1 = self.view
        sw, sh = self._share[0] / (u1 - u0), self._share[1] / (v1 - v0)
        cx, cy = self.center
        lx, ly = (cx - u0) / (u1 - u0), (cy - v0) / (v1 - v0)
        fr = QRectF(r.left() + (lx - sw / 2) * r.width(), r.top() + (ly - sh / 2) * r.height(),
                    max(4.0, min(1.0, sw) * r.width()), max(4.0, min(1.0, sh) * r.height()))
        p.setPen(QPen(QColor(255, 255, 255), 3))
        p.drawRect(fr)
        p.setPen(QPen(QColor(0, 120, 255), 1.5))
        p.drawRect(fr)
        p.end()

    def _set_from(self, pos):
        r = self._img_rect()
        if r.isEmpty():
            return
        u0, v0, u1, v1 = self.view
        lx, ly = (pos.x() - r.left()) / r.width(), (pos.y() - r.top()) / r.height()
        self.set_center((u0 + lx * (u1 - u0), v0 + ly * (v1 - v0)))

    def mousePressEvent(self, e):
        self._set_from(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._set_from(e.position())

    def mouseReleaseEvent(self, e):
        self._set_from(e.position())
        self.moved.emit(*self.center)


class UpscaleDialog(QDialog):
    """items: [dict(idx, info (upscale.Info), ppi (x, y))]; preview(Eintrag, Faktor, Optionen) -> (vorher, nachher,
    Hinweis) als RGB-Arrays."""

    def __init__(self, items, settings, exe, preview, parent=None, thumb=None):
        super().__init__(parent)
        self.setWindowTitle("Bild hochrechnen")
        self.items, self.preview_fn, self.exe = items, preview, exe
        self.thumb_fn = thumb
        self._centers = {}            # Ausschnitt je Bild (solange der Dialog offen ist)
        self._thumbs = {}
        self.models = upscale.available_models(exe) if exe else []
        lay = QVBoxLayout(self)
        info = QLabel("Das Bild wird mit mehr Pixeln in gleicher Lage und Größe ersetzt (effektive Auflösung auf der "
                      "Seite).\nFarbraum, Profil und Transparenz bleiben. Bilder, die die Ziel-Auflösung schon haben, "
                      "werden übersprungen. Strg+Z nimmt es zurück.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels(["Bild", "Pixel / Farbraum", "Auflösung", "neu"])
        h = self.tree.header()
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (0, 2, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tree.setMinimumHeight(min(200, 50 + 24 * len(items)))
        lay.addWidget(self.tree)
        g = QGridLayout()
        g.addWidget(QLabel("Ziel-Auflösung:"), 0, 0)
        self.sp_ppi = QDoubleSpinBox()
        self.sp_ppi.setRange(30, 1200)
        self.sp_ppi.setDecimals(0)
        self.sp_ppi.setSuffix(" ppi")
        self.sp_ppi.setValue(float(getattr(settings, "up_ppi", 150.0) or 150.0))
        g.addWidget(self.sp_ppi, 0, 1)
        g.addWidget(QLabel("Verfahren:"), 1, 0)
        self.cb_method = QComboBox()
        self.cb_method.addItem("Klassisch (Lanczos + Schärfen)", upscale.CLASSIC)
        self.cb_method.addItem("KI (Real-ESRGAN)", upscale.AI)
        if not self.models:
            it = self.cb_method.model().item(1)
            it.setEnabled(False)
            self.cb_method.setItemText(1, "KI (Real-ESRGAN) – " + ("Programm nicht gefunden (Einstellungen)"
                                                                    if not exe else "keine Modelle gefunden"))
        self.cb_method.setCurrentIndex(1 if (getattr(settings, "up_method", "") == upscale.AI and self.models) else 0)
        g.addWidget(self.cb_method, 1, 1)
        g.addWidget(QLabel("KI-Modell:"), 2, 0)
        self.cb_model = QComboBox()
        for k, t in self.models:
            self.cb_model.addItem(t, k)
            self.cb_model.setItemData(self.cb_model.count() - 1, upscale.model_hint(k), Qt.ToolTipRole)
        i = self.cb_model.findData(getattr(settings, "up_model", ""))
        if i >= 0:
            self.cb_model.setCurrentIndex(i)
        g.addWidget(self.cb_model, 2, 1)
        g.addWidget(QLabel("Schärfen:"), 3, 0)
        self.cb_sharp = QComboBox()
        for k, t in upscale.SHARPEN:
            self.cb_sharp.addItem(t, k)
        i = self.cb_sharp.findData(int(getattr(settings, "up_sharpen", 1)))
        self.cb_sharp.setCurrentIndex(max(0, i))
        g.addWidget(self.cb_sharp, 3, 1)
        g.addWidget(QLabel("JPEG-Bilder:"), 4, 0)
        self.cb_jpeg = QComboBox()
        self.cb_jpeg.addItem("wieder als JPEG (Qualität 95)", upscale.JPEG_KEEP)
        self.cb_jpeg.addItem("verlustfrei (Flate, größere Datei)", upscale.JPEG_LOSSLESS)
        i = self.cb_jpeg.findData(getattr(settings, "up_jpeg", upscale.JPEG_KEEP))
        self.cb_jpeg.setCurrentIndex(max(0, i))
        self.cb_jpeg.setToolTip("CMYK-JPEGs werden immer verlustfrei gespeichert.")
        self.cb_jpeg.setEnabled(any(e["info"].jpeg for e in items))
        g.addWidget(self.cb_jpeg, 4, 1)
        self.lbl_hint = QLabel("")
        self.lbl_hint.setObjectName("muted")
        self.lbl_hint.setWordWrap(True)
        g.addWidget(self.lbl_hint, 0, 2, 5, 1)
        g.setColumnStretch(2, 1)
        lay.addLayout(g)
        # beschnittene Bilder (130): nur den sichtbaren Ausschnitt rechnen, Seite auf den Ausschnitt zuschneiden
        ncrop = sum(1 for e in items if e.get("box"))
        self.cb_crop = QCheckBox("Nur den sichtbaren Ausschnitt hochrechnen (verdeckter Teil des Bildes entfällt)")
        self.cb_crop.setChecked(bool(getattr(settings, "up_crop", True)))
        self.cb_crop.setToolTip("Bei beschnittenen Bildern (Clip, Bildrahmen) wird nur der sichtbare Teil plus 2 % "
                                "Reserve hochgerechnet – schneller und kleinere Datei. Lage und Beschneidung bleiben "
                                "gleich; der verdeckte Teil des Bildes ist danach nicht mehr in der Datei (Strg+Z).")
        self._has_crop = ncrop > 0
        self._one_vis = sum(1 for e in items if e.get("vis")) == 1
        self.cb_crop.setVisible(self._has_crop)
        self.cb_crop.toggled.connect(lambda _on: self._fill())
        lay.addWidget(self.cb_crop)
        self.cb_page = QCheckBox("Danach die Seite auf den Bildausschnitt zuschneiden (neues Endformat)")
        self.cb_page.setChecked(False)
        self.cb_page.setToolTip("Seite = sichtbarer Bildrahmen (wie „Beschneiden“ – Objekte außerhalb werden entfernt). "
                                "Auch ohne Hochrechnen über Rechtsklick › „Seite auf Bildausschnitt zuschneiden“.")
        self.cb_page.setVisible(self._one_vis)
        lay.addWidget(self.cb_page)
        pv = QHBoxLayout()
        self.b_prev = QPushButton("Vorschau (100 %)")
        self.b_prev.setToolTip("Ausschnitt des markierten Bildes in Zielauflösung (Position in der Übersicht rechts "
                               "wählen): links pixelweise vergrößert (vorher), rechts mit dem gewählten Verfahren.\n"
                               "Ohne Farbmanagement.")
        self.b_prev.clicked.connect(self._preview)
        pv.addWidget(self.b_prev)
        self.lbl_pnote = QLabel("")
        self.lbl_pnote.setObjectName("muted")
        pv.addWidget(self.lbl_pnote, 1)
        lay.addLayout(pv)
        imgs = QHBoxLayout()
        self.picker = CropPicker()
        self.picker.fit = True              # Übersicht immer ganz (eingepasst) zeigen
        self.picker.moved.connect(self._picked)
        pbox = QVBoxLayout()
        pc = QLabel("Ausschnitt")
        pc.setAlignment(Qt.AlignCenter)
        pbox.addWidget(pc)
        pbox.addWidget(self.picker, 1)
        imgs.addLayout(pbox)
        self.im_before, self.im_after = QLabel(), QLabel()
        for t, lab in (("vorher", self.im_before), ("nachher", self.im_after)):
            box = QVBoxLayout()
            cap = QLabel(t)
            cap.setAlignment(Qt.AlignCenter)
            box.addWidget(cap)
            sa = QScrollArea()
            sa.setWidget(lab)
            sa.setWidgetResizable(False)
            sa.setAlignment(Qt.AlignCenter)
            sa.setMinimumSize(300, 260)
            sa.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            lab.setAlignment(Qt.AlignCenter)
            box.addWidget(sa, 1)
            imgs.addLayout(box, 1)
        lay.addLayout(imgs, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_ok = bb.button(QDialogButtonBox.Ok)
        self.b_ok.setText("Hochrechnen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.sp_ppi.valueChanged.connect(lambda _v: self._fill())
        self.cb_method.currentIndexChanged.connect(lambda _i: self._sync())
        self.cb_model.currentIndexChanged.connect(lambda _i: (self._sync(), self.method() == upscale.AI
                                                              and self._timer.start(700)))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._preview)
        self._fill()
        self._sync()
        self.tree.currentItemChanged.connect(lambda *_a: self._show_thumb())
        if self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.resize(1020, 720)
        # _fill() hat das erste Bild schon gewählt – currentItemChanged kommt dann nicht mehr: Übersicht selbst laden
        QTimer.singleShot(0, self._show_thumb)

    # ------------------------------------------------------------------
    def _fill(self):
        cur = self.tree.currentItem()
        cur_i = self.tree.indexOfTopLevelItem(cur) if cur is not None else 0
        self.tree.clear()
        n_do = 0
        for k, e in enumerate(self.items):
            inf, ppi = e["info"], e["ppi"]
            box = self.crop_for(e)
            w, h = (box[2] - box[0], box[3] - box[1]) if box else (inf.w, inf.h)
            ts = upscale.target_size(w, h, ppi, self.target_ppi()) if inf.ok else None
            if not inf.ok:
                new = f"– ({inf.reason})"
            elif ts is None:
                new = "– (hat die Auflösung schon)"
            else:
                new = f"{ts[0]} × {ts[1]} px" + (f" (Ausschnitt {w} × {h})" if box else "")
                n_do += 1
            it = QTreeWidgetItem([str(k + 1), inf.text(), f"{min(ppi):.0f} ppi", new])
            it.setData(0, Qt.UserRole, k)
            self.tree.addTopLevelItem(it)
        if 0 <= cur_i < self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(cur_i))
        self.b_ok.setEnabled(n_do > 0)

    def _sync(self):
        ai = self.method() == upscale.AI
        self.cb_model.setEnabled(ai and bool(self.models))
        self.cb_sharp.setEnabled(not ai)
        fams = {e["info"].family for e in self.items}
        hints = []
        if ai:
            k = self.cb_model.currentData()
            f = upscale.model_scale(k) if k else 4
            hints.append(f"Die KI rechnet {f}× (Grafikkarte über Vulkan), danach klassisch auf die Zielgröße.")
            if k:
                hints.append("Modell: " + upscale.model_hint(k) + ".")
            if "cmyk" in fams:
                hints.append("CMYK: Kanäle als zwei Bilder (C/M/Y und K) – an Kanten sind Farbsäume möglich, für "
                             "CMYK ist „Klassisch“ meist sicherer.")
            if "lab" in fams or any(e["info"].bpc == 16 for e in self.items):
                hints.append("Lab und 16-Bit-Bilder werden klassisch gerechnet.")
        else:
            hints.append("Glättet Treppen und Rauschen nicht weg, erfindet keine Details – ab etwa 200 % wird es weich.")
        self.lbl_hint.setText("\n".join(hints))

    def _show_thumb(self):
        it = self.tree.currentItem()
        if it is None or self.thumb_fn is None:
            return
        k = it.data(0, Qt.UserRole)
        e = self.items[k]
        if k not in self._thumbs:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._thumbs[k] = self.thumb_fn(e)
            except Exception:
                self._thumbs[k] = None
            finally:
                QApplication.restoreOverrideCursor()
        th = self._thumbs[k]
        if th is not None:          # bei beschnittenen Bildern nur den sichtbaren Ausschnitt (133)
            v = e.get("vis")
            self.picker.set_image(th, e["info"].w, e["info"].h, 160, view=tuple(v[:4]) if v else None)
        self.picker.set_center(self.center(e))

    def _picked(self, cx, cy):
        it = self.tree.currentItem()
        if it is None:
            return
        self._centers[it.data(0, Qt.UserRole)] = (cx, cy)
        self._timer.start(700 if self.method() == upscale.AI else 150)

    def crop_for(self, e):
        """Pixelrechteck des sichtbaren Ausschnitts, wenn „nur sichtbaren Ausschnitt“ gilt, sonst None."""
        return e.get("box") if (e.get("box") and self._has_crop and self.cb_crop.isChecked()) else None

    def target_for(self, e):
        """Zielgröße (B, H) in Pixeln (des Ausschnitts bzw. ganzen Bildes) oder None."""
        inf = e["info"]
        if not inf.ok:
            return None
        box = self.crop_for(e)
        w, h = (box[2] - box[0], box[3] - box[1]) if box else (inf.w, inf.h)
        return upscale.target_size(w, h, e["ppi"], self.target_ppi())

    def page_to_crop(self):
        return self._one_vis and self.cb_page.isChecked()

    def center(self, e):
        try:
            k = self.items.index(e)
        except ValueError:
            return (0.5, 0.5)
        if k in self._centers:
            return self._centers[k]
        v = e.get("vis")
        return ((v[0] + v[2]) / 2.0, (v[1] + v[3]) / 2.0) if v else (0.5, 0.5)

    def _sel(self):
        it = self.tree.currentItem()
        return self.items[it.data(0, Qt.UserRole)] if it is not None else (self.items[0] if self.items else None)

    def _preview(self):
        if self.picker._pm is None:
            self._show_thumb()
        e = self._sel()
        if e is None or not e["info"].ok:
            self.lbl_pnote.setText("Für dieses Bild nicht möglich")
            return
        f = self.target_ppi() / max(1e-6, min(e["ppi"]))
        if f <= 1.01:
            self.lbl_pnote.setText("Bild hat die Ziel-Auflösung schon")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            before, after, note = self.preview_fn(e, f, dict(self.options(), center=self.center(e)))
        except Exception as ex:
            self.lbl_pnote.setText(f"⚠ {ex}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.im_before.setPixmap(_pix(before))
        self.im_before.resize(before.shape[1], before.shape[0])
        self.im_after.setPixmap(_pix(after))
        self.im_after.resize(after.shape[1], after.shape[0])
        self.lbl_pnote.setText(f"Faktor {f:.2f}".replace(".", ",") + (f" · {note}" if note else ""))

    # ------------------------------------------------------------------
    def target_ppi(self):
        return float(self.sp_ppi.value())

    def method(self):
        return self.cb_method.currentData() or upscale.CLASSIC

    def options(self):
        return dict(method=self.method(), exe=self.exe, model=self.cb_model.currentData() or upscale.MODELS[0][0],
                    sharpen=int(self.cb_sharp.currentData() or 0))

    def jpeg_mode(self):
        return self.cb_jpeg.currentData() or upscale.JPEG_KEEP

    def store(self, settings):
        settings.up_ppi = round(self.target_ppi(), 0)
        settings.up_method = self.method()
        if self.cb_model.currentData():
            settings.up_model = self.cb_model.currentData()
        settings.up_sharpen = int(self.cb_sharp.currentData() or 0)
        settings.up_jpeg = self.jpeg_mode()
        if self._has_crop:
            settings.up_crop = bool(self.cb_crop.isChecked())
