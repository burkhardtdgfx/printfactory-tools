"""Fangfunktion (Punkt 154, seit 1.13.0): Punkte und Objekte, an denen Verschieben, Skalieren, Zeichnen und der
Knoteneditor einrasten.

Fangziele (in Seitenkoordinaten wie angezeigt): Knoten (Eckpunkte der Objektumrisse), Mitte der Objekte, Mitten der
Rahmenkanten, Mitten gerader Linien (seit 1.15.8), Objektkanten (nächster Punkt auf dem Umriss), Seitenecken,
Seitenkantenmitten und Seitenmitte. Punkte haben Vorrang vor Kanten. Alt hält den Fang beim Ziehen aus; der Schalter
„Fang“ schaltet ihn ganz ab.

Seit 1.15.8 (Punkt 225): Die Fangziele einer Seite werden einmal je Seitenfassung aufgebaut (`SnapBase`, numpy statt
Punkt für Punkt) und gerade verschobene Objekte erst bei der Abfrage ausgefiltert (`SnapBase.view`). Viele
Kandidaten auf einmal sucht ein räumlicher Index (shapely STRtree) – keine Schleife über alle Punkte je Mausbewegung.
`object_points` liefert die Fangpunkte der markierten Objekte selbst (Haltepunkt beim Verschieben).
"""
import math

import numpy as np

NODE, MID, CENTER, EDGE, PAGE = "Knoten", "Kantenmitte", "Mitte", "Kante", "Seite"
LINEMID = "Linienmitte"           # Mitte einer geraden Linie (seit 1.15.8, Punkt 225)
ENDPT = "Endpunkt"                # Anfang/Ende einer offenen Linie (Mittellinie, seit 1.16.3, Punkt 275)
GUIDE = "Hilfslinie"               # 320: Hilfslinien aus dem Lineal (als Kante)
GUIDEPT = "Schnittpunkt"   # … ihre Schnittpunkte untereinander und mit dem Seitenrand
LINE_KINDS = ("Kante", "Hilfslinie")
GUIDE_OWNER = -2                  # Eigentümer der Hilfslinien-Schnittpunkte (zählen wie Objektpunkte, nicht wie die Seite)
START = "Startpunkt"              # erster Punkt des gerade gezeichneten Linienzugs (schließen, 275)
MAX_NODES = 20000                 # mehr Knoten (z. B. Fotos als Vektoren) werden ausgedünnt
TOL_PX = 8.0
COS_CORNER = 0.94                 # > ca. 20° Richtungswechsel = Knoten
MIN_LINE = 1.0                    # kürzere gerade Stücke (pt) bekommen keine Linienmitte


def _affine(mapper):
    """mapper als affine Abbildung (a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f; None, wenn nicht affin."""
    try:
        o = mapper((0.0, 0.0))
        px = mapper((1.0, 0.0))
        py = mapper((0.0, 1.0))
        a, b = px[0] - o[0], px[1] - o[1]
        c, d = py[0] - o[0], py[1] - o[1]
        t = mapper((37.0, -11.0))
        if abs(a * 37 - c * 11 + o[0] - t[0]) > 1e-6 or abs(b * 37 - d * 11 + o[1] - t[1]) > 1e-6:
            return None
        return (a, b, c, d, o[0], o[1])
    except Exception:
        return None


def _map_arr(arr, aff, mapper):
    if aff is None:
        return np.asarray([mapper((float(x), float(y))) for x, y in arr], dtype=float).reshape(-1, 2)
    a, b, c, d, e, f = aff
    x, y = arr[:, 0], arr[:, 1]
    return np.column_stack((a * x + c * y + e, b * x + d * y + f))


def _corner_idx(cs):
    """Indizes der Eckpunkte eines Umrisses (np-Array n×2). Rückgabe (Indizes, geschlossen, Punktzahl ohne Doppel)."""
    n = len(cs)
    closed = n > 2 and abs(cs[0, 0] - cs[-1, 0]) < 1e-9 and abs(cs[0, 1] - cs[-1, 1]) < 1e-9
    m = n - 1 if closed else n
    if m <= 8:
        return np.arange(m), closed, m
    p = cs[:m]
    v1 = p - np.roll(p, 1, axis=0)
    v2 = np.roll(p, -1, axis=0) - p
    l1 = np.hypot(v1[:, 0], v1[:, 1])
    l2 = np.hypot(v2[:, 0], v2[:, 1])
    ok = (l1 > 1e-9) & (l2 > 1e-9)
    cos = np.ones(m)
    cos[ok] = (v1[ok, 0] * v2[ok, 0] + v1[ok, 1] * v2[ok, 1]) / (l1[ok] * l2[ok])
    sel = ok & (cos < COS_CORNER)
    if not closed:
        sel[0] = sel[-1] = True
    return np.nonzero(sel)[0], closed, m


def _line_mids(cs, idx, closed, m):
    """Mitten gerader Linien zwischen aufeinanderfolgenden Knoten (Kurven sind fein unterteilt, eine Gerade ist ein
    einziges Stück bzw. liegt ganz auf der Sehne)."""
    if len(idx) < 2:
        return []
    out = []
    pairs = list(zip(idx[:-1], idx[1:]))
    if closed:
        pairs.append((idx[-1], idx[0] + m))
    for i, j in pairs:
        a = cs[i % m]
        b = cs[j % m]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < MIN_LINE:
            continue
        if j - i > 1:                                   # Zwischenpunkte: alle auf der Sehne?
            mid = cs[np.arange(i + 1, j) % m]
            dev = np.abs((b[0] - a[0]) * (mid[:, 1] - a[1]) - (b[1] - a[1]) * (mid[:, 0] - a[0])) / L
            if dev.max() > 0.05:
                continue
        out.append(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0))
    return out


def _geom_points(g, aff, mapper, lines=None):
    """Fangpunkte einer Objektfläche: [(x, y, Art)] (Mitte, Rahmenkantenmitten, Knoten, Linienmitten)."""
    out = []
    try:
        x0, y0, x1, y1 = g.bounds
    except Exception:
        return out
    cn = _map_arr(np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], dtype=float), aff, mapper)
    X0, Y0 = cn.min(axis=0)
    X1, Y1 = cn.max(axis=0)
    out.append(((X0 + X1) / 2, (Y0 + Y1) / 2, CENTER))
    for q in (((X0 + X1) / 2, Y0), ((X0 + X1) / 2, Y1), (X0, (Y0 + Y1) / 2), (X1, (Y0 + Y1) / 2)):
        out.append((q[0], q[1], MID))
    for poly in getattr(g, "geoms", [g]):
        if poly.geom_type == "Polygon":
            rings = [poly.exterior, *poly.interiors]
        elif poly.geom_type in ("LineString", "LinearRing"):      # Schneidekonturen als Linien (249, seit 1.15.14)
            rings = [poly]
        else:
            continue
        for ring in rings:
            arr = np.asarray(ring.coords, dtype=float)
            if len(arr) < 2:
                continue
            cs = _map_arr(arr[:, :2], aff, mapper)
            if lines is not None:
                lines.append(cs)
            idx, closed, m = _corner_idx(cs)
            for i in idx:
                out.append((float(cs[i, 0]), float(cs[i, 1]), NODE))
            for q in _line_mids(cs, idx, closed, m):
                out.append((float(q[0]), float(q[1]), LINEMID))
    return out


_PT_CACHE = {}                    # (WKB der Fläche, affine Abbildung) → (Punkte, Umrisse): der Neuaufbau nach einer
_PT_MAX = 60000                   # Bearbeitung rechnet nur die geänderten Objekte neu


def _cached_points(g, aff, mapper, wkb=None):
    if aff is None or wkb is None:
        ls = []
        return _geom_points(g, aff, mapper, ls), ls
    key = (wkb, aff)
    e = _PT_CACHE.get(key)
    if e is not None:
        return e
    ls = []
    e = (_geom_points(g, aff, mapper, ls), ls)
    if len(_PT_CACHE) >= _PT_MAX:
        for k in list(_PT_CACHE)[:_PT_MAX // 4]:
            del _PT_CACHE[k]
    _PT_CACHE[key] = e
    return e


class SnapBase:
    """Fangziele einer Seitenfassung ohne Ausschluss (teuer, einmal je Seite/Fassung). view(exclude) → Snapper."""

    def __init__(self, po, mapper, page_size, extra=(), guides=()):
        """guides (320): [(\"h\"|\"v\", Lage in Anzeige-pt, Eigentümer)] – Hilfslinien als Kanten, ihre Schnittpunkte
        untereinander und mit dem Seitenrand als Punkte."""
        aff = _affine(mapper)
        pts, kinds, owner = [], [], []
        lines, lowner = [], []
        objs = [o for o in po.objs if o.geom is not None and not o.geom.is_empty]
        try:
            import shapely
            wkbs = shapely.to_wkb(np.array([o.geom for o in objs], dtype=object)) if aff is not None else None
        except Exception:
            wkbs = None
        for n, o in enumerate(objs):
            g = o.geom
            # 275: Linien (Konturen) – Anfang/Ende und Mittellinie der offenen Teilpfade, nicht nur der Rand des Strichs
            if getattr(o, "kind", None) in ("stroke", "both") and getattr(o, "subs", None):
                try:
                    for sb in o.subs[:200]:
                        if sb[3] or len(sb[2]) < 2:
                            continue
                        cs = _map_arr(np.asarray(sb[2], dtype=float).reshape(-1, 2), aff, mapper)
                        for q in (cs[0], cs[-1]):
                            pts.append((float(q[0]), float(q[1])))
                            kinds.append(ENDPT)
                            owner.append(o.idx)
                        lines.append(cs)
                        lowner.append(o.idx)
                except Exception:
                    pass
            gp, ls = _cached_points(g, aff, mapper, wkbs[n] if wkbs is not None else None)
            for x, y, k in gp:
                pts.append((x, y))
                kinds.append(k)
                owner.append(o.idx)
            lines += ls
            lowner += [o.idx] * len(ls)
        w, h = page_size
        for q in ((0, 0), (w, 0), (w, h), (0, h), (w / 2, 0), (w / 2, h), (0, h / 2), (w, h / 2), (w / 2, h / 2)):
            pts.append(q)
            kinds.append(PAGE)
            owner.append(-1)
        for q, k in extra:
            pts.append(q)
            kinds.append(k)
            owner.append(-1)
        if len(pts) > MAX_NODES:
            nn = sum(1 for k in kinds if k in (NODE, LINEMID))
            step = nn // max(1, MAX_NODES - (len(pts) - nn)) + 1
            keep, c = [], 0
            for i, k in enumerate(kinds):
                if k in (NODE, LINEMID):
                    c += 1
                    if c % step:
                        continue
                keep.append(i)
            pts = [pts[i] for i in keep]
            kinds = [kinds[i] for i in keep]
            owner = [owner[i] for i in keep]
        self.pts = np.asarray(pts, dtype=float).reshape(-1, 2)
        self.kinds = np.asarray(kinds, dtype=object)
        self.owner = np.asarray(owner, dtype=np.int64)
        lkinds = [EDGE] * len(lines)
        lines.append(np.array([(0, 0), (w, 0), (w, h), (0, h), (0, 0)], dtype=float))
        lowner.append(-1)
        lkinds.append(EDGE)
        gpts = []
        vs = [(p, ow) for o, p, ow in guides if o == "v"]
        hs = [(p, ow) for o, p, ow in guides if o == "h"]
        ext = 2.0 * max(w, h, 1.0)
        for p, ow in vs:
            lines.append(np.array([(p, -ext), (p, h + ext)], dtype=float))
            lowner.append(ow)
            lkinds.append(GUIDE)
            gpts += [(p, 0.0), (p, h)]
        for p, ow in hs:
            lines.append(np.array([(-ext, p), (w + ext, p)], dtype=float))
            lowner.append(ow)
            lkinds.append(GUIDE)
            gpts += [(0.0, p), (w, p)]
        for p, _o in vs:
            for q, _o2 in hs:
                gpts.append((p, q))
        if gpts:
            self.pts = np.vstack([self.pts, np.asarray(gpts, dtype=float).reshape(-1, 2)])
            self.kinds = np.concatenate([self.kinds, np.asarray([GUIDEPT] * len(gpts), dtype=object)])
            self.owner = np.concatenate([self.owner, np.full(len(gpts), GUIDE_OWNER, dtype=np.int64)])
        self.lines = lines
        self.lowner = np.asarray(lowner, dtype=np.int64)
        self.lkinds = np.asarray(lkinds, dtype=object)
        self._lgeoms = None
        self._views = {}

    def line_geoms(self):
        if self._lgeoms is None:
            import shapely
            self._lgeoms = np.array([shapely.linestrings(cs) if len(cs) >= 2 else None for cs in self.lines],
                                    dtype=object)
        return self._lgeoms

    def view(self, exclude=()):
        key = frozenset(exclude)
        v = self._views.get(key)
        if v is None:
            if len(self._views) > 8:
                self._views.clear()
            v = self._views[key] = Snapper(base=self, exclude=key)
        return v


class Snapper:
    """Fangziele einer Seite. exclude: Objektnummern, die nicht als Ziel zählen (z. B. die gerade verschobenen).
    Aufruf wie bisher mit (po, mapper, page_size, exclude, extra) oder aus einer `SnapBase` (base=…)."""

    def __init__(self, po=None, mapper=None, page_size=None, exclude=(), extra=(), base=None):
        if base is None:
            base = SnapBase(po, mapper, page_size, extra)
        self.base = base
        ex = np.asarray(sorted(int(i) for i in exclude if isinstance(i, int)), dtype=np.int64)
        if len(ex):
            pm = ~np.isin(base.owner, ex)
            lm = ~np.isin(base.lowner, ex)
        else:
            pm = np.ones(len(base.owner), dtype=bool)
            lm = np.ones(len(base.lowner), dtype=bool)
        self.pts = base.pts[pm]
        self.kinds = list(base.kinds[pm])
        self.owner = base.owner[pm]
        self._lmask = lm
        self._lkinds = base.lkinds[lm] if hasattr(base, "lkinds") else np.asarray([EDGE] * int(lm.sum()), dtype=object)
        self._ptree = None
        self._ltree = None
        self._lsel = None

    @property
    def lines(self):
        return [cs for cs, ok in zip(self.base.lines, self._lmask) if ok]

    def _point_tree(self):
        if self._ptree is None and len(self.pts):
            import shapely
            from shapely.strtree import STRtree
            self._ptree = STRtree(shapely.points(self.pts))
        return self._ptree

    def _line_tree(self):
        if self._ltree is None:
            from shapely.strtree import STRtree
            g = self.base.line_geoms()[self._lmask]
            ok = np.array([x is not None for x in g], dtype=bool)
            self._lsel = g[ok]
            self._lsel_k = self._lkinds[ok]
            self._ltree = STRtree(self._lsel) if len(self._lsel) else False
        return self._ltree

    def _edge_nearest(self, P, tol):
        """Nächster Kantenpunkt für Punkte P (shapely-Punkte): (Eingabeindex, x, y, Abstand) bzw. None."""
        import shapely
        tr = self._line_tree()
        if not tr:
            return None
        try:
            (ii, jj), dd = tr.query_nearest(P, max_distance=tol, return_distance=True)
        except Exception:
            return None
        if not len(ii):
            return None
        k = int(np.argmin(dd))
        ln = self._lsel[int(jj[k])]
        p = P[int(ii[k])]
        q = shapely.line_interpolate_point(ln, shapely.line_locate_point(ln, p))
        self._last_lk = self._lsel_k[int(jj[k])]
        return int(ii[k]), float(q.x), float(q.y), float(dd[k])

    def snap_at(self, x, y, tol, prefer=()):
        """Fang wie in CorelDRAW (Punkt 245, seit 1.15.14): Ziel nur im Radius tol um (x, y) – Reihenfolge: Punkte, dann
        Kante der Objekte `prefer` (unter dem Mauszeiger), dann Punkte, dann Kanten der übrigen Objekte bzw.
        Schneidekonturen, zuletzt die Seite. (x, y, Art) bzw. (x, y, None)."""
        import shapely
        pref = np.asarray(sorted(int(i) for i in prefer), dtype=np.int64)
        d = np.hypot(self.pts[:, 0] - x, self.pts[:, 1] - y) if len(self.pts) else np.zeros(0)
        near = d <= tol
        lowner = self.base.lowner[self._lmask]
        lg = self.base.line_geoms()[self._lmask]
        P = shapely.Point(x, y)

        def best_pt(mask):
            m = near & mask
            if not m.any():
                return None
            i = int(np.nonzero(m)[0][np.argmin(d[m])])
            return float(self.pts[i, 0]), float(self.pts[i, 1]), self.kinds[i]

        def best_edge(lmask):
            idx = [i for i in np.nonzero(lmask)[0] if lg[i] is not None]
            if not idx:
                return None
            cand = lg[idx]
            try:
                dd = shapely.distance(cand, P)
            except Exception:
                return None
            k = int(np.argmin(dd))
            if dd[k] > tol:
                return None
            ln = cand[k]
            q = shapely.line_interpolate_point(ln, shapely.line_locate_point(ln, P))
            return float(q.x), float(q.y), self._lkinds[idx[k]]
        own = self.owner if len(self.pts) else np.zeros(0, dtype=np.int64)
        if len(pref):
            r = best_pt(np.isin(own, pref)) if len(own) else None
            if r is None:
                r = best_edge(np.isin(lowner, pref))
            if r is not None:
                return r
        r = best_pt(own != -1) if len(own) else None
        if r is not None:
            return r
        if len(lowner):                                 # Kanten der übrigen Objekte: nur die in der Nähe prüfen
            tr = self._line_tree()
            if tr:
                try:
                    jj = tr.query(P, predicate="dwithin", distance=tol)
                except Exception:
                    jj = []
                okidx = np.nonzero(np.array([x is not None for x in lg], dtype=bool))[0]
                best = None
                for j in jj:
                    li = int(okidx[int(j)])
                    if lowner[li] == -1:
                        continue
                    dist = float(shapely.distance(lg[li], P))
                    if dist <= tol and (best is None or dist < best[0]):
                        best = (dist, li)
                if best is not None:
                    ln = lg[best[1]]
                    q = shapely.line_interpolate_point(ln, shapely.line_locate_point(ln, P))
                    return float(q.x), float(q.y), self._lkinds[best[1]]
        r = best_pt(own == -1) if len(own) else None
        if r is not None:
            return r
        r = best_edge(lowner == -1) if len(lowner) else None
        if r is not None:
            return r
        return x, y, None

    def snap(self, x, y, tol):
        """(x, y, Art) des nächsten Fangziels innerhalb tol bzw. (x, y, None)."""
        if len(self.pts):
            d = np.hypot(self.pts[:, 0] - x, self.pts[:, 1] - y)
            k = int(np.argmin(d))
            if d[k] <= tol:
                return float(self.pts[k, 0]), float(self.pts[k, 1]), self.kinds[k]
        import shapely
        r = self._edge_nearest(np.array([shapely.Point(x, y)], dtype=object), tol)
        if r is not None:
            return r[1], r[2], getattr(self, "_last_lk", EDGE)
        return x, y, None

    def snap_many(self, cands, tol, with_index=False):
        """Bester Fang für mehrere Punkte (z. B. Knoten/Mitte der verschobenen Auswahl): (dx, dy, Punkt, Art)
        oder None. Punkt an Punkt hat Vorrang vor Punkt an Kante."""
        if not len(cands):
            return None
        if len(cands) <= 2:
            best = None
            for len_i, (x, y) in enumerate(cands):
                sx, sy, kind = self.snap(x, y, tol)
                if kind is None:
                    continue
                d = math.hypot(sx - x, sy - y)
                rank = 1 if kind in LINE_KINDS else 0
                if best is None or (rank, d) < (best[0], best[1]):
                    best = (rank, d, sx - x, sy - y, (sx, sy), kind, len_i)
            if best is None:
                return None
            return best[2:] if with_index else best[2:6]
        import shapely
        C = np.asarray(cands, dtype=float).reshape(-1, 2)
        P = shapely.points(C)
        tr = self._point_tree()
        if tr is not None:
            try:
                (ii, jj), dd = tr.query_nearest(P, max_distance=tol, return_distance=True)
            except Exception:
                ii = []
            if len(ii):
                k = int(np.argmin(dd))
                i, j = int(ii[k]), int(jj[k])
                sx, sy = float(self.pts[j, 0]), float(self.pts[j, 1])
                out = (sx - float(C[i, 0]), sy - float(C[i, 1]), (sx, sy), self.kinds[j])
                return out + (i,) if with_index else out
        r = self._edge_nearest(P, tol)
        if r is None:
            return None
        i, sx, sy, _d = r
        out = (sx - float(C[i, 0]), sy - float(C[i, 1]), (sx, sy), getattr(self, "_last_lk", EDGE))
        return out + (i,) if with_index else out


def object_points(po, mapper, idxs, limit=4000):
    """Fangpunkte der markierten Objekte selbst (Haltepunkt beim Verschieben, seit 1.15.8, Punkt 225): np-Array n×2
    und Liste der Arten. Mitte und Rahmenkantenmitten gelten für die ganze Auswahl, Knoten und Linienmitten je Objekt."""
    from . import objsel
    aff = _affine(mapper)
    pts, kinds = [], []
    gs = []
    for item in idxs:
        try:
            g = objsel.item_geom(po, item)
        except Exception:
            g = None
        if g is None or g.is_empty:
            continue
        gs.append(g)
        for x, y, k in _geom_points(g, aff, mapper):
            if k in (NODE, LINEMID):
                pts.append((x, y))
                kinds.append(k)
            if len(pts) >= limit:
                break
    if gs:
        from shapely.geometry import box
        bx = [g.bounds for g in gs]
        u = box(min(b[0] for b in bx), min(b[1] for b in bx), max(b[2] for b in bx), max(b[3] for b in bx))
        for x, y, k in _geom_points(u, aff, mapper):
            if k in (CENTER, MID):
                pts.append((x, y))
                kinds.append(k)
    return np.asarray(pts, dtype=float).reshape(-1, 2), kinds


def _corners(cs):
    """Eckpunkte eines Umrisses (Punkte, an denen die Richtung deutlich wechselt; Kurven sind fein aufgelöst)."""
    arr = np.asarray(cs, dtype=float).reshape(-1, 2)
    if len(arr) < 1:
        return []
    idx, _closed, _m = _corner_idx(arr)
    return [tuple(map(float, arr[i])) for i in idx]
