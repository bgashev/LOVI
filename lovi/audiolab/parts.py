"""Детали LOVI Audio Editor: ползунок «Стекло», шкала времени, заголовки дорожек, микшер."""
import math
import time

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..office import glyphs
from ..parts import font
from ..showcase import glass_lens
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from .core import RATE, seconds_text
from .core import loud_now as core_loud_now, loud_total as core_loud_total

ROW, RULER, HEAD = 88, 30, 214


def soft(colour, alpha):
    tone = QColor(colour)
    tone.setAlpha(alpha)
    return tone


class Glass(QWidget):
    """Ползунок «Стекло» с подписью и значением: перетаскивание, колесо, двойной щелчок — по умолчанию."""
    moved = Signal(float)        # во время перетаскивания
    settled = Signal(float)      # отпустили — пора записать в отмену

    def __init__(self, label, low, high, value, unit="", step=None, parent=None, default=None):
        super().__init__(parent)
        self.label, self.low, self.high, self.value, self.unit = label, low, high, value, unit
        self.default = value if default is None else default
        self.step = step if step is not None else (1 if high - low > 20 else .1)
        self.down = False
        self.setFixedHeight(46)
        self.setMinimumWidth(160)
        self.setCursor(Qt.PointingHandCursor)

    def set_value(self, value, tell=False):
        value = max(self.low, min(self.high, round(value / self.step) * self.step))
        if value != self.value:
            self.value = value
            self.update()
            if tell:
                self.moved.emit(value)

    def track(self):
        return QRectF(0, 20, self.width(), 24)

    def share(self):
        return (self.value - self.low) / max(1e-9, self.high - self.low)

    def text(self):
        number = f"{self.value:+.1f}" if self.low < 0 < self.high and self.step < 1 else (
            f"{self.value:.1f}" if self.step < 1 else f"{self.value:+.0f}" if self.low < 0 else f"{self.value:.0f}")
        return f"{number.replace('.', ',')} {self.unit}".strip()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(font(11, True))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(2, 0, self.width() - 80, 18), Qt.AlignLeft | Qt.AlignVCenter, self.label)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(self.width() - 90, 0, 88, 18), Qt.AlignRight | Qt.AlignVCenter, self.text())
        track = self.track()
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(track, 12, 12)
        x = track.left() + 3 + (track.width() - 6 - 30) * self.share()
        if self.low < 0 < self.high:
            zero = track.left() + 3 + (track.width() - 6 - 30) * (-self.low / (self.high - self.low)) + 15
            p.setBrush(soft(T["ac"], 70))
            p.drawRoundedRect(QRectF(min(zero, x + 15), track.top() + 3, abs(x + 15 - zero), track.height() - 6), 9, 9)
        else:
            p.setBrush(soft(T["ac"], 70))
            p.drawRoundedRect(QRectF(track.left() + 3, track.top() + 3, x - track.left() + 27, track.height() - 6), 9, 9)
        glass_lens(p, QRectF(x, track.top() + 3, 30, track.height() - 6), 9)

    def pick(self, x):
        track = self.track()
        share = (x - track.left() - 18) / max(1, track.width() - 36)
        self.set_value(self.low + share * (self.high - self.low), True)

    def mousePressEvent(self, event):
        self.down = True
        self.pick(event.position().x())

    def mouseMoveEvent(self, event):
        if self.down:
            self.pick(event.position().x())

    def mouseReleaseEvent(self, _):
        self.down = False
        self.settled.emit(self.value)

    def mouseDoubleClickEvent(self, _):
        self.set_value(self.default, True)
        self.settled.emit(self.value)

    def wheelEvent(self, event):
        self.set_value(self.value + (self.step if event.angleDelta().y() > 0 else -self.step), True)
        self.settled.emit(self.value)


class Chip(QWidget):
    """Плашка-кнопка со значком и текстом на прохладной подложке; on — горит акцентом."""
    clicked = Signal()

    def __init__(self, glyph, text="", tip="", parent=None, toggle=False):
        super().__init__(parent)
        self.glyph, self.text, self.on, self.toggle, self.hover = glyph, text, False, toggle, False
        self.setToolTip(tip or text)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        from PySide6.QtGui import QFontMetricsF
        width = 36 if not text else 46 + int(QFontMetricsF(font(12, True)).horizontalAdvance(text))
        self.setFixedSize(width, 36)

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if self.on else (QColor(T["soft"]) if self.hover else cool()))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        colour = T["on"] if self.on else T["fg"]
        size = 18
        left = (box.width() - size) / 2 if not self.text else 12
        glyphs.draw(p, self.glyph, QRectF(left + 1, (self.height() - size) / 2, size, size), colour)
        if self.text:
            p.setPen(QColor(colour))
            p.setFont(font(12, True))
            p.drawText(box.adjusted(left + size + 6, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text)

    def mouseReleaseEvent(self, event):
        if self.rect().contains(event.position().toPoint()):
            if self.toggle:
                self.on = not self.on
                self.update()
            self.clicked.emit()


class Timeline(QWidget):
    """Шкала времени, дорожки и клипы с волной. Мышь: щелчок — головка, клип можно тянуть,
    подрезать за края, менять затухания за верхние уголки; на линейке — тянуть область повтора."""
    changed = Signal()          # правка закончена (для отмены)
    picked = Signal()

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.pps, self.x0, self.y0 = 60.0, 0.0, 0
        self.drag = None
        self.hover = None
        self.peaks = {}
        self.baked = {}     # готовые картинки клипов: ключ — всё, что влияет на вид
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    @property
    def project(self):
        return self.page.project

    # --- координаты ---
    def x_of(self, second):
        return (second - self.x0) * self.pps

    def sec_of(self, x):
        return max(0.0, x / self.pps + self.x0)

    def row_rect(self, i):
        return QRectF(0, RULER + i * ROW - self.y0, self.width(), ROW)

    def clip_rect(self, i, c):
        row = self.row_rect(i)
        return QRectF(self.x_of(c["start"]), row.top() + 6, c["length"] * self.pps, ROW - 12)

    def hit(self, pos):
        """(что, дорожка, клип): clip, left, right, fadein, fadeout, ruler, track, None."""
        if pos.y() < RULER:
            return ("ruler", -1, None)
        for i, t in enumerate(self.project.tracks):
            row = self.row_rect(i)
            if not row.contains(pos):
                continue
            for c in reversed(t["clips"]):
                rect = self.clip_rect(i, c)
                if rect.adjusted(-4, 0, 4, 0).contains(pos):
                    fade_in = rect.left() + c["fade_in"] * self.pps
                    fade_out = rect.right() - c["fade_out"] * self.pps
                    if pos.y() < rect.top() + 14 and abs(pos.x() - fade_in) < 9:
                        return ("fadein", i, c)
                    if pos.y() < rect.top() + 14 and abs(pos.x() - fade_out) < 9:
                        return ("fadeout", i, c)
                    if pos.x() < rect.left() + 6:
                        return ("left", i, c)
                    if pos.x() > rect.right() - 6:
                        return ("right", i, c)
                    return ("clip", i, c)
            return ("track", i, None)
        return (None, -1, None)

    def snap(self, second, skip=None):
        if not self.project.snap:
            return second
        beat = 60.0 / max(20, self.project.bpm)
        grid = beat if self.pps > 30 else beat * 4
        best, room = round(second / grid) * grid, 8 / self.pps
        options = [best, self.page.playhead] + [m["at"] for m in self.project.markers]
        for t in self.project.tracks:
            for c in t["clips"]:
                if c is not skip:
                    options += [c["start"], c["start"] + c["length"]]
        near = min(options, key=lambda v: abs(v - second))
        return near if abs(near - second) <= room else second

    # --- рисование ---
    def paintEvent(self, _):
        p = painter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(T["card"]))
        self.paint_grid(p, w, h)
        for i, t in enumerate(self.project.tracks):
            row = self.row_rect(i)
            if row.bottom() < RULER or row.top() > h:
                continue
            if i == self.page.track_index:
                p.fillRect(row, soft(T["soft"], 140))
            p.setPen(QPen(soft(T["line"], 255), 1))
            p.drawLine(QPointF(0, row.bottom()), QPointF(w, row.bottom()))
            for c in t["clips"]:
                self.paint_clip(p, i, t, c)
            self.paint_crossfades(p, i, t)
        self.paint_ruler(p, w)
        loop = self.page.loop
        if loop and loop[1] > loop[0]:
            a, b = self.x_of(loop[0]), self.x_of(loop[1])
            p.fillRect(QRectF(a, RULER, b - a, h), soft(T["ac"], 18 if self.page.looping else 8))
        x = self.x_of(self.page.playhead)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawLine(QPointF(x, 0), QPointF(x, h))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        head = QPainterPath()
        head.moveTo(x - 7, 2)
        head.lineTo(x + 7, 2)
        head.lineTo(x + 7, 12)
        head.lineTo(x, 19)
        head.lineTo(x - 7, 12)
        head.closeSubpath()
        p.drawPath(head)
        if not self.project.tracks or not any(t["clips"] for t in self.project.tracks):
            p.setPen(QColor(T["mu"]))
            p.setFont(font(13, False))
            p.drawText(QRectF(0, RULER, w, h - RULER), Qt.AlignCenter,
                       "Перетащи сюда песни, голос или биты\nили нажми «Импорт» · ● — записать с микрофона")

    def paint_grid(self, p, w, h):
        beat = 60.0 / max(20, self.project.bpm)
        bar = beat * 4
        step = beat if self.pps * beat > 14 else bar if self.pps * bar > 14 else bar * 4
        start = math.floor(self.x0 / step) * step
        second = start
        while self.x_of(second) < w:
            x = self.x_of(second)
            strong = abs(second / bar - round(second / bar)) < 1e-6
            p.setPen(QPen(soft(T["line"], 255 if strong else 120), 1))
            p.drawLine(QPointF(x, RULER), QPointF(x, h))
            second += step

    def paint_ruler(self, p, w):
        p.fillRect(QRectF(0, 0, w, RULER), cool())
        p.setPen(QColor(T["mu"]))
        p.setFont(font(10, False))
        steps = (.1, .25, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300)
        step = next((s for s in steps if s * self.pps >= 70), 600)
        second = math.floor(self.x0 / step) * step
        while self.x_of(second) < w:
            x = self.x_of(second)
            p.drawLine(QPointF(x, RULER - 8), QPointF(x, RULER))
            p.drawText(QRectF(x + 4, 4, 80, 16), Qt.AlignLeft | Qt.AlignVCenter, seconds_text(second, step < 1))
            second += step
        self.paint_markers(p, w)

    def marker_rect(self, m, metrics=None):
        x = self.x_of(m["at"])
        text = m["name"]
        width = (metrics.horizontalAdvance(text) if metrics else 8 * len(text)) + 14
        return QRectF(x, 13, width, 15)

    def paint_markers(self, p, w):
        """Флажки меток в линейке и тонкая линия вниз через все дорожки."""
        p.setFont(font(9, True))
        metrics = p.fontMetrics()
        colour = QColor(T["ac"])
        for m in self.project.markers:
            x = self.x_of(m["at"])
            if x < -120 or x > w + 4:
                continue
            p.setPen(QPen(soft(colour, 70), 1.5, Qt.DashLine))
            p.drawLine(QPointF(x, RULER), QPointF(x, self.height()))
            tag = self.marker_rect(m, metrics)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            path = QPainterPath()
            path.addRoundedRect(tag, 5, 5)
            p.drawPath(path)
            p.fillRect(QRectF(x, 13, 2, RULER - 13), colour)
            p.setPen(QColor("#1C0E0A"))
            p.drawText(tag.adjusted(6, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, m["name"])

    def paint_crossfades(self, p, i, t):
        """Где два клипа дорожки перекрываются, звук плавно переходит из одного в другой: рисуем крест."""
        clips = sorted(t["clips"], key=lambda c: c["start"])
        for earlier, later in zip(clips, clips[1:]):
            end = min(earlier["start"] + earlier["length"], later["start"] + later["length"])
            if end - later["start"] <= .002:
                continue
            a, b = self.x_of(later["start"]), self.x_of(end)
            if b < 0 or a > self.width():
                continue
            row = self.row_rect(i)
            box = QRectF(a, row.top() + 22, max(3.0, b - a), row.height() - 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 38))
            p.drawRoundedRect(box, 5, 5)
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.drawLine(box.bottomLeft(), box.topRight())
            p.drawLine(box.topLeft(), box.bottomRight())

    def paint_clip(self, p, i, t, c):
        """Клип рисуется в картинку один раз; пока ничего не менялось, кадр — это просто вставка картинки."""
        rect = self.clip_rect(i, c)
        if rect.right() < 0 or rect.left() > self.width():
            return
        colour = QColor(t["colour"])
        chosen = c["id"] in self.page.chosen_clips
        dim = t["mute"]
        fade_in = c["fade_in"] * self.pps
        fade_out = c["fade_out"] * self.pps
        left, right = max(rect.left(), 0.0), min(rect.right(), float(self.width()))
        shown = max(1, int(math.ceil(right - left)))
        ratio = self.devicePixelRatioF()
        name = c.get("name") or self.project.names.get(c["source"], "")
        key = (c["id"], c["source"], round(c["offset"], 3), round(c["length"], 3), round(self.pps, 3),
               round(c["fade_in"], 3), round(c["fade_out"], 3), round(c.get("gain", 0), 2), bool(c.get("reverse")),
               t["colour"], dim, name, int(rect.width()), int(rect.height()), int(max(0, -rect.left())), shown,
               ratio, T["fg"])
        cache = self.baked
        picture = cache.pop(key, None)
        if picture is None:
            picture = self.bake_clip(colour, dim, c, name, rect, fade_in, fade_out, shown, ratio)
            while len(cache) >= 48:
                cache.pop(next(iter(cache)))
        cache[key] = picture
        p.drawPixmap(QPointF(round(left), rect.top()), picture)
        for spot in (rect.left() + fade_in, rect.right() - fade_out):   # ручки затуханий
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.setBrush(colour)
            p.drawEllipse(QPointF(spot, rect.top() + 9), 4, 4)
        if chosen:
            p.setPen(QPen(QColor(T["fg"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 9, 9)

    def bake_clip(self, colour, dim, c, name, rect, fade_in, fade_out, shown, ratio):
        """Тело клипа без ручек и рамки выбора: подложка, шапка, волна, затухания, название."""
        picture = QPixmap(max(1, int(shown * ratio)), max(1, int(rect.height() * ratio)))
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.transparent)
        p = QPainter(picture)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        local = QRectF(min(0.0, rect.left()), 0, rect.width(), rect.height())    # слева часть может быть за краем
        p.setPen(Qt.NoPen)
        p.setBrush(soft(colour, 70 if dim else 120))
        p.drawRoundedRect(local, 10, 10)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(local, 10, 10)
        p.setClipPath(clip_path)
        p.fillRect(QRectF(local.left(), 0, local.width(), 18), soft(colour, 200 if not dim else 110))
        visible = local.intersected(QRectF(0, 0, shown, rect.height()))
        count = max(1, int(visible.width()))
        start = c["offset"] + (visible.left() - local.left()) / self.pps
        length = visible.width() / self.pps
        gain = 10 ** (c.get("gain", 0) / 20)
        xs = np.arange(count) + visible.left()
        rel = xs - local.left()
        k = np.ones(count)
        if fade_in > 1:
            k = np.where(rel < fade_in, (rel / fade_in) ** 2, k)
        if fade_out > 1:
            k = np.minimum(k, np.where(local.right() - xs < fade_out, ((local.right() - xs) / fade_out) ** 2, 1.0))
        stereo = self.project.is_stereo(c["source"]) and rect.height() >= 60
        body_top, body_bottom = 18, rect.height() - 4
        if stereo:          # два канала: левый сверху, правый снизу
            middle = (body_top + body_bottom) / 2
            jobs = ((0, (body_top + middle) / 2, (middle - body_top) / 2 - 1),
                    (1, (middle + body_bottom) / 2, (body_bottom - middle) / 2 - 1))
        else:
            jobs = ((None, (body_top + body_bottom) / 2, (rect.height() - 22) / 2),)
        lines = []
        for channel, mid, half in jobs:
            peaks = self.project.peaks(c["source"], start, length, count, channel)
            if c.get("reverse"):
                peaks = self.project.peaks(c["source"], c["offset"] + c["length"] - (visible.right() - local.left()) / self.pps,
                                           length, count, channel)[::-1]
            top = np.clip(peaks[:, 1] * gain, -1, 1) * half
            low = np.clip(peaks[:, 0] * gain, -1, 1) * half
            lines += [QLineF(x, mid - a * m, x, mid - b * m + .5) for x, a, b, m in zip(xs, top, low, k)]
        if stereo:
            p.setPen(QPen(QColor(255, 255, 255, 38), 1))
            p.drawLine(QPointF(local.left(), (body_top + body_bottom) / 2), QPointF(local.right(), (body_top + body_bottom) / 2))
        p.setPen(QPen(soft(QColor(T["fg"]), 170 if not dim else 80), 1))
        p.drawLines(lines)
        for length_px, at_left in ((fade_in, True), (fade_out, False)):
            if length_px > 1:
                path = QPainterPath()
                if at_left:
                    path.moveTo(local.left(), local.bottom())
                    path.quadTo(local.left() + length_px * .5, local.bottom(), local.left() + length_px, 18)
                else:
                    path.moveTo(local.right(), local.bottom())
                    path.quadTo(local.right() - length_px * .5, local.bottom(), local.right() - length_px, 18)
                p.setPen(QPen(QColor("#FFFFFF"), 1.4))
                p.drawPath(path)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(10, True))
        label = p.fontMetrics().elidedText(name + (" · ⟲" if c.get("reverse") else "") +
                                           (f" · {c['gain']:+.0f} дБ" if abs(c.get("gain", 0)) >= .5 else ""),
                                           Qt.ElideRight, int(max(0, rect.width() - 16)))
        p.drawText(QRectF(local.left() + 8, 0, local.width() - 12, 18), Qt.AlignVCenter | Qt.AlignLeft, label)
        p.end()
        return picture

    def playhead_moved(self, before, after):
        """Только головка сдвинулась: перерисовываем узкую полосу, а не весь таймлайн."""
        left = int(min(before, after)) - 10
        self.update(left, 0, int(abs(after - before)) + 21, self.height())

    # --- мышь ---
    def mousePressEvent(self, event):
        self.setFocus()
        pos = event.position()
        kind, i, c = self.hit(pos)
        if event.button() == Qt.RightButton and c is not None:
            self.page.select_clip(c["id"], i)
            return self.page.clip_menu(event.globalPosition().toPoint())
        if kind == "ruler":
            flag = self.marker_at(pos)
            if flag is not None:
                if event.button() == Qt.RightButton:
                    self.page.before_edit()
                    self.project.markers.remove(flag)
                    self.page.edited()
                    return
                self.page.before_edit()
                self.drag = ("marker", flag, pos)
                self.page.seek(flag["at"])
                return
            second = self.sec_of(pos.x())
            self.drag = ("loop", second, pos)
            self.page.seek(second)
            return
        if kind is None or kind == "track":
            if i >= 0:
                self.page.track_index = i
            self.page.chosen_clips = set()
            if self.page.loop:                      # клик в пустом месте снимает отрезок цикла
                self.page.loop, self.page.looping = None, False
                self.page.sync_transport()
            self.page.seek(self.snap(self.sec_of(pos.x())))
            self.picked.emit()
            self.update()
            return
        if event.modifiers() & Qt.ShiftModifier:
            self.page.chosen_clips ^= {c["id"]}
        elif c["id"] not in self.page.chosen_clips:
            self.page.chosen_clips = {c["id"]}
        self.page.track_index = i
        self.page.before_edit()
        self.drag = (kind, i, c, pos, dict(c), self.sec_of(pos.x()))
        self.picked.emit()
        self.update()

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.drag is None:
            kind, _, _ = self.hit(pos)
            cursor = {"left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor, "fadein": Qt.SizeHorCursor,
                      "fadeout": Qt.SizeHorCursor, "clip": Qt.OpenHandCursor, "ruler": Qt.PointingHandCursor}.get(kind, Qt.ArrowCursor)
            self.setCursor(cursor)
            return
        if self.drag[0] == "marker":
            _, flag, origin = self.drag
            if abs(pos.x() - origin.x()) > 3:
                flag["at"] = round(max(0.0, self.snap(self.sec_of(pos.x()))), 3)
                self.update()
            return
        if self.drag[0] == "loop":
            _, start, origin = self.drag
            if abs(pos.x() - origin.x()) > 6:
                end = self.sec_of(pos.x())
                self.page.loop = (min(start, end), max(start, end))
                self.page.looping = True
                self.page.sync_transport()
            self.update()
            return
        kind, i, c, origin, before, grab = self.drag
        delta = self.sec_of(pos.x()) - grab
        source = self.project.sources.get(c["source"])
        total = source.shape[1] / RATE if source is not None else before["length"]
        if kind == "clip":
            self.setCursor(Qt.ClosedHandCursor)
            start = self.snap(max(0.0, before["start"] + delta), c)
            moved = start - c["start"]
            for t in self.project.tracks:
                for other in t["clips"]:
                    if other["id"] in self.page.chosen_clips and other is not c:
                        other["start"] = max(0.0, other["start"] + moved)
            c["start"] = start
            row = int((pos.y() + self.y0 - RULER) // ROW)
            if 0 <= row < len(self.project.tracks) and row != i and len(self.page.chosen_clips) == 1:
                self.project.tracks[i]["clips"].remove(c)
                self.project.tracks[row]["clips"].append(c)
                self.drag = (kind, row, c, origin, before, grab)
                self.page.track_index = row
        elif kind == "left":
            new_start = self.snap(before["start"] + delta, c)
            shift = max(-before["offset"], min(before["length"] - .05, new_start - before["start"]))
            c["start"], c["offset"], c["length"] = before["start"] + shift, before["offset"] + shift, before["length"] - shift
        elif kind == "right":
            end = self.snap(before["start"] + before["length"] + delta, c)
            c["length"] = max(.05, min(total - before["offset"], end - before["start"]))
        elif kind == "fadein":
            c["fade_in"] = max(0.0, min(c["length"] - c["fade_out"], before["fade_in"] + delta))
        elif kind == "fadeout":
            c["fade_out"] = max(0.0, min(c["length"] - c["fade_in"], before["fade_out"] - delta))
        self.page.live_change()
        self.update()

    def marker_at(self, pos):
        if pos.y() < 12:
            return None
        metrics = self.fontMetrics()
        for m in reversed(self.project.markers):
            if self.marker_rect(m, metrics).adjusted(-3, 0, 3, 2).contains(pos):
                return m
        return None

    def mouseReleaseEvent(self, event):
        if self.drag and self.drag[0] == "marker":
            self.page.edited()
            self.drag = None
            return
        if self.drag and self.drag[0] == "loop" and abs(event.position().x() - self.drag[2].x()) <= 6 and self.page.loop:
            self.page.loop, self.page.looping = None, False      # простой клик по линейке — снять отрезок
            self.page.sync_transport()
            self.update()
        if self.drag and self.drag[0] != "loop":
            self.changed.emit()
        self.drag = None
        self.setCursor(Qt.ArrowCursor)

    def rename_marker(self, flag):
        from PySide6.QtWidgets import QLineEdit
        box = QLineEdit(flag["name"], self)
        box.setStyleSheet(f"QLineEdit {{ background: {T['card']}; color: {T['fg']}; border: 2px solid {T['ac']}; "
                          "border-radius: 9px; padding: 2px 8px; font-weight: 700; }")
        tag = self.marker_rect(flag, self.fontMetrics())
        box.setGeometry(int(tag.left()), 8, 110, 24)
        box.setMaxLength(24)
        box.show()
        box.setFocus()
        box.selectAll()

        def done():
            text = box.text().strip()
            if text and text != flag["name"]:
                self.page.before_edit()
                flag["name"] = text
                self.page.edited()
            box.deleteLater()
            self.update()
        box.returnPressed.connect(done)
        box.editingFinished.connect(lambda: box.parent() and done() if box.isVisible() else None)

    def mouseDoubleClickEvent(self, event):
        if event.position().y() < RULER:
            flag = self.marker_at(event.position())
            if flag is not None:
                return self.rename_marker(flag)
            return self.page.add_marker(self.sec_of(event.position().x()))
        kind, i, c = self.hit(event.position())
        if c is not None:
            self.page.select_clip(c["id"], i)
            self.page.split_at(self.sec_of(event.position().x()))

    def wheelEvent(self, event):
        dy = event.angleDelta().y()
        if event.modifiers() & Qt.ControlModifier:
            anchor = self.sec_of(event.position().x())
            self.pps = max(4.0, min(1200.0, self.pps * (1.18 if dy > 0 else 1 / 1.18)))
            self.x0 = max(0.0, anchor - event.position().x() / self.pps)
        elif event.modifiers() & Qt.ShiftModifier or event.angleDelta().x():
            shift = event.angleDelta().x() or dy
            self.x0 = max(0.0, self.x0 - shift / self.pps * .6)
        else:
            most = max(0, RULER + ROW * len(self.project.tracks) - self.height() + 20)
            self.y0 = int(max(0, min(most, self.y0 - dy / 2)))
            self.page.heads.update()
        self.update()


class Heads(QWidget):
    """Заголовки дорожек слева: цвет, имя, M и S, громкость, панорама, число эффектов."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.hits, self.drag = page, [], None
        self.setMouseTracking(True)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(QRectF(0, 0, self.width(), RULER), cool())
        p.setPen(QColor(T["mu"]))
        p.setFont(font(10, True))
        p.drawText(QRectF(12, 0, 200, RULER), Qt.AlignVCenter, "ДОРОЖКИ")
        self.hits = []
        y0 = self.page.timeline.y0
        for i, t in enumerate(self.page.project.tracks):
            row = QRectF(0, RULER + i * ROW - y0, self.width(), ROW)
            if row.bottom() < RULER or row.top() > self.height():
                continue
            on = i == self.page.track_index
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]) if on else QColor(T["card"]))
            p.drawRect(row)
            p.setBrush(QColor(t["colour"]))
            p.drawRoundedRect(QRectF(row.left() + 6, row.top() + 10, 5, row.height() - 20), 2.5, 2.5)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(12, True))
            p.drawText(QRectF(row.left() + 20, row.top() + 8, self.width() - 100, 20), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(t["name"], Qt.ElideRight, self.width() - 100))
            for k, (key, letter) in enumerate((("mute", "M"), ("solo", "S"), ("arm", "●"))):
                box = QRectF(self.width() - 92 + k * 28, row.top() + 7, 24, 22)
                lit = t.get(key) if key != "arm" else (self.page.armed == t["id"])
                colour = {"mute": "#9B9388", "solo": "#F2A13C", "arm": "#E5484D"}[key]
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(colour) if lit else cool())
                p.drawRoundedRect(box, 7, 7)
                p.setPen(QColor("#FFFFFF" if lit else T["mu"]))
                p.setFont(font(10, True))
                p.drawText(box, Qt.AlignCenter, letter)
                self.hits.append((box, i, key))
            fader = QRectF(row.left() + 20, row.top() + 40, self.width() - 34, 14)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(fader, 7, 7)
            share = (t["volume"] + 48) / 60
            p.setBrush(soft(t["colour"], 150))
            p.drawRoundedRect(QRectF(fader.left(), fader.top(), max(14, fader.width() * share), fader.height()), 7, 7)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(9, True))
            p.drawText(fader.adjusted(8, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, f"{t['volume']:+.1f} дБ".replace(".", ","))
            self.hits.append((fader, i, "volume"))
            pan = QRectF(row.left() + 20, row.top() + 60, (self.width() - 34) * .55, 14)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(pan, 7, 7)
            middle = pan.center().x()
            x = middle + t["pan"] * pan.width() / 2
            p.setBrush(soft(t["colour"], 170))
            p.drawRoundedRect(QRectF(min(middle, x) - 1, pan.top() + 2, abs(x - middle) + 2, pan.height() - 4), 5, 5)
            p.setBrush(QColor(T["fg"]))
            p.drawEllipse(QPointF(x, pan.center().y()), 3.5, 3.5)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(9, False))
            side = "Ц" if abs(t["pan"]) < .02 else (f"Л{abs(t['pan']) * 100:.0f}" if t["pan"] < 0 else f"П{t['pan'] * 100:.0f}")
            p.drawText(QRectF(pan.right() + 6, pan.top() - 2, 40, 18), Qt.AlignVCenter, side)
            self.hits.append((pan, i, "pan"))
            fx = QRectF(self.width() - 46, row.top() + 58, 34, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if t["fx"] else cool())
            p.drawRoundedRect(fx, 9, 9)
            p.setPen(QColor(T["on"] if t["fx"] else T["mu"]))
            p.drawText(fx, Qt.AlignCenter, f"FX {len(t['fx'])}" if t["fx"] else "FX")
            self.hits.append((fx, i, "fx"))
            self.hits.append((row, i, "row"))
            p.setPen(QPen(QColor(T["line"]), 1))
            p.drawLine(QPointF(0, row.bottom()), QPointF(self.width(), row.bottom()))

    def at(self, pos):
        return next(((i, key, rect) for rect, i, key in self.hits if rect.contains(pos)), (None, None, None))

    def mousePressEvent(self, event):
        i, key, rect = self.at(event.position())
        if i is None:
            return
        page = self.page
        page.track_index = i
        t = page.project.tracks[i]
        if key in ("mute", "solo"):
            page.before_edit()
            t[key] = not t[key]
            page.edited()
        elif key == "arm":
            page.armed = None if page.armed == t["id"] else t["id"]
        elif key in ("volume", "pan"):
            page.before_edit()
            self.drag = (i, key, rect)
            self.slide(event.position())
        elif key == "fx":
            page.inspector_tab("track")
        if event.button() == Qt.RightButton:
            page.track_menu(event.globalPosition().toPoint())
        page.refresh_inspector()
        page.timeline.update()
        self.update()

    def slide(self, pos):
        i, key, rect = self.drag
        t = self.page.project.tracks[i]
        share = max(0.0, min(1.0, (pos.x() - rect.left()) / rect.width()))
        if key == "volume":
            t["volume"] = round(-48 + share * 60, 1)
        else:
            value = share * 2 - 1
            t["pan"] = 0.0 if abs(value) < .05 else round(value, 2)
        self.page.live_change()
        self.update()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.slide(event.position())

    def mouseReleaseEvent(self, _):
        if self.drag:
            self.drag = None
            self.page.edited(record=False)

    def mouseDoubleClickEvent(self, event):
        i, key, _ = self.at(event.position())
        if i is None:
            return
        t = self.page.project.tracks[i]
        if key == "volume":
            t["volume"] = 0.0
            return self.page.edited()
        if key == "pan":
            t["pan"] = 0.0
            return self.page.edited()
        self.page.rename_track(i)

    def wheelEvent(self, event):
        self.page.timeline.wheelEvent(event)


class Mixer(QWidget):
    """Микшер «Пульт»: узкая полоса на дорожку и мастер справа. Шапка (значок, имя), панорама, шкала дБ,
    фейдер «Стекло», стерео-измеритель с удержанием пика и лампой перегруза, M / S / запись, у мастера — LUFS."""
    SIDE, GAP, WIDTH, MASTER = 14, 8, 104, 132

    def __init__(self, page):
        super().__init__(page)
        self.page, self.drag, self.hits, self.levels = page, None, [], {}
        self._total = (None, None)
        self.setMouseTracking(True)

    def strips(self):
        tracks = self.page.project.tracks
        return [(QRectF(self.SIDE + i * (self.WIDTH + self.GAP), 12, self.WIDTH, self.height() - 24), t)
                for i, t in enumerate(tracks)]

    def master_rect(self):
        return QRectF(self.width() - self.SIDE - self.MASTER, 12, self.MASTER, self.height() - 24)

    @staticmethod
    def capsule():
        return QColor("#3A3938") if QColor(T["bg"]).lightness() < 128 else QColor(T["card"])

    def paint_icon(self, p, kind, box, colour):
        """Значки кнопок: динамик с крестом, наушники, точка записи."""
        c = box.center()
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(colour, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if kind == "mute":
            body = QPainterPath()
            body.moveTo(c.x() - 7, c.y() - 2.5)
            body.lineTo(c.x() - 3.5, c.y() - 2.5)
            body.lineTo(c.x() + 1, c.y() - 6)
            body.lineTo(c.x() + 1, c.y() + 6)
            body.lineTo(c.x() - 3.5, c.y() + 2.5)
            body.lineTo(c.x() - 7, c.y() + 2.5)
            body.closeSubpath()
            p.drawPath(body)
            p.drawLine(QPointF(c.x() + 4, c.y() - 3), QPointF(c.x() + 8, c.y() + 3))
            p.drawLine(QPointF(c.x() + 8, c.y() - 3), QPointF(c.x() + 4, c.y() + 3))
        elif kind == "solo":
            p.drawArc(QRectF(c.x() - 7, c.y() - 7, 14, 14), 0, 180 * 16)
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(c.x() - 8.5, c.y() + .5, 4, 6.5), 1.6, 1.6)
            p.drawRoundedRect(QRectF(c.x() + 4.5, c.y() + .5, 4, 6.5), 1.6, 1.6)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.drawEllipse(c, 5, 5)
        p.restore()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["card"]))
        self.hits = []
        now = time.perf_counter()
        for k, (rect, t) in enumerate(self.strips() + [(self.master_rect(), None)]):
            self.paint_strip(p, rect, t, k, now)

    def paint_strip(self, p, rect, t, k, now):
        master = t is None
        project = self.page.project
        chosen = (not master) and self.page.track_index == k
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(rect, 18, 18)
        colour = QColor(T["ac"] if master else t["colour"])
        key = "master" if master else t["id"]
        self.hits.append((rect, t, "select", rect))
        # шапка: цветная метка, значок и имя
        p.setBrush(colour)
        p.drawRoundedRect(QRectF(rect.left() + 14, rect.top() + 10, rect.width() - 28, 4), 2, 2)
        badge = QRectF(rect.left() + 12, rect.top() + 22, 22, 22)
        glass_lens(p, badge, 11)
        p.setPen(QPen(colour, 1.8, Qt.SolidLine, Qt.RoundCap))
        for dx, h in ((-3.5, 3), (0, 7), (3.5, 4.5)):
            p.drawLine(QPointF(badge.center().x() + dx, badge.center().y() - h / 2),
                       QPointF(badge.center().x() + dx, badge.center().y() + h / 2))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11, True))
        name = "Мастер" if master else t["name"]
        p.drawText(QRectF(badge.right() + 6, rect.top() + 20, rect.width() - 52, 26), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(name, Qt.ElideRight, int(rect.width() - 52)))
        top = rect.top() + 54
        if not master:                                  # панорама
            pan = QRectF(rect.left() + 16, top, rect.width() - 32, 20)
            groove = QRectF(pan.left(), pan.center().y() - 3, pan.width(), 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(groove, 3, 3)
            p.setBrush(QColor(255, 255, 255, 40))
            p.drawRoundedRect(QRectF(groove.center().x() - 1, pan.top() + 3, 2, 14), 1, 1)
            at = groove.left() + 10 + (max(-1.0, min(1.0, t["pan"])) + 1) / 2 * (groove.width() - 20)
            glass_lens(p, QRectF(at - 10, pan.top() + 2, 20, 16), 8)
            self.hits.append((pan.adjusted(-6, -4, 6, 4), t, "pan", pan))
            top += 26
        bottom = rect.bottom() - (74 if master else 76)
        body = QRectF(rect.left(), top, rect.width(), bottom - top)
        groove = QRectF(rect.center().x() - 12, body.top() + 14, 16, body.height() - 28)
        volume = project.master_volume if master else t["volume"]
        # шкала дБ по ходу фейдера
        p.setFont(font(9, True))
        for mark in (12, 0, -6, -12, -24, -48):
            y = groove.bottom() - (mark + 48) / 60 * groove.height()
            p.setPen(QColor(T["fg"]) if mark == 0 else QColor(T["mu"]))
            p.drawText(QRectF(groove.left() - 40, y - 7, 26, 14), Qt.AlignRight | Qt.AlignVCenter,
                       ("0" if mark == 0 else f"{mark:+d}".replace("-", "−")))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(groove, 8, 8)
        y = groove.bottom() - (volume + 48) / 60 * groove.height()
        glass_lens(p, QRectF(groove.center().x() - 17, y - 11, 34, 22), 8)
        self.hits.append((groove.adjusted(-18, -14, 18, 14), t, "fader", groove))
        # стерео-измеритель
        state = self.levels.get(key)
        left = right = hold = 0.0
        lit = False
        if state:
            left, right, hold, lit = state["l"], state["r"], state["hold"], now - state["clip"] < 1.5
        meter_h = groove.height()
        for j, value in enumerate((left, right)):
            bar = QRectF(groove.right() + 10 + j * 9, groove.top(), 7, meter_h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(bar, 3.5, 3.5)
            fill = QLinearGradient(0, bar.bottom(), 0, bar.top())
            fill.setColorAt(0, QColor("#2F9E6E"))
            fill.setColorAt(.62, QColor("#2F9E6E"))
            fill.setColorAt(.84, QColor("#F2A13C"))
            fill.setColorAt(1, QColor("#E5484D"))
            high = meter_h * max(0.0, min(1.0, value))
            if high > 1:
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(bar.left(), bar.bottom() - high, bar.width(), high), 3.5, 3.5)
            if hold > .02:
                p.setBrush(QColor("#FFFFFF"))
                p.drawRoundedRect(QRectF(bar.left(), bar.bottom() - meter_h * min(1.0, hold) - 1, bar.width(), 2), 1, 1)
        led = QRectF(groove.right() + 10, groove.top() - 12, 16, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E5484D") if lit else QColor(T["card"]))
        p.drawRoundedRect(led, 2.5, 2.5)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(10, True))
        p.drawText(QRectF(rect.left(), bottom + 2, rect.width(), 16), Qt.AlignCenter,
                   f"{volume:+.1f} дБ".replace(".", ",").replace("-", "−"))
        if master:
            self.paint_loudness(p, rect, bottom + 20)
        else:
            cap = QRectF(rect.center().x() - 47, rect.bottom() - 50, 94, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(self.capsule())
            p.drawRoundedRect(cap, 12, 12)
            for j, (what, on_colour) in enumerate((("mute", "#9B9388"), ("solo", "#F2A13C"), ("arm", "#E5484D"))):
                box = QRectF(cap.left() + 3 + j * 30, cap.top() + 3, 28, 26)
                active = (self.page.armed == t["id"]) if what == "arm" else t[what]
                if active:
                    p.setBrush(QColor(on_colour))
                    p.setPen(Qt.NoPen)
                    p.drawRoundedRect(box, 9, 9)
                self.paint_icon(p, "rec" if what == "arm" else what, box,
                                QColor("#1C1A18" if what != "arm" else "#FFFFFF") if active else QColor(T["mu"]))
                self.hits.append((box, t, what, box))
        if chosen:
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 17, 17)

    def paint_loudness(self, p, rect, y):
        """У мастера: громкость в LUFS сейчас и по всему проекту (по последнему сведению)."""
        blocks = self.page.loud
        now = core_loud_now(blocks, self.page.playhead)
        if self._total[0] is not blocks:      # общая громкость считаем один раз на сведение
            self._total = (blocks, core_loud_total(blocks))
        total = self._total[1]
        p.setFont(font(9, True))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(rect.left(), y, rect.width(), 14), Qt.AlignCenter, "LUFS")
        p.setFont(font(15, True))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(rect.left(), y + 12, rect.width(), 22), Qt.AlignCenter,
                   "—" if now is None else f"{now:.1f}".replace(".", ",").replace("-", "−"))
        p.setFont(font(9, True))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(rect.left(), y + 34, rect.width(), 14), Qt.AlignCenter,
                   "всего " + ("—" if total is None else f"{total:.1f}".replace(".", ",").replace("-", "−")))

    def mousePressEvent(self, event):
        for rect, t, key, groove in self.hits:
            if not rect.contains(event.position()):
                continue
            if key == "select":
                if t is not None:
                    self.page.track_index = self.page.project.tracks.index(t)
                    self.page.refresh_inspector()
                self.update()
                return
            self.page.before_edit()
            if key in ("mute", "solo"):
                t[key] = not t[key]
                self.page.edited(record=False)
            elif key == "arm":
                self.page.armed = None if self.page.armed == t["id"] else t["id"]
                self.page.sync_transport()
            else:
                self.drag = (t, groove, key)
                self.slide(event.position())
            self.update()
            return

    def slide(self, pos):
        t, groove, kind = self.drag
        if kind == "pan":
            share = (pos.x() - groove.left() - 10) / max(1.0, groove.width() - 20)
            value = max(-1.0, min(1.0, share * 2 - 1))
            t["pan"] = 0.0 if abs(value) < .06 else round(value, 2)
        else:
            share = max(0.0, min(1.0, (groove.bottom() - pos.y()) / groove.height()))
            value = round(-48 + share * 60, 1)
            if t is None:
                self.page.project.master_volume = value
            else:
                t["volume"] = value
        self.page.live_change()
        self.update()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.slide(event.position())

    def mouseReleaseEvent(self, _):
        if self.drag:
            self.drag = None
            self.page.edited(record=False)

    def mouseDoubleClickEvent(self, event):
        for rect, t, key, _ in self.hits:
            if rect.contains(event.position()) and key in ("fader", "pan"):
                if key == "pan":
                    t["pan"] = 0.0
                elif t is None:
                    self.page.project.master_volume = 0.0
                else:
                    t["volume"] = 0.0
                self.page.edited()
                return


class EqGraph(QWidget):
    """Кривая эквалайзера: четыре точки (низы, середина, верха, воздух) тянутся вверх и вниз вместе с ползунками."""
    NAMES = {"low": "Низы", "mid": "Середина", "high": "Верха", "air": "Воздух"}

    def __init__(self, card, params):
        super().__init__(card)
        self.card, self.params, self.drag = card, params, None
        self.setFixedHeight(150)
        self.setMouseTracking(True)

    def values(self):
        return {key: self.card.fx.get("params", {}).get(key, 0.0) for _, _, key in __import__("lovi.audiolab.core",
                fromlist=["x"]).EQ_BANDS}

    def x_of(self, freq):
        return 12 + math.log(freq / 20) / math.log(1000) * (self.width() - 24)

    def y_of(self, gain):
        return self.height() / 2 - gain / 15 * (self.height() / 2 - 16)

    def paintEvent(self, _):
        from . import core
        p = painter(self)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(0, 0, w, h), 14, 14)
        p.setFont(font(9, False))
        for freq, label in ((100, "100"), (1000, "1к"), (10000, "10к")):
            x = self.x_of(freq)
            p.setPen(QPen(soft(T["fg"], 22), 1.5))
            p.drawLine(QPointF(x, 10), QPointF(x, h - 18))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(x - 20, h - 18, 40, 14), Qt.AlignCenter, label)
        p.setPen(QPen(soft(T["fg"], 48), 1.5))
        p.drawLine(QPointF(10, self.y_of(0)), QPointF(w - 10, self.y_of(0)))
        values = self.values()
        on = self.card.fx.get("on", True)
        curve = QPainterPath()
        for i in range(0, int(w - 24) + 1, 3):
            freq = 20 * 1000 ** (i / (w - 24))
            point = QPointF(12 + i, self.y_of(core.eq_response(values, freq)))
            curve.moveTo(point) if i == 0 else curve.lineTo(point)
        fill = QPainterPath(curve)
        fill.lineTo(QPointF(w - 12, self.y_of(0)))
        fill.lineTo(QPointF(12, self.y_of(0)))
        fill.closeSubpath()
        colour = QColor(T["ac"] if on else T["mu"])
        p.setPen(Qt.NoPen)
        p.setBrush(soft(colour, 36))
        p.drawPath(fill)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(colour, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(curve)
        for centre, _, key in core.EQ_BANDS:
            spot = QPointF(self.x_of(centre), self.y_of(values[key]))
            glass_lens(p, QRectF(spot.x() - 10, spot.y() - 10, 20, 20), 10)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.drawEllipse(spot, 3.5, 3.5)
        if self.drag:
            centre, _, key = self.drag
            p.setPen(QColor(T["fg"]))
            p.setFont(font(10, True))
            p.drawText(QRectF(0, 4, w, 16), Qt.AlignCenter,
                       f"{self.NAMES[key]} · {values[key]:+.1f} дБ".replace(".", ",").replace("-", "−"))

    def pick(self, pos):
        from . import core
        best = min(core.EQ_BANDS, key=lambda band: abs(self.x_of(band[0]) - pos.x()))
        return best if abs(self.x_of(best[0]) - pos.x()) < 34 else None

    def set_gain(self, key, pos):
        gain = round(max(-15.0, min(15.0, (self.height() / 2 - pos.y()) / (self.height() / 2 - 16) * 15)) * 2) / 2
        gain = 0.0 if abs(gain) < .3 else gain
        self.card.set(key, gain)
        slider = self.card.sliders.get(key)
        if slider is not None:
            slider.set_value(max(slider.low, min(slider.high, gain)))
        self.update()

    def mousePressEvent(self, event):
        band = self.pick(event.position())
        if band is not None:
            self.drag = band
            self.set_gain(band[2], event.position())

    def mouseMoveEvent(self, event):
        if self.drag:
            self.set_gain(self.drag[2], event.position())
        else:
            self.setCursor(Qt.OpenHandCursor if self.pick(event.position()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        if self.drag:
            self.drag = None
            self.card.page.edited(record=False)
            self.update()

    def mouseDoubleClickEvent(self, event):
        band = self.pick(event.position())
        if band is not None:
            self.set_gain(band[2], QPointF(event.position().x(), self.y_of(0)))
            self.card.page.edited(record=False)
