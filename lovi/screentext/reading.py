"""Плашка «LOVI AI читает»: пока модель смотрит на кусок экрана, он лежит под стеклом,
по нему ходит светлая полоса, а по кромке переливается «Сияние» (как в «Удалить фон»).
Как только модель начинает писать, текст появляется прямо тут, слово за словом."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QConicalGradient, QLinearGradient, QPainter,
                           QPainterPath, QPen, QTextOption)
from PySide6.QtWidgets import QWidget

from .. import voiceparts
from ..parts import font
from ..widgets import T

IRI = ("#ff9f43", "#ff5fa2", "#c34bff", "#6a7dff", "#3ccfe0", "#ff9f43")   # цвета «Сияния»
RADIUS, LOW, HIGH = 16, 118, 170


class Reading(QWidget):
    def __init__(self, image=None, tick=lambda seconds: None):
        super().__init__()
        self.image, self.text, self.on_tick = image, "", tick
        self.began = time.monotonic()
        self.calm = 0.0                 # 0 → 1: полоса гаснет, когда пошли слова
        self.whole = 0
        self.setFixedHeight(self.wanted())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.frame)
        self.timer.start(16)

    def wanted(self):
        if self.image is None or self.image.isNull() or self.text:
            return LOW if not self.text else HIGH
        ratio = self.image.height() / max(1, self.image.width())
        return int(max(LOW - 28, min(HIGH, 340 * ratio + 24)))

    def feed(self, text):
        if text == self.text:
            return
        first = not self.text and text
        self.text = text
        if first:
            self.setFixedHeight(self.wanted())
        self.update()

    def frame(self):
        if not self.isVisible():
            return
        if self.text and self.calm < 1:
            self.calm = min(1.0, self.calm + .05)
        seconds = int(time.monotonic() - self.began)
        if seconds != self.whole:
            self.whole = seconds
            self.on_tick(seconds)
        self.update()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        self.timer.start(16)
        super().showEvent(event)

    # --- рисование ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        t = time.monotonic() - self.began
        box = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        shape = QPainterPath()
        shape.addRoundedRect(box, RADIUS, RADIUS)
        p.fillPath(shape, voiceparts.cool())
        p.save()
        p.setClipPath(shape)
        if self.calm < 1:
            p.setOpacity(1 - self.calm)
            self.paint_shot(p, box, t)
            self.paint_scan(p, box, t)
            p.setOpacity(1)
        if self.text:
            p.setOpacity(self.calm)
            self.paint_text(p, box, t)
            p.setOpacity(1)
        p.restore()
        self.paint_edge(p, box, t)

    def paint_shot(self, p, box, t):
        """Сам кусок экрана, приглушённый, чуть «дышит»."""
        if self.image is None or self.image.isNull():
            return self.paint_ghost(p, box, t)
        area = box.adjusted(10, 10, -10, -10)
        k = min(area.width() / self.image.width(), area.height() / self.image.height(), 1.6)
        w, h = self.image.width() * k, self.image.height() * k
        spot = QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)
        p.setOpacity(p.opacity() * (.34 + .06 * math.sin(t * 2.2)))
        p.drawImage(spot, self.image)
        p.setOpacity(1 - self.calm)

    def paint_ghost(self, p, box, t):
        """Без картинки: строки-заготовки с бегущим бликом."""
        tone = QColor(T["fg"])
        for row, share in enumerate((.86, .64, .78, .42)):
            line = QRectF(box.left() + 16, box.top() + 18 + row * 22, (box.width() - 32) * share, 9)
            glow = QLinearGradient(line.left(), 0, line.right(), 0)
            shift = (t * .7 + row * .12) % 1.6 - .3
            for at, alpha in ((shift - .3, 22), (shift, 60), (shift + .3, 22)):
                tone.setAlpha(alpha)
                glow.setColorAt(max(0.0, min(1.0, at)), tone)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawRoundedRect(line, 4.5, 4.5)

    def paint_scan(self, p, box, t):
        """Светлая полоса цвета «Сияния» ходит сверху вниз и обратно."""
        phase = (math.sin(t * 1.9 - math.pi / 2) + 1) / 2
        y = box.top() + 6 + (box.height() - 12) * phase
        band = QLinearGradient(box.left(), 0, box.right(), 0)
        for i, name in enumerate(IRI):
            tone = QColor(name)
            tone.setAlpha(150)
            band.setColorAt(((i / (len(IRI) - 1)) + t * .15) % 1.0, tone)
        p.setPen(QPen(band, 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(box.left() + 14, y), QPointF(box.right() - 14, y))
        for spread, alpha in ((14, 18), (7, 34)):
            haze = QLinearGradient(0, y - spread, 0, y + spread)
            tone = QColor(IRI[int(t * 1.3) % (len(IRI) - 1)])
            tone.setAlpha(0)
            haze.setColorAt(0, tone)
            haze.setColorAt(1, tone)
            tone.setAlpha(alpha)
            haze.setColorAt(.5, tone)
            p.fillRect(QRectF(box.left(), y - spread, box.width(), spread * 2), haze)

    def paint_text(self, p, box, t):
        """Что модель уже написала; новое внизу, старое уезжает вверх."""
        area = box.adjusted(12, 9, -12, -9)
        p.setPen(QColor(T["fg"]))
        face = font(13, False)
        p.setFont(face)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        tall = p.boundingRect(QRectF(0, 0, area.width(), 10_000), self.text, option).height()
        spot = QRectF(area.left(), area.top() - max(0.0, tall - area.height()), area.width(), tall)
        p.drawText(spot, self.text, option)
        last = p.boundingRect(spot, self.text, option)
        dot = QColor(T["ac"])
        dot.setAlphaF(.45 + .45 * (math.sin(t * 6) + 1) / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QPointF(min(area.right() - 4, area.left() + 4), min(area.bottom() - 4,
                                                                         last.bottom() + 6)), 3, 3)

    def paint_edge(self, p, box, t):
        """«Сияние» по кромке: цвета бегут по кругу, мягкий ореол под ними."""
        ring = QConicalGradient(box.center(), (-t * 140) % 360)
        for i, name in enumerate(IRI):
            ring.setColorAt(i / (len(IRI) - 1), QColor(name))
        edge = box.adjusted(.8, .8, -.8, -.8)
        for width, alpha in ((7, .10), (4, .18)):
            p.setOpacity(alpha * (.75 + .25 * math.sin(t * 3)))
            p.setPen(QPen(ring, width))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(edge, RADIUS, RADIUS)
        p.setOpacity(1)
        p.setPen(QPen(ring, 1.8))
        p.drawRoundedRect(edge, RADIUS, RADIUS)
