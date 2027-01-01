"""Поверх всех программ: чёлка вверху экрана и капля на месте курсора."""
import math
import time

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPen
from PySide6.QtWidgets import QWidget

from ..toolparts import painter
from ..widgets import T
from . import art, pointer
from .curtain import Curtain
from .notch import Notch

DROPS = ("move", "snipe", "scroll", "drag", "click", "right")     # рука ведёт курсор: вместо стрелки капля

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
class Ring(QWidget):
    """Капля вместо стрелки, пока курсор ведёт рука: тянется по ходу, на щипке синеет, на клике пускает волну.
    На остальных жестах это кольцо вокруг стрелки. Мышь проходит сквозь него."""
    SIDE, WAVE = 96, .42

    def __init__(self):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(self.SIDE, self.SIDE)
        self.state, self.share = "", 0.0
        self.shown_share, self.ticked, self.raised = 0.0, 0.0, 0.0
        self.press, self.speed, self.waved, self.last = 0.0, QPointF(), -1.0, None
        self.gauge = art.Gauge()
        self.clock = QTimer(self)              # за курсором капля идёт сама, а не по кадрам камеры
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(8)
        self.clock.timeout.connect(self.step)

    @property
    def drop(self):
        return self.state in DROPS

    def follow(self, state, progress, since=0.0, long=1.0):
        if self.state in ("click", "right") and state in DROPS and state != self.state:
            self.waved = time.monotonic()                   # пальцы разжали: волна от клика
        self.state, self.share = state, progress
        self.gauge.feed({"state": state, "since": since, "long": long})
        show = state not in ("sleep", "off", "pause", "lost", "rest", "muted", "loud", "face", "")
        if show and not self.isVisible():
            self.last, self.speed = None, QPointF()
            self.step()
            self.show()
        elif not show:
            self.hide()
        if self.isVisible():
            pointer.hide() if self.drop else pointer.restore()
            self.update()

    def showEvent(self, event):
        self.ticked = time.monotonic()
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        pointer.restore()
        super().hideEvent(event)

    def step(self):
        now = time.monotonic()
        passed = min(max(now - self.ticked, .001), .1)
        self.ticked = now
        k = min(passed * 18, 1.0)
        at = QCursor.pos()
        gone = QPointF(at - self.last) if self.last is not None else QPointF()
        self.last = at
        self.speed += (gone * (.016 / passed) - self.speed) * min(passed * 20, 1.0)       # путь за один кадр экрана
        self.move(at - QPoint(self.SIDE // 2, self.SIDE // 2))
        if now - self.raised > .5:                          # меню и панель задач тоже «поверх всех»: без этого капля уйдёт под них
            self.raised = now
            self.raise_()
        goal = 1.0 if self.state in ("click", "right", "drag") else 0.0
        press = self.press + (goal - self.press) * k
        share = self.gauge.step(now)
        moving = self.drop and (math.hypot(self.speed.x(), self.speed.y()) > .3 or now - self.waved < self.WAVE + .1 or self.state == "scroll")
        if moving or abs(press - self.press) > .004 or abs(share - self.shown_share) > .002:
            self.press, self.shown_share = press, share
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        centre = QPointF(self.SIDE / 2, self.SIDE / 2)
        if self.state in art.HOLDS:
            return art.ring(p, centre, 22, self.shown_share, 3.5, "#00000000")
        if not self.drop:
            colour = QColor(T["ac"])
            colour.setAlpha(170)
            p.setPen(QPen(colour, 2))
            p.setBrush(Qt.NoBrush)
            return p.drawEllipse(centre, 18, 18)
        now, accent, press = time.monotonic(), QColor(T["ac"]), self.press
        speed = min(math.hypot(self.speed.x(), self.speed.y()), 30.0)
        stretch, r = 1 + speed * .022, 10 - 3 * press

        def tinted(colour, alpha):
            made = QColor(colour)
            made.setAlphaF(max(0.0, min(alpha, 1.0)))
            return made
        if self.state == "drag" and speed > 1:              # за каплей хвост: видно, что тянем
            p.setPen(Qt.NoPen)
            for i in range(1, 4):
                p.setBrush(tinted(accent, .8 - i * .2))
                p.drawEllipse(centre - self.speed * min(i * 2.4, 30 / speed * i), 3.5 - i * .7, 3.5 - i * .7)
        p.save()
        p.translate(centre)
        if speed > 1:
            p.rotate(math.degrees(math.atan2(self.speed.y(), self.speed.x())))
        p.scale(stretch, 1 / math.sqrt(stretch))
        p.setPen(Qt.NoPen)
        for grow in (5.0, 3.5, 2.5):                         # мягкая тень: на светлом белый край не теряется
            p.setBrush(QColor(0, 0, 0, 26))
            p.drawEllipse(QPointF(0, 1), r + grow, r + grow)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(), r + 2, r + 2)
        p.setBrush(accent if press > .5 else QColor("#16171A"))
        p.drawEllipse(QPointF(), r, r)
        p.restore()
        p.setBrush(Qt.NoBrush)
        if press > .05:
            p.setPen(QPen(tinted(accent, press), 2))
            p.drawEllipse(centre, r + 7, r + 7)
        wave = (now - self.waved) / self.WAVE
        if 0 <= wave < 1:
            p.setPen(QPen(tinted(accent, 1 - wave), 2.5 * (1 - wave) + .5))
            p.drawEllipse(centre, 10 + 26 * wave, 10 + 26 * wave)
        if self.state == "scroll":                           # стрелки вверх и вниз
            gap = 22 + math.sin(now * 5.5) * 3
            for d in (-1, 1):
                line = [centre + QPointF(-5, d * gap), centre + QPointF(0, d * (gap + 5)), centre + QPointF(5, d * gap)]
                for colour, width in ((QColor(0, 0, 0, 150), 5), (QColor("#FFFFFF"), 2)):
                    p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.drawPolyline(line)


class Overlay(QObject):
    """Чёлка и кольцо, пока Visor включён."""

    def __init__(self, engine, open_page):
        super().__init__()
        self.engine = engine
        self.notch = Notch(engine, open_page)
        pointer.restore(force=True)     # прошлый запуск мог упасть, не вернув стрелку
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
