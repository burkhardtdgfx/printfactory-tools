"""Vorgaben je Kunde/Material (Punkt 330, seit 1.16.23).

Eine Vorgabe ist eine benannte Folge von Schritten, die mit einem Klick auf die markierten Seiten angewendet wird:
  cut      Schneidekontur (Abstand, Löcher, Ecken, Überfüllung, Bildverfahren, Form, Art)
  finish   Weiß/Lack (Ergebnis des Weiß/Lack-Dialogs: {use: (spec, spread)})
  fit      Zuschneiden und skalieren (FitParams)
  weed     Entgittern (Punkt 333: Rahmenabstand, Trennlinien, Mindestabstand)
  hand     Übergabe: layout | editor | cocut | save
Schneidekontur, Weiß/Lack und Entgittern gelten für die markierten Objekte bzw. – ohne Auswahl – für alle sichtbaren
Objekte der Seite (seitengroßer Hintergrund wahlweise ausgenommen). Gespeichert in den Einstellungen (`presets`).
"""
import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QLabel,
                               QLineEdit, QComboBox, QDialogButtonBox, QInputDialog, QMessageBox, QMenu, QFormLayout,
                               QDoubleSpinBox, QCheckBox, QSplitter, QWidget)

KINDS = ("cut", "finish", "fit", "weed", "hand")
HAND = {"layout": "An PrintFactory Layout übergeben", "editor": "In PrintFactory Editor öffnen",
        "cocut": "An CoCut übergeben", "save": "Speichern unter …"}
USE_NAME = {"w": "Weiß", "g": "Lack"}
ART = {"kiss": "Kiss-cut", "flex": "Flex-cut"}


def tup(v):
    """JSON-Listen zurück in Tupel (Spezifikationen von Weiß/Lack sind Tupel)."""
    if isinstance(v, list):
        return tuple(tup(x) for x in v)
    if isinstance(v, dict):
        return {k: tup(x) for k, x in v.items()}
    return v


def lists(v):
    if isinstance(v, (list, tuple)):
        return [lists(x) for x in v]
    if isinstance(v, dict):
        return {str(k): lists(x) for k, x in v.items()}
    return v


def fmt_mm(v):
    return f"{float(v):.1f}".replace(".", ",") + " mm"


def describe(st):
    """Kurztext eines Schritts für Listen und Tooltips."""
    k = st.get("kind")
    tgt = "" if st.get("target", "auto") != "auto" else ""
    if k == "cut":
        form = {"rect": "Rechteck", "obj": "Objektkontur"}.get(st.get("form", "obj"), "Objektkontur")
        t = f"Schneidekontur {form}, Abstand {fmt_mm(st.get('off', 0))}"
        if st.get("art") == "flex":
            t += ", Flex-cut"
        if float(st.get("off", 0)) < 0.05 and st.get("bleed"):
            t += f", Überfüllung {fmt_mm(st['bleed'])}"
        if st.get("holes"):
            t += ", mit Löchern"
        if abs(float(st.get("off", 0))) >= 0.05:
            t += ", Ecken rund" if st.get("rnd", True) else ", Ecken spitz"
        return t + tgt
    if k == "finish":
        fin = st.get("fin") or {}
        parts = []
        for u, (spec, spread) in fin.items():
            m = spec[1] if spec else "shape"
            p = USE_NAME.get(u, u) + f" ({m}"
            if spread and abs(float(spread)) >= 0.005:
                p += f", Spread {fmt_mm(spread)}"
            parts.append(p + ")")
        return "Weiß/Lack: " + (" + ".join(parts) or "–")
    if k == "fit":
        p = st.get("params") or {}
        bits = []
        if p.get("crop"):
            bits.append("auf Inhalt zuschneiden")
        mode = p.get("mode", "none")
        if mode == "percent":
            bits.append(f"{float(p.get('value', 100)):.0f} %")
        elif mode in ("width", "height"):
            bits.append(("Breite " if mode == "width" else "Höhe ") + fmt_mm(p.get("value", 0)))
        elif mode == "format":
            f = p.get("fmt")
            bits.append("Endformat " + (f"{f[0]:.0f} × {f[1]:.0f} mm" if f else "wie Ausgang"))
        m = p.get("margins") or (0, 0, 0, 0)
        if any(abs(float(x)) > 0.01 for x in m):
            bits.append("Rand " + "/".join(f"{float(x):g}" for x in m).replace(".", ",") + " mm")
        if p.get("bleed") is not None:
            bits.append(f"Überfüllung {fmt_mm(p['bleed'])}")
        return "Zuschneiden und skalieren: " + (", ".join(bits) or "unverändert")
    if k == "weed":
        t = f"Entgittern: Rahmen {fmt_mm(st.get('frame', 5))}"
        if st.get("lines", True):
            t += f", Trennlinien ab {fmt_mm(st.get('gap', 3))}"
        return t
    if k == "hand":
        return HAND.get(st.get("to"), "Übergabe")
    return k or "?"


def normalize(p):
    """Vorgabe aus den Einstellungen (JSON) → Arbeitsform mit Tupeln."""
    out = {"name": str(p.get("name") or "Vorgabe"), "steps": []}
    for st in p.get("steps") or []:
        st = dict(st)
        if st.get("kind") not in KINDS:
            continue
        if st["kind"] == "finish":
            st["fin"] = {u: (tup(v[0]) if v[0] is not None else None, float(v[1]))
                         for u, v in (st.get("fin") or {}).items()}
        out["steps"].append(st)
    out["ignore_bg"] = bool(p.get("ignore_bg", True))
    return out


def load(settings):
    return [normalize(p) for p in (getattr(settings, "presets", None) or []) if isinstance(p, dict)]


def store(settings, presets):
    settings.presets = [lists(p) for p in presets]
    settings.save()


def merge_step(steps, st):
    """Schritt einfügen: gleicher Art (bei Übergabe: gleiches Ziel) ersetzt, sonst in der üblichen Reihenfolge."""
    order = {k: i for i, k in enumerate(("fit", "cut", "finish", "weed", "hand"))}
    out = [s for s in steps if s.get("kind") != st.get("kind") or (st["kind"] == "hand")]
    if st["kind"] == "hand":
        out = [s for s in steps if s.get("kind") != "hand"]
    out.append(st)
    out.sort(key=lambda s: order.get(s.get("kind"), 9))
    return out


class SaveStepDialog(QDialog):
    """„Als Vorgabe speichern …“ aus einem Dialog: neue Vorgabe oder in eine vorhandene übernehmen."""

    def __init__(self, presets, step, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Als Vorgabe speichern")
        lay = QVBoxLayout(self)
        lab = QLabel("Schritt: " + describe(step))
        lab.setWordWrap(True)
        lay.addWidget(lab)
        form = QFormLayout()
        self.cb = QComboBox()
        self.cb.addItem("Neue Vorgabe …", None)
        for i, p in enumerate(presets):
            self.cb.addItem(p["name"], i)
        form.addRow("In Vorgabe:", self.cb)
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("z. B. „Maschinenbeschriftung“, „Folie Oracal 751 + Plot“")
        form.addRow("Name:", self.ed)
        lay.addLayout(form)
        hint = QLabel("Ein Schritt gleicher Art in der Vorgabe wird ersetzt, sonst ergänzt.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.cb.currentIndexChanged.connect(lambda _i: self.ed.setEnabled(self.cb.currentData() is None))
        self.resize(460, 10)

    def _ok(self):
        if self.cb.currentData() is None and not self.ed.text().strip():
            self.ed.setFocus()
            return
        self.accept()

    def choice(self):
        """(Index der vorhandenen Vorgabe oder None, Name einer neuen)."""
        return self.cb.currentData(), self.ed.text().strip()


def save_step(parent, settings, step):
    """Schritt in eine Vorgabe übernehmen (fragt nach Vorgabe/Name). Rückgabe: Name der Vorgabe oder None."""
    presets = load(settings)
    dlg = SaveStepDialog(presets, step, parent)
    if dlg.exec() != QDialog.Accepted:
        return None
    idx, name = dlg.choice()
    if idx is None:
        same = next((i for i, p in enumerate(presets) if p["name"].lower() == name.lower()), None)
        if same is None:
            presets.append({"name": name, "steps": [step], "ignore_bg": True})
            store(settings, presets)
            return name
        idx = same
    presets[idx]["steps"] = merge_step(presets[idx]["steps"], step)
    store(settings, presets)
    return presets[idx]["name"]


class _CutStepDialog(QDialog):
    """Schritt „Schneidekontur“ im Editor bearbeiten."""

    def __init__(self, st, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Schritt: Schneidekontur")
        f = QFormLayout(self)
        self.form = QComboBox()
        self.form.addItem("Objektkontur", "obj")
        self.form.addItem("Rechteck um die Objekte", "rect")
        self.form.setCurrentIndex(max(0, self.form.findData(st.get("form", "obj"))))
        f.addRow("Form:", self.form)
        self.art = QComboBox()
        for k, t in ART.items():
            self.art.addItem(t, k)
        self.art.setCurrentIndex(max(0, self.art.findData(st.get("art", "kiss"))))
        f.addRow("Art:", self.art)
        self.off = QDoubleSpinBox()
        self.off.setRange(-20, 100)
        self.off.setDecimals(1)
        self.off.setSuffix(" mm")
        self.off.setValue(float(st.get("off", 0)))
        f.addRow("Abstand:", self.off)
        self.holes = QCheckBox("Innere Konturen (Löcher, Punzen) mitschneiden")
        self.holes.setChecked(bool(st.get("holes")))
        f.addRow("", self.holes)
        self.rnd = QCheckBox("Ecken abrunden (nur mit Abstand)")
        self.rnd.setChecked(bool(st.get("rnd", True)))
        f.addRow("", self.rnd)
        from .spin import BleedSpin             # 343
        self.bleed = BleedSpin()
        self.bleed.setRange(0, 20)
        self.bleed.setDecimals(1)
        self.bleed.setSuffix(" mm")
        self.bleed.setSpecialValueText("keine")
        self.bleed.setValue(float(st.get("bleed") or 0))
        self.bleed.setToolTip("Nur bei Abstand 0 (Kontur auf der Objektkante)")
        f.addRow("Überfüllung:", self.bleed)
        self.bmode = QComboBox()
        self.bmode.addItem("Bilder: Kantenpixel verlängern", "edges")
        self.bmode.addItem("Bilder: spiegeln", "mirror")
        self.bmode.setCurrentIndex(max(0, self.bmode.findData(st.get("bmode", "edges"))))
        f.addRow("", self.bmode)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def step(self, old):
        st = dict(old)
        st.update(kind="cut", form=self.form.currentData(), art=self.art.currentData(),
                  off=round(self.off.value(), 1), holes=self.holes.isChecked(), rnd=self.rnd.isChecked(),
                  bleed=round(self.bleed.value(), 1), bmode=self.bmode.currentData())
        return st


class _WeedStepDialog(QDialog):
    def __init__(self, st, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Schritt: Entgittern")
        f = QFormLayout(self)
        self.frame = QDoubleSpinBox()
        self.frame.setRange(0, 200)
        self.frame.setDecimals(1)
        self.frame.setSuffix(" mm")
        self.frame.setSpecialValueText("kein Rahmen")
        self.frame.setValue(float(st.get("frame", 5)))
        f.addRow("Rahmen-Abstand:", self.frame)
        self.lines = QCheckBox("Trennlinien zwischen den Teilen")
        self.lines.setChecked(bool(st.get("lines", True)))
        f.addRow("", self.lines)
        self.gap = QDoubleSpinBox()
        self.gap.setRange(0.5, 100)
        self.gap.setDecimals(1)
        self.gap.setSuffix(" mm")
        self.gap.setValue(float(st.get("gap", 3)))
        f.addRow("Mindestabstand Linien:", self.gap)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def step(self, old):
        st = dict(old)
        st.update(kind="weed", frame=round(self.frame.value(), 1), lines=self.lines.isChecked(),
                  gap=round(self.gap.value(), 1))
        return st


class PresetEditor(QDialog):
    """Vorgaben verwalten: links die Vorgaben, rechts ihre Schritte. `last` liefert die zuletzt benutzten Werte
    der Dialoge als Schritte ({Art: Schritt}); `edit_finish(step)` öffnet den Weiß/Lack-Dialog mit den Werten."""

    def __init__(self, settings, last=None, edit_finish=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Vorgaben")
        self.s = settings
        self.presets = load(settings)
        self.last = last or (lambda: {})
        self.edit_finish = edit_finish
        lay = QVBoxLayout(self)
        info = QLabel("Eine Vorgabe wendet ihre Schritte mit einem Klick auf die markierten Seiten an (Datei bzw. "
                      "Rechtsklick › Vorgabe anwenden). Schneidekontur, Weiß/Lack und Entgittern gelten für die "
                      "markierten Objekte, ohne Auswahl für alle sichtbaren Objekte der Seite. Schritte entstehen "
                      "auch über „Als Vorgabe speichern …“ in den Dialogen Schneidekontur, Weiß/Lack und "
                      "Zuschneiden und skalieren.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        lay.addWidget(info)
        sp = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("Vorgaben"))
        self.lst = QListWidget()
        ll.addWidget(self.lst, 1)
        r = QHBoxLayout()
        self.b_new = QPushButton("Neu …")
        self.b_ren = QPushButton("Umbenennen …")
        self.b_dup = QPushButton("Kopie")
        self.b_del = QPushButton("Löschen")
        for b in (self.b_new, self.b_ren, self.b_dup, self.b_del):
            r.addWidget(b)
        ll.addLayout(r)
        r2 = QHBoxLayout()
        self.b_pup = QPushButton("▲")
        self.b_pdn = QPushButton("▼")
        for b in (self.b_pup, self.b_pdn):
            b.setFixedWidth(36)
            r2.addWidget(b)
        r2.addStretch(1)
        ll.addLayout(r2)
        sp.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("Schritte (in dieser Reihenfolge)"))
        self.steps = QListWidget()
        rl.addWidget(self.steps, 1)
        self.cb_bg = QCheckBox("Seitengroßen Hintergrund bei „alle Objekte der Seite“ auslassen")
        rl.addWidget(self.cb_bg)
        r3 = QHBoxLayout()
        self.b_add = QPushButton("Schritt hinzufügen ▾")
        self.addm = QMenu(self)
        self.b_add.setMenu(self.addm)
        self.addm.aboutToShow.connect(self._fill_add)
        self.b_edit = QPushButton("Bearbeiten …")
        self.b_rem = QPushButton("Entfernen")
        self.b_up = QPushButton("▲")
        self.b_dn = QPushButton("▼")
        for b in (self.b_add, self.b_edit, self.b_rem, self.b_up, self.b_dn):
            r3.addWidget(b)
        self.b_up.setFixedWidth(36)
        self.b_dn.setFixedWidth(36)
        rl.addLayout(r3)
        sp.addWidget(right)
        sp.setSizes([260, 520])
        lay.addWidget(sp, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.lst.currentRowChanged.connect(lambda _r: self._fill_steps())
        self.steps.itemDoubleClicked.connect(lambda _i: self._edit())
        self.b_new.clicked.connect(self._new)
        self.b_ren.clicked.connect(self._rename)
        self.b_dup.clicked.connect(self._dup)
        self.b_del.clicked.connect(self._delete)
        self.b_pup.clicked.connect(lambda: self._move_preset(-1))
        self.b_pdn.clicked.connect(lambda: self._move_preset(1))
        self.b_edit.clicked.connect(self._edit)
        self.b_rem.clicked.connect(self._remove)
        self.b_up.clicked.connect(lambda: self._move(-1))
        self.b_dn.clicked.connect(lambda: self._move(1))
        self.cb_bg.toggled.connect(self._bg_toggled)
        self._fill()
        self.resize(820, 460)

    # ---- Liste ----
    def _cur(self):
        r = self.lst.currentRow()
        return self.presets[r] if 0 <= r < len(self.presets) else None

    def _fill(self, row=0):
        self.lst.clear()
        for p in self.presets:
            it = QListWidgetItem(p["name"])
            it.setToolTip("\n".join(describe(s) for s in p["steps"]) or "keine Schritte")
            self.lst.addItem(it)
        if self.presets:
            self.lst.setCurrentRow(max(0, min(row, len(self.presets) - 1)))
        self._fill_steps()

    def _fill_steps(self, row=None):
        p = self._cur()
        keep = self.steps.currentRow() if row is None else row
        self.steps.clear()
        on = p is not None
        for b in (self.b_ren, self.b_dup, self.b_del, self.b_add, self.b_edit, self.b_rem, self.b_up, self.b_dn,
                  self.cb_bg, self.b_pup, self.b_pdn):
            b.setEnabled(on)
        if not on:
            return
        for st in p["steps"]:
            self.steps.addItem(describe(st))
        self.cb_bg.blockSignals(True)
        self.cb_bg.setChecked(bool(p.get("ignore_bg", True)))
        self.cb_bg.blockSignals(False)
        if p["steps"]:
            self.steps.setCurrentRow(max(0, min(keep, len(p["steps"]) - 1)))

    def _bg_toggled(self, on):
        p = self._cur()
        if p is not None:
            p["ignore_bg"] = bool(on)

    def _ask_name(self, title, text=""):
        name, ok = QInputDialog.getText(self, title, "Name der Vorgabe:", text=text)
        name = (name or "").strip()
        if not ok or not name:
            return None
        if any(p["name"].lower() == name.lower() for p in self.presets if p["name"] != text):
            QMessageBox.information(self, title, f"Es gibt schon eine Vorgabe „{name}“.")
            return None
        return name

    def _new(self):
        name = self._ask_name("Neue Vorgabe")
        if name:
            self.presets.append({"name": name, "steps": [], "ignore_bg": True})
            self._fill(len(self.presets) - 1)

    def _rename(self):
        p = self._cur()
        if p is None:
            return
        name = self._ask_name("Vorgabe umbenennen", p["name"])
        if name:
            p["name"] = name
            self._fill(self.lst.currentRow())

    def _dup(self):
        p = self._cur()
        if p is None:
            return
        q = copy.deepcopy(p)
        base, n = p["name"] + " (Kopie)", 2
        q["name"] = base
        while any(x["name"] == q["name"] for x in self.presets):
            q["name"] = f"{base} {n}"
            n += 1
        self.presets.insert(self.lst.currentRow() + 1, q)
        self._fill(self.lst.currentRow() + 1)

    def _delete(self):
        p = self._cur()
        if p is None:
            return
        if QMessageBox.question(self, "Vorgabe löschen", f"Vorgabe „{p['name']}“ löschen?",
                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        r = self.lst.currentRow()
        del self.presets[r]
        self._fill(r)

    def _move_preset(self, d):
        r = self.lst.currentRow()
        j = r + d
        if 0 <= r < len(self.presets) and 0 <= j < len(self.presets):
            self.presets[r], self.presets[j] = self.presets[j], self.presets[r]
            self._fill(j)

    # ---- Schritte ----
    def _fill_add(self):
        self.addm.clear()
        last = self.last() or {}
        for k, title in (("cut", "Schneidekontur"), ("finish", "Weiß/Lack"), ("fit", "Zuschneiden und skalieren")):
            st = last.get(k)
            a = self.addm.addAction(f"{title} – zuletzt benutzte Werte" + (f": {describe(st)}" if st else ""))
            a.setEnabled(st is not None or k == "cut")
            a.triggered.connect(lambda _c=False, k=k, st=st: self._add(dict(st) if st else self._default(k)))
            if st is None and k != "cut":
                a.setToolTip("Noch nicht benutzt – erst den Dialog einmal ausführen oder dort „Als Vorgabe "
                             "speichern …“ wählen")
        self.addm.addAction("Entgittern (Rahmen und Trennlinien) …",
                            lambda: self._add(dict(last.get("weed") or self._default("weed")), edit=True))
        self.addm.addSeparator()
        for k, t in HAND.items():
            self.addm.addAction(t, lambda k=k: self._add({"kind": "hand", "to": k}))

    def _default(self, k):
        if k == "cut":
            return {"kind": "cut", "form": "obj", "art": "kiss", "off": 2.0, "holes": False, "rnd": True,
                    "bleed": 0.0, "bmode": "edges"}
        if k == "weed":
            return {"kind": "weed", "frame": float(getattr(self.s, "weed_frame_mm", 5.0)),
                    "lines": bool(getattr(self.s, "weed_lines", True)), "gap": float(getattr(self.s, "weed_gap_mm", 3.0))}
        return {"kind": k}

    def _add(self, st, edit=False):
        p = self._cur()
        if p is None:
            return
        if edit:
            st = self._edit_step(st)
            if st is None:
                return
        p["steps"] = merge_step(p["steps"], st)
        self._fill_steps(p["steps"].index(st))

    def _edit_step(self, st):
        k = st.get("kind")
        if k == "cut":
            d = _CutStepDialog(st, self)
            return d.step(st) if d.exec() == QDialog.Accepted else None
        if k == "weed":
            d = _WeedStepDialog(st, self)
            return d.step(st) if d.exec() == QDialog.Accepted else None
        if k == "finish" and self.edit_finish is not None:
            fin = self.edit_finish(st)
            if fin:
                return dict(st, fin=fin)
            return None
        if k == "hand":
            items = list(HAND.values())
            cur = items.index(HAND.get(st.get("to"), items[0]))
            t, ok = QInputDialog.getItem(self, "Übergabe", "Am Ende:", items, cur, False)
            if ok:
                return {"kind": "hand", "to": next(x for x, v in HAND.items() if v == t)}
            return None
        QMessageBox.information(self, "Vorgaben", "Diesen Schritt im Dialog „Zuschneiden und skalieren“ einstellen "
                                "und dort „Als Vorgabe speichern …“ wählen.")
        return None

    def _edit(self):
        p = self._cur()
        r = self.steps.currentRow()
        if p is None or not (0 <= r < len(p["steps"])):
            return
        st = self._edit_step(p["steps"][r])
        if st is not None:
            p["steps"][r] = st
            self._fill_steps(r)

    def _remove(self):
        p = self._cur()
        r = self.steps.currentRow()
        if p is not None and 0 <= r < len(p["steps"]):
            del p["steps"][r]
            self._fill_steps(r)

    def _move(self, d):
        p = self._cur()
        r = self.steps.currentRow()
        if p is None:
            return
        j = r + d
        if 0 <= r < len(p["steps"]) and 0 <= j < len(p["steps"]):
            p["steps"][r], p["steps"][j] = p["steps"][j], p["steps"][r]
            self._fill_steps(j)

    def result(self):
        return self.presets
