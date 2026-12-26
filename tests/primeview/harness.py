"""Offscreen-Harness für PrimeView-GUI-Tests: QT_QPA_PLATFORM=offscreen python dein_test.py
Beispiel: exec(open("harness.py").read()); cv = open_("datei.pdf"); sel(cv, [1]); W._adjust_sel(cv)"""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.environ.get("PV", os.path.join(ROOT, "primeview")))
PROFILE = os.path.join(ROOT, "pmm-analyzer", "ISOcoated_v2_eci.icc")
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication([])
QMessageBox.exec = lambda self: 0
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: 0)
QMessageBox.information = staticmethod(lambda *a, **k: 0)
from primeview import app as pva
W = pva.MainWindow()
W.show()
def open_(p):
    W.open_file(os.path.abspath(p), confirmed=True)
    for _ in range(5): app.processEvents()
    return W.canvas
def sel(cv, idxs):
    it = cv.current_item()
    cv.set_obj_selection(it, set(idxs))
    app.processEvents()
    return it
