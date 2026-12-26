"""GUI-Test Farbtonbalken (353–355): Griffe, Umschalt, Pfeile, Tasten. QT_QPA_PLATFORM=offscreen python test_huebar.py"""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.environ.get("PV", os.path.join(ROOT, "primeview")))
import time
PROFILE = os.path.join(ROOT, "pmm-analyzer", "ISOcoated_v2_eci.icc")
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QMouseEvent, QKeyEvent
from PySide6.QtTest import QTest
app = QApplication([])
from primeview import imgeditdlg as dlg, pf_style
pf_style.apply_app_theme("dark")
S = dlg.SelectiveSection(()); S.resize(500, 400); S.show(); S.b_head.setChecked(True); app.processEvents()
S.cb.setCurrentIndex(S.cb.findData("e1")); S.sp_hc.setValue(300); S.sl[1].setValue(10); app.processEvents()
H = S.hue
def drag(x0, x1, mods=Qt.NoModifier):
    QApplication.sendEvent(H, QMouseEvent(QEvent.MouseButtonPress, QPointF(x0, 10), H.mapToGlobal(QPointF(x0,10)), Qt.LeftButton, Qt.LeftButton, mods))
    for x in np.linspace(x0, x1, 6)[1:]:
        QApplication.sendEvent(H, QMouseEvent(QEvent.MouseMove, QPointF(x, 10), H.mapToGlobal(QPointF(x,10)), Qt.NoButton, Qt.LeftButton, mods))
    QApplication.sendEvent(H, QMouseEvent(QEvent.MouseButtonRelease, QPointF(x1, 10), H.mapToGlobal(QPointF(x1,10)), Qt.LeftButton, Qt.NoButton, mods))
    app.processEvents()
def st(t): print(f"{t:38s} hc {S.sp_hc.value():3d}  L {S.sp_hin.value()}/{S.sp_hout.value()}  R {S.sp_hin_r.value()}/{S.sp_hout_r.value()}  Daten {S.data['e1'][9]:.0f} {S.data['e1'][10]:.0f}/{S.data['e1'][11]:.0f} {S.data['e1'][18]:.0f}/{S.data['e1'][19]:.0f}")
for sp in (S.sp_hin, S.sp_hout, S.sp_hin_r, S.sp_hout_r): sp.setValue(30)
st("alle 30")
drag(H._x(-30), H._x(-10)); st("links nach innen")
drag(H._x(-10), H._x(-50)); st("links (10/30) innen-Griff? nach außen")
for sp in (S.sp_hin, S.sp_hout, S.sp_hin_r, S.sp_hout_r): sp.setValue(30)
drag(H._x(-30), H._x(-60)); st("links übereinander nach außen")
drag(H._x(30), H._x(60)); st("rechts übereinander nach außen")
drag(H._x(60), H._x(40)); st("rechts (30/60) äußerer nach innen")
drag(H._x(40), H._x(10)); st("rechts äußerer über inneren nach innen")
for sp in (S.sp_hin, S.sp_hin_r): sp.setValue(0)
drag(H._x(0), H._x(20)); st("Mitte: beide inneren 0, nach rechts")
# Pfeile
S.sp_hc.setValue(300)
QTest.mouseClick(S.b_hl, Qt.LeftButton); st("◀ Klick")
QTest.mouseClick(S.b_hr, Qt.LeftButton); QTest.mouseClick(S.b_hr, Qt.LeftButton, Qt.ShiftModifier); st("▶ Klick + Umschalt ▶")
S.sp_hc.setValue(300)
QTest.mousePress(S.b_hr, Qt.LeftButton); t0 = time.time()
while time.time() - t0 < 2.5: app.processEvents(); time.sleep(0.005)
QTest.mouseRelease(S.b_hr, Qt.LeftButton); app.processEvents(); st("▶ 2,5 s gehalten")
S.sp_hc.setValue(359); QTest.mouseClick(S.b_hr, Qt.LeftButton); st("▶ über 359")
H.setFocus(); QTest.keyClick(H, Qt.Key_Left); QTest.keyClick(H, Qt.Key_Left, Qt.ShiftModifier); st("← und Umschalt+←")

