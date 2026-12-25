"""Übergabe markierter Seiten an ProofView (neues Fenster, temporäre PDF)."""
import glob
import os
import re
import tempfile
import time

TEMP_MAX_AGE = 3 * 24 * 3600      # alte Übergabedateien nach 3 Tagen aufräumen


def temp_dir(sub="ProofView"):
    d = os.path.join(tempfile.gettempdir(), "PrimeView", sub)
    os.makedirs(d, exist_ok=True)
    return d


def cleanup_temp():
    """Alte Übergabedateien löschen; noch geöffnete Dateien bleiben einfach liegen."""
    try:
        now = time.time()
        files = (glob.glob(os.path.join(temp_dir(), "*.pdf"))
                 + glob.glob(os.path.join(temp_dir("PrintFactory"), "*.pdf"))
                 + glob.glob(os.path.join(temp_dir("CorelDRAW"), "*.pdf")))
        for f in files:
            try:
                if now - os.path.getmtime(f) > TEMP_MAX_AGE:
                    os.remove(f)
            except OSError:
                pass
    except OSError:
        pass


def _registry_candidates():
    out = []
    try:
        import winreg
    except ImportError:
        return out
    keys = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
    for root, sub in keys:
        try:
            k = winreg.OpenKey(root, sub)
        except OSError:
            continue
        with k:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, name) as e:
                        def val(v):
                            try:
                                return str(winreg.QueryValueEx(e, v)[0] or "")
                            except OSError:
                                return ""
                        if not val("DisplayName").lower().startswith("proofview"):
                            continue
                        loc = val("InstallLocation")
                        if loc:
                            out.append(os.path.join(loc, "ProofView.exe"))
                        icon = val("DisplayIcon").split(",")[0].strip('"')
                        if icon.lower().endswith(".exe"):
                            out.append(icon)
                except OSError:
                    continue
    return out


def find_proofview(custom=""):
    """Pfad zu ProofView.exe oder "" (eigene Einstellung > Registry > Programmordner)."""
    cands = [custom] if custom else []
    cands += _registry_candidates()
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            cands.append(os.path.join(base, "ProofView", "ProofView.exe"))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return ""


def page_label(numbers):
    """[1,2,3,7,9,10] -> '1-3,7,9-10'"""
    nums = sorted(set(numbers))
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(parts)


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


COREL_EXE = "CorelDRW.exe"


def _version_key(path):
    """Sortierschlüssel nach Versionsnummern im Pfad (z. B. „2019“, „2024“, „21.0“)."""
    return [int(n) for n in re.findall(r"\d+", path)] or [0]


def find_coreldraw(custom=""):
    r"""Pfad zu CorelDRW.exe oder "" – eigene Einstellung > App Paths (Registry) > neueste
    Installation unter Programme\Corel\…\Programs64 bzw. Programs."""
    cands = [custom] if custom else []
    try:
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
                                          "\\" + COREL_EXE) as k:
                    v, _t = winreg.QueryValueEx(k, "")
                    if v:
                        cands.append(os.path.expandvars(str(v).strip('"')))
            except OSError:
                pass
    except ImportError:
        pass
    found = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 r"C:\Program Files"):
        if base:
            for sub in ("Programs64", "Programs"):
                found += glob.glob(os.path.join(base, "Corel", "*", sub, COREL_EXE))
    cands += sorted(set(found), key=_version_key, reverse=True)
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return ""


COREL_LOG = "_corel_open.log"
COREL_FAIL = "FEHLER:"
COREL_OK = "OK geoeffnet"


def _corel_layers_off(doc, names, L):
    """Markierungsebenen in CorelDRAW auf „nicht drucken/exportieren“ setzen (Layer.Printable = False).
    Die PDF-Einstellung „Druck: aus“ der Ebene übernimmt CorelDRAW beim Öffnen nicht."""
    names = set(names)
    done = 0

    def walk(layers):
        nonlocal done
        try:
            n = int(layers.Count)
        except Exception:
            return
        for j in range(1, n + 1):
            try:
                lay = layers.Item(j)
                if str(lay.Name) in names:
                    lay.Printable = False
                    done += 1
            except Exception as e:
                L(f"Ebene {j}: {e}")
    try:
        pages = doc.Pages
        for i in range(1, int(pages.Count) + 1):
            walk(pages.Item(i).Layers)
    except Exception as e:
        L(f"Seiten: {e}")
    try:
        walk(doc.MasterPage.Layers)       # falls CorelDRAW die Ebenen als Masterebenen anlegt
    except Exception:
        pass
    L(f"Ebenen nicht druckbar: {done}")
    return done


CDR_MAXIMIZED = 3          # cdrWindowState.cdrWindowMaximized


def _corel_hwnd(app, L):
    """Fensterhandle des CorelDRAW-Hauptfensters: AppWindow.Handle, sonst das größte sichtbare
    Fenster eines Prozesses CorelDRW.exe."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    def desc(h):
        cls = ctypes.create_unicode_buffer(256)
        tit = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(h, cls, 256)
        u.GetWindowTextW(h, tit, 256)
        return f"{h} [{cls.value}] „{tit.value[:60]}“"

    try:
        h = int(app.AppWindow.Handle)
        if h and u.IsWindow(h):
            # AppWindow.Handle ist bei CorelDRAW nicht unbedingt der äußere Rahmen (1.7.3: maximiert
            # wurde ein inneres Fenster) – zum obersten Fenster der Kette gehen
            root = u.GetAncestor(h, 2) or h                     # GA_ROOT
            owner = u.GetWindow(root, 4)                         # GW_OWNER
            while owner and u.IsWindowVisible(owner):
                root, owner = owner, u.GetWindow(owner, 4)
            L(f"AppWindow.Handle {desc(h)} → Rahmen {desc(root)}")
            if u.IsWindowVisible(root):
                return root
    except Exception as e:
        L(f"AppWindow.Handle: {e}")
    k = ctypes.windll.kernel32
    found = []

    def exe_of(hwnd):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        hp = k.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not hp:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            if k.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(n)):
                return os.path.basename(buf.value).lower()
        finally:
            k.CloseHandle(hp)
        return ""

    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _l):
        try:
            if u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd) > 0 \
                    and exe_of(hwnd) == "coreldrw.exe":
                r = wintypes.RECT()
                u.GetWindowRect(hwnd, ctypes.byref(r))
                found.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
        except Exception:
            pass
        return True
    u.EnumWindows(PROC(cb), 0)
    if found:
        h = max(found)[1]
        L(f"Fenster per Prozesssuche: {desc(h)}")
        return h
    return None


def _win_maximize_front(hwnd, L):
    """Fenster maximieren und nach vorne holen. PrimeView ist in diesem Moment das Vordergrundprogramm und
    darf deshalb den Fokus abgeben; zusätzlich Eingabe-Anbindung an den Vordergrund-Thread und der
    Alt-Tasten-Trick, falls Windows die Übergabe sonst sperrt."""
    import ctypes
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    try:
        u.AllowSetForegroundWindow(-1)                       # ASFW_ANY
    except Exception:
        pass
    u.ShowWindow(hwnd, 3)                                    # SW_MAXIMIZE
    fg = u.GetForegroundWindow()
    me = k.GetCurrentThreadId()
    other = u.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if other and other != me:
        attached = bool(u.AttachThreadInput(me, other, True))
    try:
        u.keybd_event(0x12, 0, 0, 0)                         # Alt drücken …
        u.keybd_event(0x12, 0, 2, 0)                         # … und loslassen
        u.BringWindowToTop(hwnd)
        ok = bool(u.SetForegroundWindow(hwnd))
    finally:
        if attached:
            u.AttachThreadInput(me, other, False)
    L(f"Fenster maximiert: {bool(u.IsZoomed(hwnd))}, Vordergrund: {ok}")
    return ok


def _corel_maximize(app, doc, L):
    """CorelDRAW-Programmfenster maximieren und nach vorne holen, Dokumentfenster maximieren, auf die
    ganze Seite zoomen. Ein frisch per Automation gestartetes CorelDRAW baut sein Fenster erst noch auf –
    deshalb bis 10 s auf ein sichtbares Hauptfenster warten. Jeder Schritt für sich (Protokoll)."""
    import time
    ok = False
    hwnd = None
    if os.name == "nt":
        for _i in range(20):
            try:
                hwnd = _corel_hwnd(app, L if _i == 0 else (lambda t: None))
                import ctypes
                if hwnd and ctypes.windll.user32.IsWindowVisible(hwnd):
                    break
            except Exception as e:
                L(f"Fenster suchen: {e}")
            time.sleep(0.5)
        if hwnd:
            try:
                ok = _win_maximize_front(hwnd, L)
            except Exception as e:
                L(f"Maximieren: {e}")
        else:
            L("CorelDRAW-Fenster nicht gefunden")
    if not hwnd:
        try:                                   # nur ohne Windows-Fensterhandle (Werte der Aufzählung unsicher)
            app.AppWindow.WindowState = CDR_MAXIMIZED
        except Exception as e:
            L(f"AppWindow.WindowState: {e}")
    win = None
    try:
        win = doc.ActiveWindow
    except Exception:
        try:
            win = app.ActiveWindow
        except Exception as e:
            L(f"ActiveWindow: {e}")
    if win is not None:
        try:
            win.ActiveView.ToFitPage()
        except Exception as e:
            L(f"ToFitPage: {e}")
    return hwnd


def _watch_maximized(hwnd, L, secs=10.0):
    """Fenster eine Weile beobachten und wieder maximieren, falls CorelDRAW seine gespeicherte Größe
    herstellt. Läuft NACH dem Trennen der Automation: CorelDRAW springt genau dann zurück (1.7.5:
    während der Verbindung blieb es maximiert, beim Trennen sprang es zurück)."""
    import ctypes
    import time
    from ctypes import wintypes
    u = ctypes.windll.user32

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    def fills_screen():
        """Deckt das Fenster den Arbeitsbereich seines Bildschirms ab? (IsZoomed allein reicht nicht,
        wenn ein Programm die Größe bei gesetztem Maximiert-Stil ändert.)"""
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        mon = u.MonitorFromWindow(hwnd, 2)               # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return True
        w = mi.rcWork
        return (r.right - r.left) >= (w.right - w.left) - 4 and (r.bottom - r.top) >= (w.bottom - w.top) - 4

    again = 0
    t_end = time.time() + secs
    while time.time() < t_end:
        time.sleep(0.2)
        try:
            if not u.IsWindow(hwnd):
                break
            if u.IsIconic(hwnd):
                continue
            if not u.IsZoomed(hwnd):
                u.ShowWindow(hwnd, 3)                    # SW_MAXIMIZE
                again += 1
            elif not fills_screen():
                u.ShowWindow(hwnd, 9)                    # SW_RESTORE, dann wieder maximieren
                u.ShowWindow(hwnd, 3)
                again += 1
        except Exception as e:
            L(f"Nachprüfen: {e}")
            break
    L(f"nach dem Trennen erneut maximiert: {again}×, jetzt maximiert: {bool(u.IsZoomed(hwnd))}")


def _corel_worker(exe, pdf_path, log, layers_off=()):
    """Läuft in einem eigenen Thread: CorelDRAW per Automation (COM, comtypes) holen bzw. starten und
    die PDF mit OpenDocument öffnen. Ohne PowerShell (Virenscanner blockieren versteckte Skripte).
    Ein über die Automation gestartetes CorelDRAW bleibt nach dem Trennen offen (getestet 13.11.2026)."""
    import time

    def L(t):
        try:
            with open(log, "a", encoding="utf-8") as f:
                f.write(time.strftime("%H:%M:%S ") + t + "\n")
        except OSError:
            pass
    app = doc = None
    hwnd = None
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
    except Exception as e:
        L(f"{COREL_FAIL} Automation nicht verfügbar ({e})")
        _start_exe(exe, pdf_path)
        return
    try:
        try:
            app = comtypes.client.GetActiveObject("CorelDRAW.Application", dynamic=True)
            L("CorelDRAW laeuft bereits")
        except Exception:
            L("Starte CorelDRAW per Automation")
            app = comtypes.client.CreateObject("CorelDRAW.Application", dynamic=True)
        try:
            app.Visible = True
        except Exception:
            pass
        last = None
        for _i in range(120):                       # bis 60 s, falls CorelDRAW noch beschäftigt ist
            try:
                doc = app.OpenDocument(pdf_path)
                break
            except Exception as e:
                if last is None:
                    L(f"warte: {e}")
                last = e
                time.sleep(0.5)
        if doc is None:
            raise RuntimeError(f"OpenDocument fehlgeschlagen ({last})")
        if layers_off:
            _corel_layers_off(doc, layers_off, L)
        hwnd = _corel_maximize(app, doc, L)
        try:
            app.AppWindow.Activate()
        except Exception:
            pass
        L(COREL_OK)
    except Exception as e:
        L(f"{COREL_FAIL} {e}")
        _start_exe(exe, pdf_path)
    finally:
        doc = app = None
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass
    if hwnd and os.name == "nt":
        _watch_maximized(hwnd, L)


def _start_exe(exe, pdf_path):
    """Rückfall: CorelDRAW mit der Datei als Parameter (CorelDRAW importiert dann auf eine Standardseite)."""
    if not exe:
        return
    import subprocess
    try:
        subprocess.Popen([exe, pdf_path], close_fds=True)
    except OSError:
        pass


def open_in_coreldraw(exe, pdf_path, layers_off=()):
    """PDF in CorelDRAW ÖFFNEN wie „Datei → Öffnen“ (Seitenformat und Ebenen der PDF bleiben) – per
    Automation im Hintergrund-Thread. Jeder Schritt steht in _corel_open.log neben der Datei.
    Nur Windows; gibt True zurück, wenn der Versuch gestartet wurde."""
    if os.name != "nt":
        return False
    import threading
    log = os.path.join(os.path.dirname(pdf_path), COREL_LOG)
    try:
        os.remove(log)
    except OSError:
        pass
    threading.Thread(target=_corel_worker, args=(exe, pdf_path, log, tuple(layers_off)),
                     daemon=False).start()
    return True


def temp_target(doc_path, numbers, sub="ProofView", suffix=""):
    base = os.path.splitext(os.path.basename(doc_path))[0] + suffix
    base = re.sub(r'[<>:"/\\|?*,]', "_", base)[:80]
    # keine Kommas im Dateinamen – manche Programme werten sie als Trennzeichen
    label = page_label(numbers).replace(",", "_")
    if len(label) > 40:
        label = f"{min(numbers)}-{max(numbers)}_{len(numbers)}S"
    d = temp_dir(sub)
    cand = os.path.join(d, f"{base}_S{label}.pdf")
    k = 2
    while os.path.exists(cand):
        # eine noch in ProofView geöffnete Datei nicht überschreiben
        try:
            os.remove(cand)
            break
        except OSError:
            cand = os.path.join(d, f"{base}_S{label}_{k}.pdf")
            k += 1
    return cand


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
