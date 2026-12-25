"""Полоска в шапке: все мои компьютеры значками, открытый раскрыт в капсулу с именем."""
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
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
        self.setFixedHeight(HIGH)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName("Удалённое управление")
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.step)

    def items(self):
        if not self.service:
            return []
        found = self.service.order()[:7]
        if not self.service.gate:               # PIN ещё нет: только то, что рядом есть ещё кто-то
            return [d for d in found if not d.me and d.on][:1]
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

    slim = CELL + 2 * SIDE

    def natural(self):
        """Ширину даёт шапка (headrow), мы говорим, сколько хотим."""
        items = self.items()
        return 2 * SIDE + CELL * len(items) + self.wide.get(self.current, 0) * any(d.id == self.current for d in items)

    def lay(self):
        self.resized.emit()
        self.update()

    def step(self):
        moving = False
        for d in self.items():
            goal, now = float(d.id == self.current), self.open_.get(d.id, 0.0)
            if abs(goal - now) > .004:
                self.open_[d.id], moving = now + (goal - now) * .18, True
            else:
                self.open_[d.id] = goal
        self.update()
        if not moving:
            self.timer.stop()

    def face(self):
        """Кого показать, когда места хватает на одного."""
        items = self.items()
        return next((d for d in items if d.id == self.current), None) or next((d for d in items if not d.me and d.on), None) or next((d for d in items if not d.me), None)

    def tight(self):
        """0 — все на виду, 1 — остался один значок."""
        full, small = self.natural(), self.slim
        return 0.0 if full <= small else max(0.0, min(1.0, 1 - (self.width() - small) / (2 * CELL)))

    def cells(self):
        """Имя раскрывается ровно настолько, насколько раздвинулась сама полоска."""
        items = self.items()
        if not items:
            return []
        room = max(0.0, self.width() - 2 * SIDE - CELL * len(items))
        hope = sum(self.open_.get(d.id, 0.0) * self.wide.get(d.id, 0) for d in items)
        k, x, found = room / hope if hope > 1 else 0.0, float(SIDE), []
        cell = min(CELL, (self.width() - 2 * SIDE) / len(items)) if room <= 0 else CELL
        for d in items:
            w = cell + self.open_.get(d.id, 0.0) * self.wide.get(d.id, 0) * min(k, 1.25)
            found.append((d, QRectF(x, SIDE - 1, w, HIGH - 2 * SIDE + 2)))
            x += w
        return found

    def at(self, point):
        if self.tight() > .6:
            return self.face()
        return next((d for d, box in self.cells() if box.contains(point)), None)

    def mouseMoveEvent(self, event):
        d = self.at(event.position())
        if (d.id if d else "") != self.over:
            self.over = d.id if d else ""
            self.update()

    def enterEvent(self, _):
        if self.service:
            self.service.glance()

    def leaveEvent(self, _):
        self.over = ""
        self.update()

    def mouseReleaseEvent(self, event):
        d = self.at(event.position())
        if d and event.button() == Qt.LeftButton:
            if not self.service.gate:
                return self.picked.emit(d.id)
            mine = next((x.id for x in self.items() if x.me), d.id)      # тесно: сначала список всех
            self.picked.emit("" if d.id == self.current else mine if self.tight() > .6 else d.id)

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
        tight, face_ = self.tight(), self.face()
        for d, box in self.cells():
            shown = 1.0
            if tight > 0:                    # лишние тают, оставшийся встаёт на середину
                if d is face_:
                    box = QRectF(box.x() + (SIDE - box.x()) * tight, box.y(), box.width() + (CELL - box.width()) * tight, box.height())
                else:
                    shown = max(0.0, 1 - tight * 2)
                    if shown <= 0:
                        continue
            k, colour = self.open_.get(d.id, 0.0), QColor(T["ac"])
            if k > .01 or self.over == d.id:
                p.setPen(Qt.NoPen)
                p.setBrush(draw.faded(colour, k) if k > .01 else draw.faded(T["fg"], .08))
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            shade = QColor(T["on"]) if k > .5 else QColor(T["fg"])
            p.setOpacity(shown * (1.0 if d.on or k > .5 else .42))
            art.sign(p, d.kind, QRectF(box.x() + min(CELL, box.width()) / 2 - 9, box.center().y() - 9, 18, 18), shade, 1.9)
            if k > .05:
                p.setOpacity(k * shown * (1 - tight))
                text(p, QRectF(box.x() + CELL - 4, box.y(), box.width() - CELL - 6, box.height()), d.name, 12, shade.name(), 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            p.setOpacity(shown)
            if d.on and k < .5:
                p.setPen(QPen(cool(), 2))
                p.setBrush(QColor(T["ok"] if "ok" in T else "#43BC88"))
                p.drawEllipse(QRectF(box.x() + min(CELL, box.width()) - 12, box.y() + 1, 9, 9))
