"""Aufbereitung zum Schneiden (Folienplotter): Seiten aus reinen Flächen neu aufbauen mit
- gleichfarbige Objekte verschmelzen (corel._weld_groups),
- verdeckte Objekte entfernen (z. B. doppelte, deckungsgleiche Objekte verschiedener Farbe),
- weiße Flächen weglassen (aussparen: Weiß schneidet darunterliegende Farben frei, dann entfällt es),
- Kurven glätten (Linienzüge → Bézierkurven, Ecken bleiben Ecken),
- fast gleiche Farben vereinheitlichen (z. B. 124/172/180 und 123/173/179 → eine Farbe; wichtig für CoCut,
  wo jede Farbe ein eigener Schneide-Layer ist).
Voraussetzung: flache Seite (Text in Kurven, Linien in Objekte, Formen aufgelöst) – sonst bleibt die Seite
unverändert (corel.WeldSkip, Grund in der Statuszeile)."""
import math

import pikepdf

from . import corel
from .corel import _ins

DENSIFY = 1.0             # pt – lange gerade Stücke vor dem Anpassen unterteilen (sonst „bauchen“ Kurven aus)
SMOOTH_TOL = 0.1          # pt – erlaubte Abweichung der Bézierkurven vom Linienzug (≈ 0,035 mm)
CORNER_DEG = 40.0         # Richtungswechsel ab dem ein Knoten als Ecke gilt
HIDDEN_SHARE = 0.995      # Anteil der Fläche, der verdeckt sein muss, damit ein Objekt entfällt
WHITE_TOL = 0.02
DESPIKE = 0.03            # pt – morphologische Öffnung: alles schmaler als 2 × DESPIKE entfällt (Rückläufer)
REVERSAL_COS = -0.985     # Richtungsumkehr > ca. 170° gilt als Rückläufer (nur zum Zählen)


# ---------------------------------------------------------------------------
# Kurven glätten (Schneider, „An Algorithm for Automatically Fitting Digitized Curves“, Graphics Gems)
# ---------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _mul(a, s):
    return (a[0] * s, a[1] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _norm(a):
    d = math.hypot(a[0], a[1])
    return (a[0] / d, a[1] / d) if d > 1e-12 else (0.0, 0.0)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bez(b, t):
    mt = 1 - t
    return (mt ** 3 * b[0][0] + 3 * mt * mt * t * b[1][0] + 3 * mt * t * t * b[2][0] + t ** 3 * b[3][0],
            mt ** 3 * b[0][1] + 3 * mt * mt * t * b[1][1] + 3 * mt * t * t * b[2][1] + t ** 3 * b[3][1])


def _bez_d1(b, t):
    mt = 1 - t
    return (3 * (mt * mt * (b[1][0] - b[0][0]) + 2 * mt * t * (b[2][0] - b[1][0]) + t * t * (b[3][0] - b[2][0])),
            3 * (mt * mt * (b[1][1] - b[0][1]) + 2 * mt * t * (b[2][1] - b[1][1]) + t * t * (b[3][1] - b[2][1])))


def _bez_d2(b, t):
    mt = 1 - t
    return (6 * (mt * (b[2][0] - 2 * b[1][0] + b[0][0]) + t * (b[3][0] - 2 * b[2][0] + b[1][0])),
            6 * (mt * (b[2][1] - 2 * b[1][1] + b[0][1]) + t * (b[3][1] - 2 * b[2][1] + b[1][1])))


def _chord_params(pts):
    u = [0.0]
    for i in range(1, len(pts)):
        u.append(u[-1] + _dist(pts[i], pts[i - 1]))
    tot = u[-1] or 1.0
    return [x / tot for x in u]


def _generate(pts, u, t1, t2):
    p0, p3 = pts[0], pts[-1]
    c = [[0.0, 0.0], [0.0, 0.0]]
    x = [0.0, 0.0]
    for p, t in zip(pts, u):
        mt = 1 - t
        a1 = _mul(t1, 3 * mt * mt * t)
        a2 = _mul(t2, 3 * mt * t * t)
        c[0][0] += _dot(a1, a1)
        c[0][1] += _dot(a1, a2)
        c[1][1] += _dot(a2, a2)
        b0, b3 = mt ** 3 + 3 * mt * mt * t, 3 * mt * t * t + t ** 3
        tmp = _sub(p, _add(_mul(p0, b0), _mul(p3, b3)))
        x[0] += _dot(a1, tmp)
        x[1] += _dot(a2, tmp)
    c[1][0] = c[0][1]
    det = c[0][0] * c[1][1] - c[1][0] * c[0][1]
    seg = _dist(p0, p3)
    eps = 1e-6 * seg
    if abs(det) > 1e-12:
        al = (x[0] * c[1][1] - x[1] * c[0][1]) / det
        ar = (c[0][0] * x[1] - c[1][0] * x[0]) / det
    else:
        al = ar = 0.0
    if al < eps or ar < eps:
        al = ar = seg / 3.0
    return (p0, _add(p0, _mul(t1, al)), _add(p3, _mul(t2, ar)), p3)


def _max_err(pts, bez, u):
    worst, idx = 0.0, len(pts) // 2
    for i in range(1, len(pts) - 1):
        d = _dist(_bez(bez, u[i]), pts[i])
        if d > worst:
            worst, idx = d, i
    return worst, idx


def _reparam(pts, bez, u):
    out = []
    for p, t in zip(pts, u):
        q, q1, q2 = _bez(bez, t), _bez_d1(bez, t), _bez_d2(bez, t)
        num = _dot(_sub(q, p), q1)
        den = _dot(q1, q1) + _dot(_sub(q, p), q2)
        nt = t - num / den if abs(den) > 1e-12 else t
        out.append(min(1.0, max(0.0, nt)))
    return out


def _fit(pts, t1, t2, tol, depth=0):
    if len(pts) == 2:
        d = _dist(pts[0], pts[1]) / 3.0
        return [(pts[0], _add(pts[0], _mul(t1, d)), _add(pts[1], _mul(t2, d)), pts[1])]
    u = _chord_params(pts)
    bez = _generate(pts, u, t1, t2)
    err, split = _max_err(pts, bez, u)
    if err <= tol:
        return [bez]
    if err <= tol * 4:
        for _ in range(4):
            u = _reparam(pts, bez, u)
            bez = _generate(pts, u, t1, t2)
            err, split = _max_err(pts, bez, u)
            if err <= tol:
                return [bez]
    if depth > 30:
        return [(pts[i], pts[i], pts[i + 1], pts[i + 1]) for i in range(len(pts) - 1)]
    split = max(1, min(len(pts) - 2, split))
    tc = _norm(_sub(pts[split - 1], pts[split + 1]))
    if tc == (0.0, 0.0):
        tc = _norm(_sub(pts[split - 1], pts[split]))
    return (_fit(pts[:split + 1], t1, tc, tol, depth + 1)
            + _fit(pts[split:], _mul(tc, -1), t2, tol, depth + 1))


def _is_line(pts, tol):
    a, b = pts[0], pts[-1]
    d = _dist(a, b)
    if d < 1e-9:
        return False
    for p in pts[1:-1]:
        if abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / d > tol:
            return False
    return True


def _turn_deg(a, b, c):
    v1, v2 = _norm(_sub(b, a)), _norm(_sub(c, b))
    if v1 == (0.0, 0.0) or v2 == (0.0, 0.0):
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(v1, v2)))))


def _densify(seg, step=DENSIFY):
    """Zwischenpunkte auf langen Stücken, damit die Abweichung auch dort geprüft wird."""
    out = [seg[0]]
    for p, q in zip(seg, seg[1:]):
        d = _dist(p, q)
        k = min(200, int(d / step))
        for j in range(1, k + 1):
            t = j / (k + 1)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        out.append(q)
    return out


def fit_ring(coords, tol=SMOOTH_TOL):
    """Geschlossener Linienzug → [(Operator, Operanden)] mit Bézierkurven (c) und Geraden (l)."""
    pts = []
    for p in coords:
        if not pts or _dist(p, pts[-1]) > 1e-6:
            pts.append((float(p[0]), float(p[1])))
    if len(pts) > 1 and _dist(pts[0], pts[-1]) <= 1e-6:
        pts.pop()
    n = len(pts)
    if n < 3:
        return None
    corners = [i for i in range(n) if _turn_deg(pts[i - 1], pts[i], pts[(i + 1) % n]) >= CORNER_DEG]
    segs = []
    if not corners:
        # glatter Ring: an zwei Stellen teilen, dort Tangente aus den Nachbarn
        h = n // 2
        segs = [(0, h, False), (h, n, False)]
    else:
        for k, c in enumerate(corners):
            nxt = corners[(k + 1) % len(corners)]
            end = nxt if nxt > c else nxt + n
            segs.append((c, end, True))
    start = pts[segs[0][0] % n]
    out = [("m", start)]
    for a, b, at_corner in segs:
        seg = [pts[i % n] for i in range(a, b + 1)]
        if len(seg) < 2:
            continue
        if len(seg) == 2 or _is_line(seg, tol):
            out.append(("l", seg[-1]))
            continue
        seg = _densify(seg)
        if at_corner:
            t1 = _norm(_sub(seg[1], seg[0]))
            t2 = _norm(_sub(seg[-2], seg[-1]))
        else:
            ia, ib = a % n, b % n
            t1 = _norm(_sub(pts[(ia + 1) % n], pts[ia - 1]))
            t2 = _mul(_norm(_sub(pts[(ib + 1) % n], pts[ib - 1])), -1)
        for bz in _fit(seg, t1, t2, tol):
            if _is_line([bz[0], bz[1], bz[2], bz[3]], tol * 0.25):
                out.append(("l", bz[3]))
            else:
                out.append(("c", bz[1] + bz[2] + bz[3]))
    out.append(("h", ()))
    return _merge_lines(out, tol)


def _merge_lines(ops, tol):
    """Aufeinanderfolgende Geraden auf einer Linie zu einer zusammenfassen."""
    res = []
    prev_end = None          # Endpunkt vor dem letzten Element
    for op, v in ops:
        if op == "l" and res and res[-1][0] == "l" and prev_end is not None \
                and _is_line([prev_end, res[-1][1], v], tol * 0.5):
            res[-1] = ("l", v)
            continue
        if res:
            last = res[-1]
            prev_end = last[1] if last[0] in ("m", "l") else (last[1][4:6] if last[0] == "c" else prev_end)
        res.append((op, v))
    return res


def _ring_ops(coords, smooth):
    if smooth:
        r = fit_ring(coords)
        if r:
            ops = []
            for op, v in r:
                if op == "m" or op == "l":
                    ops.append(_ins([round(v[0], 3), round(v[1], 3)], op))
                elif op == "c":
                    ops.append(_ins([round(x, 3) for x in v], "c"))
                else:
                    ops.append(_ins([], "h"))
            return ops
    c = list(coords)[:-1]
    if len(c) < 3:
        return []
    return ([_ins([round(c[0][0], 3), round(c[0][1], 3)], "m")]
            + [_ins([round(x, 3), round(y, 3)], "l") for x, y in c[1:]] + [_ins([], "h")])


# ---------------------------------------------------------------------------
# Seite neu aufbauen
# ---------------------------------------------------------------------------
def _is_white(key):
    fam, vals = key[0], key[1]
    if isinstance(fam, tuple) and len(fam) == 2 and fam[0] in ("ICC",):      # ICC-basiert: nach Kanalzahl
        fam = {1: "gray", 3: "rgb", 4: "cmyk"}.get(fam[1], fam)
    elif isinstance(fam, tuple) and len(fam) == 1 and fam[0] in ("/CalRGB", "/CalGray"):
        fam = "rgb" if fam[0] == "/CalRGB" else "gray"
    if fam == "gray":
        return len(vals) == 1 and vals[0] >= 1 - WHITE_TOL
    if fam == "rgb":
        return len(vals) == 3 and min(vals) >= 1 - WHITE_TOL
    if fam == "cmyk":
        return len(vals) == 4 and max(vals) <= WHITE_TOL
    return False


def _covered(g, above):
    """Ist g (fast) vollständig von den Geometrien in above verdeckt?"""
    from shapely.ops import unary_union
    b = g.bounds
    cand = [h for h in above
            if not (h.bounds[0] > b[2] or h.bounds[2] < b[0] or h.bounds[1] > b[3] or h.bounds[3] < b[1])]
    if not cand:
        return False
    a = g.area
    if a <= 0:
        return True
    rest = g.difference(unary_union(cand)).area
    return rest <= a * (1 - HIDDEN_SHARE)


def _reversals(g):
    """Anzahl Knoten, an denen die Kontur fast auf der Stelle umkehrt."""
    n = 0
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon":
            continue
        for r in [p.exterior, *p.interiors]:
            c = list(r.coords)[:-1]
            m = len(c)
            for i in range(m):
                a, b, d = c[i - 1], c[i], c[(i + 1) % m]
                v1 = (b[0] - a[0], b[1] - a[1])
                v2 = (d[0] - b[0], d[1] - b[1])
                l1, l2 = math.hypot(*v1), math.hypot(*v2)
                if l1 > 1e-6 and l2 > 1e-6 and (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2) < REVERSAL_COS:
                    n += 1
    return n


def despike(g, d=DESPIKE):
    """Rückläufer und haarfeine Spitzen entfernen (Öffnung mit Gehrungsecken; Ecken bleiben scharf).
    Rückgabe (Geometrie, entfernte Rückläufer). Verschwindet die Form dabei, bleibt sie unverändert."""
    if g is None or g.is_empty or d <= 0:
        return g, 0
    before = _reversals(g)
    if not before:
        return g, 0
    try:
        h = g.buffer(-d, join_style=2, mitre_limit=20).buffer(d, join_style=2, mitre_limit=20)
    except Exception:
        return g, 0
    if h.is_empty or h.area < g.area * 0.5:
        return g, 0
    return h, max(0, before - _reversals(h))


TEXT_OVERLAP = 0.05       # pt² – Buchstabe überlappt ein gleichfarbiges Objekt → wird mit verschmolzen


def _text_exact(objs, st):
    """Umgewandelte Buchstaben mit ihren Originalkurven ausgeben (nicht abflachen/glätten), sofern sie kein
    anderes Objekt gleicher Farbe überlappen (sonst doppelter Schnitt → normal verschmelzen), nicht von
    Weiß beschnitten wurden und nicht von einem Beschneidungspfad angeschnitten sind. Farbe = vereinheitlichte Farbe der Gruppe."""
    texts = [o for o in objs if o.get("text") and not o.get("image") and not o.get("wcut")
             and not o.get("t_clipped")]
    if not texts:
        return
    try:
        from shapely.strtree import STRtree
        others = [o for o in objs if not o.get("image")]
        tree = STRtree([o["geom"] for o in others])
    except Exception:
        return
    for o in texts:
        g = o["geom"]
        hit = False
        for j in tree.query(g):
            p = others[int(j)]
            if p is o or p["ck"] != o["ck"]:
                continue
            try:
                if g.intersection(p["geom"]).area > TEXT_OVERLAP:
                    hit = True
                    break
            except Exception:
                hit = True
                break
        if hit:
            continue
        o["image"] = True                       # wie Bilder: unverändert durchreichen
        o["exact"] = True
        o["t_col"] = list(o["ops"])
        st["text_exact"] = st.get("text_exact", 0) + 1
        st["before"] -= 1
    # Buchstaben eines Wortes zu EINEM Pfad kombinieren (nicht verschmelzen – die Kurven bleiben exakt):
    # aufeinanderfolgende exakte Buchstaben mit gleicher Wortnummer, Farbe, Matrix und Füllregel
    out, head = [], None
    for o in objs:
        if o.get("exact"):
            sig = (o.get("t_word"), o["ck"], tuple(round(v, 6) for v in o["t_m"]), o["t_op"])
            if head is not None and head["t_sig"] == sig:
                head["t_raw"] = head["t_raw"] + o["t_raw"]
                try:
                    head["geom"] = head["geom"].union(o["geom"])
                except Exception:
                    pass
                continue
            o["t_sig"] = sig
            head = o
            st["text_words"] = st.get("text_words", 0) + 1
        else:
            head = None
        out.append(o)
    objs[:] = out
    for o in objs:
        if o.get("exact"):
            o["ops"] = o["t_pre"] + o["t_col"] + o["t_raw"] + \
                [pikepdf.ContentStreamInstruction([], pikepdf.Operator(o["t_op"])),
                 pikepdf.ContentStreamInstruction([], pikepdf.Operator("Q"))]


def prepare(pdf, weld=False, hidden=False, white=False, smooth=False):
    """Alle Seiten neu aufbauen. Rückgabe dict: before, after, white, hidden, curves, skipped [(Seite, Grund)]."""
    from shapely.ops import unary_union  # noqa: F401  (früher Fehler, falls shapely fehlt)
    st = {"before": 0, "after": 0, "white": 0, "hidden": 0, "skipped": [], "colors_merged": 0}
    for i, page in enumerate(pdf.pages):
        res = corel._page_resources(page.obj)
        try:
            objs = corel._weld_collect(pikepdf.parse_content_stream(page), res)
        except corel.WeldSkip as e:
            st["skipped"].append((i + 1, str(e)))
            continue
        except Exception as e:
            st["skipped"].append((i + 1, f"Fehler: {e}"))
            continue
        if not objs:
            continue
        st["before"] += sum(1 for o in objs if not o.get("image"))
        # fast gleiche Farben vereinheitlichen: alle Mitglieder bekommen die Farbbefehle des ersten
        st["images"] = st.get("images", 0) + sum(1 for o in objs if o.get("image") and not o.get("cut")
                                                 and not o.get("form") and not o.get("finish")
                                                 and not o.get("shade"))
        st["shades"] = st.get("shades", 0) + sum(1 for o in objs if o.get("shade"))
        st["cutlines"] = st.get("cutlines", 0) + sum(1 for o in objs if o.get("cut"))
        cmap = corel._cluster_colors([o["key"][:2] for o in objs if not o.get("image")])
        rep_ops = {}
        for o in objs:
            if o.get("image"):
                o["ck"] = o["key"]
                continue
            ck = cmap[o["key"][:2]] + o["key"][2:]
            if ck in rep_ops and o["key"] != rep_ops[ck][1]:
                st["colors_merged"] += 1
            rep_ops.setdefault(ck, (o["ops"], o["key"]))
            o["ck"] = ck
            o["ops"] = rep_ops[ck][0]
        # Bilder decken nichts ab (können transparent/weiß sein) und werden nie verändert
        opaque = lambda o: len(o["key"]) == 2 and not o.get("image")      # noqa: E731
        # Weiß aussparen und weglassen
        if white:
            keep = []
            for o in objs:
                if _is_white(o["ck"]) and opaque(o):
                    w = o["geom"]
                    for k in keep:
                        if not k.get("image") and k["geom"].intersects(w):
                            k["geom"] = k["geom"].difference(w)
                            k["wcut"] = True
                    st["white"] += 1
                else:
                    keep.append(o)
            objs = [o for o in keep if not o["geom"].is_empty and o["geom"].area > 1e-6]
        # verdeckte Objekte entfernen (von oben nach unten)
        if hidden:
            above, keep = [], []
            for o in reversed(objs):
                if not o.get("image") and _covered(o["geom"], above):
                    st["hidden"] += 1
                    continue
                g = o["geom"]
                if o.get("wcut") and g.geom_type == "MultiPolygon" and above:   # von Weiß zerteilt: verdeckte Teile weg
                    parts = [q for q in g.geoms if not _covered(q, above)]
                    if len(parts) < len(g.geoms):
                        from shapely.ops import unary_union as _uu
                        o["geom"] = _uu(parts)
                        st["hidden"] += 1
                keep.append(o)
                if opaque(o):
                    above.append(o["geom"])
            objs = list(reversed(keep))
            # doppelte Schneidekonturen (deckungsgleiche Linien) nur einmal
            seen, keep = [], []
            for o in objs:
                if o.get("cut") and o["geom"] is not None:
                    g = o["geom"]
                    if any(g.intersection(h).area >= 0.98 * max(g.area, h.area) for h in seen
                           if h.bounds[0] <= g.bounds[2] and g.bounds[0] <= h.bounds[2]
                           and h.bounds[1] <= g.bounds[3] and g.bounds[1] <= h.bounds[3]):
                        st["hidden"] += 1
                        continue
                    seen.append(g)
                keep.append(o)
            objs = keep
        _text_exact(objs, st)
        if weld:
            groups = corel._weld_groups(objs)
        else:
            groups = []
            for o in objs:
                if o.get("image"):
                    groups.append((o["ops"], None, 1))
                    continue
                g = corel.close_hairlines(o["geom"].buffer(0))
                if corel.WELD_SIMPLIFY:
                    g = g.simplify(corel.WELD_SIMPLIFY, preserve_topology=True)
                groups.append((o["ops"], g, 1))
        new = [_ins([], "q")]
        n_out = 0
        for ops, g, _n in groups:
            if g is None:            # Bild / Schneidekontur unverändert
                new += list(ops)
                continue
            g, nsp = despike(g)
            st["spikes"] = st.get("spikes", 0) + nsp
            polys = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]
            if not polys:
                continue
            new.append(_ins([], "q"))
            new += list(ops)
            # 274: alle Teile einer Gruppe (ein Ausgangsobjekt bzw. durchs Verschmelzen verbundene Objekte) als EIN
            # Pfad – Kombinationen aus PrimeView/der Vorlage bleiben im Editor, in CorelDRAW und CoCut erhalten
            for poly in polys:
                for ring in [poly.exterior, *poly.interiors]:
                    new += _ring_ops(ring.coords, smooth)
            new.append(_ins([], "f*"))
            n_out += 1
            new.append(_ins([], "Q"))
        new.append(_ins([], "Q"))
        page.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(new))
        st["after"] += n_out
    return st
