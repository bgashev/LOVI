"""Экран плейлиста «Колода»: стопка обложек, список роликов и лежачая колба качества."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import QAbstractScrollArea, QSizePolicy

from .depth import Gauge, Poster
from .parts import font
from .widgets import T, animate

ROW = 64
# примерный вес секунды в байтах: в списке плейлиста точных размеров нет
RATES = {"best": 800e3, "1080": 500e3, "720": 270e3, "480": 140e3, "mp3": 30e3, "m4a": 16e3,
         "orig": 17e3, "flac": 112e3, "wav": 192e3}
VIDEO = [("best", "Максимум"), ("1080", "1080p"), ("720", "720p"), ("480", "480p")]
AUDIO = [("mp3", "MP3"), ("m4a", "M4A"), ("orig", "Ориг."), ("flac", "FLAC"),
         ("wav", "WAV")]


def plural(count, one="ролик", few="ролика", many="роликов"):
    if count % 10 == 1 and count % 100 != 11:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many


def clock(seconds):
    hours, rest = divmod(int(seconds), 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def weight(quality, seconds):
    name, _, rate = quality.partition("-")
    per_second = int(rate) * 125 if rate.isdigit() else RATES.get(name, 0)
    value = per_second * seconds / 1048576
    if not value:
        return ""
    if value >= 1000:
        return f"≈ {value / 1024:.1f} ГБ".replace(".", ",")
    return f"≈ {max(1, round(value))} МБ"


def cover(p, rect, pix, radius):
    """Картинка заполняет скруглённый прямоугольник, лишнее обрезается."""
    shape = QPainterPath()
    shape.addRoundedRect(rect, radius, radius)
    p.save()
    p.setClipPath(shape, Qt.IntersectClip)
    p.fillPath(shape, QColor(T["soft"]))
    if pix is not None and not pix.isNull():
        scale = max(rect.width() / pix.width(), rect.height() / pix.height())
        wide, high = rect.width() / scale, rect.height() / scale
        source = QRectF((pix.width() - wide) / 2, (pix.height() - high) / 2, wide, high)
        p.drawPixmap(rect, pix, source)
    p.restore()


class Row:
    """Один ролик списка. Картинка приходит тем же путём, что и остальные превью."""

    def __init__(self, item, owner, on=True):
        self.item, self.owner = item, owner
        self.pix, self.gray = QPixmap(), QPixmap()
        self.on = on and not item["dead"]
        self.asked = False

    def load(self, data):
        pix = QPixmap()
        if data and pix.loadFromData(data):
            self.pix = pix.scaled(246, 138, Qt.KeepAspectRatioByExpanding,
                                  Qt.SmoothTransformation)
            self.gray = QPixmap.fromImage(
                self.pix.toImage().convertToFormat(QImage.Format_Grayscale8))
            self.owner.viewport().update()
            self.owner.arrived.emit()


class VideoList(QAbstractScrollArea):
    """Список роликов. Рисуются только видимые строки, поэтому тысяча роликов не тормозит."""
    toggled = Signal()
    arrived = Signal()  # пришла очередная картинка

    def __init__(self, items, want, on=True, empty=""):
        super().__init__()
        self.rows = [Row(item, self, on) for item in items]
        self.empty = empty  # что написать, если роликов нет
        self.want = want  # want([(строка, ссылка)]): загрузить картинки
        self.marks, self.locked = {}, False
        self.hover, self.cursor_row, self.keyed = -1, 0, False
        self.shown, self.followed = 1.0, None
        self.anim = self.scroll_anim = None
        self.setFrameShape(QAbstractScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QAbstractScrollArea { background: transparent; }")
        self.viewport().setAutoFillBackground(False)
        self.viewport().setMouseTracking(True)
        self.viewport().setCursor(Qt.PointingHandCursor)
        self.verticalScrollBar().setSingleStep(22)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Ролики плейлиста")

    def chosen(self):
        return [row.item for row in self.rows if row.on]

    def live(self):
        return [row for row in self.rows if not row.item["dead"]]

    def set_all(self, on):
        for row in self.live():
            row.on = on
        self.viewport().update()
        self.toggled.emit()

    def toggle(self, index):
        if self.locked or not 0 <= index < len(self.rows) or self.rows[index].item["dead"]:
            return
        self.rows[index].on = not self.rows[index].on
        self.viewport().update()
        self.toggled.emit()

    def show_marks(self, marks, locked):
        """marks: номер ролика -> (run|ok|fail, доля)."""
        self.marks, self.locked = dict(marks), locked
        self.viewport().setCursor(Qt.ArrowCursor if locked else Qt.PointingHandCursor)
        self.viewport().update()

    def follow(self, number):
        """Держит на виду ролик, который сейчас качается."""
        if number == self.followed:
            return
        self.followed = number
        index = next((i for i, r in enumerate(self.rows) if r.item["n"] == number), None)
        if index is None:
            return
        bar = self.verticalScrollBar()
        goal = max(0, min(bar.maximum(), index * ROW - self.viewport().height() // 2 + ROW))
        if self.scroll_anim:
            try:
                self.scroll_anim.stop()
            except RuntimeError:
                pass
        self.scroll_anim = animate(self, bar.value(), goal, 450, lambda v: bar.setValue(int(v)))

    def showEvent(self, event):
        super().showEvent(event)
        if self.anim:
            self.anim.stop()
        self.shown = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(900)
        self.anim.valueChanged.connect(self._appear)
        self.anim.start()

    def _appear(self, value):
        self.shown = value
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        bar = self.verticalScrollBar()
        bar.setPageStep(self.viewport().height())
        bar.setRange(0, max(0, len(self.rows) * ROW - self.viewport().height()))

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    def index_at(self, y):
        index = int((y + self.verticalScrollBar().value()) // ROW)
        return index if 0 <= index < len(self.rows) else -1

    def mouseMoveEvent(self, event):
        index = self.index_at(event.position().y())
        if index != self.hover:
            self.hover = index
            self.viewport().update()

    def leaveEvent(self, event):
        self.hover = -1
        self.viewport().update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.keyed = False
            index = self.index_at(event.position().y())
            if index >= 0:
                self.cursor_row = index
                self.toggle(index)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Up, Qt.Key_Down):
            step = -1 if key == Qt.Key_Up else 1
            self.cursor_row = max(0, min(len(self.rows) - 1, self.cursor_row + step))
            self.keyed = True
            bar, top = self.verticalScrollBar(), self.cursor_row * ROW
            bar.setValue(min(top, max(bar.value(), top + ROW - self.viewport().height())))
            self.viewport().update()
        elif key == Qt.Key_Space:
            self.toggle(self.cursor_row)
        else:
            event.ignore()

    def paintEvent(self, _):
        p = QPainter(self.viewport())
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform
                         | QPainter.TextAntialiasing)
        offset, height = self.verticalScrollBar().value(), self.viewport().height()
        wide = self.viewport().width() - 6
        first = offset // ROW
        last = min(len(self.rows), (offset + height) // ROW + 1)
        wanted = []
        if not self.rows:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(13, False))
            p.drawText(self.viewport().rect(), Qt.AlignCenter, self.empty)
        for index in range(first, min(len(self.rows), last + 4)):
            row = self.rows[index]
            if not row.asked and row.item["thumb"]:
                row.asked = True
                wanted.append((row, row.item["thumb"]))
        if wanted:
            self.want(wanted)
        for index in range(first, last):
            # строки въезжают одна за другой
            k = min(max(self.shown * 2.2 - (index - first) * .12, 0.0), 1.0)
            k = 1 - (1 - k) ** 3
            p.save()
            p.translate(0, index * ROW - offset + 16 * (1 - k))
            self.paint_row(p, index, wide, k)
            p.restore()

    def paint_row(self, p, index, wide, alpha):
        row = self.rows[index]
        item = row.item
        state, part = self.marks.get(item["n"], (None, 0.0))
        dim = .35 if item["dead"] else (1.0 if row.on else .5)
        box = QRectF(1, 2, wide - 2, ROW - 4)
        p.setPen(Qt.NoPen)
        if index == self.hover and not self.locked and not item["dead"]:
            p.setOpacity(alpha)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 16, 16)
        if state in ("run", "ok"):  # строка наполняется цветом
            tone = QColor(T["ac"])
            tone.setAlphaF(.18)
            shape = QPainterPath()
            shape.addRoundedRect(box.adjusted(0, 1, 0, -1), 14, 14)
            p.save()
            p.setClipPath(shape, Qt.IntersectClip)
            p.setOpacity(alpha)
            p.fillRect(QRectF(box.x(), box.y(),
                              box.width() * (1 if state == "ok" else part), box.height()), tone)
            p.restore()
        if self.keyed and self.hasFocus() and index == self.cursor_row:
            p.setPen(QPen(QColor(T["ac"]), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 16, 16)
        p.setOpacity(alpha * dim)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QRectF(4, 0, 32, ROW), Qt.AlignRight | Qt.AlignVCenter, str(item["n"]))
        if not item["dead"]:
            spot = QRectF(48, ROW / 2 - 10, 20, 20)
            if row.on:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawEllipse(spot.adjusted(-.8, -.8, .8, .8))
                p.setPen(QPen(QColor(T["on"]), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                tick = QPainterPath(QPointF(spot.x() + 5.5, spot.y() + 10.5))
                tick.lineTo(spot.x() + 8.8, spot.y() + 13.6)
                tick.lineTo(spot.x() + 14.8, spot.y() + 7.2)
                p.setBrush(Qt.NoBrush)
                p.drawPath(tick)
            else:
                p.setPen(QPen(QColor(T["mu"]), 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(spot)
        cover(p, QRectF(80, ROW / 2 - 23, 82, 46), row.pix if row.on else row.gray, 9)
        left, room = 174, max(40, wide - 186)
        name, small = font(13), font(12, False)
        p.setPen(QColor(T["fg"]))
        p.setFont(name)
        title = item["title"]
        p.drawText(QRectF(left, 12, room, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(name).elidedText(title, Qt.ElideRight, room))
        if item["dead"]:
            note, tone = item["note"], "mu"
        elif state == "run":
            note, tone = f"качаю {part * 100:.0f}%", "fg"
        elif state == "ok":
            note, tone = "готово", "ok"
        elif state == "fail":
            note, tone = "не скачалось", "bad"
        else:
            note, tone = clock(item["duration"]) if item["duration"] else "", "mu"
        p.setFont(small)
        p.setPen(QColor(T[tone]))
        p.drawText(QRectF(left, 32, room, 18), Qt.AlignLeft | Qt.AlignVCenter, note)


class Deck(Poster):
    """Стопка обложек: спереди текущий ролик, сзади следующие."""

    def __init__(self):
        super().__init__(16 / 9)
        self.setMinimumHeight(150)
        self.setMaximumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.behind, self.front = [], None  # строки списка: задние карты и качаемый ролик
        self.born = time.monotonic()
        self.anim = None

    def showEvent(self, event):
        super().showEvent(event)
        if self.anim:
            self.anim.stop()
        self.born = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(950)
        self.anim.valueChanged.connect(self._appear)
        self.anim.start()

    def _appear(self, value):
        self.born = value
        self.update()

    def set_front(self, row):
        if row is not self.front:
            self.front = row
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        width, height = self.width(), self.height() - 28
        born = self.born if self.anim else 1.0
        curve = QEasingCurve(QEasingCurve.OutBack)
        for depth in (3, 2, 1, 0):
            if depth and depth > len(self.behind):
                continue
            k = min(max(born * 1.9 - (3 - depth) * .25, 0.0), 1.0)
            move = curve.valueForProgress(k)
            if depth:
                pix = self.behind[depth - 1].pix
            else:
                pix = self.front.pix if self.front and not self.front.pix.isNull() else self.pix
            p.save()
            p.setOpacity(min(k * 1.6, 1.0) * (1 - depth * .2))
            p.translate(width / 2, 26 + height / 2 - depth * 13 + 55 * (1 - move))
            p.rotate((0, -3, 3, -5)[depth] * move)
            p.scale(1 - depth * .06, 1 - depth * .06)
            card = QRectF(-width / 2 + 3, -height / 2, width - 6, height)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawRoundedRect(card.translated(0, 6), 18, 18)
            cover(p, card, pix, 18)
            p.restore()


class Flask(Gauge):
    """Колба на боку: чем правее налито, тем выше качество."""
    WIDE, HIGH = 300, 68

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.WIDE, self.HIGH)

    def target(self):
        count = len(self.names)
        if self.index == 0 or not count:
            return .985
        return (10 + (count - self.index) * (self.WIDE - 20) / count) / self.WIDE

    def _at(self, event):
        count = len(self.names)
        if count:
            spot = int(event.position().x() / self.width() * count)
            self.pick(count - 1 - max(0, min(count - 1, spot)))

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.pick(self.index + (-1 if delta > 0 else 1))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.pick(self.index + (1 if event.key() == Qt.Key_Left else -1))
        else:
            event.ignore()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        tube = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(tube, self.HIGH / 2, self.HIGH / 2)
        p.fillPath(shape, QColor(T["card"]))
        t = time.monotonic()
        edge = tube.width() * self.level

        def wave(shift, lead):
            path = QPainterPath(QPointF(0, 0))
            for step in range(0, 18):
                y = step * 4
                path.lineTo(edge + lead + math.sin(y * .13 + t * 3 + shift) * 4.5, y)
            path.lineTo(0, self.HIGH)
            path.closeSubpath()
            return path

        def words(ink=None):
            count = len(self.names)
            for i, name in enumerate(self.names):
                on = i == self.index
                span = (self.WIDE - 20) / count
                box = QRectF(6 + (count - 1 - i) * span - 4, 0, span + 8, self.HIGH)
                size = self.sizes[i].removeprefix("≈ ") if i < len(self.sizes) else ""
                p.setFont(font((13 if on else 12) - (count > 3), on))
                p.setPen(QColor(ink or T["fg" if on else "mu"]))
                p.drawText(box.adjusted(0, 14 if size else 0, 0, -32 if size else 0),
                           Qt.AlignCenter, name)
                if size:
                    p.setFont(font(11, False))
                    p.setPen(QColor(ink or T["mu"]))
                    p.drawText(box.adjusted(0, 34, 0, -14), Qt.AlignCenter, size)

        p.save()
        p.setClipPath(shape)
        words()
        color = QColor(T["ok" if self.done else "ac"])
        faded = QColor(color)
        faded.setAlpha(110)
        p.fillPath(wave(2.1, 6), faded)
        front = wave(0.0, 0)
        p.fillPath(front, color)
        p.setClipPath(front, Qt.IntersectClip)
        words(T["on"])
        p.restore()
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["fg"]), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
