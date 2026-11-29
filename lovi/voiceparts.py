"""Дорожки «Удалить голос»: волна с перемоткой, прослушивание с паузой и переход в обрезку."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from .parts import font
from .toolparts import heading, painter
from .widgets import T, button


def minutes(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class PlayDot(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.playing = False
        self.setFixedSize(40, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def show_playing(self, on):
        self.playing = on
        self.setAccessibleName("Пауза" if on else "Прослушать")
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac" if self.isEnabled() else "soft"]))
        grow = 0 if self.underMouse() else 1.5
        p.drawEllipse(QRectF(self.rect()).adjusted(grow, grow, -grow, -grow))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["on" if self.isEnabled() else "mu"]))
        if self.playing:
            p.drawRoundedRect(QRectF(14, 13, 4, 14), 1.5, 1.5)
            p.drawRoundedRect(QRectF(22, 13, 4, 14), 1.5, 1.5)
        else:
            shape = QPainterPath(QPointF(16, 12))
            shape.lineTo(29, 20)
            shape.lineTo(16, 28)
            shape.closeSubpath()
            p.drawPath(shape)


class Track(QWidget):
    """Одна дорожка. fill — насколько волна уже «проявилась» во время работы."""
    play = Signal(float)  # с какой доли начать
    pause = Signal()
    trim = Signal()

    def __init__(self, title, note, parent):
        super().__init__(parent)
        self.title, self.note = title, note
        self.peaks, self.fill, self.head, self.ready = [], 0.0, None, False
        self.length, self.drag = 0.0, False
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(title)
        self.dot = PlayDot(self)
        self.dot.clicked.connect(lambda _=False: self.toggle())
        self.cut = button("Обрезать →", "soft", self.trim.emit)
        self.cut.setParent(self)
        self.cut.setFixedSize(112, 30)
        self.show_ready(False)

    def toggle(self):
        if self.dot.playing:
            self.pause.emit()
        elif self.ready:
            self.play.emit(self.head or 0.0)  # после паузы продолжаем с того же места

    def show_ready(self, on):
        self.ready = on
        self.setCursor(Qt.ArrowCursor)
        if not on:
            self.head, self.drag = None, False
        self.dot.setVisible(on)
        self.cut.setVisible(on)
        self.update()

    def wave_rect(self):
        left = 70 if self.ready else 20
        return QRectF(left, 44, self.width() - left - 20, max(self.height() - 56, 14))

    def resizeEvent(self, _):
        area = self.wave_rect()
        self.dot.move(18, int(area.center().y() - 20))
        self.cut.move(self.width() - 126, 9)

    def show_playing(self, on):
        self.dot.show_playing(on)
        self.update()

    def share_at(self, x):
        area = self.wave_rect()
        return min(max((x - area.x()) / area.width(), 0.0), .995)

    def on_wave(self, point):
        return self.ready and self.wave_rect().adjusted(-4, -8, 4, 8).contains(point)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.on_wave(event.position()):
            self.drag = True
            self.pause.emit()  # пока тянут, звук молчит
            self.head = self.share_at(event.position().x())
            self.update()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.head = self.share_at(event.position().x())
            self.update()
        else:
            self.setCursor(Qt.PointingHandCursor if self.on_wave(event.position())
                           else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        if self.drag:
            self.drag = False
            self.play.emit(self.head)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -5, Qt.Key_Right: 5}.get(event.key())
        if self.ready and step and self.length:
            share = min(max((self.head or 0.0) + step / self.length, 0.0), .995)
            if self.dot.playing:
                self.play.emit(share)
            else:
                self.head = share
                self.update()
        elif self.ready and event.key() == Qt.Key_Space:
            self.toggle()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        p.setFont(heading(14))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(20, 13, 200, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        wide = p.fontMetrics().horizontalAdvance(self.title)
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(30 + wide, 14, max(self.width() - wide - 290, 0), 22),
                   Qt.AlignLeft | Qt.AlignVCenter, self.note)
        area = self.wave_rect()
        if self.ready:
            clock = f"{minutes((self.head or 0) * self.length)} / {minutes(self.length)}"
            p.setFont(font(11))
            p.setPen(QColor(T["fg" if self.head is not None else "mu"]))
            p.drawText(QRectF(self.width() - 254, 13, 116, 22), Qt.AlignRight | Qt.AlignVCenter,
                       clock)
            if self.head is not None:  # бегунок: за него и перематывают
                x = area.x() + self.head * area.width()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["fg"]))
                p.drawRoundedRect(QRectF(x - 1.5, area.y() - 3, 3, area.height() + 6), 1.5, 1.5)
        count = max(int(area.width() // 5), 1)
        p.setPen(Qt.NoPen)
        for i in range(count):
            share = (i + .5) / count
            if self.peaks:
                a = i * len(self.peaks) // count
                level = max(self.peaks[a:max((i + 1) * len(self.peaks) // count, a + 1)])
            else:
                level = 0.0
            high = max(level * area.height(), 3)
            lit = share <= (self.head if self.head is not None else self.fill)
            done = self.ready and self.head is None
            p.setBrush(QColor(T["ac" if lit or done else "soft" if not self.peaks else "mu"]))
            p.drawRoundedRect(QRectF(area.x() + i * 5, area.center().y() - high / 2, 3, high),
                              1.5, 1.5)
