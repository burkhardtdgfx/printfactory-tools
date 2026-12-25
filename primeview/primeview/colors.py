"""Farbmanagement: CMYK-Profil (ISO Coated v2) suchen, sRGB -> Monitor umrechnen."""
import glob
import json
import os
import re

from PIL import Image, ImageCms

from .settings import app_dir

ISO_RE = re.compile(r"iso.?coated.?v2", re.IGNORECASE)
FOGRA_RE = re.compile(r"fogra.?39|coated.?fogra", re.IGNORECASE)


def _proofview_folders():
    """Profilordner von ProofView (Installationsordner und eigene Ordner aus den Einstellungen)."""
    out = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            out.append(os.path.join(base, "ProofView", "profile"))
    try:
        cfg = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"),
                           "ProofView", "settings.json")
        with open(cfg, "r", encoding="utf-8") as f:
            out += [p for p in json.load(f).get("profile_folders", []) if isinstance(p, str)]
    except (OSError, ValueError):
        pass
    return out


def search_folders():
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return ([os.path.join(app_dir(), "profile")] + _proofview_folders()
            + [os.path.join(root, "System32", "spool", "drivers", "color")])


def _icc_files(folder):
    files = []
    for ext in ("*.icc", "*.icm", "*.ICC", "*.ICM"):
        files += glob.glob(os.path.join(folder, "**", ext), recursive=True)
    return sorted(set(files))


def _desc(path):
    try:
        return (ImageCms.getProfileDescription(path) or "").strip()
    except Exception:
        return ""


def _is_cmyk(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        return head[16:20] == b"CMYK"
    except OSError:
        return False


def find_cmyk_profile(preferred=""):
    """(Pfad, Beschreibung) des CMYK-Profils. Reihenfolge: Einstellung, ISO Coated v2
    (ohne 300 %-Variante bevorzugt), FOGRA39 als Ersatz. (None, None) = nichts gefunden."""
    if preferred and os.path.isfile(preferred) and _is_cmyk(preferred):
        return preferred, _desc(preferred) or os.path.basename(preferred)
    iso, fogra = [], []
    for folder in search_folders():
        if not folder or not os.path.isdir(folder):
            continue
        for f in _icc_files(folder):
            name = os.path.basename(f)
            if not _is_cmyk(f):
                continue
            d = _desc(f)
            if ISO_RE.search(name) or ISO_RE.search(d):
                iso.append((("300" in name) or ("300" in d), f, d))
            elif FOGRA_RE.search(name) or FOGRA_RE.search(d):
                fogra.append((0, f, d))
    for lst in (iso, fogra):
        if lst:
            lst.sort(key=lambda t: (t[0], len(t[1])))
            _, f, d = lst[0]
            return f, d or os.path.basename(f)
    return None, None


def monitor_profile(preferred=""):
    """Pfad oder ImageCmsProfile des Monitorprofils; None = sRGB-Monitor."""
    if preferred and os.path.isfile(preferred):
        return preferred
    try:
        prof = ImageCms.get_display_profile()
        if prof is not None:
            fn = getattr(prof, "filename", None) or getattr(prof.profile, "filename", None)
            if fn and os.path.isfile(fn):
                return fn
            return prof
    except Exception:
        pass
    return None


def profile_name(p):
    if p is None:
        return "sRGB"
    try:
        if isinstance(p, str):
            return _desc(p) or os.path.basename(p)
        return (p.profile.profile_description or "").strip() or "Monitorprofil"
    except Exception:
        return "Monitorprofil"


class MonitorTransform:
    """sRGB -> Monitor (relativ farbmetrisch mit Tiefenkompensierung)."""

    def __init__(self, mon):
        self.transform = None
        if mon is None:
            return
        try:
            srgb = ImageCms.createProfile("sRGB")
            self.transform = ImageCms.buildTransform(
                srgb, mon, "RGB", "RGB",
                renderingIntent=1, flags=0x2000)   # rel. farbmetrisch, Tiefenkompensierung
        except Exception:
            self.transform = None

    def apply(self, img):
        if self.transform is None:
            return img
        try:
            return ImageCms.applyTransform(img, self.transform)
        except Exception:
            return img


# ---- Einzelfarben umrechnen (seit 1.13.2, Punkt 173): Farbfelder „Farbe zuordnen“ und Statuszeile --------------
_CMYK = {"path": None, "xf": {}}


def set_cmyk_path(path):
    """CMYK-Profil der Seitenanzeige (None = MuPDF-Standard) – für die Farbfelder."""
    if path != _CMYK["path"]:
        _CMYK["path"] = path
        _CMYK["xf"] = {}


def cmyk_desc():
    p = _CMYK["path"]
    return (_desc(p) or os.path.basename(p)) if p else "MuPDF-Standard (ISO Coated v2 nicht gefunden)"


def _cms(kind):
    xf = _CMYK["xf"]
    if kind not in xf:
        try:
            cm = ImageCms.getOpenProfile(_CMYK["path"])
            srgb = ImageCms.createProfile("sRGB")
            if kind == "c2r":
                xf[kind] = ImageCms.buildTransform(cm, srgb, "CMYK", "RGB", renderingIntent=1)
            else:
                xf[kind] = ImageCms.buildTransform(srgb, cm, "RGB", "CMYK", renderingIntent=1)
        except Exception:
            xf[kind] = None
    return xf[kind]


def _b(v):
    return max(0, min(255, int(round(float(v) * 255))))


def cmyk_to_rgb(c, m, y, k):
    """CMYK (0–1) → sRGB (0–255) wie die Seitenanzeige: mit dem CMYK-Profil, sonst wie MuPDF."""
    vals = tuple(_b(v) for v in (c, m, y, k))
    if _CMYK["path"]:
        t = _cms("c2r")
        if t is not None:
            try:
                return tuple(ImageCms.applyTransform(Image.new("CMYK", (1, 1), vals), t).getpixel((0, 0)))[:3]
            except Exception:
                pass
    try:
        import pymupdf as fz
        pix = fz.Pixmap(fz.csCMYK, fz.IRect(0, 0, 1, 1), False)
        pix.set_pixel(0, 0, vals)
        return tuple(fz.Pixmap(fz.csRGB, pix).pixel(0, 0))[:3]
    except Exception:
        return tuple(int(round(255 * (1 - min(1.0, float(v) + float(k))))) for v in (c, m, y))


def rgb_to_cmyk(r, g, b):
    """sRGB (0–1) → CMYK (0–1) mit dem CMYK-Profil (relativ farbmetrisch), sonst wie MuPDF."""
    vals = tuple(_b(v) for v in (r, g, b))
    out = None
    if _CMYK["path"]:
        t = _cms("r2c")
        if t is not None:
            try:
                out = ImageCms.applyTransform(Image.new("RGB", (1, 1), vals), t).getpixel((0, 0))
            except Exception:
                out = None
    if out is None:
        try:
            import pymupdf as fz
            pix = fz.Pixmap(fz.csRGB, fz.IRect(0, 0, 1, 1), False)
            pix.set_pixel(0, 0, vals)
            out = fz.Pixmap(fz.csCMYK, pix).pixel(0, 0)
        except Exception:
            k = 1 - max(r, g, b)
            return (0.0, 0.0, 0.0, 1.0) if k >= 0.9999 else tuple((1 - x - k) / (1 - k) for x in (r, g, b)) + (k,)
    return tuple(v / 255.0 for v in out[:4])
