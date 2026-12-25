"""Objekte einer Seite auswählen (Werkzeug „Objekte auswählen“) und ihre Form bilden.

Jede Seite wird wie für die Umrisse aufbereitet (Formen eingesetzt, Text in Buchstabenkurven mit Wortnummer),
danach ist jeder Malbefehl ein Objekt mit fortlaufender Nummer (Zeichenreihenfolge). Die Nummern beziehen sich
immer auf die ORIGINALDATEI der Quelle (nicht auf die Kopie mit ersetzten Farben) und sind damit stabil.

Objekt: Fläche (f/F/f*), Kontur (S/s, Fläche = Linienband), beides (B…), Bild (Rechteck = Einheitsquadrat × CTM),
Verlauf (sh: aktuelle Beschneidung). Text, der nicht in Kurven umgewandelt werden konnte, ist nicht wählbar.
Alle Geometrien in PDF-Koordinaten der Seite (shapely); Beschneidungspfade werden berücksichtigt.
"""
import math
import os
import threading

import pikepdf

from . import corel, outline

COLOR_TOL = 0.02             # „gleiche Farbe“ für den Doppelklick (wie beim Verschmelzen)
HAIR_PT = 0.3                # Linienband für Haarlinien (nur zum Treffen/für die Form)

_cache = {}
_order = []
_lock = threading.Lock()
MAX_CACHE = 12
MM = 72.0 / 25.4


class PageObj:
    __slots__ = ("idx", "kind", "geom", "color", "word", "visible", "prep", "span", "core", "subs", "parts_", "part_sub", "hw", "fills", "fcol", "scol", "ctm", "eo", "frec", "srec", "xname", "fgeom", "sgeom", "px", "imginfo",
                 "fop", "sop", "fa", "sa", "lw", "tblock", "wtext", "pvh", "fa0", "sa0")

    def __init__(self, idx, kind, geom, color, word, visible):
        self.idx = idx
        self.kind = kind            # fill | stroke | both | image | shade | text
        self.geom = geom            # shapely-Geometrie (PDF-Koordinaten) oder None
        self.color = color          # Vergleichsschlüssel der Farbe
        self.word = word            # Wortnummer bei umgewandelten Buchstaben
        self.tblock = None          # Textblock (BT … ET) bzw. Wortlaut des Wortes (Objektmanager, seit 1.15.3)
        self.wtext = None
        self.visible = visible      # Deckkraft > 0
        self.pvh = False            # in PrimeView ausgeblendet (Grafikzustand /PVHide, 253)
        self.prep = False
        self.span = None            # (erster Befehl, Malbefehl, Beschneidung) im aufbereiteten Seiteninhalt
        self.core = None            # Schneidekontur: Umriss ohne Linienbreite (PDF-Koordinaten) oder None
        self.subs = None            # Teilpfade [(erster Befehl, letzter Befehl, Punkte)] im aufbereiteten Inhalt
        self.parts_ = None          # Teile (je Teilpfad eine Geometrie) – erst bei Bedarf (parts())
        self.part_sub = None        # Teilpfad (Index in subs) je Teil
        self.hw = 0.0               # halbe Linienbreite (Seitenkoordinaten) bei Konturen
        self.fills = False          # Objekt wird gefüllt
        self.fcol = None            # Füll- und Konturfarbe (Vergleichsschlüssel) beim Malen
        self.scol = None
        self.ctm = None             # Transformationsmatrix beim Malen
        self.eo = False             # Füllregel gerade-ungerade
        self.frec = None            # Befehle, die Füll- bzw. Konturfarbe setzen (für die Überfüllung)
        self.srec = None
        self.xname = None           # Bild: Name des Bild-XObjects in den Ressourcen der aufbereiteten Seite
        self.fgeom = None           # Fläche+Kontur: Geometrie nur der Fläche bzw. nur der Kontur (Punkt 91)
        self.sgeom = None
        self.px = None              # Bild: (Breite, Höhe) in Pixeln (für „Bild hochrechnen“, seit 1.9.0)
        self.imginfo = None         # Bild: dict(text, alpha, ok, reason) für Statuszeile und Bild-Menü (seit 1.9.6)
        self.fop = False            # Überdrucken Fläche / Kontur (Statuszeile, seit 1.9.11)
        self.sop = False
        self.fa = 1.0               # Deckkraft Fläche (ca) / Kontur (CA)
        self.sa = 1.0
        self.fa0 = 1.0              # 321: Deckkraft ohne die in PrimeView zugewiesene (/PVOpac) – für Weiß/Lack
        self.sa0 = 1.0
        self.lw = None              # Linienbreite in pt (Seitenkoordinaten, 0 = Haarlinie) bei Konturen


class PageObjects:
    def __init__(self, objs, info, note="", n_instr=None):
        self.objs = objs            # [PageObj] in Zeichenreihenfolge (idx = Position)
        self.info = info            # Boxen/Drehung der Seite (für outline.Mapper)
        self.note = note
        self.n_instr = n_instr      # Anzahl Befehle des aufbereiteten Inhalts (Wiederverwendung in vecedit.Page)

    def mapper(self, box, rot):
        return outline.Mapper(self.info, box, rot)


# ---------------------------------------------------------------------------
class _LazyCol:
    """Farbschlüssel erst beim Malen berechnen (viele Seiten setzen Farben tausendfach ohne zu malen, 1.15.0)."""
    __slots__ = ("ins", "cs")

    def __init__(self, ins, cs):
        self.ins, self.cs = ins, cs


def _resolve_cols(gs):
    for k in ("fill", "stroke"):
        v = gs[k]
        if type(v) is _LazyCol:
            gs[k] = _ckey(v.ins, v.cs)


_COLOR_SET_OPS = frozenset(("g", "rg", "k", "sc", "scn", "G", "RG", "K", "SC", "SCN"))
_CFAM = {"g": "gray", "G": "gray", "rg": "rgb", "RG": "rgb", "k": "cmyk", "K": "cmyk"}


def _ckey(ins, cs_key):
    """Farbe → Vergleichsschlüssel (Fläche und Kontur gleich behandelt)."""
    ops = ins.operands
    if ops and isinstance(ops[-1], pikepdf.Name):
        return ("pattern", str(ops[-1]))
    vals = tuple(round(float(v), 4) for v in ops if not isinstance(v, pikepdf.Name))
    fam = _CFAM.get(str(ins.operator))
    if fam is None:
        fam = cs_key if cs_key is not None else "?"
    return (fam, vals)


def near_color(a, b, tol=COLOR_TOL):
    if a is None or b is None:
        return False
    if a == b:
        return True
    try:
        if a[0] != b[0] or len(a[1]) != len(b[1]) or a[0] == "pattern":
            return False
        return max((abs(x - y) for x, y in zip(a[1], b[1])), default=0.0) <= tol
    except Exception:
        return False


def _quad(m):
    from shapely.geometry import Polygon
    return Polygon([corel._tp(m, 0, 0), corel._tp(m, 1, 0), corel._tp(m, 1, 1), corel._tp(m, 0, 1)]).buffer(0)


_PATH_OPS_SET = frozenset(("m", "l", "c", "v", "y", "re", "h"))
import collections as _collections
_GEO_CACHE = _collections.OrderedDict()   # Geometrie je Pfad (Inhalt + Matrix + Malbefehl) – Neuaufbau nach Bearbeiten
GEO_CACHE_MAX = 60000                     # (seit 1.15.6)


def _geo_put(key, d):
    with _lock:
        _GEO_CACHE[key] = d
        _GEO_CACHE.move_to_end(key)
        while len(_GEO_CACHE) > GEO_CACHE_MAX:
            _GEO_CACHE.popitem(last=False)


def _walk(instrs, res, media):
    from shapely.geometry import box as sbox
    gs = {"ctm": [1, 0, 0, 1, 0, 0], "fill": ("gray", (0.0,)), "stroke": ("gray", (0.0,)), "fcs": None,
          "scs": None, "ca": 1.0, "CA": 1.0, "ca0": 1.0, "CA0": 1.0, "w": 1.0, "J": 0, "j": 0, "M": 10.0, "clip": None,
          "frec": (), "srec": (), "fcsi": None, "scsi": None, "OP": False, "op": None}
    stack, path, cur, start = [], [], None, None
    pend = []                   # Pfadbefehle des aktuellen Pfads (i, Befehl, Operator, Operanden, CTM) – 1.15.6
    pstart = None               # erster Befehl des aktuellen Pfads (für das Löschen)
    subrec = []                 # Teilpfade des aktuellen Pfads: [erster Befehl, Punkte]
    wpos = None                 # Befehl W/W* des aktuellen Pfads
    word = None
    tblock = wtext = None
    pending_clip = None
    objs = []
    egs = res.get("/ExtGState") if isinstance(res, pikepdf.Dictionary) else None
    page_rect = sbox(*media)

    def flush(closed):
        nonlocal cur
        if cur and len(cur) > 1:
            path.append((closed, cur))
            if subrec and subrec[-1][1] is None:
                subrec[-1][1] = cur
                subrec[-1][2] = closed
        cur = None

    def sub_ranges(end):
        out = []
        for k, (a0, pts, closed) in enumerate(subrec):
            b0 = subrec[k + 1][0] - 1 if k + 1 < len(subrec) else end
            if pts is not None and b0 >= a0:
                out.append((a0, b0, pts, closed))
        return out

    def clipped(g):
        if g is None or g.is_empty:
            return None
        if gs["clip"] is not None:
            try:
                g = g.intersection(gs["clip"])
            except Exception:
                pass
        return g if not g.is_empty else None

    def add(kind, geom, color, visible, span=None, core=None, subs=None):
        o = PageObj(len(objs), kind, geom, color, word, visible)
        if gs.get("pvh"):
            o.pvh = True
            o.visible = False
        if word is not None:
            o.tblock, o.wtext = tblock, wtext
        o.span = span
        o.core = core
        o.subs = subs
        objs.append(o)

    def pathop(op, a, i_ins, m):
        """Pfadbefehl verarbeiten (Punkte in Seitenkoordinaten, Kurven aufgelöst)."""
        nonlocal cur, start
        if op == "m":
            flush(False)
            subrec.append([i_ins, None, False])
            start = corel._tp(m, float(a[0]), float(a[1]))
            cur = [start]
        elif op == "l":
            pt = corel._tp(m, float(a[0]), float(a[1]))
            if cur is None:
                cur = [start or pt]
            cur.append(pt)
        elif op in ("c", "v", "y"):
            if cur is None:
                cur = [start or (0.0, 0.0)]
            p0 = cur[-1]
            f = [float(v) for v in a]
            if op == "c":
                c1, c2, e_ = corel._tp(m, f[0], f[1]), corel._tp(m, f[2], f[3]), corel._tp(m, f[4], f[5])
            elif op == "v":
                c1, c2, e_ = p0, corel._tp(m, f[0], f[1]), corel._tp(m, f[2], f[3])
            else:
                c1, c2, e_ = corel._tp(m, f[0], f[1]), corel._tp(m, f[2], f[3]), corel._tp(m, f[2], f[3])
            cur.extend(corel._flatten_cubic(p0, c1, c2, e_, 0.05))
        elif op == "h":
            if cur:
                s0 = cur[0]
                flush(True)
                start = s0
        elif op == "re":
            flush(False)
            x, y, w, h = (float(v) for v in a)
            rp = [corel._tp(m, x, y), corel._tp(m, x + w, y), corel._tp(m, x + w, y + h), corel._tp(m, x, y + h)]
            path.append((True, rp))
            subrec.append([i_ins, rp, True])

    for i_ins, ins in enumerate(instrs):
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            add("image", clipped(_quad(gs["ctm"])), None, gs["ca"] > 0, (i_ins, i_ins, False))
            continue
        op = str(ins.operator)
        a = () if op in _COLOR_SET_OPS else list(ins.operands)      # Farbbefehle brauchen nur ins (lazy)
        m = gs["ctm"]
        try:
            if op == "q":
                stack.append(dict(gs))
            elif op == "Q":
                if stack:
                    gs = stack.pop()
            elif op == "cm":
                gs["ctm"] = corel._mul([float(v) for v in a], gs["ctm"])
            elif op in ("g", "rg", "k"):
                gs["fill"], gs["fcs"] = _LazyCol(ins, None), None
                gs["frec"], gs["fcsi"] = (ins,), None
            elif op == "cs":
                gs["fcs"] = corel._cs_key(a[0], res)
                gs["fill"] = (gs["fcs"], ())
                gs["fcsi"] = ins
                gs["frec"] = (ins,)
            elif op in ("sc", "scn"):
                gs["fill"] = _LazyCol(ins, gs["fcs"])
                gs["frec"] = ((gs["fcsi"],) if gs["fcsi"] is not None else ()) + (ins,)
            elif op in ("G", "RG", "K"):
                gs["stroke"], gs["scs"] = _LazyCol(ins, None), None
                gs["srec"], gs["scsi"] = (ins,), None
            elif op == "CS":
                gs["scs"] = corel._cs_key(a[0], res)
                gs["stroke"] = (gs["scs"], ())
                gs["scsi"] = ins
                gs["srec"] = (ins,)
            elif op in ("SC", "SCN"):
                gs["stroke"] = _LazyCol(ins, gs["scs"])
                gs["srec"] = ((gs["scsi"],) if gs["scsi"] is not None else ()) + (ins,)
            elif op == "w":
                gs["w"] = abs(float(a[0]))
            elif op == "J":
                gs["J"] = int(a[0])
            elif op == "j":
                gs["j"] = int(a[0])
            elif op == "M":
                gs["M"] = float(a[0])
            elif op == "gs":
                e = egs.get(a[0]) if isinstance(egs, pikepdf.Dictionary) and a else None
                if isinstance(e, pikepdf.Dictionary):
                    if "/PVHide" in e:              # 253: in PrimeView ausgeblendet
                        gs["pvh"] = True
                    elif "/ca" in e or "/CA" in e:  # spätere Deckkraft gilt
                        gs["pvh"] = False
                    pvop = "/PVOpac" in e           # 321: Deckkraft aus PrimeView – zählt nicht für Weiß/Lack
                    if "/ca" in e:
                        gs["ca"] = float(e.ca)
                        if not pvop:
                            gs["ca0"] = gs["ca"]
                    if "/CA" in e:
                        gs["CA"] = float(e.CA)
                        if not pvop:
                            gs["CA0"] = gs["CA"]
                    if "/LW" in e:
                        gs["w"] = abs(float(e.LW))
                    if "/LC" in e:
                        gs["J"] = int(e.LC)
                    if "/LJ" in e:
                        gs["j"] = int(e.LJ)
                    if "/ML" in e:
                        gs["M"] = float(e.ML)
                    if "/OP" in e:
                        gs["OP"] = bool(e.OP)
                    if "/op" in e:
                        gs["op"] = bool(e.op)
            elif op in _PATH_OPS_SET:
                if pstart is None:
                    pstart = i_ins
                pend.append((i_ins, ins, op, a, m))     # erst beim Malbefehl auswerten (Zwischenspeicher, 1.15.6)
            elif op in ("W", "W*"):
                pending_clip = op == "W*"
                wpos = i_ins
            elif op in ("f", "F", "f*", "S", "s", "B", "B*", "b", "b*", "n"):
                _resolve_cols(gs)
                fill = op in ("f", "F", "f*", "B", "B*", "b", "b*")
                stroke = op in ("S", "s", "B", "B*", "b", "b*")
                gd, gkey = None, None
                if pend:                                # Geometrie-Zwischenspeicher nach Inhalt (1.15.6)
                    try:
                        sw = (round(gs["w"], 6), gs["J"], gs["j"], round(gs["M"], 4)) if stroke else ()
                        gkey = (op, pending_clip, tuple(round(float(v), 6) for v in pend[0][4]), sw,
                                pikepdf.unparse_content_stream([e[1] for e in pend]))
                        gd = _GEO_CACHE.get(gkey)
                    except Exception:
                        gd, gkey = None, None
                if gd is not None and all(e[4] is pend[0][4] or e[4] == pend[0][4] for e in pend):
                    path[:] = list(gd["path"])
                    subrec[:] = [[pstart + r[0], r[1], r[2]] for r in gd["subrec"]]
                    cur = None
                else:
                    gd = None
                    for e in pend:
                        pathop(e[2], e[3], e[0], e[4])
                    flush(op in ("s", "b", "b*"))
                newd = {} if gd is None and gkey is not None else None
                if newd is not None:
                    newd["path"] = list(path)
                    newd["subrec"] = [[r[0] - pstart, r[1], r[2]] for r in subrec] if pstart is not None else []
                if path and op != "n":
                    parts = []
                    if fill:
                        if gd is not None and "f" in gd:
                            g = gd["f"]
                        else:
                            g = corel._obj_geometry({"kind": "fill", "subs": [p for _c, p in path],
                                                     "eo": op.endswith("*")})
                            if newd is not None:
                                newd["f"] = g
                        if g is not None:
                            parts.append(g)
                    fpart = parts[0] if (fill and parts) else None
                    spart = None
                    if stroke:
                        if gd is not None and "s" in gd:
                            g = gd["s"]
                        else:
                            sc = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0
                            g = corel._stroke_area({"w": max(gs["w"] * sc, HAIR_PT), "geo": path,
                                                    "J": gs["J"], "j": gs["j"], "M": gs["M"]})
                            if newd is not None:
                                newd["s"] = g
                        if g is not None:
                            parts.append(g)
                            spart = g
                    geom = None
                    if parts:
                        from shapely.ops import unary_union
                        geom = clipped(unary_union(parts) if len(parts) > 1 else parts[0])
                    kind = "both" if fill and stroke else ("fill" if fill else "stroke")
                    color = gs["fill"] if fill else gs["stroke"]
                    visible = (gs["ca"] > 0) if fill else (gs["CA"] > 0)
                    core = None
                    sc_key = gs["stroke"][0] if stroke and gs["stroke"] else None
                    if geom is not None and stroke and corel.is_cut_space(sc_key):
                        # Schneidekontur: Lage = Linienmitte, die halbe Linienbreite zählt nicht zum Objekt
                        pts = [pt for _c, pp in path for pt in pp]
                        if pts:
                            xs = [pt[0] for pt in pts]
                            ys = [pt[1] for pt in pts]
                            cb = [min(xs), min(ys), max(xs), max(ys)]
                            if fill and parts and parts[0] is not None and kind == "both":
                                fb = parts[0].bounds
                                cb = [min(cb[0], fb[0]), min(cb[1], fb[1]), max(cb[2], fb[2]), max(cb[3], fb[3])]
                            gb = geom.bounds          # Beschneidung berücksichtigen
                            cb = [max(cb[0], gb[0]), max(cb[1], gb[1]), min(cb[2], gb[2]), min(cb[3], gb[3])]
                            if cb[0] <= cb[2] and cb[1] <= cb[3]:
                                core = tuple(cb)
                    add(kind, geom, color, visible,
                        (pstart if pstart is not None else i_ins, i_ins, pending_clip is not None), core,
                        sub_ranges((wpos if wpos is not None else i_ins) - 1))
                    objs[-1].fills = fill
                    objs[-1].fcol = gs["fill"] if fill else None
                    objs[-1].scol = gs["stroke"] if stroke else None
                    objs[-1].ctm = list(m)
                    objs[-1].eo = op.endswith("*")
                    if fill and stroke:
                        try:
                            objs[-1].fgeom = clipped(fpart) if fpart is not None else None
                            objs[-1].sgeom = clipped(spart) if spart is not None else None
                        except Exception:
                            pass
                    objs[-1].frec = gs["frec"] if fill else None
                    objs[-1].srec = gs["srec"] if stroke else None
                    objs[-1].fop = bool(gs["op"] if gs["op"] is not None else gs["OP"]) if fill else False
                    objs[-1].sop = bool(gs["OP"]) if stroke else False
                    objs[-1].fa, objs[-1].sa = float(gs["ca"]), float(gs["CA"])
                    objs[-1].fa0, objs[-1].sa0 = float(gs["ca0"]), float(gs["CA0"])
                    if stroke:
                        objs[-1].lw = gs["w"] * (math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0)
                    if stroke:
                        objs[-1].hw = max(gs["w"] * (math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0), HAIR_PT) / 2
                if pending_clip is not None and path:
                    if gd is not None and "c" in gd:
                        cg = gd["c"]
                    else:
                        cg = corel._obj_geometry({"kind": "fill", "subs": [p for _c, p in path], "eo": pending_clip})
                        if newd is not None:
                            newd["c"] = cg
                    if cg is not None:
                        gs["clip"] = cg if gs["clip"] is None else gs["clip"].intersection(cg)
                if newd is not None:
                    _geo_put(gkey, newd)
                path, cur, pending_clip = [], None, None
                pstart = None
                subrec, wpos = [], None
                pend = []
            elif op == "BMC" and a and corel._text_tag(a[0]) is not None:
                word, tblock, wtext = corel._text_info(a[0])
            elif op == "EMC" and word is not None:
                word = None
            elif op in ("Tj", "TJ", "'", '"'):
                _resolve_cols(gs)
                add("text", None, gs["fill"], gs["ca"] > 0, (i_ins, i_ins, False))
            elif op == "sh":
                add("shade", clipped(page_rect), ("shade", (len(objs),)), gs["ca"] > 0, (i_ins, i_ins, False))
                objs[-1].fa, objs[-1].fa0 = float(gs["ca"]), float(gs["ca0"])
                objs[-1].ctm = list(m)
                objs[-1].xname = str(a[0]) if a else None      # Verlauf: Name in /Shading (Überfüllung, 1.8.42)
            elif op == "Do":
                xo = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
                x = xo.get(a[0]) if isinstance(xo, pikepdf.Dictionary) and a else None
                if x is not None and str(x.get("/Subtype", "")) == "/Image":
                    add("image", clipped(_quad(m)), None, gs["ca"] > 0, (i_ins, i_ins, False))
                    objs[-1].fa, objs[-1].fa0 = float(gs["ca"]), float(gs["ca0"])
                    objs[-1].ctm = list(m)
                    objs[-1].xname = str(a[0])
                    try:
                        objs[-1].px = (int(x.get("/Width", 0)), int(x.get("/Height", 0)))
                    except Exception:
                        pass
                    objs[-1].imginfo = image_info(x)
                else:
                    add("text", None, None, False, (i_ins, i_ins, False))   # nicht aufgelöste Form: nicht wählbar
        except Exception:
            if op in ("f", "F", "f*", "S", "s", "B", "B*", "b", "b*", "n"):
                path, cur, pending_clip, pstart = [], None, None, None
                subrec, wpos = [], None
                pend = []
            continue
    return objs


_EMPTY = {}


def empty_page(path, index):
    """Seite ohne Objekte (nur Boxen/Drehung) – Viewer-Modus (255): keine Aufbereitung, Mapper wie page_objects."""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime, st.st_size, index)
    except OSError:
        key = (path, index)
    po = _EMPTY.get(key)
    if po is None:
        with pikepdf.open(path) as pdf:
            pg = pdf.pages[index]
            info = {"/MediaBox": [float(x) for x in pg.mediabox], "/CropBox": [float(x) for x in pg.cropbox]}
            if "/TrimBox" in pg.obj:
                info["/TrimBox"] = [float(x) for x in pg.obj.TrimBox]
            try:
                info["/Rotate"] = int(pg.obj.get("/Rotate", 0))
            except Exception:
                info["/Rotate"] = 0
        po = PageObjects([], info, "Viewer-Modus")
        if len(_EMPTY) > 200:
            _EMPTY.clear()
        _EMPTY[key] = po
    return po


def _info(page_obj):
    info = {}
    for k in ("/MediaBox", "/CropBox", "/TrimBox"):
        v = page_obj.get(k)
        if v is not None:
            try:
                info[k] = [float(x) for x in v]
            except Exception:
                pass
    try:
        info["/Rotate"] = int(page_obj.get("/Rotate", 0))
    except Exception:
        info["/Rotate"] = 0
    return info


_ICC_DESC = {}


def _icc_desc(stream):
    """Beschreibung eines ICC-Profils (ICCBased) – je Objekt gemerkt."""
    try:
        k = stream.objgen
    except Exception:
        k = None
    if k in _ICC_DESC and k != (0, 0):
        return _ICC_DESC[k]
    d = ""
    try:
        import io
        from PIL import ImageCms
        d = (ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(bytes(stream.read_bytes())))) or "").strip()
    except Exception:
        d = ""
    if k and k != (0, 0):
        if len(_ICC_DESC) > 200:
            _ICC_DESC.clear()
        _ICC_DESC[k] = d
    return d


def image_info(x):
    """Kurzbeschreibung eines Bild-XObjects: dict(text, alpha, ok, reason, w, h)."""
    try:
        from .upscale import Info
        inf = Info(x)
        fam = {"gray": "Grau", "rgb": "RGB", "cmyk": "CMYK", "lab": "Lab", "devn": "DeviceN",
               "indexed": "indiziert"}.get(inf.family, "?")
        cs = x.get("/ColorSpace")
        if isinstance(cs, pikepdf.Array) and len(cs):
            k = str(cs[0])
            if k == "/ICCBased":
                d = _icc_desc(cs[1])
                if d:
                    fam += f" ({d})"
            elif k == "/Separation" and len(cs) > 1:
                fam = f"Spotfarbe {str(cs[1]).lstrip('/')}"
        if bool(x.get("/ImageMask", False)):
            fam = "Bildmaske"
        filt = {"/DCTDecode": "JPEG", "/JPXDecode": "JPEG 2000", "/CCITTFaxDecode": "CCITT",
                "/JBIG2Decode": "JBIG2"}.get(inf.filters[-1] if inf.filters else "", "")
        text = f"{inf.w} × {inf.h} px, {fam}, {inf.bpc} Bit" + (f", {filt}" if filt else "") \
            + (", freigestellt" if inf.smask else "")
        return {"text": text, "alpha": bool(inf.smask), "ok": inf.ok, "reason": inf.reason, "w": inf.w, "h": inf.h}
    except Exception:
        return None


_prep = {}                  # (Datei, mtime, Größe, Seite) -> (bytes der aufbereiteten Einzelseite, Hinweis) – 1.15.0
_prep_order = []
PREP_MAX = 8


def _file_key(path, index):
    try:
        st = os.stat(path)
        return (os.path.abspath(path), st.st_mtime_ns, st.st_size, index)
    except OSError:
        return None


class _NoSource:
    def close(self):
        pass


def _prep_store(key, data, note):
    if key is None:
        return
    with _lock:
        if key not in _prep:
            _prep_order.append(key)
        _prep[key] = (data, note)
        while len(_prep_order) > PREP_MAX:
            _prep.pop(_prep_order.pop(0), None)


def prepared_page(path, index):
    """(Quelle, Einzelseiten-PDF, Hinweis): Seite aufbereitet wie für die Objektauswahl – Formen eingesetzt,
    Text in Buchstabenkurven mit Wortnummer. Die Objektnummern beziehen sich auf diesen Inhalt.
    Seit 1.15.0 zwischengespeichert (Formen einsetzen und Text in Kurven kosten bei großen Seiten Zehntelsekunden);
    der Aufrufer bekommt jedes Mal eine eigene, frei veränderbare Kopie."""
    import io
    key = _file_key(path, index)
    with _lock:
        hit = _prep.get(key) if key is not None else None
    if hit is not None:
        try:
            return _NoSource(), pikepdf.open(io.BytesIO(hit[0])), hit[1]
        except Exception:
            pass
    src, one = outline._single_page(path, index)
    note = ""
    try:
        corel.inline_forms(one)
    except Exception:
        pass
    try:
        _g, kept, _f = corel.text_to_curves(one, mark=True)
        if kept:
            note = f"{kept} Textblock/-blöcke ohne nutzbare Schrift – nicht wählbar"
    except Exception:
        pass
    if key is not None:
        try:
            buf = io.BytesIO()
            one.save(buf)
            _prep_store(key, buf.getvalue(), note)
        except Exception:
            pass
    return src, one, note


def prime(path, index, objs, info, note, n_instr):
    """Ergebnis einer Bearbeitung vorab eintragen (1.15.0): die neue Datei enthält schon die aufbereitete Seite, ihre
    Objekte sind beim Bearbeiten ermittelt worden – Objektauswahl und nächste Bearbeitung sparen das Neuberechnen."""
    key = _file_key(path, index)
    if key is None:
        return
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return
    _prep_store(key, data, note)
    po = PageObjects(objs, info, note, n_instr)
    ckey = (key[0], os.stat(path).st_mtime, key[2], index)
    with _lock:
        if ckey not in _cache:
            _order.append(ckey)
        _cache[ckey] = po
        while len(_order) > MAX_CACHE:
            _cache.pop(_order.pop(0), None)


def raw_cached(path, index):
    """Zwischengespeicherte Objekte (ohne Farbregeln) oder None."""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime, st.st_size, index)
    except OSError:
        return None
    with _lock:
        return _cache.get(key)


def compute(path, index):
    """Objekte einer Seite der Datei (ohne Cache)."""
    src, one, note = prepared_page(path, index)
    try:
        page = one.pages[0]
        info = _info(page.obj)
        media = outline.display_box(info, "media")
        res = corel._page_resources(page.obj)
        instrs = list(pikepdf.parse_content_stream(page))
        objs = _walk(instrs, res, media)
        return PageObjects(objs, info, note, len(instrs))
    finally:
        try:
            src.close()
        except Exception:
            pass


def delete_from_page(one, idxs):
    """Objekte (Nummern wie in `page_objects`) aus der aufbereiteten Einzelseite `one` ECHT entfernen:
    Pfadaufbau + Malbefehl, Bild (Do/Inline-Bild), Verlauf (sh), Text. Diente der Pfad zugleich als Beschneidung,
    bleibt er (Malbefehl → n). Teile (Objekt, Teil) einer aufgehobenen Kombination: nur die Teilpfade dieses Teils
    werden aus dem Pfad gelöscht, der Rest bleibt ein Objekt. Rückgabe: Anzahl entfernter Objekte bzw. Teile."""
    idxs = set(idxs)
    if not idxs:
        return 0
    whole = {i for i in idxs if not isinstance(i, tuple)}
    part_of = {}
    for it in idxs:
        if isinstance(it, tuple):
            part_of.setdefault(it[0], set()).update(item_parts(it))
    page = one.pages[0]
    info = _info(page.obj)
    media = outline.display_box(info, "media")
    res = corel._page_resources(page.obj)
    instrs = list(pikepdf.parse_content_stream(page))
    objs = _walk(instrs, res, media)
    drop, to_n, n = set(), set(), 0
    for o in objs:
        if o.span is None:
            continue
        if o.idx in whole:
            a, b, clip = o.span
            n += 1
            if clip:
                to_n.add(b)
            else:
                drop.update(range(a, b + 1))
        elif o.idx in part_of:
            ks = part_of[o.idx]
            subs = part_subs(o, ks)
            n += len(ks)
            for a0, b0, _pts, _cl in subs:
                drop.update(range(a0, b0 + 1))
    out = []
    for i, ins in enumerate(instrs):
        if i in drop:
            continue
        if i in to_n:
            ins = pikepdf.ContentStreamInstruction([], pikepdf.Operator("n"))
        out.append(ins)
    page.obj.Contents = one.make_stream(pikepdf.unparse_content_stream(out))
    try:
        one.remove_unreferenced_resources()
    except Exception:
        pass
    return n


PROCESS_NAMES = {"cyan", "magenta", "yellow", "black"}


def _spot_names(fam):
    """Farbnamen einer Separation bzw. DeviceN (ohne Schrägstrich)."""
    if fam[0] == "Sep":
        return [str(fam[1]).lstrip("/")]
    return [str(n).lstrip("/") for n in fam[1]]


def _tint(col):
    """Tonwert einer vorhandenen ECHTEN Spotfarbe (Separation bzw. DeviceN mit einer Farbe), sonst 1 (Vollton).
    Prozesskanäle als Separation (Cyan, Magenta, Yellow, Black – z. B. InDesign für reine K-Flächen) zählen als
    Prozessfarbe: 100 %."""
    try:
        fam, vals = col
        if isinstance(fam, tuple) and fam and fam[0] in ("Sep", "DevN") and len(vals) == 1:
            names = _spot_names(fam)
            if len(names) != 1 or names[0].lower() in PROCESS_NAMES:
                return 1.0
            return max(0.0, min(1.0, float(vals[0])))
    except Exception:
        pass
    return 1.0


def zero_tint(col):
    """Farbe ist eine Separation/einfarbige DeviceN mit Tonwert 0 % (malt nichts)."""
    try:
        fam, vals = col
        return (isinstance(fam, tuple) and fam and fam[0] in ("Sep", "DevN") and len(vals) == 1
                and len(_spot_names(fam)) == 1 and float(vals[0]) <= 1e-6)
    except Exception:
        return False


def recolor_page(one, idxs, name, lab, target="both", device=None):
    """Objekte (Nummern wie in `page_objects`) der aufbereiteten Einzelseite `one` in die Spotfarbe `name`
    (Separation, Alternativfarbe Lab `lab`) setzen: vor dem Pfad `q /PVsp cs t scn` bzw. `CS … SCN`, nach dem
    Malbefehl `Q`. target gilt nur für Objekte mit Fläche UND Kontur: "fill" | "stroke" | "both" („auto“ = beides);
    reine Flächen bzw. Konturen bekommen die Spotfarbe immer auf dem, was sie haben. Tonwert echter Spotfarben bleibt
    (50 % → 50 %), Prozessfarben und Prozesskanäle (Separation Cyan/Magenta/Yellow/Black) werden 100 %.
    Teile (Objekt, Teil) einer aufgehobenen Kombination: nur deren Teilpfade werden umgefärbt – sie werden aus dem Pfad
    genommen und direkt dahinter als eigenes Objekt gemalt.
    device (seit 1.13.1, „Farbe zuordnen“): ("cmyk" | "rgb" | "gray", Werte 0–1) statt Spotfarbe – geschrieben als
    k/rg/g bzw. K/RG/G, ohne Tonwert.
    Rückgabe: (umgefärbte Objekte/Teile, übersprungen {Grund: Anzahl}, Objekte mit neuem Teil-Objekt dahinter)."""
    from . import recolor
    whole = {i for i in idxs if not isinstance(i, tuple)}
    partial = {}
    for it in idxs:
        if isinstance(it, tuple) and it[0] not in whole:
            partial.setdefault(it[0], set()).update(item_parts(it))
    page = one.pages[0]
    info = _info(page.obj)
    media = outline.display_box(info, "media")
    res = corel._page_resources(page.obj)
    instrs = list(pikepdf.parse_content_stream(page))
    objs = _walk(instrs, res, media)
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    before, after = {}, {}
    done, skipped = 0, {}
    drop, inserted = set(), []          # Befehle der abgetrennten Teilpfade, Objekte mit eingefügtem Teil-Objekt
    paint_new = {}                      # 309: Malbefehl S → B (Kontur bekommt eine Fläche)

    def skip(why):
        skipped[why] = skipped.get(why, 0) + 1
    tag = None
    for o in objs:
        if o.idx not in whole and o.idx not in partial:
            continue
        if o.idx in partial and len(partial[o.idx]) >= len(parts(o)):
            whole.add(o.idx)                    # alle Teile gewählt = ganzes Objekt
            del partial[o.idx]
        if o.kind not in ("fill", "stroke", "both") or o.span is None:
            skip("Bild/Verlauf/Text ohne Kurven")
            continue
        a, b, clip = o.span
        if clip:
            skip("Pfad ist zugleich Beschneidung")
            continue
        both = o.kind == "both"
        add_fill = None
        if target == "fill_only":       # 309 (1.16.13): „Farbe zuordnen“ färbt nur Flächen
            do_s = False
            do_f = o.fcol is not None and o.kind in ("fill", "both")
            if o.kind == "stroke":
                closed = bool(o.subs) and all(sb[3] for sb in o.subs)
                pop = str(instrs[b].operator)
                if is_cut_obj(o):
                    skip("Schneidekontur-Linie")
                    continue
                if o.idx in partial:
                    skip("Teil einer Kontur – Farbe der Linie über „Umriss“")
                    continue
                if not closed or pop not in ("S", "s"):
                    skip("offene Kontur – Farbe der Linie über „Umriss“")
                    continue
                add_fill = "B" if pop == "S" else "b"   # Fläche bis zur Linienmitte, Kontur bleibt obenauf
                do_f = True
        else:
            do_f = o.fcol is not None and (not both or target in ("fill", "both", "auto"))
            do_s = o.scol is not None and (not both or target in ("stroke", "both", "auto"))
        if not (do_f or do_s):
            skip("keine Fläche" if target == "fill" else "keine Kontur")
            continue
        if tag is None and device is None:
            if not isinstance(page.obj.get("/Resources"), pikepdf.Dictionary):
                page.obj["/Resources"] = pikepdf.Dictionary({k: v for k, v in (res or {}).items()}) \
                    if isinstance(res, pikepdf.Dictionary) else pikepdf.Dictionary()
            r = page.obj.Resources
            if not isinstance(r.get("/ColorSpace"), pikepdf.Dictionary):
                r["/ColorSpace"] = pikepdf.Dictionary()
            n = 1
            while f"/PVsp{n}" in r.ColorSpace:
                n += 1
            tag = pikepdf.Name(f"/PVsp{n}")
            r.ColorSpace[tag] = recolor._spot_space(one, name, (None, ()), {}, lab)
        ops = [CSI([], OP("q"))]
        if device is not None:
            dop = {"cmyk": "k", "rgb": "rg", "gray": "g"}[device[0]]
            dv = [round(float(v), 4) for v in device[1]]
            if do_f:
                ops.append(CSI(dv, OP(dop)))
            if do_s:
                ops.append(CSI(dv, OP(dop.upper())))
        else:
            if do_f:
                ops += [CSI([tag], OP("cs")), CSI([round(_tint(o.fcol), 4) if o.fcol is not None else 1.0],
                                                  OP("scn"))]
            if do_s:
                ops += [CSI([tag], OP("CS")), CSI([round(_tint(o.scol), 4)], OP("SCN"))]
        if o.idx in partial:
            # nur gewählte Teile: deren Teilpfade aus dem Pfad nehmen und direkt danach als eigenes Objekt in der
            # Spotfarbe malen (gleicher Grafikzustand, gleicher Malbefehl) – der Rest behält seine Farbe
            subs = part_subs(o, sorted(partial[o.idx]))
            if not subs:
                skip("Teil nicht gefunden")
                continue
            copy = []
            for a0, b0, _pts, _cl in subs:
                drop.update(range(a0, b0 + 1))
                copy += instrs[a0:b0 + 1]
            after[b] = after.get(b, []) + ops + copy + [instrs[b], CSI([], OP("Q"))]
            inserted.append(o.idx)
            done += len(partial[o.idx])
            continue
        before[a] = before.get(a, []) + ops
        after[b] = after.get(b, []) + [CSI([], OP("Q"))]
        if add_fill:
            paint_new[b] = add_fill
        done += 1
    if not done:
        return 0, skipped, []
    out = []
    for i, ins in enumerate(instrs):
        out += before.get(i, [])
        if i not in drop:
            out.append(CSI([], OP(paint_new[i])) if i in paint_new else ins)
        out += after.get(i, [])
    page.obj.Contents = one.make_stream(pikepdf.unparse_content_stream(out))
    return done, skipped, sorted(inserted)


def cut_region(o):
    """Fläche innerhalb einer Schneidekontur-Linie (Linienmitte, geschlossene Teilpfade, gerade-ungerade) oder None."""
    subs = [pts for (_a, _b, pts, closed) in (o.subs or ()) if closed and pts and len(pts) >= 3]
    if not subs:
        return None
    try:
        g = corel._obj_geometry({"kind": "fill", "subs": subs, "eo": True})
    except Exception:
        return None
    return g if g is not None and not g.is_empty else None


def is_cut_obj(o):
    """Schneidekontur-Linie in der Datei (Kontur in einer Schneide-Spotfarbe wie CutContour/CutPath)?"""
    return o.scol is not None and o.kind in ("stroke", "both") and corel.is_cut_space(o.scol[0])


def offset_cut_page(one, items):
    """Schneidekontur-Linien der aufbereiteten Einzelseite versetzen: items = {Objektnummer: (Abstand mm, Ecken rund)}
    (Abstand > 0 nach außen, < 0 nach innen). Die Linie wird durch die versetzte Linie ersetzt (gleiche Spotfarbe, Breite, Grafikzustand); bei
    Fläche + Kontur in einem Objekt bleibt die Fläche, die versetzte Kontur kommt direkt dahinter als eigenes Objekt.
    Rückgabe: (versetzt, übersprungen {Grund: Anzahl}, Objekte mit eingefügtem Objekt dahinter)."""
    from shapely import affinity
    page = one.pages[0]
    info = _info(page.obj)
    media = outline.display_box(info, "media")
    res = corel._page_resources(page.obj)
    instrs = list(pikepdf.parse_content_stream(page))
    objs = _walk(instrs, res, media)
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    repl, after, done, skipped, inserted = {}, {}, 0, {}, []

    def skip(why):
        skipped[why] = skipped.get(why, 0) + 1
    for o in objs:
        if o.idx not in items:
            continue
        if not is_cut_obj(o) or o.span is None:
            skip("keine Schneidekontur-Linie")
            continue
        a, b, clip = o.span
        if clip:
            skip("Pfad ist zugleich Beschneidung")
            continue
        g = cut_region(o)
        if g is None:
            skip("offene Kontur")
            continue
        v = items[o.idx]
        off, rnd = (float(v[0]), bool(v[1])) if isinstance(v, tuple) else (float(v), True)
        off *= MM
        try:
            if not off:
                g2 = g
            elif rnd:
                g2 = g.buffer(off, join_style="round", quad_segs=16)
            else:
                g2 = g.buffer(off, join_style="mitre", mitre_limit=4.0)
        except Exception:
            g2 = None
        if g2 is None or g2.is_empty:
            skip("Kontur verschwindet beim Versetzen")
            continue
        inv = _inv(o.ctm or [1, 0, 0, 1, 0, 0])
        if inv is None:
            skip("Transformation nicht umkehrbar")
            continue
        gu = affinity.affine_transform(g2, [inv[0], inv[2], inv[1], inv[3], inv[4], inv[5]])
        ops, n = geom_ops(gu, fill=False)
        if not n:
            skip("Kontur verschwindet beim Versetzen")
            continue
        path = ops[:-1]                         # ohne „S“
        op = str(instrs[b].operator)
        if o.kind == "stroke":
            repl[(a, b)] = path
        else:
            fill_op = {"B": "f", "B*": "f*", "b": "f", "b*": "f*"}.get(op, "f")
            repl[(b, b)] = [CSI([], OP(fill_op))]
            after[b] = [CSI([], OP("q"))] + path + [CSI([], OP("S")), CSI([], OP("Q"))]
            inserted.append(o.idx)
        done += 1
    if not done:
        return 0, skipped, []
    out = []
    starts = {a: (a, b) for (a, b) in repl}
    i = 0
    while i < len(instrs):
        if i in starts:
            a, b = starts[i]
            out += repl[(a, b)]
            if a != b:
                out.append(instrs[b])           # Malbefehl bleibt (Konturart, Schließen)
            out += after.get(b, [])
            i = b + 1
            continue
        out.append(instrs[i])
        out += after.get(i, [])
        i += 1
    page.obj.Contents = one.make_stream(pikepdf.unparse_content_stream(out))
    return done, skipped, sorted(inserted)


def _inv(m):
    a, b, c, d, e, f = m
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    return [d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det]


def _moved_path(instrs, a0, b0, mat):
    """Pfadbefehle instrs[a0..b0] mit der Matrix mat umgerechnet (Bézierkurven bleiben exakt; re → m/l/h)."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator

    def tp(x, y):
        x, y = float(x), float(y)
        return [round(x * mat[0] + y * mat[2] + mat[4], 4), round(x * mat[1] + y * mat[3] + mat[5], 4)]
    out = []
    for ins in instrs[a0:b0 + 1]:
        if not isinstance(ins, CSI):
            continue
        op = str(ins.operator)
        v = list(ins.operands)
        if op in ("m", "l", "c", "v", "y"):
            nv = []
            for k in range(0, len(v) - 1, 2):
                nv += tp(v[k], v[k + 1])
            out.append(CSI(nv, ins.operator))
        elif op == "re":
            x, y, w, h = (float(t) for t in v)
            out += [CSI(tp(x, y), OP("m")), CSI(tp(x + w, y), OP("l")), CSI(tp(x + w, y + h), OP("l")),
                    CSI(tp(x, y + h), OP("l")), CSI([], OP("h"))]
        elif op == "h":
            out.append(ins)
    return out


def combine_page(one, items, target=None):
    """Markierte Objekte bzw. Teile der aufbereiteten Einzelseite `one` zu EINEM Pfad kombinieren (wie „Kombinieren“ in
    CorelDRAW): Ziel ist `target` (das zuletzt angeklickte Objekt, seit 1.15.0) bzw. ohne Angabe das oberste beteiligte
    Objekt – es behält Farbe, Grafikzustand und Malbefehl; die Teilpfade der
    anderen werden in sein Koordinatensystem umgerechnet und vor seinem Malbefehl angefügt, die Quellen entfernt.
    Rückgabe: (Zielobjekt, ganz entfernte Objekte, teilweise geänderte Objekte) oder Fehlertext."""
    whole = {i for i in items if not isinstance(i, tuple)}
    partial = {}
    for it in items:
        if isinstance(it, tuple) and it[0] not in whole:
            partial.setdefault(it[0], set()).update(item_parts(it))
    page = one.pages[0]
    info = _info(page.obj)
    media = outline.display_box(info, "media")
    res = corel._page_resources(page.obj)
    instrs = list(pikepdf.parse_content_stream(page))
    objs = _walk(instrs, res, media)
    ids = sorted(whole | set(partial))
    for i in ids:
        o = objs[i] if 0 <= i < len(objs) else None
        if o is None or o.kind not in ("fill", "stroke", "both") or o.span is None or not o.subs:
            return "nur Flächen und Konturen lassen sich kombinieren (keine Bilder, Verläufe, Text ohne Kurven)"
        if o.span[2]:
            return "ein Pfad dient zugleich als Beschneidung – nicht kombinierbar"
        if i in partial and len(partial[i]) >= len(parts(o)):
            whole.add(i)
            del partial[i]
    if len(ids) < 2:
        return "mindestens zwei Objekte nötig"
    ti = target if target in ids else ids[-1]
    tgt = objs[ti]
    inv = _inv(tgt.ctm)
    if inv is None:
        return "Zielobjekt nicht umrechenbar"
    drop, add = set(), []
    for i in ids:
        if i == ti:
            continue
        o = objs[i]
        mat = corel._mul(o.ctm, inv)
        if i in whole:
            subs = o.subs
            a, b, _c = o.span
            drop.update(range(a, b + 1))
        else:
            subs = part_subs(o, sorted(partial[i]))
            for a0, b0, _p, _c in subs:
                drop.update(range(a0, b0 + 1))
        for a0, b0, _p, _c in subs:
            add += _moved_path(instrs, a0, b0, mat)
    b_t = tgt.span[1]
    out = []
    for k, ins in enumerate(instrs):
        if k == b_t:
            out += add
        if k not in drop:
            out.append(ins)
    page.obj.Contents = one.make_stream(pikepdf.unparse_content_stream(out))
    return tgt.idx, sorted(i for i in ids if i != ti and i in whole), sorted(set(partial) - {tgt.idx}) + [tgt.idx]


_view_rules = {}            # Pfad -> (Farbschlüssel mit ausgeblendeter Fläche, … mit ausgeblendeter/umgewandelter Kontur)
_vcache = {}
_vorder = []


def set_view_rules(path, fill_off=(), stroke_off=()):
    """Farbregeln des Dokuments für die Objektauswahl (Punkt 91): Objekte, deren Fläche bzw. Kontur per Farbregel nicht
    gedruckt oder in eine Schneidekontur umgewandelt wird, zählen nur mit dem sichtbaren Teil (Schlüssel aus `recolor`)."""
    v = (frozenset(fill_off or ()), frozenset(stroke_off or ()))
    with _lock:
        if v[0] or v[1]:
            _view_rules[os.path.abspath(path)] = v
        else:
            _view_rules.pop(os.path.abspath(path), None)


_hide_rules = {}            # Pfad -> (Farbschlüssel mit Fläche „nicht drucken“, … mit Kontur „nicht drucken“) – 218


def set_hide_rules(path, fill_off=(), stroke_off=()):
    """Farben „nicht drucken“ einer Quelle (für die gestrichelte Anzeige in den Umrissen, Punkt 218)."""
    v = (frozenset(fill_off or ()), frozenset(stroke_off or ()))
    with _lock:
        if v[0] or v[1]:
            _hide_rules[os.path.abspath(path)] = v
        else:
            _hide_rules.pop(os.path.abspath(path), None)


def hidden_lines(path, index):
    """Linienzüge [(geschlossen, [(x, y)…])] (PDF-Koordinaten) der Objekte bzw. Objektteile, deren Farbe per Farbregel
    nicht gedruckt wird – sie fehlen in der Anzeigekopie und damit in den Umrissen (Punkt 218)."""
    rv = _hide_rules.get(os.path.abspath(path)) if _hide_rules else None
    if not rv:
        return []
    from .recolor import scol_matches
    f_off, s_off = rv

    def off(col, keys):
        return col is not None and keys and any(scol_matches(col, k) for k in keys)
    out = []
    try:
        po = _page_objects(path, index, raw=True)
    except Exception:
        return []
    for o in po.objs:
        if o.kind not in ("fill", "stroke", "both") or not o.visible:
            continue
        hid = (o.kind in ("fill", "both") and off(o.fcol, f_off)) or \
              (o.kind in ("stroke", "both") and off(o.scol, s_off))
        if not hid:
            continue
        lines = []
        for sub in o.subs or ():
            try:
                pts, closed = sub[2], bool(sub[3])
            except Exception:
                continue
            if pts and len(pts) > 1:
                lines.append((closed or o.kind != "stroke", [(float(x), float(y)) for x, y in pts]))
        if not lines and o.geom is not None:
            g = o.fgeom if o.fgeom is not None else o.geom
            for poly in getattr(g, "geoms", [g]):
                ext = getattr(poly, "exterior", None)
                if ext is not None:
                    lines.append((True, list(ext.coords)))
                    lines += [(True, list(r.coords)) for r in poly.interiors]
        out += lines
    return out


def _copy_obj(o, **kw):
    c = PageObj(o.idx, o.kind, o.geom, o.color, o.word, o.visible)
    for s in PageObj.__slots__:
        setattr(c, s, getattr(o, s))
    c.parts_ = c.part_sub = None
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def _rule_view(po, fill_off, stroke_off):
    """PageObjects mit den Farbregeln: Fläche+Kontur mit ausgeblendeter Kontur → nur Fläche (ohne Linienbreite) usw."""
    from .recolor import scol_matches

    def off(col, keys):
        return col is not None and keys and any(scol_matches(col, k) for k in keys)
    objs, n = [], 0
    for o in po.objs:
        if o.kind in ("fill", "stroke", "both") and o.visible:
            f_off = off(o.fcol, fill_off)
            s_off = off(o.scol, stroke_off)
            if o.kind == "both" and (f_off or s_off):
                if f_off and s_off:
                    o = _copy_obj(o, visible=False)
                elif s_off and o.fgeom is not None:
                    o = _copy_obj(o, kind="fill", geom=o.fgeom, hw=0.0, scol=None, srec=None, core=None)
                elif f_off and o.sgeom is not None:
                    o = _copy_obj(o, kind="stroke", geom=o.sgeom, fills=False, fcol=None, frec=None,
                                  color=o.scol if o.scol is not None else o.color)
                n += 1
            elif (o.kind == "fill" and f_off) or (o.kind == "stroke" and s_off):
                o = _copy_obj(o, visible=False)
                n += 1
        objs.append(o)
    if not n:
        return po
    return PageObjects(objs, po.info, po.note)


_box_override = {}      # (Datei, Seite) -> {"/MediaBox": …, "/CropBox": …, "/TrimBox": …} der Anzeige-Kopie (1.9.12)


def set_box_override(path, per_page):
    """Boxen der Anzeige-Kopie, wo sie um die Überfüllung erweitert wurde (Punkt 134) – die Objekte bleiben die der
    Datei, nur die Zuordnung zur Anzeige (Mapper) nimmt die erweiterten Boxen."""
    ap = os.path.abspath(path)
    with _lock:
        for k in [k for k in _box_override if k[0] == ap]:
            del _box_override[k]
        for i, d in (per_page or {}).items():
            if d:
                _box_override[(ap, int(i))] = dict(d)


def _with_override(po, path, index):
    ov = _box_override.get((os.path.abspath(path), index)) if _box_override else None
    if not ov:
        return po
    info = dict(po.info)
    info.update(ov)
    return PageObjects(po.objs, info, po.note)


def is_cached(path, index):
    """326: Sind die Objekte der Seite schon analysiert (ohne sie zu berechnen)?"""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime, st.st_size, index)
    except OSError:
        return False
    with _lock:
        return key in _cache


def page_objects(path, index, raw=False):
    return _with_override(_page_objects(path, index, raw), path, index)


def _page_objects(path, index, raw=False):
    """Objekte einer Seite (zwischengespeichert je Datei, Änderungszeit und Seite). raw=False berücksichtigt die
    Farbregeln aus `set_view_rules` (ausgeblendete/umgewandelte Flächen bzw. Konturen zählen nicht mit)."""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime, st.st_size, index)
    except OSError:
        key = (path, 0, 0, index)
    with _lock:
        po = _cache.get(key)
        rv = None if raw else _view_rules.get(key[0])
        if po is not None and rv is not None and (key, rv) in _vcache:
            return _vcache[(key, rv)]
    if po is None:
        po = compute(path, index)
        with _lock:
            _cache[key] = po
            _order.append(key)
            while len(_order) > MAX_CACHE:
                _cache.pop(_order.pop(0), None)
    if rv is None:
        return po
    vpo = _rule_view(po, *rv)
    with _lock:
        _vcache[(key, rv)] = vpo
        _vorder.append((key, rv))
        while len(_vorder) > MAX_CACHE * 2:
            _vcache.pop(_vorder.pop(0), None)
    return vpo


def shape(path, index, idxs):
    """Vereinigte Fläche der Objekte idxs einer Seite (PDF-Koordinaten) oder None."""
    from shapely.ops import unary_union
    po = page_objects(path, index)
    geoms = [g for g in (item_geom(po, i) for i in idxs) if g is not None]
    if not geoms:
        return None
    g = close_gaps(unary_union(geoms))
    return g if g is not None and not g.is_empty else None


def element_shapes(path, index, idxs):
    """274: Flächen je Element der Auswahl (Objekt bzw. Kombination, Teil einer aufgehobenen Kombination, ganzes Wort
    bei umgewandeltem Text) – für Weiß/Lack je Element statt einer Fläche für alles. Liste von Flächen."""
    return [g for g, _m in element_groups(path, index, idxs)]


def element_groups(path, index, idxs):
    """Wie element_shapes, aber [(Fläche, Mitglieder)] – für die Ausgabe mit den Kurven der Vorlage (287)."""
    po = page_objects(path, index)
    groups = {}
    for i in idxs:
        b = base_index(i)
        o = po.objs[b] if isinstance(b, int) and 0 <= b < len(po.objs) else None
        key = ("w", o.word) if (o is not None and getattr(o, "word", None) is not None and not isinstance(i, tuple)) \
            else ("e", i)
        groups.setdefault(key, []).append(i)
    out = []
    for members in groups.values():
        g = shape(path, index, members)
        if g is not None and not g.is_empty:
            out.append((g, list(members)))
    return out


CLOSE_PT = 0.1               # aneinanderstoßende Teile: Fugen und Schlitze bis 0,2 pt schließen


def close_gaps(g, d=CLOSE_PT):
    """Morphologisches Schließen (Gehrung, Ecken bleiben): Haarfugen zwischen aneinanderstoßenden Teilen
    verschwinden, sonst entstünden Schnittlinien mitten in der Form."""
    try:
        c = g.buffer(d, join_style="mitre", mitre_limit=5.0).buffer(-d, join_style="mitre", mitre_limit=5.0)
        return c if not c.is_empty else g.buffer(0)
    except Exception:
        return g.buffer(0)


# ---------------------------------------------------------------------------
# Treffer
# ---------------------------------------------------------------------------
def to_pdf(mapper, x, y):
    """Anzeige-Koordinaten (pt, wie PageItem) → PDF-Koordinaten (Umkehrung von outline.Mapper)."""
    r, bw, bh, b = mapper.r, mapper.bw, mapper.bh, mapper.b
    if r == 90:
        px, py = y, bh - x
    elif r == 180:
        px, py = bw - x, bh - y
    elif r == 270:
        px, py = bw - y, x
    else:
        px, py = x, y
    return (px + b[0], b[3] - py)


def parts(po_or_obj, idx=None):
    """Teile eines Objekts für „Kombination aufheben“ – wie „Trennen“ in CorelDRAW je Teilpfad ein Teil (Punzen und
    Löcher werden eigene Teile, die Außenform gilt dann als volle Fläche). Konturen: Linienband des Teilpfads.
    Ein Objekt mit einem Teilpfad (bzw. Bild/Verlauf) liefert [Geometrie]."""
    o = po_or_obj.objs[idx] if idx is not None else po_or_obj
    if o.parts_ is None:
        o.parts_, o.part_sub = [], []
        g = o.geom
        subs = o.subs or ()
        if g is not None and not g.is_empty and len(subs) > 1:
            from shapely.geometry import LineString, Polygon, box
            env = box(*g.bounds).buffer(0.01)                  # Beschneidung nur als Rechteck berücksichtigt
            for k, (_a, _b, pts, closed) in enumerate(subs):
                gi = []
                try:
                    if o.fills and len(pts) >= 3:
                        gi.append(Polygon(pts).buffer(0))
                    if o.hw > 0 and len(pts) >= 2:
                        ln = LineString(list(pts) + ([pts[0]] if closed else []))
                        gi.append(ln.buffer(o.hw, join_style="mitre", mitre_limit=5.0))
                except Exception:
                    gi = []
                gi = [x for x in gi if not x.is_empty]
                if not gi:
                    continue
                part = gi[0] if len(gi) == 1 else gi[0].union(gi[1])
                part = part.intersection(env)
                if not part.is_empty and part.area > 1e-6:
                    o.parts_.append(part)
                    o.part_sub.append(k)
        if len(o.parts_) < 2:
            o.parts_ = [g] if g is not None else []
            o.part_sub = [None] * len(o.parts_)
    return o.parts_


def part_subs(o, ks):
    """Teilpfade (Befehlsbereiche) der Teile ks eines Objekts."""
    parts(o)
    out = []
    for k in ks:
        if 0 <= k < len(o.part_sub) and o.part_sub[k] is not None:
            out.append(o.subs[o.part_sub[k]])
    return out


def splittable(po, idx):
    """Objekt hat mehrere Teile (Kombination kann aufgehoben werden)."""
    o = po.objs[idx]
    return o.geom is not None and len(parts(po, idx)) > 1


def item_parts(item):
    """Teile eines Auswahl-Elements: None = ganzes Objekt, sonst Menge der Teilnummern (Teil oder eigene Kombination)."""
    if not isinstance(item, tuple):
        return None
    k = item[1]
    return set(k) if isinstance(k, tuple) else {k}


def _combo_geom(o, ks):
    """Fläche einer eigenen Kombination aus Teilen eines Objekts – Teilpfade mit der Füllregel des Objekts (Löcher
    bleiben Löcher), Konturen als Band."""
    from shapely.geometry import LineString, box
    from shapely.ops import unary_union
    parts(o)
    subs = [o.subs[o.part_sub[k]] for k in sorted(ks) if 0 <= k < len(o.part_sub) and o.part_sub[k] is not None]
    gi = []
    try:
        if o.fills:
            f = corel._fill_area([list(pts) for _a, _b, pts, _c in subs if len(pts) >= 3], o.eo)
            if f is not None:
                gi.append(f.buffer(0))
        if o.hw > 0:
            gi += [LineString(list(pts) + ([pts[0]] if cl else [])).buffer(o.hw, join_style="mitre", mitre_limit=5.0)
                   for _a, _b, pts, cl in subs if len(pts) >= 2]
        g = unary_union(gi) if gi else None
        return g.intersection(box(*o.geom.bounds).buffer(0.01)) if g is not None else None
    except Exception:
        return unary_union([o.parts_[k] for k in ks if 0 <= k < len(o.parts_)])


def item_geom(po, item):
    """Geometrie eines Auswahl-Elements: Objektnummer, (Objektnummer, Teil) oder (Objektnummer, (Teile …)) für eine
    eigene Kombination."""
    if isinstance(item, tuple):
        i, k = item
        if not (0 <= i < len(po.objs)):
            return None
        ps = parts(po, i)
        if isinstance(k, tuple):
            return _combo_geom(po.objs[i], k)
        return ps[k] if 0 <= k < len(ps) else None
    return po.objs[item].geom if 0 <= item < len(po.objs) else None


def base_index(item):
    return item[0] if isinstance(item, tuple) else item


def _items_of(po, o, split, combos=None):
    """Auswahl-Elemente eines Objekts: das Objekt selbst bzw. seine Teile (und eigenen Kombinationen), wenn die
    Kombination aufgehoben ist."""
    if o.idx in split and o.geom is not None and len(parts(po, o.idx)) > 1:
        out, used = [], set()
        for ks in (combos or {}).get(o.idx, ()):
            g = _combo_geom(o, ks)
            if g is not None and not g.is_empty:
                out.append(((o.idx, tuple(ks)), g))
                used |= set(ks)
        out += [((o.idx, k), g) for k, g in enumerate(parts(po, o.idx)) if k not in used]
        return out
    return [(o.idx, o.geom)]


def hits(po, pt, tol, split=(), combos=None):
    """Auswahl-Elemente der sichtbaren Objekte unter dem Punkt, oberstes zuerst (bei aufgehobener Kombination die
    getroffenen Teile bzw. eigenen Kombinationen)."""
    from shapely.geometry import Point
    p = Point(pt)
    out = []
    for o in reversed(po.objs):
        g = o.geom
        if g is None or not o.visible:
            continue
        b = g.bounds
        if pt[0] < b[0] - tol or pt[0] > b[2] + tol or pt[1] < b[1] - tol or pt[1] > b[3] + tol:
            continue
        found = []
        for item, gi in _items_of(po, o, split, combos):
            try:
                if gi.contains(p) or gi.distance(p) <= tol:
                    found.append((gi.area, item))
            except Exception:
                continue
        found.sort(key=lambda t: t[0])          # Teile: kleinstes zuerst (Klick in die Punze trifft die Punze)
        out += [item for _a, item in found]
    return out


def with_word(po, idxs, free=()):
    """Buchstaben eines Wortes gemeinsam auswählen (außer Wörter mit aufgehobener Gruppierung in `free`)."""
    out = set(idxs)
    words = {po.objs[i].word for i in idxs if not isinstance(i, tuple) and po.objs[i].word is not None} - set(free)
    if words:
        out |= {o.idx for o in po.objs if o.word in words and o.geom is not None}
    return out


def in_rect(po, rect, split=(), combos=None, touch=False):
    """Sichtbare Objekte (bzw. Teile), die vollständig im Rechteck (PDF-Koordinaten x0, y0, x1, y1) liegen;
    mit touch=True alle, die das Rechteck berühren (wie Alt + Rahmen in CorelDRAW)."""
    rb = (min(rect[0], rect[2]), min(rect[1], rect[3]), max(rect[0], rect[2]), max(rect[1], rect[3]))
    box = None
    if touch:
        from shapely.geometry import box as _box
        box = _box(*rb)
    out = set()
    for o in po.objs:
        if o.geom is None or not o.visible:
            continue
        for item, gi in _items_of(po, o, split, combos):
            b = gi.bounds
            if touch:
                if b[0] <= rb[2] and b[2] >= rb[0] and b[1] <= rb[3] and b[3] >= rb[1]:
                    try:
                        hit = gi.intersects(box)
                    except Exception:
                        hit = True
                    if hit:
                        out.add(item)
            elif b[0] >= rb[0] and b[1] >= rb[1] and b[2] <= rb[2] and b[3] <= rb[3]:
                out.add(item)
    return out


def word_units(po, idxs, free=()):
    """Auswahl in Einheiten zerlegen: Buchstaben eines (gruppierten) Wortes bilden eine Einheit, sonst je Eintrag."""
    units, seen = [], set()
    for i in idxs:
        if not isinstance(i, tuple) and po.objs[i].word is not None and po.objs[i].word not in free:
            w = po.objs[i].word
            if w in seen:
                continue
            seen.add(w)
            units.append(frozenset(o.idx for o in po.objs if o.word == w and o.geom is not None))
        else:
            units.append(frozenset([i]))
    return units


def same_color(po, idx, split=(), combos=None):
    """Alle sichtbaren Objekte (bzw. Teile) mit (fast) gleicher Farbe wie Objekt idx."""
    col = po.objs[base_index(idx)].color
    if col is None:
        return {idx}
    out = set()
    for o in po.objs:
        if o.geom is not None and o.visible and near_color(o.color, col):
            out.update(item for item, _g in _items_of(po, o, split, combos))
    return out


def _num(v, d=0):
    t = f"{v:.{d}f}"
    if d:
        t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",")


_CODE_LIB = {}


def _code_library(name):
    """Bibliothek einer Spotfarbe, deren Name nur ein Zahlencode ist (z. B. „026“, „9801-40“), sonst "" (191)."""
    import re
    if not name or re.search(r"[A-Za-zÄÖÜäöüß]", name) or not re.search(r"\d", name):
        return ""
    if name in _CODE_LIB:
        return _CODE_LIB[name]
    lib = ""
    try:
        from . import spotlib, spots
        hit = spotlib.lookup(name, spots.libs(), similar=False)
        lib = hit[1] if hit else ""
    except Exception:
        lib = ""
    if len(_CODE_LIB) > 500:
        _CODE_LIB.clear()
    _CODE_LIB[name] = lib
    return lib


def color_text(col):
    """Farbe als Text für die Statuszeile (seit 1.9.11, Punkt 147): „CMYK 0/100/50/0“, „RGB 255/128/0“,
    „Grau K 30 %“, „PANTONE 185 C 100 %“ (Spotfarbe: nur der Name), „Lab 50/20/−10“ …"""
    if not col:
        return ""
    try:
        fam, vals = col
    except Exception:
        return "?"
    if fam == "pattern":
        return "Muster/Verlauf"
    v = list(vals or ())
    pct = lambda x: _num(max(0.0, min(1.0, float(x))) * 100)        # noqa: E731
    if isinstance(fam, tuple) and fam:
        kind = fam[0]
        if kind in ("Sep", "DevN"):
            names = _spot_names(fam)
            if len(names) == 1:
                nm = names[0]
                t = pct(v[0]) + " %" if v else ""
                if nm.lower() in PROCESS_NAMES:
                    return f"Separation {nm} {t}".strip()
                if nm.lower() in ("all", "none"):
                    return f"Separation {nm} {t}".strip()
                lib = _code_library(nm)                 # reiner Zahlencode: mit Bibliothek (seit 1.15.0, Punkt 191)
                return f"{nm} {t}".strip() + (f" · {lib}" if lib else "")   # nur der Name (seit 1.14.0, Punkt 181)
            return "DeviceN (" + ", ".join(names) + ") " + "/".join(pct(x) for x in v) + " %"
        if kind == "ICC":
            n = fam[1] if len(fam) > 1 else len(v)
            fam = {1: "gray", 3: "rgb", 4: "cmyk"}.get(n, "?")
            pre = "ICC-"
        else:
            fam = {"/DeviceGray": "gray", "/DeviceRGB": "rgb", "/DeviceCMYK": "cmyk", "/CalRGB": "rgb",
                   "/CalGray": "gray", "/Lab": "lab"}.get(str(kind), str(kind).lstrip("/"))
            pre = ""
    else:
        pre = ""
    if fam == "gray" and v:
        return f"{pre}Grau K {pct(1.0 - float(v[0]))} %"
    if fam == "rgb" and len(v) >= 3:
        return f"{pre}RGB " + "/".join(str(int(round(max(0.0, min(1.0, float(x))) * 255))) for x in v[:3])
    if fam == "cmyk" and len(v) >= 4:
        return f"{pre}CMYK " + "/".join(pct(x) for x in v[:4])
    if fam == "lab" and len(v) >= 3:
        return "Lab " + "/".join(_num(float(x)).replace("-", "−") for x in v[:3])
    return f"{fam} " + "/".join(_num(float(x), 3) for x in v)


def _lab_rgb(lab):
    L, a, b = (float(v) for v in lab)
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200

    def inv(t):
        return t ** 3 if t > 6 / 29 else 3 * (6 / 29) ** 2 * (t - 4 / 29)
    X, Y, Z = 0.9642 * inv(fx), inv(fy), 0.8249 * inv(fz)
    r = 3.1338561 * X - 1.6168667 * Y - 0.4906146 * Z
    g = -0.9787684 * X + 1.9161415 * Y + 0.0334540 * Z
    bl = 0.0719453 * X - 0.2289914 * Y + 1.4052427 * Z

    def enc(v):
        v = max(0.0, min(1.0, v))
        v = 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        return int(round(v * 255))
    return (enc(r), enc(g), enc(bl))


def _cmyk_rgb(c, m, y, k):
    try:                                        # wie die Seitenanzeige (CMYK-Profil bzw. MuPDF), seit 1.13.2
        from . import colors
        return colors.cmyk_to_rgb(c, m, y, k)
    except Exception:
        return tuple(int(round(255 * (1 - min(1.0, float(v) + float(k))))) for v in (c, m, y))


_PROC_RGB = {"cyan": (0, 158, 224), "magenta": (226, 0, 122), "yellow": (255, 237, 0), "black": (30, 30, 30)}


def color_rgb(col):
    """Ungefähre Bildschirmfarbe (sRGB) einer Farbe für das Farbfeld in der Statuszeile (seit 1.13.0, Punkt 156);
    Spotfarben über den Lab-Wert der Bibliothek, mit Tonwert aufgehellt. None bei Mustern/unbekannt."""
    if not col:
        return None
    try:
        fam, vals = col
        v = [float(x) for x in (vals or ())]
        if fam == "pattern":
            return None
        if isinstance(fam, tuple) and fam:
            kind = fam[0]
            if kind in ("Sep", "DevN"):
                names = _spot_names(fam)
                if len(names) != 1 or not v:
                    return (128, 128, 128)
                nm = names[0]
                t = max(0.0, min(1.0, v[0]))
                base = _PROC_RGB.get(nm.lower())
                if base is None:
                    try:
                        from . import spotlib, spots
                        hit = spotlib.lookup(nm, spots.libs())
                        base = _lab_rgb(hit[0]) if hit else None
                    except Exception:
                        base = None
                if base is None:
                    base = (110, 110, 110)
                return tuple(int(round(255 - t * (255 - c))) for c in base)
            if kind == "ICC":
                fam = {1: "gray", 3: "rgb", 4: "cmyk"}.get(fam[1] if len(fam) > 1 else len(v), "?")
            else:
                fam = {"/DeviceGray": "gray", "/DeviceRGB": "rgb", "/DeviceCMYK": "cmyk", "/CalRGB": "rgb",
                       "/CalGray": "gray", "/Lab": "lab"}.get(str(kind), "?")
        if fam == "gray" and v:
            g = int(round(max(0.0, min(1.0, v[0])) * 255))
            return (g, g, g)
        if fam == "rgb" and len(v) >= 3:
            return tuple(int(round(max(0.0, min(1.0, x)) * 255)) for x in v[:3])
        if fam == "cmyk" and len(v) >= 4:
            return _cmyk_rgb(*v[:4])
        if fam == "lab" and len(v) >= 3:
            return _lab_rgb(v[:3])
    except Exception:
        return None
    return None


def _swatch(col):
    rgb = color_rgb(col)
    if rgb is None:
        return ""
    r, g, b = rgb
    return (f"<span style='color: rgb({r},{g},{b}); font-size: 13px;'>&#9632;</span>"
            f"<span style='color: #777;'>&#8202;</span>")


def replace_rules(doc, si):
    """Ersatzfarben aus „Farben ersetzen“ für Quelle si (226): [(Farbschlüssel, Verwendung f/s/a, Name, Lab)]."""
    rules = doc._src_rules(si, doc.rules) if isinstance(getattr(doc, "rules", None), dict) else {}
    out = []
    for k, v in rules.items():
        try:
            ck, use = k
        except Exception:
            continue
        if use not in ("f", "s", "a") or not v:
            continue
        name, lab = v if isinstance(v, tuple) else (v, None)
        out.append((ck, use, name, lab))
    out.sort(key=lambda r: r[1] == "a")            # eigene Regel für Fläche/Kontur vor „alle“
    return out


def replacement(col, stroke, rules):
    """Ersatzfarbe einer Objektfarbe: (Text, RGB oder None) bzw. None. Reiner Zahlencode mit Bibliothek (226)."""
    if not col or not rules:
        return None
    from . import recolor
    for ck, use, name, lab in rules:
        if use not in ("a", "s" if stroke else "f"):
            continue
        try:
            if not recolor.scol_matches(col, ck):
                continue
        except Exception:
            continue
        if name == recolor.HIDE:
            return "nicht drucken", None
        nm = str(name)
        lib = _code_library(nm)
        try:
            rgb = _lab_rgb(lab) if lab else None
        except Exception:
            rgb = None
        return nm + (f" · {lib}" if lib else ""), rgb
    return None


def style_info(po, idxs, limit=3, html=False, rules=None):
    """Fläche/Kontur der markierten Objekte für die Statuszeile (147): Farben, Konturstärke, Überdrucken,
    Deckkraft. Mehrere verschiedene Werte werden aufgezählt (höchstens `limit`). html=True (seit 1.13.0): mit
    Farbfeld vor jeder Farbe (HTML für ein QLabel)."""
    import html as _h
    fills, strokes, widths, notes = [], [], [], []

    def add(lst, v):
        if v and v not in lst:
            lst.append(v)

    def ctext(col, stroke=False):
        t = color_text(col)
        r = replacement(col, stroke, rules) if rules else None      # Ersatzfarbe aus „Farben ersetzen“ (226)
        if r:
            t = f"{t} → {r[0]}"
        if not html or not t:
            return t
        sw = _swatch(col)
        if r and r[1]:
            sw = (f"<span style='color: rgb({r[1][0]},{r[1][1]},{r[1][2]}); font-size: 13px;'>&#9632;</span>"
                  f"<span style='color: #777;'>&#8202;</span>")
        return sw + _h.escape(t)
    for b in sorted({base_index(i) for i in idxs}):
        if not (0 <= b < len(po.objs)):
            continue
        o = po.objs[b]
        if o.kind not in ("fill", "stroke", "both"):
            continue
        if o.fcol is not None and o.kind in ("fill", "both"):
            add(fills, ctext(o.fcol))
            if o.fop:
                add(notes, "Fläche überdruckt")
            if o.fa < 0.999:
                add(notes, f"Deckkraft Fläche {_num(o.fa * 100)} %")
        if o.scol is not None and o.kind in ("stroke", "both"):
            add(strokes, ctext(o.scol, True))
            if o.lw is not None:
                add(widths, "Haarlinie" if o.lw <= 1e-6 else f"{_num(o.lw, 2)} pt ({_num(o.lw / 72 * 25.4, 2)} mm)")
            if o.sop:
                add(notes, "Kontur überdruckt")
            if o.sa < 0.999:
                add(notes, f"Deckkraft Kontur {_num(o.sa * 100)} %")

    def join(lst):
        return ", ".join(lst[:limit]) + (f" … (+{len(lst) - limit})" if len(lst) > limit else "")
    out = []
    if fills:
        out.append(("Fläche " if len(fills) == 1 else "Flächen ") + join(fills))
    if strokes:
        t = ("Kontur " if len(strokes) == 1 else "Konturen ") + join(strokes)
        if widths:
            t += ", " + join(widths)
        out.append(t)
    out += notes
    return " · ".join(out)


def describe(po, idxs):
    """Kurzbeschreibung für die Statuszeile."""
    kinds = {}
    ncombo = sum(1 for i in idxs if isinstance(i, tuple) and isinstance(i[1], tuple))
    nparts = sum(1 for i in idxs if isinstance(i, tuple)) - ncombo
    objs = [i for i in idxs if not isinstance(i, tuple)]
    for i in objs:
        k = po.objs[i].kind
        kinds[k] = kinds.get(k, 0) + 1
    names = {"fill": "Fläche", "stroke": "Kontur", "both": "Fläche+Kontur", "image": "Bild", "shade": "Verlauf"}
    words = {po.objs[i].word for i in objs if po.objs[i].word is not None}
    parts_txt = []
    if words:
        n = sum(1 for i in objs if po.objs[i].word is not None)
        parts_txt.append(f"{n} Buchstaben ({len(words)} Wort/Wörter)")
        for i in objs:
            if po.objs[i].word is not None:
                kinds[po.objs[i].kind] -= 1
    for k, n in kinds.items():
        if n > 0:
            parts_txt.append(f"{n} {names.get(k, k)}")
    if nparts:
        parts_txt.append(f"{nparts} Teil(e) aus {len({i[0] for i in idxs if isinstance(i, tuple)})} Objekt(en)")
    if ncombo:
        parts_txt.append(f"{ncombo} eigene Kombination(en)")
    # Konturen mit Tonwert 0 % (Separation/DeviceN 0 – malen nichts) als Hinweis
    bases = {base_index(i) for i in idxs}
    strokes = [b for b in bases if 0 <= b < len(po.objs) and po.objs[b].kind in ("stroke", "both")]
    n0 = sum(1 for b in strokes if zero_tint(po.objs[b].scol))
    if n0:
        if len(strokes) == 1 and "1 Kontur" in parts_txt:
            parts_txt[parts_txt.index("1 Kontur")] = "1 Kontur (Tonwert 0 %)"
        elif len(strokes) == 1:
            parts_txt.append("Kontur mit Tonwert 0 %")
        else:
            parts_txt.append(f"davon {n0} Kontur(en) mit Tonwert 0 %")
    return ", ".join(parts_txt)


# ---------------------------------------------------------------------------
# Form → Inhaltsbefehle
# ---------------------------------------------------------------------------
def geom_from_ops(ops, eo):
    """Pfadbefehle in Seitenkoordinaten (z. B. aus recolor._combined_ops) → shapely-Fläche."""
    subs, cur, start = [], None, None
    for ins in ops:
        if not isinstance(ins, pikepdf.ContentStreamInstruction):
            continue
        op = str(ins.operator)
        try:
            v = [float(x) for x in ins.operands]
        except Exception:
            v = []
        if op == "m":
            if cur and len(cur) > 2:
                subs.append(cur)
            start = (v[0], v[1])
            cur = [start]
        elif op == "l" and cur is not None:
            cur.append((v[0], v[1]))
        elif op == "c" and cur is not None:
            cur.extend(corel._flatten_cubic(cur[-1], (v[0], v[1]), (v[2], v[3]), (v[4], v[5]), 0.05))
        elif op == "h":
            if cur and len(cur) > 2:
                subs.append(cur)
            cur = None
    if cur and len(cur) > 2:
        subs.append(cur)
    if not subs:
        return None
    return corel._obj_geometry({"kind": "fill", "subs": subs, "eo": eo})


def has_overlaps(o, max_subs=400):
    """328 (seit 1.16.22): Fläche aus sich überlappenden Teilpfaden (z. B. Buchstaben variabler Schriften – Stamm und
    Querbalken übereinander)? Überlappung = ein Teilpfad schneidet sich selbst, zwei Teilpfade kreuzen sich, oder (bei
    nonzero) ein Teilpfad liegt in einem anderen mit gleicher Umlaufrichtung (ganz überdeckt). Bloßes Berühren (z. B. zwei
    Dreiecke mit gemeinsamer Kante) zählt nicht, Löcher in Gegenrichtung auch nicht."""
    if o is None or o.kind not in ("fill", "both"):
        return False
    subs = [sb for sb in (o.subs or ()) if sb[2] is not None and len(sb[2]) >= 3]
    if not subs or len(subs) > max_subs:
        return False
    try:
        import shapely
        from shapely.geometry import LinearRing, Polygon
        rings, polys = [], []
        for sb in subs:
            r = LinearRing(list(sb[2]))
            if r.is_empty or r.length <= 0:
                continue
            p = Polygon(r)
            if not r.is_simple:                     # Schleife? (bloßes Berühren an einem Punkt zählt nicht)
                a = abs(p.area)
                v = p.buffer(0).area
                if abs(a - v) > max(0.05, 0.002 * max(a, v)):
                    return True
                p = p.buffer(0)
            rings.append(r)
            polys.append(p)
        if len(rings) < 2:
            return False
        tree = shapely.STRtree(polys)
        nested = False
        for i, p in enumerate(polys):
            for j in tree.query(p):
                j = int(j)
                if j <= i:
                    continue
                q = polys[j]
                try:
                    inter = p.intersection(q).area
                except Exception:
                    continue
                if inter <= max(0.05, 2e-3 * min(p.area, q.area)):
                    continue                        # nur Berührung
                if abs(inter - q.area) <= 1e-3 * max(q.area, 1e-9) or abs(inter - p.area) <= 1e-3 * max(p.area, 1e-9):
                    nested = True                   # ganz innen: Loch, Insel – oder (nonzero) doppelt gefüllt
                    continue
                return True                         # teilweise Überlappung
        if nested and not o.eo:
            # nonzero: Umlaufzahl 2 irgendwo? Dann ist die Summe der vorzeichenbehafteten Flächen größer als die
            # gefüllte Fläche (Löcher in Gegenrichtung und Inseln darin heben sich auf).
            signed = sum(Polygon(r).area * (1 if r.is_ccw else -1) for r in rings)
            filled = corel._fill_area([list(sb[2]) for sb in subs], False)
            fa = float(filled.area) if filled is not None else 0.0
            if abs(signed) > fa + max(0.05, 1e-3 * fa):
                return True
    except Exception:
        return False
    return False


def geom_ops(g, fill, smooth=True):
    """shapely-Fläche → Pfadbefehle (Seitenkoordinaten): fill=True ein Pfad mit `f` (Außenringe gegen, Löcher im
    Uhrzeigersinn), sonst Schneidekontur mit `S`. smooth=True: Kurven neu angepasst (Bézier-Fit, weniger Knoten);
    smooth=False: exakt die Geometrie (Linienzug, Kurven der Vorlage mit 0,05 pt aufgelöst) – für Konturen ohne Abstand,
    die genau auf der Objektkante liegen müssen. Rückgabe (Befehle, Anzahl Teilpfade)."""
    from shapely.geometry.polygon import orient
    from . import cutprep
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out, n = [], 0
    for poly in getattr(g, "geoms", [g]):
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        poly = orient(poly, 1.0)
        for ring in [poly.exterior, *poly.interiors]:
            ops = cutprep._ring_ops(list(ring.coords), smooth)
            if ops:
                out.extend(ops)
                n += 1
    if out:
        out.append(CSI([], OP("f" if fill else "S")))
    return out, n
