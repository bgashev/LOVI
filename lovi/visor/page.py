"""Visor: рука вместо мыши. Вкладки «Камера», «Жесты» и «Настройки»; пока включён, сверху экрана чёлка."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QAbstractSlider, QWidget

from ..cutoutparts import Switch
from ..prefs.kit import tile
from ..showcase import GlassSegmented, glass_lens
from ..smart import halt
from ..studio import SIDE, TOP, FullPage, drop_menu, face, menu, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, animate, button, raised, reduced_motion
from . import art, custom, engine as eng, gestures, magnet, sound
from .faceid import FaceID
from .lesson import Lesson
from .teach import Teach
from .notch import WORDS
from .overlay import Calibration, Overlay

LEFT = Qt.AlignLeft | Qt.AlignVCenter
HEAD, COLUMN, GAP, BAR = 58, 262, 16, 48
NIGHT, INK, DIM = "#201d1a", "#F4F0E9", "#99F4F0E9"
SMALL, GRAB = .16, 24          # меньше рамку не сжать; насколько близко надо попасть в угол
CURSORS = {"move": Qt.SizeAllCursor, "lt": Qt.SizeFDiagCursor, "rb": Qt.SizeFDiagCursor,
           "rt": Qt.SizeBDiagCursor, "lb": Qt.SizeBDiagCursor, "reset": Qt.PointingHandCursor}


def plate(p, box, colour, radius):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawRoundedRect(box, radius, radius)


def wrapped(words, metrics, room):
    """Разложить подсказку по строкам не шире room: сначала по « · », потом по словам."""
    if metrics.horizontalAdvance(words) <= room:
        return [words]
    if " · " in words:
        return [line for part in words.split(" · ") for line in wrapped(part, metrics, room)]
    lines = [""]
    for word in words.split():
        longer = f"{lines[-1]} {word}".lstrip()
        if lines[-1] and metrics.horizontalAdvance(longer) > room:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


def dragged(zone, what, dx, dy, limit):
    """Рамку потянули: what — "move" или угол (l/r + t/b); за видимый край не уходит."""
    x0, y0, x1, y1 = zone
    lx0, ly0, lx1, ly1 = limit
    if what == "move":
        dx = max(min(dx, lx1 - x1), lx0 - x0)
        dy = max(min(dy, ly1 - y1), ly0 - y0)
        x0, y0, x1, y1 = x0 + dx, y0 + dy, x1 + dx, y1 + dy
    else:
        if what[0] == "l":
            x0 = min(max(x0 + dx, lx0), x1 - SMALL)
        else:
            x1 = max(min(x1 + dx, lx1), x0 + SMALL)
        if what[1] == "t":
            y0 = min(max(y0 + dy, ly0), y1 - SMALL)
        else:
            y1 = max(min(y1 + dy, ly1), y0 + SMALL)
    return [round(float(v), 3) for v in (x0, y0, x1, y1)]


def edge(p, box, radius, alpha=.55, width=1.6):
    colour = QColor(T["ac"])
    colour.setAlphaF(alpha)
    p.setPen(QPen(colour, width))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius - 1, radius - 1)


class GoButton(QAbstractButton):
    """«Включить» — коралловая капсула; пока работает — спокойная «Выключить»."""

    def __init__(self, parent):
        super().__init__(parent)
        self.on = False
        self.setCursor(Qt.PointingHandCursor)
        self.set_on(False)

    def set_on(self, on):
        self.on = on
        self.setText("Выключить Visor" if on else "Включить Visor")
        self.setAccessibleName(self.text())
        self.setFixedSize(188, 42)
        self.update()

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        if self.isDown():
            box = box.adjusted(3, 1, -3, -1)
        ink = T["fg"] if self.on else T["on"]
        plate(p, box, T["card"] if self.on else T["ac2" if self.underMouse() else "ac"], box.height() / 2)
        if self.hasFocus():
            edge(p, box, box.height() / 2, 1.0)
        mark = QRectF(box.left() + 18, box.center().y() - 7, 14, 14)
        if self.on:
            plate(p, mark.adjusted(2, 2, -2, -2), ink, 3)
        else:
            path = QPainterPath()
            path.moveTo(mark.left() + 2, mark.top() + 1)
            path.lineTo(mark.right(), mark.center().y())
            path.lineTo(mark.left() + 2, mark.bottom() - 1)
            path.closeSubpath()
            p.fillPath(path, QColor(ink))
        text(p, box.adjusted(40, 0, -6, 0), self.text(), 13, ink, 800, align=LEFT)


class Rows(QWidget):
    """Список жестов мыши: наведи, и камера покажет, как это выглядит."""
    pointed = Signal(str)
    ROW, STEP = 47, 53

    def __init__(self, parent):
        super().__init__(parent)
        self.over, self.active, self.t = -1, "", 0.0
        self.setMouseTracking(True)
        self.setAccessibleName("Жесты мыши")
        self.items = art.GESTURES[:6]

    def use(self, mode):
        self.items = art.MEDIA[:6] if mode == "media" else art.GESTURES[:6]
        self.over = -1
        self.update()

    def shown(self):
        return max(1, min(len(self.items), (self.height() + self.STEP - self.ROW) // self.STEP))

    def box(self, i):
        step = min(self.STEP, max(40, self.height() / len(self.items)))
        return QRectF(0, i * step, self.width(), min(self.ROW, step - 4))

    def mouseMoveEvent(self, event):
        at = next((i for i in range(len(self.items)) if self.box(i).contains(event.position())), -1)
        if at != self.over:
            self.over = at
            self.pointed.emit(self.items[at][0] if at >= 0 else "")
            self.update()

    def leaveEvent(self, _):
        self.over = -1
        self.pointed.emit("")
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        for i, (key, title, note) in enumerate(self.items):
            box = self.box(i).translated(3 if i == self.over else 0, 0).adjusted(0, 0, -3, 0)
            plate(p, box, T["card"], min(17, box.height() * .4))
            live = key == self.active or i == self.over
            if live:
                edge(p, box, min(17, box.height() * .4))
            side = min(34, box.height() - 10)
            art.hand(p, key, QRectF(box.left() + 9, box.center().y() - side / 2, side, side),
                     self.t if live else None)
            left = box.left() + side + 22
            text(p, QRectF(left, box.center().y() - 17, box.right() - left, 17), title, 13, None, 800, align=LEFT)
            text(p, QRectF(left, box.center().y() + 1, box.right() - left, 16), note, 11, T["mu"], 500, align=LEFT,
                 elide=True)


class View(QWidget):
    """Что видит камера: зеркальный кадр, зона руки и 21 точка. Выключен — спящая заставка."""

    def __init__(self, parent, engine):
        super().__init__(parent)
        self.engine = engine
        self.reveal, self.anim, self.demo, self.t = 0.0, None, "", 0.0
        self.problem = ""
        self.points = None          # скелет, который рисуем: догоняет свежие точки
        self.skin, self.skin_shown = None, 0.0      # сетка лица и насколько она проявилась
        self.scaled, self.scaled_key = None, None
        self.frame, self.grab = None, None      # где лежит кадр и что сейчас тянут
        self.gauge, self.other = art.Gauge(), None
        self.setMouseTracking(True)
        self.setAccessibleName("Камера Visor")

    def advance(self, dt):
        """Шаг экрана: скелет идёт к точкам последнего кадра, чтобы не прыгать с частотой камеры."""
        shot = self.engine.shot
        self.gauge.feed(shot)
        self.gauge.step()
        mesh = shot.get("skin") if shot else None
        if mesh is not None:
            fresh = self.skin is None or self.skin_shown <= 0
            self.skin = mesh.copy() if fresh else self.skin + (mesh - self.skin) * min(1.0, dt * 30)
        self.skin_shown = min(1.0, max(0.0, self.skin_shown + dt * (4 if mesh is not None else -5)))
        second = shot.get("other") if shot else None
        def far(a, b):                  # управление перешло к другой руке: скелеты не летят через кадр
            return float(abs(a - b).mean()) > .12
        self.other = (None if second is None else second.copy() if self.other is None or far(second, self.other)
                      else self.other + (second - self.other) * min(1.0, dt * 30))
        goal = shot["points"] if shot else None
        if goal is None:
            self.points = None
        elif self.points is None or far(goal, self.points):
            self.points = goal.copy()
        else:
            self.points = self.points + (goal - self.points) * min(1.0, dt * 30)

    def wake(self, on):
        halt(self.anim)
        goal = 1.0 if on else 0.0
        if self.isVisible() and not reduced_motion():
            self.anim = animate(self, self.reveal, goal, 700, self._reveal, QEasingCurve.InOutCubic)
        else:
            self._reveal(goal)

    def _reveal(self, value):
        self.reveal = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(box, 26, 26)
        p.setClipPath(shape)
        self.sleeping(p, box)
        if self.reveal > 0:
            circle = QPainterPath()
            radius = self.reveal * (box.width() + box.height()) * .6
            circle.addEllipse(QPointF(box.center().x(), box.height() * .44), radius, radius)
            p.setClipPath(shape.intersected(circle))
            self.living(p, box)
            p.setClipPath(shape)
        if self.demo:
            self.sample(p, box)

    def sleeping(self, p, box):
        p.fillRect(box, QColor(T["card"]))
        cx, cy = box.center().x(), box.height() * .40
        drift = 0 if reduced_motion() else 3 * __import__("math").sin(self.t * 1.3)
        p.save()
        p.translate(cx - 22, cy - 8 + drift)
        p.rotate(-10)
        fill = QLinearGradient(-42, -42, 42, 42)
        fill.setColorAt(0, QColor(T["ac2"]))
        fill.setColorAt(1, QColor(T["ac"]).darker(118))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(-42, -42, 84, 84), 26, 26)
        p.restore()
        p.save()
        p.translate(cx + 16, cy + 16 - drift)
        p.rotate(6)
        glass = QColor(T["card"])
        glass.setAlpha(170)
        p.setPen(QPen(QColor(255, 255, 255, 40 if QColor(T["bg"]).lightness() < 128 else 190), 1.2))
        p.setBrush(glass)
        p.drawRoundedRect(QRectF(-44, -44, 88, 88), 26, 26)
        art.hand(p, "wake", QRectF(-30, -30, 60, 60), with_badge=False)
        p.restore()
        text(p, QRectF(0, cy + 82, box.width(), 30), "Visor не запустился" if self.problem else "Visor спит", 20,
             None, 800, True)
        lines = ["Включи и покажи камере ладонь на одну секунду.", "Кадры никуда не уходят и не сохраняются."]
        if self.problem:                # причина бывает длинной: переносим, а не обрезаем
            text(p, QRectF(20, cy + 118, box.width() - 40, 60), self.problem, 13, T["bad"], 500,
                 align=Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap)
            return
        for i, line in enumerate(lines):
            text(p, QRectF(20, cy + 118 + i * 20, box.width() - 40, 20), line, 13, T["mu"], 500, elide=True)

    def living(self, p, box):
        p.fillRect(box, QColor(NIGHT))
        shot = self.engine.shot
        if shot is None:
            text(p, box, "Открываю камеру…", 14, DIM, 600)
            return
        image = self.engine.preview or shot["image"]
        k = max(box.width() / image.width(), box.height() / image.height())
        w, h = image.width() * k, image.height() * k
        frame = QRectF((box.width() - w) / 2, (box.height() - h) / 2, w, h)
        self.frame = frame
        ratio = self.devicePixelRatioF()
        key = (image.cacheKey(), self.width(), self.height(), ratio)
        if key != self.scaled_key:            # кадр приходит реже, чем рисуем: растягиваем его один раз
            self.scaled = image.scaled(round(w * ratio), round(h * ratio), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self.scaled_key = key
        p.drawImage(frame, self.scaled)
        p.fillRect(box, QColor(20, 18, 16, 70))

        def place(x, y):
            return frame.left() + x * frame.width(), frame.top() + y * frame.height()

        if self.engine.settings()["mode"] == "point":
            self.zone(p, place)
        if self.skin is not None and self.skin_shown > 0:
            art.face_mesh(p, self.skin, place, self.skin_shown)
        points = self.points if self.points is not None else shot["points"]
        if shot["points"] is not None:
            art.skeleton(p, points, place)
        second = self.other if self.other is not None else shot.get("other")
        if second is not None:
            art.skeleton(p, second, place)
        self.pill(p, shot)
        self.corner(p)
        share = self.gauge.value
        if share and self.gauge.state:
            centre = QPointF(box.center().x(), box.height() * .5)
            p.setOpacity(min(1.0, share * 8) if not self.gauge.since else 1.0)      # откат тает, а не пропадает
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 18, 16, 170))
            p.drawEllipse(centre, 52, 52)
            art.ring(p, centre, 42, share, 6)
            art.hand(p, art.HOLDS[self.gauge.state], QRectF(centre.x() - 24, centre.y() - 24, 48, 48),
                     with_badge=False)
            p.setOpacity(1)
        hint = ("Покажи ладонь на секунду, чтобы разбудить" if not shot["awake"] else
                "Кулак на секунду: уснуть · Esc или два кулака: выключить")
        self.stats(p, box, self.hint(p, box, hint))

    def hint(self, p, box, words):
        """Подсказка внизу кадра: плашка по мерке своего шрифта, в узком окне в две строки."""
        metrics = QFontMetricsF(face(12, 600))
        lines = wrapped(words, metrics, box.width() - 56)
        wide = max(metrics.horizontalAdvance(line) for line in lines) + 36
        high = 30 if len(lines) == 1 else 14 + 17 * len(lines)
        pill = QRectF((box.width() - wide) / 2, box.height() - 14 - high, wide, high)
        plate(p, pill, QColor(20, 18, 16, 190), 15)
        text(p, pill, "\n".join(lines), 12, "#B8F4F0E9", 600)
        return pill

    def stats(self, p, box, taken):
        """Что на самом деле даёт камера и сколько кадров успеваем разобрать.
        taken — плашка подсказки: если строке рядом с ней тесно, она встаёт выше."""
        width, height = self.engine.full
        camera, work = self.engine.rate
        if not width or not camera:
            return
        words = f"{width}×{height} · {round(camera)} к/с"
        if box.width() > 700:
            words += f" · разбор {round(work)}"
        wide = QFontMetricsF(face(10, 700)).horizontalAdvance(words) + 2
        top = box.height() - 40 if 18 + wide + 10 <= taken.left() else taken.top() - 26
        text(p, QRectF(18, top, wide, 22), words, 10, "#99F4F0E9", 700, align=LEFT)

    def zone(self, p, place):
        x0, y0, x1, y1 = self.engine.settings()["zone"]
        a, b = QPointF(*place(x0, y0)), QPointF(*place(x1, y1))
        box = QRectF(a, b)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1.2, Qt.DashLine))
        p.drawRoundedRect(box, 20, 20)
        p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
        for corner, i, j in ((box.topLeft(), 1, 1), (box.topRight(), -1, 1),
                             (box.bottomLeft(), 1, -1), (box.bottomRight(), -1, -1)):
            path = QPainterPath(corner + QPointF(26 * i, 0))
            path.lineTo(corner + QPointF(12 * i, 0))
            path.quadTo(corner, corner + QPointF(0, 12 * j))
            path.lineTo(corner + QPointF(0, 26 * j))
            p.drawPath(path)
        words = "Тяни рамку: это твой экран"
        wide = QFontMetricsF(face(11, 700)).horizontalAdvance(words) + 24       # целиком, даже у узкой рамки
        left = max(6.0, min(box.center().x() - wide / 2, self.width() - wide - 6))
        label = QRectF(left, box.top() + 10, wide, 24)
        plate(p, label, QColor(20, 18, 16, 180), 12)
        text(p, label, words, 11, INK, 700)

    def corner(self, p):
        """Справа вверху: в тачпаде — что рамка не нужна, в указке — вернуть рамку на место."""
        if self.demo:
            return
        if self.engine.settings()["mode"] == "pad":
            self.chip(p, "Тачпад: веди рукой где удобно", DIM)
        elif self.engine.settings()["mode"] == "media":
            self.chip(p, "Пульт: YouTube и музыка", DIM)
        elif self.away():
            self.chip(p, "Вернуть рамку", INK)

    def chip_box(self, words):
        wide = QFontMetrics(face(12, 800)).horizontalAdvance(words) + 30
        return QRectF(self.width() - 16 - wide, 16, wide, 32)

    def chip(self, p, words, colour):
        box = self.chip_box(words)
        plate(p, box, QColor(20, 18, 16, 180), 16)
        text(p, box, words, 12, colour, 800)

    def away(self):
        return any(abs(a - b) > .005 for a, b in zip(self.engine.settings()["zone"], gestures.DEFAULTS["zone"]))

    # --- рамку тянут мышью ---
    def hit(self, at):
        if (not self.engine.on or self.reveal < 1 or self.frame is None
                or self.engine.settings()["mode"] != "point"):
            return ""
        if not self.demo and self.away() and self.chip_box("Вернуть рамку").contains(at):
            return "reset"
        x0, y0, x1, y1 = self.engine.settings()["zone"]
        f = self.frame
        left, right = f.left() + x0 * f.width(), f.left() + x1 * f.width()
        top, bottom = f.top() + y0 * f.height(), f.top() + y1 * f.height()
        for h, x in (("l", left), ("r", right)):
            for v, y in (("t", top), ("b", bottom)):
                if abs(at.x() - x) <= GRAB and abs(at.y() - y) <= GRAB:
                    return h + v
        return "move" if left <= at.x() <= right and top <= at.y() <= bottom else ""

    def limit(self):
        """Видимая часть кадра в его долях: камера шире окна обрезается по краям."""
        f = self.frame
        return (max(0.0, -f.left() / f.width()) + .01, max(0.0, -f.top() / f.height()) + .01,
                min(1.0, (self.width() - f.left()) / f.width()) - .01,
                min(1.0, (self.height() - f.top()) / f.height()) - .01)

    def mousePressEvent(self, event):
        what = self.hit(event.position()) if event.button() == Qt.LeftButton else ""
        if what == "reset":
            self.engine.set("zone", list(gestures.DEFAULTS["zone"]))
        elif what:
            self.grab = (what, event.position(), list(self.engine.settings()["zone"]))
        self.update()

    def mouseMoveEvent(self, event):
        if self.grab:
            what, start, zone = self.grab
            d = event.position() - start
            self.engine.apply("zone", dragged(zone, what, d.x() / self.frame.width(), d.y() / self.frame.height(),
                                              self.limit()))
            self.update()
            return
        what = self.hit(event.position())
        if what:
            self.setCursor(CURSORS[what])
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, _):
        if self.grab:
            self.grab = None
            self.engine.set("zone", list(self.engine.settings()["zone"]))

    def pill(self, p, shot):
        words = WORDS.get(shot["state"], WORDS["move"])[0]
        p.setFont(face(12, 800))
        box = QRectF(16, 16, p.fontMetrics().horizontalAdvance(words) + 44, 32)
        plate(p, box, QColor(20, 18, 16, 180), 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ok"] if shot["awake"] and shot["state"] != "pause" else T["mu"]))
        p.drawEllipse(QPointF(box.left() + 17, box.center().y()), 4, 4)
        text(p, box.adjusted(29, 0, -6, 0), words, 12, INK, 800, align=LEFT)

    def sample(self, p, box):
        key, title, note = next(g for g in art.GESTURES if g[0] == self.demo)
        card = QRectF(box.right() - 196, 16, 180, 188)
        plate(p, card, T["card"], 22)
        art.hand(p, key, QRectF(card.center().x() - 46, card.top() + 22, 92, 92), self.t)
        text(p, QRectF(card.left(), card.top() + 130, card.width(), 20), title, 14, None, 800)
        text(p, QRectF(card.left() + 8, card.top() + 152, card.width() - 16, 18), note, 11, T["mu"], 500, elide=True)


class GlassSlider(QAbstractSlider):
    """Ползунок «Стекло»."""

    def __init__(self, name, value, parent):
        super().__init__(parent)
        self.setOrientation(Qt.Horizontal)
        self.setRange(0, 100)
        self.setValue(round(value * 100))
        self.setSingleStep(5)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.grip = False

    def _at(self, x):
        self.setValue(round(100 * (x - 15) / max(self.width() - 30, 1)))

    def mousePressEvent(self, event):
        self.grip = True
        self._at(event.position().x())
        self.update()

    def mouseMoveEvent(self, event):
        if self.grip:
            self._at(event.position().x())

    def mouseReleaseEvent(self, _):
        self.grip = False
        self.sliderReleased.emit()
        self.update()

    def sliderChange(self, change):
        super().sliderChange(change)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        share = self.value() / 100
        line = QRectF(0, self.height() / 2 - 2, self.width(), 4)
        plate(p, line, T["soft"], 2)
        x = 15 + share * (self.width() - 30)
        plate(p, QRectF(line.left(), line.top(), x, 4), T["ac"], 2)
        grow = 2 if self.grip or self.hasFocus() else 0
        glass_lens(p, QRectF(x - 15 - grow, self.height() / 2 - 10 - grow / 2, 30 + grow * 2, 20 + grow), 10)


class Keep(QAbstractButton):
    """«Оставлять в фоне»: закрыл окно LOVI, а рука всё ещё работает."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setText("Оставлять в фоне")
        self.setAccessibleName(self.text())
        self.setToolTip("Закроешь окно LOVI, а Visor продолжит работать. Вернуться: нажми на чёлку вверху экрана.")
        self.setFixedSize(198, 40)
        self.switch = Switch(self)
        self.switch.setGeometry(self.width() - 56, 6, 48, 28)
        self.switch.setFocusPolicy(Qt.NoFocus)
        self.switch.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.toggled.connect(self.switch.setChecked)

    def paintEvent(self, _):
        p = painter(self)
        plate(p, QRectF(self.rect()), cool(), 20)
        if self.hasFocus():
            edge(p, QRectF(self.rect()), 20, 1.0)
        text(p, QRectF(16, 0, 130, self.height()), self.text(), 13, None, 700, align=LEFT)


class Bar(QWidget):
    """Низ вкладки «Камера»: режим, плавность, скорость, калибровка."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        settings = page.engine.settings()
        self.mode = GlassSegmented((("pad", "Тачпад"), ("point", "Указка"), ("media", "Пульт")),
                                   settings["mode"], 86, 34)
        self.mode.setParent(self)
        self.mode.changed.connect(self.pick_mode)
        self.smooth = GlassSlider("Плавность", settings["smooth"], self)
        self.speed = GlassSlider("Скорость", settings["speed"], self)
        for key, slider in (("smooth", self.smooth), ("speed", self.speed)):
            slider.valueChanged.connect(lambda v, key=key: page.engine.apply(key, v / 100))
            slider.sliderReleased.connect(lambda key=key, slider=slider: page.engine.set(key, slider.value() / 100))
            slider.actionTriggered.connect(lambda _=0, key=key, slider=slider: QTimer.singleShot(0, lambda: page.engine.set(key, slider.value() / 100)))
        self.calibrate = button("Калибровка", "soft", page.calibrate)
        self.calibrate.setParent(self)
        self.calibrate.setFixedSize(122, 34)
        self.calibrate.setStyleSheet(f"QPushButton {{ background: {T['soft']}; color: {T['fg']}; border-radius: 17px; "
                                     "min-height: 34px; max-height: 34px; padding: 0; font-size: 13px; font-weight: 700; }")
        self.labels = []

    def pick_mode(self, key):
        self.page.engine.set("mode", key)
        self.page.rows.use(key)
        self.page.cards.items = art.MEDIA if key == "media" else art.GESTURES
        self.resizeEvent(None)
        self.update()
        self.page.view.update()

    def resizeEvent(self, _):
        mode = self.page.engine.settings()["mode"]
        pointing = mode == "point"
        self.calibrate.setVisible(pointing)        # в тачпаде настраивать нечего
        for slider in (self.smooth, self.speed):
            slider.setVisible(mode != "media")     # в пульте курсора нет
        self.mode.move(8, 7)
        self.calibrate.move(self.width() - 130, 7)
        left, right = 8 + self.mode.width() + 18, self.width() - (148 if pointing else 16)
        half = (right - left - 14) / 2
        self.labels = []
        if mode == "media":
            self.labels.append((QRectF(left, 0, max(0.0, self.width() - left - 14), BAR),
                                "Ладонь, большой палец и взмахи управляют плеером"))
            return
        for i, (words, slider) in enumerate((("Плавность", self.smooth), ("Скорость", self.speed))):
            x = left + i * (half + 14)
            named = half >= 150
            if named:
                self.labels.append((QRectF(x, 0, 74, BAR), words))
            used = 76 if named else 0
            slider.setToolTip(words)
            slider.setGeometry(int(x + used), 12, int(min(half - used, 150)), 24)

    def paintEvent(self, _):
        p = painter(self)
        plate(p, QRectF(self.rect()), T["card"], BAR / 2)
        for box, words in self.labels:
            text(p, box, words, 12, T["mu"], 700, align=LEFT, elide=True)


class Cards(QWidget):
    """Вкладка «Жесты»: по карточке на жест, руки двигаются так, как их надо показывать."""
    COLUMNS = 5

    def __init__(self, parent):
        super().__init__(parent)
        self.t, self.over, self.born = 0.0, -1, 0.0
        self.page = parent
        self.items = art.GESTURES
        self.setMouseTracking(True)
        self.setAccessibleName("Все жесты")

    def entries(self):
        """Родные жесты, свои и плитка «добавить»."""
        kept = self.page.engine.settings()["custom"]
        out = [*self.items, *(("own", one) for one in kept)]
        if len(kept) < custom.LIMIT:
            out.append(("plus",))
        return out

    def box(self, i):
        columns = self.COLUMNS
        rows = max(2, math.ceil(len(self.entries()) / columns))
        wide = (self.width() - (columns - 1) * 12) / columns
        high = min(196, (self.height() - 40 - (rows - 1) * 12) / rows)
        return QRectF((i % columns) * (wide + 12), (i // columns) * (high + 12), wide, high)

    def mouseMoveEvent(self, event):
        entries = self.entries()
        self.over = next((i for i in range(len(entries)) if self.box(i).contains(event.position())), -1)
        hand = 0 <= self.over < len(entries) and entries[self.over][0] in art.OWN
        self.setCursor(Qt.PointingHandCursor if hand else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        entries = self.entries()
        i = next((i for i in range(len(entries)) if self.box(i).contains(event.position())), -1)
        if i < 0 or event.button() not in (Qt.LeftButton, Qt.RightButton):
            return
        if entries[i][0] == "plus":
            self.page.teach_gesture()
        elif entries[i][0] == "own":
            one = entries[i][1]
            box = menu(self, [("Сменить действие", lambda: self.page.teach_gesture(one)),
                              ("Удалить жест", lambda: self.drop(one))])
            box.popup(event.globalPosition().toPoint())

    def drop(self, one):
        engine = self.page.engine
        engine.set("custom", [other for other in engine.settings()["custom"] if other["id"] != one["id"]])
        self.update()

    def leaveEvent(self, _):
        self.over = -1

    def paintEvent(self, _):
        p = painter(self)
        since = time.monotonic() - self.born
        entries = self.entries()
        names = self.page.engine.scenarios() if any(e[0] == "own" for e in entries) else []
        for i, entry in enumerate(entries):
            key = entry[0]
            share = 1.0 if reduced_motion() else min(max((since - i * .045) / .4, 0), 1)
            share = 1 - (1 - share) ** 3
            box = self.box(i).translated(0, 16 * (1 - share) - (4 if i == self.over else 0))
            p.setOpacity(share)
            plate(p, box, T["card"], 22)
            if i == self.over:
                edge(p, box, 22)
            side = min(88, box.height() - 82)
            icon = QRectF(box.center().x() - side / 2, box.top() + 18, side, side)
            if key == "plus":
                title, note = "Свой жест", "покажи и назначь действие"
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawEllipse(icon.center(), side * .34, side * .34)
                p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
                reach = side * .14
                p.drawLine(icon.center() - QPointF(reach, 0), icon.center() + QPointF(reach, 0))
                p.drawLine(icon.center() - QPointF(0, reach), icon.center() + QPointF(0, reach))
            elif key == "own":
                title, note = custom.title(entry[1]["action"], names), "свой жест: держать полсекунды"
                art.dots(p, icon, entry[1]["dots"])
            else:
                title, note = entry[1], entry[2]
                art.hand(p, key, icon, self.t + i * .17)
            if key in ("wake", "sleep", "shush"):
                art.ring(p, QPointF(box.right() - 24, box.top() + 24), 9, max(0.0, min(((self.t % 2.6) - .5) / 1.2, 1)), 3,
                         T["soft"])
            text(p, QRectF(box.left() + 14, box.bottom() - 48, box.width() - 28, 20), title, 14, None, 800, align=LEFT)
            text(p, QRectF(box.left() + 14, box.bottom() - 28, box.width() - 28, 18), note, 11, T["mu"], 500,
                 align=LEFT, elide=True)
        p.setOpacity(1)
        bottom = self.box(len(entries) - 1).bottom()
        words = ("Пульт жмёт клавиши плеера: окно YouTube должно быть активным. Лайк и дизлайк только на Windows"
                 if self.items is art.MEDIA else
                 "Щёлкни по своей карточке, чтобы сменить действие или удалить жест")
        text(p, QRectF(0, bottom + 14, self.width(), 20), words, 12, T["mu"], 500, elide=True)


class Settings(QWidget):
    """Вкладка «Настройки»: две колонки тумблеров и выбор камеры."""
    LEFT_ROWS = (("freeze", "Замри при клике", "Пока пальцы смыкаются, курсор стоит"),
                 ("snipe", "Снайпер", "Отведи большой палец: курсор в 4 раза медленнее"),
                 ("ring", "Кольцо у курсора", "Показывает, как смыкаются пальцы"),
                 ("sound", "Звук щипка", "Тихий щелчок на клик"))
    RIGHT_ROWS = (("shush", "Жест «тсс»", "Палец к губам выключает и возвращает звук"),
                  ("yield", "Уступать настоящей мыши", "Тачпад и Указка ждут, пока ты её ведёшь"),
                  ("nap", "Засыпать без руки", "Через 2 минуты тишины"),
                  ("", "Паника", "Выключает сразу: Esc или два кулака"),
                  ("camera", "Камера", ""))
    ROW = 58
    TITLES = ("Мышь", "Чтобы не срабатывало само")
    SIGNS = {"freeze": "flake", "snipe": "aim", "ring": "halo", "sound": "bell", "yield": "mouse",
             "nap": "moon", "": "power", "camera": "cam", "magnet": "magnet", "shush": "sound"}
    MAGNET = (("magnet", "Магнит", "Слегка подтягивает курсор к кнопкам"),)

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.arrange_rows()
        settings = page.engine.settings()
        self.tall = 52 + self.ROW * max(len(self.LEFT_ROWS), len(self.RIGHT_ROWS))
        self.switches, self.buttons = {}, {}
        for key, title, _note in (*self.LEFT_ROWS, *self.RIGHT_ROWS):
            if key in settings and isinstance(settings[key], bool):
                item = Switch(self)
                item.setChecked(settings[key])
                item.setAccessibleName(title)
                item.toggled.connect(lambda on, key=key: page.engine.set(key, on))
                self.switches[key] = item
        self.make_buttons()

    def arrange_rows(self):
        if magnet.AVAILABLE:
            self.LEFT_ROWS = (*self.LEFT_ROWS[:2], *self.MAGNET, *self.LEFT_ROWS[2:])

    def make_buttons(self):
        self.camera = self.pill(self.choose, "Выбрать камеру")
        self.buttons["camera"] = self.camera

    def pill(self, action, name):
        """Небольшая кнопка в строке."""
        item = button("", "soft", action)
        item.setParent(self)
        item.setAccessibleName(name)
        item.setStyleSheet(f"QPushButton {{ background: {T['soft']}; color: {T['fg']}; border-radius: 16px; "
                           "min-height: 32px; max-height: 32px; padding: 0 12px; font-size: 12px; font-weight: 700; }")
        return item

    def note(self, key, words):
        """Пояснение строки; вкладка «Лицо» меняет его на ходу."""
        return words

    def columns(self):
        wide = min(self.width(), 880)
        left = (self.width() - wide) / 2
        half = (wide - 14) / 2
        return QRectF(left, 0, half, self.tall), QRectF(left + half + 14, 0, half, self.tall)

    def row(self, column, i):
        return QRectF(column.left() + 16, column.top() + 46 + i * self.ROW, column.width() - 32, self.ROW)

    def name_camera(self):
        found = eng.cameras()
        wanted = self.page.engine.settings()["camera"]
        name = next((n for k, n in found if k == wanted), "Как в системе" if found else "Не найдена")
        metrics = self.camera.fontMetrics()
        self.camera.setText(metrics.elidedText(name, Qt.ElideRight, 130) + "  ▾")
        self.camera.adjustSize()
        self.place()

    def choose(self):
        entries = [("Как в системе", lambda: self.pick(""))]
        entries += [(name, lambda key=key: self.pick(key)) for key, name in eng.cameras()]
        drop_menu(self.camera, entries)

    def pick(self, key):
        self.page.engine.set("camera", key)
        self.name_camera()

    def place(self):
        for rows, column in zip((self.LEFT_ROWS, self.RIGHT_ROWS), self.columns()):
            for i, (key, *_rest) in enumerate(rows):
                box = self.row(column, i)
                if key in self.switches:
                    self.switches[key].move(int(box.right() - 48), int(box.center().y() - 14))
                elif key in self.buttons:
                    item = self.buttons[key]
                    item.move(int(box.right() - item.width()), int(box.center().y() - 16))

    def resizeEvent(self, _):
        self.place()

    def paintEvent(self, _):
        p = painter(self)
        for title, rows, column in zip(self.TITLES, (self.LEFT_ROWS, self.RIGHT_ROWS), self.columns()):
            plate(p, column, T["card"], 22)
            text(p, QRectF(column.left() + 16, column.top() + 12, column.width() - 32, 26), title, 15, None, 800, True,
                 align=LEFT)
            for i, (key, name, note) in enumerate(rows):
                box = self.row(column, i)
                if i:
                    p.setPen(QPen(QColor(T["line"]), 1))
                    p.drawLine(box.topLeft(), box.topRight())
                tile(p, self.SIGNS[key], box.left(), box.center().y() - 16)
                left = box.left() + 44
                room = box.right() - left - (self.buttons[key].width() + 10 if key in self.buttons else 62)
                note = self.note(key, note)
                if not note:
                    text(p, QRectF(left, box.top(), room, box.height()), name, 13, None, 800, align=LEFT)
                    continue
                text(p, QRectF(left, box.center().y() - 18, room, 18), name, 13, None, 800, align=LEFT)
                text(p, QRectF(left, box.center().y() + 1, room, 17), note, 11, T["mu"], 500, align=LEFT,
                     elide=True)


class Face(Settings):
    """Вкладка «Лицо»: кого узнавать и что делать самому."""
    TITLES = ("Узнавать тебя", "Делать само")
    LEFT_ROWS = (("owner", "Твоё лицо", "Пока не знаю тебя"),
                 ("onlyme", "Только мои руки", "Чужие жесты не считаются"),
                 ("eyes", "Глазки в чёлке", "Повторяют поворот твоей головы"),
                 ("nod", "Кивок", "Кивни, чтобы открыть размытый экран"))
    RIGHT_ROWS = (("lock", "Замок, когда ушёл", "30 секунд без тебя, с отсчётом в чёлке"),
                  ("blur", "Чужой взгляд", "Размыть экран, если за плечом кто-то есть"),
                  ("pause", "Отвернулся: пауза", "Вернёшься, и заиграет дальше"),
                  ("screens", "Два монитора", "Повернул голову: курсор там"))
    SIGNS = {"owner": "face", "onlyme": "shield", "eyes": "spark", "nod": "nod", "lock": "lock", "blur": "eye",
             "pause": "pause", "screens": "pc"}

    def __init__(self, page):
        super().__init__(page)
        page.engine.learned.connect(self.learned)
        page.engine.broke.connect(self.broke)
        self.failed, self.problem = False, ""
        self.name_button()

    def arrange_rows(self):
        if not sound.AVAILABLE:             # без Windows не узнать, играет ли что-то
            self.RIGHT_ROWS = tuple(row for row in self.RIGHT_ROWS if row[0] != "pause")

    def make_buttons(self):
        self.remember = self.pill(self.press, "Запомнить моё лицо")
        self.buttons["owner"] = self.remember

    def press(self):
        engine = self.page.engine
        self.failed, self.problem = False, ""
        if engine.settings()["owner"]:
            engine.forget()
        else:
            self.page.remember_face()       # камера включится сама, обучение рукам тут ни при чём
        self.name_button()

    def broke(self, words):
        self.problem = words
        self.update()

    def learned(self, ok):
        self.failed = not ok
        self.name_button()

    def name_button(self):
        known = bool(self.page.engine.settings()["owner"])
        busy = self.page.engine.enrolling() is not None
        self.remember.setText("Смотрю…" if busy else "Забыть меня" if known else "Запомнить меня")
        self.remember.setEnabled(not busy)
        self.remember.adjustSize()
        self.place()
        self.update()

    def note(self, key, words):
        engine = self.page.engine
        if key == "owner":
            if self.problem:
                return self.problem
            share = engine.enrolling()
            if share is not None:
                return f"Запоминаю: {share}%"
            if engine.settings()["owner"]:
                if not engine.settings()["views"]:          # запомнен по-старому, только прямо
                    return "Помню только прямо: забудь и запомни снова"
                return "Помню: только числа, без снимков"
            return "Не вышло: сядь ближе и на свет" if self.failed else words
        if key == "screens" and not engine.sides():
            return "Нужен второй монитор"
        return words


class VisorPage(FullPage):
    key, title, empty = "visor", "Visor", ""
    want, least = (1180, 780), (1000, 660)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.engine = eng.shared(box.host)
        self.overlay = Overlay(self.engine, self.come_back)
        self.calibration = None
        self.tab = GlassSegmented((("cam", "Камера"), ("ges", "Жесты"), ("face", "Лицо"), ("set", "Настройки")), "cam",
                                  104, 34)
        self.tab.setParent(self)
        self.tab.changed.connect(self.show_tab)
        self.keep = Keep(self)
        self.keep.setChecked(self.engine.settings()["background"])
        self.keep.toggled.connect(lambda on: self.engine.set("background", on))
        self.go = GoButton(self)
        self.go.clicked.connect(self.toggle)
        self.rows = Rows(self)
        self.view = View(self, self.engine)
        self.rows.pointed.connect(self.demo)
        self.bar = Bar(self)
        self.cards = Cards(self)
        if self.engine.settings()["mode"] == "media":
            self.rows.use("media")
            self.cards.items = art.MEDIA
        self.settings = Settings(self)
        self.engine.look_screens()
        self.faces = Face(self)
        self.lesson = self.teaching = self.faceid = None
        self.study = button("Обучение", "soft", self.teach)
        self.study.setParent(self)
        self.study.setAccessibleName("Пройти обучение")
        self.study.setFixedSize(92, 26)
        self.study.setStyleSheet(f"QPushButton {{ background: {T['soft']}; color: {T['fg']}; border-radius: 13px; "
                                 "min-height: 26px; max-height: 26px; padding: 0; font-size: 11px; font-weight: 800; }")
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.ticked = time.monotonic()
        self.clock.timeout.connect(self.tick)
        self.born = time.monotonic()
        self.engine.changed.connect(self.switched)
        self.engine.broke.connect(self.failed)
        self.engine.seen.connect(self.seen)
        self.arrange()
        self.show_tab("cam")
        self.switched(self.engine.on)

    # --- раскладка ---
    def arrange(self):
        if not hasattr(self, "settings"):
            return
        if not self.back_btn.isHidden():
            self.back_btn.setGeometry()
        width, height = self.width(), self.height()
        top = TOP + HEAD
        middle = max((width - self.tab.width()) // 2, SIDE + 200)
        self.tab.move(middle, TOP + 3)
        self.keep.move(width - SIDE - self.keep.width(), TOP + 1)
        self.keep.setVisible(width - SIDE - self.keep.width() > middle + self.tab.width() + 8)
        self.go.move(SIDE, top)
        self.study.move(SIDE + COLUMN - self.study.width(), top + 52)
        self.rows.setGeometry(SIDE, top + 82, COLUMN, max(0, height - top - 82 - GAP))
        left = SIDE + COLUMN + GAP
        self.view.setGeometry(QRect(left, top, width - left - SIDE, height - top - BAR - 2 * GAP))
        self.bar.setGeometry(left, height - BAR - GAP, width - left - SIDE, BAR)
        body = QRect(SIDE, top + 2, width - 2 * SIDE, height - top - GAP - 2)
        self.cards.setGeometry(body)
        self.settings.setGeometry(body.adjusted(0, 6, 0, 0))
        self.faces.setGeometry(body.adjusted(0, 6, 0, 0))
        if self.lesson is not None:
            self.lesson.setGeometry(self.lesson_box())
        if self.teaching is not None:
            self.teaching.setGeometry(self.lesson_box())
        if self.faceid is not None:
            self.faceid.setGeometry(self.lesson_box())

    def paintEvent(self, _):
        p = painter(self)
        text(p, QRectF(SIDE + 52, TOP - 1, 150, 26), "Visor", 20, None, 800, True, align=LEFT)
        text(p, QRectF(SIDE + 52, TOP + 24, 190, 16), "Рука вместо мыши", 11, T["mu"], 500, align=LEFT)
        if self.tab.key() == "cam":
            text(p, QRectF(SIDE + 6, TOP + HEAD + 56, COLUMN - 100, 18), "Жесты · наведи, покажу", 11, T["mu"], 700,
                 align=LEFT)

    def show_tab(self, key):
        if getattr(self, "teaching", None) is not None:
            self.teaching.quit()
        if getattr(self, "faceid", None) is not None:
            self.faceid.quit()
        for item in (self.go, self.study, self.rows, self.view, self.bar):
            item.setVisible(key == "cam")
        self.cards.setVisible(key == "ges")
        self.settings.setVisible(key == "set")
        self.faces.setVisible(key == "face")
        if key == "face":
            self.engine.look_screens()
            self.faces.name_button()
        if key == "ges":
            self.cards.born = time.monotonic()
        if key == "set":
            self.settings.name_camera()
        self.update()

    # --- работа ---
    # --- обучение ---
    def teach_gesture(self, one=None):
        """Записать свой жест или сменить ему действие."""
        if self.teaching is not None or self.lesson is not None:
            return
        self.free_camera()
        self.teaching = Teach(self, self.engine, self.gesture_taught, one)
        self.teaching.setGeometry(self.lesson_box())
        self.teaching.show()
        self.teaching.raise_()
        self.teaching.setFocus()

    def gesture_taught(self):
        screen, self.teaching = self.teaching, None
        if screen is not None:
            screen.hide()
            screen.deleteLater()
        self.cards.update()

    def remember_face(self):
        """Окно «Запомнить меня» поверх страницы."""
        if self.faceid is not None or self.lesson is not None or self.teaching is not None:
            return
        self.faceid = FaceID(self, self.engine, self.face_done)
        self.faceid.setGeometry(self.lesson_box())
        self.faceid.show()
        self.faceid.raise_()
        self.faceid.setFocus()

    def face_done(self):
        window, self.faceid = self.faceid, None
        if window is not None:
            window.hide()
            window.deleteLater()
        self.faces.name_button()

    def lesson_box(self):
        return QRect(0, TOP - 8, self.width(), self.height() - TOP + 8)

    def teach(self):
        """Обучение поверх страницы: само один раз, в первый, дальше только по кнопке."""
        if self.lesson is not None:
            return
        self.free_camera()
        self.lesson = Lesson(self, self.engine, self.taught)
        self.lesson.setGeometry(self.lesson_box())
        self.lesson.show()
        self.lesson.raise_()
        self.lesson.setFocus()

    def taught(self, passed):
        lesson, self.lesson = self.lesson, None
        if not self.engine.settings()["offered"]:
            self.engine.set("offered", True)        # прошёл, отложил или закрыл: больше не навязываемся
        if lesson is not None:
            lesson.shutdown()
            lesson.hide()
            lesson.deleteLater()
        self.update()

    def fresh(self):
        settings = self.engine.settings()
        return not (settings["taught"] or settings["offered"])

    def free_camera(self):
        """Камеру брали только ради лица: для руки включаем заново, по-настоящему."""
        if self.engine.borrowed:
            self.engine.stop()

    def toggle(self):
        self.free_camera()
        if not self.engine.on and self.fresh():
            return self.teach()
        if self.engine.on:
            self.engine.stop()
        else:
            self.view.problem = ""
            self.engine.start()

    def switched(self, on):
        self.go.set_on(on and not self.engine.borrowed)      # для лица камера горит, а Visor не включён
        self.view.wake(on)
        if not on and self.teaching is not None and self.teaching.one is None:
            self.teaching.quit()        # Esc посреди записи жеста
        if not on and self.lesson is not None and self.lesson.stage == "steps":
            self.taught(False)          # Esc или два кулака посреди урока
        if not on:
            self.rows.active = ""
            if self.calibration is not None:
                self.calibration.close()
        self.rows.update()

    def failed(self, words):
        self.view.problem = words
        self.view.update()
        if not self.isVisible():
            self.box.host.notice(words)

    def seen(self, shot):
        if not self.engine.on:
            return
        state = shot["state"]
        active = state if state in ("move", "click", "right", "drag", "scroll", "snipe") else {
            "played": "play", "liked": "like", "disliked": "dislike", "volume": "volume"}.get(state, "")
        if active != self.rows.active:
            self.rows.active = active
            self.rows.update()

    def tick(self):
        now = time.monotonic()
        t = now - self.born
        dt, self.ticked = now - self.ticked, now
        if self.cards.isVisible():
            self.cards.t = t
            self.cards.update()
        if self.faces.isVisible():
            self.faces.name_button()
        if self.view.isVisible():
            self.view.t = self.rows.t = t
            self.view.advance(dt)
            self.view.update()
            if self.rows.active or self.rows.over >= 0:
                self.rows.update()

    def demo(self, key):
        self.view.demo = key
        self.view.update()

    def calibrate(self):
        self.free_camera()
        if self.fresh():
            return self.teach()
        if not self.engine.on:
            self.engine.start()
        if not self.engine.on:
            return
        self.calibration = Calibration(self.engine, lambda zone: self.engine.set("zone", zone))
        self.calibration.setAttribute(Qt.WA_DeleteOnClose)
        self.calibration.destroyed.connect(lambda: setattr(self, "calibration", None))
        self.calibration.open()

    def come_back(self):
        """Нажали на чёлку: вернуть окно LOVI на эту страницу."""
        host = self.box.host
        host.showNormal()
        host.raise_()
        host.activateWindow()
        from ..island import TOOLS
        host.set_section(TOOLS)
        self.box.open("visor")

    # --- интерфейс страницы инструмента ---
    def showEvent(self, event):
        self.engine.watching = True
        self.clock.start()
        super().showEvent(event)
        if self.fresh() and not self.engine.on and not event.spontaneous():
            QTimer.singleShot(450, self.greet)

    def greet(self):
        if self.isVisible() and self.fresh() and not self.engine.on:
            self.teach()

    def hideEvent(self, event):
        if not hasattr(self, "faces"):      # страницу прячут ещё из конструктора
            return super().hideEvent(event)
        self.engine.watching = False
        self.clock.stop()
        if self.lesson is not None and not event.spontaneous():     # ушли со страницы, а не свернули окно
            self.lesson.quit()
        if self.teaching is not None and not event.spontaneous():
            self.teaching.quit()
        if self.faceid is not None and not event.spontaneous():
            self.faceid.quit()
        super().hideEvent(event)

    def status(self):
        return "Рука вместо мыши"

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return self.engine.on

    def retheme(self):
        super().retheme()
        for item in (self.view, self.rows, self.bar, self.cards, self.settings, self.faces, self.go, self.keep):
            item.update()

    def shutdown(self):
        if self.faceid is not None:
            self.faceid.quit()
        self.engine.stop()
        self.overlay.close()
        for signal, slot in ((self.engine.changed, self.switched), (self.engine.broke, self.failed),
                             (self.engine.seen, self.seen), (self.engine.changed, self.overlay.switch),
                             (self.engine.seen, self.overlay.take),
                             (self.engine.learned, self.faces.learned)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
