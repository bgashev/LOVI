"""Удалённый виджет тает снизу вверх и уходит дымком.

Приём тот же, что у сообщений в мессенджерах: снимок распадается на точки, у каждой своё время и свой путь. Всё, что
можно, посчитано заранее, на кадр остаётся сложение массивов. Точки, до которых волна не дошла, стоят на своих местах,
поэтому подмена карточки снимком не видна."""
import time

import numpy as np
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget

from ..pace import tune
from ..widgets import reduced_motion

SPAN = .8                     # с: за сколько волна проходит снизу доверху
SIDE, UP, LOW = 70, 150, 30   # сколько места дыму вокруг снимка
MOST, AREA = 60_000, 400_000   # точек и пикселей; у большого виджета точка крупнее


def field(x, y, seed=0):
    """Плавный шум 0…1 в точках (x, y)."""
    table = np.random.default_rng(seed).random((64, 64), dtype=np.float32)
    a, b = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - a, y - b
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    at = lambda i, j: table[(b + j) & 63, (a + i) & 63]
    return ((at(0, 0) * (1 - u) + at(1, 0) * u) * (1 - v) + (at(0, 1) * (1 - u) + at(1, 1) * u) * v).astype(np.float32)


class Cloud:
    """Точки одного снимка. frame(секунда) → QImage с полями вокруг или None, когда всё растаяло."""

    def __init__(self, shot, ratio):
        extra = (shot.width() * shot.height() / AREA) ** .5
        if extra > 1:                                              # огромный виджет: снимок чуть мельче, зато кадры не теряются
            shot, ratio = shot.scaled(round(shot.width() / extra), round(shot.height() / extra), Qt.IgnoreAspectRatio, Qt.SmoothTransformation), ratio / extra
        image = shot.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        w, h = image.width(), image.height()
        source = np.frombuffer(image.constBits(), np.uint32).reshape(h, image.bytesPerLine() // 4)[:, :w]
        cell = max(1, round(ratio * 1.2))
        while (w // cell) * (h // cell) > MOST:
            cell += 1
        ys, xs = np.mgrid[0:h // cell * cell:cell, 0:w // cell * cell:cell].reshape(2, -1)
        there = (source[ys, xs] >> 24) + (source[ys + cell - 1, xs + cell - 1] >> 24) > 0          # пустые углы не считаем
        ys, xs = ys[there], xs[there]
        rng = np.random.default_rng(5)
        a, b, k = rng.random((3, len(xs)), dtype=np.float32)
        x, y = xs.astype(np.float32) / ratio, ys.astype(np.float32) / ratio
        wait = ((1 - y / (h / ratio)) * .82 + field(x / 26, y / 26) * .16 + a * .04) * SPAN
        order = np.argsort(wait, kind="stable")                    # бледные рисуем первыми, плотные ложатся поверх
        xs, ys, x, y, wait, a, b, k = (v[order] for v in (xs, ys, x, y, wait, a, b, k))
        self.wait, self.life = wait, .95 + k * .45
        far = (.25 + a * a) * 16
        self.dx, self.dy = np.cos(b * 6.2832) * far * ratio, np.sin(b * 6.2832) * far * ratio
        self.sway, self.wave = field(x / 38, y / 38, 1) * 6.2832, y / 30
        self.rise = (78 + 46 * k) * ratio
        self.ratio, self.cell = ratio, cell
        self.left, self.top = round(SIDE * ratio), round(UP * ratio)
        self.w, self.h = w + 2 * self.left, h + self.top + round(LOW * ratio)
        self.x, self.y = xs + self.left, ys + self.top
        bytes_ = source.view(np.uint8).reshape(h, w, 4) if source.flags["C_CONTIGUOUS"] else np.ascontiguousarray(source).view(np.uint8).reshape(h, w, 4)
        self.subs = [(i + j * self.w, i + j, bytes_[ys + j, xs + i].copy()) for j in range(cell) for i in range(cell)]
        self.long = float((wait + self.life).max())

    def frame(self, t):
        if t >= self.long:
            return None
        out = np.zeros((self.h * self.w, 4), np.uint8)
        begun = int(np.searchsorted(self.wait, t))                 # дальше ещё никто не тронулся
        still = self.y[begun:] * self.w + self.x[begun:]
        p = np.minimum((t - self.wait[:begun]) / self.life[:begun], 1)
        some = np.flatnonzero(p < .98)
        p = p[some]
        e = 1 - (1 - p) ** 2.2
        px = self.x[some] + self.dx[some] * e + (np.sin(self.sway[some] + p * 2.6) * 30 + np.sin(self.wave[some] + p * 5) * 9) * p * self.ratio
        py = self.y[some] + self.dy[some] * e - (self.rise[some] * p + 10 * self.ratio) * p
        px, py = px.astype(np.int32), py.astype(np.int32)
        fine = (px >= 0) & (px < self.w - self.cell) & (py >= 0) & (py < self.h - self.cell)
        some, p, at = some[fine], p[fine], (py * self.w + px)[fine]
        fade = np.clip((1 - p) / .7, 0, 1)
        fade = (fade * fade * (3 - 2 * fade) * 256).astype(np.uint16)[:, None]
        small = p > .5                                              # к концу точка мельчает
        for shift, corner, colour in self.subs:
            pick = slice(None) if corner == 0 else ~small
            out[at[pick] + shift] = (colour[some[pick]] * fade[pick]) >> 8
            out[still + shift] = colour[begun:]
        self.kept = out                                             # картинка смотрит в этот массив
        return QImage(out.data, self.w, self.h, self.w * 4, QImage.Format_ARGB32_Premultiplied)


class Dust(QWidget):
    """Дымок поверх окна (host) или прямо на рабочем столе (host=None). box — где стоял снимок."""

    def __init__(self, host, shot, box, done=None):
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint | Qt.WindowTransparentForInput
        super().__init__(host, Qt.Widget if host is not None else flags)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        if host is None:
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        ratio = shot.devicePixelRatio()
        self.cloud, self.done = Cloud(shot.toImage(), ratio), done
        self.at, self.last = 0.0, time.perf_counter()
        self.picture = self.cloud.frame(0.0)
        self.setGeometry(QRect(box.topLeft() - QPoint(SIDE, UP), box.size()).adjusted(0, 0, 2 * SIDE, UP + LOW))
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.step)
        self.show()
        if host is not None:
            self.raise_()
        self.timer.start()

    @classmethod
    def over(cls, host, shot, box, done=None):
        """None — человек просил поменьше движения или снимать нечего."""
        return None if reduced_motion() or shot.isNull() or shot.width() < 8 else cls(host, shot, box, done)

    def step(self):
        now = time.perf_counter()
        self.at, self.last = self.at + min(.04, now - self.last), now
        self.picture = self.cloud.frame(self.at)
        if self.picture is None:
            self.timer.stop()
            self.hide()
            self.deleteLater()
            return self.done() if self.done else None
        self.update()

    def paintEvent(self, _):
        if self.picture is None:
            return
        p = QPainter(self)
        ratio = self.cloud.ratio
        p.drawImage(QRectF(0, 0, self.cloud.w / ratio, self.cloud.h / ratio), self.picture)
        p.end()
