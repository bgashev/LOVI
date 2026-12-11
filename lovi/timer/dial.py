"""«Циферблат»: окно LOVI Timer. Слева — кольцо с ручкой и отсчётом, справа — три плашки.

Всё рисуется в макете 996×600 и целиком масштабируется под окно."""
import math
import sys
import time

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .. import stats, voiceparts
from ..metro.kit import Kit
from ..metro.orbit import Orbital, plain, text
from ..showcase import glass_lens
from ..toolparts import heading
from ..voiceparts import badge, cool, fill, flat, pick
from ..widgets import T
from . import engine as eng

W, H = 996, 600
CENTRE = QPointF(270, 250)
RING, AWAKE = 160, 226
CARD_X, CARD_W = 556, 440
RED = "#E5484D"

# значки из макета: сетка 24×24, линия 1,9
PATHS = {
    "power": "M12 3v8|M6.3 6.8a8 8 0 1 0 11.4 0",
    "moon": "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z",
    "restart": "M20 12a8 8 0 1 1-2.3-5.6|M20 4v5h-5",
    "clock": "M12 7v5l3 2|M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
    "alarm": "M19 13a7 7 0 1 1-14 0 7 7 0 0 1 14 0z|M12 10v3.5h2.5|M5 3L2.5 5.5|M19 3l2.5 2.5",
    "hour": "M5 3h14|M5 21h14|M7 3c0 5 10 5 10 9s-10 4-10 9|M17 3c0 5-10 5-10 9s10 4 10 9",
    "task": "M12 4v11|M7 10l5 5 5-5|M5 20h14",
    "sun": "M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0z|M12 2v2|M12 20v2|M4.9 4.9l1.4 1.4|M17.7 17.7l1.4 1.4|"
           "M2 12h2|M20 12h2|M4.9 19.1l1.4-1.4|M17.7 6.3l1.4-1.4",
    "mon": "M3 5h18v11H3z|M8 20h8|M12 16v4",
    "plus": "M12 5v14|M5 12h14",
    "minus": "M5 12h14",
    "inf": "M7 9a3 3 0 1 0 0 6c3 0 7-6 10-6a3 3 0 1 1 0 6c-3 0-7-6-10-6z",
}
ACT_ICONS = {"off": "power", "sleep": "moon", "restart": "restart"}
WHEN_ICONS = {"in": "hour", "at": "alarm", "after": "task"}
_images = {}


def dark():
    return QColor(T["bg"]).lightness() < 128


def tone(act):
    return {"off": T["ac"], "sleep": "#7C83E8", "restart": "#22A99A"}[act]


def gold():
    return "#F5C15A" if dark() else "#F0A92E"


def alpha(colour, a):
    c = QColor(colour)
    c.setAlpha(a)
    return c


def image(name, colour, size, width=1.9):
    key = (name, QColor(colour).name(QColor.HexArgb), size, width)
    if key not in _images:
        paths = "".join(f'<path d="{d}"/>' for d in PATHS[name].split("|"))
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               f'stroke="{QColor(colour).name()}" stroke-opacity="{QColor(colour).alphaF():.3f}" '
               f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')
        picture = QImage(size * 4, size * 4, QImage.Format_ARGB32_Premultiplied)
        picture.fill(Qt.transparent)
        p = QPainter(picture)
        p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode())).render(p)
        p.end()
        if len(_images) > 200:
            _images.clear()
        _images[key] = picture
    return _images[key]


def icon(p, name, rect, colour, width=1.9):
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(rect, image(name, colour, max(int(round(rect.width())), 8), width))
    p.restore()


def _sign(p, name, rect, colour):
    icon(p, name.partition(":")[2], rect.adjusted(-.75, -.75, .75, .75), colour)


for _name in PATHS:
    voiceparts.EXTRA["timer:" + _name] = _sign


def clock(stamp):
    return time.strftime("%H:%M", time.localtime(stamp))


def fmt(seconds):
    s = max(0, math.ceil(seconds))
    h, m, c = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{c:02d}" if h else f"{m:02d}:{c:02d}"


def span(minutes):
    minutes = int(round(minutes))
    if minutes >= 60:
        return f"{minutes // 60} ч {minutes % 60} мин" if minutes % 60 else f"{minutes // 60} ч"
    return f"{minutes} мин"


class TimerView(Orbital, Kit, QWidget):
    edited = Signal()

    def __init__(self, window=None):
        super().__init__()
        self.timer = eng.shared(window)
        self.hits, self.over, self.drag = [], None, None
        self.spin = None            # (сколько полных оборотов, прошлый угол) или False — мимо кольца
        self.lit = 0.0              # когда включили «Не спать»: лучи вырастают по одному
        self.was_awake = self.timer.awake
        self.setMouseTracking(True)
        self.setMinimumSize(720, 440)
        self.tick = QTimer(self)
        self.tick.setInterval(33)
        self.tick.timeout.connect(self.update)
        self.timer.changed.connect(self.update)

    def showEvent(self, event):
        self.tick.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.tick.stop()
        super().hideEvent(event)

    def fit(self):
        scale = min(self.width() / W, self.height() / H)
        return scale, QPointF((self.width() - W * scale) / 2, 0)

    def changed(self):
        self.edited.emit()
        self.update()

    # --- что показывать -------------------------------------------------------
    def value(self):
        return self.timer.left()

    def warn(self):
        t = self.timer
        return t.running and not t.waiting and t.left() <= eng.WARN

    def job_name(self):
        for job, name, _ in self.timer.jobs():
            if job is self.timer.job:
                return name
        return "задачи"

    def subline(self):
        t = self.timer
        verb = eng.ACTS[t.act][1]
        if self.warn():
            return "Сохрани, что не сохранено"
        if t.when == "after" and (t.waiting or not t.running):
            return f"{verb} через минуту после «{self.job_name()}»"
        return f"{verb} в {clock(time.time() + self.value())}"

    # --- действия ---------------------------------------------------------------
    def act(self, key):
        self.timer.set_act(key)
        self.changed()

    def when(self, key):
        self.timer.set_when(key)
        self.changed()

    def minutes(self, value):
        self.timer.set_minutes(value)
        self.changed()

    def step(self, sign):
        t = self.timer
        if t.when == "at":
            t.shift_at(15 * sign)
        else:
            if t.when != "in":
                t.minutes = max(1, round(self.value() / 60))
            self.minutes(t.minutes + 5 * sign)
        self.changed()

    def go(self):
        if self.timer.running:
            self.timer.cancel()
        elif self.timer.start():
            stats.track("tool.timer")
        self.update()

    def more(self):
        self.timer.add(10)
        self.update()

    def awake(self, on=None):
        self.timer.set_awake(not self.timer.awake if on is None else on)
        self.changed()

    def duration(self, minutes):
        self.timer.set_awake(self.timer.awake, minutes)
        self.changed()

    def screen(self):
        self.timer.set_screen(not self.timer.screen)
        self.changed()

    @staticmethod
    def angle(point):
        """Угол от «12 часов» по часовой стрелке, 0..360."""
        return (math.degrees(math.atan2(point.x() - CENTRE.x(), CENTRE.y() - point.y())) + 360) % 360

    def turn(self, point):
        t = self.timer
        if t.running:
            return
        if self.spin is None:
            radius = math.hypot(point.x() - CENTRE.x(), point.y() - CENTRE.y())
            if not 128 <= radius <= 212:
                self.spin = False
                return
            if t.when != "in":
                t.minutes = max(1, min(eng.LIMIT, round(self.value() / 60)))
            self.spin = [int((t.minutes - .001) // 60), None]
        if self.spin is False:
            return
        turns, last = self.spin
        a = self.angle(point)
        if last is not None:
            if last > 270 and a < 90:
                turns += 1
            elif last < 90 and a > 270:
                turns -= 1
        value = turns * 60 + round(a / 6)
        if value < 1:
            value, turns = 1, 0
        if value > eng.LIMIT:
            value, turns = eng.LIMIT, eng.LIMIT // 60 - 1
        self.spin = [turns, a]
        self.minutes(value)

    def mouseReleaseEvent(self, event):
        self.spin = None
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if not self.timer.running:
            self.step(1 if event.angleDelta().y() > 0 else -1)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.go()
        elif event.key() in (Qt.Key_Up, Qt.Key_Right, Qt.Key_Plus) and not self.timer.running:
            self.step(1)
        elif event.key() in (Qt.Key_Down, Qt.Key_Left, Qt.Key_Minus) and not self.timer.running:
            self.step(-1)
        else:
            super().keyPressEvent(event)

    # --- рисование ----------------------------------------------------------------
    def draw(self, p):
        if self.timer.awake and not self.was_awake:
            self.lit = time.monotonic()
        self.was_awake = self.timer.awake
        self.dial(p)
        y = self.what(p, 0)
        y = self.when_card(p, y + 12)
        self.awake_card(p, y + 12)

    def dial(self, p):
        t = self.timer
        flat(p, QRectF(.5, .5, 539, H - 1), 24)
        self.hit(QRectF(CENTRE.x() - 215, CENTRE.y() - 215, 430, 430), self.turn, "dragxy")
        warn = self.warn()
        pulse = .5 + .5 * math.sin(time.monotonic() * 6)
        colour = QColor(RED if warn else tone(t.act))

        # «Не спать»: тёплое свечение, золотое кольцо и лучи
        if t.awake:
            glow = QRadialGradient(CENTRE, 250)
            glow.setColorAt(.55, alpha(gold(), 0))
            glow.setColorAt(.82, alpha(gold(), 24 if dark() else 46))
            glow.setColorAt(1, alpha(gold(), 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(CENTRE, 250, 250)
            share = t.awake_left() / t.awake_total if t.awake_minutes else 1.0
            box = QRectF(CENTRE.x() - AWAKE, CENTRE.y() - AWAKE, 2 * AWAKE, 2 * AWAKE)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(alpha(gold(), 60), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawEllipse(box)
            p.setPen(QPen(QColor(gold()), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, 90 * 16, round(-360 * 16 * share))
            since = time.monotonic() - self.lit
            for i in range(36):
                grow = max(0.0, min(1.0, (since - i * .02) / .3))
                if grow <= 0:
                    continue
                a = math.radians(i * 10)
                inner, outer = 232, 232 + 7 * grow
                p.setPen(QPen(alpha(gold(), 200), 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(CENTRE.x() + math.sin(a) * inner, CENTRE.y() - math.cos(a) * inner),
                           QPointF(CENTRE.x() + math.sin(a) * outer, CENTRE.y() - math.cos(a) * outer))

        # деления и подписи минут
        for i in range(60):
            a = math.radians(i * 6)
            inner = 178 if i % 5 == 0 else 183
            p.setPen(QPen(alpha(T["fg"], 70 if i % 5 == 0 else 34), 1.5 if i % 5 == 0 else 1,
                          Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(CENTRE.x() + math.sin(a) * inner, CENTRE.y() - math.cos(a) * inner),
                       QPointF(CENTRE.x() + math.sin(a) * 190, CENTRE.y() - math.cos(a) * 190))
        for minute in (0, 15, 30, 45):
            a = math.radians(minute * 6)
            spot = QPointF(CENTRE.x() + math.sin(a) * 205, CENTRE.y() - math.cos(a) * 205)
            text(p, QRectF(spot.x() - 14, spot.y() - 9, 28, 18), str(minute), plain(11), T["mu"])

        # кольцо: дорожка и дуга оставшегося (один оборот — час)
        value = self.value() / 60
        turns = max(0, int((value - 1e-6) // 60))
        rest = value - turns * 60
        sweep = rest * 6
        box = QRectF(CENTRE.x() - RING, CENTRE.y() - RING, 2 * RING, 2 * RING)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cool(), 18, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(box)
        if warn:
            colour.setAlphaF(.55 + .45 * pulse)
        p.setPen(QPen(colour, 18, Qt.SolidLine, Qt.RoundCap))
        if sweep > .3:
            p.drawArc(box, 90 * 16, round(-sweep * 16))

        # ручка: матовое стекло с цветной точкой
        a = math.radians(sweep)
        knob = QPointF(CENTRE.x() + math.sin(a) * RING, CENTRE.y() - math.cos(a) * RING)
        glass_lens(p, QRectF(knob.x() - 19, knob.y() - 19, 38, 38), 19)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(RED if warn else tone(t.act)))
        p.drawEllipse(knob, 5, 5)

        # отсчёт
        if turns:
            self.chip(p, CENTRE.y() - 84, "hour", f"+{turns} ч", T["mu"], fill())
        text(p, QRectF(CENTRE.x() - 140, CENTRE.y() - 56, 280, 72), fmt(self.value()),
             plain(56, QFont.Light), RED if warn else T["fg"])
        text(p, QRectF(CENTRE.x() - 140, CENTRE.y() + 18, 280, 20), self.subline(), plain(13),
             RED if warn else T["mu"])
        if t.awake:
            words = "не сплю ещё " + fmt(t.awake_left()) if t.awake_minutes else "не сплю, пока не выключишь"
            self.chip(p, CENTRE.y() + 50, "sun", words, gold(), alpha(gold(), 38))

        # капсула действий
        line = 512
        if t.running:
            wide = 96 + 140 + 12
            left = CENTRE.x() - wide / 2
            self.round_pill(p, QRectF(left, line, 96, 44), "+10 мин", self.more, "plus",
                            enabled=not t.waiting)
            self.dark_pill(p, QRectF(left + 108, line, 140, 44), "Отменить", self.go)
        else:
            left = CENTRE.x() - (52 * 2 + 170 + 16) / 2
            back = QRectF(left - 4, line - 4, 52 * 2 + 8, 52)
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawRoundedRect(back, 26, 26)
            off = t.when == "after"
            self.round_sign_icon(p, QRectF(left, line, 44, 44), "minus", lambda: self.step(-1), off)
            self.round_sign_icon(p, QRectF(left + 52, line, 44, 44), "plus", lambda: self.step(1), off)
            self.accent_pill(p, QRectF(left + 120, line, 170, 44), "Запустить", self.go, tone(t.act))
        note = t.problem
        if not note and sys.platform == "darwin" and t.act in ("off", "restart") and not t.running:
            note = "macOS один раз спросит разрешение для System Events: разреши"
        if not note and t.running:
            note = "Жду, пока закончится работа" if t.waiting else "Таймер идёт и когда окно закрыто"
        if not note:
            note = "Крути ручку по кольцу · колесо мыши — по 5 минут"
        text(p, QRectF(16, 566, 508, 18), note, plain(11), T["ac"] if t.problem else T["mu"])

    def chip(self, p, y, glyph, words, colour, back):
        face = plain(12, QFont.DemiBold)
        wide = QFontMetricsF(face).horizontalAdvance(words) + 46
        rect = QRectF(CENTRE.x() - wide / 2, y, wide, 26)
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(rect, 13, 13)
        icon(p, glyph, QRectF(rect.x() + 12, rect.y() + 6.5, 13, 13), colour)
        text(p, QRectF(rect.x() + 30, rect.y(), wide - 40, 26), words, face, colour,
             Qt.AlignLeft | Qt.AlignVCenter)

    def round_sign_icon(self, p, rect, glyph, action, off=False):
        hover = not off and self.over_next()
        if not off:
            self.hit(rect, action)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]) if hover else Qt.NoBrush)
        p.drawEllipse(rect)
        icon(p, glyph, QRectF(rect.center().x() - 9, rect.center().y() - 9, 18, 18),
             alpha(T["fg"], 80) if off else T["fg"])

    def accent_pill(self, p, rect, words, action, colour):
        hover = self.over_next()
        self.hit(rect, action)
        c = QColor(colour)
        if hover:
            c = c.lighter(108)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        icon(p, ACT_ICONS[self.timer.act],
             QRectF(rect.x() + 20, rect.center().y() - 8, 16, 16), "#ffffff")
        text(p, rect.adjusted(26, 0, 0, 0), words, plain(14, QFont.DemiBold), "#ffffff")

    def dark_pill(self, p, rect, words, action):
        hover = self.over_next()
        self.hit(rect, action)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]).lighter(130) if hover else QColor(T["fg"]))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        text(p, rect, words, plain(14, QFont.DemiBold), T["bg"])

    def round_pill(self, p, rect, words, action, glyph, enabled=True):
        hover = enabled and self.over_next()
        if enabled:
            self.hit(rect, action)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if hover else fill())
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        ink = T["fg"] if enabled else alpha(T["fg"], 90)
        icon(p, glyph, QRectF(rect.x() + 14, rect.center().y() - 7, 14, 14), ink)
        text(p, rect.adjusted(22, 0, -4, 0), words, plain(13, QFont.DemiBold), ink)

    # --- плашки справа ----------------------------------------------------------
    def head(self, p, y, high, glyph, colour, title, hint):
        flat(p, QRectF(CARD_X + .5, y + .5, CARD_W - 1, high - 1), 24)
        p.drawImage(QRectF(CARD_X + 14, y + 12, 43, 43), badge("timer:" + glyph, colour))
        text(p, QRectF(CARD_X + 68, y + 15, 260, 20), title, heading(14), T["fg"],
             Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(CARD_X + 68, y + 35, 300, 16), hint, plain(11), T["mu"],
             Qt.AlignLeft | Qt.AlignVCenter)

    def choice(self, p, y, items, current, setter):
        """Капсула выбора со значками: items = (ключ, подпись, значок или None)."""
        face = plain(13)
        metrics = QFontMetricsF(face)
        widths = [(metrics.horizontalAdvance(words) if words else 0) + (22 if glyph else 0)
                  + (24 if words else 26) for _, words, glyph in items]
        keys = [key for key, _, _ in items]

        def draw(p, i, cell, colour):
            _, words, glyph = items[i]
            if not words:
                icon(p, glyph, QRectF(cell.center().x() - 8, cell.center().y() - 8, 16, 16), colour)
                return
            wide = metrics.horizontalAdvance(words) + (22 if glyph else 0)
            x = cell.center().x() - wide / 2
            if glyph:
                icon(p, glyph, QRectF(x, cell.center().y() - 8, 16, 16), colour)
                x += 22
            text(p, QRectF(x, cell.y(), wide, cell.height()), words, face, colour,
                 Qt.AlignLeft | Qt.AlignVCenter)

        self.lens(p, CARD_X + 16, y, widths, keys.index(current) if current in keys else -1,
                  [lambda k=k: setter(k) for k in keys], draw)

    def what(self, p, y):
        t = self.timer
        self.head(p, y, 118, ACT_ICONS[t.act], tone(t.act), "Что сделать", eng.ACTS[t.act][3])
        self.choice(p, y + 63, [(k, v[0], ACT_ICONS[k]) for k, v in eng.ACTS.items()], t.act, self.act)
        return y + 118

    def when_card(self, p, y):
        t = self.timer
        jobs = t.jobs() if t.when == "after" else []
        rows = min(len(jobs), 3 if not t.awake else 2) if jobs else 1
        high = 118 + (50 * rows + 6 if t.when == "after" else 56)
        hints = {"in": "Крути ручку на циферблате", "at": "Выбери время на часах",
                 "after": "Дождусь, пока закончится"}
        self.head(p, y, high, "clock", T["ac"], "Когда", hints[t.when])
        self.choice(p, y + 63, [(k, words, WHEN_ICONS[k]) for k, words in eng.WHENS], t.when, self.when)
        line = y + 116
        if t.when == "in":
            presets = (15, 30, 60, 90)
            current = presets.index(t.minutes) if t.minutes in presets and not t.running else -1
            self.lens(p, CARD_X + 16, line, [72] * 4, current,
                      [lambda m=m: self.minutes(m) for m in presets],
                      lambda p, i, cell, colour: text(p, cell, span(presets[i]), plain(13), colour))
        elif t.when == "at":
            run = t.running
            self.capsule(p, QRectF(CARD_X + 16, line, 150, 40),
                         (("−", 36, None if run else lambda: self.step(-1)), (clock(t.at), 70, None),
                          ("+", 36, None if run else lambda: self.step(1))))
            left = max(1, round((t.at - time.time()) / 60))
            words = "через " + span(left)
            icon(p, "hour", QRectF(CARD_X + 182, line + 13, 14, 14), T["mu"])
            text(p, QRectF(CARD_X + 202, line, 220, 40), words, plain(12), T["mu"],
                 Qt.AlignLeft | Qt.AlignVCenter)
        elif not jobs:
            text(p, QRectF(CARD_X + 16, line, CARD_W - 32, 40),
                 "Сейчас в LOVI ничего не работает. Запусти загрузку или конвертер.", plain(12), T["mu"],
                 Qt.AlignLeft | Qt.AlignVCenter)
        else:
            for i, (job, name, share) in enumerate(jobs[:rows]):
                self.job_row(p, QRectF(CARD_X + 16, line + i * 50, CARD_W - 32, 44), job, name, share)
        return y + high

    def job_row(self, p, rect, job, name, share):
        t = self.timer
        on = job is t.job
        hover = not t.running and self.over_next()
        if not t.running:
            self.hit(rect, lambda j=job: (t.pick_job(j), self.changed()))
        p.setPen(pick() if on else Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if hover else fill())
        p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 14, 14)
        icon(p, "task", QRectF(rect.x() + 14, rect.center().y() - 8, 16, 16), T["fg" if on else "mu"])
        text(p, QRectF(rect.x() + 40, rect.y(), 220, rect.height()), name, plain(13), T["fg"],
             Qt.AlignLeft | Qt.AlignVCenter)
        if share is None:
            return
        share = max(0.0, min(1.0, share))
        bar = QRectF(rect.right() - 150, rect.center().y() - 3, 96, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(bar, 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(6, bar.width() * share), 6), 3, 3)
        text(p, QRectF(rect.right() - 50, rect.y(), 38, rect.height()), f"{share * 100:.0f}%",
             plain(12, QFont.DemiBold), T["fg"], Qt.AlignRight | Qt.AlignVCenter)

    def awake_card(self, p, y):
        t = self.timer
        high = 186 if t.awake else 76
        hint = "Компьютер не уснёт сам" if t.awake else "Чтобы компьютер не уснул сам"
        self.head(p, y, high, "sun", gold(), "Не спать", hint)
        self.toggle(p, QRectF(CARD_X + CARD_W - 66, y + 25, 46, 26), t.awake, lambda: self.awake(), gold())
        if not t.awake:
            return
        items = [(m, span(m) if m else "", None if m else "inf") for m in eng.DURATIONS]
        self.choice(p, y + 63, items, t.awake_minutes, self.duration)
        row = QRectF(CARD_X + 16, y + 118, CARD_W - 32, 52)
        hover = self.over_next()
        self.hit(row, self.screen)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if hover else fill())
        p.drawRoundedRect(row, 16, 16)
        icon(p, "mon", QRectF(row.x() + 14, row.center().y() - 9, 18, 18), T["fg"])
        text(p, QRectF(row.x() + 44, row.y(), 260, row.height()), "Экран тоже не гаснет", plain(13), T["fg"],
             Qt.AlignLeft | Qt.AlignVCenter)
        self.toggle(p, QRectF(row.right() - 54, row.center().y() - 12, 42, 24), t.screen, None, gold())

    def toggle(self, p, rect, on, action, colour):
        if action:
            self.hit(rect.adjusted(-6, -6, 6, 6), action)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour) if on else cool())
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        r = rect.height() / 2 - 3
        x = rect.right() - r - 3 if on else rect.left() + r + 3
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(x, rect.center().y()), r, r)
