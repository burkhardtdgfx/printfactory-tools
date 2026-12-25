"""Seiten auf den Inhalt zuschneiden, skalieren und mit Rand versehen („Zuschneiden und skalieren …“).

Reihenfolge je Seite: Inhalt bestimmen → skalieren → Rand anfügen. Der Rand gehört zum Endformat
(MediaBox = CropBox = TrimBox = BleedBox = Inhalt × Maßstab + Rand) und wird nicht mitskaliert.
Inhalt = sichtbare Objekte (wie beim Werkzeug „Objekte auswählen“: Beschneidungen berücksichtigt,
Deckkraft 0 ausgenommen), begrenzt auf die sichtbare Seite; wahlweise ohne Hintergrund in Seitengröße.
Schneidekonturen mit Abstand aus der Objektauswahl zählen mit – ihr Abstand bleibt beim Skalieren in mm
gleich, der Rand wird ab der Schneidekontur gemessen.

Größe „Endformat“: Seite B × H mm (Vorgabe Ausgangsformat = bisherige Seitengröße), Rand = Mindestrand.
„Einpassen“: Motiv proportional so groß wie möglich, der übrige Platz geht nach der Ausrichtung (9 Punkte) in den Rand.
„Füllen – Rand wird schmaler“: Motiv so groß wie beim Füllen, nichts wird abgeschnitten – der Überstand geht vom Rand
auf der Gegenseite der Ausrichtung ab (reicht der Rand nicht, ragt der Rest über die Seite hinaus und wird abgeschnitten).
„Füllen – Motiv wird beschnitten“: Motiv füllt Endformat minus Rand ganz aus, der Überstand wird nach der Ausrichtung
abgeschnitten (Clip).

Option „Weißen Rand hinzufügen“: der Inhalt wird am Motiv-Rechteck (bzw. am Rechteck um die Schneidekonturen)
abgeschnitten, der Rand bleibt papierweiß (keine Randfläche in der Hintergrundfarbe).

Technik: der Seiteninhalt wird echt umgerechnet (q s 0 0 s tx ty cm … Q), die Boxen neu gesetzt,
Anmerkungs-Rechtecke mit umgerechnet; Linienbreiten werden mitskaliert. Nicht über /UserUnit (wird von
vielen Programmen ignoriert). Das Ergebnis ist eine neue Quelle; der Inhalt der Objekte bleibt unverändert,
die Objektnummern der Auswahl bleiben gültig.
"""
import copy
import os
import math

import pikepdf

from . import objsel, outline

MM = 72.0 / 25.4
BG_SHARE = 0.98          # Objekt deckt ≥ 98 % von Breite und Höhe der Seite → Hintergrund


class FitParams:
    def __init__(self, crop=True, ignore_bg=True, mode="none", value=100.0, margins=(0, 0, 0, 0), white=False,
                 rect=None, fmt=None, fill=False, align=(0.5, 0.5), bleed=None, bleed_mode="edges",
                 edge=False):
        self.crop = crop                    # auf Inhalt zuschneiden
        self.white = white                  # weißer Rand: Inhalt am Motiv-Rechteck abschneiden, keine Randfläche
        self.rect = tuple(rect) if rect else None   # Beschneiden: fester Rahmen (PDF-Koordinaten der Seite)
        self.ignore_bg = ignore_bg          # Hintergrund in Seitengröße ignorieren
        self.mode = mode                    # none | percent | width | height
        self.value = float(value)           # Prozent bzw. mm (Breite/Höhe des Motivs)
        self.margins = tuple(float(v) for v in margins)   # oben, unten, links, rechts (mm, wie angezeigt)
        self.fmt = tuple(float(v) for v in fmt) if fmt else None   # Endformat B × H mm (None = Ausgangsformat)
        # Endformat: "" Einpassen | "shrink" Füllen, Rand wird schmaler | "crop" Füllen, Motiv wird beschnitten
        self.fill = "crop" if fill is True or fill == "crop" else ("shrink" if fill == "shrink" else "")
        self.align = (float(align[0]), float(align[1]))   # Ausrichtung im Endformat: 0 links/oben … 1 rechts/unten
        # Überfüllung (mm) für Schneidekonturen der Seiten; None = unverändert lassen. Zählt nicht zur Größe: die
        # Schnittlinie bleibt Endformat (TrimBox), Media-/BleedBox wachsen, wo die Überfüllung über den Rand ragt.
        self.bleed = None if bleed is None else max(0.0, float(bleed))
        self.bleed_mode = "mirror" if bleed_mode == "mirror" else "edges"   # Überfüllung für Bilder: Kantenpixel / spiegeln
        # 258: Seiten ohne Schneidekontur bekommen die Überfüllung an den Seitenrändern (Endformat-Kante)
        self.edge = bool(edge)

    def key(self):
        return (self.crop, self.ignore_bg, self.mode, self.value, self.margins, self.white, self.rect, self.fmt,
                self.fill, self.align, self.bleed, self.bleed_mode, self.edge)


# Ausrichtung im Endformat (wie der Bezugspunkt beim Beschneiden): Name, x (0 links … 1 rechts), y (0 oben … 1 unten)
ALIGN = (("oben links", 0, 0), ("oben Mitte", .5, 0), ("oben rechts", 1, 0),
         ("Mitte links", 0, .5), ("Mitte", .5, .5), ("Mitte rechts", 1, .5),
         ("unten links", 0, 1), ("unten Mitte", .5, 1), ("unten rechts", 1, 1))


def _rect_union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _rect_isect(a, b):
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return r if r[2] > r[0] and r[3] > r[1] else None


def _text_boxes(path, index):
    """Rechtecke von Text, der nicht in Kurven umgewandelt werden konnte (PDF-Koordinaten)."""
    out = []
    try:
        import pymupdf
        doc = pymupdf.open(path)
        try:
            page = doc[index]
            inv = ~page.transformation_matrix
            for w in page.get_text("words"):
                r = pymupdf.Rect(w[:4]) * inv
                out.append((r.x0, r.y0, r.x1, r.y1))
        finally:
            doc.close()
    except Exception:
        pass
    return out


def content_box(path, index, ignore_bg=True, absorb=None):
    """(Inhalt-Rechteck oder None, sichtbare Seite, PageObjects) in PDF-Koordinaten. absorb: Fläche der
    Schneidekonturen – Objekte, die hineinreichen, gehören zur Kontur und zählen hier nicht (seit 1.8.38)."""
    po = objsel.page_objects(path, index)
    page = outline.display_box(po.info, None)
    pw, ph = page[2] - page[0], page[3] - page[1]
    box = None
    text_missing = False
    for o in po.objs:
        if not o.visible:
            continue
        if o.geom is None:
            text_missing = text_missing or o.kind == "text"
            continue
        if absorb is not None and _absorbed(o.geom, absorb):
            continue
        b = o.core if o.core is not None else o.geom.bounds   # Schneidekontur: Linienmitte
        if ignore_bg and (b[2] - b[0]) >= BG_SHARE * pw and (b[3] - b[1]) >= BG_SHARE * ph:
            continue
        b = _rect_isect(b, page)
        if b is not None:
            box = _rect_union(box, b)
    if text_missing:
        from shapely.geometry import box as sbox
        for b in _text_boxes(path, index):
            if absorb is not None and _absorbed(sbox(*b), absorb):
                continue
            b = _rect_isect(b, page)
            if b is not None:
                box = _rect_union(box, b)
    return box, page, po


# ---- Schneidekonturen als Bezug für Zuschneiden und Zerlegen (seit 1.8.38, Punkt 86) -------------------------------
def cut_contours(doc, ref):
    """Alle Schneidekonturen einer Seite: [(Grundfläche in PDF-Koordinaten der Quelle, Abstand mm, Löcher, rund)] –
    Zuweisungen der Objektauswahl (Abstand auch negativ), Form-Konturen, Konturen aus Farbregeln, Linien der Datei."""
    from . import cutshape, recolor
    from shapely.geometry import box as sbox
    si, pi = ref.src, ref.index
    src = doc.sources[si]
    out = []
    for k, v in doc.sel_rules.items():
        if k[0] != si or k[1] != pi or k[2] != "c" or not v:
            continue
        try:
            g = cutshape.geom(doc.sel_shape[k]) if k in doc.sel_shape else objsel.shape(src.path, pi, v)
        except Exception:
            g = None
        if g is None or g.is_empty:
            continue
        out.append((g, float(k[5] or 0.0), bool(k[6]) if len(k) > 6 else False, bool(k[7]) if len(k) > 7 else True))
    try:
        for _dk, _t, g in doc.color_cuts(si, pi):
            if g is not None and not g.is_empty:
                out.append((g, 0.0, True, True))
    except Exception:
        pass
    try:
        po = objsel.page_objects(src.path, pi)
        convk = doc.conv_keys(si)
    except Exception:
        return out
    for o in po.objs:
        if not (o.visible and o.geom is not None and objsel.is_cut_obj(o)):
            continue
        if convk and any(recolor.scol_matches(o.scol, k) for k in convk):
            continue
        g = objsel.cut_region(o)
        if g is None:
            b = o.core if o.core is not None else o.geom.bounds
            if b[2] - b[0] <= 0.01 or b[3] - b[1] <= 0.01:
                continue
            g = sbox(*b)
        out.append((g, 0.0, True, True))
    return out


def contour_area(c, sc=1.0):
    """Fläche einer Schneidekontur (cut_contours) im Maßstab sc – der Abstand bleibt in mm."""
    from shapely import affinity
    from . import recolor
    g, off, holes, rnd = c
    if sc != 1.0:
        g = affinity.scale(g, sc, sc, origin=(0, 0))
    if abs(off) < 0.05:
        return g
    try:
        r = recolor.sel_cut_shape(g, off, holes, rnd)
    except Exception:
        r = g.buffer(off * MM)
    return r if r is not None and not r.is_empty else None


def _absorbed(g, area):
    """Reicht das Objekt in die Fläche einer Schneidekontur hinein (gehört zur Kontur)?"""
    if g is None or area is None:
        return False
    try:
        inner = area.buffer(-0.05)
        return g.intersects(inner if not inner.is_empty else area)
    except Exception:
        return False


def _filled(g):
    """Fläche ohne Löcher (Objekte in einem Loch der Kontur gehören auch zu ihr)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    if g is None:
        return None
    ps = [Polygon(p.exterior) for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]
    return unary_union(ps) if ps else g


def _cut_union(cuts):
    from shapely.ops import unary_union
    gs = [a for a in (contour_area(c) for c in cuts) if a is not None and not a.is_empty]
    if not gs:
        return None
    try:
        return _filled(unary_union(gs))
    except Exception:
        return gs[0]


def background(po, page):
    """Oberstes sichtbares Hintergrundobjekt in Seitengröße (wird beim Zuschneiden ignoriert) oder None."""
    pw, ph = page[2] - page[0], page[3] - page[1]
    bg = None
    for o in po.objs:
        if o.visible and o.geom is not None:
            b = o.geom.bounds
            if (b[2] - b[0]) >= BG_SHARE * pw and (b[3] - b[1]) >= BG_SHARE * ph:
                bg = o
    return bg


def _fill_color(color):
    """Farbschlüssel aus objsel → (Art, Werte) für die Randfläche oder None (Muster, unbekannt)."""
    if not color or len(color) != 2:
        return None
    fam, vals = color
    vals = tuple(float(v) for v in vals)
    if fam == "gray" and len(vals) == 1 or fam == "rgb" and len(vals) == 3 or fam == "cmyk" and len(vals) == 4:
        return (fam, vals)
    if isinstance(fam, tuple) and fam and fam[0] in ("ICC", "Sep", "DevN") and vals:
        return (fam, vals)
    return None


def total_rotation(src, index, rot):
    try:
        prot = int(src.boxes[index].prot)
    except Exception:
        prot = 0
    return (prot + rot) % 360


def _pdf_margins(margins_mm, r):
    """Ränder wie angezeigt (oben, unten, links, rechts) → PDF-Seiten (x0, y0, x1, y1) bei Drehung r."""
    t, b, l, rr = (v * MM for v in margins_mm)
    if r == 90:          # Anzeige um 90° im Uhrzeigersinn gedreht: PDF-links ist oben
        return (t, l, b, rr)
    if r == 180:
        return (rr, t, l, b)
    if r == 270:
        return (b, rr, t, l)
    return (l, b, rr, t)


def _shown_sub(box, r, fx0, fx1, fy0, fy1):
    """Teilrechteck einer PDF-Box aus Anteilen wie angezeigt (x links→rechts, y oben→unten) bei Drehung r."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if r == 90:        # angezeigt links→rechts = PDF y aufsteigend, oben→unten = PDF x aufsteigend
        return (x0 + fy0 * w, y0 + fx0 * h, x0 + fy1 * w, y0 + fx1 * h)
    if r == 180:       # links→rechts = x absteigend, oben→unten = y aufsteigend
        return (x1 - fx1 * w, y0 + fy0 * h, x1 - fx0 * w, y0 + fy1 * h)
    if r == 270:       # links→rechts = y absteigend, oben→unten = x absteigend
        return (x1 - fy1 * w, y1 - fx1 * h, x1 - fy0 * w, y1 - fx0 * h)
    return (x0 + fx0 * w, y1 - fy1 * h, x0 + fx1 * w, y1 - fy0 * h)


def plan(doc, ref, params):
    """Berechnung für eine Seite: dict mit scale, rect (Ausschnitt im Ziel-Maßstab, PDF-Koordinaten × s),
    size_mm (Breite, Höhe wie angezeigt), notes. Wirft ValueError, wenn kein Inhalt gefunden wird."""
    src = doc.sources[ref.src]
    # Bezug ist die Schneidekontur (seit 1.8.38): Objekte, die in eine Kontur reichen, gehören zu ihr; die Kontur
    # zählt mit ihrer Linienmitte, auch über die Seite hinaus; was über sie hinausragt, ist Überfüllung/Beschnitt
    cuts = cut_contours(doc, ref) if not params.rect else []
    absorb = _cut_union(cuts) if cuts and params.crop else None
    base, page, po = content_box(src.path, ref.index, params.ignore_bg, absorb=absorb)
    if params.rect:
        base = params.rect
    elif not params.crop:
        base = page
    from shapely import affinity

    def motif_rect(sc, cs=None):
        rc = (base[0] * sc, base[1] * sc, base[2] * sc, base[3] * sc) if base else None
        for c in (cuts if cs is None else cs):
            a = contour_area(c, sc)
            if a is not None and not a.is_empty:
                rc = _rect_union(rc, a.bounds)
        return rc
    box = motif_rect(1.0)
    if box is None:
        raise ValueError("Auf der Seite wurde kein sichtbarer Inhalt gefunden.")
    w, h = box[2] - box[0], box[3] - box[1]
    r = total_rotation(src, ref.index, ref.rot)
    shown_w, shown_h = (h, w) if r in (90, 270) else (w, h)
    motif_mm = (shown_w / MM, shown_h / MM)
    pw, ph = page[2] - page[0], page[3] - page[1]
    page_mm = ((ph, pw) if r in (90, 270) else (pw, ph))
    page_mm = (page_mm[0] / MM, page_mm[1] / MM)
    margins = tuple(params.margins)
    fmt = params.fmt or page_mm
    fit_mode = params.mode == "format"
    fill_mode = fit_mode and params.fill == "crop"
    shrink_mode = fit_mode and params.fill == "shrink"
    notes = []
    if fit_mode:
        mt, mb, ml, mr = (v * MM for v in margins)
        aw, ah = fmt[0] * MM - ml - mr, fmt[1] * MM - mt - mb
        if aw <= 0 or ah <= 0:
            raise ValueError("Der Rand ist größer als das Endformat.")
        if shown_w <= 0 or shown_h <= 0:
            raise ValueError("Auf der Seite wurde kein sichtbarer Inhalt gefunden.")
        ax, ay = params.align
    if fill_mode:
        s = max(aw / shown_w, ah / shown_h)
        kw, kh = min(1.0, aw / s / shown_w), min(1.0, ah / s / shown_h)    # sichtbare Anteile des Motivs
        fx0, fy0 = (1 - kw) * ax, (1 - kh) * ay
        box = _shown_sub(box, r, fx0, fx0 + kw, fy0, fy0 + kh)
        base, cuts = box, []
        cut_w, cut_h = shown_w * (1 - kw) / MM, shown_h * (1 - kh) / MM
        if cut_w > 0.05 or cut_h > 0.05:
            what = f"{cut_w:.1f} mm in der Breite" if cut_w > 0.05 else f"{cut_h:.1f} mm in der Höhe"
            notes.append(f"Füllen: vom Motiv fallen {what} weg (Originalmaß)")
    if params.mode == "format":
        if shrink_mode:
            s = max(aw / shown_w, ah / shown_h)
        elif not fill_mode:
            s = min(aw / shown_w, ah / shown_h)
    elif params.mode == "percent":
        s = params.value / 100.0
    elif params.mode == "width":
        s = params.value * MM / shown_w if shown_w > 0 else 1.0
    elif params.mode == "height":
        s = params.value * MM / shown_h if shown_h > 0 else 1.0
    else:
        s = 1.0
    if not (s > 0 and math.isfinite(s)):
        raise ValueError("Ungültiger Maßstab.")
    # Schneidekonturen: Abstand in mm bleibt beim Skalieren, Rand ab der Kontur (motif_rect oben)
    def shown(rc):
        a, b = rc[2] - rc[0], rc[3] - rc[1]
        return (b, a) if r in (90, 270) else (a, b)

    rect = motif_rect(s)
    if params.mode in ("width", "height") and cuts:   # Breite/Höhe gilt ab der Schneidekontur (Abstand bleibt in mm)
        ax_i = 0 if params.mode == "width" else 1
        base_len = (shown_w, shown_h)[ax_i]
        for _ in range(6):
            cur = shown(rect)[ax_i]
            d = cur - base_len * s
            s2 = (params.value * MM - d) / base_len if base_len > 0 else s
            if not (s2 > 0) or abs(s2 - s) < 1e-9:
                break
            s, rect = s2, motif_rect(s2)
    if fit_mode and not fill_mode:
        pick = max if shrink_mode else min
        for _ in range(4):                # Konturabstand wächst nicht mit: Maßstab nachführen
            mw, mh = shown(rect)
            dw, dh = mw - shown_w * s, mh - shown_h * s
            s2 = pick((aw - dw) / shown_w, (ah - dh) / shown_h)
            if not (s2 > 0) or abs(s2 - s) < 1e-9:
                break
            s, rect = s2, motif_rect(s2)
        mw, mh = shown(rect)
        ex, ey = aw - mw, ah - mh         # Einpassen ≥ 0 (Rest in den Rand), Rand schmaler ≤ 0 (Überstand)
        if not shrink_mode:
            ex, ey = max(0.0, ex), max(0.0, ey)
        else:
            ex, ey = (0.0 if abs(ex) < 1e-6 else ex), (0.0 if abs(ey) < 1e-6 else ey)
        mt, mb, ml, mr = mt + ey * ay, mb + ey * (1 - ay), ml + ex * ax, mr + ex * (1 - ax)
        ent = tuple(float(v) for v in params.margins)  # negativ eingegebene Seiten: Überstand bleibt Beschnitt (138)
        over = [(n, -v / MM) for (n, v), e in zip((("oben", mt), ("unten", mb), ("links", ml), ("rechts", mr)), ent)
                if v < -0.01 * MM and e >= 0]
        if over:
            notes.append("Rand reicht nicht: das Motiv wird " +
                         ", ".join(f"{n} um {v:.1f} mm" for n, v in over) + " abgeschnitten")
        margins = (mt / MM, mb / MM, ml / MM, mr / MM)
    if not (s > 0 and math.isfinite(s)):
        raise ValueError("Ungültiger Maßstab.")
    motif = rect                          # Motiv-Rechteck (mit Schneidekonturen) im Ziel-Maßstab
    m = _pdf_margins(margins, r)
    final = (rect[0] - m[0], rect[1] - m[1], rect[2] + m[2], rect[3] + m[3])
    fw, fh = final[2] - final[0], final[3] - final[1]
    if r in (90, 270):
        fw, fh = fh, fw
    if s > 1.0001 and any(o.kind == "image" and o.geom is not None for o in po.objs):
        notes.append(f"Bilder werden auf {s * 100:.0f} % vergrößert (geringere Auflösung)")
    # Ignorierter Hintergrund reicht nicht bis an den neuen Rand → Randfläche in seiner Farbe darunterlegen,
    # sonst entstehen weiße Streifen (Rand über die alte Seite hinaus oder Hintergrund kleiner als die Seite)
    fill = None
    bg = background(po, page) if (params.crop or params.rect or fill_mode) and params.ignore_bg and not params.white else None
    if bg is not None:
        b = bg.geom.bounds
        tol = 0.01
        covered = (b[0] * s <= final[0] + tol and b[1] * s <= final[1] + tol and
                   b[2] * s >= final[2] - tol and b[3] * s >= final[3] - tol)
        if not covered:
            fill = _fill_color(bg.color) if bg.kind in ("fill", "both") else None
            if fill is None:
                notes.append("Hintergrund (Bild/Verlauf) reicht nicht bis an den neuen Rand – dort bleibt es weiß")
    clip = motif if (params.white or params.rect or fill_mode) else None
    # Überfüllung: gilt für Schneidekonturen der Seite – Clip um die Überfüllung größer (Motiv, das schon über die
    # Schnittlinie reicht, bleibt dort stehen), Media-/BleedBox wachsen, wo sie über den Rand ragt
    bleed = _bleed_of(doc, ref, params, po)
    bl = bleed * MM
    if bl and clip is not None:
        clip = (clip[0] - bl, clip[1] - bl, clip[2] + bl, clip[3] + bl)
    delete = []
    if params.rect:                       # Beschneiden: Objekte ganz außerhalb des Rahmens werden gelöscht
        from shapely.geometry import box as sbox
        rr = params.rect
        rp = sbox(rr[0] - bl / s, rr[1] - bl / s, rr[2] + bl / s, rr[3] + bl / s) if bl else sbox(*rr)
        delete = [o.idx for o in po.objs if o.geom is not None and not o.geom.intersects(rp)]
        if delete:
            notes.append(f"{len(delete)} Objekt(e) außerhalb des Rahmens werden entfernt")
    outer = (min(final[0], motif[0] - bl), min(final[1], motif[1] - bl),
             max(final[2], motif[2] + bl), max(final[3], motif[3] + bl)) if bl else final
    # Negativer Rand (Punkt 138, seit 1.9.12): das Endformat (TrimBox) liegt innerhalb des Motivs, der Überstand bleibt als
    # Beschnitt stehen – Media-/Crop-/BleedBox reichen auf diesen Seiten bis an die Motivkante
    neg = _pdf_margins(tuple(min(0.0, float(v)) for v in params.margins), r)
    if any(v < -1e-6 for v in neg):
        o = list(outer)
        if neg[0] < 0:
            o[0] = min(o[0], motif[0])
        if neg[1] < 0:
            o[1] = min(o[1], motif[1])
        if neg[2] < 0:
            o[2] = max(o[2], motif[2])
        if neg[3] < 0:
            o[3] = max(o[3], motif[3])
        outer = tuple(o)
        ow = (outer[2] - outer[0] - (final[2] - final[0])) / MM
        oh = (outer[3] - outer[1] - (final[3] - final[1])) / MM
        if r in (90, 270):
            ow, oh = oh, ow
        if ow > 0.05 or oh > 0.05:
            notes.append(f"Negativer Rand: Überstand bleibt als Beschnitt (Seite {fw / MM + ow:.1f} × "
                         f"{fh / MM + oh:.1f} mm, Endformat bleibt)".replace(".", ","))
    entered = tuple(float(v) for v in params.margins)
    shown_m = tuple(v if e < 0 else max(0.0, v) for v, e in zip(margins, entered))
    return {"scale": s, "final": final, "size_mm": (fw / MM, fh / MM), "notes": notes, "fill": fill, "clip": clip,
            "bg_bounds": bg.geom.bounds if fill is not None else None, "delete": delete,
            "motif_mm": motif_mm, "page_mm": page_mm, "margins_mm": shown_m,
            "bleed": bleed, "outer": outer}


def has_cut(doc, ref, po=None):
    """Hat die Seite eine Schneidekontur (in der Datei, aus der Objektauswahl oder aus einer Farbregel)?"""
    from . import corel
    for (si, pi, u, *_r), v in doc.sel_rules.items():
        if si == ref.src and pi == ref.index and u == "c" and v:
            return True
    skip = doc.rule_skip.get((ref.src, ref.index), frozenset())
    if any(use == "c" and (k, use) not in skip for (k, use) in doc.rules):
        return True
    po = objsel.page_objects(doc.sources[ref.src].path, ref.index, raw=True)   # auch umgewandelte Datei-Konturen
    return any(o.visible and o.scol is not None and corel.is_cut_space(o.scol[0]) for o in po.objs)


def _bleed_of(doc, ref, params, po):
    """Überfüllung (mm) der Seite nach dem Umbau: aus den Parametern, sonst die bisherige der Seite; 0 ohne
    Schneidekontur."""
    from . import recolor
    if getattr(params, "bleed", None) is not None:
        b = params.bleed
        if b and b > 0 and getattr(params, "edge", False):
            return float(b)                 # 258: mit Kontur an der Kontur, sonst an den Seitenrändern
    else:                       # größte Überfüllung der Seite (Vorgabe der Seite bzw. eigene Werte der Konturen)
        b = float(doc.page_bleed.get((ref.src, ref.index), 0.0) or 0.0)
        for k, v in doc.sel_rules.items():
            ob = recolor.cut_bleed_of(k)
            if v and k[0] == ref.src and k[1] == ref.index and k[2] == "c" and not k[5] and ob:
                b = max(b, float(ob[0] or 0.0))
    if not b or b <= 0:
        return 0.0
    if getattr(params, "bleed", None) is None and getattr(doc, "page_edge", {}).get((ref.src, ref.index)):
        return float(b)
    return float(b) if has_cut(doc, ref, po) else 0.0


def _find_cs(res, fam, depth=0, seen=None):
    """Farbraum passend zum Schlüssel (ICC mit N, Separation-Name, DeviceN-Namen) in den Ressourcen suchen."""
    if seen is None:
        seen = set()
    if not isinstance(res, pikepdf.Dictionary) or depth > 6:
        return None
    csd = res.get("/ColorSpace")
    if isinstance(csd, pikepdf.Dictionary):
        for _k, cs in csd.items():
            try:
                if not isinstance(cs, pikepdf.Array) or len(cs) < 2:
                    continue
                kind = str(cs[0])
                if fam[0] == "ICC" and kind == "/ICCBased" and int(cs[1].get("/N", 0)) == fam[1]:
                    return cs
                if fam[0] == "Sep" and kind == "/Separation" and str(cs[1]) == fam[1]:
                    return cs
                if fam[0] == "DevN" and kind == "/DeviceN" and tuple(str(n) for n in cs[1]) == tuple(fam[1]):
                    return cs
            except Exception:
                continue
    xo = res.get("/XObject")
    if isinstance(xo, pikepdf.Dictionary):
        for _k, x in xo.items():
            try:
                if x.is_indirect:
                    if x.objgen in seen:
                        continue
                    seen.add(x.objgen)
                if isinstance(x, pikepdf.Stream) and x.get("/Subtype") == "/Form":
                    hit = _find_cs(x.get("/Resources"), fam, depth + 1, seen)
                    if hit is not None:
                        return hit
            except Exception:
                continue
    return None


def _fill_ops(page_obj, fill, w, h, x0=0.0, y0=0.0):
    """Inhalt für die Randfläche (neue Seitenkoordinaten) oder None."""
    fam, vals = fill
    v = " ".join(f"{x:.4f}".rstrip("0").rstrip(".") or "0" for x in vals)
    if fam == "gray":
        col = f"{v} g"
    elif fam == "rgb":
        col = f"{v} rg"
    elif fam == "cmyk":
        col = f"{v} k"
    else:
        res = page_obj.get("/Resources")
        cs = _find_cs(res, fam)
        if cs is None or not isinstance(res, pikepdf.Dictionary):
            return None
        if "/ColorSpace" not in res or not isinstance(res.get("/ColorSpace"), pikepdf.Dictionary):
            res["/ColorSpace"] = pikepdf.Dictionary()
        res.ColorSpace["/PVfitbg"] = cs
        col = f"/PVfitbg cs {v} scn"
    return f"q {col} {x0:.4f} {y0:.4f} {w:.4f} {h:.4f} re f Q\n".encode("ascii")


def _mat(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _hide_background(page_obj, bounds, fill, tol=1.0):
    """Einfarbige Hintergrund-Rechtecke am Anfang des Seiteninhalts ausblenden (Malbefehl → n), damit ihre Kante nicht
    über der neuen Randfläche liegt (heller Saum am Bildschirm, doppelter Hintergrund bei der Übergabe).
    Nur Rechtecke (beliebiger Farbe), deckungsgleich (± tol) mit dem erkannten obersten Hintergrund, vor dem ersten
    anderen sichtbaren Objekt – sie liegen unter dem Hintergrund und zeigen sich nur als Saum an dessen Kante (Canva:
    weiße Seitenfläche 297,75 pt unter dem 0,2 pt schmaleren farbigen Hintergrund). Rückgabe: (neue Befehlsliste,
    Anzahl) oder (None, 0)."""
    try:
        instrs = list(pikepdf.parse_content_stream(page_obj))
    except Exception:
        return None, 0
    ctm, stack = (1, 0, 0, 1, 0, 0), []
    col = None
    path, pstart = [], None
    hidden = 0
    paint = {"f", "F", "f*"}
    stop = {"S", "s", "B", "B*", "b", "b*", "Do", "BT", "sh", "BI", "INLINE IMAGE"}
    for i, ins in enumerate(instrs):
        op = str(ins.operator)
        ops = list(ins.operands)
        if op == "q":
            stack.append(ctm)
        elif op == "Q":
            ctm = stack.pop() if stack else ctm
        elif op == "cm" and len(ops) == 6:
            ctm = _mat(tuple(float(v) for v in ops), ctm)
        elif op in ("g", "rg", "k", "sc", "scn"):
            try:
                col = tuple(float(v) for v in ops)
            except Exception:
                col = None
        elif op == "cs":
            col = None
        elif op in ("re", "m", "l", "h"):
            if pstart is None:
                pstart = i
            try:
                path.append((op, [float(v) for v in ops]))
            except Exception:
                path.append(("?", []))
        elif op in ("c", "v", "y"):
            path.append(("?", []))
        elif op in ("W", "W*"):
            pass
        elif op == "n":
            path, pstart = [], None
        elif op in paint:
            pts = []
            ok = True
            for pop, v in path:
                if pop == "re" and len(v) == 4:
                    x, y, w, h = v
                    pts += [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                elif pop in ("m", "l") and len(v) == 2:
                    pts.append(tuple(v))
                elif pop == "h":
                    pass
                else:
                    ok = False
            if ok and pts:
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                bx = (min(xs), min(ys), max(xs), max(ys))
                ok = all((abs(p[0] - bx[0]) < 0.01 or abs(p[0] - bx[2]) < 0.01) and
                         (abs(p[1] - bx[1]) < 0.01 or abs(p[1] - bx[3]) < 0.01) for p in pts)
                if ok:
                    a, b, c, d, e, f = ctm
                    tp = [(a * x + c * y + e, b * x + d * y + f) for x, y in
                          ((bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3]))]
                    tb = (min(p[0] for p in tp), min(p[1] for p in tp), max(p[0] for p in tp), max(p[1] for p in tp))
                    ok = all(abs(u - w) <= tol for u, w in zip(tb, bounds))
            else:
                ok = False
            if not ok:
                break
            instrs[i] = pikepdf.ContentStreamInstruction([], pikepdf.Operator("n"))
            hidden += 1
            path, pstart = [], None
        elif op in stop:
            break
    return (instrs, hidden) if hidden else (None, 0)


def _transform_annots(page_obj, a, d, e, f):
    annots = page_obj.get("/Annots")
    if not isinstance(annots, pikepdf.Array):
        return
    for an in annots:
        try:
            r = [float(v) for v in an.Rect]
            an.Rect = [a * r[0] + e, d * r[1] + f, a * r[2] + e, d * r[3] + f]
            qp = an.get("/QuadPoints")
            if qp is not None:
                v = [float(x) for x in qp]
                an.QuadPoints = [a * v[i] + e if i % 2 == 0 else d * v[i] + f for i in range(len(v))]
        except Exception:
            continue



def copy_any(out, src, obj):
    """copy_foreign auch für direkte Objekte (OutputIntents steht oft direkt im Katalog)."""
    if not obj.is_indirect:
        obj = src.make_indirect(obj)
    return out.copy_foreign(obj)

def carry_oi(out, keep, doc, ref):
    """329: Output Intent der Quelle in die neue Seitenfassung übernehmen (sonst rechnet die Anzeige CMYK nach dem
    Bearbeiten anders um). Die Quelle bleibt bis zum Speichern offen (copy_foreign liest Streams erst beim Schreiben)."""
    try:
        if "/OutputIntents" in out.Root:
            return
        srcobj = doc.sources[ref.src]
        paths = []
        for p in (getattr(srcobj, "oi_from", None), srcobj.path):
            if p and p not in paths:
                paths.append(p)
        for p in paths:
            try:
                s = pikepdf.open(p)
            except Exception:
                continue
            oi = s.Root.get("/OutputIntents")
            if oi is not None and len(oi):
                out.Root.OutputIntents = copy_any(out, s, oi)
                keep.append(s)
                return
            s.close()
    except Exception:
        pass

def _append_page(out, keep, cache, src_path, index, delete):
    """Seite in `out` übernehmen – unverändert aus der Quelle oder (mit zu löschenden Objekten) aufbereitet wie für
    die Objektauswahl (Formen eingesetzt, Text in Kurven) und ohne diese Objekte."""
    if delete:
        src, one, _note = objsel.prepared_page(src_path, index)
        keep += [src, one]
        objsel.delete_from_page(one, delete)
        out.pages.append(one.pages[0])
    else:
        if src_path not in cache:
            cache[src_path] = pikepdf.open(src_path)
            keep.append(cache[src_path])
        out.pages.append(cache[src_path].pages[index])
    return out.pages[-1]


def remap_index(i, pl):
    """Objektnummer bzw. Teil (Objekt, Teil) vor → nach dem Umbau einer Seite (None = entfernt bzw. ausgeblendet).
    Teile gelten nur weiter, wenn das Objekt unverändert bleibt (nicht teilweise gelöscht, nicht beschnitten)."""
    if i == -1:                                     # Form-Kontur ohne Objekte (cutshape.SHAPE_ONLY)
        return -1
    perm = pl.get("perm")
    if perm is not None:                            # Anordnen/Verschieben/Formen (seit 1.12.0): neue Reihenfolge
        if isinstance(i, tuple):
            if i[0] in (pl.get("partial") or ()):
                return None
            j = perm.get(i[0])
            return None if j is None else (j, i[1])
        return perm.get(i)
    if isinstance(i, tuple):
        if i[0] in (pl.get("partial") or ()) or pl.get("clip"):
            return None
        j = remap_index(i[0], pl)
        return None if j is None else (j, i[1])
    dele = pl.get("delete") or ()
    i = (pl.get("merge") or {}).get(i, i)          # kombinierte Quellen → Zielobjekt
    if i in dele:
        return None
    j = i - sum(1 for d in dele if d < i) + sum(1 for a in (pl.get("after") or ()) if a < i)
    h = pl.get("hidden", 0)
    if j < h:
        return None
    return j - h + pl.get("front", 0)


def remap_many(i, pl, groups=False):
    """Wie remap_index, aber als Liste: ein beim Trennen (318, „split“ im Plan) aufgeteiltes Objekt liefert alle neuen
    Einzelobjekte – Zuweisungen, Gruppen und Sperren gehen auf jedes Teil über. groups=True: für die Gruppen gilt
    „split_groups“, wenn vorhanden (319: an zwei Knoten getrennte Stücke verlassen die Gruppe)."""
    sg = (pl or {}).get("split_groups") if groups else None
    if sg is not None and not isinstance(i, tuple) and i in sg:
        return list(sg[i])
    sp = (pl or {}).get("split")
    if sp and not isinstance(i, tuple) and i in sp:
        return list(sp[i])
    j = remap_index(i, pl)
    return [] if j is None else [j]


def with_rect(params, rect):
    """Kopie der Parameter mit anderem Rahmen (Beschneiden mehrerer Seiten)."""
    q = copy.copy(params)
    q.rect = tuple(rect) if rect else None
    return q


def build(doc, refs, params, out_path, progress=None, rects=None):
    """Neue PDF mit den umgerechneten Seiten schreiben. Rückgabe: [(ref, plan)] in der Reihenfolge der Seiten.
    plan enthält zusätzlich delete/hidden/front für das Umnummerieren der Objekte (remap_index)."""
    plans = []
    out = pikepdf.new()
    keep, cache = [], {}
    try:
        for k, ref in enumerate(refs):
            if progress:
                progress(k, len(refs))
            p = with_rect(params, rects[ref.uid]) if rects and ref.uid in rects else params
            pl = plan(doc, ref, p)
            src = doc.sources[ref.src]
            page = _append_page(out, keep, cache, src.path, ref.index, pl.get("delete"))
            pl["hidden"], pl["front"] = 0, 0
            if pl.get("fill") and pl.get("bg_bounds"):
                ins, nh = _hide_background(page.obj, pl["bg_bounds"], pl["fill"])
                if ins is not None:
                    page.obj.Contents = out.make_stream(pikepdf.unparse_content_stream(ins))
                    pl["hidden"] = nh
            s = pl["scale"]
            x0, y0, x1, y1 = pl["final"]
            e, f = -x0, -y0                       # Ausschnitt an den Ursprung
            ins = []
            if pl.get("clip"):                    # weißer Rand / Rahmen: alles außerhalb abschneiden
                c0, c1, c2, c3 = pl["clip"]
                ins += [pikepdf.ContentStreamInstruction([round(c0 + e, 4), round(c1 + f, 4), round(c2 - c0, 4),
                                                          round(c3 - c1, 4)], pikepdf.Operator("re")),
                        pikepdf.ContentStreamInstruction([], pikepdf.Operator("W")),
                        pikepdf.ContentStreamInstruction([], pikepdf.Operator("n"))]
            ins.append(pikepdf.ContentStreamInstruction(
                [round(s, 8), 0, 0, round(s, 8), round(e, 4), round(f, 4)], pikepdf.Operator("cm")))
            pre = pikepdf.unparse_content_stream(ins)
            page.contents_add(out.make_stream(b"q\n" + pre + b"\n"), prepend=True)
            page.contents_add(out.make_stream(b"\nQ\n"))
            w, h = x1 - x0, y1 - y0
            if pl.get("fill"):
                fo = pl.get("outer") or pl["final"]        # Randfläche bis an den Beschnitt (negativer Rand, Überfüllung)
                ops = _fill_ops(page.obj, pl["fill"], fo[2] - fo[0], fo[3] - fo[1], fo[0] - x0, fo[1] - y0)
                if ops:
                    page.contents_add(out.make_stream(ops), prepend=True)
                    pl["front"] = 1
                else:
                    pl["notes"].append("Randfläche in der Hintergrundfarbe nicht möglich (Farbraum nicht gefunden)")
            box = pikepdf.Array([0, 0, round(w, 4), round(h, 4)])
            o = page.obj
            for key in ("/MediaBox", "/CropBox", "/TrimBox", "/BleedBox"):
                o[key] = box
            ox0, oy0, ox1, oy1 = pl.get("outer") or pl["final"]
            if (ox0, oy0, ox1, oy1) != (x0, y0, x1, y1):   # Überfüllung ragt über das Endformat: Media/Bleed größer
                big = pikepdf.Array([round(ox0 + e, 4), round(oy0 + f, 4), round(ox1 + e, 4), round(oy1 + f, 4)])
                for key in ("/MediaBox", "/CropBox", "/BleedBox"):
                    o[key] = big
            if "/ArtBox" in o:
                del o["/ArtBox"]
            if "/UserUnit" in o:
                del o["/UserUnit"]
            _transform_annots(o, s, s, e, f)
            plans.append((ref, pl))
        carry_oi(out, keep, doc, refs[0])
        out.save(out_path)
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    return plans


def build_deleted(doc, ref, idxs, out_path):
    """Neue PDF mit der Seite ohne die Objekte `idxs` („Element entfernen“). Boxen und Drehung bleiben.
    Rückgabe: plan-dict für remap_index."""
    out = pikepdf.new()
    keep = []
    try:
        _append_page(out, keep, {}, doc.sources[ref.src].path, ref.index, list(idxs))
        carry_oi(out, keep, doc, ref)
        out.save(out_path)
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    whole = sorted(i for i in idxs if not isinstance(i, tuple))
    partial = sorted({i[0] for i in idxs if isinstance(i, tuple)})
    return {"delete": whole, "partial": partial, "hidden": 0, "front": 0}


def build_recolored(doc, ref, idxs, name, lab, target, out_path, device=None):
    """Neue PDF mit der Seite, deren Objekte `idxs` die Spotfarbe `name` bekommen („Spotfarbe zuordnen“). Seite
    aufbereitet wie für die Objektauswahl (Formen eingesetzt, Text in Kurven), Boxen und Drehung bleiben.
    Rückgabe: (plan-dict für remap_index – Objektnummern bleiben –, umgefärbt, übersprungen)."""
    out = pikepdf.new()
    keep = []
    try:
        src, one, _note = objsel.prepared_page(doc.sources[ref.src].path, ref.index)
        keep += [src, one]
        n, skipped, inserted = objsel.recolor_page(one, idxs, name, lab, target, device)
        if n:
            out.pages.append(one.pages[0])
            carry_oi(out, keep, doc, ref)
            out.save(out_path)
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    return {"delete": [], "partial": list(inserted), "after": list(inserted), "hidden": 0, "front": 0}, n, skipped


def build_cut_offset(doc, ref, items, out_path):
    """Neue PDF mit der Seite, deren Schneidekontur-Linien `items` {Objekt: mm} versetzt sind. Rückgabe: (plan für
    remap_index, versetzt, übersprungen)."""
    out = pikepdf.new()
    keep = []
    try:
        src, one, _note = objsel.prepared_page(doc.sources[ref.src].path, ref.index)
        keep += [src, one]
        n, skipped, inserted = objsel.offset_cut_page(one, items)
        if n:
            out.pages.append(one.pages[0])
            carry_oi(out, keep, doc, ref)
            out.save(out_path)
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    return {"delete": [], "partial": list(inserted), "after": list(inserted), "hidden": 0, "front": 0}, n, skipped


def build_combined(doc, ref, items, out_path, target=None):
    """Neue PDF mit der Seite, auf der die Objekte/Teile `items` zu einem Pfad kombiniert sind. Rückgabe: (plan für
    remap_index – entfernte Quellen zeigen auf das Ziel –, neue Nummer des Ziels) oder (None, Fehlertext)."""
    out = pikepdf.new()
    keep = []
    try:
        src, one, _note = objsel.prepared_page(doc.sources[ref.src].path, ref.index)
        keep += [src, one]
        r = objsel.combine_page(one, items, target)
        if isinstance(r, str):
            return None, r
        tgt, gone, changed = r
        out.pages.append(one.pages[0])
        carry_oi(out, keep, doc, ref)
        out.save(out_path)
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    pl = {"delete": gone, "partial": changed, "merge": {i: tgt for i in gone}, "hidden": 0, "front": 0}
    return pl, remap_index(tgt, pl)


def build_vectorized(doc, ref, jobs, out_path):
    """Neue PDF mit der Seite, in der die Bilder `jobs` = {Objektnummer: (vectorize.Result, Source, Bild behalten)}
    durch ihre Vektorflächen ersetzt sind („Bild vektorisieren“, Punkt 148, seit 1.11.0). Seite aufbereitet wie für die
    Objektauswahl (Text in Kurven). Rückgabe: (plan für remap_index, {Objektnummer: [neue Objektnummern]})."""
    from . import vectorize
    out = pikepdf.new()
    keep = []
    try:
        src, one, _note = objsel.prepared_page(doc.sources[ref.src].path, ref.index)
        keep += [src, one]
        counts = vectorize.vectorize_page(one, jobs)
        if counts:
            out.pages.append(one.pages[0])
            carry_oi(out, keep, doc, ref)
            out.save(out_path)
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    dele = sorted(oi for oi in counts if not jobs[oi][2])
    after = sorted(oi for oi, n in counts.items() for _ in range(n))
    pl = {"delete": dele, "partial": [], "after": after, "hidden": 0, "front": 0}
    new = {}
    for oi, n in counts.items():
        start = oi - sum(1 for d in dele if d < oi) + sum(1 for a in after if a < oi) + (1 if jobs[oi][2] else 0)
        new[oi] = list(range(start, start + n))
    return pl, new


PREPARED_OUT = set()        # Dateien aus build_vecedit: Seite schon aufbereitet (Text in Kurven) – 224 (2)
_LAST_INSTRS = {}           # Datei aus build_vecedit → Befehlsliste ihrer Seite (224 (4): nicht neu einlesen)


def build_vecedit(doc, ref, fn, out_path):
    """Neue PDF mit der aufbereiteten Seite, auf der fn(vecedit.Page) die Objekte bearbeitet (Anordnen, Verschieben,
    Formen, Knoten; seit 1.12.0). fn gibt (Plan, weitere Werte …) zurück bzw. None (nichts geändert).
    Rückgabe: Ergebnis von fn."""
    from . import vecedit
    out = pikepdf.new()
    keep = []
    r = None
    try:
        path = doc.sources[ref.src].path
        src, one, note = objsel.prepared_page(path, ref.index)
        keep += [src, one]
        instrs = _LAST_INSTRS.get(os.path.abspath(path)) if ref.index == 0 else None
        po = objsel.raw_cached(path, ref.index)
        pg = None
        if instrs is not None and po is not None and getattr(po, "n_instr", None) == len(instrs):
            try:
                pg = vecedit.Page(one, po, instrs=instrs)
            except Exception:
                pg = None
        if pg is None:
            pg = vecedit.Page(one, po)
        r = fn(pg)
        if r is not None and r[0] is not None:
            import io
            out.pages.append(one.pages[0])
            buf = io.BytesIO()                      # 224 (4): Seitenstand im Speicher fortschreiben – die neue Datei
            carry_oi(out, keep, doc, ref)
            out.save(buf)                           # ist schon aufbereitet und wird nicht erneut eingelesen
            data = buf.getvalue()
            with open(out_path, "wb") as fh:
                fh.write(data)
            PREPARED_OUT.add(os.path.abspath(out_path))
            if pg._written is not None:
                if len(_LAST_INSTRS) >= 6:
                    _LAST_INSTRS.pop(next(iter(_LAST_INSTRS)))
                _LAST_INSTRS[os.path.abspath(out_path)] = list(pg._written)
            try:
                objsel._prep_store(objsel._file_key(out_path, 0), data, note)
            except Exception:
                pass
            objs = pg.new_objects()                 # 1.15.0: Objekte der neuen Fassung gleich vormerken
            if objs is not None:
                try:
                    objsel.prime(out_path, 0, objs, objsel._info(out.pages[0].obj), note, len(pg._written))
                except Exception:
                    pass
    finally:
        out.close()
        for p in keep:
            try:
                p.close()
            except Exception:
                pass
    return r


def icc_map(old_path, new_path):
    """ICC-Objektnummern alt → neu (gleiche Profildaten), damit Farbregeln für ICC-Farben weitergelten."""
    import hashlib

    def collect(path):
        res = {}
        with pikepdf.open(path) as pdf:
            for obj in pdf.objects:
                try:
                    if isinstance(obj, pikepdf.Stream) and "/N" in obj and obj.objgen[0]:
                        raw = obj.read_raw_bytes()
                        if obj.get("/Filter") is None and raw[36:40] != b"acsp":
                            continue
                        res[obj.objgen[0]] = hashlib.sha1(raw).hexdigest()
                except Exception:
                    continue
        return res
    old, new = collect(old_path), collect(new_path)
    by_hash = {}
    for num, h in new.items():
        by_hash.setdefault(h, num)
    return {num: by_hash[h] for num, h in old.items() if h in by_hash}


# ---------------------------------------------------------------------------
# Sammelbogen in Einzelobjekte zerlegen
# ---------------------------------------------------------------------------
def find_objects(doc, ref, gap_mm=3.0, ignore_bg=True, inner_cuts=False):
    """Einzelobjekte einer Seite: sichtbare Objekte (wie „Objekte auswählen“, nicht umwandelbarer Text über seine
    Wortrechtecke), deren Hüllrechtecke näher als gap_mm beieinander liegen, werden zusammengefasst. Schneidekonturen
    (seit 1.8.38): jede Kontur samt den Objekten, die in sie reichen, ist ein Einzelobjekt in der Größe der Kontur
    (Linienmitte, auch über die Seite hinaus) – unabhängig vom Abstand.
    Seit 1.9.0 (Punkt 98): Rahmen ohne Schneidekontur, die zu ≥ 90 % in einem anderen Rahmen liegen, gehören zu diesem
    (wiederholt). inner_cuts: Schneidekonturen, deren Rahmen zu ≥ 90 % in einem Element ohne eigene Kontur liegt, bleiben
    samt Inhalt in diesem Element (keine eigene Seite).
    Rückgabe: Liste von Rechtecken in Anzeige-Koordinaten (pt, oben links, wie die Seite angezeigt wird), Reihenfolge
    zeilenweise von oben links."""
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union
    src = doc.sources[ref.src]
    po = objsel.page_objects(src.path, ref.index)
    mp = po.mapper(doc.box, ref.rot)
    W, H = (mp.bh, mp.bw) if mp.r in (90, 270) else (mp.bw, mp.bh)

    def shown(b, clip=True):
        pts = [mp((b[0], b[1])), mp((b[2], b[3]))]
        x0, x1 = sorted((pts[0][0], pts[1][0]))
        y0, y1 = sorted((pts[0][1], pts[1][1]))
        if clip:
            x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(W, x1), min(H, y1)
        return (x0, y0, x1, y1) if x1 - x0 > 0.01 and y1 - y0 > 0.01 else None

    # Schneidekonturen: überlappende Konturen (z. B. Kontur der Objektauswahl über einer Linie der Datei) sind ein
    # Einzelobjekt; Löcher zählen zur Kontur
    areas = [a for a in (contour_area(c) for c in cut_contours(doc, ref)) if a is not None and not a.is_empty]
    cuts = []                    # [(Rechteck, Fläche ohne Löcher)]
    if areas:
        cu = unary_union(areas)
        for p in getattr(cu, "geoms", [cu]):
            r = shown(p.bounds, clip=False)
            if r is not None:
                cuts.append((r, _filled(p)))

    def owner(g):
        """Kontur, zu der das Objekt gehört: reicht hinein und liegt überwiegend darin (seit 1.9.0 – große Flächen,
        die nur unter einer kleinen Kontur durchlaufen, z. B. eine Tafel hinter einem Logo, bleiben eigene Objekte)."""
        for ci, (_r, a) in enumerate(cuts):
            if not _absorbed(g, a):
                continue
            try:
                ga = g.area
                if ga <= 1e-6 or g.intersection(a).area >= 0.5 * ga or ga <= a.area:
                    return ci
            except Exception:
                return ci
        return None
    items = []                   # [(Rechteck, Index der Kontur oder None)]
    text_missing = False
    for o in po.objs:
        if not o.visible:
            continue
        if o.geom is None:
            text_missing = text_missing or o.kind == "text"
            continue
        r = shown(o.core if getattr(o, "core", None) else o.geom.bounds)
        if r is None:
            continue
        if ignore_bg and r[2] - r[0] >= BG_SHARE * W and r[3] - r[1] >= BG_SHARE * H:
            continue
        items.append((r, owner(o.geom) if cuts else None))
    if text_missing:
        for b in _text_boxes(src.path, ref.index):
            r = shown(b)
            if r is not None:
                items.append((r, owner(sbox(*b)) if cuts else None))
    g = max(0.0, float(gap_mm)) * MM / 2.0

    def group(rects):
        if not rects:
            return []
        u = unary_union([sbox(*r).buffer(g, join_style="mitre") if g > 0 else sbox(*r) for r in rects])
        out = []
        for p in getattr(u, "geoms", [u]):
            mem = [r for r in rects if p.intersects(sbox(*r))]
            if mem:
                out.append(_bbox(mem))
        return out

    separate = set(range(len(cuts)))
    while True:
        free = [r for r, ci in items if ci is None or ci not in separate]
        free += [cuts[ci][0] for ci in range(len(cuts)) if ci not in separate]
        elems = group(free)
        if not inner_cuts:
            break
        moved = {ci for ci in separate if any(_inside(cuts[ci][0], e) for e in elems)}
        if not moved:
            break
        separate -= moved
    fixed = [cuts[ci][0] for ci in sorted(separate)]
    # Rahmen ohne eigene Kontur, die (fast) ganz in einem anderen liegen, zuschlagen – wiederholt
    changed = True
    while changed:
        changed = False
        for i, r in enumerate(elems):
            hosts = [h for h in fixed + elems[:i] + elems[i + 1:] if h is not r and _area(h) >= _area(r) and _inside(r, h)]
            if not hosts:
                continue
            h = min(hosts, key=_area)
            del elems[i]
            if h not in fixed:              # in einen Konturrahmen: Größe bleibt die der Kontur
                k = next(n for n, e in enumerate(elems) if e is h)
                elems[k] = _bbox([h, r])
            changed = True
            break
    return order_rects(fixed + elems)


def _bbox(rs):
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


def _area(r):
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def _inside(r, h, share=0.9):
    """Liegt Rechteck r zu ≥ share seiner Fläche in Rechteck h?"""
    a = _area(r)
    if a <= 0:
        return False
    w = min(r[2], h[2]) - max(r[0], h[0])
    t = min(r[3], h[3]) - max(r[1], h[1])
    return w > 0 and t > 0 and w * t >= share * a


def order_rects(rects, tol=10 * MM):
    """Zeilenweise von oben links: Zeile = Oberkanten innerhalb tol, darin nach links sortiert."""
    rows = []
    for r in sorted(rects, key=lambda r: (r[1], r[0])):
        if rows and r[1] <= rows[-1][0] + tol:
            rows[-1][1].append(r)
        else:
            rows.append([r[1], [r]])
    return [r for _t, row in rows for r in sorted(row, key=lambda r: r[0])]


def shown_to_pdf(doc, ref, r):
    """Rechteck in Anzeige-Koordinaten → PDF-Rechteck der Seite."""
    src = doc.sources[ref.src]
    mp = objsel.page_objects(src.path, ref.index).mapper(doc.box, ref.rot)
    pts = [objsel.to_pdf(mp, x, y) for x, y in ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
