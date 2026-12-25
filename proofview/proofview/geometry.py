"""Seitengeometrie: Boxen, Drehung und Umrechnung PDF-Koordinaten -> Pixel.

Ghostscript rendert die MediaBox unter Berücksichtigung von /Rotate.
Alle Overlays werden deshalb relativ zur MediaBox in Pixel umgerechnet.
"""
from dataclasses import dataclass

MM_PER_PT = 25.4 / 72


def _inherited(obj, key):
    seen = 0
    while obj is not None and seen < 50:
        if key in obj:
            return obj[key]
        obj = obj.get("/Parent")
        seen += 1
    return None


def _box(val):
    if val is None:
        return None
    x0, y0, x1, y1 = [float(v) for v in val]
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


@dataclass
class PageGeom:
    media: tuple
    crop: tuple
    trim: tuple
    bleed: tuple
    art: tuple
    has_trim: bool
    has_bleed: bool
    rotate: int
    user_unit: float = 1.0

    @classmethod
    def from_pikepdf(cls, page):
        o = page.obj
        media = _box(_inherited(o, "/MediaBox")) or (0, 0, 612, 792)
        crop = _box(_inherited(o, "/CropBox")) or media
        trim = _box(o.get("/TrimBox"))
        bleed = _box(o.get("/BleedBox"))
        art = _box(o.get("/ArtBox"))
        rot = _inherited(o, "/Rotate")
        rot = int(rot) % 360 if rot is not None else 0
        uu = float(o.get("/UserUnit", 1))
        return cls(media, crop, trim or crop, bleed or crop, art or crop,
                   trim is not None, bleed is not None, rot, uu)

    # Größen in mm (ungedreht)
    def size_mm(self, box):
        x0, y0, x1, y1 = box
        f = MM_PER_PT * self.user_unit
        return (x1 - x0) * f, (y1 - y0) * f

    def bleed_mm(self):
        """Beschnittzugabe je Seite (links, unten, rechts, oben) = Abstand Trim -> Bleed/Media."""
        outer = self.bleed if self.has_bleed else self.media
        # BleedBox wird auf MediaBox begrenzt
        outer = (max(outer[0], self.media[0]), max(outer[1], self.media[1]),
                 min(outer[2], self.media[2]), min(outer[3], self.media[3]))
        t = self.trim
        f = MM_PER_PT * self.user_unit
        return ((t[0] - outer[0]) * f, (t[1] - outer[1]) * f,
                (outer[2] - t[2]) * f, (outer[3] - t[3]) * f)

    # Pixelmaße der von Ghostscript gerenderten Seite
    def pixel_size(self, dpi):
        s = dpi / 72 * self.user_unit
        w = (self.media[2] - self.media[0]) * s
        h = (self.media[3] - self.media[1]) * s
        if self.rotate in (90, 270):
            w, h = h, w
        return w, h

    def pdf_to_px(self, x, y, dpi):
        """PDF-Punkt (Standard-Benutzerraum) -> Pixel im gerenderten Bild (oben links = 0,0)."""
        s = dpi / 72 * self.user_unit
        W = (self.media[2] - self.media[0]) * s
        H = (self.media[3] - self.media[1]) * s
        ux = (x - self.media[0]) * s
        uy = (self.media[3] - y) * s
        r = self.rotate
        if r == 90:
            return H - uy, ux
        if r == 180:
            return W - ux, H - uy
        if r == 270:
            return uy, W - ux
        return ux, uy

    def px_to_pdf(self, px, py, dpi):
        """Umkehrung von pdf_to_px: Pixel im gerenderten Bild -> PDF-Benutzerraum."""
        s = dpi / 72 * self.user_unit
        W = (self.media[2] - self.media[0]) * s
        H = (self.media[3] - self.media[1]) * s
        r = self.rotate
        if r == 90:
            ux, uy = py, H - px
        elif r == 180:
            ux, uy = W - px, H - py
        elif r == 270:
            ux, uy = W - py, px
        else:
            ux, uy = px, py
        return ux / s + self.media[0], self.media[3] - uy / s

    def trim_mm(self, px, py, dpi=72):
        """Pixelposition -> mm ab Endformat (TrimBox) links oben, wie die Objektposition."""
        x, y = self.px_to_pdf(px, py, dpi)
        f = MM_PER_PT * self.user_unit
        return (x - self.trim[0]) * f, (self.trim[3] - y) * f

    # ---- Messung in der Ansicht (Seitendrehung /Rotate + Ansichtsdrehung) ----------
    def _view_xy(self, sx, sy, view_rot):
        """Szenenpunkt (72 dpi) -> mm ab der links oben sichtbaren Ecke des Endformats."""
        x0, y0, x1, y1 = self.rect_to_px(self.trim, 72)
        dx, dy, W, H = sx - x0, sy - y0, x1 - x0, y1 - y0
        r = view_rot % 360
        if r == 90:
            vx, vy = H - dy, dx
        elif r == 180:
            vx, vy = W - dx, H - dy
        elif r == 270:
            vx, vy = dy, W - dx
        else:
            vx, vy = dx, dy
        return vx * MM_PER_PT, vy * MM_PER_PT

    def view_point_mm(self, sx, sy, view_rot=0):
        return self._view_xy(sx, sy, view_rot)

    def view_rect_mm(self, box, view_rot=0):
        """PDF-Box -> (links, oben, Breite, Höhe) in mm, so wie die Seite angezeigt wird."""
        x0, y0, x1, y1 = self.rect_to_px(box, 72)
        a = self._view_xy(x0, y0, view_rot)
        b = self._view_xy(x1, y1, view_rot)
        return (min(a[0], b[0]), min(a[1], b[1]), abs(b[0] - a[0]), abs(b[1] - a[1]))

    def view_sides(self, box, view_rot=0, eps_mm=0.05):
        """Seiten (links/rechts/oben/unten, wie angezeigt), an denen box über das Endformat
        hinausragt bzw. genau endet: (über, bündig)."""
        L, T, W, H = self.view_rect_mm(box, view_rot)
        tw, th = self.view_rect_mm(self.trim, view_rot)[2:]
        over, touch = [], []
        for name, d in (("links", L), ("rechts", tw - (L + W)), ("oben", T),
                        ("unten", th - (T + H))):
            if d < -eps_mm:
                over.append(name)
            elif abs(d) <= eps_mm:
                touch.append(name)
        return over, touch

    def rect_to_px(self, box, dpi):
        x0, y0, x1, y1 = box
        pts = [self.pdf_to_px(x, y, dpi) for x, y in ((x0, y0), (x1, y1), (x0, y1), (x1, y0))]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def dpi_for_pixels(self, max_pixels):
        w, h = self.pixel_size(72)
        if w <= 0 or h <= 0:
            return 72
        return 72 * (max_pixels / (w * h)) ** 0.5
