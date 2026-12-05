"""«Искра» — анонс будущего инструмента: цветная плитка на витрине и окошко «что будет»."""
import math
import random
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from .parts import font
from .toolparts import heading, painter
from .widgets import T, WINDOW, animate, button, window_shape

HUES = ("#ff5c39", "#ffb02e", "#3ddc97", "#35a7ff", "#a45cff", "#ff5cae")
INK, LIGHT = "#1d1b18", "#f4f0e9"
NAME, NOTE = "Искра", "Свой инструмент через AI"
POINTS = (
    ("Опиши словами, что нужно", "«Переименуй фото по дате и сожми до 500 КБ»"),
    ("Инструмент соберёт локальная модель", "Из LOVI AI: всё на твоём компьютере"),
    ("В стиле LOVI с первого раза", "Наши кнопки, анимации и значки уже внутри"),
    ("Поправь тоже словами", "«Добавь выбор папки», «сделай кнопку крупнее»"),
    ("Проверь на своих файлах", "Сначала пробный прогон, оригиналы не трогаются"),
    ("Инструмент твой", "Своё имя, значок и место на витрине"),
)


class Dust:
    """Мелкие частички: плывут вверх, покачиваются и мерцают."""

    def __init__(self, count, seed):
        pick = random.Random(seed)
        self.bits = [(pick.random(), pick.random(), pick.uniform(.025, .09), pick.uniform(.7, 2.2),
                      pick.uniform(0, math.tau), pick.choice(HUES), pick.random() < .18)
                     for _ in range(count)]

    def paint(self, p, box, now, strength=1.0):
        p.setPen(Qt.NoPen)
        for x, y, speed, size, phase, hue, star in self.bits:
            rise = (y - now * speed) % 1.0
            at = QPointF(box.left() + x * box.width() + math.sin(now * .9 + phase) * 7,
                         box.top() + rise * box.height())
            glow = (.35 + .65 * (.5 + .5 * math.sin(now * 2.3 + phase * 3))) * strength
            glow *= min(1.0, rise * 5, (1 - rise) * 5)  # появляются и гаснут у краёв
            color = QColor(hue)
            color.setAlphaF(max(0.0, min(1.0, glow * .22)))
            p.setBrush(color)
            p.drawEllipse(at, size * 2.8, size * 2.8)
            color.setAlphaF(max(0.0, min(1.0, glow)))
            p.setBrush(color)
            if star:
                p.drawPath(sparkle(at, size * 2.6))
            else:
                p.drawEllipse(at, size, size)


def sparkle(middle, radius):
    """Четырёхлучевая искорка."""
    path = QPainterPath(middle + QPointF(0, -radius))
    for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        path.quadTo(middle, middle + QPointF(dx * radius, dy * radius))
    return path


def rainbow(middle, angle):
    colors = QConicalGradient(middle, angle)
    for i, hue in enumerate((*HUES, HUES[0])):
        colors.setColorAt(i / len(HUES), QColor(hue))
    return colors


class Ticking:
    """Кадры идут, только пока виджет видно."""

    def start_clock(self):
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.update)

    def now(self):
        return time.monotonic() - self.born

    def showEvent(self, _):
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()


class SparkCard(Ticking, QAbstractButton):
    key, name, note = "spark", NAME, NOTE

    def __init__(self, parent):
        super().__init__(parent)
        self.lift, self.anim = 0.0, None
        self.home = None
        self.dust = Dust(26, 5)
        self.start_clock()
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{NAME}. {NOTE}. Скоро. Нажми, чтобы узнать, что будет")
        self.setAttribute(Qt.WA_Hover)

    def go(self, goal):
        if self.anim:
            self.anim.stop()
        self.anim = animate(self, float(self.lift), goal, 340, self._set, QEasingCurve.OutBack)
        self.anim.destroyed.connect(self._forget)

    def _forget(self, *_):
        self.anim = None

    def _set(self, value):
        self.lift = value
        self.update()

    def enterEvent(self, _):
        self.go(1.0)

    def leaveEvent(self, _):
        self.go(0.0)

    def paintEvent(self, _):
        p = painter(self)
        now, k = self.now(), self.lift
        box = QRectF(self.rect()).adjusted(3, 7, -3, -3).translated(0, -4 * k)
        p.setPen(Qt.NoPen)
        p.setBrush(rainbow(box.center(), -now * 70))
        p.drawRoundedRect(box, 24, 24)
        inner = box.adjusted(2.5, 2.5, -2.5, -2.5)
        p.setBrush(QColor(INK))
        p.drawRoundedRect(inner, 22, 22)
        clip = QPainterPath()
        clip.addRoundedRect(inner, 22, 22)
        p.save()
        p.setClipPath(clip)
        self.dust.paint(p, inner, now, .75 + .25 * k)
        p.restore()
        small = self.height() < 114
        middle = QPointF(box.center().x(), box.top() + box.height() * (.37 if small else .34))
        radius = (13 if small else 21) * (1 + .13 * math.sin(now * 2.6) + .12 * k)
        p.save()
        p.translate(middle)
        p.rotate(14 * math.sin(now * 1.3) + 90 * k)
        p.setPen(Qt.NoPen)
        p.setBrush(rainbow(QPointF(), now * 90))
        p.drawPath(sparkle(QPointF(), radius * 1.25))
        p.setBrush(QColor(LIGHT))
        p.drawPath(sparkle(QPointF(), radius * .55))
        p.restore()
        down = box.top() + box.height() * (.66 if small else .61)
        p.setPen(QColor(LIGHT))
        p.setFont(heading(13 if small else 16))
        p.drawText(QRectF(box.left(), down - 1, box.width(), 22), Qt.AlignCenter, NAME)
        if not small:
            p.setFont(font(12, False))
            p.setPen(QColor(244, 240, 233, 170))
            p.drawText(QRectF(box.left(), down + 23, box.width(), 18), Qt.AlignCenter, NOTE)
        chip = QRectF(box.right() - 66, box.top() + 11, 54, 20)
        p.setPen(QPen(QColor(255, 255, 255, 80), 1))
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawRoundedRect(chip, 10, 10)
        p.setFont(font(9))
        p.setPen(QColor(LIGHT))
        p.drawText(chip, Qt.AlignCenter, "СКОРО")
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 26, 26)


class SparkWindow(Ticking, QWidget):
    """Окошко поверх программы: по пунктам, что будет в инструменте."""
    WIDE, HIGH, HEAD = 520, 540, 132

    def __init__(self, host):
        super().__init__(host)
        self.t, self.anim = 0.0, None
        self.dust = Dust(44, 11)
        self.start_clock()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{NAME}: что будет. " + ". ".join(a for a, _ in POINTS))
        self.close_btn = button("Жду с нетерпением", "go", self.leave)
        self.close_btn.setParent(self)
        self.hide()

    def open(self, area):
        self.setGeometry(area)
        self.show()
        self.raise_()
        self.setFocus()
        self.born = time.monotonic()
        self.run(1.0, 460, QEasingCurve.OutBack)

    def leave(self):
        self.run(0.0, 220, QEasingCurve.InCubic)

    def run(self, goal, length, curve):
        if self.anim:
            self.anim.stop()
        self.anim = animate(self, float(self.t), goal, length, self.step, curve)
        self.anim.destroyed.connect(self._forget)

    def _forget(self, *_):
        self.anim = None

    def step(self, value):
        self.t = value
        self.close_btn.move(self.button_place())
        if value <= .001:
            self.hide()
        self.update()

    def card(self):
        scale = min(1.0, (self.height() - 24) / self.HIGH)
        high = self.HIGH * scale
        return QRectF((self.width() - self.WIDE) / 2,
                      (self.height() - high) / 2 + 34 * (1 - self.t), self.WIDE, high)

    def button_place(self):
        card = self.card()
        self.close_btn.adjustSize()
        return QPointF(card.right() - self.close_btn.width() - 24,
                       card.bottom() - self.close_btn.height() - 18).toPoint()

    def mousePressEvent(self, event):
        if not self.card().contains(event.position()) or self.cross().contains(event.position()):
            self.leave()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.leave()
        super().keyPressEvent(event)

    def cross(self):
        card = self.card()
        return QRectF(card.right() - 48, card.top() + 14, 34, 34)

    def paintEvent(self, _):
        p = painter(self)
        now, shown = self.now(), min(1.0, max(0.0, self.t))
        radius = 0 if self.window().isMaximized() else WINDOW["radius"]
        p.setOpacity(shown)
        p.fillPath(window_shape(self.rect(), radius), QColor(20, 18, 15, 135))
        card = self.card()
        shape = QPainterPath()
        shape.addRoundedRect(card, 30, 30)
        p.fillPath(shape, QColor(T["card"]))
        head = QRectF(card.left(), card.top(), card.width(), self.HEAD * card.height() / self.HIGH)
        p.save()
        p.setClipPath(shape)
        p.fillRect(head, QColor(INK))
        self.dust.paint(p, head, now)
        line = QLinearGradient(head.bottomLeft(), head.bottomRight())
        for i, hue in enumerate(HUES):
            line.setColorAt(i / (len(HUES) - 1), QColor(hue))
        p.fillRect(QRectF(head.left(), head.bottom() - 4, head.width(), 4), line)
        p.restore()
        p.setPen(QColor(LIGHT))
        p.setFont(heading(30))
        p.drawText(QRectF(card.left() + 28, head.bottom() - 84, 300, 40),
                   Qt.AlignLeft | Qt.AlignVCenter, NAME)
        p.setFont(font(13, False))
        p.setPen(QColor(244, 240, 233, 190))
        p.drawText(QRectF(card.left() + 28, head.bottom() - 42, card.width() - 56, 22),
                   Qt.AlignLeft | Qt.AlignVCenter, "Создай свой инструмент через AI. Скоро.")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 36))
        p.drawEllipse(self.cross())
        p.setPen(QColor(LIGHT))
        p.drawText(self.cross(), Qt.AlignCenter, "✕")
        footer = 72
        row = (card.bottom() - footer - head.bottom() - 14) / len(POINTS)
        for i, (title, note) in enumerate(POINTS):
            come = min(1.0, max(0.0, (now - .12 - i * .08) / .4))
            come = 1 - (1 - come) ** 3
            p.setOpacity(shown * come)
            top = head.bottom() + 12 + i * row + 10 * (1 - come)
            mark = QRectF(card.left() + 26, top + (row - 30) / 2, 30, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(mark, 11, 11)
            p.setPen(QColor(T["fg"]))
            p.setFont(heading(12))
            p.drawText(mark, Qt.AlignCenter, str(i + 1))
            left = mark.right() + 13
            p.setFont(font(14))
            p.drawText(QRectF(left, top + row / 2 - 19, card.right() - left - 20, 20),
                       Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setFont(font(12, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(left, top + row / 2 + 1, card.right() - left - 20, 18),
                       Qt.AlignLeft | Qt.AlignVCenter, note)
        p.setOpacity(shown)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.left() + 28, card.bottom() - 62, 220, 40),
                   Qt.AlignLeft | Qt.AlignVCenter, "Инструмент в разработке.\nСписок может меняться.")
        self.close_btn.move(self.button_place())
