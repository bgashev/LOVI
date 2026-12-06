"""Фон окна входа: коралловая жидкость, которой с каждым шагом всё больше."""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath

from ..widgets import T

WAVE = 550.0  # длина волны
# непрозрачность, подъём над основной волной, секунд на длину волны, сдвиг
LAYERS = ((.075, 22, 11.0, .35), (.28, 0, 7.0, 0.0))


def surface(height: float, level: float) -> float:
    """Где у жидкости поверхность; level: 0 на донышке, 1 около середины окна, выше — до верха."""
    return height - 60 - level * height * .405


def paint(p: QPainter, width: int, height: int, seconds: float, level: float):
    p.fillRect(0, 0, width, height, QColor(T["bg"]))
    p.save()
    p.setPen(Qt.NoPen)
    base = surface(height, level) + 40
    for alpha, lift, period, offset in LAYERS:
        shift = (seconds / period + offset) % 1 * math.tau
        path = QPainterPath(QPointF(0, height))
        for x in range(0, width + 12, 12):
            path.lineTo(x, base - lift + 18 * math.sin(x / WAVE * math.tau + shift))
        path.lineTo(width, height)
        tint = QColor(T["ac"])
        tint.setAlphaF(alpha)
        p.fillPath(path, tint)
    p.restore()
