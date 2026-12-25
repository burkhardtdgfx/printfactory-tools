"""Umrissansicht: Pfade, Schnittkonturen in Spotfarbe und doppelte Konturen.

- Grundlinien: Ghostscript (pdfwrite, Text in Pfade gewandelt) + PyMuPDF get_drawings()
- Spotfarben-Konturen und Doppelkonturen: aus der Pfadgeometrie der Preflight-Analyse
  (dort sind die Farbraumnamen bekannt).
"""
import math
import os
import re
import subprocess
import threading

from .geometry import MM_PER_PT

PROCESS = ("Cyan", "Magenta", "Yellow", "Black", "All", "None")

# Typische Namen für Schneide-, Stanz-, Rill- und Falzkonturen
CUT_RE = re.compile(r"cut|contour|kontur|stanz|thru|kiss|crease|rill|nut|perf|die|schneid|"
                    r"schnitt|plot|falz|fold|zund|zünd|laser|fräs|fraes|route|score|ritz",
                    re.IGNORECASE)


# Weiß und Lack (Effektfarben, z. B. Roland RDG_WHITE / RDG_GLOSS / RDG_PRIMER beim LEC2)
WHITE_RE = re.compile(r"white|wei(ß|ss)|blanc|bianco", re.IGNORECASE)
VARNISH_RE = re.compile(r"varnish|(?<!b)lack|gloss|glanz|matte\b|primer|coating|spotlack|uv[-_ ]?lack",
                        re.IGNORECASE)


def finish_kind(name):
    """'white' (Weiß), 'varnish' (Lack/Primer) oder None."""
    if not name or is_cut_name(name) and not WHITE_RE.search(name):
        return None
    if WHITE_RE.search(name):
        return "white"
    if VARNISH_RE.search(name):
        return "varnish"
    return None


def finish_spots(o):
    """[(Spotfarbe, Art, 'fill'|'stroke')] eines Objekts in Weiß/Lack mit Tonwert > 0."""
    out = []
    for key in ("fill", "stroke"):
        col = o.get(key)
        names = spot_names(col)
        if not names:
            continue
        vals = col[2] or ()
        for k, n in enumerate(col[3] or ()):
            kind = finish_kind(n)
            if kind is None or n not in names:
                continue
            v = vals[k] if k < len(vals) else 1
            try:
                if float(v) <= 0.001:
                    continue
            except (TypeError, ValueError):
                pass
            out.append((n, kind, key))
    return out


def spot_names(color):
    """Spotfarbennamen eines Farb-Tupels (Familie, Bezeichnung, Werte, Kanalnamen)."""
    if not color or color[0] != "Spot":
        return ()
    return tuple(n for n in (color[3] or ()) if n not in PROCESS)


def is_cut_name(name):
    return bool(CUT_RE.search(name or ""))


def contour_spot(o):
    """Spotfarbe der Kontur eines Pfadobjekts (oder der Fläche, wenn kein Kontur)."""
    if not o.get("geo"):
        return None
    names = spot_names(o.get("stroke"))
    if names:
        return names[0]
    names = spot_names(o.get("fill"))
    return names[0] if names else None


def path_length_mm(o):
    total = 0.0
    for closed, pts in o.get("geo") or ():
        seq = list(pts) + ([pts[0]] if closed and len(pts) > 2 else [])
        for (x0, y0), (x1, y1) in zip(seq, seq[1:]):
            total += math.hypot(x1 - x0, y1 - y0)
    return total * MM_PER_PT


def _segments(o):
    for a, b, _sub, _pos, _per in _segments_pos(o):
        yield a, b


def _segments_pos(o):
    """Segmente mit Lage im Pfad: (a, b, Teilpfad, Position der Mitte entlang des Pfads,
    Umfang bei geschlossenen Teilpfaden bzw. None) – Längen in pt."""
    for sub, (closed, pts) in enumerate(o.get("geo") or ()):
        seq = list(pts) + ([pts[0]] if closed and len(pts) > 2 else [])
        segs, pos = [], 0.0
        for a, b in zip(seq, seq[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L > 0.05:
                segs.append((a, b, pos + L / 2))
            pos += L
        per = pos if closed else None
        for a, b, mid in segs:
            yield a, b, sub, mid, per


# Rücklauf im selben Pfad auf so kurzer Strecke ist keine doppelte Kontur, sondern eine
# Spitze/ein Knick an einem Knoten (Griff zeigt zurück) – der Plotter fährt dort nur
# Bruchteile eines Millimeters zurück.
LOCAL_BACKTRACK_PT = 6.0 / 25.4 * 72
DBIN = 40.0          # pt, Klassenbreite für den Geradenabstand in der Vorauswahl


def find_overlaps(objects, angle_tol_deg=0.6, dist_tol=0.25, min_len=0.7):
    """Übereinanderliegende Konturabschnitte gleicher Spotfarbe (doppeltes Schneiden).

    Rückgabe: {Spotfarbe: [(p, q), …]} – überlappende Stücke in PDF-Koordinaten.
    """
    by_name = {}
    for idx, o in enumerate(objects):
        if o.get("stroke") is None:
            continue
        names = spot_names(o.get("stroke"))
        if not names:
            continue
        for a, b, sub, mid, per in _segments_pos(o):
            by_name.setdefault(names[0], []).append((idx, a, b, sub, mid, per))
    result = {}
    abin = math.radians(1.0)
    for name, segs in by_name.items():
        if len(segs) > 60000:
            segs = segs[:60000]
        buckets = {}
        prepared = []
        tol = math.radians(angle_tol_deg)
        for k, (idx, a, b, sub, mid, per) in enumerate(segs):
            dx, dy = b[0] - a[0], b[1] - a[1]
            th = math.atan2(dy, dx) % math.pi
            if th > math.pi - tol:          # fast waagerecht: einheitlich um 0 herum
                th -= math.pi
            ux, uy = math.cos(th), math.sin(th)
            d = -uy * a[0] + ux * a[1]
            t0, t1 = sorted((ux * a[0] + uy * a[1], ux * b[0] + uy * b[1]))
            prepared.append((idx, th, d, t0, t1, ux, uy, sub, mid, per, a, b))
            # grobe Vorauswahl: d hängt bei leicht verschiedenem Winkel vom Abstand zum
            # Ursprung ab (große Formate!) – deshalb weite Klassen, genau geprüft wird unten
            key = (math.floor(th / abin), math.floor(d / DBIN))
            buckets.setdefault(key, []).append(k)
        pieces = []
        for k, (idx, th, d, t0, t1, ux, uy, sub, mid, per, a, b) in enumerate(prepared):
            ka, kd = math.floor(th / abin), math.floor(d / DBIN)
            for da in (-1, 0, 1):
                for dd in (-1, 0, 1):
                    for j in buckets.get((ka + da, kd + dd), ()):
                        if j <= k:
                            continue
                        idx2, th2, _d2, _s0, _s1, _, _, sub2, mid2, _p, a2, b2 = prepared[j]
                        if abs(th - th2) > tol:
                            continue
                        # zweites Stück auf die Gerade des ersten projizieren (gleiche Achse!)
                        e0 = -uy * a2[0] + ux * a2[1] - d
                        e1 = -uy * b2[0] + ux * b2[1] - d
                        if abs(e0) > dist_tol or abs(e1) > dist_tol:
                            continue
                        s0, s1 = sorted((ux * a2[0] + uy * a2[1], ux * b2[0] + uy * b2[1]))
                        if idx2 == idx and sub2 == sub:
                            gap = abs(mid - mid2)
                            if per:
                                gap = min(gap, per - gap)
                            if gap < LOCAL_BACKTRACK_PT:
                                continue
                        lo, hi = max(t0, s0), min(t1, s1)
                        if hi - lo < min_len:
                            continue
                        pieces.append(((ux * lo - uy * d, uy * lo + ux * d),
                                       (ux * hi - uy * d, uy * hi + ux * d)))
        if pieces:
            result[name] = pieces
    return result


def overlap_length_mm(pieces):
    """Länge, die mehrfach geschnitten wird (übereinanderliegende Stücke nur einmal gezählt)."""
    lines = {}
    for p, q in pieces:
        th = math.atan2(q[1] - p[1], q[0] - p[0]) % math.pi
        if th > math.pi - 0.01:
            th -= math.pi
        ux, uy = math.cos(th), math.sin(th)
        d = -uy * p[0] + ux * p[1]
        t0, t1 = sorted((ux * p[0] + uy * p[1], ux * q[0] + uy * q[1]))
        lines.setdefault((round(th / 0.01), round(d / 0.3)), []).append((t0, t1))
    total = 0.0
    for iv in lines.values():
        iv.sort()
        cs, ce = iv[0]
        for a, b in iv[1:]:
            if a <= ce:
                ce = max(ce, b)
            else:
                total += ce - cs
                cs, ce = a, b
        total += ce - cs
    return total * MM_PER_PT


def piece_boxes(pieces, grow=2.0, limit=300):
    out = []
    for p, q in pieces[:limit]:
        out.append((min(p[0], q[0]) - grow, min(p[1], q[1]) - grow,
                    max(p[0], q[0]) + grow, max(p[1], q[1]) + grow))
    return out


# ---------------------------------------------------------------------------
# Grundlinien aller Objekte über Ghostscript (Text als Pfade)
# ---------------------------------------------------------------------------

class OutlineSource:
    """Erzeugt je Seite die Umrisse (Polylinien in PDF-Koordinaten) und cached sie."""

    def __init__(self, gs_exe, work, resolve=None):
        self.gs = gs_exe
        self.work = work
        self.resolve = resolve      # PDF -> bereinigte Arbeitskopie (Schriften, Spotfarben)
        self.cache = {}
        self.lock = threading.Lock()

    def page(self, pdf_path, pno, cancel=None):
        key = (pdf_path, os.path.getmtime(pdf_path), pno)
        with self.lock:
            if key in self.cache:
                return self.cache[key]
        data = self._build(pdf_path, pno, cancel)
        if data is not None:
            with self.lock:
                if len(self.cache) > 40:
                    self.cache.clear()
                self.cache[key] = data
        return data

    def _build(self, pdf_path, pno, cancel):
        import pymupdf
        from .preflight import bezier_points
        from .render import _gs_path, _permits
        from .gslocate import no_window
        os.makedirs(self.work, exist_ok=True)
        out = os.path.join(self.work, f"outl_{threading.get_ident()}_{pno}.pdf")
        if self.resolve is not None:
            try:
                pdf_path = self.resolve(pdf_path)
            except Exception:
                pass
        src = _gs_path(pdf_path)
        cmd = [self.gs, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite",
               "-dNoOutputFonts", "-dAutoRotatePages=/None", "-dCompatibilityLevel=1.7",
               f"-dFirstPage={pno}", f"-dLastPage={pno}"] + _permits(pdf_path, out) + \
              ["-sOutputFile=" + _gs_path(out), src]
        r = subprocess.run(cmd, capture_output=True, **no_window())
        if cancel is not None and cancel.is_set():
            return None
        if r.returncode != 0 or not os.path.isfile(out):
            raise RuntimeError("Umrisse konnten nicht erzeugt werden:\n" +
                               (r.stderr or r.stdout or b"").decode("latin-1", "replace")[-600:])
        try:
            doc = pymupdf.open(out)
            pg = doc[0]
            # PyMuPDF-Koordinaten (oben links, ohne /Rotate) -> PDF-Benutzerraum der Ausgabe
            inv = ~pg.transformation_matrix
            mb = pg.mediabox
            polys = []
            for d in pg.get_drawings():
                cur = None
                for it in d["items"]:
                    kind = it[0]
                    if kind == "l":
                        p, q = it[1], it[2]
                        pts = [p, q]
                    elif kind == "c":
                        p0, c1, c2, p3 = it[1], it[2], it[3], it[4]
                        pts = [p0] + [pymupdf.Point(x, y) for x, y in
                                      bezier_points((p0.x, p0.y), (c1.x, c1.y),
                                                    (c2.x, c2.y), (p3.x, p3.y))]
                    elif kind == "re":
                        rc = it[1]
                        polys.append([True, [(p * inv) for p in (rc.tl, rc.tr, rc.br, rc.bl)]])
                        cur = None
                        continue
                    elif kind == "qu":
                        qd = it[1]
                        polys.append([True, [(p * inv) for p in (qd.ul, qd.ur, qd.lr, qd.ll)]])
                        cur = None
                        continue
                    else:
                        continue
                    pts = [p * inv for p in pts]
                    if cur is not None and abs(cur[1][-1].x - pts[0].x) < 1e-3 \
                            and abs(cur[1][-1].y - pts[0].y) < 1e-3:
                        cur[1].extend(pts[1:])
                    else:
                        cur = [False, pts]
                        polys.append(cur)
                if d.get("closePath") and cur is not None:
                    cur[0] = True
            images = []
            for info in pg.get_image_info():
                tr = info.get("transform")
                if tr is None:
                    continue
                m = pymupdf.Matrix(tr)
                corners = [pymupdf.Point(0, 0) * m, pymupdf.Point(1, 0) * m,
                           pymupdf.Point(1, 1) * m, pymupdf.Point(0, 1) * m]
                images.append([p * inv for p in corners])
            ox, oy = mb.x0, mb.y0
            conv = lambda p: (p.x - ox, p.y - oy)
            data = {
                "polys": [(c, [conv(p) for p in pts]) for c, pts in polys if len(pts) > 1],
                "images": [[conv(p) for p in q] for q in images],
                "media": (mb.width, mb.height),
            }
            doc.close()
            return data
        finally:
            try:
                os.remove(out)
            except OSError:
                pass
