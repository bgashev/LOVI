"""Окно Timer, вариант «Компакт» (2 янв 2027): одна узкая колонка по центру.

Строки «Что» и «Когда» с переключателями, под ними барабаны ЧЧ:ММ:СС (колесо мыши или клик по
соседнему числу), готовые значения, «Не спать» и «Запустить». Рисуется в макете шириной 460."""
import math
import sys
import time

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QTransform
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .. import stats
from ..metro.kit import Kit
from ..metro.orbit import Orbital, plain, text
from ..voiceparts import fill
from ..widgets import T
from . import engine as eng

RED = "#E5484D"
W = 460           # ширина колонки в макете
LABEL = 92        # подписи «Что» и «Когда» слева
SCALE_MAX = 1.5   # на большом окне колонка растёт не больше этого
R = 10            # скругление плашек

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
        self.columns = []           # где на макете барабаны: для колеса мыши
        self.slides = {}            # куда доехала подсветка в каждом переключателе
        self.open = 1.0 if self.timer.awake else 0.0    # насколько раскрыта строка «Не спать»
        self.high = 440.0           # высота колонки, меряется при рисовании
        self.xf = QTransform()
        self.setMouseTracking(True)
        self.setMinimumSize(W, 400)
        self.tick = QTimer(self)
        self.tick.setInterval(16)
        self.tick.timeout.connect(self.animate)
        self.timer.changed.connect(self.update)

    def showEvent(self, event):
        self.tick.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.tick.stop()
        super().hideEvent(event)

    def animate(self):
        self.open += ((1.0 if self.timer.awake else 0.0) - self.open) * .22
        if abs(self.open - (1.0 if self.timer.awake else 0.0)) < .005:
            self.open = 1.0 if self.timer.awake else 0.0
        self.update()

    def fit(self):
        """Масштаб и угол колонки: по центру окна, не крупнее SCALE_MAX."""
        scale = max(.5, min(SCALE_MAX, self.width() / W, self.height() / max(self.high, 440.0)))
        return scale, QPointF((self.width() - W * scale) / 2, max(0.0, (self.height() - self.high * scale) / 2))

    def where(self, event):
        return event.position()   # кнопки хранятся уже в точках окна (см. hit)

    def hit(self, rect, action, kind="click"):
        self.hits.append((self.xf.mapRect(QRectF(rect)), action, kind))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.hits = []
        scale, at = self.fit()
        p.translate(at)
        p.scale(scale, scale)
        self.xf = p.worldTransform()
        high = self.draw(p)
        p.end()
        if abs(high - self.high) > .5:      # высота поменялась: перерисовать по центру
            self.high = high
            self.update()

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

    def note(self):
        t = self.timer
        if t.problem:
            return t.problem
        if t.running:
            return "Жду, пока закончится работа" if t.waiting else ""
        if sys.platform == "darwin" and t.act in ("off", "restart"):
            return "macOS один раз спросит разрешение для System Events: разреши"
        if t.when == "after":
            return ""
        return "Колесо мыши или клик по соседнему числу"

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
        """Сдвинуть время на столько минут: барабаны, колесо мыши и клавиши."""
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
        scale, at = self.fit()
        spot = (event.position() - at) / scale
        for rect, minutes in self.columns:       # колесо над барабаном крутит именно его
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
        """Колонка сверху вниз. Возвращает свою высоту."""
        t = self.timer
        acts = [(k, v[0], ACT_ICONS[k]) for k, v in eng.ACTS.items()]
        whens = [(k, words, WHEN_ICONS[k]) for k, words in eng.WHENS]
        self.label(p, 0, "power", "Что")
        self.segment(p, "act", LABEL, 0, W - LABEL, acts, t.act, self.act)
        self.label(p, 48, "clock", "Когда")
        self.segment(p, "when", LABEL, 48, W - LABEL, whens, t.when, self.when)
        y = 100
        if t.when == "after" and not t.running:
            y = self.jobs_panel(p, y)
        else:
            y = self.drums(p, y)
        if t.when == "in" and not t.running:
            y = self.presets(p, y + 10)
        elif t.when == "at" and not t.running:
            left = max(1, round((t.at - time.time()) / 60))
            text(p, QRectF(0, y + 10, W, 30), "через " + span(left), plain(13), T["mu"])
            y += 40
        y = self.bottom(p, y + 14)
        if self.open > 0:
            y = self.awake_row(p, y)
        warn = self.warn()
        if t.when != "after" or t.running or t.jobs():
            text(p, QRectF(0, y + 12, W, 20), self.subline(), plain(13), RED if warn else T["mu"])
            y += 32
        note = self.note()
        if note:
            text(p, QRectF(0, y + 2, W, 18), note, plain(11), T["ac"] if t.problem else alpha(T["mu"], 180))
        return y + 22

    def label(self, p, y, glyph, words):
        icon(p, glyph, QRectF(2, y + 11, 16, 16), T["mu"])
        text(p, QRectF(26, y, LABEL - 26, 38), words, plain(13), T["mu"], Qt.AlignLeft | Qt.AlignVCenter)

    def segment(self, p, name, x, y, wide, items, current, setter, accent=None):
        """Переключатель: общая подложка, подсветка плавно переезжает к выбранному."""
        face = plain(13, QFont.DemiBold)
        metrics = QFontMetricsF(face)
        needs = [(metrics.horizontalAdvance(words) if words else 0) + (21 if glyph else 0) for _, words, glyph in items]
        spare = (wide - 6 - sum(needs)) / len(items)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(x, y, wide, 38), R, R)
        cells, left = [], x + 3
        for need in needs:
            cells.append(QRectF(left, y + 3, need + spare, 32))
            left += need + spare
        keys = [key for key, _, _ in items]
        if current in keys:
            goal = cells[keys.index(current)]
            was = self.slides.get(name, (goal.x(), goal.width()))
            now = tuple(a + (b - a) * .3 for a, b in zip(was, (goal.x(), goal.width())))
            self.slides[name] = now
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(QRectF(now[0], y + 3, now[1], 32), R - 2, R - 2)
        for (key, words, glyph), need, cell in zip(items, needs, cells):
            hover = self.over_next()
            self.hit(cell, lambda k=key: setter(k))
            ink = T["fg"] if key == current or hover else T["mu"]
            at = cell.center().x() - need / 2
            if glyph:
                icon(p, glyph, QRectF(at if words else cell.center().x() - 8, cell.center().y() - 8, 16, 16), ink)
                at += 21
            if words:
                text(p, QRectF(at, cell.y(), need, cell.height()), words, face, ink, Qt.AlignLeft | Qt.AlignVCenter)

    def drums(self, p, y):
        """Барабаны: крупное число, над и под ним соседние (по клику крутят)."""
        t = self.timer
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(0, y, W, 128), R + 2, R + 2)
        warn = self.warn()
        ink = QColor(RED if warn else T["fg"])
        if warn:
            ink.setAlphaF(.6 + .4 * (.5 + .5 * math.sin(time.monotonic() * 6)))
        if t.when == "at" and not t.running:
            when = time.localtime(t.at)
            drums = [("часы", when.tm_hour, 24, 60), ("минуты", when.tm_min, 60, 1)]
        else:
            left = max(0, int(self.value() + .999))
            drums = [("часы", left // 3600, 24, 60), ("минуты", left // 60 % 60, 60, 1),
                     ("секунды", left % 60, 60, 1 / 60)]
        self.columns = []
        gap = W / len(drums)
        editable = not t.running
        for n, (name, value, turn, step) in enumerate(drums):
            centre = gap * n + gap / 2
            if editable:
                self.columns.append((QRectF(centre - 60, y + 6, 120, 116), step))
                for dy, sign in ((8, 1), (78, -1)):
                    cell = QRectF(centre - 30, y + dy, 60, 24)
                    hover = self.over_next()
                    self.hit(cell, lambda d=sign * step: self.nudge(d))
                    text(p, cell, f"{(value + sign) % turn:02d}", plain(17, QFont.Light),
                         T["fg"] if hover else alpha(T["mu"], 130))
            p.save()
            p.translate(centre, y + 55)
            p.scale(.5, .5)
            self.number(p, 0, -60, name, value, ink)
            p.restore()
            text(p, QRectF(centre - 60, y + 104, 120, 16), name, plain(11), T["mu"])
            if n:
                colour = QColor(ink)
                colour.setAlphaF(.3)
                text(p, QRectF(gap * n - 15, y + 34, 30, 40), ":", plain(34, QFont.Light), colour)
        return y + 128

    def presets(self, p, y):
        t = self.timer
        face = plain(12, QFont.DemiBold)
        values = (15, 30, 60, 90)
        widths = [QFontMetricsF(face).horizontalAdvance(span(m)) + 24 for m in values]
        x = (W - sum(widths) - 6 * 3) / 2
        for minutes, wide in zip(values, widths):
            cell = QRectF(x, y, wide, 30)
            hover = self.over_next()
            self.hit(cell, lambda m=minutes: self.minutes(m))
            on = t.minutes == minutes
            p.setPen(QColor(T["ac"]) if on or hover else alpha(T["mu"], 80))
            p.setBrush(alpha(T["ac"], 36) if on else Qt.NoBrush)
            p.drawRoundedRect(cell.adjusted(.5, .5, -.5, -.5), R - 2, R - 2)
            text(p, cell, span(minutes), face, T["fg"] if on or hover else T["mu"])
            x += wide + 6
        return y + 30

    def jobs_panel(self, p, y):
        jobs = self.timer.jobs()[:3]
        high = len(jobs) * 46 + 12 if jobs else 128
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(0, y, W, high), R + 2, R + 2)
        self.columns = []
        if not jobs:
            icon(p, "task", QRectF(W / 2 - 13, y + 24, 26, 26), T["mu"])
            text(p, QRectF(16, y + 60, W - 32, 20), "Сейчас в LOVI ничего не работает", plain(13, QFont.DemiBold), T["fg"])
            text(p, QRectF(16, y + 82, W - 32, 20), "Запусти загрузку или конвертер, и я дождусь конца", plain(12), T["mu"])
        for i, (job, name, share) in enumerate(jobs):
            self.job_row(p, QRectF(6, y + 6 + i * 46, W - 12, 42), job, name, share)
        return y + high

    def job_row(self, p, rect, job, name, share):
        on = job is self.timer.job
        hover = self.over_next()
        self.hit(rect, lambda j=job: (self.timer.pick_job(j), self.changed()))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]) if on else QColor(T["soft"]) if hover else Qt.NoBrush)
        p.drawRoundedRect(rect, R, R)
        icon(p, "task", QRectF(rect.x() + 12, rect.center().y() - 8, 16, 16), T["ac" if on else "mu"])
        words = QFontMetricsF(plain(13)).elidedText(name, Qt.ElideRight, 230)
        text(p, QRectF(rect.x() + 38, rect.y(), 232, rect.height()), words, plain(13), T["fg"], Qt.AlignLeft | Qt.AlignVCenter)
        if share is None:
            return
        share = max(0.0, min(1.0, share))
        bar = QRectF(rect.right() - 152, rect.center().y() - 3, 96, 6)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(bar, 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(6, bar.width() * share), 6), 3, 3)
        text(p, QRectF(rect.right() - 50, rect.y(), 40, rect.height()), f"{share * 100:.0f}%",
             plain(12, QFont.DemiBold), T["fg"], Qt.AlignRight | Qt.AlignVCenter)

    def bottom(self, p, y):
        """Слева «Не спать», справа «Запустить» (или «+10 мин» и «Отменить»)."""
        t = self.timer
        face = plain(13, QFont.DemiBold)
        metrics = QFontMetricsF(face)
        chip = QRectF(0, y, metrics.horizontalAdvance("Не спать") + 92, 38)
        hover = self.over_next()
        self.hit(chip, lambda: self.awake())
        p.setPen(alpha(gold(), 200) if t.awake else alpha(T["mu"], 150 if hover else 80))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(chip.adjusted(.5, .5, -.5, -.5), R, R)
        icon(p, "sun", QRectF(chip.x() + 12, y + 11, 16, 16), gold())
        text(p, QRectF(chip.x() + 36, y, 100, 38), "Не спать", face, T["fg"] if t.awake or hover else T["mu"],
             Qt.AlignLeft | Qt.AlignVCenter)
        self.switch(p, QRectF(chip.right() - 42, y + 10, 32, 18), self.open)
        if t.running:
            stop = metrics.horizontalAdvance("Отменить") + 58
            self.button(p, QRectF(W - stop, y, stop, 38), "Отменить", "power", self.go, None)
            add = metrics.horizontalAdvance("+10 мин") + 40
            if not t.waiting:
                self.button(p, QRectF(W - stop - 8 - add, y, add, 38), "+10 мин", "hour", self.more, None)
        else:
            wide = metrics.horizontalAdvance("Запустить") + 60
            self.button(p, QRectF(W - wide, y, wide, 38), "Запустить", ACT_ICONS[t.act], self.go, tone(t.act))
        return y + 38

    def button(self, p, rect, words, glyph, action, colour):
        hover = self.over_next()
        self.hit(rect, action)
        back = QColor(colour) if colour else QColor(T["soft"]) if hover else fill()
        if colour and hover:
            back = back.lighter(110)
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(rect, R, R)
        ink = "#ffffff" if colour else T["fg"]
        wide = QFontMetricsF(plain(13, QFont.DemiBold)).horizontalAdvance(words) + 23
        x = rect.center().x() - wide / 2
        icon(p, glyph, QRectF(x, rect.center().y() - 8, 16, 16), ink)
        text(p, QRectF(x + 23, rect.y(), wide, rect.height()), words, plain(13, QFont.DemiBold), ink,
             Qt.AlignLeft | Qt.AlignVCenter)

    def switch(self, p, rect, share):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        if share > 0:
            p.setBrush(alpha(gold(), int(255 * share)))
            p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        r = rect.height() / 2 - 3
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(rect.left() + r + 3 + (rect.width() - 2 * r - 6) * share, rect.center().y()), r, r)

    def awake_row(self, p, y):
        """Под «Не спать»: на сколько и гасить ли экран. Раскрывается плавно."""
        t = self.timer
        p.save()
        p.setClipRect(QRectF(0, y, W, 48 * self.open))
        p.setOpacity(self.open)
        top = y + 10 - 48 * (1 - self.open) * .3
        items = [(m, span(m) if m else "", None if m else "inf") for m in eng.DURATIONS]
        self.segment(p, "awake", 0, top, 292, items, t.awake_minutes, self.duration)
        chip = QRectF(300, top, W - 300, 38)
        hover = self.over_next()
        self.hit(chip, self.screen)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if hover else fill())
        p.drawRoundedRect(chip, R, R)
        icon(p, "mon", QRectF(chip.x() + 12, top + 11, 16, 16), T["fg" if t.screen else "mu"])
        text(p, QRectF(chip.x() + 36, top, 70, 38), "Экран", plain(13, QFont.DemiBold), T["fg" if t.screen else "mu"],
             Qt.AlignLeft | Qt.AlignVCenter)
        self.switch(p, QRectF(chip.right() - 42, top + 10, 32, 18), 1.0 if t.screen else 0.0)
        p.restore()
        if t.awake:
            words = "Не сплю ещё " + fmt(t.awake_left()) if t.awake_minutes else "Не сплю, пока не выключишь"
            text(p, QRectF(0, y + 48 * self.open + 4, W, 18), words, plain(11), gold())
            return y + 48 * self.open + 18 * self.open
        return y + 48 * self.open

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
