"""Метроном на экране: одна нарисованная панель для окна инструмента и для плашки в чате."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QWidget

from ..parts import font
from ..widgets import T, round_menu
from . import engine as eng
from .player import shared

QUICK = ((3, 4), (4, 4), (6, 8), (5, 4))   # в чате: самое частое


def tint(name, alpha):
    colour = QColor(T[name])
    colour.setAlpha(alpha)
    return colour


def put(p, box, value, size, colour=None, weight=600, align=Qt.AlignCenter):
    face = font(size)
    face.setWeight(face.Weight(weight))
    p.setFont(face)
    p.setPen(QColor(colour or T["fg"]))
    p.drawText(QRectF(box), align, value)


class MetroView(QWidget):
    edited = Signal()      # человек что-то поменял: пора сохранить
    toggled = Signal(bool)

    def __init__(self, compact=False):
        super().__init__()
        self.player = shared()
        self.engine = self.player.engine
        self.compact = compact
        self.hits, self.over, self.drag, self.taps = [], None, None, []
        self.setMouseTracking(True)
        self.setMinimumSize(430, 330) if compact else self.setMinimumSize(720, 420)
        if compact:
            self.setFixedSize(430, 346)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.update)
        self.player.changed.connect(self.update)

    # --- жизнь ---
    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def changed(self):
        self.edited.emit()
        self.update()

    # --- действия ---
    def bpm(self, value):
        self.engine.set_bpm(value)
        self.changed()

    def nudge(self, step):
        self.bpm(self.engine.bpm + step)

    def tap(self):
        self.taps, found = eng.tap_tempo(self.taps, time.monotonic())
        if found:
            self.bpm(found)

    def play(self):
        if not self.player.toggle() and self.player.problem:
            self.update()
        self.toggled.emit(self.player.on)

    def set_signature(self, beats, unit):
        self.engine.set_signature(beats, unit)
        self.changed()

    def set_sub(self, value):
        self.engine.sub = value
        self.changed()

    def set_sound(self, key):
        self.engine.sound = key
        self.changed()
        if not self.player.on:   # прослушать выбранный звук
            self.preview(key)

    def preview(self, key):
        if self.player.on:
            return
        self.player.start()
        self.engine.sound = key
        QTimer.singleShot(900, lambda: self.player.stop() if self.keep_quiet else None)
        self.keep_quiet = True

    keep_quiet = False

    def set_volume(self, value):
        self.engine.volume = max(0.0, min(1.0, value))
        self.changed()

    def step_attr(self, name, step, low, high):
        setattr(self.engine, name, max(low, min(high, getattr(self.engine, name) + step)))
        self.changed()

    def pick_sound(self):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction(("● " if key == self.engine.sound else "   ") + name): key
                   for key, name in eng.SOUNDS}
        chosen = menu.exec(self.mapToGlobal(self.sound_pos))
        if chosen:
            self.set_sound(actions[chosen])

    sound_pos = QPointF(0, 0).toPoint()

    # --- рисование ---
    def hit(self, rect, action, kind="click"):
        self.hits.append((QRectF(rect), action, kind))

    def pill(self, p, rect, label, action, on=False, size=12, kind="click"):
        over = self.over is not None and self.over == len(self.hits)
        self.hit(rect, action, kind)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if on else tint("fg", 26 if over else 14))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        put(p, rect, label, size, T["on"] if on else T["fg"], 800 if on else 600)

    def round_button(self, p, rect, label, action, size=16):
        self.pill(p, rect, label, action, size=size)

    def slider(self, p, rect, value, low, high, setter):
        self.hit(rect.adjusted(-8, -10, 8, 10), lambda x: setter(low + (high - low) * max(
            0.0, min(1.0, (x - rect.left()) / rect.width()))), "drag")
        share = (value - low) / (high - low)
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 22))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(rect.left(), rect.top(), max(rect.height(), rect.width() * share),
                                 rect.height()), rect.height() / 2, rect.height() / 2)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(rect.left() + rect.width() * share, rect.center().y()),
                      rect.height() * 1.2, rect.height() * 1.2)

    def dots(self, p, rect, now):
        e = self.engine
        now_pos = self.player.position()
        count = len(e.accents)
        gap = min(18.0, rect.width() / count * .25)
        size = min(rect.height(), (rect.width() - gap * (count - 1)) / count)
        left = rect.center().x() - (size * count + gap * (count - 1)) / 2
        for i, level in enumerate(e.accents):
            box = QRectF(left + i * (size + gap), rect.center().y() - size / 2, size, size)
            self.hit(box, lambda i=i: (self.engine.cycle(i), self.changed()))
            active = now_pos is not None and now_pos[0] == i and now_pos[1] == 0
            glow = math.exp(-now_pos[3] * 7) if active else 0.0
            height = {3: 1.0, 2: .78, 1: .58, 0: .24}[level]
            core = QRectF(0, 0, size * (.38 + .62 * height), size * (.38 + .62 * height))
            core.moveCenter(box.center())
            if glow:
                ring = core.adjusted(-glow * 12, -glow * 12, glow * 12, glow * 12)
                p.setPen(Qt.NoPen)
                p.setBrush(tint("ac", int(80 * glow)))
                p.drawEllipse(ring)
            p.setPen(QPen(tint("fg", 60), 1.4) if level == 0 else Qt.NoPen)
            fill = QColor(T["ac"]) if level == 3 else tint("ac", 190) if level == 2 \
                else tint("fg", 120) if level == 1 else Qt.transparent
            if glow:
                fill = QColor(T["ac"]).lighter(100 + int(40 * glow))
            p.setBrush(fill)
            p.drawEllipse(core)
            put(p, QRectF(box.left(), box.bottom() + 2, box.width(), 16), str(i + 1), 10, T["mu"], 700)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.hits = []
        if self.compact:
            self.offset = 0
        self.sound_pos = self.rect().center()
        (self.paint_compact if self.compact else self.paint_full)(p)
        p.end()

    # --- строительные части ---
    def over_now(self):
        return self.over is not None and self.over == len(self.hits)

    def sign(self, p, rect, kind, colour, width=2.0):
        """Плюс, минус и стрелка вниз рисуются линиями, а не символами."""
        c, r = rect.center(), min(rect.width(), rect.height()) * .22
        p.save()
        p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if kind in ("minus", "plus"):
            p.drawLine(QPointF(c.x() - r, c.y()), QPointF(c.x() + r, c.y()))
        if kind == "plus":
            p.drawLine(QPointF(c.x(), c.y() - r), QPointF(c.x(), c.y() + r))
        if kind == "down":
            p.drawPolyline([QPointF(c.x() - r, c.y() - r * .5), QPointF(c.x(), c.y() + r * .5),
                            QPointF(c.x() + r, c.y() - r * .5)])
        p.restore()

    def round_sign(self, p, rect, kind, action):
        over = self.over_now()
        self.hit(rect, action)
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 26 if over else 14))
        p.drawEllipse(rect)
        self.sign(p, rect, kind, T["fg"], 2.2)

    def segment(self, p, rect, items, current, setter, size=12):
        """Одна капсула-дорожка: выбранное — яркая таблетка внутри, остальное — просто подписи."""
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 12))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        wide = rect.width() / len(items)
        for i, (label, value) in enumerate(items):
            cell = QRectF(rect.left() + i * wide, rect.top(), wide, rect.height())
            over = self.over_now()
            self.hit(cell, lambda v=value: setter(v))
            on = current is not None and value == current
            inner = cell.adjusted(3, 3, -3, -3)
            if on or over:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on else tint("fg", 14))
                p.drawRoundedRect(inner, inner.height() / 2, inner.height() / 2)
            put(p, cell, label, size, T["on"] if on else T["fg"], 800 if on else 600)

    def stepper(self, p, rect, text, dec, inc, size=12):
        """[ − значение + ] в одной капсуле."""
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 12))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        side = rect.height()
        for box, kind, action in ((QRectF(rect.left(), rect.top(), side, side), "minus", dec),
                                  (QRectF(rect.right() - side, rect.top(), side, side), "plus", inc)):
            over = self.over_now()
            self.hit(box, action)
            if over:
                p.setPen(Qt.NoPen)
                p.setBrush(tint("fg", 14))
                p.drawEllipse(box.adjusted(3, 3, -3, -3))
            self.sign(p, box, kind, T["fg"], 2.0)
        put(p, QRectF(rect.left() + side, rect.top(), rect.width() - 2 * side, side), text, size, T["fg"], 800)

    def start_button(self, p, rect, size):
        self.hit(rect, self.play)
        on = self.player.on
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if on else QColor(T["fg"]))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        c = QPointF(rect.left() + rect.height() * .55, rect.center().y())
        p.setBrush(QColor(T["on"] if on else T["bg"]))
        r = rect.height() * .13
        if on:   # стоп: два столбика
            p.drawRoundedRect(QRectF(c.x() - r * .9, c.y() - r, r * .7, r * 2), 1.5, 1.5)
            p.drawRoundedRect(QRectF(c.x() + r * .2, c.y() - r, r * .7, r * 2), 1.5, 1.5)
        else:    # старт: треугольник
            tri = QPainterPath()
            tri.moveTo(c.x() - r * .7, c.y() - r)
            tri.lineTo(c.x() + r * 1.1, c.y())
            tri.lineTo(c.x() - r * .7, c.y() + r)
            tri.closeSubpath()
            p.drawPath(tri)
        put(p, rect.adjusted(rect.height() * .5, 0, 0, 0), "Стоп" if on else "Старт", size,
            T["on"] if on else T["bg"], 900)

    def card(self, p, rect, radius=24):
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)

    def rule(self, p, x, y, wide):
        p.setPen(QPen(tint("fg", 14), 1))
        p.drawLine(QPointF(x, y), QPointF(x + wide, y))

    def caption(self, p, x, y, text, high=32):
        put(p, QRectF(x, y, 96, high), text, 10, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)

    def hero(self, p, rect, size):
        e = self.engine
        put(p, rect, str(e.bpm), size, T["fg"], 900)
        put(p, QRectF(rect.left(), rect.bottom() - 4, rect.width(), 20),
            f"{eng.tempo_name(e.bpm)} · {e.beats}/{e.unit}", 12, T["mu"], 700)

    SIGS = tuple((f"{b}/{u}", (b, u)) for b, u in eng.SIGNATURES)
    SUBS_FULL = tuple((label, value) for _, label, value in eng.SUBS)
    SUBS_SHORT = tuple((f"{value}×", value) for _, _, value in eng.SUBS)

    def paint_compact(self, p):
        e, w = self.engine, self.width()
        self.card(p, QRectF(self.rect()), 26)
        put(p, QRectF(20, 14, 200, 26), "Метроном", 15, T["fg"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        self.pill(p, QRectF(w - 20 - 68, 14, 68, 26), "Тап", self.tap, size=12)
        self.round_sign(p, QRectF(22, 64, 44, 44), "minus", lambda: self.nudge(-1))
        self.round_sign(p, QRectF(w - 22 - 44, 64, 44, 44), "plus", lambda: self.nudge(1))
        self.hero(p, QRectF(80, 40, w - 160, 84), 58)
        self.slider(p, QRectF(26, 144, w - 52, 5), e.bpm, eng.LOW, eng.HIGH, self.bpm)
        self.dots(p, QRectF(26, 168, w - 52, 38), time.monotonic())
        quick = tuple((f"{b}/{u}", (b, u)) for b, u in QUICK)
        self.segment(p, QRectF(22, 226, 196, 32), quick, (e.beats, e.unit),
                     lambda v: self.set_signature(*v), 12)
        self.segment(p, QRectF(w - 22 - 152, 226, 152, 32), self.SUBS_SHORT, e.sub, self.set_sub, 12)
        chip = QRectF(22, 270, 176, 38)
        self.pill(p, chip, "", self.pick_sound)
        put(p, QRectF(chip.left() + 16, chip.top(), chip.width() - 44, chip.height()),
            eng.NAMES[e.sound], 12, T["fg"], 700, Qt.AlignLeft | Qt.AlignVCenter)
        self.sign(p, QRectF(chip.right() - 34, chip.top(), 26, chip.height()), "down", T["mu"], 2.0)
        self.sound_pos = QPointF(22, 310).toPoint()
        self.start_button(p, QRectF(w - 22 - 150, 268, 150, 42), 14)
        if self.player.problem and not self.player.on:
            put(p, QRectF(22, 316, w - 44, 20), self.player.problem, 11, T["ac"], 600,
                Qt.AlignLeft | Qt.AlignVCenter)
        else:
            put(p, QRectF(22, 316, w - 44, 20), "Щёлкни по доле: сильная, средняя, слабая, тишина", 11,
                T["mu"], 500, Qt.AlignLeft | Qt.AlignVCenter)

    trainer_open = False
    offset = 0

    def need(self):
        return 592 + (118 if self.trainer_open else 0)

    def paint_full(self, p):
        e = self.engine
        w = self.width()
        col = min(w, 860)
        x0 = (w - col) / 2
        self.offset = max(0, min(self.offset, self.need() - self.height()))
        p.translate(0, -self.offset)
        # темп
        self.card(p, QRectF(x0, 0, col, 176), 26)
        self.caption(p, x0 + 28, 12, "ТЕМП", 28)
        self.pill(p, QRectF(x0 + col - 28 - 76, 12, 76, 28), "Тап", self.tap)
        self.segment(p, QRectF(x0 + 28, 56, 124, 48), (("−5", -5), ("−1", -1)), None, self.nudge, 15)
        self.segment(p, QRectF(x0 + col - 28 - 124, 56, 124, 48), (("+1", 1), ("+5", 5)), None,
                     self.nudge, 15)
        self.hero(p, QRectF(x0 + 170, 10, col - 340, 104), 84)
        self.slider(p, QRectF(x0 + 36, 134, col - 72, 6), e.bpm, eng.LOW, eng.HIGH, self.bpm)
        put(p, QRectF(x0 + 30, 148, 80, 18), str(eng.LOW), 10, T["mu"], 600, Qt.AlignLeft)
        put(p, QRectF(x0 + col - 110, 148, 80, 18), str(eng.HIGH), 10, T["mu"], 600, Qt.AlignRight)
        # доли и старт
        self.card(p, QRectF(x0, 188, col, 86), 24)
        self.dots(p, QRectF(x0 + 24, 198, col - 290, 38), time.monotonic())
        put(p, QRectF(x0 + 24, 250, col - 290, 16),
            "Щёлкни по доле: сильная · средняя · слабая · тишина", 11, T["mu"], 500)
        self.start_button(p, QRectF(x0 + col - 28 - 204, 202, 204, 56), 16)
        if self.player.problem and not self.player.on:
            put(p, QRectF(x0 + col - 28 - 260, 260, 260, 14), self.player.problem, 10, T["ac"], 600,
                Qt.AlignRight)
        # настройки
        top, row = 286, 52
        height = 24 + row * 3 + 30 + (row + (118 if self.trainer_open else 0))
        self.card(p, QRectF(x0, top, col, height), 24)
        left, field = x0 + 28, x0 + 134
        y = top + 14
        self.caption(p, left, y + 4, "РАЗМЕР")
        self.segment(p, QRectF(field, y + 4, 8 * 58, 32), self.SIGS, (e.beats, e.unit),
                     lambda v: self.set_signature(*v), 12)
        self.stepper(p, QRectF(field + 8 * 58 + 18, y + 4, 112, 32), f"{e.beats}",
                     lambda: self.step_attr_beats(-1), lambda: self.step_attr_beats(1), 13)
        y += row
        self.rule(p, left, y - 6, col - 56)
        self.caption(p, left, y + 4, "ДЕЛЕНИЕ")
        self.segment(p, QRectF(field, y + 4, 4 * 104, 32), self.SUBS_FULL, e.sub, self.set_sub, 12)
        vx = field + 4 * 104 + 24
        self.caption(p, vx, y + 4, "ГРОМКОСТЬ")
        self.slider(p, QRectF(vx + 84, y + 18, max(80, x0 + col - 28 - vx - 84 - 48), 5), e.volume,
                    0.0, 1.0, self.set_volume)
        put(p, QRectF(x0 + col - 28 - 44, y + 4, 44, 32), f"{e.volume * 100:.0f}%", 12, T["mu"], 700,
            Qt.AlignRight | Qt.AlignVCenter)
        y += row
        self.rule(p, left, y - 6, col - 56)
        self.caption(p, left, y + 4, "ЗВУК")
        for n, chunk in enumerate((eng.SOUNDS[:5], eng.SOUNDS[5:])):
            items = tuple((label, key) for key, label in chunk)
            self.segment(p, QRectF(field, y + 4 + n * 38, 5 * 112, 32), items,
                         e.sound if any(k == e.sound for _, k in items) else None, self.set_sound, 12)
        y += row + 30
        self.rule(p, left, y - 6, col - 56)
        self.caption(p, left, y + 4, "ТРЕНАЖЁР")
        self.pill(p, QRectF(field, y + 4, 130, 32), "Настроить", self.toggle_trainer,
                  self.trainer_open)
        self.sign(p, QRectF(field + 100, y + 4, 28, 32), "down",
                  T["on"] if self.trainer_open else T["mu"], 2.0)
        put(p, QRectF(field + 146, y + 4, col - 134 - 28 - 146, 32), self.trainer_summary(), 11, T["mu"],
            600, Qt.AlignLeft | Qt.AlignVCenter)
        if self.trainer_open:
            self.trainer(p, field, y + 48, x0 + col - 28 - field)

    def trainer_summary(self):
        e = self.engine
        parts = []
        if e.mute_bars:
            parts.append(f"играет {e.play_bars}, молчит {e.mute_bars} тактов")
        if e.climb_bars:
            parts.append(f"темп +{e.climb_step} каждые {e.climb_bars} тактов до {e.climb_to}")
        return " · ".join(parts) or "выключен: метроном играет без пауз и не ускоряется"

    def toggle_trainer(self):
        self.trainer_open = not self.trainer_open
        self.update()

    def trainer(self, p, x, y, wide):
        e = self.engine
        third = wide / 3

        def item(column, line, label, value, name, step, low, high):
            left = x + column * third
            top = y + line * 58
            put(p, QRectF(left, top, third - 16, 18), label, 10, T["mu"], 700, Qt.AlignLeft | Qt.AlignVCenter)
            self.stepper(p, QRectF(left, top + 20, min(150, third - 16), 30), value,
                         lambda: self.step_attr(name, -step, low, high),
                         lambda: self.step_attr(name, step, low, high), 12)

        item(0, 0, "Играть, тактов", str(e.play_bars) if e.mute_bars else "всегда", "play_bars", 1, 0, 16)
        item(1, 0, "Молчать, тактов", str(e.mute_bars), "mute_bars", 1, 0, 16)
        item(2, 0, "Ускорять каждые", f"{e.climb_bars}" if e.climb_bars else "нет", "climb_bars", 1, 0, 32)
        item(0, 1, "Шаг, BPM", f"+{e.climb_step}", "climb_step", 1, 1, 20)
        item(1, 1, "Не быстрее, BPM", str(e.climb_to), "climb_to", 5, eng.LOW, eng.HIGH)

    def step_attr_beats(self, step):
        self.engine.set_beats(self.engine.beats + step)
        self.changed()

    # --- мышь и клавиши ---
    def at(self, pos):
        for i in range(len(self.hits) - 1, -1, -1):
            if self.hits[i][0].contains(pos):
                return i
        return None

    def where(self, event):
        return event.position() + QPointF(0, self.offset)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        i = self.at(self.where(event))
        if i is None:
            return
        rect, action, kind = self.hits[i]
        if kind == "drag":
            self.drag = action
            action(event.position().x())
        else:
            action()
        self.update()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.drag(event.position().x())
            return
        i = self.at(self.where(event))
        if i != self.over:
            self.over = i
            self.setCursor(Qt.PointingHandCursor if i is not None else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        self.drag = None

    def leaveEvent(self, _):
        self.over = None

    def wheelEvent(self, event):
        if not self.compact and self.need() > self.height() and event.position().y() > 190:
            self.offset = max(0, min(self.need() - self.height(), self.offset - event.angleDelta().y() / 2))
            return self.update()
        self.nudge(1 if event.angleDelta().y() > 0 else -1)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Space:
            self.play()
        elif key in (Qt.Key_Up, Qt.Key_Right, Qt.Key_Plus, Qt.Key_Equal):
            self.nudge(5 if event.modifiers() & Qt.ShiftModifier else 1)
        elif key in (Qt.Key_Down, Qt.Key_Left, Qt.Key_Minus):
            self.nudge(-5 if event.modifiers() & Qt.ShiftModifier else -1)
        elif key == Qt.Key_T:
            self.tap()
        else:
            super().keyPressEvent(event)
