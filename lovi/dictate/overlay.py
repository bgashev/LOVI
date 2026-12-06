"""Плашка «слушаю» и анимации ввода поверх всего экрана. Цвета: индиго, как у поля диктовки."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QCursor, QFontMetrics, QGuiApplication, QLinearGradient,
                           QPainter, QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget

from ..llm import sky, swarm
from ..parts import font

APPEARS = (("swarm", "Рой"), ("fog", "Туман"), ("ribbon", "Лента"), ("circle", "Круг в капсулу"),
           ("sparks", "Искры"))
VIEWS = (("plaque", "Плашка"), ("edges", "Края экрана"), ("aurora", "Аврора сверху"))
TYPES = (("swarm", "Рой"), ("blur", "Печать с размытием"), ("dust", "Пиксельная пыль"),
         ("flash", "Вспышка цвета"), ("decode", "Расшифровка"))
CAPSULE = (260, 54)
LETTERS = "абвгдежзиклмнопрстуфхцчшэюя"


def ease(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


def back(x):
    x = max(0.0, min(1.0, x)) - 1
    return 1 + 2.4 * x ** 3 + 1.4 * x ** 2


def tint(colour, alpha):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


class Overlay(QWidget):
    def __init__(self, parent=None):
        """Без parent — окно поверх всего экрана; с parent — то же внутри страницы настроек."""
        self.embedded = parent is not None
        if self.embedded:
            super().__init__(parent)
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
        else:
            super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                             | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
                             | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.view, self.appear, self.speed = "plaque", "swarm", 1.0
        self.mode, self.caption = "off", "Слушаю…"
        self.shown = self.goal = 0.0
        self.level = self.loud = 0.0
        self.born = self.last = time.monotonic()
        self.cloud = swarm.Cloud(200)
        self.seeds = [(random.random() * 6.28, .6 + random.random() * .4, random.random())
                      for _ in range(80)]
        self.bits = []
        self.note, self.note_until, self.warn, self.note_share = "", 0.0, False, 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)

    # --- управление ---------------------------------------------------------------------
    def colours(self):
        return tuple(QColor(c) for c in sky.light())

    def open_screen(self):
        if self.embedded:
            self.setGeometry(self.parentWidget().rect())
            self.show()
            self.clock.start()
            return
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self.clock.start()

    def begin(self):
        self.open_screen()
        self.mode, self.caption, self.goal = "listen", "Слушаю…", 1.0
        self.born = time.monotonic()
        self.shown = 0.0

    def work(self):
        self.mode, self.caption = "work", "Распознаю…"

    def typing(self):
        self.mode, self.caption = "type", "Печатаю…"

    def leave(self):
        self.mode, self.goal = "off", 0.0

    def notice(self, text, warn=False):
        if not self.isVisible():
            self.open_screen()
        self.note, self.warn = text, warn
        self.note_until = time.monotonic() + 2.4

    def hear(self, level):
        self.level = min(1.0, level * 14)

    def source(self):
        size = self.size()
        return QPointF(size.width() / 2, size.height() - 96 + CAPSULE[1] / 2)

    # --- эффекты ввода ------------------------------------------------------------------
    def effect(self, style, point, word):
        """Запускает эффект у курсора ввода; возвращает, через сколько мс вставлять слово."""
        spot = QPointF(point) if self.embedded else QPointF(point - self.geometry().topLeft())
        width = min(320, QFontMetrics(font(15, False)).horizontalAdvance(word) + 10)
        now, k = time.monotonic(), 1 / max(.3, self.speed)
        rnd = random.random
        if style == "swarm":
            start = self.source() if self.view == "plaque" else QPointF(self.width() / 2,
                                                                       self.height() - 50)
            for _ in range(24 + len(word) * 4):
                self.bits.append({"k": "fly", "t": now + rnd() * .16 * k, "life": .5 * k,
                                  "a": start + QPointF((rnd() - .5) * 60, (rnd() - .5) * 20),
                                  "b": QPointF(spot.x() + rnd() * width, spot.y() - 9 + rnd() * 8),
                                  "lift": 70 + rnd() * 70, "c": int(rnd() * 3), "s": 1.4 + rnd() * 1.8})
            return int(580 * k)
        if style == "blur":
            self.bits.append({"k": "bloom", "t": now, "life": .55 * k, "p": spot + QPointF(width / 2, -9),
                              "r": max(40, width * .6)})
            return int(130 * k)
        if style == "dust":
            for _ in range(36 + len(word) * 4):
                self.bits.append({"k": "dust", "t": now + rnd() * .12 * k, "life": .42 * k,
                                  "a": spot + QPointF((rnd() - .5) * 150, (rnd() - .5) * 110),
                                  "b": QPointF(spot.x() + rnd() * width, spot.y() - 4 - rnd() * 10),
                                  "c": int(rnd() * 3)})
            return int(440 * k)
        if style == "flash":
            self.bits.append({"k": "flash", "t": now, "life": .7 * k, "p": spot + QPointF(width / 2, -9),
                              "r": max(50, width)})
            return int(160 * k)
        self.bits.append({"k": "decode", "t": now, "life": .4 * k, "p": spot, "n": len(word),
                          "w": word})
        return int(400 * k)

    # --- кадр ---------------------------------------------------------------------------
    def tick(self):
        now = time.monotonic()
        dt, self.last = min(.05, now - self.last), now
        self.shown += (self.goal - self.shown) * min(1.0, dt * (9 if self.goal else 7))
        self.loud += (self.level - self.loud) * min(1.0, dt * 12)
        self.level *= .9
        self.note_share += ((1.0 if now < self.note_until else 0.0) - self.note_share) * min(1.0, dt * 10)
        self.bits = [b for b in self.bits if now - b["t"] < b["life"] + .05]
        self.cloud.advance("hear")
        if (self.goal == 0.0 and self.shown < .02 and not self.bits and self.note_share < .02
                and now > self.note_until):
            self.clock.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        light, main, near = self.colours()
        now = time.monotonic()
        if self.shown > .01:
            pulse = .5 + .5 * math.sin(now * 5) if self.mode == "work" else 1.0
            strength = self.shown * (.3 + .55 * self.loud if self.mode == "listen" else .3 + .25 * pulse)
            if self.view == "plaque":
                self.paint_plaque(p, light, main, near)
            elif self.view == "edges":
                self.paint_edges(p, light, main, near, strength)
            else:
                self.paint_aurora(p, light, main, near, strength, now)
        for bit in self.bits:
            self.paint_bit(p, bit, now, light, main, near)
        if self.note_share > .01:
            self.paint_note(p)
        p.end()

    def paint_edges(self, p, light, main, near, strength):
        w, h = self.width(), self.height()
        depth = min(150, h * .4)
        for rect, a, b, colour in ((QRectF(0, 0, w, depth), (0, 0), (0, depth), near),
                                   (QRectF(0, h - depth, w, depth), (0, h), (0, h - depth), main),
                                   (QRectF(0, 0, depth * .7, h), (0, 0), (depth * .7, 0), light),
                                   (QRectF(w - depth * .7, 0, depth * .7, h), (w, 0), (w - depth * .7, 0), light)):
            grad = QLinearGradient(*a, *b)
            grad.setColorAt(0, tint(colour, strength))
            grad.setColorAt(1, tint(colour, 0))
            p.fillRect(rect, grad)

    def paint_aurora(self, p, light, main, near, strength, now):
        w = self.width()
        for k, (share, colour) in enumerate(((.22, main), (.5, near), (.78, light))):
            x = w * (share + .13 * math.sin(now * .8 + k * 2.1))
            radius = (240 + 110 * self.loud + 30 * math.sin(now * 1.3 + k)) * max(.45, min(1.0, self.height() / 700))
            grad = QRadialGradient(QPointF(x, -30), radius)
            grad.setColorAt(0, tint(colour, strength * 1.25))
            grad.setColorAt(1, tint(colour, 0))
            p.fillRect(QRectF(0, 0, w, radius + 30), grad)

    def paint_plaque(self, p, light, main, near):
        age = (time.monotonic() - self.born) * self.speed
        u = min(1.0, age / .75)
        cx, cy = self.width() / 2, self.height() - 96 + CAPSULE[1] / 2
        w, h = CAPSULE
        alpha, scale, dy, width = self.shown, 1.0, 0.0, float(w)
        if self.appear == "swarm":
            for angle, reach, delay in self.seeds:
                s = ease(u / .65 - delay * .2)
                if s < 1:
                    r = 230 * reach * (1 - s)
                    p.setBrush(tint(light, (1 - s) * .9))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(QPointF(cx + math.cos(angle) * r, cy + math.sin(angle) * r * .6), 2, 2)
            alpha *= ease((u - .45) / .55)
            scale = .82 + .18 * ease((u - .45) / .55)
        elif self.appear == "fog":
            alpha *= ease(u)
            scale = 1.22 - .22 * ease(u)
            halo = QRadialGradient(QPointF(cx, cy), 220 - 110 * ease(u))
            halo.setColorAt(0, tint(light, .55 * (1 - u) * self.shown))
            halo.setColorAt(1, tint(light, 0))
            p.fillRect(QRectF(cx - 240, cy - 160, 480, 320), halo)
        elif self.appear == "ribbon":
            dy = (1 - back(u)) * 90
            alpha *= ease(u * 2)
        elif self.appear == "circle":
            width = h + (w - h) * back(u)
            alpha *= ease(u * 3)
        else:
            for angle, reach, delay in self.seeds[:50]:
                s = ease((u - delay * .25) / .7)
                if 0 < s < 1:
                    r = 20 + 150 * reach * s
                    p.setBrush(tint(light, (1 - s) * .9))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(QPointF(cx + math.cos(angle) * r, cy + math.sin(angle) * r * .55), 2.2, 2.2)
            scale = .45 + .55 * back(u)
            alpha *= ease(u * 4)
        p.save()
        p.translate(cx, cy + dy)
        p.scale(scale, scale)
        p.setOpacity(max(0.0, min(1.0, alpha)))
        rect = QRectF(-width / 2, -h / 2, width, h)
        p.setPen(QPen(tint(main, .55), 1.2))
        p.setBrush(QColor("#1D1B18"))
        p.drawRoundedRect(rect, h / 2, h / 2)
        p.setClipRect(rect)
        self.cloud.paint(p, QPointF(rect.left() + 28, 0), 15, 1.0, (light, main, near))
        p.setPen(QColor("#F5F1EA"))
        p.setFont(font(13, False))
        p.drawText(QRectF(rect.left() + 56, -h / 2, 110, h), Qt.AlignVCenter, self.caption)
        for i in range(7):
            bar = 4 + abs(math.sin(time.monotonic() * 9 + i * 1.3)) * 16 * (.15 + self.loud) \
                if self.mode == "listen" else 4 + 2 * (i % 2)
            p.setPen(Qt.NoPen)
            p.setBrush(main if i % 2 else light)
            p.drawRoundedRect(QRectF(rect.right() - 76 + i * 9, -bar / 2, 4, bar), 2, 2)
        p.restore()

    def paint_bit(self, p, bit, now, light, main, near):
        u = (now - bit["t"]) / bit["life"]
        if u < 0 or u > 1:
            return
        palette = (light, main, near)
        p.setPen(Qt.NoPen)
        if bit["k"] == "fly":
            e = ease(u)
            a, b = bit["a"], bit["b"]
            x = a.x() + (b.x() - a.x()) * e
            y = a.y() + (b.y() - a.y()) * e - bit["lift"] * math.sin(e * math.pi)
            p.setBrush(tint(palette[bit["c"]], min(1.0, u * 4) * (1 - u * .3)))
            p.drawEllipse(QPointF(x, y), bit["s"], bit["s"])
        elif bit["k"] == "dust":
            e = ease(u)
            a, b = bit["a"], bit["b"]
            p.setBrush(tint(palette[bit["c"]], min(1.0, u * 3) * (1 - u * .4)))
            p.drawRect(QRectF(a.x() + (b.x() - a.x()) * e - 1.5, a.y() + (b.y() - a.y()) * e - 1.5, 3, 3))
        elif bit["k"] in ("bloom", "flash"):
            bright = bit["k"] == "flash"
            radius = bit["r"] * (.3 + .9 * ease(u))
            grad = QRadialGradient(bit["p"], radius)
            grad.setColorAt(0, tint(near if bright else light, (.85 if bright else .55) * (1 - u)))
            grad.setColorAt(.5, tint(main, .35 * (1 - u)))
            grad.setColorAt(1, tint(main, 0))
            p.setBrush(grad)
            p.drawEllipse(bit["p"], radius, radius)
            if bright:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(tint(light, .7 * (1 - u)), 2))
                p.drawEllipse(bit["p"], radius * .55, radius * .55)
        else:
            p.setFont(font(16, True))
            p.setPen(tint(main, 1 - u * .5))
            text = "".join(c if (u > .75 and i < len(bit["w"]) * (u - .75) * 4) else
                           random.choice(LETTERS) for i, c in enumerate(bit["w"]))
            p.drawText(bit["p"] + QPointF(0, -3), text)

    def paint_note(self, p):
        w, h = 320, 46
        cx, cy = self.width() / 2, self.height() - 100 + (1 - ease(self.note_share)) * 30
        rect = QRectF(cx - w / 2, cy - h / 2, w, h)
        p.setOpacity(self.note_share)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F5A524" if self.warn else "#1D1B18"))
        p.drawRoundedRect(rect, h / 2, h / 2)
        p.setPen(QColor("#1D1B18" if self.warn else "#F5F1EA"))
        p.setFont(font(13, False))
        p.drawText(rect, Qt.AlignCenter, self.note)
        p.setOpacity(1.0)
