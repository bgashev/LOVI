"""Значки «Текста с экрана» и эталонная иллюстрация к ним."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from .. import voiceparts

LINES = {  # на поле 24×24
    "scan": [[(4, 9), (4, 4), (9, 4)], [(15, 4), (20, 4), (20, 9)], [(20, 15), (20, 20), (15, 20)],
             [(9, 20), (4, 20), (4, 15)], [(8, 9), (16, 9)], [(8, 12.5), (16, 12.5)], [(8, 16), (13, 16)]],
    "key": [[(3, 7), (21, 7), (21, 17), (3, 17), (3, 7)], [(7, 11), (7.1, 11)], [(12, 11), (12.1, 11)],
            [(17, 11), (17.1, 11)], [(8, 14), (16, 14)]],
    "lang": [[(3, 6), (13, 6)], [(8, 4), (8, 6)], [(11, 6), (9, 11), (4, 15)], [(6, 9), (9, 13), (12, 15)],
             [(12, 20), (16.5, 11), (21, 20)], [(13.6, 17), (19.4, 17)]],
    "copy": [[(9, 9), (20, 9), (20, 20), (9, 20), (9, 9)], [(5, 15), (4, 15), (4, 4), (15, 4), (15, 5)]],
    "qr": [[(4, 4), (10, 4), (10, 10), (4, 10), (4, 4)], [(14, 4), (20, 4), (20, 10), (14, 10), (14, 4)],
           [(4, 14), (10, 14), (10, 20), (4, 20), (4, 14)], [(14, 14), (16, 14)], [(20, 14), (20, 16)],
           [(14, 20), (14, 17)], [(18, 20), (20, 20)]],
    "line": [[(4, 12), (20, 12)], [(14, 6), (20, 12), (14, 18)]],
    "ai": [[(12, 3), (14, 10), (21, 12), (14, 14), (12, 21), (10, 14), (3, 12), (10, 10), (12, 3)]],
    "again": [[(20, 12), (18, 17), (12, 20), (6, 17), (4, 12), (6, 7), (12, 4), (17, 6), (20, 9)],
              [(20, 4), (20, 9), (15, 9)]],
    "open": [[(14, 4), (20, 4), (20, 10)], [(20, 4), (11, 13)], [(19, 14), (19, 19), (5, 19), (5, 5), (10, 5)]],
    "close": [[(7, 7), (17, 17)], [(7, 17), (17, 7)]],
    "chat": [[(4, 5), (20, 5), (20, 17), (11, 17), (6, 21), (6, 17), (4, 17), (4, 5)]],
}


def draw(p, kind, center, size, colour, width=1.8):
    p.save()
    p.translate(center.x() - size / 2, center.y() - size / 2)
    p.scale(size / 24, size / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), width * 24 / size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    for line in LINES[kind]:
        path.moveTo(*line[0])
        for point in line[1:]:
            path.lineTo(*point)
    p.drawPath(path)
    p.restore()


def icon(kind, colour):
    pix = QPixmap(48, 48)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    draw(p, kind, QPointF(24, 24), 46, colour, 1.9)
    p.end()
    return QIcon(pix)


def _sign(p, glyph, rect, colour):
    draw(p, glyph[3:], rect.center(), rect.width() - 1, colour)


def art(kind):
    name = "st:" + kind
    voiceparts.EXTRA.setdefault(name, _sign)
    return voiceparts.badge(name)
