"""Knotenwerkzeuge (seit 1.14.0, Punkte 183–188): Ecke schärfen, Glätten/Knoten reduzieren, Knoten ausrichten,
zusammenführen, Segment löschen, markierte Knoten transformieren.

Teilpfade im Format des Knoteneditors: {"closed": bool, "nodes": [[x, y, cin, cout, Art]]}, cin/cout absolute Punkte
oder None, Art "corner" | "smooth" | "sym". Alle Funktionen arbeiten auf Kopien und geben neue Teilpfade zurück.
"""
import copy
import math

EPS = 1e-6


def _unit(dx, dy):
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 1e-12 else (0.0, 0.0)


def _pt(nd):
    return (float(nd[0]), float(nd[1]))


def tangent_out(sub, k):
    """Richtung, in der die Kontur Knoten k verlässt (Einheitsvektor) bzw. (0, 0) am Ende eines offenen Pfads."""
    ns = sub["nodes"]
    n = len(ns)
    if not sub["closed"] and k >= n - 1:
        return (0.0, 0.0)
    a, b = ns[k], ns[(k + 1) % n]
    for q in (a[3], b[2], _pt(b)):
        if q is not None and math.hypot(q[0] - a[0], q[1] - a[1]) > EPS:
            return _unit(q[0] - a[0], q[1] - a[1])
    return (0.0, 0.0)


def tangent_in(sub, k):
    """Richtung, in der die Kontur an Knoten k ankommt (Einheitsvektor) bzw. (0, 0) am Anfang eines offenen Pfads."""
    ns = sub["nodes"]
    n = len(ns)
    if not sub["closed"] and k <= 0:
        return (0.0, 0.0)
    a, b = ns[(k - 1) % n], ns[k]
    for q in (b[2], a[3], _pt(a)):
        if q is not None and math.hypot(b[0] - q[0], b[1] - q[1]) > EPS:
            return _unit(b[0] - q[0], b[1] - q[1])
    return (0.0, 0.0)


def turn_at(sub, k):
    """Richtungswechsel an Knoten k in Grad (0 = glatt)."""
    t1, t2 = tangent_in(sub, k), tangent_out(sub, k)
    if t1 == (0.0, 0.0) or t2 == (0.0, 0.0):
        return 180.0
    return math.degrees(math.acos(max(-1.0, min(1.0, t1[0] * t2[0] + t1[1] * t2[1]))))


def runs(sub, ks):
    """Zusammenhängende Läufe markierter Knoten: [(a, b)] mit b ≥ a; bei geschlossenen Pfaden kann b ≥ n sein
    (über den Anfang hinweg). Alle Knoten markiert (geschlossen): [(s, s + n)] – ganzer Ring ab Knoten s."""
    ns = sub["nodes"]
    n = len(ns)
    ks = sorted(set(k for k in ks if 0 <= k < n))
    if not ks:
        return []
    if sub["closed"] and len(ks) == n:
        return [(0, n)]
    out = []
    start = prev = ks[0]
    for k in ks[1:]:
        if k == prev + 1:
            prev = k
            continue
        out.append((start, prev))
        start = prev = k
    out.append((start, prev))
    if sub["closed"] and len(out) > 1 and out[0][0] == 0 and out[-1][1] == n - 1:
        a, _b = out.pop()
        out[0] = (a, out[0][1] + n)
    return out


def _rotated(sub, s):
    """Geschlossener Teilpfad, beginnend bei Knoten s."""
    ns = sub["nodes"]
    return dict(sub, nodes=[list(x) for x in ns[s:] + ns[:s]])


def _line_x(p, d, q, e):
    """Schnittpunkt der Geraden p + t·d und q + u·e bzw. None (parallel)."""
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + t * d[0], p[1] + t * d[1])


def _shift(h, dx, dy):
    return None if h is None else (h[0] + dx, h[1] + dy)


# ---- 183 Ecke schärfen -------------------------------------------------------------------------------------------
def _sharpen_run(sub, a, b):
    """Knoten a..b (b > a, ohne Umlauf) durch einen spitzen Knoten im Schnittpunkt der angrenzenden Tangenten ersetzen.
    True bei Erfolg."""
    ns = sub["nodes"]
    n = len(ns)
    if b <= a or b - a >= n - 1:
        return False
    if not sub["closed"] and (a == 0 or b == n - 1):
        return False
    A, B = ns[a], ns[b]
    d1, d2 = tangent_in(sub, a), tangent_out(sub, b)
    if d1 == (0.0, 0.0) or d2 == (0.0, 0.0):
        return False
    X = _line_x(_pt(A), d1, _pt(B), d2)
    if X is None:
        return False
    span = max(math.hypot(B[0] - A[0], B[1] - A[1]), 1e-6)
    # Schnittpunkt muss vor A (in Richtung d1) und hinter B (gegen d2) liegen und nicht weit weg sein
    if (X[0] - A[0]) * d1[0] + (X[1] - A[1]) * d1[1] < -EPS or \
            (B[0] - X[0]) * d2[0] + (B[1] - X[1]) * d2[1] < -EPS or \
            math.hypot(X[0] - A[0], X[1] - A[1]) > 20 * span:
        return False
    cin = _shift(A[2], X[0] - A[0], X[1] - A[1])
    cout = _shift(B[3], X[0] - B[0], X[1] - B[1])
    node = [X[0], X[1], cin, cout, "corner"]
    sub["nodes"] = ns[:a] + [node] + ns[b + 1:]
    return True


def sharpen_subs(subs, which=None, max_r=None):
    """Abgerundete Ecken schärfen. which = {(Teilpfad, Knoten)}: markierte Läufe (mind. 2 Knoten); which None: alle
    Rundungen zwischen zwei Geraden mit Radius ≤ max_r (Einheit der Koordinaten). Rückgabe: (Teilpfade, Anzahl)."""
    out = copy.deepcopy(subs)
    done = 0
    for si, sub in enumerate(out):
        if which is not None:
            ks = [k for (s, k) in which if s == si]
            rs = runs(sub, ks)
        else:
            rs = _fillets(sub, max_r)
        # von hinten nach vorne, damit die Indizes stimmen; Umlauf zuerst auflösen
        for a, b in sorted(rs, key=lambda r: r[0], reverse=True):
            n = len(sub["nodes"])
            if b - a < 1 or b - a >= n - 1 + (0 if sub["closed"] else 0):
                continue
            if b >= n:                                       # über den Anfang: Ring drehen
                rot = _rotated(sub, a)
                if _sharpen_run(rot, 0, b - a):
                    sub["nodes"] = rot["nodes"]
                    done += 1
                continue
            if _sharpen_run(sub, a, b):
                done += 1
    return out, done


def _is_line_seg(sub, k):
    ns = sub["nodes"]
    a, b = ns[k], ns[(k + 1) % len(ns)]
    return a[3] is None and b[2] is None


def _fillets(sub, max_r):
    """Läufe von Kurvensegmenten zwischen zwei Geraden, deren geschätzter Radius ≤ max_r ist: [(a, b)]."""
    ns = sub["nodes"]
    n = len(ns)
    nseg = n if sub["closed"] else n - 1
    if nseg < 3 or max_r is None:
        return []
    is_line = [_is_line_seg(sub, k) for k in range(nseg)]
    if all(not x for x in is_line) or all(is_line):
        return []
    out = []
    k0 = next(k for k in range(nseg) if is_line[k]) if sub["closed"] else 0
    k = 0
    while k < nseg:
        i = (k0 + k) % nseg if sub["closed"] else k
        if is_line[i]:
            k += 1
            continue
        j = k                                                # Lauf von Kurvensegmenten
        while j < nseg and not is_line[(k0 + j) % nseg if sub["closed"] else j]:
            j += 1
        a = (k0 + k) if sub["closed"] else k                 # Knotenindex Anfang, Ende = a + Länge
        b = (k0 + j) if sub["closed"] else j
        before = (a - 1) % nseg if sub["closed"] else a - 1
        after = b % nseg if sub["closed"] else b
        if (sub["closed"] or (before >= 0 and after < nseg)) and is_line[before % nseg] and is_line[after % nseg]:
            A, B = ns[a % n], ns[b % n]
            d1 = _unit(A[0] - ns[(a - 1) % n][0], A[1] - ns[(a - 1) % n][1])
            d2 = _unit(ns[(b + 1) % n][0] - B[0], ns[(b + 1) % n][1] - B[1])
            cosang = max(-1.0, min(1.0, d1[0] * d2[0] + d1[1] * d2[1]))
            th = math.acos(cosang)
            chord = math.hypot(B[0] - A[0], B[1] - A[1])
            if math.radians(15) < th < math.radians(175) and chord > EPS:
                r = chord / (2 * math.sin(th / 2))
                if r <= max_r * 1.05:
                    a2, b2 = a % n, b % n
                    out.append((a2, b2 if b2 > a2 else b2 + n))
        k = j
    return out


# ---- 184 Glätten / Knoten reduzieren ------------------------------------------------------------------------------
def _flatten_seg(p0, c1, c2, p1, curve):
    from . import corel
    if curve:
        return corel._flatten_cubic(p0, c1, c2, p1, 0.02)
    return [p1]


def _fit_run(sub, a, b, tol, keep_deg):
    """Segmente von Knoten a bis b (b > a, ohne Umlauf) neu anpassen. Rückgabe: neue Knotenliste für a..b."""
    from . import cutprep, vecedit as V
    ns = sub["nodes"]
    segs = V.segments(sub)
    pts = [_pt(ns[a])]
    breaks = [0]
    for k in range(a, b):
        _k, p0, c1, c2, p1, curve = segs[k]
        pts.extend(_flatten_seg(p0, c1, c2, p1, curve))
        if k + 1 < b and keep_deg is not None and turn_at(sub, k + 1) >= keep_deg:
            breaks.append(len(pts) - 1)
    breaks.append(len(pts) - 1)
    newn = [[ns[a][0], ns[a][1], ns[a][2], None, ns[a][4]]]
    for bi in range(len(breaks) - 1):
        i0, i1 = breaks[bi], breaks[bi + 1]
        piece = cutprep._densify(pts[i0:i1 + 1])
        clean = [piece[0]]
        for q in piece[1:]:
            if math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) > 1e-7:
                clean.append(q)
        if len(clean) < 2:
            continue
        ka = a if bi == 0 else None
        kb = b if bi == len(breaks) - 2 else None
        if ka is not None:
            t1 = tangent_out(sub, ka)
        else:                                                # an einer behaltenen Ecke: Richtung der Punkte
            j2 = min(len(clean) - 1, 2)
            t1 = _unit(clean[j2][0] - clean[0][0], clean[j2][1] - clean[0][1])
        ti = tangent_in(sub, kb) if kb is not None else None
        t2 = (-ti[0], -ti[1]) if ti is not None and ti != (0.0, 0.0) else \
            _unit(clean[max(0, len(clean) - 3)][0] - clean[-1][0], clean[max(0, len(clean) - 3)][1] - clean[-1][1])
        if t1 == (0.0, 0.0):
            t1 = _unit(clean[-1][0] - clean[0][0], clean[-1][1] - clean[0][1])
        if t2 == (0.0, 0.0):
            t2 = _unit(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1])
        if len(clean) == 2 or cutprep._is_line(clean, tol):
            bz = [(clean[0], clean[0], clean[-1], clean[-1])]
            lines = [True]
        else:
            bz = cutprep._fit(clean, t1, t2, tol)
            lines = [cutprep._is_line([q[0], q[1], q[2], q[3]], tol * 0.25) for q in bz]
        for j, (q, ln) in enumerate(zip(bz, lines)):
            if not ln:
                newn[-1][3] = (q[1][0], q[1][1])
            last = j == len(bz) - 1
            typ = ("corner" if (bi < len(breaks) - 2) else ns[b][4]) if last else "smooth"
            newn.append([q[3][0], q[3][1], None if ln else (q[2][0], q[2][1]), None, typ])
    newn[-1][0], newn[-1][1] = ns[b][0], ns[b][1]
    newn[-1][3] = ns[b][3]
    return newn


def smooth_subs(subs, which=None, tol=0.5, keep_deg=40.0):
    """Markierte Abschnitte (bzw. ganze Teilpfade, which None) mit Toleranz tol neu als Bézierkurven anpassen; Knoten
    mit Richtungswechsel ≥ keep_deg bleiben Ecken (None = alles glätten). Rückgabe: (Teilpfade, Knoten vorher, nachher)."""
    out = copy.deepcopy(subs)
    before = after = 0
    for si, sub in enumerate(out):
        n = len(sub["nodes"])
        if which is None:
            rs = [(0, n)] if sub["closed"] else [(0, n - 1)]
        else:
            rs = runs(sub, [k for (s, k) in which if s == si])
        rs = [r for r in rs if r[1] - r[0] >= 1]
        if not rs:
            continue
        for a, b in sorted(rs, key=lambda r: r[0], reverse=True):
            n = len(sub["nodes"])
            full = sub["closed"] and b - a >= n
            if b >= n or full:
                start = a
                if full and keep_deg is not None:            # ganzer Ring: an einer Ecke beginnen
                    cs = [k for k in range(n) if turn_at(sub, k) >= keep_deg]
                    if cs:
                        start = cs[0]
                rot = _rotated(sub, start % n)
                if full:                                     # Ring: Startknoten am Ende wiederholen
                    rot["nodes"].append(list(rot["nodes"][0]))
                    rot2 = dict(rot, closed=False)
                    m = len(rot["nodes"]) - 1
                    newn = _fit_run(rot2, 0, m, tol, keep_deg)
                    first, last = newn[0], newn[-1]
                    first[2] = last[2]
                    newn = newn[:-1]
                    before += n
                    after += len(newn)
                    sub["nodes"] = newn
                    continue
                newn = _fit_run(rot, 0, b - a, tol, keep_deg)
                before += b - a + 1
                after += len(newn)
                sub["nodes"] = newn + rot["nodes"][b - a + 1:]
                continue
            newn = _fit_run(sub, a, b, tol, keep_deg)
            before += b - a + 1
            after += len(newn)
            sub["nodes"] = sub["nodes"][:a] + newn + sub["nodes"][b + 1:]
    return out, before, after


# ---- 185 Knoten ausrichten ----------------------------------------------------------------------------------------
def align_nodes(subs, which, axis):
    """Markierte Knoten auf eine waagerechte (axis "h": gleiches y) bzw. senkrechte Linie (axis "v": gleiches x),
    Mittelwert; Anfasser wandern mit. Rückgabe: (Teilpfade, Anzahl)."""
    out = copy.deepcopy(subs)
    sel = [(s, k) for (s, k) in which if s < len(out) and k < len(out[s]["nodes"])]
    if len(sel) < 2:
        return out, 0
    i = 1 if axis == "h" else 0
    m = sum(out[s]["nodes"][k][i] for s, k in sel) / len(sel)
    for s, k in sel:
        nd = out[s]["nodes"][k]
        d = m - nd[i]
        nd[i] = m
        for h in (2, 3):
            if nd[h] is not None:
                q = list(nd[h])
                q[i] += d
                nd[h] = tuple(q)
    return out, len(sel)


# ---- 186 Knoten zusammenführen ------------------------------------------------------------------------------------
def merge_nodes(subs, which):
    """Zwei markierte Knoten zu einem in der Mitte: Nachbarn im selben Teilpfad, oder zwei Endknoten offener Teilpfade
    (werden dabei verbunden). Rückgabe: (Teilpfade, Text) – Text None bei Erfolg."""
    out = copy.deepcopy(subs)
    if len(which) != 2:
        return out, "Genau zwei Knoten markieren"
    (s1, k1), (s2, k2) = sorted(which)
    A, B = out[s1], out[s2]
    if s1 == s2:
        n = len(A["nodes"])
        adj = k2 == k1 + 1 or (A["closed"] and k1 == 0 and k2 == n - 1)
        ends = not A["closed"] and k1 == 0 and k2 == n - 1
        if adj and not ends:
            if A["closed"] and k1 == 0 and k2 == n - 1:
                k1, k2 = n - 1, 0
            p, q = A["nodes"][k1], A["nodes"][k2]
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            node = [mx, my, _shift(p[2], mx - p[0], my - p[1]), _shift(q[3], mx - q[0], my - q[1]), "corner"]
            if len(A["nodes"]) - 1 < (3 if A["closed"] else 2):
                return out, "Zu wenige Knoten übrig"
            if k2 == 0:                                     # Paar über den Anfang (letzter + erster)
                A["nodes"] = [node] + A["nodes"][1:-1]
            else:
                A["nodes"] = A["nodes"][:k1] + [node] + A["nodes"][k2 + 1:]
            return out, None
        if ends:                                            # Anfang und Ende desselben offenen Pfads: schließen
            p, q = A["nodes"][0], A["nodes"][-1]
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            node = [mx, my, _shift(q[2], mx - q[0], my - q[1]), _shift(p[3], mx - p[0], my - p[1]), "corner"]
            A["nodes"] = [node] + A["nodes"][1:-1]
            A["closed"] = True
            return out, None
        return out, "Die Knoten liegen nicht nebeneinander"
    if A["closed"] or B["closed"]:
        return out, "Zwei Knoten verschiedener Teilpfade: nur Endknoten offener Teilpfade"
    na, nb = len(A["nodes"]), len(B["nodes"])
    if k1 not in (0, na - 1) or k2 not in (0, nb - 1):
        return out, "Die markierten Knoten sind keine Endknoten"
    if k1 == 0:
        _reverse(A)
    if k2 != 0:
        _reverse(B)
    p, q = A["nodes"][-1], B["nodes"][0]
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    node = [mx, my, _shift(p[2], mx - p[0], my - p[1]), _shift(q[3], mx - q[0], my - q[1]), "corner"]
    A["nodes"] = A["nodes"][:-1] + [node] + B["nodes"][1:]
    del out[s2]
    return out, None


def _reverse(sub):
    sub["nodes"] = [[nd[0], nd[1], nd[3], nd[2], nd[4]] for nd in reversed(sub["nodes"])]


# ---- 187 Segment löschen ------------------------------------------------------------------------------------------
def delete_segment(subs, which):
    """Segment zwischen zwei benachbarten markierten Knoten entfernen; die Kontur ist dort offen.
    Rückgabe: (Teilpfade, Text) – Text None bei Erfolg."""
    out = copy.deepcopy(subs)
    if len(which) != 2:
        return out, "Genau zwei benachbarte Knoten markieren"
    (s1, k1), (s2, k2) = sorted(which)
    if s1 != s2:
        return out, "Die Knoten gehören zu verschiedenen Teilpfaden"
    sub = out[s1]
    ns = sub["nodes"]
    n = len(ns)
    if sub["closed"]:
        if k2 == k1 + 1:
            b = k2
        elif k1 == 0 and k2 == n - 1:
            b = 0
        else:
            return out, "Die Knoten liegen nicht nebeneinander"
        new = [list(x) for x in ns[b:] + ns[:b]]             # beginnt bei b, endet bei a
        new[0][2] = None
        new[-1][3] = None
        sub["nodes"] = new
        sub["closed"] = False
        return out, None
    if k2 != k1 + 1:
        return out, "Die Knoten liegen nicht nebeneinander"
    first = [list(x) for x in ns[:k1 + 1]]
    second = [list(x) for x in ns[k2:]]
    first[-1][3] = None
    second[0][2] = None
    parts = [p for p in (first, second) if len(p) >= 2]
    if not parts:
        del out[s1]
        return out, None
    out[s1:s1 + 1] = [dict(sub, nodes=p, closed=False) for p in parts]
    return out, None


# ---- 188 markierte Knoten transformieren --------------------------------------------------------------------------
def transform_nodes(subs, which, sx=1.0, sy=1.0, angle=0.0, origin=None):
    """Markierte Knoten (samt Anfassern) um origin (Standard: Mitte der markierten Knoten) skalieren und drehen.
    angle in Grad, positiv gegen den Uhrzeigersinn in Anzeigekoordinaten (y nach unten). Spiegeln = sx bzw. sy −1.
    Rückgabe: (Teilpfade, Anzahl)."""
    out = copy.deepcopy(subs)
    sel = [(s, k) for (s, k) in which if s < len(out) and k < len(out[s]["nodes"])]
    if not sel:
        return out, 0
    if origin is None:
        xs = [out[s]["nodes"][k][0] for s, k in sel]
        ys = [out[s]["nodes"][k][1] for s, k in sel]
        origin = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    ox, oy = origin
    a = math.radians(-angle)
    c, s_ = math.cos(a), math.sin(a)

    def tf(x, y):
        x, y = (x - ox) * sx, (y - oy) * sy
        return (ox + x * c - y * s_, oy + x * s_ + y * c)

    for s, k in sel:
        nd = out[s]["nodes"][k]
        nd[0], nd[1] = tf(nd[0], nd[1])
        for h in (2, 3):
            if nd[h] is not None:
                nd[h] = tf(*nd[h])
    return out, len(sel)
