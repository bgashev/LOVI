"""Поверх всех программ: чёлка вверху экрана и кольцо у курсора."""
import time

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPen
from PySide6.QtWidgets import QWidget

from ..toolparts import painter
from ..widgets import T
from . import art
from .curtain import Curtain
from .notch import Notch

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
class Ring(QWidget):
    """Кольцо вокруг курсора: видно, как смыкаются пальцы. Мышь проходит сквозь него."""
    SIDE = 64

    def __init__(self):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(self.SIDE, self.SIDE)
        self.radius, self.state, self.share = 18.0, "", 0.0
        self.shown_share, self.ticked = 0.0, 0.0
        self.gauge = art.Gauge()
        self.clock = QTimer(self)              # за курсором кольцо идёт само, а не по кадрам камеры
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(8)
        self.clock.timeout.connect(self.step)

    def follow(self, state, progress, since=0.0, long=1.0):
        self.state, self.share = state, progress
        self.gauge.feed({"state": state, "since": since, "long": long})
        show = state not in ("sleep", "off", "pause", "lost", "rest", "muted", "loud", "face", "")
        if show and not self.isVisible():
            self.step()
            self.show()
        elif not show:
            self.hide()

    def showEvent(self, event):
        self.ticked = time.monotonic()
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def step(self):
        now = time.monotonic()
        k = min((now - self.ticked) * 18, 1.0)
        self.ticked = now
        self.move(QCursor.pos() - QPoint(self.SIDE // 2, self.SIDE // 2))
        goal = {"click": 10, "right": 10, "drag": 10, "snipe": 26}.get(self.state, 18)
        radius = self.radius + (goal - self.radius) * k
        share = self.gauge.step(now)
        if abs(radius - self.radius) > .05 or abs(share - self.shown_share) > .002:
            self.radius, self.shown_share = radius, share
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        centre = QPointF(self.SIDE / 2, self.SIDE / 2)
        if self.state in art.HOLDS:
            return art.ring(p, centre, 22, self.shown_share, 3.5, "#00000000")
        pinch = self.state in ("click", "right", "drag")
        colour = QColor(T["ac"])
        fill = QColor(colour)
        fill.setAlpha(60 if pinch else 0)
        colour.setAlpha(255 if pinch else 170)
        p.setPen(QPen(colour, 3.6 if pinch else 2))
        p.setBrush(fill)
        p.drawEllipse(centre, self.radius, self.radius)


class Overlay(QObject):
    """Чёлка и кольцо, пока Visor включён."""

    def __init__(self, engine, open_page):
        super().__init__()
        self.engine = engine
        self.notch = Notch(engine, open_page)
        self.ring = Ring()
        self.curtain = Curtain(engine.dismiss_veil)
        self.veiled = False             # чтобы щелчок по шторе не вернул её следующим же кадром
        self.gone = QTimer(self)
        self.gone.setSingleShot(True)
        self.gone.timeout.connect(self.notch.hide)
        engine.changed.connect(self.switch)
        engine.seen.connect(self.take)
        engine.capture.connect(self.blink)

    def blink(self, _what):
        """Снимок экрана: чёлка и кольцо на миг уходят, чтобы не попасть в картинку."""
        self.notch.hide()
        self.ring.hide()
        QTimer.singleShot(800, self, lambda: self.engine.on and self.notch.show())

    def switch(self, on):
        if on:
            self.gone.stop()
            self.notch.reset()
            self.notch.place()
            self.notch.show()
        else:
            self.ring.hide()
            self.curtain.hide()
            self.veiled = False
            if self.notch.isVisible():
                self.notch.goal = None
                self.notch.show_state("off")
                self.gone.start(1800)

    def take(self, shot):
        if not self.engine.on:
            return
        self.notch.take(shot)
        veil = bool(shot.get("veil"))
        if veil != self.veiled:
            self.veiled = veil
            if veil:
                self.curtain.show()
                self.notch.raise_()         # чёлка остаётся поверх шторы
            else:
                self.curtain.hide()
        if self.engine.school is not None:       # в обучении свой курсор: кольцо у настоящего не нужно
            self.ring.hide()
            return
        if self.engine.settings()["ring"]:
            self.ring.follow(shot["state"], shot["progress"], shot.get("since", 0.0), shot.get("long", 1.0))
        else:
            self.ring.hide()

    def close(self):
        self.gone.stop()
        self.curtain.hide()
        self.notch.close()
        self.ring.close()
