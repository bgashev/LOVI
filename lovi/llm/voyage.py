"""«Перелёт»: сфера с пустого экрана сама летит к ответу, а не пропадает и не появляется заново."""
import time

from PySide6.QtCore import QEasingCurve, QPointF, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from .. import pace
from . import swarm

LONG, PATIENCE = .72, 1.2       # сколько летим и сколько ждём, пока ответ займёт своё место


class Voyage(QWidget):
    def __init__(self, page, orb, landing):
        """orb — большая сфера; landing() → маленькая у ответа, когда ей уже есть где стоять, иначе None."""
        super().__init__(page)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(page.rect())
        self.cloud, self.zoom = orb.cloud, orb.zoom
        self.start = QPointF(orb.mapTo(page, orb.rect().center()))
        self.landing, self.end, self.small = landing, None, None
        self.born, self.left = time.monotonic(), None
        self.over = False
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)
        self.show()
        self.raise_()
        self.clock.start()
        self.shown = (self.start, self.zoom, 1.0)

    def step(self):
        now = time.monotonic()
        small = self.landing()
        if small is not None and isValid(small):
            small.ghost, self.small = True, small
            self.end = QPointF(small.mapTo(self.parentWidget(), small.rect().center())), small.zoom
            self.left = self.left or now
        elif self.left is None and now - self.born > PATIENCE:
            return self.land()
        self.cloud.advance("think")
        if self.left is not None:
            t = min(1.0, (now - self.left) / LONG)
            k = QEasingCurve(QEasingCurve.InOutCubic).valueForProgress(t)
            shrink = QEasingCurve(QEasingCurve.OutCubic).valueForProgress(t)
            goal, zoom = self.end
            bend = QPointF(0, -70 * 4 * k * (1 - k) * .5)       # летит дугой, а не по линейке
            self.shown = (self.start + (goal - self.start) * k + bend, self.zoom + (zoom - self.zoom) * shrink, 1 - k)
            if t >= 1:
                return self.land()
        self.raise_()           # карточка ответа проявляется снимком и легла бы поверх
        self.update()

    def land(self):
        if self.over:
            return
        self.over = True
        self.clock.stop()
        small = self.small or getattr(self.parentWidget(), "mini", None)
        if small is not None and isValid(small):
            small.cloud = self.cloud                # те же искры: посадки не видно
            small.ghost = False
            small.update()
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        centre, zoom, halo = self.shown
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(centre)
        p.scale(zoom, zoom)
        p.setOpacity(halo)
        if halo > .02:
            swarm.paint_halo(p, QPointF(0, 0), 104.0)
        p.setOpacity(1)
        self.cloud.paint(p, QPointF(0, 0), 72.0)
        p.end()
