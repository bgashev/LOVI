"""Части экрана нот: карта песни, карточка «Сейчас», падающие клавиши, полоска листа, правка ноты."""
import bisect

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..studio import card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import model
from .deck import ROLES, keyboard, note_names
from .icons import IconButton
from .lanes import chord_value, function_color, warn

NAMES = ("До", "До♯", "Ре", "Ми♭", "Ми", "Фа", "Фа♯", "Соль", "Ля♭", "Ля", "Си♭", "Си")
BLACKS = {1, 3, 6, 8, 10}
TURN = .35              # секунд до смены аккорда, за которые он уезжает, а следующий приезжает


def pitch_name(midi):
    return f"{NAMES[midi % 12]} {midi // 12 - 1}"


def chord_at(chords, t):
    return next((i for i, c in enumerate(chords) if t < c["end"]), len(chords) - 1)


def turning(chords, t):
    """Место в ряду аккордов дробью: за миг до смены плавно переезжает к следующему."""
    index = chord_at(chords, t)
    now = chords[index]
    window = min(TURN, (now["end"] - now["start"]) / 2)
    part = 1 - (now["end"] - t) / window if window > 0 and index < len(chords) - 1 else 0
    part = max(0.0, min(1.0, part))
    return index + part * part * (3 - 2 * part)


def chord_color(result, chord):
    return warn() if chord["st"] == "doubt" else function_color(model.degree(result, chord)[1])


class Words:
    """Названия аккордов крупно: чем дальше от «сейчас», тем прозрачнее и сильнее размытие."""

    def __init__(self, size):
        self.size, self.cache = size, {}

    def picture(self, value, color, ratio, blurred):
        key = (value, QColor(color).name(), ratio, blurred)
        if key not in self.cache:
            font = face(self.size, 800, True)
            pad = self.size * .5
            wide = int(QFontMetricsF(font).horizontalAdvance(value) + 2 * pad)
            made = QPixmap(int(wide * ratio), int(self.size * 2 * ratio))
            made.fill(Qt.transparent)
            p = QPainter(made)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(ratio, ratio)
            text(p, QRectF(0, 0, wide, self.size * 2), value, self.size, color, 800, True)
            p.end()
            if blurred:     # сжать и растянуть обратно — размытие без тяжёлых эффектов
                full, steps = made.size(), [2, 4, 8 * max(1, round(ratio)), 4, 2, 1]
                for step in steps:
                    made = made.scaled(max(1, full.width() // step), max(1, full.height() // step),
                                       Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            made.setDevicePixelRatio(ratio)
            if len(self.cache) > 120:
                self.cache.clear()
            self.cache[key] = made
        return self.cache[key]

    def draw(self, p, value, color, centre, far, ratio, scale=1.0):
        """far: 0 — звучит сейчас, 1 — сосед и дальше."""
        near = max(0.0, 1 - far * 1.6)
        for blurred, alpha in ((False, near), (True, (1 - near) * max(0.0, .62 - .2 * far))):
            if alpha > .01:
                image = self.picture(value, color, ratio, blurred)
                w, h = image.width() / ratio * scale, image.height() / ratio * scale
                p.setOpacity(alpha)
                p.drawPixmap(QRectF(centre.x() - w / 2, centre.y() - h / 2, w, h), image,
                             QRectF(image.rect()))
        p.setOpacity(1)

    def wide(self, value):
        return QFontMetricsF(face(self.size, 800, True)).horizontalAdvance(value)


class SongMap(QWidget):
    """Вся песня одной полосой: громкость и цвета функций. Щёлкнуть или вести — перейти."""
    sought = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.at, self.loop, self.image = None, 0.0, None, None
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Карта песни: перемотка")

    def show_result(self, result):
        self.result, self.image = result, None
        self.update()

    def follow(self, at, loop=None):
        self.at, self.loop = at, loop
        self.update()

    def mousePressEvent(self, event):
        if self.result:
            share = max(0.0, min(1.0, event.position().x() / max(1, self.width())))
            self.sought.emit(share * self.result["duration"])

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.mousePressEvent(event)

    def resizeEvent(self, _):
        self.image = None

    def strips(self):
        """Два готовых рисунка волны: до бегунка и после. Перерисовывать их на каждый кадр незачем."""
        ratio, high = self.devicePixelRatioF(), self.height() - 14
        wave, step = self.result["wave"], 4
        count = max(1, self.width() // step)
        out = []
        for tone in (T["ac"], T["line"]):
            made = QPixmap(int(self.width() * ratio), int(self.height() * ratio))
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)
            p = QPainter(made)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tone))
            for i in range(count):
                a = i * len(wave) // count
                level = max(wave[a:max(a + 1, (i + 1) * len(wave) // count)], default=0)
                tall = max(3.0, float(level) * high)
                p.drawRoundedRect(QRectF(i * step, (high - tall) / 2, step - 1.3, tall), 1.3, 1.3)
            p.end()
            out.append(made)
        return out

    def paintEvent(self, _):
        if not self.result or not self.result["duration"]:
            return
        p = painter(self)
        if self.image is None or self.image[0] != T["bg"]:
            self.image = (T["bg"], self.strips())
        w, h = self.width(), self.height()
        scale = w / self.result["duration"]
        x = self.at * scale
        for made, a, b in ((self.image[1][0], 0, x), (self.image[1][1], x, w)):
            p.setClipRect(QRectF(a, 0, b - a, h))
            p.drawPixmap(0, 0, made)
        p.setClipping(False)
        p.setPen(Qt.NoPen)
        for chord in self.result["chords"]:
            color = QColor(chord_color(self.result, chord))
            color.setAlphaF(1 if chord["start"] <= self.at < chord["end"] else .45)
            p.setBrush(color)
            a, b = chord["start"] * scale, chord["end"] * scale
            p.drawRoundedRect(QRectF(a, h - 7, max(1.0, b - a - 1), 6), 3, 3)
        if self.loop:
            shade = QColor(T["ac"])
            shade.setAlpha(44)
            p.setBrush(shade)
            a, b = (v * scale for v in self.loop)
            p.drawRoundedRect(QRectF(a, 0, b - a, h - 10), 8, 8)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(min(w - 3, max(0, x - 1.5)), 0, 3, h - 10), 1.5, 1.5)


class Side(QWidget):
    """Карточка «Сейчас» рядом с листом: аккорд, его роль, клавиши, доли, данные песни."""
    picked = Signal(object)
    WIDE = 252

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.at, self.count, self.words = None, 0.0, (1, 4), Words(50)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Открыть аккорд в разборе")
        self.setAccessibleName("Аккорд сейчас")

    def follow(self, result, at, count):
        self.result, self.at, self.count = result, at, count
        self.update()

    def mousePressEvent(self, _):
        if self.result and self.result["chords"]:
            self.picked.emit(self.result["chords"][chord_at(self.result["chords"], self.at)])

    def facts(self):
        r = self.result
        meter = next((m["val"] for m in r.get("meters", []) if m["start"] <= self.at < m["end"]), "?")

        def said(value, look):
            try:
                return look(float(value)).replace(".", ",")
            except (TypeError, ValueError):     # тишина или не расслышали
                return "нет"
        return [("Темп", said(r["bpm"]["val"], lambda v: f"≈{v:.0f}")),
                ("Размер", meter if meter != "?" else f"{self.count[1]}/4"),
                ("Тональность", model.part_at(r, self.at)["val"]),
                ("Строй", said(r["a4"]["val"], lambda v: f"{v:.0f} Гц")),
                ("Громкость", said(r["lufs"], lambda v: f"{v:.1f} LUFS")),
                ("Пик", said(r["peak"], lambda v: f"{v:.1f} дБ"))]

    def paintEvent(self, _):
        r = self.result
        if not r or not r["chords"]:
            return
        p = painter(self)
        w, h = self.width(), self.height()
        card(p, QRectF(0, 0, w, h), 20)
        left, wide = 18, w - 36
        line = Qt.AlignLeft | Qt.AlignVCenter
        chords = r["chords"]
        index = chord_at(chords, self.at)
        chord = chords[index]
        roman, function = model.degree(r, chord)
        doubt = chord["st"] == "doubt"
        role = "Не уверен, проверь на слух" if doubt else \
            f"{ROLES.get(function, function).capitalize()} · {roman}" if roman else "Вне лада"
        text(p, QRectF(left, 16, wide, 18), role, 12, warn() if doubt else T["mu"], 600, align=line,
             elide=True)
        place = turning(chords, self.at)
        ratio = self.devicePixelRatioF()
        p.save()
        p.setClipRect(QRectF(1, 34, w - 2, 74))
        for k in (index, index + 1):
            if k < len(chords) and abs(k - place) < 1:
                value = chord_value(chords[k])
                scale = min(1.0, wide / max(1.0, self.words.wide(value)))
                centre = QPointF(left + self.words.wide(value) * scale / 2, 71 + (k - place) * 46)
                self.words.draw(p, value, chord_color(r, chords[k]), centre, abs(k - place), ratio, scale)
        p.restore()
        y = 114
        keyboard(p, QRectF(left, y, wide, 46), chord, chord_color(r, chord))
        text(p, QRectF(left, y + 52, wide, 18), note_names(r, chord), 12, T["fg"], 600, align=line, elide=True)
        y += 84
        number, size = self.count
        step = (wide + 7) / size
        p.setPen(Qt.NoPen)
        for i in range(size):
            p.setBrush(QColor(T["ac"]) if i + 1 == number else cool())
            p.drawRoundedRect(QRectF(left + i * step, y, step - 7, 9), 4.5, 4.5)
        y += 28
        facts = self.facts()
        for n in range(0, min(len(facts), 2 * max(0, int((h - y - 74) // 44))), 2):
            for k, (title, value) in enumerate(facts[n:n + 2]):
                x = left + k * wide / 2
                text(p, QRectF(x, y, wide / 2 - 6, 16), title, 11, T["mu"], 500, align=line)
                text(p, QRectF(x, y + 16, wide / 2 - 6, 20), value, 14, T["fg"], 700, align=line, elide=True)
            y += 44
        if h - y >= 60:
            after = next((c for c in chords[index + 1:] if c["val"] != chord["val"]), None)
            text(p, QRectF(left, h - 60, wide, 16), "Дальше", 11, T["mu"], 500, align=line)
            text(p, QRectF(left, h - 43, wide, 28), chord_value(after) if after else "конец", 19,
                 chord_color(r, after) if after else T["mu"], 800, True, line, elide=True)


class Fall(QWidget):
    """Ноты падают на рояль. Левая рука синяя, правая коралловая; сверху плывут аккорды."""
    AHEAD = 4.2     # секунд от верха до клавиш

    def __init__(self, parent=None):
        super().__init__(parent)
        self.timing = self.result = None
        self.at, self.hands, self.top = 0.0, [True, True], 90
        self.words, self.low, self.high, self.spans = Words(54), 48, 84, []
        self.setAccessibleName("Падающие ноты")

    def show_song(self, result, timing):
        self.result, self.timing, self.spans = result, timing, []
        if timing:
            when = timing.record.time
            # белая клавиша видна между одинаковыми нотами подряд: конец чуть раньше
            self.spans = sorted((when(a), max(when(a) + .05, when(b) - .03), midi, hand)
                                for a, b, midi, hand, *_ in timing.notes)
            pitches = [n[2] for n in timing.notes] or [60]
            low, high = min(pitches), max(pitches)
            while high - low < 36:
                low, high = low - 6, high + 6
            self.low, self.high = max(21, low - low % 12), min(108, high + 11 - high % 12)
        self.begins = [n[0] for n in self.spans]
        self.longest = max((n[1] - n[0] for n in self.spans), default=0)
        self.update()

    def follow(self, at):
        self.at = at
        self.update()

    def keys(self):
        """{midi: (x, ширина)}"""
        whites = [m for m in range(self.low, self.high + 1) if m % 12 not in BLACKS]
        unit, out, n = self.width() / len(whites), {}, 0
        for midi in range(self.low, self.high + 1):
            if midi % 12 in BLACKS:
                out[midi] = (n * unit - unit * .31, unit * .62)
            else:
                out[midi] = (n * unit, unit)
                n += 1
        return out

    @staticmethod
    def tone(hand):
        return QColor(T["ac"]) if hand else function_color("T")

    def paintEvent(self, _):
        if not self.result or not self.timing:
            return
        p = painter(self)
        w, h = self.width(), self.height()
        deep = max(76.0, min(132.0, h * .24))
        floor, keys = h - deep, self.keys()
        speed = max(60.0, (floor - self.top) / self.AHEAD)
        lit = {}
        p.save()
        p.setClipRect(QRectF(0, self.top, w, floor - self.top))
        line = QColor(T["line"])
        for start in self.timing.starts:
            y = floor - (self.timing.record.marks[start] - self.at) * speed
            if self.top <= y <= floor:
                p.fillRect(QRectF(0, y, w, 1), line)
        p.setPen(Qt.NoPen)
        lo = bisect.bisect_left(self.begins, self.at - self.longest)
        hi = bisect.bisect_right(self.begins, self.at + self.AHEAD + .1)
        for black in (False, True):         # чёрные клавиши лежат поверх белых, и ноты на них тоже
            for a, b, midi, hand in self.spans[lo:hi]:
                if (midi % 12 in BLACKS) != black or b < self.at or midi not in keys:
                    continue
                x, wide = keys[midi]
                y, y2 = floor - (b - self.at) * speed, floor - (a - self.at) * speed
                color, on = self.tone(hand), self.hands[hand]
                now = a <= self.at < b and on
                if now:
                    lit[midi] = color
                    glow = QLinearGradient(0, floor - 90, 0, floor)
                    soft = QColor(color)
                    soft.setAlpha(0)
                    glow.setColorAt(0, soft)
                    soft.setAlpha(90)
                    glow.setColorAt(1, soft)
                    p.fillRect(QRectF(x - wide * .3, floor - 90, wide * 1.6, 90), glow)
                p.setOpacity(1 if on else .16)
                p.setBrush(color.darker(118) if black and on else color)
                box = QRectF(x + 1.5, y, wide - 3, max(6.0, y2 - y))
                round_ = min(7.0, box.width() / 2, box.height() / 2)
                p.drawRoundedRect(box, round_, round_)
                p.setOpacity(1)
        p.restore()
        self.piano(p, keys, floor, deep, lit)
        self.chords(p, w)

    def piano(self, p, keys, y, high, lit):
        for black in (False, True):
            for midi, (x, wide) in keys.items():
                if (midi % 12 in BLACKS) != black:
                    continue
                color = lit.get(midi)
                p.setPen(Qt.NoPen if black else QPen(QColor("#CFC7BA"), 1))
                p.setBrush(color or QColor("#24211E" if black else "#FFFDF9"))
                box = QRectF(x + .5, y - 8, wide - 1, (high * .62 if black else high) + 6)
                p.save()
                p.setClipRect(QRectF(x, y, wide, high))
                p.drawRoundedRect(box, 5, 5)
                p.restore()
                if midi % 12 == 0 and wide >= 14:
                    text(p, QRectF(x, y + high - 21, wide, 14), f"C{midi // 12 - 1}", 9,
                         "#FFFFFF" if color else "#8D857A", 700)

    def chords(self, p, wide):
        chords = self.result["chords"]
        if not chords:
            return
        place, ratio = turning(chords, self.at), self.devicePixelRatioF()
        gap = max(130.0, min(230.0, wide * .19))
        for k in range(max(0, int(place) - 2), min(len(chords), int(place) + 5)):
            far = k - place
            centre = QPointF(wide / 2 + far * gap, 42 + min(1.0, abs(far)) * 6)
            self.words.draw(p, chord_value(chords[k]), chord_color(self.result, chords[k]), centre,
                            abs(far), ratio, 1 - .42 * min(1.0, abs(far)))


class NoteCard(QWidget):
    """Правка одной ноты: всплывает рядом с ней."""
    asked = Signal(str)
    SIZE = (304, 152)

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.title, self.line, self.can = "", "", True
        self.first = [IconButton(icon, "", lambda kind=kind: self.asked.emit(kind), "flat", self)
                      for icon, kind in (("up", "up"), ("down", "down"), ("play", "hear"), ("bin", "drop"))]
        self.second = [IconButton("", name, lambda kind=kind: self.asked.emit(kind), "flat", self)
                       for name, kind in (("Короче", "shorter"), ("Длиннее", "longer"), ("В левую", "hand"))]
        for item, tip in zip(self.first, ("Выше на полтона", "Ниже на полтона", "Послушать", "Убрать ноту")):
            item.setToolTip(tip)
            item.setAccessibleName(tip)
        self.hide()

    def show_note(self, midi, hand, line, can, spot):
        """spot — прямоугольник ноты в координатах родителя. can — эту ноту можно править."""
        self.title, self.line, self.can = pitch_name(midi), line, can
        self.second[2].setText("В левую" if hand else "В правую")
        for item in (*self.first[:2], self.first[3], *self.second):
            item.setVisible(can)
        w, h = self.SIZE[0], self.SIZE[1] if can else 74
        room = self.parentWidget()
        x = max(8, min(room.width() - w - 8, spot.center().x() - w / 2))
        y = spot.top() - h - 10 if spot.top() - h - 10 > 4 else min(room.height() - h - 8, spot.bottom() + 10)
        self.setGeometry(int(x), int(y), w, h)
        for n, item in enumerate(self.first if can else [self.first[2]]):
            item.setGeometry(w - 12 - 38 * ((4 if can else 1) - n), 14, 38, 38)
        cell = (w - 24) // 3
        for n, item in enumerate(self.second):
            item.setGeometry(12 + n * cell, h - 52, cell, 40)
        self.show()
        self.raise_()
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 20)
        align = Qt.AlignLeft | Qt.AlignVCenter
        room = self.width() - (184 if self.can else 70)
        text(p, QRectF(18, 14, room, 24), self.title, 17, None, 800, True, align, elide=True)
        if not self.can:
            return text(p, QRectF(18, 42, room, 18), self.line, 11, T["mu"], 500, align=align, elide=True)
        text(p, QRectF(18, 62, self.width() - 36, 18), self.line, 12, T["mu"], 500, align=align, elide=True)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(10, self.height() - 54, self.width() - 20, 44), 22, 22)
