"""Мягкие края разговора: у верха и низа текст размывается и тает, а не обрезается ровной кромкой."""
from PySide6.QtCore import QPointF, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsEffect

DEEP = 64   # высота размытой полосы
SMALL = 7   # во сколько раз ужимаем для размытия


class Edges(QGraphicsEffect):
    """Вешается на viewport() прокрутки. Край размывается, только если за ним есть продолжение."""

    def __init__(self, scroll):
        super().__init__(scroll)
        self.bar = scroll.verticalScrollBar()
        self.bar.valueChanged.connect(lambda _: self.update())
        self.bar.rangeChanged.connect(lambda *_: self.update())

    def shares(self):
        """(сверху, снизу): 0 — края нет, 1 — размытие в полную силу."""
        value = self.bar.value() - self.bar.minimum()
        left = self.bar.maximum() - self.bar.value()
        return min(1.0, max(0, value) / 40), min(1.0, max(0, left) / 40)

    def draw(self, painter):
        top, bottom = self.shares()
        if not (top or bottom):
            return self.drawSource(painter)
        offset = QPoint()
        sharp = self.sourcePixmap(Qt.LogicalCoordinates, offset)
        if sharp.isNull():
            return
        ratio = sharp.devicePixelRatio()
        wide, high = sharp.width() / ratio, sharp.height() / ratio
        deep = min(float(DEEP), high / 3)
        # середину отдаём как есть, а переписываем только две полосы у краёв: копировать каждый
        # кадр весь экран ради них — это и были «25 кадров в секунду» на прокрутке
        tall = sharp.height()
        cut = round(deep * ratio)
        head, tail = (cut if top else 0), (cut if bottom else 0)
        painter.drawPixmap(QRectF(offset.x(), offset.y() + head / ratio, wide, (tall - head - tail) / ratio),
                           sharp, QRectF(0, head, sharp.width(), tall - head - tail))
        for share, inward, first in ((top, 1, 0), (bottom, -1, tall - cut)):
            if not share:
                continue
            area = QRectF(0, first / ratio, wide, cut / ratio)
            band = sharp.copy(0, first, sharp.width(), cut)
            band.setDevicePixelRatio(ratio)
            edge = 0.0 if inward > 0 else area.height()
            made = QPainter(band)
            self.mask(made, QRectF(0, 0, wide, area.height()), edge, edge + inward * deep,
                      ((0, 1 - share), (.5, 1 - share * .82), (1, 1)))
            made.end()
            layer = self.blurred(sharp, area, ratio)
            brush = QPainter(layer)
            self.mask(brush, QRectF(0, 0, wide, area.height()), edge, edge + inward * deep,
                      ((0, 0), (.4, .85 * share), (1, 0)))
            brush.end()
            made = QPainter(band)
            made.drawPixmap(QPointF(0, 0), layer)
            made.end()
            painter.drawPixmap(QPointF(offset.x(), offset.y() + area.top()), band)

    @staticmethod
    def mask(painter, area, start, stop, stops):
        """Умножить прозрачность в area на градиент от края внутрь."""
        shade = QLinearGradient(0, start, 0, stop)
        for at, alpha in stops:
            shade.setColorAt(at, QColor(0, 0, 0, round(255 * alpha)))
        painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        painter.fillRect(area, shade)

    @staticmethod
    def blurred(sharp, area, ratio):
        part = sharp.copy(QRect(round(area.left() * ratio), round(area.top() * ratio),
                                round(area.width() * ratio), round(area.height() * ratio)))
        small = part.scaled(max(1, part.width() // SMALL), max(1, part.height() // SMALL),
                            Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        soft = small.scaled(part.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        soft.setDevicePixelRatio(ratio)
        return soft
