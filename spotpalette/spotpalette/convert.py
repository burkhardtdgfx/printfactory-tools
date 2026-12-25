"""Paletten lesen (ASE, CxF3, CorelDRAW-XML/-CPL) und als CorelDRAW-XML bzw. CxF3 schreiben.

Interne Werte je Farbe (Swatch.values):
    LAB   L 0..100, a/b in Lab-Einheiten (D50)
    CMYK  0..1
    RGB   0..1
    GRAY  0..1 (0 = Schwarz, 1 = Weiß)

CorelDRAW-XML: alle tints 0..1; LAB als L/100, (a+128)/255, (b+128)/255
(Corel SDK, „Creating color palettes“). Volltonfarbe = eigener <cs>-Eintrag in
<colorspaces>, die Palettenfarbe verweist per Name darauf (tints="1").
"""
import datetime
import os
import re
import struct
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import quoteattr

SUPPORTED_EXT = (".ase", ".xml", ".cpl", ".cxf")
MODELS = ("LAB", "CMYK", "RGB", "GRAY")


@dataclass
class Swatch:
    name: str
    model: str          # LAB | CMYK | RGB | GRAY
    values: tuple
    spot_in_source: bool = False


@dataclass
class Palette:
    path: str
    kind: str                       # "ASE" | "Corel-XML"
    title: str
    swatches: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    languages: list = field(default_factory=list)   # mehrsprachige Corel-Palette: verfügbare Sprachen

    @property
    def models(self):
        seen = []
        for s in self.swatches:
            if s.model not in seen:
                seen.append(s.model)
        return seen

    @property
    def spot_count(self):
        return sum(1 for s in self.swatches if s.spot_in_source)


class PaletteError(Exception):
    pass


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------
def read_palette(path, lang="DE"):
    """lang: Sprache für mehrsprachige CorelDRAW-Paletten (Namen über resid/<localization>)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".ase":
        return read_ase(path)
    if ext == ".xml":
        return read_corel_xml(path, lang)
    if ext == ".cpl":
        return read_cpl(path)
    if ext == ".cxf":
        return read_cxf(path)
    raise PaletteError("Dateityp wird nicht unterstützt (nur .ase, .cxf, CorelDRAW-.xml und -.cpl)")


def read_ase(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"ASEF" or len(data) < 12:
        raise PaletteError("keine Adobe-Swatch-Exchange-Datei")
    nblocks = struct.unpack(">I", data[8:12])[0]
    pos, title = 12, ""
    pal = Palette(path, "ASE", "")
    try:
        for _ in range(nblocks):
            btype, blen = struct.unpack(">HI", data[pos:pos + 6])
            body = data[pos + 6:pos + 6 + blen]
            pos += 6 + blen
            if btype not in (0x0001, 0xC001):
                continue                                    # Gruppenende o. Ä.
            nlen = struct.unpack(">H", body[:2])[0]
            name = body[2:2 + nlen * 2].decode("utf-16-be", "replace").rstrip("\x00").strip()
            if btype == 0xC001:                             # Gruppenanfang
                title = title or name
                continue
            p = 2 + nlen * 2
            model = body[p:p + 4].decode("ascii", "replace").strip().upper()
            p += 4
            n = {"CMYK": 4, "RGB": 3, "LAB": 3, "GRAY": 1}.get(model)
            if n is None:
                pal.warnings.append(f"„{name}“: Farbmodell {model or '?'} übersprungen")
                continue
            vals = struct.unpack(">" + "f" * n, body[p:p + 4 * n])
            ctype = struct.unpack(">H", body[p + 4 * n:p + 4 * n + 2])[0] if len(body) >= p + 4 * n + 2 else 2
            if model == "LAB":                              # ASE: L 0..1
                vals = (vals[0] * 100.0, vals[1], vals[2])
            pal.swatches.append(Swatch(name, model, tuple(vals), ctype == 1))
    except struct.error:
        pal.warnings.append("Datei endet unerwartet – nur die vollständigen Farben wurden gelesen")
    pal.title = title or os.path.splitext(os.path.basename(path))[0]
    return pal


# ---------------------------------------------------------------------------
# CxF3 (z. B. PrintFactory-Bibliotheken unter C:\\Users\\Public\\PrintFactory\\Libraries)
# Je Object: ColorCIELab, sonst ReflectanceSpectrum (→ Lab D50/2° nach ASTM E308, wie
# spotlib.spectrum_to_lab in ProofView), sonst ColorCMYK / ColorSRGB / ColorRGB.
# ---------------------------------------------------------------------------
# ASTM-E308-Gewichte für D50 / 2°, 380 … 730 nm in 10-nm-Schritten (Y(Weiß) = 1)
_W_D50_2 = (
    (3.9e-05, 1e-06, 0.000183), (0.000121, 3e-06, 0.000572), (0.000599, 1.7e-05, 0.002835),
    (0.002332, 6.2e-05, 0.011103), (0.007747, 0.000228, 0.037218), (0.016186, 0.000664, 0.079013),
    (0.024513, 0.001623, 0.123009), (0.027718, 0.003127, 0.146184), (0.024983, 0.00514, 0.143382),
    (0.017179, 0.007984, 0.113036), (0.008601, 0.012384, 0.073017), (0.002831, 0.01841, 0.041319),
    (0.000399, 0.029473, 0.024657), (0.000883, 0.046325, 0.014466), (0.005937, 0.06591, 0.00737),
    (0.015889, 0.083016, 0.004006), (0.028002, 0.091993, 0.001965), (0.042042, 0.096451, 0.000847),
    (0.056573, 0.094718, 0.000368), (0.07135, 0.089054, 0.000197), (0.085331, 0.081051, 0.000149),
    (0.092692, 0.068388, 0.000104), (0.098333, 0.058367, 7.3e-05), (0.094643, 0.047511, 3.5e-05),
    (0.080063, 0.035718, 1.6e-05), (0.059321, 0.024457, 5e-06), (0.041684, 0.016282, 2e-06),
    (0.026113, 0.009851, 0.0), (0.015414, 0.0057, 0.0), (0.008537, 0.003124, 0.0),
    (0.004332, 0.001574, 0.0), (0.001944, 0.000703, 0.0), (0.000969, 0.00035, 0.0),
    (0.0005, 0.00018, 0.0), (0.000221, 8e-05, 0.0), (0.000218, 7.9e-05, 0.0),
)
_WHITE_D50 = (0.964238, 1.0, 0.825129)


def spectrum_to_lab(values, start=380.0, inc=10.0):
    """Remissionsspektrum (0..1 oder %) → CIELab D50/2° (ASTM E308)."""
    vals = [float(v) for v in values]
    if not vals:
        raise ValueError("leeres Spektrum")
    if max(vals) > 2.0:
        vals = [v / 100.0 for v in vals]
    X = Y = Z = 0.0
    for i, (wx, wy, wz) in enumerate(_W_D50_2):
        pos = (380.0 + 10.0 * i - start) / inc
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


def _cxf_num(el, ns, *keys):
    out = []
    for k in keys:
        c = el.find(f"{ns}{k}")
        if c is None or not (c.text or "").strip():
            return None
        out.append(float(c.text.replace(",", ".")))
    return out


def read_cxf(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        raise PaletteError(f"XML fehlerhaft: {e}")
    ns = root.tag[:root.tag.index("}") + 1] if root.tag.startswith("{") else ""
    if not root.tag.endswith("CxF"):
        raise PaletteError("keine CxF-Datei (Wurzelelement ist nicht <CxF>)")
    d = root.find(f".//{ns}FileInformation/{ns}Description")
    title = (d.text or "").strip() if d is not None else ""
    pal = Palette(path, "CxF", title or os.path.splitext(os.path.basename(path))[0])
    starts, incs, illum = {}, {}, {}
    for cs in root.iter(f"{ns}ColorSpecification"):
        cid = cs.get("Id")
        if not cid:
            continue
        wr = cs.find(f".//{ns}WavelengthRange")
        if wr is not None:
            try:
                starts[cid] = float(wr.get("StartWL", 380))
                incs[cid] = float(wr.get("Increment", 10))
            except ValueError:
                pass
        ill = cs.find(f".//{ns}TristimulusSpec/{ns}Illuminant")
        obs = cs.find(f".//{ns}TristimulusSpec/{ns}Observer")
        if ill is not None:
            illum[cid] = ((ill.text or "").strip(), (obs.text or "").strip() if obs is not None else "")
    n_spec, skipped, other_ill = 0, [], set()
    for obj in root.iter(f"{ns}Object"):
        name = (obj.get("Name") or "").strip()
        if not name:
            continue
        sw = None
        lab = obj.find(f".//{ns}ColorCIELab")
        if lab is not None:
            v = _cxf_num(lab, ns, "L", "A", "B")
            if v is not None:
                sw = Swatch(name, "LAB", tuple(v))
                ill = illum.get(lab.get("ColorSpecification"))
                if ill and ill[0] and ill[0].upper() != "D50":
                    other_ill.add(ill[0])
        if sw is None:
            sp = obj.find(f".//{ns}ReflectanceSpectrum")
            if sp is not None and (sp.text or "").strip():
                cid = sp.get("ColorSpecification")
                try:
                    start = float(sp.get("StartWL") or starts.get(cid, 380.0))
                    lab3 = spectrum_to_lab(sp.text.split(), start, incs.get(cid, 10.0))
                    sw = Swatch(name, "LAB", lab3)
                    n_spec += 1
                except (ValueError, ZeroDivisionError):
                    sw = None
        if sw is None:
            c = obj.find(f".//{ns}ColorCMYK")
            v = _cxf_num(c, ns, "Cyan", "Magenta", "Yellow", "Black") if c is not None else None
            if v is not None:
                sw = Swatch(name, "CMYK", tuple(min(100.0, max(0.0, x)) / 100.0 for x in v))
        if sw is None:
            for tag in ("ColorSRGB", "ColorRGB", "ColorAdobeRGB"):
                c = obj.find(f".//{ns}{tag}")
                v = _cxf_num(c, ns, "R", "G", "B") if c is not None else None
                if v is not None:
                    scale = 255.0 if max(v) > 1.0 else 1.0
                    sw = Swatch(name, "RGB", tuple(x / scale for x in v))
                    break
        if sw is None:
            skipped.append(name)
            continue
        sw.spot_in_source = True
        pal.swatches.append(sw)
    if n_spec:
        pal.warnings.append(f"{n_spec} Farbe(n) ohne Lab-Wert – Lab D50/2° aus dem Remissionsspektrum "
                            "berechnet (ASTM E308)")
    if other_ill:
        pal.warnings.append("Lab-Werte für Lichtart " + ", ".join(sorted(other_ill)) +
                            " (nicht D50) – CorelDRAW und der RIP erwarten D50")
    if skipped:
        pal.warnings.append(f"{len(skipped)} Farbe(n) ohne lesbare Farbwerte übersprungen: "
                            + ", ".join(skipped[:5]) + (" …" if len(skipped) > 5 else ""))
    if not pal.swatches:
        raise PaletteError("keine lesbaren Farben gefunden")
    return pal


def _natural_key(name):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.casefold())
            for t in re.split(r"(\d+)", name) if t]


def natural_sorted(swatches):
    """1, 2 … 10 statt 1, 10, 2 (z. B. HKS-Bibliotheken aus PrintFactory)."""
    return sorted(swatches, key=lambda s: _natural_key(s.name))


def is_lexically_numbered(swatches):
    """True, wenn die Namen Nummern enthalten und natürliches Sortieren die Reihenfolge ändert."""
    names = [s.name for s in swatches]
    if len(names) < 3 or not all(re.search(r"\d", n) for n in names):
        return False
    return [s.name for s in natural_sorted(swatches)] != names and sorted(names) == names


# CorelDRAW-.cpl (binär, Kennung 0xDCDD): Kopf mit Abschnittstabelle (Name, Palettentyp, Anzahl),
# je Farbe: u16 Modell, u16 Modell 2, 4 Byte (unbekannt, bisher 0), 4 Byte Farbwert, u8 Namenslänge,
# Name UTF-16LE. Farbwerte: RGB als B, G, R, 0; CMYK als C, M, Y, K.
CPL_MODELS = {2: "CMYK%", 3: "CMYK255", 4: "CMY255", 5: "RGB", 17: "CMYK255"}


def _cpl_values(model, b):
    kind = CPL_MODELS.get(model)
    if kind == "RGB":
        return "RGB", (b[2] / 255.0, b[1] / 255.0, b[0] / 255.0)
    if kind == "CMYK%":
        return "CMYK", tuple(min(100, x) / 100.0 for x in b[:4])
    if kind == "CMYK255":
        return "CMYK", tuple(x / 255.0 for x in b[:4])
    if kind == "CMY255":
        return "CMYK", (b[0] / 255.0, b[1] / 255.0, b[2] / 255.0, 0.0)
    return None


def read_cpl(path):
    with open(path, "rb") as f:
        d = f.read()
    if len(d) < 6:
        raise PaletteError("Datei zu kurz")
    ver = struct.unpack("<H", d[:2])[0]
    if ver != 0xDCDD:
        raise PaletteError(f"CPL-Variante 0x{ver:04X} wird noch nicht unterstützt – Palette in CorelDRAW "
                           "als .xml exportieren (Paletten-Editor) oder Datei schicken")
    try:
        nh = struct.unpack("<I", d[2:6])[0]
        heads = dict(struct.unpack("<II", d[6 + 8 * i:14 + 8 * i]) for i in range(min(nh, 32)))
        title = ""
        if 0 in heads:
            o = heads[0]
            title = d[o + 1:o + 1 + 2 * d[o]].decode("utf-16-le", "replace").strip()
        count = struct.unpack("<H", d[heads[2]:heads[2] + 2])[0]
        p = heads[2] + 2
    except (KeyError, IndexError, struct.error):
        raise PaletteError("CPL-Kopf nicht lesbar")
    stem = os.path.splitext(os.path.basename(path))[0]
    pal = Palette(path, "Corel-CPL", title if title and title.upper() not in ("RGB", "CMYK", "LAB")
                  else stem)
    skipped = {}
    for i in range(count):
        if p + 13 > len(d):
            pal.warnings.append(f"Datei endet nach {i} von {count} Farben")
            break
        m1, m2 = struct.unpack("<HH", d[p:p + 4])
        vals = d[p + 8:p + 12]
        n = d[p + 12]
        name = d[p + 13:p + 13 + 2 * n].decode("utf-16-le", "replace").strip()
        p += 13 + 2 * n
        v = _cpl_values(m1, vals) or _cpl_values(m2, vals)
        if v is None:
            skipped[m1] = skipped.get(m1, 0) + 1
            continue
        pal.swatches.append(Swatch(name, v[0], v[1], m1 != m2))
    for m, k in skipped.items():
        pal.warnings.append(f"{k} Farbe(n) mit CPL-Farbmodell {m} übersprungen (noch nicht unterstützt)")
    if p != len(d) and len(pal.swatches) == count:
        pal.warnings.append("nach den Farben folgen weitere Daten – bitte Farbwerte prüfen")
    if not pal.swatches:
        raise PaletteError("keine lesbaren Farben gefunden")
    return pal


def trailing_dots(swatches):
    return sum(1 for s in swatches if s.name.endswith(".") and len(s.name) > 1)


def strip_dots(swatches):
    return [Swatch(s.name.rstrip(".").rstrip() or s.name, s.model, s.values, s.spot_in_source)
            for s in swatches]


def _corel_values(cs, tints):
    """Corel-Tints (0..1) → interne Werte; None bei unbekanntem Modell."""
    cs = cs.upper()
    if cs == "LAB" and len(tints) >= 3:
        return "LAB", (tints[0] * 100.0, tints[1] * 255.0 - 128.0, tints[2] * 255.0 - 128.0)
    if cs == "CMYK" and len(tints) >= 4:
        return "CMYK", tuple(tints[:4])
    if cs == "CMY" and len(tints) >= 3:
        return "CMYK", (tints[0], tints[1], tints[2], 0.0)
    if cs == "RGB" and len(tints) >= 3:
        return "RGB", tuple(tints[:3])
    if cs == "GRAY" and tints:
        return "GRAY", (tints[0],)
    return None


def _tints(s):
    try:
        return [float(x) for x in (s or "").split(",") if x.strip()]
    except ValueError:
        return []


# Sprachkürzel der CorelDRAW-Lokalisierung (<localization><resource id><DE>…</DE>…)
COREL_LANGS = {"DE": "Deutsch", "EN": "English", "FR": "Français", "ES": "Español", "IT": "Italiano",
               "NL": "Nederlands", "BR": "Português (BR)", "PL": "Polski", "CZ": "Čeština", "SV": "Svenska",
               "SU": "Suomi", "MA": "Magyar", "TR": "Türkçe", "RU": "Русский", "JP": "日本語",
               "KR": "한국어", "CS": "简体中文", "CT": "繁體中文"}


def _corel_localization(root):
    """{resid: {Sprache: Text}} aus <localization>."""
    loc = {}
    for res in root.iter("resource"):
        rid = res.get("id")
        if not rid:
            continue
        texts = {}
        for el in res:
            t = (el.text or "").strip()
            if t:
                texts[el.tag.upper()] = t
        if texts:
            loc[rid] = texts
    return loc


def _loc_text(texts, lang):
    """(Text, verwendete Sprache): gewünschte Sprache, sonst Englisch, sonst die erste."""
    if not texts:
        return None, None
    for k in (lang.upper(), "EN"):
        if texts.get(k):
            return texts[k], k
    k = sorted(texts)[0]
    return texts[k], k


def value_name(model, values):
    """Name aus den Farbwerten für Farben ohne Namen, z. B. „C0 M80 Y40 K0“."""
    if model == "CMYK":
        return " ".join(f"{ch}{round(v * 100):g}" for ch, v in zip("CMYK", values))
    if model == "RGB":
        return " ".join(f"{ch}{round(v * 255)}" for ch, v in zip("RGB", values))
    if model == "LAB":
        return "L{:g} a{:g} b{:g}".format(*(round(v, 1) for v in values))
    return f"Grau {round(values[0] * 100):g}"


def read_corel_xml(path, lang="DE"):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        raise PaletteError(f"XML fehlerhaft: {e}")
    if root.tag != "palette":
        raise PaletteError("keine CorelDRAW-Palette (Wurzelelement ist nicht <palette>)")
    pal = Palette(path, "Corel-XML", "")
    name = root.get("name") or os.path.splitext(os.path.basename(path))[0]
    for ext in (".xml", ".cpl"):
        if name.lower().endswith(ext):
            name = name[:-len(ext)]
    pal.title = name
    loc = _corel_localization(root)
    used_ids = set()
    n_loc = n_fallback = n_values = 0
    fallback_langs = set()
    spaces = {}
    for cs in root.iter("cs"):
        col = cs.find("color")
        if col is None:
            continue
        v = _corel_values(col.get("cs", ""), _tints(col.get("tints")))
        spaces[cs.get("name", "")] = (v, cs.get("process", "").lower() == "true")
    colors = root.find("colors")
    for c in (colors.iter("color") if colors is not None else []):
        cs = c.get("cs", "")
        cname = (c.get("name") or "").strip()
        rid = c.get("resid")
        if rid:
            used_ids.add(rid)
        if not cname and rid in loc:
            cname, used = _loc_text(loc[rid], lang)
            n_loc += 1
            if used != lang.upper():
                n_fallback += 1
                fallback_langs.add(used)
        if not cname and cs not in spaces:
            v0 = _corel_values(cs, _tints(c.get("tints")))
            if v0 is not None:
                cname = value_name(*v0)
                n_values += 1
        cname = cname or cs
        if cs in spaces:
            v, process = spaces[cs]
            t = _tints(c.get("tints")) or [1.0]
            if v is None:
                pal.warnings.append(f"„{cname}“: Farbmodell der Volltonfarbe nicht lesbar – übersprungen")
                continue
            if abs(t[0] - 1.0) > 1e-6:
                pal.warnings.append(f"„{cname}“: Tonwert {round(t[0] * 100)} % – Volltonwert übernommen")
            pal.swatches.append(Swatch(cname, v[0], v[1], not process))
            continue
        v = _corel_values(cs, _tints(c.get("tints")))
        if v is None:
            pal.warnings.append(f"„{cname}“: Farbmodell {cs or '?'} übersprungen")
            continue
        pal.swatches.append(Swatch(cname, v[0], v[1], False))
    if not pal.swatches:
        raise PaletteError("keine Farben gefunden")
    # Palettenname: einzige Ressource, die keine Farbe benutzt (z. B. „Standard-CMYK-Palette“)
    rest = [r for r in loc if r not in used_ids]
    if len(rest) == 1 and n_loc:
        t, _ = _loc_text(loc[rest[0]], lang)
        if t:
            pal.title = t
    pal.languages = sorted({k for texts in loc.values() for k in texts}) if n_loc else []
    if n_loc:
        msg = f"{n_loc} Farbnamen aus der Lokalisierung der Palette ({COREL_LANGS.get(lang.upper(), lang)})"
        if n_fallback:
            msg += (f", davon {n_fallback} ohne Übersetzung → "
                    + "/".join(COREL_LANGS.get(x, x) for x in sorted(fallback_langs)))
        pal.warnings.append(msg)
    if n_values:
        pal.warnings.append(f"{n_values} Farbe(n) ohne Namen – Name aus den Farbwerten gebildet")
    return pal


# ---------------------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------------------
def _clamp(x):
    return min(1.0, max(0.0, float(x)))


def corel_tints(sw):
    """Interne Werte → (Corel-cs, [tints 0..1])."""
    v = sw.values
    if sw.model == "LAB":
        return "LAB", [_clamp(v[0] / 100.0), _clamp((v[1] + 128.0) / 255.0),
                       _clamp((v[2] + 128.0) / 255.0)]
    if sw.model == "GRAY":
        return "RGB", [_clamp(v[0])] * 3
    return sw.model, [_clamp(x) for x in v]


def _fmt(x):
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return s or "0"


def unique_names(swatches):
    """Corel braucht eindeutige Volltonnamen: Doppelte bekommen „(2)“, „(3)“ …"""
    seen, out, dups = {}, [], 0
    for sw in swatches:
        n = sw.name or "Farbe"
        if n in seen:
            seen[n] += 1
            dups += 1
            k = seen[n]
            cand = f"{n} ({k})"
            while cand in seen:
                k += 1
                cand = f"{n} ({k})"
            seen[cand] = 1
            n = cand
        else:
            seen[n] = 1
        out.append(n)
    return out, dups


def build_corel_xml(title, swatches, spot=True):
    names, _ = unique_names(swatches)
    cs_xml, page_xml = [], []
    for i, (sw, name) in enumerate(zip(swatches, names)):
        cm, t = corel_tints(sw)
        tints = ",".join(_fmt(x) for x in t)
        q = quoteattr(name)
        if spot:
            cs_xml.append(f'<cs name={q} fixedID="{i}" version="1500">'
                          f'<color cs="{cm}" tints="{tints}"/></cs>')
            page_xml.append(f'<color cs={q} name={q} tints="1"/>')
        else:
            page_xml.append(f'<color cs="{cm}" name={q} tints="{tints}"/>')
    spaces = f'<colorspaces>{"".join(cs_xml)}</colorspaces>' if spot else ""
    return (f'<?xml version="1.0"?>\n<palette guid="{uuid.uuid4()}" name={quoteattr(title)}>'
            f'{spaces}<colors><page>{"".join(page_xml)}</page></colors></palette>\n')


def write_corel_xml(path, title, swatches, spot=True):
    xml = build_corel_xml(title, swatches, spot)
    ET.fromstring(xml.split("\n", 1)[1])            # Selbstprüfung: wohlgeformt
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(xml)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# Anzeige
# ---------------------------------------------------------------------------
def _lab_to_srgb(L, a, b):
    """Lab D50 → sRGB 0..255 (Bradford D50→D65), nur für die Farbfelder."""
    fy = (L + 16.0) / 116.0
    fx, fz = fy + a / 500.0, fy - b / 200.0

    def finv(t):
        return t ** 3 if t > 6.0 / 29.0 else 3 * (6.0 / 29.0) ** 2 * (t - 4.0 / 29.0)
    X, Y, Z = 0.96422 * finv(fx), finv(fy), 0.82521 * finv(fz)
    X, Y, Z = (0.9555766 * X - 0.0230393 * Y + 0.0631636 * Z,
               -0.0282895 * X + 1.0099416 * Y + 0.0210077 * Z,
               0.0122982 * X - 0.0204830 * Y + 1.3299098 * Z)
    r = 3.2404542 * X - 1.5371385 * Y - 0.4985314 * Z
    g = -0.9692660 * X + 1.8760108 * Y + 0.0415560 * Z
    bb = 0.0556434 * X - 0.2040259 * Y + 1.0572252 * Z

    def gam(c):
        c = max(0.0, min(1.0, c))
        return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return tuple(int(round(gam(c) * 255)) for c in (r, g, bb))


def preview_rgb(sw):
    """Näherungsfarbe für die Anzeige (CMYK ohne Profil)."""
    v = sw.values
    if sw.model == "LAB":
        return _lab_to_srgb(*v)
    if sw.model == "RGB":
        return tuple(int(round(_clamp(x) * 255)) for x in v)
    if sw.model == "GRAY":
        g = int(round(_clamp(v[0]) * 255))
        return (g, g, g)
    c, m, y, k = (_clamp(x) for x in v)
    return tuple(int(round(255 * (1 - x) * (1 - k))) for x in (c, m, y))


def _n(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def value_text(sw):
    v = sw.values
    if sw.model == "LAB":
        return f"L {_n(v[0])}  a {_n(v[1])}  b {_n(v[2])}"
    if sw.model == "CMYK":
        return "  ".join(f"{ch} {_n(x * 100, 0)}" for ch, x in zip("CMYK", v))
    if sw.model == "RGB":
        return "  ".join(f"{ch} {int(round(_clamp(x) * 255))}" for ch, x in zip("RGB", v))
    return f"Grau {_n(v[0] * 100, 0)} %"


def target_path(src, out_dir, suffix, ext=".xml"):
    base = os.path.splitext(os.path.basename(src))[0]
    for s in ("_spot", "_process"):
        if base.endswith(s) and (ext == ".cxf" or (suffix and suffix != s)):
            base = base[:-len(s)]
    if ext == ".cxf":
        suffix = ""                                # Bibliotheksname = Dateiname in PrintFactory
    if suffix and base.endswith(suffix):
        suffix = ""                                # nicht „_spot_spot“
    dst = os.path.join(out_dir or os.path.dirname(src), base + suffix + ext)
    if os.path.normcase(os.path.abspath(dst)) == os.path.normcase(os.path.abspath(src)):
        dst = os.path.join(os.path.dirname(dst), base + suffix + "_neu" + ext)   # Quelle nie überschreiben
    return dst


# ---------------------------------------------------------------------------
# CxF3 schreiben (PrintFactory-Spotfarbenbibliothek)
# Aufbau wie die PrintFactory-Bibliotheken (z. B. „HKS K.cxf“): je Farbe ColorCIELab D50/2°.
# ---------------------------------------------------------------------------
def library_title(title):
    for s in ("_spot", "_process"):
        if title.endswith(s):
            return title[:-len(s)]
    return title


def cxf_labs(swatches, cmyk=None):
    """[(Name, (L, a, b))] für den CxF-Export und Zähler je umgerechnetem Farbmodell.
    cmyk: icc.CmykToLab oder None. CMYK ohne Profil → PaletteError."""
    from . import icc
    names, _ = unique_names(swatches)
    out, conv = [], {}
    for sw, name in zip(swatches, names):
        v = sw.values
        if sw.model == "LAB":
            lab = (round(v[0], 2), round(v[1], 2), round(v[2], 2))
        elif sw.model == "CMYK":
            if cmyk is None:
                raise PaletteError("CMYK-Farben brauchen für den CxF-Export ein CMYK-Profil")
            lab = cmyk.lab(*v)
        elif sw.model == "RGB":
            lab = icc.srgb_to_lab(*v)
        else:
            lab = icc.srgb_to_lab(v[0], v[0], v[0])
        if sw.model != "LAB":
            conv[sw.model] = conv.get(sw.model, 0) + 1
        out.append((name, lab))
    return out, conv


def _cxf_num_text(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def build_cxf(title, labs, creator="SpotPalette"):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    objs = []
    for name, (L, a, b) in labs:
        objs.append(
            f"\t\t\t<Object Name={quoteattr(name)}>\n"
            "\t\t\t\t<ColorValues>\n"
            "\t\t\t\t\t<ColorCIELab ColorSpecification=\"1\">\n"
            f"\t\t\t\t\t\t<L>{_cxf_num_text(L)}</L>\n"
            f"\t\t\t\t\t\t<A>{_cxf_num_text(a)}</A>\n"
            f"\t\t\t\t\t\t<B>{_cxf_num_text(b)}</B>\n"
            "\t\t\t\t\t</ColorCIELab>\n"
            "\t\t\t\t</ColorValues>\n"
            "\t\t\t</Object>\n")
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return ('<?xml version="1.0" encoding="utf-8" ?>\n'
            '<CxF xmlns="http://colorexchangeformat.com/CxF3-core" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
            "\t<FileInformation>\n"
            f"\t\t<Description>{esc(title)}</Description>\n"
            f"\t\t<Creator>{esc(creator)}</Creator>\n"
            f"\t\t<CreationDate>{now}</CreationDate>\n"
            f"\t\t<GUID>{uuid.uuid4()}</GUID>\n"
            "\t</FileInformation>\n"
            "\t<Resources>\n"
            "\t\t<ObjectCollection>\n"
            + "".join(objs) +
            "\t\t</ObjectCollection>\n"
            "\t\t<ColorSpecificationCollection>\n"
            "\t\t\t<ColorSpecification Id=\"1\">\n"
            "\t\t\t\t<TristimulusSpec>\n"
            "\t\t\t\t\t<Illuminant>D50</Illuminant>\n"
            "\t\t\t\t\t<Observer>2_Degree</Observer>\n"
            "\t\t\t\t\t<Method>E308_Table5</Method>\n"
            "\t\t\t\t</TristimulusSpec>\n"
            "\t\t\t\t<MeasurementSpec>\n"
            "\t\t\t\t\t<WavelengthRange Increment=\"10\" StartWL=\"380\" />\n"
            "\t\t\t\t\t<MeasurementType>Spectrum_Reflectance</MeasurementType>\n"
            "\t\t\t\t</MeasurementSpec>\n"
            "\t\t\t</ColorSpecification>\n"
            "\t\t</ColorSpecificationCollection>\n"
            "\t</Resources>\n"
            "</CxF>\n")


def write_cxf(path, title, labs):
    xml = build_cxf(library_title(title), labs)
    ET.fromstring(xml.split("\n", 1)[1])            # Selbstprüfung: wohlgeformt
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\r\n") as f:   # CRLF wie PrintFactory
        f.write(xml)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# Farbnamen anpassen (Regeln je Palette)
# rules = {"replace": [[suchen, ersetzen, regex(bool)], …], "prefix": "", "suffix": "",
#          "clean": True, "overrides": {Originalname: neuer Name}}
# Reihenfolge: Einzelname (override) > Punkt entfernen > Ersetzen > Präfix/Suffix > Leerzeichen.
# ---------------------------------------------------------------------------
def empty_rules():
    return {"replace": [], "prefix": "", "suffix": "", "clean": True, "overrides": {}}


def rules_active(rules):
    if not rules:
        return False
    return bool(rules.get("replace") or rules.get("prefix") or rules.get("suffix")
                or rules.get("overrides"))


def rule_errors(rules):
    """Fehlerhafte reguläre Ausdrücke als Liste von Texten."""
    out = []
    for i, r in enumerate((rules or {}).get("replace", []), 1):
        if len(r) >= 3 and r[2] and r[0]:
            try:
                re.compile(r[0])
            except re.error as e:
                out.append(f"Regel {i}: ungültiger regulärer Ausdruck ({e})")
    return out


def rename(name, rules, strip_dot=False):
    """Neuer Name nach Regeln (ohne Einzelnamen)."""
    n = name
    if strip_dot and n.endswith(".") and len(n) > 1:
        n = n.rstrip(".").rstrip() or n
    for r in (rules or {}).get("replace", []):
        find, repl = (r[0] if r else ""), (r[1] if len(r) > 1 else "")
        if not find:
            continue
        if len(r) > 2 and r[2]:
            try:
                n = re.sub(find, repl, n)
            except re.error:
                continue
        else:
            n = n.replace(find, repl)
    rules = rules or {}
    n = f"{rules.get('prefix', '')}{n}{rules.get('suffix', '')}"
    if rules.get("clean", True):
        n = " ".join(n.split())
    return n or name


def apply_names(swatches, rules, strip_dot=False):
    """Neue Swatch-Liste mit angepassten Namen; .name_src hält den Originalnamen."""
    ov = (rules or {}).get("overrides", {}) or {}
    out = []
    for sw in swatches:
        src = getattr(sw, "name_src", sw.name)
        new = ov.get(src) or rename(src, rules, strip_dot)
        n = Swatch(new, sw.model, sw.values, sw.spot_in_source)
        n.name_src = src
        out.append(n)
    return out


def duplicate_names(swatches):
    seen, dup = {}, set()
    for sw in swatches:
        if sw.name in seen:
            dup.add(sw.name)
        seen[sw.name] = 1
    return dup
