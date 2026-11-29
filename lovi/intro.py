"""Стартовая заставка «Крючок»: леска ныряет, подсекает каплю и вытаскивает буквы."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .brand import SHORT, pill, pill_size
from .parts import font
from .smart import bolt
from .typeface import display
from .widgets import T, window_shape

LENGTH = 3.0
WORD, SIZE, SUB = SHORT, 104, "лови · меняй · сжимай"
TAIL, GAP = 56, 18  # кегль «Studio» и просвет перед пилюлей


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


def letters():
    """[(контур буквы с центром в нуле по горизонтали, место центра в слове)]."""
    face = display(SIZE, QFont.Black)
    metrics = QFontMetricsF(face)
    wide = [metrics.horizontalAdvance(c) for c in WORD]
    gap = SIZE * .04
    x = -(sum(wide) + gap * (len(WORD) - 1) + GAP + pill_size(TAIL)[0]) / 2  # по центру вся вывеска
    middle = metrics.capHeight() / 2
    result = []
    for char, width in zip(WORD, wide):
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        path.addText(-width / 2, middle, face, char)
        result.append((path, x + width / 2))
        x += width + gap
    return result


class Intro(QWidget):
    done = Signal()

    def __init__(self, parent, drop_path):
        super().__init__(parent)
        self.drop_path = drop_path
        self.letters = letters()
        self.t = 0.0
        self.over = False
        self.started = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)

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
    def paintEvent(self, _):
        t = self.t
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        shape = window_shape(self.rect())
        p.fillPath(shape, QColor(T["bg"]))
        p.setClipPath(shape)
        w, h = self.width(), self.height()
        x0, home = w / 2, h * .30
        water = home + 285

        dive = ease_io(clamp(t, 0, .75))
        pull = back(clamp(t, .95, 1.75), 1.2)
        hy = mix(-60, water + 44, dive) if t < .95 else mix(water + 44, home + 35, pull)
        swing = math.sin(t * 5.2) * mix(26, 0, clamp(t, 1.2, 2.5)) * (1 if t > .95 else .5)
        x = x0 + swing
        off = ease_io(clamp(t, 2.35, 2.85))

        self.paint_water(p, t, water, clamp(t, 0, .35) * (1 - clamp(t, 2.1, 2.5)))
        if .75 < t < 1.6:
            self.paint_splash(p, t - .75, x0, water)
        dy = hy + 62 * pull

        if off < 1:  # леска и крючок
            p.setOpacity(1 - off)
            top = hy - 34 if t < .95 else mix(hy - 34, dy - 58, clamp(t, .95, 1.1))
            end = top - off * 300
            line = QPainterPath(QPointF(x0, -10))
            line.quadTo(x0 + swing * .2, end * .5, x, end)
            p.strokePath(line, QPen(QColor(T["fg"]), 2.4, Qt.SolidLine, Qt.RoundCap))
            if t < 1.05:
                hook = QPainterPath(QPointF(x, hy - 36))
                hook.lineTo(x, hy)
                hook.arcTo(QRectF(x - 32, hy - 16, 32, 32), 0, -189)
                hook.lineTo(x - 34, hy - 12)
                p.strokePath(hook, QPen(QColor(T["ac"]), 5, Qt.SolidLine, Qt.RoundCap,
                                        Qt.RoundJoin))
            p.setOpacity(1)

        if t < .95:
            return
        grow = back(clamp(t, .95, 1.35))
        settle = ease_io(clamp(t, 2.3, 2.95))
        cx, cy = mix(x, x0, settle), mix(dy, home, settle)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawPath(self.drop_path(cx, cy, mix(112 * grow, 104, settle),
                                  mix(122 * grow, 104 * 1.08, settle), 1))
        window = self.parent()
        charge = getattr(window, "bolt_shown", 0.0) * clamp(t, 2.6, 2.95)
        if charge > .02:  # умный режим: капля приезжает уже заряженной
            p.setBrush(QColor(T["on"]))
            p.drawPath(bolt(cx, cy + 4, 48 * charge))

        for i, (path, centre) in enumerate(self.letters):
            up = back(clamp(t, 1.05 + i * .09, 1.8 + i * .09), .7)
            gone = clamp(t, 2.25 + i * .04, 2.6 + i * .04)
            if gone >= 1:
                continue
            lag = math.sin(t * 5.2 - .7 - i * .5) * mix(30, 0, clamp(t, 1.3, 2.4))
            p.save()
            p.setOpacity(1 - gone)
            p.translate(x0 + centre + lag, mix(h + 100, home + 232, up) + gone * 60)
            p.rotate(math.degrees(lag * .006))
            p.fillPath(path, QColor(T["fg"]))
            p.restore()
        self.paint_pill(p, t, x0, home)
        shown = clamp(t, 1.75, 2.05) * (1 - clamp(t, 2.2, 2.45))
        if shown > 0:
            p.setOpacity(shown)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(17))
            p.drawText(QRectF(0, home + 301, w, 30), Qt.AlignCenter, SUB)

    def paint_pill(self, p, t, x0, home):
        open_ = back(clamp(t, 1.5, 2.05), .8) if t > 1.5 else 0.0
        gone = clamp(t, 2.41, 2.76)
        if open_ <= 0 or gone >= 1:
            return
        path, centre = self.letters[-1]
        left = x0 + centre + path.boundingRect().right() + GAP
        p.setOpacity(1 - gone)
        pill(p, left, home + 232 + gone * 60, TAIL, open_)
        p.setOpacity(1)

    def paint_water(self, p, t, water, alpha):
        if alpha <= 0:
            return
        x0 = self.width() / 2
        for n in range(2):
            wave = QPainterPath()
            for x in range(0, self.width() + 9, 8):
                bump = 0.0
                if t > .75:
                    bump = (math.exp(-((x - x0) / 130) ** 2) * 34 * math.exp(-(t - .75) * 2.2)
                            * math.cos((t - .75) * 13 - abs(x - x0) * .03))
                y = water + n * 14 + math.sin(x * .018 + t * (3 + n) + n * 2) * 5 - bump
                wave.lineTo(x, y) if x else wave.moveTo(x, y)
            color = QColor(T["ac"])
            color.setAlphaF(alpha * (.3 if n else .8))
            p.strokePath(wave, QPen(color, 3))

    def paint_splash(self, p, q, x0, water):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        for i in range(14):
            angle = -math.pi * (.12 + .76 * i / 13)
            speed = 190 + i * 37 % 90
            x = x0 + math.cos(angle) * speed * q
            y = water + math.sin(angle) * speed * q * 1.5 + 420 * q * q
            if y < water + 6 and q < 1:
                p.drawEllipse(QPointF(x, y), 5 * (1 - q), 5 * (1 - q))
