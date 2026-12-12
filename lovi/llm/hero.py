"""Пустой LOVI AI: сфера, «Что сделаем?» и подсказки. Нажатие на сферу открывает выбор её вида."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..parts import font
from ..toolparts import heading
from ..widgets import T
from . import lens, swarm

CHIPS = ("Что там качается?", "Включи музыку", "Убери фон с фото", "Сожми видео")
ZOOM = 1.08


class Orb(swarm.Swarm):
    """Крупный рой, на который можно нажать."""
    pressed = Signal()

    def __init__(self, mood, zoom=ZOOM):
        super().__init__(mood, zoom)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip("Выбрать вид сферы")
        self.setAccessibleName("Выбрать вид сферы")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.pressed.emit()
        super().keyPressEvent(event)


class Hero(QWidget):
    def __init__(self, mood, ready, size, fetch, ask, choose):
        """ready — есть ли модель; size — сколько весит предлагаемая; fetch — скачать;
        ask(текст) — нажали подсказку; choose — нажали на сферу."""
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addStretch()
        self.orb = Orb(mood)
        self.orb.pressed.connect(choose)
        column.addWidget(self.orb, 0, Qt.AlignHCenter)
        title = QLabel("Что сделаем?")
        title.setObjectName("heroTitle")
        title.setFont(heading(26))
        title.setAlignment(Qt.AlignHCenter)
        column.addWidget(title)
        note = QLabel("Напиши или скажи. Нажми на сферу, чтобы выбрать её вид" if ready else
                      "LOVI AI ещё не скачан. Один раз скачай — дальше работает без интернета")
        note.setObjectName("muted")
        note.setAlignment(Qt.AlignHCenter)
        note.setWordWrap(True)
        column.addWidget(note)
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 0)
        row.setSpacing(8)
        row.addStretch()
        if not ready:
            self.load = lens.Capsule(f"Скачать · {size}", fetch, "ink", icon="load", height=36)
            row.addWidget(self.load)
        else:
            for text in CHIPS:
                chip = lens.Capsule(text, lambda text=text: ask(text), "", height=32)
                row.addWidget(chip)
        row.addStretch()
        column.addLayout(row)
        column.addStretch()


class Chooser(QWidget):
    """Выбор вида: сфера в середине, вокруг — живые образцы. Без окон и рамок."""
    closed = Signal()
    picked = Signal(str)
    SPARKS = 130

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Вид сферы")
        self.over = None
        self.share = 0.0       # 0 — только сфера, 1 — образцы разъехались по кругу
        self.start = QPointF()  # откуда сфера приехала
        self.closing = False
        self.centre = swarm.Cloud(600)
        self.samples = [(key, name, swarm.Cloud(self.SPARKS, key)) for key, name, _ in swarm.FORMS]
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)
        self.way = QVariantAnimation(self)
        self.way.setDuration(560)
        self.way.setEasingCurve(QEasingCurve.OutCubic)
        self.way.valueChanged.connect(lambda v: setattr(self, "share", float(v)))
        self.way.finished.connect(self.arrived)
        self.hide()

    def open(self, area, start):
        self.setGeometry(area)
        self.start = QPointF(start - area.topLeft())
        self.closing = False
        now = time.monotonic()
        for cloud in (self.centre, *(sample[2] for sample in self.samples)):
            cloud.last = now
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()
        self.go(0.0, 1.0)

    def shut(self):
        if not self.isVisible() or self.closing:
            return
        self.closing = True
        self.go(self.share, 0.0)

    def go(self, start, end):
        self.way.stop()
        self.way.setStartValue(float(start))
        self.way.setEndValue(float(end))
        self.way.start()

    def arrived(self):
        if self.closing:
            self.drop()

    def drop(self):
        """Убрать сразу (ушли на другую вкладку, начался разговор)."""
        self.way.stop()
        self.clock.stop()
        was = self.isVisible()
        self.hide()
        if was:
            self.closed.emit()

    def step(self):
        self.centre.advance("idle")
        for _, _, cloud in self.samples:
            cloud.advance("idle")
        self.update()

    def middle(self):
        return QPointF(self.width() / 2, self.height() / 2 - 8)

    def spot(self, i):
        angle = -math.pi / 2 + i * math.tau / len(self.samples)
        rx = min(400.0, self.width() / 2 - 70)
        ry = min(192.0, self.height() / 2 - 62)
        return self.middle() + QPointF(math.cos(angle) * rx, math.sin(angle) * ry)

    def shown(self, i):
        """Доля появления i-го образца: выезжают по очереди."""
        k = min(1.0, max(0.0, self.share * 1.6 - i * .055))
        return k * k * (3 - 2 * k)

    def at(self, pos):
        for i, (key, _, _) in enumerate(self.samples):
            if QRectF(self.spot(i) - QPointF(54, 44), self.spot(i) + QPointF(54, 48)).contains(pos):
                return key
        if (pos - self.middle()).manhattanLength() < 130:
            return "centre"
        return None

    def mouseMoveEvent(self, event):
        over = self.at(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        hit = self.at(event.position())
        if hit == "centre" or hit is None:
            return self.shut()
        self.picked.emit(hit)

    def keyPressEvent(self, event):
        keys = [key for key, _, _ in self.samples]
        if event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = 1 if event.key() in (Qt.Key_Right, Qt.Key_Down) else -1
            return self.picked.emit(keys[(keys.index(swarm.CHOSEN) + step) % len(keys)])
        if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.shut()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        centre = self.start + (self.middle() - self.start) * min(1.0, self.share * 1.25)
        radius = 72 * ZOOM + 8 * self.share
        swarm.paint_halo(p, centre, radius * 1.45)
        self.centre.paint(p, centre, radius)
        for i, (key, name, cloud) in enumerate(self.samples):
            k = self.shown(i)
            if k <= .01:
                continue
            at = self.middle() + (self.spot(i) - self.middle()) * (.55 + .45 * k)
            p.setOpacity(k)
            grow = 1.14 if self.over == key else 1.0
            cloud.paint(p, at - QPointF(0, 8), 27 * grow, .62)
            on = key == swarm.CHOSEN
            p.setFont(font(12, on))
            p.setPen(QColor(T["fg" if on or self.over == key else "mu"]))
            p.drawText(QRectF(at.x() - 60, at.y() + 27, 120, 18), Qt.AlignCenter, name)
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(at.x() - 11, at.y() + 47, 22, 2.5), 1.25, 1.25)
            p.setOpacity(1)
        p.setOpacity(self.share)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(0, self.height() - 20, self.width(), 18), Qt.AlignCenter,
                   "Выбери вид · нажми на фигуру в центре или Esc — готово")
        p.end()
