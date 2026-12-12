"""LOVI Плеер в стиле эталона: холст музыки и видео (всё подстраивается под размер окна),
тонкие полосы с линзой «Стекло», крупные кнопки и боковая панель."""
import hashlib
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout,
                               QWidget)

from ..loader import card
from ..parts import font
from ..playlist import clock
from ..showcase import glass_lens
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T, button

NARROW = 840  # уже этого панель музыки ложится поверх плеера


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


def face(size):
    item = QFont(DISPLAY)
    item.setPixelSize(size)
    item.setWeight(QFont.ExtraBold)
    return item


class Line(QWidget):
    """Тонкая полоса перемотки и громкости: под курсором толстеет и появляется линза."""
    seek = Signal(float)         # доля 0..1, только от руки
    valueChanged = Signal(int)   # проценты 0..100

    def __init__(self, name):
        super().__init__()
        self.share, self.length, self.hover = 0.0, 0.0, False
        self.setFixedHeight(24)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)

    def value(self):
        return round(self.share * 100)

    def setValue(self, value):
        value = max(0, min(100, int(value)))
        if value != self.value():
            self.share = value / 100
            self.update()
            self.valueChanged.emit(value)

    def take(self, x):
        share = max(0.0, min(1.0, x / max(1, self.width())))
        self.seek.emit(share)
        self.setValue(round(share * 100))

    def mousePressEvent(self, event):
        self.take(event.position().x())

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if event.buttons() & Qt.LeftButton:
            self.take(x)
        if self.length:
            self.setToolTip(clock(max(0.0, min(1.0, x / max(1, self.width()))) * self.length))

    def wheelEvent(self, event):
        self.setValue(self.value() + (5 if event.angleDelta().y() > 0 else -5))

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        thick, middle = 10 if self.hover else 6, self.height() / 2
        groove = QRectF(0, middle - thick / 2, self.width(), thick)
        shape = QPainterPath()
        shape.addRoundedRect(groove, thick / 2, thick / 2)
        p.fillPath(shape, alpha("fg", 30))
        p.save()
        p.setClipPath(shape)
        p.fillRect(QRectF(0, groove.top(), self.width() * self.share, thick), alpha("fg", 215))
        p.restore()
        if self.hover:
            x = max(19.0, min(self.width() - 19.0, self.width() * self.share))
            glass_lens(p, QRectF(x - 17, middle - 10, 34, 20), 10)


class Fader(QWidget):
    """Подпись, значение и ползунок «Стекло» под ними."""
    valueChanged = Signal(int)

    def __init__(self, title, low, high, value, show, changed):
        super().__init__()
        self.title, self.low, self.high, self.show_ = title, low, high, show
        self.now, self.home = value, value
        self.setFixedHeight(50)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(title)
        self.valueChanged.connect(changed)

    def value(self):
        return self.now

    def setValue(self, value):
        value = max(self.low, min(self.high, int(value)))
        if value != self.now:
            self.now = value
            self.update()
            self.valueChanged.emit(value)

    def take(self, x):
        share = (x - 13) / max(1, self.width() - 26)
        self.setValue(round(self.low + max(0.0, min(1.0, share)) * (self.high - self.low)))

    def mousePressEvent(self, event):
        self.take(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.take(event.position().x())

    def mouseDoubleClickEvent(self, _):
        self.setValue(self.home)

    def wheelEvent(self, event):
        self.setValue(self.now + (1 if event.angleDelta().y() > 0 else -1))

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(font(12))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignRight | Qt.AlignVCenter,
                   self.show_(self.now))
        # тонкая дорожка и круглая стеклянная ручка: толстая полоса читалась как заготовка
        groove = QRectF(2, 32, self.width() - 4, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(groove, 4, 4)
        x = 13 + (self.width() - 26) * (self.now - self.low) / max(1, self.high - self.low)
        fill = QLinearGradient(0, 0, max(x, 1), 0)
        fill.setColorAt(0, alpha("ac", 120))
        fill.setColorAt(1, QColor(T["ac"]))
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(2, 32, max(8, x - 2), 8), 4, 4)
        grow = 1.5 if self.underMouse() else 0
        for spread, shade in ((4, 12), (2, 22)):  # мягкая тень ручки
            p.setBrush(QColor(0, 0, 0, shade))
            p.drawEllipse(QPointF(x, 37.5), 10 + grow + spread / 2, 10 + grow + spread / 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(x, 36), 10 + grow, 10 + grow)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(x, 36), 4 + grow / 2, 4 + grow / 2)


class Key(QAbstractButton):
    """Крупная кнопка без подложки: назад, играть, вперёд."""

    def __init__(self, icon, title, slot):
        super().__init__()
        self.icon_name, self.hover = icon, False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(title)
        self.setAccessibleName(title)
        self.clicked.connect(lambda _=False: slot())

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        c = QPointF(self.width() / 2, self.height() / 2)
        u = self.height() / 48 * (.86 if self.isDown() else 1.0)
        p.setPen(Qt.NoPen)
        if self.hover:
            p.setBrush(alpha("fg", 16))
            p.drawEllipse(c, self.height() / 2, self.height() / 2)
        p.setBrush(QColor(T["fg"]))

        def at(x, y):
            return QPointF(c.x() + x * u, c.y() + y * u)

        if self.icon_name == "pause":
            for x in (-10, 3):
                p.drawRoundedRect(QRectF(at(x, -13), at(x + 7, 13)), 2 * u, 2 * u)
            return
        p.setPen(QPen(QColor(T["fg"]), 2.5 * u, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.icon_name == "play":
            p.drawPolygon([at(-8, -13), at(13, 0), at(-8, 13)])
        elif self.icon_name == "fwd":
            p.drawPolygon([at(-13, -8), at(0, 0), at(-13, 8)])
            p.drawPolygon([at(1, -8), at(14, 0), at(1, 8)])
        else:
            p.drawPolygon([at(13, -8), at(0, 0), at(13, 8)])
            p.drawPolygon([at(-1, -8), at(-14, 0), at(-1, 8)])


class PlayButton(QAbstractButton):
    """Круглая кнопка мини-плеера."""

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


class Pill(QWidget):
    """Общая подложка для значков в шапке."""

    def __init__(self, *items):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(9, 2, 9, 6)
        row.setSpacing(2)
        for item in items:
            item.setFixedHeight(32)
            row.addWidget(item)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(6, 2, -6, -6)
        card(p, rect, rect.height() / 2)


class Panel(QWidget):
    """Карточка справа: «Далее», эквалайзер, тон, картинка, субтитры."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NoMousePropagation)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 16, 20, 20)
        box.setSpacing(10)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 15px; font-weight: 800; "
                                 f"background: transparent;")
        head.addWidget(self.title)
        head.addStretch()
        self.tools = QStackedWidget()
        self.tools.setFixedHeight(36)
        self.pages = QStackedWidget()
        for item in (self.tools, self.pages):
            item.setStyleSheet("QStackedWidget { background: transparent; }")
        head.addWidget(self.tools)
        box.addLayout(head)
        box.addWidget(self.pages, 1)
        self.known = {}

    def add(self, key, title, page, *tools):
        side = QWidget()
        row = QHBoxLayout(side)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addStretch()
        for item in tools:
            row.addWidget(item)
        self.tools.addWidget(side)
        self.pages.addWidget(page)
        self.known[key] = (title, side, page)

    def turn(self, key):
        title, side, page = self.known[key]
        self.title.setText(title)
        self.tools.setCurrentWidget(side)
        self.pages.setCurrentWidget(page)

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()).adjusted(8, 4, -8, -10), 20)


def link(text, slot):
    """Тихая текстовая кнопка в шапке панели."""
    item = button(text, "soft", slot)
    item.setFocusPolicy(Qt.NoFocus)
    item.setCursor(Qt.PointingHandCursor)
    item.setStyleSheet(f"QPushButton {{ background: transparent; border: 0; padding: 0 2px; "
                       f"min-height: 28px; font-size: 11px; color: {T['mu']}; }}"
                       f"QPushButton:hover {{ color: {T['ac']}; }}")
    return item


def chip(text, slot=None):
    item = button(text, "soft", slot)
    item.setFocusPolicy(Qt.NoFocus)
    item.setCursor(Qt.PointingHandCursor)
    item.setStyleSheet(
        f"QPushButton {{ min-height: 36px; max-height: 36px; border-radius: 18px; padding: 0 14px; "
        f"font-size: 11px; background: transparent; border: 0; color: {T['fg']}; }}"
        f"QPushButton:hover, QPushButton:checked {{ background: {T['soft']}; }}"
        f"QPushButton[lit=\"true\"] {{ color: {T['ac']}; }}")
    return item


def pill_button(text, slot):
    item = chip(text, slot)
    item.setStyleSheet(
        f"QPushButton {{ min-height: 36px; border-radius: 14px; padding: 0 12px; font-size: 11px; "
        f"background: {T['soft']}; border: 0; color: {T['fg']}; }}"
        f"QPushButton:hover {{ background: {T['line']}; }}")
    return item


class Stage(QWidget):
    """Всё тело окна. Музыка: конверт с пластинкой и управление колонкой. Видео: кадр,
    полоса и ряд кнопок под ним. Размеры считаются от размера окна."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.title, self.line, self.mode = "", "", "empty"
        self.cover, self.colours = None, (QColor("#FF8A5C"), QColor("#B86BFF"))
        self.shown, self.disc = None, None
        self.playing, self.out, self.spin, self.clock = False, 0.0, 0.0, 0.0
        self.elapsed, self.left_ = "0:00", "0:00"
        self.side, self.bare = False, False  # открыта панель; полный экран без управления
        self.art, self.texts = QRectF(), QRectF()
        self.parts = {}
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)

    # --- что показываем ------------------------------------------------------
    def set_track(self, title, line, cover):
        self.title, self.line = title, line
        self.cover = cover if cover is not None and not cover.isNull() else made_art(title)
        self.shown = self.disc = None
        self.colours = tones(self.cover)
        self.update()

    def set_playing(self, playing):
        self.playing = playing
        self.timer.start()

    def set_times(self, elapsed, left):
        if (elapsed, left) != (self.elapsed, self.left_):
            self.elapsed, self.left_ = elapsed, left
            self.update()

    def tick(self):
        wanted = 1.0 if self.playing else 0.0
        self.out += (wanted - self.out) * .14
        if self.playing:
            self.spin = (self.spin + 3.6) % 360
            self.clock += .033
        elif abs(self.out) < .004:
            self.out = 0.0
            self.timer.stop()
        if self.mode == "music" and self.isVisible():
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def resizeEvent(self, _):
        self.arrange()

    # --- расстановка ---------------------------------------------------------
    def put(self, name, x, y, w, h):
        item = self.parts[name]
        item.setGeometry(round(x), round(y), round(w), round(h))
        item.show()

    def arrange(self):
        if not self.parts:
            return
        if self.mode == "music":
            used = self.music()
        elif self.mode == "video":
            used = self.film()
        else:
            used = set()
        for name, item in self.parts.items():
            if name not in used:
                item.hide()
        if "panel" in used:
            self.parts["panel"].raise_()
            if "foot" in used:
                self.parts["foot"].raise_()
        self.update()

    def music(self):
        w, h = self.width(), self.height()
        narrow, big = w < NARROW, h >= 708
        pw = max(296, min(416, w * .34))
        beside = self.side and not narrow
        side = max(150.0, min(440.0, h - 320, (w - pw) * .56 if beside else w * .55))
        column = max(300.0, min(480.0, side + 60))
        gap = max(16.0, min(80.0, w * .05))
        left = (w - column - (gap + pw if beside else 0)) / 2
        x, inner = left + column / 2, column - 40
        key = 62 if big else 50
        total = side + 18 + 44 + 8 + 38 + key + 8 + 32
        top = max(2.0, (h - 64 - total) / 2)
        self.art = QRectF(x - side / 2, top, side, side)
        y = top + side + 18
        self.texts = QRectF(x - inner / 2, y, inner, 44)
        used = {"more", "line", "shuffle", "back", "play", "ahead", "loop", "mute", "volume", "foot"}
        self.put("more", x + inner / 2 - 32, y + 6, 32, 32)
        y += 52
        self.put("line", x - inner / 2, y, inner, 24)
        y += 38
        step = (inner - key) / 4
        for i, name in enumerate(("shuffle", "back", "play", "ahead", "loop")):
            size = 36 if name in ("shuffle", "loop") else key
            at = x - inner / 2 + key / 2 + i * step
            at += -(key - 36) / 2 if name == "shuffle" else (key - 36) / 2 if name == "loop" else 0
            self.put(name, at - size / 2, y + (key - size) / 2, size, size)
        y += key + 8
        self.put("mute", x - inner / 2 - 6, y - 2, 36, 36)
        self.put("volume", x - inner / 2 + 36, y + 4, inner - 36, 24)
        foot = self.parts["foot"].sizeHint()
        self.put("foot", x - foot.width() / 2, h - foot.height() + 2, foot.width(), foot.height())
        if self.side:
            if narrow:
                self.put("panel", 12, 0, w - 24, h - 56)
            else:
                self.put("panel", left + column + gap, 0, pw, h - 6)
            used.add("panel")
        return used

    def film(self):
        w, h = self.width(), self.height()
        if self.bare:
            self.put("video", 0, 0, w, h)
            return {"video"}
        used = {"video", "line", "back", "play", "ahead", "mute", "vcap"}
        pw = 286 if w < NARROW else max(296, min(376, w * .32))
        wide = w - 40 - (pw if self.side else 0)
        low = h - 104
        self.art = QRectF(20, 2, wide, low)
        self.put("video", 20, 2, wide, low)
        self.put("line", 20, low + 8, wide, 24)
        self.texts = QRectF(20, low + 30, wide, 14)
        y = low + 46
        cap = self.parts["vcap"].sizeHint()
        roomy = wide >= 560
        self.put("mute", 14, y + 8, 36, 36)
        if roomy:
            self.put("volume", 56, y + 14, min(150, wide / 2 - cap.width() / 2 - 120), 24)
            used.add("volume")
        key = 46 if wide >= 480 else 38
        x = 20 + wide / 2 - key * 1.5 - 6 if roomy else 52
        for i, name in enumerate(("back", "play", "ahead")):
            self.put(name, x + i * (key + 6), y + 26 - key / 2, key, key)
        self.put("vcap", 20 + wide - cap.width() + 6, y + 26 - cap.height() / 2, cap.width(),
                 cap.height())
        if self.side:
            self.put("panel", w - pw - 6, 0, pw, h - 4)
            used.add("panel")
        return used

    # --- рисование -----------------------------------------------------------
    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        if self.mode == "empty":
            return self.paint_empty(p)
        if self.mode == "video":
            if self.bare:
                return p.fillRect(self.rect(), QColor("#000000"))
            self.times(p, self.texts)
            return
        self.paint_glow(p)
        self.paint_record(p)
        box = self.texts.adjusted(0, 0, -40, 0)
        big = self.height() >= 708
        p.setFont(face(23 if big else 19))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(box.left(), box.top(), box.width(), 26), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.title, Qt.ElideRight, round(box.width())))
        p.setFont(font(15 if big else 13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(box.left(), box.top() + 27, box.width(), 18),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.line, Qt.ElideRight, round(box.width())))
        line = self.parts["line"].geometry()
        self.times(p, QRectF(line.left(), line.bottom() - 1, line.width(), 14))

    def times(self, p, box):
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, self.elapsed)
        p.drawText(box, Qt.AlignRight | Qt.AlignVCenter, "−" + self.left_)

    def paint_glow(self, p):
        """Еле заметное сияние в цветах обложки."""
        reach = max(self.width(), self.height()) * .55
        for i, colour in enumerate(self.colours):
            at = QPointF(self.art.center().x() + (i * 2 - 1) * 130 +
                         math.sin(self.clock * .3 + i * 3) * 30,
                         self.art.center().y() + math.cos(self.clock * .23 + i) * 24)
            glow = QRadialGradient(at, reach)
            near, far = QColor(colour), QColor(colour)
            near.setAlpha(44)
            far.setAlpha(0)
            glow.setColorAt(0, near)
            glow.setColorAt(1, far)
            p.fillRect(self.rect(), glow)

    def vinyl(self, side):
        """Пластинка рисуется один раз, дальше только крутится."""
        ratio = self.devicePixelRatioF()
        full = max(1, round(side * ratio))
        if self.disc is None or self.disc.width() != full:
            self.disc = QPixmap(full, full)
            self.disc.fill(Qt.transparent)
            p = painter(self.disc)
            p.setPen(Qt.NoPen)
            c, r = QPointF(full / 2, full / 2), full / 2
            p.setBrush(QColor("#1D1B19"))
            p.drawEllipse(c, r, r)
            p.setBrush(Qt.NoBrush)
            for k in range(1, 22):
                p.setPen(QPen(QColor(255, 255, 255, 13), 1))
                p.drawEllipse(c, r * (.36 + .029 * k), r * (.36 + .029 * k))
            shape = QPainterPath()
            shape.addEllipse(c, r * .32, r * .32)
            p.save()
            p.setClipPath(shape)
            p.drawImage(QRectF(c.x() - r * .32, c.y() - r * .32, r * .64, r * .64), self.cover)
            p.restore()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["bg"]))
            p.drawEllipse(c, r * .035, r * .035)
            for angle in (35, 215):  # блики: по ним видно вращение
                p.setBrush(QColor(255, 255, 255, 20))
                p.drawPie(QRectF(1, 1, full - 2, full - 2), angle * 16, 28 * 16)
            p.end()
            self.disc.setDevicePixelRatio(ratio)
        return self.disc

    def paint_record(self, p):
        """На паузе обложка сжимается, а пластинка прячется в конверт."""
        box, t = self.art, self.out
        scale = .84 + .16 * t
        side = box.width() * scale
        art = QRectF(box.center().x() - side / 2 - box.width() * .13 * t,
                     box.center().y() - side / 2, side, side)
        disc = side - 18
        p.setPen(Qt.NoPen)
        if t > .01:
            p.save()
            p.translate(art.left() + 9 + side * .35 * t + disc / 2, art.center().y())
            p.rotate(self.spin)
            p.drawPixmap(QPointF(-disc / 2, -disc / 2), self.vinyl(disc if t > .99 else
                                                                   box.width() - 18))
            p.restore()
        for i in range(10):  # мягкая тень
            p.setBrush(QColor(29, 20, 10, 5))
            p.drawRoundedRect(art.adjusted(8 - i * 1.8, 20 - i * 1.2, i * 1.8 - 8, i * 2),
                              18 + i, 18 + i)
        full = max(1, round(box.width() * self.devicePixelRatioF()))
        if self.shown is None or abs(self.shown.width() - full) > 24:
            big = self.cover.scaled(full, full, Qt.KeepAspectRatioByExpanding,
                                    Qt.SmoothTransformation)
            self.shown = big.copy((big.width() - full) // 2, (big.height() - full) // 2, full, full)
        shape = QPainterPath()
        shape.addRoundedRect(art, 18, 18)
        p.save()
        p.setClipPath(shape)
        p.drawImage(art, self.shown)
        p.restore()

    def paint_empty(self, p):
        """Матовое стекло: пластина, коралловый шар и знак «играть»."""
        c = QPointF(self.width() / 2, self.height() / 2 - 60)
        p.setPen(Qt.NoPen)
        p.save()
        p.translate(c)
        p.rotate(-9)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(-60, -52, 94, 98), 22, 22)
        p.restore()
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(c + QPointF(36, -34), 33, 33)
        pane = QRectF(c.x() - 50, c.y() - 22, 110, 80)
        glass_lens(p, pane, 22)
        p.setPen(QPen(QColor(T["fg"]), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        m = pane.center()
        p.setBrush(Qt.NoBrush)
        p.drawPolygon([m + QPointF(-8, -12), m + QPointF(12, 0), m + QPointF(-8, 12)])
        p.setFont(face(24))
        p.setPen(QColor(T["fg"]))
        top = c.y() + 84
        p.drawText(QRectF(0, top, self.width(), 34), Qt.AlignCenter, "Брось сюда музыку или видео")
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(0, top + 38, self.width(), 22), Qt.AlignCenter,
                   "или нажми, чтобы выбрать")
        p.setFont(font(11, False))
        tags = ("MP3 · FLAC · WAV · M4A", "MP4 · MKV · MOV · WEBM", "M3U")
        sizes = [p.fontMetrics().horizontalAdvance(t) + 24 for t in tags]
        x = (self.width() - sum(sizes) - 12) / 2
        for text, size in zip(tags, sizes):
            box = QRectF(x, top + 76, size, 30)
            card(p, box, 12)
            p.setPen(QColor(T["mu"]))
            p.drawText(box, Qt.AlignCenter, text)
            x += size + 6
