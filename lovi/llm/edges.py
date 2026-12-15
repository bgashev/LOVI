"""Мягкие края разговора: у верха и низа текст размывается и тает, а не обрезается ровной кромкой."""
from PySide6.QtCore import QPointF, QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QGraphicsEffect

DEEP = 64   # высота размытой полосы
SMALL = 7   # во сколько раз ужимаем для размытия


class Edges(QGraphicsEffect):
    """Вешается на viewport() прокрутки. Край размывается, только если за ним есть продолжение."""

    def __init__(self, scroll):
        super().__init__(scroll)
        self.scroll = scroll
        self.bar = scroll.verticalScrollBar()
        self.inside = False
        # пока лента едет, края только тают без размытия (размытие — самая дорогая часть кадра),
        # а как встала — дорисовываем размытие одним кадром
        self.calm = QTimer(self)
        self.calm.setSingleShot(True)
        self.calm.setInterval(140)
        self.calm.timeout.connect(self.update)
        self.bar.valueChanged.connect(self.moved)
        self.bar.rangeChanged.connect(self.touch)

    def moved(self, *_):
        self.calm.start()
        self.update()

    def touch(self, *_):
        self.update()

    def shares(self):
        """(сверху, снизу): 0 — края нет, 1 — размытие в полную силу."""
        value = self.bar.value() - self.bar.minimum()
        left = self.bar.maximum() - self.bar.value()
        return min(1.0, max(0, value) / 40), min(1.0, max(0, left) / 40)

    def draw(self, painter):
        top, bottom = self.shares()
        if self.inside or not (top or bottom):
            return self.drawSource(painter)
        port = self.scroll.viewport()
        wide, high = port.width(), port.height()
        if wide < 1 or high < 1:
            return self.drawSource(painter)
        deep = round(min(float(DEEP), high / 3))
        head, tail = (deep if top else 0), (deep if bottom else 0)
        # середину рисуем напрямую, а в картинку снимаем только две полосы у краёв: снимок всего
        # экрана каждый кадр стоил ~4 мс и не давал прокрутке дотянуть до 144 Гц
        # обрезка кисти drawSource не слушает, поэтому середину рисуем через render с областью
        self.inside = True
        try:
            port.render(painter, QPoint(0, head), QRegion(0, head, wide, high - head - tail))
        finally:
            self.inside = False
        ratio = port.devicePixelRatioF()
        for share, inward, first in ((top, 1, 0), (bottom, -1, high - deep)):
            if not share:
                continue
            band = self.shot(port, QRect(0, first, wide, deep), ratio)
            if band is None:
                continue
            edge = 0.0 if inward > 0 else float(deep)
            area = QRectF(0, 0, wide, deep)
            if self.calm.isActive():
                made = QPainter(band)
                self.mask(made, area, edge, edge + inward * deep, ((0, 1 - share), (1, 1)))
                made.end()
                painter.drawPixmap(QPointF(0, first), band)
                continue
            layer = self.blurred(band, area, ratio)
            made = QPainter(band)
            self.mask(made, area, edge, edge + inward * deep,
                      ((0, 1 - share), (.5, 1 - share * .82), (1, 1)))
            made.end()
            brush = QPainter(layer)
            self.mask(brush, area, edge, edge + inward * deep, ((0, 0), (.4, .85 * share), (1, 0)))
            brush.end()
            made = QPainter(band)
            made.drawPixmap(QPointF(0, 0), layer)
            made.end()
            painter.drawPixmap(QPointF(0, first), band)

    def shot(self, port, area, ratio):
        """Снять кусок ленты без самого эффекта (внутри снимка рисуем как есть)."""
        band = QPixmap(max(1, round(area.width() * ratio)), max(1, round(area.height() * ratio)))
        band.setDevicePixelRatio(ratio)
        band.fill(Qt.transparent)
        self.inside = True
        try:
            port.render(band, QPoint(), QRegion(area))
        finally:
            self.inside = False
        return band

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
