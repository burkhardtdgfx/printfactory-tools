"""Windows: Profil installieren (InstallColorProfile mit UAC), der Anzeige zuordnen,
Standby verhindern, laufende Programme prüfen.

Warum nicht `dispwin -I`: auf neuen Windows-11-Builds (26300) schlägt die Installation
durch Argyll fehl – auch als Administrator. InstallColorProfile (wie Rechtsklick auf die
.icm → „Profil installieren“) und ColorProfileAddDisplayAssociation funktionieren.
"""
import ctypes
import os
import subprocess
import sys
from ctypes import Structure, byref, c_int32, c_uint16, c_uint32, c_byte, c_void_p, sizeof

IS_WIN = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000


# ---------------------------------------------------------------------------
# Strukturen (UTF-16-Felder als c_uint16-Arrays → plattformunabhängige Größen)
# ---------------------------------------------------------------------------
class LUID(Structure):
    _fields_ = [("LowPart", c_uint32), ("HighPart", c_int32)]


class PATH_SOURCE(Structure):
    _fields_ = [("adapterId", LUID), ("id", c_uint32), ("modeInfoIdx", c_uint32),
                ("statusFlags", c_uint32)]


class PATH_TARGET(Structure):
    _fields_ = [("adapterId", LUID), ("id", c_uint32), ("modeInfoIdx", c_uint32),
                ("outputTechnology", c_int32), ("rotation", c_int32), ("scaling", c_int32),
                ("refreshNum", c_uint32), ("refreshDen", c_uint32),
                ("scanLineOrdering", c_int32), ("targetAvailable", c_int32),
                ("statusFlags", c_uint32)]


class PATH_INFO(Structure):
    _fields_ = [("sourceInfo", PATH_SOURCE), ("targetInfo", PATH_TARGET), ("flags", c_uint32)]


class MODE_INFO(Structure):
    _fields_ = [("infoType", c_int32), ("id", c_uint32), ("adapterId", LUID),
                ("data", c_byte * 48)]


class SOURCE_DEVICE_NAME(Structure):
    _fields_ = [("type", c_int32), ("size", c_uint32), ("adapterId", LUID), ("id", c_uint32),
                ("viewGdiDeviceName", c_uint16 * 32)]


class DISPLAY_DEVICE(Structure):
    _fields_ = [("cb", c_uint32), ("DeviceName", c_uint16 * 32),
                ("DeviceString", c_uint16 * 128), ("StateFlags", c_uint32),
                ("DeviceID", c_uint16 * 128), ("DeviceKey", c_uint16 * 128)]


def _dll(name):
    """WinDLL mit zuverlässigem GetLastError (ctypes.get_last_error)."""
    return ctypes.WinDLL(name, use_last_error=True)


def _wstr(arr):
    return "".join(chr(c) for c in arr).split("\0", 1)[0]


QDC_ONLY_ACTIVE_PATHS = 2
GET_SOURCE_NAME = 1
CLASS_MONITOR = 0x6D6E7472            # 'mntr'
SCOPE_USER = 1
CPT_ICC, CPST_NONE = 0, 4


# ---------------------------------------------------------------------------
# Standby verhindern (gilt für den aufrufenden Thread – aus dem GUI-Thread aufrufen)
# ---------------------------------------------------------------------------
def keep_awake(on):
    if not IS_WIN:
        return
    ES_CONTINUOUS, ES_SYSTEM, ES_DISPLAY = 0x80000000, 0x1, 0x2
    flags = ES_CONTINUOUS | (ES_SYSTEM | ES_DISPLAY if on else 0)
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(c_uint32(flags))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Laufende Programme
# ---------------------------------------------------------------------------
def running(names):
    """Welche der Programme (z. B. 'DisplayCAL.exe') laufen gerade?"""
    if not IS_WIN:
        return []
    try:
        r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=10,
                           creationflags=CREATE_NO_WINDOW)
        out = r.stdout.decode("mbcs", "replace").lower()
    except Exception:
        return []
    return [n for n in names if f'"{n.lower()}"' in out]


# ---------------------------------------------------------------------------
# Monitor-Infos
# ---------------------------------------------------------------------------
def _display_device(gdi):
    if not IS_WIN or not gdi:
        return None
    dd = DISPLAY_DEVICE()
    dd.cb = sizeof(DISPLAY_DEVICE)
    if ctypes.windll.user32.EnumDisplayDevicesW(ctypes.c_wchar_p(gdi), 0, byref(dd), 0):
        return dd
    return None


def monitor_name(gdi):
    dd = _display_device(gdi)
    return _wstr(dd.DeviceString) if dd else ""


# ---------------------------------------------------------------------------
# Profil installieren (braucht Administratorrechte)
# ---------------------------------------------------------------------------
def install_direct(path):
    """Im erhöhten Hilfsprozess: Profil (neu) installieren. Rückgabe: Exitcode."""
    if not IS_WIN:
        return 1
    mscms = _dll("mscms")
    mscms.InstallColorProfileW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    mscms.UninstallColorProfileW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int]
    mscms.UninstallColorProfileW(None, os.path.basename(path), 1)   # alte Fassung entfernen
    if mscms.InstallColorProfileW(None, path):
        return 0
    return ctypes.get_last_error() or 1


class SHELLEXECUTEINFOW(Structure):
    _fields_ = [("cbSize", c_uint32), ("fMask", c_uint32), ("hwnd", c_void_p),
                ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p),
                ("lpParameters", ctypes.c_wchar_p), ("lpDirectory", ctypes.c_wchar_p),
                ("nShow", c_int32), ("hInstApp", c_void_p), ("lpIDList", c_void_p),
                ("lpClass", ctypes.c_wchar_p), ("hkeyClass", c_void_p), ("dwHotKey", c_uint32),
                ("hIconOrMonitor", c_void_p), ("hProcess", c_void_p)]


def _self_command(args):
    """Programm + Parameter, um diese Anwendung mit `args` erneut zu starten."""
    if getattr(sys, "frozen", False):
        return sys.executable, subprocess.list2cmdline(args)
    run_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run.py")
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.isfile(pyw):
        py = pyw
    return py, subprocess.list2cmdline([run_py] + args)


def install_elevated(path):
    """Startet sich selbst mit „Als Administrator ausführen“ und installiert das Profil.
    Rückgabe: (ok, meldung)."""
    if not IS_WIN:
        return False, "nur unter Windows"
    file, params = _self_command(["--install-profile", os.path.abspath(path)])
    sei = SHELLEXECUTEINFOW()
    sei.cbSize = sizeof(SHELLEXECUTEINFOW)
    sei.fMask = 0x40 | 0x100                      # NOCLOSEPROCESS | NOASYNC
    sei.lpVerb = "runas"
    sei.lpFile = file
    sei.lpParameters = params
    sei.nShow = 0
    sh = _dll("shell32")
    sh.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    if not sh.ShellExecuteExW(byref(sei)):
        err = ctypes.get_last_error()
        if err == 1223:
            return False, "Administratorabfrage abgelehnt"
        return False, f"Start als Administrator fehlgeschlagen (Fehler {err})"
    k32 = ctypes.windll.kernel32
    k32.WaitForSingleObject.argtypes = [c_void_p, c_uint32]
    k32.GetExitCodeProcess.argtypes = [c_void_p, ctypes.POINTER(c_uint32)]
    k32.CloseHandle.argtypes = [c_void_p]
    k32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
    code = c_uint32(1)
    k32.GetExitCodeProcess(sei.hProcess, byref(code))
    k32.CloseHandle(sei.hProcess)
    if code.value == 0:
        return True, "installiert"
    return False, f"InstallColorProfile fehlgeschlagen (Code {code.value})"


# ---------------------------------------------------------------------------
# Zuordnen und als Standard setzen (Benutzerbereich, keine Administratorrechte)
# ---------------------------------------------------------------------------
def associate_modern(gdi, profile_name):
    """Windows 10 2004+ / 11: ColorProfileAddDisplayAssociation über Adapter-LUID + Source-ID."""
    if not IS_WIN:
        return "nur unter Windows"
    u32 = ctypes.windll.user32
    n_path, n_mode = c_uint32(0), c_uint32(0)
    rc = u32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, byref(n_path), byref(n_mode))
    if rc:
        return f"GetDisplayConfigBufferSizes Fehler {rc}"
    paths = (PATH_INFO * n_path.value)()
    modes = (MODE_INFO * n_mode.value)()
    rc = u32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, byref(n_path), paths, byref(n_mode),
                                modes, None)
    if rc:
        return f"QueryDisplayConfig Fehler {rc}"
    try:
        fn = ctypes.windll.mscms.ColorProfileAddDisplayAssociation
    except AttributeError:
        return "API nicht vorhanden"
    fn.argtypes = [c_int32, ctypes.c_wchar_p, LUID, c_uint32, c_int32, c_int32]
    fn.restype = c_int32
    for i in range(n_path.value):
        src = paths[i].sourceInfo
        req = SOURCE_DEVICE_NAME()
        req.type = GET_SOURCE_NAME
        req.size = sizeof(SOURCE_DEVICE_NAME)
        req.adapterId = src.adapterId
        req.id = src.id
        if u32.DisplayConfigGetDeviceInfo(byref(req)):
            continue
        if _wstr(req.viewGdiDeviceName).lower() != gdi.lower():
            continue
        hr = fn(SCOPE_USER, profile_name, src.adapterId, src.id, 1, 0)
        return "OK" if hr == 0 else "HRESULT 0x%08X" % (hr & 0xFFFFFFFF)
    return f"Anzeige {gdi} nicht gefunden"


def associate_wcs(gdi, profile_name):
    """Klassische WCS-Zuordnung über den Geräteschlüssel des Monitors."""
    dd = _display_device(gdi)
    if dd is None:
        return f"Monitor zu {gdi} nicht gefunden"
    key = "\\".join(_wstr(dd.DeviceKey).split("\\")[-2:])
    m = _dll("mscms")
    m.WcsSetUsePerUserProfiles.argtypes = [ctypes.c_wchar_p, c_uint32, c_int32]
    m.WcsAssociateColorProfileWithDevice.argtypes = [c_int32, ctypes.c_wchar_p, ctypes.c_wchar_p]
    m.WcsSetDefaultColorProfile.argtypes = [c_int32, ctypes.c_wchar_p, c_int32, c_int32,
                                            c_uint32, ctypes.c_wchar_p]
    m.WcsSetUsePerUserProfiles(key, CLASS_MONITOR, 1)
    if not m.WcsAssociateColorProfileWithDevice(SCOPE_USER, profile_name, key):
        return f"WcsAssociate Fehler {ctypes.get_last_error()}"
    if not m.WcsSetDefaultColorProfile(SCOPE_USER, key, CPT_ICC, CPST_NONE, 0, profile_name):
        return f"WcsSetDefault Fehler {ctypes.get_last_error()}"
    return "OK"


def associate(gdi, profile_name):
    """Beide Wege versuchen; Rückgabe (modern, wcs)."""
    out = []
    for fn in (associate_modern, associate_wcs):
        try:
            out.append(fn(gdi, profile_name))
        except Exception as e:                    # noqa: BLE001 – Meldung ins Protokoll
            out.append(f"Fehler: {e}")
    return tuple(out)
