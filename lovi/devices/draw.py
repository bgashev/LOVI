"""Рисунки «Моих устройств»: компьютер с живым экраном из точек, значки, цвета."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QRadialGradient

from ..hotkey import art
from ..studio import text
from ..widgets import T

art.PATHS.update({
    "pc": "M5.500 4h13a2.500 2.500 0 0 1 2.500 2.500v7a2.500 2.500 0 0 1-2.500 2.500h-13a2.500 2.500 0 0 1-2.500-2.500v-7a2.500 2.500 0 0 1 2.500-2.500zM12 16v4M8.500 20h7",
    "lap": "M7 5h10a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM2.500 18.500h19",
    "power": "M12 3.500v8M7 6.600a7.500 7.500 0 1 0 10 0", "video": "M7 5.500h10a3.500 3.500 0 0 1 3.500 3.500v6a3.500 3.500 0 0 1-3.500 3.500H7a3.500 3.500 0 0 1-3.500-3.500V9A3.500 3.500 0 0 1 7 5.500zM10.500 9.500l4 2.500-4 2.500z",
    "note": "M9 17.500V5.500l10-2v12M6.500 15a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5M16.500 13a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5",
    "nomic": "M12 3.500a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0v-5a3 3 0 0 0-3-3M5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3M4 4l16 16",
    "magnet": "M6 4v8a6 6 0 0 0 12 0V4h-4v8a2 2 0 0 1-4 0V4zM6 8h4M14 8h4", "mute": "M4 10v4h4l5 4V6L8 10zM16.500 9.500l5 5M21.500 9.500l-5 5",
    "pen": "M5 19l1-4L16 5l3 3L9 18zM14 7l3 3"})
PALETTE = ("#6AA5FF", "#4FCB96", "#B394FF", "#F2B84B", "#FF7FA8", "#5CC8D8", "#A5C95B")
KINDS = {"job": "bolt", "hk": "wins"}


def dark():
    return QColor(T["bg"]).lightness() < 128


def glyph(kind):
    from .catalog import GIVE
    return GIVE[kind].icon if kind in GIVE else KINDS.get(kind, "bolt")


def tone(device, everyone):
    """Свой цвет у каждого компьютера: не меняется, пока не поменялся сам список."""
    if device is None or device.me:
        return QColor(T["ac"])
    others = sorted(d.id for d in everyone if not d.me)
    return QColor(PALETTE[others.index(device.id) % len(PALETTE)] if device.id in others else PALETTE[0])


def ink(colour):
    """Надпись на цветном."""
    c = QColor(colour)
    return QColor("#14100D") if .299 * c.red() + .587 * c.green() + .114 * c.blue() > 125 else QColor("#FFFFFF")


def faded(colour, alpha):
    c = QColor(colour)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


def round_(x, y, w, h, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


SCREEN = {"pc": QRectF(42, 14, 396, 254), "lap": QRectF(74, 34, 332, 242)}


def body(p, kind, colour):
    """Корпус в поле 480×352."""
    metal = QLinearGradient(0, 0, 0, 352)
    for at, name in ((0, "#5A544D" if dark() else "#FFFFFF"), (.8, "#2B2723" if dark() else "#CFCAC2")):
        metal.setColorAt(at, QColor(name))
    p.setPen(Qt.NoPen)
    y, wide = (340, 210) if kind == "pc" else (331, 230)
    p.save()
    p.translate(240, y)
    p.scale(1, .1)
    glow = QRadialGradient(0, 0, wide)
    glow.setColorAt(0, faded(colour, .5))
    glow.setColorAt(1, faded(colour, 0))
    p.setBrush(glow)
    p.drawEllipse(QPointF(0, 0), wide, wide)
    p.restore()
    p.setBrush(metal)
    if kind == "pc":
        leg = QPainterPath(QPointF(205, 270))
        for x, at in ((275, 270), (284, 326), (196, 326)):
            leg.lineTo(x, at)
        p.drawPath(leg)
        p.drawPath(round_(160, 322, 160, 12, 6))
        p.drawPath(round_(34, 6, 412, 270, 24))
        p.setBrush(QColor("#0D0B0A" if dark() else "#191614"))
        p.drawPath(round_(42, 14, 396, 254, 17))
        return
    p.drawPath(round_(66, 26, 348, 254, 20))
    base = QPainterPath(QPointF(58, 276))
    base.lineTo(422, 276)
    base.lineTo(462, 310)
    base.quadTo(468, 322, 450, 322)
    base.lineTo(30, 322)
    base.quadTo(12, 322, 18, 310)
    base.closeSubpath()
    p.drawPath(base)
    p.setBrush(QColor("#0D0B0A" if dark() else "#191614"))
    p.drawPath(round_(74, 34, 332, 242, 13))
    p.setBrush(QColor("#2B2723" if dark() else "#CFCAC2"))
    p.drawPath(round_(194, 276, 92, 12, 5))


def shine(p, kind):
    box = SCREEN[kind]
    light = QLinearGradient(box.topLeft(), box.bottomRight())
    light.setColorAt(0, QColor(255, 255, 255, 40))
    light.setColorAt(.42, QColor(255, 255, 255, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(light)
    p.drawPath(round_(box.x(), box.y(), box.width(), box.height(), 17 if kind == "pc" else 13))


def dots(p, kind, colour, level, t, alive):
    """Экран из точек: уровень — сколько сделано, рябь — что он жив."""
    box, step = SCREEN[kind], 11
    nx, ny = int((box.width() - 14) // step), int((box.height() - 14) // step)
    x0, y0 = box.center().x() - (nx - 1) * step / 2, box.center().y() - (ny - 1) * step / 2
    piles = [[] for _ in range(7)]
    for x in range(nx):
        top = (1 - level) * (ny + 1) + (math.sin(x * .34 + t * 1.7) * .9 + math.sin(x * .15 - t * 1.1) * 1.1 if alive else 0)
        for y in range(ny):
            k = max(0.0, min(1.0, y - top + .5)) if alive and level > .02 else 0.0
            bright = k * (.45 + .4 * math.sin(x * .5 + y * .4 - t * 2) ** 2)
            piles[min(6, int(bright * 7.4 + (.999 if k else 0)))].append(QPointF(x0 + x * step, y0 + y * step))
    for n, pile in enumerate(piles):
        if pile:
            p.setPen(QPen(faded(colour, (.08 if alive else .06) + n * .128), 2.6 + n * .5, Qt.SolidLine, Qt.RoundCap))
            p.drawPoints(pile)


def lens(p, x, y, size, icon, colour, over=0.0):
    """Матовый значок с цветным кругом за углом; under курсором круг перекатывается."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    r = size * .29
    p.drawEllipse(QPointF(x + size - r * .56 - over * size * .7, y + r * .56 + over * size * .65), r, r)
    box = QRectF(x, y - over * 2, size, size)
    p.setBrush(faded("#3A3530" if dark() else "#F1F1F0", .80))
    p.setPen(QPen(faded(T["fg"], .14), 1.5))
    p.drawRoundedRect(box, size * .35, size * .35)
    art.sign(p, icon, QRectF(box.center().x() - size * .23, box.center().y() - size * .23, size * .46, size * .46), T["fg"], 2.0)


def ring(p, x, y, size, share, icon, colour):
    box = QRectF(x + 2, y + 2, size - 4, size - 4)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(faded(T["fg"], .1), 3.5))
    p.drawEllipse(box)
    p.setPen(QPen(QColor(colour), 3.5, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(box, 90 * 16, -round(360 * 16 * share))
    art.sign(p, icon, QRectF(x + size * .3, y + size * .3, size * .4, size * .4), T["fg"], 2.0)


def words(p, box, value, size, colour=None, weight=600, display=False, align=Qt.AlignLeft | Qt.AlignVCenter):
    text(p, box, value, size, colour, weight, display, align, elide=True)
