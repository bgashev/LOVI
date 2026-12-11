"""Рисунки разделов «Линия»: тонкий чертёж, один акцент, по дорожкам бежит свет."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from ..widgets import T

WIDE, HIGH = 184, 112


def poly(*points):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    return path


def box(x, y, w, h, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def ring(x, y, r):
    path = QPainterPath()
    path.addEllipse(QPointF(x, y), r, r)
    return path


def sun():
    rays = []
    for step in range(8):
        a = math.radians(step * 45)
        rays.append(poly((92 + 32 * math.sin(a), 56 - 32 * math.cos(a)),
                         (92 + 41 * math.sin(a), 56 - 41 * math.cos(a))))
    half = QPainterPath(QPointF(92, 32))
    half.arcTo(QRectF(68, 32, 48, 48), 90, -180)
    return [ring(92, 56, 24), *rays], [half], [poly((68, 56), (22, 56)), poly((116, 56), (162, 56))]


def folder():
    return ([poly((52, 36), (60, 28), (80, 28), (88, 37), (124, 37), (132, 45), (132, 80),
                  (124, 88), (60, 88), (52, 80), (52, 36)), poly((52, 47), (132, 47)),
             poly((84, 59), (92, 67), (100, 59))], [],
            [poly((92, 4), (92, 57)), poly((52, 66), (34, 66), (34, 90), (20, 90)),
             poly((132, 66), (150, 66), (150, 90), (164, 90))])


def person():
    shoulders = QPainterPath(QPointF(66, 88))
    shoulders.cubicTo(70, 62, 114, 62, 118, 88)
    return ([box(56, 16, 72, 84, 14), ring(92, 48, 13), shoulders], [],
            [poly((56, 40), (38, 40), (38, 24), (22, 24)), poly((56, 66), (18, 66)),
             poly((128, 40), (146, 40), (146, 24), (162, 24)), poly((128, 66), (166, 66))])


def tray():
    return ([box(20, 80, 144, 22, 11), ring(36, 91, 4), ring(50, 91, 4), box(62, 14, 100, 44, 12),
             box(72, 24, 24, 24, 7), poly((104, 31), (150, 31)), poly((104, 42), (134, 42))],
            [ring(112, 91, 5)],
            [poly((112, 86), (112, 58)), poly((62, 36), (34, 36), (34, 54), (20, 54))])


def chip():
    legs = [poly((x, a), (x, b)) for x in (81, 92, 103) for a, b in ((34, 28), (78, 84))]
    tracks = [poly((70, 41), (50, 41), (50, 23), (32, 23)), poly((70, 56), (17, 56)),
              poly((70, 71), (50, 71), (50, 89), (34, 89)),
              poly((114, 41), (134, 41), (134, 23), (154, 23)), poly((114, 56), (167, 56)),
              poly((114, 71), (134, 71), (134, 89), (152, 89))]
    return [box(70, 34, 44, 44, 10), box(76, 40, 32, 32, 6), *legs], [], tracks


def refresh():
    round_ = QRectF(64, 28, 56, 56)
    top = QPainterPath()
    top.arcMoveTo(round_, 180)
    top.arcTo(round_, 180, -140)
    low = QPainterPath()
    low.arcMoveTo(round_, 0)
    low.arcTo(round_, 0, -140)
    return ([top, low, poly((115, 24), (115, 38), (101, 38)), poly((69, 88), (69, 74), (83, 74)),
             poly((83, 56), (89, 62), (101, 50))], [],
            [poly((40, 56), (20, 56)), poly((144, 56), (164, 56))])


def beacon():
    return ([ring(92, 56, 10), ring(92, 56, 28), box(140, 40, 20, 32, 6)], [ring(92, 56, 4)],
            [poly((102, 56), (140, 56)), poly((64, 56), (20, 56)), poly((92, 28), (92, 8), (44, 8))])


ART = {"drop": beacon, "theme": sun, "folder": folder, "user": person, "tray": tray, "box": chip,
       "system": refresh}


def _part(path, start, end):
    """Кусок линии по долям длины."""
    steps = max(2, int(path.length() * (end - start) / 3))
    made = QPainterPath(path.pointAtPercent(start))
    for step in range(1, steps + 1):
        made.lineTo(path.pointAtPercent(start + (end - start) * step / steps))
    return made


_built = {}


def paint(p, key, drawn, clock):
    """drawn 0..1 — насколько прочерчен рисунок; clock — секунды для бегущего света."""
    if key not in _built:   # контуры строятся один раз, а не каждый кадр
        _built[key] = ART[key]()
    lines, solid, tracks = _built[key]
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(Qt.NoBrush)
    pen = QPen(QColor(T["fg"]), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    faint = QColor(T["fg"])
    faint.setAlphaF(.35)
    for index, path in enumerate(lines):
        share = max(0.0, min(1.0, drawn * 1.6 - index * .05))
        if share > 0:
            p.setPen(pen)
            p.drawPath(path if share >= 1 else _part(path, 0, share))
    for path in solid:
        colour = QColor(T["ac"])
        colour.setAlphaF(.9 * drawn)
        p.fillPath(path, colour)
    for index, path in enumerate(tracks):
        share = max(0.0, min(1.0, drawn * 1.8 - .5 - index * .06))
        if share <= 0:
            continue
        p.setPen(QPen(faint, 1.2, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path if share >= 1 else _part(path, 0, share))
        end = path.pointAtPercent(1)
        if share >= 1:
            p.setPen(pen)
            p.drawEllipse(end, 2.6, 2.6)
            at = (clock / 3.4 + index * .23) % 1
            p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(_part(path, max(0.0, at - .1), at + .001 if at < .999 else 1))
    p.restore()
