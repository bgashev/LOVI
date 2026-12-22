"""Две анимации разбора: «Звёздная пыль» (слушаем файл) и «Нотный луч» (пишем ноты).

Обе крутятся, пока идёт настоящая работа, а потом перетекают в готовый экран:
пыль складывается в волну, нотный стан растворяется в листе. Щелчок пропускает финал."""
import math

import numpy as np
from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..studio import face, text
from ..widgets import T

NIGHT = QColor("#151311")


def ease(x):
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def clip(x):
    return max(0.0, min(1.0, x))


class Show(QWidget):
    """Общее: часы, «подожди конца», затем финальный переход и done."""
    least, outro = 1.4, 1.6

    def __init__(self, parent):
        super().__init__(parent)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.share, self.caption, self.line = 0.0, "", ""
        self.ready, self.since, self.done, self.cancel = False, None, None, None
        self.hide()

    def start(self, line, cancel=None):
        self.line, self.cancel = line, cancel
        self.share, self.caption, self.ready, self.since = 0.0, "", False, None
        self.setGeometry(self.parentWidget().rect())
        self.clock.start()
        self.timer.start()
        self.show()
        self.raise_()
        self.setFocus()

    def progress(self, share, caption):
        self.share, self.caption = share, caption

    def finish(self, done=None):
        """Работа готова: как только анимация побыла достаточно, переходим к результату."""
        self.ready, self.done = True, done

    def stop(self):
        self.timer.stop()
        self.hide()
        done, self.done = self.done, None
        if done:
            done()

    def seconds(self):
        return self.clock.elapsed() / 1000

    def away(self):
        """Сколько прошло финального перехода, 0…1."""
        return 0.0 if self.since is None else clip((self.seconds() - self.since) / self.outro)

    def tick(self):
        if self.ready and self.since is None and self.seconds() >= self.least:
            self.since = self.seconds()
        if self.away() >= 1:
            return self.stop()
        self.update()

    def mousePressEvent(self, event):
        if self.ready:
            self.stop()
        elif self.cancel and self.stop_box().contains(event.position()):
            self.cancel()

    def stop_box(self):
        return QRectF(self.width() / 2 - 65, self.height() - 66, 130, 40)

    def words(self, p, y, ink, alpha):
        p.setOpacity(alpha)
        wide = self.width()
        text(p, QRectF(0, y, wide, 28), self.caption or "Слушаю", 18, ink, 900, True)
        text(p, QRectF(40, y + 30, wide - 80, 20), self.line, 12, T["mu"], 500, elide=True)
        bar = QRectF(wide / 2 - 140, y + 62, 280, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(128, 128, 128, 60))
        p.drawRoundedRect(bar, 2.5, 2.5)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(5.0, 280 * clip(self.share)), 5), 2.5, 2.5)
        if self.cancel and not self.ready:
            box = self.stop_box()
            p.setBrush(QColor(128, 128, 128, 50))
            p.drawRoundedRect(box, 20, 20)
            text(p, box, "Остановить", 13, ink, 700)
        p.setOpacity(1)


class StarDust(Show):
    """Галактика пульсирует, пока идёт разбор, а потом ссыпается в волну трека."""
    COUNT = 1500

    def __init__(self, parent):
        super().__init__(parent)
        rng = np.random.default_rng(7)
        self.seed = rng.random((6, self.COUNT))
        self.target = None  # (QRectF волны, высоты 0…1)

    def land(self, rect, wave, done=None):
        """Куда ссыпаться: прямоугольник волны на готовом экране."""
        self.target = (QRectF(rect), np.asarray(wave, float))
        self.finish(done)

    def places(self, t, away):
        s0, s1, s2, s3, s4, s5 = self.seed
        w, h = self.width(), self.height()
        centre_y = h * .4
        orbit = 40 + s1 * min(w * .4, 460)
        angle = s0 * math.tau + (.25 + (1 - s1) * 1.1) * t
        pull = 1 - (1 - clip(t / .9)) ** 3
        beat = (1 - (t * 2.0) % 1) ** 3
        x = w / 2 + np.cos(angle) * orbit * pull * (1 + .07 * beat)
        y = centre_y + np.sin(angle) * orbit * .42 * pull + np.sin(angle * 3 + t * 4) * 12
        landed = np.zeros(self.COUNT)
        if away and self.target:
            rect, wave = self.target
            bars = 260
            index = np.arange(self.COUNT) % bars
            level = wave[(index * len(wave) // bars).clip(0, len(wave) - 1)]
            tx = rect.x() + (index + s2) / bars * rect.width()
            ty = rect.center().y() + (s3 - .5) * np.maximum(2, level * rect.height())
            k = np.clip(away * 1.6 - index / bars * .6, 0, 1)
            k = np.where(k < .5, 4 * k ** 3, 1 - (-2 * k + 2) ** 3 / 2)
            x = x + (tx - x) * k + np.sin(k * math.pi) * (s4 - .5) * 170
            y = y + (ty - y) * k - np.sin(k * math.pi) * 90 * s5
            landed = k
        return x, y, landed, beat

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t, away = self.seconds(), self.away()
        dark = 1 - ease(clip((away - .2) / .8))
        night = QColor(NIGHT)
        night.setAlphaF(dark)
        p.setPen(Qt.NoPen)
        p.setBrush(night)
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        w, h = self.width(), self.height()
        calm = 1 - clip(away / .3)
        x, y, landed, beat = self.places(t, away)
        if calm:
            glow = QRadialGradient(w / 2, h * .4, 110 + beat * 46)
            inner = QColor(T["ac"])
            inner.setAlpha(int(200 * calm))
            outer = QColor(T["ac"])
            outer.setAlpha(0)
            glow.setColorAt(0, inner)
            glow.setColorAt(1, outer)
            p.setBrush(glow)
            p.drawEllipse(QPointF(w / 2, h * .4), 170, 170)
        fade = 1 - clip((away - .85) / .15)
        sizes = 1.6 + self.seed[4] * 2.6
        colours = (QColor(T["ac"]), QColor("#F5F1EB"), QColor("#FFD1C2"))
        for group, colour in enumerate(colours):
            for settled in (False, True):
                pick = (np.arange(self.COUNT) % 7 % 3 == group) & ((landed > .9) == settled)
                if not pick.any():
                    continue
                paint = QColor(T["mu"]) if settled else QColor(colour)
                paint.setAlphaF((.85 if group == 0 else .6) * fade)
                p.setBrush(paint)
                p.drawRects([QRectF(a, b, s, s) for a, b, s in
                             zip(x[pick].tolist(), y[pick].tolist(), sizes[pick].tolist())])
        self.words(p, h * .4 + min(210, h * .25), "#FFFFFF", calm)
        p.end()


class NoteBeam(Show):
    """Луч идёт по нотному стану и оставляет за собой ноты и аккорды."""
    least, outro = 2.6, .7
    LINES = (3, 1, 2, 4, 0, 2, 3, 1)

    def __init__(self, parent):
        super().__init__(parent)
        self.chords = ["C"]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        t, away = self.seconds(), self.away()
        p.setOpacity(1 - ease(away))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        w, h = self.width(), self.height()
        left, right, top = 70.0, w - 70.0, h * .34
        draw = 1 - (1 - clip(t / .7)) ** 3
        sweep = (max(0.0, t - .5) / 2.4) % 1.15
        beam = left + sweep * (right - left)
        ink = QColor(T["fg"])
        for line in range(5):
            y0 = top + line * 18 * clip(t / .8) + 36 * (1 - clip(t / .8))
            p.setPen(QPen(ink, 1.8))
            end = left + (right - left) * draw
            points = []
            px = left
            while px <= end:
                d = px - beam
                wave = math.sin(d * .09) * 26 * math.exp(-d * d / 4200) * math.sin(t * 18 + line)
                points.append(QPointF(px, y0 + wave))
                px += 7
            if len(points) > 1:
                p.drawPolyline(points)
        step = 44
        for i in range(int((right - left - 20) // step)):
            nx = left + 24 + i * step
            born = clip((beam - nx) / 80)
            if t < .5 or not born:
                continue
            ny = top + self.LINES[i % 8] * 18 - (1 - born) ** 2 * 54
            colour = QColor(T["ac"] if i % 4 == 0 else T["fg"])
            colour.setAlphaF(born)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.save()
            p.translate(nx, ny)
            p.rotate(-20)
            p.drawEllipse(QPointF(0, 0), 9, 6.5)
            p.restore()
            p.drawRect(QRectF(nx + 6.6, ny - 42, 2.2, 40))
            if i % 4 == 0:
                p.setPen(colour)
                p.setFont(face(18, 900, True))
                p.drawText(QPointF(nx - 8, top - 30), self.chords[(i // 4) % len(self.chords)])
        if .5 < t and sweep <= 1:
            glow = QLinearGradient(beam - 110, 0, beam, 0)
            start, stop = QColor(T["ac"]), QColor(T["ac"])
            start.setAlpha(0)
            stop.setAlpha(80)
            glow.setColorAt(0, start)
            glow.setColorAt(1, stop)
            p.fillRect(QRectF(beam - 110, top - 60, 110, 190), glow)
            p.fillRect(QRectF(beam, top - 60, 3.5, 190), QColor(T["ac"]))
        self.words(p, top + 190, T["fg"], 1 - ease(away))
        p.end()
