"""Наклейки «кто это» под полем: по желанию, дописываются к тому, что человек написал сам."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import marks

# (ключ значка, слово на наклейке, цвет, наклон в градусах)
KINDS = (("Зверёк", "Зверёк", "#FF8A5C", -7), ("Человечек", "Человечек", "#FFC04D", 4), ("Волшебное существо", "Волшебный", "#5DD6A6", -3),
         ("Робот", "Робот", "#6FB4FF", 6), ("Оживший предмет", "Предмет", "#B79BFF", -5))
# наклейка есть, а своих слов нет: кто будет, решит ИИ, и это видно под полем
LUCKY = {"Зверёк": ("Зверёк будет случайный", "своего"), "Человечек": ("Человечек будет случайный", "своего"),
         "Волшебное существо": ("Волшебное существо будет случайное", "своё"), "Робот": ("Робот будет случайный", "своего"),
         "Оживший предмет": ("Предмет будет случайный", "свой")}
PAPER, INK = "#FBF8F2", "#1B1613"
STUCK = 108             # высота ряда наклеек


class Picks:
    """Какая наклейка приклеена."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.kind = ""

    def flip_kind(self, kind):
        self.kind = "" if kind == self.kind else kind

    def describe(self):
        return f"Это: {self.kind}." if self.kind else ""


def die(n):
    """Вырубка наклейки: у каждой своя, в поле 56×56 вокруг центра."""
    path = QPainterPath()
    if n == 0:
        path.addEllipse(QPointF(0, 0), 28, 28)
    elif n == 1:
        path.addRoundedRect(QRectF(-27, -27, 54, 54), 12, 12)
    elif n == 2:                                        # восьмигранная печать
        for i in range(16):
            r, a = (29 if i % 2 == 0 else 23), math.pi * i / 8
            (path.lineTo if i else path.moveTo)(r * math.sin(a), -r * math.cos(a))
        path.closeSubpath()
    elif n == 3:
        for i in range(6):
            a = math.pi * i / 3
            (path.lineTo if i else path.moveTo)(30 * math.sin(a), -30 * math.cos(a))
        path.closeSubpath()
    else:                                               # капля-клякса
        path.moveTo(-1, -28)
        path.cubicTo(18, -30, 31, -16, 27, 1)
        path.cubicTo(32, 18, 17, 31, 0, 27)
        path.cubicTo(-18, 31, -30, 17, -27, 1)
        path.cubicTo(-31, -18, -18, -27, -1, -28)
    return path


class Stickers(QWidget):
    """Пять наклеек «кто это»: под мышью встают ровно и приподнимаются."""
    changed = Signal()

    def __init__(self, parent, picks):
        super().__init__(parent)
        self.picks, self.hot, self.lift = picks, -1, [0.0] * len(KINDS)
        self.setMouseTracking(True)
        self.setAccessibleName("Кто это будет: наклейки")
        self.beat = QTimer(self)
        self.beat.setInterval(16)
        self.beat.timeout.connect(self.tick)

    def spots(self):
        wide = min(96.0, self.width() / len(KINDS))
        left = (self.width() - wide * len(KINDS)) / 2
        return [QRectF(left + n * wide, 0, wide, self.height()) for n in range(len(KINDS))]

    def goal(self, n):
        return 1.0 if n == self.hot else .45 if KINDS[n][0] == self.picks.kind else 0.0

    def stir(self):
        if reduced_motion():
            self.lift = [self.goal(n) for n in range(len(KINDS))]
        else:
            self.beat.start()
        self.update()

    def tick(self):
        self.lift = [v + (self.goal(n) - v) * .28 for n, v in enumerate(self.lift)]
        if all(abs(v - self.goal(n)) < .01 for n, v in enumerate(self.lift)):
            self.lift = [self.goal(n) for n in range(len(KINDS))]
            self.beat.stop()
        self.update()

    def under(self, at):
        return next((n for n, box in enumerate(self.spots()) if box.contains(at)), -1)

    def mouseMoveEvent(self, event):
        hot = self.under(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot >= 0 else Qt.ArrowCursor)
            self.stir()

    def leaveEvent(self, _):
        self.hot = -1
        self.stir()

    def mousePressEvent(self, event):
        n = self.under(event.position())
        if n >= 0:
            self.picks.flip_kind(KINDS[n][0])
            self.stir()
            self.changed.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for n, box in enumerate(self.spots()):
            key, word, colour, tilt = KINDS[n]
            on, up = key == self.picks.kind, self.lift[n]
            p.save()
            p.translate(box.center().x(), 48 - 6 * up)
            p.rotate(tilt * (1 - min(1.0, up * 2)))
            p.scale(1 + .08 * up, 1 + .08 * up)
            shape = die(n)
            for off, alpha in ((5 + 4 * up, 40), (3 + 3 * up, 55)):             # мягкая тень в два слоя
                p.fillPath(shape.translated(0, off), QColor(0, 0, 0, alpha))
            p.setPen(QPen(QColor(T["ac"] if on else PAPER), 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(shape)
            p.fillPath(shape, QColor(colour))
            art.sign(p, "pc:" + key, QRectF(-17, -17, 34, 34), INK, 1.7)
            wide = QFontMetricsF(face(12, 800)).horizontalAdvance(word) + 16
            pill = QRectF(-wide / 2, 27, wide, 19)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if on else PAPER))
            p.drawRoundedRect(pill, 7, 7)
            text(p, pill, word, 12, T["on"] if on else INK, 800)
            p.restore()
