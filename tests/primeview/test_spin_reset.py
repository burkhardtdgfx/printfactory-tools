"""GUI-Test pf_style Doppelklick = Neutralwert (351). QT_QPA_PLATFORM=offscreen python test_spin_reset.py"""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.environ.get("PV", os.path.join(ROOT, "primeview")))
PROFILE = os.path.join(ROOT, "pmm-analyzer", "ISOcoated_v2_eci.icc")
from PySide6.QtWidgets import QApplication, QWidget, QFormLayout, QSpinBox, QDoubleSpinBox
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QMouseEvent
app = QApplication([]); app.setStyle("Fusion")
from primeview import pf_style
from primeview.spin import BleedSpin
pf_style.apply_app_theme("dark")
w = QWidget(); f = QFormLayout(w)
a = QDoubleSpinBox(); a.setRange(-100, 100); a.setValue(5.5)
b = QDoubleSpinBox(); b.setRange(0, 9.99); b.setValue(1.8); b.setProperty("pfNeutral", 1.0)
c = QSpinBox(); c.setRange(10, 500); c.setValue(120)
d = QDoubleSpinBox(); d.setRange(0, 1000); d.setValue(33); d.setProperty("pfNoReset", True)
e = QSpinBox(); e.setStyleSheet("QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }"); e.setValue(7)
g = BleedSpin(); g.setRange(0, 20); g.setValue(5.0)
for x in (a,b,c,d,e,g): f.addRow(x)
w.show()
for _ in range(5): app.processEvents()
c.setValue(150)          # geändert nach dem Anzeigen
def dbl(sb, x=None):
    tgt = sb.lineEdit() if x is None else sb
    p = QPointF(10, 8) if x is None else QPointF(x, sb.height()/2)
    QApplication.sendEvent(tgt, QMouseEvent(QEvent.MouseButtonDblClick, p, tgt.mapToGlobal(p), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    for _ in range(3): app.processEvents()
for name, sb in (("0-Fallback", a), ("pfNeutral", b), ("Erstwert", c), ("NoReset", d), ("ohne Pfeile", e), ("BleedSpin", g)):
    before = sb.value(); dbl(sb); print(name, before, "->", sb.value())
a.setValue(9); dbl(a, a.width()-10); print("Doppelklick auf Pfeil", a.value())
