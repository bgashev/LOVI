"""Плеер: сцена с обложкой или кадром, ползунки и боковая панель."""
import hashlib
import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout,
                               QWidget)

from ..editor.controls import IconButton
from ..loader import card
from ..parts import font
from ..toolparts import paint_field, painter
from ..typeface import DISPLAY
from ..widgets import T, button, reduced_motion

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


def face(size):
    item = QFont(DISPLAY)
    item.setPixelSize(size)
    item.setWeight(QFont.ExtraBold)
    return item


LONG = 240          # длиннее ползунок не бывает нигде: через весь экран его неудобно вести. Сторож: tests/test_sliders.py
NAME, VALUE = 196, 128  # столбец названия (ползунки в плашке стоят ровно друг под другом) и место под значение


class Fader(QWidget):
    """Подпись, значение и ползунок «Стекло» под ними. В широком месте — одной строкой: слово слева, короткий ползунок справа."""
    valueChanged = Signal(int)

    def __init__(self, title, low, high, value, show, changed):
        super().__init__()
        self.title, self.low, self.high, self.show_ = title, low, high, show
        self.mark = ""                  # значок перед подписью
        self.now, self.home, self.held = value, value, False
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

    def wide(self):
        return self.width() > LONG + 80

    def groove(self):
        """Где дорожка: под словами во всю узкую плашку или справа в строке."""
        return QRectF(self.width() - LONG, 12, LONG, 26) if self.wide() else QRectF(0, 22, self.width(), 26)

    def take(self, x):
        lane = self.groove()
        share = (x - lane.left() - 22) / max(1, lane.width() - 44)
        self.setValue(round(self.low + max(0.0, min(1.0, share)) * (self.high - self.low)))

    def mousePressEvent(self, event):
        self.held = event.position().x() >= self.groove().left() - 6          # щелчок по слову значение не трогает
        if self.held:
            self.take(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self.held:
            self.take(event.position().x())

    def mouseDoubleClickEvent(self, _):
        self.setValue(self.home)

    def wheelEvent(self, event):
        """В прокрутке колесо листает страницу, а не крутит настройку, мимо которой едет мышь."""
        above = self.parentWidget()
        while above is not None:
            if isinstance(above, QAbstractScrollArea):
                return event.ignore()
            above = above.parentWidget()
        self.setValue(self.now + (1 if event.angleDelta().y() > 0 else -1))

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        left, lane = 0, self.groove()
        p.save()
        if self.wide():
            p.translate(0, 16)
        if self.mark:
            if ":" in self.mark:                        # «d:gap»: значок из общего набора
                from ..hotkey import art
                art.sign(p, self.mark, QRectF(0, 1, 16, 16), T["mu"], 2)
            else:
                from ..screenrec.tiles import icon
                icon(p, self.mark, QPointF(8, 9), T["mu"], 16)
            p.setPen(QColor(T["mu"]))
            left = 23
        p.drawText(QRectF(left, 0, self.width() - left, 18), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(font(12))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, 0, self.width() - (LONG + 14 if self.wide() else 0), 18), Qt.AlignRight | Qt.AlignVCenter,
                   self.show_(self.now))
        p.restore()
        from ..showcase import glass_lens
        groove = lane                                   # эталон «Стекло»: дорожка, тонкая линия и матовая линза
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(groove, 13, 13)
        x = lane.left() + 22 + (lane.width() - 44) * (self.now - self.low) / max(1, self.high - self.low)
        p.setBrush(QColor(T["ac"]))
        if self.now > self.low:
            p.drawRoundedRect(QRectF(lane.left() + 13, lane.top() + 11, x - lane.left() - 13, 4), 2, 2)
        glass_lens(p, QRectF(x - 19, lane.top() + 3, 38, 20), 10)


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
    closed = Signal()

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
        self.shut = IconButton("close", "Скрыть", "Esc", self.closed.emit, still=True)
        head.addSpacing(4)
        head.addWidget(self.shut)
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

    def rename(self, key, title):
        _, side, page = self.known[key]
        self.known[key] = title, side, page
        if self.pages.currentWidget() is page:
            self.title.setText(title)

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
    """Тело плеера. Музыка: обложка посреди пустого окна, её смахивают к соседней песне.
    Видео: только кадр. Кнопок здесь нет, они на капсуле (capsule.py)."""
    clicked = Signal()
    doubled = Signal()
    wheeled = Signal(int)
    asked = Signal()
    swiped = Signal(int)
    HEAD = 52       # полоса названия над видео

    def __init__(self):
        super().__init__()
        self.title, self.line, self.mode = "", "", "empty"
        self.cover, self.near = None, {}         # near: {-1: QImage, 1: QImage} — обложки соседей
        self.ready, self.playing, self.side, self.full = {}, False, False, False
        self.slide, self.pace, self.goal, self.grab = 0.0, 0.0, None, None   # сдвиг в долях шага
        self.loud, self.beat, self.press = 0.0, 0.0, 1.0
        self.video = self.panel = None
        self.stamp = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.setAccessibleName("Обложка")
        self.sized, self.shade = 0.0, None
        self.settle = QTimer(self)              # окно перестали тянуть: обложка снова точно по пикселям
        self.settle.setSingleShot(True)
        self.settle.setInterval(170)
        self.settle.timeout.connect(self.update)

    # --- что показываем ------------------------------------------------------
    def set_track(self, title, line, cover):
        self.title, self.line = title, line
        self.cover = cover if cover is not None and not cover.isNull() else made_art(title)
        self.ready = {}
        self.update()

    def set_playing(self, playing):
        self.playing = playing
        self.run()

    def run(self):
        """В покое не рисуем ничего; дышит обложка — 30 кадров, едет — сколько успевает экран."""
        moving = self.goal is not None or self.slide or self.grab
        self.timer.setInterval(8 if moving else 33)
        if not self.timer.isActive():
            self.stamp = time.monotonic()
            self.timer.start()

    def step_wide(self):
        return min(self.body().width() * .5, 520.0)

    def tick(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        calm = 1 - math.exp(-7 * passed)
        self.press += ((1.0 if self.playing else .965) - self.press) * calm
        self.beat += ((self.loud if self.playing else 0.0) - self.beat) * calm
        if not self.grab and (self.goal is not None or self.slide):
            to = self.goal or 0.0
            self.pace += ((to - self.slide) * 165 - self.pace * 24) * passed
            self.slide += self.pace * passed
            if self.goal is not None and (abs(to - self.slide) < .004 or (self.slide - to) * to > 0):
                self.land()
            elif self.goal is None and abs(self.slide) < .001 and abs(self.pace) < .02:
                self.slide = self.pace = 0.0
        if self.mode == "music" and self.isVisible() and now - self.sized > .05:      # пока окно тянут, рисует само окно
            self.update()
        if not self.playing and not self.grab and self.goal is None and not self.slide \
                and abs(self.press - .965) < .001 and self.beat < .002:
            self.timer.stop()

    def push(self, direction):
        """Сменить песню плавно; повторное нажатие не ждёт конца движения."""
        if self.goal is not None:
            self.land()
        if self.mode != "music" or reduced_motion() or not self.isVisible():
            return self.swiped.emit(direction)
        self.goal = -float(direction)
        self.run()

    def land(self):
        direction = 1 if (self.goal or 0) < 0 else -1
        self.slide, self.pace, self.goal = 0.0, 0.0, None
        self.swiped.emit(direction)

    # --- мышь ----------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            return self.asked.emit()
        if event.button() != Qt.LeftButton or event.position().y() < self.HEAD:
            return event.ignore()
        if self.goal is not None:
            self.land()
        self.grab = {"at": event.position().x(), "slide": self.slide, "last": event.position().x(),
                     "t": time.monotonic(), "v": 0.0, "far": 0.0}

    def mouseMoveEvent(self, event):
        g = self.grab
        if not g:
            return event.ignore()
        x, now = event.position().x(), time.monotonic()
        g["v"] = g["v"] * .6 + (x - g["last"]) / max(.001, now - g["t"]) * .4
        g["last"], g["t"] = x, now
        g["far"] = max(g["far"], abs(x - g["at"]))
        if self.mode == "music" and g["far"] > 4:
            self.slide = g["slide"] + (x - g["at"]) / self.step_wide() * (1 if self.near else .25)
            self.run()

    def mouseReleaseEvent(self, event):
        g, self.grab = self.grab, None
        if not g:
            return event.ignore()
        if g["far"] <= 4:       # музыку мимо кнопки случайно не остановить; видео ставят на паузу нажатием на кадр
            return self.clicked.emit() if self.mode != "music" else None
        self.pace = g["v"] / self.step_wide() if time.monotonic() - g["t"] < .09 else 0.0
        far = self.slide + self.pace * .18
        if self.near and abs(far) > .28:
            self.goal = math.copysign(1.0, far)
        self.run()

    def mouseDoubleClickEvent(self, event):
        if event.position().y() < self.HEAD:
            return event.ignore()
        self.doubled.emit()

    def wheelEvent(self, event):
        if event.angleDelta().y():
            self.wheeled.emit(5 if event.angleDelta().y() > 0 else -5)

    # --- расстановка ---------------------------------------------------------
    def resizeEvent(self, _):
        self.sized = time.monotonic()
        self.settle.start()
        self.arrange()

    def panel_wide(self):
        return min(self.width() - 24, max(300, min(380, round(self.width() * .34))))

    def body(self):
        """Место, что осталось слева от панели: по нему встают кадр, обложка и капсула."""
        wide = self.width()
        if self.side and wide >= NARROW:
            wide -= self.panel_wide() + 10
        return QRect(0, 0, wide, self.height())

    def film(self):
        top = 0 if self.full else self.HEAD
        return self.body().adjusted(0, top, 0, 0)

    def arrange(self):
        if self.video is None:
            return
        self.video.setVisible(self.mode == "video")
        if self.mode == "video":
            self.video.setGeometry(self.film())
        self.panel.setVisible(self.side)
        if self.side:
            wide = self.panel_wide()
            self.panel.setGeometry(self.width() - wide - 6, self.HEAD, wide, self.height() - self.HEAD - 4)
            self.panel.raise_()
        self.update()

    # --- рисование -----------------------------------------------------------
    def paintEvent(self, _):
        p = painter(self)
        if self.mode == "video":
            return p.fillRect(self.rect(), QColor("#000000"))
        p.fillRect(self.rect(), QColor(T["bg"]))
        if self.mode == "empty":
            return paint_field(p, self, "cut:play", "Брось сюда музыку или видео",
                               area=self.rect().adjusted(14, self.HEAD, -14, -14))
        body = QRectF(self.body())
        p.setClipRect(body)
        side = max(140.0, min(400.0, body.height() * .48, body.width() * .62))
        middle = QPointF(body.center().x(), max(self.HEAD + side / 2 + 8, body.height() * .43))
        order = sorted((-1, 0, 1), key=lambda d: -abs(d + self.slide))
        for d in order:
            cover = self.near.get(d) if d else self.cover
            if cover is not None and (d == 0 or self.near):
                self.sleeve(p, d, d + self.slide, cover, middle, side)
        shown = 1 - min(1.0, abs(self.slide) * 2.4)
        if shown > .01:
            p.setOpacity(shown)
            room = QRectF(body.x() + 20, middle.y() + side / 2 + 24, body.width() - 40, 32)
            p.setFont(face(24 if self.height() >= 640 else 20))
            p.setPen(QColor(T["fg"]))
            p.drawText(room, Qt.AlignCenter, p.fontMetrics().elidedText(self.title, Qt.ElideRight, round(room.width())))
            p.setFont(font(14, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(room.translated(0, 31).adjusted(0, 0, 0, -8), Qt.AlignCenter,
                       p.fontMetrics().elidedText(self.line, Qt.ElideRight, round(room.width())))

    def picture(self, key, cover, side, soft):
        """Обложка нужного размера со скруглением; у соседей ещё и размытая. Готовится один раз."""
        ratio = self.devicePixelRatioF()
        full = max(1, round(side * ratio))
        name = (key, cover.cacheKey(), full, soft)
        if name not in self.ready and time.monotonic() - self.sized < .16:       # окно тянут: берём готовую и растягиваем
            near = [n for n in self.ready if n[:2] == name[:2] and n[3] == soft]
            if near:
                return self.ready[min(near, key=lambda n: abs(n[2] - full))]
        if name not in self.ready:
            if len(self.ready) > 12:
                self.ready.clear()
            small = 26 if soft else full
            image = cover.scaled(small, small, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            image = image.copy((image.width() - small) // 2, (image.height() - small) // 2, small, small)
            if soft:
                for step in (4, 2, 1):
                    image = image.scaled(full // step, full // step, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            made = QPixmap(full, full)
            made.fill(Qt.transparent)
            p = painter(made)
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(0, 0, full, full), 22 * ratio, 22 * ratio)
            p.setClipPath(shape)
            p.drawImage(0, 0, image)
            p.end()
            made.setDevicePixelRatio(ratio)
            self.ready[name] = made
        return self.ready[name]

    def shadow(self):
        if self.shade is None:
            self.shade = QPixmap(488, 488)
            self.shade.fill(Qt.transparent)
            p = painter(self.shade)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 5))
            for i in range(16):
                p.drawRoundedRect(QRectF(44, 44, 400, 400).adjusted(14 - i * 2, 26 - i, i * 2 - 14, 4 + i * 2), 24 + i, 24 + i)
            p.end()
        return self.shade

    def sleeve(self, p, key, far, cover, middle, side):
        """Конверт: в середине дышит с музыкой, сбоку меньше, прозрачнее и размыт."""
        away = min(1.0, abs(far))
        if abs(far) > 1.9:
            return
        scale = (1 - .34 * away) * (1 + .022 * self.beat * (1 - away)) * (self.press + (1 - self.press) * away)
        p.save()
        p.translate(middle.x() + far * self.step_wide(), middle.y())
        p.rotate(far * 5)
        p.scale(scale, scale)
        box = QRectF(-side / 2, -side / 2, side, side)
        if away < 1:            # мягкая тень: готовая картинка
            p.setOpacity(1 - away)
            grow = side / 400 * 44
            p.drawPixmap(box.adjusted(-grow, -grow, grow, grow), self.shadow(), QRectF(0, 0, 488, 488))
        shown = 1 - .72 * away
        sharp = max(0.0, 1 - away * 2.2)
        p.setOpacity(shown)
        art = self.picture(key, cover, side, True)
        p.drawPixmap(box, art, QRectF(art.rect()))
        if sharp > .01:
            p.setOpacity(shown * sharp)
            art = self.picture(key, cover, side, False)
            p.drawPixmap(box, art, QRectF(art.rect()))
        p.restore()
