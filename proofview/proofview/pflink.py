"""Übergabe der geöffneten PDF an PrintFactory Layout / Editor (wie in PageView)."""
import os

PF_DEFAULTS = {
    "layout": r"C:\Program Files\PrintFactory\Layout.exe",
    "editor": r"C:\Program Files\PrintFactory\Editor.exe",
}
PF_NAMES = {"layout": "PrintFactory Layout", "editor": "PrintFactory Editor"}


def find_printfactory(which, custom=""):
    """Pfad zu Layout.exe / Editor.exe oder "" (eigene Einstellung > Standardpfad)."""
    exe = os.path.basename(PF_DEFAULTS[which])
    cands = [custom] if custom else []
    cands.append(PF_DEFAULTS[which])
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            cands.append(os.path.join(base, "PrintFactory", exe))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return ""


# ---------------------------------------------------------------------------
# „Öffnen mit“ nachbilden (PrintFactory Editor öffnet Dateien nur über die
# Windows-Dateiverknüpfung – z. B. per DDE –, nicht über die Befehlszeile)
# ---------------------------------------------------------------------------
def _progid_for(exe):
    """ProgID (z. B. 'Aurelon.PDF'), deren open-Befehl auf `exe` zeigt, sonst ''."""
    try:
        import winreg
    except ImportError:
        return ""
    want = os.path.normcase(os.path.abspath(exe))
    cands = ["Aurelon.PDF", "Applications\\" + os.path.basename(exe)]
    try:     # weitere ProgIDs aus .pdf\OpenWithProgids
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r".pdf\OpenWithProgids") as k:
            i = 0
            while True:
                try:
                    cands.append(winreg.EnumValue(k, i)[0])
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    for pid in cands:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, pid + r"\shell\open\command") as k:
                cmd = str(winreg.QueryValueEx(k, "")[0] or "")
        except OSError:
            continue
        path = cmd.split('"')[1] if cmd.startswith('"') else cmd.split(" ")[0]
        if os.path.normcase(os.path.abspath(os.path.expandvars(path))) == want:
            return pid
    return ""


def shell_open_with(exe, file_path):
    """Datei so öffnen, als hätte man im Explorer „Öffnen mit → exe“ gewählt.
    Gibt True zurück, wenn Windows den Aufruf angenommen hat."""
    pid = _progid_for(exe)
    if not pid:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class SHELLEXECUTEINFOW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong),
                        ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                        ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                        ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                        ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                        ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE),
                        ("hProcess", wintypes.HANDLE)]

        SEE_MASK_CLASSNAME, SEE_MASK_NOASYNC = 0x1, 0x100
        info = SHELLEXECUTEINFOW()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = SEE_MASK_CLASSNAME | SEE_MASK_NOASYNC
        info.lpVerb = "open"
        info.lpFile = os.path.abspath(file_path)
        info.lpDirectory = os.path.dirname(os.path.abspath(file_path))
        info.nShow = 1      # SW_SHOWNORMAL
        info.lpClass = pid
        return bool(ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)))
    except Exception:
        return False
