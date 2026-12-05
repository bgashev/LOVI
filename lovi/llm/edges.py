"""Мягкие края разговора: у верха и низа текст размывается и тает, а не обрезается ровной кромкой."""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt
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
        whole = QPixmap(sharp.size())
        whole.setDevicePixelRatio(ratio)
        whole.fill(Qt.transparent)
        bands = [(share, edge, inward) for share, edge, inward in
                 ((top, 0.0, 1), (bottom, high, -1)) if share]
        made = QPainter(whole)
        made.drawPixmap(0, 0, sharp)
        for share, edge, inward in bands:
            area = QRectF(0, edge if inward > 0 else edge - deep, wide, deep)
            self.mask(made, area, edge, edge + inward * deep,
                      ((0, 1 - share), (.5, 1 - share * .82), (1, 1)))
        made.end()
        for share, edge, inward in bands:
            area = QRectF(0, edge if inward > 0 else edge - deep, wide, deep)
            layer = self.blurred(sharp, area, ratio)
            brush = QPainter(layer)
            self.mask(brush, QRectF(0, 0, wide, deep), edge - area.top(), edge - area.top() + inward * deep,
                      ((0, 0), (.4, .85 * share), (1, 0)))
            brush.end()
            made = QPainter(whole)
            made.drawPixmap(area.topLeft(), layer)
            made.end()
        painter.drawPixmap(offset, whole)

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
