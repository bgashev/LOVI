"""Пустой LOVI AI: сфера, приглашение дать задачу. Нажатие на сферу открывает выбор её вида."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .. import pace
from ..parts import font
from ..widgets import T
from . import swarm
from .flow import GUTTER

ZOOM = 1.08


class Orb(swarm.Swarm):
    """Крупный рой, на который можно нажать."""
    pressed = Signal()

    def __init__(self, mood, zoom=ZOOM):
        super().__init__(mood, zoom)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip("Выбрать вид сферы")
        self.tip_lift = 44          # подсказка на самой сфере: ниже стоит текст
        self.setAccessibleName("Выбрать вид сферы")

    def set_zoom(self, zoom):
        self.zoom = zoom
        self.setFixedSize(round(240 * zoom), round(210 * zoom))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.pressed.emit()
        super().keyPressEvent(event)


class Hero(QWidget):
    def __init__(self, welcome, mood, ready, choose):
        """welcome — приветствие по имени; ready — есть ли модель; choose — нажали на сферу."""
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, GUTTER - 8, 0)     # переписка слева держит поле под рой, а здесь всё ровно по середине окна
        column.setSpacing(8)
        self.welcome = welcome
        column.addWidget(welcome, 0, Qt.AlignHCenter)
        column.addStretch()
        self.orb = Orb(mood)
        self.orb.pressed.connect(choose)
        column.addWidget(self.orb, 0, Qt.AlignHCenter)
        title = QLabel("Скажи, что нужно сделать")
        title.setObjectName("hello")
        title.setAlignment(Qt.AlignHCenter)
        column.addWidget(title)
        note = QLabel("Возьму нужный инструмент LOVI и сделаю сам: скачаю, обрежу, сожму, распознаю. Файлы остаются на этом компьютере."
                      if ready else
                      "Опиши задачу словами, и LOVI сделает её своими инструментами. Для этого один раз скачай LOVI AI")
        note.setObjectName("muted")
        note.setAlignment(Qt.AlignHCenter)
        note.setWordWrap(True)
        column.addWidget(note)
        column.addStretch()


class Chooser(QWidget):
    """Выбор вида: сфера в середине, вокруг — живые образцы. Без окон и рамок."""
    closed = Signal()
    leaving = Signal()     # начали сворачиваться: под нами уже можно показывать переписку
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
        self.small = 72 * ZOOM  # каким радиусом она была там
        self.stay = False       # большая сфера никуда не едет, только чуть приближается
        self.home = None        # где она сейчас (сфера в переписке могла сдвинуться): (центр, радиус)
        self.closing = False
        self.centre = self.own = swarm.Cloud(600)
        self.samples = [(key, name, swarm.Cloud(self.SPARKS, key)) for key, name, _ in swarm.FORMS]
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)
        self.way = QVariantAnimation(self)
        self.way.setDuration(560)
        self.way.setEasingCurve(QEasingCurve.OutCubic)
        self.way.valueChanged.connect(lambda v: setattr(self, "share", float(v)))
        self.way.finished.connect(self.arrived)
        self.hide()

    def open(self, area, start, radius=None, home=None, cloud=None):
        """cloud — рой большой сферы пустого экрана: остаётся на своём месте и продолжает то же движение."""
        self.setGeometry(area)
        self.stay = cloud is not None
        self.centre = cloud or self.own
        self.start = QPointF(start - area.topLeft())
        self.small = float(radius if radius else 72 * ZOOM)
        self.home = home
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
        self.leaving.emit()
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
        if pace.rest(self.clock) and not self.closing:
            return
        self.centre.advance("idle")
        for _, _, cloud in self.samples:
            cloud.advance("idle")
        self.update()

    def middle(self):
        if self.stay:
            return self.start
        return QPointF(self.width() / 2, self.height() / 2 - 8)

    def spot(self, i):
        angle = -math.pi / 2 + i * math.tau / len(self.samples)
        rx = min(400.0, self.width() / 2 - 70)
        ry = min(192.0, self.middle().y() - 50, self.height() - self.middle().y() - 74)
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
        start, small = self.start, self.small
        if self.closing and self.home is not None:
            spot = self.home()   # садимся туда, где маленькая сфера стоит сейчас, и её же размером
            if spot is not None:
                start, small = QPointF(spot[0] - QPointF(self.pos())), float(spot[1])
        travel = min(1.0, self.share * 1.25)
        centre = start + (self.middle() - start) * travel
        # размер меняется вместе с дорогой: раньше фигура долетала крупной и потом прыгала в маленькую
        radius = small * (1 + .1 * self.share) if self.stay else small + (72 * ZOOM + 8 * self.share - small) * travel
        swarm.paint_halo(p, centre, radius * 1.45)
        self.centre.paint(p, centre, radius, radius / 72)   # точки той же толщины, что у сферы на месте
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
