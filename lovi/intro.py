"""Стартовая заставка «Стекло»: цветной шар выезжает из-за матовой плашки, под ней
проявляется название, и всё мягко растворяется в программе."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import pace
from .brand import SHORT, pill, pill_size
from .typeface import logo
from .widgets import T, window_shape
from .mosaic import gaussian

LENGTH = 2.1
LEAVE = 1.62          # с этого момента заставка растворяется
SIZE, TAIL, GAP = 62, 35, 14
PAD = 24               # запас сверху и снизу: шар вылетает выше плашки
WIDE, HIGH = 460, 292 + 2 * PAD  # холст знака и слова


def clamp(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_io(x):
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def back(x, force=1.7):
    return 1 + (force + 1) * (x - 1) ** 3 + force * (x - 1) ** 2


def mix(a, b, t):
    return a + (b - a) * t


def soft(t, a, b):
    """Быстрый разгон и долгое мягкое торможение."""
    return 1 - (1 - clamp(t, a, b)) ** 4


def canvas(ratio):
    image = QImage(int(WIDE * ratio), int(HIGH * ratio), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.transparent)
    return image


def blur(image, factor):
    """Дешёвое размытие: уменьшить и растянуть обратно."""
    small = image.scaled(max(1, image.width() // factor), max(1, image.height() // factor),
                         Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out = small.scaled(image.width(), image.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out.setDevicePixelRatio(image.devicePixelRatio())
    return out


def painter(image):
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    return p


def mixed(p, sharp, blurred, clear, opacity=1.0, shift=0.0):
    """Картинка «на пути из размытия»: clear 0 — только размытая, 1 — только резкая."""
    base = p.opacity()
    for image, share in ((blurred, 1 - clear), (sharp, clear)):
        if share * opacity > .004:
            p.setOpacity(base * share * opacity)
            p.drawImage(QPointF(0, shift), image)
    p.setOpacity(base)


class Intro(QWidget):
    done = Signal()

    def __init__(self, parent, drop_path):
        super().__init__(parent)
        self.drop_path = drop_path
        self.t = 0.0
        self.over = False
        self.started = None
        self.parts = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        pace.tune(self.timer).start()

    def step(self):
        if self.started is None:  # отсчёт с первого кадра, а не с создания окна
            self.started = time.monotonic()
        self.t = time.monotonic() - self.started
        if self.t >= LENGTH:
            self.finish()
        else:
            self.update()

    def finish(self):
        if self.over:
            return
        self.over = True
        self.timer.stop()
        self.hide()
        self.done.emit()
        self.deleteLater()

    def mousePressEvent(self, event):
        if event.position().y() < 56:
            event.ignore()  # за верх окно перетаскивают
        else:
            self.finish()

    # --- рисунок ---
    def prepare(self):
        """Всё неподвижное рисуется один раз: шар, его размытая копия и слово."""
        ratio = max(2.0, self.devicePixelRatioF())
        orb = canvas(ratio)
        p = painter(orb)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QRectF(WIDE / 2 - 48, 27, 96, 96))
        p.end()
        word = canvas(ratio)
        p = painter(word)
        face = logo(SIZE, QFont.Black)
        wide = QFontMetricsF(face).horizontalAdvance(SHORT)
        left = (WIDE - wide - GAP - pill_size(TAIL)[0]) / 2
        middle = 226
        p.setFont(face)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(left, middle - 50, wide + 20, 100), Qt.AlignLeft | Qt.AlignVCenter, SHORT)
        pill(p, left + wide + GAP, middle, TAIL)
        p.end()
        self.parts = (orb, gaussian(orb, 40), word, gaussian(word, 22), ratio)  # гаусс: без квадратиков

    def scene(self, t):
        if self.parts is None:
            self.prepare()
        orb, haze, word, mist, ratio = self.parts
        image = canvas(ratio)
        p = painter(image)
        p.translate(0, PAD)
        dark = QColor(T["bg"]).lightness() < 128
        x0 = WIDE / 2 - 75                       # квадрат знака 150×150

        # шар: выезжает из-за плашки вправо-вверх
        move = soft(t, .18, .94)
        size = .4 + .6 * move
        centre = QPointF(x0 + 75 + 30 * move, 75 - 30 * move)

        def ball(picture, alpha):
            p.save()
            p.setOpacity(alpha)
            p.translate(centre)
            p.scale(size, size)
            p.drawImage(QPointF(-WIDE / 2, -75), picture)
            p.restore()

        ball(orb, min(1.0, move * 1.6))

        # матовая плашка с каплей
        up = soft(t, 0, .62)
        grow = .86 + .14 * up
        pane = QRectF(x0 + 6, 14, 126, 122)
        p.save()
        p.translate(pane.center().x(), pane.center().y() + 14 * (1 - up))
        p.scale(grow, grow)
        p.translate(-pane.center())
        shape = QPainterPath()
        shape.addRoundedRect(pane, 36, 36)
        p.setOpacity(up)
        p.setPen(Qt.NoPen)
        for spread, alpha in ((12, 6), (8, 9), (4, 14)):
            p.setBrush(QColor(0, 0, 0, alpha if dark else alpha // 2))
            p.drawRoundedRect(pane.adjusted(-spread, -spread + 8, spread, spread + 8),
                              36 + spread, 36 + spread)
        p.save()
        p.setClipPath(shape)
        p.fillPath(shape, QColor(T["bg"]))
        ball(haze, min(1.0, move * 1.6) * up)
        p.restore()
        tint = QColor(T["soft" if dark else "card"])
        tint.setAlpha(130)
        p.fillPath(shape, tint)
        p.strokePath(shape, QPen(QColor(255, 255, 255, 46 if dark else 240), 1))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawPath(self.drop_path(pane.center().x(), pane.center().y(), 44, 49, 1))
        p.restore()

        shown = soft(t, .42, 1.12)
        mixed(p, word, mist, shown, min(1.0, shown * 1.3), 16 * (1 - shown))
        p.end()
        return image

    def paintEvent(self, _):
        t = self.t
        p = painter(self)
        shape = window_shape(self.rect())
        p.setClipPath(shape)
        gone = clamp(t, LEAVE, LENGTH) ** 2       # разгоняется к концу
        p.setOpacity(1 - gone)
        p.fillPath(shape, QColor(T["bg"]))
        image = self.scene(min(t, LEAVE))
        p.translate(self.width() / 2, self.height() / 2)
        grow = 1 + .06 * gone
        p.scale(grow, grow)
        p.translate(-WIDE / 2, -HIGH / 2)
        if gone:
            mixed(p, image, blur(image, 9), 1 - gone)
        else:
            p.drawImage(QPointF(0, 0), image)
