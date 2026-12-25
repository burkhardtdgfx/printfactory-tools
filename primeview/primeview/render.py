"""Seiten rendern mit PyMuPDF – im Hintergrund-Thread, mit Farbmanagement.

DeviceCMYK wird über das CMYK-Profil (ISO Coated v2) interpretiert: es wird der PDF im
Speicher als Output Intent mitgegeben (MuPDF nutzt den Output Intent für DeviceCMYK). Die
Datei selbst wird dabei nie verändert. Ergebnis ist sRGB; für den Bildschirm wird danach
noch ins Monitorprofil umgerechnet.
"""
import atexit
import hashlib
import os
import re
import threading

import pymupdf
from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QImage

from . import boxes as pboxes

try:
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
except Exception:
    pass
try:
    pymupdf.TOOLS.set_icc(True)
except Exception:
    pass

MAX_PIXELS = 36e6        # größtes Einzelbild (Seite oder Ausschnitt)

# ---------------------------------------------------------------------------
# Weiß und Lack (Spotfarben wie RDG_WHITE / RDG_GLOSS) wie in ProofView darstellen: nicht deckend
# in der Alternativfarbe, sondern als halbtransparente Schicht (Weiß mint, Lack rosa) über dem Motiv.
# MuPDF simuliert kein Überdrucken und malt auch Separation /None – deshalb werden für Dateien mit
# solchen Spotfarben temporäre Kopien gerendert: eine ohne Weiß/Lack (Motiv) und je Art eine, in der
# nur diese Art in der Schichtfarbe gemalt wird. Die Bilder werden danach gemischt.
# ---------------------------------------------------------------------------
FINISH_LAB = {"white": (83.0, -33.0, -4.0), "varnish": (77.0, 29.0, 6.0)}     # ≈ 122/222/214, 244/171/183
FINISH_ALPHA = 0.5
FINISH_COVER = 24.0          # Abweichung (0–255), ab der eine Schicht als voll deckend gilt
_finish_lock = threading.Lock()
_finish_cache = {}       # Pfad -> None | {"kinds": {Seite: [Arten]}, "files": {"base"/Art: Pfad}}
_finish_tmp = []


def _finish_cleanup():
    for f in _finish_tmp:
        try:
            os.remove(f)
        except OSError:
            pass


atexit.register(_finish_cleanup)


def _finish_names(path):
    """{Spotfarbenname: Art} der Weiß-/Lackfarben einer PDF (schnelle Vorprüfung über die Farbräume)."""
    import pikepdf
    from .outline import finish_kind
    out = {}
    with pikepdf.open(path) as pdf:
        for obj in pdf.objects:
            try:
                if not isinstance(obj, pikepdf.Array) or len(obj) < 4:
                    continue
                fam = str(obj[0])
                if fam == "/Separation":
                    names = [str(obj[1])[1:]]
                elif fam == "/DeviceN" and len(obj[1]) == 1:
                    names = [str(obj[1][0])[1:]]
                else:
                    continue
            except Exception:
                continue
            for n in names:
                k = finish_kind(n)
                if k:
                    out[n] = k
    return out


def finish_info(path):
    """Weiß/Lack einer Datei: None oder {"kinds": {Seite: [Arten]}, "files": {…}} (einmal je Datei)."""
    try:
        st = os.stat(path)
        ck = (path, st.st_mtime_ns, st.st_size)      # gleiche Datei neu geschrieben = neu prüfen
    except OSError:
        ck = (path, 0, 0)
    with _finish_lock:
        if ck in _finish_cache:
            return _finish_cache[ck]
        info = None
        try:
            info = _finish_build(path)
        except Exception:
            info = None
        _finish_cache[ck] = info
        return info


def _finish_build(path):
    names = _finish_names(path)
    if not names:
        return None
    from . import recolor
    scan = recolor.scan_source(path)
    kinds = {}
    for i, cols in scan.page_colors.items():
        ks = set()
        for key, cnt in cols.items():
            if recolor.is_spot_key(key) and key[0][1] in names and (cnt[0] or cnt[1]):
                ks.add(names[key[0][1]])
        if ks:
            kinds[i] = sorted(ks, reverse=True)            # Weiß zuerst, dann Lack
    if not kinds:
        return None
    try:
        st = os.stat(path)
        tag = hashlib.md5(f"{path}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")).hexdigest()[:12]
    except OSError:
        tag = hashlib.md5(path.encode("utf-8")).hexdigest()[:12]
    files = {}
    variants = ["base"] + sorted({k for ks in kinds.values() for k in ks})
    for v in variants:
        rules = {}
        for n, k in names.items():
            key = recolor.spot_key(n)
            rules[(key, "a")] = (n, FINISH_LAB[k]) if k == v else (recolor.HIDE, None)
        out = os.path.join(recolor.temp_dir(), f"schicht_{tag}_{v}.pdf")
        recolor.rewrite_source(path, out, rules, scan, cut_layer=False)
        files[v] = out
        _finish_tmp.append(out)
    return {"kinds": kinds, "files": files}


# ---------------------------------------------------------------------------
# TrueType-Hinting nur für die Anzeige entfernen (seit 1.8.42, Punkt 96): MuPDF führt die Hinting-Programme eingebetteter
# TrueType-Schriften aus; bei manchen Schriften (z. B. Aptos Display) werden Buchstaben dadurch ~2 % höher gezeichnet als
# in der Schrift definiert. Druck-RIPs, Poppler und die Objektauswahl rechnen ohne Hinting. Die Tabellen fpgm/prep/cvt
# werden daher nur im geöffneten Anzeige-/Druckdokument (im Speicher) entfernt – die Datei bleibt unverändert.
HINT_TABLES = ("fpgm", "prep", "cvt ")
UNHINT_MAX = 4 * 1024 * 1024
_unhint_cache = {}
_unhint_lock = threading.Lock()


def _unhinted(data):
    """Schriftdaten ohne Hinting-Tabellen oder None (keine Hinting-Tabellen, kein TrueType, Fehler)."""
    import hashlib
    import io
    key = hashlib.md5(data).hexdigest()
    with _unhint_lock:
        if key in _unhint_cache:
            return _unhint_cache[key]
    out = None
    try:
        from fontTools.ttLib import TTFont
        tt = TTFont(io.BytesIO(data), lazy=True)
        if "glyf" in tt and any(t in tt for t in HINT_TABLES):
            tt = TTFont(io.BytesIO(data))
            for tb in HINT_TABLES:
                if tb in tt:
                    del tt[tb]
            bio = io.BytesIO()
            tt.save(bio)
            out = bio.getvalue()
    except Exception:
        out = None
    with _unhint_lock:
        if len(_unhint_cache) > 200:
            _unhint_cache.clear()
        _unhint_cache[key] = out
    return out


def unhint_fonts(doc):
    """Eingebettete TrueType-Schriften (FontFile2, FontFile3/OpenType mit glyf) eines PyMuPDF-Dokuments im Speicher
    ohne Hinting-Tabellen. Rückgabe: Anzahl geänderter Schriften."""
    n = 0
    for xref in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(xref, "Type") != ("name", "/FontDescriptor"):
                continue
            for key in ("FontFile2", "FontFile3"):
                typ, val = doc.xref_get_key(xref, key)
                if typ != "xref":
                    continue
                fx = int(val.split()[0])
                if key == "FontFile3" and doc.xref_get_key(fx, "Subtype") != ("name", "/OpenType"):
                    continue
                data = doc.xref_stream(fx)
                if not data or len(data) > UNHINT_MAX:
                    continue
                new = _unhinted(bytes(data))
                if new:
                    doc.update_stream(fx, new)
                    if key == "FontFile2":
                        doc.xref_set_key(fx, "Length1", str(len(new)))
                    n += 1
        except Exception:
            continue
    return n


class PdfOpener:
    """Öffnet PDFs für die Anzeige (je Thread eigene Instanzen) mit CMYK-Profil."""

    def __init__(self, icc_bytes=None, prefer_output_intent=False):
        self.icc = icc_bytes
        self.prefer_oi = prefer_output_intent
        self.docs = {}             # (Pfad, Spotfarben-Bibliothek) -> Dokument
        self.checked = set()       # (Pfad, spot, Seite) bereits auf fehlende Ressourcen geprüft
        self.boxes = {}            # (Pfad, Seite) -> ursprüngliche PageBoxes
        self.patchers = {}         # Pfad -> spots.PagePatcher
        self.patched = set()       # (Dokument-Schlüssel, Seite) Spotfarben schon ersetzt
        # Ebenen (layers.py), nur Anzeige: hidden = ausgeblendete Ebenen (druck/weiss/lack/schnitt), soft = Überfüllung
        # halbtransparent (50 %). Wird je Auftrag von render_pil gesetzt.
        self.hidden = frozenset()
        self.soft = False
        self.lpatched = set()      # (Dokument-Schlüssel, Seite) Ebenen-Anpassung im Speicher erledigt
        self.oc_state = {}         # Dokument-Schlüssel -> zuletzt gesetzte ausgeblendete OCG-xrefs

    def page(self, path, index, box=None, spot=False):
        """Seite öffnen; box (TRIM/MEDIA) setzt die CropBox im Speicher auf diese Box,
        spot=True zeigt Spotfarben mit den Bibliothekswerten (eigenes Dokument)."""
        doc = self.get(path, spot)
        dk = self._dkey(path, spot)
        if spot and (dk, index) not in self.patched:
            self.patched.add((dk, index))
            try:
                pt = self.patchers.get(path)
                if pt is None:
                    from .spots import PagePatcher
                    pt = self.patchers[path] = PagePatcher(path)
                pt.patch(doc, index)
            except Exception:
                pass
        if (dk, index) not in self.lpatched:
            self.lpatched.add((dk, index))
            try:
                _layer_patch(doc, index, self.soft, "schnitt" in self.hidden)
            except Exception:
                pass
        self._oc(doc, dk)
        page = doc[index]
        if box:
            key = (path, index)
            b = self.boxes.get(key)
            if b is None:
                b = self.boxes[key] = pboxes.read(doc, page)
            pboxes.apply(page, b, box)
        return doc, page

    def _dkey(self, path, spot):
        return (path, bool(spot), bool(self.soft), "schnitt" in self.hidden)

    MAX_DOCS = 10                  # 279: offene Dokumente je Renderer begrenzen (jede Bearbeitung = neue Dateien)

    def _evict(self):
        """Älteste offene Dokumente schließen, samt ihrer Zwischenstände (Spotfarben-Patcher, Boxen, Ebenen)."""
        while len(self.docs) > self.MAX_DOCS:
            k = next(iter(self.docs))
            d = self.docs.pop(k)
            try:
                d.close()
            except Exception:
                pass
            path = k[0]
            if not any(kk[0] == path for kk in self.docs):
                pt = self.patchers.pop(path, None)
                if pt is not None:
                    try:
                        pt.close()
                    except Exception:
                        pass
                self.boxes = {bk: bv for bk, bv in self.boxes.items() if bk[0] != path}
                self.checked = {c for c in self.checked if c[0] != path}
            self.patched = {x for x in self.patched if x[0] != k}
            self.lpatched = {x for x in self.lpatched if x[0] != k}
            self.oc_state.pop(k, None)

    def get(self, path, spot=False):
        k = self._dkey(path, spot)
        d = self.docs.get(k)
        if d is not None:                   # zuletzt benutzt ans Ende (LRU)
            self.docs.pop(k)
            self.docs[k] = d
        if d is None:
            d = pymupdf.open(path)
            self._inject(d)
            try:
                unhint_fonts(d)
            except Exception:
                pass
            self.docs[k] = d
            self._evict()
        return d

    def _oc(self, doc, dk):
        """Ebenen von PrimeView laut `hidden` ein-/ausblenden (Optional Content im Speicher, nur Anzeige)."""
        try:
            ours = _our_ocgs(doc)
        except Exception:
            ours = {}
        if not ours:
            return
        keymap = {"druck": "druck", "weiss": "weiss", "lack": "lack", "schnitt": "ueb"}
        off = frozenset(keymap[h] for h in self.hidden if h in keymap)
        if self.oc_state.get(dk) == off:
            return
        self.oc_state[dk] = off
        from .layers import NAMES
        byname = {NAMES[k]: k for k in ours}
        try:
            for c in doc.layer_ui_configs():
                k = byname.get(c.get("text"))
                if k is None:
                    continue
                want_on = k not in off
                if bool(c.get("on")) != want_on:
                    doc.set_layer_ui_config(c["number"], 0 if want_on else 2)
        except Exception:
            pass

    def _inject(self, d):
        if not self.icc or not d.is_pdf:
            return
        try:
            cat = d.pdf_catalog()
            has = d.xref_get_key(cat, "OutputIntents")[0] != "null"
            if has and self.prefer_oi:
                return
            x = d.get_new_xref()
            d.update_object(x, "<< /N 4 >>")
            d.update_stream(x, self.icc)
            d.xref_set_key(cat, "OutputIntents",
                           f"[<< /Type /OutputIntent /S /GTS_PDFX /OutputConditionIdentifier "
                           f"(PrimeView) /DestOutputProfile {x} 0 R >>]")
        except Exception:
            pass

    def close(self):
        for d in self.docs.values():
            try:
                d.close()
            except Exception:
                pass
        self.docs.clear()
        self.checked.clear()
        self.boxes.clear()
        for pt in self.patchers.values():
            pt.close()
        self.patchers.clear()
        self.patched.clear()
        self.lpatched.clear()
        self.oc_state.clear()


_MISSING_GS = re.compile(r"cannot find ExtGState resource '([^']+)'")
_GS_OP = re.compile(rb"/([^\s/<>\[\]()%{}]+)\s+gs\b")
_XOBJ_REF = re.compile(r"/([^\s/<>\[\]()]+)\s*(\d+)\s+0\s+R")


def _warnings_reset():
    try:
        pymupdf.TOOLS.mupdf_warnings(reset=True)
    except Exception:
        pass


def _missing_extgstates():
    try:
        w = pymupdf.TOOLS.mupdf_warnings(reset=True) or ""
    except Exception:
        return set()
    return set(_MISSING_GS.findall(w))


def repair_page(doc, page):
    """Fehlende ExtGState-Ressourcen (z. B. „G4294967295“ fehlerhafter Generatoren) als leeren
    Grafikzustand ergänzen – nur im Speicher für die Anzeige. MuPDF bricht sonst nach vielen
    solchen Fehlern das Rendern der Seite ab; Acrobat und Poppler überspringen sie.
    Gibt die Anzahl ergänzter Einträge zurück."""
    fixed = 0
    seen = set()

    def fix(xref, content, owner):
        nonlocal fixed
        for raw in set(_GS_OP.findall(content)):
            name = raw.decode("latin-1")
            if doc.xref_get_key(owner, f"Resources/ExtGState/{name}")[0] == "null":
                doc.xref_set_key(owner, f"Resources/ExtGState/{name}", "<<>>")
                fixed += 1

    def walk(xref, owner_page):
        if xref in seen or len(seen) > 2000:
            return
        seen.add(xref)
        if doc.xref_get_key(xref, "Subtype")[1] != "/Form":
            return
        has_res = doc.xref_get_key(xref, "Resources")[0] != "null"
        owner = xref if has_res else owner_page
        try:
            fix(xref, doc.xref_stream(xref) or b"", owner)
        except Exception:
            pass
        for _n, x in _XOBJ_REF.findall(doc.xref_get_key(owner, "Resources/XObject")[1]):
            walk(int(x), owner_page)

    try:
        content = b"".join(doc.xref_stream(x) or b"" for x in page.get_contents())
        fix(page.xref, content, page.xref)
        for _n, x in _XOBJ_REF.findall(doc.xref_get_key(page.xref, "Resources/XObject")[1]):
            walk(int(x), page.xref)
    except Exception:
        pass
    return fixed


def _our_ocgs(doc):
    """{Ebene: [xref]} der Ebenen von PrimeView (OCG mit /PVLayer) in einem PyMuPDF-Dokument."""
    cache = getattr(doc, "_pv_ocgs", None)
    if cache is not None:
        return cache
    out = {}
    try:
        for x in (doc.get_ocgs() or {}):
            t, v = doc.xref_get_key(x, "PVLayer")
            if t == "name":
                out.setdefault(v.lstrip("/"), []).append(x)
    except Exception:
        out = {}
    try:
        doc._pv_ocgs = out
    except Exception:
        pass
    return out


_RE_UEB = re.compile(rb"(/PVLueb\s+BDC\s+q\s|/PVbleed\s+BMC\s+q\s)")   # bis 1.9.3 bzw. ab 1.9.4
_RE_CUT = re.compile(rb"/PVcut\s+BMC(.*?)EMC", re.S)


_RE_MC = re.compile(rb"(?<![A-Za-z0-9_])(BMC|BDC|EMC)(?![A-Za-z0-9_])")


def _soft_bleed(data):
    """Jeden Block `/PVbleed BMC … EMC` als Ganzes einklammern und halbtransparent setzen: `q /PVsoft gs … Q`. Bis
    1.16.29 bekam nur das erste `q` die Einstellung – bei mehreren Überfüllungswerten (je ein `q … Q`) blieb der Rest
    voll deckend. Verschachtelte Markierungen im Block werden mitgezählt."""
    out = []
    pos = 0
    tag = b"/PVbleed"
    while True:
        i = data.find(tag, pos)
        if i < 0:
            break
        m0 = _RE_MC.search(data, i + len(tag))
        if m0 is None or m0.group(1) != b"BMC" or data[i + len(tag):m0.start()].strip():
            out.append(data[pos:i + len(tag)])
            pos = i + len(tag)
            continue
        depth, end = 1, None
        for m in _RE_MC.finditer(data, m0.end()):
            depth += 1 if m.group(1) in (b"BMC", b"BDC") else -1
            if depth == 0:
                end = m
                break
        if end is None:
            out.append(data[pos:])
            return b"".join(out)
        out.append(data[pos:m0.end()])
        out.append(b"\nq\n/PVsoft gs\n")
        out.append(data[m0.end():end.start()])
        out.append(b"\nQ\n")
        pos = end.start()
    out.append(data[pos:])
    return b"".join(out)


def _layer_patch(doc, index, soft, hide_cut):
    """Seite im Speicher für die Anzeige anpassen: Überfüllung halbtransparent (ExtGState ca/CA 0,5), Schneidekontur
    ausblenden (Malbefehl S → n im Block `/PVcut`). Die Datei bleibt unverändert."""
    if not soft and not hide_cut:
        return
    page = doc[index]
    xs = page.get_contents()
    hit = False
    for x in xs:
        data = doc.xref_stream(x) or b""
        new = data
        if soft and b"/PVLueb" in new:
            if b"/PVbleed" in new:
                new = _soft_bleed(new)      # 1.16.30: ganzer Block halbtransparent (mehrere Überfüllungswerte)
            else:
                new = _RE_UEB.sub(rb"\1/PVsoft gs\n", new)       # bis 1.9.3
        if hide_cut and b"/PVcut" in new:
            new = _RE_CUT.sub(lambda m: b"/PVcut BMC" + re.sub(rb"(?m)^S$", b"n", m.group(1)) + b"EMC", new)
        if new != data:
            doc.update_stream(x, new)
            hit = True
    if hit and soft:
        doc.xref_set_key(page.xref, "Resources/ExtGState/PVsoft", "<</Type/ExtGState/ca 0.5/CA 0.5>>")


PAGE_BG_GRAY = 150              # Seitenhintergrund „Grau“ (Punkt 135, seit 1.9.12)
CHECKER_MM = 4.0                # Kantenlänge der Rasterfelder („transparent“) in mm auf der Seite
CHECKER_RGB = (228, 190)        # helle / dunkle Felder (heller als Weiß nie – weiße Objekte heben sich ab)


def page_bg_image(size, view, sx, sy, mode):
    """Hintergrund der Seite für die Anzeige (numpy H×W×3, float): Grau oder Schachbrett. Die Felder liegen fest auf der
    Seite (Anzeige-pt) – Grundbild und Detailausschnitt passen aufeinander."""
    import numpy as np
    w, h = size
    if mode == "gray":
        return np.full((h, w, 3), float(PAGE_BG_GRAY), np.float32)
    sq = CHECKER_MM * 72.0 / 25.4
    xs = np.floor((view[0] + (np.arange(w) + 0.5) / sx) / sq).astype(np.int64)
    ys = np.floor((view[1] + (np.arange(h) + 0.5) / sy) / sq).astype(np.int64)
    par = (ys[:, None] + xs[None, :]) & 1
    v = np.where(par == 0, float(CHECKER_RGB[0]), float(CHECKER_RGB[1])).astype(np.float32)
    return np.repeat(v[..., None], 3, axis=2)


def _coverage(opener, path, index, rot, scale, clip, box, spot):
    """Deckung der Seite je Pixel (0–1): MuPDF auf transparentem Grund gerendert (nur der Alphakanal)."""
    import numpy as np
    doc, page = opener.page(path, index, box, spot)
    pr = page.rect
    w, h = (pr.width, pr.height) if rot % 180 == 0 else (pr.height, pr.width)
    sx, sy = grid_scale(w, h, scale)
    m = pymupdf.Matrix(sx, sy).prerotate(rot)
    c = None
    if clip is not None:
        clip, want = snap_clip(clip, w, h, scale)
        c = _display_to_page(clip, pr.width, pr.height, rot)
    else:
        want = (int(round(w * sx)), int(round(h * sy)))
    pix = page.get_pixmap(matrix=m, clip=c, alpha=True, colorspace=pymupdf.csRGB, annots=True)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., -1]
    out = np.ones((want[1], want[0]), np.float32)
    hh, ww = min(want[1], a.shape[0]), min(want[0], a.shape[1])
    out[:hh, :ww] = a[:hh, :ww] / 255.0
    return out, (w, h), (sx, sy)


def render_pil(opener, path, index, rot, scale, clip=None, box=None, spot=False, layers=None):
    """Wie _render_pil; layers[2] (seit 1.9.12, Punkt 135) = Seitenhintergrund "gray" | "checker" statt Weiß: die Seite
    wird auf Weiß gerendert und über ihre Deckung (Alphakanal) auf den Hintergrund umgerechnet – weiße Objekte und
    Weiß-Flächen werden auf dem Raster sichtbar (Klarfolie)."""
    bg = layers[2] if layers and len(layers) > 2 else None
    img = _render_pil(opener, path, index, rot, scale, clip, box, spot, layers)
    if bg not in ("gray", "checker"):
        return img
    try:
        import numpy as np
        hidden = frozenset(layers[0]) if layers else frozenset()
        cpath = path
        if hidden and str(path).lower().endswith(".pdf"):
            from . import viewlayers
            cpath = viewlayers.variant(path, hidden)
        a, (w, h), (sx, sy) = _coverage(opener, cpath, index, rot, scale, clip, box, spot)
        c = np.asarray(img, dtype=np.float32)
        if a.shape != c.shape[:2]:
            return img
        view = snap_clip(clip, w, h, scale)[0] if clip is not None else (0.0, 0.0, w, h)
        b = page_bg_image((c.shape[1], c.shape[0]), view, sx, sy, bg)
        # auf Weiß gerendert: C = a·F + (1 − a)·255  →  auf Hintergrund B: a·F + (1 − a)·B = C − (1 − a)·(255 − B)
        out = c - (1.0 - a)[..., None] * (255.0 - b)
        return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGB")
    except Exception:
        return img


def _render_pil(opener, path, index, rot, scale, clip=None, box=None, spot=False, layers=None):
    """Seite als PIL-RGB-Bild (sRGB). clip: Ausschnitt in Anzeige-Koordinaten (pt, inkl.
    Drehung rot) als (x0, y0, x1, y1). box: TRIM (Endformat) | MEDIA (ganze Seite) |
    None (CropBox wie in der Datei). spot: Spotfarben mit Bibliothekswerten.
    Seiten mit Weiß/Lack: Motiv ohne diese Spotfarben, darüber je Art eine halbtransparente Schicht.
    layers: (ausgeblendete Ebenen, Überfüllung abgesoftet) für die Anzeige (layers.py) – None = alles wie in der Datei."""
    hidden, soft = (frozenset(layers[0]), bool(layers[1])) if layers else (frozenset(), False)
    opener.hidden, opener.soft = hidden, soft
    if hidden and str(path).lower().endswith(".pdf"):
        # Objekte der ausgeblendeten Ebenen auch auf Seiten ohne PrimeView-Ebenen weglassen (viewlayers.py)
        from . import viewlayers
        path = viewlayers.variant(path, hidden)
    info = finish_info(path) if str(path).lower().endswith(".pdf") else None
    kinds = info["kinds"].get(index) if info else None
    if kinds:
        kinds = [k for k in kinds if not ((k == "white" and "weiss" in hidden) or (k == "varnish" and "lack" in hidden))]
    if not kinds:
        return _render_one(opener, path, index, rot, scale, clip, box, spot)
    import numpy as np
    base = _render_one(opener, info["files"]["base"], index, rot, scale, clip, box, spot)
    a = np.asarray(base, dtype=np.float32)
    dsum = np.zeros_like(a)
    msum = np.zeros(a.shape[:2], dtype=np.float32)
    regions = _finish_regions(opener, info, index, rot, box, spot)
    doc, page = opener.page(info["files"]["base"], index, box, spot)
    pr = page.rect
    pw, ph = (pr.width, pr.height) if rot % 180 == 0 else (pr.height, pr.width)
    full = (0.0, 0.0, pw, ph)
    view = clip if clip is not None else full
    vsnap = snap_clip(view, pw, ph, scale)[0] if clip is not None else full
    sx, sy = grid_scale(pw, ph, scale)
    for k in kinds:
        reg = regions.get(k, full)
        if reg is None:
            continue
        # Schicht nur im Bereich ihrer Flächen rendern (der Rest ist gleich dem Motiv) – meist ein kleiner Ausschnitt
        rr = (max(view[0], reg[0]), max(view[1], reg[1]), min(view[2], reg[2]), min(view[3], reg[3]))
        if rr[2] - rr[0] <= 0.01 or rr[3] - rr[1] <= 0.01:
            continue
        rsnap = snap_clip(rr, pw, ph, scale)[0]
        lay = np.asarray(_render_one(opener, info["files"][k], index, rot, scale, rr, box, spot), dtype=np.float32)
        ox = int(round((rsnap[0] - vsnap[0]) * sx))
        oy = int(round((rsnap[1] - vsnap[1]) * sy))
        hh = min(lay.shape[0], a.shape[0] - oy)
        ww = min(lay.shape[1], a.shape[1] - ox)
        if hh <= 0 or ww <= 0 or ox < 0 or oy < 0:
            continue
        d = lay[:hh, :ww] - a[oy:oy + hh, ox:ox + ww]
        dsum[oy:oy + hh, ox:ox + ww] += d
        # Deckung der Schicht je Pixel (0–1, weiche Kanten): Abweichung vom Motiv
        msum[oy:oy + hh, ox:ox + ww] += np.clip(np.abs(d).max(axis=2) / FINISH_COVER, 0.0, 1.0)
    # Überlappen sich Weiß und Lack, Mischfarbe mit derselben Transparenz wie eine einzelne Schicht (sonst höben sich die
    # Motivanteile auf und die Fläche würde deckend)
    out = a + FINISH_ALPHA * dsum / np.maximum(msum, 1.0)[..., None]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGB")


_regions = {}
_regions_lock = threading.Lock()
REGION_PX = 700                 # Kantenlänge der Vorschau zum Suchen der Weiß-/Lackbereiche


def _finish_regions(opener, info, index, rot, box, spot):
    """Bereich (Anzeige-pt, wie clip) der Weiß- bzw. Lackflächen je Art auf einer Seite, aus einer kleinen Vorschau
    (Schicht gegen Motiv). None = keine Fläche. Je Datei, Seite, Drehung, Box zwischengespeichert."""
    import numpy as np
    key = (info["files"]["base"], index, rot, box, bool(spot))
    with _regions_lock:
        if key in _regions:
            return _regions[key]
    doc, page = opener.page(info["files"]["base"], index, box, spot)
    pr = page.rect
    pw, ph = (pr.width, pr.height) if rot % 180 == 0 else (pr.height, pr.width)
    s = REGION_PX / max(pw, ph, 1.0)
    sx, sy = grid_scale(pw, ph, s)
    b = np.asarray(_render_one(opener, info["files"]["base"], index, rot, s, None, box, spot), dtype=np.int16)
    out = {}
    for k in info["kinds"].get(index) or ():
        lay = np.asarray(_render_one(opener, info["files"][k], index, rot, s, None, box, spot), dtype=np.int16)
        if lay.shape != b.shape:
            out[k] = (0.0, 0.0, pw, ph)
            continue
        m = (np.abs(lay - b).max(axis=2) > 0)
        if not m.any():                         # in der Vorschau nicht zu sehen (winzig): sicherheitshalber ganz rendern
            out[k] = (0.0, 0.0, pw, ph)
            continue
        ys, xs = np.nonzero(m)
        pad = 2.0
        out[k] = (max(0.0, xs.min() / sx - pad / sx), max(0.0, ys.min() / sy - pad / sy),
                  min(pw, (xs.max() + 1) / sx + pad / sx), min(ph, (ys.max() + 1) / sy + pad / sy))
    with _regions_lock:
        if len(_regions) > 200:
            _regions.clear()
        _regions[key] = out
    return out


def grid_scale(w, h, scale):
    """Getrennte Skalen je Achse, so dass die angezeigte Seite (w × h pt) genau ganze Pixel breit und hoch wird.
    Sonst rundet MuPDF das Bild nach außen und die letzte Spalte/Zeile ist teilweise oder ganz Hintergrundweiß
    (heller Strich am rechten/unteren Seitenrand, sichtbar bei farbigem Motiv bis zum Rand)."""
    nx = max(1, int(round(w * scale)))
    ny = max(1, int(round(h * scale)))
    return nx / max(w, 1e-9), ny / max(h, 1e-9)


def snap_clip(clip, w, h, scale):
    """Ausschnitt (Anzeige-pt) auf das Pixelraster der ganzen Seite legen (siehe grid_scale)."""
    import math
    sx, sy = grid_scale(w, h, scale)
    nx, ny = int(round(w * sx)), int(round(h * sy))
    x0 = min(max(math.floor(clip[0] * sx + 1e-6), 0), nx - 1)
    y0 = min(max(math.floor(clip[1] * sy + 1e-6), 0), ny - 1)
    x1 = max(min(math.ceil(clip[2] * sx - 1e-6), nx), x0 + 1)
    y1 = max(min(math.ceil(clip[3] * sy - 1e-6), ny), y0 + 1)
    return (x0 / sx, y0 / sy, x1 / sx, y1 / sy), (x1 - x0, y1 - y0)


def _render_one(opener, path, index, rot, scale, clip=None, box=None, spot=False):
    doc, page = opener.page(path, index, box, spot)
    key = (path, bool(spot), index)
    check = key not in opener.checked
    if check:
        _warnings_reset()
    pix, want = _pixmap(page, rot, scale, clip)
    if check:
        # beim ersten Rendern: fehlende Grafikzustände reparieren und neu rendern
        opener.checked.add(key)
        if _missing_extgstates() and repair_page(doc, page):
            page = doc.reload_page(page)
            pix, want = _pixmap(page, rot, scale, clip)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if img.size != want:
        # Rundung von MuPDF ausgleichen: überzählige Pixel abschneiden, fehlende mit dem Randpixel auffüllen
        img = img.crop((0, 0, min(img.width, want[0]), min(img.height, want[1])))
        if img.size != want:
            out = Image.new("RGB", want)
            out.paste(img, (0, 0))
            if img.width < want[0]:
                col = img.crop((img.width - 1, 0, img.width, img.height))
                for x in range(img.width, want[0]):
                    out.paste(col, (x, 0))
            if img.height < want[1]:
                row = out.crop((0, img.height - 1, want[0], img.height))
                for y in range(img.height, want[1]):
                    out.paste(row, (0, y))
            img = out
    return img


def _pixmap(page, rot, scale, clip):
    pr = page.rect
    w, h = (pr.width, pr.height) if rot % 180 == 0 else (pr.height, pr.width)
    sx, sy = grid_scale(w, h, scale)
    m = pymupdf.Matrix(sx, sy).prerotate(rot)
    c = None
    if clip is not None:
        clip, want = snap_clip(clip, w, h, scale)
        c = _display_to_page(clip, pr.width, pr.height, rot)
    else:
        want = (int(round(w * sx)), int(round(h * sy)))
    pix = page.get_pixmap(matrix=m, clip=c, alpha=False, colorspace=pymupdf.csRGB,
                          annots=True)
    return pix, want


def _display_to_page(r, pw, ph, rot):
    """Rechteck in gedrehter Anzeige -> Rechteck in Seitenkoordinaten (page.rect)."""
    x0, y0, x1, y1 = r
    pts = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    out = []
    for x, y in pts:
        if rot == 90:          # Anzeige: Breite = ph
            out.append((y, ph - x))
        elif rot == 180:
            out.append((pw - x, ph - y))
        elif rot == 270:
            out.append((pw - y, x))
        else:
            out.append((x, y))
    xs, ys = [p[0] for p in out], [p[1] for p in out]
    return pymupdf.Rect(min(xs), min(ys), max(xs), max(ys))


def pil_to_qimage(img):
    if img.mode != "RGB":
        img = img.convert("RGB")
    data = img.tobytes()
    qi = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
    return qi.copy()


class RenderWorker(QThread):
    """Ein Hintergrund-Thread; Aufträge mit Priorität, gleiche Schlüssel ersetzen sich."""
    done = Signal(object, QImage, object)      # key, Bild, meta

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cond = threading.Condition()
        self._jobs = {}            # key -> (prio, seq, args, meta)
        self._seq = 0
        self._stop = False
        self._config = (None, False, None)    # icc, prefer_oi, monitor transform
        self._config_gen = 0
        self._need_release = False
        self._released = threading.Event()

    def configure(self, icc_bytes, prefer_oi, mon_transform):
        with self._cond:
            self._config = (icc_bytes, prefer_oi, mon_transform)
            self._config_gen += 1
            self._jobs.clear()
            self._cond.notify()

    def request(self, key, path, index, rot, scale, clip=None, prio=0, meta=None, box=None,
                spot=False, layers=None):
        with self._cond:
            self._seq += 1
            self._jobs[key] = (prio, self._seq, (path, index, rot, scale, clip, box, spot, layers), meta)
            self._cond.notify()

    def cancel(self, pred):
        with self._cond:
            for k in [k for k in self._jobs if pred(k)]:
                del self._jobs[k]

    def stop(self):
        with self._cond:
            self._stop = True
            self._cond.notify()
        self.wait(3000)

    def run(self):
        opener, gen = None, -1
        while True:
            with self._cond:
                while not self._jobs and not self._stop and not self._need_release:
                    self._cond.wait()
                if self._stop:
                    break
                if self._need_release:
                    if opener is not None:
                        opener.close()
                    opener, gen = None, -1
                    self._need_release = False
                    self._released.set()
                    continue
                if gen != self._config_gen:
                    if opener is not None:
                        opener.close()
                    icc, poi, mon = self._config
                    opener, gen = PdfOpener(icc, poi), self._config_gen
                    self.opener = opener                 # 279: für die Anzeige „Speicher/Leistung“
                # niedrigste Priorität zuerst, bei Gleichstand der neueste Auftrag
                key = min(self._jobs, key=lambda k: (self._jobs[k][0], -self._jobs[k][1]))
                _p, _s, args, meta = self._jobs.pop(key)
                mon = self._config[2]
            try:
                img = render_pil(opener, *args)
                if mon is not None:
                    img = mon.apply(img)
                qi = pil_to_qimage(img)
            except Exception:
                qi = QImage()
            with self._cond:
                stale = gen != self._config_gen
            if not stale:
                self.done.emit(key, qi, meta)
        if opener is not None:
            opener.close()

    def release(self, timeout=10):
        """Alle offenen PDFs schließen (z. B. bevor eine Quelldatei überschrieben wird)."""
        with self._cond:
            self._jobs.clear()
            self._config_gen += 1
            self._released.clear()
            self._need_release = True
            self._cond.notify()
        if self.isRunning():
            self._released.wait(timeout)
