"""Dock: настройки. Слева живой экран с твоим доком, справа вид, движение, поведение и состав."""
import hashlib
import math
import os
import threading
import time

from PySide6.QtCore import QEasingCurve, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from .. import alone, clip, pageturn, voiceparts
from ..hotkey import art, system
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat, scroller
from ..llm.smooth import SmoothLine
from ..pace import tune
from ..prefs.kit import glass_switch
from ..smart import halt
from ..studio import TOP, FullPage, text
from ..toolparts import painter
from ..viewers.stage import Fader
from ..voiceparts import cool, header, place_header
from ..widget.shop import scene
from ..widgets import T, animate, reduced_motion
from ..showcase import glass_lens
from . import faces, looks, redraw, service, shelf, signs, wild, win
from .bar import echoes
from .row import Row, drop, hop

SIDE, GAP = 22, 14
TILES = ("#5A7BFF", "#3FB37F", "#E0628F", "#E9A23B", "#7B6CF0", "#E5604D", "#2FA8B8")
TABS = (("look", "Вид", "image"), ("move", "Движение", "wavy"), ("act", "Поведение", "gear"), ("mix", "Состав", "grid"))
LOOKS = (("look", "Настройки", "d:style"), ("wild", "Темы", "d:swatch"))    # два подраздела внутри «Вида»
ORDER = ("look", "wild", "move", "act", "mix")
art.PATHS.update({"d:swatch": "M11 17a4 4 0 0 1-8 0V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2zM16.700 13H19a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H7M7 17h.01M11 8l2.300-2.300a2.400 2.400 0 0 1 3.400 0l1.900 1.900a2.400 2.400 0 0 1 0 3.400L9.900 19.700",
                  "d:l": "M3 4h18v16H3zM6 7v10", "d:b": "M3 4h18v16H3zM8 17h8", "d:r": "M3 4h18v16H3zM18 7v10", "d:hide": "M4 5h16M12 9v9M8 14l4 4l4-4", "d:room": "M3 4h18v16H3zM3 16h18M8 7h8v6H8z",
                  "d:win": "M3 5h18v14H3zM3 9h18", "d:text": "M5 6h14M12 6v13", "d:style": "M12 3a9 9 0 1 0 0 18c1.500 0 2-1 1.500-2c-.8-1.800 .3-3 2-3h2.500a3 3 0 0 0 3-3c0-5.500-4-10-9-10M7.500 12h.1M9.500 7.500h.1M14.500 7.500h.1",
                  "d:size": "M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7", "d:icon": "M5 5h14v14H5z", "d:gap": "M4 5v14M20 5v14M8 12h8M10 9.500L7.500 12l2.500 2.500M14 9.500l2.500 2.500L14 14.500",
                  "d:rise": "M4 20h16M12 16V4M8 8l4-4l4 4", "d:inset": "M4 4v16M8 12h12M16 8l4 4l-4 4", "d:drop": "M4 4h16M12 8v12M8 16l4 4l4-4", "d:side": "M4 12h16M7 9l-3 3l3 3M17 9l3 3l-3 3", "d:tall": "M12 4v16M9 7l3-3l3 3M9 17l3 3l3-3",
                  "d:place": "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M12 9v6M9 12h6", "d:mouse": "M6 4l12 7l-5 1.500L10.500 18z", "d:go": "M8 5l10 7l-10 7z", "d:open": "M5 5h14v10H5zM12 19.500h.1", "d:force": "M4 17a8 8 0 0 1 16 0M12 17l4-5",
                  "d:tips": "M4 5h16v11H12l-4 4v-4H4zM8 10.500h8", "d:live": "M5 14v-4M9 17V7M13 20V4M17 16V8M21 13v-2", "d:eye": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6M12 10a2 2 0 1 0 0 4a2 2 0 0 0 0-4",
                  "d:round": "M4 20v-7a9 9 0 0 1 9-9h7", "d:clear": "M12 3s6.500 7 6.500 11.500a6.500 6.500 0 0 1-13 0C5.500 10 12 3 12 3M12 8v13", "d:edge": "M4 4h16v16H4zM8 8h8v8H8z", "d:shade": "M4 4h12v12H4zM8 20h12V8", "d:pad": "M3 3h18v18H3zM12 6.500v3M12 14.500v3M6.500 12h3M14.500 12h3",
                  "d:theme": "M12 4a8 8 0 1 0 0 16zM12 4a8 8 0 0 1 0 16M12 4v16", "d:mono": "M12 3a9 9 0 1 0 0 18zM12 3a9 9 0 0 1 0 18"})


class Subtabs(QWidget):
    """«Настройки» и «Темы» в одной строке с вкладками. Мало места — плавно сжимаются в две круглые кнопки."""
    changed = Signal(str)
    moved = Signal()
    WIDE, HIGH, ROUND, BETWEEN = 122, 38, 38, 8

    def __init__(self, options, current, parent):
        super().__init__(parent)
        self.options, self.current, self.tight, self.t, self.hot = options, current, False, 0.0, None
        self.at = float(self.index(current))
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Настройки или темы")
        self.fold, self.slide = QVariantAnimation(self), QVariantAnimation(self)
        for anim, take in ((self.fold, self.folded), (self.slide, self.slid)):
            anim.setDuration(320)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.valueChanged.connect(take)
        self.folded(0.0)

    def index(self, key):
        return next(n for n, (k, _, _) in enumerate(self.options) if k == key)

    def full(self):
        return self.WIDE * len(self.options)

    def small(self):
        return self.ROUND * len(self.options) + self.BETWEEN * (len(self.options) - 1)

    def run(self, anim, start, end, take):
        anim.stop()
        if reduced_motion() or not self.isVisible():
            return take(end)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.start()

    def squeeze(self, tight):
        if tight != self.tight:
            self.tight = tight
            self.run(self.fold, self.t, float(tight), self.folded)

    def folded(self, t):
        self.t = float(t)
        self.setFixedSize(round(self.full() + (self.small() - self.full()) * self.t), self.HIGH)
        self.moved.emit()
        self.update()

    def slid(self, at):
        self.at = float(at)
        self.update()

    def select(self, key):
        if key == self.current:
            return
        self.current = key
        self.run(self.slide, self.at, float(self.index(key)), self.slid)
        self.changed.emit(key)

    def cell(self, n):
        wide = self.WIDE + (self.ROUND - self.WIDE) * self.t
        return QRectF(n * (wide + self.BETWEEN * self.t), 0, wide, self.HIGH)

    def under(self, at):
        return next((n for n in range(len(self.options)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        hot = self.under(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setToolTip(self.options[hot][1] if hot is not None and self.tight else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.under(event.position())
        if n is not None and event.button() == Qt.LeftButton:
            self.select(self.options[n][0])

    def paintEvent(self, _):
        p, t = painter(self), self.t
        tint = lambda alpha: QColor(*QColor(T["ac"]).getRgb()[:3], round(alpha))
        p.setPen(Qt.NoPen)
        p.setBrush(tint(38 * (1 - t)))                                  # общая подложка тает, у кнопок появляются свои
        p.drawRoundedRect(QRectF(self.rect()), self.HIGH / 2, self.HIGH / 2)
        for n in range(len(self.options)):
            p.setBrush(tint(38 * t + (26 if n == self.hot else 0)))
            p.drawEllipse(self.cell(n)) if t > .99 else p.drawRoundedRect(self.cell(n), self.HIGH / 2, self.HIGH / 2)
        a, b = self.cell(int(self.at)), self.cell(min(len(self.options) - 1, int(self.at) + 1))
        share, inset = self.at - int(self.at), 4 * (1 - t)
        lens = QRectF(a.x() + (b.x() - a.x()) * share, 0, a.width(), self.HIGH).adjusted(inset, inset, -inset, -inset)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(lens, lens.height() / 2, lens.height() / 2)
        font = p.font()
        font.setPixelSize(13)
        font.setWeight(font.Weight.DemiBold)
        p.setFont(font)
        for n, (key, word, mark) in enumerate(self.options):
            box, colour = self.cell(n), T["on" if key == self.current else "fg"]
            long = p.fontMetrics().horizontalAdvance(word)
            left = box.center().x() - (16 + (8 + long) * (1 - t)) / 2
            art.sign(p, mark, QRectF(left, (self.HIGH - 16) / 2, 16, 16), colour, 2)
            words = max(0.0, 1 - t * 1.8)
            if words:
                p.setOpacity(words)
                p.setPen(QColor(colour))
                p.drawText(QRectF(left + 24, 0, long + 4, self.HIGH), Qt.AlignLeft | Qt.AlignVCenter, word)
                p.setOpacity(1)
                p.setPen(Qt.NoPen)


class Choice(QWidget):
    """Ряд карточек: на каждой маленький живой рисунок того, что она меняет."""
    picked = Signal(str)
    HIGH = 104

    def __init__(self, kind, options, value):
        super().__init__()
        self.kind, self.options, self.value, self.hot, self.clock, self.beat = kind, options, value, None, 0.0, 0.0
        self.setFixedHeight(self.HIGH)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName({"style": "Стиль", "pos": "Где стоит", "hover": "Под мышью", "launch": "Запуск", "mark": "Что открыто", "show": "Когда показывать", "theme": "Тема", "sign": "Какими рисовать значки"}[kind])
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def live(self):
        now = time.monotonic()                          # по настоящему времени: пропал кадр — движение не споткнулось
        dt, self.beat = min(.05, now - self.beat), now
        if not self.window().isMinimized() and self.visibleRegion().isEmpty() is False:
            self.clock += dt
            self.update()

    def showEvent(self, _):
        if self.kind in ("hover", "launch", "show") and not reduced_motion():
            self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def cell(self, n):
        w = (self.width() - (len(self.options) - 1) * 10) / len(self.options)
        return QRectF(n * (w + 10), 0, w, self.HIGH)

    def mouseMoveEvent(self, event):
        hot = next((n for n in range(len(self.options)) if self.cell(n).contains(event.position())), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = next((n for n in range(len(self.options)) if self.cell(n).contains(event.position())), None)
        if n is not None:
            self.choose(self.options[n][0])

    def keyPressEvent(self, event):
        names = [k for k, _ in self.options]
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step:
            return self.choose(names[(names.index(self.value) + step) % len(names)])
        super().keyPressEvent(event)

    def choose(self, key):
        if key != self.value:
            self.value = key
            self.update()
            self.picked.emit(key)

    def paintEvent(self, _):
        p = painter(self)
        for n, (key, name) in enumerate(self.options):
            box, on = self.cell(n), key == self.value
            p.setPen(QPen(QColor(T["ac"]), 1.8) if on else Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 20, 20)
            pane = QRectF(box.left() + 8, box.top() + 8, box.width() - 16, 60)
            p.save()
            path = QPainterPath()
            path.addRoundedRect(pane, 14, 14)
            p.setClipPath(path)
            fill = QLinearGradient(pane.topLeft(), pane.bottomRight())
            for at, tone in ((0, "#5673B4"), (.55, "#B9857E"), (1, "#574077")):
                fill.setColorAt(at, QColor(tone))
            p.fillRect(pane, fill)
            self.draw(p, pane, key)
            p.restore()
            text(p, QRectF(box.left(), box.bottom() - 32, box.width(), 24), name, 12.5, T["fg" if on else "mu"], 700)

    @staticmethod
    def arrow(p, x, y):
        """Стрелка мыши."""
        path = QPainterPath()
        path.moveTo(x, y)
        for a, b in ((0, 12), (2.9, 9.4), (4.8, 13.4), (6.8, 12.5), (5, 8.600), (8.8, 8.4)):
            path.lineTo(x + a, y + b)
        path.closeSubpath()
        p.setPen(QPen(QColor(20, 18, 24, 190), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#FFFFFF"))
        p.drawPath(path)
        p.setPen(Qt.NoPen)

    def draw(self, p, pane, key):
        c, t = pane.center(), self.clock
        def dots(y, size, step, scales=None, lifts=None, count=5):
            """Значки в ряд: выросший раздвигает соседей."""
            scales, lifts = scales or [1] * count, lifts or [0] * count
            x = c.x() - (sum(size * k for k in scales) + (step - size) * (count - 1)) / 2
            p.setBrush(QColor(255, 255, 255, 235))
            for k, lift in zip(scales, lifts):
                p.drawRoundedRect(QRectF(x, y - size * k - lift, size * k, size * k), size * k * .28, size * k * .28)
                x += size * k + step - size
        p.setPen(Qt.NoPen)
        if self.kind == "pos":
            p.setBrush(QColor(12, 11, 14, 190))
            bar = {"l": QRectF(pane.left() + 6, c.y() - 21, 11, 42), "r": QRectF(pane.right() - 17, c.y() - 21, 11, 42), "b": QRectF(c.x() - 27, pane.bottom() - 16, 54, 11), "t": QRectF(c.x() - 27, pane.top() + 6, 54, 11)}[key]
            p.drawRoundedRect(bar, 5.5, 5.5)
            p.setBrush(QColor("#FFFFFF"))
            for n in range(4):
                q = QRectF(bar.left() + 3, bar.top() + 4 + n * 9.2, 5, 5) if key in ("l", "r") else QRectF(bar.left() + 5 + n * 12.4, bar.top() + 3, 5, 5)
                p.drawRoundedRect(q, 1.5, 1.5)
            return
        if self.kind == "show":                               # окно то обычное, то на весь экран, то свёрнуто: видно, что делает док
            turn = 0.0 if reduced_motion() else t / 2.1 % 3
            step = lambda x: (x := max(0.0, min(1.0, x))) * x * (3 - 2 * x)
            n, go = int(turn), step((turn % 1) / .3)
            force = {0: go, 1: 1.0, 2: 1 - go}[n]             # насколько окно есть
            grow = {0: 0.0, 1: go, 2: 1.0}[n]                 # насколько развёрнуто
            small = QRectF(c.x() - 36, pane.top() + 9, 72, 30)
            box = QRectF(*(a + (b - a) * grow for a, b in zip((small.x(), small.y(), small.width(), small.height()), (pane.x(), pane.y(), pane.width(), pane.height()))))
            away = {"always": 0.0, "big": grow * force, "desk": force}[key]
            p.setOpacity(force)
            p.setBrush(QColor("#F6F2EC"))
            p.drawRoundedRect(box, 6, 6)
            p.setBrush(QColor(0, 0, 0, 40))
            for i in range(3):
                p.drawEllipse(QRectF(box.left() + 6 + i * 6, box.top() + 5, 3.6, 3.6))
            for i, part in enumerate((.6, .8, .5)):
                p.drawRoundedRect(QRectF(box.left() + 8, box.top() + 14 + i * 6, (box.width() - 16) * part, 2.6), 1.3, 1.3)
            p.setOpacity(1)
            p.translate(0, away * 24)
            p.setBrush(QColor(12, 11, 14, 215))
            p.drawRoundedRect(QRectF(c.x() - 30, pane.bottom() - 18, 60, 14), 5, 5)
            return dots(pane.bottom() - 7.5, 7, 10.5)
        if self.kind == "sign":
            p.fillRect(pane, QColor(18, 16, 24, 120))
            size = min(26.0, (pane.width() - 16) / 3.5)
            for n, (name, own) in enumerate((("t:folder", .11), ("t:music", .93), ("t:brand-chrome", .37))):
                box = QRectF(c.x() + (n - 1) * size * 1.22 - size / 2, c.y() - size / 2, size, size)
                if key:
                    signs.paint(p, box, name, key, own, "#FFFFFF")
                else:
                    p.setPen(Qt.NoPen)
                    faces.tile(p, box.adjusted(1.5, 1.5, -1.5, -1.5), signs.tone(own, .55).name())
                    q = size * .24
                    art.sign(p, ("dir", "music", "globe")[n], box.adjusted(q, q, -q, -q), "#FFFFFF", 2.2)
            return
        if self.kind == "theme":
            half = {"dark": (1, 1), "light": (0, 0), "auto": (0, 1)}[key]
            bar = QRectF(c.x() - 48, c.y() - 13, 96, 26)
            for n, dark in enumerate(half):
                p.save()
                p.setClipRect(QRectF(bar.left() + n * 48, bar.top(), 48, 26), Qt.IntersectClip)
                p.setBrush(QColor(22, 21, 26, 225) if dark else QColor(250, 247, 242, 238))
                p.drawRoundedRect(bar, 9, 9)
                p.setBrush(QColor("#FFFFFF") if dark else QColor("#3A342E"))
                for i in range(6):
                    p.drawRoundedRect(QRectF(bar.left() + 5 + i * 14.8, bar.top() + 7, 12, 12), 3.6, 3.6)
                p.restore()
            return
        ground = QRectF(c.x() - 46, pane.bottom() - 30, 92, 24)
        low = ground.bottom() - 5
        if self.kind == "style":
            if key == "isles":
                for x, w in ((-48, 40), (-4, 28), (28, 20)):
                    p.setBrush(QColor(255, 255, 255, 70))
                    p.drawRoundedRect(QRectF(c.x() + x, ground.top(), w, 24), 8, 8)
                for x in (-43, -26, 1, 14 - 1, 31):
                    p.setBrush(QColor(255, 255, 255, 240))
                    p.drawRoundedRect(QRectF(c.x() + x, ground.top() + 6, 11 if x != 1 and x != 13 else 9, 12), 3.4, 3.4)
                return
            if key == "line":
                fill = QLinearGradient(ground.left(), 0, ground.right(), 0)
                for at, a in ((0, 0), (.5, 255), (1, 0)):
                    fill.setColorAt(at, QColor(255, 255, 255, a))
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(ground.left(), ground.bottom() + 1, 92, 2.4), 1.2, 1.2)
            else:
                p.setBrush(QColor("#0B0B0C") if key == "black" else QColor(255, 255, 255, 78))
                p.drawRoundedRect(ground, 8, 8)
                if key == "glass":
                    p.setPen(QPen(QColor(255, 255, 255, 150), 1))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(ground.adjusted(.5, .5, -.5, -.5), 8, 8)
                    p.setPen(Qt.NoPen)
            return dots(low, 13, 17)
        p.setBrush(QColor(12, 11, 14, 150))
        p.drawRoundedRect(ground, 8, 8)
        if self.kind == "hover":
            at = math.sin(t * 1.7) * 2.2
            near = [max(0.0, math.cos(min(1.0, abs(n - 2 - at) / 2.2) * math.pi / 2)) for n in range(5)]
            if key == "glow":
                for n in range(5):
                    for grow in (7, 4):
                        p.setBrush(QColor(255, 255, 255, round(60 * near[n])))
                        q = QRectF(c.x() + (n - 2) * 17 - 6.5, low - 13, 13, 13).adjusted(-grow, -grow, grow, grow)
                        p.drawRoundedRect(q, 7, 7)
            dots(low, 13, 17, [1 + .6 * q if key == "zoom" else 1 for q in near], [9 * q if key == "lift" else 0 for q in near])
            if key != "calm":
                x = c.x() + at * 17
                self.arrow(p, x, pane.top() + 5)
        elif self.kind == "launch":
            v = (t % 1.7) / .95
            up, flat = (hop(v) if key == "hop" else drop(v) if key == "drop" else (0, 0)) if v < 1 else (0, 0)
            size = 17
            p.setBrush(QColor("#FFFFFF"))
            p.save()
            p.translate(c.x(), low + 1 - up * size)
            p.scale(1 + flat, 1 - flat)
            p.drawRoundedRect(QRectF(-size / 2, -size, size, size), 5, 5)
            p.restore()
            if key == "echo" and v < 1:
                echoes(p, QRectF(c.x() - size / 2, low + 1 - size, size, size), v, "#FFFFFF")
            if key == "ring":
                box = QRectF(c.x() - 13, low - size / 2 - 12, 26, 26)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(box, 90 * 16, -round(min(1.0, v) * 360 * 16))
        else:
            dots(low - 4, 12, 17, count=3)
            y = ground.bottom() - 5
            if key == "glow":
                p.setBrush(QColor(255, 255, 255, 70))
                p.drawRoundedRect(QRectF(c.x() - 9, y - 2, 18, 6), 3, 3)
            p.setBrush(QColor("#FFFFFF"))
            if key == "frame":
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("#FFFFFF"), 1.6))
                p.drawRoundedRect(QRectF(c.x() - 8.5, low - 18.5, 17, 17), 5, 5)
                return
            wide = {"dot": 4, "bar": 11, "glow": 13}[key]
            p.drawRoundedRect(QRectF(c.x() - wide / 2, y, wide, 4 if key == "dot" else 2.6), 2, 2)


class Strip(Fader):
    """Ползунок Dock: строка того же роста, что и строки с тумблерами. Значок, название со значением под ним и дорожка на всё остальное."""
    WORDS = 196

    def __init__(self, *args):
        super().__init__(*args)
        self.setFixedHeight(58)

    def groove(self):
        left = min(self.WORDS, self.width() * .45)
        return QRectF(left, 16, self.width() - left, 26)

    def paintEvent(self, _):
        p, lane = painter(self), self.groove()
        plate = QRectF(0, 12, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["ac"], .18 if self.held or self.underMouse() else 0))
        p.drawRoundedRect(plate, 11, 11)
        art.sign(p, self.mark, QRectF(8.5, 20.5, 17, 17), T["ac" if self.held or self.underMouse() else "mu"], 2)
        room = lane.left() - 46 - 10
        text(p, QRectF(46, 9, room, 21), self.title, 14, T["fg"], 600, align=LEFT, elide=True)
        text(p, QRectF(46, 30, room, 18), self.show_(self.now), 12, T["ac"], 700, align=LEFT, elide=True)
        x = lane.left() + 22 + (lane.width() - 44) * (self.now - self.low) / max(1, self.high - self.low)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(lane, 13, 13)
        p.setBrush(QColor(T["ac"]))
        if self.now > self.low:
            p.drawRoundedRect(QRectF(lane.left() + 13, lane.top() + 11, x - lane.left() - 13, 4), 2, 2)
        glass_lens(p, QRectF(x - 19, lane.top() + 3, 38, 20), 10)

    def mouseReleaseEvent(self, _):
        self.held = False
        self.update()


class Line(clip.Toggle):
    """Строка с тумблером. Значок отзывается на переключение: подпрыгивает и загорается."""

    def __init__(self, icon, name, under, on, slot):
        super().__init__(name, under, on, 100)
        self.icon, self.pulse, self.beat = icon, 0.0, None
        self.setMinimumSize(200, 58)
        self.setMaximumSize(16777215, 58)
        self.toggled.connect(slot)
        self.toggled.connect(self.knock)

    def knock(self, _):
        halt(self.beat)
        self.beat = animate(self, 1.0, 0.0, 420, self.shake, QEasingCurve.OutCubic)

    def shake(self, value):
        self.pulse = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        plate = QRectF(0, 12, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["ac"], .18 * self.t))
        p.drawRoundedRect(plate, 11, 11)
        p.save()
        p.translate(plate.center())
        p.rotate(math.sin(self.pulse * 9) * 16 * self.pulse)
        k = 1 + .22 * math.sin(self.pulse * math.pi)
        p.scale(k, k)
        art.sign(p, (self.icon if isinstance(self.icon, str) else self.icon[self.t > .5]), QRectF(-8.5, -8.5, 17, 17), blend(T["mu"], T["ac"], self.t), 2)
        p.restore()
        room = self.width() - 46 - 62
        if self.note:
            text(p, QRectF(46, 9, room, 21), self.text(), 14, T["fg"], 600, align=LEFT, elide=True)
            text(p, QRectF(46, 30, room, 18), self.note, 12, T["mu"], 500, align=LEFT, elide=True)
        else:
            text(p, QRectF(46, 0, room, self.height()), self.text(), 14, T["fg"], 600, align=LEFT, elide=True)
        glass_switch(p, QRectF(self.width() - 50, 15, 48, 28), self.t, self.isEnabled(), self.hasFocus())


class Card(QWidget):
    """Плашка с заголовком: внутри стопкой то, чем управляют."""

    def __init__(self, title, icon, *items):
        super().__init__()
        self.title, self.icon = title, icon
        self.rows = QVBoxLayout(self)
        self.rows.setContentsMargins(20, 48, 20, 14)
        self.rows.setSpacing(6)
        for item in items:
            self.rows.addWidget(item)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
        art.sign(p, self.icon, QRectF(20, 18, 18, 18), T["ac"], 2)
        text(p, QRectF(47, 14, self.width() - 67, 26), self.title, 15, T["fg"], 700, align=LEFT)


class Show(QWidget):
    """Маленький экран: док с нынешними настройками живёт сам, мышь гуляет по нему."""

    def __init__(self, page):
        super().__init__()
        self.page, self.row, self.clock, self.aside, self.beat, self.demo = page, Row(), 0.0, 0.0, 0.0, None
        self.setAccessibleName("Как выглядит док")
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def state(self):
        k = self.k()
        return {**self.page.dock.state, "size": self.page.dock.state["size"] * k, "gap": self.page.dock.state["gap"] * k}

    def k(self):
        return .52

    def upright(self):
        return self.page.dock.state["pos"] in ("l", "r")

    def live(self):
        now = time.monotonic()
        dt, self.beat = min(.05, now - self.beat), now
        if self.window().isMinimized() or getattr(self.page, "gliding", None) is not None:
            return                                      # раздел переезжает: весь кадр ему
        self.clock += 0 if reduced_motion() else dt
        name = self.page.dock.state["wild"]
        if name:
            if self.demo is None or self.demo.name != name:
                self.demo = looks.Demo(name)
            keys, look = self.page.sample(), self.state()
            size = min(look["size"] * 1.2, (self.width() - 60) / (len(keys) * 1.24))
            self.demo.step(dt, self.width(), size, min(look["gap"] * 1.2, size * .5), look["power"], keys)
            self.aside = (look["along"] - 50) / 100 * max(0.0, self.width() - (self.demo.row.end - self.demo.row.start) - 60)
            self.page.album.work()
            return self.update()
        items = [i for i in self.page.dock.state["items"] if i["k"] != "gap"][:7]
        keys = [i["id"] for i in items] or [f"demo{n}" for n in range(6)]
        self.row.put(keys)
        length = self.height() if self.upright() else self.width()
        wave = math.sin(self.clock * .9)
        inside = math.sin(self.clock * .33) > -.35
        self.row.step(dt, self.state(), length, length / 2 + wave * self.row.whole * .5 if inside else None, True)
        wide = self.row.end - self.row.start + 14
        self.aside = (self.page.dock.state["along"] - 50) / 100 * max(0.0, length - wide - 20)
        self.update()

    def spot(self, along, depth, size, other=None):
        w, h, tall, pos = self.width(), self.height(), size if other is None else other, self.page.dock.state["pos"]
        along += self.aside
        if pos == "t":
            return QRectF(along, depth, size, tall)
        return QRectF(along, h - depth - tall, size, tall) if pos == "b" else QRectF(depth if pos == "l" else w - depth - tall, along, tall, size)

    def paintEvent(self, _):
        p, state, row, page = painter(self), self.page.dock.state, self.row, self.page
        box = QRectF(self.rect())
        scene(p, box, page.clear_paper(), 22)
        path = QPainterPath()
        path.addRoundedRect(box, 22, 22)
        p.setClipPath(path)
        if not state["bar"]:
            p.fillRect(QRectF(0, box.height() - 13, box.width(), 13), QColor(20, 20, 24, 170))
        low = 3 + state["rise"] * self.k() + (13 if not state["bar"] and state["pos"] == "b" else 0)
        if state["wild"]:
            if self.demo is not None and self.demo.wide:
                self.demo.paint(p, box.height(), low, page.portrait, state["lava"], self.aside, state["pos"] == "t")
            return
        pad = state["pad"] * self.k()
        slab = self.spot(row.start - pad, low + 7 - pad, row.end - row.start + 2 * pad, row.size + 2 * pad)
        r = shelf.radius(state, slab.width(), slab.height())
        if state["style"] != "line":
            if state["shade"]:
                p.setPen(Qt.NoPen)
                for grow in range(2, 13, 2):
                    p.setBrush(QColor(0, 0, 0, round(12 * state["shade"] / 100)))
                    p.drawRoundedRect(slab.adjusted(-grow, -grow + 2, grow, grow + 2), r + grow, r + grow)
            fill, edge = shelf.slab(state), state["edge"] / 100
            if state["style"] != "black":
                fill.setAlphaF(max(.02, 1 - state["clear"] / 100))
            p.setPen(QPen(QColor(255, 255, 255, round(220 * edge)), 1) if state["style"] != "black" and edge else Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(slab, r, r)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 200))
            p.drawRoundedRect(self.spot(row.start - 7, low - 4, row.end - row.start + 14, 2), 1, 1)
        table = {i["id"]: i for i in state["items"]}
        for n, key in enumerate(row.keys):
            cell = row.cells[key]
            if cell.at is None:
                continue
            place = self.spot(cell.at, low + 7 + cell.lift * self.k(), cell.size)
            pix, turn = page.turner.look(page.album, table.get(key) or page.demo_item(key), page.kind())
            if turn is not None and pix is not None:
                redraw.paint(p, place, pix, turn, self.devicePixelRatioF())
            elif pix is not None:
                pix = wild.fit(pix, place.width() * self.devicePixelRatioF())
                p.drawPixmap(place, pix, QRectF(pix.rect()))
            else:
                faces.tile(p, place.adjusted(1, 1, -1, -1), "#8A8A90" if state["mono"] else TILES[n % len(TILES)])
        page.album.work()


class Shelf(QWidget):
    """Программы и инструменты: нажал — встало в док, ещё раз — убралось."""
    toggled = Signal(object)
    HIGH, MIN = 50, 190

    def __init__(self, page):
        super().__init__()
        self.page, self.rows, self.split, self.hot, self.drawn = page, [], 0, None, {}
        self.born, self.wait, self.t0 = {}, [], time.monotonic()   # когда пришёл значок; кто ещё ждёт
        self.later = QTimer(self)                             # пока значки едут из стороннего потока
        tune(self.later)
        self.later.timeout.connect(self.bring)
        self.setMouseTracking(True)
        self.setAccessibleName("Что поставить в док")

    def seen(self):
        """Кого видно сейчас."""
        port = QRectF(self.visibleRegion().boundingRect())
        if port.isEmpty() or not self.rows:
            return []
        return self.within(port)

    def within(self, port):
        """Плашки, которые задевает эта полоса."""
        return [n for n in range(len(self.rows)) if self.cell(n).top() < port.bottom() and self.cell(n).bottom() > port.top()]

    def bring(self):
        """Готовые значки на места: перерисовываем только их плашки."""
        album, seen = self.page.album, list(self.seen())
        if not seen:
            return self.later.stop()
        names = {self.rows[n]["id"]: n for n in seen}
        album.only(names)
        fresh, now = album.work(), time.monotonic()
        for name in fresh:
            if name in names:
                self.born[name] = now
                self.update(self.cell(names[name]).toAlignedRect())
        missing = [n for n in seen if (self.rows[n]["id"], False) not in album.kept]
        for n in reversed(missing):                           # верхние в списке — первыми
            album.get(self.rows[n])
        for n in missing:                                     # ждут: дышат только сами места под значки
            self.update(self.socket(n))
        grows = [name for name, since in self.born.items() if now - since < self.GROW]
        for name in grows:
            if name in names:
                self.update(self.socket(names[name]))
        if not missing and not grows:
            self.born.clear()
            self.later.stop()

    GROW = .26

    def socket(self, n):
        box = self.cell(n)
        return QRect(round(box.left()) + 6, round(box.top()) + 5, 42, 42)

    def waiting(self, p, n, box):
        """Место, куда едет значок: по списку наискосок проходит мягкий свет."""
        icon = QRectF(box.left() + 9, box.top() + 8, 34, 34)
        t = 0.0 if reduced_motion() else time.monotonic() - self.t0
        wave = (t * .62 - n // self.columns() * .055 - n % self.columns() * .09) % 1.0
        glow = max(0.0, math.cos((wave - .5) * math.pi * 1.6)) ** 2 if .19 < wave < .81 else 0.0
        size = 30 + 2.4 * glow
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["fg"], .055 + .085 * glow))
        p.drawRoundedRect(QRectF(icon.center().x() - size / 2, icon.center().y() - size / 2, size, size), 9.5, 9.5)

    def fill(self, rows):
        """Программы сверху, а всё от LOVI своей частью ниже, под заголовком."""
        self.rows = [r for r in rows if r["k"] != "tool"] + [r for r in rows if r["k"] == "tool"]
        self.split = sum(r["k"] != "tool" for r in rows)
        self.fit()

    def columns(self):
        return max(2, self.width() // self.MIN)

    def fit(self):
        self.setFixedHeight(max(60, round(self.cell(len(self.rows) - 1).bottom()) + 6 if self.rows else 0))
        self.update()

    def resizeEvent(self, _):
        self.fit()

    def cell(self, n):
        c = self.columns()
        w, top = (self.width() - (c - 1) * 6) / c, 0
        if n >= self.split:
            n, top = n - self.split, self.own_top() + self.HEAD
        return QRectF(n % c * (w + 6), top + n // c * (self.HIGH + 6), w, self.HIGH)

    AIR, HEAD = 30, 36                                    # воздух перед частью LOVI и её заголовок

    def own_top(self):
        rows = -(-self.split // self.columns())
        return rows * (self.HIGH + 6) + self.AIR if rows else 0

    def hit(self, at):
        return next((n for n in range(len(self.rows)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is not None:
            self.toggled.emit(self.rows[n])

    def icon(self, p, n, spot, pix):
        """Значок поверх плитки: пришёл — мягко проявился и чуть подрос."""
        if pix is None:
            return self.waiting(p, n, spot)
        since = time.monotonic() - self.born.get(self.rows[n]["id"], -9)
        v = 1.0 if since >= self.GROW or reduced_motion() else 1 - (1 - since / self.GROW) ** 3
        size = 34 * (.82 + .18 * v)
        box = QRectF(spot.left() + 26 - size / 2, spot.top() + 25 - size / 2, size, size)
        p.setOpacity(v)
        pix = wild.fit(pix, 34 * self.devicePixelRatioF())
        p.drawPixmap(box, pix, QRectF(pix.rect()))
        p.setOpacity(1)

    def paintEvent(self, event):
        p, seen = painter(self), QRectF(event.rect())
        if not self.rows:
            return text(p, QRectF(self.rect()), "Ничего не нашлось", 13, T["mu"], 500)
        drew = False
        if self.split < len(self.rows):
            top = self.own_top()
            if self.split:
                p.setPen(Qt.NoPen)
                p.setBrush(cool())
                p.drawRoundedRect(QRectF(0, top - self.AIR / 2 - 4, self.width(), 1.5), .75, .75)
            art.sign(p, "ai", QRectF(1, top + 5, 18, 18), T["ac"], 2)
            text(p, QRectF(27, top + 1, self.width() - 30, 26), "Инструменты LOVI", 14, T["fg"], 700, align=LEFT)
        for n in self.within(seen):
            item, spot = self.rows[n], self.cell(n)
            on, box = self.page.has(item), QRectF(0, 0, spot.width(), spot.height())
            pix, k = self.page.album.get(item), self.devicePixelRatioF()
            name = item["id"], on, self.hot == n, round(spot.width()), k, T["bg"], T["ac"]
            ready = self.drawn.get(name)
            drew |= pix is None
            if ready is not None:
                p.drawPixmap(spot.topLeft(), ready)
                self.icon(p, n, spot, pix)
                continue
            ready = QPixmap(math.ceil(spot.width() * k), math.ceil(spot.height() * k))
            ready.setDevicePixelRatio(k)
            ready.fill(Qt.transparent)
            screen, p = p, painter(ready)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["ac"], .16) if on else blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box, 16, 16)
            text(p, QRectF(box.left() + 53, box.top(), box.width() - 86, box.height()), item["name"], 13, T["fg"], 600, align=LEFT, elide=True)
            art.sign(p, "ok" if on else "plus", QRectF(box.right() - 28, box.center().y() - 7.5, 15, 15), T["ac"] if on else T["mu"], 2.2)
            p.end()
            p = screen
            if len(self.drawn) > 260:
                self.drawn.clear()
            self.drawn[name] = ready
            p.drawPixmap(spot.topLeft(), ready)
            self.icon(p, n, spot, pix)
        if drew and not self.later.isActive():
            self.later.start()


class DockPage(FullPage):
    key, title, empty = "dock", "Dock", ""
    want, least = (1180, 780), (960, 660)
    listed = Signal(list)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.dock = service.shared(box.host)
        self.alone = alone.Chip(self, "dock")
        self.album = self.dock.bar.album if self.dock.bar else faces.Album()
        self.turner = redraw.Turner()
        self.note, self.where, self.wall, self.looks_last = "", "look", None, "look"
        self.tabs = voiceparts.Marked(TABS, "look", 116)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.turn)
        self.looks = Subtabs(LOOKS, "look", self)
        self.looks.changed.connect(self.turn)
        self.looks.moved.connect(self.head_row)
        self.paired = 1.0                                  # 0 — вкладки стоят по центру одни, 1 — вместе с переключателем
        self.pairing = QVariantAnimation(self)
        self.pairing.setDuration(320)
        self.pairing.setEasingCurve(QEasingCurve.OutCubic)
        self.pairing.valueChanged.connect(self.paired_to)
        self.show_ = Show(self)
        self.show_.setParent(self)
        self.power = Line(("eye", "d:eye"), "Показывать Dock", "Встанет у края экрана", self.dock.state["on"], self.flip)
        self.power.setParent(self)
        self.place = Choice("pos", shelf.PLACES, self.dock.state["pos"])
        self.place.setParent(self)
        self.place.picked.connect(self.move_to)
        self.body_, self.area, self.library, self.find, self.kept, self.apps = None, None, None, None, {}, None
        self.lava_card = self.lava_anim = None
        self.listed.connect(self.arrived)
        self.dock.changed.connect(self.sync)
        self.dock.said.connect(self.tell)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(350)
        self.settle.timeout.connect(self.dock.reserve)
        self.quiet = QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(lambda: self.tell(""))
        self.build()

    def clear_paper(self):
        if self.wall is None:
            from ..widget.desk import PAPER
            self.wall = PAPER                               # общие: их прочитали ещё при запуске
        return self.wall.clear(self.screen() or QGuiApplication.primaryScreen())

    # --- страницы ---
    def switch(self, key, icon, name, under=""):
        line = Line(icon, name, under, self.dock.state[key], lambda on, key=key: self.dock.set(**{key: on}))
        line.key = key
        return line

    def slider(self, key, name, unit=""):
        low, high, _ = shelf.RANGE[key]
        line = Strip(name, low, high, self.dock.state[key], lambda v: f"{v}{unit}", lambda v, key=key: self.slide(key, v))
        line.key, line.mark = key, {"size": "d:icon", "gap": "d:gap", "power": "d:force", "rise": {"b": "d:rise", "t": "d:drop"}.get(self.dock.state["pos"], "d:inset"), "round": "d:round", "clear": "d:clear", "edge": "d:edge", "shade": "d:shade", "pad": "d:pad"}[key]
        return line

    def slide(self, key, value):
        self.dock.state[key] = value
        if key in ("clear", "edge", "shade", "round", "pad") and self.dock.state["style"] == ("black" if key == "clear" else "line"):
            self.dock.state["style"] = "glass"                # у чёрного нет прозрачности, у линии нет подложки: ползунок не должен молчать
        if key in ("clear", "edge", "shade", "round", "pad", "gap"):
            self.dock.state["wild"] = "" if key != "gap" else self.dock.state["wild"]
        if self.dock.bar is not None and key in ("size", "rise", "along", "round", "clear", "edge", "shade", "pad"):
            self.dock.bar.restyle()
            self.settle.start()                              # место для окон меняем, когда ползунок остановился
        self.dock.keep()

    def along_words(self):
        return {"b": ("Высота над краем", "Левее или правее"), "t": ("Отступ от верха", "Левее или правее")}.get(self.dock.state["pos"], ("Отступ от края", "Выше или ниже"))

    def where_along(self):
        low, high, _ = shelf.RANGE["along"]
        line = Strip(self.along_words()[1], low, high, self.dock.state["along"], lambda v: "По центру" if v == 50 else f"{v}%", lambda v: self.slide("along", v))
        line.home, line.key, line.mark = 50, "along", "d:tall" if self.dock.state["pos"] in ("l", "r") else "d:side"
        return line

    def choice(self, key):
        item = Choice(key, shelf.CHOICE[key], self.dock.state[key])
        item.picked.connect(lambda value, key=key: self.dock.set(**{key: value}))
        return item

    def tones(self, key, tones, light=False):
        item = looks.Tones(key, self.dock.state[key], tones, light)
        item.picked.connect(lambda value, key=key: self.paint_in(key, value))
        return item

    def paint_in(self, key, value):
        self.dock.state[key] = value
        if key == "tint" and self.dock.state["style"] == "line":
            self.dock.state["style"] = "glass"
        self.dock.state["wild"] = "lava" if key == "lava" else ""
        if self.dock.bar is not None:
            self.dock.bar.restyle()
        self.dock.keep()

    def sample(self):
        """Что показать на образцах: свои программы, а пока их нет, цветные плитки."""
        items = [i["id"] for i in self.dock.state["items"] if i["k"] != "gap"][:6]
        return items + [f"demo{n}" for n in range(6 - len(items))]

    def portrait(self, key, kind):
        item = next((i for i in self.dock.state["items"] if i["id"] == key), None) or (self.demo_item(key) if key.startswith("demo") else None)
        if item is None or kind == "real":
            return self.album.get(item, False) if item else None
        if kind == "ink":
            return self.turner.flat(self.album, item, ("sign", "line", "#FFFFFF", False) if self.dock.state["sign"] else "ink", "ink")
        return self.turner.flat(self.album, item, self.kind(True), "bare")

    def kind(self, bare=False):
        state = self.dock.state
        if not state["sign"]:
            return state["mono"]
        return "sign", state["sign"], "#FFFFFF" if bare or state["style"] == "line" or not shelf.light(state) else "#2a2622", bare or state["style"] == "line"

    def demo_item(self, key):
        """Пример вместо программы, пока в доке пусто."""
        n = int(key[4:])
        sign, tone, name, kind = (("dir", "#4F8FF0", "Папка", "folder"), ("globe", "#22A884", "Сайт", "site"), ("music", "#E2457F", "Музыка", "app"), ("image", "#F08A24", "Фото", "app"), ("chat", "#2F96E8", "Почта", "app"), ("play", "#7650E8", "Плеер", "app"))[n]
        if (key, False) not in self.album.kept:
            self.album.kept[key, False] = QPixmap.fromImage(faces.signed(sign, tone))
        return {"id": key, "k": kind, "path": "", "name": name, "target": ""}

    def move_to(self, key):
        self.dock.set(pos=key)
        if self.where == "look":                             # слова у ползунков зависят от стороны
            for line in self.body_.findChildren(Fader):
                n = {"rise": 0, "along": 1}.get(line.key)
                if n is not None:
                    line.title, line.mark = self.along_words()[n], {"b": ("d:rise", "d:side"), "t": ("d:drop", "d:side")}.get(key, ("d:inset", "d:tall"))[n]
                    line.setAccessibleName(line.title)
                    line.update()

    def pages(self):
        s = self.switch
        if self.where == "look":
            return [Card("Стиль", "d:style", self.choice("style")), Card("Перерисовать значки", "edit", self.choice("sign"), redraw.Signs(self)), Card("Светлый или тёмный", "d:theme", self.choice("theme"), self.tones("tint", looks.TINTS)),
                    Card("Подложка", "d:edge", self.slider("round", "Скругление углов", "%"), self.slider("clear", "Прозрачность", "%"), self.slider("edge", "Кромка", "%"), self.slider("shade", "Тень", "%"), self.slider("pad", "Воздух внутри")),
                    Card("Размер", "d:size", self.slider("size", "Значки"), self.slider("gap", "Расстояние")),
                    Card("Положение", "d:place", self.slider("rise", *self.along_words()[:1]), self.where_along()),
                    Card("Цвет", "d:mono", s("mono", "d:mono", "Одноцветные значки", "Все в один тон: спокойнее на ярких обоях"))]
        if self.where == "wild":
            quiet = [k for k, _ in shelf.WILDS if k in wild.QUIET]
            cards = []
            for title, icon, names in (("Креативные", "bolt", [k for k, _ in shelf.WILDS if k and k not in quiet]), ("Минимализм", "d:edge", quiet)):
                item = looks.Wilds(self, names)
                item.picked.connect(lambda name: self.dock.set(wild=name))
                cards.append(Card(title, icon, item))
            back = Flat("Вернуть обычный док", "undo", slot=lambda: self.dock.set(wild=""), high=40)
            back.kind = "plain"
            back.setVisible(bool(self.dock.state["wild"]))
            cards[0].rows.insertWidget(0, back)
            self.lava_card = Card("Цвет лавы", "d:style", self.tones("lava", looks.LAVAS, True))      # цвет есть только у «Лавы»
            self.lava_card.wanted = self.dock.state["wild"] == "lava"
            self.lava_card.setVisible(self.lava_card.wanted)
            return [cards[0], self.lava_card, cards[1]]
        if self.where == "move":
            return [Card("Под мышью", "d:mouse", self.choice("hover"), self.slider("power", "Сила эффекта", "%")), Card("Запуск программы", "d:go", self.choice("launch")), Card("Что открыто", "d:open", self.choice("mark"))]
        if self.where == "act":
            screen = [s("hide", "d:hide", "Прятать, пока не нужен", "Подведи мышь к краю, и он выедет"), s("room", "d:room", "Не пускать окна под док", "Развёрнутые окна встают у его края. Нужно, чтобы док был виден всегда"),
                      s("bar", "d:b", "Убрать панель задач Windows", "Вернётся, как только выключишь это или закроешь LOVI")]
            names = [x.name() for x in QGuiApplication.screens()]
            if len(names) > 1:
                screen.append(Flat("Перенести на другой экран", "pc", slot=self.next_screen, high=40))
            return [Card("Когда показывать", "d:eye", self.choice("show"), s("anyway", "d:mouse", "Звать мышью всегда", "Даже когда по правилу выше док не показывается"),
                         s("top", "wins", "Поверх окон", "Выключи, и окна будут ложиться на док, а не под него")),
                    Card("Экран", "pc", *screen),
                    Card("Подсказки", "d:tips", s("prev", "d:win", "Окна при наведении", "Живые миниатюры: видно, что внутри, лишнее закрывается"), s("name", "d:text", "Названия"), s("badge", "bell", "Счётчики сообщений", "Берём число из заголовка окна, если программа его пишет")),
                    Card("Быстрее", "bolt", s("keys", "key", "Alt и цифра", "Alt+1 открывает первый значок, Alt+2 второй"), s("file", "wand", "Действия для файлов", "Потяни файл к доку: над ним появится кнопка «Действия»"))]
        self.find = SmoothLine(self)
        self.find.setPlaceholderText("Найти программу или инструмент")
        self.find.typed.connect(lambda *_: self.search())
        self.find.setFixedHeight(44)
        base = cool().name()
        self.find.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 22px; padding: 0; font-size: 13.5px; }} QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.library = Shelf(self)
        self.library.toggled.connect(self.toggle)
        self.search()
        return [Card("Живые блоки", "d:live", s("others", "d:win", "Открытые программы", "Те, что не закреплены, стоят рядом, пока работают"), s("media", "music", "Музыка", "Полоски прыгают под звук, щелчок ставит на паузу"),
                     s("down", "down", "Загрузки", "Последние файлы раскрываются веером"), s("clock", "clock", "Часы"), s("bin", "bin", "Корзина", "Видно, пустая ли она")),
                Card("Программы и инструменты", "grid", self.find, self.library, Flat("Файл или программа с диска", "dir", slot=self.browse_file, high=40))]

    def build(self):
        """Показать раздел. Собираем его один раз, потом он только прячется и возвращается с теми же местами."""
        if self.area is not None:
            self.area.hide()
        many = len(QGuiApplication.screens())
        if many != getattr(self, "many", many) and "act" in self.kept:      # подключили монитор: в «Поведении» появится кнопка переноса
            self.kept.pop("act")[0].deleteLater()
        self.many = many
        self.make(self.where)
        self.area, self.body_ = self.kept[self.where]
        self.arrange()
        self.fresh()
        self.area.show()
        self.looks.raise_()

    def make(self, where):
        if where in self.kept:
            return
        now, self.where = self.where, where
        body = QWidget()
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 14, 10)
        rows.setSpacing(GAP)
        for card in self.pages():
            rows.addWidget(card)
        rows.addStretch()
        area = scroller(body, self)
        area.hide()
        looks.Fade(area, 34)                            # размытие краёв переснимало бы раздел каждый кадр, а здесь всё живое
        self.kept[where] = area, body
        self.where = now

    def rebuild(self):
        """Сменилась тема или экраны: собрать разделы заново."""
        pageturn.stay(self)
        for area, _ in self.kept.values():
            area.hide()
            area.deleteLater()
        self.kept, self.area, self.library, self.find = {}, None, None, None
        self.lava_card = None
        self.build()

    def turn(self, where):
        order, move = ORDER, None
        if where == "look" and self.where != "wild" and self.looks_last == "wild":      # вернулись в «Вид»: тот же подраздел, где были
            where = "wild"
        if where in ("look", "wild"):
            self.looks_last = where
            self.looks.blockSignals(True)
            self.looks.select(where)
            self.looks.blockSignals(False)
        if where != self.where:
            area = self.area.geometry()
            area.setTop(TOP + 56 + 50)
            move = pageturn.Glide.catch(self, area, 1 if order.index(where) > order.index(self.where) else -1)
        self.where = where
        self.build()
        if move is not None:
            seen = self.area.geometry()
            cards = [QRect(card.mapTo(self, QPoint(0, 0)), card.size()) for card in self.body_.findChildren(Card)]
            move.go(sorted((c.intersected(seen) for c in cards if c.intersects(seen)), key=lambda c: c.y()))

    def showEvent(self, event):
        super().showEvent(event)
        if reduced_motion() or getattr(self.box, "curtain", None) is None:      # открылись без занавеса
            self.settled()

    def settled(self):
        """Инструмент открылся и встал: теперь можно читать «Пуск» и собирать остальные разделы."""
        if self.apps is None:                           # «Пуск» читаем в стороне: разбор сотни ярлыков держал бы окно
            self.apps = []

            def look():
                try:
                    found = [(name, path, win.resolve(path) if path.lower().endswith(".lnk") else path) for name, path in system.installed()]
                except OSError:
                    found = []
                try:
                    self.listed.emit(found)
                except RuntimeError:
                    pass
            threading.Thread(target=look, daemon=True).start()
        QTimer.singleShot(500, self, self.ahead)

    def ahead(self):
        """Остальные разделы собираются по одному, пока человек смотрит на первый."""
        left = [k for k in ORDER if k not in self.kept]
        if left and self.isVisible():
            if getattr(self, "gliding", None) is None:
                self.make(left[0])
            QTimer.singleShot(160, self, self.ahead)

    def arrived(self, found):
        self.apps = found
        if hasattr(self, "all_"):
            del self.all_
        if self.library is not None:
            self.search()

    def resizeEvent(self, event):
        pageturn.stay(self)
        super().resizeEvent(event)

    def fresh(self):
        """Настройку поменяли в другом месте: ползунки, тумблеры и карточки показывают то, что есть."""
        for area, body in self.kept.values():
            for item in body.findChildren(QWidget):
                if getattr(item, "kind", None) == "plain":
                    item.setVisible(bool(self.dock.state["wild"]))
                    continue
                if isinstance(item, redraw.Signs):
                    item.fit_()
                    item.update()
                    continue
                key = getattr(item, "key", None) or getattr(item, "kind", None)
                value = self.dock.state.get(key) if isinstance(key, str) else None
                if value is None:
                    continue
                if isinstance(item, Line) and item.isChecked() != value:
                    item.blockSignals(True)
                    item.setChecked(value)
                    item.blockSignals(False)
                    item.t = float(value)
                elif isinstance(item, Fader):
                    item.now = value
                elif isinstance(item, (Choice, looks.Wilds)):
                    item.value = value
                elif isinstance(item, looks.Tones):
                    if item.held is None and item.value != value:
                        item.value = value
                else:
                    continue
                item.update()

    # --- разметка ---
    def arrange(self):
        if getattr(self, "area", None) is None:
            return
        place_header(self, TOP, SIDE)
        alone.place(self)
        w, h, line = self.width(), self.height(), TOP + 56
        left = min(380, round((w - 2 * SIDE) * .36))
        top = line
        self.card_ = QRectF(SIDE, top, left, h - top - SIDE)
        inner = left - 40
        self.power.setGeometry(SIDE + 20, top + 12, inner, 58)
        low = h - SIDE - 18 - Choice.HIGH
        self.place.setGeometry(SIDE + 20, low, inner, Choice.HIGH)
        self.show_.setGeometry(SIDE + 14, top + 82, left - 28, max(80, low - 40 - top - 82))
        x = SIDE + left + GAP
        deep = self.where in ("look", "wild")               # подразделы есть только у «Вида»
        self.looks.setVisible(deep)
        self.looks.squeeze(w - SIDE - x < self.tabs.width() + 12 + self.looks.full())
        goal = float(deep)
        if goal != self.pairing.endValue():
            self.pairing.stop()
            self.pairing.setStartValue(self.paired)
            self.pairing.setEndValue(goal)
            if reduced_motion() or not self.isVisible():
                self.paired = goal
            else:
                self.pairing.start()
        self.head_row()
        self.area.setGeometry(x, line + 52, w - SIDE - x + 8, h - line - 52 - 14)

    def paired_to(self, value):
        self.paired = float(value)
        self.head_row()

    def head_row(self):
        """Вкладки и переключатель подразделов одной строкой, по центру правой части."""
        if not hasattr(self, "pairing"):
            return
        left = min(380, round((self.width() - 2 * SIDE) * .36))
        x = SIDE + left + GAP
        whole = self.tabs.width() + round((12 + self.looks.width()) * self.paired)
        at = x + max(0, (self.width() - SIDE - x - whole) // 2)
        self.tabs.move(at, TOP + 56)
        self.looks.move(at + self.tabs.width() + 12, TOP + 56)

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, alone.room(self, self.width() - 2 * SIDE - 70))
        if not hasattr(self, "card_"):
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.card_, 26, 26)
        art.sign(p, "d:place", QRectF(self.card_.left() + 20, self.place.y() - 27, 16, 16), T["mu"], 2)
        text(p, QRectF(self.card_.left() + 43, self.place.y() - 30, 200, 22), "Где стоит", 13, T["mu"], 600, align=LEFT)

    def status(self):
        if self.note:
            return self.note
        if not win.WINDOWS:
            return "У Mac есть свой Dock, этот работает в Windows" if win.system.MAC else "Работает только в Windows"
        n = sum(i["k"] != "gap" for i in self.dock.state["items"])
        return "Перетащи на док программу, ярлык или файл: он там и останется" if not n else f"Закреплено: {n}. Убрать: вытащи значок из дока"

    def tell(self, words):
        self.note = words
        if words:
            self.quiet.start(5000)
        self.update()

    def flip(self, on):
        self.dock.set(on=on)
        self.album = self.dock.bar.album if self.dock.bar else faces.Album()

    def show_lava(self):
        """Ползунки цвета лавы выезжают, когда выбрана «Лава», и так же плавно убираются."""
        card = self.lava_card
        on = self.dock.state["wild"] == "lava"
        if card is None or on == card.wanted:
            return
        card.wanted = on
        halt(self.lava_anim)
        start = card.height() if card.isVisible() else 0
        full = card.sizeHint().height()

        def done():
            card.setMaximumHeight(16777215)
            card.setVisible(card.wanted)
        if reduced_motion() or not card.parentWidget().isVisible():
            return done()
        card.setMaximumHeight(start)
        card.setVisible(True)
        self.lava_anim = animate(card, start, full if on else 0, 320, card.setMaximumHeight, QEasingCurve.InOutCubic, done)

    def sync(self):
        self.show_lava()
        if self.library is not None:
            self.library.update()
        self.fresh()
        self.place.value = self.dock.state["pos"]
        self.place.update()
        self.update()

    def next_screen(self):
        names = [s.name() for s in QGuiApplication.screens()]
        now = self.dock.state["screen"] if self.dock.state["screen"] in names else QGuiApplication.primaryScreen().name()
        self.dock.set(screen=names[(names.index(now) + 1) % len(names)])

    # --- состав ---
    def everything(self):
        """Инструменты LOVI и программы из «Пуска»."""
        if not hasattr(self, "all_"):
            from .. import toolbox
            hidden = (*toolbox.HIDDEN, *toolbox.INSIDE_PHOTO, *toolbox.SOON, "dock")
            tools = [{**shelf.one("tool", t[0], t[1]), "id": "t:" + t[0]} for t in toolbox.TOOLS if t[0] not in hidden]
            apps = [{**shelf.one("app", path, name, goal), "id": "m:" + hashlib.md5(path.lower().encode()).hexdigest()[:12]} for name, path, goal in self.apps or []]
            self.all_ = apps + tools
        return self.all_

    def search(self):
        words = self.find.text().strip().lower() if self.find else ""
        rows = [i for i in self.everything() if words in i["name"].lower()]
        rows.sort(key=lambda i: not self.has(i))
        if self.library is not None:
            self.library.fill(rows)

    def twin(self, item):
        return next((i for i in self.dock.state["items"] if shelf.same(i, item)), None)

    def has(self, item):
        return self.twin(item) is not None

    def toggle(self, item):
        old = self.twin(item)
        if old:
            return self.dock.unpin(old["id"])
        if item["k"] == "tool":
            return self.dock.pin(shelf.one("tool", item["path"], item["name"]))
        self.dock.pin_paths([item["path"]])

    def browse_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Что закрепить", os.path.expanduser("~"))
        if path:
            self.dock.pin_paths([path])

    # --- общее ---
    def refresh(self):
        super().refresh()
        self.power.blockSignals(True)
        self.power.setChecked(self.dock.state["on"])
        self.power.t = float(self.dock.state["on"])
        self.power.blockSignals(False)
        self.sync()

    def retheme(self):
        super().retheme()
        self.rebuild()

    def add(self, paths):
        self.dock.pin_paths(paths)

    def clear(self):
        pass

    def browse(self):
        self.browse_file()

    def loaded(self):
        return False

    def sizeHint(self):
        return QSize(*self.want)
