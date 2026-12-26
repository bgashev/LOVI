"""Сжатие разговора на виду: строчки собираются в одну плотную, рядом слова и ход дела, а в конце — сколько места вернулось."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import flow

ROWS = (1.0, .72, .9, .55)
LOOP, DONE = 1.9, 2.6            # с: один круг сценки; сколько видно итог
HIGH = 54


def soft(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class Squeeze(QWidget):
    """Капсула над полем ввода, пока начало разговора превращается в конспект."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.share = self.seen = self.come = 0.0
        self.words, self.note, self.state, self.till, self.since, self.stamp = "", "", "", 0.0, 0.0, 0.0
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        pace.tune(self.beat)
        self.beat.timeout.connect(self.step)
        self.setFixedHeight(HIGH)
        self.hide()

    def begin(self):
        self.state, self.share, self.seen, self.since = "run", 0.0, 0.0, time.monotonic()
        self.words, self.note = "Сжимаю начало разговора", "Читаю, о чём говорили"
        self.setAccessibleName(self.words)
        self.stamp = self.since
        self.come = 1.0 if reduced_motion() else self.come
        self.show()
        self.beat.start()

    def tell(self, share):
        if self.state == "run":
            self.share = max(self.share, min(1.0, share))
            self.note = "Читаю, о чём говорили" if self.share < .6 else "Записываю главное"

    def end(self, words, note, good=True):
        self.state, self.words, self.note, self.since = "ok" if good else "bad", words, note, time.monotonic()
        self.setAccessibleName(f"{words}. {note}")
        self.till = self.since + DONE
        self.show()
        if not self.beat.isActive():
            self.stamp = self.since
            self.beat.start()

    def step(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        goal = 0.0 if self.state in ("ok", "bad") and now > self.till else 1.0
        self.come += (goal - self.come) * (1 - math.exp(-passed * 11))
        self.seen += (self.share - self.seen) * (1 - math.exp(-passed * 4))
        if not goal and self.come < .01:
            self.come, self.state = 0.0, ""
            self.beat.stop()
            return self.hide()
        self.update()

    def lines(self, p, box):
        """Четыре строки съезжаются к середине, вспыхивают одной плотной и начинают снова."""
        t = 1.0 if self.state != "run" or reduced_motion() else (time.monotonic() - self.since) % LOOP / LOOP
        press = soft(t / .55) if self.state == "run" else 1.0
        fresh = soft((t - .82) / .18) if self.state == "run" and not reduced_motion() else 0.0
        mid, ink = box.center().y(), QColor(T["fg"])
        p.setPen(Qt.NoPen)
        for n, wide in enumerate(ROWS):
            y = mid + (n - 1.5) * 7.4 * (1 - press)
            ink.setAlphaF((.42 - .3 * press) * 1.0)
            p.setBrush(ink)
            w = box.width() * (wide + (.62 - wide) * press)
            p.drawRoundedRect(QRectF(box.center().x() - w / 2, y - 1.6, w, 3.2), 1.6, 1.6)
        if press > .55:                                      # получилась одна, плотная
            k = (press - .55) / .45 * (1 - fresh)
            tone = QColor(T["ac"])
            tone.setAlphaF(k)
            glow = QColor(T["ac"])
            glow.setAlphaF(.2 * k)
            p.setBrush(glow)
            p.drawRoundedRect(QRectF(box.center().x() - 13, mid - 6, 26, 12), 6, 6)
            p.setBrush(tone)
            p.drawRoundedRect(QRectF(box.center().x() - 9, mid - 2.6, 18, 5.2), 2.6, 2.6)

    def paintEvent(self, _):
        if self.come <= 0:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k = soft(self.come)
        p.setOpacity(k)
        name = QFontMetricsF(face(13, 700)).horizontalAdvance(self.words)
        note = QFontMetricsF(face(12, 500)).horizontalAdvance(self.note)
        wide = min(self.width() - 8.0, max(name, note) + 66 + (48 if self.state == "run" else 22))
        box = QRectF((self.width() - wide) / 2, 3 + 8 * (1 - k), wide, HIGH - 8)
        p.setPen(Qt.NoPen)
        p.setBrush(flow.plate())
        p.drawRoundedRect(box, 23, 23)
        spot = QRectF(box.left() + 8, box.center().y() - 15, 42, 30)
        if self.state == "run":
            self.lines(p, spot)
        else:
            grow = soft((time.monotonic() - self.since) / .35)
            tone, c = QColor(T["ac" if self.state == "ok" else "bad"]), spot.center()
            halo = QColor(tone)
            halo.setAlphaF(.18)
            p.setBrush(halo)
            p.drawEllipse(c, 14 * grow, 14 * grow)
            p.setPen(QPen(tone, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if self.state == "ok":
                p.drawPolyline([c + QPointF(-5, .5) * grow, c + QPointF(-1.5, 4) * grow, c + QPointF(5.5, -4) * grow])
            else:
                p.drawLine(c + QPointF(-4, -4) * grow, c + QPointF(4, 4) * grow)
                p.drawLine(c + QPointF(4, -4) * grow, c + QPointF(-4, 4) * grow)
        room = box.right() - spot.right() - 10 - (48 if self.state == "run" else 16)
        left = Qt.AlignLeft | Qt.AlignVCenter
        text(p, QRectF(spot.right() + 8, box.top() + 5, room, 19), self.words, 13, T["fg"], 700, align=left, elide=True)
        text(p, QRectF(spot.right() + 8, box.top() + 23, room, 17), self.note, 12, T["mu"], 500, align=left, elide=True)
        if self.state == "run":
            text(p, QRectF(box.right() - 54, box.top(), 42, box.height()), f"{round(self.seen * 100)}%", 12.5, T["ac"], 700)
        p.end()
