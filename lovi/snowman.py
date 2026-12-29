"""Снеговик на поле ввода LOVI AI: три шара, глаза, ведро, морковка, две ветки и язвительные реплики.

Здесь только сам снеговик: из чего сложен, куда что воткнуто, как выглядит и как хранится.
Мышь и физика — в snow.py."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen, QRadialGradient

from . import store
from .parts import font

FILE = "snowman.json"
PHRASES = ("Серьёзно?", "Это всё?", "Мазила!", "Щекотно.", "Ну-ну.", "Я и так снег.", "Своих бьёшь?",
           "Снайпер, да?", "Спасибо, освежил.", "Детский сад.", "Попробуй ещё.", "Слабо!", "Ух, страшно.",
           "Пять баллов.", "Это мне?", "Заняться нечем?", "Не впечатлён.", "Иди работай.", "Мама, смотри.",
           "Ой, всё.")
CARROT, STICK = 17.0, 25.0      # длина морковки и ветки


class Man:
    def __init__(self, radii, at=.5, parts=None, floor="field"):
        self.r = [float(v) for v in radii]       # низ, середина, голова
        self.at = at                             # где стоит: доля ширины поля (внизу окна может выйти за 0..1)
        self.floor = floor                       # "field" — на поле ввода, "bottom" — на нижнем краю окна
        # деталь: kind, on (номер шара или None, если лежит), dx/dy (в радиусах шара), angle, at (доля ширины)
        self.parts = parts if parts is not None else []

    @classmethod
    def build(cls, balls, at):
        """Из трёх скатанных шаров: крупный вниз, поменьше наверх, и чуть подрасти."""
        big, mid, small = sorted(balls, reverse=True)
        low = max(big, 16.0) * 1.18
        mid = min(max(mid * 1.1, low * .72), low * .82)
        head = min(max(small * 1.05, mid * .72), mid * .82)
        return cls((low, mid, head), at)

    def offer(self, wide):
        """Шар на голове собран: рядом появляются ведро, морковка и две ветки."""
        x, side = self.at * wide, -1 if self.at > .5 else 1
        for kind, far in (("bucket", 26), ("carrot", 56), ("stick", 88), ("stick", 122)):
            spot = min(max(x + side * (self.r[0] + far), 24), wide - 24)
            self.parts.append({"kind": kind, "on": None, "at": spot / wide, "dx": 0.0, "dy": 0.0, "angle": 0.0})

    # --- геометрия: всё от точки под нижним шаром ------------------------------------------
    def centres(self):
        r0, r1, r2 = self.r
        a = -r0 * .9
        b = a - (r0 + r1) * .8
        c = b - (r1 + r2) * .78
        return [QPointF(0, a), QPointF(0, b), QPointF(0, c)]

    def reach(self):
        """Насколько снеговик с деталями выступает влево и вправо от своей середины."""
        left = right = self.r[0] + 3
        for part in self.parts:
            if part["on"] is None or part["kind"] == "bucket":
                continue
            long = (CARROT if part["kind"] == "carrot" else STICK) + 7
            x, end = self.anchor(part).x(), math.cos(part["angle"]) * long
            left, right = max(left, -(x + min(0.0, end))), max(right, x + max(0.0, end))
        return left, right

    def height(self):
        return -self.centres()[2].y() + self.r[2]

    def ball_at(self, point, slack=3.0):
        for i in (2, 1, 0):
            c = self.centres()[i]
            if math.hypot(point.x() - c.x(), point.y() - c.y()) <= self.r[i] + slack:
                return i
        return None

    def anchor(self, part):
        i = part["on"]
        c, r = self.centres()[i], self.r[i]
        return QPointF(c.x() + part["dx"] * r, c.y() + part["dy"] * r)

    def part_at(self, point):
        """Воткнутая деталь под точкой (верхняя)."""
        for part in reversed([p for p in self.parts if p["on"] is not None]):
            base = self.anchor(part)
            if part["kind"] == "bucket":
                if QRectF(base.x() - self.r[2], base.y() - self.r[2] * 1.2, self.r[2] * 2, self.r[2] * 1.4).contains(point):
                    return part
                continue
            long = CARROT if part["kind"] == "carrot" else STICK
            dx, dy = math.cos(part["angle"]), math.sin(part["angle"])
            along = max(0.0, min(long, (point.x() - base.x()) * dx + (point.y() - base.y()) * dy))
            if along > 3 and math.hypot(point.x() - base.x() - dx * along, point.y() - base.y() - dy * along) <= 6:
                return part
        return None

    def attach(self, part, point) -> bool:
        """Отпустили деталь над снеговиком. False — мимо, пусть падает на поле."""
        head, r = self.centres()[2], self.r[2]
        if part["kind"] == "bucket":                 # ведро — только на голову
            if math.hypot(point.x() - head.x(), point.y() - (head.y() - r * .6)) > r * 2.0:
                return False
            part.update(on=2, dx=0.0, dy=-.72, angle=random.uniform(-.2, .2))
            return True
        i = self.ball_at(point, 9.0)
        if i is None:
            return False
        c, r = self.centres()[i], self.r[i]
        dx, dy = (point.x() - c.x()) / r, (point.y() - c.y()) / r
        far = math.hypot(dx, dy)
        if far > .85:                                # втыкается в бок шара, а не висит в воздухе
            dx, dy = dx * .85 / far, dy * .85 / far
        if part["kind"] == "carrot":
            angle = .18 if far < .4 else math.atan2(dy, dx)
        else:
            angle = math.atan2(dy - .35, dx if abs(dx) > .15 else (.6 if dx >= 0 else -.6))
        part.update(on=i, dx=dx, dy=dy, angle=angle)
        return True

    # --- хранение ---------------------------------------------------------------------------
    def data(self):
        return {"r": self.r, "at": self.at, "parts": self.parts, "floor": self.floor}


def load():
    saved = store._read(FILE, {})
    try:
        if len(saved["r"]) != 3:
            return None
        parts = [{"kind": str(p["kind"]), "on": p["on"], "at": float(p["at"]), "dx": float(p["dx"]),
                  "dy": float(p["dy"]), "angle": float(p["angle"])} for p in saved["parts"]
                 if p["kind"] in ("bucket", "carrot", "stick") and p["on"] in (None, 0, 1, 2)]
        return Man(saved["r"], float(saved["at"]), parts, "bottom" if saved.get("floor") == "bottom" else "field")
    except (KeyError, TypeError, ValueError):
        return None


def save(man):
    try:
        store._write(FILE, man.data() if man else {})
    except OSError:
        pass


# --- рисование --------------------------------------------------------------------------------
def body(p, centre, r, dark):
    fill = QRadialGradient(QPointF(centre.x() - r * .35, centre.y() - r * .42), r * 1.85)
    fill.setColorAt(0, QColor(255, 255, 255))
    fill.setColorAt(.55, QColor(237, 243, 253))
    fill.setColorAt(1, QColor(170, 188, 222) if dark else QColor(178, 198, 230))
    p.setPen(QPen(QColor(120, 148, 192, 100 if dark else 150), 1))
    p.setBrush(fill)
    p.drawEllipse(centre, r, r)


def bucket(p, at, r, tilt):
    """Красное ведро вверх дном; at — где кромка садится на голову, r — радиус головы."""
    p.save()
    p.translate(at)
    p.rotate(math.degrees(tilt))
    wide, top, high = r * 1.7, r * 1.15, r * 1.2
    shape = QPainterPath(QPointF(-wide / 2, 0))
    shape.lineTo(-top / 2, -high)
    shape.quadTo(0, -high - r * .16, top / 2, -high)
    shape.lineTo(wide / 2, 0)
    shape.quadTo(0, r * .26, -wide / 2, 0)
    p.setPen(QPen(QColor(128, 34, 40), 1))
    p.setBrush(QColor(222, 72, 72))
    p.drawPath(shape)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 70))
    p.drawRoundedRect(QRectF(-top * .32, -high * .86, max(2.0, r * .16), high * .66), 1.5, 1.5)
    p.setPen(QPen(QColor(168, 48, 52), max(2.0, r * .17), Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    rim = QPainterPath(QPointF(-wide / 2, 0))
    rim.quadTo(0, r * .26, wide / 2, 0)
    p.drawPath(rim)
    p.restore()


def carrot(p, at, angle):
    p.save()
    p.translate(at)
    p.rotate(math.degrees(angle))
    shape = QPainterPath(QPointF(-1.5, -3.6))
    shape.quadTo(CARROT * .6, -2.6, CARROT, .4)
    shape.quadTo(CARROT * .55, 3.2, -1.5, 3.6)
    shape.quadTo(-3.6, 0, -1.5, -3.6)
    p.setPen(QPen(QColor(178, 86, 20), .8))
    p.setBrush(QColor(255, 140, 40))
    p.drawPath(shape)
    p.setPen(QPen(QColor(196, 98, 24), 1, Qt.SolidLine, Qt.RoundCap))
    for x, y in ((4.0, -2.2), (8.5, 1.2), (12.0, -.9)):
        p.drawLine(QPointF(x, y), QPointF(x + .8, y + 1.6))
    p.restore()


def stick(p, at, angle):
    p.save()
    p.translate(at)
    p.rotate(math.degrees(angle))
    p.setBrush(Qt.NoBrush)
    wood = QColor(150, 104, 66)
    p.setPen(QPen(wood, 2.6, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(-2, 0), QPointF(STICK, -1))
    p.setPen(QPen(wood, 1.7, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(STICK * .62, -.7), QPointF(STICK * .86, -7))
    p.drawLine(QPointF(STICK * .74, -.8), QPointF(STICK * .95, 5))
    p.restore()


def loose(p, kind, x, floor, head):
    """Деталь, лежащая на поле; floor — верх снега под ней."""
    if kind == "bucket":
        bucket(p, QPointF(x, floor - head * .12), head, 0.0)
    elif kind == "carrot":
        carrot(p, QPointF(x - CARROT / 2, floor - 3), -.06)
    else:
        stick(p, QPointF(x - STICK / 2, floor - 5), -.03)


def eyes(p, head, r, blink):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(38, 44, 66))
    size = max(1.7, r * .13)
    for side in (-1, 1):
        at = QPointF(head.x() + side * r * .34, head.y() - r * .12)
        p.drawEllipse(at, size, size * (.15 if blink else 1.05))
    if not blink:
        p.setBrush(QColor(255, 255, 255, 220))
        for side in (-1, 1):
            p.drawEllipse(QPointF(head.x() + side * r * .34 - size * .3, head.y() - r * .12 - size * .35),
                          size * .28, size * .28)


def draw(p, man, ground, dark, blink=False, tilt=0.0, squash=1.0):
    """Весь снеговик с воткнутыми деталями; ground — точка под нижним шаром."""
    p.save()
    p.translate(ground)
    p.rotate(math.degrees(tilt))
    p.scale(1 / max(.7, squash), squash)
    centres = man.centres()
    for i, (c, r) in enumerate(zip(centres, man.r)):
        if i:                                        # тень там, где шар сел на нижний
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(90, 118, 168, 60))
            p.drawEllipse(QPointF(0, c.y() + r * .86), r * .72, r * .2)
        body(p, c, r, dark)
    eyes(p, centres[2], man.r[2], blink)
    order = {"stick": 0, "carrot": 1, "bucket": 2}
    for part in sorted((q for q in man.parts if q["on"] is not None), key=lambda q: order[q["kind"]]):
        at = man.anchor(part)
        if part["kind"] == "bucket":
            bucket(p, at, man.r[2], part["angle"])
        elif part["kind"] == "carrot":
            carrot(p, at, part["angle"])
        else:
            stick(p, at, part["angle"])
    p.restore()


def bubble(p, at, text, share, bounds):
    """Облачко с репликой; at — макушка, share 0..1 — выпрыгивает и тает."""
    face = font(13)
    wide = QFontMetricsF(face).horizontalAdvance(text) + 22
    high = 27.0
    x = min(max(at.x() + 12, wide / 2 + 6), bounds.width() - wide / 2 - 6)
    y = max(at.y() - 24, high / 2 + 6)
    p.save()
    pop = min(1.0, share * 4)
    scale = .6 + .4 * pop + .12 * math.sin(pop * math.pi)
    p.translate(x, y)
    p.scale(scale, scale)
    box = QRectF(-wide / 2, -high / 2, wide, high)
    shape = QPainterPath()
    shape.addRoundedRect(box, high / 2, high / 2)
    tail = QPainterPath(QPointF(-12, high / 2 - 2))
    tail.lineTo(-16, high / 2 + 8)
    tail.lineTo(-2, high / 2 - 1)
    tail.closeSubpath()
    p.setPen(QPen(QColor(150, 172, 212), 1))
    p.setBrush(QColor(255, 255, 255))
    p.drawPath(shape.united(tail))
    p.setFont(face)
    p.setPen(QColor(34, 44, 72))
    p.drawText(box, Qt.AlignCenter, text)
    p.restore()
