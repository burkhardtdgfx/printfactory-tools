"""Dialog „Weiß / Lack anlegen“ (Punkt 284, seit 1.16.6; Vorgabe Shape/100/10/0 seit 1.16.8, 290): je Kanal (White, Varnish) Methode, Deckkraft, Mindestwert,
Bereich (Flood) und Spread/Choke. Wird bei jeder Zuordnung von Weiß/Lack gezeigt – im Rechtsklickmenü, beim Bearbeiten
und in „Farben ersetzen“."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QCheckBox, QComboBox,
                               QSpinBox, QDoubleSpinBox, QLabel, QDialogButtonBox, QWidget)

from . import finishgen, recolor

USES = ((recolor.WHITE, "White", "#9FE1CB"), (recolor.GLOSS, "Varnish", "#F4C0D1"))


def _last(settings, use):
    """290: Vorgabe beim Anlegen immer Shape, 100 %, Mindestwert 10 %, 0 mm (nichts gemerkt)."""
    return {"method": "shape", "amount": 100, "min": 10, "area": "sel", "spread": 0.0}


class FinishDialog(QDialog):
    """uses: vorausgewählte Kanäle; init: {use: (spec, spread_mm)} (Bearbeiten), sonst Shape/100 %/10 %/0 mm."""

    def __init__(self, parent, uses, settings=None, init=None, names=None, info="", edit=False, replace=False,
                 remove=False):
        super().__init__(parent)
        self.removed = False
        self.setWindowTitle("Weiß / Lack bearbeiten" if edit else "Weiß / Lack anlegen")
        self.settings = settings
        self.w = {}
        lay = QVBoxLayout(self)
        if info:
            lb = QLabel(info)
            lb.setStyleSheet("color: palette(mid);")
            lay.addWidget(lb)
        row = QHBoxLayout()
        lay.addLayout(row)
        names = names or {}
        for use, title, col in USES:
            nm = names.get(use, title)
            box = QGroupBox()
            g = QGridLayout(box)
            cb = QCheckBox(f"{nm}")
            sw = QLabel()
            sw.setFixedSize(14, 14)
            sw.setStyleSheet(f"background: {col}; border: 1px solid #888; border-radius: 3px;")
            head = QWidget()
            hl = QHBoxLayout(head)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.addWidget(cb)
            hl.addWidget(sw)
            hl.addStretch(1)
            g.addWidget(head, 0, 0, 1, 2)
            mc = QComboBox()
            for k, n, _a in finishgen.METHODS:
                mc.addItem(n, k)
            ac = QComboBox()
            for k, n in finishgen.AREAS:
                ac.addItem(n, k)
            am = QSpinBox()
            am.setRange(1, 100)
            am.setSuffix(" %")
            mn = QSpinBox()
            mn.setRange(0, 100)
            mn.setSuffix(" %")
            sp = QDoubleSpinBox()
            sp.setRange(-20.0, 20.0)
            sp.setDecimals(2)
            sp.setSingleStep(0.05)
            sp.setSuffix(" mm")
            hint = QLabel()
            hint.setWordWrap(True)
            hint.setMinimumHeight(44)
            hint.setStyleSheet("color: palette(mid);")
            rows = (("Methode", mc), ("Bereich", ac), ("Deckkraft", am), ("Mindestwert", mn), ("Spread/Choke", sp))
            lbls = {}
            for i, (t, wdg) in enumerate(rows, start=1):
                lbls[t] = QLabel(t)
                g.addWidget(lbls[t], i, 0)
                g.addWidget(wdg, i, 1)
            g.addWidget(hint, len(rows) + 1, 0, 1, 2)
            mc.setToolTip("Wie Weiß/Lack entsteht (wie „White Generation“ im PrintFactory Editor) – PrimeView rechnet es "
                          "aus; in Layout den Kanal nur der Spotfarbe zuordnen")
            ac.setToolTip("Flood: Rechteck um die markierten Objekte, ganzes Endformat oder die Schneidekontur(en) an "
                          "der Auswahl")
            am.setToolTip("Deckkraft der Weiß-/Lackschicht (wie „White Amount“ bzw. „%“ in Layout – dort dann 100 % "
                          "lassen)")
            mn.setToolTip("Nur Transparency, Density, Inv. Density: Werte darunter werden 0 (kein dünnes Sprühen in "
                          "den Tiefen; wie „min %“ in Layout)")
            sp.setToolTip("Plus = Spread (nach außen), minus = Choke (nach innen); in Layout Spread/Choke dann auf 0")
            d = {"cb": cb, "m": mc, "a": ac, "am": am, "mn": mn, "sp": sp, "hint": hint, "lbls": lbls, "box": box}
            self.w[use] = d
            cur = None
            if init and use in init:
                spec, spread = init[use]
                if finishgen.is_spec(spec):
                    cur = {"method": spec[1], "amount": spec[2], "min": spec[3], "area": spec[4], "spread": spread}
                else:
                    cur = {"method": "shape", "amount": 100, "min": 10, "area": "sel", "spread": spread or 0.0}
            if cur is None:
                cur = _last(settings, use)
            mc.setCurrentIndex(max(0, mc.findData(cur.get("method", "shape"))))
            ac.setCurrentIndex(max(0, ac.findData(cur.get("area", "sel"))))
            am.setValue(int(cur.get("amount", 100)))
            mn.setValue(int(cur.get("min", 10)))
            sp.setValue(float(cur.get("spread", 0.0) or 0.0))
            cb.setChecked(use in (uses or ()))
            mc.currentIndexChanged.connect(lambda _i, u=use: self._upd(u))
            cb.toggled.connect(lambda _on, u=use: self._upd(u))
            self._upd(use)
            row.addWidget(box)
        self.cb_replace = None
        if replace:                         # 308: Weiß/Lack anlegen und die Fläche selbst löschen
            self.cb_replace = QCheckBox("Vorhandene Farbe ersetzen – die markierten Flächen werden danach gelöscht "
                                        "(nur Methode Shape; eine vorhandene Kontur bleibt)")
            self.cb_replace.setToolTip("Weiß/Lack wird wie eingestellt angelegt (Deckkraft, Spread/Choke) – als freie "
                                       "Form –, danach wird die Füllung der markierten Flächen entfernt. Konturen, Bilder "
                                       "und Verläufe in der Auswahl bekommen Weiß/Lack wie bisher.")
            lay.addWidget(self.cb_replace)
            for use in self.w:
                self.w[use]["m"].currentIndexChanged.connect(lambda _i: self._upd_replace())
                self.w[use]["cb"].toggled.connect(lambda _on: self._upd_replace())
            self._upd_replace()
        note = QLabel(f"Graustufen (Transparency, Density, Inv. Density bei Bildern/Verläufen) mit "
                      f"{finishgen.DPI[0]} dpi – Einstellungen › Weiß/Lack.")
        note.setStyleSheet("color: palette(mid);")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Übernehmen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        if remove:                          # 310: ein Eintrag für Weiß/Lack – Entfernen im Dialog
            rb = bb.addButton("Weiß/Lack entfernen", QDialogButtonBox.DestructiveRole)
            rb.setToolTip("Weiß und Lack der markierten Objekte entfernen (eine Schneidekontur bleibt)")
            rb.clicked.connect(self._remove)
        if parent is not None and hasattr(parent, "_preset_save_step") and info != "Schritt einer Vorgabe":   # 330
            pb = bb.addButton("Als Vorgabe speichern …", QDialogButtonBox.ActionRole)
            pb.setAutoDefault(False)
            pb.setToolTip("Diese Werte als Schritt „Weiß/Lack“ in einer Vorgabe speichern")
            pb.clicked.connect(lambda: parent._preset_save_step({"kind": "finish", "fin": self.result()}, self)
                               if self.result() else None)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._err = QLabel()
        self._err.setStyleSheet("color: #c0392b;")
        lay.addWidget(self._err)

    def _upd(self, use):
        d = self.w[use]
        m = d["m"].currentData()
        on = d["cb"].isChecked()
        for k in ("m", "a", "am", "mn", "sp"):
            d[k].setEnabled(on)
        d["a"].setEnabled(on and m == "flood")
        d["lbls"]["Bereich"].setEnabled(on and m == "flood")
        d["mn"].setEnabled(on and m in finishgen.GRADED)
        d["lbls"]["Mindestwert"].setEnabled(on and m in finishgen.GRADED)
        d["hint"].setText(finishgen.HINTS.get(m, "") + (" Bei Bildern/Verläufen als Graustufenbild."
                                                         if m in ("ucol", "uwhite") + finishgen.GRADED else ""))

    def _upd_replace(self):
        if self.cb_replace is None:
            return
        on = [d for d in self.w.values() if d["cb"].isChecked()]
        ok = bool(on) and all((d["m"].currentData() or "shape") == "shape" for d in on)
        self.cb_replace.setEnabled(ok)
        if not ok:
            self.cb_replace.setChecked(False)

    def replace(self):
        return bool(self.cb_replace is not None and self.cb_replace.isEnabled() and self.cb_replace.isChecked())

    def _remove(self):
        self.removed = True
        self.accept()

    def _ok(self):
        if not any(d["cb"].isChecked() for d in self.w.values()):
            self._err.setText("White oder Varnish anhaken")
            return
        self.accept()

    def result(self):
        """{use: (spec oder None, Spread mm)} der angehakten Kanäle."""
        out = {}
        for use, d in self.w.items():
            if not d["cb"].isChecked():
                continue
            m = d["m"].currentData() or "shape"
            amount, minv, area = d["am"].value(), d["mn"].value(), d["a"].currentData() or "sel"
            spread = round(float(d["sp"].value()), 2)
            spec = finishgen.make_spec(m, amount, minv, area)
            if spec is None and abs(spread) >= 0.005:
                spec = ("M", "shape", 100, int(minv), area)
            out[use] = (spec, spread if spec is not None else 0.0)
        return out


def ask(parent, uses, settings=None, init=None, names=None, info="", edit=False, replace=None, remove=False):
    """replace: Liste, in die bei „Vorhandene Farbe ersetzen“ True gelegt wird (308); None = Option nicht zeigen.
    remove=True: Schaltfläche „Weiß/Lack entfernen“ (310) – Rückgabe dann "remove"."""
    dlg = FinishDialog(parent, uses, settings, init, names, info, edit, replace=replace is not None, remove=remove)
    if dlg.exec() != QDialog.Accepted:
        return None
    if dlg.removed:
        return "remove"
    if replace is not None:
        replace.append(dlg.replace())
    return dlg.result()
