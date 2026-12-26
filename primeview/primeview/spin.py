"""Zahlenfelder mit gestufter Schrittweite (303, 340, 343) – Pfeiltasten/Mausrad zählen in praxisgerechten Stufen."""

from PySide6.QtWidgets import QDoubleSpinBox as _QDSB


class StepSpin(_QDSB):
    """303: Pfeiltasten/Mausrad in Stufen – bis 1 mm je 0,1, bis 10 mm je 0,5, darüber je 1 mm (auf die Stufe
    gerundet). 340 (1.16.28): nach unten dekadisch weiter – unter 0,01 je 0,001, bis 0,1 je 0,01 –, nie feiner als die
    Nachkommastellen des Feldes; negative Werte nach dem Betrag."""
    STEPS = ((0.01, 0.001), (0.1, 0.01), (1.0, 0.1), (10.0, 0.5))
    TOP = 1.0                           # Stufe über der letzten Grenze

    def _step(self, v, up):
        """Stufe für den nächsten Schritt; Grenzen beim Herunterzählen inklusive (von 1,0 abwärts je 0,1)."""
        a = abs(float(v))
        away = up == (v >= 0)               # vom Nullpunkt weg
        st = self.TOP
        for lim, s_ in self.STEPS:
            if (a < lim - 1e-9) if away else (a <= lim + 1e-9):
                st = s_
                break
        try:
            fine = 10.0 ** -int(self.decimals())
        except Exception:
            fine = 0.001
        return max(st, fine)

    def stepBy(self, n):
        import math
        v = float(self.value())
        for _ in range(abs(int(n))):
            up = n > 0
            st = self._step(v, up)
            if up:
                v = (math.floor(v / st + 1e-6) + 1) * st
            else:
                v = (math.ceil(v / st - 1e-6) - 1) * st
            v = round(v, 6)
        self.setValue(min(max(v, self.minimum()), self.maximum()))


class BleedSpin(StepSpin):
    """343 (1.16.30): Überfüllung – bis 3 mm je 0,1 mm, darüber je 0,5 mm (beim Herunterzählen ab 3,0 je 0,1)."""
    STEPS = ((3.0, 0.1),)
    TOP = 0.5

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.setProperty("pfNeutral", 2.0)  # 351: Doppelklick = Vorgabe 2 mm


def step_value(title, label, value, lo, hi, dec, parent=None, suffix=" mm"):
    """340: Zahl abfragen wie QInputDialog.getDouble, aber mit gestufter Schrittweite (StepSpin). → (Wert, ok)."""
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QDialogButtonBox
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    lay = QVBoxLayout(dlg)
    lb = QLabel(label)
    lb.setWordWrap(True)
    lay.addWidget(lb)
    sp = StepSpin()
    sp.setRange(lo, hi)
    sp.setDecimals(dec)
    sp.setSuffix(suffix)
    sp.setValue(value)
    sp.selectAll()
    lay.addWidget(sp)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    sp.setFocus()
    ok = dlg.exec() == QDialog.Accepted
    return float(sp.value()), ok
