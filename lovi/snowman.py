"""Снеговики на поле ввода LOVI AI: сначала он (ведро, красный шарф), потом она (наушники, розовый шарф).

Здесь только сами снеговики: из чего сложены, куда что воткнуто, как выглядят и как хранятся.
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
HERS = {"Не впечатлён.": "Не впечатлена."}        # она говорит о себе в женском роде
CARROT, STICK = 17.0, 25.0      # длина морковки и ветки
KINDS = ("bucket", "muffs", "carrot", "stick")
HATS = ("bucket", "muffs")      # надеваются только на голову
MOST = {"carrot": 1, "stick": 2}      # нос один, рук две
CRY = 7.0                       # столько плачет тот, чью пару разбили
RED, PINK = QColor(216, 52, 62), QColor(255, 120, 178)


class Man:
    def __init__(self, radii, at=.5, parts=None, floor="field", girl=False):
        self.r = [float(v) for v in radii]       # низ, середина, голова
        self.at = at                             # где стоит: доля ширины поля (внизу окна может выйти за 0..1)
        self.floor = floor                       # "field" — на поле ввода, "bottom" — на нижнем краю окна
        self.girl = girl
        # деталь: kind, on (номер шара или None, если лежит), dx/dy (в радиусах шара), angle, at (доля ширины)
        self.parts = parts if parts is not None else []
        # только пока программа открыта
        self.drop = None                         # падает на место: [высота, скорость]
        self.squash = 0.0                        # приземлился: сколько ещё пружинит
        self.wobble = 0.0
        self.blink_at = 0.0
        self.cry_until = 0.0                     # второго разбили: плачет

    @classmethod
    def build(cls, balls, at, girl=False):
        """Из трёх скатанных шаров: крупный вниз, поменьше наверх, и чуть подрасти."""
        big, mid, small = sorted(balls, reverse=True)
        low = max(big, 16.0) * 1.18
        mid = min(max(mid * 1.1, low * .72), low * .82)
        head = min(max(small * 1.05, mid * .72), mid * .82)
        return cls((low, mid, head), at, girl=girl)

    def offer(self, wide, side=0):
        """Шар на голове собран: рядом появляются шапка, морковка и две ветки. side — в какую сторону."""
        x = self.at * wide
        side = side or (-1 if self.at > .5 else 1)
        if not 24 < x + side * (self.r[0] + 122) < wide - 24 and 24 < x - side * (self.r[0] + 122) < wide - 24:
            side = -side                         # с той стороны не помещаются
        hat = "muffs" if self.girl else "bucket"
        for kind, far in ((hat, 26), ("carrot", 56), ("stick", 88), ("stick", 122)):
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
        for _, part in (seen for hold in (0, -1, 1) for seen in self.shown(hold)):   # и когда ветка переехала
            if part["kind"] in HATS:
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

    def shown(self, hold=0):
        """Воткнутые детали так, как их видно: [(деталь, как нарисована)]. hold — с какой стороны пара
        (-1 или 1). Там рука уже есть, поэтому одна ветка уходит в неё, а вторая, если была там же,
        переезжает напротив: рук не больше двух. Расцепились — ветки там, куда их воткнули."""
        stuck = [q for q in self.parts if q["on"] is not None]
        if not hold:
            return [(q, q) for q in stuck]

        def facing(q):
            return q["on"] < 2 and math.cos(q["angle"]) * hold > .1
        sticks = [q for q in stuck if q["kind"] == "stick"]
        taken = None
        if len(sticks) > 1 or any(map(facing, sticks)):
            taken = max(sticks, key=lambda q: (facing(q), q["on"] < 2, q["on"] == 1))
        return [(q, dict(q, dx=-q["dx"], angle=math.pi - q["angle"]) if q["kind"] == "stick" and facing(q) else q)
                for q in stuck if q is not taken]

    def part_at(self, point, hold=0):
        """Воткнутая деталь под точкой (верхняя)."""
        r = self.r[2]
        for real, part in reversed(self.shown(hold)):
            base = self.anchor(part)
            if part["kind"] == "bucket":
                if QRectF(base.x() - r, base.y() - r * 1.2, r * 2, r * 1.4).contains(point):
                    return real
                continue
            if part["kind"] == "muffs":              # берут за наушник или дужку, лицо под ними свободно
                far = math.hypot(point.x() - base.x(), point.y() - base.y())
                if r * .72 <= far <= r * 1.5 and point.y() <= base.y() + r * .45:
                    return real
                continue
            long = CARROT if part["kind"] == "carrot" else STICK
            dx, dy = math.cos(part["angle"]), math.sin(part["angle"])
            along = max(0.0, min(long, (point.x() - base.x()) * dx + (point.y() - base.y()) * dy))
            if along > 3 and math.hypot(point.x() - base.x() - dx * along, point.y() - base.y() - dy * along) <= 6:
                return real
        return None

    def attach(self, part, point) -> bool:
        """Отпустили деталь над снеговиком. False — мимо, пусть падает на поле."""
        head, r = self.centres()[2], self.r[2]
        if part["kind"] in HATS:                     # ведро и наушники — только на голову
            if math.hypot(point.x() - head.x(), point.y() - (head.y() - r * .6)) > r * 2.0:
                return False
            if any(p["on"] is not None and p["kind"] in HATS for p in self.parts):
                return False                         # голова уже занята
            if part["kind"] == "bucket":
                part.update(on=2, dx=0.0, dy=-.72, angle=random.uniform(-.2, .2))
            else:
                part.update(on=2, dx=0.0, dy=0.0, angle=random.uniform(-.08, .08))
            return True
        if self.full(part["kind"]):
            return False                             # лишнее не втыкается, падает на поле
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

    def full(self, kind):
        return sum(p["on"] is not None and p["kind"] == kind for p in self.parts) >= MOST.get(kind, 1)

    # --- хранение ---------------------------------------------------------------------------
    def data(self):
        return {"r": self.r, "at": self.at, "parts": self.parts, "floor": self.floor, "girl": self.girl}


def read(saved):
    try:
        if len(saved["r"]) != 3:
            return None
        parts = [{"kind": str(p["kind"]), "on": p["on"], "at": float(p["at"]), "dx": float(p["dx"]),
                  "dy": float(p["dy"]), "angle": float(p["angle"])} for p in saved["parts"]
                 if p["kind"] in KINDS and p["on"] in (None, 0, 1, 2)]
        man = Man(saved["r"], float(saved["at"]), [], "bottom" if saved.get("floor") == "bottom" else "field",
                  bool(saved.get("girl")))
        for part in parts:                           # лишние руки и носы из старого сохранения убираются
            if part["on"] is None or part["kind"] in HATS or not man.full(part["kind"]):
                man.parts.append(part)
        return man
    except (KeyError, TypeError, ValueError):
        return None


def load():
    """Кто стоит с прошлого раза: не больше двух. Старый файл (один снеговик) читается тоже."""
    saved = store._read(FILE, {})
    folk = saved.get("folk") if "folk" in saved else [saved]
    return [man for man in map(read, folk if isinstance(folk, list) else []) if man][:2]


def save(folk):
    try:
        store._write(FILE, {"folk": [man.data() for man in folk]})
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


def muffs(p, head, r, tilt):
    """Розовые пушистые наушники; head — середина головы, r — её радиус."""
    p.save()
    p.translate(head)
    p.rotate(math.degrees(tilt))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(224, 82, 146), max(2.0, r * .2), Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(-r * 1.04, -r * 1.14, r * 2.08, r * 2.2), 8 * 16, 164 * 16)
    p.setPen(Qt.NoPen)
    for side in (-1, 1):
        at = QPointF(side * r * 1.02, -r * .02)
        p.setBrush(PINK)
        for k in range(9):                                   # пушистый край
            a = math.tau * k / 9
            p.drawEllipse(at + QPointF(math.cos(a) * r * .3, math.sin(a) * r * .36), r * .15, r * .15)
        p.drawEllipse(at, r * .34, r * .4)
        p.setBrush(QColor(255, 180, 214))
        p.drawEllipse(at + QPointF(-r * .07, -r * .1), r * .15, r * .19)
    p.restore()


def scarf(p, man, centres):
    """Шарф на шее: у него красный, у неё розовый с помпонами."""
    head, r = centres[2], man.r[2]
    colour = PINK if man.girl else RED
    y = head.y() + r * .86
    side = -1 if man.girl else 1
    p.setPen(QPen(colour.darker(135), .8))
    p.setBrush(colour.darker(108))
    tail = QPainterPath(QPointF(side * r * .2, y))
    tail.lineTo(side * r * .78, y)
    tail.lineTo(side * r * .92, y + r * 1.02)
    tail.quadTo(side * r * .66, y + r * 1.14, side * r * .36, y + r * 1.04)
    tail.closeSubpath()
    p.drawPath(tail)
    band = QPainterPath(QPointF(-r * .86, y - r * .26))
    band.quadTo(0, y + r * .12, r * .86, y - r * .26)
    band.quadTo(r * .98, y, r * .84, y + r * .14)
    band.quadTo(0, y + r * .54, -r * .84, y + r * .14)
    band.quadTo(-r * .98, y, -r * .86, y - r * .26)
    p.setBrush(colour)
    p.drawPath(band)
    if man.girl:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 196, 224))
        for x in (.44, .64, .84):                            # помпоны на конце
            p.drawEllipse(QPointF(side * r * x, y + r * 1.14), r * .1, r * .1)
    else:
        p.setPen(QPen(QColor(255, 255, 255, 130), max(1.0, r * .09)))
        for low in (.56, .8):                                # две светлые полоски на хвосте
            p.drawLine(QPointF(side * r * .36, y + r * low), QPointF(side * r * .8, y + r * low))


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
    elif kind == "muffs":
        muffs(p, QPointF(x, floor - head * .38), head * .82, 0.0)
    elif kind == "carrot":
        carrot(p, QPointF(x - CARROT / 2, floor - 3), -.06)
    else:
        stick(p, QPointF(x - STICK / 2, floor - 5), -.03)


def face(p, man, head, r, blink, crying, now):
    eye = max(1.7, r * .13)
    spots = [QPointF(head.x() + side * r * .34, head.y() - r * .12) for side in (-1, 1)]
    ink = QColor(38, 44, 66)
    if man.girl or crying:                                    # щёчки
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 128, 168, 105))
        for side in (-1, 1):
            p.drawEllipse(QPointF(head.x() + side * r * .56, head.y() + r * .2), r * .18, r * .11)
    if crying:                                                # зажмурился и ревёт
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 1.3, Qt.SolidLine, Qt.RoundCap))
        for side, at in zip((-1, 1), spots):
            p.drawLine(at + QPointF(side * eye, -eye * .9), at + QPointF(-side * eye * .9, 0))
            p.drawLine(at + QPointF(-side * eye * .9, 0), at + QPointF(side * eye, eye * .6))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(72, 56, 84))
        p.drawEllipse(QPointF(head.x(), head.y() + r * .42), r * .17, r * (.16 + .04 * math.sin(now * 9)))
        for k, at in enumerate(spots):
            for i in range(3):                                # слёзы бегут по очереди
                t = (now * 1.5 + i / 3 + k * .17) % 1.0
                side = -1 if k == 0 else 1
                where = at + QPointF(side * (2 + t * r * .75), eye + t * t * r * 1.7)
                drop = QPainterPath(where + QPointF(0, -4.6))
                drop.quadTo(where + QPointF(3.6, .6), where + QPointF(0, 2.7))
                drop.quadTo(where + QPointF(-3.6, .6), where + QPointF(0, -4.6))
                p.setBrush(QColor(96, 176, 255, int(255 * min(1.0, (1 - t) * 1.8))))
                p.drawPath(drop)
        return
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    for at in spots:
        p.drawEllipse(at, eye, eye * (.15 if blink else 1.25 if man.girl else 1.05))
    if not blink:
        p.setBrush(QColor(255, 255, 255, 220))
        for at in spots:
            p.drawEllipse(at + QPointF(-eye * .3, -eye * .35), eye * .28, eye * .28)
    if man.girl:
        p.setPen(QPen(ink, 1, Qt.SolidLine, Qt.RoundCap))
        for side, at in zip((-1, 1), spots):                  # реснички
            p.drawLine(at + QPointF(side * eye * .7, -eye * .8), at + QPointF(side * eye * 1.9, -eye * 1.6))
            p.drawLine(at + QPointF(side * eye * .95, -eye * .2), at + QPointF(side * eye * 2.2, -eye * .5))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(190, 74, 112), 1.2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(head.x() - r * .24, head.y() + r * .18, r * .48, r * .3), -160 * 16, 140 * 16)


def draw(p, man, ground, dark, blink=False, tilt=0.0, squash=1.0, hide=0, crying=False, now=0.0):
    """Весь снеговик с воткнутыми деталями; ground — точка под нижним шаром.
    hide — с какой стороны пара держит за руку (см. Man.shown)."""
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
    face(p, man, centres[2], man.r[2], blink, crying, now)
    scarf(p, man, centres)
    order = {"stick": 0, "carrot": 1, "bucket": 2, "muffs": 2}
    for _, part in sorted(man.shown(hide), key=lambda q: order[q[1]["kind"]]):
        at = man.anchor(part)
        if part["kind"] == "bucket":
            bucket(p, at, man.r[2], part["angle"])
        elif part["kind"] == "muffs":
            muffs(p, at, man.r[2], part["angle"])
        elif part["kind"] == "carrot":
            carrot(p, at, part["angle"])
        else:
            stick(p, at, part["angle"])
    p.restore()


def hands(p, pair):
    """pair — ((он или она, точка под ним) слева, то же справа). Руки тянутся навстречу и сцеплены."""
    shoulders = [ground + man.centres()[1] + QPointF(side * man.r[1] * .74, -1) for side, (man, ground) in zip((1, -1), pair)]
    meet = (shoulders[0] + shoulders[1]) / 2 + QPointF(0, 7)
    p.setBrush(Qt.NoBrush)
    for shoulder in shoulders:
        arm = QPainterPath(shoulder)
        arm.quadTo((shoulder + meet) / 2 + QPointF(0, 3), meet)
        p.setPen(QPen(QColor(150, 104, 66), 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(arm)
    for side, (man, _) in zip((-1, 1), pair):                 # варежки
        colour = PINK if man.girl else RED
        p.setPen(QPen(colour.darker(140), .8))
        p.setBrush(colour)
        p.drawEllipse(meet + QPointF(side * 2.6, 0), 3.8, 3.5)
        p.drawEllipse(meet + QPointF(side * 1.4, -3.2), 1.6, 1.9)


def heart(p, at, size, alpha):
    shape = QPainterPath(at + QPointF(0, size * .9))
    shape.cubicTo(at + QPointF(-size * 1.7, -size * .2), at + QPointF(-size * .8, -size * 1.4), at + QPointF(0, -size * .45))
    shape.cubicTo(at + QPointF(size * .8, -size * 1.4), at + QPointF(size * 1.7, -size * .2), at + QPointF(0, size * .9))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 112, 172, int(255 * alpha)))
    p.drawPath(shape)


def hearts(p, middle, top, now):
    """Маленькие розовые сердечки всплывают между ними; middle — x, top — высота голов."""
    for k in range(5):
        t = (now * .42 + k / 5) % 1.0
        x = middle + math.sin(t * 5.5 + k * 2.3) * (7 + 8 * t) + (k % 3 - 1) * 7
        y = top + 16 - t * 46
        heart(p, QPointF(x, y), 2.6 + 2.2 * math.sin(math.pi * t) + (k % 2) * .8, min(1.0, math.sin(math.pi * t) * 1.5))


def bubble(p, at, text, share, bounds):
    """Облачко с репликой; at — макушка, share 0..1 — выпрыгивает и тает."""
    letters = font(13)
    wide = QFontMetricsF(letters).horizontalAdvance(text) + 22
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
    p.setFont(letters)
    p.setPen(QColor(34, 44, 72))
    p.drawText(box, Qt.AlignCenter, text)
    p.restore()
