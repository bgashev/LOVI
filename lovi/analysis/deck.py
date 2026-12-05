"""Нижняя дека «Лента»: слева крупный аккорд, справа аккорды едут под бегунком, ниже весь трек."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPen
from PySide6.QtWidgets import QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from . import model
from .lanes import chord_value, function_color, tint, warn
from .score import harmony, spelling

HEAD = .3                      # где стоит бегунок на ленте
ROLES = {"T": "тоника", "S": "субдоминанта", "D": "доминанта"}
SIDE_WIDE = 236


def note_names(result, chord):
    """«C – Eb – G» по тональности места, где стоит аккорд."""
    found = harmony.read(chord["val"])
    key = model.parse(model.part_at(result, (chord["start"] + chord["end"]) / 2)["val"])
    if not found:
        return ""
    low = bool(key) and model.minor(key[1])
    signs = spelling.fifths(key[0], low) if key else 0
    return " – ".join(spelling.text(*note) for note in found.spelled(signs, low))


class Now(QWidget):
    """Аккорд сейчас и лента аккордов; щелчок по блоку открывает его, по тональности — переход."""
    picked = Signal(object)
    jumped = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.index, self.position = None, 0, 0.0
        self.cards, self.box, self.changes, self.speed = [], QRectF(), [], 70.0
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Аккорды сейчас и модуляции")

    def show_result(self, result):
        self.result = result
        lengths = sorted(c["end"] - c["start"] for c in result["chords"]) or [2.0]
        # типичный аккорд занимает около 130 пикселей, в быстрой песне лента не слипается
        self.speed = max(30.0, min(160.0, 130 / max(.2, lengths[len(lengths) // 2])))
        self.changes = model.changes(result)
        self.follow(0.0, force=True)

    def refresh(self):
        if self.result:
            self.changes = model.changes(self.result)
            self.follow(self.position, force=True)

    def follow(self, t, force=False):
        if not self.result or (not force and abs(t - self.position) * self.speed < 1):
            return
        self.position = t
        chords = self.result["chords"]
        self.index = next((i for i, c in enumerate(chords) if t < c["end"]), len(chords) - 1)
        self.update()

    def upcoming(self):
        return next((c for c in self.changes if c["at"] > self.position - 4),
                    self.changes[-1] if self.changes else None)

    def mousePressEvent(self, event):
        for box, item in self.cards:
            if box.contains(event.position()):
                return self.picked.emit(item)
        if self.box.contains(event.position()) and self.changes:
            self.jumped.emit(self.upcoming())

    def paintEvent(self, _):
        p = painter(self)
        r = self.result
        self.cards = []
        if not r or not r["chords"]:
            return
        side = SIDE_WIDE if self.width() >= 1000 else 190
        self.box = QRectF(0, 0, side - 10, self.height())
        self.draw_now(p, r, r["chords"][self.index])
        self.draw_tape(p, r, QRectF(side, 0, self.width() - side, self.height()))

    def draw_now(self, p, r, chord):
        wide, high = self.box.width(), self.height()
        align = Qt.AlignLeft | Qt.AlignVCenter
        found = r.get("sections") or []
        part = next((s[2] for s in found if s[0] <= self.position < s[1]), "")
        text(p, QRectF(4, 0, wide, 15), f"СЕЙЧАС · {part.upper()}" if part else "СЕЙЧАС", 10,
             T["mu"], 800, align=align, elide=True)
        roomy = high >= 118
        size = min(52 if roomy else 36, int(wide / max(2, len(chord_value(chord))) * 1.2))
        text(p, QRectF(4, 17, wide, size + 10), chord_value(chord), size, None, 800, True, align)
        y = 17 + size + 14
        roman, function = model.degree(r, chord)
        line = f"{roman} ступень · {ROLES.get(function, function)}" if roman else "вне лада"
        change = self.upcoming()
        dev = next((d for d in r.get("devs", []) if d["start"] <= self.position < d["end"]), None)
        rows = [(line, T["fg"], 800)]
        if change:
            rows.append((f"{model.key_title(change['to'])} с {model.stamp(change['at'])} ›",
                         T["ac"], 800))
        elif dev:
            rows.append((f"отклонение в {dev['val']}", warn(), 800))
        rows.append((note_names(r, chord), T["mu"], 700))
        for value, colour, weight in rows:
            if y + 16 > high:
                break
            text(p, QRectF(4, y, wide, 16), value, 11, colour, weight, align=align, elide=True)
            y += 18

    def draw_tape(self, p, r, area):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(area, 16, 16)
        p.save()
        p.setClipRect(area)
        head = area.x() + area.width() * HEAD
        for i, chord in enumerate(r["chords"]):
            left = head + (chord["start"] - self.position) * self.speed
            wide = (chord["end"] - chord["start"]) * self.speed - 4
            if left + wide < area.x() or left > area.right() or wide < 2:
                continue
            box = QRectF(left, area.y() + 8, wide, area.height() - 16)
            self.cards.append((box.intersected(area), chord))
            roman, function = model.degree(r, chord)
            current = i == self.index
            colour = QColor(function_color(function))
            colour.setAlpha(255 if current else 105)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.drawRoundedRect(box, 13, 13)
            if chord["st"] == "doubt":
                p.setPen(QPen(warn(), 1.8, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(3, 3, -3, -3), 10, 10)
            if wide < 28:
                continue
            ink = "#FFFFFF" if current else T["fg"]
            value = chord_value(chord)
            size = 22
            while size > 10 and QFontMetricsF(face(size, 800, True)).horizontalAdvance(value) > wide - 18:
                size -= 1
            inside = box.adjusted(10, 0, -4, 0)
            text(p, QRectF(inside.x(), box.center().y() - 24, inside.width(), 28), value, size, ink,
                 800, True, Qt.AlignLeft | Qt.AlignVCenter)
            below = f"{roman} · {function}" if roman else "?"
            text(p, QRectF(inside.x(), box.center().y() + 6, inside.width(), 16), below, 11, ink, 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        p.restore()
        p.setPen(QPen(QColor(T["fg"]), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(head, area.y() + 3), QPointF(head, area.bottom() - 3))


class Seek(QWidget):
    """Весь трек по разделам: сколько уже прозвучало; щелчок перематывает."""
    sought = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.position = None, 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Перемотка по разделам")
        self.setMouseTracking(True)

    def show_result(self, result):
        self.result, self.position = result, 0.0
        self.update()

    def follow(self, t):
        if self.result and abs(t - self.position) * self.width() / self.result["duration"] >= 1:
            self.position = t
            self.update()

    def parts(self):
        total = self.result["duration"]
        found = self.result.get("sections") or [[0.0, total, "Весь трек"]]
        starts = [0.0] + [s[0] for s in found[1:]]
        return list(zip(starts, starts[1:] + [total], [s[2] for s in found]))

    def time_at(self, x):
        return max(0.0, min(1.0, x / max(1, self.width()))) * self.result["duration"]

    def mousePressEvent(self, event):
        if self.result:
            self.sought.emit(min(self.result["duration"] - .05, self.time_at(event.position().x())))

    def mouseMoveEvent(self, event):
        if self.result:
            at = self.time_at(event.position().x())
            name = next((n for a, b, n in self.parts() if a <= at < b), "")
            self.setToolTip(f"{name} · {model.stamp(at)}")

    def paintEvent(self, _):
        p = painter(self)
        if not self.result:
            return
        p.setPen(Qt.NoPen)
        total = self.result["duration"]
        for start, end, _name in self.parts():
            box = QRectF(start / total * self.width(), self.height() / 2 - 4,
                         max(2.0, (end - start) / total * self.width() - 3), 8)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 4, 4)
            done = min(1.0, max(0.0, (self.position - start) / max(.01, end - start)))
            if done:
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(box.x(), box.y(), max(8.0, box.width() * done), 8), 4, 4)
        p.setBrush(tint(T["fg"], 255))
        p.drawEllipse(QPointF(max(6.0, min(self.width() - 6.0, self.position / total * self.width())),
                              self.height() / 2), 6, 6)
