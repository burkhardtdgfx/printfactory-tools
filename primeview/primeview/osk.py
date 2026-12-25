"""Bildschirmtastatur (Windows-Touch-Tastatur) bei Touch-Bedienung.

Wird ein Eingabefeld mit dem Finger angetippt, blendet PrimeView die Touch-Tastatur von
Windows ein; verlässt der Fokus das Eingabefeld (Tippen auf die Seite, Enter, Esc), wird
sie wieder ausgeblendet – aber nur, wenn PrimeView sie selbst eingeblendet hat.
Mit Maus oder Tastatur passiert nichts.

Windows-Schnittstellen (ohne Zusatzpakete, über ctypes):
  ITipInvocation::Toggle            Tastatur ein-/ausschalten (TabTip, Windows 10/11)
  IFrameworkInputPane::Location     ist die Tastatur gerade sichtbar?
Läuft TabTip noch nicht, wird TabTip.exe gestartet.
"""
import os
import sys
import time

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QLineEdit,
                               QPlainTextEdit, QTextEdit)

TOUCH_WINDOW = 1.2      # s: so lange nach einer Touch-Berührung gilt ein Fokuswechsel als Touch

CLSID_UIHOST = "{4CE576FA-83DC-4F88-951C-9D0782B4E376}"
IID_TIPINVOCATION = "{37C994E7-432B-4834-A2F7-DCE1F13B834B}"
CLSID_INPUTPANE = "{D5120AA3-46BA-44C5-822D-CA8092C1FC72}"
IID_INPUTPANE = "{5752238B-24F0-495A-82F1-2FD593056796}"
TABTIP = os.path.join(os.environ.get("CommonProgramW6432") or
                      os.environ.get("CommonProgramFiles") or r"C:\Program Files\Common Files",
                      "microsoft shared", "ink", "TabTip.exe")


def is_editable(w):
    """Eingabefeld, in das man tippen kann?"""
    if w is None:
        return False
    if isinstance(w, QLineEdit):
        return not w.isReadOnly() and w.isEnabled()
    if isinstance(w, QAbstractSpinBox):
        return not w.isReadOnly() and w.isEnabled()
    if isinstance(w, (QTextEdit, QPlainTextEdit)):
        return not w.isReadOnly() and w.isEnabled()
    if isinstance(w, QComboBox):
        return w.isEditable() and w.isEnabled()
    return False


# ---------------------------------------------------------------------------
# Windows (COM über ctypes)
# ---------------------------------------------------------------------------
class _WinKeyboard:
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        self.wt = wintypes
        self.ole32 = ctypes.windll.ole32
        self.user32 = ctypes.windll.user32
        self.ole32.CoCreateInstance.restype = ctypes.c_long
        self.ole32.CoInitialize(None)

    # -- COM-Hilfen -----------------------------------------------------------
    def _guid(self, s):
        ct = self.ct

        class GUID(ct.Structure):
            _fields_ = [("a", ct.c_ulong), ("b", ct.c_ushort), ("c", ct.c_ushort),
                        ("d", ct.c_ubyte * 8)]
        g = GUID()
        self.ole32.CLSIDFromString(ct.c_wchar_p(s), ct.byref(g))
        return g

    def _create(self, clsid, iid):
        ct = self.ct
        p = ct.c_void_p()
        hr = self.ole32.CoCreateInstance(ct.byref(self._guid(clsid)), None, 0x1 | 0x4,
                                         ct.byref(self._guid(iid)), ct.byref(p))
        return p if hr == 0 and p.value else None

    def _call(self, p, index, argtypes, *args):
        ct = self.ct
        vtbl = ct.cast(p, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
        fn = ct.WINFUNCTYPE(ct.c_long, ct.c_void_p, *argtypes)(vtbl[index])
        return fn(p, *args)

    def _release(self, p):
        try:
            self._call(p, 2, [])
        except Exception:
            pass

    # -- Tastatur -------------------------------------------------------------
    def visible(self):
        """True/False – oder None, wenn Windows es nicht verrät."""
        ct = self.ct
        p = self._create(CLSID_INPUTPANE, IID_INPUTPANE)
        if p is None:
            return self._visible_by_window()
        try:
            r = self.wt.RECT()
            if self._call(p, 6, [ct.POINTER(self.wt.RECT)], ct.byref(r)) != 0:
                return self._visible_by_window()
            return (r.right - r.left) > 0 and (r.bottom - r.top) > 0
        finally:
            self._release(p)

    def _visible_by_window(self):
        h = self.user32.FindWindowW("IPTip_Main_Window", None)
        if not h:
            return False
        GWL_STYLE, WS_DISABLED = -16, 0x08000000
        style = self.user32.GetWindowLongW(h, GWL_STYLE)
        return bool(self.user32.IsWindowVisible(h)) and not (style & WS_DISABLED)

    def toggle(self):
        """Tastatur umschalten; False, wenn TabTip nicht erreichbar ist."""
        p = self._create(CLSID_UIHOST, IID_TIPINVOCATION)
        if p is None:
            return False
        try:
            return self._call(p, 3, [self.wt.HWND], self.user32.GetDesktopWindow()) == 0
        finally:
            self._release(p)

    def start_tabtip(self):
        try:
            if os.path.exists(TABTIP):
                os.startfile(TABTIP)
                return True
        except OSError:
            pass
        return False


# ---------------------------------------------------------------------------
class TouchKeyboard(QObject):
    """Beobachtet Touch-Eingaben und Fokuswechsel der ganzen Anwendung."""

    def __init__(self, app, enabled=True):
        super().__init__(app)
        self.enabled = enabled
        self.kb = None
        if sys.platform == "win32":
            try:
                self.kb = _WinKeyboard()
            except Exception:
                self.kb = None
        self.t_touch = 0.0
        self.shown_by_us = False
        app.installEventFilter(self)
        app.focusChanged.connect(self._on_focus)

    # ------------------------------------------------------------------
    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.TouchBegin:
            self.t_touch = time.monotonic()
        elif t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if _from_touch(e):
                self.t_touch = time.monotonic()
            else:
                self.t_touch = 0.0           # echte Maus
        return False

    def touch_recent(self):
        return time.monotonic() - self.t_touch <= TOUCH_WINDOW

    def _on_focus(self, _old, new):
        if not self.enabled or self.kb is None:
            return
        if is_editable(new):
            if self.touch_recent():
                QTimer.singleShot(0, self.show)
        elif self.shown_by_us:
            QTimer.singleShot(0, self.hide)

    # ------------------------------------------------------------------
    def show(self):
        kb = self.kb
        if kb is None or not is_editable(QApplication.focusWidget()):
            return
        try:
            if kb.visible():
                return
            if kb.toggle():
                self.shown_by_us = True
                return
            # TabTip läuft noch nicht: starten (blendet die Tastatur meist schon ein)
            if kb.start_tabtip():
                self.shown_by_us = True
                QTimer.singleShot(600, self._retry)
        except Exception:
            pass

    def _retry(self):
        try:
            if is_editable(QApplication.focusWidget()) and not self.kb.visible():
                self.kb.toggle()
        except Exception:
            pass

    def hide(self):
        kb = self.kb
        self.shown_by_us = False
        if kb is None or is_editable(QApplication.focusWidget()):
            return
        try:
            if kb.visible():
                kb.toggle()
        except Exception:
            pass


def _from_touch(e):
    try:
        from PySide6.QtGui import QInputDevice
        return e.device().type() == QInputDevice.DeviceType.TouchScreen
    except Exception:
        return False
