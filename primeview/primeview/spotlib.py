"""Sonderfarben-Bibliotheken (z. B. aus PrintFactory: CxF3-Dateien mit Lab-Werten).

Ordner standardmäßig C:\\Users\\Public\\PrintFactory\\Libraries. Gelesen werden *.cxf (CxF3,
ColorCIELab oder – bei den Folienbibliotheken – nur ReflectanceSpectrum, daraus wird Lab D50/2°
berechnet) und einfache CSV-Tabellen (Name;L;a;b). Namen werden tolerant verglichen
(Groß-/Kleinschreibung, Leerzeichen am Rand und doppelte Leerzeichen); optional werden
abgekürzte PANTONE-Namen („PANT 2955 C“, „PMS 2955C“, „2955 C“) zugeordnet.
"""
import csv
import os
import re
import xml.etree.ElementTree as ET

PF_LIBRARY_DIR = r"C:\Users\Public\PrintFactory\Libraries"
_cache = {}          # Pfad -> (mtime, Library)


# ASTM-E308-Gewichte für D50 / 2°, 380 … 730 nm in 10-nm-Schritten (Y(Weiß) = 1)
_W_D50_2 = (
    (3.9e-05, 1e-06, 0.000183),
    (0.000121, 3e-06, 0.000572),
    (0.000599, 1.7e-05, 0.002835),
    (0.002332, 6.2e-05, 0.011103),
    (0.007747, 0.000228, 0.037218),
    (0.016186, 0.000664, 0.079013),
    (0.024513, 0.001623, 0.123009),
    (0.027718, 0.003127, 0.146184),
    (0.024983, 0.00514, 0.143382),
    (0.017179, 0.007984, 0.113036),
    (0.008601, 0.012384, 0.073017),
    (0.002831, 0.01841, 0.041319),
    (0.000399, 0.029473, 0.024657),
    (0.000883, 0.046325, 0.014466),
    (0.005937, 0.06591, 0.00737),
    (0.015889, 0.083016, 0.004006),
    (0.028002, 0.091993, 0.001965),
    (0.042042, 0.096451, 0.000847),
    (0.056573, 0.094718, 0.000368),
    (0.07135, 0.089054, 0.000197),
    (0.085331, 0.081051, 0.000149),
    (0.092692, 0.068388, 0.000104),
    (0.098333, 0.058367, 7.3e-05),
    (0.094643, 0.047511, 3.5e-05),
    (0.080063, 0.035718, 1.6e-05),
    (0.059321, 0.024457, 5e-06),
    (0.041684, 0.016282, 2e-06),
    (0.026113, 0.009851, 0.0),
    (0.015414, 0.0057, 0.0),
    (0.008537, 0.003124, 0.0),
    (0.004332, 0.001574, 0.0),
    (0.001944, 0.000703, 0.0),
    (0.000969, 0.00035, 0.0),
    (0.0005, 0.00018, 0.0),
    (0.000221, 8e-05, 0.0),
    (0.000218, 7.9e-05, 0.0),
)
_WHITE_D50 = (0.964238, 1.0, 0.825129)


def spectrum_to_lab(values, start=380.0, inc=10.0):
    """Remissionsspektrum (0..1) -> CIELab D50/2° (ASTM E308)."""
    vals = [float(v) for v in values]
    if not vals:
        raise ValueError("leeres Spektrum")
    if max(vals) > 2.0:                       # in Prozent angegeben
        vals = [v / 100.0 for v in vals]
    X = Y = Z = 0.0
    for i, (wx, wy, wz) in enumerate(_W_D50_2):
        wl = 380.0 + 10.0 * i
        pos = (wl - start) / inc
        if pos <= 0:
            r = vals[0]
        elif pos >= len(vals) - 1:
            r = vals[-1]
        else:
            k = int(pos)
            t = pos - k
            r = vals[k] * (1 - t) + vals[k + 1] * t
        X += wx * r
        Y += wy * r
        Z += wz * r

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = (f(v / w) for v, w in zip((X, Y, Z), _WHITE_D50))
    return (round(116 * fy - 16, 2), round(500 * (fx - fy), 2), round(200 * (fy - fz), 2))


class Library:
    def __init__(self, path, title, colors, spectral=False):
        self.path = path
        self.title = title
        self.colors = colors            # norm-Name -> (Originalname, (L, a, b))
        self.spectral = spectral        # Lab aus Spektren berechnet
        self._similar = None

    def similar(self):
        """Index für abgekürzte PANTONE-Namen (nur Einträge, die mit PANTONE beginnen)."""
        if self._similar is None:
            idx = {}
            for k, v in self.colors.items():
                if k.startswith("pantone"):
                    sk = similar_key(k)
                    if sk:
                        idx.setdefault(sk, v)
            self._similar = idx
        return self._similar

    def __len__(self):
        return len(self.colors)


def norm(name):
    return " ".join(str(name).split()).casefold()


def default_dir():
    return PF_LIBRARY_DIR if os.path.isdir(PF_LIBRARY_DIR) else ""


def _read_cxf(path):
    root = ET.parse(path).getroot()
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag[:root.tag.index("}") + 1]
    title = None
    d = root.find(f".//{ns}FileInformation/{ns}Description")
    if d is not None and (d.text or "").strip():
        title = d.text.strip()
    specs, incs = {}, {}
    for cs in root.iter(f"{ns}ColorSpecification"):
        wr = cs.find(f".//{ns}WavelengthRange")
        if wr is not None and cs.get("Id"):
            try:
                specs[cs.get("Id")] = float(wr.get("StartWL", 380))
                incs[cs.get("Id")] = float(wr.get("Increment", 10))
            except ValueError:
                pass
    colors = {}
    n_spec = 0
    for obj in root.iter(f"{ns}Object"):
        name = obj.get("Name")
        if not name:
            continue
        lab = obj.find(f".//{ns}ColorCIELab")
        vals = None
        if lab is not None:
            try:
                vals = tuple(float(lab.find(f"{ns}{k}").text) for k in ("L", "A", "B"))
            except Exception:
                vals = None
        if vals is None:
            sp = obj.find(f".//{ns}ReflectanceSpectrum")
            if sp is None or not (sp.text or "").strip():
                continue
            try:
                start = float(sp.get("StartWL") or specs.get(sp.get("ColorSpecification"), 380))
                inc = incs.get(sp.get("ColorSpecification"), 10.0)
                vals = spectrum_to_lab(sp.text.split(), start, inc)
                n_spec += 1
            except Exception:
                continue
        colors.setdefault(norm(name), (name, vals))
    return Library(path, title or os.path.splitext(os.path.basename(path))[0], colors,
                   spectral=n_spec > 0)


def _read_csv(path):
    colors = {}
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = ";" if sample.count(";") >= sample.count(",") else ","
        for row in csv.reader(f, delimiter=delim):
            if len(row) < 4:
                continue
            try:
                vals = tuple(float(v.replace(",", ".")) if delim == ";" else float(v)
                             for v in row[1:4])
            except ValueError:
                continue                   # Kopfzeile
            colors.setdefault(norm(row[0]), (row[0], vals))
    return Library(path, os.path.splitext(os.path.basename(path))[0], colors)


def scan(folder):
    """Alle Bibliotheken im Ordner (auch Unterordner), sortiert nach Pfad."""
    libs = []
    if not folder or not os.path.isdir(folder):
        return libs
    for root, _dirs, files in os.walk(folder):
        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext not in (".cxf", ".csv"):
                continue
            p = os.path.join(root, fn)
            try:
                mt = os.path.getmtime(p)
                hit = _cache.get(p)
                if hit and hit[0] == mt:
                    lib = hit[1]
                else:
                    lib = _read_cxf(p) if ext == ".cxf" else _read_csv(p)
                    _cache[p] = (mt, lib)
            except Exception:
                continue
            if len(lib):
                libs.append(lib)
    libs.sort(key=lambda l: l.path.lower())
    return libs


def active(settings):
    """Aktive Bibliotheken in der eingestellten Reihenfolge."""
    folder = settings.spotlib_dir or default_dir()
    libs = scan(folder)
    order = {p: i for i, p in enumerate(settings.spotlib_order or [])}
    libs.sort(key=lambda l: (order.get(l.path, 10_000), l.path.lower()))
    off = set(settings.spotlib_off or [])
    return [l for l in libs if l.path not in off]


_SIM_PREFIX = re.compile(r"^(?:pantone|pant|pms|p(?=[\s.\-_]*\d))[\s.\-_]*(.+)$")
_SIM_BARE = re.compile(r"^\d{3,5}\s*-?\s*[a-z]{1,3}$")


def similar_key(name):
    """Vergleichsschlüssel für abgekürzte PANTONE-Namen oder None.
    „PANT 2955 C“, „PMS 2955C“, „Pantone 2955 c“, „2955 C“ -> „2955c“."""
    n = norm(name)
    m = _SIM_PREFIX.match(n)
    if m:
        rest = m.group(1)
    elif _SIM_BARE.match(n):
        rest = n
    else:
        return None
    rest = re.sub(r"[\s.\-_]+", "", rest)
    return rest or None


def lookup(name, libs, similar=False):
    """(Lab, Bibliothek, Originalname, ähnlich) des ersten Treffers oder None.
    Exakte Treffer haben Vorrang; mit similar=True werden danach abgekürzte
    PANTONE-Namen zugeordnet (ähnlich = True)."""
    k = norm(name)
    for lib in libs:
        hit = lib.colors.get(k)
        if hit:
            return hit[1], lib.title, hit[0], False
    if similar:
        sk = similar_key(name)
        if sk:
            for lib in libs:
                hit = lib.similar().get(sk)
                if hit:
                    return hit[1], lib.title, hit[0], True
    return None


_PANTONE_SUFFIX = re.compile(r"(?:(?<=\d)|\b)(C|U|CP|UP|M|Q|TCX|TPX|TPG|TCH|XGC|EC|HC|PC)$", re.I)


def name_problems(name):
    """Auffälligkeiten im Namen, die eine Farbbibliothek im RIP stolpern lassen."""
    out = []
    if name != name.strip():
        out.append("Leerzeichen am Anfang oder Ende")
    if "  " in name:
        out.append("doppelte Leerzeichen")
    n = " ".join(name.split())
    u = n.upper()
    if (u.startswith(("PANT ", "PANT.", "PMS", "P ")) or _SIM_BARE.match(n.casefold())):
        out.append("abgekürzter oder unvollständiger PANTONE-Name (Bibliotheken erwarten "
                   "„PANTONE … C“)")
    if u.startswith(("PANTONE", "PMS")) and not _PANTONE_SUFFIX.search(n):
        out.append("PANTONE-Name ohne übliche Endung (C, U, CP …) bzw. ohne Stufe")
    return out
