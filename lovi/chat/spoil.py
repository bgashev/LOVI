"""Спойлер «Пыль»: разбор ||скрытого|| и частицы поверх него."""
import math
import random
import re

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen

MARK = re.compile(r"\|\|(.+?)\|\|", re.S)
OPEN = .7                     # секунд разлетается пыль
PER = {"text": 11, "card": 46, "photo": 105, "sticker": 38}     # точек площади на одну пылинку
_seeds = {}


def parse(words):
    """«а ||б|| в» → («а б в», [(2, 3)])."""
    plain, ranges, last = "", [], 0
    for found in MARK.finditer(words):
        plain += words[last:found.start()]
        ranges.append((len(plain), len(plain) + len(found.group(1))))
        plain += found.group(1)
        last = found.end()
    return plain + words[last:], ranges


def mask(words):
    return MARK.sub("░░░", words)


def strip(words):
    return parse(words)[0]


def _grains(w, h, kind):
    key = w, h, kind
    if key not in _seeds:
        if len(_seeds) > 300:
            _seeds.clear()
        rnd = random.Random(w * 7919 + h)
        made = []
        for _ in range(min(700, max(12, round(w * h / PER[kind])))):
            if kind == "sticker":                           # круглое облачко: силуэт не угадывается
                a, r = rnd.uniform(0, 6.283), rnd.random() ** .6
                x, y = w / 2 + math.cos(a) * r * w * .42, h / 2 + math.sin(a) * r * h * .42
            else:
                x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            a, v = rnd.uniform(0, 6.283), rnd.uniform(3, 11)
            made.append((x, y, math.cos(a) * v, math.sin(a) * v, rnd.uniform(.9, 2.2), rnd.random(), rnd.random() > .6))
        _seeds[key] = made
    return _seeds[key]


def dust(p, box, kind, colour, t, since=None, at=None):
    """Пыль в box. since — секунд с открытия (None — ещё скрыто), at — откуда разлетается."""
    if since is not None and since >= OPEN:
        return
    w, h = int(box.width()), int(box.height())
    if w < 2 or h < 2:
        return
    groups = {}
    for x, y, vx, vy, life, phase, big in _grains(w, h, kind):
        age = (t / life + phase) % 1
        alpha = math.sin(age * math.pi)
        x, y = x + vx * (age - .5) * life, y + vy * (age - .5) * life
        if since is not None:
            dx, dy = x - (at.x() - box.x() if at else w / 2), y - (at.y() - box.y() if at else h / 2)
            far = math.hypot(dx, dy) or 1
            push = (1 - (1 - since / OPEN) ** 3) * 46
            x, y = x + dx / far * push, y + dy / far * push
            alpha = max(alpha, .5) * (1 - since / OPEN)
        elif kind == "card":                                # мягкие края вместо рамки
            alpha *= max(0.0, min(1.0, x / 34, (w - x) / 34, y / 18, (h - y) / 18))
        level = int(alpha * 4 + .5)
        if level:
            groups.setdefault((level, big), []).append(QPointF(box.x() + x, box.y() + y))
    p.save()
    for (level, big), points in groups.items():
        ink = QColor(colour)
        ink.setAlphaF(min(1.0, level / 4) * .9)
        thin = 1.4 if kind == "text" else 1.6
        p.setPen(QPen(ink, thin * (1.6 if big else 1), Qt.SolidLine, Qt.RoundCap))
        p.drawPoints(points)
    p.restore()


def blurred(pixmap):
    """Размытая копия: уменьшить и растянуть обратно."""
    small = pixmap.scaled(14, 10, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small.scaled(120, 80, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

