"""Vektorobjekte der Seite bearbeiten (seit 1.12.0): Anordnen (Punkt 153), Ausrichten/Verteilen (152), Formen –
boolesche Operationen (151) und Knoten bearbeiten (148 Stufe 3).

Alle Funktionen arbeiten auf der aufbereiteten Einzelseite (`objsel.prepared_page`: Formen eingesetzt, Text in
Kurven), deren Objektnummern die der Objektauswahl sind.

Verschieben in der Stapelreihenfolge bzw. auf der Seite: ein Objekt wird als in sich geschlossener Block neu
geschrieben – `q`, Umkehrung der Matrix am Zielort (damit gilt wieder der Seitenraum), Grundzustand (`/PVrs gs`,
Linienwerte, Schwarz), dann alle Zustandsbefehle, die beim Objekt galten (Matrizen, Grafikzustände, Farben,
Beschneidungspfade, in der Reihenfolge, in der sie im Inhalt standen), der Pfad samt Malbefehl bzw. das Bild, `Q`;
Markierungen (BMC/BDC, z. B. Wortnummern, Ebenen) werden darum herum wiederholt. Ein Block darf nur dort stehen, wo
kein Pfad im Aufbau ist, kein Textobjekt offen ist, keine Markierung offen ist und eine dort geltende Beschneidung das
Objekt ganz enthält – sonst sähe es anders aus. Gibt es so eine Stelle am gewünschten Ort nicht, wird die nächste
passende gesucht (nach vorne bzw. nach hinten).

Die neuen Objektnummern ergeben sich aus der Reihenfolge der Malbefehle im neuen Inhalt (`perm` im Plan für
`fitpage.remap_index`).
"""
import math

import pikepdf

from . import corel, objsel, outline

CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
PATH_OPS = {"m", "l", "c", "v", "y", "re", "h"}
PAINT_OPS = {"f", "F", "f*", "S", "s", "B", "B*", "b", "b*", "n"}
STATE_OPS = {"cm", "gs", "w", "J", "j", "M", "d", "ri", "i", "cs", "sc", "scn", "g", "rg", "k",
             "CS", "SC", "SCN", "G", "RG", "K"}
FILL_COLOR = {"cs", "sc", "scn", "g", "rg", "k"}
STROKE_COLOR = {"CS", "SC", "SCN", "G", "RG", "K"}
TO_FILL = {"CS": "cs", "SC": "sc", "SCN": "scn", "G": "g", "RG": "rg", "K": "k"}
MOVABLE = ("fill", "stroke", "both", "image", "shade")
SHAPEABLE = ("fill", "stroke", "both")
RESET_GS = "/PVrs"
CLIP_TOL = 0.5                      # pt: Beschneidung am Zielort muss das Objekt mit dieser Reserve enthalten


class Refused(ValueError):
    """Bearbeitung nicht möglich (Text für die Statuszeile)."""


# ---------------------------------------------------------------------------------------------------------------------
# Zustand im Seiteninhalt
# ---------------------------------------------------------------------------------------------------------------------
class State:
    __slots__ = ("ctm", "replay", "clip", "fill", "stroke", "gsops", "mc")

    def __init__(self):
        self.ctm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        self.replay = []            # Zustandsbefehle (inkl. Beschneidungspfade) seit Seitenbeginn, gültig hier
        self.clip = None            # Beschneidung (shapely, Seitenkoordinaten) oder None
        self.fill = []              # Befehle der Füllfarbe (cs + sc/scn bzw. g/rg/k)
        self.stroke = []
        self.gsops = []             # gs-Befehle
        self.mc = []                # offene Markierungen (BMC/BDC-Befehle)

    def copy(self):
        s = State()
        s.ctm = list(self.ctm)
        s.replay = list(self.replay)
        s.clip = self.clip
        s.fill = list(self.fill)
        s.stroke = list(self.stroke)
        s.gsops = list(self.gsops)
        s.mc = list(self.mc)
        return s


_COLOR_ONLY = frozenset(("g", "rg", "k", "sc", "scn", "G", "RG", "K", "SC", "SCN", "cs", "CS"))


def _clip_points(ops, m):
    """Teilpfade (Punktlisten, Kurven aufgelöst) eines Beschneidungspfads in Seitenkoordinaten."""
    subs, cur_pts, start = [], None, None
    for ins in ops:
        op = str(ins.operator)
        a = list(ins.operands)
        if op == "m":
            if cur_pts and len(cur_pts) > 2:
                subs.append(cur_pts)
            start = corel._tp(m, float(a[0]), float(a[1]))
            cur_pts = [start]
        elif op == "l":
            cur_pts = (cur_pts or [start or (0.0, 0.0)]) + [corel._tp(m, float(a[0]), float(a[1]))]
        elif op in ("c", "v", "y"):
            cur_pts = cur_pts or [start or (0.0, 0.0)]
            f = [float(v) for v in a]
            p0 = cur_pts[-1]
            if op == "c":
                c1, c2, e = corel._tp(m, f[0], f[1]), corel._tp(m, f[2], f[3]), corel._tp(m, f[4], f[5])
            elif op == "v":
                c1, c2, e = p0, corel._tp(m, f[0], f[1]), corel._tp(m, f[2], f[3])
            else:
                c1, c2, e = corel._tp(m, f[0], f[1]), corel._tp(m, f[2], f[3]), corel._tp(m, f[2], f[3])
            cur_pts.extend(corel._flatten_cubic(p0, c1, c2, e, 0.1))
        elif op == "h":
            if cur_pts and len(cur_pts) > 2:
                subs.append(cur_pts)
            cur_pts = None
        elif op == "re":
            if cur_pts and len(cur_pts) > 2:
                subs.append(cur_pts)
            cur_pts = None
            x, y, w, h = (float(v) for v in a)
            subs.append([corel._tp(m, x, y), corel._tp(m, x + w, y), corel._tp(m, x + w, y + h),
                         corel._tp(m, x, y + h)])
    if cur_pts and len(cur_pts) > 2:
        subs.append(cur_pts)
    return subs


class Scan:
    """Ein Durchlauf durch den Inhalt: je Befehlsposition p (vor Befehl p, p = 0 … len) ob dort ein Block stehen darf
    (`free_base`) und die Beschneidung; volle Zustände nur für die angefragten Positionen."""

    def __init__(self, instrs, want=(), upto=None):
        """upto: nur bis zu dieser Position durchgehen (nur Zustände gefragt, 224) – ok/clip danach ungültig."""
        self.n = len(instrs)
        self._buf, self._free = {}, {}
        want = set(want)
        self.states = {}
        self.ok = [False] * (self.n + 1)     # kein Pfad im Aufbau, kein BT, keine Markierung offen
        self.clip = [None] * (self.n + 1)
        st = State()
        stack = []
        bt = 0
        path, pend_clip = [], None
        cur_pts, subs, start = None, [], None
        path_m = st.ctm
        last = self.n if upto is None else max(0, min(self.n, int(upto)))
        for i in range(last + 1):
            self.ok[i] = (not path) and bt == 0 and not st.mc
            self.clip[i] = st.clip
            if i in want:
                self.states[i] = st.copy()
            if i == last:
                break
            ins = instrs[i]
            if isinstance(ins, pikepdf.ContentStreamInlineImage):
                continue
            op = str(ins.operator)
            a = () if op in _COLOR_ONLY else list(ins.operands)
            try:
                if op == "q":
                    stack.append(st)
                    st = st.copy()
                    st.mc = stack[-1].mc          # Markierungen sind unabhängig von q/Q
                elif op == "Q":
                    mc = st.mc
                    if stack:
                        st = stack.pop()
                    st.mc = mc
                elif op == "BT":
                    bt += 1
                elif op == "ET":
                    bt = max(0, bt - 1)
                elif op in ("BMC", "BDC"):
                    st.mc = st.mc + [ins]
                elif op == "EMC":
                    st.mc = st.mc[:-1]
                elif op in STATE_OPS:
                    st.replay.append(ins)
                    if op == "cm":
                        st.ctm = corel._mul([float(v) for v in a], st.ctm)
                    elif op == "gs":
                        st.gsops.append(ins)
                    elif op in FILL_COLOR:
                        st.fill = [ins] if op == "cs" or op in ("g", "rg", "k") else \
                            ([x for x in st.fill if str(x.operator) == "cs"][-1:] + [ins])
                    elif op in STROKE_COLOR:
                        st.stroke = [ins] if op == "CS" or op in ("G", "RG", "K") else \
                            ([x for x in st.stroke if str(x.operator) == "CS"][-1:] + [ins])
                elif op in PATH_OPS:
                    path.append(ins)                    # Punkte erst bei einer Beschneidung (1.15.6)
                    path_m = st.ctm
                elif op in ("W", "W*"):
                    pend_clip = op
                    path.append(ins)
                elif op in PAINT_OPS:
                    if pend_clip is not None:
                        subs = _clip_points([x for x in path if str(x.operator) in PATH_OPS], path_m)
                        st.replay.extend([x for x in path if str(x.operator) not in ("W", "W*")]
                                         + [CSI([], OP(pend_clip)), CSI([], OP("n"))])
                        cg = corel._obj_geometry({"kind": "fill", "subs": subs, "eo": pend_clip == "W*"}) \
                            if subs else None
                        if cg is not None:
                            try:
                                st.clip = cg if st.clip is None else st.clip.intersection(cg)
                            except Exception:
                                pass
                        elif not subs:
                            from shapely.geometry import Polygon
                            st.clip = Polygon()            # leere Beschneidung: nichts sichtbar
                    path, pend_clip, cur_pts, subs, start = [], None, None, [], None
            except Exception:
                if op in PAINT_OPS:
                    path, pend_clip, cur_pts, subs, start = [], None, None, [], None
                continue

    def free(self, p, geom):
        """Darf an Position p ein Block für ein Objekt mit der Fläche geom stehen?"""
        if not (0 <= p <= self.n) or not self.ok[p]:
            return False
        c = self.clip[p]
        if c is None:
            return True
        if geom is None or geom.is_empty:
            return False
        key = (id(c), id(geom))
        hit = self._free.get(key)
        if hit is not None:
            return hit
        try:
            b = self._buf.get(id(c))
            if b is None:
                b = self._buf[id(c)] = c.buffer(CLIP_TOL)
            r = bool(b.covers(geom))
        except Exception:
            r = False
        self._free[key] = r
        return r

    def _jumps(self):
        """304: Sprungtabellen für find – je Position die nächste/vorige mögliche Stelle und das Ende/der Anfang des
        Abschnitts mit derselben Beschneidung (dort ist das Ergebnis von free gleich)."""
        j = getattr(self, "_jt", None)
        if j is not None:
            return j
        n = self.n
        nxt, prv = [n + 1] * (n + 2), [-1] * (n + 2)
        run_end, run_start = list(range(n + 1)), list(range(n + 1))
        k = n + 1
        for p in range(n, -1, -1):
            if self.ok[p]:
                k = p
            nxt[p] = k
        k = -1
        for p in range(n + 1):
            if self.ok[p]:
                k = p
            prv[p] = k
        for p in range(n - 1, -1, -1):            # gleiche Beschneidung (dasselbe Objekt) zusammenhängend
            if self.clip[p] is self.clip[p + 1]:
                run_end[p] = run_end[p + 1]
        for p in range(1, n + 1):
            if self.clip[p] is self.clip[p - 1]:
                run_start[p] = run_start[p - 1]
        self._jt = j = (nxt, prv, run_end, run_start)
        return j

    def find(self, start, geom, forward=True, stop=None):
        """Nächste freie Position ab start (nach vorne bzw. nach hinten), höchstens bis stop."""
        nxt, prv, run_end, run_start = self._jumps()
        if forward:
            end = self.n if stop is None else min(self.n, stop)
            p = max(0, start)
            while p <= end:
                p = nxt[p]
                if p > end:
                    break
                if self.free(p, geom):
                    return p
                p = run_end[p] + 1                     # ganze Strecke mit derselben Beschneidung überspringen
        else:
            end = 0 if stop is None else max(0, stop)
            p = min(self.n, start)
            while p >= end:
                p = prv[p]
                if p < end:
                    break
                if self.free(p, geom):
                    return p
                p = run_start[p] - 1
        return None


# ---------------------------------------------------------------------------------------------------------------------
# Seite lesen / schreiben
# ---------------------------------------------------------------------------------------------------------------------
class Page:
    """Aufbereitete Einzelseite mit Befehlen und Objekten (Nummern wie in der Objektauswahl)."""

    def __init__(self, one, po=None, instrs=None):
        """po: zwischengespeicherte Objekte desselben Inhalts (objsel.PageObjects mit n_instr) – spart das erneute
        Durchgehen; instrs: schon vorhandene Befehlsliste (nach write())."""
        self.one = one
        self.page = one.pages[0]
        info = objsel._info(self.page.obj)
        self.info = info
        self.media = outline.display_box(info, "media")
        self.res = corel._page_resources(self.page.obj)
        self.instrs = list(instrs) if instrs is not None else list(pikepdf.parse_content_stream(self.page))
        self._out_walk = None
        self._written = None
        if po is not None and getattr(po, "n_instr", None) == len(self.instrs) and self._spans_ok(po.objs):
            self.objs = list(po.objs)
        else:
            self.objs = objsel._walk(self.instrs, self.res, self.media)
        self.paint_of = {}
        for o in self.objs:
            if o.span is not None:
                self.paint_of[o.span[1]] = o.idx

    def _spans_ok(self, objs):
        n = len(self.instrs)
        for o in objs:
            if o.span is not None:
                if o.span[1] >= n or isinstance(self.instrs[o.span[1]], pikepdf.ContentStreamInlineImage):
                    return False
                if o.kind in ("fill", "stroke", "both") and str(self.instrs[o.span[1]].operator) not in PAINT_OPS:
                    return False
        return True

    def walk(self, out):
        """Objekte eines neuen Inhalts (gemerkt für objsel.prime und reload)."""
        objs = objsel._walk(out, corel._page_resources(self.page.obj), self.media)
        self._out_walk = (out, objs)
        return objs

    def new_objects(self):
        """Objekte des zuletzt geschriebenen Inhalts, falls beim Bearbeiten ermittelt, sonst None."""
        ow = self._out_walk
        return ow[1] if ow is not None and ow[0] is self._written else None

    def reload(self):
        """Neue Page für den eben geschriebenen Inhalt (ohne erneutes Einlesen, wenn möglich)."""
        objs = self.new_objects()
        if objs is None:
            return Page(self.one)
        return Page(self.one, objsel.PageObjects(objs, self.info, "", len(self._written)), instrs=self._written)

    def obj(self, i):
        if not 0 <= i < len(self.objs):
            raise Refused("Objekt nicht gefunden")
        return self.objs[i]

    def reset_gs(self):
        """ExtGState mit Grundwerten (Deckkraft 1, Normal, ohne Maske, ohne Überdrucken) in den Seitenressourcen."""
        res = self.page.obj.get("/Resources")
        if not isinstance(res, pikepdf.Dictionary):
            self.page.obj.Resources = res = pikepdf.Dictionary()
        egs = res.get("/ExtGState")
        if not isinstance(egs, pikepdf.Dictionary):
            res.ExtGState = egs = pikepdf.Dictionary()
        if RESET_GS not in egs:
            egs[RESET_GS] = pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, CA=1, ca=1, BM=pikepdf.Name.Normal,
                                               SMask=pikepdf.Name("/None"), OP=False, op=False, OPM=0, AIS=False)
        self.res = corel._page_resources(self.page.obj)
        return RESET_GS

    def mark_gs(self, name):
        """Leerer Grafikzustand als Kennzeichen im Inhalt (Behälter, 210) – wirkt nicht, überlebt aber Verschieben."""
        res = self.page.obj.get("/Resources")
        if not isinstance(res, pikepdf.Dictionary):
            self.page.obj.Resources = res = pikepdf.Dictionary()
        egs = res.get("/ExtGState")
        if not isinstance(egs, pikepdf.Dictionary):
            res.ExtGState = egs = pikepdf.Dictionary()
        if name not in egs:
            egs[name] = pikepdf.Dictionary(Type=pikepdf.Name.ExtGState)
        self.res = corel._page_resources(self.page.obj)
        return name

    def write(self, out):
        self._written = out
        self.page.obj.Contents = self.one.make_stream(pikepdf.unparse_content_stream(out))
        try:
            prune_resources(self.page.obj, out)
        except Exception:
            pass
        try:
            self.one.remove_unreferenced_resources()
        except Exception:
            pass


def _ins(ops, name):
    return CSI([float(round(v, 6)) if isinstance(v, float) else v for v in ops], OP(name))


def _mat_ins(m):
    return CSI([round(float(v), 8) for v in m], OP("cm"))


def _prelude(page):
    """Grundzustand am Anfang eines Blocks (am Zielort können andere Werte gelten)."""
    return [CSI([pikepdf.Name(page.reset_gs())], OP("gs")), _ins([1.0], "w"), _ins([0], "J"), _ins([0], "j"),
            _ins([10.0], "M"), CSI([pikepdf.Array([]), 0], OP("d")), _ins([0.0], "g"), _ins([0.0], "G")]


def _obj_instrs(page, o):
    """Befehle des Objekts selbst (Pfadaufbau + Malbefehl bzw. Bild/Verlauf)."""
    a, b, clip = o.span
    if clip:
        raise Refused("ein Pfad dient zugleich als Beschneidung – nicht verschiebbar")
    return page.instrs[a:b + 1]


def compact_replay(replay):
    """311: Zustandsverlauf für einen Block auf das Wirksame kürzen. cm, gs und Beschneidungspfade bleiben vollständig
    und in ihrer Reihenfolge (sie wirken zusammen); von w/J/j/M/d/ri/i bleibt je Befehl der letzte, von Füll- und
    Konturfarbe die letzte vollständige Angabe (letztes cs/g/rg/k bzw. CS/G/RG/K und die Werte danach). Bis 1.16.13 kam
    der ganze Verlauf seit Seitenbeginn in jeden Block – bei flach geschriebenen Inhalten (z. B. AutoCAD über macOS
    Quartz: Linienwerte und Farben zwischen den Objekten) wuchs die Seite beim Verschieben aller Objekte von 75.000 auf
    über 4 Mio. Befehle."""
    from . import slim
    ops = [str(x.operator) for x in replay]
    last = {}
    for k, op in enumerate(ops):
        if op in slim.SINGLE:
            last[op] = k
    keep = set(last.values())
    for group, start in ((slim.FILL, slim.FILL_START), (slim.STROKE, slim.STROKE_START)):
        idx = [k for k, op in enumerate(ops) if op in group]
        if not idx:
            continue
        st = [k for k in idx if ops[k] in start]
        if st:
            keep.update(k for k in idx if k >= st[-1])
        else:
            keep.add(idx[-1])
    drop = slim.SINGLE | slim.FILL | slim.STROKE
    return [x for k, x in enumerate(replay) if ops[k] not in drop or k in keep]


def block(page, o, st_obj, st_dest, T=None, body=None, M=None):
    """In sich geschlossener Block für Objekt o (Zustand st_obj beim Objekt) an einer Stelle mit Zustand st_dest;
    T = Verschiebung im Seitenraum (dx, dy). body ersetzt die Befehle des Objekts (z. B. neuer Pfad)."""
    inv = objsel._inv(st_dest.ctm)
    if inv is None:
        raise Refused("Matrix am Zielort nicht umkehrbar")
    out = list(st_obj.mc)
    out.append(CSI([], OP("q")))
    out.append(_mat_ins(inv))
    if T is not None and (abs(T[0]) > 1e-9 or abs(T[1]) > 1e-9):
        out.append(_mat_ins([1, 0, 0, 1, T[0], T[1]]))
    if M is not None and not is_identity(M):
        out.append(_mat_ins(M))
    out += _prelude(page)
    out += compact_replay(st_obj.replay)        # 311: nur die wirksamen Zustandsbefehle
    out += body if body is not None else _obj_instrs(page, o)
    out.append(CSI([], OP("Q")))
    out += [CSI([], OP("EMC")) for _ in st_obj.mc]
    return out


def shape_block(page, st_src, st_dest, path_ops, use_stroke=False):
    """Block für eine neue Fläche (Pfad in Seitenkoordinaten) mit Farbe/Grafikzustand eines Ausgangsobjekts."""
    inv = objsel._inv(st_dest.ctm)
    if inv is None:
        raise Refused("Matrix am Zielort nicht umkehrbar")
    out = list(st_src.mc)
    out.append(CSI([], OP("q")))
    out.append(_mat_ins(inv))
    out += _prelude(page)
    out += st_src.gsops
    if use_stroke:
        out += [CSI(list(x.operands), OP(TO_FILL.get(str(x.operator), str(x.operator)))) for x in st_src.stroke]
    else:
        out += st_src.fill
    out += path_ops
    out.append(CSI([], OP("Q")))
    out += [CSI([], OP("EMC")) for _ in st_src.mc]
    return out


def assemble(page, removes, inserts, markers):
    """Neuer Inhalt: Befehle in `removes` entfallen, vor Position p kommen die Blöcke inserts[p] = [(Kennung, Befehle)].
    markers: Kennung → Objektnummer bzw. ("neu", n) für die Reihenfolge. Rückgabe (Befehle, Reihenfolge der Objekte)."""
    out, seq = [], []
    n = len(page.instrs)
    for p in range(n + 1):
        for key, ins in inserts.get(p, ()):
            out += ins
            if key is not None:
                seq.append(markers.get(key, key))
        if p == n:
            break
        if p in removes:
            continue
        out.append(page.instrs[p])
        oi = page.paint_of.get(p)
        if oi is not None:
            seq.append(oi)
    return out, seq


def _perm(page, out, seq):
    """Neue Objektnummern prüfen: Anzahl der Objekte im neuen Inhalt = Länge der Reihenfolge."""
    objs = page.walk(out)
    if len(objs) != len(seq):
        raise Refused(f"Objekte nicht eindeutig zuzuordnen ({len(objs)} statt {len(seq)})")
    return {old: new for new, old in enumerate(seq) if not isinstance(old, tuple)}, \
        [new for new, old in enumerate(seq) if isinstance(old, tuple)]


def _check(page, idxs, kinds=MOVABLE):
    out = []
    for i in sorted(set(idxs)):
        o = page.obj(i)
        if o.kind not in kinds:
            raise Refused({"text": "Text ohne Kurven", "image": "Bilder", "shade": "Verläufe"}.get(o.kind, o.kind)
                          + " lassen sich hier nicht bearbeiten")
        if o.span is None:
            raise Refused("Objekt ohne Position im Inhalt")
        if o.span[2]:
            raise Refused("ein Pfad dient zugleich als Beschneidung – nicht bearbeitbar")
        out.append(o)
    if not out:
        raise Refused("keine Objekte")
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Anordnen (Punkt 153)
# ---------------------------------------------------------------------------------------------------------------------
FRONT, BACK, FORWARD, BACKWARD = "front", "back", "forward", "backward"


def arrange(page, idxs, how):
    """Markierte Objekte in der Stapelreihenfolge verschieben. Rückgabe: (Plan, neue Nummern der Objekte) oder None,
    wenn sich nichts ändert."""
    objs = _check(page, idxs)
    sel = {o.idx for o in objs}
    geom = _union([o.geom for o in objs])
    if how == FRONT:
        if all(j in sel for j in range(max(sel) + 1, len(page.objs))) and _contiguous(sel):
            return None
        scan = Scan(page.instrs, [o.span[0] for o in objs] + [len(page.instrs)])
        if not scan.free(len(page.instrs), geom):
            raise Refused("am Ende der Seite ist eine Beschneidung aktiv")
        dest = len(page.instrs)
    elif how == BACK:
        if all(j in sel for j in range(0, min(sel))) and _contiguous(sel):
            return None
        scan = Scan(page.instrs, [o.span[0] for o in objs] + [0])
        if not scan.free(0, geom):
            raise Refused("am Anfang der Seite ist keine freie Stelle")
        dest = 0
    elif how == FORWARD:
        above = [j for j in range(max(sel) + 1, len(page.objs)) if j not in sel and page.objs[j].span is not None]
        if not above:
            return None
        o2 = page.objs[above[0]]
        scan0 = Scan(page.instrs)
        dest = scan0.find(o2.span[1] + 1, geom, forward=True)
        if dest is None:
            raise Refused("keine freie Stelle darüber (Beschneidung)")
        scan = Scan(page.instrs, [o.span[0] for o in objs] + [dest])
    elif how == BACKWARD:
        below = [j for j in range(min(sel) - 1, -1, -1) if j not in sel and page.objs[j].span is not None]
        if not below:
            return None
        o2 = page.objs[below[0]]
        scan0 = Scan(page.instrs)
        dest = scan0.find(o2.span[0], geom, forward=False)
        if dest is None:
            raise Refused("keine freie Stelle darunter (Beschneidung)")
        scan = Scan(page.instrs, [o.span[0] for o in objs] + [dest])
    else:
        raise ValueError(how)
    removes, blocks = set(), []
    for o in objs:
        removes.update(range(o.span[0], o.span[1] + 1))
        blocks.append((("m", o.idx), block(page, o, scan.states[o.span[0]], scan.states[dest])))
    markers = {("m", o.idx): o.idx for o in objs}
    out, seq = assemble(page, removes, {dest: blocks}, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, sorted(perm[i] for i in sel)


def _contiguous(sel):
    s = sorted(sel)
    return s[-1] - s[0] + 1 == len(s)


def _union(gs):
    from shapely.ops import unary_union
    gs = [g for g in gs if g is not None and not g.is_empty]
    if not gs:
        return None
    return gs[0] if len(gs) == 1 else unary_union(gs)


# ---------------------------------------------------------------------------------------------------------------------
# Verschieben (Ausrichten/Verteilen, Punkt 152)
# ---------------------------------------------------------------------------------------------------------------------
def translate(page, moves):
    """Objekte verschieben: moves = {Objektnummer: (dx, dy) in PDF-Seitenkoordinaten}. Jedes Objekt bleibt an seiner
    Stelle der Stapelreihenfolge, wenn dort keine Beschneidung im Weg ist – sonst kommt es samt seiner Beschneidung
    an die nächste freie Stelle darüber. Rückgabe: (Plan, Anzahl verschoben)."""
    mats = {i: [1.0, 0.0, 0.0, 1.0, float(d[0]), float(d[1])] for i, d in moves.items()
            if abs(d[0]) > 1e-6 or abs(d[1]) > 1e-6}
    return transform(page, mats)


def is_identity(m, eps=1e-7):
    return all(abs(a - b) <= eps for a, b in zip(m, (1, 0, 0, 1, 0, 0)))


def mat_scale(m):
    """Mittlerer Maßstab einer Matrix (für Linienbreiten)."""
    return math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0


def _stroke_xform_body(page, o, st, m, scale_lines):
    """307 (1.16.13): Konturobjekt transformieren, ohne die Linie zu verzerren – die Pfadpunkte werden in den
    Seitenraum umgerechnet (Bézierkurven bleiben, affine Abbildung), die Linienbreite wird dort neu gesetzt:
    gleichbleibend (Haken aus) bzw. × mittlerer Maßstab √|det| (Haken an). Eine schon verzerrte Kontur wird dabei
    gleichmäßig. None = wie bisher per Matrix (reine Verschiebung, nichts zu tun)."""
    C = list(st.ctm)
    a, b, c, d = C[:4]
    aniso = abs((a * a + b * b) - (c * c + d * d)) > 1e-6 * max(1.0, a * a + b * b) or \
        abs(a * c + b * d) > 1e-6 * max(1.0, a * a + b * b)          # schon verzerrte Kontur
    if not aniso and abs(m[0] - 1) < 1e-9 and abs(m[3] - 1) < 1e-9 and abs(m[1]) < 1e-9 and abs(m[2]) < 1e-9:
        return None
    invC = objsel._inv(C)
    if invC is None:
        return None
    ins_all = _obj_instrs(page, o)
    paint = ins_all[-1]
    path = [x for x in ins_all[:-1] if isinstance(x, pikepdf.ContentStreamInstruction) and str(x.operator) in PATH_OPS]
    other = [x for x in ins_all[:-1] if not (isinstance(x, pikepdf.ContentStreamInstruction)
                                            and str(x.operator) in PATH_OPS)]
    F = corel._mul(C, m)
    subs = subpaths_from_ops(path, lambda x, y: corel._tp(F, x, y))
    if not subs:
        return None
    lw = o.lw if o.lw is not None else mat_scale(C)
    if scale_lines and lw > 0:
        lw = lw * mat_scale(m)
    return [_mat_ins(invC)] + other + [_ins([round(float(lw), 6)], "w")] + to_ops(subs) + [paint]


def transform(page, mats, scale_lines=True, inside=()):
    """Objekte transformieren (Verschieben/Skalieren/Drehen, seit 1.13.0 Punkt 155): mats = {Objektnummer: Matrix
    [a b c d e f] im PDF-Seitenraum}. scale_lines=False hält die Linienbreiten fest.
    inside (210 Stufe 2): Objekte, die als Inhalt im Behälter bearbeitet werden – sie bleiben an ihrer Stelle in der
    Behältergruppe, nur der Inhalt wird verändert, der Behälterpfad bleibt stehen. Rückgabe: (Plan, Anzahl)."""
    from shapely import affinity
    mats = {i: [float(v) for v in m] for i, m in mats.items() if not is_identity(m)}
    if not mats:
        return None, 0
    objs = _check(page, mats)
    scan0 = Scan(page.instrs, [o.span[0] for o in objs])
    inside = {o.idx for o in objs if o.idx in set(inside or ())
              and _box_seg(scan0.states[o.span[0]].replay) is not None}
    dests = {}
    for o in objs:
        if o.idx in inside:
            dests[o.idx] = o.span[0]                    # bleibt in der Behältergruppe
            continue
        m = mats[o.idx]
        g = affinity.affine_transform(o.geom, [m[0], m[2], m[1], m[3], m[4], m[5]]) if o.geom is not None else None
        p = o.span[0] if scan0.free(o.span[0], g) else scan0.find(o.span[1] + 1, g, forward=True)
        if p is None:
            raise Refused("keine freie Stelle für das veränderte Objekt (Beschneidung)")
        dests[o.idx] = p
    if all(p in scan0.states for p in dests.values()):        # üblich: Ziel = alte Stelle – kein zweiter Durchlauf
        scan = scan0
    else:
        want = [o.span[0] for o in objs] + list(dests.values())
        scan = Scan(page.instrs, want, upto=max(want))
    removes, inserts = set(), {}
    for o in objs:
        removes.update(range(o.span[0], o.span[1] + 1))
        p = dests[o.idx]
        st = scan.states[o.span[0]]
        m = mats[o.idx]
        sbody = _stroke_xform_body(page, o, st, m, scale_lines) if o.kind in ("stroke", "both") \
            and o.idx not in inside else None
        if o.idx in inside:
            blk = _inside_block(page, o, st, scan.states[p], m)
        elif sbody is not None:                   # 307: Kontur – Pfadpunkte umrechnen, Linie bleibt gleichmäßig
            blk = block(page, o, st, scan.states[p], body=sbody)
        else:
            blk = block(page, o, st, scan.states[p], M=m)
        inserts.setdefault(p, []).append((("m", o.idx), blk))
    markers = {("m", o.idx): o.idx for o in objs}
    out, seq = assemble(page, removes, inserts, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return ({"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0,
             "xform": {o.idx: list(mats[o.idx]) for o in objs}}, len(objs))     # 227: Form-Konturen ziehen mit


# ---------------------------------------------------------------------------------------------------------------------
# Neue Objekte zeichnen (Punkt 160) und Zwischenablage (Punkt 157)
# ---------------------------------------------------------------------------------------------------------------------
def delete_objs(page, items):
    """Objekte bzw. Teile (Objekt, Teil) echt entfernen – wie objsel.delete_from_page, aber auf der schon gelesenen
    Seite (1.16.11, Punkt 304: Löschen über denselben schnellen Weg wie Verschieben). Rückgabe (Plan, Anzahl)."""
    whole = {i for i in items if not isinstance(i, tuple)}
    part_of = {}
    for it in items:
        if isinstance(it, tuple):
            part_of.setdefault(it[0], set()).update(objsel.item_parts(it))
    drop, to_n, n = set(), set(), 0
    for o in page.objs:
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
            n += len(ks)
            for a0, b0, _pts, _cl in objsel.part_subs(o, ks):
                drop.update(range(a0, b0 + 1))
    if not n:
        return None, 0
    out = []
    for i, ins in enumerate(page.instrs):
        if i in drop:
            continue
        if i in to_n:
            ins = CSI([], OP("n"))
        out.append(ins)
    page.walk(out)                                  # Objekte der neuen Fassung gleich vormerken
    page.write(out)
    return {"delete": sorted(whole), "partial": sorted(part_of), "hidden": 0, "front": 0}, n


TO_STROKE_PAINT = {"B": "S", "B*": "S", "b": "s", "b*": "s"}


def remove_fills(page, idxs):
    """308 (1.16.13): Füllung der Objekte entfernen – reine Flächen werden gelöscht, bei Fläche+Kontur bleibt die
    Kontur. Rückgabe (Plan, Anzahl)."""
    whole, paint = [], {}
    for i in sorted(set(idxs)):
        o = page.obj(i)
        if o.span is None or o.span[2]:
            continue
        if o.kind == "fill":
            whole.append(i)
        elif o.kind == "both":
            op = str(page.instrs[o.span[1]].operator)
            if op in TO_STROKE_PAINT:
                paint[o.span[1]] = TO_STROKE_PAINT[op]
    if not whole and not paint:
        return None, 0
    drop = set()
    for i in whole:
        a, b, _c = page.obj(i).span
        drop.update(range(a, b + 1))
    part = sorted(o.idx for o in page.objs if o.span is not None and o.span[1] in paint)
    out = []
    for k, ins in enumerate(page.instrs):
        if k in drop:
            continue
        if k in paint:
            ins = CSI([], OP(paint[k]))
        out.append(ins)
    page.walk(out)
    page.write(out)
    return {"delete": whole, "partial": part, "hidden": 0, "front": 0}, len(whole) + len(paint)


def _color_ops(page, spec, stroke=False):
    """Farbbefehle für ("cmyk", (c, m, y, k)) bzw. ("spot", Name, Lab, Tonwert); None = keine."""
    if spec is None:
        return []
    if spec[0] == "cmyk":
        return [_ins([float(v) for v in spec[1]], "K" if stroke else "k")]
    if spec[0] == "rgb":
        return [_ins([float(v) for v in spec[1]], "RG" if stroke else "rg")]
    if spec[0] == "gray":
        return [_ins([float(spec[1][0])], "G" if stroke else "g")]
    if spec[0] == "spot":
        from . import recolor
        _k, name, lab, tint = spec
        res = page.page.obj.get("/Resources")
        if not isinstance(res, pikepdf.Dictionary):
            page.page.obj.Resources = res = pikepdf.Dictionary()
        csd = res.get("/ColorSpace")
        if not isinstance(csd, pikepdf.Dictionary):
            res.ColorSpace = csd = pikepdf.Dictionary()
        cs = recolor._spot_space(page.one, name, (("Sep", "/" + name), (1.0,)), {}, lab=lab)
        n = 0
        while f"/PVd{n}" in csd:
            if str(csd[f"/PVd{n}"][1]) == "/" + name:
                break
            n += 1
        nm = f"/PVd{n}"
        if nm not in csd:
            csd[nm] = cs
        page.res = corel._page_resources(page.page.obj)
        return [CSI([pikepdf.Name(nm)], OP("CS" if stroke else "cs")), _ins([float(tint)], "SCN" if stroke else "scn")]
    return []


def rect_ops(x, y, w, h, r=0.0):
    """Rechteck (Seitenraum, y nach oben) mit Eckenradius r als Pfadbefehle."""
    r = max(0.0, min(float(r), abs(w) / 2.0, abs(h) / 2.0))
    if r <= 1e-6:
        return [_ins([x, y, w, h], "re")]
    k = 0.5523 * r
    x0, y0, x1, y1 = min(x, x + w), min(y, y + h), max(x, x + w), max(y, y + h)
    return [_ins([x0 + r, y0], "m"), _ins([x1 - r, y0], "l"),
            _ins([x1 - r + k, y0, x1, y0 + r - k, x1, y0 + r], "c"), _ins([x1, y1 - r], "l"),
            _ins([x1, y1 - r + k, x1 - r + k, y1, x1 - r, y1], "c"), _ins([x0 + r, y1], "l"),
            _ins([x0 + r - k, y1, x0, y1 - r + k, x0, y1 - r], "c"), _ins([x0, y0 + r], "l"),
            _ins([x0, y0 + r - k, x0 + r - k, y0, x0 + r, y0], "c"), CSI([], OP("h"))]


def ellipse_ops(cx, cy, rx, ry):
    k = 0.5523
    return [_ins([cx + rx, cy], "m"),
            _ins([cx + rx, cy + k * ry, cx + k * rx, cy + ry, cx, cy + ry], "c"),
            _ins([cx - k * rx, cy + ry, cx - rx, cy + k * ry, cx - rx, cy], "c"),
            _ins([cx - rx, cy - k * ry, cx - k * rx, cy - ry, cx, cy - ry], "c"),
            _ins([cx + k * rx, cy - ry, cx + rx, cy - k * ry, cx + rx, cy], "c"), CSI([], OP("h"))]


def append_shape(page, path_ops, fill=None, stroke=None, lw=0.25):
    """Neues Objekt (Pfad in Seitenkoordinaten) obenauf. Rückgabe: (Plan, [neue Objektnummer])."""
    if fill is None and stroke is None:
        raise Refused("weder Fläche noch Kontur gewählt")
    n = len(page.instrs)
    scan = Scan(page.instrs, [n])
    if not scan.ok[n] or scan.clip[n] is not None:
        raise Refused("am Ende der Seite ist eine Beschneidung aktiv")
    inv = objsel._inv(scan.states[n].ctm)
    if inv is None:
        raise Refused("Matrix am Seitenende nicht umkehrbar")
    paint = "B" if fill is not None and stroke is not None else ("f" if fill is not None else "S")
    out = [CSI([], OP("q")), _mat_ins(inv)] + _prelude(page)
    out += _color_ops(page, fill, False) + _color_ops(page, stroke, True)
    if stroke is not None:
        out.append(_ins([float(lw)], "w"))
    out += list(path_ops) + [CSI([], OP(paint)), CSI([], OP("Q"))]
    new = page.instrs + out
    objs = page.walk(new)
    if len(objs) != len(page.objs) + 1:
        raise Refused("neues Objekt nicht eindeutig")
    page.write(new)
    return {"delete": [], "partial": [], "hidden": 0, "front": 0}, [len(page.objs)]


RES_KINDS = ("/ColorSpace", "/ExtGState", "/XObject", "/Pattern", "/Shading", "/Properties", "/Font")
_RES_OF_OP = {"cs": "/ColorSpace", "CS": "/ColorSpace", "gs": "/ExtGState", "Do": "/XObject", "sh": "/Shading",
              "scn": "/Pattern", "SCN": "/Pattern", "BDC": "/Properties", "DP": "/Properties", "Tf": "/Font"}


def used_names(instrs):
    """{Ressourcenart: benutzte Namen} eines Inhalts; None bei einer Art = alle behalten (Inline-Bilder können
    Farbräume über Namen nutzen)."""
    used = {k: set() for k in RES_KINDS}
    for ins in instrs:
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            used["/ColorSpace"] = None
            continue
        kind = _RES_OF_OP.get(str(ins.operator))
        if kind is None or used.get(kind) is None:
            continue
        for v in ins.operands:
            if isinstance(v, pikepdf.Name):
                used[kind].add(str(v))
    return used


def _inherits(res, used):
    """Benutzt der Inhalt eine Form bzw. ein Kachelmuster ohne eigene Ressourcen (erbt die der Seite)?"""
    for kind in ("/XObject", "/Pattern"):
        d = res.get(kind)
        if not isinstance(d, pikepdf.Dictionary):
            continue
        for n in used.get(kind) or ():
            o = d.get(n)
            if isinstance(o, pikepdf.Stream) and "/Resources" not in o and (
                    str(o.get("/Subtype", "")) == "/Form" or int(o.get("/PatternType", 0) or 0) == 1):
                return True
    return False


def prune_resources(page_obj, instrs):
    """Nicht benutzte Einträge im Ressourcenverzeichnis der Seite entfernen (alle Arten – qpdf räumt nur Schriften und
    XObjects auf). Seit 1.15.0 (Punkt 201): Kopieren/Einfügen hatte die Einträge je Kopie verdoppelt."""
    res = page_obj.get("/Resources")
    if not isinstance(res, pikepdf.Dictionary):
        return 0
    used = used_names(instrs)
    if _inherits(res, used):
        return 0
    n = 0
    for kind in RES_KINDS:
        d = res.get(kind)
        keep = used.get(kind)
        if not isinstance(d, pikepdf.Dictionary) or keep is None:
            continue
        for name in list(d.keys()):
            if str(name) not in keep:
                del d[name]
                n += 1
    return n


def _sig(obj, depth=0):
    """Inhaltlicher Fingerabdruck eines Ressourcenobjekts (zum Wiederverwenden beim Einfügen)."""
    import hashlib
    h = hashlib.sha1()

    def feed(o, d):
        if d > 6:
            h.update(b"~")
            return
        if isinstance(o, pikepdf.Stream):
            h.update(b"S")
            feed(pikepdf.Dictionary({k: v for k, v in o.items() if k not in ("/Length",)}), d + 1)
            h.update(bytes(o.read_raw_bytes()))
        elif isinstance(o, pikepdf.Dictionary):
            h.update(b"D")
            for k in sorted(o.keys()):
                h.update(str(k).encode())
                feed(o[k], d + 1)
        elif isinstance(o, pikepdf.Array):
            h.update(b"A")
            for v in o:
                feed(v, d + 1)
        else:
            h.update(repr(o).encode())
    try:
        feed(obj, depth)
    except Exception:
        return None
    return h.hexdigest()


def _parts_body(page, o, ks):
    """296: nur die Teilpfade der Teile ks des Objekts (Befehlsbereiche) samt Malbefehl – für „Kopieren“ aus einer
    aufgehobenen Kombination. None, wenn sich die Teile nicht eindeutig zuordnen lassen."""
    objsel.parts(o)
    subs = objsel.part_subs(o, sorted(ks))
    if not subs or o.span is None or o.span[2]:
        return None
    a0, b0 = o.span[0], o.span[1]
    keep = []
    for a, b, _pts, _cl in sorted(subs, key=lambda x: x[0]):
        if a < a0 or b >= b0:
            return None
        keep += page.instrs[a:b + 1]
    return keep + [page.instrs[b0]]


def copy_objects(page, idxs, part_sel=None):
    """Markierte Objekte als eigenständige Blöcke in eine kleine PDF (bytes) für die Zwischenablage (Punkt 157,
    ohne Zuweisungen). Koordinaten im Seitenraum der Quelle – Einfügen an der gleichen Stelle. part_sel: {Objekt:
    Teilnummern} – von diesen Objekten nur die markierten Teile (296)."""
    import io
    objs = _check(page, idxs)
    scan = Scan(page.instrs, [o.span[0] for o in objs])
    ident = State()
    body = []
    for o in objs:
        pb = None
        if part_sel and o.idx in part_sel:
            pb = _parts_body(page, o, part_sel[o.idx])
        body += block(page, o, scan.states[o.span[0]], ident, body=pb)
    clip = pikepdf.new()
    clip.add_blank_page(page_size=(10, 10))
    cp = clip.pages[0]
    page.reset_gs()
    res = page.page.obj.get("/Resources")
    if isinstance(res, pikepdf.Dictionary):              # nur die benutzten Einträge (Punkt 201, seit 1.15.0)
        used = used_names(body)
        if _inherits(res, used):
            sub = res
        else:
            sub = pikepdf.Dictionary()
            for kind in RES_KINDS:
                d = res.get(kind)
                if not isinstance(d, pikepdf.Dictionary):
                    continue
                keep = used.get(kind)
                names = [n for n in d.keys() if keep is None or str(n) in keep]
                if names:
                    sub[kind] = pikepdf.Dictionary({n: d[n] for n in names})
        cp.obj.Resources = clip.copy_foreign(page.one.make_indirect(sub))
    cp.obj.Contents = clip.make_stream(pikepdf.unparse_content_stream(body))
    try:
        clip.remove_unreferenced_resources()
    except Exception:
        pass
    buf = io.BytesIO()
    clip.save(buf)
    return buf.getvalue(), len(objs)


def repeat_clip(data, offsets):
    """Zwischenablage mit Kopien: der Inhalt je Versatz (dx, dy im PDF-Seitenraum) in q … cm … Q (203) – zusammen mit
    paste_objects entstehen alle Kopien in einem Durchgang."""
    import io
    clip = pikepdf.open(io.BytesIO(data))
    try:
        cp = clip.pages[0]
        body = list(pikepdf.parse_content_stream(cp))
        out = []
        for dx, dy in offsets:
            out += [CSI([], OP("q")), _mat_ins([1, 0, 0, 1, float(dx), float(dy)])] + body + [CSI([], OP("Q"))]
        cp.obj.Contents = clip.make_stream(pikepdf.unparse_content_stream(out))
        buf = io.BytesIO()
        clip.save(buf)
        return buf.getvalue()
    finally:
        clip.close()


def paste_objects(page, data):
    """Inhalt der Zwischenablage obenauf auf die Seite (gleiche Stelle). Ressourcen werden mit eigenen Namen
    übernommen. Rückgabe: (Plan, [neue Objektnummern])."""
    import io
    clip = pikepdf.open(io.BytesIO(data))
    try:
        cp = clip.pages[0]
        instrs = list(pikepdf.parse_content_stream(cp))
        cres = cp.obj.get("/Resources")
        res = page.page.obj.get("/Resources")
        if not isinstance(res, pikepdf.Dictionary):
            page.page.obj.Resources = res = pikepdf.Dictionary()
        maps = {}
        tag = 0
        while any(isinstance(res.get(k), pikepdf.Dictionary) and any(str(n).startswith(f"/PVp{tag}_")
                                                                     for n in res.get(k).keys()) for k in RES_KINDS):
            tag += 1
        if isinstance(cres, pikepdf.Dictionary):
            for kind in RES_KINDS:
                d = cres.get(kind)
                if not isinstance(d, pikepdf.Dictionary):
                    continue
                tgt = res.get(kind)
                if not isinstance(tgt, pikepdf.Dictionary):
                    res[kind] = tgt = pikepdf.Dictionary()
                m = {}
                have = {}                               # gleiche Ressourcen der Seite wiederverwenden (201)
                for en in list(tgt.keys()):
                    sg = _sig(tgt[en])
                    if sg is not None:
                        have.setdefault(sg, str(en))
                for name in list(d.keys()):
                    sg = _sig(d[name])
                    if sg is not None and sg in have:
                        m[str(name)] = have[sg]
                        continue
                    base = str(name).lstrip("/")
                    while base.startswith("PVp") and "_" in base and base[3:base.index("_")].isdigit():
                        base = base[base.index("_") + 1:]          # keine verschachtelten Präfixe
                    new = f"/PVp{tag}_{base}"
                    k = 1
                    while new in tgt or new in m.values():
                        new = f"/PVp{tag}_{base}_{k}"
                        k += 1
                    obj = d[name]
                    if not getattr(obj, "is_indirect", False):
                        obj = clip.make_indirect(obj)
                    tgt[new] = page.one.copy_foreign(obj)
                    m[str(name)] = new
                    if sg is not None:
                        have[sg] = new
                maps[kind] = m
        out = []
        for ins in instrs:
            if isinstance(ins, pikepdf.ContentStreamInlineImage):
                out.append(ins)
                continue
            op = str(ins.operator)
            kind = _RES_OF_OP.get(op)
            ops = list(ins.operands)
            if kind is not None and kind in maps:
                for k, v in enumerate(ops):
                    if isinstance(v, pikepdf.Name) and str(v) in maps[kind]:
                        ops[k] = pikepdf.Name(maps[kind][str(v)])
                out.append(CSI(ops, ins.operator))
            else:
                out.append(ins)
    finally:
        clip.close()
    page.res = corel._page_resources(page.page.obj)
    n = len(page.instrs)
    scan = Scan(page.instrs, [n])
    if not scan.ok[n]:
        raise Refused("am Ende der Seite ist kein freier Platz")
    inv = objsel._inv(scan.states[n].ctm)
    wrap = [CSI([], OP("q")), _mat_ins(inv)] + out + [CSI([], OP("Q"))]
    if scan.clip[n] is not None:
        raise Refused("am Ende der Seite ist eine Beschneidung aktiv")
    new = page.instrs + wrap
    objs = page.walk(new)
    k = len(objs) - len(page.objs)
    if k <= 0:
        raise Refused("nichts eingefügt")
    page.write(new)
    return {"delete": [], "partial": [], "hidden": 0, "front": 0}, list(range(len(page.objs), len(objs)))


# ---------------------------------------------------------------------------------------------------------------------
# Formen (Punkt 151)
# ---------------------------------------------------------------------------------------------------------------------
WELD, TRIM, INTERSECT, EXCLUDE, FRONT_MINUS, BACK_MINUS, DIVIDE = (
    "weld", "trim", "intersect", "exclude", "front_minus", "back_minus", "divide")
OP_NAMES = {WELD: "Verschmelzen", TRIM: "Zuschneiden", INTERSECT: "Schnittmenge", EXCLUDE: "Ausschließen",
            FRONT_MINUS: "Vorne minus hinten", BACK_MINUS: "Hinten minus vorne", DIVIDE: "Aufteilen"}
MIN_AREA = 0.01                     # pt²: kleinere Reste entfallen


def area_of(o):
    """Fläche eines Objekts für die Formen: Fläche (bei Fläche+Kontur nur die Fläche), Kontur samt Linienbreite."""
    if o.kind == "both" and o.fgeom is not None:
        return o.fgeom, False
    return o.geom, o.kind == "stroke"


def _clean(g):
    from shapely.geometry import MultiPolygon, Polygon
    if g is None or g.is_empty:
        return None
    try:
        if not g.is_valid:
            g = g.buffer(0)
    except Exception:
        pass
    polys = [p for p in getattr(g, "geoms", [g]) if isinstance(p, Polygon) and p.area >= MIN_AREA]
    if not polys:
        return None
    return polys[0] if len(polys) == 1 else MultiPolygon(polys)


def boolean_geoms(op, geoms, gap=0.0):
    """Ergebnis der Operation für Flächen in Stapelreihenfolge (unten → oben). Rückgabe: [(Fläche, Index der Fläche,
    deren Farbe gilt)] – bei DIVIDE eines je Stück. gap (pt, nur WELD, seit 1.15.10 Punkt 236): Fugen bis zu dieser
    Breite zwischen aneinanderstoßenden Flächen schließen (z. B. QR-Code-Module mit Rundungsfugen)."""
    from shapely.ops import unary_union, polygonize
    gs = [g for g in geoms]
    n = len(gs)
    if op == WELD:
        if gap and gap > 0:
            r = gap / 2.0
            u = unary_union([g.buffer(r, join_style=2, mitre_limit=10.0) for g in gs])
            u = u.buffer(-r, join_style=2, mitre_limit=10.0)
            return [(_clean(unary_union([u] + gs)), n - 1)]
        return [(_clean(unary_union(gs)), n - 1)]
    if op in (TRIM, BACK_MINUS):
        return [(_clean(gs[0].difference(unary_union(gs[1:]))), 0)]
    if op == FRONT_MINUS:
        return [(_clean(gs[-1].difference(unary_union(gs[:-1]))), n - 1)]
    if op == INTERSECT:
        g = gs[0]
        for h in gs[1:]:
            g = g.intersection(h)
        return [(_clean(g), n - 1)]
    if op == EXCLUDE:
        g = gs[0]
        for h in gs[1:]:
            g = g.symmetric_difference(h)
        return [(_clean(g), n - 1)]
    if op == DIVIDE:
        lines = unary_union([g.boundary for g in gs])
        out = []
        for face in polygonize(lines):
            if face.area < MIN_AREA:
                continue
            pt = face.representative_point()
            top = None
            for k in range(n - 1, -1, -1):
                try:
                    if gs[k].buffer(1e-6).contains(pt):
                        top = k
                        break
                except Exception:
                    continue
            if top is not None:
                out.append((face, top))
        # gleiche Farbe, aneinandergrenzend: Stücke eines Objekts nicht unnötig zerteilen
        merged = {}
        for face, k in out:
            merged.setdefault(k, []).append(face)
        res = []
        for k, faces in merged.items():
            u = _clean(unary_union(faces))
            if u is None:
                continue
            for p in getattr(u, "geoms", [u]):
                res.append((p, k))
        return res
    raise ValueError(op)


def shapes(page, idxs, op, keep=False, gap=0.0):
    """Boolesche Operation auf markierten Flächen/Konturen. keep: Ausgangsobjekte bleiben (bei Zuschneiden bleiben
    die schneidenden Objekte immer). Rückgabe: (Plan, neue Objektnummern, Anzahl Ergebnisflächen)."""
    objs = _check(page, idxs, SHAPEABLE)
    if len(objs) < 2 and not (op == WELD and gap and gap > 0 and objs):
        raise Refused("mindestens zwei Objekte nötig")     # Fugen schließen geht auch in EINEM Objekt (QR-Code)
    geoms, stroke = [], []
    for o in objs:
        g, s = area_of(o)
        if g is None or g.is_empty:
            raise Refused("Objekt ohne Fläche")
        geoms.append(g)
        stroke.append(s)
    res = [(g, k) for g, k in boolean_geoms(op, geoms, gap) if g is not None and not g.is_empty]
    if not res:
        raise Refused("das Ergebnis ist leer (keine Überlappung)")
    ref = objs[0] if op in (TRIM, BACK_MINUS) else objs[-1]
    if op == TRIM:
        drop = [objs[0]]                             # das unterste wird ersetzt, die oberen bleiben
    elif keep:
        drop = []
    else:
        drop = list(objs)
    union_res = _union([g for g, _k in res])
    scan0 = Scan(page.instrs)
    if ref in drop:
        dest = ref.span[0] if scan0.free(ref.span[0], union_res) else scan0.find(ref.span[1] + 1, union_res)
    else:
        dest = scan0.find(ref.span[1] + 1, union_res)
    if dest is None:
        raise Refused("keine freie Stelle für das Ergebnis (Beschneidung)")
    scan = Scan(page.instrs, [o.span[0] for o in objs] + [dest])
    blocks = []
    for n, (g, k) in enumerate(res):
        ops, nsub = objsel.geom_ops(g, fill=True, smooth=True)
        if not nsub:
            continue
        src = objs[k]
        blocks.append((("neu", n), shape_block(page, scan.states[src.span[0]], scan.states[dest], ops,
                                               use_stroke=stroke[k])))
    if not blocks:
        raise Refused("das Ergebnis ist leer")
    removes = set()
    for o in drop:
        removes.update(range(o.span[0], o.span[1] + 1))
    out, seq = assemble(page, removes, {dest: blocks}, {})
    perm, new = _perm(page, out, seq)
    page.write(out)
    dele = sorted(o.idx for o in drop)
    pl = {"delete": dele, "partial": [], "perm": perm, "hidden": 0, "front": 0}
    return pl, new, len(blocks)


# ---------------------------------------------------------------------------------------------------------------------
# Knoten (Punkt 148 Stufe 2/3)
# ---------------------------------------------------------------------------------------------------------------------
# Teilpfad = {"closed": bool, "nodes": [[x, y, cin, cout, typ]]} mit cin/cout = (x, y) oder None (gerade Strecke),
# typ "corner" | "smooth" | "sym". Das Segment von Knoten k nach k+1 ist eine Kurve, wenn cout(k) oder cin(k+1) gesetzt
# ist (fehlende Seite = Knoten selbst).
def _node(x, y):
    return [float(x), float(y), None, None, "corner"]


def subpaths_from_ops(ops, tf=None):
    """Pfadbefehle (m l c v y re h) → Teilpfade; tf(x, y) rechnet die Punkte um (z. B. CTM)."""
    tf = tf or (lambda x, y: (x, y))
    subs, cur = [], None

    def close_cur(closed):
        nonlocal cur
        if cur and cur["nodes"]:
            ns = cur["nodes"]
            if closed and len(ns) > 1 and math.hypot(ns[0][0] - ns[-1][0], ns[0][1] - ns[-1][1]) < 1e-6:
                ns[0][2] = ns[-1][2]                   # letzter Knoten = erster: Griff übernehmen
                ns.pop()
            cur["closed"] = closed
            subs.append(cur)
        cur = None
    for ins in ops:
        if not isinstance(ins, pikepdf.ContentStreamInstruction):
            continue
        op = str(ins.operator)
        try:
            v = [float(x) for x in ins.operands]
        except Exception:
            continue
        if op == "m":
            close_cur(False)
            cur = {"closed": False, "nodes": [_node(*tf(v[0], v[1]))]}
        elif op == "l" and cur is not None:
            cur["nodes"].append(_node(*tf(v[0], v[1])))
        elif op in ("c", "v", "y") and cur is not None:
            last = cur["nodes"][-1]
            if op == "c":
                c1, c2, e = tf(v[0], v[1]), tf(v[2], v[3]), tf(v[4], v[5])
            elif op == "v":
                c1, c2, e = (last[0], last[1]), tf(v[0], v[1]), tf(v[2], v[3])
            else:
                c1, c2, e = tf(v[0], v[1]), tf(v[2], v[3]), tf(v[2], v[3])
            last[3] = c1
            nd = _node(*e)
            nd[2] = c2
            cur["nodes"].append(nd)
        elif op == "h":
            close_cur(True)
        elif op == "re":
            close_cur(False)
            x, y, w, h = v
            cur = {"closed": True, "nodes": [_node(*tf(x, y)), _node(*tf(x + w, y)), _node(*tf(x + w, y + h)),
                                             _node(*tf(x, y + h))]}
            close_cur(True)
    close_cur(False)
    out = [s for s in subs if s["nodes"]]
    for s in out:
        classify(s)
    return out


def classify(sub):
    """Knotenart aus den Griffen bestimmen: glatt, wenn beide Griffe auf einer Linie liegen."""
    for nd in sub["nodes"]:
        ci, co = nd[2], nd[3]
        if ci is None or co is None:
            nd[4] = "corner"
            continue
        a = (ci[0] - nd[0], ci[1] - nd[1])
        b = (co[0] - nd[0], co[1] - nd[1])
        la, lb = math.hypot(*a), math.hypot(*b)
        if la < 1e-6 or lb < 1e-6:
            nd[4] = "corner"
            continue
        cos = (a[0] * b[0] + a[1] * b[1]) / (la * lb)
        if cos < -0.995:
            nd[4] = "sym" if abs(la - lb) < 0.02 * max(la, lb) else "smooth"
        else:
            nd[4] = "corner"


def segments(sub):
    """[(k, p0, c1, c2, p1, ist_kurve)] für alle Segmente des Teilpfads."""
    ns = sub["nodes"]
    n = len(ns)
    out = []
    last = n if sub["closed"] else n - 1
    for k in range(last):
        a, b = ns[k], ns[(k + 1) % n]
        p0, p1 = (a[0], a[1]), (b[0], b[1])
        c1 = a[3] if a[3] is not None else None
        c2 = b[2] if b[2] is not None else None
        curve = c1 is not None or c2 is not None
        out.append((k, p0, c1 or p0, c2 or p1, p1, curve))
    return out


def bez_point(p0, c1, c2, p1, t):
    mt = 1.0 - t
    return (mt ** 3 * p0[0] + 3 * mt * mt * t * c1[0] + 3 * mt * t * t * c2[0] + t ** 3 * p1[0],
            mt ** 3 * p0[1] + 3 * mt * mt * t * c1[1] + 3 * mt * t * t * c2[1] + t ** 3 * p1[1])


def flatten(sub, tol=0.05):
    """Punkte des Teilpfads (Kurven aufgelöst)."""
    ns = sub["nodes"]
    if not ns:
        return []
    pts = [(ns[0][0], ns[0][1])]
    for _k, p0, c1, c2, p1, curve in segments(sub):
        if curve:
            pts.extend(corel._flatten_cubic(p0, c1, c2, p1, tol))
        else:
            pts.append(p1)
    if sub["closed"] and len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-9:
        pts.pop()
    return pts


def split_segment(sub, k, t):
    """Segment k bei t teilen (de Casteljau): neuer Knoten hinter k. Rückgabe: Index des neuen Knotens."""
    ns = sub["nodes"]
    n = len(ns)
    a, b = ns[k], ns[(k + 1) % n]
    p0, p1 = (a[0], a[1]), (b[0], b[1])
    if a[3] is None and b[2] is None:
        x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
        ns.insert(k + 1, _node(x, y))
        return k + 1
    c1 = a[3] or p0
    c2 = b[2] or p1

    def lerp(u, v):
        return (u[0] + (v[0] - u[0]) * t, u[1] + (v[1] - u[1]) * t)
    q0, q1, q2 = lerp(p0, c1), lerp(c1, c2), lerp(c2, p1)
    r0, r1 = lerp(q0, q1), lerp(q1, q2)
    s = lerp(r0, r1)
    a[3] = q0
    b[2] = q2
    nd = [s[0], s[1], r0, r1, "smooth"]
    ns.insert(k + 1, nd)
    return k + 1


def nearest_on(sub, x, y, steps=24, max_d=None):
    """(Abstand, Segment k, t, Punkt) des nächsten Punkts auf dem Teilpfad. max_d: Segmente, deren Kontrollpunkt-
    Hülle weiter als max_d entfernt ist, werden übersprungen (schnelle Vorauswahl, seit 1.15.0)."""
    best = None
    for k, p0, c1, c2, p1, curve in segments(sub):
        if max_d is not None:
            lim = max_d if best is None else min(max_d, best[0])
            if x < min(p0[0], c1[0], c2[0], p1[0]) - lim or x > max(p0[0], c1[0], c2[0], p1[0]) + lim or \
                    y < min(p0[1], c1[1], c2[1], p1[1]) - lim or y > max(p0[1], c1[1], c2[1], p1[1]) + lim:
                continue
        if curve:
            prev = p0
            for i in range(1, steps + 1):
                t1 = i / steps
                q = bez_point(p0, c1, c2, p1, t1)
                d, tt, pt = _seg_dist(prev, q, x, y)
                tg = (i - 1 + tt) / steps
                if best is None or d < best[0]:
                    best = (d, k, tg, pt)
                prev = q
        else:
            d, tt, pt = _seg_dist(p0, p1, x, y)
            if best is None or d < best[0]:
                best = (d, k, tt, pt)
    return best


def _seg_dist(a, b, x, y):
    dx, dy = b[0] - a[0], b[1] - a[1]
    ll = dx * dx + dy * dy
    t = 0.0 if ll <= 1e-12 else max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / ll))
    px, py = a[0] + t * dx, a[1] + t * dy
    return math.hypot(x - px, y - py), t, (px, py)


def to_ops(subs, tf=None, closed_all=False):
    """Teilpfade → Pfadbefehle (m l c h); tf rechnet die Punkte um (z. B. in den Objektraum)."""
    tf = tf or (lambda x, y: (x, y))
    out = []
    for s in subs:
        ns = s["nodes"]
        if len(ns) < 2:
            continue
        closed = s["closed"] or closed_all
        x, y = tf(ns[0][0], ns[0][1])
        out.append(_ins([x, y], "m"))
        sub = dict(s, closed=closed)
        for _k, p0, c1, c2, p1, curve in segments(sub):
            if curve:
                a, b, c = tf(*c1), tf(*c2), tf(*p1)
                out.append(_ins([a[0], a[1], b[0], b[1], c[0], c[1]], "c"))
            else:
                if closed and _k == len(ns) - 1:
                    continue                      # letztes gerades Segment schließt h
                c = tf(*p1)
                out.append(_ins([c[0], c[1]], "l"))
        if closed:
            out.append(CSI([], OP("h")))
    return out


def _r(v):
    return round(float(v), 4)


def object_subpaths(page, i):
    """Teilpfade eines Objekts in PDF-Seitenkoordinaten (für den Knoteneditor) und die Daten zum Zurückschreiben."""
    o = page.obj(i)
    if o.kind not in SHAPEABLE:
        raise Refused("nur Flächen und Konturen haben Knoten")
    if o.span is None or o.span[2]:
        raise Refused("ein Pfad dient zugleich als Beschneidung – nicht bearbeitbar")
    a, b, _c = o.span
    ops = [ins for ins in page.instrs[a:b] if isinstance(ins, pikepdf.ContentStreamInstruction)
           and str(ins.operator) in PATH_OPS]
    m = o.ctm or [1, 0, 0, 1, 0, 0]
    subs = subpaths_from_ops(ops, lambda x, y: corel._tp(m, x, y))
    if not subs:
        raise Refused("Objekt ohne Pfad")
    for sub in subs:                     # Flächen sind ohnehin geschlossen; doppelter End-/Anfangsknoten entfällt
        ns = sub["nodes"]
        if sub["closed"] or len(ns) < 2:
            continue
        same = math.hypot(ns[0][0] - ns[-1][0], ns[0][1] - ns[-1][1]) < 1e-6
        if same and len(ns) > 2:
            ns[0][2] = ns[-1][2]
            ns.pop()
            sub["closed"] = True
        elif o.kind == "fill" and len(ns) > 2:
            sub["closed"] = True
        classify(sub)
    return subs


def _dest_near(page, o):
    """1.16.12: freie Stelle für Ersatzblöcke eines Objekts ohne Änderung der Stapelfolge – an Ort und Stelle, sonst
    zwischen dem vorigen und dem nächsten Objekt (z. B. vor/nach einer Ebenen-Markierung)."""
    a, b, _c = o.span
    scan = Scan(page.instrs)
    if scan.free(a, o.geom):
        return a
    prev_end = max((x.span[1] for x in page.objs if x.span is not None and x.span[1] < a), default=-1)
    nxt = min((x.span[0] for x in page.objs if x.span is not None and x.span[0] > b), default=scan.n)
    dest = scan.find(a, o.geom, forward=False, stop=prev_end + 1)
    if dest is None:
        dest = scan.find(b + 1, o.geom, stop=nxt)
    if dest is None:
        dest = scan.find(b + 1, o.geom)
    if dest is None:
        raise Refused("keine freie Stelle (Beschneidung)")
    return dest


_F2S = {"cs": "CS", "scn": "SCN", "sc": "SC", "g": "G", "rg": "RG", "k": "K"}


def open_body(page, o, st, ops):
    """1.16.12 (294): Befehle für offene Teilpfade einer Fläche – offene Kontur ohne Füllung. Fläche: Linie in der
    Füllfarbe als Haarlinie; Fläche+Kontur: die vorhandene Kontur bleibt (Farbe, Stärke)."""
    out = []
    if o.kind == "fill":
        for ins in st.fill:
            op = str(ins.operator)
            if op in _F2S:
                out.append(CSI(list(ins.operands), OP(_F2S[op])))
        out.append(CSI([0], OP("w")))
    return out + list(ops) + [CSI([], OP("S"))]


def _set_path_open(page, o, closed, opened):
    """Fläche mit offenen Teilpfaden (an Knoten getrennt): geschlossene Teilpfade bleiben das gefüllte Objekt, die
    offenen werden direkt darüber ein eigenes Konturobjekt ohne Füllung (gibt es keine geschlossenen, wird das Objekt
    selbst zur Kontur). Rückgabe: (Plan, neue Objektnummern)."""
    inv = objsel._inv(o.ctm or [1, 0, 0, 1, 0, 0])
    if inv is None:
        raise Refused("Matrix nicht umkehrbar")
    tf = lambda x, y: corel._tp(inv, x, y)     # noqa: E731
    a, b, _c = o.span
    paint = page.instrs[b]
    dest = _dest_near(page, o)
    scan = Scan(page.instrs, [a, b, dest])
    st_a, st_b, st_d = scan.states[a], scan.states[b], scan.states[dest]
    blocks, markers = [], {}
    if closed:
        blocks.append((("m", o.idx), block(page, o, st_a, st_d, body=to_ops(closed, tf) + [paint])))
        markers[("m", o.idx)] = o.idx
        blocks.append((("neu", 0), block(page, o, st_a, st_d, body=open_body(page, o, st_b, to_ops(opened, tf)))))
    else:
        blocks.append((("m", o.idx), block(page, o, st_a, st_d, body=open_body(page, o, st_b, to_ops(opened, tf)))))
        markers[("m", o.idx)] = o.idx
    out, seq = assemble(page, set(range(a, b + 1)), {dest: blocks}, markers)
    perm, new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [o.idx], "perm": perm, "hidden": 0, "front": 0}, new


def set_object_path(page, i, subs, ret_new=False):
    """Pfad des Objekts i durch die Teilpfade (PDF-Seitenkoordinaten) ersetzen. Rückgabe: Plan (ret_new: (Plan, neue
    Objektnummern))."""
    o = page.obj(i)
    a, b, clip = o.span
    if clip:
        raise Refused("ein Pfad dient zugleich als Beschneidung – nicht bearbeitbar")
    inv = objsel._inv(o.ctm or [1, 0, 0, 1, 0, 0])
    if inv is None:
        raise Refused("Matrix nicht umkehrbar")
    subs = [s for s in subs if len(s["nodes"]) >= 2]
    if not subs:
        raise Refused("kein Pfad übrig")
    if o.kind in ("fill", "both") and any(not s["closed"] for s in subs):     # 294: offen = ohne Füllung
        pl, new = _set_path_open(page, o, [s for s in subs if s["closed"]], [s for s in subs if not s["closed"]])
        return (pl, new) if ret_new else pl
    ops = to_ops(subs, lambda x, y: corel._tp(inv, x, y), closed_all=False)
    keep = [ins for ins in page.instrs[a:b] if not (isinstance(ins, pikepdf.ContentStreamInstruction)
                                                     and str(ins.operator) in PATH_OPS)]
    out = page.instrs[:a] + ops + keep + page.instrs[b:]
    objs = page.walk(out)
    if len(objs) != len(page.objs):
        raise Refused("Objektzahl hat sich geändert")
    page.write(out)
    pl = {"delete": [], "partial": [i], "hidden": 0, "front": 0}
    return (pl, []) if ret_new else pl


def remove_overlaps(page, idxs, smooth=True):
    """328 (seit 1.16.22): Überlappungen innerhalb der Flächen entfernen (wie „Verschmelzen“ in CorelDRAW auf ein
    Objekt) – jedes Objekt für sich, Farbe, Kontur, Grafikzustand und Lage im Stapel bleiben, nur der Pfad wird durch
    den Umriss der gefüllten Fläche ersetzt. Rückgabe (Plan, [geänderte Objekte], {Grund: Anzahl}) bzw. None."""
    done, skipped = [], {}
    todo = []
    for i in sorted(set(idxs)):
        o = page.obj(i)
        why = None
        if o.kind not in ("fill", "both"):
            why = "Kontur ohne Fläche" if o.kind == "stroke" else {"image": "Bild", "shade": "Verlauf",
                                                                    "text": "Text ohne Kurven"}.get(o.kind, o.kind)
        elif o.span is None:
            why = "ohne Position"
        elif o.span[2]:
            why = "Beschneidungspfad"
        elif not objsel.has_overlaps(o):
            why = "ohne Überlappung"
        if why:
            skipped[why] = skipped.get(why, 0) + 1
            continue
        todo.append(o)
    if not todo:
        return None, [], skipped
    instrs = list(page.instrs)
    for o in sorted(todo, key=lambda x: -x.span[0]):          # von hinten, damit die Positionen stimmen
        area, _st = area_of(o)
        g = _clean(area)
        inv = objsel._inv(o.ctm or [1, 0, 0, 1, 0, 0])
        if g is None or inv is None:
            skipped["nicht umrechenbar"] = skipped.get("nicht umrechenbar", 0) + 1
            continue
        ops, n = objsel.geom_ops(g, fill=True, smooth=smooth)
        ops = [x for x in ops if str(x.operator) in PATH_OPS]
        if not n or not ops:
            continue
        tops = []
        for x in ops:
            v = [float(a) for a in x.operands]
            w = []
            for k in range(0, len(v) - 1, 2):
                w += list(corel._tp(inv, v[k], v[k + 1]))
            tops.append(CSI([round(t, 4) for t in w], x.operator))
        a, b, _clip = o.span
        keep = [ins for ins in instrs[a:b] if not (isinstance(ins, pikepdf.ContentStreamInstruction)
                                                    and str(ins.operator) in PATH_OPS)]
        instrs = instrs[:a] + tops + keep + instrs[b:]
        done.append(o.idx)
    if not done:
        return None, [], skipped
    objs = page.walk(instrs)
    if len(objs) != len(page.objs):
        raise Refused("Objektzahl hat sich geändert")
    page.write(instrs)
    return {"delete": [], "partial": sorted(done), "hidden": 0, "front": 0}, sorted(done), skipped


def subpaths_geom(subs, evenodd=True):
    """Teilpfade → shapely-Fläche (geschlossen gedacht, gerade-ungerade)."""
    from shapely.geometry import Polygon
    g = None
    for s in subs:
        pts = flatten(dict(s, closed=True))
        if len(pts) < 3:
            continue
        try:
            p = Polygon(pts).buffer(0)
        except Exception:
            continue
        if p.is_empty:
            continue
        g = p if g is None else (g.symmetric_difference(p) if evenodd else g.union(p))
    return g


def fit_subpaths(geom):
    """shapely-Fläche → Teilpfade mit Bézierkurven (Kurvenanpassung wie bei den Schneidekonturen)."""
    from shapely.geometry.polygon import orient
    from . import cutprep
    subs = []
    for poly in getattr(geom, "geoms", [geom]):
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        poly = orient(poly, 1.0)
        for ring in [poly.exterior, *poly.interiors]:
            ops = cutprep._ring_ops(list(ring.coords), True)
            subs += subpaths_from_ops(ops)
    return subs


def subs_to_tuple(subs):
    """Teilpfade → hashbare Form (für die Beschreibung der Schneidekontur)."""
    out = []
    for s in subs:
        out.append((bool(s["closed"]), tuple((_r(n[0]), _r(n[1]),
                                               (_r(n[2][0]), _r(n[2][1])) if n[2] is not None else None,
                                               (_r(n[3][0]), _r(n[3][1])) if n[3] is not None else None,
                                               n[4]) for n in s["nodes"])))
    return tuple(out)


def subs_from_tuple(t):
    out = []
    for closed, nodes in t or ():
        out.append({"closed": bool(closed), "nodes": [[n[0], n[1], tuple(n[2]) if n[2] else None,
                                                        tuple(n[3]) if n[3] else None, n[4]] for n in nodes]})
    return out


def transform_subs(subs, f):
    """Alle Punkte und Griffe mit f(x, y) umrechnen (neue Liste)."""
    out = []
    for s in subs:
        ns = []
        for n in s["nodes"]:
            x, y = f(n[0], n[1])
            ns.append([x, y, f(*n[2]) if n[2] is not None else None, f(*n[3]) if n[3] is not None else None, n[4]])
        out.append({"closed": s["closed"], "nodes": ns})
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Ecken abrunden / Kerbe / Fase (Punkt 159)
# ---------------------------------------------------------------------------------------------------------------------
ROUND, SCALLOP, CHAMFER = "round", "scallop", "chamfer"
CORNER_NAMES = {ROUND: "Abrunden", SCALLOP: "Kerbe", CHAMFER: "Fase"}


def _unit(v):
    ln = math.hypot(v[0], v[1])
    return (v[0] / ln, v[1] / ln) if ln > 1e-12 else None


def _seg_len(p0, c1, c2, p1, curve):
    if not curve:
        return math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    pts = [p0] + corel._flatten_cubic(p0, c1, c2, p1, 0.05)
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def _t_at_dist(p0, c1, c2, p1, d, from_end=False):
    """Parameter t, bei dem der Abstand (Luftlinie) vom Anfang bzw. Ende gleich d ist (Bisektion)."""
    ref = p1 if from_end else p0
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        t = 1.0 - mid if from_end else mid
        q = bez_point(p0, c1, c2, p1, t)
        if math.hypot(q[0] - ref[0], q[1] - ref[1]) < d:
            lo = mid
        else:
            hi = mid
    m = (lo + hi) / 2
    return 1.0 - m if from_end else m


def corner_subs(subs, kind, r, which=None, min_turn=10.0):
    """Ecken ersetzen: kind ROUND (Bogen), SCALLOP (Kerbe, Bogen nach innen um die Ecke), CHAMFER (Fase); r = Radius
    bzw. Fasenlänge (gleiche Einheit wie die Koordinaten). which = {(Teilpfad, Knoten)} oder None = alle spitzen Ecken.
    Rückgabe: (neue Teilpfade, Anzahl bearbeitet, Anzahl begrenzt)."""
    import copy
    out = copy.deepcopy(subs)
    done = limited = 0
    for si, sub in enumerate(out):
        ns = sub["nodes"]
        n = len(ns)
        if n < 3 and not sub["closed"]:
            continue
        ks = [k for k in range(n) if (which is None or (si, k) in which)]
        for k in sorted(ks, reverse=True):
            n = len(ns)
            if not sub["closed"] and (k == 0 or k == n - 1):
                continue
            K = ns[k]
            P = ns[(k - 1) % n]
            N = ns[(k + 1) % n]
            if which is None and K[4] != "corner":
                continue
            kp = (K[0], K[1])
            c2 = K[2] or P[3] or (P[0], P[1])
            c1 = K[3] or N[2] or (N[0], N[1])
            tin = _unit((kp[0] - c2[0], kp[1] - c2[1]))
            tout = _unit((c1[0] - kp[0], c1[1] - kp[1]))
            if tin is None or tout is None:
                continue
            cosang = max(-1.0, min(1.0, tin[0] * tout[0] + tin[1] * tout[1]))
            turn = math.degrees(math.acos(cosang))          # Richtungswechsel
            if turn < min_turn or turn > 179.0:
                continue
            theta = math.pi - math.radians(turn)            # Innenwinkel
            if kind == ROUND:
                d = r / math.tan(theta / 2.0)
            else:
                d = r
            # verfügbare Länge der Nachbarsegmente
            inc_curve = P[3] is not None or K[2] is not None
            out_curve = K[3] is not None or N[2] is not None
            p_in = (P[0], P[1])
            l_in = _seg_len(p_in, P[3] or p_in, K[2] or kp, kp, inc_curve)
            l_out = _seg_len(kp, K[3] or kp, N[2] or (N[0], N[1]), (N[0], N[1]), out_curve)
            dmax = 0.49 * min(l_in, l_out)
            if d > dmax:
                d = dmax
                limited += 1
            if d <= 1e-6:
                continue
            # Punkt A auf dem eingehenden Segment
            if inc_curve:
                t = _t_at_dist(p_in, P[3] or p_in, K[2] or kp, kp, d, from_end=True)
                tmp = {"closed": False, "nodes": [list(P), list(K)]}
                split_segment(tmp, 0, t)
                A = tmp["nodes"][1]
                P[3] = tmp["nodes"][0][3]
                tin = _unit((A[0] - A[2][0], A[1] - A[2][1])) if A[2] else tin
            else:
                A = [kp[0] - tin[0] * d, kp[1] - tin[1] * d, None, None, "corner"]
            if out_curve:
                t = _t_at_dist(kp, K[3] or kp, N[2] or (N[0], N[1]), (N[0], N[1]), d, from_end=False)
                tmp = {"closed": False, "nodes": [list(K), list(N)]}
                split_segment(tmp, 0, t)
                B = tmp["nodes"][1]
                N[2] = tmp["nodes"][2][2]
                tout = _unit((B[3][0] - B[0], B[3][1] - B[1])) if B[3] else tout
            else:
                B = [kp[0] + tout[0] * d, kp[1] + tout[1] * d, None, None, "corner"]
            A = [A[0], A[1], A[2], None, "corner"]
            B = [B[0], B[1], None, B[3], "corner"]
            if kind == ROUND:
                rr = d * math.tan(theta / 2.0)
                phi = math.radians(turn)
                h = 4.0 / 3.0 * math.tan(phi / 4.0) * rr
                A[3] = (A[0] + tin[0] * h, A[1] + tin[1] * h)
                B[2] = (B[0] - tout[0] * h, B[1] - tout[1] * h)
            elif kind == SCALLOP:
                ang = theta                                    # Bogen um die Ecke mit Radius d
                h = 4.0 / 3.0 * math.tan(ang / 4.0) * d
                va = _unit((A[0] - kp[0], A[1] - kp[1]))
                vb = _unit((B[0] - kp[0], B[1] - kp[1]))
                if va is None or vb is None:
                    continue
                pa = (-va[1], va[0])
                if pa[0] * (B[0] - A[0]) + pa[1] * (B[1] - A[1]) < 0:
                    pa = (va[1], -va[0])
                pb = (-vb[1], vb[0])
                if pb[0] * (A[0] - B[0]) + pb[1] * (A[1] - B[1]) < 0:
                    pb = (vb[1], -vb[0])
                A[3] = (A[0] + pa[0] * h, A[1] + pa[1] * h)
                B[2] = (B[0] + pb[0] * h, B[1] + pb[1] * h)
            ns[k:k + 1] = [A, B]
            done += 1
        classify(sub)
    return out, done, limited


def object_corners(page, idxs, kind, r):
    """Alle spitzen Ecken der markierten Flächen/Konturen bearbeiten. Rückgabe: (Plan, Anzahl Ecken, begrenzt)."""
    objs = _check(page, idxs, SHAPEABLE)
    total = lim = 0
    for o in objs:
        page2_subs = object_subpaths(page, o.idx)
        new, n, li = corner_subs(page2_subs, kind, r)
        if not n:
            continue
        set_object_path(page, o.idx, new)
        page.instrs = list(pikepdf.parse_content_stream(page.page))
        page.objs = objsel._walk(page.instrs, page.res, page.media)
        page.paint_of = {oo.span[1]: oo.idx for oo in page.objs if oo.span is not None}
        total += n
        lim += li
    if not total:
        return None, 0, 0
    return {"delete": [], "partial": sorted(o.idx for o in objs), "hidden": 0, "front": 0}, total, lim


def object_subs_edit(page, idxs, fn):
    """Teilpfade der markierten Flächen/Konturen mit fn(subs) -> (neue Teilpfade, Anzahl) ändern (seit 1.14.0).
    Rückgabe: (Plan, Summe der Anzahlen) bzw. (None, 0)."""
    objs = _check(page, idxs, SHAPEABLE)
    total = 0
    done = []
    for o in objs:
        new, n = fn(object_subpaths(page, o.idx))
        if not n:
            continue
        set_object_path(page, o.idx, new)
        page.instrs = list(pikepdf.parse_content_stream(page.page))
        page.objs = objsel._walk(page.instrs, page.res, page.media)
        page.paint_of = {oo.span[1]: oo.idx for oo in page.objs if oo.span is not None}
        total += n
        done.append(o.idx)
    if not total:
        return None, 0
    return {"delete": [], "partial": sorted(done), "hidden": 0, "front": 0}, total


# ---------------------------------------------------------------------------------------------------------------------
# Kombination aufheben (Punkt 168)
# ---------------------------------------------------------------------------------------------------------------------
def group_subpaths(subs):
    """Teilpfade nach Außenform samt Löchern gruppieren (Verschachtelungstiefe gerade = Außenform, ungerade = Loch der
    kleinsten umgebenden Außenform). Offene Teilpfade (Konturen) bleiben einzeln. Rückgabe: [[Teilpfade]]."""
    from shapely.geometry import Polygon
    polys = []
    for i, s in enumerate(subs):
        pts = flatten(dict(s, closed=True))
        if not s["closed"] or len(pts) < 3:
            polys.append((i, None))
            continue
        try:
            p = Polygon(pts).buffer(0)
        except Exception:
            p = None
        polys.append((i, p if p is not None and not p.is_empty else None))
    depth = {}
    for i, p in polys:
        if p is None:
            continue
        rp = p.representative_point()
        depth[i] = sum(1 for j, q in polys if j != i and q is not None and q.area > p.area and q.contains(rp))
    groups = {}
    order = []
    for i, p in polys:
        if p is None or depth.get(i, 0) % 2 == 0:
            groups[i] = [i]
            order.append(i)
    for i, p in polys:
        if p is None or depth.get(i, 0) % 2 == 0:
            continue
        rp = p.representative_point()
        best = None
        for j in order:
            q = polys[j][1]
            if q is not None and q.area > p.area and q.contains(rp) and (best is None or q.area < polys[best][1].area):
                best = j
        if best is None:
            groups[i] = [i]
            order.append(i)
        else:
            groups[best].append(i)
    return [[subs[k] for k in groups[i]] for i in order]


def uncombine_object(page, i, subs, groups=None):
    """Objekt i durch je ein Objekt pro Teil (Außenform samt Löchern) ersetzen – Teilpfade in PDF-Seitenkoordinaten
    (aus dem Knoteneditor) bzw. fertige Gruppen von Teilpfaden. Rückgabe: (Plan, neue Objektnummern in der Reihenfolge
    der Gruppen)."""
    o = page.obj(i)
    if o.kind not in SHAPEABLE or o.span is None or o.span[2]:
        raise Refused("Objekt lässt sich nicht aufteilen")
    if groups is None:
        groups = group_subpaths([s for s in subs if len(s["nodes"]) >= 2])
    else:
        groups = [[s for s in g if len(s["nodes"]) >= 2] for g in groups]
        groups = [g for g in groups if g]
    if len(groups) < 2:
        raise Refused("nur ein Teil – nichts aufzuheben")
    inv = objsel._inv(o.ctm or [1, 0, 0, 1, 0, 0])
    if inv is None:
        raise Refused("Matrix nicht umkehrbar")
    a, b, _c = o.span
    paint = page.instrs[b]
    dest = _dest_near(page, o)
    scan = Scan(page.instrs, [a, b, dest])
    blocks = []
    for n, g in enumerate(groups):
        ops = to_ops(g, lambda x, y: corel._tp(inv, x, y))
        if o.kind in ("fill", "both") and all(not s["closed"] for s in g):    # 294: offene Kontur ohne Füllung
            body = open_body(page, o, scan.states[b], ops)
        else:
            body = ops + [paint]
        blocks.append((("neu", n), block(page, o, scan.states[a], scan.states[dest], body=body)))
    out, seq = assemble(page, set(range(a, b + 1)), {dest: blocks}, {})
    perm, new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [i], "partial": [], "perm": perm, "hidden": 0, "front": 0}, new


def piece_groups(subs, flags):
    """319: Teilpfade nach dem Trennen an zwei Knoten aufteilen – die markierten Stücke (flags) werden je ein eigenes
    Teil samt den Teilpfaden, die ganz in ihnen liegen (Löcher bleiben Löcher), der Rest bleibt ein Teil.
    Rückgabe (Gruppen [Rest?, Stück …], Rest vorhanden?) oder (None, False), wenn es nichts zu lösen gibt."""
    from shapely.geometry import Polygon
    idx = [k for k, s in enumerate(subs) if len(s["nodes"]) >= 2]
    pieces = [k for k in idx if flags[k] and subs[k]["closed"]]
    if not pieces:
        return None, False

    def poly(s):
        pts = flatten(dict(s, closed=True))
        if len(pts) < 3:
            return None
        try:
            p = Polygon(pts).buffer(0)
        except Exception:
            return None
        return None if p.is_empty else p
    pp = {k: poly(subs[k]) for k in pieces}
    own = {k: [] for k in pieces}
    rest = []
    for k in idx:
        if k in pp:
            continue
        g = poly(subs[k]) if subs[k]["closed"] else None
        hit = None
        if g is not None:
            for p in pieces:
                q = pp[p]
                if q is not None and q.area > g.area and q.buffer(1e-6).contains(g):
                    if hit is None or q.area < pp[hit].area:
                        hit = p
        (own[hit] if hit is not None else rest).append(subs[k])
    groups = ([rest] if rest else []) + [[subs[p]] + own[p] for p in pieces]
    if len(groups) < 2:
        return None, False
    return groups, bool(rest)


def split_pieces(page, i, subs, flags):
    """319: Objekt i nach dem Trennen an zwei Knoten in Rest und eigene Stücke aufteilen. Plan mit „split“ (Zuweisungen,
    Sperren auf alle Teile) und „split_groups“ (Gruppe nur für den Rest). Rückgabe (Plan, [Rest?, Stücke …], Rest?)."""
    groups, has_rest = piece_groups(subs, flags)
    if groups is None:
        raise Refused("keine getrennten Stücke")
    pl, new = uncombine_object(page, i, None, groups=groups)
    pl = dict(pl)
    pl["split"] = {i: list(new)}
    pl["split_groups"] = {i: list(new[:1]) if has_rest else []}
    return pl, list(new), has_rest


def stack_subpaths(subs):
    """318: Teilpfade einzeln für „Kombination aufheben“ wie CorelDRAW – Reihenfolge so, dass umgebende Formen unten und
    enthaltene (Löcher, Punzen, Inseln) darüber liegen; gleiche Tiefe in der Reihenfolge des Pfads."""
    from shapely.geometry import Polygon
    subs = [s for s in subs if len(s["nodes"]) >= 2]
    polys = []
    for s in subs:
        p = None
        pts = flatten(dict(s, closed=True))
        if len(pts) >= 3:
            try:
                p = Polygon(pts).buffer(0)
                if p.is_empty:
                    p = None
            except Exception:
                p = None
        polys.append(p)
    depth = []
    for k, p in enumerate(polys):
        if p is None:
            depth.append(0)
            continue
        rp = p.representative_point()
        depth.append(sum(1 for j, q in enumerate(polys) if j != k and q is not None and q.area > p.area
                         and q.contains(rp)))
    order = sorted(range(len(subs)), key=lambda k: (depth[k], k))
    return [[subs[k]] for k in order]


def break_apart(page, idxs):
    """318: markierte Objekte echt trennen (Strg+K wie CorelDRAW) – jeder Teilpfad wird ein eigenes Objekt mit Farbe,
    Kontur, Füllregel und Grafikzustand des Objekts; Löcher liegen als volle Flächen über ihren Außenformen. Strg+L
    kombiniert sie wieder (die Füllregel kommt mit, die Löcher entstehen wieder). Rückgabe: (Plan mit „split“ =
    {altes Objekt: [neue Objekte]}, {altes Objekt: [neue Objekte]})."""
    objs = _check(page, idxs, SHAPEABLE)
    m = {o.idx: o.idx for o in page.objs}
    split = {}
    cur, done = page, None
    for o in sorted(objs, key=lambda x: -x.idx):
        ci = m[o.idx]
        groups = stack_subpaths(object_subpaths(cur, ci))
        if len(groups) < 2:
            continue
        pl, new = uncombine_object(cur, ci, None, groups=groups)
        p = pl["perm"]
        m = {a: p[c] for a, c in m.items() if c in p}
        split = {a: [p[c] for c in lst] for a, lst in split.items()}
        split[o.idx] = list(new)
        done = cur
        cur = cur.reload()
    if not split:
        raise Refused("nur ein Teilpfad – nichts zu trennen")
    if done is not page:
        page._written, page._out_walk = done._written, done._out_walk
    return {"delete": [], "partial": [], "perm": m, "split": split, "hidden": 0, "front": 0}, split


def detach_parts(page, i, sel_parts):
    """Teile eines Objekts, die nur in der Auswahl getrennt sind („Kombination aufheben“, Strg+K), als eigene Objekte
    herauslösen (seit 1.13.2, Punkt 170): sel_parts = Liste von Teilnummer-Mengen (je Auswahl-Element). Der Rest bleibt
    ein Objekt. Rückgabe: (Plan, neue Objektnummern der Auswahl-Elemente in der Reihenfolge von sel_parts)."""
    o = page.obj(i)
    objsel.parts(o)
    subs = object_subpaths(page, i)
    if len(subs) != len(o.subs or ()):
        raise Refused("Teilpfade nicht eindeutig zuzuordnen")
    used, groups = set(), []
    for ks in sel_parts:
        js = sorted({o.part_sub[k] for k in ks if 0 <= k < len(o.part_sub) and o.part_sub[k] is not None})
        used |= set(js)
        groups.append([subs[j] for j in js])
    rest = [subs[j] for j in range(len(subs)) if j not in used]
    if not any(len(s["nodes"]) >= 2 for s in rest):
        rest = []
    allg = ([rest] if rest else []) + groups
    if len(allg) < 2:
        return {"delete": [], "partial": [], "hidden": 0, "front": 0}, [i] * len(groups)
    pl, new = uncombine_object(page, i, None, groups=allg)
    return pl, new[len(new) - len(groups):]


# ---------------------------------------------------------------------------------------------------------------------
# Umriss zuweisen / Kontur in Fläche umwandeln (seit 1.14.0, Punkt 179)
# ---------------------------------------------------------------------------------------------------------------------
TO_FILL_PAINT = {"B": "f", "B*": "f*", "b": "f", "b*": "f*"}
TO_BOTH_PAINT = {"f": "B", "F": "B", "f*": "B*", "S": "S", "s": "s", "B": "B", "B*": "B*", "b": "b", "b*": "b*"}
JOINS = {"mitre": 0, "round": 1, "bevel": 2}
CAPS = {"butt": 0, "round": 1, "square": 2}


def set_outline(page, idxs, lw_pt, color=None, join="mitre", cap="butt"):
    """Umriss der markierten Flächen/Konturen setzen bzw. ändern: lw_pt Linienbreite in pt (Seitenkoordinaten),
    color (siehe _color_ops) bzw. None = Konturfarbe bleibt (bei Flächen ohne Kontur Schwarz). lw_pt None = Umriss
    entfernen (nur bei Fläche+Kontur). Rückgabe: (Plan, Anzahl)."""
    objs = _check(page, idxs, SHAPEABLE)
    scan = Scan(page.instrs, [o.span[0] for o in objs])
    removes, inserts = set(), {}
    done = []
    for o in objs:
        paint = page.instrs[o.span[1]]
        op = str(paint.operator)
        st = scan.states[o.span[0]]
        path = _obj_instrs(page, o)[:-1]
        if lw_pt is None:
            if op not in TO_FILL_PAINT:
                continue
            body = path + [CSI([], OP(TO_FILL_PAINT[op]))]
        else:
            if op not in TO_BOTH_PAINT:
                continue
            sc = mat_scale(st.ctm) or 1.0
            setup = [_ins([float(lw_pt) / sc], "w"), _ins([JOINS.get(join, 0)], "j"), _ins([CAPS.get(cap, 0)], "J"),
                     CSI([pikepdf.Array([]), 0], OP("d"))]
            if color is not None:
                setup += _color_ops(page, color, stroke=True)
            elif op in ("f", "F", "f*"):
                setup += [_ins([0.0, 0.0, 0.0, 1.0], "K")]
            body = setup + path + [CSI([], OP(TO_BOTH_PAINT[op]))]
        removes.update(range(o.span[0], o.span[1] + 1))
        inserts.setdefault(o.span[0], []).append((("m", o.idx), block(page, o, st, scan.states[o.span[0]], body=body)))
        done.append(o)
    if not done:
        return None, 0
    markers = {("m", o.idx): o.idx for o in done}
    out, seq = assemble(page, removes, inserts, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, len(done)


def outline_to_fill(page, idxs):
    """Kontur der markierten Objekte in eine Fläche in der Konturfarbe umwandeln (Linie → gefülltes Band): reine
    Konturen werden ersetzt, bei Fläche+Kontur bleibt die Fläche und das Band kommt direkt darüber.
    Rückgabe: (Plan, neue Objektnummern, Anzahl)."""
    objs = [o for o in _check(page, idxs, SHAPEABLE) if o.kind in ("stroke", "both")]
    if not objs:
        raise Refused("keine Kontur unter den markierten Objekten")
    instrs = list(page.instrs)
    scan0 = Scan(instrs)
    plan = []
    for o in objs:
        band = o.sgeom if o.kind == "both" and o.sgeom is not None else o.geom
        if band is None or band.is_empty:
            continue
        p = scan0.find(o.span[1] + 1, band)
        if p is None:
            raise Refused("keine freie Stelle für die Fläche (Beschneidung)")
        plan.append((o, band, p))
    if not plan:
        raise Refused("Kontur ohne Fläche (Haarlinie?)")
    scan = Scan(instrs, [o.span[0] for o, _b, _p in plan] + [p for _o, _b, p in plan])
    removes, inserts = set(), {}
    for n, (o, band, p) in enumerate(plan):
        ops, nsub = objsel.geom_ops(band, fill=True, smooth=False)
        if not nsub:
            continue
        inserts.setdefault(p, []).append((("neu", n), shape_block(page, scan.states[o.span[0]], scan.states[p], ops,
                                                                  use_stroke=True)))
        if o.kind == "stroke":
            removes.update(range(o.span[0], o.span[1] + 1))
        else:                                               # Fläche bleibt, nur ohne Kontur
            paint = page.instrs[o.span[1]]
            nop = TO_FILL_PAINT.get(str(paint.operator))
            if nop:
                page.instrs[o.span[1]] = CSI([], OP(nop))
    try:
        out, seq = assemble(page, removes, inserts, {})
    finally:
        page.instrs = instrs
    perm, new = _perm(page, out, seq)
    page.write(out)
    dele = sorted(o.idx for o, _b, _p in plan if o.kind == "stroke")
    return {"delete": dele, "partial": [], "perm": perm, "hidden": 0, "front": 0}, new, len(new)


COLOR_AREAS_NAME = "In Farbflächen umwandeln"


def to_color_areas(page, idxs):
    """Formen › „In Farbflächen umwandeln“ (Punkt 240, seit 1.15.12): in einem Schritt
    1. Linien in Objekte (Konturen → Bänder in der Konturfarbe), 2. weiße Flächen aus den darunterliegenden Teilen
    ausstanzen (Weiß entfällt; die Spotfarbe „Weiß“ zählt nicht als Weiß), 3. gleichfarbige Teile verschmelzen –
    je Farbe EIN Objekt. Wie bei der CorelDRAW-Aufbereitung (corel._weld_groups): wo ein Teil durch das Verschmelzen
    über ein ursprünglich darüberliegendes Objekt käme, wird es um dieses beschnitten; das Aussehen bleibt gleich.
    Rückgabe: (Plan, neue Objektnummern, {"colors", "white", "before"})."""
    from shapely.ops import unary_union
    from . import cutprep
    objs = _check(page, idxs, SHAPEABLE)
    pieces = []                                     # dicts für corel._weld_groups (Zeichenreihenfolge)
    for o in objs:
        if (o.fa if o.fa is not None else 1.0) < 0.999 or (o.sa if o.sa is not None else 1.0) < 0.999:
            raise Refused("transparente Objekte (Deckkraft unter 100 %) lassen sich nicht verschmelzen")
        if o.kind in ("fill", "both"):
            g = o.fgeom if o.kind == "both" and o.fgeom is not None else o.geom
            if g is not None and not g.is_empty and o.fcol is not None:
                pieces.append({"geom": g, "key": tuple(o.fcol), "ops": (o, False)})
        if o.kind in ("stroke", "both"):
            g = o.sgeom if o.kind == "both" and o.sgeom is not None else o.geom
            if g is not None and not g.is_empty and o.scol is not None:
                pieces.append({"geom": g, "key": tuple(o.scol), "ops": (o, True)})
    if not pieces:
        raise Refused("keine Fläche unter den markierten Objekten")
    for pc in pieces:
        try:
            if not pc["geom"].is_valid:
                pc["geom"] = pc["geom"].buffer(0)
        except Exception:
            pass
    before = len(pieces)
    # Weiß ausstanzen und weglassen
    n_white, keep = 0, []
    for pc in pieces:
        k = pc["key"]
        if len(k) >= 2 and cutprep._is_white(k[:2]):
            w = pc["geom"]
            for q in keep:
                if q["geom"].intersects(w):
                    q["geom"] = q["geom"].difference(w)
            n_white += 1
        else:
            keep.append(pc)
    pieces = [q for q in keep if not q["geom"].is_empty and q["geom"].area > 1e-6]
    if not pieces:
        raise Refused("nach dem Ausstanzen bleibt keine Fläche übrig (alles weiß?)")
    for q in pieces:                                # Schlüssel wie in corel: (Art, Werte) + Rest
        k = q["key"]
        q["key"] = (k[0], tuple(k[1])) + tuple(k[2:]) if len(k) >= 2 and isinstance(k[1], (tuple, list)) else (k, ())
    groups = [(ops, g) for ops, g, _n in corel._weld_groups(pieces, all_same=True) if g is not None and not g.is_empty]
    if not groups:
        raise Refused("das Ergebnis ist leer")
    union_res = unary_union([g for _o, g in groups])
    top = max(objs, key=lambda o: o.span[1])
    scan0 = Scan(page.instrs)
    dest = scan0.find(top.span[1] + 1, union_res)
    if dest is None:
        raise Refused("keine freie Stelle für das Ergebnis (Beschneidung)")
    scan = Scan(page.instrs, [o.span[0] for o in objs] + [dest])
    blocks = []
    for n, ((src, use_stroke), g) in enumerate(groups):
        ops, nsub = objsel.geom_ops(g, fill=True, smooth=True)
        if not nsub:
            continue
        blocks.append((("neu", n), shape_block(page, scan.states[src.span[0]], scan.states[dest], ops,
                                               use_stroke=use_stroke)))
    if not blocks:
        raise Refused("das Ergebnis ist leer")
    removes = set()
    for o in objs:
        removes.update(range(o.span[0], o.span[1] + 1))
    out, seq = assemble(page, removes, {dest: blocks}, {})
    perm, new = _perm(page, out, seq)
    page.write(out)
    pl = {"delete": sorted(o.idx for o in objs), "partial": [], "perm": perm, "hidden": 0, "front": 0}
    return pl, new, {"colors": len(blocks), "white": n_white, "before": before}


# ---------------------------------------------------------------------------
# Behälter wie PowerClip (Punkt 210 seit 1.15.4, beliebige Objekte als Inhalt seit 1.15.5 – Punkt 216)
# ---------------------------------------------------------------------------
BOX_GS, BOX_STROKE_GS = "/PVbox", "/PVboxS"


class _St0:
    ctm = [1, 0, 0, 1, 0, 0]
    mc = []
    replay = []


def _img_rect(o):
    """Bildrechteck (ohne Beschneidung) im Seitenraum: (x0, y0, x1, y1)."""
    m = o.ctm or [1, 0, 0, 1, 0, 0]
    pts = [corel._tp(m, x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _content_rect(objs):
    """Hüllrechteck der Inhalte (Bilder mit ihrem ganzen Bildrechteck)."""
    rs = []
    for o in objs:
        if o.kind == "image":
            rs.append(_img_rect(o))
        elif o.geom is not None and not o.geom.is_empty:
            rs.append(o.geom.bounds)
    if not rs:
        return None
    return min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)


def fit_matrix(img_rect, box_rect, how):
    """Matrix (Seitenraum), die den Inhalt im Behälter einpasst: fit = proportional ganz sichtbar, fill = Rahmen füllen,
    center = nur zentrieren, keep = nichts."""
    if how in (None, "keep") or img_rect is None or box_rect is None:
        return None
    ix0, iy0, ix1, iy1 = img_rect
    bx0, by0, bx1, by1 = box_rect
    iw, ih, bw, bh = ix1 - ix0, iy1 - iy0, bx1 - bx0, by1 - by0
    if iw <= 1e-9 or ih <= 1e-9 or bw <= 1e-9 or bh <= 1e-9:
        return None
    s = 1.0 if how == "center" else (min(bw / iw, bh / ih) if how == "fit" else max(bw / iw, bh / ih))
    icx, icy, bcx, bcy = (ix0 + ix1) / 2, (iy0 + iy1) / 2, (bx0 + bx1) / 2, (by0 + by1) / 2
    return [s, 0, 0, s, bcx - s * icx, bcy - s * icy]


def _is_box_gs(ins):
    return isinstance(ins, CSI) and str(ins.operator) == "gs" and ins.operands and str(ins.operands[0]) == BOX_GS


def _q_close(page, q0):
    """Index des Q, das das q bei q0 schließt, oder None."""
    depth = 0
    for p in range(q0, len(page.instrs)):
        ins = page.instrs[p]
        op = str(ins.operator) if isinstance(ins, CSI) else ""
        if op == "q":
            depth += 1
        elif op == "Q":
            depth -= 1
            if depth == 0:
                return p
    return None


def _boxed_state(page, o):
    """Ist Objekt o Inhalt eines Behälters (Behälterpfad im geltenden Zustand)?"""
    if o.span is None:
        return False
    st = Scan(page.instrs, [o.span[0]]).states[o.span[0]]
    return any(_is_box_gs(x) for x in st.replay)


def _box_group(page, obj, members=None):
    """Behältergruppe um ein Inhaltsobjekt: (Start-q, End-Q) in page.instrs oder None. Gesucht wird die äußerste
    umschließende q…Q-Gruppe, die einen Behälterpfad enthält und nur Inhalte malt (members: erlaubte Objektnummern;
    nach Verschieben oder Skalieren kann der neue Block in der alten Gruppe liegen)."""
    a = obj.span[0]
    allowed = set(members or ()) | {obj.idx}
    stack = []
    for p in range(a):
        ins = page.instrs[p]
        if not isinstance(ins, CSI):
            continue
        op = str(ins.operator)
        if op == "q":
            stack.append(p)
        elif op == "Q" and stack:
            stack.pop()
    for q0 in stack:                                  # von außen nach innen
        q1 = _q_close(page, q0)
        if q1 is None or q1 < obj.span[1]:
            continue
        if any(q0 < k < q1 and v not in allowed for k, v in page.paint_of.items()):
            continue
        if any(_is_box_gs(page.instrs[p]) for p in range(q0, a)):
            return q0, q1
    return None


def _is_box_stroke(page, o):
    if o.kind != "stroke" or o.span is None or o.span[2]:
        return False
    sc = Scan(page.instrs, [o.span[0]])
    return any(x.operands and str(x.operands[0]) == BOX_STROKE_GS for x in sc.states[o.span[0]].gsops)


def box_of(page, idx):
    """Liegt Objekt idx als Inhalt in einem Behälter? → Objekt oder None (Kontur-Kopien zählen nicht)."""
    o = page.obj(idx)
    if o.kind not in MOVABLE or o.span is None:
        return None
    return o if _boxed_state(page, o) else None


def boxed_many(page, idxs):
    """286: wie box_of für viele Objekte mit EINEM Durchlauf durch den Inhalt → Nummern der Behälter-Inhalte."""
    cand = []
    for i in idxs:
        try:
            o = page.obj(i)
        except Exception:
            continue
        if o.kind in MOVABLE and o.span is not None:
            cand.append(o)
    if not cand:
        return []
    sc = Scan(page.instrs, [o.span[0] for o in cand])
    return [o.idx for o in cand if any(_is_box_gs(x) for x in sc.states[o.span[0]].replay)]


def box_parts(page, idxs):
    """Behälter-Bestandteile unter den Objekten idxs (z. B. alle Elemente der Behältergruppe):
    (Inhalte, Kontur-Kopien, übrige Vektorobjekte = Behälter-Kandidaten)."""
    contents, strokes, rest = [], [], []
    for i in sorted({i for i in idxs if isinstance(i, int)}):
        if not 0 <= i < len(page.objs):
            continue
        o = page.objs[i]
        if _is_box_stroke(page, o):
            strokes.append(o)
        elif o.kind in MOVABLE and _boxed_state(page, o):
            contents.append(o)
        elif o.kind in SHAPEABLE:
            rest.append(o)
    return contents, strokes, rest


def _clip_group(page, items, subs, eo, geom, dest, fit, extra=None, removes=()):
    """Inhalte items gemeinsam mit dem Pfad subs (Seitenkoordinaten) beschnitten an Position dest einsetzen.
    extra: weitere Blöcke danach (z. B. Kontur-Kopie). Rückgabe (Plan, [neue Nummern der Inhalte], neue Objekte)."""
    scan = Scan(page.instrs, [o.span[0] for o in items] + [dest])
    st_dest = scan.states[dest]
    inv = objsel._inv(st_dest.ctm)
    if inv is None:
        raise Refused("Matrix am Zielort nicht umkehrbar")
    M = fit_matrix(_content_rect(items), geom.bounds, fit) if geom is not None else None
    page.mark_gs(BOX_GS)
    grp = [CSI([], OP("q")), _mat_ins(inv), CSI([pikepdf.Name(BOX_GS)], OP("gs"))]
    grp += to_ops(subs, closed_all=True)
    grp += [CSI([], OP("W*" if eo else "W")), CSI([], OP("n"))]
    blocks = []
    for k, o in enumerate(items):
        body = block(page, o, scan.states[o.span[0]], _St0, M=M)
        if k == 0:
            body = grp + body
        if k == len(items) - 1:
            body = body + [CSI([], OP("Q"))]
        blocks.append((("m", o.idx), body))
    blocks += list(extra or ())
    rem = set(removes)
    for o in items:
        rem |= set(range(o.span[0], o.span[1] + 1))
    out, seq = assemble(page, rem, {dest: blocks}, {("m", o.idx): o.idx for o in items})
    perm, new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, [perm[o.idx] for o in items], new


def _check_items(page, items, cont=None):
    for o in items:
        if o.kind not in MOVABLE:
            raise Refused("Inhalt: nur Flächen, Konturen, Bilder und Verläufe")
        if o.span is None or o.span[2]:
            raise Refused("ein Inhaltsobjekt dient zugleich als Beschneidung")
        if _boxed_state(page, o):
            raise Refused("ein Objekt liegt schon in einem Behälter – erst „Inhalt entnehmen“")


def clip_into(page, idxs, cont_idx, fit="keep", drop=False):
    """Objekte idxs in den Behälter cont_idx (Fläche/Kontur) legen: die Inhalte in ihrer Stapelreihenfolge, gemeinsam
    mit dem Pfad des Behälters beschnitten, direkt über dem Behälter; dessen Kontur als Kopie darüber (nicht bei
    Schneidekonturen). drop=True (215): die Behälterform entfällt, nur die Beschneidung bleibt.
    Rückgabe (Plan, [Behälter?, Inhalte …, Kontur?])."""
    if isinstance(idxs, int):
        idxs = [idxs]
    cont = page.obj(cont_idx)
    items = [page.obj(i) for i in sorted(set(idxs)) if i != cont_idx]
    if not items:
        raise Refused("kein Inhalt für den Behälter markiert")
    if cont.kind not in SHAPEABLE:
        raise Refused("Behälter muss eine Fläche oder Kontur sein")
    if cont.span is None or cont.span[2]:
        raise Refused("Behälter ohne feste Position im Inhalt")
    if _boxed_state(page, cont):
        raise Refused("ein Behälter in einem Behälter ist (noch) nicht möglich")
    _check_items(page, items)
    subs = object_subpaths(page, cont_idx)
    geom = cont.fgeom if cont.fgeom is not None else cont.geom
    if drop:
        dest = cont.span[0]                            # an die Stelle der Behälterform, die entfällt
        pl, res, _new = _clip_group(page, items, subs, cont.eo, geom, dest, fit,
                                    removes=range(cont.span[0], cont.span[1] + 1))
        return pl, res
    scan0 = Scan(page.instrs)
    dest = scan0.find(cont.span[1] + 1, geom, forward=True)
    if dest is None:
        raise Refused("über dem Behälter ist keine freie Stelle (Beschneidung)")
    extra = []
    if cont.kind in ("stroke", "both") and not objsel.is_cut_obj(cont):
        scan = Scan(page.instrs, [cont.span[0], dest])
        page.mark_gs(BOX_STROKE_GS)
        body = [CSI([pikepdf.Name(BOX_STROKE_GS)], OP("gs"))]
        for x in _obj_instrs(page, cont):
            op = str(x.operator)
            if op in PAINT_OPS:
                x = CSI([], OP("s" if op in ("b", "b*") else "S"))
            body.append(x)
        extra.append((("new", 0), block(page, cont, scan.states[cont.span[0]], scan.states[dest], body=body)))
    pl, res, new = _clip_group(page, items, subs, cont.eo, geom, dest, fit, extra)
    return pl, [pl["perm"][cont.idx]] + res + list(new)


def box_clip_subs(page, o):
    """Behälterpfad eines Inhaltsobjekts in Seitenkoordinaten: (Teilpfade, gerade-ungerade, Geometrie) oder None."""
    st = Scan(page.instrs, [o.span[0]]).states[o.span[0]]
    rp = st.replay
    k = next((n for n, x in enumerate(rp) if _is_box_gs(x)), None)
    if k is None:
        return None
    j = k + 1
    while j < len(rp) and str(rp[j].operator) not in ("W", "W*"):
        j += 1
    if j >= len(rp):
        return None
    m = [1.0, 0, 0, 1.0, 0, 0]
    for x in rp[:k]:
        if str(x.operator) == "cm":
            m = _mul6([float(v) for v in x.operands], m)
    ops = [x for x in rp[k + 1:j] if str(x.operator) in PATH_OPS]
    subs = subpaths_from_ops(ops, lambda x, y: corel._tp(m, x, y))
    if not subs:
        return None
    eo = str(rp[j].operator) == "W*"
    try:
        g = corel._obj_geometry({"kind": "fill", "subs": [flatten(dict(s_, closed=True)) for s_ in subs], "eo": eo})
    except Exception:
        g = None
    return subs, eo, g


def _mul6(a, b):
    """Matrixprodukt a × b (PDF-Reihenfolge: erst a, dann b)."""
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def _strip_box(rp):
    keep, k = [], 0
    while k < len(rp):
        if _is_box_gs(rp[k]):
            j = k + 1
            while j < len(rp) and str(rp[j].operator) != "n":
                j += 1
            k = j + 1
            continue
        keep.append(rp[k])
        k += 1
    return keep


def _box_seg(rp):
    """Behälterpfad im Zustandsverlauf: (k, j) = Index des /PVbox-gs und des „n“ danach, sonst None."""
    k = next((n for n, x in enumerate(rp) if _is_box_gs(x)), None)
    if k is None:
        return None
    j = k + 1
    while j < len(rp) and str(rp[j].operator) != "n":
        j += 1
    return (k, j) if j < len(rp) else None


def _ctm_of(rp, upto):
    """Matrix (Benutzer- → Seitenraum) nach den cm-Befehlen in rp[:upto]."""
    m = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    for x in rp[:upto]:
        if str(x.operator) == "cm":
            m = _mul6([float(v) for v in x.operands], m)
    return m


def _inside_block(page, o, st_obj, st_dest, M):
    """210 Stufe 2: Block für einen Behälterinhalt, der im Behälter verändert wird – die Matrix M (Seitenraum) wirkt
    erst nach dem Behälterpfad, der Rahmen bleibt stehen."""
    inv = objsel._inv(st_dest.ctm)
    if inv is None:
        raise Refused("Matrix am Zielort nicht umkehrbar")
    rp = compact_replay(st_obj.replay)
    seg = _box_seg(rp)
    if seg is None:
        return block(page, o, st_obj, st_dest, M=M)
    j = seg[1]
    C = _ctm_of(rp, j + 1)
    Ci = objsel._inv(C)
    if Ci is None:
        raise Refused("Matrix im Behälter nicht umkehrbar")
    X = _mul6(_mul6(C, M), Ci)                          # M im Seitenraum, ausgedrückt im Raum nach dem Pfad
    out = list(st_obj.mc)
    out.append(CSI([], OP("q")))
    out.append(_mat_ins(inv))
    out += _prelude(page)
    out += rp[:j + 1]
    if not is_identity(X):
        out.append(_mat_ins(X))
    out += rp[j + 1:]
    out += _obj_instrs(page, o)
    out.append(CSI([], OP("Q")))
    out += [CSI([], OP("EMC")) for _ in st_obj.mc]
    return out


def box_info(page, idx):
    """Behälterpfad und volles Inhaltsrechteck eines Inhaltsobjekts für die Anzeige beim Bearbeiten (Seitenraum):
    (Teilpfade als Punktlisten, Hüllform des Inhalts als Punktliste) oder None."""
    o = page.obj(idx)
    if o.span is None:
        return None
    c = box_clip_subs(page, o)
    if c is None:
        return None
    polys = [[(float(p[0]), float(p[1])) for p in flatten(dict(s_, closed=True))] for s_ in c[0]]
    if o.kind == "image" and o.ctm:
        m = o.ctm
        full = [corel._tp(m, x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    elif o.geom is not None and not o.geom.is_empty:
        x0, y0, x1, y1 = o.geom.bounds
        full = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    else:
        full = None
    return polys, full


def box_tree(page):
    """210 Stufe 2 (6): Behälter der Seite für den Objektmanager – [{"contents": [Nummern], "strokes": [Nummern]}]
    in Stapelreihenfolge. Ein Durchlauf über die Befehle, nur wenn die Seite Behälter enthält."""
    try:
        egs = page.page.obj.Resources.get("/ExtGState")
        if not isinstance(egs, pikepdf.Dictionary) or BOX_GS not in egs:
            return []
    except Exception:
        return []
    stack, groups, pend_s = [], {}, []
    for p, ins in enumerate(page.instrs):
        if not isinstance(ins, CSI):
            continue
        op = str(ins.operator)
        if op == "q":
            stack.append(p)
        elif op == "Q":
            if stack:
                stack.pop()
        elif op == "gs" and ins.operands:
            nm = str(ins.operands[0])
            if nm == BOX_GS and stack:
                groups.setdefault(stack[-1], None)
            elif nm == BOX_STROKE_GS:
                pend_s.append(p)
    out, last = [], -1
    for q0 in sorted(groups):
        q1 = _q_close(page, q0)
        if q1 is None or q0 < last:                    # Block eines Inhalts innerhalb der Behältergruppe
            continue
        last = q1
        cont = sorted(v for k, v in page.paint_of.items() if q0 < k < q1)
        if cont:
            out.append({"q": (q0, q1), "contents": cont, "strokes": []})
    paints = sorted(page.paint_of.items())
    for p in pend_s:
        nxt = next((v for k, v in paints if k > p), None)
        if nxt is None:
            continue
        best = None
        for b in out:                                  # Kontur-Kopie gehört zum Behälter direkt darunter
            if b["q"][1] < p and (best is None or b["q"][1] > best["q"][1]):
                best = b
        if best is not None and nxt not in best["strokes"]:
            best["strokes"].append(nxt)
    for b in out:
        b.pop("q", None)
    return out


# ---- fremde Bildrahmen (Canva, InDesign, Illustrator) als Behälter übernehmen ------------------------------------
def _clip_events(page, upto):
    """Beschneidungen, die an Position upto gelten: [(Pfadanfang, Index des W, innerstes q davor oder None)]."""
    stack = [[]]
    qpos = []
    start = None
    for p in range(min(upto, len(page.instrs))):
        ins = page.instrs[p]
        if not isinstance(ins, CSI):
            continue
        op = str(ins.operator)
        if op == "q":
            stack.append([])
            qpos.append(p)
        elif op == "Q":
            if len(stack) > 1:
                stack.pop()
                qpos.pop()
        elif op in PATH_OPS:
            if start is None:
                start = p
        elif op in ("W", "W*"):
            if start is not None:
                stack[-1].append((start, p, qpos[-1] if qpos else None))
        elif op in PAINT_OPS:
            start = None
    return [e for lv in stack for e in lv]


def _frame_of(page, o, scan=None):
    """Einfacher Bildrahmen um ein Bild: genau eine Beschneidung schneidet etwas vom Bild ab, sie steht in einer
    q…Q-Gruppe, die nur dieses Bild malt. → dict (Gruppe, Pfad, Zustand) oder Grund (Text)."""
    from shapely.geometry import Polygon
    if o.kind != "image" or o.span is None or not o.ctm:
        return "kein Bild"
    if o.span[2]:
        return "kein Bild"
    st = (scan or Scan(page.instrs, [o.span[0]])).states[o.span[0]]
    rp = st.replay
    if _box_seg(rp) is not None:
        return "liegt schon in einem Behälter"
    m = o.ctm
    quad = Polygon([corel._tp(m, x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))])
    if quad.is_empty or quad.area <= 1e-6:
        return "Bild ohne Fläche"
    ids = {id(x): n for n, x in enumerate(rp)}
    cut = []
    for a, w, q0 in _clip_events(page, o.span[0]):
        k = ids.get(id(page.instrs[a]))
        if k is None:
            continue
        j = k
        while j < len(rp) and str(rp[j].operator) != "n":
            j += 1
        if j >= len(rp):
            continue
        C = _ctm_of(rp, k)
        ops = [x for x in rp[k:j] if str(x.operator) in PATH_OPS]
        subs = subpaths_from_ops(ops, lambda x, y: corel._tp(C, x, y))
        if not subs:
            continue
        eo = str(rp[j - 1].operator) == "W*"
        try:
            g = corel._obj_geometry({"kind": "fill", "subs": [flatten(dict(s_, closed=True)) for s_ in subs],
                                     "eo": eo})
        except Exception:
            g = None
        if g is None or g.is_empty:
            continue
        try:
            if g.buffer(CLIP_TOL).covers(quad):
                continue                                # schneidet nichts ab (z. B. Seitenbeschneidung)
        except Exception:
            continue
        cut.append({"k": k, "j": j, "q0": q0, "subs": subs, "eo": eo, "geom": g})
    if not cut:
        return "Bild ist nicht beschnitten"
    own = []                                            # nur Beschneidungen, deren Gruppe allein dieses Bild malt
    for c in cut:                                       # (Seitenrand-Beschneidungen gelten für viele Objekte)
        if c["q0"] is None:
            continue
        q1 = _q_close(page, c["q0"])
        if q1 is None or q1 < o.span[1]:
            continue
        if any(c["q0"] < k_ < q1 and v != o.idx for k_, v in page.paint_of.items()):
            continue
        c["q1"] = q1
        own.append(c)
    if not own:
        return "Beschneidung gilt für mehrere Objekte (z. B. Seitenrand)"
    if len(own) > 1:
        return "mehrere Beschneidungen übereinander"
    c = own[0]
    c["state"] = st
    return c


def clip_frames(page, idxs):
    """Nummern unter idxs, die Bilder in einem einfachen fremden Bildrahmen sind (übernehmbar)."""
    cand = []
    for i in sorted(set(idxs)):
        try:
            o = page.obj(i)
        except Exception:
            continue
        if o.kind == "image" and o.span is not None and not o.span[2]:
            cand.append(o)
    if not cand:
        return []
    scan = Scan(page.instrs, [o.span[0] for o in cand])
    out = []
    for o in cand:
        try:
            if isinstance(_frame_of(page, o, scan), dict):
                out.append(o.idx)
        except Exception:
            pass
    return out


def adopt_clip(page, idxs):
    """210 Stufe 2: Bilder in einem einfachen fremden Bildrahmen (eine Beschneidung, eigene Gruppe – so schreiben
    Canva, InDesign und Illustrator Bildrahmen) in Behälter von PrimeView umwandeln: die Gruppe wird durch eine
    Behältergruppe ohne sichtbare Behälterform (wie 215) mit demselben Pfad ersetzt, das Aussehen bleibt gleich.
    Rückgabe (Plan, [neue Nummern])."""
    if isinstance(idxs, int):
        idxs = [idxs]
    objs = [page.obj(i) for i in sorted(set(idxs))]
    imgs = [o for o in objs if o.kind == "image" and o.span is not None and not o.span[2]]
    if not imgs:
        raise Refused("kein Bild markiert")
    scan = Scan(page.instrs, [o.span[0] for o in imgs])
    frames, why = [], None
    for o in imgs:
        f = _frame_of(page, o, scan)
        if isinstance(f, dict):
            frames.append((o, f))
        else:
            why = why or f
    if not frames:
        raise Refused(why or "kein einfacher Bildrahmen")
    ranges = sorted((f["q0"], f["q1"]) for _o, f in frames)
    for (a0, a1), (b0, _b1) in zip(ranges, ranges[1:]):
        if b0 <= a1:
            raise Refused("Bildrahmen ineinander verschachtelt")
    want = [f["q0"] for _o, f in frames]
    scan2 = Scan(page.instrs, want)
    page.mark_gs(BOX_GS)
    inserts, removes, markers = {}, set(), {}
    for o, f in frames:
        st = f["state"].copy()
        rp = list(st.replay)
        st.replay = rp[:f["k"]] + rp[f["j"] + 1:]
        st_dest = scan2.states[f["q0"]]
        outer = st_dest.mc                              # Markierungen (Ebenen …), die um die Gruppe offen bleiben
        if [id(x) for x in st.mc[:len(outer)]] != [id(x) for x in outer]:
            raise Refused("Markierungen um den Bildrahmen nicht eindeutig")
        st.mc = st.mc[len(outer):]
        inv = objsel._inv(st_dest.ctm)
        if inv is None:
            raise Refused("Matrix am Zielort nicht umkehrbar")
        grp = [CSI([], OP("q")), _mat_ins(inv), CSI([pikepdf.Name(BOX_GS)], OP("gs"))]
        grp += to_ops(f["subs"], closed_all=True)
        grp += [CSI([], OP("W*" if f["eo"] else "W")), CSI([], OP("n"))]
        body = grp + block(page, o, st, _St0) + [CSI([], OP("Q"))]
        removes |= set(range(f["q0"], f["q1"] + 1))
        inserts[f["q0"]] = [(("m", o.idx), body)]
        markers[("m", o.idx)] = o.idx
    out, seq = assemble(page, removes, inserts, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, [perm[o.idx] for o, _f in frames]


def unclip(page, idxs):
    """Inhalt entnehmen: alle Inhalte unter idxs (z. B. die Elemente der Behältergruppe) ohne den Behälterpfad an die
    Stelle ihrer Behältergruppe, Kontur-Kopien unter idxs entfallen, der Behälter bleibt. Rückgabe (Plan, [Inhalte])."""
    if isinstance(idxs, int):
        idxs = [idxs]
    contents, strokes, _rest = box_parts(page, idxs)
    if not contents:
        raise Refused("kein Inhalt eines Behälters markiert")
    ids = {o.idx for o in contents}
    ranges = {}                                        # q0 → [q1, Inhalte]
    for o in contents:
        g = _box_group(page, o, ids)
        if g is None:
            g = (o.span[0], o.span[1])                 # Block ohne eigene Gruppe: nur das Objekt ersetzen
        ranges.setdefault(g[0], [g[1], []])
        ranges[g[0]][0] = max(ranges[g[0]][0], g[1])
        ranges[g[0]][1].append(o)
    merged = []                                        # ineinanderliegende Bereiche zusammenfassen
    for q0 in sorted(ranges):
        q1, objs = ranges[q0]
        if merged and q0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], q1)
            merged[-1][2] += objs
        else:
            merged.append([q0, q1, list(objs)])
    scan = Scan(page.instrs, [o.span[0] for o in contents] + [m[0] for m in merged])
    inserts, removes = {}, set()
    for q0, q1, objs in merged:
        removes |= set(range(q0, q1 + 1))
        bl = []
        for o in sorted(objs, key=lambda x: x.idx):
            st = scan.states[o.span[0]].copy()
            st.replay = _strip_box(st.replay)
            bl.append((("m", o.idx), block(page, o, st, scan.states[q0])))
        inserts[q0] = bl
    for o in strokes:
        removes |= set(range(o.span[0], o.span[1] + 1))
    out, seq = assemble(page, removes, inserts, {("m", o.idx): o.idx for o in contents})
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, [perm[o.idx] for o in contents]


def refit(page, idxs, fit):
    """Inhalt eines Behälters neu einpassen (fit/fill/center): entnehmen und mit Einpassung wieder hineinlegen.
    idxs: Elemente der Behältergruppe (Behälter, Inhalte, Kontur-Kopie)."""
    if isinstance(idxs, int):
        idxs = [idxs]
    contents, _strokes, rest = box_parts(page, idxs)
    if not contents:
        raise Refused("kein Inhalt eines Behälters markiert")
    first = min(o.idx for o in contents)
    below = [o for o in rest if o.idx < first]
    cont = max(below, key=lambda o: o.idx) if below else (rest[0] if rest else None)
    if cont is None:                                   # Behälterform entfernt (215): Pfad aus der Beschneidung
        clip = box_clip_subs(page, contents[0])
        if clip is None or clip[2] is None:
            raise Refused("Behälterpfad nicht gefunden")
        pl1, new1 = unclip(page, idxs)
        p2 = page.reload()
        items = [p2.obj(i) for i in new1]
        dest = min(o.span[0] for o in items)
        pl2, res, _n = _clip_group(p2, items, clip[0], clip[1], clip[2], dest, fit)
        page._written, page._out_walk = p2._written, p2._out_walk
        perm = {old: pl2["perm"][mid] for old, mid in pl1["perm"].items() if mid in pl2["perm"]}
        return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, res
    pl1, new1 = unclip(page, idxs)
    p2 = page.reload()
    pl2, res = clip_into(p2, new1, pl1["perm"][cont.idx], fit)
    page._written, page._out_walk = p2._written, p2._out_walk
    perm = {old: pl2["perm"][mid] for old, mid in pl1["perm"].items() if mid in pl2["perm"]}
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, res


_TO_STROKE_OP = {"cs": "CS", "sc": "SC", "scn": "SCN", "g": "G", "rg": "RG", "k": "K"}


def fill_to_stroke(page, idxs, frame=None):
    """Flächen als Haarlinien-Umriss in ihrer Füllfarbe (Punkt 237, CoCut: die Objekte selbst sind die Schnittlinie).
    frame: {Objektnummer: (x0, y0, x1, y1)} – diesem Objekt wird das Rechteck (Seitenkoordinaten) als weiterer
    Teilpfad angehängt (Seitenumriss je Farbe). Rückgabe: (Plan, Anzahl) bzw. (None, 0)."""
    objs = [o for o in _check(page, idxs, SHAPEABLE)
            if o.kind in ("fill", "both") or (o.kind == "stroke" and frame and o.idx in frame)]
    if not objs:
        return None, 0
    scan = Scan(page.instrs, [o.span[0] for o in objs])
    removes, inserts = set(), {}
    done = []
    for o in objs:
        st = scan.states[o.span[0]]
        path = _obj_instrs(page, o)[:-1]
        sops = []
        for ins in st.fill:
            nop = _TO_STROKE_OP.get(str(ins.operator))
            if nop:
                sops.append(CSI(list(ins.operands), OP(nop)))
        if not sops:
            sops = [_ins([0.0], "G")]
        setup = [_ins([0.0], "w"), CSI([pikepdf.Array([]), 0], OP("d"))] + sops
        extra = []
        if frame and o.idx in frame:
            x0, y0, x1, y1 = frame[o.idx]
            inv = objsel._inv(st.ctm) or [1, 0, 0, 1, 0, 0]
            pts = [corel._tp(inv, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            extra = [_ins(list(pts[0]), "m")] + [_ins(list(q), "l") for q in pts[1:]] + [CSI([], OP("h"))]
        if o.kind == "stroke":                       # Kontur bleibt, nur der Rahmen kommt dazu
            body = path + extra + [CSI([], OP(str(page.instrs[o.span[1]].operator)))]
        else:
            body = setup + path + extra + [CSI([], OP("S"))]
        removes.update(range(o.span[0], o.span[1] + 1))
        inserts.setdefault(o.span[0], []).append((("m", o.idx), block(page, o, st, st, body=body)))
        done.append(o)
    markers = {("m", o.idx): o.idx for o in done}
    out, seq = assemble(page, removes, inserts, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, len(done)


OPAC_KEY = "/PVOpac"


def _opacity_gs(page, ca, CA):
    """321: ExtGState mit gleichmäßiger Deckkraft ca (Fläche/Bild) und CA (Kontur), Kennzeichen /PVOpac – Weiß/Lack
    lassen ihn außer Acht (objsel.fa0/sa0, finishgen). Sonst nichts darin: Überdrucken und Füllmethode bleiben."""
    res = page.page.obj.get("/Resources")
    if not isinstance(res, pikepdf.Dictionary):
        page.page.obj.Resources = res = pikepdf.Dictionary()
    egs = res.get("/ExtGState")
    if not isinstance(egs, pikepdf.Dictionary):
        res.ExtGState = egs = pikepdf.Dictionary()
    name = f"/PVOpac{int(round(ca * 1000)):04d}_{int(round(CA * 1000)):04d}"
    if name not in egs:
        egs[name] = pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, ca=round(float(ca), 4), CA=round(float(CA), 4),
                                       PVOpac=True)
    page.res = corel._page_resources(page.page.obj)
    return name


def opacity_skip(o):
    """Grund, warum ein Objekt keine Deckkraft bekommt (321), bzw. None."""
    if o.kind not in MOVABLE or o.span is None:
        return "nicht bearbeitbar"
    if o.pvh:
        return "ausgeblendet"
    if objsel.is_cut_obj(o) or (o.fcol is not None and corel.is_cut_space(o.fcol[0])):
        return "Schneidekontur"
    if (o.fcol is not None and corel.is_finish_space(o.fcol[0])) or (
            o.scol is not None and corel.is_finish_space(o.scol[0])):
        return "Weiß/Lack"
    return None


def set_opacity(page, idxs, fill=None, stroke=None):
    """321: gleichmäßige Deckkraft zuweisen – fill (Fläche, Bild, Verlauf) bzw. stroke (Kontur) als 0…1, None = so lassen.
    Schneidekonturen, Weiß/Lack-Spotfarben und ausgeblendete Objekte bleiben unverändert. Rückgabe (Plan, [geändert],
    {Grund: Anzahl übersprungen}) bzw. None."""
    objs, skipped = [], {}
    for i in sorted(set(idxs)):
        o = page.obj(i)
        why = opacity_skip(o)
        if why:
            skipped[why] = skipped.get(why, 0) + 1
            continue
        objs.append(o)
    scan = Scan(page.instrs, [o.span[0] for o in objs]) if objs else None
    removes, inserts, done = set(), {}, []
    for o in objs:
        fa = float(o.fa if o.fa is not None else 1.0)
        sa = float(o.sa if o.sa is not None else 1.0)
        has_f = o.kind in ("fill", "both", "image", "shade")
        has_s = o.kind in ("stroke", "both")
        ca = float(fill) if (fill is not None and has_f) else fa
        CA = float(stroke) if (stroke is not None and has_s) else sa
        if abs(ca - fa) < 5e-4 and abs(CA - sa) < 5e-4:
            continue
        try:
            body = _obj_instrs(page, o)
        except Refused:
            skipped["Beschneidungspfad"] = skipped.get("Beschneidungspfad", 0) + 1
            continue
        st = scan.states[o.span[0]]
        gname = _opacity_gs(page, ca, CA)
        blk = block(page, o, st, st, body=[CSI([pikepdf.Name(gname)], OP("gs"))] + body)
        removes.update(range(o.span[0], o.span[1] + 1))
        inserts.setdefault(o.span[0], []).append((("m", o.idx), blk))
        done.append(o.idx)
    if not done:
        return None, [], skipped
    markers = {("m", i): i for i in done}
    out, seq = assemble(page, removes, inserts, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, done, skipped


HIDE_GS = "/PVHide"


def set_hidden(page, idxs, hide=True):
    """253 (seit 1.15.15): Objekte in PrimeView ausblenden bzw. wieder einblenden. Ausgeblendet = eigener Grafikzustand
    /PVHide mit Deckkraft 0 (Kennzeichen /PVHide im ExtGState) – das Objekt bleibt an seiner Stelle in der Datei,
    wird aber nicht mehr gezeigt, gedruckt, ausgewählt oder übergeben (CorelDRAW/CoCut entfernen Deckkraft 0).
    Einblenden entfernt den Zustand wieder. Rückgabe: (Plan, [geänderte Nummern]) bzw. None."""
    objs = [page.obj(i) for i in sorted(set(idxs))]
    objs = [o for o in objs if o.span is not None and o.kind in MOVABLE and bool(o.pvh) != bool(hide)]
    if not objs:
        return None
    if hide:
        res = page.page.obj.get("/Resources")
        if not isinstance(res, pikepdf.Dictionary):
            page.page.obj.Resources = res = pikepdf.Dictionary()
        egs = res.get("/ExtGState")
        if not isinstance(egs, pikepdf.Dictionary):
            res.ExtGState = egs = pikepdf.Dictionary()
        if HIDE_GS not in egs:
            egs[HIDE_GS] = pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, ca=0, CA=0, PVHide=True)
        page.res = corel._page_resources(page.page.obj)
    if not hide:                                    # Einblenden: den /PVHide-Befehl vor dem Objekt entfernen
        new = list(page.instrs)
        drop, done = set(), []
        for o in objs:
            depth = 0
            for k in range(o.span[0] - 1, max(-1, o.span[0] - 400), -1):
                x = new[k]
                op = str(x.operator)
                if op == "Q":
                    depth += 1
                elif op == "q":
                    if depth == 0:
                        break
                    depth -= 1
                elif op == "gs" and depth == 0 and x.operands and str(x.operands[0]) == HIDE_GS:
                    drop.add(k)
                    done.append(o.idx)
                    break
        if not done:
            return None
        new = [x for k, x in enumerate(new) if k not in drop]
        page.walk(new)
        page.write(new)
        return {"delete": [], "partial": [], "perm": {o.idx: o.idx for o in page.objs}, "hidden": 0, "front": 0}, done
    scan = Scan(page.instrs, [o.span[0] for o in objs])
    removes, inserts, done = set(), {}, []
    for o in objs:
        st = scan.states[o.span[0]]
        try:
            body = _obj_instrs(page, o)
        except Refused:
            continue
        blk = block(page, o, st, st, body=[CSI([pikepdf.Name(HIDE_GS)], OP("gs"))] + body)
        removes.update(range(o.span[0], o.span[1] + 1))
        inserts.setdefault(o.span[0], []).append((("m", o.idx), blk))
        done.append(o.idx)
    if not done:
        return None
    markers = {("m", i): i for i in done}
    out, seq = assemble(page, removes, inserts, markers)
    perm, _new = _perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, done


def remove_fill(page, idxs):
    """Fläche entfernen (215, Farbfeld X in „Farbe zuordnen“): Fläche+Kontur wird reine Kontur. Reine Flächen bleiben
    unverändert (sie wären danach weder Fläche noch Kontur). Rückgabe (Plan, [geänderte], übersprungen) bzw. None."""
    new = list(page.instrs)
    done, skipped = [], 0
    for i in sorted(set(idxs)):
        o = page.obj(i)
        if o.kind != "both" or o.span is None or o.span[2]:
            skipped += 1
            continue
        k = o.span[1]
        op = str(new[k].operator)
        new[k] = CSI([], OP({"B": "S", "B*": "S", "b": "s", "b*": "s"}.get(op, "S")))
        done.append(i)
    if not done:
        return None
    page.walk(new)
    page.write(new)
    return {"delete": [], "partial": [], "perm": {o.idx: o.idx for o in page.objs}, "hidden": 0, "front": 0}, \
        done, skipped
