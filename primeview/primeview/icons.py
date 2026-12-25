"""Werkzeugleisten-Symbole als Vektorzeichnung (nehmen die Textfarbe des Designs an)."""
import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap)

_S = 64          # Zeichengröße; Qt skaliert für HiDPI


def _pm(draw, color):
    pm = QPixmap(_S, _S)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 5.5)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    draw(p, QColor(color))
    p.end()
    return pm


def _gear(p, col):
    path = QPainterPath()
    path.addEllipse(QPointF(32, 32), 17, 17)
    for i in range(8):
        a = i * 45
        t = QPainterPath()
        t.addRoundedRect(QRectF(-5.5, -26, 11, 13), 2, 2)
        from PySide6.QtGui import QTransform
        path = path.united(QTransform().translate(32, 32).rotate(a).map(t))
    hole = QPainterPath()
    hole.addEllipse(QPointF(32, 32), 7.5, 7.5)
    path = path.subtracted(hole)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawPath(path)


def _fit(p, col):
    # Ecken-Klammern (Ausdehnen) mit Seite in der Mitte
    L = 14
    for (x, y, dx, dy) in ((8, 8, 1, 1), (56, 8, -1, 1), (8, 56, 1, -1), (56, 56, -1, -1)):
        path = QPainterPath(QPointF(x + dx * L, y))
        path.lineTo(x, y)
        path.lineTo(x, y + dy * L)
        p.drawPath(path)
    p.drawRoundedRect(QRectF(21, 17, 22, 30), 2, 2)


def _lupe(p, col):
    p.drawEllipse(QPointF(27, 27), 16, 16)
    p.drawLine(QPointF(39, 39), QPointF(55, 55))


def _frame(p, col):
    # gestrichelter Außenrahmen
    pen = QPen(col, 5.5)
    pen.setStyle(Qt.CustomDashLine)
    pen.setDashPattern([2.0, 1.6])
    pen.setCapStyle(Qt.FlatCap)
    p.setPen(pen)
    p.drawRect(QRectF(8, 12, 48, 40))


def _fitw(p, col):
    # Seite mit Pfeilen nach links und rechts (Breite einpassen)
    p.drawRoundedRect(QRectF(22, 12, 20, 40), 2, 2)
    for x0, x1 in ((16, 4), (48, 60)):
        p.drawLine(QPointF(x0, 32), QPointF(x1, 32))
        d = 1 if x1 > x0 else -1
        p.drawLine(QPointF(x1, 32), QPointF(x1 - d * 7, 25))
        p.drawLine(QPointF(x1, 32), QPointF(x1 - d * 7, 39))


def _pages(p, col):
    # Miniaturleiste (Seitenstapel)
    p.drawRoundedRect(QRectF(10, 8, 18, 22), 2, 2)
    p.drawRoundedRect(QRectF(36, 8, 18, 22), 2, 2)
    p.drawRoundedRect(QRectF(10, 36, 18, 22), 2, 2)
    p.drawRoundedRect(QRectF(36, 36, 18, 22), 2, 2)


def _undo(p, col, mirror=False):
    # Kreispfeil: Dreiviertelkreis, oben offene Pfeilspitze nach links
    if mirror:
        p.translate(_S, 0)
        p.scale(-1, 1)
    cx, cy, r = 33.0, 36.0, 20.0
    path = QPainterPath()
    path.arcMoveTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), 90)
    path.arcTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), 90, -235)
    tip = QPointF(cx - 8, cy - r)
    path.moveTo(cx, cy - r)
    path.lineTo(tip)
    p.drawPath(path)
    head = QPainterPath(QPointF(tip.x() + 8, tip.y() - 8))
    head.lineTo(tip)
    head.lineTo(tip.x() + 8, tip.y() + 8)
    p.drawPath(head)


def _full(p, col):
    # Vollbild: vier Ecken mit Pfeilen nach außen
    for (x, y, dx, dy) in ((10, 10, 1, 1), (54, 10, -1, 1), (10, 54, 1, -1), (54, 54, -1, -1)):
        path = QPainterPath(QPointF(x + dx * 14, y))
        path.lineTo(x, y)
        path.lineTo(x, y + dy * 14)
        p.drawPath(path)
        p.drawLine(QPointF(x, y), QPointF(x + dx * 15, y + dy * 15))


def _redo(p, col):
    _undo(p, col, mirror=True)


def _fan(p, col):
    # Spotfarben-Bibliothek: aufgefächerter Farbfächer mit Drehpunkt (wie ProofView)
    piv = QPointF(16, 52)
    for ang in (58, 29, 0):                 # hinterste Karte zuerst
        p.save()
        p.translate(piv)
        p.rotate(ang)
        r = QRectF(-7, -44, 14, 50)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(r, Qt.black)             # verdeckt die Karten dahinter
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.drawRoundedRect(r, 3, 3)
        p.restore()
    p.save()
    p.setBrush(QColor(col))
    p.drawEllipse(piv, 3.5, 3.5)
    p.restore()


def _outline(p, col):
    # Umrisse: Rechteck und Kreis nur als Kontur, überlappend, mit Knotenpunkten
    p.drawRect(QRectF(8, 10, 32, 30))
    p.drawEllipse(QPointF(40, 40), 15, 15)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(col))
    for x, y in ((8, 10), (40, 10), (8, 40), (40, 40)):
        p.drawRect(QRectF(x - 3.5, y - 3.5, 7, 7))
    p.restore()


def _link(p, col):
    # Synchron (Vergleich): zwei Kettenglieder – wie in ProofView
    p.save()
    p.translate(32, 32)
    p.rotate(-45)
    p.drawRoundedRect(QRectF(-26, -9, 30, 18), 9, 9)
    p.drawRoundedRect(QRectF(-4, -9, 30, 18), 9, 9)
    p.restore()


def _compare(p, col):
    # Vergleich: zwei Seiten nebeneinander – wie in ProofView
    p.drawRoundedRect(QRectF(7, 12, 22, 40), 3, 3)
    p.drawRoundedRect(QRectF(35, 12, 22, 40), 3, 3)


def _select(p, col):
    # Auswahlpfeil (wie in Grafikprogrammen)
    path = QPainterPath(QPointF(16, 8))
    path.lineTo(QPointF(16, 50))
    path.lineTo(QPointF(26, 40))
    path.lineTo(QPointF(33, 56))
    path.lineTo(QPointF(40, 53))
    path.lineTo(QPointF(33, 37))
    path.lineTo(QPointF(47, 37))
    path.closeSubpath()
    p.setBrush(col)
    pen = QPen(col, 3.5)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawPath(path)


def _crop(p, col):
    # Beschneiden: zwei gekreuzte Winkel wie in Grafikprogrammen
    pen = QPen(col, 5)
    pen.setCapStyle(Qt.FlatCap)
    pen.setJoinStyle(Qt.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    a = QPainterPath(QPointF(18, 4))
    a.lineTo(QPointF(18, 46))
    a.lineTo(QPointF(60, 46))
    p.drawPath(a)
    b = QPainterPath(QPointF(4, 18))
    b.lineTo(QPointF(46, 18))
    b.lineTo(QPointF(46, 60))
    p.drawPath(b)


def _layers(p, col):
    # Ebenen: drei gestapelte Rauten
    for dy in (14, 0, -14):
        path = QPainterPath(QPointF(32, 18 - dy))
        path.lineTo(QPointF(58, 31 - dy))
        path.lineTo(QPointF(32, 44 - dy))
        path.lineTo(QPointF(6, 31 - dy))
        path.closeSubpath()
        p.setBrush(QColor(0, 0, 0, 0) if dy else col)
        p.drawPath(path)


def _eye(p, col, off=False):
    path = QPainterPath(QPointF(4, 32))
    path.quadTo(QPointF(32, 4), QPointF(60, 32))
    path.quadTo(QPointF(32, 60), QPointF(4, 32))
    p.drawPath(path)
    p.setBrush(col)
    p.drawEllipse(QPointF(32, 32), 8, 8)
    if off:
        p.drawLine(QPointF(10, 56), QPointF(54, 8))


def _eye_off(p, col):
    c = QColor(col)
    c.setAlpha(110)
    pen = p.pen()
    pen.setColor(c)
    p.setPen(pen)
    _eye(p, c, off=True)


def _lock(p, col, open_=False):
    p.setBrush(col)
    p.drawRoundedRect(QRectF(12, 30, 40, 28), 4, 4)
    p.setBrush(Qt.NoBrush)
    arc = QPainterPath(QPointF(20, 30))
    arc.lineTo(QPointF(20, 20))
    arc.arcTo(QRectF(20, 6, 24, 28), 180, -180)
    if not open_:
        arc.lineTo(QPointF(44, 30))
    p.drawPath(arc)


def _unlock(p, col):
    c = QColor(col)
    c.setAlpha(110)
    pen = p.pen()
    pen.setColor(c)
    p.setPen(pen)
    _lock(p, c, open_=True)


def _paper(p, col):
    # Seitenhintergrund: Blatt mit Schachbrett (transparent)
    p.drawRect(QRectF(10, 6, 44, 52))
    c = QColor(col)
    p.setPen(Qt.NoPen)
    for r in range(4):
        for k in range(4):
            if (r + k) % 2 == 0:
                p.fillRect(QRectF(14 + k * 9, 10 + r * 11, 9, 11), c)


def _rect(p, col):
    p.drawRect(QRectF(10, 16, 44, 32))


def _ellipse(p, col):
    p.drawEllipse(QPointF(32, 32), 23, 16)


def _line(p, col):
    # Linie zeichnen (268): schräge Linie mit zwei Knoten
    p.drawLine(QPointF(12, 50), QPointF(52, 14))
    p.drawEllipse(QPointF(12, 50), 3, 3)
    p.drawEllipse(QPointF(52, 14), 3, 3)


def _magnet(p, col):
    # Fang: Hufeisenmagnet
    path = QPainterPath(QPointF(14, 10))
    path.lineTo(14, 34)
    path.arcTo(QRectF(14, 16, 36, 36), 180, 180)
    path.lineTo(50, 10)
    p.drawPath(path)
    p.drawLine(QPointF(9, 18), QPointF(19, 18))
    p.drawLine(QPointF(45, 18), QPointF(55, 18))


def _ruler(p, col):
    # Messwerkzeug: schräges Lineal mit Teilstrichen
    from PySide6.QtGui import QTransform
    t = QTransform().translate(32, 32).rotate(-45)
    body = QPainterPath()
    body.addRoundedRect(QRectF(-27, -9, 54, 18), 2, 2)
    p.drawPath(t.map(body))
    for k, x in enumerate(range(-19, 24, 7)):
        ln = QPainterPath(QPointF(x, -9))
        ln.lineTo(x, -9 + (8 if k % 2 == 0 else 4.5))
        p.drawPath(t.map(ln))


def _rulers(p, col):
    # Lineale ein/aus (323): Winkel aus Lineal oben und links mit Teilstrichen, gestrichelte Hilfslinie
    path = QPainterPath(QPointF(8, 56))
    path.lineTo(8, 8)
    path.lineTo(56, 8)
    path.lineTo(56, 20)
    path.lineTo(20, 20)
    path.lineTo(20, 56)
    path.closeSubpath()
    p.drawPath(path)
    for x in (30, 40, 50):
        p.drawLine(QPointF(x, 8), QPointF(x, 14))
    for y in (30, 40, 50):
        p.drawLine(QPointF(8, y), QPointF(14, y))
    pen = QPen(p.pen())
    pen.setWidthF(3.5)
    pen.setStyle(Qt.DashLine)
    p.setPen(pen)
    p.drawLine(QPointF(38, 26), QPointF(38, 58))


_DRAW = {"ruler": _ruler, "rulers": _rulers, "rect": _rect, "ellipse": _ellipse, "line": _line, "magnet": _magnet, "paper": _paper, "crop": _crop, "select": _select, "compare": _compare, "link": _link, "outline": _outline, "gear": _gear, "fit": _fit, "lupe": _lupe, "frame": _frame, "fitw": _fitw,
         "pages": _pages, "undo": _undo, "redo": _redo,
         "full": _full, "fan": _fan, "layers": _layers, "eye": _eye, "eye_off": _eye_off, "lock": _lock,
         "unlock": _unlock}


def make_icon(name, color, on_color="#ffffff"):
    """QIcon: normal in `color`, im eingeschalteten (checked) Zustand in `on_color`."""
    ic = QIcon()
    draw = _DRAW[name]
    ic.addPixmap(_pm(draw, color), QIcon.Normal, QIcon.Off)
    ic.addPixmap(_pm(draw, on_color), QIcon.Normal, QIcon.On)
    ic.addPixmap(_pm(draw, "#8c8f94"), QIcon.Disabled, QIcon.Off)
    return ic


# Farben der Funktionen wie in der Anzeige (ProofView/PrimeView): Weiß mint, Lack rosa, Schneidekontur magenta
FINISH_RGB = {"w": (122, 222, 214), "g": (244, 171, 183), "c": (230, 0, 126)}


def _mix_rgb(*uses):
    """Mischfarbe wie in der Seitenansicht (render_pil): Papierweiß + 0,5 × (Schicht − Weiß) je Art."""
    out = [255.0, 255.0, 255.0]
    for u in uses:
        c = FINISH_RGB[u]
        for i in range(3):
            out[i] += 0.5 * (c[i] - 255.0)
    return tuple(int(round(max(0.0, min(255.0, v)))) for v in out)


FINISH_RGB["gw"] = _mix_rgb("w", "g")          # Lack + Weiß übereinander ≈ 183/197/199


def finish_icon(use, size=16):
    """Kennzeichen für Schneidekontur (c: magenta Kontur), Lack (g: rosa Fläche), Weiß (w: mint Fläche), Lack + Weiß
    (gw: ein Feld in der Mischfarbe der Seitenansicht) und alle drei (cgw: Mischfarbe mit magenta Kontur) – gezeichnet
    statt als Textsymbol, damit Windows keine Emoji-Farben einsetzt."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(4, 4, size * 2 - 8, size * 2 - 8)
    use = "".join(sorted(use))                   # „wg“, „gcw“ … → „gw“, „cgw“
    fill = use.replace("c", "")
    if fill:
        p.setPen(QPen(QColor(90, 90, 90), 1.5) if "c" not in use else Qt.NoPen)
        p.setBrush(QColor(*FINISH_RGB.get(fill, (128, 128, 128))))
        p.drawRoundedRect(r, 6, 6)
    if "c" in use:
        pen = QPen(QColor(*FINISH_RGB["c"]), 4)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 6, 6)
    p.end()
    return QIcon(pm)
