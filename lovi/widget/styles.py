"""Три стиля готовых виджетов: приборы, предметы, картины. Здесь только рисунок, данные приходят из kinds."""
import calendar
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QRadialGradient

from ..hotkey import art
from ..studio import rounded, text

LEFT, RIGHT, MID = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter, Qt.AlignCenter
WRAP = Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap
DAYS = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
MONTH = ("Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")
PAD, ROUND, TAU = 20, 28, math.tau
WHITE, PALE = QColor("#FFFFFF"), QColor(255, 255, 255, 200)


# --- общие кисти ---
def tint(colour, alpha):
    out = QColor(colour)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


def mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


def polar(c, r, share):
    return QPointF(c.x() + r * math.sin(share * TAU), c.y() - r * math.cos(share * TAU))


def stroke(p, colour, width=2.0, style=Qt.SolidLine):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), width, style, Qt.RoundCap, Qt.RoundJoin))


def solid(p, fill):
    p.setPen(Qt.NoPen)
    p.setBrush(fill)


def dot(p, c, r, fill):
    solid(p, fill)
    p.drawEllipse(c, r, r)


def slab(p, box, radius, fill):
    solid(p, fill)
    p.drawRoundedRect(box, radius, radius)


def arc(p, c, r, start, share, colour, width):
    """Дуга от start (0 — сверху) по часовой, share — доля круга."""
    if share <= 0:
        return
    stroke(p, colour, width)
    p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), round((90 - start * 360) * 16), -round(min(.9999, share) * 360 * 16))


def ticks(p, c, a, b, n, colour, width=2.2):
    for i in range(n):
        stroke(p, colour(i / n, i), width)
        p.drawLine(polar(c, a, i / n), polar(c, b, i / n))


def fade(box, *colours, across=False):
    out = QLinearGradient(box.topLeft(), box.topRight() if across else box.bottomLeft())
    for n, one in enumerate(colours):
        out.setColorAt(n / (len(colours) - 1), QColor(one))
    return out


def clock_words(now):
    return f"{now.tm_hour}:{now.tm_min:02d}"


def date_words(now):
    return f"{now.tm_mday} {MONTHS[now.tm_mon - 1]}"


def hands(p, c, now, short, long, colour, width):
    stroke(p, colour, width)
    p.drawLine(c, polar(c, short, (now.tm_hour % 12 + now.tm_min / 60) / 12))
    stroke(p, colour, width * .72)
    p.drawLine(c, polar(c, long, now.tm_min / 60))


def month_grid(p, k, box, top, low, look, disc=15):
    """Дни месяца во всю высоту между top и low."""
    now = time.localtime()
    weeks = calendar.Calendar().monthdayscalendar(now.tm_year, now.tm_mon)
    w = (box.width() - 32) / 7
    left = box.left() + 16
    for n, day in enumerate(("пн", "вт", "ср", "чт", "пт", "сб", "вс")):
        text(p, QRectF(left + n * w, top, w, 16), day, 11, look.mu, 600)
    h = (low - top - 18) / len(weeks)
    for row, week in enumerate(weeks):
        for n, day in enumerate(week):
            if not day:
                continue
            cell = QRectF(left + n * w, top + 18 + row * h, w, h)
            if day == now.tm_mday:
                dot(p, cell.center(), disc, look.accent)
            ink = look.on_accent if day == now.tm_mday else tint(look.mu, look.mu.alphaF() * .62) if day < now.tm_mday else look.mu if n > 4 else look.fg
            text(p, cell, str(day), 13, ink, 700)


def field(p, k, box, look, icon, ground=None):
    row = QRectF(box.left() + 16, box.bottom() - 64, box.width() - 32, 48)
    slab(p, row, 24, ground or look.soft)
    k.round(p, "send", QRectF(row.right() - 43, row.top() + 5, 38, 38), look, icon, True)


def ways(p, k, box, look, glass=False):
    w = (box.width() - 32 - 12) / 3
    for n, (key, name) in enumerate(k.WAYS):
        place, on = QRectF(box.left() + 16 + n * (w + 6), box.bottom() - 50, w, 34), k.data.get("way", "press") == key
        if glass:
            k.pill(p, key, place, WHITE if on else QColor(255, 255, 255, 38), QColor("#C8432A") if on else WHITE, words=name)
        else:
            k.round(p, key, place, look, "", on, name)


def orb(p, c, r, look, n=150, turn=0.0):
    """Шар LOVI AI из точек."""
    pale = mix(look.accent, "#FFFFFF", .5) if look.accent != WHITE else look.mu
    solid(p, look.accent)
    for i in range(n):
        y = 1 - 2 * (i + .5) / n
        a, q = i * 2.39996 + turn, math.sqrt(1 - y * y)
        near = q * math.sin(a)
        if near > -.55:
            p.setBrush(tint(pale if i % 5 == 0 else look.accent, .45 + .25 * (near + 1)))
            s = r / 30 * (1.1 + .7 * near)
            p.drawEllipse(QPointF(c.x() + r * q * math.cos(a), c.y() + r * y), s, s)


def wave_height(i, phase, quick=1.0):
    """Столбик звука: 0…1. phase двигается, только пока на виджет смотрят."""
    return abs(math.sin(i * .75 + .5 + phase * 2.1 * quick) * math.sin(i * .19 + .4 + phase * .7))


def screen_of(p, box, lap, frame, glass, stand):
    """Компьютер или ноутбук анфас."""
    slab(p, box, 8, frame)
    slab(p, box.adjusted(5, 5, -5, -5), 4, glass)
    stroke(p, stand, 5)
    c = box.center().x()
    if lap:
        p.drawLine(QPointF(box.left() - 5, box.bottom() + 5), QPointF(box.right() + 5, box.bottom() + 5))
    else:
        p.drawLine(QPointF(c, box.bottom() + 2), QPointF(c, box.bottom() + 7))
        p.drawLine(QPointF(c - 13, box.bottom() + 8), QPointF(c + 13, box.bottom() + 8))


def idle_timer(p, k, box, size, look, make):
    """Кнопки «через сколько выключить»: общие места для всех стилей."""
    if size == "S":
        for n, (key, words) in enumerate((("30", "30 м"), ("60", "1 ч"), ("120", "2 ч"), ("open", ""))):
            make(key, QRectF(box.left() + 14 + n % 2 * 68, box.bottom() - 90 + n // 2 * 40, 64, 36), words)
    else:
        w = (box.width() - 32 - 18) / 4
        for n, (key, words) in enumerate((("30", "30 мин"), ("60", "1 час"), ("120", "2 часа"), ("180", "3 часа"))):
            make(key, QRectF(box.left() + 16 + n * (w + 6), box.bottom() - 58, w, 42), words)


def timer_buttons(p, k, box, look, make):
    """−15, +15 и отмена у идущего таймера в широком размере."""
    for n, (key, words) in enumerate((("less", "−15"), ("more", "+15"), ("stop", ""))):
        make(key, QRectF(box.right() - 152 + n * 46, box.bottom() - 56, 40, 40), words)


def note_words(p, k, place, ink, size=14):
    if k.demo:
        text(p, place, "Визитки, 500 шт,\nдо пятницы", size, ink, 700, align=WRAP)


# ============================================================ 1 · Приборы
class Gauges:
    """Рисунок делают сами данные: стрелки, деления, кольца."""

    @staticmethod
    def note_field(box, size):
        return QRectF(box.left() + 42, box.top() + 18, box.width() - 58, box.height() - 32)

    @staticmethod
    def clock(k, p, box, size, look):
        now = time.localtime()
        c = QPointF(box.left() + 80, box.top() + 80)
        if size == "S":
            ticks(p, c, 60, 66, 60, lambda a, i: look.accent if i == now.tm_sec else look.mu if i <= now.tm_sec else look.soft, 1.8)
            k.big(p, QRectF(c.x() - 50, c.y() - 26, 100, 40), clock_words(now), 32, look, MID)
            text(p, QRectF(c.x() - 50, c.y() + 14, 100, 16), date_words(now), 11.5, look.mu, 600)
            return
        ticks(p, c, 56, 62, 60, lambda a, i: look.soft if i % 5 else look.mu, 1.8)
        hands(p, c, now, 30, 45, look.fg, 5)
        stroke(p, look.accent, 2)
        p.drawLine(polar(c, -12, now.tm_sec / 60), polar(c, 52, now.tm_sec / 60))
        dot(p, c, 4.5, look.accent)
        x = box.left() + 166
        text(p, QRectF(x, box.top() + 36, 150, 18), DAYS[now.tm_wday], 12.5, look.mu, 600, align=LEFT)
        k.big(p, QRectF(x, box.top() + 54, 150, 52), clock_words(now), 46, look)
        text(p, QRectF(x, box.top() + 107, 150, 18), date_words(now), 12.5, look.mu, 600, align=LEFT)

    @staticmethod
    def month(k, p, box, size, look):
        now = time.localtime()
        k.big(p, QRectF(box.left() + PAD, box.top() + 16, 62, 50), str(now.tm_mday), 44, look, ink=look.accent)
        x = box.left() + (84 if now.tm_mday > 9 else 58)
        text(p, QRectF(x, box.top() + 21, 150, 20), DAYS[now.tm_wday], 13, look.fg, 700, align=LEFT)
        text(p, QRectF(x, box.top() + 41, 150, 18), f"{MONTH[now.tm_mon - 1]} {now.tm_year}", 12.5, look.mu, 600, align=LEFT)
        last = calendar.monthrange(now.tm_year, now.tm_mon)[1]
        c = QPointF(box.right() - 42, box.top() + 42)
        arc(p, c, 17, 0, .9999, look.soft, 5)
        arc(p, c, 17, 0, now.tm_mday / last, look.accent, 5)
        text(p, QRectF(c.x() - 14, c.y() - 9, 28, 18), str(last - now.tm_mday), 11, look.fg, 700)
        month_grid(p, k, box, box.top() + 84, box.bottom() - 14, look)

    @staticmethod
    def timer(k, p, box, size, look):
        make = lambda key, place, words: k.round(p, key, place, look, "" if words else "short" if key == "open" else "x", key == "stop" and size == "M", words)
        c = QPointF(box.left() + 80, box.top() + 80)
        if not k.going:
            text(p, QRectF(box.left() + PAD, box.top() + 18, 130, 20), "Выключить", 13, look.fg, 700, align=LEFT)
            text(p, QRectF(box.left() + PAD, box.top() + 38, box.width() - 90, 18), "через" if size == "S" else "через сколько", 12.5, look.mu, 600, align=LEFT)
            m = QPointF(box.right() - 34, box.top() + 36)
            ticks(p, m, 13, 18, 16, lambda a, i: look.accent if i < 5 else look.soft, 2)
            return idle_timer(p, k, box, size, look, make)
        ticks(p, c, 58, 66, 48, lambda a, i: look.accent if a < k.share else look.soft, 2.6)
        k.big(p, QRectF(c.x() - 48, c.y() - 24, 96, 38), k.words, 32, look, MID)
        text(p, QRectF(c.x() - 48, c.y() + 14, 96, 16), k.goal, 11.5, look.mu, 600)
        if size == "S":
            return make("stop", QRectF(box.right() - 34, box.bottom() - 34, 26, 26), "")
        x = box.left() + 170
        text(p, QRectF(x, box.top() + 30, 150, 20), "Выключится в", 12.5, look.mu, 600, align=LEFT)
        k.big(p, QRectF(x, box.top() + 48, 140, 36), k.until, 30, look)
        timer_buttons(p, k, box, look, make)

    @staticmethod
    def disk(k, p, box, size, look):
        c = QPointF(box.left() + 80, box.top() + 86)
        arc(p, c, 56, .625, .75, look.soft, 12)
        arc(p, c, 56, .625, .75 * max(.02, k.share), look.accent, 12)
        number, unit = k.amount(k.free)
        k.big(p, QRectF(c.x() - 42, c.y() - 28, 84, 42), number, 36, look, MID)
        text(p, QRectF(c.x() - 46, c.y() + 14, 92, 16), f"{unit} свободно", 11.5, look.mu, 600)
        if size == "M":
            x = box.left() + 170
            text(p, QRectF(x, box.top() + 34, 140, 18), "Занято", 12.5, look.mu, 600, align=LEFT)
            k.big(p, QRectF(x, box.top() + 52, 140, 40), f"{round(k.share * 100)}%", 34, look)
            text(p, QRectF(x, box.top() + 96, 145, 18), "из " + " ".join(k.amount(k.total)), 12.5, look.mu, 600, align=LEFT)
        k.whole("open", box)

    @staticmethod
    def mic(k, p, box, size, look):
        c, live = QPointF(box.center().x(), box.top() + 72), k.off is False
        for i in range(40):
            swing = abs(math.sin(i * 1.7 + k.phase * 1.6) * math.cos(i * .6 + k.phase * .9))
            stroke(p, tint(look.accent, .35 + .65 * swing) if live else look.soft, 2.6)
            p.drawLine(polar(c, 42, i / 40), polar(c, 49 + 9 * swing if live else 46, i / 40))
        k.round(p, "flip", QRectF(c.x() - 31, c.y() - 31, 62, 62), look, "", live)
        art.sign(p, "mic", QRectF(c.x() - 13, c.y() - 13, 26, 26), look.on_accent if live else look.fg)
        if k.off:
            stroke(p, look.fg, 2.6)
            p.drawLine(c + QPointF(-11, -11), c + QPointF(11, 11))
        text(p, QRectF(box.left() + 10, box.bottom() - 27, box.width() - 20, 18), k.state(), 12.5, look.mu, 600)

    @staticmethod
    def hot(k, p, box, size, look):
        if not k.plans_:
            return empty_plans(k, p, box, size, look)
        if size == "S":
            one, busy = k.now()
            c = QPointF(box.center().x(), box.top() + 44)
            icons = k.icons(one)
            xs = [c.x() + (n - (len(icons) - 1) / 2) * 46 for n in range(len(icons))]
            for x in xs:
                way = QPainterPath(QPointF(c.x(), c.y() + 28))
                way.cubicTo(QPointF(c.x(), c.y() + 48), QPointF(x, c.y() + 42), QPointF(x, c.y() + 56))
                pen = QPen(look.accent, 2, Qt.CustomDashLine, Qt.RoundCap)
                pen.setDashPattern([2, 3])
                pen.setDashOffset(-k.phase * 6)
                p.setBrush(Qt.NoBrush)
                p.setPen(pen)
                p.drawPath(way)
            k.round(p, "go:" + one["id"], QRectF(c.x() - 26, c.y() - 26, 52, 52), look, "stop" if busy else "play", True)
            for x, icon in zip(xs, icons):
                dot(p, QPointF(x, c.y() + 73), 16, look.soft)
                art.sign(p, icon, QRectF(x - 7.5, c.y() + 65.5, 15, 15), look.fg)
            if len(k.plans_) > 1:
                k.round(p, "next", QRectF(box.right() - 38, box.top() + 12, 26, 26), look, "again")
            return text(p, QRectF(box.left() + 12, box.bottom() - 26, box.width() - 24, 17), one["name"], 11.5, look.mu, 600, elide=True)
        text(p, QRectF(box.left() + PAD, box.top() + 16, 200, 20), "HotKey", 13, look.fg, 700, align=LEFT)
        for one, place, busy in k.spread(box, 46, 46):
            back = place.adjusted(0, 0, 0, 0)
            slab(p, back, back.height() / 2, look.soft)
            c = QPointF(back.left() + 23, back.center().y())
            for i in range(16):
                stroke(p, look.accent if busy or i < 16 * min(1, len(one.get("steps", ())) / 8 + .25) else look.mu, 1.8)
                p.drawLine(polar(c, 13, i / 16), polar(c, 16, i / 16))
            art.sign(p, "stop" if busy else "play", QRectF(c.x() - 6.5, c.y() - 6.5, 13, 13), look.fg)
            text(p, back.adjusted(46, 0, -10, 0), one["name"], 12.5, look.fg, 700, align=LEFT, elide=True)
            k.mark("go:" + one["id"], back, p, look)

    @staticmethod
    def link(k, p, box, size, look):
        text(p, QRectF(box.left() + PAD, box.top() + 15, box.width() - 40, 20), k.line("Скачать по ссылке"), 13, look.fg, 700, align=LEFT, elide=True)
        if not k.told:
            text(p, QRectF(box.right() - 130, box.top() + 15, 110, 20), "видео и звук", 12.5, look.mu, 600, align=RIGHT)
        n = int((box.width() - 40) / 8.6)
        for i in range(n):
            h = 8 + 22 * abs(math.sin(i * .9) * math.sin(i * .23 + 1))
            lit = i < n * .38 if not k.told else (i / n - k.beat * .2) % 1 < .4
            slab(p, QRectF(box.left() + PAD + i * 8.6, box.top() + 66 - h / 2, 4, h), 2, look.accent if lit else look.soft)
        field(p, k, box, look, "down")

    @staticmethod
    def ai(k, p, box, size, look):
        orb(p, QPointF(box.right() - 46, box.top() + 48), 30, look, turn=k.phase * .5)
        k.big(p, QRectF(box.left() + PAD, box.top() + 17, box.width() - 120, 30), "Что сделать?", 22, look)
        text(p, QRectF(box.left() + PAD, box.top() + 49, box.width() - 116, 18), "Скажи словами, найду сам", 12.5, look.mu, 600, align=LEFT, elide=True)
        field(p, k, box, look, "up")

    @staticmethod
    def jobs(k, p, box, size, look):
        rows, big = k.rows_[:3], size == "L"
        c, r, w = (QPointF(box.center().x(), box.top() + 106), 82, 15) if big else (QPointF(box.left() + 80, box.top() + 80), 58, 11)
        inks = (look.accent, mix(look.accent, "#FFFFFF", .5) if look.accent != WHITE else look.mu, look.fg)
        for n in range(max(1, len(rows))):
            share = rows[n][1] if rows else 0
            arc(p, c, r - n * (w + 5), 0, .9999, look.soft, w)
            if share is None:                    # сколько осталось, неизвестно: кусочек ходит по кругу
                arc(p, c, r - n * (w + 5), (k.beat * .08) % 1, .22, inks[n], w)
            else:
                arc(p, c, r - n * (w + 5), 0, share, inks[n], w)
        if not rows:
            art.sign(p, "ok", QRectF(c.x() - 16, c.y() - 16, 32, 32), look.accent, 2.6)
            if big:
                k.big(p, QRectF(box.left(), box.top() + 218, box.width(), 34), "Всё сделано", 24, look, MID)
                return text(p, QRectF(box.left(), box.top() + 252, box.width(), 18), "Новые дела появятся здесь", 12.5, look.mu, 600)
            k.big(p, QRectF(box.left() + 166, box.top() + 50, box.width() - 180, 32), "Всё сделано", 20, look)
            return text(p, QRectF(box.left() + 166, box.top() + 82, box.width() - 180, 18), "дел нет", 12.5, look.mu, 600, align=LEFT)
        x, top, step = (box.left() + PAD, box.top() + 216, 32) if big else (box.left() + 149, box.top() + 80 - len(rows) * 16, 32)
        for n, (name, share) in enumerate(rows):
            y = top + n * step
            dot(p, QPointF(x + 5, y + 16), 4.5, inks[n])
            text(p, QRectF(x + 15, y + 6, box.right() - 16 - 34 - x - 15, 20), name, 13, look.fg, 700, align=LEFT, elide=True)
            text(p, QRectF(box.right() - 50, y + 6, 34, 20), k.percent(share), 11.5, look.mu, 600, align=RIGHT)
        if len(k.rows_) > 3 and big:
            text(p, QRectF(box.right() - 90, box.top() + 14, 72, 18), f"ещё {len(k.rows_) - 3}", 12, look.mu, 600, align=RIGHT)

    @staticmethod
    def pcs(k, p, box, size, look):
        text(p, QRectF(box.left() + PAD, box.top() + 15, 220, 20), "Мои компьютеры", 13, look.fg, 700, align=LEFT)
        if not k.rows_:
            return empty_pcs(k, p, box, look)
        w = (box.width() - 2 * PAD + 14) / 3
        for n, (name, words, on, lap, share) in enumerate(k.rows_[:3]):
            x = box.left() + PAD + n * w
            place = QRectF(x + (4 if lap else 0), box.top() + 48, 74, 44)
            p.setOpacity(1 if on else .4)
            screen_of(p, place, lap, look.soft, look.accent if share is not None else tint(look.fg, .1), look.soft)
            if share is not None:
                stroke(p, tint(look.on_accent, .35), 4)
                p.drawLine(QPointF(place.left() + 14, place.center().y()), QPointF(place.right() - 14, place.center().y()))
                stroke(p, look.on_accent, 4)
                p.drawLine(QPointF(place.left() + 14, place.center().y()), QPointF(place.left() + 14 + (place.width() - 28) * max(.02, share), place.center().y()))
            elif on:
                dot(p, place.center(), 4, QColor("#7FCF9A"))
            p.setOpacity(1)
            text(p, QRectF(x, box.top() + 110, w - 8, 18), name, 12, look.fg, 700, align=LEFT, elide=True)
            text(p, QRectF(x, box.top() + 127, w - 8, 17), words, 11.5, look.mu, 600, align=LEFT, elide=True)

    @staticmethod
    def drop(k, p, box, size, look):
        c, over = QPointF(box.center().x(), box.top() + 146), k.over
        for n, r in enumerate((104, 80, 56)):
            r += 5 * math.sin(k.phase * 2.4 - n) * (1 if k.phase else 0) + (6 if over else 0)
            pen = QPen(tint(look.accent, (.22, .44, .66)[n] + (.3 if over else 0)), 2, Qt.SolidLine, Qt.RoundCap)
            if n == 1:
                pen.setDashPattern([1.5, 4.5])
                pen.setDashOffset(-k.phase * 3)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, r, r)
        dot(p, c, 38 if over else 34, look.accent)
        art.sign(p, "down", QRectF(c.x() - 13, c.y() - 13, 26, 26), look.on_accent, 2.3)
        text(p, QRectF(box.left() + PAD, box.top() + 15, box.width() - 40, 20), k.line("Отпускай" if over else "Брось сюда файл"), 13, look.fg, 700, align=LEFT, elide=True)
        ways(p, k, box, look)

    @staticmethod
    def note(k, p, box, size, look):
        stroke(p, look.accent, 2)
        p.drawLine(QPointF(box.left() + 32, box.top() + 1), QPointF(box.left() + 32, box.bottom() - 1))
        y = box.top() + 34
        while y < box.bottom() - 14:
            dot(p, QPointF(box.left() + 16, y - 8), 4.5, look.soft)
            y += 28
        note_words(p, k, Gauges.note_field(box, size), look.fg)


def empty_plans(k, p, box, size, look, ink=None, mute=None):
    text(p, QRectF(box.left() + PAD, box.top() + 18, box.width() - 40, 20), "HotKey", 13, ink or look.fg, 700, align=LEFT)
    text(p, QRectF(box.left() + PAD, box.top() + 42, box.width() - 40, 36), "Сценариев пока нет", 12.5, mute or look.mu, 600, align=WRAP)
    k.round(p, "open", QRectF(box.left() + 16, box.bottom() - 56, box.width() - 32, 40), look, "", True, "Собрать")


def empty_pcs(k, p, box, look, ink=None):
    for n, icon in enumerate(("pc", "laptop", "laptop")):
        art.sign(p, icon, QRectF(box.left() + PAD + n * 46, box.bottom() - 52, 32, 32), tint(ink or look.mu, .45), 1.6)
    text(p, QRectF(box.left() + PAD, box.top() + 42, min(300, box.width() - 40), 60), "Войди в LOVI ID, и здесь появятся твои компьютеры", 12.5, ink or look.mu, 600, align=WRAP)


# ============================================================ 2 · Предметы
class Things:
    """У каждого виджета свой стеклянный предмет и шар, как у значков в программе."""

    @staticmethod
    def note_field(box, size):
        return QRectF(box.left() + 36, box.top() + 36, box.width() - 72, box.height() - 44)

    # --- из чего собраны предметы ---
    @staticmethod
    def paint_set(look):
        if look.accent == WHITE:                     # главный виджет цветной карточкой
            return tint(WHITE, .24), tint(WHITE, .34), tint(WHITE, .5)
        if look.name == "glass":
            return (tint(WHITE, .17), tint(WHITE, .22), tint(WHITE, .3)) if look.dark else (tint(WHITE, .55), tint("#8E8375", .5), tint(WHITE, .95))
        return (tint("#5A524A", .72), QColor("#6B6259"), tint(WHITE, .2)) if look.dark else (tint("#DDD5C9", .72), QColor("#B9AE9F"), tint(WHITE, .95))

    @staticmethod
    def paper(look):
        """Лист: на светлой карточке чуть теплее её, иначе сольётся."""
        return QColor("#FFFDF9" if look.dark or look.name == "glass" or look.accent == WHITE else "#FBEBD3")

    @staticmethod
    def ball(p, c, r, look):
        shade = QRadialGradient(QPointF(c.x() - r * .3, c.y() - r * .4), r * 1.5)
        shade.setColorAt(0, mix(look.accent, "#FFFFFF", .28))
        shade.setColorAt(.6, look.accent)
        shade.setColorAt(1, mix(look.accent, "#000000", .12))
        dot(p, c, r, shade)

    @staticmethod
    def pane(p, path, look, ball=None):
        """Матовое стекло: шар за ним виден мягким пятном."""
        glass, _, rim = Things.paint_set(look)
        base = QColor(look.fill) if look.name != "glass" else QColor(58, 52, 50) if look.dark else QColor(238, 233, 226)
        base.setAlphaF(1.0 if look.name != "glass" else .82)
        p.save()
        p.setClipPath(path, Qt.IntersectClip)
        p.fillPath(path, base)
        p.fillPath(path, glass)
        if ball:
            c, r = ball
            glow = QRadialGradient(c, r * 1.45)
            for at, a in ((0, .95), (.45, .78), (.75, .3), (1, 0)):
                glow.setColorAt(at, tint(look.accent, a))
            dot(p, c, r * 1.45, glow)
        stroke(p, rim, 2.4)
        p.drawPath(path)
        p.restore()

    @staticmethod
    def plate(p, box, radius, look, ball=None, turn=0):
        """Стеклянная пластина; turn — наклон в градусах."""
        path = rounded(box, radius)
        if turn:
            from PySide6.QtGui import QTransform
            c = box.center()
            path = QTransform().translate(c.x(), c.y()).rotate(turn).translate(-c.x(), -c.y()).map(path)
        Things.pane(p, path, look, ball)

    @staticmethod
    def bob(k, n=0):
        """Лёгкое покачивание, пока на виджет смотрят."""
        return 4 * math.sin(k.phase * 1.8 + n) if k.phase else 0.0

    @staticmethod
    def clock(k, p, box, size, look):
        now = time.localtime()
        if size == "S":
            c, r = QPointF(box.right() - 48, box.top() + 50), 32
            b = QPointF(c.x() + 18, c.y() - 20 + Things.bob(k)), 18
        else:
            c, r = QPointF(box.right() - 78, box.top() + 80), 62
            b = QPointF(c.x() + 34, c.y() - 44 + Things.bob(k)), 25
        Things.ball(p, *b, look)
        face = QPainterPath()
        face.addEllipse(c, r, r)
        Things.pane(p, face, look, b)
        hands(p, c, now, r * .44, r * .66, look.fg, 5 if size == "M" else 3.6)
        x = box.left() + PAD
        if size == "S":
            k.big(p, QRectF(x, box.bottom() - 72, 130, 38), clock_words(now), 34, look)
            return text(p, QRectF(x, box.bottom() - 34, 130, 17), date_words(now), 12, look.mu, 600, align=LEFT)
        text(p, QRectF(x, box.top() + 30, 150, 18), DAYS[now.tm_wday], 12.5, look.mu, 600, align=LEFT)
        k.big(p, QRectF(x, box.top() + 49, 165, 56), clock_words(now), 52, look)
        text(p, QRectF(x, box.top() + 108, 150, 18), date_words(now), 12.5, look.mu, 600, align=LEFT)

    @staticmethod
    def month(k, p, box, size, look):
        now = time.localtime()
        c = QPointF(box.right() - 60, box.top() + 50)
        b = QPointF(c.x() + 24, c.y() - 16 + Things.bob(k)), 21
        Things.ball(p, *b, look)
        Things.plate(p, QRectF(c.x() - 32, c.y() - 28, 64, 58), 16, look, b, 5)
        stroke(p, Things.paint_set(look)[1], 5)
        for x in (-14, 16):
            p.drawLine(QPointF(c.x() + x + 2, c.y() - 33 + x * .08), QPointF(c.x() + x + 1, c.y() - 24 + x * .08))
        k.big(p, QRectF(c.x() - 30, c.y() - 19, 60, 40), str(now.tm_mday), 27, look, MID)
        k.big(p, QRectF(box.left() + PAD, box.top() + 18, 190, 34), MONTH[now.tm_mon - 1], 26, look)
        text(p, QRectF(box.left() + PAD, box.top() + 53, 190, 18), f"{DAYS[now.tm_wday]}, {now.tm_year}", 12.5, look.mu, 600, align=LEFT)
        month_grid(p, k, box, box.top() + 92, box.bottom() - 14, look)

    @staticmethod
    def moon(k, p, c, r, look):
        b = QPointF(c.x() + r * .35, c.y() + Things.bob(k)), r
        Things.ball(p, *b, look)
        side = QPainterPath()
        side.addEllipse(QPointF(c.x() - r * .55, c.y() + r * .3), r * .92, r * .92)
        Things.pane(p, side, look, b)

    @staticmethod
    def timer(k, p, box, size, look):
        make = lambda key, place, words: k.round(p, key, place, look, "" if words else "short" if key == "open" else "x", key == "stop" and size == "M", words)
        x = box.left() + PAD
        if not k.going:
            Things.moon(k, p, QPointF(box.right() - 40, box.top() + 36), 17 if size == "S" else 24, look)
            text(p, QRectF(x, box.top() + 18, 100, 20), "Выключить", 13, look.fg, 700, align=LEFT)
            text(p, QRectF(x, box.top() + 38, 150, 18), "через" if size == "S" else "через сколько", 12.5, look.mu, 600, align=LEFT)
            return idle_timer(p, k, box, size, look, make)
        if size == "S":
            Things.moon(k, p, QPointF(box.right() - 56, box.top() + 50), 30, look)
            k.big(p, QRectF(x - 2, box.bottom() - 66, 104, 34), k.words, 30, look)
            text(p, QRectF(x - 2, box.bottom() - 33, 108, 17), k.goal, 11.5, look.mu, 600, align=LEFT)
            return make("stop", QRectF(box.right() - 42, box.bottom() - 42, 28, 28), "")
        Things.moon(k, p, QPointF(box.right() - 74, box.top() + 48), 28, look)
        text(p, QRectF(x, box.top() + 24, 160, 18), f"Выключится в {k.until}" if k.until else k.goal, 12.5, look.mu, 600, align=LEFT)
        k.big(p, QRectF(x, box.top() + 60, 150, 56), k.words, 50, look)
        timer_buttons(p, k, box, look, make)

    @staticmethod
    def disk(k, p, box, size, look):
        s, wide = (1.0, 78) if size == "S" else (1.35, 106)
        x, y = box.right() - 16 - wide, box.top() + (38 if size == "S" else 46)
        b = QPointF(x + wide * .68, y - 2 + Things.bob(k)), 20 * s
        Things.ball(p, *b, look)
        back = Things.paint_set(look)[1]
        Things.plate(p, QRectF(x, y, wide, 21 * s), 10 * s, look, b)
        slab(p, QRectF(x + 8 * s, y + 24 * s, wide - 6 * s, 8 * s), 4 * s, back)
        low = QRectF(x, y + 35 * s, wide, 21 * s)
        Things.plate(p, low, 10 * s, look)
        p.save()
        p.setClipPath(rounded(low, 10 * s), Qt.IntersectClip)
        slab(p, QRectF(low.left(), low.top(), max(14, low.width() * k.share), low.height()), 10 * s, tint(look.accent, .85))
        p.restore()
        words = " ".join(k.amount(k.free))
        if size == "S":
            k.big(p, QRectF(box.left() + 18, box.bottom() - 62, 124, 32), words, 27, look)
            text(p, QRectF(box.left() + 18, box.bottom() - 32, 124, 17), "свободно", 11.5, look.mu, 600, align=LEFT)
        else:
            text(p, QRectF(box.left() + PAD, box.top() + 32, 160, 18), "Свободно", 12.5, look.mu, 600, align=LEFT)
            k.big(p, QRectF(box.left() + PAD, box.top() + 52, 168, 46), words, 38, look)
            text(p, QRectF(box.left() + PAD, box.top() + 102, 170, 18), f"занято {round(k.share * 100)}% из " + " ".join(k.amount(k.total)), 12.5, look.mu, 600, align=LEFT)
        k.whole("open", box)

    @staticmethod
    def mic(k, p, box, size, look):
        c, live = QPointF(box.center().x(), box.top() + 57), k.off is False
        b = QPointF(c.x() + 30, c.y() - 10 + Things.bob(k)), 27
        if live:
            Things.ball(p, *b, look)
        else:
            dot(p, b[0], b[1], look.soft)
        back = Things.paint_set(look)[1]
        slab(p, QRectF(c.x() - 3.5, c.y() + 32, 7, 18), 3, back)
        slab(p, QRectF(c.x() - 20, c.y() + 46, 40, 7), 3.5, back)
        Things.plate(p, QRectF(c.x() - 23, c.y() - 36, 46, 70), 23, look, b if live else None)
        for n in range(3):
            stroke(p, tint(look.fg, .85), 3)
            wide = 9 if not live or not k.phase else 4 + 7 * wave_height(n * 3, k.phase * 2)
            p.drawLine(QPointF(c.x() - wide, c.y() - 15 + n * 10), QPointF(c.x() + wide, c.y() - 15 + n * 10))
        if k.off:
            stroke(p, look.fg, 3)
            p.drawLine(c + QPointF(-32, -26), c + QPointF(32, 26))
        text(p, QRectF(box.left() + 8, box.bottom() - 41, box.width() - 16, 18), k.state(), 13, look.fg, 700)
        text(p, QRectF(box.left() + 8, box.bottom() - 24, box.width() - 16, 16), "" if k.off is None else "нажми, и включу" if k.off else "нажми, и выключу", 11, look.mu, 600)
        k.whole("flip", box)

    @staticmethod
    def hot(k, p, box, size, look):
        if not k.plans_:
            return empty_plans(k, p, box, size, look)
        if size == "S":
            one, busy = k.now()
            c = QPointF(box.center().x(), box.top() + 64)
            b = QPointF(c.x() + 30, c.y() - 22 + Things.bob(k)), 25
            Things.ball(p, *b, look)
            p.save()
            p.translate(c.x() - 24, c.y() + 3)
            p.rotate(-12)
            slab(p, QRectF(-22, -22, 44, 44), 14, Things.paint_set(look)[1])
            p.restore()
            Things.plate(p, QRectF(c.x() - 29, c.y() - 29, 58, 58), 18, look, b, 6)
            art.sign(p, "stop" if busy else "bolt", QRectF(c.x() - 14, c.y() - 14, 28, 28), look.fg, 2.2)
            text(p, QRectF(box.left() + 10, box.bottom() - 46, box.width() - 20, 18), one["name"], 13, look.fg, 700, elide=True)
            text(p, QRectF(box.left() + 10, box.bottom() - 28, box.width() - 20, 17), "остановить" if busy else "запустить", 11.5, look.mu, 600)
            k.whole("go:" + one["id"], box)
            if len(k.plans_) > 1:
                k.round(p, "next", QRectF(box.left() + 14, box.top() + 14, 28, 28), look, "again")
            return
        b = QPointF(box.right() - 34, box.top() + 26 + Things.bob(k)), 20
        Things.ball(p, *b, look)
        Things.plate(p, QRectF(box.right() - 70, box.top() + 14, 36, 32), 11, look, b)
        art.sign(p, "bolt", QRectF(box.right() - 61, box.top() + 21, 18, 18), look.fg)
        k.big(p, QRectF(box.left() + PAD, box.top() + 13, 180, 30), "HotKey", 21, look)
        for one, place, busy in k.spread(box, 54, 42):
            Things.plate(p, place, 15, look)
            if busy:
                slab(p, place, 15, look.accent)
            ink = look.on_accent if busy else look.fg
            art.sign(p, "stop" if busy else "play", QRectF(place.left() + 13, place.center().y() - 7, 14, 14), ink)
            text(p, place.adjusted(34, 0, -10, 0), one["name"], 12.5, ink, 700, align=LEFT, elide=True)
            k.mark("go:" + one["id"], place, p, look, 15)

    @staticmethod
    def badge(k, p, box, look, icon, circle=False):
        """Предмет в правом верхнем углу у широких виджетов с полем."""
        c = QPointF(box.right() - 58, box.top() + 46)
        b = QPointF(c.x() + 24, c.y() - 11 + Things.bob(k)), 22
        Things.ball(p, *b, look)
        r = 25 if circle else 15
        Things.plate(p, QRectF(c.x() - 29, c.y() - (25 if circle else 22), 50 if circle else 58, 50 if circle else 44), r, look, b)
        art.sign(p, icon, QRectF(c.x() - 15 + (0 if circle else 4), c.y() - 11, 22, 22), look.fg, 2.2)

    @staticmethod
    def link(k, p, box, size, look):
        Things.badge(k, p, box, look, "down")
        k.big(p, QRectF(box.left() + PAD, box.top() + 17, box.width() - 130, 32), k.line("Скачать"), 24, look)
        text(p, QRectF(box.left() + PAD, box.top() + 51, box.width() - 120, 18), "YouTube, Instagram, TikTok", 12.5, look.mu, 600, align=LEFT, elide=True)
        field(p, k, box, look, "down")

    @staticmethod
    def ai(k, p, box, size, look):
        Things.badge(k, p, box, look, "ai", True)
        k.big(p, QRectF(box.left() + PAD, box.top() + 17, box.width() - 130, 32), "LOVI AI", 24, look)
        text(p, QRectF(box.left() + PAD, box.top() + 51, box.width() - 120, 18), "Скажи, что нужно сделать", 12.5, look.mu, 600, align=LEFT, elide=True)
        field(p, k, box, look, "up")

    @staticmethod
    def jobs(k, p, box, size, look):
        most = 3 if size == "M" else 6
        rows = k.rows_[:most]
        if not rows:
            c = QPointF(box.center().x(), box.center().y() - (24 if size == "M" else 30))
            b = QPointF(c.x() + 22, c.y() - 14 + Things.bob(k)), 23
            Things.ball(p, *b, look)
            Things.plate(p, QRectF(c.x() - 28, c.y() - 26, 56, 54), 18, look, b)
            art.sign(p, "ok", QRectF(c.x() - 13, c.y() - 12, 26, 26), look.fg, 2.4)
            text(p, QRectF(box.left(), c.y() + 38, box.width(), 20), "Всё сделано", 14, look.fg, 700)
            return text(p, QRectF(box.left(), c.y() + 58, box.width(), 18), "новые дела появятся здесь", 12, look.mu, 600)
        b = QPointF(box.right() - 34, box.top() + 27), 20
        Things.ball(p, *b, look)
        top = 16
        if size == "L":
            k.big(p, QRectF(box.left() + PAD, box.top() + 14, 200, 30), "В работе", 21, look)
            top = 54
        step = 44 if size == "M" else min(66, 262 / len(rows))
        for n, (name, share) in enumerate(rows):
            place = QRectF(box.left() + 16, box.top() + top + n * step, box.width() - 32, step - 6)
            Things.plate(p, place, 13, look, b if n == 0 and size == "M" else None)
            p.save()
            p.setClipPath(rounded(place, 13), Qt.IntersectClip)
            if share is None:
                at = place.left() + (k.beat * .12 % 1.3 - .3) * place.width()
                run = QRectF(at, place.top(), place.width() * .3, place.height())
            else:
                run = QRectF(place.left(), place.top(), max(12, place.width() * share), place.height())
            slab(p, run, 13, fade(run, tint(look.accent, .12), tint(look.accent, .85), across=True))
            p.restore()
            text(p, place.adjusted(14, 0, -60, 0), name, 13, look.fg, 700, align=LEFT, elide=True)
            text(p, place.adjusted(0, 0, -14, 0), k.percent(share), 12.5, look.fg, 600, align=RIGHT)

    @staticmethod
    def pcs(k, p, box, size, look):
        if not k.rows_:
            Things.badge(k, p, box, look, "pc")
            k.big(p, QRectF(box.left() + PAD, box.top() + 17, 200, 28), "Мои компьютеры", 19, look)
            return text(p, QRectF(box.left() + PAD, box.top() + 82, box.width() - 40, 50), "Войди в LOVI ID, и здесь появятся твои компьютеры", 12.5, look.mu, 600, align=WRAP)
        w = (box.width() - 36 + 12) / 3
        for n, (name, words, on, lap, share) in enumerate(k.rows_[:3]):
            x = box.left() + 18 + n * w
            p.setOpacity(1 if on else .45)
            b = (QPointF(x + 66, box.top() + 31 + Things.bob(k, n)), 15) if on else None
            if b:
                Things.ball(p, *b, look)
            Things.plate(p, QRectF(x + 4, box.top() + 27, 74, 49), 11, look, b)
            art.sign(p, "laptop" if lap else "pc", QRectF(x + 29, box.top() + 39, 24, 24), look.fg)
            slab(p, QRectF(x, box.top() + 81, 82, 7), 3.5, Things.paint_set(look)[1])
            if share is not None:
                slab(p, QRectF(x, box.top() + 81, max(8, 82 * share), 7), 3.5, look.accent)
            p.setOpacity(1)
            text(p, QRectF(x, box.top() + 101, w - 8, 18), name, 12.5, look.fg, 700, align=LEFT, elide=True)
            text(p, QRectF(x, box.top() + 119, w - 8, 17), words, 11.5, look.mu, 600, align=LEFT, elide=True)

    @staticmethod
    def drop(k, p, box, size, look):
        c, over = QPointF(box.center().x(), box.top() + 128), k.over
        back = Things.paint_set(look)[1]
        slab(p, QRectF(c.x() - 75, c.y() - 56, 66, 30), 13, back)
        slab(p, QRectF(c.x() - 75, c.y() - 42, 150, 108), 18, back)
        b = QPointF(c.x() + 49, c.y() + 12), 22
        Things.ball(p, *b, look)
        p.save()
        p.translate(c.x(), c.y() - 36 + (14 if over else 0) + Things.bob(k))
        p.rotate(-6 if not over else 0)
        slab(p, QRectF(-31, -42, 62, 84), 10, Things.paper(look))
        art.sign(p, "down", QRectF(-13, -20, 26, 26), look.accent if look.accent != WHITE else QColor("#26211C"), 2.4)
        p.restore()
        Things.plate(p, QRectF(c.x() - 81, c.y() + 4, 162, 68), 18, look, b)
        text(p, QRectF(box.left() + 16, box.top() + 214, box.width() - 32, 22), k.line("Отпускай" if over else "Брось сюда файл"), 15, look.fg, 700, elide=True)
        text(p, QRectF(box.left(), box.top() + 237, box.width(), 18), "готовый ляжет рядом", 12.5, look.mu, 600)
        ways(p, k, box, look)

    @staticmethod
    def note(k, p, box, size, look):
        p.save()
        p.setClipPath(rounded(box, ROUND), Qt.IntersectClip)
        p.save()
        p.translate(box.center().x(), box.bottom())
        p.rotate(-3)
        slab(p, QRectF(-box.width() / 2 + 26, -box.height() + 18, box.width() - 52, box.height() + 20), 14, Things.paint_set(look)[1])
        p.restore()
        Things.ball(p, QPointF(box.right() - 32, box.top() + 27 + Things.bob(k)), 17, look)
        slab(p, QRectF(box.left() + 22, box.top() + 26, box.width() - 44, box.height()), 14, Things.paper(look))
        p.restore()
        note_words(p, k, Things.note_field(box, size).adjusted(4, 4, 0, 0), QColor("#26211C"))


# ============================================================ 3 · Картины
class Scenes:
    """Весь виджет становится сценой, данные живут внутри неё."""

    @staticmethod
    def note_field(box, size):
        return QRectF(box.left() + 16, box.top() + 18, box.width() - 32, box.height() - 34)

    @staticmethod
    def canvas(p, box, *colours):
        p.setClipPath(rounded(box, ROUND), Qt.IntersectClip)
        p.fillRect(box, fade(box, *colours))

    @staticmethod
    def stars(p, k, box, n):
        for i in range(n):
            blink = .5 + .35 * math.sin(k.phase * (1 + i % 4 * .4) + i) if k.phase else .7
            dot(p, QPointF(box.left() + i * 97.3 % box.width(), box.top() + i * 53.7 % box.height()), .7 + i % 3 * .4, tint(WHITE, blink))

    @staticmethod
    def hills(p, box, y, swing, colour, shift=0.0):
        path = QPainterPath(QPointF(box.left(), box.bottom()))
        for n in range(0, 25):
            x = n / 24
            path.lineTo(box.left() + x * box.width(), box.top() + y + swing * math.sin(x * 7 + shift))
        path.lineTo(box.right(), box.bottom())
        path.closeSubpath()
        p.fillPath(path, QColor(colour))

    @staticmethod
    def glow(p, c, r, colour, a):
        shade = QRadialGradient(c, r)
        shade.setColorAt(0, tint(colour, a))
        shade.setColorAt(1, tint(colour, 0))
        dot(p, c, r, shade)

    @staticmethod
    def sky(hour):
        """Краски неба по часу дня."""
        if hour < 5.5 or hour >= 21:
            return ("#1F1A33", "#4B2B45", "#8A4038"), True
        if hour < 9:
            return ("#6E86B0", "#E9A48C", "#FFD8B0"), False
        if hour < 17:
            return ("#5E9CC0", "#93C1CF", "#E4D9C0"), False
        if hour < 19:
            return ("#D77A5B", "#EFA27F", "#FFD0A0"), False
        return ("#35295A", "#8A4560", "#E08A62"), True

    @staticmethod
    def clock(k, p, box, size, look):
        now = time.localtime()
        hour = now.tm_hour + now.tm_min / 60
        colours, night = Scenes.sky(hour)
        Scenes.canvas(p, box, *colours)
        if night:
            Scenes.stars(p, k, box.adjusted(160 if size == "M" else 0, 0, 0, -70), 18 if size == "M" else 14)
        rise, down = (19, 31) if night else (5.5, 19)
        q = max(0.0, min(1.0, ((hour + 24 if hour < 12 and night else hour) - rise) / (down - rise)))
        a, b, high, foot = (166, 308, 76, 104) if size == "M" else (24, 136, 52, 74)
        at = lambda s: QPointF(box.left() + a + (b - a) * s, box.top() + foot - high * math.sin(math.pi * s))
        way = QPainterPath(at(0))
        for n in range(1, 31):
            way.lineTo(at(n / 30))
        pen = QPen(tint(WHITE, .34), 1.6, Qt.CustomDashLine, Qt.RoundCap)
        pen.setDashPattern([.1, 4])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(way)
        c, r = at(q), 14 if size == "M" else 12
        if night:
            full, bite = QPainterPath(), QPainterPath()
            full.addEllipse(c, r, r)
            bite.addEllipse(c + QPointF(r * .5, -r * .34), r * .86, r * .86)
            Scenes.glow(p, c, r * 2.6, "#FFE9D2", .3)
            p.fillPath(full.subtracted(bite), QColor("#FFF3E2"))
        else:
            Scenes.glow(p, c, r * 3, "#FFFFFF", .5)
            dot(p, c, r, QColor("#FFF6E6"))
        Scenes.hills(p, box, 122 if size == "M" else 92, 8, QColor(0, 0, 0, 56), .6)
        Scenes.hills(p, box, 139 if size == "M" else 112, 6, QColor(0, 0, 0, 76), 3)
        if size == "M":
            k.big(p, QRectF(box.left() + PAD, box.top() + 13, 146, 50), clock_words(now), 44, look, ink=WHITE)
            return text(p, QRectF(box.left() + PAD + 1, box.top() + 63, 150, 18), f"{DAYS[now.tm_wday]}, {now.tm_mday}", 12.5, PALE, 600, align=LEFT)
        k.big(p, QRectF(box.left() + 18, box.bottom() - 66, 124, 36), clock_words(now), 32, look, ink=WHITE)
        text(p, QRectF(box.left() + 18, box.bottom() - 31, 124, 17), date_words(now), 11.5, PALE, 600, align=LEFT)

    SEASONS = {"winter": ("#3B3558", "#8A5A68", "#E2977C"), "spring": ("#6F9DB5", "#B9CDB8", "#F6DDB8"),
               "summer": ("#4E93B8", "#9CCBCB", "#FFE2A8"), "autumn": ("#5B3A4C", "#B4603F", "#F0A862")}

    @staticmethod
    def month(k, p, box, size, look):
        now = time.localtime()
        season = ("winter", "spring", "summer", "autumn")[now.tm_mon % 12 // 3]
        top = QRectF(box.left(), box.top(), box.width(), 108)
        p.save()
        p.setClipPath(rounded(box, ROUND), Qt.IntersectClip)
        p.setClipRect(top, Qt.IntersectClip)
        p.fillRect(top, fade(top, *Scenes.SEASONS[season]))
        peaks = QPainterPath(QPointF(top.left(), top.bottom()))
        for x, y in ((0, 92), (60, 48), (104, 82), (160, 34), (226, 84), (276, 54), (330, 88)):
            peaks.lineTo(top.left() + x, top.top() + y)
        peaks.lineTo(top.right(), top.bottom())
        p.fillPath(peaks, tint(WHITE, .22))
        ground = {"winter": "#F6F1F2", "spring": "#8FB08A", "summer": "#6FA27C", "autumn": "#8A4A34"}[season]
        Scenes.hills(p, top, 98, 6, tint(ground, .95), 1)
        inks = {"winter": ("#FFFFFF",), "spring": ("#FFD9E0", "#FFFFFF"), "autumn": ("#FFC27A", "#E8743F"), "summer": ()}[season]
        for i in range(26 if inks else 0):               # снег, лепестки, листья: под мышью падают
            y = (i * 37 % 104 + k.phase * (14 + i % 5 * 4)) % 104
            x = (i * 61 + math.sin(k.phase + i) * 5) % 330
            dot(p, QPointF(top.left() + x, top.top() + y), 1 + i % 3 * (.7 if season == "winter" else 1.0), tint(inks[i % len(inks)], .85))
        if season == "summer":
            Scenes.glow(p, QPointF(top.right() - 60, top.top() + 38), 52, "#FFF6D6", .8)
            dot(p, QPointF(top.right() - 60, top.top() + 38), 17, QColor("#FFF6E0"))
        p.restore()
        k.big(p, QRectF(box.left() + PAD, box.top() + 14, 220, 36), MONTH[now.tm_mon - 1], 28, look, ink=WHITE)
        text(p, QRectF(box.left() + PAD + 1, box.top() + 50, 200, 18), f"{DAYS[now.tm_wday]}, {now.tm_mday}", 12.5, QColor(255, 255, 255, 230), 600, align=LEFT)
        month_grid(p, k, box, box.top() + 120, box.bottom() - 12, look, 13)

    @staticmethod
    def timer(k, p, box, size, look):
        Scenes.canvas(p, box, "#15132A", "#3C2442", "#7C3B3C")
        Scenes.stars(p, k, QRectF(box.center().x(), box.top(), box.width() / 2, 90), 9 if size == "S" else 18)
        small = not k.going
        c, r = QPointF(box.right() - (30 if small and size == "S" else 48), box.top() + (32 if small else 46)), 12 if small and size == "S" else 19
        Scenes.glow(p, c, r * 2, "#FFE9D2", .35)
        dot(p, c, r, QColor("#FFF0DE"))
        for x, y, s in ((-.3, -.3, .2), (.25, .3, .15), (.35, -.2, .1)):
            dot(p, c + QPointF(x * r, y * r), s * r, QColor("#ECD3B8"))
        Scenes.hills(p, box, 118, 6, QColor(0, 0, 0, 76), 1)

        def make(key, place, words):
            k.pill(p, key, place, WHITE if key == "stop" and size == "M" else QColor(255, 255, 255, 42), QColor("#7C3B3C") if key == "stop" and size == "M" else WHITE, "" if words else "short" if key == "open" else "x", words)
        x = box.left() + 18
        if small:
            text(p, QRectF(x, box.top() + 18, 120, 20), "Выключить", 13, WHITE, 700, align=LEFT)
            text(p, QRectF(x, box.top() + 38, 150, 18), "через" if size == "S" else "через сколько", 12.5, PALE, 600, align=LEFT)
            return idle_timer(p, k, box, size, look, make)
        if size == "S":
            k.big(p, QRectF(x, box.bottom() - 74, 124, 38), k.words, 34, look, ink=WHITE)
            text(p, QRectF(x, box.bottom() - 35, 108, 17), k.goal, 11.5, PALE, 600, align=LEFT)
            return make("stop", QRectF(box.right() - 40, box.bottom() - 40, 28, 28), "")
        text(p, QRectF(x, box.top() + 24, 180, 18), f"Выключится в {k.until}" if k.until else k.goal, 12.5, PALE, 600, align=LEFT)
        k.big(p, QRectF(x, box.top() + 60, 150, 56), k.words, 50, look, ink=WHITE)
        timer_buttons(p, k, box, look, make)

    @staticmethod
    def disk(k, p, box, size, look):
        accent = look.accent
        p.save()
        p.setClipPath(rounded(box, ROUND), Qt.IntersectClip)
        level = box.height() * (.9 - .6 * k.share)      # до подписи сверху вода не доходит
        for lift, swing, colour, pace in ((-8, 6, tint(accent, .45), 1.1), (0, 5, accent, 1.7)):
            path = QPainterPath(QPointF(box.left(), box.bottom()))
            steps = 40
            for n in range(steps + 1):
                x = box.width() * n / steps
                path.lineTo(box.left() + x, box.top() + level + lift + swing * math.sin(x / 26 + k.phase * pace + (2 if lift else 0)))
            path.lineTo(box.right(), box.bottom())
            path.closeSubpath()
            p.fillPath(path, colour)
        p.restore()
        wet = lambda y, usual: look.on_accent if y > level + 6 else usual      # что под водой, пишем белым
        words = " ".join(k.amount(k.free))
        text(p, QRectF(box.left() + 18, box.top() + 13, 130, 18), "Свободно", 12.5, wet(13, look.mu), 600, align=LEFT)
        big, y = (31, 92) if size == "S" else (42, 82)
        k.big(p, QRectF(box.left() + 18, box.top() + y, box.width() - 36, 44), words, big, look, ink=wet(y, look.fg))
        note = f"занято {round(k.share * 100)}%" + ("" if size == "S" else " из " + " ".join(k.amount(k.total)))
        text(p, QRectF(box.left() + 18, box.bottom() - 30, box.width() - 36, 17), note, 11.5, tint(wet(130, look.fg), .85), 600, align=LEFT)
        k.whole("open", box)

    @staticmethod
    def mic(k, p, box, size, look):
        live = k.off is False
        Scenes.canvas(p, box, *(("#FF8A66", "#E9583A") if live else ("#3A3440", "#241F29")))
        for i in range(17):
            h = 14 + 70 * wave_height(i, k.phase) if live else 5
            slab(p, QRectF(box.left() + 13 + i * 8.1, box.top() + 68 - h / 2, 4.6, h), 2.3, tint(WHITE, .92 if live else .35))
        text(p, QRectF(box.left() + 18, box.bottom() - 48, 124, 18), "Микрофон", 13, WHITE, 700, align=LEFT)
        text(p, QRectF(box.left() + 18, box.bottom() - 31, 124, 17), k.state(), 11.5, PALE, 600, align=LEFT, elide=True)
        k.whole("flip", box)

    TONES = (("#5A2A4A", "#C4483A"), ("#26304F", "#7A4A78"), ("#7A3A2C", "#E08A4E"), ("#2C3F3C", "#6E8A62"))

    @staticmethod
    def rays(p, k, box):
        for i in range(9):
            stroke(p, tint(WHITE, .05 + i % 3 * .06), 3 + i % 4 * 3)
            d = 6 * math.sin(k.phase * 1.4 + i) if k.phase else 0
            p.drawLine(QPointF(box.right() - 10 + i * 13 + d - 40, box.top() - 10), QPointF(box.right() - 140 + i * 13 + d - 40 + 40, box.bottom() + 10))

    @staticmethod
    def hot(k, p, box, size, look):
        if size == "S" or not k.plans_:
            n = k.data.get("n", 0) if k.plans_ else 0
            a, b = Scenes.TONES[n % 4]
            Scenes.canvas(p, box, a, b)
            Scenes.rays(p, k, box)
            if not k.plans_:
                return empty_plans(k, p, box, size, look, WHITE, PALE)
            one, busy = k.now()
            art.sign(p, "bolt", QRectF(box.left() + 15, box.top() + 17, 26, 26), WHITE, 2.2)
            k.pill(p, "go:" + one["id"], QRectF(box.right() - 54, box.top() + 14, 40, 40), QColor(255, 255, 255, 50), WHITE, "stop" if busy else "play")
            many = len(k.plans_) > 1
            place = QRectF(box.left() + 17, box.bottom() - 64, box.width() - (62 if many else 34), 50)
            text(p, place, one["name"], 17, WHITE, 800, True, Qt.AlignLeft | Qt.AlignBottom | Qt.TextWordWrap)
            if many:
                k.pill(p, "next", QRectF(box.right() - 42, box.bottom() - 42, 28, 28), QColor(255, 255, 255, 38), WHITE, "again")
            return
        # «Свет»: сценарии строками, у каждого свой цветной значок и мягкое свечение (30 дек 2026)
        Scenes.canvas(p, box, "#2A2433", "#1C1822", "#141217")
        Scenes.glow(p, QPointF(box.right() - 10, box.top()), 170, "#FF6A4D", .18)
        high = (box.height() - 24 - 3 * 7) / 4
        top = box.top() + 12 + (4 - len(k.plans_[:4])) * (high + 7) / 2
        for i, one in enumerate(k.plans_[:4]):
            row = QRectF(box.left() + 12, top + i * (high + 7), box.width() - 24, high)
            ink, busy = QColor(("#FF6A75", "#A58CFF", "#FF9A5C", "#6FD3A0")[i]), one["id"] in k.running
            round_ = min(17.0, high / 2)
            p.save()
            p.setClipPath(rounded(row, round_), Qt.IntersectClip)
            slab(p, row, round_, QColor(255, 255, 255, 18))
            Scenes.glow(p, QPointF(row.left() + 14, row.center().y()), 48, ink.name(), .36)
            if busy:                             # идёт: по строке бежит цветной свет
                at = row.left() + (k.beat * .12 % 1.4 - .4) * row.width()
                run = QRectF(at, row.top(), row.width() * .4, row.height())
                p.fillRect(run, fade(run, tint(ink, 0), tint(ink, .55), tint(ink, 0), across=True))
            p.restore()
            side = min(34.0, high - 12)
            chip = QRectF(row.left() + 8, row.center().y() - side / 2, side, side)
            slab(p, chip, side * .36, ink)
            art.sign(p, k.icons(one)[0], chip.adjusted(side * .23, side * .23, -side * .23, -side * .23), QColor("#17121A"), 2.0)
            text(p, row.adjusted(side + 20, 0, -side - 16, 0), one["name"], 13.5, WHITE, 700, align=LEFT, elide=True)
            c = QPointF(row.right() - 8 - side / 2, row.center().y())
            dot(p, c, side / 2, ink if busy else QColor(255, 255, 255, 24))
            art.sign(p, "stop" if busy else "play", QRectF(c.x() - 7, c.y() - 7, 14, 14), QColor("#17121A") if busy else WHITE)
            k.mark("go:" + one["id"], row, p, look, round_)

    @staticmethod
    def link(k, p, box, size, look):
        Scenes.canvas(p, box, "#33203A", "#A63F3C")
        for i in range(22):
            long = 26 + i % 4 * 12
            y = (i * 47 % 170 + k.phase * (60 + i % 5 * 22)) % (box.height() + long) - long
            x = box.right() - 128 + i * 5.9
            shade = QLinearGradient(QPointF(x, y), QPointF(x, y + long))
            shade.setColorAt(0, tint("#FFB18F", 0))
            shade.setColorAt(1, tint("#FFFFFF" if i % 3 == 0 else "#FFB18F", .3 + i % 3 * .2))
            slab(p, QRectF(x, box.top() + y, 3, long), 1.5, shade)
        k.big(p, QRectF(box.left() + PAD, box.top() + 15, 180, 34), k.line("Скачать"), 25, look, ink=WHITE)
        text(p, QRectF(box.left() + PAD, box.top() + 49, 182, 18), "вставил ссылку, забрал", 12.5, PALE, 600, align=LEFT)
        field(p, k, box, look.vivid(), "down", QColor(26, 12, 20, 170))

    @staticmethod
    def ai(k, p, box, size, look):
        Scenes.canvas(p, box, "#1D1420", "#3A1D2A")
        c = QPointF(box.right() - 64, box.top() + 48)
        vivid = look.vivid()
        Scenes.glow(p, c, 110, vivid.accent, .42)
        orb(p, c, 42, vivid, 260, k.phase * .5)
        k.big(p, QRectF(box.left() + PAD, box.top() + 16, box.width() - 140, 34), "Что сделать?", 23, look, ink=WHITE)
        text(p, QRectF(box.left() + PAD, box.top() + 50, box.width() - 140, 18), "Скажи словами", 12.5, PALE, 600, align=LEFT)
        field(p, k, box, vivid, "up", QColor(74, 54, 66, 235))

    @staticmethod
    def jobs(k, p, box, size, look):
        rows = k.rows_[:3 if size == "M" else 6]
        if not rows:
            Scenes.canvas(p, box, "#2B3A4A", "#7F6A78", "#F0B48C")
            c = QPointF(box.center().x(), box.top() + box.height() * .42)
            Scenes.glow(p, c, 80, "#FFF1DC", .5)
            dot(p, c, 24, QColor("#FFF6E6"))
            art.sign(p, "ok", QRectF(c.x() - 12, c.y() - 12, 24, 24), QColor("#B4583C"), 2.6)
            Scenes.hills(p, box, box.height() * .7, 6, QColor(0, 0, 0, 64), 1)
            return text(p, QRectF(box.left(), box.bottom() - 40, box.width(), 20), "Всё сделано", 14, WHITE, 700)
        # «Кольца»: каждое дело — своя плашка с маленьким круговым индикатором (30 дек 2026)
        Scenes.canvas(p, box, "#2A2433", "#1C1822", "#141217")
        p.save()
        p.setClipPath(rounded(box, ROUND), Qt.IntersectClip)
        Scenes.glow(p, QPointF(box.right() - 30, box.top() + 10), 150, "#FF6A4D", .34)
        count = max(3, len(rows))
        step = (box.height() - 20) / count
        high = min(68.0, step - 8)
        top = box.top() + (box.height() - len(rows) * (high + 8) + 8) / 2
        for n, (name, share) in enumerate(rows):
            row = QRectF(box.left() + 14, top + n * (high + 8), box.width() - 28, high)
            slab(p, row, min(20.0, high / 2), QColor(255, 255, 255, 20))
            r = min(16.0, high / 2 - 8)
            c = QPointF(row.left() + 14 + r, row.center().y())
            ink = QColor(("#FF8A5C", "#FF6A75", "#D476B0")[n % 3])
            arc(p, c, r, 0, .9999, QColor(255, 255, 255, 34), 4)
            if share is None:                    # сколько осталось, неизвестно: кусочек ходит по кругу
                arc(p, c, r, (k.beat * .08) % 1, .22, ink, 4)
            else:
                arc(p, c, r, 0, share, ink, 4)
            text(p, row.adjusted(r * 2 + 28, 0, -66, 0), name, 13, WHITE, 700, align=LEFT, elide=True)
            text(p, row.adjusted(0, 0, -16, 0), k.percent(share), 16, WHITE, 700, align=RIGHT)
        p.restore()

    @staticmethod
    def pcs(k, p, box, size, look):
        Scenes.canvas(p, box, "#2B2036", "#5A3346", "#8B4A44")
        if not k.rows_:
            text(p, QRectF(box.left() + PAD, box.top() + 15, 220, 20), "Мои компьютеры", 13, WHITE, 700, align=LEFT)
            return empty_pcs(k, p, box, look, PALE)
        p.fillRect(QRectF(box.left(), box.top() + 98, box.width(), box.height()), QColor(0, 0, 0, 66))
        w = (box.width() - 44 + 14) / 3
        for n, (name, words, on, lap, share) in enumerate(k.rows_[:3]):
            x, busy = box.left() + 22 + n * w, share is not None
            place = QRectF(x, box.top() + (46 if lap else 34), 84, 46 if lap else 56)
            if on:
                Scenes.glow(p, QPointF(x + 42, box.top() + 66), 66, "#FF8A5F" if busy else "#FFD9B8", .34)
            screen_of(p, place, lap, QColor("#120D16"), QColor("#FF7A55") if busy else QColor("#FFD9B8") if on else QColor("#2C2233"), QColor("#120D16"))
            if busy:
                inner = place.adjusted(5, 5, -5, -5)
                p.save()
                p.setClipPath(rounded(inner, 4), Qt.IntersectClip)
                p.fillRect(QRectF(inner.left(), inner.bottom() - inner.height() * share, inner.width(), inner.height() * share), QColor("#FFC9A8"))
                p.restore()
            text(p, QRectF(x, box.top() + 109, w - 10, 18), name, 12.5, WHITE, 700, align=LEFT, elide=True)
            text(p, QRectF(x, box.top() + 126, w - 10, 17), words, 11.5, PALE, 600, align=LEFT, elide=True)

    @staticmethod
    def drop(k, p, box, size, look):
        Scenes.canvas(p, box, "#2A1A2C", "#6D2F38", "#EF6B48")
        c, over = QPointF(box.center().x(), box.top() + 132), k.over
        for n in range(4):
            s = (n / 4 + .12 + k.phase * .2) % 1
            stroke(p, tint("#FFD9C8", (1 - s) * (.95 if over else .7)), 2.5)
            p.drawEllipse(c, 26 + 80 * s, 26 + 80 * s)
        dot(p, c, 44 if over else 40, tint("#FFB18F", .4))
        dot(p, c, 31 if over else 27, QColor("#FFF4EA"))
        art.sign(p, "down", QRectF(c.x() - 12, c.y() - 12, 24, 24), QColor("#E9583A"), 2.6)
        text(p, QRectF(box.left() + 16, box.top() + 223, box.width() - 32, 24), k.line("Отпускай" if over else "Брось сюда файл"), 16, WHITE, 700, elide=True)
        text(p, QRectF(box.left(), box.top() + 247, box.width(), 18), "готовый ляжет рядом", 12.5, PALE, 600)
        ways(p, k, box, look, True)

    @staticmethod
    def note(k, p, box, size, look):
        p.save()
        p.setClipPath(rounded(box, ROUND), Qt.IntersectClip)
        paper = QLinearGradient(box.topLeft(), box.bottomRight())
        paper.setColorAt(0, QColor("#FFF3D9"))
        paper.setColorAt(1, QColor("#FFDCAE"))
        p.fillRect(box, paper)
        x, y = box.right(), box.bottom()
        under, fold = QPainterPath(QPointF(x, y - 42)), QPainterPath(QPointF(x, y - 42))
        for one in ((x, y), (x - 42, y)):
            under.lineTo(*one)
        under.closeSubpath()
        p.fillPath(under, QColor("#EDB777"))
        fold.lineTo(x - 30, y - 42)
        fold.quadTo(x - 42, y - 42, x - 42, y - 30)
        fold.lineTo(x - 42, y)
        fold.closeSubpath()
        p.fillPath(fold, QColor("#FFF1D6"))
        p.restore()
        note_words(p, k, Scenes.note_field(box, size).adjusted(4, 4, 0, 0), QColor("#5B3A1C"))


STYLES = {"gauge": Gauges, "thing": Things, "scene": Scenes}
OWN_GROUND = {"scene": {"note": ("#5B3A1C", "#B98A55"), "link": ("#FFFFFF", "#D9C4C6"), "ai": ("#FFFFFF", "#D3C6CC")},
              "thing": {"note": ("#26211C", "#A09486")}}


def inks(style, key):
    """Чем писать в поле, если стиль рисует под ним свой фон: (текст, подсказка) или None."""
    return OWN_GROUND.get(style, {}).get(key)
