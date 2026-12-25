"""Метроном на экране: логика и компактная панель для чата. Большое окно рисует orbit.py."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QWidget

from .. import pace
from ..widgets import T, round_menu
from . import engine as eng
from .kit import Kit, put, tint
from .player import shared

QUICK = ((3, 4), (4, 4), (6, 8), (5, 4))   # в чате: самое частое


class MetroView(Kit, QWidget):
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
        pace.tune(self.clock)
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
        self.paint_compact(p)
        p.end()

    # --- строительные части ---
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

    def hero(self, p, rect, size):
        e = self.engine
        put(p, rect, str(e.bpm), size, T["fg"], 900)
        put(p, QRectF(rect.left(), rect.bottom() - 4, rect.width(), 20),
            f"{eng.tempo_name(e.bpm)} · {e.beats}/{e.unit}", 12, T["mu"], 700)

    SUBS_SHORT = tuple((f"{value}×", value) for _, _, value in eng.SUBS)

    # --- маятник ---
    def swing(self):
        """Угол маятника: на щелчке он в крайней точке, к следующему доле — в противоположной."""
        now = self.player.position()
        if now is None:
            return 0.0
        beat, sub, bar, since = now
        e = self.engine
        since += sub * (60 / e.bpm) / max(1, e.sub)
        phase = max(0.0, min(1.0, since / (60 / e.bpm)))
        side = 1 if (bar * e.beats + beat) % 2 == 0 else -1
        return side * math.cos(math.pi * phase) * .5

    def pendulum(self, p, pivot, length, wide=1.0):
        """Штанга с красным грузиком: грузик тянется мышью, как на механическом метрономе."""
        e = self.engine
        angle = self.swing()
        # дуга-шкала
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(tint("fg", 22), 1.5 * wide))
        p.drawArc(QRectF(pivot.x() - length - 14, pivot.y() - length - 14, 2 * length + 28, 2 * length + 28),
                  int((90 - 35) * 16), int(70 * 16))
        for i in range(-6, 7):
            a = i * .1
            near = length + 14
            far = length + (30 if i % 3 == 0 else 22) * wide
            p.setPen(QPen(tint("fg", 46 if i % 3 == 0 else 30), (2 if i % 3 == 0 else 1.2) * wide, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(pivot.x() + math.sin(a) * near, pivot.y() - math.cos(a) * near),
                       QPointF(pivot.x() + math.sin(a) * far, pivot.y() - math.cos(a) * far))
        # подставка
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 16))
        p.drawRoundedRect(QRectF(pivot.x() - length * .55, pivot.y() + 18 * wide, length * 1.1, 9 * wide), 4.5, 4.5)
        share = (e.bpm - eng.LOW) / (eng.HIGH - eng.LOW)
        low, spread = length * .27, length * .5
        along = low + (1 - share) * spread        # высокий темп — грузик ниже
        p.save()
        p.translate(pivot)
        p.rotate(math.degrees(angle))
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(-3.5 * wide, -length, 7 * wide, length + 20 * wide), 3.5 * wide, 3.5 * wide)
        weight = QRectF(-22 * wide, -along - 17 * wide, 44 * wide, 34 * wide)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(weight, 13 * wide, 13 * wide)
        p.setPen(QPen(QColor("#ffffff"), 2.6 * wide, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-11 * wide, -along), QPointF(11 * wide, -along))
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(pivot, 15 * wide, 15 * wide)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(pivot, 5.5 * wide, 5.5 * wide)
        # зона хвата грузика: в покое она на штанге, при качании идёт за ним
        centre = QPointF(pivot.x() + math.sin(angle) * (along), pivot.y() - math.cos(angle) * along)
        grab = QRectF(centre.x() - 30 * wide, centre.y() - 26 * wide, 60 * wide, 52 * wide)
        self.hit(grab, lambda point: self.pull(point, pivot, length), "dragxy")

    def pull(self, point, pivot, length):
        """Грузик следует за мышью вдоль штанги."""
        angle = self.swing()
        dx, dy = point.x() - pivot.x(), pivot.y() - point.y()
        along = dx * math.sin(angle) + dy * math.cos(angle)
        low, spread = length * .27, length * .5
        share = 1 - (along - low) / spread
        self.bpm(round(eng.LOW + max(0.0, min(1.0, share)) * (eng.HIGH - eng.LOW)))

    def paint_compact(self, p):
        e, w = self.engine, self.width()
        self.card(p, QRectF(self.rect()), 26)
        put(p, QRectF(20, 12, 200, 26), "Метроном", 15, T["fg"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        self.pill(p, QRectF(w - 20 - 68, 12, 68, 26), "Тап", self.tap, size=12)
        self.dots(p, QRectF(26, 46, w - 52, 26), time.monotonic())
        # слева темп, справа маятник
        put(p, QRectF(18, 92, 190, 64), str(e.bpm), 56, T["fg"], 900, Qt.AlignLeft | Qt.AlignVCenter)
        put(p, QRectF(22, 156, 190, 18), f"{eng.tempo_name(e.bpm)} · {e.beats}/{e.unit}", 12, T["mu"], 700,
            Qt.AlignLeft | Qt.AlignVCenter)
        self.round_sign(p, QRectF(22, 180, 36, 36), "minus", lambda: self.nudge(-1))
        self.round_sign(p, QRectF(66, 180, 36, 36), "plus", lambda: self.nudge(1))
        self.pendulum(p, QPointF(w - 112, 210), 96, .72)
        quick = tuple((f"{b}/{u}", (b, u)) for b, u in QUICK)
        self.segment(p, QRectF(22, 234, 196, 32), quick, (e.beats, e.unit),
                     lambda v: self.set_signature(*v), 12)
        self.segment(p, QRectF(w - 22 - 152, 234, 152, 32), self.SUBS_SHORT, e.sub, self.set_sub, 12)
        chip = QRectF(22, 278, 176, 38)
        self.pill(p, chip, "", self.pick_sound)
        put(p, QRectF(chip.left() + 16, chip.top(), chip.width() - 44, chip.height()),
            eng.NAMES[e.sound], 12, T["fg"], 700, Qt.AlignLeft | Qt.AlignVCenter)
        self.sign(p, QRectF(chip.right() - 34, chip.top(), 26, chip.height()), "down", T["mu"], 2.0)
        self.sound_pos = QPointF(22, 318).toPoint()
        self.start_button(p, QRectF(w - 22 - 150, 276, 150, 42), 14)
        if self.player.problem and not self.player.on:
            put(p, QRectF(22, 322, w - 44, 18), self.player.problem, 11, T["ac"], 600,
                Qt.AlignLeft | Qt.AlignVCenter)
        else:
            put(p, QRectF(22, 322, w - 44, 18), "Щёлкни по доле: сильная, средняя, слабая, тишина", 11,
                T["mu"], 500, Qt.AlignLeft | Qt.AlignVCenter)

    # --- мышь и клавиши ---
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
