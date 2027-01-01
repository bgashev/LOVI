"""Большая реакция и тук-тук: короткие представления поверх окна, щелчки проходят сквозь."""
import math
import random
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import QWidget

from ..haze import reduced_motion
from ..toolparts import painter
from ..widgets import T
from .sound import pack

FLY, KNOCK = .95, 1.05


def ease(t):
    return t * t * (3 - 2 * t)


class Stage(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.acts = []
        self.home = None              # где стояло окно до тряски
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.hide()

    def play(self, kind, **more):
        if reduced_motion():
            return
        self.acts.append(dict(more, kind=kind, at=time.monotonic()))
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.clock.start()

    def burst(self, emoji, middle, home):
        """Крупный знак в центре переписки, брызги и полёт к сообщению."""
        bits = [(i / 14 * 6.283, random.uniform(80, 180), i % 3) for i in range(14)]
        self.play("burst", emoji=emoji, middle=QPointF(middle), home=QPointF(home), bits=bits)

    def knock(self):
        window = self.window()
        if self.home is None and not window.isMaximized() and not window.isFullScreen():
            self.home = window.pos()
        self.play("knock")

    def tick(self):
        now = time.monotonic()
        self.acts = [a for a in self.acts if now - a["at"] < (FLY if a["kind"] == "burst" else KNOCK)]
        knocks = [now - a["at"] for a in self.acts if a["kind"] == "knock"]
        if self.home is not None:
            shift = 0.0
            for age in knocks:
                for start in (0, .23):        # два удара
                    t = age - start
                    if 0 <= t < .22:
                        shift = math.sin(t / .22 * math.pi * 4) * 11 * (1 - t / .22)
            self.window().move(self.home + QPoint(round(shift), 0))
            if not knocks:
                self.home = None
        if not self.acts:
            self.clock.stop()
            self.hide()
        self.update()

    def emoji(self, p, sign, at, size, alpha=1.0):
        if size < 2 or alpha <= 0:
            return
        font = QFont(p.font())
        font.setPixelSize(int(size))
        p.setFont(font)
        p.setOpacity(min(1.0, alpha))
        p.setPen(QColor(T["ac"]))
        p.drawText(QRectF(at.x() - size, at.y() - size, size * 2, size * 2), Qt.AlignCenter, sign)
        p.setOpacity(1.0)

    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        for act in self.acts:
            age = now - act["at"]
            if act["kind"] == "burst":
                share, middle = age / FLY, act["middle"]
                for turn, far, kind in act["bits"]:
                    t = min(1.0, max(0.0, (share - .2) / .75))
                    if t:
                        reach = far * (1 - (1 - t) ** 2)
                        at = middle + QPointF(math.cos(turn) * reach, math.sin(turn) * reach + 50 * t * t)
                        self.emoji(p, act["emoji"] if kind else "✨", at, 20, 1 - t)
                if share < .55:
                    t = share / .55
                    size = 110 * (ease(min(1, t / .55)) * 1.25 - ease(max(0, (t - .55) / .45)) * .25)
                    self.emoji(p, act["emoji"], middle, size)
                else:
                    t = ease((share - .55) / .45)
                    at = middle + (act["home"] - middle) * t
                    self.emoji(p, act["emoji"], at, 110 - 96 * t)
            else:
                middle = QPointF(self.width() / 2, self.height() * .42)
                for n, start in enumerate((0, .23)):
                    t = (age - start) / .6
                    if 0 <= t < 1:
                        ring = QColor(T["ac"])
                        ring.setAlphaF(1 - t)
                        p.setBrush(Qt.NoBrush)
                        p.setPen(QPen(ring, 3))
                        p.drawEllipse(middle, 20 + 160 * t, 20 + 160 * t)
                    t = (age - start) / .8
                    if 0 <= t < 1:
                        font = QFont(p.font())
                        font.setPixelSize(int(34 * (1 + max(0, .25 - t) * 4)))
                        font.setWeight(QFont.ExtraBold)
                        p.setFont(font)
                        p.setPen(QColor(T["ac"]))
                        p.setOpacity(1.0 if t < .7 else (1 - t) / .3)
                        at = middle + QPointF(60 if n else -60, 24 if n else -14)
                        p.drawText(QRectF(at.x() - 90, at.y() - 30, 180, 60), Qt.AlignCenter, "тук!")
                        p.setOpacity(1.0)


def knock_sound():
    """Два глухих удара — WAV в памяти."""
    from ..lazynp import np
    rate = 16000
    t = np.arange(int(rate * .13)) / rate
    hit = np.sin(2 * np.pi * (190 - 450 * t) * t) * np.exp(-t * 34)
    quiet = np.zeros(int(rate * .1))
    return pack((np.concatenate([hit, quiet, hit]) * 22000).astype(np.int16).tobytes(), rate)
