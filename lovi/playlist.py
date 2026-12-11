"""Экран плейлиста: стопка обложек в шапке и ролики сеткой кадров."""
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap)
from PySide6.QtWidgets import QAbstractScrollArea

from .depth import Poster
from .parts import font
from .widgets import T, animate

TILE, GAP = 108, 10   # высота плитки и просвет
LEAST_WIDE = 168      # уже этого плитку не делаем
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
    """Ролики сеткой. Рисуются только видимые ряды, поэтому тысяча роликов не тормозит."""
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
        top = index // self.columns() * (TILE + GAP)
        goal = max(0, min(bar.maximum(), top - self.viewport().height() // 2 + TILE // 2))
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

    def columns(self):
        return max(2, (self.viewport().width() - 6 + GAP) // (LEAST_WIDE + GAP))

    def cell(self, index):
        """Место плитки без учёта прокрутки."""
        columns = self.columns()
        wide = (self.viewport().width() - 6 - GAP * (columns - 1)) / columns
        row, column = divmod(index, columns)
        return QRectF(column * (wide + GAP), row * (TILE + GAP), wide, TILE)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        bar = self.verticalScrollBar()
        bar.setPageStep(self.viewport().height())
        lines = -(-len(self.rows) // self.columns())
        bar.setRange(0, max(0, lines * (TILE + GAP) - GAP - self.viewport().height()))

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    def index_at(self, x, y):
        spot = QPointF(x, y + self.verticalScrollBar().value())
        line = int(spot.y() // (TILE + GAP)) * self.columns()
        for index in range(line, min(line + self.columns(), len(self.rows))):
            if index >= 0 and self.cell(index).contains(spot):
                return index
        return -1

    def mouseMoveEvent(self, event):
        index = self.index_at(event.position().x(), event.position().y())
        if index != self.hover:
            self.hover = index
            self.viewport().update()

    def leaveEvent(self, event):
        self.hover = -1
        self.viewport().update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.keyed = False
            index = self.index_at(event.position().x(), event.position().y())
            if index >= 0:
                self.cursor_row = index
                self.toggle(index)

    def keyPressEvent(self, event):
        key = event.key()
        steps = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self.columns(),
                 Qt.Key_Down: self.columns()}
        if key in steps:
            self.cursor_row = max(0, min(len(self.rows) - 1, self.cursor_row + steps[key]))
            self.keyed = True
            bar, top = self.verticalScrollBar(), int(self.cell(self.cursor_row).y())
            bar.setValue(min(top, max(bar.value(), top + TILE - self.viewport().height())))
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
        columns = self.columns()
        first = offset // (TILE + GAP) * columns
        last = min(len(self.rows), ((offset + height) // (TILE + GAP) + 1) * columns)
        wanted = []
        if not self.rows:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(13, False))
            p.drawText(self.viewport().rect(), Qt.AlignCenter, self.empty)
        for index in range(first, min(len(self.rows), last + columns)):
            row = self.rows[index]
            if not row.asked and row.item["thumb"]:
                row.asked = True
                wanted.append((row, row.item["thumb"]))
        if wanted:
            self.want(wanted)
        for index in range(first, last):
            # плитки всплывают одна за другой
            k = min(max(self.shown * 2.2 - (index - first) * .09, 0.0), 1.0)
            k = 1 - (1 - k) ** 3
            p.save()
            p.translate(0, 16 * (1 - k) - offset)
            self.paint_tile(p, index, k)
            p.restore()

    def paint_tile(self, p, index, alpha):
        row = self.rows[index]
        item = row.item
        state, part = self.marks.get(item["n"], (None, 0.0))
        box = self.cell(index).adjusted(1, 1, -1, -1)
        lift = 2 if index == self.hover and not self.locked and not item["dead"] else 0
        box.translate(0, -lift)
        p.setOpacity(alpha * (.35 if item["dead"] else 1.0 if row.on else .72))
        cover(p, box, row.pix if row.on else row.gray, 16)
        shape = QPainterPath()
        shape.addRoundedRect(box, 16, 16)
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        shade = QLinearGradient(0, box.center().y(), 0, box.bottom())
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 190))
        p.fillRect(box, shade)
        if state == "run":  # ещё не скачанная часть под матовым стеклом
            edge = box.x() + box.width() * part
            p.fillRect(QRectF(edge, box.y(), box.right() - edge, box.height()),
                       QColor(255, 255, 255, 105))
            p.fillRect(QRectF(edge, box.y(), 2, box.height()), QColor(255, 255, 255, 220))
        p.restore()
        if row.on and not item["dead"]:
            p.setPen(QPen(QColor(T["ok" if state == "ok" else "bad" if state == "fail" else "ac"]), 2.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 16, 16)
        if self.keyed and self.hasFocus() and index == self.cursor_row:
            p.setPen(QPen(QColor(T["fg"]), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(3, 3, -3, -3), 13, 13)
        if not item["dead"]:
            spot = QRectF(box.right() - 30, box.y() + 8, 21, 21)
            p.setPen(QPen(QColor("#FFFFFF"), 1.8))
            p.setBrush(QColor(T["ac"]) if row.on else QColor(0, 0, 0, 90))
            p.drawEllipse(spot)
            if row.on:
                p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                tick = QPainterPath(QPointF(spot.x() + 5.8, spot.y() + 11))
                tick.lineTo(spot.x() + 9, spot.y() + 14)
                tick.lineTo(spot.x() + 15.4, spot.y() + 7.6)
                p.setBrush(Qt.NoBrush)
                p.drawPath(tick)
        if item["dead"]:
            note = item["note"]
        elif state == "run":
            note = f"качаю {part * 100:.0f}%"
        elif state == "ok":
            note = "готово"
        elif state == "fail":
            note = "не скачалось"
        else:
            note = clock(item["duration"]) if item["duration"] else ""
        room = box.width() - 20
        name = font(12)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(name)
        p.drawText(QRectF(box.x() + 10, box.bottom() - 37, room, 17), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(name).elidedText(item["title"], Qt.ElideRight, room))
        p.setFont(font(10, False))
        p.setPen(QColor(255, 255, 255, 200))
        p.drawText(QRectF(box.x() + 10, box.bottom() - 21, room, 15), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{item['n']} · {note}" if note else str(item["n"]))


class Deck(Poster):
    """Стопка обложек: спереди текущий ролик, сзади следующие."""

    def __init__(self):
        super().__init__(16 / 9)
        self.setFixedSize(118, 84)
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
        width, height = self.width(), self.height() - 22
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
            p.translate(width / 2, 20 + height / 2 - depth * 6 + 30 * (1 - move))
            p.rotate((0, -3, 3, -5)[depth] * move)
            p.scale(1 - depth * .06, 1 - depth * .06)
            card = QRectF(-width / 2 + 5, -height / 2, width - 10, height)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawRoundedRect(card.translated(0, 4), 12, 12)
            cover(p, card, pix, 12)
            p.restore()
