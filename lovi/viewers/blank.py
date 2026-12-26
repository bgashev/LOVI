"""Панель плеера, когда показывать ещё нечего: живая сценка, заголовок, что будет и одна главная кнопка."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from ..hotkey import art
from ..studio import face, text
from ..widgets import T, reduced_motion

LEFT = Qt.AlignLeft | Qt.AlignVCenter
BARS = (.42, .7, .5, .95, .62, .8, .38)
HIGH = 176                       # высота сценки


def soft(name, alpha):
    colour = QColor(T[name])
    colour.setAlphaF(alpha)
    return colour


def rounded(p, box, radius, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    p.drawRoundedRect(box, radius, radius)


def karaoke(p, box, t, share=None):
    """Пластинка крутится, из неё идёт волна, а строки загораются слово за словом. share — сколько уже расслышано."""
    c = QPointF(box.center().x() - 62, box.center().y() - 4)
    p.setPen(Qt.NoPen)
    halo = .5 + .5 * math.sin(t * 2.2)
    p.setBrush(soft("ac", .07 + .05 * halo))
    p.drawEllipse(c, 74 + 3 * halo, 74 + 3 * halo)
    p.save()
    p.translate(c)
    p.rotate(t * 34 % 360)
    p.setBrush(QColor("#121014"))
    p.drawEllipse(QPointF(0, 0), 60, 60)
    p.setBrush(Qt.NoBrush)
    for r in (52, 45, 38, 31):
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.drawEllipse(QPointF(0, 0), r, r)
    p.setPen(QPen(QColor(255, 255, 255, 70), 2.4, Qt.SolidLine, Qt.RoundCap))
    for turn in (20, 200):                       # блики
        p.drawArc(QRectF(-46, -46, 92, 92), turn * 16, 34 * 16)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]))
    p.drawEllipse(QPointF(0, 0), 23, 23)
    p.setBrush(QColor(255, 255, 255, 90))
    p.drawEllipse(QPointF(12, 0), 3, 3)
    p.setBrush(QColor(T["card"]))
    p.drawEllipse(QPointF(0, 0), 4, 4)
    p.restore()
    if share is not None:                        # ход работы кольцом вокруг пластинки
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(soft("fg", .10), 5))
        p.drawEllipse(c, 69, 69)
        p.setPen(QPen(QColor(T["ac"]), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(c.x() - 69, c.y() - 69, 138, 138), 90 * 16, -round(360 * 16 * max(.01, share)))
    x = c.x() + 88
    beat = t * .5 % 3
    for n, words in enumerate(((44, 30), (28, 40, 22), (52, 24))):
        lit = max(0.0, 1 - abs(beat - n - .5) * 1.1)
        y, at = box.center().y() - 42 + n * 30, x
        for k, wide in enumerate(words):
            sung = max(0.0, min(1.0, (beat - n) * len(words) - k)) if lit else 0
            p.setPen(Qt.NoPen)
            p.setBrush(soft("fg", .12 + .1 * lit))
            p.drawRoundedRect(QRectF(at, y, wide, 11), 5.5, 5.5)
            if sung > .02 and lit:
                p.setBrush(soft("ac", min(1.0, lit * 1.6)))
                p.drawRoundedRect(QRectF(at, y, max(11, wide * sung), 11), 5.5, 5.5)
            at += wide + 7
    for n, high in enumerate(BARS):              # голос над строками
        tall = 5 + 17 * high * (.55 + .45 * math.sin(t * 6 + n * 1.3))
        p.setPen(Qt.NoPen)
        p.setBrush(soft("ac", .85))
        p.drawRoundedRect(QRectF(x + n * 8, box.center().y() + 60 - tall / 2, 4, tall), 2, 2)


def flags(p, box, t, _=None):
    """Дорожка с отметками: флажки встают по очереди, бегунок прыгает к ним."""
    y, left, wide = box.center().y() + 26, box.center().x() - 118, 236
    p.setPen(Qt.NoPen)
    for n in range(40):
        tall = 8 + 20 * abs(math.sin(n * 1.7) * math.cos(n * .6))
        p.setBrush(soft("fg", .16))
        p.drawRoundedRect(QRectF(left + n * 6, y - tall / 2, 3, tall), 1.5, 1.5)
    phase = t * .45 % 4
    spots = (.18, .5, .82)
    for n, share in enumerate(spots):
        grown = max(0.0, min(1.0, (phase - n) * 3)) if phase < 3.6 else max(0.0, 1 - (phase - 3.6) * 3)
        if grown <= 0:
            continue
        x, up = left + wide * share, 1 + .15 * math.sin(grown * math.pi)
        p.setPen(QPen(QColor(T["ac"]), 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x, y + 16), QPointF(x, y - 58 * grown * up))
        flag = QPainterPath(QPointF(x, y - 58 * grown * up))
        wave = 3 * math.sin(t * 4 + n)
        flag.cubicTo(x + 12, y - 64 * grown + wave, x + 20, y - 50 * grown - wave, x + 32 * grown, y - 54 * grown)
        flag.lineTo(x + 32 * grown, y - 36 * grown)
        flag.cubicTo(x + 20, y - 32 * grown - wave, x + 12, y - 46 * grown + wave, x, y - 38 * grown)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawPath(flag)
    now = min(2, int(phase))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(left + wide * spots[now], y), 6, 6)


SCENES = {"words": karaoke, "marks": flags}


def draw(p, box, kind, title, note, facts=(), share=None):
    """Всё вместе по центру box. facts: [(значок, слова)] — если есть место."""
    t = 1.3 if reduced_motion() else time.monotonic() % 3600
    wide = min(box.width(), 340.0)
    lines = _wrap(note, wide - 8, 13)
    high = (HIGH if box.height() > 330 else 0) + 34 + len(lines) * 20
    room = box.height() - high - 26
    rows = facts if room > len(facts) * 40 else ()
    high += len(rows) * 40 + (18 if rows else 0)
    y = box.top() + max(0.0, (box.height() - high) / 2)
    if box.height() > 330:
        k = min(1.0, box.width() / 300)
        p.save()
        p.translate(box.center().x(), y + HIGH / 2)
        p.scale(k, k)
        SCENES[kind](p, QRectF(-150, -HIGH / 2, 300, HIGH), t, share)
        p.restore()
        y += HIGH + 4
    text(p, QRectF(box.left(), y, box.width(), 26), title, 17, T["fg"], 800, True, elide=True)
    y += 32
    for line in lines:
        text(p, QRectF(box.left(), y, box.width(), 20), line, 13, T["mu"], 500)
        y += 20
    y += 18
    left = box.center().x() - min(wide, 250) / 2
    for sign, words in rows:
        rounded(p, QRectF(left, y, 32, 32), 11, soft("ac", .14))
        art.sign(p, sign, QRectF(left + 8, y + 8, 16, 16), T["ac"], 2)
        text(p, QRectF(left + 44, y, box.right() - left - 44, 32), words, 13, T["fg"], 600, align=LEFT, elide=True)
        y += 40


def _wrap(words, wide, size):
    m, out, line = QFontMetricsF(face(size, 500)), [], ""
    for word in words.split():
        if line and m.horizontalAdvance(f"{line} {word}") > wide:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*out, line] if line else out


class Pill(QAbstractButton):
    """Кнопка во всю ширину панели: главная цветная, вторая тихая."""

    def __init__(self, words, sign, slot, main=True):
        super().__init__()
        self.sign, self.main = sign, main
        self.setText(words)
        self.setAccessibleName(words)
        self.setFixedHeight(46 if main else 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(lambda _=False: slot())

    def say(self, words, sign):
        self.sign = sign
        self.setText(words)
        self.setAccessibleName(words)
        self.update()

    def enterEvent(self, _):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        hot, box = self.underMouse(), QRectF(self.rect())
        if self.isDown():
            box = box.adjusted(2, 1, -2, -1)
        back = QColor(T["ac"]) if self.main else QColor(T["soft"])
        rounded(p, box, box.height() / 2, back.lighter(108) if hot else back)
        ink, size = T["on"] if self.main else T["fg"], 14 if self.main else 13
        wide = QFontMetricsF(face(size, 700)).horizontalAdvance(self.text())
        x = box.center().x() - (wide + 26) / 2
        art.sign(p, self.sign, QRectF(x, box.center().y() - 9, 18, 18), ink, 2)
        text(p, QRectF(x + 26, box.top(), wide + 4, box.height()), self.text(), size, ink, 700, align=LEFT)
