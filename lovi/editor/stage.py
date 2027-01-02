"""Просмотр во весь экран: на этом мониторе или на втором, дублем или переносом."""
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from ..toolparts import painter
from ..hotkey.panel import LEFT
from ..widgets import T
from .theme import radius, strict
from .view import View

IDLE = 2.5          # мышь стоит столько секунд, пока ролик играет, и пульт уходит
KEYS = (Qt.Key_Space, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End)


class Clean(View):
    """Тот же кадр, только смотреть: щелчок играет или ставит на паузу."""

    def __init__(self, stage):
        super().__init__(stage.page)
        self.setParent(stage)
        self.stage, self.clean, self.radius = stage, True, 0.0
        self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def mouseMoveEvent(self, event):
        self.stage.stir()

    def mouseReleaseEvent(self, _):
        pass

    def wheelEvent(self, event):
        event.ignore()


class Desk(QWidget):
    """Пульт под кадром: линия времени, кнопки по значку, время и выход."""

    def __init__(self, stage, bar, clock):
        super().__init__(stage)
        self.stage, self.clock = stage, clock
        page = stage.page
        self.left = bar(page, lambda: [("prev", "cut:prev", "", "Кадр назад, ←", False, True),
                                       ("play", "cut:pause" if page.engine.playing else "cut:play", "", "Играть, пробел", False, True),
                                       ("next", "cut:nxt", "", "Кадр вперёд, →", False, True)], 34)
        self.right = bar(page, lambda: [("shut", "cut:shut", "", "Закрыть, Esc", False, True)], 34)
        for one in (self.left, self.right):
            one.setParent(self)
            one.flat = one.bare = True
            one.fit()
        self.left.pressed.connect(page.act)
        self.right.pressed.connect(lambda _: stage.leave())
        self.setFixedSize(420, 64)
        self.left.move(10, 24)
        self.right.move(self.width() - self.right.width() - 10, 24)

    def line(self):
        return QRectF(16, 13, self.width() - 32, 4)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), radius(14), radius(14))
        engine, total = self.stage.page.engine, self.stage.page.project.duration()
        line = self.line()
        share = min(1.0, engine.t / total) if total else 0.0
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(line, 2, 2)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(line.x(), line.y(), line.width() * share, 4), 2, 2)
        p.drawEllipse(QPointF(line.x() + line.width() * share, line.center().y()), 5, 5)
        self.clock(p, QRectF(self.left.geometry().right() + 12, 24, 200, 34), engine.t, total)

    def seek(self, x):
        line, total = self.line(), self.stage.page.project.duration()
        self.stage.page.scrub(max(0.0, min(1.0, (x - line.x()) / line.width())) * total)
        self.update()

    def mousePressEvent(self, event):
        if event.position().y() < 24:
            self.seek(event.position().x())

    def mouseMoveEvent(self, event):
        self.stage.stir()
        self.setCursor(Qt.PointingHandCursor if event.position().y() < 24 else Qt.ArrowCursor)
        if event.buttons() & Qt.LeftButton and event.position().y() < 34:
            self.seek(event.position().x())


class Stage(QWidget):
    def __init__(self, page, screen, mode, bar, clock):
        """mode: "here" — на этом экране, "copy" — дубль на другом, "move" — просмотр уехал на другой."""
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.page, self.mode, self.target, self.gone = page, mode, screen, False
        self.setWindowTitle("LOVI Cut, просмотр")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        if mode != "here":
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.view = Clean(self)
        self.view.clicked.connect(lambda: page.act("play"))
        self.desk = Desk(self, bar, clock)
        self.veil = QGraphicsOpacityEffect(self.desk)
        self.desk.setGraphicsEffect(self.veil)
        self.seen, self.stirred = 1.0, time.monotonic()
        self.veil.setOpacity(1.0)
        page.engine.redraw.connect(self.redraw)
        page.engine.moved.connect(self.redraw)
        page.engine.state.connect(self.redraw)
        self.clockwork = QTimer(self)
        self.clockwork.timeout.connect(self.tick)
        self.clockwork.start(40)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(200)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        QGuiApplication.instance().screenRemoved.connect(self.lost)

    def open(self):
        self.setGeometry(self.target.geometry())
        self.setWindowOpacity(0.0)
        self.showFullScreen()
        self.run(0.0, 1.0)
        if self.mode == "here":
            self.activateWindow()
            self.setFocus()

    def run(self, a, b):
        self.fade.stop()
        self.fade.setStartValue(a)
        self.fade.setEndValue(b)
        self.fade.start()

    def leave(self, now=False):
        if self.gone:
            return
        self.gone = True
        self.clockwork.stop()
        for signal in (self.page.engine.redraw, self.page.engine.moved, self.page.engine.state):
            signal.disconnect(self.redraw)
        QGuiApplication.instance().screenRemoved.disconnect(self.lost)
        self.page.stage_left(self)
        if now:
            return self.bye()
        self.fade.finished.connect(self.bye)
        self.run(self.windowOpacity(), 0.0)

    def bye(self):
        self.hide()
        self.deleteLater()

    def lost(self, screen):
        if screen is self.target:
            self.leave(True)

    def redraw(self, *_):
        self.view.update()
        self.desk.update()
        self.desk.left.update()

    def stir(self):
        self.stirred = time.monotonic()

    def tick(self):
        want = 1.0 if not self.page.engine.playing or time.monotonic() - self.stirred < IDLE or self.desk.underMouse() else 0.0
        if want == self.seen:
            return
        self.seen = min(want, self.seen + .2) if want > self.seen else max(want, self.seen - .14)
        self.veil.setOpacity(self.seen)
        self.desk.setAttribute(Qt.WA_TransparentForMouseEvents, not self.seen)
        cursor = Qt.BlankCursor if not self.seen else Qt.ArrowCursor
        self.view.setCursor(cursor)
        self.setCursor(cursor)

    def resizeEvent(self, _):
        self.view.setGeometry(self.rect())
        self.desk.move((self.width() - self.desk.width()) // 2, self.height() - self.desk.height() - 24)
        self.desk.raise_()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000000"))

    def keyPressEvent(self, event):
        self.stir()
        if event.key() in (Qt.Key_Escape, Qt.Key_F11):
            return self.leave()
        if event.key() in KEYS or event.text().lower() in ("j", "k", "l", "о", "л", "д"):
            self.page.keyPressEvent(event)
            self.redraw()

    def closeEvent(self, event):
        self.leave(True)
        super().closeEvent(event)


strict(Desk, Stage)
