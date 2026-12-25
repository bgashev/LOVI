"""Готовые виджеты: что показывают, как рисуются и что делают по нажатию."""
import calendar
import os
import re
import shutil
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPen

from ..hotkey import art
from ..hotkey.board import blend
from ..studio import face, text
from ..widgets import T

LEFT, RIGHT = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
DAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
MONTH = ("Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")
PAD = 18


def rgba(r, g, b, a):
    return QColor(r, g, b, round(a * 255))


class Look:
    """Краски одного вида: чем залито, чем писать."""

    def __init__(self, name, hero=False):
        dark = QColor(T["bg"]).lightness() < 128
        self.name, self.dark = name, dark
        self.edge, self.accent, self.on_accent = None, QColor(T["ac"]), QColor("#FFFFFF")
        if name == "glass":
            self.fill = rgba(38, 33, 32, .46) if dark else rgba(255, 252, 247, .62)
            self.edge = rgba(255, 255, 255, .17 if dark else .5)
            self.fg, self.mu, self.soft = (QColor("#FFFFFF"), rgba(255, 255, 255, .68), rgba(255, 255, 255, .15)) if dark else (QColor("#26211C"), rgba(38, 33, 28, .66), rgba(38, 33, 28, .09))
        elif name == "black":
            self.fill = QColor("#000000" if dark else "#FFFFFF")
            self.fg, self.mu, self.soft = (QColor("#FFFFFF"), QColor("#97918A"), QColor("#2D2C2B")) if dark else (QColor("#26211C"), QColor("#847A6E"), QColor("#ECE6DC"))
        else:
            self.fill, self.edge, self.fg, self.mu, self.soft = QColor(T["card"]), QColor(T["line"]), QColor(T["fg"]), QColor(T["mu"]), QColor(T["soft"])
            if hero:                 # главный виджет карточкой — цвета программы
                self.fill, self.edge, self.fg, self.mu, self.soft = QColor(T["ac"]), None, QColor("#FFFFFF"), rgba(255, 255, 255, .76), rgba(0, 0, 0, .15)
                self.accent, self.on_accent = QColor("#FFFFFF"), QColor(T["ac"])


class Kind:
    key = name = note = icon = ""
    sizes = ("S",)
    hero = False
    every = 1.0                      # с: как часто может поменяться

    def __init__(self, host, data, demo=False):
        self.host, self.data, self.demo = host, data, demo
        self.spots, self.hot, self.told = {}, "", None      # told: (строка, до какого времени) — ответ на нажатие

    # --- что меняется ---
    def look_up(self):
        """Обновить данные; возвращает то, по чему видно, что пора перерисовать."""
        return None

    def act(self, key):
        pass

    def fields(self, box, size):
        """[(имя, место, подсказка, много строк)]: поля, куда пишут."""
        return []

    def entered(self, name, value):
        pass

    def drop(self, paths):
        return False

    def say(self, line, seconds=3.0):
        self.told = line, time.monotonic() + seconds

    def line(self, usual):
        if self.told and time.monotonic() < self.told[1]:
            return self.told[0]
        self.told = None
        return usual

    # --- кисти ---
    def head(self, p, box, look, words, icon=True):
        x = box.left() + PAD
        if icon:
            art.sign(p, self.icon, QRectF(x, box.top() + PAD, 17, 17), look.fg)
            x += 25
        text(p, QRectF(x, box.top() + PAD - 2, box.right() - x - PAD, 20), words, 13, look.fg, 700, align=LEFT, elide=True)

    def round(self, p, key, box, look, icon, main=False, words=""):
        self.spots[key] = box
        p.setPen(Qt.NoPen)
        ground = QColor(look.accent if main else look.soft)
        if self.hot == key:
            ground = ground.lighter(112) if main else QColor(ground.red(), ground.green(), ground.blue(), min(255, ground.alpha() + 26)) if ground.alpha() < 255 else blend(ground, look.fg, .1)
        p.setBrush(ground)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink = look.on_accent if main else look.fg
        if icon:
            s = min(20, box.height() * .46)
            art.sign(p, icon, QRectF(box.center().x() - s / 2, box.center().y() - s / 2, s, s), ink)
        else:
            text(p, box.adjusted(8, 0, -8, 0), words, 12.5, ink, 700, elide=True)

    def big(self, p, box, words, size, look, align=LEFT):
        item = face(size, 800, True)
        while size > 14 and QFontMetricsF(item).horizontalAdvance(words) > box.width():
            size -= 1
            item = face(size, 800, True)
        p.setFont(item)
        p.setPen(look.fg)
        p.drawText(box, align, words)

    def input_box(self, p, box, look):
        p.setPen(Qt.NoPen)
        p.setBrush(look.soft)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)


class Clock(Kind):
    key, name, note, icon, sizes = "clock", "Часы", "время и дата", "clock", ("S", "M")

    def look_up(self):
        return time.strftime("%H:%M %d")

    def paint(self, p, box, size, look):
        now = time.localtime()
        self.head(p, box, look, DAYS[now.tm_wday].capitalize(), False)
        high = 42 if size == "S" else 66
        self.big(p, QRectF(box.left() + PAD, box.bottom() - PAD - 22 - high, box.width() - 2 * PAD, high), f"{now.tm_hour}:{now.tm_min:02d}", 38 if size == "S" else 60, look)
        text(p, QRectF(box.left() + PAD, box.bottom() - PAD - 18, box.width() - 2 * PAD, 18), f"{now.tm_mday} {MONTHS[now.tm_mon - 1]}", 12.5, look.mu, 600, align=LEFT)


class Month(Kind):
    key, name, note, icon, sizes = "month", "Календарь", "месяц целиком", "grid", ("L",)

    def look_up(self):
        return time.strftime("%Y %m %d")

    def paint(self, p, box, size, look):
        now = time.localtime()
        self.head(p, box, look, f"{MONTH[now.tm_mon - 1]} {now.tm_year}", False)
        w = (box.width() - 2 * PAD) / 7
        top = box.top() + PAD + 28
        for n, day in enumerate(("пн", "вт", "ср", "чт", "пт", "сб", "вс")):
            text(p, QRectF(box.left() + PAD + n * w, top, w, 20), day, 11, look.mu, 600)
        weeks = calendar.Calendar().monthdayscalendar(now.tm_year, now.tm_mon)
        h = (box.bottom() - PAD - top - 24) / 6
        for row, week in enumerate(weeks):
            for n, day in enumerate(week):
                cell = QRectF(box.left() + PAD + n * w, top + 24 + row * h, w, h)
                if day == now.tm_mday:
                    p.setPen(Qt.NoPen)
                    p.setBrush(look.accent)
                    p.drawEllipse(cell.center(), 16, 16)
                if day:
                    text(p, cell, str(day), 13, look.on_accent if day == now.tm_mday else look.mu if n > 4 else look.fg, 700)


class Off(Kind):
    key, name, note, icon, sizes = "timer", "Выключение", "через сколько уснёт компьютер", "moon", ("S", "M")

    def clock(self):
        from ..timer import engine
        return engine.shared(self.host)

    def look_up(self):
        if self.demo:
            return None
        from ..timer import engine
        clock = engine._shared
        self.going = clock is not None and clock.running and not clock.waiting
        self.left = clock.left() if self.going else 0
        return self.going, int(self.left) if self.left < 60 else int(self.left // 60)

    def paint(self, p, box, size, look):
        going, left = (True, 45 * 60) if self.demo else (getattr(self, "going", False), getattr(self, "left", 0))
        self.head(p, box, look, "Выключится" if going else "Выключить")
        minutes = -(-int(left) // 60)
        words = (f"{int(left)} с" if left < 60 else f"{minutes // 60}:{minutes % 60:02d}") if going else "нет"
        y = box.bottom() - PAD - 22 - 44
        if size == "S":
            if going:
                self.big(p, QRectF(box.left() + PAD, y, 124, 44), words, 38, look)
                text(p, QRectF(box.left() + PAD, box.bottom() - PAD - 18, 130, 18), "осталось", 12.5, look.mu, 600, align=LEFT)
                self.round(p, "stop", QRectF(box.right() - 46, box.bottom() - 46, 32, 32), look, "x")
            else:
                self.round(p, "30", QRectF(box.left() + 14, box.bottom() - 98, 64, 38), look, "", words="30 м")
                self.round(p, "60", QRectF(box.left() + 82, box.bottom() - 98, 64, 38), look, "", words="1 ч")
                self.round(p, "120", QRectF(box.left() + 14, box.bottom() - 52, 64, 38), look, "", words="2 ч")
                self.round(p, "open", QRectF(box.left() + 82, box.bottom() - 52, 64, 38), look, "short")
            return
        if going:
            self.big(p, QRectF(box.left() + PAD, y, 130, 44), words, 38, look)
            text(p, QRectF(box.left() + PAD, box.bottom() - PAD - 18, 160, 18), "до выключения", 12.5, look.mu, 600, align=LEFT)
            for n, (key, mark) in enumerate((("less", "−15"), ("more", "+15"))):
                self.round(p, key, QRectF(box.right() - PAD - 150 + n * 52, y + 2, 44, 44), look, "", words=mark)
            self.round(p, "stop", QRectF(box.right() - PAD - 44, y + 2, 44, 44), look, "x", True)
        else:
            w = (box.width() - 2 * PAD - 24) / 4
            for n, (key, mark) in enumerate((("30", "30 мин"), ("60", "1 час"), ("120", "2 часа"), ("180", "3 часа"))):
                self.round(p, key, QRectF(box.left() + PAD + n * (w + 8), box.bottom() - PAD - 44, w, 44), look, "", words=mark)
            text(p, QRectF(box.left() + PAD, box.top() + 46, 250, 18), "За минуту до конца LOVI переспросит", 12.5, look.mu, 600, align=LEFT)

    def act(self, key):
        clock = self.clock()
        if key == "stop":
            clock.cancel()
        elif key == "open":
            open_tool(self.host, "timer")
        elif key in ("less", "more"):
            minutes = round(clock.left() / 60) + (15 if key == "more" else -15)
            clock.cancel()
            if minutes > 0:
                self.begin(clock, min(300, minutes))
        else:
            self.begin(clock, int(key))

    @staticmethod
    def begin(clock, minutes):
        clock.set_minutes(minutes)
        clock.start("off", "in")


class Mic(Kind):
    key, name, note, icon, sizes = "mic", "Микрофон", "выключить везде одним нажатием", "mic", ("S",)
    every = 4.0

    def look_up(self):
        if self.demo:
            return None
        from ..hotkey import system
        try:
            self.off = system.muted(True)
        except Exception:
            self.off = None
        return self.off

    def paint(self, p, box, size, look):
        off = False if self.demo else getattr(self, "off", None)
        self.head(p, box, look, "Микрофон", False)
        self.round(p, "flip", QRectF(box.left() + PAD, box.top() + 50, 56, 56), look, "mic", off is False)
        if off:
            p.setPen(QPen(look.fg, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(box.left() + PAD + 18, box.top() + 68), QPointF(box.left() + PAD + 38, box.top() + 88))
        words = "Не нашёл" if off is None else "Выключен" if off else "Слышно"
        text(p, QRectF(box.left() + PAD, box.bottom() - PAD - 18, box.width() - 2 * PAD, 18), self.line(words), 12.5, look.mu, 600, align=LEFT)

    def act(self, key):
        from ..hotkey import system
        try:
            self.off = system.set_mute(None, True)
        except Exception:
            self.say("Система не дала")


class Scene(Kind):
    key, name, note, icon, sizes = "hot", "Сценарии", "запуск из HotKey", "bolt", ("S", "M")

    def plans(self):
        if self.demo:
            return [{"id": str(n), "name": name} for n, name in enumerate(("Рабочее место", "Новый заказ", "Сдать макет", "Тишина"))]
        from ..hotkey import service
        return service.shared(self.host).all

    def look_up(self):
        if self.demo:
            return None
        return [(o["id"], o["name"]) for o in self.plans()[:4]], list(getattr(self.host.hotkey, "running", {})), self.data.get("n", 0)

    def paint(self, p, box, size, look):
        self.head(p, box, look, "HotKey")
        plans = self.plans()
        if not plans:
            text(p, QRectF(box.left() + PAD, box.top() + 44, box.width() - 2 * PAD, 40), "Сценариев пока нет", 12.5, look.mu, 600, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
            return self.round(p, "open", QRectF(box.left() + PAD, box.bottom() - PAD - 40, box.width() - 2 * PAD, 40), look, "", True, "Собрать")
        running = [] if self.demo else getattr(self.host.hotkey, "running", {})
        if size == "S":
            one = plans[self.data.get("n", 0) % len(plans)]
            self.round(p, "go:" + one["id"], QRectF(box.left() + PAD, box.top() + 54, 50, 50), look, "stop" if one["id"] in running else "play", True)
            if len(plans) > 1:
                self.round(p, "next", QRectF(box.left() + PAD + 60, box.top() + 61, 36, 36), look, "again")
            return text(p, QRectF(box.left() + PAD, box.bottom() - PAD - 18, box.width() - 2 * PAD, 18), one["name"], 12.5, look.mu, 600, align=LEFT, elide=True)
        w, h = (box.width() - 2 * PAD - 8) / 2, 38
        for n, one in enumerate(plans[:4]):
            self.round(p, "go:" + one["id"], QRectF(box.left() + PAD + n % 2 * (w + 8), box.top() + 52 + n // 2 * (h + 8), w, h), look, "", one["id"] in running, one["name"])

    def act(self, key):
        if key == "open":
            return open_tool(self.host, "hotkey")
        if key == "next":
            self.data["n"] = self.data.get("n", 0) + 1
            return
        service, name = self.host.hotkey, key[3:]
        one = service.find(name)
        if name in service.running:
            service.halt(name)
        elif one:
            service.go(one)


def errand(kind, step, files=(), words=""):
    """Дать дело движку HotKey: он покажет ход внизу экрана и умеет остановиться."""
    from ..hotkey import service
    engine = service.shared(kind.host)
    name = f"widget-{time.monotonic_ns()}"
    one = {"id": name, "name": step.pop("title"), "steps": [step], "on": False, "when": {"kind": "keys", "combo": ""}}

    def done(ident, line, good):
        if ident == name:
            engine.ended.disconnect(done)
            kind.say("Готово" if good else line[:1].upper() + line[1:], 6)
    engine.ended.connect(done)
    return engine.go(one, files, words)


class Link(Kind):
    key, name, note, icon, sizes = "link", "Скачать", "вставил ссылку, забрал файл", "down", ("M",)

    def look_up(self):
        return self.told

    def paint(self, p, box, size, look):
        self.head(p, box, look, self.line("Скачать по ссылке"))
        row = QRectF(box.left() + PAD, box.bottom() - PAD - 48, box.width() - 2 * PAD, 48)
        self.input_box(p, row, look)
        self.round(p, "send", QRectF(row.right() - 44, row.top() + 4, 40, 40), look, "down", True)
        text(p, QRectF(box.left() + PAD, box.top() + 44, box.width() - 2 * PAD, 18), "YouTube, Instagram, TikTok и другие", 12.5, look.mu, 600, align=LEFT, elide=True)

    def fields(self, box, size):
        return [("link", QRectF(box.left() + PAD + 6, box.bottom() - PAD - 48, box.width() - 2 * PAD - 56, 48), "Вставь ссылку", False)]

    def entered(self, name, value):
        found = re.search(r"https?://\S+", value)
        if not found:
            self.say("Это не ссылка")
            return False
        self.say("Скачиваю", 600)
        errand(self, {"title": "Скачать", "do": "download", "what": "video"}, words=found[0])
        return True


class Jobs(Kind):
    key, name, note, icon, sizes = "jobs", "Дела LOVI", "что сейчас делает", "again", ("M", "L")
    DEMO = (("Ролик для Reels", .38), ("Минус: куплет", .71), ("Каталог.pdf", .12))

    def look_up(self):
        if self.demo:
            return None
        from .. import taskdock
        try:
            self.rows = [(job.name, max(0.0, min(1.0, float(job.share or 0)))) for job, _ in taskdock.collect(self.host)]
        except Exception:
            self.rows = []
        hotkey = getattr(self.host, "hotkey", None)
        self.rows += [(c.plan.get("name") or "Сценарий", None) for c in list(getattr(hotkey, "running", {}).values())]
        return [(n, None if s is None else round(s, 2)) for n, s in self.rows]

    def paint(self, p, box, size, look):
        rows = list(self.DEMO) if self.demo else getattr(self, "rows", [])
        self.head(p, box, look, "Сейчас в работе" if rows else "Дела LOVI")
        if not rows:
            return text(p, QRectF(box.left() + PAD, box.top() + 40, box.width() - 2 * PAD, box.height() - 58), "Всё сделано", 13, look.mu, 600)
        most = 2 if size == "M" else 5
        step = 46 if size == "M" else 50
        for n, (name, share) in enumerate(rows[:most]):
            y = box.top() + 50 + n * step
            text(p, QRectF(box.left() + PAD, y, box.width() - 2 * PAD - 48, 20), name, 13, look.fg, 700, align=LEFT, elide=True)
            if share is not None:
                text(p, QRectF(box.right() - PAD - 46, y, 46, 20), f"{int(share * 100)}%", 12.5, look.mu, 600, align=RIGHT)
            bar = QRectF(box.left() + PAD, y + 26, box.width() - 2 * PAD, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(look.soft)
            p.drawRoundedRect(bar, 2.5, 2.5)
            p.setBrush(look.accent)
            if share is None:
                share = .3
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(5, bar.width() * share), 5), 2.5, 2.5)
        if len(rows) > most:
            text(p, QRectF(box.right() - PAD - 80, box.top() + PAD - 2, 80, 20), f"ещё {len(rows) - most}", 12, look.mu, 600, align=RIGHT)


class Throw(Kind):
    key, name, note, icon, sizes = "drop", "Бросить файл", "сжать, убрать фон, на телефон", "file", ("L",)
    WAYS = (("press", "Сжать"), ("bg", "Без фона"), ("phone", "На телефон"))

    def look_up(self):
        return self.told, self.data.get("way")

    def paint(self, p, box, size, look):
        self.head(p, box, look, "Брось сюда файл")
        zone = QRectF(box.left() + PAD, box.top() + 48, box.width() - 2 * PAD, box.height() - 48 - PAD - 46)
        over = getattr(self, "over", False)
        ink = QColor(look.accent if over else look.fg)
        ink.setAlphaF(1.0 if over else .38)
        p.setPen(QPen(ink, 2, Qt.DashLine, Qt.RoundCap))
        p.setBrush(look.soft if over else Qt.NoBrush)
        p.drawRoundedRect(zone.adjusted(1, 1, -1, -1), 18, 18)
        c = zone.center()
        art.sign(p, "file", QRectF(c.x() - 14, c.y() - 42, 28, 28), look.fg)
        text(p, QRectF(zone.left() + 10, c.y() - 6, zone.width() - 20, 22), self.line("Отпускай" if over else "Файл или картинка"), 14, look.fg, 700, elide=True)
        text(p, QRectF(zone.left(), c.y() + 18, zone.width(), 18), "готовый ляжет рядом", 12.5, look.mu, 600)
        w = (box.width() - 2 * PAD - 16) / 3
        for n, (key, name) in enumerate(self.WAYS):
            self.round(p, key, QRectF(box.left() + PAD + n * (w + 8), box.bottom() - PAD - 36, w, 36), look, "", self.data.get("way", "press") == key, name)

    def act(self, key):
        self.data["way"] = key

    def drop(self, paths):
        way = self.data.get("way", "press")
        self.say("Делаю", 600)
        return errand(self, {"title": dict(self.WAYS)[way], "do": way}, paths)


class Say(Kind):
    key, name, note, icon, sizes, hero = "ai", "LOVI AI", "сказать, что сделать", "ai", ("M", "T"), True

    def paint(self, p, box, size, look):
        self.head(p, box, look, "LOVI AI")
        row = QRectF(box.left() + PAD, box.bottom() - PAD - 50, box.width() - 2 * PAD, 50)
        self.input_box(p, row, look)
        self.round(p, "send", QRectF(row.right() - 46, row.top() + 4, 42, 42), look, "up", True)
        text(p, QRectF(box.left() + PAD, box.top() + 44, box.width() - 2 * PAD, 18), "Напиши обычными словами, инструмент найдётся сам", 12.5, look.mu, 600, align=LEFT, elide=True)

    def fields(self, box, size):
        return [("ai", QRectF(box.left() + PAD + 6, box.bottom() - PAD - 50, box.width() - 2 * PAD - 58, 50),
                 "Скажи, что нужно сделать: «сожми все фото на столе»" if size == "T" else "Что нужно сделать?", False)]

    def entered(self, name, value):
        if not value.strip():
            return False
        host = self.host
        host.wake()
        page = host.tools.open_chat()
        page.wish(value.strip())
        return True


class Computers(Kind):
    key, name, note, icon, sizes = "pcs", "Мои компьютеры", "кто в сети и чем занят", "pc", ("M", "T")
    DEMO = (("Рабочий", "Качает 38%", True), ("MacBook", "Не в сети", False), ("Студия", "Свободен", True))

    def look_up(self):
        if self.demo:
            return None
        service = getattr(self.host, "devices", None)
        self.rows = []
        for d in service.order() if service else []:
            jobs = service.tasks() if d.me else d.jobs
            share = (sum(j[3] for j in jobs) / len(jobs) if d.me else d.share()) if jobs else 0
            words = f"Занят, {int(share * 100)}%" if jobs else "Этот" if d.me else "Свободен" if d.on else "Спит" if d.sleep else "Не в сети"
            self.rows.append((d.name, words, d.me or d.on))
        return self.rows

    def paint(self, p, box, size, look):
        rows = list(self.DEMO) if self.demo else getattr(self, "rows", [])
        self.head(p, box, look, "Мои компьютеры")
        if not rows:
            text(p, QRectF(box.left() + PAD, box.top() + 46, box.width() - 2 * PAD, 40), "Войди в LOVI ID, и здесь появятся твои компьютеры", 12.5, look.mu, 600, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
            return
        if size == "M":
            for n, (name, words, on) in enumerate(rows[:3]):
                y = box.top() + 48 + n * 32
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#7FCF9A") if on else look.mu)
                p.drawEllipse(QPointF(box.left() + PAD + 5, y + 12), 4.5, 4.5)
                text(p, QRectF(box.left() + PAD + 20, y, 160, 24), name, 13, look.fg, 700, align=LEFT, elide=True)
                text(p, QRectF(box.right() - PAD - 120, y, 120, 24), words, 12.5, look.mu, 600, align=RIGHT, elide=True)
            return
        w = (box.width() - 2 * PAD) / 3
        for n, (name, words, on) in enumerate(rows[:3]):
            x, y = box.left() + PAD + n * w, box.top() + 72
            p.setPen(Qt.NoPen)
            p.setBrush(look.soft)
            p.drawEllipse(QRectF(x, y, 44, 44))
            art.sign(p, "pc", QRectF(x + 12, y + 12, 20, 20), look.fg if on else look.mu)
            text(p, QRectF(x + 54, y + 2, w - 62, 20), name, 13, look.fg, 700, align=LEFT, elide=True)
            text(p, QRectF(x + 54, y + 22, w - 62, 18), words, 12.5, look.mu, 600, align=LEFT, elide=True)


class Note(Kind):
    key, name, note, icon, sizes = "note", "Заметка", "быстро записать", "quote", ("M", "L")

    def paint(self, p, box, size, look):
        self.head(p, box, look, "Заметка")
        if self.demo:
            text(p, QRectF(box.left() + PAD, box.top() + 46, box.width() - 2 * PAD, box.height() - 60), "Визитки, 500 шт, до пятницы", 14, look.fg, 600, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)

    def fields(self, box, size):
        return [("note", QRectF(box.left() + PAD - 4, box.top() + 42, box.width() - 2 * PAD + 8, box.height() - 54), "Пиши прямо здесь", True)]


class Disk(Kind):
    key, name, note, icon, sizes = "disk", "Память", "сколько места осталось", "save", ("S", "M")
    every = 30.0

    def look_up(self):
        root = os.environ.get("SystemDrive", "C:") + "\\" if os.name == "nt" else "/"
        try:
            room = shutil.disk_usage(root)
            self.free, self.share = room.free / 1e9, 1 - room.free / room.total
        except OSError:
            self.free, self.share = 0, 0
        return round(self.free), round(self.share, 2)

    def paint(self, p, box, size, look):
        if not hasattr(self, "free"):
            self.look_up()
        self.head(p, box, look, "Свободно")
        wide = box.width() - 2 * PAD
        self.big(p, QRectF(box.left() + PAD, box.bottom() - PAD - 66, wide, 44), f"{self.free:.0f} ГБ", 38, look)
        bar = QRectF(box.left() + PAD, box.bottom() - PAD - 8, wide, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(look.soft)
        p.drawRoundedRect(bar, 3.5, 3.5)
        p.setBrush(look.accent)
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(7, wide * self.share), 7), 3.5, 3.5)
        self.spots["open"] = QRectF(box.left(), box.top() + 40, box.width(), box.height() - 40)

    def act(self, key):
        open_tool(self.host, "disk")


def open_tool(host, key):
    host.wake()
    host.tools.open(key)


KINDS = {k.key: k for k in (Clock, Month, Say, Link, Jobs, Throw, Scene, Off, Mic, Computers, Note, Disk)}
