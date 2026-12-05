"""Панель «Дальше»: выезжает справа, строки перетаскиваются."""
import os
import threading

from PySide6.QtCore import (QEasingCurve, QPoint, QRectF, QSize, Qt, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QImage, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from ..parts import font
from ..playlist import clock
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T
from . import tags
from .stage import alpha, chip, made_art

WIDE = 300


class Row(QStyledItemDelegate):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, *_):
        return QSize(240, 54)

    def paint(self, p, option, index):
        p.save()
        p.setRenderHints(p.RenderHint.Antialiasing | p.RenderHint.SmoothPixmapTransform
                         | p.RenderHint.TextAntialiasing)
        path = index.data(Qt.UserRole)
        title, artist, length, art = self.panel.info(path)
        box = QRectF(option.rect).adjusted(0, 1, -2, -1)
        p.setPen(Qt.NoPen)
        if path == self.panel.playing:
            p.setBrush(alpha("ac", 36))
            p.drawRoundedRect(box, 14, 14)
        elif option.state & QStyle.State_MouseOver:
            p.setBrush(alpha("fg", 14))
            p.drawRoundedRect(box, 14, 14)
        spot = QRectF(box.left() + 8, box.top() + 6, 40, 40)
        shape = QPainterPath()
        shape.addRoundedRect(spot, 9, 9)
        p.save()
        p.setClipPath(shape)
        p.drawImage(spot, art)
        p.restore()
        left = spot.right() + 11
        room = box.right() - left - 50
        p.setFont(font(11))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(left, box.top() + 8, room, 18), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(title, Qt.ElideRight, round(room)))
        p.setFont(font(10, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(left, box.top() + 27, room, 16), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(artist, Qt.ElideRight, round(room)))
        if length:
            p.drawText(QRectF(box.right() - 48, box.top(), 40, box.height()),
                       Qt.AlignRight | Qt.AlignVCenter, clock(length))
        p.restore()


class List(QListWidget):
    dropped = Signal(list)
    reordered = Signal()
    removed = Signal(int)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            return event.acceptProposedAction()
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            return event.acceptProposedAction()
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return self.dropped.emit([u.toLocalFile() for u in event.mimeData().urls()
                                      if u.isLocalFile()])
        super().dropEvent(event)
        self.reordered.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.currentRow() >= 0:
            return self.removed.emit(self.currentRow())
        event.ignore()


class QueuePanel(QWidget):
    chosen = Signal(str)
    learned = Signal(str, object)

    def __init__(self, parent, shuffle, save, add, open_list):
        super().__init__(parent)
        self.playing, self.known, self.waiting, self.open = None, {}, [], False
        self.setAcceptDrops(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 14, 12, 12)
        box.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(6, 0, 0, 0)
        name = QLabel("Дальше")
        name.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 12px; font-weight: 800; "
                           f"background: transparent;")
        head.addWidget(name)
        head.addStretch()
        head.addWidget(chip("Перемешать", shuffle))
        head.addWidget(chip("Сохранить", save))
        box.addLayout(head)
        self.list = List()
        self.list.setItemDelegate(Row(self))
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setMouseTracking(True)
        self.list.setStyleSheet(
            "QListWidget { background: transparent; border: 0; outline: 0; }"
            "QScrollBar:vertical { width: 6px; background: transparent; }"
            f"QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 3px; "
            "min-height: 30px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")
        self.list.itemClicked.connect(lambda item: self.chosen.emit(item.data(Qt.UserRole)))
        box.addWidget(self.list, 1)
        foot = QHBoxLayout()
        foot.addWidget(chip("+ Файлы", add))
        foot.addWidget(chip("Открыть список", open_list))
        foot.addStretch()
        box.addLayout(foot)
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(520)
        self.move_to.setEasingCurve(QEasingCurve.OutQuint)
        self.move_to.valueChanged.connect(self.slide)
        self.move_to.finished.connect(lambda: self.open or self.hide())
        self.share = 0.0
        self.learned.connect(self.got)
        self.hide()

    def fill(self, paths, playing):
        self.playing = playing
        same = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())] == paths
        if not same:
            self.list.clear()
            for path in paths:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, path)
                item.setToolTip(path)
                self.list.addItem(item)
        if playing in paths:
            self.list.scrollToItem(self.list.item(paths.index(playing)))
        self.list.viewport().update()

    def order(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    # --- теги и обложки строк — в фоне, по мере показа ---------------------------
    def info(self, path):
        found = self.known.get(path)
        if found:
            return found
        stem = os.path.splitext(os.path.basename(path))[0]
        blank = (stem, "", 0.0, made_art(stem, 80))
        self.known[path] = blank
        self.waiting.append(path)
        if len(self.waiting) == 1:
            threading.Thread(target=self.learn, daemon=True).start()
        return blank

    def learn(self):
        while self.waiting:
            path = self.waiting[0]
            data = tags.read(path)
            image = QImage()
            if data["cover"]:
                image.loadFromData(data["cover"])
                if not image.isNull():
                    image = image.scaled(80, 80, Qt.KeepAspectRatioByExpanding,
                                         Qt.SmoothTransformation)
                    image = image.copy((image.width() - 80) // 2, (image.height() - 80) // 2, 80, 80)
            try:
                self.learned.emit(path, (data, image))
            except RuntimeError:
                return
            self.waiting.pop(0)

    def got(self, path, found):
        data, image = found
        stem, _, _, art = self.known.get(path) or ("", "", 0, made_art(path, 80))
        self.known[path] = (data["title"] or stem, data["artist"], data["length"],
                            art if image.isNull() else image)
        self.list.viewport().update()

    # --- выезд -------------------------------------------------------------------
    def reveal(self, open_):
        self.open = open_
        if open_:
            self.show()
            self.raise_()
        self.move_to.stop()
        self.move_to.setStartValue(float(self.share))
        self.move_to.setEndValue(1.0 if open_ else 0.0)
        self.move_to.start()

    def slide(self, value):
        self.share = value
        self.place()

    def place(self):
        parent = self.parentWidget()
        self.resize(WIDE, parent.height() - 8)
        self.move(QPoint(round(parent.width() - (WIDE + 12) * self.share), 4))

    def paintEvent(self, _):
        p = painter(self)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(alpha("line", 160), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 24, 24)
