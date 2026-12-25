"""Полоска в шапке: все мои компьютеры значками, открытый раскрыт в капсулу с именем."""
import time

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QToolTip, QWidget

from ..hotkey import art
from ..studio import face, text
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import draw

CELL, HIGH, SIDE = 34, 34, 4


class Strip(QWidget):
    picked = Signal(str)
    resized = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.service, self.current, self.over = None, "", ""
        self.open_, self.wide = {}, {}
        self.setFixedSize(CELL, HIGH)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName("Мои устройства")
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.step)

    def items(self):
        found = self.service.order()[:7] if self.service else []
        return found if len(found) > 1 else []

    def attach(self, service):
        self.service = service
        service.changed.connect(self.sync)
        self.sync()

    def show_current(self, ident):
        self.current = ident
        self.sync()

    def sync(self):
        size = QFontMetricsF(face(12, 700))
        for d in self.items():
            self.wide[d.id] = min(150.0, size.horizontalAdvance(d.name)) + 16
            if reduced_motion() or not self.isVisible():
                self.open_[d.id] = float(d.id == self.current)
        self.lay()
        self.timer.start()

    def lay(self):
        wide = round(2 * SIDE + sum(CELL + self.open_.get(d.id, 0.0) * self.wide.get(d.id, 0) for d in self.items()))
        if wide != self.width():
            self.setFixedWidth(max(1, wide))
            self.resized.emit()
        self.update()

    def step(self):
        moving = False
        for d in self.items():
            goal, now = float(d.id == self.current), self.open_.get(d.id, 0.0)
            if abs(goal - now) > .004:
                self.open_[d.id], moving = now + (goal - now) * .2, True
            else:
                self.open_[d.id] = goal
        self.lay()
        if not moving:
            if any(d.on and d.jobs and not d.me for d in self.items()) and self.isVisible():
                self.timer.setInterval(60)      # огонёк занятого дышит, спешить некуда
            else:
                self.timer.stop()
        else:
            self.timer.setInterval(16)

    def cells(self):
        x, found = float(SIDE), []
        for d in self.items():
            w = CELL + self.open_.get(d.id, 0.0) * self.wide.get(d.id, 0)
            found.append((d, QRectF(x, SIDE - 1, w, HIGH - 2 * SIDE + 2)))
            x += w
        return found

    def at(self, point):
        return next((d for d, box in self.cells() if box.contains(point)), None)

    def mouseMoveEvent(self, event):
        d = self.at(event.position())
        if (d.id if d else "") != self.over:
            self.over = d.id if d else ""
            self.update()

    def leaveEvent(self, _):
        self.over = ""
        self.update()

    def mouseReleaseEvent(self, event):
        d = self.at(event.position())
        if d and event.button() == Qt.LeftButton:
            self.picked.emit("" if d.id == self.current else d.id)

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            d = self.at(event.pos().toPointF())
            if d and d.id != self.current:
                QToolTip.showText(event.globalPos(), d.name + (": этот компьютер" if d.me else ": на связи" if d.on else ""), self)
            return True
        return super().event(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), HIGH / 2, HIGH / 2)
        everyone = self.items()
        for d, box in self.cells():
            k, colour = self.open_.get(d.id, 0.0), draw.tone(d, everyone)
            if k > .01 or self.over == d.id:
                p.setPen(Qt.NoPen)
                p.setBrush(draw.faded(colour, k) if k > .01 else draw.faded(T["fg"], .08))
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            shade = draw.ink(colour) if k > .5 else QColor(T["fg"])
            p.setOpacity(1.0 if d.on or k > .5 else .42)
            art.sign(p, d.kind, QRectF(box.x() + CELL / 2 - 9, box.center().y() - 9, 18, 18), shade, 1.9)
            if k > .05:
                p.setOpacity(k)
                text(p, QRectF(box.x() + CELL - 4, box.y(), box.width() - CELL - 6, box.height()), d.name, 12, shade.name(), 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            p.setOpacity(1)
            if d.on and k < .5:
                p.setPen(draw.QPen(cool(), 2))
                busy = d.jobs and not d.me
                p.setBrush(draw.faded("#43BC88", .35 + .65 * abs(time.monotonic() * .8 % 2 - 1) if busy else 1))
                p.drawEllipse(QRectF(box.x() + CELL - 12, box.y() + 1, 9, 9))
