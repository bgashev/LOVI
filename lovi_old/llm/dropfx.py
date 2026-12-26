"""Файл над чатом LOVI AI: «живое поле» из точек поверх всего окна."""
import math
import os
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from .. import pace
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
        self.back = None       # снимок окна под полем: чтобы не перерисовывать его каждый кадр
        self.fresh = True      # после сброса снимок обновляется один раз: появилась плашка файла
        self.grid = None
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        pace.tune(self.timer)
        self.timer.timeout.connect(self.tick)
        self.hide()

    # --- что происходит с файлом ------------------------------------------------------
    def enter(self, paths, pos):
        self.ext = os.path.splitext(paths[0])[1][1:5].upper() if paths else ""
        self.at = QPointF(pos)
        self.since, self.dropped, self.left = time.monotonic(), None, None
        self.setGeometry(self.parentWidget().rect())
        self.fresh = True
        self.snapshot()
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
        self.keep(None)

    def snapshot(self):
        """Снять всё, что под полем. Пока снимок на месте, окно под ним не перерисовывается."""
        shown = not self.isHidden()
        if shown:
            self.hide()
        page = self.parentWidget()
        window = page.window()
        self.keep(window.grab(QRect(page.mapTo(window, QPoint(0, 0)), page.size())))
        if shown:
            self.show()
            self.raise_()

    def keep(self, picture):
        self.back = picture
        self.setAttribute(Qt.WA_OpaquePaintEvent, picture is not None)

    def tick(self):
        now = time.monotonic()
        if self.dropped is not None and now - self.dropped > FINISH \
                or self.left is not None and now - self.left > APPEAR:
            return self.stop()
        resized = self.size() != self.parentWidget().size()
        self.setGeometry(self.parentWidget().rect())
        if self.back is not None:
            go = -1.0 if self.dropped is None else now - self.dropped
            if resized or go > 1.9:     # поле гаснет: под ним снова живое окно
                self.keep(None)
            elif go > .2 and self.fresh:
                self.fresh = False
                self.snapshot()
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
        if live <= 0 and self.back is None:
            return
        p = QPainter(self)
        if self.back is not None:
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.drawPixmap(0, 0, self.back)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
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

    def cells(self):
        """Узлы сетки и их случайные числа считаются один раз на размер окна."""
        import numpy as np
        size = (self.width(), self.height())
        if self.grid is None or self.grid[0] != size:
            gy, gx = np.meshgrid(np.arange(10, size[1], GRID), np.arange(10, size[0], GRID),
                                 indexing="ij")
            n = np.arange(1, gx.size + 1)

            def rnd(i):
                v = np.sin(i * 91.7 + 3.1) * 43758.5453
                return v - np.floor(v)

            self.grid = (size, gx.ravel().astype(float), gy.ravel().astype(float),
                         np.nonzero(n % 3 == 0)[0], rnd(n), rnd(n + 1))
        return self.grid[1:]

    def points(self, now, hover, go):
        """Где стоит каждая точка и насколько она горит: всё разом, без цикла по точкам."""
        import numpy as np
        gx, gy, third, r0, r1 = self.cells()
        x = gx + np.sin(now * 1.3 + gy * .05) * 2
        y = gy + np.cos(now * 1.1 + gx * .04) * 2
        dx, dy = x - self.at.x(), y - self.at.y()
        d = np.hypot(dx, dy)
        d[d == 0] = 1
        if go < 0:   # точки расступаются и закручиваются вокруг файла
            e = np.exp(-d * d / 17000) * hover
            near = np.nonzero(e > .002)[0]
            angle = np.arctan2(dy[near], dx[near]) + e[near] * 1.1
            radius = d[near] + e[near] * 70
            x[near] = self.at.x() + np.cos(angle) * radius
            y[near] = self.at.y() + np.sin(angle) * radius
            return x, y, e
        # ударная волна, а каждая третья точка бежит в контур поля
        e = np.exp(-((d - go * 900) / 55) ** 2) * (1 - seg(go, .5, .9))
        x += dx / d * e * 38
        y += dy / d * e * 38
        box = self.rect_of(self.field)
        left, top, wide, high = box.x(), box.y(), box.width(), box.height()
        start = .55 + r0[third] * .4
        k = np.clip((go - start) / (1.45 + r0[third] * .4 - start), 0, 1)
        k = np.where(k < .5, 4 * k ** 3, 1 - (-2 * k + 2) ** 3 / 2)
        q = r1[third] * 2 * (wide + high)
        sides = [q < wide, q < wide + high, q < 2 * wide + high]
        tx = np.select(sides, [left + q, left + wide, left + wide - (q - wide - high)], left)
        ty = np.select(sides, [top, top + q - wide, top + high], top + high - (q - 2 * wide - high))
        x[third] += (tx - x[third]) * k
        y[third] += (ty - y[third]) * k
        e[third] = np.maximum(e[third], k)
        return x, y, e

    def dots(self, p, now, hover, go, live):
        import numpy as np
        if QColor(T["bg"]).lightness() < 128:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
        x, y, e = self.points(now, hover, go)
        colours = [QColor(T["mu"]), *(QColor(c) for c in HOT)]
        tone = np.digitize(e, (.08, .25, .55), right=True)
        big = np.rint((1.7 + e * 3.4) * 2).astype(int)                          # шаг 0.5 px
        lit = np.rint(np.clip(live * (.28 + e * .9), 0, 1) * 32).astype(int)    # шаг 1/32
        key = tone * 10000 + big * 100 + lit
        order = np.argsort(key, kind="stable")
        groups, first = np.unique(key[order], return_index=True)
        p.setPen(Qt.NoPen)
        for code, part in zip(groups.tolist(), np.split(order, first[1:])):
            size = code // 100 % 100 / 2
            colour = QColor(colours[code // 10000])
            colour.setAlphaF(code % 100 / 32)
            p.setBrush(colour)
            half = size / 2
            p.drawRects([QRectF(a - half, b - half, size, size)
                         for a, b in zip(x[part].tolist(), y[part].tolist())])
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
