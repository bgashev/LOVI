"""Тематические оформления по датам: гирлянда сверху, частицы, сценка у нижнего края и отклик на нажатие.

Сценка лежит ПОД виджетами страницы и ничего не загораживает, гирлянда и частицы — поверх, мышь пропускают.
LOVI_HOLIDAY=ключ — посмотреть любое в любой день; в настройках то же делает кнопка «Примерить»."""
import math
import os
import random
from datetime import date

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF

from .widgets import T

TAU = math.tau
# ключ: (название, (с), (по), приветствие, частицы, гирлянда, сценка). Точные дни идут раньше сезонов.
THEMES = {
    "love": ("14 февраля", (2, 12), (2, 14), "С Днём влюблённых", "heart", "hearts", "love"),
    "women": ("8 Марта", (3, 6), (3, 8), "С 8 Марта", "petal", "mimosa", "tulips"),
    "nauryz": ("Наурыз", (3, 21), (3, 23), "Наурыз құтты болсын", "blossom", "ornament", "yurt"),
    "space": ("12 апреля", (4, 12), (4, 12), "Поехали!", "star", "orbit", "rocket"),
    "may": ("1 Мая", (5, 1), (5, 1), "С праздником весны", "balloon", "flags", "park"),
    "capital": ("День столицы", (7, 6), (7, 6), "С Днём столицы!", "glow", "lights", "city"),
    "school": ("1 сентября", (9, 1), (9, 1), "С Днём знаний", "plane", "flags", "books"),
    "music": ("День музыки", (10, 1), (10, 1), "С Днём музыки!", "note", "staff", "piano"),
    "halloween": ("31 октября", (10, 30), (10, 31), "Бу!", "bat", "web", "pumpkin"),
    "freedom": ("16 декабря", (12, 16), (12, 17), "С Днём независимости", "gold", "ornament", "eagle"),
    "birthday": ("День рождения", None, None, "С днём рождения", "confetti", "flags", "cake"),
    "spring": ("Весна", (4, 1), (5, 31), "Весна пришла", "sakura", "branch", "meadow"),
    "summer": ("Лето", (6, 1), (8, 31), "Жаркого дня", "bubble", "sun", "sea"),
    "autumn": ("Осень", (9, 2), (11, 30), "Уютной осени", "leaf", "vine", "pile"),
}
PALETTE = {"heart": ("#F0456A", "#FF8FA8", "#D92E56"), "petal": ("#FFD23F", "#FF8FB1", "#FFB36B"),
           "blossom": ("#FF9DBA", "#FFC2D4"), "sakura": ("#FFB7CE", "#FF93B4"),
           "balloon": ("#F05A3C", "#2F96E8", "#FFC23D", "#22A884", "#9B6BE8"),
           "leaf": ("#D9622B", "#E89B2C", "#B4441F", "#C9A227"), "note": ("#7A4DE0", "#F0456A", "#2F96E8"),
           "confetti": ("#FF5C39", "#2F96E8", "#FFC23D", "#22A884", "#F0456A"), "bat": ("#5B3B78",),
           "gold": ("#F2B51D",), "glow": ("#F2B51D",), "star": ("#7C8CF8",), "plane": ("#8FA6C4",), "bubble": ("#55BDE8",)}
UP = ("heart", "balloon", "bubble", "note", "gold", "glow")
AUTUMN = PALETTE["leaf"]
NOTES = (261.6, 293.7, 329.6, 349.2, 392.0, 440.0, 493.9, 523.3, 587.3, 659.3, 698.5, 784.0, 880.0, 987.8)

BIRTHDAY = ""          # «ДД.ММ» из настроек
TRY = ""               # примерка из настроек: живёт до выхода из программы
NAME = ""              # как зовут: для поздравления


def today(day=None) -> str:
    """Ключ оформления на сегодня или пустая строка."""
    forced = os.environ.get("LOVI_HOLIDAY") or TRY
    if forced:
        return forced if forced in THEMES else ""
    if os.environ.get("LOVI_SEASON") in ("0", "1"):     # проверка зимнего оформления или всё выключено
        return ""
    day = day or date.today()
    here = (day.month, day.day)
    if BIRTHDAY == f"{day.day:02d}.{day.month:02d}":
        return "birthday"
    for key, (_, start, end, *_rest) in THEMES.items():
        if start and start <= here <= end:
            return key
    return ""


SUBTITLES = {"love": "Кому сегодня отправим тёплое?", "women": "Пусть всё цветёт", "nauryz": "Молодой год, новое начало",
             "space": "День космонавтики. Нажми на пустое место", "may": "Сегодня можно и отдохнуть",
             "capital": "Астана зажигает огни", "school": "Звонок уже был", "music": "Клавиши внизу играют",
             "halloween": "Осторожно, за окном летучие мыши", "freedom": "Тәуелсіздік күні құтты болсын",
             "birthday": "Задуй свечи: нажми на каждую", "spring": "Всё просыпается", "summer": "И лёгкого",
             "autumn": "Поводи мышкой по листьям внизу"}


def subtitle(key) -> str:
    return SUBTITLES.get(key, "")


def greeting(key) -> str:
    return THEMES[key][3] if key in THEMES else ""


def _dark() -> bool:
    return QColor(T["card"]).lightness() < 128


def _dot(p, x, y, r, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawEllipse(QPointF(x, y), r, r)


def _oval(p, x, y, rx, ry, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawEllipse(QPointF(x, y), rx, ry)


def _poly(p, points, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawPolygon(QPolygonF([QPointF(*point) for point in points]))


def _line(p, points, colour, wide=2.0):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(QPolygonF([QPointF(*point) for point in points]))


def _box(p, x, y, w, h, r, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _path(p, path, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawPath(path)


def _heart(p, x, y, r, colour):
    path = QPainterPath(QPointF(x, y + r * .8))
    path.cubicTo(x - r * 1.5, y - r * .2, x - r * .6, y - r * 1.2, x, y - r * .35)
    path.cubicTo(x + r * .6, y - r * 1.2, x + r * 1.5, y - r * .2, x, y + r * .8)
    _path(p, path, colour)


def _flower(p, x, y, r, colour, core="#FFC23D", turn=0.0):
    for i in range(5):
        a = turn + i * TAU / 5
        _dot(p, x + math.cos(a) * r * .62, y + math.sin(a) * r * .62, r * .52, colour)
    _dot(p, x, y, r * .36, core)


def _leaf(p, x, y, r, angle, colour):
    p.save()
    p.translate(x, y)
    p.rotate(math.degrees(angle))
    path = QPainterPath(QPointF(-r, 0))
    path.quadTo(0, -r * .85, r, 0)
    path.quadTo(0, r * .85, -r, 0)
    _path(p, path, colour)
    _line(p, ((-r * 1.25, 0), (r * .6, 0)), QColor(0, 0, 0, 50), 1)
    p.restore()


class Bit:
    """Одна частица: падающая, всплывающая или из фейерверка (тогда живёт недолго)."""

    def __init__(self, kind, wide, high, anywhere=False):
        up = kind in UP
        self.kind = kind
        self.x = random.uniform(0, wide)
        self.y = random.uniform(0, high) if anywhere else high + 30 if up else -30.0
        self.r = random.uniform(5, 11)
        self.v = random.uniform(14, 40)
        self.phase, self.angle = random.uniform(0, TAU), random.uniform(0, TAU)
        self.spin = random.uniform(-1, 1)
        self.colour = random.choice(PALETTE.get(kind, ("#FF5C39",)))
        self.vx = self.vy = 0.0
        self.life = None

    def paint(self, p, t):
        x, y, r, c, k = self.x, self.y, self.r, self.colour, self.kind
        if k == "bat" and _dark():
            c = "#A57BD0"
        if k == "heart":
            _heart(p, x, y, r, c)
        elif k in ("petal", "sakura"):
            _leaf(p, x, y, r * .75, self.angle, c)
        elif k == "blossom":
            _flower(p, x, y, r * .8, c, turn=self.angle)
        elif k == "leaf":
            _leaf(p, x, y, r, self.angle, c)
        elif k == "star":
            _dot(p, x, y, r * .22 * (.5 + abs(math.sin(t * 1.5 + self.phase))), c)
        elif k == "balloon":
            _oval(p, x, y, r * 1.3, r * 1.6, c)
            _dot(p, x - r * .45, y - r * .6, r * .3, QColor(255, 255, 255, 130))
            _line(p, ((x, y + r * 1.6), (x + math.sin(t + self.phase) * 4, y + r * 3)), T["mu"], 1)
        elif k == "bubble":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(c), 1.4))
            p.drawEllipse(QPointF(x, y), r * .7, r * .7)
        elif k in ("gold", "glow"):
            halo = QColor(c)
            halo.setAlpha(45)
            _dot(p, x, y, r * .8, halo)
            _dot(p, x, y, r * .28 * (.6 + abs(math.sin(t * 2 + self.phase))), c)
        elif k == "plane":
            p.save()
            p.translate(x, y)
            p.rotate(math.degrees(.5 + math.sin(t + self.phase) * .25))
            _poly(p, ((r * 1.8, 0), (-r, -r * .9), (-r * .35, 0), (-r, r * .9)), c)
            _line(p, ((r * 1.8, 0), (-r * .35, 0)), T["card"], 1)
            p.restore()
        elif k == "note":
            _dot(p, x, y, r * .5, c)
            _line(p, ((x + r * .45, y), (x + r * .45, y - r * 1.7), (x + r * 1.1, y - r * 1.25)), c, 2)
        elif k == "bat":
            flap = math.sin(t * 9 + self.phase) * r * .8
            _poly(p, ((x, y - 3), (x - r * 1.8, y - flap), (x - r, y + 3), (x - r * .4, y + 1), (x, y + 6),
                      (x + r * .4, y + 1), (x + r, y + 3), (x + r * 1.8, y - flap)), c)
        elif k == "confetti":
            p.save()
            p.translate(x, y)
            p.rotate(math.degrees(self.angle))
            tall = r * .5 * abs(math.cos(t * 3 + self.phase)) + 2
            p.fillRect(QRectF(-r * .5, -tall / 2, r, tall), QColor(c))
            p.restore()


class Show:
    """Состояние оформления на одном экране. Рисуют его два слоя: back() под виджетами и front() поверх."""

    def __init__(self, key):
        self.key = key
        _, _, _, _, self.bit, self.top, self.scene = THEMES[key]
        self.t, self.bits, self.burst, self.blooms = 0.0, [], [], []
        self.candles, self.lift, self.wink, self.keys = [True] * 5, 0.0, 0.0, [0.0] * 14
        self.leaves, self.wide, self.high = [], 0, 0

    # --- ход времени ---
    def step(self, gap, wide, high, mouse=None):
        if (wide, high) != (self.wide, self.high):
            self.wide, self.high = wide, high
            count = {"star": 60, "gold": 30, "glow": 24, "balloon": 7, "bat": 7, "plane": 6, "bubble": 18}.get(self.bit, 22)
            self.bits = [Bit(self.bit, wide, high, True) for _ in range(count)]
            self.leaves = []
            if self.scene == "pile":
                for _ in range(int(wide * .24)):
                    x = random.uniform(0, wide)
                    y = high - random.uniform(0, 6 + 30 * abs(math.sin(x / 130)))
                    self.leaves.append([x, y, random.uniform(7, 12), random.uniform(0, TAU),
                                        random.choice(AUTUMN), 0.0, 0.0])
        self.t += gap
        if self.lift:
            self.lift += 300 * gap
            if self.lift > high:
                self.lift = 0.0
        for i, bit in enumerate(self.bits):
            if bit.kind == "star":
                continue
            if bit.kind == "bat":
                bit.x = (bit.x + bit.v * gap * (2 if bit.spin > 0 else -2) + 30) % (wide + 60) - 30
                bit.y += math.sin(self.t * 2 + bit.phase) * 30 * gap
                continue
            if bit.kind == "plane":
                bit.x += bit.v * gap * 1.8
                bit.y += bit.v * gap * .6
                gone = bit.x > wide + 30 or bit.y > high + 30
            else:
                bit.y += (-1 if bit.kind in UP else 1) * bit.v * gap
                bit.x += math.sin(self.t + bit.phase) * 14 * gap
                bit.angle += bit.spin * gap * 2
                gone = bit.y < -40 if bit.kind in UP else bit.y > high + 30
            if gone:
                self.bits[i] = Bit(self.bit, wide, high)
        for bit in self.burst:
            bit.life -= gap
            bit.x += bit.vx * gap
            bit.y += bit.vy * gap
            bit.angle += gap * 3
            if bit.kind != "note":
                bit.vy += 170 * gap
        self.burst = [bit for bit in self.burst if bit.life > 0]
        self.blooms = [(x, y, age + gap) for x, y, age in self.blooms if age < 2.5]
        self.kick(gap, mouse)

    def kick(self, gap, mouse):
        """Листья разлетаются от мышки и падают обратно."""
        frames = gap * 30
        for leaf in self.leaves:
            x, y = leaf[0], leaf[1]
            if mouse and math.hypot(x - mouse[0], y - mouse[1]) < 30:
                far = math.hypot(x - mouse[0], y - mouse[1]) or 1.0
                leaf[5] += (x - mouse[0]) / far * random.uniform(1, 4)
                leaf[6] -= random.uniform(2, 6)
            if leaf[5] or leaf[6]:
                leaf[0] += leaf[5] * frames
                leaf[1] += leaf[6] * frames
                leaf[6] += .22 * frames
                leaf[5] *= .97
                leaf[3] += leaf[5] * .06
                floor = self.high - random.uniform(2, 12)
                if leaf[1] > floor:
                    leaf[1], leaf[5], leaf[6] = floor, 0.0, 0.0

    # --- нажатие по пустому месту ---
    def boom(self, x, y, kind, colours, count=30):
        for _ in range(count):
            bit = Bit(kind, 1, 1)
            a, v = random.uniform(0, TAU), random.uniform(40, 200)
            bit.x, bit.y, bit.vx, bit.vy, bit.life = x, y, math.cos(a) * v, math.sin(a) * v, 1.3
            bit.colour, bit.r = random.choice(colours), random.uniform(3, 7)
            self.burst.append(bit)

    def zoom(self):
        """Сценка мельчает вместе с окном."""
        return min(1.0, max(.55, min(self.wide / 860, self.high / 640)))

    def press(self, x, y):
        """True — у нажатия был отклик. Возвращает ещё и частоту ноты для пианино."""
        zoom, base = self.zoom(), self.high
        sx = (x - self.wide / 2) / zoom + 430
        sy = (y - base) / zoom + 560
        scene = self.scene
        if scene == "piano":
            if sy < 482:
                return None
            n = max(0, min(13, int((x - 10) / max(1.0, (self.wide - 20) / 14))))
            self.keys[n] = self.t + .2
            self.boom(x, y - 20, "note", PALETTE["note"], 3)
            return NOTES[n]
        if scene == "cake":
            n = round((sx - (24 - max(0.0, (self.wide / zoom - 860) / 2))) / 24)
            if 425 < sy < 485 and 0 <= n < 5:
                self.candles[n] = False
                if not any(self.candles):
                    self.boom(x, y - 20, "confetti", PALETTE["confetti"], 60)
            elif not any(self.candles):
                self.candles = [True] * 5
            return 0
        if scene in ("tulips", "yurt"):
            self.blooms.append((x, y, 0.0))
            self.boom(x, y, "petal", PALETTE["petal"], 16)
        elif scene == "rocket":
            self.lift = self.lift or 1.0
        elif scene == "pumpkin":
            self.wink = self.t + .8
            self.boom(x, y, "bat", PALETTE["bat"], 10)
        elif scene == "love":
            self.boom(x, y, "heart", PALETTE["heart"])
        elif scene == "meadow":
            self.boom(x, y, "sakura", PALETTE["sakura"], 22)
        elif scene in ("city", "eagle"):
            self.boom(x, y, "gold", ("#F2B51D", "#4FB0FF", "#FF6B8A") if scene == "city" else ("#F2B51D", "#1BA9D8"), 40)
        elif scene == "books":
            self.boom(x, y, "plane", PALETTE["plane"], 6)
        elif scene == "sea":
            self.boom(x, y, "bubble", PALETTE["bubble"], 20)
        elif scene in ("park",):
            self.boom(x, y, "confetti", PALETTE["confetti"])
        else:
            return None
        return 0

    # --- краска ---
    def front(self, p, wide, high):
        p.setRenderHint(QPainter.Antialiasing)
        self.garland(p, wide)
        p.setOpacity(.8)
        for bit in self.bits:
            bit.paint(p, self.t)
        for bit in self.burst:
            p.setOpacity(min(1.0, bit.life))
            bit.paint(p, self.t)
        p.setOpacity(1.0)
        for x, y, age in self.blooms:
            p.setOpacity(min(1.0, 2.5 - age))
            _flower(p, x, y, 24 * min(1.0, age * 3), "#F2668B", turn=self.t * .4)
        p.setOpacity(1.0)

    def garland(self, p, wide):
        t, top = self.t, self.top
        thin = top in ("hearts", "flags", "lights", "vine", "staff", "ornament")
        p.save()
        if thin:                                # узкая лента: шапка окна остаётся читаемой
            p.scale(.6, .6)
            wide = int(wide / .6) + 1
        def sag(x):
            return 6 + 11 * abs(math.sin(x / 95))

        rope = [(x, sag(x)) for x in range(0, wide + 8, 8)]
        if top == "hearts":
            _line(p, rope, "#C98A99", 1.4)
            for x in range(24, wide, 44):
                _heart(p, x, sag(x) + 9 + math.sin(t * 2 + x) * 1.5, 6, "#F0456A" if x % 88 < 44 else "#FF8FA8")
        elif top == "flags":
            _line(p, rope, T["mu"], 1.4)
            colours = PALETTE["confetti"]
            for i, x in enumerate(range(6, wide, 34)):
                _poly(p, ((x, sag(x)), (x + 22, sag(x + 22)), (x + 11 + math.sin(t * 2 + i) * 2, sag(x) + 18)),
                      colours[i % 5])
        elif top == "lights":
            _line(p, rope, T["mu"], 1.2)
            for i, x in enumerate(range(16, wide, 30)):
                colour = QColor("#F2A81D" if i % 2 else "#2FAEE0")
                if math.sin(t * 3 - i * .7) > 0:
                    halo = QColor(colour)
                    halo.setAlpha(55)
                    _dot(p, x, sag(x) + 7, 9, halo)
                else:
                    colour.setAlpha(110)
                _dot(p, x, sag(x) + 7, 3.8, colour)
        elif top in ("mimosa", "branch"):
            if top == "mimosa":
                for side in (0, 1):
                    p.save()
                    if side:
                        p.translate(wide, 0)
                        p.scale(-1, 1)
                    for i in range(4):
                        end = (50 + i * 34, 8 + i * i * 4)
                        _line(p, ((0, 0), (end[0] * .5, end[1] * .25), end), "#6A9A4A", 1.6)
                        for j in range(9):
                            q = j / 9
                            _dot(p, end[0] * q + math.sin(j * 3) * 6, end[1] * q + math.cos(j * 2) * 5 + math.sin(t + j + i),
                                 3.4, "#FFD23F" if j % 3 else "#F2B51D")
                    p.restore()
            else:
                _line(p, ((0, 4), (60, 22), (130, 18), (175, 34)), "#7A5038", 4)
                for i, (x, y) in enumerate(((36, 16), (70, 20), (92, 40), (115, 14), (145, 24), (175, 34))):
                    _flower(p, x, y + math.sin(t + i) * 1.5, 9, "#FFB7CE", "#F2668B", i)
        elif top == "orbit":
            x, y = 80, 104
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["mu"]), 1))
            p.drawEllipse(QPointF(x, y), 46, 14)
            _dot(p, x, y, 19, "#5B7CFA")
            _dot(p, x - 7, y - 5, 6, "#7BE0A6")
            _dot(p, x + math.cos(t) * 46, y + math.sin(t) * 14, 4, T["mu"])
        elif top == "sun":
            x, y = 70, 104
            for i in range(12):
                a = i * TAU / 12 + t * .25
                _line(p, ((x + math.cos(a) * 23, y + math.sin(a) * 23), (x + math.cos(a) * 31, y + math.sin(a) * 31)),
                      "#FFB52E", 3.4)
            _dot(p, x, y, 18, "#FFC53D")
        elif top == "vine":
            _line(p, rope, "#8A5A2A", 2)
            for i, x in enumerate(range(14, wide, 27)):
                _leaf(p, x, sag(x) + 6, 8, 1.4 + math.sin(t + i) * .25, AUTUMN[i % 4])
        elif top == "staff":
            staff = QColor("#7A4DE0")
            staff.setAlpha(90)
            for n in range(5):
                _line(p, [(x, 5 + n * 5 + math.sin(x / 80 + t) * 3) for x in range(0, wide + 10, 10)], staff, 1)
            for i, x in enumerate(range(40, wide, 70)):
                y = 5 + (i * 3 % 5) * 5 + math.sin(x / 80 + t) * 3
                _dot(p, x, y, 3.6, "#7A4DE0")
                _line(p, ((x + 3, y), (x + 3, y + 14)), "#7A4DE0", 1.4)
        elif top == "web":
            for side in (0, 1):
                p.save()
                if side:
                    p.translate(wide, 0)
                    p.scale(-1, 1)
                for i in range(6):
                    a = i * math.pi / 10
                    _line(p, ((0, 0), (math.cos(a) * 80, math.sin(a) * 80)), T["mu"], .8)
                for r in range(18, 80, 16):
                    _line(p, [(math.cos(i * math.pi / 10) * r, math.sin(i * math.pi / 10) * r) for i in range(6)], T["mu"], .8)
                p.restore()
            y = 66 + math.sin(t) * 16
            _line(p, ((100, 0), (100, y)), T["mu"], 1)
            spider = "#A57BD0" if _dark() else "#5B3B78"
            _dot(p, 100, y + 5, 6, spider)
            for side in (1, -1):
                for i in range(3):
                    _line(p, ((100, y + 5), (100 + side * 10, y + i * 4), (100 + side * 13, y + 6 + i * 4)), spider, 1.2)
        elif top == "ornament":
            colour = "#D99A00" if self.key == "freedom" else "#0A9AC4"
            _line(p, ((0, 22), (wide, 22)), colour, 1.6)
            for x in range(22, wide, 44):
                for side in (1, -1):
                    path = QPainterPath(QPointF(x, 20))
                    path.cubicTo(x, 4, x + side * 17, 0, x + side * 15, 11)
                    path.cubicTo(x + side * 13, 18, x + side * 5, 13, x + side * 8, 9)
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(QColor(colour), 2.2, Qt.SolidLine, Qt.RoundCap))
                    p.drawPath(path)
                _dot(p, x, 4, 2, colour)
        p.restore()

    def back(self, p, wide, high):
        """Сценка у нижнего края. Рисуется в координатах 860×560 с центром по ширине окна."""
        p.setRenderHint(QPainter.Antialiasing)
        scene, t, zoom = self.scene, self.t, self.zoom()
        if scene == "pile":
            for x, y, r, angle, colour, _, _ in self.leaves:
                _leaf(p, x, y, r, angle, colour)
            return
        if scene == "piano":
            key = (wide - 20) / 14
            top = high - 78 * zoom
            for i in range(14):
                down = self.keys[i] > t
                _box(p, 10 + i * key + 1.5, top + (3 if down else 0), key - 3, high - top + 8, 7, "#C9B3FF" if down else "#D6CFE8" if _dark() else "#FFFFFF")
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["line"]), 1))
                p.drawRoundedRect(QRectF(10 + i * key + 1.5, top + (3 if down else 0), key - 3, high - top + 8), 7, 7)
            for i in range(13):
                if i not in (2, 6, 9):
                    _box(p, 10 + (i + 1) * key - key * .24, top, key * .48, (high - top) * .58, 5, "#3A2A66")
            return
        hills = {"yurt": "#BFE3A0", "meadow": "#A9DC8C", "park": "#BFE3A0"}
        if scene in hills:
            self.hill(p, wide, high - 30 * zoom, 7, 80, hills[scene])
        if scene == "sea":
            for colour, y, amp, speed in (("#A6DDF2", 46, 8, 1.6), ("#66C4EA", 30, 7, -2.1), ("#2E9FD4", 15, 5, 2.6)):
                points = [(0, high)] + [(x, high - y * zoom + math.sin(x / 55 + t * speed) * amp)
                                        for x in range(0, wide + 10, 10)] + [(wide, high)]
                _poly(p, points, colour)
        if scene == "city":
            for i in range(wide // 41 + 1):
                x, tall = i * 41 - 6, (30 + i * 53 % 60) * zoom
                _box(p, x, high - tall, 36, tall + 4, 3, "#33406B")
                for row in range(int(tall // 14)):
                    for m in range(3):
                        if (i + m + row) % 4:
                            p.fillRect(QRectF(x + 6 + m * 10, high - tall + 7 + row * 14, 5, 6),
                                       QColor("#FFD98A" if math.sin(t + i * m + row) > -.7 else "#8A87A0"))
        p.save()
        p.translate(wide / 2 - 430 * zoom, high - 560 * zoom)
        p.scale(zoom, zoom)
        # края сценки держатся у краёв окна, даже когда оно шире макета
        spread = max(0.0, (wide / zoom - 860) / 2)
        self.props(p, scene, t, spread)
        p.restore()

    def hill(self, p, wide, y, amp, length, colour):
        high = self.high
        _poly(p, [(0, high)] + [(x, y + math.sin(x / length) * amp) for x in range(0, wide + 10, 10)] + [(wide, high)], colour)

    def props(self, p, scene, t, spread):
        left, right = -spread, 860 + spread
        if scene == "love":
            for x, shift, colour in ((left + 80, 0, "#F0456A"), (left + 130, 1.4, "#FF8FA8"), (right - 90, .7, "#D92E56")):
                y = 470 + math.sin(t + shift) * 8
                _line(p, ((x, y + 28), (x + math.sin(t + shift) * 7, 560)), "#A8707E", 1.2)
                _heart(p, x, y, 28, colour)
                _dot(p, x - 11, y - 9, 5, QColor(255, 255, 255, 120))
        elif scene == "tulips":
            for i in range(8):
                x = left + 30 + i * 38 if i < 4 else right - 180 + (i - 4) * 42
                tall, sway = 46 + i * 37 % 40, math.sin(t + i) * 4
                y, colour = 560 - tall, ("#F2668B", "#FF5C39", "#C45AD0", "#FFB52E")[i % 4]
                _line(p, ((x, 560), (x + sway, y)), "#4F9A55", 3.4)
                _leaf(p, x - 8, 534, 15, -1, "#5FAE5F")
                x += sway
                _poly(p, ((x - 13, y - 6), (x - 7, y - 22), (x, y - 11), (x + 7, y - 22), (x + 13, y - 6),
                          (x + 8, y + 7), (x - 8, y + 7)), colour)
        elif scene == "yurt":
            x, y = left + 110, 500
            roof = QPainterPath(QPointF(x - 66, y))
            roof.quadTo(x - 52, y - 52, x, y - 62)
            roof.quadTo(x + 52, y - 52, x + 66, y)
            _path(p, roof, "#F4E7CF")
            _box(p, x - 66, y, 132, 38, 2, "#FFF7E8")
            _box(p, x - 66, y - 3, 132, 7, 0, "#0A9AC4")
            for i in range(-56, 64, 16):
                _poly(p, ((x + i, y - 3), (x + i + 4, y), (x + i, y + 4), (x + i - 4, y)), "#FFD54A")
            _box(p, x - 14, y + 9, 28, 29, 10, "#C0552F")
            sx, sy = right - 90, 480
            for i in range(16):
                a = i * TAU / 16 + t * .15
                far = 40 if i % 2 else 48
                _line(p, ((sx + math.cos(a) * 28, sy + math.sin(a) * 28), (sx + math.cos(a) * far, sy + math.sin(a) * far)),
                      "#F2A81D", 3)
            _dot(p, sx, sy, 24, "#FFC53D")
        elif scene == "meadow":
            for i in range(int(left // 30) * -1 * -1, int(right // 30) + 1):
                x = i * 30 + 9
                _flower(p, x, 534 + math.sin(x / 80) * 7 - i * 13 % 14, 6,
                        ("#FFFFFF", "#FF9DBA", "#FFD23F", "#C9B3FF")[i % 4], "#F2A81D", i + math.sin(t + i) * .2)
        elif scene == "park":
            for x in (left + 50, left + 110, right - 120, right - 55):
                _line(p, ((x, 545), (x, 505)), "#8A6038", 6)
                _dot(p, x, 490, 22, "#6FBF6A")
                _dot(p, x - 14, 502, 15, "#7FCF7A")
                _dot(p, x + 14, 502, 15, "#5FAE5F")
        elif scene == "rocket":
            x, y = left + 70, 500 - self.lift
            flame = (24 if self.lift else 10) + random.random() * 7
            _poly(p, ((x - 7, y + 27), (x + 7, y + 27), (x, y + 27 + flame)), "#FFB52E")
            body = QPainterPath(QPointF(x, y - 39))
            body.quadTo(x + 20, y - 14, x + 12, y + 27)
            body.lineTo(x - 12, y + 27)
            body.quadTo(x - 20, y - 14, x, y - 39)
            _path(p, body, "#DDE1F5")
            _dot(p, x, y - 8, 7, "#2FAEE0")
            _poly(p, ((x - 12, y + 8), (x - 24, y + 32), (x - 10, y + 27)), "#FF5C39")
            _poly(p, ((x + 12, y + 8), (x + 24, y + 32), (x + 10, y + 27)), "#FF5C39")
        elif scene == "sea":
            x = right - 90 + math.sin(t * .4) * 40
            y = 522 + math.sin(x / 55 + t * 1.6) * 6
            _poly(p, ((x - 26, y), (x + 26, y), (x + 17, y + 12), (x - 17, y + 12)), "#FFFFFF")
            _poly(p, ((x, y - 40), (x, y - 3), (x + 22, y - 3)), "#FF7A2F")
            _line(p, ((x, y), (x, y - 42)), "#7A5038", 2.2)
        elif scene == "city":
            x = right - 70
            _line(p, ((x - 26, 560), (x - 5, 470), (x - 16, 450)), "#C9C4EA", 4)
            _line(p, ((x + 26, 560), (x + 5, 470), (x + 16, 450)), "#C9C4EA", 4)
            _line(p, ((x, 560), (x, 468)), "#C9C4EA", 5)
            _dot(p, x, 448, 18, "#F2B51D")
            _dot(p, x - 6, 442, 5, "#FFF6C8")
        elif scene == "books":
            y, x = 548, left + 90
            for width, colour in ((112, "#2F96E8"), (96, "#E4572E"), (104, "#22A884"), (82, "#9B6BE8")):
                _box(p, x - width / 2, y - 13, width, 15, 3, colour)
                p.fillRect(QRectF(x - width / 2 + 9, y - 9, width - 22, 2), QColor(255, 255, 255, 140))
                y -= 16
            _flower(p, x, y - 8, 12, "#E4572E", turn=t * .3)
            p.save()
            p.translate(right - 80, 490)
            p.rotate(math.degrees(math.sin(t * 6) * .16))
            bell = QPainterPath(QPointF(-27, 45))
            bell.quadTo(-21, 3, 0, 0)
            bell.quadTo(21, 3, 27, 45)
            _path(p, bell, "#F2B632")
            _box(p, -31, 43, 62, 7, 3, "#F2B632")
            _dot(p, 0, 55, 7, "#B8861C")
            _heart(p, -10, 0, 8, "#E4572E")
            _heart(p, 10, 0, 8, "#E4572E")
            p.restore()
        elif scene == "pumpkin":
            for x, y, r in ((left + 70, 525, 34), (left + 126, 537, 21), (right - 75, 529, 30)):
                for shift, width, colour in ((-r * .55, r * .62, "#D9661A"), (r * .55, r * .62, "#D9661A"), (0, r * .68, "#FF8A1F")):
                    _oval(p, x + shift, y, width, r * .82, colour)
                _line(p, ((x, y - r * .8), (x + 5, y - r * 1.1)), "#4F6A2A", 5)
                eye = "#FFE27A"
                _poly(p, ((x - r * .42, y - r * .1), (x - r * .16, y - r * .42), (x - r * .02, y - r * .1)), eye)
                if self.wink > t and x < 200:
                    _line(p, ((x + r * .06, y - r * .2), (x + r * .42, y - r * .2)), eye, 3)
                else:
                    _poly(p, ((x + r * .02, y - r * .1), (x + r * .16, y - r * .42), (x + r * .42, y - r * .1)), eye)
                _poly(p, ((x - r * .5, y + r * .16), (x - r * .24, y + r * .3), (x - r * .08, y + r * .18),
                          (x + r * .1, y + r * .32), (x + r * .26, y + r * .18), (x + r * .5, y + r * .16),
                          (x + r * .26, y + r * .5), (x - r * .26, y + r * .5)), eye)
        elif scene == "eagle":
            x, y = right - 110, 405
            for i in range(28):
                a = i * TAU / 28 + t * .12
                _line(p, ((x + math.cos(a) * 28, y + math.sin(a) * 28), (x + math.cos(a) * 39, y + math.sin(a) * 39)),
                      "#F2B51D", 2.4)
            _dot(p, x, y, 22, "#F2B51D")
            flap = math.sin(t * 1.6) * 7
            for side in (1, -1):
                _poly(p, ((x, y + 44), (x + side * 38, y + 31 - flap), (x + side * 98, y + 35 - flap * 2),
                          (x + side * 77, y + 46 - flap), (x + side * 87, y + 50 - flap), (x + side * 56, y + 52),
                          (x + side * 64, y + 59), (x + side * 28, y + 55), (x, y + 63)), "#F2B51D")
        elif scene == "cake":
            x = left + 72
            _box(p, x - 66, 540, 132, 10, 5, "#C9B3A4")
            _box(p, x - 58, 516, 116, 28, 8, "#FFD9A8")
            _box(p, x - 54, 492, 108, 30, 8, "#FF8FB1")
            for i in range(-48, 49, 16):
                _dot(p, x + i, 520, 6, "#FF8FB1")
            for i in range(5):
                cx = x - 48 + i * 24
                p.fillRect(QRectF(cx - 3, 466, 6, 26), QColor(("#2F96E8", "#FFC23D", "#22A884")[i % 3]))
                if self.candles[i]:
                    flick = math.sin(t * 11 + i) * 1.5
                    _dot(p, cx + flick * .4, 458, 9, QColor(255, 194, 61, 60))
                    _oval(p, cx + flick * .4, 458, 4, 7 + flick * .6, "#FF9A1F")
                else:
                    _dot(p, cx + math.sin(t * 2 + i) * 3, 456 - (t * 12 + i * 5) % 20, 2.4, QColor(150, 150, 150, 110))
