"""Knoten bearbeiten (Punkt 148 Stufe 2/3, seit 1.12.0): Bézier-Knoteneditor auf der Seite – für PrimeView-
Schneidekonturen und für Flächen/Konturen der Datei.

Bedienung wie in CorelDRAW (Form-Werkzeug): Knoten anklicken (Umschalt = hinzu/ab), ziehen (Umschalt beim Ziehen =
waagerecht/senkrecht, seit 1.15.8); Rahmen aufziehen wählt
Knoten; an den Griffen ziehen formt die Kurve (glatte Knoten halten die Griffe auf einer Linie, Alt = frei); eine
Kurve direkt anziehen verformt sie, eine Gerade verschiebt sich; Doppelklick auf einen Knoten löscht ihn, auf ein
Segment fügt einen ein; Entf löscht die markierten Knoten, Pfeiltasten verschieben (Umschalt = ×10); Strg+Z/Strg+Y im
Editor; Rechtsklick: Kurve/Linie, spitz/glatt/symmetrisch, Teilpfad öffnen/schließen; Enter übernimmt, Esc bricht ab.

Koordinaten: Seitenkoordinaten wie angezeigt (PageItem), Teilpfade im Format von `vecedit` (Knoten [x, y, cin, cout,
Art]).
"""
import copy
import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainterPath, QPen, QBrush
from PySide6.QtWidgets import (QGraphicsPathItem, QGraphicsRectItem, QGraphicsEllipseItem, QGraphicsItem,
                               QGraphicsLineItem, QMenu)

from . import vecedit as V
from . import nodetools as NT

COL = QColor(0, 90, 230)
COL_CUT = QColor(230, 0, 126)
NUDGE_MM = 0.1


class NodeEditor:
    def __init__(self, canvas, it, subs, snaps=None, closed_only=False, cut=False):
        import numpy as np
        self.cv = canvas
        self.uid = it.ref.uid
        self.subs = [dict(s, nodes=[list(n) for n in s["nodes"]]) for s in subs]
        if closed_only:
            for s in self.subs:
                s["closed"] = True
        # 294: auch Schneidekonturen lassen sich an Knoten trennen/öffnen (offen → Linie beim Übernehmen)
        self.closed_only = closed_only and not cut
        self.col = COL_CUT if cut else COL
        self.sel = set()                 # {(s, k)}
        self.items = []
        self.drag = None
        self.hover = None
        self.undo, self.redo = [], []
        self.rb = None
        self.snapper = snaps if hasattr(snaps, "snap") else None     # snap.Snapper (seit 1.13.0)
        self.snaps = np.zeros((0, 2)) if self.snapper is not None or snaps is None or not len(snaps) else \
            np.asarray(snaps, dtype=float).reshape(-1, 2)
        self.snap_on = True
        self.snap_own = None           # 301/294: zuletzt gefangener eigener Knoten (Teilpfad, Knoten)
        self.mark = None                 # (x, y, Art) des letzten Fangs
        self.changed = False
        self.uncombine = False           # beim Übernehmen Kombination aufheben (seit 1.13.1, Punkt 168)
        self.step_mm = NUDGE_MM          # 337: Schrittweite der Pfeiltasten (Feld „Schritt“ der Leiste)
        self.on_change = None            # 337: Rückruf nach jeder Änderung/Auswahl (Leiste X/Y nachführen)
        self.draw()

    # ---- Hilfen -----------------------------------------------------------------------------------------------
    def item(self):
        return self.cv._item_by_uid(self.uid)

    def to_item(self, vpos):
        it = self.item()
        if it is None:
            return None
        p = vpos.toPoint() if hasattr(vpos, "toPoint") else vpos
        return it.mapFromScene(self.cv.mapToScene(p))

    def tol(self):
        return 7.0 / max(self.cv._view_scale(), 1e-9)

    def snapshot(self):
        self.undo.append(copy.deepcopy(self.subs))
        if len(self.undo) > 100:
            self.undo.pop(0)
        self.redo.clear()
        self.changed = True

    def do_undo(self):
        if not self.undo:
            return
        self.redo.append(copy.deepcopy(self.subs))
        self.subs = self.undo.pop()
        self.sel = {x for x in self.sel if x[0] < len(self.subs) and x[1] < len(self.subs[x[0]]["nodes"])}
        self.draw()

    def do_redo(self):
        if not self.redo:
            return
        self.undo.append(copy.deepcopy(self.subs))
        self.subs = self.redo.pop()
        self.sel = {x for x in self.sel if x[0] < len(self.subs) and x[1] < len(self.subs[x[0]]["nodes"])}
        self.draw()

    def _own_snap(self, x, y, tol):
        """301: Knoten der eigenen Kontur als Fangziel (ohne die gerade gezogenen). (x, y, Abstand, (Teilpfad, Knoten))
        oder None."""
        d = self.drag or {}
        moving = set(d.get("nodes") or ()) | set(d.get("twins") or ())     # Zwilling nach dem Trennen: kein Ziel
        src = d.get("orig") or self.subs
        best = None
        for si, sb in enumerate(src):
            for k, nd in enumerate(sb["nodes"]):
                if (si, k) in moving:
                    continue
                dd = ((nd[0] - x) ** 2 + (nd[1] - y) ** 2) ** 0.5
                if dd <= tol and (best is None or dd < best[2]):
                    best = (float(nd[0]), float(nd[1]), dd, (si, k))
        return best

    def _own_edge_snap(self, x, y, tol):
        """316: Kanten und Kantenmitten der eigenen Kontur am aktuellen Stand als Fangziele – ohne die Segmente, die am
        gezogenen Knoten (und seinem Zwilling) hängen. Rückgabe: (Mitte, Kante) je (x, y, Abstand) oder None."""
        d = self.drag or {}
        moving = set(d.get("nodes") or ()) | set(d.get("twins") or ())
        best_mid = best_edge = None
        for si, sb in enumerate(self.subs):
            n = len(sb["nodes"])
            if n < 2:
                continue
            for k, p0, c1, c2, p1, curve in V.segments(sb):
                if (si, k) in moving or (si, (k + 1) % n) in moving:
                    continue
                xs = (p0[0], p1[0]) + ((c1[0], c2[0]) if curve else ())
                ys = (p0[1], p1[1]) + ((c1[1], c2[1]) if curve else ())
                if x < min(xs) - tol or x > max(xs) + tol or y < min(ys) - tol or y > max(ys) + tol:
                    continue
                if curve:
                    pts = []
                    for i in range(17):
                        t = i / 16.0
                        u = 1 - t
                        pts.append((u * u * u * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * p1[0],
                                    u * u * u * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * p1[1]))
                    mid = pts[8]
                else:
                    pts = [(p0[0], p0[1]), (p1[0], p1[1])]
                    mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
                dm = math.hypot(mid[0] - x, mid[1] - y)
                if dm <= tol and (best_mid is None or dm < best_mid[2]):
                    best_mid = (float(mid[0]), float(mid[1]), dm)
                for a, b in zip(pts, pts[1:]):
                    vx, vy = b[0] - a[0], b[1] - a[1]
                    ll = vx * vx + vy * vy
                    t = 0.0 if ll <= 1e-12 else max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / ll))
                    px, py = a[0] + t * vx, a[1] + t * vy
                    de = math.hypot(px - x, py - y)
                    if de <= tol and (best_edge is None or de < best_edge[2]):
                        best_edge = (float(px), float(py), de)
        return best_mid, best_edge

    def snap(self, x, y, mods):
        self.mark = None
        self.snap_own = None
        if mods & Qt.AltModifier or not self.snap_on:
            return x, y
        tol = 8.0 / max(self.cv._view_scale(), 1e-9)
        own = self._own_snap(x, y, tol)
        if self.snapper is not None:
            sx, sy, kind = self.snapper.snap(x, y, tol)
            # eigene Knoten haben Vorrang vor Kanten/Seite (Punkte) – gegen andere Knoten zählt der Abstand
            if own is not None and (not kind or kind in ("Kante", "Seite", "Hilfslinie")
                                    or own[2] <= ((sx - x) ** 2 + (sy - y) ** 2) ** 0.5 + min(0.25 * tol, 0.5)):
                self.mark = (own[0], own[1], "Knoten")
                self.snap_own = own[3]
                return own[0], own[1]
            # 316: eigene Kantenmitte (Punkt) bzw. eigene Kante – Punkte vor Kanten, sonst der nähere
            o_mid, o_edge = self._own_edge_snap(x, y, tol)
            k_dist = ((sx - x) ** 2 + (sy - y) ** 2) ** 0.5 if kind else None
            k_point = bool(kind) and kind not in ("Kante", "Seite", "Hilfslinie")
            if o_mid is not None and (not k_point or o_mid[2] < k_dist):
                self.mark = (o_mid[0], o_mid[1], "Kantenmitte")
                return o_mid[0], o_mid[1]
            if not k_point and o_edge is not None and (not kind or o_edge[2] < k_dist):
                self.mark = (o_edge[0], o_edge[1], "Kante")
                return o_edge[0], o_edge[1]
            if kind:
                self.mark = (sx, sy, kind)
            return sx, sy
        if own is not None:
            self.mark = (own[0], own[1], "Knoten")
            self.snap_own = own[3]
            return own[0], own[1]
        o_mid, o_edge = self._own_edge_snap(x, y, tol)            # 316
        if o_mid is not None or o_edge is not None:
            t = o_mid or o_edge
            self.mark = (t[0], t[1], "Kantenmitte" if o_mid is not None else "Kante")
            return t[0], t[1]
        if not len(self.snaps):
            return x, y
        import numpy as np
        d = np.hypot(self.snaps[:, 0] - x, self.snaps[:, 1] - y)
        k = int(np.argmin(d))
        if d[k] <= 8.0 / max(self.cv._view_scale(), 1e-9):
            return float(self.snaps[k, 0]), float(self.snaps[k, 1])
        return x, y

    # ---- Zeichnen ---------------------------------------------------------------------------------------------
    # Seit 1.15.0 (Punkt 190): Kontur (zwei Pfad-Items) und alle Knoten/Griffe (ein eigenes Item, das in
    # Bildschirmpixeln malt) bleiben bestehen und werden nur aktualisiert – vorher entstand bei jeder Mausbewegung je
    # Knoten ein neues Grafik-Item (375 Knoten ≈ 7 ms).
    def clear(self):
        for gi in self.items + self._fixed():
            if gi is not None and gi.scene() is not None:
                gi.scene().removeItem(gi)
        self.items = []
        self._path_items = []
        self._layer = None

    def forget_items(self):
        """Die Szene wurde neu aufgebaut (Items gelöscht): nur die Verweise vergessen."""
        self.items = []
        self._path_items = []
        self._layer = None

    def _fixed(self):
        return list(getattr(self, "_path_items", []) or []) + [getattr(self, "_layer", None)]

    def _path(self):
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for s in self.subs:
            ns = s["nodes"]
            if not ns:
                continue
            path.moveTo(ns[0][0], ns[0][1])
            for _k, p0, c1, c2, p1, curve in V.segments(s):
                if curve:
                    path.cubicTo(c1[0], c1[1], c2[0], c2[1], p1[0], p1[1])
                else:
                    path.lineTo(p1[0], p1[1])
            if s["closed"]:
                path.closeSubpath()
        return path

    def draw(self, geom=True):
        for gi in self.items:                         # Fangmarke und Rahmen (wenige, kurzlebige Items)
            if gi.scene() is not None:
                gi.scene().removeItem(gi)
        self.items = []
        it = self.item()
        if it is None:
            return
        if not getattr(self, "_path_items", None) or self._path_items[0].scene() is None \
                or self._path_items[0].parentItem() is not it:
            self._path_items = []
            for col, w in ((QColor(255, 255, 255), 3.4), (self.col, 1.6)):
                gi = QGraphicsPathItem(it)
                pen = QPen(col, w)
                pen.setCosmetic(True)
                gi.setPen(pen)
                gi.setBrush(QBrush(QColor(self.col.red(), self.col.green(), self.col.blue(), 22))
                            if col is self.col else Qt.NoBrush)
                gi.setZValue(15)
                self._path_items.append(gi)
            geom = True
        if geom:
            path = self._path()
            for gi in self._path_items:
                gi.setPath(path)
        if getattr(self, "_layer", None) is None or self._layer.scene() is None or self._layer.parentItem() is not it:
            self._layer = _NodeLayer(it)
            self._layer.node_col = self.col
            self._layer.setZValue(16)
        self._layer.set_data(self._layer_data(), 12.0 / max(self.cv._view_scale(), 1e-9))
        if self.mark is not None and self.drag is not None:
            from .canvas import snap_mark_items
            self.items += snap_mark_items(it, *self.mark)
        if self.rb is not None:
            a, b = self.rb
            rr = QGraphicsRectItem(QRectF(a, b).normalized(), it)
            pen = QPen(QColor(0, 90, 230), 1, Qt.DashLine)
            pen.setCosmetic(True)
            rr.setPen(pen)
            rr.setBrush(QBrush(QColor(0, 90, 230, 25)))
            rr.setZValue(19)
            self.items.append(rr)
        cb = getattr(self, "on_change", None)
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def sel_points(self):
        """337: Lage der markierten Knoten [(x, y)] (Seitenkoordinaten wie angezeigt)."""
        out = []
        for s_, k in sorted(self.sel):
            try:
                nd = self.subs[s_]["nodes"][k]
                out.append((float(nd[0]), float(nd[1])))
            except (IndexError, KeyError):
                pass
        return out

    def _layer_data(self):
        """(Griff-Linien, Griffpunkte, Knoten) für _NodeLayer."""
        show = set()
        for (s, k) in self.sel:
            if s >= len(self.subs):
                continue
            n = len(self.subs[s]["nodes"])
            if not n or k >= n:
                continue
            show.add((s, k))
            if self.subs[s]["closed"] or k > 0:
                show.add((s, (k - 1) % n))
            if self.subs[s]["closed"] or k < n - 1:
                show.add((s, (k + 1) % n))
        lines, hpts = [], []
        dh = self.drag.get("h") if self.drag else None
        for (s, k) in show:
            nd = self.subs[s]["nodes"][k]
            for h in (2, 3):
                c = nd[h]
                if c is None or not self._handle_visible(s, k, h):
                    continue
                lines.append((nd[0], nd[1], c[0], c[1]))
                hpts.append((c[0], c[1], self.hover == ("h", s, k, h) or dh == (s, k, h)))
        nodes = []
        for si, s in enumerate(self.subs):
            for k, nd in enumerate(s["nodes"]):
                nodes.append((nd[0], nd[1], nd[4] == "corner", (si, k) in self.sel, self.hover == ("n", si, k),
                              not s["closed"] and k in (0, len(s["nodes"]) - 1)))     # 294: offenes Ende
        return lines, hpts, nodes

    def _handle_visible(self, s, k, h):
        sub = self.subs[s]
        n = len(sub["nodes"])
        if not sub["closed"]:
            if h == 2 and k == 0:
                return False
            if h == 3 and k == n - 1:
                return False
        return True

    # ---- Treffer ----------------------------------------------------------------------------------------------
    def hit(self, p):
        tol = self.tol()
        best = None
        shown = set()
        for (s, k) in self.sel:
            n = len(self.subs[s]["nodes"])
            for kk in (k, (k - 1) % n, (k + 1) % n):
                shown.add((s, kk))
        for (s, k) in shown:
            nd = self.subs[s]["nodes"][k]
            for h in (2, 3):
                c = nd[h]
                if c is None or not self._handle_visible(s, k, h):
                    continue
                d = math.hypot(p.x() - c[0], p.y() - c[1])
                if d <= tol and (best is None or d < best[0]):
                    best = (d, ("h", s, k, h))
        if best is not None:
            return best[1]
        for si, s in enumerate(self.subs):
            for k, nd in enumerate(s["nodes"]):
                d = math.hypot(p.x() - nd[0], p.y() - nd[1])
                if d <= tol and (best is None or d < best[0]):
                    best = (d, ("n", si, k))
        if best is not None:
            return best[1]
        for si, s in enumerate(self.subs):
            r = V.nearest_on(s, p.x(), p.y(), max_d=tol)
            if r is not None and r[0] <= tol and (best is None or r[0] < best[0]):
                best = (r[0], ("s", si, r[1], r[2], r[3]))
        return best[1] if best is not None else None

    # ---- Maus -------------------------------------------------------------------------------------------------
    def press(self, e):
        p = self.to_item(e.position())
        if p is None:
            return
        mods = e.modifiers()
        shift = bool(mods & Qt.ShiftModifier)
        h = self.hit(p)
        it = self.item()
        if e.button() == Qt.LeftButton and h is None and it is not None and \
                not QRectF(0, 0, it.w, it.h).contains(p):          # Klick neben die Seite: übernehmen (158)
            self.cv.finish_nodes(True)
            return
        if e.button() == Qt.RightButton:
            if h and h[0] == "n" and (h[1], h[2]) not in self.sel:
                self.sel = {(h[1], h[2])}
                self.draw()
            self.menu_hit = h
            return
        if h and h[0] == "h":
            self.drag = {"h": (h[1], h[2], h[3]), "orig": copy.deepcopy(self.subs), "start": (p.x(), p.y())}
        elif h and h[0] == "n":
            key = (h[1], h[2])
            off = None
            if shift and key in self.sel:
                off = key                                 # erst beim Loslassen ohne Ziehen abwählen (228)
            elif shift:
                self.sel |= {key}
            elif key not in self.sel:
                self.sel = {key}
            a0 = self.subs[key[0]]["nodes"][key[1]]
            twins = {(si, k) for si, sb in enumerate(self.subs) for k, nd in enumerate(sb["nodes"])
                     if (si, k) != key and abs(nd[0] - a0[0]) < 1e-3 and abs(nd[1] - a0[1]) < 1e-3}
            self.drag = {"nodes": set(self.sel), "orig": copy.deepcopy(self.subs), "start": (p.x(), p.y()),
                         "anchor": key, "off": off, "twins": twins}   # 1.16.11: deckungsgleiche Knoten (getrennt)
        elif h and h[0] == "s":
            _t, s, k, t, _pt = h
            if not shift:
                n = len(self.subs[s]["nodes"])
                self.sel = {(s, k), (s, (k + 1) % n)}
            self.drag = {"seg": (s, k, t), "orig": copy.deepcopy(self.subs), "start": (p.x(), p.y())}
        else:
            had = bool(self.sel)
            if not shift:
                self.sel = set()
            self.rb = (QPointF(p), QPointF(p))
            self.drag = {"rb": True, "shift": shift, "base": set(self.sel), "was_empty": not had and not shift,
                         "start": (p.x(), p.y())}
        self.draw()

    def move(self, e):
        p = self.to_item(e.position())
        if p is None:
            return
        mods = e.modifiers()
        if self.drag is not None and e.buttons() & Qt.LeftButton:
            d = self.drag
            if d.get("rb"):
                self.rb = (self.rb[0], QPointF(p))
                r = QRectF(self.rb[0], self.rb[1]).normalized()
                inside = {(si, k) for si, s in enumerate(self.subs) for k, nd in enumerate(s["nodes"])
                          if r.contains(QPointF(nd[0], nd[1]))}
                self.sel = (d["base"] | inside) if d["shift"] else inside
                self.draw(geom=False)
                return
            if not d.get("moved"):
                self.undo.append(copy.deepcopy(d["orig"]))
                self.redo.clear()
                d["moved"] = True
                self.changed = True
            if "nodes" in d:
                touched = {s_ for s_, _k in d["nodes"]}
            else:
                touched = {(d.get("h") or d.get("seg"))[0]}
            self.subs = [copy.deepcopy(sb) if si in touched else sb for si, sb in enumerate(d["orig"])]
            dx, dy = p.x() - d["start"][0], p.y() - d["start"][1]
            lock = None                                       # Umschalt: waagerecht/senkrecht einrasten (228)
            if mods & Qt.ShiftModifier and "h" not in d:
                lock = "h" if abs(dx) >= abs(dy) else "v"
                if lock == "h":
                    dy = 0.0
                else:
                    dx = 0.0
            if "nodes" in d:
                a = d["orig"][d["anchor"][0]]["nodes"][d["anchor"][1]]
                tx, ty = self.snap(a[0] + dx, a[1] + dy, mods)
                if lock == "h":
                    ty = a[1]
                elif lock == "v":
                    tx = a[0]
                dx, dy = tx - a[0], ty - a[1]
                for (s, k) in d["nodes"]:
                    nd = self.subs[s]["nodes"][k]
                    nd[0] += dx
                    nd[1] += dy
                    for h in (2, 3):
                        if nd[h] is not None:
                            nd[h] = (nd[h][0] + dx, nd[h][1] + dy)
            elif "h" in d:
                s, k, h = d["h"]
                nd = self.subs[s]["nodes"][k]
                c = d["orig"][s]["nodes"][k][h]
                nc = (c[0] + dx, c[1] + dy)
                if mods & Qt.ShiftModifier:                   # Umschalt: Griff waagerecht/senkrecht zum Knoten (228)
                    vx, vy = nc[0] - nd[0], nc[1] - nd[1]
                    nc = (nc[0], nd[1]) if abs(vx) >= abs(vy) else (nd[0], nc[1])
                nd[h] = nc
                if not (mods & Qt.AltModifier) and nd[4] in ("smooth", "sym"):
                    o = 5 - h                                  # 2 ↔ 3
                    oc = nd[o]
                    vx, vy = nc[0] - nd[0], nc[1] - nd[1]
                    ln = math.hypot(vx, vy)
                    if ln > 1e-9:
                        if nd[4] == "sym" or oc is None:
                            L = ln
                        else:
                            L = math.hypot(oc[0] - nd[0], oc[1] - nd[1])
                        nd[o] = (nd[0] - vx / ln * L, nd[1] - vy / ln * L)
                elif mods & Qt.AltModifier:
                    nd[4] = "corner"
            elif "seg" in d:
                s, k, t = d["seg"]
                sub = self.subs[s]
                n = len(sub["nodes"])
                a, b = sub["nodes"][k], sub["nodes"][(k + 1) % n]
                if a[3] is None and b[2] is None:            # Gerade: Segment verschieben
                    for nd in (a, b):
                        nd[0] += dx
                        nd[1] += dy
                        for h in (2, 3):
                            if nd[h] is not None:
                                nd[h] = (nd[h][0] + dx, nd[h][1] + dy)
                else:                                        # Kurve: am Punkt t verformen
                    t = min(0.9, max(0.1, t))
                    kk = 1.0 / (3 * t * (1 - t) * ((1 - t) ** 2 + t * t))
                    c1 = a[3] or (a[0], a[1])
                    c2 = b[2] or (b[0], b[1])
                    a[3] = (c1[0] + dx * kk * (1 - t), c1[1] + dy * kk * (1 - t))
                    b[2] = (c2[0] + dx * kk * t, c2[1] + dy * kk * t)
                    for nd, h in ((a, 3), (b, 2)):
                        if nd[4] in ("smooth", "sym"):
                            o = 5 - h
                            if nd[o] is not None:
                                vx, vy = nd[h][0] - nd[0], nd[h][1] - nd[1]
                                ln = math.hypot(vx, vy)
                                if ln > 1e-9:
                                    L = ln if nd[4] == "sym" else math.hypot(nd[o][0] - nd[0], nd[o][1] - nd[1])
                                    nd[o] = (nd[0] - vx / ln * L, nd[1] - vy / ln * L)
            self.draw()
            return
        h = self.hit(p)
        hv = h[:3] if h and h[0] == "n" else (h[:4] if h and h[0] == "h" else None)
        self.cv.viewport().setCursor(Qt.SizeAllCursor if h and h[0] in ("n", "h") else
                                     (Qt.PointingHandCursor if h else Qt.ArrowCursor))
        if hv != self.hover:
            self.hover = hv
            self.draw(geom=False)

    def _is_end(self, s, k):
        if s >= len(self.subs):
            return False
        sub = self.subs[s]
        return not sub["closed"] and len(sub["nodes"]) >= 2 and k in (0, len(sub["nodes"]) - 1)

    def _auto_join(self, d):
        """294: ein offener Endknoten, beim Ziehen auf einen anderen Endknoten derselben (kombinierten) Kontur
        eingerastet, wird mit ihm verbunden – zwei Teilpfade werden einer, ein Teilpfad schließt sich."""
        tgt = self.snap_own
        nodes = list(d.get("nodes") or ())
        if tgt is None or len(nodes) != 1:
            return None
        s, k = nodes[0]
        s2, k2 = tgt
        if (s, k) == (s2, k2) or (s2, k2) in (d.get("twins") or ()) or not self._is_end(s, k) \
                or not self._is_end(s2, k2):
            return None
        o0 = (d.get("orig") or self.subs)[s]["nodes"][k]
        b0 = self.subs[s2]["nodes"][k2]
        if math.hypot(o0[0] - b0[0], o0[1] - b0[1]) < 1e-3:    # nicht wirklich hingezogen
            return None
        if s == s2 and len(self.subs[s]["nodes"]) < 3:
            return None
        a, b = self.subs[s]["nodes"][k], self.subs[s2]["nodes"][k2]
        if math.hypot(a[0] - b[0], a[1] - b[1]) > 1e-3:
            return None
        n_undo = len(self.undo)
        self.sel = {(s, k), (s2, k2)}
        msg = self.join_line()
        while len(self.undo) > n_undo:                  # ein Rückgängig-Schritt mit dem Ziehen
            self.undo.pop()
        return "Endknoten verbunden – " + msg

    def release(self, e):
        d = self.drag
        self.drag = None
        self.mark = None
        if d and d.get("moved") and "nodes" in d and self.snap_on:
            msg = self._auto_join(d)
            self.snap_own = None
            if msg:
                self._status(msg)
                self.draw()
                return
        self.snap_own = None
        if d and d.get("off") is not None and not d.get("moved"):
            self.sel.discard(d["off"])
        if d and d.get("rb") and d.get("was_empty") and self.rb is not None:
            r = QRectF(self.rb[0], self.rb[1]).normalized()
            tol = self.tol() * 0.5
            if r.width() <= tol and r.height() <= tol and e.button() == Qt.LeftButton:
                self.rb = None
                self.cv._nodes_stay = True     # 232: danach im Knotenmodus bleiben
                self.cv.finish_nodes(True)     # Klick ins Leere ohne markierte Knoten: übernehmen (158)
                return
        self.rb = None
        self.draw()

    def double(self, e):
        p = self.to_item(e.position())
        if p is None:
            return
        h = self.hit(p)
        if not h:                                  # 243: Doppelklick ins Leere übernimmt sofort (Modus bleibt, 232)
            self.rb = None
            self.drag = None
            if self.changed:
                self.cv._nodes_stay = True
                self.cv.finish_nodes(True)
            else:
                self.sel = set()
                self.draw()
            return
        if h and h[0] == "n":
            self.sel = {(h[1], h[2])}
            self.delete_selected()
        elif h and h[0] == "s":
            self.snapshot()
            k = V.split_segment(self.subs[h[1]], h[2], h[3])
            self.sel = {(h[1], k)}
            self.draw()

    # ---- Befehle ----------------------------------------------------------------------------------------------
    def delete_selected(self):
        if not self.sel:
            return False
        self.snapshot()
        by = {}
        for s, k in self.sel:
            by.setdefault(s, set()).add(k)
        for s in sorted(by, reverse=True):
            sub = self.subs[s]
            keep = [nd for k, nd in enumerate(sub["nodes"]) if k not in by[s]]
            if len(keep) < (3 if sub["closed"] else 2):
                if len(self.subs) > 1:
                    del self.subs[s]                       # ganzer Teilpfad weg
                    continue
                self.undo.pop()
                return False
            _bridge(sub, by[s])                            # 232: Nachbarn spitz, Kurve dazwischen angepasst
            sub["nodes"] = [nd for k, nd in enumerate(sub["nodes"]) if k not in by[s]]
        self.sel = set()
        self.draw()
        return True

    def nudge(self, dx, dy):
        if not self.sel:
            return
        self.snapshot()
        for s, k in self.sel:
            nd = self.subs[s]["nodes"][k]
            nd[0] += dx
            nd[1] += dy
            for h in (2, 3):
                if nd[h] is not None:
                    nd[h] = (nd[h][0] + dx, nd[h][1] + dy)
        self.draw()

    def select_all(self):
        self.sel = {(si, k) for si, s in enumerate(self.subs) for k in range(len(s["nodes"]))}
        self.draw()

    def _sel_segments(self):
        """Segmente zwischen markierten Knoten; bei einem einzelnen Knoten das Segment dahinter."""
        out = set()
        for s, k in self.sel:
            sub = self.subs[s]
            n = len(sub["nodes"])
            nk = (k + 1) % n
            if (s, nk) in self.sel and (sub["closed"] or k < n - 1):
                out.add((s, k))
        if not out and len(self.sel) == 1:
            s, k = next(iter(self.sel))
            sub = self.subs[s]
            if sub["closed"] or k < len(sub["nodes"]) - 1:
                out.add((s, k))
        return out

    def to_curve(self, segs=None):
        segs = segs if segs is not None else self._sel_segments()
        if not segs:
            return
        self.snapshot()
        for s, k in segs:
            sub = self.subs[s]
            n = len(sub["nodes"])
            a, b = sub["nodes"][k], sub["nodes"][(k + 1) % n]
            if a[3] is None and b[2] is None:
                a[3] = (a[0] + (b[0] - a[0]) / 3.0, a[1] + (b[1] - a[1]) / 3.0)
                b[2] = (a[0] + 2 * (b[0] - a[0]) / 3.0, a[1] + 2 * (b[1] - a[1]) / 3.0)
        self.draw()

    def to_line(self, segs=None):
        segs = segs if segs is not None else self._sel_segments()
        if not segs:
            return
        self.snapshot()
        for s, k in segs:
            sub = self.subs[s]
            n = len(sub["nodes"])
            a, b = sub["nodes"][k], sub["nodes"][(k + 1) % n]
            a[3] = None
            b[2] = None
            a[4] = "corner"
            b[4] = "corner"
        self.draw()

    def set_type(self, typ):
        if not self.sel:
            return
        self.snapshot()
        for s, k in self.sel:
            sub = self.subs[s]
            ns = sub["nodes"]
            n = len(ns)
            nd = ns[k]
            nd[4] = typ
            if typ == "corner":
                continue
            prev = ns[(k - 1) % n] if (sub["closed"] or k > 0) else None
            nxt = ns[(k + 1) % n] if (sub["closed"] or k < n - 1) else None
            # Richtung: vorhandene Griffe gemittelt, sonst Nachbar → Nachbar
            vx = vy = 0.0
            if nd[3] is not None:
                vx += nd[3][0] - nd[0]
                vy += nd[3][1] - nd[1]
            if nd[2] is not None:
                vx -= nd[2][0] - nd[0]
                vy -= nd[2][1] - nd[1]
            if math.hypot(vx, vy) < 1e-9:
                a = prev or nd
                b = nxt or nd
                vx, vy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(vx, vy)
            if ln < 1e-9:
                continue
            ux, uy = vx / ln, vy / ln
            lo = math.hypot(nd[3][0] - nd[0], nd[3][1] - nd[1]) if nd[3] is not None else \
                (math.hypot(nxt[0] - nd[0], nxt[1] - nd[1]) / 3.0 if nxt else 0.0)
            li = math.hypot(nd[2][0] - nd[0], nd[2][1] - nd[1]) if nd[2] is not None else \
                (math.hypot(prev[0] - nd[0], prev[1] - nd[1]) / 3.0 if prev else 0.0)
            if typ == "sym":
                lo = li = (lo + li) / 2.0 if lo and li else max(lo, li)
            if nxt is not None and lo > 0:
                nd[3] = (nd[0] + ux * lo, nd[1] + uy * lo)
                if nxt[2] is None:
                    nxt[2] = (nxt[0] + (nd[0] - nxt[0]) / 3.0, nxt[1] + (nd[1] - nxt[1]) / 3.0)
            if prev is not None and li > 0:
                nd[2] = (nd[0] - ux * li, nd[1] - uy * li)
                if prev[3] is None:
                    prev[3] = (prev[0] + (nd[0] - prev[0]) / 3.0, prev[1] + (nd[1] - prev[1]) / 3.0)
        self.draw()

    LAST_R = {"round": 3.0, "scallop": 3.0, "chamfer": 3.0}

    def corner(self, kind):
        """Markierte Ecken abrunden / Kerbe / Fase mit Abfrage des Radius (159)."""
        from PySide6.QtWidgets import QInputDialog
        if not self.sel:
            return
        names = {"round": "Ecken abrunden", "scallop": "Ecken mit Kerbe", "chamfer": "Ecken abschrägen (Fase)"}
        lab = "Radius (mm):" if kind != "chamfer" else "Abstand von der Ecke (mm):"
        v, ok = self._corner_preview(names[kind], lab, kind)          # 270: mit Vorschau
        if not ok:
            return
        NodeEditor.LAST_R[kind] = v
        new, n, lim = V.corner_subs(self.subs, kind, v * 72.0 / 25.4, which=set(self.sel))
        if not n:
            self.cv.window().statusBar().showMessage("Keine passende Ecke unter den markierten Knoten (Endknoten offener "
                                                     "Pfade und fast gerade Knoten zählen nicht)", 6000)
            return
        self.snapshot()
        self.subs = new
        self.sel = set()
        self.draw()
        self.cv.window().statusBar().showMessage(f"{names[kind]}: {n} Ecke(n)" + (f", {lim} auf die halbe Strecke "
                                                                                 "begrenzt" if lim else ""), 6000)

    def _corner_preview(self, title, lab, kind):
        """270: Radius abfragen, das Ergebnis live im Editor zeigen (wie Glätten); Rückgabe (Wert, ok)."""
        from PySide6.QtWidgets import QDialog, QFormLayout, QDoubleSpinBox, QCheckBox, QDialogButtonBox, QLabel
        orig = copy.deepcopy(self.subs)
        which = set(self.sel)
        dlg = QDialog(self.cv)
        dlg.setWindowTitle(title)
        lay = QFormLayout(dlg)
        from .app import StepSpin
        sp = StepSpin()                       # 303: gestufte Schrittweite
        sp.setRange(0.01, 10000.0)
        sp.setDecimals(2)
        sp.setValue(NodeEditor.LAST_R[kind])
        lay.addRow(lab, sp)
        cb = QCheckBox("Vorschau")
        cb.setChecked(True)
        lay.addRow(cb)
        res = QLabel()
        lay.addRow(res)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)

        def upd():
            if not cb.isChecked():
                self.subs = orig
                self.sel = set(which)
                self.draw()
                res.setText("")
                return
            new, n, lim = V.corner_subs(orig, kind, sp.value() * 72.0 / 25.4, which=which)
            self.subs = new if n else orig
            self.sel = set() if n else set(which)
            self.draw()
            res.setText(f"{n} Ecke(n)" + (f", {lim} auf die halbe Strecke begrenzt" if lim else "") if n
                        else "keine passende Ecke")
        sp.valueChanged.connect(lambda _v: upd())
        cb.toggled.connect(lambda _v: upd())
        upd()
        ok = dlg.exec() == QDialog.Accepted
        self.subs = orig
        self.sel = set(which)
        self.draw()
        return sp.value(), ok

    def insert_at(self, h):
        if not h or h[0] != "s":
            segs = sorted(self._sel_segments())
            if not segs:
                return
            s, k = segs[0]
            t = 0.5
        else:
            s, k, t = h[1], h[2], h[3]
        self.snapshot()
        nk = V.split_segment(self.subs[s], k, t)
        self.sel = {(s, nk)}
        self.draw()

    def toggle_closed(self):
        if self.closed_only or len(self.sel) != 1:
            return
        s, k = next(iter(self.sel))
        sub = self.subs[s]
        self.snapshot()
        if sub["closed"]:                                   # an diesem Knoten öffnen
            ns = sub["nodes"]
            first = [list(x) for x in ns[k:] + ns[:k]]
            dup = list(first[0])
            first.append(dup)
            first[0][2] = None
            first[-1][3] = None
            sub["nodes"] = first
            sub["closed"] = False
            self.sel = {(s, 0)}
        else:
            sub["closed"] = True
        self.draw()

    # ---- Trennen / Verbinden (seit 1.13.1, Punkt 168) ---------------------------------------------------------
    def split_at(self):
        """An den markierten Knoten trennen: geschlossene Teilpfade öffnen sich dort, offene zerfallen in zwei."""
        if self.closed_only or not self.sel:
            return 0
        self.snapshot()
        n_done = 0
        # 315: genau zwei markierte Knoten auf demselben geschlossenen Teilpfad → zwei Stücke, jedes mit einer Geraden
        # zwischen seinen Enden geschlossen (Fläche und Kontur bleiben); sonst wie bisher offen
        close_pair = None
        if len(self.sel) == 2:
            (sa, ka), (sb_, kb) = sorted(self.sel)
            if sa == sb_ and self.subs[sa]["closed"] and ka != kb:
                close_pair = sa
        by = {}
        for s_, k in self.sel:
            by.setdefault(s_, set()).add(k)
        new_subs = []
        for si, sub in enumerate(self.subs):
            ks = sorted(by.get(si, ()))
            if not ks:
                new_subs.append(sub)
                continue
            ns = [list(x) for x in sub["nodes"]]
            if sub["closed"]:                              # beim ersten Knoten öffnen
                k0 = ks[0]
                ns = ns[k0:] + ns[:k0]
                dup = list(ns[0])
                ns.append(dup)
                ns[0][2] = None
                ns[-1][3] = None
                ks = sorted(((k - k0) % len(sub["nodes"])) for k in ks[1:])
                n_done += 1
            pieces, start = [], 0
            for k in ks:
                if k <= start or k >= len(ns) - 1:
                    continue
                a = [list(x) for x in ns[start:k + 1]]
                a[-1][3] = None
                pieces.append(a)
                b0 = list(ns[k])
                b0[2] = None
                ns[k] = b0
                start = k
                n_done += 1
            last = [list(x) for x in ns[start:]]
            if start > 0 and last:
                last[0][2] = None
            pieces.append(last)
            for pc in pieces:
                if len(pc) >= 2:
                    if si == close_pair:                   # 315: Enden mit einer Geraden verbinden
                        pc[0][2] = None
                        pc[-1][3] = None
                        # 319: beim Übernehmen eigene Objekte (Kombination und Gruppe aufgehoben)
                        new_subs.append({"closed": True, "nodes": pc, "piece": True})
                    else:
                        new_subs.append({"closed": False, "nodes": pc})
        if not n_done:
            self.undo.pop()
            return 0
        self.subs = new_subs
        self.sel = set()
        self.draw()
        return n_done

    @staticmethod
    def _reverse(sub):
        ns = []
        for nd in reversed(sub["nodes"]):
            ns.append([nd[0], nd[1], nd[3], nd[2], nd[4]])
        sub["nodes"] = ns

    def join_line(self):
        """Zwei markierte Endknoten offener Teilpfade durch eine Gerade verbinden. Rückgabe: Text für die Statuszeile."""
        if len(self.sel) != 2:
            return "Genau zwei Endknoten markieren"
        (s1, k1), (s2, k2) = sorted(self.sel)
        A, B = self.subs[s1], self.subs[s2]
        if A["closed"] or B["closed"]:
            return "Nur Endknoten offener Teilpfade lassen sich verbinden"
        if k1 not in (0, len(A["nodes"]) - 1) or k2 not in (0, len(B["nodes"]) - 1):
            return "Die markierten Knoten sind keine Endknoten"
        self.snapshot()
        if s1 == s2:
            A["closed"] = True
            ns = A["nodes"]
            if len(ns) > 2 and math.hypot(ns[0][0] - ns[-1][0], ns[0][1] - ns[-1][1]) < 1e-3:
                ns[0][2] = ns[-1][2]                   # deckungsgleiche Enden: ein Knoten
                ns.pop()
            else:
                ns[-1][3] = None
                ns[0][2] = None
            self.sel = set()
            self.draw()
            return "Teilpfad geschlossen"
        if k1 == 0:
            self._reverse(A)
        if k2 != 0:
            self._reverse(B)
        a_end, b_start = A["nodes"][-1], B["nodes"][0]
        if math.hypot(a_end[0] - b_start[0], a_end[1] - b_start[1]) < 1e-3:
            a_end[3] = b_start[3]                      # deckungsgleiche Enden: zu einem Knoten zusammenfügen
            B["nodes"] = B["nodes"][1:]
        else:
            a_end[3] = None
            b_start[2] = None
        A["nodes"] = A["nodes"] + B["nodes"]
        del self.subs[s2]
        self.sel = set()
        self.draw()
        return "Teilpfade verbunden"

    def select_subpath(self):
        ss = {s for s, _k in self.sel}
        self.sel = {(s, k) for s in ss for k in range(len(self.subs[s]["nodes"]))}
        self.draw()

    def _status(self, txt):
        try:
            self.cv.window().statusBar().showMessage(txt, 6000)
        except Exception:
            pass

    def _split_msg(self):
        two = len(self.sel) == 2
        n_before = sum(1 for sb in self.subs if sb["closed"])
        n = self.split_at()
        closed_two = two and n and sum(1 for sb in self.subs if sb["closed"]) > n_before
        self._status(("An 2 Knoten getrennt – beide Stücke mit einer Geraden geschlossen; beim Übernehmen werden sie "
                      "eigene Objekte (aus Kombination und Gruppe gelöst)" if closed_two else
                      f"An {n} Knoten getrennt") if n else "Nichts getrennt (Endknoten offener Teilpfade lassen sich "
                     "nicht trennen)")

    def _join_msg(self):
        self._status(self.join_line())

    # ---- Knotenwerkzeuge (seit 1.14.0, Punkte 183–188) ----------------------------------------------------------
    MM = 25.4 / 72.0
    LAST_SMOOTH = {"tol": 0.1, "keep": True}
    LAST_XF = {"sx": 100.0, "sy": 100.0, "rot": 0.0, "mh": False, "mv": False}

    def _apply(self, new, msg):
        self.snapshot()
        self.subs = new
        self.sel = set()
        self.draw()
        self._status(msg)

    def sharpen(self):
        new, n = NT.sharpen_subs(self.subs, set(self.sel))
        if not n:
            self._status("Keine Rundung zu schärfen – die Knoten einer Rundung markieren (mindestens zwei, nicht an "
                         "offenen Enden; die angrenzenden Kanten müssen sich schneiden)")
            return
        self._apply(new, f"Ecke geschärft: {n}")

    def align(self, axis):
        new, n = NT.align_nodes(self.subs, set(self.sel), axis)
        if n:
            self._apply(new, f"{n} Knoten {'waagerecht' if axis == 'h' else 'senkrecht'} ausgerichtet")

    def merge(self):
        new, err = NT.merge_nodes(self.subs, set(self.sel))
        if err:
            self._status(err)
            return
        if self.closed_only and any(not sb["closed"] for sb in new):
            self._status("Schneidekonturen bleiben geschlossen")
            return
        self._apply(new, "Knoten zusammengeführt")

    def delete_segment(self):
        new, err = NT.delete_segment(self.subs, set(self.sel))
        if err:
            self._status(err)
            return
        self._apply(new, "Segment gelöscht – die Kontur ist dort offen")

    def smooth_dialog(self):
        """Glätten / Knoten reduzieren mit Vorschau (184): markierte Abschnitte bzw. alles, wenn nichts markiert ist."""
        from PySide6.QtWidgets import QDialog, QFormLayout, QDoubleSpinBox, QCheckBox, QDialogButtonBox, QLabel
        orig = copy.deepcopy(self.subs)
        which = set(self.sel) or None
        dlg = QDialog(self.cv)
        dlg.setWindowTitle("Glätten / Knoten reduzieren")
        lay = QFormLayout(dlg)
        info = QLabel("Markierte Abschnitte" if which else "Ganze Kontur (keine Knoten markiert)")
        lay.addRow(info)
        sp = QDoubleSpinBox()
        sp.setRange(0.005, 20.0)
        sp.setDecimals(3)
        sp.setSingleStep(0.01)
        sp.setSuffix(" mm")
        sp.setValue(NodeEditor.LAST_SMOOTH["tol"])
        sp.setToolTip("Erlaubte Abweichung von der bisherigen Kontur – größer = glatter, weniger Knoten")
        lay.addRow("Toleranz", sp)
        cb = QCheckBox("Ecken behalten (Knoten mit Richtungswechsel ab 40°)")
        cb.setChecked(NodeEditor.LAST_SMOOTH["keep"])
        lay.addRow(cb)
        res = QLabel()
        lay.addRow(res)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        state = {}

        def upd():
            new, b, a = NT.smooth_subs(orig, which, tol=sp.value() / self.MM,
                                       keep_deg=40.0 if cb.isChecked() else None)
            state["new"] = new
            self.subs = new
            self.sel = set()
            self.draw()
            res.setText(f"Knoten: {b} → {a}")
        sp.valueChanged.connect(lambda _v: upd())
        cb.toggled.connect(lambda _v: upd())
        upd()
        ok = dlg.exec() == QDialog.Accepted
        self.subs = orig
        if not ok:
            self.sel = set(which or ())
            self.draw()
            return
        NodeEditor.LAST_SMOOTH = {"tol": sp.value(), "keep": cb.isChecked()}
        self._apply(state["new"], "Geglättet: " + res.text())

    def transform_dialog(self):
        """Markierte Knoten skalieren, drehen, spiegeln (188) – um die Mitte der markierten Knoten."""
        from PySide6.QtWidgets import QDialog, QFormLayout, QDoubleSpinBox, QCheckBox, QDialogButtonBox
        if not self.sel:
            return
        orig = copy.deepcopy(self.subs)
        which = set(self.sel)
        L = NodeEditor.LAST_XF
        dlg = QDialog(self.cv)
        dlg.setWindowTitle("Markierte Knoten transformieren")
        lay = QFormLayout(dlg)
        spins = {}
        for key, lab, lo, hi, suf in (("sx", "Breite", -1000.0, 1000.0, " %"), ("sy", "Höhe", -1000.0, 1000.0, " %"),
                                      ("rot", "Drehen", -360.0, 360.0, " °")):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(1)
            sp.setSuffix(suf)
            sp.setValue(L[key])
            spins[key] = sp
            lay.addRow(lab, sp)
        mh = QCheckBox("Waagerecht spiegeln")
        mv = QCheckBox("Senkrecht spiegeln")
        mh.setChecked(L["mh"])
        mv.setChecked(L["mv"])
        lay.addRow(mh)
        lay.addRow(mv)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        state = {}

        def upd():
            sx = spins["sx"].value() / 100.0 * (-1 if mh.isChecked() else 1)
            sy = spins["sy"].value() / 100.0 * (-1 if mv.isChecked() else 1)
            new, _n = NT.transform_nodes(orig, which, sx, sy, spins["rot"].value())
            state["new"] = new
            self.subs = new
            self.draw()
        for sp in spins.values():
            sp.valueChanged.connect(lambda _v: upd())
        mh.toggled.connect(lambda _v: upd())
        mv.toggled.connect(lambda _v: upd())
        upd()
        ok = dlg.exec() == QDialog.Accepted
        self.subs = orig
        if not ok:
            self.draw()
            return
        NodeEditor.LAST_XF = {"sx": spins["sx"].value(), "sy": spins["sy"].value(), "rot": spins["rot"].value(),
                              "mh": mh.isChecked(), "mv": mv.isChecked()}
        self.snapshot()
        self.subs = state["new"]
        self.draw()
        self._status(f"{len(which)} Knoten transformiert")

    def _uncombine(self, finish):
        self.uncombine = True
        self.changed = True
        finish(True)

    def menu(self, gpos, finish):
        h = getattr(self, "menu_hit", None)
        m = QMenu(self.cv)
        nn = sum(len(s["nodes"]) for s in self.subs)
        head = m.addAction(f"Knoten bearbeiten: {len(self.sel)} von {nn} markiert")
        head.setEnabled(False)
        m.addSeparator()
        a = m.addAction("Knoten einfügen", lambda: self.insert_at(h))
        a.setEnabled(bool(h and h[0] == "s") or bool(self._sel_segments()))
        a = m.addAction("Knoten löschen\tEntf", self.delete_selected)
        a.setEnabled(bool(self.sel))
        m.addSeparator()
        segs = {(h[1], h[2])} if h and h[0] == "s" else None
        a = m.addAction("In Kurve umwandeln", lambda: self.to_curve(segs))
        a.setEnabled(bool(segs or self._sel_segments()))
        a = m.addAction("In Linie umwandeln", lambda: self.to_line(segs))
        a.setEnabled(bool(segs or self._sel_segments()))
        m.addSeparator()
        for typ, text in (("corner", "Spitzer Knoten"), ("smooth", "Glatter Knoten"), ("sym", "Symmetrischer Knoten")):
            a = m.addAction(text, lambda t=typ: self.set_type(t))
            a.setEnabled(bool(self.sel))
        m.addSeparator()
        for kind, text in (("round", "Ecken abrunden …"), ("scallop", "Ecken mit Kerbe …"),
                           ("chamfer", "Ecken abschrägen (Fase) …")):
            a = m.addAction(text, lambda k=kind: self.corner(k))
            a.setEnabled(bool(self.sel))
        a = m.addAction("Ecke schärfen", self.sharpen)
        a.setEnabled(len(self.sel) >= 2)
        a.setToolTip("Markierte Knoten einer Rundung durch einen spitzen Eckknoten ersetzen (Kanten bis zum Schnittpunkt "
                     "verlängert)")
        m.addAction("Glätten / Knoten reduzieren …", self.smooth_dialog)
        m.addSeparator()
        sm = m.addMenu("Knoten ausrichten")
        sm.setEnabled(len(self.sel) >= 2)
        sm.addAction("Waagerecht (gleiche Höhe)", lambda: self.align("h"))
        sm.addAction("Senkrecht (gleiche Position)", lambda: self.align("v"))
        a = m.addAction("Knoten zusammenführen", self.merge)
        a.setEnabled(len(self.sel) == 2)
        if not self.closed_only:
            a = m.addAction("Segment löschen", self.delete_segment)
            a.setEnabled(len(self.sel) == 2)
        a = m.addAction("Markierte Knoten transformieren …", self.transform_dialog)
        a.setEnabled(bool(self.sel))
        if not self.closed_only:
            m.addSeparator()
            closed = len(self.sel) == 1 and self.subs[next(iter(self.sel))[0]]["closed"]
            a = m.addAction("Teilpfad an diesem Knoten öffnen" if closed else "Teilpfad schließen",
                            self.toggle_closed)
            a.setEnabled(len(self.sel) == 1)
        m.addSeparator()
        if not self.closed_only:
            a = m.addAction("An Knoten trennen", self._split_msg)
            a.setEnabled(bool(self.sel))
            a = m.addAction("Endknoten mit Linie verbinden", self._join_msg)
            a.setEnabled(len(self.sel) == 2)
        a = m.addAction("Kombination aufheben und übernehmen", lambda: self._uncombine(finish))
        a.setEnabled(len(self.subs) > 1)
        a.setToolTip("Jeder Teil (Außenform samt Löchern) wird ein eigenes Objekt bzw. eine eigene Schneidekontur; die "
                     "Teile werden gruppiert")
        m.addSeparator()
        a = m.addAction("Ganzen Teilpfad markieren", self.select_subpath)
        a.setEnabled(bool(self.sel))
        m.addAction("Alle Knoten markieren\tStrg+A", self.select_all)
        m.addSeparator()
        a = m.addAction("Rückgängig\tStrg+Z", self.do_undo)
        a.setEnabled(bool(self.undo))
        a = m.addAction("Wiederholen\tStrg+Y", self.do_redo)
        a.setEnabled(bool(self.redo))
        m.addSeparator()
        m.addAction("Übernehmen\tEnter", lambda: finish(True))
        m.addAction("Abbrechen\tEsc", lambda: finish(False))
        m.exec(gpos)

    def key(self, e):
        """Tasten im Editor; True = verarbeitet."""
        k = e.key()
        mods = e.modifiers()
        ctrl = bool(mods & Qt.ControlModifier)
        if ctrl and k == Qt.Key_Z:
            if mods & Qt.ShiftModifier:
                self.do_redo()
            else:
                self.do_undo()
            return True
        if ctrl and k == Qt.Key_Y:
            self.do_redo()
            return True
        if ctrl and k == Qt.Key_A:
            self.select_all()
            return True
        if k in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
            return True
        step = float(getattr(self, "step_mm", NUDGE_MM) or NUDGE_MM) * 72.0 / 25.4 * \
            (10 if mods & Qt.ShiftModifier else 1) * (0.1 if ctrl else 1)   # 337: wie bei Objekten
        if k == Qt.Key_Left:
            self.nudge(-step, 0)
            return True
        if k == Qt.Key_Right:
            self.nudge(step, 0)
            return True
        if k == Qt.Key_Up:
            self.nudge(0, -step)
            return True
        if k == Qt.Key_Down:
            self.nudge(0, step)
            return True
        return False

    @staticmethod
    def handles_key(e):
        k = e.key()
        mods = e.modifiers()
        if mods & Qt.ControlModifier:
            return k in (Qt.Key_Z, Qt.Key_Y, Qt.Key_A, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down)
        return k in (Qt.Key_Delete, Qt.Key_Backspace, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
                     Qt.Key_Return, Qt.Key_Enter)


class _NodeLayer(QGraphicsItem):
    """Alle Knoten und Griffe in einem Item (Punkt 190): gemalt in Bildschirmpixeln (feste Größe bei jedem Zoom)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self._lines, self._hpts, self._nodes = [], [], []
        self._rect = QRectF()

    def set_data(self, data, margin):
        lines, hpts, nodes = data
        xs = [n[0] for n in nodes] + [h[0] for h in hpts]
        ys = [n[1] for n in nodes] + [h[1] for h in hpts]
        r = QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))).adjusted(-margin, -margin, margin, margin) \
            if xs else QRectF()
        if r != self._rect:
            self.prepareGeometryChange()
            self._rect = r
        self._lines, self._hpts, self._nodes = lines, hpts, nodes
        self.update()

    def boundingRect(self):
        return self._rect

    def paint(self, painter, option, widget=None):
        from PySide6.QtGui import QPainter
        t = painter.worldTransform()
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.Antialiasing, True)
        if self._lines:
            pen = QPen(QColor(90, 90, 90), 1)
            painter.setPen(pen)
            for x0, y0, x1, y1 in self._lines:
                painter.drawLine(t.map(QPointF(x0, y0)), t.map(QPointF(x1, y1)))
        dark, white = QColor(60, 60, 60), QColor(255, 255, 255)
        painter.setPen(QPen(dark, 1))
        for x, y, hot in self._hpts:
            q = t.map(QPointF(x, y))
            painter.setBrush(dark if hot else white)
            painter.drawEllipse(q, 3.5, 3.5)
        if not self._nodes:
            painter.restore()
            return
        # Knoten gesammelt zeichnen: Eckknoten als ein drawRects-Aufruf (Punkt 190)
        ncol = getattr(self, "node_col", COL)
        hover_bg = QColor(220, 230, 255)
        m11, m12, m21, m22, dx, dy = t.m11(), t.m12(), t.m21(), t.m22(), t.dx(), t.dy()
        rects, ells, special, ends = [], [], [], []
        for x, y, corner, sel, hot, end in self._nodes:
            qx, qy = m11 * x + m21 * y + dx, m12 * x + m22 * y + dy
            if end:
                ends.append(QRectF(qx - 7.5, qy - 7.5, 15, 15))
            if sel or hot:
                special.append((qx, qy, corner, sel, hot))
            elif corner:
                rects.append(QRectF(qx - 4.5, qy - 4.5, 9, 9))
            else:
                ells.append(QRectF(qx - 4.5, qy - 4.5, 9, 9))
        painter.setPen(QPen(ncol, 1.2))
        painter.setBrush(white)
        if rects:
            painter.drawRects(rects)
        for r in ells:
            painter.drawEllipse(r)
        for qx, qy, corner, sel, hot in special:
            painter.setPen(QPen(ncol, 1.6 if hot else 1.2))
            painter.setBrush(ncol if sel else hover_bg)
            r = QRectF(qx - 4.5, qy - 4.5, 9, 9)
            if corner:
                painter.drawRect(r)
            else:
                painter.drawEllipse(r)
        if ends:                                     # 294: offene Enden – orangefarbener Rahmen um den Knoten
            pen = QPen(QColor(240, 120, 0), 2.0)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRects(ends)
        painter.restore()


# ---------------------------------------------------------------------------------------------------------------------
# Knoten löschen mit Ausgleich (Punkt 232, seit 1.15.9)
# ---------------------------------------------------------------------------------------------------------------------
def _seg_points(a, b, n=24):
    """Punkte auf dem Segment von Knoten a nach b (ohne Startpunkt)."""
    p0 = (a[0], a[1])
    p3 = (b[0], b[1])
    c1 = a[3] if a[3] is not None else p0
    c2 = b[2] if b[2] is not None else p3
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p3[1]))
    return out


def _fit_cubic(pts, p0, p3):
    """Eine Bézierkurve von p0 nach p3 an die Punkte pts anpassen (kleinste Quadrate, Parameter nach Bogenlänge,
    zweimal nachgebessert). Rückgabe (c1, c2)."""
    import numpy as np
    P = np.asarray([p0] + list(pts), dtype=float)
    d = np.r_[0.0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    if d[-1] < 1e-9:
        return tuple(p0), tuple(p3)
    t = d / d[-1]
    A0, A3 = np.asarray(p0, float), np.asarray(p3, float)
    c1, c2 = A0, A3
    for _it in range(3):
        u = 1 - t
        b0, b1, b2, b3 = u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3
        M = np.column_stack((b1, b2))
        R = P - np.outer(b0, A0) - np.outer(b3, A3)
        sol, *_r = np.linalg.lstsq(M, R, rcond=None)
        c1, c2 = sol[0], sol[1]
        # Parameter auf den nächsten Punkt der Kurve nachziehen (ein Newton-Schritt)
        B = np.outer(b0, A0) + np.outer(b1, c1) + np.outer(b2, c2) + np.outer(b3, A3)
        d1 = 3 * (np.outer(u * u, c1 - A0) + np.outer(2 * u * t, c2 - c1) + np.outer(t * t, A3 - c2))
        d2 = 6 * (np.outer(u, c2 - 2 * c1 + A0) + np.outer(t, A3 - 2 * c2 + c1))
        diff = B - P
        num = (diff * d1).sum(axis=1)
        den = (d1 * d1).sum(axis=1) + (diff * d2).sum(axis=1)
        step = np.where(np.abs(den) > 1e-12, num / np.where(np.abs(den) > 1e-12, den, 1.0), 0.0)
        t = np.clip(t - step, 0.0, 1.0)
        t[0], t[-1] = 0.0, 1.0
    return (float(c1[0]), float(c1[1])), (float(c2[0]), float(c2[1]))


def _bridge(sub, dele):
    """Vor dem Löschen der Knoten dele eines Teilpfads: zwischen den stehenbleibenden Nachbarn eine Kurve, die dem
    bisherigen Verlauf über die gelöschten Knoten folgt; die Nachbarn werden spitze Knoten. Nur Geraden → Gerade."""
    nodes = sub["nodes"]
    n = len(nodes)
    kept = [k for k in range(n) if k not in dele]
    if len(kept) < 2:
        return
    pairs = list(zip(kept[:-1], kept[1:]))
    if sub["closed"]:
        pairs.append((kept[-1], kept[0] + n))
    for i, j in pairs:
        if j - i <= 1:
            continue
        chain = [nodes[k % n] for k in range(i, j + 1)]
        straight = all(chain[q][3] is None and chain[q + 1][2] is None for q in range(len(chain) - 1))
        a, b = nodes[i % n], nodes[j % n]
        if straight:
            a[3] = None
            b[2] = None
        else:
            pts = []
            for q in range(len(chain) - 1):
                pts += _seg_points(chain[q], chain[q + 1])
            c1, c2 = _fit_cubic(pts, (a[0], a[1]), (b[0], b[1]))
            a[3], b[2] = c1, c2
        a[4] = "corner"
        b[4] = "corner"

