"""Dokumentmodell: Seitenliste aus einer oder mehreren Quell-PDFs, Rückgängig, Speichern.

Angezeigt wird mit PyMuPDF, gespeichert mit pikepdf: Seiten werden nur umsortiert,
gelöscht, gedreht oder aus anderen PDFs übernommen – der Seiteninhalt (Bilder, Schriften,
Spotfarben, Output Intent, Ebenen) bleibt unverändert.
"""
import math
import itertools
import json
import os
import shutil
import tempfile
from dataclasses import dataclass

import pikepdf

from . import boxes as pboxes
from . import recolor

_uid = itertools.count(1)


@dataclass(frozen=True)
class PageRef:
    uid: int          # eindeutig je Seite in diesem Dokument (für Cache/Miniaturen)
    src: int          # Quelle (Index in Document.sources)
    index: int        # Seitennummer in der Quelle (0-basiert)
    rot: int = 0      # zusätzliche Drehung (0/90/180/270)

    def rotated(self, delta):
        return PageRef(self.uid, self.src, self.index, (self.rot + delta) % 360)


class Source:
    def __init__(self, path, n_pages, boxes, labels=None):
        self.path = os.path.abspath(path)
        self.labels = labels or [""] * n_pages   # PDF-eigene Seitennummern (Page Labels)
        self.n_pages = n_pages
        self.boxes = boxes            # PageBoxes je Seite (Media-, Crop-, TrimBox, /Rotate)
        self.rotations = [b.prot for b in boxes]
        self.view_path = self.path    # Datei für Anzeige/Speichern (mit ersetzten Farben: Kopie)
        self.scan = None              # recolor.SourceScan (erst bei Bedarf)
        self.variants = {}            # Regeln (frozenset) -> Pfad der Kopie mit ersetzten Farben
        self.view_boxes = {}          # Seite -> PageBoxes der Anzeige-Kopie, wo sie erweitert wurde (Punkt 134)
        self.disp_path = self.path    # nur Anzeige: wie view_path, in der Ansicht „Alles“ mit erweiterten Boxen (202)
        self.all_rect = {}            # Seite -> (MediaBox vorher, MediaBox der Anzeige) in PDF-Koordinaten (202)
        self.oi_from = self.path      # 329: Datei, deren Output Intent neue Seitenfassungen übernehmen


def read_source(path, password=None):
    import pymupdf
    doc = pymupdf.open(path)
    try:
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise PermissionError("passwortgeschützt")
        bxs = [pboxes.read(doc, p) for p in doc]
        labels = [""] * len(bxs)
        try:
            if doc.get_page_labels():
                labels = [(p.get_label() or "").strip() for p in doc]
        except Exception:
            pass
        return Source(path, len(bxs), bxs, labels)
    finally:
        doc.close()


def _inside_media(fdoc, i, mb, tol=0.5, maxpx=2000):
    """325 (seit 1.16.21): Liegt der sichtbare Inhalt der Seite i (MuPDF-Dokument) innerhalb mb (MediaBox im
    PDF-Benutzerraum, ± tol)? True = sicher innerhalb, None = unklar (dann die genaue Objektanalyse).
    Erst die Begrenzungen aller Zeichenbefehle (ohne Beschneidung, daher eine Obermenge); ragen sie über die Seite,
    wird der Bereich mit Alphakanal gerendert – Beschneidungen und Unsichtbares zählen dann nicht mit."""
    try:
        import pymupdf as fitz
        import numpy as np
        pg = fdoc[i]
        if pg.rotation:
            pg.set_rotation(0)
        inv = ~pg.transformation_matrix
        x0 = y0 = float("inf")
        x1 = y1 = float("-inf")
        n = 0
        for ty, r in pg.get_bboxlog():
            if ty.startswith("ignore"):
                continue
            q = fitz.Rect(r) * inv
            if q.is_empty and q.width == 0 and q.height == 0:
                continue
            x0, y0, x1, y1 = min(x0, q.x0), min(y0, q.y0), max(x1, q.x1), max(y1, q.y1)
            n += 1
        if n == 0:
            return True
        if x0 >= mb[0] - tol and y0 >= mb[1] - tol and x1 <= mb[2] + tol and y1 <= mb[3] + tol:
            return True
        big = 1e5
        if min(x0, y0) < -big or max(x1, y1) > big:
            return None
        R = (min(x0, mb[0]) - 2, min(y0, mb[1]) - 2, max(x1, mb[2]) + 2, max(y1, mb[3]) + 2)
        pg.set_mediabox(fitz.Rect(*R))
        tm = pg.transformation_matrix
        dl = None
        e = (mb[0] - tol, mb[1] - tol, mb[2] + tol, mb[3] + tol)
        strips = [(R[0], R[1], e[0], R[3]), (e[2], R[1], R[2], R[3]),       # links, rechts
                  (e[0], R[1], e[2], e[1]), (e[0], e[3], e[2], R[3])]       # unten, oben (zwischen den Seiten)
        for sx0, sy0, sx1, sy1 in strips:
            if sx1 - sx0 <= 0.01 or sy1 - sy0 <= 0.01:
                continue
            if not (x0 < sx1 and x1 > sx0 and y0 < sy1 and y1 > sy0):
                continue                         # keine Zeichenbefehle in diesem Streifen
            clip = fitz.Rect(sx0, sy0, sx1, sy1) * tm
            zoom = max(0.02, min(4.0, math.sqrt(maxpx * maxpx / max(clip.width * clip.height, 1.0))))
            if dl is None:
                dl = pg.get_displaylist()        # Seite nur einmal interpretieren, dann je Streifen ausgeben
            pm = dl.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=True)
            if pm.w == 0 or pm.h == 0:
                continue
            a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, pm.n)[..., -1]
            if (a > 0).any():
                return None
        return True
    except Exception:
        return None


class Document:
    def __init__(self, path):
        src = read_source(path)
        if src.n_pages == 0:
            raise ValueError("Die Datei enthält keine Seiten.")
        self.sources = [src]
        self.pages = [PageRef(next(_uid), 0, i) for i in range(src.n_pages)]
        self._sync_view_rules(src.path, {})        # Regeln eines zuvor geöffneten Dokuments derselben Datei verwerfen
        self._undo, self._redo = _UndoList(), []
        self.last_grown = {}           # nach write: {Seiten-uid: Erweiterung in mm}
        self.box = pboxes.TRIM        # angezeigte Box: TRIM (Endformat) | MEDIA (ganze Seite)
        self.spot = False             # Spotfarben mit Bibliothekswerten anzeigen
        self.rules = {}               # ersetzte Farben: (Dokument-Schlüssel, f/s/a) -> (Name, Lab)
        # Schneidekontur/Lack/Weiß für ausgewählte Objekte:
        # (Quelle, Seite in der Quelle, Funktion c/g/w, Spotfarbe, Lab, Abstand mm, Löcher, Ecken rund)
        # -> frozenset(Objektnummern)
        self.sel_rules = {}
        # Auswahlhilfe je Seite (nur Objektauswahl, ändert die Datei nicht): (Quelle, Seite) ->
        # (Wörter mit aufgehobener Gruppierung, Objekte mit aufgehobener Kombination)
        self.sel_split = {}
        # Überfüllung je Seite (mm): Objekte an Schneidekonturen ohne Abstand werden um diesen Wert nach außen
        # verlängert (zählt nicht zur Objektgröße): (Quelle, Seite) -> mm
        self.page_bleed = {}
        # Überfüllung für Bilder je Seite, nur wenn nicht „Kantenpixel verlängern“: (Quelle, Seite) -> "mirror" (seit 1.8.37;
        # bis 1.8.32 stand hier die Form „round“ der Vektor-Überfüllung)
        self.page_bleed_mode = {}
        # Überfüllung an den Seitenrändern ohne Schneidekontur (seit 1.15.18, Punkt 258): (Quelle, Seite) -> True. Die
        # Endformat-Kante (TrimBox) gilt als unsichtbare Schnittlinie, Wert und Bildverfahren aus page_bleed/
        # page_bleed_mode; wirkt nur, solange die Seite keine Schneidekontur hat
        self.page_edge = {}
        # Schneidekonturen aus Farbregeln, die auf einzelnen Seiten ausgenommen sind (in eine Zuweisung der
        # Objektauswahl umgewandelt oder entfernt): (Quelle, Seite) -> frozenset(Regel-Schlüssel (Farbe, "c"))
        self.rule_skip = {}
        # Form-Konturen (seit 1.8.38, cutshape.py): Zuweisungs-Schlüssel mit Kennung (9. Stelle) -> Beschreibung der Fläche
        # (Vieleck „poly“ bzw. Fläche „area“, PDF-Koordinaten der Quellseite) – die Kontur entsteht aus dieser Form statt
        # aus den Objekten
        self.sel_shape = {}
        # Farbanpassung je Bild (seit 1.9.6, Punkt 105): (Quelle, Seite, Objektnummer) -> ((Helligkeit, Kontrast,
        # Sättigung), (Pfad, Seite, Kennung) des Bildes vor der ersten Anpassung) – neu gerechnet wird immer von dort
        self.img_adjust = {}
        # Objekt-Eigenschaften nur in PrimeView (seit 1.13.2): (Quelle, Seite, Objektnummer) -> {"lock": True,
        # "angle": Grad} – gesperrt (Punkt 171), Drehwinkel aus PrimeView-Drehungen (Punkt 175)
        self.obj_meta = {}
        self.gen = 0                  # steigt, wenn sich die Anzeige-Dateien ändern
        # Anzeige der Ebenen (layers.py, nur Bildschirm): (ausgeblendete Ebenen, Überfüllung abgesoftet 50 %)
        self.view_layers = (frozenset(), True)
        self.layer_lock = frozenset()        # gesperrte Ebenen (layers.UI): Objekte darauf nicht auswählbar
        self._cut_cache = {}
        self.origin = None            # geöffnete Originaldatei, wenn nicht die PDF selbst (SVG)
        self.pending_conv = None      # 263: aufgeschobene automatische Umwandlung fremder Kiss-cut-Spotfarben
        self.cut_links = {}           # 269: gekoppelte Flex-cut-Konturen {Formnummer: {"parent", "delta", "rnd"}}
        self.viewer = False           # Viewer-Modus (255): nur anzeigen, keine Aufbereitung zur Bearbeitung
        self.viewer_est = None        # Schätzung aus estimate_prep
        # Bohrmarken je Seite (Punkt 312, seit 1.16.15): Seiten-uid -> Angabe (holes.py) – nur Einstellung, in die Datei
        # kommen sie bei der Übergabe an PrintFactory Layout
        self.page_holes = self._read_holes()
        self.saved_state = self._state()

    def _read_holes(self):
        from . import holes
        out = {}
        try:
            with pikepdf.open(self.sources[0].path) as pdf:
                for ref, pg in zip(self.pages, pdf.pages):
                    spec = holes.read(pg.obj)
                    if spec is not None:
                        out[ref.uid] = spec
        except Exception:
            pass
        return out

    def set_holes(self, uids, spec):
        """312: Bohrmarken der Seiten `uids` setzen (spec) bzw. entfernen (None). Ein Rückgängig-Schritt; True bei
        Änderung."""
        from . import holes
        spec = holes.norm(spec)
        new = dict(self.page_holes)
        for u in uids:
            if spec is None:
                new.pop(u, None)
            else:
                new[u] = dict(spec)
        if {k: holes.freeze(v) for k, v in new.items()} == {k: holes.freeze(v) for k, v in self.page_holes.items()}:
            return False
        self._push()
        self.page_holes = new
        return True

    # ------------------------------------------------------------------
    @property
    def path(self):
        return self.sources[0].path

    @property
    def display_path(self):
        """Datei, die der Nutzer geöffnet hat (bei SVG die SVG statt der temporären PDF)."""
        return self.origin or self.sources[0].path

    @property
    def modified(self):
        return self._state() != self.saved_state

    def _state(self):
        return (tuple(self.pages), frozenset(self.rules.items()), frozenset(self.sel_rules.items()),
                frozenset(self.page_bleed.items()), frozenset(self.rule_skip.items()),
                frozenset(self.page_bleed_mode.items()), frozenset(self.sel_shape.items()),
                frozenset(self.page_edge.items()),
                frozenset((k, _holes_freeze(v)) for k, v in getattr(self, "page_holes", {}).items()))

    def boxes(self, ref):
        src = self.sources[ref.src]
        vb = src.view_boxes.get(ref.index) if src.view_boxes else None
        return vb if vb is not None else src.boxes[ref.index]

    def size(self, ref, box=None):
        """(Breite, Höhe) in pt wie angezeigt – für die gewählte Box (Standard: Anzeige)."""
        w, h = self.boxes(ref).size(box or self.box)
        return (h, w) if ref.rot in (90, 270) else (w, h)

    def label(self, ref, position=None):
        """Page Label der Seite, aber nur wenn es von der Seitenzahl in PrimeView abweicht."""
        lab = self.sources[ref.src].labels[ref.index]
        if not lab:
            return ""
        if position is None:
            position = self.find(ref.uid) + 1
        return "" if lab == str(position) else lab

    def page_text(self, ref, position):
        """'15 (14)' bzw. '15' – Seitenzahl mit abweichendem Page Label."""
        lab = self.label(ref, position)
        return f"{position} ({lab})" if lab else str(position)

    def find(self, uid):
        for i, r in enumerate(self.pages):
            if r.uid == uid:
                return i
        return -1

    # ------------------------------------------------------------------
    UNDO_MAX = 30                      # 279 (seit 1.16.4): Rückgängig-Schritte (bisher 200)

    def _push(self):
        self._undo.append(self._snap())
        dropped = False
        while self._undo.real_len() > self.UNDO_MAX:
            self._undo.drop_oldest()          # zählt weiter mit: len() bleibt für laufende Vorgänge stimmig
            dropped = True
        had_redo = bool(self._redo)
        self._redo.clear()
        if dropped or had_redo:
            self.prune_sources()

    def squash_undo(self, n_before):
        """Mehrere Änderungen seit `n_before` Rückgängig-Schritten zu einem Schritt zusammenfassen (n_before wie
        len(self._undo) beim Start des Vorgangs – auch wenn inzwischen alte Schritte weggefallen sind)."""
        i = max(0, n_before - self._undo.dropped)
        while self._undo.real_len() > i + 1:
            self._undo.real_del(i + 1)

    def prune_sources(self):
        """279: Fassungen (Quellen), die weder eine Seite noch ein Rückgängig-/Wiederholen-Schritt noch eine Zuweisung
        braucht, aus dem Speicher nehmen (Analyse, Varianten, Zwischenspeicher je Datei). Die Liste behält ihre Plätze
        (Seiten verweisen per Index). Rückgabe: Anzahl freigegebener Fassungen."""
        used = {r.src for r in self.pages}

        def keys_si(d):
            for k in d:
                if isinstance(k, tuple) and k and isinstance(k[0], int):
                    used.add(k[0])
        keys_si(self.sel_rules)
        keys_si(self.sel_shape)
        keys_si(self.img_adjust)
        for snap in list(self._undo) + list(self._redo):
            try:
                used.update(r.src for r in snap[0])
                keys_si(snap[2])
                keys_si(snap[7])
                keys_si(snap[8])
            except Exception:
                pass
        n = 0
        for si, src in enumerate(self.sources):
            if si in used or si == 0 or getattr(src, "pruned", False):
                continue
            paths = {src.path, src.view_path, src.disp_path, *src.variants.values()}
            src.scan = None
            src.variants = {}
            src.pruned = True
            _forget_paths(paths)
            n += 1
        return n

    def _snap(self):
        return (list(self.pages), dict(self.rules), dict(self.sel_rules), dict(self.sel_split),
                dict(self.page_bleed), dict(self.rule_skip), dict(self.page_bleed_mode), dict(self.sel_shape),
                dict(self.img_adjust), dict(self.obj_meta), dict(self.page_edge), dict(self.cut_links),
                dict(self.page_holes))

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo(self, progress=None):
        """Gibt True zurück, wenn sich die ersetzten Farben geändert haben."""
        if self._undo:
            self._redo.append(self._snap())
            self.pages, rules, sel, self.sel_split, pb, rs, pm, shp, self.img_adjust, self.obj_meta, pe, lk, \
                self.page_holes = self._undo.pop()
            self.cut_links = dict(lk)
            return self._restore_edge(pe, self._restore_rules(rules, progress, sel, pb, rs, pm, shp), progress)
        return False

    def redo(self, progress=None):
        if self._redo:
            self._undo.append(self._snap())
            self.pages, rules, sel, self.sel_split, pb, rs, pm, shp, self.img_adjust, self.obj_meta, pe, lk, \
                self.page_holes = self._redo.pop()
            self.cut_links = dict(lk)
            return self._restore_edge(pe, self._restore_rules(rules, progress, sel, pb, rs, pm, shp), progress)
        return False

    def _restore_edge(self, edge, changed, progress=None):
        """Seitenrand-Überfüllung (258) nach Rückgängig/Wiederholen; Anzeige neu, wenn nur sie sich geändert hat."""
        if edge == self.page_edge:
            return changed
        self.page_edge = dict(edge)
        if not changed:
            self._apply_rules(progress)
        return True

    def _restore_rules(self, rules, progress=None, sel=None, bleed=None, skip=None, mode=None, shapes=None):
        sel = self.sel_rules if sel is None else sel
        bleed = self.page_bleed if bleed is None else bleed
        skip = self.rule_skip if skip is None else skip
        mode = self.page_bleed_mode if mode is None else mode
        shapes = self.sel_shape if shapes is None else shapes
        if (rules == self.rules and sel == self.sel_rules and bleed == self.page_bleed and skip == self.rule_skip
                and mode == self.page_bleed_mode and shapes == self.sel_shape):
            return False
        self.page_bleed_mode = dict(mode)
        self.sel_shape = dict(shapes)
        self.rules = dict(rules)
        self.sel_rules = dict(sel)
        self.page_bleed = dict(bleed)
        self.rule_skip = dict(skip)
        self._apply_rules(progress)
        return True

    # ---- Farben ersetzen -----------------------------------------------
    @staticmethod
    def doc_key(si, key):
        """Schlüssel einer Quelle -> Dokument-Schlüssel (ICC-Farbräume je Quelle getrennt)."""
        space, vals = key
        if isinstance(space, tuple) and space[0] == "ICC":
            return (("ICC", si, space[1], space[2]), vals)
        return key                  # Device-Farben und vorhandene Spotfarben: dokumentweit

    @staticmethod
    def _src_rules(si, rules):
        """Regeln {((Farbraum, Werte), Verwendung): Wert} des Dokuments -> Schlüssel der Quelle."""
        out = {}
        for ((space, vals), use), name in rules.items():
            if isinstance(space, tuple) and space[0] == "ICC":
                if space[1] != si:
                    continue
                out[((("ICC", space[2], space[3]), vals), use)] = name
            else:
                out[((space, vals), use)] = name
        return out

    @staticmethod
    def _src_key(si, rk):
        """Regel-Schlüssel des Dokuments ((Farbraum, Werte), Verwendung) -> Schlüssel der Quelle."""
        (space, vals), use = rk
        if isinstance(space, tuple) and space[0] == "ICC":
            return ((("ICC", space[2], space[3]), vals), use)
        return rk

    def icc_name(self, space):
        """Profilbeschreibung eines ICC-Dokument-Farbraums ("ICC", Quelle, Objekt, N) oder ""."""
        try:
            sc = self.sources[space[1]].scan
            return (sc.icc_desc.get(space[2], "") if sc is not None else "") or ""
        except Exception:
            return ""

    def icc_hash(self, space):
        """Prüfsumme der Profildaten eines ICC-Dokument-Farbraums ("ICC", Quelle, Objekt, N) oder None (244)."""
        try:
            sc = self.sources[space[1]].scan
            return getattr(sc, "icc_hash", {}).get(space[2]) if sc is not None else None
        except Exception:
            return None

    def colors_merged(self, progress=None):
        """244 (seit 1.15.14): wie colors(), aber gleiche Werte mit inhaltsgleichem ICC-Profil aus verschiedenen Quellen
        (z. B. bearbeitete Seiten, die eine eigene Kopie des Profils tragen) als EIN Eintrag.
        Rückgabe ({Schlüssel: ColorUse}, {Schlüssel: [alle zugrunde liegenden Dokument-Schlüssel]})."""
        cols = self.colors(progress)
        out, alias, canon = {}, {}, {}
        for dk, u in cols.items():
            space, vals = dk
            gk = dk
            if isinstance(space, tuple) and space and space[0] == "ICC":
                h = self.icc_hash(space)
                if h:
                    gk = ("ICCH", h, space[-1], tuple(vals))
            c = canon.get(gk)
            if c is None:
                canon[gk] = dk
                alias[dk] = [dk]
                m = out[dk] = recolor.ColorUse()
            else:
                alias[c].append(dk)
                m = out[c]
            m.count += u.count
            m.fill += u.fill
            m.stroke += u.stroke
            m.other += u.other
            m.pages |= u.pages
            m.fpages |= u.fpages
            m.spages |= u.spages
        return out, alias

    def ensure_scan(self, si, progress=None):
        src = self.sources[si]
        if src.scan is None:
            src.scan = recolor.scan_source(src.path, progress=progress)
        return src.scan

    def colors(self, progress=None):
        """Alle Vektorfarben der Seiten im Dokument: {Dokument-Schlüssel: ColorUse}
        (Seiten = Positionen in PrimeView, 1-basiert)."""
        need = sorted({r.src for r in self.pages})
        for k, si in enumerate(need):
            self.ensure_scan(si, (lambda a, b, k=k: progress(k * 1000 + a * 1000 // max(b, 1),
                                                           len(need) * 1000)) if progress else None)
        out = {}
        for pos, ref in enumerate(self.pages, 1):
            cols = self.sources[ref.src].scan.page_colors.get(ref.index, {})
            for key, cnt in cols.items():
                f, st = cnt[0], cnt[1]
                o = cnt[2] if len(cnt) > 2 else 0
                if not (f or st or o) and not recolor.is_spot_key(key):
                    continue        # Farbe nur gesetzt, nie damit gemalt (z. B. Canva: RG zu jedem rg)
                dk = self.doc_key(ref.src, key)
                u = out.get(dk)
                if u is None:
                    u = out[dk] = recolor.ColorUse()
                u.count += f + st + o
                u.fill += f
                u.stroke += st
                u.other += o
                u.pages.add(pos)
                if f or o:
                    u.fpages.add(pos)
                if st:
                    u.spages.add(pos)
        return out

    def spot_info(self):
        """Vorhandene Spotfarben aller Quellen: Name -> (Alternativfarbraum, Vollton)."""
        out = {}
        for src in self.sources:
            if src.scan is not None:
                for k, v in src.scan.spots.items():
                    out.setdefault(k, v)
        return out

    def set_rules(self, rules, progress=None):
        """Neue Zuordnung (Dokument-Schlüssel -> Spotfarbenname) setzen, mit Rückgängig."""
        rules = {k: v for k, v in rules.items() if v}
        if rules == self.rules:
            return False
        self._push()
        self.rules = rules
        self._apply_rules(progress)
        return True

    def set_sel_rules(self, sel, progress=None):
        """Zuweisungen für ausgewählte Objekte setzen (mit Rückgängig)."""
        sel = {k: frozenset(v) for k, v in sel.items() if v}
        if sel == self.sel_rules:
            return False
        self._push()
        self.sel_rules = sel
        self._apply_rules(progress)
        return True

    def sel_assigned(self, si, pi, idxs):
        """Zuweisungen, die ausgewählte Objekte betreffen: [(Funktion, Name, Abstand, Anzahl)]."""
        out = []
        for (s, p, u, name, _lab, off, *_r), v in self.sel_rules.items():
            if s == si and p == pi:
                n = len(v & set(idxs))
                if n:
                    out.append((u, name, off, n))
        return out

    def split_of(self, si, pi):
        """(Wörter mit aufgehobener Gruppierung, Objekte mit aufgehobener Kombination) einer Seite."""
        v = self.sel_split.get((si, pi))
        return (v[0], v[1]) if v else (frozenset(), frozenset())

    def combos_of(self, si, pi):
        """Eigene Kombinationen aus Teilen: {Objekt: [Teile-Tupel, …]}."""
        v = self.sel_split.get((si, pi))
        out = {}
        for i, ks in (v[2] if v and len(v) > 2 else ()):
            out.setdefault(i, []).append(ks)
        return out

    def set_split(self, si, pi, words=None, objs=None, combos=None):
        """Gruppierung/Kombination für die Objektauswahl ändern (mit Rückgängig, Datei unverändert). combos: Menge von
        (Objekt, Teile-Tupel). True bei Änderung."""
        v = self.sel_split.get((si, pi))
        w0, o0 = self.split_of(si, pi)
        c0 = frozenset(v[2]) if v and len(v) > 2 else frozenset()
        w = frozenset(w0 if words is None else words)
        o = frozenset(o0 if objs is None else objs)
        c = frozenset(c0 if combos is None else combos)
        c = frozenset(x for x in c if x[0] in o)        # Kombinationen nur bei aufgehobener Kombination
        if (w, o, c) == (w0, o0, c0):
            return False
        self._push()
        og, cg = self.groups_of(si, pi)
        self._store_split((si, pi), w, o, c, og, cg)
        return True

    def _store_split(self, key, w, o, c, og=(), cg=()):
        """Eintrag in sel_split schreiben (Wörter, Objekte, Kombinationen, Objektgruppen, Konturgruppen) bzw. löschen."""
        if w or o or og or cg:
            self.sel_split[key] = (frozenset(w), frozenset(o), frozenset(c), tuple(og), tuple(cg))
        else:
            self.sel_split.pop(key, None)

    def groups_of(self, si, pi):
        """Gruppen einer Seite (Punkt 102): (Objektgruppen, Schneidekontur-Gruppen) – siehe groups.py."""
        v = self.sel_split.get((si, pi))
        return ((tuple(v[3]) if v and len(v) > 3 else ()), (tuple(v[4]) if v and len(v) > 4 else ()))

    def set_groups(self, si, pi, obj=None, cut=None):
        """Gruppen einer Seite ändern (mit Rückgängig, Datei unverändert). True bei Änderung."""
        og0, cg0 = self.groups_of(si, pi)
        og = tuple(og0 if obj is None else obj)
        cg = tuple(cg0 if cut is None else cut)
        if (og, cg) == (og0, cg0):
            return False
        self._push()
        v = self.sel_split.get((si, pi))
        w, o = self.split_of(si, pi)
        c = frozenset(v[2]) if v and len(v) > 2 else frozenset()
        self._store_split((si, pi), w, o, c, og, cg)
        return True

    def _remap_split(self, old, new, pl):
        """Gruppierung/Kombination/Gruppen einer umgebauten Seite übernehmen (Objektnummern umgerechnet; Gruppen von
        Schneidekonturen nur, wenn die Seite nicht skaliert/verschoben wurde)."""
        from . import fitpage, groups
        w, o = self.split_of(*old)
        og, cg = self.groups_of(*old)
        if not w and not o and not og and not cg:
            return
        no = frozenset(j for j in (fitpage.remap_index(i, pl) for i in o) if j is not None)
        v = self.sel_split.get(old)
        nc = frozenset(j for j in (fitpage.remap_index(x, pl) for x in (v[2] if len(v) > 2 else ())) if j is not None)
        nog = groups.remap(og, lambda x: fitpage.remap_many(x, pl, groups=True)) if og else ()      # 318: Teile bleiben in der Gruppe
        ncg = cg if (cg and "final" not in pl) else ()
        self._store_split(new, w, no, frozenset(x for x in nc if x[0] in no), nog, ncg)

    def _remap_adjust(self, old, new, pl):
        """Farbanpassungen der Bilder einer umgebauten Seite übernehmen (Objektnummern umgerechnet)."""
        from . import fitpage
        for (s_, p_, oi), v in list(self.img_adjust.items()):
            if (s_, p_) == old:
                j = fitpage.remap_index(oi, pl) if pl is not None else oi
                if j is not None and not isinstance(j, tuple):
                    self.img_adjust[new + (j,)] = v
        for (s_, p_, oi), v in list(self.obj_meta.items()):
            if (s_, p_) == old:
                for j in (fitpage.remap_many(oi, pl) if pl is not None else [oi]):     # 318: Sperre je Teil
                    if not isinstance(j, tuple):
                        self.obj_meta[new + (j,)] = dict(v)

    # ---- Objekt-Eigenschaften nur in PrimeView (seit 1.13.2): Sperren, Drehwinkel -----------------------------
    def obj_locked(self, si, pi, oi):
        return bool(self.obj_meta.get((si, pi, oi), {}).get("lock"))

    def locked_of(self, si, pi):
        return {oi for (s_, p_, oi), v in self.obj_meta.items() if (s_, p_) == (si, pi) and v.get("lock")}

    def obj_angle(self, si, pi, oi):
        return self.obj_meta.get((si, pi, oi), {}).get("angle")

    def set_obj_meta(self, si, pi, idxs, push=True, **kw):
        """Eigenschaften setzen (None = entfernen). push=False: ohne eigenen Rückgängig-Schritt (z. B. direkt nach einer
        Änderung der Seite). True bei Änderung."""
        new = dict(self.obj_meta)
        for oi in idxs:
            d = dict(new.get((si, pi, oi), {}))
            for k, v in kw.items():
                if v is None or v is False:
                    d.pop(k, None)
                else:
                    d[k] = v
            if d:
                new[(si, pi, oi)] = d
            else:
                new.pop((si, pi, oi), None)
        if new == self.obj_meta:
            return False
        if push:
            self._push()
        self.obj_meta = new
        return True

    def _src_sel(self, si):
        """Zuweisungen einer Quelle: {(Seite, Funktion, Name, Lab, Abstand, Löcher, Rund): frozenset(Objekte)}.
        Löcher: Schneidekontur auch an inneren Konturen (sonst nur Außenkontur); Rund: Ecken der Kontur mit Abstand
        abgerundet (sonst spitz wie das Objekt)."""
        return {(p, u, name, lab, off, (r[0] if _is_spec(r[0]) else bool(r[0])) if r else False,    # 284: Methode
                 bool(r[1]) if len(r) > 1 else True)
                + (tuple(r[2:]) if len(r) > 3 else ((r[2],) if len(r) > 2 and r[2] is not None else ())): v
                for (s, p, u, name, lab, off, *r), v in self.sel_rules.items() if s == si and v}

    @staticmethod
    def _sync_view_rules(path, sr):
        """Objektauswahl an die Farbregeln anpassen (Punkt 91): Konturen bzw. Flächen, die nicht gedruckt oder in eine
        Schneidekontur umgewandelt werden, zählen bei Auswahl, Treffern und Größen nicht mit."""
        from . import objsel
        try:
            per = recolor.split_rules(sr)
            f_off = {k for k, v in per.items() if recolor._rule_name(v["f"]) == recolor.HIDE} if per else set()
            s_off = {k for k, v in per.items() if recolor._rule_name(v["s"]) == recolor.HIDE} if per else set()
            objsel.set_hide_rules(path, f_off, s_off)      # 218: gestrichelt in den Umrissen
            s_off |= set(recolor.conv_rules(sr))
            objsel.set_view_rules(path, f_off, s_off)
        except Exception:
            objsel.set_view_rules(path)
            objsel.set_hide_rules(path)

    def _bleed_val(self, si, pi, v):
        """Wert für rewrite_source: mm bzw. (mm, Bildverfahren[, "edge"]) – "edge" = Seitenrand-Überfüllung (258)."""
        mirror = self.page_bleed_mode.get((si, pi)) == "mirror"
        if self.page_edge.get((si, pi)):
            return (float(v), "mirror" if mirror else "edges", "edge")
        return (float(v), "mirror") if mirror else float(v)

    def _apply_rules(self, progress=None):
        """Zuweisungen anwenden (neue Anzeige-Fassung); misst die Dauer für „Speicher und Leistung“ (279)."""
        import time as _t
        t0 = _t.perf_counter()
        try:
            return self._apply_rules_impl(progress)
        finally:
            self.last_apply_s = _t.perf_counter() - t0

    def _apply_rules_impl(self, progress=None):
        """Anzeige-Dateien der Quellen auf die aktuelle Zuordnung bringen."""
        changed = False
        for si, src in enumerate(self.sources):
            sr = self._src_rules(si, self.rules)
            self._sync_view_rules(src.path, sr)
            ss = self._src_sel(si)
            bl = {p: self._bleed_val(s_, p, v)
                  for (s_, p), v in self.page_bleed.items() if s_ == si and v and float(v) > 0}
            sk = {p: frozenset(self._src_key(si, k) for k in v)
                  for (s_, p), v in self.rule_skip.items() if s_ == si and v}
            sk = {p: v for p, v in sk.items() if v}
            cl = self._has_file_cuts(si)
            if not sr and not ss and not bl and not cl:
                new = src.path
            else:
                shp = {k: self.sel_shape[(si,) + k] for k in ss if (si,) + k in self.sel_shape}
                fk = (frozenset(sr.items()) | frozenset((("SEL",) + k, v) for k, v in ss.items())
                      | frozenset((("SHAPE",) + k, d) for k, d in shp.items())
                      | frozenset((("BLEED", p), v) for p, v in bl.items())
                      | frozenset((("SKIP", p), v) for p, v in sk.items())
                      | (frozenset({("CUTLAYER",)}) if cl else frozenset())
                      | (frozenset({("GROW",)}) if EXPAND_MEDIA else frozenset())
                      | (frozenset({("RASTER", _bleed_mode())}) if (bl or ss or cl) else frozenset())
                      | _finish_fk(ss, sr))
                new = src.variants.get(fk)
                if new is None or not os.path.isfile(new):
                    scan = self.ensure_scan(si)
                    fd, new = tempfile.mkstemp(suffix=".pdf", prefix="farben_",
                                               dir=recolor.temp_dir())
                    os.close(fd)
                    geoms = None
                    curves = None
                    if ss:
                        from . import objsel
                        from . import cutshape
                        geoms = {k: (cutshape.geom(shp[k]) if k in shp else objsel.shape(src.path, k[0], v))
                                 for k, v in ss.items()}
                        curves = {}
                        from . import finishgen
                        for k, v in ss.items():  # 322: Weiß/Lack bei freigestellten Bildern nur unter der Freistellung
                            if k[1] != recolor.CUT and k not in shp and v:
                                try:
                                    geoms[k] = finishgen.alpha_shape(src.path, k[0], v, geoms[k])
                                except Exception:
                                    pass
                        cutg_cache = {}
                        for k, v in ss.items():  # 284: Weiß/Lack mit Methode – Ergebnis vorab berechnen
                            spec = k[5] if (k[1] != recolor.CUT and len(k) > 5 and finishgen.is_spec(k[5])) else None
                            if spec is None or not v:
                                continue
                            if k in shp:                # 308: freie Form (Fläche ersetzt) – Shape aus der Form
                                try:
                                    curves[("FINISH",) + tuple(k)] = finishgen.build_geom(geoms.get(k), spec, k[4])
                                except Exception:
                                    pass
                                continue
                            cutg = []
                            if spec[1] == "flood" and spec[4] == "cut":
                                if k[0] not in cutg_cache:
                                    cg = []
                                    for k2, g2 in geoms.items():
                                        if k2[0] == k[0] and k2[1] == recolor.CUT and g2 is not None:
                                            try:
                                                cg.append(recolor.sel_cut_shape(g2, k2[4], bool(k2[5]),
                                                                                bool(k2[6]) if len(k2) > 6 else True))
                                            except Exception:
                                                pass
                                    try:
                                        cg += [g3 for _ks, _t, g3 in recolor.rule_cut_shapes(src.path, sr, scan, k[0])]
                                    except Exception:
                                        pass
                                    cutg_cache[k[0]] = [g for g in cg if g is not None and not g.is_empty]
                                cutg = cutg_cache[k[0]]
                            try:
                                curves[("FINISH",) + tuple(k)] = finishgen.build(src.path, k[0], v, spec, k[4], cutg)
                            except Exception:
                                pass
                        for k, v in ss.items():  # 274: Weiß/Lack je Element (Kombination) statt einer Fläche
                            if k[1] != recolor.CUT and k not in shp and v and not finishgen.is_spec(
                                    k[5] if len(k) > 5 else None):
                                try:
                                    el = objsel.element_groups(src.path, k[0], v)
                                    el = finishgen.alpha_groups(src.path, k[0], el)      # 322: Freistellung
                                    el = recolor.element_curve_ops(src.path, k[0], el)    # 287: Kurven
                                except Exception:
                                    el = None
                                if el:
                                    curves[("FILLPARTS",) + tuple(k)] = el
                        for k in ss:            # 263/259: Bézier-Ausgabe der Form-Konturen ohne Abstand, offene Linien
                            c = cutshape.out_curves(shp.get(k), k)
                            if c:
                                curves[k] = c
                                if geoms.get(k) is None:
                                    geoms[k] = cutshape.line_area(shp[k])
                    recolor.rewrite_source(src.path, new, sr, scan, progress, sel=geoms, skip=sk, bleed=bl,
                                           grow=EXPAND_MEDIA, curves=curves)
                    src.variants[fk] = new
            vchanged = new != src.view_path
            if vchanged:
                src.view_path = new
                changed = True
            disp = self._all_variant(src) if self.box == pboxes.ALL else src.view_path
            if vchanged or disp != getattr(src, "disp_path", None):
                changed = changed or disp != getattr(src, "disp_path", None)
                src.disp_path = disp
                if disp == src.view_path:
                    src.all_rect = {}
                self._view_boxes(src)
        if changed:
            self.gen += 1
        return changed

    ALL_MARGIN = 5.0 / (25.4 / 72)                 # Rand um die Objekte außerhalb der Seite (pt)

    def _all_variant(self, src):
        """Ansicht „Alles“ (202): Kopie der Anzeige-Datei, deren MediaBox/CropBox auf allen Seiten mit Objekten
        außerhalb der Seite so erweitert ist, dass diese sichtbar werden (TrimBox bleibt bzw. wird das bisherige
        Seitenformat). Nur zur Anzeige – Speichern, Druck und Übergaben nutzen weiter view_path."""
        from . import objsel
        key = src.view_path
        if not hasattr(src, "all_variants"):
            src.all_variants = {}
        hit = src.all_variants.get(key)
        if hit is not None and (hit[0] == src.view_path or os.path.isfile(hit[0])):
            src.all_rect = dict(hit[1])
            return hit[0]
        ext = {}
        fdoc = None
        try:
            try:                                 # 325: schnelle Vorprüfung mit MuPDF (statt Objektanalyse je Seite)
                import pymupdf as fitz
                fdoc = fitz.open(src.path)
            except Exception:
                fdoc = None
            with pikepdf.open(src.view_path) as pdf:
                media = []
                for pg in pdf.pages:
                    try:
                        v = [float(x) for x in pg.mediabox]
                        media.append((min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3])))
                    except Exception:
                        media.append(None)
            for i in range(src.n_pages):
                mb = media[i] if i < len(media) else None
                if mb is None:
                    continue
                if fdoc is not None and i < len(fdoc) and _inside_media(fdoc, i, mb) is True:
                    continue                     # 325: sichtbarer Inhalt liegt sicher auf der Seite
                try:
                    po = objsel.page_objects(src.path, i, raw=True)
                except Exception:
                    continue
                bs = [o.geom.bounds for o in po.objs if o.geom is not None and not o.geom.is_empty
                      and getattr(o, "visible", True)]
                if not bs:
                    continue
                x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
                x1, y1 = max(b[2] for b in bs), max(b[3] for b in bs)
                if x0 >= mb[0] - 0.5 and y0 >= mb[1] - 0.5 and x1 <= mb[2] + 0.5 and y1 <= mb[3] + 0.5:
                    continue
                m = self.ALL_MARGIN
                ext[i] = (mb, (min(mb[0], x0 - m), min(mb[1], y0 - m), max(mb[2], x1 + m), max(mb[3], y1 + m)))
        except Exception:
            ext = {}
        finally:
            try:
                if fdoc is not None:
                    fdoc.close()
            except Exception:
                pass
        if not ext:
            src.all_variants[key] = (src.view_path, {})
            src.all_rect = {}
            return src.view_path
        fd, out = tempfile.mkstemp(suffix=".pdf", prefix="alles_", dir=recolor.temp_dir())
        os.close(fd)
        with pikepdf.open(src.view_path) as pdf:
            for i, (mb, e) in ext.items():
                o = pdf.pages[i].obj
                if "/TrimBox" not in o:                   # bisheriges Seitenformat als Endformat-Linie
                    o["/TrimBox"] = o.get("/CropBox", pikepdf.Array(list(mb)))
                o["/MediaBox"] = pikepdf.Array([round(v, 3) for v in e])
                o["/CropBox"] = pikepdf.Array([round(v, 3) for v in e])
                for k in ("/BleedBox", "/ArtBox"):
                    if k in o:
                        del o[k]
            pdf.save(out)
        gr = dict(recolor.GROWN.get(os.path.abspath(src.view_path), {}))
        for i in ext:
            gr.setdefault(i, 0.0)
        recolor.GROWN[os.path.abspath(out)] = gr
        src.all_variants[key] = (out, ext)
        src.all_rect = dict(ext)
        return out

    def page_rect_in_view(self, ref):
        """Ansicht „Alles“: Rechteck der eigentlichen Seite (MediaBox) in Anzeige-Koordinaten (pt, mit Drehung) oder
        None, wenn die Seite nicht erweitert ist."""
        src = self.sources[ref.src]
        e = (getattr(src, "all_rect", None) or {}).get(ref.index) if self.box == pboxes.ALL else None
        if not e:
            return None
        mb, ex = e
        W, H = ex[2] - ex[0], ex[3] - ex[1]
        r = (mb[0] - ex[0], ex[3] - mb[3], mb[2] - ex[0], ex[3] - mb[1])
        prot = self.boxes(ref).prot
        r = pboxes.rotate_rect(r, W, H, prot)
        if prot in (90, 270):
            W, H = H, W
        return pboxes.rotate_rect(r, W, H, ref.rot)

    @staticmethod
    def _view_boxes(src):
        """Boxen der Seiten, die in der Anzeige-Kopie um die Überfüllung erweitert wurden (Punkt 134): für Anzeige,
        Größe und die Zuordnung der Objekte (objsel)."""
        from . import objsel
        vp = getattr(src, "disp_path", src.view_path) or src.view_path
        gr = recolor.GROWN.get(os.path.abspath(vp), {}) if vp != src.path else {}
        src.view_boxes = {}
        over = {}
        if gr:
            import pymupdf
            try:
                d = pymupdf.open(vp)
                try:
                    for i in gr:
                        if i < len(d):
                            src.view_boxes[i] = pboxes.read(d, d[i])
                finally:
                    d.close()
                with pikepdf.open(vp) as pdf:
                    for i in gr:
                        if i < len(pdf.pages):
                            o = pdf.pages[i].obj
                            over[i] = {k: [float(v) for v in o[k]] for k in ("/MediaBox", "/CropBox", "/TrimBox")
                                       if k in o}
            except Exception:
                src.view_boxes, over = {}, {}
        objsel.set_box_override(src.path, over)

    def _has_file_cuts(self, si):
        """Enthält die Quelle Schneide-Spotfarben (Punkt 103: Schneidelinien kommen in die Ebene „Schnittkontur +
        Überfüllung“)? Schnelle Vorprüfung über die Farbräume, je Quelle gemerkt."""
        src = self.sources[si]
        v = getattr(src, "_file_cuts", None)
        if v is None:
            try:
                v = bool(recolor.file_cut_spots(src.path))
            except Exception:
                v = False
            try:
                src._file_cuts = v
            except Exception:
                pass
        return v

    def temp_files(self):
        return [p for s in self.sources for p in s.variants.values()] + list(getattr(self, "geo_files", [])) + \
            ([self.pv_tmp] if getattr(self, "pv_tmp", None) else []) + \
            [v[0] for s in self.sources for v in getattr(s, "all_variants", {}).values() if v[0] != s.view_path]

    def fit_pages(self, refs, params, progress=None, rects=None):
        """Seiten zuschneiden/skalieren/Rand bzw. per Rahmen beschneiden (fitpage): neue Quelle mit den
        umgerechneten Seiten, die Seiten im Dokument zeigen auf sie (Rückgängig stellt die alten wieder her).
        Farbregeln für ICC-Farben und Zuweisungen der Objektauswahl gelten auf den neuen Seiten weiter.
        Rückgabe: [(ref, plan)]."""
        from . import fitpage
        refs = list(refs)
        if not refs:
            return []
        path = self._new_geo_file("format_")
        plans = fitpage.build(self, refs, params, path, progress, rects)
        self._adopt(path, [(ref, k, pl) for k, (ref, pl) in enumerate(plans)], progress)
        b = getattr(params, "bleed", None)
        if b is not None:
            nsi = len(self.sources) - 1
            changed = self._strip_own_bleed(nsi, range(len(plans)))
            bm = getattr(params, "bleed_mode", "edges")
            for k in range(len(plans)):
                if b > 0 and (self.page_bleed_mode.get((nsi, k)) == "mirror") != (bm == "mirror"):
                    if bm == "mirror":
                        self.page_bleed_mode[(nsi, k)] = "mirror"
                    else:
                        self.page_bleed_mode.pop((nsi, k), None)
                    changed = True
                if b > 0 and self.page_bleed.get((nsi, k)) != float(b):
                    self.page_bleed[(nsi, k)] = float(b)
                    changed = True
                elif b <= 0 and (nsi, k) in self.page_bleed:
                    del self.page_bleed[(nsi, k)]
                    changed = True
                # 258: ohne Schneidekontur Überfüllung an den Seitenrändern (Endformat-Kante)
                want = bool(b > 0 and getattr(params, "edge", False)
                            and not fitpage.has_cut(self, PageRef(0, nsi, k, 0)))
                if want != bool(self.page_edge.get((nsi, k))):
                    if want:
                        self.page_edge[(nsi, k)] = True
                    else:
                        self.page_edge.pop((nsi, k), None)
                    changed = True
            if changed:
                self._apply_rules(progress)
        return plans

    def split_objects(self, jobs, progress=None, bleed=None, bleed_mode="edges"):
        """Sammelbogen zerlegen: jobs = [(PageRef, [Rechteck in PDF-Koordinaten, …])]. Je Rechteck eine neue Seite
        (beschnitten wie „Beschneiden“, Objekte außerhalb entfernt), eingefügt direkt hinter der jeweiligen Originalseite,
        die erhalten bleibt (Rückgängig in einem Schritt). Rückgabe: [(neue PageRef, plan)]."""
        from . import fitpage
        tmp, rects, owner = [], {}, {}
        for ref, rs in jobs:
            for r in rs:
                t = PageRef(next(_uid), ref.src, ref.index, ref.rot)
                tmp.append(t)
                rects[t.uid] = tuple(r)
                owner[t.uid] = ref.uid
        if not tmp:
            return []
        params = fitpage.FitParams(False, True, "none", 100.0, (0, 0, 0, 0), True, None, bleed=bleed)
        path = self._new_geo_file("objekte_")
        plans = fitpage.build(self, tmp, params, path, progress, rects)
        src = read_source(path)
        if tmp:
            src.oi_from = getattr(self.sources[tmp[0].src], "oi_from", None) or self.sources[tmp[0].src].path
        self.sources.append(src)
        nsi = len(self.sources) - 1
        new_rules = dict(self.rules)
        new_sel = dict(self.sel_rules)
        for osi in sorted({t.src for t in tmp}):
            m = fitpage.icc_map(self.sources[osi].path, path)
            for ((space, vals), use), v in self.rules.items():
                if isinstance(space, tuple) and space[0] == "ICC" and space[1] == osi and space[2] in m:
                    new_rules[((("ICC", nsi, m[space[2]], space[3]), vals), use)] = v
        from . import cutshape
        new_shape = dict(self.sel_shape)
        after, made = {}, []
        for k, (t, pl) in enumerate(plans):
            nref = PageRef(t.uid, nsi, k, t.rot)
            after.setdefault(owner[t.uid], []).append(nref)
            made.append((nref, pl))
            for key, idxs in self.sel_rules.items():
                if key[0] == t.src and key[1] == t.index:
                    nid = frozenset(j for j in (fitpage.remap_index(i, pl) for i in idxs) if j is not None)
                    if key in self.sel_shape:
                        dsc = self.sel_shape[key]
                        fm = cutshape.follow_matrix(idxs, pl)      # 227: Form-Kontur zieht mit den Objekten mit
                        if fm is not None:
                            dsc = cutshape.transform(dsc, fm)
                        moved = cutshape.clip_to(cutshape.move(dsc, pl), _part_box(pl))
                        if moved is None:
                            continue                # 264: Form-Kontur eines anderen Teils – nicht übernehmen
                        new_shape[(nsi, k) + key[2:]] = moved
                        nid = nid or cutshape.SHAPE_ONLY
                    if nid:
                        new_sel[(nsi, k) + key[2:]] = nid
        new_bleed, new_skip = self._carry_extra([((t.src, t.index), k) for k, (t, _pl) in enumerate(plans)], nsi, path)
        for k in range(len(plans)):
            self.page_edge.pop((nsi, k), None)      # Einzelobjekte: keine Seitenrand-Überfüllung der Ausgangsseite
        if bleed is not None:
            for k in range(len(plans)):
                if bleed > 0:
                    new_bleed[(nsi, k)] = float(bleed)
                    if bleed_mode == "mirror":
                        self.page_bleed_mode[(nsi, k)] = "mirror"
                    else:
                        self.page_bleed_mode.pop((nsi, k), None)
                else:
                    new_bleed.pop((nsi, k), None)
        self._push()
        for (nref, pl), (t, _pl) in zip(made, plans):
            self._remap_split((t.src, t.index), (nref.src, nref.index), pl)
            self._remap_adjust((t.src, t.index), (nref.src, nref.index), pl)
        pages = []
        for r in self.pages:
            pages.append(r)
            pages += after.pop(r.uid, [])
        self.pages = pages
        self.rules = new_rules
        self.sel_rules = new_sel
        self.sel_shape = {k: v for k, v in new_shape.items() if k in new_sel}
        self.page_bleed, self.rule_skip = new_bleed, new_skip
        if bleed is not None:
            self._strip_own_bleed(nsi, range(len(plans)))
        if self.rules or self.sel_rules or self.page_bleed or self.box == pboxes.ALL:
            self._apply_rules(progress)
        return made

    def _strip_own_bleed(self, si, pages):
        """Eigene Überfüllung der Schneidekonturen auf diesen Seiten verwerfen (Zuschneiden/Zerlegen mit Häkchen
        „Überfüllung“ setzt den Wert für alle Konturen der Seite). Rückgabe: geändert?"""
        pages = set(pages)
        new_sel, new_shape, changed = {}, {}, False
        for k, v in self.sel_rules.items():
            k2 = k
            if k[0] == si and k[1] in pages and recolor.cut_bleed_of(k) is not None:
                k2 = recolor.with_cut_bleed(k, None)
                changed = True
            new_sel[k2] = frozenset(new_sel.get(k2, frozenset()) | v)
            if k in self.sel_shape:
                new_shape[k2] = self.sel_shape[k]
        if changed:
            self.sel_rules, self.sel_shape = new_sel, new_shape
        return changed

    def delete_objects(self, ref, idxs, progress=None):
        """Objekte (Nummern der Objektauswahl) bzw. Teile (Objekt, Teil) einer Seite echt entfernen: neue Quelle mit der
        Seite ohne diese Objekte/Teilpfade (mit Rückgängig). Rückgabe: Anzahl."""
        from . import fitpage, objsel
        idxs = set(idxs)
        if not idxs:
            return 0
        po = objsel.page_objects(self.sources[ref.src].path, ref.index)
        whole = {i for i in idxs if not isinstance(i, tuple)}
        partial = {}
        for it in idxs:
            if isinstance(it, tuple) and it[0] not in whole:
                partial.setdefault(it[0], set()).add(it[1])
        for i, ks in list(partial.items()):
            if len(ks) >= len(objsel.parts(po, i)):       # alle Teile gewählt = ganzes Objekt
                whole.add(i)
                del partial[i]
        items = sorted(whole) + sorted((i, k) for i, ks in partial.items() for k in ks)
        from . import vecedit
        try:                                            # 1.16.11 (304): Weg von vec_edit – Seite im Speicher fortschreiben
            nref, _rest = self.vec_edit(ref, lambda pg: vecedit.delete_objs(pg, items), progress, prefix="entfernt_")
            if nref is not None:
                return len(idxs)
        except vecedit.Refused:
            pass
        path = self._new_geo_file("entfernt_")
        pl = fitpage.build_deleted(self, ref, items, path)
        self._adopt(path, [(ref, 0, pl)], progress)
        return len(idxs)

    def upscale_images(self, ref, idxs, fn, progress=None):
        """Bilder `idxs` (Objektnummern der Objektauswahl) einer Seite hochrechnen (Punkt 101, seit 1.9.0): neue
        Quelle mit einer Kopie der Seite, in der die Bild-XObjects ersetzt sind – Seiteninhalt, Lage und Größe bleiben,
        Objektnummern und Zuweisungen gelten weiter (mit Rückgängig). fn(XObject, Nummer, Anzahl) rechnet ein Bild in
        place um und gibt einen Hinweis zurück (Ausnahme = übersprungen). Rückgabe: (umgerechnet, {Grund: Anzahl},
        Hinweise). Eine Farbanpassung (Punkt 105) ist danach fest eingerechnet."""
        done, skipped, notes, ois, nsi = self.edit_images(ref, idxs, lambda x, pdf, oi, n, t: fn(x, oi, n, t, pdf),
                                                          "hoch_", progress)
        if done:
            for oi in ois:
                self.img_adjust.pop((nsi, 0, oi), None)
        return done, skipped, notes

    def edit_images(self, ref, idxs, fn, prefix="bild_", progress=None, after=None):
        """Bild-XObjects einer Seite bearbeiten (Hochrechnen, Farbe anpassen, Freistellen): neue Quelle mit einer Kopie der
        Seite, Seiteninhalt/Lage/Größe/Objektnummern bleiben (ein Rückgängig-Schritt). fn(XObject, PDF, Objektnummer,
        n, Anzahl) ändert ein Bild in place und gibt einen Hinweis zurück (Ausnahme = übersprungen; Cancelled bricht ab).
        after(neue Quelle) läuft nach dem Übernehmen (vor dem Neuaufbau). Rückgabe: (geändert, {Grund: Anzahl}, Hinweise,
        [Objektnummern], neue Quelle)."""
        from . import objsel, outline, fitpage
        from .imgedit import image_key as key
        si, pi = ref.src, ref.index
        po = objsel.page_objects(self.sources[si].path, pi)
        psrc, prep, _n = objsel.prepared_page(self.sources[si].path, pi)
        src, one = outline._single_page(self.sources[si].path, pi)
        skipped, notes, done, ois = {}, [], 0, []
        path = None
        try:
            res = prep.pages[0].obj.get("/Resources")
            xod = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
            want = {}
            for i in idxs:
                o = po.objs[objsel.base_index(i)]
                x = xod.get(o.xname) if (o.kind == "image" and o.xname and isinstance(xod, pikepdf.Dictionary)) \
                    else None
                if x is None:
                    skipped["kein Bild bzw. Inline-Bild"] = skipped.get("kein Bild bzw. Inline-Bild", 0) + 1
                    continue
                want.setdefault(key(x), o.idx)
            targets = {}
            for obj in one.objects:
                if isinstance(obj, pikepdf.Stream) and str(obj.get("/Subtype", "")) == "/Image":
                    try:
                        k = key(obj)
                    except Exception:
                        continue
                    if k in want:
                        targets.setdefault(k, []).append(obj)
            todo = [(k, want[k]) for k in want if k in targets]
            for k in want:
                if k not in targets:
                    skipped["Bild nicht gefunden"] = skipped.get("Bild nicht gefunden", 0) + 1
            for n, (k, oi) in enumerate(todo):
                first = targets[k][0]
                try:
                    note = fn(first, one, oi, n, len(todo))
                except Exception as e:
                    from .upscale import Cancelled
                    if isinstance(e, Cancelled):
                        raise
                    r = str(e) or type(e).__name__
                    skipped[r] = skipped.get(r, 0) + 1
                    continue
                for other in targets[k][1:]:      # dasselbe Bild mehrfach in der Seite: gleiche Daten
                    if str(first.get("/Subtype", "")) == "/Form":     # nur sichtbarer Ausschnitt (130a): gleiche Form
                        other.write(first.read_bytes())
                        for kk in list(other.keys()):
                            if kk != "/Length":
                                del other[kk]
                        for kk in first.keys():
                            if kk != "/Length":
                                other[kk] = first[kk]
                        continue
                    other.write(first.read_raw_bytes(), filter=first.get("/Filter"))
                    for kk in ("/Width", "/Height", "/BitsPerComponent", "/SMask"):
                        if kk in first:
                            other[kk] = first.get(kk)
                        elif kk in other:
                            del other[kk]
                    if "/DecodeParms" in other:
                        del other["/DecodeParms"]
                if note:
                    notes.append(note)
                done += 1
                ois.append(oi)
            if done:
                path = self._new_geo_file(prefix)
                out = pikepdf.new()
                okeep = []
                try:
                    out.pages.append(one.pages[0])
                    fitpage.carry_oi(out, okeep, self, ref)
                    out.save(path)
                finally:
                    out.close()
                    for p_ in okeep:
                        p_.close()
        finally:
            for p in (prep, psrc, one, src):
                try:
                    p.close()
                except Exception:
                    pass
        nsi = None
        if done:
            self._adopt(path, [(ref, 0, {"delete": [], "partial": [], "hidden": 0, "front": 0})], progress)
            nsi = len(self.sources) - 1
            if after is not None:
                after(nsi)
        return done, skipped, notes, ois, nsi

    def adjust_images(self, ref, vals, cmyk_profile=None, progress=None):
        """Farbe anpassen (Punkt 105, seit 1.9.6): vals = {Objektnummer: (Helligkeit, Kontrast, Sättigung)}. Gerechnet
        wird vom Bild vor der ersten Anpassung (gemerkt in img_adjust) – Nachregeln ohne Rundungsfehler; (0, 0, 0)
        stellt das Ausgangsbild wieder her. Rückgabe wie edit_images (ohne Quelle)."""
        from . import imgedit
        si, pi = ref.src, ref.index
        cur = self.sources[si].path
        cache = imgedit.BaseCache()
        recs = {}

        def fn(x, _pdf, oi, n, total):
            if progress:
                progress(n, total)
            rec = self.img_adjust.get((si, pi, oi))
            note, base = imgedit.apply_adjust(x, vals[oi], rec[1] if rec else None, cur, pi, cache, cmyk_profile,
                                              pdf=_pdf)
            recs[oi] = (imgedit.norm_vals(vals[oi]), base) if base is not None else None
            return note

        def after(nsi):
            for oi, r in recs.items():
                if r is None:
                    self.img_adjust.pop((nsi, 0, oi), None)
                else:
                    self.img_adjust[(nsi, 0, oi)] = r
        try:
            done, skipped, notes, ois, _nsi = self.edit_images(ref, list(vals), fn, "farbe_", None, after)
        finally:
            cache.close()
        return done, skipped, notes

    def vectorize_images(self, ref, jobs, progress=None):
        """Bilder einer Seite vektorisieren (Punkt 148, seit 1.11.0): jobs = {Objektnummer: (vectorize.Result, Source,
        Bild behalten)}. Neue Quelle mit der Seite, in der jedes Bild durch seine Flächen ersetzt ist (bzw. die Flächen
        über dem Bild liegen), mit Rückgängig. Die Flächen eines Bildes werden gruppiert (ein Rückgängig-Schritt).
        Rückgabe: (neue PageRef oder None, [neue Objektnummern])."""
        from . import fitpage, groups
        if not jobs:
            return None, []
        n_undo = len(self._undo)
        path = self._new_geo_file("vektor_")
        pl, new = fitpage.build_vectorized(self, ref, jobs, path)
        if not new:
            return None, []
        self._adopt(path, [(ref, 0, pl)], progress)
        nsi = len(self.sources) - 1
        og = self.groups_of(nsi, 0)[0]
        changed = False
        for oi in sorted(new):
            if len(new[oi]) > 1:
                og, gid = groups.group(og, set(new[oi]))
                changed = changed or gid is not None
        if changed:
            self.set_groups(nsi, 0, obj=og)
            self.squash_undo(n_undo)
        allnew = sorted(j for v in new.values() for j in v)
        return self.pages[self.find(ref.uid)], allnew

    def vec_edit(self, ref, fn, progress=None, prefix="objekte_"):
        """Objekte einer Seite bearbeiten (Anordnen, Ausrichten, Formen, Knoten – seit 1.12.0): fn(vecedit.Page) →
        (Plan, …) oder None. Neue Quelle mit der geänderten Seite (Rückgängig, Zuweisungen/Gruppen umgerechnet).
        Rückgabe: (neue PageRef, Rest des Ergebnisses von fn) bzw. (None, None), wenn sich nichts ändert."""
        from . import fitpage
        path = self._new_geo_file(prefix)
        r = fitpage.build_vecedit(self, ref, fn, path)
        if r is None or r[0] is None:
            return None, None
        self._adopt(path, [(ref, 0, r[0])], progress)
        return self.pages[self.find(ref.uid)], r[1:]

    def recolor_objects(self, ref, idxs, name, lab, target, progress=None, device=None):
        """Markierten Objekten einer Seite die Spotfarbe `name` geben (Fläche/Kontur/beides, Tonwert vorhandener
        Spotfarben bleibt): neue Quelle mit der umgefärbten Seite (mit Rückgängig). Rückgabe: (Anzahl, übersprungen)."""
        from . import fitpage
        if not idxs:
            return 0, {}
        path = self._new_geo_file("spot_")
        pl, n, skipped = fitpage.build_recolored(self, ref, idxs, name, lab, target, path, device)
        if n:
            self._adopt(path, [(ref, 0, pl)], progress)
        return n, skipped

    def offset_cuts(self, ref, items, progress=None):
        """Schneidekontur-Linien der Datei versetzen (neue Quelle wie „Element entfernen“). items = {Objekt: mm}.
        Rückgabe: (versetzt, übersprungen {Grund: Anzahl}, neue PageRef oder None)."""
        from . import fitpage
        path = self._new_geo_file("kontur_")
        pl, n, skipped = fitpage.build_cut_offset(self, ref, items, path)
        if not n:
            return 0, skipped, None
        self._adopt(path, [(ref, 0, pl)], progress)
        return n, skipped, self.pages[self.find(ref.uid)]

    def combine_objects(self, ref, items, progress=None, target=None):
        """Objekte/Teile verschiedener Objekte einer Seite zu einem Pfad kombinieren (neue Quelle, Rückgängig).
        Rückgabe: neue Nummer des kombinierten Objekts oder Fehlertext."""
        from . import fitpage
        path = self._new_geo_file("komb_")
        pl, tgt = fitpage.build_combined(self, ref, items, path, target)
        if pl is None:
            return tgt
        self._adopt(path, [(ref, 0, pl)], progress)
        key = (len(self.sources) - 1, 0)
        v = self.sel_split.get(key)
        if v and tgt in v[1]:                           # das kombinierte Objekt gilt wieder als Ganzes
            o = v[1] - {tgt}
            c = frozenset(x for x in v[2] if x[0] != tgt)
            og, cg = self.groups_of(*key)
            self._store_split(key, v[0], o, c, og, cg)
        return tgt

    def _new_geo_file(self, prefix):
        fd, path = tempfile.mkstemp(suffix=".pdf", prefix=prefix, dir=recolor.temp_dir())
        os.close(fd)
        if not hasattr(self, "geo_files"):
            self.geo_files = []
        self.geo_files.append(path)
        return path

    def _carry_extra(self, pairs, nsi, path):
        """Überfüllung und ausgenommene Farbregel-Konturen auf umgebaute/kopierte Seiten übertragen.
        pairs = [((alte Quelle, Seite), neue Seite in Quelle nsi)]. Rückgabe (page_bleed, rule_skip) neu."""
        from . import fitpage
        bleed, skip = dict(self.page_bleed), dict(self.rule_skip)
        maps = {}
        for (osi, opi), k in pairs:
            if (osi, opi) in self.page_bleed:
                bleed[(nsi, k)] = self.page_bleed[(osi, opi)]
            if (osi, opi) in self.page_bleed_mode:
                self.page_bleed_mode[(nsi, k)] = self.page_bleed_mode[(osi, opi)]
            if self.page_edge.get((osi, opi)):
                self.page_edge[(nsi, k)] = True
            keys = self.rule_skip.get((osi, opi))
            if not keys:
                continue
            out = set()
            for rk in keys:
                (space, vals), use = rk
                if isinstance(space, tuple) and space[0] == "ICC":
                    if osi not in maps:
                        try:
                            maps[osi] = fitpage.icc_map(self.sources[osi].path, path)
                        except Exception:
                            maps[osi] = {}
                    m = maps[osi]
                    if space[1] == osi and space[2] in m:
                        out.add(((("ICC", nsi, m[space[2]], space[3]), vals), use))
                else:
                    out.add(rk)
            if out:
                skip[(nsi, k)] = frozenset(out)
        return bleed, skip

    def _adopt(self, path, items, progress=None):
        """Neue Quelle `path` übernehmen: items = [(alte PageRef, Seite in der neuen Quelle, plan)]."""
        from . import fitpage
        src = read_source(path)
        if items:
            src.oi_from = getattr(self.sources[items[0][0].src], "oi_from", None) or self.sources[items[0][0].src].path
        self.sources.append(src)
        nsi = len(self.sources) - 1
        new_rules = dict(self.rules)
        new_sel = dict(self.sel_rules)
        # ICC-Farbregeln der beteiligten Quellen auf die neue Quelle übertragen
        for osi in sorted({ref.src for ref, _k, _pl in items}):
            m = fitpage.icc_map(self.sources[osi].path, path)
            for ((space, vals), use), v in self.rules.items():
                if isinstance(space, tuple) and space[0] == "ICC" and space[1] == osi and space[2] in m:
                    new_rules[((("ICC", nsi, m[space[2]], space[3]), vals), use)] = v
        # Objektauswahl: Nummern umrechnen (entfernte/ausgeblendete Objekte, vorangestellte Randfläche)
        from . import cutshape
        new_shape = dict(self.sel_shape)
        repl = {}
        for ref, k, pl in items:
            repl[ref.uid] = PageRef(ref.uid, nsi, k, ref.rot)
            for key, idxs in self.sel_rules.items():
                if key[0] == ref.src and key[1] == ref.index:
                    nid = frozenset(j for i in idxs for j in fitpage.remap_many(i, pl))     # 318: getrennte Teile
                    if key in self.sel_shape:
                        dsc = self.sel_shape[key]
                        fm = cutshape.follow_matrix(idxs, pl)      # 227: Form-Kontur zieht mit den Objekten mit
                        if fm is not None:
                            dsc = cutshape.transform(dsc, fm)
                        moved = cutshape.move(dsc, pl)
                        if not nid and "final" in pl:       # 264: nach Beschneiden nur Konturen auf der Seite
                            moved = cutshape.clip_to(moved, _part_box(pl))
                            if moved is None:
                                continue
                        new_shape[(nsi, k) + key[2:]] = moved
                        nid = nid or cutshape.SHAPE_ONLY
                    if nid:
                        new_sel[(nsi, k) + key[2:]] = nid
        new_bleed, new_skip = self._carry_extra([((ref.src, ref.index), k) for ref, k, _pl in items], nsi, path)
        self._push()
        for ref, k, pl in items:
            self._remap_split((ref.src, ref.index), (nsi, k), pl)
            self._remap_adjust((ref.src, ref.index), (nsi, k), pl)
        self.pages = [repl.get(r.uid, r) for r in self.pages]
        self.rules = new_rules
        self.sel_rules = new_sel
        self.sel_shape = {k: v for k, v in new_shape.items() if k in new_sel}
        self.page_bleed, self.rule_skip = new_bleed, new_skip
        if self.rules or self.sel_rules or self.page_bleed or self.box == pboxes.ALL:
            self._apply_rules(progress)

    # ------------------------------------------------------------------
    def delete(self, uids):
        uids = set(uids)
        keep = [r for r in self.pages if r.uid not in uids]
        if not keep or len(keep) == len(self.pages):
            return False
        self._push()
        self.pages = keep
        return True

    def rotate(self, uids, delta):
        uids = set(uids)
        if not uids:
            return False
        self._push()
        self.pages = [r.rotated(delta) if r.uid in uids else r for r in self.pages]
        return True

    def insert_blank(self, uid):
        """Leere Seite in Größe der Seite uid direkt dahinter einfügen (seit 1.14.0, Punkt 177): Media-, Crop-, Trim-,
        Bleed-, ArtBox, /Rotate und /UserUnit wie das Original, Drehung in PrimeView ebenso. Rückgabe: neue PageRef."""
        pos = next((i for i, r in enumerate(self.pages) if r.uid == uid), None)
        if pos is None:
            return None
        r = self.pages[pos]
        path = self._new_geo_file("leer_")
        out = pikepdf.new()
        try:
            with pikepdf.open(self.sources[r.src].path) as pdf:
                pg = pdf.pages[r.index].obj
                mb = [float(v) for v in pg.get("/MediaBox", pdf.pages[r.index].mediabox)]
                d = pikepdf.Dictionary(Type=pikepdf.Name.Page, MediaBox=pikepdf.Array(mb),
                                       Resources=pikepdf.Dictionary())
                for key in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox", "/Rotate", "/UserUnit"):
                    v = pg.get(key)
                    if v is None:
                        try:
                            v = pdf.pages[r.index].obj.get(key)    # geerbt über den Seitenbaum
                        except Exception:
                            v = None
                    if v is not None:
                        d[key] = pikepdf.Array([float(x) for x in v]) if isinstance(v, pikepdf.Array) else v
                out.pages.append(pikepdf.Page(out.make_indirect(d)))
                oi = pdf.Root.get("/OutputIntents")         # 329
                if oi is not None:
                    from .fitpage import copy_any
                    out.Root.OutputIntents = copy_any(out, pdf, oi)
                out.save(path)
        finally:
            out.close()
        src = read_source(path)
        self.sources.append(src)
        new = PageRef(next(_uid), len(self.sources) - 1, 0, r.rot)
        self._push()
        if self.rules or self.sel_rules or self.box == pboxes.ALL:
            self._apply_rules()
        self.pages = self.pages[:pos + 1] + [new] + self.pages[pos + 1:]
        return new

    def duplicate(self, uids):
        """Markierte Seiten duplizieren: jede Kopie kommt direkt hinter ihr Original. Die Kopien sind eigene Seiten
        (neue Quelle, kopiert aus der jeweiligen Quelldatei) – Zuweisungen der Objektauswahl, Gruppierung/Kombination,
        Überfüllung und ausgenommene Farbregel-Konturen werden übernommen und gelten danach je Seite getrennt.
        Rückgabe: Liste der neuen PageRefs."""
        from . import fitpage
        uids = set(uids)
        todo = [r for r in self.pages if r.uid in uids]
        if not todo:
            return []
        path = self._new_geo_file("kopie_")
        out = pikepdf.new()
        opened = {}
        try:
            for r in todo:
                sp = self.sources[r.src].path
                if sp not in opened:
                    opened[sp] = pikepdf.open(sp)
                out.pages.append(opened[sp].pages[r.index])
            # Output Intent der ersten Quelle mitnehmen (Anzeige/Speichern wie beim Original)
            try:
                first = opened[self.sources[todo[0].src].path]
                if "/OutputIntents" in first.Root and "/OutputIntents" not in out.Root:
                    from .fitpage import copy_any
                    out.Root.OutputIntents = copy_any(out, first, first.Root.OutputIntents)
            except Exception:
                pass
            out.save(path)
        finally:
            out.close()
            for p in opened.values():
                try:
                    p.close()
                except Exception:
                    pass
        src = read_source(path)
        self.sources.append(src)
        nsi = len(self.sources) - 1
        new_rules = dict(self.rules)
        for osi in sorted({r.src for r in todo}):
            m = fitpage.icc_map(self.sources[osi].path, path)
            for ((space, vals), use), v in self.rules.items():
                if isinstance(space, tuple) and space[0] == "ICC" and space[1] == osi and space[2] in m:
                    new_rules[((("ICC", nsi, m[space[2]], space[3]), vals), use)] = v
        new_sel = dict(self.sel_rules)
        new_shape = dict(self.sel_shape)
        copies = {}
        for k, r in enumerate(todo):
            copies[r.uid] = PageRef(next(_uid), nsi, k, r.rot)
            for key, idxs in self.sel_rules.items():
                if key[0] == r.src and key[1] == r.index:
                    new_sel[(nsi, k) + key[2:]] = idxs
                    if key in self.sel_shape:
                        new_shape[(nsi, k) + key[2:]] = self.sel_shape[key]
        new_bleed, new_skip = self._carry_extra([((r.src, r.index), k) for k, r in enumerate(todo)], nsi, path)
        self._push()
        for k, r in enumerate(todo):
            v = self.sel_split.get((r.src, r.index))
            if v:
                self.sel_split[(nsi, k)] = v
            self._remap_adjust((r.src, r.index), (nsi, k), None)
        pages = []
        for r in self.pages:
            pages.append(r)
            if r.uid in copies:
                pages.append(copies[r.uid])
        self.pages = pages
        for old_uid, cp in copies.items():                  # 312: Bohrmarken gehen mit der Kopie mit
            if old_uid in self.page_holes:
                self.page_holes = dict(self.page_holes)
                self.page_holes[cp.uid] = dict(self.page_holes[old_uid])
        self.rules = new_rules
        self.sel_rules = new_sel
        self.sel_shape = new_shape
        self.page_bleed, self.rule_skip = new_bleed, new_skip
        if self.rules or self.sel_rules or self.page_bleed or self.box == pboxes.ALL:
            self._apply_rules()
        return [copies[r.uid] for r in todo]

    def bleed_count(self, si, pi):
        """Anzahl der Objekte, die auf der Seite eine Überfüllung bekommen haben (None = keine Überfüllung verlangt)."""
        if not self.page_bleed.get((si, pi)) and not any(
                k[0] == si and k[1] == pi and k[2] == recolor.CUT and not k[5] and recolor.cut_bleed_of(k)
                and recolor.cut_bleed_of(k)[0] > 0 for k in self.sel_rules):
            return None
        return recolor.BLEED_STATS.get(os.path.abspath(self.sources[si].view_path), {}).get(pi, 0)

    def bleed_outside(self, si, pi):
        """Ragt die Überfüllung über die Seite (MediaBox)? (seit 1.8.37)"""
        return bool(recolor.BLEED_OUT.get(os.path.abspath(self.sources[si].view_path), {}).get(pi, False))

    def bleed_img_count(self, si, pi):
        """Davon überfüllte Bilder (seit 1.8.37)."""
        return recolor.BLEED_IMG.get(os.path.abspath(self.sources[si].view_path), {}).get(pi, 0)

    def color_cuts(self, si, pi, skip=None):
        """Schneidekonturen aus Farbregeln auf einer Seite, die dort gelten: [(Regel-Schlüssel des Dokuments,
        (Name, Lab), Fläche innerhalb der Kontur)]."""
        sr = {k: v for k, v in self._src_rules(si, self.rules).items() if k[1] == recolor.CUT}
        if not sr and not recolor.conv_rules(self._src_rules(si, self.rules)):
            return []
        scan = self.ensure_scan(si)
        skip = (self.rule_skip if skip is None else skip).get((si, pi), frozenset())
        out = []
        for keys, tgt, g in recolor.rule_cut_shapes(self.sources[si].path, self._src_rules(si, self.rules), scan, pi):
            dk = frozenset((self.doc_key(si, k), u) for k, u in keys)
            if dk & skip:
                continue
            out.append((dk, tgt, g))
        return out

    def conv_keys(self, si):
        """Farbschlüssel der Quelle, deren Konturen eine Farbregel in Schneidekonturen umwandelt (Punkt 85)."""
        try:
            return list(recolor.conv_rules(self._src_rules(si, self.rules)))
        except Exception:
            return []

    @staticmethod
    def is_conv_key(dk):
        """Regel-Schlüssel einer Farbregel-Kontur aus umgewandelten Linien (Verwendung „s“/„a“ statt „c“)?"""
        return any(u in ("s", "a") for _k, u in dk)

    def convert_file_cuts(self, ref, items, lab_of=None, progress=None, tol=0.0, keep_open=True, name=None,
                          off=0.0, holes=True, rnd=True, bleed=None, report=None, open_as_line=False):
        """Schneidekontur-Linien der Datei in PrimeView-Schneidekonturen umwandeln (Punkt 83, ein Rückgängig-Schritt):
        die Linien werden entfernt, ihre geschlossenen Konturen als Form-Kontur zugewiesen (Spotfarbe der Linie, Abstand 0,
        innere Konturen). items = Objekt bzw. (Objekt, Teil). Rückgabe: (umgewandelt, offen übrig).
        Seit 1.9.12 (Punkt 146): tol (pt) > 0 schließt offene Linien, deren Enden so nah beieinander liegen, und verkettet
        offene Stücke, deren Enden sich treffen, zu Ringen. Übrige offene Linien bleiben stehen (keep_open, offene
        Schneidelinie ohne Überfüllung); keep_open=False entfernt sie wie bisher mit (doppelte Linien, dedup_conv_cuts).
        name: Spotfarbe der neuen Kontur statt der der Linie (Linie übernehmen, Punkt 140); off/holes/rnd/bleed wie im
        Dialog „Schneidekontur“ (bleed = (mm, Form) oder None). report: dict bekommt "rings" (verkettet/geschlossen) und
        "left" (übrige offene Teilpfade)."""
        from . import objsel, cutshape
        from shapely.ops import unary_union
        from shapely.geometry import Polygon
        si, pi = ref.src, ref.index
        po = objsel.page_objects(self.sources[si].path, pi)
        groups, nopen = {}, 0
        pieces = {}                             # Spotfarbe -> [((Eintrag, Teilpfad), Punkte)]
        bez_src = {}                            # Spotfarbe -> [(oi, Teilpfade, Fläche)] – Bézierkurven (263)
        entries = []                            # je Eintrag: (oi, [(Teilpfad-Index, Teil-Index oder None)], ganz?)
        consumed = set()                        # (oi, Teilpfad) – wird Schneidekontur, Linie entfällt

        def spot_of(o):
            if name:
                return name
            nms = objsel._spot_names(o.scol[0]) if o.scol else []
            return nms[0] if nms else recolor.cut_default()
        for it in items:
            oi = it[0] if isinstance(it, tuple) else it
            o = po.objs[oi]
            if isinstance(it, tuple):
                k = it[1]
                sub = o.part_sub[k] if o.part_sub and k < len(o.part_sub) else None
                sl = [(sub, k)] if sub is not None and sub < len(o.subs or ()) else []
            else:
                objsel.parts(po, oi)
                if o.part_sub and len(o.part_sub) > 1:
                    sl = [(s_, k_) for k_, s_ in enumerate(o.part_sub) if s_ is not None and s_ < len(o.subs or ())]
                    covered = {s_ for s_, _k in sl}
                    sl += [(s_, None) for s_ in range(len(o.subs or ())) if s_ not in covered]
                else:
                    sl = [(s_, None) for s_ in range(len(o.subs or ()))]
            entries.append((oi, sl, not isinstance(it, tuple)))
            nm = spot_of(o)
            closed = []
            for s_, _k in sl:
                _a, _b, pts, c = o.subs[s_]
                if c and len(pts) >= 3:
                    closed.append(pts)
                    consumed.add((oi, s_))
                elif not c and len(pts) >= 2:
                    pieces.setdefault(nm, []).append(((oi, s_), pts))
            if closed:
                try:
                    from . import corel
                    g = corel._obj_geometry({"kind": "fill", "subs": closed, "eo": True})
                except Exception:
                    g = None
                if g is not None and not g.is_empty:
                    groups.setdefault(nm, []).append(g)
                    bez_src.setdefault(nm, []).append((oi, [s_ for s_, _k in sl if (oi, s_) in consumed], g))
        nrings = 0
        no_bez = set()
        left = []
        for nm, pcs in pieces.items():
            if tol and tol > 0:
                rings, rest = cutshape.close_open(pcs, float(tol))
            else:
                rings, rest = [], [pid for pid, _p in pcs]
            for pts, ids in rings:
                try:
                    g = Polygon(pts).buffer(0)
                except Exception:
                    g = None
                if g is None or g.is_empty or g.area < 1e-3:
                    rest += ids
                    continue
                groups.setdefault(nm, []).append(g)
                consumed.update(ids)
                nrings += 1
                no_bez.add(nm)
            left += rest
        lines = []                              # 259: offene Linien als offene Flex-cut-Kontur [(Name, Teilpfad)]
        if open_as_line and left:
            pid2nm = {pid: nm for nm, pcs in pieces.items() for pid, _p in pcs}
            try:
                from . import vecedit as V
                path0 = self.sources[si].path
                _s0, one0, _n0 = objsel.prepared_page(path0, pi)
                pg0 = V.Page(one0, objsel.raw_cached(path0, pi))
                cache = {}
                for oi, s_ in left:
                    if oi not in cache:
                        cache[oi] = V.object_subpaths(pg0, oi)
                    subs_o = cache[oi]
                    if len(subs_o) != len(po.objs[oi].subs or ()) or s_ >= len(subs_o):
                        continue
                    lines.append((pid2nm.get((oi, s_)) or name or recolor.cut_default(), dict(subs_o[s_], closed=False)))
                    consumed.add((oi, s_))
                left = [pid for pid in left if pid not in consumed]
            except Exception:
                lines = []
        nopen = len(left)
        if report is not None:
            report["rings"] = nrings
            report["left"] = list(left)
            report["lines"] = len(lines)
        if not keep_open:
            consumed.update(left)
        if not groups and not lines:
            return 0, nopen
        # zu entfernende Linien: ganzes Objekt, wenn alle seine Teilpfade aufgehen, sonst nur die Teile
        drop = []
        for oi, sl, whole in entries:
            o = po.objs[oi]
            mine = [(s_, k_) for s_, k_ in sl if (oi, s_) in consumed]
            if not mine:
                continue
            all_subs = {s_ for s_ in range(len(o.subs or ()))}
            if whole and {s_ for s_, _k in mine} >= all_subs:
                drop.append(oi)
            elif len(mine) == len(sl) and not whole:
                drop.append((oi, sl[0][1]) if sl[0][1] is not None else oi)
            else:
                ks = [k_ for _s, k_ in mine if k_ is not None]
                if len(ks) == len(mine):
                    drop += [(oi, k_) for k_ in ks]
                elif {s_ for s_, _k in mine} >= all_subs:
                    drop.append(oi)
                # sonst: Teilpfad ohne eigenen Teil – Linie bleibt (lieber doppelt als verloren)
        drop = sorted(set(drop), key=lambda x: (x if isinstance(x, tuple) else (x, -1)))
        path = self._new_geo_file("kontur_")
        from . import fitpage
        pl = fitpage.build_deleted(self, ref, drop, path)
        self._adopt(path, [(ref, 0, pl)], progress)
        cur = self.pages[self.find(ref.uid)]
        po2 = objsel.page_objects(self.sources[cur.src].path, cur.index)
        bez_of = {}
        try:
            bez_of = self._file_bez(si, pi, bez_src, no_bez)
        except Exception:
            bez_of = {}
        n = 0
        for nm, gs in groups.items():
            g = unary_union(gs)
            d0 = cutshape.to_desc(g)
            if d0 is not None and bez_of.get(nm):
                d0 = cutshape.with_bez(d0, bez_of[nm])
            d = cutshape.move(d0, pl)
            if d is None:
                continue
            g2 = cutshape.geom(d)
            zone = g2.buffer(0.6)
            objs = frozenset(o.idx for o in po2.objs if o.visible and o.geom is not None
                             and not objsel.is_cut_obj(o) and o.geom.within(zone)) or cutshape.SHAPE_ONLY
            lab = None
            if lab_of is not None:
                try:
                    lab = lab_of(nm)
                except Exception:
                    lab = None
            lab = tuple(lab) if lab is not None else recolor.CUT_LAB
            key = (cur.src, cur.index, recolor.CUT, nm, lab, float(off or 0.0), bool(holes), bool(rnd), next(_uid))
            if bleed is not None and float(off or 0.0) < 0.05:          # 339: auch negativ
                key = recolor.with_cut_bleed(key, (float(bleed[0] or 0.0), bleed[1]))
            self.sel_rules[key] = objs
            self.sel_shape[key] = d
            n += len(gs)
        for nm, sub in lines:                   # 259: offene Flex-cut-Linien
            d = cutshape.move(cutshape.line_desc([sub]), pl)
            if d is None:
                continue
            lab = None
            if lab_of is not None:
                try:
                    lab = lab_of(nm)
                except Exception:
                    lab = None
            lab = tuple(lab) if lab is not None else recolor.CUT_LAB
            key = (cur.src, cur.index, recolor.CUT, nm, lab, 0.0, False, True, next(_uid))
            self.sel_rules[key] = cutshape.SHAPE_ONLY
            self.sel_shape[key] = d
            n += 1
        if n:
            self._apply_rules(progress)
        return n, nopen

    def _file_bez(self, si, pi, bez_src, no_bez):
        """Bézierknoten der umgewandelten geschlossenen Linien je Spotfarbe (Punkt 263) – nur wenn sich die Linien
        nicht überlappen (sonst passt die vereinigte Fläche nicht mehr zu den Kurven). {Name: subs_to_tuple}."""
        from . import objsel, vecedit as V
        path = self.sources[si].path
        _src, one, _n = objsel.prepared_page(path, pi)
        pg = V.Page(one, objsel.raw_cached(path, pi))
        out = {}
        for nm, lst in bez_src.items():
            if nm in no_bez:
                continue
            gs = [g for _oi, _sl, g in lst]
            bad = False
            for a in range(len(gs)):
                for b in range(a + 1, len(gs)):
                    if gs[a].intersects(gs[b]) and not gs[a].touches(gs[b]):
                        bad = True
                        break
                if bad:
                    break
            if bad:
                continue
            subs = []
            for oi, sl, _g in lst:
                try:
                    allsub = V.object_subpaths(pg, oi)
                except Exception:
                    bad = True
                    break
                o = pg.obj(oi)
                if len(allsub) != len(o.subs or ()):
                    bad = True
                    break
                subs += [dict(allsub[s_], closed=True) for s_ in sl if s_ < len(allsub)]
            if not bad and subs:
                out[nm] = V.subs_to_tuple(subs)
        return out

    def dedup_conv_cuts(self, names, lab=None, progress=None):
        """Doppelte Schnittkonturen nach dem Umwandeln entfernen (Punkt 100, seit 1.9.0): Schneidekontur-Linien der
        Datei in den Spotfarben `names` (Zielfarbe der Umwandlung, z. B. CutPath), die eine umgewandelte Kontur auf
        ≥ 0,5 mm Länge deckungsgleich überlagern (Toleranz 0,25 pt, Regel wie die rote Markierung), werden selbst
        umgewandelt (geschlossene Linien → Form-Kontur, beim Schreiben mit den umgewandelten Konturen derselben
        Spotfarbe vereinigt) bzw. entfernt (offene Linien, die zu ≥ 95 % doppelt liegen). Offene Linien, die nur
        teilweise doppelt liegen, bleiben (rot markiert). Ohne eigenen Rückgängig-Schritt-Zusammenschluss – der
        Aufrufer fasst mit squash_undo zusammen. Rückgabe: (umgewandelt, offen entfernt, teilweise belassen)."""
        from . import objsel, spotlib
        from shapely.geometry import LineString
        from shapely.ops import unary_union
        want = {spotlib.norm(n) for n in names}
        minlen = 0.5 * 72.0 / 25.4
        conv_n = open_n = part_n = 0
        for uid in [r.uid for r in self.pages]:
            i = self.find(uid)
            if i < 0:
                continue
            ref = self.pages[i]
            si, pi = ref.src, ref.index
            try:
                conv = [g for dk, _t, g in self.color_cuts(si, pi) if self.is_conv_key(dk) and g is not None]
            except Exception:
                conv = []
            if not conv:
                continue
            zone = unary_union([g.boundary for g in conv]).buffer(0.25)
            po = objsel.page_objects(self.sources[si].path, pi)
            convk = self.conv_keys(si)
            items, nopen_here = [], 0
            for o in po.objs:
                if not (o.visible and o.geom is not None and objsel.is_cut_obj(o)) or not o.subs:
                    continue
                if convk and any(recolor.scol_matches(o.scol, k) for k in convk):
                    continue
                nm = objsel._spot_names(o.scol[0]) or []
                if not any(spotlib.norm(n) in want for n in nm):
                    continue
                total = ov = 0.0
                closed_all, open_all = True, True
                for (_a, _b, pts, closed) in o.subs:
                    if not pts or len(pts) < 2:
                        continue
                    try:
                        ls = LineString(list(pts) + ([pts[0]] if closed else []))
                        total += ls.length
                        ov += ls.intersection(zone).length
                    except Exception:
                        continue
                    closed_all = closed_all and bool(closed) and len(pts) >= 3
                    open_all = open_all and not closed
                if ov < minlen:
                    continue
                if closed_all:
                    items.append(o.idx)
                elif open_all and total > 0 and ov >= 0.95 * total:
                    items.append(o.idx)
                    nopen_here += 1
                else:
                    part_n += 1
            if not items:
                continue
            n, _no = self.convert_file_cuts(ref, items, (lambda _n: lab) if lab is not None else None, progress,
                                            keep_open=False)
            conv_n += n
            open_n += nopen_here
        return conv_n, open_n, part_n

    def cut_units(self, si, pi, members=False):
        """Einzelne Schneidekonturen einer Seite (je zusammenhängende Kontur eine Einheit), zum direkten Markieren:
        [dict(id, kind "sel"/"color"/"file", key, objs, tgt, item, line)] – line = Linie(n) der Kontur
        (shapely, Seitenkoordinaten der Originalquelle). Zwischengespeichert, bis sich die Zuweisungen ändern.
        Gruppen verschmolzener Konturen mit eigenen Werten (Punkt 99): eine Einheit mit "keys" (alle Zuweisungen der
        Gruppe), "group"; members=True liefert zusätzlich je Zuweisung der Gruppe eine Einheit mit "member": True
        (Strg+Klick markiert eine einzelne Kontur der Gruppe)."""
        out = self._cut_units_all(si, pi)
        return out if members else [u for u in out if not u.get("member")]

    def cut_possible(self, si, pi):
        """324: Kann die Seite Schneidekonturen haben? Zuweisung „Schneidekontur“ auf der Seite, eine Farbregel nach
        Schneidekontur bzw. Umwandlung, oder eine Schneide-Spotfarbe irgendwo in der Datei. Sonst False – dann braucht
        die Hervorhebung keine Objektanalyse der Seite."""
        if any(k[0] == si and k[1] == pi and k[2] == recolor.CUT and v for k, v in self.sel_rules.items()):
            return True
        if any(k[1] in (recolor.CUT, "s", "a") for k in self.rules):
            return True
        return recolor.file_has_cut_cs(self.sources[si].path)

    def _cut_units_all(self, si, pi):
        from . import objsel
        from shapely.geometry import LineString, MultiLineString
        path = self.sources[si].path
        ck = (si, pi, path, frozenset((k, v, self.sel_shape.get(k)) for k, v in self.sel_rules.items()
                                      if k[0] == si and k[1] == pi),
              self.rule_skip.get((si, pi)), frozenset((k, v) for k, v in self.rules.items()
                                                      if k[1] in (recolor.CUT, "s", "a")))
        hit = self._cut_cache.get((si, pi))
        if hit is not None and hit[0] == ck:
            return hit[1]
        out = []
        if not self.cut_possible(si, pi):           # 324: ohne Schneidekonturen keine (teure) Objektanalyse
            self._cut_cache[(si, pi)] = (ck, out)
            return out
        po = objsel.page_objects(path, pi)

        def polys(g):
            return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]

        def lines(p):
            return MultiLineString([list(p.exterior.coords)] + [list(r.coords) for r in p.interiors])
        from . import cutshape
        groups = {}
        for k, objs in self.sel_rules.items():
            if k[0] != si or k[1] != pi or k[2] != recolor.CUT or not objs:
                continue
            gid = recolor.cut_group_of(k)
            if gid is not None:                # Gruppe mit eigenen Werten (Punkt 99): unten
                groups.setdefault(gid, []).append(k)
                continue
            if k in self.sel_shape and cutshape.is_line(self.sel_shape[k]):     # offene Flex-cut-Linie (259)
                lg = cutshape.line_geom(self.sel_shape[k])
                if lg is not None:
                    out.append({"kind": "sel", "key": k, "objs": frozenset(objs), "shape": True, "open": True,
                                "line": lg, "area": cutshape.line_area(self.sel_shape[k])})
                continue
            if k in self.sel_shape:            # Form-Kontur: Fläche aus der gespeicherten Form
                try:
                    g = recolor.sel_cut_shape(cutshape.geom(self.sel_shape[k]), float(k[5] or 0), bool(k[6]),
                                              bool(k[7]))
                except Exception:
                    continue
                d = self.sel_shape[k]
                if cutshape.is_rings(d, k) and not recolor.cut_combo_of(k):    # aufgelöst (Strg+K, seit 1.9.10)
                    from shapely.geometry import Polygon
                    for ext, holes in d[1]:
                        if len(ext) < 3:
                            continue
                        try:
                            out.append({"kind": "sel", "key": k, "objs": frozenset(objs), "shape": True,
                                        "ring": (ext, None), "line": LineString(list(ext) + [ext[0]]),
                                        "area": Polygon(ext).buffer(0)})
                            for h in holes:
                                if len(h) >= 3:
                                    out.append({"kind": "sel", "key": k, "objs": frozenset(objs), "shape": True,
                                                "ring": (ext, h), "hole": True, "line": LineString(list(h) + [h[0]]),
                                                "area": Polygon(h).buffer(0)})
                        except Exception:
                            continue
                    continue
                if recolor.cut_combo_of(k) and polys(g):           # kombiniert: eine Einheit (seit 1.8.41)
                    ps = polys(g)
                    out.append({"kind": "sel", "key": k, "objs": frozenset(objs), "shape": True, "combo": True,
                                "line": MultiLineString([c for p in ps for c in lines(p).geoms]),
                                "area": g if len(ps) > 1 else ps[0]})
                    continue
                for p in polys(g):
                    out.append({"kind": "sel", "key": k, "objs": frozenset(objs), "line": lines(p), "area": p,
                                "shape": True})
                continue
            try:
                g = recolor.sel_cut_shape(objsel.shape(path, pi, objs), float(k[5] or 0),
                                          bool(k[6]) if len(k) > 6 else False, bool(k[7]) if len(k) > 7 else True)
            except Exception:
                continue
            geoms = {i: objsel.item_geom(po, i) for i in objs}
            if recolor.cut_combo_of(k) and polys(g):               # kombiniert: eine Einheit (seit 1.8.41)
                ps = polys(g)
                out.append({"kind": "sel", "key": k, "objs": frozenset(objs), "combo": True,
                            "line": MultiLineString([c for p in ps for c in lines(p).geoms]),
                            "area": g if len(ps) > 1 else ps[0]})
                continue
            for p in polys(g):
                zone = p.buffer(0.6)
                mine = frozenset(i for i, gi in geoms.items() if gi is not None and gi.intersects(zone))
                if mine:
                    out.append({"kind": "sel", "key": k, "objs": mine, "line": lines(p), "area": p})
        from shapely.ops import unary_union
        for gid, keys in groups.items():
            mem = []
            for k in sorted(keys, key=repr):
                objs = self.sel_rules[k]
                try:
                    base = cutshape.geom(self.sel_shape[k]) if k in self.sel_shape else objsel.shape(path, pi, objs)
                    g = recolor.sel_cut_shape(base, float(k[5] or 0), bool(k[6]), bool(k[7]))
                except Exception:
                    continue
                ps = polys(g) if g is not None else []
                if not ps:
                    continue
                mem.append({"kind": "sel", "key": k, "objs": frozenset(objs), "member": True, "group": gid,
                            "shape": k in self.sel_shape,
                            "line": MultiLineString([c for p in ps for c in lines(p).geoms]),
                            "area": g if len(ps) > 1 else ps[0]})
            if not mem:
                continue
            try:
                G = unary_union([m["area"] for m in mem])
            except Exception:
                continue
            ps = polys(G)
            if not ps:
                continue
            out.append({"kind": "sel", "key": mem[0]["key"], "keys": [m["key"] for m in mem], "group": gid,
                        "objs": frozenset().union(*[m["objs"] for m in mem]), "combo": True,
                        "line": MultiLineString([c for p in ps for c in lines(p).geoms]),
                        "area": G if len(ps) > 1 else ps[0]})
            out += mem
        try:
            cuts = self.color_cuts(si, pi)
        except Exception:
            cuts = []
        for dk, tgt, g in cuts:
            for p in polys(g):
                zone = p.buffer(0.6)
                mine = frozenset(o.idx for o in po.objs if o.visible and o.geom is not None
                                 and not objsel.is_cut_obj(o) and o.geom.within(zone))
                out.append({"kind": "color", "key": dk, "tgt": tgt, "objs": mine, "line": lines(p), "area": p})
        convk = self.conv_keys(si)
        for o in po.objs:
            if not (o.visible and o.geom is not None and objsel.is_cut_obj(o)):
                continue
            if convk and any(recolor.scol_matches(o.scol, k) for k in convk):
                continue                       # wird über „Farben ersetzen“ umgewandelt (Einheit der Farbregel)
            ps = objsel.parts(po, o.idx)
            subs = o.subs or ()
            if len(ps) > 1:
                for k2, sub in enumerate(o.part_sub):
                    if sub is None or sub >= len(subs):
                        continue
                    pts = list(subs[sub][2])
                    if len(pts) >= 2:
                        out.append({"kind": "file", "key": o.idx, "item": (o.idx, k2),
                                    "line": LineString(pts + ([pts[0]] if subs[sub][3] else []))})
            else:
                ls = [list(sb[2]) + ([sb[2][0]] if sb[3] else []) for sb in subs if len(sb[2]) >= 2]
                if ls:
                    out.append({"kind": "file", "key": o.idx, "item": o.idx, "line": MultiLineString(ls)})
        for n, u in enumerate(out):
            u["id"] = n
        self._cut_cache[(si, pi)] = (ck, out)
        return out

    def cut_removal(self, si, pi, ids, shapes=None):
        """Neue Zuweisungen/Ausnahmen, wenn die Schneidekonturen `ids` (aus cut_units) entfernt werden:
        (sel_rules, rule_skip, zu entfernende Konturlinien der Datei [Objekt bzw. (Objekt, Teil)]). shapes: dict, das
        die neuen Form-Konturen bekommt (seit 1.8.38)."""
        from . import cutshape
        units = self.cut_units(si, pi, members=True)
        ids = set(ids)
        sel = dict(self.sel_rules)
        skip = dict(self.rule_skip)
        if shapes is not None:
            shapes.clear()
            shapes.update(self.sel_shape)
        else:
            shapes = dict(self.sel_shape)
        file_items = []
        drop = [u for u in units if u["id"] in ids]
        for u in drop:
            if u.get("keys"):                  # ganze Gruppe (Punkt 99)
                for k in u["keys"]:
                    sel.pop(k, None)
                    shapes.pop(k, None)
                continue
            if u.get("member"):                # eine Kontur aus einer Gruppe: nur diese Zuweisung
                sel.pop(u["key"], None)
                shapes.pop(u["key"], None)
                continue
            if u["kind"] == "sel" and u.get("ring"):         # aufgelöste Kontur: Außenkontur (mit Löchern) bzw. Loch
                d = cutshape.without_ring(shapes.get(u["key"]), *u["ring"])
                if d is None:
                    sel.pop(u["key"], None)
                    shapes.pop(u["key"], None)
                else:
                    shapes[u["key"]] = d
                continue
            if u["kind"] == "sel" and u.get("shape"):
                d = cutshape.without(shapes.get(u["key"]), u["area"])
                if d is None:
                    sel.pop(u["key"], None)
                    shapes.pop(u["key"], None)
                else:
                    shapes[u["key"]] = d
                continue
            if u["kind"] == "sel":
                v = sel.get(u["key"], frozenset()) - u["objs"]
                if v:
                    sel[u["key"]] = v
                else:
                    sel.pop(u["key"], None)
        for dk in {u["key"] for u in drop if u["kind"] == "color"}:
            skip[(si, pi)] = frozenset(skip.get((si, pi), frozenset()) | dk)
            keep = [u for u in units if u["kind"] == "color" and u["key"] == dk and u["id"] not in ids]
            if keep and self.is_conv_key(dk):   # umgewandelte Linien: übrige Konturen als Form-Kontur behalten
                from shapely.ops import unary_union
                name, lab = keep[0]["tgt"]
                d = cutshape.to_desc(unary_union([u["area"] for u in keep]))
                if d is not None:
                    k2 = (si, pi, recolor.CUT, name, tuple(lab) if lab is not None else None, 0.0, True, True,
                          next(_uid))
                    sel[k2] = frozenset().union(*[u["objs"] for u in keep]) or cutshape.SHAPE_ONLY
                    shapes[k2] = d
            elif keep:                       # übrige Konturen dieser Farbregel als Zuweisung der Objektauswahl behalten
                name, lab = keep[0]["tgt"]
                k2 = (si, pi, recolor.CUT, name, tuple(lab) if lab is not None else None, 0.0, True, True)
                objs = frozenset().union(*[u["objs"] for u in keep])
                if objs:
                    sel[k2] = frozenset(sel.get(k2, frozenset()) | objs)
        byobj = {}
        for u in drop:
            if u["kind"] == "file":
                byobj.setdefault(u["key"], []).append(u["item"])
        for oi, items in byobj.items():
            total = sum(1 for u in units if u["kind"] == "file" and u["key"] == oi)
            file_items += [oi] if len(items) >= total else items
        return sel, skip, file_items

    def cut_split_rings(self, si, pi, ids, shapes=None):
        """Kontur auflösen (Strg+K, Punkt 125, seit 1.9.10): die Schneidekonturen `ids` (aus cut_units) werden mit ihrer
        fertigen Form (Abstand, Ecken eingerechnet) zu einer Form-Kontur ohne Abstand, deren Außenkontur und Löcher
        einzeln markierbar sind (ein gelöschtes Loch wird nicht geschnitten; die gelöschte Außenkontur nimmt ihre Löcher
        mit). Rückgabe: (sel_rules, rule_skip, Anzahl aufgelöster Konturen) – shapes bekommt die Form-Konturen. Konturen
        ohne Löcher und Linien der Datei bleiben."""
        from . import cutshape
        units = {u["id"]: u for u in self.cut_units(si, pi, members=True)}
        todo = []
        for i in ids:
            u = units.get(i)
            if u is None or u["kind"] not in ("sel", "color") or u.get("ring") or u.get("keys") or u.get("combo") \
                    or u.get("member"):
                continue
            a = u.get("area")
            ps = [p for p in getattr(a, "geoms", [a]) if p is not None and p.geom_type == "Polygon"]
            if not any(len(p.interiors) for p in ps):
                continue
            todo.append(u)
        if shapes is None:
            shapes = {}
        if not todo:
            shapes.clear()
            shapes.update(self.sel_shape)
            return dict(self.sel_rules), dict(self.rule_skip), 0
        sel, skip, _f = self.cut_removal(si, pi, [u["id"] for u in todo], shapes=shapes)
        for u in todo:
            if u["kind"] == "sel":
                k = u["key"]
                name, lab = k[3], k[4]
                rnd = bool(k[7]) if len(k) > 7 else True
                own = tuple(k[9:10])
            else:
                name, lab = u["tgt"]
                lab = tuple(lab) if lab is not None else None
                rnd, own = True, ()
            d = cutshape.to_desc(u["area"], cutshape.RINGS)
            if d is None:
                continue
            k2 = (si, pi, recolor.CUT, name, lab, 0.0, True, rnd, next(_uid)) + own
            sel[k2] = frozenset(u["objs"]) or cutshape.SHAPE_ONLY
            shapes[k2] = d
        return sel, skip, len(todo)

    def set_edge_bleed(self, refs, mm, mode="edges", progress=None):
        """Überfüllung an den Seitenrändern (258) für die Seiten refs setzen (mm > 0) bzw. entfernen (0). Seiten mit
        Schneidekontur werden übersprungen (dort gilt die Überfüllung an den Konturen). Ein Rückgängig-Schritt.
        Rückgabe (geänderte Seiten, übersprungene Seiten)."""
        from . import fitpage
        bleed, bmode, edge = dict(self.page_bleed), dict(self.page_bleed_mode), dict(self.page_edge)
        done, skipped, seen = 0, 0, set()
        for ref in refs:
            key = (ref.src, ref.index)
            if key in seen:
                continue
            seen.add(key)
            if mm and mm > 0:
                if fitpage.has_cut(self, ref):
                    skipped += 1
                    continue
                bleed[key] = float(mm)
                if mode == "mirror":
                    bmode[key] = "mirror"
                else:
                    bmode.pop(key, None)
                edge[key] = True
            else:
                if not edge.get(key):
                    continue
                edge.pop(key, None)
                bleed.pop(key, None)
                bmode.pop(key, None)
            done += 1
        if bleed == self.page_bleed and bmode == self.page_bleed_mode and edge == self.page_edge:
            return 0, skipped
        self._push()
        self.page_bleed, self.page_bleed_mode, self.page_edge = bleed, bmode, edge
        self._apply_rules(progress)
        return done, skipped

    def set_cut_edits(self, sel=None, bleed=None, skip=None, progress=None, mode=None, shapes=None):
        """Zuweisungen, Überfüllung, ausgenommene Farbregel-Konturen und Form-Konturen gemeinsam ändern (ein
        Rückgängig-Schritt). True bei Änderung."""
        sel = self.sel_rules if sel is None else {k: frozenset(v) for k, v in sel.items() if v}
        bleed = self.page_bleed if bleed is None else {k: float(v) for k, v in bleed.items() if v and float(v) > 0}
        skip = self.rule_skip if skip is None else {k: frozenset(v) for k, v in skip.items() if v}
        mode = self.page_bleed_mode if mode is None else {k: v for k, v in mode.items() if v == "mirror"}
        shapes = dict(self.sel_shape if shapes is None else shapes)
        shapes = {k: v for k, v in shapes.items() if k in sel and v}
        sel = {k: v for k, v in sel.items() if not (len(k) > 8 and k[8] is not None and k not in shapes)}
        links = self._sync_links(sel, shapes) if self.cut_links else self.cut_links
        if (sel == self.sel_rules and bleed == self.page_bleed and skip == self.rule_skip
                and mode == self.page_bleed_mode and shapes == self.sel_shape and links == self.cut_links):
            return False
        self._push()
        self.cut_links = links
        self.sel_rules, self.page_bleed, self.rule_skip = dict(sel), dict(bleed), dict(skip)
        self.page_bleed_mode = dict(mode)
        self.sel_shape = shapes
        self._apply_rules(progress)
        return True

    # ---- 269: gekoppelte Flex-cut-Konturen ---------------------------------------------------------------------
    @staticmethod
    def _parent_id(k, objs):
        """Kennung der Kiss-cut-Kontur, an die eine Flex-cut-Kontur gekoppelt ist: Formnummer bzw. Objekte."""
        if len(k) > 8 and k[8] is not None:
            return ("tok", k[8])
        return ("obj", k[0], k[1], k[3], frozenset(objs))

    @staticmethod
    def _find_parent(pid, sel):
        if pid[0] == "tok":
            return next((k for k in sel if len(k) > 8 and k[8] == pid[1] and k[2] == recolor.CUT), None)
        _t, si, pi, name, objs = pid
        cands = [k for k, v in sel.items() if k[0] == si and k[1] == pi and k[2] == recolor.CUT and k[3] == name
                 and not (len(k) > 8 and k[8] is not None)]
        for k in cands:
            if sel[k] == objs:
                return k
        for k in cands:                        # Objekte dazu bzw. weg: größte Überschneidung
            if sel[k] & objs:
                return k
        return None

    def flex_base_shape(self, k, objs):
        """Form (ohne Abstand) einer Kiss-cut-Kontur als Beschreibung – Grundlage der gekoppelten Flex-cut-Kontur."""
        from . import cutshape, objsel
        if k in self.sel_shape:
            return self.sel_shape[k]
        g = objsel.shape(self.sources[k[0]].path, k[1], objs)
        if g is None or g.is_empty:
            return None
        if not (len(k) > 6 and k[6]):
            g = recolor._outer_only(g)
        return cutshape.to_desc(g)

    def add_flex_companions(self, keys, delta, rnd, name, lab, progress=None):
        """269: zu den Kiss-cut-Konturen `keys` je eine gekoppelte Flex-cut-Kontur (Spotfarbe name) mit dem Abstand
        delta (mm, zusätzlich zum Abstand der Kiss-cut-Kontur) anlegen – sie wandert mit (Form, Abstand) und lässt sich
        einzeln entfernen. Ein Rückgängig-Schritt. Rückgabe: Anzahl."""
        from . import cutshape
        sel, shapes = dict(self.sel_rules), dict(self.sel_shape)
        links = dict(self.cut_links)
        n = 0
        for k in keys:
            if k not in sel or k[2] != recolor.CUT or cutshape.is_line(shapes.get(k)):
                continue
            objs = sel[k]
            d = shapes.get(k) or self.flex_base_shape(k, objs)
            if d is None:
                continue
            tok = next(_uid)
            off = round(float(k[5] or 0.0) + float(delta), 1)
            fk = (k[0], k[1], recolor.CUT, name, tuple(lab), off, bool(k[6]) if len(k) > 6 else False,
                  bool(rnd) if abs(off) >= 0.05 else True, tok)
            sel[fk] = objs
            shapes[fk] = d
            links[tok] = {"parent": self._parent_id(k, objs), "delta": float(delta), "rnd": bool(rnd)}
            n += 1
        if not n:
            return 0
        self._push()
        self.sel_rules, self.sel_shape, self.cut_links = sel, shapes, links
        self._apply_rules(progress)
        return n

    def _sync_links(self, sel, shapes):
        """Gekoppelte Flex-cut-Konturen an ihre Kiss-cut-Kontur anpassen (in sel/shapes, Rückgabe: neue Kopplungen).
        Flex-cut-Kontur entfernt → Kopplung weg; Kiss-cut-Kontur entfernt → Flex-cut-Kontur mit; Kiss-cut-Kontur
        verändert (Form, Abstand, Objekte) → Flex-cut-Kontur folgt; nur die Flex-cut-Kontur im Abstand geändert →
        neuer Abstand gilt (delta)."""
        links = {}
        for tok, ln in self.cut_links.items():
            fk = next((k for k in sel if len(k) > 8 and k[8] == tok), None)
            if fk is None:
                continue                          # Flex-cut-Kontur einzeln entfernt
            pk = self._find_parent(ln["parent"], sel)
            if pk is None:
                old_pk = self._find_parent(ln["parent"], self.sel_rules)
                if old_pk is not None and old_pk not in sel:      # Kiss-cut-Kontur entfernt: Flex-cut mit
                    sel.pop(fk, None)
                    shapes.pop(fk, None)
                continue
            ln = dict(ln)
            old_fk = next((k for k in self.sel_rules if len(k) > 8 and k[8] == tok), None)
            old_pk = self._find_parent(ln["parent"], self.sel_rules)
            p_changed = old_pk != pk or self.sel_rules.get(old_pk) != sel.get(pk) or \
                self.sel_shape.get(old_pk) != shapes.get(pk)
            if not p_changed and old_fk is not None and fk != old_fk:
                ln["delta"] = round(float(fk[5] or 0.0) - float(pk[5] or 0.0), 1)     # Abstand der Flex-cut geändert
                ln["rnd"] = bool(fk[7]) if len(fk) > 7 else ln["rnd"]
            if p_changed:
                objs = sel[pk]
                d = shapes.get(pk)
                if d is None:
                    d = shapes.get(fk)
                    if pk[:3] != (old_pk or pk)[:3] or self.sel_rules.get(old_pk) != objs:
                        try:
                            d = self.flex_base_shape(pk, objs) or d
                        except Exception:
                            pass
                off = round(float(pk[5] or 0.0) + ln["delta"], 1)
                nk = tuple(fk[:5]) + (off, bool(pk[6]) if len(pk) > 6 else False,
                                      bool(ln["rnd"]) if abs(off) >= 0.05 else True, tok) + tuple(fk[9:])
                v = sel.pop(fk)
                shapes.pop(fk, None)
                sel[nk] = objs if objs else v
                if d is not None:
                    shapes[nk] = d
                ln["parent"] = self._parent_id(pk, objs)
            links[tok] = ln
        return links

    def move(self, uids, target):
        """Seiten (in ihrer aktuellen Reihenfolge) vor Position `target` verschieben."""
        uids = set(uids)
        moving = [r for r in self.pages if r.uid in uids]
        if not moving:
            return False
        before = sum(1 for r in self.pages[:target] if r.uid in uids)
        rest = [r for r in self.pages if r.uid not in uids]
        t = max(0, min(len(rest), target - before))
        new = rest[:t] + moving + rest[t:]
        if new == self.pages:
            return False
        self._push()
        self.pages = new
        return True

    def insert_file(self, path, target):
        """Alle Seiten einer PDF an Position `target` einfügen. Gibt Anzahl zurück."""
        src = read_source(path)
        self.sources.append(src)
        si = len(self.sources) - 1
        new = [PageRef(next(_uid), si, i) for i in range(src.n_pages)]
        self._push()
        if self.rules or self.sel_rules or self.box == pboxes.ALL:     # ersetzte Farben gelten im ganzen Dokument
            self._apply_rules()
        t = max(0, min(len(self.pages), target))
        self.pages = self.pages[:t] + new + self.pages[t:]
        return len(new)

    # ------------------------------------------------------------------
    def write(self, out_path, refs=None, holes_out=False):
        """Seiten (alle oder `refs`) als PDF speichern. Überschreiben einer offenen
        Quelldatei ist erlaubt (es wird erst in eine temporäre Datei geschrieben). holes_out (312): Bohrmarken
        mitdrucken (nur Übergabe an PrintFactory Layout); sonst nur als Einstellung vermerkt (/PVHoles)."""
        refs = list(self.pages if refs is None else refs)
        out_path = os.path.abspath(out_path)
        if any(self._has_file_cuts(si) for si in {r.src for r in refs}):
            self._apply_rules()                # Schneidelinien der Datei in die Ebene (Punkt 103), auch ohne Änderungen
        main_idx = refs[0].src if refs else 0
        main = pikepdf.open(self.sources[main_idx].view_path)
        opened = [main]
        try:
            originals = list(main.pages)
            pos = {(main_idx, i): p for i, p in enumerate(originals)}
            # Seiten anderer Quellen anhängen (mit Formularfeldern)
            for si, src in enumerate(self.sources):
                if si == main_idx:
                    continue
                need = sorted({r.index for r in refs if r.src == si})
                if not need:
                    continue
                other = pikepdf.open(src.view_path)
                opened.append(other)
                n0 = len(main.pages)
                try:
                    main.add_pages_from(other, need)
                except AttributeError:       # ältere pikepdf-Version
                    main.pages.extend([other.pages[i] for i in need])
                for k, i in enumerate(need):
                    pos[(si, i)] = main.pages[n0 + k]
            # jede Seite kommt im Modell höchstens einmal vor
            final = [(pos[(r.src, r.index)], r.rot) for r in refs]
            while len(main.pages):
                del main.pages[-1]
            for pg, rot in final:
                main.pages.append(pg)
            for (pg, rot), new in zip(final, main.pages):
                if rot:
                    cur = int(new.obj.get("/Rotate", 0) or 0)
                    new.obj["/Rotate"] = (cur + rot) % 360
            grown = {}
            if EXPAND_MEDIA:                     # Überfüllung über den Seitenrand: Seite darum erweitern (Punkt 129)
                for r, new in zip(refs, main.pages):
                    vp = os.path.abspath(self.sources[r.src].view_path)
                    bx = recolor.BLEED_BOUNDS.get(vp, {}).get(r.index)
                    if bx:
                        try:
                            mm = grow_boxes(new.obj, bx) or recolor.GROWN.get(vp, {}).get(r.index, 0.0)
                            if mm > 0:              # schon in der Anzeige-Kopie erweitert (1.9.12): nur vermerken
                                grown[r.uid] = mm
                        except Exception:
                            pass
            self.last_grown = grown
            for r, new in zip(refs, main.pages):     # 288: PrimeView-Konturen und Überfüllung zum Wiederherstellen
                try:
                    if "/PVState" in new.obj:
                        del new.obj["/PVState"]
                    st = self.pv_page_state(r.src, r.index)
                    if st:
                        st["nsel"] = {u: _count_tag(new, recolor.SEL_TAGS[u]) for u in st["funcs"]}
                        if not st["keys"] and not st.get("bleed"):
                            st = None
                    if st:
                        new.obj["/PVState"] = main.make_stream(json.dumps(st, separators=(",", ":")).encode("utf-8"))
                except Exception:
                    pass
            _prune_fields(main, {p.objgen for p in main.pages})
            try:
                from . import layers
                layers.finalize(main)          # Ebenen Druck/Weiß/Lack/Überfüllung: je Ebene ein OCG, eingeschaltet
            except Exception:
                pass
            recolor.rename_finish_spots(main)   # 278: RDG_GLOSS/RDG_WHITE → Varnish/White
            try:                                # 311: PVt-Markierungen, Textzustand ohne Text, aufgeblähte Inhalte
                from . import slim
                slim.tidy(main)
            except Exception:
                pass
            from . import holes as _holes       # 312: Bohrmarken – Einstellung vermerken bzw. mitdrucken
            self.last_holes = 0
            for r, new in zip(refs, main.pages):
                spec = self.page_holes.get(r.uid)
                try:
                    if holes_out:
                        _holes.store(new.obj, None)
                        self.last_holes += _holes.apply(main, new, spec)
                    else:
                        _holes.store(new.obj, spec)
                except Exception:
                    pass
            for obj in main.objects:            # Vermerk „Original vor dem Hochrechnen“ (1.9.8) nicht weitergeben
                try:
                    if isinstance(obj, pikepdf.Stream) and "/PVOrigin" in obj:
                        del obj["/PVOrigin"]
                except Exception:
                    pass
            fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=os.path.dirname(out_path) or None)
            os.close(fd)
            try:
                main.save(tmp)
            except Exception:
                os.remove(tmp)
                raise
        finally:
            for p in opened:
                p.close()
        return tmp     # Aufrufer verschiebt die Datei an ihr Ziel (nach Schließen der Ansicht)


def _holes_freeze(v):
    from . import holes
    return holes.freeze(v)


def _is_spec(x):
    return isinstance(x, tuple) and len(x) >= 5 and x[0] == "M"


# ---------------------------------------------------------------------------
# 288: Schneidekonturen der Objektauswahl samt Überfüllung beim Speichern vermerken und beim Öffnen wiederherstellen
# ---------------------------------------------------------------------------
PV_STATE_VERSION = 3                  # 2 (1.16.8): Weiß/Lack; 3 (1.16.9): Gruppen, Kombinationen, Eigenschaften
BBOX_TOL = 0.05                       # pt – Objekt gilt als dasselbe, wenn sein Hüllrechteck so genau übereinstimmt


def _enc(x):
    if isinstance(x, (tuple, list)):
        return [_enc(v) for v in x]
    if isinstance(x, (frozenset, set)):
        return [_enc(v) for v in sorted(x, key=repr)]
    if isinstance(x, float):
        return round(x, 4)
    return x


def _dec(x):
    if isinstance(x, list):
        return tuple(_dec(v) for v in x)
    return x


def _bbox_of(o):
    try:
        b = o.geom.bounds
        return [round(float(v), 3) for v in b]
    except Exception:
        return None


def _state_page(self, si, pi):
    """Zustand einer Seite für /PVState oder None: Schneidekonturen, Weiß und Lack der Objektauswahl (288/289),
    Überfüllung, Gruppen, aufgehobene Kombinationen und Objekt-Eigenschaften (291). Objekte werden mit Art und
    Hüllrechteck vermerkt („objs“), damit sie beim Öffnen wiedergefunden werden."""
    from . import objsel, cutshape
    pb, pm, pe = (self.page_bleed.get((si, pi)), self.page_bleed_mode.get((si, pi)), self.page_edge.get((si, pi)))
    if not pb and not self.sel_split.get((si, pi)) and not any(       # 312: ohne Zustand keine Objekte einlesen
            k[0] == si and k[1] == pi and v for k, v in self.sel_rules.items()) and not any(
            k[0] == si and k[1] == pi and m for k, m in self.obj_meta.items()):
        return None                       # (sonst las jedes Speichern jede Seite ein – große Pläne: Minuten)
    vp = os.path.abspath(self.sources[si].view_path)
    mixed = recolor.SEL_MIXED.get(vp, ())
    po = objsel.page_objects(self.sources[si].path, pi)
    objs = {}

    def rec(i):
        if not isinstance(i, int) or not (0 <= i < len(po.objs)):
            return False
        if i not in objs:
            bb = _bbox_of(po.objs[i])
            if bb is None:
                return False
            objs[i] = [po.objs[i].kind, bb]
        return True

    def el(x):                            # Auswahl-Element → JSON (Objektnummer oder [Objekt, Teil …])
        if isinstance(x, int):
            return x if rec(x) else None
        if isinstance(x, tuple) and x and isinstance(x[0], int) and rec(x[0]):
            return _enc(x)
        return None
    ents, funcs = [], []
    for u in (recolor.CUT, recolor.WHITE, recolor.GLOSS):
        keys = [k for k, v in self.sel_rules.items() if k[0] == si and k[1] == pi and k[2] == u and v]
        if not keys or (pi, u) in mixed:
            continue                      # mit einer Farbregel verschmolzen – bleibt fest
        part, ok = [], True
        for k in keys:
            v = self.sel_rules[k]
            if v == cutshape.SHAPE_ONLY:
                mem = "shape"
            else:
                mem = [el(i) for i in sorted(v, key=repr)]
                if any(m is None for m in mem):
                    ok = False
                    break
            part.append({"key": _enc(k[2:]), "members": mem, "shape": _enc(self.sel_shape.get(k))})
        if ok:
            ents += part
            funcs.append(u)
    cut_ok = recolor.CUT in funcs or not any(
        k[0] == si and k[1] == pi and k[2] == recolor.CUT and v for k, v in self.sel_rules.items())
    # 291: Gruppen, aufgehobene Kombinationen, Objekt-Eigenschaften
    sp = self.sel_split.get((si, pi))
    split = None
    if sp:
        w, o, c = sp[0], sp[1], sp[2] if len(sp) > 2 else ()
        og, cg = (sp[3] if len(sp) > 3 else ()), (sp[4] if len(sp) > 4 else ())
        split = {"words": _enc(sorted(w, key=repr)),
                 "objs": [x for x in (el(i) for i in sorted(o, key=repr)) if x is not None],
                 "combos": [[el(i), _enc(ks)] for i, ks in sorted(c, key=repr) if el(i) is not None],
                 "og": [[g, pg, [x for x in (el(i) for i in sorted(items, key=repr)) if x is not None]]
                        for g, pg, items in og],
                 "cg": _enc(list(cg))}
    meta = {}
    for (s_, p_, i), m in self.obj_meta.items():
        if s_ == si and p_ == pi and m and rec(i):
            meta[str(i)] = m
    if not ents and not (pb and cut_ok) and not split and not meta:
        return None
    return {"v": PV_STATE_VERSION, "app": "PrimeView", "keys": ents, "funcs": funcs,
            "bleed": pb if cut_ok else None, "mode": pm if cut_ok else None, "edge": bool(pe) and cut_ok,
            "strip_bleed": bool(cut_ok), "objs": {str(i): v for i, v in objs.items()}, "split": split,
            "meta": meta}


Document.pv_page_state = _state_page


def _map_members(objs, mem):
    """Gespeicherte Mitglieder [(Nummer, Art, Hüllrechteck)] den Objekten der geöffneten Seite zuordnen."""
    out = []
    for i, kind, bb in mem:
        def ok(o):
            b = _bbox_of(o)
            return o.kind == kind and b is not None and all(abs(a - c) <= BBOX_TOL for a, c in zip(b, bb))
        if 0 <= i < len(objs) and ok(objs[i]):
            out.append(i)
            continue
        hit = [o.idx for o in objs if ok(o)]
        if len(hit) != 1:
            return None
        out.append(hit[0])
    return out


def _strip_tags(pdf, page, tags):
    """Marked-Content-Blöcke mit diesen Kennungen (BMC) aus dem Inhalt der Seite entfernen. Rückgabe: Anzahl."""
    instrs = list(pikepdf.parse_content_stream(page))
    stack, match = [], {}
    for k, ins in enumerate(instrs):
        op = str(ins.operator) if isinstance(ins, pikepdf.ContentStreamInstruction) else ""
        if op in ("BMC", "BDC"):
            stack.append(k)
        elif op == "EMC" and stack:
            match[stack.pop()] = k
    drop = set()
    n = 0
    for a, b in match.items():
        ins = instrs[a]
        if str(ins.operator) == "BMC" and ins.operands and str(ins.operands[0]) in tags:
            drop.update(range(a, b + 1))
            n += 1
    if not n:
        return 0
    keep = [ins for k, ins in enumerate(instrs) if k not in drop]
    page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(keep))
    return n


def _count_tag(page, tag):
    """Anzahl der Blöcke `tag BMC` im Inhalt der Seite."""
    try:
        return sum(1 for ins in pikepdf.parse_content_stream(page)
                   if str(ins.operator) == "BMC" and ins.operands and str(ins.operands[0]) == tag)
    except Exception:
        return -1


def has_pv_state(path):
    """295: schnelle Prüfung, ob eine Seite den PrimeView-Vermerk /PVState trägt (ohne Inhalte zu lesen)."""
    try:
        with pikepdf.open(path) as pdf:
            return any("/PVState" in pg.obj for pg in pdf.pages)
    except Exception:
        return False


def pv_prepare(path):
    """288: Beim Öffnen – Seiten mit /PVState (von PrimeView gespeichert) prüfen; wo alle Objekte wiedergefunden werden,
    eine Kopie ohne die festgeschriebenen Konturen (`/PVsel`) und Überfüllung (`/PVbleed`) anlegen.
    Rückgabe (Pfad der Kopie, {Seite: (Zustand, {gespeicherte Nummer: Nummer})}) oder None."""
    from . import objsel, layers as _layers
    try:
        with pikepdf.open(path) as pdf:
            raw = {}
            for i, pg in enumerate(pdf.pages):
                st = pg.obj.get("/PVState")
                if isinstance(st, pikepdf.Stream):
                    try:
                        d = json.loads(st.read_bytes().decode("utf-8"))
                        if d.get("v") in (1, PV_STATE_VERSION):
                            raw[i] = d
                    except Exception:
                        pass
    except Exception:
        return None
    if not raw:
        return None
    try:                                  # Inhalt unverändert seit PrimeView? (sonst z. B. aufbereitete Übergabe)
        with pikepdf.open(path) as pdf:
            for i in list(raw):
                d = raw[i]
                ns = d.get("nsel")
                if not isinstance(ns, dict):  # Version 1 (1.16.7): nur Schneidekonturen
                    ns = {recolor.CUT: ns}
                    d["funcs"] = [recolor.CUT] if d.get("keys") else []
                    d["strip_bleed"] = True
                d["nsel"] = ns
                if any(_count_tag(pdf.pages[i], recolor.SEL_TAGS[u]) != int(ns.get(u, -2)) for u in d["funcs"]):
                    raw.pop(i)
    except Exception:
        return None
    good = {}
    for i, d in raw.items():
        try:
            objs = objsel.page_objects(path, i).objs
        except Exception:
            continue
        mp = {}
        if d.get("v", 1) >= 3:            # 291: alle vermerkten Objekte einzeln wiederfinden
            for si_, (kind, bb) in (d.get("objs") or {}).items():
                m = _map_members(objs, [[int(si_), kind, bb]])
                if m is not None:
                    mp[int(si_)] = m[0]

            def base(x):
                return x if isinstance(x, int) else x[0]
            bad = set()
            for e in d.get("keys") or ():
                if e.get("members") != "shape" and any(base(x) not in mp for x in e.get("members") or ()):
                    bad.add(e["key"][0])
        else:
            bad = set()
            for e in d.get("keys") or ():
                if e.get("members") == "shape":
                    continue
                m = _map_members(objs, e.get("members") or [])
                if m is None:
                    bad.add(e["key"][0])
                    continue
                for (i0, _k, _b), i1 in zip(e["members"], m):
                    mp[i0] = i1
        if bad:                           # diese Funktionen bleiben fest (nicht entfernen, nicht wiederherstellen)
            d["funcs"] = [u for u in d.get("funcs") or () if u not in bad]
            d["keys"] = [e for e in d.get("keys") or () if e["key"][0] not in bad]
            if recolor.CUT in bad:
                d["strip_bleed"] = False
                d["bleed"] = d["mode"] = None
                d["edge"] = False
        if d.get("keys") or d.get("bleed") or d.get("split") or d.get("meta"):
            good[i] = (d, mp)
    if not good:
        return None
    fd, tmp = tempfile.mkstemp(suffix=".pdf", prefix="pvstate_", dir=recolor.temp_dir())
    os.close(fd)
    with pikepdf.open(path) as pdf:
        for i in list(good):
            pg = pdf.pages[i]
            d = good[i][0]
            tags = {recolor.SEL_TAGS[u] for u in d.get("funcs") or ()}
            if d.get("strip_bleed"):
                tags.add(_layers.BLEED_TAG)
            try:
                if tags:
                    _strip_tags(pdf, pg, tags)
            except Exception:
                good.pop(i, None)
                continue
        for i, pg in enumerate(pdf.pages):
            if i in good and "/PVState" in pg.obj:
                del pg.obj["/PVState"]
        pdf.save(tmp)
    return tmp, good


def _restore_pv(self, states, si=0):
    """288/289/291: Zustand aus pv_prepare in das (aus der Kopie geöffnete) Dokument übernehmen – ohne Rückgängig-
    Schritt, die Datei gilt danach als unverändert. Rückgabe: Anzahl wiederhergestellter Zuweisungen."""
    from . import cutshape
    uidmap, gidmap = {}, {}
    sel, shapes = dict(self.sel_rules), dict(self.sel_shape)
    n = 0
    for pi, (d, mp) in states.items():
        v3 = d.get("v", 1) >= 3

        def mel(x):                       # gespeichertes Element → Element der geöffneten Seite (oder None)
            if isinstance(x, list):
                x = _dec(x)
            if isinstance(x, int):
                return mp.get(x, None if v3 else x)
            if isinstance(x, tuple) and x and isinstance(x[0], int):
                b = mp.get(x[0], None if v3 else x[0])
                return None if b is None else (b,) + tuple(x[1:])
            return None
        for e in d.get("keys") or ():
            k = list(_dec(e["key"]))
            full = [si, pi] + k
            if len(full) > 8 and full[8] is not None:
                full[8] = uidmap.setdefault(full[8], next(_uid))
            if len(full) > 11 and full[11] is not None:
                full[11] = gidmap.setdefault(full[11], next(_uid))
            key = tuple(full)
            if e.get("members") == "shape":
                v = cutshape.SHAPE_ONLY
            elif v3:
                v = frozenset(x for x in (mel(m) for m in e["members"]) if x is not None)
            else:
                v = frozenset(mp.get(m[0], m[0]) for m in e["members"])
            if not v:
                continue
            sel[key] = v
            if e.get("shape") is not None:
                shapes[key] = _dec(e["shape"])
            n += 1
        if d.get("bleed"):
            self.page_bleed[(si, pi)] = d["bleed"]
        if d.get("mode"):
            self.page_bleed_mode[(si, pi)] = d["mode"]
        if d.get("edge"):
            self.page_edge[(si, pi)] = True
        sp = d.get("split")
        if sp:                            # 291: Gruppen, aufgehobene Kombinationen
            try:
                from . import objsel
                words_now = {getattr(o, "word", None) for o in objsel.page_objects(self.sources[si].path, pi).objs}
            except Exception:
                words_now = set()
            w = frozenset(x for x in (_dec(x) for x in sp.get("words") or ()) if x in words_now)
            o = frozenset(x for x in (mel(x) for x in sp.get("objs") or ()) if x is not None)
            c = frozenset((mel(i), _dec(ks)) for i, ks in sp.get("combos") or () if mel(i) is not None)
            og = []
            for g, pg, items in sp.get("og") or ():
                its = frozenset(x for x in (mel(x) for x in items) if x is not None)
                if its or any(pg2 == g for _g2, pg2, _i2 in sp.get("og") or ()):
                    og.append((g, pg, its))
            cg = tuple((g[0], g[1], frozenset(_dec(x) for x in g[2])) for g in (_dec(sp.get("cg") or []) or ()))
            self._store_split((si, pi), w, o, c, tuple(og), cg)
        for i, m in (d.get("meta") or {}).items():
            j = mp.get(int(i))
            if j is not None and isinstance(m, dict):
                self.obj_meta[(si, pi, j)] = dict(m)
    self.sel_rules, self.sel_shape = sel, shapes
    self._apply_rules()
    self.saved_state = self._state()
    return n


Document.restore_pv = _restore_pv


def _finish_fk(ss, sr):
    """284: Auflösung der Weiß/Lack-Graustufen gehört zur Fassung, wenn eine Zuordnung eine Methode hat."""
    from . import finishgen
    if any(len(k) > 5 and finishgen.is_spec(k[5]) for k in (ss or {})) or recolor.rule_specs(sr or {}):
        return frozenset({("FDPI", finishgen.DPI[0])})
    return frozenset()


class _UndoList(list):
    """Rückgängig-Stapel mit Obergrenze (279): fallen die ältesten Schritte weg, zählt len() sie weiter mit, damit
    Vorgänge, die sich len() vorher gemerkt haben (squash_undo, „seitdem geändert?“), stimmig bleiben."""

    def __init__(self, *a):
        super().__init__(*a)
        self.dropped = 0

    def __len__(self):
        return super().__len__() + self.dropped

    def __bool__(self):
        return super().__len__() > 0

    def real_len(self):
        return super().__len__()

    def drop_oldest(self):
        super().pop(0)
        self.dropped += 1

    def real_del(self, i):
        super().__delitem__(i)

    def pop(self, *a):
        if not a and not super().__len__():
            raise IndexError("pop from empty list")
        return super().pop(*a)


def _forget_paths(paths):
    """Zwischenspeicher je Datei für nicht mehr benutzte Fassungen leeren (279)."""
    paths = {os.path.abspath(p) for p in paths if p}
    try:
        from . import render
        with render._finish_lock:
            for k in [k for k in render._finish_cache
                      if os.path.abspath(str(k[0] if isinstance(k, tuple) else k)) in paths]:
                render._finish_cache.pop(k, None)
    except Exception:
        pass
    for d in (getattr(recolor, "BLEED_BOUNDS", None), getattr(recolor, "GROWN", None)):
        if isinstance(d, dict):
            for k in [k for k in d if k in paths]:
                d.pop(k, None)


EXPAND_MEDIA = True     # Überfüllung über den Seitenrand: Seite beim Schreiben erweitern (Punkt 129, Einstellung)


_box = recolor._box
grow_boxes = recolor.grow_boxes       # seit 1.9.12 in recolor (wird schon für die Anzeige-Kopie gebraucht, Punkt 134)


def finish_write(tmp, out_path):
    try:
        os.replace(tmp, out_path)
    except OSError:
        shutil.move(tmp, out_path)


def _prune_fields(pdf, page_ids):
    """Formularfelder entfernen, deren Widgets nur auf gelöschten Seiten lagen."""
    try:
        af = pdf.Root.get("/AcroForm")
        if af is None or "/Fields" not in af:
            return
        keep = []
        for f in af.Fields:
            if _field_on_pages(f, page_ids):
                keep.append(f)
        if len(keep) != len(af.Fields):
            af.Fields = pikepdf.Array(keep)
    except Exception:
        pass


def _field_on_pages(f, page_ids, depth=0):
    if depth > 20:
        return True
    p = f.get("/P")
    kids = f.get("/Kids")
    if kids is not None:
        return any(_field_on_pages(k, page_ids, depth + 1) for k in kids)
    if p is None:
        return True          # unbekannt -> behalten
    try:
        return p.objgen in page_ids
    except Exception:
        return True


def _bleed_mode():
    """Verfahren der Überfüllung (235) – Teil des Schlüssels der Anzeige-Dateien."""
    from . import bleed
    return bleed.RASTER_MODE



# ---------------------------------------------------------------------------------------------------------------------
# Viewer-Modus für sehr große Dateien (Punkt 255, seit 1.15.18)
VIEWER_SEC = 15.0               # voraussichtliche Aufbereitung länger als das → Viewer-Modus
BYTES_PER_OBJ = 35.0            # Inhalt (entpackt) je Malobjekt, gemessen an CAD-artigen Linien
SEC_PER_OBJ_PAGE = 60e-6        # Aufbereitung einer Seite (objsel.page_objects) je Objekt (Arbeitsplatzrechner)
SEC_PER_OBJ_SCAN = 4e-6         # Farbscan über alle Seiten je Objekt
FLATE_RATIO = 3.0               # angenommene Kompression von Inhaltsströmen
ESTIMATE_BUDGET = 3.0           # Sekunden für die Schätzung selbst; danach hochrechnen


def estimate_prep(path):
    """Schätzt, wie lange die Aufbereitung zur Bearbeitung dauert, ohne Inhalte zu entpacken: Länge der Inhaltsströme
    je Seite (samt Form-XObjects, jedes nur einmal) aus den Stream-Wörterbüchern. Rückgabe dict: seconds, page_objs
    (größte Seite), total_objs, pages, page (Index der größten Seite)."""
    import time
    import pikepdf
    out = {"seconds": 0.0, "page_objs": 0, "total_objs": 0, "pages": 0, "page": 0}
    try:
        pdf = pikepdf.open(path)
    except Exception:
        return out
    try:
        t0 = time.time()
        seen = set()

        def slen(st):
            try:
                og = st.objgen
                if og != (0, 0):
                    if og in seen:
                        return 0
                    seen.add(og)
                n = int(st.get("/Length", 0) or 0)
                flt = st.get("/Filter")
                return n * (FLATE_RATIO if flt is not None else 1.0)
            except Exception:
                return 0

        def forms(res, depth=0):
            tot = 0
            if not isinstance(res, pikepdf.Dictionary) or depth > 8:
                return 0
            xo = res.get("/XObject")
            if isinstance(xo, pikepdf.Dictionary):
                for _k, x in xo.items():
                    try:
                        if isinstance(x, pikepdf.Stream) and x.get("/Subtype") == "/Form":
                            if x.objgen in seen:
                                continue
                            tot += slen(x) + forms(x.get("/Resources"), depth + 1)
                    except Exception:
                        continue
            return tot
        npg = len(pdf.pages)
        out["pages"] = npg
        done, total, best, bi = 0, 0.0, 0.0, 0
        for i, pg in enumerate(pdf.pages):
            b = 0.0
            c = pg.obj.get("/Contents")
            if isinstance(c, pikepdf.Array):
                b += sum(slen(s) for s in c if isinstance(s, pikepdf.Stream))
            elif isinstance(c, pikepdf.Stream):
                b += slen(c)
            b += forms(pg.obj.get("/Resources"))
            total += b
            if b > best:
                best, bi = b, i
            done += 1
            if time.time() - t0 > ESTIMATE_BUDGET:
                break
        if done and done < npg:
            total *= npg / done                     # hochrechnen
        po = int(best / BYTES_PER_OBJ)
        to = int(total / BYTES_PER_OBJ)
        out.update(page_objs=po, total_objs=to, page=bi,
                   seconds=max(po * SEC_PER_OBJ_PAGE, to * SEC_PER_OBJ_SCAN))
    finally:
        pdf.close()
    return out


def extract_page(path, index, out_path):
    """Eine Seite als eigene PDF (für „Seite bearbeiten“ im Viewer-Modus); Output Intents bleiben."""
    import pikepdf
    with pikepdf.open(path) as src:
        dst = pikepdf.new()
        dst.pages.append(src.pages[index])
        try:
            oi = src.Root.get("/OutputIntents")
            if oi is not None:
                from .fitpage import copy_any
                dst.Root.OutputIntents = copy_any(dst, src, oi)
        except Exception:
            pass
        dst.save(out_path)
    return out_path



def _part_box(pl):
    """Punkt 264: Fläche des Teils auf der neuen Seite (ab 0/0, mit Überfüllung) oder None."""
    try:
        from shapely.geometry import box
        x0, y0, x1, y1 = (float(v) for v in pl["final"])
        ref = pl.get("outer")
        if ref:
            ox0, oy0, ox1, oy1 = (float(v) for v in ref)
            return box(ox0 - x0, oy0 - y0, ox1 - x0, oy1 - y0)
        return box(0.0, 0.0, x1 - x0, y1 - y0)
    except Exception:
        return None
