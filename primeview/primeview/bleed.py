"""Überfüllung für Objekte an Schneidekonturen (PrimeView 1.8.31, Formen ab 1.8.32, Kerben ab 1.9.5).

Liegt eine Schneidekontur auf der Objektkante (Kontur ohne Abstand aus der Objektauswahl, Kontur aus einer Farbregel,
Schneidekontur-Linie in der Datei wie CutContour/CutPath), werden die Objekte, die an die Kontur stoßen, in ihrer
eigenen Farbe um die Überfüllung nach außen verlängert – gegen weiße Blitzer bei Versatz zwischen Druck und Schnitt.

Die Verlängerung liegt außerhalb der Schnittlinie und überlappt das eigene Objekt innen um 0,3 pt (keine Haarfugen),
exakt geschrieben (nicht geglättet), in der Ebene „Schnittkontur + Überfüllung“ (`/OC /PVLueb BDC /PVbleed BMC … EMC …
EMC`, bis 1.9.3 Ebene „Überfüllung“ ohne /PVbleed) nach dem Seiteninhalt.
Form: „Kanten verlängern“ (Kanten, die auf die Schnittlinie treffen, laufen in ihrer Richtung weiter; Rückfall
senkrecht) oder „rundum“ (Objekt rundum gepuffert, Gehrung). Sie wirkt wie mit dem Objekt gestapelt: darüberliegende Objekte und
andere Motive neben der Kontur bleiben sichtbar, nur ein Hintergrund in Seitengröße wird überdeckt. Die Objektauswahl,
das Inhalt-Rechteck (Zuschneiden, Zerlegen) und die Umrisse arbeiten auf der Originalseite – die Überfüllung zählt damit
nicht zur Objektgröße. Für CoCut und die Schnittvorschau wird sie entfernt (`strip`).

Bilder (seit 1.8.37): Bild-Objekte an der Schneidekontur bekommen dieselbe Fläche wie Vektorobjekte, gefüllt mit einer
erweiterten Kopie des Bildes – „Kantenpixel verlängern“ (jeder neue Pixel = nächster Bildpixel an der Kante) oder
„spiegeln“ (Bild an der Kante gespiegelt). Farbraum, ICC-Profil, /Decode und Alpha (SMask) bleiben, CMYK bleibt CMYK.
Die Kopie enthält nur die Pixel im Bereich der Überfüllung (Rest leer, komprimiert fast nichts), Bildteile, die schon
über die Schnittlinie reichen (beschnittenes Bild), bleiben echt. Nicht erweitert: Inline-Bilder, Bildmasken, Bilder
mit Stencil-Maske, mehr als 8 Bit je Kanal, Filter CCITT/JBIG2 (JPEG 2000 seit 1.9.11).

Freigestellte Bilder (seit 1.9.6): Liegt die Schnittlinie auf dem Umriss der Transparenz (z. B. „Schneidekontur aus
Bildumriss“), zählt der Umriss statt des Bildrechtecks. Die Überfüllung ist dann der Umriss rundum gepuffert; die Farben
im transparenten Bereich wachsen von den deckenden Randpixeln nach außen (jeder neue Pixel = Mittel seiner schon
gefüllten Nachbarn), über den Bildrand hinaus wie bei „Kantenpixel verlängern“.
"""
import pikepdf

from . import corel, objsel, outline

MM = 72.0 / 25.4
TOL = 0.5                    # pt: Objekt gilt als „an der Kontur“, wenn es näher als das an die Schnittlinie reicht
TAG = "/PVbleed"
MIN_EDGE = 3.0               # pt: so lang muss die Objektkante mindestens auf der Schnittlinie liegen (≈ 1 mm)
INSIDE = 0.95                # Anteil der Objektfläche innerhalb der Schnittlinie (kreuzende Objekte zählen nicht)
INNER = 0.3                  # pt: so weit liegt die Überfüllung innen auf dem eigenen Objekt (gegen Haarfugen)
EDGES, ROUND = "edges", "round"
RASTER_MODE = "auto"         # 235: „vector“ | „raster“ | „auto“ (gerastert, wenn Bilder/Verläufe an der Kontur liegen)
RASTER_PPI = 300.0
RASTER_MAX_PX = 30_000_000   # größere Bereiche werden mit weniger ppi gerastert
MIN_SIN = 0.64               # Kanten flacher als ca. 40° zur Schnittlinie: senkrecht verlängern (bis 1.15.5: 15°;
#                              flache Kanten liefen als langes Parallelogramm über die Überfüllung des Nachbarn, 221)


def file_regions(src_path, index):
    """Flächen innerhalb der Schneidekontur-Linien der Datei (Linienmitte, geschlossene Teilpfade)."""
    from shapely.ops import unary_union
    po = objsel.page_objects(src_path, index)
    out = []
    for o in po.objs:
        if not o.visible or o.scol is None or not corel.is_cut_space(o.scol[0]):
            continue
        subs = [pts for (_a, _b, pts, closed) in (o.subs or ()) if closed and pts and len(pts) >= 3]
        if not subs:
            continue
        try:
            g = corel._obj_geometry({"kind": "fill", "subs": subs, "eo": True})
        except Exception:
            g = None
        if g is not None and not g.is_empty:
            out.append(g)
    if not out:
        return None
    try:
        return unary_union(out)
    except Exception:
        return out[0]


def _is_finish(o):
    """Weiß, Lack und Schneidekonturen bekommen keine Überfüllung."""
    col = o.fcol if o.fills else o.scol         # Farbe, die die Überfüllung bekäme
    if col is None or not isinstance(col[0], tuple):
        return False
    return corel.is_cut_space(col[0]) or corel.is_finish_space(col[0])


def _fill_rec(o):
    """Farbbefehle für die Fläche der Überfüllung: Füllfarbe des Objekts, bei reinen Konturen die Konturfarbe
    (als Füllbefehle). None = nicht möglich (Muster)."""
    if o.fills:
        rec = tuple(o.frec or ())
    else:
        conv = {"G": "g", "RG": "rg", "K": "k", "CS": "cs", "SC": "sc", "SCN": "scn"}
        rec = tuple(pikepdf.ContentStreamInstruction(list(i.operands), pikepdf.Operator(conv.get(str(i.operator),
                                                                                                    str(i.operator))))
                    for i in (o.srec or ()))
    for i in rec:
        if str(i.operator) in ("sc", "scn") and i.operands and isinstance(i.operands[-1], pikepdf.Name):
            return None            # Muster
    return rec


CORNER_DEG = 20.0           # Richtungswechsel der Schnittlinie, ab dem „Kanten verlängern“ den Abschnitt teilt


def _half(p, dx, dy, other, reach, length):
    """Halbebene durch p in Richtung (dx, dy), auf der Seite, auf der `other` liegt (als großes Viereck)."""
    from shapely.geometry import Polygon
    big = 10 * reach + length
    ex, ey = -dy, dx
    if (other[0] - p[0]) * ex + (other[1] - p[1]) * ey < 0:
        ex, ey = -ex, -ey
    return Polygon([(p[0] - dx * big, p[1] - dy * big), (p[0] + dx * big, p[1] + dy * big),
                    (p[0] + dx * big + ex * big, p[1] + dy * big + ey * big),
                    (p[0] - dx * big + ex * big, p[1] - dy * big + ey * big)])


NOTCH_DEG = 40.0            # Kerbe der Schnittlinie: Richtungswechsel nach innen ab diesem Winkel (seit 1.9.5)


_NOTCH_MEMO = {}
_EDGE_MEMO = {}


def _wkey(*geoms):
    import hashlib
    h = hashlib.md5()
    for g in geoms:
        h.update(g.wkb if g is not None else b"-")
        h.update(b"|")
    return h.hexdigest()


def _notches(region):
    """Zwischengespeichert (1.16.24): dieselbe Schnittfläche wird je Objekt an der Kontur erneut gebraucht."""
    k = _wkey(region)
    hit = _NOTCH_MEMO.get(k)
    if hit is not None:
        return hit
    r = _notches_calc(region)
    if len(_NOTCH_MEMO) > 200:
        _NOTCH_MEMO.clear()
    _NOTCH_MEMO[k] = r
    return r


def _notches_calc(region):
    """Kerben der Schnittlinie (spitze Ecken, an denen die Außenseite einen Winkel unter 180° hat – z. B. wo zwei
    Bögen eines Logos zusammenstoßen): [(Ecke, Winkelhalbierende nach außen (Einheitsvektor), halber Winkel)]."""
    import math
    from shapely.geometry import Point
    out = []
    rings = []
    for poly in getattr(region, "geoms", [region]):
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        rings += [poly.exterior, *poly.interiors]
    for rg in rings:
        pts = list(rg.coords)[:-1]
        n = len(pts)
        if n < 3:
            continue
        cand = []
        for i in range(n):
            v = pts[i]
            # Nachbarn in mindestens 0,8 pt Abstand (dichte Polylinien aus Kurven)
            p = q = None
            for k in range(1, n):
                if math.dist(pts[(i - k) % n], v) >= 0.8:
                    p = pts[(i - k) % n]
                    break
            for k in range(1, n):
                if math.dist(pts[(i + k) % n], v) >= 0.8:
                    q = pts[(i + k) % n]
                    break
            if p is None or q is None:
                continue
            u1 = ((p[0] - v[0]) / math.dist(p, v), (p[1] - v[1]) / math.dist(p, v))
            u2 = ((q[0] - v[0]) / math.dist(q, v), (q[1] - v[1]) / math.dist(q, v))
            ang = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1])))
            if math.degrees(ang) > 180.0 - NOTCH_DEG:
                continue
            bx, by = u1[0] + u2[0], u1[1] + u2[1]
            bl = math.hypot(bx, by)
            if bl < 1e-9:
                continue
            bx, by = bx / bl, by / bl
            if region.contains(Point(v[0] + bx * 0.4, v[1] + by * 0.4)):
                continue                       # Winkel liegt innen: Ecke nach außen, keine Kerbe
            cand.append((ang, i, v, (bx, by)))
        # benachbarte Kandidaten einer Kerbe: der spitzeste zählt
        cand.sort()
        taken = []
        for ang, i, v, bis in cand:
            if any(math.dist(v, t[0]) < 1.5 for t in taken):
                continue
            taken.append((v, bis, ang / 2.0))
        out += taken
    return out


def _outward(region, mx, my, nx, ny):
    """Normale (nx, ny) an der Stelle (mx, my) nach außen drehen. Die Objektkante kann bis TOL innerhalb der Schnittlinie
    liegen (Kontur und Objekt nicht genau deckungsgleich, z. B. Schneidekontur der Datei 0,9 pt neben der Objektecke) –
    daher beide Seiten in TOL + 0,3 pt Abstand prüfen, erst bei unklarem Ergebnis der knappe Test wie bisher."""
    from shapely.geometry import Point
    d = TOL + 0.3
    inp = region.contains(Point(mx + nx * d, my + ny * d))
    inm = region.contains(Point(mx - nx * d, my - ny * d))
    if inp != inm:
        return (-nx, -ny) if inp else (nx, ny)
    if region.contains(Point(mx + nx * 0.3, my + ny * 0.3)):
        return -nx, -ny
    return nx, ny


def _edge_ext(g, region, ring, b):
    """Zwischengespeichert nach Inhalt (1.16.24): nach dem Verschieben eines anderen Objekts rechnet die Überfüllung
    nur die Objekte neu, deren Fläche oder Schnittlinie sich geändert hat."""
    k = (_wkey(g, region, ring), round(float(b), 6))
    if k in _EDGE_MEMO:
        return _EDGE_MEMO[k]
    r = _edge_ext_calc(g, region, ring, b)
    if len(_EDGE_MEMO) > 4000:
        _EDGE_MEMO.clear()
    _EDGE_MEMO[k] = r
    return r


def _edge_ext_calc(g, region, ring, b):
    """„Kanten verlängern“ für eine Objektfläche g: je Abschnitt des Umrisses, der auf der Schnittlinie liegt, werden die
    beiden angrenzenden Kanten in ihrer Richtung über die Schnittlinie hinaus weitergeführt (zu flache Kanten senkrecht).
    Liegt der ganze Umriss auf der Schnittlinie (z. B. Buchstabe mit Kontur ohne Abstand), rundum. Rückgabe: Fläche."""
    import math
    import shapely
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    out = []
    gap = []                    # Flächen von der Objektkante nach außen: ihr Teil innerhalb der Schnittlinie = Spalt
    # zwischen Objektkante und Kontur (bis TOL), der sonst weiß bliebe. Reichweite großzügig: die Kontur kann zwischen den
    # Ecken etwas weiter neben der Objektkante liegen (der Streifen `ring` begrenzt das Ergebnis ohnehin)
    reach = b + 3 * TOL
    region_b = region.boundary
    try:
        notches = _notches(region)
    except Exception:
        notches = []

    def notch_at(p):
        """Kerbe der Schnittlinie an Punkt p (bis 2 pt daneben: die Objektkante kann kurz vor der Kerbe von der
        Schnittlinie abgehen) oder None."""
        best = None
        for v, bis, half in notches:
            d = math.dist(v, p)
            if d <= 2.0 and (best is None or d < best[0]):
                best = (d, v, bis, half)
        return best
    try:
        import numpy as np
        cverts = np.asarray([c for ln in getattr(region_b, "geoms", [region_b]) for c in ln.coords], dtype=float)
    except Exception:
        cverts = []
    for poly in getattr(g, "geoms", [g]):
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        for ring_ in [poly.exterior, *poly.interiors]:
            pts = list(ring_.coords)[:-1]
            n = len(pts)
            if n < 3:
                continue
            on = list(shapely.dwithin(region_b, shapely.points(pts), TOL))
            # Punkt 257 (seit 1.15.18): liegen beide Enden einer Strecke auf der Schnittlinie, die Strecke selbst aber
            # nicht (z. B. dünne Linie quer über die ganze Seite: alle vier Ecken auf der Kontur), Zwischenpunkt
            # einfügen – sonst galt der ganze Umriss als „auf der Schnittlinie“ und wurde rundum gepuffert
            if any(on):
                mids = [((pts[i][0] + pts[(i + 1) % n][0]) / 2, (pts[i][1] + pts[(i + 1) % n][1]) / 2)
                        for i in range(n)]
                # Mitte weit neben der Linie (mehr als die Reichweite): kleine Abweichungen zwischen Objektkante und
                # Kontur (Colandis-Logo, 0,9 pt) zählen weiter als „auf der Linie“
                mon = list(shapely.dwithin(region_b, shapely.points(mids), reach))
                if any(on[i] and on[(i + 1) % n] and not mon[i] for i in range(n)):
                    npts, non = [], []
                    for i in range(n):
                        npts.append(pts[i])
                        non.append(on[i])
                        if on[i] and on[(i + 1) % n] and not mon[i]:
                            npts.append(mids[i])
                            non.append(False)
                    pts, on, n = npts, non, len(npts)
            if all(on):
                out.append(Polygon(pts).buffer(reach, join_style="mitre", mitre_limit=4.0)
                           if ring_ is poly.exterior else LineString(pts + [pts[0]]).buffer(reach, join_style="mitre"))
                continue
            if not any(on):
                continue
            start = next(i for i in range(n) if not on[i])          # bei einem Punkt außerhalb beginnen
            k = 0
            while k < n:
                i = (start + k) % n
                if not on[i]:
                    k += 1
                    continue
                run = []
                while k < n and on[(start + k) % n]:
                    run.append((start + k) % n)
                    k += 1
                if len(run) < 2:
                    continue
                rl = LineString([pts[j] for j in run])
                # Kurze Abschnitte (seit 1.15.18, Punkt 257): das Ende einer dünnen Linie bzw. eines schmalen Objekts
                # auf der Schnittlinie (z. B. 1 pt starke Trennlinie bis zur Seitenkante) ist kürzer als MIN_EDGE. Bis
                # 1.15.17 wurde er übersprungen; das Objekt galt über seine Seitenkanten im Toleranzband trotzdem als
                # „an der Kontur“ und bekam als Rückfall die Fläche rundum gepuffert – ein Klotz von Linienbreite +
                # 2 × Überfüllung. Jetzt werden auch kurze Abschnitte in Kantenrichtung verlängert.
                if rl.length < 0.05:
                    continue
                # an Ecken der Schnittlinie (Richtungswechsel > CORNER_DEG) teilen: jeder gerade Abschnitt bekommt seine
                # eigene Richtung nach außen – ein Objekt, dessen Umriss um eine Ecke der Kontur läuft, wird so in beide
                # Richtungen verlängert
                subs, cur = [], [run[0]]
                for q in range(1, len(run)):
                    cur.append(run[q])
                    if q < len(run) - 1:
                        p0, p1, p2 = pts[run[q - 1]], pts[run[q]], pts[run[q + 1]]
                        a1 = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                        a2 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
                        turn = abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi)
                        if math.degrees(turn) > CORNER_DEG and math.dist(p0, p1) > 0.5 and math.dist(p1, p2) > 0.5:
                            subs.append(cur)
                            cur = [run[q]]
                subs.append(cur)
                for sr in subs:
                    pa, pb = pts[sr[0]], pts[sr[-1]]
                    prev, nxt = pts[(sr[0] - 1) % n], pts[(sr[-1] + 1) % n]
                    sl = LineString([pts[j] for j in sr])
                    tx, ty = pb[0] - pa[0], pb[1] - pa[1]
                    tl = math.hypot(tx, ty) or 1.0
                    nx, ny = -ty / tl, tx / tl                       # Normale der Sehne – nach außen drehen
                    mid = sl.interpolate(0.5, normalized=True)
                    nx, ny = _outward(region, mid.x, mid.y, nx, ny)

                    def direction(p_on, p_in, nx=nx, ny=ny):
                        dx, dy = p_on[0] - p_in[0], p_on[1] - p_in[1]
                        dl = math.hypot(dx, dy)
                        if dl < 1e-9:
                            return nx, ny, reach
                        dx, dy = dx / dl, dy / dl
                        s = dx * nx + dy * ny
                        if s < MIN_SIN:
                            return nx, ny, reach
                        return dx, dy, min(reach / s, 4 * reach)
                    # an einer Ecke der Kontur (Teilungspunkt) senkrecht – die Gehrungsecke unten füllt den Winkel
                    ax, ay, la = direction(pa, prev) if sr[0] == run[0] else (nx, ny, reach)
                    bx, by, lb = direction(pb, nxt) if sr[-1] == run[-1] else (nx, ny, reach)
                    # Ende in einer Kerbe der Schnittlinie (z. B. zwei Bögen stoßen spitz zusammen, seit 1.9.5): Grenze
                    # ist die Winkelhalbierende der Kerbe – die Überfüllungen beider Seiten treffen sich dort lückenlos
                    ca, cb = pa, pb
                    nt = notch_at(pa)
                    if nt is not None:
                        _d, ca, (ax, ay), half = nt
                        la = min(reach / max(math.sin(half), 1e-3), 4 * reach)
                    nt = notch_at(pb)
                    if nt is not None:
                        _d, cb, (bx, by), half = nt
                        lb = min(reach / max(math.sin(half), 1e-3), 4 * reach)
                    # Enden je für sich (seit 1.15.6, 221): Keil zwischen Kantenverlängerung und örtlicher Normale.
                    # Bis 1.15.5 ein Vieleck aus allen Punkten des Abschnitts und den beiden Endpunkten – bei langen,
                    # gebogenen Abschnitten (z. B. Kante + runde Spitze) spannte die Sehne eine Fläche weit über den
                    # Nachbarn auf (langes Parallelogramm an der Schnittlinie)
                    def end_wedge(c0, p_end, p_nb, ux, uy, ln):
                        ex, ey = p_end[0] - p_nb[0], p_end[1] - p_nb[1]
                        el = math.hypot(ex, ey)
                        if el < 1e-9:
                            return None
                        mx, my = _outward(region, p_end[0], p_end[1], -ey / el, ex / el)
                        tri = [c0, (c0[0] + ux * ln, c0[1] + uy * ln), (p_end[0] + mx * reach, p_end[1] + my * reach)]
                        try:
                            return Polygon(tri + ([p_end] if p_end != c0 else [])).buffer(0)
                        except Exception:
                            return None
                    wa = end_wedge(ca, pa, pts[sr[1]] if len(sr) > 1 else pa, ax, ay, la)
                    wb = end_wedge(cb, pb, pts[sr[-2]] if len(sr) > 1 else pb, bx, by, lb)
                    quad = unary_union([w for w in (wa, wb) if w is not None and not w.is_empty]) \
                        if (wa is not None or wb is not None) else Polygon()
                    if not quad.is_empty:
                        gap.append(quad)
                    band = sl.buffer(reach, cap_style="flat", join_style="mitre", mitre_limit=4.0)
                    try:                                # Spalt Objektkante – Kontur innen entlang des Abschnitts
                        gap.append(Polygon([pts[j] for j in sr] + [(cb[0] + bx * lb, cb[1] + by * lb),
                                                                   (ca[0] + ax * la, ca[1] + ay * la)]).buffer(0)
                                   .intersection(band))
                    except Exception:
                        pass
                    shape = unary_union([quad, band])
                    # Begrenzung an beiden Enden: Halbebene auf der Seite des Abschnitts (Mitte seiner Punkte). Ragt der
                    # Abschnitt selbst über die Grenzlinie hinaus (Bogen, der breiter ist als sein Ansatz, z. B. runde
                    # Kreuzspitze), entfällt die Begrenzung an diesem Ende – sonst bliebe der Bogen ohne Überfüllung
                    sp = [pts[j] for j in sr]
                    cen = (sum(p[0] for p in sp) / len(sp), sum(p[1] for p in sp) / len(sp))
                    for c0, ux, uy in ((ca, ax, ay), (cb, bx, by)):
                        ex, ey = -uy, ux
                        sgn = 1.0 if (cen[0] - c0[0]) * ex + (cen[1] - c0[1]) * ey >= 0 else -1.0
                        if min(sgn * ((p[0] - c0[0]) * ex + (p[1] - c0[1]) * ey) for p in sp) < -(TOL + 0.3):
                            continue
                        try:
                            shape = shape.intersection(_half(c0, ux, uy, cen, reach, sl.length))
                        except Exception:
                            pass
                    if not shape.is_empty:
                        out.append(shape)
            # Ecken der Schnittlinie, an denen der Umriss auf der Kontur um die Ecke läuft: Gehrungsecke zwischen den
            # Verlängerungen der beiden Seiten (sonst bliebe dort ein weißer Keil)
            for i in range(n):
                if not (on[i] and on[i - 1] and on[(i + 1) % n]):
                    continue
                p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
                if math.dist(p0, p1) < 0.5 or math.dist(p1, p2) < 0.5:
                    continue
                a1 = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                a2 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
                if math.degrees(abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi)) <= CORNER_DEG:
                    continue
                nrm = []
                for q0, q1 in ((p0, p1), (p1, p2)):
                    dx, dy = q1[0] - q0[0], q1[1] - q0[1]
                    dl = math.hypot(dx, dy)
                    nx, ny = -dy / dl, dx / dl
                    mx, my = (q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2
                    nrm.append(_outward(region, mx, my, nx, ny))
                (ax, ay), (bx, by) = nrm
                c = ax * bx + ay * by
                if c < -0.8:
                    continue                                  # sehr spitze Ecke: Gehrung wäre zu lang
                rw = reach + TOL                              # Objektecke darf bis TOL neben der Konturecke liegen
                k = rw / (1.0 + c)
                tips = [p1]
                if len(cverts):                                # Ecke der Kontur daneben (z. B. 0,9 pt): auch dort
                    import numpy as np
                    dd = np.hypot(cverts[:, 0] - p1[0], cverts[:, 1] - p1[1])
                    j = int(np.argmin(dd))
                    if 1e-6 < dd[j] <= 2.0:
                        tips.append((float(cverts[j, 0]), float(cverts[j, 1])))
                wedge = unary_union([Polygon([q, (q[0] + ax * rw, q[1] + ay * rw),
                                              (q[0] + (ax + bx) * k, q[1] + (ay + by) * k),
                                              (q[0] + bx * rw, q[1] + by * rw)]).buffer(0) for q in tips])
                if not wedge.is_empty:
                    out.append(wedge)
                    gap.append(wedge)
    if not out:
        return None
    try:
        res = unary_union(out).intersection(ring)
    except Exception:
        return None
    if gap:
        try:
            zone = region_b.buffer(TOL + 0.3).intersection(region)
            res = res.union(unary_union(gap).intersection(zone))
        except Exception:
            pass
    return res


def _icc_lookup(pdf):
    """ICC-Profile der Zieldatei: {(N, Länge, Daten): Stream} – ein kopierter ICC-Farbraum der aufbereiteten Seite
    wird wieder auf das Profil der Quelle gelegt (gleiche Objektnummer = gleicher Farbschlüssel für die Farbregeln)."""
    out = {}
    for obj in pdf.objects:
        try:
            if isinstance(obj, pikepdf.Array) and len(obj) >= 2 and str(obj[0]) == "/ICCBased":
                st = obj[1]
                data = bytes(st.read_raw_bytes())
                out.setdefault((int(st.get("/N", 0)), len(data), data), st)
        except Exception:
            continue
    return out


IMG_MAX_PIXELS = 150e6       # größere erweiterte Bilder werden nicht erzeugt
IMG_EDGE, IMG_MIRROR = "edges", "mirror"
_PLAIN_FILTERS = {"/FlateDecode", "/LZWDecode", "/ASCII85Decode", "/ASCIIHexDecode", "/RunLengthDecode"}


def _image_pixels(x, w, h):
    """Bilddaten als uint8-Array (h, w, n) wie im PDF gespeichert (vor /Decode) oder None."""
    import io
    import numpy as np
    flt = x.get("/Filter")
    flts = [str(f) for f in flt] if isinstance(flt, pikepdf.Array) else ([str(flt)] if flt is not None else [])
    if flts and flts[-1] == "/DCTDecode" and all(f in _PLAIN_FILTERS for f in flts[:-1]):
        from PIL import Image
        raw = bytes(x.read_raw_bytes()) if len(flts) == 1 else None
        if raw is None:
            return None
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            a = np.asarray(im)
            if im.mode == "CMYK":
                from .imagedoc import _jpeg_adobe
                if _jpeg_adobe(raw):
                    a = 255 - a        # Pillow kehrt Adobe-CMYK beim Lesen um – zurück auf die gespeicherten Werte
    elif flts == ["/JPXDecode"]:                # JPEG 2000 (seit 1.9.11)
        from . import upscale
        inf = upscale.Info(x)
        if not inf.ok:
            return None
        a = upscale.read_pixels(x, inf)
        if a.dtype != np.uint8:
            a = (a >> 8).astype(np.uint8)
    elif all(f in _PLAIN_FILTERS for f in flts):
        data = bytes(x.read_bytes())
        if not data or len(data) % (w * h):
            return None
        a = np.frombuffer(data, dtype=np.uint8).reshape(h, w, len(data) // (w * h))
    else:
        return None
    if a.ndim == 2:
        a = a[..., None]
    if a.shape[0] != h or a.shape[1] != w:
        return None
    return a


def _copy_space(pdf, cs, icc_cache):
    """Farbraum eines Bildes der aufbereiteten Seite in die Zieldatei übernehmen (ICC-Profil der Quelle
    wiederverwenden wie bei den Vektorfarben)."""
    if isinstance(cs, pikepdf.Name):
        return cs
    if isinstance(cs, pikepdf.Array) and len(cs) >= 2 and str(cs[0]) == "/ICCBased":
        if "icc" not in icc_cache:
            icc_cache["icc"] = _icc_lookup(pdf)
        data = bytes(cs[1].read_raw_bytes())
        st = icc_cache["icc"].get((int(cs[1].get("/N", 0)), len(data), data))
        if st is not None:
            return pdf.make_indirect(pikepdf.Array([pikepdf.Name("/ICCBased"), st]))
    if not cs.is_indirect:
        cs = icc_cache["one"].make_indirect(cs)
    return pdf.copy_foreign(cs)


SHADE_DPI = 300             # Auflösung, wenn ein Verlauf für die Überfüllung gerastert werden muss (Netz-Verläufe)


def _shade_ext(pdf, page_res, src_res, o, ext, img_mode, cache, nr):
    """Überfüllung für einen Verlauf (sh, seit 1.8.42): lineare/radiale Verläufe (Typ 2/3) werden als Vektor weitergeführt –
    derselbe Verlauf (mit „Extend“) noch einmal, beschnitten auf die Verlängerungsfläche. Andere Verlaufsarten werden im
    Bereich des Objekts gerastert (CMYK, SHADE_DPI) und wie ein Bild verlängert. Rückgabe (Befehle, nr) oder None."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    shd = src_res.get("/Shading") if isinstance(src_res, pikepdf.Dictionary) else None
    sh = shd.get(o.xname) if isinstance(shd, pikepdf.Dictionary) and o.xname else None
    if sh is None:
        return None
    try:
        stype = int(sh.get("/ShadingType", 0))
    except Exception:
        stype = 0
    one = cache.get("one")
    tsd = page_res.get("/Shading")
    if not isinstance(tsd, pikepdf.Dictionary):
        tsd = pikepdf.Dictionary()
        page_res["/Shading"] = tsd
    if stype in (2, 3):
        try:
            if not sh.is_indirect:
                sh = one.make_indirect(sh)
            cp = pdf.copy_foreign(sh)
            cp["/Extend"] = pikepdf.Array([True, True])     # über die Enden hinaus mit der Endfarbe
            if "/BBox" in cp:
                del cp["/BBox"]
        except Exception:
            return None
        k = nr
        while f"/PVBlSh{k}" in tsd:
            k += 1
        tsd[f"/PVBlSh{k}"] = cp
        clip, n = objsel.geom_ops(ext, fill=True, smooth=False)
        if not n:
            return None
        clip = clip[:-1] + [CSI([], OP("W")), CSI([], OP("n"))]
        ops = ([CSI([], OP("q"))] + clip + [CSI([round(float(v), 6) for v in o.ctm], OP("cm")),
               CSI([pikepdf.Name(f"/PVBlSh{k}")], OP("sh")), CSI([], OP("Q"))])
        return ops, k
    # Rückfall: Verlauf im Bereich des Objekts als CMYK-Bild rastern und wie ein Bild verlängern
    try:
        import pymupdf
        import zlib
        b = o.geom.bounds
        w_pt, h_pt = b[2] - b[0], b[3] - b[1]
        if w_pt <= 0 or h_pt <= 0:
            return None
        tmp = pikepdf.new()
        s2 = tmp.copy_foreign(sh if sh.is_indirect else one.make_indirect(sh))
        cm = o.ctm
        c = (f"q 1 0 0 1 {-b[0]} {-b[1]} cm {cm[0]} {cm[1]} {cm[2]} {cm[3]} {cm[4]} {cm[5]} cm /S sh Q").encode()
        tmp.pages.append(pikepdf.Page(pikepdf.Dictionary(Type=pikepdf.Name.Page, MediaBox=[0, 0, w_pt, h_pt],
                                                         Resources=pikepdf.Dictionary(
                                                             Shading=pikepdf.Dictionary(S=s2)),
                                                         Contents=tmp.make_stream(c))))
        import io
        bio = io.BytesIO()
        tmp.save(bio)
        z = SHADE_DPI / 72.0
        while w_pt * h_pt * z * z > 40e6 and z > 0.5:
            z *= 0.7
        d = pymupdf.open("pdf", bio.getvalue())
        ncomp = 4                                       # Farbraum des Verlaufs beibehalten (Grau/RGB/sonst CMYK)
        try:
            csx = sh.get("/ColorSpace")
            fam = str(csx[0]) if isinstance(csx, pikepdf.Array) else str(csx)
            if fam in ("/DeviceRGB", "/CalRGB"):
                ncomp = 3
            elif fam in ("/DeviceGray", "/CalGray"):
                ncomp = 1
            elif fam == "/ICCBased":
                ncomp = int(csx[1].get("/N", 4))
        except Exception:
            ncomp = 4
        cspix = {1: pymupdf.csGRAY, 3: pymupdf.csRGB}.get(ncomp, pymupdf.csCMYK)
        pix = d[0].get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=cspix, alpha=False)
        import numpy as np
        arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride // pix.n if pix.stride else pix.w,
                                                           pix.n)[:, :pix.w, :pix.n]
        cut = 2 if min(pix.w, pix.h) > 12 else 0      # äußerste Pixel nur teilweise gedeckt: weglassen
        if cut:
            arr = arr[cut:-cut, cut:-cut]
            px = 72.0 / (z * 72.0)
            b = (b[0] + cut * px, b[1] + cut * px, b[2] - cut * px, b[3] - cut * px)
            w_pt, h_pt = b[2] - b[0], b[3] - b[1]
        hh, ww = arr.shape[:2]
        img = pdf.make_stream(zlib.compress(np.ascontiguousarray(arr).tobytes()))
        img.Type, img.Subtype = pikepdf.Name.XObject, pikepdf.Name.Image
        img.Width, img.Height, img.BitsPerComponent = ww, hh, 8
        img.ColorSpace = {1: pikepdf.Name.DeviceGray, 3: pikepdf.Name.DeviceRGB}.get(ncomp, pikepdf.Name.DeviceCMYK)
        img.Filter = pikepdf.Name.FlateDecode
        d.close()
    except Exception:
        return None
    return _image_ext(pdf, page_res, img, [w_pt, 0, 0, h_pt, b[0], b[1]], ext, img_mode, cache, nr)


_ALPHA_GEOM = {}


SAUM_THR = 0.02         # 339: äußerster Saum eines freigestellten Bildes (Deckung ab 2 %)
SAUM_MAX = 15.0         # 339: höchstens so weit (pt) darf die Kontur außerhalb der deckenden Fläche liegen


HYB_OVERLAP = 0.3       # 342: gerasterter Teil reicht so weit (pt) unter die Bild-Überfüllung (keine Haarfuge)


def _hybrid_ops(src_path, index, regions, bleed_mm, pdf, page_res, mode, recolor, img_mode, counts, forbid, region,
                ring, b, po, ashape, ebuf):
    """342: Überfüllung je Abschnitt – zuerst die freigestellten Bilder an der Kontur über ihre Transparenz
    (Vektorweg nur für sie), dann der übrige Streifen gerastert ohne deren Bereich; die Bild-Überfüllung liegt oben.
    None, wenn außerhalb der Bilder kein anderes Objekt an der Kontur liegt (dann ganz Vektor wie bisher)."""
    ca = {}
    ops_v, n_v = page_ops(src_path, index, regions, bleed_mm, pdf, page_res, mode, recolor, img_mode, ca, forbid,
                          _only_alpha=True)
    aext = ca.get("_aext")
    if not n_v or aext is None or aext.is_empty:
        return None
    # liegt außerhalb der Bild-Überfüllung noch ein anderes Objekt an der Kontur?
    rest_edge = ebuf.difference(aext.buffer(1.0))
    other = False
    for o in po.objs:
        if o.idx in ashape or o.geom is None or not getattr(o, "visible", True) or _is_finish(o):
            continue
        if objsel.is_cut_obj(o) and not o.fills:
            continue
        try:
            if not o.geom.intersects(rest_edge):
                continue
            gi = o.geom.intersection(region)
            if not gi.is_empty and gi.boundary.intersection(rest_edge).length >= MIN_EDGE:
                other = True
                break
        except Exception:
            continue
    if not other:
        return None
    cr = {}
    r = raster_ops(src_path, index, region, ring, b, pdf, page_res, img_mode, cr,
                   omit=aext.buffer(-HYB_OVERLAP) if HYB_OVERLAP > 0 else aext)
    if r is None or not r[1]:
        return None
    ops_r, n_r = r
    if counts is not None:
        counts["img"] = int(cr.get("img", 0)) + int(ca.get("img", 0))
        counts["raster"] = cr.get("raster", True)
        bs = [v for v in (cr.get("bounds"), ca.get("bounds")) if v]
        if bs:
            counts["bounds"] = (min(v[0] for v in bs), min(v[1] for v in bs), max(v[2] for v in bs),
                                max(v[3] for v in bs))
    return list(ops_r) + list(ops_v), n_r + n_v


def _alpha_shapes(src_path, index, po, near):
    """1.16.29: freigestellte Bilder, deren Rechteck `near` schneidet → {Objekt: (Umriss 50 %, Saum-Umriss)} (je None,
    wenn nicht bestimmbar – dann bleibt das Objekt draußen und zählt wie bisher mit seinem Rechteck)."""
    cand = [o for o in po.objs if o.kind == "image" and (o.imginfo or {}).get("alpha") and getattr(o, "visible", True)
            and o.geom is not None and o.xname and o.ctm and o.geom.intersects(near)]
    out = {}
    if not cand:
        return out
    asrc = aone = None
    try:
        asrc, aone = objsel.prepared_page(src_path, index)[:2]
        ares = corel._page_resources(aone.pages[0].obj)
        axd = ares.get("/XObject") if isinstance(ares, pikepdf.Dictionary) else None
        for o in cand:
            x = axd.get(o.xname) if isinstance(axd, pikepdf.Dictionary) else None
            if x is None:
                continue
            g = alpha_geom(src_path, index, o, x)
            gs = alpha_geom(src_path, index, o, x, SAUM_THR)
            if g is None and gs is None:
                continue
            from shapely.geometry import Polygon
            out[o.idx] = (g if g is not None else Polygon(), gs if gs is not None else g)
    except Exception:
        return {}
    finally:
        for p_ in (aone, asrc):
            try:
                if p_ is not None:
                    p_.close()
            except Exception:
                pass
    return out


def _saum_gap(region, gs, g):
    """339: wie weit die Schnittlinie dort, wo sie im Saum gs des Bildes liegt, außerhalb der deckenden Fläche g liegt
    (pt, größter Abstand; None = zu weit bzw. keine deckende Fläche)."""
    from shapely.geometry import Point
    if g is None or g.is_empty:
        return None
    seg = region.boundary.intersection(gs.buffer(TOL))
    pts = []
    for part in getattr(seg, "geoms", [seg]):
        if part.is_empty:
            continue
        try:
            n = max(2, int(part.length / 2.0))
            pts.extend(part.interpolate(k / float(n - 1), normalized=True) for k in range(n))
        except Exception:
            continue
    if not pts:
        return None
    d = sorted(g.distance(Point(p.x, p.y)) for p in pts)
    gap = d[min(len(d) - 1, int(len(d) * 0.98))]    # Ausreißer (Spitzen, Fühler) nicht maßgebend
    return gap if gap <= SAUM_MAX else None


def alpha_geom(src_path, index, o, x, thr=0.5):
    """Umriss der deckenden Fläche eines freigestellten Bildes (PDF-Koordinaten) – je Datei/Seite/Objekt gemerkt.
    thr: Schwelle der Deckung (339: SAUM_THR für den äußersten, fast durchsichtigen Saum)."""
    import hashlib
    key = None
    try:                                    # 1.16.24: nach Inhalt (Maske, Platzierung, Beschneidung) statt Datei/mtime –
        sm = x.get("/SMask")                # nach Bearbeitungen anderer Objekte entsteht eine neue Seitenfassung
        if isinstance(sm, pikepdf.Stream):
            key = (hashlib.md5(sm.read_raw_bytes()).hexdigest(), int(sm.get("/Width", 0)), int(sm.get("/Height", 0)),
                   tuple(round(float(v), 4) for v in (o.ctm or ())),
                   hashlib.md5(o.geom.wkb).hexdigest() if o.geom is not None else None, float(thr))
    except Exception:
        key = None
    if key is None:
        import os
        try:
            st = os.stat(src_path)
            key = (src_path, st.st_mtime, st.st_size, index, o.idx, float(thr))
        except OSError:
            key = (src_path, index, o.idx, float(thr))
    if key in _ALPHA_GEOM:
        return _ALPHA_GEOM[key]
    g = None
    try:
        from . import imgedit
        a = imgedit.alpha_of(x)
        if a is not None:
            g = imgedit.contour_geom(a, o.ctm, float(thr), 0.05, 1, clip=o.geom, maxdim=2000)
    except Exception:
        g = None
    if len(_ALPHA_GEOM) > 64:
        _ALPHA_GEOM.clear()
    _ALPHA_GEOM[key] = g
    return g


def _grow_colors(big, filled, region, steps):
    """Farben in die Fläche `region` (bool) wachsen lassen: je Schritt bekommt jeder noch leere Pixel mit gefüllten
    Nachbarn (8er-Nachbarschaft) deren Mittel. big (h, w, n) uint8 wird geändert; Rückgabe: gefüllte Pixel (bool)."""
    import numpy as np
    h, w, n = big.shape
    flat = big.reshape(-1, n)
    fill = filled.copy().ravel()
    rr, cc = np.nonzero(region & ~filled)
    dr = np.array([-1, -1, -1, 0, 0, 1, 1, 1])
    dc = np.array([-1, 0, 1, -1, 1, -1, 0, 1])
    for _ in range(int(steps)):
        if not len(rr):
            break
        nr_, nc_ = rr[:, None] + dr[None, :], cc[:, None] + dc[None, :]
        valid = (nr_ >= 0) & (nr_ < h) & (nc_ >= 0) & (nc_ < w)
        nb = np.where(valid, nr_ * w + nc_, 0)
        ok = valid & fill[nb]
        cnt = ok.sum(axis=1)
        new = cnt > 0
        if not new.any():
            break
        nbn, okn = nb[new], ok[new]
        sm = (flat[nbn].astype(np.float32) * okn[..., None]).sum(axis=1)
        idx = rr[new] * w + cc[new]
        flat[idx] = np.clip(np.rint(sm / cnt[new][:, None]), 0, 255).astype(np.uint8)
        fill[idx] = True
        rr, cc = rr[~new], cc[~new]
    return fill.reshape(h, w)


_IMGX = {}


def _imgx_key(x, ctm, ext, img_mode, grow, mix=False):
    import hashlib
    try:
        h = hashlib.md5(x.read_raw_bytes())
        sm = x.get("/SMask")
        if isinstance(sm, pikepdf.Stream):
            h.update(b"|sm|")
            h.update(sm.read_raw_bytes())
        for k in ("/Width", "/Height", "/BitsPerComponent", "/Decode", "/Filter"):
            h.update(repr(x.get(k)).encode())
        return (h.hexdigest(), tuple(round(float(v), 6) for v in ctm), _wkey(ext), img_mode, int(grow or 0),
                bool(mix))
    except Exception:
        return None


def _image_ext(pdf, page_res, x, ctm, ext, img_mode, icc_cache, nr, grow=0, mix=False):
    """Zwischengespeichert nach Inhalt (1.16.24): das erweiterte Bild hängt nur vom Bild, seiner Platzierung, der
    Überfüllungsfläche und dem Verfahren ab – nach dem Verschieben anderer Objekte wird es nicht neu gerechnet."""
    key = _imgx_key(x, ctm, ext, img_mode, grow, mix)
    hit = _IMGX.get(key) if key is not None else None
    if hit is not None:
        try:
            return _imgx_rebuild(pdf, page_res, x, hit, ext, icc_cache, nr)
        except Exception:
            pass
    r = _image_ext_calc(pdf, page_res, x, ctm, ext, img_mode, icc_cache, nr, grow, mix)
    if r is not None and key is not None:
        try:
            out, k = r
            st = page_res["/XObject"][f"/PVBlImg{k}"]
            sm = st.get("/SMask")
            cm = next(list(i.operands) for i in out if str(i.operator) == "cm")
            ent = {"data": st.read_raw_bytes(), "w": int(st.Width), "h": int(st.Height),
                   "cs_name": str(st.ColorSpace) if isinstance(st.ColorSpace, pikepdf.Name) else None,
                   "sm": (sm.read_raw_bytes(), sm.get("/Decode")) if isinstance(sm, pikepdf.Stream) else None,
                   "cm": [float(v) for v in cm]}
            if len(_IMGX) > 16:
                _IMGX.clear()
            _IMGX[key] = ent
        except Exception:
            pass
    return r


def _imgx_rebuild(pdf, page_res, x, ent, ext, icc_cache, nr):
    """Gemerktes erweitertes Bild in die neue Seitenfassung schreiben (wie in _image_ext_calc)."""
    st = pikepdf.Stream(pdf, ent["data"])
    st["/Type"] = pikepdf.Name.XObject
    st["/Subtype"] = pikepdf.Name.Image
    st["/Width"] = ent["w"]
    st["/Height"] = ent["h"]
    st["/BitsPerComponent"] = 8
    st["/Filter"] = pikepdf.Name.FlateDecode
    cs0 = x.get("/ColorSpace")
    if cs0 is None:
        cs0 = pikepdf.Name(ent["cs_name"] or "/DeviceRGB")
    st["/ColorSpace"] = _copy_space(pdf, cs0, icc_cache)
    for k in ("/Decode", "/Interpolate", "/Intent", "/Mask"):
        if k in x:
            v = x.get(k)
            if isinstance(v, (pikepdf.Array, pikepdf.Dictionary)):
                v = pdf.copy_foreign(v if v.is_indirect else icc_cache["one"].make_indirect(v))
            st[k] = v
    if ent["sm"] is not None:
        data, dec = ent["sm"]
        ms = pikepdf.Stream(pdf, data)
        ms["/Type"] = pikepdf.Name.XObject
        ms["/Subtype"] = pikepdf.Name.Image
        ms["/Width"] = ent["w"]
        ms["/Height"] = ent["h"]
        ms["/BitsPerComponent"] = 8
        ms["/ColorSpace"] = pikepdf.Name.DeviceGray
        ms["/Filter"] = pikepdf.Name.FlateDecode
        if dec is not None:
            ms["/Decode"] = pikepdf.Array([float(v) for v in dec])
        st["/SMask"] = ms
    xod = page_res.get("/XObject")
    if not isinstance(xod, pikepdf.Dictionary):
        xod = pikepdf.Dictionary()
        page_res["/XObject"] = xod
    k = nr
    while f"/PVBlImg{k}" in xod:
        k += 1
    name = pikepdf.Name(f"/PVBlImg{k}")
    xod[name] = pdf.make_indirect(st)
    ops, nsub = objsel.geom_ops(ext, fill=True, smooth=False)
    if not nsub:
        return None
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out = [CSI([], OP("q"))] + ops[:-1] + [CSI([], OP("W")), CSI([], OP("n")),
                                           CSI([round(v, 6) for v in ent["cm"]], OP("cm")), CSI([name], OP("Do")),
                                           CSI([], OP("Q"))]
    return out, k


def _image_ext_calc(pdf, page_res, x, ctm, ext, img_mode, icc_cache, nr, grow=0, mix=False):
    """Erweitertes Bild für die Überfüllungsfläche ext: Befehle `q Clip cm Do Q` oder None. grow > 0: freigestelltes
    Bild – Farben bis zu so vielen Pixeln von der deckenden Fläche in den transparenten Bereich wachsen lassen.
    mix (339, Kontur im weichen Saum): die halbtransparenten Pixel werden mit ihrer Deckung über die gewachsenen Farben
    gelegt (wie über einem farbigen statt weißen Untergrund) statt ersetzt."""
    import math
    import zlib
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    from shapely import affinity
    if bool(x.get("/ImageMask", False)) or isinstance(x.get("/Mask"), pikepdf.Stream):
        return None
    jpx = str(x.get("/Filter", "")) == "/JPXDecode"
    if int(x.get("/BitsPerComponent", 8)) != 8 and not jpx:
        return None
    w, h = int(x.get("/Width", 0)), int(x.get("/Height", 0))
    if w < 1 or h < 1:
        return None
    a, b_, c, d, e, f = [float(v) for v in ctm]
    det = a * d - b_ * c
    if abs(det) < 1e-12:
        return None
    inv = [d / det, -b_ / det, -c / det, a / det, (c * f - d * e) / det, (b_ * e - a * f) / det]
    # Seitenkoordinaten -> Pixel (x nach rechts, y nach unten; Pixel 0 = oberste Bildzeile)
    gpx = affinity.affine_transform(ext, [inv[0] * w, inv[2] * w, -inv[1] * h, -inv[3] * h,
                                          inv[4] * w, (1.0 - inv[5]) * h])
    if gpx.is_empty:
        return None
    x0, y0, x1, y1 = gpx.bounds
    pl, pr = max(0, math.ceil(-x0) + 2), max(0, math.ceil(x1 - w) + 2)
    pt, pb = max(0, math.ceil(-y0) + 2), max(0, math.ceil(y1 - h) + 2)
    nw, nh = w + pl + pr, h + pt + pb
    if nw * nh > IMG_MAX_PIXELS:
        return None
    arr = _image_pixels(x, w, h)
    if arr is None:
        return None
    padmode = "symmetric" if img_mode == IMG_MIRROR else "edge"
    big = np.pad(arr, ((pt, pb), (pl, pr), (0, 0)), mode=padmode)
    # nur die Pixel im Bereich der Überfüllung behalten (+2 px), der Rest bleibt leer
    msk = Image.new("L", (nw, nh), 0)
    dr = ImageDraw.Draw(msk)
    g2 = affinity.translate(gpx, pl, pt)
    for poly in getattr(g2, "geoms", [g2]):
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        dr.polygon([tuple(p) for p in poly.exterior.coords], fill=255)
        for hole in poly.interiors:
            dr.polygon([tuple(p) for p in hole.coords], fill=0)
    keep = np.asarray(msk) > 0
    for _d in range(2):                   # 2 px erweitern (wie MaxFilter(5), aber schneller)
        q = np.pad(keep, 1)
        keep = (q[1:-1, 1:-1] | q[:-2, 1:-1] | q[2:, 1:-1] | q[1:-1, :-2] | q[1:-1, 2:]
                | q[:-2, :-2] | q[:-2, 2:] | q[2:, :-2] | q[2:, 2:])
    if not keep.any():
        return None
    big[~keep] = 0
    # 1.16.31: nur den genutzten Ausschnitt schreiben (bisher das ganze, fast leere Bild in Originalgröße –
    # Ghostscript 10.08 zeigte dort Pixelrauschen); Bildlage über pl/pb des Ausschnitts
    rr_, cc_ = np.nonzero(keep.any(axis=1))[0], np.nonzero(keep.any(axis=0))[0]
    r0, r1, c0, c1 = int(rr_[0]), int(rr_[-1]) + 1, int(cc_[0]), int(cc_[-1]) + 1
    cr = (slice(r0, r1), slice(c0, c1))
    cw, ch = c1 - c0, r1 - r0
    st = pikepdf.Stream(pdf, zlib.compress(np.ascontiguousarray(big[cr]).tobytes(), 6))
    st["/Type"] = pikepdf.Name.XObject
    st["/Subtype"] = pikepdf.Name.Image
    st["/Width"] = cw
    st["/Height"] = ch
    st["/BitsPerComponent"] = 8
    st["/Filter"] = pikepdf.Name.FlateDecode
    cs0 = x.get("/ColorSpace")
    if cs0 is None:                       # JPEG 2000: Farbraum aus dem Bildstrom
        cs0 = pikepdf.Name({1: "/DeviceGray", 4: "/DeviceCMYK"}.get(arr.shape[2], "/DeviceRGB"))
    st["/ColorSpace"] = _copy_space(pdf, cs0, icc_cache)
    for k in ("/Decode", "/Interpolate", "/Intent", "/Mask"):
        if k in x:
            v = x.get(k)
            if isinstance(v, (pikepdf.Array, pikepdf.Dictionary)):
                v = pdf.copy_foreign(v if v.is_indirect else icc_cache["one"].make_indirect(v))
            st[k] = v
    sm = x.get("/SMask")
    if isinstance(sm, pikepdf.Stream):
        try:
            sa = _image_pixels(sm, int(sm.get("/Width", 0)), int(sm.get("/Height", 0)))
            if sa is not None and sa.shape[:2] == (h, w) and int(sm.get("/BitsPerComponent", 8)) == 8:
                sb = np.pad(sa[..., :1], ((pt, pb), (pl, pr), (0, 0)), mode="edge" if grow else padmode)
                if grow:
                    # Farben der deckenden Pixel nach außen wachsen lassen (Ausgangspixel aus der Originalkopie)
                    full = np.pad(arr, ((pt, pb), (pl, pr), (0, 0)), mode="edge")
                    inv = "/Decode" in sm and float(sm.get("/Decode")[0]) > float(sm.get("/Decode")[1])
                    opaque = (sb[..., 0] < 128) if inv else (sb[..., 0] >= 128)
                    # Randpixel (Mischung mit dem alten Hintergrund, JPEG-Säume) nicht als Quelle: 2 px einziehen
                    seed = opaque.copy()
                    for _e in range(2):
                        q = np.pad(seed, 1, mode="edge")
                        seed = seed & q[:-2, 1:-1] & q[2:, 1:-1] & q[1:-1, :-2] & q[1:-1, 2:]
                    orig = full.copy() if mix else None
                    got = _grow_colors(full, seed, keep | (opaque & ~seed), grow + 2)
                    if mix:
                        al = sb[..., :1].astype(np.float32) / 255.0
                        if inv:
                            al = 1.0 - al
                        full = np.clip(np.rint(al * orig + (1.0 - al) * full), 0, 255).astype(np.uint8)
                    big[...] = full
                    big[~keep] = 0
                    st.write(zlib.compress(np.ascontiguousarray(big[cr]).tobytes(), 6),
                             filter=pikepdf.Name.FlateDecode)
                    sb = np.where((got & keep)[..., None], 0 if inv else 255, 255 if inv else 0).astype(np.uint8)
                else:
                    sb[~keep] = 0
                ms = pikepdf.Stream(pdf, zlib.compress(np.ascontiguousarray(sb[cr]).tobytes(), 6))
                ms["/Type"] = pikepdf.Name.XObject
                ms["/Subtype"] = pikepdf.Name.Image
                ms["/Width"] = cw
                ms["/Height"] = ch
                ms["/BitsPerComponent"] = 8
                ms["/ColorSpace"] = pikepdf.Name.DeviceGray
                ms["/Filter"] = pikepdf.Name.FlateDecode
                if "/Decode" in sm:
                    ms["/Decode"] = sm.get("/Decode")
                st["/SMask"] = ms
            else:
                return None
        except Exception:
            return None
    xod = page_res.get("/XObject")
    if not isinstance(xod, pikepdf.Dictionary):
        xod = pikepdf.Dictionary()
        page_res["/XObject"] = xod
    k = nr
    while f"/PVBlImg{k}" in xod:
        k += 1
    name = pikepdf.Name(f"/PVBlImg{k}")
    xod[name] = pdf.make_indirect(st)
    # Einheitsquadrat des erweiterten Bildes -> Einheitsquadrat des Originals -> Seite
    pl2, pb2 = pl - c0, r1 - pt - h          # Lage des Originals im Ausschnitt (links, unten)
    m = corel._mul([cw / w, 0, 0, ch / h, -pl2 / w, -pb2 / h], [a, b_, c, d, e, f])
    ops, nsub = objsel.geom_ops(ext, fill=True, smooth=False)
    if not nsub:
        return None
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out = [CSI([], OP("q"))] + ops[:-1] + [CSI([], OP("W")), CSI([], OP("n")),
                                           CSI([round(v, 6) for v in m], OP("cm")), CSI([name], OP("Do")),
                                           CSI([], OP("Q"))]
    return out, k


def _sample_line(line, step, cap=40000):
    """Punkte auf einer (Multi-)Linie im Abstand step (höchstens cap Punkte)."""
    out = []
    for ln in getattr(line, "geoms", [line]):
        if ln.is_empty or ln.length <= 0:
            continue
        n = max(2, int(ln.length / step) + 1)
        out += [ln.interpolate(k / (n - 1), normalized=True) for k in range(n)]
        if len(out) > cap:
            break
    return out


def _voronoi_owner(points, owners, zone):
    """Voronoi-Zellen der Punkte, je Besitzer vereinigt und auf zone begrenzt: {Besitzer: Fläche}."""
    import shapely
    from shapely.geometry import MultiPoint
    from shapely.ops import unary_union
    if len(points) < 2:
        return {}
    mp = MultiPoint(points)
    try:
        cells = list(shapely.voronoi_polygons(mp, extend_to=zone.envelope.buffer(1.0), ordered=True).geoms)
        pairs = list(zip(cells, owners))
    except TypeError:                                    # shapely < 2.1: Zelle über den enthaltenen Punkt zuordnen
        from shapely.strtree import STRtree
        cells = list(shapely.voronoi_polygons(mp, extend_to=zone.envelope.buffer(1.0)).geoms)
        tree = STRtree(points)
        pairs = []
        for c in cells:
            hit = [j for j in tree.query(c) if c.contains(points[j])]
            if hit:
                pairs.append((c, owners[hit[0]]))
    per = {}
    for c, ow in pairs:
        per.setdefault(ow, []).append(c)
    out = {}
    for ow, cs in per.items():
        try:
            out[ow] = unary_union(cs).intersection(zone)
        except Exception:
            pass
    return out


def _contour_forbid(comps, ring, b):
    """Spalt zwischen zwei Schneidekonturen, die näher als zwei Überfüllungen beieinanderliegen (221): jede Kontur
    bekommt nur die Hälfte zu sich hin. Rückgabe {Konturnummer: Fläche, in die ihre Überfüllung nicht darf}."""
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    if len(comps) < 2:
        return {}
    reach = b + 3 * TOL
    tree = STRtree(comps)
    zones, involved = [], set()
    for i, c in enumerate(comps):
        for j in tree.query(c.buffer(2 * reach)):
            if j <= i:
                continue
            try:
                z = c.buffer(reach).intersection(comps[j].buffer(reach)).intersection(ring)
            except Exception:
                continue
            if not z.is_empty and z.area > 1e-4:
                zones.append(z)
                involved |= {i, int(j)}
    if not zones:
        return {}
    zone = unary_union(zones)
    look = zone.buffer(2 * reach)
    step = max(0.15, min(0.6, b / 4.0))
    pts, own = [], []
    for i in sorted(involved):
        try:
            ln = comps[i].boundary.intersection(look)
        except Exception:
            continue
        for p in _sample_line(ln, step):
            pts.append(p)
            own.append(i)
    cells = _voronoi_owner(pts, own, zone)
    out = {}
    for i in involved:
        mine = cells.get(i)
        try:
            out[i] = zone.difference(mine) if mine is not None else zone
        except Exception:
            pass
    return out


def _fill_gaps(exts, ring, b):
    """Lücken im Überfüllungsstreifen schließen (221): freie Stellen, die ganz von Überfüllungen umschlossen sind (z. B.
    an einer nach innen gerichteten Ecke der Schnittlinie), bekommen die Farbe der nächstgelegenen Überfüllung.
    exts: {Objekt: Fläche} in Stapelfolge; wird ergänzt."""
    from shapely.ops import unary_union
    keys = [k for k, e in exts.items() if e is not None and not e.is_empty]
    if not keys:
        return
    try:
        cover = unary_union([exts[k] for k in keys])
        g = max(0.3, min(b * 0.6, 4.0))
        closed = cover.buffer(g, join_style="mitre", mitre_limit=5.0).buffer(-g, join_style="mitre", mitre_limit=5.0)
        holes = closed.difference(cover).intersection(ring)
    except Exception:
        return
    if holes.is_empty:
        return
    for h in getattr(holes, "geoms", [holes]):
        if h.geom_type != "Polygon" or h.area < 1e-4:
            continue
        best = None
        for k in reversed(keys):                          # bei gleichem Abstand gewinnt das höhere Objekt
            try:
                d = exts[k].distance(h)
            except Exception:
                continue
            if best is None or d < best[0] - 1e-6:
                best = (d, k)
        if best is not None and best[0] <= 0.05:
            try:
                exts[best[1]] = exts[best[1]].union(h)
            except Exception:
                pass


def page_ops(src_path, index, regions, bleed_mm, pdf, page_res, mode=EDGES, recolor=None, img_mode=IMG_EDGE,
             counts=None, forbid=None, _only_alpha=False):
    """Befehle der Überfüllung für eine Seite (Seitenkoordinaten). regions: Flächen innerhalb der Schneidekonturen
    (shapely), bleed_mm: Überfüllung, mode: EDGES („Kanten verlängern“) | ROUND („rundum“). Benötigte Farbräume
    werden in `page_res` (Ressourcen der Zielseite in `pdf`) eingetragen. recolor(Farbbefehle, Kontur?): Farbregeln
    aus „Farben ersetzen“ – gibt die Befehle (ggf. Spotfarbe) zurück, None = Farbe wird nicht gedruckt.
    img_mode: Überfüllung für Bilder „edges“ (Kantenpixel verlängern) | „mirror“ (spiegeln). counts: dict, bekommt
    „img“ = Anzahl überfüllter Bilder. forbid: Fläche, in die keine Überfüllung darf (andere Schneidekonturen mit eigener
    Überfüllung, seit 1.8.40).
    Rückgabe (Befehle `q … Q` ohne Ebene, Anzahl verlängerter Objekte).
    342 (1.16.30): gerastert bzw. Vektor je Abschnitt der Schnittlinie – an freigestellten Bildern, deren Inhalt die
    Kontur berührt, über die Transparenz (Vektorweg nur für diese Bilder, `_only_alpha`), der übrige Streifen wie
    eingestellt (gerastert ohne den Bereich der Bilder)."""
    from shapely.ops import unary_union
    if not regions or not bleed_mm or bleed_mm <= 0:
        return [], 0
    try:
        region = unary_union([r for r in regions if r is not None and not r.is_empty])
    except Exception:
        return [], 0
    if region is None or region.is_empty:
        return [], 0
    b = float(bleed_mm) * MM
    try:
        ring = region.buffer(b, join_style="mitre", mitre_limit=5.0).difference(region)
        edge = region.boundary.buffer(TOL)
        inner = region.boundary.buffer(INNER).intersection(region)
        region_b = region.boundary
    except Exception:
        return [], 0
    if forbid is not None and not forbid.is_empty:
        try:
            ring = ring.difference(forbid)
        except Exception:
            pass
    if ring.is_empty:
        return [], 0
    po = objsel.page_objects(src_path, index)
    rmode = RASTER_MODE
    # freigestellte Bilder nahe der Kontur: Umriss der Transparenz (50 %) und des Saums (1.16.29) – sie zählen nur mit
    # ihrem sichtbaren Inhalt, nicht mit dem Bildrechteck
    ashape = _alpha_shapes(src_path, index, po, region.boundary.buffer(b + 2 * TOL + 1.0))
    try:
        ebuf = region.boundary.buffer(TOL)
        # freigestelltes Bild an der Kontur: eigener Weg über die Transparenz (Punkt 104) – gerastert lägen an der
        # halbtransparenten Kante mit dem Hintergrund gemischte Pixel (graue Schlieren); Fix 1.15.12. Seit 1.16.28
        # (339) auch bei der Einstellung „gerastert“; seit 1.16.29 nur, wenn der Inhalt des Bildes (Saum-Umriss) die
        # Kontur berührt – das Bildrechteck allein zählt nicht.
        alpha_at = False
        for _i, (_g50, gs_) in ashape.items():
            if gs_ is None or gs_.is_empty or not gs_.intersects(ebuf):
                continue
            gi_ = gs_.intersection(region)
            if not gi_.is_empty and gi_.boundary.intersection(ebuf).length >= MIN_EDGE:
                alpha_at = True
                break
    except Exception:
        ebuf, alpha_at = None, False
    if _only_alpha:
        rmode = "vector"
    if rmode == "auto":
        rmode = "vector"
        try:
            for o in po.objs:
                if o.idx in ashape:          # freigestelltes Bild, das die Kontur nicht berührt (1.16.29)
                    continue
                if o.kind in ("image", "shade") and getattr(o, "visible", True) and o.geom is not None \
                        and not o.geom.is_empty and o.geom.intersects(ebuf):
                    gi = o.geom.intersection(region)
                    if not gi.is_empty and gi.boundary.intersection(ebuf).length >= MIN_EDGE:
                        rmode = "raster"
                        break
        except Exception:
            rmode = "vector"
    if rmode == "raster" and alpha_at:
        # 342: Abschnitte an freigestellten Bildern über die Transparenz, der Rest gerastert; ohne anderes Objekt an
        # der Kontur außerhalb der Bilder ganz Vektor (wie bis 1.16.29)
        try:
            r = _hybrid_ops(src_path, index, regions, bleed_mm, pdf, page_res, mode, recolor, img_mode, counts,
                            forbid, region, ring, b, po, ashape, ebuf)
            if r is not None:
                return r
        except Exception:
            pass
        rmode = "vector"
    if rmode == "raster":
        try:
            r = raster_ops(src_path, index, region, ring, b, pdf, page_res, img_mode, counts)
            if r is not None:
                return r
        except Exception:
            pass
    # Die Verlängerung eines Objekts wirkt, als läge sie direkt mit dem Objekt in der Stapelfolge: darüberliegende
    # Objekte (und Schneidekontur-Linien) werden ausgespart. Andere Motive außerhalb der Schnittlinie (z. B. Text
    # daneben, ganz außerhalb der Schnittlinie) bleiben ebenfalls sichtbar – ein Hintergrund (Seitengröße oder Fläche
    # unter dem Motiv) wird überdeckt.
    page = outline.display_box(po.info, None)
    pw, ph = page[2] - page[0], page[3] - page[1]

    def is_bg(o):
        bb = o.geom.bounds
        return (bb[2] - bb[0]) >= 0.98 * pw and (bb[3] - bb[1]) >= 0.98 * ph

    def blocker(o):
        """Fläche, die die Verlängerung nicht überdecken darf (None = darf überdeckt werden)."""
        if o.fills and o.fcol and isinstance(o.fcol[0], tuple) and corel.is_finish_space(o.fcol[0]):
            return None                   # Weiß/Lack überdrucken – verdecken nichts
        if o.idx in ashape:               # 341: freigestelltes Bild nur mit seinem Inhalt, nicht mit dem Rechteck
            return ashape[o.idx][0]
        g = o.geom
        if objsel.is_cut_obj(o) and not o.fills:
            reg = objsel.cut_region(o)
            return g.difference(reg) if reg is not None else g
        return g
    def inside_part(g):
        """Teil des Objekts innerhalb der Schnittlinie (seit 1.9.10, Punkt 126)."""
        try:
            return g.intersection(region)
        except Exception:
            return None

    def at_contour(g):
        # an der Kontur (seit 1.9.10 je Kante statt je Objekt): der Teil innerhalb der Schnittlinie hat mindestens
        # MIN_EDGE Kante auf der Schnittlinie. Objekte, die die Linie nur kreuzen, haben dort auch eine Kante – sie
        # laufen ohnehin weiter, ihre Verlängerung deckt nur den eigenen Abfall außerhalb ab; die oberste Ebene innen
        # gewinnt, weil die Verlängerungen in der Stapelfolge gemalt werden.
        if not g.intersects(edge):
            return None
        gi = inside_part(g)
        if gi is None or gi.is_empty or gi.area <= 0.01:
            return None
        if gi.boundary.intersection(edge).length < MIN_EDGE:
            return None
        return gi
    touch = {}
    inside = {}
    alpha_cand = []
    for o in po.objs:
        if o.geom is None or not o.visible or _is_finish(o):
            continue
        if objsel.is_cut_obj(o) and not o.fills:
            continue
        if o.kind not in ("fill", "both", "stroke") and not (o.kind in ("image", "shade") and o.xname and o.ctm):
            continue
        try:
            if o.kind == "image" and (o.imginfo or {}).get("alpha") and o.geom.intersects(edge):
                alpha_cand.append(o)
                continue
            if _only_alpha:                 # 342: übrige Objekte überfüllt der gerasterte Teil
                continue
            gi = at_contour(o.geom)
            if gi is not None:
                touch[o.idx] = o
                inside[o.idx] = gi
        except Exception:
            continue
    # freigestellte Bilder (seit 1.9.6): Umriss der Transparenz statt Bildrechteck
    alpha_g = {}
    saum = {}                             # 339: Objekt → (Abstand deckende Fläche – Kontur in pt, deckende Fläche)
    if alpha_cand:
        asrc = aone = None
        try:
            asrc, aone = objsel.prepared_page(src_path, index)[:2]
            ares = corel._page_resources(aone.pages[0].obj)
            axd = ares.get("/XObject") if isinstance(ares, pikepdf.Dictionary) else None
            for o in alpha_cand:
                x = axd.get(o.xname) if isinstance(axd, pikepdf.Dictionary) else None
                g = alpha_geom(src_path, index, o, x) if x is not None else None
                try:
                    gi = at_contour(g) if g is not None and not g.is_empty else None
                    if gi is not None:
                        alpha_g[o.idx] = g
                        touch[o.idx] = o
                        inside[o.idx] = gi
                        continue
                    # 339: Kontur im weichen Saum (Bildumriss mit niedriger Schwelle) – das Bild über den äußersten Saum
                    # erkennen; die Farben wachsen von der deckenden Fläche über den Saum bis in die Überfüllung
                    gs = alpha_geom(src_path, index, o, x, SAUM_THR) if x is not None else None
                    gi = at_contour(gs) if gs is not None and not gs.is_empty else None
                    if gi is None:
                        continue
                    gap = _saum_gap(region, gs, g)
                    if gap is None:
                        continue
                    alpha_g[o.idx] = gs
                    saum[o.idx] = (gap, g)
                    touch[o.idx] = o
                    inside[o.idx] = gi
                except Exception:
                    continue
        except Exception:
            pass
        finally:
            for p_ in (aone, asrc):
                try:
                    if p_ is not None:
                        p_.close()
                except Exception:
                    pass
    # Außerhalb der Schnittlinie ist Abfall (seit 1.9.10): andere Motive dort decken die Verlängerung nicht ab. Andere
    # Teile mit eigener Schneidekontur liegen innerhalb von `region` – die Verlängerung bleibt ohnehin im Streifen
    # außerhalb (`ring`, ohne `forbid`). Ausgespart werden nur darüberliegende Objekte innerhalb der Schnittlinie
    # (betrifft die 0,3 pt innen auf dem eigenen Objekt).
    # Objekte, die von innen über die Linie laufen, behalten ihr Stück außerhalb (nahe ihrem inneren Teil) – sonst
    # würde die Verlängerung eines tieferen Objekts darübermalen (z. B. Kasten, der die Linie knapp überschreitet).
    from shapely.strtree import STRtree
    blk_idx, blk_geom = [], []            # innen (für die 0,3 pt auf dem eigenen Objekt)
    out_idx, out_geom = [], []            # außen, Fortsetzung eines Objekts von innen
    near = b + 2 * TOL
    for o in po.objs:
        if o.geom is None or not o.visible:
            continue
        try:
            if not o.geom.intersects(edge):
                continue
            g = blocker(o)
            if g is None or g.is_empty:
                continue
            gin = g.intersection(region)
            if gin.is_empty or gin.area <= 0.0:
                continue
            blk_idx.append(o.idx)
            blk_geom.append(gin)
        except Exception:
            continue
    tree = STRtree(blk_geom) if blk_geom else None
    for k, (idx, gin) in enumerate(zip(blk_idx, blk_geom)):
        try:
            o = po.objs[idx]
            g = blocker(o)
            gout = g.difference(region)
            if gout.is_empty or gout.area <= 0.01:
                continue
            # nur am sichtbaren Teil innen (verdeckt ein höheres Objekt das Innere, ist das Stück außen Abfall)
            vis = gin
            above = [blk_geom[j] for j in tree.query(gin.buffer(near)) if blk_idx[j] > idx]
            if above:
                vis = gin.difference(unary_union(above))
            if vis.is_empty or vis.area <= 0.01:
                continue
            gout = gout.intersection(vis.buffer(near)).intersection(ring)
            if not gout.is_empty and gout.area > 0.01:
                out_idx.append(idx)
                out_geom.append(gout)
        except Exception:
            continue
    otree = STRtree(out_geom) if out_geom else None
    picks = []
    img_picks = []
    exts = {}                                          # Objekt → Überfüllung (Stapelfolge), Nachbearbeitung 221
    for o in po.objs:
        if o.idx not in touch:
            continue
        try:
            ext = None
            gi = inside[o.idx]
            if o.idx in alpha_g:             # Bildumriss: rundum (Kurven der Transparenz)
                ext = gi.buffer(b + TOL, join_style="round", quad_segs=8).intersection(ring)
                if o.idx in saum:            # 339: innen den Saum bis zur deckenden Fläche mitfüllen (gemischt)
                    gap, gop = saum[o.idx]
                    try:
                        # bis 2 pt in die deckende Fläche (dort gemischt = Originalpixel): keine helle Naht bei
                        # den fast deckenden Randpixeln
                        zin = gi.intersection(region_b.buffer(gap + TOL + 2.5))
                        if gop is not None and not gop.is_empty:
                            zin = zin.difference(gop.buffer(-2.0))
                        ext = ext.union(zin)
                    except Exception:
                        pass
            elif mode == EDGES:
                try:
                    ext = _edge_ext(gi, region, ring, b)
                except Exception:
                    ext = None
            if ext is None:
                ext = gi.buffer(b + TOL, join_style="mitre", mitre_limit=5.0).intersection(ring)
            if otree is not None and not ext.is_empty:
                hits = [out_geom[k] for k in otree.query(ext) if out_idx[k] > o.idx]
                if hits:
                    ext = ext.difference(unary_union(hits))
            # innen 0,3 pt auf dem eigenen Objekt: deckt Abweichungen zwischen Kurve und Kontur, keine Haarfugen
            try:
                own = gi.intersection(inner)
                if tree is not None and not own.is_empty:
                    hits = [blk_geom[k] for k in tree.query(own) if blk_idx[k] > o.idx]
                    if hits:
                        own = own.difference(unary_union(hits))
                ext = ext.union(own)
            except Exception:
                pass
            if not ext.is_empty:
                exts[o.idx] = ext
        except Exception:
            continue
    # 221: innerhalb der Schnittlinie nur auf dem eigenen Objekt bzw. auf Papierweiß (Spalt Objektkante – Kontur) –
    # nie über ein anderes Objekt (sonst wäre die Überfüllung im Druck sichtbar)
    try:
        zone_all = region.boundary.buffer(TOL + 0.3).intersection(region)
        zidx, zgeo = [], []
        for o in po.objs:
            if o.geom is None or not o.visible or _is_finish(o) or (objsel.is_cut_obj(o) and not o.fills):
                continue
            if not o.geom.intersects(zone_all):
                continue
            gz = (alpha_g.get(o.idx) or (ashape[o.idx][0] if o.idx in ashape else None) or o.geom) \
                .intersection(zone_all)                                                          # 341
            if not gz.is_empty and gz.area > 1e-4:
                zidx.append(o.idx)
                zgeo.append(gz)
        ztree = STRtree(zgeo) if zgeo else None
        for idx in list(exts):
            e = exts[idx]
            ein = e.intersection(region)
            if ein.is_empty or ztree is None:
                continue
            others = [zgeo[k] for k in ztree.query(ein) if zidx[k] != idx]
            if others:
                own_g = (alpha_g.get(idx) or po.objs[idx].geom)
                blockg = unary_union(others).difference(own_g)
                exts[idx] = e.difference(region).union(ein.difference(blockg))
    except Exception:
        pass
    # 221: Spalt zwischen zwei Schneidekonturen je zur Hälfte, Lücken im Streifen schließen
    comps = [p_ for p_ in getattr(region, "geoms", [region]) if p_.geom_type == "Polygon" and not p_.is_empty]
    try:
        cforbid = _contour_forbid(comps, ring, b) if len(comps) > 1 else {}
    except Exception:
        cforbid = {}
    allowed = {}                                       # Objekt → erlaubte Fläche (eigene Konturen, Spaltmitte)
    if len(comps) > 1:
        for idx in list(exts):
            gi = inside[idx]
            lens = []
            for ci, cp in enumerate(comps):             # Konturen, an denen das Objekt anliegt
                try:
                    a = gi.boundary.intersection(cp.boundary.buffer(TOL)).length if gi.intersects(cp.buffer(TOL)) \
                        else 0.0
                except Exception:
                    a = 0.0
                lens.append(a)
            touched = [ci for ci, a in enumerate(lens) if a >= MIN_EDGE]
            if not touched and max(lens) > 0:
                touched = [max(range(len(lens)), key=lambda c: lens[c])]
            parts = []
            for ci in touched:
                try:
                    pc = comps[ci].buffer(b + 0.05, join_style="mitre", mitre_limit=5.0)
                    fb = cforbid.get(ci)
                    if fb is not None and not fb.is_empty:
                        pc = pc.difference(fb)
                    parts.append(pc)
                except Exception:
                    pass
            if parts:
                try:
                    allowed[idx] = unary_union(parts).union(region)
                    exts[idx] = exts[idx].intersection(allowed[idx])
                except Exception:
                    pass
    try:
        _fill_gaps(exts, ring, b)
    except Exception:
        pass
    for idx, al in allowed.items():                    # aufgefüllte Lücken ebenfalls nur im erlaubten Bereich
        try:
            exts[idx] = exts[idx].intersection(al)
        except Exception:
            pass
    if _only_alpha and counts is not None:             # 342: Bereich der Bild-Überfüllung für den gerasterten Teil
        try:
            counts["_aext"] = unary_union([e for k, e in exts.items() if k in alpha_g and not e.is_empty])
        except Exception:
            pass
    for o in po.objs:
        ext = exts.get(o.idx)
        if ext is None or ext.is_empty or ext.area < 0.01:
            continue
        if o.kind in ("image", "shade"):
            img_picks.append((ext, o))          # Verläufe (seit 1.8.42) wie Bilder gesondert
            continue
        rec = _fill_rec(o)
        if rec is not None:
            picks.append((ext, rec, not o.fills, o.idx))
    if not picks and not img_picks:
        return [], 0
    n_obj = len(picks)
    # gleiche Farbe zu einer Fläche vereinigen – nur aufeinanderfolgende in der Stapelfolge (seit 1.9.10: die
    # Verlängerungen überlappen sich, die oberste Ebene innen muss außen oben liegen)
    runs = []
    for ext, rec, stk, idx in picks:
        k = (pikepdf.unparse_content_stream(list(rec)), stk)
        if runs and runs[-1][0] == k:
            runs[-1][3].append(ext)
        else:
            runs.append([k, rec, stk, [ext], idx])
    picks = []
    for _k, rec, stk, exts, idx in runs:
        try:
            picks.append((unary_union(exts), rec, stk, idx))
        except Exception:
            picks.extend((e, rec, stk, idx) for e in exts)
    # Farbraum-Namen der aufbereiteten Seite auflösen und in die Zielseite übernehmen
    names = {str(i.operands[0]) for _e, rec, _s, _i in picks for i in rec if str(i.operator) == "cs" and i.operands}
    names.discard("/DeviceGray")
    names.discard("/DeviceRGB")
    names.discard("/DeviceCMYK")
    mapping = {}
    img_ops = []
    bnds = []
    if names or img_picks:
        src = one = None
        try:
            src, one = objsel.prepared_page(src_path, index)[:2]
            res = corel._page_resources(one.pages[0].obj)
            if img_picks:
                xd = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
                cache, nr = {"one": one}, 1
                for ext, o in img_picks:
                    try:
                        if o.kind == "shade":
                            r = _shade_ext(pdf, page_res, res, o, ext, img_mode, cache, nr)
                        else:
                            x = xd.get(o.xname) if isinstance(xd, pikepdf.Dictionary) else None
                            grow = 0
                            if o.idx in alpha_g and o.px:
                                import math as _m
                                ppi = max(o.px[0] * 72.0 / max(1e-9, _m.hypot(o.ctm[0], o.ctm[1])),
                                          o.px[1] * 72.0 / max(1e-9, _m.hypot(o.ctm[2], o.ctm[3])))
                                gap = saum[o.idx][0] if o.idx in saum else 0.0
                                grow = int(_m.ceil((b + TOL + 1.0 + gap) * ppi / 72.0)) + 3
                            r = _image_ext(pdf, page_res, x, o.ctm, ext, img_mode, cache, nr, grow,
                                           mix=o.idx in saum) if x is not None else None
                    except Exception:
                        r = None
                    if r is not None:
                        img_ops.append((o.idx, r[0]))
                        nr = r[1] + 1
                        bnds.append(ext.bounds)
            csd = res.get("/ColorSpace") if isinstance(res, pikepdf.Dictionary) else None
            tcs = page_res.get("/ColorSpace")
            if not isinstance(tcs, pikepdf.Dictionary):
                tcs = pikepdf.Dictionary()
                page_res["/ColorSpace"] = tcs
            n = 1
            icc = None
            for nm in sorted(names):
                obj = csd.get(nm) if isinstance(csd, pikepdf.Dictionary) else None
                if obj is None:
                    continue
                while f"/PVBl{n}" in tcs:
                    n += 1
                try:
                    st = None
                    if isinstance(obj, pikepdf.Array) and len(obj) >= 2 and str(obj[0]) == "/ICCBased":
                        if icc is None:
                            icc = _icc_lookup(pdf)
                        data = bytes(obj[1].read_raw_bytes())
                        st = icc.get((int(obj[1].get("/N", 0)), len(data), data))
                    if isinstance(obj, pikepdf.Name):       # z. B. /DeviceCMYK als benannter Farbraum
                        tcs[f"/PVBl{n}"] = obj
                    elif st is not None:                     # Profil der Quelle wiederverwenden
                        tcs[f"/PVBl{n}"] = pdf.make_indirect(pikepdf.Array([pikepdf.Name("/ICCBased"), st]))
                    else:
                        if not obj.is_indirect:
                            obj = one.make_indirect(obj)
                        tcs[f"/PVBl{n}"] = pdf.copy_foreign(obj)
                except Exception:
                    continue
                mapping[nm] = pikepdf.Name(f"/PVBl{n}")
        except Exception:
            mapping = {}
        finally:
            for p in (one, src):
                try:
                    if p is not None:
                        p.close()
                except Exception:
                    pass
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out = [CSI([], OP("q"))]
    n = 0
    if counts is not None:
        counts["img"] = len(img_ops)
    n_obj = n_obj + len(img_ops)
    # Bilder/Verläufe und Vektor-Verlängerungen in der Stapelfolge (seit 1.9.10; vorher Bilder zuerst)
    seq = [(idx, 0, ops) for idx, ops in img_ops] + [(idx, 1, (ext, rec, stk)) for ext, rec, stk, idx in picks]
    seq.sort(key=lambda t: (t[0], t[1]))
    for _idx, kind, data in seq:
        if kind == 0:
            out.extend(data)
            n += 1
            continue
        ext, rec, stk = data
        ops, k = objsel.geom_ops(ext, fill=True, smooth=False)
        if not k:
            continue
        cols = []
        ok = True
        for i in rec:
            if str(i.operator) == "cs" and i.operands and str(i.operands[0]) not in (
                    "/DeviceGray", "/DeviceRGB", "/DeviceCMYK"):
                nm = mapping.get(str(i.operands[0]))
                if nm is None:
                    ok = False
                    break
                cols.append(CSI([nm], OP("cs")))
            else:
                cols.append(CSI(list(i.operands), OP(str(i.operator))))
        if not ok:
            continue
        if recolor is not None:
            try:
                cols = recolor(cols, stk)
            except Exception:
                pass
            if cols is None:
                continue                    # Farbe wird nicht gedruckt – keine Überfüllung
        out.append(CSI([], OP("q")))
        out.extend(cols)
        out.extend(ops)
        out.append(CSI([], OP("Q")))
        n += 1
        bnds.append(ext.bounds)
    out += [CSI([], OP("Q"))]
    if counts is not None and bnds:
        counts["bounds"] = (min(v[0] for v in bnds), min(v[1] for v in bnds), max(v[2] for v in bnds),
                            max(v[3] for v in bnds))
    return (out, n_obj) if n else ([], 0)


def raster_ops(src_path, index, region, ring, b, pdf, page_res, img_mode=IMG_EDGE, counts=None, omit=None):
    """Überfüllung gerastert (Punkt 235, seit 1.15.10): der Bereich an der Schnittlinie wird ohne Schneidekonturen,
    Weiß und Lack gerendert (300 ppi; CMYK, wenn die Seite CMYK enthält, sonst RGB), außerhalb bekommt jeder Pixel die Farbe des nächstgelegenen Pixels
    innerhalb („Kantenpixel“) bzw. des an der Schnittlinie gespiegelten Pixels („spiegeln“). Geschrieben wird ein
    DeviceCMYK- bzw. DeviceRGB-Bild, beschnitten auf den Überfüllungsstreifen (+ INNER innen). Gleichmäßig über Bild-/Vektorgrenzen
    hinweg (z. B. aus Transparenzreduzierung entstandene Bildkacheln neben Vektorflächen). Farbregeln aus „Farben
    ersetzen“ wirken hier nicht; Spotfarben werden zu ihrer CMYK-Näherung. Rückgabe wie page_ops oder None."""
    import math
    import zlib
    import numpy as np
    import pymupdf
    from PIL import Image, ImageDraw
    from . import layers, viewlayers
    try:
        band = ring.union(region.boundary.buffer(INNER).intersection(region))
        if omit is not None and not omit.is_empty:     # 342: Bereich, den die Bild-Überfüllung übernimmt
            band = band.difference(omit)
    except Exception:
        return None
    if band.is_empty or band.area < 0.01:
        return None
    x0, y0, x1, y1 = band.bounds
    x0, y0, x1, y1 = x0 - 2, y0 - 2, x1 + 2, y1 + 2
    ppi = RASTER_PPI
    if (x1 - x0) * (y1 - y0) * (ppi / 72.0) ** 2 > RASTER_MAX_PX:
        ppi = 72.0 * math.sqrt(RASTER_MAX_PX / max((x1 - x0) * (y1 - y0), 1.0))
    s = ppi / 72.0
    # Farbraum des Bildes: CMYK, sobald auf der Seite CMYK/Spotfarben/CMYK-Bilder vorkommen, sonst RGB (RGB-Motive,
    # z. B. aus Canva oder Office, bleiben dann farbgleich mit dem Motiv daneben)
    cmyk = False
    try:
        for o in objsel.page_objects(src_path, index).objs:
            for col in (o.fcol, o.scol):
                fam = col[0] if col else None
                if fam == "cmyk" or (isinstance(fam, tuple) and fam and (fam[0] in ("Sep", "DevN") or
                                                                           (fam[0] == "ICC" and fam[1] == 4))):
                    cmyk = True
            inf = getattr(o, "imginfo", None) or {}
            if o.kind == "image" and "CMYK" in str(inf.get("text", "")):
                cmyk = True
            if cmyk:
                break
    except Exception:
        cmyk = True
    path = viewlayers.variant(src_path, frozenset({layers.SCHNITT, layers.WEISS, layers.LACK}))
    doc = pymupdf.open(path)
    try:
        page = doc[index]
        try:
            page.set_rotation(0)
        except Exception:
            pass
        # Seitenkoordinaten (PDF, y nach oben) → MuPDF (y nach unten, ab MediaBox oben links)
        mb = page.mediabox
        H = mb.y1
        clip = pymupdf.Rect(x0 - mb.x0, H - y1, x1 - mb.x0, H - y0)
        try:
            # PyMuPDF erwartet die Box mit y ab der Oberkante der MediaBox; `page.mediabox` liefert bei MediaBox-Ursprung
            # ≠ 0 (nach „Zuschneiden“ mit Überfüllung: −8,5/−8,5) PDF-Werte → „CropBox not in MediaBox“, der
            # Rasterweg fiel still auf Vektor zurück (Punkt 261, bis 1.15.18)
            page.set_cropbox(pymupdf.Rect(mb.x0, 0, mb.x1, mb.y1 - mb.y0))
        except Exception:
            pass
        mat = pymupdf.Matrix(s, s)
        pix = page.get_pixmap(matrix=mat, clip=clip, alpha=False, annots=False,
                              colorspace=pymupdf.csCMYK if cmyk else pymupdf.csRGB)
        nc = 4 if cmyk else 3
        part = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :nc]
        # MuPDF rendert nur innerhalb der Seite: liegt die Überfüllung (wie bei einer Kontur auf der Seitenkante)
        # außerhalb der MediaBox, ist das Pixmap kleiner und beginnt an der Seitenkante. Bis 1.15.16 wurde das Bild
        # trotzdem an der angeforderten Ecke platziert – verschoben und verzerrt, außen fehlte die Überfüllung
        # (Punkt 256). Jetzt: Bild in voller Größe des angeforderten Bereichs, gerenderte Pixel an ihrer Stelle,
        # außerhalb der Seite leer (wird unten wie jeder Überfüllungspixel aufgefüllt).
        ir = (clip * mat).irect
        w, h = ir.width, ir.height
        img = np.full((max(h, 1), max(w, 1), nc), 0 if cmyk else 255, np.uint8)
        dx, dy = pix.x - ir.x0, pix.y - ir.y0
        ys0, xs0 = max(0, dy), max(0, dx)
        ys1, xs1 = min(h, dy + pix.height), min(w, dx + pix.width)
        if ys1 > ys0 and xs1 > xs0:
            img[ys0:ys1, xs0:xs1] = part[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
    finally:
        doc.close()
    if w < 2 or h < 2:
        return None
    ox, oy = ir.x0 / s + mb.x0, H - ir.y0 / s      # PDF-Koordinaten der linken oberen Bildecke

    def to_px(geom):
        m = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(m)
        for p in getattr(geom, "geoms", [geom]):
            if p.geom_type != "Polygon" or p.is_empty:
                continue
            d.polygon([((x - ox) * s, (oy - y) * s) for x, y in p.exterior.coords], fill=255)
            for r in p.interiors:
                d.polygon([((x - ox) * s, (oy - y) * s) for x, y in r.coords], fill=0)
        return np.asarray(m) > 127
    try:
        known = to_px(region.buffer(-max(INNER, 1.0 / s)))       # sicher innerhalb (ohne Kantenglättung der Linie)
        need = to_px(band.buffer(1.5 / s)) & ~known
    except Exception:
        return None
    if not known.any() or not need.any():
        return None
    # nächster bekannter Pixel je gesuchtem Pixel (schrittweise Ausbreitung, 8er-Nachbarschaft)
    sy = np.full((h, w), -1, np.int32)
    sx = np.full((h, w), -1, np.int32)
    yy, xx = np.nonzero(known)
    sy[yy, xx] = yy
    sx[yy, xx] = xx
    rr, cc = np.nonzero(need)
    dr = np.array([-1, -1, -1, 0, 0, 1, 1, 1])
    dc = np.array([-1, 0, 1, -1, 1, -1, 0, 1])
    steps = int((b + INNER) * s * 1.5) + 6
    for _ in range(steps):
        if not len(rr):
            break
        nr_, nc_ = rr[:, None] + dr[None, :], cc[:, None] + dc[None, :]
        valid = (nr_ >= 0) & (nr_ < h) & (nc_ >= 0) & (nc_ < w)
        nr_c, nc_c = np.where(valid, nr_, 0), np.where(valid, nc_, 0)
        ny, nx = sy[nr_c, nc_c], sx[nr_c, nc_c]
        ok = valid & (ny >= 0)
        d2 = np.where(ok, (ny - rr[:, None]) ** 2 + (nx - cc[:, None]) ** 2, np.iinfo(np.int32).max)
        best = np.argmin(d2, axis=1)
        has = ok[np.arange(len(rr)), best]
        if not has.any():
            break
        r1, c1 = rr[has], cc[has]
        sy[r1, c1] = ny[has, best[has]]
        sx[r1, c1] = nx[has, best[has]]
        rr, cc = rr[~has], cc[~has]
    fill = need & (sy >= 0)
    fy, fx = np.nonzero(fill)
    py, px_ = sy[fy, fx], sx[fy, fx]
    if img_mode == IMG_MIRROR:                       # am nächsten Kantenpunkt spiegeln
        qy, qx = 2 * py - fy, 2 * px_ - fx
        okq = (qy >= 0) & (qy < h) & (qx >= 0) & (qx < w)
        qy, qx = np.where(okq, qy, py), np.where(okq, qx, px_)
        okq &= known[qy, qx]
        py, px_ = np.where(okq, qy, py), np.where(okq, qx, px_)
    out = img.copy()
    out[fy, fx] = img[py, px_]
    out[~(fill | known)] = 0 if cmyk else 255
    # Bild schreiben, auf den Streifen beschnitten
    n = 1
    xod = page_res.get("/XObject")
    if not isinstance(xod, pikepdf.Dictionary):
        xod = pikepdf.Dictionary()
        page_res["/XObject"] = xod
    while f"/PVBlR{n}" in xod:
        n += 1
    st = pikepdf.Stream(pdf, zlib.compress(out.tobytes(), 6))
    st.Type, st.Subtype = pikepdf.Name.XObject, pikepdf.Name.Image
    st.Width, st.Height, st.BitsPerComponent = w, h, 8
    st.ColorSpace = pikepdf.Name.DeviceCMYK if cmyk else pikepdf.Name.DeviceRGB
    st.Filter = pikepdf.Name.FlateDecode
    st.Interpolate = False
    xod[f"/PVBlR{n}"] = pdf.make_indirect(st)
    clip_ops, k = objsel.geom_ops(band, fill=False, smooth=False)
    if not k:
        return None
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    wpt, hpt = w / s, h / s
    ops = [CSI([], OP("q")), CSI([], OP("q"))] + list(clip_ops)
    # geom_ops(fill=False) endet mit einem Malbefehl – als Beschneidung W n
    while ops and str(ops[-1].operator) in ("f", "f*", "S", "s", "B", "B*", "n"):
        ops.pop()
    ops += [CSI([], OP("W*")), CSI([], OP("n")),
            CSI([round(wpt, 6), 0, 0, round(hpt, 6), round(ox, 6), round(oy - hpt, 6)], OP("cm")),
            CSI([pikepdf.Name(f"/PVBlR{n}")], OP("Do")), CSI([], OP("Q")), CSI([], OP("Q"))]
    if counts is not None:
        counts["img"] = counts.get("img", 0) + 1
        counts["bounds"] = band.bounds
        counts["raster"] = True
    return ops, 1


def _is_block(ins):
    """Beginn eines Überfüllungsblocks: `/PVbleed BMC` (1.8.31 und – innerhalb der Ebene – ab 1.9.4) bzw.
    `/OC /PVLueb BDC` (1.8.32–1.9.3: die Ebene enthielt nur die Überfüllung)."""
    op = str(ins.operator)
    if op == "BMC" and ins.operands and str(ins.operands[0]) == TAG:
        return True
    return op == "BDC" and len(ins.operands) >= 2 and str(ins.operands[0]) == "/OC" and str(ins.operands[1]) == "/PVLueb"


def strip(pdf):
    """Überfüllung aus allen Seiten entfernen – für CoCut und die Schnittvorschau. Entfernt werden `/PVbleed`-Blöcke
    (auch innerhalb der Ebene „Schnittkontur + Überfüllung“) und Ebenenblöcke `/OC /PVLueb` ohne Schneidekontur (Dateien
    bis 1.9.3); Schneidekonturen in der Ebene bleiben.
    Rückgabe: Anzahl Seiten mit Überfüllung."""
    n = 0
    for page in pdf.pages:
        try:
            instrs = list(pikepdf.parse_content_stream(page))
        except Exception:
            continue
        # passende EMC je BMC/BDC
        stack, match = [], {}
        for k, ins in enumerate(instrs):
            op = str(ins.operator) if isinstance(ins, pikepdf.ContentStreamInstruction) else ""
            if op in ("BMC", "BDC"):
                stack.append(k)
            elif op == "EMC" and stack:
                match[stack.pop()] = k
        drop = set()
        for a, b in match.items():
            ins = instrs[a]
            if not _is_block(ins):
                continue
            if str(ins.operator) == "BDC":
                inner = instrs[a + 1:b]
                if any(isinstance(x, pikepdf.ContentStreamInstruction) and str(x.operator) == "BMC" and x.operands
                       and str(x.operands[0]) in (TAG, "/PVcut") for x in inner):
                    continue            # Ebene ab 1.9.4: nur den /PVbleed-Block darin entfernen
            drop.update(range(a, b + 1))
        if drop:
            out = [ins for k, ins in enumerate(instrs) if k not in drop]
            page.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(out))
            n += 1
    return n
