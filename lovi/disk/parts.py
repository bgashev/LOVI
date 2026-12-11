"""Детали «LOVI Памяти» в стиле эталона: плитки, значки, набор на удаление, стартовый экран."""
import os

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QFrame, QScrollArea, QToolTip, QTreeWidget,
                               QVBoxLayout, QWidget)

from .. import cutoutparts, voiceparts
from ..cutoutparts import face, icon
from ..toolparts import painter
from ..voiceparts import badge, fill, flat
from ..widgets import T
from . import scan

SHADES = (1.0, .8, .62, .48, .36, .27, .19, .13)
NEW = {
    "d_video": '<rect x="3.5" y="6" width="12.5" height="12" rx="3"/><path d="M16 11l4.5-3v8L16 13"/>',
    "d_audio": '<path d="M9 17V6l10-2v11"/><circle cx="6.5" cy="17" r="2.5"/><circle cx="16.5" cy="15" r="2.5"/>',
    "d_docs": '<path d="M7 3.5h7l4 4V20.5H7zM14 3.5v4h4M10 12h5M10 15.5h5"/>',
    "d_apps": '<rect x="4" y="4" width="7" height="7" rx="2"/><rect x="13" y="4" width="7" height="7" rx="2"/><rect x="4" y="13" width="7" height="7" rx="2"/><rect x="13" y="13" width="7" height="7" rx="2"/>',
    "d_load": '<path d="M12 4v11M7.5 11l4.5 4.5L16.5 11M5 20h14"/>',
    "d_more": '<path d="M6 12h.01M12 12h.01M18 12h.01"/>',
    "d_disk": '<rect x="3.5" y="5" width="17" height="14" rx="3.5"/><path d="M7 15h.01M11 15h6"/>',
    "d_report": '<path d="M7 3.5h7l4 4V20.5H7zM14 3.5v4h4M10 12h5M10 15.5h5"/>',
    "d_trash": '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 12.5h8L17 7"/>',
}
KIND_GLYPH = {"video": "d_video", "photo": "photo", "design": "brush", "audio": "d_audio",
              "docs": "d_docs", "archive": "zip", "apps": "d_apps", "other": "d_more"}
for _name, _path in NEW.items():
    cutoutparts.ICONS.setdefault(_name, _path)
for _name in (*NEW, *KIND_GLYPH.values(), "folder"):
    voiceparts.EXTRA.setdefault("cut:" + _name, cutoutparts._sign)


def glyph_of(node):
    if node.folder:
        return "folder"
    return KIND_GLYPH[scan.kind_of(node.name)] if node.real else "d_more"


def picture(glyph):
    return QIcon(QPixmap.fromImage(badge("cut:" + glyph)))


def short(node):
    return os.path.basename(node.name.rstrip("/\\")) or node.name


def shade(rank):
    share = SHADES[rank] if rank < len(SHADES) else .1
    a, b = QColor(T["ac"]), QColor(T["soft"])
    return QColor(*(round(y + (x - y) * share) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))), \
        QColor("#FFFFFF") if share > .55 else QColor(T["fg"])


def elide(p, text, width):
    return QFontMetricsF(p.font()).elidedText(text, Qt.ElideMiddle, width)


class Treemap(QWidget):
    """Матовые плитки: площадь — размер. Щелчок кладёт в набор, двойной — внутрь папки."""
    opened = Signal(object)
    picked = Signal(object)
    reveal = Signal(object)
    menu = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.node, self.cells, self.hover, self.chosen = None, [], None, {}
        self.setMouseTracking(True)

    def show_node(self, node):
        self.node, self.hover = node, None
        self.arrange()
        self.update()

    def arrange(self):
        self.cells = []
        if not self.node:
            return
        items = [c for c in self.node.children if c.size > 0][:80]
        rects = scan.squarify([c.size for c in items], 6, 6, self.width() - 12, self.height() - 12)
        for child, rect in zip(items, rects):
            cell = QRectF(*rect)
            if cell.width() >= 8 and cell.height() >= 8:
                self.cells.append((cell, child))

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        flat(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22)
        dark = QColor(T["bg"]).lightness() < 128
        for rank, (cell, node) in enumerate(self.cells):
            inner = cell.adjusted(3, 3, -3, -3) if min(cell.width(), cell.height()) > 20 else cell.adjusted(1, 1, -1, -1)
            tone, ink = shade(rank)
            if node is self.hover:
                tone = tone.lighter(108)
            radius = min(18, inner.width() / 3, inner.height() / 3)
            shape = QPainterPath()
            shape.addRoundedRect(inner, radius, radius)
            p.fillPath(shape, tone)
            gloss = QLinearGradient(inner.topLeft(), inner.topLeft() + (inner.bottomLeft() - inner.topLeft()) * .5)
            gloss.setColorAt(0, QColor(255, 255, 255, 38 if dark else 60))
            gloss.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillPath(shape, gloss)
            on = id(node) in self.chosen
            p.setPen(QPen(QColor(T["fg"]), 3) if on else QPen(QColor(255, 255, 255, 40 if dark else 140), 1))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
            if inner.width() > 50 and inner.height() > 24:
                box = inner.adjusted(12, 8, -8, -6)
                p.setPen(ink)
                p.setFont(face(13, 700))
                p.drawText(QRectF(box.x(), box.y(), box.width(), 18), Qt.AlignLeft | Qt.AlignVCenter,
                           elide(p, short(node), box.width()))
                if inner.height() > 46:
                    p.setFont(face(12, 400))
                    p.drawText(QRectF(box.x(), box.y() + 18, box.width(), 18),
                               Qt.AlignLeft | Qt.AlignVCenter, scan.human(node.size))
        if not self.cells:
            p.setPen(QColor(T["mu"]))
            p.setFont(face(13, 500))
            p.drawText(self.rect(), Qt.AlignCenter, "Здесь пусто")

    def at(self, point):
        return next((node for cell, node in self.cells if cell.contains(point)), None)

    def mouseMoveEvent(self, event):
        node = self.at(event.position())
        if node is not self.hover:
            self.hover = node
            self.update()
            self.setCursor(Qt.PointingHandCursor if node else Qt.ArrowCursor)
        if node:
            share = node.size / (self.node.size or 1) * 100
            QToolTip.showText(event.globalPosition().toPoint(),
                              f"{node.name}\n{scan.human(node.size)} · {share:.1f}%", self)

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        node = self.at(event.position())
        if not node:
            return
        if event.button() == Qt.RightButton:
            self.menu.emit(node, event.globalPosition().toPoint())
        elif event.button() == Qt.LeftButton and node.real:
            self.picked.emit(node)

    def mouseDoubleClickEvent(self, event):
        node = self.at(event.position())
        if not node or not node.real or event.button() != Qt.LeftButton:
            return
        self.picked.emit(node)  # первый щелчок двойного положил в набор — вынуть обратно
        (self.opened if node.folder else self.reveal).emit(node)


class Tree(QTreeWidget):
    """Список с раскрывающимися папками: своя стрелочка вместо системной."""

    def drawBranches(self, p, rect, index):
        item = self.itemFromIndex(index)
        if item is None or item.childIndicatorPolicy() != item.ChildIndicatorPolicy.ShowIndicator \
                and not item.childCount():
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(rect.right() - 17, rect.center().y() - 7, 15, 15)
        icon(p, "chev" if item.isExpanded() else "right", box, T["mu"])
        p.restore()


class Row(QAbstractButton):
    """Строка правой панели: значок, имя, где лежит, размер."""

    def __init__(self, node, chosen):
        super().__init__()
        self.node, self.chosen = node, chosen
        self.setFixedHeight(48)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(node.path + ("\nЩелчок — убрать из набора" if chosen else "\nЩелчок — в набор"))

    def paintEvent(self, _):
        p = painter(self)
        hot = self.underMouse()
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.chosen else Qt.NoPen)
        p.setBrush(fill() if self.chosen or hot else Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        p.drawImage(QRectF(4, 2.5, 43, 43), badge("cut:" + glyph_of(self.node)))
        p.setFont(face(12, 700))
        size = scan.human(self.node.size)
        side = QFontMetricsF(p.font()).horizontalAdvance(size)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, 0, self.width() - 10, self.height()), Qt.AlignRight | Qt.AlignVCenter, size)
        room = self.width() - 52 - side - 20
        p.setFont(face(13, 500))
        p.drawText(QRectF(52, 7, room, 18), Qt.AlignLeft | Qt.AlignVCenter, elide(p, short(self.node), room))
        p.setFont(face(10, 400))
        p.setPen(QColor(T["mu"]))
        where = self.node.parent.path if self.node.parent else ""
        p.drawText(QRectF(52, 25, room, 16), Qt.AlignLeft | Qt.AlignVCenter, elide(p, where, room))


class Basket(QScrollArea):
    toggled = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")

    def show_nodes(self, nodes, chosen):
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        column.setAlignment(Qt.AlignTop)
        for node in nodes[:200]:
            row = Row(node, id(node) in chosen)
            row.clicked.connect(lambda _=False, node=node: self.toggled.emit(node))
            column.addWidget(row)
        self.setWidget(inner)


class Hero(QWidget):
    """Матовое стекло с диском над коралловым шаром — как на главном экране."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(170, 150)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(9, -2, 152, 152), badge("cut:d_disk"))


class Plate(QAbstractButton):
    """Диск или быстрая папка на стартовом экране."""

    def __init__(self, glyph, title, note="", share=None):
        super().__init__()
        self.glyph, self.title, self.note, self.share = glyph, title, note, share
        self.setText(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)
        if share is None:
            wide = QFontMetricsF(face(13, 500)).horizontalAdvance(title)
            self.setFixedSize(int(wide) + 64, 46)
        else:
            self.setFixedHeight(66)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        radius = 22 if self.share is None else 24
        flat(p, rect, radius)
        if self.underMouse() or self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect, radius, radius)
        p.setPen(QColor(T["fg"]))
        if self.share is None:
            p.drawImage(QRectF(7, 4, 38, 38), badge("cut:" + self.glyph))
            p.setFont(face(13, 500))
            p.drawText(QRectF(48, 0, self.width() - 52, 46), Qt.AlignLeft | Qt.AlignVCenter, self.title)
            return
        p.drawImage(QRectF(10, 7, 52, 52), badge("cut:" + self.glyph))
        wide = self.width() - 90
        p.setFont(face(15, 700))
        p.drawText(QRectF(72, 12, wide, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(face(11, 400))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(72, 12, wide, 22), Qt.AlignRight | Qt.AlignVCenter, self.note)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(72, 43, wide, 8), 4, 4)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(72, 43, max(8, wide * self.share), 8), 4, 4)
