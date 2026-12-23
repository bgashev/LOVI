"""Загрузчик в стиле эталона: качество строками, полоса настройки и общая капсула действий."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen)
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from .parts import font
from .widgets import T, raised

ROW, GAP = 56, 8


def card(p, rect, radius):
    """Подложка с мягкой тенью без рамки."""
    p.setPen(Qt.NoPen)
    for grow, alpha in ((6, 5), (4, 7), (2, 9)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(rect.adjusted(-grow, -grow + 3, grow, grow + 3), radius + grow, radius + grow)
    p.setBrush(QColor(T["card"]))
    p.drawRoundedRect(rect, radius, radius)


class Levels(QWidget):
    """Выбор строками: «ступеньки», название и вес. Клик, колесо, стрелки."""
    changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName("Качество")
        self.names, self.sizes, self.notes, self.ranks = [], [], [], []
        self.index, self.hover = 0, -1
        self.done = self.busy = self.compact = self.keyed = False
        self.level, self.appear = 0.0, 1.0

    def set_levels(self, names, index, sizes=None):
        self.names, self.index, self.level = list(names), index, 1.0
        if sizes is not None:
            self.sizes = list(sizes)
        self.setAccessibleDescription(self.names[index])
        self.setMinimumHeight(self.rows() * 38 + (self.rows() - 1) * 6)
        self.setMaximumHeight(self.rows() * ROW + (self.rows() - 1) * GAP)
        self.update()

    def columns(self):
        return 1 if len(self.names) <= 5 else 2

    def rows(self):
        return max(1, -(-len(self.names) // self.columns()))

    def cell(self, i):
        columns, rows = self.columns(), self.rows()
        high = min(ROW, (self.height() - GAP * (rows - 1)) / rows)
        wide = (self.width() - GAP * (columns - 1)) / columns
        column, row = i // rows, i % rows
        return QRectF(column * (wide + GAP), row * (high + GAP), wide, high)

    def at(self, point):
        return next((i for i in range(len(self.names)) if self.cell(i).contains(point)), -1)

    def pick(self, index):
        index = max(0, min(len(self.names) - 1, index))
        if index != self.index:
            self.set_levels(self.names, index)
            self.changed.emit(index)

    def mousePressEvent(self, event):
        spot = self.at(event.position())
        if spot >= 0:
            self.pick(spot)

    def mouseMoveEvent(self, event):
        spot = self.at(event.position())
        if spot != self.hover:
            self.hover = spot
            self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.pick(self.index + (-1 if delta > 0 else 1))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.pick(self.index + (-1 if event.key() == Qt.Key_Up else 1))
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def rank(self, i):
        if i < len(self.ranks):
            return self.ranks[i]
        return 3 - i * 3 // max(1, len(self.names))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for i, name in enumerate(self.names):
            on = i == self.index
            rect = self.cell(i).adjusted(1, 1, -1, -1)
            shown = max(0.0, min(1.0, self.appear * 1.5 - i * .08))
            p.setOpacity(shown)
            rect.translate(14 * (1 - shown), 0)
            p.setPen(QPen(QColor(T["ok" if self.done else "ac"]), 2) if on else Qt.NoPen)
            back = QColor(T["card"])
            if i == self.hover and not on:
                back = QColor(T["soft"])
            p.setBrush(back)
            p.drawRoundedRect(rect, min(18, rect.height() / 2.6), min(18, rect.height() / 2.6))
            p.setPen(Qt.NoPen)
            for bar, high in enumerate((8, 13, 18)):
                p.setBrush(QColor(T["ac"] if bar < self.rank(i) else T["soft"]))
                p.drawRoundedRect(QRectF(rect.x() + 16 + bar * 7, rect.center().y() + 9 - high,
                                         5, high), 2, 2)
            extra = self.sizes[i] if i < len(self.sizes) and self.sizes[i] else ""
            note = self.notes[i] if i < len(self.notes) else ""
            small = " · ".join(x for x in (note, extra) if x)
            left = rect.x() + 50
            room = rect.right() - left - 10
            stacked = rect.height() >= 46 and small
            face = font(14)
            p.setFont(face)
            p.setPen(QColor(T["fg"]))
            title = p.fontMetrics().elidedText(name, Qt.ElideRight, int(room))
            if stacked:
                p.drawText(QRectF(left, rect.center().y() - 18, room, 18),
                           Qt.AlignLeft | Qt.AlignVCenter, title)
            else:
                p.drawText(QRectF(left, rect.y(), room, rect.height()),
                           Qt.AlignLeft | Qt.AlignVCenter, title)
            if not small:
                continue
            taken = QFontMetricsF(face).horizontalAdvance(title) + 10
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            if stacked:
                p.drawText(QRectF(left, rect.center().y() + 1, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                           p.fontMetrics().elidedText(small, Qt.ElideRight, int(room)))
            else:
                p.drawText(QRectF(left + taken, rect.y(), max(0.0, room - taken), rect.height()),
                           Qt.AlignRight | Qt.AlignVCenter, extra or note)
        if self.hasFocus() and self.keyed and self.names:
            p.setOpacity(1)
            p.setPen(QPen(QColor(T["fg"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(self.cell(self.index).adjusted(3, 3, -3, -3), 14, 14)


class Choice(QWidget):
    """Полоса настройки: подпись слева, варианты капсулой справа (формат файла или битрейт)."""
    changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Битрейт или формат")
        self.names, self.notes, self.index, self.title = [], [], 0, "Формат"
        self.most = 62.0  # шире этого вариант не растягиваем
        self.shown, self.level = 0.0, 0.0
        self.done = self.busy = self.compact = False
        self.hide()

    def set_levels(self, names, index, sizes=None):
        self.names, self.index, self.level = list(names), index, 1.0
        self.setAccessibleDescription(self.names[index])
        self.update()

    def reveal(self, on):
        self.shown = float(on)
        self.setVisible(on)

    def drop(self):
        self.reveal(False)

    def cells(self):
        if not self.names:
            return []
        label = QFontMetricsF(font(14)).horizontalAdvance(self.title) + 40
        wide = min(self.most, (self.width() - label - 10) / len(self.names))
        left = self.width() - 10 - wide * len(self.names)
        return [QRectF(left + wide * i, 10, wide, 34) for i in range(len(self.names))]

    def pick(self, index):
        index = max(0, min(len(self.names) - 1, index))
        if index != self.index:
            self.set_levels(self.names, index)
            self.changed.emit(index)

    def mousePressEvent(self, event):
        for i, cell in enumerate(self.cells()):
            if cell.contains(event.position()):
                self.pick(i)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.pick(self.index + (-1 if delta > 0 else 1))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.pick(self.index + (-1 if event.key() == Qt.Key_Left else 1))
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        cells = self.cells()
        if not cells:
            return
        note = self.notes[self.index] if self.index < len(self.notes) else ""
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        room = cells[0].x() - 20
        p.drawText(QRectF(14, 8 if note else 0, room, 20 if note else self.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, self.title)
        if note:
            p.setFont(font(10, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(14, 28, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(note, Qt.ElideRight, int(room)))
        track = cells[0].united(cells[-1]).adjusted(-3, -1, 3, 1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 14, 14)
        p.setBrush(raised())
        p.drawRoundedRect(cells[self.index].adjusted(1, 2, -1, -2), 12, 12)
        for i, (cell, name) in enumerate(zip(cells, self.names)):
            p.setFont(font(12, i == self.index))
            p.setPen(QColor(T["fg" if i == self.index else "mu"]))
            p.drawText(cell, Qt.AlignCenter, name)


class Capsule(QWidget):
    """Общая подложка кнопок: смысловые группы разделяет тонкая черта."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setFixedHeight(68)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(18, 8, 18, 12)
        self.row.setSpacing(4)
        self.cuts = []

    def add(self, *items):
        for item in items:
            self.row.addWidget(item)

    def divider(self):
        cut = QWidget()
        cut.setFixedSize(13, 24)
        self.row.addWidget(cut)
        self.cuts.append(cut)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(10, 1, -10, -7)
        card(p, rect, rect.height() / 2)
        p.setPen(QPen(QColor(T["line"]), 1))
        for cut in self.cuts:
            x = cut.geometry().center().x() + .5
            p.drawLine(QPointF(x, rect.center().y() - 11), QPointF(x, rect.center().y() + 11))


_folders = {}


def folder(lift, dark):
    """Папка с матовым стеклом, как на главном экране: стрелка выглядывает, за стеклом коралловый шар.

    Картинка 200×200 (в двойном размере). lift 0..1: насколько выехала стрелка."""
    step = round(max(-.2, min(lift, 1.4)) * 80)  # крупный шаг выглядел как 1 кадр в секунду
    key = (step, dark, T["bg"], T["soft"], T["ac"])
    if key in _folders:
        return _folders[key]
    from .accent import shades
    from .home import mix, obj_colour, renderer, things
    from .mosaic import soft_copy

    def canvas():
        image = QImage(400, 400, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(2, 2)
        return image, p

    behind, p = canvas()
    p.setPen(Qt.NoPen)
    p.setBrush(mix(T["soft"], T["mu"], .18))
    p.drawRoundedRect(QRectF(22, 42, 74, 34), 14, 14)
    p.drawRoundedRect(QRectF(22, 58, 156, 112), 20, 20)
    p.drawRect(QRectF(22, 56, 20, 22))  # левая грань без стыка ушка с корпусом
    p.setBrush(QColor(shades()[0]))
    p.drawEllipse(QRectF(112, 84, 56, 56))
    paper = "#e9e4db" if dark else "#ece6dc"
    renderer(things(obj_colour(), paper, T["card"])["loader"], "48 48").render(
        p, QRectF(54, 30 - 22 * step / 80, 92, 92))
    p.end()

    pane = QPainterPath()
    pane.addRoundedRect(QRectF(22, 94, 156, 80), 20, 20)
    image, p = canvas()
    p.setPen(Qt.NoPen)
    for grow, alpha in ((9, 6), (5, 9), (2, 12)):  # тень под папкой
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(QRectF(22, 94, 156, 80).adjusted(-grow, -grow + 7, grow, grow + 7),
                          20 + grow, 20 + grow)
    p.drawImage(QRectF(0, 0, 200, 200), behind)
    p.save()
    p.setClipPath(pane)
    base = QImage(behind.size(), QImage.Format_RGB32)
    base.fill(QColor(T["bg"]))
    q = QPainter(base)
    q.drawImage(0, 0, behind)
    q.end()
    p.drawImage(QRectF(0, 0, 200, 200), soft_copy(base, 11))
    tint = QColor(T["soft"])
    tint.setAlpha(150)
    p.fillRect(QRectF(22, 94, 156, 80), tint)
    p.restore()
    rim = QLinearGradient(0, 94, 0, 174)
    rim.setColorAt(0, QColor(255, 255, 255, 60 if dark else 235))
    rim.setColorAt(1, QColor(255, 255, 255, 14 if dark else 80))
    p.setPen(QPen(rim, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawPath(pane)
    p.end()
    if len(_folders) > 100:
        _folders.clear()
    _folders[key] = image
    return image


class Chips(QWidget):
    """Тихие метки под полем ссылки: откуда умеем качать."""

    def __init__(self, names):
        super().__init__()
        self.names = names
        self.setFixedHeight(36)

    def set_names(self, names):
        self.names = names
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(11))
        names = [n.upper() for n in self.names]
        wide = [p.fontMetrics().horizontalAdvance(n) + 22 for n in names]
        x = (self.width() - sum(wide) - 6 * (len(wide) - 1)) / 2
        for name, w in zip(names, wide):
            pill = QRectF(x, 8, w, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(pill, 12, 12)
            p.setPen(QColor(T["mu"]))
            p.drawText(pill, Qt.AlignCenter, name)
            x += w + 6
