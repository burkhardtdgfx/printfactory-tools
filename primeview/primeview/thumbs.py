"""Miniaturleiste: Seiten per Ziehen umsortieren, PDFs hineinziehen, Größe verstellbar."""
from PySide6.QtCore import Qt, QRect, QSize, Signal, QPoint, QMimeData
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QDrag, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QListWidget, QListWidgetItem, QListView,
                               QStyledItemDelegate, QStyle)

UID = Qt.UserRole + 1
PIX = Qt.UserRole + 2
CUR = Qt.UserRole + 3
ROT = Qt.UserRole + 4
SIZE = Qt.UserRole + 5
LABEL = Qt.UserRole + 6      # abweichendes Page Label
MIME = "application/x-primeview-pages"


class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def sizeHint(self, option, index):
        s = self.owner.eff()
        return QSize(s + 16, s + 30)

    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = option.rect
        pal = option.palette
        s = self.owner.eff()
        sel = option.state & QStyle.State_Selected
        if sel:
            p.fillRect(r.adjusted(2, 2, -2, -2), pal.color(QPalette.Highlight))
        pm = index.data(PIX)
        w, h = index.data(SIZE) or (1, 1.414)
        f = s / max(w, h)
        pw, ph = max(4, round(w * f)), max(4, round(h * f))
        box = QRect(r.x() + (r.width() - pw) // 2, r.y() + 6 + (s - ph) // 2, pw, ph)
        if isinstance(pm, QPixmap) and not pm.isNull():
            p.drawPixmap(box, pm)
        else:
            p.fillRect(box, QColor(255, 255, 255))
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.drawRect(box.adjusted(0, 0, -1, -1))
        if index.data(CUR):
            p.setPen(QPen(pal.color(QPalette.Highlight) if not sel else QColor(255, 255, 255), 3))
            p.drawRect(box.adjusted(-3, -3, 2, 2))
        p.setPen(pal.color(QPalette.HighlightedText) if sel else pal.color(QPalette.Text))
        txt = str(index.row() + 1)
        lab = index.data(LABEL)
        if lab:
            txt += f" ({lab})"
        rot = index.data(ROT)
        if rot:
            txt += f"  ↻{rot}°"
        p.drawText(QRect(r.x(), r.y() + s + 8, r.width(), 20), Qt.AlignHCenter | Qt.AlignTop, txt)
        lst = self.owner
        if getattr(lst, "_hold_row", None) == index.row():
            p.setPen(QPen(QColor(255, 255, 255) if sel else pal.color(QPalette.Highlight), 4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 6, 6)
        if getattr(lst, "select_mode", False):
            # Haken oben rechts an der Miniatur
            d = 22
            cr = QRect(box.right() - d + 6, box.top() - 6, d, d)
            p.setRenderHint(QPainter.Antialiasing)
            if sel:
                p.setPen(QPen(QColor(255, 255, 255), 2))
                p.setBrush(QColor(43, 108, 212))
                p.drawEllipse(cr)
                p.setPen(QPen(QColor(255, 255, 255), 2.5))
                p.drawLine(cr.left() + 6, cr.center().y(), cr.center().x() - 1, cr.bottom() - 6)
                p.drawLine(cr.center().x() - 1, cr.bottom() - 6, cr.right() - 5, cr.top() + 7)
            else:
                p.setPen(QPen(QColor(120, 124, 130), 2))
                p.setBrush(QColor(255, 255, 255, 200))
                p.drawEllipse(cr)
        p.restore()


class ThumbList(QListWidget):
    moved = Signal(list, int)            # UIDs, Zielposition
    files_dropped = Signal(list, int)    # PDF-Dateien, Zielposition
    activated_page = Signal(int)         # Index (Klick)
    context = Signal(QPoint)
    pressed_left = Signal()              # Linksklick in die Leiste (hebt die Objektauswahl auf, 139)
    resized = Signal()                   # 313: Breite geändert (wirksame Miniaturgröße kann sich ändern)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thumb = 120
        self.setViewMode(QListView.ListMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setUniformItemSizes(True)
        self.setSpacing(2)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(ThumbDelegate(self))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.context.emit)
        self.itemClicked.connect(lambda it: self.activated_page.emit(self.row(it)))
        self._drop_at = None
        self._hold_row = None       # Touch: gehaltene Miniatur (Rückmeldung)
        self.select_mode = False    # Touch-Auswahlmodus (Haken an den Miniaturen)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pressed_left.emit()
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        """Pfeiltasten bewegen die Markierung – die Hauptansicht folgt (ohne Umschalt/Strg)."""
        before = self.currentRow()
        super().keyPressEvent(e)
        nav = (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End)
        if (e.key() in nav and not (e.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
                and self.currentRow() != before and self.currentRow() >= 0):
            self.activated_page.emit(self.currentRow())

    def set_thumb_size(self, s):
        self.thumb = int(s)
        self.doItemsLayout()
        self.viewport().update()

    def eff(self):
        """313: wirksame Miniaturgröße – höchstens so breit wie die Leiste (in 20er-Schritten, damit beim Ziehen der
        Leiste nicht ständig neu gerechnet wird)."""
        room = self.viewport().width() - 24
        if self.thumb <= 120 or room >= self.thumb:
            return self.thumb
        return max(120, int(room // 20) * 20)

    def resizeEvent(self, e):
        before = self.eff()
        super().resizeEvent(e)
        if self.eff() != before:
            self.doItemsLayout()
            self.resized.emit()

    def selected_uids(self):
        return [it.data(UID) for it in sorted(self.selectedItems(), key=self.row)]

    # ------------------------------------------------------------------
    def startDrag(self, actions):
        uids = self.selected_uids()
        if not uids:
            return
        md = QMimeData()
        md.setData(MIME, ",".join(str(u) for u in uids).encode())
        drag = QDrag(self)
        drag.setMimeData(md)
        it = self.currentItem() or self.selectedItems()[0]
        pm = it.data(PIX)
        if isinstance(pm, QPixmap) and not pm.isNull():
            drag.setPixmap(pm.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        drag.exec(Qt.MoveAction)
        self._drop_at = None
        self.viewport().update()

    def _target(self, pos):
        it = self.itemAt(pos)
        if it is None:
            # hinter dem letzten Element in der Zeile?
            n = self.count()
            for i in range(n):
                r = self.visualItemRect(self.item(i))
                if r.top() <= pos.y() <= r.bottom() and pos.x() < r.left():
                    return i
            return n
        r = self.visualItemRect(it)
        row = self.row(it)
        return row if pos.x() < r.center().x() else row + 1

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasFormat(MIME) or md.hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        md = e.mimeData()
        if md.hasFormat(MIME) or md.hasUrls():
            self._drop_at = self._target(e.position().toPoint())
            self.viewport().update()
            e.acceptProposedAction()
            # am Rand automatisch scrollen
            y = e.position().y()
            sb = self.verticalScrollBar()
            if y < 30:
                sb.setValue(sb.value() - 20)
            elif y > self.viewport().height() - 30:
                sb.setValue(sb.value() + 20)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._drop_at = None
        self.viewport().update()

    def dropEvent(self, e):
        md = e.mimeData()
        t = self._target(e.position().toPoint())
        self._drop_at = None
        self.viewport().update()
        if md.hasFormat(MIME):
            uids = [int(x) for x in bytes(md.data(MIME)).decode().split(",") if x]
            e.setDropAction(Qt.IgnoreAction)        # Liste baut das Hauptfenster neu auf
            e.accept()
            self.moved.emit(uids, t)
        elif md.hasUrls():
            files = [u.toLocalFile() for u in md.urls()
                     if _openable(u.toLocalFile())]
            e.acceptProposedAction()
            if files:
                self.files_dropped.emit(files, t)
        else:
            e.ignore()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._drop_at is None:
            return
        n = self.count()
        if n == 0:
            return
        if self._drop_at < n:
            r = self.visualItemRect(self.item(self._drop_at))
            x = r.left()
        else:
            r = self.visualItemRect(self.item(n - 1))
            x = r.right()
        p = QPainter(self.viewport())
        p.setPen(QPen(self.palette().color(QPalette.Highlight), 4))
        p.drawLine(x, r.top() + 4, x, r.bottom() - 4)
        p.end()


def _open_ext():
    from .svgdoc import OPEN_EXT
    return OPEN_EXT


def _openable(path):
    from .svgdoc import is_openable
    return is_openable(path)
