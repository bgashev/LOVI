"""«Обрезать звук»: пульт с большой волной, плавными краями и простой обработкой."""
import os
import subprocess
import tempfile
import threading

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QLineEdit, QWidget

from . import convert, depth, toolwork
from .analysis.icons import IconButton, draw
from .analysis.scoreview import split_name
from .analysis.stems import RATE, StemPlayer
from .glide import Glide, plain
from .parts import ActButton, font
from .showcase import glass_lens
from .toolbox import TOP, Page
from .toolparts import field_rect, heading, painter, read_stamp, stamp
from .voiceparts import Empty, Icons, Segments, capsule, flat, fill
from .widgets import T

TOO_LOUD = "#C93A1B"
SIDE, PAD = 22, 18
RULER = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800)


def icon_of(kind, color="fg"):
    pix = QPixmap(36, 36)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    draw(p, kind, QRectF(0, 0, 18, 18), T[color])
    p.end()
    return QIcon(pix)


def iconize(segmented, kinds):
    for item, kind in zip(segmented.buttons, kinds):
        item.setIcon(icon_of(kind))
        item.setIconSize(QSize(16, 16))
        item.setText(" " + item.text().strip())


def number(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


class Chip(IconButton):
    """Значок в общей капсуле: включённый лежит на матовой линзе."""

    def __init__(self, icon, tip, slot, parent=None):
        super().__init__(icon, "", slot, "ghost", parent)
        self.setFixedSize(32, 32)
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.on:
            glass_lens(p, rect, rect.height() / 2)
        elif self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawEllipse(rect)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawEllipse(rect)
        ink = QColor(T["fg" if self.on or (self.underMouse() and self.isEnabled()) else "mu"])
        if not self.isEnabled():
            ink.setAlpha(110)
        draw(p, self.icon_name, QRectF(7, 7, 18, 18), ink.name(QColor.HexArgb))


class SaveButton(ActButton):
    """Главная кнопка: значок и подпись по центру."""
    kind = "export"

    def __init__(self):
        super().__init__()
        self.setFixedHeight(48)

    def paintEvent(self, event):
        if self.mode != "ready":
            return super().paintEvent(event)
        p = painter(self)
        on = self.isEnabled()
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac2" if on and self.underMouse() else "ac" if on else "soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 23, 23)
        p.setFont(heading(14))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = (self.width() - wide - 27) / 2
        ink = T["on" if on else "mu"]
        draw(p, self.kind, QRectF(x, 15, 18, 18), ink)
        p.setPen(QColor(ink))
        p.drawText(QRectF(x + 27, 0, wide + 4, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text())


class Line:
    """То, что сейчас играет: куски исходника подряд. Собирается на лету, поэтому часовая запись не копируется.

    spans — [(база, от, до, место в итоге или None)] в отсчётах; у кусков итога есть место, и на них ложатся
    плавные края, у «сырых» (слушаем то, что в итог не войдёт) его нет."""

    def __init__(self, spans, whole=0, soft_in=0, soft_out=0, mono=False):
        self.spans = [s for s in spans if s[2] > s[1]]
        self.whole, self.soft_in, self.soft_out, self.mono = whole, soft_in, soft_out, mono

    def __len__(self):
        return sum(b - a for _, a, b, _ in self.spans)

    def __getitem__(self, cut):
        start, stop = cut.start or 0, min(cut.stop, len(self))
        parts, at = [], 0
        for base, a, b, place in self.spans:
            low, high = max(start - at, 0), min(stop - at, b - a)
            if high > low:
                piece = np.zeros((high - low, 2), np.float32)
                got = np.asarray(base[a + low:a + high], np.float32)
                piece[:len(got)] = got
                if self.mono:
                    piece[:] = piece.mean(axis=1, keepdims=True)
                if place is not None and (self.soft_in or self.soft_out):
                    spot = place + low + np.arange(high - low, dtype=np.float32)
                    level = np.ones(high - low, np.float32)
                    if self.soft_in:
                        level *= np.clip(spot / self.soft_in, 0, 1)
                    if self.soft_out:
                        level *= np.clip((self.whole - spot) / self.soft_out, 0, 1)
                    piece *= level[:, None]
                parts.append(piece)
            at += b - a
        return np.concatenate(parts) if parts else np.zeros((0, 2), np.float32)


def measure(sound, cancelled=lambda: False, per=800):
    """(пики, средний уровень) по per значений на секунду: по ним рисуется волна на любом приближении."""
    step = RATE // per
    count = len(sound) // step
    peak, body = np.zeros(count, np.float32), np.zeros(count, np.float32)
    block = 4000
    for a in range(0, count, block):
        if cancelled():
            return None
        b = min(count, a + block)
        piece = np.abs(np.asarray(sound[a * step:b * step], np.float32)).max(axis=1).reshape(b - a, step) / 32768
        peak[a:b], body[a:b] = piece.max(axis=1), np.sqrt((piece ** 2).mean(axis=1))
    return peak, body


class Wave(QWidget):
    """Большая волна. Щелчок ставит полоску прослушивания где угодно; границы тянут за ручки, кусок — за
    язычок сверху, плавные края — за кружки в углах. Колесо приближает к мышке."""
    changed = Signal()
    settled = Signal()               # отпустили: можно запоминать для отмены
    seeked = Signal(float, bool)     # полоску поставили; отпустили ли мышь
    faded = Signal(str, float)       # плавный край кружком: "fi" или "fo", секунды итога
    viewed = Signal()                # приблизили или сдвинули
    FOOT, CLOSEST = 26, 1.0

    def __init__(self, parent):
        super().__init__(parent)
        self.length, self.a, self.b = 1.0, 0.0, 1.0
        self.peaks, self.fine, self.edit, self.head = [], None, dict(toolwork.EDIT, a=0.0, b=1.0), 0.0
        self.left, self.right = 0.0, 1.0           # что видно, секунды
        self.held, self.offset, self.locked, self.over, self.mouse = None, 0.0, False, "", None
        self.bars = (None, None)                   # (что нарисовано, столбики)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Волна: щелчок ставит полоску, стрелки двигают её, с Ctrl конец, с Shift начало")

    def load(self, length):
        self.length = length
        self.a, self.b, self.head = 0.0, length, 0.0
        self.left, self.right, self.peaks, self.fine = 0.0, length, [], None
        self.held, self.bars = None, (None, None)
        self.update()

    # --- время и место ---
    def track(self):
        return QRectF(8, 0, max(self.width() - 16, 1), max(self.height() - self.FOOT, 1))

    def x(self, value):
        area = self.track()
        return area.left() + area.width() * (value - self.left) / max(self.right - self.left, 1e-6)

    def value(self, x):
        area = self.track()
        return min(max(self.left + (x - area.left()) / area.width() * (self.right - self.left), 0.0), self.length)

    def zoomed(self):
        return self.right - self.left < self.length - .01

    def look(self, left, right):
        span = min(max(right - left, min(self.CLOSEST, self.length)), self.length)
        left = min(max(left, 0.0), self.length - span)
        if (left, left + span) != (self.left, self.right):
            self.left, self.right = left, left + span
            self.viewed.emit()
            self.update()

    def zoom(self, factor, x=None):
        """Приблизить в factor раз; точка под мышкой (или полоска) остаётся на месте."""
        at = self.value(x) if x is not None else self.head if self.left <= self.head <= self.right else (self.left + self.right) / 2
        span = min(max((self.right - self.left) / factor, min(self.CLOSEST, self.length)), self.length)
        share = (at - self.left) / max(self.right - self.left, 1e-6)
        self.look(at - share * span, at - share * span + span)

    def whole(self):
        self.look(0.0, self.length)

    def follow(self):
        """Приближено, а полоска ушла за край: перелистнуть, как страницу."""
        if self.zoomed() and not self.held and not self.left <= self.head <= self.right:
            span = self.right - self.left
            self.look(self.head - span * .06, self.head - span * .06 + span)

    # --- границы ---
    def set_end(self, end, value):
        least = min(.2, self.length)
        if end == "a":
            self.a = min(max(value, 0.0), self.b - least)
        else:
            self.b = max(min(value, self.length), self.a + least)
        self.changed.emit()
        self.update()

    def slide(self, start):
        span = self.b - self.a
        self.a = min(max(start, 0.0), self.length - span)
        self.b = self.a + span
        self.changed.emit()
        self.update()

    def set_head(self, value, done=True):
        self.head = min(max(value, 0.0), self.length)
        self.update()
        self.seeked.emit(self.head, done)

    # --- что под мышкой ---
    def lens(self):
        area = self.track()
        a, b = self.x(self.a), self.x(self.b)
        return QRectF(a, 1, max(b - a, 2), area.height() - 2)

    def knobs(self):
        """Кружки плавных краёв: {"fi": точка, "fo": точка}. При вырезании краёв у выделения нет."""
        if self.edit["cut"]:
            return {}
        spot, speed = self.lens(), self.edit["speed"]
        y = spot.top() + 13
        a = min(self.x(self.a + self.edit["fi"] * speed), spot.right())
        b = max(self.x(self.b - self.edit["fo"] * speed), spot.left())
        return {"fi": QPointF(max(a, spot.left() + 13), y), "fo": QPointF(min(b, spot.right() - 13), y)}

    def tongue(self):
        """Язычок, за который двигают весь кусок; у целого файла его нет."""
        spot = self.lens().intersected(self.track())
        if self.b - self.a > self.length - .05 or spot.width() < 110:
            return QRectF()
        return QRectF(spot.center().x() - 22, spot.top() + 5, 44, 16)

    def under(self, at):
        x, y = at.x(), at.y()
        area = self.track()
        if y > area.bottom():
            return "map" if self.zoomed() and y > self.height() - 9 else "head"
        for name, spot in self.knobs().items():
            if abs(x - spot.x()) < 10 and abs(y - spot.y()) < 11:
                return name
        near = min((("a", abs(x - self.x(self.a))), ("b", abs(x - self.x(self.b)))), key=lambda e: e[1])
        if near[1] <= 9:
            return near[0]
        if self.tongue().adjusted(-4, -5, 4, 6).contains(at):
            return "both"
        return "head"

    CURSORS = {"a": Qt.SizeHorCursor, "b": Qt.SizeHorCursor, "fi": Qt.SizeHorCursor, "fo": Qt.SizeHorCursor,
               "both": Qt.OpenHandCursor, "map": Qt.OpenHandCursor, "head": Qt.IBeamCursor}

    def mousePressEvent(self, event):
        if self.locked or event.button() != Qt.LeftButton:
            return
        self.setFocus()
        at = event.position()
        self.held = self.under(at)
        if self.held == "both":
            self.offset = self.value(at.x()) - self.a
        elif self.held in ("a", "b"):              # ручку берут за край, а не за точную середину: граница не прыгает
            self.offset = at.x() - self.x(getattr(self, self.held))
        self.drag(at)

    def mouseMoveEvent(self, event):
        at = event.position()
        self.mouse = at
        if self.held:
            return self.drag(at)
        over = self.under(at)
        if over != self.over:
            self.over = over
            self.setCursor(self.CURSORS[over])
        self.update()

    def drag(self, at):
        value = self.value(at.x())
        if self.held == "both":
            self.slide(value - self.offset)
        elif self.held in ("a", "b"):
            self.set_end(self.held, self.value(at.x() - self.offset))
        elif self.held == "head":
            self.set_head(value, False)
        elif self.held == "fi":
            self.faded.emit("fi", max(value - self.a, 0.0) / self.edit["speed"])
        elif self.held == "fo":
            self.faded.emit("fo", max(self.b - value, 0.0) / self.edit["speed"])
        elif self.held == "map":
            area, span = self.track(), self.right - self.left
            middle = (at.x() - area.left()) / area.width() * self.length
            self.look(middle - span / 2, middle + span / 2)

    def mouseReleaseEvent(self, event):
        held, self.held = self.held, None
        if held == "head":
            self.set_head(self.head, True)
        elif held and held != "map":
            self.settled.emit()
        self.over = ""
        self.update()

    def mouseDoubleClickEvent(self, event):
        """По кружку — убрать плавный край, по волне — вся запись целиком."""
        under = self.under(event.position())
        if under in ("fi", "fo"):
            self.faded.emit(under, 0.0)
            return self.settled.emit()
        if under == "head" and self.zoomed():
            self.whole()
        else:
            self.mousePressEvent(event)

    def wheelEvent(self, event):
        across, up = event.angleDelta().x(), event.angleDelta().y()
        span = self.right - self.left
        if event.modifiers() & Qt.ShiftModifier or abs(across) > abs(up):
            move = -(across or up) / 120 * span * .12
            self.look(self.left + move, self.right + move)
        elif up:
            self.zoom(1.25 ** (up / 120), event.position().x())
        event.accept()

    def leaveEvent(self, _):
        self.over, self.mouse = "", None
        self.update()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step or self.locked:
            return event.ignore()  # пробел и отмена — дело страницы
        mods = event.modifiers()
        if mods & (Qt.ShiftModifier | Qt.ControlModifier):
            end = "a" if mods & Qt.ShiftModifier else "b"
            self.set_end(end, getattr(self, end) + step * .1)
            return self.settled.emit()
        self.set_head(self.head + step * (.1 if self.zoomed() else 1.0))

    def place_in_result(self, second):
        """Где этот момент окажется в итоге, с; None — в итог не войдёт."""
        done = 0.0
        for p, q in toolwork.edit_pieces(self.length, self.edit):
            if p <= second <= q:
                return (done + second - p) / self.edit["speed"]
            done += q - p
        return None

    # --- рисунок ---
    def columns(self, count):
        """(пики, тело) столбиков видимого куска."""
        key = (count, self.left, self.right, id(self.fine), len(self.peaks))
        if self.bars[0] == key:
            return self.bars[1]
        peak = body = np.zeros(count, np.float32)
        source = self.fine if self.fine is not None else (np.asarray(self.peaks, np.float32),) * 2 if self.peaks else None
        if source is not None and len(source[0]):
            size = len(source[0])
            edges = np.linspace(self.left, self.right, count + 1) / self.length * size
            low = np.clip(edges[:-1].astype(int), 0, size - 1)
            high = np.maximum(np.minimum(np.ceil(edges[1:]).astype(int), size), low + 1)
            peak = np.array([source[0][a:b].max() for a, b in zip(low, high)], np.float32)
            body = np.array([np.sqrt(np.mean(source[1][a:b] ** 2)) for a, b in zip(low, high)], np.float32)
        self.bars = (key, (peak, body))
        return self.bars[1]

    def paintEvent(self, _):
        p = painter(self)
        area, edit = self.track(), self.edit
        length = toolwork.edit_length(self.length, edit)
        soft_in, soft_out = toolwork.edit_fades(length, edit)
        self.paint_lens(p, area)
        p.setPen(Qt.NoPen)
        middle, room = area.center().y() + 4, (area.height() - 58) / 2
        count = max(int(area.width() // 5), 1)
        peak, body = self.columns(count)
        top = max(self.peaks, default=0) or 1
        gain = edit["vol"] * (.89 / top if edit["norm"] else 1)
        quiet, own, bad = QColor(T["mu"]), QColor(T["ac"]), QColor(TOO_LOUD)
        for i in range(count):
            x = area.left() + (i + .5) * area.width() / count
            spot = self.place_in_result(self.left + (i + .5) * (self.right - self.left) / count)
            scale = 1.0
            if spot is not None:
                scale = gain
                if soft_in:
                    scale *= min(spot / soft_in, 1.0)
                if soft_out:
                    scale *= min(max(length - spot, 0) / soft_out, 1.0)
            tone = quiet if spot is None else bad if peak[i] * gain > 1.0 else own
            # пики бледные, тело плотное: и в громкой песне видно, где куплет, а где припев
            for level, alpha in ((float(peak[i]), .34), (float(body[i]) * 1.25, 1.0)):
                tall = max(min((min(level / top, 1.0) ** 1.25) * scale * room, room * 1.12), 1.5)
                ink = QColor(tone)
                ink.setAlphaF(alpha * (.42 if spot is None else 1.0))
                p.setBrush(ink)
                p.drawRoundedRect(QRectF(x - 1.5, middle - tall, 3, tall * 2), 1.5, 1.5)
        p.save()
        p.setClipRect(area.adjusted(-8, -1, 8, 1))
        self.paint_fades(p)
        for end in ("a", "b"):
            self.paint_handle(p, self.x(getattr(self, end)), area, end)
        self.paint_tongue(p)
        p.restore()
        self.paint_ruler(p, area)
        self.paint_heads(p, area)

    def paint_lens(self, p, area):
        """Выбранное: ровная подсветка цветом программы, без серой дымки."""
        spot = self.lens().intersected(area.adjusted(0, 1, 0, -1))
        if spot.width() <= 0:
            return
        tint, edge = QColor(T["ac"]), QColor(T["mu" if self.edit["cut"] else "ac"])
        dark = QColor(T["bg"]).lightness() < 128
        tint.setAlphaF((.10 if dark else .08) if not self.edit["cut"] else .03)
        edge.setAlphaF(.55)
        p.setPen(QPen(edge, 1.5))
        p.setBrush(tint)
        p.drawRoundedRect(spot, 16, 16)

    def paint_fades(self, p):
        """Линии плавных краёв от угла к верху и кружки, за которые их тянут."""
        spot = self.lens()
        ink = QColor(T["fg"])
        for name, knob in self.knobs().items():
            if self.edit[name] > .04:
                line = QColor(ink)
                line.setAlphaF(.5)
                p.setPen(QPen(line, 1.6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(spot.left() if name == "fi" else spot.right(), self.track().center().y() + 4), knob)
            hot = name in (self.over, self.held)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(QColor(T["ac"] if hot else T["card"]))
            p.drawEllipse(knob, 6 if hot else 5, 6 if hot else 5)

    def paint_handle(self, p, x, area, end):
        hot = end in (self.over, self.held)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        wide = 14 if hot else 12
        grip = QRectF(x - wide / 2, area.center().y() + 4 - 24, wide, 48)
        p.drawRoundedRect(grip, 6, 6)
        p.setBrush(QColor(T["on"]))
        p.drawRoundedRect(QRectF(grip.center().x() - 1, grip.center().y() - 10, 2, 20), 1, 1)

    def paint_tongue(self, p):
        box = self.tongue()
        if box.isEmpty():
            return
        hot = "both" in (self.over, self.held)
        ink = QColor(T["ac"])
        ink.setAlphaF(1.0 if hot else .45)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        for k in (-1, 0, 1):
            p.drawEllipse(QPointF(box.center().x() + k * 8, box.center().y()), 2.4, 2.4)

    def paint_ruler(self, p, area):
        seen = self.right - self.left
        room = max(area.width() / 78, 1)
        step = next((s for s in (.1, .2, .5, *RULER) if seen / s <= room), RULER[-1])
        p.setFont(font(10, False))
        at = np.ceil(self.left / step - 1e-6) * step
        while at <= self.right + 1e-6:
            x = self.x(at)
            p.setPen(QColor(T["mu"]))
            words = stamp(at) if step < 1 else stamp(at)[:-2]
            box = QRectF(x - 30, area.bottom() + 5, 60, 14)
            align = Qt.AlignCenter
            if box.left() < 0:
                box, align = QRectF(area.left(), box.y(), 60, 14), Qt.AlignLeft | Qt.AlignVCenter
            elif box.right() > self.width():
                box, align = QRectF(area.right() - 60, box.y(), 60, 14), Qt.AlignRight | Qt.AlignVCenter
            p.drawText(box, align, words)
            at += step
        if self.zoomed():                          # полоска внизу: какой кусок записи виден
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            y = self.height() - 5
            p.drawRoundedRect(QRectF(area.left(), y, area.width(), 4), 2, 2)
            ink = QColor(T["ac" if "map" in (self.over, self.held) else "mu"])
            p.setBrush(ink)
            a, b = (area.left() + v / self.length * area.width() for v in (self.left, self.right))
            p.drawRoundedRect(QRectF(a, y, max(b - a, 14), 4), 2, 2)

    def flag(self, p, x, area, words, back, ink):
        """Время на подложке у верха полоски."""
        p.setFont(font(10, True))
        wide = p.fontMetrics().horizontalAdvance(words) + 14
        box = QRectF(min(max(x - wide / 2, 0), self.width() - wide), area.bottom() - 21, wide, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(box, 9, 9)
        p.setPen(ink)
        p.drawText(box, Qt.AlignCenter, words)

    def paint_heads(self, p, area):
        if self.mouse is not None and self.held is None and self.over == "head" and not self.locked:
            x = min(max(self.mouse.x(), area.left()), area.right())
            ghost = QColor(T["fg"])
            ghost.setAlphaF(.28)
            p.setPen(Qt.NoPen)
            p.setBrush(ghost)
            p.drawRect(QRectF(x - .75, 2, 1.5, area.height() - 4))
            if abs(x - self.x(self.head)) > 56:
                self.flag(p, x, area, stamp(self.value(x)), QColor(T["soft"]), QColor(T["fg"]))
        if self.left - 1e-6 <= self.head <= self.right + 1e-6:
            x = self.x(self.head)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(QRectF(x - 1, 0, 2, area.height()), 1, 1)
            head = QPainterPath(QPointF(x - 6, 0))
            for point in ((x + 6, 0), (x + 6, 4), (x, 10), (x - 6, 4)):
                head.lineTo(*point)
            head.closeSubpath()
            p.drawPath(head)
            self.flag(p, x, area, stamp(self.head), QColor(T["fg"]), QColor(T["bg"]))


class AudioEdit(Page):
    key, title, empty = "audio", "Обрезать звук", "Брось сюда песню или запись"
    full = True
    want, least = (1100, 760), (900, 640)  # меньше пульт не помещается
    based = Signal(int, object, object, str)  # заход, ключ, звук, ошибка
    loaded_info = Signal(int, object, str)
    peaks_ready = Signal(int, object, object)
    on_air = False  # идёт прослушивание

    def __init__(self, box):
        super().__init__(box)
        self.path, self.info, self.visit = "", None, 0
        self.past, self.future, self.committed = [], [], None
        self.go_btn.hide()
        self.go_btn.deleteLater()
        self.go_btn = SaveButton()
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.zone.hide()
        self.zone = Empty(self.key, self.empty, self)
        self.zone.glyph = "scissors"
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.another.hide()
        add = depth.IconButton("plus", "Другой файл", 32)
        add.clicked.connect(lambda _=False: self.clear())
        self.another = capsule(self, add)
        self.undo = Chip("undo", "Отменить (Ctrl+Z)", self.step_back)
        self.redo = Chip("redo", "Вернуть (Ctrl+Y)", self.step_forward)
        self.past_cap = capsule(self, self.undo, self.redo)
        self.wave = Wave(self)
        self.wave.changed.connect(self.edges_moved)
        self.wave.settled.connect(self.commit)
        self.wave.seeked.connect(self.on_seek)
        self.wave.faded.connect(self.on_fade)
        self.settle = QTimer(self)  # частые щелчки «−/+» отменяются одним разом
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.commit)
        self.fields, self.steps, self.times = {}, {}, {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = QLineEdit()
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(70, 32)
            field.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0; font-size: 13px; }")
            field.setAccessibleName(hint)
            field.setToolTip(hint)
            field.editingFinished.connect(lambda end=end: self.typed(end))
            self.fields[end] = field
            pair = []
            for kind, step, word in (("out", -.1, "раньше"), ("in", .1, "позже")):
                item = Chip(kind, f"{hint} {word} на 0,1 с",
                            lambda end=end, step=step: self.nudge(end, step))
                item.setAutoRepeat(True)
                pair.append(item)
            self.steps[end] = pair
            self.times[end] = capsule(self, pair[0], field, pair[1])
        self.mode = Segments((("keep", "Оставить"), ("cut", "Вырезать")), "keep", 112, 40, True)
        self.mode.setParent(self)
        self.mode.setToolTip("Оставить выделенное или вырезать его")
        iconize(self.mode, ("keep", "cut"))
        self.mode.changed.connect(lambda key: self.set_value("cut", key == "cut"))
        self.silence = Chip("silence", "Убрать тишину по краям", self.trim_silence)
        self.norm = Chip("level", "Выровнять громкость: как для соцсетей и радио",
                         lambda: self.set_value("norm", not self.wave.edit["norm"]))
        self.mono = Chip("mono", "Моно: сохранить в один канал",
                         lambda: self.set_value("mono", not self.wave.edit["mono"]))
        self.toggles = capsule(self, self.silence, self.norm, self.mono)
        self.zoomer = capsule(self, Chip("zoomout", "Отдалить: колесо мыши", lambda: self.wave.zoom(1 / 1.6)),
                              Chip("zoomin", "Приблизить: колесо мыши", lambda: self.wave.zoom(1.6)),
                              Chip("fit", "Вся запись: двойной щелчок по волне", self.wave.whole))
        self.sliders = {
            "fi": Glide("fadein", "Плавный вход", 0, 10, 0, 0, lambda v: number(v) + " с"),
            "fo": Glide("fadeout", "Плавный выход", 0, 10, 0, 0, lambda v: number(v) + " с"),
            "vol": Glide("volume", "Громкость", 0, 200, 100, 100, lambda v: f"{v:.0f}%"),
            "speed": Glide("speed", "Скорость", 50, 150, 100, 100, lambda v: "×" + number(v / 100, 2))}
        for name, slider in self.sliders.items():
            slider.setParent(self)
            slider.setToolTip("Двойной щелчок — как было")
            slider.changed.connect(lambda v, name=name: self.slid(name, v))
            slider.released.connect(self.commit)
        self.sliders["speed"].setToolTip("Высота голоса не меняется. Двойной щелчок — как было")
        self.listen = IconButton("play", "", self.toggle_play, "go", self)
        self.listen.setFixedSize(42, 42)
        self.listen.setAccessibleName("Прослушать")
        self.listen.setToolTip("Слушать с полоски (пробел)")
        self.looped = Chip("loop", "Повторять выбранное по кругу", self.toggle_loop)
        self.rides = capsule(self, Chip("prev", "Полоску в начало выбранного (Home)", self.to_start), self.looped,
                             Chip("mark_a", "Начало здесь, где полоска (клавиша [ )", lambda: self.mark("a")),
                             Chip("mark_b", "Конец здесь, где полоска (клавиша ] )", lambda: self.mark("b")))
        self.format = Segments((("mp3", "MP3"), ("wav", "WAV"), ("m4a", "M4A")), "mp3",
                                     58, 40, True)
        self.format.setParent(self)
        self.format.changed.connect(lambda _: self.fresh())
        self.dest.hide()
        self.dest = Icons((("near", "beside", "Сохранить рядом с оригиналом"),
                           ("lovi", "inbox", "Сохранить в папку LOVI"),
                           ("pick", "folder", "Выбрать папку")),
                          box.host.settings.get("tool_dest", "near"))
        self.dest.setParent(self)
        self.dest_tip()
        self.dest.changed.connect(self.dest_changed)
        self.player = StemPlayer(self)
        self.player.mediaStatusChanged.connect(self.on_status)
        self.on_air, self.runs, self.from_ = False, [], None    # играет ли; что за чем; откуда начали
        self.bases, self.asked = {}, set()   # звук целиком по ключу: скорость или выровненный кусок
        self.temp = None
        self.ticker = QTimer(self)
        self.ticker.setInterval(16)
        self.ticker.timeout.connect(self.tick_play)
        self.again = QTimer(self)            # правка во время игры: подхватываем, когда рука чуть замерла
        self.again.setSingleShot(True)
        self.again.setInterval(70)
        self.again.timeout.connect(self.replay)
        self.based.connect(self.on_base)
        self.loaded_info.connect(self.on_info)
        self.peaks_ready.connect(self.on_peaks)
        self.cards = []
        self.refresh()

    # --- файл ---
    def loaded(self):
        return self.info is not None

    def parts(self):
        return [self.wave, *self.times.values(), self.mode, self.toggles, self.zoomer, self.rides,
                *self.sliders.values(), self.listen, self.format, self.past_cap]

    def add(self, paths):
        path = paths[0]
        self.forget()
        self.path, self.outputs, self.error = path, [], ""
        visit = self.visit

        def load():
            try:
                info = toolwork.media_info(path)
                if not info["audio"]:
                    raise toolwork.Failed("в файле нет звука")
            except Exception as problem:
                self.loaded_info.emit(visit, None, str(problem))
                return
            self.loaded_info.emit(visit, info, "")
            gone = lambda: visit != self.visit
            try:
                sound = self.decode(path, folder)
                levels = measure(sound, gone)
                if levels is None:
                    return
                self.based.emit(visit, ("speed", 1.0), sound, "")
                count = min(max(int(info["duration"] * 20), 600), 20000, len(levels[0]))
                edges = np.linspace(0, len(levels[0]), count + 1).astype(int)[:-1]
                self.peaks_ready.emit(visit, np.maximum.reduceat(levels[0], edges).tolist(), levels)
            except Exception as problem:
                self.based.emit(visit, ("speed", 1.0), None, str(problem))

        folder = self.nest()
        self.refresh()
        threading.Thread(target=load, daemon=True).start()

    def on_info(self, visit, info, error):
        if visit != self.visit:
            return
        if info is None:
            self.path = ""
            self.box.say(error[:1].upper() + error[1:])
            return
        self.info = info
        wave = self.wave
        wave.load(max(info["duration"], .2))
        wave.edit = dict(toolwork.EDIT, a=0.0, b=wave.length)
        ext = os.path.splitext(self.path)[1].lower().lstrip(".")
        self.format.select(ext if ext in toolwork.SOUND_OUT else "mp3")
        self.past, self.future, self.committed = [], [], dict(wave.edit)
        self.sync()

    def nest(self):
        """Папка с распакованным звуком: одна на открытый экран."""
        if not self.temp:
            self.temp = tempfile.TemporaryDirectory(prefix="lovi-listen-", ignore_cleanup_errors=True)
        return self.temp.name

    @staticmethod
    def decode(path, folder, chain="anull"):
        """Звук файла целиком, 44,1 кГц стерео. Лежит на диске и читается кусками: память не растёт с длиной."""
        handle, target = tempfile.mkstemp(suffix=".pcm", dir=folder)
        os.close(handle)
        run = subprocess.run([convert.tool(), "-y", "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-vn", "-af", chain,
                              "-f", "s16le", "-ac", "2", "-ar", str(RATE), target],
                             capture_output=True, creationflags=convert.NO_WINDOW)
        if run.returncode or os.path.getsize(target) < 4:
            raise toolwork.Failed("не получается прочитать звук")
        return np.memmap(target, np.int16, "r").reshape(-1, 2) if os.path.getsize(target) % 4 == 0 \
            else np.memmap(target, np.int16, "r", shape=(os.path.getsize(target) // 4, 2))

    def on_peaks(self, visit, peaks, fine):
        if visit == self.visit:
            self.wave.peaks, self.wave.fine = peaks, fine
            self.wave.update()

    def forget(self):
        self.hush()
        self.visit += 1
        self.settle.stop()
        self.path, self.info = "", None
        self.bases, self.asked = {}, set()

    # --- правка ---
    def edit(self):
        return dict(self.wave.edit)

    def edges_moved(self):
        self.wave.edit.update(a=self.wave.a, b=self.wave.b)
        self.sync()

    def set_value(self, name, value):
        if self.wave.edit[name] == value or self.work.running:
            return
        self.commit()
        self.wave.edit[name] = value
        self.sync()
        self.commit()

    def slid(self, name, value):
        step = {"fi": .1, "fo": .1, "vol": 5, "speed": 5}[name]
        value = round(round(value / step) * step, 2)
        if name in ("vol", "speed"):
            value /= 100
        if abs(self.wave.edit[name] - value) > 1e-6:
            self.wave.edit[name] = value
            self.sync()

    def on_fade(self, name, value):
        """Плавный край потянули прямо на волне."""
        self.wave.edit[name] = round(min(value, toolwork.FADE_MOST), 2)
        self.sync()

    def sync(self):
        """Привести всё на экране к текущей правке."""
        if not self.loaded():
            return
        if self.on_air:                      # громкость меняется сразу, остальное — через миг, звук не рвём
            self.player.setGain("all", self.wave.edit["vol"])
            if self.heard() != self.playing:
                self.again.start()
        wave, edit = self.wave, self.wave.edit
        wave.a, wave.b = edit["a"], edit["b"]
        length = toolwork.edit_length(wave.length, edit)
        edit["fi"], edit["fo"] = (round(v, 2) for v in toolwork.edit_fades(length, edit))
        most_in = min(10.0, length)
        for name, label, most in (("fi", "Плавный вход", most_in),
                                  ("fo", "Плавный выход", min(10.0, length - edit["fi"]))):
            slider = self.sliders[name]
            slider.high = max(round(most, 1), .1)
            slider.name = label + (f" · до {number(slider.high)} с" if most < 9.95 else "")
            slider.value = min(edit[name], slider.high)
            slider.update()
        for name in ("vol", "speed"):
            self.sliders[name].value = edit[name] * 100
            self.sliders[name].update()
        for end, field in self.fields.items():
            field.setText(stamp(edit[end]))
        self.mode.blockSignals(True)
        self.mode.select("cut" if edit["cut"] else "keep")
        self.mode.blockSignals(False)
        self.norm.set_on(edit["norm"])
        self.mono.set_on(edit["mono"])
        wave.update()
        self.fresh()
        self.update()

    def commit(self):
        self.settle.stop()
        if self.committed is None or self.committed == self.wave.edit:
            return
        self.past.append(self.committed)
        del self.past[:-200]
        self.future = []
        self.committed = dict(self.wave.edit)
        self.history()

    def history(self):
        free = not self.work.running
        self.undo.setEnabled(free and bool(self.past))
        self.redo.setEnabled(free and bool(self.future))
        self.undo.update()
        self.redo.update()

    def step_back(self):
        self.commit()
        if self.past and not self.work.running:
            self.future.append(self.committed)
            self.restore(self.past.pop())

    def step_forward(self):
        if self.future and not self.work.running:
            self.past.append(self.committed)
            self.restore(self.future.pop())

    def restore(self, edit):
        self.committed = dict(edit)
        self.wave.edit = dict(edit)
        self.sync()
        self.history()

    def nudge(self, end, step):
        if self.loaded() and not self.work.running:
            self.wave.set_end(end, getattr(self.wave, end) + step)
            self.settle.start(500)

    def typed(self, end):
        if not self.loaded() or self.work.running:
            return
        value = read_stamp(self.fields[end].text())
        if value is not None and abs(value - self.wave.edit[end]) > .05:
            self.wave.set_end(end, value)
            self.commit()
        self.fields[end].setText(stamp(self.wave.edit[end]))

    def trim_silence(self):
        if not self.loaded() or self.work.running:
            return
        if not self.wave.peaks:
            self.box.say("Волна ещё читается, секунду")
            return
        edit = self.wave.edit
        a, b = toolwork.quiet_edges(self.wave.peaks, self.wave.length, edit["a"], edit["b"])
        if abs(a - edit["a"]) < .05 and abs(b - edit["b"]) < .05:
            self.box.say("Тишины по краям нет")
            return
        self.commit()
        edit.update(a=a, b=b)
        self.sync()
        self.commit()

    # --- сохранение ---
    def action(self):
        if not self.loaded():
            return "Сохранить", False
        edit = self.wave.edit
        length = toolwork.edit_length(self.wave.length, edit)
        if length < .2:
            return "Вырезано всё", False
        whole = edit["a"] < .05 and edit["b"] > self.wave.length - .05
        same = os.path.splitext(self.path)[1].lower() == "." + self.format.key()
        if whole and same and not toolwork.edit_changes(edit):
            return "Пока без изменений", False
        return "Сохранить", True

    def job(self):
        path, edit, out = self.path, self.edit(), self.format.key()
        folder = self.folder(path)
        return lambda progress, cancelled: [toolwork.export_edit(
            path, edit, out, folder, lambda v: progress(v, "Сохраняю"), cancelled)]

    def lock(self, on):
        if on:
            self.hush()
        self.wave.locked = on
        for item in self.parts():
            if item is not self.wave:
                item.setEnabled(not on)
        if not on:
            self.history()

    def refresh(self):
        super().refresh()
        if hasattr(self, "undo"):
            self.history()

    # --- прослушивание ---
    def heard(self):
        """Всё, от чего зависит звук, кроме громкости."""
        return tuple(sorted((k, v) for k, v in self.wave.edit.items() if k != "vol"))

    def base(self, key):
        """Готовый звук по ключу или None: тогда он уже собирается в фоне."""
        if key in self.bases:
            return self.bases[key]
        if key not in self.asked:
            self.asked.add(key)
            visit, path, info, edit, folder = self.visit, self.path, self.info, self.edit(), self.nest()

            def load():
                try:
                    if key[0] == "speed":
                        made = self.decode(path, folder, f"atempo={key[1]:.3f}")
                    else:                    # выровненный итог: громкость и края лягут на него живьём
                        handle, target = tempfile.mkstemp(suffix=".wav", dir=folder)
                        os.close(handle)
                        toolwork.preview_edit(path, info, {**edit, "vol": 1.0, "fi": 0.0, "fo": 0.0, "mono": False}, target)
                        made = self.decode(target, folder)
                    self.based.emit(visit, key, made, "")
                except Exception as problem:
                    self.based.emit(visit, key, None, str(problem))
            threading.Thread(target=load, daemon=True).start()
        return None

    def on_base(self, visit, key, sound, error):
        if visit != self.visit:
            return
        if sound is None:
            self.asked.discard(key)
            self.hush()
            return self.box.say(error[:1].upper() + error[1:])
        self.bases = {k: v for k, v in self.bases.items() if k == ("speed", 1.0) or k[0] != key[0]}
        self.asked = set(self.bases) | {key}
        self.bases[key] = sound
        if self.waiting:
            self.replay()

    waiting, playing = False, None

    def line(self, start):
        """(Line, куски [(от, до, где в ней)]) с секунды start исходника; None — звук ещё собирается.

        С полоски внутри выбранного играет итог: вырезанное пропускается. С полоски вне выбранного слышно
        и то, что в итог не войдёт, до ближайшей границы, а дальше снова итог."""
        edit, length = self.wave.edit, self.wave.length
        speed = edit["speed"]
        raw = self.base(("speed", round(speed, 3)))
        pieces = toolwork.edit_pieces(length, edit)
        level = None
        if edit["norm"] and pieces:
            level = self.base(("norm", round(edit["a"], 3), round(edit["b"], 3), edit["cut"], round(speed, 3)))
        if raw is None or edit["norm"] and pieces and level is None:
            return None
        k = RATE / speed
        spans, runs, at, done = [], [], 0, 0.0

        def put(base, p, q, place, shift):
            nonlocal at
            a, b = int((p - shift) * k), int((q - shift) * k)
            if b > a:
                spans.append((base, a, b, place))
                runs.append((p, q, at))
                at += b - a
        inside = any(p - 1e-6 <= start < q for p, q in pieces)
        if not inside:                       # полоска вне выбранного: сперва то, под чем она стоит
            gap = min([p for p, _ in pieces if p > start], default=length)
            put(raw, start, gap, None, 0.0)
        for p, q in pieces:
            if q > start:
                low = max(p, start)
                place = int((done + low - p) * k)
                if level is not None:        # у выровненного звука вырезанного уже нет
                    put(level, low, q, place, p - done)
                else:
                    put(raw, low, q, place, 0.0)
            done += q - p
        whole = toolwork.edit_length(length, edit)
        soft_in, soft_out = toolwork.edit_fades(whole, edit)
        return Line(spans, int(whole * RATE), int(soft_in * RATE), int(soft_out * RATE), edit["mono"]), runs

    def toggle_play(self):
        if self.on_air:
            return self.hush()
        if not self.loaded() or self.work.running:
            return
        if self.wave.head >= self.wave.length - .05:
            self.wave.head = self.wave.edit["a"]
        self.from_ = self.wave.head
        self.on_air = True
        self.listen.set_icon("pause")
        self.start(self.wave.head)

    def start(self, second):
        made = self.line(second)
        self.waiting = made is None          # подхватится само, как только звук соберётся
        if made is None:
            return
        line, self.runs = made
        self.playing = self.heard()
        if not len(line):
            return self.finish()
        self.player.setStems({"all": line}, {"all": self.wave.edit["vol"]}, os.path.join(self.nest(), "mix.wav"))
        self.player.setPosition(0)
        self.player.play()
        self.ticker.start()

    def replay(self):
        """Та же секунда, новые настройки."""
        if self.on_air:
            self.start(self.wave.head)

    def on_status(self, status):
        if status == QMediaPlayer.EndOfMedia and self.on_air and not self.waiting:
            self.finish()

    def finish(self):
        """Доиграли: по кругу или стоп, а полоска возвращается туда, откуда слушали."""
        pieces = toolwork.edit_pieces(self.wave.length, self.wave.edit)
        if self.looped.on and pieces:
            self.wave.head = pieces[0][0]
            return QTimer.singleShot(0, self, self.replay)
        self.hush()
        if self.from_ is not None:
            self.wave.head = self.from_
            self.wave.update()
            self.update()

    def tick_play(self):
        if self.wave.held == "head" or self.again.isActive() or self.waiting:
            return
        at = self.player.position() * RATE / 1000
        for p, q, begin in reversed(self.runs):
            if at >= begin:
                self.wave.head = min(p + (at - begin) * self.wave.edit["speed"] / RATE, q)
                break
        self.wave.follow()
        self.wave.update()
        self.update()

    def on_seek(self, second, done):
        """Полоску поставили мышью: если играет, звук переходит туда."""
        self.update()
        if done:
            self.from_ = second
            if self.on_air:
                self.start(second)

    def to_start(self):
        if self.loaded():
            pieces = toolwork.edit_pieces(self.wave.length, self.wave.edit)
            self.wave.set_head(pieces[0][0] if pieces else 0.0)
            self.wave.follow()

    def mark(self, end):
        """Граница встаёт туда, где полоска: удобно ставить на слух, прямо во время игры."""
        if self.loaded() and not self.work.running:
            self.commit()
            self.wave.set_end(end, self.wave.head)
            self.commit()

    def toggle_loop(self):
        self.looped.set_on(not self.looped.on)

    def hush(self):
        if not self.on_air:
            return
        self.on_air = self.waiting = False
        self.again.stop()
        self.ticker.stop()
        self.player.pause()
        self.listen.set_icon("play")
        self.wave.update()

    def shutdown(self):
        self.hush()
        self.visit += 1
        self.player.shutdown()
        self.bases = {}

    def hideEvent(self, event):
        self.hush()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        if self.loaded() and key == Qt.Key_Space:
            self.toggle_play()
        elif self.loaded() and mods & Qt.ControlModifier and key == Qt.Key_Z:
            self.step_forward() if mods & Qt.ShiftModifier else self.step_back()
        elif self.loaded() and mods & Qt.ControlModifier and key == Qt.Key_Y:
            self.step_forward()
        elif self.loaded() and key == Qt.Key_Home:
            self.to_start()
        elif self.loaded() and event.text() and event.text() in "[хХ]ъЪ":
            self.mark("a" if event.text() in "[хХ" else "b")
        else:
            super().keyPressEvent(event)

    # --- вид ---
    def arrange(self):
        if not hasattr(self, "cards"):
            return
        w, h = self.width(), self.height()
        self.back_btn.setGeometry(SIDE, TOP, 40, 40)
        self.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; "
                                    "border-radius: 20px; }")
        self.zone.setGeometry(field_rect(w, h))
        right = w - SIDE + 8
        for item in (self.another, self.past_cap):
            right -= item.width()
            item.move(right, TOP + 20 - item.height() // 2)
            right += 4
        left, wide = SIDE, w - 2 * SIDE
        foot = h - 20 - 48
        four = (wide - 36) // 4 >= 320        # широкое окно: ползунки в один ряд, волне больше места
        grid = foot - 16 - (62 if four else 136)
        row = grid - 12 - 40
        wave_card = QRectF(left, TOP + 56, wide, max(row - 12 - TOP - 56, 90))
        self.cards = [wave_card]
        self.wave.setGeometry(wave_card.adjusted(PAD - 8, 12, -PAD + 8, -8).toRect())
        middle = row + 20
        a, b = self.times["a"], self.times["b"]
        # четыре группы с равными промежутками, края капсул ровно по краям окна
        row_ = [a, self.mode, self.toggles, self.zoomer, b]
        size = lambda item: item.width() - (0 if item is self.mode else 16)
        roomy = wide - sum(map(size, row_)) >= 4 * 10    # в узком окне хватит колеса мыши
        self.zoomer.setVisible(self.loaded() and roomy)
        if not roomy:
            row_.remove(self.zoomer)
        seen = [size(item) for item in row_]
        gap = (wide - sum(seen)) / (len(row_) - 1)
        x = left
        for item, width in zip(row_, seen):
            shadow = (item.width() - width) // 2
            item.move(round(x) - shadow, middle - item.height() // 2)
            x += width + gap
        across = 4 if four else 2
        one = (wide - 12 * (across - 1)) // across
        for i, name in enumerate(("fi", "fo", "vol", "speed")):
            self.sliders[name].setGeometry(left + (i % across) * (one + 12), grid + (i // across) * 74, one, 62)
        center = foot + 24
        self.listen.move(left, center - 21)
        self.rides.move(left + 42 + 2, center - self.rides.height() // 2)
        self.go_btn.setGeometry(left + wide - 174, foot, 174, 48)
        x = left + wide - 174 - 12
        for item in (self.dest, self.format):
            x -= item.width()
            item.move(x, center - item.height() // 2)
            x -= 12
        self.update()

    def show_share(self):
        super().show_share()
        if self.share.isVisible():
            self.share.move(self.past_cap.x() - self.share.width() - 4, TOP + 6)

    def paintEvent(self, _):
        p = painter(self)
        name, artist = split_name(self.path) if self.loaded() else (self.title, "")
        edge = SIDE + 52
        room = (self.past_cap.x() - 16 if self.loaded() else self.width() - SIDE) - edge
        if self.share.isVisible():
            room = self.share.x() - 12 - edge
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        name = p.fontMetrics().elidedText(name, Qt.ElideRight, max(int(room) - 60, 60))
        p.drawText(QRectF(edge, TOP - 1, room, 26), Qt.AlignLeft | Qt.AlignVCenter, name)
        if self.loaded():
            words = [artist, os.path.splitext(self.path)[1][1:].upper(),
                     stamp(self.wave.length)[:-2]]
            line = " · ".join(word for word in words if word)
        else:
            line = "Рингтон, припев, кусок интервью"
        p.setFont(plain(11))
        p.drawText(QRectF(edge, TOP + 25, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(line, Qt.ElideRight, int(room)))
        if not self.loaded():
            return
        for item in self.cards:
            flat(p, item, 24)
        self.paint_length(p)

    def paint_length(self, p):
        """Где полоска и сколько всего получится."""
        now, whole = stamp(self.wave.head), stamp(toolwork.edit_length(self.wave.length, self.wave.edit))
        x, base = self.rides.x() + self.rides.width() + 4, self.listen.y() + 30
        room = self.format.x() - 12 - x
        big = heading(24)
        wide = QFontMetricsF(big).horizontalAdvance("0" * len(now))
        if room < wide:
            return
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(x, base), now)
        p.setFont(plain(11))
        p.setPen(QColor(T["mu"]))
        words = f"итог {whole}"
        if room > wide + 10 + QFontMetricsF(p.font()).horizontalAdvance(words):
            p.drawText(QPointF(x + QFontMetricsF(big).horizontalAdvance(now) + 8, base), words)
