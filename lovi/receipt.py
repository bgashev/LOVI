"""«Квитанция»: экран скачанного файла. Карточка с итогом и крупные плитки действий."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

from .island import glyph
from .parts import font
from .typeface import display
from .widgets import T, animate

HEAVY = 100 * 1048576  # с этого веса «Сжать» предлагается настойчиво
LINES = {
    "play": [[(8, 5), (19, 12), (8, 19), (8, 5)]],
    "folder": [[(3, 8), (3, 18), (21, 18), (21, 8), (12, 8), (10, 5), (4, 5), (3, 8)]],
    "plus": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    "check": [[(5, 13), (10, 18), (19, 7)]],
}


def weight_parts(size):
    """(число, единица) для крупного веса."""
    if size >= 1073741824:
        return f"{size / 1073741824:.1f}".replace(".", ","), "ГБ"
    if size >= 1048576:
        value = size / 1048576
        return (f"{value:.1f}".replace(".", ",") if value < 10 else f"{value:.0f}"), "МБ"
    return f"{max(size // 1024, 1)}", "КБ"


def draw_icon(p, kind, center, size, color):
    if kind in ("pack", "down"):
        return glyph(p, kind, center, size, color, 2.1)
    p.save()
    p.translate(center)
    p.scale(size / 24, size / 24)
    p.translate(-12, -12)
    p.setPen(QPen(color, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(color if kind == "play" else Qt.NoBrush)
    for line in LINES[kind]:
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(*point)
        p.drawPath(path)
    p.restore()


def _elide(p, text, width):
    return QFontMetricsF(p.font()).elidedText(text, Qt.ElideRight, width)


class Tile(QAbstractButton):
    """Плитка действия. kind: main — зелёная, soft, hot — оранжевая, line — одна рамка."""

    def __init__(self, parent, icon, title, note="", kind="soft"):
        super().__init__(parent)
        self.icon_name, self.note, self.kind = icon, note, kind
        self.setText(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.t, self.home = 1.0, 0.0
        self.keyed = False
        self.pulse = QTimer(self)  # столбики «лишнего веса» покачиваются
        self.pulse.timeout.connect(self.update)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def showEvent(self, event):
        if self.kind == "hot":
            self.pulse.start(50)
        super().showEvent(event)

    def hideEvent(self, event):
        self.pulse.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.t)
        hover = self.underMouse() and self.isEnabled()
        lift = (1 - self.t) * 16 + (0 if hover else 2)
        rect = QRectF(1, lift, self.width() - 2, self.height() - 3)
        flat = rect.height() < 64
        radius = rect.height() / 2 if flat else 28
        fill = {"main": "ok", "soft": "soft", "hot": "ac", "line": None}[self.kind]
        ink = QColor({"main": T["bg"], "hot": T["on"]}.get(self.kind, T["fg"]))
        if self.kind == "main":
            ink = QColor("#FFFFFF" if QColor(T["bg"]).lightness() > 128 else "#07251A")
        if hover:
            fill, ink = "fg", QColor(T["bg"])
        p.setPen(Qt.NoPen if fill else QPen(QColor(T["line"]), 1.4))
        p.setBrush(QColor(T[fill]) if fill else Qt.NoBrush)
        p.drawRoundedRect(rect, radius, radius)
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["fg"]), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), radius - 2, radius - 2)
        if flat:  # значок и подпись в строку по центру
            p.setFont(font(15))
            wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
            x = rect.center().x() - (wide + 28) / 2
            draw_icon(p, self.icon_name, QPointF(x + 9, rect.center().y()), 18, ink)
            p.setPen(ink)
            p.drawText(QRectF(x + 28, rect.top(), wide + 4, rect.height()), Qt.AlignVCenter,
                       self.text())
            return
        inner = rect.adjusted(20, 16, -16, -14)
        icon = min(28.0, inner.height() * .34)
        draw_icon(p, self.icon_name, QPointF(inner.left() + icon / 2, inner.top() + icon / 2),
                  icon, ink)
        p.setPen(ink)
        p.setFont(font(17))
        base = inner.bottom() - (18 if self.note else 2)
        p.drawText(QPointF(inner.left(), base), _elide(p, self.text(), inner.width()))
        if self.note:
            p.setOpacity(self.t * .72)
            p.setFont(font(12, False))
            p.drawText(QPointF(inner.left(), inner.bottom()), _elide(p, self.note, inner.width()))
        if self.kind == "hot":  # «лишний вес» столбиками
            p.setOpacity(self.t)
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            for i, high in enumerate((28, 23, 18, 13, 9)):
                high *= .78 + .22 * math.sin(time.monotonic() * 4.2 - i * .8)
                p.drawRoundedRect(QRectF(rect.right() - 72 + i * 11, inner.top() + 30 - high,
                                         6, high), 3, 3)


class Receipt(QWidget):
    open_ = Signal()
    folder = Signal()
    squeeze = Signal()
    new = Signal()
    other = Signal()
    guessed = Signal(object, int)  # (набор файлов, примерный вес после сжатия)

    def __init__(self, parent):
        super().__init__(parent)
        self.title = self.meta = self.where = ""
        self.size_, self.thumb, self.key = 0, QPixmap(), None
        self.t, self.anim = 1.0, None
        self.open_tile = Tile(self, "play", "Открыть", "посмотреть файл", "main")
        self.folder_tile = Tile(self, "folder", "В папке", "показать, где лежит")
        self.zip_tile = Tile(self, "pack", "Сжать", "открыть в компрессоре")
        self.other_tile = Tile(self, "down", "Другое качество", kind="line")
        self.new_tile = Tile(self, "plus", "Новая ссылка", kind="line")
        for tile, signal in ((self.open_tile, self.open_), (self.folder_tile, self.folder),
                             (self.zip_tile, self.squeeze), (self.new_tile, self.new),
                             (self.other_tile, self.other)):
            tile.clicked.connect(signal.emit)
        self.can_zip = False
        self.hide()

    def show_file(self, key, title, meta, where, size, thumb, can_zip):
        """Показывает итог; тот же самый файл заново не «въезжает»."""
        fresh = key != self.key or self.isHidden()
        self.key, self.title, self.meta, self.where = key, title, meta, where
        self.size_, self.thumb, self.can_zip = size, thumb, can_zip
        self.zip_tile.setVisible(can_zip)
        if fresh:
            heavy = size >= HEAVY
            self.zip_tile.kind = "hot" if heavy else "soft"
            self.zip_tile.setText("Тяжеловат? Сжать" if heavy else "Сжать")
            self.zip_tile.note = "открыть в компрессоре"
        self.show()
        self.raise_()
        if self.zip_tile.kind == "hot" and can_zip:
            self.zip_tile.pulse.start(50)
        else:
            self.zip_tile.pulse.stop()
        self.arrange()
        if fresh:
            self.enter()
        self.update()
        return fresh

    def estimate(self, key, size):
        if key == self.key and 0 < size < self.size_ * .85:
            number, unit = weight_parts(size)
            self.zip_tile.note = f"примерно до {number} {unit}, оригинал останется"
            self.zip_tile.update()

    def enter(self):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:  # прошлая уже доиграла и удалена
                pass
        self.step(0.0)
        self.anim = animate(self, 0.0, 1.0, 760, self.step, QEasingCurve.Linear)

    def step(self, value):
        self.t = value
        order = (self.open_tile, self.folder_tile, self.zip_tile, self.other_tile, self.new_tile)
        for i, tile in enumerate(order):
            k = min(max((value - .12 - i * .08) / .5, 0.0), 1.0)
            k -= 1
            tile.t = min(max(1 + 2.2 * k * k * k + 1.2 * k * k, 0.0), 1.0)
            tile.update()
        self.update()

    def card(self):
        height = min(180.0, max(150.0, self.height() * .36))
        return QRectF(1, 0, self.width() - 2, height)

    def arrange(self):
        card = self.card()
        gap, low = 12, 52
        top = card.bottom() + gap
        rows = 2 if self.can_zip else 1
        room = self.height() - top - low - gap * rows
        high = int(min(112 if rows == 2 else 150, room / rows))
        half = (self.width() - gap) // 2
        y = int(top)
        self.open_tile.setGeometry(0, y, half, high)
        self.folder_tile.setGeometry(half + gap, y, self.width() - half - gap, high)
        y += high + gap
        if self.can_zip:
            self.zip_tile.setGeometry(0, y, self.width(), high)
            y += high + gap
        self.other_tile.setGeometry(0, y, half, low)
        self.new_tile.setGeometry(half + gap, y, self.width() - half - gap, low)

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        k = min(self.t / .45, 1.0)
        k = 1 - (1 - k) ** 3
        p.setOpacity(k)
        card = self.card().translated(0, 16 * (1 - k))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 30, 30)
        inner = card.adjusted(22, 18, -22, -16)
        thumb = QRectF(inner.left(), inner.top(), 82, 52)
        shape = QPainterPath()
        shape.addRoundedRect(thumb, 13, 13)
        p.fillPath(shape, QColor(T["soft"]))
        if not self.thumb.isNull():
            p.save()
            p.setClipPath(shape)
            scale = max(thumb.width() / self.thumb.width(), thumb.height() / self.thumb.height())
            wide, high = thumb.width() / scale, thumb.height() / scale
            p.drawPixmap(thumb, self.thumb, QRectF((self.thumb.width() - wide) / 2,
                                                   (self.thumb.height() - high) / 2, wide, high))
            p.restore()
        x = thumb.right() + 14
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QPointF(x, thumb.top() + 22), _elide(p, self.title, inner.right() - x))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(x, thumb.top() + 42), _elide(p, self.meta, inner.right() - x))
        p.drawText(QPointF(inner.left(), inner.bottom()), _elide(p, self.where, inner.width()))
        base = inner.bottom() - 28
        number, unit = weight_parts(self.size_)
        big = display(min(46, int(card.height() * .26)))
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(inner.left(), base), number)
        wide = QFontMetricsF(big).horizontalAdvance(number)
        p.setFont(font(17))
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(inner.left() + wide + 9, base), unit)
        p.setFont(font(13))
        word = QFontMetricsF(p.font()).horizontalAdvance("Скачано")
        pill = QRectF(inner.right() - word - 46, base - 27, word + 46, 32)
        pop = min(max((self.t - .35) / .4, 0.0), 1.0)
        p.save()
        p.translate(pill.center())
        grow = .6 + .4 * pop + .12 * 4 * pop * (1 - pop)
        p.scale(grow, grow)
        p.translate(-pill.center())
        p.setOpacity(pop)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ok"]))
        p.drawRoundedRect(pill, 16, 16)
        ink = QColor("#FFFFFF" if QColor(T["bg"]).lightness() > 128 else "#07251A")
        draw_icon(p, "check", QPointF(pill.left() + 19, pill.center().y()), 15, ink)
        p.setPen(ink)
        p.drawText(pill.adjusted(32, 0, 0, 0), Qt.AlignVCenter, "Скачано")
        p.restore()
