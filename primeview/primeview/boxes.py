"""Seitenboxen: Anzeige wahlweise auf das Endformat (TrimBox) oder die ganze Seite (MediaBox).

PyMuPDF zeigt immer die CropBox. Für die Anzeige wird deshalb im Speicher (nie in der Datei)
die CropBox auf die gewünschte Box gesetzt. Ohne TrimBox gilt als Endformat die CropBox.

Koordinaten wie in PyMuPDF: ungedreht, y nach unten (page.mediabox, page.trimbox …).
"""
from dataclasses import dataclass

MM = 25.4 / 72

TRIM = "trim"
MEDIA = "media"
ALL = "all"                 # ganze Seite plus alle Objekte außerhalb (Punkt 202, seit 1.15.2; Anzeige-Kopie erweitert)


@dataclass(frozen=True)
class PageBoxes:
    media: tuple            # (x0, y0, x1, y1)
    crop: tuple
    trim: tuple             # None = keine TrimBox in der PDF
    prot: int = 0           # /Rotate
    uu: float = 1.0         # /UserUnit

    @property
    def has_trim(self):
        return self.trim is not None

    def box(self, mode):
        """Angezeigte Box (ungedreht)."""
        if mode in (MEDIA, ALL):
            return self.media
        if self.trim is not None:
            t = _intersect(self.trim, self.media)
            if t and t[2] - t[0] > 1 and t[3] - t[1] > 1:
                return t
        return self.crop

    def size(self, mode):
        """(Breite, Höhe) in pt wie angezeigt (inkl. /Rotate, ohne PrimeView-Drehung)."""
        x0, y0, x1, y1 = self.box(mode)
        w, h = x1 - x0, y1 - y0
        return (h, w) if self.prot in (90, 270) else (w, h)

    def size_mm(self, mode, rot=0):
        w, h = self.size(mode)
        if rot in (90, 270):
            w, h = h, w
        f = MM * self.uu
        return w * f, h * f

    def differs(self):
        """Endformat und ganze Seite sind verschieden groß bzw. verschoben."""
        return any(abs(a - b) > 0.5 for a, b in zip(self.box(TRIM), self.media))

    def inner_in_media(self, rot=0):
        """Endformat-Rahmen in der Anzeige der ganzen Seite (pt, inkl. /Rotate und rot)."""
        mx0, my0, mx1, my1 = self.media
        t = self.box(TRIM)
        r = (t[0] - mx0, t[1] - my0, t[2] - mx0, t[3] - my0)
        w, h = mx1 - mx0, my1 - my0
        r = rotate_rect(r, w, h, self.prot)
        if self.prot in (90, 270):
            w, h = h, w
        return rotate_rect(r, w, h, rot)


def _intersect(a, b):
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return r if r[2] > r[0] and r[3] > r[1] else None


def rotate_rect(r, w, h, rot):
    """Rechteck in einer Fläche w×h um rot (90/180/270, im Uhrzeigersinn) drehen."""
    rot %= 360
    x0, y0, x1, y1 = r
    if rot == 90:
        return (h - y1, x0, h - y0, x1)
    if rot == 180:
        return (w - x1, h - y1, w - x0, h - y0)
    if rot == 270:
        return (y0, w - x1, y1, w - x0)
    return (x0, y0, x1, y1)


def read(doc, page):
    """PageBoxes einer PyMuPDF-Seite (vor jeder Änderung der CropBox lesen)."""
    def t(r):
        return (float(r.x0), float(r.y0), float(r.x1), float(r.y1))
    trim = None
    try:
        if doc.xref_get_key(page.xref, "TrimBox")[0] != "null":
            trim = t(page.trimbox)
    except Exception:
        trim = None
    uu = 1.0
    try:
        k = doc.xref_get_key(page.xref, "UserUnit")
        if k[0] in ("int", "float"):
            uu = float(k[1]) or 1.0
    except Exception:
        pass
    # page.mediabox liefert PyMuPDF in PDF-Koordinaten, CropBox/TrimBox dagegen mit y nach unten ab der
    # Oberkante der MediaBox (x unverändert). Bei MediaBox mit Ursprung ≠ 0 (z. B. Canva: y0 = 7,71) passten
    # die Werte nicht zusammen → falsche CropBox, Seite oben und unten beschnitten (bis 1.7.7).
    mb = page.mediabox
    media = (float(mb.x0), 0.0, float(mb.x1), float(mb.y1 - mb.y0))
    return PageBoxes(media, t(page.cropbox), trim, page.rotation % 360, uu)


def apply(page, boxes, mode):
    """CropBox der (im Speicher geöffneten) Seite auf die gewünschte Box setzen."""
    import pymupdf
    want = boxes.box(mode)
    cur = page.cropbox
    if all(abs(a - b) < 0.01 for a, b in zip((cur.x0, cur.y0, cur.x1, cur.y1), want)):
        return page
    try:
        page.set_cropbox(pymupdf.Rect(*want))
    except Exception:
        pass
    return page


def fmt(v):
    return f"{v:.1f}".replace(".", ",")


def describe(boxes, mode, rot=0):
    """Text für die Statusleiste: angezeigte Box zuerst, die andere in Klammern."""
    tw, th = boxes.size_mm(TRIM, rot)
    mw, mh = boxes.size_mm(MEDIA, rot)
    tname = "Endformat" if boxes.has_trim else "Seitenformat (CropBox, keine TrimBox)"
    t = f"{tname} {fmt(tw)} × {fmt(th)} mm"
    m = f"MediaBox {fmt(mw)} × {fmt(mh)} mm"
    if not boxes.differs():
        if boxes.has_trim:
            return f"Endformat {fmt(tw)} × {fmt(th)} mm (= MediaBox)"
        return f"{fmt(mw)} × {fmt(mh)} mm (keine TrimBox)"
    if mode in (MEDIA, ALL):
        return f"{m}   (Endformat {fmt(tw)} × {fmt(th)} mm)" if boxes.has_trim else \
            f"{m}   (CropBox {fmt(tw)} × {fmt(th)} mm, keine TrimBox)"
    return f"{t}   (MediaBox {fmt(mw)} × {fmt(mh)} mm)"
