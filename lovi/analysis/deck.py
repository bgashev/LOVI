"""Карточка «Сейчас»: аккорд под бегунком, клавиши с его нотами, счёт долей."""
import bisect

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPen
from PySide6.QtWidgets import QWidget

from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool, fill
from ..widgets import T
from . import model
from .icons import glass
from .lanes import chord_value, warn
from .score import harmony, spelling

ROLES = {"T": "тоника", "S": "субдоминанта", "D": "доминанта"}
WHITE = (0, 2, 4, 5, 7, 9, 11)
BLACK = {1: 0, 3: 1, 6: 3, 8: 4, 10: 5}


def note_names(result, chord):
    """«C – Eb – G» по тональности места, где стоит аккорд."""
    found = harmony.read(chord["val"])
    key = model.parse(model.part_at(result, (chord["start"] + chord["end"]) / 2)["val"])
    if not found:
        return ""
    low = bool(key) and model.minor(key[1])
    signs = spelling.fifths(key[0], low) if key else 0
    return " – ".join(spelling.text(*note) for note in found.spelled(signs, low))


def beat_number(result, t):
    """Какая это доля такта (с 1) и сколько долей в такте."""
    size = result.get("size") or 4
    bars, beats = result.get("bars") or [], result.get("beats") or []
    if not bars or not beats:
        return 1, size
    start = bars[max(0, bisect.bisect_right(bars, t + .01) - 1)]
    number = bisect.bisect_right(beats, t + .02) - bisect.bisect_left(beats, start - .02)
    return max(1, min(size, number)), size


class Now(QWidget):
    """Одна плашка: аккорд и его роль, клавиши с нотами, счёт долей. Щелчок по аккорду
    открывает его, по строке «тональность с…» — послушать переход."""
    picked = Signal(object)
    jumped = Signal(object)
    HIGH = 92

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.index, self.position, self.beat = None, 0, 0.0, 1
        self.changes, self.chords, self.box = [], QRectF(), QRectF()
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Аккорд сейчас, ноты и доли")

    def show_result(self, result):
        self.result = result
        self.changes = model.changes(result)
        self.follow(0.0, force=True)

    def refresh(self):
        if self.result:
            self.changes = model.changes(self.result)
            self.follow(self.position, force=True)

    def follow(self, t, force=False):
        if not self.result or not self.result["chords"]:
            return
        beat = beat_number(self.result, t)[0]
        chords = self.result["chords"]
        index = next((i for i, c in enumerate(chords) if t < c["end"]), len(chords) - 1)
        if not force and index == self.index and beat == self.beat:
            self.position = t
            return
        self.position, self.index, self.beat = t, index, beat
        self.update()

    def upcoming(self):
        return next((c for c in self.changes if c["at"] > self.position - 4),
                    self.changes[-1] if self.changes else None)

    def mousePressEvent(self, event):
        if not self.result or not self.result["chords"]:
            return
        if self.chords.contains(event.position()):
            self.picked.emit(self.result["chords"][self.index])
        elif self.box.contains(event.position()) and self.changes:
            self.jumped.emit(self.upcoming())

    def keys(self, p, area, chord):
        found = harmony.read(chord["val"])
        lit = {(found.root + t) % 12 for t in found.tones} if found else set()
        bass = found.low if found else None
        unit = area.width() / 14
        p.setPen(QPen(QColor(T["line"]), 1))
        for octave in range(2):
            for i, note in enumerate(WHITE):
                on = note in lit
                p.setBrush(QColor(T["ac"]) if on else QColor(T["card"]))
                p.drawRoundedRect(QRectF(area.x() + (octave * 7 + i) * unit, area.y(), unit - 1,
                                         area.height()), 3, 3)
        p.setPen(Qt.NoPen)
        for octave in range(2):
            for note, place in BLACK.items():
                on = note in lit
                p.setBrush(QColor(T["ac"]) if on else QColor(T["fg"]))
                p.drawRoundedRect(QRectF(area.x() + (octave * 7 + place) * unit + unit * .68, area.y(),
                                         unit * .64, area.height() * .6), 2.5, 2.5)
        return bass

    def paintEvent(self, _):
        p = painter(self)
        r = self.result
        if not r or not r["chords"]:
            return
        chord = r["chords"][self.index]
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(0, 0, w, h), 26, 26)
        inner, gap = h - 18, 8
        align = Qt.AlignLeft | Qt.AlignVCenter
        x = 9.0
        # 1. аккорд, роль и ближайший переход
        roman, function = model.degree(r, chord)
        line = f"{roman} ступень · {ROLES.get(function, function)}" if roman else "вне лада"
        change = self.upcoming()
        dev = next((d for d in r.get("devs", []) if d["start"] <= self.position < d["end"]), None)
        extra = f"{model.key_title(change['to'])} с {model.stamp(change['at'])} ›" if change else \
            f"отклонение в {dev['val']}" if dev else note_names(r, chord)
        name = chord_value(chord)
        size = 34
        wide_name = QFontMetricsF(face(size, 800, True)).horizontalAdvance(name)
        first = 14 + 46 + 12 + max(wide_name + 8, QFontMetricsF(face(11, 700)).horizontalAdvance(line),
                                    min(150, QFontMetricsF(face(11, 700)).horizontalAdvance(extra))) + 14
        self.chords = QRectF(x, 9, first, inner)
        p.setBrush(fill())
        p.drawRoundedRect(self.chords, 18, 18)
        glass(p, QRectF(x + 12, 9 + (inner - 46) / 2, 46, 46), "notes")
        tx = x + 70
        text(p, QRectF(tx, 12, first - 72, 40), name, size, None, 800, True, align, elide=True)
        text(p, QRectF(tx, 46, first - 72, 15), line, 11, T["fg"], 700, align=align, elide=True)
        text(p, QRectF(tx, 62, first - 72, 15), extra, 11, T["ac"] if change else
             warn() if dev else T["mu"], 700 if change else 600, align=align, elide=True)
        self.box = QRectF(tx, 60, first - 72, 18)
        x += first + gap
        # 3. доли — всегда; 2. клавиши — если хватает места
        number, size_bar = beat_number(r, self.position)
        dots = size_bar * 30 + (size_bar - 1) * 6 + 28
        room = w - x - dots - gap - 9
        if room >= 200:
            panel = QRectF(x, 9, min(room, 300), inner)
            p.setBrush(fill())
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(panel, 18, 18)
            key_area = QRectF(panel.x() + 14, panel.y() + (inner - 46) / 2, 14 * 10.5, 46)
            self.keys(p, key_area, chord)
            found = harmony.read(chord["val"])
            low = spelling.text(*found.bass_spelled(0, False)) if found else ""
            names = note_names(r, chord)
            side = QRectF(key_area.right() + 12, panel.y(), panel.right() - key_area.right() - 18, inner)
            if side.width() > 50:
                text(p, QRectF(side.x(), side.y() + inner / 2 - 17, side.width(), 16), names, 11, T["fg"],
                 800, align=align, elide=True)
            if side.width() > 50:
                text(p, QRectF(side.x(), side.y() + inner / 2 + 1, side.width(), 16),
                 f"бас: {low}" if low else "", 11, T["mu"], 600, align=align, elide=True)
            x += panel.width() + gap
        beats = QRectF(x, 9, dots, inner)
        p.setBrush(fill())
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(beats, 18, 18)
        text(p, QRectF(beats.x(), beats.y() + 8, beats.width(), 12), "ДОЛЯ", 9, T["mu"], 800)
        for i in range(size_bar):
            circle = QRectF(beats.x() + 14 + i * 36, beats.y() + 28, 30, 30)
            on = i + 1 == number
            p.setPen(Qt.NoPen if on else QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["ac"]) if on else QColor(T["card"]))
            p.drawEllipse(circle)
            text(p, circle, str(i + 1), 12, T["on"] if on else T["mu"], 800)
