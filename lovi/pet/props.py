"""Реквизит сценок: верёвка, петля, шляпа, флаг, палка, лист, лапы, реплики. Рисуем в координатах стола."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from . import body, builds, looks, scenes
from .ink import Ink, face

DARK, CREAM, ROPE = "#1B1420", "#FFF9EF", "#E6B566"
_sizes = {}


def size(hero):
    """(рост, полуширина) героя по самому рисунку: одинаково для готовых, новых и своих."""
    one = body.HEROES[hero]
    key = one.key, id(one.data), builds.chosen
    if key not in _sizes:
        k, w, h = 2, 200, 150
        image = QImage(w * k, h * k, QImage.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        p.scale(k, k)
        p.translate(w / 2, h - 20)
        body.pet(Ink(p), hero, body.Hero(st="idle", t=1.0, sq=1.0, dir=1, ph=0.0, blink=1.0, vx=0.0, look=False, gz=(1.6, 0.0), flip=0.0, par=0.0, x=0.0, y=0.0), 0.0, lambda x: None)
        p.end()
        seen = np.frombuffer(image.constBits(), np.uint8).reshape(h * k, image.bytesPerLine() // 4, 4)[:, :w * k, 3] > 60
        middle = np.flatnonzero(seen[:, (w // 2 - 7) * k:(w // 2 + 7) * k].any(1))      # тонкие уши и рога по бокам не в счёт
        wide = np.flatnonzero(seen[(h - 40) * k:(h - 24) * k].any(0))
        tall = (h - 20) - middle[0] / k if len(middle) else 42.0
        half = (wide[-1] - wide[0]) / k / 2 if len(wide) else 17.0
        _sizes[key] = float(max(26.0, min(64.0, tall))), float(max(11.0, min(26.0, half)))
    return _sizes[key]


def stroke(p, path, wide, ink, edge=2.6):
    p.setBrush(Qt.NoBrush)
    for w, c in ((wide + edge, DARK), (wide, ink)):
        p.setPen(QPen(QColor(c), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)


def rope(p, points):
    path = QPainterPath(QPointF(*points[0]))
    if len(points) == 3:
        path.quadTo(QPointF(*points[1]), QPointF(*points[2]))
    else:
        path.lineTo(QPointF(*points[1]))
    stroke(p, path, 2.4, ROPE)


def loop(p, x, y, a, b, turn=0.0, half=False):
    p.save()
    p.translate(x, y)
    p.rotate(math.degrees(turn))
    path, box = QPainterPath(), QRectF(-a, -b, 2 * a, 2 * b)
    path.arcMoveTo(box, 180)
    path.arcTo(box, 180, 180 if half else 360)
    stroke(p, path, 2.4, ROPE)
    p.restore()


def paw(p, x, y, look, tone):
    p.setPen(Qt.NoPen)
    for r, c in ((6.2, CREAM), (4.6, DARK), (3.3, tone)) if look == "comic" else ((4.6, DARK), (3.4, tone)):
        p.setBrush(QColor(c))
        p.drawEllipse(QPointF(x, y), r, r)


def busy(s):
    """Какими лапами занят: у кого есть свои руки, этих не рисуем."""
    if len(s.paws) == 2:
        return ("l", "r")
    return ("r" if (s.paws[0][0] > s.x) == (s.dir > 0) else "l",) if s.paws else ()


def fur(one):
    """Цвет лап: как у рук самого героя, а если их нет, как у тела."""
    for part in (one.data or {}).get("parts", ()):
        if part["role"] == "arm":
            return next((f["fill"] for f in part["draw"] if "fill" in f), one.c)
    return one.c


def arms(p, s, tone):
    """Лапы от плеч: рисуем позади героя, поэтому подходят любому телу."""
    if not s.paws:
        return
    m, side = s.m, min(15.0, s.m.half * .72)
    c, n = math.cos(s.rot), math.sin(s.rot)
    for i, (x, y) in enumerate(s.paws):
        way = (-1 if i == 0 else 1) if len(s.paws) == 2 else (1 if x > s.x else -1)
        a, b = way * side, -m.tall * .46 * s.ky
        path = QPainterPath(QPointF(s.x + a * c - b * n, s.y + a * n + b * c))
        out = way * 7 if len(s.paws) == 2 else 0
        path.quadTo((path.currentPosition().x() + x) / 2 + out, (path.currentPosition().y() + y) / 2 + (4 if not out else 0), x, y)
        stroke(p, path, 5.4, tone, 3)


def hat(p, x, y, q, half):
    """Ковбойская шляпа падает сверху; широкому герою больше."""
    k = max(.8, min(1.25, half / 17))
    p.save()
    p.translate(x, y - (1 - q) * 46)
    p.rotate(math.degrees((q - 1) * .8 - .08))
    p.scale(k * q, k * q)
    p.setPen(Qt.NoPen)
    for grow, brim, crown in ((2, DARK, DARK), (0, "#A5663A", "#A5663A")):
        p.setBrush(QColor(brim))
        p.drawEllipse(QPointF(0, 0), 21 + grow, 4.6 + grow)
        p.setBrush(QColor(crown))
        p.drawRoundedRect(QRectF(-11 - grow, -15 - grow, 22 + 2 * grow, 15 + 2 * grow), 6.5, 6.5)
    p.setBrush(QColor("#FF6B4A"))
    p.drawRect(QRectF(-11, -5, 22, 4))
    p.restore()


def cloth(x, y, wave):
    path = QPainterPath(QPointF(x + 1, y))
    path.quadTo(x + 18, y + wave, x + 37, y + 3)
    path.lineTo(x + 37, y + 17)
    path.quadTo(x + 18, y + 14 + wave, x + 1, y + 16)
    path.closeSubpath()
    return path


def star(p, x, y, r):
    path = QPainterPath()
    for i in range(10):
        a, q = i * math.pi / 5 - math.pi / 2, r if i % 2 == 0 else r * .45
        (path.lineTo if i else path.moveTo)(x + math.cos(a) * q, y + math.sin(a) * q)
    path.closeSubpath()
    p.setPen(QPen(QColor(DARK), 1.6))
    p.setBrush(QColor("#FFD25E"))
    p.drawPath(path)


def paper(p, w, h):
    """Лист вместо файла, когда вырезать настоящий значок нельзя. Низ листа в нуле."""
    a, b = min(w, h * .8), min(h, w * 1.2)
    fold = a * .28
    path = QPainterPath(QPointF(-a / 2, -b))
    for x, y in ((a / 2 - fold, -b), (a / 2, -b + fold), (a / 2, 0), (-a / 2, 0)):
        path.lineTo(x, y)
    path.closeSubpath()
    p.setPen(QPen(QColor(DARK), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(CREAM))
    p.drawPath(path)
    p.setBrush(QColor("#D8CFC3"))
    p.drawPolygon([QPointF(a / 2 - fold, -b), QPointF(a / 2 - fold, -b + fold), QPointF(a / 2, -b + fold)])
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FF6B4A"))
    p.drawRoundedRect(QRectF(-a * .32, -b * .62, a * .64, b * .13), 2, 2)
    p.setBrush(QColor("#D8CFC3"))
    for n in (0, 1):
        p.drawRoundedRect(QRectF(-a * .32, -b * (.4 - n * .17), a * (.64 - n * .2), b * .08), 1.5, 1.5)


def things(p, s, look, tone):
    """Всё, что держат и ставят: в пиксельном стиле станет пикселями вместе с героем."""
    m = s.m
    if isinstance(s, scenes.Lasso):
        if s.line:
            rope(p, s.line)
        if s.ring:
            loop(p, *s.ring)
        if s.hat > .02:
            jump = abs(math.sin(s.t * 6.5)) * 6 if s.st == "dance" else 0
            hat(p, s.x + 1, s.y - m.tall + 3 - jump, s.hat, m.half)
    elif isinstance(s, scenes.Poke):
        if s.tip and s.paws:
            path = QPainterPath(QPointF(*s.paws[0]))
            path.lineTo(QPointF(*s.tip))
            stroke(p, path, 2.6, "#C08A4E", 2.4)
        if s.flag > .02:
            x, y = flagpole(s)
            path = QPainterPath(QPointF(x, s.y - 1))
            path.lineTo(x, y)
            stroke(p, path, 2.2, CREAM, 2)
            p.setPen(QPen(QColor(DARK), 1.6))
            p.setBrush(QColor("#FF6B4A"))
            p.drawPath(cloth(x, y, math.sin(s.t * 5) * 2))
    elif isinstance(s, scenes.Strong):
        if s.shot is None and not (s.heavy and s.stars):
            p.save()
            place(p, s)
            paper(p, s.target.w, s.target.h)
            p.restore()
        if s.drops:
            p.setPen(Qt.NoPen)
            for i in range(3):
                q = (s.t * 1.6 + i / 3) % 1
                p.setBrush(QColor("#9FD4FF"))
                p.drawEllipse(QPointF(s.x + (1 if i % 2 else -1) * (m.half + 9 + q * 16), s.y - m.tall * .7 - q * 14), 2.6 * (1 - q) + .4, 2.6 * (1 - q) + .4)
        if s.stars:
            for i in range(4):
                a = s.t * 3 + i * 1.57
                star(p, s.x + math.cos(a) * 19, s.y - m.tall - 8 + math.sin(a) * 5, 4.6)
    for x, y in s.paws:
        paw(p, x, y, look, tone)


def flagpole(s):
    return s.x + s.m.half + 7, s.y - 1 - 34 * s.flag


def place(p, s):
    """Кисть туда, где сейчас файл: низ в нуле, поворот вокруг середины."""
    h = s.target.h
    p.translate(s.sheet[0], s.sheet[1] - h / 2)
    p.rotate(math.degrees(s.turn))
    p.translate(0, h / 2)


def pixels(p, box, paint):
    """Тот же реквизит крупными точками."""
    g = looks.GRAIN
    image = QImage(math.ceil(box.width() / g), math.ceil(box.height() / g), QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    q = QPainter(image)
    q.setRenderHints(looks.SMOOTH)
    q.scale(1 / g, 1 / g)
    q.translate(-box.topLeft())
    paint(q)
    q.end()
    small = looks.grains(image)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform, False)
    p.drawImage(QRectF(box.left(), box.top(), small.width() * g, small.height() * g), small)
    p.restore()


def bubble(p, words, x, y, box, side=0):
    """Реплика: светлая плашка с хвостиком, целиком в кадре. side — плашка сбоку от героя, хвостик к нему."""
    font = face(9.5, 700)
    metrics = QFontMetricsF(font)
    w, h = metrics.horizontalAdvance(words) + 17, 19.0
    x += side * w / 2
    at = max(box.left() + w / 2 + 3, min(box.right() - w / 2 - 3, x))
    y = max(box.top() + h / 2 + 3, y)
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    path.addRoundedRect(QRectF(at - w / 2, y - h / 2, w, h), 9.5, 9.5)
    if side:
        edge = at - side * (w / 2 - 1)
        path.addPolygon([QPointF(edge, y - 4), QPointF(edge - side * 6, y), QPointF(edge, y + 4)])
    else:
        tail = max(at - w / 2 + 12, min(at + w / 2 - 12, x))
        path.addPolygon([QPointF(tail - 4, y + h / 2 - 1), QPointF(tail, y + h / 2 + 5), QPointF(tail + 4, y + h / 2 - 1)])
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 46))
    p.drawPath(path.translated(0, 1.4))
    p.setBrush(QColor("#FFFDF9"))
    p.drawPath(path)
    p.setFont(font)
    p.setPen(QColor("#211C18"))
    p.drawText(QRectF(at - w / 2, y - h / 2, w, h), Qt.AlignCenter, words)


def weigh(size_):
    for name, one in (("ГБ", 2 ** 30), ("МБ", 2 ** 20), ("КБ", 2 ** 10)):
        if size_ >= one:
            v = size_ / one
            return (f"{v:.1f}" if v < 10 and name != "КБ" else f"{v:.0f}").replace(".", ",").replace(",0", "") + " " + name
    return f"{size_} Б"


def head(s):
    """(x, y, сторона): реплика над файлом в лапах, над макушкой или сбоку, когда герой висит."""
    if isinstance(s, scenes.Strong):
        high = min(s.sheet[1] - s.target.h, s.y - s.m.tall * s.ky) if not s.stars else s.y - s.m.tall - 14
        return s.x, high - 17, 0
    if isinstance(s, scenes.Hang) and s.mode == "hang":
        side = 1 if s.a > 0 else -1
        return s.x + side * (s.m.half + 12), s.y - s.m.tall * .5, side
    if isinstance(s, scenes.Lasso) and s.hat > .02:
        return s.x, s.y - s.m.tall - 42, 0
    if isinstance(s, scenes.Lasso) and s.st == "held":
        return s.x - s.dir * (s.m.half + 12), s.y - s.m.tall * .5, -s.dir
    return s.x, s.y - s.m.tall - 17, 0


def act(p, s, hero, clock, look, k, box):
    """Вся сценка целиком. box — видимая часть стола, k — точек экрана в единице."""
    from . import shows, stage
    if isinstance(s, shows.Show):
        return stage.act(p, s, hero, clock, look, k, box)
    m, tone = s.m, fur(body.HEROES[hero])
    if isinstance(s, scenes.Strong) and s.shot is not None:         # на месте значка обои: он же у него в лапах
        to = s.target
        p.drawImage(QRectF(to.x, to.y, to.w, to.h), s.shot[1])
    if look == "pixel":
        pixels(p, box, lambda q: arms(q, s, tone))
    else:
        arms(p, s, tone)
    p.save()
    p.translate(s.x, s.y)
    p.rotate(math.degrees(s.rot))
    p.scale(1 + (1 - s.ky) * .25, s.ky)
    pose = m.pose()
    pose.bare = busy(s)
    looks.draw(p, hero, pose, clock, look, k)
    p.restore()
    p.setRenderHints(looks.SMOOTH)
    if isinstance(s, scenes.Strong) and s.shot is not None:
        p.save()
        place(p, s)
        p.drawImage(QRectF(-s.target.w / 2, -s.target.h, s.target.w, s.target.h), s.shot[0])
        p.restore()
    if look == "pixel":
        pixels(p, box, lambda q: things(q, s, look, tone))
    else:
        things(p, s, look, tone)
    if isinstance(s, scenes.Poke) and s.flag > .6:
        x, y = flagpole(s)
        p.setOpacity((s.flag - .6) / .4)
        p.setFont(face(8, 800))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(x + 2, y + 1, 35, 16), Qt.AlignCenter, "МОЁ")
        p.setOpacity(1)
    words = s.words
    if words:
        if isinstance(s, scenes.Strong) and s.size and not s.stars and s.t < 3.7 and words != "Ы-ы-ы-ых!":
            words += " · " + weigh(s.size)
        x, y, side = head(s)
        bubble(p, words, x, y, box, side)
