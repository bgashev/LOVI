"""Едва заметные рисунки справа в настройках: по одному на раздел."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from .widgets import T


def _tone(key, alpha):
    color = QColor(T[key])
    color.setAlpha(alpha)
    return color


def draw(p, kind, area, shown=1.0):
    """kind — значок раздела; area — свободный квадрат, рисуем в сетке 200×200."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setOpacity(max(0.0, min(1.0, shown)))
    p.translate(area.center() + QPointF(0, 14 * (1 - shown)))
    p.scale(area.width() / 200, area.width() / 200)
    line = QPen(_tone("fg", 26), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    warm = QPen(_tone("ac", 80), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(line)
    p.setBrush(Qt.NoBrush)
    soft = _tone("fg", 10)

    def ring(x, y, r, fill=None, pen=None):
        p.setPen(pen or line)
        p.setBrush(fill or Qt.NoBrush)
        p.drawEllipse(QPointF(x, y), r, r)

    def box(x, y, w, h, r, fill=None, pen=None):
        p.setPen(pen or line)
        p.setBrush(fill or Qt.NoBrush)
        p.drawRoundedRect(QRectF(x, y, w, h), r, r)

    def path(points, pen=None, closed=False):
        shape = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            shape.lineTo(QPointF(*point))
        if closed:
            shape.closeSubpath()
        p.setPen(pen or line)
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)

    if kind == "folder":  # листы ныряют в папку
        p.save()
        p.rotate(-9)
        box(-44, -74, 62, 78, 8, soft)
        p.rotate(20)
        box(-8, -66, 60, 76, 8, soft, warm)
        p.restore()
        path([(-76, -22), (-30, -22), (-16, -6), (76, -6), (76, 66), (-76, 66)], closed=True)
        path([(-76, 14), (76, 14)])
    elif kind == "link":  # панель задач, значок и всплывающая карточка
        box(-86, 34, 172, 34, 17, soft)
        for x in (-62, -38, -14):
            ring(x, 51, 7)
        ring(52, 51, 9, _tone("ac", 40), warm)
        box(-22, -56, 104, 60, 16, soft)
        path([(-4, -36), (56, -36)])
        path([(-4, -18), (34, -18)])
        path([(52, 12), (52, 30)], warm)
    elif kind == "refresh":  # круговорот вокруг искры
        p.setPen(line)
        p.drawArc(QRectF(-68, -68, 136, 136), 35 * 16, 140 * 16)
        p.drawArc(QRectF(-68, -68, 136, 136), 215 * 16, 140 * 16)
        path([(62, -60), (56, -39), (35, -45)])
        path([(-62, 60), (-56, 39), (-35, 45)])
        spark = QPainterPath(QPointF(0, -34))
        for x, y in ((34, 0), (0, 34), (-34, 0), (0, -34)):
            spark.quadTo(QPointF(0, 0), QPointF(x, y))
        p.setPen(warm)
        p.setBrush(_tone("ac", 30))
        p.drawPath(spark)
        ring(0, 0, 90, pen=QPen(_tone("fg", 18), 1.4, Qt.DotLine))
    elif kind == "badge":  # пропуск на ленте
        path([(-34, -88), (0, -52), (34, -88)], warm)
        box(-52, -52, 104, 132, 16, soft)
        box(-12, -46, 24, 7, 3.5)
        ring(0, -8, 22, _tone("ac", 40), warm)
        path([(-30, 36), (30, 36)])
        path([(-20, 54), (20, 54)])
        ring(0, 0, 92, pen=QPen(_tone("fg", 18), 1.4, Qt.DotLine))
    else:  # тема: солнце и луна пополам, вокруг образцы цвета
        ring(0, 0, 50)
        half = QPainterPath(QPointF(0, -50))
        half.arcTo(QRectF(-50, -50, 100, 100), 90, -180)
        p.fillPath(half, _tone("ac", 38))
        path([(0, -50), (0, 50)])
        ring(0, 0, 80, pen=QPen(_tone("fg", 18), 1.4, Qt.DotLine))
        for x, y, r, key in ((69, -40, 11, "ac"), (-76, 24, 8, "fg"), (24, 76, 6, "ac")):
            ring(x, y, r, _tone(key, 40), QPen(Qt.NoPen))
    p.restore()
