"""Детали «Инструментов»: карточки, зона броска, плитки страниц, дорожка, «до и после»."""
import math
import time

from PySide6.QtCore import QRect, QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QFontMetricsF, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QTransform)
from PySide6.QtWidgets import QAbstractButton, QLineEdit, QWidget

from . import pace
from .parts import font
from .typeface import DISPLAY, logo
from .widgets import T, animate

# значки в клетке 24×24
LINES = {
    "loader": [[(12, 4), (12, 19)], [(6, 13), (12, 19), (18, 13)]],
    "convert": [[(4, 8), (19, 8), (15, 4)], [(20, 16), (5, 16), (9, 20)]],
    "compress": [[(4, 10), (10, 10), (10, 4)], [(20, 10), (14, 10), (14, 4)],
                 [(4, 14), (10, 14), (10, 20)], [(20, 14), (14, 14), (14, 20)]],
    "cutout": [[(3, 6), (3, 3), (6, 3)], [(18, 3), (21, 3), (21, 6)],
               [(3, 11), (3, 13)], [(21, 11), (21, 13)]],
    "voice": [[(12, 3), (14.5, 4.2), (15, 6.5), (15, 11), (14.2, 13), (12, 14), (9.8, 13),
               (9, 11), (9, 6.5), (9.5, 4.2), (12, 3)], [(5.5, 11), (6.6, 15), (9, 16.8), (12, 17.5),
               (15, 16.8), (17.4, 15), (18.5, 11)], [(12, 17.5), (12, 21)], [(4, 3), (20, 21)]],
    "photo": [[(4, 7), (11, 7)], [(17, 7), (20, 7)], [(4, 17), (7, 17)], [(13, 17), (20, 17)],
              [(14, 4), (14, 10)], [(10, 14), (10, 20)]],
    "editor": [[(3, 5), (21, 5), (21, 19), (3, 19), (3, 5)], [(3, 14), (21, 14)],
               [(9, 14), (9, 19)], [(15, 14), (15, 19)], [(10, 7.5), (14.5, 9.5), (10, 11.5), (10, 7.5)]],
    "video": [[(3, 5), (21, 5), (21, 19), (3, 19), (3, 5)],
              [(10, 9), (15, 12), (10, 15), (10, 9)]],
    "audio": [[(4, 10), (4, 14)], [(8, 6), (8, 18)], [(12, 9), (12, 15)],
              [(16, 4), (16, 20)], [(20, 10), (20, 14)]],
    "analysis": [[(3, 12), (6, 12), (8, 6), (11, 18), (14, 4), (16, 15), (18, 12), (21, 12)],
                 [(4, 21), (9, 21)], [(12, 21), (20, 21)]],
    "metro": [[(8, 21), (16, 21), (14, 4), (10, 4), (8, 21)], [(12, 16), (16.5, 7)], [(10.5, 12), (13.5, 12)]],
    "tuner": [[(4, 16), (5.2, 11.5), (8, 8), (12, 6.5), (16, 8), (18.8, 11.5), (20, 16)], [(12, 17), (15.5, 9.5)],
              [(9, 20), (15, 20)]],
    "notes": [[(3, 7), (21, 7)], [(3, 11), (21, 11)], [(3, 15), (21, 15)], [(3, 19), (21, 19)],
              [(14, 18), (14, 4)], [(14, 4), (18, 6.5)], [(11, 16.5), (14, 16.5), (14, 19.5), (11, 19.5), (11, 16.5)]],
    "upscale": [[(4, 12), (4, 20), (12, 20), (12, 12), (4, 12)], [(11, 13), (20, 4)],
                [(14, 4), (20, 4), (20, 10)], [(4, 8), (4, 4), (8, 4)], [(16, 20), (20, 20), (20, 16)]],
    "vector": [[(5, 19), (7, 9), (17, 7), (19, 5)], [(3, 17), (7, 17), (7, 21), (3, 21), (3, 17)],
               [(17, 3), (21, 3), (21, 7), (17, 7), (17, 3)], [(7, 9), (13, 15), (5, 19)]],
    "record": [[(3, 8), (3, 4), (7, 4)], [(17, 4), (21, 4), (21, 8)], [(21, 16), (21, 20), (17, 20)],
               [(7, 20), (3, 20), (3, 16)]],
    "llm": [[(4, 5), (20, 5), (20, 17), (11, 17), (6, 21), (6, 17), (4, 17), (4, 5)],
            [(12, 7.5), (13.2, 9.8), (15.5, 11), (13.2, 12.2), (12, 14.5), (10.8, 12.2), (8.5, 11),
             (10.8, 9.8), (12, 7.5)]],
    "webcam": [[(3, 7), (15, 7), (15, 17), (3, 17), (3, 7)], [(15, 10.5), (21, 7.5), (21, 16.5), (15, 13.5)]],
    "touchpad": [[(4, 4), (20, 4), (20, 20), (4, 20), (4, 4)], [(4, 15), (20, 15)], [(12, 15), (12, 20)],
                 [(9, 7.5), (14.5, 11.5)]],
    "qwerty": [[(3, 6), (21, 6), (21, 18), (3, 18), (3, 6)], [(7, 10), (7, 10.1)], [(10.3, 10), (10.3, 10.1)], [(13.7, 10), (13.7, 10.1)], [(17, 10), (17, 10.1)], [(8, 14.2), (16, 14.2)]],
    "hotkey": [[(13, 3), (5, 14), (11, 14), (10, 21), (18, 10), (12, 10), (13, 3)]],
    "clicker": [[(9, 9), (20, 13.5), (15, 15.2), (13, 20), (9, 9)], [(9, 3), (9, 5)], [(3, 9), (5, 9)], [(4.8, 4.8), (6.2, 6.2)], [(13.2, 4.8), (11.8, 6.2)], [(4.8, 13.2), (6.2, 11.8)]],
    "visor": [[(2.500, 12), (6, 7.500), (12, 6), (18, 7.500), (21.500, 12), (18, 16.500), (12, 18), (6, 16.500), (2.500, 12)],
              [(12, 9), (15, 12), (12, 15), (9, 12), (12, 9)], [(4, 3.500), (8, 3)], [(16, 3), (20, 3.500)]],
    "locker": [[(8, 11), (8, 8), (9.2, 5.6), (12, 4.5), (14.8, 5.6), (16, 8), (16, 11)],
               [(5, 11), (19, 11), (19, 20), (5, 20), (5, 11)], [(12, 14.2), (12, 17)]],
    "chat": [[(3, 5), (16, 5), (16, 14), (8, 14), (4, 17.5), (4, 14), (3, 14), (3, 5)], [(19, 9), (21, 9), (21, 18), (20, 18), (20, 21), (16, 18), (10, 18)]],
    "dock": [[(3, 4), (21, 4), (21, 20), (3, 20), (3, 4)], [(7, 15.5), (17, 15.5)], [(12, 12), (12, 12.1)]],
    "widget": [[(3, 4), (21, 4), (21, 11), (3, 11), (3, 4)], [(3, 14), (10, 14), (10, 21), (3, 21), (3, 14)], [(13, 14), (21, 14), (21, 21), (13, 21), (13, 14)]],
    "timer": [[(12, 3), (12, 11)], [(17.7, 7.3), (19.6, 10.5), (19.9, 14.3), (18.5, 17.7), (15.6, 20.1), (12, 21),
              (8.4, 20.1), (5.5, 17.7), (4.1, 14.3), (4.4, 10.5), (6.3, 7.3)]],
    "disk": [[(12, 3), (18.4, 5.6), (21, 12), (18.4, 18.4), (12, 21), (5.6, 18.4), (3, 12), (5.6, 5.6),
              (12, 3)], [(12, 3), (12, 12), (18.4, 18.4)]],
    "scanner": [[(7, 9), (7, 3), (17, 3), (17, 9)], [(3, 12), (21, 12)], [(7, 15), (7, 21), (17, 21), (17, 15)]],
    "viewphoto": [[(3, 5), (21, 5), (21, 19), (3, 19), (3, 5)], [(3, 16), (9, 11), (14, 15), (17, 12.5), (21, 16)],
                  [(15, 8.5), (17, 8.5), (17, 10), (15, 10), (15, 8.5)]],
    "viewplayer": [[(8, 5), (19, 12), (8, 19), (8, 5)], [(4, 5), (4, 19)]],
    "viewpdf": [[(6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3)], [(14, 3), (14, 8), (19, 8)],
                [(9, 13), (16, 13)], [(9, 17), (14, 17)]],
    "viewcdr": [[(2, 12), (6, 7), (12, 5), (18, 7), (22, 12), (18, 17), (12, 19), (6, 17), (2, 12)],
                [(12, 9), (15, 12), (12, 15), (9, 12), (12, 9)]],
    "viewarchive": [[(3, 4), (21, 4), (21, 8), (3, 8), (3, 4)], [(5, 8), (5, 20), (19, 20), (19, 8)],
                    [(10, 12), (14, 12)]],
    "viewtorrent": [[(12, 3), (12, 15)], [(7, 10), (12, 15), (17, 10)], [(4, 17), (4, 21), (20, 21), (20, 17)],
                    [(5, 6), (5, 3)], [(19, 6), (19, 3)]],
    "split": [[(7, 3), (17, 3), (17, 9), (7, 9), (7, 3)],
              [(7, 15), (17, 15), (17, 21), (7, 21), (7, 15)],
              [(3, 12), (6, 12)], [(10, 12), (14, 12)], [(18, 12), (21, 12)]],
    "join": [[(4, 11), (4, 4), (11, 4)], [(20, 4), (13, 4)], [(12, 7), (12, 17)],
             [(8, 15), (12, 19), (16, 15)]],
    "order": [[(18, 3), (18, 8), (13, 8)]],
    "dictate": [[(9, 4), (15, 4), (15, 12), (9, 12), (9, 4)], [(6, 11), (7, 15), (12, 17), (17, 15), (18, 11)],
                [(12, 17), (12, 21)], [(9, 21), (15, 21)]],
    "dkeys": [[(3, 7), (21, 7), (21, 17), (3, 17), (3, 7)], [(7, 11), (7.1, 11)], [(11, 11), (11.1, 11)],
              [(15, 11), (15.1, 11)], [(8, 14), (16, 14)]],
    "dlook": [[(3, 15), (21, 15), (21, 20), (3, 20), (3, 15)], [(12, 4), (12, 10)], [(9, 7), (15, 7)]],
    "dtype": [[(5, 6), (19, 6)], [(12, 6), (12, 18)], [(9, 18), (15, 18)]],
    "qr": [[(4, 4), (10, 4), (10, 10), (4, 10), (4, 4)], [(14, 4), (20, 4), (20, 10), (14, 10), (14, 4)],
           [(4, 14), (10, 14), (10, 20), (4, 20), (4, 14)], [(14, 14), (16, 14)], [(20, 14), (20, 17)],
           [(14, 20), (14, 17)], [(18, 20), (20, 20)]],
}


def icon_path(kind):
    path = QPainterPath()
    for line in LINES[kind]:
        path.moveTo(*line[0])
        for point in line[1:]:
            path.lineTo(*point)
    if kind == "cutout":  # человек в рамке
        path.addEllipse(QPointF(12, 8.5), 3, 3)
        path.moveTo(6.5, 20)
        path.cubicTo(6.5, 12.5, 17.5, 12.5, 17.5, 20)
    elif kind == "record":  # кружок записи в рамке
        path.addEllipse(QPointF(12, 12), 3.6, 3.6)
        path.addEllipse(QPointF(12, 12), 1.4, 1.4)
    elif kind == "order":  # стрелка по кругу
        box = QRectF(5, 5, 14, 14)
        path.arcMoveTo(box, 0)
        path.arcTo(box, 0, -315)
    return path


def draw_icon(p, kind, center, size, color, width=1.8):
    p.save()
    p.translate(center.x() - size / 2, center.y() - size / 2)
    p.scale(size / 24, size / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(color, width * 24 / size * 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(icon_path(kind))
    p.restore()


def heading(size):
    face = font(size)
    face.setFamily(DISPLAY)
    face.setWeight(QFont.ExtraBold)
    return face


def draw_name(p, rect, name, size):
    """Название раздела; слово «LOVI» в нём — логотипным шрифтом. Возвращает ширину."""
    first, rest = ("LOVI", name[4:]) if name.startswith("LOVI ") else ("", name)
    if name == "LOVI AI":  # цельный знак
        first, rest = name, ""
    x = rect.x()
    for part, face in ((first, logo(size, QFont.ExtraBold)), (rest, heading(size))):
        if not part:
            continue
        p.setFont(face)
        room = max(0.0, rect.right() - x)
        shown = p.fontMetrics().elidedText(part, Qt.ElideRight, int(room))
        p.drawText(QRectF(x, rect.y(), room, rect.height()), Qt.AlignLeft | Qt.AlignVCenter, shown)
        x += p.fontMetrics().horizontalAdvance(shown)
    return x - rect.x()


def painter(widget):
    p = QPainter(widget)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                     | QPainter.SmoothPixmapTransform)
    return p


def stamp(seconds):
    """«1:05.3»: время с десятыми."""
    tenths = int(round(max(seconds, 0) * 10))
    whole = tenths // 10
    hours = f"{whole // 3600}:" if whole >= 3600 else ""
    minutes = f"{whole % 3600 // 60:02d}" if hours else str(whole // 60)
    return f"{hours}{minutes}:{whole % 60:02d}.{tenths % 10}"


def read_stamp(text):
    """Секунды из «90», «1:30», «1:02:03.5»; None, если это не время."""
    parts = text.strip().replace(",", ".").split(":")
    try:
        if not 1 <= len(parts) <= 3:
            return None
        total = 0.0
        for i, part in enumerate(parts):
            if not part or not part.replace(".", "", 1 if i == len(parts) - 1 else 0).isdigit():
                return None
            total = total * 60 + float(part)
        return total
    except ValueError:
        return None


class Card(QAbstractButton):
    """Плитка инструмента на витрине: приподнимается под мышью, значок подпрыгивает."""

    def __init__(self, key, name, note, parent):
        super().__init__(parent)
        self.key, self.name, self.note = key, name, note
        self.lift, self.anim, self.dim = 0.0, None, False
        self.count = None  # у категорий: сколько инструментов внутри
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{name}. {note}")
        self.setAttribute(Qt.WA_Hover)

    def go(self, goal):
        if self.anim:
            self.anim.stop()
        self.anim = animate(self, float(self.lift), goal, 340, self._set, QEasingCurve.OutBack)
        self.anim.destroyed.connect(self._forget)

    def _forget(self, *_):
        self.anim = None

    def _set(self, value):
        self.lift = value
        self.update()

    def enterEvent(self, _):
        self.go(1.0)

    def leaveEvent(self, _):
        self.go(0.0)

    def paintEvent(self, _):
        p = painter(self)
        k = self.lift
        box = QRectF(self.rect()).adjusted(3, 7, -3, -3).translated(0, -4 * k)
        p.setOpacity(.38 if self.dim else 1)
        p.setPen(QPen(QColor(T["ac"]), 2) if k > .05 or self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 24, 24)
        small = self.height() < 114  # низкая плитка: значок меньше и только название
        middle = QPointF(box.center().x(), box.top() + box.height() * (.37 if small else .34))
        p.setPen(Qt.NoPen)
        disc = QColor(T["ac"])
        disc.setAlphaF(min(.12 + .88 * max(k, 0), 1))
        p.setBrush(disc)
        radius = (16 if small else 25) + 3 * k
        p.drawEllipse(middle, radius, radius)
        p.save()
        p.translate(middle)
        p.rotate(-8 * math.sin(min(max(k, 0), 1) * math.pi))
        draw_icon(p, self.key, QPointF(), (19 if small else 28) + 3 * k, QColor(T["on" if k > .5 else "ac"]))
        p.restore()
        room = box.width() - 12
        rows = ((0, 22, font(13 if small else 15), "fg", self.name),
                (23, 18, font(12, False), "mu", self.note))
        for down, high, face, color, text in rows[:1] if small else rows:
            p.setFont(face)
            p.setPen(QColor(T[color]))
            p.drawText(QRectF(box.left() + 6,
                              box.top() + box.height() * (.66 if small else .61) + down, room, high),
                       Qt.AlignCenter,
                       QFontMetricsF(face).elidedText(text, Qt.ElideRight, room))
        if self.count:
            chip = QRectF(box.right() - 36, box.top() + 11, 24, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(chip, 10, 10)
            p.setFont(font(11))
            p.setPen(QColor(T["mu"]))
            p.drawText(chip, Qt.AlignCenter, str(self.count))


def blend(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


def field_rect(width, height):
    """Поле «Брось сюда» на странице инструмента: у всех на одном месте и одного размера."""
    return QRect(22, 110, width - 44, max(40, height - 110 - 18))


def paint_field(p, widget, glyph, title, line="или нажми, чтобы выбрать", note="", heat=0.0, march=0.0,
                lift=0, area=None):
    """Единственный рисунок поля «Брось сюда»: рамка, стеклянный значок, две строки.

    note — третья строка, lift — на сколько поднять середину, если ниже стоят кнопки,
    area — где рамка, если поле занимает не весь виджет."""
    from . import cutoutparts, voiceparts
    if glyph.startswith("cut:"):
        voiceparts.EXTRA.setdefault(glyph, cutoutparts._sign)
    k = heat * heat * (3 - 2 * heat)
    p.fillRect(widget.rect(), QColor(T["bg"]))      # под полем не просвечивает то, что пока не нужно
    area = QRectF(widget.rect() if area is None else area)
    p.save()
    p.translate(area.topLeft())
    w, h = area.width(), area.height()
    pen = QPen(blend(T["line"], T["ac"], k), 2)
    pen.setDashPattern([4, 4])
    pen.setDashOffset(-march)  # контур начинается слева и идёт по часовой
    p.setPen(pen)
    p.setBrush(blend(T["bg"], T["card"], k))
    p.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), 28, 28)
    middle = h / 2 - lift
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(w / 2 - 56, middle - 112, 112, 112), voiceparts.badge(glyph))
    p.setFont(heading(19))
    p.setPen(QColor(T["fg"]))
    p.drawText(QRectF(12, middle + 12, w - 24, 30), Qt.AlignCenter, title)
    p.setFont(font(13, False))
    p.setPen(QColor(T["mu"]))
    p.drawText(QRectF(12, middle + 44, w - 24, 22), Qt.AlignCenter, line)
    if note:
        p.setFont(font(12, False))
        p.drawText(QRectF(12, middle + 68, w - 24, 20), Qt.AlignCenter, note)
    p.restore()


class DropZone(QAbstractButton):
    """Пустой инструмент: пунктирная рамка, сюда бросают или нажимают.

    Под курсором рамка плавно разогревается, а пунктир не спеша бежит по кругу."""
    FADE = .35   # секунд на проявление
    PACE = 5.0   # бег пунктира, в толщинах пера за секунду (около 10 px)
    glyph = "cut:image"

    def __init__(self, kind, title, parent):
        super().__init__(parent)
        self.kind, self.title = kind, title
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(title + ". Нажми, чтобы выбрать")
        self.heat, self.march, self.hot, self.stamp = 0.0, 0.0, False, 0.0
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        self.frames.timeout.connect(self.tick)

    def warm(self, on):
        self.hot = on
        if not self.frames.isActive():
            self.stamp = time.monotonic()
            pace.tune(self.frames).start()

    def tick(self):
        now = time.monotonic()
        passed, self.stamp = min(now - self.stamp, .1), now
        step = passed / self.FADE
        self.heat = min(self.heat + step, 1.0) if self.hot else max(self.heat - step, 0.0)
        self.march = (self.march + passed * self.PACE) % 8  # 8 — длина штриха с просветом
        if not self.hot and not self.heat:
            self.frames.stop()
        self.update()

    def enterEvent(self, event):
        self.warm(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.warm(self.hasFocus())
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.warm(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.warm(self.underMouse())
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self.frames.stop()
        self.heat, self.hot = 0.0, False
        super().hideEvent(event)

    def paintEvent(self, _):
        paint_field(painter(self), self, self.glyph, self.title, heat=self.heat, march=self.march)


class Tile:
    def __init__(self, path, page, caption=""):
        self.path, self.page, self.caption = path, page, caption
        self.turn, self.on, self.group = 0, False, -1
        self.pix = None  # QPixmap; None: ещё не нарисована
        self.x = self.y = None  # где плитка сейчас: к своему месту она подъезжает


CELL = QSize(124, 164)


class Grid(QWidget):
    """Плитки страниц или файлов: выбрать, перетащить, повернуть, убрать."""
    changed = Signal()
    wanted = Signal()  # нажали «добавить»

    def __init__(self, parent):
        super().__init__(parent)
        self.tiles, self.render = [], None
        self.pick = self.move_ = self.turn = self.drop = self.add = False
        self.scroll, self.over, self.locked, self.anchor = 0.0, -1, False, None
        self.press, self.drag, self.point, self.grab = None, None, QPointF(), QPointF()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)

    def fill(self, tiles):
        self.tiles, self.scroll, self.over, self.anchor = list(tiles), 0.0, -1, None
        self.press = self.drag = None
        self.wake()

    # --- места ---
    def columns(self):
        return max(self.width() // CELL.width(), 1)

    def goal(self, index):
        columns = self.columns()
        wide = self.width() / columns
        return QPointF((index % columns + .5) * wide,
                       index // columns * CELL.height() + CELL.height() / 2)

    def room(self):
        count = len(self.tiles) + int(self.add)
        return max(math.ceil(count / self.columns()) * CELL.height() - self.height(), 0)

    def scroll_to(self, value):
        self.scroll = min(max(value, 0.0), float(self.room()))
        self.wake()

    def wake(self):
        if not self.timer.isActive():
            self.timer.start(16)
        self.update()

    def visible(self, index):
        top = self.goal(index).y() - self.scroll
        return -CELL.height() < top < self.height() + CELL.height()

    def step(self):
        busy = False
        for i, tile in enumerate(self.tiles):
            goal = self.goal(i)
            if tile.x is None:
                tile.x, tile.y = goal.x(), goal.y() + 26 + min(i, 18) * 7
            dx, dy = goal.x() - tile.x, goal.y() - tile.y
            if abs(dx) + abs(dy) > .6:
                tile.x, tile.y, busy = tile.x + dx * .22, tile.y + dy * .22, True
            else:
                tile.x, tile.y = goal.x(), goal.y()
        for i, tile in enumerate(self.tiles):  # по одной картинке за кадр
            if tile.pix is None and self.render and self.visible(i):
                tile.pix = self.render(tile) or QPixmap()
                busy = True
                break
        self.update()
        if not busy or not self.isVisible():
            self.timer.stop()

    def showEvent(self, _):
        self.wake()

    def resizeEvent(self, _):
        self.scroll_to(self.scroll)

    def at(self, point):
        for i in range(len(self.tiles) + int(self.add)):
            middle = self.goal(i) - QPointF(0, self.scroll)
            if QRectF(middle.x() - 56, middle.y() - 76, 112, 152).contains(point):
                return i
        return -1

    def buttons(self, index):
        """Кружки на плитке под мышью: (что, центр)."""
        middle = self.goal(index) - QPointF(0, self.scroll)
        found = []
        if self.drop:
            found.append(("drop", middle + QPointF(42, -60)))
        if self.turn:
            found.append(("turn", middle + QPointF(-42, -60)))
        return found

    # --- действия ---
    def choose(self, index, shift=False):
        if shift and self.anchor is not None:
            low, high = sorted((self.anchor, index))
            state = self.tiles[self.anchor].on
            for tile in self.tiles[low:high + 1]:
                tile.on = state
        else:
            self.tiles[index].on = not self.tiles[index].on
            self.anchor = index
        self.changed.emit()
        self.update()

    def shift_tile(self, old, new):
        new = min(max(new, 0), len(self.tiles) - 1)
        if old != new:
            self.tiles.insert(new, self.tiles.pop(old))
            self.changed.emit()
            self.wake()

    def mousePressEvent(self, event):
        if self.locked or event.button() != Qt.LeftButton:
            return
        point = event.position()
        index = self.at(point)
        if index < 0:
            return
        if index == len(self.tiles):
            self.wanted.emit()
            return
        for what, center in self.buttons(index):
            if (point - center).manhattanLength() < 22:
                if what == "drop":
                    del self.tiles[index]
                    self.over = -1
                else:
                    self.tiles[index].turn = (self.tiles[index].turn + 1) % 4
                self.changed.emit()
                self.wake()
                return
        self.press = (index, point, bool(event.modifiers() & Qt.ShiftModifier))

    def mouseMoveEvent(self, event):
        point = event.position()
        self.point = point
        if self.press and self.move_ and not self.drag:
            if (point - self.press[1]).manhattanLength() > 8:
                self.drag = self.tiles[self.press[0]]
                tile = self.goal(self.press[0]) - QPointF(0, self.scroll)
                self.grab = tile - self.press[1]
        if self.drag:
            if point.y() < 30:
                self.scroll_to(self.scroll - 14)
            elif point.y() > self.height() - 30:
                self.scroll_to(self.scroll + 14)
            target = self.at(point)
            old = self.tiles.index(self.drag)
            if 0 <= target < len(self.tiles) and target != old:
                self.shift_tile(old, target)
            self.update()
            return
        over = self.at(point)
        if over != self.over:
            self.over = over
            self.update()
        self.setCursor(Qt.PointingHandCursor if over >= 0 and not self.locked else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        if self.press and not self.drag and self.pick and self.press[0] < len(self.tiles):
            self.choose(self.press[0], self.press[2])
        self.press = self.drag = None
        self.wake()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def wheelEvent(self, event):
        if self.coast is None:
            from .coast import Coast
            self.coast = Coast(self, lambda: self.scroll, self.scroll_to, lambda: (0, self.room()))
        self.coast.wheel(event)

    coast = None

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        if self.add:
            middle = self.goal(len(self.tiles)) - QPointF(0, self.scroll)
            box = QRectF(middle.x() - 52, middle.y() - 72, 104, 136)
            hot = self.over == len(self.tiles)
            pen = QPen(QColor(T["ac" if hot else "line"]), 2)
            pen.setDashPattern([3, 3])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 16, 16)
            p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
            c = box.center()
            p.drawLine(c - QPointF(11, 0), c + QPointF(11, 0))
            p.drawLine(c - QPointF(0, 11), c + QPointF(0, 11))
        order = [t for t in self.tiles if t is not self.drag]
        if self.drag:
            order.append(self.drag)
        for tile in order:
            if tile.x is None:
                continue
            index = self.tiles.index(tile)
            middle = QPointF(tile.x, tile.y - self.scroll)
            if tile is self.drag:
                middle = self.point + self.grab
            if -CELL.height() < middle.y() < self.height() + CELL.height():
                self.paint_tile(p, tile, index, middle)

    def paint_tile(self, p, tile, index, middle):
        hot = index == self.over and not self.locked
        box = QRectF(middle.x() - 56, middle.y() - 76, 112, 152)
        marked = tile.on or tile.group >= 0
        p.setPen(QPen(QColor(T["ac"]), 2.5) if marked or tile is self.drag else
                 QPen(QColor(T["line"]), 1) if hot else Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 16, 16)
        area = QRectF(box.left() + 8, box.top() + 8, 96, 112)
        pix = tile.pix
        if pix and not pix.isNull():
            if tile.turn:
                pix = pix.transformed(QTransform().rotate(tile.turn * 90), Qt.SmoothTransformation)
            k = min(area.width() / pix.width(), area.height() / pix.height())
            w, h = pix.width() * k, pix.height() * k
            page = QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)
            p.drawPixmap(page, pix, QRectF(pix.rect()))
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(page)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(area.adjusted(12, 4, -12, -4), 6, 6)
        p.setFont(font(11))
        p.setPen(QColor(T["ac" if marked else "mu"]))
        words = QFontMetricsF(p.font()).elidedText(tile.caption, Qt.ElideMiddle, 100)
        p.drawText(QRectF(box.left(), box.bottom() - 28, box.width(), 22), Qt.AlignCenter, words)
        if marked:
            dot = QPointF(box.right() - 14, box.top() + 14)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(dot, 11, 11)
            p.setPen(QPen(QColor(T["on"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if tile.group >= 0:
                p.drawText(QRectF(dot.x() - 11, dot.y() - 11, 22, 22), Qt.AlignCenter,
                           str(tile.group + 1))
            else:
                p.drawPolyline([dot + QPointF(-4.5, 0), dot + QPointF(-1, 3.5),
                                dot + QPointF(5, -3.5)])
        if hot and tile is not self.drag:
            for what, center in self.buttons(index):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["fg"]))
                p.drawEllipse(center, 12, 12)
                p.setPen(QPen(QColor(T["bg"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                if what == "drop":
                    p.drawLine(center + QPointF(-4, -4), center + QPointF(4, 4))
                    p.drawLine(center + QPointF(4, -4), center + QPointF(-4, 4))
                else:
                    p.drawArc(QRectF(center.x() - 5.5, center.y() - 5.5, 11, 11), 0, 280 * 16)
                    p.drawPolyline([center + QPointF(2.5, -1.5), center + QPointF(5.8, .6),
                                    center + QPointF(8, -2.6)])


class Timeline(QWidget):
    """Дорожка с кадрами или волной звука и две ручки; середину можно тащить целиком."""
    changed = Signal(str)  # какую границу двигали: a, b или both
    HANDLE = 14
    LEAST = .2

    def __init__(self, parent):
        super().__init__(parent)
        self.length, self.a, self.b = 1.0, 0.0, 1.0
        self.frames, self.peaks, self.audio = [], [], False
        self.held, self.offset, self.locked = None, 0.0, False
        self.head = None  # где сейчас играет прослушивание, секунды
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Границы фрагмента: стрелки двигают конец, с Shift начало")

    def reset(self, length, audio):
        self.length, self.a, self.b = max(length, self.LEAST), 0.0, max(length, self.LEAST)
        self.frames, self.peaks, self.audio = [], [], audio
        self.head = None
        self.update()

    def track(self):
        return QRectF(self.HANDLE, 4, max(self.width() - 2 * self.HANDLE, 1), self.height() - 8)

    def x(self, value):
        area = self.track()
        return area.left() + area.width() * value / self.length

    def value(self, x):
        area = self.track()
        return min(max((x - area.left()) / area.width() * self.length, 0.0), self.length)

    def set_end(self, end, value):
        least = min(self.LEAST, self.length)
        if end == "a":
            self.a = min(max(value, 0.0), self.b - least)
        else:
            self.b = max(min(value, self.length), self.a + least)
        self.update()
        self.changed.emit(end)

    def slide(self, start):
        span = self.b - self.a
        self.a = min(max(start, 0.0), self.length - span)
        self.b = self.a + span
        self.update()
        self.changed.emit("both")

    def mousePressEvent(self, event):
        if self.locked:
            return
        x = event.position().x()
        left, right = self.x(self.a), self.x(self.b)
        if left + 10 < x < right - 10 and self.b - self.a < self.length - .05:
            self.held, self.offset = "both", self.value(x) - self.a
            return
        self.held = "a" if abs(x - left) < abs(x - right) else "b"
        self.set_end(self.held, self.value(x))

    def mouseMoveEvent(self, event):
        if self.held == "both":
            self.slide(self.value(event.position().x()) - self.offset)
        elif self.held:
            self.set_end(self.held, self.value(event.position().x()))

    def mouseReleaseEvent(self, _):
        self.held = None

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -.1, Qt.Key_Right: .1}.get(event.key())
        if not step or self.locked:
            return super().keyPressEvent(event)
        end = "a" if event.modifiers() & Qt.ShiftModifier else "b"
        if event.modifiers() & Qt.ControlModifier:
            step *= 10
        self.set_end(end, getattr(self, end) + step)

    def paintEvent(self, _):
        p = painter(self)
        area = self.track()
        shape = QPainterPath()
        shape.addRoundedRect(area, 14, 14)
        p.fillPath(shape, QColor(T["card"]))
        p.save()
        p.setClipPath(shape)
        left, right = self.x(self.a), self.x(self.b)
        if self.audio:
            count = max(int(area.width() // 5), 1)
            for i in range(count):
                x = area.left() + (i + .5) * area.width() / count
                level = .04
                if self.peaks:
                    low = i * len(self.peaks) // count
                    high = max((i + 1) * len(self.peaks) // count, low + 1)
                    level = max(max(self.peaks[low:high]), .04)
                tall = level * (area.height() - 20)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"] if left <= x <= right else T["line"]))
                p.drawRoundedRect(QRectF(x - 1.5, area.center().y() - tall / 2, 3, tall), 1.5, 1.5)
        else:
            if self.frames:
                wide = area.width() / len(self.frames)
                for i, frame in enumerate(self.frames):
                    if frame is None or frame.isNull():
                        continue
                    box = QRectF(area.left() + i * wide, area.top(), wide + 1, area.height())
                    k = max(box.width() / frame.width(), box.height() / frame.height())
                    source = QRectF(0, 0, box.width() / k, box.height() / k)
                    source.moveCenter(QRectF(frame.rect()).center())
                    p.drawPixmap(box, frame, source)
            shade = QColor(T["bg"])
            shade.setAlphaF(.78)
            p.fillRect(QRectF(area.left(), area.top(), left - area.left(), area.height()), shade)
            p.fillRect(QRectF(right, area.top(), area.right() - right, area.height()), shade)
        p.restore()
        p.setPen(QPen(QColor(T["ac"]), 3))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(left, area.top(), right - left, area.height()), 8, 8)
        for x in (left, right):
            grip = QRectF(x - 7, area.center().y() - 19, 14, 38)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(grip, 7, 7)
            p.setPen(QPen(QColor(T["on"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, grip.center().y() - 7), QPointF(x, grip.center().y() + 7))
        if self.head is not None:
            x = self.x(self.head)
            p.setPen(QPen(QColor(T["fg"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, area.top() + 4), QPointF(x, area.bottom() - 4))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawEllipse(QPointF(x, area.top() + 6), 4, 4)


def pixmap_in(p, box, pix, radius=18):
    """Картинка целиком внутри box со скруглёнными углами; возвращает занятый прямоугольник."""
    k = min(box.width() / pix.width(), box.height() / pix.height())
    w, h = pix.width() * k, pix.height() * k
    place = QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h)
    shape = QPainterPath()
    shape.addRoundedRect(place, radius, radius)
    p.save()
    p.setClipPath(shape)
    p.drawPixmap(place, pix, QRectF(pix.rect()))
    p.restore()
    return place


class Compare(QWidget):
    """«До и после»: слева оригинал, справа без фона на шахматке; черту можно двигать.

    Пока нейросеть думает, по фото идёт волна плиток, а готовый результат открывается
    «домино»: плитки по очереди переворачиваются, человек остаётся на месте."""
    ACROSS = 14                      # плиток по ширине
    WAVE, TURN, STEP = 1.3, 2.2, 25  # разбег волны, скорость переворота, мс на кадр

    def __init__(self, parent):
        super().__init__(parent)
        self.before = self.after = self.subject = None
        self.cut, self.held, self.anim = 1.0, False, None
        self.zoom, self.pan, self.grab_at = 1.0, QPointF(), None   # колесо — приближение
        self.mode, self.since = "", 0.0   # "", "think" или "flip"
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        self.frames.timeout.connect(self.tick)
        self.setCursor(Qt.SplitHCursor)
        self.setAccessibleName("Сравнение до и после")

    def show_pair(self, before, after=None, reveal=False, subject=None):
        self.halt()
        if before is None or self.before is None or before.cacheKey() != self.before.cacheKey():
            self.zoom, self.pan = 1.0, QPointF()   # другое фото: показываем целиком
        self.before, self.after, self.subject = before, after, subject
        self.cut = 1.0 if after is None else .5
        if after is not None and reveal:
            self.cut = 0.0
            self.run("flip")
        self.update()

    def think(self, on):
        if on and self.after is None and self.before is not None:
            if self.mode != "think":
                self.run("think")
        elif self.mode == "think":
            self.halt()
            self.update()

    def run(self, mode):
        self.mode, self.since = mode, time.monotonic()
        self.frames.start(self.STEP)

    def halt(self):
        self.frames.stop()
        self.mode = ""
        if self.anim:
            self.anim.stop()
            self.anim = None

    def span(self):
        """Сколько длится переворот всех плиток."""
        return max(d for *_, d in self.tiles()) * self.WAVE + 1 / self.TURN

    def tick(self):
        if self.mode == "flip" and time.monotonic() - self.since >= self.span():
            self.halt()  # черта плавно встаёт посередине: теперь можно сравнивать
            self.anim = animate(self, 0.0, .5, 600, self._settle, QEasingCurve.InOutCubic)
            self.anim.destroyed.connect(self._forget)
        self.update()

    def _forget(self, *_):
        self.anim = None

    def _settle(self, v):
        self.cut = v
        self.update()

    def hideEvent(self, event):
        if self.mode == "flip":
            self.cut = .5
        self.halt()
        super().hideEvent(event)

    def tiles(self):
        """(клетка кадра, её место в волне 0..1) — волна расходится из области лица."""
        area = self.place()
        side = max(area.width() / self.ACROSS, 8.0)
        eye = QPointF(area.center().x(), area.top() + area.height() * .45)
        reach = max(math.hypot(area.width(), area.height()) * .6, 1.0)
        for row in range(math.ceil(area.height() / side - .01)):
            for column in range(math.ceil(area.width() / side - .01)):
                cell = QRectF(area.left() + column * side, area.top() + row * side, side, side)
                cell = cell.intersected(area)
                yield cell, math.hypot(cell.center().x() - eye.x(),
                                       cell.center().y() - eye.y()) / reach

    def fitted(self):
        if self.before is None or self.before.isNull():
            return QRectF(self.rect())
        k = min(self.width() / self.before.width(), self.height() / self.before.height())
        w, h = self.before.width() * k, self.before.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def place(self):
        base = self.fitted()
        if self.zoom <= 1.001:
            return base
        size = base.size() * self.zoom
        centre = base.center() + self.pan
        return QRectF(centre.x() - size.width() / 2, centre.y() - size.height() / 2,
                      size.width(), size.height())

    def limit_pan(self):
        base = self.fitted()
        room = base.size() * (self.zoom - 1) / 2
        self.pan = QPointF(min(max(self.pan.x(), -room.width()), room.width()),
                           min(max(self.pan.y(), -room.height()), room.height()))

    def wheelEvent(self, event):
        if self.before is None or self.before.isNull():
            return event.ignore()
        steps = event.angleDelta().y() / 120
        if not steps:
            return
        before_area = self.place()
        spot = event.position()
        fx = (spot.x() - before_area.left()) / max(before_area.width(), 1)
        fy = (spot.y() - before_area.top()) / max(before_area.height(), 1)
        self.zoom = min(8.0, max(1.0, self.zoom * 1.18 ** steps))
        if self.zoom <= 1.001:
            self.zoom, self.pan = 1.0, QPointF()
        else:   # точка под курсором остаётся на месте
            base = self.fitted()
            size = base.size() * self.zoom
            left, top = spot.x() - fx * size.width(), spot.y() - fy * size.height()
            self.pan = QPointF(left + size.width() / 2 - base.center().x(),
                               top + size.height() / 2 - base.center().y())
            self.limit_pan()
        self.setCursor(Qt.SplitHCursor if self.zoom <= 1 and self.after is not None
                       else Qt.OpenHandCursor if self.zoom > 1 else Qt.ArrowCursor)
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if self.zoom > 1:
            self.zoom, self.pan = 1.0, QPointF()
            self.update()

    def drag_to(self, x):
        area = self.place()
        self.halt()
        self.cut = min(max((x - area.left()) / max(area.width(), 1), 0.0), 1.0)
        self.subject = None
        self.update()

    def near_line(self, x):
        area = self.place()
        return self.after is not None and abs(x - (area.left() + area.width() * self.cut)) < 28

    def mousePressEvent(self, event):
        x = event.position().x()
        if self.zoom > 1.001 and not self.near_line(x):   # приближено: тянем кадр
            self.grab_at = event.position()
            self.setCursor(Qt.ClosedHandCursor)
        elif self.after is not None:
            self.held = True
            self.drag_to(x)

    def mouseMoveEvent(self, event):
        if self.grab_at is not None:
            self.pan += event.position() - self.grab_at
            self.grab_at = event.position()
            self.limit_pan()
            self.update()
        elif self.held:
            self.drag_to(event.position().x())

    def mouseReleaseEvent(self, _):
        self.held = False
        if self.grab_at is not None:
            self.grab_at = None
            self.setCursor(Qt.OpenHandCursor)

    def paintEvent(self, _):
        if self.before is None or self.before.isNull():
            return
        p = painter(self)
        area = self.place()
        shape = QPainterPath()
        shape.addRoundedRect(area, 18, 18)
        p.setClipPath(shape)
        p.setClipRect(QRectF(self.rect()), Qt.IntersectClip)
        if self.after is None:
            p.drawPixmap(area, self.before, QRectF(self.before.rect()))
            if self.mode == "think":
                self.paint_thought(p)
            return
        x = area.left() + area.width() * self.cut
        right = QRectF(x, area.top(), area.right() - x, area.height())
        p.save()
        p.setClipRect(right, Qt.IntersectClip)
        step = 12
        p.fillRect(area, QColor("#FFFFFF"))
        for row in range(int(area.height() // step) + 1):
            for column in range(row % 2, int(area.width() // step) + 1, 2):
                p.fillRect(QRectF(area.left() + column * step, area.top() + row * step, step, step),
                           QColor("#D9D6D2"))
        p.drawPixmap(area, self.after, QRectF(self.after.rect()))
        p.restore()
        if self.mode == "flip":
            self.paint_flip(p, area)
            return
        p.save()
        p.setClipRect(QRectF(area.left(), area.top(), x - area.left(), area.height()),
                      Qt.IntersectClip)
        p.drawPixmap(area, self.before, QRectF(self.before.rect()))
        p.restore()
        p.setPen(QPen(QColor(T["ac"]), 3))
        p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        middle = QPointF(min(max(x, area.left() + 17), area.right() - 17), area.center().y())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(middle, 17, 17)
        p.setPen(QPen(QColor(T["on"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for side in (-1, 1):
            p.drawPolyline([middle + QPointF(4 * side, -5), middle + QPointF(9 * side, 0),
                            middle + QPointF(4 * side, 5)])

    def paint_thought(self, p):
        t = time.monotonic() - self.since
        color = QColor(T["ac"])
        for cell, far in self.tiles():
            glow = max(math.sin(t * 5 - far * 9), 0.0)
            if glow:
                color.setAlphaF(.26 * glow * min(t * 3, 1.0))
                p.fillRect(cell.adjusted(1, 1, -1, -1), color)

    def paint_flip(self, p, area):
        """Поверх готового результата: плитки, которые ещё не перевернулись до конца."""
        t = time.monotonic() - self.since
        sx = self.before.width() / area.width()
        sy = self.before.height() / area.height()
        flash = QColor(T["ac"])
        for cell, far in self.tiles():
            turn = min(max((t - far * self.WAVE) * self.TURN, 0.0), 1.0)
            if turn >= 1:
                continue
            wide = cell.width() * abs(math.cos(turn * math.pi))
            slim = QRectF(cell.center().x() - wide / 2, cell.top(), wide, cell.height())
            source = QRectF((cell.left() - area.left()) * sx, (cell.top() - area.top()) * sy,
                            cell.width() * sx, cell.height() * sy)
            if turn < .5:  # лицевая сторона: исходное фото (щели показывают результат)
                p.drawPixmap(slim, self.before, source)
            else:          # изнанка: тот же кусок результата на шахматке
                p.fillRect(slim, QColor("#FFFFFF"))
                p.drawPixmap(slim, self.after,
                             QRectF(source.x() * self.after.width() / self.before.width(),
                                    source.y() * self.after.height() / self.before.height(),
                                    source.width() * self.after.width() / self.before.width(),
                                    source.height() * self.after.height() / self.before.height()))
            if turn > 0:
                flash.setAlphaF(.8 * math.sin(turn * math.pi))
                p.fillRect(slim, flash)
        if self.subject is not None:  # сам предмет не крутится
            p.drawPixmap(area, self.subject, QRectF(self.subject.rect()))


class Dial(QWidget):
    """Ползунок с нулём посередине: двойное нажатие возвращает ноль."""
    changed = Signal(int)

    def __init__(self, title, low, high, parent, start=0, width=136):
        super().__init__(parent)
        self.title, self.span, self.value, self.held = title, high, start, False
        self.low, self.start = low, start
        self.setFixedSize(width, 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(title)

    def set(self, value):
        value = min(max(int(value), self.low), self.span)
        if value != self.value:
            self.value = value
            self.update()
            self.changed.emit(value)

    def track(self):
        return QRectF(16, 23, self.width() - 32, 4)

    def to(self, x):
        area = self.track()
        self.set(round(self.low + (x - area.left()) / area.width() * (self.span - self.low)))

    def mousePressEvent(self, event):
        self.held = True
        self.to(event.position().x())

    def mouseMoveEvent(self, event):
        if self.held:
            self.to(event.position().x())

    def mouseReleaseEvent(self, _):
        self.held = False

    def mouseDoubleClickEvent(self, _):
        self.set(self.start)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        self.set(self.value + step)

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1 if self.isEnabled() else .4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        p.setFont(font(11))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(14, 3, 100, 16), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setPen(QColor(T["ac" if self.value != self.start else "mu"]))
        shown = f"{self.value:+d}" if self.low < 0 and self.value else str(self.value)
        p.drawText(QRectF(self.width() - 60, 3, 46, 16), Qt.AlignRight | Qt.AlignVCenter, shown)
        area = self.track()
        zero = area.left() + area.width() * max(-self.low, 0) / (self.span - self.low)
        x = area.left() + area.width() * (self.value - self.low) / (self.span - self.low)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(area, 2, 2)
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(min(zero, x), area.top(), abs(x - zero), area.height()))
        p.drawEllipse(QPointF(x, area.center().y()), 6, 6)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 16, 16)


class Swatches(QWidget):
    """Кружки фона: прозрачный, белый, чёрный, акцент, любой цвет и своя картинка."""
    changed = Signal(str)
    asked = Signal(str)  # color или image: нужен выбор
    KEYS = ("clear", "#ffffff", "#000000", "accent", "color", "image")
    NAMES = ("Прозрачный фон", "Белый фон", "Чёрный фон", "Фон цвета темы", "Любой цвет",
             "Своя картинка")
    STEP = 36

    def __init__(self, parent):
        super().__init__(parent)
        self.pick, self.custom, self.picture = "clear", "#2f9e6f", ""
        self.index = 0
        self.setFixedSize(self.STEP * len(self.KEYS) + 4, 36)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Фон: " + self.NAMES[0])

    def value(self):
        """То, что понимает движок: clear, цвет или image:путь."""
        key = self.KEYS[self.index]
        if key == "accent":
            return QColor(T["ac"]).name()
        if key == "color":
            return self.custom
        if key == "image":
            return "image:" + self.picture
        return key

    def choose(self, index):
        self.index = index
        self.setAccessibleName("Фон: " + self.NAMES[index])
        self.update()
        self.changed.emit(self.value())

    def press(self, index):
        key = self.KEYS[index]
        if key == "image" and (not self.picture or self.index == index):
            self.asked.emit("image")
        elif key == "color":
            self.choose(index)
            self.asked.emit("color")
        else:
            self.choose(index)

    def mousePressEvent(self, event):
        index = int((event.position().x() - 2) // self.STEP)
        if 0 <= index < len(self.KEYS):
            self.press(index)

    def mouseMoveEvent(self, event):
        index = int((event.position().x() - 2) // self.STEP)
        if 0 <= index < len(self.NAMES):
            self.setToolTip(self.NAMES[index])

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step:
            return self.choose_quiet((self.index + step) % len(self.KEYS))
        if event.key() in (Qt.Key_Space, Qt.Key_Return):
            return self.press(self.index)
        super().keyPressEvent(event)

    def choose_quiet(self, index):
        if self.KEYS[index] == "image" and not self.picture:
            self.index = index
            self.update()
        else:
            self.choose(index)

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1 if self.isEnabled() else .4)
        for i, key in enumerate(self.KEYS):
            c = QPointF(2 + self.STEP * (i + .5), self.height() / 2)
            if i == self.index:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 2))
                p.drawEllipse(c, 16, 16)
            shape = QPainterPath()
            shape.addEllipse(c, 12, 12)
            p.save()
            p.setClipPath(shape)
            if key == "clear":
                p.fillPath(shape, QColor("#ffffff"))
                for row in range(4):
                    for column in range(row % 2, 4, 2):
                        p.fillRect(QRectF(c.x() - 12 + column * 6, c.y() - 12 + row * 6, 6, 6),
                                   QColor("#c4c0bb"))
            elif key == "color":
                wheel = QConicalGradient(c, 90)
                for k in range(7):
                    wheel.setColorAt(k / 6, QColor.fromHsvF((k % 6) / 6, .75, .95))
                p.fillPath(shape, wheel)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(self.custom))
                p.drawEllipse(c, 6, 6)
            elif key == "image":
                p.fillPath(shape, QColor(T["soft"]))
                p.setPen(QPen(QColor(T["fg"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([c + QPointF(-7, 5), c + QPointF(-2, -1), c + QPointF(1, 3),
                                c + QPointF(4, 0), c + QPointF(8, 5)])
                p.setBrush(QColor(T["fg"]))
                p.drawEllipse(c + QPointF(3, -5), 1.6, 1.6)
            else:
                p.fillPath(shape, QColor(T["ac"] if key == "accent" else key))
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["line"]), 1))
            p.drawEllipse(c, 12, 12)


class Palette(QWidget):
    """Всплывающая палитра: квадрат насыщенности и яркости, полоса оттенка и код цвета."""
    picked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(236, 232)
        self.h, self.s, self.v, self.held = 0.0, 1.0, 1.0, ""
        self.code = QLineEdit(self)
        self.code.setObjectName("time")
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setGeometry(14, 188, 208, 30)
        self.code.setMaxLength(7)
        self.code.setAccessibleName("Код цвета")
        self.code.editingFinished.connect(self.typed)
        self.hide()

    def open(self, color):
        self.take(QColor(color))
        self.show()
        self.raise_()
        self.setFocus()

    def take(self, color):
        h, s, v, _ = color.getHsvF()
        self.h, self.s, self.v = max(h, 0.0), s, v
        self.code.setText(color.name())
        self.update()

    def typed(self):
        text = self.code.text().strip()
        color = QColor(text if text.startswith("#") else "#" + text)
        if color.isValid() and color.name() != self.color():
            self.take(color)
            self.picked.emit(self.color())
        self.code.setText(self.color())

    def color(self):
        return QColor.fromHsvF(self.h, self.s, self.v).name()

    def square(self):
        return QRectF(14, 14, 208, 136)

    def bar(self):
        return QRectF(14, 162, 208, 14)

    def move_to(self, point):
        area = self.square() if self.held == "square" else self.bar()
        x = min(max((point.x() - area.left()) / area.width(), 0.0), 1.0)
        if self.held == "square":
            self.s = x
            self.v = 1 - min(max((point.y() - area.top()) / area.height(), 0.0), 1.0)
        else:
            self.h = min(x, .999)
        self.code.setText(self.color())
        self.update()
        self.picked.emit(self.color())

    def mousePressEvent(self, event):
        point = event.position()
        self.held = ("square" if self.square().contains(point) else
                     "bar" if self.bar().adjusted(0, -8, 0, 8).contains(point) else "")
        if self.held:
            self.move_to(point)

    def mouseMoveEvent(self, event):
        if self.held:
            self.move_to(event.position())

    def mouseReleaseEvent(self, _):
        self.held = ""

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22, 22)
        area = self.square()
        shape = QPainterPath()
        shape.addRoundedRect(area, 12, 12)
        across = QLinearGradient(area.topLeft(), area.topRight())
        across.setColorAt(0, QColor("#ffffff"))
        across.setColorAt(1, QColor.fromHsvF(self.h, 1, 1))
        p.fillPath(shape, across)
        down = QLinearGradient(area.topLeft(), area.bottomLeft())
        down.setColorAt(0, QColor(0, 0, 0, 0))
        down.setColorAt(1, QColor(0, 0, 0, 255))
        p.fillPath(shape, down)
        hues = QLinearGradient(self.bar().topLeft(), self.bar().topRight())
        for k in range(7):
            hues.setColorAt(k / 6, QColor.fromHsvF(min(k / 6, .999), .85, .95))
        p.setPen(Qt.NoPen)
        p.setBrush(hues)
        p.drawRoundedRect(self.bar(), 7, 7)
        p.setBrush(QColor(self.color()))
        p.setPen(QPen(QColor("#ffffff"), 2.5))
        p.drawEllipse(QPointF(area.left() + self.s * area.width(),
                              area.top() + (1 - self.v) * area.height()), 8, 8)
        p.drawEllipse(QPointF(self.bar().left() + self.h * self.bar().width(),
                              self.bar().center().y()), 9, 9)


def image_from_png(data):
    image = QImage()
    image.loadFromData(data)
    return image
