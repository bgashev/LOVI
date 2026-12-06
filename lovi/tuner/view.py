"""Тюнер на экране: одна нарисованная панель для окна инструмента и для плашки в чате."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu, QWidget

from ..metro.kit import Kit, put, tint
from ..widgets import T, round_menu
from . import engine as eng
from .mic import Mic
from .tone import Reference

OK = "#2fbf8f"
_state = {"inst": "chrom", "a4": eng.A4}


def restore(settings):
    inst = settings.get("tuner_inst", "chrom")
    _state["inst"] = inst if inst in eng.INSTRUMENTS else "chrom"
    try:
        _state["a4"] = max(eng.LOW_A4, min(eng.HIGH_A4, float(settings.get("tuner_a4", eng.A4))))
    except (TypeError, ValueError):
        _state["a4"] = eng.A4


def remember(settings):
    settings["tuner_inst"], settings["tuner_a4"] = _state["inst"], _state["a4"]
    save = getattr(settings, "save", None)
    if callable(save):
        save()


_active = []   # какой тюнер сейчас слушает: микрофон один, остальные замолкают


class TunerView(Kit, QWidget):
    edited = Signal()

    def __init__(self, compact=False):
        super().__init__()
        self.compact = compact
        self.hits, self.over = [], None
        self.mic, self.ref = Mic(self), Reference(self)
        self.reading = eng.Reading(_state["a4"])
        self.trail = []                    # отклонения за последние секунды
        self.problem, self.want = "", True
        self.last = self.checked = 0.0
        self.setMouseTracking(True)
        if compact:
            self.setFixedSize(430, 346)
        else:
            self.setMinimumSize(640, 440)
        self.mic.failed.connect(self.fail)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)

    # --- жизнь ---
    def showEvent(self, event):
        self.clock.start()
        if self.want:
            self.listen()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        self.mic.stop()
        self.ref.stop()
        super().hideEvent(event)

    def listen(self):
        from ..llm.ears import allowed
        self.want = True
        self.problem = ""
        for other in list(_active):
            if other is not self:
                other.want = False
                other.mic.stop()
        _active[:] = [self]

        def go(granted):
            if not granted:
                return self.fail("Нет доступа к микрофону: разреши его в настройках")
            self.mic.start()
            self.update()

        allowed(self, go)

    def fail(self, text):
        self.problem, self.want = text, False
        self.update()

    def toggle_mic(self):
        if self.mic.on:
            self.want = False
            self.mic.stop()
            self.reading.feed(0.0, 0.0)
        else:
            self.listen()
        self.update()

    def tick(self):
        now = time.monotonic()
        dt = min(.1, now - self.last) if self.last else .016
        self.last = now
        if self.mic.on and self.mic.fresh >= 640 and now - self.checked > .035:
            self.checked, self.mic.fresh = now, 0
            self.reading.feed(*eng.pitch(self.mic.buffer))
            self.trail.append(self.reading.cents if self.reading.sounding else None)
            self.trail = self.trail[-200:]
        elif not self.mic.on:
            self.reading.feed(0.0, 0.0)
        self.reading.step(dt)
        self.update()

    # --- действия ---
    def set_instrument(self, key):
        _state["inst"] = key
        self.edited.emit()

    def set_a4(self, value):
        _state["a4"] = max(eng.LOW_A4, min(eng.HIGH_A4, value))
        self.reading.a4 = _state["a4"]
        self.edited.emit()

    def sound_string(self, midi):
        self.ref.play(eng.frequency(midi, _state["a4"]))

    def pick_instrument(self):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction(("● " if key == _state["inst"] else "   ") + name): key
                   for key, (name, _) in eng.INSTRUMENTS.items()}
        chosen = menu.exec(self.mapToGlobal(self.menu_at))
        if chosen:
            self.set_instrument(actions[chosen])

    menu_at = QPointF(0, 0).toPoint()

    # --- рисование ---
    def strings(self, p, centre, y, wide, size=13, height=32):
        strings = eng.INSTRUMENTS[_state["inst"]][1]
        if not strings:
            return
        r = self.reading
        near = eng.nearest(69 + 12 * math.log2(r.freq / r.a4), strings) if r.sounding else -1
        count = len(strings)
        each = min(60, (wide - (count - 1) * 8) / count)
        x = centre - (each * count + 8 * (count - 1)) / 2
        for i, (name, midi) in enumerate(strings):
            box = QRectF(x + i * (each + 8), y, each, height)
            over = self.over_now()
            self.hit(box, lambda m=midi: self.sound_string(m))
            lit = i == near
            p.setPen(Qt.NoPen)
            p.setBrush((QColor(OK) if r.inside else QColor(T["ac"])) if lit else tint("fg", 22 if over else 14))
            p.drawRoundedRect(box, height / 2, height / 2)
            put(p, box, name, size, "#ffffff" if lit else T["fg"], 800)

    def gauge(self, p, cx, cy, radius, scale=1.0):
        r = self.reading
        ok = r.inside
        spread = 1.0   # ±50 центов — ±1 радиан
        for c in range(-50, 51, 5):
            a = c / 50 * spread
            big = c % 25 == 0
            near = radius - (30 if big else 20) * scale
            far = radius - 8 * scale
            p.setPen(QPen(QColor(OK) if abs(c) <= 5 else tint("fg", 72), (3 if big else 1.6) * scale,
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx + math.sin(a) * near, cy - math.cos(a) * near),
                       QPointF(cx + math.sin(a) * far, cy - math.cos(a) * far))
            if big and not self.compact:
                put(p, QRectF(cx + math.sin(a) * (radius - 48) - 20, cy - math.cos(a) * (radius - 48) - 9, 40, 18),
                    f"{c:+d}" if c else "0", 11, T["mu"], 700)
        # зелёная зона «в строе»
        p.setPen(QPen(QColor(OK) if ok else tint("fg", 20), 9 * scale, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - radius, cy - radius, 2 * radius, 2 * radius),
                  int((90 - math.degrees(.1)) * 16), int(math.degrees(.2) * 16))
        # стрелка
        a = r.needle / 50 * spread
        p.save()
        p.translate(cx, cy)
        p.rotate(math.degrees(a))
        path = QPainterPath()
        path.moveTo(-5 * scale, 0)
        path.lineTo(0, -(radius - 14 * scale))
        path.lineTo(5 * scale, 0)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(OK) if ok else QColor(T["ac"]))
        p.drawPath(path)
        p.restore()
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(QPointF(cx, cy), 14 * scale, 14 * scale)

    def readout(self, p, cx, y_note, size, y_info, small=False):
        r = self.reading
        if r.sounding:
            name, octave, _, _ = eng.note_of(r.freq, r.a4)
        else:
            name, octave = "—", ""
        p.save()
        p.setOpacity(.28 + .72 * r.lock)
        shift = -size * .1 * (len(name) > 1)
        put(p, QRectF(cx - 90 + shift, y_note, 180, size * 1.2), name, size, T["fg"], 900)
        if octave != "":
            put(p, QRectF(cx + size * (.62 if len(name) > 1 else .46), y_note + size * .62, 40, size * .5),
                str(octave), size * .3, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        p.restore()
        if r.sounding:
            text = f"{r.freq:.1f} Гц  ·  {r.cents:+.0f} ¢"
        else:
            text = "— Гц"
        put(p, QRectF(cx - 140, y_info, 280, 20), text, 12 if small else 14, T["mu"], 700)
        if not self.mic.on:
            status = self.problem or "Нажми «Включить микрофон»"
        elif not r.sounding:
            status = "Играй ноту"
        elif r.inside:
            status = "В строю"
        else:
            status = "Ниже: подтяни" if r.cents < 0 else "Выше: ослабь"
        put(p, QRectF(cx - 150, y_info + 22, 300, 20), status, 12 if small else 13,
            OK if r.inside else (T["ac"] if self.problem else T["mu"]), 800)

    def trace(self, p, x, y, wide):
        p.setPen(QPen(tint("fg", 28), 1))
        p.drawLine(QPointF(x, y), QPointF(x + wide, y))
        p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        path, pen = QPainterPath(), False
        for i, value in enumerate(self.trail):
            if value is None:
                pen = False
                continue
            px, py = x + i / 199 * wide, y - max(-50, min(50, value)) / 50 * 9
            if pen:
                path.lineTo(px, py)
            else:
                path.moveTo(px, py)
            pen = True
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.hits = []
        (self.paint_compact if self.compact else self.paint_full)(p)
        p.end()

    def paint_compact(self, p):
        w = self.width()
        self.card(p, QRectF(self.rect()), 26)
        put(p, QRectF(20, 12, 100, 26), "Тюнер", 15, T["fg"], 800, Qt.AlignLeft | Qt.AlignVCenter)
        name = eng.INSTRUMENTS[_state["inst"]][0]
        chip = QRectF(104, 12, 138, 26)
        self.pill(p, chip, "", self.pick_instrument)
        put(p, QRectF(chip.left() + 12, chip.top(), chip.width() - 34, chip.height()), name, 12, T["fg"], 700,
            Qt.AlignLeft | Qt.AlignVCenter)
        self.sign(p, QRectF(chip.right() - 28, chip.top(), 22, chip.height()), "down", T["mu"], 1.8)
        self.menu_at = QPointF(104, 40).toPoint()
        self.pill(p, QRectF(w - 20 - 112, 12, 112, 26), "Выключить" if self.mic.on else "Включить",
                  self.toggle_mic, self.mic.on, 12)
        self.gauge(p, w / 2, 176, 112, .62)
        self.readout(p, w / 2, 182, 50, 236, True)
        self.strings(p, w / 2, 292, w - 44, 12, 30)
        if not eng.INSTRUMENTS[_state["inst"]][1]:
            put(p, QRectF(22, 296, w - 44, 20), "Спой или сыграй ноту: тюнер покажет, какая она", 11, T["mu"], 500)

    def paint_full(self, p):
        w, h = self.width(), self.height()
        f = max(.72, min(1.0, h / 600))        # низкое окно: всё по вертикали чуть теснее
        col = min(w, 680)
        x0 = (w - col) / 2
        cx = w / 2
        self.card(p, QRectF(x0, 0, col, min(h, 590 * f + 6)), 28)
        items = tuple((name, key) for key, (name, _) in eng.INSTRUMENTS.items())
        self.segment(p, QRectF(x0 + 24, 18, col - 48, 36), items, _state["inst"], self.set_instrument, 12)
        self.gauge(p, cx, 270 * f + 10, 200 * f)
        self.readout(p, cx, 285 * f + 10, 88 * f, 388 * f, False)
        self.strings(p, cx, 450 * f, col - 60)
        self.trace(p, x0 + 40, 520 * f, col - 80)
        base = 538 * f
        self.pill(p, QRectF(x0 + 28, base, 190, 40), "Выключить микрофон" if self.mic.on else "Включить микрофон",
                  self.toggle_mic, self.mic.on, 13)
        put(p, QRectF(x0 + col - 28 - 220, base, 60, 40), "A4", 12, T["mu"], 800, Qt.AlignRight | Qt.AlignVCenter)
        self.stepper(p, QRectF(x0 + col - 28 - 150, base + 4, 150, 32), f"{_state['a4']:.0f} Гц",
                     lambda: self.set_a4(_state["a4"] - 1), lambda: self.set_a4(_state["a4"] + 1), 12)
        if eng.INSTRUMENTS[_state["inst"]][1]:
            put(p, QRectF(x0 + 24, 488 * f, col - 48, 16), "Нажми на струну, чтобы услышать, как она должна звучать",
                10, T["mu"], 500)
