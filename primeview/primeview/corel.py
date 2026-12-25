"""PDF für CorelDRAW aufbereiten („Speichern für CorelDRAW“).

CorelDRAW (getestet 2019) lehnt manche PDFs mit „Ungültiges Dateiformat“ ab, die alle anderen
Programme anzeigen – z. B. Canva-PDFs (Tagged PDF, Marked Content über q/Q-Grenzen hinweg nicht
sauber verschachtelt). Stufen:

  clean_structure   Marked Content (BMC/BDC/EMC/MP/DP) aus allen Inhalten entfernen, Strukturbaum,
                    MarkInfo, Lesezeichen, XMP-Metadaten, Output Intents, StructParents, Tabs und
                    leere Annots entfernen. Text bleibt Text, Farben und Spotfarben bleiben.
  inline_forms      Form-XObjects in den Seiteninhalt einsetzen (für PrintFactory bleiben transparent
                    aufgerufene Gruppen erhalten).
  fix_fonts         Eingebettete TrueType-Schriften: Konturen, die mit einem Kurven-Kontrollpunkt
                    beginnen, so umsortieren, dass sie auf einem Linienpunkt beginnen (gleiche Form).
                    CorelDRAW wandelt solche Zeichen sonst fehlerhaft in Kurven um (z. B. „c“ in
                    MavenPro-Bold aus Canva).
  strokes_to_fills  Konturen in gefüllte Flächen umwandeln (wie CorelDRAW „Kontur in Objekt
                    umwandeln“); Haarlinien (Linienbreite 0) und Muster-Konturen bleiben Linien.

Gespeichert wird ohne Objektströme als PDF 1.4.
"""
import math
import re

import pikepdf

CSI = pikepdf.ContentStreamInstruction
OP = pikepdf.Operator
_MC = {"BMC", "BDC", "EMC", "MP", "DP"}


def _ins(ops, op):
    return CSI(list(ops), OP(op))


def _page_resources(page_obj):
    node, k = page_obj, 0
    while node is not None and k < 50:
        if "/Resources" in node:
            return node.get("/Resources")
        node = node.get("/Parent")
        k += 1
    return None


def _forms(res):
    out = []
    if not isinstance(res, pikepdf.Dictionary):
        return out
    xd = res.get("/XObject")
    if not isinstance(xd, pikepdf.Dictionary):
        return out
    for k in list(xd.keys()):
        x = xd[k]
        try:
            if str(x.get("/Subtype")) == "/Form":
                out.append((k, x))
        except Exception:
            continue
    return out


def _each_content(pdf, fn):
    """fn(instrs, resources, pdf) -> neue Befehlsliste oder None; für Seiten und alle Formen."""
    done = set()

    def form(x, depth):
        try:
            key = x.objgen
        except Exception:
            key = None
        if key in done or depth > 12:
            return
        done.add(key)
        res = x.get("/Resources")
        try:
            new = fn(pikepdf.parse_content_stream(x), res, pdf)
        except Exception:
            new = None
        if new is not None:
            x.write(pikepdf.unparse_content_stream(new))
        for _k, f2 in _forms(res):
            form(f2, depth + 1)

    for page in pdf.pages:
        res = _page_resources(page.obj)
        try:
            new = fn(pikepdf.parse_content_stream(page), res, pdf)
        except Exception:
            new = None
        if new is not None:
            page.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(new))
        for _k, f in _forms(res):
            form(f, 1)


# ---------------------------------------------------------------------------
# 1. Struktur bereinigen
# ---------------------------------------------------------------------------
def _own_layer_bdc(ins):
    """`/OC /PVL… BDC` – Ebenenblock von PrimeView (layers.py)."""
    try:
        return (str(ins.operator) == "BDC" and len(ins.operands) >= 2 and str(ins.operands[0]) == "/OC"
                and str(ins.operands[1]).startswith("/PVL"))
    except Exception:
        return False


def clean_structure(pdf, keep_layers=False):
    """Struktur für CorelDRAW bereinigen. keep_layers: Ebenenblöcke von PrimeView (`/OC /PVL… BDC … EMC`, sauber
    verschachtelt auf Seitenebene) bleiben – CorelDRAW übernimmt sie als Ebenen (seit 1.9.4); sonstiger Marked Content
    wird entfernt (z. B. von Canva über q/Q-Grenzen geschrieben, „Ungültiges Dateiformat“)."""
    root = pdf.Root
    for k in ("/StructTreeRoot", "/MarkInfo", "/Outlines", "/Metadata", "/OutputIntents",
              "/ViewerPreferences", "/Lang", "/PageMode", "/PieceInfo"):
        if k in root:
            del root[k]

    def strip(instrs, _res, _pdf):
        if not keep_layers:
            new = [i for i in instrs if not (isinstance(i, CSI) and str(i.operator) in _MC)]
            return new if len(new) != len(instrs) else None
        new, stack = [], []
        for i in instrs:
            op = str(i.operator) if isinstance(i, CSI) else ""
            if op in ("BMC", "BDC"):
                keep = _own_layer_bdc(i)
                stack.append(keep)
                if keep:
                    new.append(i)
                continue
            if op == "EMC":
                if stack and stack.pop():
                    new.append(i)
                continue
            if op in ("MP", "DP"):
                continue
            new.append(i)
        return new if len(new) != len(instrs) else None
    _each_content(pdf, strip)
    for page in pdf.pages:
        o = page.obj
        for k in ("/StructParents", "/Tabs", "/Metadata", "/PieceInfo"):
            if k in o:
                del o[k]
        if "/Annots" in o:
            try:
                if len(o.Annots) == 0:
                    del o["/Annots"]
                else:
                    for a in o.Annots:
                        if "/StructParent" in a:
                            del a["/StructParent"]
            except Exception:
                pass
    seen = set()
    for page in pdf.pages:
        for _k, x in _forms(_page_resources(page.obj)):
            stack = [x]
            while stack:
                f = stack.pop()
                if f.objgen in seen:
                    continue
                seen.add(f.objgen)
                for k in ("/StructParent", "/StructParents", "/Metadata", "/PieceInfo"):
                    if k in f:
                        del f[k]
                stack.extend(f2 for _k2, f2 in _forms(f.get("/Resources")))


# ---------------------------------------------------------------------------
# 1b. Schriften: Konturbeginn auf Linienpunkt
# ---------------------------------------------------------------------------
def _fix_glyf(tt):
    from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
    glyf = tt["glyf"]
    n = 0
    for name in tt.getGlyphOrder():
        g = glyf[name]
        if g.isComposite() or g.numberOfContours <= 0:
            continue
        coords, flags = list(g.coordinates), list(g.flags)
        nc, nf, start, changed = [], [], 0, False
        for e in g.endPtsOfContours:
            c, f = coords[start:e + 1], flags[start:e + 1]
            if f and not (f[0] & 1):
                k = next((i for i, fl in enumerate(f) if fl & 1), None)
                if k is not None:
                    c, f, changed = c[k:] + c[:k], f[k:] + f[:k], True
            nc += c
            nf += f
            start = e + 1
        if changed:
            g.coordinates = GlyphCoordinates(nc)
            g.flags = bytearray(nf)
            n += 1
    return n


def fix_fonts(pdf):
    """Gibt die Anzahl korrigierter Zeichen zurück (Fehler in einzelnen Schriften werden übergangen)."""
    import io
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return 0
    total, done = 0, set()
    for obj in pdf.objects:
        try:
            if not (isinstance(obj, pikepdf.Dictionary) and obj.get("/Type") == "/FontDescriptor"
                    and "/FontFile2" in obj):
                continue
            ff = obj.FontFile2
            if ff.objgen in done:
                continue
            done.add(ff.objgen)
            tt = TTFont(io.BytesIO(ff.read_bytes()))
            if "glyf" not in tt:
                continue
            n = _fix_glyf(tt)
            if n:
                buf = io.BytesIO()
                tt.save(buf)
                data = buf.getvalue()
                ff.write(data)
                ff.Length1 = len(data)
                total += n
        except Exception:
            continue
    return total


# ---------------------------------------------------------------------------
# 2. Formen auflösen
# ---------------------------------------------------------------------------
_OPCAT = {"gs": "/ExtGState", "Tf": "/Font", "Do": "/XObject", "cs": "/ColorSpace",
          "CS": "/ColorSpace", "sh": "/Shading", "scn": "/Pattern", "SCN": "/Pattern"}


def _bm_normal(gs):
    """Setzt der Grafikzustand ausdrücklich die Füllmethode „Normal“?"""
    if "/BM" not in gs:
        return False
    b = gs.get("/BM")
    b = str(b[0]) if isinstance(b, pikepdf.Array) and len(b) else str(b)
    return b in ("/Normal", "/Compatible")


def _inline_once(instrs, res, pdf, counter, keep_groups=False):
    """Formen einsetzen. keep_groups: Formen, die mit Deckkraft < 1 bzw. Füllmethode aufgerufen werden
    oder eine Knockout-Gruppe sind, bleiben Form-XObjects – eingesetzt würde aus der Gruppentransparenz
    eine Transparenz je Objekt (Überlappungen innerhalb der Gruppe scheinen durch)."""
    if not isinstance(res, pikepdf.Dictionary):
        return None
    xd = res.get("/XObject")
    if not isinstance(xd, pikepdf.Dictionary):
        return None
    out, changed = [], False
    # Deckkraft des Aufrufers verfolgen: eine Form wird oft als Gruppe mit ca < 1 aufgerufen (Canva), ihr
    # Inhalt setzt aber selbst wieder ca 1 – nach dem Einsetzen ginge die Transparenz verloren. Deshalb
    # werden die Grafikzustände der eingesetzten Form mit der Deckkraft des Aufrufers multipliziert.
    ca = CA = 1.0
    bm = False
    bmn = None                  # Füllmethode des Aufrufers (Name), z. B. /Multiply
    sm = False                  # 348: Aufrufer setzt eine weiche Maske (SMask-Dictionary, z. B. Verlaufsweiche)
    astack = []
    for ins in instrs:
        if isinstance(ins, CSI):
            op0 = str(ins.operator)
            if op0 == "q":
                astack.append((ca, CA, bm, bmn, sm))
            elif op0 == "Q" and astack:
                ca, CA, bm, bmn, sm = astack.pop()
            elif op0 == "gs" and ins.operands:
                gsd0 = res.get("/ExtGState")
                e0 = gsd0.get(ins.operands[0]) if isinstance(gsd0, pikepdf.Dictionary) else None
                if isinstance(e0, pikepdf.Dictionary):
                    try:
                        ca = float(e0.get("/ca")) if "/ca" in e0 else ca
                        CA = float(e0.get("/CA")) if "/CA" in e0 else CA
                        if "/BM" in e0:
                            b0 = e0.get("/BM")
                            b0 = str(b0[0]) if isinstance(b0, pikepdf.Array) and len(b0) else str(b0)
                            bm = b0 not in ("/Normal", "/Compatible")
                            bmn = pikepdf.Name(b0) if bm else None
                        if "/SMask" in e0:
                            sm = isinstance(e0.get("/SMask"), pikepdf.Dictionary)
                    except Exception:
                        pass
        if isinstance(ins, CSI) and str(ins.operator) == "Do" and ins.operands:
            name = ins.operands[0]
            x = xd.get(name)
            if x is not None and str(x.get("/Subtype")) == "/Form" and keep_groups:
                knock = False
                try:
                    grp = x.get("/Group")
                    knock = isinstance(grp, pikepdf.Dictionary) and bool(grp.get("/K", False))
                except Exception:
                    pass
                if ca < 1.0 or CA < 1.0 or bm or knock or sm:
                    out.append(ins)          # Gruppe bleibt erhalten
                    continue
            if x is not None and str(x.get("/Subtype")) == "/Form":
                counter[0] += 1
                pre = f"/F{counter[0]}_"
                out.append(_ins([], "q"))
                if "/Matrix" in x:
                    out.append(_ins([float(v) for v in x.Matrix], "cm"))
                try:
                    bb = [float(v) for v in x.BBox]
                    out += [_ins([bb[0], bb[1], bb[2] - bb[0], bb[3] - bb[1]], "re"),
                            _ins([], "W"), _ins([], "n")]
                except Exception:
                    pass
                fr = x.get("/Resources")
                ren = {}
                if isinstance(fr, pikepdf.Dictionary):
                    for cat in list(fr.keys()):
                        d = fr[cat]
                        if not isinstance(d, pikepdf.Dictionary):
                            continue
                        if cat not in res or not isinstance(res[cat], pikepdf.Dictionary):
                            res[cat] = pikepdf.Dictionary()
                        for k in list(d.keys()):
                            nk = pre + k[1:]
                            v = d[k]
                            sm_off = sm and cat == "/ExtGState" and isinstance(v, pikepdf.Dictionary) \
                                and "/SMask" in v and not isinstance(v.get("/SMask"), pikepdf.Dictionary)
                            if cat == "/ExtGState" and isinstance(v, pikepdf.Dictionary) and (
                                    ((ca < 1.0 or CA < 1.0) and ("/ca" in v or "/CA" in v)) or (bmn is not None and
                                                                                               _bm_normal(v)) or sm_off):
                                try:
                                    v = pikepdf.Dictionary({kk: vv for kk, vv in v.items()})
                                    if sm_off:
                                        # 348: Form mit weicher Maske aufgerufen (Verlaufsweiche), ihr Inhalt setzt
                                        # „/SMask /None“ – eingesetzt hebt das die Maske des Aufrufers auf; ohne den
                                        # Schlüssel gilt sie weiter (im Koordinatensystem des Aufrufers)
                                        del v["/SMask"]
                                    if "/ca" in v and ca < 1.0:
                                        v["/ca"] = round(float(v["/ca"]) * ca, 4)
                                    if "/CA" in v and CA < 1.0:
                                        v["/CA"] = round(float(v["/CA"]) * CA, 4)
                                    if bmn is not None and _bm_normal(v):
                                        # Gruppe mit Füllmethode (z. B. Multiplizieren) eingesetzt: ihr Inhalt setzt
                                        # selbst „Normal“ – sonst deckt er nach dem Einsetzen statt zu multiplizieren
                                        v["/BM"] = bmn
                                except Exception:
                                    v = d[k]
                            res[cat][nk] = v
                            ren[(cat, k)] = nk
                for fi in pikepdf.parse_content_stream(x):
                    if isinstance(fi, CSI):
                        op = str(fi.operator)
                        ops = list(fi.operands)
                        cat = _OPCAT.get(op)
                        if cat:
                            ops = [pikepdf.Name(ren[(cat, str(a))]) if isinstance(a, pikepdf.Name)
                                   and (cat, str(a)) in ren else a for a in ops]
                        out.append(CSI(ops, fi.operator))
                    else:
                        out.append(fi)
                out.append(_ins([], "Q"))
                changed = True
                continue
        out.append(ins)
    return out if changed else None


def inline_forms(pdf, keep_groups=False):
    """Form-XObjects (auch verschachtelt) in den Seiteninhalt einsetzen; mit keep_groups bleiben
    transparent aufgerufene Gruppen erhalten (siehe _inline_once). Rückgabe: Anzahl erhaltener Gruppen."""
    counter = [0]
    kept = 0
    for page in pdf.pages:
        o = page.obj
        res = _page_resources(o)
        if res is None:
            continue
        # eigene Kopie der Ressourcen (geerbte bzw. mit anderen Seiten geteilte bleiben unverändert)
        res = pikepdf.Dictionary({k: (pikepdf.Dictionary({kk: vv for kk, vv in v.items()}) if isinstance(v, pikepdf.Dictionary)
                                      else v) for k, v in res.items()})
        o["/Resources"] = res
        instrs = pikepdf.parse_content_stream(page)
        changed = False
        for _round in range(12):
            new = _inline_once(instrs, res, pdf, counter, keep_groups)
            if new is None:
                break
            instrs, changed = new, True
        used = {str(i.operands[0]) for i in instrs
                if isinstance(i, CSI) and str(i.operator) == "Do" and i.operands}
        if changed:
            o["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(instrs))
            # eingesetzte Formen nicht mehr in den Ressourcen führen
            xd = res.get("/XObject")
            if isinstance(xd, pikepdf.Dictionary):
                for k, _x in _forms(res):
                    if str(k) not in used:
                        del xd[k]
        kept += sum(1 for k, _x in _forms(res) if str(k) in used)
    return kept


# ---------------------------------------------------------------------------
# 3. Konturen in Flächen
# ---------------------------------------------------------------------------
class _GS:
    __slots__ = ("w", "J", "j", "M", "dash", "phase", "scol", "op_s", "op_f", "CA", "ca")

    def __init__(self):
        self.w, self.J, self.j, self.M = 1.0, 0, 0, 10.0
        self.dash, self.phase = [], 0.0
        self.scol = [_ins([0], "G")]        # Befehle für die Konturfarbe
        self.op_s = self.op_f = False
        self.CA = self.ca = 1.0

    def copy(self):
        c = _GS.__new__(_GS)
        for k in _GS.__slots__:
            setattr(c, k, getattr(self, k))
        c.scol = list(self.scol)
        c.dash = list(self.dash)
        return c


_FILL_OF = {"G": "g", "RG": "rg", "K": "k", "CS": "cs", "SC": "sc", "SCN": "scn"}


def is_cut_space(cs_key):
    """Farbraum-Schlüssel (`_cs_key`) einer Schneide-/Stanz-Spotfarbe (z. B. Separation „CutContour“)?"""
    if not cs_key:
        return False
    from .outline import is_cut_name
    if cs_key[0] == "Sep":
        return is_cut_name(str(cs_key[1]).lstrip("/"))
    if cs_key[0] == "DevN":
        return any(is_cut_name(str(n).lstrip("/")) for n in cs_key[1])
    return False


def is_finish_space(cs_key):
    """Farbraum-Schlüssel einer Weiß- oder Lack-Spotfarbe (z. B. Separation „White“, „Varnish“, früher „RDG_WHITE“, „RDG_GLOSS“)?"""
    if not cs_key or cs_key[0] != "Sep":
        return False
    from .outline import finish_kind
    return finish_kind(str(cs_key[1]).lstrip("/")) in ("white", "varnish")


def _cut_scol(scol, res):
    """Ist die Konturfarbe (Befehlsliste wie _GS.scol) eine Schneide-Spotfarbe?"""
    for c in scol or ():
        if str(c.operator) == "CS" and c.operands:
            return is_cut_space(_cs_key(c.operands[0], res))
    return False


def _flatten_cubic(p0, p1, p2, p3, tol):
    d = (math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3))
    n = max(2, min(200, int(math.ceil(math.sqrt(d / max(tol, 1e-9))))))
    pts = []
    for i in range(1, n + 1):
        t = i / n
        mt = 1 - t
        a, b, c, e = mt ** 3, 3 * mt * mt * t, 3 * mt * t * t, t ** 3
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + e * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + e * p3[1]))
    return pts


def _dash_line(pts, closed, dash, phase):
    """Polylinie nach Strichmuster in Teilstücke zerlegen."""
    if closed and pts[0] != pts[-1]:
        pts = pts + [pts[0]]
    dash = [max(0.0, float(v)) for v in dash]
    total = sum(dash)
    if total <= 0:
        return [(pts, closed)]
    pos = phase % total
    k = 0
    while pos >= dash[k % len(dash)]:
        pos -= dash[k % len(dash)]
        k += 1
    on = k % 2 == 0
    left = dash[k % len(dash)] - pos
    pieces, cur = [], [pts[0]] if on else []
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        t0 = 0.0
        while seg - t0 > left:
            t0 += left
            q = (a[0] + (b[0] - a[0]) * t0 / seg, a[1] + (b[1] - a[1]) * t0 / seg)
            if on:
                cur.append(q)
                pieces.append((cur, False))
                cur = []
            else:
                cur = [q]
            on = not on
            k += 1
            left = dash[k % len(dash)]
        left -= seg - t0
        if on:
            cur.append(b)
    if on and len(cur) > 1:
        pieces.append((cur, False))
    return pieces


def _outline(subpaths, gs, tol):
    """Konturfläche als Liste von Ringen [(x, y), …] oder None."""
    from shapely.geometry import LineString, LinearRing, Point, Polygon, MultiPolygon
    from shapely.ops import unary_union
    hw = gs.w / 2.0
    cap = {0: "flat", 1: "round", 2: "square"}.get(gs.J, "flat")
    join = {0: "mitre", 1: "round", 2: "bevel"}.get(gs.j, "mitre")
    geoms = []
    for pts, closed in subpaths:
        clean = [pts[0]]
        for p in pts[1:]:
            if math.dist(p, clean[-1]) > 1e-9:
                clean.append(p)
        pieces = _dash_line(clean, closed, gs.dash, gs.phase) if gs.dash else [(clean, closed)]
        for pp, cl in pieces:
            if len(pp) < 2 or (len(pp) == 2 and math.dist(pp[0], pp[1]) < 1e-9):
                if cap == "round":
                    geoms.append(Point(pp[0]).buffer(hw, quad_segs=16))
                elif cap == "square":
                    x, y = pp[0]
                    geoms.append(Polygon([(x - hw, y - hw), (x + hw, y - hw), (x + hw, y + hw),
                                          (x - hw, y + hw)]))
                continue
            try:
                if cl and len(pp) >= 3:
                    g = LinearRing(pp)
                else:
                    g = LineString(pp)
                geoms.append(g.buffer(hw, quad_segs=16, cap_style=cap, join_style=join,
                                      mitre_limit=max(1.0, gs.M)))
            except Exception:
                continue
    if not geoms:
        return None
    u = unary_union(geoms)
    polys = [u] if isinstance(u, Polygon) else (list(u.geoms) if isinstance(u, MultiPolygon) else
                                                [g for g in getattr(u, "geoms", []) if isinstance(g, Polygon)])
    rings = []
    for p in polys:
        if p.is_empty:
            continue
        rings.append(list(p.exterior.coords))
        rings.extend(list(r.coords) for r in p.interiors)
    return rings or None


def _path_subpaths(path, tol):
    """Pfadbefehle -> [(Punkte, geschlossen)]."""
    subs, cur, start, p = [], None, None, (0.0, 0.0)
    for op, a in path:
        if op == "m":
            if cur and len(cur) >= 1:
                subs.append((cur, False))
            p = (a[0], a[1])
            cur, start = [p], p
        elif op == "l":
            if cur is None:
                cur = [p]
                start = p
            p = (a[0], a[1])
            cur.append(p)
        elif op in ("c", "v", "y"):
            if cur is None:
                cur = [p]
                start = p
            if op == "c":
                c1, c2, e = (a[0], a[1]), (a[2], a[3]), (a[4], a[5])
            elif op == "v":
                c1, c2, e = p, (a[0], a[1]), (a[2], a[3])
            else:
                c1, c2, e = (a[0], a[1]), (a[2], a[3]), (a[2], a[3])
            cur.extend(_flatten_cubic(p, c1, c2, e, tol))
            p = e
        elif op == "h":
            if cur:
                subs.append((cur, True))
            p, cur = start if start is not None else p, None
        elif op == "re":
            if cur:
                subs.append((cur, False))
            x, y, w, h = a
            subs.append(([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True))
            cur, p = None, (x, y)
    if cur and len(cur) >= 1:
        subs.append((cur, False))
    return subs


def _strokes(instrs, res, pdf, stats):
    gsd = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
    gs = _GS()
    stack = []
    out, path, path_ins, clip = [], [], [], False
    changed = False
    gs_cache = {}

    def gs_name(op_f, ca):
        key = (op_f, round(ca, 4))
        if key in gs_cache:
            return gs_cache[key]
        if not isinstance(res, pikepdf.Dictionary):
            return None
        d = res.get("/ExtGState")
        if not isinstance(d, pikepdf.Dictionary):
            d = pikepdf.Dictionary()
            res["/ExtGState"] = d
        n = 1
        while f"/PVst{n}" in d:
            n += 1
        d[f"/PVst{n}"] = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/ExtGState"),
                                                               op=bool(op_f), ca=float(ca)))
        gs_cache[key] = f"/PVst{n}"
        return gs_cache[key]

    for ins in instrs:
        if not isinstance(ins, CSI):
            out.append(ins)
            continue
        op = str(ins.operator)
        a = list(ins.operands)
        if op in ("m", "l", "c", "v", "y", "re", "h"):
            try:
                path.append((op, [float(v) for v in a]))
            except Exception:
                path.append((op, []))
            path_ins.append(ins)
            continue
        if op in ("W", "W*"):
            clip = True
            path_ins.append(ins)
            continue
        if op in ("S", "s", "B", "B*", "b", "b*"):
            stroke_ok = (gs.w > 0 and not clip and path and gs.scol is not None)
            if stroke_ok and _cut_scol(gs.scol, res):
                stroke_ok = False                  # Schneidekontur bleibt Linie (sonst doppelter Schnitt)
                stats["cut_kept"] = stats.get("cut_kept", 0) + 1
            rings = None
            if stroke_ok:
                if op in ("s", "b", "b*") and path and path[-1][0] != "h":
                    path.append(("h", []))
                tol = max(gs.w / 100.0, 1e-4)
                try:
                    rings = _outline(_path_subpaths(path, tol), gs, tol)
                except Exception:
                    rings = None
            if rings is None:
                out.extend(path_ins)
                out.append(ins)
            else:
                changed = True
                stats["strokes"] += 1
                if op in ("B", "B*", "b", "b*"):
                    out.extend(path_ins)
                    if op in ("b", "b*"):
                        out.append(_ins([], "h"))
                    out.append(_ins([], "f*" if op.endswith("*") else "f"))
                out.append(_ins([], "q"))
                if gs.op_s != gs.op_f or abs(gs.CA - gs.ca) > 1e-6:
                    nm = gs_name(gs.op_s, gs.CA)
                    if nm:
                        out.append(_ins([pikepdf.Name(nm)], "gs"))
                for c in gs.scol:
                    out.append(CSI(list(c.operands), OP(_FILL_OF[str(c.operator)])))
                for ring in rings:
                    out.append(_ins([round(ring[0][0], 3), round(ring[0][1], 3)], "m"))
                    for x, y in ring[1:-1]:
                        out.append(_ins([round(x, 3), round(y, 3)], "l"))
                    out.append(_ins([], "h"))
                out.append(_ins([], "f*"))
                out.append(_ins([], "Q"))
            path, path_ins, clip = [], [], False
            continue
        if op in ("f", "F", "f*", "n"):
            out.extend(path_ins)
            out.append(ins)
            path, path_ins, clip = [], [], False
            continue
        # Grafikzustand
        if op == "q":
            stack.append(gs.copy())
        elif op == "Q":
            if stack:
                gs = stack.pop()
        elif op == "w":
            gs.w = abs(float(a[0]))
        elif op == "J":
            gs.J = int(a[0])
        elif op == "j":
            gs.j = int(a[0])
        elif op == "M":
            gs.M = float(a[0])
        elif op == "d":
            gs.dash = [float(v) for v in a[0]]
            gs.phase = float(a[1])
        elif op in ("G", "RG", "K"):
            gs.scol = [ins]
        elif op == "CS":
            gs.scol = None if str(a[0]) == "/Pattern" else [ins]
            if gs.scol is not None and isinstance(res, pikepdf.Dictionary):
                csd = res.get("/ColorSpace")
                cs = csd.get(a[0]) if isinstance(csd, pikepdf.Dictionary) else None
                if isinstance(cs, pikepdf.Array) and len(cs) and str(cs[0]) == "/Pattern":
                    gs.scol = None
        elif op in ("SC", "SCN"):
            if gs.scol is not None:
                if a and isinstance(a[-1], pikepdf.Name):
                    gs.scol = None
                else:
                    gs.scol = [c for c in gs.scol if str(c.operator) == "CS"] + [ins]
        elif op == "gs" and isinstance(gsd, pikepdf.Dictionary) and a and a[0] in gsd:
            e = gsd[a[0]]
            try:
                if "/LW" in e:
                    gs.w = abs(float(e.LW))
                if "/LC" in e:
                    gs.J = int(e.LC)
                if "/LJ" in e:
                    gs.j = int(e.LJ)
                if "/ML" in e:
                    gs.M = float(e.ML)
                if "/D" in e:
                    gs.dash = [float(v) for v in e.D[0]]
                    gs.phase = float(e.D[1])
                if "/OP" in e:
                    gs.op_s = bool(e.OP)
                    if "/op" not in e:
                        gs.op_f = bool(e.OP)
                if "/op" in e:
                    gs.op_f = bool(e.op)
                if "/CA" in e:
                    gs.CA = float(e.CA)
                if "/ca" in e:
                    gs.ca = float(e.ca)
            except Exception:
                pass
        out.append(ins)
    if path_ins:
        out.extend(path_ins)
    return out if changed else None


def strokes_to_fills(pdf):
    """Konturen in Flächen umwandeln. Gibt die Anzahl umgewandelter Konturen zurück."""
    import shapely  # noqa: F401  (früh melden, falls es fehlt)
    stats = {"strokes": 0}
    _each_content(pdf, lambda instrs, res, p: _strokes(instrs, res, p, stats))
    strokes_to_fills.last_cut_kept = stats.get("cut_kept", 0)
    return stats["strokes"]


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 3b. Text in Kurven
# ---------------------------------------------------------------------------
_STD_ENC = None


def _std_encoding():
    global _STD_ENC
    if _STD_ENC is None:
        try:
            from fontTools.encodings.StandardEncoding import StandardEncoding
            _STD_ENC = list(StandardEncoding)
        except Exception:
            _STD_ENC = [".notdef"] * 256
    return _STD_ENC


_NAMED_ENC = {}


def _named_encoding(name):
    """Glyphnamen (256) einer benannten PDF-Kodierung oder None."""
    if name in _NAMED_ENC:
        return _NAMED_ENC[name]
    out = None
    try:
        if name == "/StandardEncoding":
            out = list(_std_encoding())
        elif name in ("/WinAnsiEncoding", "/MacRomanEncoding"):
            from fontTools.agl import UV2AGL
            codec = "cp1252" if name == "/WinAnsiEncoding" else "mac_roman"
            out = [".notdef"] * 256
            for c in range(32, 256):
                try:
                    u = ord(bytes([c]).decode(codec))
                except Exception:
                    continue
                out[c] = UV2AGL.get(u, "uni%04X" % u)
            if name == "/WinAnsiEncoding":
                out[0xA0] = "space"
                out[0xAD] = "hyphen"
                for c in (0x7F, 0x81, 0x8D, 0x8F, 0x90, 0x9D):
                    out[c] = "bullet"
            if name == "/MacRomanEncoding":
                out[0xCA] = "space"
    except Exception:
        out = None
    _NAMED_ENC[name] = out
    return out


def _agl_name(uni):
    """uniXXXX → AGL-Glyphname (z. B. uni00D6 → Odieresis) oder None."""
    try:
        from fontTools.agl import UV2AGL
        return UV2AGL.get(int(uni[3:], 16))
    except Exception:
        return None


class _PdfPen:
    """fontTools-Pen → PDF-Pfadbefehle (Kubik; Quadratik wird umgerechnet)."""

    def __init__(self, glyphset, m):
        from fontTools.pens.basePen import BasePen

        pen = self

        class _P(BasePen):
            def _moveTo(self, p):
                pen.out.append(_ins(pen._f(p), "m"))

            def _lineTo(self, p):
                pen.out.append(_ins(pen._f(p), "l"))

            def _curveToOne(self, a, b, c):
                pen.out.append(_ins(pen._f(a, b, c), "c"))

            def _qCurveToOne(self, a, b):
                p0 = self._getCurrentPoint()
                c1 = (p0[0] + 2 / 3 * (a[0] - p0[0]), p0[1] + 2 / 3 * (a[1] - p0[1]))
                c2 = (b[0] + 2 / 3 * (a[0] - b[0]), b[1] + 2 / 3 * (a[1] - b[1]))
                self._curveToOne(c1, c2, b)

            def _closePath(self):
                pen.out.append(_ins([], "h"))

            def _endPath(self):
                pass

        self.m, self.out = m, []
        self.pen = _P(glyphset)

    def _f(self, *pts):
        r = []
        for x, y in pts:
            m = self.m
            r += [round(x * m[0] + y * m[2] + m[4], 3), round(x * m[1] + y * m[3] + m[5], 3)]
        return r


class _FontOutlines:
    """Glyphen einer eingebetteten Schrift: TrueType (FontFile2) oder CFF (FontFile3: Type1C,
    CIDFontType0C, OpenType) – als einfache Schrift oder Type0 mit Identity-H."""

    def __init__(self, fobj):
        import io
        self.ok, self.two, self.widths, self.dw = False, False, {}, 1000.0
        self.name = str(fobj.get("/BaseFont", "?")).lstrip("/")
        if "+" in self.name[:7]:
            self.name = self.name.split("+", 1)[1]
        self.gs, self.order, self.cmap, self.code_names = None, None, None, None
        self.cid2gid, self.cid_keyed, self.mat = None, False, (0.001, 0.001)
        st = str(fobj.get("/Subtype"))
        if st == "/Type0":
            if str(fobj.get("/Encoding")) != "/Identity-H":
                return
            d = fobj.DescendantFonts[0]
            fd = d.get("/FontDescriptor")
            self.two = True
            self.dw = float(d.get("/DW", 1000))
            w = d.get("/W")
            if w is not None:
                w, i = list(w), 0
                while i < len(w):
                    c = int(w[i])
                    if isinstance(w[i + 1], pikepdf.Array):
                        for j, v in enumerate(w[i + 1]):
                            self.widths[c + j] = float(v)
                        i += 2
                    else:
                        for cc in range(c, int(w[i + 1]) + 1):
                            self.widths[cc] = float(w[i + 2])
                        i += 3
            cm = d.get("/CIDToGIDMap")
            if isinstance(cm, pikepdf.Stream):
                b = cm.read_bytes()
                self.cid2gid = lambda c, b=b: (b[2 * c] << 8 | b[2 * c + 1]) if 2 * c + 1 < len(b) else 0
        elif st in ("/TrueType", "/Type1"):
            fd = fobj.get("/FontDescriptor")
            fc = int(fobj.get("/FirstChar", 0))
            for j, v in enumerate(fobj.get("/Widths", [])):
                self.widths[fc + j] = float(v)
        else:
            return
        if fd is None:
            return
        if "/FontFile2" in fd:
            from fontTools.ttLib import TTFont
            tt = TTFont(io.BytesIO(fd.FontFile2.read_bytes()), lazy=True)
            self._from_ttfont(tt, st, fobj)
        elif "/FontFile3" in fd:
            ff = fd.FontFile3
            sub = str(ff.get("/Subtype"))
            data = ff.read_bytes()
            if sub == "/OpenType":
                from fontTools.ttLib import TTFont
                self._from_ttfont(TTFont(io.BytesIO(data), lazy=True), st, fobj)
            elif sub in ("/Type1C", "/CIDFontType0C"):
                from fontTools.cffLib import CFFFontSet
                cff = CFFFontSet()
                cff.decompile(io.BytesIO(data), None)
                top = cff[cff.fontNames[0]]
                self.gs = top.CharStrings
                self.order = list(top.charset)
                self.cid_keyed = hasattr(top, "ROS")
                fm = getattr(top, "FontMatrix", None)
                if fm and len(fm) >= 4 and fm[0] and fm[3]:
                    self.mat = (float(fm[0]), float(fm[3]))
                if not self.two:
                    self._simple_names(fobj, getattr(top, "Encoding", None))
                self.ok = True
        elif "/FontFile" in fd and not self.two:
            self._from_type1(fd.FontFile, fobj)
        # Type3 und nicht eingebettete Schriften bleiben Text

    def _from_type1(self, ff, fobj):
        """Type-1-Schrift (FontFile: Klartext + binärer eexec-Teil) über eine PFB-Datei lesen."""
        import os
        import struct
        import tempfile
        from fontTools import t1Lib
        data = ff.read_bytes()
        l1, l2 = int(ff.get("/Length1", 0)), int(ff.get("/Length2", 0))
        l3 = int(ff.get("/Length3", 0))
        if not l1 or not l2 or l1 + l2 > len(data):
            return
        tr = data[l1 + l2:l1 + l2 + l3] if l3 and len(data) >= l1 + l2 + l3 else \
            b"\n".join([b"0" * 64] * 8) + b"\ncleartomark\n"
        seg = lambda t, b: bytes([0x80, t]) + struct.pack("<I", len(b)) + b   # noqa: E731
        fd, path = tempfile.mkstemp(suffix=".pfb")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(seg(1, data[:l1]) + seg(2, data[l1:l1 + l2]) + seg(1, tr) + bytes([0x80, 3]))
            t1 = t1Lib.T1Font(path)
            self.gs = t1.getGlyphSet()
            fm = t1.font.get("FontMatrix")
            if fm and fm[0] and fm[3]:
                self.mat = (float(fm[0]), float(fm[3]))
            enc = t1.font.get("Encoding")
            self._simple_names(fobj, enc if isinstance(enc, list) else None)
            self.ok = True
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def _from_ttfont(self, tt, st, fobj):
        self.gs = tt.getGlyphSet()
        self.order = tt.getGlyphOrder()
        if "head" in tt:
            self.mat = (1.0 / tt["head"].unitsPerEm,) * 2
        if "CFF " in tt:
            top = tt["CFF "].cff[tt["CFF "].cff.fontNames[0]]
            self.cid_keyed = hasattr(top, "ROS")
            fm = getattr(top, "FontMatrix", None)
            if fm and fm[0] and fm[3]:
                self.mat = (float(fm[0]), float(fm[3]))
        if not self.two:
            enc = fobj.get("/Encoding")
            if isinstance(enc, pikepdf.Dictionary) and "/Differences" in enc:
                self._simple_names(fobj, None)
            else:
                cm = _uni_cmap(tt, fobj)
                if cm is None and "cmap" in tt:
                    for t in tt["cmap"].tables:
                        if (t.platformID, t.platEncID) in ((3, 0), (1, 0)):
                            cm = t.cmap
                            break
                    if cm is None:
                        for t in tt["cmap"].tables:
                            if (t.platformID, t.platEncID) == (3, 1):
                                cm = t.cmap
                                break
                self.cmap = cm or {}
        self.ok = True

    def _simple_names(self, fobj, builtin):
        """Code → Glyphname einer einfachen Type1-/CFF-Schrift: benannte Kodierung der PDF (/Encoding bzw.
        /BaseEncoding) + /Differences; die interne Kodierung der Schrift nur ohne benannte Kodierung (PDF 9.6.6).
        Bis 1.9.10 galt immer die interne Kodierung – bei Teilmengen-CFF mit /WinAnsiEncoding ergab das .notdef
        (Kästchen statt Umlaut bzw. statt aller Buchstaben)."""
        own = list(builtin) if isinstance(builtin, (list, tuple)) and len(builtin) >= 256 else \
            list(_std_encoding())
        enc = fobj.get("/Encoding")
        base = None
        if isinstance(enc, pikepdf.Name):
            base = _named_encoding(str(enc))
        elif isinstance(enc, pikepdf.Dictionary) and "/BaseEncoding" in enc:
            base = _named_encoding(str(enc.get("/BaseEncoding")))
        names = list(base) if base else list(own)
        if isinstance(enc, pikepdf.Dictionary):
            code = 0
            for v in enc.get("/Differences", []):
                if isinstance(v, pikepdf.Name):
                    if 0 <= code < 256:
                        names[code] = str(v)[1:]
                    code += 1
                else:
                    code = int(v)
        self.code_names = names
        self.own_names = own if base else None

    def glyph(self, code):
        """Glyphname zu einem Code oder None."""
        if self.two:
            if self.cid_keyed:
                for nm in (f"cid{code:05d}", f"cid{code}"):
                    if nm in self.gs:
                        return nm
                return None
            gid = self.cid2gid(code) if self.cid2gid else code
            return self.order[gid] if self.order and gid < len(self.order) else None
        if self.code_names is not None:
            nm = self.code_names[code] if code < 256 else None
            if nm and nm in self.gs:
                return nm
            if nm and nm.startswith("uni") and len(nm) == 7:          # uniXXXX ↔ AGL-Name
                alt = _agl_name(nm)
                if alt and alt in self.gs:
                    return alt
            own = getattr(self, "own_names", None)
            if own is not None and code < 256:                       # Rückfall: interne Kodierung
                nm2 = own[code]
                if nm2 and nm2 != ".notdef" and nm2 in self.gs:
                    return nm2
            if self.cmap is None:
                return None
        for c in (code, 0xF000 + code):
            if self.cmap and c in self.cmap:
                return self.cmap[c]
        return None

    def width(self, code):
        return self.widths.get(code, self.dw if self.two else 0.0)


def _uni_cmap(tt, fobj):
    """Code → Glyphname für eine einfache TrueType-Schrift ohne Symbol-Kennung mit /WinAnsiEncoding bzw.
    /MacRomanEncoding über die Unicode-Tabelle (3,1) – wie im PDF-Standard (9.6.6.4) vorgesehen. Ohne diese Abbildung
    fielen z. B. Umlaute weg: die Mac-Tabelle (1,0) führt unter Code 252 „cedilla“ statt „udieresis“. None = nicht
    anwendbar."""
    enc = fobj.get("/Encoding")
    codec = {"/WinAnsiEncoding": "cp1252", "/MacRomanEncoding": "mac_roman"}.get(str(enc)) \
        if isinstance(enc, pikepdf.Name) else None
    if codec is None or "cmap" not in tt:
        return None
    try:
        flags = int(fobj.get("/FontDescriptor", {}).get("/Flags", 0))
    except Exception:
        flags = 0
    if flags & 4 and not flags & 32:                   # Symbolschrift: Codes direkt
        return None
    t31 = None
    for t in tt["cmap"].tables:
        if (t.platformID, t.platEncID) == (3, 1):
            t31 = t.cmap
            break
    if not t31:
        return None
    out = {}
    for code in range(32, 256):
        try:
            u = ord(bytes([code]).decode(codec))
        except Exception:
            continue
        if u in t31:
            out[code] = t31[u]
    return out or None


TEXT_TAG = "/PVt"           # Markierung umgewandelter Buchstaben: /PVt<Wortnummer> (nur beim Neuaufbau,
                            # wird danach entfernt)
WORD_GAP = 200              # TJ-Versatz (1/1000 em), ab dem ein neues Wort beginnt
WORD_JOIN = 0.2             # neu positionierter Buchstabe gehört zum Wort, wenn er höchstens so weit
                            # (× Schriftgröße) von der erwarteten Schreibposition entfernt ist


def _text_tag(name):
    """Wortnummer einer /PVt<n>-Markierung (seit 1.15.3 auch /PVt<n>_<Block>[_<Wortlaut hex>]) oder None."""
    n = str(name)
    if not n.startswith(TEXT_TAG):
        return None
    head = n[len(TEXT_TAG):].split("_", 1)[0]
    return int(head) if head.isdigit() else None


def _text_info(name):
    """(Wortnummer, Textblock, Wortlaut) einer /PVt-Markierung; Block/Wortlaut None bei älteren Markierungen."""
    n = str(name)
    if not n.startswith(TEXT_TAG):
        return None, None, None
    parts = n[len(TEXT_TAG):].split("_")
    if not parts or not parts[0].isdigit():
        return None, None, None
    blk = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    txt = None
    if len(parts) > 2 and parts[2]:
        try:
            txt = bytes.fromhex(parts[2]).decode("utf-8", "replace")
        except ValueError:
            txt = None
    return int(parts[0]), blk, txt


def _glyph_char(fi, code, g):
    """Zeichen eines Buchstabens für die Beschriftung im Objektmanager (207) – über den Glyphennamen bzw. die
    Unicode-Tabelle der Schrift; None, wenn sich nichts Sinnvolles ergibt."""
    try:
        from fontTools import agl
        names = []
        if isinstance(fi.code_names, dict) and code in fi.code_names:
            names.append(fi.code_names[code])
        if isinstance(g, str):
            names.append(g)
        for nm in names:
            if not nm or re.match(r"^(glyph|gid|g|cid|index)\d+$", nm, re.I) or nm == ".notdef":
                continue
            u = agl.toUnicode(nm)
            if u and u.isprintable():
                return u
        cm = fi.cmap
        if isinstance(cm, dict) and g is not None:
            rev = getattr(fi, "_rev_cmap", None)
            if rev is None:
                rev = {}
                for uni, gn in cm.items():
                    rev.setdefault(gn, uni)
                fi._rev_cmap = rev
            u = rev.get(g)
            if u:
                c = chr(u)
                if c.isprintable():
                    return c
    except Exception:
        pass
    return None


def _retag_words(out, stats):
    """Markierungen /PVt<Wort> um Textblock und Wortlaut ergänzen (erst am Ende bekannt, 207)."""
    wb, wt = stats.get("wb") or {}, stats.get("wt") or {}
    res = []
    for ins in out:
        if isinstance(ins, CSI) and str(ins.operator) == "BMC" and ins.operands:
            n = str(ins.operands[0])
            head = n[len(TEXT_TAG):] if n.startswith(TEXT_TAG) else ""
            if head.isdigit():
                w = int(head)
                name = f"{TEXT_TAG}{w}_{wb.get(w, 0)}"
                t = (wt.get(w) or "")[:20]
                if t:
                    name += "_" + t.encode("utf-8").hex()
                ins = _ins([pikepdf.Name(name)], "BMC")
        res.append(ins)
    return res


def _text_to_paths(instrs, res, cache, stats, mark=False):
    """BT…ET-Blöcke mit unterstützten Schriften durch Pfade ersetzen. Gibt die neue Liste oder None."""
    fonts = res.get("/Font") if isinstance(res, pikepdf.Dictionary) else None
    out, changed = [], False
    st = {"font": None, "fs": 1.0, "tc": 0.0, "tw": 0.0, "th": 1.0, "tl": 0.0, "ts": 0.0, "tr": 0}
    stack = []
    inbt, buf, conv, keep = False, [], [], False
    tm = tlm = [1, 0, 0, 1, 0, 0]

    def font_for(name):
        if fonts is None or name not in fonts:
            return None
        fobj = fonts[name]
        try:
            key = fobj.objgen
        except Exception:
            key = id(fobj)
        if key not in cache:
            try:
                cache[key] = _FontOutlines(fobj)
            except Exception:
                cache[key] = None
        return cache[key]

    def show(data):
        nonlocal tm, keep
        fi = st["font"]
        if fi is None or not fi.ok:
            keep = True
            return None
        data = bytes(data)
        codes = [data[i] << 8 | data[i + 1] for i in range(0, len(data) - 1, 2)] if fi.two else list(data)
        paths = []
        fs, th = st["fs"], st["th"]
        for code in codes:
            g = fi.glyph(code)
            if st["tr"] not in (3, 7):
                if g is None or g not in fi.gs:
                    if fi.two or code != 32:
                        stats["missing"] += 1
                else:
                    gm = [fs * th * fi.mat[0], 0, 0, fs * fi.mat[1], 0, st["ts"]]
                    pen = _PdfPen(fi.gs, _mul(gm, tm))
                    fi.gs[g].draw(pen.pen)
                    if pen.out:
                        w_ = stats.get("word", 0)
                        paths.append((w_, pen.out))   # je Buchstabe: (Wort, Pfad)
                        if mark:                       # Textblock und Wortlaut für den Objektmanager (207)
                            stats.setdefault("wb", {})[w_] = stats.get("block", 0)
                            ch = _glyph_char(fi, code, g)
                            if ch:
                                wt = stats.setdefault("wt", {})
                                wt[w_] = wt.get(w_, "") + ch
                    else:
                        new_word()                     # Leerzeichen (Zeichen ohne Umriss)
                    stats["glyphs"] += 1
            if g is None or g not in fi.gs:
                new_word()
            tx = (fi.width(code) / 1000 * fs + st["tc"] + (st["tw"] if (not fi.two and code == 32) else 0)) * th
            tm = _mul([1, 0, 0, 1, tx, 0], tm)
        return paths

    def new_word():
        stats["word"] = stats.get("word", 0) + 1

    def moved(new):
        """Text neu positioniert (Tm/Td/TD/T*): neues Wort, außer die neue Position schließt direkt an
        den zuletzt gesetzten Buchstaben an (Canva u. a. setzen jeden Buchstaben einzeln mit Td)."""
        try:
            sc = math.sqrt(abs(tm[0] * tm[3] - tm[1] * tm[2])) or 1.0
            d = math.hypot(new[4] - tm[4], new[5] - tm[5]) / sc
            same_dir = abs(new[0] - tm[0]) + abs(new[1] - tm[1]) + abs(new[2] - tm[2]) + abs(new[3] - tm[3]) < 1e-6
            if same_dir and d <= WORD_JOIN * max(abs(st["fs"]), 1e-6):
                return
        except Exception:
            pass
        new_word()

    def paint(glyphs):
        if not glyphs:
            return []
        op = {0: "f", 1: "S", 2: "B", 4: "f", 5: "S", 6: "B"}.get(st["tr"], "f")
        if not mark:
            return [i for _w, g in glyphs for i in g] + [_ins([], op)]
        # beim Neuaufbau: jeder Buchstabe einzeln und mit seiner Wortnummer markiert – so bleiben seine
        # Kurven exakt, und die Buchstaben eines Wortes lassen sich später zu einem Objekt kombinieren
        out_ = []
        for w, g in glyphs:
            out_ += [_ins([pikepdf.Name(f"{TEXT_TAG}{w}")], "BMC")] + g + [_ins([], op), _ins([], "EMC")]
        return out_

    def text_state(op, a):
        if op == "Tf":
            st["font"], st["fs"] = font_for(a[0]), float(a[1])
        elif op == "Tc":
            st["tc"] = float(a[0])
        elif op == "Tw":
            st["tw"] = float(a[0])
        elif op == "Tz":
            st["th"] = float(a[0]) / 100
        elif op == "TL":
            st["tl"] = float(a[0])
        elif op == "Ts":
            st["ts"] = float(a[0])
        elif op == "Tr":
            st["tr"] = int(a[0])
        else:
            return False
        return True

    for ins in instrs:
        if not isinstance(ins, CSI):
            (buf if inbt else out).append(ins)
            continue
        op, a = str(ins.operator), list(ins.operands)
        if not inbt:
            if op == "BT":
                new_word()
                stats["block"] = stats.get("block", 0) + 1
                inbt, buf, conv, keep = True, [ins], [], False
                tm = tlm = [1, 0, 0, 1, 0, 0]
                continue
            if op == "q":
                stack.append(dict(st))
            elif op == "Q" and stack:
                st = stack.pop()
            else:
                text_state(op, a)
            out.append(ins)
            continue
        buf.append(ins)
        if op == "ET":
            inbt = False
            if keep:
                out.extend(buf)
                stats["kept"] += 1
                if st["font"] is not None:
                    stats["kept_fonts"].add(st["font"].name)
            else:
                # Textzustand (Tf usw.) bleibt nach ET gültig – als Befehle erhalten
                out.extend(conv)
                changed = True
            continue
        if text_state(op, a):
            conv.append(ins)
            if op == "Tr" and int(a[0]) >= 4:
                keep = True     # Text als Beschneidungspfad: unverändert lassen
        elif op == "Tm":
            moved([float(v) for v in a])
            tm = tlm = [float(v) for v in a]
        elif op == "Td":
            tlm = _mul([1, 0, 0, 1, float(a[0]), float(a[1])], tlm)
            moved(tlm)
            tm = tlm
        elif op == "TD":
            st["tl"] = -float(a[1])
            tlm = _mul([1, 0, 0, 1, float(a[0]), float(a[1])], tlm)
            moved(tlm)
            tm = tlm
        elif op == "T*":
            new_word()
            tlm = _mul([1, 0, 0, 1, 0, -st["tl"]], tlm)
            tm = tlm
        elif op in ("Tj", "'", '"', "TJ"):
            if op in ("'", '"'):
                new_word()
                if op == '"':
                    st["tw"], st["tc"] = float(a[0]), float(a[1])
                tlm = _mul([1, 0, 0, 1, 0, -st["tl"]], tlm)
                tm = tlm
            if op == "TJ":
                paths = []
                for e in a[0]:
                    if isinstance(e, pikepdf.String):
                        p = show(e)
                        if p is None:
                            paths = None
                            break
                        paths += p
                    else:
                        if abs(float(e)) >= WORD_GAP:
                            new_word()
                        tm = _mul([1, 0, 0, 1, -float(e) / 1000 * st["fs"] * st["th"], 0], tm)
            else:
                paths = show(a[-1])
            if paths is not None:
                conv.extend(paint(paths))
        else:
            conv.append(ins)     # Farbe, Grafikzustand usw. im Textblock
    if inbt:                     # unvollständiger Block – unverändert anhängen
        out.extend(buf)
    if changed and mark:
        out = _retag_words(out, stats)
    return out if changed else None


def strip_text_marks(pdf):
    """Übrig gebliebene /PVtext-Markierungen (BMC … EMC) entfernen."""
    def fix(instrs, res, _pdf):
        out, depth, changed = [], 0, False
        for ins in instrs:
            if isinstance(ins, CSI):
                op = str(ins.operator)
                if op == "BMC" and ins.operands and _text_tag(ins.operands[0]) is not None:
                    depth += 1
                    changed = True
                    continue
                if op == "EMC" and depth:
                    depth -= 1
                    continue
            out.append(ins)
        return out if changed else None
    _each_content(pdf, fix)


def text_to_curves(pdf, mark=False):
    """Text mit eingebetteten TrueType-/CFF-Schriften in Pfade umwandeln (Seiten und Formen).
    Rückgabe: (umgewandelte Zeichen, unveränderte Textblöcke, Namen der dabei verbliebenen Schriften)."""
    try:
        import fontTools  # noqa: F401
    except ImportError:
        return 0, 0, set()
    stats = {"glyphs": 0, "kept": 0, "missing": 0, "kept_fonts": set()}
    cache = {}
    _each_content(pdf, lambda instrs, res, _pdf: _text_to_paths(instrs, res, cache, stats, mark))
    return stats["glyphs"], stats["kept"], stats["kept_fonts"]


def _norm_font(name):
    import re
    name = str(name).lstrip("/")
    if "+" in name[:7]:
        name = name.split("+", 1)[1]
    name = re.sub(r"\(.*?\)", "", name)
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("regular", "").replace("roman", ""))


def _font_kind(fobj):
    """(Art, eingebettet) einer Schrift, z. B. ("TrueType", True), ("OpenType/CFF", True), ("Type 3", True)."""
    st = str(fobj.get("/Subtype"))
    if st == "/Type3":
        return "Type 3", True
    d = fobj
    if st == "/Type0":
        try:
            d = fobj.DescendantFonts[0]
        except Exception:
            return "Type 0", False
    fd = d.get("/FontDescriptor")
    if fd is None:
        return {"/TrueType": "TrueType", "/Type1": "Type 1"}.get(st, st.lstrip("/")), False
    if "/FontFile2" in fd:
        return "TrueType", True
    if "/FontFile3" in fd:
        sub = str(fd.FontFile3.get("/Subtype"))
        return {"/OpenType": "OpenType", "/Type1C": "CFF", "/CIDFontType0C": "CFF (CID)"}.get(sub, "CFF"), True
    if "/FontFile" in fd:
        return "Type 1", True
    return {"/TrueType": "TrueType", "/Type1": "Type 1"}.get(st, st.lstrip("/")), False


def font_report(pdf):
    """Benutzte Schriften (Seiten und Formen): Liste von dicts name, kind, embedded, subset,
    curves (in Kurven umwandelbar), installed (True/False/None = unbekannt), pages (1-basiert)."""
    found = {}
    inst = installed_font_keys()

    def scan(instrs, res, page_no):
        fonts = res.get("/Font") if isinstance(res, pikepdf.Dictionary) else None
        if fonts is None:
            return
        for ins in instrs:
            if not (isinstance(ins, CSI) and str(ins.operator) == "Tf" and ins.operands):
                continue
            nm = ins.operands[0]
            if nm not in fonts:
                continue
            f = fonts[nm]
            try:
                key = f.objgen
            except Exception:
                key = id(f)
            e = found.get(key)
            if e is None:
                raw = str(f.get("/BaseFont", "")).lstrip("/") or "(ohne Namen)"
                subset = "+" in raw[:7] and raw[6:7] == "+"
                name = raw.split("+", 1)[1] if subset else raw
                kind, emb = _font_kind(f)
                try:
                    curves = bool(emb and kind != "Type 3" and _FontOutlines(f).ok)
                except Exception:
                    curves = False
                k = _norm_font(name)
                installed = None if not inst else (k in inst or any(i.startswith(k) for i in inst if len(k) > 5))
                e = found[key] = {"name": name, "kind": kind, "embedded": emb, "subset": subset,
                                  "curves": curves, "installed": installed, "pages": set()}
            e["pages"].add(page_no)

    for i, page in enumerate(pdf.pages, 1):
        done = set()

        def walk(obj, res, depth):
            try:
                scan(pikepdf.parse_content_stream(obj), res, i)
            except Exception:
                return
            for _k, f in _forms(res):
                try:
                    key = f.objgen
                except Exception:
                    key = id(f)
                if key in done or depth > 12:
                    continue
                done.add(key)
                walk(f, f.get("/Resources"), depth + 1)
        walk(page, _page_resources(page.obj), 0)
    # gleiche Schrift (z. B. mehrere Teilmengen) zusammenfassen
    merged = {}
    for e in found.values():
        k = (e["name"], e["kind"], e["embedded"])
        m = merged.get(k)
        if m is None:
            merged[k] = dict(e, pages=set(e["pages"]))
        else:
            m["pages"] |= e["pages"]
            m["curves"] = m["curves"] and e["curves"]
    return sorted(merged.values(), key=lambda e: e["name"].lower())


def used_fonts(pdf):
    """Namen der Schriften, die im Seiteninhalt (auch in Formen) per Tf benutzt werden."""
    names = set()

    def fn(instrs, res, _pdf):
        fonts = res.get("/Font") if isinstance(res, pikepdf.Dictionary) else None
        if fonts is None:
            return None
        for ins in instrs:
            if isinstance(ins, CSI) and str(ins.operator) == "Tf" and ins.operands \
                    and ins.operands[0] in fonts:
                f = fonts[ins.operands[0]]
                if str(f.get("/Subtype")) == "/Type3":
                    continue
                n = str(f.get("/BaseFont", "")).lstrip("/")
                if "+" in n[:7]:
                    n = n.split("+", 1)[1]
                if n:
                    names.add(n)
        return None
    _each_content(pdf, fn)
    return names


def installed_font_keys():
    """Normalisierte Namen der unter Windows installierten Schriften (leer auf anderen Systemen)."""
    keys = set()
    try:
        import winreg
    except ImportError:
        return keys
    import os
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as k:
                i = 0
                while True:
                    try:
                        name, val, _t = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    for part in str(name).split("&"):
                        keys.add(_norm_font(part))
                    keys.add(_norm_font(os.path.splitext(os.path.basename(str(val)))[0]))
        except OSError:
            continue
    return keys


def missing_fonts(pdf):
    """Benutzte Schriften, die unter Windows nicht installiert sind (sortiert); leer, wenn unbekannt."""
    inst = installed_font_keys()
    if not inst:
        return []
    out = []
    for n in sorted(used_fonts(pdf)):
        k = _norm_font(n)
        if k not in inst and not any(i.startswith(k) for i in inst if len(k) > 5):
            out.append(n)
    return out



# ---------------------------------------------------------------------------
# 3c. Gleichfarbige Objekte verschmelzen
# ---------------------------------------------------------------------------
WELD_SIMPLIFY = 0.02          # pt – Ausdünnen der Linienzüge nach dem Vereinigen (≈ 0,007 mm)
WELD_CLOSE = 0.01             # pt – Haarfugen bis zu dieser Breite beim Verschmelzen schließen (Rundungslücken)


def close_hairlines(g, d=None):
    """Rundungsfugen (z. B. QR-Code aus Einzelquadraten mit 0,001–0,004 pt Abstand) schließen:
    morphologisches Schließen mit Gehrung, Ecken bleiben scharf."""
    d = WELD_CLOSE if d is None else d
    if not d or g is None or g.is_empty:
        return g
    try:
        c = g.buffer(d, join_style="mitre", mitre_limit=5.0).buffer(-d, join_style="mitre", mitre_limit=5.0)
        return c if not c.is_empty and c.is_valid else g
    except Exception:
        return g


class WeldSkip(Exception):
    """Seite enthält etwas, das sich nicht verschmelzen lässt (Grund im Text)."""


def _weld_norm(col_ins, cs_key):
    """Farbe → Vergleichsschlüssel (Fläche rg und Kontur RG gelten als gleich)."""
    op = str(col_ins.operator)
    vals = tuple(round(float(v), 4) for v in col_ins.operands if not isinstance(v, pikepdf.Name))
    fam = {"g": "gray", "rg": "rgb", "k": "cmyk"}.get(op)
    if fam is None:
        fam = cs_key if cs_key is not None else "?"
    return (fam, vals)


def _weld_collect(instrs, res):
    """Malbefehle einer (flachen) Seite → Objekte in Zeichenreihenfolge:
    {"geom", "key", "ops" (Befehle für Farbe/Grafikzustand)}. Bilder, Verläufe, transparente Formen, Weiß/Lack
    und Schneidekonturen werden unverändert durchgereicht. Wirft WeldSkip bei Kachelmustern, Text, verbliebenen
    Konturen, weichen Masken."""
    from shapely.geometry import box as sbox
    gs = {"ctm": [1, 0, 0, 1, 0, 0], "fill": _ins([0], "g"), "fcs": None, "fcs_ins": None, "gs": None,
          "fpat": False,
          "clip": None, "scol": (), "scs": None, "sst": {}, "anygs": None, "w": 1.0, "gsl": ()}
    stack, path, cur, start = [], [], None, None
    raw = []                     # Pfadbefehle seit dem letzten Malbefehl (für durchgereichte Linien)
    intext = None                # innerhalb /PVt<n>: umgewandelter Buchstabe, Wortnummer n
    objs = []
    egs = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
    pending_clip = None

    def flush(closed):
        nonlocal cur
        if cur and len(cur) > 1:
            path.append((closed, cur))
        cur = None

    def geom_of(subs, eo):
        g = _obj_geometry({"kind": "fill", "subs": [pts for _c, pts in subs], "eo": eo})
        return g

    for ins in instrs:
        if not isinstance(ins, CSI):
            raise WeldSkip("Inline-Bild")
        op = str(ins.operator)
        a = list(ins.operands)
        m = gs["ctm"]
        if op in ("m", "l", "c", "v", "y", "re", "h"):
            raw.append(ins)
        if op == "q":
            st_ = dict(gs)
            st_["sst"] = dict(gs["sst"])
            stack.append(st_)
        elif op == "Q":
            if stack:
                gs = stack.pop()
        elif op == "cm":
            gs["ctm"] = _mul([float(v) for v in a], gs["ctm"])
        elif op in ("G", "RG", "K"):
            gs["scol"], gs["scs"] = (ins,), None
        elif op == "CS":
            gs["scol"], gs["scs"] = (ins,), _cs_key(a[0], res)
        elif op in ("SC", "SCN"):
            gs["scol"] = tuple(c for c in gs["scol"] if str(c.operator) == "CS") + (ins,)
        elif op in ("w", "J", "j", "M", "d"):
            gs["sst"][op] = ins
            if op == "w":
                try:
                    gs["w"] = abs(float(a[0]))
                except Exception:
                    pass
        elif op in ("g", "rg", "k"):
            gs["fill"] = ins
            gs["fcs"], gs["fcs_ins"] = None, None
            gs["fpat"] = False
        elif op == "cs":
            gs["fcs"], gs["fcs_ins"] = _cs_key(a[0], res), ins
            gs["fill"] = None
            gs["fpat"] = False
        elif op in ("sc", "scn"):
            gs["fpat"] = False
            if a and isinstance(a[-1], pikepdf.Name):
                pats = res.get("/Pattern") if isinstance(res, pikepdf.Dictionary) else None
                pat = pats.get(a[-1]) if isinstance(pats, pikepdf.Dictionary) else None
                try:
                    ptype = int(pat.get("/PatternType", 0)) if pat is not None else 0
                except Exception:
                    ptype = 0
                if ptype != 2:
                    raise WeldSkip("Muster")
                gs["fpat"] = True          # Verlaufsmuster als Füllung: unverändert durchreichen
            gs["fill"] = ins
        elif op == "gs":
            e = egs.get(a[0]) if isinstance(egs, pikepdf.Dictionary) else None
            gs["anygs"] = ins
            gs["gsl"] = gs["gsl"] + (ins,)
            if e is not None:
                try:
                    if "/LW" in e:
                        gs["w"] = abs(float(e.LW))
                except Exception:
                    pass
                sm = e.get("/SMask")
                if sm is not None and str(sm) != "/None":
                    raise WeldSkip("weiche Maske/Transparenz")
                special = (float(e.get("/ca", 1)) < 1 or bool(e.get("/op", e.get("/OP", False)))
                           or str(e.get("/BM", "/Normal")) not in ("/Normal", "/Compatible"))
                gs["gs"] = ins if special else None
        elif op == "m":
            flush(False)
            start = _tp(m, float(a[0]), float(a[1]))
            cur = [start]
        elif op == "l":
            pt = _tp(m, float(a[0]), float(a[1]))
            if cur is None:
                cur = [start or pt]
            cur.append(pt)
        elif op in ("c", "v", "y"):
            if cur is None:
                cur = [start or (0.0, 0.0)]
            p0 = cur[-1]
            f = [float(v) for v in a]
            if op == "c":
                c1, c2, e_ = _tp(m, f[0], f[1]), _tp(m, f[2], f[3]), _tp(m, f[4], f[5])
            elif op == "v":
                c1, c2, e_ = p0, _tp(m, f[0], f[1]), _tp(m, f[2], f[3])
            else:
                c1, c2, e_ = _tp(m, f[0], f[1]), _tp(m, f[2], f[3]), _tp(m, f[2], f[3])
            cur.extend(_flatten_cubic(p0, c1, c2, e_, 0.02))
        elif op == "h":
            if cur:
                s0 = cur[0]
                flush(True)
                start = s0
        elif op == "re":
            flush(False)
            x, y, w, h = (float(v) for v in a)
            path.append((True, [_tp(m, x, y), _tp(m, x + w, y), _tp(m, x + w, y + h), _tp(m, x, y + h)]))
        elif op in ("W", "W*"):
            pending_clip = op == "W*"
        elif op in ("f", "F", "f*", "n", "S", "s", "B", "B*", "b", "b*"):
            flush(op in ("s", "b", "b*"))
            cutline = None
            if op in ("S", "s", "B", "B*", "b", "b*") and path:
                if not is_cut_space(gs["scs"]):
                    raise WeldSkip("Linien (z. B. Haarlinien) – erst „Linien in Objekte“")
                # Schneidekontur: unverändert als Linie durchreichen (eigene Befehle mit CTM)
                from shapely.geometry import LineString, LinearRing
                sc = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0
                half = max(gs["w"] * sc / 2, 0.05)
                parts = []
                for closed_, pts in path:
                    try:
                        ln = LinearRing(pts) if (closed_ and len(pts) > 2) else LineString(pts)
                        parts.append(ln.buffer(half))
                    except Exception:
                        pass
                from shapely.ops import unary_union
                band = unary_union(parts) if parts else None
                close = [_ins([], "h")] if op in ("b", "b*") else []
                cutline = {"geom": band, "key": ("cutline", (len(objs),)), "image": True, "cut": True,
                           "ops": [_ins([], "q")] + ([gs["anygs"]] if gs["anygs"] is not None else [])
                           + _clip_ops(gs["clip"]) + [_ins([round(v, 6) for v in m], "cm")]
                           + list(gs["scol"]) + list(gs["sst"].values()) + list(raw) + close
                           + [_ins([], "s" if op == "s" else "S"), _ins([], "Q")]}
            if pending_clip is not None and path:
                cg = geom_of(path, pending_clip)
                if cg is not None:
                    gs["clip"] = cg if gs["clip"] is None else gs["clip"].intersection(cg)
            if op in ("f", "F", "f*", "B", "B*", "b", "b*") and path and gs["fill"] is not None \
                    and (gs.get("fpat") or is_finish_space(gs["fcs"])):
                # Weiß-/Lackfläche (z. B. aus „Farben ersetzen“ oder der Objektauswahl, bereits EIN verschmolzenes
                # Objekt): unverändert durchreichen wie ein Bild – nicht zerlegen, deckt nichts ab
                g = geom_of(path, op.endswith("*"))
                if g is not None and gs["clip"] is not None:
                    g = g.intersection(gs["clip"])
                if g is not None and not g.is_empty:
                    paint = {"F": "f", "B": "f", "b": "f", "B*": "f*", "b*": "f*"}.get(op, op)
                    close = [_ins([], "h")] if op in ("b", "b*") else []
                    shade = bool(gs.get("fpat"))
                    objs.append({"geom": g, "key": ("shade" if shade else "finish", (len(objs),)),
                                 "image": True, "shade": shade, "finish": not shade,
                                 "ops": [_ins([], "q")] + list(gs["gsl"]) + _clip_ops(gs["clip"])
                                 + [_ins([round(v, 6) for v in m], "cm")]
                                 + ([gs["fcs_ins"]] if gs["fcs_ins"] is not None else []) + [gs["fill"]]
                                 + list(raw) + close + [_ins([], paint), _ins([], "Q")]})
                path, cur, pending_clip = [], None, None
                raw = []
                continue
            if op in ("f", "F", "f*", "B", "B*", "b", "b*") and path:
                if gs["fill"] is None:
                    raise WeldSkip("unbekannte Füllfarbe")
                g = geom_of(path, op.endswith("*"))
                g0 = g
                if g is not None and gs["clip"] is not None:
                    g = g.intersection(gs["clip"])
                if g is not None and not g.is_empty and g.area > 1e-6:
                    ops = ([gs["gs"]] if gs["gs"] is not None else []) + \
                          ([gs["fcs_ins"]] if gs["fcs_ins"] is not None else []) + [gs["fill"]]
                    o_ = {"geom": g, "key": _weld_norm(gs["fill"], gs["fcs"]) + (
                        (str(gs["gs"].operands[0]),) if gs["gs"] is not None else ()), "ops": ops}
                    if intext is not None and op in ("f", "F", "f*"):
                        o_["t_word"] = intext
                        o_["t_m"] = list(m)
                        o_["t_clip"] = gs["clip"]
                        # Originalkurven des Buchstabens für die unveränderte Ausgabe merken
                        o_["text"] = True
                        # Beschneidungspfad nur, wenn er den Buchstaben wirklich beschneidet (sonst würde
                        # CorelDRAW jeden Buchstaben als PowerClip importieren)
                        clipped = gs["clip"] is not None and not gs["clip"].buffer(0.05).contains(g0)
                        o_["t_clipped"] = clipped
                        o_["t_pre"] = [_ins([], "q")] + (_clip_ops(gs["clip"]) if clipped else []) + \
                            [_ins([round(v, 6) for v in m], "cm")]
                        o_["t_raw"] = list(raw)
                        o_["t_op"] = op
                        o_["t_path"] = list(raw) + [_ins([], op), _ins([], "Q")]
                    objs.append(o_)
            if cutline is not None and cutline["geom"] is not None and not cutline["geom"].is_empty:
                objs.append(cutline)
            path, cur, pending_clip = [], None, None
            raw = []
        elif op == "BMC" and a and _text_tag(a[0]) is not None:
            intext = _text_tag(a[0])
        elif op == "EMC" and intext is not None:
            intext = None
        elif op in ("BT", "Tj", "TJ", "'", '"'):
            raise WeldSkip("Text – erst „Text in Kurven“")
        elif op == "sh":
            # Verlauf unverändert an seiner Stelle durchreichen (wie ein Bild): deckt nichts ab, wird von Weiß
            # nicht beschnitten, schließt darunterliegende Farbgruppen. Fläche = Clip ∩ BBox × CTM
            from shapely.geometry import Polygon
            shs = res.get("/Shading") if isinstance(res, pikepdf.Dictionary) else None
            sd = shs.get(a[0]) if isinstance(shs, pikepdf.Dictionary) and a else None
            if sd is None:
                raise WeldSkip("Verlauf")
            g = None
            try:
                bb = [float(v) for v in sd.get("/BBox")] if sd.get("/BBox") is not None else None
            except Exception:
                bb = None
            if bb:
                g = Polygon([_tp(m, bb[0], bb[1]), _tp(m, bb[2], bb[1]), _tp(m, bb[2], bb[3]),
                             _tp(m, bb[0], bb[3])]).buffer(0)
            if gs["clip"] is not None:
                g = gs["clip"] if g is None else g.intersection(gs["clip"])
            if g is None:
                g = sbox(-1e5, -1e5, 1e5, 1e5)          # ohne Clip/BBox: ganze Seite
            if not g.is_empty and g.area > 1e-6:
                objs.append({"geom": g, "key": ("shade", (len(objs),)), "image": True, "shade": True,
                             "ops": [_ins([], "q")] + list(gs["gsl"]) + _clip_ops(gs["clip"])
                             + [_ins([round(v, 6) for v in m], "cm"), ins, _ins([], "Q")]})
        elif op == "Do":
            xo = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
            img = xo.get(a[0]) if isinstance(xo, pikepdf.Dictionary) and a else None
            if img is not None and str(img.get("/Subtype", "")) == "/Form":
                # transparente Gruppe (beim Auflösen bewusst erhalten): unverändert durchreichen wie ein Bild;
                # Fläche = BBox × Matrix × CTM ∩ Clip
                from shapely.geometry import Polygon
                try:
                    bb = [float(v) for v in img.BBox]
                    fm = _mul([float(v) for v in img.get("/Matrix", [1, 0, 0, 1, 0, 0])], m)
                    g = Polygon([_tp(fm, bb[0], bb[1]), _tp(fm, bb[2], bb[1]), _tp(fm, bb[2], bb[3]),
                                 _tp(fm, bb[0], bb[3])]).buffer(0)
                except Exception:
                    raise WeldSkip("Form")
                if gs["clip"] is not None:
                    g = g.intersection(gs["clip"])
                if not g.is_empty and g.area > 1e-6:
                    objs.append({"geom": g, "key": ("image", (len(objs),)), "image": True, "form": True,
                                 "ops": [_ins([], "q")] + list(gs["gsl"])
                                 + _clip_ops(gs["clip"])
                                 + [_ins([round(v, 6) for v in m], "cm"), ins, _ins([], "Q")]})
                continue
            if img is None or str(img.get("/Subtype", "")) != "/Image":
                raise WeldSkip("Form")
            # Bild bleibt unverändert an seiner Stelle; Fläche = Einheitsquadrat × CTM ∩ Clip
            from shapely.geometry import Polygon
            g = Polygon([_tp(m, 0, 0), _tp(m, 1, 0), _tp(m, 1, 1), _tp(m, 0, 1)]).buffer(0)
            if gs["clip"] is not None:
                g = g.intersection(gs["clip"])
            if not g.is_empty and g.area > 1e-6:
                objs.append({"geom": g, "key": ("image", (len(objs),)), "image": True,
                             "ops": [_ins([], "q")] + ([gs["gs"]] if gs["gs"] is not None else [])
                             + _clip_ops(gs["clip"])
                             + [_ins([round(v, 6) for v in m], "cm"), ins, _ins([], "Q")]})
        elif op in ("BI", "ID", "EI"):
            raise WeldSkip("Inline-Bild")
    return objs


def _clip_ops(clip):
    """Clip-Geometrie (Seitenkoordinaten) → Befehle „Pfad W* n“ (leer ohne Clip)."""
    if clip is None or clip.is_empty:
        return []
    ops = []
    for poly in getattr(clip, "geoms", [clip]):
        if poly.geom_type != "Polygon":
            continue
        for ring in [poly.exterior, *poly.interiors]:
            c = list(ring.coords)[:-1]
            if len(c) < 3:
                continue
            ops.append(_ins([round(c[0][0], 3), round(c[0][1], 3)], "m"))
            ops += [_ins([round(x, 3), round(y, 3)], "l") for x, y in c[1:]]
            ops.append(_ins([], "h"))
    return ops + [_ins([], "W*"), _ins([], "n")] if ops else []


def _weld_groups(objs, all_same=False):
    """Gleiche Farbe vereinigen, ohne das Aussehen zu verfälschen (seit 1.15.12):
    gleichfarbige Teile, die sich berühren oder überlappen, werden eine Gruppe – auch wenn andersfarbige Teile
    dazwischen gezeichnet wurden (z. B. Linien und Flächen im Wechsel). Eine Gruppe wird an der Stelle ihres
    letzten Mitglieds gezeichnet; wo ein Teil dadurch über einem Objekt zu liegen käme, das ursprünglich darüber
    lag, wird es um dieses Objekt beschnitten (dort war es ohnehin verdeckt). Bilder werden nie beschnitten:
    eine Gruppe, die ein Bild überlappt, nimmt danach keine Teile mehr auf.
    all_same=True (Formen › „In Farbflächen umwandeln“, 240): alle gleichfarbigen Teile werden EINE Gruppe, auch ohne
    Berührung (je Farbe ein Objekt).
    Rückgabe: [(ops, Geometrie, Anzahl)] in Zeichenreihenfolge."""
    from shapely import STRtree
    from shapely.ops import unary_union
    n = len(objs)
    if not n:
        return []
    keys = _cluster_colors([o["key"][:2] for o in objs])
    kof = [keys[o["key"][:2]] + o["key"][2:] if not o.get("image") else ("image", i) for i, o in enumerate(objs)]
    geoms = [o["geom"] for o in objs]
    tree = STRtree(geoms)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    sealed = set()
    last_of = {}
    for i, o in enumerate(objs):
        g = geoms[i]
        if o.get("image"):
            for j in tree.query(g, predicate="intersects"):
                j = int(j)
                if j < i and not objs[j].get("image") and g.intersection(geoms[j]).area > 1e-4:
                    sealed.add(find(j))
            continue
        cand = set()
        if all_same:
            r0 = last_of.get(kof[i])
            if r0 is not None:
                r0 = find(r0)
                if r0 not in sealed:
                    cand.add(r0)
            last_of[kof[i]] = i
        for j in ([] if all_same else tree.query(g, predicate="dwithin", distance=2 * WELD_CLOSE + 1e-6)):
            j = int(j)
            if j < i and kof[j] == kof[i]:
                r = find(j)
                if r not in sealed:
                    cand.add(r)
        for r in cand:
            parent[r] = i if r != i else r
        # i ist jetzt Wurzel seiner Gruppe (die zuletzt gezeichnete Stelle)
    root = [find(i) for i in range(n)]
    pos = {}
    for i in range(n):
        pos[root[i]] = max(pos.get(root[i], -1), i)
    # beschneiden, wo die neue Reihenfolge ein früher verdecktes Teil nach oben brächte
    trimmed = list(geoms)
    for i in range(n):
        if objs[i].get("image"):
            continue
        cut = []
        for j in tree.query(geoms[i], predicate="intersects"):
            j = int(j)
            if j <= i or root[j] == root[i]:
                continue
            pj = j if objs[j].get("image") else pos[root[j]]
            if pos[root[i]] > pj and geoms[i].intersection(geoms[j]).area > 1e-4:
                cut.append(geoms[j])
        if cut:
            trimmed[i] = geoms[i].difference(unary_union(cut))
    members = {}
    for i in range(n):
        if not objs[i].get("image"):
            members.setdefault(root[i], []).append(i)
    items = []
    for r, mem in members.items():
        items.append((pos[r], "g", r, mem))
    for i in range(n):
        if objs[i].get("image"):
            items.append((i, "i", i, None))
    items.sort(key=lambda t: t[0])
    out = []
    for _p, kind, r, mem in items:
        if kind == "i":
            out.append((objs[r]["ops"], None, 1))
            continue
        parts = [trimmed[m] for m in mem if not trimmed[m].is_empty]
        if not parts:
            continue
        u = close_hairlines(unary_union(parts).buffer(0))
        if WELD_SIMPLIFY:
            u = u.simplify(WELD_SIMPLIFY, preserve_topology=True)
        out.append((objs[mem[0]]["ops"], u, len(mem)))
    return out


def weld_colors(pdf):
    """Gleichfarbige, sich berührende/überlappende Objekte zu je einem Objekt vereinigen (wie
    „Verschmelzen“ in CorelDRAW). Fast gleiche Farben (Toleranz COLOR_TOL) und Fläche/Kontur gelten als
    gleich. Jede zusammenhängende Form wird ein eigenes Objekt (Inseln einer Form, z. B. Punkt des „i“,
    bleiben getrennt; Innenräume sind Löcher). Voraussetzung: flache Seite nur aus Flächen (nach Text in
    Kurven, Linien in Objekte, Formen auflösen). Rückgabe: (Objekte vorher, nachher, [übersprungene Seiten mit Grund])."""
    before = after = 0
    skipped = []
    for i, page in enumerate(pdf.pages):
        res = _page_resources(page.obj)
        try:
            objs = _weld_collect(pikepdf.parse_content_stream(page), res)
        except WeldSkip as e:
            skipped.append((i + 1, str(e)))
            continue
        except Exception as e:
            skipped.append((i + 1, f"Fehler: {e}"))
            continue
        if not objs:
            continue
        groups = _weld_groups(objs)
        new = [_ins([], "q")]
        n_out = 0
        for ops, g, _n in groups:
            if g is None:            # Bild unverändert
                new += list(ops)
                continue
            polys = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]
            if not polys:
                continue
            new.append(_ins([], "q"))
            new += list(ops)
            for poly in polys:
                for ring in [poly.exterior, *poly.interiors]:
                    c = list(ring.coords)[:-1]
                    if len(c) < 3:
                        continue
                    new.append(_ins([round(c[0][0], 3), round(c[0][1], 3)], "m"))
                    new += [_ins([round(x, 3), round(y, 3)], "l") for x, y in c[1:]]
                    new.append(_ins([], "h"))
                new.append(_ins([], "f*"))
                n_out += 1
            new.append(_ins([], "Q"))
        new.append(_ins([], "Q"))
        page.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(new))
        before += len(objs)
        after += n_out
    return before, after, skipped


HAIR_MM_DEFAULT = 0.1


def fix_hairlines(pdf, min_mm=HAIR_MM_DEFAULT, all_thin=False):
    """Haarlinien (Linienbreite 0 – der RIP druckt sie als ein Gerätepixel, bei 1200 dpi ≈ 0,02 mm) und
    mit all_thin auch alle dünneren Konturen auf min_mm setzen. Die wirksame Breite wird mit der CTM
    gerechnet, auch in Formen (mit der CTM ihres ersten Aufrufs). Vor dem Pfad wird die neue Linienbreite
    gesetzt, nach dem Malbefehl die alte wieder; Schneidekonturen bleiben unverändert.
    Rückgabe: (Anzahl Haarlinien, Anzahl angehobener dünner Linien)."""
    min_pt = float(min_mm) / MM
    stats = {"zero": 0, "thin": 0}
    done = set()

    def process(instrs, res, base):
        gsd = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
        xd = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
        st = {"ctm": list(base), "w": 1.0, "cut": False}
        stack, out, calls = [], [], []
        pstart, clip, changed = None, False, False
        for ins in instrs:
            if not isinstance(ins, CSI):
                out.append(ins)
                continue
            op = str(ins.operator)
            a = list(ins.operands)
            try:
                if op in ("m", "re", "l", "c", "v", "y", "h"):
                    if pstart is None:
                        pstart = len(out)
                elif op in ("W", "W*"):
                    clip = True
                elif op in ("S", "s", "B", "B*", "b", "b*"):
                    m = st["ctm"]
                    sc = math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
                    w = st["w"]
                    kind = None
                    if pstart is not None and not st["cut"] and sc > 0:
                        if w <= 0:
                            kind = "zero"
                        elif all_thin and w * sc < min_pt - 1e-6:
                            kind = "thin"
                    if kind:
                        # neue Breite vor dem Pfad, danach die alte wieder (kein q/Q – ein Beschneidungspfad
                        # „W S“ muss weiter gelten)
                        out[pstart:pstart] = [_ins([round(min_pt / sc, 4)], "w")]
                        out.append(ins)
                        out.append(_ins([round(w, 6)], "w"))
                        stats[kind] += 1
                        changed = True
                        pstart, clip = None, False
                        continue
                    pstart, clip = None, False
                elif op in ("f", "F", "f*", "n"):
                    pstart, clip = None, False
                elif op == "q":
                    stack.append(dict(st, ctm=list(st["ctm"])))
                elif op == "Q":
                    if stack:
                        st = stack.pop()
                elif op == "cm":
                    st["ctm"] = _mul([float(v) for v in a], st["ctm"])
                elif op == "w":
                    st["w"] = abs(float(a[0]))
                elif op == "gs" and isinstance(gsd, pikepdf.Dictionary) and a and a[0] in gsd:
                    e = gsd[a[0]]
                    if "/LW" in e:
                        st["w"] = abs(float(e.LW))
                elif op == "CS":
                    st["cut"] = is_cut_space(_cs_key(a[0], res))
                elif op in ("G", "RG", "K"):
                    st["cut"] = False
                elif op == "Do" and isinstance(xd, pikepdf.Dictionary) and a:
                    x = xd.get(a[0])
                    if x is not None and str(x.get("/Subtype")) == "/Form":
                        fm = [float(v) for v in x.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                        calls.append((x, _mul(fm, st["ctm"])))
            except Exception:
                pass
            out.append(ins)
        return (out if changed else None), calls

    def walk(obj, res, base, depth, is_page):
        new, calls = process(pikepdf.parse_content_stream(obj if not is_page else pikepdf.Page(obj)), res, base)
        if new is not None:
            data = pikepdf.unparse_content_stream(new)
            if is_page:
                obj["/Contents"] = pdf.make_stream(data)
            else:
                obj.write(data)
        for x, ctm in calls:
            try:
                key = x.objgen
            except Exception:
                key = id(x)
            if key in done or depth > 12:
                continue
            done.add(key)
            walk(x, x.get("/Resources", res), ctm, depth + 1, False)

    for page in pdf.pages:
        try:
            walk(page.obj, _page_resources(page.obj), [1, 0, 0, 1, 0, 0], 0, True)
        except Exception:
            continue
    return stats["zero"], stats["thin"]


def remove_rgb_output_intent(pdf):
    """Übergabe an PrintFactory: RGB-Output-Intents entfernen (z. B. PDF/A-sRGB aus Canva). Mit einem RGB-Output-Intent
    rechnet der PrintFactory Editor in RGB, ordnet Weiß-/Lack-Spotfarben (RDG_WHITE, RDG_GLOSS …) nicht den Kanälen
    White/Varnish zu und legt sie als zusätzliche Farben an. CMYK- und andere Output Intents bleiben.
    Rückgabe: Anzahl entfernter Output Intents."""
    oi = pdf.Root.get("/OutputIntents")
    if not isinstance(oi, pikepdf.Array):
        return 0
    keep, n = [], 0
    for o in oi:
        rgb = False
        try:
            prof = o.get("/DestOutputProfile")
            if prof is not None:
                rgb = int(prof.get("/N", 0)) == 3 or bytes(prof.read_bytes()[16:20]) == b"RGB "
        except Exception:
            rgb = False
        if rgb:
            n += 1
        else:
            keep.append(o)
    if n:
        if keep:
            pdf.Root["/OutputIntents"] = pikepdf.Array(keep)
        else:
            del pdf.Root["/OutputIntents"]
    return n


def clean_marked_content(pdf):
    """Mildere Bereinigung für PrintFactory: nur Marked Content und Strukturbaum entfernen (der Neuaufbau
    zerlegt die Inhalte ohnehin). Output Intent, Metadaten, Ebenen und Lesezeichen bleiben."""
    root = pdf.Root
    for k in ("/StructTreeRoot", "/MarkInfo"):
        if k in root:
            del root[k]

    def strip(instrs, _res, _pdf):
        new = [i for i in instrs if not (isinstance(i, CSI) and str(i.operator) in _MC)]
        return new if len(new) != len(instrs) else None
    _each_content(pdf, strip)
    for page in pdf.pages:
        if "/StructParents" in page.obj:
            del page.obj["/StructParents"]


def export(src_path, out_path, flatten=False, strokes=False, doubles=False, invisible=True,
           text=False, weld=False, hidden=False, white=False, smooth=False, hair=None, hair_all=False,
           target="corel", strip_bleed=False):
    """PDF für CorelDRAW/CoCut (target="corel") bzw. PrintFactory Editor (target="pf") schreiben.
    hair = Mindestbreite in mm für Haarlinien (None = aus). Gibt einen kurzen Bericht zurück.
    Für PrintFactory bleiben CMYK-Output-Intent, Metadaten, Ebenen und PDF-Version erhalten (ein RGB-Output-Intent wird
    entfernt); Marked Content nur, wenn neu aufgebaut wird."""
    info = []
    pf = target == "pf"
    with pikepdf.open(src_path) as pdf:
        rebuild = weld or hidden or white or smooth
        if strip_bleed:                  # CoCut/Schnittvorschau: Überfüllung gehört nicht zum Schnitt
            from .bleed import strip
            if strip(pdf):
                info.append("Überfüllung entfernt")
        if not pf:
            clean_structure(pdf, keep_layers=not rebuild)     # Ebenen für CorelDRAW behalten (seit 1.9.4)
            info.append("Struktur bereinigt")
        elif rebuild:
            clean_marked_content(pdf)
        if rebuild:                      # Neuaufbau: Marked Content entfernt, Ebenen von PrimeView wären leer
            try:
                from . import layers
                layers.drop(pdf)
            except Exception:
                pass
        if pf:
            no = remove_rgb_output_intent(pdf)
            if no:
                info.append("RGB-Output-Intent entfernt")
        if invisible:
            ni = remove_invisible(pdf)
            if ni:
                info.append(f"{ni} unsichtbare(s) Objekt(e) entfernt")
        fs = {} if doubles else None
        found = find_double_contours(pdf, src_path, fs, weld=weld, hidden=hidden) if doubles else None
        if text:
            ng, nk, kept = text_to_curves(pdf, mark=rebuild)
            if ng:
                info.append(f"Text in Kurven ({ng} Zeichen)")
            if nk:
                info.append(f"{nk} Textblock/-blöcke bleiben Text" + (f" ({', '.join(sorted(kept))})" if kept else ""))
        else:
            nk = 0
        if (not text or nk) and not pf:
            nf = fix_fonts(pdf)
            if nf:
                info.append(f"{nf} Schriftzeichen korrigiert")
        if not text or nk:
            try:
                miss = missing_fonts(pdf)
            except Exception:
                miss = []
            if miss:
                info.append("nicht installiert: " + ", ".join(miss[:6]) + (" …" if len(miss) > 6 else ""))
        if hair:
            nz, nt = fix_hairlines(pdf, hair, hair_all)
            w_txt = f"{hair:.2f} mm".replace(".", ",")
            if nz:
                info.append(f"{nz} Haarlinie(n) auf {w_txt} gesetzt")
            if nt:
                info.append(f"{nt} dünne Linie(n) auf {w_txt} angehoben")
        if flatten or rebuild:
            kept_groups = inline_forms(pdf, keep_groups=pf)
            info.append("Formen aufgelöst" + (f" ({kept_groups} transparente Gruppe(n) erhalten)"
                                              if kept_groups else ""))
        if strokes or rebuild:
            n = strokes_to_fills(pdf)
            info.append(f"{n} Kontur(en) in Flächen umgewandelt")
            kept = getattr(strokes_to_fills, "last_cut_kept", 0)
            if kept:
                info.append(f"{kept} Schneidekontur(en) als Linie belassen")
        if rebuild:
            from . import cutprep
            st = cutprep.prepare(pdf, weld=weld, hidden=hidden, white=white, smooth=smooth)
            if st["colors_merged"]:
                info.append(f"{st['colors_merged']}× fast gleiche Farbe vereinheitlicht")
            if st["white"]:
                info.append(f"{st['white']} weiße Fläche(n) ausgespart")
            if st["hidden"]:
                info.append(f"{st['hidden']} verdeckte(s) Objekt(e) entfernt")
            if st["before"]:
                info.append((f"verschmolzen: {st['before']} → {st['after']} Objekte" if weld
                             else f"{st['after']} Objekte") + (", Kurven geglättet" if smooth else ""))
            if st.get("spikes"):
                info.append(f"{st['spikes']} Rückläufer bereinigt")
            if st.get("text_exact"):
                info.append(f"{st['text_exact']} Buchstaben mit Originalkurven (nicht geglättet), "
                            f"je Wort kombiniert: {st.get('text_words', 0)} Objekte")
            if st.get("images"):
                info.append(f"{st['images']} Bild(er) unverändert übernommen")
            if st.get("shades"):
                info.append(f"{st['shades']} Verlauf/Verläufe unverändert übernommen")
            for pg, why in st["skipped"]:
                info.append(f"S. {pg} nicht aufbereitet ({why})")
            if fs is not None and weld:
                fs.clear()       # Fläche + Kontur ist jetzt ein Objekt – Markierung entfällt
        if doubles:
            n, mm = mark_double_contours(pdf, found, fs)
            info.append(f"{n} Doppelkontur-Stelle(n) markiert ({mm:.0f} mm)".replace(".", ",") if n
                        else "keine Doppelkonturen")
            nfs = sum(len(v) for v in fs.values())
            if nfs:
                info.append(f"{nfs} Objekt(e) aus Fläche und Kontur markiert")
        if text and rebuild:
            strip_text_marks(pdf)
        try:
            pdf.remove_unreferenced_resources()
        except Exception:
            pass
        if pf:
            pdf.save(out_path, compress_streams=True)
        else:
            pdf.save(out_path, object_stream_mode=pikepdf.ObjectStreamMode.disable,
                     compress_streams=True, force_version="1.4")
    return info


# ---------------------------------------------------------------------------
# 4. Doppelkonturen kennzeichnen
# ---------------------------------------------------------------------------
MM = 25.4 / 72
LOCAL_BACKTRACK_PT = 6.0 / MM          # Rücklauf im selben Pfad kürzer als 6 mm zählt nicht
DBIN = 40.0
MARK_RGB = (1.0, 0.0, 1.0)             # Magenta
MARK_WIDTH = 1.0 / MM                  # 1 mm


def _mul(a, b):
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def _tp(m, x, y):
    return (x * m[0] + y * m[2] + m[4], x * m[1] + y * m[3] + m[5])


def _color_key(ins, res):
    """Vergleichsschlüssel einer Konturfarbe (gleiche Farbe = gleicher Schlüssel)."""
    op = str(ins.operator)
    vals = tuple(round(float(v), 4) for v in ins.operands if not isinstance(v, pikepdf.Name))
    return (op, vals)


def _cs_key(name, res):
    try:
        csd = res.get("/ColorSpace") if isinstance(res, pikepdf.Dictionary) else None
        cs = csd.get(name) if isinstance(csd, pikepdf.Dictionary) else None
        if isinstance(cs, pikepdf.Array) and len(cs) > 1:
            fam = str(cs[0])
            if fam == "/Separation":
                return ("Sep", str(cs[1]))
            if fam == "/DeviceN":
                return ("DevN", tuple(str(n) for n in cs[1]))
            if fam == "/ICCBased":
                return ("ICC", int(cs[1].get("/N", 0)))
            return (fam,)
        if cs is not None:
            return (str(cs),)
    except Exception:
        pass
    return (str(name),)


def collect_strokes(page_obj, fills=None):
    """Alle Konturen einer Seite in Seitenkoordinaten: [(Farbschlüssel, [(geschlossen, Punkte)])].
    Mit fills=[] werden dort zusätzlich die Flächen gesammelt: (Farbschlüssel, Teilpfade, gerade-ungerade)."""
    out = []

    def walk(instrs, res, ctm, depth):
        gs = {"ctm": ctm, "col": ("G", (0.0,)), "cs": None, "fcol": ("g", (0.0,)), "fcs": None,
              "w": 1.0, "ca": 1.0, "CA": 1.0, "J": 0, "j": 0, "M": 10.0}
        stack, path, cur, start = [], [], None, None

        def flush_sub(closed):
            nonlocal cur
            if cur and len(cur) > 1:
                path.append((closed, cur))
            cur = None

        for ins in instrs:
            if not isinstance(ins, CSI):
                continue
            op = str(ins.operator)
            a = list(ins.operands)
            m = gs["ctm"]
            try:
                if op == "q":
                    stack.append(dict(gs))
                elif op == "Q":
                    if stack:
                        gs = stack.pop()
                elif op == "cm":
                    gs["ctm"] = _mul([float(v) for v in a], gs["ctm"])
                elif op == "w":
                    gs["w"] = abs(float(a[0]))
                elif op == "J":
                    gs["J"] = int(a[0])
                elif op == "j":
                    gs["j"] = int(a[0])
                elif op == "M":
                    gs["M"] = float(a[0])
                elif op == "gs" and isinstance(res, pikepdf.Dictionary):
                    gd = res.get("/ExtGState")
                    e = gd.get(a[0]) if isinstance(gd, pikepdf.Dictionary) else None
                    if e is not None:
                        if "/LW" in e:
                            gs["w"] = abs(float(e.LW))
                        if "/LC" in e:
                            gs["J"] = int(e.LC)
                        if "/LJ" in e:
                            gs["j"] = int(e.LJ)
                        if "/ML" in e:
                            gs["M"] = float(e.ML)
                        if "/ca" in e:
                            gs["ca"] = float(e.ca)
                        if "/CA" in e:
                            gs["CA"] = float(e.CA)
                elif op in ("G", "RG", "K"):
                    gs["col"] = _color_key(ins, res)
                elif op == "CS":
                    gs["cs"] = _cs_key(a[0], res)
                    gs["col"] = (gs["cs"], ())
                elif op in ("SC", "SCN"):
                    gs["col"] = (gs["cs"], _color_key(ins, res)[1])
                elif op in ("g", "rg", "k"):
                    gs["fcol"] = _color_key(ins, res)
                elif op == "cs":
                    gs["fcs"] = _cs_key(a[0], res)
                    gs["fcol"] = (gs["fcs"], ())
                elif op in ("sc", "scn"):
                    if a and isinstance(a[-1], pikepdf.Name):
                        gs["fcol"] = None           # Muster
                    else:
                        gs["fcol"] = (gs["fcs"], _color_key(ins, res)[1])
                elif op == "m":
                    flush_sub(False)
                    start = _tp(m, float(a[0]), float(a[1]))
                    cur = [start]
                elif op == "l":
                    p = _tp(m, float(a[0]), float(a[1]))
                    if cur is None:
                        cur = [start or p]
                    cur.append(p)
                elif op in ("c", "v", "y"):
                    if cur is None:
                        cur = [start or (0.0, 0.0)]
                    p0 = cur[-1]
                    f = [float(v) for v in a]
                    if op == "c":
                        c1, c2, e = _tp(m, f[0], f[1]), _tp(m, f[2], f[3]), _tp(m, f[4], f[5])
                    elif op == "v":
                        c1, c2, e = p0, _tp(m, f[0], f[1]), _tp(m, f[2], f[3])
                    else:
                        c1, c2, e = _tp(m, f[0], f[1]), _tp(m, f[2], f[3]), _tp(m, f[2], f[3])
                    cur.extend(_flatten_cubic(p0, c1, c2, e, 0.05))
                elif op == "h":
                    if cur:
                        s0 = cur[0]
                        flush_sub(True)
                        start = s0
                elif op == "re":
                    flush_sub(False)
                    x, y, w, h = (float(v) for v in a)
                    path.append((True, [_tp(m, x, y), _tp(m, x + w, y), _tp(m, x + w, y + h),
                                        _tp(m, x, y + h)]))
                elif op in ("S", "s", "B", "B*", "b", "b*", "f", "F", "f*", "n"):
                    flush_sub(op in ("s", "b", "b*"))
                    if op in ("S", "s", "B", "B*", "b", "b*") and path:
                        out.append((gs["col"], path))
                    if fills is not None and path:
                        m_ = gs["ctm"]
                        scale = math.sqrt(abs(m_[0] * m_[3] - m_[1] * m_[2])) or 1.0
                        both = op in ("B", "B*", "b", "b*")
                        if op in ("f", "F", "f*") or both:
                            fills.append({"kind": "fill", "col": gs["fcol"], "alpha": gs["ca"],
                                          "subs": [pts for _c, pts in path], "eo": op.endswith("*"),
                                          "both": both})
                        if op in ("S", "s") or both:
                            fills.append({"kind": "stroke", "col": gs["col"], "alpha": gs["CA"],
                                          "geo": path, "w": gs["w"] * scale, "both": both,
                                          "J": gs["J"], "j": gs["j"], "M": gs["M"]})
                    path, cur = [], None
                elif op == "Do" and depth < 12 and isinstance(res, pikepdf.Dictionary):
                    xd = res.get("/XObject")
                    x = xd.get(a[0]) if isinstance(xd, pikepdf.Dictionary) else None
                    if x is not None and str(x.get("/Subtype")) == "/Form":
                        fm = [float(v) for v in x.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                        walk(pikepdf.parse_content_stream(x), x.get("/Resources", res),
                             _mul(fm, gs["ctm"]), depth + 1)
            except Exception:
                continue

    res = _page_resources(page_obj)
    walk(pikepdf.parse_content_stream(pikepdf.Page(page_obj)), res, [1, 0, 0, 1, 0, 0], 0)
    return out


COLOR_TOL = 0.02        # Farben gelten als gleich bis 2 % je Kanal (z. B. 124/172/180 ↔ 123/173/179)


def _cluster_colors(keys, tol=COLOR_TOL):
    """Farbschlüssel → Vertreter; fast gleiche Farben (gleiche Art, Abweichung ≤ tol je Kanal)
    werden zusammengefasst – Canva & Co. schreiben dieselbe Farbe oft leicht verschieden."""
    reps, out = {}, {}
    for k in keys:
        if k in out:
            continue
        fam, vals = (k[0], tuple(k[1])) if isinstance(k, tuple) and len(k) == 2 else (k, ())
        hit = None
        for r in reps.get((fam, len(vals)), ()):
            if max((abs(a - b) for a, b in zip(vals, r[1])), default=0.0) <= tol:
                hit = r
                break
        if hit is None:
            hit = (fam, vals)
            reps.setdefault((fam, len(vals)), []).append(hit)
        out[k] = hit
    return out


def find_overlaps(strokes, angle_tol_deg=0.6, dist_tol=0.25, min_len=0.7):
    """Übereinanderliegende Konturabschnitte gleicher Farbe (wie ProofView `outline.find_overlaps`,
    aber für alle Konturfarben; fast gleiche Farben zählen als gleich). Rückgabe: [(p, q), …] in Seitenkoordinaten."""
    by_key = {}
    cmap = _cluster_colors([k for k, _g in strokes])
    for idx, (key, geo) in enumerate(strokes):
        key = cmap[key]
        for sub, (closed, pts) in enumerate(geo):
            seq = list(pts) + ([pts[0]] if closed and len(pts) > 2 else [])
            pos = 0.0
            segs = []
            for a, b in zip(seq, seq[1:]):
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L > 0.05:
                    segs.append((a, b, pos + L / 2))
                pos += L
            per = pos if closed else None
            for a, b, mid in segs:
                by_key.setdefault(key, []).append((idx, a, b, sub, mid, per))
    pieces = []
    abin = math.radians(1.0)
    tol = math.radians(angle_tol_deg)
    for _key, segs in by_key.items():
        segs = segs[:60000]
        buckets, prepared = {}, []
        for k, (idx, a, b, sub, mid, per) in enumerate(segs):
            th = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
            if th > math.pi - tol:
                th -= math.pi
            ux, uy = math.cos(th), math.sin(th)
            d = -uy * a[0] + ux * a[1]
            t0, t1 = sorted((ux * a[0] + uy * a[1], ux * b[0] + uy * b[1]))
            prepared.append((idx, th, d, t0, t1, ux, uy, sub, mid, per, a, b))
            buckets.setdefault((math.floor(th / abin), math.floor(d / DBIN)), []).append(k)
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
    return pieces


def overlap_length_mm(pieces):
    """Mehrfach geschnittene Länge (übereinanderliegende Stücke nur einmal gezählt)."""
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
    return total * MM


MANY_SUBS = 40          # ab so vielen Teilpfaden wird die Fläche in einem Schritt gebildet


def _fill_geometry_many(subs, eo):
    """Fläche eines Pfads mit vielen Teilpfaden in einem Schritt (statt Teilpfad für Teilpfad – das
    wird bei Tausenden Teilpfaden quadratisch langsam)."""
    return _fill_area(subs, eo)


def _fill_area(subs, eo):
    """Fläche eines Pfads nach der Füllregel (nonzero bzw. even-odd), exakt auch bei sich selbst
    schneidenden Teilpfaden (Pinselschriften: Schleifen im Außenumriss) und beliebiger Reihenfolge der
    Teilpfade (Illustrator schreibt die Punze vor den Außenring). Einfache Fälle direkt, sonst über
    Flächenstücke: alle Ringe werden verknotet (polygonize), je Stück zählt die Umlaufzahl aller Ringe
    am Innenpunkt – gefüllt bei ≠ 0 (nonzero) bzw. ungerade (even-odd)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    rings, polys, ccw, valid = [], [], [], True
    for pts in subs:
        if len(pts) < 3:
            continue
        ring = list(pts)
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        try:
            raw = Polygon(ring)
        except Exception:
            continue
        if raw.area <= 1e-9 and raw.is_valid:
            continue
        rings.append(ring)
        polys.append(raw)
        ccw.append(raw.exterior.is_ccw)
        valid = valid and raw.is_valid
    if not rings:
        return None
    if valid:
        if len(polys) == 1:
            return polys[0]
        if not eo and all(c == ccw[0] for c in ccw):
            return unary_union(polys)
        if eo and len(polys) <= MANY_SUBS:
            g = None
            for q in polys:
                g = q if g is None else g.symmetric_difference(q)
            return g
    return _rule_faces(rings, eo)


def _winding(xs, ys, x, y):
    """Umlaufzahl eines geschlossenen Linienzugs (numpy-Koordinaten, erster = letzter Punkt) um (x, y)."""
    import numpy as np
    x0, y0, x1, y1 = xs[:-1], ys[:-1], xs[1:], ys[1:]
    cross = (x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)
    up = (y0 <= y) & (y1 > y) & (cross > 0)
    down = (y0 > y) & (y1 <= y) & (cross < 0)
    return int(np.count_nonzero(up)) - int(np.count_nonzero(down))


def _rule_faces(rings, eo):
    import numpy as np
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    from shapely.strtree import STRtree
    lines = [LineString(r) for r in rings]
    faces = list(polygonize(unary_union(lines)))
    if not faces:
        return None
    arrs = [(np.asarray([p[0] for p in r], float), np.asarray([p[1] for p in r], float)) for r in rings]
    boxes = [ln.envelope for ln in lines]
    tree = STRtree(boxes)
    keep = []
    for f in faces:
        pt = f.representative_point()
        x, y = pt.x, pt.y
        w = 0
        for i in tree.query(pt):
            xs, ys = arrs[int(i)]
            w += _winding(xs, ys, x, y)
        if (w % 2) if eo else w:
            keep.append(f)
    if not keep:
        return None
    return unary_union(keep)


def _obj_geometry(o):
    """Fläche, die ein Objekt einnimmt (shapely), oder None."""
    from shapely.geometry import Polygon, LineString, LinearRing
    from shapely.ops import unary_union
    from shapely.validation import make_valid
    try:
        if o["kind"] == "fill":
            return _fill_area(o["subs"], o["eo"])
        hw = max(o["w"] / 2.0, 0.5)
        parts = []
        for closed, pts in o["geo"]:
            if len(pts) < 2:
                continue
            ln = LinearRing(pts) if closed and len(pts) >= 3 else LineString(pts)
            parts.append(ln.buffer(hw, cap_style="flat", join_style="mitre"))
        return unary_union(parts) if parts else None
    except Exception:
        return None


def _bbox_iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def find_stacked(objs, page_area, min_iou=0.8, big_share=0.25, big_iou=0.98):
    """Objekte (beliebiger Farbe, Fläche oder Kontur), die fast deckungsgleich übereinanderliegen –
    im Umrissmodus nicht zu unterscheiden. Rückgabe: [(Umriss-Ringe, Beschreibung)]."""
    from shapely.strtree import STRtree
    geoms, meta = [], []
    for o in objs:
        g = _obj_geometry(o)
        if g is None or g.is_empty or g.area < 0.5:
            continue
        geoms.append(g)
        meta.append(o)
    if len(geoms) < 2:
        return []
    tree = STRtree(geoms)
    out, seen = [], set()
    for i, g in enumerate(geoms):
        for j in tree.query(g):
            j = int(j)
            if j <= i or (i, j) in seen:
                continue
            h = geoms[j]
            ga, ha = g.area, h.area
            need0 = big_iou if max(ga, ha) > big_share * page_area else min_iou
            if min(ga, ha) < need0 * max(ga, ha):
                continue                    # Flächen zu verschieden: IoU kann den Grenzwert nicht erreichen
            bi = _bbox_iou(g.bounds, h.bounds)
            if bi < 0.5 * need0:
                continue                    # Rahmen decken sich kaum
            inter = g.intersection(h).area
            union = ga + ha - inter
            # große Objekte (z. B. Hintergründe) nur, wenn sie praktisch deckungsgleich sind – sonst
            # würde jeder Hintergrund mit einem etwas kleineren Panel darauf als Doppel gelten
            need = big_iou if max(g.area, h.area) > big_share * page_area else min_iou
            if union <= 0 or inter / union < need:
                continue
            seen.add((i, j))
            u = g.union(h)
            rings = []
            for poly in (getattr(u, "geoms", None) or [u]):
                if hasattr(poly, "exterior"):
                    rings.append(list(poly.exterior.coords))
            out.append((rings, (meta[i], meta[j])))
    return out


def remove_invisible(pdf):
    """Flächen, Konturen und Text mit Deckkraft 0 (ca/CA = 0, z. B. Canvas unsichtbare Link-/Alt-Text-
    Rechtecke und die unsichtbare Textkopie unter Schrift mit Schatten) nicht mehr malen: f/S → n,
    B → nur der sichtbare Teil; Text → Textmodus 3 (unsichtbar, Position läuft weiter) bzw. nur der
    sichtbare Teil. Gibt die Anzahl zurück."""
    stats = {"n": 0}
    TEXT_OPS = ("Tj", "TJ", "'", '"')

    def fn(instrs, res, _pdf):
        gsd = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
        ca = CA = 1.0
        tr = 0
        stack, out, changed = [], [], False
        for ins in instrs:
            if not isinstance(ins, CSI):
                out.append(ins)
                continue
            op = str(ins.operator)
            if op == "q":
                stack.append((ca, CA, tr))
            elif op == "Q" and stack:
                ca, CA, tr = stack.pop()
            elif op == "Tr" and ins.operands:
                try:
                    tr = int(ins.operands[0])
                except Exception:
                    tr = 0
            elif op == "gs" and isinstance(gsd, pikepdf.Dictionary) and ins.operands \
                    and ins.operands[0] in gsd:
                e = gsd[ins.operands[0]]
                try:
                    ca = float(e.ca) if "/ca" in e else ca
                    CA = float(e.CA) if "/CA" in e else CA
                except Exception:
                    pass
            fh, sh = ca <= 0.0, CA <= 0.0
            new = None
            if op in TEXT_OPS and (fh or sh) and tr not in (3, 7):
                clip = 4 if tr >= 4 else 0
                base = tr - clip                    # 0 Fläche, 1 Kontur, 2 beides
                fill = base in (0, 2) and not fh
                stroke = base in (1, 2) and not sh
                want = (2 if fill and stroke else 0 if fill else 1 if stroke else 3) + clip
                if want != tr:
                    out.append(_ins([want], "Tr"))
                    out.append(ins)
                    out.append(_ins([tr], "Tr"))
                    changed = True
                    stats["n"] += 1
                    continue
            if op in ("f", "F", "f*") and fh:
                new = "n"
            elif op in ("S", "s") and sh:
                new = "n"
            elif op in ("B", "B*", "b", "b*") and (fh or sh):
                if fh and sh:
                    new = "n"
                elif fh:
                    new = "s" if op.startswith("b") else "S"
                else:
                    new = op.replace("B", "f").replace("b", "f")
                    if op.startswith("b"):
                        out.append(_ins([], "h"))
            if new is not None:
                out.append(_ins([], new))
                changed = True
                stats["n"] += 1
                continue
            out.append(ins)
        return out if changed else None
    _each_content(pdf, fn)
    return stats["n"]


def _same_color(a, b):
    """Fast gleiche Farbe (Fläche rg und Kontur RG zählen gleich) – für „verschmelzen“."""
    def n(c):
        if not c:
            return c
        fam = {"g": "gray", "G": "gray", "rg": "rgb", "RG": "rgb", "k": "cmyk", "K": "cmyk"}.get(c[0], c[0])
        return (fam, tuple(c[1]))
    a, b = n(a), n(b)
    if not a or not b or a[0] != b[0] or len(a[1]) != len(b[1]):
        return False
    return max((abs(x - y) for x, y in zip(a[1], b[1])), default=0.0) <= COLOR_TOL


def _is_finish_obj(o):
    """Objekt in einer Weiß-, Lack- oder Schneidekontur-Spotfarbe (liegt absichtlich über dem Motiv)."""
    try:
        from .outline import layer_of
        return layer_of(o.get("col")) in ("finish", "cut")
    except Exception:
        return False


def find_double_contours(pdf, src_path=None, fill_stroke=None, weld=False, hidden=False):
    """{Seitenindex: [(p, q), …]}: übereinanderliegende Konturabschnitte gleicher (oder fast gleicher)
    Farbe – vor einer Umwandlung in Objekte gesucht, damit nur echte Doppelungen zählen und nicht die
    Überlappungen an den Knoten umgewandelter Linien."""
    out = {}
    text_boxes = text_stroke_boxes(src_path) if (fill_stroke is not None and src_path) else {}
    for i, page in enumerate(pdf.pages):
        pieces = []
        objs = []
        try:
            ov = find_overlaps(collect_strokes(page.obj, objs))
            pieces = [] if weld else ov       # gleichfarbige Doppel werden beim Verschmelzen eins
        except Exception:
            objs = []
        try:
            mb = [float(v) for v in page.obj.get("/MediaBox", [0, 0, 595, 842])]
            area = abs(mb[2] - mb[0]) * abs(mb[3] - mb[1])
            for rings, pair in ([] if hidden else find_stacked(objs, area)):   # verdeckte werden entfernt
                if weld and _same_color(pair[0].get("col"), pair[1].get("col")):
                    continue
                if any(_is_finish_obj(o) for o in pair):
                    continue            # Weiß/Lack/Schneidekontur liegen absichtlich deckungsgleich
                for r in rings:
                    pieces.extend(zip(r, r[1:]))
        except Exception:
            pass
        if pieces:
            out[i] = pieces
        if fill_stroke is not None:
            try:
                fs = find_fill_stroke(objs, (text_boxes or {}).get(i, ()))
            except Exception:
                fs = []
            if fs:
                fill_stroke[i] = fs
    return out


def count_places(pieces, snap=1.0):
    """Anzahl zusammenhängender Stellen (Stücke, die sich berühren, zählen als eine)."""
    parent = list(range(len(pieces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    grid = {}
    for i, (p, q) in enumerate(pieces):
        for pt in (p, q):
            gx, gy = math.floor(pt[0] / snap), math.floor(pt[1] / snap)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in grid.get((gx + dx, gy + dy), ()):
                        pj = pieces[j]
                        if any(math.dist(pt, e) <= snap for e in pj):
                            ri, rj = find(i), find(j)
                            if ri != rj:
                                parent[ri] = rj
            grid.setdefault((gx, gy), []).append(i)
    return len({find(i) for i in range(len(pieces))})


LAYERS = {
    # Ebene: (Farbe RGB, Linienbreite min/max in mm, Teiler der Formatseite)
    "Doppelkonturen": ((1.0, 0.0, 1.0), 1.0, 5.0, 250),
    "Fläche + Kontur": ((1.0, 0.5, 0.0), 0.25, 1.0, 1200),
}


MANY_STROKES = 50          # ab so vielen Teilpfaden: vektorisierter Weg in _stroke_area (335)


def _stroke_area(o):
    """Fläche einer Kontur (wie „Kontur in Objekt umwandeln“) als shapely-Geometrie."""
    from shapely.geometry import LineString, LinearRing
    from shapely.ops import unary_union
    hw = o["w"] / 2.0
    cap = {0: "flat", 1: "round", 2: "square"}.get(o.get("J", 0), "flat")
    join = {0: "mitre", 1: "round", 2: "bevel"}.get(o.get("j", 0), "mitre")
    ml = max(1.0, o.get("M", 10.0))
    geo = [(c, pts) for c, pts in o["geo"] if len(pts) >= 2]
    if len(geo) > MANY_STROKES:
        # 1.16.25 (335): zusammengefasste CAD-Linien – vektorisiert puffern; dünne Linien mit gröberen Rundungen
        # (Abweichung ≤ 0,02 pt bei halber Linienbreite < 1 pt), sonst wie unten
        import numpy as np
        import shapely
        qs = 4 if hw < 1.0 else 16
        gs = np.array([LinearRing(pts) if c and len(pts) >= 3 else LineString(pts) for c, pts in geo], dtype=object)
        return shapely.union_all(shapely.buffer(gs, hw, quad_segs=qs, cap_style=cap, join_style=join,
                                                mitre_limit=ml))
    parts = []
    for closed, pts in geo:
        g = LinearRing(pts) if closed and len(pts) >= 3 else LineString(pts)
        parts.append(g.buffer(hw, quad_segs=16, cap_style=cap, join_style=join, mitre_limit=ml))
    return unary_union(parts) if parts else None


def _merged(fill, stroke):
    """Fläche ∪ Konturfläche = ein zusammenhängendes Objekt (wie „Verschmelzen“ in CorelDRAW)."""
    from shapely.ops import unary_union
    from shapely.validation import make_valid
    parts = [g for g in (_obj_geometry(fill) if fill else None, _stroke_area(stroke)) if g is not None]
    if not parts:
        return None
    g = make_valid(unary_union(parts)).buffer(0)
    return g if not g.is_empty and g.area > 0 else None


def find_fill_stroke(objs, text_strokes=()):
    """Objekte aus Fläche und Kontur. Rückgabe: Liste von Einträgen
    {"shape": shapely-Fläche} = Fläche und Konturfläche zu einem Objekt vereinigt (Duplikat), bzw.
    {"frame": Linienzug} für Text mit Kontur (Rahmen um die Zeichen).
    a) ein Malbefehl mit Fläche und Kontur (B/B*/b/b*),
    b) derselbe Pfad zweimal – einmal gefüllt, einmal als Kontur (deckungsgleich, Farbe egal),
    c) Text mit Kontur (Darstellungsmodus 1/2/5/6)."""
    from shapely.geometry import MultiLineString
    from shapely.strtree import STRtree
    out = []
    fills, fgeom = [], []
    for o in objs:
        if o["kind"] == "fill" and o["alpha"] > 0 and not o.get("both"):
            rings = [list(pts) + [pts[0]] for pts in o["subs"] if len(pts) > 2]
            if rings:
                try:
                    fgeom.append(MultiLineString(rings))
                    fills.append(o)
                except Exception:
                    pass
    tree = STRtree(fgeom) if fgeom else None
    prev_fill = None
    for o in objs:
        if o["kind"] == "fill" and o.get("both"):
            prev_fill = o
            continue
        if o["kind"] != "stroke" or o["alpha"] <= 0 or o["w"] <= 0:
            continue
        geo = [(c, pts) for c, pts in o["geo"] if len(pts) > 1]
        if not geo:
            continue
        if o.get("both"):
            try:
                g = _merged(prev_fill, o)
            except Exception:
                g = None
            if g is not None:
                out.append({"shape": g})
            continue
        if tree is None:
            continue
        try:
            ml = MultiLineString([list(pts) + ([pts[0]] if c and len(pts) > 2 else []) for c, pts in geo])
        except Exception:
            continue
        tol = max(0.5, o["w"] * 0.25)
        for j in tree.query(ml.buffer(tol)):
            bd = fgeom[int(j)]
            try:
                if abs(bd.length - ml.length) > max(2.0, 0.03 * ml.length):
                    continue
                if ml.hausdorff_distance(bd) <= tol:
                    g = _merged(fills[int(j)], o)
                    if g is not None:
                        out.append({"shape": g})
                    break
            except Exception:
                continue
    for (x0, y0, x1, y1) in text_strokes:
        out.append({"frame": [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]})
    return out


def text_stroke_boxes(src_path):
    """{Seitenindex: [(x0, y0, x1, y1)]} der Textstellen mit Kontur (PDF-Koordinaten)."""
    out = {}
    try:
        import pymupdf
        doc = pymupdf.open(src_path)
    except Exception:
        return out
    try:
        for i, page in enumerate(doc):
            inv = ~page.transformation_matrix
            boxes = []
            try:
                spans = page.get_texttrace()
            except Exception:
                spans = []
            for sp in spans:
                if sp.get("type") != 1:
                    continue
                r = pymupdf.Rect(sp["bbox"]) * inv
                boxes.append((r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1))
            if boxes:
                out[i] = boxes
    finally:
        doc.close()
    return out


SHAPE_STYLE = "transparent"     # Darstellung der Fläche+Kontur-Duplikate: "outline" | "transparent" | "fill"
SHAPE_ALPHA = 0.5           # Deckkraft bei "transparent"


def add_marks(pdf, marks, shape_style=None):
    """marks = {Seitenindex: {Ebene: [Linienzüge]}} – je Ebene eine eigene, nicht druckende
    PDF-Ebene; die Linien liegen obenauf (runde Enden)."""
    ocgs = {}

    def ocg_for(name):
        if name in ocgs:
            return ocgs[name]
        g = pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name("/OCG"), Name=pikepdf.String(name),
            Usage=pikepdf.Dictionary(Print=pikepdf.Dictionary(PrintState=pikepdf.Name("/OFF")),
                                     View=pikepdf.Dictionary(ViewState=pikepdf.Name("/ON")))))
        ocp = pdf.Root.get("/OCProperties")
        if ocp is None:
            ocp = pikepdf.Dictionary(OCGs=pikepdf.Array([]), D=pikepdf.Dictionary(
                Order=pikepdf.Array([]), ON=pikepdf.Array([]), AS=pikepdf.Array([pikepdf.Dictionary(
                    Event=pikepdf.Name("/Print"), Category=pikepdf.Array([pikepdf.Name("/Print")]),
                    OCGs=pikepdf.Array([]))])))
            pdf.Root["/OCProperties"] = ocp
        ocp.OCGs.append(g)
        d = ocp.get("/D")
        if isinstance(d, pikepdf.Dictionary):
            for k in ("/Order", "/ON"):
                if k in d:
                    d[k].append(g)
            try:
                d.AS[0].OCGs.append(g)
            except Exception:
                pass
        ocgs[name] = g
        return g

    for i, page in enumerate(pdf.pages):
        layers = marks.get(i)
        if not layers:
            continue
        o = page.obj
        res = o.get("/Resources")
        if res is None:
            res = _page_resources(o)
            res = pikepdf.Dictionary({k: v for k, v in res.items()}) if res is not None else pikepdf.Dictionary()
            o["/Resources"] = res
        props = res.get("/Properties")
        if not isinstance(props, pikepdf.Dictionary):
            props = pikepdf.Dictionary()
            res["/Properties"] = props
        try:
            mb = [float(v) for v in o.get("/MediaBox", [0, 0, 595, 842])]
            side = max(abs(mb[2] - mb[0]), abs(mb[3] - mb[1]))
        except Exception:
            side = 842
        ops = []
        for k, (name, polylines) in enumerate(layers.items()):
            if not polylines:
                continue
            rgb, wmin, wmax, div = LAYERS[name]
            tag = f"/PVmk{k}"
            props[tag] = ocg_for(name)
            width = max(wmin / MM, min(wmax / MM, side / div))
            ops += [_ins([pikepdf.Name("/OC"), pikepdf.Name(tag)], "BDC"), _ins([], "q"),
                    _ins(list(rgb), "RG"), _ins([round(width, 3)], "w"), _ins([1], "J"), _ins([1], "j"),
                    _ins([pikepdf.Array([]), 0], "d")]
            shapes = [it["shape"] for it in polylines if isinstance(it, dict) and "shape" in it]
            lines = [it["frame"] if isinstance(it, dict) else it for it in polylines
                     if not (isinstance(it, dict) and "shape" in it)]
            style = shape_style or SHAPE_STYLE
            if shapes:
                # Duplikat: Fläche + Kontur vereinigt, als EIN Objekt in der Markierungsfarbe –
                # als Kontur (Umriss), halbtransparente Fläche oder deckende Fläche
                ops.append(_ins(list(rgb), "rg"))
                if style == "transparent":
                    egs = res.get("/ExtGState")
                    if not isinstance(egs, pikepdf.Dictionary):
                        egs = pikepdf.Dictionary()
                        res["/ExtGState"] = egs
                    egs["/PVmkA"] = pdf.make_indirect(pikepdf.Dictionary(
                        Type=pikepdf.Name("/ExtGState"), ca=SHAPE_ALPHA, CA=SHAPE_ALPHA))
                    ops.append(_ins([pikepdf.Name("/PVmkA")], "gs"))
                # alle Duplikate der Seite (mit allen Teilen, z. B. Punkt und Strich des „i“, Innenräume) in
                # EINEM Pfad = in CorelDRAW eine einzige Kombination (ein Kurvenobjekt)
                n0 = len(ops)
                try:
                    from shapely.ops import unary_union
                    shapes = [unary_union(shapes)]   # überlappende Duplikate dürfen kein Loch ergeben (f*)
                except Exception:
                    pass
                for g in shapes:
                    for poly in getattr(g, "geoms", [g]):
                        if poly.geom_type != "Polygon":
                            continue
                        for ring in [poly.exterior, *poly.interiors]:
                            c = list(ring.coords)[:-1]
                            if len(c) < 3:
                                continue
                            ops.append(_ins([round(c[0][0], 3), round(c[0][1], 3)], "m"))
                            ops += [_ins([round(x, 3), round(y, 3)], "l") for x, y in c[1:]]
                            ops.append(_ins([], "h"))
                if len(ops) > n0:
                    ops.append(_ins([], "s" if style == "outline" else "f*"))
            for pl in lines:
                if len(pl) < 2:
                    continue
                ops.append(_ins([round(pl[0][0], 3), round(pl[0][1], 3)], "m"))
                ops += [_ins([round(x, 3), round(y, 3)], "l") for x, y in pl[1:]]
            if lines:
                ops.append(_ins([], "S"))
            ops += [_ins([], "Q"), _ins([], "EMC")]
        if not ops:
            continue
        orig = pikepdf.parse_content_stream(page)
        new = [_ins([], "q")] + list(orig) + [_ins([], "Q")] + ops
        o["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(new))


def mark_double_contours(pdf, found=None, fill_stroke=None):
    """Doppelkonturen je Seite auf der Ebene „Doppelkonturen“ markieren. (Stellen, Länge in mm)."""
    if found is None:
        found = find_double_contours(pdf)
    n_all, mm_all = 0, 0.0
    marks = {}
    for i, pieces in found.items():
        if not pieces:
            continue
        n_all += count_places(pieces)
        mm_all += overlap_length_mm(pieces)
        marks[i] = {"Doppelkonturen": [list(pq) for pq in pieces]}
    for i, lines in (fill_stroke or {}).items():
        if lines:
            marks.setdefault(i, {})["Fläche + Kontur"] = lines
    add_marks(pdf, marks)
    return n_all, mm_all
