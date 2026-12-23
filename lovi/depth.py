"""Окно действий «Глубина»: постер, круглые кнопки и колба качества."""
import math
import time

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QRectF, QSizeF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFontMetricsF, QGradient, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from .parts import font
from . import comet
from .mosaic import blurred
from .widgets import T, animate, window_shape


class Stage(QWidget):
    """Подложка окна действий на всё окно, с мягким свечением от кадра."""
    poster = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.glow, self.source = QPixmap(), 0
        self.backdrop, self.fading = 0.0, None  # 0..1: обложка проступает фоном всего окна
        self.soft, self.soft_of = QPixmap(), 0

    def set_backdrop(self, on):
        target = float(on)
        if self.fading is not None:
            self.fading.stop()
        elif self.backdrop == target:
            return
        self.fading = QVariantAnimation(self)
        self.fading.setStartValue(float(self.backdrop))
        self.fading.setEndValue(target)
        self.fading.setDuration(600)
        self.fading.valueChanged.connect(self._backdrop)
        self.fading.start()

    def _backdrop(self, value):
        self.backdrop = value
        self.update()

    def blurred_cover(self):
        """Мягко размытая обложка: узнаётся, но не спорит с текстом. Считается один раз."""
        pix = self.poster.pix
        if pix.cacheKey() != self.soft_of:
            self.soft_of = pix.cacheKey()
            small = pix.toImage().scaledToWidth(180, Qt.SmoothTransformation)
            self.soft = QPixmap.fromImage(blurred(small, 5))
        return self.soft

    def paint_backdrop(self, p):
        image = self.blurred_cover()
        scale = max(self.width() / image.width(), self.height() / image.height()) * 1.08
        wide, high = image.width() * scale, image.height() * scale
        p.setOpacity(self.backdrop * self.poster.alpha)
        p.drawPixmap(QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high),
                     image, QRectF(image.rect()))
        dark = QColor(T["bg"]).lightness() < 128
        veil = QLinearGradient(0, 0, 0, self.height())
        for at, alpha in ((0, .62), (.45, .58), (1, .86)):
            color = QColor(T["bg"])
            color.setAlphaF(alpha if dark else min(alpha + .16, .96))
            veil.setColorAt(at, color)
        p.fillRect(self.rect(), veil)

    def halo(self):
        """Размытый кадр, плавно тающий к краям. Считается один раз на картинку."""
        blur = self.poster.blur
        if blur.cacheKey() != self.source:
            self.source = blur.cacheKey()
            self.glow = QPixmap(128, 160)
            self.glow.fill(Qt.transparent)
            p = QPainter(self.glow)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(self.glow.rect(), blur)
            fade = QRadialGradient(.5, .5, .5)
            fade.setCoordinateMode(QGradient.ObjectBoundingMode)
            for stop, alpha in ((0, 255), (.45, 200), (.75, 70), (1, 0)):
                fade.setColorAt(stop, QColor(0, 0, 0, alpha))
            p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            p.fillRect(self.glow.rect(), fade)
            p.end()
        return self.glow

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        shape = window_shape(self.rect())
        p.fillPath(shape, QColor(T["bg"]))
        poster = self.poster
        if not poster or poster.blur.isNull():
            return
        spot = QRectF(poster.mapTo(self, QPoint()), QSizeF(poster.size()))
        grow_x, grow_y = spot.width() * .55, spot.height() * .3
        p.setClipPath(shape)
        if self.backdrop and not poster.pix.isNull():
            self.paint_backdrop(p)
        if self.backdrop >= 1:
            return
        p.setOpacity(poster.alpha * (1 - self.backdrop)
                     * (.6 if QColor(T["bg"]).lightness() < 128 else .45))
        glow = self.halo()
        p.drawPixmap(spot.adjusted(-grow_x, -grow_y, grow_x, grow_y), glow, QRectF(glow.rect()))


def slider(path, x, y, knob=2.6):
    """Вертикальный ползунок: дорожка разрывается под круглой ручкой."""
    for top, bottom in ((3, y - knob), (y + knob, 21)):
        if bottom - top > .1:
            path.moveTo(x, top)
            path.lineTo(x, bottom)
    path.addEllipse(QPointF(x, y), knob, knob)


def icon_path(name) -> QPainterPath:
    """Линейные значки в сетке 24×24."""
    p = QPainterPath()

    def line(*points):
        p.moveTo(*points[0])
        for point in points[1:]:
            p.lineTo(*point)

    if name == "trash":
        line((4.5, 7), (19.5, 7))
        line((9.5, 7), (9.5, 4.5), (14.5, 4.5), (14.5, 7))
        line((6.5, 7), (7.5, 19.5), (16.5, 19.5), (17.5, 7))
    elif name == "video":
        p.addRoundedRect(QRectF(3, 6, 13, 12), 2.5, 2.5)
        line((16, 10.5), (21, 7.5), (21, 16.5), (16, 13.5))
    elif name == "audio":
        line((9, 17), (9, 5.5), (20, 3.5), (20, 15))
        p.addEllipse(QPointF(6, 17.5), 3, 2.7)
        p.addEllipse(QPointF(17, 15.5), 3, 2.7)
    elif name == "thumb":
        p.addRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
        line((4, 16.5), (9, 11.5), (13.5, 16), (16.5, 13), (20.5, 17))
        p.addEllipse(QPointF(15.5, 9.3), 1.1, 1.1)
    elif name == "subs":
        p.addRoundedRect(QRectF(3, 5, 18, 14), 3.5, 3.5)
        line((7, 11.5), (11, 11.5))
        line((14, 11.5), (17, 11.5))
        line((7, 15), (9, 15))
        line((12, 15), (17, 15))
    elif name == "link":  # капля: ссылка из буфера
        p.moveTo(12, 3)
        p.cubicTo(14.5, 7, 18.5, 10, 18.5, 14.5)
        p.cubicTo(18.5, 18.3, 15.6, 21, 12, 21)
        p.cubicTo(8.4, 21, 5.5, 18.3, 5.5, 14.5)
        p.cubicTo(5.5, 10, 9.5, 7, 12, 3)
        line((9, 14.5), (12, 17.5), (15, 14.5))
        line((12, 11), (12, 17))
    elif name == "plus":
        line((12, 5), (12, 19))
        line((5, 12), (19, 12))
    elif name == "phone":
        p.addRoundedRect(QRectF(7, 3, 10, 18), 2.5, 2.5)
        line((11, 17.5), (13, 17.5))
    elif name == "beside":  # лист: «рядом с оригиналом»
        line((6, 3), (14, 3), (18, 7), (18, 21), (6, 21), (6, 3))
        line((14, 3), (14, 7), (18, 7))
    elif name == "inbox":  # «в папку LOVI»
        line((12, 4), (12, 14))
        line((8, 10.5), (12, 14.5), (16, 10.5))
        line((4, 15), (4, 20), (20, 20), (20, 15))
    elif name == "scissors":
        p.addEllipse(QPointF(6, 7), 2.6, 2.6)
        p.addEllipse(QPointF(6, 17), 2.6, 2.6)
        line((8.2, 8.5), (20, 17))
        line((8.2, 15.5), (20, 7))
    elif name == "chain":
        p.addRoundedRect(QRectF(2.5, 8.5, 11, 7), 3.5, 3.5)
        p.addRoundedRect(QRectF(10.5, 8.5, 11, 7), 3.5, 3.5)
    elif name == "open":
        line((13, 5), (5, 5), (5, 19), (19, 19), (19, 11))
        line((14, 4), (20, 4), (20, 10))
        line((20, 4), (11, 13))
    elif name == "close":
        line((6.5, 6.5), (17.5, 17.5))
        line((17.5, 6.5), (6.5, 17.5))
    elif name == "check":
        line((5, 12.5), (10, 17.5), (19, 7))
    elif name == "sun":
        p.addEllipse(QPointF(12, 12), 4.5, 4.5)
        for a, b in (((12, 2), (12, 4)), ((12, 20), (12, 22)), ((2, 12), (4, 12)),
                     ((20, 12), (22, 12)), ((5, 5), (6.5, 6.5)), ((17.5, 17.5), (19, 19)),
                     ((19, 5), (17.5, 6.5)), ((6.5, 17.5), (5, 19))):
            line(a, b)
    elif name == "paste":  # планшет с листом
        p.addRoundedRect(QRectF(5, 5, 14, 16), 3, 3)
        p.addRoundedRect(QRectF(9, 3, 6, 4), 1.5, 1.5)
    elif name == "folder":
        line((3, 17), (3, 6), (4.5, 5), (9, 5), (11, 7.5), (19.5, 7.5), (21, 9), (21, 17.5),
             (19.5, 19), (4.5, 19), (3, 17))
    elif name == "brush":  # кисть для заливки
        line((14.5, 4.5), (19.5, 9.5), (11, 18), (6, 13), (14.5, 4.5))
        line((6, 13), (4.5, 13.5), (3.5, 16), (3.5, 20), (7.5, 20), (10, 18.5), (10, 17))
    elif name == "marquee":  # рамка выделения: четыре угла
        for x, y, dx, dy in ((4, 4, 1, 1), (20, 4, -1, 1), (20, 20, -1, -1), (4, 20, 1, -1)):
            line((x, y + 5 * dy), (x, y), (x + 5 * dx, y))
    elif name == "badge":  # пропуск: карточка с лицом
        p.addRoundedRect(QRectF(5, 4, 14, 17), 3, 3)
        p.addEllipse(QPointF(12, 11), 2.4, 2.4)
        line((9, 17), (15, 17))
        line((10, 4), (10, 2.5), (14, 2.5), (14, 4))
    elif name == "user":
        p.addEllipse(QPointF(12, 8), 4, 4)
        p.moveTo(4, 21)
        p.cubicTo(5, 16.5, 8.5, 15, 12, 15)
        p.cubicTo(15.5, 15, 19, 16.5, 20, 21)
    elif name == "refresh":  # круговорот: две стрелки по кругу
        p.moveTo(4.5, 10)
        p.cubicTo(5.5, 6.5, 8.5, 4.5, 12, 4.5)
        p.cubicTo(15, 4.5, 17.4, 6, 18.9, 8.4)
        line((19.3, 3.8), (19.3, 8.6), (14.5, 8.6))
        p.moveTo(19.5, 14)
        p.cubicTo(18.5, 17.5, 15.5, 19.5, 12, 19.5)
        p.cubicTo(9, 19.5, 6.6, 18, 5.1, 15.6)
        line((4.7, 20.2), (4.7, 15.4), (9.5, 15.4))
    elif name == "moon":
        p.moveTo(20, 14.5)
        p.cubicTo(14, 17.5, 6.5, 12, 9.5, 4)
        p.cubicTo(4.5, 5.5, 2.5, 10, 4, 14.5)
        p.cubicTo(6.5, 21.5, 16.5, 22, 20, 14.5)
    elif name == "list":
        for y, end in ((6, 20), (12, 17), (18, 20)):
            p.addEllipse(QPointF(4.5, y), .7, .7)
            line((9.5, y), (end, y))
    elif name == "gear":  # пульт из трёх ползунков
        for x, y in ((5, 15), (12, 8), (19, 13)):
            slider(p, x, y)
    elif name == "contrast":
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        for x in (13.3, 14.8, 16.3, 17.8):  # залитая половина набирается линиями
            half = math.sqrt(8.5 ** 2 - (x - 12) ** 2)
            line((x, 12 - half), (x, 12 + half))
        line((12, 3.5), (12, 20.5))
    elif name == "palette":  # палитра: тема и цвет
        p.moveTo(12, 3.5)
        p.cubicTo(7.3, 3.5, 3.5, 7.3, 3.5, 12)
        p.cubicTo(3.5, 16.7, 7.3, 20.5, 12, 20.5)
        p.cubicTo(13.4, 20.5, 14.1, 19.6, 14.1, 18.6)
        p.cubicTo(14.1, 17.3, 12.9, 17.1, 12.9, 15.9)
        p.cubicTo(12.9, 14.9, 13.7, 14.2, 14.8, 14.2)
        p.lineTo(17, 14.2)
        p.cubicTo(19.2, 14.2, 20.5, 12.8, 20.5, 10.7)
        p.cubicTo(20.5, 6.6, 16.7, 3.5, 12, 3.5)
        for x, y in ((7.8, 11.5), (10.3, 7.8), (15, 8)):
            line((x, y), (x + .01, y))  # сплошная точка
    elif name == "back":
        line((19.5, 12), (5, 12))
        line((11, 6), (5, 12), (11, 18))
    elif name == "link":
        p.moveTo(10, 14)
        p.cubicTo(12, 16, 14, 16, 16, 14)
        p.lineTo(19, 11)
        p.cubicTo(22, 7, 17, 2, 13, 5)
        p.lineTo(12, 6)
        p.moveTo(14, 10)
        p.cubicTo(12, 8, 10, 8, 8, 10)
        p.lineTo(5, 13)
        p.cubicTo(2, 17, 7, 22, 11, 19)
        p.lineTo(12, 18)
    return p


class IconButton(QAbstractButton):
    def __init__(self, name, tip, size=40, filled=False):
        super().__init__()
        self.name, self.filled = name, filled
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def flash(self, name="check"):
        before, self.name = self.name, name
        self.update()
        QTimer.singleShot(1400, self, lambda: (setattr(self, "name", before), self.update()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked()
        if on or self.filled or self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if on else T["soft"] if self.underMouse() else T["card"]))
            p.drawEllipse(rect)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawEllipse(rect)
        scale = 20 / 24
        p.translate((self.width() - 20) / 2, (self.height() - 20) / 2)
        p.scale(scale, scale)
        p.setBrush(Qt.NoBrush)
        pen = QPen(QColor(T["on"] if on else T["fg"]), 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawPath(icon_path(self.name))


WIDE = 1.15  # всё, что шире, показываем горизонтальным кадром


class Poster(QWidget):
    """Большое превью в пропорциях ролика."""
    shaped = Signal(float)  # пропорции стали известны по самой картинке
    glowed = Signal()  # изменилось свечение вокруг кадра

    def __init__(self, aspect=None):
        super().__init__()
        self.aspect = aspect
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(200)
        self.pix = self.blur = QPixmap()
        self.alpha = 0.0

    def load(self, data):
        pix = QPixmap()
        if data and pix.loadFromData(data):
            if pix.width() > 1200 or pix.height() > 1600:
                pix = pix.scaled(1200, 1600, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.pix = pix
            # сильное уменьшение и обратное растяжение дают мягкое размытие
            self.blur = pix.scaled(14, 18, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if not self.aspect:
                ratio = pix.width() / pix.height()
                if ratio > WIDE:
                    self.aspect = ratio
                    self.shaped.emit(ratio)
            animate(self, 0.0, 1.0, 600, self._fade)

    def _fade(self, value):
        self.alpha = value
        self.update()
        self.glowed.emit()

    def reset(self, aspect=None):
        """Другой раздел: прежняя картинка и её пропорции больше не годятся."""
        self.aspect = aspect
        self.pix = self.blur = QPixmap()
        self.update()
        self.glowed.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(rect, 30, 30)
        p.setClipPath(shape)
        p.fillRect(rect, QColor(T["card"]))
        if self.pix.isNull():
            return
        p.setOpacity(self.alpha)
        p.drawPixmap(rect, self.blur, QRectF(self.blur.rect()))
        p.fillRect(rect, QColor(0, 0, 0, 70))
        w, h = self.pix.width(), self.pix.height()
        # когда пропорции ролика известны, кадр заполняет постер без полей
        cover = bool(self.aspect) or w / h <= rect.width() / rect.height() * WIDE
        scale = (max if cover else min)(rect.width() / w, rect.height() / h)
        target = QRectF((rect.width() - w * scale) / 2, (rect.height() - h * scale) / 2,
                        w * scale, h * scale)
        p.drawPixmap(target, self.pix, QRectF(self.pix.rect()))
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 29.5, 29.5)


class ModeButton(QAbstractButton):
    """Значок с подписью. Дорожку и каплю выбора рисует ряд."""
    WIDTH, HEIGHT = 108, 40

    def __init__(self, name, text, tip):
        super().__init__()
        self.name, self.heat = name, 0.0
        self.setText(text)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 19, 19)
        a, b = QColor(T["fg" if self.underMouse() else "mu"]), QColor(T["bg"])
        ink = QColor.fromRgbF(*(x + (y - x) * self.heat
                                for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))
        p.setFont(font(13))
        p.setPen(ink)
        p.drawText(QRectF(self.rect()), Qt.AlignCenter, self.text())


class ModeRow(QWidget):
    """Переключатель действий: цветная капля перетекает от кнопки к кнопке."""
    DURATION = 480

    def __init__(self, modes, choose):
        super().__init__()
        self.setFixedHeight(ModeButton.HEIGHT + 8)
        self.buttons = {}
        for key, text, tip in modes:
            item = ModeButton(key, text, tip)
            item.setParent(self)
            item.clicked.connect(lambda _=False, key=key: choose(key))
            self.buttons[key] = item
        self.current = None
        self.head = self.tail = 0.0  # передний и задний край капли, в номерах кнопок
        self.anim = None

    def resizeEvent(self, _):
        cell = min(ModeButton.WIDTH, (self.width() - 8) // len(self.buttons))
        left = (self.width() - cell * len(self.buttons)) // 2
        for i, item in enumerate(self.buttons.values()):
            item.setFixedWidth(cell)
            item.move(left + cell * i, 4)

    def key(self):
        return self.current

    def select(self, key):
        for name, item in self.buttons.items():
            item.setChecked(name == key)
        index = list(self.buttons).index(key)
        if key == self.current:
            return
        first, self.current = self.current is None, key
        if self.anim:
            self.anim.stop()
        if first:
            self.head = self.tail = float(index)
            self.heat()
            return
        start_head, start_tail = self.head, self.tail
        lead = QEasingCurve(QEasingCurve.OutCubic)
        drag = QEasingCurve(QEasingCurve.InOutCubic)

        def step(t):
            self.head = start_head + (index - start_head) * lead.valueForProgress(t)
            self.tail = start_tail + (index - start_tail) * drag.valueForProgress(t)
            self.heat()

        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(self.DURATION)
        self.anim.valueChanged.connect(step)
        self.anim.start()

    def heat(self):
        low, high = sorted((self.head, self.tail))
        for i, item in enumerate(self.buttons.values()):
            item.heat = max(0.0, 1.0 - max(low - i, i - high, 0.0) * 1.8)
            item.update()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        spots = [item.geometry() for item in self.buttons.values()]
        track = QRectF(spots[0].united(spots[-1])).adjusted(-4, -4, 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(29, 20, 10, 12))
        p.drawRoundedRect(track.translated(0, 3), track.height() / 2, track.height() / 2)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        if self.current is None:
            return
        low, high = sorted((self.head, self.tail))
        step = spots[0].width()
        thin = min(10.0, (high - low) * 14)  # растянутая капля становится тоньше
        blob = QRectF(spots[0].x() + step * low, 4 + thin / 2,
                      step * (high - low) + step, ModeButton.HEIGHT - thin)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(blob, blob.height() / 2, blob.height() / 2)


class Gauge(QWidget):
    """Колба: чем выше качество, тем больше налито. Клик, перетаскивание, колесо, стрелки."""
    changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(310)
        self.setMinimumHeight(200)
        self.setMaximumHeight(300)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Качество")
        self.names, self.sizes, self.index, self.done = [], [], 0, False
        self.busy = False  # идёт загрузка: в колбе пузыри
        self.notes = []  # пояснение под выбранной строкой
        self.compact = False  # узкое окно: колбы и подписи ужимаются, чтобы не налезать
        self.keyed = False  # рамка фокуса только для клавиатуры
        self.level = 0.0
        self.appear = 1.0  # проявление подписей после смены действия
        self.anim = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def target(self):
        count = len(self.names)
        return .86 if count < 2 else .86 - self.index * (.64 / (count - 1))

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def set_levels(self, names, index, sizes=None):
        self.names, self.index = list(names), index
        if sizes is not None:
            self.sizes = list(sizes)
        self.setAccessibleDescription(self.names[index])
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.level))
        self.anim.setEndValue(self.target())
        self.anim.setDuration(650)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self._level)
        self.anim.start()

    def _level(self, value):
        self.level = value
        self.update()

    def pick(self, index):
        index = max(0, min(len(self.names) - 1, index))
        if index != self.index:
            self.set_levels(self.names, index)
            self.changed.emit(index)

    def _at(self, event):
        if self.names:
            self.pick(int(event.position().y() / self.height() * len(self.names)))

    def mousePressEvent(self, event):
        self._at(event)

    def mouseMoveEvent(self, event):
        self._at(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.pick(self.index + (-1 if delta > 0 else 1))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.pick(self.index + (-1 if event.key() == Qt.Key_Up else 1))
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        height = self.height()
        tube = QRectF(4, 1, 60, height - 2) if self.compact else QRectF(14, 1, 96, height - 2)
        left = 76 if self.compact else 138
        shape = QPainterPath()
        shape.addRoundedRect(tube, tube.width() / 2, tube.width() / 2)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape)
        t = time.monotonic()
        top = tube.bottom() - tube.height() * self.level
        for shift, alpha in ((2.1, 110), (0.0, 255)):
            wave = QPainterPath(QPointF(tube.left(), tube.bottom()))
            for step in range(0, int(tube.width() // 4) + 1):
                x = tube.left() + step * 4
                wave.lineTo(x, top + math.sin(step * .33 + t * 3 + shift) * 4.5 - (5 if shift else 0))
            wave.lineTo(tube.right(), tube.bottom())
            color = QColor(T["ok" if self.done else "ac"])
            color.setAlpha(alpha)
            p.fillPath(wave, color)
        if self.busy:
            comet.bubbles(p, tube.adjusted(0, tube.height() * (1 - self.level), 0, 0), t)
        p.restore()
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
        for i, name in enumerate(self.names):
            on = i == self.index
            dense = len(self.names) > 6  # девять качеств не должны слипаться
            face = font((20 if dense or self.compact else 26) if on
                        else (14 if dense else 16 if self.compact else 18), on)
            extra = self.sizes[i] if i < len(self.sizes) else ""
            if on and extra:
                spare = (self.width() - left - 12
                         - QFontMetricsF(font(12, False)).horizontalAdvance(extra))
                while face.pixelSize() > 16 and QFontMetricsF(face).horizontalAdvance(name) > spare:
                    face.setPixelSize(face.pixelSize() - 1)
            p.setFont(face)
            p.setPen(QColor(T["fg" if on else "mu"]))
            band = height / len(self.names)
            lag = min(.12, .4 / max(1, len(self.names) - 1))  # последняя строка тоже доходит до 1
            shown = max(0.0, min(1.0, self.appear * 1.4 - i * lag))
            p.setOpacity(shown)
            x = left + 16 * (1 - shown)
            base = (i + .5) * band + ((7 if on else 5) if dense else (9 if on else 6))
            p.drawText(QPointF(x, base), name)
            if i < len(self.sizes) and self.sizes[i]:
                x += QFontMetricsF(face).horizontalAdvance(name) + 10
                p.setFont(font(12, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QPointF(x, base), self.sizes[i])
            if on and i < len(self.notes):
                p.setFont(font(10 if self.compact else 11, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QPointF(left + 16 * (1 - shown), base + 16), self.notes[i])


class RateGauge(Gauge):
    """Вторая колба: битрейт. Выезжает только там, где есть что настраивать."""
    WIDE = 160

    def __init__(self):
        super().__init__()
        self.shown = 0.0  # 0 — спрятана, 1 — выехала целиком
        self.slide = None
        self.setAccessibleName("Битрейт или формат")
        self.setFixedWidth(0)
        self.hide()

    def target(self):
        count = len(self.names)
        return .92 if count < 2 else .92 - self.index * (.66 / (count - 1))

    def reveal(self, on):
        goal = 1.0 if on else 0.0
        if self.slide:
            if self.slide.endValue() == goal:
                return
            self.slide.stop()
        elif self.shown == goal:
            return
        if on:
            self.show()
        self.slide = QVariantAnimation(self)
        self.slide.setStartValue(float(self.shown))
        self.slide.setEndValue(goal)
        self.slide.setDuration(560)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self._slide)
        self.slide.start()

    def drop(self):
        """Убирает сразу, без выезда: на её место встаёт лист субтитров."""
        if self.slide:
            self.slide.stop()
            self.slide = None
        self._slide(0.0)

    def _slide(self, value):
        self.shown = value
        self.setFixedWidth(round((146 if self.compact else self.WIDE) * value))
        self.setVisible(value > 0)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.shown)
        p.translate((1 - self.shown) * 36, 0)
        height = self.height()
        tube = QRectF(6, 1, 52, height - 2) if self.compact else QRectF(10, 1, 66, height - 2)
        left = 68 if self.compact else 90
        shape = QPainterPath()
        shape.addRoundedRect(tube, tube.width() / 2, tube.width() / 2)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape)
        t = time.monotonic()
        top = tube.bottom() - tube.height() * self.level
        for shift, alpha in ((2.1, 110), (0.0, 255)):
            wave = QPainterPath(QPointF(tube.left(), tube.bottom()))
            for step in range(0, int(tube.width() // 4) + 2):
                x = tube.left() + step * 4
                wave.lineTo(x, top + math.sin(step * .33 + t * 3 + shift + 1.7) * 4.5
                            - (5 if shift else 0))
            wave.lineTo(tube.right(), tube.bottom())
            color = QColor(T["ok" if self.done else "ac"])
            color.setAlpha(alpha)
            p.fillPath(wave, color)
        if self.busy:
            comet.bubbles(p, tube.adjusted(0, tube.height() * (1 - self.level), 0, 0), t)
        p.restore()
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
        for i, name in enumerate(self.names):
            on = i == self.index
            band = height / len(self.names)
            base = (i + .5) * band + (5 if on else 5)
            p.setFont(font(22 if on else 15, on))
            p.setPen(QColor(T["fg" if on else "mu"]))
            p.drawText(QPointF(left, base), name)
            if on:
                note = (self.notes[i] if i < len(self.notes) else "переменный" if name == "V0"
                        else "без пережатия" if name == "Авто" else "кбит/с")
                p.setFont(font(11, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QPointF(left, base + 16), note)

