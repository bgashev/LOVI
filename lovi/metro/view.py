"""Метроном на экране: одна нарисованная панель для окна инструмента и для плашки в чате."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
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
        self.setMinimumSize(430, 330) if compact else self.setMinimumSize(720, 520)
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
        self.sound_pos = self.rect().center()
        (self.paint_compact if self.compact else self.paint_full)(p)
        p.end()

    def hero(self, p, rect, size):
        e = self.engine
        put(p, rect, str(e.bpm), size, T["fg"], 900)
        put(p, QRectF(rect.left(), rect.bottom() - 4, rect.width(), 20),
            f"{eng.tempo_name(e.bpm)} · {e.beats}/{e.unit}", 12, T["mu"], 700)

    def paint_compact(self, p):
        e, w = self.engine, self.width()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 26, 26)
        put(p, QRectF(20, 14, 200, 22), "Метроном", 15, T["fg"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        self.pill(p, QRectF(w - 20 - 68, 14, 68, 26), "Тап", self.tap, size=12)
        self.round_button(p, QRectF(22, 62, 44, 44), "−", lambda: self.nudge(-1), 20)
        self.round_button(p, QRectF(w - 22 - 44, 62, 44, 44), "+", lambda: self.nudge(1), 20)
        self.hero(p, QRectF(80, 40, w - 160, 84), 58)
        self.slider(p, QRectF(26, 144, w - 52, 5), e.bpm, eng.LOW, eng.HIGH, self.bpm)
        self.dots(p, QRectF(26, 168, w - 52, 38), time.monotonic())
        x = 22
        for beats, unit in QUICK:
            rect = QRectF(x, 228, 52, 28)
            self.pill(p, rect, f"{beats}/{unit}", lambda b=beats, u=unit: self.set_signature(b, u),
                      (e.beats, e.unit) == (beats, unit))
            x += 58
        x = w - 22
        for key, label, value in reversed(eng.SUBS):
            short = {"1": "♩", "2": "♪♪", "3": "♪³", "4": "♬"}[key]
            x -= 38
            self.pill(p, QRectF(x, 228, 36, 28), short, lambda v=value: self.set_sub(v), e.sub == value)
            x -= 4
        self.pill(p, QRectF(22, 270, 190, 34), "Звук: " + eng.NAMES[e.sound], self.pick_sound,
                  size=12)
        self.sound_pos = QPointF(22, 304).toPoint()
        label = "Стоп" if self.player.on else "Старт"
        rect = QRectF(w - 22 - 150, 266, 150, 42)
        self.hit(rect, self.play)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if self.player.on else QColor(T["fg"]))
        p.drawRoundedRect(rect, 21, 21)
        put(p, rect, label, 14, T["on"] if self.player.on else T["bg"], 900)
        if self.player.problem and not self.player.on:
            put(p, QRectF(22, 314, w - 44, 20), self.player.problem, 11, T["ac"], 600,
                Qt.AlignLeft | Qt.AlignVCenter)
        else:
            put(p, QRectF(22, 314, w - 44, 20), "Щёлкни по доле: сильная, средняя, слабая, тишина", 11,
                T["mu"], 500, Qt.AlignLeft | Qt.AlignVCenter)

    def paint_full(self, p):
        e = self.engine
        w, h = self.width(), self.height()
        col = min(w, 860)
        x0 = (w - col) / 2
        # верх: темп
        top = QRectF(x0, 0, col, 232)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(top.adjusted(.5, .5, -.5, -.5), 26, 26)
        self.round_button(p, QRectF(x0 + 26, 62, 56, 56), "−5", lambda: self.nudge(-5), 15)
        self.round_button(p, QRectF(x0 + 90, 62, 56, 56), "−1", lambda: self.nudge(-1), 15)
        self.round_button(p, QRectF(x0 + col - 146, 62, 56, 56), "+1", lambda: self.nudge(1), 15)
        self.round_button(p, QRectF(x0 + col - 82, 62, 56, 56), "+5", lambda: self.nudge(5), 15)
        self.hero(p, QRectF(x0 + 150, 26, col - 300, 130), 104)
        self.slider(p, QRectF(x0 + 36, 176, col - 72, 6), e.bpm, eng.LOW, eng.HIGH, self.bpm)
        put(p, QRectF(x0 + 30, 190, 80, 18), str(eng.LOW), 10, T["mu"], 600, Qt.AlignLeft)
        put(p, QRectF(x0 + col - 110, 190, 80, 18), str(eng.HIGH), 10, T["mu"], 600, Qt.AlignRight)
        self.pill(p, QRectF(x0 + 26, 22, 70, 30), "Тап", self.tap)
        # доли
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        beats = QRectF(x0, 244, col, 96)
        p.drawRoundedRect(beats.adjusted(.5, .5, -.5, -.5), 22, 22)
        self.dots(p, QRectF(x0 + 20, 256, col - 40, 52), time.monotonic())
        put(p, QRectF(x0, 318, col, 18), "Щёлкни по доле: сильная · средняя · слабая · тишина", 11, T["mu"], 500)
        # размер и подразделение
        y = 352
        put(p, QRectF(x0, y, 80, 28), "РАЗМЕР", 10, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        x = x0 + 84
        for beats_, unit in eng.SIGNATURES:
            self.pill(p, QRectF(x, y, 54, 28), f"{beats_}/{unit}",
                      lambda b=beats_, u=unit: self.set_signature(b, u), (e.beats, e.unit) == (beats_, unit))
            x += 60
        self.round_button(p, QRectF(x + 8, y, 28, 28), "−", lambda: self.step_attr_beats(-1), 15)
        put(p, QRectF(x + 38, y, 34, 28), str(e.beats), 13, T["fg"], 800)
        self.round_button(p, QRectF(x + 74, y, 28, 28), "+", lambda: self.step_attr_beats(1), 15)
        y += 40
        put(p, QRectF(x0, y, 80, 28), "ДЕЛЕНИЕ", 10, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        x = x0 + 84
        for key, label, value in eng.SUBS:
            self.pill(p, QRectF(x, y, 104, 28), label, lambda v=value: self.set_sub(v), e.sub == value)
            x += 110
        y += 40
        put(p, QRectF(x0, y, 80, 28), "ЗВУК", 10, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        x = x0 + 84
        for n, (key, label) in enumerate(eng.SOUNDS):
            row, column = divmod(n, 5)
            self.pill(p, QRectF(x + column * 116, y + row * 34, 108, 28), label,
                      lambda k=key: self.set_sound(k), e.sound == key)
        y += 78
        put(p, QRectF(x0, y, 80, 28), "ГРОМКОСТЬ", 10, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        self.slider(p, QRectF(x0 + 100, y + 12, 260, 5), e.volume, 0.0, 1.0, self.set_volume)
        put(p, QRectF(x0 + 376, y, 50, 28), f"{e.volume * 100:.0f}%", 12, T["mu"], 700, Qt.AlignLeft | Qt.AlignVCenter)
        # тренажёр справа от громкости
        tx = x0 + 450
        self.trainer(p, tx, y - 4, x0 + col - tx)
        # старт
        label = "Стоп" if self.player.on else "Старт"
        rect = QRectF(x0 + col / 2 - 110, max(y + 52, h - 70), 220, 52)
        self.hit(rect, self.play)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if self.player.on else QColor(T["fg"]))
        p.drawRoundedRect(rect, 26, 26)
        put(p, rect, label + ("  ·  Пробел" if not self.player.on else ""), 16,
            T["on"] if self.player.on else T["bg"], 900)
        if self.player.problem and not self.player.on:
            put(p, QRectF(x0, rect.bottom() + 6, col, 20), self.player.problem, 12, T["ac"])

    def trainer(self, p, x, y, wide):
        e = self.engine
        def row(offset, label, value, down, up):
            put(p, QRectF(x, y + offset, wide - 110, 26), label, 11, T["mu"], 700, Qt.AlignLeft | Qt.AlignVCenter)
            self.round_button(p, QRectF(x + wide - 104, y + offset, 26, 26), "−", down, 14)
            put(p, QRectF(x + wide - 76, y + offset, 44, 26), value, 12, T["fg"], 800)
            self.round_button(p, QRectF(x + wide - 30, y + offset, 26, 26), "+", up, 14)

        row(0, "Играть тактов (0 — всегда)", str(e.play_bars) if e.mute_bars else "всегда",
            lambda: self.step_attr("play_bars", -1, 0, 16), lambda: self.step_attr("play_bars", 1, 0, 16))
        row(30, "Молчать тактов", str(e.mute_bars),
            lambda: self.step_attr("mute_bars", -1, 0, 16), lambda: self.step_attr("mute_bars", 1, 0, 16))
        row(60, "Ускорять каждые (тактов)", str(e.climb_bars) if e.climb_bars else "нет",
            lambda: self.step_attr("climb_bars", -1, 0, 32), lambda: self.step_attr("climb_bars", 1, 0, 32))
        if e.climb_bars:
            row(90, f"Шаг BPM · до {e.climb_to}", f"+{e.climb_step}",
                lambda: self.step_attr("climb_step", -1, 1, 20), lambda: self.step_attr("climb_step", 1, 1, 20))

    def step_attr_beats(self, step):
        self.engine.set_beats(self.engine.beats + step)
        self.changed()

    # --- мышь и клавиши ---
    def at(self, pos):
        for i in range(len(self.hits) - 1, -1, -1):
            if self.hits[i][0].contains(pos):
                return i
        return None

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        i = self.at(event.position())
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
        i = self.at(event.position())
        if i != self.over:
            self.over = i
            self.setCursor(Qt.PointingHandCursor if i is not None else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        self.drag = None

    def leaveEvent(self, _):
        self.over = None

    def wheelEvent(self, event):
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
