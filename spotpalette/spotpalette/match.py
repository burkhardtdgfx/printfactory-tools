"""Ähnlichste Spotfarben zu einem Lab-Wert suchen (ohne Qt).

Quellen:
  - Spotfarben-Bibliotheken wie in ProofView/PrimeView: Ordner, ausgeschaltete Bibliotheken und
    Reihenfolge aus %APPDATA%\\ProofView\\settings.json (spotlib_dir/_off/_order), sonst
    C:\\Users\\Public\\PrintFactory\\Libraries; gelesen werden *.cxf (CxF3, Lab oder Spektrum) und
    einfache CSV-Tabellen (Name;L;a;b) – wie spotlib.py.
  - die in SpotPalette geladenen Paletten (CMYK über das gewählte Profil, RGB über sRGB).

Abstand: CIEDE2000 (gleiche Formel wie spot_rating.delta_e2000) oder CIE76.

Art der Bibliothek (ab 1.5.2): Folie / Druckfarbe / Sonstige – automatisch über Hersteller- bzw.
Systemnamen im Titel und Dateinamen (guess_category), je Bibliothek änderbar (Einstellung lib_cat).
"""
import csv
import heapq
import json
import math
import os
import re

from . import convert

PF_LIBRARY_DIR = r"C:\Users\Public\PrintFactory\Libraries"
LIB_EXT = (".cxf", ".csv")
_cache = {}                 # Pfad -> (mtime, Library)


class Library:
    def __init__(self, path, title, colors, note=""):
        self.path = path
        self.title = title
        self.colors = colors        # [(Name, (L, a, b))]
        self.note = note
        self.category = ""          # "foil" | "print" | "other" (von libraries() gesetzt)
        self.auto_category = ""

    def __len__(self):
        return len(self.colors)


# ---------------------------------------------------------------------------
# Farbabstand
# ---------------------------------------------------------------------------
def delta_e76(lab1, lab2):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(lab1, lab2)))


def delta_e2000(lab1, lab2):
    """CIEDE2000 (wie spot_rating.delta_e2000 in ProofView/PMM-Analyzer)."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    Cm = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lm = (L1 + L2) / 2
    Cmp = (C1p + C2p) / 2
    if C1p * C2p == 0:
        hm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hm = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hm = (h1p + h2p + 360) / 2
    else:
        hm = (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hm - 30)) + 0.24 * math.cos(math.radians(2 * hm))
         + 0.32 * math.cos(math.radians(3 * hm + 6)) - 0.20 * math.cos(math.radians(4 * hm - 63)))
    dtheta = 30 * math.exp(-(((hm - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cmp ** 7 / (Cmp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lm - 50) ** 2 / math.sqrt(20 + (Lm - 50) ** 2)
    Sc = 1 + 0.045 * Cmp
    Sh = 1 + 0.015 * Cmp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                     + Rt * (dCp / Sc) * (dHp / Sh))


FORMULAS = {"de00": ("ΔE00", delta_e2000), "de76": ("ΔE76", delta_e76)}


# ---------------------------------------------------------------------------
# Bibliotheken
# ---------------------------------------------------------------------------
def proofview_config():
    """(Ordner, ausgeschaltete Pfade, Reihenfolge, gefunden) aus den ProofView-Einstellungen."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    p = os.path.join(base, "ProofView", "settings.json")
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
        found = True
    except (OSError, ValueError):
        d, found = {}, False
    return (d.get("spotlib_dir") or "", list(d.get("spotlib_off") or []),
            list(d.get("spotlib_order") or []), found)


def default_dir():
    return PF_LIBRARY_DIR if os.path.isdir(PF_LIBRARY_DIR) else ""


def _read_csv(path):
    colors = []
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = ";" if sample.count(";") >= sample.count(",") else ","
        for row in csv.reader(f, delimiter=delim):
            if len(row) < 4:
                continue
            try:
                vals = tuple(float(v.replace(",", ".")) if delim == ";" else float(v) for v in row[1:4])
            except ValueError:
                continue                    # Kopfzeile
            colors.append((row[0].strip(), vals))
    return Library(path, os.path.splitext(os.path.basename(path))[0], colors)


def _read_cxf(path):
    pal = convert.read_cxf(path)
    colors = [(sw.name, tuple(sw.values)) for sw in pal.swatches if sw.model == "LAB"]
    note = "Lab aus Spektren berechnet" if any("Remissionsspektrum" in w for w in pal.warnings) else ""
    return Library(path, pal.title, colors, note)


def read_library(path):
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    hit = _cache.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    try:
        lib = _read_cxf(path) if path.lower().endswith(".cxf") else _read_csv(path)
    except Exception:
        lib = None
    _cache[path] = (mt, lib)
    return lib


def scan(folder):
    """Alle Bibliotheken im Ordner (auch Unterordner)."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    for root, _dirs, files in os.walk(folder):
        for fn in sorted(files):
            if os.path.splitext(fn)[1].lower() in LIB_EXT:
                lib = read_library(os.path.join(root, fn))
                if lib is not None and len(lib):
                    out.append(lib)
    return out


def libraries(folder=None, include_off=False, overrides=None):
    """(Bibliotheken, Ordner, Anzahl ausgeschalteter) – Auswahl wie in ProofView/PrimeView.
    folder=None: Ordner aus den ProofView-Einstellungen bzw. PrintFactory-Standard.
    overrides: {cat_key(Pfad): Art} für die Einordnung Folie/Druckfarbe/Sonstige."""
    pv_dir, off, order, _found = proofview_config()
    folder = folder or pv_dir or default_dir()
    libs = scan(folder)
    rank = {p: i for i, p in enumerate(order)}
    libs.sort(key=lambda l: (rank.get(l.path, 10_000), l.path.lower()))
    offset = set(off)
    n_off = sum(1 for l in libs if l.path in offset)
    for l in libs:
        l.off = l.path in offset
    if not include_off:
        libs = [l for l in libs if not l.off]
    apply_categories(libs, overrides)
    return libs, folder, n_off


# ---------------------------------------------------------------------------
# Art der Bibliothek
# ---------------------------------------------------------------------------
CATEGORIES = ("foil", "print", "other")
CAT_TEXT = {"foil": "Folie", "print": "Druckfarbe", "other": "Sonstige"}
CAT_PLURAL = {"foil": "Folien", "print": "Druckfarben", "other": "Sonstige"}
CAT_SHORT = {"foil": "F", "print": "D", "other": "S"}

# Wortanfänge (klein geschrieben); geprüft werden Titel und Dateiname der Bibliothek.
FOIL_WORDS = (
    "oracal", "orafol", "oraguard", "oramask", "oralite", "x-film", "xfilm", "normex", "grafitack",
    "macal", "mactac", "macast", "pmf", "avery", "3m", "scotchcal", "arlon", "hexis", "metamark",
    "ri-mark", "rimark", "kiwalite", "kpmf", "ritrama", "aslan", "folie", "folien", "vinyl",
    "film", "wrap")
PRINT_WORDS = (
    "pantone", "pms", "hks", "toyo", "dic", "focoltone", "trumatch", "cmyk", "euroskala",
    "euroscale", "prozess", "process", "druckfarbe", "druckfarben", "fogra", "iso coated", "psocoated")
OTHER_WORDS = ("ral", "ncs", "rgb", "rdg", "sikkens", "brillux", "caparol")


def _words(text):
    """Text mit Wortgrenzen; Bindestrich-Wörter zusätzlich getrennt („Standard-RGB“ → „standard rgb“)."""
    t = re.sub(r"[^0-9a-zäöüß+-]+", " ", (text or "").lower())
    return f" {t} {t.replace('-', ' ')} "


def _has(text, words):
    t = _words(text)
    return next((w for w in words if f" {w}" in t), None)


def guess_category(lib):
    """(Art, Grund) aus Titel und Dateiname; Rückfall: nur Spektren → Folie, sonst Sonstige."""
    text = f"{lib.title} {os.path.splitext(os.path.basename(lib.path))[0]}"
    w = _has(text, FOIL_WORDS)
    if w:
        return "foil", f"Name enthält „{w}“"
    w = _has(text, OTHER_WORDS)
    if w and not _has(text, ("pantone", "hks")):
        return "other", f"Name enthält „{w}“"
    w = _has(text, PRINT_WORDS)
    if w:
        return "print", f"Name enthält „{w}“"
    if lib.note:
        return "foil", "Lab aus Spektren (wie die Folienbibliotheken von PrintFactory)"
    return "other", "nicht erkannt"


def cat_key(path):
    return os.path.normcase(os.path.normpath(path))


def apply_categories(libs, overrides=None):
    """Setzt lib.category / lib.auto_category; overrides: {cat_key(Pfad): Art}."""
    ov = overrides or {}
    for lib in libs:
        auto, why = guess_category(lib)
        lib.auto_category, lib.auto_reason = auto, why
        c = ov.get(cat_key(lib.path))
        lib.category = c if c in CATEGORIES else auto
    return libs


# ---------------------------------------------------------------------------
# Suche
# ---------------------------------------------------------------------------
def nearest(target, sources, n=10, formula="de00"):
    """sources: [(Quelle, [(Name, Lab)])] → [(ΔE, Name, Quelle, Lab)] aufsteigend, höchstens n."""
    fn = FORMULAS.get(formula, FORMULAS["de00"])[1]
    t = tuple(float(v) for v in target)

    def gen():
        for src, colors in sources:
            for name, lab in colors:
                yield (fn(t, lab), name, src, lab)
    return heapq.nsmallest(max(1, int(n)), gen(), key=lambda r: r[0])


def parse_lab(text):
    """„67,0 / 66,0 / 60,0“, „67 66 60“, „L 67 a 66 b 60“ → (L, a, b) oder None."""
    import re
    t = text.replace(",", ".")
    nums = re.findall(r"[-+]?\d+(?:\.\d+)?", t)
    if len(nums) != 3:
        return None
    L, a, b = (float(x) for x in nums)
    if not (0 <= L <= 100 and -128 <= a <= 128 and -128 <= b <= 128):
        return None
    return L, a, b
