"""Плашки «Создать виджет» и «Создать персонажа»: снизу сплошная кнопка, над ней линия сама рисует набросок, точки бумаги мерцают."""
import math
import time
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainterPath, QPen, QRadialGradient

from ..hotkey.board import blend
from ..studio import face, rounded, text
from ..widgets import T, reduced_motion
from .kinds import on_top

LEFT, TAU, PI = Qt.AlignLeft | Qt.AlignVCenter, math.tau, math.pi
LONG, REST, DRAWN = 5.2, .7, .46           # секунд на вещь; доля, на которой она замирает; к какой доле дорисована
LIVE, CALM, AWAY = 16, 66, 500             # мс между кадрами: рисует; только мерцает; никто не видит


def clamp(v):
    return max(0.0, min(1.0, v))


def soft(v):
    v = clamp(v)
    return v * v * (3 - 2 * v)


# --- ход времени ---
class Sketch:
    """Часы одной плашки. where() — где она у хозяина, aimed() — под мышью ли."""

    def __init__(self, host, where, aimed):
        self.host, self.where, self.aimed = host, where, aimed
        self.turn, self.t, self.hot, self.life, self.last = 0, 0.0, 0.0, 9.0, time.monotonic()      # какая вещь и сколько секунд её ведём
        self.timer = QTimer(host)
        self.timer.timeout.connect(self.tick)

    def run(self, on):
        if on and not reduced_motion():
            self.last = time.monotonic()
            self.timer.start(CALM)
        else:
            self.timer.stop()

    def seen(self):
        """Плашка правда на экране: не прокручена, окно не свёрнуто и человек в программе."""
        host = self.host
        return (host.isVisible() and not host.window().isMinimized() and QGuiApplication.applicationState() == Qt.ApplicationActive
                and host.visibleRegion().boundingRect().intersects(self.where().toAlignedRect()))

    def tick(self):
        now = time.monotonic()
        passed, self.last = min(.06, now - self.last), now
        if not self.seen():
            return self.pace(AWAY)
        self.step(passed, self.aimed())
        self.pace(LIVE if self.busy() else CALM)
        self.host.update(self.where().toAlignedRect())

    def pace(self, gap):
        if self.timer.interval() != gap:
            self.timer.setInterval(gap)

    def busy(self):
        return self.aimed() or self.hot > .01 or self.t > 0

    def step(self, passed, on):
        self.life += passed
        self.hot += (float(on) - self.hot) * (1 - math.exp(-passed * 9))
        if not on and self.hot < .01:
            self.hot = 0.0
        if on or self.t > 0:                     # увели мышь: дорисовывает начатое и замирает
            self.t += passed
            if self.t >= LONG:
                self.turn, self.t = (self.turn + 1) % 3, self.t - LONG if on else 0.0

    def wake(self):
        """Мышь пришла или ушла: отзываемся сразу, не дожидаясь тихого кадра."""
        if self.timer.isActive():
            self.pace(LIVE)

    def paint(self, p, box, kind):
        draw(p, box, kind, float(self.aimed()) if reduced_motion() else self.hot, self.turn, self.t / LONG, self.life)


# --- контуры ---
def poly(*dots, close=False):
    out = QPainterPath(QPointF(*dots[0]))
    for one in dots[1:]:
        out.lineTo(*one)
    if close:
        out.closeSubpath()
    return out


def oval(x, y, a, b=None, start=0.0, end=TAU):
    """Углы как на часах: 0 — вправо, дальше вниз."""
    out, box = QPainterPath(), QRectF(x - a, y - (b or a), 2 * a, 2 * (b or a))
    out.arcMoveTo(box, -math.degrees(start))
    out.arcTo(box, -math.degrees(start), -math.degrees(end - start))
    return out


def block(x, y, w, h, r):
    return rounded(QRectF(x, y, w, h), r)


def curl(start, *turns):
    """Плавная линия: повороты по четыре числа (квадратичные) или по шесть; по два — прямая."""
    out = QPainterPath(QPointF(*start))
    for one in turns:
        {2: out.lineTo, 4: out.quadTo, 6: out.cubicTo}[len(one)](*one)
    return out


def wave(a, b, y, often, high, speed, t):
    return poly(*((x, y + math.sin(x * often + t * speed + y) * high) for x in range(a, b + 1, 5)))


@lru_cache(maxsize=8)
def letters(words, size):
    font = face(size, 800)
    out = QPainterPath()
    out.addText(0, 0, font, words)
    return out.translated(0, -out.boundingRect().center().y())


class Pen:
    """Каждая линия начинает чуть позже предыдущей, на кончике светится точка."""

    def __init__(self, p, ink, wash, tip, share, many):
        self.p, self.ink, self.wash, self.tip, self.share, self.many, self.n = p, QColor(ink), QColor(wash), QColor(tip), share, many, 0

    def turn(self):
        start, self.n = self.n / self.many * .72, self.n + 1
        return clamp((self.share - start) / .28)

    def line(self, path, width=2.6, solid=False):
        k, p = self.turn(), self.p
        if k <= 0:
            return
        if solid and k > .6:                    # готовая фигура закрывает то, что за ней
            was = p.opacity()
            p.setOpacity(was * soft((k - .6) / .4))
            p.fillPath(path, self.wash)
            p.setOpacity(was)
        pen, long, done = QPen(self.ink, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin), path.length(), soft(k)
        if k < 1:
            pen.setDashPattern([max(.01, long * done / width), 10000])
        p.strokePath(path, pen)
        if k < 1 and long > 30:
            p.setPen(Qt.NoPen)
            p.setBrush(self.tip)
            p.drawEllipse(path.pointAtPercent(path.percentAtLength(long * done)), width * 1.25, width * 1.25)

    def shape(self, path, width=2.6):
        self.line(path, width, True)

    def spot(self, path):
        k, was = self.turn(), self.p.opacity()
        self.p.setOpacity(was * soft(k))
        self.p.fillPath(path, self.ink)
        self.p.setOpacity(was)

    def words(self, value, x, y, size):
        k, p, path = self.turn(), self.p, letters(value, size)
        if k <= 0:
            return
        box = path.boundingRect().translated(x, y).adjusted(-5, -5, 5, 5)
        p.save()
        p.setClipRect(QRectF(box.left(), box.top(), box.width() * soft(k), box.height()), Qt.IntersectClip)
        p.translate(x, y)
        p.strokePath(path, QPen(self.ink, 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(path, self.wash)
        p.restore()

    def note(self, x, y, long):
        """Строчка мелкого текста."""
        self.line(poly(*((x + i, y + math.sin(i * .42) * 3) for i in range(0, long + 1, 2))))


# --- виджеты, 330×160 ---
def frame(pen):
    pen.line(block(0, 0, 330, 160, 28), 3.2)


def sea(pen, t):
    frame(pen)
    pen.words("12", 26, 50, 56)
    pen.note(28, 88, 96)
    pen.line(oval(242, 86, 33, None, PI - .5, TAU + .5), 3)
    for i in range(7):
        a, r = PI * (1.02 + i * .16), 45 + math.sin(t * 2 + i) * 1.6
        pen.line(poly((242 + r * math.cos(a), 86 + r * math.sin(a)), (242 + (r + 10) * math.cos(a), 86 + (r + 10) * math.sin(a))), 3)
    pen.line(wave(18, 313, 110, .045, 5, 1.7, t), 3)
    pen.line(wave(34, 296, 132, .045, 5, 1.4, t), 3)


def water(pen, t):
    frame(pen)
    pen.words("5 из 8", 26, 60, 42)
    pen.note(28, 102, 118)
    glass = poly((222, 24), (300, 24), (288, 136), (234, 136), close=True)
    pen.shape(glass, 3)
    pen.p.save()
    pen.p.setClipPath(glass, Qt.IntersectClip)
    pen.line(wave(218, 304, 66, .09, 4, 2.6, t), 3)
    pen.p.restore()
    for i in range(3):
        k = (t * .35 + i / 3) % 1
        pen.line(oval(248 + i * 13, 124 - k * 46, 2.4 + i * .6), 2 * math.sin(k * PI) + .01)


def ficus(pen, t):
    frame(pen)
    pen.words("Фикус", 26, 58, 38)
    pen.note(28, 100, 104)
    for lean, high in ((-.95, 46), (.95, 46), (-.48, 62), (.48, 62), (0, 70)):
        pen.p.save()
        pen.p.translate(256, 98)
        pen.p.rotate(math.degrees(lean + math.sin(t * 1.5) * .05))
        pen.shape(curl((0, 0), (-20, -high * .4, -12, -high * .85, 0, -high), (12, -high * .85, 20, -high * .4, 0, 0)), 3)
        pen.p.restore()
    pen.shape(poly((228, 98), (284, 98), (276, 138), (236, 138), close=True), 3)


# --- персонажи: ноги в нуле, рост около 60 ---
def legs(pen, x):
    for k in (-x, x):
        pen.shape(block(k - 4.5, -12, 9, 12, 3.5))


def mug(pen, y, t):
    shut = .14 if math.sin(t * 1.3) > .985 else 1
    for x in (-8, 8):
        pen.spot(oval(x, y, 3.3, 4.6 * shut))
    pen.line(oval(0, y + 4, 4.4, None, .35, 2.79), 2.4)


def dragon(pen, t):
    legs(pen, 9)
    pen.shape(curl((18, -14), (42, -10, 38 + math.sin(t * 2) * 2, -33), (32, -20, 16, -26)))
    for x in (-11, 0, 11):
        d = abs(x)
        pen.shape(poly((x - 6, -51 + d * .25), (x, -64 + d * .3), (x + 6, -51 + d * .25)))
    pen.shape(block(-23, -56, 46, 50, 20))
    mug(pen, -38, t)
    pen.shape(block(7, -24, 10, 19, 4))
    pen.shape(block(-25, -27, 50, 9, 4.5))


def teapot(pen, t):
    legs(pen, 9)
    pen.shape(oval(25, -30, 12, None, -1.9, 1.9))
    pen.shape(curl((-18, -24), (-33, -26, -38, -46), (-29, -48), (-26, -40, -14, -42)))
    pen.shape(oval(0, -57, 4))
    pen.shape(oval(0, -29, 25, 23))
    pen.line(oval(0, -50.5, 15, 5, .35, PI - .35))
    mug(pen, -31, t)
    for i in (0, 1):
        x, y = -37 + i * 7, -54 - i * 2
        pen.line(poly((x, y), *((x + math.sin(k * .8 + t * 2.4 + i) * 2, y - k * 1.3) for k in range(1, 9))), 2)


def donut(pen, t):
    legs(pen, 10)
    pen.shape(oval(0, -32, 27))
    pen.line(poly(*((math.cos(a) * (20.5 + math.sin(a * 7) * 1.7), -32.5 + math.sin(a) * (20.5 + math.sin(a * 7) * 1.7)) for a in (n * TAU / 72 for n in range(73)))), 2)
    for x, y, a in ((-9, -46.5, .5), (2, -48, -.4), (11, -45.5, .9), (-12, -23, 1.2), (12, -22.5, .3)):
        pen.line(poly((x - 2.6 * math.cos(a), y - 2.6 * math.sin(a)), (x + 2.6 * math.cos(a), y + 2.6 * math.sin(a))))
    shades = block(-20, -41, 18, 12, 6)
    shades.addPath(block(2, -41, 18, 12, 6))
    shades.addRect(QRectF(-3, -37.5, 6, 3))
    shades.setFillRule(Qt.WindingFill)
    pen.spot(shades)
    pen.line(oval(0, -25, 5, None, .4, 2.74), 2.4)


THINGS = {"widget": ((13, sea), (8, water), (9, ficus)), "pet": ((14, dragon), (14, teapot), (14, donut))}       # сколько линий, чем рисуем


# --- плашка ---
def rich(colour, k):
    """Главный цвет сочнее: белое на нём читается лучше."""
    out = QColor(colour)
    out.setHsvF(max(0.0, out.hsvHueF()), min(1.0, out.hsvSaturationF() * k), out.valueF() * .96)
    return out


@lru_cache(maxsize=512)
def rhythm(i, j):
    v = math.sin(i * 127.1 + j * 311.7) * 43758.5453
    return v - math.floor(v)


def dots(p, box, gap, dark, life, hot):
    """У каждой точки свой ритм: почти всё время тихая, изредка мягко вспыхивает."""
    many, rows = int((box.width() - gap * .6) // gap), int((box.height() - gap * .6) // gap)
    left, top, tone = box.left() + (box.width() - (many - 1) * gap) / 2, box.top() + (box.height() - (rows - 1) * gap) / 2, blend(T["ac"], "#FFFFFF", .3) if dark else QColor(T["ac"])
    quiet, loud = [], []
    for i in range(many):
        for j in range(rows):
            v = max(0.0, math.sin(life * (.7 + rhythm(i, j) * .9) + rhythm(j + 31, i + 7) * TAU)) ** 4
            at = QPointF(left + i * gap, top + j * gap)
            loud.append((at, v)) if v > .03 else quiet.append(at)
    low = .22 if dark else .26
    tone.setAlphaF(low)
    p.setPen(QPen(tone, 1.9, Qt.SolidLine, Qt.RoundCap))
    p.drawPoints(quiet)                        # тихих большинство: рисуем их разом
    p.setPen(Qt.NoPen)
    for at, v in loud:
        tone.setAlphaF(low + (.5 + .14 * hot) * v)
        p.setBrush(tone)
        p.drawEllipse(at, .95 + .75 * v, .95 + .75 * v)


def button(p, box, kind, hot, dark):
    """«Создать» читается раньше рисунка."""
    tone, ink = rich(T["ac"], 1.3 if dark else 1.08), on_top(T)
    p.setPen(Qt.NoPen)
    p.setBrush(blend(tone, ink, .1 * hot))
    p.drawRoundedRect(box, 19, 19)
    y, second = box.center().y(), QColor(ink)
    second.setAlphaF(.92)
    if kind == "widget":
        r, left = 18, box.left() + 14
        x = left + 2 * r + 13
        text(p, QRectF(x, y - 20, box.right() - x - 8, 24), "Создать виджет", 16 if box.width() < 294 else 17, ink, 800, align=LEFT)
        text(p, QRectF(x, y + 2, box.right() - x - 8, 17), "Опиши словами, ИИ соберёт", 11.5, second, 600, align=LEFT, elide=True)
    else:
        r = min(16, box.width() / 9)
        p.setFont(face(15, 800))
        wide = p.fontMetrics().horizontalAdvance("Создать")
        p.setFont(face(11.5, 700))
        wide = max(wide, p.fontMetrics().horizontalAdvance("персонажа"))
        left = box.center().x() - (2 * r + 9 + wide) / 2
        x = left + 2 * r + 9
        text(p, QRectF(x, y - 18, wide + 8, 21), "Создать", 15, ink, 800, align=LEFT)
        text(p, QRectF(x, y, wide + 8, 17), "персонажа", 11.5, second, 700, align=LEFT)
    p.save()
    p.translate(left + r, y)
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    p.drawEllipse(QPointF(0, 0), r, r)
    p.rotate(90 * soft(hot))
    p.setPen(QPen(tone, 2.8, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(-r * .42, 0), QPointF(r * .42, 0))
    p.drawLine(QPointF(0, -r * .42), QPointF(0, r * .42))
    p.restore()


def draw(p, box, kind, hot, n, t, life):
    """hot — насколько отозвалась на мышь, n и t — какая вещь и ход рисунка (0 — готовый набросок), life — мерцание."""
    big, dark = kind == "widget", QColor(T["bg"]).lightness() < 128
    edge, high = (8, 58) if big else (7, 54)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["card"]))
    p.drawRoundedRect(box, 26 if big else 24, 26 if big else 24)
    low = QRectF(box.left() + edge, box.bottom() - edge - high, box.width() - 2 * edge, high)
    stage = QRectF(low.left(), box.top() + edge, low.width(), low.top() - 6 - box.top() - edge)
    button(p, low, kind, hot, dark)
    ground = blend(T["card"], T["bg"], .5)
    glow = QRadialGradient(stage.center(), stage.width() * .75)
    glow.setColorAt(0, blend(ground, T["ac"], .24 + .07 * hot))
    glow.setColorAt(1, blend(ground, T["ac"], .07))
    path = rounded(stage, 20 if big else 18)
    p.fillPath(path, glow)
    dots(p, stage, 16 if big else 12, dark, life, hot)
    turn, q = divmod(n + t + REST, 1)
    many, thing = THINGS[kind][int(turn) % 3]
    wash = blend(ground, T["ac"], .2)
    line = blend(T["ac"], "#FFFFFF", .45) if dark else blend(T["ac"], "#000000", .14)
    p.setClipPath(path, Qt.IntersectClip)
    p.setOpacity(p.opacity() * (1 - soft((q - .92) / .08)))
    p.translate(stage.center().x(), stage.center().y() if big else stage.bottom() - 11)
    k = min((stage.width() - 60) / 330, (stage.height() - 36) / 160) if big else (stage.height() - 22) / 68
    p.scale(k, k)
    if big:
        p.translate(-165, -80)
    thing(Pen(p, blend(line, wash, .36 * (1 - hot)), wash, "#FFFFFF" if dark else line, clamp(q / DRAWN), many), life)
    p.restore()
