"""Уведомление «Строка»: новая версия под полем ввода.

Состояния: offer (есть новая), load (качается), ready (скачана, ждёт кнопки),
install (ставится), error."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T, animate

GAP = 10
ACTIONS = {"offer": "Скачать", "ready": "Обновить", "error": "Повторить"}


class UpdateLine(QWidget):
    action = Signal()
    dismissed = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(36)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.mode, self.text, self.note = "offer", "", ""
        self.progress = self.shown = 0.0
        self.appear, self.anim = 1.0, None
        self.hit = self.cross = QRectF()
        self.over = ""  # что под курсором: act или cross
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def show_state(self, mode, text, note="", progress=0.0):
        fresh = mode != self.mode or self.isHidden()
        self.mode, self.text, self.note, self.progress = mode, text, note, progress
        self.setAccessibleName(" ".join(x for x in (text, note, ACTIONS.get(mode, "")) if x))
        self.setToolTip(text if mode == "error" else "")
        if fresh:
            self.shown = progress
            self.hit = self.cross = QRectF()
            if self.anim:
                try:
                    self.anim.stop()
                except RuntimeError:
                    pass
            self.appear = 0.0
            self.anim = animate(self, 0.0, 1.0, 650, self._rise)
        self.show()
        self.update()

    def _rise(self, value):
        self.appear = value
        self.update()

    def _tick(self):
        self.shown += (self.progress - self.shown) * .2  # линия догоняет плавно
        self.update()

    def showEvent(self, _):
        self.timer.start(33)

    def hideEvent(self, _):
        self.timer.stop()

    def _under(self, point):
        if self.cross.contains(point):
            return "cross"
        return "act" if self.mode in ACTIONS and self.hit.contains(point) else ""

    def mouseMoveEvent(self, event):
        self.over = self._under(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over = ""
        self.update()

    def mousePressEvent(self, event):
        under = self._under(event.position())
        if event.button() == Qt.LeftButton and under:
            (self.dismissed if under == "cross" else self.action).emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.mode in ACTIONS:
            self.action.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(max(0.0, min(1.0, self.appear)))
        p.translate(0, 12 * (1 - self.appear))
        bold, thin = font(13), font(13, False)
        measure = QFontMetricsF(bold).horizontalAdvance
        act = ACTIONS.get(self.mode, "")
        button = self.mode == "ready"
        dot = 7 if self.mode == "offer" else 14 if self.mode == "install" else 0
        act_w = (QFontMetricsF(bold).horizontalAdvance(act) + (30 if button else 0)) if act else 0
        note_w = QFontMetricsF(thin).horizontalAdvance(self.note)
        cross_w = 22 if self.mode in ACTIONS else 0
        other = [w for w in (dot, note_w, act_w, cross_w) if w]
        room = self.width() - 40 - sum(other) - GAP * len(other)
        text = QFontMetricsF(bold).elidedText(self.text, Qt.ElideRight, max(60, room))
        total = sum(other) + measure(text) + GAP * len(other)
        left = x = (self.width() - total) / 2
        middle = 16.0

        def write(value, face, color, wide):
            nonlocal x
            p.setFont(face)
            p.setPen(QColor(color))
            p.drawText(QRectF(x, 0, wide + 2, middle * 2), Qt.AlignLeft | Qt.AlignVCenter, value)
            x += wide + GAP

        t = time.monotonic()
        if self.mode == "offer":  # пульсирующая точка
            beat = (t % 1.8) / 1.8
            center = QPointF(x + 3.5, middle)
            halo = QColor(T["ac"])
            halo.setAlphaF(.5 * (1 - beat))
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(center, 3.5 + 8 * beat, 3.5 + 8 * beat)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(center, 3.5, 3.5)
            x += dot + GAP
        elif self.mode == "install":
            p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(x + 1, middle - 6, 12, 12), int(-t * 450 % 360 * 16), 270 * 16)
            x += dot + GAP
        write(text, bold, T["bad" if self.mode == "error" else "fg"], measure(text))
        if self.note:
            write(self.note, thin, T["mu"], note_w)
        if act:
            self.hit = QRectF(x - 4, 1, act_w + 8, middle * 2 - 2)
            if button:
                pill = QRectF(x, middle - 13, act_w, 26)
                pulse = 1 + .8 * math.sin(t * 3.4)  # кнопка чуть дышит
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac2" if self.over == "act" else "ac"]))
                p.drawRoundedRect(pill.adjusted(-pulse, -pulse / 2, pulse, pulse / 2), 14, 14)
                p.setFont(bold)
                p.setPen(QColor(T["on"]))
                p.drawText(pill, Qt.AlignCenter, act)
                x += act_w + GAP
            else:
                if self.mode == "offer":  # в предложении нажимается вся строка
                    self.hit = QRectF(left - 6, 1, x + act_w - left + 10, middle * 2 - 2)
                write(act, bold, T["ac2" if self.over == "act" else "ac"], act_w)
            if self.hasFocus():
                p.setPen(QPen(QColor(T["ac"]), 1.2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(self.hit, 15, 15)
        if cross_w:
            self.cross = QRectF(x, middle - 11, 22, 22)
            if self.over == "cross":
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawEllipse(self.cross)
            c = self.cross.center()
            p.setPen(QPen(QColor(T["fg" if self.over == "cross" else "mu"]), 1.4, Qt.SolidLine,
                          Qt.RoundCap))
            p.drawLine(c + QPointF(-3.5, -3.5), c + QPointF(3.5, 3.5))
            p.drawLine(c + QPointF(3.5, -3.5), c + QPointF(-3.5, 3.5))
        if self.mode == "load":
            line = QRectF(left, 33, total, 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(line, 1, 1)
            line.setWidth(max(2.0, line.width() * self.shown))
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(line, 1, 1)
