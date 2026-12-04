"""Нарисованные части окна: полоса общих данных, дорожки «Партитуры», экран загрузки."""
import math
import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..typeface import DISPLAY
from ..widgets import T
from ..parts import font
from . import dsp, model

LEFT, PAD = 96, 12
FUNCTIONS = {"T": ("#3E7CB1", "#6FAEE0"), "S": ("#8A63B8", "#B795E0"), "D": ("#E0662F", "#FF9460")}


def dark():
    return QColor(T["bg"]).lightness() < 128


def warn():
    return QColor("#F0B53A" if dark() else "#B87D06")


def tint(name, alpha):
    color = QColor(name)
    color.setAlpha(alpha)
    return color


def face(size, weight=600, display=False):
    item = font(size)
    item.setWeight(item.Weight(weight))
    if display:
        item.setFamilies([DISPLAY])
    return item


def text(p, box, value, size=11, color=None, weight=600, display=False, align=Qt.AlignCenter):
    p.setFont(face(size, weight, display))
    p.setPen(QColor(color or T["fg"]))
    p.drawText(box, align, value)


def painter(widget):
    p = QPainter(widget)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    return p


def card(p, box):
    p.setPen(QPen(QColor(T["line"]), 1))
    p.setBrush(QColor(T["card"]))
    p.drawRoundedRect(QRectF(box).adjusted(.5, .5, -.5, -.5), 18, 18)


class Stats(QWidget):
    """Общие данные и живые спектр со стерео."""
    tempo = Signal()
    clip = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(78)
        self.result, self.bins, self.cloud = None, [], []
        self.hot = []

    def listen(self, audio, at):
        """Кусочек звука под бегунком → спектр и стереокартина; None — средние по треку."""
        if audio is None:
            self.bins, self.cloud = self.result["spectrum"] if self.result else [], []
        else:
            start = max(0, min(audio.shape[1] - 4096, int(at * dsp.RATE)))
            piece = audio[:, start:start + 4096]
            if piece.shape[1] == 4096:
                mag = abs(np.fft.rfft(piece.mean(axis=0) * np.hanning(4096)))
                self.bins = dsp.band_levels(mag, dsp.RATE, 4096)
                self.cloud = list(zip(piece[0, :1024:3].tolist(), piece[1, :1024:3].tolist()))
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        card(p, self.rect())
        r = self.result
        if not r:
            return
        bpm, a4 = r["bpm"], r["a4"]
        keys = [x["val"] for x in r["parts"] if x["val"] != "?"]
        changes = len(model.modulations(r))
        cents = 1200 * math.log2(float(a4["val"]) / 440)
        alt = next((v for v in bpm["alt"] if v != bpm["val"]), "")
        tiles = [("ТЕМП", f"{bpm['val']} BPM",
                  f"или {alt}?" if bpm["st"] == "doubt" else model.STATES[bpm["st"]],
                  bpm["st"] == "doubt"),
                 ("ТОНАЛЬНОСТЬ", (keys[0] if keys[0] == keys[-1] else f"{keys[0]} → {keys[-1]}") if keys else "?",
                  f"смен по ходу: {changes}", False),
                 ("СТРОЙ A4", f"{a4['val']} Гц", f"{cents:+.0f} центов" if a4["st"] == "sure"
                  else model.STATES[a4["st"]], a4["st"] != "sure"),
                 ("ГРОМКОСТЬ", "—" if r["lufs"] is None else f"{r['lufs']}", "LUFS integrated", False),
                 ("ПИК", f"{r['peak']:+.1f} dB", "true peak", r["peak"] > -1),
                 ("КЛИППИНГ", f"{len(r['clips'])}", "клик: слушать" if r["clips"] else "чисто",
                  bool(r["clips"]))]
        x, step = 18, max(96, (self.width() - 300) / len(tiles))
        self.hot = []
        for i, (title, value, note, bad) in enumerate(tiles):
            box = QRectF(x, 0, step, self.height())
            if i in (0, 5):
                self.hot.append((box, self.tempo if i == 0 else self.clip))
            align = Qt.AlignLeft | Qt.AlignVCenter
            text(p, QRectF(x, 10, step, 16), title, 10, T["mu"], 700, align=align)
            text(p, QRectF(x, 28, step, 22), value, 15, warn() if bad else None, 800, True, align)
            text(p, QRectF(x, 52, step, 16), note, 10, T["mu"], 500, align=align)
            x += step
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        left, wide = self.width() - 268, 180
        for i, level in enumerate(self.bins):
            high = 3 + level * 44
            p.drawRoundedRect(QRectF(left + i * wide / 32, 56 - high, wide / 32 - 2, high), 1.5, 1.5)
        text(p, QRectF(left, 60, wide, 12), "СПЕКТР · 40 Гц – 11 кГц", 8, T["mu"])
        centre = QPointF(self.width() - 44, 34)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(centre, 28, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        for a, b in self.cloud:
            dx, dy = (b - a) * 40, (a + b) * 28
            if dx * dx + dy * dy < 27 * 27:
                p.drawEllipse(centre + QPointF(dx, -dy), .9, .9)
        if not self.cloud:
            text(p, QRectF(centre.x() - 28, centre.y() - 12, 56, 24), f"{r['corr']:+.2f}", 11, None, 800)
        text(p, QRectF(centre.x() - 34, 63, 68, 12), "СТЕРЕО", 8, T["mu"])

    def mousePressEvent(self, event):
        for box, signal in self.hot:
            if box.contains(event.position()):
                signal.emit()


class Lanes(QWidget):
    """Дорожки на одной шкале времени с обзорной волной сверху."""
    picked = Signal(object)   # маркер
    sought = Signal(float)
    edited = Signal()

    # верх и высота: обзор, волна, модуляции, тональность, аккорды, метроритм, темп
    ROWS = {"over": (10, 28), "wave": (46, 48), "flags": (100, 22), "parts": (126, 38),
            "chords": (168, 80), "meters": (254, 36), "tempo": (296, 52)}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.selected, self.position = None, None, 0.0
        self.start, self.span = 0.0, 60.0
        self.drag, self.reveal = None, 1.0
        self.setMouseTracking(True)
        self.setFixedHeight(356)

    def show_result(self, result):
        self.result, self.selected, self.position = result, None, 0.0
        self.start, self.span = 0.0, min(result["duration"], 60.0)
        self.update()

    # --- шкала -----------------------------------------------------------------------
    def track(self):
        return self.width() - LEFT - PAD

    def x(self, t):
        return LEFT + (t - self.start) / self.span * self.track()

    def t(self, x):
        return self.start + (x - LEFT) / self.track() * self.span

    def clamp(self):
        total = self.result["duration"]
        self.span = max(min(8.0, total), min(total, self.span))
        self.start = max(0.0, min(total - self.span, self.start))
        self.update()

    def zoom(self, factor, around=None):
        if not self.result:
            return
        around = self.position if around is None else around
        if not self.start <= around <= self.start + self.span:
            around = self.start + self.span / 2
        share = (around - self.start) / self.span
        self.span = max(8.0, min(self.result["duration"], self.span * factor))
        self.start = around - share * self.span
        self.clamp()

    def fit(self):
        self.start, self.span = 0.0, self.result["duration"]
        self.update()

    def reveal_marker(self, item):
        if not self.start <= item["start"] < self.start + self.span * .9:
            self.start = item["start"] - self.span * .3
            self.clamp()

    def follow(self, t):
        self.position = t
        if self.result and not self.drag and (t > self.start + self.span * .96 or t < self.start):
            self.start = t - self.span * .06
            self.clamp()
        self.update()

    def wheelEvent(self, event):
        if not self.result:
            return
        steps = (event.angleDelta().y() or event.angleDelta().x()) / 120
        if event.modifiers() & Qt.ControlModifier:
            self.zoom(.8 ** steps, self.t(event.position().x()))
        else:
            self.start -= steps * self.span * .12
            self.clamp()

    # --- мышь ------------------------------------------------------------------------
    def row(self, y):
        return next((n for n, (top, high) in self.ROWS.items() if top <= y < top + high), None)

    def hit(self, point):
        """(маркер, у левого ли края)."""
        name = self.row(point.y())
        t = self.t(point.x())
        if name == "flags":
            for item, _ in model.modulations(self.result):
                if -4 <= point.x() - self.x(item["start"]) <= 78:
                    return item, False
        if name not in model.LISTS or point.x() < LEFT:
            return None, False
        for item in self.result[name]:
            if abs(point.x() - self.x(item["start"])) <= 4 and item is not self.result[name][0]:
                return item, True
        return next((m for m in self.result[name] if m["start"] <= t < m["end"]), None), False

    def mousePressEvent(self, event):
        if not self.result or event.button() != Qt.LeftButton:
            return
        point = event.position()
        name = self.row(point.y())
        if name == "over":
            self.drag = ("over", None)
            self.mouseMoveEvent(event)
        elif name in ("wave", "tempo") and point.x() >= LEFT:
            self.sought.emit(max(0.0, min(self.result["duration"] - .05, self.t(point.x()))))
        else:
            item, edge = self.hit(point)
            if item and edge:
                self.drag = ("edge", item)
            elif item:
                self.picked.emit(item)

    def mouseMoveEvent(self, event):
        if not self.result:
            return
        point = event.position()
        if self.drag and self.drag[0] == "over":
            share = (point.x() - LEFT) / self.track()
            self.start = share * self.result["duration"] - self.span / 2
            self.clamp()
        elif self.drag:
            if model.move(self.result, self.drag[1], self.t(point.x())):
                self.drag[1]["st"] = "ok"
                self.update()
        else:
            self.setCursor(Qt.SizeHorCursor if self.hit(point)[1] else Qt.PointingHandCursor)

    def mouseReleaseEvent(self, _):
        if self.drag and self.drag[0] == "edge":
            self.edited.emit()
        self.drag = None

    # --- рисунок ---------------------------------------------------------------------
    def block(self, p, item, top, high):
        a, b = self.x(item["start"]), self.x(item["end"])
        box = QRectF(a + 1, top, max(1.5, b - a - 2), high)
        state = item["st"]
        playing = item["start"] <= self.position < item["end"] and item["kind"] == "chord"
        radius = min(8, box.width() / 2)
        p.setPen(Qt.NoPen)
        if state != "none":
            p.setBrush(tint(T["ac"], 70) if playing else QColor(T["soft"]))
            p.drawRoundedRect(box, radius, radius)
        if state == "doubt":  # штриховка
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(box, radius, radius)
            p.setClipPath(clip, Qt.IntersectClip)
            p.setPen(QPen(tint(warn(), 70), 3))
            x = box.left() - high
            while x < min(box.right(), self.width()):
                if x + high > 0:
                    p.drawLine(QPointF(x, box.bottom()), QPointF(x + high, box.top()))
                x += 10
            p.restore()
        edge = {"doubt": QPen(warn(), 1.5), "none": QPen(QColor(T["mu"]), 1.2, Qt.DotLine),
                "ok": QPen(QColor(T["ok"]), 1.5)}.get(state)
        p.setBrush(Qt.NoBrush)
        if edge:
            p.setPen(edge)
            p.drawRoundedRect(box, radius, radius)
        if item is self.selected:
            p.setPen(QPen(QColor(T["ac"]), 2.5))
            p.drawRoundedRect(box.adjusted(-1.5, -1.5, 1.5, 1.5), radius + 1, radius + 1)
        # подпись держится в видимой части длинного участка
        return QRectF(max(box.left(), LEFT), top, min(box.right(), self.width() - PAD) - max(box.left(), LEFT), high)

    def paintEvent(self, _):
        p = painter(self)
        card(p, self.rect())
        r = self.result
        if not r:
            return
        for name, label in (("over", "ВЕСЬ ТРЕК"), ("wave", "ВОЛНА"), ("flags", "МОДУЛЯЦИИ"),
                            ("parts", "ТОНАЛЬНОСТЬ"), ("chords", "АККОРДЫ\nСТУПЕНИ\nT · S · D"),
                            ("meters", "МЕТРОРИТМ"), ("tempo", "ТЕМП, BPM")):
            top, high = self.ROWS[name]
            text(p, QRectF(14, top, LEFT - 16, high), label, 10, T["mu"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        total, wave = r["duration"], r["wave"]

        def waves(top, high, a, span, shown):
            wide = self.track()
            p.setPen(Qt.NoPen)
            for i in range(int(wide // 3 * shown)):
                t = a + i * 3 / wide * span
                level = wave[min(len(wave) - 1, int(t / total * len(wave)))]
                size = max(2.0, level * high * .94)
                p.setBrush(QColor(T["ac"]) if t < self.position else tint(T["mu"], 120))
                p.drawRoundedRect(QRectF(LEFT + i * 3, top + (high - size) / 2, 2, size), 1, 1)
            p.setBrush(QColor(T["bad"]))
            for t in r["clips"]:
                if a <= t <= a + span * shown:
                    p.drawRect(QRectF(LEFT + (t - a) / span * wide, top, 2.5, 6))

        top, high = self.ROWS["over"]
        waves(top, high, 0, total, 1)
        p.setPen(QPen(QColor(T["fg"]), 1.4))
        p.setBrush(tint(T["fg"], 14))
        p.drawRoundedRect(QRectF(LEFT + self.start / total * self.track(), top - 2,
                                 self.span / total * self.track(), high + 4), 7, 7)

        # проявление после анализа: каждая дорожка чуть отстаёт от луча
        def shown(index):
            return max(0.0, min(1.0, self.reveal * 1.5 - index * .1))

        def clipped(name, index):
            top, high = self.ROWS[name]
            p.save()
            p.setClipRect(QRectF(LEFT - 3, top - 4, (self.track() + 6) * shown(index),
                                 self.height() if name == "flags" else high + 8))
            return top, high

        top, high = clipped("wave", 0)
        waves(top, high, self.start, self.span, 1)
        p.restore()

        visible = lambda m: m["end"] > self.start and m["start"] < self.start + self.span
        top, high = clipped("parts", 2)
        for i, item in enumerate(r["parts"]):
            if visible(item):
                box = self.block(p, item, top, high)
                if box.width() > 24:
                    title = model.key_title(item["val"]) if box.width() > 74 else item["val"]
                    if item["st"] == "doubt" and len(item["alt"]) > 1:
                        text(p, box.adjusted(0, 3, 0, -high / 2), title, 11, None, 800, True)
                        text(p, box.adjusted(0, high / 2, 0, -2), " или ".join(item["alt"]), 9, T["mu"])
                    else:
                        text(p, box, title, 11, None, 800, True)
        p.restore()
        top, high = clipped("chords", 3)
        for item in r["chords"]:
            if visible(item):
                box = self.block(p, item, top, high)
                roman, function = model.degree(r, item)
                wide = box.width()
                if wide >= 17:
                    text(p, QRectF(box.left(), top + 6, wide, 24), item["val"], 12 if wide > 34 else 9,
                         None, 800, True)
                if roman:
                    color = FUNCTIONS[function][dark()]
                    if wide >= 20:
                        text(p, QRectF(box.left(), top + 32, wide, 16), roman, 10, T["mu"])
                        text(p, QRectF(box.left(), top + 50, wide, 16), function, 11, color, 800)
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(color))
                    p.drawRoundedRect(QRectF(box.left() + 2, top + high - 6, max(1.0, wide - 4), 3), 1.5, 1.5)
        p.restore()
        top, high = clipped("meters", 4)
        for item in r["meters"]:
            if visible(item):
                box = self.block(p, item, top, high)
                if box.width() > 24:
                    value = "свободно" if item["val"] == "?" and box.width() > 70 else item["val"]
                    if item["st"] == "doubt" and len(item["alt"]) > 1:
                        text(p, box.adjusted(0, 3, 0, -high / 2), value, 11, None, 800, True)
                        text(p, box.adjusted(0, high / 2, 0, -2), "или " + item["alt"][1], 9, T["mu"])
                    else:
                        text(p, box, value, 11, None, 800, True)
        p.restore()

        top, high = clipped("tempo", 5)
        values = [v for _, v in r["tempo"] if v] or [100]
        low, peak = min(values) - 6, max(values) + 6
        y = lambda v: top + high - 14 - (v - low) / (peak - low) * (high - 20)
        p.setPen(QPen(QColor(T["ac"]), 2.5, Qt.SolidLine, Qt.RoundCap))
        previous = None
        ends = [t for t, _ in r["tempo"][1:]] + [total]
        for (t, v), end in zip(r["tempo"], ends):
            if v and end > self.start and t < self.start + self.span:
                a, b = QPointF(max(LEFT, self.x(t)), y(v)), QPointF(min(self.width() - PAD, self.x(end)), y(v))
                if previous:
                    p.drawLine(previous, a)
                p.drawLine(a, b)
                previous = b
            else:
                previous = None
        text(p, QRectF(LEFT, top + high - 13, 300, 13),
             f"от {min(values):.0f} до {max(values):.0f}", 9, T["mu"], align=Qt.AlignLeft)
        p.restore()

        top, high = clipped("flags", 1)
        flags = [item for item, _ in model.modulations(r)]
        for item, after in zip(flags, flags[1:] + [None]):
            x = self.x(item["start"])
            room = self.x(after["start"]) - x - 3 if after else 76
            if LEFT - 2 <= x <= self.width() - PAD:
                p.setPen(QPen(tint(T["fg"], 60), 1.5))
                p.drawLine(QPointF(x, top + 2), QPointF(x, sum(self.ROWS["meters"])))
                box = QRectF(x, top + 1, max(14.0, min(76, room, self.width() - PAD - x)), high - 3)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"] if item is self.selected else T["fg"]))
                p.drawRoundedRect(box, 6, 6)
                text(p, box, "⚑ " + (item["val"] if item["val"] != "?" else "…"), 10, T["bg"], 800)
        p.restore()

        x = self.x(self.position)
        if LEFT <= x <= self.width() - PAD:
            p.setPen(QPen(tint(T["ac"], 60), 7))
            p.drawLine(QPointF(x, 46), QPointF(x, self.height() - 10))
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawLine(QPointF(x, 46), QPointF(x, self.height() - 10))
        if self.reveal < 1:  # световой луч
            x = LEFT + self.track() * min(1.0, self.reveal * 1.5)
            for i in range(24):
                p.fillRect(QRectF(x - (i + 1) * 5, 46, 5, self.height() - 56),
                           tint(T["ac"], int(110 * (1 - i / 24) ** 2)))
            p.fillRect(QRectF(x, 46, 3, self.height() - 56), QColor(T["ac"]))


class Start(QWidget):
    """Приглашение принести файл и ход разбора."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.share, self.step, self.note, self.over = None, "", "", False
        self.since = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.setCursor(Qt.PointingHandCursor)

    def showEvent(self, _):
        self.timer.start(33)

    def hideEvent(self, _):
        self.timer.stop()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        w, h = self.width(), self.height()
        busy = self.share is not None
        text(p, QRectF(0, h / 2 - 250, w, 90), "Разберём трек\nпо косточкам", 27, None, 900, True)
        box = QRectF(w / 2 - 320, h / 2 - 130, 640, 290)
        p.setPen(QPen(QColor(T["ac"] if self.over or busy else T["line"]), 2, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, 30, 30)
        now = time.monotonic() - self.since
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        for i in range(21):
            wave = (math.sin(now * (5.2 if busy else 2.4) - abs(10 - i) * .55) + 1) / 2
            high = 8 + wave * (62 if busy else 46)
            p.drawRoundedRect(QRectF(w / 2 - 114 + i * 11, h / 2 - 45 - high / 2, 6, high), 3, 3)
        if busy:
            text(p, QRectF(0, h / 2 + 30, w, 24), f"{self.step} · {self.share * 100:.0f}%", 15, None, 800)
            bar = QRectF(w / 2 - 180, h / 2 + 70, 360, 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 3, 3)
            p.setBrush(QColor(T["ac"]))
            bar.setWidth(max(6.0, 360 * self.share))
            p.drawRoundedRect(bar, 3, 3)
        else:
            text(p, QRectF(0, h / 2 + 28, w, 22), "Перетащи сюда аудио или видео", 15, None, 800)
            text(p, QRectF(0, h / 2 + 56, w, 18), "или щёлкни, чтобы выбрать файл · до 15 минут", 12, T["mu"])
        text(p, QRectF(0, h / 2 + 180, w, 20), self.note, 12, warn())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.share is None and event.position().y() > 60:
            self.clicked.emit()
