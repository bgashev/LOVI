"""Готовые виджеты: что показывают и что делают по нажатию. Рисунок — в styles."""
import os
import re
import shutil
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF

from ..hotkey import art
from ..hotkey.board import blend
from ..studio import face, text
from ..widgets import T as theme
from . import styles

LEFT = Qt.AlignLeft | Qt.AlignVCenter


def rgba(r, g, b, a):
    return QColor(r, g, b, round(a * 255))


def on_top(tones):
    """Чем писать на главном цвете: белым, а на совсем светлом (монохром) тёмным."""
    return QColor(tones["on"]) if QColor(tones["ac"]).lightnessF() > .86 else QColor("#FFFFFF")


class Look:
    """Краски одного вида: чем залито, чем писать."""

    def __init__(self, name, hero=False, style="thing", tones=None):
        T = self.tones = tones or theme              # краски: программы или свои у виджетов
        self.style = style
        dark = QColor(T["bg"]).lightness() < 128
        self.name, self.dark = name, dark
        self.edge, self.accent, self.on_accent = None, QColor(T["ac"]), on_top(T)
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

    def vivid(self):
        """Те же краски, но главный цвет обычный: для сцен со своим фоном."""
        out = Look.__new__(Look)
        out.__dict__.update(self.__dict__, accent=QColor(self.tones["ac"]), on_accent=on_top(self.tones))
        return out


class Kind:
    key = name = note = icon = ""
    sizes = ("S",)
    hero = False
    every = 1.0                      # с: как часто может поменяться

    def __init__(self, host, data, demo=False):
        self.host, self.data, self.demo = host, data, demo
        self.spots, self.hot, self.told = {}, "", None      # told: (строка, до какого времени) — ответ на нажатие
        self.phase = 0.0                 # с: рисунок живёт, только пока на виджет смотрят
        self.over = False

    @property
    def beat(self):
        """Ход для дел, у которых неизвестно, сколько осталось."""
        return self.phase or int(time.monotonic())

    # --- что меняется ---
    def look_up(self):
        """Обновить данные; возвращает то, по чему видно, что пора перерисовать."""
        return None

    def act(self, key):
        pass

    def paint(self, p, box, size, look):
        self.gather()
        p.save()
        getattr(styles.STYLES[look.style], self.key)(self, p, box, size, look)
        p.restore()

    def gather(self):
        """Перед рисованием: привести данные к виду, который ждут стили."""

    def fields(self, box, size, style="thing"):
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
    def round(self, p, key, box, look, icon, main=False, words=""):
        ground = QColor(look.accent if main else look.soft)
        if self.hot == key:
            ground = ground.lighter(112) if main else QColor(ground.red(), ground.green(), ground.blue(), min(255, ground.alpha() + 26)) if ground.alpha() < 255 else blend(ground, look.fg, .1)
        self.pill(p, key, box, ground, look.on_accent if main else look.fg, icon, words, False)

    def pill(self, p, key, box, ground, ink, icon="", words="", answer=True):
        """Кнопка любыми красками; answer — самой посветлеть под мышью."""
        self.spots[key] = box
        ground = QColor(ground)
        if answer and self.hot == key and ground.alpha() < 255:
            ground.setAlpha(min(255, ground.alpha() + 34))
        p.setPen(Qt.NoPen)
        p.setBrush(ground)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        if icon:
            s = min(20, box.height() * .46)
            art.sign(p, icon, QRectF(box.center().x() - s / 2, box.center().y() - s / 2, s, s), ink)
        elif words:
            text(p, box.adjusted(5, 0, -5, 0), words, 12, ink, 700, elide=True)

    def mark(self, key, box, p, look, radius=None):
        """Нажимается уже нарисованное место."""
        self.spots[key] = box
        if self.hot == key:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 26) if look.dark or look.style == "scene" else QColor(0, 0, 0, 14))
            r = box.height() / 2 if radius is None else radius
            p.drawRoundedRect(box, r, r)

    def whole(self, key, box):
        """Нажимается весь виджет, а за верх его можно тащить."""
        self.spots[key] = box.adjusted(0, 40, 0, 0)

    def big(self, p, box, words, size, look, align=LEFT, ink=None):
        item = face(size, 800, True)
        while size > 14 and QFontMetricsF(item).horizontalAdvance(words) > box.width():
            size -= 1
            item = face(size, 800, True)
        p.setFont(item)
        p.setPen(ink or look.fg)
        p.drawText(box, align, words)


class Clock(Kind):
    key, name, note, icon, sizes = "clock", "Часы", "время и дата", "clock", ("S", "M")

    def look_up(self):
        return time.strftime("%H:%M:%S %d")


class Month(Kind):
    key, name, note, icon, sizes = "month", "Календарь", "месяц целиком", "grid", ("L",)

    def look_up(self):
        return time.strftime("%Y %m %d")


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
        self.whole_time = max(1.0, clock.total) if self.going else 1.0
        self.goal = {"sleep": "до сна", "off": "до выключения", "restart": "до перезагрузки"}.get(clock.act, "осталось") if self.going else ""
        return self.going, int(self.left) if self.left < 60 else int(self.left // 60)

    going, left, whole_time, goal = False, 0.0, 1.0, ""

    def gather(self):
        if self.demo:
            self.going, self.left, self.whole_time, self.goal = True, 45 * 60, 3600, "до выключения"
        left = max(0, int(self.left))
        minutes = -(-left // 60)
        self.share = min(1.0, left / self.whole_time)
        self.words = f"{left} с" if left < 60 else f"{minutes // 60}:{minutes % 60:02d}"
        at = time.localtime(time.time() + left)
        self.until = f"{at.tm_hour}:{at.tm_min:02d}"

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

    off = None

    def gather(self):
        if self.demo:
            self.off = False

    def state(self):
        return self.line("Не нашёл" if self.off is None else "Выключен" if self.off else "Слышно")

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
            return [{"id": str(n), "name": name, "icons": icons} for n, (name, icons) in enumerate((("Рабочее место", ("globe", "app", "vol")), ("Новый заказ", ("dir", "file")), ("Сдать макет", ("image", "press", "phone")), ("Тишина", ("moon", "mic"))))]
        from ..hotkey import service
        return service.shared(self.host).all

    def look_up(self):
        if self.demo:
            return None
        return [(o["id"], o["name"]) for o in self.plans()[:4]], list(getattr(self.host.hotkey, "running", {})), self.data.get("n", 0)

    def gather(self):
        self.plans_ = self.plans()
        self.running = {} if self.demo else getattr(self.host.hotkey, "running", {})

    def now(self):
        """Сценарий на маленьком виджете и идёт ли он."""
        one = self.plans_[self.data.get("n", 0) % len(self.plans_)]
        return one, one["id"] in self.running

    @staticmethod
    def icons(one):
        """Из чего сценарий: до трёх значков его шагов."""
        if "icons" in one:
            return one["icons"]
        from ..hotkey.steps import STEPS
        found = [STEPS[step["do"]].icon for step in one.get("steps", ()) if step.get("do") in STEPS]
        return tuple(dict.fromkeys(found))[:3] or ("bolt",)

    def spread(self, box, top, high):
        """До четырёх сценариев двумя столбцами: (сценарий, место, идёт ли)."""
        w = (box.width() - 32 - 8) / 2
        return [(one, QRectF(box.left() + 16 + n % 2 * (w + 8), box.top() + top + n // 2 * (high + 6), w, high), one["id"] in self.running) for n, one in enumerate(self.plans_[:4])]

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

    def fields(self, box, size, style="thing"):
        return [("link", QRectF(box.left() + 20, box.bottom() - 64, box.width() - 84, 48), "Вставь ссылку", False)]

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

    rows = ()

    def gather(self):
        self.rows_ = list(self.DEMO if self.demo else self.rows)

    @staticmethod
    def percent(share):
        return "идёт" if share is None else f"{int(share * 100)}%"


class Throw(Kind):
    key, name, note, icon, sizes = "drop", "Бросить файл", "сжать, убрать фон, на телефон", "file", ("L",)
    WAYS = (("press", "Сжать"), ("bg", "Без фона"), ("phone", "На телефон"))

    def look_up(self):
        return self.told, self.data.get("way")

    def act(self, key):
        self.data["way"] = key

    def drop(self, paths):
        way = self.data.get("way", "press")
        self.say("Делаю", 600)
        return errand(self, {"title": dict(self.WAYS)[way], "do": way}, paths)


class Say(Kind):
    key, name, note, icon, sizes, hero = "ai", "LOVI AI", "сказать, что сделать", "ai", ("M", "T"), True

    def fields(self, box, size, style="thing"):
        return [("ai", QRectF(box.left() + 20, box.bottom() - 64, box.width() - 84, 48),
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
    DEMO = (("Компьютер", "Занят, 38%", True, False, .38), ("MacBook", "Не в сети", False, True, None), ("Ноутбук", "Свободен", True, True, None))

    def look_up(self):
        if self.demo:
            return None
        service = getattr(self.host, "devices", None)
        self.rows = []
        for d in service.order() if service else []:
            jobs = service.tasks() if d.me else d.jobs
            share = (sum(j[3] for j in jobs) / len(jobs) if d.me else d.share()) if jobs else 0
            words = f"Занят, {int(share * 100)}%" if jobs else "Этот" if d.me else "Свободен" if d.on else "Спит" if d.sleep else "Не в сети"
            self.rows.append((d.name, words, d.me or d.on, d.kind == "lap", round(share, 2) if jobs else None))
        return self.rows

    rows = ()

    def gather(self):
        self.rows_ = list(self.DEMO if self.demo else self.rows)


class Note(Kind):
    key, name, note, icon, sizes = "note", "Заметка", "быстро записать", "quote", ("S", "M", "L", "T", "X")

    def fields(self, box, size, style="thing"):
        return [("note", styles.STYLES[style].note_field(box, size), "Пиши прямо здесь", True)]


class Disk(Kind):
    key, name, note, icon, sizes = "disk", "Память", "сколько места осталось", "save", ("S", "M")
    every = 30.0

    def look_up(self):
        root = os.environ.get("SystemDrive", "C:") + "\\" if os.name == "nt" else "/"
        try:
            room = shutil.disk_usage(root)
            self.free, self.total, self.share = room.free / 1e9, room.total / 1e9, 1 - room.free / room.total
        except OSError:
            self.free, self.total, self.share = 0, 0, 0
        return round(self.free), round(self.share, 2)

    def gather(self):
        if not hasattr(self, "free"):
            self.look_up()

    @staticmethod
    def amount(size):
        """(число, единица): 41 ГБ, 1,2 ТБ."""
        return (f"{size / 1000:.1f}".replace(".", ","), "ТБ") if size >= 1000 else (f"{size:.0f}", "ГБ")

    def act(self, key):
        open_tool(self.host, "disk")
        if hasattr(self.host.tools.page, "go"):
            self.host.tools.page.go("disk")      # виджет «Память»: сразу её раздел в Analyzer


def open_tool(host, key):
    host.wake()
    host.tools.open(key)


KINDS = {k.key: k for k in (Clock, Month, Say, Link, Jobs, Throw, Scene, Off, Mic, Computers, Note, Disk)}
