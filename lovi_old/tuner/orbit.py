"""Тюнер «Орбита», пара к метроному: точка едет по кольцу к зелёной зоне."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

from ..metro.kit import tint
from ..metro.orbit import CARD_W, CARD_X, H, Orbital, icon, lines, plain, text
from ..toolparts import heading
from ..voiceparts import fill, flat
from ..widgets import T
from . import engine as eng
from . import view as base

CENTRE = QPointF(258, 241)
RING = 188
SPREAD = 2.5          # градусов дуги на один цент
PRESETS = ((432, "432"), (440, "440 · стандарт"), (442, "442 · оркестр"), (443, "443"))
WHITE = (60, 62, 64, 65, 67, 69, 71)
BLACK = ((61, 1), (63, 2), (66, 4), (68, 5), (70, 6))   # нота и за какой по счёту белой стоит


def curve(start, *parts, circles=()):
    """Контур с кривыми: часть из двух чисел — прямая, из шести — кривая."""
    path = QPainterPath()
    if start:
        path.moveTo(*start)
    for part in parts:
        if len(part) == 6:
            path.cubicTo(*part)
        else:
            path.lineTo(*part)
    for x, y, r in circles:
        path.addEllipse(QPointF(x, y), r, r)
    return path


def joined(*paths):
    out = QPainterPath()
    for path in paths:
        out.addPath(path)
    return out


ICONS = {
    "chrom": lines(((9, 19), (9, 13)), ((15, 19), (15, 13)), ((8, 5), (8, 13), (10, 13), (10, 5)),
                   ((14, 5), (14, 13), (16, 13), (16, 5)), rounds=((3, 5, 18, 14, 2),)),
    "guitar": lines(((13.5, 10.5), (20, 4)), ((18, 3), (21, 6)), circles=((9, 15, 6), (9, 15, 1.6))),
    "bass": joined(curve((4, 20), (2, 18, 4, 13, 8, 12), (12, 16), (11, 20, 6, 22, 4, 20)),
                   lines(((10, 14), (20, 4)), ((18, 3), (21, 6)))),
    "uke": lines(((15, 10), (20, 5)), ((18.5, 3.5), (20.5, 5.5)), circles=((9, 16, 4.5), (13, 12, 3))),
    "violin": joined(curve((7, 21), (4, 20, 3, 16, 6, 15), (4, 13, 6, 10, 9, 11), (12, 14),
                           (13, 17, 10, 19, 8, 17), (7, 18, 7, 20, 7, 21)),
                     lines(((11, 13), (19, 5)), ((18, 3.5), (20.5, 6)))),
}
MIC = lines(((5, 11), (6, 15), (9, 17.5), (12, 18), (15, 17.5), (18, 15), (19, 11)), ((12, 18), (12, 21)),
            rounds=((9, 3, 6, 11, 3),))


class OrbitTuner(Orbital, base.TunerView):
    def __init__(self):
        super().__init__(False)
        self.picked = None      # струна, эталон которой слушали последней
        self.phase = 0.0

    def set_instrument(self, key):
        self.picked = None
        super().set_instrument(key)
        self.update()

    def sound_string(self, midi):
        self.picked = midi
        super().sound_string(midi)
        self.update()

    def set_a4(self, value):
        super().set_a4(value)
        self.update()

    # --- что сейчас показываем ---
    def current(self):
        """Нота, которую подсвечиваем: услышанная, иначе нажатый эталон."""
        r = self.reading
        if not r.sounding:
            return self.picked
        exact = 69 + 12 * math.log2(r.freq / r.a4)
        strings = eng.INSTRUMENTS[base._state["inst"]][1]
        return strings[eng.nearest(exact, strings)][1] if strings else round(exact)

    def level(self):
        if not self.mic.on:
            return 0.0
        tail = np.asarray(self.mic.buffer[-640:], dtype=np.float32)
        return min(1.0, float(np.sqrt(np.mean(tail * tail))) * 12) if len(tail) else 0.0

    # --- рисование ---
    def draw(self, p):
        self.stage(p)
        self.head(p, 0, 125, "piano", "Инструмент", "что настраиваем")
        names = {key: name for key, (name, _) in eng.INSTRUMENTS.items()}
        names["chrom"] = "Все ноты"
        self.tiles(p, 63, [(key, names[key], ICONS[key]) for key in eng.INSTRUMENTS],
                   base._state["inst"], self.set_instrument)
        strings = eng.INSTRUMENTS[base._state["inst"]][1]
        self.head(p, 137, 133, "strings", "Струны" if strings else "Октава",
                  "нажми, чтобы услышать эталон" if strings else "нажми клавишу, чтобы услышать")
        (self.string_row if strings else self.keys)(p, 200)
        self.pitch_card(p, 282)

    def stage(self, p):
        r = self.reading
        good = QColor(base.OK)
        flat(p, QRectF(.5, .5, 515, H - 1), 24)
        needle = max(-50.0, min(50.0, r.needle))
        ink = good if r.inside else QColor(T["ac"])
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawEllipse(CENTRE, 160, 160)

        box = QRectF(CENTRE.x() - RING, CENTRE.y() - RING, 2 * RING, 2 * RING)

        def arc(first, last, width, colour):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, round((90 - first * SPREAD) * 16), round(-(last - first) * SPREAD * 16))

        def spot(cents, radius):
            a = math.radians(-90 + cents * SPREAD)
            return QPointF(CENTRE.x() + math.cos(a) * radius, CENTRE.y() + math.sin(a) * radius)

        arc(-52, 52, 12, QColor(T["soft"]))
        zone = QColor(good)
        if not r.inside:
            zone.setAlpha(110)
        arc(-4, 4, 30 if r.inside else 18, zone)
        if r.sounding and abs(needle) > 9:
            trail = tint("ac", 100)
            arc(5, needle, 12, trail) if needle > 0 else arc(needle, -5, 12, trail)
        for cents in range(-50, 51, 5):
            big = cents % 25 == 0
            p.setPen(QPen(tint("fg", 85 if big else 34), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(spot(cents, 206), spot(cents, 214 if big else 210))
        for cents in (-50, -25, 25, 50):
            at = spot(cents, 142)
            text(p, QRectF(at.x() - 20, at.y() - 9, 40, 18), f"{cents:+d}".replace("-", "−"),
                 heading(11), T["mu"])
        p.setPen(QPen(ink if r.sounding else QColor(T["mu"]), 3.5))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(spot(needle, RING), 13, 13)

        name, octave = (eng.note_of(r.freq, r.a4)[:2]) if r.sounding else ("—", "")
        p.save()
        p.setOpacity(.35 + .65 * r.lock if r.sounding else .35)
        p.setFont(heading(112 if r.sounding else 80))
        half = p.fontMetrics().horizontalAdvance(name) / 2
        text(p, QRectF(CENTRE.x() - 150, 126, 300, 124), name, p.font(), T["fg"])
        if octave != "":
            text(p, QRectF(CENTRE.x() + half + 4, 204, 40, 32), str(octave), heading(24), T["mu"],
                 Qt.AlignLeft | Qt.AlignVCenter)
        p.restore()
        text(p, QRectF(108, 250, 300, 18),
             f"{r.freq:.1f} Гц · {r.cents:+.0f} ¢".replace("-", "−") if r.sounding else "— Гц",
             plain(13), T["mu"])
        status = ("Микрофон выключен" if not self.mic.on else "Играй ноту" if not r.sounding else
                  "В строю" if r.inside else "Ниже: подтяни" if r.cents < 0 else "Выше: ослабь")
        p.setFont(heading(14))
        wide = p.fontMetrics().horizontalAdvance(status) + 32
        pill = QRectF(CENTRE.x() - wide / 2, 274, wide, 32)
        p.setPen(Qt.NoPen)
        p.setBrush(good if r.inside else QColor(T["card"]))
        p.drawRoundedRect(pill, 16, 16)
        text(p, pill, status, p.font(), "#ffffff" if r.inside else T["fg"])
        if self.problem:
            text(p, QRectF(40, 552, 436, 36), self.problem, plain(11), T["ac"],
                 Qt.AlignCenter | Qt.TextWordWrap)

        self.history(p, QRectF(78, 454, 360, 40), ink)
        self.microphone(p, 600)

    def history(self, p, box, ink):
        """Отклонение за последние секунды: зелёная полоса — «в строю»."""
        lane = QColor(base.OK)
        lane.setAlpha(34)
        p.setPen(Qt.NoPen)
        p.setBrush(lane)
        p.drawRoundedRect(QRectF(box.x(), box.center().y() - 4, box.width(), 8), 4, 4)
        path, down = QPainterPath(), False
        for i, value in enumerate(self.trail):
            if value is None:
                down = False
                continue
            point = QPointF(box.x() + i / 199 * box.width(),
                            box.center().y() - max(-50, min(50, value)) / 50 * 18)
            path.lineTo(point) if down else path.moveTo(point)
            down = True
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

    def microphone(self, p, y):
        on = self.mic.on
        label = "Слушаю" if on else "Включить микрофон"
        p.setFont(plain(13))
        wide = p.fontMetrics().horizontalAdvance(label) + 70
        x = CENTRE.x() - (wide + 12 + 95) / 2
        pill = QRectF(x, y, wide, 48)
        self.hit(pill, self.toggle_mic)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if on else "fg"]))
        p.drawRoundedRect(pill, 24, 24)
        colour = T["on" if on else "bg"]
        icon(p, MIC, QRectF(x + 18, y + 14, 19, 19), colour)
        text(p, QRectF(x + 48, y, wide - 48, 48), label, plain(13), colour, Qt.AlignLeft | Qt.AlignVCenter)
        loud = self.level()
        self.phase += .12 + loud * .2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if on else "soft"]))
        for i in range(14):
            tall = 5 + 17 * loud * abs(math.sin(self.phase + i * .9))
            p.drawRoundedRect(QRectF(pill.right() + 12 + i * 7, y + 24 - tall / 2, 4, tall), 2, 2)

    def string_row(self, p, y):
        strings = eng.INSTRUMENTS[base._state["inst"]][1]
        lit = self.current()
        x = CARD_X + (CARD_W - len(strings) * 70 + 8) / 2
        for i, (name, midi) in enumerate(strings):
            cell = QRectF(x + i * 70, y, 62, 58)
            on = midi == lit
            hover = self.over_next()
            self.hit(cell, lambda m=midi: self.sound_string(m))
            done = on and self.reading.inside
            p.setPen(QPen(QColor(base.OK if done else T["ac"]), 1.5) if on else Qt.NoPen)
            p.setBrush(QColor(base.OK) if done else QColor(T["card"]) if on else
                       QColor(T["soft"]) if hover else fill())
            p.drawRoundedRect(cell, 18, 18)
            text(p, QRectF(cell.x(), y + 10, 62, 20), name, heading(15), "#ffffff" if done else T["fg"])
            text(p, QRectF(cell.x(), y + 33, 62, 14), f"{eng.frequency(midi, base._state['a4']):.1f}",
                 plain(10), "#ffffff" if done else T["mu"])

    def keys(self, p, y):
        """Клавиши одной октавы: нажал — услышал эталон."""
        lit = self.current()
        lit = None if lit is None else lit % 12
        left = CARD_X + (CARD_W - 320) / 2
        accent = QColor(base.OK if self.reading.inside else T["ac"])

        def key(midi, rect, black):
            on = midi % 12 == lit
            self.hit(rect, lambda m=midi: self.sound_string(m))
            shape = QPainterPath()
            shape.addRoundedRect(rect.adjusted(0, -10, 0, 0), 9, 9)
            p.save()
            p.setClipRect(rect)
            p.setPen(Qt.NoPen)
            p.setBrush(accent if on else QColor(T["fg"]) if black else fill())
            p.drawPath(shape)
            p.restore()
            if not black:
                text(p, rect.adjusted(0, 0, 0, -6), eng.NAMES[midi % 12], plain(11),
                     "#ffffff" if on else T["fg"], Qt.AlignHCenter | Qt.AlignBottom)

        for i, midi in enumerate(WHITE):
            key(midi, QRectF(left + i * 46, y, 44, 62), False)
        for midi, after in BLACK:
            key(midi, QRectF(left + after * 46 - 15, y, 28, 38), True)

    def pitch_card(self, p, y):
        a4 = base._state["a4"]
        self.head(p, y, 117, "fork", "Эталон A4", "частота ноты «ля»")
        self.capsule(p, QRectF(CARD_X + CARD_W - 154, y + 12, 138, 42),
                     (("−", 34, lambda: self.set_a4(base._state["a4"] - 1)), (f"{a4:.0f} Гц", 58, None),
                      ("+", 34, lambda: self.set_a4(base._state["a4"] + 1))))
        p.setFont(plain(13))
        widths = [p.fontMetrics().horizontalAdvance(label) + 22 for _, label in PRESETS]
        current = next((i for i, (value, _) in enumerate(PRESETS) if value == a4), -1)
        self.lens(p, CARD_X + 16, y + 63, widths, current,
                  [lambda v=value: self.set_a4(v) for value, _ in PRESETS],
                  lambda p, i, cell, colour: text(p, cell, PRESETS[i][1], plain(13), colour))
