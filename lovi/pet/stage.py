"""Реквизит номеров из shows.py и сам персонаж внутри номера. Рисуем в координатах стола."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient

from . import body, looks, props, shows
from .body import ease
from .scenes import bump, seg

DARK, WHITE = props.DARK, "#FFF9EF"


def shape(p, points, fill, line=DARK, wide=1.4):
    path = QPainterPath(QPointF(*points[0]))
    for one in points[1:]:
        path.lineTo(*one)
    path.closeSubpath()
    p.setPen(QPen(QColor(line), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin) if line else Qt.NoPen)
    p.setBrush(QColor(fill))
    p.drawPath(path)


def dot(p, x, y, a, b, fill, line=None, wide=1.4):
    p.setPen(QPen(QColor(line), wide) if line else Qt.NoPen)
    p.setBrush(QColor(fill) if fill else Qt.NoBrush)
    p.drawEllipse(QPointF(x, y), max(.01, a), max(.01, b))


def box(p, x, y, w, h, r, fill, line=None, wide=1.4):
    p.setPen(QPen(QColor(line), wide) if line else Qt.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def road(p, points, wide, ink):
    path = QPainterPath(QPointF(*points[0]))
    for one in points[1:]:
        path.lineTo(*one)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(ink), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


def rnd(n):
    v = math.sin(n * 127.1 + 311.7) * 43758.5453
    return v - math.floor(v)


# --- отдельные вещи ----------------------------------------------------------
def portal(p, x, y, grow, tone, light, clock, front=False):
    if grow <= .02:
        return
    p.save()
    p.translate(x, y)
    p.scale(grow, grow)
    if front:                                       # ближний край поверх ныряющего
        p.setPen(QPen(QColor(tone), 3, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(-21, -5, 42, 10), 180 * 16, 180 * 16)
    else:
        p.setOpacity(.3)
        dot(p, 0, 0, 27, 8, tone)
        p.setOpacity(1)
        dot(p, 0, 0, 24, 6.8, tone)
        dot(p, 0, 0, 20, 4.8, "#120B26")
        for i in range(6):
            a = clock * 4 + i
            dot(p, math.cos(a) * 25, math.sin(a) * 6.5, 1.3, 1.3, light)
    p.restore()


def cannon(p, s):
    if s.show <= .02:
        return
    p.save()
    p.translate(s.gun - s.way * bump(s.t, 2.4, .4) * 9, s.ground)
    p.scale(s.show, s.show)
    p.save()
    p.translate(0, -14)
    p.rotate(s.way * 42)
    p.scale(1 + bump(s.t, 1.6, .8) * .05, 1 - bump(s.t, 2.4, .4) * .12)
    box(p, -13, -28, 26, 38, 10, "#2B2F4A", DARK)
    box(p, -16, -32, 32, 8, 4, "#414A72", DARK)
    box(p, -9, -22, 4, 24, 2, "#59618A")
    p.restore()
    dot(p, -s.way * 2, -9, 9.5, 9.5, "#8A5A34", DARK)
    for i in range(4):
        a = i * math.pi / 4
        road(p, [(-s.way * 2 - math.cos(a) * 8, -9 - math.sin(a) * 8), (-s.way * 2 + math.cos(a) * 8, -9 + math.sin(a) * 8)], 1.4, "#5C3A20")
    dot(p, -s.way * 2, -9, 2.4, 2.4, "#FFD25E")
    if s.fuse > 0:
        a = -s.way * (20 - s.fuse * 8), -22 + s.fuse * 3
        road(p, [(-s.way * 10, -16), (-s.way * 16, -24), a], 1.4, "#F0E4C9")
        props.star(p, a[0], a[1], 3 + rnd(int(s.t * 30)) * 3)
    p.restore()


def cracks(p, s):
    if s.cracks <= .02:
        return
    ox, oy = s.hit[0], s.hit[1] - s.m.tall * 1.1
    p.save()
    p.setOpacity(min(1.0, s.cracks * 1.2))
    for i in range(11):
        a = i / 11 * math.tau + rnd(i) * .4
        far = (38 + rnd(i + 9) * 45) * s.cracks
        points = [(ox, oy)]
        for j in range(1, 5):
            r, q = far * j / 4, a + (rnd(i * 7 + j) - .5) * .34
            points.append((ox + math.cos(q) * r, oy + math.sin(q) * r))
        road(p, [(x + 1, y + 1) for x, y in points], .8, "#23184A")
        road(p, points, 1.1, "#FFFFFF")
    for r in (14, 29):
        ring = []
        for i in range(12):
            a, far = i / 11 * math.tau + rnd(i % 11) * .4, r * s.cracks * (.85 + rnd(i % 11 + r) * .3)
            ring.append((ox + math.cos(a) * far, oy + math.sin(a) * far))
        road(p, ring, .8, "#FFFFFF")
    p.restore()


def tophat(p, x, y, size, turn=0.0):
    if size <= .02:
        return
    p.save()
    p.translate(x, y)
    p.rotate(turn)
    p.scale(size, size)
    dot(p, 0, 0, 13, 3.4, "#151022", DARK)
    box(p, -8, -18, 16, 18, 2.5, "#2A2340", DARK)
    box(p, -8, -5, 16, 3.6, 1, "#D51F43")
    p.restore()


def cloth(p, x, y, size, share, clock):
    if share <= .02:
        return
    w, h = size[0] * .66 * share + 3, size[1] * .62 * share + 3
    path = QPainterPath(QPointF(x - w, y + h))
    path.quadTo(x - w, y - h * .8, x - 2, y - h)
    path.quadTo(x + w * .9, y - h * .9, x + w, y + h)
    for i in range(2, -3, -1):
        path.quadTo(x + i * w * .4 + w * .2, y + h + 4 + math.sin(clock * 5 + i) * 1.5, x + i * w * .4, y + h)
    path.closeSubpath()
    p.setPen(QPen(QColor(DARK), 1.6))
    p.setBrush(QColor("#D51F43"))
    p.drawPath(path)
    road(p, [(x - 2, y - h * .9), (x - w * .4, y), (x - w * .35, y + h * .9)], 2, "#80152F")


def arrow(p, x, y, turn):
    p.save()
    p.translate(x, y)
    p.rotate(math.degrees(turn))
    shape(p, [(0, 0), (0, 17), (4.3, 13), (7.3, 20), (10.5, 18.4), (7.6, 11.8), (13, 11.5)], "#BFE8FF", "#2B57C8", 1.5)
    p.restore()


def item(p, what, x, y, turn):
    p.save()
    p.translate(x, y)
    p.rotate(math.degrees(turn))
    if what == "sock":
        shape(p, [(-4, -10), (2, -10), (2, -2), (8, 0), (8, 5), (-4, 5)], "#EEF0FF")
        road(p, [(-3.4, -7), (1.4, -7)], 1.4, "#FF5C39")
        road(p, [(-3.4, -4), (1.4, -4)], 1.4, "#FF5C39")
    elif what == "boot":
        shape(p, [(-6, -11), (2, -11), (2, -2), (10, 0), (10, 6), (-6, 6)], "#8A5A34")
        box(p, -7, 5, 18, 3, 1.5, "#4A2F1A")
        box(p, -6, -11, 8, 2.6, 1, "#B98152")
    else:
        tophat(p, 0, 6, .9)
    p.restore()


def ladder(p, s):
    bottom, top, size, more = s.ladder
    dx, dy = top[0] - bottom[0], top[1] - bottom[1]
    flat = abs(dx) > abs(dy)
    wide, total = 7 if flat else s.wide, math.hypot(dx, dy) * size + more
    at = lambda far, side, w=wide: s.on((bottom, top), far, side, w)
    far = 6.0
    while far < total - 3:
        road(p, [at(far, -1), at(far, 1)], 3.2, DARK)
        road(p, [at(far, -1), at(far, 1)], 2, "#C98A4B")
        far += shows.RUNG
    for side in (-1, 1):
        road(p, [at(0, side), at(total, side)], 4.6, DARK)
        road(p, [at(0, side), at(total, side)], 3, "#B4763C")
        road(p, [at(0, side, wide - .6), at(total, side, wide - .6)], .9, "#E0A866")


# --- лапы --------------------------------------------------------------------
def limb(p, a, b, bend, wide, ink):
    path = QPainterPath(QPointF(*a))
    path.quadTo((a[0] + b[0]) / 2 + bend[0], (a[1] + b[1]) / 2 + bend[1], *b)
    props.stroke(p, path, wide, ink, 2.6)


def reach(p, s, tone):
    """Лапы от плеч туда, где перекладина, удочка или рожица."""
    for x, y, side in s.hands:
        limb(p, s.shoulder(side), (x, y), (side * 7, 5), 5.4, tone)


def sleeve(one, usual):
    """Цвет рукава, если рука у героя нарисована линией; иначе цвет лап."""
    for part in (one.data or {}).get("parts", ()):
        if part["role"] == "arm":
            return next((f["line"][:7] for f in part["draw"] if f.get("line")), usual)
    return usual


def legs(p, s, data):
    """Ноги на перекладинах: только у тех, у кого ноги описаны отдельно."""
    one = data.get("legs")
    for x, y, side in s.feet if one else ():
        c, n = math.cos(s.turn), math.sin(s.turn)
        hx, hy = side * one["x"], -one["h"] - 4
        limb(p, (s.x + hx * c - hy * n, s.y + hx * n + hy * c), (x, y), (side * 6, 0), min(6.5, one["wide"]), one["ink"][:7])
        if one["foot"]:
            dot(p, x + side, y, one["size"] * 1.25, one["size"] * .85, one["foot"][:7], DARK, 1)


def hero(p, s, number, clock, look, k):
    """Сам герой: в номере он бывает крупнее, вверх ногами и наполовину в дыре."""
    m = s.m
    pose = m.pose()
    pose.bare = s.bare or props.busy(s)
    data = body.HEROES[number].data or {}
    pose.nolegs = s.nolegs and bool(data.get("legs"))
    p.save()
    if s.clip:
        top, low = s.clip
        p.setClipRect(QRectF(s.x - 200, top if top is not None else low - 400, 400, 400), Qt.IntersectClip)
    up = s.pivot * s.zoom
    p.translate(s.x, s.y + s.sink - up)
    p.rotate(math.degrees(s.turn))
    p.translate(0, up)
    p.scale(s.zoom * s.sx, s.zoom * s.sy)
    p.setOpacity(s.alpha)
    looks.draw(p, number, pose, clock, look, k * s.zoom)
    if s.hat > .02:
        tophat(p, 0, -m.tall + 5, s.hat * max(.8, min(1.2, m.half / 17)))
    p.restore()
    p.setRenderHints(looks.SMOOTH)


# --- номер целиком -----------------------------------------------------------
def behind(p, s, clock, look, cuff, data):
    if isinstance(s, shows.Portal):
        portal(p, s.one, s.ground, s.open[0], "#FF9A3C", "#FFE2B0", clock)
        portal(p, s.two, s.high, s.open[1], "#4FC8FF", "#D6F4FF", clock)
    elif isinstance(s, shows.Cannon):
        if not 1.45 < s.t < 2.4:
            cannon(p, s)
    elif isinstance(s, shows.Magic):
        to, (w, h) = s.target, s.size
        if s.shot and s.gone:                        # на месте значка обои: он «исчез»
            p.drawImage(QRectF(to.x, to.y, w, h), s.shot[1])
        elif not s.shot and not s.gone and s.t > .2:
            p.save()
            p.translate(*s.spot)
            q = shows.back(seg(s.t, .2, .6)) * (1 - seg(s.t, 6.9, 7.3))
            p.scale(q, q)
            props.paper(p, w, h)
            p.restore()
    elif isinstance(s, shows.Fish) and s.grow > .02:
        p.save()
        p.translate(s.pond, s.ground - 2)
        p.scale(s.grow, s.grow)
        dot(p, 0, 0, 24, 6, "#E8F6FF", DARK, 1)
        dot(p, 0, 0, 22, 5, "#2F6FD0")
        dot(p, 0, .5, 16, 3.2, "#1D4A9E")
        for i in range(3):
            q = (clock * .6 + i / 3) % 1
            p.setOpacity((1 - q) * (.9 if s.tug else .45))
            dot(p, 0, 0, 3 + q * 15, .8 + q * 3.4, None, "#FFFFFF", .8)
        p.setOpacity(1)
        fx, way = math.sin(clock * 1.3) * 12, 1 if math.cos(clock * 1.3) > 0 else -1
        dot(p, fx, .8, 3.4, 1.4, "#0D2A66")
        shape(p, [(fx - way * 3, .8), (fx - way * 6, -.8), (fx - way * 6, 2.4)], "#0D2A66", None)
        p.restore()
    elif isinstance(s, shows.Ladder) and s.ladder:
        ladder(p, s)
        legs(p, s, data)
        (bx, by), (tx, ty) = s.ladder[:2]
        if abs(tx - bx) > abs(ty - by):              # лестница над головой: руки за головой
            reach(p, s, cuff)


def ahead(p, s, clock, look, tone, cuff):
    if isinstance(s, shows.Portal):
        portal(p, s.one, s.ground, s.open[0], "#FF9A3C", "#FFE2B0", clock, True)
        if s.stars:
            for i in range(3):
                a = s.t * 5 + i * 2.1
                props.star(p, s.x + math.cos(a) * 16, s.y - 8 + math.sin(a) * 4, 3.6)
    elif isinstance(s, shows.Cannon):
        if 1.45 < s.t < 2.4:
            cannon(p, s)
        if s.flash > 0:
            p.setOpacity(s.flash)
            props.star(p, *s.mouth, 30)
            dot(p, *s.mouth, 9, 9, "#FFFFFF")
            p.setOpacity(1)
        cracks(p, s)
    elif isinstance(s, shows.Magic):
        if s.cloth:
            cloth(p, s.cloth[0], s.cloth[1], s.size, s.cloth[2], clock)
        if 1.7 < s.t < 3.4:
            for i in range(8):
                q = (s.t * 1.3 + i / 8) % 1
                p.setOpacity(math.sin(q * math.pi))
                props.star(p, s.spot[0] + (rnd(i) - .5) * 60, s.spot[1] - s.size[1] / 2 + (rnd(i + 3) - .5) * 50 - q * 10, 2.4 + rnd(i + 5) * 2.4)
            p.setOpacity(1)
        if s.off >= .02:
            tophat(p, *s.held, 1.0, 180 * s.off)
        if s.page:
            x, y, turn = s.page
            p.save()
            p.translate(x, y)
            p.rotate(math.degrees(turn))
            w, h = s.size
            if s.shot:
                p.drawImage(QRectF(-w / 2, -h / 2, w, h), s.shot[0])
            else:
                p.translate(0, h / 2)
                props.paper(p, w, h)
            p.restore()
    elif isinstance(s, shows.Paint):
        fade = 1 - ease(seg(s.t, 5.8, 6.8))
        (cx, cy), r = s.centre, s.R * (.55 + s.fog * .45)
        if s.fog > .02:
            shade = QRadialGradient(cx, cy, r)
            for at, a in ((0, 190), (.75, 156), (1, 0)):
                shade.setColorAt(at, QColor(255, 255, 255, round(a * s.fog)))
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawEllipse(QPointF(cx, cy), r, r)
        p.setOpacity(fade)
        for n, (a, b) in enumerate(s.LINES):
            q = seg(s.t, a, b)
            if q > 0:
                road(p, [s.line(n, q * i / 24) for i in range(25)], 3.2, "#4A5AA8")
        p.setOpacity(1)
    elif isinstance(s, shows.Thief) and s.copy:
        x, y, turn = s.copy
        p.setOpacity(.92 if s.t < 6.0 else 1 - seg(s.t, 6.5, 6.9))
        arrow(p, x, y, turn)
        p.setOpacity(1)
        if 2.8 < s.t < 4.1:
            for i in range(3):
                a = s.x - s.dir * (s.m.half + 6 + i * 5)
                road(p, [(a, s.y - 8 - i * 10), (a - s.dir * 12, s.y - 8 - i * 10)], 1.4, "#FFFFFF")
    elif isinstance(s, shows.Fish):
        if s.tip and s.hands:
            x, y, _ = s.hands[0]
            road(p, [(x, y), (x + s.dir * 6, y - 15), s.tip], 3.4, DARK)
            road(p, [(x, y), (x + s.dir * 6, y - 15), s.tip], 2, "#C08A4E")
        if s.hook:
            road(p, [s.tip, s.hook], .8, "#FFFFFF")
            dot(p, *s.hook, 2.4, 2.4, "#FF5C39", DARK, 1)
        for what, x, y, turn, seen in s.items:
            if seen <= .02:
                continue
            p.setOpacity(seen)
            item(p, what, x, y, turn)
            if what == "sock" and s.t > s.CATCH[0] + .8:
                for i in range(3):
                    road(p, [(x - 5 + i * 5 + math.sin(k * 1.8 + clock * 5) * 1.4, y - 12 - k * 3) for k in range(5)], .9, "#A8E063")
            p.setOpacity(1)
    elif isinstance(s, shows.Ladder) and s.ladder:
        (bx, by), (tx, ty) = s.ladder[:2]
        if abs(tx - bx) <= abs(ty - by):
            reach(p, s, cuff)
    if isinstance(s, (shows.Fish, shows.Paint)) or isinstance(s, shows.Ladder) and s.ladder:
        for x, y, _ in s.hands:
            props.paw(p, x, y, look, tone)
    for x, y in s.paws:
        props.paw(p, x, y, look, tone)


def act(p, s, number, clock, look, k, frame):
    """Весь номер: что позади, герой, что впереди, и реплика."""
    one = body.HEROES[number]
    tone, data = props.fur(one), one.data or {}
    cuff = sleeve(one, tone)

    def under(q):
        behind(q, s, clock, look, cuff, data)
        props.arms(q, s, cuff)

    if look == "pixel":
        props.pixels(p, frame, under)
    else:
        under(p)
    hero(p, s, number, clock, look, k)
    if look == "pixel":
        props.pixels(p, frame, lambda q: ahead(q, s, clock, look, tone, cuff))
    else:
        ahead(p, s, clock, look, tone, cuff)
    if s.words:
        high = s.m.tall * s.zoom + (30 if s.hat > .02 else 15)
        props.bubble(p, s.words, s.x, s.y - high, frame)
