"""Экран «Мои устройства»: окно целиком становится выбранным компьютером."""
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QFileDialog, QLineEdit, QToolTip, QWidget

from ..hotkey import art
from ..prefs.kit import glass_switch
from ..studio import face
from ..voiceparts import cool, fill
from ..widgets import T, reduced_motion
from . import catalog, draw

W, H = 1180, 780                 # поле макета: под окно масштабируется целиком
TIMES = (15, 30, 60, 120)
LEFT, RIGHT, WIDE = 36, 612, 532


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def clock(seconds):
    if seconds >= 60:
        return catalog.span(max(1, -int(-seconds // 60)))
    return f"0:{max(0, int(seconds + .99)):02d}"


def ago(stamp):
    """Когда был на связи."""
    now, then = time.localtime(), time.localtime(stamp)
    if not stamp:
        return "Ещё не был на связи"
    if time.time() - stamp < 120:
        return "Был только что"
    at = time.strftime("%H:%M", then)
    days = (time.mktime((*now[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*then[:3], 12, 0, 0, 0, 0, -1))) / 86400
    return f"Был сегодня в {at}" if days < .5 else f"Был вчера в {at}" if days < 1.5 else "Был " + time.strftime("%d.%m.%Y", then)


def number(n):
    return f"{n} дело" if n % 10 == 1 and n % 100 != 11 else f"{n} дела" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"{n} дел"


class DevicesPage(QWidget):
    closed = Signal()
    turned = Signal(str)            # какой компьютер открыт; пусто — ни один

    def __init__(self, host, service):
        super().__init__(host)
        self.host, self.service = host, service
        self.ident, self.mode, self.times = "", "", False
        self.hits, self.over, self.warm = [], None, {}
        self.level, self.came, self.side = 0.0, 0.0, 1
        self.pressed, self.toast, self.toast_at = 0.0, "", 0.0
        self.flying, self.flash = None, {}
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setAccessibleName("Мои устройства")
        self.input = QLineEdit(self)
        self.input.setFrame(False)
        self.input.setMaxLength(catalog.LIMIT)
        self.input.setAccessibleName("Поручение")
        self.input.returnPressed.connect(self.send)
        self.input.textChanged.connect(lambda _: self.update())
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        self.beat.setInterval(33)           # точки плывут медленно, чаще незачем
        self.beat.timeout.connect(self.step)
        service.changed.connect(self.refresh)
        service.told.connect(self.say)
        self.hide()

    # --- открыть и закрыть ----------------------------------------------------------
    @property
    def device(self):
        return self.service.devices.get(self.ident)

    def open(self, ident):
        order = [d.id for d in self.service.order()]
        if ident not in order:
            return
        if self.ident in order:
            self.side = 1 if order.index(ident) > order.index(self.ident) else -1
        self.ident, self.came = ident, time.monotonic()
        self.rest()
        self.setGeometry(self.host.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.beat.start()
        self.service.watch(ident)
        self.turned.emit(ident)
        self.place()

    def tuck(self):
        if self.isHidden():
            return
        self.beat.stop()
        self.hide()
        self.ident = ""
        self.service.watch("")
        self.turned.emit("")
        self.closed.emit()

    def rest(self):
        self.mode, self.times, self.pressed = "", False, 0.0
        self.input.clear()

    def refresh(self):
        if self.isVisible():
            if self.device is None:
                return self.tuck()
            self.place()
            self.update()

    def say(self, line):
        if self.isVisible():
            self.toast, self.toast_at = line, time.monotonic()
            self.update()
        else:
            self.host.notice(line)

    def step(self):
        d = self.device
        if d is None:
            return
        goal = 0.0 if not d.on else min(1.0, d.left() / 60) if d.bye else d.share() if d.jobs else .24
        self.level += (goal - self.level) * .12
        for key in list(self.warm):
            want = 1.0 if self.over == key else 0.0
            self.warm[key] += (want - self.warm[key]) * .3
            if not want and self.warm[key] < .01:
                del self.warm[key]
        if self.pressed and time.monotonic() - self.pressed > .8:
            self.pressed = 0.0
            self.give("off")
        self.update()

    # --- разметка -------------------------------------------------------------------
    def scale(self):
        return max(.5, min(self.width() / W, self.height() / H, 1.25))

    def origin(self):
        k = self.scale()
        return QPointF((self.width() - W * k) / 2, max(0.0, (self.height() - H * k) / 2))

    def real(self, box):
        k, o = self.scale(), self.origin()
        return QRect(round(o.x() + box.x() * k), round(o.y() + box.y() * k), round(box.width() * k), round(box.height() * k))

    def field(self):
        return QRectF(240, 692, 700, 60)

    def chip(self):
        if self.mode in catalog.GIVE:
            return 44 + self.widest(catalog.GIVE[self.mode].title, 12, 700)
        return 0

    def action(self):
        """Кнопка в конце поля: (надпись, действие) и та, что рядом с ней."""
        d, typed = self.device, self.input.text().strip()
        if self.mode == "name":
            return ("Сохранить", None)
        if d is None or d.me:
            return None
        if typed:
            if self.mode:
                return ("Поручить", None)
            return (catalog.guess(typed)[3], None)
        if self.mode:
            return ("Вставить", "Файл .torrent" if self.mode == "tor" else None)
        return None

    @staticmethod
    def widest(value, size, weight):
        from PySide6.QtGui import QFontMetricsF
        return QFontMetricsF(face(size, weight)).horizontalAdvance(value)

    def place(self):
        d = self.device
        shown = d is not None and (not d.me or self.mode == "name")
        self.input.setVisible(shown)
        if not shown:
            return
        box, act = self.field(), self.action()
        tail = (self.widest(act[0], 13, 700) + 58 if act else 20) + (self.widest(act[1], 13, 700) + 50 if act and act[1] else 0)
        left = box.x() + 54 + (self.chip() + 8 if self.mode in catalog.GIVE else 0)
        spot = self.real(QRectF(left, box.y() + 10, box.right() - tail - left, 40))
        if spot != self.input.geometry():
            self.input.setGeometry(spot)
        name = self.mode in catalog.GIVE
        self.input.setPlaceholderText("Как назвать этот компьютер" if self.mode == "name" else catalog.GIVE[self.mode].hint if name else
                                      "Ссылка, magnet или словами: «выключись через час»")
        self.input.setFont(face(max(9, round(15 * self.scale())), 500))
        self.input.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {T['fg']}; selection-background-color: {self.colour().name()}; }}")

    def resizeEvent(self, _):
        self.place()

    def colour(self):
        return draw.tone(self.device, self.service.devices.values())

    # --- рисуем -----------------------------------------------------------------------
    def spot(self, p, box, key, tip="", arg=None):
        """Место, по которому можно щёлкнуть. Возвращает, насколько оно под курсором."""
        self.hits.append((QRectF(box), key, arg, tip))
        return self.warm.get((key, arg), 0.0)

    def card(self, p, box, title, side=""):
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 30, 30)
        draw.words(p, QRectF(box.x() + 21, box.y() + 16, 340, 24), title, 15, T["fg"], 800, True)
        if side:
            draw.words(p, QRectF(box.right() - 220, box.y() + 16, 200, 24), side, 12, T["mu"], align=Qt.AlignRight | Qt.AlignVCenter)

    def paintEvent(self, _):
        d = self.device
        if d is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        c = self.colour()
        from .. import widgets
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        r = widgets.WINDOW["radius"]
        p.drawRoundedRect(self.rect(), r, r)
        glow = QRadialGradient(QPointF(self.width() * .27, self.height() * .46), self.width() * .42)
        glow.setColorAt(0, draw.faded(c, .26 if draw.dark() else .20))
        glow.setColorAt(1, draw.faded(c, 0))
        p.setBrush(glow)
        p.drawRoundedRect(self.rect(), r, r)
        self.hits = []
        # «Домой» и заголовок стоят в углу окна, а не макета
        back = QRectF(16, 8, 38 + 20 + self.widest("Домой", 13, 700), 36)
        k = self.warm.get(("back", None), 0.0)
        self.hits.append((back, "back", None, "Esc"))
        self.corner = True
        p.setBrush(cool())
        p.drawRoundedRect(back, 18, 18)
        p.setBrush(draw.faded(T["fg"], .06 * k))
        p.drawRoundedRect(back, 18, 18)
        art.sign(p, "back", QRectF(back.x() + 13 - 2 * k, 17, 18, 18), T["fg"], 2)
        draw.words(p, QRectF(back.x() + 38, 8, 80, 36), "Домой", 13, T["fg"], 700)
        p.save()
        p.translate(self.origin())
        p.scale(self.scale(), self.scale())
        self.hero(p, d, c)
        if d.me:
            self.mine(p, d, c)
        else:
            self.tasks(p, d, c)
        if not d.me or self.mode == "name":
            self.ask(p, d, c)
        self.told(p, d)
        self.fly(p, c)
        p.restore()

    def hero(self, p, d, c):
        came = 1.0 if reduced_motion() else ease((time.monotonic() - self.came) / .55)
        p.save()
        p.setOpacity(came)
        p.translate(LEFT + 30 + self.side * 130 * (1 - came), 84)
        draw.body(p, d.kind, c)
        t = 0.0 if reduced_motion() else time.monotonic()
        draw.dots(p, d.kind, c, self.level, t, d.on)
        box = draw.SCREEN[d.kind]
        big = clock(d.left()) if d.on and d.bye else f"{int(d.share() * 100)}%" if d.on and d.jobs else ""
        small = "до выключения" if d.on and d.bye else "" if not d.jobs or not d.on else number(len(d.jobs)) if len(d.jobs) > 1 else self.job_kind(d.jobs[0])
        if big:
            p.setPen(Qt.NoPen)
            shade = QRadialGradient(box.center(), 130)
            shade.setColorAt(0, QColor(0, 0, 0, 190))
            shade.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(shade)
            p.drawEllipse(box.center(), 130, 76)
            draw.words(p, QRectF(box.x(), box.center().y() - 46, box.width(), 70), big, 56, "#FFFFFF", 800, True, Qt.AlignCenter)
            draw.words(p, QRectF(box.x(), box.center().y() + 26, box.width(), 20), small, 13, "#C9C5C0", align=Qt.AlignCenter)
        elif not d.on:
            art.sign(p, "moon" if d.sleep else "power", QRectF(box.center().x() - 24, box.center().y() - 24, 48, 48), draw.faded(c, .75), 1.7)
        draw.shine(p, d.kind)
        p.restore()
        p.setOpacity(came)
        name = min(420.0, self.widest(d.name, 36, 800) * 1.1)
        draw.words(p, QRectF(LEFT, 440, 540, 48), d.name, 34, T["fg"], 800, True, Qt.AlignCenter)
        if d.me:
            box = QRectF(LEFT + 270 + name / 2 + 10, 450, 32, 32)
            k = self.spot(p, box, "name", "Переименовать")
            art.sign(p, "pen", QRectF(box.x() + 6, box.y() + 6, 20, 20), draw.faded(T["fg"], .5 + .5 * k), 1.9)
        draw.words(p, QRectF(LEFT, 488, 540, 24), self.status(d), 15, T["mu"], align=Qt.AlignCenter)
        self.capsule(p, d, c)
        p.setOpacity(1)

    def status(self, d):
        if not d.on:
            return "Спит" if d.sleep else ago(d.seen)
        if d.bye:
            return "Скоро выключится"
        if d.jobs:
            return "Доделает и выключится" if d.after else "Работает"
        return "Ты сейчас здесь" if d.me else "Свободен"

    @staticmethod
    def job_kind(job):
        return catalog.GIVE[job.kind].title if job.kind in catalog.GIVE else "Сценарий" if job.kind == "hk" else "Работает"

    def capsule(self, p, d, c):
        """Питание: одна подложка на всё."""
        if d.me:
            return
        top, high, mid = 532, 58, LEFT + 270
        if not d.on:
            items = [("rouse", "Разбудить", None)] if d.sleep and d.mac else []
            items.append(("remove", "Убрать из списка", None))
        elif not d.control:
            return
        elif d.bye:
            items = [("stop", "Не выключать", None)]
        elif self.times:
            items = [("set", catalog.span(m), m) for m in TIMES] + [("after", "Не выключать" if d.after else "После дел", not d.after)] + [("times", "x", None)]
        else:
            items = [("times", "clock", None), ("sleep", "moon", None), ("lock", "lock", None), ("mute", "mute" if d.mute else "vol", None), ("off", "Выключить", None)]
        tips = {"times": "Закрыть" if self.times else "Таймер выключения", "sleep": "Усыпить", "lock": "Заблокировать", "mute": "Вернуть звук" if d.mute else "Без звука", "off": "Держи, чтобы выключить"}
        size = [52 if word in art.PATHS else self.widest(word, 13, 700) + (58 if key == "off" else 34) for key, word, _ in items]
        whole = sum(size) + 10 + (14 if items[-1][0] == "off" else 0)
        x = mid - whole / 2
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(x, top, whole, high), high / 2, high / 2)
        x += 5
        for (key, word, arg), w in zip(items, size):
            if key == "off":
                p.setPen(QPen(QColor(T["line"]), 1.5))
                p.drawLine(QPointF(x + 7, top + 18), QPointF(x + 7, top + high - 18))
                p.setPen(Qt.NoPen)
                x += 14
            box = QRectF(x, top + 5, w, high - 10)
            k = self.spot(p, box, key, tips.get(key, ""), arg)
            main = key in ("stop", "rouse")
            p.setBrush(c if main else QColor(T["card"]) if key == "off" else draw.faded(T["fg"], .08 * k))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(box, 24, 24)
            if key == "off" and self.pressed:
                p.save()
                p.setClipRect(QRectF(box.x(), box.y(), box.width() * min(1.0, (time.monotonic() - self.pressed) / .8), box.height()))
                p.setBrush(c)
                p.drawRoundedRect(box, 24, 24)
                p.restore()
            lit = (key == "times" and d.after and not self.times) or (key == "mute" and d.mute)
            shade = draw.ink(c) if main else c if lit else QColor(T["fg"])
            if word in art.PATHS:
                art.sign(p, word, QRectF(box.center().x() - 11, box.center().y() - 11, 22, 22), shade, 1.9)
            elif key == "off":
                art.sign(p, "power", QRectF(box.x() + 17, box.center().y() - 9.5, 19, 19), shade, 2)
                draw.words(p, box.adjusted(44, 0, 0, 0), word, 13, shade, 700)
            else:
                draw.words(p, box, word, 13, shade, 700, align=Qt.AlignCenter)
            x += w

    def tasks(self, p, d, c):
        """Правая половина: дела, поручения, сценарии."""
        y, rows = 84, d.jobs[:3]
        high = 58 + (len(rows) * 58 + (22 if len(d.jobs) > 3 else 0) if rows else 66)
        self.card(p, QRectF(RIGHT, y, WIDE, high), "Дела")
        at = y + 48
        for job in rows:
            draw.ring(p, RIGHT + 20, at + 4, 44, job.share(), draw.glyph(job.kind), c)
            draw.words(p, QRectF(RIGHT + 77, at + 6, 320, 20), job.title, 13, T["fg"], 700)
            draw.words(p, QRectF(RIGHT + 77, at + 26, 320, 18), self.job_kind(job) if job.kind != "job" else "Инструмент", 12, T["mu"])
            draw.words(p, QRectF(RIGHT + WIDE - 130, at + 6, 72, 40), f"{int(job.share() * 100)}%", 17, T["fg"], 800, True, Qt.AlignRight | Qt.AlignVCenter)
            if d.control:
                box = QRectF(RIGHT + WIDE - 48, at + 12, 28, 28)
                k = self.spot(p, box, "drop", "Отменить", job.key)
                art.sign(p, "x", box.adjusted(7, 7, -7, -7), draw.faded(T["fg"], .5 + .5 * k), 2.2)
            at += 58
        if not rows:
            draw.lens(p, RIGHT + 21, at + 4, 46, "ai", c)
            line = "Пусто. Поручи что-нибудь ниже" if d.control else f"Управление выключено. Включи его на «{d.name}»: там «Мои устройства»"
            draw.words(p, QRectF(RIGHT + 86, at + 4, WIDE - 110, 46), line, 13, T["mu"])
        elif len(d.jobs) > 3:
            draw.words(p, QRectF(RIGHT + 21, at, 300, 20), f"и ещё {len(d.jobs) - 3}", 12, T["mu"])
        y += high + 14
        self.card(p, QRectF(RIGHT, y, WIDE, 256), "Поручить")
        p.save()
        p.setOpacity(1.0 if d.control else .4)
        wide = (WIDE - 40 - 12) / 4
        for n, item in enumerate(catalog.GIVE.values()):
            box = QRectF(RIGHT + 20 + (n % 4) * (wide + 4), y + 48 + n // 4 * 98, wide, 94)
            k = self.spot(p, box, "mode", item.hint, item.key) if d.control else 0.0
            on = self.mode == item.key
            if on or k > .01:
                p.setPen(Qt.NoPen)
                p.setBrush(draw.faded(c, .17) if on else draw.faded(T["fg"], .06 * k))
                p.drawRoundedRect(box, 22, 22)
            draw.lens(p, box.center().x() - 23, box.y() + 14, 46, item.icon, c, 0.0 if reduced_motion() else k)
            draw.words(p, QRectF(box.x(), box.y() + 66, wide, 18), item.title, 12, T["fg"], align=Qt.AlignCenter)
        p.restore()
        y += 270
        plans = d.plans[:3]
        if plans and d.control and y + 118 < 686:
            self.card(p, QRectF(RIGHT, y, WIDE, 118), "Сценарии HotKey")
            wide = (WIDE - 40 - 8 * (len(plans) - 1)) / len(plans)
            for n, (ident, name) in enumerate(plans):
                box = QRectF(RIGHT + 20 + n * (wide + 8), y + 48, wide, 52)
                k = self.spot(p, box, "hk", name, ident)
                p.setPen(Qt.NoPen)
                p.setBrush(fill())
                p.drawRoundedRect(box, 19, 19)
                run = (time.monotonic() - self.flash.get(ident, -9)) / 1.2
                if 0 <= run < 1:
                    p.save()
                    p.setClipRect(QRectF(box.x() + box.width() * max(0.0, run * 2 - 1), box.y(), box.width() * min(1.0, run * 2), box.height()), Qt.IntersectClip)
                    p.setBrush(draw.faded(c, .45))
                    p.drawRoundedRect(box, 19, 19)
                    p.restore()
                p.setBrush(draw.faded(T["fg"], .05 * k))
                p.drawRoundedRect(box, 19, 19)
                art.sign(p, "bolt", QRectF(box.x() + 13, box.center().y() - 9, 18, 18), c, 2)
                draw.words(p, box.adjusted(40, 0, -10, 0), name, 12, T["fg"], 700)

    def mine(self, p, d, c):
        """Правая половина для компьютера, за которым сидят."""
        box = QRectF(RIGHT, 84, WIDE, 106)
        self.card(p, box, "Разрешить управление")
        draw.words(p, QRectF(RIGHT + 21, 124, WIDE - 120, 20), "Другие твои компьютеры смогут давать этому", 13, T["mu"])
        draw.words(p, QRectF(RIGHT + 21, 144, WIDE - 120, 20), "поручения и выключать его", 13, T["mu"])
        spot = QRectF(RIGHT + WIDE - 76, 122, 54, 30)
        self.spot(p, spot.adjusted(-10, -10, 10, 10), "allow", "Выключить" if self.service.control else "Включить")
        self.warm.setdefault("switch", float(self.service.control))
        glass_switch(p, spot, float(self.service.control))
        others = [x for x in self.service.order() if not x.me]
        high = 58 + max(1, min(6, len(others))) * 66 + 8
        self.card(p, QRectF(RIGHT, 204, WIDE, high), "Остальные компьютеры")
        at = 250
        for x in others[:6]:
            row = QRectF(RIGHT + 10, at, WIDE - 20, 62)
            k = self.spot(p, row, "go", "", x.id)
            p.setPen(Qt.NoPen)
            p.setBrush(draw.faded(T["fg"], .05 * k))
            p.drawRoundedRect(row, 20, 20)
            draw.lens(p, row.x() + 11, row.y() + 8, 46, x.kind, draw.tone(x, self.service.devices.values()), 0.0)
            draw.words(p, QRectF(row.x() + 74, row.y() + 11, 330, 20), x.name, 14, T["fg"], 700)
            draw.words(p, QRectF(row.x() + 74, row.y() + 32, 330, 18), self.status(x), 12, T["mu"])
            at += 66
        if not others:
            draw.lens(p, RIGHT + 21, at + 6, 46, "lap", c)
            draw.words(p, QRectF(RIGHT + 86, at + 6, WIDE - 110, 24), "Пока только этот", 13, T["fg"], 700)
            draw.words(p, QRectF(RIGHT + 86, at + 28, WIDE - 110, 22), "Войди в LOVI ID на другом, и он появится здесь", 13, T["mu"])

    def ask(self, p, d, c):
        box, act = self.field(), self.action()
        hot = bool(self.mode or self.input.text())
        p.save()
        if not d.me and not d.control:
            p.setOpacity(.45)
        p.setPen(QPen(c if hot else QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 30, 30)
        art.sign(p, "pen" if self.mode == "name" else "ai", QRectF(box.x() + 22, box.center().y() - 10, 20, 20), c, 1.9)
        if self.mode in catalog.GIVE:
            item, wide = catalog.GIVE[self.mode], self.chip()
            chip = QRectF(box.x() + 50, box.center().y() - 17, wide, 34)
            p.setPen(Qt.NoPen)
            p.setBrush(draw.faded(c, .2))
            p.drawRoundedRect(chip, 17, 17)
            art.sign(p, item.icon, QRectF(chip.x() + 12, chip.center().y() - 8, 16, 16), T["fg"], 2.1)
            draw.words(p, chip.adjusted(34, 0, 0, 0), item.title, 12, T["fg"], 700)
        if act:
            wide = self.widest(act[0], 13, 700) + 48
            spot = QRectF(box.right() - 9 - wide, box.center().y() - 21, wide, 42)
            k = self.spot(p, spot, "paste" if act[0] == "Вставить" else "send")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c).lighter(100 + round(8 * k)))
            p.drawRoundedRect(spot, 21, 21)
            draw.words(p, spot.adjusted(14, 0, 0, 0), act[0], 13, draw.ink(c), 700)
            art.sign(p, "clip" if act[0] == "Вставить" else "up", QRectF(spot.right() - 30, spot.center().y() - 8.5, 17, 17), draw.ink(c), 2.1)
            if act[1]:
                wide = self.widest(act[1], 13, 700) + 44
                spot = QRectF(spot.x() - 6 - wide, spot.y(), wide, 42)
                self.spot(p, spot, "file", "Файл останется здесь, уйдёт только magnet")
                p.setBrush(fill())
                p.drawRoundedRect(spot, 21, 21)
                art.sign(p, "magnet", QRectF(spot.x() + 13, spot.center().y() - 8.5, 17, 17), T["fg"], 2)
                draw.words(p, spot.adjusted(36, 0, 0, 0), act[1], 13, T["fg"], 700)
        p.restore()

    def told(self, p, d):
        gone = time.monotonic() - self.toast_at
        if not self.toast or gone > 3.4:
            return
        wide = min(760.0, self.widest(self.toast, 13, 600) + 36)
        p.save()
        p.setOpacity(min(1.0, gone / .2, (3.4 - gone) / .3) if not reduced_motion() else 1.0)
        box = QRectF(W / 2 - wide / 2, (640 if not d.me or self.mode else 700), wide, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(box, 19, 19)
        draw.words(p, box.adjusted(14, 0, -14, 0), self.toast, 13, T["bg"], 600, align=Qt.AlignCenter)
        p.restore()

    def fly(self, p, c):
        """Поручение улетает на экран того компьютера."""
        if self.flying is None:
            return
        icon, at = self.flying
        t = (time.monotonic() - at) / .75
        if t >= 1 or reduced_motion():
            self.flying = None
            return
        k = t * t * (3 - 2 * t)
        x, y = 590 + (306 - 590) * k, 700 - (700 - 230) * k - 60 * (1 - (2 * k - 1) ** 2)
        size = 46 * (1.1 - .75 * k)
        p.setOpacity(min(1.0, t * 5, (1 - t) * 4))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(x, y), size / 2, size / 2)
        art.sign(p, icon, QRectF(x - size * .24, y - size * .24, size * .48, size * .48), draw.ink(c), 2.2)
        p.setOpacity(1)

    # --- мышь и клавиши --------------------------------------------------------------
    def hit(self, point):
        k, o = self.scale(), self.origin()
        inner = QPointF((point.x() - o.x()) / k, (point.y() - o.y()) / k)
        for box, key, arg, tip in self.hits:
            if box.contains(point if key == "back" else inner):
                return key, arg, tip
        return None

    def mouseMoveEvent(self, event):
        found = self.hit(event.position())
        over = found[:2] if found else None
        if over != self.over:
            self.over = over
            if over:
                self.warm.setdefault(over, 0.0)
            self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
            QToolTip.showText(event.globalPosition().toPoint(), found[2], self) if found and found[2] else QToolTip.hideText()

    def leaveEvent(self, _):
        self.over = None

    def mousePressEvent(self, event):
        found = self.hit(event.position())
        if found and found[0] == "off" and event.button() == Qt.LeftButton:
            self.pressed = time.monotonic()

    def mouseReleaseEvent(self, event):
        held, self.pressed = self.pressed, 0.0
        found = self.hit(event.position())
        if not found or event.button() != Qt.LeftButton:
            return
        key, arg, _ = found
        if key == "off":
            return self.say("Подержи кнопку, чтобы не выключить случайно") if held else None
        self.act(key, arg)

    def act(self, key, arg=None):
        if key == "back":
            self.tuck()
        elif key == "go":
            self.open(arg)
        elif key == "name":
            self.mode = "name"
            self.input.setText(self.service.name())
            self.place()
            self.input.setFocus()
            self.input.selectAll()
        elif key == "allow":
            self.service.allow(not self.service.control)
        elif key == "mode":
            self.mode = "" if self.mode == arg else arg
            self.place()
            self.input.setFocus()
        elif key == "times":
            self.times = not self.times
        elif key == "paste":
            self.input.setText(QGuiApplication.clipboard().text().strip()[:catalog.LIMIT])
            self.place()
            self.input.setFocus()
        elif key == "file":
            path, _ = QFileDialog.getOpenFileName(self, "Торрент-файл", "", "Торрент (*.torrent)")
            if path:
                self.torrent(path)
        elif key == "send":
            self.send()
        elif key in ("remove", "rouse"):
            try:
                getattr(self.service, key)(self.ident)
            except catalog.Wrong as problem:
                self.say(str(problem))
        else:
            self.times = False
            if key == "hk":
                self.flash[arg] = time.monotonic()
            self.give(key, arg)
        self.update()

    def give(self, key, value=None):
        try:
            self.service.give(self.ident, key, value)
            return True
        except catalog.Wrong as problem:
            self.say(str(problem)[:1].upper() + str(problem)[1:])
            return False

    def send(self):
        typed = self.input.text().strip()
        if self.mode == "name":
            self.service.rename(typed)
            self.rest()
            return self.place()
        if not typed:
            return
        kind, key, value, _ = ("give", self.mode, typed, "") if self.mode else catalog.guess(typed)
        if self.give(key, value):
            if kind == "give":
                self.flying = catalog.GIVE[key].icon, time.monotonic()
            self.rest()
            self.place()

    def torrent(self, path):
        """Файл превращается в magnet здесь, на сторону уходит одна строка."""
        try:
            line = catalog.magnet(path)
        except catalog.Wrong as problem:
            return self.say(str(problem))
        self.mode = "tor"
        self.input.setText(line)
        self.input.setCursorPosition(0)
        self.place()
        self.input.setFocus()

    def dragEnterEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()]
        d = self.device
        if d and not d.me and (any(catalog.is_torrent(x) for x in paths) or event.mimeData().hasText() and not paths):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()]
        found = next((x for x in paths if catalog.is_torrent(x)), "")
        if found:
            self.torrent(found)
        else:
            self.input.setText(event.mimeData().text().strip()[:catalog.LIMIT])
            self.place()
        event.acceptProposedAction()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.mode or self.input.text() or self.times:
                self.rest()
                self.place()
                self.update()
            else:
                self.tuck()
        else:
            super().keyPressEvent(event)
