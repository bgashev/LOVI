"""Карточки чата в стиле «B · Линза»: матовое стекло прямо на переписке и мягкое свечение акцента."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import voiceparts
from ..timer import dial, engine as clock
from ..widgets import T
from . import lens

WIDE = 460


def frame(p, rect, radius=26, glow=True):
    """Стеклянная рамка: полупрозрачная заливка, светлая кромка, свечение акцента в углу."""
    dark = QColor(T["bg"]).lightness() < 128
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    body = QColor(T["card"])
    body.setAlpha(150 if not dark else 170)
    p.setPen(Qt.NoPen)
    p.setBrush(body)
    p.drawRoundedRect(rect, radius, radius)
    if glow:
        p.save()
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.setClipPath(path)
        centre = QPointF(rect.right() - 6, rect.top() + 2)
        shine = QRadialGradient(centre, rect.width() * .42)
        tint = QColor(T["ac"])
        tint.setAlpha(70 if not dark else 60)
        shine.setColorAt(0, tint)
        tint.setAlpha(0)
        shine.setColorAt(1, tint)
        p.setBrush(shine)
        p.drawRect(rect)
        p.restore()
    edge = QColor("#FFFFFF" if not dark else "#FFFFFF")
    edge.setAlpha(170 if not dark else 34)
    p.setPen(QPen(edge, 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)
    p.restore()


class TimerCard(QWidget):
    """LOVI Timer в разговоре: кольцо, обратный отсчёт, «+10 мин» и «Отменить». Живёт от общего таймера."""

    def __init__(self, host):
        super().__init__()
        self.timer = clock.shared(host)
        self.gone = False   # отменён здесь
        self.setFixedSize(WIDE, 178)
        self.plus = lens.Capsule("10 мин", lambda: self.timer.add(10), "", "plus", 32)
        self.stop = lens.Capsule("Отменить", self.cancel, "", "stop", 32)
        row = QHBoxLayout()
        row.setContentsMargins(16, 0, 16, 14)
        row.setSpacing(8)
        row.addWidget(self.plus)
        row.addWidget(self.stop)
        row.addStretch()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addStretch()
        box.addLayout(row)
        self.timer.changed.connect(self.update)
        self.tick = QTimer(self)
        self.tick.setInterval(250)
        self.tick.timeout.connect(self.refresh)
        self.tick.start()
        self.refresh()

    def cancel(self):
        if self.timer.awake:
            self.timer.set_awake(False)
        else:
            self.timer.cancel()
        self.gone = True
        self.refresh()

    def state(self):
        t = self.timer
        if t.running:
            return "run"
        if t.awake:
            return "awake"
        return "off"

    def refresh(self):
        state = self.state()
        live = state in ("run", "awake")
        self.plus.setVisible(state == "run")
        self.stop.setVisible(live)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        frame(p, rect.adjusted(.5, .5, -.5, -.5))
        t, state = self.timer, self.state()
        warn = state == "run" and t.left() <= clock.WARN
        red = QColor(dial.RED)
        accent = red if warn else QColor(T["ac"])
        centre = QPointF(58, 62)
        radius = 34
        track = QColor(T["soft"])
        p.setPen(QPen(track, 5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        circle = QRectF(centre.x() - radius, centre.y() - radius, radius * 2, radius * 2)
        p.drawEllipse(circle)
        if state == "run":
            seconds, total = t.left(), max(1.0, t.total)
            share = 1 - min(1.0, seconds / total)
            name = dial.ACT_ICONS.get(t.act, "power")
            head = "LOVI TIMER"
            line = {"off": "Выключу компьютер", "sleep": "Усыплю компьютер",
                    "restart": "Перезагружу компьютер"}[t.act]
            big = dial.fmt(seconds)
            line += " · осталась минута" if warn else f" через {max(1, math.ceil(seconds / 60))} мин"
        elif state == "awake":
            seconds = t.awake_left()
            share = 0.0 if not t.awake_minutes else 1 - min(1.0, seconds / max(1.0, t.awake_total))
            name, head = "sun", "НЕ СПАТЬ"
            big = dial.fmt(seconds) if t.awake_minutes else "∞"
            line = "Компьютер не заснёт" + ("" if t.awake_minutes else ", пока не остановишь")
        else:
            share, name, head = 0.0, "clock", "LOVI TIMER"
            big = "Готово" if not self.gone else "Отменён"
            line = "Компьютер остаётся как есть" if self.gone else "Таймер закончил работу"
        if share > 0:
            p.setPen(QPen(accent, 5, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(circle, 90 * 16, int(-share * 360 * 16))
        dial.icon(p, name, QRectF(centre.x() - 13, centre.y() - 13, 26, 26), accent.name() if warn else T["fg"])
        left = 112
        p.setPen(QColor(T["mu"]))
        small = QFont(self.font())
        small.setPixelSize(10)
        small.setBold(True)
        small.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        p.setFont(small)
        p.drawText(QRectF(left, 22, 260, 14), Qt.AlignLeft | Qt.AlignVCenter, head)
        number = QFont(self.font())
        number.setPixelSize(34)
        number.setBold(True)
        p.setFont(number)
        p.setPen(red if warn else QColor(T["fg"]))
        p.drawText(QRectF(left, 38, 270, 42), Qt.AlignLeft | Qt.AlignVCenter, big)
        note = QFont(self.font())
        note.setPixelSize(12)
        p.setFont(note)
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(left, 82, 270, 18), Qt.AlignLeft | Qt.AlignVCenter, line)
        p.end()
