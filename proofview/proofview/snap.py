"""Fangpunkte für das Messrechteck: Knotenpunkte von Vektorobjekten und Bildecken."""
import numpy as np

MAX_POINTS = 250000


def page_nodes(pdf_path, pno, geom):
    """Knotenpunkte der Seite pno (1-basiert) als Nx2-Array in Szenenkoordinaten (72 dpi)."""
    import pymupdf
    doc = pymupdf.open(pdf_path)
    try:
        pg = doc[pno - 1]
        inv = ~pg.transformation_matrix          # MuPDF-Seitenkoordinaten -> PDF-Benutzerraum
        pts = []
        add = pts.append
        for d in pg.get_drawings():
            for it in d["items"]:
                k = it[0]
                if k == "l":
                    add(it[1]); add(it[2])
                elif k == "c":
                    add(it[1]); add(it[4])           # Ankerpunkte, keine Griffe
                elif k == "re":
                    r = it[1]
                    add(r.tl); add(r.tr); add(r.br); add(r.bl)
                elif k == "qu":
                    q = it[1]
                    add(q.ul); add(q.ur); add(q.lr); add(q.ll)
            if len(pts) > MAX_POINTS:
                break
        for info in pg.get_image_info():
            b = pymupdf.Rect(info["bbox"])
            add(b.tl); add(b.tr); add(b.br); add(b.bl)
    finally:
        doc.close()
    if not pts:
        return np.zeros((0, 2))
    out = []
    for p in pts[:MAX_POINTS]:
        q = p * inv
        out.append(geom.pdf_to_px(q.x, q.y, 72))
    a = np.round(np.asarray(out, dtype=float), 3)
    return np.unique(a, axis=0)


def frame_rects(geom):
    """Dokumentrahmen (Endformat, Beschnitt, MediaBox) als Szenen-Rechtecke (l, t, r, b)."""
    boxes = [geom.media, geom.trim, geom.crop]
    if geom.has_bleed:
        boxes.append(geom.bleed)
    out = []
    for b in boxes:
        r = tuple(round(v, 3) for v in geom.rect_to_px(b, 72))
        if r not in out and r[2] > r[0] and r[3] > r[1]:
            out.append(r)
    return out


def frame_points(rects):
    """Ecken und Kantenmitten der Rahmen."""
    pts = []
    for l, t, r, b in rects:
        cx, cy = (l + r) / 2, (t + b) / 2
        pts += [(l, t), (r, t), (l, b), (r, b), (cx, t), (cx, b), (l, cy), (r, cy)]
    return np.asarray(pts, dtype=float) if pts else np.zeros((0, 2))


def on_frame(rects, x, y, tol):
    """Nächster Punkt auf einer Rahmenkante innerhalb tol oder None."""
    best, bd = None, tol
    for l, t, r, b in rects:
        for (px, py) in ((min(max(x, l), r), t), (min(max(x, l), r), b),
                         (l, min(max(y, t), b)), (r, min(max(y, t), b))):
            d = ((px - x) ** 2 + (py - y) ** 2) ** 0.5
            if d <= bd:
                best, bd = (px, py), d
    return best


def nearest(points, x, y, tol):
    """Nächster Fangpunkt innerhalb tol (Szeneneinheiten) oder None."""
    if points is None or len(points) == 0:
        return None
    dx = points[:, 0] - x
    dy = points[:, 1] - y
    d2 = dx * dx + dy * dy
    i = int(np.argmin(d2))
    if d2[i] <= tol * tol:
        return float(points[i, 0]), float(points[i, 1])
    return None
