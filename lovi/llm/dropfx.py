"""Файл над чатом LOVI AI: «живое поле» из точек поверх всего окна."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T
from . import lens

GRID = 19          # шаг точек
APPEAR = 0.35      # за столько поле проявляется
FINISH = 2.6       # секунд длится всё после того, как файл отпустили
HOT = ("#2f8cff", "#7a5cff", "#ff5c39")


def clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v


def seg(t, a, b):
    return clamp((t - a) / (b - a))


def ease(k):
    return 4 * k * k * k if k < .5 else 1 - (-2 * k + 2) ** 3 / 2


def rnd(i):
    s = math.sin(i * 91.7 + 3.1) * 43758.5453
    return s - math.floor(s)


class DropField(QWidget):
    def __init__(self, page, field, slot):
        """field — поле ввода (в него сбегаются точки), slot — куда улетает сам файл."""
        super().__init__(page)
        self.field, self.slot = field, slot
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.at = QPointF()
        self.ext = ""
        self.since = 0.0
        self.dropped = None   # когда отпустили
        self.left = None      # когда увели мимо
        self.taken = True
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.hide()

    # --- что происходит с файлом ------------------------------------------------------
    def enter(self, paths, pos):
        self.ext = os.path.splitext(paths[0])[1][1:5].upper() if paths else ""
        self.at = QPointF(pos)
        self.since, self.dropped, self.left = time.monotonic(), None, None
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.timer.start()

    def move_to(self, pos):
        self.at = QPointF(pos)

    def leave(self):
        if self.isVisible() and self.dropped is None:
            self.left = time.monotonic()

    def drop(self, pos, taken=True):
        """taken — файл действительно приложился; иначе поле просто гаснет."""
        if not self.isVisible():
            return
        self.at, self.taken = QPointF(pos), taken
        if taken:
            self.dropped = time.monotonic()
        else:
            self.leave()

    def stop(self):
        self.timer.stop()
        self.hide()

    def tick(self):
        now = time.monotonic()
        if self.dropped is not None and now - self.dropped > FINISH \
                or self.left is not None and now - self.left > APPEAR:
            return self.stop()
        self.setGeometry(self.parentWidget().rect())
        self.update()

    # --- рисунок ------------------------------------------------------------------------
    def rect_of(self, widget):
        return QRectF(widget.mapTo(self.parentWidget(), widget.rect().topLeft()), widget.size())

    def state(self):
        now = time.monotonic()
        hover = 1 - (1 - clamp((now - self.since) / APPEAR)) ** 3
        if self.left is not None:
            hover *= 1 - clamp((now - self.left) / APPEAR)
        go = -1.0 if self.dropped is None else now - self.dropped
        return now, hover, go

    def paintEvent(self, _):
        now, hover, go = self.state()
        live = hover * (1 if go < 0 else 1 - seg(go, 1.9, FINISH))
        if live <= 0:
            return
        p = QPainter(self)
        p.setClipPath(lens.outline(self))
        veil = QColor(T["bg"])
        veil.setAlphaF(.65 * live)
        p.fillRect(self.rect(), veil)
        self.dots(p, now, hover, go, live)
        fly = 0.0 if go < 0 else ease(seg(go, .35, 1.3))
        if fly < 1:
            end = self.rect_of(self.slot).center() if self.slot.isVisible() \
                else self.rect_of(self.field).center()
            start = 1 + hover * .08
            self.sheet(p, self.at + (end - self.at) * fly, start + (.3 - start) * fly,
                       (1 - seg(fly, .75, 1)) * hover)
        p.end()

    def dots(self, p, now, hover, go, live):
        if QColor(T["bg"]).lightness() < 128:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
        box = self.rect_of(self.field)
        left, top, wide, high = box.x(), box.y(), box.width(), box.height()
        around = 2 * (wide + high)
        colours = [QColor(T["mu"]), *(QColor(c) for c in HOT)]
        fx, fy = self.at.x(), self.at.y()
        fade = 1 - seg(go, .5, .9)
        n = 0
        for gy in range(10, self.height(), GRID):
            for gx in range(10, self.width(), GRID):
                n += 1
                x = gx + math.sin(now * 1.3 + gy * .05) * 2
                y = gy + math.cos(now * 1.1 + gx * .04) * 2
                dx, dy = x - fx, y - fy
                d = math.hypot(dx, dy) or 1
                if go < 0:   # точки расступаются и закручиваются вокруг файла
                    e = math.exp(-d * d / 17000) * hover
                    if e > .002:
                        a = math.atan2(dy, dx) + e * 1.1
                        r = d + e * 70
                        x, y = fx + math.cos(a) * r, fy + math.sin(a) * r
                else:        # ударная волна, а каждая третья точка бежит в контур поля
                    e = math.exp(-((d - go * 900) / 55) ** 2) * fade
                    x += dx / d * e * 38
                    y += dy / d * e * 38
                    if n % 3 == 0:
                        start = .55 + rnd(n) * .4
                        k = ease(seg(go, start, 1.45 + rnd(n) * .4))
                        q = rnd(n + 1) * around
                        if q < wide:
                            tx, ty = left + q, top
                        elif q < wide + high:
                            tx, ty = left + wide, top + q - wide
                        elif q < 2 * wide + high:
                            tx, ty = left + wide - (q - wide - high), top + high
                        else:
                            tx, ty = left, top + high - (q - 2 * wide - high)
                        x, y = x + (tx - x) * k, y + (ty - y) * k
                        e = max(e, k)
                size = 1.7 + e * 3.4
                colour = colours[3 if e > .55 else 2 if e > .25 else 1 if e > .08 else 0]
                colour.setAlphaF(clamp(live * (.28 + e * .9)))
                p.fillRect(QRectF(x - size / 2, y - size / 2, size, size), colour)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    def sheet(self, p, centre, scale, alpha):
        """Листок с загнутым уголком и расширением файла."""
        if scale <= 0 or alpha <= 0:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(clamp(alpha))
        p.translate(centre)
        p.scale(scale, scale)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 55))
        p.drawRoundedRect(QRectF(-44, -48, 88, 112), 14, 14)
        p.setBrush(QColor("#fffdf9"))
        p.drawRoundedRect(QRectF(-44, -56, 88, 112), 14, 14)
        fold = QPainterPath(QPointF(18, -56))
        fold.lineTo(44, -30)
        fold.lineTo(18, -30)
        p.fillPath(fold, QColor("#e4ddd2"))
        p.setBrush(QColor("#cfc8bd"))
        for i in range(4):
            p.drawRoundedRect(QRectF(-28, -18 + i * 14, 32 if i == 3 else 56, 6), 3, 3)
        if self.ext:
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(-28, 30, 42, 18), 6, 6)
            p.setPen(QColor(T["on"]))
            p.setFont(font(11))
            p.drawText(QRectF(-28, 30, 42, 18), Qt.AlignCenter, self.ext)
        p.restore()
