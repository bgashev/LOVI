"""«Воздух»: экран музыки (обложка, сияние, кольца), капсула управления и всплывающие окошки."""
import hashlib
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QSlider, QVBoxLayout,
                               QWidget)

from ..parts import font
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T, button


def alpha(name, value):
    colour = QColor(T.get(name, name))
    colour.setAlpha(value)
    return colour


def made_art(seed, side=500):
    """Обложки нет: рисуем свою, всегда одну и ту же для одного названия."""
    digest = hashlib.sha1(seed.encode("utf-8", "replace")).digest()
    hue = digest[0] / 255
    top, middle, low = (QColor.fromHslF(hue % 1, .85, .68), QColor.fromHslF((hue - .08) % 1, .75, .55),
                        QColor.fromHslF((hue - .22) % 1, .5, .22))
    image = QImage(side, side, QImage.Format_RGB32)
    p = painter(image)
    slope = QLinearGradient(0, 0, side, side)
    slope.setColorAt(0, top)
    slope.setColorAt(.55, middle)
    slope.setColorAt(1, low)
    p.fillRect(image.rect(), slope)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 225))
    p.drawEllipse(QPointF(side * (.28 + digest[1] / 255 * .4), side * .37), side * .13, side * .13)
    for k in range(4):
        wave = QPainterPath(QPointF(0, side))
        for i in range(41):
            x = side * i / 40
            wave.lineTo(x, side * (.58 + .1 * k) + math.sin(x / side * 6 + digest[2 + k] / 40) * side * .05)
        wave.lineTo(side, side)
        colour = QColor(low)
        colour.setAlpha(50 + 45 * k)
        p.setBrush(colour)
        p.drawPath(wave)
    p.end()
    return image


def tones(image):
    """Два заметных цвета обложки для сияния."""
    small = image.scaled(18, 18, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    found = [small.pixelColor(x, y) for x in range(18) for y in range(18)]
    found.sort(key=lambda c: -c.hslSaturationF() * (1 - abs(c.lightnessF() - .55)))
    first = found[0]
    second = next((c for c in found[1:] if abs(c.red() - first.red()) +
                   abs(c.green() - first.green()) + abs(c.blue() - first.blue()) > 110), first)
    return first, second


class Stage(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.title, self.line, self.empty = "", "", True
        self.cover, self.shown, self.colours = None, None, (QColor("#FF8A5C"), QColor("#B86BFF"))
        self.playing, self.level, self.target, self.clock = False, 0.0, 0.0, 0.0
        self.shift, self.enter = 0.0, 1.0
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(620)
        self.slide.setEasingCurve(QEasingCurve.OutQuint)
        self.slide.valueChanged.connect(self.slid)
        self.arrive = QVariantAnimation(self)
        self.arrive.setDuration(600)
        self.arrive.setEasingCurve(QEasingCurve.OutCubic)
        self.arrive.valueChanged.connect(self.arrived)

    def slid(self, value):
        self.shift = value
        self.update()

    def arrived(self, value):
        self.enter = value
        self.update()

    def aside(self, room):
        """Очередь заняла room пикселей справа: обложка уступает место."""
        self.slide.stop()
        self.slide.setStartValue(float(self.shift))
        self.slide.setEndValue(float(room) / 2)
        self.slide.start()

    def set_track(self, title, line, cover, empty=False):
        fresh = title != self.title
        self.title, self.line, self.empty = title, line, empty
        self.cover = cover if cover is not None and not cover.isNull() else made_art(title)
        self.shown = None
        self.colours = tones(self.cover)
        if fresh and not empty:
            self.arrive.stop()
            self.arrive.setStartValue(0.0)
            self.arrive.setEndValue(1.0)
            self.arrive.start()
        self.update()

    def set_playing(self, playing):
        self.playing = playing
        if playing:
            self.timer.start()

    def tick(self):
        self.clock += .033
        wanted = self.target if self.playing else 0.0
        self.level += (wanted - self.level) * (.35 if wanted > self.level else .12)
        if not self.playing and self.level < .01:
            self.level = 0.0
            self.timer.stop()
        self.update()

    def mousePressEvent(self, _):
        self.clicked.emit()

    def place(self):
        side = max(90.0, min(300.0, self.height() - 122, self.width() * .5))
        x = self.width() / 2 - self.shift
        top = max(8.0, (self.height() - side - 92) / 2)
        return QRectF(x - side / 2, top, side, side)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        box = self.place()
        # сияние в цветах обложки
        reach = max(self.width(), self.height()) * .62
        for i, colour in enumerate(self.colours):
            at = QPointF(self.width() * (.3 + .4 * i) + math.sin(self.clock * .31 + i * 3) * 30,
                         box.center().y() + (i * 2 - 1) * 60 + math.cos(self.clock * .23 + i) * 24)
            glow = QRadialGradient(at, reach)
            near, far = QColor(colour), QColor(colour)
            near.setAlpha(0 if self.empty else 72)
            far.setAlpha(0)
            glow.setColorAt(0, near)
            glow.setColorAt(1, far)
            p.fillRect(self.rect(), glow)
        # сверху и снизу сияние тает в фон окна — без видимых стыков с шапкой и капсулой
        clear = QColor(T["bg"])
        clear.setAlpha(0)
        for top, high, first, last in ((0, 56, QColor(T["bg"]), clear),
                                       (self.height() - 90, 90, clear, QColor(T["bg"]))):
            fade = QLinearGradient(0, top, 0, top + high)
            fade.setColorAt(0, first)
            fade.setColorAt(1, last)
            p.fillRect(QRectF(0, top, self.width(), high), fade)
        # дышащие кольца
        p.setBrush(Qt.NoBrush)
        middle = box.center()
        for k in range(3):
            if self.level <= .01:
                break
            radius = box.width() * (.56 + .1 * k) + self.level * 14
            ring = QPainterPath()
            for i in range(91):
                a = i / 90 * math.tau
                r = radius + math.sin(a * 5 + self.clock * 2 + k) * 5 * self.level
                point = QPointF(middle.x() + math.cos(a) * r, middle.y() + math.sin(a) * r)
                ring.moveTo(point) if not i else ring.lineTo(point)
            colour = QColor(self.colours[1])
            colour.setAlpha(round((70 - 18 * k) * min(1.0, self.level * 2)))
            p.setPen(QPen(colour, 1.3))
            p.drawPath(ring)
        # обложка
        k = .94 + .06 * self.enter
        art = QRectF(middle.x() - box.width() * k / 2, middle.y() - box.height() * k / 2,
                     box.width() * k, box.height() * k)
        p.setPen(Qt.NoPen)
        for i in range(12):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, 5))
            p.drawRoundedRect(art.adjusted(12 - i * 2.2, 26 - i * 1.4, i * 2.2 - 12, i * 2.6), 26 + i, 26 + i)
        shape = QPainterPath()
        shape.addRoundedRect(art, 22, 22)
        p.setOpacity(.4 + .6 * self.enter)
        if self.empty:
            p.fillPath(shape, QColor(T["soft"]))
            p.setBrush(QColor(T["mu"]))
            r = art.width() * .09
            c = art.center()
            p.drawPolygon([QPointF(c.x() - r * .7, c.y() - r), QPointF(c.x() + r, c.y()),
                           QPointF(c.x() - r * .7, c.y() + r)])
        elif self.cover is not None:
            side = max(1, round(art.width() * self.devicePixelRatioF()))
            if self.shown is None or abs(self.shown.width() - side) > 24:
                full = self.cover.scaled(side, side, Qt.KeepAspectRatioByExpanding,
                                         Qt.SmoothTransformation)
                self.shown = full.copy((full.width() - side) // 2, (full.height() - side) // 2,
                                       side, side)
            p.save()
            p.setClipPath(shape)
            p.drawImage(art, self.shown)
            p.restore()
        # название и исполнитель
        y = box.bottom() + 24 + (1 - self.enter) * 10
        room = min(self.width() - 48.0, (self.width() / 2 - self.shift) * 2 - 32)
        face = QFont(DISPLAY)
        face.setPixelSize(23)
        face.setWeight(QFont.ExtraBold)
        p.setFont(face)
        p.setPen(QColor(T["fg"]))
        title = p.fontMetrics().elidedText(self.title, Qt.ElideRight, round(room))
        p.drawText(QRectF(middle.x() - room / 2, y, room, 34), Qt.AlignCenter, title)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        line = p.fontMetrics().elidedText(self.line, Qt.ElideRight, round(room))
        p.drawText(QRectF(middle.x() - room / 2, y + 36, room, 22), Qt.AlignCenter, line)
        p.setOpacity(1)


class Capsule(QWidget):
    """Стеклянная капсула: на ней всё управление."""

    def paintEvent(self, _):
        p = painter(self)
        body = QRectF(self.rect()).adjusted(10, 4, -10, -14)
        p.setPen(Qt.NoPen)
        for i in range(8):
            p.setBrush(QColor(0, 0, 0, 4))
            p.drawRoundedRect(body.adjusted(-i, -i + 4, i, i + 3), 30 + i, 30 + i)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(alpha("line", 150), 1))
        p.drawRoundedRect(body, 30, 30)


class PlayButton(QAbstractButton):
    def __init__(self, slot, side=52):
        super().__init__()
        self.icon_name, self.grow = "play", 0.0
        self.setFixedSize(side + 6, side + 6)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip("Играть · Пробел")
        self.setAccessibleName("Играть")
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(200)
        self.move_to.valueChanged.connect(self.step)
        self.clicked.connect(lambda _=False: slot())

    def step(self, value):
        self.grow = value
        self.update()

    def aim(self, to):
        self.move_to.stop()
        self.move_to.setStartValue(self.grow)
        self.move_to.setEndValue(to)
        self.move_to.start()

    def enterEvent(self, _):
        self.aim(1.0)

    def leaveEvent(self, _):
        self.aim(0.0)

    def paintEvent(self, _):
        p = painter(self)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = (self.width() - 6) / 2 + self.grow * 2.5 - (2 if self.isDown() else 0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(c, r, r)
        p.setBrush(QColor(T["bg"]))
        u = r / 26
        if self.icon_name == "pause":
            for x in (-7.5, 2.5):
                p.drawRoundedRect(QRectF(c.x() + x * u, c.y() - 9 * u, 5 * u, 18 * u), 1.5, 1.5)
        else:
            p.drawPolygon([QPointF(c.x() - 6 * u, c.y() - 10 * u), QPointF(c.x() + 11 * u, c.y()),
                           QPointF(c.x() - 6 * u, c.y() + 10 * u)])


def chip(text, slot=None):
    item = button(text, "soft", slot)
    item.setFocusPolicy(Qt.NoFocus)
    item.setCursor(Qt.PointingHandCursor)
    item.setStyleSheet(
        f"QPushButton {{ min-height: 28px; max-height: 28px; border-radius: 14px; padding: 0 11px; "
        f"font-size: 11px; background: transparent; border: 1px solid {T['line']}; color: {T['mu']}; }}"
        f"QPushButton:hover, QPushButton:checked, QPushButton[lit=\"true\"] "
        f"{{ border-color: {T['fg']}; color: {T['fg']}; }}")
    return item


def slider(low, high, value, name):
    item = QSlider(Qt.Horizontal)
    item.setRange(low, high)
    item.setValue(value)
    item.setFocusPolicy(Qt.NoFocus)
    item.setCursor(Qt.PointingHandCursor)
    item.setAccessibleName(name)
    item.setStyleSheet(
        f"QSlider {{ background: transparent; min-height: 20px; }}"
        f"QSlider::groove:horizontal {{ height: 3px; border-radius: 1px; background: {T['line']}; }}"
        f"QSlider::sub-page:horizontal {{ border-radius: 1px; background: {T['fg']}; }}"
        f"QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; border-radius: 7px; "
        f"background: {T['fg']}; }}")
    return item


class Pop(QWidget):
    """Всплывающее окошко над кнопкой. Отдельное окно: ложится и поверх видео."""

    def __init__(self, parent, title, reset=None, wide=300, reset_name="Сбросить"):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(wide)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 15, 18, 17)
        self.box.setSpacing(6)
        head = QHBoxLayout()
        name = QLabel(title)
        name.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 11px; font-weight: 800; "
                           f"background: transparent;")
        head.addWidget(name)
        head.addStretch()
        if reset:
            back = button(reset_name, "soft", reset)
            back.setFocusPolicy(Qt.NoFocus)
            back.setStyleSheet(f"QPushButton {{ background: transparent; border: 0; padding: 0; "
                               f"min-height: 20px; font-size: 11px; color: {T['ac']}; }}")
            head.addWidget(back)
        self.box.addLayout(head)
        self.opening = QVariantAnimation(self)
        self.opening.setDuration(260)
        self.opening.setEasingCurve(QEasingCurve.OutCubic)
        self.home = (0, 0)
        self.opening.valueChanged.connect(lambda v: self.move(self.home[0], self.home[1] + v))

    def row(self, text, low, high, value, show, changed):
        """Подпись, значение справа и ползунок под ними."""
        line = QHBoxLayout()
        name, now = QLabel(text), QLabel(show(value))
        name.setStyleSheet(f"font-size: 12px; color: {T['mu']}; background: transparent;")
        now.setStyleSheet("font-size: 12px; font-weight: 700; background: transparent;")
        line.addWidget(name)
        line.addStretch()
        line.addWidget(now)
        self.box.addLayout(line)
        item = slider(low, high, value, text)
        item.valueChanged.connect(lambda v: (now.setText(show(v)), changed(v)))
        self.box.addWidget(item)
        return item

    def note(self, text):
        item = QLabel(text)
        item.setWordWrap(True)
        item.setStyleSheet(f"font-size: 11px; color: {T['mu']}; background: transparent;")
        self.box.addWidget(item)
        return item

    def open_at(self, anchor, above=True):
        if self.isVisible():
            return self.hide()
        self.adjustSize()
        corner = anchor.mapToGlobal(anchor.rect().topLeft() if above else anchor.rect().bottomLeft())
        room = anchor.screen().availableGeometry()
        x = corner.x() + anchor.width() // 2 - self.width() // 2
        owner = anchor.window().frameGeometry()
        x = max(max(room.left(), owner.left()) + 10, min(x, min(room.right(), owner.right()) - self.width() - 10))
        y = corner.y() - self.height() - 10 if above else corner.y() + 8
        self.home = (x, y)
        self.move(x, y + 12)
        self.show()
        self.opening.stop()
        self.opening.setStartValue(12)
        self.opening.setEndValue(0)
        self.opening.start()

    def paintEvent(self, _):
        p = painter(self)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22, 22)
