"""«Цифры»: окно LOVI Timer. Слева — крупные ЧЧ:ММ:СС со стрелками, справа — три плашки.

Всё рисуется в макете 996×540. На большом окне (вариант B «Крупные цифры», 14 дек 2026)
карточки справа растут не больше чем в 1,25 раза, а плашка с цифрами дальше, до 2 раз;
всё вместе стоит по центру окна."""
import math
import sys
import time

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QTransform
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .. import stats, voiceparts
from ..metro.kit import Kit
from ..metro.orbit import Orbital, plain, text
from ..toolparts import heading
from ..voiceparts import badge, cool, fill, flat, pick
from ..widgets import T
from . import engine as eng

W, H = 996, 540
CENTRE = QPointF(270, 270)
CARD_X, CARD_W = 556, 440
RED = "#E5484D"
GAP = 16          # между плашкой цифр и карточками
CARDS_MAX = 1.25  # карточки не крупнее этого: как в обычном окне
DIAL_MAX = 2.0    # плашка с цифрами растёт дальше, до этого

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
    "up": "M6 15l6-6 6 6",
    "down": "M6 9l6 6 6-6",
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


ROLL = .5            # секунд на смену цифры
_glyphs = {}


def glyph_image(char, colour, blurred):
    """Цифра отдельной картинкой в двойном размере; размытая копия — для мягкой смены."""
    key = (char, colour.name(), blurred)
    if key not in _glyphs:
        picture = QImage(160, 260, QImage.Format_ARGB32_Premultiplied)
        picture.fill(Qt.transparent)
        p = QPainter(picture)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(2, 2)
        p.setFont(plain(86, QFont.Light))
        p.setPen(QColor(colour.name()))
        p.drawText(QRectF(0, 5, 80, 120), Qt.AlignCenter, char)
        p.end()
        if blurred:
            small = picture.scaled(22, 36, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            picture = small.scaled(160, 260, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        if len(_glyphs) > 120:
            _glyphs.clear()
        _glyphs[key] = picture
    return _glyphs[key]


def clock(stamp):
    return time.strftime("%H:%M", time.localtime(stamp))


def fmt(seconds):
    s = max(0, math.ceil(seconds))
    h, m, c = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{c:02d}" if h else f"{m:02d}:{c:02d}"


def span(minutes):
    seconds = int(round(minutes * 60))
    if seconds % 60 and seconds < 3600:
        return f"{seconds // 60} мин {seconds % 60} с" if seconds >= 60 else f"{seconds} с"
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
        self.rolls = {}             # смена цифр: что было, что стало и когда
        self.columns = []           # где на макете часы, минуты и секунды: для колеса мыши
        self.lit = 0.0              # когда включили «Не спать»: лучи вырастают по одному
        self.was_awake = self.timer.awake
        self.setMouseTracking(True)
        self.setMinimumSize(720, 400)
        self.tick = QTimer(self)
        self.tick.setInterval(16)
        self.tick.timeout.connect(self.update)
        self.timer.changed.connect(self.update)

    def showEvent(self, event):
        self.tick.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.tick.stop()
        super().hideEvent(event)

    def fit(self):
        """Обычный масштаб макета: карточки не крупнее, чем в окне по умолчанию."""
        scale = min(self.width() / W, self.height() / H, CARDS_MAX)
        return scale, QPointF((self.width() - W * scale) / 2, 0)

    cards_h = 400.0   # высота стопки карточек справа (в точках макета), меряется при рисовании
    xf = QTransform()

    def parts(self):
        """Где плашка с цифрами и где карточки: (масштаб, угол) для каждой."""
        k = min(self.width() / W, self.height() / H, CARDS_MAX)
        dial = min(DIAL_MAX, self.height() / H, (self.width() - (GAP + CARD_W) * k) / 540)
        dial = max(k, dial)
        wide = 540 * dial + (GAP + CARD_W) * k
        left = (self.width() - wide) / 2
        top = max(0.0, (self.height() - H * dial) / 2) if dial > k else 0.0
        cards_top = top + max(0.0, (H * dial - self.cards_h * k) / 2) if dial > k else top
        return (dial, QPointF(left, top)), (k, QPointF(left + 540 * dial + GAP * k, cards_top))

    def where(self, event):
        return event.position()   # кнопки хранятся уже в точках окна (см. hit)

    def hit(self, rect, action, kind="click"):
        self.hits.append((self.xf.mapRect(QRectF(rect)), action, kind))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        self.hits = []
        (dial, at), (k, cards) = self.parts()
        if self.timer.awake and not self.was_awake:
            self.lit = time.monotonic()
        self.was_awake = self.timer.awake
        p.save()
        p.translate(at)
        p.scale(dial, dial)
        self.xf = self.dial_xf = p.worldTransform()
        self.dial(p)
        p.restore()
        p.save()
        p.translate(cards)
        p.scale(k, k)
        p.translate(-CARD_X, 0)
        self.xf = p.worldTransform()
        y = self.what(p, 0)
        y = self.when_card(p, y + 12)
        self.awake_card(p, y + 12)
        self.cards_h = y + 12 + (186 if self.timer.awake else 76)
        p.restore()
        p.end()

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
        self.nudge(15 * sign if self.timer.when == "at" else 5 * sign)

    def nudge(self, minutes):
        """Сдвинуть время на столько минут: стрелки у цифр, колесо мыши и клавиши."""
        t = self.timer
        if t.running or t.when == "after":
            return
        if t.when == "at":
            t.shift_at(minutes)
        else:
            if t.when != "in":
                t.minutes = max(1, round(self.value() / 60))
            wanted = t.minutes + minutes
            if abs(minutes) >= 1:       # часы и минуты не уводят ниже минуты, секунды — ниже секунды
                wanted = max(wanted, min(t.minutes, 1))
            self.minutes(wanted)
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

    def wheelEvent(self, event):
        if self.timer.running:
            return
        sign = 1 if event.angleDelta().y() > 0 else -1
        spot, back = event.position(), getattr(self, "dial_xf", None)
        if back is not None and back.isInvertible():
            spot = back.inverted()[0].map(spot)   # колонки цифр записаны в точках макета
        for rect, minutes in self.columns:       # колесо над цифрами крутит именно их
            if rect.contains(spot):
                return self.nudge(sign * minutes)
        self.step(sign)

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
        """Слева «Цифры»: крупные ЧЧ:ММ:СС со стрелками, под ними строка и капсула действий."""
        t = self.timer
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(0, 0, 540, H), 24, 24)
        warn = self.warn()
        pulse = .5 + .5 * math.sin(time.monotonic() * 6)
        ink = QColor(RED if warn else T["fg"])
        if warn:
            ink.setAlphaF(.6 + .4 * pulse)
        left = max(0, int(self.value() + .999))
        parts = (left // 3600, left // 60 % 60, left % 60)
        centres = (CENTRE.x() - 160, CENTRE.x(), CENTRE.x() + 160)
        steps = (60, 1, 1 / 60)     # в минутах: час, минута, секунда
        editable = not t.running and t.when != "after"
        self.columns = []
        top, digits_y, down = 112, 150, 282
        for centre, value, label, step in zip(centres, parts, ("часы", "минуты", "секунды"), steps):
            if editable and (t.when != "at" or step >= 1):
                self.columns.append((QRectF(centre - 75, top, 150, down + 44 - top), step))
                self.arrow(p, centre, top, "up", lambda d=step: self.nudge(d))
                self.arrow(p, centre, down, "down", lambda d=step: self.nudge(-d))
            self.number(p, centre, digits_y, label, value, ink)
            text(p, QRectF(centre - 75, 322, 150, 18), label, plain(11), T["mu"])
        for x in (CENTRE.x() - 80, CENTRE.x() + 80):
            colour = QColor(ink)
            colour.setAlphaF(.35)
            text(p, QRectF(x - 20, digits_y - 4, 40, 120), ":", plain(86, QFont.Light), colour)
        text(p, QRectF(16, 352, 508, 22), self.subline(), plain(14), RED if warn else T["mu"])
        if t.awake:
            words = "не сплю ещё " + fmt(t.awake_left()) if t.awake_minutes else "не сплю, пока не выключишь"
            self.chip(p, 386, "sun", words, gold(), alpha(gold(), 38))

        # капсула действий
        line = 448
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
            p.setBrush(QColor(T["card"]))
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
            note = "Стрелки или колесо мыши над часами, минутами и секундами"
        text(p, QRectF(16, 506, 508, 18), note, plain(11), T["ac"] if t.problem else T["mu"])

    def number(self, p, centre, y, key, value, ink):
        """Две цифры; сменившаяся плавно уезжает и растворяется, новая встаёт на её место."""
        now, new = time.monotonic(), f"{value:02d}"
        state = self.rolls.get(key)
        if state is None:
            state = self.rolls[key] = [value, new, new, -ROLL, 1]
        if state[2] != new:
            # обратный отсчёт: новая приходит сверху; 00→59 при отсчёте — тоже «вниз»
            up = value > state[0] and not (self.timer.running and state[0] == 0)
            state[:] = [value, state[2], new, now, -1 if up else 1]
        _, old, new, began, way = state
        k = min(1.0, (now - began) / ROLL)
        ease = 1 - (1 - k) ** 4
        step = QFontMetricsF(plain(86, QFont.Light)).horizontalAdvance("0")
        for i in range(2):
            x = centre - step + i * step + step / 2
            if old[i] == new[i] or k >= 1:
                self.digit(p, x, y, new[i], ink, 0, 1, 0)
                continue
            self.digit(p, x, y, old[i], ink, way * 46 * ease, max(0.0, 1 - ease * 1.6), min(1.0, ease * 3))
            self.digit(p, x, y, new[i], ink, -way * 46 * (1 - ease), min(1.0, ease * 1.3),
                       max(0.0, 1 - ease * 1.5))

    def digit(self, p, x, y, char, ink, shift, opacity, blur):
        if opacity <= 0:
            return
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        size = 1 - .18 * (1 - opacity)
        rect = QRectF(x - 40 * size, y + 60 + shift - 65 * size, 80 * size, 130 * size)
        base = p.opacity() * opacity * ink.alphaF()
        for soft, share in ((False, 1 - blur), (True, blur)):
            if share > 0:
                p.setOpacity(base * share)
                p.drawImage(rect, glyph_image(char, ink, soft))
        p.restore()

    def arrow(self, p, centre, y, glyph, action):
        """Малая стрелка над или под цифрами: круг с тонкой обводкой."""
        rect = QRectF(centre - 17, y - 3, 34, 34)
        hover = self.over_next()
        self.hit(rect.adjusted(-4, -4, 4, 4), action)
        p.setPen(QPen(QColor(T["fg"]) if hover else alpha(T["mu"], 120), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(rect)
        icon(p, glyph, QRectF(rect.center().x() - 8, rect.center().y() - 8, 16, 16), T["fg" if hover else "mu"])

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
        hints = {"in": "Стрелки над цифрами или готовое", "at": "Выбери время на часах",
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
