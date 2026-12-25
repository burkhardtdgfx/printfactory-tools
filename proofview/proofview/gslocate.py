"""Ghostscript finden (Windows: gswin64c.exe, sonst gs).

Es werden alle Installationen gesammelt und die neueste genommen.
Versionen unter MIN_VERSION werden ignoriert (ältere Programme bringen oft
uralte Ghostscript-Versionen mit und tragen sie in den PATH ein).
"""
import glob
import os
import re
import shutil
import subprocess
import sys

from .settings import app_dir

MIN_VERSION = (9, 50)
_version_cache = {}


def no_window():
    """Unter Windows kein Konsolenfenster für Unterprozesse öffnen."""
    if sys.platform == "win32":
        return {"creationflags": 0x08000000}  # CREATE_NO_WINDOW
    return {}


def gs_version(gs):
    if not gs:
        return None
    if gs in _version_cache:
        return _version_cache[gs]
    v = None
    try:
        out = subprocess.run([gs, "--version"], capture_output=True, text=True,
                             timeout=15, **no_window())
        v = out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        v = None
    _version_cache[gs] = v
    return v


def version_tuple(v):
    if not v:
        return (0, 0)
    m = re.match(r"(\d+)\.(\d+)", v)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def is_usable(gs):
    return version_tuple(gs_version(gs)) >= MIN_VERSION


def all_candidates():
    found = []
    for sub in ("ghostscript/bin", "gs/bin"):
        for exe in ("gswin64c.exe", "gswin32c.exe", "gs"):
            p = os.path.join(app_dir(), sub, exe)
            if os.path.isfile(p):
                found.append(p)
    if sys.platform == "win32":
        roots = {os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramW6432", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")}
        for root in roots:
            if not root:
                continue
            for exe in ("gswin64c.exe", "gswin32c.exe"):
                found += glob.glob(os.path.join(root, "gs", "gs*", "bin", exe))
    for exe in ("gswin64c", "gswin32c", "gs"):
        p = shutil.which(exe)
        if p:
            found.append(p)
    seen, out = set(), []
    for p in found:
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def find_ghostscript(configured=""):
    """Gibt (pfad, problem) zurück. problem ist None oder ein Hinweistext."""
    if configured and os.path.isfile(configured):
        if is_usable(configured):
            return configured, None
        return None, (f"Der eingestellte Ghostscript ist Version {gs_version(configured) or '?'} "
                      f"– ProofView braucht mindestens {MIN_VERSION[0]}.{MIN_VERSION[1]}.")
    cands = all_candidates()
    usable = [p for p in cands if is_usable(p)]
    if usable:
        return max(usable, key=lambda p: version_tuple(gs_version(p))), None
    if cands:
        old = ", ".join(f"{gs_version(p) or '?'} ({p})" for p in cands)
        return None, (f"Gefunden wurde nur eine zu alte Ghostscript-Version: {old}. "
                      f"ProofView braucht mindestens {MIN_VERSION[0]}.{MIN_VERSION[1]}.")
    return None, "Ghostscript wurde nicht gefunden."
