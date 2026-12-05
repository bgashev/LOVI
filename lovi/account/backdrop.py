"""Фон окна входа: медленные размытые пятна акцента под матовым покрытием."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRadialGradient

from ..widgets import T

SMALL = 6  # пятна считаются уменьшенными: так дешевле и мягче
# цвет (None — акцент), где (доли окна), радиус, плотность, скорость, фаза
SPOTS = ((None, .18, .24, .52, .24, .23, 0.0),
         ("#B3245F", .86, .74, .56, .13, .17, 2.1),
         ("#FFB25A", .74, .08, .40, .17, .29, 4.0),
         (None, .30, .96, .46, .13, .13, 5.3))
_grain = None


def grain() -> QPixmap:
    """Плитка зерна для матового эффекта; рисуется один раз."""
    global _grain
    if _grain is None:
        dice = random.Random(7)
        image = QImage(128, 128, QImage.Format_ARGB32)
        for y in range(128):
            for x in range(128):
                tone = 255 if dice.random() < .5 else 0
                image.setPixelColor(x, y, QColor(tone, tone, tone, dice.randrange(11)))
        _grain = QPixmap.fromImage(image)
    return _grain


def paint(p: QPainter, width: int, height: int, seconds: float):
    base = QColor(T["bg"])
    dark = base.lightness() < 128
    small = QImage(max(1, width // SMALL), max(1, height // SMALL), QImage.Format_RGB32)
    small.fill(base)
    q = QPainter(small)
    q.setPen(Qt.NoPen)
    w, h = small.width(), small.height()
    for colour, x, y, radius, strength, speed, phase in SPOTS:
        centre = QPointF(w * (x + .10 * math.sin(seconds * speed + phase)),
                         h * (y + .12 * math.cos(seconds * speed * .8 + phase)))
        reach = max(w, h) * radius * (1 + .08 * math.sin(seconds * speed * 1.4 + phase))
        glow = QRadialGradient(centre, reach)
        for at, share in ((0, 1.0), (.5, .42), (1, 0.0)):
            tint = QColor(colour or T["ac"])
            tint.setAlphaF(strength * share * (.8 if dark else 1.0))
            glow.setColorAt(at, tint)
        q.fillRect(small.rect(), glow)
    q.end()
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    area = QRectF(0, 0, width, height)
    p.drawImage(area, small)
    veil = QColor("#FFFFFF")
    veil.setAlphaF(.025 if dark else .30)
    p.fillRect(area, veil)
    p.drawTiledPixmap(area, grain())
    p.restore()
