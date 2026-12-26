"""«Пыльца»: magnet-ссылка рассыпается пылинками и складывается в строку загрузки."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QWidget

from .. import pace
from ..widgets import T

COUNT = 2200                # пылинок
LINK_SHOWN = 0.35           # столько ссылка видна целой
SOLID = (2.05, 2.55)        # пылинки превращаются в настоящую строку
FINISH = 3.1
PAL = ("#ff5c39", "#17a673", "#2f8cff", "#7a5cff", "#f2a93b")


def seg(t, a, b):
    return min(1.0, max(0.0, (t - a) / (b - a)))


def ease(k):
    return 4 * k * k * k if k < .5 else 1 - (-2 * k + 2) ** 3 / 2


def rnd(i):
    s = math.sin(i * 127.1 + 11.7) * 43758.5453
    return s - math.floor(s)


def spread(points):
    """Ровно COUNT точек из того, что нашли."""
    return [points[int((i + rnd(i) * .9) * len(points) / COUNT) % len(points)]
            for i in range(COUNT)]


def sample(image, origin, keep):
    found = []
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            colour = image.pixelColor(x, y)
            if keep(colour):
                found.append((origin.x() + x, origin.y() + y, colour.rgb()))
    return found


class Dust(QWidget):
    def __init__(self, window, link, row, spot, done):
        """row — снимок строки загрузки, spot — где она стоит в окне, done — когда всё готово."""
        super().__init__(window)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(window.rect())
        self.row, self.spot, self.done = row, spot, done
        self.text = link if len(link) <= 52 else link[:52] + "…"
        self.face = QFont()
        self.face.setFamilies(["Consolas", "Menlo", "monospace"])
        self.face.setPixelSize(20)
        self.face.setBold(True)
        wide = min(720, self.width() - 40)
        self.line = QRectF((self.width() - wide) / 2, self.height() * .6, wide, 36)

        ink = QImage(int(wide), 36, QImage.Format_ARGB32)
        ink.fill(Qt.transparent)
        p = QPainter(ink)
        self.write(p, QRectF(0, 0, wide, 36))
        p.end()
        accent = QColor(T["ac"]).rgb()
        start = sample(ink, self.line.topLeft(), lambda c: c.alpha() > 90) \
            or [(self.line.center().x(), self.line.center().y(), accent)]
        flat = row.toImage().scaled(int(spot.width()), int(spot.height()),
                                    Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        card = QColor(T["card"])

        def marked(c):  # всё, что на карточке не фон: значок, буквы, рамка, полоса
            return c.alpha() > 90 and abs(c.red() - card.red()) + abs(c.green() - card.green()) \
                + abs(c.blue() - card.blue()) > 45

        end = sample(flat, spot.topLeft(), marked) \
            or [(spot.center().x(), spot.center().y(), accent)]
        # цели перемешаны, чтобы пылинки не летели строем
        end = [point for _, point in sorted((rnd(i + 31), point)
                                            for i, point in enumerate(spread(end)))]
        self.pairs = list(zip(spread(start), end))
        self.colours = [QColor(c) for c in PAL]
        self.since = time.monotonic()
        self.timer = QTimer(self)
        pace.tune(self.timer)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.show()
        self.raise_()

    def write(self, p, box):
        p.setFont(self.face)
        p.setPen(QColor(T["ac"]))
        p.drawText(box, Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.text, Qt.ElideRight, int(box.width())))

    def stop(self):
        self.timer.stop()
        self.hide()
        self.deleteLater()
        self.done()

    def tick(self):
        if time.monotonic() - self.since > FINISH:
            return self.stop()
        self.update()

    def paintEvent(self, _):
        t = time.monotonic() - self.since
        p = QPainter(self)
        solid = seg(t, *SOLID)
        if t < LINK_SHOWN + .25:
            p.setOpacity(seg(t, 0, .2) * (1 - seg(t, LINK_SHOWN, LINK_SHOWN + .25)))
            self.write(p, self.line)
        if t >= LINK_SHOWN and solid < 1:
            self.grains(p, t, (1 - solid) * seg(t, LINK_SHOWN, LINK_SHOWN + .2))
        if solid > 0:
            p.setOpacity(solid)
            p.drawPixmap(self.spot, self.row, QRectF(self.row.rect()))
            self.sparks(p, t)
        p.end()

    def grains(self, p, t, alpha):
        p.setOpacity(alpha * .95)
        left, wide = self.line.x(), self.line.width()
        for i, ((sx, sy, from_rgb), (tx, ty, to_rgb)) in enumerate(self.pairs):
            delay = (sx - left) / wide * .35 + rnd(i) * .25
            k = ease(seg(t, LINK_SHOWN + delay, 1.7 + delay * .75))
            sway = math.sin(k * math.pi)
            x = sx + (tx - sx) * k + math.sin(k * 7 + rnd(i + 1) * 6.28 + t * 2) \
                * (40 + rnd(i + 2) * 120) * sway
            y = sy + (ty - sy) * k - sway * (50 + rnd(i + 3) * 150) \
                + math.cos(k * 9 + i) * 22 * sway
            size = 1.6 + rnd(i + 4) * 1.6 * (1 + sway)
            colour = self.colours[i % 5] if .08 < k < .92 else \
                QColor.fromRgb(from_rgb if k < .5 else to_rgb)
            p.fillRect(QRectF(x - size / 2, y - size / 2, size, size), colour)

    def sparks(self, p, t):
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for i in range(90):
            k = seg(t, SOLID[0] + rnd(i) * .35, SOLID[0] + .6 + rnd(i) * .35)
            if not 0 < k < 1:
                continue
            edge = self.spot.top() if rnd(i + 2) < .5 else self.spot.bottom()
            p.setOpacity(1 - k)
            p.setBrush(self.colours[i % 5])
            p.drawEllipse(QPointF(self.spot.left() + rnd(i + 1) * self.spot.width()
                                  + (rnd(i + 3) - .5) * 60 * k,
                                  edge + (rnd(i + 4) - .5) * 70 * k), 1.7, 1.7)
