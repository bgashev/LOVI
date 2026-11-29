"""Субтитры «Лист»: языки, вкладки форматов и лист, который превращается в будущий файл."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath,
                           QTextLayout, QTextOption)
from PySide6.QtWidgets import QHBoxLayout, QMenu, QSizePolicy, QVBoxLayout, QWidget

from . import subs
from .parts import font
from .smart import Chips, halt
from .widgets import T, animate, round_menu

TAB = 36
DARK = (QColor("#0A0908"), QColor("#E9E4DB"))
LIGHT = (QColor("#FFFDF6"), QColor("#1D1B18"))
SHOWN = 80  # реплик на листе: это предпросмотр, в файл идут все


def blend(a, b, t):
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))


def mono(size):
    item = font(size, False)
    item.setFamilies(["Cascadia Mono", "Consolas", "Menlo", "DejaVu Sans Mono"])
    return item


def wrap(text, face, width):
    """Строки текста, уложенные по ширине."""
    lines = []
    for part in text.split("\n"):
        layout = QTextLayout(part, face)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            lines.append(part[line.textStart():line.textStart() + line.textLength()].rstrip())
        layout.endLayout()
    return lines


class Paper(QWidget):
    """Вкладки форматов, сросшиеся с листом."""
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(200)
        self.setMaximumHeight(340)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("Формат субтитров")
        self.index, self.hover = 0, -1
        self.title, self.cues, self.pix = "", None, None
        self.tab_x = self.wide = None
        self.tab_w = self.tone = 0.0
        self.enter, self.scroll, self.limit = 1.0, 0.0, 0.0
        self.since = time.monotonic()
        self.move_anim = self.enter_anim = None
        self.blocks, self.made = [], None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    # --- состояние ------------------------------------------------------
    def kind(self):
        return subs.FORMATS[self.index][0]

    def goal(self):
        wide = min(440 if self.kind() == "in" else 400, self.width())
        x, spots = (self.width() - wide) / 2 + 42, []
        metrics = QFontMetricsF(font(12))
        words = [metrics.horizontalAdvance(name) for _, name in subs.FORMATS]
        # плечи крайних вкладок не должны заезжать на скругления листа
        pad = max(14.0, min(32.0, (wide - 94 - sum(words)) / len(words)))
        for word in words:
            size = word + pad
            spots.append((x, size))
            x += size + 4
        return wide, spots

    def set_format(self, kind):
        index = [k for k, _ in subs.FORMATS].index(kind)
        if index == self.index and self.wide:
            return
        self.index = index
        self.settle(True)
        self.restart()

    def settle(self, smooth):
        wide, spots = self.goal()
        x, size = spots[self.index]
        tone = float(self.kind() in ("txt", "in"))
        halt(self.move_anim)
        if not smooth or self.tab_x is None:
            self.wide, self.tab_x, self.tab_w, self.tone = wide, x, size, tone
            return self.update()
        start = (self.wide, self.tab_x, self.tab_w, self.tone)

        def step(t):
            self.wide, self.tab_x, self.tab_w, self.tone = (
                a + (b - a) * t for a, b in zip(start, (wide, x, size, tone)))
            self.tone = max(0.0, min(1.0, self.tone))
            self.update()

        self.move_anim = animate(self, 0.0, 1.0, 520, step)

    def set_text(self, title, cues):
        """cues: None — ещё грузится, пустой список — показать нечего."""
        self.title, self.cues, self.made = title, cues, None
        self.restart()

    def restart(self):
        """Лист слегка подпрыгивает, строки печатаются заново."""
        self.scroll, self.since, self.made = 0.0, time.monotonic(), None
        halt(self.enter_anim)
        self.enter_anim = animate(self, 0.0, 1.0, 480, self._enter, QEasingCurve.OutBack)
        self.timer.start(30)

    def _enter(self, value):
        self.enter = value
        self.update()

    def tick(self):
        busy = self.cues is None or self.kind() == "in" or time.monotonic() - self.since < 1.6
        if not busy or not self.isVisible():
            self.timer.stop()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.restart()

    def resizeEvent(self, _):
        self.made = None
        self.settle(False)

    # --- управление ---------------------------------------------------
    def tab_at(self, pos):
        if pos.y() <= TAB:
            for i, (x, size) in enumerate(self.goal()[1]):
                if x <= pos.x() <= x + size:
                    return i
        return -1

    def mousePressEvent(self, event):
        i = self.tab_at(event.position())
        if i >= 0 and i != self.index:
            self.picked.emit(subs.FORMATS[i][0])

    def mouseMoveEvent(self, event):
        i = self.tab_at(event.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step and 0 <= self.index + step < len(subs.FORMATS):
            self.picked.emit(subs.FORMATS[self.index + step][0])
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.roll(-40 if event.key() == Qt.Key_Up else 40)
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        self.roll(-event.angleDelta().y() / 2)

    def roll(self, delta):
        self.scroll = max(0.0, min(self.limit, self.scroll + delta))
        self.update()

    # --- рисование ------------------------------------------------------
    def layout_text(self, width):
        """[(высота, [(шрифт, акцент?, строка, высота строки)])] — один раз на формат."""
        kind = self.kind()
        if self.made == (kind, width):
            return self.blocks
        code = kind in ("srt", "vtt")
        face = mono(13) if code else font(15, False)
        small = mono(11)
        self.blocks = []
        for n, (start, end, text) in enumerate((self.cues or [])[:SHOWN], 1):
            rows = []
            if code:
                if kind == "srt":
                    rows.append((small, True, str(n), 14))
                comma = kind == "srt"
                rows.append((small, True,
                             f"{subs.stamp(start, comma)} --> {subs.stamp(end, comma)}", 15))
            else:
                text = " ".join(text.split("\n"))
            rows += [(face, False, line, 19 if code else 23) for line in wrap(text, face, width)]
            self.blocks.append((sum(r[3] for r in rows) + (10 if code else 6), rows))
        self.made = (kind, width)
        return self.blocks

    def paintEvent(self, _):
        if self.tab_x is None:
            self.settle(False)
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        paper = blend(DARK[0], LIGHT[0], self.tone)
        ink = blend(DARK[1], LIGHT[1], self.tone)
        left = (self.width() - self.wide) / 2
        drop = 22 * (1 - self.enter)
        sheet = QRectF(left, TAB, self.wide, self.height() - TAB - 1)

        # вкладка и лист — одна фигура: плечи вкладки плавно переходят в край листа
        x, w = self.tab_x, self.tab_w
        tab = QPainterPath(QPointF(x - 14, TAB + 1))
        tab.lineTo(x - 14, TAB)
        tab.cubicTo(x - 6, TAB, x, TAB - 6, x, TAB - 14)
        tab.lineTo(x, 15)
        tab.quadTo(x, 1, x + 15, 1)
        tab.lineTo(x + w - 15, 1)
        tab.quadTo(x + w, 1, x + w, 15)
        tab.lineTo(x + w, TAB - 14)
        tab.cubicTo(x + w, TAB - 6, x + w + 6, TAB, x + w + 14, TAB)
        tab.lineTo(x + w + 14, TAB + 1)
        tab.closeSubpath()
        body = QPainterPath()
        body.addRoundedRect(sheet, 26, 26)
        p.fillPath(body, paper)
        p.fillPath(tab, paper)
        p.setFont(font(12))
        over = LIGHT[1] if paper.lightnessF() > .45 else DARK[1]
        for i, (spot, size) in enumerate(self.goal()[1]):
            place = QRectF(spot, 1, size, TAB - 2)
            outside = QPainterPath()
            outside.addRect(place)
            # одно слово двумя красками: на вкладке всегда контрастное, пока она едет
            for clip, color in ((outside.subtracted(tab), QColor(T["fg" if i == self.hover else "mu"])),
                                (tab, over)):
                p.save()
                p.setClipPath(clip)
                p.setPen(color)
                p.drawText(place, Qt.AlignCenter, subs.FORMATS[i][1])
                p.restore()

        p.save()
        p.setClipPath(body)
        p.translate(0, drop)
        p.setOpacity(max(0.0, min(1.0, .35 + .65 * self.enter)))
        if self.kind() == "in":
            self.paint_film(p, sheet.adjusted(14, 14, -14, -14))
        else:
            self.paint_text(p, sheet, paper, ink)
        p.restore()

    def paint_text(self, p, sheet, paper, ink):
        inner = sheet.adjusted(28, 16, -28, 0)
        p.setFont(font(11))
        faded = QColor(ink)
        faded.setAlpha(130)
        p.setPen(faded)
        p.drawText(QRectF(inner.x(), inner.y(), inner.width(), 16), Qt.AlignLeft,
                   "WEBVTT" if self.kind() == "vtt" else self.title.upper())
        p.drawText(QRectF(inner.x(), inner.y(), inner.width(), 16), Qt.AlignRight,
                   "." + self.kind())
        area = QRectF(inner.x(), inner.y() + 28, inner.width(), sheet.bottom() - inner.y() - 28)
        if self.cues is None:  # пока грузится, по строкам бежит блик
            t = time.monotonic()
            p.setPen(Qt.NoPen)
            for i, part in enumerate((.9, .65, .8, .5, .85, .7, .6)):
                color = QColor(ink)
                color.setAlpha(int(28 + 34 * (.5 + .5 * math.sin(t * 5 - i * .6))))
                p.setBrush(color)
                p.drawRoundedRect(QRectF(area.x(), area.y() + i * 28, area.width() * part, 12), 6, 6)
            return
        if not self.cues:
            p.setPen(faded)
            p.setFont(font(13, False))
            p.drawText(area.adjusted(0, 0, 0, -30), Qt.AlignCenter | Qt.TextWordWrap,
                       "Показать текст не получилось.\nСкачать всё равно можно.")
            return
        blocks = self.layout_text(area.width())
        self.limit = max(0.0, sum(b[0] for b in blocks) - area.height() + 40)
        age = time.monotonic() - self.since
        typed = self.kind() in ("srt", "vtt")
        y = area.y() - self.scroll
        p.setClipRect(area, Qt.IntersectClip)
        for i, (high, rows) in enumerate(blocks):
            if y > area.bottom():
                break
            if y + high >= area.y():
                k = max(0.0, min(1.0, (age - min(i, 10) * .09) / .55))
                k = 1 - (1 - k) ** 3
                p.save()
                if typed:  # печатается слева направо
                    p.setClipRect(QRectF(area.x(), y, area.width() * k, high), Qt.IntersectClip)
                else:  # проявляется, всплывая
                    p.setOpacity(p.opacity() * k)
                    p.translate(0, 8 * (1 - k))
                row = y
                for face, accent, text, size in rows:
                    p.setFont(face)
                    p.setPen(QColor(T["ac"]) if accent else ink)
                    p.drawText(QPointF(area.x(), row + QFontMetricsF(face).ascent()), text)
                    row += size
                p.restore()
            y += high
        fade = QLinearGradient(0, area.bottom() - 56, 0, area.bottom())
        clear = QColor(paper)
        clear.setAlpha(0)
        fade.setColorAt(0, clear)
        fade.setColorAt(1, paper)
        if self.scroll < self.limit - 1:
            p.fillRect(QRectF(sheet.x(), area.bottom() - 56, sheet.width(), 57), fade)

    def paint_film(self, p, rect):
        shape = QPainterPath()
        shape.addRoundedRect(rect, 16, 16)
        p.setClipPath(shape, Qt.IntersectClip)
        p.fillRect(rect, QColor("#241d1a"))
        if self.pix is not None and not self.pix.isNull():
            scale = max(rect.width() / self.pix.width(), rect.height() / self.pix.height())
            w, h = rect.width() / scale, rect.height() / scale
            p.drawPixmap(rect, self.pix, QRectF((self.pix.width() - w) / 2,
                                                (self.pix.height() - h) / 2, w, h))
        if not self.cues:
            return
        age = time.monotonic() - self.since
        text = self.cues[int(age / 2.2) % min(len(self.cues), SHOWN)][2]
        face = font(14)
        lines = wrap(text, face, rect.width() - 60)[:3]
        metrics = QFontMetricsF(face)
        wide = max(metrics.horizontalAdvance(x) for x in lines) + 26 if lines else 0
        high = len(lines) * 20 + 12
        k = min(1.0, (age % 2.2) / .35)
        box = QRectF(rect.center().x() - wide / 2, rect.bottom() - high - 18 + 8 * (1 - k),
                     wide, high)
        p.setOpacity(p.opacity() * k)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 200))
        p.drawRoundedRect(box, 9, 9)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(face)
        for i, line in enumerate(lines):
            p.drawText(QRectF(box.x(), box.y() + 6 + i * 20, box.width(), 20), Qt.AlignCenter, line)


class Sheet(QWidget):
    """Всё вместе: капсула языков и лист."""
    language = Signal(str)  # код дорожки
    format = Signal(str)
    INLINE = 5

    def __init__(self, tracks):
        super().__init__()
        self.tracks, self.code = tracks, tracks[0]["code"]
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        box.addStretch()
        self.languages = Chips("fg", "bg")
        self.languages.picked.connect(self.chosen)
        box.addWidget(self.languages, 0, Qt.AlignHCenter)
        self.paper = Paper()
        self.paper.picked.connect(self.format)
        box.addWidget(self.paper, 20)
        box.addStretch()

    def track(self):
        return next(t for t in self.tracks if t["code"] == self.code)

    def set_language(self, code):
        self.code = code
        visible = self.tracks[:self.INLINE]
        if len(self.tracks) > self.INLINE and self.track() not in visible:
            visible = visible[:-1] + [self.track()]
        options = [(t["code"], t["code"].split("-")[0].upper()) for t in visible]
        if len(self.tracks) > len(visible):
            options.append(("", "Ещё"))
        self.languages.set(options, code)
        track = self.track()
        self.languages.setToolTip(f"{track['name']} · {track['kind']}")

    def chosen(self, code):
        if code:
            return self.language.emit(code)
        menu = round_menu(QMenu(self))
        for track in self.tracks:
            item = menu.addAction(f"{track['name']} · {track['kind']}")
            item.setData(track["code"])
        picked = menu.exec(self.languages.mapToGlobal(self.languages.rect().bottomRight()))
        if picked:
            self.language.emit(picked.data())
