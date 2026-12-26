"""Окна поверх всего: выбор области, отсчёт и маленькая панель записи."""
import math
import time

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import text
from ..toolparts import painter
from ..widgets import T
from . import system

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool


class AreaPicker(QWidget):
    """Затемнённый экран: протяни рамку. Esc — передумал."""
    picked = Signal(object)  # QRect в координатах экрана (логических) или None

    def __init__(self, screen):
        super().__init__(None, FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        self.setGeometry(screen.geometry())
        self.origin, self.box = None, QRect()
        self.sent = False

    def open(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    def finish(self, box):
        if not self.sent:
            self.sent = True
            self.close()
            self.picked.emit(box)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.finish(None)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            return self.finish(None)
        self.origin = event.position().toPoint()
        self.box = QRect(self.origin, self.origin)
        self.update()

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            self.box = QRect(self.origin, event.position().toPoint()).normalized() \
                .intersected(self.rect())
            self.update()

    def mouseReleaseEvent(self, _):
        if self.origin is None:
            return
        self.origin = None
        if self.box.width() >= 64 and self.box.height() >= 64:
            self.finish(self.box)
        else:
            self.box = QRect()
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if not self.box.isNull():
            hole = QPainterPath()
            hole.addRect(QRectF(self.box))
            shade = shade.subtracted(hole)
        p.fillPath(shade, QColor(10, 9, 8, 120))
        if self.box.isNull():
            pill = QRectF(self.width() / 2 - 220, 60, 440, 46)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 18, 16, 235))
            p.drawRoundedRect(pill, 23, 23)
            text(p, pill, "Протяни рамку вокруг нужного · Esc — отмена", 14, "#FFFFFF", 700)
            return
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.box)
        ratio = self.devicePixelRatioF()
        label = f"{int(self.box.width() * ratio)} × {int(self.box.height() * ratio)}"
        pill = QRectF(self.box.x(), max(4, self.box.y() - 34), 120, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(pill, 14, 14)
        text(p, pill, label, 12, T["on"], 800)


class Countdown(QWidget):
    """Крупные цифры с тающим кольцом. Щелчок или Esc отменяет запись."""
    done = Signal(bool)

    def __init__(self, screen, seconds):
        super().__init__(None, FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.total = seconds
        side = 240
        center = screen.geometry().center()
        self.setGeometry(center.x() - side // 2, center.y() - side // 2, side, side)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.began, self.sent = 0.0, False

    def open(self):
        self.began = time.monotonic()
        self.show()
        self.activateWindow()
        pace.tune(self.timer).start()

    def tick(self):
        if time.monotonic() - self.began >= self.total:
            return self.finish(True)
        self.update()

    def finish(self, go):
        if self.sent:
            return
        self.sent = True
        self.timer.stop()
        self.close()
        self.done.emit(go)

    def mousePressEvent(self, _):
        self.finish(False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.finish(False)

    def paintEvent(self, _):
        p = painter(self)
        passed = time.monotonic() - self.began
        left = max(1, math.ceil(self.total - passed))
        share = passed % 1.0
        box = QRectF(20, 20, 200, 200)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 16, 225))
        p.drawEllipse(box)
        p.setPen(QPen(QColor(T["ac"]), 8, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(box.adjusted(10, 10, -10, -10), 90 * 16, -int((1 - share) * 360 * 16))
        size = int(82 * (1.18 - .18 * min(1.0, share * 4)))  # цифра «впрыгивает»
        text(p, box.adjusted(0, -8, 0, -8), str(left), size, "#FFFFFF", 900, True)
        text(p, QRectF(box.x(), box.bottom() - 52, box.width(), 18), "нажми — отменить", 11,
             "#B8B2AA", 600)


class RecPanel(QWidget):
    """Маленькая панель поверх всего: время, уровень звука, пауза и стоп. Её можно таскать."""
    pause = Signal()
    stop = Signal()
    cancel = Signal()
    W, H = 330, 64

    def __init__(self, screen, source):
        """source() → (секунды, на паузе ли, уровень звука 0..1)."""
        super().__init__(None, FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.source = source
        self.setFixedSize(self.W, self.H)
        area = screen.availableGeometry()
        self.move(area.center().x() - self.W // 2, area.bottom() - self.H - 18)
        self.levels = [0.0] * 14
        self.grab_at = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.buttons = {"pause": QRect(194, 10, 44, 44), "stop": QRect(244, 10, 44, 44),
                        "cancel": QRect(292, 17, 30, 30)}
        self.setMouseTracking(True)
        self.setAccessibleName("Панель записи")
        self.hidden_from_capture = False

    def open(self):
        self.show()
        self.hidden_from_capture = system.hide_from_capture(self)
        self.timer.start(80)

    def tick(self):
        _, paused, level = self.source()
        self.levels = [*self.levels[1:], 0.0 if paused else level]
        self.update()

    def which(self, point):
        return next((k for k, box in self.buttons.items() if box.contains(point)), None)

    def mousePressEvent(self, event):
        key = self.which(event.position().toPoint())
        if key:
            getattr(self, key).emit()
        else:
            self.grab_at = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.grab_at is not None:
            self.move(event.globalPosition().toPoint() - self.grab_at)
        key = self.which(event.position().toPoint())
        self.setCursor(Qt.PointingHandCursor if key else Qt.SizeAllCursor)
        self.setToolTip({"pause": "Пауза (Ctrl+Shift+P)", "stop": "Стоп (Ctrl+Shift+R)",
                         "cancel": "Выбросить запись"}.get(key, ""))

    def mouseReleaseEvent(self, _):
        self.grab_at = None

    def paintEvent(self, _):
        p = painter(self)
        seconds, paused, _ = self.source()
        p.setPen(QPen(QColor(255, 255, 255, 36), 1))
        p.setBrush(QColor(22, 20, 18, 244))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 32, 32)
        p.setPen(Qt.NoPen)
        beat = .55 + .45 * abs(math.sin(time.monotonic() * 2.6))
        dot = QColor("#F0B53A" if paused else "#FF4B3A")
        dot.setAlphaF(1.0 if paused else beat)
        p.setBrush(dot)
        p.drawEllipse(QRectF(20, 25, 14, 14))
        stamp = f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"
        text(p, QRectF(44, 10, 76, 28), stamp, 17, "#FFFFFF", 900, True,
             Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(44, 38, 80, 14), "пауза" if paused else "идёт запись", 10, "#A8A29A", 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setBrush(QColor(T["ac"]))
        for i, level in enumerate(self.levels):  # живой уровень звука
            high = 3 + min(1.0, level * 1.6) * 28
            p.drawRoundedRect(QRectF(126 + i * 4.4, 32 - high / 2, 2.6, high), 1.3, 1.3)
        for key, box in self.buttons.items():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FF4B3A") if key == "stop" else QColor(255, 255, 255, 28))
            p.drawEllipse(QRectF(box))
            c = QRectF(box).center()
            p.setBrush(QColor("#FFFFFF"))
            if key == "stop":
                p.drawRoundedRect(QRectF(c.x() - 7, c.y() - 7, 14, 14), 3, 3)
            elif key == "pause" and not paused:
                for dx in (-6, 2):
                    p.drawRoundedRect(QRectF(c.x() + dx, c.y() - 7, 4, 14), 1.5, 1.5)
            elif key == "pause":
                tri = QPainterPath()
                tri.moveTo(c.x() - 5, c.y() - 8)
                tri.lineTo(c.x() + 8, c.y())
                tri.lineTo(c.x() - 5, c.y() + 8)
                tri.closeSubpath()
                p.drawPath(tri)
            else:
                text(p, QRectF(box), "✕", 12, "#C9C3BA", 800)
