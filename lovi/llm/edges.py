"""Мягкие края разговора: у верха и низа текст размывается и тает, а не обрезается ровной кромкой."""
import math

from PySide6.QtCore import QPointF, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QGraphicsEffect

DEEP = 92   # высота размытой полосы
STOPS = 12  # точек на кривой перехода
# слои размытия: (во сколько раз ужать, ширина Гаусса там) — каждый следующий вдвое-втрое мягче
LEVELS = ((2, 1.1), (4, 1.5), (8, 1.9))


def curve():
    """Доли слоёв от края (0) внутрь (1): [чёткий, мягкий, мягче, совсем мягкий] в каждой точке.

    Сила размытия нарастает к краю плавно, а непрозрачность там же сходит в ноль: ни среза, ни
    призраков букв. В каждой точке доли в сумме равны непрозрачности, поэтому край не белеет."""
    rows = []
    for n in range(STOPS + 1):
        t = n / STOPS
        x = min(1.0, t / .8)
        solid = x * x * (3 - 2 * x)
        level = len(LEVELS) * (1 - t) ** 1.6
        low = min(int(level), len(LEVELS) - 1)
        part = [0.0] * (len(LEVELS) + 1)
        part[low], part[low + 1] = solid * (1 - (level - low)), solid * (level - low)
        rows.append((t, part))
    return rows


CURVE = curve()


class Edges(QGraphicsEffect):
    """Вешается на viewport() прокрутки. Край размывается, только если за ним есть продолжение."""

    def __init__(self, scroll, deep=DEEP):
        super().__init__(scroll)
        self.deep = deep
        self.scroll = scroll
        self.bar = scroll.verticalScrollBar()
        self.inside = False
        self.bar.valueChanged.connect(self.touch)
        self.bar.rangeChanged.connect(self.touch)
        self.touch()

    def touch(self, *_):
        # пока размывать нечего, эффект выключен: включённый, он в снимке страницы (занавес при открытии) рисует
        # содержимое со сдвигом на положение прокрутки, и список при открытии инструмента прыгал
        self.setEnabled(any(self.shares()))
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
        deep = round(min(float(self.deep), high / 3))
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
            # считается в каждом кадре, и на ходу тоже: иначе размытие «щёлкает» после остановки
            layers = [band, *self.blurred(band)]
            for number, layer in enumerate(layers):
                rest = 0.0 if number else 1.0
                made = QPainter(layer)
                self.mask(made, area, edge, edge + inward * deep,
                          [(t, rest + (part[number] - rest) * share) for t, part in CURVE])
                made.end()
            made = QPainter(band)
            made.setCompositionMode(QPainter.CompositionMode_Plus)
            for layer in layers[1:]:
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
    def blurred(sharp):
        """Три силы настоящего размытия по Гауссу. Мягкое считаем на уменьшенной картинке: там те же
        пятна стоят в десятки раз дешевле, а растянутые обратно они неотличимы."""
        made, small, size = [], sharp, 1
        for shrink, sigma in LEVELS:
            while size < shrink:
                small = small.scaled(max(1, (small.width() + 1) // 2), max(1, (small.height() + 1) // 2),
                                     Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                size *= 2
            small = gauss(small, sigma)       # следующий слой мягчит уже смягчённое
            full = small
            while full.width() * 2 < sharp.width():
                full = full.scaled(full.width() * 2, full.height() * 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            full = full.scaled(sharp.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            full.setDevicePixelRatio(sharp.devicePixelRatio())
            made.append(full)
        return made


def gauss(pix, sigma):
    """Размытие по Гауссу сдвинутыми копиями: по горизонтали, потом по вертикали. Всё внутри Qt."""
    reach = max(1, round(sigma * 2.2))
    weights = [math.exp(-k * k / (2 * sigma * sigma)) for k in range(-reach, reach + 1)]
    for across in (True, False):
        flat = QPixmap(pix)
        flat.setDevicePixelRatio(1)
        out = QPixmap(flat.size())
        out.fill(Qt.transparent)
        p = QPainter(out)
        # бегущее среднее: Source с непрозрачностью смешивает и цвет, и альфу точно, а сложение (Plus)
        # упиралось бы в потолок яркости и белило край
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.drawPixmap(0, 0, flat)
        total = weights[reach]
        for step in range(1, reach + 1):
            for k in (-step, step):
                total += weights[reach + step]
                p.setOpacity(weights[reach + step] / total)
                p.drawPixmap(k if across else 0, 0 if across else k, flat)
        p.end()
        pix = out
    return pix
