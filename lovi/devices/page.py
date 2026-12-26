"""Экран «Удалённое управление»: одна ровная колонка про выбранный компьютер."""
import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget
from shiboken6 import isValid

from .. import haze, pace
from .. import tips as captions
from .. import widgets
from ..hotkey import art
from ..prefs.kit import glass_switch
from ..studio import face
from ..voiceparts import cool, fill
from ..widgets import T, reduced_motion
from . import catalog, draw

W, H = 1180, 780                 # поле макета: под окно масштабируется целиком
TIMES = (15, 30, 60, 120)
MADE = {"vid": "Скачано", "snd": "Скачано", "tor": "Скачано", "min": "Минус готов", "txt": "Расшифровано", "web": "Открыто", "buf": "Лежит в буфере", "msg": "Показана"}
SIGNS = {"off": "power", "pin": "lock", "set": "clock", "after": "flag", "stop": "x", "rouse": "sun", "remove": "bin"}
GUARDED = {"pin", "mode", "times", "sleep", "lock", "mute", "set", "after", "stop", "update", "hk", "drop", "paste", "file", "send", "rouse"}      # всё это после PIN
X, WIDE, ROW = 220, 740, 58       # колонка по центру, строка дела


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def clock(seconds):
    if seconds >= 60:
        return catalog.span(max(1, -int(-seconds // 60)))
    return f"0:{max(0, int(seconds + .99)):02d}"


def day(stamp):
    """«сегодня в 13:40», «вчера в 21:08», «12.12.2026»."""
    now, then = time.localtime(), time.localtime(stamp)
    if time.time() - stamp < 90:
        return "только что"
    at = time.strftime("%H:%M", then)
    days = (time.mktime((*now[:3], 12, 0, 0, 0, 0, -1)) - time.mktime((*then[:3], 12, 0, 0, 0, 0, -1))) / 86400
    return f"сегодня в {at}" if days < .5 else f"вчера в {at}" if days < 1.5 else time.strftime("%d.%m.%Y", then)


def ago(stamp):
    """Когда был на связи."""
    return "Был " + day(stamp) if stamp else "Ещё не был на связи"


class DevicesPage(QWidget):
    takes_keys = True               # клавиши наши, а не чата
    closed = Signal()
    turned = Signal(str)            # какой компьютер открыт; пусто — ни один

    def __init__(self, host, service):
        super().__init__(host)
        self.host, self.service = host, service
        self.ident, self.mode, self.times = "", "", False
        self.hits, self.over, self.warm = [], None, {}
        self.came = 0.0
        self.pressed, self.toast, self.toast_at = 0.0, "", 0.0
        self.flash, self.plans, self.hist, self.card_ = {}, False, False, None
        self.motion, self.rows, self.fresh, self.last = {}, {}, True, 0.0
        self.was, self.praise = None, 0.0                   # перезапуск после обновления
        self.told_now, self.told_old, self.told_at = None, None, 0.0
        self.cap_sign, self.cap_at = None, 0.0
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setAccessibleName("Удалённое управление")
        self.input = QLineEdit(self)
        self.input.setFrame(False)
        self.input.setMaxLength(catalog.LIMIT)
        self.input.setAccessibleName("Поручение")
        self.input.returnPressed.connect(self.send)
        self.input.textChanged.connect(lambda _: self.update())
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        pace.steady(self.beat)
        self.beat.timeout.connect(self.step)
        service.changed.connect(self.refresh)
        service.told.connect(self.say)
        self.hide()

    # --- открыть и закрыть ----------------------------------------------------------
    @property
    def device(self):
        return self.service.devices.get(self.ident)

    def open(self, ident):
        if ident not in self.service.devices:
            return
        if self.isHidden():
            self.motion.clear()
        self.ident, self.came = ident, time.monotonic()
        self.rows, self.fresh, self.told_now, self.told_old, self.praise = {}, True, None, None, 0.0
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
        self.hist = False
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
        now = time.monotonic()
        dt, self.last = min(.1, now - self.last), now
        moving = self.flow(dt) | self.roll(dt)
        for key in list(self.warm):
            want = 1.0 if self.over == key else 0.0
            self.warm[key] += (want - self.warm[key]) * .3
            if not want and self.warm[key] < .01:
                del self.warm[key]
        if self.pressed and time.monotonic() - self.pressed > .8:
            self.pressed = 0.0
            self.give("off")
        lively = moving or self.warm or self.pressed or d.jobs or now - self.came < .5 or now - self.told_at < .5 or now - self.cap_at < .5 or now - self.toast_at < 3.6 or any(now - at < 1.2 for at in self.flash.values())
        self.beat.setInterval(16 if lively else 200)        # всё стоит — не жжём процессор
        self.update()

    # --- разметка -------------------------------------------------------------------
    def scale(self):
        return max(.5, min(self.width() / (WIDE + 70), self.height() / H, 1.2))

    def origin(self):
        k = self.scale()
        return QPointF((self.width() - W * k) / 2, max(0.0, (self.height() - H * k) / 2))

    def real(self, box):
        k, o = self.scale(), self.origin()
        return QRect(round(o.x() + box.x() * k), round(o.y() + box.y() * k), round(box.width() * k), round(box.height() * k))

    def field(self):
        return QRectF(X, 702, WIDE, 52)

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
        spot = self.real(QRectF(left, box.y() + 6, box.right() - tail - left, 40))
        if spot != self.input.geometry():
            self.input.setGeometry(spot)
        name = self.mode in catalog.GIVE
        self.input.setPlaceholderText("Как назвать этот компьютер" if self.mode == "name" else catalog.GIVE[self.mode].hint if name else
                                      "Ссылка, magnet или словами: «выключись через час»")
        self.input.setFont(face(max(9, round(15 * self.scale())), 500))
        self.input.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {T['fg']}; selection-background-color: {T['ac']}; }}")

    def resizeEvent(self, _):
        self.place()

    def spot(self, p, box, key, tip="", arg=None):
        """Место, по которому можно щёлкнуть. Возвращает, насколько оно под курсором."""
        self.hits.append((QRectF(box), key, arg, tip))
        return self.warm.get((key, arg), 0.0)

    # --- плавность: каждое число едет к своему месту, ничего не прыгает ----------------
    def glide(self, key, goal, start=None):
        """Число, которое плавно догоняет goal. start — откуда начать, если его ещё не было."""
        if key not in self.motion:
            self.motion[key] = [goal if start is None else start, goal]
        self.motion[key][1] = goal
        return self.motion[key][0]

    def flow(self, dt):
        """Шаг движения. True — ещё едет."""
        still, moving = reduced_motion(), False
        k = 1.0 if still else 1 - math.exp(-dt * 11)
        for pair in self.motion.values():
            gap = pair[1] - pair[0]
            if abs(gap) < .002:
                pair[0] = pair[1]
            else:
                pair[0] += gap * k
                moving = True
        return moving

    def lines(self, d):
        """Строки плашки: идущие дела, под ними готовые, которые ещё не убрали; в «Истории» — всё сделанное.
        Новые раздвигают плашку, лишние тают. Дело, став готовым, остаётся той же строкой."""
        now, want = time.monotonic(), {}
        if self.hist:
            want = {row["id"]: (None, row) for row in d.past[:5]}
        else:
            want = {job.key: (job, None) for job in d.jobs}
            for row in self.service.fresh_past(d):
                if row["id"] not in want and len(want) < 3:
                    want[row["id"]] = (None, row)
        for key, (job, past) in want.items():
            if key not in self.rows:
                self.rows[key] = {"key": key, "job": job, "past": past, "open": 1.0 if self.fresh else 0.0, "share": job.share() if job else 1.0}
            row = self.rows[key]
            row.update(end=0.0, good=False, past=past)
            if job:
                row["job"] = job
        for key, row in self.rows.items():
            if key not in want and not row["end"]:
                row["end"], row["good"] = now, bool(row["job"]) and not row["past"] and key in d.finished
        self.fresh = False
        order = {key: n for n, key in enumerate(want)}
        found = sorted(self.rows.values(), key=lambda row: order.get(row["key"], row.get("seat", 99) + .5))
        for n, row in enumerate(found):
            row["seat"] = n
        return found

    def roll(self, dt):
        moving, now = False, time.monotonic()
        k = 1.0 if reduced_motion() else 1 - math.exp(-dt * 11)
        for key, row in list(self.rows.items()):
            hold = .9 if row["good"] else 0.0
            goal = 0.0 if row["end"] and now - row["end"] > hold else 1.0
            share = row["job"].share() if row["job"] and not row["past"] and not row["good"] else 1.0
            row["share"] += (share - row["share"]) * k
            row["told"] = row.get("told", float(bool(row["past"]))) + (float(bool(row["past"])) - row.get("told", float(bool(row["past"])))) * k
            row["open"] += (goal - row["open"]) * k
            if abs(goal - row["open"]) > .004:
                moving = True
            else:
                row["open"] = goal
                if not goal:
                    del self.rows[key]
        return moving

    # --- обновление LOVI на том компьютере ---------------------------------------------
    def renewal(self, d):
        """Что писать на кнопке: (этап, значок, слова, доля) или None."""
        now = time.monotonic()
        if d.returning() or d.stage == "install":
            self.was = (d.id, d.version)
            return "install", "clock", "Перезапускаю", 0.0
        if self.was and self.was[0] == d.id and d.on and d.version != self.was[1]:
            self.was, self.praise = None, now + 2.6
        if now < self.praise:
            return "ok", "ok", f"Версия {d.version}", 0.0
        if d.me or not d.on or not d.fresh:
            return None
        if d.stage == "load":
            return "load", "down", "Скачиваю", d.stage_share
        if d.stage == "wait":
            return "wait", "clock", "Жду конца дел", 0.0
        return ("offer", "down", f"Обновить до {d.fresh}", 0.0) if d.control else None

    def renew_button(self, p, d, c, x, y):
        told = self.renewal(d)
        seen = self.glide("renew", float(told is not None))
        if told and (self.told_now is None or told[0] != self.told_now[0]):
            self.told_old, self.told_now, self.told_at = self.told_now, told, time.monotonic()
        elif told:
            self.told_now = told
        if seen < .02 or self.told_now is None:
            if not told:
                self.told_now = None
            return
        stage, icon, line, share = self.told_now
        gone = 1.0 if reduced_motion() or self.told_old is None else (time.monotonic() - self.told_at) / .34
        if gone < .5:                                       # старые слова уходят, потом проступают новые
            stage, icon, line, share = self.told_old
        fade = 1.0 if gone >= 1 else abs(gone * 2 - 1)
        real = self.told_now
        wide = self.glide("renew wide", self.widest(real[2], 11.5, 700) + 44 + (38 if real[0] == "load" else 0))
        box = QRectF(x, y, wide, 27)
        k = self.spot(p, box, "update", "Скачает сейчас, поставит, когда закончатся дела") if real[0] == "offer" else 0.0
        tone = QColor(T["ok"]) if real[0] == "ok" else c
        p.save()
        p.setOpacity(p.opacity() * seen)
        p.setPen(QPen(draw.faded(tone, .62), 1.5))
        p.setBrush(draw.faded(tone, .14 * k))
        p.drawRoundedRect(box, 13.5, 13.5)
        fill_ = self.glide("renew fill", real[3])
        light = self.glide("renew light", float(real[0] == "load"))
        if light > .01:
            p.save()
            shape = QPainterPath()
            shape.addRoundedRect(box.adjusted(.7, .7, -.7, -.7), 13, 13)
            p.setClipPath(shape, Qt.IntersectClip)
            p.fillRect(QRectF(box.x(), box.y(), box.width() * fill_, box.height()), draw.faded(c, .26 * light))
            p.restore()
        p.setOpacity(p.opacity() * fade)
        shade = tone if stage == "ok" else QColor(T["fg"])
        art.sign(p, icon, QRectF(box.x() + 10, box.center().y() - 7, 14, 14), shade, 2.2)
        draw.words(p, QRectF(box.x() + 30, box.y(), box.width() - 34, 27), line, 11.5, shade, 700)
        if stage == "load":
            draw.words(p, QRectF(box.right() - 48, box.y(), 36, 27), f"{int(self.motion['renew fill'][0] * 100)}%", 11.5, shade, 700, align=Qt.AlignRight | Qt.AlignVCenter)
        p.restore()

    # --- рисуем -------------------------------------------------------------------------
    def card(self, p, box):
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 24, 24)

    def label(self, p, y, line):
        draw.words(p, QRectF(X + 4, y, 500, 18), line, 12, T["mu"])

    def badge(self, p, x, y, icon, colour=None, ground=None):
        p.setPen(Qt.NoPen)
        p.setBrush(ground or fill())
        p.drawRoundedRect(QRectF(x, y, 34, 34), 11, 11)
        art.sign(p, icon, QRectF(x + 8, y + 8, 18, 18), colour or T["fg"], 2)

    def paintEvent(self, _):
        d = self.device
        if d is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        c = QColor(T["ac"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        r = widgets.WINDOW["radius"]
        p.drawRoundedRect(self.rect(), r, r)
        self.hits = []
        # «Домой» стоит в углу окна, а не макета
        back = QRectF(16, 10, 38 + 20 + self.widest("Домой", 13, 700), 34)
        k = self.warm.get(("back", None), 0.0)
        self.hits.append((back, "back", None, "Esc"))
        p.setBrush(cool())
        p.drawRoundedRect(back, 17, 17)
        p.setBrush(draw.faded(T["fg"], .06 * k))
        p.drawRoundedRect(back, 17, 17)
        art.sign(p, "back", QRectF(back.x() + 13, 18, 18, 18), T["fg"], 2)
        draw.words(p, QRectF(back.x() + 38, 10, 80, 34), "Домой", 13, T["fg"], 700)
        p.translate(self.origin())
        p.scale(self.scale(), self.scale())
        came = 1.0 if reduced_motion() else ease((time.monotonic() - self.came) / .32)
        self.head(p, d, c, came)
        p.setOpacity(came)
        if d.me:
            self.mine(p, d, c)
        else:
            self.tasks(p, d, c)
        p.setOpacity(1)
        if not d.me or self.mode == "name":
            self.ask(p, d, c)
        self.told(p, d)

    def head(self, p, d, c, came):
        """Иллюстрация, имя, статус, питание."""
        p.setOpacity(came)
        screen = draw.computer(p, X - 8, 64, d.kind, d.on)
        self.screen(p, d, screen)
        told = self.renewal(d)
        y = self.glide("name", 74 if told else 94)
        x = X + 168
        draw.words(p, QRectF(x - 1, y, 224 if not d.me else 420, 38), d.name, 30, T["fg"], 800, True)
        draw.words(p, QRectF(x, y + 38, 230 if not d.me else 420, 20), self.status(d), 14, T["mu"], 500)
        if d.me:
            wide = min(420.0, QFontMetricsF(face(30, 800, True)).horizontalAdvance(d.name))
            box = QRectF(x + wide + 8, y + 5, 30, 30)
            k = self.spot(p, box, "name", "Переименовать")
            art.sign(p, "pen", box.adjusted(6, 6, -6, -6), draw.faded(T["fg"], .5 + .5 * k), 2)
        self.renew_button(p, d, c, x, y + 71)
        self.capsule(p, d, c)

    def screen(self, p, d, box):
        """Экранчик: столбики хода, луна, замок или отсчёт."""
        middle, floor, ink_ = box.center().x(), box.bottom() - 16, QColor(T["fg"])
        if not d.on:
            icon = "clock" if d.returning() else "moon" if d.sleep else "power"
            return art.sign(p, icon, QRectF(middle - 15, box.center().y() - 15, 30, 30), draw.faded(ink_, .85), 1.9)
        if d.bye:
            return draw.words(p, box, clock(d.left()), 21, T["fg"], 800, True, Qt.AlignCenter)
        work = self.glide("work", float(bool(d.jobs)))
        t = 0.0 if reduced_motion() else time.monotonic()
        p.setPen(Qt.NoPen)
        for n in range(7):
            on = d.jobs and n / 7 < d.share() + .08
            rest = (6, 8, 13, 19, 13, 8, 6)[n]
            busy = 10 + 22 * abs(math.sin(t * 1.9 + n * .8)) if on else 6
            high = self.glide(("bar", n), rest + (busy - rest) * work)
            shade = self.glide(("lit", n), (.88 if on else .3) if d.jobs else .4 if 0 < n < 6 else 0.0)
            p.setBrush(draw.faded(ink_, shade))
            p.drawRoundedRect(QRectF(middle - 35 + n * 10 + 2, floor - high, 6, high), 3, 3)

    def status(self, d):
        if d.returning():
            return "Сейчас вернётся"
        if not d.on:
            return "Спит" if d.sleep else ago(d.seen)
        if d.bye:
            return "Выключится через " + clock(d.left())
        if d.jobs:
            return "Доделает и выключится" if d.after else "Работает"
        return "Ты сейчас здесь" if d.me else "Свободен"

    def capsule(self, p, d, c):
        """Питание: одна подложка на всё, меняет ширину плавно."""
        if d.me or d.returning():
            return
        if not d.on:
            items = [("rouse", "Разбудить", None)] if d.sleep and d.mac else []
            items.append(("remove", "Убрать из списка", None))
        elif not d.control:
            return
        elif not self.service.unlocked():
            items = [("pin", "Управлять", None)]
        elif d.bye:
            items = [("stop", "Не выключать", None)]
        elif self.times:
            items = [("", "clock", None)] + [("set", catalog.span(m), m) for m in TIMES] + [("after", "Отменить" if d.after else "После дел", not d.after), ("times", "x", None)]
        else:
            items = [("times", "clock", None), ("sleep", "moon", None), ("lock", "lock", None), ("mute", "mute" if d.mute else "vol", None), ("off", "Выключить", None)]
        tips = {"times": "Закрыть" if self.times else "Таймер выключения", "sleep": "Усыпить", "lock": "Заблокировать", "mute": "Вернуть звук" if d.mute else "Без звука", "off": "Держи, чтобы выключить"}
        size = [36 if not key else 44 if word in art.PATHS else self.widest(word, 13, 700) + (22 if key == "set" else 44 if key == "after" else 54) for key, word, _ in items]
        sign_, now = tuple(i[0] for i in items), time.monotonic()
        if sign_ != self.cap_sign:
            self.cap_sign, self.cap_at = sign_, now
        whole = self.glide("cap", sum(size) + 8 + (10 if items[-1][0] == "off" else 0))
        right, top = X + WIDE, 100
        box = QRectF(right - whole, top, whole, 48)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(box, 24, 24)
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(box, 24, 24)
        p.setClipPath(shape, Qt.IntersectClip)
        p.setOpacity(p.opacity() * (1.0 if reduced_motion() else ease((now - self.cap_at - .08) / .24)))
        x = box.x() + 4
        for (key, word, arg), w in zip(items, size):
            if key == "off":
                p.setPen(QPen(QColor(T["line"]), 1.5))
                p.drawLine(QPointF(x + 5, top + 15), QPointF(x + 5, top + 33))
                p.setPen(Qt.NoPen)
                x += 10
            spot = QRectF(x, top + 4, w, 40)
            k = self.spot(p, spot, key, tips.get(key, ""), arg) if key else 0.0
            main = key in ("stop", "rouse")
            p.setPen(Qt.NoPen)
            p.setBrush(c if main else QColor(T["card"]) if key in ("off", "pin") else draw.faded(T["fg"], .09 * k))
            p.drawRoundedRect(spot, 20, 20)
            if key == "off" and self.pressed:
                p.save()
                p.setClipRect(QRectF(spot.x(), spot.y(), spot.width() * min(1.0, (now - self.pressed) / .8), spot.height()), Qt.IntersectClip)
                p.setBrush(c)
                p.drawRoundedRect(spot, 20, 20)
                p.restore()
            if key == "set":
                draw.words(p, spot, word, 13, T["fg"], 700, align=Qt.AlignCenter)
                x += w
                continue
            lit = (key == "times" and d.after and not self.times) or (key == "mute" and d.mute)
            shade = QColor(T["on"]) if main else c if lit else QColor(T["fg"] if key else T["mu"])
            if word in art.PATHS:
                art.sign(p, word, QRectF(spot.center().x() - 9.5, spot.center().y() - 9.5, 19, 19), shade, 2)
            else:
                draw.tagged(p, spot, SIGNS[key], word, 13, shade)
            x += w
        p.restore()

    def tasks(self, p, d, c):
        """Дела, поручения, свёрнутые сценарии."""
        rows, own = self.lines(d), p.opacity()
        shown = [row for row in rows if row["open"] > .003][:8] if self.hist or any(row["end"] for row in rows) else rows[:3]
        more = len(d.jobs) - 3
        self.label(p, 206, "Дела" + (f" · ещё {more}" if more > 0 and not self.hist else ""))
        if d.past or self.hist:
            turn = self.glide("hist", float(self.hist))
            wide = self.widest("История", 12, 600) + 22
            spot = QRectF(X + WIDE - 4 - wide, 203, wide, 24)
            shade = draw.faded(T["fg"], .55 + .45 * max(turn, self.spot(p, spot, "hist")))
            draw.words(p, spot, "История", 12, shade)
            self.arrow(p, spot, turn, shade)
        tall = sum(row["open"] for row in shown) * ROW
        empty = max(0.0, 1 - sum(row["open"] for row in shown))
        high = 11 + max(ROW, tall)
        box = QRectF(X, 228, WIDE, high)
        self.card(p, box)
        p.save()
        p.setClipRect(box.adjusted(0, 2, 0, -2), Qt.IntersectClip)
        y = 228 + 5.5
        for n, row in enumerate(shown):
            p.setOpacity(own * max(0.0, min(1.0, row["open"] * 1.8 - .8)))
            if n:
                p.setPen(QPen(draw.faded(T["line"], .8), 1.5))
                p.drawLine(QPointF(X + 20, y), QPointF(X + WIDE - 20, y))
            self.line(p, d, c, row, y)
            y += row["open"] * ROW
        if empty > .01:
            p.setOpacity(own * empty)
            self.badge(p, X + 20, 228 + 5.5 + 12, "clock" if d.control or not d.on else "lock")
            draw.words(p, QRectF(X + 68, 228, WIDE - 90, high), "Пока пусто" if self.hist else "Сейчас ничего не делает" if d.control else "Только статус: на этом компьютере управление выключено", 12, T["mu"], 500)
        p.restore()
        y = 228 + high + 17
        self.label(p, y - 5, "Поручить")
        y += 17
        self.card(p, QRectF(X, y, WIDE, 107))
        p.setOpacity(own * self.glide("control", .42 if not d.control else 1.0 if self.service.unlocked() else .55))
        wide = (WIDE - 16 - 28) / 8
        for n, item in enumerate(catalog.GIVE.values()):
            box = QRectF(X + 8 + n * (wide + 4), y + 9, wide, 89)
            k = self.spot(p, box, "mode", item.hint, item.key) if d.control else 0.0
            on = self.glide(("mode", item.key), float(self.mode == item.key))
            p.setPen(Qt.NoPen)
            p.setBrush(draw.faded(T["fg"], .05 * k * (1 - on)))
            p.drawRoundedRect(box, 18, 18)
            p.setBrush(draw.faded(c, .17 * on))
            p.drawRoundedRect(box, 18, 18)
            draw.lens(p, box.center().x() - 20, box.y() + 12, item.icon, 0.0 if reduced_motion() else k)
            draw.words(p, QRectF(box.x(), box.y() + 61, wide, 18), item.title, 12, T["fg"], align=Qt.AlignCenter)
        p.setOpacity(own)
        y += 107 + 13
        plans = d.plans[:3] if d.control else []
        away = self.glide("no plans", float(self.hist))      # раскрытой истории нужно место
        if not plans or away > .98:
            return
        own *= 1 - away
        p.setOpacity(own)
        turn = self.glide("plans", float(self.plans))
        spot = QRectF(X + 4, y, self.widest("Сценарии HotKey", 12, 600) + 22, 24)
        k = self.spot(p, spot, "plans", "")
        shade = draw.faded(T["fg"], .55 + .45 * max(k, turn))
        draw.words(p, spot, "Сценарии HotKey", 12, shade)
        self.arrow(p, spot, turn, shade)
        if turn < .01:
            return
        p.setOpacity(own * turn)
        wide = (WIDE - 8 * (len(plans) - 1)) / len(plans)
        for n, (ident, name) in enumerate(plans):
            box = QRectF(X + n * (wide + 8), y + 30 - 6 * (1 - turn), wide, 50)
            k = self.spot(p, box, "hk", "Запустить", ident) if turn > .6 else 0.0
            p.setPen(QPen(QColor(T["line"]), 1.5))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 19, 19)
            lit = max(0.0, 1 - (time.monotonic() - self.flash.get(ident, -9)) / 1.1)
            p.setPen(Qt.NoPen)
            p.setBrush(draw.faded(c, .30 * lit) if lit else draw.faded(T["fg"], .05 * k))
            p.drawRoundedRect(box, 19, 19)
            art.sign(p, "bolt", QRectF(box.x() + 15, box.center().y() - 8.5, 17, 17), c, 2)
            draw.words(p, box.adjusted(41, 0, -10, 0), name, 12, T["fg"], 700)
        p.setOpacity(own)

    def arrow(self, p, spot, turn, shade):
        p.save()
        p.translate(spot.right() - 9, spot.center().y())
        p.rotate(180 * turn)
        art.sign(p, "fold", QRectF(-8, -8, 16, 16), shade, 2.2)
        p.restore()

    def line(self, p, d, c, row, y):
        """Одно дело: значок, название, полоса и проценты; у готового вместо них — чем кончилось и когда."""
        job, past, own = row["job"], row["past"], p.opacity()
        told = row.get("told", 0.0)
        fine = bool(row["end"] and row["good"]) or bool(past and past["ok"])
        failed = bool(past and not past["ok"])
        tone = QColor(T["ok"]) if fine else QColor(T["bad"]) if failed else c
        icon = "ok" if fine else "x" if failed else draw.glyph(job.kind) if job else "ok"
        self.badge(p, X + 20, y + 12, icon, tone if fine or failed else None, draw.faded(tone, .18) if fine or failed else None)
        draw.words(p, QRectF(X + 68, y + 11, WIDE - 190, 20), past["f"] if past else job.title, 13, T["fg"], 700)
        if told < .98:
            p.setOpacity(own * (1 - told))
            track = QRectF(X + 68, y + 38, WIDE - 190, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(tone)
            p.drawRoundedRect(QRectF(track.x(), track.y(), max(4.0, track.width() * row["share"]), 4), 2, 2)
            draw.words(p, QRectF(X + WIDE - 112, y, 52, ROW), f"{int(row['share'] * 100 + .001)}%" if d.on else "ждёт", 13, T["fg"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
        if past:
            p.setOpacity(own * told)
            draw.words(p, QRectF(X + 68, y + 30, WIDE - 150, 18), (MADE.get(past["k"], "Готово") if past["ok"] else past["why"] or "Не вышло") + " · " + day(past["at"]), 12, T["mu"], 500)
        p.setOpacity(own)
        if row["end"] or past and self.hist or not past and not d.control:
            return
        box = QRectF(X + WIDE - 48, y + 15, 28, 28)
        k = self.spot(p, box, "seen" if past else "drop", "Убрать" if past else "Отменить", row["key"])
        p.setPen(Qt.NoPen)
        p.setBrush(draw.faded(T["fg"], .08 * k))
        p.drawEllipse(box)
        art.sign(p, "x", box.adjusted(7.5, 7.5, -7.5, -7.5), draw.faded(T["fg"], .5 + .5 * k), 2.4)

    def mine(self, p, d, c):
        """Экран компьютера, за которым сидят: разрешение и остальные."""
        others = [x for x in self.service.order() if not x.me][:6]
        self.card(p, QRectF(X, 212, WIDE, 11 + ROW * (1 + max(1, len(others)))))
        y = 217.5
        box = QRectF(X + 8, y + 3, WIDE - 16, ROW - 6)
        self.spot(p, box, "allow", "")
        self.badge(p, X + 20, y + 12, "lock")
        draw.words(p, QRectF(X + 68, y + 10, 480, 20), "Этим компьютером можно управлять", 13, T["fg"], 700)
        draw.words(p, QRectF(X + 68, y + 30, 540, 18), "После PIN-кода. Выключишь, и другие увидят только статус", 12, T["mu"], 500)
        glass_switch(p, QRectF(X + WIDE - 68, y + 15, 48, 28), self.glide("allow", float(self.service.allowed)))
        for x in others:
            y += ROW
            p.setPen(QPen(draw.faded(T["line"], .8), 1.5))
            p.drawLine(QPointF(X + 20, y), QPointF(X + WIDE - 20, y))
            box = QRectF(X + 8, y + 3, WIDE - 16, ROW - 6)
            k = self.spot(p, box, "go", "", x.id)
            p.setPen(Qt.NoPen)
            p.setBrush(draw.faded(T["fg"], .05 * k))
            p.drawRoundedRect(box, 17, 17)
            self.badge(p, X + 20, y + 12, x.kind)
            draw.words(p, QRectF(X + 68, y + 10, 480, 20), x.name, 13, T["fg"], 700)
            draw.words(p, QRectF(X + 68, y + 30, 540, 18), self.status(x), 12, T["mu"], 500)
        if not others:
            y += ROW
            p.setPen(QPen(draw.faded(T["line"], .8), 1.5))
            p.drawLine(QPointF(X + 20, y), QPointF(X + WIDE - 20, y))
            self.badge(p, X + 20, y + 12, "lap")
            draw.words(p, QRectF(X + 68, y + 10, 480, 20), "Пока только этот", 13, T["fg"], 700)
            draw.words(p, QRectF(X + 68, y + 30, 540, 18), "Войди в LOVI ID на другом компьютере, и он появится здесь", 12, T["mu"], 500)

    def ask(self, p, d, c):
        box, act = self.field(), self.action()
        hot = bool(self.mode or self.input.text())
        p.save()
        if not d.me and not d.control:
            p.setOpacity(.45)
        p.setPen(QPen(c if hot else QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 26, 26)
        art.sign(p, "pen" if self.mode == "name" else "ai", QRectF(box.x() + 22, box.center().y() - 10, 20, 20), c, 1.9)
        if self.mode in catalog.GIVE:
            item, wide = catalog.GIVE[self.mode], self.chip()
            chip = QRectF(box.x() + 50, box.center().y() - 16, wide, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(draw.faded(c, .2))
            p.drawRoundedRect(chip, 16, 16)
            art.sign(p, item.icon, QRectF(chip.x() + 12, chip.center().y() - 8, 16, 16), T["fg"], 2.1)
            draw.words(p, chip.adjusted(34, 0, 0, 0), item.title, 12, T["fg"], 700)
        if act:
            wide = self.widest(act[0], 13, 700) + 48
            spot = QRectF(box.right() - 8 - wide, box.center().y() - 18, wide, 36)
            k = self.spot(p, spot, "paste" if act[0] == "Вставить" else "send")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c).lighter(100 + round(7 * k)))
            p.drawRoundedRect(spot, 18, 18)
            draw.words(p, spot.adjusted(14, 0, 0, 0), act[0], 13, T["on"], 700)
            art.sign(p, "clip" if act[0] == "Вставить" else "up", QRectF(spot.right() - 30, spot.center().y() - 8.5, 17, 17), T["on"], 2.1)
            if act[1]:
                wide = self.widest(act[1], 13, 700) + 44
                spot = QRectF(spot.x() - 6 - wide, spot.y(), wide, 36)
                self.spot(p, spot, "file", "Файл останется здесь, уйдёт только magnet")
                p.setBrush(fill())
                p.drawRoundedRect(spot, 18, 18)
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
        box = QRectF(W / 2 - wide / 2, (652 if not d.me or self.mode else 706), wide, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(box, 19, 19)
        draw.words(p, box.adjusted(14, 0, -14, 0), self.toast, 13, T["bg"], 600, align=Qt.AlignCenter)
        p.restore()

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
            captions.show(self, found[2], event.globalPosition().toPoint()) if found and found[2] else captions.hide()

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

    def unlock(self, then=None):
        """Спросить PIN; верный — сделать то, что собирались."""
        from .pin import PinCard
        if self.card_ is not None and isValid(self.card_):
            return
        d = self.device
        self.card_ = PinCard(self.host, self.service, "in", f"Чтобы управлять «{d.name}»")
        self.card_.passed.connect(lambda: (self.setFocus(), then and then(), self.update()))

    def act(self, key, arg=None):
        d = self.device
        if key in GUARDED and d is not None and not d.me and not self.service.unlocked():
            return self.unlock(None if key == "pin" else lambda: self.act(key, arg))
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
            self.service.allow(not self.service.allowed)
        elif key == "mode":
            self.mode = "" if self.mode == arg else arg
            self.place()
            self.input.setFocus()
        elif key == "plans":
            self.plans = not self.plans
        elif key == "hist":
            self.hist, self.plans = not self.hist, False
            if self.hist:                       # заглянул в историю — свежее считается увиденным
                self.service.dismiss([row["id"] for row in self.service.fresh_past(d)])
        elif key == "seen":
            self.service.dismiss([arg])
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
            if key == "remove":
                haze.puff(self, self.real(QRectF(X, 0, WIDE, H)))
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
        except catalog.Locked:
            self.unlock(lambda: self.give(key, value))
            return False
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
        if not self.service.unlocked():
            return self.unlock(self.send)
        _, key, value, _ = ("give", self.mode, typed, "") if self.mode else catalog.guess(typed)
        if self.give(key, value):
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
