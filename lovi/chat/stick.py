"""Стикер на экране: наклеивание «Прокатка», панель наборов и подсказки по эмодзи."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QWidget

from ..studio import text
from .draw import square
from .draw import icon
from ..toolparts import painter
from ..widgets import T
from . import emoji, stickers

SIDE = 150          # стикер в переписке
PLAY = 1.35         # сколько длится наклеивание
CELL = 68


def _inout(v):
    v = max(0.0, min(1.0, v))
    return 4 * v ** 3 if v < .5 else 1 - (-2 * v + 2) ** 3 / 2


def _half(c, n, line, sign):
    """Полуплоскость по одну сторону линии сгиба."""
    mx, my, tx, ty, far = c.x() + n[0] * line, c.y() + n[1] * line, -n[1], n[0], 600
    path = QPainterPath(QPointF(mx + tx * far, my + ty * far))
    path.lineTo(mx - tx * far, my - ty * far)
    path.lineTo(mx - tx * far + n[0] * far * sign, my - ty * far + n[1] * far * sign)
    path.lineTo(mx + tx * far + n[0] * far * sign, my + ty * far + n[1] * far * sign)
    path.closeSubpath()
    return path


def _sheet(side, ratio):
    image = QImage(int(side * ratio), int(side * ratio), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.transparent)
    return image


def paint(p, sid, box, since, clock):
    """Нарисовать стикер в box. since — секунд с появления (None — давно висит), clock — общие часы анимации."""
    ratio = p.device().devicePixelRatioF()
    t = clock if since is None else since
    art = stickers.frame(sid, int(t * stickers.FPS), int(round(box.width() * ratio)))
    if since is None or since >= PLAY:
        return p.drawImage(box, art)
    fly = 1 - (1 - min(1.0, since / .24)) ** 3
    roll = _inout((since - .24) / .6)
    scale, turn, lift = 1 + .2 * (1 - fly), -9 * (1 - roll), -26 * (1 - fly)
    cover = .44 + .56 * roll
    sx = sy = 1.0
    q = (since - .84) / .28
    if 0 < q < 1:
        wobble = math.sin(q * math.pi * 2) * (1 - q) * .035
        sx, sy = 1 + wobble, 1 - wobble
    big = box.width() * 2                      # холст с запасом на отогнутый край
    c = QPointF(big / 2, big / 2)
    at = QRectF(c.x() - box.width() / 2, c.y() - box.height() / 2, box.width(), box.height())
    whole = _sheet(big, ratio)
    w = QPainter(whole)
    w.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    n = math.sqrt(.5), -math.sqrt(.5)
    reach = box.width() * .62
    line = -reach + 2 * reach * cover
    w.save()
    if cover < .999:
        w.setClipPath(_half(c, n, line, -1))
    w.drawImage(at, art)
    w.restore()
    if cover < .999:
        flap = _sheet(big, ratio)
        f = QPainter(flap)
        f.setClipPath(_half(c, n, line, 1))
        f.drawImage(at, art)
        f.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        paper = QLinearGradient(c.x() + n[0] * line, c.y() + n[1] * line, c.x() + n[0] * (line + 70), c.y() + n[1] * (line + 70))
        paper.setColorAt(0, QColor(178, 168, 152, 247))
        paper.setColorAt(.22, QColor(255, 253, 248, 247))
        paper.setColorAt(1, QColor(225, 218, 205, 247))
        f.fillRect(QRectF(0, 0, big, big), paper)
        f.end()
        k = .42
        a = 1 + k
        move = a * (n[0] * c.x() + n[1] * c.y() + line)
        fold = QTransform(1 - a * n[0] * n[0], -a * n[0] * n[1], -a * n[0] * n[1], 1 - a * n[1] * n[1], move * n[0], move * n[1])
        shade = QImage(flap)
        s = QPainter(shade)
        s.setCompositionMode(QPainter.CompositionMode_SourceIn)
        s.fillRect(QRectF(0, 0, big, big), QColor(0, 0, 0, 40))
        s.end()
        for dx, dy in ((-3, 5), (-6, 9), (-8, 13)):
            w.setTransform(fold * QTransform.fromTranslate(dx, dy))
            w.drawImage(QPointF(0, 0), shade)
        w.setTransform(fold)
        w.drawImage(QPointF(0, 0), flap)
    w.end()
    shine = (since - .86) / .45
    if 0 < shine < 1:
        light = _sheet(big, ratio)
        g = QPainter(light)
        g.drawImage(at, art)
        g.setCompositionMode(QPainter.CompositionMode_SourceIn)
        x = at.left() - 60 + shine * (box.width() + 120)
        beam = QLinearGradient(x - 40, x - 16, x + 40, x + 16)
        beam.setColorAt(0, QColor(255, 255, 255, 0))
        beam.setColorAt(.5, QColor(255, 255, 255, 190))
        beam.setColorAt(1, QColor(255, 255, 255, 0))
        g.fillRect(QRectF(0, 0, big, big), beam)
        g.end()
        w = QPainter(whole)
        w.drawImage(QPointF(0, 0), light)
        w.end()
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setOpacity(min(1.0, since / .08))
    p.translate(box.center().x(), box.center().y() + lift)
    p.rotate(turn)
    p.scale(scale * sx, scale * sy)
    p.drawImage(QPointF(-big / 2, -big / 2), whole)
    p.restore()


FOOT, SMALL = 38, 36


class Panel(QWidget):
    """Наборы стикеров: сверху персонажи, под ними 16 стикеров."""
    picked = Signal(str)
    turned = Signal(str)          # открыли другой набор
    veiled = Signal(str)          # правой кнопкой — под спойлером
    typed = Signal(str)           # выбрали эмодзи
    switched = Signal(str)        # переключили «Эмодзи» и «Стикеры»

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.side = CELL
        self.setFixedSize(8 * CELL + 16, 2 * CELL + 58 + FOOT)
        self.mode, self.group, self.scroll, self.recent = "stickers", 1, 0.0, []
        self.pack, self.over, self.began = "cat", None, 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(80)
        self.clock.timeout.connect(self.beat)
        self.hide()

    def fit(self, room):
        """Панель не шире переписки: клетки мельчают вместе с ней."""
        side = max(44, min(CELL, (int(room) - 16) // 8))
        if side != self.side:
            self.side = side
            self.setFixedSize(8 * side + 16, 2 * side + 58 + FOOT)
            self.update()

    def beat(self):
        self.began += .08
        self.update()

    def cell(self, i):
        return QRectF(8 + i % 8 * self.side, 50 + i // 8 * self.side, self.side, self.side)

    def tab(self, i):
        step = (self.width() - 16) / len(stickers.PACKS)
        return QRectF(8 + i * step + (step - 38) / 2, 7, 38, 38)

    def switch(self, i):
        left = self.width() / 2 - 116
        return QRectF(left + i * 118, self.height() - FOOT, 114, FOOT - 7)

    def group_tab(self, i):
        left = (self.width() - len(emoji.GROUPS) * 40) / 2
        return QRectF(left + i * 40, 7, 36, 36)

    def grid(self):
        return QRectF(8, 48, self.width() - 16, self.height() - 48 - FOOT - 3)

    def shown(self):
        """[(квадрат, эмодзи)] — что сейчас в окошке."""
        area, found = self.grid(), emoji.listed(self.group, self.recent)
        columns = max(1, int(area.width() // SMALL))
        left = area.x() + (area.width() - columns * SMALL) / 2
        return [(QRectF(left + n % columns * SMALL, area.y() + n // columns * SMALL - self.scroll, SMALL, SMALL), mark)
                for n, mark in enumerate(found)]

    def wheelEvent(self, event):
        if self.mode != "emoji":
            return
        area, cells = self.grid(), self.shown()
        most = max(0.0, cells[-1][0].bottom() + self.scroll - area.bottom()) if cells else 0.0
        self.scroll = min(most, max(0.0, self.scroll - event.angleDelta().y() / 2))
        self.update()

    def at(self, point):
        for i, mode in enumerate(("emoji", "stickers")):
            if self.switch(i).contains(point):
                return "mode", mode
        if self.mode == "emoji":
            for i in range(len(emoji.GROUPS)):
                if self.group_tab(i).contains(point):
                    return "group", i
            if self.grid().contains(point):
                return next((("emoji", mark) for box, mark in self.shown() if box.contains(point)), None)
            return None
        for i, pack in enumerate(stickers.PACKS):
            if self.tab(i).contains(point):
                return "tab", pack
        for i in range(stickers.COUNT):
            if self.cell(i).contains(point):
                return "sticker", f"{self.pack}:{i}"
        return None

    def mouseMoveEvent(self, event):
        found = self.at(event.position())
        if found != self.over:
            self.over, self.began = found, 0.0
            self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
            self.setToolTip("" if not found or found[0] in ("mode", "emoji") else emoji.GROUPS[found[1]][1] if found[0] == "group"
                            else stickers.title(found[1]) if found[0] == "tab" else stickers.name(found[1]))
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mousePressEvent(self, event):
        found = self.at(event.position())
        if found and found[0] == "sticker" and event.button() == Qt.RightButton:
            return self.veiled.emit(found[1])
        if not found or event.button() != Qt.LeftButton:
            return
        if found[0] == "mode":
            self.mode = found[1]
            self.switched.emit(self.mode)
            self.update()
        elif found[0] == "group":
            self.group, self.scroll = found[1], 0.0
            self.update()
        elif found[0] == "emoji":
            self.typed.emit(found[1])
        elif found[0] == "tab":
            self.pack = found[1]
            self.turned.emit(self.pack)
            self.update()
        else:
            self.picked.emit(found[1])

    def showEvent(self, _):
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()
        self.over = None

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ratio = self.devicePixelRatioF()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 18, 18)
        for i, (mode, words, glyph) in enumerate((("emoji", "Эмодзи", "smile"), ("stickers", "Стикеры", "sticker"))):
            box, on = self.switch(i), self.mode == mode
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if on else T["bg"]))
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            icon(p, glyph, square(box.x() + 25, box.center().y(), 15), T["on" if on else "fg"])
            text(p, box.adjusted(38, 0, -6, 0), words, 12, T["on" if on else "fg"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setPen(Qt.NoPen)
        if self.mode == "emoji":
            return self.paint_emoji(p)
        for i, pack in enumerate(stickers.PACKS):
            box = self.tab(i)
            if pack == self.pack or self.over == ("tab", pack):
                p.setBrush(QColor(T["bg"]))
                p.drawRoundedRect(box, 12, 12)
            p.drawImage(box.adjusted(-3, -5, 3, 1), stickers.frame(f"{pack}:0", 0, int(44 * ratio)))
        for i in range(stickers.COUNT):
            sid, box = f"{self.pack}:{i}", self.cell(i)
            hot = self.over == ("sticker", sid)
            if hot:
                p.setBrush(QColor(T["bg"]))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 14, 14)
            index = int(self.began * stickers.FPS) if hot else stickers.frames(sid) // 3
            p.drawImage(box.adjusted(1, 1, -1, -1), stickers.frame(sid, index, int(self.side * ratio)))


    def paint_emoji(self, p):
        for i, (mark, _, _) in enumerate(emoji.GROUPS):
            box = self.group_tab(i)
            if i == self.group or self.over == ("group", i):
                p.setBrush(QColor(T["bg"]))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(box, 11, 11)
            text(p, box, mark, 17, T["fg"], 500)
        p.setClipRect(self.grid())
        cells = self.shown()
        for box, mark in cells:
            if self.over == ("emoji", mark):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["bg"]))
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 10, 10)
            text(p, box, mark, 20, T["fg"], 500)
        if not cells:
            text(p, self.grid(), "Здесь появятся выбранные эмодзи", 12, T["mu"], 600)


class Hints(QWidget):
    """Полоска подсказок: набрал эмодзи — вот стикеры под него."""
    picked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.found, self.over = [], -1
        self.hide()

    def offer(self, found):
        self.found, self.over = list(found), -1
        self.setFixedSize(len(found) * CELL + 12, CELL + 12)
        self.setVisible(bool(found))
        self.update()

    def cell(self, i):
        return QRectF(6 + i * CELL, 6, CELL, CELL)

    def at(self, point):
        return next((i for i in range(len(self.found)) if self.cell(i).contains(point)), -1)

    def mouseMoveEvent(self, event):
        over = self.at(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over >= 0 else Qt.ArrowCursor)
            self.setToolTip(stickers.name(self.found[over]) if over >= 0 else "")
            self.update()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def mousePressEvent(self, event):
        i = self.at(event.position())
        if i >= 0 and event.button() == Qt.LeftButton:
            self.picked.emit(self.found[i])

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ratio = self.devicePixelRatioF()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 18, 18)
        p.setPen(Qt.NoPen)
        for i, sid in enumerate(self.found):
            box = self.cell(i)
            if i == self.over:
                p.setBrush(QColor(T["bg"]))
                p.drawRoundedRect(box, 14, 14)
            p.drawImage(box, stickers.frame(sid, stickers.frames(sid) // 3, int(CELL * ratio)))
