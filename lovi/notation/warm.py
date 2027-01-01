"""Нотный движок и шрифты читаются с диска в фоне. На Windows первый раз это занимало секунды, и окно стояло."""
import math
import os
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .. import journal

done = threading.Event()
work = None
LEAST = 2.5       # с: заставку успевают рассмотреть, даже если всё готово сразу


def load():
    try:
        from ..analysis.score import engrave
        from . import page  # noqa: F401
        with engrave.LOCK:
            kit = engrave._toolkit()
            kit.setInputFrom("abc")
            kit.loadData("X:1\nK:C\nCDEF|")         # первая раскладка дочитывает шрифты
            kit.renderToSVG(1)
    except Exception:
        journal.note()                                      # не вышло здесь — страница скажет сама
    done.set()


def start():
    global work
    if work is None:
        work = threading.Thread(target=load, daemon=True)
        work.start()


def finish():
    """Дождаться: ноты передают из другого инструмента, страница нужна сразу."""
    start()
    work.join()


def ready():
    return done.is_set() or os.environ.get("QT_QPA_PLATFORM") == "offscreen"


class Waiting(QWidget):
    """Пока движок просыпается: ноты плывут по волне нотного стана."""

    def __init__(self, parent, then):
        super().__init__(parent)
        self.then, self.born = then, time.monotonic()
        self.setAccessibleName("Открываю нотный редактор")
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)
        self.clock.start()
        start()
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()

    def step(self):
        if done.is_set() and time.monotonic() - self.born > LEAST:
            self.clock.stop()
            return self.then()
        self.update()

    @staticmethod
    def wave(x, now):
        """Высота волны и её наклон в точке x (0…1): у краёв стан ровный."""
        calm = max(0.0, math.sin(math.pi * x)) ** 1.3
        return 24 * calm * math.sin(6.6 * x - now * 2.4) + 9 * calm * math.sin(12 * x + now * 1.5)

    def paintEvent(self, _):
        from . import glyphs
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        now = time.monotonic() - self.born
        show = min(1.0, now / .35)
        wide = min(560.0, self.width() * .7)
        left, middle, gap = (self.width() - wide) / 2, self.height() / 2 - 24, 13.0
        ink = QColor(T["mu"])
        for line in range(5):                        # линейки прочерчиваются слева направо
            path, end = QPainterPath(), min(1.0, max(0.0, now * 1.7 - line * .07))
            for n in range(int(60 * end) + 1):
                x = n / 60
                spot = QPointF(left + x * wide, middle + (line - 2) * gap + self.wave(x, now))
                path.lineTo(spot) if n else path.moveTo(spot)
            ink.setAlphaF(.5 * show)
            p.setPen(QPen(ink, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        for n in range(7):                           # ноты плывут справа налево и тают у краёв
            x = 1 - (now * .13 + n / 7) % 1
            seen = min(1.0, max(0.0, (now - .4 - n * .08) * 3)) * min(1.0, math.sin(math.pi * x) * 2.2)
            if seen <= 0:
                continue
            step = (0, 3, 1, 4, 2, 5, 3)[n]
            tone = QColor(T["ac" if n % 3 == 0 else "fg"])
            tone.setAlphaF(seen)
            p.save()
            p.translate(left + x * wide, middle + (2 - step / 2) * gap + self.wave(x, now))
            p.rotate((self.wave(x + .01, now) - self.wave(x - .01, now)) / (wide * .02) * 40)
            p.scale(gap / 250, gap / 250)
            p.translate(-150, 0)
            p.fillPath(glyphs.note((2, 3, 2, 4, 3, 2, 3)[n]), tone)
            p.restore()
        text(p, QRectF(0, middle + 96, self.width(), 24), "Раскладываю ноты" + "." * (1 + int(now * 2.5) % 3), 14, T["mu"], 600)
