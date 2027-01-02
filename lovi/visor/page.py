"""Visor: рука вместо мыши. Вкладки «Камера», «Жесты» и «Настройки»; пока включён, сверху экрана чёлка."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QAbstractSlider, QFileDialog, QWidget

from .flash import Flash
from ..cutoutparts import Switch
from ..prefs.kit import tile
from ..showcase import GlassSegmented, glass_lens
from ..smart import halt
from ..studio import SIDE, TOP, FullPage, drop_menu, face, menu, text
from ..toolparts import painter
from ..voiceparts import cool
from ..voiceparts import Marked
from ..widgets import T, animate, button, raised, reduced_motion
from . import art, custom, engine as eng, sound, window
from .faceid import FaceID
from .lesson import Lesson
from .teach import Teach
from .notch import WORDS
from .overlay import Overlay

LEFT = Qt.AlignLeft | Qt.AlignVCenter
HEAD, COLUMN, GAP, BAR = 58, 262, 16, 48
NIGHT, INK, DIM = "#201d1a", "#F4F0E9", "#99F4F0E9"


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


def edge(p, box, radius, alpha=.55, width=1.6):
    colour = QColor(T["ac"])
    colour.setAlphaF(alpha)
    p.setPen(QPen(colour, width))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius - 1, radius - 1)


class GoButton(QAbstractButton):
    """«Захват»: уголки камеры. Под мышью рамка сканирует, по нажатию ловит в кадр и заливается."""

    def __init__(self, parent):
        super().__init__(parent)
        self.on = False
        self.grip, self.since = 0.0, 0.0        # 0 — уголки свободны, 1 — поймали; когда навели мышь
        self.move_ = None
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.update)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)                    # после щелчка мышью обводка фокуса не остаётся
        self.set_on(False)

    def set_on(self, on):
        changed, self.on = on != self.on, on
        self.setText("Выключить Visor" if on else "Включить Visor")
        self.setAccessibleName(self.text())
        self.setFixedSize(196, 48)
        if on:
            self.clock.stop()
        if changed:
            goal = 1.0 if on else 0.0
            if reduced_motion() or not self.isVisible():
                self.grip = goal
            else:
                self.move_ = animate(self, self.grip, goal, 320, self._grip, QEasingCurve.OutBack)
        self.update()

    def _grip(self, value):
        self.grip = value
        self.update()

    def enterEvent(self, _):
        self.since = time.monotonic()
        if not self.on and not reduced_motion():
            self.clock.start()
        self.update()

    def leaveEvent(self, _):
        self.clock.stop()
        self.update()

    def hideEvent(self, _):
        self.clock.stop()

    def paintEvent(self, _):
        p = painter(self)
        grip = min(1.0, max(0.0, self.grip))
        whole = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        box = whole.adjusted(5, 5, -5, -5)
        if self.isDown():
            box = box.adjusted(2, 1, -2, -1)
        fill = QColor(T["ac2" if self.underMouse() and self.on else "ac"])
        fill.setAlphaF(.14 + .86 * grip)
        plate(p, box, fill, 11)
        if self.clock.isActive():                                  # луч ходит туда и обратно
            share = (1 - math.cos((time.monotonic() - self.since) * math.pi / 1.2)) / 2
            x = box.left() + 6 + (box.width() - 14) * share
            glow = QColor(T["ac"])
            for wide, alpha in ((10, .10), (6, .20), (2, 1.0)):
                glow.setAlphaF(alpha)
                plate(p, QRectF(x + 1 - wide / 2, box.top() + 5, wide, box.height() - 10), glow, 1)
        # уголки: под мышью расходятся, после захвата остаются раскрытыми
        gap = 0.0 if self.underMouse() else 2.5 * (1 - self.grip)
        frame = whole.adjusted(gap, gap, -gap, -gap)
        arm, round_ = 13.0, 9.0
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for x, sx in ((frame.left(), 1), (frame.right(), -1)):
            for y, sy in ((frame.top(), 1), (frame.bottom(), -1)):
                corner = QPainterPath(QPointF(x, y + sy * arm))
                corner.lineTo(x, y + sy * round_)
                corner.quadTo(QPointF(x, y), QPointF(x + sx * round_, y))
                corner.lineTo(x + sx * arm, y)
                p.drawPath(corner)
        if self.hasFocus():
            edge(p, box, 11, 1.0)
        ink = T["on"] if grip > .5 else T["fg"]
        text(p, box, self.text(), 13, ink, 800, True)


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
        self.skin_age, self.skin_gone = 0.0, math.inf   # сколько собирается и сколько лица не видно
        self.scaled, self.scaled_key = None, None
        self.frame = None                       # где лежит кадр
        self.gauge, self.other = art.Gauge(), None
        self.setMouseTracking(True)
        self.setAccessibleName("Камера Visor")

    def advance(self, dt):
        """Шаг экрана: скелет идёт к точкам последнего кадра, чтобы не прыгать с частотой камеры."""
        shot = self.engine.shot
        self.gauge.feed(shot)
        self.gauge.step()
        mesh = self.engine.skin_now() if shot and shot.get("skin") is not None else None
        mesh = shot.get("skin") if shot and mesh is None else mesh
        if mesh is not None:
            fresh = self.skin is None or self.skin_shown <= 0
            self.skin = mesh.copy() if fresh else art.steady(self.skin, mesh, dt)
            # собираем заново после включения камеры или долгого отсутствия, а не после руки у лица
            self.skin_age = 0.0 if self.skin_gone > 3 else self.skin_age + dt
            self.skin_gone = 0.0
        else:
            self.skin_gone += dt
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
        self.skin_gone = math.inf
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
        drift = 0 if reduced_motion() else 3 * math.sin(self.t * 1.3)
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

        if self.skin is not None and self.skin_shown > 0:
            art.face_mesh(p, self.skin, place, self.skin_shown,
                          None if reduced_motion() else self.skin_age)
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

    def corner(self, p):
        """Справа вверху: какой режим и что в нём делать. Под ним — если мешает свет."""
        dim = (self.engine.shot or {}).get("dim")
        if dim and not self.demo:
            box = self.chip_box(dim).translated(0, 40)
            plate(p, box, QColor(20, 18, 16, 180), 16)
            text(p, box, dim, 12, "#FFD27A", 800)
        if not self.demo:
            self.chip(p, "Пульт: YouTube и музыка" if self.engine.settings()["mode"] == "media"
                      else "Тачпад: веди рукой где удобно", DIM)

    def chip_box(self, words):
        wide = QFontMetrics(face(12, 800)).horizontalAdvance(words) + 30
        return QRectF(self.width() - 16 - wide, 16, wide, 32)

    def chip(self, p, words, colour):
        box = self.chip_box(words)
        plate(p, box, QColor(20, 18, 16, 180), 16)
        text(p, box, words, 12, colour, 800)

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
    """Низ вкладки «Камера»: режим, плавность, скорость."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        settings = page.engine.settings()
        self.mode = GlassSegmented((("pad", "Тачпад"), ("media", "Пульт")),
                                   settings["mode"], 86, 34)
        self.mode.setParent(self)
        self.mode.changed.connect(self.pick_mode)
        self.smooth = GlassSlider("Плавность", settings["smooth"], self)
        self.speed = GlassSlider("Скорость", settings["speed"], self)
        for key, slider in (("smooth", self.smooth), ("speed", self.speed)):
            slider.valueChanged.connect(lambda v, key=key: page.engine.apply(key, v / 100))
            slider.sliderReleased.connect(lambda key=key, slider=slider: page.engine.set(key, slider.value() / 100))
            slider.actionTriggered.connect(lambda _=0, key=key, slider=slider: QTimer.singleShot(0, lambda: page.engine.set(key, slider.value() / 100)))
        self.labels = []

    def pick_mode(self, key):
        self.page.engine.set("mode", key)
        self.show_mode(key)

    def show_mode(self, key):
        self.mode.select(key)
        self.page.rows.use(key)
        self.page.cards.items = art.MEDIA if key == "media" else art.GESTURES
        self.resizeEvent(None)
        self.update()
        self.page.view.update()

    def resizeEvent(self, _):
        mode = self.page.engine.settings()["mode"]
        for slider in (self.smooth, self.speed):
            slider.setVisible(mode != "media")     # в пульте курсора нет
        self.mode.move(8, 7)
        left, right = 8 + self.mode.width() + 18, self.width() - 16
        half = (right - left - 14) / 2
        self.labels = []
        if mode == "media":
            self.labels.append((QRectF(left, 0, max(0.0, self.width() - left - 14), BAR),
                                "Ладонь, большой палец и взмахи управляют плеером"))
            return
        for i, (words, slider) in enumerate((("Плавность", self.smooth), ("Скорость", self.speed))):
            x = left + i * (half + 14)
            named = half >= 150                # тесно — подпись над ползунком, а не пропадает
            self.labels.append((QRectF(x, 0, 74, BAR) if named else QRectF(x, 3, half, 15), words))
            used = 76 if named else 0
            slider.setToolTip(words)
            slider.setGeometry(int(x + used), 12 if named else int(BAR) - 27, int(min(half - used, 150)), 24)

    def paintEvent(self, _):
        p = painter(self)
        plate(p, QRectF(self.rect()), T["card"], BAR / 2)
        for box, words in self.labels:
            text(p, box, words, 12, T["mu"], 700, align=LEFT, elide=True)


class Cards(QWidget):
    """Вкладка «Жесты»: по карточке на жест, руки двигаются так, как их надо показывать."""
    COLUMNS = 6

    def __init__(self, parent):
        super().__init__(parent)
        self.t, self.over, self.born = 0.0, -1, 0.0
        self.page = parent
        self.items = art.GESTURES
        self.point = None
        self.app = ""           # чей набор открыт: "" — общий, иначе имя программы
        self.fresh = ""         # программу выбрали, а жестов в её наборе ещё нет
        self.setMouseTracking(True)
        self.setAccessibleName("Все жесты")

    def entries(self):
        """Родные жесты, свои и плитка «добавить»."""
        kept = [one for one in self.page.engine.settings()["custom"] if one.get("app", "") == self.app]
        out = [*(() if self.app else self.items), *(("own", one) for one in kept)]
        if len(kept) < custom.LIMIT:
            out.append(("plus",))
        return out

    # --- наборы по программам (там, где видно, что впереди) ---
    def head(self):
        return 44 if window.AVAILABLE else 0

    def sets(self):
        kept = self.page.engine.settings()["custom"]
        names = custom.apps(kept)
        if self.fresh and self.fresh not in names:
            names.append(self.fresh)
        if self.app and self.app not in names:
            self.app = ""
        return names

    def chips(self):
        """[(ключ, подпись, рамка)]: «Везде», программы, «+ Программа». Не помещаются — подписи ужимаются."""
        if not window.AVAILABLE:
            return []
        names = self.sets()
        rows = [("", "Везде"), *((name, name.capitalize()) for name in names)]
        if len(names) < custom.SETS:
            rows.append(("+", "Программа"))
        measure = QFontMetricsF(face(12, 700))

        def span(key, label):
            return measure.horizontalAdvance(label) + 46 + (22 if key == self.app and key else 0)
        cut = 20
        while sum(span(k, w) for k, w in rows) + 8 * (len(rows) - 1) > self.width() and cut > 4:
            cut -= 1
            rows = [(k, w if k in ("", "+") or len(k) <= cut else k.capitalize()[:cut] + "…") for k, w in rows]
        out, x = [], 0.0
        for key, label in rows:
            wide = span(key, label)
            out.append((key, label, QRectF(x, 0, wide, 30)))
            x += wide + 8
        return out

    def add_program(self, at):
        have = self.sets()
        rows = [(name.capitalize(), lambda name=name: self.open_set(name))
                for name in self.page.engine.programs() if name not in have][:14]
        rows.append(("Выбрать файл программы…", self.browse))
        menu(self, rows).popup(at)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Программа", "", "Программы (*.exe *.lnk)")
        if path:
            from ..hotkey import system
            self.open_set(system.program(path))

    def open_set(self, name):
        self.app = self.fresh = name
        self.born = time.monotonic()
        self.update()

    def drop_set(self):
        engine, gone = self.page.engine, self.app
        engine.set("custom", [one for one in engine.settings()["custom"] if one.get("app", "") != gone])
        self.app = self.fresh = ""
        self.born = time.monotonic()
        self.update()

    def chip_at(self, spot):
        return next(((key, box) for key, _, box in self.chips() if box.contains(spot)), None)

    def paint_chips(self, p):
        for key, label, box in self.chips():
            on, over = key == self.app, self.point is not None and box.contains(self.point)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if on else T["soft"] if over else T["card"]))
            p.drawRoundedRect(box, 15, 15)
            ink = QColor(T["on"] if on else T["fg"])
            p.setPen(QPen(ink, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            c = QPointF(box.left() + 18, box.center().y())
            if key == "+":
                p.drawLine(c - QPointF(5, 0), c + QPointF(5, 0))
                p.drawLine(c - QPointF(0, 5), c + QPointF(0, 5))
            elif key == "":                                     # глобус: везде
                p.drawEllipse(c, 6.5, 6.5)
                p.drawEllipse(c, 3, 6.5)
                p.drawLine(c - QPointF(6.5, 0), c + QPointF(6.5, 0))
            else:                                               # окно программы
                p.drawRoundedRect(QRectF(c.x() - 6.5, c.y() - 5.5, 13, 11), 2.5, 2.5)
                p.drawLine(QPointF(c.x() - 6.5, c.y() - 2), QPointF(c.x() + 6.5, c.y() - 2))
            text(p, QRectF(box.left() + 30, box.top(), box.width() - 30, box.height()), label, 12,
                 T["on"] if on else T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            if on and key:                                      # убрать набор
                x = QPointF(box.right() - 16, box.center().y())
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 60))
                p.drawEllipse(x, 9, 9)
                p.setPen(QPen(ink, 1.6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(x - QPointF(3, 3), x + QPointF(3, 3))
                p.drawLine(x - QPointF(3, -3), x + QPointF(3, -3))

    def box(self, i):
        columns = self.COLUMNS
        rows = max(2, math.ceil(len(self.entries()) / columns))
        wide = (self.width() - (columns - 1) * 12) / columns
        high = min(196, (self.height() - self.head() - 40 - (rows - 1) * 12) / rows)
        return QRectF((i % columns) * (wide + 12), self.head() + (i // columns) * (high + 12), wide, high)

    def mouseMoveEvent(self, event):
        entries = self.entries()
        self.point = event.position()
        self.over = next((i for i in range(len(entries)) if self.box(i).contains(event.position())), -1)
        hand = 0 <= self.over < len(entries) and entries[self.over][0] in art.OWN or self.chip_at(self.point) is not None
        self.setCursor(Qt.PointingHandCursor if hand else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        chip = self.chip_at(event.position())
        if chip is not None:
            key, box = chip
            if key == "+":
                self.add_program(event.globalPosition().toPoint())
            elif key and key == self.app and event.position().x() > box.right() - 28:
                count = sum(one.get("app", "") == key for one in self.page.engine.settings()["custom"])
                if not count:
                    return self.drop_set()
                menu(self, [(f"Убрать набор и его жесты ({count})", self.drop_set)]).popup(event.globalPosition().toPoint())
            else:
                self.app, self.born = key, time.monotonic()
                self.update()
            return
        entries = self.entries()
        i = next((i for i in range(len(entries)) if self.box(i).contains(event.position())), -1)
        if i < 0 or event.button() not in (Qt.LeftButton, Qt.RightButton):
            return
        if entries[i][0] == "plus":
            self.page.teach_gesture(app=self.app)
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
        self.over, self.point = -1, None

    def paintEvent(self, _):
        p = painter(self)
        since = time.monotonic() - self.born
        self.paint_chips(p)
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
            side = min(88, box.height() - 94)
            icon = QRectF(box.center().x() - side / 2, box.top() + 18, side, side)
            if key == "plus":
                title, note = "Свой жест", "покажи и назначь"
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawEllipse(icon.center(), side * .34, side * .34)
                p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
                reach = side * .14
                p.drawLine(icon.center() - QPointF(reach, 0), icon.center() + QPointF(reach, 0))
                p.drawLine(icon.center() - QPointF(0, reach), icon.center() + QPointF(0, reach))
            elif key == "own":
                title = custom.title(entry[1]["action"], names)
                both = custom.two(entry[1])
                note = "двумя руками" if both else "держать полсекунды"
                if both:
                    art.dots(p, QRectF(box.left() + 14, icon.top(), box.width() - 28, icon.height()), art.both(entry[1]))
                else:
                    art.dots(p, icon, entry[1]["dots"])
            else:
                title, note = entry[1], entry[2]
                art.hand(p, key, icon, self.t + i * .17)
            if key in ("wake", "sleep", "shush", "dictate"):
                art.ring(p, QPointF(box.right() - 24, box.top() + 24), 9, max(0.0, min(((self.t % 2.6) - .5) / 1.2, 1)), 3,
                         T["soft"])
            size = 14                                      # узкое окно: название целиком, а не под край
            while size > 10 and QFontMetricsF(face(size, 800)).horizontalAdvance(title) > box.width() - 20:
                size -= 1
            text(p, QRectF(box.left() + 12, box.bottom() - 60, box.width() - 18, 20), title, size, None, 800, align=LEFT)
            p.setFont(face(11, 500))                       # пояснение в две строки: карточек в ряду шесть
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(box.left() + 12, box.bottom() - 40, box.width() - 24, 32),
                       Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, note)
        p.setOpacity(1)
        bottom = self.box(len(entries) - 1).bottom()
        words = (f"Эти жесты работают, только когда впереди {self.app.capitalize()}, и важнее общих" if self.app else
                 "Пульт жмёт клавиши плеера: окно YouTube должно быть активным. Лайк и дизлайк только на Windows"
                 if self.items is art.MEDIA else
                 "Щёлкни по своей карточке, чтобы сменить действие или удалить жест")
        text(p, QRectF(0, bottom + 14, self.width(), 20), words, 12, T["mu"], 500, elide=True)


class Settings(QWidget):
    """Вкладка «Настройки»: две колонки тумблеров и выбор камеры."""
    LEFT_ROWS = (("freeze", "Замри при клике", "Пока пальцы смыкаются, курсор стоит"),
                 ("snipe", "Снайпер", "Отведи большой палец: курсор в 4 раза медленнее"),
                 ("ring", "Курсор-капля", "Вместо стрелки, пока ведёшь рукой"),
                 ("sound", "Звук щипка", "Тихий щелчок на клик"),
                 ("calibrate", "Подстроить под руку", "Покажи 6 поз, 19 секунд"),
                 ("magnet", "Притяжение к кнопкам", "Над кнопкой курсор медленнее (Windows)"),
                 ("auto", "Сам включать «Пульт»", "На YouTube и в плеерах (Windows)"))
    RIGHT_ROWS = (("shush", "Жест «тсс»", "Палец к губам выключает и возвращает звук"),
                  ("yield", "Уступать настоящей мыши", "Тачпад ждёт, пока ты её ведёшь"),
                  ("nap", "Засыпать без руки", "Через 2 минуты тишины"),
                  ("", "Паника", "Выключает сразу: Esc или два кулака"),
                  ("camera", "Камера", ""))
    ROW = 58
    TITLES = ("Мышь", "Чтобы не срабатывало само")
    SIGNS = {"freeze": "flake", "snipe": "aim", "ring": "halo", "sound": "bell", "yield": "mouse",
             "nap": "moon", "": "power", "camera": "cam", "shush": "sound",
             "calibrate": "hand", "auto": "halo", "magnet": "magnet"}

    def __init__(self, page):
        super().__init__(page)
        self.page = page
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
        self.said = ""
        self.make_buttons()

    def make_buttons(self):
        self.camera = self.pill(self.choose, "Выбрать камеру")
        self.buttons["camera"] = self.camera
        measure = self.buttons["calibrate"] = self.pill(self.calibrate, "Подстроить под руку")
        measure.setText("Начать")
        measure.adjustSize()
        self.page.engine.hand_step.connect(self.step)
        self.page.engine.hand_done.connect(self.measured)

    def calibrate(self):
        if not self.page.engine.measure_hand():
            self.said = "Сначала включи Visor"
        self.update()

    def step(self, name):
        from .engine import STEPS
        self.said = f"{list(STEPS).index(name) + 1} из {len(STEPS)}: {STEPS[name].lower()}"
        self.update()

    def measured(self, count):
        from .engine import STEPS
        self.said = ("Готово: руку запомнил" if count >= len(STEPS) else
                     f"Запомнил {count} из {len(STEPS)}, повтори при хорошем свете" if count else
                     "Руку не увидел, попробуй ещё раз")
        self.update()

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
        return self.said if key == "calibrate" and self.said else words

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
                lines = wrapped(note, QFontMetricsF(face(11, 500)), room)        # подсказку не обрезаем: переносим
                top = box.center().y() - (18 if len(lines) == 1 else 24)
                text(p, QRectF(left, top, room, 18), name, 13, None, 800, align=LEFT)
                for n, line in enumerate(lines[:2]):
                    text(p, QRectF(left, top + 19 + 14 * n, room, 15), line, 11, T["mu"], 500, align=LEFT, elide=True)


class Speed(Settings):
    """Вкладка «Точность»: чем целиться и где считать."""
    TITLES = ("Точнее целиться", "Быстрее отзываться")
    LEFT_ROWS = (("head", "Наведение головой", "Повернул голову: курсор там, дальше доводишь рукой"),
                 ("smart", "Умные жесты", "Учатся на твоей руке при «Подстроить под руку»"))
    RIGHT_ROWS = (("gpu", "Считать на видеокарте", "Только если она быстрее процессора"),
                  ("latency", "Замер задержки", "Экран поморгает 10 секунд"))
    SIGNS = {"head": "face", "smart": "spark", "gpu": "pc", "latency": "aim"}

    def make_buttons(self):
        run = self.buttons["latency"] = self.pill(self.page.measure_latency, "Замерить задержку")
        run.setText("Замерить")
        run.adjustSize()

    def note(self, key, words):
        return self.said if key == "latency" and self.said else words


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
        self.tab = Marked((("cam", "Камера", "eyeon"), ("ges", "Жесты", "wand"), ("face", "Лицо", "person"),
                           ("set", "Настройки", "gear"), ("fast", "Точность", "bolt")), "cam", 104, 34)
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
        self.speed = Speed(self)
        self.flash = None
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
        self.engine.moded.connect(self.bar.show_mode)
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
        self.go.move(SIDE + (COLUMN - self.go.width()) // 2, top)       # по середине боковой колонки
        self.study.move(SIDE + COLUMN - self.study.width(), top + 52)
        self.rows.setGeometry(SIDE, top + 82, COLUMN, max(0, height - top - 82 - GAP))
        left = SIDE + COLUMN + GAP
        self.view.setGeometry(QRect(left, top, width - left - SIDE, height - top - BAR - 2 * GAP))
        self.bar.setGeometry(left, height - BAR - GAP, width - left - SIDE, BAR)
        body = QRect(SIDE, top + 2, width - 2 * SIDE, height - top - GAP - 2)
        self.cards.setGeometry(body)
        self.settings.setGeometry(body.adjusted(0, 6, 0, 0))
        self.faces.setGeometry(body.adjusted(0, 6, 0, 0))
        self.speed.setGeometry(body.adjusted(0, 6, 0, 0))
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
        self.speed.setVisible(key == "fast")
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
    def teach_gesture(self, one=None, app=""):
        """Записать свой жест или сменить ему действие."""
        if self.teaching is not None or self.lesson is not None:
            return
        self.free_camera()
        self.teaching = Teach(self, self.engine, self.gesture_taught, one, app)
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

    def measure_latency(self):
        if not self.engine.on:
            self.speed.said = "Сначала включи Visor"
            return self.speed.update()
        if self.flash is not None:
            return
        self.speed.said = ""
        self.flash = Flash(self.engine, self.window(), self.latency_done)
        self.flash.start()

    def latency_done(self):
        screen, self.flash = self.flash, None
        if screen is not None:
            screen.deleteLater()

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
                             (self.engine.capture, self.overlay.blink),
                             (self.engine.learned, self.faces.learned)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
