"""Objektmanager (Punkt 204, Stufe 1, seit 1.15.2): Übersicht aller Objekte der aktuellen Seite in Stapelreihenfolge
(oben = vorne, wie CorelDRAW) mit Art, Farben, Größe und Kennzeichen; Gruppen und Wörter aufklappbar, PrimeView-
Schneidekonturen als eigener Knoten. Auswahl synchron mit der Seite, Rechtsklick = Objektmenü, Doppelklick = Knoten
bearbeiten. Nur Ansicht/Auswahl – die Datei ändert sich dadurch nicht."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

MM = 25.4 / 72.0
KIND = {"fill": "Fläche", "stroke": "Kontur", "both": "Fläche+Kontur", "image": "Bild", "shade": "Verlauf",
        "text": "Text (nicht in Kurven)"}
MAX_ROWS = 5000
ROLE = Qt.UserRole


def _swatch(fill, stroke):
    pm = QPixmap(18, 14)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setPen(QColor(120, 120, 120))
    if fill is not None:
        p.setBrush(QColor(*fill))
    else:
        p.setBrush(Qt.NoBrush)
    p.drawRect(1, 1, 15, 11)
    if stroke is not None:
        pen = p.pen()
        pen.setColor(QColor(*stroke))
        pen.setWidth(3)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(2, 2, 13, 9)
    p.end()
    return QIcon(pm)


class ObjectManager(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self._key = None
        self._guard = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        row = QHBoxLayout()
        self.head = QLabel("")
        self.head.setObjectName("muted")
        row.addWidget(self.head, 1)
        lay.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Objekt", "Größe", "Farbe"])
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        hd = self.tree.header()
        hd.setSectionResizeMode(0, QHeaderView.Interactive)
        hd.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.setColumnWidth(0, 170)          # 246: Beschreibungszeilen laufen über die ganze Breite
        hd.setStretchLastSection(True)
        self.tree.itemSelectionChanged.connect(self._on_tree_sel)
        self.setMinimumWidth(300)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemDoubleClicked.connect(self._dbl)
        lay.addWidget(self.tree, 1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.refresh)

    # ------------------------------------------------------------------
    def patch_hint(self, ref, idxs):
        """224 (3): nach einer Bearbeitung mit unveränderter Reihenfolge nur die Zeilen idxs neu füllen."""
        self._hint = (ref.uid, ref.src, ref.index, frozenset(i for i in idxs if isinstance(i, int)))

    def _try_patch(self, cv, it, po, mapper, gs, key):
        h = getattr(self, "_hint", None)
        self._hint = None
        old = self._key
        if h is None or old is None or not getattr(self, "_rows", None):
            return False
        if h[:3] != (it.ref.uid, it.ref.src, it.ref.index) or old[0] != key[0] or old[3] != key[3] \
                or old[5] != key[5] or old[7] != key[7] or old[8] != key[8] or old[10] != key[10] \
                or old[12] != key[12]:
            return False
        rows = self._rows
        if any(i not in rows or not (0 <= i < len(po.objs)) for i in h[3]):
            return False
        media = self._page_media(it, po)
        doc = self.win.doc
        locked = set(doc.locked_of(it.ref.src, it.ref.index)) if hasattr(doc, "locked_of") else set()
        assigned = self._assigned(it, po)
        self._repl = self._repl_rules(it.ref.src)
        for i in h[3]:
            new = self._obj_item(po, po.objs[i], mapper, media, locked, assigned)
            row = rows[i]
            for c in range(3):
                row.setText(c, (getattr(self, "_box_prefix", {}).get(i, "") if c == 0 else "") + new.text(c))
                row.setToolTip(c, new.toolTip(c))
                row.setForeground(c, new.foreground(c))
            row.setIcon(0, new.icon(0))
        self.head.setText(self.head.text())
        return True

    def schedule(self, ms=120):
        if self.isVisible():
            self._timer.start(ms)

    def showEvent(self, e):
        super().showEvent(e)
        self._key = None
        self.schedule(0)

    def _ctx(self):
        w = self.win
        if not w.doc or getattr(w.doc, "viewer", False):      # 255: Viewer-Modus
            return None
        cv = w.active
        it = cv.current_item() if cv is not None else None
        if it is None:
            return None
        if not self._ready(w.doc.sources[it.ref.src].path, it.ref.index):
            return "busy"                       # 326: Analyse läuft im Hintergrund
        try:
            po, mapper = cv.obj_context(it)
        except Exception:
            return None
        return cv, it, po, mapper

    def _ready(self, path, index):
        """326: Objekte der Seite schon analysiert? Sonst die Analyse im Hintergrund starten (große Seiten mit
        Zehntausenden Objekten brauchen dafür viele Sekunden – das Fenster soll dabei nicht stehen)."""
        import threading
        from . import objsel
        if objsel.is_cached(path, index):
            return True
        job = getattr(self, "_bg", None)
        if job is not None and job[0] == (path, index) and job[1].is_alive():
            return False
        if job is not None and job[0] == (path, index) and not job[1].is_alive():
            self._bg = None                     # fertig (oder fehlgeschlagen) – jetzt normal laden
            return True

        def run():
            try:
                objsel.page_objects(path, index)
            except Exception:
                pass
        t = threading.Thread(target=run, daemon=True, name="objmgr-analyse")
        self._bg = ((path, index), t)
        t.start()
        return False

    def refresh(self, force=False):
        if not self.isVisible():
            return
        c = self._ctx()
        if c == "busy":
            self.tree.clear()
            self.head.setText("Objekte der Seite werden analysiert …")
            self._key = None
            self.schedule(400)
            return
        if c is None:
            self.tree.clear()
            self.head.setText("Kein Dokument")
            self._key = None
            return
        cv, it, po, mapper = c
        doc = self.win.doc
        si, pi = it.ref.src, it.ref.index
        try:
            gs = doc.groups_of(si, pi)[0]
        except Exception:
            gs = ()
        try:
            units = cv._cut_units(it)
        except Exception:
            units = []
        key = (it.ref.uid, si, pi, it.ref.rot, doc.gen, len(po.objs), id(po), tuple(map(repr, gs)), len(units),
               frozenset(doc.locked_of(si, pi)) if hasattr(doc, "locked_of") else None, doc.box,
               frozenset((k, frozenset(map(repr, v))) for k, v in doc.sel_rules.items() if k[0] == si and k[1] == pi),
               frozenset(doc.rules.items()) if isinstance(doc.rules, dict) else None)
        if key == self._key and not force:
            self.sync()
            return
        if not force:
            try:
                if self._try_patch(cv, it, po, mapper, gs, key):
                    self._key = key
                    self.sync()
                    return
            except Exception:
                pass
        self._key = key
        self._build(cv, it, po, mapper, gs, units)
        self.sync()

    def _page_media(self, it, po):
        from . import outline
        src = self.win.doc.sources[it.ref.src]
        e = (getattr(src, "all_rect", None) or {}).get(it.ref.index)
        if e:
            return e[0]
        try:
            return outline.display_box(po.info, "media")
        except Exception:
            return None

    # Kennzeichen: Kurzzeichen hinter dem Namen, Klartext im Tooltip (208)
    MARK = {"lock": ("🔒", "gesperrt"), "hidden": ("◌", "unsichtbar (Deckkraft 0)"),
            "pvh": ("⊝", "ausgeblendet (PrimeView) – wird nicht gezeigt, gedruckt oder übergeben; Rechtsklick › "
                         "„Einblenden“"),
            "out": ("⇱", "außerhalb der Seite"), "over": ("⇱", "ragt über die Seite"),
            "cut": ("✂", "Schneidekontur (Spotfarbe in der Datei)"), "white": ("W", "Weiß (Spotfarbe in der Datei)"),
            "varnish": ("V", "Varnish/Lack (Spotfarbe in der Datei)"),
            "clipped": ("⊘", "vollständig beschnitten – unsichtbar (z. B. Rest einer platzierten Grafik außerhalb ihres "
                             "Rahmens); entfernen: Rechtsklick auf die Seite › „Weggeschnittene Objekte entfernen“")}

    def _assigned(self, it, po):
        """Zuweisungen von PrimeView je Objekt (209): {Objekt: [(Art c/w/g, Schlüssel, Text)]} aus der Objektauswahl
        und aus Farbregeln („Farben ersetzen“)."""
        from . import objsel, recolor
        doc = self.win.doc
        si, pi = it.ref.src, it.ref.index
        out = {}
        shapes = getattr(doc, "sel_shape", {}) or {}
        for k, v in doc.sel_rules.items():
            if k[0] != si or k[1] != pi or k[2] not in (recolor.CUT, recolor.WHITE, recolor.GLOSS) or not v:
                continue
            sb = None
            if k[2] == recolor.CUT and k in shapes:          # Form-Kontur (233): nur das Objekt, das sie trägt
                try:
                    from . import cutshape
                    sb = cutshape.geom(shapes[k]).bounds
                except Exception:
                    sb = None
            for x in v:
                b = objsel.base_index(x) if not isinstance(x, int) else x
                if not isinstance(b, int):
                    continue
                how = "sel"
                if sb is not None and 0 <= b < len(po.objs):
                    g = po.objs[b].geom
                    tol = 2.0
                    if g is None or g.is_empty:
                        how = "inside"
                    else:
                        ob = g.bounds
                        if not (sb[0] >= ob[0] - tol and sb[1] >= ob[1] - tol and sb[2] <= ob[2] + tol
                                and sb[3] <= ob[3] + tol):
                            how = "inside"           # liegt nur innerhalb der Kontur (z. B. Linie übernommen)
                out.setdefault(b, []).append((k[2], k, how))
        rules = doc._src_rules(si, doc.rules) if isinstance(doc.rules, dict) else {}   # ICC-Schlüssel der Quelle (226)
        rk = [(ck, use) for (ck, use) in rules if use in (recolor.CUT, recolor.WHITE, recolor.GLOSS)]
        if rk:
            for o in po.objs:
                for ck, use in rk:
                    try:
                        if recolor.scol_matches(o.fcol, ck) or recolor.scol_matches(o.scol, ck):
                            out.setdefault(o.idx, []).append((use, (ck, use, rules.get((ck, use))), "rule"))
                    except Exception:
                        continue
        return out

    def _repl_rules(self, si):
        from . import objsel
        return objsel.replace_rules(self.win.doc, si)

    def _repl_of(self, col, stroke):
        """Ersatzfarbe einer Objektfarbe: (Text, RGB oder None) bzw. None (226)."""
        from . import objsel
        return objsel.replacement(col, stroke, getattr(self, "_repl", ()))

    @staticmethod
    def _assign_text(use, key, how):
        from . import recolor
        if use == recolor.CUT:
            t = "Schneidekontur"
            try:
                if how == "sel":
                    off = float(key[5] or 0)
                    t += f" {off:g} mm".replace(".", ",") if off else " auf der Kante"
                    t += f" ({key[3]})" if key[3] else ""
            except Exception:
                pass
        else:
            t = "Weiß" if use == recolor.WHITE else "Lack"
            if how == "sel" and len(key) > 3 and key[3]:
                t += f" ({key[3]})"
            sp = ObjectManager._finish_spec(key, how)       # 284: Methode
            if sp is not None:
                from . import finishgen
                t += " – " + finishgen.describe(sp[0], sp[1])
        return t + (" – aus Farbregel" if how == "rule" else "")

    @staticmethod
    def _finish_spec(key, how):
        """284: (spec, Spread mm) einer Weiß/Lack-Zuordnung oder None (Shape 100 %, 0 mm)."""
        from . import finishgen
        try:
            if how == "sel" and len(key) > 6 and finishgen.is_spec(key[6]):
                return key[6], float(key[5] or 0.0)
            if how == "rule" and len(key) > 2 and isinstance(key[2], tuple) and len(key[2]) > 2:
                v = key[2]
                if finishgen.is_spec(v[2]):
                    return v[2], float(v[3] or 0.0) if len(v) > 3 else 0.0
        except Exception:
            pass
        return None

    @staticmethod
    def _assign_sym(use, key, how):
        from . import recolor, finishgen
        base = {recolor.CUT: "✂", recolor.WHITE: "W", recolor.GLOSS: "V"}[use]
        sp = ObjectManager._finish_spec(key, how) if use != recolor.CUT else None
        if sp is not None:
            ab = finishgen.describe(sp[0], sp[1], short=True)
            if ab:
                base += "·" + ab.replace(" %", "%")
        return base

    def _obj_item(self, po, o, mapper, media, locked, assigned):
        from . import objsel, outline
        name = KIND.get(o.kind, o.kind)
        if o.kind == "image":
            inf = getattr(o, "imginfo", None) or {}
            if getattr(o, "px", None):
                name = f"Bild {o.px[0]} × {o.px[1]} px"
            elif inf.get("text"):
                name = "Bild " + inf["text"].split(",")[0]
        elif o.kind in ("stroke", "both") and getattr(o, "lw", None):
            name += f" {o.lw * MM:.2f} mm".replace(".", ",")
        fcol = getattr(o, "fcol", None) if o.kind in ("fill", "both", "text") else None
        scol = getattr(o, "scol", None) if o.kind in ("stroke", "both") else None
        if o.kind == "fill" and fcol is None:
            fcol = getattr(o, "color", None)
        parts = [t for t in (objsel.color_text(fcol) if fcol else "", objsel.color_text(scol) if scol else "") if t]
        rf = self._repl_of(fcol, False) if fcol else None     # Ersatzfarbe aus „Farben ersetzen“ (226)
        rs = self._repl_of(scol, True) if scol else None
        if rf or rs:
            parts = []
            for col, r, what in ((fcol, rf, "Fläche"), (scol, rs, "Kontur")):
                if not col:
                    continue
                t = objsel.color_text(col)
                parts.append(f"{t} → {r[0]}" if r else t)
        marks = []
        if o.idx in locked:
            marks.append("lock")
        if getattr(o, "pvh", False):                         # 253
            marks.append("pvh")
        elif not getattr(o, "visible", True):
            marks.append("hidden")
        size = ""
        g = o.geom
        if (g is None or g.is_empty) and o.kind in ("fill", "stroke", "both", "image", "shade") \
                and getattr(o, "visible", True):
            marks.append("clipped")                         # 220
        if g is not None and not g.is_empty:
            b = g.bounds
            p0, p1 = mapper((b[0], b[1])), mapper((b[2], b[3]))
            size = f"{abs(p1[0] - p0[0]) * MM:.1f} × {abs(p1[1] - p0[1]) * MM:.1f} mm".replace(".", ",")
            if media is not None:
                if b[2] < media[0] or b[0] > media[2] or b[3] < media[1] or b[1] > media[3]:
                    marks.append("out")
                elif b[0] < media[0] - 0.5 or b[1] < media[1] - 0.5 or b[2] > media[2] + 0.5 or b[3] > media[3] + 0.5:
                    marks.append("over")
        try:
            for col in (scol, fcol):
                fam = col[0] if col else None
                nm = str(fam[1]).lstrip("/") if isinstance(fam, tuple) and fam and fam[0] == "Sep" else None
                if nm:
                    if outline.is_cut_name(nm):
                        marks.append("cut")
                    else:
                        fk = outline.finish_kind(nm)
                        if fk in ("white", "varnish"):
                            marks.append(fk)
        except Exception:
            pass
        sym = [self.MARK[m][0] for m in dict.fromkeys(marks)]
        tips = [self.MARK[m][1] for m in dict.fromkeys(marks)]
        for use, key, how in assigned.get(o.idx, []):      # Zuweisungen von PrimeView (209)
            if how == "inside":                             # 233: kein Kennzeichen, nur Hinweis
                tips.append("liegt innerhalb einer Schneidekontur (Überfüllung/Zuschnitt), selbst ohne Kontur")
                continue
            sym.append(self._assign_sym(use, key, how))
            tips.append(self._assign_text(use, key, how) + (" – zugewiesen über PrimeView" if how == "sel" else ""))
        sym = list(dict.fromkeys(sym))
        label = name + ("   " + " ".join(sym) if sym else "")
        item = QTreeWidgetItem([label, size, " · ".join(parts)])
        tip = [name] + ([size] if size else []) + parts + tips
        for c in range(3):
            item.setToolTip(c, "\n".join(tip))
        if rf or rs:
            tip.append("→ Ersatzfarbe aus „Farben ersetzen“")
            for c in range(3):
                item.setToolTip(c, "\n".join(tip))
        try:
            fr = objsel.color_rgb(fcol) if fcol else None
            sr = objsel.color_rgb(scol) if scol else None
            if rf:
                fr = rf[1]
            if rs:
                sr = rs[1]
            if fr is not None or sr is not None:
                item.setIcon(0, _swatch(fr[:3] if fr else None, sr[:3] if sr else None))
        except Exception:
            pass
        item.setData(0, ROLE, ("obj", o.idx))
        if not getattr(o, "visible", True):
            for c in range(3):
                item.setForeground(c, QColor(140, 140, 140))
        return item

    def _build(self, cv, it, po, mapper, gs, units):
        from . import groups as G
        from . import recolor
        self._guard = True
        try:
            self.tree.clear()
            self._rows = {}
            doc = self.win.doc
            si, pi = it.ref.src, it.ref.index
            locked = doc.locked_of(si, pi) if hasattr(doc, "locked_of") else set()
            free, _split = cv.split_of(it)
            media = self._page_media(it, po)
            assigned = self._assigned(it, po)
            self._repl = self._repl_rules(it.ref.src)
            objs = po.objs
            n = len(objs)
            # Gruppenknoten (verschachtelt)
            gnode = {}
            for gid, _p, items in gs:
                lv = {G._base(x) for x in G.leaves(gs, gid)}
                lv = {x for x in lv if isinstance(x, int) and 0 <= x < n}
                node = QTreeWidgetItem([f"Gruppe ({G.count_units(gs, gid)} Elemente)", "", ""])
                node.setData(0, ROLE, ("group", gid, frozenset(lv)))
                gnode[gid] = node
            owner = {}
            for gid, _p, items in gs:
                for x in items:
                    b = G._base(x)
                    if isinstance(b, int):
                        owner.setdefault(b, gid)
            # Text › Wort › Buchstaben (207): Wörter je Textblock (BT … ET); ohne Blocknummer aufeinanderfolgende
            # Wörter gleicher Farbe
            words = {}
            for o in objs:
                if o.word is not None and o.idx not in owner and o.word not in free:
                    words.setdefault(o.word, []).append(o.idx)
            wblock, prev = {}, None
            for o in objs:
                if o.word is None or o.word not in words:
                    prev = None if o.word is None else prev
                    continue
                if o.word in wblock:
                    continue
                if o.tblock is not None:
                    wblock[o.word] = ("b", o.tblock)
                else:
                    if prev is not None and prev[1] == repr(o.fcol):
                        wblock[o.word] = prev[0]
                    else:
                        wblock[o.word] = ("c", o.word)
                    prev = (wblock[o.word], repr(o.fcol))
            blocks = {}
            for w, b in wblock.items():
                blocks.setdefault(b, []).append(w)
            wtext = {}
            for o in objs:
                if o.word is not None and o.wtext and o.word not in wtext:
                    wtext[o.word] = o.wtext
            wnode, bnode = {}, {}
            for w, idxs in words.items():
                if len(idxs) < 2 and len(blocks.get(wblock.get(w), ())) < 2:
                    continue
                t = wtext.get(w)
                node = QTreeWidgetItem([f"„{t}“" if t else f"Wort ({len(idxs)} Buchstaben)", "", ""])
                node.setData(0, ROLE, ("word", w, frozenset(idxs)))
                node.setToolTip(0, f"Wort aus {len(idxs)} Buchstaben (Flächen)")
                wnode[w] = node
            for b, ws in blocks.items():
                if len(ws) < 2:
                    continue
                ws = sorted(ws)
                txt = " ".join(wtext.get(w, "") for w in ws).strip()
                allidx = frozenset(i for w in ws for i in words.get(w, ()))
                lab = f"Text „{txt[:40]}{'…' if len(txt) > 40 else ''}“" if txt else f"Text ({len(ws)} Wörter)"
                node = QTreeWidgetItem([lab, "", ""])
                node.setData(0, ROLE, ("text", b, allidx))
                node.setToolTip(0, f"Textblock mit {len(ws)} Wörtern" + (f":\n{txt}" if txt else ""))
                bnode[b] = node
            top, placed_g, placed_w, placed_b = [], set(), set(), set()
            count = 0
            for o in reversed(objs):
                if count >= MAX_ROWS:
                    break
                item = self._obj_item(po, o, mapper, media, locked, assigned)
                self._rows[o.idx] = item
                count += 1
                gid = owner.get(o.idx)
                if gid is not None and gid in gnode:
                    gnode[gid].addChild(item)
                    g = gid
                    while g is not None:
                        p = G.parent_of(gs, g)
                        if g not in placed_g:
                            placed_g.add(g)
                            if p is None or p not in gnode:
                                top.append(gnode[g])
                            else:
                                gnode[p].addChild(gnode[g])
                        g = p
                elif o.word is not None and (o.word in wnode or wblock.get(o.word) in bnode):
                    w = o.word
                    b = wblock.get(w)
                    parent = wnode.get(w)
                    if parent is not None:
                        parent.addChild(item)
                    if w not in placed_w:
                        placed_w.add(w)
                        if b in bnode:
                            bnode[b].addChild(parent if parent is not None else item)
                            if b not in placed_b:
                                placed_b.add(b)
                                top.append(bnode[b])
                        elif parent is not None:
                            top.append(parent)
                    elif parent is None and b in bnode:
                        bnode[b].addChild(item)
                else:
                    top.append(item)
            def _first(x):
                d = x.data(0, ROLE) or ()
                if d and d[0] == "obj":
                    return d[1]
                if d and d[0] in ("word", "text", "group", "box") and d[-1]:
                    return min(d[-1])
                return 0
            for node in list(bnode.values()) + list(wnode.values()):   # im Text: Lesereihenfolge
                kids = [node.takeChild(0) for _ in range(node.childCount())]
                node.addChildren(sorted(kids, key=_first))
            self.tree.addTopLevelItems(top)
            self._box_prefix = {}
            try:                                            # 210 Stufe 2 (6): Behälter als Knoten
                for bx in self.win._box_tree_of(it):
                    self._nest_box(bx)
            except Exception:
                pass
            # zugewiesene Schneidekonturen/Weiß/Lack als Unterpunkt des obersten Objekts der Zuweisung (209)
            from . import objsel
            unit_of = {}
            for u in units:
                if u.get("kind") == "sel":
                    for k in (u.get("keys") or [u.get("key")]):
                        unit_of.setdefault(k, []).append(u["id"])
            attached = set()
            for k, v in doc.sel_rules.items():
                if k[0] != si or k[1] != pi or k[2] not in (recolor.CUT, recolor.WHITE, recolor.GLOSS) or not v:
                    continue
                bs = [objsel.base_index(x) if not isinstance(x, int) else x for x in v]
                bs = [b for b in bs if isinstance(b, int) and b in self._rows]
                # 233: Form-Kontur nur unter dem Objekt, das sie trägt – sonst bei „Schneidekonturen ohne Objekt“
                bs = [b for b in bs if any(kk == k and h_ != "inside" for _u, kk, h_ in assigned.get(b, []))]
                if not bs:
                    continue
                host = self._rows[max(bs)]
                sub = QTreeWidgetItem([self._assign_text(k[2], k, "sel"), "", ""])
                sub.setForeground(0, QColor(230, 0, 126) if k[2] == recolor.CUT else
                                  (QColor(40, 170, 160) if k[2] == recolor.WHITE else QColor(220, 120, 150)))
                ids = unit_of.get(k, [])
                if k[2] == recolor.CUT and ids:
                    sub.setData(0, ROLE, ("cutunits", frozenset(ids)))
                    attached |= set(ids)
                else:
                    sub.setData(0, ROLE, ("assign", frozenset(bs)))
                sub.setToolTip(0, f"Zuweisung von PrimeView für {len(bs)} Objekt(e) – Klick markiert, Rechtsklick "
                                  "bearbeitet bzw. entfernt")
                host.insertChild(0, sub)
            rest = [u for u in units if u["id"] not in attached]
            if rest:
                cn = QTreeWidgetItem([f"Schneidekonturen ohne eigenes Objekt ({len(rest)})", "", ""])
                cn.setData(0, ROLE, ("cuts", frozenset(u["id"] for u in rest)))
                for k_, u in enumerate(rest):
                    key = u.get("key")
                    nm = str(key[3]) if u.get("kind") == "sel" and isinstance(key, tuple) and len(key) > 3 else ""
                    src = {"sel": "Form-Kontur", "color": "aus Farbregel", "file": "Linie in der Datei"}.get(
                        u.get("kind"), "")
                    ci = QTreeWidgetItem([f"Kontur {k_ + 1} – {src}" if src else f"Kontur {k_ + 1}", "", nm])
                    ci.setData(0, ROLE, ("cut", u["id"]))
                    cn.addChild(ci)
                self.tree.insertTopLevelItem(0, cn)
            self._span_text_rows()
            hidden = len(objs) - count
            pg = doc.pages.index(it.ref) + 1 if it.ref in doc.pages else "?"
            self.head.setText(f"Seite {pg}: {len(objs)} Objekt(e)" + (f", {len(units)} Schneidekontur(en)" if units else "")
                              + (f" – nur die vorderen {MAX_ROWS} angezeigt" if hidden > 0 else "")
                              + " · oben = vorne")
        finally:
            self._guard = False

    def _detach(self, row):
        p = row.parent()
        if p is not None:
            p.removeChild(row)
        else:
            k = self.tree.indexOfTopLevelItem(row)
            if k >= 0:
                self.tree.takeTopLevelItem(k)
        return row

    def _nest_box(self, bx):
        """Behälter (210): Inhalt und Kontur-Kopie unter die Behälterform; ohne sichtbare Form (215, übernommene
        Bildrahmen) ein eigener Knoten „Behälter“."""
        rows = self._rows
        conts = [i for i in sorted(bx["contents"], reverse=True) if i in rows]
        strokes = [i for i in sorted(bx["strokes"], reverse=True) if i in rows]
        if not conts:
            return
        host = rows.get(bx.get("container"))
        if host is None:
            first = rows[conts[0]]
            host = QTreeWidgetItem([f"Behälter ohne sichtbare Form ({len(conts)} Inhalt)", "", ""])
            host.setData(0, ROLE, ("box", None, frozenset(bx["contents"])))
            host.setToolTip(0, "Behälter (Beschneidung ohne eigene Form, z. B. übernommener Bildrahmen) – Klick "
                               "markiert den Inhalt, Doppelklick auf der Seite bearbeitet ihn")
            p = first.parent()
            if p is not None:
                p.insertChild(p.indexOfChild(first), host)
            else:
                self.tree.insertTopLevelItem(self.tree.indexOfTopLevelItem(first), host)
        else:
            self._box_prefix[bx["container"]] = "Behälter: "
            host.setText(0, "Behälter: " + host.text(0))
            gp = host.parent()
            d = gp.data(0, ROLE) if gp is not None else None
            parts = set(bx["contents"]) | set(bx["strokes"]) | {bx["container"]}
            if d and d[0] == "group" and set(d[2]) == parts:
                gp.setText(0, "Behälter-Gruppe")
        for i in strokes:
            r = self._detach(rows[i])
            self._box_prefix[i] = "Kontur des Behälters: "
            r.setText(0, "Kontur des Behälters: " + r.text(0))
            host.addChild(r)
        for i in conts:
            r = self._detach(rows[i])
            self._box_prefix[i] = "Inhalt: "
            r.setText(0, "Inhalt: " + r.text(0))
            host.addChild(r)

    def _span_text_rows(self):
        """246: Zeilen nur mit Beschreibungstext (Größe und Farbe leer) über die ganze Breite."""
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        itr = QTreeWidgetItemIterator(self.tree)
        while itr.value():
            x = itr.value()
            if not x.text(1) and not x.text(2):
                x.setFirstColumnSpanned(True)
            itr += 1

    # ------------------------------------------------------------------
    def sync(self):
        """Markierung der Seite in die Liste übernehmen."""
        c = self._ctx()
        if c is None or c == "busy" or not getattr(self, "_rows", None):
            return
        cv, it, po, _m = c
        from . import objsel
        sel = cv.obj_selection()
        want = set()
        if sel is not None and sel[0].ref.uid == it.ref.uid:
            want = {objsel.base_index(i) for i in sel[2]}
        self._guard = True
        try:
            self.tree.clearSelection()
            first = None
            for idx in want:
                item = self._rows.get(idx)
                if item is None:
                    continue
                item.setSelected(True)
                p = item.parent()
                while p is not None:
                    p.setExpanded(True)
                    p = p.parent()
                if first is None or idx > first[0]:
                    first = (idx, item)
            if first is not None:
                self.tree.scrollToItem(first[1])
        finally:
            self._guard = False

    def _on_tree_sel(self):
        if self._guard:
            return
        c = self._ctx()
        if c is None or c == "busy":
            return
        cv, it, po, _m = c
        objs, cuts = set(), set()
        for item in self.tree.selectedItems():
            d = item.data(0, ROLE)
            if not d:
                continue
            if d[0] == "obj":
                objs.add(d[1])
            elif d[0] in ("group", "word", "text", "box"):
                objs |= set(d[2])
            elif d[0] == "assign":
                objs |= set(d[1])
            elif d[0] == "cut":
                cuts.add(d[1])
            elif d[0] in ("cuts", "cutunits"):
                cuts |= set(d[1])
        w = self.win
        if objs or cuts:
            if not w._obj_tool():
                w.a_select.setChecked(True)
        if cuts and not objs:
            cv.set_cut_selection(it, cuts)
        elif objs:
            free, split = cv.split_of(it)
            from . import objsel
            items = set()
            for i in objs:                                 # aufgehobene Kombination: Teile statt Objekt
                if i in split and 0 <= i < len(po.objs):
                    items |= {y[0] for y in objsel._items_of(po, po.objs[i], split, cv.combos_of(it))}
                else:
                    items.add(i)
            cv.set_obj_selection(it, items)
        else:
            cv.clear_obj_selection()
        w.active = cv

    def _menu(self, pos):
        c = self._ctx()
        if c is None or c == "busy":
            return
        cv, _it, _po, _m = c
        gpos = self.tree.viewport().mapToGlobal(pos)
        if cv.obj_selection() is not None:
            self.win._obj_menu(cv, gpos)
        elif cv.cut_selection() is not None:
            self.win._cut_menu(cv, gpos)

    def _dbl(self, item, _col):
        d = item.data(0, ROLE)
        if d and d[0] == "obj":
            c = self._ctx()
            if c is not None and c != "busy":
                self.win._edit_nodes_here(c[0])
