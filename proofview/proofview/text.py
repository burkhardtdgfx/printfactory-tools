"""Text der Seite zum Markieren und Kopieren (wie in PageView).

Der Text wird erst ausgelesen, wenn auf einer Seite tatsächlich markiert wird, und je Seite
gemerkt – Rendern und Messen bleiben unberührt. Koordinaten sind Szenenkoordinaten der
Ansicht (72 dpi, wie Messrechteck und Preflight-Markierungen).
"""
import threading

_lock = threading.Lock()
_docs = {}          # Pfad -> pymupdf.Document (nur für Text)
_cache = {}         # (Pfad, Seite, Änderungszeit) -> [Word]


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


def _doc(path, mtime):
    import pymupdf
    try:
        pymupdf.TOOLS.mupdf_display_errors(False)
        pymupdf.TOOLS.mupdf_display_warnings(False)
    except Exception:
        pass
    d = _docs.get(path)
    if d is not None and d[1] != mtime:          # Datei inzwischen geändert
        try:
            d[0].close()
        except Exception:
            pass
        d = None
    if d is None:
        d = (pymupdf.open(path), mtime)
        _docs[path] = d
    return d[0]


def page_words(path, pno, geom):
    """Wörter der Seite pno (1-basiert) in Lesereihenfolge, in Szenenkoordinaten."""
    import os
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0
    key = (path, pno, mtime)
    with _lock:
        if key in _cache:
            return _cache[key]
        import pymupdf
        doc = None
        try:
            # Datei nur kurz öffnen (unter Windows sonst gesperrt, z. B. für PrintFactory)
            doc = _doc(path, mtime)
            page = doc[pno - 1]
            inv = ~page.transformation_matrix        # MuPDF-Seite -> PDF-Benutzerraum
            words = []
            for x0, y0, x1, y1, txt, b, l, _w in page.get_text("words", sort=True):
                pts = [pymupdf.Point(x, y) * inv for x, y in
                       ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
                sc = [geom.pdf_to_px(p.x, p.y, 72) for p in pts]
                xs, ys = [p[0] for p in sc], [p[1] for p in sc]
                words.append(Word(min(xs), min(ys), max(xs), max(ys), txt, b, l))
        except Exception:
            words = []
        finally:
            release_doc(path)
        if len(_cache) > 200:
            _cache.clear()
        _cache[key] = words
        return words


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


def release_doc(path):
    d = _docs.pop(path, None)
    if d is not None:
        try:
            d[0].close()
        except Exception:
            pass


def release(path=None):
    """Für Text geöffnete PDFs schließen."""
    with _lock:
        for p in ([path] if path else list(_docs)):
            d = _docs.pop(p, None)
            if d is not None:
                try:
                    d[0].close()
                except Exception:
                    pass
        for k in [k for k in _cache if path is None or k[0] == path]:
            del _cache[k]
