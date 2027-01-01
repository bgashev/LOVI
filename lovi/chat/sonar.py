"""Радар «Луч»: пока никто не выбран, соседи проявляются на кольцах."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QConicalGradient, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, square
from .view import device

TURN = 3.2     # секунд на оборот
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

    def paintEvent(self, _):
        p = painter(self)
        now, mid, reach = time.monotonic(), self.middle(), self.reach()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 1))
        for share in (.36, .68, 1.0):
            p.drawEllipse(mid, reach * share, reach * share)
        angle = -(now % TURN) / TURN * 360
        beam = QConicalGradient(mid, angle)
        head, tail = QColor(T["ac"]), QColor(T["ac"])
        head.setAlphaF(.30)
        tail.setAlphaF(0)
        beam.setColorAt(0, head)
        beam.setColorAt(.20, tail)
        beam.setColorAt(1, tail)
        p.setPen(Qt.NoPen)
        p.setBrush(beam)
        p.drawEllipse(mid, reach, reach)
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
