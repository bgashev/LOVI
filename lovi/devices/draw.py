"""Рисунки «Удалённого управления»: стеклянный компьютер, матовые значки."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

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
    "next": "M5 12h14M13 6l6 6-6 6", "help": "M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17M9.500 9.700a2.500 2.500 0 1 1 3.700 2.200c-.8.500-1.200 1-1.200 1.900M12 16.700h.1", "flag": "M6 21V4h11l-2 4 2 4H6", "pin4": "M7.500 7h9A3.500 3.500 0 0 1 20 10.500v3a3.500 3.500 0 0 1-3.500 3.500h-9A3.500 3.500 0 0 1 4 13.500v-3A3.500 3.500 0 0 1 7.500 7M8 12h.1M12 12h.1M16 12h.1", "fold": "M7 10l5 5 5-5", "pen": "M5 19l1-4L16 5l3 3L9 18zM14 7l3 3"})
KINDS = {"job": "bolt", "hk": "wins"}


def dark():
    return QColor(T["bg"]).lightness() < 128


def glyph(kind):
    from .catalog import GIVE
    return GIVE[kind].icon if kind in GIVE else KINDS.get(kind, "bolt")


def faded(colour, alpha):
    c = QColor(colour)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


_made = {}


def panes(size, ball, glasses, on=True, tone=None, ground="bg"):
    """Матовое стекло эталона: цветной круг просвечивает сквозь пластинки. Рисуется один раз, в двойном размере."""
    from ..mosaic import soft_copy
    key = (size, tuple(ball), tuple(glasses), on, tone, ground, T["bg"], T["card"], T["ac"], T["mu"])
    if key in _made:
        return _made[key]

    def canvas(fill):
        image = QImage(size[0] * 2, size[1] * 2, QImage.Format_ARGB32_Premultiplied)
        image.fill(fill)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(2, 2)
        return image, p

    def circle(p):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tone or T["ac"]) if on else faded(T["mu"], .45))
        p.drawEllipse(QRectF(*ball))

    whole = QRectF(0, 0, *size)
    behind, p = canvas(QColor(T[ground]))
    circle(p)
    p.end()
    behind = soft_copy(behind.convertToFormat(QImage.Format_RGB32), 8)
    image, p = canvas(Qt.transparent)
    circle(p)
    for x, y, w, h, r in glasses:
        box, shape = QRectF(x, y, w, h), QPainterPath()
        shape.addRoundedRect(box, r, r)
        p.setPen(Qt.NoPen)
        if not dark():
            for grow, alpha in ((5, 5), (3, 7), (1.5, 9)):
                p.setBrush(QColor(60, 40, 20, alpha))
                p.drawRoundedRect(box.adjusted(-grow, -grow + 3, grow, grow + 3), r + grow, r + grow)
        p.save()
        p.setClipPath(shape)
        p.drawImage(whole, behind)
        veil = QLinearGradient(box.topLeft(), box.bottomLeft())
        tint = "#4A443E" if dark() else "#FFFFFF"
        veil.setColorAt(0, faded(tint, .62))
        veil.setColorAt(1, faded(tint, .36))
        p.fillRect(box, veil)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 50 if dark() else 242), 1.6 if min(w, h) > 20 else 1.3))
        p.drawPath(shape)
    p.end()
    if len(_made) > 40:
        _made.clear()
    _made[key] = image
    return image


SHAPES = {"pc": ((80, 0, 74, 74), ((54, 82, 34, 24, 3), (38, 104, 66, 10, 5), (8, 14, 126, 80, 17)), QRectF(8, 14, 126, 80)),
          "lap": ((78, 2, 74, 74), ((20, 18, 108, 78, 14), (6, 96, 136, 12, 5)), QRectF(20, 18, 108, 78))}


def computer(p, x, y, kind, on, ground="bg"):
    """Стеклянный компьютер 164×122. Возвращает его экран."""
    ball, glasses, screen = SHAPES[kind]
    p.drawImage(QRectF(x, y, 164, 122), panes((164, 122), ball, glasses, on, None, ground))
    return screen.translated(x, y)


def lens(p, x, y, icon, over=0.0, size=40):
    """Матовый значок действия."""
    pad = 8
    p.drawImage(QRectF(x - pad, y - pad - 2 * over, size + 2 * pad, size + 2 * pad), panes((size + 2 * pad, size + 2 * pad), (pad + size - 17, pad - 5, 22, 22), ((pad, pad, size, size, size * .33),), ground="card"))
    side = size * .5
    art.sign(p, icon, QRectF(x + (size - side) / 2, y - 2 * over + (size - side) / 2, side, side), T["fg"], 2.0)


def words(p, box, value, size, colour=None, weight=600, display=False, align=Qt.AlignLeft | Qt.AlignVCenter):
    text(p, box, value, size, colour, weight, display, align, elide=True)


def tagged(p, box, icon, word, size, colour, weight=700, after=False):
    """Надпись кнопки со значком, вместе по центру. after — значок справа."""
    from PySide6.QtGui import QFontMetricsF
    from ..studio import face
    side, gap = size + 3.5, 7
    wide = QFontMetricsF(face(size, weight)).horizontalAdvance(word)
    x, y = box.center().x() - (wide + gap + side) / 2, box.center().y() - side / 2
    art.sign(p, icon, QRectF(x + (wide + gap if after else 0), y, side, side), colour, 2.1)
    words(p, QRectF(x + (0 if after else side + gap), box.y(), wide + 4, box.height()), word, size, colour, weight)
