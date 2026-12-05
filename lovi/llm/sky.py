"""«Созвездие»: сфера рассыпается на искры, и из них собирается каждое новое слово."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T

FLIGHT = .65
SPARKS = 18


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
        self.stars = [(random.random() * 6.3, 46 + random.random() * 92,
                       .2 + random.random() * .8, 1 + random.random() * 2.1)
                      for _ in range(230)]
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.words, self.flying = [], []
        self.level = self.shown = self.volume = 0.0
        self.leaving = False
        self.note = ""
        self.hide()

    def begin(self, note=""):
        self.words, self.flying, self.note = [], [], note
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
        """Новое прочтение: прежние слова остаются на местах, новые прилетают искрами."""
        self.note = ""
        now = time.monotonic()
        fresh = []
        for index, text in enumerate([*firm, *draft]):
            old = self.words[index] if index < len(self.words) else None
            if old and old["text"] == text:
                word = old
            else:
                word = {"text": text, "born": now + len(fresh) * .07, "at": None, "ink": 0.0}
                fresh.append(word)
            word["firm"] = index < len(firm)
            if index < len(self.words):
                self.words[index] = word
            else:
                self.words.append(word)
        del self.words[len(firm) + len(draft):]
        self.layout_words()
        for word in fresh:
            self.throw(word)

    def centre(self):
        return QPointF(self.width() / 2, min(170.0, self.height() * .3))

    def face(self):
        item = font(26 if self.width() >= 560 else 21)
        return item

    def layout_words(self):
        measure = QFontMetricsF(self.face())
        space, high = measure.horizontalAdvance(" ") * 1.4, measure.height() * 1.35
        limit = max(200.0, self.width() - 40)
        lines, line, wide = [], [], 0.0
        for word in self.words:
            long = measure.horizontalAdvance(word["text"])
            if line and wide + space + long > limit:
                lines.append((line, wide))
                line, wide = [], 0.0
            wide += (space if line else 0) + long
            line.append((word, long))
        if line:
            lines.append((line, wide))
        top = self.centre().y() + 150
        room = max(1, int((self.height() - top) // high) + 1)
        hidden = max(0, len(lines) - room)  # длинная речь: видно последние строки
        for row, (line, wide) in enumerate(lines):
            x = (self.width() - wide) / 2
            for word, long in line:
                word["to"] = QPointF(x, top + (row - hidden) * high)
                word["long"] = long
                word["gone"] = row < hidden
                if word["at"] is None:
                    word["at"] = QPointF(word["to"])
                x += long + space

    def throw(self, word):
        if word.get("gone"):
            return
        centre, to = self.centre(), word["to"]
        for i in range(SPARKS):
            start = centre + QPointF(random.uniform(-65, 65), random.uniform(-45, 45))
            end = to + QPointF(random.random() * word["long"], random.uniform(-12, 8))
            self.flying.append((word["born"] - .1 + i * .007, start, end))

    def resizeEvent(self, _):
        self.layout_words()

    def tick(self):
        self.level += (self.volume - self.level) * .16
        self.volume *= .94
        self.shown += ((0.0 if self.leaving else 1.0) - self.shown) * .12
        for word in self.words:
            word["at"] += (word["to"] - word["at"]) * .2
            word["ink"] += ((1.0 if word["firm"] else 0.0) - word["ink"]) * .1
        now = time.monotonic()
        self.flying = [f for f in self.flying if now - f[0] < FLIGHT]
        if self.leaving and self.shown < .02:
            self.clock.stop()
            self.hide()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        now = time.monotonic()
        centre, grow = self.centre(), 1 + self.level * .55
        accent = QColor(T["ac"])

        def dot(x, y, radius, alpha):
            accent.setAlphaF(max(0.0, min(1.0, alpha * self.shown)))
            p.setBrush(accent)
            p.drawEllipse(QPointF(x, y), radius, radius)

        spread = .35 + .65 * ease(self.shown)  # из сферы наружу
        for angle, radius, speed, size in self.stars:
            turn = angle + now * speed
            dot(centre.x() + math.cos(turn) * radius * grow * spread,
                centre.y() + math.sin(turn) * radius * .58 * grow * spread,
                size * (.7 + self.level), .25 + .5 * speed)
        for born, start, end in self.flying:
            share = (now - born) / FLIGHT
            if share < 0:
                continue
            go = ease(share)
            at = start + (end - start) * go
            dot(at.x(), at.y() - math.sin(share * math.pi) * 36, 2.2, 1 - share * share)
        p.setFont(self.face())
        for word in self.words:
            seen = ease((now - word["born"] - .35) / .5)
            if word.get("gone") or seen <= 0:
                continue
            colour = mix(T["mu"], T["fg"], word["ink"])
            colour.setAlphaF(seen * self.shown * (.7 + .3 * word["ink"]))
            p.setPen(colour)
            p.drawText(word["at"] + QPointF(0, (1 - seen) * 12), word["text"])
        if self.note and not self.words:
            p.setFont(font(15, False))
            colour = QColor(T["mu"])
            colour.setAlphaF(self.shown)
            p.setPen(colour)
            p.drawText(QRectF(0, centre.y() + 130, self.width(), 30), Qt.AlignCenter, self.note)
        p.end()
