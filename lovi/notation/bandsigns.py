"""Значки инструментов для меню «Состав»: у каждого свой силуэт, у включённого цвет программы и галочка."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

from ..hotkey.art import trace
from ..widgets import T

HEAD = "M12 4.500a3.800 3.800 0 1 0 0 7.600a3.800 3.800 0 0 0 0-7.600"
WOMAN = HEAD + "M7.300 14V8.500a4.700 5.500 0 0 1 9.400 0V14M4.500 21c.5-3.500 3.500-5.200 7.500-5.200s7 1.700 7.500 5.200"
MAN = HEAD + "M8.300 7.500c2 .6 5.400.4 6.800-1.300M4.500 21c.5-3.500 3.500-5.200 7.500-5.200s7 1.700 7.500 5.200"
UP, DOWN = "M20.500 11V5M18.500 7l2-2l2 2", "M20.500 5v6M18.500 9l2 2l2-2"
GUITAR = "M13.500 11.300a3.300 3.300 0 0 0-4.900-.4c-1 1-1 1.900-2.200 2.400a4.500 4.500 0 1 0 5 5c.5-1.200 1.400-1.200 2.400-2.200a3.300 3.300 0 0 0-.3-4.800"
FIDDLE = "M12 9.500c-2.200 0-3.600 1-3.600 2.900c0 1.100.9 1.300.9 2.400s-1.900 1.300-1.900 3.100c0 2.100 2 3.100 4.600 3.100s4.600-1 4.600-3.100c0-1.800-1.900-2-1.900-3.100s.9-1.300.9-2.400c0-1.900-1.400-2.900-3.600-2.900M12 15V3M10.400 3.300h3.200M10.300 17.800h3.400"
SIGNS = {
    "piano": "M4.500 20V4.500H9c3.200 0 4.300 2 4.300 4.800s1.700 3.300 3.700 4.200s2.500 3 2.500 6.500zM4.500 15.800h14.600M8.300 15.800V20M12 15.800V20M15.700 15.800V20",
    "voice": "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3M6 11a6 6 0 0 0 12 0M12 17v4M9 21h6",
    "man": MAN, "soprano": WOMAN + UP, "alto": WOMAN, "tenor": MAN + UP, "bassvoice": MAN + DOWN,
    "flute": "M3.500 18.200L18.200 3.500l2.300 2.300L5.800 20.500zM9.300 14.700h.1M12 12h.1M14.700 9.300h.1M17.800 8.500l1.700 1.700",
    "guitar": GUITAR + "M12.800 12L19.500 5.300M18 3.500l2.800 2.800M8 16.500h.1",
    "bassguitar": GUITAR + "M12.800 12L20.500 4.300M18.300 3l3 .8l-.3 3M16.200 6.200l-1-1M18.800 8.600l1 1M7 15l2.500 2.500",
    "drums": "M4 10.500a8 3 0 0 0 16 0a8 3 0 0 0-16 0M4 10.500v6.500a8 3 0 0 0 16 0v-6.500M8.500 13.300v6M15.500 13.300v6M10 6L5 2.500M14 6l5-3.500",
    "fiddle": FIDDLE}
SIGNS.update(voice2=SIGNS["voice"], man2=MAN)
SIZES = {"violin1": .84, "violin2": .84, "viola": .92, "cello": 1.0, "bass": 1.08}          # скрипка меньше контрабаса


def draw(p, box, key, tone, on=False):
    path = trace(SIGNS.get(key, SIGNS["fiddle"]))
    k = box.width() / 24
    p.save()
    p.translate(box.center())
    fiddle = key not in SIGNS
    big = SIZES.get(key, 1.0) if fiddle else 1.0
    p.scale(k * big, k * big)
    p.translate(-12, -12.4 if fiddle else -12)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(T["ac"] if on else tone), 1.8 / big, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)
    if key in ("cello", "bass"):                      # шпиль: на нём они стоят на полу
        p.drawLine(QPointF(12, 21), QPointF(12, 23.2))
    p.restore()
    if on:
        spot = QRectF(box.right() - 4.5, box.bottom() - 5.5, 10, 10)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(spot)
        tick = QPainterPath(QPointF(spot.left() + 2.7, spot.top() + 5.2))
        tick.lineTo(spot.left() + 4.4, spot.top() + 6.9)
        tick.lineTo(spot.left() + 7.4, spot.top() + 3.4)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on"]), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(tick)
        p.restore()


def row(key, on):
    """Рисунок для строки меню."""
    return lambda p, box, ink: draw(p, box, key, ink, on)
