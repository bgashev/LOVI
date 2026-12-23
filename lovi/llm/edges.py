"""Мягкие края разговора: у верха и низа текст размывается и тает, а не обрезается ровной кромкой."""
from PySide6.QtCore import QPointF, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QGraphicsEffect

DEEP = 64   # высота размытой полосы


class Edges(QGraphicsEffect):
    """Вешается на viewport() прокрутки. Край размывается, только если за ним есть продолжение."""

    def __init__(self, scroll):
        super().__init__(scroll)
        self.scroll = scroll
        self.bar = scroll.verticalScrollBar()
        self.inside = False
        self.bar.valueChanged.connect(self.touch)
        self.bar.rangeChanged.connect(self.touch)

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
            # размытие нарастает к краю ступенями и считается в каждом кадре, и на ходу тоже:
            # иначе оно «щёлкает» после остановки
            soft, deeper = self.blurred(band)
            # в каждой точке доли трёх слоёв в сумме не больше единицы, иначе край белеет
            at = (0, .25, .5, .75, 1)
            for layer, part, rest in ((band, (0, 0, .25, .75, 1), 1.0),
                                      (soft, (0, .2, .45, .2, 0), 0.0),
                                      (deeper, (.25, .35, .1, 0, 0), 0.0)):
                stops = [(x, rest + (w - rest) * share) for x, w in zip(at, part)]
                made = QPainter(layer)
                self.mask(made, area, edge, edge + inward * deep, stops)
                made.end()
            made = QPainter(band)
            made.setCompositionMode(QPainter.CompositionMode_Plus)
            made.drawPixmap(QPointF(0, 0), soft)
            made.drawPixmap(QPointF(0, 0), deeper)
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
    def blurred(sharp):
        """Две силы размытия. Ужимаем всегда вдвое за шаг и так же растягиваем обратно: один
        большой скачок давал двоящиеся буквы и квадраты."""
        sizes = [sharp.size()]
        step, made = sharp, []
        for _ in range(3):
            step = step.scaled(max(1, step.width() // 2), max(1, step.height() // 2),
                               Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            sizes.append(step.size())
        for depth in (2, 3):
            soft = step if depth == 3 else step.scaled(
                sizes[2], Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            for size in reversed(sizes[:depth]):
                soft = soft.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            soft.setDevicePixelRatio(sharp.devicePixelRatio())
            made.append(soft)
        return made
