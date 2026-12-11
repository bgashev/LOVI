"""«Орбита»: такт по кругу. Дуги — доли, точка бежит по ним, темп крутится за кольцо.

Всё рисуется в макете 996×664 и целиком масштабируется под окно."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from ..parts import font
from ..showcase import glass_lens
from ..toolparts import heading
from ..voiceparts import badge, fill, flat
from ..widgets import T
from . import engine as eng
from .kit import tint
from .view import MetroView

W, H = 996, 664
CENTRE = QPointF(258, 253)
RING = 188
DEGREES = 2.5          # на столько градусов поворота приходится 1 BPM
CARD_X, CARD_W = 528, 468


def plain(size, weight=QFont.Medium):
    face = font(size, False)
    face.setWeight(weight)
    return face


def text(p, box, value, face, colour, align=Qt.AlignCenter):
    p.setFont(face)
    p.setPen(QColor(colour))
    p.drawText(QRectF(box), align, value)


def icon(p, path, box, colour, width=1.7):
    """Контур из сетки 24×24, вписанный в box."""
    p.save()
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.restore()


def lines(*runs, circles=(), rounds=()):
    path = QPainterPath()
    for run in runs:
        path.moveTo(*run[0])
        for point in run[1:]:
            path.lineTo(*point)
    for x, y, r in circles:
        path.addEllipse(QPointF(x, y), r, r)
    for x, y, w, h, r in rounds:
        path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


SOUND_ICONS = {
    "click": lines(((12, 3), (12, 6)), ((12, 18), (12, 21)), ((3, 12), (6, 12)), ((18, 12), (21, 12)),
                   circles=((12, 12, 3),)),
    "wood": lines(((8, 12), (16, 12)), rounds=((4, 8, 16, 8, 4),)),
    "tick": lines(((12, 8), (12, 12), (15, 14)), circles=((12, 12, 8),)),
    "cowbell": lines(((8, 4), (16, 4), (19, 18), (5, 18), (8, 4)), ((9, 21), (15, 21))),
    "hat": lines(((3, 10), (12, 7), (21, 10)), ((3, 14), (12, 17), (21, 14)), ((12, 5), (12, 21))),
    "sticks": lines(((4, 20), (18, 5)), ((20, 20), (6, 5))),
    "kick": lines(((7, 18), (5, 21)), ((17, 18), (19, 21)), circles=((12, 11, 8), (12, 11, 2.5))),
    "bell": lines(((6, 17), (6, 11), (8, 7), (12, 5), (16, 7), (18, 11), (18, 17)), ((4, 17), (20, 17)),
                  ((10, 20), (14, 20))),
    "beep": lines(((3, 12), (7, 12), (7, 7), (12, 7), (12, 17), (17, 17), (17, 12), (21, 12))),
    "marimba": lines(((5, 4), (5, 20)), ((10, 5), (10, 18)), ((15, 6), (15, 16)), ((20, 7), (20, 14))),
}


def notes(p, count, box, colour):
    """Деление нотами: четверть, восьмые, триоль, шестнадцатые."""
    heads = {1: (11,), 2: (6, 16), 3: (4, 11, 18), 4: (3, 8.5, 14, 19.5)}[count]
    p.save()
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    ink = QColor(colour)
    for x in heads:
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QPointF(x, 18), 2.6, 2.0)
        p.setPen(QPen(ink, 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x + 2.3, 18), QPointF(x + 2.3, 5))
    if count > 1:
        p.setPen(QPen(ink, 2.2, Qt.SolidLine, Qt.FlatCap))
        for y in (5, 9) if count == 4 else (5,):
            p.drawLine(QPointF(heads[0] + 2.3, y), QPointF(heads[-1] + 2.3, y))
    if count == 3:
        p.setFont(plain(5))
        p.setPen(ink)
        p.drawText(QRectF(0, -2, 26, 7), Qt.AlignCenter, "3")
    p.restore()


class Orbital:
    """Общее для «орбитных» экранов (метроном и тюнер): макет 996×664, плашки, капсулы."""

    def fit(self):
        scale = min(self.width() / W, self.height() / H)
        return scale, QPointF((self.width() - W * scale) / 2, 0)

    def where(self, event):
        scale, origin = self.fit()
        return (event.position() - origin) / scale

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        scale, origin = self.fit()
        p.translate(origin)
        p.scale(scale, scale)
        self.hits = []
        self.draw(p)
        p.end()

    def over_next(self):
        return self.over is not None and self.over == len(self.hits)

    def capsule(self, p, rect, items):
        """Общая подложка с кнопками: items = (подпись, ширина, действие или None)."""
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        x = rect.left() + 4
        for label, wide, action in items:
            cell = QRectF(x, rect.top() + 4, wide, rect.height() - 8)
            if action:
                if self.over_next():
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(T["card"]))
                    p.drawRoundedRect(cell, cell.height() / 2, cell.height() / 2)
                self.hit(cell, action)
            text(p, cell, label, plain(13 if action else 12, QFont.DemiBold), T["fg"])
            x += wide + 2

    def pill(self, p, rect, label, action):
        hover = self.over_next()
        self.hit(rect, action)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if hover else fill())
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        text(p, rect, label, plain(13, QFont.DemiBold), T["fg"])

    def head(self, p, y, high, glyph, title, hint):
        flat(p, QRectF(CARD_X + .5, y + .5, CARD_W - 1, high - 1), 24)
        p.drawImage(QRectF(CARD_X + 14, y + 12, 43, 43), badge(glyph))
        text(p, QRectF(CARD_X + 68, y + 15, 250, 20), title, heading(14), T["fg"],
             Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(CARD_X + 68, y + 35, 250, 16), hint, plain(11), T["mu"],
             Qt.AlignLeft | Qt.AlignVCenter)

    def lens(self, p, x, y, widths, current, actions, draw):
        """Капсула выбора: выбранное под матовой линзой."""
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(x, y, sum(widths) + 3 * (len(widths) - 1) + 8, 40), 20, 20)
        left = x + 4
        for i, (wide, action) in enumerate(zip(widths, actions)):
            cell = QRectF(left, y + 4, wide, 32)
            self.hit(cell, action)
            if i == current:
                glass_lens(p, cell, 16)
            draw(p, i, cell, T["fg" if i == current else "mu"])
            left += wide + 3

    def tiles(self, p, y, items, current, setter):
        """Ряды по пять плиток «значок и подпись»: items = (ключ, подпись, контур)."""
        wide = (CARD_W - 32 - 24) / 5
        for i, (key, name, path) in enumerate(items):
            cell = QRectF(CARD_X + 16 + (i % 5) * (wide + 6), y + (i // 5) * 56, wide, 50)
            on = key == current
            hover = self.over_next()
            self.hit(cell, lambda k=key: setter(k))
            p.setPen(QPen(QColor(T["ac"]), 1.5) if on else Qt.NoPen)
            p.setBrush(QColor(T["card"]) if on else QColor(T["soft"]) if hover else fill())
            p.drawRoundedRect(cell, 14, 14)
            colour = T["fg" if on else "mu"]
            icon(p, path, QRectF(cell.center().x() - 10, cell.y() + 6, 20, 20), colour)
            text(p, QRectF(cell.x(), cell.y() + 29, cell.width(), 16), name, plain(10), colour)


class OrbitView(Orbital, MetroView):
    trainer_open = False

    def __init__(self):
        super().__init__(False)
        self.spin = None      # (прошлый угол, дуга под нажатием, крутили ли)

    # --- действия ---
    def toggle_trainer(self):
        self.trainer_open = not self.trainer_open
        self.update()

    def step_beats(self, step):
        self.engine.set_beats(self.engine.beats + step)
        self.changed()

    def volume_at(self, point, left, wide):
        self.set_volume((point.x() - left) / wide)

    @staticmethod
    def angle(point):
        return math.degrees(math.atan2(point.y() - CENTRE.y(), point.x() - CENTRE.x()))

    def beat_at(self, point):
        """Какая дуга под мышью (или None, если мимо кольца)."""
        radius = math.hypot(point.x() - CENTRE.x(), point.y() - CENTRE.y())
        if not RING - 20 <= radius <= RING + 20:
            return None
        count = len(self.engine.accents)
        return int(((self.angle(point) + 90) % 360) / 360 * count) % count

    def grab(self, point):
        angle = self.angle(point)
        if self.spin is None:
            self.spin = (angle, self.beat_at(point), False)
            return
        last, beat, turned = self.spin
        delta = (angle - last + 180) % 360 - 180
        if abs(delta) >= DEGREES:
            self.bpm(self.engine.bpm + int(delta / DEGREES))
            self.spin = (angle, beat, True)

    def mouseReleaseEvent(self, event):
        if self.spin is not None:
            _, beat, turned = self.spin
            if beat is not None and not turned:
                self.engine.cycle(beat)
                self.changed()
            self.spin = None
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        self.nudge(1 if event.angleDelta().y() > 0 else -1)

    # --- рисование ---
    def draw(self, p):
        self.stage(p)
        self.signature(p, 0)
        self.division(p, 129)
        if not self.trainer_open:
            self.sounds(p, 258)
        self.trainer(p, 258 if self.trainer_open else 488)

    def stage(self, p):
        e = self.engine
        flat(p, QRectF(.5, .5, 515, H - 1), 24)
        self.hit(QRectF(CENTRE.x() - 215, CENTRE.y() - 215, 430, 430), self.grab, "dragxy")
        now = self.player.position()
        beat = now[0] if now is not None else -1
        phase = 0.0
        if now is not None:
            since = now[3] + now[1] * (60 / e.bpm) / max(1, e.sub)
            phase = max(0.0, min(1.0, since / (60 / e.bpm)))

        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawEllipse(CENTRE, 160, 160)
        count = len(e.accents)
        step = 360 / count
        gap = 2.6 if count <= 8 else 1.4
        box = QRectF(CENTRE.x() - RING, CENTRE.y() - RING, 2 * RING, 2 * RING)
        for i, level in enumerate(e.accents):
            on = i == beat
            colour = QColor(T["ac"]) if on else \
                QColor(T["soft"]) if level == 0 else tint("fg", 50) if level == 1 else \
                tint("ac", 136) if level == 2 else tint("ac", 204)
            width = 30 if on else (8, 13, 19, 24)[level]
            wide = max(step - 2 * gap - math.degrees(width / RING), 1.0)   # круглые концы не слипаются
            start = -90 + i * step + (step - wide) / 2
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, round(-start * 16), round(-wide * 16))
            middle = math.radians(-90 + (i + .5) * step)
            spot = QPointF(CENTRE.x() + math.cos(middle) * 142, CENTRE.y() + math.sin(middle) * 142)
            text(p, QRectF(spot.x() - 12, spot.y() - 9, 24, 18), str(i + 1), heading(11),
                 T["ac"] if on else T["mu"])
        turn = math.radians(-90 + (max(beat, 0) + (phase if beat >= 0 else .5)) * step)
        p.setPen(QPen(QColor(T["ac"]), 3))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(CENTRE.x() + math.cos(turn) * RING, CENTRE.y() + math.sin(turn) * RING),
                      11, 11)

        text(p, QRectF(158, 130, 200, 18), "BPM", plain(11), T["mu"])
        text(p, QRectF(108, 148, 300, 100), str(e.bpm), heading(92), T["fg"])
        text(p, QRectF(158, 249, 200, 20), eng.tempo_name(e.bpm), heading(14), T["fg"])
        text(p, QRectF(158, 272, 200, 18), f"{e.beats}/{e.unit}", plain(11), T["mu"])
        self.start(p, QRectF(224, 307, 68, 68))

        problem = self.player.problem if not self.player.on else ""
        text(p, QRectF(16, 524, 484, 20),
             problem or "Крути кольцо, чтобы менять темп · щёлкни по дуге, чтобы менять акцент",
             plain(11), T["ac"] if problem else T["mu"])
        self.capsule(p, QRectF(131, 600, 78, 42), (("−5", 34, lambda: self.nudge(-5)),
                                                   ("−1", 34, lambda: self.nudge(-1))))
        self.pill(p, QRectF(227, 600, 62, 42), "Тап", self.tap)
        self.capsule(p, QRectF(307, 600, 78, 42), (("+1", 34, lambda: self.nudge(1)),
                                                   ("+5", 34, lambda: self.nudge(5))))

    def start(self, p, rect):
        self.hit(rect, self.play)
        on = self.player.on
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if on else "fg"]))
        p.drawEllipse(rect)
        p.setBrush(QColor(T["on" if on else "bg"]))
        c = rect.center()
        if on:
            p.drawRoundedRect(QRectF(c.x() - 8, c.y() - 8, 16, 16), 3, 3)
        else:
            tri = QPainterPath()
            tri.moveTo(c.x() - 7, c.y() - 11)
            tri.lineTo(c.x() + 12, c.y())
            tri.lineTo(c.x() - 7, c.y() + 11)
            tri.closeSubpath()
            p.drawPath(tri)

    def signature(self, p, y):
        e = self.engine
        tail = "доля" if e.beats % 10 == 1 and e.beats != 11 else \
            "доли" if e.beats % 10 in (2, 3, 4) and not 12 <= e.beats <= 14 else "долей"
        self.head(p, y, 117, "bars", "Размер", f"{e.beats} {tail} в такте")
        self.capsule(p, QRectF(CARD_X + CARD_W - 154, y + 12, 138, 42),
                     (("−", 34, lambda: self.step_beats(-1)), (str(e.beats), 58, None),
                      ("+", 34, lambda: self.step_beats(1))))
        names = [f"{b}/{u}" for b, u in eng.SIGNATURES]
        metrics = QFontMetricsF(plain(13))
        widths = [max(40, metrics.horizontalAdvance(n) + 20) for n in names]
        current = eng.SIGNATURES.index((e.beats, e.unit)) if (e.beats, e.unit) in eng.SIGNATURES else -1
        self.lens(p, CARD_X + 16, y + 63, widths, current,
                  [lambda v=v: self.set_signature(*v) for v in eng.SIGNATURES],
                  lambda p, i, cell, colour: text(p, cell, names[i], plain(13), colour))

    def division(self, p, y):
        self.head(p, y, 117, "note", "Деление", "щелчки внутри доли")
        self.lens(p, CARD_X + 16, y + 63, [42] * 4, self.engine.sub - 1,
                  [lambda v=v: self.set_sub(v) for _, _, v in eng.SUBS],
                  lambda p, i, cell, colour: notes(p, i + 1, QRectF(cell.center().x() - 11, cell.y() + 5,
                                                                    22, 22), colour))

    def sounds(self, p, y):
        e = self.engine
        self.head(p, y, 218, "volume", "Звук", "10 тембров и громкость")
        self.tiles(p, y + 63, [(key, name, SOUND_ICONS[key]) for key, name in eng.SOUNDS], e.sound,
                   self.set_sound)
        line = y + 192
        icon(p, lines(((4, 9), (8, 9), (13, 5), (13, 19), (8, 15), (4, 15), (4, 9)),
                      ((17, 9), (19, 12), (17, 15))), QRectF(CARD_X + 16, line - 9, 18, 18), T["mu"])
        left, span = CARD_X + 46, CARD_W - 46 - 66
        self.hit(QRectF(left - 10, line - 14, span + 20, 28),
                 lambda point: self.volume_at(point, left, span), "dragxy")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(left, line - 4, span, 8), 4, 4)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(left, line - 4, max(8, span * e.volume), 8), 4, 4)
        glass_lens(p, QRectF(left + span * e.volume - 17, line - 12, 34, 24), 12)
        text(p, QRectF(CARD_X + CARD_W - 60, line - 10, 44, 20), f"{e.volume * 100:.0f}%",
             plain(12, QFont.DemiBold), T["fg"], Qt.AlignRight | Qt.AlignVCenter)

    def trainer(self, p, y):
        e = self.engine
        self.head(p, y, 233 if self.trainer_open else 76, "trend", "Тренажёр", "тихие такты и ускорение")
        label = "Свернуть" if self.trainer_open else "Настроить"
        self.pill(p, QRectF(CARD_X + CARD_W - 118, y + 17, 102, 32), label, self.toggle_trainer)
        if not self.trainer_open:
            return
        rows = (("Играть, тактов", str(e.play_bars) if e.mute_bars else "всегда", "play_bars", 1, 0, 16),
                ("Молчать, тактов", str(e.mute_bars), "mute_bars", 1, 0, 16),
                ("Ускорять каждые", str(e.climb_bars) if e.climb_bars else "нет", "climb_bars", 1, 0, 32),
                ("Шаг, BPM", f"+{e.climb_step}", "climb_step", 1, 1, 20),
                ("Не быстрее, BPM", str(e.climb_to), "climb_to", 5, eng.LOW, eng.HIGH))
        for i, (title, value, name, step, low, high) in enumerate(rows):
            x = CARD_X + 16 + (i % 2) * 222
            top = y + 63 + (i // 2) * 54
            text(p, QRectF(x, top, 200, 16), title, plain(11), T["mu"], Qt.AlignLeft | Qt.AlignVCenter)
            self.capsule(p, QRectF(x, top + 18, 128, 32),
                         (("−", 28, lambda n=name, s=step, a=low, b=high: self.step_attr(n, -s, a, b)),
                          (value, 60, None),
                          ("+", 28, lambda n=name, s=step, a=low, b=high: self.step_attr(n, s, a, b))))
