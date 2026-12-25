"""Preflight-Prüfungen.

Quellen:
  - PyMuPDF: Bilder (Auflösung, Farbraum, Lage), Schriften
  - pikepdf: Boxen, Output Intent / PDF/X, Ebenen, Inhaltsströme (Farbräume, Spotfarben,
    Überdrucken, Haarlinien, Transparenz)
  - Ghostscript-Rendering: Gesamtfarbauftrag (separat über tac_findings)
"""
import math
import os
import re
from dataclasses import dataclass, field

import numpy as np
import pikepdf
import pymupdf

try:
    pymupdf.TOOLS.mupdf_display_errors(False)
except Exception:
    pass

from .geometry import PageGeom, MM_PER_PT
from .profiles import read_icc

ERROR, WARN, INFO, OK = "error", "warning", "info", "ok"
LEVEL_ORDER = {ERROR: 0, WARN: 1, INFO: 2, OK: 3}

CAT_DOC = "Dokument"
CAT_FORMAT = "Format & Beschnitt"
CAT_IMAGES = "Bilder"
CAT_FONTS = "Schriften"
CAT_COLORS = "Farben"
CAT_TAC = "Farbauftrag"
CATEGORIES = [CAT_DOC, CAT_FORMAT, CAT_IMAGES, CAT_FONTS, CAT_COLORS, CAT_TAC]

MAX_BOXES = 300
MAX_GEO_POINTS = 400000       # Pfadpunkte je Seite für die Umrissansicht


def bezier_points(p0, c1, c2, p3):
    """Kubische Bézierkurve als Punktfolge (ohne p0); Schrittzahl nach Kurvenlänge."""
    ln = (math.hypot(c1[0] - p0[0], c1[1] - p0[1]) + math.hypot(c2[0] - c1[0], c2[1] - c1[1])
          + math.hypot(p3[0] - c2[0], p3[1] - c2[1]))
    n = max(2, min(48, int(ln / 3) + 1))
    out = []
    for k in range(1, n):
        t = k / n
        u = 1 - t
        out.append((u * u * u * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * p3[0],
                    u * u * u * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * p3[1]))
    out.append((p3[0], p3[1]))
    return out


def _geo_to(geo, p):
    if not geo:
        geo.append([False, [p]])
    else:
        geo[-1][1].append(p)


@dataclass
class Finding:
    level: str
    category: str
    title: str
    detail: str = ""
    page: int = None                      # 1-basiert
    boxes: list = field(default_factory=list)   # PDF-Koordinaten (x0,y0,x1,y1)
    px_boxes: list = field(default_factory=list)  # Pixel bei px_dpi
    px_dpi: float = None
    count: int = 1
    page_boxes: dict = field(default_factory=dict)   # {Seite: [PDF-Boxen]} für seitenübergreifende Einträge
    rgb: str = ""          # "icc" / "device" bei RGB-Einträgen (Stufe hängt vom Profil ab)
    kind: str = ""         # Sonderrolle, z. B. "annots" (Anmerkungen anklickbar/markierbar)

    def boxes_on(self, pno):
        """PDF-Boxen dieses Eintrags auf Seite pno."""
        if self.page_boxes:
            return self.page_boxes.get(pno, [])
        return self.boxes if self.page == pno else []


# ---------------------------------------------------------------------------
# Farbräume
# ---------------------------------------------------------------------------

@dataclass
class CS:
    family: str           # 'Gray', 'RGB', 'CMYK', 'Lab', 'Spot', 'Pattern', 'Other'
    label: str
    ncomp: int = 1
    spots: tuple = ()
    device: bool = False
    names: tuple = ()     # Kanalnamen bei Separation/DeviceN


def _icc_n(stream):
    try:
        return int(stream.get("/N", 0))
    except Exception:
        return 0


_ICC_DESC_CACHE = {}


def _icc_desc(stream):
    """Profilname eines eingebetteten ICC-Profils – je Objekt nur einmal lesen."""
    try:
        key = tuple(stream.objgen)
        if key == (0, 0):
            key = None
    except Exception:
        key = None
    if key is not None and key in _ICC_DESC_CACHE:
        return _ICC_DESC_CACHE[key]
    try:
        desc = read_icc(stream.read_bytes())[0]
    except Exception:
        desc = ""
    if key is not None:
        if len(_ICC_DESC_CACHE) > 2000:
            _ICC_DESC_CACHE.clear()
        _ICC_DESC_CACHE[key] = desc
    return desc


def describe_cs(obj, resources=None, depth=0):
    """pikepdf-Farbraumobjekt -> CS."""
    if depth > 8 or obj is None:
        return CS("Other", "unbekannt")
    if isinstance(obj, pikepdf.Name):
        n = str(obj)
        if n in ("/DeviceGray", "/G"):
            return CS("Gray", "DeviceGray", 1, device=True)
        if n in ("/DeviceRGB", "/RGB"):
            return CS("RGB", "DeviceRGB", 3, device=True)
        if n in ("/DeviceCMYK", "/CMYK"):
            return CS("CMYK", "DeviceCMYK", 4, device=True)
        if n == "/Pattern":
            return CS("Pattern", "Pattern", 0)
        if resources is not None:
            try:
                csd = resources.get("/ColorSpace")
                if csd is not None and n in csd:
                    return describe_cs(csd[n], resources, depth + 1)
            except Exception:
                pass
        return CS("Other", n.lstrip("/"))
    if isinstance(obj, pikepdf.Array) and len(obj) > 0:
        fam = str(obj[0])
        if fam == "/ICCBased":
            n = _icc_n(obj[1])
            desc = _icc_desc(obj[1])
            fam2 = {1: "Gray", 3: "RGB", 4: "CMYK"}.get(n, "Other")
            lab = f"ICC {fam2}" + (f" ({desc})" if desc else "")
            return CS(fam2, lab, n)
        if fam in ("/CalRGB",):
            return CS("RGB", "CalRGB", 3)
        if fam in ("/CalGray",):
            return CS("Gray", "CalGray", 1)
        if fam == "/Lab":
            return CS("Lab", "Lab", 3)
        if fam == "/Indexed" or fam == "/I":
            base = describe_cs(obj[1], resources, depth + 1)
            return CS(base.family, f"Indexed ({base.label})", 1, base.spots, base.device)
        if fam == "/Separation":
            name = str(obj[1]).lstrip("/")
            if name in ("All", "None"):
                return CS("Other", f"Separation {name}", 1, names=(name,))
            if name in ("Cyan", "Magenta", "Yellow", "Black"):
                return CS("CMYK", f"Separation {name}", 1, names=(name,))
            return CS("Spot", f"Spotfarbe {name}", 1, (name,), names=(name,))
        if fam == "/DeviceN":
            names = tuple(str(n).lstrip("/") for n in obj[1])
            spots = tuple(n for n in names if n not in ("Cyan", "Magenta", "Yellow", "Black", "None"))
            fam2 = "Spot" if spots else "CMYK"
            return CS(fam2, "DeviceN (" + ", ".join(names) + ")", len(names), spots, names=names)
        if fam == "/Pattern":
            return CS("Pattern", "Pattern", 0)
    return CS("Other", "unbekannt")


# ---------------------------------------------------------------------------
# Inhaltsstrom-Analyse
# ---------------------------------------------------------------------------

def _mul(m, n):
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + b * c2, a * b2 + b * d2,
            c * a2 + d * c2, c * b2 + d * d2,
            e * a2 + f * c2 + e2, e * b2 + f * d2 + f2)


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


@dataclass
class GState:
    ctm: tuple = (1, 0, 0, 1, 0, 0)
    lw: float = 1.0
    fill_cs: CS = None
    fill: tuple = (0.0,)
    stroke_cs: CS = None
    stroke: tuple = (0.0,)
    op_fill: bool = False
    op_stroke: bool = False
    opm: int = 0
    ca: float = 1.0
    CA: float = 1.0
    bm: str = "Normal"
    smask: bool = False
    tr: int = 0
    font_size: float = 12.0
    font: tuple = ("", 0.0)       # (Schriftname, Versalhöhe in 1/1000 em)
    clip: tuple = None            # Beschneidungsbereich (PDF-Koordinaten)

    def copy(self):
        g = GState(**self.__dict__)
        return g


GRAY = CS("Gray", "DeviceGray", 1, device=True)


class Collector:
    def __init__(self):
        self.used = {}            # label -> [count, family, boxes]
        self.spots = {}           # name -> [count, boxes]
        self.white_op = []
        self.hairlines = []       # (width_mm, box)
        self.transp = []          # (reason, box)
        self.transp_reasons = set()
        self.missing = {}         # (Art, Name) -> Anzahl Verweise auf fehlende Ressourcen

    def use(self, cs, box):
        if cs is None:
            return
        e = self.used.setdefault(cs.label, [0, cs.family, [], cs.device])
        e[0] += 1
        if box and len(e[2]) < MAX_BOXES:
            e[2].append(box)
        for s in cs.spots:
            se = self.spots.setdefault(s, [0, []])
            se[0] += 1
            if box and len(se[1]) < MAX_BOXES:
                se[1].append(box)


class ContentAnalyzer:
    def __init__(self, hairline_mm, cancel=None, max_objects=40000):
        self.hair_pt = hairline_mm / MM_PER_PT
        self.c = Collector()
        self.cancel = cancel
        self.objects = []             # alle sichtbaren Objekte in Zeichenreihenfolge
        self.max_objects = max_objects
        self.image_uses = {}          # objgen -> Anzahl Verwendungen
        self.oc_stack = []            # aktuelle Ebenen (optionale Inhalte)
        self._tobj = None             # laufendes Textobjekt (BT … ET)
        self._font_cache = {}
        self.geo_points = 0

    def run(self, page):
        res = _inherited(page.obj, "/Resources")
        try:
            ops = pikepdf.parse_content_stream(page)
        except Exception:
            return self.c
        g = GState(fill_cs=GRAY, stroke_cs=GRAY)
        self._walk(ops, res, g, depth=0)
        return self.c

    def _walk(self, ops, res, g, depth):
        if depth > 12:
            return
        stack = []
        path = []           # transformierte Punkte (für die Box, inkl. Kontrollpunkte)
        geo = []            # Teilpfade [geschlossen, [Punkte]] – Kurven angenähert
        pending_clip = False
        tm = (1, 0, 0, 1, 0, 0)
        tlm = tm
        leading = 0.0
        for k, item in enumerate(ops):
            if k % 500 == 0 and self.cancel is not None and self.cancel.is_set():
                return
            operands, op = item.operands, str(item.operator)
            try:
                if op == "q":
                    stack.append(g.copy())
                elif op == "Q":
                    if stack:
                        g = stack.pop()
                elif op == "cm":
                    g.ctm = _mul(tuple(float(v) for v in operands), g.ctm)
                elif op == "w":
                    g.lw = float(operands[0])
                elif op == "gs":
                    self._extgstate(res, operands[0], g)
                # ---- Farbe -------------------------------------------------
                elif op == "g":
                    g.fill_cs, g.fill = GRAY, (float(operands[0]),)
                elif op == "G":
                    g.stroke_cs, g.stroke = GRAY, (float(operands[0]),)
                elif op == "rg":
                    g.fill_cs, g.fill = CS("RGB", "DeviceRGB", 3, device=True), tuple(float(v) for v in operands)
                elif op == "RG":
                    g.stroke_cs, g.stroke = CS("RGB", "DeviceRGB", 3, device=True), tuple(float(v) for v in operands)
                elif op == "k":
                    g.fill_cs, g.fill = CS("CMYK", "DeviceCMYK", 4, device=True), tuple(float(v) for v in operands)
                elif op == "K":
                    g.stroke_cs, g.stroke = CS("CMYK", "DeviceCMYK", 4, device=True), tuple(float(v) for v in operands)
                elif op == "cs":
                    g.fill_cs = describe_cs(operands[0], res)
                    g.fill = (1.0,) if g.fill_cs.family == "Spot" else (0.0,) * max(g.fill_cs.ncomp, 1)
                elif op == "CS":
                    g.stroke_cs = describe_cs(operands[0], res)
                    g.stroke = (1.0,) if g.stroke_cs.family == "Spot" else (0.0,) * max(g.stroke_cs.ncomp, 1)
                elif op in ("sc", "scn"):
                    g.fill = tuple(float(v) for v in operands if not isinstance(v, pikepdf.Name))
                elif op in ("SC", "SCN"):
                    g.stroke = tuple(float(v) for v in operands if not isinstance(v, pikepdf.Name))
                # ---- Pfade -------------------------------------------------
                elif op == "m":
                    p = _apply(g.ctm, float(operands[0]), float(operands[1]))
                    path.append(p)
                    geo.append([False, [p]])
                elif op == "l":
                    p = _apply(g.ctm, float(operands[0]), float(operands[1]))
                    path.append(p)
                    _geo_to(geo, p)
                elif op in ("c", "v", "y"):
                    pts = [_apply(g.ctm, float(operands[i]), float(operands[i + 1]))
                           for i in range(0, len(operands) - 1, 2)]
                    path.extend(pts)
                    p0 = geo[-1][1][-1] if geo and geo[-1][1] else pts[0]
                    if op == "c":
                        c1, c2, p3 = pts
                    elif op == "v":
                        c1, c2, p3 = p0, pts[0], pts[1]
                    else:
                        c1, c2, p3 = pts[0], pts[1], pts[1]
                    for q in bezier_points(p0, c1, c2, p3):
                        _geo_to(geo, q)
                elif op == "h":
                    if geo:
                        geo[-1][0] = True
                elif op == "re":
                    x, y, w, h = (float(v) for v in operands)
                    q = [_apply(g.ctm, px, py) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
                    path.extend(q)
                    geo.append([True, q])
                elif op in ("W", "W*"):
                    pending_clip = True
                elif op in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"):
                    if op != "n":
                        fill = op not in ("S", "s")
                        stroke = op in ("S", "s", "B", "B*", "b", "b*")
                        if op in ("s", "b", "b*") and geo:
                            geo[-1][0] = True
                        self._paint(g, path, fill=fill, stroke=stroke, geo=geo)
                    if pending_clip:
                        g.clip = _intersect(g.clip, self._bbox(path))
                        pending_clip = False
                    path = []
                    geo = []
                elif op == "sh":
                    self._shading(res, operands[0], g)
                # ---- Text --------------------------------------------------
                elif op == "BT":
                    tm = tlm = (1, 0, 0, 1, 0, 0)
                    self._tobj = None
                elif op == "ET":
                    self._tobj = None
                elif op == "Tf":
                    if res is None or res.get("/Font", {}).get(str(operands[0])) is None:
                        self._miss("Schrift (Font)", operands[0])
                    g.font_size = float(operands[1])
                    g.font = self._font_info(res, operands[0])
                # ---- Ebenen (optionale Inhalte) ---------------------------
                elif op == "BDC":
                    self.oc_stack.append(self._layer_name(res, operands))
                elif op == "BMC":
                    self.oc_stack.append(None)
                elif op == "EMC":
                    if self.oc_stack:
                        self.oc_stack.pop()
                elif op == "Tr":
                    g.tr = int(operands[0])
                elif op == "TL":
                    leading = float(operands[0])
                elif op in ("Td", "TD"):
                    tx, ty = float(operands[0]), float(operands[1])
                    if op == "TD":
                        leading = -ty
                    tlm = _mul((1, 0, 0, 1, tx, ty), tlm)
                    tm = tlm
                elif op == "Tm":
                    tm = tlm = tuple(float(v) for v in operands)
                elif op == "T*":
                    tlm = _mul((1, 0, 0, 1, 0, -leading), tlm)
                    tm = tlm
                elif op in ("Tj", "TJ", "'", '"'):
                    self._text(g, tm, operands)
                # ---- XObjects ---------------------------------------------
                elif op == "Do":
                    self._xobject(res, operands[0], g, depth)
            except (ValueError, TypeError, IndexError, KeyError, pikepdf.PdfError):
                continue

    # -----------------------------------------------------------------------
    def _bbox(self, pts):
        if not pts:
            return None
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def _layer(self):
        for name in reversed(self.oc_stack):
            if name:
                return name
        return None

    def _layer_name(self, res, operands):
        try:
            if str(operands[0]) != "/OC":
                return None
            props = operands[1]
            if isinstance(props, pikepdf.Name):
                props = res.get("/Properties", {}).get(str(props))
            if props is None:
                return None
            if "/Name" in props:
                return str(props.Name)
            ocgs = props.get("/OCGs")
            if ocgs is not None:
                if isinstance(ocgs, pikepdf.Dictionary):
                    return str(ocgs.get("/Name", ""))
                return ", ".join(str(o.get("/Name", "")) for o in ocgs)
        except Exception:
            pass
        return None

    def _font_info(self, res, name):
        key = str(name)
        if key in self._font_cache:
            return self._font_cache[key]
        info = ("", 0.0)
        try:
            fd = res.get("/Font", {}).get(key)
            if fd is not None:
                base = str(fd.get("/BaseFont", "")).lstrip("/")
                desc = fd.get("/FontDescriptor")
                if desc is None and "/DescendantFonts" in fd:
                    desc = fd.DescendantFonts[0].get("/FontDescriptor")
                cap = float(desc.get("/CapHeight", 0)) if desc is not None else 0.0
                info = (base, cap)
        except Exception:
            pass
        self._font_cache[key] = info
        return info

    def _add_object(self, obj):
        if len(self.objects) < self.max_objects and obj.get("bbox"):
            obj["layer"] = self._layer()
            self.objects.append(obj)
        return obj

    def _paint(self, g, path, fill, stroke, box=None, record=True, geo=None):
        box = box or self._bbox(path)
        if record and box:
            vis = _intersect(g.clip, box) if g.clip else box
            if vis:
                a, b, c, d = g.ctm[:4]
                lw_mm = g.lw * math.sqrt(abs(a * d - b * c)) * MM_PER_PT
                kind = ("Fläche mit Kontur" if fill and stroke else
                        "Fläche" if fill else "Kontur (Linie)")
                if stroke and lw_mm > 0:
                    half = lw_mm / MM_PER_PT / 2
                    vis = (vis[0] - half, vis[1] - half, vis[2] + half, vis[3] + half)
                self._add_object({
                    "kind": kind, "bbox": vis,
                    "fill": _color(g.fill_cs, g.fill) if fill else None,
                    "stroke": _color(g.stroke_cs, g.stroke) if stroke else None,
                    "op_fill": g.op_fill if fill else None,
                    "op_stroke": g.op_stroke if stroke else None,
                    "opm": g.opm, "lw_mm": lw_mm if stroke else None,
                    "ca": g.ca, "CA": g.CA, "bm": g.bm, "smask": g.smask,
                    "geo": self._store_geo(geo)})
        if fill:
            self.c.use(g.fill_cs, box)
            if g.op_fill and _is_white(g.fill_cs, g.fill):
                self.c.white_op.append(box)
        if stroke:
            if box and g.lw > 0:
                # bei Linien die Box um die halbe Linienbreite erweitern
                pass
            self.c.use(g.stroke_cs, box)
            if g.op_stroke and _is_white(g.stroke_cs, g.stroke):
                self.c.white_op.append(box)
            a, b, c, d = g.ctm[:4]
            scale = math.sqrt(abs(a * d - b * c))
            eff = g.lw * scale
            if eff < self.hair_pt:
                self.c.hairlines.append((eff * MM_PER_PT, box))
        if g.ca < 1 or g.CA < 1 or g.smask or g.bm not in ("Normal", "Compatible"):
            reason = []
            if g.ca < 1 or g.CA < 1:
                reason.append(f"Deckkraft {round(min(g.ca, g.CA) * 100)} %")
            if g.bm not in ("Normal", "Compatible"):
                reason.append(f"Füllmethode {g.bm}")
            if g.smask:
                reason.append("Soft-Maske")
            r = ", ".join(reason)
            self.c.transp_reasons.add(r)
            if len(self.c.transp) < MAX_BOXES:
                self.c.transp.append((r, box))

    def _store_geo(self, geo):
        """Pfadgeometrie für Umrissansicht, Klick und Doppelkontur-Prüfung (begrenzt)."""
        if not geo:
            return None
        n = sum(len(p) for _, p in geo)
        if self.geo_points + n > MAX_GEO_POINTS:
            return None
        self.geo_points += n
        return tuple((closed, tuple(pts)) for closed, pts in geo if pts)

    def _text(self, g, tm, operands):
        m = _mul(tm, g.ctm)
        x0, y0 = _apply(m, 0, 0)
        n = 0
        for v in operands:
            if isinstance(v, pikepdf.String):
                n += len(bytes(v))
            elif isinstance(v, pikepdf.Array):
                n += sum(len(bytes(s)) for s in v if isinstance(s, pikepdf.String))
        size = g.font_size * math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
        box = (x0, y0 - size * 0.25, x0 + max(n, 1) * size * 0.55, y0 + size * 0.8)
        fill = g.tr in (0, 2, 4, 6)
        stroke = g.tr in (1, 2, 5, 6)
        if fill or stroke:
            self._paint(g, [], fill, stroke, box=box, record=False)
        # Textobjekt: aufeinanderfolgende Textstücke gleicher Schrift/Farbe zusammenfassen
        fcol = _color(g.fill_cs, g.fill) if fill else None
        scol = _color(g.stroke_cs, g.stroke) if stroke else None
        sig = (g.font, round(size, 2), fcol, scol, g.tr, g.op_fill, g.op_stroke)
        t = self._tobj
        if t is not None and t["_sig"] == sig and t in self.objects:
            b = t["bbox"]
            t["bbox"] = (min(b[0], box[0]), min(b[1], box[1]), max(b[2], box[2]), max(b[3], box[3]))
            t["approx"].append(box)
            return
        a_, b_, c_, d_ = g.ctm[:4]
        lw_mm = g.lw * math.sqrt(abs(a_ * d_ - b_ * c_)) * MM_PER_PT
        self._tobj = self._add_object({
            "kind": "Text", "bbox": box, "approx": [box], "_sig": sig,
            "font": g.font[0], "cap": g.font[1], "size_pt": size, "tr": g.tr,
            "fill": fcol, "stroke": scol,
            "op_fill": g.op_fill if fill else None, "op_stroke": g.op_stroke if stroke else None,
            "opm": g.opm, "lw_mm": lw_mm if stroke else None,
            "ca": g.ca, "CA": g.CA, "bm": g.bm, "smask": g.smask, "clip": g.clip})

    def _miss(self, kind, name):
        key = (kind, str(name).lstrip("/"))
        self.c.missing[key] = self.c.missing.get(key, 0) + 1

    def _extgstate(self, res, name, g):
        egs = res.get("/ExtGState", {}).get(str(name)) if res is not None else None
        if egs is None:
            self._miss("Grafikzustand (ExtGState)", name)
            return
        if "/LW" in egs:
            g.lw = float(egs.LW)
        if "/OP" in egs:
            g.op_stroke = bool(egs.OP)
            if "/op" not in egs:
                g.op_fill = bool(egs.OP)
        if "/op" in egs:
            g.op_fill = bool(egs.op)
        if "/OPM" in egs:
            g.opm = int(egs.OPM)
        if "/ca" in egs:
            g.ca = float(egs.ca)
        if "/CA" in egs:
            g.CA = float(egs.CA)
        if "/BM" in egs:
            bm = egs.BM
            if isinstance(bm, pikepdf.Array):
                bm = bm[0] if len(bm) else pikepdf.Name.Normal
            g.bm = str(bm).lstrip("/")
        if "/SMask" in egs:
            g.smask = not (isinstance(egs.SMask, pikepdf.Name) and str(egs.SMask) == "/None")

    def _shading(self, res, name, g):
        sh = res.get("/Shading", {}).get(str(name)) if res is not None else None
        if sh is None:
            self._miss("Verlauf (Shading)", name)
            return
        cs = describe_cs(sh.get("/ColorSpace"), res)
        box = None
        if "/BBox" in sh:
            bx = [float(v) for v in sh.BBox]
            pts = [_apply(g.ctm, x, y) for x, y in ((bx[0], bx[1]), (bx[2], bx[3]), (bx[0], bx[3]), (bx[2], bx[1]))]
            box = self._bbox(pts)
        self.c.use(cs, box)
        vis = box if box else g.clip
        if box and g.clip:
            vis = _intersect(g.clip, box)
        if vis:
            stype = {1: "Funktion", 2: "linear", 3: "radial", 4: "Gitter", 5: "Gitter",
                     6: "Coons-Fläche", 7: "Tensor-Fläche"}.get(int(sh.get("/ShadingType", 0)), "")
            self._add_object({"kind": "Verlauf" + (f" ({stype})" if stype else ""), "bbox": vis,
                              "fill": (cs.family, cs.label, None, cs.names),
                              "op_fill": g.op_fill, "opm": g.opm,
                              "ca": g.ca, "CA": g.CA, "bm": g.bm, "smask": g.smask})

    def _xobject(self, res, name, g, depth):
        xo = res.get("/XObject", {}).get(str(name)) if res is not None else None
        if xo is None:
            self._miss("Bild/Formular (XObject)", name)
            return
        st = str(xo.get("/Subtype"))
        if st == "/Image":
            if xo.get("/ImageMask", False):
                pts = [_apply(g.ctm, x, y) for x, y in ((0, 0), (1, 1), (0, 1), (1, 0))]
                self._paint(g, pts, fill=True, stroke=False, record=False)
                vis = _intersect(g.clip, self._bbox(pts)) if g.clip else self._bbox(pts)
                if vis:
                    self._add_object({"kind": "Bildmaske (einfarbig)", "bbox": vis,
                                      "fill": _color(g.fill_cs, g.fill), "op_fill": g.op_fill,
                                      "opm": g.opm, "ca": g.ca, "CA": g.CA, "bm": g.bm,
                                      "smask": g.smask})
                return
            cs = describe_cs(xo.get("/ColorSpace"), res)
            pts = [_apply(g.ctm, x, y) for x, y in ((0, 0), (1, 1), (0, 1), (1, 0))]
            box = self._bbox(pts)
            try:
                og = tuple(xo.objgen)
            except Exception:
                og = None
            if og and og != (0, 0):
                self.image_uses[og] = self.image_uses.get(og, 0) + 1
            vis = _intersect(g.clip, box) if g.clip else box
            if vis:
                filt = xo.get("/Filter")
                if isinstance(filt, pikepdf.Array):
                    filters = [str(f).lstrip("/") for f in filt]
                elif filt is not None:
                    filters = [str(filt).lstrip("/")]
                else:
                    filters = []
                try:
                    length = int(xo.get("/Length", 0))
                except Exception:
                    length = 0
                self._add_object({
                    "kind": "Bild", "bbox": vis, "full_bbox": box, "ctm": g.ctm[:4],
                    "w": int(xo.get("/Width", 0)), "h": int(xo.get("/Height", 0)),
                    "bpc": int(xo.get("/BitsPerComponent", 8)), "filters": filters,
                    "length": length, "objgen": og,
                    "cs": (cs.family, cs.label, None, cs.names), "spots": cs.spots,
                    "smask": "/SMask" in xo, "mask": "/Mask" in xo,
                    "ca": g.ca, "CA": g.CA, "bm": g.bm, "gs_smask": g.smask,
                    "op_fill": g.op_fill, "opm": g.opm,
                    "interpolate": bool(xo.get("/Interpolate", False))})
            # Farbräume von Bildern werden separat ausgewertet, Spotfarben aber hier gesammelt
            for s in cs.spots:
                se = self.c.spots.setdefault(s, [0, []])
                se[0] += 1
                if box:
                    se[1].append(box)
            if "/SMask" in xo:
                self.c.transp_reasons.add("Bild mit Alphakanal")
                self.c.transp.append(("Bild mit Alphakanal", box))
            return
        if st == "/Form":
            g2 = g.copy()
            if "/Matrix" in xo:
                g2.ctm = _mul(tuple(float(v) for v in xo.Matrix), g2.ctm)
            grp = xo.get("/Group")
            if grp is not None and str(grp.get("/S")) == "/Transparency":
                pass  # Transparenzgruppe allein ist noch keine sichtbare Transparenz
            res2 = xo.get("/Resources", res)
            try:
                ops = pikepdf.parse_content_stream(xo)
            except Exception:
                return
            layer = None
            oc = xo.get("/OC")
            if oc is not None:
                layer = self._layer_name(res, [pikepdf.Name.OC, oc])
            self.oc_stack.append(layer)
            saved_t = self._tobj
            try:
                self._walk(ops, res2, g2, depth + 1)
            finally:
                self.oc_stack.pop()
                self._tobj = saved_t


def _intersect(a, b):
    if a is None:
        return b
    if b is None:
        return a
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    if r[2] <= r[0] or r[3] <= r[1]:
        return None
    return r


def _color(cs, vals):
    """Farbe kompakt und hashbar: (Familie, Bezeichnung, Werte, Kanalnamen)."""
    if cs is None:
        return None
    return (cs.family, cs.label, tuple(round(float(v), 4) for v in (vals or ())), cs.names)


def _is_white(cs, vals):
    if cs is None or not vals:
        return False
    if cs.family == "CMYK" and len(vals) >= 4:
        return all(v <= 0.001 for v in vals[:4])
    if cs.family == "Gray" and cs.device:
        return vals[0] >= 0.999
    if cs.family == "Spot":
        return all(v <= 0.001 for v in vals)
    return False


def _inherited(obj, key):
    n = 0
    while obj is not None and n < 50:
        if key in obj:
            return obj[key]
        obj = obj.get("/Parent")
        n += 1
    return None


# ---------------------------------------------------------------------------
# Hauptprüfung
# ---------------------------------------------------------------------------

def fmt_mm(v):
    return f"{v:.1f}".replace(".", ",")


def _page_resources(page):
    """Resources einer Seite inkl. vom Seitenbaum geerbter."""
    node = page.obj if hasattr(page, "obj") else page
    for _ in range(32):
        if node is None:
            break
        r = node.get("/Resources")
        if r is not None:
            return r
        node = node.get("/Parent")
    return None


def default_spaces(pdf, max_pages=500):
    """DefaultCMYK/DefaultRGB/DefaultGray in den Seiten-Ressourcen (und Formularen darin).
    Liste von (Seite, Art „CMYK“/„RGB“/„Gray“, Beschreibung, ICC-Daten|None, Ort)."""
    out = []
    seen = set()

    def describe(cs):
        try:
            if isinstance(cs, pikepdf.Array) and len(cs) >= 2 and str(cs[0]) == "/ICCBased":
                data = bytes(cs[1].read_bytes())
                try:
                    desc = read_icc(data)[0]
                except Exception:
                    desc = "ICC-Profil (ohne Beschreibung)"
                return desc, data
            if isinstance(cs, pikepdf.Array) and len(cs):
                return str(cs[0]).lstrip("/"), None
            return str(cs).lstrip("/"), None
        except Exception:
            return "?", None

    def walk(res, pno, where, depth=0):
        if res is None or depth > 6:
            return
        try:
            key = res.objgen if res.is_indirect else None
        except Exception:
            key = None
        if key and (key, pno) in seen:
            return
        if key:
            seen.add((key, pno))
        try:
            csd = res.get("/ColorSpace") or {}
            for kind in ("CMYK", "RGB", "Gray"):
                cs = csd.get("/Default" + kind)
                if cs is not None:
                    desc, data = describe(cs)
                    out.append((pno, kind, desc, data, where))
            for x in (res.get("/XObject") or {}).values():
                if str(x.get("/Subtype")) == "/Form":
                    walk(x.get("/Resources"), pno, "Formular", depth + 1)
        except Exception:
            pass

    for i, page in enumerate(pdf.pages[:max_pages]):
        walk(_page_resources(page), i + 1, "Seite")
    return out


def _pages_txt(pages):
    pages = sorted(set(pages))
    if len(pages) == 1:
        return f"S. {pages[0]}"
    if pages == list(range(pages[0], pages[-1] + 1)):
        return f"S. {pages[0]}–{pages[-1]}"
    return "S. " + ", ".join(map(str, pages[:8])) + (" …" if len(pages) > 8 else "")


def _default_cs_checks(pdf, findings, summary):
    """DefaultCMYK/RGB/Gray: legt fest, was DeviceCMYK/RGB/Gray auf der Seite bedeutet."""
    found = default_spaces(pdf)
    summary["default_cmyk"] = None
    groups = {}
    for pno, kind, desc, data, where in found:
        g = groups.setdefault((kind, desc), {"pages": [], "data": data, "where": set()})
        g["pages"].append(pno)
        g["where"].add(where)
    oi = summary.get("output_intent")
    oi_desc = oi[0] if oi else None
    for (kind, desc), g in groups.items():
        pages = _pages_txt(g["pages"])
        where = " und ".join(sorted(g["where"]))
        if kind == "CMYK":
            if summary["default_cmyk"] is None:
                summary["default_cmyk"] = (desc, g["data"], sorted(set(g["pages"])))
            same = oi_desc is not None and desc == oi_desc
            level = INFO if same else WARN
            txt = (f"Die Datei legt in den Ressourcen ({where}) fest, dass DeviceCMYK als „{desc}“ gilt "
                   "(Farbraum /DefaultCMYK). Das wirkt für die Farbe wie ein Output Intent, nur je Seite "
                   "und ohne PDF/X-Kennzeichnung.\n")
            if oi_desc is None:
                txt += "Die Datei hat keinen Output Intent – DefaultCMYK ist die einzige Angabe zur Druckbedingung.\n"
            elif not same:
                txt += f"Der Output Intent ist ein anderes Profil („{oi_desc}“).\n"
            else:
                txt += "Entspricht dem Output Intent.\n"
            txt += ("Entsteht meist durch die Farbeinstellungen von InDesign/Illustrator (Arbeitsfarbraum CMYK) beim "
                    "Export mit eingebetteten Profilen.\n\n"
                    "ProofView rendert DeviceCMYK auf diesen Seiten mit diesem Profil (wie die PDF es vorschreibt) und "
                    "nimmt es im Druckermodus als Referenzprofil (Papiersimulation bei „Proofing“, Ersatzfarben) – "
                    "außer unter Einstellungen → Farbe ist „DeviceCMYK interpretieren als“ ein Profil gewählt.\n"
                    "Ein RIP beachtet DefaultCMYK je nach Einstellung oder rechnet DeviceCMYK mit seinem eigenen "
                    "Eingangsprofil – im RIP prüfen.")
            findings.append(Finding(level, CAT_COLORS, f"{pages}: DefaultCMYK = {desc}", txt,
                                    page=g["pages"][0]))
        else:
            label = {"RGB": "DeviceRGB", "Gray": "DeviceGray"}[kind]
            findings.append(Finding(INFO, CAT_COLORS, f"{pages}: Default{kind} = {desc}",
                                    f"{label} gilt auf diesen Seiten als „{desc}“ (Farbraum /Default{kind}, "
                                    f"{where}). Ein RIP beachtet das je nach Einstellung.",
                                    page=g["pages"][0]))
    # „Kein Output Intent“ um das stattdessen geltende Profil ergänzen
    for f in findings:
        if f.category == CAT_DOC and f.title == "Kein Output Intent":
            dc = summary["default_cmyk"]
            if dc:
                f.detail += (f"\nStattdessen gilt für DeviceCMYK der DefaultCMYK der Datei: „{dc[0]}“ "
                             f"({_pages_txt(dc[2])}).")
            else:
                f.detail += ("\nDeviceCMYK ist damit nicht festgelegt. ProofView nimmt im Druckermodus das "
                             "Profil unter Einstellungen → Farbe → „DeviceCMYK interpretieren als“ "
                             "(Automatisch: ISO Coated v2 bzw. FOGRA39).")
            break


def run_preflight(pdf_path, settings, progress=None, cancel=None, password=None, source_path=None):
    """source_path: Originaldatei für die Anzeige (Dokumentinformationen), z. B. bei lokaler Kopie."""
    _ICC_DESC_CACHE.clear()      # Objektnummern gelten nur innerhalb einer Datei
    findings = []
    summary = {}
    pdf = pikepdf.open(pdf_path, password=password or "")
    doc = pymupdf.open(pdf_path)
    if doc.needs_pass:
        doc.authenticate(password or "")
    try:
        _doc_checks(pdf, doc, findings, summary, source_path or pdf_path)
        try:
            _default_cs_checks(pdf, findings, summary)
        except Exception:
            pass
        font_map = {}
        image_digest = {}
        objects = {}
        image_uses = {}
        all_spots = {}
        overlaps = {}
        npages = len(pdf.pages)
        for i, page in enumerate(pdf.pages):
            if cancel is not None and cancel.is_set():
                return findings, summary
            if progress:
                progress(i, npages)
            pno = i + 1
            geom = PageGeom.from_pikepdf(page)
            _format_checks(geom, pno, settings, findings)
            fpage = doc[i]
            _image_checks(fpage, pno, settings, findings, image_digest)
            for f in fpage.get_fonts(full=True):
                xref, ext, ftype, basefont, name = f[0], f[1], f[2], f[3], f[4]
                key = (xref, basefont) if xref else ("direct", basefont, pno)
                e = font_map.setdefault(key, {"ext": ext, "type": ftype,
                                               "name": basefont, "pages": []})
                if pno not in e["pages"]:
                    e["pages"].append(pno)
            lines = _collect_text_boxes(fpage, pno, font_map)
            analyzer = ContentAnalyzer(settings.hairline_mm, cancel)
            ana = analyzer.run(page)
            _refine_text_objects(analyzer.objects, lines)
            _contour_checks(analyzer.objects, pno, findings, overlaps)
            _finish_checks(analyzer.objects, pno, findings)
            _black_overprint_checks(analyzer.objects, pno, findings, settings)
            try:
                n_touch = _bleed_content_checks(analyzer.objects, geom, pno, settings, findings)
                _weigh_no_bleed(findings, geom, pno, n_touch, settings)
            except Exception:
                pass
            sbudget = 40000
            for o in analyzer.objects:
                o.pop("approx", None)
                o.pop("_sig", None)
                o.pop("clip", None)
                geo = o.pop("geo", None)  # Geometrie nur bei Bedarf (Umrissansicht) neu lesen
                # reine Konturen: Linie behalten, damit ein Klick nur auf der Linie trifft
                if geo and o.get("kind") == "Kontur (Linie)":
                    n = sum(len(p) for _, p in geo)
                    if n <= sbudget:
                        sbudget -= n
                        o["sgeo"] = [(bool(c), [(round(x, 2), round(y, 2)) for x, y in p])
                                     for c, p in geo]
            objects[pno] = analyzer.objects
            for og, n in analyzer.image_uses.items():
                image_uses[og] = image_uses.get(og, 0) + n
            _color_checks(ana, pno, findings, all_spots)
        _font_findings(font_map, findings)
        _broken_font_findings(pdf, findings)
        findings = _merge_format(findings)
        summary["spots"] = sorted(all_spots)
        summary["overlaps"] = overlaps
        summary["objects"] = objects
        summary["image_uses"] = image_uses
        summary["layers"] = bool(pdf.Root.get("/OCProperties"))
        summary["spot_pages"] = {k: sorted(set(v)) for k, v in all_spots.items()}
        try:
            from .spots import collect_spot_labs
            summary["spot_labs_colorants"] = collect_spot_labs(pdf, prefer="colorants")
            summary["spot_labs_object"] = collect_spot_labs(pdf, prefer="object")
            summary["spot_labs"] = summary["spot_labs_colorants"]
            summary["spot_defs"] = collect_spot_labs(pdf, all_defs=True)
        except Exception:
            summary["spot_labs"] = {}
            summary["spot_defs"] = {}
        _spot_conflicts(summary, findings)
        summary["pages"] = npages
        if progress:
            progress(npages, npages)
    finally:
        doc.close()
        pdf.close()
    return findings, summary


def _doc_checks(pdf, doc, findings, summary, path=""):
    root = pdf.Root
    ver = pdf.pdf_version
    summary["pdf_version"] = ver
    info = pdf.docinfo if "/Info" in pdf.trailer else {}
    producer = str(info.get("/Producer", "")) if info else ""
    creator = str(info.get("/Creator", "")) if info else ""
    summary["producer"] = producer
    summary["creator"] = creator
    pdfx = str(info.get("/GTS_PDFXVersion", "")) if info else ""
    try:
        with pdf.open_metadata() as meta:
            pdfx = pdfx or meta.get("pdfxid:GTS_PDFXVersion", "") or meta.get("pdfx:GTS_PDFXVersion", "")
    except Exception:
        pass
    summary["pdfx"] = pdfx
    lines = []
    if path:
        lines.append(f"Datei: {os.path.abspath(path)}")
        summary["path"] = os.path.abspath(path)
    lines += [f"PDF {ver}", f"{len(pdf.pages)} Seite(n)"]
    if creator:
        lines.append(f"Erstellt mit: {creator}")
    if producer:
        lines.append(f"PDF erzeugt mit: {producer}")
    findings.append(Finding(INFO, CAT_DOC, "Dokumentinformationen", "\n".join(lines)))
    if pdfx:
        findings.append(Finding(OK, CAT_DOC, f"PDF/X-Kennung: {pdfx}"))
    else:
        findings.append(Finding(INFO, CAT_DOC, "Keine PDF/X-Kennung",
                                "Die Datei ist nicht als PDF/X gekennzeichnet."))

    ois = root.get("/OutputIntents")
    summary["output_intent"] = None
    if ois:
        for oi in ois:
            ident = str(oi.get("/OutputConditionIdentifier", ""))
            cond = str(oi.get("/OutputCondition", "")) or str(oi.get("/Info", ""))
            prof = oi.get("/DestOutputProfile")
            desc = ""
            if prof is not None:
                try:
                    data = prof.read_bytes()
                    desc, cs, cls = read_icc(data)
                    if cs.strip() == "CMYK":
                        summary["output_intent"] = (desc or ident, data)
                except Exception:
                    pass
            txt = ident + (f" – {cond}" if cond and cond != ident else "")
            if desc:
                txt += f"\nEingebettetes Profil: {desc}"
            findings.append(Finding(INFO, CAT_DOC, "Output Intent: " + (ident or desc or "?"), txt))
    else:
        findings.append(Finding(INFO, CAT_DOC, "Kein Output Intent",
                                "Die Datei gibt keine Druckbedingung an."))

    if pdf.is_encrypted:
        findings.append(Finding(WARN, CAT_DOC, "Datei ist verschlüsselt",
                                "Manche RIPs verarbeiten verschlüsselte PDFs nicht."))
    ocp = root.get("/OCProperties")
    if ocp is not None:
        n = len(ocp.get("/OCGs", []))
        off = len(ocp.get("/D", {}).get("/OFF", [])) if "/D" in ocp else 0
        lvl = WARN if off else INFO
        txt = f"{n} Ebene(n)" + (f", davon {off} ausgeblendet" if off else "")
        findings.append(Finding(lvl, CAT_DOC, "Dokument enthält Ebenen", txt +
                                "\nPrüfen, ob alle druckrelevanten Ebenen sichtbar sind."))
    from .annots import page_annotations, summary_text
    by_page = {}
    for i, p in enumerate(pdf.pages):
        try:
            lst = page_annotations(p.obj)
        except Exception:
            lst = []
        if lst:
            by_page[i + 1] = lst
    summary["annots"] = by_page
    if by_page:
        findings.append(Finding(WARN, CAT_DOC, "Kommentare/Anmerkungen vorhanden",
                                summary_text(by_page), page=min(by_page), kind="annots",
                                page_boxes={pn: [o["bbox"] for o in lst]
                                            for pn, lst in by_page.items()}))


def _format_checks(geom, pno, s, findings):
    tw, th = geom.size_mm(geom.trim)
    mw, mh = geom.size_mm(geom.media)
    f = MM_PER_PT * geom.user_unit

    def same(a, b):
        return all(abs(x - y) * f < 0.05 for x, y in zip(a, b))

    def rel(box, ref):
        """Abstand einer Box zu einer äußeren/inneren Box: links, rechts, oben, unten (mm)."""
        return ((box[0] - ref[0]) * f, (ref[2] - box[2]) * f,
                (ref[3] - box[3]) * f, (box[1] - ref[1]) * f)

    def sides(d):
        l, r, t, b = (abs(v) for v in d)
        if max(l, r, t, b) - min(l, r, t, b) < 0.05:
            return f"{fmt_mm(l)} mm rundum"
        return f"links {fmt_mm(l)}, rechts {fmt_mm(r)}, oben {fmt_mm(t)}, unten {fmt_mm(b)} mm"

    lines = [f"MediaBox (ganze Seite): {fmt_mm(mw)} × {fmt_mm(mh)} mm"]
    boxes = [("CropBox", geom.crop, not same(geom.crop, geom.media))]
    if geom.has_bleed:
        boxes.append(("BleedBox", geom.bleed, True))
    if geom.has_trim:
        boxes.append(("TrimBox (Endformat)", geom.trim, True))
    if not same(geom.art, geom.crop):
        boxes.append(("ArtBox", geom.art, True))
    for name, box, show in boxes:
        w_, h_ = geom.size_mm(box)
        if not show:
            lines.append(f"{name}: wie MediaBox")
            continue
        txt = f"{name}: {fmt_mm(w_)} × {fmt_mm(h_)} mm"
        if same(box, geom.media):
            txt += " (wie MediaBox)"
        else:
            txt += f" – Abstand zur MediaBox {sides(rel(box, geom.media))}"
        if name == "BleedBox" and geom.has_trim and not same(box, geom.trim):
            txt += f"; um die TrimBox {sides(rel(geom.trim, box))}"
        lines.append(txt)
    if not geom.has_trim:
        lines.append(f"Keine TrimBox – als Seitenformat gilt die CropBox ({fmt_mm(tw)} × "
                     f"{fmt_mm(th)} mm)")
    if geom.rotate:
        lines.append(f"Seite ist um {geom.rotate}° gedreht (/Rotate)")
    if geom.user_unit != 1:
        lines.append(f"UserUnit {geom.user_unit:g} (Großformat-PDF)")
    title = f"{fmt_mm(tw)} × {fmt_mm(th)} mm"
    if not same(geom.trim, geom.media):
        title = (f"{'Endformat ' if geom.has_trim else ''}{title} · ganze Seite "
                 f"{fmt_mm(mw)} × {fmt_mm(mh)} mm")
    findings.append(Finding(INFO, CAT_FORMAT, f"Seite {pno}: {title}",
                            "\n".join(lines), page=pno, boxes=[geom.trim]))
    if not geom.has_trim:
        findings.append(Finding(WARN, CAT_FORMAT, f"Seite {pno}: keine TrimBox",
                                "Das Endformat ist nicht definiert. Beschnitt kann nicht geprüft werden.",
                                page=pno))
        return
    l, b, r, t = geom.bleed_mm()
    mn = min(l, b, r, t)
    txt = (f"Beschnitt: links {fmt_mm(l)}, rechts {fmt_mm(r)}, oben {fmt_mm(t)}, "
           f"unten {fmt_mm(b)} mm")
    if mn < 0.05:
        findings.append(Finding(ERROR if s.bleed_min_mm > 0 else INFO, CAT_FORMAT,
                                f"Seite {pno}: kein Beschnitt", txt, page=pno, boxes=[geom.trim]))
    elif mn + 0.05 < s.bleed_min_mm:
        findings.append(Finding(WARN, CAT_FORMAT,
                                f"Seite {pno}: Beschnitt unter {fmt_mm(s.bleed_min_mm)} mm",
                                txt, page=pno, boxes=[geom.trim]))
    else:
        findings.append(Finding(OK, CAT_FORMAT, f"Seite {pno}: Beschnitt {fmt_mm(mn)} mm", txt,
                                page=pno))


_BLEED_KINDS = ("Fläche", "Fläche mit Kontur", "Bild", "Bildmaske (einfarbig)")


def _white_color(col):
    """Farbtupel aus _color(): Papierweiß (kein Farbauftrag)?"""
    if not col:
        return False
    fam, _label, vals, _names = col
    if not vals:
        return False
    if fam in ("CMYK", "Spot", "DeviceN"):
        return all(v <= 0.001 for v in vals)
    if fam == "Gray":
        return vals[0] >= 0.999
    if fam == "RGB":
        return all(v >= 0.999 for v in vals)
    if fam == "Lab":
        return vals[0] >= 99.5
    return False


def _bleed_content_checks(objects, geom, pno, s, findings):
    """Randabfallende Flächen/Bilder, die an der Schnittkante enden (oder knapp davor) statt in
    den Beschnitt zu reichen. Gibt die Anzahl der Objekte an der Schnittkante zurück
    (None ohne TrimBox)."""
    if not geom.has_trim:
        return None
    need = s.bleed_min_mm if s.bleed_min_mm > 0 else 3.0
    f = MM_PER_PT * geom.user_unit
    T = geom.trim
    names = {"left": "links", "right": "rechts", "top": "oben", "bottom": "unten"}

    cands = []
    for o in objects:
        kind = str(o.get("kind", ""))
        if not (kind in _BLEED_KINDS or kind.startswith("Verlauf")):
            continue
        if kind.startswith("Fläche") and _white_color(o.get("fill")):
            continue
        b = o.get("bbox")
        if not b:
            continue
        # Abstand der Objektkante nach innen (mm; negativ = ragt in den Beschnitt)
        d = {"left": (b[0] - T[0]) * f, "right": (T[2] - b[2]) * f,
             "bottom": (b[1] - T[1]) * f, "top": (T[3] - b[3]) * f}
        # Ausdehnung entlang der Kante (innerhalb des Endformats)
        span_x = (max(b[0], T[0]), min(b[2], T[2]))
        span_y = (max(b[1], T[1]), min(b[3], T[3]))
        cands.append((o, b, d, span_x, span_y))

    def covered(side, span, me):
        """Liegt an dieser Kante ein anderes Objekt mit vollem Beschnitt über derselben Strecke?"""
        lo, hi = span
        for o2, b2, d2, sx2, sy2 in cands:
            if o2 is me or -d2[side] < need - 0.05:
                continue
            l2, h2 = sx2 if side in ("top", "bottom") else sy2
            if l2 <= lo + 0.5 / f and h2 >= hi - 0.5 / f:
                return True
        return False

    touch, near = {}, {}
    for o, b, d, sx, sy in cands:
        for side in ("left", "right", "top", "bottom"):
            span = sx if side in ("top", "bottom") else sy
            length = (span[1] - span[0]) * f
            if length < 2.0:
                continue
            di = d[side]
            if di <= 0.2 and -di < need - 0.05:
                if not covered(side, span, o):
                    touch.setdefault(side, []).append((o, b, -di, length))
            elif 0.2 < di <= 1.0 and length >= 5.0:
                if not covered(side, span, o):
                    near.setdefault(side, []).append((o, b, di, length))

    def describe(o, b):
        col = o.get("fill")
        c = f" {col[1]}" if col and col[1] else ""
        w, h = (b[2] - b[0]) * f, (b[3] - b[1]) * f
        return f"{o['kind']}{c}, {fmt_mm(w)} × {fmt_mm(h)} mm"

    n_touch = sum(len(v) for v in touch.values())
    if touch:
        lines = []
        for side in ("top", "bottom", "left", "right"):
            items = touch.get(side)
            if not items:
                continue
            o, b, beyond, _l = max(items, key=lambda it: it[3])
            how = ("endet an der Schnittkante" if beyond <= 0.2
                   else f"nur {fmt_mm(beyond)} mm Beschnitt")
            lines.append(f"{names[side]}: {len(items)} Objekt{'e' if len(items) > 1 else ''} – "
                         f"z. B. {describe(o, b)}, {how}")
        boxes = [b for items in touch.values() for _o, b, _x, _l in items][:200]
        findings.append(Finding(
            WARN, CAT_FORMAT, f"Seite {pno}: randabfallend ohne Beschnitt",
            "Flächen bzw. Bilder reichen bis an das Endformat, aber nicht "
            f"{fmt_mm(need)} mm in den Beschnitt. Beim Schneiden kann dort weißes Medium "
            "durchblitzen.\n\n" + "\n".join(lines), page=pno, boxes=boxes, count=n_touch))
    if near:
        lines = []
        for side in ("top", "bottom", "left", "right"):
            items = near.get(side)
            if not items:
                continue
            o, b, di, _l = max(items, key=lambda it: it[3])
            lines.append(f"{names[side]}: {len(items)} Objekt{'e' if len(items) > 1 else ''} – "
                         f"z. B. {describe(o, b)}, endet {fmt_mm(di)} mm vor der Schnittkante")
        boxes = [b for items in near.values() for _o, b, _x, _l in items][:200]
        findings.append(Finding(
            INFO, CAT_FORMAT, f"Seite {pno}: Objekte knapp vor der Schnittkante",
            "Flächen bzw. Bilder enden 0,2–1 mm vor dem Endformat. Sitzt der Schnitt nicht "
            "exakt, bleibt dort ein schmaler weißer Streifen. Gewollt? Sonst bis in den "
            "Beschnitt ziehen.\n\n" + "\n".join(lines), page=pno, boxes=boxes,
            count=sum(len(v) for v in near.values())))
    return n_touch


def _weigh_no_bleed(findings, geom, pno, n_touch, s):
    """„Kein Beschnitt“ nach Inhalt gewichten: ohne randabfallendes Motiv nur Info."""
    if n_touch is None:
        return
    f = MM_PER_PT * geom.user_unit
    room = min((geom.trim[0] - geom.media[0]) * f, (geom.trim[1] - geom.media[1]) * f,
               (geom.media[2] - geom.trim[2]) * f, (geom.media[3] - geom.trim[3]) * f)
    for k, fd in enumerate(findings):
        if fd.page != pno or fd.category != CAT_FORMAT:
            continue
        if fd.title == f"Seite {pno}: kein Beschnitt":
            if n_touch == 0:
                findings[k] = Finding(INFO, CAT_FORMAT,
                                      f"Seite {pno}: kein Beschnitt – nicht nötig",
                                      fd.detail + "\nKein Objekt reicht bis an das Endformat "
                                      "(Motiv mit Rand) – Beschnitt wird nicht gebraucht.",
                                      page=pno, boxes=fd.boxes)
            elif room >= 0.5:
                findings[k] = Finding(fd.level, CAT_FORMAT, fd.title,
                                      fd.detail + f"\nUm das Endformat ist {fmt_mm(room)} mm "
                                      "Platz (MediaBox), der Inhalt reicht aber nicht hinein "
                                      + ("und die BleedBox liegt auf dem Endformat."
                                         if geom.has_bleed else "und keine BleedBox ist angelegt."),
                                      page=pno, boxes=fd.boxes)
        elif fd.title.startswith(f"Seite {pno}: Beschnitt unter") and n_touch == 0:
            findings[k] = Finding(INFO, fd.category, fd.title + " – nicht nötig",
                                  fd.detail + "\nKein Objekt reicht bis an das Endformat.",
                                  page=pno, boxes=fd.boxes)


RGB_DETAIL = ("Wird bei der Ausgabe nach CMYK umgerechnet – das Ergebnis hängt von der "
              "Druckerei bzw. dem RIP ab. Softproof prüfen.")


WIDE_RGB_RE = re.compile(r"adobe\s*rgb|display\s*p3|\bp3\b|dci|prophoto|romm|eci[\s_-]?rgb|"
                         r"wide\s*gamut|rec\.?\s*2020|bt\.?\s*2020", re.IGNORECASE)


def _image_checks(fpage, pno, s, findings, seen_digest):
    inv = ~fpage.transformation_matrix
    rgb_imgs = {}          # Farbraum -> [(Name, Größe, Box)]
    for info in fpage.get_image_info(xrefs=True):
        a, b, c, d, e, f = info["transform"]
        wpt = math.hypot(a, b)
        hpt = math.hypot(c, d)
        if wpt < 0.5 or hpt < 0.5:
            continue
        pw, ph = info["width"], info["height"]
        ppi_x = pw / (wpt / 72)
        ppi_y = ph / (hpt / 72)
        ppi = min(ppi_x, ppi_y)
        r = pymupdf.Rect(info["bbox"]) * inv
        box = (r.x0, r.y0, r.x1, r.y1)
        cs = info.get("cs-name") or ""
        bpc = info.get("bpc", 8)
        size_mm = f"{fmt_mm(wpt * MM_PER_PT)} × {fmt_mm(hpt * MM_PER_PT)} mm"
        name = f"Bild {pw}×{ph} px"
        detail = (f"Platziert: {size_mm}\nEffektive Auflösung: {ppi_x:.0f} × {ppi_y:.0f} ppi\n"
                  f"Farbraum: {cs or '?'}, {bpc} Bit")
        if bpc == 1:
            lvl = INFO
        elif ppi < s.img_ppi_error:
            lvl = ERROR
        elif ppi < s.img_ppi_warn:
            lvl = WARN
        else:
            lvl = OK
        findings.append(Finding(lvl, CAT_IMAGES, f"S. {pno}: {name}, {ppi:.0f} ppi", detail,
                                page=pno, boxes=[box]))
        csl = cs.lower()
        if "rgb" in csl or (info.get("colorspace") == 3 and "lab" not in csl):
            rgb_imgs.setdefault(cs or "RGB", []).append((name, size_mm, box))
        elif "lab" in csl:
            findings.append(Finding(INFO, CAT_COLORS, f"S. {pno}: Lab-Bild", name,
                                    page=pno, boxes=[box]))
    # RGB-Bilder je Seite und Farbraum zusammenfassen
    for cs, items in sorted(rgb_imgs.items()):
        n = len(items)
        title = (f"S. {pno}: RGB-Bild ({cs})" if n == 1 else
                 f"S. {pno}: {n} RGB-Bilder ({cs})")
        lines = [f"{nm}, {sz}" for nm, sz, _ in items[:12]]
        if n > 12:
            lines.append(f"… und {n - 12} weitere")
        findings.append(Finding(WARN, CAT_COLORS, title, "\n".join(lines) + "\n" + RGB_DETAIL,
                                page=pno, boxes=[b for _, _, b in items], count=n,
                                rgb="icc" if "icc" in cs.lower() else "device"))
        if WIDE_RGB_RE.search(cs):
            it = int(getattr(s, "intent_rgb_img", 0))
            names = {0: "perzeptiv", 1: "relativ farbmetrisch", 2: "Sättigung",
                     3: "absolut farbmetrisch"}
            prof = cs[cs.find(",") + 1:].rstrip(")") if "," in cs else cs
            txt = (f"„{prof}“ ist größer als übliche Druckerfarbräume. Gesättigte Farben liegen "
                   "teils außerhalb und werden je nach Rendering Intent unterschiedlich gedruckt:\n"
                   "perzeptiv – der ganze Farbraum wird über die Perceptual-Tabelle des "
                   "Druckerprofils komprimiert (weiche Verläufe, etwas weniger Sättigung);\n"
                   "relativ/absolut – Farben außerhalb werden auf den Rand geschnitten (Flächen und "
                   "Abrisse in gesättigten Verläufen möglich).\n\n"
                   f"ProofView rechnet RGB-Bilder derzeit {names.get(it, '')} "
                   "(Einstellungen → Farbe → Rendering Intents). Im RIP gilt der Intent für RGB-"
                   "Bilder – in PrintFactory unter Preferences → Color → RGB Image; eingebettete "
                   "Profile müssen dort verwendet werden und ein Referenzprofil (Normalized "
                   "printing) darf nicht gesetzt sein, sonst wird das Profil ignoriert.")
            findings.append(Finding(WARN if it in (1, 3) else INFO, CAT_COLORS,
                                    f"S. {pno}: großer RGB-Farbraum ({prof})", txt,
                                    page=pno, boxes=[b for _, _, b in items], count=n))


def page_ranges(pages):
    pages = sorted(set(pages))
    out, start, prev = [], None, None
    for p in pages:
        if start is None:
            start = prev = p
        elif p == prev + 1:
            prev = p
        else:
            out.append((start, prev))
            start = prev = p
    if start is not None:
        out.append((start, prev))
    return ", ".join(f"{a}" if a == b else f"{a}–{b}" for a, b in out)


def _merge_format(findings):
    """Gleichartige Format-Meldungen mehrerer Seiten zusammenfassen."""
    groups, rest = {}, []
    for f in findings:
        if f.category == CAT_FORMAT and f.page and f.title.startswith(f"Seite {f.page}: "):
            key = (f.level, f.title.split(": ", 1)[1])
            groups.setdefault(key, []).append(f)
        else:
            rest.append(f)
    merged = []
    for (level, title), items in groups.items():
        if len(items) == 1:
            merged.append(items[0])
            continue
        first = items[0]
        pages = [f.page for f in items]
        merged.append(Finding(level, CAT_FORMAT, f"Seiten {page_ranges(pages)}: {title}",
                              first.detail + f"\n\nBetrifft {len(items)} Seiten.",
                              page=first.page, boxes=first.boxes, count=len(items)))
    return rest + merged


def _font_key(name):
    """Schriftname vergleichbar machen: Teilmengen-Präfix weg, nur Buchstaben/Ziffern."""
    name = name or ""
    if len(name) > 7 and name[6] == "+" and name[:6].isupper():
        name = name[7:]
    key = "".join(ch for ch in name.lower() if ch.isalnum())
    for suffix in ("identityh", "identityv"):
        if key.endswith(suffix) and len(key) > len(suffix):
            key = key[:-len(suffix)]
    return key


def _collect_text_boxes(fpage, pno, font_map):
    """Position aller Textzeilen je Schrift (für die Markierung im Dokument)."""
    try:
        data = fpage.get_text("dict")
    except Exception:
        return
    inv = ~fpage.transformation_matrix
    lines_out = []
    by_key = {}
    for e in font_map.values():
        if pno in e["pages"]:
            by_key.setdefault(_font_key(e["name"]), []).append(e)
    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            # Spans gleicher Schrift innerhalb einer Zeile zusammenfassen
            groups = {}
            for span in line.get("spans", []):
                if not span.get("text", "").strip():
                    continue
                k = _font_key(span.get("font", ""))
                r = pymupdf.Rect(span["bbox"])
                groups[k] = groups[k] | r if k in groups else r
            for k, r in groups.items():
                pr0 = r * inv
                lines_out.append((k, (pr0.x0, min(pr0.y0, pr0.y1), pr0.x1, max(pr0.y0, pr0.y1))))
                targets = by_key.get(k)
                if not targets and k:
                    # Fallback: ähnlichster Name (z. B. „Arial“ vs. „ArialMT“)
                    best, best_len = None, 0
                    for kk, v in by_key.items():
                        if kk and (kk.startswith(k) or k.startswith(kk)):
                            common = min(len(kk), len(k))
                            if common > best_len:
                                best, best_len = v, common
                    targets = best
                if not targets:
                    continue
                pr = r * inv
                box = (pr.x0, min(pr.y0, pr.y1), pr.x1, max(pr.y0, pr.y1))
                for e in targets:
                    lst = e.setdefault("boxes", {}).setdefault(pno, [])
                    if len(lst) < MAX_BOXES:
                        lst.append(box)
    return lines_out


def _refine_text_objects(objects, lines):
    """Geschätzte Textboxen durch die tatsächlichen Zeilenboxen (PyMuPDF) ersetzen."""
    if not lines:
        return
    for o in objects:
        if o.get("kind") != "Text":
            continue
        fk = _font_key(o.get("font", ""))
        size = max(o.get("size_pt", 0), 1.0)
        hits = []
        for k, lb in lines:
            if fk and k and not (k == fk or k.startswith(fk) or fk.startswith(k)):
                continue
            for ab in o.get("approx", ()):
                # Anfangspunkt des Textstücks (links, Grundlinie) liegt in der Zeile
                x, y = ab[0], ab[1] + size * 0.25
                if (lb[0] - size * 0.6 <= x <= lb[2] and lb[1] - size * 0.3 <= y <= lb[3] + size * 0.3):
                    hits.append(lb)
                    break
        if hits:
            b = (min(h[0] for h in hits), min(h[1] for h in hits),
                 max(h[2] for h in hits), max(h[3] for h in hits))
            if o.get("clip"):
                b = _intersect(o["clip"], b) or b
            o["bbox"] = b


def _font_findings(font_map, findings):
    if not font_map:
        findings.append(Finding(INFO, CAT_FONTS, "Keine Schriften verwendet",
                                "Texte sind ggf. in Pfade umgewandelt."))
        return
    for key, e in sorted(font_map.items(), key=lambda kv: kv[1]["name"]):
        name = e["name"] or "(ohne Namen)"
        subset = len(name) > 7 and name[6] == "+" and name[:6].isupper()
        clean = name[7:] if subset else name
        pages = ", ".join(str(p) for p in e["pages"][:15]) + (" …" if len(e["pages"]) > 15 else "")
        embedded = e["ext"] not in ("n/a", "", None)
        typ = e["type"]
        detail = f"Typ: {typ}\nSeiten: {pages}"
        pb = e.get("boxes", {})
        n_lines = sum(len(v) for v in pb.values())
        if n_lines:
            detail += f"\nVerwendet in {n_lines} Textzeile(n) – im Dokument markiert"
        if typ == "Type3":
            findings.append(Finding(WARN, CAT_FONTS, f"{clean} (Type 3)",
                                    detail + "\nType-3-Schriften können in RIPs Probleme machen.",
                                    page=e["pages"][0], page_boxes=pb))
        elif not embedded:
            findings.append(Finding(ERROR, CAT_FONTS, f"{clean} – nicht eingebettet",
                                    detail + "\nDer RIP ersetzt die Schrift ggf. durch eine andere.",
                                    page=e["pages"][0], page_boxes=pb))
        else:
            findings.append(Finding(OK, CAT_FONTS, f"{clean}" + (" (Teilmenge)" if subset else ""),
                                    detail + f"\nEingebettet ({e['ext']})", page=e["pages"][0],
                                    page_boxes=pb))


def _color_checks(ana, pno, findings, all_spots):
    c = ana
    for label, (count, fam, boxes, device) in sorted(c.used.items()):
        if fam == "RGB":
            findings.append(Finding(WARN, CAT_COLORS, f"S. {pno}: RGB-Objekte ({label})",
                                    f"{count} Objekt(e) mit {label}.\n" + RGB_DETAIL,
                                    page=pno, boxes=boxes, count=count,
                                    rgb="device" if device else "icc"))
        elif fam == "Lab":
            findings.append(Finding(INFO, CAT_COLORS, f"S. {pno}: Lab-Objekte",
                                    f"{count} Objekt(e)", page=pno, boxes=boxes, count=count))
    for name, (count, boxes) in sorted(c.spots.items()):
        all_spots.setdefault(name, []).append(pno)
        findings.append(Finding(INFO, CAT_COLORS, f"S. {pno}: Spotfarbe „{name}“",
                                f"{count} Verwendung(en).\nIm RIP prüfen, ob die Spotfarbe "
                                "aus der Bibliothek ersetzt oder über die Alternativfarbe "
                                "ausgegeben wird.", page=pno, boxes=boxes, count=count))
    if c.white_op:
        findings.append(Finding(ERROR, CAT_COLORS, f"S. {pno}: Weiß überdruckend",
                                f"{len(c.white_op)} Objekt(e) in Weiß sind auf Überdrucken "
                                "gesetzt und verschwinden im Druck.", page=pno,
                                boxes=[b for b in c.white_op if b], count=len(c.white_op)))
    if c.hairlines:
        thinnest = min(w for w, _ in c.hairlines)
        findings.append(Finding(WARN, CAT_COLORS, f"S. {pno}: Haarlinien",
                                f"{len(c.hairlines)} Linie(n) dünner als die Grenze, "
                                f"dünnste {thinnest:.3f} mm".replace(".", ","),
                                page=pno, boxes=[b for _, b in c.hairlines if b][:MAX_BOXES],
                                count=len(c.hairlines)))
    if c.missing:
        total = sum(c.missing.values())
        lines = [f"{kind} „{name}“ – {n}× verwendet"
                 for (kind, name), n in sorted(c.missing.items(), key=lambda kv: -kv[1])[:20]]
        if len(c.missing) > 20:
            lines.append(f"… und {len(c.missing) - 20} weitere")
        findings.append(Finding(WARN, CAT_DOC, f"S. {pno}: Fehlende Ressourcen",
                                "Der Seiteninhalt verweist auf Ressourcen, die in der Datei "
                                "fehlen:\n" + "\n".join(lines) + "\n\nMeist ein Fehler des "
                                "erzeugenden Programms. Acrobat überspringt solche Verweise, "
                                "andere Programme und RIPs brechen das Rendern der Seite ggf. ab "
                                "oder lassen Inhalte weg. Ausgabe im RIP prüfen, ggf. die PDF "
                                "neu erzeugen.", page=pno, count=total))
    if c.transp:
        findings.append(Finding(INFO, CAT_COLORS, f"S. {pno}: Transparenzen",
                                "Gefunden: " + "; ".join(sorted(c.transp_reasons)) +
                                "\nDie Darstellung hängt von der Transparenzverarbeitung im RIP ab.",
                                page=pno, boxes=[b for _, b in c.transp if b], count=len(c.transp)))


def _broken_font_findings(pdf, findings):
    """Type1-Schriften, die als CID-Schrift eingebettet sind (z. B. PrintFactory-Reports)."""
    from .fontfix import broken_cid_type1
    names = set()
    try:
        for o in pdf.objects:
            if isinstance(o, pikepdf.Dictionary) and broken_cid_type1(o):
                names.add(str(o.get("/BaseFont", "?")).lstrip("/"))
    except Exception:
        return
    for name in sorted(names):
        findings.append(Finding(
            WARN, CAT_FONTS, f"{name} – nicht normgerecht eingebettet",
            "Eine Type1-Schrift ist als CID-Schrift (CIDFontType0) eingebettet. Laut PDF-Norm "
            "muss sie dort im CFF-Format vorliegen. Acrobat zeigt die Datei trotzdem richtig an, "
            "andere Programme und RIPs können Zeichensalat ausgeben.\n"
            "ProofView wandelt die Schrift für die Anzeige um (die Datei bleibt unverändert). "
            "Typisch für PDFs aus PrintFactory (z. B. Certify-Reports)."))


def _contour_checks(objects, pno, findings, overlaps):
    """Doppelt übereinanderliegende Konturen in Spotfarbe (Plotter schneidet doppelt)."""
    from .outline import find_overlaps, overlap_length_mm, piece_boxes, is_cut_name
    try:
        ov = find_overlaps(objects)
    except Exception:
        return
    for name, pieces in sorted(ov.items()):
        mm = overlap_length_mm(pieces)
        if mm < 0.5:
            continue
        overlaps.setdefault(pno, {})[name] = pieces
        cut = is_cut_name(name)
        findings.append(Finding(
            ERROR if cut else WARN, CAT_COLORS,
            f"S. {pno}: Doppelte Kontur „{name}“ ({fmt_mm(mm)} mm)",
            f"Konturen in der Spotfarbe „{name}“ liegen auf {fmt_mm(mm)} mm Länge "
            "übereinander (doppelter Pfad oder gemeinsame Kante zweier Formen).\n"
            + ("Ein Schneideplotter oder Stanzwerkzeug fährt diese Stellen mehrfach ab. "
               if cut else "Bei Schneide- oder Rillkonturen würde diese Stelle mehrfach "
               "bearbeitet. ")
            + "In der Ansicht „Umrisse“ sind die Stellen rot hervorgehoben.",
            page=pno, boxes=piece_boxes(pieces), count=len(pieces)))


def _finish_checks(objects, pno, findings):
    """Weiß/Lack in Spotfarbe ohne Überdrucken über anderem Inhalt: spart die Farben
    darunter aus (klassischer Fehler bei Weiß- und Lackdruck, z. B. Roland LEC2)."""
    from .outline import finish_spots
    hits = {}          # (Name, Art) -> [bbox]
    for i, o in enumerate(objects):
        fs = finish_spots(o)
        if not fs:
            continue
        for name, kind, key in fs:
            op = o.get("op_fill" if key == "fill" else "op_stroke")
            if op:
                continue
            bb = o.get("bbox")
            if not bb:
                continue
            # liegt darunter (früher gezeichnet) farbiger Inhalt?
            under = False
            for j in range(i - 1, -1, -1):
                p = objects[j]
                pb = p.get("bbox")
                if not pb or pb[2] <= bb[0] or pb[0] >= bb[2] or pb[3] <= bb[1] or pb[1] >= bb[3]:
                    continue
                if finish_spots(p) and not _has_other_color(p):
                    continue
                under = True
                break
            if under:
                hits.setdefault((name, kind), []).append(tuple(bb))
    for (name, kind), boxes in sorted(hits.items()):
        what = "Weiß" if kind == "white" else "Lack"
        findings.append(Finding(
            WARN, CAT_COLORS,
            f"S. {pno}: {what} „{name}“ ohne Überdrucken ({len(boxes)}×)",
            f"{len(boxes)} Objekt(e) in der Spotfarbe „{name}“ liegen über anderem Inhalt, "
            "stehen aber nicht auf Überdrucken.\n"
            f"Ohne Überdrucken spart {'das Weiß' if kind == 'white' else 'der Lack'} die Farben "
            "darunter aus – an diesen Stellen fehlt dann das Motiv. Im Layoutprogramm für "
            f"{'das Weiß' if kind == 'white' else 'den Lack'} „Fläche/Kontur überdrucken“ "
            "aktivieren (bzw. so, wie es das RIP für Effektfarben verlangt).\n"
            "In der Ansicht „Umrisse“ sind Weiß und Lack türkis hervorgehoben.",
            page=pno, boxes=boxes[:300], count=len(boxes)))


def _black_value(col):
    """Schwarzanteil 0..1 einer Füllfarbe (CMYK-K bzw. DeviceGray-Schwarz), sonst None."""
    if not col:
        return None
    fam, _label, vals = col[0], col[1], col[2]
    if fam == "CMYK" and len(vals) >= 4:
        return vals[3]
    if fam == "Gray" and len(vals) >= 1 and "Device" in (col[1] or ""):
        return 1.0 - vals[0]
    names = tuple(col[3] or ()) if len(col) > 3 else ()
    if fam == "Spot" and names == ("Black",) and vals:      # Separation /Black
        return vals[0]
    return None


def _has_ink(o):
    """Trägt das Objekt Farbe auf (Bild oder nicht weiße Füllung/Kontur)?"""
    if o.get("kind") == "Bild" or str(o.get("kind", "")).startswith("Verlauf"):
        return True
    for key in ("fill", "stroke"):
        col = o.get(key)
        if not col:
            continue
        fam, vals = col[0], col[2]
        if fam in ("CMYK", "Spot", "DeviceN") and any(v > 0.005 for v in vals):
            return True
        if fam in ("Gray", "RGB") and any(v < 0.995 for v in vals):
            return True
        if fam == "Lab" and vals and vals[0] < 99.5:
            return True
        if fam not in ("CMYK", "Spot", "DeviceN", "Gray", "RGB", "Lab"):
            return True
    return False


def _black_overprint_checks(objects, pno, findings, settings):
    """Große schwarze Flächen (K100 oder Tiefschwarz) auf Überdrucken über anderem Inhalt:
    der Untergrund addiert sich zum Farbauftrag – sichtbarer Absatz in der schwarzen Fläche."""
    kmin = getattr(settings, "blackop_k", 95.0) / 100.0
    amin = getattr(settings, "blackop_min_cm2", 4.0)
    smin = getattr(settings, "blackop_min_mm", 5.0)
    cm = MM_PER_PT / 10.0
    boxes = []
    for i, o in enumerate(objects):
        if not str(o.get("kind", "")).startswith("Fläche") or not o.get("op_fill"):
            continue
        k = _black_value(o.get("fill"))
        bb = o.get("bbox")
        if k is None or k < kmin or not bb:
            continue
        w_mm, h_mm = (bb[2] - bb[0]) * MM_PER_PT, (bb[3] - bb[1]) * MM_PER_PT
        if w_mm < smin or h_mm < smin or (w_mm * h_mm) / 100.0 < amin:
            continue
        under = False
        for j in range(i - 1, -1, -1):
            p = objects[j]
            pb = p.get("bbox")
            if not pb or pb[2] <= bb[0] or pb[0] >= bb[2] or pb[3] <= bb[1] or pb[1] >= bb[3]:
                continue
            if _has_ink(p):
                under = True
                break
        if under:
            boxes.append(tuple(bb))
    if not boxes:
        return
    sizes = ", ".join(f"{(b[2] - b[0]) * cm:.1f} × {(b[3] - b[1]) * cm:.1f} cm".replace(".", ",")
                      for b in boxes[:5]) + (" …" if len(boxes) > 5 else "")
    findings.append(Finding(
        WARN, CAT_COLORS,
        f"S. {pno}: Schwarze Fläche überdruckt Inhalt ({len(boxes)}×)",
        f"Schwarze Fläche(n) (K ≥ {kmin * 100:.0f} %, auch Tiefschwarz) stehen auf "
        f"Überdrucken und liegen über anderem Inhalt.\nGröße: {sizes}\n"
        "Der Untergrund addiert sich zum Farbauftrag des Schwarz: Wo darunter Farbe liegt, "
        "entsteht in der schwarzen Fläche ein sichtbarer Absatz (Glanz, Dichte, Farbstich), "
        "der die Kanten des Untergrunds nachzeichnet.\n"
        "Gewollt? Sonst im Layoutprogramm „Fläche überdrucken“ ausschalten.",
        page=pno, boxes=boxes[:300], count=len(boxes), kind="blackop"))


def _has_other_color(o):
    """Hat das Objekt außer Weiß/Lack noch andere Farbe (oder ist es ein Bild)?"""
    from .outline import spot_names, finish_kind
    if o.get("kind") == "Bild":
        return True
    for key in ("fill", "stroke"):
        col = o.get(key)
        if not col:
            continue
        if col[0] != "Spot":
            return True
        if any(finish_kind(n) is None for n in spot_names(col)):
            return True
    return False


# ---------------------------------------------------------------------------
# Farbauftrag aus dem Rendering
# ---------------------------------------------------------------------------

def tac_findings(result, pno, limit):
    tac = result.tac()
    mx = float(tac.max()) if tac.size else 0.0
    over = tac > limit
    share = float(over.mean() * 100) if tac.size else 0.0
    detail = (f"Maximum: {mx:.0f} %\nGrenzwert: {limit:.0f} %\n"
              f"Fläche über Grenzwert: {share:.2f} % der Seite\n"
              f"(gemessen bei {result.dpi:.0f} dpi – feine Details werden gemittelt)")
    if mx > limit:
        boxes = _regions(over)
        return Finding(ERROR if share > 0.5 else WARN, CAT_TAC,
                       f"S. {pno}: Farbauftrag {mx:.0f} %", detail, page=pno,
                       px_boxes=boxes, px_dpi=result.dpi)
    return Finding(OK, CAT_TAC, f"S. {pno}: Farbauftrag max. {mx:.0f} %", detail, page=pno)


def _regions(mask, cell=24):
    """Grobe Rechtecke um Bereiche über dem Grenzwert (Raster-Zusammenfassung)."""
    h, w = mask.shape
    gh, gw = (h + cell - 1) // cell, (w + cell - 1) // cell
    pad = np.zeros((gh * cell, gw * cell), dtype=bool)
    pad[:h, :w] = mask
    grid = pad.reshape(gh, cell, gw, cell).any(axis=(1, 3))
    boxes = []
    visited = np.zeros_like(grid)
    for gy in range(gh):
        for gx in range(gw):
            if grid[gy, gx] and not visited[gy, gx]:
                # Flutfüllung
                stack = [(gy, gx)]
                visited[gy, gx] = True
                y0 = y1 = gy
                x0 = x1 = gx
                while stack:
                    cy, cx = stack.pop()
                    y0, y1, x0, x1 = min(y0, cy), max(y1, cy), min(x0, cx), max(x1, cx)
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < gh and 0 <= nx < gw and grid[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            stack.append((ny, nx))
                sub = mask[y0 * cell:(y1 + 1) * cell, x0 * cell:(x1 + 1) * cell]
                ys, xs = np.nonzero(sub)
                boxes.append((x0 * cell + xs.min(), y0 * cell + ys.min(),
                              x0 * cell + xs.max() + 1, y0 * cell + ys.max() + 1))
                if len(boxes) >= MAX_BOXES:
                    return boxes
    return boxes


def sort_findings(findings):
    return sorted(findings, key=lambda f: (CATEGORIES.index(f.category)
                                           if f.category in CATEGORIES else 99,
                                           LEVEL_ORDER[f.level], f.page or 0))


def _spot_conflicts(summary, findings):
    from .spots import delta_e2000
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    for name, labs in sorted(summary.get("spot_defs", {}).items()):
        if len(labs) < 2:
            continue
        mx = max(delta_e2000(a, b) for i, a in enumerate(labs) for b in labs[i + 1:])
        if mx <= 2:
            continue
        lines = [f"{i + 1}. Lab {f1(l[0])} / {f1(l[1])} / {f1(l[2])}" for i, l in enumerate(labs)]
        pages = summary.get("spot_pages", {}).get(name) or [None]
        findings.append(Finding(WARN, CAT_COLORS,
                                f"„{name}“ mehrfach unterschiedlich definiert (ΔE {f1(mx)})",
                                "Die Spotfarbe ist in der Datei mit verschiedenen Lab-Werten "
                                "angelegt:\n" + "\n".join(lines) +
                                "\n\nAcrobat zeigt in der Normalansicht die Alternativfarbe des "
                                "Objekts, ein RIP wie PrintFactory verwendet in der Regel die "
                                "Colorants-Definition (den Bibliothekswert). ProofView rechnet "
                                "standardmäßig wie der RIP; umstellbar unter Einstellungen → Farbe.",
                                page=pages[0]))


def _alt_text(alt):
    fam, vals = alt
    if fam == "CMYK":
        return "DeviceCMYK " + " / ".join(f"{v * 100:.0f}" for v in vals) + " %"
    if fam == "RGB":
        return "RGB " + " / ".join(f"{v * 255:.0f}" for v in vals)
    if fam == "Gray":
        return f"Grau {vals[0] * 100:.0f} %"
    return "Lab " + " / ".join(f"{v:.1f}".replace(".", ",") for v in vals)


def alt_to_lab(alt, ref_profile):
    """Lab des Volltons aus der Alternativfarbe (CMYK über das Referenzprofil)."""
    from PIL import Image, ImageCms
    fam, vals = alt
    if fam == "Lab":
        return tuple(vals)
    lab = ImageCms.createProfile("LAB", 5000)
    if fam == "CMYK":
        if not ref_profile:
            return None
        im = Image.new("CMYK", (1, 1), tuple(int(round(min(max(v, 0), 1) * 255)) for v in vals))
        t = ImageCms.buildTransform(ImageCms.getOpenProfile(ref_profile), lab, "CMYK", "LAB",
                                    renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
    else:
        c = vals if fam == "RGB" else (vals[0],) * 3
        im = Image.new("RGB", (1, 1), tuple(int(round(min(max(v, 0), 1) * 255)) for v in c))
        t = ImageCms.buildTransform(ImageCms.createProfile("sRGB"), lab, "RGB", "LAB",
                                    renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
    L, a, b = ImageCms.applyTransform(im, t).getpixel((0, 0))
    return (L / 2.55, a - 128, b - 128)


def spot_gamut_findings(spot_labs, spot_pages, out_profile, profile_name, limit=3.0,
                        alts=None, lib_map=None, lib_mode="always", ref_profile=None,
                        ref_name="", has_oi=True, libs_loaded=False, mixes=(), inks=None,
                        ref_note="", ref_intent=""):
    """Spotfarben: Definition (Alternativfarbe, Bibliothek), Name und Erreichbarkeit mit dem
    Ausgabeprofil."""
    from .spots import delta_e2000
    from .spotlib import name_problems
    from . import spot_rating
    alts = alts or {}
    lib_map = lib_map or {}
    out = []
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    lab3 = lambda l: f"{f1(l[0])} / {f1(l[1])} / {f1(l[2])}"
    names = sorted(set(spot_labs) | set(spot_pages) | set(alts))
    for name in names:
        if name in ("All", "None"):
            continue
        pages = spot_pages.get(name) or []
        page = pages[0] if pages else None
        alt = alts.get(name)
        pdf_lab = spot_labs.get(name)
        alt_lab = None
        if alt is not None:
            try:
                alt_lab = alt_to_lab(alt, ref_profile)
            except Exception:
                alt_lab = None
        lib = lib_map.get(name)
        lib_used = lib is not None and (lib_mode == "always" or not (alt and alt[0] == "Lab"))
        info = []
        if alt is not None:
            line = f"Alternativfarbe in der PDF: {_alt_text(alt)}"
            if alt[0] != "Lab" and alt_lab is not None:
                line += f" → Lab {lab3(alt_lab)}"
                if alt[0] == "CMYK" and ref_name:
                    line += f" (über {ref_name}" + (f", {ref_note}" if ref_note else "") + ")"
            info.append(line)
            if alt[0] == "CMYK" and ref_intent:
                info.append(f"So gedruckt, wenn der RIP den Namen nicht kennt: {ref_intent}.")
            if alt[0] == "CMYK" and not has_oi:
                info.append("Die Datei hat keinen Output Intent – auf welche Druckbedingung sich "
                            "diese CMYK-Werte beziehen, ist nicht festgelegt.")
        similar = lib is not None and len(lib) > 3 and lib[3]
        if lib is not None:
            info.append(f"Bibliothek „{lib[1]}“"
                        + (f" (ähnlicher Name „{lib[2]}“)" if similar else "")
                        + f": Lab {lab3(lib[0])}"
                        + ("" if lib_used else " (nicht verwendet – Lab-Wert der PDF hat Vorrang)"))
        if lib_used and name in mixes:
            info.append("Kommt auch in DeviceN-Mischungen (mehrere Farbmittel) vor – dort zeigt "
                        "ProofView weiter die Ersatzfunktion der Datei, nicht den Bibliothekswert.")
        elif libs_loaded and lib is None:
            info.append("In den Spotfarben-Bibliotheken nicht gefunden – angezeigt (und im RIP "
                        "ohne eigene Bibliothek gedruckt) wird die Alternativfarbe.")
        # Name prüfen
        probs = name_problems(name)
        if probs and lib is None:
            out.append(Finding(WARN, CAT_COLORS, f"Spotfarbe „{name}“: Name prüfen",
                               "Auffällig: " + ", ".join(probs) + ".\nEine Farbbibliothek im RIP "
                               "erkennt die Farbe so vermutlich nicht – dann wird die "
                               "Alternativfarbe gedruckt.\n\n" + "\n".join(info), page=page))
        if similar:
            de_txt = ""
            if alt_lab is not None:
                de_txt = f" (ΔE00 {f1(delta_e2000(lib[0], alt_lab))} zum Bibliothekswert)"
            out.append(Finding(WARN, CAT_COLORS,
                               f"Spotfarbe „{name}“: nur ähnlich zu „{lib[2]}“",
                               f"Der Name steht so nicht in der Bibliothek. ProofView zeigt die "
                               f"Farbe mit dem Wert von „{lib[2]}“ ({lib[1]}) an – ein RIP "
                               "erkennt den Namen vermutlich nicht und druckt die "
                               f"Alternativfarbe{de_txt}.\n"
                               "Vergleich: Schalter „Spotfarben: Bibliothek / PDF“ in der "
                               "Werkzeugleiste.\n\n" + "\n".join(info), page=page))
        # Alternativfarbe gegen Bibliothek
        if lib is not None and not similar and alt_lab is not None:
            de_alt = delta_e2000(lib[0], alt_lab)
            if de_alt > 10:
                out.append(Finding(WARN, CAT_COLORS,
                                   f"Spotfarbe „{name}“: Alternativfarbe weicht ab "
                                   f"(ΔE {f1(de_alt)})",
                                   f"Die Alternativfarbe der PDF liegt um ΔE00 {f1(de_alt)} neben "
                                   "dem Bibliothekswert. Druckt ein RIP ohne diese Bibliothek "
                                   "(oder erkennt den Namen nicht), kommt eine andere Farbe "
                                   "heraus.\n\n" + "\n".join(info), page=page))
        lab = lib[0] if lib_used else (pdf_lab or alt_lab)
        src = ("Bibliothek" if lib_used else "Datei (Lab)" if pdf_lab else
               "Alternativfarbe")
        if lab is None:
            out.append(Finding(INFO, CAT_COLORS, f"Spotfarbe „{name}“: kein Lab-Sollwert",
                               "\n".join(info + ["Die Alternativfarbe ist nicht auswertbar – der "
                                                  "Farbraum kann nicht geprüft werden."]),
                               page=page))
            continue
        try:
            de, stage, got, cmyk = spot_rating.rate(lab, out_profile)
        except Exception as e:
            out.append(Finding(INFO, CAT_COLORS, f"Spotfarbe „{name}“: nicht prüfbar", str(e),
                               page=page))
            continue
        dev_txt = ""
        if cmyk:
            dev_txt = f"Erzeugt mit CMYK {' / '.join(spot_rating.fmt(v, 0) for v in cmyk)} %\n"
        elif inks is not None:
            try:
                rows = inks(got)
            except Exception:
                rows = None
            if rows:
                dev_txt = ("Erzeugt mit den Tinten (laut Profil"
                           + (" und PMM-Linearisierung" if rows[0][2] else "") + "): "
                           + ", ".join(f"{n} {spot_rating.fmt(v, 0)}" for n, v, _l in rows
                                       if v >= 0.5) + " %\n")
        detail = ("\n".join(info) + "\n\n" if info else "") + (
            f"Sollwert ({src}): {lab3(lab)}\n"
            f"Mit {profile_name} erreichbar: {lab3(got)}\n"
            f"Abweichung: ΔE00 {spot_rating.fmt(de, 2)}\n"
            + dev_txt
            + "\n"
            f"Bewertung (wie im PMM-Analyzer): unter ΔE {spot_rating.fmt(spot_rating.DE_INSIDE)} "
            f"im Farbraum, bis ΔE {spot_rating.fmt(spot_rating.DE_REACH)} knapp außerhalb "
            "(erreichbar), darüber außerhalb. Gerechnet relativ farbmetrisch (B2A1/A2B1).\n"
            "Der Softproof zeigt die Farbe so, wie sie mit diesem Profil gedruckt würde. "
            "Acrobat zeigt ohne Ausgabevorschau den Lab-Wert der Datei, also oft leuchtender.")
        level = {spot_rating.INSIDE: OK, spot_rating.NEAR: INFO}.get(stage, WARN)
        out.append(Finding(level, CAT_COLORS, f"„{name}“ {spot_rating.label(de)}", detail,
                           page=page))
    return out
