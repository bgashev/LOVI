"""Поверх всех программ: чёлка вверху экрана, кольцо у курсора и калибровка."""
import time

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPen
from PySide6.QtWidgets import QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T
from . import art
from .notch import Notch

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
class Ring(QWidget):
    """Кольцо вокруг курсора: видно, как смыкаются пальцы. Мышь проходит сквозь него."""
    SIDE = 64

    def __init__(self):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(self.SIDE, self.SIDE)
        self.radius, self.state, self.share = 18.0, "", 0.0
        self.shown_share, self.ticked = 0.0, 0.0
        self.clock = QTimer(self)              # за курсором кольцо идёт само, а не по кадрам камеры
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(8)
        self.clock.timeout.connect(self.step)

    def follow(self, state, progress):
        self.state, self.share = state, progress
        show = state not in ("sleep", "off", "pause", "lost", "rest", "muted", "loud", "face", "")
        if show and not self.isVisible():
            self.step()
            self.show()
        elif not show:
            self.hide()

    def showEvent(self, event):
        self.ticked = time.monotonic()
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def step(self):
        now = time.monotonic()
        k = min((now - self.ticked) * 18, 1.0)
        self.ticked = now
        self.move(QCursor.pos() - QPoint(self.SIDE // 2, self.SIDE // 2))
        goal = {"click": 10, "right": 10, "drag": 10, "snipe": 26}.get(self.state, 18)
        radius = self.radius + (goal - self.radius) * k
        share = self.shown_share + (self.share - self.shown_share) * k
        if abs(radius - self.radius) > .05 or abs(share - self.shown_share) > .002:
            self.radius, self.shown_share = radius, share
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        centre = QPointF(self.SIDE / 2, self.SIDE / 2)
        if self.state in ("wake", "tosleep", "shush"):
            return art.ring(p, centre, 22, self.shown_share, 3.5, "#00000000")
        pinch = self.state in ("click", "right", "drag")
        colour = QColor(T["ac"])
        fill = QColor(colour)
        fill.setAlpha(60 if pinch else 0)
        colour.setAlpha(255 if pinch else 170)
        p.setPen(QPen(colour, 3.6 if pinch else 2))
        p.setBrush(fill)
        p.drawEllipse(centre, self.radius, self.radius)


class Calibration(QWidget):
    """Четыре угла: держи палец там, где тебе удобно доставать до угла экрана."""
    NAMES = ("левый верхний", "правый верхний", "правый нижний", "левый нижний")
    STILL, HOLD = .02, 1.1

    def __init__(self, engine, done):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.engine, self.done = engine, done
        self.setAccessibleName("Калибровка Visor")
        self.setFocusPolicy(Qt.StrongFocus)
        self.spots, self.anchor, self.since, self.share = [], None, 0.0, 0.0
        self.point, self.problem, self.wait_move, self.finished = None, "", False, 0.0
        self.drawn = None
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.step)
        engine.seen.connect(self.take)

    def open(self):
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.clock.start()
        if self.engine.brain:
            self.engine.brain.hush = True

    def closeEvent(self, event):
        try:
            self.engine.seen.disconnect(self.take)
        except (RuntimeError, TypeError):
            pass
        if self.engine.brain:
            self.engine.brain.hush = False
        self.clock.stop()
        super().closeEvent(event)

    def step(self):
        if self.point is not None:
            if self.drawn is None:
                self.drawn = self.point
            else:
                self.drawn = tuple(a + (b - a) * .35 for a, b in zip(self.drawn, self.point))
        else:
            self.drawn = None
        self.update()

    def take(self, shot, now=None):
        now = time.monotonic() if now is None else now
        if self.finished:
            if now - self.finished > 1.4:
                self.close()
            return
        points = shot.get("points")
        if points is None:
            self.point, self.anchor, self.share = None, None, 0.0
            return self.update()
        spot = (float(points[5][0]), float(points[5][1]))
        self.point = spot
        if self.wait_move:          # сначала уйди из прошлого угла
            last = self.spots[-1]
            if abs(spot[0] - last[0]) + abs(spot[1] - last[1]) < .08:
                return self.update()
            self.wait_move = False
        if self.anchor is None or abs(spot[0] - self.anchor[0]) + abs(spot[1] - self.anchor[1]) > self.STILL * 2:
            self.anchor, self.since, self.share = spot, now, 0.0
        else:
            self.share = min((now - self.since) / self.HOLD, 1.0)
        if self.share >= 1:
            self.spots.append(self.anchor)
            self.anchor, self.share, self.wait_move, self.problem = None, 0.0, True, ""
            if len(self.spots) == 4:
                self.finish(now)
        self.update()

    def zone(self):
        xs, ys = [s[0] for s in self.spots], [s[1] for s in self.spots]
        left = (self.spots[0][0] + self.spots[3][0]) / 2 if len(self.spots) == 4 else min(xs)
        right = (self.spots[1][0] + self.spots[2][0]) / 2 if len(self.spots) == 4 else max(xs)
        top = (self.spots[0][1] + self.spots[1][1]) / 2 if len(self.spots) == 4 else min(ys)
        bottom = (self.spots[2][1] + self.spots[3][1]) / 2 if len(self.spots) == 4 else max(ys)
        return [round(left, 3), round(top, 3), round(right, 3), round(bottom, 3)]

    def finish(self, now):
        zone = self.zone()
        if zone[2] - zone[0] < .12 or zone[3] - zone[1] < .1:
            self.problem = "Зона получилась слишком маленькой или углы перепутаны. Ещё раз"
            self.spots, self.wait_move = [], False
            return
        self.finished = now
        self.done(zone)

    def corners(self):
        w, h, m = self.width(), self.height(), 80
        return (QPointF(m, m), QPointF(w - m, m), QPointF(w - m, h - m), QPointF(m, h - m))

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor("#141210"))
        spots = self.corners()
        step = len(self.spots)
        for i, at in enumerate(spots):
            if self.finished:
                break
            if i < step:
                p.setPen(QPen(QColor(T["ok"]), 4))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(at, 18, 18)
                p.drawPolyline([at + QPointF(-7, 0), at + QPointF(-2, 5), at + QPointF(7, -5)])
            elif i == step:
                art.ring(p, at, 30, min((time.monotonic() - self.since) / self.HOLD, 1.0) if self.anchor else 0.0)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawEllipse(at, 6, 6)
            else:
                art.ring(p, at, 14, 0, 3)
        mid = QRectF(0, self.height() / 2 - 40, self.width(), 40)
        title = "Готово, это твоя зона" if self.finished else f"Поставь руку: это будет {self.NAMES[step]} угол"
        text(p, mid, title, 26, "#F4F0E9", 800, True)
        hint = ("Локоть на столе, курсор достаёт до всех краёв" if self.finished else self.problem or
                f"Угол {step + 1} из 4 · локоть на столе, в монитор не тянись · замри, пока кольцо не замкнётся · "
                "Esc: отмена")
        text(p, mid.translated(0, 40), hint, 13, T["ac"] if self.problem else "#99F4F0E9", 600)
        if self.point is not None and not self.finished:
            x, y = self.drawn or self.point                # где камера видит палец
            box = QRectF(self.width() / 2 - 120, self.height() / 2 + 70, 240, 180)
            p.setPen(QPen(QColor(255, 255, 255, 36), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 16, 16)
            for number, (sx, sy) in enumerate(self.spots):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ok"]))
                p.drawEllipse(QPointF(box.left() + sx * box.width(), box.top() + sy * box.height()), 4, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(QPointF(box.left() + x * box.width(), box.top() + y * box.height()), 7, 7)
        elif self.point is None and not self.finished:
            text(p, mid.translated(0, 80), "Руку не видно", 13, "#99F4F0E9", 600)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()


class Overlay(QObject):
    """Чёлка и кольцо, пока Visor включён."""

    def __init__(self, engine, open_page):
        super().__init__()
        self.engine = engine
        self.notch = Notch(engine, open_page)
        self.ring = Ring()
        self.gone = QTimer(self)
        self.gone.setSingleShot(True)
        self.gone.timeout.connect(self.notch.hide)
        engine.changed.connect(self.switch)
        engine.seen.connect(self.take)

    def switch(self, on):
        if on:
            self.gone.stop()
            self.notch.reset()
            self.notch.place()
            self.notch.show()
        else:
            self.ring.hide()
            if self.notch.isVisible():
                self.notch.goal = None
                self.notch.show_state("off")
                self.gone.start(1800)

    def take(self, shot):
        if not self.engine.on:
            return
        self.notch.take(shot)
        if self.engine.school is not None:       # в обучении свой курсор: кольцо у настоящего не нужно
            self.ring.hide()
            return
        if self.engine.settings()["ring"]:
            self.ring.follow(shot["state"], shot["progress"])
        else:
            self.ring.hide()

    def close(self):
        self.gone.stop()
        self.notch.close()
        self.ring.close()
