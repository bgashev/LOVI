"""Окно действий «Глубина»: постер, круглые кнопки и колба качества."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from .parts import font
from .widgets import T, animate, window_shape


class Stage(QWidget):
    """Подложка окна действий на всё окно."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(T["bg"]))


def icon_path(name) -> QPainterPath:
    """Линейные значки в сетке 24×24."""
    p = QPainterPath()

    def line(*points):
        p.moveTo(*points[0])
        for point in points[1:]:
            p.lineTo(*point)

    if name == "video":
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
    elif name == "folder":
        line((3, 17), (3, 6), (4.5, 5), (9, 5), (11, 7.5), (19.5, 7.5), (21, 9), (21, 17.5),
             (19.5, 19), (4.5, 19), (3, 17))
    elif name == "user":
        p.addEllipse(QPointF(12, 8), 4, 4)
        p.moveTo(4, 21)
        p.cubicTo(5, 16.5, 8.5, 15, 12, 15)
        p.cubicTo(15.5, 15, 19, 16.5, 20, 21)
    elif name == "refresh":
        p.arcMoveTo(QRectF(4, 4, 16, 16), 45)
        p.arcTo(QRectF(4, 4, 16, 16), 45, -315)
        line((19, 3.5), (18, 6.5), (15, 5.8))
    elif name == "moon":
        p.moveTo(20, 14.5)
        p.cubicTo(14, 17.5, 6.5, 12, 9.5, 4)
        p.cubicTo(4.5, 5.5, 2.5, 10, 4, 14.5)
        p.cubicTo(6.5, 21.5, 16.5, 22, 20, 14.5)
    elif name == "list":
        for y in (7, 12, 17):
            line((5, y), (19, y))
    elif name == "gear":
        p.addEllipse(QPointF(12, 12), 3.2, 3.2)
        p.addEllipse(QPointF(12, 12), 7, 7)
        for a, b in (((12, 2.5), (12, 5)), ((12, 19), (12, 21.5)), ((2.5, 12), (5, 12)),
                     ((19, 12), (21.5, 12)), ((5.3, 5.3), (7, 7)), ((17, 17), (18.7, 18.7)),
                     ((18.7, 5.3), (17, 7)), ((7, 17), (5.3, 18.7))):
            line(a, b)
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

    def reset(self, aspect=None):
        """Другой раздел: прежняя картинка и её пропорции больше не годятся."""
        self.aspect = aspect
        self.pix = self.blur = QPixmap()
        self.update()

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


class ModeButton(QAbstractButton):
    """Значок действия. Подложку и каплю выбора рисует ряд."""

    def __init__(self, name, tip):
        super().__init__()
        self.name, self.heat = name, 0.0
        self.setFixedSize(56, 56)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.hasFocus() or (self.underMouse() and self.heat < .5):
            p.setPen(QPen(QColor(T["ac" if self.hasFocus() else "line"]), 2))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        a, b = QColor(T["fg"]), QColor(T["on"])
        ink = QColor.fromRgbF(*(x + (y - x) * self.heat
                                for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))
        grow = 1 + .12 * math.sin(math.pi * self.heat)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(20 / 24 * grow, 20 / 24 * grow)
        p.translate(-12, -12)
        p.setPen(QPen(ink, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(icon_path(self.name))


class ModeRow(QWidget):
    """Ряд действий: цветная капля перетекает от кнопки к кнопке."""
    DURATION = 480

    def __init__(self, modes, choose):
        super().__init__()
        self.setFixedHeight(56)
        self.buttons = {}
        for key, tip in modes:
            item = ModeButton(key, tip)
            item.setParent(self)
            item.clicked.connect(lambda _=False, key=key: choose(key))
            self.buttons[key] = item
        self.current = None
        self.head = self.tail = 0.0  # передний и задний край капли, в номерах кнопок
        self.anim = None

    def resizeEvent(self, _):
        left = (self.width() - (68 * len(self.buttons) - 12)) // 2
        for i, item in enumerate(self.buttons.values()):
            item.move(left + 68 * i, 0)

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
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        spots = [item.geometry() for item in self.buttons.values()]
        for spot in spots:
            p.drawEllipse(QRectF(spot).adjusted(1, 1, -1, -1))
        if self.current is None:
            return
        low, high = sorted((self.head, self.tail))
        x0 = spots[0].x()
        thin = min(14.0, (high - low) * 20)  # растянутая капля становится тоньше
        blob = QRectF(x0 + 68 * low + 1, 1 + thin / 2, 68 * (high - low) + 54, 54 - thin)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(blob, blob.height() / 2, blob.height() / 2)


class Gauge(QWidget):
    """Колба: чем выше качество, тем больше налито. Клик, перетаскивание, колесо, стрелки."""
    changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(250)
        self.setMinimumHeight(200)
        self.setMaximumHeight(300)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Качество")
        self.names, self.index, self.done = [], 0, False
        self.level = 0.0
        self.appear = 1.0  # проявление подписей после смены действия
        self.anim = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def target(self):
        count = len(self.names)
        return .86 if count < 2 else .86 - self.index * (.64 / (count - 1))

    def set_levels(self, names, index):
        self.names, self.index = list(names), index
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
        tube = QRectF(14, 1, 96, height - 2)
        shape = QPainterPath()
        shape.addRoundedRect(tube, 48, 48)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape)
        t = time.monotonic()
        top = tube.bottom() - tube.height() * self.level
        for shift, alpha in ((2.1, 110), (0.0, 255)):
            wave = QPainterPath(QPointF(tube.left(), tube.bottom()))
            for step in range(0, 25):
                x = tube.left() + step * 4
                wave.lineTo(x, top + math.sin(step * .33 + t * 3 + shift) * 4.5 - (5 if shift else 0))
            wave.lineTo(tube.right(), tube.bottom())
            color = QColor(T["ok" if self.done else "ac"])
            color.setAlpha(alpha)
            p.fillPath(wave, color)
        p.restore()
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
        for i, name in enumerate(self.names):
            on = i == self.index
            p.setFont(font(26 if on else 18, on))
            p.setPen(QColor(T["fg" if on else "mu"]))
            band = height / len(self.names)
            shown = max(0.0, min(1.0, self.appear * 1.4 - i * .12))
            p.setOpacity(shown)
            p.drawText(QRectF(142 + 16 * (1 - shown), i * band, self.width() - 142, band),
                       Qt.AlignLeft | Qt.AlignVCenter, name)
