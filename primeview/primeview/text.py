"""Text der Seiten zum Markieren und Kopieren.

Der Text wird erst ausgelesen, wenn auf einer Seite tatsächlich markiert wird, und je Seite
gemerkt – Anzeige und Rendern bleiben unberührt. Koordinaten werden in die Anzeige der Seite
umgerechnet (Seiten-/Rotate und zusätzliche Drehung in PrimeView), also in dieselben pt-
Koordinaten wie das PageItem in der Ansicht.
"""
import threading

_lock = threading.Lock()
_docs = {}          # Pfad -> pymupdf.Document (nur für Text)
_cache = {}         # (Pfad, Seite, Drehung, Box) -> [Word]
_boxes = {}         # (Pfad, Seite) -> ursprüngliche PageBoxes


class Word:
    __slots__ = ("x0", "y0", "x1", "y1", "text", "block", "line")

    def __init__(self, x0, y0, x1, y1, text, block, line):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.text, self.block, self.line = text, block, line

    def contains(self, x, y, pad=1.5):
        return self.x0 - pad <= x <= self.x1 + pad and self.y0 - pad <= y <= self.y1 + pad

    def dist2(self, x, y):
        dx = max(self.x0 - x, 0, x - self.x1)
        dy = max(self.y0 - y, 0, y - self.y1)
        return dx * dx + dy * dy * 4        # Zeilen (y) stärker gewichten


def _doc(path):
    import pymupdf
    d = _docs.get(path)
    if d is None:
        d = pymupdf.open(path)
        _docs[path] = d
    return d


def page_words(path, index, rot, box=None):
    """Wörter der Seite in Lesereihenfolge, in Anzeige-Koordinaten (pt).
    box: angezeigte Box (TRIM/MEDIA) – die Koordinaten beziehen sich auf deren linke obere Ecke."""
    key = (path, index, rot % 360, box)
    with _lock:
        if key in _cache:
            return _cache[key]
        import pymupdf
        try:
            doc = _doc(path)
            page = doc[index]
            if box:
                from . import boxes as pboxes
                b = _boxes.get((path, index))
                if b is None:
                    b = _boxes[(path, index)] = pboxes.read(doc, page)
                pboxes.apply(page, b, box)
            raw = page.get_text("words", sort=True)
            rm = page.rotation_matrix              # ungedreht -> page.rect (inkl. /Rotate)
            m = pymupdf.Matrix(1, 1).prerotate(rot % 360)
            off = page.rect * m                     # Verschiebung wie beim Rendern
            words = []
            for x0, y0, x1, y1, txt, b, l, _w in raw:
                r = pymupdf.Rect(x0, y0, x1, y1) * rm * m
                r = pymupdf.Rect(r.x0 - off.x0, r.y0 - off.y0, r.x1 - off.x0, r.y1 - off.y0)
                words.append(Word(r.x0, r.y0, r.x1, r.y1, txt, b, l))
        except Exception:
            words = []
        if len(_cache) > 400:
            _cache.clear()
        _cache[key] = words
        return words


_spans = {}         # (Pfad, Seite, Drehung, Box) -> [(Rechteck, Schrift, Größe)]


def page_spans(path, index, rot, box=None):
    """Textstücke der Seite mit Schrift und Größe (seit 1.15.9, Punkt 234), Koordinaten wie page_words."""
    key = (path, index, rot % 360, box)
    with _lock:
        if key in _spans:
            return _spans[key]
        import pymupdf
        out = []
        try:
            doc = _doc(path)
            page = doc[index]
            if box:
                from . import boxes as pboxes
                b = _boxes.get((path, index))
                if b is None:
                    b = _boxes[(path, index)] = pboxes.read(doc, page)
                pboxes.apply(page, b, box)
            rm = page.rotation_matrix
            m = pymupdf.Matrix(1, 1).prerotate(rot % 360)
            off = page.rect * m
            d = page.get_text("dict")
            for bl in d.get("blocks", []):
                for ln in bl.get("lines", []):
                    for sp in ln.get("spans", []):
                        if not sp.get("text", "").strip():
                            continue
                        r = pymupdf.Rect(sp["bbox"]) * rm * m
                        r = pymupdf.Rect(r.x0 - off.x0, r.y0 - off.y0, r.x1 - off.x0, r.y1 - off.y0)
                        fn = str(sp.get("font", "") or "?")
                        if len(fn) > 7 and fn[6] == "+" and fn[:6].isupper():
                            fn = fn[7:]                    # Teilmengen-Kennung ABCDEF+ weglassen
                        out.append((r, fn, float(sp.get("size", 0.0) or 0.0)))
        except Exception:
            out = []
        if len(_spans) > 200:
            _spans.clear()
        _spans[key] = out
        return out


def fonts_of(spans, words):
    """Schriften der markierten Wörter: [(Schrift, Größe, Anzahl Wörter)], häufigste zuerst."""
    cnt = {}
    for w in words:
        cx, cy = (w.x0 + w.x1) / 2.0, (w.y0 + w.y1) / 2.0
        best = None
        for r, fn, sz in spans:
            if r.x0 - 0.5 <= cx <= r.x1 + 0.5 and r.y0 - 0.5 <= cy <= r.y1 + 0.5:
                best = (fn, round(sz, 1))
                break
        if best is not None:
            cnt[best] = cnt.get(best, 0) + 1
    return sorted(((f, z, n) for (f, z), n in cnt.items()), key=lambda t: -t[2])


def nearest(words, x, y):
    """Index des Wortes unter bzw. am nächsten zu (x, y) – oder -1."""
    best, bd = -1, None
    for i, w in enumerate(words):
        if w.contains(x, y):
            return i
        d = w.dist2(x, y)
        if bd is None or d < bd:
            best, bd = i, d
    return best


def line_range(words, i):
    """Erstes und letztes Wort der Zeile von Wort i."""
    b, l = words[i].block, words[i].line
    a = i
    while a > 0 and words[a - 1].block == b and words[a - 1].line == l:
        a -= 1
    e = i
    while e + 1 < len(words) and words[e + 1].block == b and words[e + 1].line == l:
        e += 1
    return a, e


def join(words):
    """Wörter zu Text: Leerzeichen innerhalb der Zeile, Zeilenumbruch zwischen Zeilen,
    Leerzeile zwischen Absätzen (Blöcken)."""
    out, prev = [], None
    for w in words:
        if prev is not None:
            if w.block != prev.block:
                out.append("\n\n")
            elif w.line != prev.line:
                out.append("\n")
            else:
                out.append(" ")
        out.append(w.text)
        prev = w
    return "".join(out)


def release(path=None):
    """Für Text geöffnete PDFs schließen (z. B. bevor eine Quelle überschrieben wird)."""
    with _lock:
        for p in ([path] if path else list(_docs)):
            d = _docs.pop(p, None)
            if d is not None:
                try:
                    d.close()
                except Exception:
                    pass
        for k in [k for k in _cache if path is None or k[0] == path]:
            del _cache[k]
        for k in [k for k in _boxes if path is None or k[0] == path]:
            del _boxes[k]
        for k in [k for k in _spans if path is None or k[0] == path]:
            del _spans[k]
