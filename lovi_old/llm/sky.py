"""Диктовка: поле с бегущим по рамке светом, слова проявляются из размытия и темнеют, когда устоялись."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QFontMetricsF, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from .. import pace
from ..parts import font
from ..widgets import T

LIGHT = ("#9db8ff", "#5b7cff", "#a98bff")  # индиго: оранжевый занят режимом «чат ждёт»


def light():
    """Цвета поля: индиго или цвет оформления активной персоны."""
    from . import swarm
    if not swarm.TINT:
        return LIGHT
    base = QColor(swarm.TINT)
    h, sat, val, _ = base.getHsv()
    near = QColor.fromHsv((h + 28) % 360, sat, val)
    return base.lighter(145).name(), base.name(), near.lighter(115).name()


def ease(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


def mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


class Sky(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.clock = QTimer(self)
        pace.steady(self.clock)
        self.clock.timeout.connect(self.tick)
        self.words = []
        self.lines = 0
        self.level = self.shown = self.volume = 0.0
        self.leaving = False
        self.note = ""
        self.target = None   # рамка поля ввода в координатах этого виджета: свет бежит вокруг неё
        self.hide()

    def begin(self, note=""):
        self.words, self.note = [], note
        self.level = self.shown = self.volume = 0.0
        self.leaving = False
        self.show()
        self.raise_()
        self.clock.start()

    def end(self):
        self.leaving = True

    def hear(self, level):
        self.volume = min(1.0, level * 9)

    def say(self, firm, draft):
        """Новое прочтение: прежние слова остаются, новые проявляются из размытия."""
        self.note = ""
        now = time.monotonic()
        fresh = 0
        for index, text in enumerate([*firm, *draft]):
            old = self.words[index] if index < len(self.words) else None
            if old and old["text"] == text:
                word = old
            else:
                word = {"text": text, "born": now + fresh * .07, "at": None, "ink": 0.0, "typed": 0.0, "stamps": []}
                fresh += 1
            word["firm"] = index < len(firm)
            if index < len(self.words):
                self.words[index] = word
            else:
                self.words.append(word)
        del self.words[len(firm) + len(draft):]
        self.layout_words()

    def field(self):
        wide = min(self.width() - 60.0, 760.0)
        high = QFontMetricsF(self.face()).height() * 1.3
        tall = min(15 * high + 54, self.height() - 60.0)  # вмещает 15 строк
        return QRectF((self.width() - wide) / 2, self.height() - 40.0 - tall, wide, tall)

    def face(self):
        return font(21 if self.width() >= 560 else 18)

    def layout_words(self):
        box = self.field()
        measure = QFontMetricsF(self.face())
        space, high = measure.horizontalAdvance(" ") * 1.3, measure.height() * 1.3
        limit = box.width() - 56
        lines, line, wide = [], [], 0.0
        for word in self.words:
            long = measure.horizontalAdvance(word["text"])
            if line and wide + space + long > limit:
                lines.append(line)
                line, wide = [], 0.0
            wide += (space if line else 0) + long
            line.append((word, long))
        if line:
            lines.append(line)
        self.lines = len(lines)
        base = box.bottom() - 30  # последняя строка внизу, прежние уходят вверх
        for row, line in enumerate(lines):
            x = box.left() + 28
            y = base - (len(lines) - 1 - row) * high
            for word, long in line:
                word["to"] = QPointF(x, y)
                word["long"] = long
                if word["at"] is None:
                    word["at"] = QPointF(word["to"])
                x += long + space
        self.caret = QPointF(*( (line[-1][0]["to"].x() + line[-1][1] + 4, line[-1][0]["to"].y()) if lines
                                else (box.left() + 28, base)))

    def resizeEvent(self, _):
        self.layout_words()

    def tick(self):
        self.level += (self.volume - self.level) * .16
        self.volume *= .94
        self.shown += ((0.0 if self.leaving else 1.0) - self.shown) * .12
        left = sum(len(w["text"]) - w["typed"] for w in self.words)
        speed = .8 * (1 + left / 30)  # буквы идут по очереди; отстав, печатает быстрее
        for word in self.words:
            if word["typed"] < len(word["text"]) and speed > 0:
                take = min(speed, len(word["text"]) - word["typed"])
                word["typed"] += take
                while len(word["stamps"]) < int(word["typed"]):
                    word["stamps"].append(time.monotonic())
                speed -= take
            word["at"] += (word["to"] - word["at"]) * .25
            word["ink"] += ((1.0 if word["firm"] else 0.0) - word["ink"]) * .1
        if self.leaving and self.shown < .02:
            self.clock.stop()
            self.hide()
        self.update()

    def ring(self, p, box, radius):
        """Бегущий по рамке свет и мягкое дыхание голоса; слова пишутся в самом поле ввода."""
        now = time.monotonic()
        below = max(0.0, min(30.0, self.height() - box.bottom() - 2))  # под полем мало места
        tint = QColor(light()[1])
        tint.setAlphaF((.07 + .12 * self.level) * self.shown / 12)
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        for step in range(1, 13):  # слоями: свет сходит на нет и нигде не обрывается краем
            k = step / 12
            p.drawRoundedRect(box.adjusted(-30 * k, -30 * k, 30 * k, below * k),
                              radius + 30 * k, radius + below * k)
        ring = QConicalGradient(box.center(), -now * 110 % 360)
        clear = QColor(light()[1])
        clear.setAlpha(0)
        ring.setColorAt(0, clear)
        ring.setColorAt(.5, clear)
        ring.setColorAt(.68, QColor(light()[0]))
        ring.setColorAt(.8, QColor(light()[1]))
        ring.setColorAt(.9, QColor(light()[2]))
        ring.setColorAt(1, clear)
        p.setBrush(Qt.NoBrush)
        for width, alpha in ((9, .22), (3.2, 1.0)):
            p.setOpacity(self.shown * (alpha + (.25 * self.level if alpha < 1 else 0)))
            p.setPen(QPen(ring, width + (self.level * 3 if alpha < 1 else 0)))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius, radius)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.target is not None:
            box = self.target()
            if box is not None:
                self.ring(p, QRectF(box), 32)
            return p.end()
        p.setRenderHint(QPainter.TextAntialiasing)
        now, box = time.monotonic(), self.field()
        if not hasattr(self, "caret"):
            self.layout_words()
        p.setOpacity(self.shown)
        p.translate(0, (1 - self.shown) * 24)
        # свечение под полем дышит с голосом
        glow = QRadialGradient(box.center().x(), box.bottom() + 20, min(box.width() * .7, box.bottom() + 20))
        tint = QColor(light()[1])
        tint.setAlphaF(.10 + .16 * self.level)
        glow.setColorAt(0, tint)
        tint.setAlphaF(0)
        glow.setColorAt(1, tint)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawRect(QRectF(0, 0, self.width(), self.height()))
        # поле
        paper = QColor(T["card"])
        p.setBrush(paper)
        p.drawRoundedRect(box, 28, 28)
        # бегущий по рамке свет
        angle = -now * 110 % 360
        ring = QConicalGradient(box.center(), angle)
        clear = QColor(light()[1])
        clear.setAlpha(0)
        ring.setColorAt(0, clear)
        ring.setColorAt(.5, clear)
        ring.setColorAt(.68, QColor(light()[0]))
        ring.setColorAt(.8, QColor(light()[1]))
        ring.setColorAt(.9, QColor(light()[2]))
        ring.setColorAt(1, clear)
        p.setBrush(Qt.NoBrush)
        for width, alpha in ((9, .22), (3.2, 1.0)):
            p.setOpacity(self.shown * (alpha + (.25 * self.level if alpha < 1 else 0)))
            p.setPen(QPen(ring, width + (self.level * 3 if alpha < 1 else 0)))
            p.drawRoundedRect(box, 28, 28)
        p.setOpacity(self.shown)
        # слова; верхние строки гаснут
        p.setClipRect(box.adjusted(2, 2, -2, -2))
        p.setFont(self.face())
        line = QFontMetricsF(self.face()).height() * 1.3
        reach_zone = line * 3.5
        # тают только когда текст не помещается: до (вместимость - 2) строк всё чёткое
        capacity = (box.height() - 54) / line
        strength = max(0.0, min(1.0, self.lines - (capacity - 2)))
        for word in self.words:
            shown = int(word["typed"])
            if shown <= 0:
                continue
            seen, text = 1.0, word["text"][:shown]
            # 13 строк чёткие, 14-я и 15-я уходят в размытие, дальше тают
            fade = max(0.0, min(1.0, (word["at"].y() - box.top() - 8 + line * .5) / reach_zone))
            fade = 1 - strength * (1 - fade)
            blur = 1 - fade  # верхние строки растворяются в размытии
            at = word["at"]
            colour = mix(light()[1], T["fg"], word["ink"])
            measure = QFontMetricsF(self.face())
            # каждая буква проявляется из лёгкого размытия
            for index, char in enumerate(text):
                age = min(1.0, (now - word["stamps"][index]) / .38) if index < len(word["stamps"]) else 1.0
                lift = ease(age)
                x = at.x() + measure.horizontalAdvance(text[:index])
                where = QPointF(x, at.y() + (1 - lift) * 4)
                if age < 1 or word["ink"] < .98 or blur > .02:
                    halo = QColor(light()[1])
                    reach = 1.2 + (1 - lift) * 2.2 + blur * 4
                    for dx, dy in ((-reach, 0), (reach, 0), (0, -reach), (0, reach)):
                        halo.setAlphaF((.16 * (1 - word["ink"]) + .22 * (1 - lift)) * fade + .1 * blur * (1 - blur))
                        p.setPen(halo)
                        p.drawText(where + QPointF(dx, dy), char)
                ink = QColor(colour)
                ink.setAlphaF(lift * (fade ** 1.6) * (.8 + .2 * word["ink"]))
                p.setPen(ink)
                p.drawText(where, char)
        if int(now * 2) % 2 == 0 or self.level > .05:
            typing = [w for w in self.words if w["typed"] > 0]
            last = typing[-1] if typing else None
            spot = (last["at"] + QPointF(QFontMetricsF(self.face()).horizontalAdvance(
                last["text"][:int(last["typed"])]) + 3, 0)) if last else self.caret
            p.setPen(QPen(QColor(light()[1]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(spot + QPointF(0, 5), spot + QPointF(0, -20))
        if self.note and not self.words:
            p.setFont(font(15, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(box, Qt.AlignCenter, self.note)
        p.end()
