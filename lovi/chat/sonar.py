"""«Волна по точкам»: пока никто не выбран, соседи проявляются на поле точек."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, square
from .view import device

STEP, SPEED = 24, 150      # шаг точек и скорость волны, точек в секунду
SEATS = ((-.62, -.40), (.58, -.52), (.52, .50), (-.55, .46), (.86, .02), (-.86, .04), (0, -.82), (0, .80))


class Sonar(QWidget):
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.peers, self.born, self.over, self.me = [], {}, None, ""
        self.setMouseTracking(True)
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(lambda: pace.rest(self.clock, 250) or self.update())

    def show_peers(self, peers, me):
        """peers: [(id, имя)] — только те, кто сейчас в сети."""
        now = time.monotonic()
        self.born = {pid: self.born.get(pid, now + n * .25) for n, (pid, _) in enumerate(peers)}
        self.peers, self.me = list(peers)[:len(SEATS)], me
        self.update()

    def showEvent(self, _):
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()
        self.born = {}

    def middle(self):
        return QPointF(self.width() / 2, self.height() / 2 - 14)

    def reach(self):
        return max(60.0, min(self.width() / 2 - 30, self.height() / 2 - 40))

    def seat(self, n):
        x, y = SEATS[n]
        return self.middle() + QPointF(x * self.reach(), y * self.reach())

    def at(self, point):
        return next((pid for n, (pid, _) in enumerate(self.peers)
                     if QRectF(self.seat(n).x() - 55, self.seat(n).y() - 28, 110, 78).contains(point)), None)

    def dots(self, p, now, mid):
        """Волна по точкам: расходится от середины и поднимает те, по которым идёт."""
        far = math.hypot(self.width(), self.height()) / 2
        front = (now * SPEED) % (far + 180)
        idle = QColor(T["mu"])
        idle.setAlphaF(.28)
        p.setPen(Qt.NoPen)
        names = [QRectF(at.x() - 55, at.y() + 24, 110, 28) for at in (mid, *(self.seat(n) for n in range(len(self.peers))))]
        y = mid.y() % STEP
        while y < self.height() - 40:                    # внизу подсказка, туда не заходим
            x = mid.x() % STEP
            while x < self.width():
                if any(box.contains(x, y) for box in names):     # под подписями точек нет
                    x += STEP
                    continue
                dist = math.hypot(x - mid.x(), y - mid.y())
                up = math.exp(-((dist - front) / 34) ** 2)
                if up > .05:
                    lit = QColor(T["ac"])
                    lit.setAlphaF(.15 + .85 * up)
                    p.setBrush(lit)
                else:
                    p.setBrush(idle)
                p.drawEllipse(QPointF(x, y - up * 5), 1.4 + up * 2.6, 1.4 + up * 2.6)
                x += STEP
            y += STEP

    def paintEvent(self, _):
        p = painter(self)
        now, mid = time.monotonic(), self.middle()
        self.dots(p, now, mid)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(mid, 27, 27)
        icon(p, "desk", square(mid.x(), mid.y(), 22), T["on"])
        text(p, QRectF(mid.x() - 70, mid.y() + 31, 140, 16), "Это ты", 11, T["fg"], 700)
        for n, (pid, name) in enumerate(self.peers):
            t = min(1.0, max(0.0, (now - self.born.get(pid, now)) / .5))
            if not t:
                continue
            size = t * (1 + math.sin(t * math.pi) * .25) * (1.14 if pid == self.over else 1)   # выскакивает с отскоком
            at = self.seat(n)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if pid == self.over else T["soft"]))
            p.drawRoundedRect(square(at.x(), at.y(), 46 * size), 16, 16)
            icon(p, device(name), square(at.x(), at.y(), 22 * size), T["on"] if pid == self.over else T["fg"])
            text(p, QRectF(at.x() - 65, at.y() + 29, 130, 16), name, 11, T["fg"], 700, elide=True)
        words = "Нажми на компьютер, чтобы написать" if self.peers else "Открой LOVI на втором компьютере: он появится сам"
        text(p, QRectF(0, self.height() - 30, self.width(), 18), words, 12, T["mu"], 500)

    def mouseMoveEvent(self, event):
        self.over = self.at(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        pid = self.at(event.position())
        if pid and event.button() == Qt.LeftButton:
            self.picked.emit(pid)
