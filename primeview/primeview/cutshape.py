"""Schneidekonturen als gespeicherte Form (seit 1.8.38).

Bisher entsteht jede Schneidekontur der Objektauswahl aus der Form der zugewiesenen Objekte. Eine „Form“-Kontur trägt
ihre Fläche selbst (PDF-Koordinaten der Quellseite) – drei Herkünfte:
  * „poly“: Rechteck um die markierten Objekte bzw. daraus bearbeitetes Vieleck (Punkte verschiebbar, Punkt 82),
  * „area“: umgewandelte Schneidekontur-Linie der Datei (Punkt 83) oder Kontur aus einer Farbregel auf eine
    Schneide-Spotfarbe, die bearbeitet wurde (Punkt 85).
Abstand, Ecken abrunden, innere Konturen und Überfüllung wirken wie bei allen Zuweisungen (`recolor.sel_cut_shape`).

Beschreibung (hashbar, für Rückgängig und den Variantenschlüssel): (Art, ((Außenring, (Loch, …)), …)), Ringe als Tupel
von (x, y) auf 3 Nachkommastellen. Seit 1.12.0 optional ein drittes Element: die Bézierknoten aus „Knoten bearbeiten“
(`vecedit.subs_to_tuple`); die Ringe sind dann die aufgelöste Fläche dazu (gerade-ungerade).
"""
import math

POLY, AREA = "poly", "area"
LINE = "line"                       # offene Flex-cut-Linie (seit 1.16.0, Punkt 259/268): nur Bézierknoten, keine Fläche
LINE_HIT = 0.6                      # halbe Breite (pt) der Ersatzfläche einer offenen Linie (Markieren, Anzeige)
RINGS = "rings"                     # aufgelöste Kontur (Strg+K, seit 1.9.10): Außenkontur und jedes Loch einzeln markierbar
SHAPE_ONLY = frozenset({-1})        # Zuweisung ohne zugehörige Objekte (z. B. umgewandelte Linie ohne Objekte darin)
SNAP_PX = 8.0                       # Fangabstand beim Bearbeiten der Punkte (Bildschirmpixel)
CORNER_DEG = 20.0                   # Knick, ab dem ein Pfadpunkt als Eckpunkt zum Einrasten gilt


def _ring(coords):
    pts = [(round(float(x), 3), round(float(y), 3)) for x, y in coords]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return tuple(pts)


def to_desc(geom, kind=AREA):
    """shapely-Fläche → Beschreibung (None bei leerer Fläche)."""
    if geom is None or geom.is_empty:
        return None
    polys = []
    for p in getattr(geom, "geoms", [geom]):
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        ext = _ring(p.exterior.coords)
        if len(ext) < 3:
            continue
        polys.append((ext, tuple(_ring(r.coords) for r in p.interiors if len(r.coords) >= 4)))
    return (kind, tuple(polys)) if polys else None


def poly_desc(points):
    """Vieleck (Liste von (x, y) in PDF-Koordinaten) → Beschreibung „poly“."""
    return (POLY, ((_ring(points), ()),))


def kind_of(desc):
    return desc[0] if desc else None


def line_desc(subs):
    """Offene Linie(n) (vecedit-Teilpfade, PDF-Koordinaten) → Beschreibung „line“."""
    from . import vecedit
    subs = [dict(sb, closed=False) for sb in subs if len(sb["nodes"]) >= 2]
    return (LINE, (), vecedit.subs_to_tuple(subs)) if subs else None


def is_line(desc):
    return bool(desc) and desc[0] == LINE


def line_geom(desc):
    """Mittellinie(n) einer offenen Linie als shapely-MultiLineString (Kurven aufgelöst) oder None."""
    from shapely.geometry import MultiLineString
    from . import vecedit
    if not is_line(desc) or len(desc) < 3 or not desc[2]:
        return None
    ls = []
    for sb in vecedit.subs_from_tuple(desc[2]):
        pts = vecedit.flatten(dict(sb, closed=False))
        if len(pts) >= 2:
            ls.append(pts)
    return MultiLineString(ls) if ls else None


def line_area(desc):
    """Ersatzfläche einer offenen Linie (schmaler Streifen) – zum Markieren und für die Teile der Ausgabe."""
    lg = line_geom(desc)
    if lg is None:
        return None
    try:
        return lg.buffer(LINE_HIT, cap_style="flat")
    except Exception:
        return None


def out_curves(desc, key):
    """Bézier-Ausgabe einer Form-Kontur (Punkt 263): [(Fläche, Teilpfade, offen)] oder None. key = sel-Schlüssel ohne
    Quelle (Seite, use, Name, Lab, Abstand, …); nur ohne Abstand und nicht in einer Gruppe; offene Linien immer."""
    from . import vecedit
    if not desc or len(desc) < 3 or not desc[2]:
        return None
    subs = vecedit.subs_from_tuple(desc[2])
    if is_line(desc):
        return [(line_area(desc), subs, True)]
    try:
        if float(key[4] or 0) != 0.0:
            return None
    except Exception:
        return None
    if len(key) > 10 and key[9] and len(key) > 10 and key[10] is not None:
        return None                                 # Gruppe mit eigenen Werten: vereinigt, Linienzug
    if kind_of(desc) == RINGS:
        return None
    g = geom(desc)
    if g is None:
        return None
    return [(g, [dict(sb, closed=True) for sb in subs], False)]


def geom(desc):
    """Beschreibung → shapely-Fläche (Vielecke gültig gemacht)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    if not desc:
        return None
    if is_line(desc):
        return line_area(desc)
    parts = []
    for ext, holes in desc[1]:
        try:
            p = Polygon(ext, [h for h in holes if len(h) >= 3])
            if not p.is_valid:
                p = p.buffer(0)
            if not p.is_empty:
                parts.append(p)
        except Exception:
            continue
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else unary_union(parts)


def points(desc):
    """Punkte des (ersten) Vielecks einer „poly“-Beschreibung."""
    if not desc or not desc[1]:
        return []
    return list(desc[1][0][0])


def merge(a, b):
    """Zwei Beschreibungen zusammenführen (gleiche Zuweisung)."""
    if not a:
        return b
    if not b:
        return a
    kind = POLY if a[0] == POLY and b[0] == POLY else AREA
    return (kind, tuple(a[1]) + tuple(b[1]))


def without(desc, area):
    """Beschreibung ohne die Teilflächen, die `area` berühren (Schneidekontur einzeln entfernen); None = leer."""
    from shapely.geometry import Polygon
    if not desc:
        return None
    keep = []
    for ext, holes in desc[1]:
        try:
            p = Polygon(ext, [h for h in holes if len(h) >= 3]).buffer(0)
            if area is not None and p.intersects(area):
                continue
        except Exception:
            pass
        keep.append((ext, holes))
    return (desc[0], tuple(keep)) if keep else None


def is_rings(desc, key=None):
    """Aufgelöste Kontur (Außenkontur und Löcher einzeln)? Nur ohne Abstand und mit inneren Konturen – sonst liegen die
    Ringe nicht mehr auf der Form."""
    if kind_of(desc) != RINGS:
        return False
    if key is not None:
        try:
            if float(key[5] or 0) != 0.0 or not (len(key) > 6 and key[6]):
                return False
        except Exception:
            return False
    return True


def without_ring(desc, ext, hole=None):
    """Beschreibung ohne die Außenkontur ext (samt ihrer Löcher) bzw. ohne das Loch hole darin; None = leer."""
    if not desc:
        return None
    keep = []
    for e, holes in desc[1]:
        if e != ext:
            keep.append((e, holes))
        elif hole is not None:
            keep.append((e, tuple(h for h in holes if h != hole)))
    return (desc[0], tuple(keep)) if keep else None


def move(desc, pl):
    """Beschreibung mit einem Umbau-Plan aus fitpage umrechnen: Maßstab s, Ausschnitt ab final[0..1] (neue Seite beginnt
    bei 0/0). Pläne ohne Maßstab (Element entfernen, umfärben, versetzen, kombinieren) lassen die Koordinaten."""
    if not desc or not pl or "final" not in pl:
        return desc
    s = float(pl.get("scale", 1.0))
    x0, y0 = float(pl["final"][0]), float(pl["final"][1])

    def tp(r):
        return tuple((round(x * s - x0, 3), round(y * s - y0, 3)) for x, y in r)
    out = (desc[0], tuple((tp(ext), tuple(tp(h) for h in holes)) for ext, holes in desc[1]))
    if len(desc) > 2 and desc[2]:               # Bézierknoten (seit 1.12.0) mit umrechnen
        from . import vecedit
        subs = vecedit.transform_subs(vecedit.subs_from_tuple(desc[2]), lambda x, y: (x * s - x0, y * s - y0))
        out = out + (vecedit.subs_to_tuple(subs),)
    return out


def transform(desc, m):
    """Beschreibung mit einer Matrix [a b c d e f] (PDF-Seitenraum) umrechnen – Form-Konturen ziehen mit ihren Objekten
    mit, wenn diese verschoben, skaliert oder gedreht werden (seit 1.15.8, Punkt 227)."""
    if not desc or not m:
        return desc
    a, b, c, d, e, f = (float(v) for v in m)

    def tq(x, y):
        return a * x + c * y + e, b * x + d * y + f

    def tp(r):
        return tuple((round(p[0], 3), round(p[1], 3)) for p in (tq(x, y) for x, y in r))
    out = (desc[0], tuple((tp(ext), tuple(tp(h) for h in holes)) for ext, holes in desc[1]))
    if len(desc) > 2 and desc[2]:
        from . import vecedit
        out = out + (vecedit.subs_to_tuple(vecedit.transform_subs(vecedit.subs_from_tuple(desc[2]), tq)),)
    elif len(desc) > 2:
        out = out + tuple(desc[2:])
    return out


def follow_matrix(idxs, pl):
    """Gemeinsame Matrix, wenn alle zugewiesenen Objekte mit derselben Matrix verändert wurden (227), sonst None."""
    xf = (pl or {}).get("xform")
    if not xf or not idxs:
        return None
    from . import objsel
    base = {objsel.base_index(i) for i in idxs}
    base.discard(-1)
    if not base or not base <= set(xf):
        return None
    ms = [xf[b] for b in base]
    m0 = ms[0]
    if any(max(abs(u - v) for u, v in zip(m, m0)) > 1e-6 for m in ms[1:]):
        return None
    return m0


def bez_of(desc):
    """Bézierknoten einer Form-Kontur (Knoten bearbeiten, seit 1.12.0) oder None."""
    return desc[2] if desc and len(desc) > 2 and desc[2] else None


def with_bez(desc, bez):
    """Beschreibung mit Bézierknoten (die Ringe in desc[1] sind die aufgelöste Fläche dazu)."""
    return (desc[0], desc[1], bez) if desc else None


def corner_points(po, mapper, limit=20000):
    """Eckpunkte der sichtbaren Objekte in Anzeige-Koordinaten (zum Einrasten): Pfadknoten mit Knick über CORNER_DEG
    (Kurven sind fein unterteilt – deren Zwischenpunkte zählen nicht), Ecken von Bildern und Verläufen."""
    out = []
    for o in po.objs:
        if not o.visible or o.geom is None:
            continue
        subs = o.subs or ()
        if subs:
            for _a, _b, pts, closed in subs:
                n = len(pts)
                if n < 2:
                    continue
                for i in range(n):
                    p = pts[i]
                    if not closed and i in (0, n - 1):
                        out.append(p)
                        continue
                    p0, p1 = pts[i - 1], pts[(i + 1) % n]
                    if math.dist(p0, p) < 1e-6 or math.dist(p, p1) < 1e-6:
                        continue
                    a1 = math.atan2(p[1] - p0[1], p[0] - p0[0])
                    a2 = math.atan2(p1[1] - p[1], p1[0] - p[0])
                    if math.degrees(abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi)) > CORNER_DEG:
                        out.append(p)
        else:
            try:
                g = o.geom
                for p in getattr(g, "geoms", [g]):
                    if p.geom_type == "Polygon":
                        out.extend(list(p.exterior.coords)[:-1])
            except Exception:
                pass
        if len(out) > limit:
            break
    seen, res = set(), []
    for p in out[:limit]:
        q = mapper(p)
        k = (round(q[0], 2), round(q[1], 2))
        if k not in seen:
            seen.add(k)
            res.append(q)
    return res


def bbox_rect(po, idxs, mapper):
    """Kleinstes achsparalleles Rechteck (Anzeige-Koordinaten) um die Auswahl: [(x, y)…] im Uhrzeigersinn."""
    from . import objsel
    xs, ys = [], []
    for i in idxs:
        g = objsel.item_geom(po, i)
        if g is None or g.is_empty:
            continue
        b = g.bounds
        for p in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])):
            q = mapper(p)
            xs.append(q[0])
            ys.append(q[1])
    if not xs:
        return []
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def cut_objects(po, poly_pdf, idxs):
    """Markierte Objekte, die das Vieleck (PDF-Koordinaten, mit Abstand) anschneidet bzw. nicht umschließt."""
    from . import objsel
    if poly_pdf is None or poly_pdf.is_empty:
        return []
    zone = poly_pdf.buffer(0.05)
    out = []
    for i in idxs:
        g = objsel.item_geom(po, i)
        if g is None or g.is_empty:
            continue
        try:
            if not g.within(zone):
                out.append(i)
        except Exception:
            continue
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Offene Schnittkonturen schließen und verketten (Punkt 146, seit 1.9.12)
CLOSE_TOL_MM = 0.5                  # Standard-Toleranz: Enden, die so nah beieinander liegen, gelten als verbunden


def close_open(pieces, tol):
    """Offene Linienstücke zu geschlossenen Ringen machen. pieces: [(id, [(x, y), …])] (PDF-Koordinaten), tol in pt.
    (a) ein Stück, dessen Enden ≤ tol auseinanderliegen, wird geschlossen; (b) Stücke, deren Enden sich (≤ tol) treffen,
    werden zu Ringen verkettet (an der Stoßstelle der Mittelpunkt der beiden Enden). Was keinen Ring ergibt, bleibt
    offen. Rückgabe: ([(Ring-Punkte, [ids])], [ids der übrig gebliebenen Stücke])."""
    def d(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1])

    def mid(p, q):
        return ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)
    rings, rest = [], []
    work = []
    for pid, pts in pieces:
        pts = [(float(x), float(y)) for x, y in pts]
        if len(pts) < 2:
            rest.append(pid)
            continue
        if len(pts) >= 3 and d(pts[0], pts[-1]) <= tol:
            rings.append((pts[:-1] if d(pts[0], pts[-1]) < 1e-6 else pts, [pid]))
            continue
        work.append((pid, pts))
    used = [False] * len(work)
    for i, (pid, pts) in enumerate(work):
        if used[i]:
            continue
        used[i] = True
        chain, ids, taken = list(pts), [pid], [i]
        closed = False
        while True:
            if len(chain) >= 3 and d(chain[0], chain[-1]) <= tol and len(ids) > 1:
                closed = True
                break
            end = chain[-1]
            best, bj, brev = tol + 1e-9, -1, False
            for j, (_q, qp) in enumerate(work):
                if used[j]:
                    continue
                for rev, p0 in ((False, qp[0]), (True, qp[-1])):
                    dd = d(end, p0)
                    if dd < best:
                        best, bj, brev = dd, j, rev
            if bj < 0:
                # am Anfang weitersuchen (Kette rückwärts verlängern)
                start = chain[0]
                best, bj, brev = tol + 1e-9, -1, False
                for j, (_q, qp) in enumerate(work):
                    if used[j]:
                        continue
                    for rev, p0 in ((False, qp[-1]), (True, qp[0])):
                        dd = d(start, p0)
                        if dd < best:
                            best, bj, brev = dd, j, rev
                if bj < 0:
                    break
                qp = list(reversed(work[bj][1])) if brev else list(work[bj][1])
                used[bj] = True
                ids.append(work[bj][0])
                taken.append(bj)
                chain = qp[:-1] + [mid(qp[-1], chain[0])] + chain[1:]
                continue
            qp = list(reversed(work[bj][1])) if brev else list(work[bj][1])
            used[bj] = True
            ids.append(work[bj][0])
            taken.append(bj)
            chain = chain[:-1] + [mid(chain[-1], qp[0])] + qp[1:]
        if closed:
            if d(chain[0], chain[-1]) > 1e-6:
                m = mid(chain[0], chain[-1])
                chain = [m] + chain[1:-1]
            else:
                chain = chain[:-1]
            if len(chain) >= 3:
                rings.append((chain, ids))
                continue
        # kein Ring: das Anfangsstück bleibt offen, die angehängten Stücke stehen anderen Ketten wieder zur Verfügung
        for j in taken[1:]:
            used[j] = False
        rest.append(pid)
    return rings, rest


def clip_to(desc, part):
    """Punkt 264: nur die Teilflächen (und Bézier-Teilpfade) der Beschreibung behalten, die auf `part` (shapely-Fläche,
    gleiche Koordinaten) liegen; None, wenn keine. Eine Form aus mehreren Konturen (z. B. umgewandelte Linien einer
    ganzen Seite) wird beim Zerlegen so auf die Konturen des jeweiligen Teils beschränkt."""
    from shapely.geometry import Polygon, Point
    if not desc or part is None:
        return desc
    if is_line(desc):
        lg = line_geom(desc)
        try:
            return desc if lg is not None and lg.intersection(part).length > 0.5 * lg.length else None
        except Exception:
            return desc
    keep = []
    for ext, holes in desc[1]:
        try:
            p = Polygon(ext).buffer(0)
            if p.is_empty:
                continue
            if p.intersection(part).area > 0.05 * min(p.area, part.area) or part.contains(p.representative_point()):
                keep.append((ext, holes))
        except Exception:
            keep.append((ext, holes))
    if not keep:
        return None
    if len(keep) == len(desc[1]):
        return desc
    out = (desc[0], tuple(keep))
    if len(desc) > 2 and desc[2]:
        from . import vecedit
        subs = vecedit.subs_from_tuple(desc[2])
        ks = []
        for sb in subs:
            pts = [(n[0], n[1]) for n in sb["nodes"]]
            if not pts:
                continue
            cx = sum(x for x, _y in pts) / len(pts)
            cy = sum(y for _x, y in pts) / len(pts)
            try:
                ok = part.buffer(0.5).contains(Point(cx, cy)) or (len(pts) > 2 and Polygon(pts).buffer(0)
                                                                   .intersects(part))
            except Exception:
                ok = True
            if ok:
                ks.append(sb)
        if ks:
            out = out + (vecedit.subs_to_tuple(ks),)
    return out
