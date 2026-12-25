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
    # Einstellungen: drei Schieberegler mit gefüllten Knöpfen
    for y, x in ((16, 40), (32, 22), (48, 34)):
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(8, y), QPointF(56, y))
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(x, y), 6, 6)
    p.setBrush(Qt.NoBrush)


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


def _paper(p, col):
    # Papierweiß: Blatt mit Eselsohr (nur Kontur, keine helle Fläche)
    fold = 12
    path = QPainterPath()
    path.moveTo(14, 8)
    path.lineTo(50 - fold, 8)
    path.lineTo(50, 8 + fold)
    path.lineTo(50, 56)
    path.lineTo(14, 56)
    path.closeSubpath()
    p.drawPath(path)
    f = QPainterPath()
    f.moveTo(50 - fold, 8)
    f.lineTo(50 - fold, 8 + fold)
    f.lineTo(50, 8 + fold)
    p.drawPath(f)


def _overprint(p, col):
    # Überdrucken: zwei überlappende Rechtecke, Schnittfläche gefüllt
    a = QRectF(8, 10, 32, 30)
    b = QRectF(24, 24, 32, 30)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(col))
    p.drawRect(a.intersected(b))
    p.restore()
    p.setBrush(Qt.NoBrush)
    p.drawRect(a)
    p.drawRect(b)


def _fan(p, col):
    # Spotfarben-Bibliothek: aufgefächerter Farbfächer mit Drehpunkt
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


def _link(p, col):
    # Fenster koppeln: zwei Kettenglieder
    p.save()
    p.translate(32, 32)
    p.rotate(-45)
    p.drawRoundedRect(QRectF(-26, -9, 30, 18), 9, 9)
    p.drawRoundedRect(QRectF(-4, -9, 30, 18), 9, 9)
    p.restore()


def _compare(p, col):
    # Vergleich: zwei Seiten nebeneinander
    p.drawRoundedRect(QRectF(7, 12, 22, 40), 3, 3)
    p.drawRoundedRect(QRectF(35, 12, 22, 40), 3, 3)


def _medium(p, col):
    # Medium: Bogen, untere rechte Hälfte als Schachbrett (transparent / farbig)
    p.drawRoundedRect(QRectF(9, 9, 46, 46), 4, 4)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(col))
    for i, j in ((0, 0), (1, 1)):
        p.drawRect(QRectF(32 + i * 11.5, 32 + j * 11.5, 11.5, 11.5))
    p.restore()


_DRAW = {"medium": _medium, "compare": _compare, "link": _link, "fan": _fan, "overprint": _overprint, "paper": _paper, "gear": _gear, "fit": _fit, "lupe": _lupe, "frame": _frame}


def make_icon(name, color, on_color="#ffffff"):
    """QIcon: normal in `color`, im eingeschalteten (checked) Zustand in `on_color`."""
    ic = QIcon()
    draw = _DRAW[name]
    ic.addPixmap(_pm(draw, color), QIcon.Normal, QIcon.Off)
    ic.addPixmap(_pm(draw, on_color), QIcon.Normal, QIcon.On)
    ic.addPixmap(_pm(draw, "#8c8f94"), QIcon.Disabled, QIcon.Off)
    return ic
