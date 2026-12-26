"""Анимации разбора: «Звёздная пыль» (слушаем файл), «Нотный луч» (пишем ноты) и «Расслоение»
(убираем вокал и слушаем ноты «по записи»).

Крутятся, пока идёт настоящая работа, а потом перетекают в готовый экран:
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


class Layers(Show):
    """«Расслоение»: по волне песни идёт свет, и голос отрывается от музыки в свою дорожку."""
    # доли хода из transcribe.hear, сжатые в ScoreView до .8: голос отделён, голос прослушан, всё услышано
    SPLIT, SUNG, HEARD = .52, .64, .76
    STEP = 9

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.wave, self.near, self.solo = np.full(64, .5), 0.0, False
        self.dust = np.random.default_rng(5).random((4, 240, 5))

    def begin(self, wave, solo=False):
        """wave — громкость песни 0…1; solo — в записи один рояль, голоса нет."""
        self.wave, self.solo, self.near = np.asarray(wave if len(wave) else [.5], float), solo, 0.0
        self.start("")

    def start(self, line, cancel=None):
        place = self.geometry()
        super().start(line, cancel)
        self.setGeometry(place)     # место на сцене задаёт экран нот, а не весь родитель

    def tick(self):
        self.near += (self.share - self.near) * .08     # ход приходит рывками, свет идёт плавно
        super().tick()

    def bars(self, t):
        """(x 0…1, музыка, голос, насколько отделились) для каждого столбика."""
        wide = min(self.width() - 40, 980)
        count = max(8, int(wide // self.STEP))
        i = np.arange(count)
        u = i / count
        front = -.06 + 1.2 * ease(clip(self.near / self.SPLIT))
        k = np.clip((front - u) / .12, 0, 1)
        k = k * k * (3 - 2 * k)
        level = self.wave[(u * len(self.wave)).astype(int)]
        music = np.maximum(5, (.2 + .8 * level) * 120 * (.82 + .18 * np.sin(t * 5 - i * .35)))
        sung = np.maximum(0, np.sin(i * .16) + .35) * (.55 + .45 * np.sin(i * 1.3) ** 2)
        voice = np.maximum(5, sung * (.35 + .65 * level) * 105 * (.8 + .2 * np.sin(t * 7 + i * .8)))
        return u, music, voice, k, front

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor(T["bg"]))
        w, h, t = self.width(), self.height(), self.seconds()
        wide, cy = min(w - 40, 980), h * .42
        left, gap = (w - wide) / 2, min(105.0, h * .17)
        u, music, voice, k, front = self.bars(t)
        if self.near < self.SPLIT:
            sings, plays = 1.0, 1.0
        elif self.near < self.SUNG:
            sings, plays = 1.0, .35
        elif self.near < self.HEARD:
            sings, plays = .3, 1.0
        else:
            sings, plays = .7, 1.0
        xs = left + u * wide + 4
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        drop = 0.0 if self.solo else gap * .55
        for x, high, part in zip(xs.tolist(), music.tolist(), k.tolist()):
            p.setOpacity((.42 + .48 * part) * plays)
            p.drawRoundedRect(QRectF(x - 2.5, cy + part * drop - high / 2, 5, high), 2.5, 2.5)
        if not self.solo:
            self.sing(p, xs, voice, k, cy, gap, sings)
        if self.near < self.SPLIT:
            self.light(p, left + front * wide, cy)
        if not self.solo:
            p.setOpacity(clip((self.near - .1) / .1))
            side = Qt.AlignLeft | Qt.AlignVCenter
            text(p, QRectF(left, cy - gap - 82, 120, 20), "Голос", 12, T["mu"], 500, align=side)
            text(p, QRectF(left, cy + drop + 68, 120, 20), "Музыка", 12, T["mu"], 500, align=side)
        self.words(p, min(h - 78, cy + drop + 112), T["fg"], 1)
        p.end()

    def sing(self, p, xs, voice, k, cy, gap, sings):
        jump = np.sin(k * math.pi)
        p.setBrush(QColor(T["ac"]))
        for x, high, part, hop in zip(xs.tolist(), voice.tolist(), k.tolist(), jump.tolist()):
            p.setOpacity((.75 + .25 * part) * sings)
            p.drawRoundedRect(QRectF(x - 2.5, cy - part * gap - hop * 26 - high / 2, 5, high), 2.5, 2.5)
        a, b, c, d = self.dust
        for i in np.flatnonzero(jump > .05).tolist():     # искры только там, где голос отрывается
            row = i % len(a)
            p.setOpacity(float(jump[i]) * .9 * sings)
            for j in range(5):
                size = 2 + c[row, j] * 3
                p.fillRect(QRectF(xs[i] + (a[row, j] - .5) * 60 * jump[i],
                                  cy - k[i] * gap + (b[row, j] - .5) * 150, size, size),
                           QColor("#E8B8A4" if d[row, j] > .6 else T["ac"]))

    def light(self, p, x, cy):
        p.setOpacity(1)
        glow = QRadialGradient(x, cy - 10, 130)
        inner, outer = QColor(T["ac"]), QColor(T["ac"])
        inner.setAlpha(90)
        outer.setAlpha(0)
        glow.setColorAt(0, inner)
        glow.setColorAt(1, outer)
        p.setBrush(glow)
        p.drawEllipse(QPointF(x, cy - 10), 130, 130)
        p.setBrush(QColor(T["fg"]))
        p.setOpacity(.85)
        p.drawRoundedRect(QRectF(x - 1.25, cy - 130, 2.5, 240), 1.25, 1.25)
