"""Weiß/Lack mit Methode (Punkt 284, seit 1.16.6).

PrimeView rechnet die Methoden des PrintFactory Editors (White Generation) selbst aus und schreibt das Ergebnis als
überdruckende Fläche bzw. Graustufenbild in der Spotfarbe White/Varnish. In PrintFactory Layout wird der Kanal dann nur
noch der Spotfarbe zugeordnet (Methode = Spotfarbe, „%“ 100, Spread/Choke 0) – je Objekt sind so verschiedene Methoden in
einer Datei möglich.

Methoden (Definitionen nach dem PrintFactory-Artikel „White Generation“):
  shape   Form der Objekte, vollflächig (wie bisher)
  flood   volle Deckung über einen Bereich (Rechteck um die Auswahl, ganze Seite/Endformat, Schneidekontur)
  ucol    Under Color – Weiß überall, wo Farbe ist (Helligkeit ≠ 1)
  uwhite  Under White – Weiß nur, wo das Motiv weiß ist
  transp  Transparency – Deckkraft des Motivs → Weiß
  dens    Density – inverse Helligkeit → Weiß (dunkel viel, hell wenig)
  idens   Inv. Density – Helligkeit → Weiß (hell viel, dunkel wenig)

Zuordnung (Schlüssel in sel_rules bzw. Wert einer Farbregel): spec = ("M", Methode, Deckkraft %, Mindestwert %, Bereich),
Spread/Choke in mm an der Stelle des Abstands. Shape mit 100 % und 0 mm bleibt ohne spec (Schlüssel wie bis 1.16.5).
Vektorobjekte werden exakt als Flächen geschrieben (je Tonwert), Bilder und Verläufe als Graustufenbild (Auflösung
DPI, Einstellung „Auflösung Weiß/Lack-Graustufen“), beschnitten auf den sichtbaren Teil.
"""
import io
import os
import threading
import zlib

METHODS = (("shape", "Shape", "Sh"), ("flood", "Flood", "F"), ("ucol", "Under Color", "UC"),
           ("uwhite", "Under White", "UW"), ("transp", "Transparency", "T"), ("dens", "Density", "D"),
           ("idens", "Inv. Density", "iD"))
GRADED = ("transp", "dens", "idens")
AREAS = (("sel", "Rechteck um die Auswahl"), ("page", "Ganze Seite (Endformat)"), ("cut", "Schneidekontur"))
HINTS = {"shape": "Form der Objekte, vollflächig (wie bisher).",
         "flood": "Volle Deckung über den Bereich, unabhängig vom Motiv.",
         "ucol": "Unter allem Farbigen (nicht reinweiß), nur sichtbare Teile.",
         "uwhite": "Nur wo das Motiv weiß ist.",
         "transp": "Deckkraft des Motivs wird zu Weiß.",
         "dens": "Viel Weiß unter Dunklem, wenig unter Hellem.",
         "idens": "Viel Weiß unter Hellem, wenig unter Dunklem."}
DPI = [300]                 # Auflösung der Graustufenbilder (Einstellung finish_dpi)
WHITE_L = 0.995             # Helligkeit ab der eine Farbe als weiß gilt
_MEMO = {}
_RASTER = {}          # 1.16.24: gerasterte Bild-Teile je Inhalt (siehe _raster_part)
_LOCK = threading.Lock()


def set_dpi(v):
    try:
        DPI[0] = max(72, min(1200, int(v)))
    except Exception:
        DPI[0] = 300


def name_of(m):
    return next((n for k, n, _a in METHODS if k == m), m)


def abbr_of(m):
    return next((a for k, _n, a in METHODS if k == m), m)


def make_spec(method, amount=100, minv=10, area="sel"):
    """spec-Tupel oder None (Shape 100 % – wie bisher)."""
    method = method or "shape"
    amount = int(round(float(amount)))
    if method == "shape" and amount >= 100:
        return None
    return ("M", method, amount, int(round(float(minv))), area or "sel")


def is_spec(x):
    return isinstance(x, tuple) and len(x) >= 5 and x[0] == "M"


def spec_of_key(k):
    """spec aus einem sel_rules-Schlüssel (mit oder ohne Quelle) bzw. None."""
    try:
        for i in (6, 5):
            if len(k) > i and is_spec(k[i]):
                return k[i]
    except Exception:
        pass
    return None


def describe(spec, spread_mm=0.0, short=False):
    """„Under Color · 80 % · −0,10 mm“ (short: „UC 80 %“)."""
    if not is_spec(spec):
        m, amount, minv, area = "shape", 100, 10, "sel"
    else:
        _M, m, amount, minv, area = spec[:5]
    if short:
        s = abbr_of(m) if m != "shape" else ""
        if amount != 100:
            s = (s + " " if s else "") + f"{amount} %"
        return s
    parts = [name_of(m)]
    if m == "flood":
        parts.append(dict(AREAS).get(area, area))
    parts.append(f"{amount} %")
    if m in GRADED:
        parts.append(f"min. {minv} %")
    try:
        sp = float(spread_mm or 0.0)
    except Exception:
        sp = 0.0
    if abs(sp) >= 0.005:
        parts.append(f"{sp:+.2f} mm".replace(".", ",").replace("-", "−"))
    return " · ".join(parts)


# ---------------------------------------------------------------------------
def _lum(rgb):
    if rgb is None:
        return 0.0
    r, g, b = (max(0.0, min(255.0, float(v))) / 255.0 for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def value_of(method, lum, alpha=1.0):
    """Weiß-Anteil 0…1 einer Fläche mit Helligkeit lum (0 schwarz … 1 weiß) und Deckkraft alpha."""
    if method in ("shape", "flood"):
        return 1.0
    if method == "ucol":
        return 1.0 if lum < WHITE_L else 0.0
    if method == "uwhite":
        return 1.0 if lum >= WHITE_L else 0.0
    if method == "transp":
        return max(0.0, min(1.0, alpha))
    if method == "dens":
        return max(0.0, min(1.0, 1.0 - lum)) * min(1.0, alpha)
    if method == "idens":
        return max(0.0, min(1.0, lum)) * min(1.0, alpha)
    return 1.0


def tint_of(spec, v):
    """Tonwert der Spotfläche (0…1, auf 1 % gerundet) aus dem Weiß-Anteil v; unter dem Mindestwert 0."""
    m, amount, minv = spec[1], spec[2], spec[3]
    t = v * amount / 100.0
    if m in GRADED and t * 100.0 < minv - 1e-9:
        return 0.0
    return round(max(0.0, min(1.0, t)), 2)


def _buf(g, d):
    if g is None or g.is_empty or abs(d) < 1e-6:
        return g
    try:
        r = g.buffer(d, join_style="mitre", mitre_limit=4.0)
        return r if not r.is_empty else None
    except Exception:
        return g


def _union(gs):
    from shapely.ops import unary_union
    gs = [g for g in gs if g is not None and not g.is_empty]
    if not gs:
        return None
    try:
        return gs[0] if len(gs) == 1 else unary_union(gs)
    except Exception:
        return gs[0]


def page_trim(path, page):
    """Endformat (TrimBox, sonst CropBox/MediaBox) der Seite in PDF-Koordinaten."""
    import pikepdf
    with pikepdf.open(path) as pdf:
        pg = pdf.pages[page].obj
        for k in ("/TrimBox", "/CropBox", "/MediaBox"):
            b = pg.get(k)
            if b is None:
                try:
                    b = pdf.pages[page].mediabox if k == "/MediaBox" else None
                except Exception:
                    b = None
            if b is not None:
                v = [float(x) for x in b]
                return (min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3]))
    return None


def _box(b):
    from shapely.geometry import box as _sbox
    return _sbox(*b) if b else None


def flood_area(area, sel_geom, trim=None, cut_geoms=()):
    """Bereich für Flood: Rechteck um die Auswahl, Endformat oder Schneidekontur(en) an der Auswahl."""
    if sel_geom is None or sel_geom.is_empty:
        return _box(trim) if (area == "page" and trim) else None
    if area == "page" and trim:
        return _box(trim)
    if area == "cut":
        hit = [g for g in cut_geoms if g is not None and not g.is_empty and g.intersects(sel_geom.envelope)]
        u = _union(hit)
        if u is not None:
            return u
    return sel_geom.envelope


# ---------------------------------------------------------------------------
def alpha_geoms(path, page, idxs):
    """322 (seit 1.16.19): freigestellte Bilder der Auswahl – Umriss der deckenden Fläche (Transparenzmaske, hart bei
    50 %, beschnitten auf den sichtbaren Bildteil) je Objekt {Objektnummer: Fläche}. Weiß/Lack folgen damit der
    Freistellung statt dem Bildrechteck."""
    from . import objsel, bleed, corel
    import pikepdf
    try:
        po = objsel.page_objects(path, page)
    except Exception:
        return {}
    cand = []
    for i in idxs:
        b = objsel.base_index(i)
        if isinstance(b, int) and 0 <= b < len(po.objs):
            o = po.objs[b]
            if o.kind == "image" and o.xname and o.geom is not None and not o.geom.is_empty and o not in cand:
                cand.append(o)
    if not cand:
        return {}
    out = {}
    src = one = None
    try:
        src, one = objsel.prepared_page(path, page)[:2]
        res = corel._page_resources(one.pages[0].obj)
        xd = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
        for o in cand:
            x = xd.get(o.xname) if isinstance(xd, pikepdf.Dictionary) else None
            if x is None or "/SMask" not in x:
                continue
            g = bleed.alpha_geom(path, page, o, x)
            if g is not None and not g.is_empty:
                out[o.idx] = g
    except Exception:
        pass
    finally:
        for x in (one, src):
            try:
                if x is not None:
                    x.close()
            except Exception:
                pass
    return out


def alpha_groups(path, page, groups):
    """322: [(Fläche, Mitglieder)] (objsel.element_groups) – freigestellte Bilder mit dem Umriss der Freistellung."""
    ag = alpha_geoms(path, page, [m for _g, ms in groups for m in ms])
    if not ag:
        return groups
    out = []
    for g, ms in groups:
        if ms and all(isinstance(m, int) and m in ag for m in ms):
            g2 = _union([ag[m] for m in ms])
            if g2 is not None and not g2.is_empty:
                g = g2
        out.append((g, ms))
    return out


def alpha_shape(path, page, idxs, g):
    """322: vereinigte Fläche der Auswahl (objsel.shape) mit dem Umriss freigestellter Bilder statt ihres Rechtecks."""
    from . import objsel
    ag = alpha_geoms(path, page, idxs)
    if not ag:
        return g
    others = [i for i in idxs if not (isinstance(i, int) and i in ag)]
    parts = [ag[i] for i in idxs if isinstance(i, int) and i in ag]
    if others:
        parts.append(objsel.shape(path, page, others))
    u = _union([p for p in parts if p is not None])
    return u if u is not None and not u.is_empty else g


def _visible_parts(po, base, ageoms=None):
    """Sichtbare Teile der markierten Objekte (oben verdeckt unten, nur innerhalb der Auswahl – wie eine
    White-Layer-Ebene im Editor): [(Fläche, Objekt, Farbe, Deckkraft, raster)] von oben nach unten."""
    from . import objsel
    out = []
    covered = None
    for b in sorted(base, reverse=True):
        if not (0 <= b < len(po.objs)):
            continue
        o = po.objs[b]
        if not getattr(o, "visible", True) or o.geom is None or o.geom.is_empty:
            continue
        if o.kind == "both":
            parts = [(o.sgeom if o.sgeom is not None else o.geom, o.scol, getattr(o, "sa0", getattr(o, "sa", 1.0)), False),
                     (o.fgeom if o.fgeom is not None else o.geom, o.fcol, getattr(o, "fa0", getattr(o, "fa", 1.0)), False)]
        elif o.kind == "stroke":
            parts = [(o.geom, o.scol, getattr(o, "sa0", getattr(o, "sa", 1.0)), False)]
        elif o.kind in ("image", "shade"):
            gi = (ageoms or {}).get(o.idx, o.geom)          # 322: freigestelltes Bild – nur die deckende Fläche
            parts = [(gi, None, getattr(o, "fa0", getattr(o, "fa", 1.0)), True)]
        else:
            parts = [(o.geom, o.fcol, getattr(o, "fa0", getattr(o, "fa", 1.0)), False)]
        for g, col, a, ras in parts:
            if g is None or g.is_empty:
                continue
            try:
                vis = g if covered is None else g.difference(covered)
            except Exception:
                vis = g
            try:
                covered = g if covered is None else covered.union(g)
            except Exception:
                pass
            if vis is None or vis.is_empty or vis.area < 1e-4:
                continue
            if not ras and objsel.color_rgb(col) is None and col is not None:
                ras = True                      # Muster o. Ä.: wie ein Bild behandeln
            out.append((vis, o, col, float(a if a is not None else 1.0), ras))
    return out


def _obj_pdf(path, page, idx):
    """Das Objekt allein als PDF (Bytes) – Grundlage für das Rendern und für den Inhalts-Schlüssel."""
    from . import objsel, vecedit as V
    src, one, _n = objsel.prepared_page(path, page)
    try:
        pg = V.Page(one, objsel.raw_cached(path, page))
        data, _k = V.copy_objects(pg, [idx])
    finally:
        for x in (one, src):
            try:
                x.close()
            except Exception:
                pass
    return data


def _render_obj(path, page, idx, clip_pdf, dpi):
    """Ein Objekt allein rendern (RGBA, nicht vormultipliziert) im Rechteck clip_pdf (PDF-Koordinaten).
    Rückgabe (H×W×4 uint8-Array, (x0, y0, x1, y1) tatsächlich gerendert) oder None."""
    return _render_data(_obj_pdf(path, page, idx), clip_pdf, dpi)


def _render_data(data, clip_pdf, dpi):
    import numpy as np
    import pikepdf
    import pymupdf as fitz
    import math
    step = 72.0 / dpi                    # Raster fest an den PDF-Ursprung gebunden (gleiches Ergebnis nach Wiederöffnen)
    x0, y0, x1, y1 = clip_pdf
    x0, y0 = math.floor(x0 / step) * step, math.floor(y0 / step) * step
    x1, y1 = math.ceil(x1 / step) * step, math.ceil(y1 / step) * step
    mb = [round(x0, 6), round(y0, 6), round(x1, 6), round(y1, 6)]
    clip = pikepdf.open(io.BytesIO(data))
    try:
        p0 = clip.pages[0]
        p0.obj.MediaBox = pikepdf.Array(mb)
        try:                                 # 321: in PrimeView zugewiesene Deckkraft wirkt nicht auf Weiß/Lack
            egs = p0.obj.Resources.get("/ExtGState")
            for k in list(egs.keys()) if isinstance(egs, pikepdf.Dictionary) else ():
                e = egs[k]
                if isinstance(e, pikepdf.Dictionary) and "/PVOpac" in e:
                    for kk in ("/ca", "/CA"):
                        if kk in e:
                            del e[kk]
        except Exception:
            pass
        for k in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox", "/Rotate"):
            if k in p0.obj:
                del p0.obj[k]
        bio = io.BytesIO()
        clip.save(bio)
    finally:
        clip.close()
    doc = fitz.open(stream=bio.getvalue(), filetype="pdf")
    try:
        fp = doc[0]
        z = dpi / 72.0
        pix = fp.get_pixmap(matrix=fitz.Matrix(z, z), alpha=True)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()
        if pix.n != 4:
            return None
        # MuPDF liefert vormultipliziert → Farbe = Wert / Alpha
        a = arr[..., 3:4].astype(np.float32)
        rgb = arr[..., :3].astype(np.float32)
        with np.errstate(divide="ignore", invalid="ignore"):
            col = np.where(a > 0, np.clip(rgb * 255.0 / np.maximum(a, 1.0), 0, 255), 255.0)
        out = np.concatenate([col, a], axis=2).astype(np.uint8)
        # gerendertes Rechteck in PDF-Koordinaten = MediaBox der Kopie (Pixelzahl laut Pixmap)
        return out, (mb[0], mb[1], mb[0] + pix.width / z, mb[1] + pix.height / z)
    finally:
        doc.close()


def _raster_values(rgba, method, spec):
    """Weiß-Anteil je Pixel (0…255 uint8) nach Methode, Deckkraft und Mindestwert."""
    import numpy as np
    a = rgba[..., 3].astype(np.float32) / 255.0
    rgb = rgba[..., :3].astype(np.float32) / 255.0
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    if method == "ucol":
        v = np.where((a > 0.02) & (lum < WHITE_L), 1.0, 0.0)
    elif method == "uwhite":
        v = np.where((a > 0.02) & (lum >= WHITE_L), 1.0, 0.0)
    elif method == "transp":
        v = a
    elif method == "dens":
        v = (1.0 - lum) * a
    elif method == "idens":
        v = lum * a
    else:
        v = np.where(a > 0.02, 1.0, 0.0)
    t = v * (spec[2] / 100.0)
    if method in GRADED:
        t = np.where(t * 100.0 < spec[3] - 1e-9, 0.0, t)
    return np.clip(np.round(t * 255.0), 0, 255).astype(np.uint8)


def _spread_px(gray, px):
    """Spread (px > 0: erweitern) bzw. Choke (px < 0: schrumpfen) der Graustufen – quadratischer Maximum/Minimum-
    Filter der Kantenlänge 2·|px|+1 (wie die frühere Kette aus Pillow-MaxFilter, Rand wiederholt). Seit 1.16.24
    trennbar in numpy (Verdopplung der Fensterbreite, O(log n) Durchläufe je Achse) statt Pillow-Rangfilter – bei
    großen Bildern 20- bis 50-mal schneller."""
    if not px:
        return gray
    import numpy as np
    n = abs(int(px))
    op = np.maximum if px > 0 else np.minimum
    a = np.pad(gray, n, mode="edge")
    for axis in (0, 1):
        a = _run_extreme(a, 2 * n + 1, axis, op)
    return np.ascontiguousarray(a[n:n + gray.shape[0], n:n + gray.shape[1]] if a.shape != gray.shape else a)


def _run_extreme(a, w, axis, op):
    """Gleitendes Maximum/Minimum der Fensterbreite w entlang axis; Ergebnis an der Fenstermitte (Länge bleibt,
    Werte nur dort gültig, wo das ganze Fenster im Array liegt – der Aufrufer polstert vorher um w // 2)."""
    import numpy as np
    if w <= 1:
        return a
    b = a
    cov = 1                                 # b[i] = Extrem über a[i .. i+cov-1]
    while cov < w:
        step = min(cov, w - cov)
        sh = np.take(b, np.arange(step, b.shape[axis]), axis=axis)
        pad_shape = list(b.shape)
        pad_shape[axis] = step
        tail = np.take(b, np.arange(b.shape[axis] - step, b.shape[axis]), axis=axis)
        b = op(b, np.concatenate([sh, tail], axis=axis))
        cov += step
    r = w // 2                              # Fenster [i, i+w-1] → Mitte i+r
    head = np.take(b, np.zeros(r, dtype=np.intp), axis=axis)
    return np.concatenate([head, np.take(b, np.arange(0, b.shape[axis] - r), axis=axis)], axis=axis)


def build(path, page, idxs, spec, spread_mm=0.0, cut_geoms=()):
    """Ergebnis einer Zuordnung mit Methode: {"vec": [(Tonwert, [Flächen])], "img": [(Graustufen bytes, w, h,
    Matrix, Beschnitt-Fläche)], "G": vereinigte Fläche}."""
    from . import objsel
    try:
        st = os.stat(path)
        mk = (os.path.abspath(path), st.st_mtime, st.st_size, page, frozenset(idxs), spec, round(float(spread_mm or 0), 3),
              tuple(g.wkb for g in cut_geoms if g is not None) if spec[1] == "flood" and spec[4] == "cut" else (), DPI[0])
    except Exception:
        mk = None
    if mk is not None:
        with _LOCK:
            hit = _MEMO.get(mk)
        if hit is not None:
            return hit
    res = _build(path, page, idxs, spec, spread_mm, cut_geoms, objsel)
    if mk is not None:
        with _LOCK:
            if len(_MEMO) > 60:
                _MEMO.clear()
            _MEMO[mk] = res
    return res


def build_geom(g, spec, spread_mm=0.0):
    """308 (1.16.13): Ergebnis für eine freie Form (Weiß/Lack mit „vorhandene Farbe ersetzen“) – nur Methode Shape:
    Fläche g mit Spread/Choke, Tonwert = Deckkraft."""
    d = float(spread_mm or 0.0) * 72.0 / 25.4
    t = tint_of(spec, 1.0)
    gg = _buf(g, d) if g is not None else None
    vec = [(t, [gg])] if gg is not None and not gg.is_empty and t > 0 else []
    return {"vec": vec, "img": [], "G": gg}


def _build(path, page, idxs, spec, spread_mm, cut_geoms, objsel):
    m = spec[1]
    d = float(spread_mm or 0.0) * 72.0 / 25.4
    vec, img = {}, []
    base = {objsel.base_index(i) for i in idxs}
    if m == "shape":
        t = tint_of(spec, 1.0)
        groups = alpha_groups(path, page, objsel.element_groups(path, page, idxs))     # 322: Freistellung
        if d:
            pieces = [_buf(p, d) for p, _m in groups]
            pieces = [p for p in pieces if p is not None and not p.is_empty]
        else:                               # 287: ohne Spread/Choke die Kurven der Vorlage
            from . import recolor
            pieces = recolor.element_curve_ops(path, page, groups)
        if t > 0:
            vec[t] = pieces
    elif m == "flood":
        sel_g = _union([objsel.shape(path, page, [i]) for i in idxs])
        trim = None
        if spec[4] == "page":
            try:
                trim = page_trim(path, page)
            except Exception:
                trim = None
        g = _buf(flood_area(spec[4], sel_g, trim, cut_geoms), d)
        t = tint_of(spec, 1.0)
        if g is not None and t > 0:
            vec[t] = [g]
    else:
        po = objsel.page_objects(path, page)
        parts = _visible_parts(po, base, alpha_geoms(path, page, base))      # 322
        for vis, o, col, a, ras in parts:
            if not ras:
                t = tint_of(spec, value_of(m, _lum(objsel.color_rgb(col)), a))
                if t > 0:
                    fillpart = o.kind == "fill" or (o.kind == "both" and col is o.fcol)
                    vec.setdefault(t, []).append((vis, [o.idx] if fillpart else []))
                continue
            r = _raster_part(path, page, o, vis, spec, d)
            if r is not None:
                img.append(r)
        if d:
            vec = {t: [g for g in (_buf(_union([x[0] for x in gs]), d),) if g is not None] for t, gs in vec.items()}
        else:                               # 287: unverdeckte Objekte mit den Kurven der Vorlage
            from . import recolor
            vec = {t: recolor.element_curve_ops(path, page, gs) for t, gs in vec.items()}
    vec = {t: gs for t, gs in vec.items() if gs}
    allg = [g[0] if isinstance(g, tuple) else g for gs in vec.values() for g in gs] + [r[4] for r in img]
    return {"vec": sorted(vec.items()), "img": img, "G": _union(allg)}


def _raster_part(path, page, o, vis, spec, d):
    """Graustufenbild für ein Bild/einen Verlauf (sichtbarer Teil vis, Spread/Choke d in pt)."""
    import numpy as np
    dpi = DPI[0]
    reg = _buf(vis, max(d, 0.0)) if d > 0 else vis
    if reg is None or reg.is_empty:
        return None
    pad = max(d, 0.0) + 2.0
    b = reg.bounds
    clip = (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)
    try:
        objdata = _obj_pdf(path, page, o.idx)
    except Exception:
        objdata = None
    if objdata is None:
        return None
    # 1.16.24: Ergebnis nach Inhalt merken – nach dem Verschieben eines anderen Objekts entsteht eine neue
    # Seitenfassung, das Bild und sein sichtbarer Teil bleiben aber gleich (vorher jedes Mal neu gerastert)
    import hashlib
    cut = objdata.rfind(b"trailer")         # /ID im Trailer ist bei jedem Speichern neu
    ck = (hashlib.md5(objdata[:cut] if cut > 0 else objdata).hexdigest(), tuple(round(v, 4) for v in clip), spec, round(d, 4), dpi,
          hashlib.md5(vis.wkb).hexdigest())
    with _LOCK:
        hit = _RASTER.get(ck)
    if hit is not None:
        return hit if hit != () else None
    try:
        r = _render_data(objdata, clip, dpi)
    except Exception:
        r = None
    res = None
    if r is not None:
        rgba, (x0, y0, x1, y1) = r
        gray = _raster_values(rgba, spec[1], spec)
        if d:
            gray = _spread_px(gray, int(round(d * dpi / 72.0)))
        clipg = _buf(vis, d) if d else vis
        if clipg is not None and not clipg.is_empty and np.any(gray):
            h, w = gray.shape
            data = zlib.compress(gray.tobytes(), 6)
            res = (data, w, h, (x1 - x0, 0.0, 0.0, y1 - y0, x0, y0), clipg)
    with _LOCK:
        if len(_RASTER) > 24:
            _RASTER.clear()
        _RASTER[ck] = res if res is not None else ()
    return res


# ---------------------------------------------------------------------------
def color_rule_result(spec, spread_mm, pieces, lum, trim=None, cut_geoms=()):
    """Farbregel mit Methode (Weiß/Lack aus „Farben ersetzen“): pieces = [(Fläche je Element, Deckkraft)] der Objekte
    einer Farbe mit Helligkeit lum → {"vec": [(Tonwert, [Flächen])], "img": [], "G": …}."""
    m = spec[1]
    d = float(spread_mm or 0.0) * 72.0 / 25.4
    vec = {}
    if m == "flood":
        sel_g = _union([p[0] for p in pieces])
        g = _buf(flood_area(spec[4], sel_g, trim, cut_geoms), d)
        t = tint_of(spec, 1.0)
        if g is not None and t > 0:
            vec[t] = [g]
    else:
        for p in pieces:
            g, a = p[0], p[1]
            ops = p[2] if len(p) > 2 else None
            t = tint_of(spec, value_of(m, lum, a))
            if t > 0:
                g2 = _buf(g, d)
                if g2 is not None and not g2.is_empty:
                    vec.setdefault(t, []).append((g2, ops) if (ops and not d) else g2)    # 287
    allg = [g[0] if isinstance(g, tuple) else g for gs in vec.values() for g in gs]
    return {"vec": sorted(vec.items()), "img": [], "G": _union(allg)}
